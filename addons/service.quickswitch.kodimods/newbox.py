# -*- coding: utf-8 -*-
"""
Set Up a New Box: from a fresh Kodi to one like the Master, in one go.

It installs the add-ons you tick, makes the Master's profiles, puts its setup on and restarts. Sound, screen, PINs and Trakt sign-ins
are never copied.

Kodi has no way for an add-on to add a profile, and it writes its own list of them back when it closes. So a small helper waits outside
Kodi until it has closed, and puts the new list in before Kodi starts again.
"""
import json
import os
import re
import sqlite3
import subprocess
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

import mods
import mysetup as ms
import offline

TITLE = "Set Up a New Box"
MAIN = "special://masterprofile/"
LIST = ms.DATA + "new box/profiles.xml"
# what a profile may do and what its locks cover. Never the PIN itself, or whether there is one.
FLAGS = ("hasdatabases", "canwritedatabases", "hassources", "canwritesources", "lockaddonmanager", "locksettings", "lockfiles",
         "lockmusic", "lockvideo", "lockpictures", "lockprograms", "lockgames")
# Kodi's own settings that suit every box in the house. Nothing about sound, screen, or this box's network.
REGION = ("locale.language", "locale.country", "locale.temperatureunit", "locale.speedunit", "locale.shortdateformat", "locale.longdateformat",
          "locale.timeformat", "locale.use24hourclock", "locale.audiolanguage", "locale.subtitlelanguage", "weather.addon",
          "filelists.showaddsourcebuttons")
NEEDS_ADDON = ("locale.language", "weather.addon")


# --- on the Master, when it shares ---
def kodi_version():
    found = re.match(r"\d+", xbmc.getInfoLabel("System.BuildVersion"))
    return int(found.group()) if found else 0


def describe():
    """The Master's profiles, without PINs, and their region settings."""
    tree = ET.fromstring(ms.read(MAIN + "profiles.xml") or b"<profiles/>")
    found = tree.findall("profile")
    out = []
    for p in found:
        folder = p.findtext("directory") or ""
        home = folder if "://" in folder else MAIN + folder
        out.append({"name": p.findtext("name") or "", "folder": "" if "://" in folder else folder,
                    "flags": {f: p.findtext(f) for f in FLAGS if p.findtext(f) is not None},
                    "level": ms.level_of(ms.read(home.rstrip("/") + "/guisettings.xml")),
                    "region": region_of(home.rstrip("/") + "/")})
    auto = tree.findtext("autologin") or "-1"
    return {"profiles": out, "auto": int(auto) if re.match(r"-?\d+$", auto) else -1, "login_screen": tree.findtext("useloginscreen") == "true"}


def region_of(home):
    try:
        return {s.get("id"): s.text or "" for s in ET.fromstring(ms.read(home + "guisettings.xml") or b"<settings/>").iter("setting")
                if s.get("id") in REGION and s.get("default") != "true"}
    except ET.ParseError:
        return {}


def added_by_hand():
    """Id and name of the add-ons somebody chose: not Kodi's own, and not ones that only came along with another."""
    answer = json.loads(xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "Addons.GetAddons", "params": {
        "enabled": True, "properties": ["name", "path", "dependencies"]}})))
    every = answer.get("result", {}).get("addons", [])
    own = xbmcvfs.translatePath("special://xbmc/")
    names = ms.installed()
    came_along = {d["addonid"] for a in every for d in a.get("dependencies", [])}
    return {a["addonid"]: names.get(a["addonid"], a["addonid"]) for a in every
            if not a["path"].startswith(own) and a["addonid"] not in came_along and a["addonid"] not in ms.NOT_ADDONS + ms.BOX_ONLY
            and not a["addonid"].startswith(("skin.", "script.module.", "resource.language.", "repository.xbmc"))
            and a["type"] != "xbmc.python.module" and not ms.stays_here(a["addonid"])}


