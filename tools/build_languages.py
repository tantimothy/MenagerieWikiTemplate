#!/usr/bin/env python3
"""Browse the collection by card LANGUAGE.

  python3 tools/build_languages.py        (also run by build_collection.py; stdlib only)

Reads : source/albums/*/data/page_N.json (via tools/build_sets.load_all, fan-made cards included)
Writes: languages/index.html|md     every language with counts, value and a short note on that print run
        languages/<key>.html|md      one page per language, cards grouped by set (oldest first)
English variants (Pokémon TCG Pocket art) stay under English with a badge in the Language column; Chinese holds Simplified and
Traditional as sections; fan-made / unofficial cards form their own group because they have no language edition.
"""
import glob, json, os, sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
from fileutil import write_if_changed
import build_pokemon as BP
import build_sets as BS
from cardname import label as _label

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = "generated_by: tools/build_languages.py"
E, money = BP.E, BP.money

GROUPS = [
    ("japanese", "Japanese", "The original language of the game: Japanese cards come first, usually months before the English edition, and many sets (promos, "
     "Trainer Gallery art, high-class packs) never get an English equivalent. Japanese prints are not legal in English-language events."),
    ("english", "English", "English-language cards for North America, the UK, Europe and Australia. The English game began with Base Set in January 1999; "
     "these prints are legal in English-language Standard or Expanded play depending on their regulation mark. Variants with Pokémon TCG Pocket art are marked in the Language column."),
    ("chinese", "Chinese", "Chinese-language cards. Simplified Chinese is the mainland China edition (sold in China since 2021-2022 and priced by a small, separate market); "
     "Traditional Chinese is the Taiwan / Hong Kong edition. Prices are rough because few listings exist."),
    ("korean", "Korean", "Korean-language cards. Korean prints usually follow the Japanese set list with their own card numbering. This inventory uses the Japanese print as the "
     "reference image, stats and price where no Korean data exists, and says so on each card."),
    ("thai", "Thai", "Thai-language cards for Thailand, a small print run with little pricing data, so values are rough."),
    ("fan-made", "Fan-made / unofficial", "Custom or fan-art cards and unofficial proxies. They have no language edition and no market price."),
    ("other", "Other", "Cards whose language is not recorded."),
]
PAGE = {"fan-made": "../fan/index"}   # no language page: the index links straight to the fan/ pages
TITLE = {k: t for k, t, _ in GROUPS}
ABOUT = {k: a for k, _, a in GROUPS}


def group_of(c):
    if c.get("fan_made") or c.get("set_group") == "Unofficial / fan-made":
        return "fan-made"
    lang = str(c.get("language") or "")
    for key, word in (("english", "English"), ("japanese", "Japanese"), ("chinese", "Chinese"), ("korean", "Korean"), ("thai", "Thai")):
        if lang.startswith(word) or (key == "chinese" and "Chinese" in lang):
            return key
    return "other"


def total(cs):
    return sum(c["price_market_usd"] for c in cs if isinstance(c.get("price_market_usd"), (int, float)))


def by_set(cs):
    d = defaultdict(list)
    for c in cs:
        d[BS.set_name_of(c)].append(c)
    return sorted(d.items(), key=lambda kv: (min(c.get("release_date") or str(c.get("release_year") or "9999") for c in kv[1]), kv[0]))


def table_md(cs, up):
    out = ["| Card | | Language | No. | Finish | Where | Market |", "|---|---|---|---|---|---|---:|"]
    for c in cs:
        ip = BP.img(c)
        im = ("![\\|70](" + up + ip + ")") if ip else ""
        out.append(f"| [{_label(c).replace('|', '/')}]({up}{BP.card_note(c)}) | {im} | {c.get('language') or ''} | {c.get('collector_no') or ''} | "
                   f"{BP.short_finish(c).replace('|', '/')} | {c['album_title']} {paths.where(c)} | {money(c.get('price_market_usd'))} |")
    return out


