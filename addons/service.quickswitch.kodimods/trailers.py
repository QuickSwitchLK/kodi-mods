# -*- coding: utf-8 -*-
"""
Our Own Trailers: rest on a movie on the home rows, or open its Information, and its own trailer file plays by itself.

Only a movie in the library, and only a trailer file of its own. An address on the internet or another add-on is never used, and nothing
else starts when one ends or is stopped. It plays once: on the rows until you move off the movie, in Information until you leave it.

The skin files draw it. These are what the two sides tell each other, all on the home window:
    KodiMods.Trailer        where it is now: home, info, large or full. Empty when nothing should show
    KodiMods.Trailer.On     the one of ours that's playing, so the skin's own background video stays out of it
    KodiMods.Trailer.File   the movie in Information has a trailer file
    KodiMods.Trailer.Do     large: the Trailer button was pressed. back: Back was pressed on the home screen
    KodiMods.Trailer.Size, .Edge, .Info, .Fade    the choices in the settings
    KodiMods.Trailer.Cover  black over the video: first, open, slow or fast. The skin file says how each one fades
    KodiMods.Trailer.Bar    how much black is above the picture
    KodiMods.Info.*         which movie is in Information
"""
import json
import os
import re
import threading
import time

import xbmc
import xbmcgui
import xbmcvfs

import kids
import mods
import trickplay

ON = "KodiMods.Trailer"
SIZES, EDGES, INFO = ("960", "1280", "1440", "1600"), ("9", "18", "32"), ("560", "640", "700")
HUBS = ("home",) + tuple(str(n) for n in (1101, 1102, 1103, 1104, 1106, 1107, 1108, 1109))
FADES = ("500", "1000", "1800")
SETTLE = 3  # seconds a TV can need to change back after a movie
HOLD = 1.0  # seconds the last picture stays
LAST = .65  # Kodi closes a video about a third of a second before its end, so the last picture has to be caught just before that
AGAIN = 60  # seconds before looking again for a trailer that wasn't there: the NAS may only have been slow
MENU = "300"
SPOTLIGHT = "301"  # the big moving one at the top, not a row
BARS = (0, 2, 3, 6, 10, 12, 13, 15)  # the ones in the skin file
EXTENSIONS = ("mkv", "mp4", "m4v", "mov", "avi", "webm")
BUSY = "Window.IsActive(busydialog) | Window.IsActive(busydialognocancel)"


def is_file(path):
    """A file of your own, not something on the internet or from another add-on."""
    return bool(path) and not re.match(r"(plugin|https?|pvr|rtmp\w*|rtsp|mms|script|upnp)://", path, re.I)


def beside(video):
    """The names a trailer beside this movie could have."""
    if not is_file(video) or video.startswith("stack:") or "." not in re.split(r"[/\\]", video)[-1]:
        return []
    return ["{}-trailer.{}".format(video.rsplit(".", 1)[0], e) for e in EXTENSIONS]


def random_rows(node):
    """Every row that shows a playlist in random order, and has no sort of its own."""
    for item in node if isinstance(node, list) else []:
        if not isinstance(item, dict):
            continue
        path = item.get("path") or ""
        if path.lower().endswith(".xsp") and not item.get("widget_sortby"):
            if re.search(rb"<order[^>]*>\s*random", mods.read(xbmcvfs.translatePath(path)) or b"", re.I):
                yield item
        for inside in item.values():
            for found in random_rows(inside):
                yield found


def keep_order(monitor):
    """Kodi loads a row again whenever a video starts or stops, unless the row says how it's sorted. That mixes up a random row under
    your thumb. Saying "random" on the row itself, the same as choosing it in the menu editor, stops that."""
    if xbmc.getSkinDir() != kids.SKIN:
        return
    folder, changed = os.path.dirname(kids.menu_file()), []
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        path = os.path.join(folder, name)
        if not name.endswith(".json"):
            continue
        before = mods.read(path)
        try:
            menu = json.loads((before or b"[]").decode("utf-8-sig"))
        except ValueError:
            continue
        rows = list(random_rows(menu))
        if rows:
            keep = xbmcvfs.translatePath("special://profile/addon_data/{}/menu before random rows/{}".format(mods.ADDON_ID, name))
            if not os.path.isfile(keep):
                mods.write(keep, before)
            for item in rows:
                item["widget_sortby"] = "random"
            mods.write(path, json.dumps(menu, indent=4, ensure_ascii=False).encode("utf-8"))
            kids.forget_menu(name)
            changed.append(len(rows))
    if changed:
        mods.log("Our Own Trailers: {} random rows now stay in order while a trailer plays".format(sum(changed)))
        kids.rebuild_next()
        mods.reload_skin(monitor, False)


