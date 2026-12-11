"""Classify cards by rarity, finish and card mechanic, with plain-language explanations.

The inventory keeps the recorded free text (`finish_rarity`, `subject`). This module turns it into a small set of groups used
by the rarity/ and mechanics/ pages (tools/build_browse.py). Classification is rule based and deterministic; cards that no rule
recognises land in an explicit "Unclassified" group so they can be reviewed, never silently dropped.
"""
import re
import species
import tera

# --------------------------------------------------------------------------------------------- rarity
RARITY = {  # key -> (title, tier, explanation)
    "special-art-rare": ("Special Art Rare (SAR) / Special Illustration Rare", "Showpieces",
        "The top full-art rarity of the Scarlet & Violet era. The artwork runs beyond the frame and often shows the Pokémon with a Trainer or its habitat, "
        "on a textured foil. Printed as SAR in Japan and Special Illustration Rare (two gold stars) in English. Usually the most valuable cards of a set."),
    "art-rare": ("Art Rare (AR) / Illustration Rare", "Showpieces",
        "A full-art illustration card with a textured finish and one gold star in English (Illustration Rare), AR in Japanese sets. The art, not the Pokémon's power, is the point: "
        "many show a Pokémon in a scene. Common Pokémon can have Art Rares, so they are often affordable."),
    "character-rare": ("Character Rare (CHR / CSR)", "Showpieces",
        "Sword & Shield era full-art cards that show a Pokémon together with its Trainer (or a Trainer on its own). Character Super Rare (CSR) is the rainbow-foil version."),
    "shiny": ("Shiny (S / SSR / Shiny Vault)", "Showpieces",
        "Cards showing a Pokémon in its alternate 'shiny' colours: Shiny Rare (S) in the Shining Fates style sets, Shiny Super Rare (SSR) for shiny ex/V in Japan, and the 'Shiny Vault' subset."),
    "trainer-gallery": ("Trainer Gallery (TG)", "Showpieces",
        "A Sword & Shield era subset (numbered TG01–TG30) of full-art cards showing Pokémon with their Trainers, printed on holo cards inside the main set."),
    "radiant-rare": ("Radiant Rare (K)", "Showpieces",
        "Sword & Shield era Radiant Pokémon cards (see the Radiant mechanic): a special rare with a glittery frame; you can only run one in a deck."),
    "amazing-rare": ("Amazing Rare (A)", "Showpieces", "Vivid Voltage era rare with a rainbow-streaked border; a short-lived Sword & Shield rarity."),
    "hyper-rare": ("Hyper / Secret / Rainbow Rare", "Showpieces",
        "The highest regular rarity: gold or rainbow foil cards numbered beyond the set's official size (for example 200/190). Rare to pull."),
    "ultra-rare": ("Ultra Rare (UR / full art)", "Showpieces",
        "Full-art (illustration covers the whole card) ex, V, GX cards and full-art Trainers; in English two silver stars in Scarlet & Violet. Not the same as Japanese 'UR', which is a gold hyper rare."),
    "super-rare": ("Super Rare (SR)", "Showpieces",
        "Japanese Super Rare: full-art ex/V Pokémon and full-art Trainer/Supporter/Stadium cards with textured foil. In our collection many are full-art Item, Tool and Supporter cards from the Mega era."),
    "triple-rare": ("Triple Rare (RRR)", "Standard rarities",
        "Japanese Sword & Shield era rarity for VMAX and VSTAR cards (three R); in English they are printed as Rare Holo VMAX / VSTAR."),
    "double-rare": ("Double Rare (RR) / Rare Holo V", "Standard rarities",
        "Rarity for Pokémon V (Sword & Shield) and Pokémon ex (Scarlet & Violet): two stars in English Scarlet & Violet, RR in Japan, 'Rare Holo V' in older English sets. Always a rule-box Pokémon."),
    "rare": ("Rare / Rare Holo (R)", "Standard rarities",
        "The ordinary rare: one star in English Scarlet & Violet (R in Japan). Often has a holographic art window ('Rare Holo'), but Pokémon without a rule box."),
    "uncommon": ("Uncommon (U)", "Standard rarities", "The middle rarity, marked with a diamond (◆). Includes most Trainer cards and many evolved Pokémon."),
    "common": ("Common (C)", "Standard rarities", "The base rarity, marked with a circle (●); most cards in a booster pack. Value is usually a few cents unless the art is special."),
    "mega-attack-rare": ("Mega Attack Rare (MA)", "Showpieces",
        "A Mega Evolution series full-art rarity (marked MA) where the Mega Pokémon's attack fills the card artwork."),
    "classic-collection": ("30th Celebration / Classic Collection reprints", "Other",
        "Reprints of classic cards released for the Pokémon TCG's 30th anniversary, with a gold-sparkle foil and the anniversary mark. Often no rarity symbol."),
    "deck-card": ("Deck / starter card (no rarity)", "Other",
        "Cards from pre-built Start Decks, Battle Decks and similar products. They often print no rarity symbol and are usually non-holo reprints."),
    "promo": ("Promo", "Other", "Cards from promotions, events or magazines, not from booster packs. They carry a promo number instead of a set number."),
    "no-symbol": ("No rarity symbol / unclear", "Other", "The rarity symbol could not be read in the photo (sleeve glare or a card without a printed symbol)."),
    "unclassified": ("Unclassified", "Other", "The recorded rarity text did not match any rule; listed here so it can be reviewed."),
}
RARITY_ORDER = list(RARITY)

