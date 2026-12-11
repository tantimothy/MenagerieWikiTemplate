#!/usr/bin/env python3
"""Build deck documents from decks/*.json (the source of truth) and the card inventory.

  python3 tools/build_decks.py            (run from anywhere; stdlib only; also run by build_collection.py)

Reads : decks/<slug>.json            hand/agent-authored deck definitions (schema: README.md "Decks")
        source/albums/*/data/...  what is actually owned (ownership, copies, prices are COMPUTED, never authored)
Writes: decks/<slug>.md              one generated note per deck (Obsidian or any markdown wiki)
        decks/index.md, decks/index.html   overview + every deck in full (with card images)
Only changed files are rewritten (tools/fileutil.write_if_changed). Hand-written decks/*.md are never overwritten
unless a decks/<slug>.json with the same slug exists (then the .md is generated from it).
"""
import glob, html, json, os, re, sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
import imagepaths
from fileutil import write_if_changed

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = "generated_by: tools/build_decks.py"
SECTIONS = ["pokemon", "item", "tool", "supporter", "stadium", "energy"]
SECTION_TITLE = {"pokemon": "Pokémon", "item": "Trainer — Items", "tool": "Trainer — Tools", "supporter": "Trainer — Supporters",
                 "stadium": "Trainer — Stadiums", "energy": "Energy"}
E = lambda v: html.escape("" if v is None else str(v))
NUM = (int, float)


def money(v):
    return f"US${v:,.2f}" if isinstance(v, NUM) else "—"


def norm(n):
    n = re.sub(r"\s*[(#\[].*$", "", str(n or "")).strip().lower().replace("’", "'").replace("-", " ")
    return re.sub(r"\s+", " ", n)


def slugify(name):
    return re.sub(r"[^A-Za-z0-9]+", "-", str(name)).strip("-").lower()[:60] or "x"


def load_inventory(root=ROOT):
    inv = defaultdict(list)
    for f in sorted(paths.page_files(root)):
        if not re.search(r"page_\d+\.json$", f):
            continue
        album = paths.album_of(f)
        try:
            meta = json.load(open(paths.meta_path(album, root)))
        except OSError:
            meta = {}
        for s in paths.all_slots(json.load(open(f))):
            if s.get("slot_type") == "card" and not s.get("fan_made") and s.get("set_group") != "Unofficial / fan-made":
                c = dict(s, album=album, album_title=meta.get("title") or album)
                inv[norm(c.get("subject"))].append(c)
    return inv


def ref(c):
    return paths.card_id(c)  # album:page:slot, a stacked (hidden) card album:page:slot#n


def card_note(c):
    subj = re.sub(r"\s*[(#\[].*$", "", str(c.get("subject") or "")).strip() or "card"
    return f"albums/{c['album']}/inventory/cards/p{c['page']:02d}-s{c['slot']}-{slugify(subj)}{paths.note_tail(c)}.md"


def img_path(c, root=ROOT):
    return imagepaths.best(c, root)


def plan_entry(e, inv, used):
    """Assign owned copies to one deck entry. Returns dict with candidates, taken (list), warnings."""
    names = {norm(e["name"])} | {norm(a) for a in e.get("alt_names", [])} | {norm(a) for a in e.get("match", [])}
    cands = [c for n in names for c in inv.get(n, [])]
    warnings = []
    taken = []
    for r in e.get("use", []):
        c = next((x for x in cands if ref(x) == r), None)
        if c is None:
            warnings.append(f"pinned copy {r} is not an owned card named {e['name']}")
        elif ref(c) not in used and len(taken) < e["qty"]:
            taken.append(c)
    hint = [t for t in re.split(r"[^a-z0-9]+", str(e.get("print") or "").lower()) if len(t) > 1]

    def key(c):
        blob = f"{c.get('set_group')} {c.get('collector_no')} {c.get('set_name')}".lower()
        hits = sum(1 for t in hint if t in blob)
        return (-hits, (c.get("language") or "").startswith("English") is False, c["album"], c["page"], c["slot"])

    for c in sorted((x for x in cands if ref(x) not in used and x not in taken), key=key):
        if len(taken) >= e["qty"]:
            break
        taken.append(c)
    for c in taken:
        used.add(ref(c))
    return {"candidates": cands, "taken": taken, "warnings": warnings}


