"""One-page HTML overview of reports/business.md for non-specialist readers: every section is a chart first,
then 3-4 plain-language Q&As. All numbers come from outputs/business.json, outputs/stability.json,
app/data/agg/approval_quarterly.csv and config/business.yaml.
Run: PYTHONPATH=src uv run python reports/overview/business_overview.py  ->  reports/business_overview.html"""
import csv
import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
from charts import bars, chart, pct  # noqa: E402
from overview_tpl import QA, arrow, box, fig, page, sec, svg  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
B = json.loads((ROOT / "outputs" / "business.json").read_text())
S = json.loads((ROOT / "outputs" / "stability.json").read_text())
CFG = yaml.safe_load((ROOT / "config" / "business.yaml").read_text())
Q = [r for r in csv.DictReader(open(ROOT / "app" / "data" / "agg" / "approval_quarterly.csv", encoding="utf-8"))
     if r["quarter"] >= "2015Q1"]
G, AA = B["segments"], B["approval_annual"]
AP = CFG["cutoff"]["approval_target"]
D0, D1 = CFG["dti"]["bands"]
SEGS = [("2017-2019", "2017–2019"), ("2020-2022", "2020–2022"), ("2023-2024", "2023–2024上半年")]
C = {"sc": "var(--lf)", "gb": "var(--must)", "re": "var(--should)", "muted": "var(--muted)", "ink": "var(--ink)",
     "s1": "var(--muted)", "s2": "var(--lf)", "s3": "var(--must)"}
iv = lambda x, d=2: f"{pct(x['est'], d)}（区间 {pct(x['lo'], d)} 到 {pct(x['hi'], d)}）"
a90 = lambda s: G[s]["a90"]
E_ = B["edge"]

# ---------- 0 先看懂 ----------
g0 = svg(760, 150, "三个说法：批准率 = 在已放款客户里留下多少；坏账率 = 批准的人里违约的比例；交换客户 = 两个模型意见不同的人",
         box(10, 14, 236, 120, "st lf", "批准率", "在今天已放款的客户里留下多少",
             f"批准 {AP:.0%} = 拒掉风险最高的一截") +
         box(262, 14, 236, 120, "st mc", "坏账率", "批准的客户里，24 个月内",
             "逾期 90 天以上或被处置的比例") +
         box(514, 14, 236, 120, "loc", "交换客户", "一个模型批、另一个模型拒的人",
             "两模型的差别全在这批人身上"))
s0 = sec("s0", "先看懂三个说法", [fig(g0)], QA(
    ("最重要的前提", "数据只有 Freddie Mac 买下的贷款，也就是放贷机构已经批准、放了款的人；被拒的申请人不在数据里。"
                   "所以这里的「批准」都是「在已放款的人里再挑一遍」，批准线只能收紧、不能放宽。"),
    ("两个模型是什么？", "评分卡：传统的打分表，每个变量一张分档表，可解释，是现在用的「冠军」。"
                       "LightGBM：一种树模型，更灵活，是想替换冠军的「挑战者」。两个都用 2005–2010 年的贷款训练一次。"),
    ("看哪几年？", "2017 年到 2024 年上半年发放的贷款，分三段看，因为加息前后客户和违约水平差很多，混在一起会把结论带偏。"),
), h="h2")

# ---------- 1 冠军 / 挑战者 ----------
lift = [a90(s)["approval_lift"] for s, _ in SEGS]
g1 = bars(f"批准 {AP:.0%} 时，同样坏账率下 LightGBM 能多批的比例：2020–2022 多批，2023–2024 反而少批",
          [n for _, n in SEGS], [("多批（占放款量）", C["gb"], [x["est"] for x in lift])],
          -0.04, 0.03, [-0.04, -0.02, 0, 0.02], lambda v: pct(v, 0),
          errs=[[(x["lo"], x["hi"]) for x in lift]], hlines=[(0, "0 = 一样", C["muted"])])
