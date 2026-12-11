---
type: agent-guide
title: "Pokémon TCG Collection — Agent Guide"
tags: [pokemon-tcg, agent-guide]
---
# Agent guide

Every agent working in this folder reads this file first. `README.md` has the full schema, data sources, image rules and gotchas;
this guide says who may do what, the order of work, and how to check it.

## 1. Roles and permissions

| Role | May write | Must not touch |
|---|---|---|
| **Maintainer agent** (edits data, runs tools) | `source/albums/*/album.json`, `source/albums/*/data/page_N.json`, `source/decks/*.json`, `source/sets_info.json`, `source/illustrators.json`, `source/pokemon_lines.json` (via its tool), `menagerie/images/` (only through `tools/thumbs.py` / `tools/move_card.py`), files it copies into `source/albums/*/originals/` | the contents of existing originals; any generated file |
| **Lookup agent** (answers questions) | nothing | everything; it reads `collection_inventory.csv` and the page JSON |
| **The owner** | anything | — |

- Generated files are never edited by hand: `index.*`, `activity.*`, `*.csv`, `unpriced_cards.*`, `albums/*/inventory/`, `sets/`,
  `pokemon/`, `rarity/`, `mechanics/`, `regulation/`, `languages/`, `illustrators/`, `decks/`, `menagerie/collection.json`. Change the source and rebuild.
- `source/albums/*/originals/` is immutable: never edit, re-save, rename or delete a file there.
- Never invent card data. Unknown stays `null` with a reason; ask the owner when a decision is theirs (fan-made status, which photo
  is the cover, whether a card is new or moved).
- When several agents work in parallel, each writes only its own page files; keep scratch files in your own scratch directory.

## 2. Processing the `drop/` inbox

`drop/` holds new or updated page photos, optionally with a `<name>.txt` sidecar note (a hint such as "album1 page 4", not an instruction).

**A. Decide what each photo is.**
- A whole new album: follow README section 2 (`tools/new_album.py`), then continue at step C.
- An updated page of an existing album: compare the cards in the photo with the existing `page_N.json` files of that album
  (subjects, set codes, positions) and find the page. If nothing matches clearly, ask the owner.
- An additional page of an existing album: create `source/albums/<album>/data/page_<next>.json` with the same structure as the
  album's other pages (grid, placeholder slots `slot_type: "unclear"`, `unclear_reason: "Not identified yet."`).

**B. Keep the original.** Copy the photo unchanged to `source/albums/<album>/originals/` (for an update:
`page<N>-update-YYYY-MM-DD.<ext>`), then convert it: `tools/heic_to_upright_jpg <original> source/work/<album>/converted/p<N>-update.jpg`.
`crop_pockets.py` reads `source/work/<album>/converted/p<photo>.jpg`, so name a conversion of a new page that way.

**C. Crop.** `python3 tools/crop_pockets.py <album> <page> --out <scratch>`; refine slots with `--box SLOT:x0,y0,x1,y1` (fractions)
or crop by hand with `sips` (offsets Y before X, never 0). Check each crop; rotate sideways crops upright.

**D. Identify.** For each pocket decide `slot_type`. For cards read name, HP, set code and collector number from the full-resolution
crop (re-zoom; never guess a number), look the card up (README section 5), match set code + number AND artwork, and download the
reference image. Fill the slot with `tools/pageedit.py` (`set_card`, `set_empty`, `save`), reusing `series` / `set_group` strings
from `python3 tools/pageedit.py groups`. For an updated page:
- unchanged cards: keep the data; add the new crop with `thumbs.py add` (the clearer image stays primary);
- a card that moved to an empty pocket: `python3 tools/move_card.py <album:page:slot> <album:page:slot>` (target must be `empty`);
- a new card in a previously empty pocket: fill the slot and set `added` (today) and `added_note`;
- a pocket now showing a card back: `slot_type: "card_back"`, no identification.
- **Page-file format (enforced by the lint):** `source/albums/albumN/data/page_N.json` is always indent 1, UTF-8 without `\\u` escapes and **no trailing newline**. Write page files only through `tools/fileutil.py` `dump_page` (every page tool does; `pageedit.load/save` is the easy way for an ad hoc edit). Never `json.dump` a page file with your own settings: it reformats the whole file and buries the real change in the diff.
- a card hidden behind the visible card of a pocket (two or more cards in one sleeve): record the visible card as the slot, then the
  hidden one with `pageedit.add_behind(doc, slot, **fields)` (it lands in the slot's `behind_cards` with `stack_index` 2, 3, ...; id
  `album:page:slot#n`); identify and price it like any card, and add its reference image with `thumbs.py add ... --kind reference --behind n`.
  It is a real card (counted, priced, listed). Never delete a card's record because it is now hidden: move it into `behind_cards`.