def unit_price(e, plan):
    if isinstance(e.get("est_unit_usd"), NUM):
        return e["est_unit_usd"], e.get("est_source") or "author estimate"
    ps = sorted(c["price_market_usd"] for c in plan["candidates"] if isinstance(c.get("price_market_usd"), NUM))
    if ps:
        return ps[len(ps) // 2], "median market price of owned copies"
    return None, None


def fmt_of(copies):
    """Format a group of owned copies can be played in: Standard / Expanded / Casual (English prints only count for official formats)."""
    if not copies:
        return ""
    if any(lang_tag(c) for c in copies):
        return "Casual (" + "/".join(sorted({lang_tag(c) for c in copies if lang_tag(c)})) + ")"
    if all(c.get("legal_standard") for c in copies):
        return "Standard"
    if all(c.get("legal_expanded") for c in copies):
        return "Expanded"
    return "Casual"


def analyse(deck, inv):
    used = set()
    rows = []
    for e in deck["cards"]:
        plan = plan_entry(e, inv, used)
        owned = len(plan["taken"])
        buy = e["qty"] - owned
        up, src = unit_price(e, plan)
        rows.append(dict(e=e, plan=plan, owned=owned, buy=buy, unit=up, unit_src=src,
                         subtotal=(buy * up) if (buy and up is not None) else (0.0 if not buy else None)))
    tot = sum(r["subtotal"] for r in rows if isinstance(r["subtotal"], NUM))
    non_en = sum(1 for r in rows for c in r["plan"]["taken"] if lang_tag(c))
    fmts = [fmt_of(r["plan"]["taken"]) for r in rows if r["plan"]["taken"]]
    return dict(owned_standard=sum(1 for r in rows for c in r["plan"]["taken"] if not lang_tag(c) and c.get("legal_standard")),
                owned_expanded=sum(1 for r in rows for c in r["plan"]["taken"] if not lang_tag(c) and c.get("legal_expanded")),
                non_english=non_en, rows=rows, size=sum(r["e"]["qty"] for r in rows), owned=sum(r["owned"] for r in rows),
                buy=sum(r["buy"] for r in rows), est_buy=round(tot, 2), unpriced=sum(1 for r in rows if r["buy"] and r["subtotal"] is None))


LANG_ABBR = {"Japanese": "JP", "Korean": "KR", "Simplified Chinese": "CN", "Traditional Chinese": "TW", "Thai": "TH"}


def lang_tag(c):
    l = re.sub(r"\s*\(.*$", "", c.get("language") or "")
    return "" if not l or l.startswith("English") else LANG_ABBR.get(l, l)


def loc(c):
    t = lang_tag(c)
    return f"{c['album'].replace('album', 'A')} {paths.where(c)}" + (f" {t}" if t else "")


def deck_md(deck, a):
    L = ["---", f"title: {json.dumps(deck['title'], ensure_ascii=False)}", "type: deck", f"description: {json.dumps(deck['description'], ensure_ascii=False)}",
         "tags: [pokemon-tcg, deck]", f"status: {deck.get('status', 'suggestion')}", f"format: {json.dumps(deck.get('format', ''), ensure_ascii=False)}",
         f"energy_type: [{', '.join(deck.get('energy_type', []))}]", f"keywords: [{', '.join(deck.get('keywords', []))}]",
         f"author: {deck.get('author', '')}", f"created: {deck.get('created', '')}", f"deck_size: {a['size']}", f"cards_owned: {a['owned']}",
         f"cards_to_buy: {a['buy']}", f"owned_standard_legal_english: {a['owned_standard']}", f"owned_expanded_legal_english: {a['owned_expanded']}", f"non_english_copies: {a['non_english']}", f"est_buy_usd: {a['est_buy']:.2f}", "---", f"# {deck['title']}", "",
         f"**Format:** {deck.get('format', '')} · **Status:** {deck.get('status', 'suggestion')} · **Size:** {a['size']} cards"
         f" · **Owned:** {a['owned']} · **To buy:** {a['buy']} (≈ {money(a['est_buy'])}" + (f", {a['unpriced']} lines unpriced" if a['unpriced'] else "") + ")"
         + f" · **Format of owned copies:** {a['owned_standard']} Standard-legal and {a['owned_expanded']} Expanded-legal English cards out of {a['owned']} (official-format legality also depends on the cards still to buy)"
         + (f" · **{a['non_english']} owned copies are non-English** (tagged JP/KR/CN/TH below; fine for casual play, not tournament-legal alongside English text)" if a['non_english'] else ""), "",
         f"**Strategy:** {deck.get('strategy', '')}", "", "Ownership, copies and prices below are computed from the inventory (`source/albums/*/data`); "
         f"edit [{deck['slug']}.json]({deck['slug']}.json), not this file.", "", "## Decklist", ""]
    for sec in SECTIONS:
        rows = [r for r in a["rows"] if r["e"]["section"] == sec]
        if not rows:
            continue
        n = sum(r["e"]["qty"] for r in rows)
        L += [f"### {SECTION_TITLE[sec]} ({n})", "", "| Qty | Card | Print | Have | Format | Where | Buy | Est. each | Subtotal |", "|---:|---|---|---:|---|---|---:|---:|---:|"]
        for r in rows:
            e = r["e"]
            where = "; ".join(f"[{loc(c)}](../{card_note(c)})" for c in r["plan"]["taken"]) or "—"
            extra = len(r["plan"]["candidates"]) - r["owned"]
            if extra > 0 and r["plan"]["taken"]:
                where += f" (+{extra} more owned)"
            name = e["name"] + (" / " + " / ".join(e["alt_names"]) if e.get("alt_names") else "")
            L.append(f"| {e['qty']} | {name.replace('|', '/')} | {str(e.get('print') or '').replace('|', '/')} | {r['owned']} | {fmt_of(r['plan']['taken'])} | {where} | {r['buy'] or ''} | "
                     f"{money(r['unit']) if r['buy'] else ''} | {money(r['subtotal']) if r['buy'] else ''} |")
        L.append("")
        for r in rows:
            if r["e"].get("note"):
                L.append(f"- **{r['e']['name']}:** {r['e']['note']}")
            for w in r["plan"]["warnings"]:
                L.append(f"- ⚠ {r['e']['name']}: {w}")
        L.append("")
    buys = [r for r in a["rows"] if r["buy"]]
    L += ["## Buy list", "", "| Card | Qty | Est. each | Subtotal | Estimate source |", "|---|---:|---:|---:|---|"]
    for r in buys:
        L.append(f"| {r['e']['name']}{' (' + r['e']['print'] + ')' if r['e'].get('print') else ''} | {r['buy']} | {money(r['unit'])} | {money(r['subtotal'])} | {r['unit_src'] or 'no estimate'} |")
    L += [f"| **Total** | **{a['buy']}** | | **{money(a['est_buy'])}** | prices are rough estimates; verify before buying |", ""]
    if deck.get("roles"):
        L += ["## Card roles", "", "| Card | Role |", "|---|---|"] + [f"| {r['card']} | {str(r['role']).replace('|', '/')} |" for r in deck["roles"]] + [""]
    if deck.get("notes"):
        L += ["## Notes", ""] + [f"- {n}" for n in deck["notes"]] + [""]
    L += [f"*Built {deck.get('created', '')} by {deck.get('author', '')}. {deck.get('basis', '')}*", ""]
    txt = "\n".join(L)
    return txt.replace("---\n", "---\n" + MARK + "\n", 1)


def deck_html_section(deck, a):
    h = [f'<section class="deck" id="{E(deck["slug"])}"><h2>{E(deck["title"])}</h2>',
         f'<p class="muted">{E(deck.get("format"))} · {E(deck.get("status", "suggestion"))} · {a["size"]} cards · owned {a["owned"]} · to buy {a["buy"]} (≈ {money(a["est_buy"])}{", %d lines unpriced" % a["unpriced"] if a["unpriced"] else ""}){" · %d owned copies are non-English" % a["non_english"] if a["non_english"] else ""}</p>',
         f'<p>{E(deck.get("strategy"))}</p>']
    for sec in SECTIONS:
        rows = [r for r in a["rows"] if r["e"]["section"] == sec]
        if not rows:
            continue
        h.append(f'<h3>{SECTION_TITLE[sec]} ({sum(r["e"]["qty"] for r in rows)})</h3><table><tr><th class="n">Qty</th><th>Card</th><th>Print</th><th class="n">Have</th><th>Format</th><th>Owned copies</th><th class="n">Buy</th><th class="n">Est.</th></tr>')
        for r in rows:
            e = r["e"]
            imgs = " ".join(
                (f'<a href="../albums/{c["album"]}/inventory/index.html#{paths.anchor(c)}" title="{E(loc(c))} {E(c.get("finish_rarity"))}">'
                 + (f'<img class="thumb" src="../{E(img_path(c))}">' if img_path(c) else E(loc(c))) + '</a>') for c in r["plan"]["taken"])
            name = E(e["name"]) + (" / " + " / ".join(E(x) for x in e.get("alt_names", [])) if e.get("alt_names") else "")
            h.append(f'<tr><td class="n">{e["qty"]}</td><td>{name}{"<br><small>" + E(e["note"]) + "</small>" if e.get("note") else ""}</td><td>{E(e.get("print"))}</td>'
                     f'<td class="n">{r["owned"]}</td><td>{E(fmt_of(r["plan"]["taken"]))}</td><td>{imgs}</td><td class="n">{r["buy"] or ""}</td><td class="n">{money(r["subtotal"]) if r["buy"] else ""}</td></tr>')
        h.append("</table>")
    if deck.get("roles"):
        h.append("<h3>Card roles</h3><table>" + "".join(f"<tr><td>{E(r['card'])}</td><td>{E(r['role'])}</td></tr>" for r in deck["roles"]) + "</table>")
    if deck.get("notes"):
        h.append("<h3>Notes</h3><ul>" + "".join(f"<li>{E(n)}</li>" for n in deck["notes"]) + "</ul>")
    h.append(f'<p class="muted">Built {E(deck.get("created"))} by {E(deck.get("author"))}. {E(deck.get("basis"))}</p></section>')
    return "\n".join(h)


CSS = """:root{--bg:#fafafa;--fg:#1c1c1e;--card:#fff;--line:#ddd;--muted:#666;--accent:#2563eb}
@media(prefers-color-scheme:dark){:root{--bg:#16161a;--fg:#eee;--card:#222228;--line:#3a3a42;--muted:#9a9aa5;--accent:#6ea0ff}}
body{font:14px/1.45 -apple-system,system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0 auto;padding:0 16px 60px;max-width:1100px}
a{color:var(--accent)} .muted,small{color:var(--muted)} table{border-collapse:collapse;width:100%;margin:6px 0 14px}
th,td{border-bottom:1px solid var(--line);padding:4px 8px;text-align:left;vertical-align:middle} th{color:var(--muted);font-weight:500} td.n,th.n{text-align:right}
.thumb{height:64px;border-radius:3px;margin-right:4px;vertical-align:middle} section.deck{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:4px 16px 8px;margin:18px 0}"""


def load_decks(root=ROOT):
    decks = []
    for f in sorted(glob.glob(os.path.join(paths.decks_dir(root), "*.json"))):
        d = json.load(open(f))
        d["_file"] = os.path.relpath(f, root)
        decks.append(d)
    return decks


def build(root=ROOT):
    decks = load_decks(root)
    inv = load_inventory(root)
    results = []
    for d in decks:
        a = analyse(d, inv)
        write_if_changed(os.path.join(root, "decks", d["slug"] + ".md"), deck_md(d, a))
        results.append((d, a))
    # index.md
    L = ["---", MARK, "title: Decks", "tags: [pokemon-tcg, index]", "---", "# Deck suggestions", "",
         "Built from the collection. Source of truth: `decks/<slug>.json`; ownership and costs are computed from the inventory. [Collection](../index.md)", "",
         "| Deck | Type | Format | Owned | To buy | Est. cost to complete |", "|---|---|---|---:|---:|---:|"]
    for d, a in results:
        L.append(f"| [{d['title']}]({d['slug']}.md) | {', '.join(d.get('energy_type', []))} | {d.get('format', '')} | {a['owned']}/{a['size']} | {a['buy']} | {money(a['est_buy'])} |")
    L.append("")
    write_if_changed(os.path.join(root, "decks", "index.md"), "\n".join(L))
    # index.html
    h = [f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Deck suggestions</title><style>{CSS}</style></head><body>',
         '<p><a href="../index.html">← Whole collection</a></p><h1>Deck suggestions</h1>',
         '<p class="muted">Source of truth: <code>decks/&lt;slug&gt;.json</code>. Ownership, copy locations and costs are computed from the inventory; prices of cards to buy are rough author estimates.</p>',
         "<table><tr><th>Deck</th><th>Type</th><th>Format</th><th class='n'>Owned</th><th class='n'>To buy</th><th class='n'>Est. cost</th></tr>"]
    for d, a in results:
        h.append(f'<tr><td><a href="#{E(d["slug"])}">{E(d["title"])}</a></td><td>{E(", ".join(d.get("energy_type", [])))}</td><td>{E(d.get("format"))}</td>'
                 f'<td class="n">{a["owned"]}/{a["size"]}</td><td class="n">{a["buy"]}</td><td class="n">{money(a["est_buy"])}</td></tr>')
    h.append("</table>")
    h += [deck_html_section(d, a) for d, a in results]
    h.append("</body></html>")
    write_if_changed(os.path.join(root, "decks", "index.html"), "\n".join(h))
    return results


if __name__ == "__main__":
    res = build()
    from fileutil import summary
    print(f"{len(res)} decks; " + "; ".join(f"{d['slug']}: owned {a['owned']}/{a['size']}, buy {a['buy']} ≈ {money(a['est_buy'])}" for d, a in res) + f"; {summary()}")
