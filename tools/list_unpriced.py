#!/usr/bin/env python3
"""List the cards to price by hand: every real card that has no price (plus any set named in INCLUDE_PRICED_SETS).

  python3 tools/list_unpriced.py            # writes unpriced_cards.md, unpriced_cards.html and unpriced_cards.csv in the project root (build_collection.py runs it too)

Grouped by language and set. Columns: card (English + printed name), number, set code, finish. Fan-made cards are skipped (no market
value). Look the prices up (Google, eBay sold listings, Yuyu-tei...), then give them back (or edit data/page_N.json: price_market_usd,
approx_high_usd, price_source, price_notes) and rebuild.
"""
INCLUDE_PRICED_SETS = ()          # sets whose cards are listed even when they already have a price
import csv, glob, io, json, os, re, sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
from fileutil import write_if_changed
from cardname import plain
import classify as K

LANG = {"Japanese": "Japanese", "Korean": "Korean", "Simplified Chinese": "Simplified Chinese", "Traditional Chinese": "Traditional Chinese", "Thai": "Thai"}
def build():
    rows = []
    for f in sorted(paths.page_files(ROOT)):
        if not re.search(r"page_\d+\.json$", f):
            continue
        album = paths.album_of(f)
        try:
            title = json.load(open(paths.meta_path(album, ROOT))).get("title") or album
        except OSError:
            title = album
        _pg = json.load(open(f))
        for s in paths.all_slots(_pg):
            s = dict(s, page=_pg.get("page"))
            if s.get("slot_type") != "card" or s.get("fan_made") or s.get("set_group") == "Unofficial / fan-made" or (isinstance(s.get("price_market_usd"), (int, float)) and s.get("set_group") not in INCLUDE_PRICED_SETS):
                continue
            lang = re.sub(r"\s*\(.*$", "", s.get("language") or "")
            en = re.sub(r"\s*[(#\[].*$", "", str(s.get("subject") or "")).strip()
            printed = str(s.get("card_name_printed") or "")
            num = str(s.get("collector_no") or "").split(" ")[0]
            fin = re.split(r"[;(]", str(s.get("finish_rarity") or ""))[0].strip()
            if K.finish_of(s) == "undetermined":
                fin = (fin[:30] + " — finish uncertain (sleeve glare)").strip()
            code = re.sub(r"\s*\(.*$", "", str(s.get("set_code") or "")).strip()
            setn = re.sub(r"\s*\(.*$", "", str(s.get("set_group") or ""))
            q = " ".join(x for x in (f"Pokemon TCG {lang}" if lang and not lang.startswith("English") else "Pokemon TCG", setn, num, en,
                                      printed if lang and not lang.startswith("English") and printed.lower() != en.lower() else "", fin[:30], "price") if x)
            pm = s.get("price_market_usd")
            rows.append(dict(album=album, album_title=title, page=s.get("page"), slot=s.get("slot"), anchor=paths.anchor(s), set=s.get("set_group") or "?", year=s.get("release_year") or "", language=lang or "English", card=plain(s), number=num, set_code=code, finish=fin[:70],
                             current_price=(f"US${pm:,.2f}" if isinstance(pm, (int, float)) else "none")))
    rows.sort(key=lambda r: (r["language"], str(r["set"]), r["number"]))
    by = defaultdict(list)
    for r in rows:
        by[(r["language"], r["set"])].append(r)
    import html as _h
    import build_price_sources
    _ps = bool(build_price_sources.load(ROOT).get("regions"))
    E = lambda v: _h.escape(str(v), quote=True)
    where_md = lambda r: f"[{r['album_title']} p{r['page']}/s{r['slot']}](albums/{r['album']}/inventory/pages/page-{int(r['page']):02d}.md)"
    where_html = lambda r: f'<a href="albums/{r["album"]}/inventory/index.html#{r["anchor"]}">{E(r["album_title"])} p{r["page"]}/s{r["slot"]}</a>'
    note = ("Cards with no price. Give me the price (USD or the local currency) and where it came from, and I'll record it.")
    cond = ("**Condition:** please price a raw (ungraded), near-mint copy; prices from played, damaged or graded copies don't fit. Sellers and price sites often use the **set code** (CBB4C, csv4C, 30thC …) "
            "rather than the English set name. A finish marked 'uncertain' could be a plain card or a reverse holo, so check the listing photo.")
    md = ["---", "type: reference", "title: Cards to price", "tags: [pokemon-tcg, index]", "---", f"# Cards to price ({len(rows)})", "", note, "", cond, "", "[Collection](index.md) · [HTML](unpriced_cards.html) · [CSV](unpriced_cards.csv)" + (" · [Price sources](price-sources.md)" if _ps else ""), ""]
    for (lang, st), rs in by.items():
        md += [f"## {lang} — {st} ({len(rs)})", "", "| Card | No. | Set code | Finish | Where |", "|---|---|---|---|---|"]
        md += [f"| {r['card'].replace('|', '/')} | {r['number']} | {r['set_code']} | {r['finish'].replace('|', '/')} | {where_md(r)} |" for r in rs] + [""]
    write_if_changed(os.path.join(ROOT, "unpriced_cards.md"), "\n".join(md) + "\n")
    import build_pokemon
    body = [f"<h1>Cards to price ({len(rows)})</h1><p>{E(note)}</p><p class=\"muted\">{E(cond).replace('**', '')}</p>"]
    for (lang, st), rs in by.items():
        body.append(f"<h2>{E(lang)} — {E(st)} ({len(rs)})</h2><table><tr><th>Card</th><th>No.</th><th>Set code</th><th>Finish</th><th>Where</th></tr>" +
                    "".join(f"<tr><td>{E(r['card'])}</td><td>{E(r['number'])}</td><td>{E(r['set_code'])}</td><td>{E(r['finish'])}</td><td>{where_html(r)}</td></tr>" for r in rs) + "</table>")
    write_if_changed(os.path.join(ROOT, "unpriced_cards.html"), build_pokemon.html_page("Cards to price", '<a href="index.html">← Whole collection</a> · ' + ('<a href="price-sources.html">Price sources</a> · ' if _ps else '') + '<a href="unpriced_cards.md">markdown version</a>', "".join(body)))
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=["language", "set", "year", "card", "number", "set_code", "finish"], extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    write_if_changed(os.path.join(ROOT, "unpriced_cards.csv"), buf.getvalue())
    from collections import Counter
    print(f"{len(rows)} cards to price in {len(by)} sets:", dict(Counter(r["language"] for r in rows)))
    return rows


if __name__ == "__main__":
    build()
