#!/usr/bin/env python3
"""Write menagerie/collection.json: the whole collection as ONE JSON file next to its images (the Pocket Menagerie app import folder).

  python3 tools/export_app.py [--package <file.menagerie> [--package-size 420]] [--out <dir>]

The folder  menagerie/  is self-contained and relocatable:
  collection.json              this file (schema "menagerie/1", below)
  images/<album>/pN_sS_photo.jpg, pN_sS_ref.jpg, cover.jpg     primary thumbnails
  images/archive/<album>/...   older / non-primary thumbnails (only part of the data when a card lists them in imageList)
All image paths inside collection.json are relative to the folder that contains it. The wiki pages read the same files.
The app can link the folder in place, or import it (copy). `--package F` additionally writes F, a ZIP of the folder's
collection.json + manifest.json + the referenced images (same relative paths, downsized to 420px long edge; --package-size N to change) for transport;
nothing reads a ZIP in place. The folder itself keeps the full-size thumbnails.
Data in collection.json:
  albums[]      id, title, subtitle, coverPath, added, updated, updates[], pages[] {page, stacks (only pages with stacked pockets: [{slot, cardIds}] = cards hidden behind the visible one), layout ("grid" = rows x cols pockets, "single" = one card on its own, e.g. attached to a cover), rows, cols (grid size, 3x3 unless the page says otherwise, e.g. 2x2 for 4-pocket pages), theme, notes, slots[rows*cols for grid | 1 for single]: cardId | {type, notes}}
  cards[]       one object per card (camelCase; a card stacked behind a pocket's visible card has id album:page:slot#n and stackIndex n): ids, names, set/series/dates, rarity/finish/mechanic keys, Pokémon line/generation/type, illustrator,
                translation, legality, prices, fan-made source, photoPath/refPath, imageList[{path,kind,role,width,height,sharpness,added}],
                legalClass, englishPrint, attackList, added, addedWithAlbum, addedNote
  sets{name:{about,confidence,series,releaseDate,year,codes,languages,cards,slug,symbol,summary,vsPair,pair,side,partnerSide,combines,englishRelease,japaneseRelease / basedOn (optional, added 2026-11-12)}}, cotd[{date,id,text}] (optional, newest first), generationNotes{generation:text} / regionalFormNotes{form:text} / pokemonGroups[{name,about,members[{dex,name,generation,note}]}] (optional, added 2026-11-23) / pairCards[{setA,setB,confidence,faceA,faceB,slots[],slotRarities[],slotArtists[],slotImagesA[],slotImagesB[],cardsA[],cardsB[]}] (optional, added 2026-11-07; slot images 2026-11-08; only pairs with an owned card), connectingArt[{slug,title,artist,rows,cols,summary[],image (optional, added 2026-12-28),imageNote,cards[{pokemon,row,col,cardIds[]}],sources[{name,url}]}] (optional, added 2026-11-04), languages[{key,title,about}], lines[] (members with links; optional lore, added 2026-11-11),
  illustrators{name:native}, illustratorInfo{name:{native,nativeLang,nativeSource,links[],background,gallery}}, trainerInfo{character:{native,background,source}} (cards carry `trainer`), duplicates[], activity[], decks[], glossary
  currency, layout ("folder"), imagesKeyedBy ("path"), imageCount, imagesVersion, contentHash, images{path:{bytes,w,h}} (every referenced image)
Generated file, never hand-edit. Re-run after any inventory change (build_collection.py does).
"""
import datetime, glob, json, os, re, shutil, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
import imagepaths
import hidden as HD  # spoiler details on card artwork
import classify as K
import build_pokemon as BP
import build_decks as BD
import build_sets as BS
import illustrators as ILL
import trainers as TR
import pokemon_lines as PL
from pagetheme import page_theme
from cardname import label as _label, plain as _plain
import cardfacts as CF
import build_languages as BL

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.environ.get("MENAGERIE_OUT") or os.path.join(ROOT, "menagerie")  # the app import folder: collection.json + images/
NUM = (int, float)


def num(v):
    return v if isinstance(v, NUM) else None


def fp(rel):
    """Project-root-relative image path -> path relative to the menagerie/ folder."""
    return rel[len("menagerie/"):] if rel and rel.startswith("menagerie/") else rel


