# -*- coding: utf-8 -*-
"""Kodi Mods: checks the skin when Kodi starts, and again when the settings change. After a new setup, says how it went."""
import threading

import xbmc

import mods


class Monitor(xbmc.Monitor):
    def __init__(self):
        super(Monitor, self).__init__()
        self.changed = threading.Event()
        self.library = threading.Event()  # movies may have come or gone
        self.library.set()

    def onSettingsChanged(self):
        self.changed.set()

    def onScanFinished(self, library):
        if library == "video":
            self.library.set()

    onCleanFinished = onScanFinished


if __name__ == "__main__":
    monitor = Monitor()
    try:
        mods.forget_menus()
    except Exception as e:
        mods.log("Forgetting the last profile's menus failed: {!r}".format(e), xbmc.LOGERROR)
    if not monitor.waitForAbort(5):
        mods.Mods().load_shared()
        try:
            import weather
            weather.Screen(monitor, lambda: mods.Mods().on("weather")).start()
        except Exception as e:
            mods.log("The weather screen didn't start: {!r}".format(type(e)), xbmc.LOGERROR)
        try:
            import trickplay
            trickplay.Preview(monitor, lambda name: mods.Mods().addon.getSetting(name), mods.log).start()
        except Exception as e:
            mods.log("Trickplay didn't start: {!r}".format(type(e)), xbmc.LOGERROR)
        try:
            import trailers
            trailers.Trailers(monitor, lambda name: mods.Mods().addon.getSetting(name), mods.log).start()
        except Exception as e:
            mods.log("Trailers didn't start: {!r}".format(type(e)), xbmc.LOGERROR)
        first = True
        while True:
            try:  # before anything opens a folder on the NAS
                import mysetup
                mysetup.take_login_off(first)
            except Exception as e:  # only the kind of error: the text could hold an address
                mods.log("The shared folder's address couldn't be checked: " + type(e).__name__, xbmc.LOGERROR)
            try:
                mods.run(monitor)
            except Exception as e:  # never take Kodi down with us
                mods.log("Check failed: {!r}".format(e), xbmc.LOGERROR)
            try:
                if mods.Mods().on("trailers"):
                    import trailers
                    trailers.keep_order(monitor)
            except Exception as e:
                mods.log("Keeping the random rows in order failed: " + type(e).__name__, xbmc.LOGERROR)
            if first:
                first = False
                try:
                    import mysetup
                    mysetup.at_start(monitor)
                except Exception as e:
                    mods.log("Saying how the new setup went failed: {!r}".format(e), xbmc.LOGERROR)
            try:
                if mods.Mods().on("folders") and mods.Mods().on("infolders"):
                    import infolders
                    infolders.check(monitor)
            except Exception as e:  # only the kind of error: the text could hold an address
                mods.log("Copying pictures into folders failed: " + type(e).__name__, xbmc.LOGERROR)
            seen = mods.sources_saved()
            while not monitor.changed.is_set():
                if monitor.library.is_set():
                    monitor.library.clear()
                    try:
                        import kids
                        kids.refresh(monitor)
                    except Exception as e:
                        mods.log("Kids Collections couldn't be brought up to date: " + type(e).__name__, xbmc.LOGERROR)
                if monitor.waitForAbort(2):
                    raise SystemExit
                now = mods.sources_saved()
                if now != seen:  # a source was added or edited: give it its picture now, so one restart is enough
                    if monitor.waitForAbort(3):
                        raise SystemExit
                    mods.folder_pictures(mods.Mods())
                    seen = mods.sources_saved()
            monitor.changed.clear()
            if monitor.waitForAbort(1):
                break
            mods.Mods().save_shared()
