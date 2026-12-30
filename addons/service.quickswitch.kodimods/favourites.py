# -*- coding: utf-8 -*-
"""
Favourites Fix: with Up set to open Options, the skin's search icon opened Options and then Favourites as well. Kodi opened the
second one when the first closed, so Favourites seemed to come up by itself. (Up set to Favourites had the same trouble on the
Options icon.) The file is also changed by the Weather Screen, so this is added to whichever copy is in use.
"""
FILE = "1080i/Includes_Hubs.xml"
START = "[Control.HasFocus({}) + !Skin.String(Home.LeftMenu.Action,Bump)"
FIXES = [(START.format(icon) + "]", START.format(icon) + " + !Skin.String(Home.LeftMenu.Action,{})]".format(other))
         for icon, other in ((308, "Favourites"), (309, "Options"))]
MARK = FIXES[1][1]


def add(data):
    for old, new in FIXES:
        data = data.replace(old.encode("utf-8"), new.encode("utf-8"))
    return data
