#!/usr/bin/env python3
"""Card of the day (COTD) log.

  python3 tools/build_cotd.py        (also run by build_collection.py; stdlib only)

Reads : source/albums/*/data/page_N.json (via tools/build_sets.load_all). A card is a card of the day when its slot has a `cotd`
        field, a list of {"date": "YYYY-MM-DD", "text": "..."} (full-length text, paragraphs separated by a blank line; the card
        `notes` then keep only a short line). Older entries are still read from a card note that contains "COTD YYYY-MM-DD"
        (the text is the part of the note from that marker on); when a date is in both, the `cotd` field wins. A collection
        without any COTD gets an empty log and no COTD block on the dashboard.
Writes: cotd/index.html|md     newest day first: the card, where it is, its set and illustrator, and the COTD text
"""
import glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
from fileutil import write_if_changed
import build_pokemon as BP
import build_sets as BS
from cardname import label as _label

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = "generated_by: tools/build_cotd.py"
E, money = BP.E, BP.money
COTD = re.compile(r"COTD (\d{4}-\d{2}-\d{2})\s*[:.]?\s*")


def entries(cards):
    """[(date, card, text)] newest day first; one card can appear on several days."""
    out = []
    for c in cards:
        own = {str(e.get("date")): str(e.get("text") or "").strip() for e in (c.get("cotd") or []) if isinstance(e, dict) and e.get("date")}
        n = str(c.get("notes") or "")
        for m in COTD.finditer(n):
            nxt = COTD.search(n, m.end())
            text = n[m.end(): nxt.start() if nxt else len(n)].strip()
            if m.group(1) not in own:
                out.append((m.group(1), c, text))
        out += [(d, c, tx) for d, tx in own.items()]
    return sorted(out, key=lambda t: (t[0], paths.card_id(t[1])), reverse=True)


def build(root=ROOT):
    ents = entries([c for c in BS.load_all(root) if c.get("slot_type") == "card"])
    base = os.path.join(root, "cotd")
    os.makedirs(base, exist_ok=True)
    M = ["---", MARK, "title: Card of the day", "tags: [pokemon-tcg, index]", f"entries: {len(ents)}", "---", "# Card of the day", "",
         "The card of the day, newest first. The text is the card's COTD entry; species lore is on the Pokémon line page and the artist on the illustrator page. "
         "[Collection](../index.md) · [HTML view](index.html)", ""]
    H = ['<h1>Card of the day</h1><p>The card of the day, newest first. The text is the COTD note on the card; '
         'species lore is on the Pokémon line page and the artist on the illustrator page.</p>']
    if not ents:
        M += ["No card of the day recorded yet.", ""]
        H.append('<p class="muted">No card of the day recorded yet.</p>')
    for date, c, text in ents:
        where = f"{c['album_title']} {paths.where(c)}"
        ill = c.get("illustrator") or ""
        ip = BP.img(c)
        im = ("![\\|120](../" + ip + ")") if ip else ""
        M += [f"## {date}: [{_label(c)}](../{BP.card_note(c)})", "", im, "",
              f"{BS.set_name_of(c)} · {c.get('collector_no') or ''} · {where}" + (f" · Illus. {ill}" if ill else "") + f" · market {money(c.get('price_market_usd'))}", "", text, ""]
        H.append(f'<h2>{E(date)}</h2>' + BP.cards_grid([c], "../") +
                 f'<p class="muted">{E(BS.set_name_of(c))} · {E(str(c.get("collector_no") or ""))} · {E(where)}' + (f' · Illus. {E(ill)}' if ill else '') + f' · market {money(c.get("price_market_usd"))}</p>' + BP.prose_html(text))
    write_if_changed(os.path.join(base, "index.md"), "\n".join(M) + "\n")
    write_if_changed(os.path.join(base, "index.html"), BP.html_page("Card of the day", '<a href="../index.html">← Whole collection</a> · <a href="index.md">markdown version</a>', "".join(H)))
    for f in glob.glob(os.path.join(base, "*.md")) + glob.glob(os.path.join(base, "*.html")):
        if os.path.basename(f) not in ("index.md", "index.html"):
            os.remove(f)
    return dict(count=len(ents), latest=ents[0][0] if ents else None, entries=ents)


if __name__ == "__main__":
    r = build()
    from fileutil import summary
    print(f"{r['count']} cards of the day (latest {r['latest']}); {summary()}")
