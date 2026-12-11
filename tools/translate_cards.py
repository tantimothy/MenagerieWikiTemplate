#!/usr/bin/env python3
"""English translations for non-English cards (inventory field `translation`).

  python3 tools/translate_cards.py prepare <out_dir> [--batch 60]   # write batch_NN.json files for translators
  python3 tools/translate_cards.py apply   <results.json> [...]      # merge translated results into data/page_N.json

Workflow (agents or a person translate; this tool only prepares and merges):
  1. `prepare` collects every real non-English card (not fan-made) with no `translation` yet. For cards with a tcgdex_id it
     adds the printed Japanese text from TCGdex (names, attack/ability/trainer text, flavour text); for the rest the
     translator must read the card photo (menagerie/images/<album>/pN_sS_photo.jpg).
  2. A translator writes results (same file name with `_result`): a JSON list of
       {"key": "album2:12:3", "name_en": "...", "attacks": [{"name": "orig", "name_en": "...", "effect_en": "..."}],
        "abilities": [{"name": "orig", "name_en": "...", "effect_en": "..."}], "effect_en": "trainer/energy rules text or null",
        "flavor_en": "Pokédex flavour text or null", "official": true|false, "basis": "tcgdex ja text | photo | English print",
        "note": "optional caveats"}
     `official` is true only when the wording was taken from the official English print of the same card.
  3. `apply` stores it as card["translation"] (plus translation_source). Unknown stays null; nothing is invented.
The lint (tools/lint_data.py) requires a translation on every real non-English card.
"""
import glob, json, os, re, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
from paths import all_slots as _all_slots
import imagepaths
from fileutil import write_if_changed, dump_page


def pages():
    out = {}
    for f in sorted(paths.page_files(ROOT)):
        if re.search(r"page_\d+\.json$", f):
            out[f] = json.load(open(f))
    return out


def is_target(s):
    return (s.get("slot_type") == "card" and not s.get("fan_made") and s.get("set_group") != "Unofficial / fan-made"
            and not (s.get("language") or "").startswith("English"))


def key_of(f, s):
    return paths.slot_key(paths.album_of(f), s)  # album:page:slot, a stacked card album:page:slot#n


def tcgdex_ja(s):
    t = re.sub(r"\s*\(.*$", "", str(s.get("tcgdex_id") or "").strip())
    m = re.match(r"^(en|ja|ko|zh-tw|zh-cn)[:/](.+)$", t)
    if m:
        t = m.group(2)
    if not t:
        return None
    for lang in ("ja", "en"):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"https://api.tcgdex.net/v2/{lang}/cards/{urllib.parse.quote(t)}", headers={"User-Agent": "tcg-inventory"}), timeout=25) as r:
                d = json.load(r)
            return {"lang": lang, "name": d.get("name"), "category": d.get("category"), "hp": d.get("hp"), "stage": d.get("stage"),
                    "evolveFrom": d.get("evolveFrom"), "trainerType": d.get("trainerType"), "energyType": d.get("energyType"),
                    "abilities": d.get("abilities"), "attacks": d.get("attacks"), "effect": d.get("effect"), "description": d.get("description"),
                    "rarity": d.get("rarity")}
        except Exception:
            continue
    return None


def prepare(out_dir, batch):
    os.makedirs(out_dir, exist_ok=True)
    items = []
    for f, p in pages().items():
        for s in _all_slots(p):
            if is_target(s) and not s.get("translation"):
                items.append((f, s))
    print(f"{len(items)} cards need a translation")
    with ThreadPoolExecutor(8) as ex:
        texts = list(ex.map(lambda fs: tcgdex_ja(fs[1]) if fs[1].get("tcgdex_id") else None, items))
    rows = []
    for (f, s), t in zip(items, texts):
        alb = paths.album_of(f)
        rows.append({"key": key_of(f, s), "language": s.get("language"), "subject": s.get("subject"), "printed_name": s.get("card_name_printed"),
                     "set": s.get("set_group"), "collector_no": s.get("collector_no"), "hp": s.get("hp"), "type": s.get("pokemon_type"),
                     "recorded_attacks": s.get("attacks"), "reference_note": s.get("reference_note"),
                     "tcgdex_text": t, "photo": imagepaths.photo(dict(s, album=alb)),
                     "needs_photo": t is None})
    for i in range(0, len(rows), batch):
        write_if_changed(os.path.join(out_dir, f"batch_{i // batch + 1:02d}.json"), json.dumps(rows[i:i + batch], ensure_ascii=False, indent=1))
    print(f"wrote {(len(rows) + batch - 1) // batch} batch files to {out_dir}; {sum(1 for r in rows if r['needs_photo'])} cards have no TCGdex text (translate from the photo)")


def apply(paths):
    pg = pages()
    index = {key_of(f, s): (f, s) for f, p in pg.items() for s in _all_slots(p) if s.get("slot_type") == "card"}
    n = 0
    for path in paths:
        for r in json.load(open(path)):
            hit = index.get(r.get("key"))
            if not hit:
                print("unknown key", r.get("key")); continue
            s = hit[1]
            s["translation"] = {k: r.get(k) for k in ("name_en", "attacks", "abilities", "effect_en", "flavor_en", "official", "basis", "note")}
            n += 1
    changed = 0
    for f, p in pg.items():
        if write_if_changed(f, dump_page(p)):
            changed += 1
    print(f"applied {n} translations; page files changed: {changed}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["prepare"] and len(a) >= 2:
        prepare(a[1], int(a[a.index("--batch") + 1]) if "--batch" in a else 60)
    elif a[:1] == ["apply"] and len(a) >= 2:
        apply(a[1:])
    else:
        print(__doc__)
