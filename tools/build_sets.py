#!/usr/bin/env python3
"""Set pages: one HTML page per set (what the set is about + the cards owned), one page per series (its sets) and a sets index.

  python3 tools/build_sets.py        (also run by build_collection.py; stdlib only)

Reads : source/albums/*/data/page_N.json, sets_info.json (hand/agent-researched descriptions: {set_group: {about, confidence}})
Writes: sets/_overview/pair-cards.html|md (also language-check, visual-themes, problem-images)  the matching cards of each paired set and which the collection holds
        sets/index.html|md     the series (one row each) and, separately, all sets by release year\n        sets/series/<slug>.html|md  one page per series: its sets, by release date
        sets/<slug>.html        one page per set; sets/<slug>.md is written by build_collection.py (same slug, same description)
Descriptions live in sets_info.json (reference data, not inventory). A set without an entry shows "No description yet" and the lint lists it.
"""
import difflib, glob, json, os, re, sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
from fileutil import write_if_changed
import build_pokemon as BP
import marks as MK
import cardfacts as CF
from cardname import label as _label

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = "generated_by: tools/build_sets.py"
INFO = paths.ref_file("sets_info.json", ROOT)
E, money = BP.E, BP.money


FAN_SET, FAN_SERIES = "Unofficial / fan-made", "Unofficial"   # no set/series pages of their own: links go to the fan/ index


def safe(name):
    return re.sub(r"[^A-Za-z0-9]+", "-", str(name)).strip("-").lower()[:60] or "x"


def load_info():
    try:
        return json.load(open(INFO))
    except (OSError, ValueError):
        return {}


def load_pairs(root=ROOT):
    """{set name: dict(partner, side, partner_side, english=[English sets that match it], combines=[halves], japanese=[Japanese sets an English set matches])} from source/set_pairs.json."""
    try:
        d = json.load(open(paths.ref_file("set_pairs.json", root)))
    except (OSError, ValueError):
        return {}
    out = {}
    for a, b, sa, sb in d.get("pairs", []):
        out[a] = dict(partner=b, side=sa, partner_side=sb, key=min(a, b))
        out[b] = dict(partner=a, side=sb, partner_side=sa, key=min(a, b))
    for eng, a, b in d.get("combined", []):
        out.setdefault(eng, {}).update(combines=[a, b], key=min(a, b))
        for h in (a, b):
            out.setdefault(h, dict(partner=None, side=None, partner_side=None, key=min(a, b))).setdefault("english", []).append(eng)
    for eng, *jps in d.get("equivalents", []):  # Japanese sets that are not pair halves but have an English equivalent
        out.setdefault(eng, {}).setdefault("japanese", []).extend(j for j in jps if j not in out.get(eng, {}).get("japanese", []))
        for j in jps:
            e = out.setdefault(j, {}).setdefault("english", [])
            if eng not in e:
                e.append(eng)
    for name, *src in d.get("derived", []):  # Korean / Chinese / Thai ... sets: the Japanese and English sets they came from
        out.setdefault(name, {})["based_on"] = src
    return out


def pair_links(name, pairs, slugs, to_sets=""):
    """Lines for a set page: (html, markdown) pairs naming the other half, the Japanese halves an English set combines and the English release,
    each a link when that set has a page here (slugs = {set name: page slug})."""
    p = pairs.get(name)
    if not p:
        return []

    def link(nm):
        if nm in slugs:
            return f'<a href="{to_sets}{slugs[nm]}.html">{E(nm)}</a>', f"[{nm}]({to_sets}{slugs[nm]}.md)"
        return E(nm) + " (not in the collection)", nm + " (not in the collection)"
    out = []
    if p.get("partner"):
        lh, lm = link(p["partner"])
        pre = (f"{p['side']} half of a pair with " if p.get("side") else "Pair with ")
        suf = ""
        out.append((E(pre) + lh + E(suf), pre + lm + suf))
    if p.get("combines"):
        ls = [link(x) for x in p["combines"]]
        out.append(("Combines the Japanese halves " + " and ".join(x[0] for x in ls), "Combines the Japanese halves " + " and ".join(x[1] for x in ls)))
    if p.get("based_on"):
        ls = [link(x) for x in p["based_on"]]
        out.append(("Based on: " + ", ".join(x[0] for x in ls), "Based on: " + ", ".join(x[1] for x in ls)))
    if p.get("japanese"):
        ls = [link(x) for x in p["japanese"]]
        out.append(("Japanese release: " + ", ".join(x[0] for x in ls), "Japanese release: " + ", ".join(x[1] for x in ls)))
    if p.get("english"):
        ls = [link(x) for x in p["english"]]
        out.append(("English release: " + ", ".join(x[0] for x in ls), "English release: " + ", ".join(x[1] for x in ls)))
    return out


def slot_language_ok(c):
    """True when the card is a print of the set's own release language (Japanese for a '(JP)' set group, English for any other), so its collector number is the set's."""
    lang = c.get("language") or ("Japanese" if str(c.get("set_group") or "").endswith("(JP)") else "English")
    return lang == ("Japanese" if str(c.get("set_group") or "").endswith("(JP)") else "English")


_COUNTERPARTS = {}


def counterpart(c, root=ROOT):
    """The card at the same slot in the other half of a paired set: dict(name, set, number, confidence), or None.
    Uses source/set_counterparts.json (only slots a source confirmed; other numbers are not counterparts)."""
    if root not in _COUNTERPARTS:
        m = {}
        try:
            for a, b, conf, slots in json.load(open(paths.ref_file("set_counterparts.json", root))).get("pairs", []):
                for n, na, nb, *_ in slots:
                    m[(a, n)] = dict(name=nb, set=b, confidence=conf)
                    m[(b, n)] = dict(name=na, set=a, confidence=conf)
        except (OSError, ValueError):
            pass
        _COUNTERPARTS[root] = m
    if not slot_language_ok(c):  # slot numbers belong to the set's own printing (Japanese for a (JP) set, English for an English set); other languages number differently (e.g. Simplified Chinese csv7C 197/204)
        return None
    mm = re.match(r"\s*0*(\d+)\s*/", str(c.get("collector_no") or ""))
    hit = _COUNTERPARTS[root].get((c.get("set_group") or "", int(mm.group(1)))) if mm else None
    return dict(hit, number=str(c.get("collector_no"))) if hit else None


_HALVES = {}


def japanese_half(c, root=ROOT):
    """For a Pokémon card of an English set that combines two Japanese halves: (set name of the half the Pokémon is only in, [both halves]),
    (None, [both halves]) when the Pokémon is in neither (or in both), or None when the set is not such a set / the card is no Pokémon / no data.
    Uses source/set_pairs.json ('combined') and source/set_halves.json (Pokédex numbers per half)."""
    if root not in _HALVES:
        try:
            comb = {e: [a, b] for e, a, b in json.load(open(paths.ref_file("set_pairs.json", root))).get("combined", [])}
            halves = {k: set(v) for k, v in json.load(open(paths.ref_file("set_halves.json", root))).get("halves", {}).items()}
        except (OSError, ValueError):
            comb, halves = {}, {}
        _HALVES[root] = (comb, halves)
    comb, halves = _HALVES[root]
    pair = comb.get(c.get("set_group") or "")
    m = re.search(r"#0*(\d+)\)", str(c.get("subject") or ""))
    if not pair or not m or not all(h in halves for h in pair):
        return None
    dex = int(m.group(1))
    inn = [h for h in pair if dex in halves[h]]
    return (inn[0] if len(inn) == 1 else None), pair


def pair_card_groups(cards, root=ROOT):
    """[(set A, set B, confidence, face A, face B, slot numbers, owned cards of A, owned cards of B)] for each face-card pair in source/set_counterparts.json:
    the cards the collection holds of those two Pokémon/Trainers in the two halves, in any print."""
    try:
        d = json.load(open(paths.ref_file("set_counterparts.json", root))).get("pairs", [])
    except (OSError, ValueError):
        return []
    plain = lambda c: re.sub(r"\s*\(.*$", "", str(c.get("subject") or "")).strip()
    out = []
    for a, b, conf, slots in d:
        seen = []
        for n, na, nb, *rest in slots:
            if (na, nb) not in [(x[0], x[1]) for x in seen]:
                seen.append([na, nb, [], {}])
            x_ = [x for x in seen if (x[0], x[1]) == (na, nb)][0]
            x_[2].append(n)
            x_[3][n] = dict(rarity=rest[0] if rest else None, artists=tuple(rest[1:3]) if len(rest) >= 3 else None)
        for na, nb, nums, rar in seen:
            ca = [c for c in cards if c.get("set_group") == a and plain(c) == na]
            cb = [c for c in cards if c.get("set_group") == b and plain(c) == nb]
            out.append((a, b, conf, na, nb, nums, ca, cb, rar))
    return out


