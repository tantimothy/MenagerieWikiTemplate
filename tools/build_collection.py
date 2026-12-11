#!/usr/bin/env python3
"""Build the collection-level outputs from every source/albums/*/data/page_*.json.

  python3 tools/build_collection.py            (run from the project root; stdlib only)

Writes:
  index.html                     parent report: per-album summaries + collection-wide statistics
  index.md                       Markdown twin of index.html (readable in Obsidian or any markdown viewer)
  albums/albumN/inventory/index.md          album summary note (next to that album's index.html)
  albums/albumN/inventory/pages/page-NN.md  one note per page (cards table with images)
  albums/albumN/inventory/cards/pNN-sS-*.md one note per card, YAML properties for Dataview
  sets/*.md                      one note per set (cards across all albums)
  (Open the PROJECT ROOT as an Obsidian vault. All links are relative Markdown links.)
  collection_inventory.csv       every card of every album in one flat file

Per-album reports are built separately with tools/build_report.py <album inventory dir>.
Album titles/subtitles/covers come from source/albums/albumN/album.json.
"""
import csv, glob, html, json, os, re, sys
import build_pokemon as _BP
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
E = lambda v: html.escape("" if v is None else str(v))
NUM = (int, float)


def money(v):
    return f"US${float(v):,.2f}" if isinstance(v, NUM) else "—"


def page_theme(p):
    return _page_theme(p, _REG)


# ---------------------------------------------------------------- load
sys.path.insert(0, os.path.join(ROOT, "tools"))
import paths
import imagepaths
import hidden
import lint_data
import build_decks
import build_pokemon
import build_illustrators
import build_browse
import marks as MK
import build_sets
import build_languages
import build_cotd
import build_trainers
import build_regional
import list_unpriced
import build_price_sources
import build_connecting
import species
import trainers as _TRN
_TREG = _TRN.load()
from pagetheme import page_theme as _page_theme
from added import annotate as _annotate
from cardfacts import norm_lang, _num, _finish_tags, dup_groups, dup_kind, legal_class
import classify as _K
import illustrators as _ill_mod
import illustrators as _ill
from cardname import label as _label, plain as _plain
_ill.sync()
_REG = _ill.load()
from fileutil import write_if_changed, summary as _io_summary
for _c in lint_data.unify_illustrators(ROOT):
    print("lint:", _c)
for _t in lint_data.lint_tools(ROOT):
    print("lint:", _t)
_dups, _warns = lint_data.find_duplicates(ROOT)
for _rel, _note in _dups:
    print(f"lint: iCloud duplicate {_rel} ({_note}); run tools/clean_icloud_dupes.py")
for _aid in paths.album_ids(ROOT):
    for _c in lint_data.lint_inventory(paths.gen_dir(_aid, ROOT)):
        print("lint:", _c)
albums = []
for aid in paths.album_ids(ROOT):
    adir = os.path.join("albums", aid)
    meta_p = paths.meta_path(aid, ROOT)
    meta = json.load(open(meta_p)) if os.path.exists(meta_p) else {}
    pages = []
    for f in paths.page_files(ROOT, aid):
        pages.append(dict(json.load(open(f)), _theme_by_illustrator=bool(meta.get("theme_by_illustrator"))))
    pages.sort(key=lambda p: p["page"])
    for _pg in pages:
        _annotate(list(paths.all_slots(_pg)), meta)
    rows = []
    for p in pages:
        for s in [x for f in sorted(p["slots"], key=lambda x: x["slot"]) for x in paths.all_slots({"slots": [f]})]:  # stacked cards follow their pocket
            r = dict(s)
            r.update(page=p["page"], photo=p.get("photo"), album=aid, album_title=meta.get("title") or aid,
                     theme=page_theme(p))
            rows.append(r)
    _annotate(rows, meta)
    albums.append(dict(id=aid, dir=adir, meta=meta, title=meta.get("title") or aid, pages=pages, rows=rows,
                       cards=[r for r in rows if r.get("slot_type") == "card"]))
all_cards = [c for a in albums for c in a["cards"]]
deck_results = build_decks.build(ROOT)
pokemon_res = build_pokemon.build(ROOT)
_LM = build_pokemon.line_map(ROOT)
ill_res = build_illustrators.build(ROOT)
browse_res = build_browse.build(ROOT)
sets_res = build_sets.build(ROOT)
lang_res = build_languages.build(ROOT)
cotd_res = build_cotd.build(ROOT)
trainers_res = build_trainers.build(ROOT)
regional_res = build_regional.build(ROOT)
_SETS_INFO = build_sets.load_info()
_ILL_SLUG = {i["name"]: i["slug"] for i in ill_res["illustrators"]}
all_rows = [r for a in albums for r in a["rows"]]


def flagged(r):
    return r.get("confidence") in ("medium", "low") or r.get("slot_type") == "unclear"


def total(cs, k):
    return sum(c[k] for c in cs if isinstance(c.get(k), NUM))


def card_link(c, prefix=""):
    return f'{prefix}albums/{c["album"]}/inventory/index.html#{paths.anchor(c)}'


def clean_or_photo(c):
    return imagepaths.best(c, ROOT)


# ---------------------------------------------------------------- CSV
FIELDS = ["album", "album_title", "page", "slot", "theme", "slot_type", "subject", "card_name_printed", "language",
          "collector_no", "release_year", "release_date", "series", "set_group", "set_name", "pack_product", "illustrator",
          "finish_rarity", "hp", "pokemon_type", "price_market_usd", "approx_high_usd", "price_source", "confidence",
          "unclear_reason", "fan_made", "tcgdex_id", "regulation_mark", "legal_standard", "legal_expanded", "hp_value", "stage", "max_damage", "max_damage_text", "translation_name_en", "translation_official", "illustrator_native", "added", "added_with_album", "stack_index"]
import io as _io
_buf = _io.StringIO(newline="")
w = csv.DictWriter(_buf, fieldnames=FIELDS, extrasaction="ignore")
w.writeheader()
for r in all_rows:
    r = dict(r, illustrator_native=_ill.native_of(_REG, r.get("illustrator")))
    if isinstance(r.get("translation"), dict):
        r = dict(r, translation_name_en=r["translation"].get("name_en"), translation_official=r["translation"].get("official"))
    w.writerow(r)
write_if_changed("collection_inventory.csv", _buf.getvalue())

# ---------------------------------------------------------------- stats
lang_stats = defaultdict(lambda: [0, 0.0, 0.0])
year_stats = defaultdict(lambda: [0, 0.0, 0.0])
series_stats = defaultdict(lambda: [0, 0.0, 0.0])
set_stats = defaultdict(lambda: [0, 0.0, 0.0, set()])
rarity_stats = Counter()
subj_stats = Counter()
for c in all_cards:
    lang = norm_lang(c.get("language"))
    m, h = (c.get("price_market_usd") if isinstance(c.get("price_market_usd"), NUM) else 0), \
           (c.get("approx_high_usd") if isinstance(c.get("approx_high_usd"), NUM) else 0)
    for d, k in ((lang_stats, lang), (year_stats, c.get("release_year") or "Unknown"),
                 (series_stats, paths.group_series(c))):
        d[k][0] += 1; d[k][1] += m; d[k][2] += h
    sk = (c.get("release_year") or 9999, paths.group_series(c), build_sets.set_name_of(c))
    set_stats[sk][0] += 1; set_stats[sk][1] += m; set_stats[sk][2] += h; set_stats[sk][3].add(c["album"])
    r = re.split(r"[ ,(—-]", str(c.get("finish_rarity") or "?"))[0] or "?"
    rarity_stats[str(c.get("finish_rarity") or "Unknown")[:40]] += 1
    sub = re.sub(r"\s*[(#\[-].*$", "", str(c.get("subject") or "")).strip()
    sub = re.sub(r"\s+(ex|EX|GX|V|VMAX|VSTAR)$", "", sub)
    sub = re.sub(r"^(Mega|Radiant|Dark|Alolan|Galarian|[A-Z][a-z]*'s)\s+", "", sub)
    if sub:
        subj_stats[sub] += 1

dups = dup_groups(all_cards)


fan = [c for c in all_cards if c.get("fan_made") or c.get("set_group") == "Unofficial / fan-made"]
build_browse.fan_site(ROOT, fan)
top = sorted([c for c in all_cards if isinstance(c.get("approx_high_usd"), NUM)], key=lambda c: -c["approx_high_usd"])[:25]
tot_m, tot_h = total(all_cards, "price_market_usd"), total(all_cards, "approx_high_usd")


LEGAL_ORDER = ["Standard-legal", "Expanded only", "Casual only (not legal in Standard/Expanded)", "Unknown (no data for this print)", "Fan-made (not a real card)"]
legal_by_album = {a["id"]: Counter(legal_class(c) for c in a["cards"]) for a in albums}
legal_all = Counter(legal_class(c) for c in all_cards)
ill_stats = Counter(str(c["illustrator"]).strip() for c in all_cards if c.get("illustrator"))
eng_std = sum(1 for c in all_cards if legal_class(c) == "Standard-legal" and norm_lang(c.get("language")) == "English")
eng_exp = sum(1 for c in all_cards if legal_class(c) == "Expanded only" and norm_lang(c.get("language")) == "English")
mark_all = Counter(c.get("regulation_mark") or "none" for c in all_cards if legal_class(c) != "Fan-made (not a real card)")

