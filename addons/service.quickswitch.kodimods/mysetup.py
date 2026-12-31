# -*- coding: utf-8 -*-
"""
Kodi Mods, Profile Sync: one box is the Master and shares its setup through a folder (on a NAS, for example). The other boxes take
what they want from it when somebody presses Get Setup. Nothing looks in the folder by itself. Every box keeps its own dated backups in the same folder.

  <the folder>/
    <box name> (Master)/
      Shared Setup/
        setup.json                      when, which box, and what's in it
        <profile>/Menus and Skin/...    Arctic Fuse 2 menus, rows, views, colours and settings
        <profile>/Add-ons/<add-on>/...  small settings files of each installed add-on
        <profile>/Kodi/...              Kodi's own settings that suit every box, favourites, news feeds and playlists
        Whole Box/...                   advancedsettings.xml, each profile's sources, network locations and saved passwords
      Backups/<date and time - why>/... the same inside
    <another box>/Backups/...

The folder holds real passwords (Whole Box and Add-ons), so it should only be open to the owner and Kodi.
Left out: profile PINs, Trakt sign-ins (sharing one signs the other box out), what kodisettings.py leaves on each box (screen, sound, network), pictures, databases and caches.
"""
import json
import os
import re
import sqlite3
import threading
import time
import urllib.parse
import uuid
import xml.etree.ElementTree as ET

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

import kodisettings
import mods

SKIN = "skin.arctic.fuse.2"
NODES = "script.skinvariables/nodes/"
VIEWS = "script.skinvariables/{}-viewtypes.json".format(SKIN)
SKIN_SETTINGS = SKIN + "/settings.xml"
MASTER, SHARED, BACKUPS, INFO = " (Master)", "Shared Setup/", "Backups/", "setup.json"
MENUS_AND_SKIN, ADDONS, KODI, WHOLE, SOURCES = "/Menus and Skin/", "/Add-ons/", "/Kodi/", "Whole Box/", "Whole Box/Sources and Passwords/"
OWN_FILES = ("favourites.xml", "RssFeeds.xml")
VIEW_MODES = "/Folder Views/"
LOGIN_FILES = ("sources.xml", "mediasources.xml", "passwords.xml")
DATA = "special://masterprofile/addon_data/{}/".format(mods.ADDON_ID)
# only for the box it's on: kept in backups, never offered from another box
BOX_ONLY = ("service.quickswitch.harmonyhelper",)
# this add-on's own settings that travel: never the folder, the box's name or the Master switch
MOD_CHOICES = tuple(k for k in mods.SHARED if k.startswith(("mod_", "trailer_", "trickplay_"))) + ("posters_across", "notify")
LAST = DATA + "last backup/"  # the newest backup is on the box as well, for when the folder can't be reached
KEEP = 10  # backups per box
STAMP = "%Y-%m-%d %H.%M.%S"

# the skin's notes about what it has built; without them it builds again, which is what we want
BUILT = re.compile(r"^script-(skinvariables|skinviewtypes)-.*(hash|checksum|kodiprofile)$", re.I)
# saved as part of the skin, or belonging to this one box
NOT_ADDONS = ("script.skinvariables", "script.texturemaker", mods.ADDON_ID, "service.libreelec.settings", "service.coreelec.settings")
SMALL_FILES = (".xml", ".json", ".txt", ".ini", ".cfg", ".conf", ".yaml", ".yml")
SKIP_FOLDERS = re.compile(r"^(?:\.?cache.*|.*_cache|te?mp|logs?|thumb.*|database.*|blur.*|crop.*|artwork|history|backups?|packages?)$", re.I)
BIGGEST, MOST = 512 * 1024, 200
MOVING = re.compile(r"status|last|timestamp|updated|version|migrated", re.I)  # settings that change by themselves
SIGN_INS = re.compile(r"^(trakt_token|authorization)$", re.I)
LOGINS = (
    re.compile(r"(?i)\b((?:smb|nfs|s?ftps?|https?|davs?)://)[^\s\"'<>/@]*@"),
    re.compile(r"(?i)\b((?:smb|nfs|s?ftps?|https?|davs?)%3a%2f%2f)(?:(?!%2f)[^\s\"'<>/@])*?%40"),
    re.compile(r"(?i)\b((?:smb|nfs|s?ftps?|https?|davs?)%253a%252f%252f)(?:(?!%252f)[^\s\"'<>/@])*?%2540"),
)


IN_ADDRESS = re.compile(r"^([a-z]+://)[^/]*@", re.I)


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


def contents(path):
    """Read without asking if it exists first: Kodi's own list of a network folder can be a moment behind."""
    f = xbmcvfs.File(path)
    try:
        return bytes(f.readBytes())
    finally:
        f.close()


def write(path, data):
    """Write, read it back, and try again if a network folder has a hiccup. What was read back is what counts."""
    why = ""
    for wait in (0, 1, 2, 4, 8):
        if wait and xbmc.Monitor().waitForAbort(wait):
            break
        try:
            xbmcvfs.mkdirs(path.rsplit("/", 1)[0] + "/")
            f = xbmcvfs.File(path, "w")
            try:
                ok = f.write(bytearray(data)) if data else True
            finally:
                f.close()
            back = contents(path)
            if back == data:
                return
            why = "write said {}, {} of {} bytes came back".format(ok, len(back), len(data))
        except Exception as e:
            why = repr(e)
        mods.log("Trying again: {} ({})".format(no_logins(path), why), xbmc.LOGWARNING)
    raise Problem("Couldn't write to the folder:[CR]{}[CR]({})".format(no_logins(path), why))


def folders_in(folder):
    return xbmcvfs.listdir(folder)[0] if xbmcvfs.exists(folder) else []


def files_in(folder, skip=None):
    """Every file under the folder, as paths inside it."""
    if not xbmcvfs.exists(folder):
        return
    folders, names = xbmcvfs.listdir(folder)
    for name in names:
        yield name
    for sub in folders:
        if not (skip and skip.search(sub)):
            for name in files_in(folder + sub + "/", skip):
                yield sub + "/" + name


def remove(folder):
    if xbmcvfs.exists(folder):
        xbmcvfs.rmdir(folder, True)


def load_json(path):
    try:
        return json.loads(read(path) or b"{}")
    except ValueError:
        return {}


# --- this box ---
def setting(key):
    return xbmcaddon.Addon(mods.ADDON_ID).getSetting(key).strip()


def safe(name):
    return re.sub(r'[<>:"/\\|?*]', "-", name).strip(" .")


def is_master():
    return setting("is_master") == "true"


def box_name():
    return safe(setting("box_name") or xbmc.getInfoLabel("System.FriendlyName")) or "Kodi"


def sign_ins(data):
    """A profile's saved NAS sign-ins: the shared folder each one is for, and the address with the sign-in in it."""
    try:
        tree = ET.fromstring(data or b"<passwords/>")
    except ET.ParseError:
        return {}
    return {(p.findtext("from") or "").rstrip("/").lower(): p.findtext("to") or "" for p in tree.findall("path")}


def with_own_sign_ins(info, files):
    """The Master's saved sign-ins are added to what each profile here already has. The same folder in both: the Master's counts, and
    they go last, because Kodi uses the last one for the rest of that NAS. A profile only ever gets its own from the Master."""
    here, files = profiles(), dict(files)
    for name, sub in info["profiles"].items():
        place = SOURCES + sub + "/passwords.xml"
        own = read(here[name] + "passwords.xml") if name in here and place in files else None
        if own:
            try:
                theirs, mine = ET.fromstring(files[place]), ET.fromstring(own)
            except ET.ParseError:
                continue
            known = sign_ins(files[place])
            extra = [p for p in mine.findall("path") if (p.findtext("from") or "").rstrip("/").lower() not in known]
            for i, p in enumerate(extra):
                theirs.insert(i, p)
            files[place] = ET.tostring(theirs, encoding="utf-8")
    return files


