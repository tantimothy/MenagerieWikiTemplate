#!/usr/bin/env python3
"""Clean regulation marks and set symbols for the generated pages (a library; stdlib only).

  regulation/marks/<LETTER>.svg   one drawn mark per regulation letter (D, E, F ... written by build_browse.py via write_svgs)
  sets/symbols/<slug>.png         set symbols fetched by tools/set_symbols.py from TCGdex (the file name is the set page's slug)

Builders call reg_html / reg_md and sym_html / sym_md with `up`, the relative path from the page to the project root ('../', '../../' ...).
A symbol that has not been fetched is simply left out; nothing here touches the network.
"""
import os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REG_DIR = "regulation/marks"
SYM_DIR = "sets/symbols"


def slug(name):
    """Same slug as the set pages (build_sets.safe)."""
    return re.sub(r"[^A-Za-z0-9]+", "-", str(name)).strip("-").lower()[:60] or "x"


def reg_svg(letter):
    """The mark as printed on a card: a letter in a rounded box."""
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24" role="img" aria-label="Regulation mark ' + letter + '">'
            '<title>Regulation mark ' + letter + '</title>'
            '<rect x="1.5" y="1.5" width="21" height="21" rx="4" fill="#ffffff" stroke="#1c1c1e" stroke-width="2"/>'
            '<text x="12" y="17.2" text-anchor="middle" font-family="Helvetica Neue, Arial, sans-serif" font-size="15" font-weight="700" fill="#1c1c1e">'
            + letter + '</text></svg>\n')


def write_svgs(root, letters, write):
    """write(path, text) is fileutil.write_if_changed; returns the set of written paths."""
    out = set()
    for L in letters:
        p = os.path.join(root, REG_DIR, f"{L}.svg")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        write(p, reg_svg(L))
        out.add(os.path.normpath(p))
    return out


def reg_path(letter):
    return f"{REG_DIR}/{letter}.svg" if letter and re.fullmatch(r"[A-Z]", str(letter)) else None


def reg_html(letter, up, size=20):
    p = reg_path(letter)
    return f'<img class="mk" src="{up}{p}" width="{size}" height="{size}" alt="{letter}" title="Regulation mark {letter}">' if p else ""


def reg_md(letter, up, size=20, table=False):
    p = reg_path(letter)
    bar = "\\|" if table else "|"
    return f"![mark {letter}{bar}{size}]({up}{p})" if p else ""


def symbol_path(set_group, root=ROOT):
    if not set_group:
        return None
    p = f"{SYM_DIR}/{slug(set_group)}.png"
    return p if os.path.exists(os.path.join(root, p)) else None


def sym_html(set_group, up, height=20, root=ROOT):
    p = symbol_path(set_group, root)
    return f'<img class="sym" src="{up}{p}" height="{height}" alt="" title="Set symbol">' if p else ""


def sym_md(set_group, up, height=20, root=ROOT, table=False):
    p = symbol_path(set_group, root)
    bar = "\\|" if table else "|"
    return f"![set symbol{bar}{height}]({up}{p})" if p else ""