def bars(path, length, shape):
    """Black above the picture, in hundredths of a 16:9 height. Some trailers have it in the video itself, and only the Trickplay
    pictures can tell. The rest comes from the shape of the video."""
    found = max(0.0, (1 - 16 / 9.0 / shape) / 2) if shape > 0 else 0
    try:
        folder = trickplay.folder_for(path)
        if found < .01 and folder and xbmcvfs.exists(folder):
            from PIL import ImageChops
            pictures = trickplay.Pictures(folder, length)
            if pictures.count:
                sheet = pictures.sheet(0).convert("L")
                w, h, most = sheet.size[0] // pictures.across, 0, None
                h = int(round(w * 9 / 16.0))  # a short video's sheet can have fewer rows
                for n in range(min(pictures.across * (sheet.size[1] // h), int(length // pictures.gap))):
                    x, y = n % pictures.across * w, n // pictures.across * h
                    tile = sheet.crop((x, y, x + w, y + h))
                    most = ImageChops.lighter(most, tile) if most else tile
                if most:
                    dark = lambda y: most.crop((0, y, w, y + 1)).getextrema()[1] < 40
                    top = next((y for y in range(h // 4) if not dark(y)), 0)
                    bottom = next((y for y in range(h // 4) if not dark(h - 1 - y)), 0)
                    if top and bottom and abs(top - bottom) <= 3:
                        found = max(top, bottom) / float(h)
    except Exception:  # it's only for looks
        pass
    return str(next((b for b in BARS if b >= found * 100 - .4), BARS[-1]))


class Trailers(threading.Thread):
    def __init__(self, monitor, setting, log):
        super(Trailers, self).__init__(name="KodiMods Trailers")
        self.daemon = True
        self.monitor, self.setting, self.log = monitor, setting, log
        self.home, self.player = xbmcgui.Window(10000), xbmc.Player()
        self.file = ""           # the one playing now, if it's ours
        self.at = None           # where it was started: (place, movie)
        self.now, self.since = None, 0  # where you are, and since when
        self.done = {}           # place -> the movie that has had its turn there
        self.known = {}          # movie -> its trailer file
        self.none = {}           # movie -> when it last had no trailer that could be found
        self.row = self.last_row = self.last = None  # the row you're on, and the last movie you were on there
        self.mine = ""           # the last trailer we started
        self.watched, self.stopped = None, 0  # the movie somebody was watching, and when it stopped
        self.off = 0             # since when you've been on neither a row nor the menu
        self.good = 0            # when you were last seen where it was started
        self.choices = ()

    # --- what the skin is told
    def put(self, name, value):
        if self.home.getProperty(ON + name) != value:
            self.home.setProperty(ON + name, value)

    def drop(self, *names):
        for name in names:
            self.home.clearProperty(ON + name)

    def read_choices(self):
        pick = lambda key, values, usual: values[int(self.setting(key))] if self.setting(key) in "0123456789"[:len(values)] and self.setting(key) else values[usual]
        try:
            self.wait = max(1, min(30, int(float(self.setting("trailer_wait")))))
        except ValueError:
            self.wait = 4
        self.put(".Size", pick("trailer_size", SIZES, 0))
        self.put(".Edge", pick("trailer_edge", EDGES, 0))
        self.put(".Fade", pick("trailer_fade", FADES, 1))
        self.put(".Info", pick("trailer_info_size", INFO, 2) + pick("trailer_info_place", ("top", "mid"), 0))

    # --- where you are
    def place(self):
        """(place, movie), (place, None) when it isn't a library movie, or None when it's nowhere a trailer belongs."""
        see = xbmc.getCondVisibility
        if see("Window.IsVisible(movieinformation)"):
            if not see("Window.IsActive(movieinformation)") or see("ControlGroup(5000).HasFocus()"):
                return None
            kind, movie = (self.home.getProperty("KodiMods.Info." + n) for n in ("Type", "ID"))
            return "info", movie if kind == "movie" and movie.isdigit() and int(movie) > 0 else None
        if see("System.HasActiveModalDialog | System.ScreenSaverActive | Window.IsVisible(fullscreenvideo)") \
                or not see(" | ".join("Window.IsActive({})".format(w) for w in HUBS)):
            return None
        row = xbmc.getInfoLabel("Window.Property(TMDbHelper.WidgetContainer)")
        if not row.isdigit() or row == SPOTLIGHT or not see("Control.HasFocus({})".format(row)):
            return None
        self.row = row
        kind, movie = (xbmc.getInfoLabel("Container({}).ListItem.{}".format(row, n)) for n in ("DBType", "DBID"))
        return "home", movie if kind == "movie" and movie.isdigit() and int(movie) > 0 else None

    def trailer(self, place, movie):
        if movie not in self.known and time.time() - self.none.get(movie, -AGAIN) >= AGAIN:
            if place == "info":
                named, video = (self.home.getProperty("KodiMods.Info." + n) for n in ("Trailer", "File"))
            else:
                row = xbmc.getInfoLabel("Window.Property(TMDbHelper.WidgetContainer)")
                named, video = (xbmc.getInfoLabel("Container({}).ListItem.{}".format(row, n)) for n in ("Trailer", "FileNameAndPath"))
            found = [p for p in ([named] if is_file(named) else []) + beside(video) if xbmcvfs.exists(p)]
            if len(self.known) > 500:
                self.known.clear()
            if len(self.none) > 500:
                self.none.clear()
            if found:
                self.known[movie] = found[0]
                self.none.pop(movie, None)
            else:
                self.none[movie] = time.time()
        return self.known.get(movie, "")

    # --- playing
    def ours(self):
        """Is the thing playing the one we started? Never stop anything else."""
        try:
            return bool(self.file) and self.player.isPlaying() and self.player.getPlayingFile() == self.file
        except RuntimeError:
            return False

    def shape(self):
        """How wide the video is for its height. It's known a moment after it starts."""
        for _ in range(10):
            try:
                return float(xbmc.getInfoLabel("VideoPlayer.VideoAspect"))
            except ValueError:
                self.monitor.waitForAbort(.1)
        return 0

    def begin(self, at, show, path):
        self.file, self.at, self.good = path, at, time.time()
        self.mine = path
        self.put(".On", path)
        item = xbmcgui.ListItem(path=path)
        self.player.play(path, item, True)
        end = time.time() + 15
        while time.time() < end and not self.monitor.waitForAbort(.1):
            if self.ours() and xbmc.getCondVisibility("Player.HasVideo") and self.player.getTime() > 0:
                if show == "home":
                    self.put(".Bar", bars(path, self.player.getTotalTime(), self.shape()))
                self.put(".Cover", "first")
                self.put("", show)
                if show == "large":
                    self.monitor.waitForAbort(.15)
                    xbmc.executebuiltin("SetFocus(8802)")
                if not self.rest(.5, at):  # the fan art or the poster goes dark first
                    break
                self.put(".Cover", "open")
                return
            if not xbmc.getCondVisibility(BUSY) and self.place() != at:
                break  # moved on before it began
        self.halt()

    def rest(self, seconds, at):
        """Wait, unless you move on or it stops."""
        end = time.time() + seconds
        while time.time() < end:
            if self.monitor.waitForAbort(.05) or not self.ours() or (self.place() != at and xbmc.getGlobalIdleTime() <= 1):
                return False
        return True

    def ending(self):
        """Hold the last picture, then let it go dark. Stopping comes after that, where nobody sees it."""
        if not xbmc.getCondVisibility("Player.Paused"):
            self.player.pause()
        if self.rest(HOLD, self.at):
            self.put(".Cover", "slow")
            if self.rest(int(self.home.getProperty(ON + ".Fade") or 1000) / 1000.0 + .1, self.at):
                return self.halt(True)
        self.halt()

    def finished(self):
        """It ended, was stopped, or something else is playing."""
        place, movie = self.at or (None, None)
        if place:
            self.done[place] = movie
            self.done["home"] = movie if place == "info" else self.done.get("home")
        self.file, self.at = "", None
        self.drop("", ".On")
        if self.home.getProperty(ON + ".Do") != "back":  # Back may have been pressed this very moment
            self.drop(".Do")

    def halt(self, dark=False):
        """Kodi marks anything played to its end as watched, and remembers the place in anything longer than three minutes. Either one
        makes it load every row on the home screen again, which mixes up the random ones. So it goes back to the start first."""
        if self.ours():
            if not dark and self.home.getProperty(ON):
                self.put(".Cover", "fast")
                self.monitor.waitForAbort(.2)
            try:
                at, length = self.player.getTime(), self.player.getTotalTime()
                if at > 170 or at > length * .8:
                    if not xbmc.getCondVisibility("Player.Paused"):
                        self.player.pause()
                    self.player.seekTime(0)
                    for _ in range(20):
                        if self.monitor.waitForAbort(.05) or not self.ours() or self.player.getTime() < 60:
                            break
                    self.monitor.waitForAbort(.1)
            except RuntimeError:
                pass
            if self.ours():
                self.player.stop()
                for _ in range(40):  # so the next look doesn't find it still going
                    if self.monitor.waitForAbort(.05) or not self.ours():
                        break
        self.finished()

    def watch(self, here, idle):
        """One of ours is on. Is it time for it to go?"""
        if not self.ours():
            return self.finished()
        try:
            left = self.player.getTotalTime() - self.player.getTime()
            due = time.time() + left  # Kodi's own time moves in steps and can stand still at the end, so trust the earliest answer
            while LAST < left < 2.5 and here == self.at and not xbmc.getCondVisibility("Player.Paused"):
                if self.monitor.waitForAbort(.04) or not self.ours():
                    return
                due = min(due, time.time() + self.player.getTotalTime() - self.player.getTime())
                left = due - time.time()
                here = self.place()
            if left <= LAST:
                return self.ending()
        except RuntimeError:
            return self.finished()
        if here == self.at or xbmc.getCondVisibility(BUSY + " | Window.IsVisible(fullscreenvideo)"):
            self.good = time.time()
        elif idle <= 1 or time.time() - self.good > 3:  # a row that's loading again is empty for a moment, without a key being pressed
            left = idle <= 1 and self.at[0] == "home" and not xbmc.getCondVisibility("System.HasActiveModalDialog | Window.IsVisible(movieinformation)")
            self.halt()
            if left:
                self.done.pop("home", None)  # you moved off it, however quickly you come back

    def back(self):
        """Kodi went to full screen when Back was pressed, and the skin stopped the trailer. Once it's home again, press Back for real."""
        self.drop("")
        for _ in range(60):
            if not xbmc.getCondVisibility("Window.IsActive(fullscreenvideo) | Player.HasVideo"):
                break
            if self.monitor.waitForAbort(.05):
                return
        self.finished()
        self.drop(".Do")
        if xbmc.getCondVisibility("Window.IsActive(home)"):
            xbmc.executebuiltin("Action(Back)")

    def moved_off(self, here):
        """On the home rows, going up to the menu or to another row counts as leaving the movie, so it can play again."""
        if not self.done.get("home"):
            return
        see = xbmc.getCondVisibility
        if here and here[0] == "home":
            self.off = 0
            if self.row == self.last_row or xbmc.getGlobalIdleTime() > 2:
                return  # without a key being pressed it's only a row loading again
        elif here or not see(" | ".join("Window.IsActive({})".format(w) for w in HUBS)) \
                or see("System.HasActiveModalDialog | Window.IsVisible(movieinformation) | Player.HasVideo"):
            self.off = 0
            return
        elif not see("Control.HasFocus({})".format(MENU)):
            # Not on a row and not on the menu. While Information closes that's true for a moment, so it has to last
            if not self.off:
                self.off = time.time() if xbmc.getGlobalIdleTime() <= 2 else 0
                return
            if time.time() - self.off < 1:
                return
        self.off = 0
        self.done.pop("home")

    def after_a_movie(self, here):
        """A movie somebody watched keeps its own trailer quiet, until they move off it. True while that's going on."""
        if xbmc.getCondVisibility("Player.HasVideo") and not self.ours():
            try:
                playing = self.player.getPlayingFile()
            except RuntimeError:
                playing = ""
            if not playing or playing == self.mine:  # one of ours that's just closing
                return False
            if self.file:
                self.finished()
            kind, movie = (xbmc.getInfoLabel("VideoPlayer." + n) for n in ("DBType", "DBID"))
            if kind == "movie" and movie.isdigit():
                self.watched = movie
            elif self.watched is None:  # Kodi can't say which movie it is, so go by the one you were on when it began
                self.watched = self.last or ""
            self.stopped = time.time()
            return True
        if self.watched is None or not here:
            return False
        if here[1] and here[1] == self.watched:
            self.done[here[0]] = self.done["home"] = here[1]
            self.now, self.since = here, time.time()
        self.watched = None
        return False

    def step(self):
        choices = tuple(self.setting(k) for k in ("mod_trailers", "trailer_wait", "trailer_size", "trailer_edge", "trailer_info_size", "trailer_info_place", "trailer_fade"))
        if choices != self.choices:
            self.choices = choices
            self.read_choices()
        if choices[0] == "false":
            if self.file:
                self.halt()
            self.drop(".File", ".Do")
            return
        if self.home.getProperty(ON + ".Do") == "back":
            self.back()
            return
        here, idle = self.place(), xbmc.getGlobalIdleTime()
        if self.after_a_movie(here):
            self.drop(".Do")
            if here and here[0] == "info" and here[1]:
                self.put(".File", self.trailer(*here))
            return
        if not xbmc.getCondVisibility("Window.IsVisible(movieinformation)"):
            self.done.pop("info", None)  # left Information, so next time it plays again
            self.drop(".File")
            if here and here[0] == "home":
                self.moved_off(here)
                self.last, self.last_row = here[1], self.row
            else:
                self.moved_off(here)
        elif self.last:
            self.done["home"] = self.last  # coming out of Information, the row stays quiet
        if here and here[0] == "info" and here[1]:
            path = self.trailer(*here)
            self.put(".File", path)
            if self.home.getProperty(ON + ".Do"):
                self.drop(".Do")
                if self.ours():
                    self.put("", "large")
                    xbmc.executebuiltin("SetFocus(8802)")
                elif path:
                    if self.player.isPlaying():
                        self.player.stop()
                        self.monitor.waitForAbort(1)
                    self.begin(here, "large", path)
                return
        if self.file:
            return self.watch(here, idle)
        if here != self.now:
            if here and here[0] == "home" and here[1] and self.now != here:
                if idle <= 1:
                    if self.done.get("home") != here[1]:
                        self.done.pop("home", None)
                elif self.done.get("home"):
                    self.done["home"] = here[1]  # the row changed by itself, you didn't move
            self.now, self.since = here, time.time()
            return
        if not here or not here[1] or self.done.get(here[0]) == here[1]:
            return
        if time.time() - max(self.since, self.stopped + SETTLE) < self.wait or idle < self.wait or xbmc.getCondVisibility("Player.HasMedia | " + BUSY):
            return
        path = self.trailer(*here)
        if path:
            self.begin(here, here[0], path)
        else:
            self.done[here[0]] = here[1]

    def run(self):
        self.drop("", ".On", ".Do", ".File")
        while not self.monitor.waitForAbort(.1 if self.file else .2):
            try:
                self.step()
            except Exception as e:  # only the kind of error: the text could hold an address
                self.log("Trailers: " + type(e).__name__, xbmc.LOGWARNING)
                self.finished()
                self.monitor.waitForAbort(5)
        if self.ours():
            self.player.stop()
