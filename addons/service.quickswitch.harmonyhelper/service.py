# -*- coding: utf-8 -*-
"""
Harmony Helper - a Kodi background service.

What it does, in plain English:
  * Every few seconds it asks Home Assistant which Harmony activity is running.
  * If the activity is one that uses this box (Settings > Harmony, default "Watch KODI"),
    it leaves the box on and keeps the Harmony Hub's Bluetooth link alive (bluetooth.py).
  * If the activity is anything else (Power Off, Watch Fetch TV, ...) for the grace period,
    it shows a short on-screen countdown, checks once more, stops anything playing
    (so Kodi saves the resume point) and shuts the box down.
  * It only ever turns the box OFF. Waking it stays with the Harmony "Watch KODI" button.
  * If Home Assistant can't be reached, or the Harmony shows "unavailable", it does
    nothing: the box stays on. Failing "on" is the safe direction.
  * Problems show on the TV (short), and in full on the status screen (status.py, opened
    from Kodi's add-on menu) and in the Status tab of the settings.
  * With auto shutdown off it still keeps the Bluetooth link alive.
  * It reports to a status sensor in Home Assistant and writes shutdowns to the logbook.
  * It does nothing until "Use Harmony Helper on This Box" is switched on.
  * Choose This Room's Harmony in the settings fills in the hub, its activities and a status sensor
    for this room (rooms.py). After that it won't shut down until that Harmony has used this box once.
  * Every profile on this box uses the same settings, so they're typed in once (shared.py).
  * First start after replacing an older version: copies its settings across, then
    switches it off so only one of them runs.

Everything it does comes from the add-on settings (house rule: everything follows the
Settings). Nothing here is a fixed list of its own.
"""
import collections
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

import xbmc
import xbmcaddon
import xbmcvfs

import shared
from bluetooth import BluetoothWatch

ADDON_ID = "service.quickswitch.harmonyhelper"
ADDON_NAME = "Harmony Helper"            # short title for on-screen notifications
SWITCHED_OFF = "Not Used on This Box"
HEARTBEAT_SECONDS = 300  # re-send the status sensor at least this often (HA forgets it on restart)
TIME_FORMAT = "%d/%m/%Y %I:%M:%S %p"

EVENTS = collections.deque(maxlen=30)   # recent events for the status screen


def log(msg, level=xbmc.LOGINFO):
    xbmc.log("[{}] {}".format(ADDON_ID, msg), level)


def event(msg, level=xbmc.LOGINFO):
    """Something worth seeing later: goes to the Kodi log and the status screen."""
    log(msg, level)
    lvl = {xbmc.LOGWARNING: "warning", xbmc.LOGERROR: "error"}.get(level, "info")
    EVENTS.appendleft({"time": time.strftime(TIME_FORMAT), "level": lvl, "message": msg})


def _int(value, default):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _list(value):
    return [part.strip().lower() for part in (value or "").split(",") if part.strip()]


def plural(n, word):
    return "{} {}{}".format(n, word, "" if n == 1 else "s")


def nice_activity(state):
    """power_off -> Power Off, leave real activity names alone."""
    if state == "power_off":
        return "Power Off"
    return state


def profile_dir():
    return xbmcvfs.translatePath(xbmcaddon.Addon(ADDON_ID).getAddonInfo("profile"))