_PARTNERS = {}


def pair_partner(c, root=ROOT):
    """For a card that is a matching card of a paired set (any print, any language): dict(name, set, slots, confidence, owned=[the collection's cards of the partner matching card in the other half]), else None.
    Uses source/set_counterparts.json; the card must be in the set group of one half and have that half's matching card name."""
    if root not in _PARTNERS:
        m = {}
        allc = [x for x in load_all(root) if x.get("slot_type") == "card"]
        for a, b, conf, na, nb, nums, ca, cb, rar in pair_card_groups(allc, root):
            m[(a, na)] = dict(name=nb, set=b, slots=nums, confidence=conf, owned=cb, rarities=rar)
            m[(b, nb)] = dict(name=na, set=a, slots=nums, confidence=conf, owned=ca, rarities=rar)
        _PARTNERS[root] = m
    return _PARTNERS[root].get((c.get("set_group") or "", re.sub(r"\s*\(.*$", "", str(c.get("subject") or "")).strip()))


_PRINTS = {}


# set groups where same set + name + HP does not mean the same card (e.g. the 30th Celebration (CN) Pikachu cards): same card for play = same collector number
COLLECTOR_NO_SETS = {"30th Celebration (CN)"}


def same_prints(c, root=ROOT):
    """(same_play, same_art): the collection's other cards that are the same card for play (same set group and card name, any print) and, of those,
    the ones with the same artwork (same illustrator, so the same illustration printed again, e.g. a Secret Rare of a Double Rare). Excludes c itself."""
    if root not in _PRINTS:
        m = defaultdict(list)
        for x in load_all(root):
            if x.get("slot_type") == "card" and not x.get("fan_made"):
                m[(x.get("set_group") or "", re.sub(r"\s*\(.*$", "", str(x.get("subject") or "")).strip())].append(x)
        _PRINTS[root] = m
    key = (c.get("set_group") or "", re.sub(r"\s*\(.*$", "", str(c.get("subject") or "")).strip())
    if not key[1] or c.get("fan_made"):
        return [], []
    me = paths.card_id(c)
    def _atk(x):
        return [a.get("name") or "" for a in ((x.get("translation") or {}).get("attacks") or [])]

    def same_text(x):
        # same name and HP; the attacks must also agree: the same number of attacks and, within one language, the same printed attack names
        # (English wording of a translation varies per print, so attack names are not compared across languages). A set can hold several different
        # cards of one name and one HP, e.g. the 30th Celebration (CN) Pikachu cards.
        if x.get("hp_value") != c.get("hp_value"):
            return False
        if key[0] in COLLECTOR_NO_SETS:  # a set of many different cards of one name (every card here is told apart by its collector number)
            return str(x.get("collector_no") or "").strip() == str(c.get("collector_no") or "").strip()
        ax, ac = _atk(x), _atk(c)
        if not ax or not ac:
            return True
        if len(ax) != len(ac):
            return False
        if x.get("language") != c.get("language"):
            return True
        script = lambda names: "ja" if re.search(r"[\u3040-\u30ff]", "".join(names)) else "ko" if re.search(r"[\uac00-\ud7a3]", "".join(names)) else "other"
        # the names are compared only when both prints are transcribed in the same script (some prints carry the Japanese names, others the local ones)
        return sorted(ax) == sorted(ac) if script(ax) == script(ac) else True
    play = [x for x in _PRINTS[root].get(key, []) if paths.card_id(x) != me and same_text(x)]
    ill = c.get("illustrator")
    return play, [x for x in play if ill and x.get("illustrator") == ill]


_OTHER_LANG = {}


def _attack_segments(x):
    """The printed attacks of a card as a list of strings (abilities left out): the `attacks` field may be a string (separated by ; or ,) or a list."""
    a = x.get("attacks")
    if isinstance(a, list):
        parts = [str(p) for p in a]
    else:
        parts, depth, cur = [], 0, ""
        for ch in str(a or ""):
            depth += (ch in "(\uff08[") - (ch in ")\uff09]")
            if ch in ";,\uff1b" and depth <= 0:
                parts.append(cur)
                cur = ""
            else:
                cur += ch
        parts.append(cur)
    return [p.strip() for p in parts if p.strip() and not re.search(r"ability|\u7279\u6027|\ud2b9\uc131", p, re.I)]


def _damage(seg):
    seg = re.sub(r"\s+-\s.*$", "", re.sub(r"\s*\[[^\]]*\]\s*$", "", seg)).strip()
    m = re.search(r"([0-9]+[+\u00d7x\uff0b]?)\s*\)?$", seg)
    return m.group(1).replace("\uff0b", "+").replace("x", "\u00d7") if m else ""


def _facts(x):
    """(plain English name, HP, attack count, sorted printed damages, sorted energy-cost counts or None) of a card, for matching prints across languages."""
    segs = _attack_segments(x) if x.get("hp_value") else []  # Trainers and Energy have no attacks (their `attacks` field may hold rules text)
    dmg = sorted(_damage(t) for t in segs)
    ta = [a for a in ((x.get("translation") or {}).get("attacks") or [])]
    costs = None
    if ta and len(ta) == len(segs) and all(a.get("cost") is not None for a in ta):
        costs = sorted(len(a["cost"]) if isinstance(a["cost"], list) else len([p for p in str(a["cost"]).split(",") if p.strip()]) for a in ta)
    return re.sub(r"\s*\(.*$", "", str(x.get("subject") or "")).strip(), x.get("hp_value"), len(segs), dmg, costs


def _lang_pool(root):
    if root not in _OTHER_LANG:
        m = defaultdict(list)
        for x in load_all(root):
            if x.get("slot_type") == "card" and not x.get("fan_made"):
                m[_facts(x)[0]].append(x)
        _OTHER_LANG[root] = m
    return _OTHER_LANG[root]


def _norm_text(t):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9+\u00d7x ]", " ", (t or "").lower().replace("\u2019", "'"))).strip()


def _text_items(x):
    """(kind, normalised English name, normalised English effect) of each attack and ability, from the card's stored translation."""
    t = x.get("translation") or {}
    return [("atk", _norm_text(a.get("name_en")), _norm_text(a.get("effect_en"))) for a in (t.get("attacks") or [])] + \
           [("abl", _norm_text(a.get("name_en")), _norm_text(a.get("effect_en"))) for a in (t.get("abilities") or [])]


def _item_sim(a, b):
    if a[1] and a[1] == b[1]:
        return 1.0
    if a[2] and b[2]:
        ta, tb = set(a[2].split()), set(b[2].split())
        return max(difflib.SequenceMatcher(None, a[2], b[2]).ratio(), len(ta & tb) / max(1, len(ta | tb)))
    if not a[2] and not b[2]:  # plain attacks (no effect text): only the translated names can differ ("Jet Head" / "Jet Headbutt"); damage and cost already agree
        if a[1] and b[1] and (a[1] in b[1] or b[1] in a[1]):
            return 0.9
        return max(0.5, difflib.SequenceMatcher(None, a[1], b[1]).ratio())
    return 0.1  # one side has an effect and the other none: only a possible match


def text_similarity(c, x):
    """0..1: how alike the English game text (attack/ability names and effects) of two cards is; the lowest score of the paired-up attacks and abilities."""
    ia, ib, out = _text_items(c), _text_items(x), []
    for k in ("atk", "abl"):
        la, lb = [t for t in ia if t[0] == k], [t for t in ib if t[0] == k]
        if len(la) != len(lb):
            return 0.0
        used = set()
        for t in la:
            sc, j = max(((_item_sim(t, u), j) for j, u in enumerate(lb) if j not in used), default=(1.0, None))
            if j is not None:
                used.add(j)
            out.append(sc)
    return min(out) if out else 1.0


