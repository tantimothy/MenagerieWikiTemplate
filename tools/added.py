"""When things were added to the collection.

album.json   "added": "YYYY-MM-DD"   the day the album was added to the collection (inventoried)
slot (card)  "added": "YYYY-MM-DD"   ONLY for a card added on its own after its album was added (e.g. a new card in an empty pocket,
             "added_note": "..."     found from an updated page photo). Cards that came with the album have no `added` of their own.
album.json   "updated": "YYYY-MM-DD"  the most recent update of the album entry (a page re-photographed, cards added or moved);
             "updates": [{date, pages, note}] is the log, oldest first; `updated` must equal the newest log date (or `added` when there is no log).
Activity feed: cards added on one day with the same note are ONE event per album (pages joined); cards moved in from other albums that day are one "moved from ..." event. album.json `updates` entries with the same date and note are one log entry (move_card.py merges them when a batch shares one --note).
Effective date of a card = its own `added` if present, else its album's. Moving a card between pages is not an add event.
"""
import re

import paths

ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def effective(card, album_meta):
    """-> (date or None, added_with_album: bool)"""
    own = card.get("added")
    return (own or (album_meta or {}).get("added")), not own


def annotate(rows, album_meta):
    """Set `added` (effective date) and `added_with_album` on card rows (in memory only; used by the report builders)."""
    for r in rows:
        if r.get("slot_type") == "card" and "added_individually" not in r:
            r["added_individually"] = r.get("added")
            r["added"], r["added_with_album"] = effective(r, album_meta)
    return rows


def events(albums, cards):
    """Chronological activity feed, newest first.
    albums: [{id, title, meta}] (meta = album.json);  cards: rows with album, page, slot and `added_individually` / `added_note`.
    Events: {date, kind: album-added | album-updated | card-added, album, albumTitle, pages, note, cardIds}"""
    out = []
    by_album = {}
    for c in cards:
        if c.get("added_individually"):
            by_album.setdefault(c["album"], []).append(c)
    for a in albums:
        m = a.get("meta") or {}
        if m.get("added"):
            n_own = len(by_album.get(a["id"], []))
            out.append(dict(date=m["added"], kind="album-added", order=0, album=a["id"], albumTitle=a["title"], pages=[], note=m.get("subtitle") or "", cardIds=[], individual=n_own))
        for u in m.get("updates") or []:
            out.append(dict(date=u.get("date"), kind="album-updated", order=1, album=a["id"], albumTitle=a["title"], pages=u.get("pages") or [], note=u.get("note") or "", cardIds=[]))
    for aid, cs in by_album.items():
        title = next((a["title"] for a in albums if a["id"] == aid), aid)
        titles = {a["id"]: a["title"] for a in albums}
        groups = {}
        for c in sorted(cs, key=lambda c: (c["added_individually"], c["page"], c["slot"], paths.stack_n(c))):
            note = c.get("added_note") or ""
            # cards moved in from other albums on one day are ONE event per day (a batch), whatever their pages or origins;
            # other cards with the same note on the same day are one event too
            key = (c["added_individually"], None, "moved") if note.startswith("moved from ") else (c["added_individually"], None, note)
            groups.setdefault(key, []).append(c)
        for (d, page, note), g in groups.items():
            pages = sorted({c["page"] for c in g})
            if note == "moved":
                srcs = {}
                for c in g:
                    m = re.match(r"moved from (album\d+):(\d+):", c.get("added_note") or "")
                    if m:
                        srcs.setdefault(m.group(1), set()).add(int(m.group(2)))
                note = "moved from " + "; ".join(f"{titles.get(a, a)} (p{', p'.join(map(str, sorted(ps)))})" for a, ps in sorted(srcs.items()))
            out.append(dict(date=d, kind="card-added", order=2, album=aid, albumTitle=title, pages=pages, note=note, cardIds=[paths.card_id(c) for c in g]))
    out.sort(key=lambda e: (e["date"] or "", e["order"], e["album"], e["pages"]), reverse=True)
    for e in out:
        e.pop("order", None)
    return out
