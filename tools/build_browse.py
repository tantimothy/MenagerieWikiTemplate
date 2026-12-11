#!/usr/bin/env python3
"""Browse the collection by RARITY / FINISH and by CARD MECHANIC, with plain-language explanations of each group.

  python3 tools/build_browse.py        (also run by build_collection.py; stdlib only)

Reads : source/albums/*/data/page_N.json (via tools/build_pokemon.load_cards), rules and glossary in tools/classify.py
Writes: rarity/index.html|md           rarities (tiers) and finishes, each explained, with counts and values
        rarity/r-<rarity>.html|md       one page per rarity;  rarity/f-<finish>.html|md  one page per finish
        mechanics/index.html|md         card mechanics (rule-box Pokémon, name tags, regular Pokémon, Trainer cards), each explained
        mechanics/<mechanic>.html|md    one page per mechanic
        legality/index.html|md          cards by format legality (Standard, Expanded...), each group a page, plus an album-by-format table
        legality/<format>.html|md       one page per legality group
        regulation/index.html|md        cards by regulation mark (D, E, F ...), each explained from the collection's own data
        regulation/<LETTER>.html|md     one page per mark;  regulation/marks/<LETTER>.svg  the clean drawn mark (tools/marks.py)
A card can appear in several mechanic groups (e.g. Lillie's Clefairy ex is both "Pokémon ex" and "Trainer's Pokémon").
Cards that no rule recognises sit in an explicit "Unclassified" group. Fan-made cards are left out.
"""
import glob, html, json, os, re, sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
from fileutil import write_if_changed
import classify as K
import build_pokemon as BP
import marks as MK
import cardfacts as CF
import build_sets as BS
from cardname import label as _label

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = "generated_by: tools/build_browse.py"
E = BP.E
money = BP.money


def total(cs):
    return sum(c["price_market_usd"] for c in cs if isinstance(c.get("price_market_usd"), (int, float)))


def table_md(cs, up):
    out = ["| Card | | Language | Set | No. | Finish | Where | Market |", "|---|---|---|---|---|---|---|---:|"]
    for c in cs:
        ip = BP.img(c)
        im = ("![\\|70](" + up + ip + ")") if ip else ""
        out.append(f"| [{_label(c).replace('|', '/')}]({up}{BP.card_note(c)}) | {im} | {c.get('language') or ''} | {MK.sym_md(c.get('set_group'), up, 14, table=True)} {str(c.get('set_group') or '').replace('|', '/')} | "
                   f"{BP.no_text(c) or ''} {MK.reg_md(c.get('regulation_mark'), up, 14, table=True)} | {BP.short_finish(c).replace('|', '/')} | {c['album_title']} {paths.where(c)} | {money(c.get('price_market_usd'))} |")
    return out


def href(key, ext):
    """Link target of a group key: <key>.<ext>, or, for a key that names another page ('../sets/series/x#casual'), that page with the extension."""
    if "/" not in key:
        return key + "." + ext
    path, _, frag = key.partition("#")
    return path + "." + ext + ("#" + frag if frag and ext == "html" else "")