FINISH = {
    "full-art-foil": ("Full-art / textured foil", "The whole card is foil with a raised texture (Art Rare, Special Art Rare, Super/Ultra Rare, Character Rare, Shiny). Tilt the card and the artwork shimmers and feels ridged."),
    "holo": ("Holo (foil art window)", "Only the picture area is holographic; the card body is flat. The classic 'holo rare'."),
    "reverse-holo": ("Reverse holo", "The card body and frame are foil but the picture is flat — the opposite of a holo. Modern sets print a reverse holo of most commons and uncommons."),
    "pokeball": ("Poké Ball pattern", "A reverse holo whose foil carries a repeating Poké Ball pattern (English Scarlet & Violet: Pokémon 151, Prismatic Evolutions and later 'Poké Ball' reverse holos). Rarer than a standard reverse holo."),
    "masterball": ("Master Ball pattern", "A reverse holo with a repeating Master Ball pattern; the rarest reverse-holo variant and normally worth the most. Japanese sets use it for 'Master Ball mirror' cards."),
    "mirror": ("Mirror (Japanese reverse holo)", "Japanese 'ミラー仕様' cards: the Japanese equivalent of a reverse holo (foil on the frame, flat art), often with a Poké Ball or Master Ball pattern."),
    "non-holo": ("Non-holo (plain)", "No foil at all: the standard printing of commons, uncommons and many rares."),
    "undetermined": ("Undetermined (sleeve / glare)", "The card sits in a sleeve whose glare hides the finish, so it could be plain or a reverse holo. Check the physical card."),
}
FINISH_ORDER = list(FINISH)

TEXTURED = {"special-art-rare", "art-rare", "character-rare", "shiny", "super-rare", "ultra-rare", "hyper-rare", "amazing-rare", "radiant-rare"}


def _f(c):
    return str(c.get("finish_rarity") or "").lower()


