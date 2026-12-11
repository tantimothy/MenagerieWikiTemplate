#!/usr/bin/env python3
"""Trainer characters (Wally, Lillie, Team Rocket...) with their Supporter and Trainer's Pokémon cards.

  python3 tools/build_trainers.py        (also run by build_collection.py; stdlib only)

Reads : source/albums/*/data/page_N.json (via tools/build_sets.load_all), source/trainers.json (aliases, notes); characters come from tools/trainers.py
Writes: trainers/index.html|md       all characters (searchable), plus the Item / Tool / Stadium / Energy kinds
        trainers/<slug>.html|md      one page per character: their cards across all albums
"""
import glob, os, re, sys
from collections import defaultdict, Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
from fileutil import write_if_changed
import build_pokemon as BP
import build_sets as BS
import classify as CL
import trainers as T
from cardname import label as _label

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = "generated_by: tools/build_trainers.py"
E, money = BP.E, BP.money
KINDS = ("supporter", "item", "tool", "stadium", "energy")


def kind_of(c):
    return "Supporter" if CL.trainer_kind(c) == "supporter" else "Trainer's Pokémon"


def build(root=ROOT):
    reg = T.load()
    cards = [c for c in BS.load_all(root) if c.get("slot_type") == "card"]
    by = defaultdict(list)
    kinds = defaultdict(list)
    nochar = []
    for c in cards:
        n = T.character_of(c, reg)
        if n:
            by[n].append(c)
        k = CL.mechanics_of(c)[0]
        if k in KINDS:
            kinds[k].append(c)
            if not n:
                nochar.append(c)
    infos = []
    for name, cs in by.items():
        cs.sort(key=lambda c: (c.get("release_year") or 9999, str(c.get("set_group")), c["album"], c["page"], c["slot"]))
        infos.append(dict(name=name, slug=T.slug(name), cards=cs, info=(reg.get("info") or {}).get(name) or {},
                          market=sum(c["price_market_usd"] for c in cs if isinstance(c.get("price_market_usd"), (int, float))),
                          langs=Counter(re.sub(r"\s*\(.*$", "", c.get("language") or "?") for c in cs),
                          kinds=Counter(kind_of(c) for c in cs)))
    infos.sort(key=lambda i: (-len(i["cards"]), i["name"].lower()))
    base = os.path.join(root, "trainers")
    os.makedirs(base, exist_ok=True)
    written = set()

    def put(path, text):
        write_if_changed(path, text)
        written.add(os.path.normpath(path))

    total = sum(len(i["cards"]) for i in infos)
    for i in infos:
        cs = i["cards"]
        kd = ", ".join(f"{k} {v}" for k, v in i["kinds"].most_common())
        L = ["---", MARK, 'title: "%s"' % i["name"].replace('"', "'"), "tags: [pokemon-tcg, trainer]", f"cards: {len(cs)}", f"market_usd: {i['market']:.2f}", "---", f"# {i['name']}", "",
             f"{len(cs)} card{'s' if len(cs) != 1 else ''} ({kd}) · market {money(i['market'])} · [All trainers](./index.md)", "",
             "Languages: " + ", ".join(f"{k} {v}" for k, v in i["langs"].most_common()), ""]
        if i["info"].get("native"):
            L += [f"Native name: {i['info']['native']}", ""]
        if i["info"].get("background"):
            L += ["## Background", "", i["info"]["background"].strip(), ""]
            if i["info"].get("source"):
                L += [f"Source: {i['info']['source']}", ""]
        L += ["| Card | | Kind | Language | Set | No. | Finish | Where | Market |", "|---|---|---|---|---|---|---|---|---:|"]
        for c in cs:
            ip = BP.img(c)
            im = ("![\\|70](../" + ip + ")") if ip else ""
            L.append(f"| [{_label(c).replace('|', '/')}](../{BP.card_note(c)}) | {im} | {kind_of(c)} | {c.get('language') or ''} | {str(c.get('set_group') or '').replace('|', '/')} ({c.get('release_year') or '?'}) | "
                     f"{c.get('collector_no') or ''} | {BP.short_finish(c).replace('|', '/')} | {c['album_title']} {paths.where(c)} | {money(c.get('price_market_usd'))} |")
        put(os.path.join(base, i["slug"] + ".md"), "\n".join(L) + "\n")
        body = (f'<h1>{E(i["name"])}</h1><p class="muted">{len(cs)} card{"s" if len(cs) != 1 else ""} ({E(kd)}) · market {money(i["market"])}</p>'
                f'<p class="muted">Languages: {E(", ".join(f"{k} {v}" for k, v in i["langs"].most_common()))}</p>' + (f'<p class="muted">Native name: {E(i["info"]["native"])}</p>' if i["info"].get("native") else "") + ("<h3>Background</h3>" + BP.prose_html(i["info"]["background"]) if i["info"].get("background") else "") + BP.cards_grid(cs, "../"))
        put(os.path.join(base, i["slug"] + ".html"), BP.html_page(i["name"], f'<a href="../index.html">← Whole collection</a> · <a href="index.html">All trainers</a> · <a href="{E(i["slug"])}.md">markdown version</a>', body))

    nochar.sort(key=lambda c: (KINDS.index(CL.mechanics_of(c)[0]), _label(c).lower(), c["album"], c["page"], c["slot"]))
    kind_rows = [(k, CL.MECH[k][0], len(kinds[k])) for k in KINDS if kinds[k]]
    I = ["---", MARK, "title: Trainers", "tags: [pokemon-tcg, index]", f"trainers: {len(infos)}", f"cards: {total}", "---", "# Trainers", "",
         f"{len(infos)} Trainer characters on {total} Supporter and Trainer's Pokémon cards. [Collection](../index.md) · [All Pokémon](../pokemon/index.md) · [HTML view](index.html) · [Card mechanics](../mechanics/index.md)", "",
         "## By kind of Trainer card", ""] + [f"- [{t}](../mechanics/{k}.md): {n} cards" for k, t, n in kind_rows] + [
         "", "## Characters", "", "| Trainer | Cards | Market | Kinds | Languages |", "|---|---:|---:|---|---|"]
    for i in infos:
        I.append(f"| [{i['name'].replace('|', '/')}]({i['slug']}.md) | {len(i['cards'])} | {money(i['market'])} | {', '.join(f'{k} {v}' for k, v in i['kinds'].most_common())} | {', '.join(i['langs'])} |")
    I += ["", f"## Trainer cards with no character ({len(nochar)})", "",
          "Items, Tools, Stadiums and Supporters that are not tied to a Trainer character.", "",
          "| Card | | Kind | Language | Set | No. | Where | Market |", "|---|---|---|---|---|---:|---|---:|"]
    for c in nochar:
        ip = BP.img(c)
        im = ("![\\|70](../" + ip + ")") if ip else ""
        I.append(f"| [{_label(c).replace('|', '/')}](../{BP.card_note(c)}) | {im} | {CL.MECH[CL.mechanics_of(c)[0]][0]} | {c.get('language') or ''} | {str(c.get('set_group') or '').replace('|', '/')} ({c.get('release_year') or '?'}) | "
                 f"{c.get('collector_no') or ''} | {c['album_title']} {paths.where(c)} | {money(c.get('price_market_usd'))} |")
    put(os.path.join(base, "index.md"), "\n".join(I) + "\n")
    H = [f'<h1>Trainers</h1><p class="muted">{len(infos)} Trainer characters on {total} Supporter and Trainer\'s Pokémon cards. Other Trainer cards: ' +
         " · ".join(f'<a href="../mechanics/{k}.html">{E(t)}</a> ({n})' for k, t, n in kind_rows) + '.</p>',
         '<p><input id="q" placeholder="Filter by name" oninput="f()"></p><div id="list">']
    for i in infos:
        H.append(f'<details class="ill" data-a="{E(i["name"].lower())}"><summary><b>{E(i["name"])}</b>{" " + E(i["info"]["native"]) if i["info"].get("native") else ""} <small>— {len(i["cards"])} cards · {money(i["market"])} · <a href="{E(i["slug"])}.html">page</a></small></summary>' + BP.cards_grid(i["cards"], "../") + '</details>')
    for k in KINDS:
        ks = [c for c in nochar if CL.mechanics_of(c)[0] == k]
        if ks:
            H.append(f'<details class="ill" data-a="no character {E(CL.MECH[k][0].lower())}"><summary><b>{E(CL.MECH[k][0])} cards with no character</b> <small>— {len(ks)} cards</small></summary>' + BP.cards_grid(ks, "../") + '</details>')
    H.append('</div><script>function f(){var q=document.getElementById("q").value.toLowerCase();document.querySelectorAll("details.ill").forEach(function(d){d.style.display=(!q||d.getAttribute("data-a").indexOf(q)>=0)?"":"none"})}</script>')
    put(os.path.join(base, "index.html"), BP.html_page("Trainers", '<a href="../index.html">← Whole collection</a> · <a href="../pokemon/index.html">All Pokémon</a> · <a href="index.md">markdown version</a>', "".join(H)))
    for f in glob.glob(os.path.join(base, "*.md")) + glob.glob(os.path.join(base, "*.html")):
        if os.path.normpath(f) not in written:
            os.remove(f)
    return dict(trainers=infos, cards=total)


if __name__ == "__main__":
    r = build()
    from fileutil import summary
    print(f"{len(r['trainers'])} trainers, {r['cards']} cards; {summary()}")
