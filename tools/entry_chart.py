"""Cards by the day they entered the collection (chart on the activity page).

counts(cards) -> {initial, new_total, moved_total, days: [(date, new, moved)]}
  initial  cards that came with their album's first photos (no `added` of their own): shown as a number, not as a bar
  new      cards added on their own (`added`), not moved in
  moved    cards moved in from another album (`added_note` starts with "moved from ")
svg(c)  -> one stacked-column SVG (static, no script; colours follow the page's light/dark scheme through CSS variables with fallbacks)
md_table(c) -> markdown table of the same numbers
"""
import datetime
import html


def counts(cards):
    initial = 0
    new, moved = {}, {}
    for c in cards:
        if c.get("slot_type") != "card":
            continue
        d = c.get("added_individually")
        if not d:
            initial += 1
        elif str(c.get("added_note") or "").startswith("moved from "):
            moved[d] = moved.get(d, 0) + 1
        else:
            new[d] = new.get(d, 0) + 1
    days = sorted(set(new) | set(moved))
    return dict(initial=initial, new_total=sum(new.values()), moved_total=sum(moved.values()),
                days=[(d, new.get(d, 0), moved.get(d, 0)) for d in days])


def filled(days):
    """Every calendar day from the first to the last date, with 0/0 for days nothing was added (so quiet days show as gaps)."""
    if not days:
        return []
    have = {d: (n, m) for d, n, m in days}
    a = datetime.date.fromisoformat(days[0][0])
    b = datetime.date.fromisoformat(days[-1][0])
    out = []
    while a <= b:
        k = a.isoformat()
        out.append((k,) + have.get(k, (0, 0)))
        a += datetime.timedelta(days=1)
    return out


def svg(c):
    days = filled(c["days"])
    if not days:
        return ""
    W, H, L, R, T, B = 760, 330, 44, 12, 14, 62
    mx = max(n + m for _, n, m in days)
    step = 10 if mx > 40 else 5 if mx > 15 else 2
    top = ((mx + step - 1) // step) * step
    pw, ph = W - L - R, H - T - B
    bw = min(34, pw / len(days) * 0.7)
    lab = max(1, -(-len(days) // 45))  # label every Nth day when there are many
    out = [f'<svg class="entry-chart" viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Cards added per day, new versus moved in from another album" xmlns="http://www.w3.org/2000/svg" font-family="sans-serif" font-size="11">',
           f'<title>Cards added per day since {days[0][0]}</title>']
    for v in range(0, top + 1, step):
        y = T + ph - ph * v / top
        out.append(f'<line x1="{L}" x2="{W-R}" y1="{y:.1f}" y2="{y:.1f}" stroke="#8887" stroke-width="0.6"/><text x="{L-6}" y="{y+4:.1f}" text-anchor="end" fill="#888">{v}</text>')
    for i, (d, n, m) in enumerate(days):
        cx = L + pw * (i + 0.5) / len(days)
        y0 = T + ph
        for val, col, name in ((n, "#2a78d6", "new"), (m, "#eb6834", "moved in")):
            if not val:
                continue
            h = ph * val / top
            y0 -= h
            out.append(f'<rect x="{cx-bw/2:.1f}" y="{y0:.1f}" width="{bw:.1f}" height="{h:.1f}" rx="2" fill="{col}"><title>{html.escape(d)}: {val} {name}</title></rect>')
        if n + m:
            out.append(f'<text x="{cx:.1f}" y="{T+ph-ph*(n+m)/top-4:.1f}" text-anchor="middle" fill="#888">{n+m}</text>')
        if i % lab == 0:
            out.append(f'<text transform="translate({cx:.1f} {T+ph+8}) rotate(-60)" text-anchor="end" fill="#888">{html.escape(d[5:])}</text>')
    lx = L
    for col, name in (("#2a78d6", "New to the collection"), ("#eb6834", "Moved in from another album")):
        out.append(f'<rect x="{lx}" y="{H-14}" width="10" height="10" rx="2" fill="{col}"/><text x="{lx+14}" y="{H-5}" fill="#888">{name}</text>')
        lx += 190
    out.append("</svg>")
    return "".join(out)


def md_table(c):
    rows = ["| Date | New | Moved in | Total |", "|---|---:|---:|---:|"]
    for d, n, m in reversed(c["days"]):
        rows.append(f"| {d} | {n} | {m} | {n+m} |")
    return "\n".join(rows)


def intro(c):
    return (f"{c['initial']} cards came with their albums' first photos; since then {c['new_total']} were added on their own "
            f"and {c['moved_total']} moved in from another album.")
