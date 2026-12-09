"""MULT-405 复盘汇总：读 docs/workflow_log.csv 和 docs/retro/events.json，出 docs/retro/ 下的汇总表和两张图。

用法：python scripts/retro_summary.py          # 重新生成 summary.md、rework_by_issue.png、problems_by_category.png
      python scripts/retro_summary.py --check  # 只自检：日志覆盖全部子单、事件的单号和类别都合法，不写文件
不碰数据和模型，只用 matplotlib 和标准库。同样的输入出同样的文件（图片不写时间戳）。
"""
import argparse
import csv
import json
import sys
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "docs/workflow_log.csv"
EVENTS = ROOT / "docs/retro/events.json"
OUT = ROOT / "docs/retro"

# MULT-405 下全部已完成子单（MULT-419、MULT-420 本身不在内）
CHILDREN = ["MULT-406", "MULT-413", "MULT-414", "MULT-415", "MULT-416", "MULT-417", "MULT-418", "MULT-526",
            "MULT-567", "MULT-590", "MULT-657", "MULT-663", "MULT-666", "MULT-667"]
CATEGORIES = ["口径/数据", "结论说过头/文字对不上数", "检查漏洞", "派单范围", "审阅流程", "交付可读性", "环境/工具"]
NUM = ("wall_hours", "rework", "reviewer_findings", "check_blocks", "human_touches", "must_fix")


def load():
    rows = list(csv.DictReader(LOG.open(encoding="utf-8")))
    events = json.loads(EVENTS.read_text(encoding="utf-8"))["events"]
    return rows, events


def per_issue(rows):
    """同一单有多行（返工轮）时合并：用时、返工、审阅发现等数字相加。reviewer_findings 空表示原来没记，不当 0。"""
    out = OrderedDict()
    for r in rows:
        d = out.setdefault(r["issue"], {k: 0.0 for k in NUM} | {"rounds": 0, "unrecorded_findings": False, "source": set()})
        d["rounds"] += 1
        d["source"].add(r["source"].split("；")[0])
        for k in NUM:
            if r[k] == "":
                d["unrecorded_findings"] |= k == "reviewer_findings"
            else:
                d[k] += float(r[k])
    return out


def check(rows, events):
    problems = []
    missing = [i for i in CHILDREN if i not in {r["issue"] for r in rows}]
    if missing:
        problems.append(f"workflow_log.csv 缺子单：{missing}")
    for r in rows:
        if r["source"] == "补记" and "补记" not in r["stuck"]:
            problems.append(f"{r['issue']} 补记行的 stuck 里没写「补记」")
    seen = set()
    for e in events:
        if e["id"] in seen:
            problems.append(f"事件 {e['id']} 重复")
        seen.add(e["id"])
        if e["issue"] not in CHILDREN:
            problems.append(f"{e['id']} 的单号 {e['issue']} 不在子单列表")
        if e["category"] not in CATEGORIES:
            problems.append(f"{e['id']} 的类别 {e['category']} 不合法")
        if not e["evidence"]:
            problems.append(f"{e['id']} 没有证据出处")
    for i in CHILDREN:
        if not any(e["issue"] == i or any(i in x for x in e["evidence"]) for e in events):
            problems.append(f"{i} 没有被任何事件引用（每张子单至少引用 1 条证据）")
    return problems


def category_table(events):
    t = OrderedDict((c, {"n": 0, "rework": 0, "hours": 0.0, "issues": set()}) for c in CATEGORIES)
    for e in events:
        d = t[e["category"]]
        d["n"] += 1
        d["rework"] += e["rework"]
        d["hours"] += e["hours"] or 0.0
        d["issues"].add(e["issue"])
    return t


