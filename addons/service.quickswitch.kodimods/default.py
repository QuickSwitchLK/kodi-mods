# -*- coding: utf-8 -*-
"""Kodi Mods, opened from the add-ons menu or a button in its settings.
No argument: check the skin straight away and say what happened. "share", "get", "backup", "goback", "newbox" or "check": Profile Sync. "kids": Kids Collections. "filesources": Sort My File Sources."""
import sys

import xbmc

if sys.argv[1:] == ["letgo"]:  # first, and without the rest of the add-on: a profile switch is about to start
    import letgo
    letgo.run()
elif __name__ == "__main__":
    import mods
    if len(sys.argv) > 1 and sys.argv[1] in ("share", "get", "backup", "goback", "newbox", "check"):
        import mysetup
        mysetup.run(sys.argv[1])
    elif sys.argv[1:] == ["kids"]:
        import kids
        kids.run()
    elif sys.argv[1:] == ["filesources"]:
        import filesources
        filesources.run()
    else:
        mods.run(xbmc.Monitor(), always_say=True)
