# -*- coding: utf-8 -*-
"""
New Box Starter: from a fresh Kodi to Arctic Fuse 2 with everything it uses, then Set Up a New Box.

Kodi looks for a required add-on in its own repository, or in the one the pack came from, and nowhere else. The skin's author no longer
offers Arctic Fuse 2 to Kodi 22 either. So this puts on a small repository of ours that points at our add-ons, our copy of the skin and
the author's own address for the rest, and one pack from it brings the lot with a single question.
Safe to open again: whatever is already on the box is skipped.
"""
import json
import re
import shutil

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

TITLE = "New Box Starter"
KODI = 22
SKIN, SKIN_VERSION = "skin.arctic.fuse.2", "2.12.12"
REPO = "repository.quickswitch.newbox"
WAVES = "resource.images.arctic.waves"
PACK = "script.quickswitch.newboxpack"
MODS = "service.quickswitch.kodimods"
HARMONY = "service.quickswitch.harmonyhelper"
KODI_REPO = "repository.xbmc.org"
NAMES = {
    SKIN: "Arctic Fuse 2", WAVES: "Arctic Waves", PACK: "New Box Pack", HARMONY: "Harmony Helper",
    "plugin.video.themoviedb.helper": "TMDb Helper", "script.skinvariables": "Skin Variables", "script.texturemaker": "Texture Maker",
    "resource.images.weathericons.white": "White Weather Icons", "resource.images.studios.coloured": "Coloured Studio Logos",
    "resource.font.robotocjksc": "the extra font", MODS: "Kodi Mods", "plugin.video.quickswitch.ufcevents": "UFC Events",
    "plugin.video.quickswitch.multimedia": "Multimedia Browser", "service.mdblist-scrobbler": "MDBList",
    "script.artistslideshow": "Artist Slideshow", "service.upnext": "Up Next", "plugin.program.autocompletion": "AutoCompletion",
    "weather.ozweather": "OzWeather", "plugin.video.youtube": "YouTube", "resource.images.weatherfanart.multi": "Weather Fanart",
    "resource.images.moviecountryicons.maps": "Movie Country Icons", "resource.images.studios.white": "White Studio Logos",
}
WITH_SKIN = ("script.skinvariables", "script.texturemaker", "plugin.video.themoviedb.helper", "resource.images.weathericons.white",
             "resource.images.studios.coloured", "resource.font.robotocjksc")
WITH_PACK = (SKIN, WAVES, MODS, "plugin.video.quickswitch.ufcevents", "plugin.video.quickswitch.multimedia", "service.mdblist-scrobbler",
             "script.artistslideshow", "service.upnext", "plugin.program.autocompletion", "weather.ozweather", "plugin.video.youtube",
             "resource.images.weatherfanart.multi", "resource.images.moviecountryicons.maps", "resource.images.studios.white")


class Stop(Exception):
    """Something to tell the person. Nothing more is done."""


def log(text):
    xbmc.log("[{}] {}".format(TITLE, text), xbmc.LOGINFO)


def rpc(method, **params):
    return json.loads(xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}))).get("result")


def setting(name):
    return (rpc("Settings.GetSettingValue", setting=name) or {}).get("value")


def addons():
    """Every add-on on the box that's switched on, with its version."""
    found = rpc("Addons.GetAddons", enabled=True, properties=["version"]) or {}
    return {a["addonid"]: a["version"] for a in found.get("addons", [])}


def names(ids):
    return ", ".join(NAMES.get(i, i) for i in ids)


def check_box():
    build = re.match(r"\d+", xbmc.getInfoLabel("System.BuildVersion"))
    if not build or int(build.group()) != KODI:
        raise Stop("This is for Kodi {}, and this box has {}. Nothing was changed.".format(KODI, xbmc.getInfoLabel("System.BuildVersion").split(" ")[0]))
    if len((rpc("Profiles.GetProfiles") or {}).get("profiles", [])) > 1:
        raise Stop("This box already has more than one profile, so it isn't new. Nothing was changed.")
    todo = []
    if not setting("addons.unknownsources"):
        todo.append("Switch on Unknown Sources.")
    if setting("addons.updatemode") != 1:
        todo.append("Set Update Official Add-ons From to Any Repositories.")
    if todo:
        raise Stop("In Settings, System, Add-ons:[CR]" + "[CR]".join(todo) + "[CR]Then open New Box Starter again.")


def add_repository():
    """Our own small repository, which comes inside this add-on."""
    if REPO in addons():
        return
    source = xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo("path") + "/resources/" + REPO)
    shutil.copytree(source, xbmcvfs.translatePath("special://home/addons/" + REPO), dirs_exist_ok=True)
    xbmc.executebuiltin("UpdateLocalAddons", True)
    monitor = xbmc.Monitor()
    for _ in range(20):
        rpc("Addons.SetAddonEnabled", addonid=REPO, enabled=True)
        if REPO in addons():
            return
        if monitor.waitForAbort(1):
            break
    raise Stop("Kodi wouldn't switch on the New Box Repository. Restart the box, then open New Box Starter again.")


