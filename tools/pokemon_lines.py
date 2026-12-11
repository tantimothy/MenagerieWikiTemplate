#!/usr/bin/env python3
"""Reference data for grouping cards by Pokémon and evolution line: pokemon_lines.json (project root).

  python3 tools/pokemon_lines.py sync        # fetch species + evolution chains (PokéAPI) for every Pokémon in the inventory

The inventory identifies Pokémon cards by National Pokédex number (the "(#0043)" in `subject`; a name lookup is used when
it is missing). `sync` stores, for each owned Pokémon and every member of its evolution chain (owned or not):
  species[dex] = {"name": "Oddish", "generation": 1, "chain": 18}
  chains[id]   = {"members": [{"dex": 43, "name": "Oddish", "depth": 0, "from": null}, ...]}   # depth 0 = first stage
  names        = lowercase English species name -> dex (fallback for cards without a number)
It is reference data, not inventory: re-run it after adding cards of Pokémon not seen before (the lint tells you), and build
scripts read the JSON file only (no network).
"""
import glob, json, os, re, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
from fileutil import write_if_changed

DATA = paths.ref_file("pokemon_lines.json", ROOT)
API = "https://pokeapi.co/api/v2/"
GEN = {"generation-i": 1, "generation-ii": 2, "generation-iii": 3, "generation-iv": 4, "generation-v": 5, "generation-vi": 6,
       "generation-vii": 7, "generation-viii": 8, "generation-ix": 9}
GEN_NAMES = {1: "Kanto (Gen 1)", 2: "Johto (Gen 2)", 3: "Hoenn (Gen 3)", 4: "Sinnoh (Gen 4)", 5: "Unova (Gen 5)", 6: "Kalos (Gen 6)",
             7: "Alola (Gen 7)", 8: "Galar / Hisui (Gen 8)", 9: "Paldea (Gen 9)"}


def load():
    try:
        return json.load(open(DATA))
    except (OSError, ValueError):
        return {"species": {}, "chains": {}, "names": {}}


def get(url):
    for _ in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "tcg-inventory"}), timeout=30) as r:
                return json.load(r)
        except Exception:
            continue
    return None


def _slug(name):
    """pokemon.com / Pokémon Database slug: lower case, accents and punctuation removed, spaces -> hyphens."""
    n = str(name).replace("♀", " f").replace("♂", " m").lower()
    n = n.replace("é", "e").replace("'", "").replace("’", "").replace(".", "").replace(":", "")
    return re.sub(r"[^a-z0-9]+", "-", n).strip("-")


def links(name):
    """External Pokédex / wiki pages for a Pokémon: [(label, url), ...]."""
    import urllib.parse
    bulb = urllib.parse.quote(str(name).replace(" ", "_") + "_(Pokémon)", safe="()'_!,")
    s = _slug(name)
    return [("Bulbapedia", "https://bulbapedia.bulbagarden.net/wiki/" + bulb),
            ("Pokédex", "https://www.pokemon.com/us/pokedex/" + s),
            ("Pokémon DB", "https://pokemondb.net/pokedex/" + s)]


def dex_of(subject):
    m = re.search(r"\(#(\d+)\)", str(subject or ""))
    return int(m.group(1)) if m else None


BASE_STRIP = [r"^(Radiant|Shining|Dark|Light|Mega|Alolan|Galarian|Hisuian|Paldean|Primal|Origin|Team Rocket's|[A-Z][A-Za-z.]*'s)\s+",
              r"\s+(ex|EX|GX|V|VMAX|VSTAR|BREAK|Star|LV\.X|δ)$"]


def base_name(subject):
    n = re.sub(r"\s*[(#\[].*$", "", str(subject or "")).strip()
    for _ in range(3):
        for rx in BASE_STRIP:
            n = re.sub(rx, "", n).strip()
    return n.lower()


def inventory_dexes(names):
    dexes, unresolved = set(), set()
    for f in sorted(paths.page_files(ROOT)):
        if not re.search(r"page_\d+\.json$", f):
            continue
        for s in paths.all_slots(json.load(open(f))):
            if s.get("slot_type") != "card" or s.get("fan_made"):
                continue
            d = dex_of(s.get("subject"))
            if d:
                dexes.add(d)
            elif s.get("hp_value"):
                d = names.get(base_name(s.get("subject")))
                if d:
                    dexes.add(d)
                else:
                    unresolved.add(s.get("subject"))
    return dexes, unresolved


def sync():
    data = load()
    lst = get(API + "pokemon-species?limit=2000") or {"results": []}
    for r in lst["results"]:
        sid = int(r["url"].rstrip("/").split("/")[-1])
        data["names"][r["name"].replace("-", " ")] = sid
        data["names"][r["name"]] = sid
    dexes, unresolved = inventory_dexes(data["names"])
    print(f"{len(dexes)} Pokémon in the inventory; {len(unresolved)} Pokémon cards without a resolvable number: {sorted(unresolved)[:8]}")

    def species(d):
        j = get(f"{API}pokemon-species/{d}")
        if not j:
            return d, None
        en = next((n["name"] for n in j["names"] if n["language"]["name"] == "en"), j["name"].title())
        return d, {"name": en, "generation": GEN.get(j["generation"]["name"]), "chain": int(j["evolution_chain"]["url"].rstrip("/").split("/")[-1])}

    todo = [d for d in sorted(dexes) if str(d) not in data["species"]]
    with ThreadPoolExecutor(8) as ex:
        for d, sp in ex.map(species, todo):
            if sp:
                data["species"][str(d)] = sp
    chain_ids = sorted({sp["chain"] for k, sp in data["species"].items() if int(k) in dexes} - {int(c) for c in data["chains"]})

    def chain(cid):
        j = get(f"{API}evolution-chain/{cid}")
        members = []

        def walk(n, depth, parent):
            d = int(n["species"]["url"].rstrip("/").split("/")[-1])
            members.append({"dex": d, "name": n["species"]["name"].replace("-", " ").title(), "depth": depth, "from": parent})
            for c in n["evolves_to"]:
                walk(c, depth + 1, d)
        if j:
            walk(j["chain"], 0, None)
        return cid, members

    with ThreadPoolExecutor(8) as ex:
        for cid, members in ex.map(chain, chain_ids):
            if members:
                data["chains"][str(cid)] = {"members": members}
    # proper English names + generation for chain members we have not fetched yet
    missing = sorted({m["dex"] for c in data["chains"].values() for m in c["members"]} - {int(k) for k in data["species"]})
    with ThreadPoolExecutor(8) as ex:
        for d, sp in ex.map(species, missing):
            if sp:
                data["species"][str(d)] = sp
    for c in data["chains"].values():
        for m in c["members"]:
            sp = data["species"].get(str(m["dex"]))
            if sp:
                m["name"] = sp["name"]
    write_if_changed(DATA, json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True))
    print(f"{len(data['species'])} species, {len(data['chains'])} evolution chains stored in pokemon_lines.json")


if __name__ == "__main__":
    if sys.argv[1:2] == ["sync"]:
        sync()
    else:
        print(__doc__)
