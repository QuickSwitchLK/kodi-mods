# -*- coding: utf-8 -*-
"""
Folder Pictures: a neon picture for each source that has a name we know.

Kodi doesn't look inside a source for its picture, it has to be told which one to use in sources.xml, so that's what this does,
in every profile on the box. The skin finds the background, its soft version and the title logo from the square's own file name:
music.jpg, music.jpg-background.jpg, music.jpg-blur.jpg and music.jpg-logo.png.

A row of the same folders made by hand in the skin's menus has its own icons, so items there with a plain Kodi icon get the square too.
The skin saves the address of a picture picked there as image://special%3a%2f%2f..., which the background and title logo can't be
worked out from, so ours are written out plainly again.

Only the picture line is ever changed. A source with a picture somebody chose is left alone. Nothing from sources.xml goes in the log.
"""
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from urllib.parse import unquote
from xml.sax.saxutils import unescape

import xbmcgui
import xbmcvfs

import mods

PICTURES = "special://home/addons/{}/resources/folders/".format(mods.ADDON_ID)
OURS = "kodimods/resources/folders/"
KNOWN = {"my movies": "movies-clapper", "my movies 4k": "movies-4k-clapper", "my tv series": "tv-series", "my tv shows": "tv-series",
         "my tv series extras": "tv-series-extras", "my ufc collection": "ufc-letters", "my music videos": "music-videos",
         "my new nas downloads": "new-nas-downloads", "my multimedia": "multimedia", "my new entertainment": "new-entertainment-arrow",
         "my new movies": "new-movies-yellow", "my clean movies": "clean-movies-yellow", "my arr stack downloads": "arr-stack-downloads",
         "my music": "music", "my pictures": "pictures", "my new downloads": "new-nas-downloads", "my new tv series": "new-tv-series",
         "my new music": "new-music", "my new radarr downloads": "new-radarr-downloads", "my new lidarr downloads": "new-lidarr-downloads",
         "my new sportarr downloads": "new-sportarr-downloads", "my new jdownloader downloads": "new-jdownloader-downloads",
         "my clean tv series": "clean-tv-series", "my clean music": "clean-music", "my clean books": "clean-books", "my clean ufc": "clean-ufc",
         "my new game roms": "new-game-roms", "my clean entertainment": "clean-entertainment", "my clean entertaiment": "clean-entertainment"}
# a new drawing gets a new file name, because Kodi keeps showing its own copy of the old one
RENAMED = {"ufc-collection.jpg": "ufc-letters.jpg", "new-movies.jpg": "new-movies-yellow.jpg", "clean-movies.jpg": "clean-movies-yellow.jpg",
           "movies.jpg": "movies-clapper.jpg", "movies-4k.jpg": "movies-4k-clapper.jpg", "new-entertainment.jpg": "new-entertainment-arrow.jpg"}
PLAIN = re.compile(r"/(?:Default(?:Network|HardDisk|Folder|Video|Movies|TVShows|MusicVideos|Music|Pictures)|icons/(?:folder|filebox))\.png$")
SOURCE = re.compile(r"<source>.*?</source>", re.S)
PICTURE = re.compile(r"[ \t]*<thumbnail\b[^>]*?(?:/>|>(.*?)</thumbnail>)[ \t]*(?:\r?\n)?", re.S)


def picture_for(name):
    """"My Movies - [ 4K Bluray ]" is My Movies 4K: what's in brackets or after an arrow only counts if it says 4K.
    A number in front, as in "05 ] - My New TV Series", doesn't count."""
    name = re.sub(r"^[\s\[(]*\d+[\s\])]*-?\s*(?=my\b)", "", name.lower())
    start = re.split(r"\[|\u21aa|\u2192", name, maxsplit=1)
    words = re.sub(r"[^a-z0-9]+", " ", re.sub(r"['\u2019]", "", start[0])).strip()
    if len(start) > 1 and re.search(r"\b4k\b", start[1]) and words == "my movies":
        words += " 4k"
    return KNOWN.get(words)


