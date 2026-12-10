"""默认风格配色的 WCAG 对比度自检（MULT-860 第 3 轮，值和 round3/replica-report.html 的 :root 一致）。文字 >= 4.5，图形（线、柱、色块）>= 3。
用法：python docs/design/default-style/check_contrast.py ；有不过的项退出码 1。"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

T = {
    "light": dict(paper="#f5f5f5", card="#ffffff", ink="#1f1f1f", ink2="#595959", muted="#6b6b6b", accent_text="#1f68c4", accent_bg="#e8f1fc",
                  cat1="#2a78d6", cat2="#c2449a", base="#8c8c8c", bad="#b42318", bad_bg="#fdecea", warn="#8f5300", warn_bg="#fdf3e2", btn="#1f68c4"),
    "dark": dict(paper="#141414", card="#1f1f1f", ink="#f0f0f0", ink2="#bfbfbf", muted="#8c8c8c", accent_text="#5ba0f0", accent_bg="#14243a",
                 cat1="#3987e5", cat2="#c2449a", base="#8a8a8a", bad="#f2836f", bad_bg="#3a1d19", warn="#e6b25c", warn_bg="#35281a", btn="#1f68c4"),
}


def lum(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def mix(fg, bg, a):
    """状态徽章底 = 状态色按 a 混进卡片色。"""
    f = [int(fg[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(bg[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x * a + y * (1 - a)):02x}" for x, y in zip(f, b))


bad = 0
for mode, t in T.items():
    checks = [(f"{k} 文字 / {s}", t[k], t[s], 4.5) for k in ("ink", "ink2", "muted", "accent_text") for s in ("paper", "card")]
    checks += [("accent_text 文字 / 侧栏选中底", t["accent_text"], t["accent_bg"], 4.5), ("白字 / 主按钮", "#ffffff", t["btn"], 4.5)]
    checks += [(f"{k} 图形 / card", t[k], t["card"], 3.0) for k in ("cat1", "cat2", "base", "bad", "warn")]
    checks += [(f"{k} 徽章字 / 徽章底", t[k], t[k + "_bg"], 4.5) for k in ("bad", "warn")]
    for name, fg, bg, need in checks:
        r = ratio(fg, bg)
        ok = r >= need
        bad += not ok
        print(f"{mode:5} {name:26} {fg} on {bg}  {r:5.2f}  {'过' if ok else '不过'}（要 {need}）")
sys.exit(1 if bad else 0)