# ---------------------------------------------------------------- HTML
CSS = """
:root{--bg:#fafafa;--fg:#1c1c1e;--card:#fff;--line:#ddd;--muted:#666;--accent:#2563eb;--warn:#b45309}
@media(prefers-color-scheme:dark){:root{--bg:#16161a;--fg:#eee;--card:#222228;--line:#3a3a42;--muted:#9a9aa5;--accent:#6ea0ff;--warn:#fbbf24}}
body{font:14px/1.45 -apple-system,system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0;padding:0 16px 60px;max-width:1200px;margin-inline:auto}
a{color:var(--accent)} h1,h2,h3{margin:1em 0 .3em} .muted{color:var(--muted)} small{color:var(--muted)}
.tiles{display:flex;gap:12px;flex-wrap:wrap}.tile{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:10px 16px}
.tile b{display:block;font-size:22px}
.albums{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:16px;margin-top:8px}
.album{background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden}
.album img.cover{width:100%;height:240px;object-fit:cover;display:block;background:#222}
.album .body{padding:12px 14px}.album h3{margin:.1em 0}
.album dl{display:grid;grid-template-columns:auto 1fr;gap:2px 12px;margin:8px 0}.album dt{color:var(--muted)}.album dd{margin:0}
.thumbs{display:flex;gap:6px;margin-top:6px}.thumbs img{height:90px;border-radius:3px}
table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid var(--line);padding:4px 8px;text-align:left;vertical-align:top}
th{color:var(--muted);font-weight:500}td.n,th.n{text-align:right}
.bar{display:inline-block;height:10px;background:var(--accent);border-radius:2px;vertical-align:middle}
.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:16px}
.thumb{height:56px;border-radius:3px;vertical-align:middle}
"""


def table(headers, rows, num_cols=()):
    out = ["<table><tr>" + "".join(f'<th class="{"n" if i in num_cols else ""}">{h}</th>' for i, h in enumerate(headers)) + "</tr>"]
    for r in rows:
        out.append("<tr>" + "".join(f'<td class="{"n" if i in num_cols else ""}">{v}</td>' for i, v in enumerate(r)) + "</tr>")
    out.append("</table>")
    return "".join(out)


def bar(v, mx):
    return f'<span class="bar" style="width:{int(140 * v / mx) if mx else 0}px"></span>'


def summary_by(stats, label, order=None):
    items = sorted(stats.items(), key=order or (lambda kv: -kv[1][0]))
    mx = max([v[0] for _, v in items] or [1])
    return table([label, "Cards", "", "Market", "High"],
                 [[E(k), v[0], bar(v[0], mx), money(v[1]), money(v[2])] for k, v in items], (1, 3, 4))


reg_stats = {}
for _c in all_cards:
    _k = f"Mark {_c['regulation_mark']}" if _c.get("regulation_mark") else "No mark"
    _s = reg_stats.setdefault(_k, [0, 0.0, 0.0])
    _s[0] += 1
    _s[1] += _c["price_market_usd"] if isinstance(_c.get("price_market_usd"), NUM) else 0
    _s[2] += _c["approx_high_usd"] if isinstance(_c.get("approx_high_usd"), NUM) else 0


h = [f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
     f'<title>Pokémon TCG Collection</title><style>{CSS}</style></head><body>']
h.append('<h1>Pokémon TCG Collection</h1>')
h.append(f'<p class="muted">{len(albums)} albums · generated from <code>source/albums/*/data</code> by <code>tools/build_collection.py</code>. '
         'Prices are approximate raw/near-mint figures (see each album report and the README for sources and caveats).</p>')
n_flag = sum(1 for r in all_rows if flagged(r))
h.append('<div class="tiles">' + "".join(f'<div class="tile"><b>{v}</b>{k}</div>' for k, v in [
    ("albums", len(albums)), ("pages", sum(len(a["pages"]) for a in albums)), ("cards", len(all_cards)),
    ("est. total (market)", money(tot_m)), ("est. total (high)", money(tot_h)),
    ("languages", len(lang_stats)), ("distinct sets", len(set_stats)), ("flagged unclear", n_flag)]) + '</div>')

h.append('<h2>Albums</h2><div class="albums">')
for a in albums:
    cs = a["cards"]
    cover_path = imagepaths.cover(a["id"], ROOT)
    cover = cover_path
    yrs = [c["release_year"] for c in cs if isinstance(c.get("release_year"), int)]
    langs = Counter(norm_lang(c.get("language")) for c in cs)
    themes = [page_theme(p) for p in a["pages"]]
    atop = sorted([c for c in cs if isinstance(c.get("approx_high_usd"), NUM)], key=lambda c: -c["approx_high_usd"])[:3]
    rep = f'albums/{a["id"]}/inventory/index.html'
    h.append(f'<div class="album">{f"<a href={chr(34)}{rep}{chr(34)}><img class={chr(34)}cover{chr(34)} src={chr(34)}{E(cover_path)}{chr(34)} alt={chr(34)}cover{chr(34)}></a>" if cover_path else ""}'
             f'<div class="body"><h3><a href="{rep}">{E(a["title"])}</a></h3><div class="muted">{E(a["meta"].get("subtitle"))}</div><dl>'
             f'<dt>Added</dt><dd>{E(a["meta"].get("added") or "unknown")} · updated {E(a["meta"].get("updated") or a["meta"].get("added") or "unknown")}</dd><dt>Pages</dt><dd>{len(a["pages"])}</dd><dt>Cards</dt><dd>{len(cs)} ({len(a["rows"]) - len(cs)} decorative / empty slots)</dd>'
             f'<dt>Est. value</dt><dd>{money(total(cs, "price_market_usd"))} market · {money(total(cs, "approx_high_usd"))} high</dd>'
             f'<dt>Languages</dt><dd>{E(", ".join(f"{k} {v}" for k, v in langs.most_common()))}</dd>'
             f'<dt>Years</dt><dd>{min(yrs) if yrs else "—"} – {max(yrs) if yrs else "—"}</dd>'
             f'<dt>Flagged</dt><dd>{sum(1 for r in a["rows"] if flagged(r))} unclear cards</dd>'
             f'<dt>Themes</dt><dd class="muted">{E("; ".join(dict.fromkeys(t.replace(" page", "") for t in themes))[:230])}</dd></dl>'
             f'<div class="muted">Most valuable:</div><div class="thumbs">'
             + "".join(f'<a href="{card_link(c)}" title="{E(_label(c))} {money(c.get("approx_high_usd"))}"><img src="{E(clean_or_photo(c))}"></a>' for c in atop if clean_or_photo(c))
             + '</div></div></div>')
h.append('</div>')

if cotd_res["entries"]:
    _d, _c, _t = cotd_res["entries"][0]
    h.append('<h2>Card of the day</h2><p class="muted">' + E(_d) + ' · <a href="cotd/index.html">All cards of the day (' + str(cotd_res["count"]) + ')</a></p>' + build_pokemon.cards_grid([_c], "") + build_pokemon.prose_html(_t))
_H_ALB = len(h)  # after the albums and the card of the day
h.append('<h2>Cards by rarity and finish</h2>' +
         '<p><a href="rarity/index.html"><b>Rarity and finish</b></a> (Art Rare, Special Art Rare, reverse holo, Poké Ball pattern… each explained)</p>' +
         '<div class="two"><div>' + table(["Rarity", "Cards"], [[f'<a href="rarity/r-{k}.html">{E(_K.RARITY[k][0])}</a>', browse_res["rarity"].get(k, 0)] for k in _K.RARITY_ORDER if browse_res["rarity"].get(k)], (1,)) + '</div><div>' +
         table(["Finish", "Cards"], [[f'<a href="rarity/f-{k}.html">{E(_K.FINISH[k][0])}</a>', browse_res["finish"].get(k, 0)] for k in _K.FINISH_ORDER if browse_res["finish"].get(k)], (1,)) + '</div></div>')
h.append('<h2>Cards by card mechanic</h2>' +
         '<p><a href="mechanics/index.html"><b>Card mechanics</b></a> (ex, V, VMAX, Mega, Radiant, Trainer types… each explained)</p>' +
         table(["Mechanic", "Cards"], [[f'<a href="mechanics/{k}.html">{E(_K.MECH[k][0])}</a>', browse_res["mech"].get(k, 0)] for k in _K.MECH_ORDER if browse_res["mech"].get(k)], (1,)))

