#!/usr/bin/env python3
"""Check menagerie/collection.json against the input contract of the Pocket Menagerie app (APP-FORMAT.md).

  python3 tools/check_app_format.py [path/to/collection.json]      exit 1 on any export violation
  python3 tools/check_app_format.py --decode-only path/to/collection.json  check app loading only

The app decodes with strict Swift types: a missing required key or a wrong JSON type in a strictly-typed field makes the
WHOLE collection fail to load. This script mirrors those rules and separately checks export integrity; run it after any change to tools/export_app.py or the
generated data (lint_data.py --check-builds does too). Stdlib only.

Stacked cards (several cards in one pocket): a hidden card has the id '<album>:<page>:<slot>#<n>' and stackIndex n (int >= 2), the front
card of that pocket must exist in slots[]/cards[], and the id must be listed in its page's `stacks` ([{slot, cardIds}], slot within the page's
pockets, cardIds front to back, all existing). slots[] itself holds only front cards. `python3 tools/selftest_stacks.py` exercises these
rules (and the stacked-card tools) on a temp copy.
"""
import argparse, json, math, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The fatal decoding contract, separate from export checks below. Keep these
# schemas in sync with PocketMenagerie/Model/Models.swift, not with example data.
# A record's required keys cannot be null; optional keys can. A lenient field
# uses the same schema for diagnostics but a mismatch is only a warning.
S, I, N, B, A, O, ANY, LOOSE = "string", "int", "number", "bool", "array", "object", "any", "loose string"

def strings(keys):
    return dict.fromkeys(keys.split(), S)

def array(element):
    return ("array", element)

def mapping(value):
    return ("map", value)

def nullable(value):
    return ("nullable", value)

def record(required=None, optional=None, lenient=None):
    return ("record", required or {}, optional or {}, lenient or {})

def converted(keys):
    return dict.fromkeys(keys.split(), LOOSE)

STRINGS = array(S)
INTS = array(I)
TRANSLATED_ATTACK = record(lenient=converted("name name_en cost damage effect_en"))
TRANSLATED_ABILITY = record(optional=strings("name name_en effect_en"))
TRANSLATION = record(optional={**strings("name_en effect_en flavor_en basis note"),
                               "official": B, "attacks": array(TRANSLATED_ATTACK),
                               "abilities": array(TRANSLATED_ABILITY)})
FAN = record(optional={**strings("creator match identification"), "pages": STRINGS})
IMAGE_ENTRY = record({"path": S}, lenient={**converted("kind role added"), "width": I, "height": I, "sharpness": N})
HIDDEN_DETAIL = record(strings("title text path"))
COUNTERPART = record(strings("name set"), strings("number confidence cardId"))
PAIR_PARTNER = record(strings("name set"), {**strings("confidence"), "slots": INTS})
CARD = record(
    {**strings("id album name"), "page": I, "slot": I},
    {**strings("plainName subject printedName language languageGroup collectorNo setCode setName setGroup series releaseDate pack finishText shortFinish rarity finish type stage maxDamage attacks illustrator illustratorNative trainer regulationMark priceSource priceNotes confidence unclearReason notes resolutionNotes referenceNote tcgdexId photo ref photoPath refPath line"),
     **dict.fromkeys("year hp retreat dex generation".split(), I),
     "price": N, "high": N, **dict.fromkeys("legalStandard legalExpanded fanMade".split(), B),
     "mechanics": STRINGS, "fan": FAN, "translation": TRANSLATION},
    {**strings("legalClass japaneseHalf pocketCopy added addedNote"), "englishPrint": B, "addedWithAlbum": B,
     "imageList": array(IMAGE_ENTRY), "counterpart": COUNTERPART, "pairPartner": PAIR_PARTNER,
     "samePlay": STRINGS, "otherLanguages": STRINGS, "otherLanguageArt": STRINGS,
     "hiddenDetail": HIDDEN_DETAIL, "attackList": array(record(lenient=converted("name printedName damage cost effect text"))),
     "stackIndex": I})
# PageSlot and PageStack have custom fallback decoders. Even a scalar/null
# pocket becomes an empty pocket, and a malformed stack becomes an empty stack.
POCKET = record(optional=strings("type notes image"))
STACK = record(lenient={"slot": I, "cardIds": array(nullable(S))})
PAGE = record({"page": I, "slots": array(("slot",))}, strings("theme notes"),
              {"layout": S, "rows": I, "cols": I, "stacks": array(("stack",))})
