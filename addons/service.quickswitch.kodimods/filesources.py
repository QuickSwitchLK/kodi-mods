# -*- coding: utf-8 -*-
"""
Sort My File Sources: finds folders that have a picture in Kodi Mods and aren't sources yet, adds the ones you tick, and splits the File Sources
row on the home screen into NAS Sources, New File Sources, Clean File Sources and Library Sources. Works on the profile that's open.
"""
import json
import os
import re
import shutil
import xml.etree.ElementTree as ET
from urllib.parse import quote, unquote
from xml.sax.saxutils import escape, unescape

import xbmc
import xbmcgui
import xbmcvfs

import folders
import kids
import mods

TITLE = "Sort My File Sources"
OLD_ROW = "File Sources"
ROWS = (("NAS Sources", "guid-kmsrc00"), ("New File Sources", "guid-kmsrc01"), ("Clean File Sources", "guid-kmsrc02"), ("Library Sources", "guid-kmsrc03"))
LIBRARY = len(ROWS) - 1
# the order inside a row, by picture. Anything not here keeps its place, after these
ORDER = ("new-nas-downloads", "arr-stack-downloads", "new-jdownloader-downloads",
         "new-movies-yellow", "new-tv-series", "new-sportarr-downloads", "new-radarr-downloads", "new-lidarr-downloads", "new-music",
         "clean-movies-yellow", "clean-tv-series", "clean-ufc", "clean-music",
         "movies-clapper", "movies-4k-clapper", "tv-series", "ufc-letters", "music", "music-videos", "tv-series-extras")
NEVER = ("multimedia", "new-entertainment-arrow",  # these have a page of their own
         "new-game-roms", "clean-books")  # Kodi can't do anything with these
BESIDE = {"clean-entertainment": "new-entertainment-arrow"}  # goes next to this one, wherever that is in the menus, and never under File Sources
# holds folders that aren't for everyone. Outside the main profile it's only used as a source that lists the folders it may show, one by one
PICKED = ("arr-stack-downloads",)
NUMBER = re.compile(r"^[\s\[(]*\d+[\s\])]*-?\s*(?=my\b)", re.I)


def tidy(name):
    """"05 ] - My New TV Series" is My New TV Series."""
    return NUMBER.sub("", name).strip()


def same_place(path):
    """An address without any login, so two ways of writing the same folder match."""
    return re.sub(r"^(\w+://)[^/]*@", r"\1", unquote(path or "")).rstrip("/\\").lower()


def row_for(label):
    if folders.picture_for(label) in ORDER[:3]:
        return 0
    words = tidy(label).lower()
    return 1 if words.startswith("my new ") else 2 if words.startswith("my clean ") else LIBRARY


def place(label):
    picture = folders.picture_for(label)
    return ORDER.index(picture) if picture in ORDER else len(ORDER)


def is_row(widget):
    return isinstance(widget, dict) and widget.get("path") == "Custom_Submenu" and (
        widget.get("label") == OLD_ROW or widget.get("guid") in [g for _, g in ROWS])


def page_with_rows(menu):
    return next((p for p in menu if isinstance(p, dict) and any(is_row(w) for w in p.get("widgets") or [])), None)


def items_on(page):
    return [i for w in page.get("widgets") or [] if is_row(w) for i in w.get("submenu") or []]


def sources(text):
    """Name and address of each video source. One with several folders gets the kind of address Kodi uses for that."""
    part = re.search(r"<video>.*?</video>", text, re.S)
    clean = lambda x: unescape(x.strip(), {"&quot;": '"', "&apos;": "'"})
    found = []
    for one in folders.SOURCE.findall(part.group(0)) if part else []:
        name, paths = re.search(r"<name>(.*?)</name>", one, re.S), [clean(x) for x in re.findall(r"<path\b[^>]*>(.*?)</path>", one, re.S)]
        if name and paths:
            found.append((clean(name.group(1)), joined(paths)))
    return found


