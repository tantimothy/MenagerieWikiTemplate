#!/usr/bin/env python3
"""Regional forms (Alolan, Galarian, Hisuian, Paldean) across the whole collection: pokemon/regional-forms.md|html.

  python3 tools/build_regional.py        (also run by build_collection.py; stdlib only)

Reads : source/albums/*/data/page_N.json (via tools/build_sets.load_all). A card is a regional form when its subject starts with the form name
        ("Galarian Corsola (#222)"); the Pokédex number in the subject gives the Pokémon's own generation, which can be older than the form's.
Writes: pokemon/regional-forms.md, pokemon/regional-forms.html
"""
import json, os, re, sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
from fileutil import write_if_changed
import build_pokemon as BP
import build_sets as BS
import species as SP
from cardname import label as _label

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = "generated_by: tools/build_regional.py"
E, money = BP.E, BP.money
# form -> (region, game, generation the form was introduced in)
FORMS = {"Alolan": ("Alola", "Sun & Moon", 7), "Galarian": ("Galar", "Sword & Shield", 8), "Hisuian": ("Hisui", "Legends: Arceus", 8), "Paldean": ("Paldea", "Scarlet & Violet", 9)}
GEN_END = [151, 251, 386, 493, 649, 721, 809, 905, 1025]
ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX"]
def load_about(root=ROOT):
    """source/regional_forms.json: {"forms": {"Galarian": "text"}, "sources": [{"name", "url"}]}; empty when the file is missing."""
    try:
        d = json.load(open(os.path.join(root, "source", "regional_forms.json")))
    except (OSError, ValueError):
        return {}, []
    return d.get("forms") or {}, [(x["name"], x["url"]) for x in d.get("sources") or []]


PAT = re.compile(r"^(%s)\s+(.+?)\s*\(#0*(\d+)" % "|".join(FORMS))


def gen_of(dex):
    return next((i for i, e in enumerate(GEN_END, 1) if dex <= e), 9)