_H0 = len(h)
h.append('<h2>Cards by Pokémon and evolution line</h2>' + f'<p>{pokemon_res["pokemon_cards"]} Pokémon cards in {len(pokemon_res["lines"])} evolution lines, plus {pokemon_res["trainers"]} Trainer/Energy cards (<a href="trainers/index.html">{len(trainers_res["trainers"])} Trainer characters</a>' + (f'; <a href="pokemon/regional-forms.html">{regional_res["cards"]} regional-form cards</a> (Alolan, Galarian, Hisuian, Paldean)' if regional_res["cards"] else '') + '). '
         '<a href="pokemon/index.html"><b>Browse every Pokémon by generation → evolution line → card</b></a> (searchable) · <a href="pokemon/index.md">markdown</a>.</p>' +
         table(["Largest lines", "Cards", "Market"], [[f'<a href="pokemon/lines/{E(l["slug"])}.html">{E(l["title"])}</a>', len(l["cards"]), money(l["market"])]
               for l in sorted(pokemon_res["lines"], key=lambda l: -len(l["cards"]))[:15]], (1, 2)))

_H_POK = h[_H0:]
del h[_H0:]
_h_deck = ('<h2>Deck suggestions</h2>' + (table(["Deck", "Type", "Format", "Owned", "To buy", "Est. cost to complete"],
    [[f'<a href="decks/index.html#{E(d["slug"])}">{E(d["title"])}</a>', E(", ".join(d.get("energy_type", []))), E(d.get("format")),
      f'{a["owned"]}/{a["size"]}', a["buy"], money(a["est_buy"])] for d, a in deck_results], (3, 4, 5)) +
    '<p class="muted"><a href="decks/index.html">All decks in detail</a> · source of truth: <code>decks/*.json</code></p>' if deck_results else '<p class="muted">No decks yet.</p>'))

from added import events as _events
_unpriced = list_unpriced.build()
_n_price_sites = build_price_sources.build(ROOT)
_n_pano = len(build_connecting.load(ROOT))
_ev = _events([dict(id=a["id"], title=a["title"], meta=a["meta"]) for a in albums], all_cards)
_by_id = {paths.card_id(c): c for c in all_cards}
_KIND = {"album-added": "Album added", "album-updated": "Album updated", "card-added": "Cards added"}


def activity_line(e, fmt):
    """One feed entry as HTML (fmt='html') or markdown (fmt='md'); all links are relative to the project root."""
    alb = f'albums/{e["album"]}/inventory/index.' + ("html" if fmt == "html" else "md")
    title = f'[{e["albumTitle"]}]({alb})' if fmt == "md" else f'<a href="{alb}">{E(e["albumTitle"])}</a>'
    pages = ", ".join(f"p{x}" for x in e.get("pages") or [])
    if e["kind"] == "album-added":
        txt = f"New album {title}" + (f" — {e['individual']} cards added individually since" if e.get("individual") else "")
        note = e.get("note") or ""
    elif e["kind"] == "album-updated":
        txt = f"{title} updated" + (f" ({pages})" if pages else "")
        note = e.get("note") or ""
    else:
        cs = [_by_id[i] for i in e["cardIds"] if i in _by_id]
        names = ", ".join((f"[{cell(_label(c))}]({card_file(c)})" if fmt == "md" else f'<a href="{card_link(c)}">{E(_label(c))}</a>') for c in cs)
        txt = f"{len(cs)} card{'s' if len(cs) != 1 else ''} added to {title} ({pages}): {names}"
        note = e.get("note") or ""
    return txt, note


def activity_html(evs):
    rows = []
    for e in evs:
        txt, note = activity_line(e, "html")
        rows.append(f'<li><b>{E(e["date"])}</b> <span class="muted">{E(_KIND[e["kind"]])}</span> · {txt}' + (f' <span class="muted">— {E(note)}</span>' if note else "") + "</li>")
    return "<ul>" + "".join(rows) + "</ul>"


_h_recent = ('<h2>Recent activity</h2>' + (activity_html(_ev[:10]) + f'<p class="muted"><a href="activity.html">Full activity log</a> ({len(_ev)} events): albums added, albums updated, and cards added on their own after their album.</p>' if _ev else '<p class="muted">No activity yet.</p>'))
_h_top = ('<h2>Most valuable cards across the collection</h2>' + table(
    ["", "Card", "Album · page/slot", "Set", "Rarity", "Market", "High"],
    [[f'<img class="thumb" src="{E(clean_or_photo(c))}">' if clean_or_photo(c) else "",
      f'<a href="{card_link(c)}">{E(_label(c))}</a> <small>{E(c.get("language"))}</small>',
      f'{E(c["album_title"])} · {paths.where(c)}', E(f'{c.get("set_group") or c.get("set_name")} {c.get("collector_no") or ""}'),
      E(c.get("finish_rarity")), money(c.get("price_market_usd")), money(c.get("approx_high_usd"))] for c in top], (5, 6)))

_LG = browse_res["legal"]
_lh = lambda k, ext: os.path.normpath("legality/" + build_browse.href(k, ext))
h.append('<h2>Cards by format legality</h2>' +
         '<p><a href="legality/index.html"><b>Format legality</b></a> (per print, as published by TCGdex; each format split into regulation marks and series) · '
         '<a href="regulation/index.html"><b>Regulation marks</b></a> (what the letters mean)</p>' +
         "".join(f'<h3><a href="legality/{k}.html">{E(tt)}</a> <small class="muted">({n} cards)</small></h3>' + table(["Group", "Cards"], [[(f'<a href="{_lh(gk, "html")}">{E(gt)}</a>' if gk else f'<b>{E(gt)}</b>') if not any(g is None for _, g, _ in subs) or gk is None else f'&nbsp;&nbsp;&nbsp;<a href="{_lh(gk, "html")}">{E(gt)}</a>', c] for gt, gk, c in subs], (1,)) for k, tt, n, subs in _LG["tree"]) +
         f'<p class="muted">English prints: {eng_std} Standard-legal, {eng_exp} Expanded-only; the rest are other-region prints (Japanese prints are legal in Japan: Standard by mark, Extra Regulation for older cards).</p>')

_H0 = len(h)
h.append('<h2>Illustrators</h2><p class="muted">' + f'{len(ill_stats)} illustrators credited on {sum(ill_stats.values())} cards.</p>' +
         f' <a href="illustrators/index.html"><b>Browse every illustrator and their cards</b></a> · <a href="illustrators/index.md">markdown</a>' +
         table(["Illustrator", "Native name", "Cards"], [[f'<a href="illustrators/{E(_ILL_SLUG.get(k, ""))}.html">{E(k)}</a>', E(_ill.native_of(_REG, k) or ""), v] for k, v in ill_stats.most_common(20)], (2,)))

_H_ILL = h[_H0:]
del h[_H0:]
_langhref = lambda k: 'fan/index' if k == 'fan-made' else 'languages/' + k
if _n_pano:
    h.append('<h2>Connecting art</h2><p>Cards whose artwork joins into one scene: <a href="connecting-art/index.html">the panoramas in the collection</a>.</p>')
h.append('<h2>Breakdowns</h2><div class="two"><div><h3>By language</h3><p><small><a href="languages/index.html">Browse the cards of each language</a>: ' + ' · '.join(f'<a href="{_langhref(k)}.html">{E(lang_res["titles"][k])}</a>' for k in lang_res['keys']) + '</small></p>' + summary_by(lang_stats, "Language") + '</div>'
         '<div><h3>Most-collected Pokémon</h3>' + table(["Pokémon", "Cards"], [[E(k), v] for k, v in subj_stats.most_common(20)], (1,)) + '</div></div>')

_H0 = len(h)
h.append('<h2>Cards by series</h2>' +
         f'<p>{len(set_stats)} sets in {len(sets_res["series"])} series (plus {len(sets_res["undated"])} not dated). <a href="sets/index.html"><b>Browse all sets</b></a> (grouped by series and by year, with what each set is about). Each series page splits into its sets.</p>' +
         table(["Series", "Sets", "Cards", "Market"], [[f'<a href="{"fan/index" if s == build_sets.FAN_SERIES else "sets/series/" + E(build_sets.safe(s))}.html">{E(s)}</a>', sets_res["stats"][s][0], sets_res["stats"][s][1], money(series_stats[s][1]) if s in series_stats else ""] for s in sets_res["series"]], (1, 2, 3)))
if sets_res.get("undated"):
    h.append('<h3>Not dated series</h3><p class="muted">Promos, digital sets and unofficial cards are not real series and do not follow release order, so they are listed apart.</p>' +
         table(["Series", "Sets", "Cards", "Market"], [[f'<a href="{"fan/index" if s == build_sets.FAN_SERIES else "sets/series/" + E(build_sets.safe(s))}.html">{E(s)}</a>', sets_res["stats"][s][0], sets_res["stats"][s][1], money(series_stats[s][1]) if s in series_stats else ""] for s in sets_res["undated"]], (1, 2, 3)))

h.append('<p><a href="sets/_overview/pair-cards.html"><b>Paired sets</b></a>: the matching cards of each paired set and which you own, in which finish. <a href="sets/_overview/language-check.html">Language matches to check</a> · <a href="sets/_overview/visual-themes.html">Visual page themes to verify</a>.</p>')