def site(root, folder, h1, tag, intro, sections, written, icon=None, extra=None, labels=None, see_also=None):
    """sections: [(section title, [(page key, title, explanation, cards)])]; pages are <folder>/<key>.html|md
    icon(key, up) -> (html, markdown) image for a group (e.g. the regulation mark), shown before its title"""
    icon = icon or (lambda key, up: ("", ""))
    see_also = see_also or {}
    base = os.path.join(root, folder)
    os.makedirs(base, exist_ok=True)
    allc = {id(c): c for _, groups in sections for _, _, _, cs in groups for c in cs}
    # per-group pages
    for _, groups in sections:
        for key, title, expl, cs in groups:
            if "/" in key:
                continue
            cs = sorted(cs, key=lambda c: -(c.get("price_market_usd") or 0))
            M = ["---", MARK, f"title: {json.dumps(title, ensure_ascii=False)}", f"tags: [pokemon-tcg, {tag}]", f"cards: {len(cs)}", f"market_usd: {total(cs):.2f}", "---", f"# {icon(key, '../')[1]} {title}".replace("#  ", "# "), "",
                 expl, "", f"{len(cs)} card{'s' if len(cs) != 1 else ''} · market {money(total(cs))} · [Back to {h1.lower()}](./index.md)", ""] + (["See also: " + " · ".join(f"[{t}]({r}.md)" for t, r in see_also[key]), ""] if see_also.get(key) else []) + (table_md(cs, "../") if cs else ["*No cards.*"])
            write_if_changed(os.path.join(base, key + ".md"), "\n".join(M) + "\n")
            written.add(os.path.normpath(os.path.join(base, key + ".md")))
            body = f'<h1>{icon(key, "../")[0]} {E(title)}</h1><p>{E(expl)}</p><p class="muted">{len(cs)} card{"s" if len(cs) != 1 else ""} · market {money(total(cs))}</p>' + ('<p>See also: ' + " · ".join(f'<a href="{E(r)}.html">{E(t)}</a>' for t, r in see_also[key]) + '</p>' if see_also.get(key) else '') + (BP.cards_grid(cs, "../") if cs else '<p class="none">No cards.</p>')
            write_if_changed(os.path.join(base, key + ".html"), BP.html_page(title, f'<a href="../index.html">← Whole collection</a> · <a href="index.html">{E(h1)}</a> · <a href="{E(key)}.md">markdown version</a>', body))
    # index.md
    I = ["---", MARK, f"title: {json.dumps(h1, ensure_ascii=False)}", f"tags: [pokemon-tcg, index]", "---", f"# {h1}", "", intro[0], "", "[Collection](../index.md) · [HTML view](index.html)", ""]
    for stitle, groups in sections:
        I += [f"## {stitle}", ""]
        last_r = None
        for key, title, expl, cs in groups:
            if labels and key in labels:
                if labels[key][0] != last_r:
                    last_r = labels[key][0]
                    rn = sum(len(g[3]) for g in groups if g[0] in labels and labels[g[0]][0] == last_r)
                    I += [f"### {last_r} — {rn} cards", ""]
                title = labels[key][1]
            I += [f"- [{title}]({href(key, 'md')}) — {len(cs)} cards, {money(total(cs))}"] if labels and key in labels else []
            if labels and key in labels:
                continue
            I += [f"### {icon(key, '../')[1]} [{title}]({href(key, 'md')}) — {len(cs)} card{'s' if len(cs) != 1 else ''}, {money(total(cs))}", "", expl, ""]
    if extra:
        I += extra[0]
    write_if_changed(os.path.join(base, "index.md"), "\n".join(I) + "\n")
    written.add(os.path.normpath(os.path.join(base, "index.md")))
    # index.html
    H = [f'<h1>{E(h1)}</h1><p>{E(intro[1])}</p>']
    for stitle, groups in sections:
        H.append(f'<h2>{E(stitle)}</h2><table><tr><th>Group</th><th class="n">Cards</th><th class="n">Market</th><th>What it means</th></tr>')
        last_r = None
        for key, title, expl, cs in groups:
            if labels and key in labels:
                if labels[key][0] != last_r:
                    last_r = labels[key][0]
                    rcs = [c for g in groups if g[0] in labels and labels[g[0]][0] == last_r for c in g[3]]
                    H.append(f'<tr><td colspan="4"><b>{E(last_r)}</b> <small class="muted">({len(rcs)} cards, {money(total(rcs))})</small></td></tr>')
                title = labels[key][1]
            H.append(f'<tr><td{" style=" + chr(34) + "padding-left:1.8em" + chr(34) if labels and key in labels else ""}>{icon(key, "../")[0]} <a href="{E(href(key, "html"))}"><b>{E(title)}</b></a></td><td class="n">{len(cs)}</td><td class="n">{money(total(cs))}</td><td>{E(expl)}</td></tr>')
        H.append('</table>')
    if extra:
        H.append(extra[1])
    write_if_changed(os.path.join(base, "index.html"), BP.html_page(h1, '<a href="../index.html">← Whole collection</a> · <a href="../pokemon/index.html">By Pokémon</a> · <a href="index.md">markdown version</a>', "".join(H)))
    for f in glob.glob(os.path.join(base, "*.md")):
        if os.path.normpath(f) not in written and MARK in open(f).read(300):
            os.remove(f)
    return len(allc)


