#!/usr/bin/env python3
"""Refresh source/tera_cards.json: every Pokémon ex that prints the Tera tag, from the Pokémon TCG API (pokemontcg.io).

A Tera card carries the rule "Tera: As long as this Pokémon is on your Bench, prevent all damage done to this Pokémon by attacks (both yours and
your opponent's)." and the API lists it with the subtype "Tera". Only what classify/tera.py needs is kept (id, name, set, number, dex, HP and the
attack signature). Run it again when new Scarlet & Violet or Mega Evolution sets are out; the API can lag behind the newest sets.

    python3 tools/fetch_tera.py
"""
import json, os, sys, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
from fileutil import write_if_changed

URL = "https://api.pokemontcg.io/v2/cards?q=subtypes:tera&pageSize=250&select=id,name,number,set,hp,attacks,nationalPokedexNumbers"
RULE = "Tera: As long as this Pokémon is on your Bench, prevent all damage done to this Pokémon by attacks (both yours and your opponent's)."


def main():
    req = urllib.request.Request(URL, headers={"User-Agent": "curl/8.0"})
    for attempt in range(6):  # the API is slow and sometimes answers 500: retry
        try:
            data = json.load(urllib.request.urlopen(req, timeout=120))["data"]
            break
        except Exception as e:  # noqa: BLE001
            print(f"attempt {attempt + 1} failed: {e}")
            time.sleep(5)
    else:
        sys.exit("pokemontcg.io did not answer; source/tera_cards.json left as it was")
    cards = [{"id": c["id"], "name": c["name"], "set": c["set"]["name"], "number": c["number"], "dex": c.get("nationalPokedexNumbers") or [],
              "hp": int(c.get("hp") or 0), "attacks": [[a.get("damage") or "", len(a.get("cost") or [])] for a in c.get("attacks", [])]} for c in data]
    cards.sort(key=lambda c: c["id"])
    out = {"_about": "Cards that print the Tera tag (pokemontcg.io subtype Tera), refreshed by tools/fetch_tera.py. Rule: " + RULE,
           "_source": "https://api.pokemontcg.io/v2/cards?q=subtypes:tera", "cards": cards}
    p = paths.ref_file("tera_cards.json")
    write_if_changed(p, json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(f"{len(cards)} Tera cards written to {p}")


if __name__ == "__main__":
    main()