_H_SET = h[_H0:]
del h[_H0:]
h.append('<h2>Cards to price</h2><p><a href="unpriced_cards.html">' + f'{len(_unpriced)} cards without a price</a>: the list to price by hand.' + (f' Approved <a href="price-sources.html">price sites by region</a> ({_n_price_sites}).' if _n_price_sites else '') + '</p>')
h.append(f'<h2>Duplicates</h2><p><a href="duplicates.html">{len(dups)} cards owned more than once</a> (same set, number and language), listed on their own page.</p>')

h.append('<h2>Fan-made and unofficial cards (no value)</h2>' + f'<p>{len(fan)} cards. <a href="fan/index.html"><b>Browse the fan-made and unofficial cards</b></a> · <a href="fan/index.md">markdown</a> · <a href="fan/pocket.html">fan-made copies of mobile-game (Pocket) cards</a></p>' + (table(["Card", "Where", "Artist (printed credit)", "Notes"], [
    [f'<a href="{card_link(c)}">{E(_label(c))}</a>', f'{E(c["album_title"])} {paths.where(c)}', E(c.get("illustrator") or ""),
     E((c.get("resolution_notes") or c.get("notes") or "")[:200])] for c in fan]) if fan else '<p class="muted">None.</p>'))

h.append('<h2>Cards that still need a human look</h2>' + f'<p><a href="unclear/index.html"><b>All {sum(1 for r in all_rows if flagged(r))} unclear cards</b></a> · <a href="unclear/index.md">markdown</a></p>' + table(
    ["Album · page/slot", "Best guess", "Confidence", "Why"],
    [[f'{E(r["album_title"])} · {paths.where(r)}', f'<a href="{card_link(r)}">{E(_label(r))} {E(r.get("collector_no"))}</a>',
      E(r.get("confidence")), E((r.get("unclear_reason") or r.get("notes") or "")[:220])] for r in all_rows if flagged(r)]))
h.append('<p>Overview pages to check: <a href="sets/_overview/pair-cards.html">Paired sets</a> · <a href="sets/_overview/language-check.html">Language check</a> · <a href="sets/_overview/visual-themes.html">Visual themes</a> · <a href="sets/_overview/problem-images.html">Problem images</a></p>')
h += [_h_recent, _h_deck, _h_top]
# landing order: albums, card of the day, then evolution lines, sets, illustrators, then the rest
h[_H_ALB:_H_ALB] = _H_POK + _H_SET + _H_ILL
h.append('<p class="muted">Agent guide: <code>AGENT-GUIDE.md</code> · pipeline and schema: <code>README.md</code> · markdown/Obsidian notes sit next to each HTML report.</p></body></html>')
write_if_changed("index.html", "\n".join(h))

# ---------------------------------------------------------------- Markdown notes (Obsidian or any markdown wiki)
MARK = "generated_by: tools/build_collection.py"
written = set()


def safe(name):
    return re.sub(r"[^A-Za-z0-9]+", "-", str(name)).strip("-").lower()[:60] or "x"


def yq(v):
    return json.dumps("" if v is None else v, ensure_ascii=False)


def write(path, text):
    written.add(os.path.normpath(path))
    assert text.startswith("---\n")
    write_if_changed(path, "---\n" + MARK + "\n" + text[4:])


def play_text(s):
    yn = lambda v: "yes" if v is True else ("no" if v is False else "unknown")
    t = ((MK.reg_md(s["regulation_mark"], "../../../../", 18) or f"mark {s['regulation_mark']}") + " · " if s.get("regulation_mark") else "") + f"Standard {yn(s.get('legal_standard'))} · Expanded {yn(s.get('legal_expanded'))}"
    if s.get("stage"):
        t += f" · {s['stage']}"
    if s.get("max_damage") is not None:
        t += f" · max damage {s.get('max_damage_text') or s['max_damage']} ({s.get('max_damage_cost')} energy)"
    if s.get("retreat_cost") is not None:
        t += f" · retreat {s['retreat_cost']}"
    if s.get("weakness"):
        t += f" · weakness {s['weakness']}"
    return t + (f" ({s['stats_source']})" if s.get("stats_source") else "")


def cell(v):
    return str(v if v is not None else "").replace("|", "/").replace("\n", " ")


def subj(c):
    return re.sub(r"\s*[(#\[].*$", "", str(c.get("subject") or "card")).strip() or "card"


def card_file(c):  # path relative to project root
    return f'albums/{c["album"]}/inventory/cards/p{c["page"]:02d}-s{c["slot"]}-{safe(subj(c))}{paths.note_tail(c)}.md'


def page_file(a, p):
    return f'albums/{a["id"]}/inventory/pages/page-{p["page"]:02d}.md'


_OWN_SLOT = {}
for _c in all_cards:
    _m = re.match(r"\s*0*(\d+)\s*/", str(_c.get("collector_no") or ""))
    if _m and _c.get("slot_type") == "card":
        _OWN_SLOT.setdefault((_c.get("set_group") or "", int(_m.group(1))), _c)


def set_file(name):
    return "fan/index.md" if name == build_sets.FAN_SET else f"sets/{safe(name)}.md"


def rel(target, frm):
    return os.path.relpath(target, os.path.dirname(frm)).replace(os.sep, "/")


def set_name_of(c):
    return build_sets.set_name_of(c)


set_cards = defaultdict(list)
for a in albums:
    for c in a["cards"]:
        set_cards[set_name_of(c)].append(c)

def _last_found(s):
    m = re.search(r"(?:Was in|from) (.+?) page (\d+) slot (\d+) \(album (\d+)\)", str(s.get("added_note") or s.get("notes") or ""))
    return f"Album {m.group(4)}, {m.group(1)}, page {m.group(2)}, slot {m.group(3)}" if m else "unknown"


