#!/usr/bin/env python3
"""Group the whole collection by Pokémon and evolution line.

  python3 tools/build_pokemon.py        (also run by build_collection.py; stdlib only, no network)

Hierarchy:  generation  ->  evolution line  ->  Pokémon (stage)  ->  cards
Reads : source/albums/*/data/page_N.json, pokemon_lines.json (reference data, see tools/pokemon_lines.py)
Writes: pokemon/index.html            every generation/line/Pokémon with thumbnails (collapsible, searchable)
        pokemon/index.md              generation sections linking to the per-line notes
        pokemon/lines/<slug>.md       one generated note per evolution line (Obsidian or any markdown wiki)
Cards of the same Pokémon in any language/set/album sit together; fan-made cards are left out (they are not real prints).
"""
import glob, html, json, os, re, sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
import imagepaths
from fileutil import write_if_changed
import pokemon_lines as PL
from cardname import label as _label
import marks as MK
import species as SP

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = "generated_by: tools/build_pokemon.py"
E = lambda v: html.escape("" if v is None else str(v))


def prose_html(text):
    """Paragraphs (blank-line separated) with **bold** from a source text field."""
    return "".join("<p>" + re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", E(par)) + "</p>" for par in str(text).split("\n\n") if par.strip())


def lore_map():
    """source/pokemon_lore.json: {first Pokédex number of the line (4 digits): text}, optional."""
    f = paths.ref_file("pokemon_lore.json", ROOT)
    return json.load(open(f)) if os.path.exists(f) else {}
NUM = (int, float)


# What each TCG (energy) type means; shown at the top of every pokemon/types/<type> page and under its heading on by-type.
TYPE_ABOUT = {
    "Grass": "Grass-type cards cover plant, forest and most bug Pokémon, and are powered by Grass Energy. They lean on healing, status effects such as Poison and Sleep, and Energy acceleration. In most eras they are weak to Fire.",
    "Fire": "Fire-type cards are powered by Fire Energy and are known for heavy damage, often paid for by discarding Energy. They are strong against Grass and Metal in play and are usually weak to Water.",
    "Water": "Water-type cards are powered by Water Energy and are the biggest type in the game. They are flexible, with Energy movement, healing, bench damage and card draw. Most are weak to Lightning.",
    "Lightning": "Lightning-type cards are powered by Lightning Energy and focus on fast attacks, Energy acceleration and Paralysis. Most are weak to Fighting.",
    "Psychic": "Psychic-type cards are powered by Psychic Energy and use damage counters, bench damage, disruption and status effects such as Confusion. Since Fairy-type Pokémon left the TCG, many of them are Psychic too.",
    "Fighting": "Fighting-type cards are powered by Fighting Energy and are the physical hitters, with high damage, bonuses for damage taken and Stadium or Tool support. They are often weak to Grass or Psychic depending on the era.",
    "Darkness": "Darkness-type cards are powered by Darkness Energy and favour tricks: discarding the opponent's cards, Poison, trapping and punishing damage. The type also holds many Pokémon that are Poison or Dark in the video games. Most are weak to Fighting (older cards: Grass).",
    "Metal": "Metal-type cards are powered by Metal Energy and are the defensive type, with high HP, damage reduction and resistance to Psychic or Grass. They are usually weak to Fire.",
    "Dragon": "Dragon-type cards are a type of their own. Their attack costs are usually paid with two other kinds of Energy (for example Water and Lightning), and most Dragons have no weakness. Dragon was dropped as a card type for a few years and returned with Scarlet & Violet.",
    "Fairy": "Fairy-type cards were part of the TCG from the XY era (2014) to Sword & Shield (2020), powered by Fairy Energy and weak to Metal. Newer Fairy-type Pokémon are printed as Psychic cards.",
    "Colorless": "Colorless-type cards, the Normal-type Pokémon of the video games, are powered by any Energy and most are weak to Fighting. Colorless in an attack cost can also be paid by any Energy type.",
    "Unknown": "The type printed on these cards is not recorded in the inventory, so they are listed here until it is filled in.",
}

def money(v):
    return f"US${v:,.2f}" if isinstance(v, NUM) else "—"


def slug(s):
    return re.sub(r"[^A-Za-z0-9]+", "-", str(s)).strip("-").lower()[:70] or "x"


def load_cards(root=ROOT):
    cards = []
    for f in sorted(paths.page_files(root)):
        if not re.search(r"page_\d+\.json$", f):
            continue
        album = paths.album_of(f)
        try:
            title = json.load(open(paths.meta_path(album, root))).get("title") or album
        except OSError:
            title = album
        for s in paths.all_slots(json.load(open(f))):
            if s.get("slot_type") == "card" and not s.get("fan_made") and s.get("set_group") != "Unofficial / fan-made":
                cards.append(dict(s, album=album, album_title=title))
    return cards


def card_note(c):
    subj = re.sub(r"\s*[(#\[].*$", "", str(c.get("subject") or "")).strip() or "card"
    return f"albums/{c['album']}/inventory/cards/p{c['page']:02d}-s{c['slot']}-{slug(subj)[:60]}{paths.note_tail(c)}.md"


def img(c, root=ROOT):
    return imagepaths.best(c, root)


LANG = {"Japanese": "JP", "Korean": "KR", "Simplified Chinese": "CN", "Traditional Chinese": "TW", "Thai": "TH"}


def lang_tag(c):
    l = re.sub(r"\s*\(.*$", "", c.get("language") or "")
    return "" if not l or l.startswith("English") else LANG.get(l, l)


def no_text(c):
    """The number shown for a card: for a fan-made copy of a mobile-game (Pocket) card, the original it copies; else the collector number."""
    pc = (c.get("fan_source") or {}).get("pocket_card") if isinstance(c.get("fan_source"), dict) else None
    return ("copies " + pc) if pc else c.get("collector_no")


def short_finish(c):
    f = str(c.get("finish_rarity") or "")
    return re.split(r"[;(]", f)[0].strip()[:34]


def trainer_kind(c):
    t = " ".join(re.findall(r"\(([^)]*)\)", str(c.get("subject") or ""))).lower()
    for k, lab in (("supporter", "Supporter"), ("item", "Item"), ("tool", "Pokémon Tool"), ("stadium", "Stadium"), ("energy", "Energy")):
        if k in t:
            return lab
    return "Other / unclassified"


TYPES = ["Grass", "Fire", "Water", "Lightning", "Psychic", "Fighting", "Darkness", "Metal", "Dragon", "Fairy", "Colorless"]


def type_of(c):
    """TCG type (energy type) printed on the card; 'Unknown' when not recorded."""
    w = re.split(r"[\s(;,]", str(c.get("pokemon_type") or "").strip().title())[0]
    return w if w in TYPES else "Unknown"


def classify(cards, data):
    """-> (by_line: chain_id -> dex -> [cards], trainers: [cards], unresolved: [cards])"""
    by_line = defaultdict(lambda: defaultdict(list))
    trainers, unresolved = [], []
    for c in cards:
        d = PL.dex_of(c.get("subject"))
        if not d and c.get("hp_value"):
            d = data["names"].get(PL.base_name(c.get("subject")))
        if d and str(d) in data["species"]:
            by_line[data["species"][str(d)]["chain"]][d].append(c)
        elif d:
            unresolved.append(c)
        else:
            trainers.append(c)
    return by_line, trainers, unresolved


def line_info(chain_id, data):
    members = data["chains"].get(str(chain_id), {}).get("members", [])
    by_depth = defaultdict(list)
    for m in members:
        by_depth[m["depth"]].append(m["name"])
    title = " → ".join(" / ".join(by_depth[d]) for d in sorted(by_depth)) or "?"
    first = min((m["dex"] for m in members if m["depth"] == 0), default=min((m["dex"] for m in members), default=0))
    gen = data["species"].get(str(first), {}).get("generation") or 0
    return {"title": title, "first_dex": first, "generation": gen, "members": members}


def species_gen(dex, data):
    """The generation in which this Pokémon itself first appeared (a later evolution or baby can differ from the rest of its line)."""
    g = data["species"].get(str(dex), {}).get("generation")
    return g or next((i for i, end in enumerate((151, 251, 386, 493, 649, 721, 809, 905, 1025), 1) if dex <= end), 0)


def gen_view(line, g, data):
    """The part of an evolution line that belongs to generation g: its members of that generation and their cards."""
    species = {d: cs for d, cs in line["species"].items() if species_gen(d, data) == g}
    cards = sorted((c for cs in species.values() for c in cs), key=card_sort)
    tcount = defaultdict(int)
    for c in cards:
        tcount[type_of(c)] += 1
    return dict(line, species=species, cards=cards, types=dict(tcount), market=sum(c["price_market_usd"] for c in cards if isinstance(c.get("price_market_usd"), NUM)),
                members=[m for m in line["members"] if species_gen(m["dex"], data) == g],
                other_gens=sorted({species_gen(m["dex"], data) for m in line["members"]} - {g}))


def other_gens_note(v):
    return ("rest of the line: " + ", ".join(f"Gen {k}" for k in v["other_gens"])) if v["other_gens"] else ""


def card_sort(c):
    return (c["album"], c["page"], c["slot"], paths.stack_n(c))


CSS = (':root{--bg:#fafafa;--fg:#1c1c1e;--card:#fff;--line:#ddd;--muted:#666;--accent:#2563eb}@media(prefers-color-scheme:dark){:root{--bg:#16161a;--fg:#eee;--card:#222228;--line:#3a3a42;--muted:#9a9aa5;--accent:#6ea0ff}}'
       'body{font:14px/1.45 -apple-system,system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0 auto;padding:0 16px 60px;max-width:1200px}a{color:var(--accent)}.muted,small{color:var(--muted)}'
       'details{margin:4px 0}summary{cursor:pointer;padding:4px 0}details.gen>summary{font-size:18px;font-weight:600;margin-top:12px}details.line{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:2px 12px;margin:6px 0}'
       '.c img.mk,.c img.sym,img.mk,img.sym{width:auto;object-fit:contain;vertical-align:middle;display:inline;border-radius:3px}.mk{background:none}.sym{background:#fff;padding:1px 2px}.c img.mk{height:14px}.c img.sym{height:14px}'
       '.grid{display:flex;flex-wrap:wrap;gap:8px;margin:6px 0 10px}.c{width:118px;font-size:11px}.c img{width:118px;height:165px;object-fit:contain;border-radius:4px;display:block;background:#0001}.c .noimg{height:60px}'
       'h4{margin:8px 0 2px}input{padding:6px 10px;width:280px;font-size:14px}.none{color:var(--muted);font-style:italic}table{border-collapse:collapse;margin:8px 0}th,td{border-bottom:1px solid var(--line);padding:3px 10px;text-align:left}td.n,th.n{text-align:right}'
       '.chips button{margin:2px 4px 2px 0;padding:3px 10px;border:1px solid var(--line);border-radius:14px;background:var(--card);color:var(--fg);cursor:pointer}.chips button.on{background:var(--accent);color:#fff}')


def link_html(name):
    return " ".join(f'<a href="{E(u)}" target="_blank" rel="noopener">{E(l)}</a>' for l, u in PL.links(name))


def link_md(name):
    return " · ".join(f"[{l}]({u})" for l, u in PL.links(name))


_UP = "../"  # sub-folder pages (sets/, pokemon/ ...) reach the project root through this


def badges(c, up):
    """Set symbol + regulation mark as small inline images (empty when unknown); up = relative path to the project root."""
    return " ".join(x for x in (MK.sym_html(c.get("set_group"), up, 14), MK.reg_html(c.get("regulation_mark"), up, 14)) if x)


def badges_md(c, up):
    return " ".join(x for x in (MK.sym_md(c.get("set_group"), up, 14), MK.reg_md(c.get("regulation_mark"), up, 14)) if x)


def cards_grid(cs, up):
    """HTML thumbnail grid; `up` is the relative path from the page to the project root ('../' or '../../')."""
    out = ['<div class="grid">']
    for c in cs:
        ip = img(c)
        t = " · ".join(x for x in (c.get("set_group"), no_text(c), short_finish(c), lang_tag(c)) if x)
        out.append(f'<div class="c"><a href="{up}albums/{c["album"]}/inventory/index.html#{paths.anchor(c)}">' + (f'<img loading="lazy" src="{up}{E(ip)}" alt="">' if ip else '<div class="noimg">no image</div>') +
                   f'</a>{E(_label(c))}<br><small>{badges(c, up)} {E(t)}<br>{E(c["album_title"])} {paths.where(c)} · {money(c.get("price_market_usd"))}</small></div>')
    out.append('</div>')
    return "".join(out)


def html_page(title, nav, body):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{E(title)}</title><style>{CSS}</style></head><body>'
            f'<p>{nav}</p>{body}</body></html>')


