# Instructions for agents working in this folder

This is a Pokémon TCG collection inventory: binder photos -> per-page JSON -> generated wiki and Pocket Menagerie app data.

**Start here:** read `AGENT-GUIDE.md` (roles, inbox workflow, data rules, checklist), then `README.md` (schema, data sources,
image rules, gotchas).

Essentials:
- **Changing a data or CSV structure (page JSON fields, CSV columns, `collection.json` keys)? Update the Pocket Menagerie documentation in the same change:** `APP-FORMAT.md`, the schema tables in `README.md`, and the app repo's copy (refresh with `python3 tools/make_template.py --dir <app repo>/CollectionTemplate`; the app's own `README.md` describes the format too). Tell the owner which documents changed.
- **The app input format is frozen**: read `APP-FORMAT.md`. Never change the shape of `menagerie/collection.json`, the folder layout or any field type; run `python3 tools/check_app_format.py` after every rebuild. Ask the owner first if a task seems to need a format change.
- Source of truth: `source/albums/albumN/data/page_N.json`, plus `source/albums/albumN/album.json`, `source/decks/*.json` and
  `source/*.json` (sets_info, illustrators, pokemon_lines). Edit only these.
- Never hand-edit generated files: `index.*`, `activity.*`, CSVs, `albums/*/inventory/`, `sets/`, `pokemon/`, `rarity/`,
  `mechanics/`, `regulation/`, `languages/`, `illustrators/`, `decks/`, `menagerie/collection.json`.
- Never modify anything in `source/albums/*/originals/` (immutable original photos).
- Thumbnails live only in `menagerie/images/` and change only through `python3 tools/thumbs.py` (`add`, `promote`, `score`) and
  `python3 tools/move_card.py`. Never copy, rename or delete image files by hand.
- New photos arrive in `drop/`; process them as described in `AGENT-GUIDE.md` section 2.
- Rebuild after any change, in one of two modes (see "Rebuild modes" below). Ask the owner once which one they want if it is not clear.
- Run `python3 tools/lint_data.py --check` before finishing and fix what it reports.
- Use the system `python3` (3.9, standard library only); `sips` crop offsets are Y before X and never 0.
- Never invent card data: unknown values are `null` with an `unclear_reason`; `confidence: "high"` only with a verified reference image.
- When unsure (fan-made status, which page a photo is, new vs moved card), ask the owner instead of guessing.
- If the folder is a git repository, commit often (source changes together with the regenerated files).
- When done, report flagged cards, unpriced cards and new set groups needing a `source/sets_info.json` entry.

## Rebuild modes

**App data only** (just `menagerie/collection.json`, no markdown/HTML wiki):

```
python3 tools/export_app.py
python3 tools/check_app_format.py
```

In this mode never run the two build scripts and do not create wiki folders.

**Full wiki + app data:**

```
python3 tools/build_report.py albums/albumN/inventory   # each changed album
python3 tools/build_collection.py                       # once, afterwards (also runs export_app.py)
```