def rarity_of(c):
    f = _f(c)
    if re.search(r"special art rare|special illustration|\bsar\b", f):
        return "special-art-rare"
    if re.search(r"art rare|illustration rare|\(ar\)|\bar\b|\bar \(", f):
        return "art-rare"
    if re.search(r"character rare|\bchr\b|\bcsr\b|character super", f):
        return "character-rare"
    if re.search(r"shiny|\bssr\b", f):
        return "shiny"
    if "trainer gallery" in f:
        return "trainer-gallery"
    if "radiant" in f:
        return "radiant-rare"
    if "amazing" in f:
        return "amazing-rare"
    if re.search(r"hyper|secret|rainbow|\bhr\b", f):
        return "hyper-rare"
    if "mega attack rare" in f or re.search(r"\bma\b \(mega", f) or f.startswith("ma ("):
        return "mega-attack-rare"
    if re.search(r"super rare|\bsr\b|\(sr\)", f):
        return "super-rare"
    if re.search(r"ultra rare|\bur\b|two-star|full[- ]art", f) and "super" not in f:
        return "ultra-rare"
    if re.search(r"triple rare|\brrr\b", f):
        return "triple-rare"
    if re.search(r"double rare|\(rr\)|\brr\b|holo rare v", f):
        return "double-rare"
    if re.search(r"start deck|starter|battle master deck|deck card|\btd\b|no rarity symbol \(starter|deck\)|\(td", f):
        return "deck-card"
    if "promo" in f:
        return "promo"
    if re.search(r"uncommon|\(u\)|diamond|◆", f):
        return "uncommon"
    if re.search(r"common|\(c\)|circle|●", f):
        return "common"
    if re.search(r"\brare\b|\(r\)|\(star\)|\bstar\b", f):
        return "rare"
    if re.search(r"classic collection|30th celebration|30th c", f):
        return "classic-collection"
    if re.search(r"non-holo|no rarity|not legible|sleeve|holo|reverse|mirror|foil|pattern|energy", f):
        return "no-symbol"
    return "unclassified"


def finish_of(c):
    f = _f(c)
    r = rarity_of(c)
    uncertain = re.search(r"not determinable|cannot|can't|unclear|possibly|hides whether|undetermined|vs reverse|normal vs|not visible|through sleeve|sleeve hides|exact variant", f)
    plain = re.search(r"no poké ball|no poke ball|no pok|non-reverse|without|regular, non-mirror|non-holo|\(non-holo", f)
    if "master ball" in f and not plain:
        return "masterball"
    if re.search(r"poké ball|poke ball", f) and not plain:
        return "pokeball"
    if "mirror" in f or "ミラー" in f:
        return "mirror"
    if "reverse" in f and not plain and not uncertain:
        return "reverse-holo"
    if r in TEXTURED:
        return "full-art-foil"
    if uncertain:
        return "undetermined"
    if "holo" in f and "non-holo" not in f:
        return "holo"
    if re.search(r"non-holo|normal|plain|no rarity|no foil|starter|deck", f):
        return "non-holo"
    if r in ("common", "uncommon", "deck-card", "promo", "no-symbol"):
        return "non-holo"
    return "undetermined" if r in ("rare", "double-rare", "triple-rare") and "holo" not in f else ("holo" if r in ("rare", "double-rare", "triple-rare") else "undetermined")


