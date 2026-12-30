# tools/

Every script that builds, checks or maintains the collection lives here. All Python tools use the system `python3` (3.9, standard
library only) and are run from the project root, e.g. `python3 tools/lint_data.py --check`. Every tool prints its usage at the top of
the file (its docstring); `python3 tools/<tool>.py --help` shows it for the ones that take options.

The source of truth is `source/` (page JSON, `album.json`, decks, reference JSON). Anything a **build** tool writes is generated and
is overwritten by the next build; never edit it by hand. See `README.md` (layout, schema) and `AGENT-GUIDE.md` (rules).

**Tested on:** macOS 27.0.1 (build 26A434) with the system Python 3.9.6 and Swift 6.4 (Apple's command line tools). Nothing newer
than Python 3.9 syntax is used, so later 3.x versions should work, but only this combination has been run. Other platforms and
Python versions are untested.

## The usual order

```
python3 tools/lint_data.py --check            # data rules; without --check it also fixes what it can
python3 tools/build_report.py albums/albumN/inventory     # one album's report (run for each changed album)
python3 tools/build_collection.py             # everything else, then the app export
python3 tools/check_app_format.py             # the app file still matches APP-FORMAT.md
```

App data only (no wiki): `python3 tools/export_app.py`, then `python3 tools/check_app_format.py`.

## Build tools (generate pages and files)

| Tool | What it does |
|---|---|
| `build_report.py <albums/albumN/inventory>` | One album's report: `index.html\|md`, `album_inventory.csv`, page pages and card notes. Runs the lint first. |
| `build_collection.py` | The collection dashboard (`index.*`, `activity.*`, `collection_inventory.csv`) and runs all the section builders below plus `export_app.py`. |
| `build_sets.py` | `sets/`: one page per set (what the set is, the cards owned) and a sets index by series and by year. Reads `source/sets_info.json`. |
| `build_pokemon.py` | `pokemon/`: cards grouped by generation, evolution line and Pokémon. Reads `source/pokemon_lines.json`. |
| `build_browse.py` | `rarity/`, `mechanics/` and `regulation/`: browse by rarity / finish, by card mechanic (ex, V, Supporter…) and by regulation mark (D…J), each explained. Rules come from `classify.py`; the regulation marks are drawn by `marks.py`. |
| `build_languages.py` | `languages/`: cards by language (Japanese, English, Chinese, Korean, Thai, fan-made). |
| `build_illustrators.py` | `illustrators/`: one page per illustrator across all albums. |
| `build_decks.py` | `decks/`: decks from `source/decks/*.json`; ownership, copies and prices are computed from the inventory. |
| `export_app.py [--package <file.menagerie>]` | Writes `menagerie/collection.json` (the one file the Pocket Menagerie app reads) and optionally a `.menagerie` package of it plus the images. Format: `APP-FORMAT.md`. |

## Check and maintenance tools

| Tool | What it does |
|---|---|
| `lint_data.py [--check] [--check-builds]` | Enforces the data rules on every page file. `--check` only reports (exit 1 on any issue); `--check-builds` also runs the builds twice and requires the second run to write nothing. |
| `check_app_format.py [collection.json]` | Verifies `menagerie/collection.json` against the app's input contract (`APP-FORMAT.md`); run it after every rebuild. |
| `clean_icloud_dupes.py [--delete]` | Finds iCloud/Dropbox sync-conflict copies ("name 2.ext"). Dry run by default; `--delete` removes only copies that are older than or identical to the original. |
| `selftest_app_format.py` | Runs the synthetic cases in `fixtures/format_contract_cases.json` against `check_app_format.py` (export and `--decode-only` modes); never reads real data. The app repo tests keep an identical copy of the fixtures. |
| `selftest_stacks.py` | Regression test for stacked cards (several cards in one pocket). Works on a throw-away copy, never on the real data. |
| `build_price_sources.py` | Writes `price-sources.md\|html` from `source/price_sources.json`: the owner-approved price sites, one table per region (run by `build_collection.py`; skipped when the file is missing). |
| `build_pokemon.py` (data) | Also reads `source/generations.json` (one checked paragraph per generation, shown under each generation heading of `pokemon/index`; skipped when the file is missing). |
| `build_regional.py` | Writes `pokemon/regional-forms.md\|html`: Alolan, Galarian, Hisuian and Paldean cards, with each Pokémon's own generation; the short text per form comes from `source/regional_forms.json` (run by `build_collection.py`). |
| `build_connecting.py` | Writes `connecting-art/index.md\|html` from `source/connecting_art.json` (groups of cards whose artwork joins into one scene; only groups with cards in the collection are listed). An optional `menagerie/images/connecting/<slug>.jpg`, the pictures joined by hand, is shown instead of the separate ones (in the wiki and the app) once every card is owned. |
| `list_unpriced.py` | Writes `unpriced_cards.md\|html\|csv` (also run by `build_collection.py`, linked from the main page): every real card without a price, grouped by language and set, with where each card is, ready for hand pricing. |
| `make_sheets.py <albums/albumN/inventory>` | QA check sheets (your photo beside the reference image, 6 cards per sheet) in `source/work/<album>/qa/`. Needs `sheetbin` (below). |

## Adding and editing data

| Tool | What it does |
|---|---|
| `new_album.py <id> <photo folder> --title … [--grid 2x2]` | Scaffolds a new album from a folder of page photos: originals, upright conversions, `album.json`, placeholder page files. Never overwrites an existing album. |
| `crop_pockets.py <album> <page> --out <dir>` | First-pass crops of each pocket from a converted page photo, to verify and refine. |
| `pageedit.py` | Python helper (`load`, `set_card`, `set_empty`, `save`, `groups`) for filling a page's slots when identifying cards. Imported by agents, never by the builders. |
| `renumber_pages.py shift\|add` | Inserts a page into an album, renaming page files, slots and thumbnails consistently. |
| `move_card.py <album:page:slot> <album:page:slot>` | Moves a card to an empty pocket: renames its thumbnails, updates the page data and logs the change in `album.json`. |
| `thumbs.py add\|promote\|score …` | Manages the thumbnails in `menagerie/images/`: adds a new image (it becomes primary only if clearer, otherwise it is archived), promotes an archived one, measures sharpness. Nothing is ever overwritten or deleted. |
| `added.py` | Library, not a command: the rules and helpers for the `added` / `updated` dates on albums and cards. |

## Enrichment tools (fill fields from reference data; most need network access)

| Tool | What it does |
|---|---|
| `add_years.py <albums/albumN/inventory>` | Adds release dates and years to cards that lack them, from TCGdex set data (via `tcgdex_id`). |
| `enrich_stats.py [--refresh]` | Adds game-play facts (regulation mark, HP, types, attacks, legality, prices where available) to cards that have none. Unknown values stay `null`. |
| `enrich_illustrators.py [--dry-run]` | Fills the `illustrator` field from TCGdex and other sources; records the source in `illustrator_source`. |
| `illustrators.py sync\|list-todo\|apply` | The illustrator registry (`source/illustrators.json`): adds new names, lists those without a native-script name, merges researched entries. |
| `pokemon_lines.py sync` | Fetches species and evolution chains from PokéAPI into `source/pokemon_lines.json`. |
| `set_symbols.py sync\|list [--refresh]` | Fetches each set's symbol into `sets/symbols/` (English sets from pokemontcg.io, Japanese sets from limitlesstcg.com, a few from TCGdex) and records where it came from as `symbol` in `source/sets_info.json`. Shown on card displays and set pages. |
| `english_text.py [--dry-run] [--only albumN]` | Fills the card text (`translation`) for English cards from TCGdex, checking HP or name first so a wrong match is skipped. |
| `translate_cards.py prepare\|apply` | English translations for non-English cards: `prepare` writes batches for a translator (person or agent), `apply` merges the results. |
| `official_english.py` | Proposes official English text for a translated card where an English print exists; the printed card always wins. Review, then `--accept`. |

## Libraries (imported by other tools; not run directly)

| Module | Purpose |
|---|---|
| `paths.py` | The one place that knows the folder layout. Build every path through it. |
| `fileutil.py` | `write_if_changed`: writes a file only when its content changed, which keeps sync services quiet. All build output goes through it. |
| `imagepaths.py` | Where a card's or album's thumbnails live and how they are named. |
| `cardname.py` | How a card is named in reports (English name, plus the printed name for non-English cards). |
| `cardfacts.py` | Facts shared by the builders and the exporter: language normalisation, format legality, duplicate groups. |
| `classify.py` | Rarity, finish and mechanic rules plus their plain-language explanations. |
| `marks.py` | The clean regulation-mark SVGs and the helpers that put a mark or set symbol into HTML / markdown pages. |
| `pagetheme.py` | Page theme text shared by the report builders and the exporter. |

## Image helpers (macOS, Swift)

Compile once (`swiftc` comes with the Xcode command line tools); the binaries are git-ignored.

| Source | Binary | Purpose |
|---|---|---|
| `heic_to_upright_jpg.swift` | `heic_to_upright_jpg` | Converts HEIC / JPEG to an upright JPEG with the EXIF rotation baked in. Used by `new_album.py`. |
| `sheet.swift` | `sheetbin` | Draws the QA sheets for `make_sheets.py`. |
| `imgquality.swift` | `imgqualitybin` | Scores image sharpness for `thumbs.py`. |

```
swiftc -O tools/heic_to_upright_jpg.swift -o tools/heic_to_upright_jpg
swiftc -O tools/sheet.swift -o tools/sheetbin
swiftc -O tools/imgquality.swift -o tools/imgqualitybin
```

On another platform, replace these three with any tool that does the same job (ImageMagick, Pillow…); the Python tools only call
them as commands.

## Other files

| File | Purpose |
|---|---|
| `agent_prompts.md` | Skeleton prompts for handing a batch of pages to sub-agents (identify cards, verify, price). |
| `template/` | The generic documents (`README.md`, `AGENT-GUIDE.md`, `APP-FORMAT.md`, `CLAUDE.md`) that become the starter collection template. |
| `make_template.py` | Builds the starter collection template (all tools, no data) as a ZIP or a folder. `--check` lints and builds it on an empty collection. Not part of the template itself. |
| `migrate_images.py` | One-off migration (2026-10-23) of thumbnails into `menagerie/images/`. Kept for reference; not part of the template. |

## Writing a new tool

- Build every path through `paths.py`, and write every output with `fileutil.write_if_changed` (the lint requires it; mark a
  deliberate exception `# lint: allow-write`).
- A build tool must be idempotent: a second run writes 0 files (`lint_data.py --check-builds` checks this).
- Put a docstring at the top with usage, what it reads and what it writes, and add the tool to this file.
- If the tool changes the shape of the data or of `menagerie/collection.json`, update `README.md`, `APP-FORMAT.md` and the template
  copies in the same change (see `CLAUDE.md`).
