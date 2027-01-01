#!/usr/bin/env python3
"""Builds the Kodi repository in repo/ from the add-ons in addons/ and repository.quickswitch.kodimods/, and newbox/ from pack/.

  python3 build.py           build it (run after changing an add-on and raising its version)
  python3 build.py --check   only say whether repo/ is up to date and nothing private slipped in

Zips come out the same every time, so building again without a change leaves nothing to commit.
"""
import hashlib, io, os, re, sys, zipfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "repo")
NEWBOX = os.path.join(HERE, "newbox")  # only New Box Starter reads this list. The pack needs the skin, which repo/ doesn't have
REPOSITORY = "repository.quickswitch.kodimods"
INSTALL = os.path.join(HERE, "install")  # GitHub Pages folder Kodi can add as a source (File manager > Add source)
DATE = (2026, 1, 1, 0, 0, 0)
OLDER = 3  # earlier versions of each add-on that stay in repo/, so Kodi's Versions button can go back
# this repository is public: addresses on a home network, logins and tokens must never be in it
PRIVATE = re.compile(rb"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.?\d*\b|(?i:(?:smb|nfs|ftp|sftp|https?)(?::|%3a)(?:/|%2f){2}[^\s\"'<>/@]{1,80}(?::|%3a)[^\s\"'<>/]{1,80}(?:@|%40))|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_"
                     rb"|eyJ[A-Za-z0-9_-]{20,}|(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}|BEGIN [A-Z ]*PRIVATE KEY")


def zipped(folder):
    top, buf = os.path.basename(folder), io.BytesIO()
    names = sorted(os.path.relpath(os.path.join(b, f), folder).replace(os.sep, "/") for b, _, fs in os.walk(folder)
                   for f in fs if "__pycache__" not in b)
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for name in names:
            info = zipfile.ZipInfo(top + "/" + name, DATE)
            info.external_attr = 0o644 << 16
            with open(os.path.join(folder, name), "rb") as f:
                z.writestr(info, f.read())
    return buf.getvalue()


def folder_pictures():
    """The pictures for real folders are in two places, and Kodi Mods has to know every one it ever sent out."""
    top, script = os.path.join(HERE, "addons", "service.quickswitch.kodimods", "resources", "infolders"), os.path.join(HERE, "folder-pictures")
    with open(os.path.join(top, "ours.txt")) as f:
        ours, wrong = f.read().split(), []
    for base, _, names in os.walk(top):
        for name in names:
            rel = os.path.relpath(os.path.join(base, name), top)
            if rel == "ours.txt":
                continue
            with open(os.path.join(top, rel), "rb") as f:
                data = f.read()
            if hashlib.sha256(data).hexdigest() not in ours:
                wrong.append(rel + ": add its sha256 to ours.txt, and keep the old ones")
            other = os.path.join(script, rel)
            if not os.path.isfile(other) or open(other, "rb").read() != data:
                wrong.append(rel + ": not the same as in folder-pictures/")
    return wrong


def older(addon, version):
    """Zips of earlier versions that are already in repo/, newest first."""
    number = lambda v: tuple(int(x) for x in v.split("."))
    found, folder = [], os.path.join(OUT, addon)
    for name in os.listdir(folder) if os.path.isdir(folder) else []:
        m = re.fullmatch(re.escape(addon) + r"-(\d+(?:\.\d+)*)\.zip", name)
        if m and number(m[1]) < number(version):
            found.append((number(m[1]), name))
    return [name for _, name in sorted(found, reverse=True)[:OLDER]]


def build():
    files, listing = {}, ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>', "<addons>"]
    folders = [os.path.join(HERE, "addons", d) for d in os.listdir(os.path.join(HERE, "addons"))] + [os.path.join(HERE, REPOSITORY)]
    for folder in sorted(folders, key=os.path.basename):
        with open(os.path.join(folder, "addon.xml"), encoding="utf-8") as f:
            text = f.read()
        root = ET.fromstring(text.encode("utf-8"))
        if root.get("id") != os.path.basename(folder):
            sys.exit("the folder name must match the add-on id: " + folder)
        name = "{0}/{0}-{1}.zip".format(root.get("id"), root.get("version"))
        files[name] = zipped(folder)
        with open(os.path.join(folder, "icon.png"), "rb") as f:
            files[root.get("id") + "/icon.png"] = f.read()
        listing.append(re.sub(r"^\s*<\?xml[^>]*\?>\s*", "", text).strip())
        for old in older(root.get("id"), root.get("version")):
            with open(os.path.join(OUT, root.get("id"), old), "rb") as f:
                data = files[root.get("id") + "/" + old] = f.read()
            text = zipfile.ZipFile(io.BytesIO(data)).read(root.get("id") + "/addon.xml").decode("utf-8")
            listing.append(re.sub(r"^\s*<\?xml[^>]*\?>\s*", "", text).strip())
    ready = {}
    for addon in os.listdir(OUT) if os.path.isdir(OUT) else []:
        if addon in [os.path.basename(f) for f in folders] or not os.path.isdir(os.path.join(OUT, addon)):
            continue
        for name in os.listdir(os.path.join(OUT, addon)):
            with open(os.path.join(OUT, addon, name), "rb") as f:
                files[addon + "/" + name] = f.read()
            if name.endswith(".zip"):
                ready[addon + "/" + name] = zipfile.ZipFile(os.path.join(OUT, addon, name)).read(addon + "/addon.xml").decode("utf-8")
    listing += [re.sub(r"^\s*<\?xml[^>]*\?>\s*", "", ready[name]).strip() for name in sorted(ready, reverse=True)]
    files["addons.xml"] = ("\n".join(listing) + "\n</addons>\n").encode("utf-8")
    files["addons.xml.md5"] = hashlib.md5(files["addons.xml"]).hexdigest().encode()
    return files