# --- on the new box ---
def ask_folder(say):
    if not ms.setting("setup_folder"):
        import nas
        which = 0
        if nas.network_places() and not ms.state().get("newbox_nas"):
            which = xbmcgui.Dialog().select("Where's the Shared Folder?", ["Choose from the Places on This Box", "Sign In to the NAS"])
            if which < 0:
                return False
            which = 1 - which
        picked = xbmcgui.Dialog().browse(3, "Choose the Shared Folder on the NAS", "files") if which else nas.find(say)
        if not picked:
            return False
        xbmcaddon.Addon(mods.ADDON_ID).setSetting("setup_folder", ms.address(picked))
        mods.Mods().save_shared()
    return True


def ask_name():
    """One of the boxes that already has a folder there, or a new name."""
    if ms.setting("box_name"):
        return True
    known = [s for s in ms.folders_in(ms.root()) if not s.endswith(ms.MASTER) and not s.startswith((".", "@", "#"))]
    which = xbmcgui.Dialog().select("Which Box Is This?", known + ["A New Name"]) if known else 0
    if which < 0:
        return False
    name = known[which] if which < len(known) else xbmcgui.Dialog().input("This Box's Name").strip()
    if not name:
        return False
    xbmcaddon.Addon(mods.ADDON_ID).setSetting("box_name", name)
    mods.Mods().save_shared()
    return True


def check_versions(info, name):
    theirs, ours = info.get("kodi", 0), kodi_version()
    if theirs != ours:
        raise ms.Problem("This box has Kodi {} and {} has Kodi {}. They share one library, so they need the same Kodi. Nothing was changed.".format(
            ours, name, theirs))
    skin = xbmcaddon.Addon(ms.SKIN).getAddonInfo("version")
    return skin == info["skin"] or xbmcgui.Dialog().yesno(
        "Different Skin Version", "This box has Arctic Fuse 2 version {}, and {} has {}. The menus may not look right.[CR]Carry on anyway?".format(
            skin, name, info["skin"]), nolabel="Stop", yeslabel="Carry On")


def downloads(ids):
    """Where Kodi would fetch each add-on from, out of its own list of what the repositories hold."""
    found = {}
    for name in ms.files_in("special://database/"):
        if re.match(r"Addons\d+\.db$", name):
            db = sqlite3.connect(xbmcvfs.translatePath("special://database/" + name))
            try:
                for i in ids:
                    for (data,) in db.execute("SELECT metadata FROM addons WHERE addonID = ?", (i,)):
                        found.setdefault(i, []).append(json.loads(data).get("path") or "")
            except (sqlite3.Error, ValueError) as e:
                mods.log("Kodi's list of add-ons couldn't be read: {}".format(type(e).__name__), xbmc.LOGWARNING)
                return None
            finally:
                db.close()
    return found


def gone(address):
    """True only if the site says the file isn't there. Any other trouble may pass, so Kodi gets to try."""
    if not address.startswith("http"):
        return False
    try:
        urllib.request.urlopen(urllib.request.Request(address.split("|")[0], method="HEAD", headers={"User-Agent": "Kodi"}), timeout=10).close()
    except urllib.error.HTTPError as e:
        return e.code in (404, 410)
    except Exception:
        pass
    return False


def cant_get(ids, final):
    """The add-ons this box can't get, and why. final: every repository is on, so one that isn't listed anywhere never will be."""
    where = downloads(ids)
    if where is None:
        return {}
    out = {}
    for i in ids:
        if i not in where:
            if final:
                out[i] = "no repository on this box has it"
        elif all(gone(a) for a in where[i]):
            out[i] = "its download is gone"
    return out


def read_repositories():
    """Opening a repository makes Kodi fetch its list, if it hasn't yet."""
    for i in ms.installed():
        if i.startswith("repository."):
            xbmcvfs.listdir("addons://{}/".format(i))


def in_words(missed):
    return ", ".join("{} ({})".format(n, why) for n, why in sorted(missed.items(), key=lambda m: m[0].lower()))


