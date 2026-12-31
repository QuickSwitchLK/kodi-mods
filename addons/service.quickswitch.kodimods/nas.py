# -*- coding: utf-8 -*-
"""
Signs in to a NAS on a box that has no network places yet, and finds the shared folder on it.

Kodi's folder picker for add-ons only offers places it already knows, and a fresh box has none. So this asks for the NAS's name, a user
name and a password, tries them, and shows what's there. The sign-in goes where Kodi keeps its own, passwords.xml in this profile, and
nowhere else: never in this add-on's settings, never in the log.

Kodi holds on to the first sign-in it hears for a NAS, right or wrong, and only reads its Windows sharing settings once. So if a sign-in
that should work doesn't, Kodi has to be restarted, and the setup carries on from here afterwards.
"""
import json
import re
import socket
import threading
import urllib.parse
import xml.etree.ElementTree as ET

import xbmc
import xbmcgui
import xbmcvfs

import mods
import mysetup as ms

SAVED = "special://profile/passwords.xml"
OLDEST, NEWEST = "smb.minprotocol", "smb.maxprotocol"


def network_places():
    """Has this box got a network place the ordinary folder picker could show?"""
    try:
        paths = [p.text or "" for p in ET.fromstring(ms.read("special://profile/sources.xml") or b"<sources/>").findall("files/source/path")]
    except ET.ParseError:
        return False
    return any(p.lower().startswith(("smb://", "nfs://", "davs://", "dav://", "sftp://")) for p in paths)


def host_of(text):
    """The NAS's name from whatever was typed: a name, \\\\name\\folder or smb://name/folder."""
    text = re.sub(r"^[a-z]+:", "", text.strip().replace("\\", "/"), flags=re.I).strip("/")
    return text.split("/")[0].rsplit("@", 1)[-1].strip()


def with_login(host, user, password):
    area, _, name = user.replace("/", "\\").rpartition("\\")
    quoted = [urllib.parse.quote(t, safe="") for t in (area, name, password)]
    who = (quoted[0] + ";" if area else "") + quoted[1] + ":" + quoted[2]
    return "smb://" + who + "@" + host + "/"


def answering(host):
    """False if the NAS was found but its file sharing doesn't answer. None if this can't tell: Kodi can find names that this can't."""
    try:
        found = socket.getaddrinfo(host, 445, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return None
    for family, kind, proto, _, where in found:
        s = socket.socket(family, kind, proto)
        s.settimeout(5)
        try:
            s.connect(where)
            return True
        except OSError:
            pass
        finally:
            s.close()
    return False


def value(key):
    return json.loads(xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "Settings.GetSettingValue", "params": {
        "setting": key}}))).get("result", {}).get("value")


def odd_versions():
    """The Windows sharing versions that would keep this box out of a NAS that uses 2 and 3, and what to set them to. 0 is no limit."""
    wrong = {}
    if value(OLDEST) not in (0, 2, 21, None):
        wrong[OLDEST] = 2
    if value(NEWEST) not in (0, 3, None):
        wrong[NEWEST] = 3
    return wrong


def set_versions(wrong):
    """Kodi asks about a restart after each one. Ours comes once they're all set, so its question is closed."""
    for key, new in sorted(wrong.items()):
        ask = threading.Thread(target=xbmc.executeJSONRPC, args=(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "Settings.SetSettingValue",
                                                                             "params": {"setting": key, "value": new}}),))
        ask.start()
        for _ in range(60):
            ask.join(0.5)
            if not ask.is_alive():
                break
            xbmc.executebuiltin("Dialog.Close(yesnodialog,true)")


def saved_tree():
    try:
        return ET.fromstring(ms.read(SAVED) or b"<passwords/>")
    except ET.ParseError:
        return ET.Element("passwords")


def is_for(entry, host):
    return host_of(entry.findtext("from") or "").lower() == host.lower()


def forget(host):
    """Take this NAS's saved sign-ins off. Kodi still remembers them until it's restarted."""
    tree = saved_tree()
    old = [p for p in tree.findall("path") if is_for(p, host)]
    for p in old:
        tree.remove(p)
    if old:
        ms.write(SAVED, ET.tostring(tree, encoding="utf-8"))
    return len(old)


def remember(host, share, login):
    """The way Kodi saves one: the shared folder it's for, and the address with the sign-in in it."""
    tree, where = saved_tree(), "smb://{}/{}".format(host, share)
    for p in tree.findall("path"):
        if (p.findtext("from") or "").rstrip("/").lower() == where.lower():
            tree.remove(p)
    e = ET.SubElement(tree, "path")
    ET.SubElement(e, "from", pathversion="1").text = where
    ET.SubElement(e, "to", pathversion="1").text = login + share + "/"
    ms.write(SAVED, ET.tostring(tree, encoding="utf-8"))