s1 = sec("s1", "一　换成 LightGBM 能多批吗？只在 2020–2022 年能，2023–2024 年反而少批", [fig(g1)], QA(
    ("这张图看什么？", f"两个模型都控制在同样的坏账率，LightGBM 能比评分卡多批多少客户（占放款量）。黑色竖线是 95% 置信区间：整根在 0 以上才算稳定多批。"),
    ("看到了什么？", f"2017–2019 {iv(lift[0])}，区间跨 0，算不上；2020–2022 {iv(lift[1])}，稳定多批；"
                   f"2023–2024 {iv(lift[2])}，整根在 0 以下，LightGBM 更差。"),
    ("差在哪些人？", f"2023–2024 年只有 LightGBM 批的那批人坏账率 {pct(a90('2023-2024')['swap_in_bad_rate']['est'])}，"
                   f"只有评分卡批的那批 {pct(a90('2023-2024')['swap_out_bad_rate']['est'])}。LightGBM 多放进来的人更差。"
                   f"这一段的劣势主要来自 2023 年（2024 年只有半年，LightGBM 的 AUC 反而更高）。"),
    ("所以呢？", "评分卡继续当冠军。LightGBM 只在小流量实验里跑，按季度盯这两批交换客户的坏账率，连续领先再扩大。"
               "每年重训时 2023、2024 年也是评分卡排序更好（点估计，区间没看），方向一致。"),
), h="h2")

# ---------- 2 批准线 ----------
fl = lambda r, k: float(r[k]) if r[k] else None
qi = lambda q: next(i for i, r in enumerate(Q) if r["quarter"] == q)
g2 = chart("评分卡批准率（按季度）：固定概率线下加息后从约九成掉到不到四成；按上一年申请重定线能拉回一部分",
           [r["quarter"][:4] if r["quarter"].endswith("Q1") else "" for r in Q],
           [("评分卡：固定线", C["gb"], [fl(r, "approval_fixed_scorecard") for r in Q], False),
            ("评分卡：每年重定", C["re"], [fl(r, "approval_reanchored_scorecard") for r in Q], True)],
           0.2, 1.0, [0.2, 0.4, 0.6, 0.8, 1.0], lambda v: pct(v, 0),
           hlines=[(AP, "", C["muted"])], bands=[(qi("2022Q1"), qi("2023Q4"), "加息")])
s2 = sec("s2", "二　批准线怎么定？不能定成一个固定的违约概率", [fig(g2)], QA(
    ("这张图看什么？", f"批准线在 2013–2014 年定在批准 {AP:.0%}。实线：线一直不动（固定的违约概率）；虚线：每年按上一年申请人的分数重新定。纵轴是每季度能过线的比例，灰色虚线是目标 {AP:.0%}。"),
    ("看到了什么？", f"固定线下，批准率从 2017 年 {pct(AA['2017']['scorecard']['fixed'])} 掉到 2023 年 {pct(AA['2023']['scorecard']['fixed'])}。"
                   f"同期实际坏账率从 {pct(AA['2017']['bad_rate'], 2)} 升到 {pct(AA['2023']['bad_rate'], 2)}：风险确实升了，但收紧得远比风险升得多。"),
    ("为什么？", "利率是模型里的变量，加息后所有人的预测违约率一起抬高，固定线就拒掉了一大片人（最可能的原因，没做分解验证）。"
               f"一年重定一次也跟不上：加息当年 2022 年只批了 {pct(AA['2022']['scorecard']['reanchored'])}。"),
    ("所以呢？", "批准线按「批准比例」管，用最近的申请更勤地重定（比如每季度，没回测过）；要收紧还是放宽，由风险偏好单独决定，不让没校准的概率替你决定。"),
), h="h2")

