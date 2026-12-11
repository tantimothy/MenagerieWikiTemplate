#!/usr/bin/env python3
"""Add game-play facts to every card in source/albums/*/data/page_N.json.

  python3 tools/enrich_stats.py [--refresh]      # default: only fill cards that have no stats_source yet

New card fields (all null when unknown; never guessed):
  regulation_mark   letter printed on the card (G, H, I, J ...), null for pre-2019 cards / fan-made
  legal_standard    true/false  Standard-legal today for THIS print's language edition (as published by TCGdex)
  legal_expanded    true/false  Expanded-legal today
  hp_value          integer HP (Pokémon only)
  stage             Basic | Stage 1 | Stage 2 | ... (Pokémon only)
  retreat_cost      integer
  max_damage        highest printed base damage among the card's attacks (integer; scaling like "50+" or "40x" keeps its base)
  max_damage_text   the printed damage text of that attack ("50+", "40x", "120")
  max_damage_cost   number of Energy needed for that attack
  stats_source      where the values came from: "tcgdex en|ja YYYY-MM-DD", "inferred from sister set", "inferred from release year"

Sources, in order: TCGdex card record (via tcgdex_id) > the same set in another language (Korean/Chinese prints use the
Japanese set's mark/legality) > release year (English/Japanese only: Expanded = BW or later; Standard unknown). Korean, Chinese
and Thai prints with no sister set stay null: those regions have their own formats. Stats are NOT a power ranking —
they are objective card facts and format legality. Legality changes at every rotation: rerun with --refresh after one.
"""
import datetime, glob, json, os, re, sys, urllib.parse, urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
TODAY = datetime.date.today().isoformat()
REFRESH = "--refresh" in sys.argv
FIELDS = ["regulation_mark", "legal_standard", "legal_expanded", "hp_value", "stage", "retreat_cost", "max_damage",
          "max_damage_text", "max_damage_cost", "stats_source"]


def http_json(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "tcg-inventory"}), timeout=25) as r:
            return json.load(r)
    except Exception:
        return None


def parse_id(card):
    t = re.sub(r"\s*\(.*$", "", str(card.get("tcgdex_id") or "").strip())
    if not t:
        return None, None
    lang = "en" if (card.get("language") or "").startswith("English") else "ja"
    m = re.match(r"^(en|ja|ko|zh-tw|zh-cn)[:/](.+)$", t)
    if m:
        lang = m.group(1) if m.group(1) in ("en", "ja") else "ja"
        t = m.group(2)
    return lang, t


def fetch(lang_id):
    lang, cid = lang_id
    d = http_json(f"https://api.tcgdex.net/v2/{lang}/cards/{urllib.parse.quote(cid)}")
    if d is None:
        other = "en" if lang == "ja" else "ja"
        d = http_json(f"https://api.tcgdex.net/v2/{other}/cards/{urllib.parse.quote(cid)}")
        lang = other if d is not None else lang
    return lang_id, (lang, d)


def attack_stats(attacks):
    best = None
    for a in attacks or []:
        m = re.match(r"\s*(\d+)", str(a.get("damage") if a.get("damage") is not None else ""))
        if not m:
            continue
        v = int(m.group(1))
        if best is None or v > best[0]:
            best = (v, str(a.get("damage")), len(a.get("cost") or []))
    return best


STAGE = {"Basic": "Basic", "Stage1": "Stage 1", "Stage2": "Stage 2", "VMAX": "VMAX", "VSTAR": "VSTAR", "MEGA": "Mega", "BREAK": "BREAK", "Restored": "Restored"}


def from_tcgdex(lang, d):
    out = {"regulation_mark": d.get("regulationMark"), "stats_source": f"tcgdex {lang} {TODAY}"}
    lg = d.get("legal") or {}
    out["legal_standard"] = lg.get("standard") if isinstance(lg.get("standard"), bool) else None
    out["legal_expanded"] = lg.get("expanded") if isinstance(lg.get("expanded"), bool) else None
    if d.get("category") == "Pokemon":
        out["hp_value"] = d.get("hp") if isinstance(d.get("hp"), int) else None
        out["stage"] = STAGE.get(d.get("stage"), d.get("stage"))
        out["retreat_cost"] = d.get("retreat") if isinstance(d.get("retreat"), int) else None
        b = attack_stats(d.get("attacks"))
        if b:
            out["max_damage"], out["max_damage_text"], out["max_damage_cost"] = b
    return out