def allowed(picture, path, there, main):
    """Whether this folder may be used in this profile."""
    return picture not in PICKED or (there and (main or path.startswith("multipath:")))


def joined(paths):
    """Several folders as one address, the way Kodi writes it."""
    return paths[0] if len(paths) == 1 else "multipath://" + "".join(quote(x, safe="") + "/" for x in paths)


def split_up(path):
    return [unquote(x) for x in path[len("multipath://"):].split("/") if x] if path.startswith("multipath:") else [path]


def repoint(items, listed, main):
    """A PICKED entry that opens a folder which is no longer a source gets the source that took over. Returns the names changed."""
    known, by_picture, changed = {same_place(p) for _, p in listed}, {}, []
    for name, path in listed:
        picture = folders.picture_for(name)
        if picture in PICKED and allowed(picture, path, True, main):
            by_picture.setdefault(picture, path)
    for item in items:
        path = by_picture.get(folders.picture_for(item.get("label") or ""))
        if path and same_place(item.get("path")) not in known:
            item["path"] = path
            changed.append(item["label"])
    return changed


def look(listed, items, beside, main=True):
    """What could be added: sources that aren't on the home screen yet, then folders beside the New and Clean ones that aren't sources yet.
    Each is name, address, picture, and whether Kodi has it as a source already. beside: the BESIDE ones that have a spot to go to."""
    wanted = lambda picture: picture and picture not in NEVER and (picture not in BESIDE or picture in beside)
    now = [{"label": n, "path": p} for n, p in items]
    repoint(now, listed, main)
    items = [(i["label"], i["path"]) for i in now]
    fine = [(n, p) for n, p in items if allowed(folders.picture_for(n), p, True, main)]
    have, shown = {same_place(p) for _, p in fine}, {folders.picture_for(n) for n, _ in fine}
    found, places = [], []
    for name, path in listed:
        picture = folders.picture_for(name)
        if wanted(picture) and allowed(picture, path, True, main) and picture not in shown and same_place(path) not in have:
            found.append((name, path, picture, True))
            have.add(same_place(path))
            shown.add(picture)
    for name, path in items + listed:
        above = path.rstrip("/").rsplit("/", 1)[0] + "/"
        if row_for(name) < LIBRARY and not path.startswith("multipath:") and above.count("/") > 3 and same_place(above) not in [same_place(x) for x in places]:
            places.append(above)
    known = {same_place(p) for _, p in listed}
    for above in places:
        try:
            inside = xbmcvfs.listdir(above)[0]
        except Exception:
            continue
        for name in sorted(inside):
            name = name.rstrip("/")
            picture, path = folders.picture_for(name), above + name + "/"
            if wanted(picture) and (picture not in PICKED or not main) and picture not in shown and same_place(path) not in have and row_for(name) < LIBRARY:
                found.append((tidy(name), path, picture, same_place(path) in known and allowed(picture, path, True, main)))
                have.add(same_place(path))
                shown.add(picture)
    return sorted(found, key=lambda f: (row_for(f[0]), place(f[0])))


def pick(chosen, main):
    """For each PICKED folder that isn't a source yet, ask which folders inside it to show. None ticked: it isn't added."""
    done = []
    for name, path, picture, there in chosen:
        if picture in PICKED and not there and not main:
            inside = sorted(n.rstrip("/") for n in xbmcvfs.listdir(path)[0])
            ticks = xbmcgui.Dialog().multiselect("Tick the Folders to Show in It", inside) if inside else None
            if not ticks:
                continue
            path = "multipath://" + "".join(quote(path + inside[i] + "/", safe="") + "/" for i in ticks)
        done.append((name, path, picture, there))
    return done


