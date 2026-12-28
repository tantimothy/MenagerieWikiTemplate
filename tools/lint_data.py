#!/usr/bin/env python3
"""Enforce the vault's data rules (see AGENT-GUIDE.md §5) on source/albums/*/data/page_N.json.

  python3 tools/lint_data.py [album inventory dir ...]     # default: every album; fixes in place, prints what changed
  python3 tools/lint_data.py --check [...]                 # report only, exit 1 if anything would change

Rules enforced (idempotent; also run automatically by build_report.py and build_collection.py):
  1. Unknown values are null — never "", [], or an omitted key (standard card keys are added as null).
  2. confidence "high" requires a reference image that exists on disk (clean_image_file) — otherwise it is
     downgraded to "medium" with a note in unclear_reason. Owner-confirmed fan-made cards (fan_made: true) are exempt.
  3. confidence medium/low must carry an unclear_reason.
  5. No iCloud sync-conflict duplicates: any "name 2.ext", "name 3.ext", "name 4.ext" … (or folder "name 2") that has its
     original ("name.ext") beside it is reported (also inside albums/*/source/, where it is reported but never auto-removed).
     Remove them with tools/clean_icloud_dupes.py. Copies with no original are listed as warnings only.
  6. Decks (decks/<slug>.json = source of truth): required fields, 60 cards (deck_size), at most 4 copies per card name
     except basic Energy, known sections, numeric estimates, pinned copies ("use") must be owned cards of that name, and no
     hand-written decks/*.md (a deck .md without the generated_by marker must be converted to a .json).
  7. Every real card (not fan-made) carries a `translation` (non-English: tools/translate_cards.py; English cards: tools/english_text.py,
     shown as "Card text"): name_en plus attacks/abilities/effect/flavour as printed; `official` says whether the wording is the official English text.
  10. Stacked cards (several cards in one pocket): a slot may carry `behind_cards`, a list of full card records hidden behind the
     visible card (front to back, `stack_index` 2, 3, ...; same page/slot/row/col/photo as the pocket, which the lint copies in).
     They are real cards and every rule here applies to them too (uids, translations, type/HP, images, dates). The front record
     must be a card. A stacked card needs a primary reference image; it may have no photo at all (rule 11 needs a photo only for front cards).
  11. Images: every slot's `images` records exist under menagerie/images, exactly one primary per kind, archive files under archive/,
     every front card has a primary photo, no unreferenced image files, unique card uids, and no generated page refers to source/.
  9. Every Pokémon card has a TCG `pokemon_type` (Grass ... Colorless) and an `hp` (read them from the photo; report only).
  8. Generated HTML pages link to HTML pages: an <a href> to a .md file is allowed only as an explicitly labelled alternate
     (link text contains "markdown"); every local href/src must point to an existing file.
  4. Build tools must not rewrite unchanged files (iCloud/Obsidian sync churn): every generated output goes through
     tools/fileutil.write_if_changed. Checked statically on tools/*.py (no plain open(..., "w") for outputs; mark a
     deliberate exception with "# lint: allow-write") and, with --check-builds, dynamically: the builds are run twice
     and the second run must report "files written: 0".
"""
import glob, json, os, re, sys
import os as _o, sys as _s
_s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
import paths
import imagepaths
import refimages
import fileutil

CARD_KEYS = ["subject", "card_name_printed", "language", "collector_no", "set_code", "set_name", "pack_product",
             "finish_rarity", "hp", "pokemon_type", "attacks", "tcgdex_id", "clean_image_url",
             "price_market_usd", "approx_high_usd", "price_source", "price_notes", "confidence", "unclear_reason",
             "release_year", "release_date", "release_source", "series", "set_group",
             "illustrator", "regulation_mark", "legal_standard", "legal_expanded", "hp_value", "stage", "retreat_cost", "max_damage",
             "max_damage_text", "max_damage_cost", "stats_source"]
PLACEHOLDERS = ("", "null", "None", "none", "n/a", "N/A", "unknown", "Unknown")