def lang_group(c):
    if c.get("fan_made") or c.get("set_group") == "Unofficial / fan-made":
        return "Fan-made"
    l = str(c.get("language") or "")
    for w in ("English", "Japanese", "Korean", "Thai"):
        if l.startswith(w):
            return w
    return "Chinese" if "Chinese" in l else (l or "Other")


def attack_list(c, atk):
    """Structured attacks: the English translation's attacks when present, else the flattened `attacks` text split at ';'."""
    tr = c.get("translation") if isinstance(c.get("translation"), dict) else None
    if tr and tr.get("attacks"):
        return [{k: v for k, v in dict(name=a.get("name_en") or a.get("name"), printedName=a.get("name"), damage=a.get("damage"), cost=a.get("cost"), effect=a.get("effect_en")).items() if v not in (None, "")} for a in tr["attacks"]]
    return [{"text": t.strip()} for t in str(atk or "").split(";") if t.strip()]


def main():
    out = OUT
    a = sys.argv[1:]
    package = a[a.index("--package") + 1] if "--package" in a else None
    if "--out" in a:
        out = a[a.index("--out") + 1]
    wiki = False  # (legacy flag --wiki is accepted and ignored: the menagerie/ folder is the one and only layout)

    albums_meta = {}
    for aid in paths.album_ids(ROOT):
        try:
            albums_meta[aid] = json.load(open(paths.meta_path(aid, ROOT)))
        except OSError:
            albums_meta[aid] = {}

    # Pokémon lines (also gives each card its line / dex / generation)
    bp = BP.build(ROOT)
    pl = PL.load()
    card_line, card_dex = {}, {}
    lines_out = []
    for l in bp["lines"]:
        lines_out.append(dict(id=l["id"], slug=l["slug"], title=l["title"], generation=l["generation"], firstDex=l["first_dex"],
                              members=[dict(dex=m["dex"], name=m["name"], depth=m["depth"], links={lab.lower().replace("é", "e").replace(" ", ""): url for lab, url in PL.links(m["name"])}) for m in l["members"]]))
        for dex, cs in l["species"].items():
            for c in cs:
                k = paths.card_id(c)
                card_line[k] = l["slug"]
                card_dex[k] = dex
    lore_ = BP.lore_map()  # optional line key (added 2026-11-11): `lore`, the Pokémon lore paragraph(s) of source/pokemon_lore.json
    for lo in lines_out:
        t_ = lore_.get(f"{lo['firstDex']:04d}")
        if t_ and t_.strip():
            lo["lore"] = t_.strip()
    lines_out.sort(key=lambda x: (x["generation"], x["firstDex"]))

    reg = ILL.load()
    treg = TR.load()
    info = BS.load_info()
    cards, pages_out = [], {}
    raw = BS.load_all(ROOT)  # includes fan-made
    from added import annotate
    for aid_, meta_ in albums_meta.items():
        annotate([c for c in raw if c["album"] == aid_], meta_)
    by_page = {}
    for c in raw:
        by_page.setdefault((c["album"], c["page"]), []).append(c)
    page_docs = {}
    for f in sorted(paths.page_files(ROOT)):
        if re.search(r"page_\d+\.json$", f):
            aid = paths.album_of(f)
            d = json.load(open(f))
            page_docs[(aid, d["page"])] = d

    owned_by_slot = {}
    for c_ in raw:
        m_ = re.match(r"\s*0*(\d+)\s*/", str(c_.get("collector_no") or ""))
        if m_ and c_.get("slot_type") == "card":
            owned_by_slot.setdefault((c_.get("set_group") or "", int(m_.group(1))), []).append(paths.card_id(c_))

    def _cp_entry(c_):
        """counterpart: {name, set, number, confidence, cardId?} (cardId = the collection's own card at that slot, when there is one)."""
        cp = BS.counterpart(c_, ROOT)
        if not cp:
            return None
        ids = owned_by_slot.get((cp["set"], int(re.match(r"\s*0*(\d+)", cp["number"]).group(1))))
        return dict(cp, **({"cardId": ids[0]} if ids else {}))

    def _same(c_, i_):
        """samePlay: ids of the collection's other cards that are the same card for play (same set group, name, HP and attacks)."""
        return [paths.card_id(x) for x in BS.same_prints(c_, ROOT)[i_]]

    def _pp_entry(c_):
        """pairPartner: {name, set, slots, confidence}: the partner matching card in the other half of a paired set (the owned prints are listed in pairCards)."""
        pp = BS.pair_partner(c_, ROOT)
        return dict(name=pp["name"], set=pp["set"], slots=pp["slots"], confidence=pp["confidence"]) if pp else None

    for c in raw:
        aid, pg, sl = c["album"], c["page"], c["slot"]
        cid = paths.card_id(c)  # album:page:slot; a card stacked behind the visible one: album:page:slot#n
        k = cid
        n_stack = paths.stack_n(c)
        photo_p, ref_p = imagepaths.photo(c, ROOT), imagepaths.reference(c, ROOT)
        photo_path, ref_path = (fp(photo_p), fp(ref_p))
        image_recs = [{k3: v3 for k3, v3 in dict(path="images/" + r["file"], kind=r.get("kind"), role=r.get("role"), width=r.get("width"), height=r.get("height"),
                                                 sharpness=r.get("sharpness"), added=r.get("added")).items() if v3 is not None} for r in imagepaths.records(c)
                      if os.path.exists(os.path.join(ROOT, imagepaths.rel(r["file"]))) and "_empty-pocket_" not in r["file"] and not r.get("empty_pocket") and not r.get("other_card")]  # photos of the empty pocket are not images of this card: kept on disk, not exported
        fan = bool(c.get("fan_made") or c.get("set_group") == "Unofficial / fan-made")
        real = dict(c, fan_made=fan)
        fs = c.get("fan_source") if isinstance(c.get("fan_source"), dict) else None
        atk = c.get("attacks")
        if isinstance(atk, list):
            atk = "; ".join(map(str, atk))
        ill = c.get("illustrator")
        cards.append({k2: v for k2, v in dict(
            id=cid, album=aid, page=pg, slot=sl, stackIndex=n_stack if n_stack > 1 else None, name=_label(c), plainName=_plain(c), subject=c.get("subject"), printedName=c.get("card_name_printed"),
            language=c.get("language"), languageGroup=lang_group(c), collectorNo=c.get("collector_no"), setCode=c.get("set_code"), setName=c.get("set_name"),
            setGroup=c.get("set_group") or c.get("set_name") or "Unknown set", series=c.get("series"), year=c.get("release_year"), releaseDate=c.get("release_date"),
            pack=c.get("pack_product"), finishText=c.get("finish_rarity"), shortFinish=BP.short_finish(c),
            rarity=None if fan else K.rarity_of(c), finish=None if fan else K.finish_of(c), mechanics=[] if fan else K.mechanics_of(c),
            type=BP.type_of(c) if c.get("hp_value") or c.get("pokemon_type") else None, hp=c.get("hp_value"), stage=c.get("stage"), retreat=c.get("retreat_cost"),
            maxDamage=c.get("max_damage_text"), attacks=atk, illustrator=ill, illustratorNative=ILL.native_of(reg, ill) if ill else None,
            regulationMark=c.get("regulation_mark"), legalStandard=c.get("legal_standard"), legalExpanded=c.get("legal_expanded"),
            price=num(c.get("price_market_usd")), high=num(c.get("approx_high_usd")), priceSource=c.get("price_source"), priceNotes=c.get("price_notes"),
            confidence=c.get("confidence"), unclearReason=c.get("unclear_reason"), notes=c.get("notes"), resolutionNotes=c.get("resolution_notes"),
            referenceNote=c.get("reference_note"), fanMade=fan, tcgdexId=c.get("tcgdex_id"), photoPath=photo_path, refPath=ref_path, imageList=image_recs,
            trainer=TR.character_of(c, treg), line=card_line.get(k), dex=card_dex.get(k), generation=(pl["species"].get(str(card_dex.get(k)), {}).get("generation") if card_dex.get(k) else None),
            pocketCopy=(fs or {}).get("pocket_card") or None, hiddenDetail=HD.for_slot(c, ROOT),
            fan=dict(creator=fs.get("creator_name"), pages=fs.get("creator_pages") or [], match=fs.get("match_confidence"), identification=fs.get("source_identification")) if fs else None,
            translation=c.get("translation") if isinstance(c.get("translation"), dict) else None,
            legalClass=CF.legal_class(real), englishPrint=(CF.norm_lang(c.get("language")) == "English") and not fan, attackList=attack_list(c, atk),
            japaneseHalf=(BS.japanese_half(c, ROOT) or (None,))[0],
            counterpart=_cp_entry(c), pairPartner=_pp_entry(c), samePlay=_same(c, 0), otherLanguages=[paths.card_id(x) for x in BS.other_language_prints(c, ROOT)], otherLanguageArt=[paths.card_id(x) for x in BS.other_language_art_prints(c, ROOT)],
            added=c.get("added"), addedWithAlbum=c.get("added_with_album"), addedNote=c.get("added_note") if c.get("added_individually") else None,
        ).items() if v not in (None, [], "")})

    # albums + pages (all 9 pockets, including empty ones)
    albums_out = []
    for aid, meta in albums_meta.items():
        cover_rel = imagepaths.cover(aid, ROOT)
        pgs = []
        for (a2, pg), d in sorted(page_docs.items()):
            if a2 != aid:
                continue
            slots, stacks = [], []
            for s in d["slots"]:
                if s.get("slot_type") == "card":
                    slots.append(f"{aid}:{pg}:{s['slot']}")
                else:  # empty / decorative / card back pocket; a decorative or card-back insert also carries its photo (optional `image`)
                    ph_ = fp(imagepaths.photo(dict(s, album=aid, page=pg), ROOT)) if s.get("slot_type") in ("decorative", "card_back") else None
                    slots.append({k_: v_ for k_, v_ in dict(type=s.get("slot_type"), notes=s.get("notes"), image=ph_).items() if v_ is not None or k_ in ("type", "notes")})
                hidden = [paths.slot_key(aid, dict(b, page=pg, slot=s["slot"])) for b in s.get("behind_cards") or [] if isinstance(b, dict) and b.get("slot_type") == "card"]
                if hidden:
                    stacks.append(dict(slot=s["slot"], cardIds=hidden))
            pg_out = dict(page=pg, layout=d.get("layout") or "grid", rows=(d.get("grid") or {}).get("rows", 3), cols=(d.get("grid") or {}).get("cols", 3), theme=page_theme(dict(d, _theme_by_illustrator=bool(meta.get("theme_by_illustrator"))), reg), notes=d.get("layout_notes"), slots=slots)
            if stacks:  # only pages with a pocket holding several cards carry `stacks` (front card in slots[], the hidden ones here)
                pg_out["stacks"] = stacks
            pgs.append(pg_out)
        albums_out.append(dict(id=aid, title=meta.get("title") or aid, subtitle=meta.get("subtitle"), coverPath=fp(cover_rel), theme_by_illustrator=bool(meta.get("theme_by_illustrator")), added=meta.get("added"), updated=meta.get("updated"), updates=meta.get("updates") or None, pages=pgs))

    # decks with owned copies matched
    inv = BD.load_inventory(ROOT)
    decks_out = []
    for d in BD.load_decks(ROOT):
        an = BD.analyse(d, inv)
        rows = []
        for r in an["rows"]:
            e = r["e"]
            rows.append({k: v for k, v in dict(qty=e["qty"], section=e.get("section"), name=e["name"], print=e.get("print"), owned=[BD.ref(c) for c in r["plan"]["taken"]],
                                                buy=r["buy"], unitUSD=num(r["unit"]), unitSource=r["unit_src"], subtotal=num(r["subtotal"]), notes=e.get("notes")).items() if v not in (None, [], "")})
        decks_out.append({k: v for k, v in dict(slug=d["slug"], title=d["title"], description=d.get("description"), status=d.get("status"), format=d.get("format"),
                                                 deckSize=d.get("deck_size"), energy=d.get("energy_type"), author=d.get("author"), strategy=d.get("strategy"), basis=d.get("basis"),
                                                 owned=an["owned"], size=an["size"], buy=an["buy"], estBuy=an["est_buy"], cards=rows).items() if v not in (None, [], "")})

    FIN_GROUP = {"full-art-foil": "Foil", "holo": "Foil", "reverse-holo": "Reverse-holo family", "pokeball": "Reverse-holo family", "masterball": "Reverse-holo family",
                 "mirror": "Reverse-holo family", "non-holo": "Plain / unknown", "undetermined": "Plain / unknown"}
    glossary = dict(
        rarity=[dict(key=k, title=K.RARITY[k][0], group=K.RARITY[k][1], text=K.RARITY[k][2]) for k in K.RARITY_ORDER],
        finish=[dict(key=k, title=K.FINISH[k][0], group=FIN_GROUP.get(k, "Other"), text=K.FINISH[k][1]) for k in K.FINISH_ORDER],
        mechanics=[dict(key=k, title=K.MECH[k][0], group=K.MECH[k][1], text=K.MECH[k][2]) for k in K.MECH_ORDER],
        generations={str(k): v for k, v in PL.GEN_NAMES.items()})
    # set symbols: sets/symbols/<slug>.png (tools/set_symbols.py) are copied to <out>/images/symbols/ and named per set (optional key, only when the file exists)
    def symbol_for(name):
        src = os.path.join(ROOT, "sets", "symbols", BS.safe(name) + ".png")
        if not os.path.exists(src):
            return None
        rel = "images/symbols/" + BS.safe(name) + ".png"
        dst = os.path.join(out, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if not os.path.exists(dst) or open(src, "rb").read() != open(dst, "rb").read():
            shutil.copyfile(src, dst)
        return rel

    # sets: description + series/date/codes/languages for every set group
    by_set = {}
    for c in raw:
        by_set.setdefault(BS.set_name_of(c), []).append(c)
    pairs_ = BS.load_pairs(ROOT)
    sets_out = {}
    for name, cs in by_set.items():
        first = min(cs, key=lambda c: (c.get("release_date") or "9999", c["album"], c["page"], c["slot"]))
        sets_out[name] = {k: v for k, v in dict(about=(info.get(name) or {}).get("about"), confidence=(info.get(name) or {}).get("confidence"), series=paths.group_series(first),
            releaseDate=first.get("release_date"), year=first.get("release_year"), codes=sorted({re.sub(r"\s*\(.*$", "", str(c.get("set_code") or "")) for c in cs if c.get("set_code")}),
            languages=sorted({CF.norm_lang(c.get("language")) for c in cs if c.get("language")}), cards=len(cs), slug=BS.safe(name),
            symbol=symbol_for(name), summary=(info.get(name) or {}).get("summary"), vsPair=(info.get(name) or {}).get("vs_pair"),
            pair=(pairs_.get(name) or {}).get("partner"), side=(pairs_.get(name) or {}).get("side"), partnerSide=(pairs_.get(name) or {}).get("partner_side"),
            combines=(pairs_.get(name) or {}).get("combines"), englishRelease=(pairs_.get(name) or {}).get("english"), japaneseRelease=(pairs_.get(name) or {}).get("japanese"), basedOn=(pairs_.get(name) or {}).get("based_on")).items() if v not in (None, [], "")}
    from added import events as _events
    activity_out = _events([dict(id=k, title=m.get('title') or k, meta=m) for k, m in albums_meta.items()], [c for c in raw if c.get('slot_type') == 'card'])
    languages_out = [dict(key=k, title=t, about=a_) for k, t, a_ in BL.GROUPS]
    ill_out = {}
    for n, e in (reg.items() if isinstance(reg, dict) else []):
        if isinstance(e, dict) and n:
            gi = ILL.gallery_items(n, e, ROOT)
            for x in gi:  # --out elsewhere than menagerie/: the photos travel with the file
                if os.path.abspath(out) != os.path.join(ROOT, "menagerie"):
                    os.makedirs(os.path.dirname(os.path.join(out, x["path"])), exist_ok=True)
                    shutil.copyfile(os.path.join(ROOT, "menagerie", x["path"]), os.path.join(out, x["path"]))
            gal = dict(title=(e.get("gallery") or {}).get("title"), credit=(e.get("gallery") or {}).get("credit"),
                       items=[dict(path=x["path"], caption=x["caption"]) for x in gi]) if gi else None
            ill_out[n] = {k: v for k, v in dict(native=e.get("native"), nativeLang=e.get("native_lang"), nativeSource=e.get("source"),
                          links=[dict(label=lab, url=u) for lab, u in ILL.links(reg, n)], background=e.get("background"), gallery=gal).items() if v not in (None, "")}
    dups_out = [dict(setGroup=k[0], number=k[1], language=k[2], kind=CF.dup_kind(v), cards=[paths.card_id(c) for c in v])
                for k, v in sorted(CF.dup_groups([c for c in raw if c.get("slot_type") == "card"]).items())]
    os.makedirs(out, exist_ok=True)
    import pair_images as PI  # reference images of the matching slots (menagerie/images/pairs/); only pairs with an owned card are exported
    pc_ = [dict(setA=a_, setB=b_, confidence=cf_, faceA=na_, faceB=nb_, slots=nums_, slotRarities=[(rar_.get(n_) or {}).get("rarity") for n_ in nums_], slotArtists=[list((rar_.get(n_) or {}).get("artists") or []) for n_ in nums_], slotImagesA=[PI.image_for(a_, n_) for n_ in nums_], slotImagesB=[PI.image_for(b_, n_) for n_ in nums_], cardsA=[paths.card_id(c_) for c_ in ca_], cardsB=[paths.card_id(c_) for c_ in cb_])
           for a_, b_, cf_, na_, nb_, nums_, ca_, cb_, rar_ in BS.pair_card_groups([c_ for c_ in raw if c_.get("slot_type") == "card"], ROOT) if ca_ or cb_]
    # image manifest: every image the file references, keyed by its path relative to this folder
    ent = {}
    for c in cards:
        for r in c.get("imageList") or []:
            ent[r["path"]] = r
        if c.get("hiddenDetail"):
            ent.setdefault(c["hiddenDetail"]["path"], {})
    for v_ in sets_out.values():
        if v_.get("symbol"):
            ent.setdefault(v_["symbol"], {})
    for g_ in pc_:
        for p_ in (g_.get("slotImagesA") or []) + (g_.get("slotImagesB") or []):
            if p_:
                ent.setdefault(p_, {})
    for v_ in ill_out.values():
        for it in (v_.get("gallery") or {}).get("items", []):
            ent.setdefault(it["path"], {})
    for al in albums_out:
        if al.get("coverPath"):
            ent.setdefault(al["coverPath"], {})
        for pg_ in al.get("pages") or []:  # photos of decorative / card-back pockets
            for sl_ in pg_.get("slots") or []:
                if isinstance(sl_, dict) and sl_.get("image"):
                    ent.setdefault(sl_["image"], {})
    import build_connecting as BCN_  # the joined panorama pictures (images/connecting/), only of complete groups
    for g_ in BCN_.load(ROOT):
        rel_ = BCN_.joined_image(g_, all(any(c_.get("slot_type") == "card" and BCN_.matches(c_, pos) for c_ in raw) for pos in g_["cards"]), ROOT)
        if rel_:
            ent.setdefault(rel_, {})
    manifest = {}
    for k_, r in ent.items():
        f_ = os.path.join(out, k_)
        if os.path.exists(f_):
            manifest[k_] = {x: y for x, y in dict(bytes=os.path.getsize(f_), w=r.get("width"), h=r.get("height")).items() if y is not None}
    import hashlib
    ver = hashlib.sha1("\n".join(f"{k}:{v['bytes']}" for k, v in sorted(manifest.items())).encode()).hexdigest()[:16]
    doc = dict(format="menagerie/1", generated=datetime.date.today().isoformat(), currency="USD", layout="folder",
               imagesKeyedBy="path", imageCount=len(manifest), imagesVersion=ver,
               albums=albums_out, cards=cards, sets=sets_out, languages=languages_out, lines=lines_out, illustrators={n: v["native"] for n, v in ill_out.items() if v.get("native")},
               illustratorInfo=ill_out, duplicates=dups_out, activity=activity_out, decks=decks_out, glossary=glossary, images=manifest)
    tinfo = {n: {k: v for k, v in dict(native=e.get("native"), background=e.get("background"), source=e.get("source")).items() if v}
             for n, e in (treg.get("info") or {}).items() if isinstance(e, dict) and any(c.get("trainer") == n for c in cards)}
    if tinfo:  # optional key: Trainer character profiles (wiki trainers/ pages)
        doc["trainerInfo"] = {n: v for n, v in tinfo.items() if v}
    import build_cotd as BCO  # card of the day log: optional key, only when some card note has a COTD entry
    cotd_out = [dict(date=d, id=paths.card_id(c_), text=t) for d, c_, t in BCO.entries([c_ for c_ in raw if c_.get("slot_type") == "card"])]
    if cotd_out:
        doc["cotd"] = cotd_out
    gen_notes, _gsrc = BP.gen_about(ROOT)  # optional keys (added 2026-11-04): generation paragraphs, regional-form paragraphs, connecting-art groups
    if gen_notes:
        doc["generationNotes"] = {str(g): t for g, t in sorted(gen_notes.items())}
    import build_regional as BRG
    reg_notes, _rsrc = BRG.load_about(ROOT)
    if reg_notes:
        doc["regionalFormNotes"] = reg_notes
    try:  # optional key (added 2026-11-23): fan/designer groups of Pokemon, hand-written in source/pokemon_groups.json
        pg_ = [dict(name=g_["name"], about=g_.get("about") or "", members=[{k: v for k, v in m_.items() if k in ("dex", "name", "generation", "note") and v not in (None, "")} for m_ in g_["members"]])
               for g_ in json.load(open(paths.ref_file("pokemon_groups.json", ROOT))).get("groups", []) if g_.get("name") and g_.get("members")]
    except OSError:
        pg_ = []
    if pg_:
        doc["pokemonGroups"] = pg_
    try:  # optional key (added 2026-11-10): wording for the legality screens, hand-written in source/legality_text.json
        lt_ = {k: v for k, v in json.load(open(paths.ref_file("legality_text.json", ROOT))).items() if not k.startswith("_") and v}
    except OSError:
        lt_ = {}
    if lt_:
        doc["legality"] = lt_
    try:  # optional key (added 2026-11-10): series that are not dated series (promos, digital, unofficial), hand-written in source/series_info.json
        si_ = {k: v for k, v in json.load(open(paths.ref_file("series_info.json", ROOT))).items() if not k.startswith("_") and isinstance(v, dict) and any(s_.get("series") == k for s_ in sets_out.values())}
    except OSError:
        si_ = {}
    if si_:
        doc["seriesInfo"] = si_
    try:  # optional key (added 2026-11-10): screen wording for the game's own concepts, hand-written in source/ui_labels.json
        ul_ = {k: v for k, v in json.load(open(paths.ref_file("ui_labels.json", ROOT))).items() if not k.startswith("_") and isinstance(v, str)}
    except OSError:
        ul_ = {}
    if ul_:
        doc["labels"] = ul_
    import build_connecting as BCN
    conn = []
    for g_ in BCN.load(ROOT):
        pos_ = [dict(pokemon=pos["pokemon"], row=BCN.pos_rc(g_, i_)[0], col=BCN.pos_rc(g_, i_)[1], cardIds=[paths.card_id(c_) for c_ in raw if c_.get("slot_type") == "card" and BCN.matches(c_, pos)]) for i_, pos in enumerate(g_["cards"])]
        if any(p_["cardIds"] for p_ in pos_):
            conn.append(dict(slug=g_["slug"], title=g_["title"], artist=g_.get("artist"), rows=g_["grid"]["rows"], cols=g_["grid"]["cols"], summary=g_.get("summary") or [],
                             image=BCN.joined_image(g_, all(p_["cardIds"] for p_ in pos_), ROOT), imageNote=g_.get("image_note"), cards=pos_, sources=[dict(name=s_["name"], url=s_["url"]) for s_ in g_.get("sources") or [] if s_.get("url")]))
    if pc_:
        doc["pairCards"] = pc_
    if conn:
        doc["connectingArt"] = [{k: v for k, v in g_.items() if v not in (None, [], "")} | {"cards": g_["cards"]} for g_ in conn]
    doc["contentHash"] = hashlib.sha1(json.dumps({k: doc[k] for k in ("albums", "cards", "sets", "lines", "decks", "cotd", "trainerInfo", "generationNotes", "regionalFormNotes", "legality", "labels", "seriesInfo", "connectingArt", "pokemonGroups") if k in doc}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    p = os.path.join(out, "collection.json")
    from fileutil import write_if_changed
    try:  # a rebuild that changes nothing must not touch the file (iCloud sync churn): keep the old `generated` date then
        old = json.load(open(p))
        if {k: v for k, v in old.items() if k != "generated"} == {k: v for k, v in doc.items() if k != "generated"}:
            doc["generated"] = old.get("generated", doc["generated"])
    except (OSError, ValueError):
        pass
    write_if_changed(p, json.dumps(doc, ensure_ascii=False, indent=1))
    msg = f"{len(cards)} cards, {len(albums_out)} albums, {len(lines_out)} lines, {len(decks_out)} decks -> {p} ({os.path.getsize(p) // 1024} KB, {len(manifest)} images, imagesVersion {ver})"
    if package:
        import copy, hashlib as _hl, tempfile, zipfile
        size = int(a[a.index("--package-size") + 1]) if "--package-size" in a else 420
        key = _hl.sha1(f"{ver}|{doc['contentHash']}|{size}".encode()).hexdigest()[:16]  # same images + content + size = same package
        try:
            with zipfile.ZipFile(package) as zold:
                same = json.loads(zold.read("manifest.json")).get("sourceKey") == key
        except (OSError, ValueError, KeyError, zipfile.BadZipFile):
            same = False
        if same:
            print(msg + f"; package {package} unchanged (left alone)")
            return
        have = sorted(manifest)
        # the package carries downsized copies (long edge <= size px); the folder itself keeps the full thumbnails
        tmp = tempfile.mkdtemp(prefix="pbpkg-")
        byd = {}
        for n in have:
            if not n.startswith(("images/symbols/", "images/connecting/")):  # copied as they are: transparent PNG symbols, and joined panoramas, which would be too small downsized
                byd.setdefault(os.path.dirname(n), []).append(n)
        new_man = {}
        for d_, names in byd.items():
            od = os.path.join(tmp, d_)
            os.makedirs(od, exist_ok=True)
            for i2 in range(0, len(names), 100):
                subprocess.run(["sips", "-Z", str(size), "-s", "format", "jpeg", "-s", "formatOptions", "60"] + [os.path.join(out, n) for n in names[i2:i2 + 100]] + ["--out", od],
                               capture_output=True)
        dims = {}
        allf = [os.path.join(tmp, n) for n in have]
        for i2 in range(0, len(allf), 150):
            res = subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight"] + allf[i2:i2 + 150], capture_output=True, text=True).stdout
            cur = None
            for line in res.splitlines():
                if line.startswith("/"):
                    cur = os.path.realpath(line.strip())
                elif "pixelWidth" in line:
                    dims.setdefault(cur, {})["w"] = int(line.split(":")[1])
                elif "pixelHeight" in line:
                    dims.setdefault(cur, {})["h"] = int(line.split(":")[1])
        for n in have:
            f_ = os.path.join(tmp, n)
            if not os.path.exists(f_):
                os.makedirs(os.path.dirname(f_), exist_ok=True)
                shutil.copy(os.path.join(out, n), f_) if os.path.exists(os.path.join(out, n)) else None
            d_ = dims.get(os.path.realpath(f_), {})
            new_man[n] = {k3: v3 for k3, v3 in dict(bytes=os.path.getsize(f_), w=d_.get("w"), h=d_.get("h")).items() if v3 is not None}
        pdoc = copy.deepcopy(doc)
        pdoc["images"] = new_man
        for c in pdoc["cards"]:
            for r in c.get("imageList") or []:
                nm = new_man.get(r["path"])
                if nm:
                    r["width"], r["height"] = nm.get("w", r.get("width")), nm.get("h", r.get("height"))
                    r.pop("sharpness", None)
        pver = _hl.sha1("\n".join(f"{k}:{v['bytes']}" for k, v in sorted(new_man.items())).encode()).hexdigest()[:16]
        pdoc["imagesVersion"] = pver
        pkg_manifest = dict(format="menagerie-package/1", generated=doc["generated"], imageCount=len(have), expectedImageCount=len(manifest), totalImageBytes=sum(v["bytes"] for v in new_man.values()),
                            imagesVersion=pver, contentHash=doc["contentHash"], cards=len(cards), maxImageEdge=size, sourceKey=key)
        tmpz = package + ".tmp"
        with zipfile.ZipFile(tmpz, "w") as z:
            z.writestr("manifest.json", json.dumps(pkg_manifest, indent=1), compress_type=zipfile.ZIP_DEFLATED)
            z.writestr("collection.json", json.dumps(pdoc, ensure_ascii=False, indent=1), compress_type=zipfile.ZIP_DEFLATED)
            for n in have:  # JPEGs are already compressed: store them
                z.write(os.path.join(tmp, n), n, compress_type=zipfile.ZIP_STORED)
        os.replace(tmpz, package)
        shutil.rmtree(tmp, ignore_errors=True)
        msg += f"; package {package} ({os.path.getsize(package) // 1048576} MB, images <= {size}px)"
    print(msg)


if __name__ == "__main__":
    main()