for a in albums:
    inv = f'albums/{a["id"]}/inventory'
    _pgs = sorted(a["pages"], key=lambda x: x["page"])
    for _i, p in enumerate(_pgs):
        pf = page_file(a, p)
        _prev, _next = (_pgs[_i - 1] if _i else None), (_pgs[_i + 1] if _i + 1 < len(_pgs) else None)
        _nav = " · ".join(x for x in (f"[← Page {_prev['page']}](page-{_prev['page']:02d}.md)" if _prev else "", f"[Page {_next['page']} →](page-{_next['page']:02d}.md)" if _next else "") if x)
        cards = [s for s in paths.all_slots(p) if s.get("slot_type") == "card"]
        L = ["---", f"album: {yq(a['title'])}", f"page: {p['page']}", f"theme: {yq(page_theme(p))}", f"cards: {len(cards)}",
             "tags: [pokemon-tcg, page]", "---", f"# {a['title']} — Page {p['page']}", "",
             f"Theme: **{page_theme(p)}** · [album note](../index.md) · [HTML report](../index.html#p{p['page']})", ""] + ([_nav, ""] if _nav else [])
        if p.get("layout_notes"):
            L += [f"> {p['layout_notes']}", ""]
        _lost = a["id"] == "album99"  # Unaccounted For: add where each card was last found (from its "Was in <album> page N slot M (album A)" note)
        L += ["| Slot | Photo | Card | Lang | Set | No. | Finish | Year | Market | High |" + (" Last found in |" if _lost else ""), "|---|---|---|---|---|---|---|---|---|---|" + ("---|" if _lost else "")]
        for s in [x for f in sorted(p["slots"], key=lambda x: x["slot"]) for x in paths.all_slots({"slots": [f]})]:
            c = dict(s, album=a["id"], page=p["page"])
            _pp = imagepaths.photo(dict(s, album=a["id"], page=p["page"]), ROOT)
            if paths.stack_n(s) > 1:  # hidden card: show its reference image, labelled as behind the pocket's visible card
                _pp = imagepaths.reference(c, ROOT) or _pp
            img = f'![\\|80](../../../../{_pp})' if _pp else ""  # pipe must be escaped inside a table cell
            _nb = len([b for b in s.get("behind_cards") or [] if isinstance(b, dict)])
            _sl = f"behind {s['slot']}" if paths.stack_n(s) > 1 else (f"{s['slot']} (+{_nb} behind)" if _nb else s["slot"])
            if s.get("slot_type") == "card":
                L.append(f'| {_sl} | {img} | [{cell(_label(s))}]({rel(card_file(c), pf)}) | {cell(s.get("language"))} | {cell(s.get("set_group"))} | {cell(s.get("collector_no"))} | {cell(s.get("finish_rarity"))} | {s.get("release_year") or ""} | {money(s.get("price_market_usd"))} | {money(s.get("approx_high_usd"))} |' + (f' {cell(_last_found(s))} |' if _lost else ""))
            else:
                L.append(f'| {s["slot"]} | {img} | *{s.get("slot_type")}* {cell(s.get("notes"))[:80]} | | | | | | | |')
        if _nav:
            L += ["", "---", _nav]
        write(pf, "\n".join(L) + "\n")
        for s in cards:
            c = dict(s, album=a["id"], page=p["page"])
            cf = card_file(c)
            _ph, _rf = imagepaths.photo(c, ROOT), imagepaths.reference(c, ROOT)
            has_ref = bool(_rf)
            fm = ["---", f"album: {yq(a['title'])}", f"page: {p['page']}", f"slot: {s['slot']}", *([f"stack_index: {paths.stack_n(s)}", f"card_id: {yq(paths.card_id(c))}"] if paths.stack_n(s) > 1 else []), f"pokemon: {yq(subj(c))}",
                  f"name_en: {yq((s.get('translation') or {}).get('name_en') or subj(c))}", f"name_printed: {yq(s.get('card_name_printed')) if s.get('card_name_printed') else 'null'}",
                  f"language: {yq(s.get('language'))}", f"collector_no: {yq(s.get('collector_no'))}", f"set: {yq(set_name_of(c))}",
                  f"series: {yq(s.get('series'))}", f"release_year: {s.get('release_year') or 'null'}", f"finish_rarity: {yq(s.get('finish_rarity'))}",
                  f"price_market_usd: {s['price_market_usd'] if isinstance(s.get('price_market_usd'), NUM) else 'null'}",
                  f"approx_high_usd: {s['approx_high_usd'] if isinstance(s.get('approx_high_usd'), NUM) else 'null'}",
                  f"regulation_mark: {yq(s['regulation_mark']) if s.get('regulation_mark') else 'null'}", f"standard_legal: {yq(s.get('legal_standard')) if s.get('legal_standard') is not None else 'null'}",
                  f"expanded_legal: {yq(s.get('legal_expanded')) if s.get('legal_expanded') is not None else 'null'}", f"hp: {s['hp_value'] if s.get('hp_value') is not None else 'null'}",
                  f"max_damage: {s['max_damage'] if s.get('max_damage') is not None else 'null'}",
                  f"illustrator: {yq(s.get('illustrator')) if s.get('illustrator') else 'null'}", f"illustrator_native: {yq(_ill.native_of(_REG, s.get('illustrator'))) if _ill.native_of(_REG, s.get('illustrator')) else 'null'}",
                  f"added: {c.get('added') or 'null'}", f"added_with_album: {'true' if c.get('added_with_album') else 'false'}", f"confidence: {yq(s.get('confidence'))}", f"origin: {'fan-made' if paths.is_fan(s) else 'official'}", f"fan_made: {'true' if paths.is_fan(s) else 'false'}", *([f"pocket_copy: {yq(_pc)}"] if (_pc := (s.get('fan_source') or {}).get('pocket_card')) else []), f"tags: [pokemon-tcg, card{', pocket-copy' if (s.get('fan_source') or {}).get('pocket_card') else ''}]", "---"]
            atk = "; ".join(map(str, s["attacks"])) if isinstance(s.get("attacks"), list) else s.get("attacks")
            body = [f"# {_label(s)}", "",
                    (f"![photo|220](../../../../{_ph}) " if _ph else "") + (f"![reference|220](../../../../{_rf})" if has_ref else ""), "",
                    f"- Location: [album](../index.md) · [page {p['page']}]({rel(page_file(a, p), cf)}) · " + (f"behind slot {s['slot']} (hidden card {paths.stack_n(s)} of the pocket, id `{paths.card_id(c)}`)" if paths.stack_n(s) > 1 else f"slot {s['slot']}") + f" · [in HTML report](../index.html#{paths.anchor(c)})",
                    *(["- Origin: **fan-made** (unofficial; not an officially printed card)"] if paths.is_fan(s) else []),
                    *([f"- Fan-made paper version of the mobile-game card **{_pc}**: the set, number and card facts above are the Pocket card's, not a printed paper card's ([all fan-made copies of Pocket cards](../../../../fan/pocket.md) · [HTML](../../../../fan/pocket.html))"] if (_pc := (s.get('fan_source') or {}).get('pocket_card')) else []),
                    f"- Printed name: {s.get('card_name_printed')} · Language: {s.get('language')}" + (f" · Illustrator: [{_ill.display(_REG, s['illustrator'])}](../../../../illustrators/{_ILL_SLUG.get(s['illustrator'], '')}.md)" if s.get("illustrator") else ""),
                    *([f"- Generation: [{build_pokemon.PL.GEN_NAMES.get(_LM[paths.card_id(c)][2], '')}](../../../../pokemon/index.md#{build_pokemon.GEN_ANCHOR(_LM[paths.card_id(c)][2])}) · [HTML](../../../../pokemon/index.html#gen{_LM[paths.card_id(c)][2]})"
                       + (f" · Regional form: [{_rf.group(1)} ({build_regional.FORMS[_rf.group(1)][0]})](../../../../pokemon/regional-forms.md#{_rf.group(1)}) · [HTML](../../../../pokemon/regional-forms.html#{_rf.group(1).lower()})" if (_rf := build_regional.PAT.match(str(s.get('subject') or ''))) else "")]
                      if paths.card_id(c) in _LM else []),
                    *([] if s.get("fan_made") or s.get("set_group") == build_sets.FAN_SET else ["- Mechanics: " + " · ".join(f"[{_K.MECH[_m][0]}](../../../../mechanics/{_m}.md) · [HTML](../../../../mechanics/{_m}.html)" for _m in _K.mechanics_of(s))]),
                    *([f"- Connecting art: [{_cg[0]['title']}](../../../../connecting-art/index.md) · [HTML](../../../../connecting-art/index.html), {build_connecting.address(*_cg)} of a {build_connecting.size_text(_cg[0])}"] if (_cg := build_connecting.find(c, ROOT)) else []),
                    *([f"- Japanese half it came from (by the Pokémon): {_hl}" if _jh[0] else f"- Japanese half: the Pokémon is in neither {_jh[1][0]} nor {_jh[1][1]} (or in both), so this card probably comes from another Japanese set"]
                      if (_jh := build_sets.japanese_half(s, ROOT)) and (_hl := (f"[{_jh[0]}]({rel(set_file(_jh[0]), cf)})" if os.path.exists(set_file(_jh[0])) else _jh[0]) if _jh[0] else "") is not None else []),
                    *([f"- Counterpart card in the other half ({_cp['confidence']} confidence): " + (f"[{_cp['name']}]({rel(card_file(_own), cf)})" if (_own := _OWN_SLOT.get((_cp['set'], int(re.match(r'\s*0*(\d+)', _cp['number']).group(1))))) else _cp['name']) + f", {_cp['number']} in " + (f"[{_cp['set']}]({rel(set_file(_cp['set']), cf)})" if os.path.exists(set_file(_cp['set'])) else _cp['set']) + (" (in your collection)" if _own else " (not in your collection)")] if (_cp := build_sets.counterpart(s, ROOT)) else []),
                    *([f"- Pair partner (matching card of the other half; the same game card in every print, but the artwork pairs only at slot {', '.join(map(str, _pp['slots']))}): {_pp['name']} in " + (f"[{_pp['set']}]({rel(set_file(_pp['set']), cf)})" if os.path.exists(set_file(_pp['set'])) else _pp['set']) + " · [all pairs and the prints you own](../../../../sets/_overview/pair-cards.md)"] if (_pp := build_sets.pair_partner(s, ROOT)) else []),
                    *([f"- Same card for play (other prints you own): " + "; ".join(f"[{_x.get('collector_no') or ''} {_BP.short_finish(_x)}]({rel(card_file(_x), cf)})" for _x in _sp2[0])] if (_sp2 := build_sets.same_prints(c, ROOT))[0] else []),
                    *([f"- Same card in other languages: " + "; ".join(f"[{_x.get('language') or ''} · {_x.get('collector_no') or ''} {_BP.short_finish(_x)}]({rel(card_file(_x), cf)})" for _x in _ol)] if (_ol := build_sets.other_language_prints(c, ROOT)) else []),
                    *([f"- Same game card in other languages, different art: " + "; ".join(f"[{_x.get('language') or ''} · {_x.get('collector_no') or ''} {_BP.short_finish(_x)}]({rel(card_file(_x), cf)}) (illus. {_x.get('illustrator') or ''})" for _x in _ola)] if (_ola := build_sets.other_language_art_prints(c, ROOT)) else []),
                    *([f"- Species line (printed under the art): {_sp}"] if (_sp := species.text(s, fmt="md", up="../../../../")) else []),
                    *([f"- Pokémon: [{_LM[paths.card_id(c)][1]}](../../../../pokemon/lines/{_LM[paths.card_id(c)][0]}.md) · [HTML](../../../../pokemon/lines/{_LM[paths.card_id(c)][0]}.html)"] if paths.card_id(c) in _LM else []),
                    *([f"- Trainer: [{_ch}](../../../../trainers/{_TRN.slug(_ch)}.md) · [HTML](../../../../trainers/{_TRN.slug(_ch)}.html)"] if (_ch := _TRN.character_of(c, _TREG)) else []),
                    f"- Number: {s.get('collector_no')} ({s.get('set_code')}) · Set: {MK.sym_md(set_name_of(c), '../../../../', 18)} [{build_sets.set_display_of(c) or '(none)'}]({rel(set_file(set_name_of(c)), cf)}) · Series: {s.get('series')}",
                    f"- Pack/product: {s.get('pack_product')} · Finish/rarity: {s.get('finish_rarity')} · Released: {s.get('release_date') or s.get('release_year')}",
                    f"- HP/Type: {s.get('hp')} / {s.get('pokemon_type')} · Attacks: {atk}",
                    f"- Added to the collection: {c.get('added') or 'unknown'} ({'with the album' if c.get('added_with_album') else 'individually' + ((': ' + str(s.get('added_note'))) if s.get('added_note') else '')})",
                    f"- Play data: {play_text(s)}",
                    f"- Value: market {money(s.get('price_market_usd'))} / high {money(s.get('approx_high_usd'))} — {s.get('price_source') or ''} {s.get('price_notes') or ''}"]
            tr = s.get("translation")
            if tr:
                english = str(s.get("language") or "").startswith("English")
                body += ["", "## Card text" if english else "## English translation", "", f"**{tr.get('name_en') or ''}**" + (" (official English text)" if tr.get("official") else f" ({tr.get('basis') or 'text read from the card'})" if paths.is_fan(s) else " (machine translation)")]
                for ab in tr.get("abilities") or []:
                    body.append(f"- Ability **{ab.get('name_en') or ab.get('name')}**: {ab.get('effect_en') or ''}")
                for at in tr.get("attacks") or []:
                    body.append(f"- **{at.get('name_en') or at.get('name')}**" + (f" {at['damage']}" if at.get("damage") else "") + (f": {at['effect_en']}" if at.get("effect_en") else ""))
                if tr.get("effect_en"):
                    body.append(f"- {tr['effect_en']}")
                if tr.get("flavor_en"):
                    body.append(f"- *“{tr['flavor_en']}”*")
                if tr.get("note"):
                    body.append(f"- {'Note' if english else 'Translation note'}: {tr['note']}")
                body.append("")
            extra = [f"- {lab}: {s[k]}" for k, lab in (("unclear_reason", "Uncertain"), ("resolution_notes", "Research notes"), ("reference_note", "Reference image"), ("notes", "Notes")) if s.get(k)]
            if extra:
                body += ["", "## Notes", ""] + extra
            if (hd := hidden.for_slot(s)):  # spoiler: a folded callout at the very bottom
                body += ["", "", "", f"> [!question]- Spoiler: reveal the {hd['title']}", f"> {hd['text']}", ">", f"> ![{hd['title']} marked](../../../../menagerie/{hd['path']})"]
            write(cf, "\n".join(fm + [""] + body) + "\n")
    cs = a["cards"]
    ai = f"{inv}/index.md"
    L = ["---", f"title: {yq(a['title'])}", f"album: {a['id']}", f"pages: {len(a['pages'])}", f"cards: {len(cs)}",
         f"market_total_usd: {total(cs, 'price_market_usd'):.2f}", f"high_total_usd: {total(cs, 'approx_high_usd'):.2f}", f"added: {a['meta'].get('added') or 'null'}", f"updated: {a['meta'].get('updated') or a['meta'].get('added') or 'null'}", "tags: [pokemon-tcg, album]", "---",
         f"# {a['title']}", "", a["meta"].get("subtitle", ""), "", f"Added to the collection: {a['meta'].get('added') or 'unknown'} · last updated {a['meta'].get('updated') or a['meta'].get('added') or 'unknown'}" + (f" · {sum(1 for c in cs if c.get('added_individually'))} cards added individually since" if any(c.get('added_individually') for c in cs) else ""), ""]
    cp = imagepaths.cover(a["id"], ROOT)
    if cp:
        L += [f"![cover|260](../../../{cp})", ""]
    L += [f"- [HTML report](index.html) · [Collection](../../../index.md)",
          f"- {len(cs)} cards on {len(a['pages'])} pages · market {money(total(cs, 'price_market_usd'))} / high {money(total(cs, 'approx_high_usd'))}", "",
          ""]
    # ---- the same sections as the HTML report (summary, top 15, unclear cards, year -> series -> set, page themes)
    def _thumb(c):
        ip = imagepaths.best(c, ROOT)
        return f"![\\|60](../../../{ip})" if ip else ""

    def _loc(c):
        return f"[{paths.where(c)}](pages/page-{c['page']:02d}.md)"

    _flag = [r for r in a["rows"] if r.get("confidence") in ("medium", "low") or r.get("slot_type") == "unclear"]
    L += ["## Summary", "", "| Pages | Cards | Other slots | Market | High | Flagged |", "|---:|---:|---:|---:|---:|---:|",
          f"| {len(a['pages'])} | {len(cs)} | {len(a['rows']) - len(cs)} | {money(total(cs, 'price_market_usd'))} | {money(total(cs, 'approx_high_usd'))} | {len(_flag)} |", ""]
    L += ["## Pages and themes", ""]
    for p in a["pages"]:
        pcs = [x for x in paths.all_slots(p) if x.get("slot_type") == "card"]
        L.append(f"- [Page {p['page']}](pages/page-{p['page']:02d}.md) — {page_theme(p)} · {len(pcs)} card{'s' if len(pcs) != 1 else ''}")
    L.append("")
    if a["meta"].get("updates"):
        L += ["## Updates", ""] + [f"- **{u.get('date')}**" + (f" (pages {', '.join(map(str, u['pages']))})" if u.get("pages") else "") + f": {u.get('note') or ''}" for u in a["meta"]["updates"]] + [""]
    _top = sorted([c for c in cs if isinstance(c.get("approx_high_usd"), NUM)], key=lambda c: -c["approx_high_usd"])[:15]
    L += ["## Top 15 by high value", "", "| | Card | Where | Set | Rarity | Market | High |", "|---|---|---|---|---|---:|---:|"]
    for c in _top:
        L.append(f"| {_thumb(c)} | [{cell(_label(c))}]({rel(card_file(c), ai)}) ({cell(c.get('language'))}) | {_loc(c)} | {cell(c.get('set_group') or c.get('set_name'))} {cell(c.get('collector_no'))} | {cell(c.get('finish_rarity'))} | {money(c.get('price_market_usd'))} | {money(c.get('approx_high_usd'))} |")
    L += ["", "## Cards that need your eyes (unclear)", ""]
    if _flag:
        L += ["| Where | Best guess | Confidence | Why |", "|---|---|---|---|"]
        for r in _flag:
            L.append(f"| {_loc(r)} | " + (f"[{cell(_label(r))} {cell(r.get('collector_no'))}]({rel(card_file(r), ai)})" if r.get("slot_type") == "card" else cell(r.get("slot_type"))) + f" | {cell(r.get('confidence'))} | {cell((r.get('unclear_reason') or r.get('notes') or '')[:200])} |")
    else:
        L.append("None flagged.")
    _g = defaultdict(list)
    for c in cs:
        _g[(c.get("release_year") or 9999, paths.group_series(c), set_name_of(c))].append(c)
    L += ["", "## Grouped by year → series → set", ""]
    for y in sorted({k[0] for k in _g}):
        yc = [c for k, v in _g.items() if k[0] == y for c in v]
        L += [f"### {y if y != 9999 else 'Year unknown / unofficial'} — {len(yc)} cards, high {money(total(yc, 'approx_high_usd'))}", ""]
        for k in sorted((k for k in _g if k[0] == y), key=lambda k: (k[1], k[2])):
            v = sorted(_g[k], key=lambda c: (c["page"], c["slot"]))
            L += [f"**[{k[2]}]({rel(set_file(k[2]), ai)})** — {k[1]} · {len(v)} card{'s' if len(v) != 1 else ''} · high {money(total(v, 'approx_high_usd'))}", "",
                  "| | Card | No. | Finish | Where | Market |", "|---|---|---|---|---|---:|"]
            for c in v:
                L.append(f"| {_thumb(c)} | [{cell(_label(c))}]({rel(card_file(c), ai)}) | {cell(c.get('collector_no'))} | {cell(c.get('finish_rarity'))} | {_loc(c)} | {money(c.get('price_market_usd'))} |")
            L.append("")
    write(ai, "\n".join(L) + "\n")

