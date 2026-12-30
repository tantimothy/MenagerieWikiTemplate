#!/usr/bin/env python3
"""Regression test for stacked cards (several cards in one pocket: `behind_cards`, ids album:page:slot#n). Stdlib only.

  python3 tools/selftest_stacks.py [--keep]

Works on a throw-away synthetic collection in a temp folder (a copy of tools/ and APP-FORMAT.md, one album built with the editing
tools, generated test images); the project itself is never read or written. Steps, each asserted:
  1. pageedit.add_behind: a hidden card behind pocket 6 gets uid/stack_index/position; lint and export give id album1:2:6#2,
     `stackIndex` 2, refPath without photoPath, page `stacks` [{slot 6, cardIds}], slots[] front cards only; check_app_format OK
  2. thumbs.py add --behind 2 (when tools/imgqualitybin is built) names the hidden card's image p2_s3_b2_ref.jpg
  3. check_app_format rejects broken stacks (id missing from stacks, wrong stackIndex, pocket out of range)
  4. renumber_pages.py shift renames the stacked thumbnails (p3_s6_b2_ref.jpg) and moves the page number into behind_cards
  5. move_card.py moves a pocket's front card together with its stack (p2_s5_b2_*) and refuses an album:page:slot#n reference
--keep leaves the temp folder for inspection. Exit status 0 = all passed.
"""
import base64, glob, json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
# a 40x56 synthetic test pattern (JPEG), so the test needs no real card images
JPEG = base64.b64decode(
    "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"
    "rpRe6P/Z")


def run(root, *args, ok=True):
    r = subprocess.run([sys.executable, os.path.join(root, "tools", args[0])] + list(args[1:]), capture_output=True, text=True, cwd=root)
    if ok and r.returncode != 0:
        raise AssertionError(f"{' '.join(args)} failed ({r.returncode}):\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
    return r


def py(root, code):
    """Run python code in the temp collection with its tools importable (pageedit edits the temp copy only)."""
    subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'tools'); import pageedit as P\n" + code], cwd=root, check=True)


def lint_ok(root):
    """lint_data.py --check: no data, image, translation, stats, date or deck problems (HTML link checks are skipped: the temp copy
    has only the pages the exporter writes as a side effect, not the whole wiki)."""
    result = run(root, "lint_data.py", "--check", ok=False)
    out = result.stdout
    # The linter's expected nonzero result prints a summary, including when the
    # only issues are deliberately unbuilt HTML pages. A crash is not a pass.
    assert result.returncode in (0, 1) and any("issue(s) found" in line for line in out.splitlines()), (out + result.stderr)[-1500:]
    bad = [l for l in out.splitlines() if l and not l.startswith(("html:", "warning:")) and "issue(s)" not in l]
    assert not bad, "\n".join(bad[:30])


def page(root, n):
    return json.load(open(os.path.join(root, "source", "albums", "album1", "data", f"page_{n}.json")))


def image(root, rel):
    p = os.path.join(root, "menagerie", "images", rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "wb").write(JPEG)  # lint: allow-write
    return dict(file=rel, kind="reference" if rel.endswith("_ref.jpg") else "photo", role="primary", source="selftest", width=40, height=56, sharpness=4.1)


