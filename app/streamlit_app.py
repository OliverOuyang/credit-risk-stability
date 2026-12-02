"""Stability monitoring dashboard (MULT-417).

Reads only aggregated tables in app/data/agg/, the rendered copy app/summary.md and two thresholds from config/.
No loan-level data. Run locally:
    uv run --with-requirements app/requirements.txt streamlit run app/streamlit_app.py --server.address 127.0.0.1
"""
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
import yaml

APP = Path(__file__).resolve().parent
ROOT = APP.parent
AGG = APP / "data" / "agg"

MODELS = {"scorecard": "WOE scorecard", "lightgbm": "LightGBM"}
COLORS = {"scorecard": "#2a78d6", "lightgbm": "#eb6834"}  # dataviz reference palette slots 1-2
INK, MUTED, GRID = "#0b0b0b", "#52514e", "#e6e5e1"
PERIOD_FILL = {"crisis": "#d9d8d3", "covid": "#ecebe7"}
SEGMENT_NAMES = {"train": "training", "valid": "validation", "test": "out-of-time test", "gap": "gap (unused)"}
PERIOD_NAMES = {"crisis": "2008 crisis vintages", "covid": "COVID forbearance vintages", "normal": "normal"}


# ---------------------------------------------------------------------------------------------------------------
@st.cache_data
def load():
    q = pd.read_csv(AGG / "quarterly.csv")
    a = pd.read_csv(AGG / "annual.csv")
    csi = pd.read_csv(AGG / "csi_quarterly.csv")
    q["t"] = pd.PeriodIndex(q["quarter"], freq="Q").to_timestamp()
    csi["t"] = pd.PeriodIndex(csi["quarter"], freq="Q").to_timestamp()
    return q, a, csi


@st.cache_data
def thresholds():
    consts = yaml.safe_load((ROOT / "config" / "constants_allowlist.yaml").read_text(encoding="utf-8"))["constants"]
    psi = next(c["values"] for c in consts if c.get("id") == "psi")
    stab = yaml.safe_load((ROOT / "config" / "stability.yaml").read_text(encoding="utf-8"))
    target = yaml.safe_load((ROOT / "config" / "target.yaml").read_text(encoding="utf-8"))
    model = yaml.safe_load((ROOT / "config" / "model.yaml").read_text(encoding="utf-8"))
    return {"psi_watch": psi[0], "psi_act": psi[1], "oe_band": stab["rules"]["oe_band"],
            "consecutive": stab["rules"]["consecutive_quarters"], "months": target["performance_months"],
            "ci": model["evaluation"]["ci_level"]}


def r1_fires(q, i, col, act, k):
    """R1 (reports/stability.md): PSI against the pre-deployment window above the act line for k consecutive
    quarters of the same deployment year. Mirrors the stability analysis; tests/test_app.py checks that both
    flag the same quarters."""
    if i - k + 1 < 0:
        return False
    w = q.iloc[i - k + 1:i + 1]
    return bool(w["quarter"].str[:4].nunique() == 1 and (w[col] > act).all())


def long_by_model(q, col):
    """quarterly.csv has one column per model (auc_scorecard, auc_lightgbm); reshape to one row per model."""
    out = []
    for m, name in MODELS.items():
        d = q[["quarter", "t", f"{col}_{m}"]].rename(columns={f"{col}_{m}": "value"})
        out.append(d.assign(model=name, key=m))
    return pd.concat(out, ignore_index=True)


def period_bands(q):
    g = q[q["period"] != "normal"].groupby("period")["t"].agg(["min", "max"]).reset_index()
    g["max"] = g["max"] + pd.offsets.QuarterEnd(0)
    g["label"] = g["period"].map(PERIOD_NAMES)
    g["fill"] = g["period"].map(PERIOD_FILL)
    return g


def base_layers(q, sel_t):
    bands = alt.Chart(period_bands(q)).mark_rect(opacity=0.6).encode(
        x="min:T", x2="max:T",
        fill=alt.Fill("fill:N", scale=None),  # own channel, so the series colour scale is not shared
        tooltip=[alt.Tooltip("label:N", title="Shaded")])
    rule = alt.Chart(pd.DataFrame({"t": [sel_t]})).mark_rule(color=INK, strokeDash=[2, 2]).encode(x="t:T")
    return bands, rule


