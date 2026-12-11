"""Page theme text shared by the report builders and the app exporter."""
import re
from collections import Counter

import illustrators as _ill_mod


def page_theme(p, _REG):
    base = _base_theme(p, _REG)
    vt = p.get("visual_themes")
    return compose(base, vt)  # visual themes: tools/visual_theme_titles.py


def compose(base, vt):
    """Page title: the named visual themes first ("Hard Stare"), then what else the page has in common ("Hard Stare \u2014 Water-type Pokémon").
    A "Mixed: A, B, C" name only lists the page's first cards and says nothing about it, so with a visual theme the title is the theme alone."""
    if not vt:
        return base
    lab = ", ".join(vt)
    return lab if str(base).startswith("Mixed:") else f"{lab} \u2014 {base}"


def _base_theme(p, _REG):
    if p.get("theme"):
        return p["theme"]
    _ill = Counter() if not p.get("_theme_by_illustrator") else Counter(str(x["illustrator"]).strip() for x in p["slots"] if x.get("slot_type") == "card" and x.get("illustrator"))
    _cards = sum(1 for x in p["slots"] if x.get("slot_type") == "card")
    if _ill and _cards >= 3 and _ill.most_common(1)[0][1] >= max(3, 0.6 * _cards):
        return "Illustrator: " + _ill_mod.display(_REG, _ill.most_common(1)[0][0])
    cards = [x for x in p["slots"] if x.get("slot_type") == "card"]
    names = Counter()
    for s in cards:
        if s.get("subject"):
            n = re.sub(r"\s*[(#\[].*$", "", str(s["subject"])).strip()
            n = re.sub(r"^(Radiant|Shining|Dark|Light|Mega|Alolan|Galarian|Hisuian|Paldean|[A-Z][a-z]*'s)\s+", "", n)
            n = re.sub(r"\s+(ex|EX|GX|V|VMAX|VSTAR)$", "", n)
            if n:
                names[n] += 1
    if not names:
        dec_names = Counter(str(x.get("subject") or "decorative item") for x in p["slots"] if x.get("slot_type") == "decorative")
        return ("Decorative: " + dec_names.most_common(1)[0][0]) if dec_names else "No cards"
    top = names.most_common()
    dec = sum(1 for s in p["slots"] if s.get("slot_type") == "decorative")
    suffix = f" (+{dec} decorative)" if dec else ""
    if top[0][1] >= 2:  # a Pokémon / Trainer that repeats: the page is about it
        lead = [n for n, c in top if c >= max(2, top[0][1] // 2)][:3] or [top[0][0]]
        return " / ".join(lead) + " page" + suffix
    if len(names) == 1:
        return top[0][0] + " page" + suffix
    if all(c.get("fan_made") or c.get("set_group") == "Unofficial / fan-made" for c in cards):
        return "Fan-made custom cards" + suffix
    desc = _describe(cards)
    if desc:
        return desc + suffix
    return "Mixed: " + ", ".join(n for n, _ in top[:3]) + suffix


_KINDS = (("supporter", "Supporter"), ("stadium", "Stadium"), ("tool", "Pokémon Tool"), ("item", "Item"), ("energy", "Energy"))


def _kind(s):
    t = re.sub(r"^[^(]*", "", str(s.get("subject") or "")).lower()
    for k, lab in _KINDS:
        if k in t:
            return lab
    return None


def _lead(counter, total, share=0.6):
    if not counter:
        return None
    k, c = counter.most_common(1)[0]
    return k if c >= share * total else None


def _describe(cards):
    """Theme text for a page whose cards share no name: what they have in common (card kind, energy type, finish, language)."""
    n = len(cards)
    if n < 3:
        return None
    kinds = Counter(_kind(c) for c in cards if _kind(c))
    lang = Counter(re.sub(r"\s*\(.*$", "", str(c.get("language") or "")).strip() for c in cards if c.get("language"))
    lang_t = _lead(lang, n, 0.7)
    full = sum(1 for c in cards if re.search(r"\b(SR|SAR|UR|AR|SSR|HR|full[- ]art)\b", str(c.get("finish_rarity") or ""), re.I))
    types = Counter(str(c.get("pokemon_type") or "").title().split()[0] for c in cards if c.get("pokemon_type"))
    k = _lead(kinds, n)
    qual = (", full-art" if full >= 0.6 * n else "") + (f", mostly {lang_t}" if lang_t and lang_t != "English" else "")
    if k:
        return f"{k} cards{qual}".replace("cards, ", "cards (", 1) + (")" if "cards (" in f"{k} cards{qual}".replace("cards, ", "cards (", 1) else "")
    t = _lead(types, n)
    if t and sum(types.values()) >= 0.6 * n:
        return f"{t}-type Pokémon{qual}".replace("Pokémon, ", "Pokémon (", 1) + (")" if "Pokémon (" in f"{t}-type Pokémon{qual}".replace("Pokémon, ", "Pokémon (", 1) else "")
    return None
