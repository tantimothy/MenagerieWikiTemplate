#!/usr/bin/env python3
"""Build inventory/index.html and inventory/album_inventory.csv from data/page_*.json."""
import csv, glob, html, json, os, re

import sys
if len(sys.argv) < 2:
    sys.exit("usage: build_report.py <album inventory dir>   e.g. albums/album1/inventory")
HERE = os.path.abspath(sys.argv[1])
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lint_data
import marks as MK
from fileutil import write_if_changed, summary as _io_summary
import illustrators as _ill_mod
import illustrators as _ill
from cardname import label as _label, plain as _plain
_REG = _ill.load()
import build_pokemon as _bp
_LINES = _bp.line_map(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))
_ALBUM_ID = os.path.basename(os.path.dirname(HERE))
for _c in lint_data.lint_inventory(HERE):
    print("lint:", _c)
import paths
import imagepaths
import hidden as _HD
import trainers as _TRN
import build_connecting as _BC
import build_sets as _BSets
import species as _SP
import build_regional as _BR
import classify as _KL
_TREG = _TRN.load()
_meta_path = paths.meta_path(_ALBUM_ID, paths.ROOT)
META = json.load(open(_meta_path)) if os.path.exists(_meta_path) else {}
ALBUM_TITLE = META.get("title") or os.path.basename(os.path.dirname(HERE))
pages = []
for f in paths.page_files(paths.ROOT, _ALBUM_ID):
    with open(f) as fh:
        pages.append(dict(json.load(fh), _theme_by_illustrator=bool(META.get("theme_by_illustrator"))))
pages.sort(key=lambda p: p["page"])
from added import annotate as _annotate
for _p in pages:
    _annotate(list(paths.all_slots(_p)), META)

FIELDS = ["page", "theme", "photo", "slot", "row", "col", "slot_type", "subject", "card_name_printed", "language",
          "collector_no", "set_code", "release_year", "release_date", "series", "set_group", "set_name", "pack_product", "illustrator", "illustrator_native", "regulation_mark", "legal_standard", "legal_expanded", "hp_value", "stage", "retreat_cost", "max_damage", "max_damage_text", "max_damage_cost", "translation_name_en", "translation_official", "finish_rarity", "hp", "pokemon_type", "added", "added_with_album",
          "attacks", "price_market_usd", "approx_high_usd", "price_source", "price_notes", "confidence",
          "unclear_reason", "resolution_notes", "reference_note", "notes", "tcgdex_id", "clean_image_url", "uid"]

from collections import Counter

