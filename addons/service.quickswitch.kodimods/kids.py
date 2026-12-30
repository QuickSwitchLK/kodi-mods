# -*- coding: utf-8 -*-
"""Kids Collections: adds two rows to the Family Hub page of this profile's menu, collections of Family movies rated G or PG and the movies in the one you're on."""
import json
import os
import shutil
import time
from collections import Counter
from xml.etree import ElementTree

import xbmc
import xbmcgui
import xbmcvfs

import mods

SKIN = "skin.arctic.fuse.2"
PAGE = "Family Hub"
FILE = "skinvariables-shortcut-sidemenu.json"
LIST = "special://home/addons/{}/resources/playlists/KidsCollections.xsp".format(mods.ADDON_ID)
ICONS = "special://skin/extras/icons/"
ROWS = [
    {"label": "Kids Collections", "path": LIST, "icon": ICONS + "sets.png", "target": "videos", "guid": "guid-kmkids01", "widget_style": "Poster"},
    # shows what's in the highlighted item of the row above it, so the two have to stay together
    {"label": "Stacked Folder", "path": "Stacked_Folder", "icon": ICONS + "list-ol.png", "target": "", "guid": "guid-kmkids02", "widget_style": "Poster", "widget_autoscroll": ""},
]


def ask_kodi(method, **params):
    try:
        return json.loads(xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}))).get("result") or {}
    except ValueError:
        return {}


def ratings():
    """The ratings that count, straight from the playlist, so there's only one list of them."""
    tree = ElementTree.parse(os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources", "playlists", "KidsCollections.xsp"))
    return {v.text.lower() for v in tree.findall("rule[@field='mpaarating']/value")}


def counts():
    """How many collections the row has, and how many Family movies in collections have no rating, so are left out."""
    movies = ask_kodi("VideoLibrary.GetMovies", properties=["mpaa", "setid"], filter={"field": "genre", "operator": "is", "value": "Family"}).get("movies") or []
    movies = [(m["setid"], (m.get("mpaa") or "").strip().lower()) for m in movies if m.get("setid")]
    good = ratings()
    sizes = Counter(s for s, rating in movies if rating in good)
    # Kodi leaves out a collection with only one movie in it, unless its own setting says otherwise
    least = 1 if ask_kodi("Settings.GetSettingValue", setting="videolibrary.groupsingleitemsets").get("value") else 2
    return len([1 for n in sizes.values() if n >= least]), len([1 for _, rating in movies if not rating])


def said(collections, unrated):
    text = "{} collection{} so far.".format(collections or "No", "" if collections == 1 else "s")
    if unrated:
        text += " {} Family movie{} in collections left out for having no rating.".format(unrated, " is" if unrated == 1 else "s are")
    return text


def with_rows(menu):
    """The menu with the rows added after the page's movie rows. None if the page isn't there, the same menu if they already are."""
    page = next((x for x in menu if isinstance(x, dict) and x.get("label") == PAGE), None)
    if page is None:
        return None
    rows = page.get("widgets") or []
    if not any(r.get("path") == LIST for r in rows):
        films = [i for i, r in enumerate(rows) if "Movies" in (r.get("label") or "")]
        at = films[-1] + 1 if films else 0
        page["widgets"] = rows[:at] + [dict(r) for r in ROWS] + rows[at:]
    return menu


def menu_file():
    return xbmcvfs.translatePath("special://profile/addon_data/script.skinvariables/nodes/{}/{}".format(SKIN, FILE))


def forget_menu(name=FILE):
    """The skin keeps its menus in memory, so it has to let go of this one to see the change."""
    xbmcgui.Window(10000).clearProperty("SkinVariables.ShortcutsNode.{}-{}".format(SKIN, name))


def rebuild_next():
    """The skin makes its rows again the next time it loads."""
    forget_menu()
    xbmc.executebuiltin("Skin.Reset(script-skinvariables-generator-hash)", True)
    xbmc.executebuiltin("Skin.SetString(Shortcuts.RebuildDateTime,{})".format(time.strftime("%Y-%m-%d_%H:%M:%S")), True)


def show_menu():
    rebuild_next()
    xbmc.executebuiltin("ReloadSkin()", True)


def run():
    box = xbmcgui.Dialog()
    path = menu_file()
    if xbmc.getSkinDir() != SKIN:
        return box.ok("Kids Collections", "This needs Arctic Fuse 2.")
    try:
        before = json.loads((mods.read(path) or b"[]").decode("utf-8-sig"))
    except ValueError:
        return box.ok("Kids Collections", "This profile's menu couldn't be read, so nothing changed.")
    after = with_rows(json.loads(json.dumps(before)))
    if after is None:
        return box.ok("Kids Collections", "This profile's menu has no {}. Switch to the profile that has it and try again.".format(PAGE))
    info = said(*counts())
    if after == before:
        return box.ok("Kids Collections", "The rows are already on {}. {}".format(PAGE, info))
    if not box.yesno("Kids Collections", "Add Kids Collections to {}? {}".format(PAGE, info), yeslabel="OK", nolabel="Cancel"):
        return None
    keep = xbmcvfs.translatePath("special://profile/addon_data/{}/".format(mods.ADDON_ID))
    os.makedirs(keep, exist_ok=True)
    shutil.copyfile(path, os.path.join(keep, "menu before kids collections.json"))
    mods.write(path, json.dumps(after, indent=4, ensure_ascii=False).encode("utf-8"))
    show_menu()
    box.notification("Kodi Mods", "Kids Collections is on {}".format(PAGE), xbmcgui.NOTIFICATION_INFO, 5000, False)
    return True
