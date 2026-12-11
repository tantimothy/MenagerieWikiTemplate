"""Single place that knows the project layout. Every tool should build paths through this module.

<root>/
  drop/                           inbox for new photos (git-ignored; people and the Pocket Menagerie app put files here)
  source/                         SOURCE OF TRUTH (hand/agent-edited) — never generated
    albums/albumN/album.json      title, subtitle, added/updated/updates
    albums/albumN/data/page_N.json   one file per album page (9 slot objects; a page with "layout": "single" has just one)
    albums/albumN/originals/      the original photos exactly as received (immutable)
    decks/<slug>.json             deck definitions
    sets_info.json, pokemon_lines.json, pokemon_lore.json, illustrators.json   reference data
    work/  disposable intermediates: albumN/converted, albumN/qa (a real folder; keep it out of iCloud sync on the machine, it is not part of the synced tree)
  menagerie/                     the app import folder AND the only image store the wiki/app read
    collection.json               generated
    images/albumN/pN_sS_photo.jpg, pN_sS_ref.jpg, cover.jpg     primary thumbnails
    images/archive/albumN/...     older / non-primary thumbnails
  albums/albumN/inventory/ ...    GENERATED per-album report (index.html|md, cards/, pages/, album_inventory.csv)
  sets/, pokemon/, rarity/, mechanics/, languages/, illustrators/, decks/ (md|html), index.*, activity.*, CSVs   GENERATED
  tools/                          all generation code
"""
import glob, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE_RE = re.compile(r"page_\d+\.json$")


def source(root=ROOT):
    return os.path.join(root, "source")


def album_ids(root=ROOT):
    return sorted((os.path.basename(d) for d in glob.glob(os.path.join(source(root), "albums", "album*")) if os.path.isdir(d)),
                  key=lambda a: int(re.sub(r"\D", "", a) or 0))


def album_src(aid, root=ROOT):
    return os.path.join(source(root), "albums", aid)


def meta_path(aid, root=ROOT):
    return os.path.join(album_src(aid, root), "album.json")


def data_dir(aid, root=ROOT):
    return os.path.join(album_src(aid, root), "data")


def originals_dir(aid, root=ROOT):
    return os.path.join(album_src(aid, root), "originals")


def work_dir(aid, root=ROOT):
    src = source(root)
    return os.path.join(src, "work", aid)


def page_files(root=ROOT, aid=None):
    """Page data files, ignoring iCloud sync-conflict copies ('page_26 2.json')."""
    pats = [os.path.join(data_dir(a, root), "page_*.json") for a in ([aid] if aid else album_ids(root))]
    return sorted((f for p in pats for f in glob.glob(p) if PAGE_RE.search(os.path.basename(f))),
                  key=lambda f: (album_of(f), int(re.search(r"page_(\d+)", f).group(1))))


def album_of(page_file):
    """Album id of a page data file (source/albums/<id>/data/page_N.json)."""
    return os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(page_file))))


def gen_dir(aid, root=ROOT):
    """Generated per-album report folder."""
    return os.path.join(root, "albums", aid, "inventory")


def decks_dir(root=ROOT):
    return os.path.join(source(root), "decks")


def ref_file(name, root=ROOT):
    """Reference data file at source/<name> (sets_info.json, pokemon_lines.json, illustrators.json)."""
    return os.path.join(source(root), name)


def drop_dir(root=ROOT):
    return os.path.join(root, "drop")


def app_dir(root=ROOT):
    return os.path.join(root, "menagerie")


def images_dir(aid=None, root=ROOT):
    d = os.path.join(app_dir(root), "images")
    return os.path.join(d, aid) if aid else d


def archive_dir(aid=None, root=ROOT):
    d = os.path.join(app_dir(root), "images", "archive")
    return os.path.join(d, aid) if aid else d


