#!/usr/bin/env python3
"""The price sites the owner has approved, one list per region (price-sources.md / price-sources.html in the project root).

Reads : source/price_sources.json   {"note", "updated", "regions": [{"region", "sites": [{"name", "url", "use", "status"}]}]}
Writes: price-sources.md, price-sources.html
Run by build_collection.py. Does nothing when the file is missing or has no regions (a new collection).
"""
import html, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fileutil import write_if_changed

ROOT = os.path.dirname(HERE)


def load(root=ROOT):
    f = os.path.join(root, "source", "price_sources.json")
    try:
        return json.load(open(f))
    except (OSError, ValueError):
        return {}


def build(root=ROOT):
    """Write the pages; returns the number of sites listed."""
    d = load(root)
    regions = d.get("regions") or []
    if not regions:
        return 0
    n = sum(len(r.get("sites") or []) for r in regions)
    E = lambda v: html.escape(str(v), quote=True)
    cell = lambda v: str(v).replace("|", "/").replace("\n", " ")
    md = ["---", "type: reference", "title: Price sources", "tags: [pokemon-tcg, index]", f"sites: {n}", "---", "# Price sources", "",
          f"{d.get('note', '')} Last updated {d.get('updated', '')}. [Collection](index.md) · [HTML](price-sources.html) · [Cards to price](unpriced_cards.md)", ""]
    for r in regions:
        md += [f"## {r['region']}", "", "| Site | Use | Status |", "|---|---|---|"]
        md += [f"| {('[' + cell(s['name']) + '](' + s['url'] + ')') if s.get('url') else cell(s['name'])} | {cell(s.get('use', ''))} | {cell(s.get('status', ''))} |" for s in r.get("sites") or []] + [""]
    write_if_changed(os.path.join(root, "price-sources.md"), "\n".join(md) + "\n")
    import build_pokemon
    body = [f'<h1>Price sources</h1><p class="muted">{E(d.get("note", ""))} Last updated {E(d.get("updated", ""))}. <a href="unpriced_cards.html">Cards to price</a></p>']
    for r in regions:
        link = lambda x: f'<a href="{E(x["url"])}">{E(x["name"])}</a>' if x.get("url") else E(x["name"])
        rows = "".join(f'<tr><td>{link(x)}</td><td>{E(x.get("use", ""))}</td><td>{E(x.get("status", ""))}</td></tr>' for x in r.get("sites") or [])
        body.append(f'<h2>{E(r["region"])}</h2><table><tr><th>Site</th><th>Use</th><th>Status</th></tr>{rows}</table>')
    write_if_changed(os.path.join(root, "price-sources.html"), build_pokemon.html_page("Price sources", '<a href="index.html">← Whole collection</a> · <a href="price-sources.md">markdown version</a>', "".join(body)))
    return n


if __name__ == "__main__":
    print(build(), "sites")
