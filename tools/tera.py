"""Tera tag lookup: is this card a Tera Pokémon ex (the 'Tera' banner with the Bench damage rule)?

source/tera_cards.json (tools/fetch_tera.py) lists the English prints that carry the tag. A card of the collection counts as Tera when
  1. it is an English print with the same set name and number as a listed card, or
  2. (any language, so Japanese, Korean and Chinese prints of the same card count too) it has the same Pokédex number, HP and attack
     signature (damage and number of energy in each attack) as a listed card.
A Pokémon can have both a Tera and a non-Tera ex, but they differ in HP or attacks, so the signature tells them apart.
"""
import json, os, re
import paths

_CACHE = {}


def _norm(s):
    return re.sub(r"\W", "", str(s or "").lower())


def _num(s):
    m = re.match(r"\s*0*(\d+)", str(s or ""))
    return m.group(1) if m else ""


def _load():
    if "d" not in _CACHE:
        try:
            cards = json.load(open(paths.ref_file("tera_cards.json"), encoding="utf-8"))["cards"]
        except (OSError, ValueError, KeyError):
            cards = []
        by_print = {(_norm(c["set"]), _num(c["number"])) for c in cards}
        by_sig = {(d, c["hp"], tuple(sorted((a[0], a[1]) for a in c["attacks"]))) for c in cards for d in c["dex"]}
        _CACHE["d"] = (by_print, by_sig)
    return _CACHE["d"]


def is_tera(c):
    """c = a page slot (source/albums/albumN/data/page_N.json)."""
    by_print, by_sig = _load()
    if not by_print:
        return False
    if str(c.get("language") or "") == "English" and (_norm(str(c.get("set_name") or "").split("(")[0]), _num(c.get("collector_no"))) in by_print:
        return True
    m = re.search(r"#0*(\d+)", str(c.get("subject") or ""))
    hp = c.get("hp_value") or c.get("hp")
    atts = (c.get("translation") or {}).get("attacks") or []
    if not (m and hp and atts):
        return False
    def cost_len(a):
        k = a.get("cost") or ""
        return len(k) if isinstance(k, list) else len([x for x in re.split(r",\s*", str(k)) if x])
    sig = (int(m.group(1)), int(hp), tuple(sorted((str(a.get("damage") or ""), cost_len(a)) for a in atts)))
    return sig in by_sig