def add_sources(text, chosen):
    for _, path, picture, there in chosen:
        if picture in PICKED and not there:  # it takes over from a source that shows the whole folder
            whole = same_place(split_up(path)[0].rstrip("/").rsplit("/", 1)[0])
            text = re.sub(r"[ \t]*<source>.*?</source>\r?\n?", lambda m: "" if [same_place(p) for _, p in sources("<video>" + m.group(0) + "</video>")] == [whole] else m.group(0), text, flags=re.S)
    new = "".join('        <source>\n            <name>{}</name>\n            <thumbnail pathversion="1">{}</thumbnail>\n            {}'
                  "            <allowsharing>true</allowsharing>\n        </source>\n".format(escape(n), folders.PICTURES + p + ".jpg", "".join('<path pathversion="1">{}</path>\n            '.format(escape(x)) for x in split_up(a)).rstrip(" ")) for n, a, p, there in chosen if not there and p not in BESIDE)
    if not new:
        return text
    if "</video>" in text:
        return re.sub(r"[ \t]*</video>", lambda m: new + m.group(0), text, count=1)
    return re.sub(r"<video\s*/>", lambda m: "<video>\n" + new + "    </video>", text, count=1)


def sort_rows(menu, chosen, listed=(), main=True):
    """The File Sources row becomes up to four, in the same spot. Every entry it had is kept."""
    page = page_with_rows(menu)
    widgets, items = page["widgets"], items_on(page)
    repoint(items, listed, main)
    new = {c[2] for c in chosen}
    items = [i for i in items if folders.picture_for(i.get("label") or "") not in new or allowed(folders.picture_for(i.get("label") or ""), i.get("path") or "", True, main)]
    have = {same_place(i.get("path")) for i in items}
    items += [entry(*c[:3]) for c in chosen if c[2] not in BESIDE and same_place(c[1]) not in have]
    at = next(i for i, w in enumerate(widgets) if is_row(w))
    like = {k: v for k, v in widgets[at].items() if k not in ("submenu", "label", "guid")}
    like["widget_style"] = "Square"  # the pictures say what they are
    rows = []
    for n, (label, guid) in enumerate(ROWS):
        own = sorted((i for i in items if row_for(i.get("label") or "") == n), key=lambda i: place(i.get("label") or ""))
        if own:
            before = next((w for w in widgets if w.get("guid") == guid), {})
            rows.append(dict(like, **dict({k: v for k, v in before.items() if k != "submenu"}, label=label, guid=guid, submenu=own)))
    page["widgets"] = [w for w in widgets[:at] if not is_row(w)] + rows + [w for w in widgets[at:] if not is_row(w)]
    return menu


def entry(name, path, picture):
    return {"label": name, "path": path, "icon": folders.PICTURES + picture + ".jpg", "target": "videos", "guid": "guid-km{:06x}".format(hash_of(path) & 0xffffff)}


def lists_in(node):
    """Every list of menu entries, however far down. Some add-ons keep a row's own entries inside something else."""
    if isinstance(node, dict):
        for value in node.values():
            yield from lists_in(value)
    elif isinstance(node, list):
        yield node
        for value in node:
            yield from lists_in(value)


def spots(menu, beside):
    """The lists that hold the folder this one goes next to, and don't have this one yet."""
    pictures = lambda row: [folders.picture_for(i.get("label") or "") for i in row if isinstance(i, dict)]
    return [row for row in lists_in(menu) if BESIDE[beside] in pictures(row) and beside not in pictures(row)]


def other_menus():
    """This profile's other menus, by file name."""
    top, found = os.path.dirname(kids.menu_file()), {}
    for name in sorted(os.listdir(top)):
        if name.endswith(".json") and name != kids.FILE:
            try:
                found[name] = json.loads((mods.read(os.path.join(top, name)) or b"null").decode("utf-8-sig"))
            except ValueError:
                pass
    return found


def put_beside(menus, chosen):
    """Returns the menus that changed."""
    changed = {}
    for name, path, picture, _ in chosen:
        for file, menu in menus.items() if picture in BESIDE else ():
            for row in spots(menu, picture):
                at = [folders.picture_for(i.get("label") or "") for i in row].index(BESIDE[picture])
                row.insert(at + 1, entry(name, path, picture))
                changed[file] = menu
    return changed


