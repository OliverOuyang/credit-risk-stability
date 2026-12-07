"""Data health: hand-made loans through the label rules; frames vs the committed per-vintage table
(docs/bad_counts_raw.md); duplicate and malformed loan ids; missing rates and value ranges; raw row counts; loans filed under another year."""
import re
from pathlib import Path

import pandas as pd

from checks import dmw
from checks.common import ROOT, load_yaml
from crs.frame import segment_of
from crs.target import ORIG_COLS, id_year, label, read_pipe

FRAMES = ("data/interim/model_frame.parquet", "data/interim/stability_frame.parquet")


def ym(m):
    """Month index (year*12 + month-1) -> 'YYYYMM'."""
    return f"{m // 12}{m % 12 + 1:02d}"


def label_cases(cfg):
    """(loan, first_payment_date, perf rows [(age, dlq, zbc, assistance, disaster, deferral)], expected).
    expected None = censored (dropped); else (bad, excluded, assisted). Built from target.yaml's cutoff and
    window so each case sits on the boundary it tests; the expected values are what the definition means."""
    n = cfg["performance_months"]
    c = int(cfg["censoring"]["performance_cutoff"].replace("-", "")[:4]) * 12 \
        + int(cfg["censoring"]["performance_cutoff"].replace("-", "")[4:6]) - 1
    last_kept = ym(c - n + 1)                      # first payment + n-1 months == cutoff
    lid = lambda i: "F10Q1" + f"{i:07d}"           # built here so the file holds no loan id
    return [
        ("90+ dpd in the last window month", lid(1), "201003", [(n, "3", None, None, None, None)], (1, 0, 0)),
        ("90+ dpd one month after the window", lid(2), "201003", [(n + 1, "3", None, None, None, None)], (0, 0, 0)),
        ("60 dpd only", lid(3), "201003", [(6, "2", None, None, None, None)], (0, 0, 0)),
        ("prepaid early: good, kept", lid(4), "201003", [(3, "0", None, None, None, None),
                                                         (6, "0", "01", None, None, None)], (0, 0, 0)),
        ("prepaid after a 90+ spell: still bad", lid(5), "201003", [(4, "3", None, None, None, None),
                                                                    (8, "0", "01", None, None, None)], (1, 0, 0)),
        ("REO acquisition", lid(6), "201003", [(10, "RA", None, None, None, None)], (1, 0, 0)),
        ("short sale", lid(7), "201003", [(11, "0", "03", None, None, None)], (1, 0, 0)),
        ("forbearance in the same month as 90+: assisted", lid(8), "201003", [(8, "3", None, "F", None, None)], (1, 0, 1)),
        # Forbearance only flags a loan if it starts before the first 90+ event or in the same month (MULT-657).
        ("forbearance after a 90+ spell: counted bad, not assisted", lid(25), "201003",
         [(4, "3", None, None, None, None), (8, "3", None, "F", None, None)], (1, 0, 0)),
        ("forbearance before a 90+ spell: assisted", lid(26), "201003",
         [(3, "0", None, "F", None, None), (8, "3", None, None, None, None)], (1, 0, 1)),
        ("disaster flag after a 90+ spell: counted bad, not assisted", lid(27), "201003",
         [(4, "3", None, None, None, None), (8, "0", None, None, "Y", None)], (1, 0, 0)),
        ("disaster flag in window", lid(9), "201003", [(8, "0", None, None, "Y", None)], (0, 0, 1)),
        ("forbearance after the window: not assisted", lid(10), "201003",
         [(n + 2, "0", None, "F", None, None)], (0, 0, 0)),
        ("repayment plan / deferral: not assisted", lid(11), "201003",
         [(9, "1", None, "R", None, "Y")], (0, 0, 0)),
        ("defect (ZBC 96) in window: excluded", lid(12), "201003", [(5, "0", "96", None, None, None)], (0, 1, 0)),
        # A defect / XX only drops the loan if it comes before the first 90+ event; same month or later counts bad (MULT-526).
        ("defect after a 90+ spell: counted bad", lid(16), "201003", [(4, "3", None, None, None, None),
                                                                        (10, "0", "96", None, None, None)], (1, 0, 0)),
        ("defect in the same month as 90+: counted bad", lid(21), "201003", [(5, "3", "96", None, None, None)], (1, 0, 0)),
        ("status XX after a 90+ spell: counted bad", lid(22), "201003", [(4, "3", None, None, None, None),
                                                                           (6, "XX", None, None, None, None)], (1, 0, 0)),
        ("defect before a 90+ spell: excluded", lid(23), "201003", [(3, "0", "96", None, None, None),
                                                                      (8, "3", None, None, None, None)], (1, 1, 0)),
        ("status XX before a 90+ spell: excluded", lid(24), "201003", [(3, "XX", None, None, None, None),
                                                                         (8, "3", None, None, None, None)], (1, 1, 0)),
        ("REO acquisition one month after the window", lid(17), "201003",
         [(n + 1, "RA", None, None, None, None)], (0, 0, 0)),
        ("short sale one month after the window", lid(18), "201003", [(n + 1, "0", "03", None, None, None)], (0, 0, 0)),
        ("two-digit delinquency status 10", lid(19), "201003", [(7, "10", None, None, None, None)], (1, 0, 0)),
        # Pins current behaviour: a loan with no performance row inside the window is kept as good.
        ("no performance record in window: good", lid(20), "201003", [(n + 3, "0", None, None, None, None)], (0, 0, 0)),
        ("status not available: excluded", lid(13), "201003", [(5, "XX", None, None, None, None)], (0, 1, 0)),
        ("window ends exactly at cutoff: kept", lid(14), last_kept, [(1, "0", None, None, None, None)], (0, 0, 0)),
        ("window ends one month after cutoff: censored", lid(15), ym(c - n + 2),
         [(1, "0", None, None, None, None)], None),
    ]