def _pair_key(c):
    return f"{c.get('set_group') or ''}|{c.get('collector_no') or ''}"


_OVERRIDES = {}


def match_verdict(c, x, root=ROOT):
    """("same"|"different"|"check", score, overridden): the owner's decision in source/language_match_overrides.json wins; otherwise the text similarity:
    >= 0.85 same, <= 0.45 different, in between needs checking."""
    if root not in _OVERRIDES:
        try:
            d = json.load(open(paths.ref_file("language_match_overrides.json", root))).get("pairs", [])
        except OSError:
            d = []
        _OVERRIDES[root] = {frozenset((a, b)): v for a, b, v, *_ in d}
    sc = text_similarity(c, x)
    ov = _OVERRIDES[root].get(frozenset((_pair_key(c), _pair_key(x))))
    if ov:
        return ov, sc, True
    return ("same" if sc >= 0.85 else "different" if sc <= 0.45 else "check"), sc, False


def _lang_candidates(c, root):
    """Cards of another language and set group with the same English name, HP, number of attacks, printed damages (and energy costs when both are recorded)."""
    name, hp, n, dmg, costs = _facts(c)
    if not name or c.get("fan_made"):
        return []
    me, lang = paths.card_id(c), CF.norm_lang(c.get("language"))
    out = []
    for x in _lang_pool(root).get(name, []):
        if paths.card_id(x) == me or CF.norm_lang(x.get("language")) == lang or x.get("hp_value") != hp:
            continue
        _n, _h, nx, dx, cx = _facts(x)
        if nx == n and dx == dmg and (costs is None or cx is None or cx == costs):
            out.append(x)
    return out


def _same_game_other_language(c, root, art):
    """Candidates whose game text is judged the same (match_verdict) and, by illustrator: art = "same" (the same card in another language), "different"
    (the same game card with another illustration; both illustrators recorded) or "unknown" (an illustrator is not recorded)."""
    ill = c.get("illustrator")
    out = []
    for x in _lang_candidates(c, root):
        if match_verdict(c, x, root)[0] != "same":
            continue
        ix = x.get("illustrator")
        if ("unknown" if not ill or not ix else "same" if ill == ix else "different") == art:
            out.append(x)
    return out


def other_language_prints(c, root=ROOT):
    """The collection's cards that are the same card in another language: same English name, HP, attacks and illustrator, another language and set group.
    Strict: a card without an illustrator has no match."""
    return _same_game_other_language(c, root, "same")


def other_language_art_prints(c, root=ROOT):
    """The collection's cards that are the same game card in another language but with another illustration (both illustrators recorded and different)."""
    return _same_game_other_language(c, root, "different")


def other_language_unknown_prints(c, root=ROOT):
    """Same game card in another language where the illustrator is missing on at least one side, so same or different art cannot be told."""
    return _same_game_other_language(c, root, "unknown")


def load_all(root=ROOT):
    out = []
    for f in sorted(paths.page_files(root)):
        if not re.search(r"page_\d+\.json$", f):
            continue
        album = paths.album_of(f)
        try:
            title = json.load(open(paths.meta_path(album, root))).get("title") or album
        except OSError:
            title = album
        for s in paths.all_slots(json.load(open(f))):
            if s.get("slot_type") == "card":
                out.append(dict(s, album=album, album_title=title))
    return out


def set_name_of(c):
    """Set key for grouping: a fan-made card shares FAN_SET, except a copy of a Pocket card, which is listed in its Pocket set; use set_display_of for the set to show."""
    return FAN_SET if paths.is_fan(c) and not paths.is_pocket_copy(c) else (c.get("set_group") or c.get("set_name") or "Unknown set")


def set_display_of(c):
    """The set to show for a card: for a fan-made card the set it copies or the fan's own set (may be empty)."""
    return c.get("set_group") or c.get("set_name") or ("" if paths.is_fan(c) else "Unknown set")


def total(cs):
    return sum(c["price_market_usd"] for c in cs if isinstance(c.get("price_market_usd"), (int, float)))


def about_of(info, name):
    return (info.get(name) or {}).get("about") or ""


def collector_key(c):
    """Sort key for a card's collector number: plain numbers first (numerically), then prefixed ones such as TG01 (by prefix, then number); cards with no number last. Ties keep binder order."""
    m = re.match(r"\s*([A-Za-z]*)\s*0*(\d+)", str(c.get("collector_no") or ""))
    k = (0, "", int(m.group(2))) if m and not m.group(1) else (1, m.group(1).upper(), int(m.group(2))) if m else (2, "", 0)
    return k + (c["album"], c["page"], c["slot"])


OVERVIEW = "_overview"  # sets/_overview/: the pages about the whole collection (paired sets, language matches, visual themes, problem images), kept apart from the one-page-per-set files
_OVERVIEW_PAGES = {"pair-cards", "language-check", "visual-themes", "problem-images"}


def _rebase(text, depth_changes=True):
    """Re-point the relative links of a page written for sets/ so that it works from sets/_overview/: '../x' becomes '../../x', 'x' (a page of sets/) becomes '../x';
    links to the sibling pages of _overview stay as they are."""
    def fix(t):
        if re.match(r"(https?:|#|/|mailto:|data:)", t):
            return t
        if t.startswith("../"):
            return "../" + t
        if re.sub(r"\.(html|md)(#.*)?$", "", t) in _OVERVIEW_PAGES:
            return t
        return "../" + t
    text = re.sub(r'((?:href|src)=")([^"]+)(")', lambda m: m.group(1) + fix(m.group(2)) + m.group(3), text)
    return re.sub(r"(\]\()([^)\s]+)(\))", lambda m: m.group(1) + fix(m.group(2)) + m.group(3), text)


def write_overview(base, name, html, md):
    """Write sets/_overview/<name>.html and .md (links rebased); returns the normalised html path."""
    d = os.path.join(base, OVERVIEW)
    os.makedirs(d, exist_ok=True)
    write_if_changed(os.path.join(d, name + ".html"), _rebase(html))
    write_if_changed(os.path.join(d, name + ".md"), _rebase(md))
    for ext in (".html", ".md"):  # the old place
        old = os.path.join(base, name + ext)
        if os.path.exists(old):
            os.remove(old)
    return os.path.normpath(os.path.join(d, name + ".html"))


def _text_lines(x):
    t = x.get("translation") or {}
    out = []
    for a in t.get("abilities") or []:
        out.append(f"Ability {a.get('name_en') or a.get('name') or ''}: {a.get('effect_en') or ''}".strip())
    for a in t.get("attacks") or []:
        cost = a.get("cost")
        cost = ", ".join(cost) if isinstance(cost, list) else (cost or "")
        out.append(f"{a.get('name_en') or a.get('name') or ''} [{cost}] {a.get('damage') or ''}: {a.get('effect_en') or ''}".strip())
    return out or ["(no attacks or abilities recorded)"]


