# -*- coding: utf-8 -*-
"""
Folder Pictures, for the real folders inside the source called My Multimedia.

Kodi and the skin look for a real folder's pictures in the folder itself, so they're copied in: into each folder in
resources/infolders that's also in the source. It runs in the profile that has that source, each time the profile opens.

A picture is written only if it's missing, or if it's an older one of ours (ours.txt lists every one we've ever sent out).
Any other picture was put there by somebody and is left alone. Nothing is ever deleted. Addresses never go in the log, only folder names.
"""
import hashlib
import json
import os
import xml.etree.ElementTree as ET

import xbmcgui
import xbmcvfs

import folders
import mods

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources", "infolders")
SOURCE = "multimedia"
TRIES, WAIT = 3, 20  # the network can be slow to come up after a start


def addresses():
    """Where this profile's My Multimedia is."""
    try:
        root = ET.fromstring(mods.read(xbmcvfs.translatePath("special://profile/sources.xml")) or b"<sources/>")
    except ET.ParseError:
        return []
    found = []
    for source in root.findall("./video/source"):
        if folders.picture_for(source.findtext("name") or "") == SOURCE:
            for path in source.findall("path"):
                path = (path.text or "").strip()
                if path and not path.startswith(("multipath:", "plugin:", "videodb:")):
                    found.append(path if path[-1] in "/\\" else path + ("\\" if "\\" in path else "/"))
    return found


def data_file():
    return os.path.join(xbmcvfs.translatePath("special://profile/addon_data/" + mods.ADDON_ID), "pictures in folders.json")


def wanted(path, data, ours, listed):
    """True if our picture should be written there. A network hiccup must never make somebody's own picture look missing."""
    if not xbmcvfs.exists(path):
        return not listed
    if xbmcvfs.Stat(path).st_size() == len(data):
        return False
    with xbmcvfs.File(path) as f:
        have = bytes(f.readBytes())
    return bool(have) and hashlib.sha256(have).hexdigest() in ours


def put(path, data):
    with xbmcvfs.File(path, "w") as f:
        ok = f.write(bytearray(data))
    return bool(ok) and xbmcvfs.exists(path) and xbmcvfs.Stat(path).st_size() == len(data)


def fill(top, ours, state, save):
    """One address. Returns (folders found, pictures copied, pictures that wouldn't go in)."""
    there = {name.lower(): name for name in xbmcvfs.listdir(top)[0]}
    found = copied = failed = 0
    for name in sorted(os.listdir(HERE)):
        if not os.path.isdir(os.path.join(HERE, name)) or name.lower() not in there:
            continue
        found += 1
        files = {f.lower() for f in xbmcvfs.listdir(top + there[name.lower()] + top[-1])[1]}
        for file in sorted(os.listdir(os.path.join(HERE, name))):
            data, key = mods.read(os.path.join(HERE, name, file)), name + "/" + file
            path = top + there[name.lower()] + top[-1] + file
            # one that was cut off halfway last time isn't somebody's own picture, so it's written again
            if key not in state["halfway"] and not wanted(path, data, ours, file in files):
                continue
            state["halfway"] = sorted(set(state["halfway"]) | {key})
            save()
            if not put(path, data):
                failed += 1
                break  # the rest of this folder won't go in either
            state["halfway"].remove(key)
            save()
            copied += 1
    return found, copied, failed


def check(monitor):
    tops = addresses()
    if not tops:
        return
    try:
        state = json.loads(mods.read(data_file()) or b"{}")
    except ValueError:
        state = {}
    state = {"halfway": list(state.get("halfway") or []), "told": bool(state.get("told"))}
    save = lambda: mods.write(data_file(), json.dumps(state, indent=1).encode("utf-8"))
    ours = set((mods.read(os.path.join(HERE, "ours.txt")) or b"").decode("ascii").split())
    found = copied = failed = 0
    for top in tops:
        for turn in range(TRIES):
            if turn and monitor.waitForAbort(WAIT):
                return
            result = fill(top, ours, state, save)
            if result[0]:
                break
        found, copied, failed = found + result[0], copied + result[1], failed + result[2]
    mods.log("Pictures in folders: {} folders, {} copied, {} couldn't be written".format(found, copied, failed))
    box = xbmcgui.Dialog()
    icon = os.path.join(os.path.dirname(HERE), os.pardir, "icon.png")
    if failed and not state["told"]:
        state["told"] = True
        save()
        box.ok("Folder Pictures", "The pictures couldn't be copied into {} of your folders. Kodi's login may only be allowed to read there.[CR][CR]"
               "Allow it to write to that folder on the NAS, or leave it as it is. You won't be asked again.".format(failed))
    elif found and not failed and state["told"]:
        state["told"] = False
        save()
    if copied:
        box.notification("Folder Pictures", "{} pictures copied into your folders".format(copied) if copied > 1 else "1 picture copied into your folders", os.path.normpath(icon), 5000)
        import mysetup
        folders.refresh_rows([], mysetup.SKIN)
