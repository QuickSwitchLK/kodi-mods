# -*- coding: utf-8 -*-
"""
Harmony Helper status screen.

Opened from Kodi's add-on menu (Add-ons › Program Add-ons › Harmony Helper)
or the "Open Full Status Screen" button in the add-on's Status settings tab.
Shows what the background service last wrote to status.json, in a scrollable window
with word wrap (unlike the corner notifications, which cut long messages off).
"""
import json
import os
import sys

import xbmcaddon
import xbmcgui
import xbmcvfs

ADDON_ID = "service.quickswitch.harmonyhelper"
COLOURS = {"warning": "FFFFB74D", "error": "FFEF5350"}  # amber, red (Kodi wants ARGB)
GREEN, RED, GREY = "FF66BB6A", "FFEF5350", "FF9E9E9E"


def coloured(text, good):
    return "[COLOR {}]{}[/COLOR]".format(GREEN if good else RED, text)


def line(label, value):
    return "[B]{}:[/B] {}".format(label, value if value not in (None, "") else "[COLOR {}]–[/COLOR]".format(GREY))


def build(s):
    bt = s.get("bluetooth", {})
    out = [
        "[B]Harmony Helper[/B]  v{}".format(s.get("version", "?")),
        "[COLOR {}]Updated {} · Running since {}[/COLOR]".format(GREY, s.get("updated", "?"), s.get("started", "?")),
        "",
        "[B]Now[/B]",
        line("Status", s.get("status")),
        line("Harmony", s.get("harmony_activity")),
        line("Follows", s.get("harmony_entity")),
        line("Auto Shutdown", s.get("auto_shutdown")),
        line("Activities That Keep the Box On", s.get("keep_on_activities")),
        "",
        "[B]Home Assistant[/B]",
        line("Connection", coloured(s.get("home_assistant"), s.get("home_assistant") == "Connected")),
        line("Address", s.get("home_assistant_url")),
        line("Status Sensor Updates", coloured(s.get("sensor_updates"), s.get("sensor_updates") == "Working")),
        "",
        "[B]Bluetooth[/B]",
    ]
    if not bt.get("enabled"):
        out.append(line("Bluetooth Watch", "Switched Off in Settings"))
    else:
        state = bt.get("state", "")
        out += [
            line("Harmony Keyboard", coloured(state, state == "Connected")),
            line("Device", bt.get("device")),
            line("Drops / Reconnects / Bluetooth Resets", "{} / {} / {}".format(
                bt.get("drops", 0), bt.get("reconnects", 0), bt.get("resets", 0))),
            line("Last Drop", "{} after {}".format(bt["last_drop"], (bt.get("last_drop_idle") or "").lower())
                 if bt.get("last_drop") else None),
            line("Last Reconnect", bt.get("last_reconnect")),
            line("Auto-Reconnect", "On" if bt.get("auto_reconnect") else "Off"),
            line("Check Every", bt.get("check_every")),
            line("Fresh Link at Start", bt.get("fresh_link_at_start")),
            line("Dongle USB Power-Saving", bt.get("dongle_power_saving")),
        ]
    out += [
        "",
        line("Detailed Logging", "On" if s.get("detailed_logging") else "Off"),
        "",
        "[B]Recent Events (Newest First)[/B]",
    ]
    events = s.get("events") or []
    if not events:
        out.append("[COLOR {}]Nothing yet.[/COLOR]".format(GREY))
    for e in events:
        if not e.get("time"):
            out.append("[COLOR {}]{}[/COLOR]".format(GREY, e.get("message", "")))
            continue
        msg = e.get("message", "")
        colour = COLOURS.get(e.get("level"))
        if colour:
            msg = "[COLOR {}]{}[/COLOR]".format(colour, msg)
        out.append("[COLOR {}]{}[/COLOR]  {}".format(GREY, e["time"], msg))
    return "\n".join(out)


def main():
    addon = xbmcaddon.Addon(ADDON_ID)
    path = os.path.join(xbmcvfs.translatePath(addon.getAddonInfo("profile")), "status.json")
    try:
        with open(path, encoding="utf-8") as f:
            snapshot = json.load(f)
        text = build(snapshot)
    except Exception:
        text = ("No status yet. The background service writes it a few seconds after Kodi starts.\n\n"
                "If this stays empty, check the add-on is enabled in My Add-ons › Services.")
    xbmcgui.Dialog().textviewer("Harmony Helper Status", text)


if __name__ == "__main__":
    if sys.argv[1:] == ["choose"]:
        import rooms
        rooms.choose()
    else:
        main()