ALBUM = record({**strings("id title"), "pages": array(PAGE)}, strings("subtitle cover coverPath"),
               {**strings("added updated"), "updates": array(record(optional={**strings("date note"), "pages": INTS})),
                "theme_by_illustrator": B})
SET = record(optional=strings("about confidence"), lenient={
    **strings("series releaseDate slug symbol summary pair side partnerSide vsPair"),
    "year": I, "cards": I, **dict.fromkeys("codes languages combines englishRelease japaneseRelease basedOn".split(), STRINGS)})
LINE_MEMBER = record({"dex": I, "name": S, "depth": I},
                     lenient={"links": record(optional=strings("bulbapedia pokedex pokemondb"))})
LINE = record({"id": I, "slug": S, "title": S, "generation": I, "members": array(LINE_MEMBER)},
              {"firstDex": I}, {"lore": S})
DECK_ENTRY = record({"qty": I, "name": S},
                    {**strings("section print unitSource notes"), "owned": STRINGS, "buy": I, "unitUSD": N, "subtotal": N})
DECK = record(strings("slug title"), {**strings("description status format author strategy basis"),
              **dict.fromkeys("deckSize owned size buy".split(), I), "energy": STRINGS, "estBuy": N, "cards": array(DECK_ENTRY)})
GLOSSARY_ENTRY = record(strings("key title"), strings("group text"))
GLOSSARY = record(optional={**dict.fromkeys("rarity finish mechanics".split(), array(GLOSSARY_ENTRY)), "generations": mapping(S)})
GALLERY = record(optional={**strings("title credit"), "items": array(record({"path": S}, {"caption": S}))})
ILLUSTRATOR = record(optional={**strings("native nativeLang nativeSource background"), "links": array(record(strings("label url"))), "gallery": GALLERY})
LEGALITY = record(optional={**strings("intro summary otherRegion browseDetail sourceIdLabel"), "classes": mapping(S),
                            "formats": mapping(record(optional=strings("title blurb"))), "regionTitles": mapping(mapping(S)),
                            "regionOrder": STRINGS, "expandedFromYear": I})
PAIR_CARD = record(strings("setA setB faceA faceB"), {"confidence": S, "slots": INTS,
                   **dict.fromkeys("slotRarities slotImagesA slotImagesB".split(), array(nullable(S))),
                   "slotArtists": array(array(nullable(S))), "cardsA": STRINGS, "cardsB": STRINGS})
POSITION = record(lenient={**converted("pokemon"), "row": I, "col": I, "cardIds": STRINGS})
CONNECTING = record({"slug": S}, lenient={**converted("title artist image imageNote"), "rows": I, "cols": I,
                    "summary": STRINGS, "cards": array(POSITION), "sources": array(record(strings("name url")))})
GROUP_MEMBER = record({"dex": I}, lenient={**converted("name note"), "generation": I})
GROUP = record({"name": S}, lenient={"about": LOOSE, "members": array(GROUP_MEMBER)})
ROOT_SCHEMA = record(
    {"albums": array(ALBUM), "cards": array(CARD)},
    {**strings("format generated"), "sets": mapping(SET), "lines": array(LINE),
     "illustrators": mapping(S), "decks": array(DECK), "glossary": GLOSSARY},
    {**strings("currency layout imagesKeyedBy imagesVersion contentHash"), "imageCount": I,
     "images": mapping(record(optional={"bytes": I, "w": I, "h": I})),
     "languages": array(record({"key": S}, strings("title about"))),
     "illustratorInfo": mapping(ILLUSTRATOR), "trainerInfo": mapping(record(optional=strings("native background source"))),
     "duplicates": array(record({"cards": STRINGS}, strings("setGroup number language kind"))),
     "activity": array(record(lenient={**converted("date kind album albumTitle note"), "pages": INTS, "cardIds": STRINGS})),
     "cotd": array(record(lenient=converted("date id text"))),
     "generationNotes": mapping(S), "regionalFormNotes": mapping(S), "labels": mapping(S),
     "seriesInfo": mapping(record(optional={"chronological": B, "about": S})),
     "legality": LEGALITY, "connectingArt": array(CONNECTING), "pokemonGroups": array(GROUP),
     "pairCards": array(PAIR_CARD)})


