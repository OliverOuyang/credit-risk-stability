"""Per vintage: loans moved out of the main sample as assisted that were already bad before the first relief flag.
Aggregates only. target.label rules with the pre-MULT-666 assistance rule (every flagged loan moved out)."""
from pathlib import Path
import sys

import pandas as pd

from crs.target import ORIG_COLS, PERF_COLS, ROOT, label, load_cfg, read_pipe

COUNTS = ["bads_main", "assisted_bads", "bad_before_assist", "bad_same_month"]


def classify(orig, perf, cfg):
    """label() output plus bad_before_assist / bad_same_month (0/1), for non-excluded loans."""
    # The audit counts what the old rule moved out; under the new one bad-before loans would be counted twice.
    cfg = {**cfg, "assistance": {**cfg["assistance"], "only_if_not_after_first_bad": False}}
    lab = label(orig, perf, cfg)
    lab = lab[lab["excluded"] == 0].set_index("loan_id")
    age = pd.to_numeric(perf["loan_age"], errors="coerce")
    p = perf.assign(loan_age=age)[age.between(1, cfg["performance_months"])]
    rule, flag = cfg["bad_if_any_in_window"], cfg["assistance"]["flag_if_any_in_window"]
    bad = ((pd.to_numeric(p["dlq"], errors="coerce") >= rule["delinquency_status_min"])
           | p["dlq"].isin(rule["delinquency_status_codes"]) | p["zbc"].isin(rule["zero_balance_codes"]))
    assisted = (p["assistance"].isin(flag["borrower_assistance_plan"])
                | p["disaster"].isin(flag["delinquency_due_to_disaster"])
                | p["deferral"].isin(flag["payment_deferral_flag"]))
    first = lambda m: p[m].groupby("loan_id")["loan_age"].min().reindex(lab.index)
    b, a = first(bad), first(assisted)
    # Comparisons with NaN (never bad / never assisted) are False.
    return lab.assign(bad_before_assist=(b < a).astype(int), bad_same_month=(b == a).astype(int))


def summarize(loans):
    """One row per vintage plus a total row."""
    t = loans.assign(bads_main=loans["bad"] * (1 - loans["assisted"]), assisted_bads=loans["bad"] * loans["assisted"])
    t = t.groupby("vintage_year")[COUNTS].sum()
    t.loc["合计"] = t.sum()
    t["share"] = t["bad_before_assist"] / (t["bads_main"] + t["bad_before_assist"])
    return t.rename_axis("vintage").reset_index()


def audit(raw_dir):
    cfg = load_cfg("target")
    parts = []
    for orig_path in sorted(Path(raw_dir).rglob("sample_orig_*.txt")):
        perf_path = orig_path.with_name(orig_path.name.replace("_orig_", "_perf_"))
        parts.append(classify(read_pipe(orig_path, ORIG_COLS), read_pipe(perf_path, PERF_COLS), cfg))
    return summarize(pd.concat(parts))


if __name__ == "__main__":
    t = audit(sys.argv[1] if len(sys.argv) > 1 else ROOT / "data" / "raw")
    t["share"] = t["share"].map(lambda x: "-" if pd.isna(x) else f"{x:.1%}")
    print(t.to_markdown(index=False))