def refused():
    """The folders this profile has a sign-in saved for that won't open, by name. Asking if a folder is there never changes the sign-in Kodi uses."""
    try:
        saved = [p.findtext("from") or "" for p in ET.fromstring(read("special://profile/passwords.xml") or b"<passwords/>").findall("path")]
    except ET.ParseError:
        return []
    shut = []
    for path in saved:
        path = no_logins(path).rstrip("/")
        name = path.rsplit("/", 1)[-1]
        if path.count("/") > 2 and name not in shut and not xbmcvfs.exists(path + "/"):
            shut.append(name)
    return shut


def refused_note(shut):
    return "{} can't open: {}.[CR]The sign-in saved for it is wrong, or the NAS doesn't have that folder.".format(
        xbmc.getInfoLabel("System.ProfileName"), ", ".join(shut)) if shut else ""


def has_sign_in(path):
    """Is there a sign-in saved in this profile for this address?"""
    share = "/".join(path.split("/")[:4]).lower()
    return share in sign_ins(read("special://profile/passwords.xml"))


def cant_open(path):
    me, others = xbmc.getInfoLabel("System.ProfileName"), list(profiles())
    if "://" not in path or path.startswith("special:") or len(others) < 2:
        return "Can't open the folder. Check it's there and that Kodi can sign in to it:[CR]{}".format(no_logins(path))
    others = [n for n in others if n != me]
    return ("{0} can't open the shared folder. Each profile keeps its own NAS sign-ins, and " + (
        "the one saved here was refused" if has_sign_in(path) else "this one has none saved for that address") + ".[CR]"
            "Run Get Setup from {1} with Sources and Passwords ticked, and it's put right in {0} too. If {1} can't open it either, check the NAS is on.[CR]{2}").format(
                me, " or ".join(others), no_logins(path))


def counted(say, start, end, text, i, total):
    """Keep the progress moving, without redrawing it for every file."""
    if i % 5 == 0 or i == total - 1:
        say(start + (end - start) * i // max(total, 1), "{} {} of {}".format(text, i + 1, total))


def address(path):
    """The shared folder's address, without a login. Kodi remembers a login that's inside an address and uses it for everything else on that
    NAS, even when it's wrong, so ours never has one. Kodi's own saved sign-ins open the folder."""
    path = path.replace("\\", "/")
    return IN_ADDRESS.sub(r"\1", "smb:" + path if path.startswith("//") else path)


def take_login_off(say=True):
    """Before anything opens the folder: save its address again without a login. The log only says if there was one."""
    have = setting("setup_folder")
    if not have:
        return
    found = IN_ADDRESS.match(have.replace("\\", "/")) or IN_ADDRESS.match("smb:" + have.replace("\\", "/"))
    if found:
        xbmcaddon.Addon(mods.ADDON_ID).setSetting("setup_folder", address(have))
        mods.Mods().save_shared()
    if found or say:
        mods.log("The shared folder's address had a login in it: {}".format("yes, removed" if found else "no"))


def root():
    path = address(setting("setup_folder"))
    if not path:
        raise Problem("Choose the folder first: Kodi Mods settings, Profile Sync, Shared Folder on the NAS.")
    path = path.rstrip("/") + "/"
    if not xbmcvfs.exists(path):
        raise Problem(cant_open(path))
    return path


def state(**changes):
    """What this box remembers: its id, and the ticks."""
    now = load_json(DATA + "mysetup.json")
    if changes or not now.get("id"):
        now.setdefault("id", uuid.uuid4().hex)
        now.update(changes)
        write(DATA + "mysetup.json", json.dumps(now, indent=1).encode("utf-8"))
    return now


def own_folder():
    """This box's folder, made or renamed as needed. Stops two boxes from using the same name, or both being the Master."""
    top, name, me = root(), box_name(), state()["id"]
    want, other = (name + MASTER, name) if is_master() else (name, name + MASTER)
    there = folders_in(top)
    if is_master():
        for sub in there:
            if sub.endswith(MASTER) and sub not in (want, other) and load_json(top + sub + "/box.json").get("id") != me:
                raise Problem("{} is already the Master. Switch it off there first, or leave it off here.".format(sub[:-len(MASTER)]))
    for sub in there:  # the box had another name before, or has just become the Master
        if sub != want and want not in there and load_json(top + sub + "/box.json").get("id") == me:
            if xbmcvfs.rename(top + sub, top + want) or xbmcvfs.exists(top + want + "/"):
                there = folders_in(top)
            break
    mine = top + want + "/"
    owner = load_json(mine + "box.json").get("id")
    if owner and owner != me and not xbmcgui.Dialog().yesno(
            "Is This the Same Box?", "The folder already has a box called {}.[CR]Is this that box, set up again?".format(name),
            nolabel="No", yeslabel="Yes, Same Box"):
        raise Problem("Give this box its own name first: Kodi Mods settings, Profile Sync, Name of This Box.")
    if owner != me:
        write(mine + "box.json", json.dumps({"id": me, "name": name}).encode("utf-8"))
    if is_master():
        bring_over(top, mine)
    return mine


def bring_over(top, mine):
    """A save made by Kodi Mods 1.1.0 becomes the first shared setup, and its older saves become backups."""
    old = load_json(top + INFO)
    if not old.get("profiles"):
        return
    def move(source, info, target):
        files = {}
        for name, sub in info["profiles"].items():
            for rel in files_in(source + sub + "/"):
                files[sub + MENUS_AND_SKIN + rel] = read(source + sub + "/" + rel)
        put(target, {"saved": info["saved"].replace(":", "."), "box": box_name(), "skin": info.get("skin", ""),
                     "profiles": info["profiles"], "addons": {}, "why": "Saved"}, files)
        for sub in info["profiles"].values():
            remove(source + sub + "/")
        xbmcvfs.delete(source + INFO)
    for sub in folders_in(top + "Previous Saves/"):
        info = load_json(top + "Previous Saves/" + sub + "/" + INFO)
        if info.get("profiles"):
            move(top + "Previous Saves/" + sub + "/", info, "{}{}{} - Saved/".format(mine, BACKUPS, info["saved"].replace(":", ".")))
    if xbmcvfs.exists(mine + SHARED + INFO):
        move(top, old, "{}{}{} - Saved/".format(mine, BACKUPS, old["saved"].replace(":", ".")))
    else:
        move(top, old, mine + SHARED)
    if not any(True for _ in files_in(top + "Previous Saves/")):
        remove(top + "Previous Saves/")


def master():
    """The Master's folder and name, or nothing."""
    top = root()
    for sub in folders_in(top):
        if sub.endswith(MASTER) and xbmcvfs.exists(top + sub + "/" + SHARED + INFO):
            return top + sub + "/", sub[:-len(MASTER)]
    return None, ""


PLANNED = {}  # while a new box is being set up: the profiles it's about to have


def this_profile():
    return next(iter(PLANNED)) if PLANNED else xbmc.getInfoLabel("System.ProfileName")


def profiles():
    """Name and folder of each profile on this box."""
    if PLANNED:
        return dict(PLANNED)
    tree = ET.fromstring(read("special://masterprofile/profiles.xml") or b"<profiles/>")
    found = {}
    for p in tree.findall("profile"):
        folder = p.findtext("directory") or ""
        if "://" not in folder:
            folder = "special://masterprofile/" + folder
        found[p.findtext("name") or ""] = folder.rstrip("/") + "/"
    return found or {xbmc.getInfoLabel("System.ProfileName"): "special://profile/"}


def installed():
    """Id and name of every installed add-on."""
    answer = json.loads(xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "Addons.GetAddons",
                                                         "params": {"enabled": "all", "properties": ["name"]}})))
    return {a["addonid"]: re.sub(r"\[/?(?:COLOR|B|I|LIGHT|UPPERCASE|LOWERCASE|CAPITALIZE)[^\]]*\]", "", a["name"])
            for a in answer.get("result", {}).get("addons", [])}


