---
type: reference
tags: [pokemon-tcg]
---
# Agent prompt skeletons (substitute the target album's folders)

Paths: sources = `source/albums/albumN/originals/`, data = `source/albums/albumN/data/`, thumbnails = `menagerie/images/albumN/` (pN_sS_photo.jpg / pN_sS_ref.jpg; add them with `tools/thumbs.py add`), QA sheets = `source/work/albumN/qa/`. Always give agents ABSOLUTE paths.

Common preamble: photos are one per page (page = photo number, or number−1 when photo 1 is a cover; 3x3 pockets by default, slots row-major). Scratch files go in the session scratchpad. Each agent edits ONLY its own page files. Return a SHORT summary (flagged slots + one-line reasons), never paste JSON.

**Gotcha:** photos in one album can have different pixel sizes; give each agent the actual sizes (or tell it to check) — a wrong crop scale lands on the wrong part of the page. Tip: put the full brief in a file and give each agent only its photo range.

## A. Extract + identify + price (one agent per ~6 photos)
"Inventory photos X–Y. For each of the 9 slots: crop it from the full-res original with sips (Y offset before X; coords = 2.856× the 1500px viewer), save 700px crop and register it with `python3 tools/thumbs.py add <album> <page> <slot> <crop.jpg> --kind photo --source <original>` (-> menagerie/images/<album>/p{PAGE}_s{SLOT}_photo.jpg), read set code / number / name / HP, classify slot_type (card/decorative/card_back/empty/unclear), identify with TCGdex + pokemontcg.io (match set code + number AND artwork), download and visually verify a reference image to a scratch file and register it with `thumbs.py add ... --kind reference` (null + reason if no verified match), price it (state source; EUR×1.08, JPY×0.0066), set confidence + unclear_reason honestly. Write source/albums/<album>/data/page_{PAGE}.json (use tools/pageedit.py) following the schema in README.md."

## B. Resolve unclear / missing (one agent per ~25 slots, give explicit page:[slots] lists)
"For these flagged slots use WebSearch/WebFetch (Bulbapedia, Yuyu-tei, Cardrush, pokemon-card.com, TCGCollector…): confirm ID/set/rarity/finish, find+verify a reference image, find a price, check suspected fan-made 'Pocket' proxies (no number, 'Nintdo' typo) for any official print. Update JSON in place, add resolution_notes, set confidence high only if verified now. Max ~6 searches per slot. Never fabricate."

## C. Release year / set_group / series (one agent)
"For every card slot lacking release_year find the real release date of the set in that language edition; add release_date/year/source. Add series and a normalized set_group (identical string for the same set across pages, region suffix for non-English). Unofficial cards: year null, source 'unofficial / no official print'."

## D. Reference-image QA (3 agents × 15 sheets from qa/)
"Sheets show 6 cards: LEFT my photo, RIGHT reference. Flag only cards where the reference is a different card/variant/language/edition (e.g. SAR vs SR art, 1st Edition stamp vs Unlimited, JP vs KR/CN) or the label disagrees with the photo. Zoom into photos/ and clean/ files when needed. Don't flag glare/tilt. Read-only; reply with only the problems."

## E. Finish/rarity QA (3 agents)
"Judge from the photo whether the recorded finish_rarity (non-holo / holo / reverse / full-art foil) is plausible; stay silent when glare makes it undecidable. Read-only; reply with discrepancies + confidence."

## F. Card of the day (a daily post about one card from the collection)
Fill in the <placeholders>: where the collection lives, who the post goes to and how it is sent.

"Pick one card from the collection to feature today. Read `<collection folder>/collection_inventory.csv`. Pick something with visual interest (a notable illustrator, a special finish, an unusual art style or a theme the owner likes). Choose by date so the same card is not picked twice: use the date as a seed (for example day + month + year, modulo the number of cards) and skip any card already featured (see `cotd` in `menagerie/collection.json`).

Write <number> messages of <length> characters each, never cut off mid-sentence, and send them to <recipient> with <how to send>.
- Message 1 (with the photo from `menagerie/images/<album>/p<page>_s<slot>_photo.jpg`; check the file exists before sending): card name (printed language and English), set and number, HP / type / stage / rarity, attack and ability names with cost and damage, a one-line summary of what they do, Pokémon background (Pokédex number, type, generation, evolution line), set context (release date, theme, regulation mark). Say where the card is kept using the album title and page/slot, never the album id.
- Message 2: the art (composition, mood, what makes it distinctive) and the illustrator (style, career highlights, other notable cards). Do not repeat a fact from message 1.

Rules for the text: write everything in your own words. Do not copy card text (flavor text, attack or ability effects), Pokédex entries or wiki prose; summarise or paraphrase, and quote at most a short phrase with its source. Use the photos from this collection only; do not attach images taken from other sites. Names, numbers and prices are facts and may be stated. Credit sources by name when you rely on them.

Research first: look the card up on public sources (for example the Pokémon TCG API, TCGdex, Bulbapedia). Then put your findings in a note for the project maintainer, labelled so each part can be applied: illustrator background (`source/illustrators.json`), Pokémon background (`source/pokemon_lore.json`), set details (`source/sets_info.json`), card notes (`source/albums/albumN/data/page_N.json`). Do not write to the source files yourself; the maintainer's pipeline applies the note and rebuilds everything."