def one(text, on):
    """One <source>, with our picture put in or taken out."""
    name = re.search(r"<name>(.*?)</name>", text, re.S)
    found = PICTURE.search(text)
    chosen = (found.group(1) or "").strip() if found else ""
    if not name or (chosen and OURS not in chosen):
        return text
    picture = picture_for(unescape(name.group(1), {"&quot;": '"', "&apos;": "'"})) if on else None
    want = PICTURES + picture + ".jpg" if picture else ""
    if chosen.endswith(want.split("://")[-1]) if want else not chosen:
        return text
    text = PICTURE.sub("", text, count=1)
    if want:
        line = '<thumbnail pathversion="1">{}</thumbnail>'.format(want)
        space = re.search(r"(\r?\n[ \t]*)<name>", text)
        text = re.sub(r"</name>", lambda m: "</name>" + (space.group(1) if space else "") + line, text, count=1)
    return text


def changed(text, on):
    for part in ("video", "music", "pictures"):
        text = re.sub(r"<{0}>.*?</{0}>".format(part), lambda m: SOURCE.sub(lambda s: one(s.group(0), on), m.group(0)), text, flags=re.S)
    return text


def menu_items(node, on, plain):
    """Goes through a menu and swaps the icons. plain remembers what each one had, so it can go back. Returns how many changed."""
    count = 0
    if isinstance(node, list):
        return sum(menu_items(x, on, plain) for x in node)
    if not isinstance(node, dict):
        return 0
    icon, key = node.get("icon") or "", node.get("guid") or node.get("label") or ""
    file = unquote(icon).split(OURS)[-1].rstrip("/") if OURS in unquote(icon) else ""
    if on and file and (icon.startswith("image://") or file in RENAMED):
        node["icon"] = PICTURES + RENAMED.get(file, file)
        count += 1
    elif on and PLAIN.search(icon) and "://" in (node.get("path") or ""):
        picture = picture_for(node.get("label") or "")
        if picture:
            plain[key] = icon
            node["icon"] = PICTURES + picture + ".jpg"
            count += 1
    elif not on and OURS in unquote(icon):
        node["icon"] = plain.get(key, "special://skin/media/DefaultNetwork.png")
        count += 1
    # everything inside it as well: some add-ons keep a menu's own items further down than submenu and widgets
    return count + sum(menu_items(x, on, plain) for x in list(node.values()) if isinstance(x, (dict, list)))


def menus(folder, on, mysetup):
    """The skin's menus of one profile. Returns the names of the files that changed."""
    top = os.path.join(xbmcvfs.translatePath(folder), "addon_data")
    nodes = os.path.join(top, *(mysetup.NODES + mysetup.SKIN).split("/"))
    kept = os.path.join(top, mods.ADDON_ID, "menu icons.json")
    try:
        plain = json.loads(mods.read(kept) or b"{}")
    except ValueError:
        plain = {}
    done = []
    for name in sorted(os.listdir(nodes)) if os.path.isdir(nodes) else []:
        if not name.endswith(".json"):
            continue
        path = os.path.join(nodes, name)
        try:
            menu = json.loads(mods.read(path) or b"null")
        except ValueError:
            continue
        if menu_items(menu, on, plain):
            mods.write(kept, json.dumps(plain, indent=1).encode("utf-8"))
            mods.write(path, json.dumps(menu, indent=4, ensure_ascii=False).encode("utf-8"))
            done.append(name)
    return done


def refresh_rows(names, skin):
    """The skin keeps its menus in memory. Drop those, and change the address of the rows so they're read again."""
    home = xbmcgui.Window(10000)
    for name in names:
        home.clearProperty("SkinVariables.ShortcutsNode.{}-{}".format(skin, name))
    home.setProperty("SkinVariables.ShortcutsNode.Reload", str(time.time()))


def check(on):
    """Every profile on this box. Returns how many lists of sources were changed."""
    import mysetup
    count = 0
    rows = 0
    for name, folder in mysetup.profiles().items():
        changed_menus = menus(folder, on, mysetup)
        rows += len(changed_menus)
        if changed_menus and name == mysetup.this_profile():
            refresh_rows(changed_menus, mysetup.SKIN)
        path = os.path.join(xbmcvfs.translatePath(folder), "sources.xml")
        have = mods.read(path)
        if not have:
            continue
        try:
            text = have.decode("utf-8")
            ET.fromstring(have)
            want = changed(text, on)
            ET.fromstring(want.encode("utf-8"))
        except (ValueError, ET.ParseError):
            mods.log("A list of sources couldn't be read, so it was left alone")
            continue
        if want != text:
            mods.write(path, want.encode("utf-8"))
            count += 1
    mods.log("Folder Pictures: {} ({} lists of sources and {} menus changed)".format("on" if on else "off", count, rows))
    return count