REG_INTRO = ("The regulation mark is the capital letter printed at the bottom left of a card, next to its set code and collector number. Cards from the Sword & Shield era on carry one. "
             "It decides which cards may be played in the Standard format: a card is legal while its letter is among the letters the current rotation allows, and each yearly rotation retires the oldest letter. "
             "Older cards have no mark. The letter says roughly when a card was printed, not which set it is from. Legality below is as recorded by tools/enrich_stats.py (TCGdex), so it can be out of date after a rotation.")


OLD_SERIES = {"Base/Wizards", "Neo", "e-Card", "EX Series", "Diamond & Pearl", "HeartGold & SoulSilver", "Black & White", "XY", "Sun & Moon", "Platinum", "Call of Legends", "POP"}


def regulation(root, cards, written, see_also=None):
    by = defaultdict(list)
    for c in cards:
        by[c.get("regulation_mark") or "none"].append(c)
    letters = sorted(k for k in by if k != "none")
    written |= MK.write_svgs(root, letters, write_if_changed)
    groups = []
    for k in letters:
        cs = by[k]
        std = sum(1 for c in cs if c.get("legal_standard") is True)
        sets = defaultdict(int)
        for c in cs:
            sets[c.get("set_group") or c.get("set_name") or "Unknown set"] += 1
        top = ", ".join(f"{s} ({n})" for s, n in sorted(sets.items(), key=lambda kv: (-kv[1], kv[0]))[:8]) + (f" and {len(sets) - 8} more sets" if len(sets) > 8 else "")
        groups.append((k, f"Regulation mark {k}", f"{len(cs)} cards in this collection, from {len(sets)} sets: {top}. Recorded as Standard-legal: {std} of {len(cs)} (Expanded and Japanese-region rules aside).", cs))
    none = by.get("none", [])
    groups.append(("none", "No regulation mark", f"{len(none)} cards without a mark: cards printed before regulation marks existed, and prints whose mark is not recorded. They are Expanded-only at most.", none))
    by_s = defaultdict(list)
    for c in none:
        by_s[c.get("series") or "Other"].append(c)
    sgroups, none_series = [], []
    for s in sorted(by_s, key=lambda s: (min((c.get("release_year") or 9999) for c in by_s[s]), s)):
        key = "none-" + re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
        old = s in OLD_SERIES
        sgroups.append((key, f"No mark: {s}", (f"{len(by_s[s])} cards from the {s} series, printed before regulation marks existed." if old else
                        f"{len(by_s[s])} cards from the {s} series whose mark is not printed or not recorded (many are Japanese or Chinese prints and promos)."), by_s[s]))
        none_series.append((s, key, len(by_s[s]), old))
    site(root, "regulation", "Cards by regulation mark", "regulation", (REG_INTRO, REG_INTRO), [("Regulation marks", groups), ("No mark, by series", sgroups)], written,
         icon=lambda key, up: (MK.reg_html(key, up, 28), MK.reg_md(key, up, 28)), see_also=see_also)
    return dict(none_series=none_series)


LEGAL_FORMATS = [("casual", "Casual / Unknown", "Printed before Black & White (2011), or with no year and no legality data. Grouped by series."),
                 ("expanded", "Expanded", "Everything printed from Black & White (2011) onward that is not Standard-legal. English prints are legal in international Expanded; Japanese prints in Japan's Extra Regulation. Grouped by region, then by regulation mark (cards with a mark) or series (older cards)."),
                 ("standard", "Standard", "Legal in the Standard format today, as recorded by TCGdex. Grouped by regulation mark. Japanese, Korean and Chinese prints count here too, but are only legal at events of their own region.")]
