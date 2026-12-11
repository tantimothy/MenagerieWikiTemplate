#!/usr/bin/env python3
"""Trainer characters: which Trainer-card character (Wally, Lillie, Team Rocket...) a card belongs to.

A card has a character when it is a Supporter ("Wally's Training (Supporter)", "Raihan (Supporter)") or a Trainer's Pokémon whose
name starts with the character ("Lillie's Clefairy ex", "Team Rocket's Mewtwo ex"). Items, Tools, Stadiums and Energy have none.
Reference data: source/trainers.json  {"aliases": {name or card title: canonical character}, "notself": [titles that are not a person], "info": {character: {native, background, source}}}.
`character_of(c, reg)` -> canonical name or None; the exporter writes it as `trainer` on each card, the wiki builds trainers/ from it.
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
import classify as CL


def load():
    try:
        return json.load(open(paths.ref_file("trainers.json", ROOT)))
    except (OSError, ValueError):
        return {}


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")[:60] or "trainer"


def _title(c):
    """The card title without the kind in brackets and without a trailing "supporter: native" tail."""
    s = re.sub(r"\s*\(.*$", "", str(c.get("subject") or "")).strip()
    return re.sub(r"\s+supporter:.*$", "", s, flags=re.I).strip()


def character_of(c, reg=None):
    reg = load() if reg is None else reg
    al = reg.get("aliases") or {}
    kind = CL.trainer_kind(c)
    mech = CL.mechanics_of(c)
    t = _title(c)
    if kind == "supporter":
        if t in (reg.get("notself") or []):
            return None
        if t in al:
            return al[t]
        m = re.match(r"^(.+?)'s\s+\S", t)
        name = m.group(1).strip() if m else t
        return al.get(name, name)
    if "trainers-pokemon" in mech:
        m = re.match(r"^(.+?)'s\s+\S", CL._name(c))
        if m:
            return al.get(m.group(1).strip(), m.group(1).strip())
    return None