def line_chart(q, d, sel_t, title, fmt, log=False, refs=()):
    color = alt.Color("model:N", scale=alt.Scale(domain=list(MODELS.values()), range=list(COLORS.values())),
                      legend=alt.Legend(orient="top", title=None))
    y = alt.Y("value:Q", title=None, axis=alt.Axis(format=fmt, gridColor=GRID),
              scale=alt.Scale(type="log") if log else alt.Scale(zero=False))
    hover = alt.selection_point(fields=["quarter"], nearest=True, on="pointerover", empty=False)
    lines = alt.Chart(d).mark_line(strokeWidth=2).encode(x=alt.X("t:T", title=None), y=y, color=color)
    pts = alt.Chart(d).mark_point(size=60, filled=True).encode(
        x="t:T", y=y, color=color,
        opacity=alt.condition(hover, alt.value(1), alt.value(0)),
        tooltip=[alt.Tooltip("quarter:N", title="Quarter"), alt.Tooltip("model:N", title="Model"),
                 alt.Tooltip("value:Q", title=title, format=fmt)]).add_params(hover)
    layers = list(base_layers(q, sel_t)) + [lines, pts]
    for v, label in refs:
        r = pd.DataFrame({"v": [v], "label": [label]})
        layers.append(alt.Chart(r).mark_rule(color=MUTED, strokeDash=[4, 3], strokeWidth=1).encode(y="v:Q"))
        layers.append(alt.Chart(r).mark_text(align="left", dx=4, dy=-6, color=MUTED, fontSize=11).encode(
            x=alt.value(0), y="v:Q", text="label:N"))
    return alt.layer(*layers).properties(title=title, height=280)


def fmt_num(x, spec, missing="n/a"):
    return missing if pd.isna(x) else format(x, spec)


def delta(cur, prev, spec):
    if pd.isna(cur) or prev is None or pd.isna(prev):
        return None
    return format(cur - prev, "+" + spec)


# ---------------------------------------------------------------------------------------------------------------
st.set_page_config(page_title="Credit risk model stability monitor", layout="wide")
q, annual, csi = load()
th = thresholds()

st.title("Credit risk model stability monitor")
st.caption("Freddie Mac Single-Family Loan-Level Dataset · origination-time default models · quarterly monitoring")
st.markdown((APP / "summary.md").read_text(encoding="utf-8").split("-->", 1)[-1])

quarters = q["quarter"].tolist()
test_quarters = q.loc[q["segment"] == "test", "quarter"].tolist()
c1, c2 = st.columns([3, 1])
quarter = c1.select_slider("Origination quarter", options=quarters, value=test_quarters[-1])
model = c2.radio("Model", list(MODELS), format_func=MODELS.get, horizontal=True)

i = quarters.index(quarter)
row = q.iloc[i]
prev = q.iloc[i - 1] if i > 0 else None
pv = (lambda c: prev[c]) if prev is not None else (lambda c: None)
seg = SEGMENT_NAMES.get(row["segment"], row["segment"])
per = PERIOD_NAMES.get(row["period"], row["period"])
st.markdown(f"**{quarter}** · {seg} segment · {per} · {int(row['n']):,} loans, {int(row['bads']):,} defaults")

k = st.columns(5)
psi = row[f"psi_{model}"]
k[0].metric("PSI vs training years", fmt_num(psi, ".3f"), delta(psi, pv(f"psi_{model}"), ".3f"), delta_color="inverse",
            help="Score distribution shift against the training years. Dashed lines on the chart are the watch / act thresholds.")
ref = row[f"psi_ref_rolling_{model}"]
new_year = quarter.endswith("Q1")  # a new yearly model and a new reference window start every Q1
k[1].metric("PSI vs year before deployment", fmt_num(ref, ".3f", "test only"),
            None if new_year else delta(ref, pv(f"psi_ref_rolling_{model}"), ".3f"), delta_color="inverse",
            help="The yearly-retrained model's score shift against all applications in the year before it went live "
                 "(fixed design choice, not a config setting). Only defined in the test period. No change is shown in Q1: "
                 "the model and its reference window are replaced, so the previous quarter is not comparable.")
auc = row[f"auc_{model}"]
k[2].metric("AUC", fmt_num(auc, ".3f", "—"), delta(auc, pv(f"auc_{model}"), ".3f"),
            help="Ranking power of the frozen model on this vintage (0.5 = random). Blank when the quarter has too few defaults.")
