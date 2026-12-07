"""Stability monitoring dashboard (MULT-417).

Reads only aggregated tables in app/data/agg/, the rendered copy app/summary*.md and thresholds from config/.
UI in Chinese (design doc: portfolio is Chinese-first), English summary on the first screen.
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

MODELS = {"scorecard": "WOE 评分卡", "lightgbm": "LightGBM"}
COLORS = {"scorecard": "#2a78d6", "lightgbm": "#eb6834"}  # same meaning, same colour on every chart
# Backtest variants: grey dashed baseline + two hues that pass the dataviz CVD check (light and dark).
VARIANT_COLORS = {"固定": "#666666", "去掉危机": "#00a888", "滚动": "#6a4ce2"}
# Ink, muted text, grid and period shading picked per theme (.streamlit/config.toml has light and dark).
INKS = {"light": {"ink": "#191919", "muted": "#666666", "grid": "#e7e7e7", "crisis": "#dcdbd6", "covid": "#efeeea"},
        "dark": {"ink": "#efefef", "muted": "#9c9c9c", "grid": "#303030", "crisis": "#3a3a38", "covid": "#2a2a28"}}
SEGMENT_NAMES = {"train": "训练段", "valid": "验证段", "test": "跨期测试段", "gap": "隔离期（未用于建模）"}
PERIOD_NAMES = {"crisis": "金融危机发放年份", "covid": "疫情宽限期发放年份", "normal": "常规时期"}


# ---------------------------------------------------------------------------------------------------------------
@st.cache_data
def load():
    q = pd.read_csv(AGG / "quarterly.csv")
    a = pd.read_csv(AGG / "annual.csv")
    csi = pd.read_csv(AGG / "csi_quarterly.csv")
    q = q.merge(pd.read_csv(AGG / "approval_quarterly.csv").drop(columns=["segment", "n"]), on="quarter", how="left")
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
    business = yaml.safe_load((ROOT / "config" / "business.yaml").read_text(encoding="utf-8"))
    return {"psi_watch": psi[0], "psi_act": psi[1], "oe_band": stab["rules"]["oe_band"],
            "consecutive": stab["rules"]["consecutive_quarters"], "months": target["performance_months"],
            "ci": model["evaluation"]["ci_level"], "approval": business["cutoff"]["approval_target"]}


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
    g["fill"] = g["period"].map(PAL)
    return g


def base_layers(q, sel_t):
    bands = alt.Chart(period_bands(q)).mark_rect().encode(
        x="min:T", x2="max:T",
        fill=alt.Fill("fill:N", scale=None),  # own channel, so the series colour scale is not shared
        tooltip=[alt.Tooltip("label:N", title="阴影")])
    rule = alt.Chart(pd.DataFrame({"t": [sel_t]})).mark_rule(color=PAL["ink"], strokeDash=[2, 2]).encode(x="t:T")
    return bands, rule


def ref_lines(refs, t_end):
    """Dashed threshold lines, labelled just outside the right edge of the plot so the label never sits on a series."""
    out = []
    for v, label in refs:
        r = pd.DataFrame({"v": [v], "label": [label], "t": [t_end]})
        out.append(alt.Chart(r).mark_rule(color=PAL["muted"], strokeDash=[4, 3], strokeWidth=1).encode(y="v:Q"))
        out.append(alt.Chart(r).mark_text(align="left", baseline="middle", dx=6, color=PAL["muted"], fontSize=12)
                   .encode(x="t:T", y="v:Q", text="label:N"))
    return out


def styled(chart):
    """One chart style everywhere: 14px left-aligned title, 12px axis and legend text, recessive grid, no frame."""
    return (chart.configure_title(fontSize=14, anchor="start", color=PAL["ink"], offset=12)
            .configure_axis(labelFontSize=12, titleFontSize=12, gridColor=PAL["grid"], domainColor=PAL["grid"],
                            tickColor=PAL["grid"], labelColor=PAL["muted"], titleColor=PAL["muted"])
            .configure_legend(labelFontSize=12, orient="top", title=None, labelColor=PAL["muted"])
            .configure_view(stroke=None))


def line_chart(q, d, sel_t, title, fmt, log=False, refs=()):
    color = alt.Color("model:N", scale=alt.Scale(domain=list(MODELS.values()), range=list(COLORS.values())))
    y = alt.Y("value:Q", title=None, axis=alt.Axis(format=fmt),
              scale=alt.Scale(type="log") if log else alt.Scale(zero=False))
    if log:  # one tick per half-decade instead of vega's dense log grid
        y = y.axis(format=fmt, values=[0.01, 0.03, 0.1, 0.3, 1, 3])
    hover = alt.selection_point(fields=["quarter"], nearest=True, on="pointerover", empty=False)
    lines = alt.Chart(d).mark_line(strokeWidth=2).encode(x=alt.X("t:T", title=None), y=y, color=color)
    pts = alt.Chart(d).mark_point(size=60, filled=True).encode(
        x="t:T", y=y, color=color,
        opacity=alt.condition(hover, alt.value(1), alt.value(0)),
        tooltip=[alt.Tooltip("quarter:N", title="季度"), alt.Tooltip("model:N", title="模型"),
                 alt.Tooltip("value:Q", title=title, format=fmt)]).add_params(hover)
    layers = list(base_layers(q, sel_t)) + [lines, pts] + ref_lines(refs, q["t"].max())
    return styled(alt.layer(*layers).properties(title=title, height=CHART_H, padding=TREND_PAD))


def fmt_num(x, spec, missing="n/a"):
    return missing if pd.isna(x) else format(x, spec)


def delta(cur, prev, spec):
    if pd.isna(cur) or prev is None or pd.isna(prev):
        return None
    return format(cur - prev, "+" + spec)


# ---------------------------------------------------------------------------------------------------------------
st.set_page_config(page_title="贷前风控模型稳定性监控", layout="wide")
PAL = INKS["dark" if st.context.theme.type == "dark" else "light"]
CHART_H = 260
TREND_PAD = {"right": 84}  # room for threshold labels outside the plot; same on all four so the plots line up
q, annual, csi = load()
th = thresholds()

st.title("贷前风控模型稳定性监控")
st.caption("Credit risk model stability monitor · Freddie Mac 房贷贷款级公开数据 · 贷前违约模型按发放季度监控")

quarters = q["quarter"].tolist()
test_quarters = q.loc[q["segment"] == "test", "quarter"].tolist()
with st.container(border=True):
    c1, c2 = st.columns([3, 1], gap="large")
    quarter = c1.select_slider("发放季度", options=quarters, value=test_quarters[-1])
    model = c2.radio("模型", list(MODELS), format_func=MODELS.get, horizontal=True)

i = quarters.index(quarter)
row = q.iloc[i]
prev = q.iloc[i - 1] if i > 0 else None
pv = (lambda c: prev[c]) if prev is not None else (lambda c: None)
seg = SEGMENT_NAMES.get(row["segment"], row["segment"])
per = PERIOD_NAMES.get(row["period"], row["period"])
st.markdown(f"**{quarter}** · {seg} · {per} · {int(row['n']):,} 笔贷款，{int(row['bads']):,} 笔违约")

ref = row[f"psi_ref_rolling_{model}"]
r1 = not pd.isna(ref) and r1_fires(q, i, f"psi_ref_rolling_{model}", th["psi_act"], th["consecutive"])
single = not pd.isna(ref) and not r1 and ref > th["psi_act"]

k = st.columns(6)
cards = [c.container(border=True, height="stretch") for c in k]
psi = row[f"psi_{model}"]
cards[0].metric("PSI（对训练期）", fmt_num(psi, ".3f"), delta(psi, pv(f"psi_{model}"), ".3f"), delta_color="inverse",
                help="分数分布和训练期比变了多少。趋势图上的虚线是观察线和行动线。")
new_year = quarter.endswith("Q1")  # a new yearly model and a new reference window start every Q1
cards[1].metric("PSI（对上线前一年）", fmt_num(ref, ".3f", "仅测试期"),
                None if new_year else delta(ref, pv(f"psi_ref_rolling_{model}"), ".3f"), delta_color="inverse",
                help="当年线上的滚动重训模型，分数分布和它上线前一年的全部申请比（固定口径，不是配置项）。只在测试期有值。"
                     "每年第一季度换模型、换参照期，和上一季不可比，所以不显示环比。")
# The only card with a status: R1 is defined on this metric alone (reports/stability.md); always with words.
if r1:
    cards[1].badge(f"R1 已触发：连续 {th['consecutive']} 季越线（查原因）", icon=":material/error:", color="red")
elif single:
    cards[1].badge("单季越线，未触发 R1（观察）", icon=":material/warning:", color="orange")
auc = row[f"auc_{model}"]
cards[2].metric("AUC", fmt_num(auc, ".3f", "—"), delta(auc, pv(f"auc_{model}"), ".3f"),
                help="固定模型在这个季度的排序能力（0.5 等于瞎猜）。违约样本不够时显示「—」。")
cards[3].metric("坏账率", fmt_num(row["bad_rate"], ".2%"), delta(row["bad_rate"], pv("bad_rate"), ".2%"), delta_color="inverse",
                help=f"发放后 {th['months']} 个月内逾期 90 天以上或进入止赎的占比，不含带宽限标记的贷款。"
                     f"含宽限贷款时为 {fmt_num(row['bad_rate_incl_assisted'], '.2%')}。")
oe = row[f"oe_{model}"]
cards[4].metric("实际 / 预测违约", fmt_num(oe, ".2f"), delta(oe, pv(f"oe_{model}"), ".2f"), delta_color="off",
                help="实际违约数 ÷ 模型预测违约数；小于 1 说明模型高估了风险。")
if r1:
    st.error(f"漂移规则 R1 触发：对上线前一年的 PSI 已连续 {th['consecutive']} 个季度超过 {th['psi_act']}。"
             "动作是查原因，不是直接重训。", icon="🚨")
elif single:
    st.warning(f"本季度 PSI 超过 {th['psi_act']}，但 R1 要连续 {th['consecutive']} 个季度越线才触发，单季越线不算行动信号。",
               icon="⚠️")
appr = row[f"approval_fixed_{model}"]
cards[5].metric("批准率（固定线，对照）", fmt_num(appr, ".1%"), delta(appr, pv(f"approval_fixed_{model}"), ".1%"),
                delta_color="off",
                help=f"批准线按 2013–2014 年申请定在批准 {th['approval']:.0%}，这个季度的申请里有多少能过线。"
                     "数据只有已放款的贷款，所以这是「在现有放款里收紧」的反事实，没有被拒申请人。"
                     f"批准线每年按上一年申请重新定时为 {fmt_num(row[f'approval_reanchored_{model}'], '.1%')}。"
                     "详见 reports/business.md。")

zh, en = st.tabs(["中文摘要", "English summary"])
# Fixed height and scrollable, so switching language never pushes the controls and cards off screen.
zh.container(height=240, border=True).markdown((APP / "summary_zh.md").read_text(encoding="utf-8").split("-->", 1)[-1])
en.container(height=240, border=True).markdown((APP / "summary.md").read_text(encoding="utf-8").split("-->", 1)[-1])

sel_t = row["t"]
tab1, tab2, tab3, tab4 = st.tabs(["趋势", "特征漂移（CSI）", "按年回测", "数据表"])

with tab1:
    st.caption("阴影：金融危机发放年份（更显眼）和疫情宽限期发放年份（更淡）。竖虚线：当前选中的季度。")
    left, right = st.columns(2)
    left.container(border=True).altair_chart(
        line_chart(q, long_by_model(q, "psi"), sel_t, "PSI（对训练期，对数刻度）", ".2f", log=True,
                   refs=[(th["psi_watch"], f"观察线 {th['psi_watch']}"), (th["psi_act"], f"行动线 {th['psi_act']}")]),
        width="stretch")
    right.container(border=True).altair_chart(
        line_chart(q, long_by_model(q, "auc"), sel_t, "AUC（固定模型）", ".2f"), width="stretch")
    left.container(border=True).altair_chart(
        line_chart(q, long_by_model(q, "oe"), sel_t, "实际 / 预测违约", ".2f",
                   refs=[(th["oe_band"][0], f"容忍下限 {th['oe_band'][0]}"), (th["oe_band"][1], f"容忍上限 {th['oe_band'][1]}")]),
        width="stretch")
    br = pd.concat([q[["quarter", "t"]].assign(value=q["bad_rate"], model="不含宽限贷款"),
                    q[["quarter", "t"]].assign(value=q["bad_rate_incl_assisted"], model="含宽限贷款")])
    bands, rule = base_layers(q, sel_t)
    # Two definitions of one quantity, not two entities: same ink, told apart by dash.
    bdash = alt.StrokeDash("model:N", scale=alt.Scale(domain=["不含宽限贷款", "含宽限贷款"], range=[[1, 0], [5, 3]]))
    bhover = alt.selection_point(fields=["quarter"], nearest=True, on="pointerover", empty=False)
    bad = alt.layer(
        bands, rule,
        alt.Chart(br).mark_line(strokeWidth=2, color=PAL["ink"]).encode(
            x=alt.X("t:T", title=None), y=alt.Y("value:Q", title=None, axis=alt.Axis(format=".1%")), strokeDash=bdash),
        alt.Chart(br).mark_point(size=60, filled=True, color=PAL["ink"]).encode(
            x="t:T", y="value:Q", opacity=alt.condition(bhover, alt.value(1), alt.value(0)),
            tooltip=[alt.Tooltip("quarter:N", title="季度"), alt.Tooltip("model:N", title="口径"),
                     alt.Tooltip("value:Q", title="坏账率", format=".2%")]).add_params(bhover),
    ).properties(title="按发放季度的坏账率", height=CHART_H, padding=TREND_PAD)
    right.container(border=True).altair_chart(styled(bad), width="stretch")

with tab2:
    d = csi[csi["quarter"] == quarter].sort_values("csi", ascending=False)
    st.caption(f"{quarter} 评分卡各入模特征的 CSI（特征稳定性指数），和训练期比。"
               "空箱多的变量（如改过编码的渠道 channel）会偏大，只看相对大小。")
    bars = alt.Chart(d).mark_bar(color=COLORS["scorecard"], cornerRadiusEnd=4, height=14).encode(
        x=alt.X("csi:Q", title="CSI", axis=alt.Axis(tickCount=8)),
        y=alt.Y("feature:N", sort="-x", title=None, axis=alt.Axis(labelLimit=220)),
        tooltip=[alt.Tooltip("feature:N", title="特征"), alt.Tooltip("csi:Q", title="CSI", format=".3f")])
    rules = alt.Chart(pd.DataFrame({"v": [th["psi_watch"], th["psi_act"]]})).mark_rule(
        color=PAL["muted"], strokeDash=[4, 3]).encode(x="v:Q")
    # Height follows the feature count (readable rows), unlike the fixed-height trend charts.
    st.container(border=True).altair_chart(
        styled(alt.layer(bars, rules).properties(title=f"{quarter} 各特征 CSI", height=28 * max(len(d), 1))),
        width="stretch")
    heat = alt.Chart(csi).mark_rect().encode(
        x=alt.X("quarter:O", title=None, axis=alt.Axis(labelAngle=-90, values=[x for x in quarters if x.endswith("Q1")])),
        y=alt.Y("feature:N", title=None, axis=alt.Axis(labelOverlap=False, labelLimit=220)),
        # Grey sequential scale: magnitude only, so it does not borrow the scorecard blue.
        color=alt.Color("csi:Q", title="CSI（到行动线封顶）", legend=alt.Legend(orient="right"),
                        scale=alt.Scale(domain=[0, th["psi_act"]], clamp=True, scheme="greys",
                                        reverse=PAL is INKS["dark"])),  # high CSI = strongest contrast on either surface
        tooltip=[alt.Tooltip("quarter:N", title="季度"), alt.Tooltip("feature:N", title="特征"),
                 alt.Tooltip("csi:Q", title="CSI", format=".3f")])
    st.container(border=True).altair_chart(
        styled(heat.properties(title="各特征按季度的 CSI", height=26 * csi["feature"].nunique())), width="stretch")

with tab3:
    st.caption("跨期测试各年，每行一种用法。固定：训练期训练一次一直用；去掉危机：同样的老数据删掉危机年份；"
               "滚动：每年用最近几年重训；再校准 / 再校准（带保护）：固定模型加滞后的 Platt 校准，后者在宽限占比过高时不校准、升级人工。"
               f"区间是 bootstrap {th['ci']:.0%} 置信区间。")
    variants = {"fixed": "固定", "no_crisis": "去掉危机", "rolling": "滚动", "recal": "再校准", "policy": "再校准（带保护）"}
    a = annual[annual["model"] == model].copy()
    a["variant"] = a["variant"].map(variants)
    ci_col = f"AUC（{th['ci']:.0%} 区间）"
    a[ci_col] = a.apply(lambda r: f"{r.auc:.3f} ({r.auc_lo:.3f}–{r.auc_hi:.3f})", axis=1)
    a["O/E"] = a["oe"].map(lambda x: f"{x:.2f}")
    a["预测 vs 实际坏账率"] = a.apply(lambda r: f"{r.mean_pred:.2%} vs {r.bad_rate:.2%}", axis=1)
    a["年份"] = a["vintage_year"].astype(str)
    st.dataframe(a.rename(columns={"variant": "用法", "n": "贷款数", "bads": "违约数", "O/E": "实际/预测"})
                 [["年份", "用法", "贷款数", "违约数", ci_col, "实际/预测", "预测 vs 实际坏账率"]],
                 hide_index=True, width="stretch")
    vdom = list(VARIANT_COLORS)
    auc_y = alt.Chart(a).mark_line(point=True, strokeWidth=2).encode(
        x=alt.X("vintage_year:O", title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("auc:Q", title="AUC", scale=alt.Scale(zero=False)),
        color=alt.Color("variant:N", scale=alt.Scale(domain=vdom, range=list(VARIANT_COLORS.values())),
                        legend=alt.Legend(symbolType="stroke", symbolStrokeWidth=2)),
        strokeDash=alt.StrokeDash("variant:N", scale=alt.Scale(domain=vdom, range=[[5, 3], [1, 0], [1, 0]])),
        tooltip=[alt.Tooltip("vintage_year:O", title="年份"), alt.Tooltip("variant:N", title="用法"), alt.Tooltip("auc:Q", format=".3f")])
    st.container(border=True).altair_chart(
        styled(auc_y.transform_filter(alt.FieldOneOfPredicate("variant", vdom))
               .properties(title=f"{MODELS[model]}：各用法的 AUC", height=320)), width="stretch")

with tab4:
    st.caption("所有图背后的按季度汇总表（app/data/agg/quarterly.csv），列名保持英文，方便和代码对照。")
    st.dataframe(q.drop(columns="t"), hide_index=True, width="stretch")
    st.download_button("下载 quarterly.csv", (AGG / "quarterly.csv").read_bytes(), "quarterly.csv", "text/csv")

st.divider()
st.caption("代码和方法：github.com/OliverOuyang/credit-risk-stability · 数据：Freddie Mac Single-Family Loan-Level Dataset，"
           "仅作非商业研究使用。只发布汇总后、不能还原到单笔贷款的表。")