def kind(v):
    if isinstance(v, bool):
        return B
    if isinstance(v, int):
        return I
    if isinstance(v, float):
        return N
    return {str: S, list: A, dict: O}.get(type(v), "null")


def ok(v, t):
    k = kind(v)
    if t == I:
        # Foundation's Int accepts integral JSON numbers (including 1.0), not
        # booleans, fractional numbers, numeric strings or out-of-range values.
        return k in (I, N) and (k == I or v.is_integer()) and -(2**63) <= v < 2**63
    if t == N:
        try:
            return k in (I, N) and math.isfinite(v)
        except OverflowError:
            return False
    if t == LOOSE:
        return k == S or ok(v, N) or (k == A and all(isinstance(x, str) for x in v))
    return t == ANY or k == t


def at(where, key):
    # Bracket notation for dictionary names; dot notation for fixed field names.
    return f"{where}.{key}" if where else key


def validate(v, schema, where, errors, warnings):
    """Recursively validate a JSON value; non-optional elements reject null."""
    location = where or "root"
    if isinstance(schema, str):
        if not ok(v, schema):
            expected = "int (signed 64-bit integral JSON number)" if schema == I else schema
            errors.append(f"{location}: expected {expected}, found {kind(v)} ({repr(v)[:80]})")
        return
    tag = schema[0]
    if tag == "nullable":
        if v is not None:
            validate(v, schema[1], where, errors, warnings)
    elif tag in ("slot", "stack"):
        if tag == "slot" and isinstance(v, str):
            return
        soft = []
        validate(v, POCKET if tag == "slot" else STACK, where, soft, warnings)
        warnings.extend(f"{problem} (lenient: app uses an empty pocket/stack)" for problem in soft)
    elif tag == "array":
        if not isinstance(v, list):
            errors.append(f"{location}: expected array, found {kind(v)}")
        else:
            for i, x in enumerate(v):
                validate(x, schema[1], f"{where}[{i}]", errors, warnings)
    elif tag in ("map", "record"):
        if not isinstance(v, dict):
            errors.append(f"{location}: expected object, found {kind(v)}")
            return
        if tag == "map":
            for key, x in v.items():
                validate(x, schema[1], f"{where}[{json.dumps(key, ensure_ascii=False)}]", errors, warnings)
            return
        _, required, optional, lenient = schema
        for key, t in required.items():
            path = at(where, key)
            if v.get(key) is None:
                errors.append(f"{path}: required key missing or null")
            else:
                validate(v[key], t, path, errors, warnings)
        for key, t in optional.items():
            if v.get(key) is not None:
                validate(v[key], t, at(where, key), errors, warnings)
        for key, t in lenient.items():
            if v.get(key) is not None:
                soft = []
                validate(v[key], t, at(where, key), soft, warnings)
                warnings.extend(f"{problem} (lenient: app ignores or defaults this value)" for problem in soft)


def check_decoder(doc, warnings=None):
    """Fatal CollectionLoader.decode compatibility only; no export invariants."""
    out = []
    validate(doc, ROOT_SCHEMA, "", out, warnings if warnings is not None else [])
    if isinstance(doc, dict):
        f = doc.get("format")
        if isinstance(f, str) and not f.startswith(("menagerie/", "pokebinder/")):
            out.append(f"format: expected 'menagerie/' or legacy 'pokebinder/' prefix, found {f!r}")
    return out


def items(v):
    """Safe iteration even over malformed optional sections."""
    return v if isinstance(v, list) else []

def objects(v):
    return (x for x in items(v) if isinstance(x, dict))


def rel_path(p, where, out):
    if not isinstance(p, str) or not p or p.startswith("/") or ".." in p.split("/") or "\\" in p:
        out.append(f"{where}: image path must be a relative forward-slash path without '..': {p!r}")


