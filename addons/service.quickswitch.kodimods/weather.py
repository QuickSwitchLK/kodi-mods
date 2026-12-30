# -*- coding: utf-8 -*-
"""
The weather screen: fills Arctic Fuse 2's home screen when the heading you're on only holds the Weather row, and the Weather window.

OzWeather does all the fetching. This reads what it put on Kodi's weather window, asks its own library for the hourly forecast
(OzWeather can get it but doesn't show it), and draws the parts a skin can't: curved lines, large numbers and the darkened radar map.
The lines are drawn in white, and the skin colours them, so they follow whichever colours are picked in the skin.
Nothing is drawn, and the skin's own weather is left showing, when OzWeather isn't the weather add-on.
"""
import calendar
import json
import os
import re
import shutil
import sys
import threading
import time

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from mods import ADDON_ID, log

OZ = "weather.ozweather"
P = "KodiMods.W."
ART = "special://home/addons/{}/resources/weather/".format(ADDON_ID)
GREY, SOFT, LOW, BLUE, WHITE = (188, 193, 206), (163, 169, 184), (211, 215, 224), (166, 220, 255), (240, 240, 242)
# OzWeather's picture numbers, as our kinds of weather. The day and night numbers are different, so one list does both
CODES = {"32": "sunny", "31": "clear", "34": "partly", "30": "partly", "33": "partly-night", "26": "cloudy", "29": "cloudy", "27": "cloudy",
         "23": "wind", "20": "fog", "21": "fog", "11": "showers", "39": "showers", "45": "showers", "12": "rain", "40": "rain", "2": "rain",
         "37": "storm", "38": "storm", "47": "storm", "5": "snow", "13": "snow", "41": "snow", "43": "snow", "46": "snow"}
WORDS = {"sunny": "sunny", "clear": "clear", "mostly_sunny": "partly", "partly_cloudy": "partly", "cloudy": "cloudy", "hazy": "fog", "light_rain": "showers",
         "windy": "wind", "fog": "fog", "shower": "showers", "rain": "rain", "dusty": "fog", "frost": "sunny", "snow": "snow", "storm": "storm",
         "light_shower": "showers", "heavy_shower": "rain", "tropical_cyclone": "storm"}
SKY = {"clear": "night", "partly-night": "night", "wind": "cloudy", "fog": "cloudy", "snow": "cloudy"}


def number(text):
    m = re.search(r"-?\d+(\.\d+)?", str(text or ""))
    return float(m.group()) if m else None


def whole(value):
    return int(value + .5) if value >= 0 else -int(-value + .5)


def at_night(kind):
    return {"sunny": "clear", "partly": "partly-night"}.get(kind, kind)


def clock(text):
    """'5:58am' as '5:58 AM'"""
    return re.sub(r"\s*([ap]m)$", lambda m: " " + m.group(1).upper(), text or "", flags=re.I)


def hour_name(when):
    when = when.astimezone()  # OzWeather's library gives world time
    if "%I" not in xbmc.getRegion("time") and "xx" not in xbmc.getRegion("time"):
        return when.strftime("%H:%M")
    return "{} {}".format(when.strftime("%I").lstrip("0"), "AM" if when.hour < 12 else "PM")


def fonts():
    """The skin's own bold and normal letters, for whichever font is picked."""
    folder, bold, normal = xbmcvfs.translatePath("special://skin/fonts/"), "Inter-Bold.ttf", "Inter-Regular.ttf"
    try:
        picked = json.loads(xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "Settings.GetSettingValue",
                                                            "params": {"setting": "lookandfeel.font"}})))["result"]["value"]
        with open(xbmcvfs.translatePath("special://skin/1080i/Font.xml"), encoding="utf-8") as f:
            part = re.search(r'<fontset id="{}".*?</fontset>'.format(re.escape(picked)), f.read(), re.S).group()
        names = [re.search(r'"font_{}">([^<]+)'.format(n), part) for n in ("bold", "regular")]
        if all(names) and all(os.path.isfile(folder + n.group(1)) for n in names):
            bold, normal = names[0].group(1), names[1].group(1)
    except Exception:
        pass
    return folder + bold, folder + normal