def _page_theme_base(p):
    if p.get("theme"):
        return p["theme"]
    _ill = Counter() if not p.get("_theme_by_illustrator") else Counter(str(x["illustrator"]).strip() for x in p["slots"] if x.get("slot_type") == "card" and x.get("illustrator"))
    _cards = sum(1 for x in p["slots"] if x.get("slot_type") == "card")
    if _ill and _cards >= 3 and _ill.most_common(1)[0][1] >= max(3, 0.6 * _cards):
        return "Illustrator: " + _ill_mod.display(_REG, _ill.most_common(1)[0][0])
    names = Counter()
    for s in p["slots"]:
        if s.get("slot_type") == "card" and s.get("subject"):
            n = re.sub(r"\s*[(#\[].*$", "", str(s["subject"])).strip()
            n = re.sub(r"^(Radiant|Shining|Dark|Light|Mega|Alolan|Galarian|Hisuian|Paldean|[A-Z][a-z]*'s)\s+", "", n)
            n = re.sub(r"\s+(ex|EX|GX|V|VMAX|VSTAR)$", "", n)
            if n:
                names[n] += 1
    if not names:
        return "No cards"
    top = names.most_common()
    lead = [n for n, c in top if c >= max(2, top[0][1] // 2)][:3] or [top[0][0]]
    dec = sum(1 for s in p["slots"] if s.get("slot_type") == "decorative")
    return " / ".join(lead) + " page" + (f" (+{dec} decorative)" if dec else "")

def page_theme(p):
    base = _page_theme_base(p)
    vt = p.get("visual_themes")
    if not vt:
        return base
    lab = ", ".join(vt)  # visual themes first; a "Mixed: ..." base (only the first cards) says nothing, so it is dropped (see pagetheme.compose)
    return lab if str(base).startswith("Mixed:") else f"{lab} \u2014 {base}"  # visual themes: tools/visual_theme_titles.py


rows = [dict(s, page=p["page"], photo=p.get("photo"), theme=page_theme(p)) for p in pages for s in paths.all_slots(p)]  # incl. stacked (hidden) cards

import io as _io
_buf = _io.StringIO(newline="")
w = csv.DictWriter(_buf, fieldnames=FIELDS, extrasaction="ignore")
w.writeheader()
for r in rows:
    r = dict(r)
    r["illustrator_native"] = _ill.native_of(_REG, r.get("illustrator"))
    if isinstance(r.get("translation"), dict):
        r["translation_name_en"] = r["translation"].get("name_en")
        r["translation_official"] = r["translation"].get("official")
    if isinstance(r.get("attacks"), list):
        r["attacks"] = "; ".join(map(str, r["attacks"]))
    w.writerow(r)
write_if_changed(os.path.join(HERE, "album_inventory.csv"), _buf.getvalue())

e = lambda v: html.escape("" if v is None else str(v))

def translation_html(r):
    t = r.get("translation")
    if not t:
        return ""
    parts = []
    if t.get("name_en"):
        parts.append(f"<b>{e(t['name_en'])}</b>")
    for a in (t.get("abilities") or []):
        parts.append(f"<i>Ability</i> {e(a.get('name_en') or a.get('name'))}: {e(a.get('effect_en'))}")
    for a in (t.get("attacks") or []):
        dmg = f" {e(a.get('damage'))}" if a.get("damage") else ""
        parts.append(f"{e(a.get('name_en') or a.get('name'))}{dmg}" + (f": {e(a.get('effect_en'))}" if a.get("effect_en") else ""))
    if t.get("effect_en"):
        parts.append(e(t["effect_en"]))
    if t.get("flavor_en"):
        parts.append(f"<small>“{e(t['flavor_en'])}”</small>")
    how = "official English text" if t.get("official") else ((t.get("basis") or "text read from the card") if paths.is_fan(r) else "machine translation")
    return "<br>".join(parts) + f"<br><small>({how}" + (f"; {e(t['note'])}" if t.get("note") else "") + ")</small>"


def play_data(r):
    """Objective game facts + format legality (not a power ranking)."""
    def yn(v):
        return "yes" if v is True else ("no" if v is False else "?")
    bits = []
    if r.get("regulation_mark"):
        bits.append(MK.reg_html(r["regulation_mark"], "../../../", 18) or f"mark {e(r['regulation_mark'])}")
    bits.append(f"Standard {yn(r.get('legal_standard'))} · Expanded {yn(r.get('legal_expanded'))}")
    if r.get("stage"):
        bits.append(e(r["stage"]))
    if r.get("max_damage") is not None:
        bits.append(f"max dmg {e(r.get('max_damage_text') or r['max_damage'])} ({r.get('max_damage_cost')} energy)")
    if r.get("retreat_cost") is not None:
        bits.append(f"retreat {r['retreat_cost']}")
    if r.get("weakness"):
        bits.append(f"weakness {e(r['weakness'])}")
    return " · ".join(bits) + (f' <small>({e(r.get("stats_source"))})</small>' if r.get("stats_source") else "")


def money(v):
    return f"US${float(v):,.2f}" if isinstance(v, (int, float)) else "—"

def img(path, alt):
    """path: project-root-relative image path (menagerie/images/...); the page is albums/<id>/inventory/index.html."""
    if path and os.path.exists(os.path.join(paths.ROOT, path)):
        p = "../../../" + path
        return f'<a href="{e(p)}" target="_blank"><img loading="lazy" src="{e(p)}" alt="{e(alt)}"></a>'
    return '<div class="noimg">no image</div>'

def photo_path(r):
    return imagepaths.photo(dict(r, album=_ALBUM_ID))

def clean_path(r):
    return imagepaths.reference(dict(r, album=_ALBUM_ID))

cards = [r for r in rows if r.get("slot_type") == "card"]
flagged = [r for r in rows if r.get("confidence") in ("medium", "low") or r.get("slot_type") == "unclear"]
tot_m = sum(r["price_market_usd"] for r in cards if isinstance(r.get("price_market_usd"), (int, float)))
tot_h = sum(r["approx_high_usd"] for r in cards if isinstance(r.get("approx_high_usd"), (int, float)))
top = sorted([r for r in cards if isinstance(r.get("approx_high_usd"), (int, float))],
             key=lambda r: -r["approx_high_usd"])[:15]


def _subj(r):
    return re.sub(r"\s*[(#\[].*$", "", str(r.get("subject") or "card")).strip() or "card"

def _safe(name):
    return re.sub(r"[^A-Za-z0-9]+", "-", str(name)).strip("-").lower()[:60] or "x"

def _set_href(r):
    n = r.get("set_group") or r.get("set_name") or "Unknown set"
    return "../../../fan/index.html" if paths.is_fan(r) and not paths.is_pocket_copy(r) else f"../../../sets/{_safe(n)}.html"

_OWN = {}


def _owned_slot(set_name, number):
    """The collection's own card at (set group, collector number), for linking a counterpart; any album."""
    if not _OWN:
        for c in _BSets.load_all(paths.ROOT):
            m = re.match(r"\s*0*(\d+)\s*/", str(c.get("collector_no") or ""))
            if m and c.get("slot_type") == "card":
                _OWN.setdefault((c.get("set_group") or "", int(m.group(1))), c)
        _OWN[None] = None
    return _OWN.get((set_name, number))


def _set_link(name):
    page = os.path.join(paths.ROOT, "sets", _safe(name) + ".html")
    return f'<a href="../../../sets/{_safe(name)}.html">{e(name)}</a>' if os.path.exists(page) else e(name)


def pairing_rows(r):
    """Table rows for the species line, the Japanese half of an English card and its counterpart card (the same notes as the markdown card note)."""
    rows = []
    sp = _SP.text(r, fmt="html", up="../../../pokemon/")
    if sp:
        rows.append(("Species line", sp))
    jh = _BSets.japanese_half(r, paths.ROOT)
    if jh:
        rows.append(("Japanese half", (_set_link(jh[0]) + " (from the Pokémon)") if jh[0] else f"the Pokémon is in neither {e(jh[1][0])} nor {e(jh[1][1])} (or in both), so this card probably comes from another Japanese set"))
    cp = _BSets.counterpart(r, paths.ROOT)
    if cp:
        own = _owned_slot(cp["set"], int(re.match(r"\s*0*(\d+)", cp["number"]).group(1)))
        nm = f'<a href="../../{own["album"]}/inventory/index.html#{paths.anchor(own)}">{e(cp["name"])}</a>' if own else e(cp["name"])
        rows.append(("Counterpart card", f'{nm}, {e(cp["number"])} in {_set_link(cp["set"])} ({"in your collection" if own else "not in your collection"}); {e(cp["confidence"])} confidence'))
    play, _art = _BSets.same_prints(dict(r, album=_ALBUM_ID), paths.ROOT)
    lk = lambda xs: "; ".join(f'<a href="../../{x["album"]}/inventory/index.html#{paths.anchor(x)}">{e(x.get("collector_no") or "")} {e(_bp.short_finish(x))}</a>' for x in xs)
    if play:
        rows.append(("Same card for play", "other prints you own: " + lk(play)))
    ol = _BSets.other_language_prints(dict(r, album=_ALBUM_ID), paths.ROOT)
    if ol:
        rows.append(("Same card in other languages", "; ".join(f'<a href="../../{x["album"]}/inventory/index.html#{paths.anchor(x)}">{e(x.get("language") or "")} · {e(x.get("collector_no") or "")} {e(_bp.short_finish(x))}</a>' for x in ol)))
    ola = _BSets.other_language_art_prints(dict(r, album=_ALBUM_ID), paths.ROOT)
    if ola:
        rows.append(("Same game card in other languages, different art", "; ".join(f'<a href="../../{x["album"]}/inventory/index.html#{paths.anchor(x)}">{e(x.get("language") or "")} · {e(x.get("collector_no") or "")} {e(_bp.short_finish(x))} (illus. {e(x.get("illustrator") or "")})</a>' for x in ola)))
    pp = _BSets.pair_partner(r, paths.ROOT)
    if pp:
        rows.append(("Pair partner", f'{e(pp["name"])} in {_set_link(pp["set"])}. Same game card in every print; the artwork pairs only at slot {e(", ".join(map(str, pp["slots"])))}. <a href="../../../sets/_overview/pair-cards.html">All pairs and the prints you own</a>'))
    return "".join(f"<tr><th>{k}</th><td>{v}</td></tr>\n" for k, v in rows)


def links_row(r):
    """Page and trainer links (set and illustrator are linked in their own rows); HTML pages may not link to markdown notes."""
    a = lambda h, t: f'<a href="{e(h)}">{e(t)}</a>'
    out = [a(f"#p{r['page']}", f"page {r['page']}") if r.get("page") else ""]
    _k = paths.slot_key(_ALBUM_ID, r)
    if _k in _LINES:
        out.append(a(f"../../../pokemon/index.html#gen{_LINES[_k][2]}", _bp.PL.GEN_NAMES.get(_LINES[_k][2], "")))
        _m = _BR.PAT.match(str(r.get("subject") or ""))
        if _m:
            out.append(a(f"../../../pokemon/regional-forms.html#{_m.group(1).lower()}", f"{_m.group(1)} form ({_BR.FORMS[_m.group(1)][0]})"))
    for _m in ([] if r.get("fan_made") or r.get("set_group") == "Unofficial / fan-made" else _KL.mechanics_of(r)):  # fan-made cards have no mechanics page
        out.append(a(f"../../../mechanics/{_m}.html", _KL.MECH[_m][0]))
    cg = _BC.find(r)
    if cg:
        out.append(a("../../../connecting-art/index.html", f"Connecting art: {_BC.address(*cg)} of a {_BC.size_text(cg[0])}"))
    ch = _TRN.character_of(r, _TREG)
    if ch:
        out.append(a(f"../../../trainers/{_TRN.slug(ch)}.html", f"Trainer: {ch}"))
    return " · ".join(x for x in out if x)

def lookup_row(r):
    """Search links on the big card sites (same four as the app's "Look this card up"); not for fan-made cards."""
    if r.get("fan_made") or r.get("set_group") == "Unofficial / fan-made":
        return ""
    import urllib.parse as _up
    nm = r.get("translation_name_en") or (r.get("card_name_printed") if r.get("language") == "English" else re.sub(r"\s*\(#\d+\)\s*$", "", str(r.get("subject") or "")))
    if not nm:
        return ""
    num = str(r.get("collector_no") or "").split("/")[0]
    qn = _up.quote((nm + " " + num).strip(), safe=""); q = _up.quote(nm, safe="")
    L = [("Bulbapedia", "https://bulbapedia.bulbagarden.net/w/index.php?search=" + qn), ("PkmnCards", "https://pkmncards.com/?s=" + qn),
         ("TCGplayer", "https://www.tcgplayer.com/search/pokemon/product?q=" + qn), ("Cardmarket", "https://www.cardmarket.com/en/Pokemon/Products/Singles?searchString=" + q)]
    return '<tr><th>Look up</th><td>' + " · ".join(f'<a href="{e(u)}">{e(t)}</a>' for t, u in L) + " <small>(searches)</small></td></tr>\n"

def card_html(r):
    t = r.get("slot_type")
    badge = ""
    if r.get("confidence") in ("medium", "low") or t == "unclear":
        badge = f'<span class="flag {e(r.get("confidence"))}">{e(r.get("confidence") or "unclear")} confidence</span>'
    n_behind = len([b for b in r.get("behind_cards") or [] if isinstance(b, dict)])
    stack = f' <span class="stack">+{n_behind} behind</span>' if n_behind else ""
    if paths.stack_n(r) > 1:
        head = f'<div class="slot">Behind slot {r["slot"]} <small>(card {paths.stack_n(r)} in the pocket, hidden behind the visible card)</small> {badge}</div>'
        photo = f'<figure>{img(photo_path(r), "photo")}<figcaption>{"Your photo (old)" if photo_path(r) else "Hidden: not in the page photo"}</figcaption></figure>'
    else:
        head = f'<div class="slot">Slot {r["slot"]} (row {r.get("row")}, col {r.get("col")}){stack} {badge}</div>'
        photo = f'<figure>{img(photo_path(r), "photo")}<figcaption>Your photo</figcaption></figure>'
    if t != "card":
        return (f'<div class="cell other" id="{paths.anchor(r)}">{head}<div class="imgs">{photo}</div>'
                f'<div class="meta"><b>{e(t).replace("_", " ").title()}</b><br>{e(r.get("notes"))}</div></div>')
    cp = clean_path(r)
    clean = f'<figure>{img(cp, "clean")}<figcaption>Reference image</figcaption></figure>'
    atk = r.get("attacks")
    if isinstance(atk, list):
        atk = "; ".join(map(str, atk))
    why = f'<div class="why">⚠ {e(r.get("unclear_reason"))}</div>' if r.get("unclear_reason") else ""
    res = f'<div class="notes">🔎 Web check: {e(r.get("resolution_notes"))}</div>' if r.get("resolution_notes") else ""
    refn = f'<div class="why">🖼 {e(r.get("reference_note"))}</div>' if r.get("reference_note") else ""
    hd = _HD.for_slot(r)  # spoiler: folded, at the very bottom of the card
    spoiler = (f'<details class="spoiler"><summary>Spoiler: reveal the {e(hd["title"])}</summary><p>{e(hd["text"])}</p>'
               f'<a href="../../../menagerie/{e(hd["path"])}" target="_blank"><img loading="lazy" src="../../../menagerie/{e(hd["path"])}" alt="{e(hd["title"])} marked"></a></details>') if hd else ""
    return f'''<div class="cell{" behind" if paths.stack_n(r) > 1 else ""}" id="{paths.anchor(r)}">{head}<div class="imgs">{photo}{clean}</div>
<div class="meta"><b>{e(_label(r))}</b> <span class="lang">{e(r.get("language"))}</span>
<table>
<tr><th>Links</th><td>{links_row(r)}</td></tr>
{lookup_row(r)}<tr><th>Printed name</th><td>{e(r.get("card_name_printed"))}</td></tr>
{('<tr><th>Illustrator</th><td><a href="../../../illustrators/' + e(_ill.slug(r.get("illustrator"))) + '.html">' + e(_ill.display(_REG, r.get("illustrator"))) + '</a></td></tr>') if r.get("illustrator") else ""}
{('<tr><th>Pokémon</th><td><a href="../../../pokemon/lines/' + _LINES[paths.slot_key(_ALBUM_ID, r)][0] + '.html">' + e(_LINES[paths.slot_key(_ALBUM_ID, r)][1]) + '</a></td></tr>') if paths.slot_key(_ALBUM_ID, r) in _LINES else ""}
{('<tr><th>Added</th><td>' + e(r.get("added")) + ' <small>(' + ('with the album' if r.get("added_with_album") else 'individually' + ((': ' + e(r.get("added_note"))) if r.get("added_note") else '')) + ')</small></td></tr>') if r.get("added") else ""}
{pairing_rows(r)}<tr><th>Collector no.</th><td>{e(r.get("collector_no"))} <small>{e(r.get("set_code"))}</small></td></tr>
<tr><th>Set / series</th><td>{MK.sym_html(r.get("set_group"), "../../../", 20)} <a href="{e(_set_href(r))}">{e(r.get("set_group") or r.get("set_name"))}</a> <small>{e(r.get("series"))}</small></td></tr>
<tr><th>Released</th><td><b>{e(r.get("release_date") or r.get("release_year") or "unknown")}</b></td></tr>
<tr><th>Pack / product</th><td>{e(r.get("pack_product"))}</td></tr>
<tr><th>Finish / rarity</th><td>{e(r.get("finish_rarity"))}</td></tr>
<tr><th>HP / Type</th><td>{e(r.get("hp"))} / {e(r.get("pokemon_type"))}</td></tr>
{('<tr><th>' + ('Card text' if str(r.get("language") or "").startswith("English") else 'English translation') + '</th><td>' + translation_html(r) + '</td></tr>') if r.get("translation") else ""}
<tr><th>Play data</th><td>{play_data(r)}</td></tr>
<tr><th>Attacks</th><td>{e(atk)}</td></tr>
<tr><th>Market / High (USD)</th><td><b>{money(r.get("price_market_usd"))}</b> / <b>{money(r.get("approx_high_usd"))}</b>
<small>{e(r.get("price_source"))} {e(r.get("price_notes"))}</small></td></tr>
</table>{why}{res}{refn}<div class="notes">{e(r.get("notes"))}</div>{spoiler}</div></div>'''


def by_set_html():
    from collections import defaultdict
    groups = defaultdict(list)
    for r in cards:
        groups[(r.get("release_year") or 9999, paths.group_series(r), ("Unofficial / fan-made" if paths.is_fan(r) and not paths.is_pocket_copy(r) else (r.get("set_group") or r.get("set_name") or "Unknown set")))].append(r)
    out = ['<h2 id="bysets">Grouped by year → series → set</h2>']
    years = sorted({k[0] for k in groups})
    out.append('<nav>' + " ".join(f'<a href="#y{y}">{y if y != 9999 else "Unknown"}</a>' for y in years) + '</nav>')
    for y in years:
        ycards = [r for k, v in groups.items() if k[0] == y for r in v]
        out.append(f'<h3 id="y{y}">{y if y != 9999 else "Year unknown / unofficial"} <small>— {len(ycards)} cards, high ≈ {money(sum(r["approx_high_usd"] for r in ycards if isinstance(r.get("approx_high_usd"), (int, float))))}</small></h3>')
        for k in sorted((k for k in groups if k[0] == y), key=lambda k: (k[1], k[2])):
            v = sorted(groups[k], key=lambda r: (r["page"], r["slot"]))
            hv = sum(r["approx_high_usd"] for r in v if isinstance(r.get("approx_high_usd"), (int, float)))
            out.append(f'<details open><summary><b>{e(k[2])}</b> <small>{e(k[1])} · {len(v)} card{"s" if len(v)!=1 else ""} · high ≈ {money(hv)}</small></summary><div class="mini">')
            for r in v:
                cp = clean_path(r)
                thumb = img(cp, "clean") if cp else img(photo_path(r), "photo")
                out.append(f'<div class="mc">{thumb}<div><a href="#p{r["page"]}">p{r["page"]}·s{r["slot"]}{" behind" if paths.stack_n(r) > 1 else ""}</a> <b>{e(_label(r))}</b><br>{e(r.get("collector_no"))} · {e(r.get("finish_rarity"))}<br>{money(r.get("price_market_usd"))} / {money(r.get("approx_high_usd"))}</div></div>')
            out.append('</div></details>')
    return "\n".join(out)

# stacked pockets (cards hidden behind the visible one): extra styles only on albums that have them, so other reports stay byte-identical
_STACK_CSS = " .stack{font-size:11px;background:var(--line);border-radius:4px;padding:1px 6px;margin-left:6px;font-weight:500} .behind{border-style:dashed}" if any(paths.stack_n(r) > 1 for r in rows) else ""

themes_html = '<h2>Page themes</h2><table class="l"><tr><th>Page</th><th>Theme</th></tr>' + "".join(f'<tr><td><a href="#p{p["page"]}">{p["page"]}</a></td><td>{e(page_theme(p))}</td></tr>' for p in pages) + '</table>'
parts = [f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(ALBUM_TITLE)} — Inventory</title><style>
:root{{--bg:#fafafa;--fg:#1c1c1e;--card:#fff;--line:#ddd;--muted:#666;--warn:#b45309}}
@media(prefers-color-scheme:dark){{:root{{--bg:#16161a;--fg:#eee;--card:#222228;--line:#3a3a42;--muted:#9a9aa5;--warn:#fbbf24}}}}
body{{font:14px/1.4 -apple-system,system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0;padding:0 16px 60px}}
h1,h2{{margin:.8em 0 .3em}} .sum{{display:flex;gap:24px;flex-wrap:wrap}} .sum div{{background:var(--card);border:1px solid var(--line);padding:10px 16px;border-radius:8px}}
.sum b{{font-size:20px;display:block}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(420px,1fr));gap:12px}}
.cell{{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px}}
.imgs{{display:flex;gap:8px}} figure{{margin:0;flex:1;text-align:center}} figure img{{width:100%;max-height:260px;object-fit:contain;border-radius:4px}}
figcaption{{font-size:11px;color:var(--muted)}} .noimg{{height:120px;display:flex;align-items:center;justify-content:center;color:var(--muted);border:1px dashed var(--line)}}
.slot{{font-weight:600;margin-bottom:4px}} .flag{{font-size:11px;background:var(--warn);color:#000;border-radius:4px;padding:1px 6px;margin-left:6px}}
table{{width:100%;border-collapse:collapse;margin-top:4px}} th{{text-align:left;font-weight:500;color:var(--muted);width:38%;vertical-align:top;padding:1px 4px 1px 0}} td{{padding:1px 0}}
.spoiler{{margin-top:48px;font-size:12px}} .spoiler summary{{cursor:pointer;color:var(--muted)}} .spoiler img{{max-width:100%;height:auto;border-radius:6px}} .lang{{font-size:12px;color:var(--muted)}} .why{{color:var(--warn);margin-top:4px}} .notes{{color:var(--muted);font-size:12px;margin-top:4px}} img.mk,img.sym{{vertical-align:middle;border-radius:3px}} img.sym{{background:#fff;padding:1px 2px}}
.mini{{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:8px;margin:6px 0 14px}} .mc{{display:flex;gap:8px;background:var(--card);border:1px solid var(--line);border-radius:6px;padding:6px;font-size:12px}} .mc img{{width:60px;height:84px;object-fit:contain}} .mc .noimg{{width:60px;height:84px;font-size:10px}} summary{{cursor:pointer;margin-top:6px}} h3{{margin:1em 0 .2em}} .cell{{scroll-margin-top:12px}} .cell:target{{outline:3px solid var(--warn)}} .other{{opacity:.85}}{_STACK_CSS} nav a{{margin-right:6px}} table.l{{border:1px solid var(--line)}} table.l td,table.l th{{padding:3px 8px;border-bottom:1px solid var(--line);width:auto}}
</style></head><body>
<p><a href="../../../index.html">← Whole collection</a></p><h1>{html.escape(ALBUM_TITLE)}</h1><p class="notes">{html.escape(META.get("subtitle", ""))}</p>{('<p><a href="../../../' + _cv + '" target="_blank"><img src="../../../' + _cv + '" alt="album cover" style="max-width:260px;border-radius:6px"></a></p>') if (_cv := imagepaths.cover(_ALBUM_ID)) else ""}<p class="notes">Added to the collection: {html.escape(str(META.get("added") or "unknown"))} · last updated {html.escape(str(META.get("updated") or META.get("added") or "unknown"))}{(" · " + str(sum(1 for _p in pages for _s in paths.all_slots(_p) if _s.get("added_individually"))) + " cards added individually since") if any(_s.get("added_individually") for _p in pages for _s in paths.all_slots(_p)) else ""}</p>{("<ul class=notes>" + "".join("<li>" + html.escape(str(_u.get("date"))) + (" (pages " + ", ".join(map(str, _u.get("pages") or [])) + ")" if _u.get("pages") else "") + ": " + html.escape(str(_u.get("note") or "")) + "</li>" for _u in (META.get("updates") or [])) + "</ul>") if META.get("updates") else ""}
<p>Page numbers = photo number − 1 (photo 1 is the cover). Slots are numbered left→right, top→bottom as seen in the photo. Prices are approximate raw/near-mint figures from public data (TCGplayer / Cardmarket via TCGdex &amp; pokemontcg.io); see per-card source notes.</p>
<div class="sum"><div><b>{len(pages)}</b>pages</div><div><b>{len(cards)}</b>cards</div><div><b>{len(rows)-len(cards)}</b>decorative / empty / other slots</div>
<div><b>{money(tot_m)}</b>est. total (market)</div><div><b>{money(tot_h)}</b>est. total (high)</div><div><b>{len(flagged)}</b>flagged unclear</div></div>
{themes_html}<h2>Top 15 by high value</h2><table class="l"><tr><th>Page</th><th>Slot</th><th>Card</th><th>Set</th><th>Rarity</th><th>Market</th><th>High</th></tr>''']
for r in top:
    parts.append(f'<tr><td><a href="#p{r["page"]}">{r["page"]}</a></td><td>{r["slot"]}{" (behind)" if paths.stack_n(r) > 1 else ""}</td><td><a href="#{paths.anchor(r)}">{e(_label(r))}</a> ({e(r.get("language"))})</td><td>{e(r.get("set_name"))} {e(r.get("collector_no"))}</td><td>{e(r.get("finish_rarity"))}</td><td>{money(r.get("price_market_usd"))}</td><td>{money(r.get("approx_high_usd"))}</td></tr>')
parts.append('</table><h2>Cards that need your eyes (unclear)</h2>')
if flagged:
    parts.append('<table class="l"><tr><th>Page</th><th>Slot</th><th>Best guess</th><th>Confidence</th><th>Why</th></tr>')
    for r in flagged:
        parts.append(f'<tr><td><a href="#p{r["page"]}">{r["page"]}</a></td><td>{r["slot"]}{" (behind)" if paths.stack_n(r) > 1 else ""}</td><td><a href="#{paths.anchor(r)}">{e(_label(r))} {e(r.get("collector_no"))}</a></td><td>{e(r.get("confidence"))}</td><td>{e(r.get("unclear_reason") or r.get("notes"))}</td></tr>')
    parts.append('</table>')
else:
    parts.append('<p>None flagged.</p>')
parts.append(by_set_html())
for p in pages:
    pc = [s for s in paths.all_slots(p) if s.get("slot_type") == "card"]
    pv = sum(s["approx_high_usd"] for s in pc if isinstance(s.get("approx_high_usd"), (int, float)))
    parts.append(f'<h2 id="p{p["page"]}">Page {p["page"]} — {e(page_theme(p))} <small>(photo {p.get("photo")}) — {len(pc)} cards, high ≈ {money(pv)}</small></h2>')
    if p.get("layout_notes"):
        parts.append(f'<p class="notes">{e(p["layout_notes"])}</p>')
    parts.append('<div class="grid">' + "".join(card_html(dict(s, page=p["page"])) for f in sorted(p["slots"], key=lambda s: s["slot"]) for s in [f] + [b for b in f.get("behind_cards") or [] if isinstance(b, dict)]) + '</div>')
parts.append('</body></html>')
write_if_changed(os.path.join(HERE, "index.html"), "\n".join(parts))
print(f"{len(pages)} pages, {len(cards)} cards, {len(flagged)} flagged, market US${tot_m:,.2f}, high US${tot_h:,.2f} ({_io_summary()})")