def gen_about(root=ROOT):
    """source/generations.json: ({generation number: paragraph}, [(source name, url)]); empty when the file is missing."""
    try:
        d = json.load(open(paths.ref_file("generations.json", root)))
    except (OSError, ValueError):
        return {}, []
    return {int(k): v for k, v in (d.get("generations") or {}).items()}, [(x["name"], x["url"]) for x in d.get("sources") or []]


def GEN_ANCHOR(g):
    """Heading anchor of a generation section in pokemon/index.md (percent-encoded, so parentheses survive in a Markdown link)."""
    import urllib.parse
    return urllib.parse.quote(PL.GEN_NAMES.get(g, 'Other'), safe='')


def line_map(root=ROOT):
    """card id (album:page:slot, stacked cards album:page:slot#n) -> (line slug, line title, generation of the card's own Pokémon) for every Pokémon card that belongs to an evolution line (used to link card pages to pokemon/lines/)."""
    data = PL.load()
    by_line, _, _ = classify(load_cards(root), data)
    out = {}
    for cid, species in by_line.items():
        info = line_info(cid, data)
        slug_ = f"{info['first_dex']:04d}-{slug(info['members'][0]['name'] if info['members'] else cid)}"
        for dex, cs in species.items():
            for c in cs:
                out[paths.card_id(c)] = (slug_, info["title"], species_gen(dex, data))
    return out


