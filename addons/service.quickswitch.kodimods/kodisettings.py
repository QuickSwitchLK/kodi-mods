# -*- coding: utf-8 -*-
"""
Kodi's own settings, for Profile Sync. Each profile has its own, so a profile made by hand on another box starts with Kodi's defaults.

Only the settings listed here travel. Anything about one box stays on it: sound, screen, video decoding, network, the box's name, passwords,
locks, power, and the TV remote. The Control page (Settings, Services) travels without its password. A setting Kodi adds later stays put as well, until it's added here.
A setting that's at Kodi's default on the Master is put back to the default on the other box.
"""
import json
import re
import xml.etree.ElementTree as ET

import xbmc

FILE = "kodi settings.json"
OWN = "this box only.json"  # sound, screen and so on: in a box's own backups, never shared
GROUPS = ("filelists", "myvideos", "videolibrary", "musiclibrary", "mymusic", "musicfiles", "pictures", "slideshow", "subtitles", "locale", "accessibility",
          "screensaver", "eventlog", "scrapers")
ALSO = ("videoplayer.autoplaynextitem", "videoplayer.seeksteps", "videoplayer.seekdelay", "videoplayer.preferdefaultflag", "videoplayer.filestreamdisplayorder",
        "videoplayer.teletextenabled", "videoplayer.quitstereomodeonstop", "musicplayer.autoplaynextitem", "musicplayer.queuebydefault", "musicplayer.seeksteps",
        "musicplayer.seekdelay", "lookandfeel.soundskin", "lookandfeel.enablerssfeeds", "lookandfeel.startupaction", "lookandfeel.startupwindow",
        "lookandfeel.font", "lookandfeel.skintheme", "lookandfeel.skincolors", "lookandfeel.rssedit",
        "musicplayer.crossfade", "musicplayer.crossfadealbumtracks", "musicplayer.visualisation", "musicplayer.replaygaintype",
        # how Kodi talks to a NAS. The same NAS needs the same on every box
        "smb.workgroup", "smb.winsserver", "smb.minprotocol", "smb.maxprotocol", "smb.legacysecurity", "nfs.version",
        "weather.addon", "weather.currentlocation", "addons.updatemode", "general.addonupdates", "general.addonnotifications", "epg.pastdaystodisplay", "epg.futuredaystodisplay", "epg.selectaction",
        "epg.hidenoinfoavailable",
        # Control. Not the password, and not HTTPS, which needs certificate files on the box
        "services.webserver", "services.webserverport", "services.webserverauthentication", "services.webserverusername", "services.webskin",
        "services.esenabled", "services.esallinterfaces")
WEB, ASKS, PASSWORD = "services.webserver", "services.webserverauthentication", "services.webserverpassword"
# scanning on every box at once does the same job several times over in one shared library, deleting files is one box's choice, and the last few are the box's own
NOT = ("videolibrary.updateonstartup", "videolibrary.backgroundupdate", "musiclibrary.updateonstartup", "musiclibrary.backgroundupdate",
       "filelists.allowfiledeletion", "pictures.displayresolution", "slideshow.highqualitydownscaling", "subtitles.stereoscopicdepth",
       "locale.keyboardlayouts", "locale.activekeyboardlayout", "musiclibrary.exportfolder", "screensaver.disableforaudio", "screensaver.usedimonpause")
ADDON = re.compile(r"^(?:locale\.language|weather\.addon|screensaver\.mode|lookandfeel\.soundskin|services\.webskin|musicplayer\.visualisation|subtitles\.(?:tv|movie)|scrapers\..+|musiclibrary\.(?:albums|artists)scraper)$")


def travels(key):
    return key not in NOT and (key in ALSO or key.split(".", 1)[0] in GROUPS)


def ask(method, **params):
    return json.loads(xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}))).get("result")


def live():
    """The profile in use, from Kodi itself, as the file can be behind. Id: (type, value, default)."""
    found = (ask("Settings.GetSettings", level="expert") or {}).get("settings", [])
    return {s["id"]: (s["type"], s["value"], s.get("default")) for s in found if "value" in s}