_PAIRS = build_sets.load_pairs(ROOT)
for sname, cs in set_cards.items():
    if sname == build_sets.FAN_SET:
        continue   # the fan/ index stands in for this set's page
    sf = set_file(sname)
    c0 = cs[0]
    L = ["---", f"set: {yq(sname)}", f"series: {yq(c0.get('series'))}", f"release_year: {c0.get('release_year') or 'null'}", f"cards: {len(cs)}", "tags: [pokemon-tcg, set]", "---",
         f"# {MK.sym_md(sname, '../', 28)} {sname}".replace("#  ", "# "), "", f"Series: [{c0.get('series')}](series/{build_sets.safe(c0.get('series') or 'Other')}.md) · Released: {c0.get('release_date') or c0.get('release_year') or 'unknown'} · [Collection](../index.md)", "",
         "| Card | Number | Finish | Where | Market |", "|---|---|---|---|---|"]
    if _SETS_INFO.get(sname, {}).get("about"):
        L[L.index("| Card | Number | Finish | Where | Market |"):L.index("| Card | Number | Finish | Where | Market |")] = ["**About this set:** " + _SETS_INFO[sname]["about"], "", *[f"{_pm}  " for _ph, _pm in build_sets.pair_links(sname, _PAIRS, {n_: build_sets.safe(n_) for n_ in set_cards if n_ != build_sets.FAN_SET})], *([""] if build_sets.pair_links(sname, _PAIRS, {}) else []), *([f"**Play style compared with its pair:** {_SETS_INFO[sname]['vs_pair']}", ""] if _SETS_INFO[sname].get("vs_pair") else []), "[HTML page](" + build_sets.safe(sname) + ".html)", ""]
    for c in sorted(cs, key=build_sets.collector_key):
        L.append(f"| [{cell(_label(c))}]({rel(card_file(c), sf)}) | {cell(c.get('collector_no'))} {MK.reg_md(c.get('regulation_mark'), '../', 16, table=True)} | {cell(c.get('finish_rarity'))} | {cell(c['album_title'])} {paths.where(c)} | {money(c.get('price_market_usd'))} |")
    write(sf, "\n".join(L) + "\n")

