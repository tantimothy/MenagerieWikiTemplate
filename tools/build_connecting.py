#!/usr/bin/env python3
"""Connecting-art (panorama) groups: cards whose artwork joins into one scene (connecting-art/index.md|html).

Reads : source/connecting_art.json   {"note", "updated", "groups": [{"slug", "title", "artist", "grid": {"rows", "cols"}, "summary": [..],
                                      "cards": [{"pokemon", "prints": [{"set", "number", "label"}]}], "sources": [{"name", "url"}]}]}
Writes: connecting-art/index.md, connecting-art/index.html
A collection card belongs to a group when its set_group contains a print's "set" and its collector number starts with the print's "number"
(find(card) -> (group, position index) or None). Only groups with a card in the collection should be listed in the file.
Run by build_collection.py; does nothing when the file is missing or has no groups.
"""
import html, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fileutil import write_if_changed

ROOT = os.path.dirname(HERE)
_CACHE = {}


def load(root=ROOT):
    if root not in _CACHE:
        try:
            _CACHE[root] = json.load(open(os.path.join(root, "source", "connecting_art.json"))).get("groups") or []
        except (OSError, ValueError):
            _CACHE[root] = []
    return _CACHE[root]


def _num(v):
    return str(v or "").split("/")[0].strip().lstrip("0").upper()


def matches(card, pos):
    sg, no = str(card.get("set_group") or "").lower(), _num(card.get("collector_no"))
    return any(p["set"].lower() in sg and _num(p["number"]) == no for p in pos["prints"])


def find(card, root=ROOT):
    """(group, index of the card in group['cards']) when the card is part of a connecting-art group, else None."""
    if card.get("slot_type") not in (None, "card"):
        return None
    for g in load(root):
        for i, pos in enumerate(g["cards"]):
            if matches(card, pos):
                return g, i
    return None