LEGAL_INTRO = ("Standard legality is per print, as published by TCGdex when tools/enrich_stats.py last ran; language editions matter, because Japanese, Korean and Chinese prints are only legal in their own regions. "
               "Expanded is the pool of everything printed from Black & White (2011) onward that is not Standard-legal; TCGdex's own Expanded flags disagree with that pool for many Japanese and Korean prints, so the release year decides. "
               "Each format is split into regulation marks (for cards that carry one) and series (for older or unmarked cards). These are facts, not a power ranking. "
               "Legality changes at each rotation: rerun tools/enrich_stats.py --refresh.")


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _years(cs):
    ys = [c.get("release_year") for c in cs if c.get("release_year")]
    return "year unknown" if not ys else (str(min(ys)) if min(ys) == max(ys) else f"{min(ys)}–{max(ys)}")


REGION_ORDER = ["English", "Japanese", "Korean", "Chinese"]
REGION_LABEL = {"English": "English (international Expanded)", "Japanese": "Japanese (Japan's Extra Regulation)", "Korean": "Korean (regional format not confirmed)",
                "Chinese": "Chinese (regional format not confirmed)"}


def _region(c):
    r = CF.norm_lang(c.get("language"))
    return "Chinese" if "Chinese" in r else r


def _legal_format(c):
    cl = CF.legal_class(c)
    return "standard" if cl == "Standard-legal" else "expanded" if cl == "Expanded only" else "casual" if cl in ("Casual only (not legal in Standard/Expanded)", "Unknown (no data for this print)") else None


