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
COLORS = {"scorecard": "#2a78d6", "lightgbm": "#eb6834"}  # dataviz reference palette slots 1-2
INK, MUTED, GRID = "#0b0b0b", "#52514e", "#e6e5e1"
PERIOD_FILL = {"crisis": "#d9d8d3", "covid": "#ecebe7"}
SEGMENT_NAMES = {"train": "训练段", "valid": "验证段", "test": "跨期测试段", "gap": "隔离期（未用于建模）"}
PERIOD_NAMES = {"crisis": "金融危机发放年份", "covid": "疫情宽限期发放年份", "normal": "常规时期"}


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
        tooltip=[alt.Tooltip("label:N", title="阴影")])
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
        tooltip=[alt.Tooltip("quarter:N", title="季度"), alt.Tooltip("model:N", title="模型"),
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
st.set_page_config(page_title="贷前风控模型稳定性监控", layout="wide")
q, annual, csi = load()
th = thresholds()

st.title("贷前风控模型稳定性监控")
st.caption("Credit risk model stability monitor · Freddie Mac 房贷贷款级公开数据 · 贷前违约模型按发放季度监控")
zh, en = st.tabs(["中文摘要", "English summary"])
zh.markdown((APP / "summary_zh.md").read_text(encoding="utf-8").split("-->", 1)[-1])
en.markdown((APP / "summary.md").read_text(encoding="utf-8").split("-->", 1)[-1])

quarters = q["quarter"].tolist()
test_quarters = q.loc[q["segment"] == "test", "quarter"].tolist()
c1, c2 = st.columns([3, 1])
quarter = c1.select_slider("发放季度", options=quarters, value=test_quarters[-1])
model = c2.radio("模型", list(MODELS), format_func=MODELS.get, horizontal=True)

i = quarters.index(quarter)
row = q.iloc[i]
prev = q.iloc[i - 1] if i > 0 else None
pv = (lambda c: prev[c]) if prev is not None else (lambda c: None)
seg = SEGMENT_NAMES.get(row["segment"], row["segment"])
per = PERIOD_NAMES.get(row["period"], row["period"])
st.markdown(f"**{quarter}** · {seg} · {per} · {int(row['n']):,} 笔贷款，{int(row['bads']):,} 笔违约")

k = st.columns(5)
psi = row[f"psi_{model}"]
k[0].metric("PSI（对训练期）", fmt_num(psi, ".3f"), delta(psi, pv(f"psi_{model}"), ".3f"), delta_color="inverse",
            help="分数分布和训练期比变了多少。趋势图上的虚线是观察线和行动线。")
ref = row[f"psi_ref_rolling_{model}"]
new_year = quarter.endswith("Q1")  # a new yearly model and a new reference window start every Q1
k[1].metric("PSI（对上线前一年）", fmt_num(ref, ".3f", "仅测试期"),
            None if new_year else delta(ref, pv(f"psi_ref_rolling_{model}"), ".3f"), delta_color="inverse",
            help="当年线上的滚动重训模型，分数分布和它上线前一年的全部申请比（固定口径，不是配置项）。只在测试期有值。"
                 "每年第一季度换模型、换参照期，和上一季不可比，所以不显示环比。")
auc = row[f"auc_{model}"]
k[2].metric("AUC", fmt_num(auc, ".3f", "—"), delta(auc, pv(f"auc_{model}"), ".3f"),
            help="固定模型在这个季度的排序能力（0.5 等于瞎猜）。违约样本不够时显示「—」。")
k[3].metric("坏账率", fmt_num(row["bad_rate"], ".2%"), delta(row["bad_rate"], pv("bad_rate"), ".2%"), delta_color="inverse",
            help=f"发放后 {th['months']} 个月内逾期 90 天以上或进入止赎的占比，不含带宽限标记的贷款。"
                 f"含宽限贷款时为 {fmt_num(row['bad_rate_incl_assisted'], '.2%')}。")
oe = row[f"oe_{model}"]
k[4].metric("实际 / 预测违约", fmt_num(oe, ".2f"), delta(oe, pv(f"oe_{model}"), ".2f"), delta_color="off",
            help="实际违约数 ÷ 模型预测违约数；小于 1 说明模型高估了风险。")
if not pd.isna(ref):
    if r1_fires(q, i, f"psi_ref_rolling_{model}", th["psi_act"], th["consecutive"]):
        st.error(f"漂移规则 R1 触发：对上线前一年的 PSI 已连续 {th['consecutive']} 个季度超过 {th['psi_act']}。"
                 "动作是查原因，不是直接重训。", icon="🚨")
    elif ref > th["psi_act"]:
        st.warning(f"本季度 PSI 超过 {th['psi_act']}，但 R1 要连续 {th['consecutive']} 个季度越线才触发，单季越线不算行动信号。",
                   icon="⚠️")
st.info("批准率：业务结论那一步定了 cutoff（批准线）后再加。数据里只有已放款的贷款，没有被拒的申请人。", icon="ℹ️")

sel_t = row["t"]
tab1, tab2, tab3, tab4 = st.tabs(["趋势", "特征漂移（CSI）", "按年回测", "数据表"])

with tab1:
    st.caption("阴影：金融危机发放年份（深）和疫情宽限期发放年份（浅）。竖虚线：当前选中的季度。")
    left, right = st.columns(2)
    left.altair_chart(line_chart(q, long_by_model(q, "psi"), sel_t, "PSI（对训练期，对数刻度）", ".2f", log=True,
                                 refs=[(th["psi_watch"], f"观察线 {th['psi_watch']}"), (th["psi_act"], f"行动线 {th['psi_act']}")]), width="stretch")
    right.altair_chart(line_chart(q, long_by_model(q, "auc"), sel_t, "AUC（固定模型）", ".2f"),
                       width="stretch")
    left.altair_chart(line_chart(q, long_by_model(q, "oe"), sel_t, "实际 / 预测违约", ".2f",
                                 refs=[(th["oe_band"][0], f"容忍下限 {th['oe_band'][0]}"), (th["oe_band"][1], f"容忍上限 {th['oe_band'][1]}")]), width="stretch")
    br = pd.concat([q[["quarter", "t"]].assign(value=q["bad_rate"], model="不含宽限贷款"),
                    q[["quarter", "t"]].assign(value=q["bad_rate_incl_assisted"], model="含宽限贷款")])
    bands, rule = base_layers(q, sel_t)
    bcolor = alt.Color("model:N", scale=alt.Scale(domain=["不含宽限贷款", "含宽限贷款"],
                                                  range=[INK, "#1baf7a"]), legend=alt.Legend(orient="top", title=None))
    bhover = alt.selection_point(fields=["quarter"], nearest=True, on="pointerover", empty=False)
    bad = alt.layer(
        bands, rule,
        alt.Chart(br).mark_line(strokeWidth=2).encode(x=alt.X("t:T", title=None),
                                                      y=alt.Y("value:Q", title=None, axis=alt.Axis(format=".1%", gridColor=GRID)),
                                                      color=bcolor),
        alt.Chart(br).mark_point(size=60, filled=True).encode(
            x="t:T", y="value:Q", color=bcolor, opacity=alt.condition(bhover, alt.value(1), alt.value(0)),
            tooltip=[alt.Tooltip("quarter:N", title="季度"), alt.Tooltip("model:N", title="口径"),
                     alt.Tooltip("value:Q", title="坏账率", format=".2%")]).add_params(bhover),
    ).properties(title="按发放季度的坏账率", height=280)
    right.altair_chart(bad, width="stretch")

with tab2:
    d = csi[csi["quarter"] == quarter].sort_values("csi", ascending=False)
    st.caption(f"{quarter} 评分卡各入模特征的 CSI（特征稳定性指数），和训练期比。"
               "空箱多的变量（如改过编码的渠道 channel）会偏大，只看相对大小。")
    bars = alt.Chart(d).mark_bar(color=COLORS["scorecard"], cornerRadiusEnd=4, height=14).encode(
        x=alt.X("csi:Q", title="CSI", axis=alt.Axis(gridColor=GRID)),
        y=alt.Y("feature:N", sort="-x", title=None, axis=alt.Axis(labelLimit=220)),
        tooltip=[alt.Tooltip("feature:N", title="特征"), alt.Tooltip("csi:Q", title="CSI", format=".3f")])
    rules = alt.Chart(pd.DataFrame({"v": [th["psi_watch"], th["psi_act"]]})).mark_rule(
        color=MUTED, strokeDash=[4, 3]).encode(x="v:Q")
    st.altair_chart(alt.layer(bars, rules).properties(height=28 * max(len(d), 1)), width="stretch")
    heat = alt.Chart(csi).mark_rect().encode(
        x=alt.X("quarter:O", title=None, axis=alt.Axis(labelAngle=-90, values=[x for x in quarters if x.endswith("Q1")])),
        y=alt.Y("feature:N", title=None, axis=alt.Axis(labelOverlap=False, labelLimit=220)),
        color=alt.Color("csi:Q", title="CSI（到行动线封顶）",
                        scale=alt.Scale(domain=[0, th["psi_act"]], clamp=True, scheme="blues")),
        tooltip=[alt.Tooltip("quarter:N", title="季度"), alt.Tooltip("feature:N", title="特征"),
                 alt.Tooltip("csi:Q", title="CSI", format=".3f")])
    st.altair_chart(heat.properties(title="各特征按季度的 CSI", height=26 * csi["feature"].nunique()), width="stretch")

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
    auc_y = alt.Chart(a).mark_line(point=True, strokeWidth=2).encode(
        x=alt.X("vintage_year:O", title=None, axis=alt.Axis(labelAngle=0)), y=alt.Y("auc:Q", title="AUC", scale=alt.Scale(zero=False),
                                                       axis=alt.Axis(gridColor=GRID)),
        color=alt.Color("variant:N", legend=alt.Legend(orient="top", title=None),
                        scale=alt.Scale(domain=["固定", "去掉危机", "滚动"], range=["#52514e", "#1baf7a", "#6250d6"])),
        tooltip=[alt.Tooltip("vintage_year:O", title="年份"), alt.Tooltip("variant:N", title="用法"), alt.Tooltip("auc:Q", format=".3f")])
    st.altair_chart(auc_y.transform_filter(alt.FieldOneOfPredicate("variant", ["固定", "去掉危机", "滚动"]))
                    .properties(title=f"{MODELS[model]}：各用法的 AUC", height=320), width="stretch")

with tab4:
    st.caption("所有图背后的按季度汇总表（app/data/agg/quarterly.csv），列名保持英文，方便和代码对照。")
    st.dataframe(q.drop(columns="t"), hide_index=True, width="stretch")
    st.download_button("下载 quarterly.csv", (AGG / "quarterly.csv").read_bytes(), "quarterly.csv", "text/csv")

st.caption("代码和方法：github.com/OliverOuyang/credit-risk-stability · 数据：Freddie Mac Single-Family Loan-Level Dataset，"
           "仅作非商业研究使用。只发布汇总后、不能还原到单笔贷款的表。")