def main():
    pages = {}
    cards = []
    for f in sorted(paths.page_files(ROOT)):
        if not re.search(r"page_\d+\.json$", f):
            continue
        pages[f] = json.load(open(f))
        for s in paths.all_slots(pages[f]):
            if s.get("slot_type") == "card":
                cards.append(s)
    todo = [c for c in cards if not c.get("fan_made") and c.get("set_group") != "Unofficial / fan-made" and (REFRESH or not c.get("stats_source"))]
    ids = {parse_id(c) for c in todo if parse_id(c)[1]}
    print(f"{len(cards)} cards, {len(todo)} to enrich, {len(ids)} TCGdex lookups")
    results = {}
    with ThreadPoolExecutor(8) as ex:
        for lid, (lang, d) in ex.map(fetch, sorted(ids)):
            results[lid] = (lang, d)
    got = missed = 0
    for c in todo:
        lid = parse_id(c)
        r = results.get(lid) if lid[1] else None
        if r and r[1]:
            c.update(from_tcgdex(r[0], r[1]))
            got += 1
        else:
            missed += 1
    # --- fallbacks for cards without a TCGdex record
    by_set = defaultdict(list)           # base set name -> cards that have tcgdex data (with mark/legal)
    for c in cards:
        if str(c.get("stats_source") or "").startswith("tcgdex"):
            by_set[re.sub(r"\s*\((JP|KR|CN|TH|TC|TW)\)$", "", str(c.get("set_group")))].append(c)
    for c in todo:
        if str(c.get("stats_source") or "").startswith("tcgdex") and c.get("_fresh") is not False and (parse_id(c)[1] and results.get(parse_id(c)) and results[parse_id(c)][1]):
            continue
        for k in FIELDS:                       # reset stale inferred values before re-inferring
            if k != "hp_value":
                c[k] = None
        base = re.sub(r"\s*\((JP|KR|CN|TH|TC|TW)\)$", "", str(c.get("set_group")))
        sib = by_set.get(base) or []
        marks = Counter(x["regulation_mark"] for x in sib if x.get("regulation_mark"))
        if marks:
            c["regulation_mark"] = marks.most_common(1)[0][0]
            lg = Counter((x.get("legal_standard"), x.get("legal_expanded")) for x in sib if x.get("regulation_mark") == c["regulation_mark"])
            (c["legal_standard"], c["legal_expanded"]) = lg.most_common(1)[0][0]
            c["stats_source"] = "inferred from sister set"
        elif isinstance(c.get("release_year"), int) and (c.get("language") or "").startswith(("English", "Japanese")):
            c["legal_expanded"] = c["release_year"] >= 2011      # Expanded = Black & White (2011) onwards; Standard unknown
            c["stats_source"] = "inferred from release year"
        # HP is printed on the card and already recorded as text by the inventory pass
        if c.get("hp_value") is None:
            m = re.match(r"\s*(\d+)", str(c.get("hp") or ""))
            if m:
                c["hp_value"] = int(m.group(1))
    # normalise missing keys to null and write only changed files
    from fileutil import write_if_changed, dump_page
    changed = 0
    for f, p in pages.items():
        for s in paths.all_slots(p):
            if s.get("slot_type") == "card":
                for k in FIELDS:
                    s.setdefault(k, None)
        if write_if_changed(f, dump_page(p)):
            changed += 1
    src = Counter(str(c.get("stats_source") or "none").split(" ")[0] + (" " + c["stats_source"].split(" ")[1] if str(c.get("stats_source") or "").startswith("tcgdex") else "")
                  if not str(c.get("stats_source") or "").startswith("inferred") else c["stats_source"] for c in cards)
    print(f"TCGdex records found for {got} cards, no record for {missed}; page files changed: {changed}")
    print("sources:", dict(src))


if __name__ == "__main__":
    main()
