# -*- coding: utf-8 -*-
"""
Choose This Room's Harmony - the button in the settings that sets this box up for the room it's in.

It asks Home Assistant for every Harmony Hub it knows, shows what each one is doing now, and fills in the settings
from what's picked. Each room gets its own status sensor, so two boxes never write over each other's. A box that
already follows the hub that's picked keeps the sensor it has.
"""
import re

import xbmcaddon
import xbmcgui

import service

TITLE = "Harmony Helper"
OFF = "power_off"  # Home Assistant's Harmony activity lists always have this choice, and nothing else does


def hubs(states):
    """Every Harmony Hub in Home Assistant: entity, room, what it's doing now and its activities."""
    found = []
    for s in states or []:
        entity, extra = s.get("entity_id") or "", s.get("attributes") or {}
        choices = extra.get("options") or []
        if entity.startswith("select.") and OFF in choices:
            room = re.sub(r"\s+activities$", "", extra.get("friendly_name") or "", flags=re.I).strip()
            found.append({"entity": entity, "now": s.get("state") or "unknown", "activities": [c for c in choices if c != OFF],
                          "room": room or re.sub(r"_activities$", "", entity[7:]).replace("_", " ").title()})
    return sorted(found, key=lambda h: h["room"].lower())


def used_by(states, entity, own_sensor):
    """The name of another box's status sensor that already follows this hub, or None."""
    for s in states or []:
        extra = s.get("attributes") or {}
        if extra.get("harmony_entity") == entity and s.get("entity_id") != own_sensor:
            return extra.get("friendly_name") or s.get("entity_id")
    return None


def sensor_for(hub):
    """The status sensor's id and name for a room."""
    ending = re.sub(r"_activities$", "", hub["entity"][7:])
    return "sensor.kodi_harmony_helper_" + ending, "Kodi - {} - Harmony Helper".format(hub["room"])


def new_settings(hub, keep_on, shut_down, before):
    """What to save. before: this box's settings as they are now."""
    values = {"activity_entity": hub["entity"], "keep_on_activities": ",".join(keep_on),
              "enabled": "true" if shut_down else "false", "switched_on": "true"}
    if hub["entity"] != before["activity_entity"]:
        values["status_entity"], values["status_name"] = sensor_for(hub)
        values["wait_for_first_use"] = "true"
    return values


def save(values):
    """The service writes its status to the same file, so look again that everything stayed in."""
    order = sorted(values, key=lambda k: k != "wait_for_first_use")  # the safety catch goes on before the hub changes
    for _ in range(3):
        addon = xbmcaddon.Addon(service.ADDON_ID)
        wrong = [k for k in order if addon.getSetting(k) != values[k]]
        if not wrong:
            return True
        for key in wrong:
            addon.setSetting(key, values[key])
    addon = xbmcaddon.Addon(service.ADDON_ID)
    return all(addon.getSetting(k) == v for k, v in values.items())


def choose():
    box, s = xbmcgui.Dialog(), service.Settings()
    typed = {}
    if not s.url:
        url = box.input("Home Assistant Address", "http://").strip().rstrip("/")
        if url in ("", "http:", "https:"):
            return
        s.url = typed["ha_url"] = url if "://" in url else "http://" + url
    if not s.token:
        s.token = typed["ha_token"] = box.input("Home Assistant Long-Lived Access Token", option=xbmcgui.ALPHANUM_HIDE_INPUT).strip()
        if not s.token:
            return
    ha = service.HomeAssistant(s)
    try:
        states = ha._request("GET", "/api/states")
    except Exception as e:
        box.ok(TITLE, "{}. Nothing was changed.[CR]Check the Home Assistant address and token.".format(ha.describe(e, "looking for Harmony hubs")))
        return
    found = hubs(states)
    if not found:
        box.ok(TITLE, "Home Assistant has no Harmony Hub. Nothing was changed.[CR]Add the Logitech Harmony Hub integration there first.")
        return

    rows = [xbmcgui.ListItem(h["room"], "Now: " + service.nice_activity(h["now"])) for h in found]
    at = next((i for i, h in enumerate(found) if h["entity"] == s.activity_entity), -1)
    at = box.select("Which Harmony Is in This Room?", rows, preselect=at, useDetails=True)
    if at < 0:
        return
    hub = found[at]
    # a box that isn't following this hub yet can have the same sensor name as the one that is, so its own only counts if it is
    other = used_by(states, hub["entity"], s.status_entity if hub["entity"] == s.activity_entity else None)
    if other and not box.yesno(TITLE, "Another box already follows this Harmony:[CR]{}[CR]Use it here as well?".format(other)):
        return

    names = hub["activities"]
    ticked = [i for i, n in enumerate(names) if n.lower() in s.keep_on] or [i for i, n in enumerate(names) if "kodi" in n.lower()]
    ticked = box.multiselect("Which Activities Use This Box?", names, preselect=ticked)
    if ticked is None:
        return
    if not ticked:
        box.ok(TITLE, "At least one activity has to use this box. Nothing was changed.")
        return
    shut_down = box.yesno(TITLE, "Shut this box down when the Harmony moves to something else?[CR]Say Yes only if something can turn it back on. "
                                 "The remote's Bluetooth is kept connected either way.",
                          defaultbutton=xbmcgui.DLG_YESNO_YES_BTN if s.switched_on and s.enabled else xbmcgui.DLG_YESNO_NO_BTN)

    before = {"activity_entity": s.activity_entity}
    values = dict(typed, **new_settings(hub, [names[i] for i in ticked], shut_down, before))
    if not save(values):
        box.ok(TITLE, "Not everything could be saved. Choose this room's Harmony again.")
        return
    service.log("This box now follows " + hub["entity"])
    box.ok(TITLE, "This box now follows {}.[CR]Auto shutdown: {}.".format(
        hub["room"], "Off" if not shut_down else "On, once this Harmony has been on {}".format(" or ".join(names[i] for i in ticked))
        if values.get("wait_for_first_use") else "On"))