def install(info, say):
    """Offer the add-ons this box doesn't have. Returns the ones it couldn't get, by name, with the reason. None for stop."""
    have = ms.installed()
    wanted = dict(info.get("chosen_addons", {}))
    for p in info["box_profiles"]["profiles"]:  # a language or weather add-on the region settings need
        for key in NEEDS_ADDON:
            if p["region"].get(key):
                wanted.setdefault(p["region"][key], p["region"][key])
    wanted = {i: n for i, n in wanted.items() if i not in have}
    if not wanted:
        return {}
    say(15, "Checking the Add-ons")
    read_repositories()
    missed = {wanted[i]: why for i, why in cant_get(wanted, not any(i.startswith("repository.") for i in wanted)).items()}
    wanted = {i: n for i, n in wanted.items() if n not in missed}
    if missed:
        mods.log("Left out, this box can't get them: " + in_words(missed), xbmc.LOGWARNING)
        xbmcgui.Dialog().ok("Left Out", "This box can't get: {}.[CR]Everything else carries on. They're listed again at the end.".format(in_words(missed)))
    if not wanted:
        return missed
    ids = sorted(wanted, key=lambda i: (not i.startswith("repository."), wanted[i].lower()))  # repositories first: others may come from them
    picked = xbmcgui.Dialog().multiselect("Which Add-ons Do You Want?", [wanted[i] for i in ids], preselect=list(range(len(ids))))
    if picked is None:
        return None
    monitor = xbmc.Monitor()
    for nth, i in enumerate(picked):
        say(20 + 20 * nth // max(len(picked), 1), "Installing {} of {}".format(nth + 1, len(picked)))
        xbmc.executebuiltin("InstallAddon({})".format(ids[i]), True)
        for _ in range(20):
            if ids[i] in ms.installed() or monitor.waitForAbort(1):
                break
        if ids[i] not in ms.installed():
            missed[wanted[ids[i]]] = cant_get([ids[i]], True).get(ids[i], "Kodi couldn't install it")
        elif ids[i].startswith("repository."):
            xbmc.executebuiltin("UpdateAddonRepos", True)
            monitor.waitForAbort(8)
    if missed:
        mods.log("Not installed: " + in_words(missed), xbmc.LOGWARNING)
    return missed


def folder_of(p):
    """Where a profile goes, inside Kodi's own profiles folder whatever the setup says."""
    folder = (p["folder"] or "").replace("\\", "/").strip("/")
    if not folder.startswith("profiles/") or ".." in folder.split("/"):
        folder = "profiles/" + (ms.safe(p["name"]) or "Profile")
    return folder + "/"


def usable(region):
    """Leave out a language or weather add-on that isn't on this box."""
    have = ms.installed()
    return {k: v for k, v in region.items() if k in REGION and not (k in NEEDS_ADDON and v not in have)}


def seed(p, picked):
    """A profile's folder: this box's own Kodi settings (sound and screen as they are here), its add-ons, and Arctic Fuse 2."""
    home = MAIN + folder_of(p)
    tree = ET.fromstring(ms.read(MAIN + "guisettings.xml") or b'<settings version="2"/>')
    values = {"lookandfeel.skin": ms.SKIN}
    values.update(usable(p["region"]) if "region" in picked else {})
    have = {s.get("id"): s for s in tree.iter("setting")}
    for key in set(REGION) & set(have) if "region" in picked else ():
        if key not in values:  # the Master has it at the default
            tree.remove(have[key])
    for key, value in values.items():
        s = have.get(key)
        if s is None:
            s = ET.SubElement(tree, "setting", id=key)
        s.attrib.pop("default", None)
        s.text = value
    ms.write(home + "guisettings.xml", ET.tostring(tree, encoding="utf-8"))
    xbmcvfs.mkdirs(home + "Database/")
    for name in ms.files_in(MAIN + "Database/"):
        if re.match(r"Addons\d+\.db$", name):  # which add-ons are switched on
            path = xbmcvfs.translatePath(home + "Database/" + name)
            if os.path.exists(path):
                os.remove(path)
            source, target = sqlite3.connect(xbmcvfs.translatePath(MAIN + "Database/" + name)), sqlite3.connect(path)
            try:
                source.backup(target)
            finally:
                source.close()
                target.close()


def region_here(region):
    """The profile in use: through Kodi, which keeps these in memory."""
    for key, value in sorted(usable(region).items()):
        if key == "filelists.showaddsourcebuttons":
            value = value == "true"
        xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "Settings.SetSettingValue", "params": {"setting": key, "value": value}}))


