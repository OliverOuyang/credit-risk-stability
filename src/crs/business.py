"""Business conclusions (MULT-418): champion / challenger at equal bad rate, cutoff counterfactual, marginal bands,
DTI affordability. Funded loans only, so every cutoff tightens today's book (config/business.yaml).
Needs both frames and outputs/metrics.json. Writes outputs/business.json, app/data/agg/approval_quarterly.csv and
reports/figures/business_*.png."""
import json

import numpy as np
import pandas as pd

from checks import dmw
from crs.frame import loan_quarter_index
from crs.model import R, auc_ks, features, fit_lightgbm, fit_scorecard, interval, segments
from crs.stability import MODELS, fit_both, quarter_label
from crs.target import PIPELINE_CONFIG, ROOT, load_cfg

EDGE_COLS = ["classic_fico", "original_dti", "original_ltv", "original_interest_rate"]


def bad_curve(y, s, order=None):
    """Bad rate among the k lowest-PD loans, k = 1..n (approve the safest first)."""
    o = np.argsort(s, kind="stable") if order is None else order
    return np.cumsum(y[o]) / np.arange(1, len(y) + 1)


def equal_bad_rate(cc, cl, a):
    """At approval rate a: champion bad rate, challenger approval at that bad rate, challenger bad rate at a."""
    n = len(cc)
    k = max(1, int(round(a * n)))
    ok = np.flatnonzero(cl <= cc[k - 1])
    return {"champion_bad_rate": cc[k - 1], "approval_lift": (ok.max() + 1 if len(ok) else 0) / n - k / n,
            "bad_rate_cut": cc[k - 1] - cl[k - 1]}


def swap(y, o_champ, o_chal, a):
    """Swap sets at the same approval rate: approved by one model only (o_*: loans sorted by PD)."""
    k = max(1, int(round(a * len(y))))
    A, B = np.zeros(len(y), bool), np.zeros(len(y), bool)
    A[o_champ[:k]] = True
    B[o_chal[:k]] = True
    sin, sout = B & ~A, A & ~B
    return {"swap_share": sin.mean(), "swap_in_bad_rate": y[sin].mean(), "swap_out_bad_rate": y[sout].mean()}


def band_labels(cfg):
    cuts = cfg["dti"]["bands"]
    return [f"le{cuts[0]}"] + [f"{a}_{b}" for a, b in zip(cuts, cuts[1:])] + [f"gt{cuts[-1]}"]


def dti_band(dti, cfg):
    cuts = cfg["dti"]["bands"]
    lab = np.array(band_labels(cfg), dtype=object)
    out = lab[np.searchsorted(cuts, dti.to_numpy(), side="left")]  # side=left: 43 falls in 36_43 (<= cut point)
    out[dti.isna().to_numpy()] = "missing"
    return out


def segment_stats(y, p, band, grid, cfg):
    """Point estimates for one test segment; p: model -> PD (champion, challenger, *_no_dti)."""
    c, ch = cfg["champion"], cfg["challenger"]
    o = {m: np.argsort(s, kind="stable") for m, s in p.items()}
    cur = {m: bad_curve(y, p[m], o[m]) for m in p}
    out = {f"a{round(a * 100)}": {**equal_bad_rate(cur[c], cur[ch], a), **swap(y, o[c], o[ch], a),
                                  "dti_lift": equal_bad_rate(cur[f"{c}_no_dti"], cur[c], a)["approval_lift"]}
           for a in grid}
    for m in MODELS:
        out[f"auc_{m}"] = auc_ks(y, p[m])[0]
        out[f"dti_auc_gain_{m}"] = out[f"auc_{m}"] - auc_ks(y, p[f"{m}_no_dti"])[0]
    # Residual DTI signal: observed / expected bads per DTI band under the no-DTI champion, over the segment O/E.
    e = p[f"{c}_no_dti"]
    oe = y.sum() / e.sum()
    for b in band_labels(cfg):
        i = band == b
        out[f"dti_rel_oe_{b}"] = (y[i].sum() / e[i].sum()) / oe
    return out