def build_install(repo_files):
    """install/: the current repository zip and a plain listing page, so a Kodi box can add
    https://quickswitchlk.github.io/kodi-mods/install/ as a source and install it from there."""
    with open(os.path.join(HERE, REPOSITORY, "addon.xml"), encoding="utf-8") as f:
        version = ET.fromstring(f.read().encode("utf-8")).get("version")
    name = "{0}-{1}.zip".format(REPOSITORY, version)
    page = ("<!DOCTYPE html>\n<html><head><meta charset=\"utf-8\"><title>Kodi Mods</title></head><body>\n"
            "<h1>Kodi Mods</h1>\n<p>In Kodi: Settings &gt; File manager &gt; Add source, enter this page's address, "
            "then Add-ons &gt; Install from zip file and pick the zip below.</p>\n"
            '<a href="{0}">{0}</a>\n</body></html>\n').format(name)
    return {name: repo_files[REPOSITORY + "/" + name], "index.html": page.encode("utf-8")}


def build_pack():
    """The pack New Box Starter installs, in a list of its own."""
    files, listing = {}, ["<addons>"]
    for name in sorted(os.listdir(os.path.join(HERE, "pack"))):
        folder = os.path.join(HERE, "pack", name)
        with open(os.path.join(folder, "addon.xml"), encoding="utf-8") as f:
            text = f.read()
        root = ET.fromstring(text.encode("utf-8"))
        if root.get("id") != name:
            sys.exit("the folder name must match the add-on id: " + folder)
        files["{0}/{0}-{1}.zip".format(name, root.get("version"))] = zipped(folder)
        with open(os.path.join(folder, "icon.png"), "rb") as f:
            files[name + "/icon.png"] = f.read()
        listing.append(re.sub(r"^\s*<\?xml[^>]*\?>\s*", "", text).strip())
    files["addons.xml"] = ("\n".join(listing) + "\n</addons>\n").encode("utf-8")
    files["addons.xml.md5"] = hashlib.md5(files["addons.xml"]).hexdigest().encode()
    return files


def private():
    found = []
    for base, dirs, names in os.walk(HERE):
        dirs[:] = [d for d in dirs if d != ".git"]
        for name in names:
            path = os.path.join(base, name)
            if name.endswith((".png", ".zip")) or path == os.path.abspath(__file__):
                continue
            with open(path, "rb") as f:
                for m in PRIVATE.finditer(f.read()):
                    found.append(os.path.relpath(path, HERE) + ": " + m[0].decode()[:12] + "...")
    return found


if __name__ == "__main__":
    bad = private()
    if bad:
        sys.exit("Looks private, not for this repository:\n  " + "\n  ".join(bad))
    wrong = folder_pictures()
    if wrong:
        sys.exit("Folder pictures:\n  " + "\n  ".join(wrong))
    built, late = [], []
    repo_files = build()
    for out, files in ((OUT, repo_files), (NEWBOX, build_pack()), (INSTALL, build_install(repo_files))):
        now = {os.path.relpath(os.path.join(b, f), out).replace(os.sep, "/") for b, _, fs in os.walk(out) for f in fs}
        def current(n):
            with open(os.path.join(out, n), "rb") as f:
                return f.read()
        stale = sorted([n for n in files if n not in now or current(n) != files[n]] + [n for n in now if n not in files])
        label = os.path.basename(out) + "/"
        if "--check" in sys.argv:
            late += [label + n for n in stale]
            continue
        for n in stale:
            path = os.path.join(out, n)
            if n not in files:
                os.remove(path)
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(files[n])
        built += [label + n for n in stale]
    if "--check" in sys.argv:
        sys.exit("out of date, run build.py: " + ", ".join(late) if late else 0)
    print("built:", ", ".join(built) or "nothing changed")