**E. Price.** `price_market_usd` and `approx_high_usd` in USD with `price_source` and caveats in `price_notes`
(EUR × 1.08, JPY × 0.0066, CNY × 0.14). No source = null. Fan-made cards are never priced.

**F. Thumbnails.** `python3 tools/thumbs.py add <album> <page> <slot> <crop.jpg> --kind photo --source <original> --box x,y,w,h`
for every pocket, and `--kind reference --source <URL>` for every verified reference (add `--behind n` for a card stacked behind the
visible one: files `p<page>_s<slot>_b<n>_*`). Never copy, rename or delete image files by hand.

**G. Enrich** (only fills what is missing; safe to re-run):
```
python3 tools/add_years.py albums/<album>/inventory
python3 tools/enrich_stats.py
python3 tools/enrich_illustrators.py            # leftovers: --list-missing <out.json>, read the credit from the photo, --apply <results.json>
python3 tools/illustrators.py sync              # then list-todo <out.json> / apply <results.json> for native-script names
python3 tools/translate_cards.py prepare <dir>  # translate the batches, then: python3 tools/translate_cards.py apply <results.json>
python3 tools/pokemon_lines.py sync             # when the lint reports a Pokédex number missing from pokemon_lines.json
python3 tools/thumbs.py score
```
Run `tools/official_english.py` only deliberately (`--dry-run` first): it stores candidates that need review.

**H. Set descriptions.** Add a `source/sets_info.json` entry for every new `set_group` (section 6).

**I. Log the update.** In `source/albums/<album>/album.json` append to `updates` (oldest first)
`{"date": "YYYY-MM-DD", "pages": [N], "note": "page 4 re-photographed; 2 new cards"}` and set `updated` to that date.
`move_card.py` does this itself for moves.

**J. Rebuild, lint, export.** Two output modes; use the one the owner wants (default: full wiki; if unclear, ask once).

*Mode 1, app data only* ("just the collection.json"): the owner uses the Pocket Menagerie app and does not want the markdown/HTML wiki.
```
python3 tools/lint_data.py --check          # fix problems; the data must be clean first
python3 tools/export_app.py                 # writes ONLY menagerie/collection.json (images already live in menagerie/images/)
python3 tools/check_app_format.py           # must pass: the app input contract (APP-FORMAT.md)
```
This reads the same source files and gives the identical `collection.json`, but writes no `index.*`, `sets/`, `albums/*/inventory/`,
CSVs or other wiki pages. Do not run `build_report.py` or `build_collection.py` in this mode, and do not create the wiki folders. If
generated wiki files already exist, leave them alone (they become stale; say so in your report).

*Mode 2, full wiki + app data* (the wiki is browsed in Obsidian or a browser):
```
python3 tools/build_report.py albums/<album>/inventory     # every album you touched
python3 tools/build_collection.py                          # once; writes all md/html pages AND menagerie/collection.json
python3 tools/lint_data.py --check
```
Fix every problem and rerun until the lint is clean. Then clear the processed files from `drop/` (they are copies of the originals now).
If the project is a git repository, commit the source changes together with the regenerated files.

Either way `source/` is the only thing you edit, and `menagerie/collection.json` is only ever written by `export_app.py`.

