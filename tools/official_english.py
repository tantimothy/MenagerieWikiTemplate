#!/usr/bin/env python3
"""Offer OFFICIAL English card text where an English print of the same card exists — but the printed card always wins.

  python3 tools/official_english.py [--dry-run]            # propose: store matches as translation["official_candidate"] only
  python3 tools/official_english.py --list-review <dir>    # write review batches (card translation vs official candidate)
  python3 tools/official_english.py --accept <result.json> ...   # apply reviewers' verdicts

Owner's rule: if the English print words something differently from what the card itself says, follow the CARD. A candidate
becomes the card's translation (official=true) only when a reviewer judged that it says the same thing as the card's own text
for every attack/ability/effect (verdict "same"); on "different" the candidate is discarded and the card keeps its own
faithful translation. Review results: [{"key": "album1:3:6", "verdict": "same"|"different", "difference": "..."}].

For every non-English card whose translation is not yet official, look up English prints of the same Pokémon/Trainer in
TCGdex and accept a print only on a strict match of the printed facts:
  Pokémon: same HP, same number of attacks, and for each attack the same damage and the same number of Energy;
           same number of abilities; and every English print that matches those facts words its attacks/abilities identically
           (otherwise the match is ambiguous and skipped).
  Trainer/Energy: same English name and the same Trainer type, and every English print of that name has identical effect text.
On a match the translation takes the English print's name, attack/ability names and effects (official=true,
basis "english print (<tcgdex id>)"). The translator's flavour text is kept unless the English print has its own.
Nothing is changed when there is no strict match (the machine translation stays, official=false).
"""
import glob, json, os, re, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
from fileutil import write_if_changed, dump_page

DRY = "--dry-run" in sys.argv
_cache = {}


def get(url):
    if url in _cache:
        return _cache[url]
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "tcg-inventory"}), timeout=25) as r:
            d = json.load(r)
    except Exception:
        d = None
    _cache[url] = d
    return d


def en_candidates(name):
    lst = get("https://api.tcgdex.net/v2/en/cards?name=" + urllib.parse.quote(name)) or []
    ids = [c["id"] for c in lst if str(c.get("name", "")).lower() == name.lower()][:60]
    with ThreadPoolExecutor(6) as ex:
        return [d for d in ex.map(lambda i: get("https://api.tcgdex.net/v2/en/cards/" + urllib.parse.quote(i)), ids) if d]


def cost_n(a):
    return len(a.get("cost") or [])


def dmg(a):
    m = re.match(r"\s*(\d+)", str(a.get("damage") if a.get("damage") is not None else ""))
    return int(m.group(1)) if m else None


def same_pokemon(ja, en):
    if ja.get("hp") != en.get("hp"):
        return False
    ja_a, en_a = ja.get("attacks") or [], en.get("attacks") or []
    if len(ja_a) != len(en_a) or len(ja.get("abilities") or []) != len(en.get("abilities") or []):
        return False
    return all(dmg(x) == dmg(y) and cost_n(x) == cost_n(y) for x, y in zip(ja_a, en_a))


def ja_record(s):
    t = re.sub(r"\s*\(.*$", "", str(s.get("tcgdex_id") or "").strip())
    m = re.match(r"^(en|ja|ko|zh-tw|zh-cn)[:/](.+)$", t)
    if m:
        t = m.group(2)
    return get("https://api.tcgdex.net/v2/ja/cards/" + urllib.parse.quote(t)) if t else None


def english_name(s):
    return re.sub(r"\s*[(#\[].*$", "", str(s.get("subject") or "")).strip()


def upgrade(s):
    t = s.get("translation")
    if not isinstance(t, dict) or t.get("official"):
        return None
    ja = ja_record(s)
    if not ja:
        return None
    name = english_name(s)
    cands = en_candidates(name)
    if not cands:
        return None
    if ja.get("category") == "Pokemon":
        hits = [c for c in cands if c.get("category") == "Pokemon" and same_pokemon(ja, c)]
        if not hits:
            return None
        sig = {json.dumps([(a.get("name"), a.get("effect")) for a in (c.get("attacks") or [])] + [(a.get("name"), a.get("effect")) for a in (c.get("abilities") or [])]) for c in hits}
        if len(sig) != 1:          # several English prints share the stats but word the attacks differently -> ambiguous, keep the machine translation
            return None
        en = hits[0]
        new = dict(t)
        new["name_en"] = en.get("name") or t.get("name_en")
        new["attacks"] = [dict(a, name_en=e.get("name"), effect_en=e.get("effect"), damage=(str(e.get("damage")) if e.get("damage") is not None else a.get("damage")))
                          for a, e in zip(t.get("attacks") or [], en.get("attacks") or [])]
        if len(new["attacks"]) != len(en.get("attacks") or []):
            return None
        new["abilities"] = [dict(a, name_en=e.get("name"), effect_en=e.get("effect")) for a, e in zip(t.get("abilities") or [], en.get("abilities") or [])]
        if en.get("description"):
            new["flavor_en"] = en["description"]
        new["official"] = True
        new["basis"] = f"english print (tcgdex {en['id']})"
        new["note"] = "Official English wording copied from the English print with identical HP, attacks and energy costs; the Japanese/Korean/Chinese print's text may differ slightly."
        return new
    # Trainer / Energy
    tr = [c for c in cands if c.get("category") == ja.get("category") and c.get("trainerType") == ja.get("trainerType")]
    effects = {re.sub(r"\s+", " ", str(c.get("effect") or "")).strip() for c in tr}
    if not tr or len(effects) != 1 or not next(iter(effects)):
        return None
    en = tr[0]
    new = dict(t)
    new["name_en"] = en.get("name")
    new["effect_en"] = en.get("effect")
    new["attacks"], new["abilities"] = [], []
    new["official"] = True
    new["basis"] = f"english print (tcgdex {en['id']})"
    new["note"] = "Official English text of the same-named Trainer card (all English prints share this wording); the printed text on this non-English card may differ slightly."
    return new


