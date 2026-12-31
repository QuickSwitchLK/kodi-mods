# -*- coding: utf-8 -*-
"""
Kodi Mods: puts changed skin files in place, and puts the skin's own files back when a mod is switched off.

How it decides, for each file:
  * the mod is on and the file already matches: nothing to do
  * the mod is on and the file is different or missing: keep a copy if it isn't one we know, then write ours
  * the mod is off: only touch files that hold our version, and put the skin's own file back
It does nothing at all if the skin isn't a version the files were made for.
"""
import json
import os
import re
import time

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

import favourites
import letters
import trickplay

ADDON_ID = "service.quickswitch.kodimods"
# files that two switches change: the small change, the switch for it, and the switch that has its own copy of the file
TWO_WAY = ((letters, "letters", "wall"), (favourites, "favourites", "weather"), (trickplay, "trickplay", "skiplogo"))
TWO_WAY_FILES = tuple(os.path.join(*small.FILE.split("/")) for small, _, _ in TWO_WAY)
# files that change with the number of posters across
SIZED = ("Includes_KodiMods.xml", "skinviewtypes.json")
SHARED = ("mod_pin", "mod_loading", "mod_smallbox", "mod_letters", "mod_wall", "mod_folders", "mod_infolders", "mod_weather", "mod_favourites", "mod_mouse", "mod_private", "mod_skiplogo", "mod_trickplay", "trickplay_size", "mod_trailers", "trailer_wait", "trailer_size", "trailer_edge", "trailer_info_size",
          "trailer_info_place", "trailer_fade", "posters_across", "notify", "setup_folder", "box_name",
          "is_master")
# space across, space down, poster width, poster height
# space down stays at 350, the same as the skin's own Wall Poster view: exactly two rows, with no slice of a third underneath
WALL_SIZES = {"7": ("257.14", 350, 203, 290), "8": (225, 350, 186, 266), "9": (200, 350, 176, 251)}


def log(msg, level=xbmc.LOGINFO):
    xbmc.log("[{}] {}".format(ADDON_ID, msg), level)


