# -*- coding: utf-8 -*-
"""
YouTube's Loading Directory box: YouTube shows it every time it loads a list, so a home row made from a YouTube search showed it each
time the row loaded again. YouTube leaves the box out when the address asks it to, so that's added to this profile's own rows.
"""
import json
import os

import xbmcvfs

import mods

ROWS = "special://profile/addon_data/script.skinvariables/nodes/dynamic/"
YOUTUBE, QUIET = "plugin://plugin.video.youtube/", "hide_progress="


def quiet(value):
    if isinstance(value, dict):
        return {k: quiet(v) for k, v in value.items()}
    if isinstance(value, list):
        return [quiet(v) for v in value]
    if isinstance(value, str) and value.startswith(YOUTUBE) and "/play/" not in value and QUIET not in value:
        return value + ("&" if "?" in value else "?") + QUIET + "true"
    return value


def check():
    """How many files were changed."""
    folder, changed = xbmcvfs.translatePath(ROWS), 0
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        path = os.path.join(folder, name)
        data = mods.read(path) if name.endswith(".json") else None
        if not data or YOUTUBE.encode() not in data:
            continue
        try:
            before = json.loads(data.decode("utf-8-sig"))
        except ValueError:
            continue
        after = quiet(before)
        if after != before:
            mods.write(path, json.dumps(after, indent=4, ensure_ascii=False).encode("utf-8"))
            changed += 1
    return changed