def segment_block(y, p, band, grid, cfg, rng):
    est = segment_stats(y, p, band, grid, cfg)
    boot = []
    for _ in range(cfg["bootstrap_reps"]):
        i = rng.integers(0, len(y), len(y))
        boot.append(segment_stats(y[i], {m: s[i] for m, s in p.items()}, band[i], grid, cfg))
    level = load_cfg("model")["evaluation"]["ci_level"]

    def walk(e, bs):
        return {k: walk(v, [b[k] for b in bs]) if isinstance(v, dict) else interval(float(v), [b[k] for b in bs], level)
                for k, v in e.items()}
    out = walk(est, boot)
    out["sample"] = {"loans": len(y), "bads": int(y.sum()), "bad_rate": round(float(y.mean()), R)}
    out["dti_share"] = {b: round(float((band == b).mean()), R) for b in np.unique(band)}
    out["dti_bad_rate"] = {b: round(float(y[band == b].mean()), R) for b in np.unique(band)}
    return out


def edge(d, p, cfg, rng):
    """Marginal bands of the champion at the policy approval rate, ranked within the test segment."""
    a, w = cfg["cutoff"]["approval_target"], cfg["edge_width"]
    r = pd.Series(p).rank(method="first", pct=True).to_numpy()
    level = load_cfg("model")["evaluation"]["ci_level"]
    bands = {"approved": r <= a, "just_approved": (r > a - w) & (r <= a), "just_declined": (r > a) & (r <= a + w),
             "declined": r > a}
    out = {}
    y = d["bad"].to_numpy()
    for k, i in bands.items():
        yb = y[i]
        boot = [yb[rng.integers(0, len(yb), len(yb))].mean() for _ in range(cfg["bootstrap_reps"])]
        out[k] = {"loans": int(i.sum()), "bad_rate": interval(float(yb.mean()), boot, level),
                  **{c: round(float(d.loc[i, c].mean()), R) for c in EDGE_COLS}}
    out["bads_caught_share"] = round(float(y[bands["declined"]].sum() / y.sum()), R)
    return out


def approval(wide, pd_all, cutoff, cfg):
    """Per quarter: approval rate under the fixed PD cutoff (set on valid) and under a cutoff re-anchored each
    year to the approval_target quantile of the previous year's applications (no labels needed); bad rates of the
    approved and declined main-sample loans."""
    a = cfg["cutoff"]["approval_target"]
    rows = []
    for qi, d in wide.groupby("qi"):
        main = d.assisted.to_numpy() == 0
        y = d["bad"].to_numpy()
        r = {"quarter": quarter_label(qi), "segment": d["segment"].iat[0], "n": len(d)}
        prev = wide.vintage_year == qi // 4 - 1
        for m in MODELS:
            p = pd_all[m][d.index].to_numpy()
            ok = p <= cutoff[m]
            r[f"approval_fixed_{m}"] = round(float(ok.mean()), R)
            r[f"approved_bad_rate_{m}"] = round(float(y[ok & main].mean()), R)
            r[f"declined_bad_rate_{m}"] = round(float(y[~ok & main].mean()), R) if (~ok & main).any() else None
            r[f"approval_reanchored_{m}"] = (round(float((p <= np.quantile(pd_all[m][prev], a)).mean()), R)
                                             if prev.any() else None)
        rows.append(r)
    return pd.DataFrame(rows)


def annual_approval(wide, pd_all, cutoff, cfg):
    a, out = cfg["cutoff"]["approval_target"], {}
    test = wide[wide.segment == "test"]
    for y, d in test.groupby("vintage_year"):
        main = d.assisted == 0
        res = {}
        for m in MODELS:
            p = pd_all[m][d.index]
            re = p <= np.quantile(pd_all[m][wide.vintage_year == y - 1], a)
            fx = p <= cutoff[m]
            res[m] = {"fixed": round(float(fx.mean()), R), "reanchored": round(float(re.mean()), R),
                      "fixed_approved_bad_rate": round(float(d.bad[fx & main].mean()), R),
                      "reanchored_approved_bad_rate": round(float(d.bad[re & main].mean()), R)}
        res["bad_rate"] = round(float(d.bad[main].mean()), R)
        out[str(y)] = res
    return out


