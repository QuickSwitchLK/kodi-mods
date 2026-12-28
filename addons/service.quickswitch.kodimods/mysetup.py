# -*- coding: utf-8 -*-
"""
Kodi Mods, My Setup: saves the Arctic Fuse 2 menus, rows, views and skin settings of every profile to a folder (on a NAS, for example),
and puts them back on this or another box.

In the folder: one folder per profile, setup.json, and "Previous Saves" with the last few.
Never saved: PINs, passwords.xml and other add-ons' logins. A login inside an address in a menu file is taken out.
Restoring always asks first and keeps a copy of what was there in this add-on's own data folder.
"""
import json
import re
import time
import xml.etree.ElementTree as ET

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

import mods

SKIN = "skin.arctic.fuse.2"
NODES = "script.skinvariables/nodes/"
KEEP = 5  # how many previous saves stay in the folder
PREVIOUS = "Previous Saves/"
# the skin's notes about what it has built; without them it builds again, which is what we want on a restore
BUILT = re.compile(r"^script-(skinvariables|skinviewtypes)-.*(hash|checksum|kodiprofile)$", re.I)
LOGINS = (
    re.compile(r"(?i)\b((?:smb|nfs|s?ftps?|https?|davs?)://)[^\s\"'<>/@]*@"),
    re.compile(r"(?i)\b((?:smb|nfs|s?ftps?|https?|davs?)%3a%2f%2f)(?:(?!%2f)[^\s\"'<>/@])*?%40"),
    re.compile(r"(?i)\b((?:smb|nfs|s?ftps?|https?|davs?)%253a%252f%252f)(?:(?!%252f)[^\s\"'<>/@])*?%2540"),
)


class Problem(Exception):
    """Something to tell the user in plain words."""


def no_logins(text):
    for pattern in LOGINS:
        text = pattern.sub(r"\1", text)
    return text


# --- files, on the box or on a network folder ---
def read(path):
    if not xbmcvfs.exists(path):
        return None
    f = xbmcvfs.File(path)
    try:
        return bytes(f.readBytes())
    finally:
        f.close()


def write(path, data):
    xbmcvfs.mkdirs(path.rsplit("/", 1)[0] + "/")
    f = xbmcvfs.File(path, "w")
    try:
        ok = f.write(bytearray(data))
    finally:
        f.close()
    if not ok or read(path) != data:
        raise Problem("Couldn't write to the folder:[CR]{}".format(no_logins(path)))


def files_in(folder):
    """Every file under the folder, as paths inside it."""
    folders, names = xbmcvfs.listdir(folder)
    for name in names:
        yield name
    for sub in folders:
        for name in files_in(folder + sub + "/"):
            yield sub + "/" + name


def empty(folder):
    if xbmcvfs.exists(folder):
        xbmcvfs.rmdir(folder, True)


# --- profiles ---
def safe(name):
    return re.sub(r'[<>:"/\\|?*]', "-", name).strip(" .") or "Profile"


def profiles():
    """Name and add-on data folder of each profile on this box."""
    root = ET.fromstring(read("special://masterprofile/profiles.xml") or b"<profiles/>")
    found = {}
    for p in root.findall("profile"):
        name, folder = p.findtext("name") or "", p.findtext("directory") or ""
        if "://" not in folder:
            folder = "special://masterprofile/" + folder
        found[name] = folder.rstrip("/") + "/addon_data/"
    return found or {xbmc.getInfoLabel("System.ProfileName"): "special://profile/addon_data/"}


def parts(data):
    """The files that make up a setup, as paths inside addon_data."""
    for folder in (NODES + SKIN + "/", NODES + "dynamic/"):
        for name in files_in(data + folder):
            if name.lower().endswith(".json"):
                yield folder + name
    for name in xbmcvfs.listdir(data + "script.texturemaker/")[0]:  # the highlight colours, drawn as pictures
        if name.startswith("ArcticFuse2"):
            for f in files_in(data + "script.texturemaker/" + name + "/"):
                yield "script.texturemaker/" + name + "/" + f
    for name in ("script.skinvariables/{}-viewtypes.json".format(SKIN), SKIN + "/settings.xml"):
        if xbmcvfs.exists(data + name):
            yield name