class Pen:
    """Draws the pictures. Everything is sized for the skin's 1920 x 1080."""

    def __init__(self, folder):
        from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
        self.Image, self.Chops, self.Draw, self.Filter, self.Font = Image, ImageChops, ImageDraw, ImageFilter, ImageFont
        self.folder, self.art, self.files, self.made = folder, xbmcvfs.translatePath(ART), fonts(), {}

    def font(self, size, bold=True):
        if (size, bold) not in self.made:
            self.made[size, bold] = self.Font.truetype(self.files[0 if bold else 1], size, layout_engine=self.Font.Layout.BASIC)
        return self.made[size, bold]

    def blank(self, w, h):
        # see-through white, not see-through black: no dark edges when it is stretched
        return self.Image.new("RGBA", (w, h), (255, 255, 255, 0))

    def save(self, im, name):
        im.save(os.path.join(self.folder, name + ".png"), compress_level=3)

    def write(self, im, xy, text, size, colour=WHITE, anchor="ms", bold=True):
        """Straight onto a see-through picture, keeping the letters' edges smooth."""
        mask = self.Image.new("L", im.size, 0)
        self.Draw.Draw(mask).text(xy, text, font=self.font(size, bold), fill=255, anchor=anchor)
        layer = self.Image.new("RGBA", im.size, colour + (0,))
        layer.putalpha(mask)
        im.alpha_composite(layer)

    def icon(self, im, kind, x, y, size):
        with self.Image.open(os.path.join(self.art, "icon-{}.png".format(kind))) as src:
            im.alpha_composite(src.convert("RGBA").resize((size, size), self.Image.LANCZOS), (int(x), int(y)))

    @staticmethod
    def curve(points):
        out = [points[0]]
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            for i in range(1, 25):
                t = i / 24.0
                a, b, c, d = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
                m = (x0 + x1) / 2.0
                out.append((a * x0 + b * m + c * m + d * x1, (a + b) * y0 + (c + d) * y1))
        return out

    def line(self, w, h, points, width):
        """The curve as a mask, drawn large and shrunk so it is smooth."""
        z, big = 3, self.Image.new("L", (w * 3, h * 3), 0)
        d, p = self.Draw.Draw(big), [(x * z, y * z) for x, y in self.curve(points)]
        r = width * z / 2.0
        d.line(p, fill=255, width=int(width * z), joint="curve")
        for x, y in p:
            d.ellipse((x - r, y - r, x + r, y + r), fill=255)
        return big.resize((w, h), self.Image.LANCZOS)

    def white(self, mask, name):
        im = self.Image.new("RGBA", mask.size, (255, 255, 255, 0))
        im.putalpha(mask)
        self.save(im, name)

    def two_colours(self, mask, name):
        """One picture for the first colour, and one that fades in from left to right for the second."""
        self.white(mask, name)
        ramp = self.Image.linear_gradient("L").rotate(90).resize(mask.size)
        self.white(self.Chops.multiply(mask, ramp), name + "-2")


def draw_now(pen, n, kind, temp, high, low):
    im = pen.blank(640, 134)
    pen.icon(im, kind, 0, 10, 108)
    text, x = "-" if temp is None else str(whole(temp)), 130
    for letter in text:  # closer together than the font has them, like the mock-up
        pen.write(im, (x, 112), letter, 126, anchor="ls")
        x += int(pen.font(126).getlength(letter)) - 12
    x += 16
    pen.write(im, (x, 54), u"\u00b0C", 46, GREY, "ls")
    x += int(pen.font(46).getlength(u"\u00b0C")) + 22
    for value, arrow, colour, y in ((high, "up", WHITE, 62), (low, "down", LOW, 104 if high is not None else 83)):
        if value is not None:
            pen.icon(im, arrow, x, y - 25, 26)
            pen.write(im, (x + 32, y), u"{}\u00b0".format(whole(value)), 32, colour, "ls")
    pen.save(im, "now-{}".format(n))


