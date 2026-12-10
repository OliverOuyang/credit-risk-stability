"""MULT-860 第 3 轮：照 Codex 生成的报告页参考图（gen-1.png，Ant Design Pro 式）复刻成真网页，数字全部来自 credit-risk-stability 的结果文件。
在 credit-risk-stability 根目录跑：python ../_work/gen/report.py <输出.html>"""
import csv, json, sys
from html import escape as E

S = json.load(open("outputs/stability.json", encoding="utf-8"))
Q = list(csv.DictReader(open("app/data/agg/quarterly.csv", encoding="utf-8")))
A = S["annual"]
YEARS = list(A)
last, prev = Q[-1], Q[-2]
f = lambda r, k: float(r[k]) if r.get(k) not in (None, "") else None

CSS = """
:root{--bg:#f5f5f5;--card:#fff;--ink:#1f1f1f;--ink2:#595959;--muted:#6b6b6b;--line:#f0f0f0;--line2:#d9d9d9;--grid:#f0f0f0;
--accent:#2a78d6;--accent-text:#1f68c4;--btn:#1f68c4;--accent-bg:#e8f1fc;--cat1:#2a78d6;--cat2:#c2449a;--base:#8c8c8c;--bad:#b42318;--bad-bg:#fdecea;--warn:#8f5300;--warn-bg:#fdf3e2;
--shadow:0 1px 2px rgba(0,0,0,.03),0 1px 6px -1px rgba(0,0,0,.02),0 2px 4px rgba(0,0,0,.02);color-scheme:light}
@media (prefers-color-scheme:dark){:root{--bg:#141414;--card:#1f1f1f;--ink:#f0f0f0;--ink2:#bfbfbf;--muted:#8c8c8c;--line:#303030;--line2:#424242;--grid:#2a2a2a;
--accent:#3987e5;--accent-text:#5ba0f0;--btn:#1f68c4;--accent-bg:#14243a;--cat1:#3987e5;--cat2:#c2449a;--base:#8a8a8a;--bad:#f2836f;--bad-bg:#3a1d19;--warn:#e6b25c;--warn-bg:#35281a;--shadow:none;color-scheme:dark}}
*{box-sizing:border-box}html,body{margin:0}
body{background:var(--bg);color:var(--ink);font:14px/1.5715 "PingFang SC","Microsoft YaHei","Noto Sans SC",system-ui,sans-serif;font-variant-numeric:tabular-nums}
.top{height:56px;background:var(--card);border-bottom:1px solid var(--line);display:flex;align-items:center;padding:0 24px;gap:32px;position:sticky;top:0;z-index:5}
.brand{display:flex;align-items:center;gap:8px;font-weight:600;font-size:16px}.logo{width:24px;height:24px;border-radius:6px;background:var(--accent)}
.tabs{display:flex;gap:32px;height:100%}.tabs a{display:flex;align-items:center;color:var(--ink2);text-decoration:none;border-bottom:2px solid transparent}
.tabs a.on{color:var(--accent-text);border-color:var(--accent);font-weight:500}
.shell{display:grid;grid-template-columns:208px minmax(0,1fr)}
.side{background:var(--card);border-right:1px solid var(--line);padding:16px 8px}.side nav{position:sticky;top:72px}
.side a{display:block;padding:8px 16px;border-radius:8px;color:var(--ink2);text-decoration:none;margin-bottom:4px}.side a.on{background:var(--accent-bg);color:var(--accent-text);font-weight:500}
.side .grp{font-size:12px;color:var(--muted);padding:8px 16px 4px}
main{padding:16px 24px 40px;max-width:1440px;width:100%}
.crumb{color:var(--muted);font-size:14px}.crumb b{color:var(--ink2);font-weight:400}
.head{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;margin:8px 0 16px}
h1{font-size:24px;line-height:32px;margin:0;font-weight:600}.meta{color:var(--muted);margin-top:4px}.meta span+span:before{content:"｜";margin:0 8px;color:var(--line2)}
.btn{border:1px solid var(--line2);background:var(--card);color:var(--ink);border-radius:8px;padding:4px 16px;font:inherit}.btn.pri{background:var(--btn);border-color:var(--btn);color:#fff}
.verdict{background:var(--card);border-radius:8px;box-shadow:var(--shadow);border-left:4px solid var(--accent);padding:16px 24px;font-size:16px;line-height:28px;margin-bottom:16px}
.verdict{font-weight:500}.verdict b{margin-right:8px;color:var(--accent-text);font-weight:700}
.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;margin-bottom:16px}
.card{background:var(--card);border-radius:8px;box-shadow:var(--shadow);border:1px solid var(--line)}
.kpi{padding:16px 24px}.kpi .t{display:flex;justify-content:space-between;align-items:center;color:var(--ink);font-weight:600}
.kpi .row{display:flex;align-items:flex-end;justify-content:space-between;gap:8px;margin-top:4px}
.kpi .v{font-size:30px;line-height:40px;font-weight:700;letter-spacing:-.01em}.kpi .d{color:var(--ink2);font-size:12px;margin-top:8px;border-top:1px solid var(--line);padding-top:8px}
.i{color:var(--muted);font-weight:400;cursor:help}.badge{font-size:12px;font-weight:600;border-radius:4px;padding:0 8px;line-height:20px}.badge.bad{color:var(--bad);background:var(--bad-bg)}.badge.warn{color:var(--warn);background:var(--warn-bg)}.badge.ok{color:var(--ink2);background:var(--line)}
.grid2{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:16px;margin-bottom:16px}
.ch{padding:0}.ch .hd{padding:16px 24px;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;align-items:baseline;gap:16px}
.ch h2{font-size:16px;line-height:24px;margin:0;font-weight:600}.ch .sub{color:var(--muted);font-size:12px}
.ch .bd{padding:16px 24px 24px}.ch svg{display:block;width:100%;height:auto}
svg text{fill:var(--ink2);font-size:12px}svg .lab{fill:var(--ink);font-weight:600}
.notes{padding:0}.notes ul{list-style:none;margin:0;padding:8px 24px 16px}.notes li{padding:12px 0;border-bottom:1px solid var(--line)}.notes li:last-child{border:0}
.notes .q{color:var(--accent-text);font-weight:600;display:block}.notes .a{color:var(--ink2)}
.legend{display:flex;gap:16px;color:var(--ink2);font-size:12px}.legend i{display:inline-block;width:16px;height:0;border-top:2px solid;vertical-align:middle;margin-right:4px}
footer{color:var(--muted);font-size:12px;margin-top:24px}.mb{display:none}
@media (max-width:900px){.shell{grid-template-columns:1fr}.side,.tabs{display:none}.kpis{grid-template-columns:1fr}.dk{display:none}.mb{display:block}.ch .bd{padding:16px}.ch .hd{flex-direction:column;gap:4px;padding:16px}.notes ul{padding:8px 16px 16px}.grid2{grid-template-columns:1fr}.head{flex-direction:column;align-items:flex-start}main{padding:16px}.kpi{padding:16px}.kpi .v{font-size:24px;line-height:32px}}
"""