def cleaned(rel, data):
    if rel.endswith(".json"):
        text = no_logins(data.decode("utf-8-sig"))
        json.loads(text)
        return text.encode("utf-8")
    if rel.endswith("settings.xml"):
        root = ET.fromstring(no_logins(data.decode("utf-8-sig")).encode("utf-8"))
        for s in list(root):
            if BUILT.match(s.get("id", "")):
                root.remove(s)
        return ET.tostring(root, encoding="utf-8")
    return data


def folder():
    path = xbmcaddon.Addon(mods.ADDON_ID).getSetting("setup_folder").strip().replace("\\", "/")
    if path.startswith("//"):
        path = "smb:" + path
    if not path:
        raise Problem("Choose the folder first: Kodi Mods settings, My Setup, Folder.")
    path = path.rstrip("/") + "/"
    if not xbmcvfs.exists(path):
        raise Problem("Can't open the folder. Check it's there and that Kodi can sign in to it:[CR]{}".format(no_logins(path)))
    return path


# --- save ---
def save(say):
    to = folder()
    say(5, "Reading this box")
    setup = {}
    for name, data in profiles().items():
        found = {rel: cleaned(rel, read(data + rel)) for rel in parts(data)}
        if any(rel.startswith(NODES + SKIN) for rel in found):
            setup[name] = found
    if not setup:
        raise Problem("No Arctic Fuse 2 menus were found on this box, so nothing was saved.")
    old = json.loads(read(to + "setup.json") or b"{}")
    if old.get("profiles"):
        say(25, "Keeping the last save")
        keep = to + PREVIOUS + safe(old["saved"].replace(":", ".")) + "/"
        for sub in old["profiles"].values():
            for rel in files_in(to + sub + "/"):
                write(keep + sub + "/" + rel, read(to + sub + "/" + rel))
        write(keep + "setup.json", read(to + "setup.json"))
        for sub in sorted(xbmcvfs.listdir(to + PREVIOUS)[0])[:-KEEP]:
            empty(to + PREVIOUS + sub + "/")
    for i, (name, found) in enumerate(setup.items()):
        say(45 + 50 * i // len(setup), "Saving " + name)
        empty(to + safe(name) + "/")
        for rel, data in found.items():
            write(to + safe(name) + "/" + rel, data)
    write(to + "setup.json", json.dumps({
        "saved": time.strftime("%Y-%m-%d %H:%M:%S"), "box": xbmc.getInfoLabel("System.FriendlyName"),
        "skin": xbmcaddon.Addon(SKIN).getAddonInfo("version"), "profiles": {n: safe(n) for n in setup}}, indent=1).encode("utf-8"))
    return "Saved to the folder: {}.".format(", ".join(setup))


# --- restore ---
def quoted(value):
    return '"{}"'.format(value.replace("\\", "\\\\").replace('"', '\\"'))


def live_settings(data):
    """The profile in use: Kodi holds its skin settings in memory and would write over the file, so set them one by one."""
    wanted = {s.get("id"): (s.get("type"), s.text or "") for s in ET.fromstring(data)}
    now = {s.get("id"): (s.get("type"), s.text or "") for s in ET.fromstring(
        read("special://profile/addon_data/{}/settings.xml".format(SKIN)) or b"<settings/>")}
    for key in sorted(set(wanted) | set(now), key=str):
        kind, value = wanted.get(key, (now.get(key, ("string", ""))[0], ""))
        if kind == "bool":
            xbmc.executebuiltin("Skin.{}({})".format("SetBool" if value == "true" else "Reset", key), True)
        elif value:
            if xbmc.getInfoLabel("Skin.String({})".format(key)) != value:
                xbmc.executebuiltin("Skin.SetString({},{})".format(key, quoted(value)), True)
        else:
            xbmc.executebuiltin("Skin.Reset({})".format(key), True)


def rebuild(menus):
    """Make the skin build its menus and views again from the files, instead of the menu it holds in memory."""
    home = xbmcgui.Window(10000)
    for name in menus:
        home.clearProperty("SkinVariables.ShortcutsNode.{}-{}".format(SKIN, name))
    monitor = xbmc.Monitor()
    xbmc.executebuiltin("RunScript(script.skinvariables,action=buildviews,force=true,no_reload=true)", True)
    monitor.waitForAbort(3)
    xbmc.executebuiltin("Skin.Reset(script-skinvariables-generator-hash)", True)
    xbmc.executebuiltin("Skin.SetString(Shortcuts.RebuildDateTime,{})".format(time.strftime("%Y-%m-%d_%H:%M:%S")), True)
    xbmc.executebuiltin("ReloadSkin()", True)


def built():
    """Wait until the skin has built its menus and loaded again (it notes the hash when it has)."""
    monitor = xbmc.Monitor()
    for _ in range(60):
        if monitor.waitForAbort(1) or xbmc.getInfoLabel("Skin.String(script-skinvariables-generator-hash)"):
            break
    monitor.waitForAbort(6)


def nice(saved):
    """2026-12-29 07:29:30 -> 29/12/2026 7:29 AM"""
    try:
        t = time.strptime(saved, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return saved
    return "{}/{:02d}/{} {}:{:02d} {}".format(t.tm_mday, t.tm_mon, t.tm_year, t.tm_hour % 12 or 12, t.tm_min, "PM" if t.tm_hour > 11 else "AM")


def restore(say):
    source = folder()
    info = json.loads(read(source + "setup.json") or b"{}")
    if not info.get("profiles"):
        raise Problem("There's no saved setup in the folder yet. Use Save My Setup on a box that's set up the way you like it.")
    if xbmc.getSkinDir() != SKIN:
        raise Problem("Switch to the Arctic Fuse 2 skin first, then try again.")
    here = profiles()
    use = {n: sub for n, sub in info["profiles"].items() if n in here}
    missing = [n for n in info["profiles"] if n not in here]
    add = "Not on this box: {}. Add it in Settings, Profiles with exactly that name, then do this again.".format(", ".join(missing))
    if not use:
        raise Problem(add)
    text = "Saved {} on {}.[CR]This replaces the menus, rows, views and Arctic Fuse settings of {}.{}".format(
        nice(info["saved"]), info.get("box") or "another box", " and ".join(use), "[CR]" + add if missing else "")
    if not xbmcgui.Dialog().yesno("Put My Setup on This Box?", text, nolabel="Cancel", yeslabel="Go Ahead"):
        return ""
    # read everything first, so a network problem can't leave a half-done job
    say(10, "Reading the saved setup")
    new = {}
    for name, sub in use.items():
        new[name] = {rel: cleaned(rel, read(source + sub + "/" + rel)) for rel in files_in(source + sub + "/")}
        if not any(rel.startswith(NODES + SKIN) for rel in new[name]):
            raise Problem("The saved setup for {} has no menus in it, so nothing was changed.".format(name))
    say(35, "Keeping a copy of what's here now")
    keep = "special://masterprofile/addon_data/{}/before restore/{}/".format(mods.ADDON_ID, time.strftime("%Y-%m-%d %H.%M.%S"))
    for name in new:
        for rel in list(parts(here[name])):
            write(keep + safe(name) + "/" + rel, read(here[name] + rel))
    current = xbmc.getInfoLabel("System.ProfileName")
    for i, (name, found) in enumerate(new.items()):
        say(50 + 30 * i // len(new), "Putting in " + name)
        for rel in list(parts(here[name])):
            if rel.endswith(".json") and rel not in found:
                xbmcvfs.delete(here[name] + rel)
        for rel, data in found.items():
            if name == current and rel == SKIN + "/settings.xml":
                live_settings(data)
            else:
                write(here[name] + rel, data)
    say(90, "Building the menus")
    if current in new:
        rebuild([rel.rsplit("/", 1)[1] for rel in new[current] if rel.startswith(NODES + SKIN)])
    return "Done: {}.{}".format(" and ".join(new), "[CR]" + add if missing else "")


def run(what):
    title = "Save My Setup" if what == "save" else "Put My Setup on This Box"
    progress = xbmcgui.DialogProgressBG()
    progress.create(title, "Starting")
    done, bad = "", ""
    try:
        done = (save if what == "save" else restore)(lambda n, text: progress.update(n, title, text))
    except Problem as e:
        bad = str(e)
    except Exception as e:  # say it in plain words, and put the detail in the log
        mods.log("{} failed: {!r}".format(title, e), xbmc.LOGERROR)
        bad = "Something went wrong, and the details are in the Kodi log."
    finally:
        progress.close()
    if bad:
        xbmcgui.Dialog().ok(title, bad)
    elif done:
        mods.log("{}: {}".format(title, done))
        if what == "restore":
            built()
        xbmcgui.Dialog().notification("Kodi Mods", done, xbmcaddon.Addon(mods.ADDON_ID).getAddonInfo("icon"), 7000)
