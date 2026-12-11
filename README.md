# Pokémon TCG Collection

**What this is.** A wiki and inventory of a Pokémon TCG card collection kept in binders. You photograph each binder page; the
photos are turned into one small data file per page (card, set, language, finish, price…); a set of Python scripts then builds
a browsable wiki (HTML and markdown) and a single file that the Pocket Menagerie app reads.

**It is designed to be generated and maintained by an LLM agent** (Claude Code or similar): the agent reads the photos,
identifies the cards, looks up sets and prices, writes the data files and runs the build. A person can do the same work by hand;
the sections below say what is needed either way.

## How to use this folder

There are two ways to work, and the same files serve both.

**A. With an LLM agent (recommended).** Open this folder in the agent and tell it what you want ("add the photos in `drop/` as
album 2", "re-price album 1", "run the lint"). The agent reads `CLAUDE.md` and `AGENT-GUIDE.md` by itself, which hold the rules it
must follow. Because the agent can read and rewrite the scripts in `tools/`, you may port them: change the language, the
platform (Windows, Linux, a web service, a database), the price or card-data sources, the look of the wiki, anything. The only
fixed point is the **final file format**, and it matters only if you want the Pocket Menagerie app to ingest the collection: then
`menagerie/collection.json` and its images must follow `APP-FORMAT.md` exactly (`python3 tools/check_app_format.py` verifies it).
If you do not use the app, nothing is fixed: change the data schema, the folder layout, the output formats, anything.

**B. By hand, without an agent.** Everything still works, but you are now the agent, so follow the rules closely:
- Read `AGENT-GUIDE.md` as your checklist. It is written for agents, but its rules (what to edit, how to identify and tag cards,
  what the lint requires) are exactly what keeps the data consistent.
- Edit only `source/`; never hand-edit generated files (section 1).
- Fill every required field of the page schema (section 3) and keep the conventions on dates, names, sources and images
  (sections 5 to 11). Cards that are guessed should be flagged as such, not presented as certain.
- After every change run the lint and the build (section 2 and `AGENT-GUIDE.md`) and fix what the lint reports before relying
  on the output.
- If the format drifts the wiki still builds, but the app may refuse the collection. `python3 tools/check_app_format.py` tells you.

| File | Written for | Content |
|---|---|---|
| `README.md` (this file) | people | what the project is, the layout, the data schema, sources and gotchas |
| `AGENT-GUIDE.md` | agents (and careful humans) | operating manual: roles, lookup rules, tagging standards, lint rules |
| `APP-FORMAT.md` | anyone changing the output | the frozen format the Pocket Menagerie app reads |
| `CLAUDE.md` | the agent | short entry point that points at the files above |

**Data flow:**

```
photos of binder pages  ->  one JSON file per page (source of truth)  ->  Python build tools  ->  HTML + markdown wiki
                                                                                      \->  menagerie/collection.json + menagerie/images/ (Pocket Menagerie app)
```

The wiki has a collection dashboard, one report per album, and pages per set, Pokémon / evolution line, rarity, card mechanic,
language, illustrator and deck, plus an activity log. Every HTML page has a markdown twin, so the project root can be opened as an
Obsidian vault or read on GitHub.

Requirements for the scripts as shipped: macOS, the system `python3` (3.9; standard library only, no pip packages), `sips`
(built in) and `swiftc` (Xcode command line tools) for three small image helpers. **Tested on** macOS 27.0.1 with the system Python 3.9.6 and Swift 6.4; other platforms and Python versions are untested. These are the parts to replace if you move to
another platform.

## 1. Folder layout

```
README.md, CLAUDE.md, AGENT-GUIDE.md     documentation (AGENT-GUIDE.md = operating manual for agents)
tools/                                   all build and maintenance scripts (tools/paths.py knows the layout)
drop/                                    INBOX: new photos wait here (people and the app put files here)
source/                                  SOURCE OF TRUTH: everything hand- or agent-edited
  albums/albumN/album.json               title, subtitle, page rule, added / updated / updates log
  albums/albumN/data/page_N.json         one file per album page (the card data)
  albums/albumN/originals/               the original photos exactly as received (never modified)
  decks/<slug>.json                      deck definitions
  sets_info.json                         set descriptions {set_group: {about, confidence}}
  illustrators.json                      illustrator native-script names (+ optional "background" text shown on the illustrator page)
  pokemon_lore.json                      optional {first Pokédex number of a line ("0644"): lore text} shown on the Pokémon line page
  pokemon_lines.json                     Pokédex species + evolution chains (from PokéAPI)
  work/albumN/converted/, work/albumN/qa/   created on demand: upright photo conversions, QA sheets (disposable)
menagerie/                              GENERATED app folder AND the only image store
  collection.json                        the whole collection as one file (read by the Pocket Menagerie app)
  images/albumN/pN_sS_photo.jpg          crop of pocket S on page N from your photo (primary)
  images/albumN/pN_sS_ref.jpg            reference image of the real card (primary)
  images/albumN/cover.jpg                album cover thumbnail (optional)
  images/archive/albumN/...              older / less clear thumbnails (kept, never deleted)
index.html|md, activity.html|md, collection_inventory.csv     GENERATED dashboard, activity log, flat file of every slot
albums/albumN/inventory/                 GENERATED album report: index.html|md, album_inventory.csv, pages/, cards/
sets/ pokemon/ rarity/ mechanics/ regulation/ languages/ illustrators/ decks/   GENERATED wiki sections
```

Rules that keep the project consistent:
- Edit only `source/`. Everything else is generated; a hand edit is overwritten by the next build.
- Generated pages and the app reference only `menagerie/images/`, never `source/` (the lint checks this).
- `menagerie/images/` holds hand-checked crops and downloaded references; it cannot be rebuilt, so back it up together with
  `source/` (the originals are git-ignored because of their size; back them up separately).

## 2. Quick start: the first album

1. **Compile the image helpers** (once):
   ```
   swiftc -O tools/heic_to_upright_jpg.swift -o tools/heic_to_upright_jpg   # HEIC/JPEG -> upright JPEG (EXIF rotation baked in)
   swiftc -O tools/sheet.swift -o tools/sheetbin                           # QA sheets (tools/make_sheets.py)
   swiftc -O tools/imgquality.swift -o tools/imgqualitybin                 # sharpness scorer (tools/thumbs.py)
   ```
   `tools/new_album.py` does not report a missing converter; compile it before scaffolding.
2. **Photos**: put one photo per page into a subfolder of the inbox, e.g. `drop/album1/`. The page order is the last number in
   each file name (`... 2.jpeg` sorts before `... 10.jpeg`).
3. **Scaffold the album**:
   ```
   python3 tools/new_album.py album1 drop/album1 --title "Example Binder" --subtitle "Mixed cards" --grid 3x3 --first-photo-is-cover
   ```
   Options: `--grid RxC` (default 3x3; 2x2 for 4-pocket pages), `--first-photo-is-cover` (photo 1 becomes the cover, page = photo − 1;
   otherwise page = photo number), `--added YYYY-MM-DD` (default today), `--page-rule "..."`. It copies the photos unchanged to
   `source/albums/album1/originals/`, writes upright conversions to `source/work/album1/converted/p<photo>.jpg`, `album.json`, and a
   placeholder `page_N.json` per page (every slot `unclear`, "Not identified yet."). It refuses to overwrite an existing album.
   For a cover thumbnail, save a resized cover as `menagerie/images/album1/cover.jpg` (`sips -Z 700 ...`).
4. **Crop the pockets**: `python3 tools/crop_pockets.py album1 1 --out <scratch dir>` splits the converted photo into an even grid
   with a 3% margin. Fix a slot with `--box SLOT:x0,y0,x1,y1` (fractions 0-1 of width/height, y from the top). Check every crop by eye.
5. **Identify** each card (section 5) and fill the page with `tools/pageedit.py` (`set_card`, `set_empty`, `save`; run
   `python3 tools/pageedit.py groups` to reuse existing `series` / `set_group` strings exactly).
6. **Thumbnails**: register each crop and each verified reference image:
   ```
   python3 tools/thumbs.py add album1 1 3 crop.jpg --kind photo --source "<original photo file>" --box x,y,w,h
   python3 tools/thumbs.py add album1 1 3 ref.jpg --kind reference --source "<image URL>"
   python3 tools/thumbs.py add album1 1 3 ref2.jpg --kind reference --source "<image URL>" --behind 2   # a card hidden behind it (section 3)
   ```
7. **Enrich**, in this order:
   ```
   python3 tools/add_years.py albums/album1/inventory      # release dates from TCGdex for cards with a tcgdex_id
   python3 tools/enrich_stats.py                           # regulation mark, legality, HP, stage, retreat, max damage
   python3 tools/enrich_illustrators.py                    # illustrator from TCGdex / fan_source
   python3 tools/illustrators.py sync                      # register new illustrator names in source/illustrators.json
   python3 tools/translate_cards.py prepare <dir>          # then translate, then: python3 tools/translate_cards.py apply <results.json>
   python3 tools/pokemon_lines.py sync                     # evolution lines for Pokémon not yet in source/pokemon_lines.json
   python3 tools/thumbs.py score                           # width/height/sharpness for image records that lack it
   ```
   Add a `source/sets_info.json` entry for every new `set_group` (AGENT-GUIDE.md section 6).
8. **QA sheets** (catches real errors): `python3 tools/make_sheets.py albums/album1/inventory` writes photo | reference sheets to
   `source/work/album1/qa/`. Look for references that show a different card or variant, and finish/rarity labels that disagree with the photo.
9. **Build and lint**:
   ```
   python3 tools/build_report.py albums/album1/inventory    # once per changed album
   python3 tools/build_collection.py                        # once, after all album reports
   python3 tools/lint_data.py --check                       # report only; exit 1 if anything would change
   ```
   That is the **full wiki** mode (markdown + HTML pages and `menagerie/collection.json`). If you only want the data for the
   Pocket Menagerie app, skip both builds and run just `python3 tools/lint_data.py --check`, `python3 tools/export_app.py` and
   `python3 tools/check_app_format.py`: it writes only `menagerie/collection.json` (identical to the one the full build writes) and none
   of the wiki pages. See AGENT-GUIDE.md section 2, step J.
   The lint also runs (and auto-fixes what it can) at the start of both builds. `python3 tools/list_unpriced.py` writes
   `unpriced_cards.md|csv`, the cards still to price by hand.

## 3. Page data schema (`source/albums/albumN/data/page_N.json`)

```json
{"page": 1, "photo": 2, "grid": {"rows": 3, "cols": 3}, "layout_notes": null, "slots": [ ...rows*cols slot objects... ]}
```
- `grid` is optional (default 3x3). Slots are numbered row-major as seen in the upright photo: 1 = top-left, 3 = top-right,
  9 = bottom-right; `row` / `col` follow the grid.
- `"layout": "single"` marks a page that is one card on its own (e.g. attached to a cover); it has exactly one slot.
- An optional `"theme"` overrides the computed page theme (`tools/pagetheme.py`: illustrator, repeating Pokémon, shared card kind, else "Mixed: ...").

| Slot field | Meaning |
|---|---|
| `page`, `photo`, `slot`, `row`, `col` | position (required on every slot) |
| `slot_type` | required: `card`, `decorative` (art cards, stickers, code cards, oversized art), `card_back` (the back of a card whose face is elsewhere), `empty`, `unclear` |
| `subject` | English name + National Pokédex number, e.g. `Pikachu (#0025)`; Trainers by name |
| `card_name_printed` | name as printed (native script for non-English cards) |
| `language` | English, Japanese, Korean, Simplified Chinese, Traditional Chinese, Thai ... |
| `collector_no`, `set_code`, `set_name`, `pack_product`, `finish_rarity` | as printed, then resolved |
| `hp`, `pokemon_type`, `attacks` | printed facts; `attacks` is text, attacks separated by `;` |
| `release_year`, `release_date`, `release_source` | release of this language edition's set (ISO date) |
| `series`, `set_group` | normalised names; the same set has an identical `set_group` string everywhere, non-English sets carry a region suffix such as `(JP)`, `(CN)` |
| `tcgdex_id` | lookup id with language prefix: `en:sv3pt5-25`, `ja:SV2a-025`, `ko:...`; Chinese/Thai prints use the `ja:` id of the Japanese print (say so in `reference_note`) |
| `clean_image_url` | where the verified reference image came from; null when none was verified |
| `uid` | stable card id, `c` + 8 hex; assigned once (by `pageedit.set_card` or the lint), never reused, kept when a card moves; cards only |
| `images` | thumbnail records (section 8) |
| `price_market_usd`, `approx_high_usd` | numbers in USD (raw, near-mint); null when unknown |
| `price_source`, `price_notes` | where the price came from, caveats |
| `confidence`, `unclear_reason` | `high` / `medium` / `low`; medium and low require an `unclear_reason` |
| `resolution_notes`, `reference_note`, `notes` | research findings; e.g. "reference is the JP print"; condition, glare ... |
| `illustrator`, `illustrator_source` | English credit; `tcgdex`, `photo`, `jp print` or `fan_source` |
| `regulation_mark`, `legal_standard`, `legal_expanded`, `hp_value`, `stage`, `retreat_cost`, `max_damage`, `max_damage_text`, `max_damage_cost`, `stats_source` | filled by `enrich_stats.py`; facts, not a power ranking |
| `translation`, `translation_source` | English text of non-English cards, and the card text of English cards (section 11) |
| `fan_made`, `fan_source` | section 10 |
| `added`, `added_note`, `moved` | section 9 |
| `behind_cards`, `stack_index` | cards hidden behind the visible card of the pocket (below) |

Null rules: an unknown value is `null`, never `""`, `[]`, `"unknown"` or a missing key (the lint adds missing standard keys as null).
Non-card slots (`empty`, `card_back`, `decorative`) carry no identification and no price, and are not counted as cards.

**Several cards in one pocket (stacked cards).** A pocket can hold a card hidden behind the visible one. The visible card is the slot
itself; the hidden ones go in its `behind_cards` list, front to back. Each entry is a full card record like any card slot
(`slot_type: "card"`, its own `uid`, the same `page`, `slot`, `row`, `col` and `photo` as the pocket) plus `stack_index` (2 for the first
card behind, then 3, ...; the front card is 1 and has no `stack_index`), with its own `images`. Hidden cards are real cards: they are
counted, priced and listed everywhere (sets, languages, Pokémon lines, illustrators, decks, CSVs, duplicates). Card ids: the front card is
`album:page:slot`, a hidden card `album:page:slot#n` (n = `stack_index`); deck pins (`use`) may name either. Card notes of hidden cards are
named `pNN-sS-<name>-<n>.md`; album pages show the pocket with a "+N behind" badge and list the hidden cards as "behind slot S".
Add one with `pageedit.add_behind(doc, slot, **fields)` (edit it later with `set_card(doc, slot, behind=n, ...)`), its images with
`thumbs.py add ... --behind n` (files `p<page>_s<slot>_b<n>_ref.jpg` / `_photo.jpg`). A hidden card needs a primary reference image; it may
have no photo at all (it does not show in the page photo; an old crop from before it was covered stays an archive photo).

## 4. Album metadata (`source/albums/albumN/album.json`)

`title`, `subtitle`, `page_rule` (e.g. "page = photo number - 1 (photo 1 = cover)"), `source_note`, optional `cover` ("cover.jpg";
if set, `menagerie/images/albumN/cover.jpg` must exist), optional `theme_by_illustrator` (page themes by illustrator), and the dates in section 9.

## 5. Data sources and their pitfalls

- **TCGdex** `https://api.tcgdex.net/v2/{en|ja}/cards/{SETID}-{NUM}`: HP, types, attacks, rarity, illustrator, image at `.../high.png`,
  Cardmarket EUR prices; `/v2/{lang}/sets/{id}` has `releaseDate`. Japanese ids look like `SV2a-025`, `S12a-039`.
- **pokemontcg.io** `https://api.pokemontcg.io/v2/cards?q=set.id:sv5%20number:55`: English cards with TCGplayer USD prices; often down (HTTP 403/500).
  Unlimited-print images: `https://images.pokemontcg.io/{set}/{num}_hires.png`.
- **Yuyu-tei** (Japanese retail, JPY): scans at `https://card.yuyu-tei.jp/poc/front/{set}/{id}.jpg`; the set page
  `https://yuyu-tei.jp/sell/poc/s/{set}` lists the ids. Images carry a faint watermark.
- Also useful: Cardrush, Bulbapedia, Serebii, Pokellector, pokemon-card.com / asia.pokemon-card.com, eBay sold listings, snkrdunk.

Pitfalls:
- **TCGdex images can be wrong** (a set/number returning another card's art). Always compare photo and reference by eye; Yuyu-tei scans are a good fallback for Japanese cards.
- **TCGdex mislabels some sets** (e.g. `sv4a` named "Raging Surf"; it is Shiny Treasure ex). Trust the printed set code.
- **1st Edition vs Unlimited**: some vintage TCGdex scans show the 1st Edition stamp; pokemontcg.io gives Unlimited. Check the stamp in the photo.
- **Korean / Chinese / Thai** cards have no database entries: use the Japanese print (same art and number) as reference and note it in
  `reference_note`. Simplified-Chinese sets usually have no price or image source at all; some price sites refuse scripted requests.
- **Match on set code + collector number AND artwork.** Numbers are easily misread (089/080, 105/106); re-zoom the full-resolution crop before accepting.
- **Finish** (reverse holo, Poké Ball / Master Ball pattern, mirror) is often undecidable through a sleeve: keep `confidence` medium and say why.

**Prices** are approximations, never appraisals: `price_market_usd` = typical market price, `approx_high_usd` = realistic high.
For Cardmarket data from TCGdex, "high" is the maximum of avg / avg7 / avg30 / trend (not a real sale). Conversions:
**EUR × 1.08, JPY × 0.0066, CNY × 0.14**. English cards use TCGplayer when available. Vintage Cardmarket averages are skewed by
1st-Edition listings. A single retailer or eBay asking price is rough; say so in `price_notes`.

**Release year** = release of the specific language edition's set (Japanese set for Japanese cards; Korean cards use the Japanese date).

## 6. Decks (`source/decks/<slug>.json`)

A deck file records only decisions (cards, counts, strategy). Ownership, locations, copies to buy and cost are computed at build time.

```json
{"schema": "deck/1", "slug": "pikachu-ex-deck", "title": "Pikachu ex Deck (Casual)", "description": "One sentence.",
 "status": "suggestion", "format": "Casual / Unlimited", "deck_size": 60,
 "energy_type": ["lightning"], "keywords": ["pikachu"], "author": "...", "created": "YYYY-MM-DD", "basis": "...", "strategy": "...",
 "cards": [
  {"qty": 4, "section": "pokemon", "name": "Pikachu ex", "print": "Surging Sparks 057/191", "use": ["album1:3:5"],
   "match": ["Other name"], "est_unit_usd": 1.50, "est_source": "...", "note": "..."},
  {"qty": 12, "section": "energy", "name": "Lightning Energy", "basic_energy": true}],
 "roles": [{"card": "Pikachu ex", "role": "main attacker"}], "notes": ["free text"]}
```
`slug` equals the file name; `status` is `suggestion`, `built` or `retired`; sections are `pokemon`, `item`, `tool`, `supporter`,
`stadium`, `energy`. `use` pins owned copies (`album:page:slot`); `match` / `alt_names` count other inventory names as this card.
The lint requires `deck_size` cards, at most 4 copies per name (basic Energy excepted), known sections, numeric estimates and pinned
copies that exist. Fan-made cards never count. `build_collection.py` (or `build_decks.py`) writes `decks/`; never edit those files.

## 7. Generated outputs and the app export

`build_report.py <inv>` writes the album report (`albums/albumN/inventory/index.html`, `album_inventory.csv`; anchors `#c{page}_{slot}`,
`#p{page}`). `build_collection.py` writes the dashboard, all markdown notes, `collection_inventory.csv`, `activity.*` and every wiki
section (sets, Pokémon by line and by type, rarity, mechanics, languages, illustrators, decks), then runs `tools/export_app.py`.
Builds are idempotent: outputs go through `tools/fileutil.write_if_changed`, and each build prints `files written: N, unchanged: M`.
Markdown notes are only overwritten when they carry the `generated_by` marker. Rarity, finish and mechanic groups are derived by rules
in `tools/classify.py` from `finish_rarity` and the name; improve a rule and rebuild, nothing is stored.

**App export.** `python3 tools/export_app.py` writes `menagerie/collection.json` (schema `menagerie/1`, documented in the script's
docstring); image paths inside are relative to `menagerie/`. The app can link the folder in place or import it.
`--package <file.menagerie>` additionally writes a ZIP (collection.json, manifest.json, images downsized to 420px; `--package-size N`),
`--out <dir>` writes the folder elsewhere.

## 8. Images

- Thumbnails live only in `menagerie/images/`. Each slot lists its files in `images[]`:
  `{file, kind: photo|reference, role: primary|archive, source, width, height, sharpness, added, box, note, legacy}`; `file` is relative
  to `menagerie/images/`. Exactly one primary per kind; archive files, and only they, live under `archive/`; every card needs a primary photo,
  except a card stacked behind another one (`behind_cards`), which needs a primary reference instead. File names: `p<page>_s<slot>_photo.jpg`,
  `p<page>_s<slot>_ref.jpg`; a stacked card `p<page>_s<slot>_b<n>_ref.jpg` (and `_b<n>_photo.jpg`); archive copies add a date and number.
- Add images only with `tools/thumbs.py add`. **Clearer wins**: a new image becomes primary unless it is more than 10% less sharp than
  the current primary (within 10% the newer wins); the loser goes to `archive/`. Nothing is overwritten or deleted.
  `tools/thumbs.py promote <album> <page> <slot> <archived-file>` makes an archived image primary.
- Move a card to an empty pocket with `python3 tools/move_card.py album1:4:8 album1:6:2 [--note "..."]`: it renames the thumbnails,
  keeps the `uid`, records `moved`, archives the target's empty-pocket photo and logs the update in `album.json`. Cards stacked behind
  the moved card go with it (their `_b<n>_` files are renamed too); a single hidden card (`album:page:slot#n`) cannot be moved on its own.
- `python3 tools/selftest_stacks.py` checks the stacked-card handling (editing tools, lint, export, app format) on a temp copy.
- The lint reports missing files, unreferenced files in `menagerie/images/`, duplicate uids and pages that reference `source/`.

## 9. Dates

- `album.json`: `added` (required, YYYY-MM-DD: the day the album entered the collection), `updates` (log, oldest first:
  `[{"date", "pages": [..], "note"}]`) and `updated` (the newest update date, or `added` when the log is empty).
  Add an `updates` entry whenever a page is re-photographed or cards are added or moved.
- A card gets its own `added` (+ optional `added_note`) only when it joined after its album; cards that came with the album have none.
  Moving is not an add event (a move into another album does set `added`). Rules live in `tools/added.py`.
- The lint checks ISO dates, nothing before the album's `added`, nothing in the future, and that `updated` matches the log.

## 10. Fan-made cards

Mark `fan_made: true` only on evidence or the owner's confirmation (typical signs: no collector number, copyright typos, proxies of
digital-only card art). Record the creator in `fan_source` (`creator_name`, `creator_pages` URLs, `match_confidence`); a catalogue
image of the same card may serve as reference. Prices stay null; a listing price goes in `price_notes` only. Fan-made cards are
excluded from decks, legality, duplicates and Pokémon lines, and grouped separately on the language pages.

## 11. Names and translations

Non-English cards are shown as "English name — printed name". English cards carry the same structure (`official: true`, shown as "Card text"): `python3 tools/english_text.py` fills it from the English print by `tcgdex_id`. Every real card needs a `translation` (the lint reports
missing ones): `python3 tools/translate_cards.py prepare <dir> [--batch 60]` writes batches (with TCGdex Japanese text where available),
a translator returns `{"key": "album1:3:6", "name_en", "attacks", "abilities", "effect_en", "flavor_en", "official", "basis", "note"}`
records, and `translate_cards.py apply <results.json>` merges them. `tools/official_english.py` proposes official English wording
from a strictly matching English print (`--dry-run`, `--list-review <dir>`, `--accept <result.json>`); the printed card always wins,
so run it deliberately and review its candidates.

## 12. Sync-service duplicates

File-sync services create conflict copies such as `page_5 2.json` or `photo 3.jpg`. The builds ignore such page files and the lint
reports them. `python3 tools/clean_icloud_dupes.py` lists them (dry run); `--delete` removes a copy only if its original exists
beside it and the copy is not newer. Originals folders are never touched; newer copies and folder copies are reported for a human.
Rebuild afterwards.

## 13. Gotchas

- **sips crop offsets are Y before X**: `sips --cropOffset <Y> <X> --cropToHeightWidth <h> <w> in.jpg --out out.jpg`, and an offset
  of `0 0` centres the crop: use 1 instead.
- **sips ignores EXIF orientation** when cropping while viewers honour it: always crop the upright conversion from `heic_to_upright_jpg`
  (`tools/heic_to_upright_jpg in.HEIC source/work/albumN/converted/pN.jpg`), never the original.
- **Mixed photo sizes** within one album: read each photo's size (`sips -g pixelWidth -g pixelHeight`) before scaling crop
  coordinates from a downscaled viewing copy (`sips -Z 2000 orig --out small.jpg`).
- **Sideways pages**: rotate the crops upright (`sips -r 270 crop.jpg` = 90° counter-clockwise; check the direction) and note it in `layout_notes`.
- **Python 3.9**: no backslashes or reused quote characters inside f-string expressions, no `match` statements, no `X | None`
  annotations evaluated at runtime. Standard library only; ImageMagick and PIL are not assumed.
- New build scripts must write outputs with `fileutil.write_if_changed` (lint rule; mark a deliberate exception `# lint: allow-write`).
  `python3 tools/lint_data.py --check-builds` runs the builds twice and requires the second run to write 0 files.
- Generated HTML links only to HTML; a `.md` link is allowed only when its text says "markdown".
- QA sheets catch wrong references and misplaced crops: do not skip them.

## Naming albums
The album title goes in `source/albums/albumN/album.json` (and in `--title` when scaffolding with `new_album.py`). Choose it in this order:
1. **The cover has a name, title or artwork:** use that (for example a binder labelled "Art Gallery", or one showing a character: name it after the character plus the kind of album).
2. **The cover has no identifying marks** (typically a transparent clear album, so the first page is what shows from outside): name the album after the Pokémon on the first page (normally slot 1, without "Mega"/"ex") plus the kind of album, for example "Charizard X's Clear Album".
3. **Neither works** (blank cover and an unremarkable first page), or the owner has said what to call it: use the owner's name, and ask if there is none. A placeholder such as "Clear Album 4" is fine until then; renaming later only means editing `album.json`.

Titles are for people; the album id (`albumN`) never changes.
