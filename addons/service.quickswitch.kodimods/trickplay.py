# -*- coding: utf-8 -*-
"""
Trickplay Preview: a small picture of where you're skipping to, above the right end of the seek bar.

The pictures are the ones Jellyfin makes. They sit beside the video, in a folder with the video's own name and .trickplay on the end:
    My Movie.trickplay/320 - 10x10/0.jpg, 1.jpg, ...
Each file is a sheet of small pictures (ten across and ten down here). Nothing says how many seconds apart they are, so that's worked
out from the length of the video. A video without them, or with ones that can't be read, just has no preview.

The seek bar's file is also changed by Logo While You Skip, so the skin part is added to whichever copy is in use.
"""
import io
import os
import re
import shutil
import threading

import xbmc
import xbmcgui
import xbmcvfs

FILE = "1080i/DialogSeekBar.xml"
MARK = "KodiMods.Trickplay"
SIZES = (320, 400, 480)  # Small, Medium, Large. On a screen 1920 across
TEMP = "special://temp/kodimods_trickplay/"  # Kodi doesn't keep its own copies of pictures from here
SKIPPING = "Player.Seeking | Player.HasPerformedSeek(2) | Player.Forwarding | Player.Rewinding"
GAPS = (10, 5, 15, 20, 30, 60, 2, 1)  # seconds between pictures. Jellyfin's own setting is 10

AFTER = "                <include>OSD_Progress_Bar</include>"
PART = """
                <!-- Kodi Mods: Trickplay Preview, a picture of the place you're skipping to -->
                <control type="group">
                    <right>view_pad</right>
                    <bottom>244</bottom>
                    <width>480</width>
                    <height>480</height>
                    <visible>Window.IsActive(VideoFullScreen.xml) + !Window.IsActive(videoosd) + !Window.IsVisible(1153)</visible>
                    <visible>Player.Seeking | Player.HasPerformedSeek(2) | Player.Forwarding | Player.Rewinding</visible>
                    <visible>!String.IsEmpty(Window(Home).Property(KodiMods.Trickplay))</visible>
                    <animation effect="fade" start="0" end="100" time="200">Visible</animation>
                    <animation effect="fade" start="100" end="0" time="300">Hidden</animation>
                    <include>OSD_HideControls</include>{sizes}
                </control>"""
EACH = """
                    <control type="group">
                        <right>0</right>
                        <width>{w}</width>
                        <visible>String.IsEqual(Window(Home).Property(KodiMods.Trickplay.Size),{w})</visible>
                        <control type="image">
                            <texture>$INFO[Window(Home).Property(KodiMods.Trickplay)]</texture>
                            <aspectratio align="right" aligny="bottom">keep</aspectratio>
                            <fadetime>0</fadetime>
                        </control>
                        <control type="label">
                            <bottom>14</bottom>
                            <height>38</height>
                            <align>center</align>
                            <aligny>center</aligny>
                            <font>font_mini_bold</font>
                            <textcolor>panel_fg_100</textcolor>
                            <label>$INFO[Player.SeekTime(hh:mm:ss)]</label>
                        </control>
                    </control>"""


def add(data):
    text = data.decode("utf-8")
    nl = "\r\n" if "\r\n" in text else "\n"
    part = PART.replace("{sizes}", "".join(EACH.replace("{w}", str(w)) for w in SIZES))
    return text.replace(AFTER, AFTER + part.replace("\n", nl), 1).encode("utf-8")


def folder_for(video):
    """The folder of pictures that belongs to a video."""
    if not video or video.startswith(("plugin:", "http:", "https:", "stack:", "pvr:", "bluray:", "udf:", "iso9660:")) or "." not in re.split(r"[/\\]", video)[-1]:
        return ""
    return video.rsplit(".", 1)[0] + ".trickplay" + ("\\" if "\\" in video and "/" not in video else "/")


def gap_for(length, sheets, each):
    """Seconds between the pictures: the usual setting that gives this many sheets for a video this long."""
    for gap in GAPS:
        if (sheets - 1) * each < length / gap + 1 and length / gap <= sheets * each + 1:
            return gap
    return length / float(sheets * each)


