# -*- coding: utf-8 -*-
"""Groups UFC library movies into events. No Kodi imports, so it can be tested on its own."""
import re

# checked in this order: "Early Preliminary Fights" also has "Preliminary" in it
PARTS = ((3, re.compile(r"\bearly\b.*\bprelim", re.I)), (2, re.compile(r"\bprelim", re.I)))
EXTRAS = re.compile(r"\b(press conference|weigh[- ]?ins?|highlights?|countdown|embedded)\b", re.I)


def part(movie):
    """1 main card, 2 prelims, 3 early prelims."""
    return next((n for n, rule in PARTS if rule.search(movie["title"])), 1)


def group(movies):
    """List of events, newest first: {"key", "date", "main", "parts"}. Parts run early prelims, prelims, main card.

    Parts belong together when they share a release date and the name before the colon ("UFC 300"). Movies with no
    colon or no date still get a card of their own.
    """
    events = {}
    for m in movies:
        if not re.match(r"ufc\b", m["title"], re.I) or EXTRAS.search(m["title"]):
            continue
        name = m["title"].split(":")[0].strip().lower() if ":" in m["title"] else re.split(r" - ", m["title"])[0].strip().lower()
        date = m.get("premiered") or str(m.get("year") or "")
        events.setdefault((date, name), []).append(m)
    out = []
    for (date, name), parts in events.items():
        parts.sort(key=lambda m: (-part(m), m["title"]))
        out.append({"key": "{}|{}".format(date, name), "date": date, "main": next((m for m in parts if part(m) == 1), parts[-1]), "parts": parts})
    out.sort(key=lambda e: (e["date"], e["key"]), reverse=True)
    return out
