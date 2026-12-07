"""Line and bar charts for the one-page HTML overviews (shared by stability_overview.py and business_overview.py)."""
from overview_tpl import E, svg


def pct(x, d=1):
    return f"{x * 100:.{d}f}%"


def yr(y):
    return "2024上半年" if y == "2024" else y


def chart(label, xs, series, lo, hi, ticks, fmt, bands=(), hlines=(), w=760, h=300, every=1):
    """Line chart. series = [(name, color, values, dashed)]; None values break the line."""
    L, R, T, B = 58, 150, 18, 34
    pw, ph = w - L - R, h - T - B
    X = lambda i: L + pw * i / max(len(xs) - 1, 1)
    Y = lambda v: T + ph * (1 - (min(max(v, lo), hi) - lo) / (hi - lo))
    out = ""
    for a, b, t in bands:  # shaded periods
        x0, x1 = X(a) - pw / max(len(xs) - 1, 1) / 2, X(b) + pw / max(len(xs) - 1, 1) / 2
        out += f'<rect x="{x0:.1f}" y="{T}" width="{x1 - x0:.1f}" height="{ph}" fill="var(--wash)"/>'
        out += f'<text x="{(x0 + x1) / 2:.1f}" y="{T + 14}" class="c s">{E(t)}</text>'
    for v in ticks:
        out += f'<line x1="{L}" x2="{L + pw}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="var(--line)"/>'
        out += f'<text x="{L - 8}" y="{Y(v) + 4:.1f}" class="s" style="text-anchor:end">{fmt(v)}</text>'
    for v, t, col in hlines:
        out += f'<line x1="{L}" x2="{L + pw}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{col}" stroke-dasharray="6 4"/>'
        out += f'<text x="{L + pw + 6}" y="{Y(v) + 4:.1f}" class="s" style="fill:{col}">{E(t)}</text>'
    for i, x in enumerate(xs):
        if i % every == 0:
            out += f'<text x="{X(i):.1f}" y="{h - 12}" class="c s">{E(x)}</text>'
    ends = []
    for name, col, vals, dash in series:
        pts, seg = [], []
        for i, v in enumerate(vals):
            if v is None:
                if seg:
                    pts.append(seg)
                seg = []
            else:
                seg.append((X(i), Y(v)))
        if seg:
            pts.append(seg)
        for sgm in pts:
            d = " ".join(f"{'M' if k == 0 else 'L'}{x:.1f} {y:.1f}" for k, (x, y) in enumerate(sgm))
            out += (f'<path d="{d}" fill="none" stroke="{col}" stroke-width="2.4"'
                    f'{" stroke-dasharray=\"7 4\"" if dash else ""}/>')
            if len(xs) <= 12:
                out += "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.2" fill="{col}"/>' for x, y in sgm)
        last = [(i, v) for i, v in enumerate(vals) if v is not None][-1]
        ends.append([Y(last[1]), name, col])
    ends.sort()
    for k in range(1, len(ends)):  # keep end labels apart
        ends[k][0] = max(ends[k][0], ends[k - 1][0] + 15)
    if ends and ends[-1][0] > T + ph:  # pushed below the plot: stack upwards from the bottom instead
        ends[-1][0] = T + ph
        for k in range(len(ends) - 2, -1, -1):
            ends[k][0] = min(ends[k][0], ends[k + 1][0] - 15)
    out += "".join(f'<text x="{L + pw + 8}" y="{y + 4:.1f}" style="fill:{col};font-weight:600">{E(n)}</text>'
                   for y, n, col in ends)
    return svg(w, h, label, out)


def bars(label, xs, groups, lo, hi, ticks, fmt, w=760, h=270, errs=None, hlines=()):
    """Grouped bars from 0 (or lo when lo >= 0). groups = [(name, color, values)];
    errs = per-group [(low, high)] interval whiskers; hlines = [(value, text, color)]."""
    L, R, T, B = 58, 150, 18, 34
    pw, ph = w - L - R, h - T - B
    Y = lambda v: T + ph * (1 - (v - lo) / (hi - lo))
    out = ""
    for v in ticks:
        out += f'<line x1="{L}" x2="{L + pw}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="var(--line)"/>'
        out += f'<text x="{L - 8}" y="{Y(v) + 4:.1f}" class="s" style="text-anchor:end">{fmt(v)}</text>'
    for v, t, col in hlines:
        out += f'<line x1="{L}" x2="{L + pw}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{col}" stroke-dasharray="6 4"/>'
        out += f'<text x="{L + pw + 6}" y="{Y(v) + 4:.1f}" class="s" style="fill:{col}">{E(t)}</text>'
    slot = pw / len(xs)
    bw = slot * 0.8 / len(groups)
    for i, x in enumerate(xs):
        for j, (_, col, vals) in enumerate(groups):
            x0 = L + slot * i + slot * 0.1 + bw * j
            base = Y(max(lo, 0))
            top, bot = min(Y(vals[i]), base), max(Y(vals[i]), base)
            out += f'<rect x="{x0:.1f}" y="{top:.1f}" width="{bw - 2:.1f}" height="{bot - top:.1f}" fill="{col}" rx="2"/>'
            if errs:
                a, b = errs[j][i]
                xc = x0 + (bw - 2) / 2
                out += (f'<path d="M{xc:.1f} {Y(a):.1f}V{Y(b):.1f}M{xc - 5:.1f} {Y(a):.1f}H{xc + 5:.1f}'
                        f'M{xc - 5:.1f} {Y(b):.1f}H{xc + 5:.1f}" stroke="var(--ink)" stroke-width="1.4" fill="none"/>')
        out += f'<text x="{L + slot * (i + .5):.1f}" y="{h - 12}" class="c s">{E(x)}</text>'
    for j, (name, col, _) in enumerate(groups):
        out += f'<rect x="{L + pw + 10}" y="{T + 22 * j}" width="12" height="12" fill="{col}" rx="2"/>'
        out += f'<text x="{L + pw + 28}" y="{T + 22 * j + 11}" style="fill:{col};font-weight:600">{E(name)}</text>'
    return svg(w, h, label, out)
