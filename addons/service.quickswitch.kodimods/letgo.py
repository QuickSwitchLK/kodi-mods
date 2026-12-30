# -*- coding: utf-8 -*-
"""
Fast profile switching.

When a profile switches, Kodi stops the add-ons one at a time and waits up to 5 seconds for each. While it waits it keeps the screen locked,
so an add-on that's asking what's on the screen can't get its answer, can't stop, and Kodi waits out the whole 5 seconds.

Kodi does let go of the screen for a moment each time it draws a frame, and it draws one when a window opens. So this opens an empty
window and closes it again, but only while the screen really is locked. The close is sent right behind the open, so the window is never
still there when Kodi wants to show the profile picker or the home screen.
"""
import threading
import time

import xbmc

ASKED, DONE = "KodiMods.LetGo", "KodiMods.LetGoDone"
LOCKED = .15  # seconds without an answer from the screen
LONGEST, QUIET = 60, 4  # give up after a minute without a switch, or stop once the screen has been answering again this long


def prop(name):
    return xbmc.getInfoLabel("Window(Home).Property({})".format(name))  # this one never waits for the screen


class Screen(threading.Thread):
    """Keeps asking the screen something. When the answers stop coming, it's locked."""
    def __init__(self):
        super().__init__(daemon=True)
        self.answered, self.over = time.time(), False

    def run(self):
        while not self.over:
            xbmc.getCondVisibility("true")
            self.answered = time.time()
            time.sleep(.03)


def run():
    monitor, screen, me = xbmc.Monitor(), Screen(), "{:.3f}".format(time.time())
    xbmc.executebuiltin("SetProperty({},{},Home)".format(ASKED, me))
    screen.start()
    began, sent, freed, seen = time.time(), 0, None, False
    while not monitor.abortRequested() and time.time() - began < LONGEST:
        seen = seen or prop(ASKED) == me
        if seen and prop(ASKED) != me:  # a newer one has taken over
            break
        if time.time() - screen.answered > LOCKED:
            freed = time.time()
            if sent == 0 or prop(DONE) == "{}-{}".format(me, sent):  # one at a time: Kodi may be too busy to look at them
                sent += 1
                xbmc.executebuiltin("ActivateWindow(1189)")
                xbmc.executebuiltin("Dialog.Close(1189,true)")
                xbmc.executebuiltin("SetProperty({},{}-{},Home)".format(DONE, me, sent))
        elif freed and time.time() - freed > QUIET:
            break
        time.sleep(.03)
    screen.over = True
    if sent:
        xbmc.log("[service.quickswitch.kodimods] Fast profile switching: let go of the screen {} times in {:.1f} seconds".format(sent, freed - began), xbmc.LOGINFO)