class Settings(object):
    def __init__(self):
        self.load()

    def load(self):
        a = xbmcaddon.Addon(ADDON_ID)
        self.version = a.getAddonInfo("version")
        self.switched_on = a.getSetting("switched_on") == "true"
        self.enabled = a.getSetting("enabled") == "true"
        self.url = a.getSetting("ha_url").strip().rstrip("/")
        self.token = a.getSetting("ha_token").strip()
        self.verify_ssl = a.getSetting("verify_ssl") == "true"
        self.activity_entity = a.getSetting("activity_entity").strip()
        self.keep_on_text = a.getSetting("keep_on_activities").strip()
        self.keep_on = _list(self.keep_on_text)
        self.unknown = _list(a.getSetting("unknown_states"))
        self.grace = _int(a.getSetting("grace_minutes"), 2) * 60
        self.boot_grace = _int(a.getSetting("boot_grace_minutes"), 5) * 60
        self.countdown = _int(a.getSetting("countdown_seconds"), 30)
        self.poll = max(5, _int(a.getSetting("poll_seconds"), 15))
        self.wait_for_first_use = a.getSetting("wait_for_first_use") == "true"
        self.status_entity = a.getSetting("status_entity").strip()
        self.status_name = a.getSetting("status_name").strip()
        self.logbook = a.getSetting("logbook") == "true"
        self.notify = a.getSetting("notify") == "true"
        self.test_mode = a.getSetting("test_mode") == "true"
        self.show_problems = a.getSetting("show_problems") != "false"
        self.debug = a.getSetting("debug_logging") == "true"
        self.bt_enabled = self.switched_on and a.getSetting("bt_enabled") != "false"
        self.bt_reconnect = a.getSetting("bt_reconnect") != "false"
        self.bt_device_name = a.getSetting("bt_device_name").strip() or "Harmony Keyboard"
        self.bt_interval = max(15, _int(a.getSetting("bt_interval"), 30))
        self.bt_keep_awake = a.getSetting("bt_keep_awake") != "false"
        self.bt_reset_adapter = a.getSetting("bt_reset_adapter") != "false"
        self.bt_fresh_start = a.getSetting("bt_fresh_start") != "false"
        self.bt_quick_seconds = max(0, _int(a.getSetting("bt_quick_seconds"), 120))

    @property
    def configured(self):
        return bool(self.url and self.token and self.activity_entity)


def older_versions(root=None):
    """Ids of older copies of this add-on on this box (same purpose, different id), newest first."""
    root = root or xbmcvfs.translatePath("special://profile/addon_data/")
    names = [n for n in os.listdir(root) if n != ADDON_ID and re.match(r"service\..+\.(harmonyhelper|autoshutdown)$", n)
             and os.path.isfile(os.path.join(root, n, "settings.xml"))]
    return sorted(names, key=lambda n: (not n.endswith(".harmonyhelper"), n))


def read_settings(path, attribute):
    """id -> value from a settings file. attribute: where the value is when it isn't the element's text."""
    values = {}
    for el in ET.parse(path).getroot().iter("setting"):
        if el.get("id"):
            values[el.get("id")] = el.get(attribute) if el.get(attribute) is not None else (el.text or "")
    return values


def older_settings(old, root):
    """An older version's settings: its defaults first (they can hold this home's address and names), then whatever was saved."""
    here = xbmcvfs.translatePath(xbmcaddon.Addon(ADDON_ID).getAddonInfo("path"))
    values = {}
    try:
        values = read_settings(os.path.join(os.path.dirname(os.path.normpath(here)), old, "resources", "settings.xml"), "default")
    except (OSError, ET.ParseError):
        log("The older version's own settings list isn't there, using what was saved")
    values.update(read_settings(os.path.join(root, old, "settings.xml"), "value"))
    return values


def saved_in(root):
    """This add-on's settings in another profile's addon_data folder, or an older version's from there."""
    try:
        values = read_settings(os.path.join(root, ADDON_ID, "settings.xml"), "value")
        if shared.filled(values):
            return values
    except (OSError, ET.ParseError):
        pass
    for old in older_versions(root) if os.path.isdir(root) else []:
        try:
            values = older_settings(old, root)
        except (OSError, ET.ParseError):
            continue
        if shared.filled(values):
            return values
    return {}


def migrate_from_older_version():
    """First start only: copy the older version's settings across, then switch it off so only one of them runs."""
    addon = xbmcaddon.Addon(ADDON_ID)
    if addon.getSetting("migrated") == "true":
        return
    here = xbmcvfs.translatePath(addon.getAddonInfo("path"))
    ours = read_settings(os.path.join(here, "resources", "settings.xml"), "default")
    skip = {"migrated", "status_now", "status_bt", "status_last"}
    found = older_versions()
    copied = []
    if found:
        old = found[0]
        values = older_settings(old, xbmcvfs.translatePath("special://profile/addon_data/"))
        for sid, value in values.items():
            if sid in ours and sid not in skip and value != ours[sid]:
                addon.setSetting(sid, value)
                copied.append(sid)
    addon.setSetting("migrated", "true")
    if copied:
        event("Copied {} settings from the older version".format(len(copied)))
    for old in found:
        reply = xbmc.executeJSONRPC(json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "Addons.SetAddonEnabled", "params": {"addonid": old, "enabled": False}}))
        if '"result":"OK"' in reply.replace(" ", ""):
            event("Switched off the older version")
            xbmc.executebuiltin('Notification({},"Settings copied - older version switched off",8000)'.format(ADDON_NAME))
        elif xbmc.getCondVisibility("System.AddonIsEnabled({})".format(old)):
            event("Couldn't switch off the older version ({}). Disable it in My Add-ons".format(old), xbmc.LOGWARNING)