def build(root=ROOT):
    cards = BS.load_all(root)
    groups = defaultdict(list)
    for c in cards:
        groups[group_of(c)].append(c)
    base = os.path.join(root, "languages")
    os.makedirs(base, exist_ok=True)
    keys = [k for k, _, _ in GROUPS if groups.get(k)]
    written = set()
    for k in keys:
        if k == "fan-made":
            continue   # no page here: the language index links straight to the fan/ pages
        cs = groups[k]
        sets = by_set(cs)
        subs = defaultdict(int)
        for c in cs:
            subs[str(c.get("language") or "—")] += 1
        sub_txt = ", ".join(f"{n} {l}" for l, n in sorted(subs.items(), key=lambda kv: -kv[1])) if len(subs) > 1 else ""
        # markdown
        M = ["---", MARK, f"title: {json.dumps(TITLE[k] + ' cards')}", "tags: [pokemon-tcg, language]", f"cards: {len(cs)}", f"market_usd: {total(cs):.2f}", "---", f"# {TITLE[k]} cards", "", ABOUT[k], "",
             f"{len(cs)} cards in {len(sets)} sets · market {money(total(cs))}" + (f" · {sub_txt}" if sub_txt else "") + " · [All languages](./index.md) · [Collection](../index.md)", ""]
        H = [f'<h1>{E(TITLE[k])} cards</h1><p>{E(ABOUT[k])}</p><p class="muted">{len(cs)} cards in {len(sets)} sets · market {money(total(cs))}' + (f' · {E(sub_txt)}' if sub_txt else '') + '</p>']
        for sname, scs in sets:
            scs = sorted(scs, key=lambda c: (c["album"], c["page"], c["slot"]))
            ser = scs[0].get("series") or ""
            M += [f"## {sname}", "", f"{ser} · {scs[0].get('release_date') or scs[0].get('release_year') or ''} · {len(scs)} cards · [set page](../sets/{BS.safe(sname)}.md)", ""] + table_md(scs, "../") + [""]
            H.append(f'<h3>{E(sname)} <small class="muted">{E(ser)} · {E(scs[0].get("release_date") or scs[0].get("release_year") or "")} · {len(scs)} cards · <a href="../sets/{BS.safe(sname)}.html">set page</a></small></h3>' + BP.cards_grid(scs, "../"))
        write_if_changed(os.path.join(base, k + ".md"), "\n".join(M) + "\n")
        write_if_changed(os.path.join(base, k + ".html"), BP.html_page(TITLE[k] + " cards", f'<a href="../index.html">← Whole collection</a> · <a href="index.html">All languages</a> · <a href="{k}.md">markdown version</a>', "".join(H)))
        written.update(os.path.normpath(os.path.join(base, k + e)) for e in (".md", ".html"))
    # index
    I = ["---", MARK, "title: Cards by language", "tags: [pokemon-tcg, index]", "---", "# Cards by language", "",
         "Every card grouped by the language of the print. [Collection](../index.md) · [HTML view](index.html)", "",
         "| Language | Cards | Sets | Market | About |", "|---|---:|---:|---:|---|"]
    H = ['<h1>Cards by language</h1><p>Every card grouped by the language of the print; fan-made cards are separate. Each page groups its cards by set.</p>',
         '<table><tr><th>Language</th><th class="n">Cards</th><th class="n">Sets</th><th class="n">Market</th><th>About</th></tr>']
    for k in keys:
        cs = groups[k]
        I.append(f"| [{TITLE[k]}]({PAGE.get(k, k)}.md) | {len(cs)} | {len(by_set(cs))} | {money(total(cs))} | {ABOUT[k]} |")
        H.append(f'<tr><td><a href="{PAGE.get(k, k)}.html"><b>{E(TITLE[k])}</b></a></td><td class="n">{len(cs)}</td><td class="n">{len(by_set(cs))}</td><td class="n">{money(total(cs))}</td><td>{E(ABOUT[k])}</td></tr>')
    H.append('</table>')
    write_if_changed(os.path.join(base, "index.md"), "\n".join(I) + "\n")
    write_if_changed(os.path.join(base, "index.html"), BP.html_page("Cards by language", '<a href="../index.html">← Whole collection</a> · <a href="index.md">markdown version</a>', "".join(H)))
    written.update(os.path.normpath(os.path.join(base, "index" + e)) for e in (".md", ".html"))
    for f in glob.glob(os.path.join(base, "*.md")) + glob.glob(os.path.join(base, "*.html")):
        if os.path.normpath(f) not in written and (f.endswith(".html") or MARK in open(f).read(300)):
            os.remove(f)
    return dict(keys=keys, stats={k: (len(groups[k]), total(groups[k])) for k in keys}, titles=TITLE)


if __name__ == "__main__":
    r = build()
    from fileutil import summary
    print(f"{len(r['keys'])} language groups: {r['stats']}; {summary()}")