k[3].metric("Bad rate", fmt_num(row["bad_rate"], ".2%"), delta(row["bad_rate"], pv("bad_rate"), ".2%"), delta_color="inverse",
            help=f"Share of loans 90+ days delinquent or in foreclosure within {th['months']} months; forbearance-flagged loans excluded. "
                 f"Including them: {fmt_num(row['bad_rate_incl_assisted'], '.2%')}.")
oe = row[f"oe_{model}"]
k[4].metric("Observed / expected", fmt_num(oe, ".2f"), delta(oe, pv(f"oe_{model}"), ".2f"), delta_color="off",
            help="Actual defaults divided by predicted defaults; below 1 means the model over-predicts risk.")
if not pd.isna(ref):
    if r1_fires(q, i, f"psi_ref_rolling_{model}", th["psi_act"], th["consecutive"]):
        st.error(f"Drift rule R1 fires: PSI against the year before deployment has been above {th['psi_act']} for "
                 f"{th['consecutive']} consecutive quarters. Action: investigate the cause, not an automatic retrain.", icon="🚨")
    elif ref > th["psi_act"]:
        st.warning(f"PSI is above {th['psi_act']} this quarter, but R1 only fires after {th['consecutive']} consecutive "
                   "quarters above the line; one quarter alone is not an action signal.", icon="⚠️")
st.info("Approval rate at a policy cutoff will be added once the cutoff is set in the business-conclusion step. "
        "The dataset holds funded loans only, so rejected applicants cannot be evaluated.", icon="ℹ️")

sel_t = row["t"]
tab1, tab2, tab3, tab4 = st.tabs(["Trends", "Feature drift (CSI)", "Yearly backtest", "Data table"])

with tab1:
    st.caption("Shaded: 2008 crisis vintages (darker) and COVID forbearance vintages. Dotted vertical line: selected quarter.")
    left, right = st.columns(2)
    left.altair_chart(line_chart(q, long_by_model(q, "psi"), sel_t, "PSI vs training years (log scale)", ".2f", log=True,
                                 refs=[(th["psi_watch"], f"watch {th['psi_watch']}"), (th["psi_act"], f"act {th['psi_act']}")]), width="stretch")
    right.altair_chart(line_chart(q, long_by_model(q, "auc"), sel_t, "AUC (frozen model)", ".2f"),
                       width="stretch")
    left.altair_chart(line_chart(q, long_by_model(q, "oe"), sel_t, "Observed / expected defaults", ".2f",
                                 refs=[(th["oe_band"][0], f"tolerance {th['oe_band'][0]}"), (th["oe_band"][1], f"tolerance {th['oe_band'][1]}")]), width="stretch")
    br = pd.concat([q[["quarter", "t"]].assign(value=q["bad_rate"], model="Forbearance excluded"),
                    q[["quarter", "t"]].assign(value=q["bad_rate_incl_assisted"], model="Forbearance included")])
    bands, rule = base_layers(q, sel_t)
    bcolor = alt.Color("model:N", scale=alt.Scale(domain=["Forbearance excluded", "Forbearance included"],
                                                  range=[INK, "#1baf7a"]), legend=alt.Legend(orient="top", title=None))
    bhover = alt.selection_point(fields=["quarter"], nearest=True, on="pointerover", empty=False)
    bad = alt.layer(
        bands, rule,
        alt.Chart(br).mark_line(strokeWidth=2).encode(x=alt.X("t:T", title=None),
                                                      y=alt.Y("value:Q", title=None, axis=alt.Axis(format=".1%", gridColor=GRID)),
                                                      color=bcolor),
        alt.Chart(br).mark_point(size=60, filled=True).encode(
            x="t:T", y="value:Q", color=bcolor, opacity=alt.condition(bhover, alt.value(1), alt.value(0)),
            tooltip=[alt.Tooltip("quarter:N", title="Quarter"), alt.Tooltip("model:N", title="Sample"),
                     alt.Tooltip("value:Q", title="Bad rate", format=".2%")]).add_params(bhover),
    ).properties(title="Bad rate by origination quarter", height=280)
    right.altair_chart(bad, width="stretch")