def read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def write(path, data):
    """Write next to the file first, then swap it in, so a power cut can't leave half a file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".kodimods"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def same(a, b):
    return a is not None and b is not None and a.replace(b"\r\n", b"\n") == b.replace(b"\r\n", b"\n")


def files_in(folder):
    for base, _, names in os.walk(folder):
        for name in names:
            yield os.path.relpath(os.path.join(base, name), folder)


def sized(data, across):
    """A Wall Poster with Text file, set to 7, 8 or 9 posters across (the view itself, and its preview picture)."""
    slot_w, slot_h, w, h = WALL_SIZES[across]
    text = data.decode("utf-8")
    for key, value in (("itemlayout_w", slot_w), ("itemlayout_h", slot_h), ("item_w", w), ("item_h", h)):
        text = re.sub(r'(name="view_postertitle_{}">)[\d.]+'.format(key), r"\g<1>{}".format(value), text)
    text = re.sub(r"<top>\d+</top>( <!-- poster height)", r"<top>{}</top>\1".format(h + 16), text)
    text = re.sub(r"<width>\d+</width>( <!-- poster width)", r"<width>{}</width>\1".format(w + 20), text)
    text = re.sub(r"wall-poster-titles-\d\.jpg", "wall-poster-titles-{}.jpg".format(across), text)
    return text.encode("utf-8")


class Mods(object):
    def __init__(self):
        self.addon = xbmcaddon.Addon(ADDON_ID)
        self.path = xbmcvfs.translatePath(self.addon.getAddonInfo("path"))
        self.data = xbmcvfs.translatePath(self.addon.getAddonInfo("profile"))

    # Every Kodi profile has its own add-on settings but they all share one skin, so the choices are shared as well.
    def shared_file(self):
        return os.path.join(xbmcvfs.translatePath("special://masterprofile/addon_data/" + ADDON_ID), "shared.json")

    def load_shared(self):
        """At start: use the choices last made in any profile."""
        try:
            shared = json.loads(read(self.shared_file()) or b"{}")
        except ValueError:
            shared = {}
        for key in SHARED:
            if key in shared and shared[key] != self.addon.getSetting(key):
                self.addon.setSetting(key, shared[key])

    def save_shared(self):
        """After a change in the settings: remember it for the other profiles."""
        write(self.shared_file(), json.dumps({k: self.addon.getSetting(k) for k in SHARED}, indent=1).encode("utf-8"))

    def on(self, mod):
        return self.addon.getSetting("mod_" + mod) != "false"

    def wall_across(self):
        return {"0": "7", "2": "9"}.get(self.addon.getSetting("posters_across"), "8")

    def check(self):
        """Go through every skin we have mods for. Returns a list of (skin id, result) with result a dict."""
        results = []
        root = os.path.join(self.path, "resources", "skins")
        for skin_id in sorted(os.listdir(root)):
            results.append((skin_id, self.check_skin(skin_id, os.path.join(root, skin_id))))
        return results

    def check_skin(self, skin_id, ours):
        with open(os.path.join(ours, "skin.json"), encoding="utf-8") as f:
            info = json.load(f)
        result = {"name": info["name"], "problem": "", "added": [], "removed": [], "on": [], "off": [], "rebuild": False}
        try:
            skin = xbmcaddon.Addon(skin_id)
        except RuntimeError:
            result["problem"] = "{} isn't installed".format(info["name"])
            return result
        version = skin.getAddonInfo("version")
        if version not in info["versions"]:
            result["problem"] = "Nothing changed: {} is version {}, these files are for {}".format(
                info["name"], version, " or ".join(info["versions"]))
            return result
        target = xbmcvfs.translatePath(skin.getAddonInfo("path"))
        for mod, meta in info["mods"].items():
            is_on = self.on(mod)
            result["on" if is_on else "off"].append(meta["name"])
            if meta.get("made"):  # made from another file, see two_way
                continue
            changed = self.apply(os.path.join(ours, mod), target) if is_on else self.undo(os.path.join(ours, mod), target)
            if changed:
                result["added" if is_on else "removed"].append(meta["name"])
                log("{}: {} ({})".format(meta["name"], "put in place" if is_on else "taken out", ", ".join(changed)))
                if meta.get("rebuild_views"):
                    # the skin builds its list of views once and keeps it; its own starting copy makes it build again
                    for rel in files_in(os.path.join(ours, "rebuild")):
                        write(os.path.join(target, rel), read(os.path.join(ours, "rebuild", rel)))
                    result["rebuild"] = True
        for small, mod, big in TWO_WAY:
            self.two_way(small, mod, big, info, ours, target, result)
        return result

    def two_way(self, small, mod, big, info, ours, target, result):
        """A file two switches change: the big one's version or the skin's own, with or without the small change."""
        name, rel = info["mods"][mod]["name"], os.path.join(*small.FILE.split("/"))
        original, theirs = (read(os.path.join(ours, big, which, rel)) for which in ("original", "new"))
        base = theirs if self.on(big) else original
        want = small.add(base) if self.on(mod) else base
        path = os.path.join(target, rel)
        have = read(path)
        if same(have, want):
            return
        known = any(same(have, v) for v in (original, theirs, small.add(original), small.add(theirs)))
        if not known and have is not None:
            if not self.on(big) and not self.on(mod):
                return  # somebody else's change: leave it
            self.keep(rel, have)
        write(path, want)
        had = have is not None and small.MARK.encode() in have
        if had != self.on(mod):
            result["removed" if had else "added"].append(name)
            log("{}: {} ({})".format(name, "taken out" if had else "put in place", rel))
        elif not (result["added"] or result["removed"]):
            result["added"].append(info["mods"][big]["name"] if self.on(big) else name)
            log("Put {} back".format(rel))

    def keep(self, rel, have):
        to = os.path.join(self.data, "replaced", time.strftime("%Y-%m-%d %H-%M-%S"), rel)
        write(to, have)
        log("Kept a copy of a file that had other changes: " + to)

    def wanted(self, mod_folder, rel):
        data = read(os.path.join(mod_folder, "new", rel))
        return sized(data, self.wall_across()) if os.path.basename(rel) in SIZED else data

    def is_ours(self, mod_folder, rel, have):
        """Is this one of our files, at any of the sizes?"""
        data = read(os.path.join(mod_folder, "new", rel))
        if os.path.basename(rel) in SIZED:
            return any(same(have, sized(data, n)) for n in WALL_SIZES)
        return same(have, data)

    def apply(self, mod_folder, target):
        changed = []
        for rel in sorted(files_in(os.path.join(mod_folder, "new"))):
            if rel in TWO_WAY_FILES:
                continue  # see two_way
            want, path = self.wanted(mod_folder, rel), os.path.join(target, rel)
            have = read(path)
            if same(have, want):
                continue
            if have is not None and not same(have, read(os.path.join(mod_folder, "original", rel))) \
                    and not self.is_ours(mod_folder, rel, have):
                self.keep(rel, have)
            write(path, want)
            changed.append(rel)
        return changed

    def undo(self, mod_folder, target):
        changed = []
        for rel in sorted(files_in(os.path.join(mod_folder, "new"))):
            if rel in TWO_WAY_FILES:
                continue  # see two_way
            path, original = os.path.join(target, rel), read(os.path.join(mod_folder, "original", rel))
            have = read(path)
            if have is None or same(have, original):
                continue
            if not self.is_ours(mod_folder, rel, have):
                continue  # somebody else's change: leave it
            if original is None:
                os.remove(path)
            else:
                write(path, original)
            changed.append(rel)
        return changed

    def notify(self, message):
        if self.addon.getSetting("notify") != "false":
            xbmcgui.Dialog().notification("Kodi Mods", message, os.path.join(self.path, "icon.png"), 6000)


ASLEEP = "System.ScreenSaverActive"


def wait_until_awake(monitor):
    """Never load the skin again while the screen is dimmed. Kodi switches off the dim layer's own fade when that happens, and from then
    on every screensaver leaves the screen dark until Kodi is restarted. False if Kodi is closing."""
    slept = False
    while xbmc.getCondVisibility(ASLEEP):
        slept = True
        if monitor.waitForAbort(1):
            return False
    return not (slept and monitor.waitForAbort(3))  # the dim layer takes a second to fade away


def busy():
    """Not a good moment to reload the skin: something is playing, a profile is being picked, or the screen is asleep."""
    return xbmc.getCondVisibility(ASLEEP) or xbmc.Player().isPlaying() or not xbmc.getCondVisibility("Window.IsVisible(home)") \
        or xbmc.getCondVisibility("Window.IsVisible(loginscreen)") or xbmc.getCondVisibility("System.HasActiveModalDialog")


def reload_skin(monitor, rebuild):
    """Reload once Kodi is sitting on the home screen. Twice when the list of views has to be rebuilt first."""
    quiet = 0
    while quiet < 3:  # three quiet checks in a row, a second apart
        if monitor.waitForAbort(1):
            return False
        quiet = 0 if busy() else quiet + 1
    if rebuild:
        xbmc.executebuiltin("RunScript(script.skinvariables,action=buildviews,force=true,no_reload=true)", True)
        if monitor.waitForAbort(4):
            return False
    if not wait_until_awake(monitor):
        return False
    xbmc.executebuiltin("ReloadSkin()")
    return True


def forget_menus():
    """Arctic Fuse 2's menu editor keeps the menus in memory, and they stay there when another profile opens. Changing a menu then
    saved the last profile's one over this profile's. Without them in memory it reads this profile's own files again.
    Kodi starts add-ons again for each profile, so this runs every time one opens."""
    home, folder = xbmcgui.Window(10000), xbmcvfs.translatePath("special://skin/shortcuts/")
    skin, names = xbmc.getSkinDir(), set()
    for place in (folder, xbmcvfs.translatePath("special://profile/addon_data/script.skinvariables/nodes/{}/".format(skin)),
                  xbmcvfs.translatePath("special://masterprofile/addon_data/script.skinvariables/nodes/{}/".format(skin))):
        if os.path.isdir(place):
            names.update(n for n in os.listdir(place) if n.startswith("skinvariables-shortcut-") and n.endswith(".json"))
    for name in names:
        home.clearProperty("SkinVariables.ShortcutsNode.{}-{}".format(skin, name))
    home.setProperty("SkinVariables.ShortcutsNode.Reload", str(time.time()))


def sources_saved():
    """When Kodi last saved this profile's list of sources."""
    try:
        return os.path.getmtime(xbmcvfs.translatePath("special://profile/sources.xml"))
    except OSError:
        return 0


