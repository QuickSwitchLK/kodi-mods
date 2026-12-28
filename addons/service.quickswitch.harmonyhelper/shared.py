# -*- coding: utf-8 -*-
"""
One set of settings for every Kodi profile on this box.

Kodi keeps add-on settings apart for each profile, so the Home Assistant token had to be typed again in every one.
The settings are kept once for the box, next to the main profile's, and each profile picks them up when it starts.
A change made in any profile is there for the others. Nothing leaves this box.
"""
import json
import os
import xml.etree.ElementTree as ET

import xbmcaddon
import xbmcvfs

ADDON_ID = "service.quickswitch.harmonyhelper"
NOT_SHARED = {"migrated", "status_now", "status_bt", "status_last"}  # what this profile's copy is doing, not a choice
NEEDED = ("ha_url", "ha_token", "activity_entity")
FILE = "special://masterprofile/addon_data/{}/shared.json".format(ADDON_ID)


def keys():
    here = xbmcvfs.translatePath(xbmcaddon.Addon(ADDON_ID).getAddonInfo("path"))
    tree = ET.parse(os.path.join(here, "resources", "settings.xml"))
    return [s.get("id") for s in tree.getroot().iter("setting") if s.get("id") and s.get("id") not in NOT_SHARED]


def filled(values):
    return all((values.get(k) or "").strip() for k in NEEDED)


def load():
    try:
        with open(xbmcvfs.translatePath(FILE), encoding="utf-8") as f:
            values = json.load(f)
        return values if isinstance(values, dict) else {}
    except (OSError, ValueError):
        return {}


def current():
    addon = xbmcaddon.Addon(ADDON_ID)
    return {k: addon.getSetting(k) for k in keys()}


def save():
    """After a change. A profile that isn't set up never replaces one that is."""
    now, before = current(), load()
    if now == before or not filled(now):
        return False
    path = xbmcvfs.translatePath(FILE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".new"
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(now, f, indent=1)
    os.replace(tmp, path)  # swap it in whole, so a power cut can't leave half a file
    return True


def other_profiles():
    """The addon_data folder of every profile on this box, the main one first."""
    master = xbmcvfs.translatePath("special://masterprofile/")
    folders = [master]
    try:
        for p in ET.parse(os.path.join(master, "profiles.xml")).getroot().iter("profile"):
            folder = p.findtext("directory") or ""
            folders.append(xbmcvfs.translatePath(folder) if "://" in folder else os.path.join(master, folder))
    except (OSError, ET.ParseError):
        pass
    out = []
    for folder in folders:
        data = os.path.join(os.path.normpath(folder), "addon_data")
        if data not in out:
            out.append(data)
    return out


def pick_up(from_profile):
    """At start. Returns what happened, for the log. from_profile(addon_data folder) gives the settings saved in a profile."""
    wanted = load()
    if not filled(wanted):
        if filled(current()):
            save()
            return ""
        for data in other_profiles():  # first time: a profile that's already set up
            wanted = from_profile(data)
            if filled(wanted):
                break
        else:
            return ""
    addon, changed = xbmcaddon.Addon(ADDON_ID), 0
    for key in keys():
        if key in wanted and addon.getSetting(key) != wanted[key]:
            addon.setSetting(key, wanted[key])
            changed += 1
    save()
    return "Using this box's settings, {} changed in this profile".format(changed) if changed else ""