# --------------------------------------------------------------------------------------------- mechanics
MECH = {  # key -> (title, section, explanation)
    "mega-ex": ("Mega Evolution ex", "Rule-box Pokémon",
        "Introduced with the Mega Evolution series (2025). A Mega Evolution Pokémon ex evolves from its un-Mega ex form. It is very strong but, like all rule-box cards, "
        "gives up extra Prize cards: your opponent takes 3 when it is Knocked Out. Recognise it by 'Mega' at the start of the name and 'ex' at the end."),
    "ex": ("Pokémon ex (Scarlet & Violet and later)", "Rule-box Pokémon",
        "The modern ex (lowercase 'ex', 2023 onwards): bigger HP and stronger attacks than ordinary Pokémon, with the 'Pokémon ex rule': when it is Knocked Out your opponent takes 2 Prize cards instead of 1. "
        "Terastal ex are a variant with a Tera type. Do not confuse with the older uppercase Pokémon-EX."),
    "ex-old": ("Pokémon-EX (XY / Black & White era)", "Rule-box Pokémon",
        "The earlier EX (uppercase, 2012–2016) with the same 'gives 2 Prize cards when Knocked Out' rule. Mega Pokémon-EX (marked M) had to end your turn when they evolved."),
    "gx": ("Pokémon-GX", "Rule-box Pokémon",
        "Sun & Moon era (2017–2019). Gives 2 Prize cards when Knocked Out, and has a once-per-game GX attack. TAG TEAM-GX cards (two Pokémon on one card) give 3 Prize cards."),
    "v": ("Pokémon V", "Rule-box Pokémon",
        "Sword & Shield era (2019–2022). A Basic Pokémon V is powerful but gives 2 Prize cards when Knocked Out. V cards evolve into VMAX (Dynamax) or VSTAR."),
    "vmax": ("Pokémon VMAX", "Rule-box Pokémon",
        "Evolves from a Pokémon V (Dynamax or Gigantamax form). Huge HP and damage, but gives 3 Prize cards when Knocked Out."),
    "vstar": ("Pokémon VSTAR", "Rule-box Pokémon",
        "Evolves from a Pokémon V. Gives 2 Prize cards when Knocked Out and has a VSTAR Power you can use once per game."),
    "break-lvx": ("BREAK, LV.X and older rule boxes", "Rule-box Pokémon",
        "Older evolution-style mechanics: LV.X (2000s) levels up a Pokémon in place, and BREAK (2015–2016) evolves a Pokémon beyond its Stage with a sideways-printed card."),
    "prism-star": ("Prism Star (◇)", "Name tags",
        "Prism Star cards (Sun & Moon era) are Pokémon or Trainer cards marked with a ◇ after the name. Introduced in Ultra Prism (English, Feb 2, 2018; Japanese Ultra Sun and Ultra Moon, Dec 8, 2017) and last seen in Team Up (English, Feb 1, 2019; Japanese Tag Bolt, Dec 7, 2018) — 25 cards across 6 English sets. The Prism Star rule: you can have only 1 card with the same name that has the ◇ mark in your deck (ordinary cards allow 4), "
        "and if a Prism Star card would go to the discard pile, put it in the Lost Zone instead, so it is gone for the rest of the game. A Prism Star Pokémon is an ordinary 1-Prize Pokémon — it carries no Rule Box (unlike ex, V, VMAX, VSTAR and GX); "
        "the card has a '(Prism Star) Rule' text box and a prism-shaped graphic over its text. Several Trainer cards are Prism Stars too: Supporters (Cyrus, Lysandre, Lance, Lusamine), Stadiums (Heat Factory, Life Forest, Thunder Mountain, Black Market, Wondrous Labyrinth) and Energy (Super Boost Energy, Beast Energy). "
        "Sources: Bulbapedia, Serebii's Prism Star index, the rules text printed on the cards."),
    "tera": ("Tera (Terastal Pokémon ex)", "Name tags",
        "Terastal Pokémon ex, introduced with Scarlet & Violet (March 2023). A Tera card is always a Pokémon ex and prints a 'Tera' banner under its name, with the rule: 'As long as this Pokémon is on your Bench, "
        "prevent all damage done to this Pokémon by attacks (both yours and your opponent's).' So a Tera Pokémon ex can be left on the Bench without being hit by attacks, but it is an ordinary ex otherwise: "
        "it gives up 2 Prize cards when Knocked Out. The art usually shows the Pokémon in its crystal-covered Tera form. The Tera ex of one Pokémon can sit next to a plain ex of the same Pokémon, so the tag "
        "belongs to the print, not the Pokémon. The list of Tera cards comes from the Pokémon TCG API (source/tera_cards.json, tools/fetch_tera.py); Japanese, Korean and Chinese prints count when "
        "they match a listed card's Pokédex number, HP and attacks. Sources: pokemontcg.io, PkmnCards, the rules text printed on the cards."),
    "radiant": ("Radiant Pokémon", "Name tags",
        "Radiant Pokémon (Sword & Shield era, from 2022) are a sub-group of Shiny Pokémon: rare, specially marked versions printed with a glittery, patterned foil. Each is a Basic Pokémon with a powerful effect. "
        "Unlike V or ex it gives only 1 Prize card, but a deck may hold only one Radiant Pokémon in total, whatever its name; 'Radiant' is part of the card's name, so it does not count against the usual four copies of the ordinary card. "
        "Printed as Radiant Rare (K); Radiant Charizard (Pokémon GO) is the best known. Sources: Bulbapedia, Dexerto."),
    "trainers-pokemon": ("Trainer's Pokémon (N's, Lillie's, Team Rocket's…)", "Name tags",
        "Pokémon whose card name starts with a Trainer, such as N's Zoroark or Lillie's Clefairy ex. Some Supporters and Items only help Pokémon of one Trainer, so these tags matter for building a themed deck."),
    "regional": ("Regional forms (Alolan, Galarian, Hisuian, Paldean)", "Name tags",
        "The same species in a regional form with its own type and evolutions. It has no special rule; the name tells you which form."),
    "paradox": ("Paradox Pokémon (Ancient / Future)", "Name tags",
        "Scarlet & Violet's Paradox Pokémon: twenty-two species that are ancient (past) or future versions of present-day Pokémon. Printed Ancient and Future tags appeared with Paradox Rift (English, November 2023; Ancient Roar and Future Flash in Japan); "
        "earlier printings, such as the base Scarlet & Violet set and Shiny Treasure ex, carry no tag, so you recognise them by name (see the Ancient and Future pages) and by the Pokémon they match. "
        "Some Trainer cards (Professor Sada's Vitality for Ancient, Professor Turo's Scenario for Future) care about the tags. Sources: Bulbapedia (Ancient (TCG), Paradox)."),
    "ancient": ("Ancient Paradox Pokémon", "Name tags",
        "The Paradox Pokémon with an Ancient tag: Great Tusk, Scream Tail, Brute Bonnet, Flutter Mane, Slither Wing, Sandy Shocks, Roaring Moon, Walking Wake, Gouging Fire and Raging Bolt (and Koraidon: the Koraidon ex cards checked print no tag). "
        "Only cards from Paradox Rift on print the word Ancient; for the others the page derives it: a Paradox Pokémon (species category \"Paradox Pokémon\") that is not an Iron Pokémon is Ancient."),
    "future": ("Future Paradox Pokémon", "Name tags",
        "The Paradox Pokémon with a Future tag, the ten 'Iron' Pokémon: Iron Treads, Iron Bundle, Iron Hands, Iron Jugulis, Iron Moth, Iron Thorns, Iron Valiant, Iron Leaves, Iron Boulder and Iron Crown (and Miraidon: the Miraidon cards checked print no tag). "
        "Only cards from Paradox Rift on print the word Future; for the others the page derives it: an Iron Paradox Pokémon (and Miraidon) is Future."),
    "delta-dark": ("δ Delta Species, Dark and Light Pokémon", "Name tags",
        "Older name tags: δ Delta Species (EX era, a Pokémon with a different type), and Dark / Light Pokémon (Team Rocket and Neo sets), whose names have a Dark or Light prefix."),
    "regular": ("Regular Pokémon (no rule box)", "Ordinary Pokémon",
        "Basic, Stage 1 and Stage 2 Pokémon without an ex, V, VMAX, GX, Prism Star or similar rule box. They give 1 Prize card when Knocked Out. The bulk of any collection."),
    "supporter": ("Supporter", "Trainer cards", "A Trainer card you may play only once per turn; the strong, character-themed effects (draw cards, search, switch). Printed with the Supporter label."),
    "item": ("Item", "Trainer cards", "A Trainer card you may play any number of times per turn (Ultra Ball, Rare Candy, Switch)."),
    "tool": ("Pokémon Tool", "Trainer cards", "A Trainer card you attach to a Pokémon (one Tool per Pokémon) to give it a continuing effect."),
    "stadium": ("Stadium", "Trainer cards", "A Trainer card placed in the middle of the field that affects both players until another Stadium replaces it (only one in play)."),
    "energy": ("Energy", "Trainer cards", "Basic Energy and Special Energy cards that pay for attacks."),
    "trainer-other": ("Other Trainer / unclassified", "Trainer cards", "Trainer cards whose kind is not recorded."),
}
MECH_ORDER = list(MECH)
ANCIENT = {"koraidon", "great tusk", "scream tail", "brute bonnet", "flutter mane", "slither wing", "sandy shocks", "roaring moon", "walking wake", "gouging fire", "raging bolt"}
FUTURE = {"miraidon", "iron treads", "iron bundle", "iron hands", "iron jugulis", "iron moth", "iron thorns", "iron valiant", "iron leaves", "iron boulder", "iron crown"}
PARADOX = ANCIENT | FUTURE


