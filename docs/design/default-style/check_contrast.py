"""方向一配色的 WCAG 对比度自检（MULT-860）。文字 >= 4.5，图形（线、柱、色块）>= 3。
用法：python docs/design/default-style/check_contrast.py ；有不过的项退出码 1。"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

T = {
    "light": dict(paper="#f6f6f4", card="#ffffff", ink="#191919", muted="#666666", accent="#1f68c4",
                  cat1="#2a78d6", cat2="#c2449a", base="#767676", bad="#b42318", warn="#8f5300"),
    "dark": dict(paper="#141414", card="#1f1f1f", ink="#efefef", muted="#9c9c9c", accent="#5ba0f0",
                 cat1="#3987e5", cat2="#c2449a", base="#8a8a8a", bad="#f2836f", warn="#e6b25c"),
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
    checks = [(f"{k} 文字 / {s}", t[k], t[s], 4.5) for k in ("ink", "muted", "accent") for s in ("paper", "card")]
    checks += [(f"{k} 图形 / card", t[k], t["card"], 3.0) for k in ("cat1", "cat2", "base", "bad", "warn")]
    checks += [(f"{k} 徽章字 / 14% 底", t[k], mix(t[k], t["card"], 0.14), 4.5) for k in ("bad", "warn")]
    for name, fg, bg, need in checks:
        r = ratio(fg, bg)
        ok = r >= need
        bad += not ok
        print(f"{mode:5} {name:22} {fg} on {bg}  {r:5.2f}  {'过' if ok else '不过'}（要 {need}）")
sys.exit(1 if bad else 0)