with tab2:
    d = csi[csi["quarter"] == quarter].sort_values("csi", ascending=False)
    st.caption(f"Characteristic stability index of each scorecard feature in {quarter}, against the training years. "
               "Features with many empty bins (e.g. the recoded channel field) read high; compare relative sizes.")
    bars = alt.Chart(d).mark_bar(color=COLORS["scorecard"], cornerRadiusEnd=4, height=14).encode(
        x=alt.X("csi:Q", title="CSI", axis=alt.Axis(gridColor=GRID)),
        y=alt.Y("feature:N", sort="-x", title=None, axis=alt.Axis(labelLimit=220)),
        tooltip=[alt.Tooltip("feature:N", title="Feature"), alt.Tooltip("csi:Q", title="CSI", format=".3f")])
    rules = alt.Chart(pd.DataFrame({"v": [th["psi_watch"], th["psi_act"]]})).mark_rule(
        color=MUTED, strokeDash=[4, 3]).encode(x="v:Q")
    st.altair_chart(alt.layer(bars, rules).properties(height=28 * max(len(d), 1)), width="stretch")
    heat = alt.Chart(csi).mark_rect().encode(
        x=alt.X("quarter:O", title=None, axis=alt.Axis(labelAngle=-90, values=[x for x in quarters if x.endswith("Q1")])),
        y=alt.Y("feature:N", title=None, axis=alt.Axis(labelOverlap=False, labelLimit=220)),
        color=alt.Color("csi:Q", title="CSI (capped at act line)",
                        scale=alt.Scale(domain=[0, th["psi_act"]], clamp=True, scheme="blues")),
        tooltip=[alt.Tooltip("quarter:N", title="Quarter"), alt.Tooltip("feature:N", title="Feature"),
                 alt.Tooltip("csi:Q", title="CSI", format=".3f")])
    st.altair_chart(heat.properties(title="CSI by quarter, all features", height=26 * csi["feature"].nunique()), width="stretch")

with tab3:
    st.caption("Out-of-time years, one row per strategy. fixed = trained once on the training years; no_crisis = same "
               "but without crisis vintages; rolling = retrained every year on recent vintages; recal / policy = fixed "
               "model with lagged Platt recalibration (policy applies the forbearance guard). "
               f"Interval = bootstrap {th['ci']:.0%} CI.")
    a = annual[annual["model"] == model].copy()
    a["AUC (95% CI)"] = a.apply(lambda r: f"{r.auc:.3f} ({r.auc_lo:.3f}–{r.auc_hi:.3f})", axis=1)
    a["O/E"] = a["oe"].map(lambda x: f"{x:.2f}")
    a["Predicted vs actual bad rate"] = a.apply(lambda r: f"{r.mean_pred:.2%} vs {r.bad_rate:.2%}", axis=1)
    st.dataframe(a.rename(columns={"vintage_year": "Year", "variant": "Strategy", "n": "Loans", "bads": "Defaults"})
                 [["Year", "Strategy", "Loans", "Defaults", "AUC (95% CI)", "O/E", "Predicted vs actual bad rate"]],
                 hide_index=True, width="stretch")
    auc_y = alt.Chart(a).mark_line(point=True, strokeWidth=2).encode(
        x=alt.X("vintage_year:O", title=None, axis=alt.Axis(labelAngle=0)), y=alt.Y("auc:Q", title="AUC", scale=alt.Scale(zero=False),
                                                       axis=alt.Axis(gridColor=GRID)),
        color=alt.Color("variant:N", legend=alt.Legend(orient="top", title=None),
                        scale=alt.Scale(domain=["fixed", "no_crisis", "rolling"], range=["#52514e", "#1baf7a", "#6250d6"])),
        tooltip=["vintage_year:O", "variant:N", alt.Tooltip("auc:Q", format=".3f")])
    st.altair_chart(auc_y.transform_filter(alt.FieldOneOfPredicate("variant", ["fixed", "no_crisis", "rolling"]))
                    .properties(title=f"{MODELS[model]}: AUC by strategy", height=320), width="stretch")

with tab4:
    st.caption("The quarterly aggregate table behind every chart (app/data/agg/quarterly.csv).")
    st.dataframe(q.drop(columns="t"), hide_index=True, width="stretch")
    st.download_button("Download quarterly.csv", (AGG / "quarterly.csv").read_bytes(), "quarterly.csv", "text/csv")

st.caption("Source code and method: github.com/OliverOuyang/credit-risk-stability · Data: Freddie Mac Single-Family "
           "Loan-Level Dataset, non-commercial research use. Only aggregated, non-reversible tables are published.")