def _name(c):
    return re.sub(r"\s*[(#\[].*$", "", str(c.get("subject") or "")).strip()


def trainer_kind(c):
    t = " ".join(re.findall(r"\(([^)]*)\)", str(c.get("subject") or ""))).lower()
    for k, key in (("supporter", "supporter"), ("item", "item"), ("tool", "tool"), ("stadium", "stadium"), ("energy", "energy")):
        if k in t:
            return key
    return None


def mechanics_of(c):
    """List of mechanic keys for a card (a card may carry several: e.g. a Trainer's Pokémon ex)."""
    n = _name(c)
    low = n.lower()
    is_pokemon = bool(re.search(r"\(#\d+\)", str(c.get("subject") or ""))) or bool(c.get("hp_value"))
    if not is_pokemon:
        return [trainer_kind(c) or "trainer-other"]
    out = []
    if re.match(r"^mega\b.*\bex$", low) or re.match(r"^m .*\bex$", low) and "mega" in str(c.get("series") or "").lower():
        out.append("mega-ex")
    elif re.search(r"\bvmax$", low):
        out.append("vmax")
    elif re.search(r"\bvstar$", low):
        out.append("vstar")
    elif re.search(r"\bgx$", low):
        out.append("gx")
    elif re.search(r"\bv$", low) and n.endswith("V"):
        out.append("v")
    elif n.endswith(" ex"):
        out.append("ex")
    elif re.search(r"[- ]EX$", n):  # "White Kyurem-EX", "M Gardevoir-EX", "Mewtwo EX"
        out.append("ex-old")
    elif re.search(r"\b(break|lv\.x)$", low):
        out.append("break-lvx")
    if "prism star" in str(c.get("subject") or "").lower() or "◇" in str(c.get("subject") or "") or "◇" in str(c.get("card_name_printed") or ""):
        out.append("prism-star")
    if tera.is_tera(c):
        out.append("tera")
    if low.startswith("radiant ") or re.search(r"\bradiant\b", str(c.get("subject") or ""), re.I) or re.match(r"^radiant rare", str(c.get("finish_rarity") or ""), re.I):
        out.append("radiant")  # also "Charjabug (#737) - Radiant Charjabug" and any card printed as a Radiant Rare
    if re.match(r"^(dark|light) ", low) or "δ" in n:
        out.append("delta-dark")
    if re.match(r"^(alolan|galarian|hisuian|paldean) ", low):
        out.append("regional")
    base = re.sub(r"^(mega|radiant|dark|light|alolan|galarian|hisuian|paldean) ", "", low)
    base = re.sub(r"^[a-z.&' ]+'s ", "", base) if re.match(r"^[a-z][a-z.&' ]*'s ", base) else base
    base = re.sub(r"\s+(ex|v|vmax|vstar|gx)$", "", base)
    _sp = species.card_line(c)
    if (_sp and _sp["category_en"] == "Paradox Pokémon") or base in PARADOX:
        # Paradox = the species category "Paradox Pokémon" (PokeAPI). Iron ... = Future, anything else = Ancient; Miraidon is the one
        # non-Iron Future species. A tag printed on the card (Paradox Rift onward) agrees with this for every card checked.
        out.append("paradox")
        out.append(c["paradox_tag"] if c.get("paradox_tag") in ("ancient", "future")  # the tag printed on the card always wins
                   else "future" if (base.startswith("iron ") or base == "miraidon") else "ancient")
    if re.match(r"^[a-z][a-z.&' ]*'s [a-z]", low) and not re.match(r"^(mega|radiant|dark|light) ", low):
        out.append("trainers-pokemon")
    if not [m for m in out if m in ("mega-ex", "ex", "ex-old", "gx", "v", "vmax", "vstar", "break-lvx", "radiant", "prism-star")]:
        out.append("regular")
    return out
