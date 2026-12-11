"""Artwork similarity of two card images, independent of the card text and language.

  artsim.score(path_a, path_b)  ->  0..1 (Pearson correlation of the two illustration crops, clamped at 0), or None when an image is missing
  artsim.is_back(path)          ->  True when the image looks like a card back (compared with the one stored back image)

Uses tools/artvec.swift (CoreGraphics pixel vectors; compiled on first use into source/work/.artvec, git-ignored) and caches the vectors by file
size and modification time. macOS only; elsewhere every score is None.
"""
import json
import math
import os
import subprocess
import sys

import paths

_BIN = os.path.join(paths.ROOT, "source", "work", ".artvec")
_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "artvec.swift")
_CACHE_F = os.path.join(paths.ROOT, "source", "work", ".artvec_cache.json")
_cache = None
_BACK = "source/cardback_sample.jpg"


def _binary():
    if os.path.exists(_BIN) and os.path.getmtime(_BIN) >= os.path.getmtime(_SRC):
        return _BIN
    os.makedirs(os.path.dirname(_BIN), exist_ok=True)
    r = subprocess.run(["swiftc", "-O", _SRC, "-o", _BIN], capture_output=True, text=True)
    return _BIN if r.returncode == 0 else None


def _load():
    global _cache
    if _cache is None:
        try:
            _cache = json.load(open(_CACHE_F))
        except (OSError, ValueError):
            _cache = {}
    return _cache


def vectors(rel_paths):
    """{rel path: {"art": [...], "all": [...]}} for the images that exist (computed in one batch for the ones not cached)."""
    cache = _load()
    out, todo = {}, []
    for rp in set(rel_paths):
        f = os.path.join(paths.ROOT, rp)
        if not os.path.exists(f):
            continue
        st = os.stat(f)
        sig = f"{st.st_size}:{int(st.st_mtime)}"
        if cache.get(rp, {}).get("sig") == sig:
            out[rp] = cache[rp]
        else:
            todo.append((rp, f, sig))
    b = _binary() if todo else None
    if todo and b:
        for i in range(0, len(todo), 200):
            chunk = todo[i:i + 200]
            r = subprocess.run([b] + [f for _, f, _ in chunk], capture_output=True, text=True)
            try:
                got = json.loads(r.stdout)
            except ValueError:
                got = {}
            for rp, f, sig in chunk:
                if f in got and got[f].get("art"):
                    out[rp] = cache[rp] = dict(got[f], sig=sig)
        os.makedirs(os.path.dirname(_CACHE_F), exist_ok=True)
        from fileutil import write_if_changed
        write_if_changed(_CACHE_F, json.dumps(cache))
    return out


def _corr(a, b):
    n = len(a)
    if not n or n != len(b):
        return None
    ma, mb = sum(a) / n, sum(b) / n
    sa = math.sqrt(sum((x - ma) ** 2 for x in a))
    sb = math.sqrt(sum((y - mb) ** 2 for y in b))
    if sa < 1e-6 or sb < 1e-6:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb)


def score(a, b, vecs=None):
    v = vecs or vectors([a, b])
    if a not in v or b not in v:
        return None
    c = _corr(v[a]["art"], v[b]["art"])
    return None if c is None else max(0.0, c)


def is_back(rel, vecs=None):
    v = vecs or vectors([rel, _BACK])
    if rel not in v or _BACK not in v:
        return False
    c = _corr(v[rel]["all"], v[_BACK]["all"])
    return c is not None and c > 0.8


if __name__ == "__main__":
    a, b = sys.argv[1:3]
    print(score(a, b))