def _where(page, s):
    """Lint tag location: p<page>/s<slot>, a stacked card p<page>/s<slot>#<n>."""
    n = paths.stack_n(s)
    return f"p{page}/s{s['slot']}" + (f"#{n}" if n > 1 else "")


def unify_illustrators(root, write=True):
    """Illustrator names that differ only by case/punctuation are one person: use the most common spelling (tie: the lowercase,
    stylised one, which is how the official credit is usually printed). Spans all albums."""
    import re as _re
    from collections import Counter as _C, defaultdict as _D
    files = [f for f in sorted(paths.page_files(root)) if _re.search(r"page_\d+\.json$", f)]
    pages = {f: json.load(open(f)) for f in files}
    groups = _D(_C)
    for p in pages.values():
        for s in paths.all_slots(p):
            if s.get("slot_type") == "card" and isinstance(s.get("illustrator"), str):
                groups[_re.sub(r"[^a-z0-9]", "", s["illustrator"].lower())][s["illustrator"]] += 1
    canon = {}
    for k, c in groups.items():
        if len(c) > 1:
            canon[k] = sorted(c, key=lambda n: (-c[n], n != n.lower(), n))[0]
    changes = []
    for f, p in pages.items():
        dirty = False
        for s in paths.all_slots(p):
            ill = s.get("illustrator") if s.get("slot_type") == "card" else None
            if isinstance(ill, str):
                k = _re.sub(r"[^a-z0-9]", "", ill.lower())
                if k in canon and canon[k] != ill:
                    changes.append(f"{os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(f))))} {_where(p['page'], s)}: illustrator '{ill}' -> '{canon[k]}'")
                    s["illustrator"] = canon[k]; dirty = True
        if dirty and write:
            json.dump(p, open(f, "w"), ensure_ascii=False, indent=1)
    return changes


def lint_inventory(inv, write=True):
    changes = []
    for f in paths.page_files(paths.ROOT, os.path.basename(os.path.dirname(os.path.abspath(inv)))):
        p = json.load(open(f))
        dirty = False
        for s in p["slots"]:  # stacked cards inherit their pocket's position
            for b in s.get("behind_cards") or []:
                if not isinstance(b, dict):
                    continue
                for k in ("photo", "page", "slot", "row", "col"):
                    if b.get(k) != s.get(k):
                        b[k] = s.get(k); dirty = True
                        changes.append(f"{paths.album_of(f)} p{p['page']}/s{s['slot']}#{paths.stack_n(b)}: {k} set to the pocket's {s.get(k)!r}")
        for s in paths.all_slots(p):
            tag = f'{os.path.basename(os.path.dirname(os.path.dirname(inv + "/")))} {_where(p["page"], s)}'
            for k, v in list(s.items()):
                if k in ("images", "moved", "behind_cards"):
                    continue
                if v in PLACEHOLDERS or v == []:
                    s[k] = None; dirty = True; changes.append(f"{tag}: {k} {v!r} -> null")
            if s.get("slot_type") != "card":
                continue
            for k in CARD_KEYS:
                if k not in s:
                    s[k] = None; dirty = True; changes.append(f"{tag}: added missing {k} = null")
            for k in ("legal_standard", "legal_expanded"):
                if s.get(k) is not None and not isinstance(s[k], bool):
                    s[k] = None; dirty = True; changes.append(f"{tag}: {k} must be true/false/null")
            for k in ("hp_value", "retreat_cost", "max_damage", "max_damage_cost"):
                if s.get(k) is not None and (not isinstance(s[k], int) or isinstance(s[k], bool)):
                    s[k] = None; dirty = True; changes.append(f"{tag}: {k} must be an integer or null")
            ill = s.get("illustrator")
            if isinstance(ill, str):
                fixed = re.sub(r"\s+", " ", ill).strip()
                if fixed.endswith(".") and not fixed.endswith("Inc."):
                    fixed = fixed.rstrip(".").strip()
                if fixed != ill:
                    s["illustrator"] = fixed; dirty = True; changes.append(f"{tag}: illustrator '{ill}' -> '{fixed}'")
            has_ref = bool(imagepaths.reference(dict(s, album=paths.album_of(f), page=p["page"])))
            if not s.get("uid"):
                import hashlib as _hl, uuid as _uu
                s["uid"] = "c" + _hl.sha1(_uu.uuid4().bytes).hexdigest()[:8]
                dirty = True; changes.append(f"{tag}: assigned uid {s['uid']}")
            if s.get("confidence") == "high" and not has_ref and not s.get("fan_made"):
                s["confidence"] = "medium"
                note = "No reference image verified against the photo (identified from printed number/name only); 'high' requires a verified reference."
                s["unclear_reason"] = ((s.get("unclear_reason") or "") + " " + note).strip()
                dirty = True; changes.append(f"{tag}: confidence high -> medium (no reference image)")
            if s.get("confidence") in ("medium", "low") and not s.get("unclear_reason"):
                s["unclear_reason"] = "Reason not recorded."
                dirty = True; changes.append(f"{tag}: unclear_reason was empty")
        if dirty and write:
            json.dump(p, open(f, "w"), ensure_ascii=False, indent=1)
    return changes


