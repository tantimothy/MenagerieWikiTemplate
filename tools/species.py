"""Species line printed under the card art ("Balloon Pokémon  HT 1'8"  WT 12.1 lbs"): category, height and weight of the Pokémon.

  import species; species.card_line(card)  -> dict or None

Data: source/pokemon_species.json (tools/fetch_species.py, from PokeAPI) plus source/pokemon_species_overrides.json (hand-checked forms and
Japanese categories). The category is a translated name per language, so a card shows the one in its own language (cards in a language the
data lacks show English). Height and weight belong to the Pokémon, not the print. Regional forms use the form's own height and weight.
Mega and other special forms return None (their own values are not checked), as do cards without a Pokédex number.
"""
import json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LANG = {"English": "en", "Japanese": "ja", "Korean": "ko", "Simplified Chinese": "zh-Hans", "Traditional Chinese": "zh-Hant"}
FORM_KEY = {"Alolan": "alola", "Galarian": "galar", "Hisuian": "hisui", "Paldean": "paldea"}
OTHER_FORM = re.compile(r"^(Mega|Primal|Crowned|Gigantamax)\s")
_CACHE = {}


def _load(root=ROOT):
    if root not in _CACHE:
        def rd(n):
            try:
                return json.load(open(os.path.join(root, "source", n), encoding="utf-8"))
            except (OSError, ValueError):
                return {}
        _CACHE[root] = (rd("pokemon_species.json"), rd("pokemon_species_overrides.json"))
    return _CACHE[root]


def lang_key(language):
    return LANG.get(re.sub(r"\s*[(\[].*$", "", str(language or "")).strip(), "en")


def imperial(h_m, w_kg):
    inch = round(h_m / 0.0254)
    return "%d'%d\"" % (inch // 12, inch % 12), "%.1f lbs" % (w_kg * 2.20462)


CAT_PAGE = "pokemon/by-category"


def cat_anchor(cat):
    """Heading anchor of a category in pokemon/by-category.md (percent-encoded like the generation anchors)."""
    import urllib.parse
    return urllib.parse.quote(cat, safe="")


def cat_id(cat):
    """id of a category's block in pokemon/by-category.html."""
    return "cat-" + re.sub(r"[^a-z0-9]+", "-", cat.lower().replace("é", "e")).strip("-")


def cat_link(shown, cat_en, fmt, up):
    """`shown` as a link to the category's entry on the by-category page: fmt 'md' (up = path prefix to the project root) or 'html'; plain text when cat_en is missing."""
    if not cat_en or not fmt:
        return shown
    if fmt == "html":
        import html as _h
        return f'<a href="{up}{CAT_PAGE.split("/")[-1]}.html#{cat_id(cat_en)}">{_h.escape(shown)}</a>'
    return f"[{shown}]({up}{CAT_PAGE}.md#{cat_anchor(cat_en)})"


def card_line(c, root=ROOT):
    """{'category', 'category_en', 'height_m', 'weight_kg', 'height_ft', 'weight_lb', 'dex', 'form', 'form_checked', 'lang'} or None."""
    sp, ov = _load(root)
    subj = str(c.get("subject") or "")
    m = re.search(r"#0*(\d+)", subj)
    if not m or OTHER_FORM.match(subj) or c.get("fan_made"):
        return None
    dex = "%04d" % int(m.group(1))
    rec = sp.get(dex)
    if not rec:
        return None
    lk = lang_key(c.get("language"))
    g = dict(rec["genus"])
    if dex in ov.get("genus_ja", {}):
        g.setdefault("ja", ov["genus_ja"][dex]["genus"])
    h, w = rec.get("height_m"), rec.get("weight_kg")
    fm = re.match(r"(Alolan|Galarian|Hisuian|Paldean)\s", subj)
    form, checked = None, False
    if fm:
        form = fm.group(1)
        fk = FORM_KEY[form]
        br = re.search(r"\(([^)#]+)\)", subj)
        forms = rec.get("forms") or {}
        key = next((k for k in ([fk + "-" + re.sub(r"\W+", "-", br.group(1).strip().lower())] if br else []) + [fk] if k in forms), None)
        if key:
            h, w = forms[key]["height_m"], forms[key]["weight_kg"]
        o = ov.get("forms", {}).get("%s:%s" % (dex, form))
        if o:
            g.update(o["genus"])
            checked = True
    cat = g.get(lk) or g.get("en")
    if not cat or h is None:
        return None
    ft, lb = imperial(h, w)
    return dict(category=cat, category_en=g.get("en"), height_m=h, weight_kg=w, height_ft=ft, weight_lb=lb, dex=dex, form=form, form_checked=checked,
                lang=lk if g.get(lk) else "en")


def text(c, root=ROOT, fmt=None, up=""):
    """One-line description for a card note, or None."""
    d = card_line(c, root)
    if not d:
        return None
    s = cat_link(d["category"], d["category_en"], fmt, up) + (f" ({cat_link(d['category_en'], d['category_en'], fmt, up)})" if d["lang"] != "en" and d["category_en"] else "")
    s += f" · {d['height_m']:.1f} m ({d['height_ft']}) · {d['weight_kg']:.1f} kg ({d['weight_lb']})"
    if d["form"] and not d["form_checked"]:
        s += f" — {d['form']} form: size from PokeAPI; category not checked against the form's card"
    return s


def line_text(cards, root=ROOT, fmt=None, up=""):
    """For a Pokédex entry's owned cards: 'Balloon Pokémon (English), ふうせんポケモン (Japanese) · 0.5 m (1'8") · 5.5 kg (12.1 lbs)'.
    One entry per distinct form; categories listed for each language owned. None if no card has data."""
    out = {}
    for c in cards:
        d = card_line(c, root)
        if not d:
            continue
        e = out.setdefault(d["form"], dict(d, cats={}))
        e["cats"].setdefault(d["lang"], d["category"])
    parts = []
    for form, e in out.items():
        names = {"en": "English", "ja": "Japanese", "ko": "Korean", "zh-Hans": "Simplified Chinese", "zh-Hant": "Traditional Chinese"}
        order = sorted(e["cats"].items(), key=lambda kv: (kv[0] != "en", kv[0]))
        cats = ", ".join(f"{cat_link(v, e.get('category_en'), fmt, up)} ({names[k]})" for k, v in order)
        if "en" not in e["cats"] and e.get("category_en"):
            cats = f"{cat_link(e['category_en'], e['category_en'], fmt, up)} (English translation), " + cats
        parts.append((f"{form} form: " if form else "") + f"{cats} · {e['height_m']:.1f} m ({e['height_ft']}) · {e['weight_kg']:.1f} kg ({e['weight_lb']})"
                     + (" — category not checked against the form's card" if form and not e["form_checked"] else ""))
    return parts