def check(doc, folder=None, warnings=None):
    """Validate decoding plus the stricter, existing generated-export invariants."""
    out = check_decoder(doc, warnings)
    if out:
        return out
    ids = {}
    for i, c in enumerate(doc["cards"]):
        w = f"cards[{i}]"
        for k in ("photoPath", "refPath"):
            if c.get(k):
                rel_path(c[k], f"{w}.{k}", out)
        if c.get("imageList") is not None and not isinstance(c["imageList"], list):
            out.append(f"{w}.imageList: expected array for an export")
        for j, e in enumerate(items(c.get("imageList"))):
            if not isinstance(e, dict) or not isinstance(e.get("path"), str):
                out.append(f"{w}.imageList[{j}]: object with string 'path' required")
            else:
                rel_path(e["path"], f"{w}.imageList[{j}].path", out)
        if c["id"] in ids:
            out.append(f"{w}: duplicate card id {c['id']}")
        ids[c["id"]] = c
        base = f"{c['album']}:{int(c['page'])}:{int(c['slot'])}"
        m = re.fullmatch(re.escape(base) + r"(?:#([0-9]+))?", c["id"])
        if not m:
            out.append(f"{w}: id {c['id']!r} must equal '<album>:<page>:<slot>' (or '<album>:<page>:<slot>#<n>' for a stacked card)")
        elif m.group(1) is not None:
            n = int(m.group(1))
            if n < 2 or not ok(c.get("stackIndex"), I) or c["stackIndex"] != n:
                out.append(f"{w}: stacked card id {c['id']!r} needs n >= 2 and stackIndex == n (found stackIndex {c.get('stackIndex')!r})")
        elif c.get("stackIndex") is not None:
            out.append(f"{w}: stackIndex is only allowed on a stacked card (id '<album>:<page>:<slot>#<n>')")
    listed = set()
    for i, a in enumerate(doc["albums"]):
        w = f"albums[{i}]"
        if a.get("coverPath"):
            rel_path(a["coverPath"], w + ".coverPath", out)
        for j, p in enumerate(a["pages"]):
            pw = f"{w}.pages[{j}]"
            single = isinstance(p.get("layout"), str) and p["layout"].lower() == "single"
            dimensions = []
            for k in ("rows", "cols"):
                v = p.get(k)
                if not single and v is not None and (not ok(v, I) or v < 1):
                    out.append(f"{pw}: '{k}' must be an integer >= 1")
                dimensions.append(int(v) if ok(v, I) and v >= 1 else 3)
            want = 1 if single else dimensions[0] * dimensions[1]
            if len(p["slots"]) != want:
                out.append(f"{pw}: needs {want} slots ({'single' if single else 'rows x cols'}), has {len(p['slots'])}")
            for j_, s in enumerate(p["slots"]):
                sw = f"{pw}.slots[{j_}]"
                if isinstance(s, str):
                    if s not in ids:
                        out.append(f"{sw}: slot refers to unknown card id {s!r}")
                    elif "#" in s:
                        out.append(f"{sw}: slots[] holds only front cards; stacked card {s!r} belongs in stacks")
                elif not isinstance(s, dict):
                    out.append(f"{sw}: a slot must be a card id string or an object {{type, notes}}")
            seen_slots = set()
            if p.get("stacks") is not None and not isinstance(p["stacks"], list):
                out.append(f"{pw}.stacks: expected array for an export")
            for k_, st in enumerate(items(p.get("stacks"))):
                sw = f"{pw}.stacks[{k_}]"
                if not isinstance(st, dict):
                    out.append(f"{sw}: must be an object {{slot, cardIds}}")
                    continue
                sl = st.get("slot")
                if not ok(sl, I) or not 1 <= sl <= want:
                    out.append(f"{sw}: 'slot' must be an int between 1 and {want} (the page's pockets), found {sl!r}")
                    continue
                sl = int(sl)
                if sl in seen_slots:
                    out.append(f"{sw}: slot {sl} is listed twice")
                seen_slots.add(sl)
                cids = st.get("cardIds")
                if not isinstance(cids, list) or not cids or not all(isinstance(x, str) for x in cids):
                    out.append(f"{sw}: 'cardIds' must be a non-empty array of card id strings")
                    continue
                front = f"{a['id']}:{int(p['page'])}:{sl}"
                slots_ = p["slots"]
                if not (len(slots_) >= sl and slots_[sl - 1] == front and front in ids):
                    out.append(f"{sw}: pocket {sl} has stacked cards but its front card {front!r} is not in slots[]/cards[]")
                for x in cids:
                    if not x.startswith(front + "#"):
                        out.append(f"{sw}: card id {x!r} is not a stacked card of {front!r} ('{front}#<n>')")
                    elif x not in ids:
                        out.append(f"{sw}: refers to unknown card id {x!r}")
                    listed.add(x)
                ns = [int(x.rsplit("#", 1)[1]) for x in cids if re.fullmatch(re.escape(front) + r"#[0-9]+", x)]
                if ns != sorted(ns) or len(set(ns)) != len(ns):
                    out.append(f"{sw}: cardIds must be listed front to back (increasing #n) without repeats")
    for cid in ids:
        if "#" in cid and cid not in listed:
            out.append(f"{cid}: stacked card is not listed in its page's stacks")
    if folder:
        for c in doc["cards"]:
            for k in ("photoPath", "refPath"):
                if c.get(k) and not os.path.exists(os.path.join(folder, c[k])):
                    out.append(f"{c['id']}: {k} file not found: {c[k]}")
        for g in objects(doc.get("connectingArt")):
            image = g.get("image")
            if isinstance(image, str) and image and not os.path.exists(os.path.join(folder, image)):
                out.append(f"connectingArt {g.get('slug')}: image file not found: {image}")
        for a in doc["albums"]:
            if a.get("coverPath") and not os.path.exists(os.path.join(folder, a["coverPath"])):
                out.append(f"{a['id']}: cover file not found: {a['coverPath']}")
    return out