def missing_translations(root):
    """Rule 7 (report only): real cards (any language) without a translation / card text."""
    out = []
    for f in sorted(paths.page_files(root)):
        import re as _re
        if not _re.search(r"page_\d+\.json$", f):
            continue
        alb = paths.album_of(f)
        for s in paths.all_slots(json.load(open(f))):
            if s.get("slot_type") == "card" and not s.get("fan_made") and s.get("set_group") != "Unofficial / fan-made":
                t = s.get("translation")
                if not isinstance(t, dict) or not t.get("name_en"):
                    out.append(f"{alb} {_where(s['page'], s)} ({s.get('subject')}, {s.get('language')}): no " + ("card text (python3 tools/english_text.py)" if (s.get("language") or "").startswith("English") else "English translation"))
    return out


TCG_TYPES = {"Grass", "Fire", "Water", "Lightning", "Psychic", "Fighting", "Darkness", "Metal", "Dragon", "Fairy", "Colorless"}


def missing_pokemon_stats(root):
    """Rule 9 (report only): every real Pokémon card (subject "Name (#0123)") has a TCG `pokemon_type` and an `hp`. Read both from the photo."""
    import re as _re
    out = []
    for f in sorted(paths.page_files(root)):
        if not _re.search(r"page_\d+\.json$", f):
            continue
        alb = paths.album_of(f)
        for s in paths.all_slots(json.load(open(f))):
            if s.get("slot_type") != "card" or not _re.search(r"\(#\d+\)", str(s.get("subject") or "")):
                continue
            tag = f"{alb} {_where(s['page'], s)} ({s.get('subject')})"
            if s.get("pokemon_type") not in TCG_TYPES:
                out.append(f"{tag}: pokemon_type is {s.get('pokemon_type')!r}, expected one of {', '.join(sorted(TCG_TYPES))}")
            if not s.get("hp"):
                out.append(f"{tag}: hp is missing")
    return out


def unmapped_pokemon(root):
    """Pokémon in the inventory missing from pokemon_lines.json (run tools/pokemon_lines.py sync)."""
    sys.path.insert(0, os.path.join(root, "tools"))
    import pokemon_lines as _pl
    data = _pl.load()
    dexes, unresolved = _pl.inventory_dexes(data["names"])
    miss = sorted(d for d in dexes if str(d) not in data["species"])
    out = [f"Pokédex #{d} is not in pokemon_lines.json" for d in miss]
    out += [f"cannot find a Pokédex number for '{n}'" for n in sorted(unresolved)]
    return out


