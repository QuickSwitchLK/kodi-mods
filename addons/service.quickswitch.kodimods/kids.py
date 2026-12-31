# -*- coding: utf-8 -*-
"""Kids Collections: adds two rows to the Family Hub page of this profile's menu, collections for the kids and the movies in the one you're on.

A collection is in when it has Family movies rated G or PG, or when every movie in it is rated G or PG, whatever its genre. A movie with
a higher rating, or none, never shows. A smart playlist can't say "every movie in the collection", so refresh() works out which ones they are
and writes their names in the playlist. It does that when Kodi starts and after the library is updated or cleaned."""
import json
import os
import shutil
import time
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


def playlist():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources", "playlists", "KidsCollections.xsp")


def ratings():
    """The ratings that count, straight from the playlist, so there's only one list of them."""
    tree = ElementTree.parse(playlist())
    return {v.text.lower() for v in tree.findall("rule[@field='mpaarating']/value")}


def find():
    """The names of the collections that belong in the row, and how many Family movies in collections have no rating. None if Kodi has no answer."""
    movies = ask_kodi("VideoLibrary.GetMovies", properties=["mpaa", "genre", "set", "setid"]).get("movies")
    if not movies:
        return None  # nothing there, or the library can't be reached just now
    good, sets, unrated = ratings(), {}, 0
    for m in movies:
        if m.get("setid"):
            rating, family = (m.get("mpaa") or "").strip().lower(), "family" in [g.lower() for g in m.get("genre") or []]
            sets.setdefault(m["set"], []).append((rating in good, family))
            unrated += family and not rating
    # Kodi leaves out a collection with only one movie in it, unless its own setting says otherwise
    least = 1 if ask_kodi("Settings.GetSettingValue", setting="videolibrary.groupsingleitemsets").get("value") else 2
    names = [name for name, films in sets.items() if len(films) >= least
             and (all(ok for ok, _ in films) or sum(ok and family for ok, family in films) >= least)]
    return sorted(names), unrated


def save(names):
    """Put these collections in the playlist. With none, it goes back to asking for Family movies. True if that changed it."""
    tree = ElementTree.parse(playlist())
    rule = next(r for r in tree.findall("rule") if r.get("field") in ("genre", "set"))
    before = rule.get("field"), [v.text for v in rule.findall("value")]
    after = ("set", names) if names else ("genre", ["Family"])
    if before == after:
        return False
    for value in rule.findall("value"):
        rule.remove(value)
    rule.set("field", after[0])
    for name in after[1]:
        ElementTree.SubElement(rule, "value").text = name
    mods.write(playlist(), ElementTree.tostring(tree.getroot(), encoding="utf-8", xml_declaration=True))
    return True


def refresh(monitor):
    """Bring the row up to date, in a profile that has it."""
    if xbmc.getSkinDir() != SKIN or LIST.encode() not in (mods.read(menu_file()) or b""):
        return
    found = find()
    if found and save(found[0]):
        mods.log("Kids Collections: {} collections now".format(len(found[0])))
        mods.reload_skin(monitor, False)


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
    names, unrated = find() or ([], 0)
    changed = save(names)
    info = said(len(names), unrated)
    if after == before:
        if changed:
            show_menu()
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