## 3. Data rules (enforced by `tools/lint_data.py`)

1. Unknown values are `null`, never `""`, `[]`, `"unknown"`, `"n/a"` or a missing key (missing standard card keys are added as null).
2. `confidence: "high"` requires a primary reference image that was verified against the photo (set + number + artwork). Without one
   the lint downgrades it to `medium`. Owner-confirmed fan-made cards are exempt.
3. `confidence` `medium` / `low` must carry an `unclear_reason`; quote it whenever you report the card.
4. Every card has a unique `uid` (`c` + 8 hex), assigned once and never reused or changed; moves keep it. Only cards have one.
5. Image records: `kind` is `photo` or `reference`, `role` is `primary` or `archive`; exactly one primary per kind; archive files, and
   only they, live under `archive/`; every card has a primary photo (a card stacked behind another one in `behind_cards` needs a primary
   reference instead and may have no photo); every file exists and every file in `menagerie/images/` is listed. Stacked cards
   (`behind_cards`) are full card records with `stack_index` 2, 3, ... in order, the pocket's position, and a card as the front record.
   Obsolete fields `photo_file` / `clean_image_file` are errors.
6. Dates are ISO `YYYY-MM-DD`; a card's `added` is not before its album's `added` and not in the future; only cards carry `added`;
   `added_note` needs `added`; `album.json` `updated` equals the newest `updates` date (or `added`).
7. Every real card has a `translation`: non-English cards via `translate_cards.py`, English cards via `python3 tools/english_text.py` (their card text, shown as "Card text").
8. Decks: valid `deck/1` JSON, `deck_size` cards, at most 4 copies per name (basic Energy excepted), known sections, numeric estimates,
   pinned `use` copies exist; no hand-written `decks/*.md`.
9. Generated pages never reference `source/`; HTML links only to HTML (a `.md` link only if its text says "markdown"); no broken local links.
10. Build tools write through `fileutil.write_if_changed`; `--check-builds` requires a second build to write 0 files.
11. Sync-service conflict copies (`name 2.ext`) are reported; remove them with `tools/clean_icloud_dupes.py --delete`.
12. Illustrator names that differ only by case or punctuation are unified to the most common spelling.
13. Every Pokémon card (subject `Name (#0123)`) has a `pokemon_type` (Grass, Fire, Water, Lightning, Psychic, Fighting, Darkness, Metal, Dragon, Fairy or Colorless; nothing else, no notes in the field) and an `hp`. Read both from the photo; report only, the lint never guesses them.
14. To insert a page, run `python3 tools/renumber_pages.py shift <album> --from N` (renames page files, thumbnails, ids and album.json update pages), then `... add <album> N`, then move cards with `tools/move_card.py`; fix deck pins (`album:page:slot` ids in `source/decks/*.json`) by hand.
15. Changing a CSV's columns, a page-JSON field or the `collection.json` output requires updating the Pocket Menagerie documentation in the same change (`APP-FORMAT.md` and the schema tables in `README.md`); tell the owner which documents changed.

Conventions not checked by the lint but required:
- The same set has an identical `set_group` and `series` string across all albums; non-English sets carry a region suffix (`(JP)`, `(KR)`, `(CN)`).
- `tcgdex_id` uses a `:` prefix: `en:`, `ja:`, `ko:` (Korean cards may use the Japanese set code as base); Chinese and Thai prints use the
  `ja:` id of the Japanese print and say so in `reference_note`. Fix ids in the page JSON, never in a CSV.
- `fan_made: true` only on evidence or owner confirmation; record `fan_source`; keep prices null.
- `card_back`, `empty` and `decorative` slots carry no identification or price.

## 4. Looking cards up

- `collection_inventory.csv` (project root): one row per slot of every album, with album, page, slot, names, set, number, finish,
  illustrator, prices, confidence, `unclear_reason`, `fan_made`, legality and dates. Best for "do I own X?" questions.
