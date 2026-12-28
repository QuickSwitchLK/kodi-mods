# -*- coding: utf-8 -*-
"""
Bluetooth Watch - keeps the Harmony Hub's Bluetooth link to this box alive.

The problem it fixes: after the box sits idle, the hub's Bluetooth link drops. The next
remote presses are queued in the hub while it slowly retries, and 20-40 seconds later
they all arrive at once. Re-plugging the dongle or opening the Harmony app fixes it.

What it does (only while the Harmony is on an activity that uses this box):
  * Checks whether the Harmony Keyboard is connected. This is a local question to the
    box's own Bluetooth service: nothing is sent over the air, and nothing is logged
    while the link is fine.
  * If the link has dropped, reconnects it from this box's side, straight away.
  * If reconnecting fails twice, switches the box's Bluetooth off and on (the software
    version of re-plugging the dongle) and tries again. At most once every 5 minutes.
  * Turns off USB power-saving for the Bluetooth dongle, in case the dongle dozing is
    part of the problem.
  * When Kodi starts (since 2.1.0): checks every 5 seconds for the first couple of minutes,
    and replaces the hub's start-up connection with a fresh one from this box. On 21 Nov
    the hub's own link flipped twice in the first minute after boot (the remote was dead
    meanwhile), while a link this box started stayed up for 45 minutes.
  * If the link keeps flipping (3 drops in 10 minutes, which happens when the hub and the
    box disagree about being connected; since 2.1.1 the start-up wobble and the hub's normal
    hang-up after 3 minutes idle don't count), it logs that once, does one Bluetooth off/on to
    clear it, then stops reconnecting for 10 minutes so it doesn't add to the noise.
Every drop (with how long the remote had been idle), reconnect and reset is logged once, with the time. While flipping, drops are
only counted.
"""
import glob
import os
import re
import subprocess
import time

ADAPTER_RESET_GAP = 300  # seconds between Bluetooth off/on resets
FLAP_DROPS = 3           # this many drops ...
FLAP_WINDOW = 600        # ... within this many seconds means the link is flipping
FLAP_PAUSE = 600         # then stop reconnecting for this long
QUICK_INTERVAL = 5       # seconds between checks just after Kodi starts
IDLE_DROP_SECONDS = 150  # a drop after this long without a remote press is the hub's normal
                         # idle hang-up (seen at exactly 3 min), not flipping