def check_html_links(root):
    """Rule 8: HTML pages must not depend on .md links, and local links/images must resolve."""
    import re as _re
    problems = []
    for dp, dn, fn in os.walk(root):
        if os.sep + ".git" in dp or "/originals" in dp or "/source/work" in dp:
            continue
        for f in fn:
            if not f.endswith(".html"):
                continue
            path = os.path.join(dp, f)
            txt = open(path, errors="ignore").read()
            rel = os.path.relpath(path, root)
            for m in _re.finditer(r'<a [^>]*href="([^"]*)"[^>]*>(.*?)</a>', txt, _re.S):
                href, text = m.group(1), _re.sub(r"<[^>]+>", "", m.group(2))
                if not href or href.startswith(("#", "http:", "https:", "mailto:", "data:")):
                    continue
                target = href.split("#")[0].split("?")[0]
                if not target:
                    continue
                full = os.path.normpath(os.path.join(dp, target))
                if target.endswith(".md") and "markdown" not in text.lower():
                    problems.append(f"{rel}: link to {target} has no HTML page (text: {text.strip()[:40]!r})")
                elif not os.path.exists(full):
                    problems.append(f"{rel}: broken link {target}")
            for m in _re.finditer(r'<img [^>]*src="([^"]*)"', txt):
                src = m.group(1)
                if src and not src.startswith(("http", "data:")) and not os.path.exists(os.path.normpath(os.path.join(dp, src.split("?")[0]))):
                    problems.append(f"{rel}: missing image {src}")
    return problems


def find_duplicates(root):
    """Rule 5: iCloud conflict copies. Returns (with_original, orphans); each item is (relative path, note)."""
    import re as _re
    with_orig, orphans = [], []
    for dp, dn, fn in os.walk(root):
        if os.sep + ".git" in dp or "/.obsidian" in dp:
            continue
        entries = [(f, False) for f in fn] + [(d, True) for d in dn]
        for f, is_dir in entries:
            m = _re.fullmatch(r"(.+) (\d+)" if is_dir else r"(.+) (\d+)(\.[A-Za-z0-9]+)", f)
            if not m or int(m.group(2)) < 2:
                continue
            base = m.group(1) + ("" if is_dir else m.group(3))
            copy, orig = os.path.join(dp, f), os.path.join(dp, base)
            rel = os.path.relpath(copy, root)
            if os.path.exists(orig):
                if is_dir:
                    note = "folder copy"
                else:
                    try:
                        same = open(copy, "rb").read() == open(orig, "rb").read()
                    except OSError:
                        same = False
                    newer = os.path.getmtime(copy) > os.path.getmtime(orig) + 1
                    note = ("identical to original" if same else "DIFFERS from original" + (" and is NEWER - compare by hand" if newer else " (older)"))
                with_orig.append((rel, note))
            elif not is_dir and "/originals" not in dp:
                orphans.append((rel, "no original beside it - maybe legitimate, maybe the original was lost"))
    return sorted(with_orig), sorted(orphans)


DECK_SECTIONS = ("pokemon", "item", "tool", "supporter", "stadium", "energy")
DECK_REQUIRED = ("schema", "slug", "title", "description", "status", "format", "deck_size", "energy_type", "author", "created", "strategy", "cards")