def profile_list(box):
    """Kodi's profiles.xml, with no PIN on anything."""
    root = ET.Element("profiles")
    auto = box["auto"] if -1 <= box["auto"] < len(box["profiles"]) else -1
    for key, value in (("lastloaded", max(auto, 0)), ("useloginscreen", str(bool(box["login_screen"])).lower()), ("autologin", auto),
                       ("nextIdProfile", len(box["profiles"]))):
        ET.SubElement(root, key).text = str(value)
    for i, p in enumerate(box["profiles"]):
        e = ET.SubElement(root, "profile")
        ET.SubElement(e, "id").text = str(i)
        ET.SubElement(e, "name").text = p["name"]
        ET.SubElement(e, "directory", pathversion="1").text = folder_of(p) if i else "special://masterprofile/"
        ET.SubElement(e, "thumbnail", pathversion="1")
        for f in FLAGS:
            if re.match(r"(true|false|\d+)$", p["flags"].get(f) or ""):
                ET.SubElement(e, f).text = p["flags"][f]
        ET.SubElement(e, "lockmode").text = "0"
        ET.SubElement(e, "lockcode").text = "-"
    return ET.tostring(root, encoding="utf-8")


def restart_with_profiles():
    """Leave the helper waiting for this Kodi to close, then restart."""
    new, real = xbmcvfs.translatePath(LIST), xbmcvfs.translatePath(MAIN + "profiles.xml")
    nap = "sleep 0.05"
    if subprocess.call(["/bin/sh", "-c", nap], stderr=subprocess.DEVNULL):  # a small Linux may only know whole seconds
        nap = "usleep 50000 || sleep 1"
    subprocess.Popen(
        ["/bin/sh", "-c", 'cp "$2" "$3.new" || exit 1; while kill -0 "$1" 2>/dev/null; do {}; done; mv -f "$3.new" "$3"'.format(nap),
         "sh", str(os.getpid()), new, real],
        start_new_session=True, close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    xbmc.executebuiltin("RestartApp")


def do(say):
    ms.right_skin()
    if ms.is_master():
        raise ms.Problem("This box is the Master, the one the others copy.")
    if len(ms.profiles()) > 1:
        raise ms.Problem("This box already has more than one profile, so it isn't new. Use Get Setup from the Master instead.")
    if not ask_folder(say):
        return ""
    folder, name = ms.master()
    if not folder:
        raise ms.Problem("There's no shared setup in that folder yet. On the box you make your changes on, press Share My Setup.")
    if not ask_name():
        return ""
    ms.own_folder()
    info, files = ms.load(folder + ms.SHARED, say, "Reading")
    box = info.get("box_profiles")
    if not box or not box.get("profiles"):
        raise ms.Problem("{} shared its setup before this button existed. Update Kodi Mods there, press Share My Setup, then try again here.".format(name))
    if not check_versions(info, name):
        return ""
    missed = install(info, say)
    if missed is None:
        return ""
    main, others, todo = box["profiles"][0], box["profiles"][1:], None
    ms.PLANNED.clear()
    ms.PLANNED[main["name"]] = MAIN
    ms.PLANNED.update({p["name"]: MAIN + folder_of(p) for p in others})
    try:
        picked, _ = ms.choose("What Do You Want from {}?".format(name), info, files, new=True)
        if not picked or not xbmcgui.Dialog().yesno(TITLE + "?", (
                "{} will be set up like {}, with the profiles {}.{}[CR]Sound and screen stay as they are here.").format(
                    ms.box_name(), name, " and ".join(p["name"] for p in box["profiles"]),
                    "[CR]Couldn't install: {}.".format(in_words(missed)) if missed else ""), nolabel="Cancel", yeslabel="Go Ahead"):
            return ""
        files = ms.with_own_sign_ins(info, files)
        for p in others:
            say(50, "Making " + p["name"])
            seed(p, picked)
        if offline.possible():
            todo = ms.plan(info, files, picked)
            if "region" in picked:
                there = usable(main["region"])
                todo.settings(MAIN + "guisettings.xml", {k: there.get(k) for k in REGION if k in there or k not in NEEDS_ADDON})
            todo.write(MAIN + "profiles.xml", profile_list(box))
            todo.make_ready(say)
            if "mods" in picked:
                ms.use_mod_choices(info)
        else:
            ms.put_on(info, files, picked, say)
            if "region" in picked:
                region_here(main["region"])
    finally:
        ms.PLANNED.clear()
    ms.write(LIST, profile_list(box))
    ms.state(newbox=[p["name"] for p in box["profiles"]], newbox_missed=missed)
    xbmcgui.Dialog().ok("Ready to Restart", "Everything is in place." + ms.password_note() + " Press OK to restart Kodi, and the profiles will be there when it comes back.")
    if todo:
        if not todo.go():
            ms.state(newbox=[])
            raise ms.Problem("Kodi couldn't be restarted, so nothing was put in. Restart the box, then try again.")
        return ""
    restart_with_profiles()
    return ""


# --- after the restart ---
def wait_for_home(monitor):
    quiet = 0
    while quiet < 4:
        if monitor.waitForAbort(1):
            return False
        quiet = 0 if mods.busy() else quiet + 1
    return True


def check(monitor):
    """Say how it went, once. True if there was something to say."""
    if ms.state().get("newbox_carry_on"):  # Kodi was restarted to get in to the NAS
        ms.state(newbox_carry_on=False)
        if wait_for_home(monitor):
            xbmc.executebuiltin("RunScript({},newbox)".format(mods.ADDON_ID))
        return True
    wanted, missed = ms.state().get("newbox"), ms.state().get("newbox_missed") or {}
    if not wanted:
        return False
    went = offline.outcome()
    if went is not None:
        mods.log("Put in while Kodi was closed: {}".format(went))
        if not went["ok"]:
            ms.state(newbox=[])
            xbmcgui.Dialog().ok("The Setup Didn't Go On", "Something stopped it, so this box was left as it was. The reason is in the Kodi log.[CR]You can press Set Up a New Box again.")
            return True
    if not wait_for_home(monitor):
        return True
    dialog = xbmcgui.Dialog()
    if all(n in ms.profiles() for n in wanted):
        ms.state(newbox=[], newbox_missed={})
        if missed:
            mods.log("The new box is set up, without: " + in_words(missed), xbmc.LOGWARNING)
        dialog.ok("This Box Is Set Up", "{} are here.{}Still to do by hand:[CR]1. Set your PIN: Settings, Profiles.[CR]"
                  "2. Open each profile once. Never Logged On is normal until then.[CR]"
                  "3. Sign in to Trakt.[CR]4. Check sound and screen: Settings, System.".format(
                      " and ".join(wanted), "[CR]Not on this box: {}.[CR]".format(in_words(missed)) if missed else " "))
        return True
    if xbmcvfs.exists(LIST) and dialog.yesno("The Profiles Didn't Stick", "Kodi started before the new profiles were in place. Everything else is on this box. "
                                             "Restart and try again?", nolabel="Do It by Hand", yeslabel="Try Again"):
        restart_with_profiles()
        return True
    ms.state(newbox=[])
    dialog.ok("Add the Profiles by Hand", "In Settings, Profiles:[CR]1. Rename the first profile to {}.[CR]2. Add {}, and keep the folder it suggests.[CR]"
              "Then press Get Setup from the Master.".format(wanted[0], " and ".join(wanted[1:]) or "nothing else"))
    return True