# ---------- 3 边缘客群 ----------
grp = [("approved", "全部批准"), ("just_approved", "刚好过线"), ("just_declined", "刚好没过"), ("declined", "全部拒绝")]
g3 = bars(f"越靠近批准线风险越高：刚好没过线的坏账率 {pct(E_['just_declined']['bad_rate']['est'], 2)}，全部批准的只有 {pct(E_['approved']['bad_rate']['est'], 2)}",
          [n for _, n in grp], [("坏账率", C["gb"], [E_[k]["bad_rate"]["est"] for k, _ in grp])],
          0, 0.03, [0, 0.01, 0.02, 0.03], lambda v: pct(v, 0),
          errs=[[(E_[k]["bad_rate"]["lo"], E_[k]["bad_rate"]["hi"]) for k, _ in grp]])
s3 = sec("s3", f"三　被拒的是哪些人？挡住了 {pct(E_['bads_caught_share'], 0)} 的违约", [fig(g3)], QA(
    ("这张图看什么？", f"按评分卡给 2017–2024 年的客户排队，批准 {AP:.0%}；「刚好过线 / 没过」是批准线内外各 {CFG['edge_width']:.0%} 的人。纵轴是坏账率。"),
    ("看到了什么？", f"拒掉的人只占 {1 - AP:.0%}，却占了全部违约的 {pct(E_['bads_caught_share'])}。刚好没过线的人坏账率 {pct(E_['just_declined']['bad_rate']['est'], 2)}，"
                   f"约是全部批准客户的 {E_['just_declined']['bad_rate']['est'] / E_['approved']['bad_rate']['est']:.0f} 倍。"),
    ("他们长什么样？", f"和全部批准的人比：利率更高（{E_['just_declined']['original_interest_rate']:.2f}% 对 {E_['approved']['original_interest_rate']:.2f}%）、"
                     f"首付更少（LTV {E_['just_declined']['original_ltv']:.0f} 对 {E_['approved']['original_ltv']:.0f}）、信用分更低（{E_['just_declined']['classic_fico']:.0f} 对 {E_['approved']['classic_fico']:.0f}）。"
                     "注意：几年混在一起排，被拒的人多来自加息后的年份，差异里含年代差。"),
    ("所以呢？", "边缘这一段不一刀切：走人工复核，或者加条件（多付首付、买按揭保险）。"),
), h="h2")

# ---------- 4 DTI ----------
bands = [("le36", f"≤ {D0}"), ("36_43", f"{D0}–{D1}"), ("gt43", f"> {D1}")]
g4 = bars(f"高 DTI（> {D1}）在 2017–2019 和 2023–2024 有额外风险，2020–2022 不显著",
          [n for _, n in bands],
          [(n, C[f"s{i + 1}"], [G[s][f"dti_rel_oe_{b}"]["est"] for b, _ in bands]) for i, (s, n) in enumerate(SEGS)],
          0.6, 1.4, [0.6, 0.8, 1.0, 1.2, 1.4], lambda v: f"{v:.1f}",
          errs=[[(G[s][f"dti_rel_oe_{b}"]["lo"], G[s][f"dti_rel_oe_{b}"]["hi"]) for b, _ in bands] for s, _ in SEGS],
          hlines=[(1, "1 = 没有额外风险", C["muted"])])
s4 = sec("s4", "四　DTI（月供占收入的比例）要单独设一条线吗？不用", [fig(g4)], QA(
    ("这张图看什么？", "模型已经看了信用分、首付、利率等，还剩多少风险没解释、而 DTI 能解释。纵轴 1 表示 DTI 这一档没有额外风险，1.2 表示比模型预想的多 20% 违约。"),
    ("看到了什么？", f"DTI > {D1} 的一档，2017–2019 是 {G['2017-2019']['dti_rel_oe_gt43']['est']:.2f}、2023–2024 是 {G['2023-2024']['dti_rel_oe_gt43']['est']:.2f}，都明显大于 1；"
                   f"2020–2022 是 {G['2020-2022']['dti_rel_oe_gt43']['est']:.2f}，不显著。高 DTI 确实多一点风险，但不大。"),
    ("为什么不画硬线？", f"2023–2024 年有 {pct(G['2023-2024']['dti_share']['gt43'])} 的客户 DTI > {D1}，一刀切等于拒掉三分之一的放款；"
                       "而把 DTI 放进模型，同样坏账率下也几乎多批不了人（三段都不显著）。"),
    ("所以呢？", "DTI 留在模型里当普通变量；按季度看高 DTI 客户占比和它的额外风险，要加条件只加在边缘客群。"),
), h="h2")