def of_file(data):
    """Id: the text in guisettings.xml, or None where it's at Kodi's default."""
    try:
        tree = ET.fromstring(data or b"<settings/>")
    except ET.ParseError:
        return {}
    return {s.get("id"): None if s.get("default") == "true" else s.text or "" for s in tree.iter("setting") if s.get("id") and travels(s.get("id"))}


def as_text(value):
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, list):
        return ",".join(as_text(v) for v in value)
    return str(value)


def as_value(kind, text, now):
    """The text from a settings file, as the kind of value Kodi asks for."""
    if kind == "boolean":
        return text == "true"
    if kind == "integer":
        return int(text)
    if kind == "number":
        return float(text)
    if kind == "list":
        parts = [p for p in text.split(",") if p]
        return [int(p) for p in parts] if parts and all(re.match(r"-?\d+$", p) for p in parts) and all(isinstance(n, int) for n in now or []) else parts
    return text


def collect(data, in_use):
    found = of_file(data)
    if in_use:
        for key, (_, value, default) in live().items():
            if travels(key):
                found[key] = None if value == default else as_text(value)
    return json.dumps(found, indent=1, sort_keys=True).encode("utf-8") if found else b""


SECRET = re.compile(r"password|passcode|token|secret|\.pin$|username|devicename|deviceuuid", re.I)


def own(data, in_use):
    """The settings that belong to this one box, for its own backups. Never a password."""
    try:
        tree = ET.fromstring(data or b"<settings/>")
    except ET.ParseError:
        return b"{}"
    found = {s.get("id"): None if s.get("default") == "true" else s.text or "" for s in tree.iter("setting") if s.get("id")}
    if in_use:
        for key, (kind, value, default) in live().items():
            if key in found:
                found[key] = None if value == default else as_text(value)
    return json.dumps({k: v for k, v in found.items() if not travels(k) and not SECRET.search(k)}, indent=1, sort_keys=True).encode("utf-8")


def own_wanted(data):
    try:
        return {k: v for k, v in json.loads(data).items() if not travels(k) and not SECRET.search(k) and (v is None or isinstance(v, str))}
    except ValueError:
        return {}


def wanted(data, have):
    """What a setup holds, checked again here, without a language or other add-on that isn't on this box."""
    try:
        found = json.loads(data)
    except ValueError:
        return {}
    return {k: v for k, v in found.items() if travels(k) and (v is None or isinstance(v, str)) and not (ADDON.match(k) and v and v not in have)}


def without_web(settings, password):
    """Kodi won't run the web server with a login but no password, and the password never travels. So where this box has none, both switches stay as they are.
    Returns the settings, and whether the web server is waiting for a password."""
    waits = settings.get(WEB) == "true" and settings.get(ASKS) != "false" and not password
    return ({k: v for k, v in settings.items() if k not in (WEB, ASKS)} if waits else settings), waits


def password_in(data):
    try:
        return any(s.get("id") == PASSWORD and s.text for s in ET.fromstring(data or b"<settings/>").iter("setting"))
    except ET.ParseError:
        return False


def put_live(settings):
    """The profile in use. Kodi holds these in memory and would write over the file. Returns how many changed."""
    now, count = live(), 0
    for key, text in sorted(settings.items(), key=lambda s: (s[0] == WEB, s[0])):  # the web server last, once its port and name are right
        if key not in now:
            continue
        kind, value, default = now[key]
        try:
            want = default if text is None else as_value(kind, text, value or default)
        except ValueError:
            continue
        if want is None or want == value:
            continue
        if ask("Settings.SetSettingValue", setting=key, value=want):  # Kodi asks on screen first about some of the Control ones
            count += 1
    return count


def put_file(data, settings):
    """Another profile: Kodi reads its file when it's next opened."""
    try:
        tree = ET.fromstring(data or b'<settings version="2"/>')
    except ET.ParseError:
        tree = ET.fromstring(b'<settings version="2"/>')
    have = {s.get("id"): s for s in tree.iter("setting")}
    for key, text in sorted(settings.items()):
        s = have.get(key)
        if text is None:
            if s is not None and s.get("default") != "true":
                tree.remove(s)
            continue
        if s is None:
            s = ET.SubElement(tree, "setting", id=key)
        s.attrib.pop("default", None)
        s.text = text
    return ET.tostring(tree, encoding="utf-8")