def draw_hours(pen, hours):
    w, h, top, bottom, c = 1110, 176, 104, 134, 111.0
    temps = [a["temp"] for a in hours]
    low, high = min(temps), max(temps)
    points = [(c * (i + .5), bottom - (t - low) / ((high - low) or 1) * (bottom - top)) for i, t in enumerate(temps)]
    im = pen.blank(w, h)
    for (x, y), a in zip(points, hours):
        pen.write(im, (x, 22), a["name"], 24, GREY, bold=False)
        pen.icon(im, a["kind"], x - 20, 28, 40)
        pen.write(im, (x, y - 14), u"{}\u00b0".format(whole(a["temp"])), 28)
        if a["rain"] is not None:
            pen.write(im, (x, h - 6), "{}%".format(whole(a["rain"])), 23, BLUE if a["rain"] >= 40 else SOFT, bold=False)
    pen.save(im, "hours")
    pen.two_colours(pen.line(w, h, points, 5), "hours-line")


def draw_week(pen, days):
    w, h, top, bottom = 1760, 228, 114, 158
    low = min(d["low"] for d in days)
    span = (max(d["high"] for d in days) - low) or 1
    # the first day is right under the first hour, and the last is as far from the other side
    place = lambda i, t: (55.5 + 274.83 * i, bottom - (t - low) / span * (bottom - top))
    highs, lows = [place(i, d["high"]) for i, d in enumerate(days)], [place(i, d["low"]) for i, d in enumerate(days)]
    im, soft = pen.blank(w, h), pen.Image.new("RGBA", (w, h), (141, 144, 156, 0))
    if len(days) > 1:
        soft.putalpha(pen.line(w, h, lows, 4))
        im.alpha_composite(soft)
    for i, d in enumerate(days):
        x = highs[i][0]
        pen.write(im, (x, 26), d["name"], 26)
        pen.icon(im, d["kind"], x - 23, 33, 46)
        pen.write(im, (x, highs[i][1] - 13), u"{}\u00b0".format(whole(d["high"])), 28)
        pen.write(im, (x, lows[i][1] + 30), u"{}\u00b0".format(whole(d["low"])), 26, LOW)
        if d["rain"] is not None:
            pen.write(im, (x, h - 6), "{}%".format(whole(d["rain"])), 23, BLUE if d["rain"] >= 40 else SOFT, bold=False)
    pen.save(im, "week")
    pen.two_colours(pen.line(w, h, highs, 5), "week-line")
    area = pen.Image.new("L", (w * 2, h * 2), 0)
    pen.Draw.Draw(area).polygon([(x * 2, y * 2) for x, y in pen.curve(highs) + pen.curve(lows)[::-1]], fill=255)
    y0, y1 = int(min(y for _, y in highs)), int(max(y for _, y in lows)) + 1
    fade = pen.Image.new("L", (1, h), 0)
    fade.putdata([int(70 * max(0, 1 - max(0, y - y0) / float(max(1, y1 - y0)))) if y >= y0 else 70 for y in range(h)])
    pen.white(pen.Chops.multiply(area.resize((w, h), pen.Image.LANCZOS), fade.resize((w, h))), "week-fill")


# ------------------------------------------------------------------------------------------------------------------ radar
def radar_places(radar):
    """OzWeather 3 keeps its radar pictures in Kodi's temporary folder. Older ones kept them in its own."""
    for back, loop in (("special://temp/ozweather/backgrounds/{}/", "special://temp/ozweather/loop/{}/"),
                       ("special://profile/addon_data/weather.ozweather/radarbackgrounds/{}/", "special://profile/addon_data/weather.ozweather/currentloop/{}/")):
        back, loop = (xbmcvfs.translatePath(p.format(radar)) for p in (back, loop))
        if os.path.isdir(back) and os.path.isdir(loop):
            frames = {}
            for name in sorted(os.listdir(loop)):
                bits = name.split(".")
                if name.endswith(".png") and len(bits) > 2 and re.match(r"^\d{12}$", bits[-2]):
                    frames[bits[-2]] = os.path.join(loop, name)
            if frames:
                return back, [(t, frames[t]) for t in sorted(frames)][-13:]
    return None, []