def build_language_check(base, root=ROOT):
    """sets/language-check.html|md: every candidate pair of the same game card in two languages with the verdict on its game text, for the owner to check."""
    E = lambda t: (str(t or "")).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    cards = [c for c in load_all(root) if c.get("slot_type") == "card" and not c.get("fan_made")]
    pairs, seen = [], set()
    for c in cards:
        for x in _lang_candidates(c, root):
            k = tuple(sorted((paths.card_id(c), paths.card_id(x))))
            if k in seen:
                continue
            seen.add(k)
            a, b = (c, x) if paths.card_id(c) < paths.card_id(x) else (x, c)
            v, sc, ov = match_verdict(a, b, root)
            ia, ib = a.get("illustrator"), b.get("illustrator")
            art = "illustrator not recorded" if not ia or not ib else "same illustrator" if ia == ib else "different illustrators"
            pairs.append((v, sc, ov, art, a, b))
    try:  # artwork similarity of the two images (illustration crop only, so text and language do not matter); information only, it never changes a verdict
        import artsim
        ims = {paths.card_id(c): BP.img(c, root) for p in pairs for c in (p[4], p[5])}
        vecs = artsim.vectors([i for i in ims.values() if i])
        for n, (v, sc, ov, art, a, b) in enumerate(pairs):
            ia, ib = ims.get(paths.card_id(a)), ims.get(paths.card_id(b))
            asc = artsim.score(ia, ib, vecs) if ia and ib else None
            if asc is not None:
                word = "same artwork" if asc >= 0.8 else "different artwork" if asc < 0.5 else "similar artwork"
                pairs[n] = (v, sc, ov, f"{art}; {word} (image similarity {asc:.2f})", a, b)
    except Exception as ex:  # no swiftc / not macOS: the table simply has no art scores
        print(f"language check: art scores skipped ({ex})")
    order = {"check": 0, "different": 1, "same": 2}
    pairs.sort(key=lambda p: (order[p[0]], _facts(p[4])[0].lower(), paths.card_id(p[4]), paths.card_id(p[5])))
    noill = [c for c in cards if not c.get("illustrator")]
    titles = {"check": "Needs checking", "different": "Judged different (not linked)", "same": "Judged the same (linked)"}
    counts = {k: sum(1 for p in pairs if p[0] == k) for k in order}

    def cell_h(c):
        im = BP.img(c, root)
        return ((f'<img src="../{E(im)}" width="90" alt=""><br>' if im else "") + f'<a href="../albums/{c["album"]}/inventory/index.html#{paths.anchor(c)}">{E(c.get("collector_no") or "")}</a> {E(BP.short_finish(c))}<br>'
                f'<small>{E(c.get("set_group"))} · {E(BP.lang_tag(c) or "English")} · HP {E(c.get("hp_value"))}<br>illus. {E(c.get("illustrator") or "not recorded")}<br>' + "<br>".join(E(t) for t in _text_lines(c)) + "</small>")

    def cell_m(c):
        im = BP.img(c, root)
        return ((f"![\\|90](../{im})<br>" if im else "") + f'[{c.get("collector_no") or ""} {BP.short_finish(c)}](../{BP.card_note(c)})<br>{c.get("set_group")} · {BP.lang_tag(c) or "English"} · HP {c.get("hp_value")}<br>illus. {c.get("illustrator") or "not recorded"}<br>'
                + "<br>".join(t.replace("|", "\\|") for t in _text_lines(c)))

    intro = ("Candidate pairs: cards in two languages with the same Pokémon name, HP, number of attacks and printed damages. The game text (attack and ability names and effects, in English) "
             "is compared and each pair gets a verdict: 'same' (very similar text), 'different' (clearly different text) or 'check' (in between: please look). Only 'same' pairs are linked on the card pages "
             "('Same card in other languages' when the illustrator is the same, 'Same game card, different art' when it is not). To settle a pair, tell Claude which are really the same or different; "
             "the decisions are kept in source/language_match_overrides.json and win over the automatic verdict. The artwork similarity (the illustrations of the two images compared on their own, so text and language do not matter) "
             "is shown for information only: two cards can play the same with different art. Cards without a recorded illustrator are listed at the end.")
    H = ["<h1>Language matches to check</h1>", f"<p>{E(intro)}</p>", "<p>" + " · ".join(f'<a href="#{k}">{titles[k]} ({counts[k]})</a>' for k in order) + " · <a href=\"#noill\">No illustrator</a></p>"]
    M = ["---", MARK, "title: Language matches to check", "tags: [pokemon-tcg, index]", "---", "# Language matches to check", "", intro, "", "[All sets](index.md) \u00b7 [Collection](../index.md) \u00b7 [HTML view](language-check.html)", ""]
    for k in order:
        H += [f'<h2 id="{k}">{titles[k]} ({counts[k]} pairs)</h2>', "<table><tr><th>Pokémon</th><th>Card 1</th><th>Card 2</th><th>Verdict</th></tr>"]
        M += [f"## {titles[k]} ({counts[k]} pairs)", "", "| Pokémon | Card 1 | Card 2 | Verdict |", "|---|---|---|---|"]
        for v, sc, ov, art, a, b in [p for p in pairs if p[0] == k]:
            vt = f"{v}{' (owner)' if ov else ''}, text similarity {sc:.2f}; {art}"
            H.append(f"<tr><td>{E(_facts(a)[0])}</td><td>{cell_h(a)}</td><td>{cell_h(b)}</td><td>{E(vt)}</td></tr>")
            M.append(f"| {_facts(a)[0]} | {cell_m(a)} | {cell_m(b)} | {vt} |")
        H.append("</table>")
        M.append("")
    H.append(f'<h2 id="noill">Cards without a recorded illustrator ({len(noill)})</h2>')
    M += [f"## Cards without a recorded illustrator ({len(noill)})", ""]
    if noill:
        H.append("<table><tr><th>Card</th><th>Candidates in other languages (any verdict)</th></tr>")
        M += ["| Card | Candidates in other languages (any verdict) |", "|---|---|"]
        for c in noill:
            pm = _lang_candidates(c, root)
            H.append(f"<tr><td>{cell_h(c)}</td><td>{'<br>'.join(cell_h(x) for x in pm) or 'none found'}</td></tr>")
            M.append(f"| {cell_m(c)} | {'<br>'.join(cell_m(x) for x in pm) or 'none found'} |")
        H.append("</table>")
    else:
        H.append("<p>None.</p>")
        M.append("None.")
    return write_overview(base, "language-check", BP.html_page("Language matches to check", '<a href="../index.html">\u2190 Whole collection</a> \u00b7 <a href="index.html">All sets</a> \u00b7 <a href="language-check.md">markdown version</a>', "".join(H)), "\n".join(M) + "\n")


def build_visual_themes(base, root=ROOT):
    """sets/visual-themes.html|md: pages that share a look or subject (source/visual_themes.json), with the page's cards as thumbnails, for the owner to verify."""
    E = lambda t: (str(t or "")).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    try:
        themes = json.load(open(paths.ref_file("visual_themes.json", root))).get("themes", [])
    except OSError:
        themes = []
    by = defaultdict(list)
    for c in load_all(root):
        if c.get("slot_type") == "card":
            by[(c["album"], int(c["page"]))].append(c)
    cur = {}
    for a in range(1, 8):
        p = os.path.join(root, "albums", f"album{a}", "inventory", "album_inventory.csv")
        if os.path.exists(p):
            import csv
            for r in csv.DictReader(open(p)):
                cur[(f"album{a}", int(r["page"]))] = r["theme"]
    titles = {}
    for a in range(1, 8):
        try:
            titles[f"album{a}"] = json.load(open(paths.meta_path(f"album{a}", root))).get("title") or f"album{a}"
        except OSError:
            pass
    status_txt = {"owner": "stated or confirmed by you", "candidate": "guess from the image scan: please verify"}
    intro = ("Pages that share a look or a subject. A page can have several themes. 'Stated by you' themes come from your own list; 'guess' themes come from an AI scan of the card images and need your check. "
             "Nothing here changes the page names yet. Tell Claude which pages are right or wrong, and which themes should also be shown as page names.")
    H = ["<h1>Visual page themes to verify</h1>", f"<p>{E(intro)}</p>"]
    M = ["---", MARK, "title: Visual page themes to verify", "tags: [pokemon-tcg, index]", "---", "# Visual page themes to verify", "", intro, "", "[All sets](index.md) \u00b7 [Collection](../index.md) \u00b7 [HTML view](visual-themes.html)", ""]
    for t in themes:
        pgs = [tuple(x[:2]) for x in t.get("pages", [])]
        pnotes = {tuple(x[:2]): ((x[2] + "; " if len(x) > 2 and x[2] else "") + ("\u2713 added to the page name" if len(x) > 3 and x[3] else "")).strip("; ") for x in t.get("pages", [])}
        H += [f'<h2>{E(t["name"])} <small>({E(status_txt.get(t.get("status"), ""))}; {len(pgs)} page{"s" if len(pgs) != 1 else ""})</small></h2>', f"<p>{E(t.get('note'))}</p>", "<table><tr><th>Album and page</th><th>Current page name</th><th>Scan result</th><th>Cards</th></tr>"]
        M += [f'## {t["name"]} ({status_txt.get(t.get("status"), "")}; {len(pgs)} page{"s" if len(pgs) != 1 else ""})', "", t.get("note") or "", "", "| Album and page | Current page name | Scan result | Cards |", "|---|---|---|---|"]
        for a, p in pgs:
            cs = sorted(by.get((a, p), []), key=lambda c: (c.get("slot") or 0, str(paths.card_id(c))))
            label = f'{titles.get(a, a)} p{p}'
            th = " ".join((f'<a href="../albums/{a}/inventory/index.html#{paths.anchor(c)}"><img src="../{E(BP.img(c, root))}" width="64" alt="" title="{E(c.get("subject"))}"></a>' if BP.img(c, root) else "") for c in cs)
            tm = " ".join((f"[![\\|64](../{BP.img(c, root)})](../{BP.card_note(c)})" if BP.img(c, root) else "") for c in cs)
            H.append(f"<tr><td>{E(label)}</td><td>{E(cur.get((a, p), ''))}</td><td>{E(pnotes.get((a, p), ''))}</td><td>{th}</td></tr>")
            M.append(f"| {label} | {cur.get((a, p), '')} | {pnotes.get((a, p), '')} | {tm} |")
        H.append("</table>")
        M.append("")
    return write_overview(base, "visual-themes", BP.html_page("Visual page themes to verify", '<a href="../index.html">\u2190 Whole collection</a> \u00b7 <a href="index.html">All sets</a> \u00b7 <a href="visual-themes.md">markdown version</a>', "".join(H)), "\n".join(M) + "\n")