def lint_images(root):
    """Images: every slot's `images` records exist under menagerie/images, one primary per kind, unique card uids, no unreferenced files,
    and no generated page points at source/ (the wiki and the app only read menagerie/images)."""
    problems, uids, referenced = [], {}, set()
    base = imagepaths.paths.images_dir(None, root)
    for aid in paths.album_ids(root):
        cv = os.path.join(base, aid, "cover.jpg")
        if os.path.exists(cv):
            referenced.add(os.path.relpath(cv, base))
        elif json.load(open(paths.meta_path(aid, root))).get("cover"):
            problems.append(f"{aid}: album.json names a cover but menagerie/images/{aid}/cover.jpg is missing")
        for f in paths.page_files(root, aid):
            _raw = open(f, encoding="utf-8").read()
            d = json.loads(_raw)
            if _raw != fileutil.dump_page(d):
                problems.append(f"{aid} {os.path.basename(f)}: not in the standard page-file format (indent 1, no trailing newline, no \\u escapes): "
                                "write page files only through tools/fileutil.py dump_page (the page tools do); to fix, load and save the file with it")
            for s in d["slots"]:
                for _c in [s] + [b for b in (s.get("behind_cards") or []) if isinstance(b, dict)]:
                    if _c.get("paradox_tag") not in (None, "ancient", "future"):
                        problems.append(f"{aid} p{d['page']}/s{s['slot']}: paradox_tag must be 'ancient' or 'future' (the tag printed on the card), not {_c['paradox_tag']!r}")
                if s.get("behind_cards") is not None:
                    bs = s["behind_cards"]
                    if not isinstance(bs, list) or not all(isinstance(b, dict) for b in bs):
                        problems.append(f"{aid} p{d['page']}/s{s['slot']}: behind_cards must be a list of card records")
                    else:
                        if bs and s.get("slot_type") != "card":
                            problems.append(f"{aid} p{d['page']}/s{s['slot']}: behind_cards in a pocket whose front is a {s.get('slot_type')} (the visible card must be recorded first)")
                        if [b.get("stack_index") for b in bs] != list(range(2, len(bs) + 2)):
                            problems.append(f"{aid} p{d['page']}/s{s['slot']}: behind_cards stack_index must be 2, 3, ... front to back (found {[b.get('stack_index') for b in bs]})")
                        for b in bs:
                            if b.get("slot_type") != "card":
                                problems.append(f"{aid} p{d['page']}/s{s['slot']}: a behind_cards entry must be slot_type 'card'")
                            if b.get("behind_cards"):
                                problems.append(f"{aid} p{d['page']}/s{s['slot']}: behind_cards entries cannot have their own behind_cards")
            for s in paths.all_slots(d):
                tag = f"{aid} {_where(d['page'], s)}"
                for k in ("photo_file", "clean_image_file"):
                    if k in s:
                        problems.append(f"{tag}: obsolete field {k} (use images[])")
                if s.get("slot_type") == "card":
                    u = s.get("uid")
                    if not u:
                        problems.append(f"{tag}: card without uid")
                    elif u in uids:
                        problems.append(f"{tag}: uid {u} also used by {uids[u]}")
                    else:
                        uids[u] = tag
                prim = {}
                for r in (x for x in (s.get("images") or []) if isinstance(x, dict) and x.get("print")):  # pointer to the shared reference image of a print
                    e = refimages.entry(r["print"])
                    if not e or not e.get("file"):
                        problems.append(f"{tag}: reference pointer {r['print']!r} has no entry in source/reference_images.json")
                    elif s.get("slot_type") == "card" and refimages.key_of(dict(s, album=aid)) != r["print"]:
                        problems.append(f"{tag}: reference pointer {r['print']!r} does not match the card's print key {refimages.key_of(dict(s, album=aid))!r} (set, number or language changed: re-point it with tools/refimages.py repoint)")
                for r in imagepaths.records(s):
                    fl, kind, role = r["file"], r.get("kind"), r.get("role")
                    if kind not in ("photo", "reference") or role not in ("primary", "archive"):
                        problems.append(f"{tag}: image {fl}: kind must be photo|reference and role primary|archive")
                    if not os.path.exists(os.path.join(base, fl)):
                        problems.append(f"{tag}: image file menagerie/images/{fl} is missing")
                    referenced.add(fl)
                    if (role == "archive") != fl.startswith("archive/"):
                        problems.append(f"{tag}: {fl}: archive images must live under archive/ and only they may")
                    if role == "primary":
                        prim[kind] = prim.get(kind, 0) + 1
                for kind, n in prim.items():
                    if n > 1:
                        problems.append(f"{tag}: {n} primary {kind} images (exactly one allowed)")
                if s.get("slot_type") == "card" and paths.stack_n(s) == 1 and "photo" not in prim:
                    problems.append(f"{tag}: card has no primary photo image")
                if s.get("slot_type") == "card" and paths.stack_n(s) > 1 and "reference" not in prim:
                    problems.append(f"{tag}: stacked (hidden) card has no primary reference image")
                if s.get("clean_image_url") and "reference" not in prim and s.get("confidence") == "high":
                    problems.append(f"{tag}: clean_image_url set but no primary reference image")
    for _e in refimages.load()["prints"].values():  # older images of a print are listed in its history
        for _h in _e.get("history") or []:
            referenced.add(_h["file"])
    for dp, dn, fn in os.walk(base):
        for f in fn:
            rp = os.path.relpath(os.path.join(dp, f), base)
            if f.startswith(".") or rp in referenced or rp.startswith(("symbols" + os.sep, "gallery" + os.sep, "pairs" + os.sep, "hidden" + os.sep, "connecting" + os.sep)):  # hidden/ = circled spoiler images (hidden.py), symbols/ = set symbols (export_app.py), gallery/ = illustrator gallery (illustrators.gallery_items), pairs/ = counterpart-slot images (pair_images.py), connecting/ = joined panoramas (build_connecting.py)
                continue
            problems.append(f"unreferenced image file menagerie/images/{rp} (list it in a slot's images[] or delete it)")
    # generated pages must not point at source/ or the work folder
    import re as _re
    pat = _re.compile(r'(?:src="|href="|\]\()[^")\s]*\bsource/(?:albums|work|decks)')
    for dp, dn, fn in os.walk(root):
        rel = os.path.relpath(dp, root)
        if rel.split(os.sep)[0] in ("source", "tools", ".git", "menagerie"):
            dn[:] = []
            continue
        for f in fn:
            if f.endswith((".html", ".md")):
                try:
                    t = open(os.path.join(dp, f), errors="ignore").read()
                except OSError:
                    continue
                if pat.search(t):
                    problems.append(f"{os.path.relpath(os.path.join(dp, f), root)}: refers to source/ (pages may only reference menagerie/images)")
    return problems