def write_md(issues, cats, events):
    L = ["# 复盘汇总（脚本生成，不要手改：`python scripts/retro_summary.py`）", "",
         "## 每张子单：用时、返工、审阅发现、卡点", "",
         "| 子单 | 用时（小时） | 返工 | 必须改条数 | 硬检查拦下 | 用户亲手做 | 来源 |",
         "| --- | --- | --- | --- | --- | --- | --- |"]
    for i in CHILDREN:
        d = issues[i]
        L.append(f"| {i} | {d['wall_hours']:.1f} | {d['rework']:.0f} | {d['must_fix']:.0f} | {d['check_blocks']:.0f} | "
                 f"{d['human_touches']:.0f} | {'、'.join(sorted(d['source']))} |")
    tot = {k: sum(issues[i][k] for i in CHILDREN) for k in NUM}
    L += [f"| 合计 | {tot['wall_hours']:.1f} | {tot['rework']:.0f} | {tot['must_fix']:.0f} | {tot['check_blocks']:.0f} | "
          f"{tot['human_touches']:.0f} | |", "",
          "用时是评论首尾或原记的墙钟时间，含等额度、等用户回复的时间，不等于干活时间。必须改条数是审阅评论里「必须改」的条数，"
          "建议和漏掉的场景不算；原记行的该列是复盘时补的。", "",
          "## 问题按根因类别", "",
          "| 类别 | 事件数 | 直接造成返工 | 能算出的停摆或重跑小时 | 涉及子单数 |", "| --- | --- | --- | --- | --- |"]
    for c, d in cats.items():
        L.append(f"| {c} | {d['n']} | {d['rework']} | {d['hours']:.1f} | {len(d['issues'])} |")
    L += ["", "## 事件清单", "", "| 编号 | 子单 | 类别 | 事件 | 证据 |", "| --- | --- | --- | --- | --- |"]
    for e in events:
        L.append(f"| {e['id']} | {e['issue']} | {e['category']} | {e['title']} | {'；'.join(e['evidence'])} |")
    (OUT / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def charts(issues, cats):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.sans-serif"] = ["PingFang SC", "Heiti SC", "Arial Unicode MS", "Noto Sans CJK SC", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    meta = {"Software": None}

    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 5.5), sharey=True)
    ys = range(len(CHILDREN))
    a.barh(ys, [issues[i]["wall_hours"] for i in CHILDREN], color="#4c78a8")
    a.set_xscale("symlog", linthresh=1)
    a.set_xlabel("用时（小时，对数轴；含等额度和等回复）")
    a.set_yticks(list(ys), CHILDREN)
    a.invert_yaxis()
    b.barh([y - 0.2 for y in ys], [issues[i]["rework"] for i in CHILDREN], height=0.4, color="#e45756", label="返工次数")
    b.barh([y + 0.2 for y in ys], [issues[i]["must_fix"] for i in CHILDREN], height=0.4, color="#f2a541", label="审阅必须改条数")
    b.set_xlabel("次数 / 条数")
    b.legend(frameon=False, loc="lower right")
    fig.suptitle("各子单用时和返工（数据：docs/workflow_log.csv）")
    fig.tight_layout()
    fig.savefig(OUT / "rework_by_issue.png", dpi=150, metadata=meta)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 4.8))
    names = list(cats)
    ax.barh(range(len(names)), [cats[c]["n"] for c in names], color="#4c78a8", label="事件数")
    ax.barh(range(len(names)), [cats[c]["rework"] for c in names], color="#e45756", height=0.4, label="其中直接造成的返工轮数")
    ax.set_yticks(range(len(names)), names)
    ax.invert_yaxis()
    ax.set_xlabel("个")
    ax.legend(frameon=False, loc="lower right")
    ax.set_title("问题按根因类别分布（数据：docs/retro/events.json）")
    fig.tight_layout()
    fig.savefig(OUT / "problems_by_category.png", dpi=150, metadata=meta)
    plt.close(fig)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    rows, events = load()
    problems = check(rows, events)
    if problems:
        print("\n".join(problems))
        return 1
    if a.check:
        print(f"ok: {len(CHILDREN)} 张子单、{len(events)} 条事件")
        return 0
    issues, cats = per_issue(rows), category_table(events)
    write_md(issues, cats, events)
    charts(issues, cats)
    print(f"wrote {OUT}/summary.md and 2 charts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