def setup(root):
    os.makedirs(os.path.join(root, "tools"))
    for f in glob.glob(os.path.join(HERE, "*.py")) + [os.path.join(HERE, "imgqualitybin")]:
        if os.path.exists(f) and " " not in os.path.basename(f):
            shutil.copy2(f, os.path.join(root, "tools"))
    shutil.copy2(os.path.join(PROJECT, "APP-FORMAT.md"), root)
    for d in ("source/decks", "source/albums/album1/data", "menagerie/images", "drop"):
        os.makedirs(os.path.join(root, d), exist_ok=True)
    for n, v in (("sets_info.json", {}), ("illustrators.json", {}), ("pokemon_lines.json", {"species": {}, "chains": {}, "names": {}})):
        json.dump(v, open(os.path.join(root, "source", n), "w"))  # lint: allow-write
    json.dump(dict(title="Selftest Album", added="2026-01-01", updated="2026-01-01", updates=[]),
              open(os.path.join(root, "source", "albums", "album1", "album.json"), "w"))  # lint: allow-write
    run(root, "renumber_pages.py", "add", "album1", "2")
    card = dict(language="English", set_group="Selftest Set", set_name="Selftest Set", series="Selftest", collector_no="001/100",
                finish_rarity="Common", price_market_usd=0.10, approx_high_usd=0.20, confidence="high", unclear_reason=None)
    imgs = {3: [image(root, "album1/p2_s3_photo.jpg")],
            6: [image(root, "album1/p2_s6_photo.jpg"), image(root, "album1/p2_s6_ref.jpg")],
            "6#2": [image(root, "album1/p2_s6_b2_ref.jpg")]}
    py(root, f"""card = {card!r}
d = P.load('album1', 2)
# Completely invented test text: satisfy the same translation lint as real
# cards without fetching English card text or accessing collection data.
def text(name):
    return dict(name_en=name, effect_en='Synthetic test-only card text.', official=False, basis='selftest')
P.set_card(d, 6, subject='Potion', translation=text('Potion'), **card)['images'] = {imgs[6]!r}
P.add_behind(d, 6, subject='Switch', translation=text('Switch'), **card)['images'] = {imgs['6#2']!r}
P.set_card(d, 3, subject='Energy Search', translation=text('Energy Search'), **dict(card, confidence='medium', unclear_reason='selftest'))['images'] = {imgs[3]!r}
P.save('album1', 2, d)""")
    run(root, "lint_data.py")  # fills the standard keys with null


def export(root):
    run(root, "export_app.py")
    run(root, "check_app_format.py")
    return json.load(open(os.path.join(root, "menagerie", "collection.json")))