def build(root=ROOT):
    ABOUT, SOURCES = load_about(root)
    by = defaultdict(list)
    for c in BS.load_all(root):
        if c.get("slot_type") != "card":
            continue
        m = PAT.match(str(c.get("subject") or ""))
        if m:
            by[m.group(1)].append(dict(c, _form=m.group(1), _dex=int(m.group(3)), _mon=re.sub(r"\s+(ex|EX|GX|V|VMAX|VSTAR)$", "", m.group(2)).strip()))
    forms = [f for f in FORMS if by[f]]
    if not forms:
        return dict(cards=0)
    for f in forms:
        by[f].sort(key=lambda c: (c["_dex"], c["_mon"], c.get("release_year") or 9999, c["album"], c["page"], c["slot"]))
    total = sum(len(by[f]) for f in forms)
    base = os.path.join(root, "pokemon")
    os.makedirs(base, exist_ok=True)

    def catmd(c):
        d = SP.card_line(c, root)
        return SP.cat_link(d["category_en"], d["category_en"], "md", "../") if d and d.get("category_en") else ""

    def cathtml(c):
        d = SP.card_line(c, root)
        return SP.cat_link(d["category_en"], d["category_en"], "html", "") if d and d.get("category_en") else ""

    def own(c):
        g = gen_of(c["_dex"])
        return f"Gen {ROMAN[g]}"

    def summary_rows(fmt):
        out = []
        for f in forms:
            region, game, g = FORMS[f]
            cs = by[f]
            gens = Counter(gen_of(c["_dex"]) for c in cs)
            out.append((f, f"{region} ({game}, Gen {ROMAN[g]})", len(cs), len({c["_dex"] for c in cs}),
                        ", ".join(f"Gen {ROMAN[k]}: {v}" for k, v in sorted(gens.items())), money(sum(c["price_market_usd"] for c in cs if isinstance(c.get("price_market_usd"), (int, float))))))
        return out

    intro = ("A regional form is a variant of an older Pokémon that adapted to a region: Alolan forms come from Sun & Moon (Generation VII), Galarian and Hisuian forms from "
             "Generation VIII (Sword & Shield and Legends: Arceus), Paldean forms from Scarlet & Violet (Generation IX). The form has the number of the original Pokémon, so it "
             "belongs to an earlier generation than its region, and some evolutions exist only for the form (Galarian Meowth evolves into Perrserker, Galarian Corsola into Cursola). "
             "The generation pages file these cards under the original species; this page gathers them by form.")
    L = ["---", MARK, "title: Regional forms", "tags: [pokemon-tcg, index]", f"cards: {total}", "---", "# Regional forms", "",
         f"{total} cards of Alolan, Galarian, Hisuian and Paldean forms. [All Pokémon](index.md) · [Collection](../index.md) · [HTML view](regional-forms.html)", "", intro, "",
         "| Form | Region | Cards | Species | Pokémon's own generation | Market |", "|---|---|---:|---:|---|---:|"]
    for f, reg, n, sp, gens, mk in summary_rows("md"):
        L.append(f"| [{f}](#{f.lower()}) | {reg} | {n} | {sp} | {gens} | {mk} |")
    for f in forms:
        region, game, g = FORMS[f]
        L += ["", f"## {f}", "", f"{region} ({game}, Generation {ROMAN[g]}): {len(by[f])} cards.", "", *([ABOUT[f], ""] if ABOUT.get(f) else []),
              "| Card | | Pokémon (#, own generation) | Species category | Type | Language | Set | No. | Where | Market |", "|---|---|---|---|---|---|---|---|---|---:|"]
        for c in by[f]:
            ip = BP.img(c)
            im = ("![\\|70](../" + ip + ")") if ip else ""
            L.append(f"| [{_label(c).replace('|', '/')}](../{BP.card_note(c)}) | {im} | {c['_mon']} (#{c['_dex']}, {own(c)}) | {catmd(c)} | {c.get('pokemon_type') or ''} | {c.get('language') or ''} | "
                     f"{str(c.get('set_group') or '').replace('|', '/')} ({c.get('release_year') or '?'}) | {c.get('collector_no') or ''} | {c['album_title']} {paths.where(c)} | {money(c.get('price_market_usd'))} |")
    if SOURCES:
        L += ["", "Sources: " + "; ".join(f"[{n}]({u})" for n, u in SOURCES), ""]
    write_if_changed(os.path.join(base, "regional-forms.md"), "\n".join(L) + "\n")
    H = [f'<h1>Regional forms</h1><p class="muted">{total} cards of Alolan, Galarian, Hisuian and Paldean forms.</p><p>{E(intro)}</p>',
         "<table><tr><th>Form</th><th>Region</th><th class=\"n\">Cards</th><th class=\"n\">Species</th><th>Pokémon's own generation</th><th class=\"n\">Market</th></tr>"]
    for f, reg, n, sp, gens, mk in summary_rows("html"):
        H.append(f'<tr><td><a href="#{f.lower()}">{f}</a></td><td>{E(reg)}</td><td class="n">{n}</td><td class="n">{sp}</td><td>{E(gens)}</td><td class="n">{mk}</td></tr>')
    H.append("</table>")
    for f in forms:
        region, game, g = FORMS[f]
        H.append(f'<h2 id="{f.lower()}">{f}</h2><p class="muted">{E(region)} ({E(game)}, Generation {ROMAN[g]}): {len(by[f])} cards.</p>' + (f'<p>{E(ABOUT[f])}</p>' if ABOUT.get(f) else '')
                 + '<table><tr><th>Card</th><th></th><th>Pokémon (#, own generation)</th><th>Species category</th><th>Type</th><th>Language</th><th>Set</th><th>No.</th><th>Where</th><th class="n">Market</th></tr>')
        for c in by[f]:
            ip = BP.img(c)
            im = f'<img loading="lazy" src="../{E(ip)}" height="60" alt="">' if ip else ""
            H.append(f'<tr><td><a href="../albums/{c["album"]}/inventory/index.html#{paths.anchor(c)}">{E(_label(c))}</a></td><td>{im}</td><td>{E(c["_mon"])} (#{c["_dex"]}, {own(c)})</td><td>{cathtml(c)}</td>'
                     f'<td>{E(c.get("pokemon_type") or "")}</td><td>{E(c.get("language") or "")}</td><td>{E(c.get("set_group") or "")} ({c.get("release_year") or "?"})</td><td>{E(c.get("collector_no") or "")}</td>'
                     f'<td>{E(c["album_title"])} {paths.where(c)}</td><td class="n">{money(c.get("price_market_usd"))}</td></tr>')
        H.append("</table>")
    if SOURCES:
        H.append('<p class="muted">Sources: ' + "; ".join(f'<a href="{E(u)}">{E(n)}</a>' for n, u in SOURCES) + "</p>")
    write_if_changed(os.path.join(base, "regional-forms.html"), BP.html_page("Regional forms", '<a href="../index.html">← Whole collection</a> · <a href="index.html">All Pokémon</a> · <a href="regional-forms.md">markdown version</a>', "".join(H)))
    return dict(cards=total, forms=forms)


if __name__ == "__main__":
    r = build()
    from fileutil import summary
    print(r, summary())