class HomeAssistant(object):
    def __init__(self, settings):
        self.s = settings

    def _request(self, method, path, body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            self.s.url + path,
            data=data,
            method=method,
            headers={
                "Authorization": "Bearer " + self.s.token,
                "Content-Type": "application/json",
                # Name ourselves: Cloudflare's bot checks block the default "Python-urllib" name (Error 1010).
                "User-Agent": "HarmonyHelper/{} (Kodi)".format(self.s.version),
            },
        )
        ctx = None
        if self.s.url.startswith("https") and not self.s.verify_ssl:
            ctx = ssl._create_unverified_context()
        with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
            raw = resp.read()
            return json.loads(raw.decode("utf-8")) if raw else None

    def describe(self, e, what):
        """Short message for the TV from a failed request; the full detail goes to the Kodi log.
        what: what we were doing, e.g. "reading the Harmony activity"."""
        if isinstance(e, urllib.error.HTTPError):
            if e.code == 401:
                return "Token Rejected"
            if e.code == 404 and what.startswith("reading"):
                return "Entity Not Found"
            try:
                body = e.read(4000).decode("utf-8", "replace")
            except Exception:
                body = ""
            if "cloudflare" in body.lower() or (e.headers.get("Server") or "").lower() == "cloudflare":
                code = re.search(r"[Ee]rror(?:\s*code)?[:\s]+(\d{4})", body)
                short = "Blocked by Cloudflare" + (" (Error {})".format(code.group(1)) if code else "")
                log("{} while {}: HTTP {} from {} - use the local address or allow this add-on in Cloudflare".format(
                    short, what, e.code, self.s.url), xbmc.LOGWARNING)
                return short
            log("HTTP {} while {}: {}".format(e.code, what, body[:300]), xbmc.LOGWARNING)
            return "HTTP {}".format(e.code)
        reason = getattr(e, "reason", e)
        log("Can't reach {} while {}: {}".format(self.s.url, what, reason), xbmc.LOGWARNING)
        return "Can't Reach Home Assistant"

    def activity(self):
        """Returns (state, error). state is None when HA couldn't answer."""
        try:
            data = self._request("GET", "/api/states/" + self.s.activity_entity)
            return (data or {}).get("state"), None
        except Exception as e:
            short = self.describe(e, "reading the Harmony activity")
            return None, ("HA Replied " + short) if short.startswith("HTTP") else short

    def post_status(self, state, attributes):
        """Returns None when it worked (or there's no sensor), else a short problem message."""
        if not self.s.status_entity:
            return None
        attrs = {"friendly_name": self.s.status_name or self.s.status_entity}
        attrs.update(attributes)
        try:
            self._request("POST", "/api/states/" + self.s.status_entity,
                          {"state": state[:255], "attributes": attrs})
            return None
        except Exception as e:
            return "Status Sensor Not Updated - " + self.describe(e, "updating the status sensor")

    def logbook(self, message):
        if not self.s.logbook:
            return
        body = {"name": self.s.status_name or "Kodi", "message": message}
        if self.s.status_entity:
            body["entity_id"] = self.s.status_entity
        try:
            self._request("POST", "/api/services/logbook/log", body)
        except Exception as e:
            self.describe(e, "writing to the logbook")  # logged as a warning; we may be about to shut down


class Monitor(xbmc.Monitor):
    def __init__(self, settings):
        super(Monitor, self).__init__()
        self.s = settings
        self.quiet_until = 0  # our own status writes to the settings also trigger this
        self.changed = False  # somebody changed something, or pressed OK: look again now

    def onSettingsChanged(self):
        before = dict(vars(self.s))
        self.s.load()
        if vars(self.s) != before:
            event("Settings changed")
        if vars(self.s) != before or time.monotonic() > self.quiet_until:
            self.changed = True
        try:
            shared.save()  # every time, not only when it isn't quiet: a missed change would be undone at the next start
        except Exception as e:
            log("Couldn't keep the settings for the other profiles: {}".format(e), xbmc.LOGWARNING)


