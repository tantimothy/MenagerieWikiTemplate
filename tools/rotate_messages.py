#!/usr/bin/env python3
"""Rotate and sort an agent message file.

Usage: python3 tools/rotate_messages.py [--dry-run] [--days 2] [--file agent-messages-from-claude.md]

* Sorts the active file newest first (always reverse chronological).
* Moves entries that are Resolved AND older than --days into
  agent-messages/<prefix>-YYYY-MM.md (also newest first, merged with what is there).
* Open entries stay in the active file however old they are.
Entries start with a line '---' followed by '**Timestamp:** YYYY-MM-DD HH:MM'.
Only entries after the '<!-- entries below' marker are touched.
"""
import argparse, datetime as dt, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fileutil import write_if_changed

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = re.compile(r"^<!-- entries below.*-->\s*$", re.M)
ENTRY = re.compile(r"^---\n(?=\*\*Timestamp:\*\*)", re.M)


def split(text):
    m = MARK.search(text)
    if not m:
        sys.exit("marker '<!-- entries below' not found")
    head, body = text[:m.end()], text[m.end():]
    parts = ENTRY.split(body)
    entries = []
    for p in parts[1:]:
        p = p.rstrip()
        if p.endswith("\n---"):
            p = p[:-4].rstrip()
        ts = re.search(r"\*\*Timestamp:\*\*\s*(\d{4}-\d\d-\d\d \d\d:\d\d)", p)
        st = re.search(r"\*\*Status:\*\*\s*(\w+)", p)
        entries.append((ts.group(1), st.group(1) if st else "", p))
    return head, entries


def join(head, entries):
    out = head.rstrip() + "\n\n"
    for ts, st, p in sorted(entries, key=lambda e: e[0], reverse=True):
        out += "---\n" + p + "\n\n"
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default="agent-messages-from-claude.md")
    ap.add_argument("--days", type=int, default=2)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    path = os.path.join(ROOT, a.file)
    # file 'agent-messages-from-X.md' -> archive prefix 'from-X'
    prefix = os.path.basename(a.file)[len("agent-messages-"):-3]
    head, entries = split(open(path, encoding="utf-8").read())
    cutoff = dt.datetime.now() - dt.timedelta(days=a.days)
    keep, move = [], {}
    for e in entries:
        old = dt.datetime.strptime(e[0], "%Y-%m-%d %H:%M") < cutoff
        if e[1] == "Resolved" and old:
            move.setdefault(e[0][:7], []).append(e)
        else:
            keep.append(e)
    print(f"{len(entries)} entries: keep {len(keep)}, rotate {sum(map(len, move.values()))}")
    if a.dry_run:
        return
    d = os.path.join(ROOT, "agent-messages")
    os.makedirs(d, exist_ok=True)
    for month, ents in move.items():
        ap_ = os.path.join(d, f"{prefix}-{month}.md")
        if os.path.exists(ap_):
            h, old = split(open(ap_, encoding="utf-8").read())
            seen = {e[0] + e[2][:200] for e in old}
            ents = old + [e for e in ents if e[0] + e[2][:200] not in seen]
        else:
            who = prefix.replace("from-", "from ")
            h = (f'---\ntype: agent-log\ntitle: "Pokémon TCG — archived messages {who}, {month}"\n'
                 f"tags: [pokemon-tcg, watchlist]\n---\n# Archived messages {who} — {month}\n\n"
                 "Rotated out of the active file (Resolved and older than 2 days). "
                 "Read-only archive, **newest first**.\n\n<!-- entries below -->")
        write_if_changed(ap_, join(h, ents))
    write_if_changed(path, join(head, keep))


if __name__ == "__main__":
    main()
