"""Card facts shared by the report builders and the app exporter: language normalisation, format legality class, duplicate groups."""
import re
from collections import defaultdict

NUM = (int, float)


def norm_lang(v):
    v = re.sub(r"\s*\(.*$", "", v or "Unknown").strip()
    return "English" if v.startswith("English") else v


def _num(c):
    m = re.search(r"\d+\s*/\s*\d+", str(c.get("collector_no") or ""))
    return re.sub(r"\s+", "", m.group(0)).lstrip("0") if m else None


def _finish_tags(c):
    f = str(c.get("finish_rarity") or "").lower()
    return frozenset(t for t in ("reverse", "mirror", "poké ball", "poke ball", "master ball", "holo") if t in f and not (t == "holo" and ("non-holo" in f)))


def dup_groups(cards):
    """{(set_group, number, language group): [cards]} for cards owned more than once (same set, number and language)."""
    dup = defaultdict(list)
    for c in cards:
        if _num(c) and c.get("set_group") and c.get("language") and not c.get("fan_made") and c.get("set_group") != "Unofficial / fan-made":
            dup[(c["set_group"], _num(c), norm_lang(c["language"]))].append(c)
    return {k: v for k, v in dup.items() if len(v) > 1}


def dup_kind(v):
    return "same finish" if len({_finish_tags(c) for c in v}) == 1 else "different finishes (variant pair)"
def legal_class(c):
    if c.get("fan_made") or c.get("set_group") == "Unofficial / fan-made":
        return "Fan-made (not a real card)"
    if c.get("legal_standard"):
        return "Standard-legal"
    if c.get("legal_expanded"):
        return "Expanded only"
    # Expanded is the pool of everything printed from Black & White (2011) onward. TCGdex's per-print flags are false/false for many
    # Japanese and Korean prints, which contradicts that pool rule (Japan's Extra Regulation allows them), so a card from 2011 on that
    # is not Standard counts as Expanded whatever TCGdex says (owner decision 2026-11-01).
    yr = c.get("release_year")
    if isinstance(yr, int) and yr >= 2011:
        return "Expanded only"
    if c.get("legal_standard") is False or c.get("legal_expanded") is False or isinstance(yr, int):
        return "Casual only (not legal in Standard/Expanded)"
    return "Unknown (no data for this print)"