def folder_pictures(mods):
    """The pictures on the list of sources. They need a restart, because Kodi only reads that list when a profile opens."""
    try:
        import folders
        if folders.check(mods.on("folders")):
            mods.notify("Restart Kodi to {} the Folder Pictures".format("see" if mods.on("folders") else "remove"))
    except Exception as e:  # the skin changes still go ahead
        log("Folder Pictures failed: {!r}".format(type(e)), xbmc.LOGERROR)


def quiet_rows():
    try:
        import youtuberows
        changed = youtuberows.check()
        if changed:
            log("YouTube Loading Box: switched off for {} of the rows".format(changed))
    except Exception as e:  # only the kind of error: the text could hold an address
        log("The YouTube rows couldn't be checked: " + type(e).__name__, xbmc.LOGERROR)


def run(monitor, always_say=False):
    mods = Mods()
    folder_pictures(mods)  # first: the skin part waits for the home screen, and a restart before that would miss these
    quiet_rows()
    skins(mods, monitor, always_say)


def skins(mods, monitor, always_say):
    for skin_id, r in mods.check():
        if r["problem"]:
            log(r["problem"], xbmc.LOGWARNING)
            if always_say:
                mods.notify(r["problem"])
            continue
        if not (r["added"] or r["removed"]):
            log("{}: all in place ({})".format(r["name"], ", ".join(r["on"]) or "nothing switched on"))
            if always_say:
                mods.notify("All in place")
            continue
        if xbmc.getSkinDir() == skin_id and not reload_skin(monitor, r["rebuild"]):
            return
        monitor.waitForAbort(3)
        parts = []
        if r["added"]:
            parts.append("Added " + ", ".join(r["added"]))
        if r["removed"]:
            parts.append("Removed " + ", ".join(r["removed"]))
        mods.notify(". ".join(parts))
