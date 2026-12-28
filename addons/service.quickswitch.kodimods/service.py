# -*- coding: utf-8 -*-
"""Kodi Mods: checks the skin when Kodi starts, and again when the settings change."""
import threading

import xbmc

import mods


class Monitor(xbmc.Monitor):
    def __init__(self):
        super(Monitor, self).__init__()
        self.changed = threading.Event()

    def onSettingsChanged(self):
        self.changed.set()


if __name__ == "__main__":
    monitor = Monitor()
    if not monitor.waitForAbort(5):
        mods.Mods().load_shared()
        while True:
            try:
                mods.run(monitor)
            except Exception as e:  # never take Kodi down with us
                mods.log("Check failed: {!r}".format(e), xbmc.LOGERROR)
            while not monitor.changed.is_set():
                if monitor.waitForAbort(2):
                    raise SystemExit
            monitor.changed.clear()
            if monitor.waitForAbort(1):
                break
            mods.Mods().save_shared()