# ---------------------------------------------------------------- stacked cards (several cards in one pocket)
# A slot may carry `behind_cards: [<card record>, ...]`: the cards hidden behind the visible one, front to back. Each entry is a full
# card slot record (slot_type "card", own uid, same page/slot/row/col/photo as its parent) with `stack_index` 2, 3, ... (the front
# card is 1 and has no stack_index). Entries are real dicts inside the parent, so editing them in place and saving the page persists.
# Card ids: front card "<album>:<page>:<slot>", hidden card "<album>:<page>:<slot>#<n>".

FAN_SET, FAN_SERIES = "Unofficial / fan-made", "Unofficial"  # internal grouping keys of every fan-made card (no set or series pages of their own)


def is_fan(c):
    """True for a fan-made / unofficial card: the `fan_made` flag (the old marker set_group == FAN_SET still counts). A fan-made card's own set_group and series
    hold the set it copies (for example a Pokemon TCG Pocket set) or the set the fan made; the flag, not the set, says it is fan-made."""
    return bool(c.get("fan_made")) or c.get("set_group") == FAN_SET


def is_pocket_copy(c):
    """True for a fan-made card that copies a card of the mobile game Pokemon TCG Pocket (`fan_source.pocket_card`): it is listed in its Pocket set."""
    fs = c.get("fan_source")
    return is_fan(c) and isinstance(fs, dict) and bool(fs.get("pocket_card"))


def group_series(c):
    """Series key for grouping: a fan-made card is in the one 'Unofficial' series, except a copy of a Pocket card, which is in the series of its Pocket set."""
    return FAN_SERIES if is_fan(c) and not is_pocket_copy(c) else (c.get("series") or "Other")


def all_slots(doc):
    """Every slot dict of a page document, each pocket's front record followed by its behind_cards entries."""
    for s in doc.get("slots") or []:
        yield s
        for b in s.get("behind_cards") or []:
            if isinstance(b, dict):
                yield b


def stack_n(s):
    """Position in the pocket: 1 = the visible front card, 2, 3, ... = hidden cards behind it."""
    n = s.get("stack_index")
    return n if isinstance(n, int) and not isinstance(n, bool) and n >= 2 else 1


def slot_key(album, s):
    """Card id: 'album:page:slot' for a front card, 'album:page:slot#n' for a stacked (hidden) one."""
    n = stack_n(s)
    return f"{album}:{s['page']}:{s['slot']}" + (f"#{n}" if n > 1 else "")


def card_id(c):
    """slot_key of a row dict that carries its album."""
    return slot_key(c["album"], c)


def anchor(c):
    """HTML anchor of a card in its album report: c<page>_<slot>, stacked cards c<page>_<slot>b<n>."""
    n = stack_n(c)
    return f"c{c['page']}_{c['slot']}" + (f"b{n}" if n > 1 else "")


def where(c):
    """Short location label: 'p2/s6', a stacked card 'p2/s6 (behind)' ('(behind, 3rd)' further back)."""
    n = stack_n(c)
    return f"p{c['page']}/s{c['slot']}" + ("" if n == 1 else " (behind)" if n == 2 else f" (behind, {n}th)" if n > 3 else " (behind, 3rd)")


def note_tail(c):
    """Suffix of a card note's file name: '' for a front card, '-<n>' for a stacked one (p02-s6-litwick-2.md)."""
    n = stack_n(c)
    return f"-{n}" if n > 1 else ""


def image_stem(page, slot, n=1):
    """Thumbnail file stem: p<page>_s<slot> (front card), p<page>_s<slot>_b<n> (stacked card n)."""
    return f"p{page}_s{slot}" + (f"_b{n}" if n and n > 1 else "")


def find_slot(doc, slot, n=1):
    """The slot dict for pocket `slot` (n = 1) or its stacked card n (None when absent)."""
    front = next((s for s in doc["slots"] if s["slot"] == slot), None)
    if front is None or n == 1:
        return front
    return next((b for b in front.get("behind_cards") or [] if stack_n(b) == n), None)