def build(root=ROOT):
    data = PL.load()
    LORE = lore_map()
    cards = load_cards(root)
    by_line, trainers, unresolved = classify(cards, data)
    lines = []
    for cid, species in by_line.items():
        info = line_info(cid, data)
        allc = [c for v in species.values() for c in v]
        tcount = defaultdict(int)
        for c in allc:
            tcount[type_of(c)] += 1
        lines.append(dict(info, id=cid, species=species, cards=sorted(allc, key=card_sort), types=dict(tcount),
                          market=sum(c["price_market_usd"] for c in allc if isinstance(c.get("price_market_usd"), NUM)),
                          slug=f"{info['first_dex']:04d}-{slug(info['members'][0]['name'] if info['members'] else cid)}"))
    lines.sort(key=lambda l: (l["generation"], l["first_dex"]))
    gens = defaultdict(list)  # generation -> the part of each line whose own Pokémon belong to it
    for g in sorted({species_gen(d, data) for l in lines for d in l["species"]}):
        gens[g] = [v for v in (gen_view(l, g, data) for l in lines) if v["cards"]]

    def line_gens(l):
        return sorted({species_gen(m["dex"], data) for m in l["members"]}) or [l["generation"]]

    # ---------------- per-line markdown notes
    os.makedirs(os.path.join(root, "pokemon", "lines"), exist_ok=True)
    written = set()
    for l in lines:
        path = os.path.join(root, "pokemon", "lines", l["slug"] + ".md")
        written.add(os.path.normpath(path))
        owned = {d for d in l["species"]}
        missing = [m["name"] for m in l["members"] if m["dex"] not in owned]
        L = ["---", MARK, f"title: {json.dumps(l['title'], ensure_ascii=False)}", "tags: [pokemon-tcg, line]", f"generation: {l['generation']}",
             f"first_dex: {l['first_dex']}", f"types: [{', '.join(sorted(l['types']))}]", f"cards: {len(l['cards'])}", f"market_usd: {l['market']:.2f}", "---", f"# {l['title']}", "",
             " · ".join(f"[{PL.GEN_NAMES.get(g, 'Other')}](../index.md#{GEN_ANCHOR(g)})" for g in line_gens(l)) + f" · types: {', '.join(f'{t} {n}' for t, n in sorted(l['types'].items(), key=lambda kv: -kv[1]))} · {len(l['cards'])} cards · market {money(l['market'])} · [All Pokémon](../index.md) · [By type](../by-type.md)", ""]
        if missing:
            L += [f"Not owned in this line: {', '.join(missing)}", ""]
        if LORE.get(f"{l['first_dex']:04d}"):
            L += ["## Lore", "", LORE[f"{l['first_dex']:04d}"].strip(), ""]
        for m in sorted(l["members"], key=lambda m: (m["depth"], m["dex"])):
            cs = sorted(l["species"].get(m["dex"], []), key=card_sort)
            stage = ["Basic", "Stage 1", "Stage 2"][m["depth"]] if m["depth"] < 3 else f"Stage {m['depth']}"
            L += [f"## {m['name']} (#{m['dex']:04d}) — {stage}, Gen {species_gen(m['dex'], data)}", "", link_md(m["name"]), ""]
            L += [f"Species line on the cards: {x}" for x in SP.line_text(cs, fmt="md", up="../../")] + ([""] if SP.line_text(cs) else [])
            if not cs:
                L += ["*No card owned.*", ""]
                continue
            L += ["| Card | | Language | Set | No. | Finish | Where | Market |", "|---|---|---|---|---|---|---|---:|"]
            for c in cs:
                ip = img(c)
                im = f"![\\|70](../../{ip})" if ip else ""
                L.append(f"| [{_label(c).replace('|', '/')}](../../{card_note(c)}) | {im} | {c.get('language') or ''} | {MK.sym_md(c.get('set_group'), '../../', 14, table=True)} {str(c.get('set_group') or '').replace('|', '/')} | "
                         f"{no_text(c) or ''} {MK.reg_md(c.get('regulation_mark'), '../../', 14, table=True)} | {short_finish(c).replace('|', '/')} | {c['album_title']} {paths.where(c)} | {money(c.get('price_market_usd'))} |")
            L.append("")
        write_if_changed(path, "\n".join(L) + "\n")
        body = [f'<h1>{E(l["title"])}</h1><p class="muted">' + " · ".join(f'<a href="../index.html#gen{g}">{E(PL.GEN_NAMES.get(g, "Other"))}</a>' for g in line_gens(l)) + ' · types: ' + E(", ".join(f"{t} {n}" for t, n in sorted(l["types"].items(), key=lambda kv: -kv[1]))) +
                f' · {len(l["cards"])} card{"s" if len(l["cards"]) != 1 else ""} · market {money(l["market"])}' + (f' · not owned: {E(", ".join(missing))}' if missing else "") + '</p>']
        if LORE.get(f"{l['first_dex']:04d}"):
            body.append("<h3>Lore</h3>" + prose_html(LORE[f"{l['first_dex']:04d}"]))
        for m in sorted(l["members"], key=lambda m: (m["depth"], m["dex"])):
            cs = sorted(l["species"].get(m["dex"], []), key=card_sort)
            stage = ["Basic", "Stage 1", "Stage 2"][m["depth"]] if m["depth"] < 3 else f"Stage {m['depth']}"
            body.append(f'<h4>{E(m["name"])} <small>#{m["dex"]:04d} · {stage} · Gen {species_gen(m["dex"], data)} · {link_html(m["name"])}</small></h4>' + "".join(f'<p class="muted">Species line on the cards: {x}</p>' for x in SP.line_text(cs, fmt="html", up="../")) + (cards_grid(cs, "../../") if cs else '<div class="none">no card owned</div>'))
        write_if_changed(os.path.join(root, "pokemon", "lines", l["slug"] + ".html"),
                         html_page(l["title"], '<a href="../../index.html">← Whole collection</a> · <a href="../index.html">All Pokémon</a> · <a href="../by-type.html">By type</a> · <a href="' + E(l["slug"]) + '.md">markdown version</a>', "".join(body)))

    # ---------------- trainers (listed at the bottom of index.html; the Trainers pages are built by build_trainers.py)
    kinds = defaultdict(lambda: defaultdict(list))
    for c in trainers:
        name = re.sub(r"\s*[(#\[].*$", "", str(c.get("subject") or "")).strip()
        kinds[trainer_kind(c)][name].append(c)

    # ---------------- index.md
    GA, GSRC = gen_about(root)
    n_pk = sum(len(l["cards"]) for l in lines)
    has_reg = any(re.match(r"(Alolan|Galarian|Hisuian|Paldean)\s", str(c.get("subject") or "")) for l in lines for c in l["cards"])
    I = ["---", MARK, "title: Cards by Pokémon", "tags: [pokemon-tcg, index]", f"pokemon_cards: {n_pk}", f"evolution_lines: {len(lines)}", "---", "# Cards by Pokémon and evolution line", "",
         f"{n_pk} Pokémon cards in {len(lines)} evolution lines, plus [{len(trainers)} Trainer/Energy cards](../trainers/index.md). [Collection](../index.md) · [HTML view](index.html) · [By type](by-type.md) · [By species category](by-category.md) · [Groups](groups.md) · [By illustrator](../illustrators/index.md)" + (" · [Regional forms](regional-forms.md)" if has_reg else ""), ""]
    for g in sorted(gens):
        gl = gens[g]
        I += [f"## {PL.GEN_NAMES.get(g, 'Other')}", "", *([GA[g], ""] if GA.get(g) else []), f"{len(gl)} lines, {sum(len(l['cards']) for l in gl)} cards", ""]
        for l in gl:
            I.append(f"- [{l['title']}](lines/{l['slug']}.md) — {len(l['cards'])} card{'s' if len(l['cards']) != 1 else ''}, {money(l['market'])}" + (f" ({other_gens_note(l)})" if l["other_gens"] else ""))
        I.append("")
    if unresolved:
        I += ["## Pokémon cards not yet mapped to a line", "", "Run `python3 tools/pokemon_lines.py sync`:", ""] + [f"- {_label(c)}" for c in unresolved] + [""]
    if GSRC:
        I += ["", "Generation notes: " + "; ".join(f"[{n}]({u})" for n, u in GSRC), ""]
    write_if_changed(os.path.join(root, "pokemon", "index.md"), "\n".join(I) + "\n")
    written.add(os.path.normpath(os.path.join(root, "pokemon", "index.md")))

    # ---------------- index.html
    H = ['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Cards by Pokémon</title><style>',
         ':root{--bg:#fafafa;--fg:#1c1c1e;--card:#fff;--line:#ddd;--muted:#666;--accent:#2563eb}@media(prefers-color-scheme:dark){:root{--bg:#16161a;--fg:#eee;--card:#222228;--line:#3a3a42;--muted:#9a9aa5;--accent:#6ea0ff}}',
         'body{font:14px/1.45 -apple-system,system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0 auto;padding:0 16px 60px;max-width:1200px}a{color:var(--accent)}.muted,small{color:var(--muted)}',
         'details{margin:4px 0}summary{cursor:pointer;padding:4px 0}details.gen>summary{font-size:18px;font-weight:600;margin-top:12px}details.line{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:2px 12px;margin:6px 0}',
         '.grid{display:flex;flex-wrap:wrap;gap:8px;margin:6px 0 10px}.c{width:118px;font-size:11px}.c img{width:118px;height:165px;object-fit:contain;border-radius:4px;display:block;background:#0001}.c .noimg{height:60px}',
         'h4{margin:8px 0 2px}input{padding:6px 10px;width:280px;font-size:14px}.none{color:var(--muted);font-style:italic}</style></head><body>',
         f'<p><a href="../index.html">← Whole collection</a> · <a href="by-type.html">View by type</a> · <a href="by-category.html">By species category</a> · <a href="groups.html">Groups</a> · <a href="../illustrators/index.html">By illustrator</a>' + (' · <a href="regional-forms.html">Regional forms</a>' if has_reg else '') + ' · <a href="index.md">markdown view</a></p><h1>Cards by Pokémon and evolution line</h1>',
         f'<p class="muted">{n_pk} Pokémon cards in {len(lines)} evolution lines (grouped by the National Pokédex generation of each Pokémon, then evolution line; a line whose stages come from several generations appears under each), plus {len(trainers)} Trainer/Energy cards at the bottom (<a href="../trainers/index.html">Trainers page</a>). Cards of one Pokémon in any language, set or album sit together. Fan-made cards are not included.</p>',
         *([f'<p class="muted"><small>Generation notes: ' + "; ".join(f'<a href="{E(u)}">{E(n)}</a>' for n, u in GSRC) + '</small></p>'] if GSRC else []),
         '<p><input id="q" placeholder="Filter lines or Pokémon (e.g. oddish, gardevoir)" oninput="f()"></p>',
         '<p class="chips"><small>Type:</small> <button id="ty-all" class="on" onclick="ty(\'\')">All</button>' + "".join(f'<button onclick="ty(\'{t.lower()}\')" data-ty="{t.lower()}">{t}</button>' for t in TYPES) + '</p>']
    for g in sorted(gens):
        gl = gens[g]
        H.append(f'<details class="gen" id="gen{g}"><summary>{E(PL.GEN_NAMES.get(g, "Other"))} <small>— {len(gl)} lines, {sum(len(l["cards"]) for l in gl)} cards</small></summary>' + (f'<p class="muted">{E(GA[g])}</p>' if GA.get(g) else ''))
        for l in gl:
            owned = set(l["species"])
            missing = [m["name"] for m in l["members"] if m["dex"] not in owned]
            elsewhere = other_gens_note(l)
            H.append(f'<details class="line" data-t="{E(l["title"].lower())}" data-ty="{E(" ".join(t.lower() for t in l["types"]))}"><summary><b>{E(l["title"])}</b> {"".join("<small>[" + E(t) + "]</small> " for t in sorted(l["types"], key=lambda t: -l["types"][t])[:3])} <small>— {len(l["cards"])} card{"s" if len(l["cards"]) != 1 else ""} · {money(l["market"])}'
                     + (f' · not owned: {E(", ".join(missing))}' if missing else '') + (f' · {E(elsewhere)}' if elsewhere else '') + f' · <a href="lines/{E(l["slug"])}.html">page</a></small></summary>')
            for m in sorted(l["members"], key=lambda m: (m["depth"], m["dex"])):
                cs = sorted(l["species"].get(m["dex"], []), key=card_sort)
                H.append(f'<h4>{E(m["name"])} <small>#{m["dex"]:04d} · {link_html(m["name"])}</small></h4>')
                if not cs:
                    H.append('<div class="none">no card owned</div>')
                    continue
                H.append('<div class="grid">')
                for c in cs:
                    ip = img(c)
                    t = " · ".join(x for x in (c.get("set_group"), no_text(c), short_finish(c), lang_tag(c)) if x)
                    H.append(f'<div class="c"><a href="../albums/{c["album"]}/inventory/index.html#{paths.anchor(c)}">' + (f'<img loading="lazy" src="../{E(ip)}" alt="">' if ip else '<div class="noimg">no image</div>') +
                             f'</a>{E(_label(c).split(" (#")[0] if " (#" in _label(c) else _label(c))}<br><small>{badges(c, _UP)} {E(t)}<br>{E(c["album_title"])} {paths.where(c)} · {money(c.get("price_market_usd"))}</small></div>')
                H.append('</div>')
            H.append('</details>')
        H.append('</details>')
    H.append(f'<details class="gen"><summary>Trainer and Energy cards <small>— {len(trainers)} cards · <a href="../trainers/index.html">Trainers page</a></small></summary>')
    for k in sorted(kinds):
        H.append(f'<details class="line" data-t="{E(k.lower())}"><summary><b>{E(k)}</b> <small>— {sum(len(v) for v in kinds[k].values())} cards</small></summary><ul>')
        for name in sorted(kinds[k], key=str.lower):
            cs = sorted(kinds[k][name], key=card_sort)
            H.append(f'<li data-t="{E(name.lower())}"><b>{E(name)}</b> ×{len(cs)}: ' + ", ".join(
                f'<a href="../albums/{c["album"]}/inventory/index.html#{paths.anchor(c)}">{E(c["album_title"])} {paths.where(c)}{(" " + lang_tag(c)) if lang_tag(c) else ""}</a>' for c in cs) + '</li>')
        H.append('</ul></details>')
    H.append('</details>')
    H.append('<script>var T="";function ty(t){T=t;document.querySelectorAll(".chips button").forEach(function(b){b.classList.toggle("on",(b.getAttribute("data-ty")||"")===t&&(t!==""||b.id==="ty-all"))});f()}function f(){var q=document.getElementById("q").value.toLowerCase();document.querySelectorAll("details.line").forEach(function(d){var tx=d.getAttribute("data-t")+" "+d.textContent.toLowerCase();var ok=(!q||tx.indexOf(q)>=0)&&(!T||(d.getAttribute("data-ty")||"").indexOf(T)>=0);d.style.display=ok?"":"none";if((q||T)&&ok){d.open=true;d.parentElement.open=true}});}var h=location.hash.slice(1);if(h){var d=document.getElementById(h);if(d&&d.tagName=="DETAILS"){d.open=true;setTimeout(function(){d.scrollIntoView()},300)}}</script></body></html>')
    write_if_changed(os.path.join(root, "pokemon", "index.html"), "\n".join(H))
    # ---------------- by type (md notes + html)
    type_lines = defaultdict(list)
    for l in lines:
        for t in l["types"]:
            type_lines[t].append((l, [c for c in l["cards"] if type_of(c) == t]))
    type_order = [t for t in TYPES if t in type_lines] + (["Unknown"] if "Unknown" in type_lines else [])
    gen_cols = sorted(gens)

    def in_gen(t, g):
        """(line, its cards of type t whose Pokémon belongs to generation g)"""
        out = []
        for l, cs in type_lines[t]:
            ids = {paths.card_id(c) for d, v in l["species"].items() if species_gen(d, data) == g for c in v}
            part = [c for c in cs if paths.card_id(c) in ids]
            if part:
                out.append((l, part))
        return out

    def matrix_md():
        rows = ["| Type | " + " | ".join(f"Gen {g}" for g in gen_cols) + " | Total |", "|---|" + "---:|" * (len(gen_cols) + 1)]
        for t in type_order:
            counts = [sum(len(cs) for l, cs in in_gen(t, g)) for g in gen_cols]
            rows.append(f"| [{t}](types/{slug(t)}.md) | " + " | ".join(str(n) if n else "" for n in counts) + f" | **{sum(counts)}** |")
        return rows

    def table_md(cs, up):
        out = ["| Card | | Language | Set | No. | Finish | Where | Market |", "|---|---|---|---|---|---|---|---:|"]
        for c in cs:
            ip = img(c)
            im = ("![\\|70](" + up + ip + ")") if ip else ""
            out.append(f"| [{_label(c).replace('|', '/')}]({up}{card_note(c)}) | {im} | {c.get('language') or ''} | {MK.sym_md(c.get('set_group'), up, 14, table=True)} {str(c.get('set_group') or '').replace('|', '/')} | "
                       f"{no_text(c) or ''} {MK.reg_md(c.get('regulation_mark'), up, 14, table=True)} | {short_finish(c).replace('|', '/')} | {c['album_title']} {paths.where(c)} | {money(c.get('price_market_usd'))} |")
        return out

    os.makedirs(os.path.join(root, "pokemon", "types"), exist_ok=True)
    for t in type_order:
        tcards = sum(len(cs) for l, cs in type_lines[t])
        T2 = ["---", MARK, f"title: {json.dumps(t + ' type Pokémon', ensure_ascii=False)}", "tags: [pokemon-tcg, line]", f"type: {t}", f"cards: {tcards}", "---",
              f"# {t} type", "", TYPE_ABOUT.get(t, ""), "", f"{tcards} cards in {len(type_lines[t])} evolution lines. Grouped by generation. [By type overview](../by-type.md) · [All Pokémon](../index.md)", ""]
        for g in gen_cols:
            gl = in_gen(t, g)
            if not gl:
                continue
            T2 += [f"## {PL.GEN_NAMES.get(g, 'Other')} — {sum(len(cs) for l, cs in gl)} cards", ""]
            for l, cs in gl:
                T2 += [f"### [{l['title']}](../lines/{l['slug']}.md)", ""] + table_md(sorted(cs, key=card_sort), "../../") + [""]
        tbody = [f'<h1>{E(t)} type</h1><p>{E(TYPE_ABOUT.get(t, ""))}</p><p class="muted">{tcards} cards in {len(type_lines[t])} evolution lines</p>']
        for g in gen_cols:
            gl2 = in_gen(t, g)
            if gl2:
                tbody.append(f'<h3>{E(PL.GEN_NAMES.get(g, "Other"))} <small>— {sum(len(cs) for l, cs in gl2)} cards</small></h3>')
                for l, cs in gl2:
                    tbody.append(f'<h4><a href="../lines/{E(l["slug"])}.html">{E(l["title"])}</a></h4>' + cards_grid(sorted(cs, key=card_sort), "../../"))
        write_if_changed(os.path.join(root, "pokemon", "types", slug(t) + ".html"), html_page(t + " type", '<a href="../../index.html">← Whole collection</a> · <a href="../index.html">All Pokémon</a> · <a href="../by-type.html">By type</a> · <a href="' + E(slug(t)) + '.md">markdown version</a>', "".join(tbody)))
        pth = os.path.join(root, "pokemon", "types", slug(t) + ".md")
        write_if_changed(pth, "\n".join(T2) + "\n")
        written.add(os.path.normpath(pth))
    B = ["---", MARK, "title: Cards by type", "tags: [pokemon-tcg, index]", "---", "# Cards by Pokémon type", "",
         "TCG type printed on each card (a line appears under every type it has cards of). Generation counts per type; click a type for its cards. [All Pokémon](./index.md) · [HTML view](by-type.html)", ""] + matrix_md() + [""]
    for t in type_order:
        B += [f"## [{t}](types/{slug(t)}.md) — {sum(len(cs) for l, cs in type_lines[t])} cards", "", TYPE_ABOUT.get(t, ""), ""]
        B += [f"- [{l['title']}](lines/{l['slug']}.md) — {len(cs)} {t} card{'s' if len(cs) != 1 else ''}" for l, cs in type_lines[t]] + [""]
    write_if_changed(os.path.join(root, "pokemon", "by-type.md"), "\n".join(B) + "\n")
    written.add(os.path.normpath(os.path.join(root, "pokemon", "by-type.md")))

    BH = ['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Cards by type</title><style>' + CSS + '</style></head><body>',
          '<p><a href="../index.html">← Whole collection</a> · <a href="index.html">By generation</a> · <a href="by-type.md">markdown</a></p><h1>Cards by Pokémon type</h1>',
          '<p class="muted">TCG (energy) type printed on the card. A line appears under every type it has cards of. Each type is split by evolution line.</p>',
          '<table><tr><th>Type</th>' + "".join(f'<th class="n">Gen {g}</th>' for g in gen_cols) + '<th class="n">Total</th></tr>']
    for t in type_order:
        counts = [sum(len(cs) for l, cs in in_gen(t, g)) for g in gen_cols]
        BH.append(f'<tr><td><a href="types/{E(slug(t))}.html">{E(t)}</a> <small><a href="#t-{E(slug(t))}">↓</a></small></td>' + "".join(f'<td class="n">{n or ""}</td>' for n in counts) + f'<td class="n"><b>{sum(counts)}</b></td></tr>')
    BH.append('</table>')
    for t in type_order:
        BH.append(f'<details class="gen" id="t-{E(slug(t))}"><summary>{E(t)} <small>— {sum(len(cs) for l, cs in type_lines[t])} cards in {len(type_lines[t])} lines</small></summary><p>{E(TYPE_ABOUT.get(t, ""))}</p>')
        for l, cs in type_lines[t]:
            BH.append(f'<details class="line" data-t="{E(l["title"].lower())}"><summary><b>{E(l["title"])}</b> <small>— {len(cs)} {E(t)} card{"s" if len(cs) != 1 else ""} · {E(", ".join(f"Gen {g}" for g in sorted({species_gen(d, data) for d, v in l["species"].items() if any(type_of(c) == t for c in v)})))} · <a href="lines/{E(l["slug"])}.html">page</a></small></summary><div class="grid">')
            for c in sorted(cs, key=card_sort):
                ip = img(c)
                tt = " · ".join(x for x in (c.get("set_group"), no_text(c), short_finish(c), lang_tag(c)) if x)
                BH.append(f'<div class="c"><a href="../albums/{c["album"]}/inventory/index.html#{paths.anchor(c)}">' + (f'<img loading="lazy" src="../{E(ip)}" alt="">' if ip else '<div class="noimg">no image</div>') +
                          f'</a>{E(_label(c))}<br><small>{badges(c, "../")} {E(tt)}<br>{E(c["album_title"])} {paths.where(c)} · {money(c.get("price_market_usd"))}</small></div>')
            BH.append('</div></details>')
        BH.append('</details>')
    BH.append('</body></html>')
    write_if_changed(os.path.join(root, "pokemon", "by-type.html"), "\n".join(BH))
    for f in glob.glob(os.path.join(root, "pokemon", "types", "*.md")):
        if os.path.normpath(f) not in written and MARK in open(f).read(300):
            os.remove(f)
    for f in glob.glob(os.path.join(root, "pokemon", "types", "*.html")):  # a type with no cards left loses its page
        if not os.path.exists(f[:-5] + ".md"):
            os.remove(f)


    # ---------------- by-category (species line category, e.g. "Balloon Pokémon", shared by several lines)
    cat_map = defaultdict(lambda: defaultdict(dict))  # category -> line id -> {dex: label}
    for l in lines:
        for dex, cs in l["species"].items():
            for c in cs:
                d = SP.card_line(c)
                if d and d.get("category_en"):
                    nm = next((m["name"] for m in l["members"] if m["dex"] == dex), str(dex))
                    cat_map[d["category_en"]][l["id"]][dex] = f"{d['form']} {nm}" if d["form"] else nm
    line_by_id = {l["id"]: l for l in lines}

    def cat_entries(cat):
        out = []
        for lid, ms in sorted(cat_map[cat].items(), key=lambda kv: (line_by_id[kv[0]]["generation"], line_by_id[kv[0]]["first_dex"])):
            out.append((line_by_id[lid], [f"{n} #{d:04d}" for d, n in sorted(ms.items())]))
        return out

    shared = sorted((c for c in cat_map if len(cat_map[c]) > 1), key=lambda c: (-len(cat_map[c]), c))
    single = sorted(c for c in cat_map if len(cat_map[c]) == 1)
    CB = ["---", MARK, "title: Cards by species category", "tags: [pokemon-tcg, index]", f"categories: {len(cat_map)}", f"shared_categories: {len(shared)}", "---", "# Pokémon by species category", "",
          "The category is the tiny line printed under the card art (\"Balloon Pokémon\"), shown here in English. It belongs to the species, not to the line: lines can share one, and a line's stages often have different ones. "
          f"{len(cat_map)} categories; {len(shared)} are shared by more than one evolution line. Only Pokémon with a card in the collection are listed. [All Pokémon](index.md) · [By type](by-type.md) · [HTML view](by-category.html)", "",
          "## Shared by several evolution lines", ""]
    PAR = {"Paradox Pokémon": " Paradox Pokémon are either [Ancient](../mechanics/ancient.md) or [Future](../mechanics/future.md) (see [Paradox](../mechanics/paradox.md))."}
    CB += ["Jump to a category with its link on a card note or a line page.", ""]
    for cat in shared + single:
        if cat == (single[0] if single else None):
            CB += ["## Used by one line only", ""]
        n = len(cat_map[cat])
        CB += [f"### {cat}", "", f"{n} evolution line{'s' if n != 1 else ''}.{PAR.get(cat, '')}", ""] + [f"- [{l['title']}](lines/{l['slug']}.md): {', '.join(ms)}" for l, ms in cat_entries(cat)] + [""]
    write_if_changed(os.path.join(root, "pokemon", "by-category.md"), "\n".join(CB) + "\n")
    CH = [f'<h1>Pokémon by species category</h1><p class="muted">The category printed under the card art ("Balloon Pokémon"), in English. Lines can share one; a line\'s stages often differ. {len(cat_map)} categories, {len(shared)} shared by more than one evolution line. Only Pokémon with a card in the collection. <input id="q" placeholder="filter" oninput="var q=this.value.toLowerCase();document.querySelectorAll(\'.cat\').forEach(function(e){{e.style.display=e.textContent.toLowerCase().indexOf(q)>=0?\'\':\'none\'}})"></p>',
          "<h2>Shared by several evolution lines</h2>"]
    for cat in shared + single:
        if cat == single[0] if single else False:
            CH.append("<h2>Used by one line only</h2>")
        CH.append(f'<div class="cat" id="{SP.cat_id(cat)}"><h4>{E(cat)} <small>{len(cat_map[cat])} line{"s" if len(cat_map[cat]) != 1 else ""}</small></h4><ul>' +
                  "".join(f'<li><a href="lines/{E(l["slug"])}.html">{E(l["title"])}</a>: {E(", ".join(ms))}</li>' for l, ms in cat_entries(cat)) + "</ul></div>")
    write_if_changed(os.path.join(root, "pokemon", "by-category.html"),
                     html_page("Pokémon by species category", '<a href="../index.html">← Whole collection</a> · <a href="index.html">By generation</a> · <a href="by-type.html">By type</a> · <a href="by-category.md">markdown</a>', "".join(CH)))

    # ---------------- groups (source/pokemon_groups.json: fan/community groups such as "Electric rodents"; optional)
    gf = paths.ref_file("pokemon_groups.json", root)
    groups = json.load(open(gf)).get("groups", []) if os.path.exists(gf) else []
    if groups:
        line_of = {dex: l for l in lines for dex in l["species"]}
        GM = ["---", MARK, "title: Pokémon groups", "tags: [pokemon-tcg, index]", f"groups: {len(groups)}", "---", "# Pokémon groups", "",
              "Groups of Pokémon that fans or designers treat as a family but that are not an evolution line or an official category. Cards owned are counted over every language, set and album. "
              "[All Pokémon](index.md) · [By type](by-type.md) · [By species category](by-category.md) · [HTML view](groups.html)", ""]
        GH = ['<h1>Pokémon groups</h1><p class="muted">Groups of Pokémon that fans or designers treat as a family but that are not an evolution line or an official category.</p>']
        for g in groups:
            rows = []
            for m in g["members"]:
                dex = m["dex"]
                sp = data["species"].get(str(dex), {})
                ln = line_of.get(dex)
                rows.append((dex, sp.get("name") or m.get("name", str(dex)), sp.get("generation") or m.get("generation") or 0, len(ln["species"][dex]) if ln else 0, ln, m.get("note", "")))
            have = sum(1 for r in rows if r[3])
            ncards = sum(r[3] for r in rows)
            GM += [f"## {g['name']}", "", f"{have} of {len(rows)} species owned, {ncards} cards.", "", g.get("about", ""), "", "| Pokémon | Gen | Cards | Type |", "|---|---|---|---|"]
            GM += [f"| {('[' + n + '](lines/' + ln['slug'] + '.md)') if ln else n} #{d:04d} | {gen} | {c or 'not owned'} | {note} |" for d, n, gen, c, ln, note in rows] + [""]
            GH.append(f'<h2>{E(g["name"])} <small>{have} of {len(rows)} species owned, {ncards} cards</small></h2>' + prose_html(g.get("about", "")) +
                      "<table><tr><th>Pokémon</th><th>Gen</th><th>Cards</th><th>Type</th></tr>" +
                      "".join(f'<tr><td>{("<a href=lines/" + E(ln["slug"]) + ".html>" + E(n) + "</a>") if ln else E(n)} #{d:04d}</td><td>{gen}</td><td>{c or "not owned"}</td><td>{E(note)}</td></tr>' for d, n, gen, c, ln, note in rows) + "</table>")
        write_if_changed(os.path.join(root, "pokemon", "groups.md"), "\n".join(GM) + "\n")
        write_if_changed(os.path.join(root, "pokemon", "groups.html"),
                         html_page("Pokémon groups", '<a href="../index.html">← Whole collection</a> · <a href="index.html">By generation</a> · <a href="by-type.html">By type</a> · <a href="by-category.html">By species category</a> · <a href="groups.md">markdown</a>', "".join(GH)))

    # remove stale generated line notes
    for f in glob.glob(os.path.join(root, "pokemon", "lines", "*.md")):
        if os.path.normpath(f) not in written and MARK in open(f).read(300):
            os.remove(f)
    for f in glob.glob(os.path.join(root, "pokemon", "lines", "*.html")):
        if not os.path.exists(f[:-5] + ".md"):
            os.remove(f)
    return dict(lines=lines, pokemon_cards=n_pk, trainers=len(trainers), unresolved=unresolved)


if __name__ == "__main__":
    r = build()
    from fileutil import summary
    print(f"{len(r['lines'])} evolution lines, {r['pokemon_cards']} Pokémon cards, {r['trainers']} Trainer/Energy cards, {len(r['unresolved'])} unmapped; {summary()}")