def first_file(folder, deep=4):
    folders, names = xbmcvfs.listdir(folder)
    if names:
        return folder + names[0]
    for sub in folders if deep else ():
        found = first_file(folder + sub + "/", deep - 1)
        if found:
            return found
    return None


def pick_folder(top, inside, shares):
    """Which folder: one that has a Master in it is taken straight away. Returns it as shared folder/folder/, None for stop, or False if
    the NAS refused. A NAS can show its list of shared folders to anyone, so only opening one proves the sign-in."""
    here, dialog = "", xbmcgui.Dialog()
    while True:
        folders = shares if not here else sorted(xbmcvfs.listdir(top + here)[0], key=str.lower)
        if here and any(f.endswith(ms.MASTER) for f in folders):
            return here
        first = ["[B]Use This Folder[/B]"] if here else []
        which = dialog.select("Folders in {}".format(here.rstrip("/")) if here else "Shared Folders on {}".format(inside), first + folders)
        if which < 0:
            if not here:
                return None
            here = here.rstrip("/").rpartition("/")[0]
            here += "/" if here else ""
        elif here and which == 0:
            return here
        else:
            here += folders[which - len(first)] + "/"
            if here.count("/") == 1 and not xbmcvfs.exists(top + here):
                return False


def restart(host):
    """Put right whatever could be in the way, then restart. ms.state remembers the place."""
    wrong = odd_versions()
    if wrong:
        mods.log("Windows sharing versions set to {} before a restart".format(wrong))
        set_versions(wrong)
    if forget(host):
        mods.log("The old sign-in for the NAS was taken off before a restart")
    ms.state(newbox_nas=host, newbox_carry_on=True)
    xbmc.executebuiltin("RestartApp")


def find(say):
    """Ask with the skin's search suggestions off: they send what's typed to Google."""
    home = xbmcgui.Window(10000)
    home.setProperty("KodiMods.SignIn", "true")
    try:
        return ask(say)
    finally:
        home.clearProperty("KodiMods.SignIn")


def ask(say):
    """Ask, sign in and choose. The folder's address without a login, or None if they stopped or Kodi is restarting."""
    dialog, host, user = xbmcgui.Dialog(), ms.state().get("newbox_nas") or "", ""
    if host:
        ms.state(newbox_nas="")
        again = True
    else:
        again = False
    while True:
        if not again:
            host = host_of(dialog.input("Name of the NAS, or Its Number", host))
            if not host:
                return None
        again = False
        say(3, "Looking for " + host)
        if answering(host) is False:
            if not dialog.yesno("The NAS Isn't Answering", "{} is there, but its file sharing doesn't answer. Check it's switched on and that the name is right.".format(host),
                                nolabel="Stop", yeslabel="Try Again"):
                return None
            continue
        user = dialog.input("User Name for " + host, user).strip()
        if not user:
            return None
        password = dialog.input("Password for " + user, option=xbmcgui.ALPHANUM_HIDE_INPUT)
        if not password:
            return None
        say(4, "Signing In")
        login = with_login(host, user, password)
        shares = sorted((s for s in xbmcvfs.listdir(login)[0] if not s.endswith("$")), key=str.lower)
        folder = pick_folder(login, host, shares) if shares else False
        if folder is None:
            return None
        if not folder:
            mods.log("The NAS sign-in didn't work. Windows sharing versions {} to {}".format(value(OLDEST), value(NEWEST)), xbmc.LOGWARNING)
            odd = "This box's Windows sharing settings could be in the way. " if odd_versions() else ""
            what = dialog.yesnocustom("Couldn't Sign In", "{} didn't let this box in. Check its name, the user name and the password.[CR]{}If they're right, press Restart Kodi. "
                                      "It puts the sharing settings right, forgets any old sign-in, and carries on from here.".format(host, odd),
                                      customlabel="Restart Kodi", nolabel="Stop", yeslabel="Try Again")
            if what == 1:
                continue
            if what == 2:
                restart(host)
            return None
        share = folder.split("/")[0]
        remember(host, share, login)
        known = first_file(login + folder)  # opening one file with the sign-in tells Kodi about it now, without a restart
        if known:
            f = xbmcvfs.File(known)
            f.readBytes(1)
            f.close()
        return "smb://{}/{}".format(host, folder)