def main():
    keep = "--keep" in sys.argv
    root = tempfile.mkdtemp(prefix="stacks-selftest-")
    try:
        setup(root)
        # 1. a stacked card made with pageedit.add_behind
        b = page(root, 2)["slots"][5]["behind_cards"][0]
        assert (b["page"], b["slot"], b["row"], b["col"], b["stack_index"], b["slot_type"]) == (2, 6, 2, 3, 2, "card") and b.get("uid"), b
        lint_ok(root)
        doc = export(root)
        ids = {c["id"]: c for c in doc["cards"]}
        assert ids["album1:2:6#2"]["stackIndex"] == 2 and "stackIndex" not in ids["album1:2:6"], ids.keys()
        assert ids["album1:2:6#2"].get("refPath") and not ids["album1:2:6#2"].get("photoPath")
        pg = doc["albums"][0]["pages"][0]
        assert pg["stacks"] == [{"slot": 6, "cardIds": ["album1:2:6#2"]}], pg.get("stacks")
        assert pg["slots"][5] == "album1:2:6" and all("#" not in s for s in pg["slots"] if isinstance(s, str))
        print("1 ok: add_behind -> album1:2:6#2 with stackIndex, refPath and the page's stacks")

        # 2. thumbs.py add --behind names the hidden card's images p<page>_s<slot>_b<n>_*
        py(root, "d = P.load('album1', 2); P.add_behind(d, 3, subject='Great Ball', language='English', translation=dict(name_en='Great Ball', effect_en='Synthetic test-only card text.', official=False, basis='selftest'), confidence='medium', unclear_reason='selftest'); P.save('album1', 2, d)")
        if os.path.exists(os.path.join(root, "tools", "imgqualitybin")):
            new = os.path.join(root, "new_ref.jpg")
            open(new, "wb").write(JPEG)  # lint: allow-write
            run(root, "thumbs.py", "add", "album1", "2", "3", new, "--kind", "reference", "--behind", "2")
            b = page(root, 2)["slots"][2]["behind_cards"][0]
            assert b["stack_index"] == 2 and b["images"][0]["file"] == "album1/p2_s3_b2_ref.jpg", b["images"]
            print("2 ok: thumbs.py add --behind 2 -> album1/p2_s3_b2_ref.jpg")
        else:
            d = page(root, 2)
            d["slots"][2]["behind_cards"][0]["images"] = [image(root, "album1/p2_s3_b2_ref.jpg")]
            json.dump(d, open(os.path.join(root, "source", "albums", "album1", "data", "page_2.json"), "w"), ensure_ascii=False, indent=1)  # lint: allow-write
            print("2 skipped: tools/imgqualitybin is not built (swiftc -O tools/imgquality.swift -o tools/imgqualitybin)")
        run(root, "lint_data.py")
        lint_ok(root)
        doc = export(root)
        pg = doc["albums"][0]["pages"][0]
        assert {"slot": 3, "cardIds": ["album1:2:3#2"]} in pg["stacks"], pg["stacks"]

        # 3. the format check catches broken stacks
        sys.path.insert(0, os.path.join(root, "tools"))
        import check_app_format as CAF
        assert not CAF.check(doc)
        bad = json.loads(json.dumps(doc))
        bad["albums"][0]["pages"][0]["stacks"] = [s for s in pg["stacks"] if s["slot"] != 3]
        assert any("not listed in its page's stacks" in p for p in CAF.check(bad)), "missing stacks entry not reported"
        bad = json.loads(json.dumps(doc))
        next(c for c in bad["cards"] if c["id"] == "album1:2:3#2")["stackIndex"] = 3
        assert any("stackIndex == n" in p for p in CAF.check(bad)), "wrong stackIndex not reported"
        bad = json.loads(json.dumps(doc))
        bad["albums"][0]["pages"][0]["stacks"].append({"slot": 99, "cardIds": ["album1:2:99#2"]})
        assert any("'slot' must be an int between" in p for p in CAF.check(bad)), "bad stack slot not reported"
        print("3 ok: check_app_format rejects broken stacks")

        # 4. renumber: page 2 -> 3 renames the stacked thumbnails
        run(root, "renumber_pages.py", "shift", "album1", "--from", "2")
        b = page(root, 3)["slots"][5]["behind_cards"][0]
        assert b["page"] == 3 and b["images"][0]["file"] == "album1/p3_s6_b2_ref.jpg", b["images"]
        assert os.path.exists(os.path.join(root, "menagerie", "images", "album1", "p3_s6_b2_ref.jpg"))
        print("4 ok: renumber_pages shift renamed p2_s6_b2_* to p3_s6_b2_*")

        # 5. move the pocket (front card + stack) to an empty pocket on a new page
        run(root, "renumber_pages.py", "add", "album1", "2")
        r = run(root, "move_card.py", "album1:3:6#2", "album1:2:5", ok=False)
        assert r.returncode != 0 and "moves a whole pocket" in (r.stdout + r.stderr), r.stdout + r.stderr
        run(root, "move_card.py", "album1:3:6", "album1:2:5")
        b = page(root, 2)["slots"][4]["behind_cards"][0]
        assert (b["page"], b["slot"], b["stack_index"]) == (2, 5, 2) and b["moved"][-1]["from"] == "album1:3:6#2", b.get("moved")
        assert os.path.exists(os.path.join(root, "menagerie", "images", "album1", "p2_s5_b2_ref.jpg"))
        assert not page(root, 3)["slots"][5].get("behind_cards")
        run(root, "lint_data.py")
        lint_ok(root)
        doc = export(root)
        assert "album1:2:5#2" in {c["id"] for c in doc["cards"]}
        print("5 ok: move_card moved the pocket with its stack (album1:2:5#2, p2_s5_b2_ref.jpg)")
        print("stacked-card selftest: all passed")
    finally:
        if keep:
            print("temp copy kept at", root)
        else:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    main()
