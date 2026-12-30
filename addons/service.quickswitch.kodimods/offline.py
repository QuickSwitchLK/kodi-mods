# -*- coding: utf-8 -*-
"""
Puts files in while Kodi is closed. Kodi keeps its settings, sign-ins and menus in memory and can write its own copy back over a new file, so a
setup is made ready in a folder first, Kodi is closed, everything goes in, and Kodi starts again.

The first half runs on its own, outside Kodi, so nothing in it may need Kodi. If anything goes wrong, every file goes back as it was.
"""
import hashlib
import json
import os
import shutil
import sys
import xml.etree.ElementTree as ET

LIST, READY, RESULT = "list.json", "ready", "result.json"


# --- outside Kodi ---
def with_settings(data, change):
    """guisettings.xml with some settings changed. None is Kodi's own default. Everything else in it stays as it is."""
    try:
        tree = ET.fromstring(data or b'<settings version="2"/>')
    except ET.ParseError:
        tree = ET.fromstring(b'<settings version="2"/>')
    have = {s.get("id"): s for s in tree.findall("setting")}
    for key, text in sorted(change.get("set", {}).items()):
        s = have.get(key)
        if text is None:
            if s is not None and s.get("default") != "true":
                tree.remove(s)
            continue
        if s is None:
            s = ET.SubElement(tree, "setting", id=key)
        s.attrib.pop("default", None)
        s.text = text
    if change.get("level") is not None:  # Basic, Standard, Advanced or Expert
        general = tree.find("general")
        if general is None:
            general = ET.SubElement(tree, "general")
        level = general.find("settinglevel")
        if level is None:
            level = ET.SubElement(general, "settinglevel")
        level.text = str(change["level"])
    return ET.tostring(tree, encoding="utf-8")


def with_flags(data, profiles):
    """profiles.xml with what each profile may do and what its locks cover. The PIN, and whether there is one, are never touched."""
    tree = ET.fromstring(data)
    for p in tree.findall("profile"):
        for flag, value in profiles.get(p.findtext("name") or "", {}).items():
            e = p.find(flag)
            if e is None:
                e = ET.SubElement(p, flag)
            e.text = value
    return ET.tostring(tree, encoding="utf-8")