def draw_radar(pen, radar, stop):
    """The map darkened and its place names turned white, then each rain picture with its time and how far through it is."""
    back, frames = radar_places(radar)
    if not frames:
        return False
    Image = pen.Image

    def layer(name):
        for found in sorted(os.listdir(back)):
            if found.endswith(".png") and name in found:
                with Image.open(os.path.join(back, found)) as im:
                    return im.convert("RGBA").crop((0, 0, 512, 512))
        return None

    base = Image.new("RGBA", (512, 512), (200, 196, 154, 255))
    for name in ("background", "topography", "waterways", "catchments"):
        im = layer(name)
        if im:
            base.alpha_composite(im)
    base.alpha_composite(Image.new("RGBA", base.size, (9, 12, 20, 196)))
    names = Image.new("RGBA", (512, 512), (255, 255, 255, 0))
    for name, strength in (("range", .35), ("locations", 1)):
        im = layer(name)
        if im:
            light = im.convert("L").point(lambda v: 255 - v if v < 128 else v)
            im = Image.merge("RGBA", (light, light, light, im.getchannel("A").point(lambda v: int(v * strength))))
            (names if name == "locations" else base).alpha_composite(im)
    is_12 = "%I" in xbmc.getRegion("time") or "xx" in xbmc.getRegion("time")
    # each picture is a line of space for the title and the time, then the map, then the marks: nothing sits on the map
    for folder, w, h, shape, size in (("radar", 590, 414, "radar-shape", 26), ("radar-large", 920, 920, "radar-shape-large", 34)):
        os.makedirs(os.path.join(pen.folder, folder), exist_ok=True)
        with Image.open(os.path.join(pen.art, shape + ".png")) as im:
            shape = im.convert("RGBA").getchannel("A")
        top, tall = 44, h + 66
        cut = 512.0 * h / w
        # the top strip is the Bureau's title bar, so the square one leaves that out
        box = (0, (512 - cut) / 2, 512, (512 + cut) / 2) if h < w else (8.5, 17, 503.5, 512)

        def fit(im):
            im = im.resize((w, h), Image.BICUBIC, box=box)
            im.putalpha(pen.Chops.multiply(im.getchannel("A"), shape))
            return im

        def placed(im):
            whole_thing = pen.blank(w, tall)
            whole_thing.paste(im, (0, top))
            return whole_thing

        pen.save(placed(fit(base)), folder + "-map")
        over = fit(names)
        glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        glow.putalpha(pen.Chops.multiply(over.getchannel("A").filter(pen.Filter.GaussianBlur(3)).point(lambda v: min(255, v * 2)), shape))
        glow.alpha_composite(over)
        pen.save(placed(glow), folder + "-names")
        count = len(frames)
        step = (w + 6) / float(count)
        for i, (stamp, path) in enumerate(frames):
            if stop():
                return False
            with Image.open(path) as im:
                rain = im.convert("RGBA").crop((0, 0, 512, 512))
            pen.Draw.Draw(rain).rectangle((0, 0, 512, 17), fill=(0, 0, 0, 0))  # the Bureau's own title bar
            rain = placed(fit(rain))
            when = time.localtime(calendar.timegm(time.strptime(stamp, "%Y%m%d%H%M")))
            text = time.strftime("%I:%M %p" if is_12 else "%H:%M", when)
            pen.write(rain, (w, 28), text.lstrip("0") if is_12 else text, size, anchor="rs")
            d = pen.Draw.Draw(rain)
            for j in range(count):
                d.rounded_rectangle((j * step, tall - 8, (j + 1) * step - 6, tall - 1), 3, fill=(255, 255, 255, 255 if j <= i else 64))
            pen.save(rain, os.path.join(folder, "{:02d}".format(i)))
    return True