# --- what a setup is made of ---
def skin_files(data):
    """Inside a profile's addon_data."""
    for folder in (NODES + SKIN + "/", NODES + "dynamic/"):
        for name in files_in(data + folder):
            if name.lower().endswith(".json"):
                yield folder + name
    for name in folders_in(data + "script.texturemaker/"):  # the highlight colours, drawn as pictures
        if name.startswith("ArcticFuse2"):
            for f in files_in(data + "script.texturemaker/" + name + "/"):
                yield "script.texturemaker/" + name + "/" + f
    for name in (VIEWS, SKIN_SETTINGS):
        if xbmcvfs.exists(data + name):
            yield name


def stays_here(addon):
    """An add-on with this file in it asks for its settings never to leave the box."""
    return xbmcvfs.exists("special://home/addons/{}/resources/not-shared".format(addon))


def addon_files(folder):
    names = [n for n in files_in(folder, SKIP_FOLDERS) if n != "status.json" and n.lower().endswith(SMALL_FILES) and not re.search(r'[<>:"|?*\\]', n)]
    return [n for n in names if xbmcvfs.Stat(folder + n).st_size() <= BIGGEST][:MOST]


def kodi_files(home):
    """A profile's favourites, news feeds, small playlists and its own library lists."""
    for name in OWN_FILES:
        if xbmcvfs.exists(home + name):
            yield name
    names = [n for n in files_in(home + "playlists/") if n.lower().endswith((".xsp", ".m3u", ".m3u8", ".pls")) and not re.search(r'[<>:"|?*\\]', n)]
    for name in [n for n in names if xbmcvfs.Stat(home + "playlists/" + n).st_size() <= BIGGEST][:MOST]:
        yield "playlists/" + name
    for name in [n for n in files_in(home + "library/") if n.lower().endswith(".xml") and not re.search(r'[<>:"|?*\\]', n)][:MOST]:
        yield "library/" + name


def folder_views(home):
    """The view and sort order chosen in each folder: the name of Kodi's little database and a copy of it."""
    names = sorted(n for n in files_in(home + "Database/") if re.match(r"ViewModes\d+\.db$", n))
    if not names:
        return None, None
    temp = xbmcvfs.translatePath("special://temp/kodimods-views.db")
    try:
        if os.path.exists(temp):
            os.remove(temp)
        source, copy = sqlite3.connect("file:{}?mode=ro".format(urllib.parse.quote(xbmcvfs.translatePath(home + "Database/" + names[-1]))), uri=True), sqlite3.connect(temp)
        try:
            source.backup(copy)
        finally:
            source.close()
            copy.close()
        with open(temp, "rb") as f:
            return names[-1], f.read()
    except (sqlite3.Error, OSError):
        return None, None
    finally:
        if os.path.exists(temp):
            os.remove(temp)


def without(data, pattern):
    """A settings file without the settings whose names match."""
    tree = ET.fromstring(data)
    for s in list(tree):
        if pattern.match(s.get("id", "")):
            tree.remove(s)
    return ET.tostring(tree, encoding="utf-8")


def level_of(data):
    """Basic, Standard, Advanced or Expert, as Kodi's number."""
    found = re.search(rb"<settinglevel>(\d)</settinglevel>", data or b"")
    return int(found.group(1)) if found else None


def cleaned(rel, data):
    if rel.endswith(".json"):
        text = no_logins(data.decode("utf-8-sig"))
        json.loads(text)
        return text.encode("utf-8")
    if rel == SKIN_SETTINGS:
        return without(no_logins(data.decode("utf-8-sig")).encode("utf-8"), BUILT)
    return data


def collect(why, say):
    """Everything this box has, as the description and a dict of files."""
    import newbox
    names, files, found, addons = installed(), {}, {}, {}
    for i, (name, home) in enumerate(profiles().items()):
        say(5 + 10 * i, "Reading " + name)
        sub, data = safe(name) or "Profile", home + "addon_data/"
        found[name] = sub
        for rel in skin_files(data):
            files[sub + MENUS_AND_SKIN + rel] = cleaned(rel, read(data + rel))
        for addon in sorted(folders_in(data)):
            if addon in names and addon not in NOT_ADDONS and not addon.startswith(("skin.", "resource.")) and not stays_here(addon):
                for rel in addon_files(data + addon + "/"):
                    content = read(data + addon + "/" + rel)
                    if rel == "settings.xml":
                        try:
                            content = without(content, SIGN_INS)
                        except ET.ParseError:
                            continue
                    files[sub + ADDONS + addon + "/" + rel] = content
                    addons[addon] = names[addon]
        settings = kodisettings.collect(read(home + "guisettings.xml"), name == this_profile())
        if settings:
            files[sub + KODI + kodisettings.FILE] = settings
        if why != "Shared":  # sound, screen and refresh rate: only ever put back on the box they came from
            files[sub + KODI + kodisettings.OWN] = kodisettings.own(read(home + "guisettings.xml"), name == this_profile())
        for rel in kodi_files(home):
            files[sub + KODI + rel] = read(home + rel)
        view_name, views = folder_views(home)
        if views:
            files[sub + VIEW_MODES + view_name] = views
        for rel in LOGIN_FILES:
            if xbmcvfs.exists(home + rel):
                files[SOURCES + sub + "/" + rel] = read(home + rel)
    if xbmcvfs.exists("special://masterprofile/advancedsettings.xml"):
        files[WHOLE + "advancedsettings.xml"] = read("special://masterprofile/advancedsettings.xml")
    if not any(NODES + SKIN in rel for rel in files):
        raise Problem("No Arctic Fuse 2 menus were found on this box, so nothing was saved.")
    return {"saved": time.strftime(STAMP), "box": box_name(), "skin": xbmcaddon.Addon(SKIN).getAddonInfo("version"),
            "made_by": xbmcaddon.Addon(mods.ADDON_ID).getAddonInfo("version"), "profiles": found, "addons": addons, "addon_names": {i: names[i] for i in rows_from(files) if i in names}, "why": why, "whole": True, "mods": {k: setting(k) for k in MOD_CHOICES},
            "kodi": newbox.kodi_version(), "box_profiles": newbox.describe(), "chosen_addons": newbox.added_by_hand()}, files