def get(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except FileNotFoundError:
        return None


def put(path, data):
    """Write beside it, then swap, so a power cut never leaves half a file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".new", path)


def apply(folder):
    if not os.path.exists(os.path.join(folder, READY)):
        return
    os.remove(os.path.join(folder, READY))  # once only, whatever happens
    before, result = {}, {"ok": False, "done": 0, "why": "stopped part way"}
    try:
        with open(os.path.join(folder, LIST), encoding="utf-8") as f:
            wanted = json.load(f)
        home, new = os.path.realpath(wanted["home"]), {}
        for item in wanted["items"]:  # work everything out first, so a bad file changes nothing
            path = os.path.join(home, item["to"])
            if not os.path.realpath(path).startswith(home + os.sep):
                raise ValueError("outside Kodi's folder")
            now = new[path] if path in new else get(path)
            if item["do"] == "write":
                data = get(os.path.join(folder, item["from"]))
                if data is None or hashlib.sha256(data).hexdigest() != item["sum"]:
                    raise ValueError("a file made ready was damaged")
            elif item["do"] == "delete":
                data = None
            elif item["do"] == "settings":
                data = with_settings(now, item)
            elif item["do"] == "flags":
                data = with_flags(now, item["profiles"])
            else:
                raise ValueError("unknown step")
            new[path] = data
        for path, data in new.items():
            old = get(path)
            if old == data:
                continue
            if data is None:
                os.remove(path)
            else:
                put(path, data)
            before[path] = old
            result["done"] += 1
        result.update(ok=True, why="", files=len(new))
    except Exception as e:
        result["why"] = "{}: {}".format(type(e).__name__, e)
        for path, old in before.items():
            try:
                if old is None:
                    if os.path.exists(path):
                        os.remove(path)
                else:
                    put(path, old)
            except OSError as again:
                result["why"] += ", and one couldn't be put back ({})".format(type(again).__name__)
    put(os.path.join(folder, RESULT), json.dumps(result).encode("utf-8"))
    shutil.rmtree(os.path.join(folder, "files"), ignore_errors=True)
    for left in (os.path.join(folder, LIST), DROP_IN):
        try:
            os.remove(left)
        except OSError:
            pass


DROP_IN = os.environ.get("KODI_MODS_DROP_IN", "/run/systemd/system/kodi.service.d/kodi-mods.conf")

if __name__ == "__main__":
    apply(sys.argv[1])
    sys.exit(0)


# --- inside Kodi ---
import subprocess

import xbmc
import xbmcvfs

import mods

FOLDER = os.path.join(xbmcvfs.translatePath("special://masterprofile/addon_data/"), mods.ADDON_ID, "waiting", "")


def possible():
    """LibreELEC and CoreELEC: Kodi is a service that can be told to do something between closing and starting."""
    if not shutil.which("systemctl") or not shutil.which("python3") or os.geteuid() != 0:
        return False
    return subprocess.call(["systemctl", "is-active", "--quiet", "kodi.service"], stderr=subprocess.DEVNULL) == 0


class Plan(object):
    """Everything that's to go in, in order."""
    def __init__(self):
        self.home, self.items, self.data = os.path.realpath(xbmcvfs.translatePath("special://home/")), [], []

    def place(self, path):
        real = os.path.normpath(xbmcvfs.translatePath(path))
        for top in (self.home, os.path.normpath(xbmcvfs.translatePath("special://home/"))):
            if real.startswith(top + os.sep):
                return real[len(top) + 1:]
        raise ValueError("outside Kodi's folder")

    def write(self, path, data):
        self.items.append({"do": "write", "to": self.place(path), "from": "files/{}".format(len(self.data)), "sum": hashlib.sha256(data).hexdigest()})
        self.data.append(data)

    def delete(self, path):
        self.items.append({"do": "delete", "to": self.place(path)})

    def settings(self, path, change, level=None):
        self.items.append({"do": "settings", "to": self.place(path), "set": change, "level": level})

    def flags(self, profiles):
        self.items.append({"do": "flags", "to": self.place("special://masterprofile/profiles.xml"), "profiles": profiles})

    def make_ready(self, say):
        clear()
        for i, data in enumerate(self.data):
            if i % 10 == 0:
                say(56 + 40 * i // len(self.data), "Copying to This Box, {} of {}".format(i + 1, len(self.data)))
            put(FOLDER + "files/{}".format(i), data)
        shutil.copyfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), "offline.py"), FOLDER + "offline.py")
        put(FOLDER + LIST, json.dumps({"home": self.home, "items": self.items}).encode("utf-8"))
        for i, item in enumerate(i for i in self.items if i["do"] == "write"):
            if hashlib.sha256(get(FOLDER + item["from"]) or b"").hexdigest() != item["sum"]:
                raise OSError("a copied file didn't match")

    def go(self):
        """Close Kodi, put it all in, start Kodi. True while Kodi is closing, or False if it couldn't be restarted, with nothing changed."""
        os.makedirs(os.path.dirname(DROP_IN), exist_ok=True)
        with open(DROP_IN, "w") as f:  # in memory only: gone when the box is switched off
            f.write('[Service]\nTimeoutStartSec=180\nExecStartPre=-{} "{}" "{}"\n'.format(shutil.which("python3"), FOLDER + "offline.py", FOLDER))
        put(FOLDER + READY, b"")
        if subprocess.call(["systemctl", "daemon-reload"]) == 0 and subprocess.call(["systemctl", "--no-block", "restart", "kodi.service"]) == 0:
            if xbmc.Monitor().waitForAbort(60):  # only this answer counts: a new Monitor doesn't know that Kodi is closing
                return True
        clear()
        return False


def clear():
    shutil.rmtree(FOLDER, ignore_errors=True)
    try:
        os.remove(DROP_IN)
    except OSError:
        pass


def outcome():
    """After a start: how it went, once. None if there was nothing waiting."""
    if not os.path.isdir(FOLDER):
        return None
    try:
        with open(FOLDER + RESULT, encoding="utf-8") as f:
            found = json.load(f)
    except (OSError, ValueError):
        found = {"ok": False, "done": 0, "why": "Kodi started before it could go in"}
    clear()
    return found
