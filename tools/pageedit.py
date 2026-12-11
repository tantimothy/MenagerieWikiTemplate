#!/usr/bin/env python3
"""Small helper for filling a page's slots (used by people/agents identifying cards; builders never import it).

  from pageedit import load, set_card, set_empty, save, groups
  doc = load("album5", 1)                       # source/albums/album5/data/page_1.json as a dict
  set_card(doc, 1, subject="Charizard ex (#0006)", card_name_printed="リザードンex", language="Japanese", collector_no="013/080", ...)
  set_empty(doc, 4)                             # an empty pocket
  add_behind(doc, 6, subject="Litwick (#0607)", ...)   # a card hidden BEHIND the visible card of pocket 6 (stacked; stack_index 2, 3, ...)
  set_card(doc, 6, behind=2, price_market_usd=0.32)     # edit that stacked card later (behind = its stack_index)
  save("album5", 1, doc)

set_card merges the given fields into the slot, marks it slot_type "card", assigns the stable `uid` (once), clears the placeholder
`unclear_reason`, and defaults `confidence` to "medium" unless you pass one. It never touches `images` (use tools/thumbs.py add).
add_behind appends a stacked card to the pocket's `behind_cards` (front to back): it copies page/slot/row/col/photo from the pocket, sets
`stack_index` (2 for the first hidden card), slot_type "card" and a new `uid`, then applies the fields like set_card. The pocket's visible
(front) card must be recorded first. Its images go in with `tools/thumbs.py add <album> <page> <slot> <file> --kind reference --behind N`.
CLI:  python3 tools/pageedit.py groups     list every existing series / set_group string (reuse them exactly for the same set)
"""
import hashlib, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
from fileutil import write_if_changed, dump_page


def _file(aid, page):
    return next(f for f in paths.page_files(paths.ROOT, aid) if json.load(open(f))["page"] == page)


def load(aid, page):
    d = json.load(open(_file(aid, page)))
    d["_aid"] = aid  # transient, removed on save
    return d


def save(aid, page, doc):
    doc = {k: v for k, v in doc.items() if k != "_aid"}
    write_if_changed(_file(aid, page), dump_page(doc))


def _slot(doc, n, behind=None):
    s = paths.find_slot(doc, n, behind or 1)
    if s is None:
        raise KeyError(f"page {doc.get('page')} has no slot {n}" + (f" with a stacked card {behind}" if behind else ""))
    return s


def set_card(doc, n, behind=None, **fields):
    """Fill pocket n (behind=None) or the card stacked behind it with stack_index `behind`."""
    s = _slot(doc, n, behind)
    placeholder = s.get("unclear_reason") == "Not identified yet."
    s.update(fields)
    s["slot_type"] = "card"
    if placeholder and "unclear_reason" not in fields:
        s["unclear_reason"] = None
    if "confidence" not in fields and s.get("confidence") == "low" and placeholder:
        s["confidence"] = "medium"
    if not s.get("uid"):
        aid = doc.get('_aid') or 'album'
        key = f"{aid}:{doc['page']}:{n}" + (f"#{behind}" if behind and behind > 1 else "")
        s["uid"] = "c" + hashlib.sha1(f"{key}:{s.get('subject')}".encode()).hexdigest()[:8]
    return s


def add_behind(doc, n, **fields):
    """Add a card hidden behind the visible card of pocket n (the next stack_index: 2, 3, ...). Returns the new record."""
    front = _slot(doc, n)
    if front.get("slot_type") != "card":
        raise ValueError(f"pocket {n} holds a {front.get('slot_type')}: record the visible (front) card first, then add the ones behind it")
    stack = front.setdefault("behind_cards", [])
    k = 2 + len(stack)
    rec = {key: front.get(key) for key in ("photo", "page", "slot", "row", "col")}
    rec.update(stack_index=k, slot_type="card", confidence="medium", unclear_reason="Not identified yet.", images=[])
    stack.append(rec)
    return set_card(doc, n, behind=k, **fields)


def set_empty(doc, n, notes="Empty sleeve pocket."):
    s = _slot(doc, n)
    s.update(slot_type="empty", subject="Empty pocket", confidence="high", unclear_reason=None, notes=notes)
    return s


def groups():
    seen = {}
    for aid in paths.album_ids():
        for f in paths.page_files(paths.ROOT, aid):
            for s in paths.all_slots(json.load(open(f))):
                if s.get("set_group"):
                    seen.setdefault((s.get("series"), s["set_group"]), set()).add((s.get("set_code"), s.get("release_date")))
    for (series, g), v in sorted(seen.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        print(f"{series} | {g} | {sorted((x for x in v if x[0]), key=str)[:1]}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["groups"]:
        groups()
    else:
        print(__doc__)