def check_labels(cfg):
    cases = label_cases(cfg)
    orig = pd.DataFrame({"loan_id": [x[1] for x in cases], "first_payment_date": [x[2] for x in cases]})
    perf = pd.DataFrame([dict(loan_id=x[1], period="", loan_age=str(a), dlq=d, zbc=z, assistance=s,
                              disaster=dis, deferral=dfr) for x in cases for a, d, z, s, dis, dfr in x[3]])
    out = label(orig, perf, cfg).set_index("loan_id")
    v = []
    for name, lid, _, _, want in cases:
        got = None if lid not in out.index else tuple(int(out.at[lid, k]) for k in ("bad", "excluded", "assisted"))
        if got != want:
            v.append(f"label rule '{name}': got (bad, excluded, assisted) {got}, expected {want}")
    return v


def committed_table(root):
    p = Path(root) / "docs" / "bad_counts_raw.md"
    lines = [ln for ln in p.read_text().splitlines() if ln.startswith("|")] if p.exists() else []
    if len(lines) < 3:
        return None
    split = lambda ln: [c.strip() for c in ln.strip("|").split("|")]
    return pd.DataFrame([split(ln) for ln in lines[2:]], columns=split(lines[0])).astype(int).set_index("vintage")


def expected_years(root, name, table):
    """Vintages a frame must hold: model frame = years of the train/valid/test segments; stability frame =
    every year the table has main-sample loans. shortcut: whole years; if a segment boundary stops being
    a year end (test ends 2024Q2 only because later loans are censored), reconcile by quarter instead."""
    if name.endswith("model_frame.parquet"):
        segs = load_yaml(root, "split")["segments"].values()
        return {y for s in segs for y in range(int(s["start"][:4]), int(s["end"][:4]) + 1)}
    return set(table.index[table["loans_main"] > 0]) if table is not None else set()