class HarmonyHelper(object):
    def __init__(self):
        self.s = Settings()
        self.monitor = Monitor(self.s)
        self.ha = HomeAssistant(self.s)
        self.player = xbmc.Player()
        self.started = time.monotonic()
        self.started_at = time.strftime(TIME_FORMAT)
        self.off_since = None      # when we first saw a "not Kodi" activity
        self.test_fired = False    # test mode: report "would shut down" once per off spell
        self.last_status = None
        self.last_status_time = 0
        self.problem = "starting"  # last problem shown on screen (None = working)
        self.problem_time = 0
        self.write_problem = None  # last status-sensor problem shown on screen
        self.activity = None
        self.bt = BluetoothWatch(self.s, event, lambda m: event(m), lambda m: event(m, xbmc.LOGWARNING),
                                 debug=self.dlog, idle_seconds=xbmc.getGlobalIdleTime)
        self.load_previous_events()

    def load_previous_events(self):
        """Keep the last run's events (they survive a reboot) under this run's."""
        try:
            with open(os.path.join(profile_dir(), "status.json"), encoding="utf-8") as f:
                old = json.load(f).get("events", [])
        except Exception:
            return
        old = [e for e in old if e.get("time")]  # drop the previous divider
        if not old:
            return
        EVENTS.append({"time": "", "level": "info", "message": "── Before Kodi Last Started ──"})
        for item in old[:EVENTS.maxlen - len(EVENTS)]:
            EVENTS.append(item)

    # ── helpers ──────────────────────────────────────────────
    def dlog(self, msg):
        """Detailed logging: only when switched on in Settings › Reporting."""
        if self.s.debug:
            log("[detail] " + msg)

    def classify(self, state):
        """'keep_on', 'unknown' or 'off' for a Harmony activity state."""
        if state is None or state.lower() in self.s.unknown:
            return "unknown"
        if state.lower() in self.s.keep_on:
            return "keep_on"
        return "off"

    def status(self, state, icon, activity=None, shutdown_in=None, force=False):
        now = time.monotonic()
        if not force and state == self.last_status and now - self.last_status_time < HEARTBEAT_SECONDS:
            return
        if state != self.last_status:
            event("Status: " + state)
        self.last_status, self.last_status_time = state, now
        error = self.ha.post_status(state, {
            "icon": icon,
            "harmony_activity": nice_activity(activity) if activity else None,
            "harmony_entity": self.s.activity_entity,  # which hub: another box checks this before following the same one
            "kodi_playing": self.player.isPlaying(),
            "shutdown_in_seconds": shutdown_in,
            "test_mode": self.s.test_mode,
            "addon_version": self.s.version,
            **self.bt.attributes(),
        })
        if error:
            self.last_status = None  # try again on the next check
        self.report_write_problem(error)

    def report_write_problem(self, problem):
        """Reading can work while writing is blocked (seen through Cloudflare), so status-sensor
        failures are reported on their own: once when they start, once when they clear."""
        if problem == self.write_problem:
            return
        if problem:
            event("Problem: " + problem, xbmc.LOGWARNING)
            if self.s.show_problems:
                self._toast(problem, 10000)
        elif self.write_problem:
            event("Status sensor updates working again")
            if self.s.show_problems:
                self._toast("Status Sensor Updates Working Again", 5000)
        self.write_problem = problem

    def report_problem(self, problem):
        """Show a problem on the TV when it first appears (and every 30 min while it lasts),
        and say so once it's fixed. problem=None means everything is working."""
        now = time.monotonic()
        if problem == self.problem and (problem is None or now - self.problem_time < 1800):
            return
        if problem is None:
            event("Connected to Home Assistant ({})".format(self.s.url))
            if self.s.show_problems:
                self._toast("Connected to Home Assistant", 5000)
        else:
            if problem != self.problem:
                event("Problem: {} - staying on".format(problem), xbmc.LOGWARNING)
            if self.s.show_problems:
                self._toast(problem, 10000)
        self.problem, self.problem_time = problem, now

    def _toast(self, message, ms):
        safe = message.replace('"', "'").replace(",", " ")
        xbmc.executebuiltin('Notification({},"{}",{})'.format(ADDON_NAME, safe, ms))

    def notify(self, message, ms=5000):
        if self.s.notify:
            self._toast(message, ms)

    # ── status screen and Status tab ─────────────────────────
    def snapshot(self):
        s = self.s
        return {
            "version": s.version,
            "updated": time.strftime(TIME_FORMAT),
            "started": self.started_at,
            "status": self.last_status or "Starting",
            "home_assistant": "Not Used" if not s.switched_on else "Connected" if self.problem is None else (
                "Starting" if self.problem == "starting" else self.problem),
            "home_assistant_url": s.url,
            "sensor_updates": self.write_problem or ("Working" if self.problem is None else "Unknown"),
            "harmony_activity": nice_activity(self.activity) if self.activity else None,
            "harmony_entity": s.activity_entity,
            "auto_shutdown": "Switched Off" if not (s.enabled and s.switched_on) else (
                "Waiting Until This Harmony Has Been on {}".format(s.keep_on_text) if s.wait_for_first_use else
                "Test Mode" if s.test_mode else "On ({} min grace, {} s countdown)".format(s.grace // 60, s.countdown)),
            "keep_on_activities": s.keep_on_text,
            "bluetooth": self.bt.details(),
            "detailed_logging": s.debug,
            "events": list(EVENTS),
        }

    def write_status(self):
        snap = self.snapshot()
        try:
            folder = profile_dir()
            if not xbmcvfs.exists(folder):
                xbmcvfs.mkdirs(folder)
            with open(os.path.join(folder, "status.json"), "w", encoding="utf-8") as f:
                json.dump(snap, f, indent=1)
        except Exception as e:
            self.dlog("Couldn't write status.json: {}".format(e))
        # The Status tab in Settings: only rewritten when what it shows changes.
        bt = snap["bluetooth"]
        shown = {
            "status_now": SWITCHED_OFF if not self.s.switched_on else "{} · Home Assistant: {}".format(snap["status"], snap["home_assistant"]),
            "status_bt": "Bluetooth Watch Off" if not bt.get("enabled") else "{} · {} · {}{}".format(
                bt.get("state"), plural(bt.get("drops", 0), "Drop"), plural(bt.get("reconnects", 0), "Reconnect"),
                " · Last Drop {} After {}".format(bt["last_drop"], bt["last_drop_idle"]) if bt.get("last_drop") else ""),
            "status_last": "{}  {}".format(EVENTS[0]["time"], EVENTS[0]["message"]) if EVENTS else "",
        }
        addon = xbmcaddon.Addon(ADDON_ID)
        # Check what's really in the settings: pressing OK there puts back the text from when the page was opened.
        if any(addon.getSetting(key) != value for key, value in shown.items()):
            self.monitor.quiet_until = time.monotonic() + 3
            for key, value in shown.items():
                addon.setSetting(key, value)

    # ── main loop ────────────────────────────────────────────
    def run(self):
        event("Started, version {}".format(self.s.version))
        while not self.monitor.abortRequested():
            self.monitor.changed = False
            try:
                self.tick()
            except Exception as e:  # never let one bad poll kill the service
                event("Unexpected error: {}".format(e), xbmc.LOGERROR)
            try:
                self.write_status()
            except Exception as e:
                log("Couldn't update the status screen: {}".format(e), xbmc.LOGWARNING)
            # Just after Kodi starts, check more often so the remote works sooner.
            wait = min(self.s.poll, 5) if self.bt.in_start_window() else self.s.poll
            until = time.monotonic() + wait
            while time.monotonic() < until and not self.monitor.changed:  # a change in the settings counts straight away
                if self.monitor.waitForAbort(1):
                    break
        log("Stopped")

    def tick(self):
        s = self.s
        if not s.switched_on:  # this box doesn't need it: do nothing, and say nothing on screen
            self.off_since = None
            self.problem = "starting"  # if it's switched on later, say how it goes
            if self.last_status != SWITCHED_OFF:
                event("Status: " + SWITCHED_OFF)
            self.last_status, self.last_status_time = SWITCHED_OFF, time.monotonic()
            return
        if self.last_status == SWITCHED_OFF:
            self.last_status = None
        if not s.configured:
            self.off_since = None
            missing = [n for n, v in (("Address", s.url), ("Token", s.token), ("Activity Entity", s.activity_entity)) if not v]
            self.report_problem("Not Set Up - No " + " or ".join(missing))
            return
        if not s.enabled and not s.bt_enabled:
            self.off_since = None
            self.status("Switched Off in Settings", "mdi:power-plug-off-outline")
            return

        activity, error = self.ha.activity()
        kind = self.classify(activity)
        self.dlog("Harmony activity: {} ({}){}".format(activity, kind, " - " + error if error else ""))

        if error:
            self.off_since = None
            self.last_status = None   # re-send the status as soon as HA answers again
            self.report_problem(error)
            return
        self.report_problem(None)
        if activity != self.activity:
            if self.activity is not None:
                event("Harmony: {} → {}".format(nice_activity(self.activity), nice_activity(activity)))
            self.activity = activity
        if kind == "unknown":
            self.off_since = None
            self.status("Harmony Unavailable – Staying On", "mdi:help-circle-outline", activity)
            return
        if kind == "keep_on":
            self.off_since = None
            self.test_fired = False
            if s.wait_for_first_use:  # the right Harmony was chosen: auto shutdown can start working
                s.wait_for_first_use = False
                xbmcaddon.Addon(ADDON_ID).setSetting("wait_for_first_use", "false")
                event("This Harmony has been on {}".format(nice_activity(activity)))
            bt_changed = self.bt.check(active=True)
            self.status("Watching" if self.player.isPlaying() else "On – " + nice_activity(activity),
                        "mdi:play-circle-outline", activity, force=bt_changed)
            return

        # Harmony is on something that doesn't use this box.
        if not s.enabled or s.wait_for_first_use:
            self.off_since = None
            self.status("Harmony on {} – {}".format(nice_activity(activity), "Auto Shutdown Off" if not s.enabled else "Staying On Until It's First Used"),
                        "mdi:power-plug-off-outline", activity)
            return
        now = time.monotonic()
        if self.off_since is None:
            self.off_since = now
            event("Harmony moved to '{}', grace period started".format(nice_activity(activity)))
        remaining = max(s.grace - (now - self.off_since), s.boot_grace - (now - self.started))
        if remaining > 0:
            mins = int((remaining + 59) // 60)
            self.status("Harmony on {} – Shutting Down in {} Min".format(nice_activity(activity), mins),
                        "mdi:timer-sand", activity, int(remaining))
            return

        if s.test_mode:
            if not self.test_fired:
                self.test_fired = True
                self.status("Test Mode – Would Shut Down Now", "mdi:test-tube", activity, 0, force=True)
                self.ha.logbook("Test mode: would have shut down (Harmony on {})".format(nice_activity(activity)))
            return

        self.countdown_and_shutdown(activity)

    def countdown_and_shutdown(self, activity):
        s = self.s
        end = time.monotonic() + s.countdown
        self.status("Shutting Down in {} Seconds".format(s.countdown), "mdi:timer-alert-outline",
                    activity, s.countdown, force=True)
        self.notify("Harmony is on {} – shutting down in {} seconds".format(nice_activity(activity), s.countdown),
                    s.countdown * 1000 if s.countdown else 5000)

        # During the countdown, re-check every 5 seconds so the remote can cancel it.
        while time.monotonic() < end:
            if self.monitor.waitForAbort(min(5, max(0.5, end - time.monotonic()))):
                return
            activity, error = self.ha.activity()
            if error or self.classify(activity) != "off" or not (s.enabled and s.switched_on) or s.test_mode:
                self.off_since = None
                self.notify("Shutdown cancelled")
                self.status("Shutdown Cancelled", "mdi:cancel", activity, force=True)
                event("Shutdown cancelled during countdown ({})".format(error or nice_activity(activity)))
                return

        # One last check right before we commit.
        activity, error = self.ha.activity()
        if error or self.classify(activity) != "off":
            self.off_since = None
            event("Shutdown cancelled at the last check ({})".format(error or nice_activity(activity)))
            return

        was_playing = self.player.isPlaying()
        message = "Shut down: Harmony on {}{}".format(
            nice_activity(activity), ", playback stopped first" if was_playing else "")
        self.status("Shut Down – Harmony on " + nice_activity(activity), "mdi:power-off", activity, 0, force=True)
        self.ha.logbook(message)
        event(message)
        self.write_status()
        if was_playing:
            self.player.stop()  # lets Kodi save the resume point
            self.monitor.waitForAbort(3)
        xbmc.shutdown()


if __name__ == "__main__":
    try:
        migrate_from_older_version()
    except Exception as e:
        log("Settings copy from the older version failed: {}".format(e), xbmc.LOGWARNING)
    try:
        said = shared.pick_up(saved_in)
        if said:
            event(said)
    except Exception as e:
        log("Couldn't pick up this box's settings: {}".format(e), xbmc.LOGWARNING)
    HarmonyHelper().run()