def lint_added(root):
    """album.json needs `added` (ISO date); a card's own `added` (individual add) must be an ISO date on/after its album's and not in the future."""
    import datetime
    from added import ISO
    problems, today = [], datetime.date.today().isoformat()
    for aid in paths.album_ids(root):
        try:
            meta = json.load(open(paths.meta_path(aid, root)))
        except (OSError, ValueError):
            problems.append(f"{aid}/album.json: missing or invalid"); continue
        ad = meta.get("added")
        if not isinstance(ad, str) or not ISO.match(ad):
            problems.append(f"{aid}/album.json: 'added' must be a YYYY-MM-DD date (when the album was added to the collection)")
        dates = []
        for u in meta.get("updates") or []:
            d_ = u.get("date") if isinstance(u, dict) else None
            if not isinstance(d_, str) or not ISO.match(d_):
                problems.append(f"{aid}/album.json: every update needs a YYYY-MM-DD date"); continue
            if isinstance(ad, str) and d_ < ad:
                problems.append(f"{aid}/album.json: update {d_} is before the album was added ({ad})")
            if d_ > today:
                problems.append(f"{aid}/album.json: update {d_} is in the future")
            dates.append(d_)
        if dates != sorted(dates):
            problems.append(f"{aid}/album.json: updates must be listed oldest first")
        seen_u = []
        for u in meta.get("updates") or []:
            if u in seen_u:
                problems.append(f"{aid}/album.json: identical update entry listed twice ({u.get('date')}, pages {u.get('pages')}): remove the duplicate (it shows up twice in the activity log)")
            seen_u.append(u)
        want = max(dates + ([ad] if isinstance(ad, str) else []), default=None)
        if meta.get("updated") != want:
            problems.append(f"{aid}/album.json: 'updated' is {meta.get('updated')!r} but should be {want!r} (the newest update, or 'added' when none)")
        for f in paths.page_files(root, aid):
            for s in paths.all_slots(json.load(open(f))):
                tag = f"{aid} p{s.get('page', os.path.basename(f))}/s{s.get('slot')}" + (f"#{paths.stack_n(s)}" if paths.stack_n(s) > 1 else "")
                a = s.get("added")
                if a is None:
                    if s.get("added_note"):
                        problems.append(f"{tag}: added_note without added")
                    continue
                if s.get("slot_type") != "card":
                    problems.append(f"{tag}: only cards carry 'added'")
                elif not isinstance(a, str) or not ISO.match(a):
                    problems.append(f"{tag}: added must be YYYY-MM-DD")
                elif ad and isinstance(ad, str) and a < ad:
                    problems.append(f"{tag}: added {a} is before the album was added ({ad})")
                elif a > today:
                    problems.append(f"{tag}: added {a} is in the future")
    return problems