def pos_rc(g, i):
    """(row, column), both from 1, of position i of a group: the position's own "row"/"col" when given, else its place in reading order."""
    p, cols = g["cards"][i], g["grid"]["cols"]
    return int(p.get("row") or i // cols + 1), int(p.get("col") or i % cols + 1)


def joined_image(g, complete, root=ROOT):
    """'images/connecting/<slug>.jpg' (relative to menagerie/) when every card of the group is owned and the file exists, else None.
    The file is made by hand: the cards' pictures joined edge to edge into the one scene."""
    rel = f"images/connecting/{g['slug']}.jpg"
    return rel if complete and os.path.exists(os.path.join(root, "menagerie", rel)) else None


def address(g, i):
    r, c = pos_rc(g, i)
    return f"R{r}C{c}"


def size_text(g):
    return f"{g['grid']['rows']}\u00d7{g['grid']['cols']} grid"


def build(cards, card_md, card_html, thumb, ill_slug, root=ROOT):
    """cards: every card of the collection. card_md(c) / card_html(c): link targets from the project root; thumb(c): image path or None.
    Returns the number of groups written."""
    groups = load(root)
    if not groups:
        return 0
    E = lambda v: html.escape(str(v), quote=True)
    md = ["---", "type: index", "title: Connecting art", "tags: [pokemon-tcg, index]", f"groups: {len(groups)}", "---", "# Connecting art (panoramas)", "",
          "Cards whose artwork joins into one scene when placed side by side. Only groups with cards in the collection are listed. [Collection](../index.md) · [HTML](index.html)", ""]
    body = ['<h1>Connecting art (panoramas)</h1><p class="muted">Cards whose artwork joins into one scene when placed side by side. Only groups with cards in the collection are listed.</p>'
            '<style>.pano{display:grid;gap:0;max-width:640px;margin:10px 0}.pano img{width:100%;display:block}.pano .miss{background:var(--card,#eee);aspect-ratio:5/7}</style>']
    for g in groups:
        rows, cols = g["grid"]["rows"], g["grid"]["cols"]
        own = []
        for pos in g["cards"]:
            own.append([c for c in cards if matches(c, pos)])
        at = {pos_rc(g, i): i for i in range(len(g["cards"]))}
        have = sum(1 for o in own if o)
        ils = ill_slug(g.get("artist"))
        md += [f"## {g['title']}", ""]
        for para in g["summary"]:
            md += [para, ""]
        md += [
               f"**Layout: {size_text(g)} ({rows} rows, {cols} columns). In the collection: {have} of {len(g['cards'])} cards.**" + (f" Artist: [{g['artist']}](../illustrators/{ils}.md) · [HTML](../illustrators/{ils}.html)" if ils else f" Artist: {g['artist']}"), ""]
        body.append(f"<h2>{E(g['title'])}</h2>" + "".join(f"<p>{E(p)}</p>" for p in g["summary"]) +
                    f"<p><b>Layout: {E(size_text(g))} ({rows} rows, {cols} columns). In the collection: {have} of {len(g['cards'])} cards.</b>" + (f' Artist: <a href="../illustrators/{E(ils)}.html">{E(g["artist"])}</a>' if ils else f" Artist: {E(g['artist'])}") + "</p>")
        # the scene: one image per grid cell (row, column); cells without a position stay empty
        cells, mdrows = [], [[] for _ in range(rows)]
        for r in range(1, rows + 1):
            for col in range(1, cols + 1):
                i = at.get((r, col))
                pos = g["cards"][i] if i is not None else None
                o = own[i] if i is not None else []
                c = o[0] if o else None
                t = thumb(c) if c else None
                label = f"{pos['pokemon']} ({address(g, i)})" if pos else "no card here"
                cells.append(f'<a href="../{E(card_html(c))}" title="{E(label)}"><img src="../{E(t)}" alt="{E(label)}"></a>' if c and t else f'<div class="miss" title="{E(label)}"></div>')
                mdrows[r - 1].append(f"![\\|110](../{t})" if c and t else "—")
        # the joined picture replaces the separate ones once every card is owned
        rel = joined_image(g, have == len(g["cards"]), root)
        joined = f"../menagerie/{rel}" if rel else None
        if joined:
            body.append(f'<p><img src="{E(joined)}" alt="{E(g["title"])}, joined" style="width:100%;max-width:640px;display:block"></p>')
        else:
            body.append(f'<div class="pano" style="grid-template-columns:repeat({cols},1fr)">' + "".join(cells) + "</div>")
        if g.get("image_note"):
            body.append(f'<p class="muted"><small>{E(g["image_note"])}</small></p>')
        if joined:
            md += [f"![{g['artist']} panorama, joined]({joined})", ""]
        else:
            md += ["| " + " | ".join(f"column {k + 1}" for k in range(cols)) + " |", "|" + "---|" * cols] + ["| " + " | ".join(r) + " |" for r in mdrows] + [""]
        if g.get("image_note"):
            md += [f"*{g['image_note']}*", ""]
        md += ["| Address | Pokémon | In the collection | Print numbers |", "|---|---|---|---|"]
        trs = []
        for i, (pos, o) in enumerate(zip(g["cards"], own)):
            where = "; ".join(f"[{c['album_title']} p{c['page']}/s{c['slot']}](../{card_md(c)}) ({c.get('language')}, {c.get('set_group')} {c.get('collector_no')})" for c in o) or "no"
            whtml = "; ".join(f'<a href="../{E(card_html(c))}">{E(c["album_title"])} p{c["page"]}/s{c["slot"]}</a> ({E(c.get("language"))}, {E(c.get("set_group"))} {E(c.get("collector_no"))})' for c in o) or "no"
            labels = "; ".join(p["label"] for p in pos["prints"])
            md.append(f"| {address(g, i)} (row {pos_rc(g, i)[0]}, column {pos_rc(g, i)[1]}) | {pos['pokemon']} | {where.replace('|', '/')} | {labels} |")
            trs.append(f"<tr><td>{address(g, i)} (row {pos_rc(g, i)[0]}, column {pos_rc(g, i)[1]})</td><td>{E(pos['pokemon'])}</td><td>{whtml}</td><td>{E(labels)}</td></tr>")
        body.append('<table><tr><th>Address</th><th>Pokémon</th><th>In the collection</th><th>Print numbers</th></tr>' + "".join(trs) + "</table>")
        if g.get("sources"):
            md += ["", "Sources: " + "; ".join(f"[{s['name']}]({s['url']})" if s.get("url") else s["name"] for s in g["sources"]), ""]
            body.append("<p class=\"muted\">Sources: " + "; ".join(f'<a href="{E(s["url"])}">{E(s["name"])}</a>' if s.get("url") else E(s["name"]) for s in g["sources"]) + "</p>")
    os.makedirs(os.path.join(root, "connecting-art"), exist_ok=True)
    write_if_changed(os.path.join(root, "connecting-art", "index.md"), "\n".join(md) + "\n")
    import build_pokemon
    write_if_changed(os.path.join(root, "connecting-art", "index.html"), build_pokemon.html_page("Connecting art", '<a href="../index.html">← Whole collection</a> · <a href="index.md">markdown version</a>', "".join(body)))
    return len(groups)


if __name__ == "__main__":
    print(len(load()), "groups")