def build_problem_images(base, root=ROOT):
    """sets/_overview/problem-images.html|md: images that showed the wrong card (fixed or still open) and the checks that may find more (source/image_problems.json)."""
    import imagepaths
    E = lambda t: (str(t or "")).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    cards = {paths.card_id(c): c for c in load_all(root) if c.get("slot_type") == "card" and not c.get("fan_made") and c.get("set_group") != FAN_SET and not c.get("reference_ok")}
    try:
        prob = json.load(open(paths.ref_file("image_problems.json", root)))
    except OSError:
        prob = {}

    def im(c, kind):
        r = imagepaths.reference(dict(c)) if kind == "ref" else imagepaths.photo(dict(c))
        return r
    def thumb_h(path, label):
        return f'<span style="display:inline-block;margin:2px;text-align:center"><img src="../{E(path)}" width="80" alt=""><br><small>{E(label)}</small></span>' if path else ""
    def thumb_m(path, label):
        return f"![\\|80](../{path})<br>{label}" if path else ""
    def who(c):
        return f'{c.get("subject")} · {c.get("set_group")} · {c.get("collector_no") or ""} · {BP.lang_tag(c) or "English"}'

    def card_link_h(c):
        return f'<a href="../albums/{c["album"]}/inventory/index.html#{paths.anchor(c)}">{E(who(c))}</a><br><small>{E(paths.card_id(c))}</small>'

    def card_link_m(c):
        return f'[{who(c)}](../{BP.card_note(c)})<br>{paths.card_id(c)}'

    fixed, excluded, noref = [], [], []
    for cid, c in cards.items():
        recs = [r for r in imagepaths.records(c)]
        newref = next((r for r in recs if r.get("kind") == "reference" and r.get("role") == "primary" and str(r.get("note") or "").startswith("replaces")), None)
        if newref:
            fixed.append((c, newref))
        for r in recs:
            if r.get("other_card") or r.get("empty_pocket"):
                excluded.append((c, r))
        if not any(r.get("kind") == "reference" and r.get("role") == "primary" for r in recs):
            noref.append(c)
    mism = [(cards[m["id"]], m) for m in prob.get("numberMismatch", []) if m["id"] in cards]
    expected_lang = ("Simplified Chinese", "Traditional Chinese", "Korean", "Thai")
    check = [x for x in mism if (x[0].get("language") or "") not in expected_lang]
    probably = [x for x in mism if (x[0].get("language") or "") in expected_lang]
    far = [(cards[m["id"]], m) for m in prob.get("photoFarFromRef", []) if m["id"] in cards]
    nonum = [cards[i] for i in prob.get("noNumber", []) if i in cards and not cards[i].get("number_ok")]  # number_ok: the owner confirmed the card's number, so an unreadable reference number is no problem

    intro = ("Cards whose images still need a look; cards that were fixed are no longer listed (a wrong image is never deleted: it stays in the archive, marked as 'another card', and is left out of the wiki and the app). "
             "The number and photo checks are run by tools/check_images.py (macOS Vision): it reads the printed collector number off every reference image and compares each photo with its reference.")
    H = ["<h1>Problem images</h1>", f"<p>{E(intro)}</p>", "<p>" + " · ".join(f'<a href="#{k}">{t} ({n})</a>' for k, t, n in [x for x in (
        ("noref", "No reference image", len(noref)), ("far", "Photo unlike its reference", len(far)),
        ("check", "Reference shows another number", len(check)), ("probably", "Probably fine (other numbering)", len(probably)),
        ("nonum", "No number readable", len(nonum))) if x[2]]) + "</p>"]
    M = ["---", MARK, "title: Problem images", "tags: [pokemon-tcg, index]", "---", "# Problem images", "", intro, "", "[All sets](index.md) \u00b7 [Collection](../index.md) \u00b7 [HTML view](problem-images.html)", ""]

    def section(key, title, note, rows_h, rows_m, cols):
        if not rows_h:
            return  # nothing to look at: no empty sections
        H.append(f'<h2 id="{key}">{title} ({len(rows_h)})</h2><p>{E(note)}</p>')
        M.extend([f"## {title} ({len(rows_m)})", "", note, ""])
        if rows_h:
            H.append("<table><tr>" + "".join(f"<th>{c}</th>" for c in cols) + "</tr>" + "".join(f"<tr>{r}</tr>" for r in rows_h) + "</table>")
            M.extend(["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)] + ["| " + r + " |" for r in rows_m])
        M.append("")

    def pair_cells(c):
        return (thumb_h(im(c, "ref"), "reference"), thumb_h(im(c, "photo"), "photo"), thumb_m(im(c, "ref"), "reference"), thumb_m(im(c, "photo"), "photo"))

    rh, rm = [], []
    for c in noref:
        a, b, am, bm = pair_cells(c)
        rh.append(f"<td>{card_link_h(c)}</td><td>{b}</td><td>{E(str(c.get('notes') or '')[-200:])}</td>")
        rm.append(f"{card_link_m(c)} | {bm} | {str(c.get('notes') or '')[-200:]}")
    section("noref", "No reference image", "Cards with only a photo: no correct reference image is known (the only found image showed another card).", rh, rm, ["Card", "Photo", "Note"])
    rh, rm = [], []
    for c, m in far:
        a, b, am, bm = pair_cells(c)
        rh.append(f"<td>{card_link_h(c)}</td><td>{a}</td><td>{b}</td><td>{m['distance']}</td>")
        rm.append(f"{card_link_m(c)} | {am} | {bm} | {m['distance']}")
    section("far", "Photo unlike its reference", "The photo and the reference look very different (distance 0.95 or more). Either the photo (an old photo of an earlier card in the pocket?) or the reference is wrong.", rh, rm, ["Card", "Reference", "Photo", "Distance"])
    for key, title, note, lst in (("check", "Reference shows another number", "The number printed on the reference differs from the card's collector number. Check the card and the reference.", check),
                                  ("probably", "Probably fine (other numbering)", "Chinese, Korean and Thai cards often use the Japanese or English print as reference, which is numbered differently. Listed so you can glance at them.", probably)):
        rh, rm = [], []
        for c, m in lst:
            a, b, am, bm = pair_cells(c)
            rh.append(f"<td>{card_link_h(c)}</td><td>{a}</td><td>{b}</td><td>card {E(m.get('collectorNo'))}<br>reference {E(', '.join(m.get('refNumbers') or []))}</td>")
            rm.append(f"{card_link_m(c)} | {am} | {bm} | card {m.get('collectorNo')}; reference {', '.join(m.get('refNumbers') or [])}")
        section(key, title, note, rh, rm, ["Card", "Reference", "Photo", "Numbers"])
    rh, rm = [], []
    for c in nonum:
        a, b, am, bm = pair_cells(c)
        why = "no reference image" if not im(c, "ref") else "no printed number could be read off the reference image (a number-less print, a promo, or a blurred or cropped image)"
        rh.append(f"<td>{card_link_h(c)}</td><td>{a}</td><td>{b}</td><td>{E(c.get('collector_no') or '')}</td><td>{E(why)}</td>")
        rm.append(f"{card_link_m(c)} | {am} | {bm} | {c.get('collector_no') or ''} | {why}")
    section("nonum", "No number readable", "The collector number could not be read off the reference image, so the number check could not run for these cards. Compare the photo and the reference by eye.", rh, rm, ["Card", "Reference", "Photo", "Card number", "Why"])
    return write_overview(base, "problem-images", BP.html_page("Problem images", '<a href="../index.html">\u2190 Whole collection</a> \u00b7 <a href="index.html">All sets</a> \u00b7 <a href="problem-images.md">markdown version</a>', "".join(H)), "\n".join(M) + "\n")


def build(root=ROOT):
    info = load_info()
    pairs = load_pairs(root)
    sets = defaultdict(list)
    for c in load_all(root):
        sets[set_name_of(c)].append(c)
    base = os.path.join(root, "sets")
    os.makedirs(base, exist_ok=True)
    rows = []
    for name, cs in sets.items():
        c0 = min(cs, key=lambda c: (c.get("release_date") or "9999", c["album"], c["page"], c["slot"]))
        rows.append(dict(name=name, cards=sorted(cs, key=collector_key), series=paths.group_series(c0),
                         year=c0.get("release_year") or 9999, date=c0.get("release_date") or str(c0.get("release_year") or "") or "unknown",
                         sortdate=c0.get("release_date") or (str(c0.get("release_year")) if c0.get("release_year") else "9999"), slug="../fan/index" if name == FAN_SET else safe(name)))
    by_year = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by_year[r["year"]][r["series"]].append(r)
    years = sorted(by_year)
    yname = lambda y: "Unknown year" if y == 9999 else str(y)
    sorder = {y: sorted(by_year[y], key=lambda s: (min(r["sortdate"] for r in by_year[y][s]), s)) for y in years}
    for y in years:
        for s in by_year[y]:
            by_year[y][s].sort(key=lambda r: (r["sortdate"], r["name"]))
    by_series = defaultdict(list)
    for r in rows:
        by_series[r["series"]].append(r)
    written = set()
    for r in rows:
        cs = r["cards"]
        if r["name"] == FAN_SET:
            continue
        names_by = {x["name"]: x for x in rows}
        about = about_of(info, r["name"])
        conf = (info.get(r["name"]) or {}).get("confidence")
        body = (f'<h1>{MK.sym_html(r["name"], "../", 34)} {E(r["name"])}</h1><p class="muted"><a href="series/{safe(r["series"])}.html">{E(r["series"])}</a> · {E(r["date"])} · {len(cs)} card{"s" if len(cs) != 1 else ""} · market {money(total(cs))}</p>'
                + (f'<p>{E(about)}</p>' + (f'<p class="muted"><small>Description from general knowledge, confidence: {E(conf)}.</small></p>' if conf else "") if about else '<p class="none">No description yet.</p>')
                + "".join(f"<p>{h_}</p>" for h_, _m in pair_links(r["name"], pairs, {n_: x["slug"] for n_, x in names_by.items() if n_ != FAN_SET})) +
                (f'<p><b>Play style compared with its pair:</b> {E(vs)}</p>' if (vs := (info.get(r["name"]) or {}).get("vs_pair")) else "")
                + BP.cards_grid(cs, "../"))
        p = os.path.join(base, r["slug"] + ".html")
        write_if_changed(p, BP.html_page(r["name"], f'<a href="../index.html">← Whole collection</a> · <a href="index.html">All sets</a> · <a href="series/{safe(r["series"])}.html">{E(r["series"])}</a> · <a href="{r["slug"]}.md">markdown version</a>', body))
        written.add(os.path.normpath(p))
    # series pages (sets/series/<slug>.html|md: the sets of one series) and the index, which lists the series and, separately, the sets by year
    order = sorted(by_series, key=lambda s: (min(r["sortdate"] for r in by_series[s]), s))
    for s in order:
        by_series[s].sort(key=lambda r: (r["sortdate"], (pairs.get(r["name"]) or {}).get("key", r["name"]), r["name"]))
    yrows = {y: sorted((r for v in by_year[y].values() for r in v), key=lambda r: (r["sortdate"], r["name"])) for y in years}
    sdir = os.path.join(base, "series")
    os.makedirs(sdir, exist_ok=True)
    swritten = set()

    def sdest(series, series_dir, to_sets):
        return to_sets + "../fan/index" if series == FAN_SERIES else series_dir + safe(series)

    def set_table(rs, to_sets, up, series_dir=None):
        """(html, markdown lines) for a table of sets; to_sets = relative path from the page to sets/, up = path from the page to the project root"""
        ser = series_dir is not None
        names = {r["name"]: r for r in rows}

        def link(nm):
            r2 = names.get(nm)
            if r2 and r2["name"] != FAN_SET:
                return f'<a href="{to_sets}{r2["slug"]}.html">{E(nm)}</a>', f"[{nm}]({to_sets}{r2['slug']}.md)"
            return E(nm), nm + " (not in the collection)"

        def pair_cell(name):
            p = pairs.get(name)
            if not p:
                return "", ""
            hs, ms = [], []
            if p.get("combines"):
                ls = [link(x) for x in p["combines"]]
                hs.append("Combines the Japanese halves " + " and ".join(x[0] for x in ls))
                ms.append("Combines the Japanese halves " + " and ".join(x[1] for x in ls))
            if p.get("partner"):
                side = (f"{p['side']} half of a pair with " if p["side"] else "Pair with ")
                lh, lm = link(p["partner"])
                hs.append(E(side) + lh)
                ms.append(side + lm)
            if p.get("based_on"):
                ls = [link(x) for x in p["based_on"]]
                hs.append("Based on: " + ", ".join(x[0] for x in ls))
                ms.append("Based on: " + ", ".join(x[1] for x in ls))
            if p.get("japanese"):
                ls = [link(x) for x in p["japanese"]]
                hs.append("Japanese release: " + ", ".join(x[0] for x in ls))
                ms.append("Japanese release: " + ", ".join(x[1] for x in ls))
            if p.get("english"):
                ls = [link(x) for x in p["english"]]
                hs.append("English release: " + ", ".join(x[0] for x in ls))
                ms.append("English release: " + ", ".join(x[1] for x in ls))
            return "<br>".join(hs), "; ".join(ms)

        h = '<table><tr><th>Set</th>' + ("<th>Series</th>" if ser else "") + '<th>Pair</th><th>Released</th><th class="n">Cards</th><th class="n">Market</th><th>Summary</th></tr>'
        m = ["| Set |" + (" Series |" if ser else "") + " Pair | Released | Cards | Market | Summary |", "|---|" + ("---|" if ser else "") + "---|---|---:|---:|---|"]
        for r in rs:
            sm = str((info.get(r["name"]) or {}).get("summary") or "")
            sh_h = f'<td><a href="{sdest(r["series"], series_dir, to_sets)}.html">{E(r["series"])}</a></td>' if ser else ""
            ph, pm = pair_cell(r["name"])
            sh_m = f' [{r["series"].replace("|", "/")}]({sdest(r["series"], series_dir, to_sets)}.md) |' if ser else ""
            h += f'<tr><td>{MK.sym_html(r["name"], up, 16)} <a href="{to_sets}{r["slug"]}.html">{E(r["name"])}</a></td>{sh_h}<td>{ph}</td><td>{E(r["date"])}</td><td class="n">{len(r["cards"])}</td><td class="n">{money(total(r["cards"]))}</td><td>{E(sm)}</td></tr>'
            m.append(f'| {MK.sym_md(r["name"], up, 16, table=True)} [{r["name"].replace("|", "/")}]({to_sets}{r["slug"]}.md) |{sh_m} {pm.replace("|", "/")} | {r["date"]} | {len(r["cards"])} | {money(total(r["cards"]))} | {sm.replace("|", "/")} |')
        return h + "</table>", m

    def span(rs):
        ys = sorted({r["year"] for r in rs if r["year"] != 9999})
        return "unknown" if not ys else (str(ys[0]) if ys[0] == ys[-1] else f"{ys[0]}\u2013{ys[-1]}")

    def legality_sections(sc):
        """The series' cards split by format legality: Casual / Unknown, Expanded, Standard (Expanded and Standard by regulation mark, 'No mark' first),
        and fan-made cards. Returns [(anchor, title, [cards]) ...]; the anchors are linked from the index and legality pages."""
        cls = {"Standard-legal": "standard", "Expanded only": "expanded", "Fan-made (not a real card)": "fan"}
        by = defaultdict(list)
        for c in sc:
            by[cls.get(CF.legal_class(c), "casual")].append(c)
        out = []
        for k, title in (("casual", "Casual / Unknown"), ("expanded", "Expanded"), ("standard", "Standard"), ("fan", "Fan-made (not a real card)")):
            if not by[k]:
                continue
            if k in ("expanded", "standard"):
                marks = defaultdict(list)
                for c in by[k]:
                    marks[c.get("regulation_mark") or ""].append(c)
                subs = [(f"{k}-no-mark" if m == "" else f"{k}-reg-{m.lower()}", "No mark" if m == "" else f"Regulation {m}", marks[m]) for m in sorted(marks)]
            else:
                subs = []
            out.append((k, title, by[k], subs))
        return out

    def legality_html(sc):
        H = []
        for k, title, cs, subs in legality_sections(sc):
            H.append(f'<h2 id="{k}">{E(title)} <small class="muted">({len(cs)} cards)</small></h2>')
            if subs:
                for sid, st, scs in subs:
                    H.append(f'<h3 id="{sid}">{E(st)} <small class="muted">({len(scs)})</small></h3>' + BP.cards_grid(scs, "../../"))
            else:
                H.append(BP.cards_grid(cs, "../../"))
        return "".join(H)

    def legality_md(sc):
        M = []
        for k, title, cs, subs in legality_sections(sc):
            M += ["", f"## {title} ({len(cs)} cards)", ""]
            for sid, st, scs in (subs or [("", "", cs)]):
                if st:
                    M += [f"### {st} ({len(scs)})", ""]
                M += [f"- [{_label(c)}](../../{BP.card_note(c)})" for c in scs] + [""]
        return M

    try:
        series_info = json.load(open(paths.ref_file("series_info.json", root)))
    except (OSError, ValueError):
        series_info = {}
    for sname in order:
        rs = by_series[sname]
        sc = [c for r in rs for c in r["cards"]]
        th, tm = set_table(rs, "../", "../../")
        th, tm = th, tm
        stats = f"{span(rs)} \u00b7 {len(rs)} set{'s' if len(rs) != 1 else ''} \u00b7 {len(sc)} cards \u00b7 market {money(total(sc))}"
        sslug = safe(sname)
        if sname == FAN_SERIES:
            continue
        write_if_changed(os.path.join(sdir, sslug + ".html"), BP.html_page(sname, '<a href="../../index.html">\u2190 Whole collection</a> \u00b7 <a href="../index.html">All series</a> \u00b7 <a href="' + sslug + '.md">markdown version</a>',
                                                                          f'<h1>{E(sname)}</h1><p class="muted">{stats}</p>' + (f'<p>{E(about_of(series_info, sname))}</p>' if about_of(series_info, sname) else "") + th + '<h2>Cards by format legality</h2><p class="muted">Per print, as published by TCGdex. <a href="../../legality/index.html">About format legality</a></p>' + legality_html(sc)))
        write_if_changed(os.path.join(sdir, sslug + ".md"), "\n".join(["---", MARK, f"title: {json.dumps(sname, ensure_ascii=False)}", "tags: [pokemon-tcg, series]", "---", f"# {sname}", "", stats + " \u00b7 [All series](../index.md) \u00b7 [Collection](../../index.md) \u00b7 [HTML view](" + sslug + ".html)", ""] + ([about_of(series_info, sname), ""] if about_of(series_info, sname) else []) + tm + ["", "## Cards by format legality"] + legality_md(sc)) + "\n")
        swritten.update(os.path.normpath(os.path.join(sdir, sslug + e)) for e in (".html", ".md"))
    for f in glob.glob(os.path.join(sdir, "*")):
        if os.path.normpath(f) not in swritten and (f.endswith(".html") or MARK in open(f).read(400)):
            os.remove(f)

    H = ['<h1>Sets in the collection</h1><p>Every set the collection has cards from, grouped by <a href="#by-series"><b>series</b></a> (a series can span several years; open one for its sets) and, further down, <a href="#by-year"><b>by release year</b></a>. '
         'Each set page says what the set is about and shows the cards owned.</p>',
         '<p><a href="_overview/pair-cards.html"><b>Paired sets</b></a>: the matching cards of each paired set and which you own, in which finish. <a href="_overview/language-check.html">Language matches to check</a> · <a href="_overview/visual-themes.html">Visual page themes to verify</a> · <a href="_overview/problem-images.html">Problem images</a>.</p>', '<h2 id="by-series">Series</h2><table><tr><th>Series</th><th>Years</th><th class="n">Sets</th><th class="n">Cards</th><th class="n">Market</th><th>Set symbols</th></tr>']
    M = ["---", MARK, "title: Sets in the collection", "tags: [pokemon-tcg, index]", "---", "# Sets in the collection", "",
         "Grouped by [series](#Series) (a series can span several years; open one for its sets) and, further down, [by year](#By release year). [Collection](../index.md) \u00b7 [HTML view](index.html)", "",
         "[Paired sets](_overview/pair-cards.md): the matching cards of each paired set and which you own, in which finish \u00b7 [Language matches to check](_overview/language-check.md) \u00b7 [Visual page themes to verify](_overview/visual-themes.md) \u00b7 [Problem images](_overview/problem-images.md).", "", "## Series", "", "| Series | Years | Sets | Cards | Market |", "|---|---|---:|---:|---:|"]
    try:  # series that are not real, dated series (promos, digital sets, unofficial cards): listed apart, never mixed into the dated lists
        undated = {k for k, v in json.load(open(paths.ref_file("series_info.json", root))).items() if not k.startswith("_") and isinstance(v, dict) and v.get("chronological") is False}
    except (OSError, ValueError):
        undated = set()
    dated_order = [s for s in order if s not in undated]
    undated_order = [s for s in order if s in undated]
    def series_rows(names_):
        for sname in names_:
            rs = by_series[sname]
            sc = [c for r in rs for c in r["cards"]]
            sslug = safe(sname)
            syms = " ".join(x for x in (MK.sym_html(r["name"], "../", 16) for r in rs) if x)
            H.append(f'<tr><td><a href="{"../fan/index" if sname == FAN_SERIES else "series/" + E(sslug)}.html">{E(sname)}</a></td><td>{span(rs)}</td><td class="n">{len(rs)}</td><td class="n">{len(sc)}</td><td class="n">{money(total(sc))}</td><td>{syms}</td></tr>')
            M.append(f'| [{sname.replace("|", "/")}]({"../fan/index" if sname == FAN_SERIES else "series/" + sslug}.md) | {span(rs)} | {len(rs)} | {len(sc)} | {money(total(sc))} |')

    series_rows(dated_order)
    H.append("</table>")
    M.append("")
    if undated_order:
        H.append('<h2 id="not-dated">Not dated series</h2><p class="muted">Promos, digital sets and unofficial cards are not real series and do not follow release order, so they are listed apart from the series above and left out of the year lists below.</p>'
                 '<table><tr><th>Series</th><th>Years</th><th class="n">Sets</th><th class="n">Cards</th><th class="n">Market</th><th>Set symbols</th></tr>')
        M.extend(["## Not dated series", "", "Promos, digital sets and unofficial cards are not real series and do not follow release order, so they are listed apart from the series above and left out of the year lists below.", "",
                  "| Series | Years | Sets | Cards | Market |", "|---|---|---:|---:|---:|"])
        series_rows(undated_order)
        H.append("</table>")
        M.append("")
    ydated = {y: [r for r in yrows[y] if r["series"] not in undated] for y in years}
    years_d = [y for y in years if ydated[y]]
    H.append('<h2 id="by-year">By release year</h2><p>' + " \u00b7 ".join(f'<a href="#by-year-{y}">{E(yname(y))}</a>' for y in years_d) + '</p>')
    M.extend(["## By release year", ""])
    for y in years_d:
        rs = ydated[y]
        sc = [c for r in rs for c in r["cards"]]
        th, tm = set_table(rs, "", "../", "series/")
        H.append(f'<h3 id="by-year-{y}">{E(yname(y))} <small class="muted">{len(rs)} sets \u00b7 {len(sc)} cards \u00b7 {money(total(sc))}</small></h3>' + th)
        M.extend([f"### {yname(y)}", "", f"{len(rs)} sets \u00b7 {len(sc)} cards \u00b7 market {money(total(sc))}", ""] + tm + [""])
    write_if_changed(os.path.join(base, "index.html"), BP.html_page("Sets in the collection", '<a href="../index.html">\u2190 Whole collection</a> \u00b7 <a href="index.md">markdown version</a>', "".join(H)))
    write_if_changed(os.path.join(base, "index.md"), "\n".join(M) + "\n")

    # pair-cards page: the matching cards of each pair (counterparts) and what the collection holds of them
    names = {r['name']: r for r in rows}
    short_finish = BP.short_finish
    groups = [g for g in pair_card_groups([c for r in rows for c in r["cards"] if c.get("slot_type") == "card"], root) if g[6] or g[7]]  # only pairs where the collection holds a card
    import pair_images as PI
    sl = lambda c, nums: (re.match(r"\s*0*(\d+)\s*/", str(c.get("collector_no") or "")) and int(re.match(r"\s*0*(\d+)\s*/", str(c.get("collector_no"))).group(1)) in nums and slot_language_ok(c))
    def lang_tag(c):
        return c.get("language") if c.get("language") not in (None, "", "Japanese") else ""
    def cell_h(cs, nums, rar):
        return "<br>".join((f'<img src="../{E(BP.img(c))}" width="70" alt=""> ' if BP.img(c) else "") + f'<a href="../albums/{c["album"]}/inventory/index.html#{paths.anchor(c)}">{E(c.get("collector_no") or "")}</a> {E(short_finish(c))}'
                           + (f' <small>{E(lang_tag(c))}</small>' if lang_tag(c) else "") + (f' <small>illus. {E(c.get("illustrator"))}</small>' if c.get("illustrator") else "")
                           + (" <b>\u2605 official match</b>" if sl(c, nums) else "") for c in cs) or '<span class="muted">none owned</span>'
    def cell_m(cs, nums, rar):
        return "<br>".join((f'![\\|70](../{BP.img(c)}) ' if BP.img(c) else "") + f'[{c.get("collector_no") or ""} {short_finish(c)}](../{BP.card_note(c)})' + (f' ({lang_tag(c)})' if lang_tag(c) else "") + (f' illus. {c.get("illustrator")}' if c.get("illustrator") else "")
                           + (" **\u2605 official match**" if sl(c, nums) else "") for c in cs) or "none owned"
    def slot_txt(nums, rar, sep="; "):
        out = []
        for n in nums:
            r = rar.get(n) or {}
            ar = r.get("artists")
            bits = [r.get("rarity") or "rarity unknown"] + ([("artist " + ar[0]) if ar[0] == ar[1] else ("artists " + (ar[0] or "?") + " / " + (ar[1] or "?"))] if ar else [])
            out.append(f"{n} ({sep.join(bits)})")
        return ", ".join(out)
    def status(ca, cb, nums):
        a, b = any(sl(c, nums) for c in ca), any(sl(c, nums) for c in cb)
        if a and b:
            return "matching art in both halves"
        if a or b:
            return "matching art in one half"
        return "other prints only" if ca or cb else "not owned yet"
    order_ = {"matching art in both halves": 0, "matching art in one half": 1, "other prints only": 2, "not owned yet": 3}
    groups.sort(key=lambda g: order_[status(g[6], g[7], g[5])])
    intro = ("The two matching cards of a paired set, one from each half, sit at the same collector number in both halves (a matching slot); the confirmed slots are in source/set_counterparts.json. "
             "This page lists every print of those cards the collection holds, so you can see which pairs you own on both sides and in which finishes. All prints of a matching card are the same card for play, but the artwork is paired only at the listed slot number, so only that print is the official match; a print with no \u2605 mark is the same card for play with a different finish or artwork. Prints in a language other than Japanese are shown too, marked with their language; a pair of cards in different languages is still a pair, but the slot numbers belong to the set's own printing (Japanese for a (JP) set, English for an English set), so a print in another language can never be the official match.")
    PH = ["<h1>Paired sets</h1>", f"<p>{E(intro)}</p>", '<table><tr><th>Pair</th><th>Matching slot (rarity)</th><th>Matching art (A / B)</th><th>Half A</th><th>Half B</th><th>Owned</th></tr>']
    PM = ["---", MARK, "title: Paired sets", "tags: [pokemon-tcg, index]", "---", "# Paired sets", "", intro, "", "[All sets](index.md) \u00b7 [Collection](../index.md) \u00b7 [HTML view](pair-cards.html)", "",
          "| Pair | Matching slot (rarity) | Matching art (A / B) | Half A | Half B | Owned |", "|---|---|---|---|---|---|"]
    for a, b, conf, na, nb, nums, ca, cb, rar in groups:
        _rows = [[(x, n) for x in (a, b) if PI.image_for(x, n)] for n in nums]  # one row per slot: half A and half B side by side; slots stacked
        _rows = [r_ for r_ in _rows if r_]
        slot_h = "".join('<div style="display:flex;flex-wrap:nowrap;gap:4px;margin-bottom:4px">' + "".join(f'<img src="../menagerie/{PI.image_for(x, n)}" width="90" alt="{E(x)} {n}" title="{E(x)} #{n}">' for x, n in r_) + "</div>" for r_ in _rows)
        slot_m = "<br>".join(" ".join(f"![\\|90](../menagerie/{PI.image_for(x, n)})" for x, n in r_) for r_ in _rows)
        la = (f'<a href="{names[a]["slug"]}.html">{E(a)}</a>' if a in names else E(a)); lb = (f'<a href="{names[b]["slug"]}.html">{E(b)}</a>' if b in names else E(b))
        ma = (f"[{a}]({names[a]['slug']}.md)" if a in names else a); mb = (f"[{b}]({names[b]['slug']}.md)" if b in names else b)
        PH.append(f'<tr><td><b>{E(na)}</b> / <b>{E(nb)}</b><br><small>{la} / {lb} · {E(conf)} confidence</small></td><td>{E(slot_txt(nums, rar))}</td><td>{slot_h}</td><td>{E(na)}: {cell_h(ca, nums, rar)}</td><td>{E(nb)}: {cell_h(cb, nums, rar)}</td><td>{status(ca, cb, nums)}</td></tr>')
        PM.append(f'| **{na}** / **{nb}**<br>{ma} / {mb}, {conf} confidence | {slot_txt(nums, rar)} | {slot_m} | {na}: {cell_m(ca, nums, rar)} | {nb}: {cell_m(cb, nums, rar)} | {status(ca, cb, nums)} |')
    PH.append("</table>")
    written.add(write_overview(base, "pair-cards", BP.html_page("Paired sets", '<a href="../index.html">\u2190 Whole collection</a> \u00b7 <a href="index.html">All sets</a> \u00b7 <a href="pair-cards.md">markdown version</a>', "".join(PH)), "\n".join(PM) + "\n"))
    written.add(build_language_check(base, root))
    written.add(build_visual_themes(base, root))
    written.add(build_problem_images(base, root))
    written.add(os.path.normpath(os.path.join(base, "index.html")))
    for f in glob.glob(os.path.join(base, "*.html")):
        if os.path.normpath(f) not in written:
            os.remove(f)
    return dict(sets=len(rows), series=dated_order, undated=undated_order, years=years, ystats={y: (sum(len(v) for v in by_year[y].values()), sum(len(r["cards"]) for v in by_year[y].values() for r in v)) for y in years}, missing=sorted(r["name"] for r in rows if not about_of(info, r["name"])),
                stats={s: (len(by_series[s]), sum(len(r["cards"]) for r in by_series[s])) for s in order}, slug=safe)


if __name__ == "__main__":
    r = build()
    from fileutil import summary
    print(f"{r['sets']} sets in {len(r['series'])} series; {len(r['missing'])} without a description; {summary()}")
