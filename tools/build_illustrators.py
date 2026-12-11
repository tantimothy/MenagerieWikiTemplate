#!/usr/bin/env python3
"""One page per illustrator: every card of theirs across all albums.

  python3 tools/build_illustrators.py        (also run by build_collection.py; stdlib only)

Reads : source/albums/*/data/page_N.json (`illustrator`), illustrators.json (native-script names + sources)
Writes: illustrators/index.html           all illustrators (searchable, sortable), thumbnails per card
        illustrators/index.md             list with counts
        illustrators/<slug>.md            one generated note per illustrator: native name, totals, cards grouped by set/year
Fan-made cards are listed too, marked "(fan-made)": their credit is the creator recorded in `fan_source`.
"""
import glob, html, json, os, re, sys, zlib
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
import imagepaths
from fileutil import write_if_changed
import illustrators as ILL
import build_pokemon as BP
from cardname import label as _label

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = "generated_by: tools/build_illustrators.py"
E = lambda v: html.escape("" if v is None else str(v))
NUM = (int, float)
LANG = {"Japanese": "JP", "Korean": "KR", "Simplified Chinese": "CN", "Traditional Chinese": "TW", "Thai": "TH"}


def money(v):
    return f"US${v:,.2f}" if isinstance(v, NUM) else "—"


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
            if s.get("slot_type") == "card" and s.get("illustrator"):
                cards.append(dict(s, album=album, album_title=title,
                                  _fan=bool(s.get("fan_made")) or s.get("set_group") == "Unofficial / fan-made"))
    return cards


def lang_tag(c):
    l = re.sub(r"\s*\(.*$", "", c.get("language") or "")
    return "" if not l or l.startswith("English") else LANG.get(l, l)


def card_note(c):
    subj = re.sub(r"\s*[(#\[].*$", "", str(c.get("subject") or "")).strip() or "card"
    return f"albums/{c['album']}/inventory/cards/p{c['page']:02d}-s{c['slot']}-{re.sub(r'[^A-Za-z0-9]+', '-', subj).strip('-').lower()[:60] or 'x'}{paths.note_tail(c)}.md"


def img(c, root=ROOT):
    return imagepaths.best(c, root)


def short_finish(c):
    return re.split(r"[;(]", str(c.get("finish_rarity") or ""))[0].strip()[:34]


CSS = ("""body{font:14px/1.45 -apple-system,system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0 auto;padding:0 16px 60px;max-width:1200px}
:root{--bg:#fafafa;--fg:#1c1c1e;--card:#fff;--line:#ddd;--muted:#666;--accent:#2563eb}@media(prefers-color-scheme:dark){:root{--bg:#16161a;--fg:#eee;--card:#222228;--line:#3a3a42;--muted:#9a9aa5;--accent:#6ea0ff}}
a{color:var(--accent)}.muted,small{color:var(--muted)}details.ill{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:2px 12px;margin:6px 0}summary{cursor:pointer;padding:5px 0}
.grid{display:flex;flex-wrap:wrap;gap:8px;margin:6px 0 10px}.c{width:118px;font-size:11px}.c img{width:118px;height:165px;object-fit:contain;border-radius:4px;display:block;background:#0001}.c .noimg{height:60px}
input{padding:6px 10px;width:280px;font-size:14px}button{margin-right:6px;padding:4px 10px}""")


def grid(cs, up):
    out = ['<div class="grid">']
    for c in cs:
        ip = img(c)
        t = " · ".join(x for x in (c.get("set_group"), c.get("collector_no"), short_finish(c), lang_tag(c)) if x)
        out.append(f'<div class="c"><a href="{up}albums/{c["album"]}/inventory/index.html#{paths.anchor(c)}">' + (f'<img loading="lazy" src="{up}{E(ip)}" alt="">' if ip else '<div class="noimg">no image</div>') +
                   f'</a>{E(_label(c))}{" (fan-made)" if c["_fan"] else ""}<br><small>{E(t)}<br>{E(c["album_title"])} {paths.where(c)} · {money(c.get("price_market_usd"))}</small></div>')
    out.append('</div>')
    return "".join(out)


def gallery_html(i):
    if not i["gitems"]:
        return ""
    g = i["gallery"]
    return (f'<h3>{E(g.get("title") or "Gallery")}</h3><div class="grid">' + "".join(
        f'<figure style="margin:0;width:240px"><a href="../menagerie/{E(x["path"])}"><img src="../menagerie/{E(x["path"])}" alt="{E(x["caption"] or x["file"])}" style="width:240px;height:auto;border-radius:4px" loading="lazy"></a>'
        + (f'<figcaption class="muted">{E(x["caption"])}</figcaption>' if x["caption"] else "") + '</figure>' for x in i["gitems"]) + '</div>'
        + (f'<p class="muted">{E(g["credit"])}</p>' if g.get("credit") else ""))