# ---------- 5 拒绝推断 ----------
g5 = svg(760, 170, "拒绝推断做不了：被拒的申请人在放贷机构那一步就没了，Freddie Mac 数据里只有放了款的人",
         box(10, 50, 150, 64, "card", "申请人", "全部来申请的人") +
         box(210, 10, 170, 60, "pp", "放贷机构批准", "放款") +
         box(210, 100, 170, 60, "st bad", "放贷机构拒绝", "没有任何记录") +
         box(430, 10, 150, 60, "st mc", "卖给 Freddie Mac", "") +
         box(620, 10, 130, 60, "st lf", "本项目数据", "只有这一段") +
         box(430, 100, 320, 60, "card todo", "想知道被拒的人表现如何", "要申请层数据，或小比例随机放行实验") +
         arrow(160, 70, 208, 42) + arrow(160, 94, 208, 128) + arrow(380, 40, 428, 40) + arrow(580, 40, 618, 40) +
         arrow(380, 130, 428, 130, "dash"))
s5 = sec("s5", "五　能做拒绝推断吗？这份数据做不了", [fig(g5)], QA(
    ("拒绝推断是什么？", "估计「被拒的人如果批了会怎样」。常用做法是拿被拒申请人的特征，按已放款客户的规律外推。"),
    ("为什么做不了？", "被拒的人连特征都不在数据里，没有可以外推的对象。"),
    ("所以结论适用到哪？", "上面所有结论只对「在已放款客户里收紧」成立。放宽批准线之后新进来的人会怎样，这份数据回答不了。"),
    ("要回答该怎么做？", "拿到含被拒申请的申请层数据；或者在线上随机放行一小部分本该拒的人，用真实表现代替推断。"),
), h="h2")

# ---------- 6 局限 ----------
s6 = sec("s6", "六　要知道的局限", [], QA(
    ("没做多重比较校正", f"三段 × 四个批准率一起看，单看某一个格子可能是巧合；批准 {AP:.0%} 是看结果前就定下的例子。"),
    ("模型是训练一次不动的", "冠军 / 挑战者比的是 2005–2010 训练后不动的模型；按年重训时，2023、2024 年也是评分卡排序更好（区间没看）。"),
    ("最优批准线没算", "最优线要用「每个好客户赚多少、每个坏客户亏多少」来算，数据里没有这两项，所以只给了取舍关系。"),
), h="h2")

nav = [("s0", "说法"), ("s1", "换模型"), ("s2", "批准线"), ("s3", "边缘客群"), ("s4", "DTI"), ("s5", "拒绝推断"), ("s6", "局限")]
page(str(ROOT / "reports" / "business_overview.html"), "业务结论总览", "credit-risk-stability", nav,
     "给甲方的业务结论：批准线怎么定、要不要换模型",
     f"结论：评分卡继续当冠军，LightGBM 只在 2020–2022 年同样坏账率下能多批，2023–2024 年反而更差；"
     f"批准线按批准比例管，不要定成固定的违约概率；拒掉风险最高的 {1 - AP:.0%} 能挡住 {pct(B['edge']['bads_caught_share'], 0)} 的违约；DTI 不单独画线；拒绝推断这份数据做不了。",
     "原文（数字和方法细节）：reports/business.md；数字全部来自 outputs/business.json。总览只做缩写和画图，冲突以原文为准。",
     [s0, s1, s2, s3, s4, s5, s6], [],
     "MULT-418 · 数据：Freddie Mac Single-Family Loan-Level Dataset（抽样版）")