def main():
    pages = {}
    todo = []
    for f in sorted(paths.page_files(ROOT)):
        if re.search(r"page_\d+\.json$", f):
            pages[f] = json.load(open(f))
            for s in paths.all_slots(pages[f]):
                if s.get("slot_type") == "card" and isinstance(s.get("translation"), dict) and not s["translation"].get("official") and s.get("tcgdex_id"):
                    todo.append(s)
    print(f"{len(todo)} machine-translated cards with TCGdex ids to try")
    done = 0
    for i, s in enumerate(todo, 1):
        new = upgrade(s)
        if new:
            if not DRY:
                s["translation"]["official_candidate"] = {k: new.get(k) for k in ("name_en", "attacks", "abilities", "effect_en", "flavor_en", "basis")}
            done += 1
        if i % 50 == 0:
            print(f"  {i}/{len(todo)} checked, {done} upgraded", flush=True)
    changed = 0
    if not DRY:
        for f, p in pages.items():
            if write_if_changed(f, dump_page(p)):
                changed += 1
    print(f"{done} official English candidates found{' (dry run)' if DRY else ''}; page files changed: {changed}")


def load_pages():
    pg = {}
    for f in sorted(paths.page_files(ROOT)):
        if re.search(r"page_\d+\.json$", f):
            pg[f] = json.load(open(f))
    return pg


def key_of(f, s):
    return paths.slot_key(paths.album_of(f), s)  # album:page:slot, a stacked card album:page:slot#n


def list_review(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    rows = []
    for f, p in load_pages().items():
        for s in paths.all_slots(p):
            t = s.get("translation")
            if s.get("slot_type") == "card" and isinstance(t, dict) and t.get("official_candidate"):
                own = {k: t.get(k) for k in ("name_en", "attacks", "abilities", "effect_en")}
                rows.append({"key": key_of(f, s), "subject": s.get("subject"), "language": s.get("language"),
                             "card_translation": own, "official_english": t["official_candidate"]})
    for i in range(0, len(rows), 55):
        write_if_changed(os.path.join(out_dir, f"review_{i // 55 + 1:02d}.json"), json.dumps(rows[i:i + 55], ensure_ascii=False, indent=1))
    print(f"{len(rows)} candidates written in {(len(rows) + 54) // 55} review batches to {out_dir}")


def accept(paths):
    verdicts = {}
    for path in paths:
        for r in json.load(open(path)):
            verdicts[r["key"]] = r
    pg = load_pages()
    same = diff = 0
    for f, p in pg.items():
        for s in paths.all_slots(p):
            t = s.get("translation")
            if not (s.get("slot_type") == "card" and isinstance(t, dict) and t.get("official_candidate")):
                continue
            v = verdicts.get(key_of(f, s))
            if not v:
                continue
            cand = t.pop("official_candidate")
            if v.get("verdict") == "same":
                t.update({k: cand.get(k) for k in ("name_en", "attacks", "abilities", "effect_en")})
                if cand.get("flavor_en"):
                    t["flavor_en"] = cand["flavor_en"]
                t["official"], t["basis"] = True, cand.get("basis")
                t["note"] = "Official English wording; a reviewer confirmed it says the same as the card's own text (the card's non-English wording may differ slightly in style)."
                same += 1
            else:
                t["note"] = ((t.get("note") or "") + f" An English print exists but words this differently ({v.get('difference') or v.get('reason') or 'different meaning'}); following the card.").strip()
                cor = v.get("corrected")
                if isinstance(cor, dict):          # a reviewer re-read the card itself and supplied a faithful translation
                    for k in ("attacks", "abilities", "effect_en"):
                        if k in cor:
                            t[k] = cor[k]
                    t["basis"] = "photo (card re-read against the English print)"
                t["official"] = False
                diff += 1
    changed = sum(1 for f, p in pg.items() if write_if_changed(f, dump_page(p)))
    print(f"accepted {same} official translations, kept the card's own wording for {diff}; page files changed: {changed}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--list-review" in a:
        list_review(a[a.index("--list-review") + 1])
    elif "--accept" in a:
        accept(a[a.index("--accept") + 1:])
    else:
        main()