def read_repositories():
    """Listing a repository makes Kodi fetch what it holds, and wait for it."""
    for repo, name in ((KODI_REPO, "Kodi's own repository"), (REPO, "the New Box Repository")):
        folders, files = xbmcvfs.listdir("addons://{}/".format(repo))
        if not folders and not files:
            raise Stop("Couldn't read {}. Check that this box is on the internet, then open New Box Starter again.".format(name))


def install(addon, brings=()):
    """brings: what comes with it, in the order Kodi puts them on, so the first one missing is the one that failed."""
    if addon in addons():
        return
    xbmc.executebuiltin("InstallAddon({})".format(addon), True)
    monitor, have = xbmc.Monitor(), addons()
    for _ in range(5):  # Kodi has finished by now, but its list can be a moment behind
        if addon in have or monitor.waitForAbort(1):
            break
        have = addons()
    if addon in have:
        return
    missing = [i for i in brings if i not in have]
    log("{} not installed, still missing: {}".format(addon, missing))
    raise Stop("{} isn't on yet.{}[CR]Open New Box Starter again to carry on from here.".format(
        NAMES[addon], "[CR]It stopped at {}.{}".format(names(missing[:1]), "[CR]Still to come: {}.".format(names(missing[1:])) if missing[1:] else "") if missing else ""))


def let_kodi_mods_finish():
    """Kodi Mods puts its files into the skin a few seconds after it's installed. Before the skin is in use it needs no reload, which would
    close whatever Set Up a New Box is asking. The skin works without them, so don't wait for ever."""
    monitor, quiet = xbmc.Monitor(), 0
    for _ in range(40):
        quiet = quiet + 1 if xbmcvfs.exists("special://home/addons/{}/1080i/Includes_KodiMods.xml".format(SKIN)) else 0
        if quiet > 3 or monitor.waitForAbort(1):
            return
    log("Kodi Mods hasn't put its files in yet")


def switch_skin():
    """Kodi asks whether to keep a new skin, and takes ten seconds without an answer as a no. Arctic Fuse 2 covers that question with its
    own first start, so it's answered here. Putting this skin on is what New Box Starter was opened for.
    The skin's setup wizard is skipped: Set Up a New Box brings the colours and the rest, and its questions would be fighting for the remote."""
    if setting("lookandfeel.skin") == SKIN and xbmc.getSkinDir() == SKIN:
        return
    monitor = xbmc.Monitor()
    for _ in range(2):
        rpc("Settings.SetSettingValue", setting="lookandfeel.skin", value=SKIN)
        settled = 0
        for _ in range(180):
            if xbmc.getSkinDir() == SKIN:
                xbmc.executebuiltin("Skin.SetBool(Wizard.FirstRun)")
                if xbmc.getCondVisibility("Window.IsVisible(1180)"):
                    xbmc.executebuiltin("Dialog.Close(1180,true)")
            if xbmc.getCondVisibility("Window.IsVisible(yesnodialog)"):
                settled = 0
                xbmc.executebuiltin("SendClick(10100,11)")
            elif xbmc.getSkinDir() != SKIN or xbmc.getCondVisibility("System.HasActiveModalDialog"):
                settled = 0
            else:
                settled += 1
            if settled > 24 or monitor.waitForAbort(0.5):  # longer than the ten seconds Kodi waits
                break
        if xbmc.getSkinDir() == SKIN and setting("lookandfeel.skin") == SKIN:
            return
        log("the skin went back to {}".format(xbmc.getSkinDir()))
    raise Stop("Arctic Fuse 2 is installed but isn't in use. Choose it in Settings, Interface, Skin, then open New Box Starter again.")


def run():
    check_box()
    bar = xbmcgui.DialogProgressBG()
    bar.create(TITLE, "Getting ready")
    try:
        add_repository()
        bar.update(10, TITLE, "Reading the repositories")
        read_repositories()
        bar.update(25, TITLE, "Installing. This can take a few minutes")
        install(PACK, WITH_SKIN + WITH_PACK)
        if addons().get(SKIN) != SKIN_VERSION:
            raise Stop("Arctic Fuse 2 is version {}, and Kodi Mods needs {}. Don't go on until Kodi Mods has been updated for it.".format(
                addons().get(SKIN), SKIN_VERSION))
        missing = [i for i in WITH_SKIN + WITH_PACK if i not in addons()]
        if missing:
            raise Stop("Not on this box, or switched off: {}.".format(names(missing)))
        bar.update(90, TITLE, "Nearly done")
        if HARMONY not in addons() and xbmcgui.Dialog().yesno(
                TITLE, "Does this box use a Harmony remote with Home Assistant?[CR]Only one box should.", nolabel="No", yeslabel="Yes", defaultbutton=xbmcgui.DLG_YESNO_NO_BTN):
            install(HARMONY)
        let_kodi_mods_finish()
    finally:
        bar.close()
    switch_skin()
    xbmc.executebuiltin("RunScript({},newbox)".format(MODS))


if __name__ == "__main__":
    try:
        run()
    except Stop as stop:
        log(str(stop))
        xbmcgui.Dialog().ok(TITLE, str(stop))