class Pictures(object):
    """One video's pictures."""
    def __init__(self, folder, length):
        self.sheets, self.length = {}, length
        self.folder = self.count = self.gap = None
        sets = sorted((int(m.group(1)), m.group(0), int(m.group(2)), int(m.group(3))) for m in
                      (re.match(r"(\d+) - (\d+)x(\d+)$", n.rstrip("/\\")) for n in xbmcvfs.listdir(folder)[0]) if m)
        for _, name, across, down in reversed(sets):  # the widest
            where = folder + name + folder[-1]
            count = len([n for n in xbmcvfs.listdir(where)[1] if re.match(r"\d+\.jpe?g$", n, re.I)])
            if count and across and down:
                self.folder, self.across, self.down, self.count = where, across, down, count
                self.gap = gap_for(length, count, across * down)
                break

    def number(self, seconds):
        last = min(self.count * self.across * self.down, int(-(-self.length // self.gap))) - 1
        return max(0, min(last, int(seconds // self.gap)))

    def sheet(self, n):
        if n not in self.sheets:
            from PIL import Image
            f = xbmcvfs.File("{}{}.jpg".format(self.folder, n))
            try:
                data = bytes(f.readBytes())
            finally:
                f.close()
            im = Image.open(io.BytesIO(data))
            im.load()
            while len(self.sheets) > 1:  # the two last used are enough, they're large
                self.sheets.pop(next(iter(self.sheets)))
            self.sheets[n] = im.convert("RGB")
        return self.sheets[n]

    def draw(self, number, width, path):
        """Cut one out, make it this wide, round its corners, and darken the spot where the time goes."""
        from PIL import Image, ImageDraw
        sheet = self.sheet(number // (self.across * self.down))
        w, h = sheet.size[0] // self.across, sheet.size[1] // self.down
        x, y = number % self.across * w, number // self.across % self.down * h
        size = width, max(1, int(round(width * h / float(w))))
        im = sheet.crop((x, y, x + w, y + h)).resize(size, Image.LANCZOS).convert("RGBA")
        big = Image.new("L", (size[0] * 2, size[1] * 2), 0)
        ImageDraw.Draw(big).rounded_rectangle((0, 0, size[0] * 2 - 1, size[1] * 2 - 1), 28, fill=255)
        pill = Image.new("L", (size[0] * 2, size[1] * 2), 0)  # behind the time, which the skin writes
        ImageDraw.Draw(pill).rounded_rectangle((size[0] - 146, size[1] * 2 - 104, size[0] + 146, size[1] * 2 - 28), 38, fill=190)
        im.paste((0, 0, 0), (0, 0), pill.resize(size, Image.LANCZOS))
        im.putalpha(big.resize(size, Image.LANCZOS))
        im.save(path, "PNG", compress_level=1)


class Preview(threading.Thread):
    def __init__(self, monitor, setting, log):
        super(Preview, self).__init__(name="KodiMods Trickplay")
        self.daemon = True
        self.monitor, self.setting, self.log = monitor, setting, log
        self.home, self.player = xbmcgui.Window(10000), xbmc.Player()
        self.pictures, self.video, self.turn = None, "", 0
        self.temp = xbmcvfs.translatePath(TEMP)

    def clear(self):
        self.home.clearProperty(MARK)

    def opened(self):
        """A video that wasn't playing before. Returns whether it has pictures."""
        self.pictures = None
        self.clear()
        shutil.rmtree(self.temp, ignore_errors=True)
        folder = folder_for(self.video)
        if not folder or self.setting("mod_trickplay") == "false" or not xbmcvfs.exists(folder):
            return
        found = Pictures(folder, self.player.getTotalTime())
        if not found.count:
            return
        os.makedirs(self.temp, exist_ok=True)
        self.width = SIZES[{"0": 0, "1": 1}.get(self.setting("trickplay_size"), 2)]
        self.home.setProperty(MARK + ".Size", str(self.width))
        self.turn += 1
        self.pictures = found
        self.log("Trickplay: {} sheets, a picture every {:g} seconds".format(found.count, found.gap))
        found.sheet(found.number(self.player.getTime()) // (found.across * found.down))  # ready for the first skip

    def show(self):
        try:
            seconds = int(xbmc.getInfoLabel("Player.SeekTime(secs)"))
        except ValueError:
            return None
        number = self.pictures.number(seconds)
        name = "{}-{}.png".format(self.turn, number)
        path = os.path.join(self.temp, name)
        if not os.path.isfile(path):
            self.pictures.draw(number, self.width, path)
        self.home.setProperty(MARK, TEMP + name)
        return number

    def run(self):
        self.clear()
        pause = 1
        while not self.monitor.waitForAbort(pause):
            pause = 1
            try:
                if not self.player.isPlayingVideo():
                    if self.video:
                        self.video, self.pictures = "", None
                        self.clear()
                        shutil.rmtree(self.temp, ignore_errors=True)
                    continue
                playing = self.player.getPlayingFile()
                if playing != self.video:
                    if self.player.getTotalTime() <= 0:
                        continue  # not started yet
                    self.video = playing
                    self.opened()
                if not self.pictures:
                    continue
                pause = .1
                if xbmc.getCondVisibility(SKIPPING):
                    self.show()
                elif self.home.getProperty(MARK) and not xbmc.getCondVisibility("Player.HasPerformedSeek(3)"):
                    self.clear()  # so the next skip doesn't start with this one's picture
            except Exception as e:  # only the kind of error: the text could hold an address
                self.log("Trickplay stopped for this video: " + type(e).__name__, xbmc.LOGWARNING)
                self.pictures = None
                self.clear()
