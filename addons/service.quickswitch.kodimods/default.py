# -*- coding: utf-8 -*-
"""Kodi Mods, opened from the add-ons menu or the Check Now button: check straight away and say what happened."""
import xbmc

import mods

if __name__ == "__main__":
    mods.run(xbmc.Monitor(), always_say=True)