def lint_decks(root):
    """Rule 6."""
    import re as _re
    from collections import Counter as _C
    sys.path.insert(0, os.path.join(root, "tools"))
    import build_decks
    inv = build_decks.load_inventory(root)
    problems = []
    ddir = paths.decks_dir(root)
    slugs = set()
    for f in sorted(glob.glob(os.path.join(ddir, "*.json"))):
        name = os.path.basename(f)
        try:
            d = json.load(open(f))
        except ValueError as e:
            problems.append(f"decks/{name}: invalid JSON ({e})"); continue
        for k in DECK_REQUIRED:
            if k not in d or d[k] in (None, ""):
                problems.append(f"decks/{name}: missing required field '{k}'")
        if d.get("slug") != name[:-5]:
            problems.append(f"decks/{name}: slug '{d.get('slug')}' must equal the file name")
        slugs.add(name[:-5])
        total, copies = 0, _C()
        for i, e in enumerate(d.get("cards", []), 1):
            tag = f"decks/{name} card #{i} ({e.get('name')})"
            if not isinstance(e.get("qty"), int) or e["qty"] < 1:
                problems.append(f"{tag}: qty must be a positive integer"); continue
            if e.get("section") not in DECK_SECTIONS:
                problems.append(f"{tag}: section must be one of {DECK_SECTIONS}")
            if not e.get("name"):
                problems.append(f"{tag}: missing name")
            if e.get("est_unit_usd") is not None and not isinstance(e["est_unit_usd"], (int, float)):
                problems.append(f"{tag}: est_unit_usd must be a number")
            total += e["qty"]
            if not e.get("basic_energy"):
                copies[build_decks.norm(e.get("name"))] += e["qty"]
            names = {build_decks.norm(e.get("name"))} | {build_decks.norm(a) for a in e.get("alt_names", [])} | {build_decks.norm(a) for a in e.get("match", [])}
            for r in e.get("use", []):
                if not _re.fullmatch(r"album\d+:\d+:\d+(#\d+)?", str(r)):
                    problems.append(f"{tag}: bad pinned copy '{r}' (use album2:14:1, or album2:14:1#2 for a card stacked behind it)"); continue
                if not any(build_decks.ref(c) == r for n in names for c in inv.get(n, [])):
                    problems.append(f"{tag}: pinned copy {r} is not an owned card with this name")
        if total != d.get("deck_size"):
            problems.append(f"decks/{name}: has {total} cards but deck_size is {d.get('deck_size')}")
        for n, q in copies.items():
            if q > 4:
                problems.append(f"decks/{name}: {q} copies of '{n}' (max 4 per name except basic Energy)")
    for f in sorted(glob.glob(os.path.join(root, "decks", "*.md"))):
        base = os.path.basename(f)[:-3]
        head = open(f).read(400)
        if "generated_by: tools/build_decks.py" not in head:
            problems.append(f"decks/{base}.md: hand-written deck note (no generated_by marker); convert it to decks/{base}.json — the build generates the .md")
        elif base not in slugs and base != "index":
            problems.append(f"decks/{base}.md: generated note without decks/{base}.json (stale)")
    return problems