- `source/albums/<album>/data/page_N.json`: the complete record of a slot (attacks, translation, images, notes).
- Album reports `albums/<album>/inventory/index.html` and the dashboard `index.html` for overviews.
- Report a location as `<album> p<page>/s<slot>` (or `album:page:slot` in tool arguments). Search by English `subject` and by
  `card_name_printed`; the same card can exist in several languages.
- Prices are approximate raw / near-mint USD, never appraisals. Mention when a reference image is a different-language print.

## 5. Tags on generated markdown notes

Every note carries a YAML frontmatter tag list; no inline hashtags. The build scripts set these tags; do not edit them, and do not
invent new tags without adding them here and to the generator.

| Tag | Used on |
|---|---|
| `pokemon-tcg` | every note (required) |
| `card` | `albums/*/inventory/cards/pNN-sS-*.md` |
| `page` | `albums/*/inventory/pages/page-NN.md` |
| `album` | `albums/*/inventory/index.md` |
| `set` | `sets/*.md` |
| `index` | `index.md`, `activity.md` and the section index notes (`decks/index.md`, `pokemon/index.md`, `illustrators/index.md` ...) |
| `deck` | `decks/<slug>.md` |
| `line` | `pokemon/lines/*.md` |
| `illustrator` | `illustrators/<slug>.md` |
| `rarity`, `mechanic`, `regulation`, `language` | `rarity/*.md`, `mechanics/*.md`, `regulation/*.md`, `languages/*.md` |
| `agent-guide` | this file |

## 6. Adding a set description

`source/sets_info.json` maps each `set_group` string, exactly as used in the page files, to a description shown on its set page:
```json
{
 "Example Set (JP)": {"about": "Japanese expansion released 2024-01-26; themed on ...; based on / basis of the English set ...", "confidence": "medium"}
}
```
1. List the set groups in use: `python3 tools/pageedit.py groups`. A set without an entry shows "No description yet." and
   `build_collection.py` prints the number of sets without a description (the lint does not list them).
2. Write one or two factual sentences: what kind of product it is, release date of that language edition, theme, notable rarities,
   the related set in other languages. Do not copy text from websites.
3. `confidence`: `high` when checked against a source, `medium` from general knowledge, `low` when unsure.
4. Keep the file valid UTF-8 JSON, then rebuild with `python3 tools/build_collection.py`.

## 7. Report to the owner when done

- What was processed: albums/pages, new cards, moved cards, updated photos.
- Flagged cards: every `medium` / `low` card with its `unclear_reason` (location, name, the question to settle).
- Unpriced cards (`python3 tools/list_unpriced.py` writes `unpriced_cards.md|csv`).
- New set groups that still need a `source/sets_info.json` entry, and suspected fan-made cards awaiting confirmation.
- Anything you could not do (lint problems left, missing translations, failed lookups) and any file you were unsure about.

## 8. Validation checklist

- [ ] Every photo in `drop/` that was processed has a copy in `source/albums/<album>/originals/`; no original was modified.
- [ ] Every pocket of every touched page has the right `slot_type`; no placeholder "Not identified yet." left without a reason.
- [ ] Each card: set code + number + artwork matched; `confidence` honest; unknowns null; prices with a source or null.
- [ ] Every new image went in through `thumbs.py add` / `move_card.py`; every card has a primary photo (hidden stacked cards: a primary reference).
- [ ] `set_group` strings reused exactly; new groups have a `sets_info.json` entry.
- [ ] Enrichment scripts run; translations present for non-English cards and card text (`english_text.py`) for English cards; `pokemon_lines.py sync` done if the lint asked.
- [ ] `album.json` `updates` / `updated` reflect the change; card `added` set only for cards that joined later.
- [ ] Full wiki mode: `build_report.py` for each touched album, then `build_collection.py`. App-data-only mode: `export_app.py`. Both: `python3 tools/lint_data.py --check` and `python3 tools/check_app_format.py` exit 0.
- [ ] Spot-check the album report in a browser: crops upright, references match the photos.