L = ["---", "title: Collection", "tags: [pokemon-tcg, index]", "---", "# Pokémon TCG Collection", "",
     f"{len(albums)} albums · {len(all_cards)} cards · est. market {money(tot_m)} / high {money(tot_h)} · [HTML dashboard](index.html) · [Agent guide](AGENT-GUIDE.md) · [Pipeline & schema](README.md) · [Dataview examples](dataview-examples.md)", "",
     "## Albums", ""]
for a in albums:
    L.append(f"- [{a['title']}](albums/{a['id']}/inventory/index.md) — added {a['meta'].get('added') or 'unknown'}, {len(a['cards'])} cards, {len(a['pages'])} pages, market {money(total(a['cards'], 'price_market_usd'))} · [HTML](albums/{a['id']}/inventory/index.html)")
if cotd_res["entries"]:
    _d, _c, _t = cotd_res["entries"][0]
    _ip = build_pokemon.img(_c)
    L += ["", "## Card of the day", "", f"{_d} · [All cards of the day ({cotd_res['count']})](cotd/index.md) · [HTML](cotd/index.html)", "",
          f"[{_label(_c)}]({build_pokemon.card_note(_c)})" + (f" ![\\|120]({_ip})" if _ip else ""), "", _t, ""]

L += ["", "## Cards by rarity and finish", "", "[Rarity and finish](rarity/index.md) · [HTML](rarity/index.html)", ""]
L += [f"- [{_K.RARITY[k][0]}](rarity/r-{k}.md): {browse_res['rarity'][k]}" for k in _K.RARITY_ORDER if browse_res["rarity"].get(k)]
L += [f"- [{_K.FINISH[k][0]}](rarity/f-{k}.md): {browse_res['finish'][k]}" for k in _K.FINISH_ORDER if browse_res["finish"].get(k)]
L += ["", "## Cards by card mechanic", "", "[Card mechanics](mechanics/index.md) · [HTML](mechanics/index.html)", ""]
L += [f"- [{_K.MECH[k][0]}](mechanics/{k}.md): {browse_res['mech'][k]}" for k in _K.MECH_ORDER if browse_res["mech"].get(k)]
_M0 = len(L)
L += ["", "## Cards by Pokémon and evolution line", "",
      f"{pokemon_res['pokemon_cards']} Pokémon cards in {len(pokemon_res['lines'])} evolution lines + {pokemon_res['trainers']} Trainer/Energy cards: [index](pokemon/index.md) · [HTML](pokemon/index.html) · [Trainers](trainers/index.md)" + (f" · [Regional forms](pokemon/regional-forms.md) ({regional_res['cards']} cards) · [HTML](pokemon/regional-forms.html)" if regional_res["cards"] else "") + ". Largest lines:", ""]
for _l in sorted(pokemon_res["lines"], key=lambda l: -len(l["cards"]))[:10]:
    L.append(f"- [{_l['title']}](pokemon/lines/{_l['slug']}.md) — {len(_l['cards'])} cards")
_M_POK = L[_M0:]
del L[_M0:]
L += ["", "## Cards by format legality", "", "[Format legality](legality/index.md) · [HTML](legality/index.html) · [Regulation marks](regulation/index.md) · [HTML](regulation/index.html)", ""]
for _k, _tt, _n, _subs in _LG["tree"]:
    L += [f"**[{_tt}](legality/{_k}.md)** ({_n} cards)", ""] + [(f"- [{_gt}]({_lh(_gk, 'md')}): {_c} cards" if _gk else f"- **{_gt}** ({_c} cards)") if not any(g is None for _, g, _ in _subs) or _gk is None else f"  - [{_gt}]({_lh(_gk, 'md')}): {_c} cards" for _gt, _gk, _c in _subs] + [""]
L += [f"- English prints: {eng_std} Standard-legal, {eng_exp} Expanded-only (Japanese prints are legal in Japan, not at English-language events)"]
_M0 = len(L)
L += ["", f"## Illustrators ({len(ill_stats)} credited)", ""] + [f"- [{_ill.display(_REG, k)}](illustrators/{_ILL_SLUG.get(k, '')}.md): {v}" for k, v in ill_stats.most_common(20)] + ["- [All illustrators](illustrators/index.md) · [HTML](illustrators/index.html)"]
_M_ILL = L[_M0:]
del L[_M0:]
if _n_pano:
    L += ["", "## Connecting art", "", "Cards whose artwork joins into one scene: [the panoramas in the collection](connecting-art/index.md) · [HTML](connecting-art/index.html)"]
L += ["", "## By language", "", "[Cards by language](languages/index.md) · [HTML](languages/index.html)", ""] + [f"- {k}: {v[0]} cards, market {money(v[1])}" for k, v in sorted(lang_stats.items(), key=lambda kv: -kv[1][0])]
_M0 = len(L)
L += ["", "## Cards by series", "", f"{len(set_cards)} sets in {len(sets_res['series'])} series (plus {len(sets_res['undated'])} not dated): [all series and sets](sets/index.md) · [HTML](sets/index.html)"] + [f"- [{s}]({'fan/index' if s == build_sets.FAN_SERIES else 'sets/series/' + build_sets.safe(s)}.md): {sets_res['stats'][s][0]} sets, {sets_res['stats'][s][1]} cards" for s in sets_res["series"]]
if sets_res.get("undated"):
    L += ["", "Not dated series (promos, digital sets and unofficial cards: not real series, no release order):"] + [f"- [{s}]({'fan/index' if s == build_sets.FAN_SERIES else 'sets/series/' + build_sets.safe(s)}.md): {sets_res['stats'][s][0]} sets, {sets_res['stats'][s][1]} cards" for s in sets_res["undated"]]
def _dup_name(v):
    return _plain(v[0])


L += ["", "[Paired sets](sets/_overview/pair-cards.md): the matching cards of each paired set and which you own, in which finish · [HTML](sets/_overview/pair-cards.html) · [Language matches to check](sets/_overview/language-check.md) · [Visual page themes to verify](sets/_overview/visual-themes.md)"]
_M_SET = L[_M0:]
del L[_M0:]
L += ["", "## Cards to price", "", f"[{len(_unpriced)} cards without a price](unpriced_cards.md) · [HTML](unpriced_cards.html)" + (" · [price sites by region](price-sources.md) · [HTML](price-sources.html)" if _n_price_sites else "")]
L += ["", "## Duplicates", "", f"{len(dups)} cards owned more than once (same set, number and language): [duplicates list](duplicates.md) · [HTML](duplicates.html)"]
L += ["", "## Fan-made and unofficial cards", "", f"{len(fan)} cards (no market value): [browse them](fan/index.md) · [HTML](fan/index.html) · [copies of mobile-game (Pocket) cards](fan/pocket.md)"]
_unclear = [r for r in all_rows if flagged(r)]
os.makedirs("unclear", exist_ok=True)
_UM = ["---", MARK, "title: Cards that need a human look", "tags: [pokemon-tcg, index]", f"cards: {len(_unclear)}", "---", "# Cards that need a human look", "",
       f"{len(_unclear)} cards with medium or low confidence (set, number or artwork not fully verified), or pockets marked unclear. "
       "[Collection](../index.md) · [HTML view](index.html)", "", "| Card | Where | Confidence | Why |", "|---|---|---|---|"]
for r in _unclear:
    _nm = f"[{cell(_label(r))}](../{card_file(r)})" if r.get("slot_type") == "card" else cell(_label(r))
    _UM.append(f"| {_nm} | {cell(r['album_title'])} {paths.where(r)} | {cell(r.get('confidence') or '')} | {cell((r.get('unclear_reason') or r.get('notes') or '')[:220])} |")
write_if_changed("unclear/index.md", "\n".join(_UM) + "\n")
write_if_changed("unclear/index.html", build_pokemon.html_page("Cards that need a human look", '<a href="../index.html">← Whole collection</a> · <a href="index.md">markdown version</a>',
    f'<h1>Cards that need a human look</h1><p class="muted">{len(_unclear)} cards with medium or low confidence, or pockets marked unclear.</p>' + table(
    ["Album · page/slot", "Best guess", "Confidence", "Why"],
    [[f'{E(r["album_title"])} · {paths.where(r)}', f'<a href="../{card_link(r)}">{E(_label(r))} {E(r.get("collector_no"))}</a>',
      E(r.get("confidence")), E((r.get("unclear_reason") or r.get("notes") or "")[:220])] for r in _unclear])))