def lint_tools(root):
    """Rule 4 (static): flag plain file writes in tools/*.py that bypass fileutil.write_if_changed."""
    import re as _re
    problems = []
    tools = os.path.join(root, "tools")
    for f in sorted(glob.glob(os.path.join(tools, "*.py"))):
        name = os.path.basename(f)
        if name in ("fileutil.py", "lint_data.py") or _re.search(r" \d+\.py$", name):
            continue
        for i, line in enumerate(open(f).read().splitlines(), 1):
            if "lint: allow-write" in line or line.lstrip().startswith("#"):
                continue
            if _re.search(r"open\([^)]*[\"']w[\"']", line) or ".write_text(" in line:
                # json.dump(...) guarded by a dirty flag is the one accepted pattern (add_years.py)
                if "json.dump" in line and name == "add_years.py":
                    continue
                problems.append(f"tools/{name}:{i}: plain write bypasses write_if_changed: {line.strip()[:90]}")
    return problems


def check_builds(root):
    """Rule 4 (dynamic): run every build twice; the second run must write nothing."""
    import subprocess
    problems = []
    cmds = [[sys.executable, os.path.join(root, "tools", "build_report.py"), inv]
            for inv in [paths.gen_dir(a, root) for a in paths.album_ids(root)]]
    cmds.append([sys.executable, os.path.join(root, "tools", "build_collection.py")])
    for c in cmds:
        subprocess.run(c, capture_output=True, text=True, cwd=root)          # first run settles any real changes
    for c in cmds:
        out = subprocess.run(c, capture_output=True, text=True, cwd=root).stdout
        if "files written: 0" not in out:
            problems.append(f"second run of {os.path.basename(c[1])} {os.path.basename(c[2]) if len(c) > 2 else ''} rewrote files: {out.strip().splitlines()[-1][:160]}")
    return problems


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    check = "--check" in sys.argv
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    invs = args or [paths.gen_dir(a, root) for a in paths.album_ids(root)]
    n = 0
    for inv in invs:
        ch = lint_inventory(inv, write=not check)
        n += len(ch)
        for c in ch:
            print(("would change: " if check else "fixed: ") + c)
    for c in unify_illustrators(root, write=not check):
        print(("would change: " if check else "fixed: ") + c)
        n += 1
    tool_problems = lint_tools(root)
    if "--check-builds" in sys.argv:
        tool_problems += check_builds(root)
    for u in unmapped_pokemon(root):
        print("pokemon: " + u + " -> run python3 tools/pokemon_lines.py sync")
        n += 1
    link_problems = check_html_links(root)
    for lp in link_problems[:15]:
        print("html: " + lp)
    if len(link_problems) > 15:
        print(f"html: ... and {len(link_problems) - 15} more link problems")
    n += len(link_problems)
    tr_problems = missing_translations(root)
    for t in tr_problems[:15]:
        print("translation: " + t)
    if len(tr_problems) > 15:
        print(f"translation: ... and {len(tr_problems) - 15} more cards without a translation")
    n += len(tr_problems)
    st_problems = missing_pokemon_stats(root)
    for t in st_problems[:20]:
        print("pokemon stats: " + t)
    if len(st_problems) > 20:
        print(f"pokemon stats: ... and {len(st_problems) - 20} more")
    n += len(st_problems)
    deck_problems = lint_decks(root)
    for d in deck_problems:
        print("decks: " + d)
    n += len(deck_problems)
    image_problems = lint_images(root)
    for d in image_problems[:40]:
        print("images: " + d)
    if len(image_problems) > 40:
        print(f"images: ... and {len(image_problems) - 40} more")
    n += len(image_problems)
    added_problems = lint_added(root)
    for d in added_problems:
        print("added: " + d)
    n += len(added_problems)
    dup_problems, dup_warnings = find_duplicates(root)
    for rel, note in dup_problems:
        print(f"duplicate: {rel} ({note}) -> run tools/clean_icloud_dupes.py")
    for rel, note in dup_warnings:
        print(f"warning: {rel} ({note})")
    n += len(dup_problems)
    for t in tool_problems:
        print("tools: " + t)
    n += len(tool_problems)
    print(f"{n} issue(s) {'found' if (check or tool_problems) else 'fixed'}")
    sys.exit(1 if ((check and n) or tool_problems or dup_problems or deck_problems or added_problems or image_problems) else 0)