# ------------------------------------------------------------------------------------------------------ the hourly forecast
class Hourly:
    """Asks OzWeather's own library, for the place OzWeather is showing."""

    def __init__(self):
        self.hours, self.place, self.asked, self.http = [], None, 0, None

    def library(self):
        for name in ("requests", "urllib3", "chardet", "idna", "certifi", "pytz"):
            if not xbmc.getCondVisibility("System.HasAddon(script.module.{})".format(name)):
                continue  # some boxes have these built in
            path = os.path.join(xbmcvfs.translatePath(xbmcaddon.Addon("script.module." + name).getAddonInfo("path")), "lib")
            if path not in sys.path:
                sys.path.append(path)
        path = os.path.join(xbmcvfs.translatePath(xbmcaddon.Addon(OZ).getAddonInfo("path")), "resources", "lib")
        if path not in sys.path:
            sys.path.append(path)  # last, so nothing of ours or Kodi's is hidden by it
        import auweather
        from auweather.http import Http
        if self.http is None:
            self.http = Http()
        return auweather

    def get(self, latitude, longitude):
        place, now = (latitude, longitude), time.time()
        if place != self.place:
            self.hours, self.place, self.asked = [], place, 0
        current = int(now // 3600)
        if now - self.asked > (1500 if self.hours else 600) or not self.hours and now - self.asked > 60:
            self.asked = now
            try:
                found = self.library().get_weather(latitude, longitude, sections=("hourly",), http=self.http)
                hours = [h for h in ((found.get("hourly") or {}).get("hours") or []) if h.get("temp") is not None and h.get("time")]
                if hours:
                    self.hours = hours
                else:
                    log("Weather: no hourly forecast ({})".format(", ".join(sorted((found.get("errors") or {}).keys()))), xbmc.LOGWARNING)
            except Exception as e:  # only the kind of error: the text could hold where you live
                log("Weather: the hourly forecast failed: " + type(e).__name__, xbmc.LOGWARNING)
        return [h for h in self.hours if int(h["time"].timestamp() // 3600) >= current][:10]


# ------------------------------------------------------------------------------------------------------------ the main part
def headings():
    """The headings on this profile's home screen that hold the Weather row and nothing else."""
    name = "skinvariables-shortcut-sidemenu.json"
    for base in ("special://profile/addon_data/script.skinvariables/nodes/{}/".format(xbmc.getSkinDir()), "special://skin/shortcuts/"):
        try:
            with open(xbmcvfs.translatePath(base + name), encoding="utf-8") as f:
                items = json.load(f)
        except (OSError, ValueError):
            continue
        found = []
        for item in items:
            rows = item.get("widgets") or []
            if item.get("guid") and len(rows) == 1 and rows[0].get("path") == "Weather":
                found.append(item["guid"])
        return found
    return []


class Screen(threading.Thread):
    def __init__(self, monitor, switched_on):
        super(Screen, self).__init__(daemon=True)
        self.monitor, self.switched_on = monitor, switched_on
        self.home, self.window = xbmcgui.Window(10000), xbmcgui.Window(12600)
        self.root = xbmcvfs.translatePath("special://temp/kodimods-weather/")
        self.hourly, self.names = Hourly(), set()

    def stopping(self):
        return self.monitor.abortRequested()

    def w(self, name):
        return self.window.getProperty(name)

    def town(self):
        for text in (self.w("Current.Location"), xbmc.getInfoLabel("Weather.Location"), self.w("Location")):
            if text and not text.isdigit():
                return text
        return ""

    def put(self, name, value):
        self.names.add(name)
        self.home.setProperty(P + name, "" if value is None else str(value))

    def clear(self):
        self.home.clearProperty(P + "Ready")
        for name in self.names:
            self.home.clearProperty(P + name)
        self.names = set()

    def signature(self):
        names = ["Location", "Forecast.Latitude", "Current.Ozw_Temperature", "Current.Temperature", "Current.RainSince9", "Current.Wind", "Current.WindGust", "Current.Location", "Updated"]
        names += ["Day{}.{}".format(i, k) for i in range(7) for k in ("FanartCode", "HighTemp", "LowTemp", "RainChance", "ShortDay")]
        return [self.w(n) for n in names] + [time.localtime().tm_hour, self.hourly.hours == [] and int(time.time() // 660), fonts()[0]]

    def run(self):
        shutil.rmtree(self.root, ignore_errors=True)
        seen = seen_radar = None
        checked = asked = 0
        on = True
        self.clear()
        while not self.monitor.waitForAbort(2):
            try:
                if time.time() - asked > 20:  # not every time: Kodi reads the whole settings file to answer
                    asked, on = time.time(), self.switched_on()
                if not (on and xbmc.getSkinDir() == "skin.arctic.fuse.2" and xbmc.getCondVisibility("String.IsEqual(Weather.Plugin,{})".format(OZ))):
                    if seen:
                        self.clear()
                    seen = seen_radar = None
                    continue
                if time.time() - checked > 20:  # the menu can be changed at any time
                    checked = time.time()
                    found = (headings() + ["none", "none"])[:2]
                    self.put("Guid1", found[0])
                    self.put("Guid2", found[1])
                if self.w("Weather.IsFetched") != "true" or xbmc.Player().isPlayingVideo() and seen:
                    continue  # OzWeather is part way through, or a video is on: what's showing stays
                now = self.signature()
                if now != seen:
                    if self.build():
                        seen = self.signature()  # again, because building fetches the hours
                    else:
                        self.monitor.waitForAbort(20)
                        continue
                radar = self.w("Radar")
                _, frames = radar_places(radar) if radar else (None, [])
                mark = (radar, [t for t, _ in frames])
                if frames and mark != seen_radar:
                    seen_radar = mark
                    self.build_radar(radar)
                elif not frames:
                    self.put("Radar", "")
            except Exception as e:  # only the kind of error: the text could hold where you live
                log("Weather screen failed: {} (line {})".format(type(e).__name__, e.__traceback__.tb_lineno), xbmc.LOGERROR)
                self.monitor.waitForAbort(60)
        self.clear()

    def folder(self, kind):
        """A new folder each time, because Kodi remembers pictures by name. The one before stays until the next time."""
        old = sorted(n for n in (os.listdir(self.root) if os.path.isdir(self.root) else []) if n.startswith(kind))
        for name in old[:-1]:
            shutil.rmtree(os.path.join(self.root, name), ignore_errors=True)
        name = "{}-{}".format(kind, int(time.time() * 10))
        os.makedirs(os.path.join(self.root, name))
        return os.path.join(self.root, name), "special://temp/kodimods-weather/{}/".format(name)

    def build(self):
        days = []
        for i in range(7):
            high, low = number(self.w("Day{}.HighTemp".format(i))), number(self.w("Day{}.LowTemp".format(i)))
            if not self.w("Day{}.ShortDay".format(i)) or high is None and low is None:
                break
            days.append({"name": "Today" if i == 0 else self.w("Day{}.ShortDay".format(i)), "high": low if high is None else high, "low": high if low is None else low,
                         "kind": CODES.get(self.w("Day{}.FanartCode".format(i)), "cloudy"), "rain": number(self.w("Day{}.RainChance".format(i)))})
        if not days:
            return False
        path, shown = self.folder("w")
        pen = Pen(path)
        temp = number(self.w("Current.Ozw_Temperature") or self.w("Current.Temperature"))
        kind = days[0]["kind"]
        hours = []
        if self.w("Forecast.Latitude") and self.w("Forecast.Longitude"):
            for h in self.hourly.get(float(self.w("Forecast.Latitude")), float(self.w("Forecast.Longitude"))):
                k = WORDS.get(h.get("descriptor"), "cloudy")
                hours.append({"name": hour_name(h["time"]), "temp": h["temp"], "rain": h.get("rain_chance"), "kind": at_night(k) if h.get("is_night") else k,
                              "night": h.get("is_night")})
        if hours:
            kind = hours[0]["kind"]  # what it's doing now, not the whole day's forecast
            hours[0]["name"] = "Now"
            hours[0]["temp"] = hours[0]["temp"] if temp is None else temp
        night = hours[0]["night"] if hours else kind in ("clear", "partly-night")
        draw_now(pen, 0, kind, temp, days[0]["high"], days[0]["low"])
        for i, d in enumerate(days[1:], 1):
            draw_now(pen, i, d["kind"], d["high"], None, d["low"])
        draw_week(pen, days)
        if len(hours) > 1:
            draw_hours(pen, hours)
        # everything is drawn: now show it
        self.put("Hours", "true" if len(hours) > 1 else "")
        town, feels = self.town().split(",")[0].strip(), number(self.w("Current.Ozw_FeelsLike") or self.w("Current.FeelsLike"))
        self.put("Town", self.town())
        self.put("Sub0", " \u00b7 ".join(x for x in (town, "" if feels is None else u"feels like {}\u00b0".format(whole(feels))) if x))
        self.put("SubW", u"" if feels is None else u"Feels like {}\u00b0".format(whole(feels)))
        self.put("Sky0", "night" if night and SKY.get(kind, kind) in ("night", "cloudy", "partly", "sunny") else SKY.get(kind, kind))
        self.put("Text0", self.w("Current.Condition").rstrip("."))
        chance = lambda i: "-" if i >= len(days) or days[i]["rain"] is None else "{}%".format(whole(days[i]["rain"]))
        # Kodi turns Current.Wind into a sentence, and the add-on spells its own copy two ways
        speed = self.w("Current.Ozw_WindSpeed") or self.w("Current.OzW_WindSpeed") or self.w("Current.WindSpeed")
        speed = speed + " km/h" if re.match(r"^[\d.]+$", speed) else speed
        wind = " ".join(x for x in (self.w("Current.WindDirection"), speed) if x)
        gust = self.w("Current.WindGust")
        humidity = self.w("Current.Ozw_Humidity") or self.w("Current.Humidity")
        for i, value in enumerate((chance(0), (self.w("Current.RainSince9") or "0") + " mm", wind or "-", "-" if humidity in ("", "N/A") else humidity.rstrip("%") + "%",
                                   self.w("Day0.UVIndex").split(" (")[0] or "-", self.w("Current.FireDanger") or "-", clock(self.w("Current.Sunrise")) or "-",
                                   clock(self.w("Current.Sunset")) or "-", "-" if number(gust) is None else "{} km/h".format(whole(number(gust)))), 1):
            self.put("F{}".format(i), value)
        for i in range(1, 7):
            here = i < len(days)
            self.put("Sky{}".format(i), SKY.get(days[i]["kind"], days[i]["kind"]) if here else "")
            self.put("Text{}".format(i), self.w("Day{}.Outlook".format(i)).rstrip("."))
            self.put("Sub{}".format(i), self.w("Day{}.Title".format(i)))
            self.put("R{}".format(i), chance(i))
            amount = self.w("Day{}.RainAmount".format(i))
            self.put("A{}".format(i), "0 mm" if amount in ("", "None") else amount.replace("mm", " mm").replace("-", " to "))
            self.put("U{}".format(i), self.w("Day{}.UVIndex".format(i)) or "-")
            text = self.w("Day{}.OutlookLong".format(i))
            self.put("Long{}".format(i), "" if text == self.w("Day{}.Outlook".format(i)) else text)
        self.put("Dir", shown)
        self.home.setProperty(P + "Ready", "true")
        return True

    def build_radar(self, radar):
        path, shown = self.folder("r")
        if draw_radar(Pen(path), radar, self.stopping):
            self.put("Radar", shown)