def build(root=ROOT):
    reg = ILL.load()
    cards = load_cards(root)
    by = defaultdict(list)
    for c in cards:
        by[str(c["illustrator"]).strip()].append(c)
    used = {}
    infos = []
    for name, cs in by.items():
        sl = ILL.slug(name)
        if sl in used and used[sl] != name:            # two names slugify alike: disambiguate
            sl = f"{sl}-{zlib.crc32(name.encode()) % 1000}"
        used[sl] = name
        cs.sort(key=lambda c: (c.get("release_year") or 9999, str(c.get("set_group")), c["album"], c["page"], c["slot"]))
        e = reg.get(name) or {}
        infos.append(dict(name=name, slug=sl, native=e.get("native"), source=e.get("source"), background=e.get("background"), cards=cs, gallery=e.get("gallery"), gitems=ILL.gallery_items(name, e, root),
                          market=sum(c["price_market_usd"] for c in cs if isinstance(c.get("price_market_usd"), NUM)),
                          albums=sorted({c["album_title"] for c in cs}),
                          langs=Counter((re.sub(r"\s*\(.*$", "", c.get("language") or "?") for c in cs)),
                          sets=Counter(c.get("set_group") for c in cs),
                          years=[c["release_year"] for c in cs if isinstance(c.get("release_year"), int)]))
    infos.sort(key=lambda i: (-len(i["cards"]), i["name"].lower()))
    os.makedirs(os.path.join(root, "illustrators"), exist_ok=True)
    written = set()

    def disp(i):
        return f"{i['name']} ({i['native']})" if i["native"] else i["name"]

    # ---------------- per-illustrator notes
    for i in infos:
        cs = i["cards"]
        L = ["---", MARK, f"title: {json.dumps(i['name'], ensure_ascii=False)}", "tags: [pokemon-tcg, illustrator]", f"illustrator: {json.dumps(i['name'], ensure_ascii=False)}",
             f"illustrator_native: {json.dumps(i['native'], ensure_ascii=False) if i['native'] else 'null'}", f"cards: {len(cs)}", f"market_usd: {i['market']:.2f}", "---",
             f"# {disp(i)}", "",
             f"{len(cs)} card{'s' if len(cs) != 1 else ''} · market {money(i['market'])} · "
             + (f"{min(i['years'])}–{max(i['years'])} · " if i["years"] else "") + f"albums: {', '.join(i['albums'])} · [All illustrators](./index.md)", ""]
        L += ["Elsewhere: " + " · ".join(f"[{lab}]({url})" for lab, url in ILL.links(reg, i["name"])), ""]
        if i["native"] and i["source"]:
            L += [f"Native name source: {i['source']}", ""]
        L += ["Languages: " + ", ".join(f"{k} {v}" for k, v in i["langs"].most_common()), ""]
        if i["background"]:
            L += ["## Background", "", i["background"].strip(), ""]
        if i["gitems"]:
            g = i["gallery"]
            L += [f"## {g.get('title') or 'Gallery'}", ""] + [f"![{(x['caption'] or x['file']).replace(']', '')}](../menagerie/{x['path']})" + (f"  \n{x['caption']}" if x["caption"] else "") + "\n" for x in i["gitems"]]
            if g.get("credit"):
                L += [f"*{g['credit']}*", ""]
        cur = None
        L += ["| Card | | Language | Set | No. | Finish | Where | Market |", "|---|---|---|---|---|---|---|---:|"]
        for c in cs:
            ip = img(c)
            im = ("![\\|70](../" + ip + ")") if ip else ""
            lab = _label(c).replace("|", "/") + (" (fan-made)" if c["_fan"] else "")
            L.append(f"| [{lab}](../{card_note(c)}) | {im} | {c.get('language') or ''} | {str(c.get('set_group') or '').replace('|', '/')} ({c.get('release_year') or '?'}) | "
                     f"{c.get('collector_no') or ''} | {short_finish(c).replace('|', '/')} | {c['album_title']} {paths.where(c)} | {money(c.get('price_market_usd'))} |")
        pth = os.path.join(root, "illustrators", i["slug"] + ".md")
        write_if_changed(pth, "\n".join(L) + "\n")
        written.add(os.path.normpath(pth))
        yr = f"{min(i['years'])}–{max(i['years'])} · " if i["years"] else ""
        page = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{E(i["name"])}</title><style>{CSS}</style></head><body>'
                f'<p><a href="../index.html">← Whole collection</a> · <a href="index.html">All illustrators</a> · <a href="{E(i["slug"])}.md">markdown version</a></p>'
                f'<h1>{E(disp(i))}</h1><p class="muted">{len(cs)} card{"s" if len(cs) != 1 else ""} · market {money(i["market"])} · {yr}albums: {E(", ".join(i["albums"]))}</p>'
                + '<p>' + " · ".join(f'<a href="{E(url)}" target="_blank" rel="noopener">{E(lab)}</a>' for lab, url in ILL.links(reg, i["name"])) + '</p>'
                + (f'<p class="muted">Native name source: {E(i["source"])}</p>' if i["native"] and i["source"] else "")
                + f'<p class="muted">Languages: {E(", ".join(f"{k} {v}" for k, v in i["langs"].most_common()))}</p>' + ("<h3>Background</h3>" + BP.prose_html(i["background"]) if i["background"] else "") + gallery_html(i) + grid(cs, "../") + '</body></html>')
        write_if_changed(os.path.join(root, "illustrators", i["slug"] + ".html"), page)

    # ---------------- index.md
    I = ["---", MARK, "title: Illustrators", "tags: [pokemon-tcg, index]", f"illustrators: {len(infos)}", f"cards: {len(cards)}", "---", "# Cards by illustrator", "",
         f"{len(infos)} illustrators credited on {len(cards)} cards (native-script name shown when a source states it). [Collection](../index.md) · [HTML view](index.html) · [By Pokémon](../pokemon/index.md)", "",
         "| Illustrator | Cards | Market | Years | Albums |", "|---|---:|---:|---|---|"]
    for i in infos:
        yr = f"{min(i['years'])}–{max(i['years'])}" if i["years"] else ""
        I.append(f"| [{disp(i).replace('|', '/')}]({i['slug']}.md) | {len(i['cards'])} | {money(i['market'])} | {yr} | {', '.join(i['albums'])} |")
    write_if_changed(os.path.join(root, "illustrators", "index.md"), "\n".join(I) + "\n")
    written.add(os.path.normpath(os.path.join(root, "illustrators", "index.md")))

    # ---------------- index.html
    css = CSS
    H = [f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Cards by illustrator</title><style>{css}</style></head><body>',
         '<p><a href="../index.html">← Whole collection</a> · <a href="../pokemon/index.html">By Pokémon</a> · <a href="index.md">markdown view</a></p><h1>Cards by illustrator</h1>',
         f'<p class="muted">{len(infos)} illustrators credited on {len(cards)} cards. The native-script name appears when a source states it. Open an illustrator to see their cards; the note link goes to the markdown page.</p>',
         '<p><input id="q" placeholder="Filter by name (e.g. morii, 森井)" oninput="f()"> <button onclick="s(\'n\')">Sort by cards</button><button onclick="s(\'a\')">Sort A–Z</button></p><div id="list">']
    for i in infos:
        H.append(f'<details class="ill" data-n="{len(i["cards"])}" data-a="{E(i["name"].lower())}"><summary><b>{E(disp(i))}</b> <small>— {len(i["cards"])} cards · {money(i["market"])} · '
                 f'{E(", ".join(i["albums"]))} · <a href="{E(i["slug"])}.html">page</a> · ' + " · ".join(f'<a href="{E(url)}" target="_blank" rel="noopener">{E(lab)}</a>' for lab, url in ILL.links(reg, i["name"])) + '</small></summary><div class="grid">')
        for c in i["cards"]:
            ip = img(c)
            t = " · ".join(x for x in (c.get("set_group"), c.get("collector_no"), short_finish(c), lang_tag(c)) if x)
            H.append(f'<div class="c"><a href="../albums/{c["album"]}/inventory/index.html#{paths.anchor(c)}">' + (f'<img loading="lazy" src="../{E(ip)}" alt="">' if ip else '<div class="noimg">no image</div>') +
                     f'</a>{E(_label(c))}{" (fan-made)" if c["_fan"] else ""}<br><small>{E(t)}<br>{E(c["album_title"])} {paths.where(c)} · {money(c.get("price_market_usd"))}</small></div>')
        H.append('</div></details>')
    H.append('</div><script>function f(){var q=document.getElementById("q").value.toLowerCase();document.querySelectorAll("details.ill").forEach(function(d){var t=(d.getAttribute("data-a")+" "+d.querySelector("summary").textContent).toLowerCase();d.style.display=(!q||t.indexOf(q)>=0)?"":"none"})}'
             'function s(k){var l=document.getElementById("list"),a=Array.prototype.slice.call(l.children);a.sort(function(x,y){return k=="n"?(y.getAttribute("data-n")-x.getAttribute("data-n")):x.getAttribute("data-a").localeCompare(y.getAttribute("data-a"))});a.forEach(function(e){l.appendChild(e)})}</script></body></html>')
    write_if_changed(os.path.join(root, "illustrators", "index.html"), "\n".join(H))
    for f in glob.glob(os.path.join(root, "illustrators", "*.md")):
        if os.path.normpath(f) not in written and MARK in open(f).read(300):
            os.remove(f)
    return dict(illustrators=infos, cards=len(cards))


if __name__ == "__main__":
    r = build()
    from fileutil import summary
    print(f"{len(r['illustrators'])} illustrators, {r['cards']} cards; {summary()}")