L += ["", "## Needs a human look", "", f"- {len(_unclear)} unclear cards: [list](unclear/index.md) · [HTML](unclear/index.html). Also via the `confidence` property (`medium`/`low`) on card notes.", ""]
L += ["- Overview pages to check: [Paired sets](sets/_overview/pair-cards.md) · [Language check](sets/_overview/language-check.md) · [Visual themes](sets/_overview/visual-themes.md) · [Problem images](sets/_overview/problem-images.md)", ""]
if _ev:
    L += ["", "## Recent activity", ""] + [f"- **{e['date']}** {_KIND[e['kind']]} · " + activity_line(e, 'md')[0] + (f" — {activity_line(e, 'md')[1]}" if activity_line(e, 'md')[1] else "") for e in _ev[:10]] + ["", "[Full activity log](activity.md) · [HTML](activity.html)"]
L += ["", "## Deck suggestions", ""]
for _d, _a in deck_results:
    L.append(f"- [{_d['title']}](decks/{_d['slug']}.md) — {', '.join(_d.get('energy_type', []))}, owned {_a['owned']}/{_a['size']}, ≈ {money(_a['est_buy'])} to complete")
L += ["- [All decks](decks/index.md) · [HTML](decks/index.html)"]
L += ["", "## Top 25 by high value", "", "| Card | Where | Set | Market | High |", "|---|---|---|---|---|"]
for c in top:
    L.append(f"| [{cell(_label(c))}]({card_file(c)}) | {cell(c['album_title'])} {paths.where(c)} | {cell(set_name_of(c))} | {money(c.get('price_market_usd'))} | {money(c.get('approx_high_usd'))} |")
_DV = ["---", "title: Dataview examples", "tags: [pokemon-tcg, index]", "---", "# Dataview examples (needs the Dataview plugin)", "", "[Collection](index.md)", "",
      "Every card note (`cards/*.md`) has YAML properties and the tag `card`; every deck note has the tag `deck`. Paste a block into any note.", "",
      "**Most valuable cards**", "", "```dataview", "TABLE pokemon, set, release_year, price_market_usd AS market, approx_high_usd AS high", 'FROM #card WHERE price_market_usd > 5', "SORT price_market_usd DESC", "```", "",
      "**Cards and value per album**", "", "```dataview", "TABLE length(rows) AS cards, round(sum(filter(rows.price_market_usd, (x) => typeof(x) = \"number\")), 2) AS market", "FROM #card GROUP BY album", "```", "",
      "**English Standard-legal cards, strongest HP first**", "", "```dataview", "TABLE pokemon, set, regulation_mark AS mark, hp, max_damage", 'FROM #card WHERE standard_legal = true AND language = "English" AND hp', "SORT hp DESC", "```", "",
      "**Non-English cards with both names**", "", "```dataview", "TABLE name_en, name_printed, language, set", 'FROM #card WHERE language != "English" AND fan_made = false', "SORT language ASC", "```", "",
      "**Cards per illustrator (native name when known)**", "", "```dataview", "TABLE length(rows) AS cards, rows.illustrator_native[0] AS native", "FROM #card WHERE illustrator GROUP BY illustrator", "SORT length(rows) DESC", "```", "",
      "**Cards owned more than once (same set and number)**", "", "```dataview", "TABLE length(rows) AS copies, rows.file.link AS where", 'FROM #card WHERE collector_no GROUP BY set + " " + collector_no AS card', "WHERE length(rows) > 1", "```", "",
      "**Cards that need a human look**", "", "```dataview", "TABLE pokemon, album, page, slot, confidence", 'FROM #card WHERE confidence != "high"', "SORT confidence ASC", "```", "",
      "**Decks: what is left to buy**", "", "```dataview", "TABLE format, cards_owned AS owned, cards_to_buy AS to_buy, est_buy_usd AS cost", "FROM #deck", "SORT est_buy_usd ASC", "```", ""]
write("dataview-examples.md", "\n".join(_DV) + "\n")
_i = L.index("## Cards by rarity and finish") - 1  # the blank line before the heading
L[_i:_i] = _M_POK + _M_SET + _M_ILL
write("index.md", "\n".join(L) + "\n")

_AM = ["---", "title: Activity log", "tags: [pokemon-tcg, index]", "---", "# Activity log", "",
       "Albums added, albums updated, and cards added on their own after their album (newest first). Source: `added`, `updated`, `updates` in `source/albums/*/album.json` and `added` on card slots (README §20). [Collection](index.md) · [HTML](activity.html)", ""]
for e in _ev:
    _t, _n = activity_line(e, "md")
    _AM.append(f"- **{e['date']}** {_KIND[e['kind']]} · {_t}" + (f" — {_n}" if _n else ""))
_n_pano = build_connecting.build(all_cards, card_file, card_link, lambda c: imagepaths.best(c, ROOT), lambda n: _ILL_SLUG.get(n, ""), ROOT)
_DM = ["---", "title: Duplicates", "tags: [pokemon-tcg, index]", f"cards: {len(dups)}", "---", "# Duplicates", "",
       f"{len(dups)} cards owned more than once (same set, number and language), same-finish copies first. [Collection](index.md) · [HTML](duplicates.html)", ""]
for k, v in sorted(dups.items(), key=lambda kv: (dup_kind(kv[1]) != "same finish", kv[0][0])):
    _DM.append(f"- {_dup_name(v)} — {k[0]} {k[1]} [{k[2]}], {len(v)} copies, {dup_kind(v)}: " + "; ".join(f"[{cell(c['album_title'])} {paths.where(c)}]({card_file(c)})" for c in v))
write("duplicates.md", "\n".join(_DM) + "\n")
_dh = (table(["Card", "Set / number", "Language", "Copies", "Kind", "Where (finish)"],
             [[E(_plain(v[0])), E(f"{k[0]} {k[1]}"), E(k[2]), len(v), E(dup_kind(v)),
               ", ".join(f'<a href="{card_link(c)}">{E(c["album_title"])} {paths.where(c)}</a> <small>({E(str(c.get("finish_rarity") or "")[:28])})</small>' for c in v)]
              for k, v in sorted(dups.items(), key=lambda kv: (dup_kind(kv[1]) != "same finish", -len(kv[1]), kv[0][0]))], (3,)) if dups else '<p class="muted">None.</p>')
write_if_changed("duplicates.html", build_pokemon.html_page("Duplicates", '<a href="index.html">← Whole collection</a> · <a href="duplicates.md">markdown version</a>',
    f'<h1>Duplicates</h1><p class="muted">{len(dups)} cards owned more than once: same set, number and language.</p>' + _dh))
import entry_chart as _ec
_chart = _ec.counts(all_cards)
_AM[8:8] = [f"## Cards added by date", "", _ec.intro(_chart), "", "![Cards added by date](activity-chart.svg)", "", _ec.md_table(_chart), "", "## Events", ""] if _chart["days"] else []
write_if_changed("activity-chart.svg", _ec.svg(_chart) + "\n" if _chart["days"] else "")
write("activity.md", "\n".join(_AM) + "\n")
write_if_changed("activity.html", build_pokemon.html_page("Activity log", '<a href="index.html">← Whole collection</a> · <a href="activity.md">markdown version</a>',
    "<h1>Activity log</h1><p class=\"muted\">Albums added, albums updated, and cards added on their own after their album (newest first).</p>" + (('<h2>Cards added by date</h2><p class="muted">' + E(_ec.intro(_chart)) + "</p>" + _ec.svg(_chart) + "<h2>Events</h2>") if _chart["days"] else "") + activity_html(_ev)))

# remove stale generated notes (only files carrying our marker; hand-written notes are never touched), incl. the old wiki/ layout
stale = glob.glob("albums/*/inventory/pages/*.md") + glob.glob("albums/*/inventory/cards/*.md") + glob.glob("sets/*.md") + glob.glob("wiki/**/*.md", recursive=True)
for f in stale:
    if os.path.normpath(f) not in written and MARK in open(f).read(400):
        os.remove(f)
for d in sorted(glob.glob("wiki/**/", recursive=True), reverse=True):
    try:
        os.rmdir(d)
    except OSError:
        pass
try:
    os.rmdir("wiki")
except OSError:
    pass

import subprocess as _sp
_r = _sp.run([sys.executable, os.path.join(ROOT, "tools", "export_app.py")], capture_output=True, text=True)
if _r.returncode != 0:
    print("WARNING: export_app.py failed:", (_r.stderr or _r.stdout)[-300:])
_r = _sp.run([sys.executable, os.path.join(ROOT, "tools", "check_app_format.py")], capture_output=True, text=True)
if _r.returncode != 0:
    print("WARNING: menagerie/collection.json breaks the app input contract (APP-FORMAT.md):\n" + _r.stdout[-800:])  # menagerie/collection.json for the iOS app
print(f"{len(albums)} albums, {len(all_cards)} cards; index.html + collection_inventory.csv + {len(written)} markdown notes; "
      f"market {money(tot_m)} high {money(tot_h)}; {_io_summary()}")