def check_frame(name, frame, table, cfg, features, expected=()):
    v = []
    for y in sorted(set(expected) - set(frame["vintage_year"].unique())):
        v.append(f"{name}: vintage {y} missing entirely (expected from config / docs/bad_counts_raw.md)")
    dup = frame["loan_id"][frame["loan_id"].duplicated()]
    if len(dup):
        v.append(f"{name}: {len(dup)} duplicate loan ids, e.g. {dup.iloc[0]}")
    bad_id = frame["loan_id"][~frame["loan_id"].str.match(features["loan_id_regex"])]
    if len(bad_id):
        v.append(f"{name}: {len(bad_id)} loan ids not matching {features['loan_id_regex']}")
    if table is not None:
        g = frame.assign(main=frame["assisted"] == 0, main_bad=(frame["assisted"] == 0) & (frame["bad"] == 1))
        got = g.groupby("vintage_year").agg(loans_main=("main", "sum"), bads_main=("main_bad", "sum"),
                                            bads_incl_assisted=("bad", "sum"))
        for y, r in got.iterrows():
            if y not in table.index:
                v.append(f"{name}: vintage {y} not in docs/bad_counts_raw.md")
                continue
            for k in got.columns:
                if int(r[k]) != table.at[y, k]:
                    v.append(f"{name}: vintage {y} {k} {int(r[k])}, docs/bad_counts_raw.md says {table.at[y, k]}")
    for c, (lo, hi) in cfg["ranges"].items():
        if c not in frame:
            v.append(f"{name}: range-checked column {c} missing from the frame")
            continue
        x = frame[c].dropna()
        out = x[(x < lo) | (x > hi)]
        if len(out):
            v.append(f"{name}: {c} has {len(out)} values outside [{lo}, {hi}], e.g. {out.iloc[0]}")
    off = frame["original_upb"].dropna() % cfg["upb_multiple"] != 0
    if off.any():
        v.append(f"{name}: original_upb has {int(off.sum())} values not a multiple of {cfg['upb_multiple']}")
    use = [f["name"] for f in features["origination"] if f.get("use")]
    for c in use:
        if c not in frame:
            v.append(f"{name}: feature {c} missing from the frame")
            continue
        miss = frame[c].isna() | (frame[c].astype(str) == "_blank")  # categorical blanks are "_blank" (frame.py)
        limit = cfg["max_missing"].get(c, cfg["max_missing"]["default"])
        if miss.mean() > limit:
            v.append(f"{name}: {c} missing {miss.mean():.2%} > {limit:.0%}")
    return v


def check_raw(raw_dir, table):
    """Raw origination rows per vintage vs the table's loans_raw (catches a stale table or a changed download)."""
    files = sorted(Path(raw_dir).rglob("sample_orig_*.txt"))
    if not files or table is None:
        return []
    ids = pd.concat([read_pipe(f, {k: v for k, v in ORIG_COLS.items() if v == "loan_id"})["loan_id"] for f in files])
    got = id_year(ids).value_counts()
    want = table["loans_raw"]
    return [f"raw files: vintage {y} has {got.get(y, 0)} origination rows, docs/bad_counts_raw.md says "
            f"{want.get(y, 0)}" for y in sorted(set(got.index) | set(want.index)) if got.get(y, 0) != want.get(y, 0)]


def check_cross_year(raw_dir, segs):
    """frame.py reads only the sample_YYYY folders of a segment's own years, so a loan of the segment sitting in
    any other year's folder would be silently missed. segs: {name: {start, end}} quarters."""
    v = []
    for f in sorted(Path(raw_dir).rglob("sample_orig_*.txt")):
        y = int(f.stem[-4:])
        ids = read_pipe(f, {k: c for k, c in ORIG_COLS.items() if c == "loan_id"})["loan_id"]
        for name, s in segs.items():
            if not int(s["start"][:4]) <= y <= int(s["end"][:4]):
                n = int(segment_of(ids, {name: s}).notna().sum())
                if n:
                    v.append(f"raw files: {n} loans of segment {name} sit in sample_{y}, which frame.py does not read for it")
    return v


def run(root=ROOT, frames=None, raw_dir=None):
    root = Path(root)
    cfg, target, features = load_yaml(root, "data_checks"), load_yaml(root, "target"), load_yaml(root, "features")
    table = committed_table(root)
    v = check_labels(target)
    if table is None:
        v.append("docs/bad_counts_raw.md missing or empty (make bad-counts)")
    if frames is None:
        frames = {f: pd.read_parquet(root / f) for f in FRAMES if (root / f).exists()}
    if not frames:
        dmw.skip("no frames in data/interim: frame reconciliation, ranges, missing rates")
    for name, frame in frames.items():
        print(f"[data] {name}: {len(frame)} rows checked")
        v += check_frame(name, frame, table, cfg, features, expected_years(root, name, table))
    raw = Path(raw_dir) if raw_dir else root / "data" / "raw"
    if raw.exists():
        v += check_raw(raw, table)
        segs = {**load_yaml(root, "split")["segments"], "stability span": load_yaml(root, "stability")["span"]}
        v += check_cross_year(raw, segs)
    else:
        dmw.skip("data/raw absent: raw row counts")
    return v


if __name__ == "__main__":
    dmw.finish("data", run())
