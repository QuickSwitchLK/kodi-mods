# -*- coding: utf-8 -*-
"""
UFC Events.
  plugin://plugin.video.quickswitch.ufcevents/                 one folder per event, newest first
  plugin://plugin.video.quickswitch.ufcevents/?event=<key>     that event's main card, prelims and early prelims
  &limit=<n>                                                   only the newest n events (default 50, 0 for all)
"""
import json
import sys
from urllib.parse import parse_qsl, urlencode

import xbmc
import xbmcgui
import xbmcplugin

from events import group

BASE, HANDLE = sys.argv[0], int(sys.argv[1])
FIELDS = ["title", "sorttitle", "year", "premiered", "plot", "tagline", "rating", "votes", "genre", "studio", "mpaa", "runtime",
          "playcount", "lastplayed", "resume", "art", "file", "dateadded", "set", "setid", "streamdetails"]


def library():
    reply = json.loads(xbmc.executeJSONRPC(json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "VideoLibrary.GetMovies",
        "params": {"properties": FIELDS, "filter": {"field": "title", "operator": "startswith", "value": "UFC"}}})))
    if "error" in reply:
        xbmc.log("[plugin.video.quickswitch.ufcevents] " + str(reply["error"]), xbmc.LOGERROR)
    return reply.get("result", {}).get("movies") or []


def listitem(m, title=None):
    li = xbmcgui.ListItem(title or m["title"], offscreen=True)
    li.setArt(m.get("art") or {})
    tag = li.getVideoInfoTag()
    tag.setTitle(title or m["title"])
    tag.setSortTitle(m.get("sorttitle") or m["title"])
    tag.setYear(int(m.get("year") or 0))
    tag.setPremiered(m.get("premiered") or "")
    tag.setPlot(m.get("plot") or "")
    tag.setTagLine(m.get("tagline") or "")
    tag.setRating(float(m.get("rating") or 0), int(str(m.get("votes") or "0").replace(",", "") or 0))
    tag.setGenres(m.get("genre") or [])
    tag.setStudios(m.get("studio") or [])
    tag.setMpaa(m.get("mpaa") or "")
    return li, tag


def show_events(limit):
    items = []
    for e in group(library())[:limit or None]:
        li, tag = listitem(e["main"])
        watched = sum(1 for p in e["parts"] if p.get("playcount"))
        tag.setPlaycount(1 if watched == len(e["parts"]) else 0)
        tag.setMediaType("set")
        li.setIsFolder(True)
        li.setProperties({"totalmovies": str(len(e["parts"])), "watchedmovies": str(watched),
                          "unwatchedmovies": str(len(e["parts"]) - watched)})
        items.append((BASE + "?" + urlencode({"event": e["key"]}), li, True))
    xbmcplugin.addDirectoryItems(HANDLE, items, len(items))
    xbmcplugin.setContent(HANDLE, "sets")


def show_parts(key):
    items = []
    for m in next((e["parts"] for e in group(library()) if e["key"] == key), []):
        li, tag = listitem(m)
        tag.setMediaType("movie")
        tag.setDbId(m["movieid"])
        tag.setPlaycount(int(m.get("playcount") or 0))
        tag.setDuration(int(m.get("runtime") or 0))
        resume = m.get("resume") or {}
        if resume.get("total"):
            tag.setResumePoint(resume["position"], resume["total"])
        li.setProperty("IsPlayable", "true")
        items.append((m["file"], li, False))
    xbmcplugin.addDirectoryItems(HANDLE, items, len(items))
    xbmcplugin.setContent(HANDLE, "movies")


if __name__ == "__main__":
    params = dict(parse_qsl(sys.argv[2].lstrip("?")))
    if params.get("event"):
        show_parts(params["event"])
    else:
        show_events(int(params["limit"]) if params.get("limit", "").isdigit() else 50)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)
