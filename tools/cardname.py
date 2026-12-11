"""How a card is named in reports and notes.

English cards: the English name as recorded in `subject` ("Charjabug (#0737)").
Non-English cards: BOTH the English name and the name printed on the card ("Charjabug (#0737) — デンヂムシ").
"""
import re


def _non_english(c):
    lang = str(c.get("language") or "")
    return bool(lang) and not lang.startswith("English")


def label(c):
    """English subject (with dex number) plus the printed name for non-English cards."""
    subj = str(c.get("subject") or "").strip()
    printed = str(c.get("card_name_printed") or "").strip()
    if _non_english(c) and printed and printed.lower() not in subj.lower():
        return f"{subj} — {printed}"
    return subj


def plain(c):
    """Like label() without the dex number: 'Charjabug (デンヂムシ)'."""
    en = re.sub(r"\s*[(#\[].*$", "", str(c.get("subject") or "")).strip()
    printed = str(c.get("card_name_printed") or "").strip()
    if _non_english(c) and printed and printed.lower() != en.lower():
        return f"{en} ({printed})"
    return en