def legality(root, cards, written):
    to_reg, to_leg = {}, defaultdict(list)
    by = {k: defaultdict(list) for k, _, _ in LEGAL_FORMATS}
    for c in cards:
        k = _legal_format(c)
        if not k:
            continue
        mark = c.get("regulation_mark")
        if k == "standard":
            by[k][("reg", mark or "none", _region(c))].append(c)
        elif k == "expanded":
            by[k][("reg", mark, _region(c)) if mark else ("series", c.get("series") or "Other", _region(c))].append(c)
        else:
            by[k][("reg", mark) if mark and k != "casual" else ("series", c.get("series") or "Other")].append(c)
    sections, tree, fmt_cards = [], [], {}
    for k, title, expl in LEGAL_FORMATS:
        subs = by[k]
        def okey(s):
            if k == "standard":
                return (REGION_ORDER.index(s[2]) if s[2] in REGION_ORDER else 99, s[2], s[1])
            if k == "expanded":
                return (REGION_ORDER.index(s[2]) if s[2] in REGION_ORDER else 99, s[2], s[0] == "reg", min((c.get("release_year") or 9999) for c in subs[s]) if s[0] == "series" else 0, s[1])
            return (s[0] == "reg", s[1]) if s[0] == "reg" else (False, min((c.get("release_year") or 9999) for c in subs[s]), s[1])
        order = sorted(subs, key=okey)
        groups, rows, tsubs, seen = [], [], [], set()
        for key_ in order:
            typ, name = key_[0], key_[1]
            cs = subs[key_]
            region = key_[2] if k in ("standard", "expanded") else None
            rlabel = (REGION_LABEL.get(region, region) if k == "expanded" else region) if region else None
            if region and region not in seen:
                seen.add(region)
                rcs = [c for kk in order if kk[2] == region for c in subs[kk]]
                rows.append((None, rlabel, len(rcs), total(rcs)))
                tsubs.append((rlabel, None, len(rcs)))
            gk = (f"{k}-{_slug(region)}-reg-{_slug(name)}" if region and typ == "reg" else f"{k}-{_slug(region)}-s-{_slug(name)}" if region else f"{k}-reg-{_slug(name)}" if typ == "reg" else
                  f"{k}-s-{_slug(name)}" if k == "expanded" else f"../sets/series/{BS.safe(name)}#casual")
            mname = "no mark" if name == "none" else name
            gt = (f"Regulation {mname}" if typ == "reg" else name) + f" ({_years(cs)})"
            ge = ((f"{len(cs)} {region} {title} cards with regulation mark {mname}." if typ == "reg" else f"{len(cs)} {region} {title} cards from the {name} series.") if region else f"{len(cs)} {title} cards with regulation mark {name}." if typ == "reg" else f"{len(cs)} {title} cards from the {name} series.")
            groups.append((gk, (f"{rlabel}: " + gt) if region else gt, ge, cs))
            if "/" not in gk:
                rk = ("none" if name == "none" else name) if typ == "reg" else "none-" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
                mlabel = ("All regions: no regulation mark" if name == "none" else f"All regions: regulation mark {name}") if typ == "reg" else f"All regions: no mark, {name}"
                to_reg[gk] = [(mlabel, "../regulation/" + rk)]
                to_leg[rk].append((f"{title}" + (f", {rlabel}" if region else "") + (f": regulation {name}" if typ == "reg" and name != "none" else ": no mark" if typ == "reg" else f": {name}"), "../legality/" + gk))
            rows.append((gk, gt, len(cs), total(cs)))
            tsubs.append((gt, gk, len(cs)))
        sections.append((title, groups))
        tree.append((k, title, sum(len(cs) for cs in subs.values()), tsubs))
        fmt_cards[k] = (title, expl, rows)
    # a page per format: the groups (marks and series) within it
    for k, (title, expl, rows) in fmt_cards.items():
        n = sum(r[2] for r in rows if r[0])
        M = ["---", MARK, f"title: {json.dumps(title)}", "tags: [pokemon-tcg, legality]", f"cards: {n}", "---", f"# {title}", "", expl, "", f"{n} cards · [Back to format legality](./index.md)", "",
             "| Group | Cards | Market |", "|---|---:|---:|"] + [(f"| [{gt}]({href(gk, 'md')}) | {c} | {money(m)} |" if gk else f"| **{gt}** | **{c}** | **{money(m)}** |") for gk, gt, c, m in rows]
        write_if_changed(os.path.join(root, "legality", k + ".md"), "\n".join(M) + "\n")
        written.add(os.path.normpath(os.path.join(root, "legality", k + ".md")))
        body = (f'<h1>{E(title)}</h1><p>{E(expl)}</p><p class="muted">{n} cards</p><table><tr><th>Group</th><th class="n">Cards</th><th class="n">Market</th></tr>' +
                "".join((f'<tr><td>{"&nbsp;&nbsp;&nbsp;" if any(r[0] is None for r in rows) else ""}<a href="{E(href(gk, "html"))}"><b>{E(gt)}</b></a></td>' if gk else f'<tr><td><b>{E(gt)}</b></td>') + f'<td class="n">{c}</td><td class="n">{money(m)}</td></tr>' for gk, gt, c, m in rows) + '</table>')
        write_if_changed(os.path.join(root, "legality", k + ".html"), BP.html_page(title, '<a href="../index.html">← Whole collection</a> · <a href="index.html">Format legality</a> · <a href="' + k + '.md">markdown version</a>', body))
    eng = lambda c: CF.norm_lang(c.get("language")) == "English"
    es, ee = sum(1 for c in cards if CF.legal_class(c) == "Standard-legal" and eng(c)), sum(1 for c in cards if CF.legal_class(c) == "Expanded only" and eng(c))
    note = (f"English prints: {es} Standard-legal, {ee} Expanded-only; the rest are other-region prints: Japanese prints are legal in Japan (Standard by mark, Extra Regulation for older cards), not at English-language events.")
    links_md = ["", " · ".join(f"[{t}]({k}.md)" for k, t, _ in LEGAL_FORMATS), "", note, "", "Regulation marks: see [cards by regulation mark](../regulation/index.md).", ""]
    links_h = ('<p>' + " · ".join(f'<a href="{k}.html"><b>{E(t)}</b></a>' for k, t, _ in LEGAL_FORMATS) + f'</p><p class="muted">{E(note)} <a href="../regulation/index.html">Cards by regulation mark</a>.</p>')
    labels = {}
    for _k, _title, _expl in LEGAL_FORMATS:
        for gk_, gt_, ge_, cs_ in dict(sections)[_title]:
            if ": " in gt_ and "/" not in gk_:
                labels[gk_] = tuple(gt_.split(": ", 1))
    site(root, "legality", "Cards by format legality", "legality", (LEGAL_INTRO, LEGAL_INTRO), sections, written, extra=(links_md, links_h), labels=labels, see_also=to_reg)
    return dict(tree=tree, eng_std=es, eng_exp=ee, to_leg=dict(to_leg))