def check_hidden(doc, folder):
    """Optional card key `hiddenDetail`: {title, text, path}, all strings, path an existing relative image."""
    out = []
    for c in objects(doc.get("cards")) if isinstance(doc, dict) else ():
        h = c.get("hiddenDetail")
        if h is None:
            continue
        if not isinstance(h, dict) or not all(isinstance(h.get(k), str) and h.get(k) for k in ("title", "text", "path")):
            out.append(f"{c.get('id')}: hiddenDetail must be an object with strings title, text, path")
        else:
            rel_path(h["path"], f"{c.get('id')}.hiddenDetail.path", out)
            if folder and not os.path.exists(os.path.join(folder, h["path"])):
                out.append(f"{c.get('id')}: hiddenDetail file not found: {h['path']}")
    return out


def doc_sync(doc, text):
    """Every key the exporter really writes (root, album, page, card, image entry) must be named in APP-FORMAT.md."""
    if not isinstance(doc, dict):
        return []
    seen = {"root": set(doc), "album": set(), "page": set(), "card": set(), "imageList entry": set()}
    for a in objects(doc.get("albums")):
        seen["album"].update(a)
        for p in objects(a.get("pages")):
            seen["page"].update(p)
    for c in objects(doc.get("cards")):
        seen["card"].update(c)
        for e in items(c.get("imageList")):
            if isinstance(e, dict):
                seen["imageList entry"].update(e)
    return [f"APP-FORMAT.md does not mention {kind} key '{k}' (the exporter writes it): document it there" for kind, ks in seen.items() for k in sorted(ks) if "`" + k + "`" not in text and "`" + k + " " not in text and not re.search(r"`[^`]*\b" + re.escape(k) + r"\b[^`]*`", text)]


def invalid_constant(value):
    raise ValueError(f"not a JSON number: {value}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", default=os.path.join(ROOT, "menagerie", "collection.json"))
    parser.add_argument("--decode-only", action="store_true",
                        help="check app decoding only, without generated-export integrity or documentation checks")
    args = parser.parse_args()
    p = args.path
    try:
        with open(p, encoding="utf8") as f:
            doc = json.load(f, parse_constant=invalid_constant)
    except (OSError, ValueError) as e:
        sys.exit(f"cannot read {p}: {e}")
    warnings = []
    if args.decode_only:
        probs = check_decoder(doc, warnings)
    else:
        folder = os.path.dirname(os.path.abspath(p))
        probs = check(doc, folder, warnings) + check_hidden(doc, folder)
        # The written contract must keep up with the exporter.
        spec = os.path.join(ROOT, "APP-FORMAT.md")
        if os.path.exists(spec):
            with open(spec, encoding="utf8") as f:
                probs += doc_sync(doc, f.read())
        else:
            probs.append("APP-FORMAT.md is missing from the project root")
    for x in probs[:50]:
        print("  -", x)
    for x in warnings[:50]:
        print("  warning:", x)
    if len(probs) > 50 or len(warnings) > 50:
        print("  (showing up to 50 errors and 50 warnings)")
    n_cards = len(items(doc.get("cards"))) if isinstance(doc, dict) else 0
    n_albums = len(items(doc.get("albums"))) if isinstance(doc, dict) else 0
    print(f"app format check: {'OK' if not probs else str(len(probs)) + ' problem(s)'} ({n_cards} cards, {n_albums} albums; {len(warnings)} warnings)")
    sys.exit(1 if probs else 0)


if __name__ == "__main__":
    main()