class BluetoothWatch(object):
    def __init__(self, settings, log, info, warn, debug=None, idle_seconds=None):
        self.s = settings
        self.log, self.info, self.warn = log, info, warn
        self.debug = debug or (lambda m: None)            # detailed logging (Settings › Reporting)
        self.idle_seconds = idle_seconds or (lambda: 0)   # seconds since the last remote press
        self.available = None       # None = not checked yet
        self.mac = None
        self.name = None
        self.connected = None       # last known state
        self.failures = 0
        self.last_check = 0
        self.last_reset = None     # never reset yet
        self.drops = 0
        self.reconnects = 0
        self.last_drop = None       # local time strings for Home Assistant
        self.last_reconnect = None
        self.kept_awake = False
        self.drop_times = []
        self.resets = 0
        self.last_drop_idle = None  # e.g. "47 Min Idle"
        self.flap_until = None      # paused because the link keeps flipping
        self.started = time.monotonic()
        self.fresh_done = False     # the start-up "fresh link" has been made

    # ── commands ────────────────────────────────────────────
    def _run(self, *args, timeout=10):
        try:
            out = subprocess.run(["bluetoothctl"] + list(args), capture_output=True,
                                 text=True, timeout=timeout)
            return out.stdout or ""
        except FileNotFoundError:
            self.available = False
            return ""
        except subprocess.TimeoutExpired:
            return ""

    def _find_device(self):
        wanted = (self.s.bt_device_name or "").lower()
        text = ""
        for args in (("devices", "Paired"), ("paired-devices",), ("devices",)):
            text = self._run(*args)
            if self.available is False:
                return
            if "Device " in text:
                break
        for line in text.splitlines():
            m = re.match(r"\s*Device\s+([0-9A-Fa-f:]{17})\s+(.*)", line)
            if m and wanted and wanted in m.group(2).lower():
                self.mac, self.name = m.group(1), m.group(2).strip()
                self.info("Bluetooth Watch: found '{}' ({})".format(self.name, self.mac))
                return

    def _is_connected(self):
        return "Connected: yes" in self._run("info", self.mac)

    def _connect(self):
        self._run("connect", self.mac, timeout=15)
        time.sleep(1)
        return self._is_connected()

    def _reset_adapter(self, reason="reconnect failed twice"):
        self.warn("Bluetooth Watch: {} - switching Bluetooth off and on".format(reason))
        self._run("power", "off")
        time.sleep(2)
        self._run("power", "on")
        time.sleep(3)
        self.last_reset = time.monotonic()
        self.resets += 1
        self.keep_dongle_awake(force=True)

    def keep_dongle_awake(self, force=False):
        """Turn off USB power-saving (autosuspend) for every USB Bluetooth adapter."""
        if not self.s.bt_keep_awake or (self.kept_awake and not force):
            return
        changed = []
        for iface in glob.glob("/sys/bus/usb/devices/*:*"):
            try:
                with open(os.path.join(iface, "bInterfaceClass")) as f:
                    if f.read().strip().lower() != "e0":  # e0 = wireless controller (Bluetooth)
                        continue
                device = os.path.dirname(os.path.realpath(iface))
                control = os.path.join(device, "power", "control")
                with open(control) as f:
                    current = f.read().strip()
                if current != "on":
                    with open(control, "w") as f:
                        f.write("on")
                    changed.append(os.path.basename(device))
            except (IOError, OSError):
                continue
        self.kept_awake = True
        if changed:
            self.info("Bluetooth Watch: USB power-saving turned off for the dongle ({})".format(", ".join(changed)))

    # ── called by the service ───────────────────────────────
    def in_start_window(self, now=None):
        """Just after Kodi started: check quickly until the link is sorted."""
        if not self.s.bt_enabled or self.s.bt_quick_seconds <= 0:
            return False
        return (now or time.monotonic()) - self.started < self.s.bt_quick_seconds

    def _fresh_link(self):
        """Swap the hub's start-up connection for one this box starts."""
        self.fresh_done = True
        self._run("disconnect", self.mac, timeout=10)
        time.sleep(2)
        if self._connect():
            self.info("Bluetooth Watch: fresh link at start - this box reconnected '{}'".format(self.name))
            self.connected, self.failures = True, 0
            return True
        self.warn("Bluetooth Watch: fresh link at start didn't connect, will keep trying")
        self.connected = False
        return True

    def check(self, active):
        """active: the Harmony is on an activity that uses this box.
        Returns True when something worth reporting changed."""
        if not self.s.bt_enabled or not active:
            return False
        now = time.monotonic()
        interval = QUICK_INTERVAL if self.in_start_window(now) else self.s.bt_interval
        if now - self.last_check < interval:
            return False
        self.last_check = now

        if self.available is None:
            self._run("--version")
            if self.available is False:
                self.warn("Bluetooth Watch: bluetoothctl isn't on this box, so it's switched off")
                return True
            self.available = True
        if not self.available:
            return False
        self.keep_dongle_awake()
        if not self.mac:
            self._find_device()
            if not self.mac:
                return False

        if self.s.bt_fresh_start and not self.fresh_done and self.in_start_window(now) \
                and self._is_connected():
            return self._fresh_link()

        if self._is_connected():
            self.debug("Bluetooth: '{}' connected".format(self.name))
            changed = self.connected is not True
            self.connected, self.failures = True, 0
            return changed
        self.debug("Bluetooth: '{}' not connected (failures so far: {})".format(self.name, self.failures))

        changed = False
        if self.connected is None:  # first look since Kodi started: not a drop
            self.info("Bluetooth Watch: '{}' not connected yet at start - connecting".format(self.name))
            self.connected, changed = False, True
        elif self.connected is not False:  # it just dropped
            self.drops += 1
            self.last_drop = time.strftime("%d/%m/%Y %I:%M:%S %p")
            idle = self.idle_seconds() or 0
            self.last_drop_idle = idle_text(idle)
            # Only drops that look like flipping count: not the start-up wobble (first couple of
            # minutes after Kodi starts) and not the hub's normal hang-up after 3 minutes idle.
            counts = not self.in_start_window(now) and idle < IDLE_DROP_SECONDS
            self.drop_times = [t for t in self.drop_times if now - t < FLAP_WINDOW] + ([now] if counts else [])
            if not counts:
                self.debug("Bluetooth: drop not counted towards flipping ({}, {})".format(
                    "just after start" if self.in_start_window(now) else "normal idle hang-up",
                    self.last_drop_idle))
            if not self.flapping(now):
                self.warn("Bluetooth Watch: '{}' disconnected after {} (no remote press for that long)".format(
                    self.name, self.last_drop_idle.lower()))
            self.connected, changed = False, True
            if len(self.drop_times) >= FLAP_DROPS and not self.flapping(now):
                self.warn("Bluetooth Watch: '{}' keeps dropping ({} times in {} minutes) - one Bluetooth "
                          "off/on, then no reconnects for {} minutes".format(
                              self.name, len(self.drop_times), FLAP_WINDOW // 60, FLAP_PAUSE // 60))
                self.flap_until = now + FLAP_PAUSE
                self.drop_times = []
                if self.s.bt_reset_adapter:
                    self._reset_adapter("clearing the stuck connection")
                    self.connected = self._is_connected()
                return True
        if not self.s.bt_reconnect or self.flapping(now):
            return changed

        if self._connect():
            self.fresh_done = True
            self.reconnects += 1
            self.last_reconnect = time.strftime("%d/%m/%Y %I:%M:%S %p")
            self.info("Bluetooth Watch: reconnected '{}'".format(self.name))
            self.connected, self.failures = True, 0
            return True

        self.failures += 1
        if (self.failures >= 2 and self.s.bt_reset_adapter
                and (self.last_reset is None or now - self.last_reset > ADAPTER_RESET_GAP)):
            self._reset_adapter()
            if self._connect():
                self.reconnects += 1
                self.last_reconnect = time.strftime("%d/%m/%Y %I:%M:%S %p")
                self.info("Bluetooth Watch: reconnected '{}' after the Bluetooth reset".format(self.name))
                self.connected, self.failures = True, 0
                return True
        if self.failures == 1:
            self.warn("Bluetooth Watch: couldn't reconnect '{}' yet, will keep trying".format(self.name))
        return changed

    def flapping(self, now=None):
        if self.flap_until is None:
            return False
        if (now or time.monotonic()) < self.flap_until:
            return True
        self.flap_until = None
        self.info("Bluetooth Watch: pause over, reconnecting again when needed")
        return False

    def details(self):
        """Everything the status screen shows about Bluetooth."""
        if not self.s.bt_enabled:
            return {"enabled": False}
        if self.available is False:
            return {"enabled": True, "state": "Not Available (No bluetoothctl)"}
        return {
            "enabled": True,
            "state": "Flapping (Paused)" if self.flapping() else
                     {True: "Connected", False: "Disconnected"}.get(self.connected, "Not Checked Yet"),
            "device": "{} ({})".format(self.name, self.mac) if self.mac else
                      "Not Found Yet (Looking for '{}')".format(self.s.bt_device_name),
            "drops": self.drops, "reconnects": self.reconnects, "resets": self.resets,
            "last_drop": self.last_drop, "last_drop_idle": self.last_drop_idle,
            "last_reconnect": self.last_reconnect,
            "auto_reconnect": self.s.bt_reconnect,
            "check_every": "{} s{}".format(self.s.bt_interval,
                                           " (every {} s for now, just after start)".format(QUICK_INTERVAL)
                                           if self.in_start_window() else ""),
            "fresh_link_at_start": "Off" if not self.s.bt_fresh_start else (
                "Done" if self.fresh_done else ("Waiting" if self.in_start_window() else "Not Done (Start Window Over)")),
            "dongle_power_saving": "Turned Off" if self.kept_awake and self.s.bt_keep_awake else "Left as Is",
        }

    def attributes(self):
        if not self.s.bt_enabled:
            return {}
        if self.available is False:
            return {"bluetooth": "Not Available"}
        return {
            "bluetooth": "Flapping" if self.flapping() else
                         {True: "Connected", False: "Disconnected"}.get(self.connected, "Not Checked Yet"),
            "bluetooth_device": self.name,
            "bluetooth_drops": self.drops,
            "bluetooth_reconnects": self.reconnects,
            "bluetooth_last_drop": self.last_drop,
            "bluetooth_last_reconnect": self.last_reconnect,
            "bluetooth_last_drop_idle": self.last_drop_idle,
            "bluetooth_resets": self.resets,
        }


def idle_text(seconds):
    """How long nobody had pressed a button: "47 Min Idle", "3 H 10 Min Idle"."""
    m = int(seconds or 0) // 60
    if m < 1:
        return "{} S Idle".format(int(seconds or 0))
    if m < 60:
        return "{} Min Idle".format(m)
    return "{} H {} Min Idle".format(m // 60, m % 60)