FAN_INTRO = ("Fan-made and unofficial cards are not real Pokémon TCG prints: custom art cards, Pocket-style proxies, counterfeits and fan-art parodies. "
             "They are kept in the binders, listed here, and given no market value; they are left out of the Pokémon, rarity, mechanic and legality groupings.")


def fan_site(root, fan):
    """Browse pages for the fan-made / unofficial cards (they are excluded from every other grouping), in two groups:
    Pocket-style proxies (a card whose subject, notes or language mention TCG Pocket) and fan-art / custom cards (the rest)."""
    written = set()
    pocket = [c for c in fan if (isinstance(c.get("fan_source"), dict) and c["fan_source"].get("pocket_card")) or re.search(r"Pocket", " ".join(str(c.get(k) or "") for k in ("subject", "notes", "resolution_notes", "language")))]
    pocket.sort(key=lambda c: (c.get("release_date") or "9999", str(c.get("set_group") or ""), BS.collector_key(c)))  # by the release date of the Pocket set
    custom = [c for c in fan if c not in pocket]
    groups = [("pocket", "Pocket-style proxies", "Paper cards that copy the art of a digital Pokémon TCG Pocket card. Pocket cards have no official paper print, so these are proxies; many carry the 'Nintdo' misprint.", pocket),
              ("custom", "Fan-art and custom cards", "Original fan art, parodies and custom designs with no official counterpart (for example series by a single fan artist, or parodies of other games and artworks).", custom)]
    return site(root, "fan", "Fan-made and unofficial cards", "fan", (FAN_INTRO, FAN_INTRO), [("Types", [g for g in groups if g[3]])], written,
                extra=(["", "Back to: [Cards by language](../languages/index.md) · [Cards by series](../sets/index.md) · [Cards by Pokémon](../pokemon/index.md) · [Format legality](../legality/index.md)", ""],
                       '<p>Back to: <a href="../languages/index.html">Cards by language</a> · <a href="../sets/index.html">Cards by series</a> · <a href="../pokemon/index.html">Cards by Pokémon</a> · <a href="../legality/index.html">Format legality</a></p>'))


