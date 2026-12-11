#!/usr/bin/env python3
"""Card text for ENGLISH cards (inventory field `translation`, official=true), so every card page shows its rules text.

  python3 tools/english_text.py [--dry-run] [--only album5]

For every real English card (not fan-made) that has no `translation` yet, the English print is read from TCGdex by the card's
`tcgdex_id` (an `en:` prefix, a trailing "(note)" and surrounding spaces are ignored) and stored in the same structure the
non-English translations use: name_en, attacks [{name, name_en, cost, damage, effect_en}], abilities [{name, name_en, effect_en}],
effect_en (Trainer / Energy rules text), flavor_en (Pokédex text), official=true, basis "tcgdex en text (<id>)" (pokemontcg.io is the fallback for ids TCGdex lacks).
Safety: a card is only filled when TCGdex's HP equals the card's `hp` (Pokémon) or its name matches (Trainer / Energy); anything
else is listed and left alone. Cards TCGdex does not know are listed too: write their `translation` by hand from the photo.
Stacked (behind) cards are included. The page files are rewritten only where something changed.
"""
import glob, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
from fileutil import write_if_changed, dump_page

_cache = {}


def fetch(url, tries=3):
    """JSON from url; None when the server says 404, a short retry loop for the (flaky) network / rate-limit errors."""
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "tcg-inventory"}), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as ex:
            if ex.code == 404:
                return None
        except Exception:
            pass
        time.sleep(1.5 * (i + 1))
    return None


def get(card_id):
    if card_id in _cache:
        return _cache[card_id]
    d = fetch("https://api.tcgdex.net/v2/en/cards/" + urllib.parse.quote(card_id))
    _cache[card_id] = d
    return d


def get_ptcg(card_id):
    """Fallback: the same card from pokemontcg.io, mapped to TCGdex's field names (ids there have no dots in the set and no zero padding)."""
    m = re.match(r"^(.+?)-0*(\w+)$", card_id)
    if not m:
        return None
    c = (fetch("https://api.pokemontcg.io/v2/cards/" + urllib.parse.quote(m.group(1).replace(".", "") + "-" + m.group(2))) or {}).get("data")
    if not c:
        return None
    pokemon = c.get("supertype") == "Pokémon"
    return {"id": "pokemontcg.io " + c["id"], "name": c.get("name"), "category": "Pokemon" if pokemon else c.get("supertype"), "hp": c.get("hp"),
            "attacks": [{"name": a.get("name"), "cost": a.get("cost"), "damage": a.get("damage") or None, "effect": a.get("text") or None} for a in c.get("attacks") or []],
            "abilities": [{"name": a.get("name"), "effect": a.get("text")} for a in c.get("abilities") or []],
            "effect": "\n".join(c.get("rules") or []) or None, "description": c.get("flavorText")}


def is_target(s):
    return (s.get("slot_type") == "card" and not s.get("fan_made") and s.get("set_group") != "Unofficial / fan-made"
            and (s.get("language") or "").startswith("English") and not s.get("translation"))


def clean_id(s):
    t = re.sub(r"\s*\(.*$", "", str(s.get("tcgdex_id") or "").strip())
    m = re.match(r"^en[:/](.+)$", t)
    return (m.group(1) if m else t).strip()


def plain(v):
    return re.sub(r"[^a-z0-9]+", "", str(v or "").lower())


def build(s, d):
    """(translation dict, None) or (None, reason)."""
    if d.get("category") == "Pokemon":
        try:
            if int(re.sub(r"\D", "", str(s.get("hp") or "")) or -1) != int(d.get("hp") or -2):
                return None, f"HP {s.get('hp')} on the card vs {d.get('hp')} on TCGdex"
        except ValueError:
            return None, "HP unreadable"
    else:
        name = re.sub(r"\s*\(.*$", "", str(s.get("subject") or ""))
        if plain(name) != plain(d.get("name")):
            return None, f"name '{name}' vs TCGdex '{d.get('name')}'"
    t = {"name_en": d.get("name"),
         "attacks": [{"name": a.get("name"), "name_en": a.get("name"), "cost": ", ".join(a.get("cost") or []) or None,
                      "damage": (str(a["damage"]) if a.get("damage") is not None else None), "effect_en": a.get("effect")}
                     for a in (d.get("attacks") or [])],
         "abilities": [{"name": a.get("name"), "name_en": a.get("name"), "effect_en": a.get("effect")} for a in (d.get("abilities") or [])],
         "effect_en": d.get("effect") if d.get("category") != "Pokemon" else None,
         "flavor_en": d.get("description") if d.get("category") == "Pokemon" else None,
         "official": True, "basis": (f"tcgdex en text ({d.get('id')})" if not str(d.get("id")).startswith("pokemontcg.io") else f"english print ({d.get('id')})"), "note": None}
    return t, None


def main():
    a = sys.argv[1:]
    if "-h" in a or "--help" in a:
        print(__doc__)
        return
    dry = "--dry-run" in a
    only = a[a.index("--only") + 1] if "--only" in a else None
    filled, skipped, unknown, files = 0, [], [], 0
    for f in sorted(paths.page_files(ROOT)):
        if not re.search(r"page_\d+\.json$", f) or (only and paths.album_of(f) != only):
            continue
        doc = json.load(open(f))
        changed = False
        for s in paths.all_slots(doc):
            if not is_target(s):
                continue
            key = paths.slot_key(paths.album_of(f), s)
            cid = clean_id(s)
            d = (get(cid) or get_ptcg(cid)) if cid else None
            if not d:
                unknown.append(f"{key} {s.get('subject')} (tcgdex_id {s.get('tcgdex_id')!r})")
                continue
            t, why = build(s, d)
            if not t:
                skipped.append(f"{key} {s.get('subject')} ({cid}): {why}")
                continue
            s["translation"] = t
            filled += 1
            changed = True
        if changed and not dry:
            write_if_changed(f, dump_page(doc))
            files += 1
    print(f"{filled} English cards filled{' (dry run)' if dry else f' in {files} page files'}; {len(skipped)} skipped; {len(unknown)} without TCGdex data")
    for x in skipped:
        print("  skipped:", x)
    for x in unknown:
        print("  unknown:", x)


if __name__ == "__main__":
    main()