def put(folder, info, files, say=None, start=0, end=0):
    remove(folder)
    for i, (rel, data) in enumerate(files.items()):
        if say and i % 10 == 0:
            say(start + (end - start) * i // len(files), "Saving {} of {}".format(i + 1, len(files)))
        write(folder + rel, data)
    info = dict(info, files={rel: len(data) for rel, data in files.items()})
    write(folder + INFO, json.dumps(info, indent=1, sort_keys=True).encode("utf-8"))  # last: no setup.json means it isn't finished


def load(folder, say=None, text="", end=18):
    info = load_json(folder + INFO)
    if not info.get("profiles"):
        raise Problem("There's no finished setup in there.")
    # go by the setup's own list: Kodi can remember an old listing of a network folder, and quietly miss what's new in it
    sizes, files = info.pop("files", None) or {}, {}
    names = sorted(sizes) or [n for n in files_in(folder) if n != INFO]
    for i, rel in enumerate(names):
        if say:
            counted(say, 5, end, text, i, len(names))
        files[rel] = contents(folder + rel) if sizes else read(folder + rel)
        if sizes and len(files[rel]) != sizes[rel]:
            mods.log("Not all of a shared file could be read: {}".format(rel), xbmc.LOGWARNING)
            files[rel] = None
    if None in files.values():
        raise Problem("Part of the setup couldn't be read, so nothing was changed.")
    return info, files


def older(theirs, ours):
    """Was the setup shared by an earlier Kodi Mods? The last number doesn't matter: those are only small fixes."""
    number = lambda v: [int(n) for n in re.findall(r"\d+", v or "0")[:2]]
    return number(theirs) < number(ours)


def nice(saved):
    """2026-12-29 07.29.30 -> 29/12/2026 7:29 AM"""
    try:
        t = time.strptime(saved, STAMP)
    except ValueError:
        return saved
    return "{:02d}/{:02d}/{} {}:{:02d} {}".format(t.tm_mday, t.tm_mon, t.tm_year, t.tm_hour % 12 or 12, t.tm_min, "PM" if t.tm_hour > 11 else "AM")


# --- backups ---
def backups(mine):
    return sorted((b for b in folders_in(mine + BACKUPS) if xbmcvfs.exists(mine + BACKUPS + b + "/" + INFO)), reverse=True)


def tidy(mine):
    for old in backups(mine)[KEEP:]:
        remove(mine + BACKUPS + old + "/")


def back_up(mine, why, say, start=20, end=95):
    info, files = collect(why, say)
    put(LAST, info, files)
    if mine:
        try:
            put("{}{}{} - {}/".format(mine, BACKUPS, info["saved"], why), info, files, say, start, end)
            tidy(mine)
        except Problem as e:
            mods.log(str(e).replace("[CR]", " "), xbmc.LOGERROR)
            if why == "Backup" or not xbmcgui.Dialog().yesno(
                    "Carry On?", "The backup couldn't be put in the folder, but there's a full one on this box, and Go Back to a Backup can use it.",
                    nolabel="Stop", yeslabel="Carry On"):
                raise
    return info


def summary(info):
    lines = ["Profiles: " + ", ".join(info["profiles"])]
    if info["addons"]:
        lines.append("Add-ons: {}".format(len(info["addons"])))
    return "[CR]".join(lines)


def do_backup(say):
    info = back_up(own_folder(), "Backup", say)
    return "This box is backed up.[CR]{}".format(summary(info))


# --- share ---
def do_share(say):
    if not is_master():
        raise Problem("Only the Master can share its setup. Switch on This Is the Master first, on the box you make your changes on.")
    mine = own_folder()
    info, files = collect("Shared", say)
    if xbmcvfs.exists(mine + SHARED + INFO):
        say(30, "Keeping the last one as a backup")
        old, old_files = load(mine + SHARED)
        put("{}{}{} - Shared/".format(mine, BACKUPS, old["saved"]), old, old_files)
        tidy(mine)
    put(mine + SHARED, info, files, say, 50, 98)
    return "Your setup is shared, and the other boxes can pick it up.[CR]{}".format(summary(info))


# --- what isn't the same as the Master ---
# the skin and its helpers change these by themselves
RESTLESS = re.compile(r"^(?:script-skin|skinvariables|shortcuts\.rebuild|tmdbhelper\.(?:service|blur|monitor)|startup\.|skin\.firstrun|kodimods)", re.I)


def in_settings(data):
    """Id and value of everything that's set. Off, empty and never set are the same thing."""
    try:
        found = {(s.get("id") or "").lower(): s.text or "" for s in ET.fromstring(data or b"<settings/>").iter("setting")}
    except ET.ParseError:
        return {}
    return {k: v for k, v in found.items() if v not in ("", "false") and not RESTLESS.match(k) and not BUILT.match(k)}


def plainly(key):
    """A skin setting's id, in words where it's a well-known one."""
    hub = re.match(r"hub\.(home|\d+)\.(\w+)", key)
    if hub:
        what = {"label": "Name", "disablesubmenu": "Type", "enabledetailedinformation": "Details", "disablespotlight": "Spotlight", "spotlight": "Spotlight"}
        return "Hub {} {}".format(hub.group(1).title(), what.get(hub.group(2), hub.group(2)))
    if "color.name" in key:
        return "Colours"
    if "background.image" in key:
        return "Background"
    return key


def as_json(data):
    try:
        return json.loads(no_logins((data or b"null").decode("utf-8-sig")))
    except ValueError:
        return None


def places(data):
    """The folders in sources.xml or mediasources.xml, without their pictures."""
    try:
        tree = ET.fromstring(data or b"<sources/>")
    except ET.ParseError:
        return set()
    return {(kind.tag, s.findtext("name") or "", tuple(p.text or "" for p in s.findall("path"))) for kind in tree for s in kind.findall("source")} | {
        l.text or "" for l in tree.iter("location")}


def unlike(info, files):
    """What on this box isn't the same as in the setup: the tick it belongs to, then each profile and what's different there."""
    here, found, names = profiles(), {}, installed()
    levels = {p.get("name"): p for p in info.get("box_profiles", {}).get("profiles", [])}
    ours = {p.findtext("name"): p for p in ET.fromstring(read("special://masterprofile/profiles.xml") or b"<profiles/>").findall("profile")}

    def note(key, profile, what):
        if what:
            found.setdefault(key, {}).setdefault(profile, []).extend(sorted(what))

    for name, sub in info["profiles"].items():
        if name not in here:
            continue
        home, data = here[name], here[name] + "addon_data/"
        mine = {f[len(sub + MENUS_AND_SKIN):]: d for f, d in files.items() if f.startswith(sub + MENUS_AND_SKIN)}
        layout = {r for r in mine if r.startswith(NODES) or r == VIEWS}
        if layout:
            extra = {r for r in skin_files(data) if r.startswith(NODES)} - layout
            note("menus", name, {r.rsplit("/", 1)[1].replace("skinvariables-shortcut-", "") for r in layout if as_json(mine[r]) != as_json(read(data + r))} |
                 {r.rsplit("/", 1)[1].replace("skinvariables-shortcut-", "") + " (extra here)" for r in extra})
        theirs, now = in_settings(mine.get(SKIN_SETTINGS)), in_settings(read(data + SKIN_SETTINGS))
        note("skin", name, {plainly(k) for k in set(theirs) | set(now) if theirs.get(k) != now.get(k)} | {
            r.rsplit("/", 1)[1] for r in set(mine) - layout - {SKIN_SETTINGS} if not xbmcvfs.exists(data + r)})
        for f, d in files.items():
            rel = f[len(sub):]
            if not f.startswith(sub + "/") and not f.startswith(SOURCES + sub + "/"):
                continue
            if rel == KODI + kodisettings.FILE:
                own = read(home + "guisettings.xml")
                wanted, _ = kodisettings.without_web(kodisettings.wanted(d, names), kodisettings.password_in(own))
                now = json.loads(kodisettings.collect(own, name == this_profile()) or b"{}")
                off = {k for k, v in wanted.items() if (v or "") != (now.get(k) or "")}
                there = levels.get(name, {})
                if there.get("level") is not None and there["level"] != level_of(own):
                    off.add("Basic to Expert")
                if name in ours and any((ours[name].findtext(flag) or v) != v for flag, v in there.get("flags", {}).items()):
                    off.add("what the profile may open")
                note("kodi", name, off)
            elif rel.startswith(KODI) and rel != KODI + kodisettings.OWN and read(home + rel[len(KODI):]) != d:
                note("own", name, {rel.rsplit("/", 1)[1]})
            elif rel.startswith(ADDONS):
                addon, _, inside = rel[len(ADDONS):].partition("/")
                if addon in names and addon not in NOT_ADDONS + BOX_ONLY:
                    now = read(data + rel[len(ADDONS):])
                    if inside == "settings.xml":
                        new, old = changed_settings(d), changed_settings(now or b"<settings/>")
                        note("addon:" + addon, name, {k for k in set(new) | set(old) if (new.get(k) or "") != (old.get(k) or "")})
                    elif now is None:
                        note("addon:" + addon, name, {inside})
            elif f == SOURCES + sub + "/passwords.xml":
                now = sign_ins(read(home + "passwords.xml"))
                note("sources", name, {no_logins(k) + " sign-in" for k, v in sign_ins(d).items() if now.get(k) != v})
            elif f.startswith(SOURCES + sub + "/"):
                now = places(read(home + f.rsplit("/", 1)[1]))
                note("sources", name, {(p if isinstance(p, str) else p[1]) for p in places(d) - now})
    if WHOLE + "advancedsettings.xml" in files and files[WHOLE + "advancedsettings.xml"] != read("special://masterprofile/advancedsettings.xml"):
        note("advanced", "", {"advancedsettings.xml"})
    note("mods", "", {k for k, v in mod_choices(info).items() if setting(k) != v})
    return found


def not_here(info, files):
    """Add-ons the Master has that this box doesn't, by name."""
    names = installed()
    every = dict(info.get("chosen_addons", {}), **info.get("addons", {}))
    every.update({i: info.get("addon_names", {}).get(i, i) for i in rows_from(files) if i not in every})
    return sorted({n for i, n in every.items() if i not in names and i not in NOT_ADDONS + BOX_ONLY}, key=str.lower)


TITLES = {"menus": "Menus and Rows", "skin": "Arctic Fuse Settings", "kodi": "Kodi Settings", "own": "Favourites and Playlists", "sources": "Sources and Passwords",
          "mods": "Kodi Mods Settings", "advanced": "Advanced Settings"}


def in_words(info, found, missing):
    lines = []
    for profile in list(info["profiles"]) + [""]:
        parts = [(TITLES.get(key) or info["addons"].get(key.split(":", 1)[-1], key), who[profile]) for key, who in found.items() if profile in who]
        if profile and profile not in profiles():
            lines.append("[B]{}[/B][CR]This profile isn't on this box.".format(profile))
        elif parts or profile:
            lines.append("[B]{}[/B][CR]{}".format(profile or "The Whole Box", "[CR]".join(
                "{}: {}{}".format(t, ", ".join(no_logins(str(w)) for w in what[:8]), " and {} more".format(len(what) - 8) if len(what) > 8 else "")
                for t, what in parts) or "Everything matches."))
    if missing:
        lines.append("[B]Not Installed Here[/B][CR]" + ", ".join(missing))
    return "[CR][CR]".join(lines)


NEW_SETUP = "The New Setup Is On and Matches"


def still_unlike():
    """After a setup went on: whether anything didn't take, or None if the folder couldn't be opened to look. The details go in the log."""
    try:
        folder, _ = master()
        if not folder:
            return None
        info, files = load(folder + SHARED)
        found = unlike(info, files)
    except Problem as e:
        mods.log("Couldn't check the new setup: {}".format(str(e).replace("[CR]", " ")), xbmc.LOGWARNING)
        return None
    if found:
        mods.log("Didn't match after the setup went on: {}".format(no_logins(json.dumps(found))), xbmc.LOGWARNING)
    return bool(found)


def do_check(say):
    if is_master():
        raise Problem("This box is the Master. Run this on one of the others.")
    say(2, "Trying the Saved Sign-Ins")
    shut = refused()
    mods.log("Saved sign-ins that were refused: {}".format(", ".join(shut) or "none"))
    try:
        folder, name = master()
    except Problem as e:
        raise Problem("[CR]".join(t for t in (str(e), refused_note(shut)) if t))
    if not folder:
        raise Problem("There's no shared setup yet. On the Master, press Share My Setup.")
    say(5, "Reading")
    info, files = load(folder + SHARED, say, "Reading", 70)
    say(75, "Comparing")
    found, missing = unlike(info, files), not_here(info, files)
    mods.log("Not the same as the Master: {}. Not installed: {}".format({k: {p: len(w) for p, w in v.items()} for k, v in found.items()}, missing))
    if not found and not missing and not shut:
        return "Everything on this box matches the setup {} shared on {}.".format(name, nice(info["saved"]))
    say(100, "Done")
    xbmcgui.Dialog().textviewer("Compared with {}, Shared {}".format(name, nice(info["saved"])), "[CR][CR]".join(
        t for t in ("[B]Refused by the NAS[/B][CR]" + refused_note(shut) if shut else "", in_words(info, found, missing)) if t))
    return ""


# --- choosing what to take ---
def changed_settings(data):
    """The settings somebody changed from the add-on's own defaults."""
    try:
        return {s.get("id"): (s.text if s.text is not None else s.get("value")) or "" for s in ET.fromstring(data)
                if s.get("default") != "true" and not SIGN_INS.match(s.get("id", "")) and not MOVING.search(s.get("id", ""))}
    except ET.ParseError:
        return {}


def offline_here():
    import offline
    return offline.possible()


def items(info, files, all_on, new=False):
    """What can be ticked: key, name, note, ticked. And the add-ons that aren't on this box."""
    here, names, remembered = profiles(), installed(), state().get("ticks", {})
    subs = {sub: here[name] for name, sub in info["profiles"].items() if name in here}
    ours = [f for f in files if f.split("/", 1)[0] in subs]
    out, missing = [], []

    off = {} if all_on or new else unlike(info, files)

    def add(key, name, note, ticked):
        """What isn't the same as the Master is always ticked, whatever was chosen last time."""
        who = [w for w in off.get(key, {}) if w]
        if key in off:
            note = "Not the Same in " + " or ".join(who) if who and len(who) < len(subs) else "Not the Same Here"
        elif not all_on and not new:
            note = "The Same Here"
        out.append((key, name, note, True if all_on or new or key in off else remembered.get(key, ticked)))

    if any(MENUS_AND_SKIN + NODES in f for f in ours):
        add("menus", "Menus, Rows and Views", "Your Home Screen", True)
    if any(f.endswith(MENUS_AND_SKIN + SKIN_SETTINGS) for f in ours):
        add("skin", "Arctic Fuse Settings", "Colours and More", True)
    if any(f.endswith(KODI + kodisettings.FILE) for f in ours):
        add("kodi", "Kodi Settings", "Lists, Library, Subtitles and Control", True)
    if all_on and offline_here() and any(f.endswith(KODI + kodisettings.OWN) for f in ours):
        add("hardware", "This Box's Sound and Screen", "And Its Other Own Settings", True)
    if any(KODI in f and not f.endswith((KODI + kodisettings.FILE, KODI + kodisettings.OWN)) for f in ours):
        add("own", "Favourites, News Feeds and Playlists", "Each Profile's Own", True)
    if out and mod_choices(info):
        add("mods", "Kodi Mods Settings", "Switches and Choices", True)
    if new:
        add("region", "Region and Weather", "Dates, Celsius and Add Source", True)
    for addon, name in sorted(info["addons"].items(), key=lambda a: a[1].lower()):
        if addon in NOT_ADDONS or (addon in BOX_ONLY and not all_on):
            continue
        theirs = [f for f in ours if ADDONS + addon + "/" in f]
        if addon not in names:
            missing.append(name)
        elif theirs:
            add("addon:" + addon, name, "Add-on Settings", False)
    logins = {f.split("/")[2] for f in files if f.startswith(SOURCES) and f.split("/")[2] in subs}
    if logins:
        add("sources", "Sources and Passwords", "With Logins", False)
    if WHOLE + "advancedsettings.xml" in files:
        add("advanced", "Advanced Settings", "With Database Login", False)
    elif all_on and info.get("whole") and xbmcvfs.exists("special://masterprofile/advancedsettings.xml"):
        add("no advanced", "Advanced Settings", "There Were None Then", False)
    return out, missing


def rows_from(files):
    """Ids of the add-ons the menus have rows from."""
    wanted = set()
    for f, d in files.items():
        if MENUS_AND_SKIN + NODES in f:
            wanted.update(i.decode("ascii") for i in re.findall(rb"plugin(?:://|%3a%2f%2f)([a-z0-9._-]+)", d or b"", re.I))
    return sorted(wanted)


def choose(title, info, files, all_on=False, new=False):
    rows, missing = items(info, files, all_on, new)
    if not rows:
        raise Problem("None of its profiles are on this box: {}.[CR]Add them in Settings, Profiles with exactly those names, then try again.".format(
            ", ".join(info["profiles"])))
    picked = xbmcgui.Dialog().multiselect(
        title, ["{}  -  {}".format(name, note) for _, name, note, _ in rows] + ["{}  -  Not Installed Here".format(n) for n in missing],
        preselect=[i for i, r in enumerate(rows) if r[3]])
    picked = [i for i in picked or [] if i < len(rows)]
    if not picked:
        return None, ""
    absent = [n for n in info["profiles"] if n not in profiles()]
    notes = []
    if missing:
        notes.append("Not installed on this box, so left out: {}.".format(", ".join(missing)))
    if absent:
        notes.append("Profile not on this box, so left out: {}.".format(", ".join(absent)))
    names = installed()
    empty = [i for i in rows_from(files) if i not in names] if "menus" in [rows[i][0] for i in picked] else []
    if empty:
        notes.append("Some rows will be empty until you install: {}.".format(", ".join(info.get("addon_names", {}).get(i, i) for i in empty)))
    if not all_on and not new:
        state(ticks={r[0]: i in picked for i, r in enumerate(rows)})
    return [rows[i][0] for i in picked], "[CR]".join(notes)


# --- putting a setup on ---
def mod_choices(info):
    """The Kodi Mods settings in a setup that this version knows about."""
    return {k: v for k, v in info.get("mods", {}).items() if k in MOD_CHOICES and v}


def use_mod_choices(info):
    """The service sees the change and puts the right skin files in place, or does it after the restart."""
    addon = xbmcaddon.Addon(mods.ADDON_ID)
    for key, value in mod_choices(info).items():
        if addon.getSetting(key) != value:
            addon.setSetting(key, value)
    mods.Mods().save_shared()


def quoted(value):
    return '"{}"'.format(value.replace("\\", "\\\\").replace('"', '\\"'))


def live_settings(data, tick=lambda i, total: None):
    """The profile in use: Kodi holds its skin settings in memory and would write over the file, so set them one by one."""
    wanted = {s.get("id"): (s.get("type"), s.text or "") for s in ET.fromstring(data)}
    now = {s.get("id"): (s.get("type"), s.text or "") for s in ET.fromstring(
        read("special://profile/addon_data/" + SKIN_SETTINGS) or b"<settings/>")}
    every = sorted(set(wanted) | set(now), key=str)
    for i, key in enumerate(every):
        tick(i, len(every))
        kind, value = wanted.get(key, (now.get(key, ("string", ""))[0], ""))
        if kind == "bool":
            xbmc.executebuiltin("Skin.{}({})".format("SetBool" if value == "true" else "Reset", key), True)
        elif value:
            if xbmc.getInfoLabel("Skin.String({})".format(key)) != value:
                xbmc.executebuiltin("Skin.SetString({},{})".format(key, quoted(value)), True)
        else:
            xbmc.executebuiltin("Skin.Reset({})".format(key), True)


def rebuild(menus, say):
    """The skin doesn't say how far it is, so count the seconds while it works."""
    done, began = threading.Event(), time.time()

    def count():
        while not done.wait(1):
            seconds = int(time.time() - began)
            say(min(76 + seconds // 5, 88), "Building the Menus, {} Second{}".format(seconds, "" if seconds == 1 else "s"))

    ticker = threading.Thread(target=count, daemon=True)
    home = xbmcgui.Window(10000)
    home.setProperty("KodiMods.Building", "true")  # so the small box doesn't jump across the screen
    ticker.start()
    try:
        build_menus(menus)
    finally:
        home.clearProperty("KodiMods.Building")
        done.set()
        ticker.join()


def build_menus(menus):
    """Make the skin build its menus and views again from the files, instead of the menu it holds in memory."""
    home, monitor = xbmcgui.Window(10000), xbmc.Monitor()
    for name in menus:
        home.clearProperty("SkinVariables.ShortcutsNode.{}-{}".format(SKIN, name))
    xbmc.executebuiltin("RunScript(script.skinvariables,action=buildviews,force=true,no_reload=true)", True)
    monitor.waitForAbort(3)
    xbmc.executebuiltin("Skin.Reset(script-skinvariables-generator-hash)", True)
    xbmc.executebuiltin("Skin.SetString(Shortcuts.RebuildDateTime,{})".format(time.strftime("%Y-%m-%d_%H:%M:%S")), True)
    mods.wait_until_awake(monitor)
    xbmc.executebuiltin("ReloadSkin()", True)
    for _ in range(60):  # it notes the hash when it has built them
        if monitor.waitForAbort(1) or xbmc.getInfoLabel("Skin.String(script-skinvariables-generator-hash)"):
            break
    monitor.waitForAbort(6)


def keep_sign_ins(new, now):
    """The new settings, with this box's own Trakt sign-in left in place."""
    tree = ET.fromstring(new)
    try:
        for s in ET.fromstring(now or b"<settings/>"):
            if SIGN_INS.match(s.get("id", "")):
                tree.append(s)
    except ET.ParseError:
        pass
    return ET.tostring(tree, encoding="utf-8")


def plan(info, files, picked, extra=None):
    """The same as put_on, as a list for when Kodi is closed. Nothing is changed yet."""
    import newbox
    import offline
    todo, here = offline.Plan(), profiles()
    del NO_PASSWORD[:]
    levels = {p.get("name"): p.get("level") for p in info.get("box_profiles", {}).get("profiles", [])}
    for name, sub in info["profiles"].items():
        if name not in here:
            continue
        home, data = here[name], here[name] + "addon_data/"
        mine = {f[len(sub + MENUS_AND_SKIN):]: d for f, d in files.items() if f.startswith(sub + MENUS_AND_SKIN)}
        layout = {r: d for r, d in mine.items() if r.startswith(NODES) or r == VIEWS}
        if "menus" in picked and layout:
            for rel in skin_files(data):
                if rel.startswith(NODES) and rel not in layout:
                    todo.delete(data + rel)
            for rel, d in layout.items():
                todo.write(data + rel, cleaned(rel, d))
            if "skin" not in picked and xbmcvfs.exists(data + SKIN_SETTINGS):  # so the skin builds the menus when it's next opened
                todo.write(data + SKIN_SETTINGS, without(read(data + SKIN_SETTINGS), BUILT))
            for f, d in files.items():
                if f.startswith(sub + VIEW_MODES) and re.match(r"ViewModes\d+\.db$", f.rsplit("/", 1)[1]):
                    db = home + "Database/" + f.rsplit("/", 1)[1]
                    todo.write(db, d)
                    for tail in ("-journal", "-wal", "-shm"):
                        todo.delete(db + tail)
        if "skin" in picked:
            for rel, d in mine.items():
                if rel not in layout:
                    todo.write(data + rel, cleaned(rel, d))
        for f, d in files.items():
            if f.startswith(sub + ADDONS):
                rel = f[len(sub + ADDONS):]
                if "addon:" + rel.split("/", 1)[0] in picked:
                    todo.write(data + rel, keep_sign_ins(d, read(data + rel)) if rel.endswith("/settings.xml") else d)
            elif f == sub + KODI + kodisettings.FILE:
                if "kodi" in picked:
                    settings, waits = kodisettings.without_web(kodisettings.wanted(d, installed()), kodisettings.password_in(read(home + "guisettings.xml")))
                    if waits:
                        NO_PASSWORD.append(name)
                    todo.settings(home + "guisettings.xml", settings, levels.get(name))
            elif f == sub + KODI + kodisettings.OWN:
                if "hardware" in picked:
                    todo.settings(home + "guisettings.xml", kodisettings.own_wanted(d))
            elif f.startswith(sub + KODI) and "own" in picked:
                todo.write(home + f[len(sub + KODI):], d)
            elif f.startswith(SOURCES + sub + "/") and "sources" in picked:
                todo.write(home + f.rsplit("/", 1)[1], d)
    if "advanced" in picked and WHOLE + "advancedsettings.xml" in files:
        todo.write("special://masterprofile/advancedsettings.xml", files[WHOLE + "advancedsettings.xml"])
    if "no advanced" in picked:
        todo.delete("special://masterprofile/advancedsettings.xml")
    if "kodi" in picked and not PLANNED:
        flags = {p["name"]: {f: v for f, v in p.get("flags", {}).items() if f in newbox.FLAGS and re.match(r"(true|false|\d+)$", v or "")}
                 for p in info.get("box_profiles", {}).get("profiles", []) if p.get("name") in here and p.get("name") in info["profiles"]}
        if flags:
            todo.flags(flags)
    return todo


def put_on(info, files, picked, say):
    """Returns what Kodi has to restart for, or nothing."""
    here, current = profiles(), this_profile()
    later, menus, live_ones = [], [], {}
    del NO_PASSWORD[:]
    wanted = [(name, sub) for name, sub in info["profiles"].items() if name in here]
    for nth, (name, sub) in enumerate(wanted):
        low, high = 56 + 20 * nth // len(wanted), 56 + 20 * (nth + 1) // len(wanted)
        home = here[name]
        data = home + "addon_data/"
        say(low, "Putting in " + name)
        mine = {f[len(sub + MENUS_AND_SKIN):]: d for f, d in files.items() if f.startswith(sub + MENUS_AND_SKIN)}
        layout = {r: d for r, d in mine.items() if r.startswith(NODES) or r == VIEWS}
        if "menus" in picked and layout:
            for rel in list(skin_files(data)):
                if rel.startswith(NODES) and rel not in layout:
                    xbmcvfs.delete(data + rel)
            for rel, d in layout.items():
                write(data + rel, cleaned(rel, d))
            if name == current:
                menus = [r.rsplit("/", 1)[1] for r in layout if r.startswith(NODES + SKIN)]
            elif xbmcvfs.exists(data + SKIN_SETTINGS):  # so the skin builds this profile's menus when it's next opened
                write(data + SKIN_SETTINGS, without(read(data + SKIN_SETTINGS), BUILT))
        if "skin" in picked:
            for i, (rel, d) in enumerate(mine.items()):
                counted(say, low, (low + high) // 2, name + ",", i, len(mine))
                if rel == SKIN_SETTINGS and name == current:
                    live_settings(cleaned(rel, d), lambda n, total: counted(say, (low + high) // 2, high, name + ", Setting", n, total))
                    menus = menus or [r.rsplit("/", 1)[1] for r in skin_files(data) if r.startswith(NODES + SKIN)]
                elif rel not in layout:
                    write(data + rel, cleaned(rel, d))
        for f, d in files.items():
            if f.startswith(sub + ADDONS):
                rel = f[len(sub + ADDONS):]
                if "addon:" + rel.split("/", 1)[0] in picked:
                    later.append((data + rel, d))
            elif f == sub + KODI + kodisettings.FILE:
                if "kodi" in picked:
                    own = read(home + "guisettings.xml")
                    live = kodisettings.live() if name == current else {}
                    password = live[kodisettings.PASSWORD][1] if kodisettings.PASSWORD in live else kodisettings.password_in(own)
                    settings, waits = kodisettings.without_web(kodisettings.wanted(d, installed()), password)
                    if waits:
                        NO_PASSWORD.append(name)
                    if name == current and not PLANNED or home.rstrip("/") == "special://masterprofile" and PLANNED:
                        live_ones = settings
                    else:
                        write(home + "guisettings.xml", kodisettings.put_file(own, settings))
            elif f.startswith(sub + KODI) and f != sub + KODI + kodisettings.OWN and "own" in picked:
                later.append((home + f[len(sub + KODI):], d))
            elif f.startswith(SOURCES + sub + "/") and "sources" in picked:
                later.append((home + f.rsplit("/", 1)[1], d))
    if "advanced" in picked and WHOLE + "advancedsettings.xml" in files:
        later.append(("special://masterprofile/advancedsettings.xml", files[WHOLE + "advancedsettings.xml"]))
    if "no advanced" in picked:
        xbmcvfs.delete("special://masterprofile/advancedsettings.xml")
    if live_ones:
        say(76, "Kodi Settings")
        mods.log("Kodi settings changed in this profile: {}".format(kodisettings.put_live(live_ones)))
    if menus:
        say(76, "Building the Menus")
        rebuild(menus, say)
    for i, (path, d) in enumerate(later):  # last, just before the restart, so nothing that's running writes over them
        counted(say, 89, 99, "Add-on Settings,", i, len(later))
        write(path, keep_sign_ins(d, read(path)) if path.endswith("/settings.xml") else d)
    if "mods" in picked:
        use_mod_choices(info)
    parts = []  # what the restart is for
    if any(p.startswith("addon:") for p in picked):
        parts.append("the add-on settings")
    if "own" in picked:
        parts.append("the favourites")
    if "kodi" in picked:
        parts.append("the Kodi settings")
    if "sources" in picked:
        parts.append("the logins")
    if "advanced" in picked or "no advanced" in picked:
        parts.append("the advanced settings")
    return " and ".join(", ".join(parts).rsplit(", ", 1)) if later or "no advanced" in picked or "kodi" in picked else ""


NO_PASSWORD = []  # profiles whose web server is on for the Master, but has no password here


def password_note():
    return "" if not NO_PASSWORD else (
        "[CR][CR]The web server was left as it was in {}, because its password doesn't travel. In Settings, Services, Control, type a password, then switch on remote control via HTTP.[CR][CR]".format(
            " and ".join(NO_PASSWORD)))


def finish(done, short, restart, what):
    what += password_note()
    if not restart:
        return done
    state(tell=short)
    xbmcgui.Dialog().ok("Setup Done, Restart Needed", "{} Press OK to restart Kodi, so {} start working.".format(what, restart))
    xbmc.executebuiltin("RestartApp")
    return ""


def close_and_put_on(info, files, picked, say, what, short):
    """On LibreELEC and CoreELEC: everything goes in while Kodi is closed. True if that isn't possible here, so it has to go in the other way."""
    import offline
    if not offline.possible():
        return True
    todo = plan(info, files, picked)
    todo.make_ready(say)
    say(98, "Ready")
    if not xbmcgui.Dialog().yesno("Ready to Put It On", "{}[CR]Kodi will close, put everything in and start again. It takes about a minute, and the screen may go black.{}".format(
            what, password_note()), nolabel="Cancel", yeslabel="Carry On", defaultbutton=xbmcgui.DLG_YESNO_YES_BTN):
        offline.clear()
        raise Problem("Nothing was changed.")
    if "mods" in picked:
        use_mod_choices(info)
    state(tell=short)
    if todo.go():
        return False
    state(tell="")
    raise Problem("Kodi couldn't be restarted, so nothing was put in. Restart the box, then try again.")


def right_skin():
    if xbmc.getSkinDir() != SKIN:
        raise Problem("Switch to the Arctic Fuse 2 skin first, then try again.")


def do_get(say):
    right_skin()
    if is_master():
        raise Problem("This box is the Master, so there's nothing to get. To undo a change here, use Go Back to a Backup.")
    folder, name = master()
    if not folder:
        raise Problem("There's no shared setup yet. On the box you make your changes on, switch on This Is the Master and press Share My Setup.")
    mine = own_folder()
    say(5, "Reading")
    info, files = load(folder + SHARED, say, "Reading")
    if older(info.get("made_by"), xbmcaddon.Addon(mods.ADDON_ID).getAddonInfo("version")) and not xbmcgui.Dialog().yesno(
            "This Setup Is Old", "{0} shared this on {1}, with an older Kodi Mods, so things made since then aren't in it.[CR]"
            "Better: update Kodi Mods on {0}, press Share My Setup there, then try again here.".format(name, nice(info["saved"])),
            nolabel="Stop", yeslabel="Use It Anyway"):
        return ""
    picked, notes = choose("{}, Shared {}".format(name, nice(info["saved"])), info, files)
    if not picked or not xbmcgui.Dialog().yesno(
            "Get Setup from {}?".format(name), "{} thing{} will be replaced on this box. It's backed up first, so you can go back.{}".format(
                len(picked), "" if len(picked) == 1 else "s", "[CR]" + notes if notes else ""), nolabel="Cancel", yeslabel="Go Ahead"):
        return ""
    back_up(mine, "Before New Setup", say, 20, 55)
    files = with_own_sign_ins(info, files)
    if not close_and_put_on(info, files, picked, say, "The setup from {} is ready on this box.".format(name), NEW_SETUP):
        return ""
    restart = put_on(info, files, picked, say)
    return finish("This box now has the setup from {}, shared {}.".format(name, nice(info["saved"])), "The New Setup Is On", restart,
                  "The new setup from {} is on this box.".format(name))


def do_goback(say):
    right_skin()
    try:
        mine = own_folder()
        found = [(b.split(" - ", 1), mine + BACKUPS + b + "/") for b in backups(mine)]
        shared = load_json(mine + SHARED + INFO) if is_master() else {}
        if shared.get("profiles"):  # what the other boxes get is also a copy of this one
            found.append(([shared["saved"], "Shared"], mine + SHARED))
            found.sort(key=lambda f: f[0][0], reverse=True)
        last = load_json(LAST + INFO)
        if last.get("profiles") and last["saved"] not in [w[0] for w, _ in found]:  # one that never made it to the folder
            found.append(([last["saved"], last["why"] + " (On This Box)"], LAST))
            found.sort(key=lambda f: f[0][0], reverse=True)
    except Problem as e:
        mine, info = "", load_json(LAST + INFO)
        if not info.get("profiles") or not xbmcgui.Dialog().yesno(
                "Use the Backup on This Box?", "{}[CR]The newest backup is also on this box itself. Use that?".format(e), nolabel="Cancel", yeslabel="Use It"):
            if info.get("profiles"):
                return ""
            raise
        found = [([info["saved"], info["why"]], LAST)]
    if not found:
        raise Problem("This box has no backups yet. Use Back Up This Box to make one.")
    which = xbmcgui.Dialog().select("Go Back to a Backup", ["{}  -  {}".format(nice(w[0]), w[1] if len(w) > 1 else "Backup") for w, _ in found])
    if which < 0:
        return ""
    say(5, "Reading")
    info, files = load(found[which][1], say, "Reading")
    how = xbmcgui.Dialog().select("What Should Go Back?", ["Just the Menus, Rows and Views", "Let Me Choose"])
    if how < 0:
        return ""
    picked, notes = (["menus"], "") if how == 0 else choose("What Should Go Back?", info, files, all_on=True)
    if picked and len(info["profiles"]) > 1:
        names = list(info["profiles"])
        which = xbmcgui.Dialog().select("For Which Profile?", ["Only " + n for n in names] + ["All of Them"])
        if which < 0:
            return ""
        if which < len(names):
            info["profiles"] = {names[which]: info["profiles"][names[which]]}
            notes = "[CR]".join(n for n in (notes, "Only for {}.".format(names[which])) if n)
    if not picked or not xbmcgui.Dialog().yesno(
            "Go Back to This Backup?", "{} thing{} will go back to how they were on {}. What's here now is backed up first.{}".format(
                len(picked), "" if len(picked) == 1 else "s", nice(info["saved"]), "[CR]" + notes if notes else ""), nolabel="Cancel", yeslabel="Go Ahead"):
        return ""
    back_up(mine, "Before Going Back", say, 20, 55)
    if not close_and_put_on(info, files, picked, say, "Your backup is ready to go back.", "Back to Your Backup"):
        return ""
    return finish("This box is back to how it was on {}.".format(nice(info["saved"])), "Back to Your Backup", put_on(info, files, picked, say),
                  "Your backup is back on this box.")


def do_newbox(say):
    import newbox
    return newbox.do(say)


# --- at start ---
def at_start(monitor):
    """After a restart, say what was done. The shared folder is only opened if a setup has just gone on, never at an ordinary start."""
    import newbox
    if newbox.check(monitor):
        return
    import offline
    went, tell = offline.outcome(), state().get("tell")
    if went is not None:
        mods.log("Put in while Kodi was closed: {}".format(went))
        if not went["ok"]:
            state(tell="")
            xbmcgui.Dialog().ok("The Setup Didn't Go On", "Something stopped it, so this box was left as it was. The reason is in the Kodi log.[CR]You can try again from Kodi Mods, Profile Sync.")
            return
    if went is not None and tell == NEW_SETUP:
        wrong = still_unlike()
        if wrong is None:
            tell = "The New Setup Is On, but the Shared Folder Didn't Open to Check It"
        elif wrong:
            tell = "The New Setup Is On, but Some Things Don't Match"
    if tell:
        state(tell="")
        xbmcgui.Dialog().notification("Kodi Mods", tell, xbmcaddon.Addon(mods.ADDON_ID).getAddonInfo("icon"), 8000)


ACTIONS = {"share": ("Share My Setup", do_share), "get": ("Get Setup from the Master", do_get),
           "backup": ("Back Up This Box", do_backup), "goback": ("Go Back to a Backup", do_goback),
           "newbox": ("Set Up a New Box", do_newbox), "check": ("Check Against the Master", do_check)}


class Progress(object):
    """The small box at the top. Kodi drops it when the skin reloads, so it's put back if it has gone."""
    def __init__(self, title):
        self.title, self.box = title, None
        self.say(0, "Starting")

    def say(self, percent, text):
        if self.box and time.time() - self.made > 3 and not xbmc.getCondVisibility("Window.IsActive(extendedprogressdialog)"):
            self.close()
        if not self.box:
            self.box, self.made = xbmcgui.DialogProgressBG(), time.time()
            self.box.create(self.title, text)
            xbmcgui.Window(10000).setProperty("KodiMods.Progress", "true")  # the skin keeps this one on screen
        self.box.update(percent, self.title, text)

    def close(self):
        if self.box:
            self.box.close()
            xbmcgui.Window(10000).clearProperty("KodiMods.Progress")
        self.box = None


def run(what):
    title, action = ACTIONS[what]
    progress = Progress(title)
    message = ""
    try:
        message = action(progress.say)
        if message:
            mods.log("{}: {}".format(title, message.replace("[CR]", " ")))
    except Problem as e:
        message = str(e)
        mods.log("{}: {}".format(title, message.replace("[CR]", " ")), xbmc.LOGWARNING)
    except Exception as e:  # say it in plain words, and put the detail in the log
        import traceback
        mods.log("{} failed: {}".format(title, no_logins(traceback.format_exc())), xbmc.LOGERROR)
        message = "Something went wrong, and the details are in the Kodi log."
    finally:
        progress.close()
    if message:
        xbmcgui.Dialog().ok(title, message)
