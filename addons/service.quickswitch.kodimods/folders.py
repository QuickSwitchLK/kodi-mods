# -*- coding: utf-8 -*-
"""
Folder Pictures: a neon picture for each source that has a name we know.

Kodi doesn't look inside a source for its picture, it has to be told which one to use in sources.xml, so that's what this does,
in every profile on the box. The skin finds the background, its soft version and the title logo from the square's own file name:
movies.jpg, movies.jpg-background.jpg, movies.jpg-blur.jpg and movies.jpg-logo.png.

Only the picture line is ever changed. A source with a picture somebody chose is left alone. Nothing from sources.xml goes in the log.
"""
import os
import re
import xml.etree.ElementTree as ET
from xml.sax.saxutils import unescape

import xbmcvfs

import mods

PICTURES = "special://home/addons/{}/resources/folders/".format(mods.ADDON_ID)
OURS = "kodimods/resources/folders/"
KNOWN = {"my movies": "movies", "my movies 4k": "movies-4k", "my tv series": "tv-series", "my tv shows": "tv-series",
         "my tv series extras": "tv-series-extras", "my ufc collection": "ufc-collection", "my music videos": "music-videos",
         "my new nas downloads": "new-nas-downloads", "my multimedia": "multimedia", "my new entertainment": "new-entertainment",
         "my new movies": "new-movies", "my clean movies": "clean-movies", "my arr stack downloads": "arr-stack-downloads",
         "my music": "music", "my pictures": "pictures"}
SOURCE = re.compile(r"<source>.*?</source>", re.S)
PICTURE = re.compile(r"[ \t]*<thumbnail\b[^>]*?(?:/>|>(.*?)</thumbnail>)[ \t]*(?:\r?\n)?", re.S)


def picture_for(name):
    """"My Movies - [ 4K Bluray ]" is My Movies 4K: what's in brackets or after an arrow only counts if it says 4K."""
    start = re.split(r"\[|\u21aa|\u2192", name.lower(), maxsplit=1)
    words = re.sub(r"[^a-z0-9]+", " ", start[0]).strip()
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


def check(on):
    """Every profile on this box. Returns how many lists of sources were changed."""
    import mysetup
    count = 0
    for folder in mysetup.profiles().values():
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
    mods.log("Folder Pictures: {} ({} changed)".format("on" if on else "off", count))
    return count