def figures(test_y, p, q, cfg, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    color = {"scorecard": "#2563eb", "lightgbm": "#ea580c", "scorecard_no_dti": "#93c5fd"}
    fig, ax = plt.subplots(figsize=(6.4, 4))
    n = len(test_y)
    x = np.arange(1, n + 1) / n
    keep = x >= 0.5
    for m in color:
        ax.plot(x[keep], bad_curve(test_y, p[m])[keep], color=color[m], label=m)
    ax.axvline(cfg["cutoff"]["approval_target"], ls=":", color="grey")
    ax.set_xlabel("approval rate (share of today's funded book kept)")
    ax.set_ylabel("bad rate of approved loans")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path / "business_tradeoff.png", dpi=120)

    fig, ax = plt.subplots(figsize=(10, 3.6))
    t = np.arange(len(q))
    for m in MODELS:
        ax.plot(t, q[f"approval_fixed_{m}"], "-", color=color[m], label=f"{m}: fixed PD cutoff (set on 2013-2014)")
        ax.plot(t, q[f"approval_reanchored_{m}"].astype(float), "--", color=color[m], alpha=0.7,
                label=f"{m}: re-anchored to last year's applications")
    ax.axhline(cfg["cutoff"]["approval_target"], ls=":", color="grey")
    ticks = [i for i, s in enumerate(q.quarter) if s.endswith("Q1") and int(s[:4]) % 2 == 1]
    ax.set_xticks(ticks, [q.quarter[i][:4] for i in ticks], fontsize=8)
    ax.set_ylabel("approval rate")
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(path / "business_approval.png", dpi=120)


def main():
    cfg, mcfg = load_cfg("business"), load_cfg("model")
    seed = load_cfg("repro")["seed"]
    rng = np.random.default_rng(seed)
    mf = pd.read_parquet(ROOT / "data" / "interim" / "model_frame.parquet")
    wide = pd.read_parquet(ROOT / "data" / "interim" / "stability_frame.parquet")
    wide["qi"] = loan_quarter_index(wide["loan_id"])
    m_main = mf[mf.assisted == 0]
    train, valid = m_main[m_main.segment == "train"], m_main[m_main.segment == "valid"]
    fixed, _ = fit_both(train, valid, mcfg, seed)
    no_dti = [f for f in features() if f != "original_dti"]
    fixed["scorecard_no_dti"] = fit_scorecard(train, mcfg, no_dti)[0]
    fixed["lightgbm_no_dti"] = fit_lightgbm(train, valid, mcfg, seed, no_dti)[0]

    metrics = json.loads((ROOT / "outputs" / "metrics.json").read_text())
    segs = {k: m_main[v] for k, v in segments(m_main).items() if k not in ("train", "valid")}
    for m in MODELS:  # refit must reproduce 2c exactly
        a = auc_ks(segs["test"]["bad"].to_numpy(), fixed[m](segs["test"]))[0]
        assert abs(a - metrics[m]["segments"]["test"]["auc"]["est"]) < 1e-5, (m, a)

    out = {"segments": {}}
    for name, d in segs.items():
        print(f"[business] {name}", flush=True)
        p = {m: f(d) for m, f in fixed.items()}
        band = dti_band(d["original_dti"], cfg)
        out["segments"][name] = segment_block(d["bad"].to_numpy(), p, band, cfg["approval_grid"], cfg, rng)
    test = segs["test"]
    out["edge"] = edge(test, fixed[cfg["champion"]](test), cfg, rng)

    pd_all = {m: pd.Series(fixed[m](wide), index=wide.index) for m in MODELS}
    val_all = wide.segment == "valid"
    cutoff = {m: float(np.quantile(pd_all[m][val_all], cfg["cutoff"]["approval_target"])) for m in MODELS}
    out["cutoff_pd"] = {m: round(v, R) for m, v in cutoff.items()}
    out["approval_annual"] = annual_approval(wide, pd_all, cutoff, cfg)
    q = approval(wide, pd_all, cutoff, cfg)
    out["provenance"] = dmw.provenance(ROOT, seed, runs=1, config_names=PIPELINE_CONFIG + ["business"], code=["src"])
    (ROOT / "outputs" / "business.json").write_text(json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False))
    q.to_csv(ROOT / "app" / "data" / "agg" / "approval_quarterly.csv", index=False)
    figures(test["bad"].to_numpy(), {m: fixed[m](test) for m in ("scorecard", "lightgbm", "scorecard_no_dti")}, q,
            cfg, ROOT / "reports" / "figures")


if __name__ == "__main__":
    main()