def build(root=ROOT):
    cards = BP.load_cards(root)
    written = set()
    # ---------------- rarity + finish
    by_r, by_f, cross = defaultdict(list), defaultdict(list), defaultdict(int)
    for c in cards:
        r, f = K.rarity_of(c), K.finish_of(c)
        by_r[r].append(c)
        by_f[f].append(c)
        cross[(r, f)] += 1
    tiers = defaultdict(list)
    for k in K.RARITY_ORDER:
        title, tier, expl = K.RARITY[k]
        if by_r.get(k) or k in ("special-art-rare", "art-rare"):
            tiers[tier].append(("r-" + k, title, expl, by_r.get(k, [])))
    sections = [(t, tiers[t]) for t in ("Showpieces", "Standard rarities", "Other") if tiers.get(t)]
    sections.append(("Finishes — the foil surface of the card", [("f-" + k, K.FINISH[k][0], K.FINISH[k][1], by_f.get(k, [])) for k in K.FINISH_ORDER if by_f.get(k)]))
    intro = ("Rarity says how scarce a card is in its set (symbol ● ◆ ★, or letters such as AR, SAR, SR in Japan); finish says what the surface looks like (plain, holo, reverse holo, Poké Ball pattern…). "
             "They are independent: a common can be a reverse holo, and a Special Art Rare is always a textured full-art foil.",
             "Rarity says how scarce a card is in its set (symbol ● ◆ ★, or letters such as AR, SAR, SR in Japan); finish says what the surface looks like (plain, holo, reverse holo, Poké Ball pattern…). "
             "They are independent: a common can be a reverse holo, and a Special Art Rare is always a textured full-art foil. Each group below is explained and links to its cards. The classification is derived from the finish/rarity text recorded for each card; "
             "cards whose sleeve hides the finish are in 'Undetermined'.")
    n1 = site(root, "rarity", "Cards by rarity and finish", "rarity", intro, sections, written, see_also={"r-shiny": [("Radiant Pokémon (a Shiny sub-group with its own rule)", "../mechanics/radiant")]})
    # ---------------- mechanics
    by_m = defaultdict(list)
    for c in cards:
        for m in K.mechanics_of(c):
            by_m[m].append(c)
    msec = defaultdict(list)
    for k in K.MECH_ORDER:
        title, sec, expl = K.MECH[k]
        if by_m.get(k):
            msec[sec].append((k, title, expl, by_m[k]))
    order = ["Rule-box Pokémon", "Name tags", "Ordinary Pokémon", "Trainer cards"]
    sections2 = [(s, msec[s]) for s in order if msec.get(s)]
    intro2 = ("A card mechanic is a special rule that comes with a type of card: how many Prize cards it gives up when Knocked Out, whether you can run more than one, when you may play it. "
              "Modern 'rule-box' Pokémon (ex, V, VMAX, VSTAR…) are stronger but give the opponent extra Prize cards; name tags and Trainer card types change how you build a deck.",
              "A card mechanic is a special rule that comes with a type of card: how many Prize cards it gives up when Knocked Out, whether you can run more than one, when you may play it. "
              "Modern 'rule-box' Pokémon (ex, V, VMAX, VSTAR…) are stronger but give the opponent extra Prize cards; name tags and Trainer card types change how you build a deck. A card can belong to several groups "
              "(Lillie's Clefairy ex is both a Pokémon ex and a Trainer's Pokémon), so group counts add up to more than the number of cards.")
    n2 = site(root, "mechanics", "Cards by card mechanic", "mechanic", intro2, sections2, written,
              see_also={**{k: [("All trainers", "../trainers/index")] for k in ("supporter", "item", "tool", "stadium")}, "regional": [("Regional forms page", "../pokemon/regional-forms")],
                         "radiant": [("Shiny (the rarity family Radiant Pokémon belong to)", "../rarity/r-shiny")],
                         **{k: [("Paradox Pokémon on the species category page", "../pokemon/by-category")] for k in ("paradox", "ancient", "future")}})
    legal_res = legality(root, cards, written)
    reg_res = regulation(root, cards, written, see_also=legal_res["to_leg"])
    return dict(rarity={k: len(v) for k, v in by_r.items()}, finish={k: len(v) for k, v in by_f.items()}, mech={k: len(v) for k, v in by_m.items()},
                legal=legal_res, reg=reg_res, by_r=by_r, by_f=by_f, by_m=by_m, cards=len(cards), tiers=sections, msections=sections2)


if __name__ == "__main__":
    r = build()
    from fileutil import summary
    print(f"{r['cards']} cards; rarity groups {len(r['rarity'])}, finishes {len(r['finish'])}, mechanics {len(r['mech'])}; {summary()}")