def hash_of(text):
    import zlib
    return zlib.crc32(same_place(text).encode("utf-8"))


def run():
    box = xbmcgui.Dialog()
    if xbmc.getSkinDir() != kids.SKIN:
        return box.ok(TITLE, "This needs Arctic Fuse 2.")
    menu_path, list_path = kids.menu_file(), xbmcvfs.translatePath("special://profile/sources.xml")
    try:
        before = json.loads((mods.read(menu_path) or b"[]").decode("utf-8-sig"))
        text = (mods.read(list_path) or b"<sources>\n    <video>\n    </video>\n</sources>\n").decode("utf-8")
        ET.fromstring(text.encode("utf-8"))
    except (ValueError, ET.ParseError):
        return box.ok(TITLE, "This profile's menu or list of sources couldn't be read, so nothing changed.")
    page = page_with_rows(before)
    if page is None:
        return box.ok(TITLE, "This profile's menu has no {} row, so there's nothing to sort.".format(OLD_ROW))
    menus = other_menus()
    main = xbmcvfs.translatePath("special://profile/") == xbmcvfs.translatePath("special://masterprofile/")
    beside = {b for b in BESIDE if main and any(spots(m, b) for m in menus.values())}  # only ever in the main profile
    listed = sources(text)
    wait = xbmcgui.DialogProgressBG()
    wait.create("Kodi Mods", "Looking for folders")
    try:
        found = look(listed, [(i.get("label") or "", i.get("path") or "") for i in items_on(page)], beside, main)
    finally:
        wait.close()
    chosen = []
    if found:
        ticks = box.multiselect("Tick the Folders to Add", [f[0] for f in found])
        if ticks is None:
            return None
        chosen = pick([found[i] for i in ticks], main)
    after = sort_rows(json.loads(json.dumps(before)), chosen, listed, main)
    want = add_sources(text, chosen)
    others = put_beside(menus, chosen)
    if after == before and want == text and not others:
        return box.ok(TITLE, "It's already sorted, and there are no more folders to add.")
    ask = "Add {} folder{} and sort".format(len(chosen), "" if len(chosen) == 1 else "s") if chosen else "Sort"
    if not box.yesno(TITLE, "{} File Sources into NAS, New, Clean and Library?".format(ask), yeslabel="OK", nolabel="Cancel"):
        return None
    ET.fromstring(want.encode("utf-8"))
    keep = xbmcvfs.translatePath("special://profile/addon_data/{}/".format(mods.ADDON_ID))
    os.makedirs(keep, exist_ok=True)
    shutil.copyfile(menu_path, os.path.join(keep, "menu before sorting sources.json"))
    if want != text:
        if os.path.isfile(list_path):
            shutil.copyfile(list_path, os.path.join(keep, "sources before sorting.xml"))
        mods.write(list_path, want.encode("utf-8"))
    for name, menu in others.items():
        path = os.path.join(os.path.dirname(menu_path), name)
        shutil.copyfile(path, os.path.join(keep, "before sorting sources " + name))
        mods.write(path, json.dumps(menu, indent=4, ensure_ascii=False).encode("utf-8"))
        kids.forget_menu(name)
    mods.write(menu_path, json.dumps(after, indent=4, ensure_ascii=False).encode("utf-8"))
    mods.log("File Sources sorted, {} added".format(len(chosen)))
    kids.rebuild_next()  # before asking, in case the box is switched off instead
    if want != text and box.yesno(TITLE, "Done. Kodi has to restart to see the new folders. Restart now?", yeslabel="Restart", nolabel="Later"):
        return xbmc.executebuiltin("RestartApp")
    kids.show_menu()
    box.notification("Kodi Mods", "File Sources are sorted", xbmcgui.NOTIFICATION_INFO, 5000, False)
    return True