def spark(vals, col, w=104, h=36):
    v = [x for x in vals if x is not None]
    lo, hi = min(v), max(v)
    pts = [(w * i / (len(v) - 1), h - 4 - (h - 8) * (x - lo) / ((hi - lo) or 1)) for i, x in enumerate(v)]
    d = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f} {y:.1f}" for i, (x, y) in enumerate(pts))
    return (f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" aria-hidden="true"><path d="{d} L{w} {h} L0 {h}Z" fill="{col}" opacity=".08"/>'
            f'<path d="{d}" fill="none" stroke="{col}" stroke-width="2"/><circle cx="{pts[-1][0]:.1f}" cy="{pts[-1][1]:.1f}" r="3" fill="{col}"/></svg>')


def line_chart(label, xs, series, lo, hi, ticks, fmt, w=720, h=300, band=None, hline=None, every=1):
    L, R, T, B = (44, 104, 16, 32) if w > 500 else (36, 96, 16, 32)
    pw, ph = w - L - R, h - T - B
    X = lambda i: L + pw * i / (len(xs) - 1)
    Y = lambda v: T + ph * (1 - (min(max(v, lo), hi) - lo) / (hi - lo))
    o = ""
    if band:
        a, b, t = band
        o += f'<rect x="{X(a) - 8:.1f}" y="{T}" width="{X(b) - X(a) + 16:.1f}" height="{ph}" fill="var(--line)"/><text x="{(X(a) + X(b)) / 2:.1f}" y="{T + 16}" text-anchor="middle">{E(t)}</text>'
    for v in ticks:
        o += f'<line x1="{L}" x2="{L + pw}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="var(--grid)"/><text x="{L - 8}" y="{Y(v) + 4:.1f}" text-anchor="end">{fmt(v)}</text>'
    if hline:
        v, t = hline
        o += f'<line x1="{L}" x2="{L + pw}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="var(--bad)" stroke-dasharray="4 4"/>'
        if t:
            o += f'<text x="{L + pw + 8}" y="{Y(v) + 4:.1f}" style="fill:var(--bad)">{E(t)}</text>'
    for i, x in enumerate(xs):
        if i % every == 0 or (i == len(xs) - 1 and i % every > every // 2):
            o += f'<text x="{X(i):.1f}" y="{h - 8}" text-anchor="middle">{E(x)}</text>'
    ends = []
    for name, col, vals, dash in series:
        pts = [(X(i), Y(v)) for i, v in enumerate(vals) if v is not None]
        d = " ".join(f"{'M' if k == 0 else 'L'}{x:.1f} {y:.1f}" for k, (x, y) in enumerate(pts))
        o += f'<path d="{d}" fill="none" stroke="{col}" stroke-width="2"{f" stroke-dasharray=\"{dash}\" stroke-linecap=\"round\"" if dash else ""}/>'
        if len(xs) <= 12:
            o += "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="var(--card)" stroke="{col}" stroke-width="2"/>' for x, y in pts)
        ends.append([pts[-1][1], name, col, dash])
    ends.sort()
    for k in range(1, len(ends)):
        ends[k][0] = max(ends[k][0], ends[k - 1][0] + 18)
    if ends and ends[-1][0] > T + ph - 12:  # 压到横轴上了：从底往上排
        ends[-1][0] = T + ph - 12
        for k in range(len(ends) - 2, -1, -1):
            ends[k][0] = min(ends[k][0], ends[k + 1][0] - 18)
    for y, n, col, dash in ends:
        o += (f'<line x1="{L + pw + 8}" x2="{L + pw + 24}" y1="{y:.1f}" y2="{y:.1f}" stroke="{col}" stroke-width="2"{f" stroke-dasharray=\"{dash}\"" if dash else ""}/>'
              f'<text x="{L + pw + 30}" y="{y + 4:.1f}" class="lab">{E(n)}</text>')
    return f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{E(label)}">{o}</svg>'


def kpi(title, tip, value, badge, delta, spk):
    return (f'<div class="card kpi"><div class="t"><span>{title} <span class="i" title="{E(tip)}">ⓘ</span></span>{badge}</div>'
            f'<div class="row"><div class="v">{value}</div>{spk}</div><div class="d">{delta}</div></div>')


def page(out):
    q12 = Q[-12:]
    sc = lambda k: [f(r, k) for r in q12]
    act = S["psi_thresholds"][1]
    band = (0.8, 1.25)
    psi, auc, br, oe = f(last, "psi_ref_rolling_scorecard"), f(last, "auc_scorecard"), f(last, "bad_rate"), f(last, "oe_scorecard")
    d = lambda k: f(last, k) - f(prev, k)
    pc = lambda k: f"（{d(k) / f(prev, k) * 100:+.1f}%）"
    bad = lambda t: f'<span class="badge bad">▲ {t}</span>'
    ok = '<span class="badge ok">✓ 正常</span>'
    oe_badge = bad("高估") if oe < band[0] else bad("低估") if oe > band[1] else ok
    kp = "".join([
        kpi("PSI（对上线前一年）", "评分卡分数分布和上线前最近 4 个季度比；超过行动线 0.25 要查，连续 2 季报警", f"{psi:.3f}", bad("越线") if psi > act else ok,
            f"较上季 {d('psi_ref_rolling_scorecard'):+.3f}｜行动线 {act}", spark(sc("psi_ref_rolling_scorecard"), "var(--cat1)")),
        kpi("AUC（排序能力）", "坏客户排在好客户前面的概率；0.5 = 瞎猜，1 = 完美", f"{auc:.3f}", "",
            f"较上季 {d('auc_scorecard'):+.3f}{pc('auc_scorecard')}", spark(sc("auc_scorecard"), "var(--cat1)")),
        kpi("坏账率", "当季发放的贷款里，24 个月内逾期 90 天以上的比例", f"{br * 100:.2f}%", "",
            f"较上季 {d('bad_rate') * 100:+.2f} 个百分点{pc('bad_rate')}", spark(sc("bad_rate"), "var(--cat1)")),
        kpi("实际 / 预测违约", "实际违约数 ÷ 模型预测的违约数；小于 1 = 模型高估风险，大于 1 = 低估", f"{oe:.2f}", oe_badge,
            f"较上季 {d('oe_scorecard'):+.2f}{pc('oe_scorecard')}｜容忍带 {band[0]}–{band[1]}", spark(sc("oe_scorecard"), "var(--cat1)"))])
    yrs = [y if y != "2024" else "2024H1" for y in YEARS]
    g = lambda v: [A[y]["scorecard"][v]["auc"]["est"] for y in YEARS]
    S3 = [("每年重训", "var(--cat1)", g("rolling"), None), ("去掉危机", "var(--cat1)", g("no_crisis"), "2 4"), ("固定模型", "var(--base)", g("fixed"), "6 4")]
    ch1 = line_chart("评分卡三种训练方式的 AUC，2017–2024", yrs, S3, .70, .90, [.70, .75, .80, .85, .90], lambda v: f"{v:.2f}",
                     band=(YEARS.index("2020"), YEARS.index("2021"), "疫情宽限期"))
    ch1m = line_chart("评分卡三种训练方式的 AUC，2017–2024", yrs, S3, .70, .90, [.70, .80, .90], lambda v: f"{v:.2f}",
                      band=(YEARS.index("2020"), YEARS.index("2021"), "疫情"), w=320, h=240, every=2)
    qs = [r for r in Q if f(r, "psi_ref_rolling_scorecard") is not None]
    pv = [f(r, "psi_ref_rolling_scorecard") for r in qs]
    n_over, n_all = sum(x > act for x in pv), len(pv)
    S2 = [("评分卡", "var(--cat1)", pv, None), ("LightGBM", "var(--cat2)", [f(r, "psi_ref_rolling_lightgbm") for r in qs], None)]
    ch2 = line_chart("评分卡和 LightGBM 的季度 PSI（对上线前一年）", [r["quarter"] for r in qs], S2,
                     0, 1.2, [0, .25, .5, .75, 1.0], lambda v: f"{v:.2f}", hline=(act, f"行动线 {act}"), every=4, h=280)
    ch2m = line_chart("评分卡和 LightGBM 的季度 PSI", [r["quarter"] for r in qs], S2,
                      0, 1.2, [0, .25, .5, 1.0], lambda v: f"{v:.2f}", hline=(act, ""), every=12, w=320, h=240)
    notes = lambda items: '<div class="card notes"><div class="ch"><div class="hd"><h2>看什么 / 所以呢</h2></div></div><ul>' + "".join(
        f'<li><span class="q">{q}</span><span class="a">{a}</span></li>' for q, a in items) + "</ul></div>"
    html = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>贷前风控模型：放到新年份还靠谱吗？</title><style>{CSS}</style></head><body>
<header class="top"><div class="brand"><span class="logo"></span>credit-risk-stability</div><nav class="tabs"><a class="on" href="#">稳定性报告</a><a href="#">业务结论</a><a href="#">监控看板</a></nav></header>
<div class="shell"><aside class="side"><nav><div class="grp">本页</div><a class="on" href="#kpi">关键指标</a><a href="#auc">排序能力</a><a href="#psi">客户变化</a><a href="#">监控规则</a><a href="#">局限</a></nav></aside>
<main><div class="crumb">报告 / <b>稳定性报告</b></div>
<div class="head"><div><h1>贷前风控模型：放到新年份还靠谱吗？</h1><div class="meta"><span>数据 Freddie Mac 2005–2024H1</span><span>最新季度 {last['quarter']}</span><span>模型 WOE 评分卡</span></div></div>
<div><button class="btn">原文 stability.md</button> <button class="btn pri">看监控看板</button></div></div>
<div class="verdict"><b>结论</b>排序能力 2017–2020 年下降、2020 年最低，之后回升；违约概率越估越高。建议每年重训、删掉危机年份，并按客户变化、概率、排序三条规则监控。</div>
<section id="kpi" class="kpis">{kp}</section>
<section id="auc" class="grid2"><div class="card ch"><div class="hd"><h2>每年重训的 AUC 一直最高</h2><span class="sub">评分卡，按发放年份；颜色 = 模型，线型 = 训练方式</span></div><div class="bd"><div class="dk">{ch1}</div><div class="mb">{ch1m}</div></div></div>
{notes([("这张图看什么", "三种训练方式在每个新年份上的排序能力，灰虚线是一直不动的固定模型。"), ("看到了什么", "三条线都在 2020 年见底；每年重训在多数年份最高。"), ("所以呢", "每年用最近 5 年重训，比守着老模型稳。")])}</section>
<section id="psi" class="grid2"><div class="card ch"><div class="hd"><h2>改和上线前一年比，{n_over} / {n_all} 个季度越线</h2><span class="sub">PSI，对上线前一年；越过红虚线要查原因</span></div><div class="bd"><div class="dk">{ch2}</div><div class="mb">{ch2m}</div></div></div>
{notes([("为什么换参照", "对训练期比，测试期几乎季季越线，主因是利率；改和上线前一年比才有提示作用，首屏 PSI 卡用的也是这个口径。"), ("所以呢", "连续 2 个季度越线才报警，单季越线只观察。")])}</section>
<footer>示意页：MULT-860 第 3 轮按大厂报告页复刻，数字取自 outputs/stability.json 和 app/data/agg/quarterly.csv。</footer>
</main></div></body></html>"""
    open(out, "w", encoding="utf-8").write(html)


page(sys.argv[1])
