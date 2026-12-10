"""复刻页自检（MULT-860 第 3 轮）：手机 390 宽有没有横向滚动、图里最小字号、首屏指标卡字号。
用法（在仓库根目录）：WB_CHROME=<Chrome 路径> python docs/design/default-style/round3/check_replica.py
不过任一项退出码 1。"""
import os, sys
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")
PAGE = "file:///" + os.path.abspath(os.path.join(os.path.dirname(__file__), "replica-report.html")).replace("\\", "/")
JS = """() => ({
  scrollWidth: document.documentElement.scrollWidth,
  minSvgFont: Math.min(...[...document.querySelectorAll('svg[viewBox]')]
      .filter(s => s.getBoundingClientRect().width > 0 && s.viewBox.baseVal.width > 200)
      .map(s => 12 * s.getBoundingClientRect().width / s.viewBox.baseVal.width)),
  minTextFont: Math.min(...[...document.querySelectorAll('body *')]
      .filter(e => e.childNodes.length && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && e.getBoundingClientRect().width > 0 && !e.closest('svg'))
      .map(e => parseFloat(getComputedStyle(e).fontSize))),
  fontSizes: [...new Set([...document.querySelectorAll('body *')].filter(e => !e.closest('svg'))
      .map(e => getComputedStyle(e).fontSize))].sort()
})"""
fail = 0
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("WB_CHROME"))
    for w in (390, 1440):
        pg = b.new_page(viewport={"width": w, "height": 844})
        pg.goto(PAGE)
        r = pg.evaluate(JS)
        ok = r["scrollWidth"] <= w and r["minSvgFont"] >= 12 and r["minTextFont"] >= 12
        fail += not ok
        print(f"{w}px 宽：页面宽 {r['scrollWidth']}，图内最小字 {r['minSvgFont']:.2f}px，正文最小字 {r['minTextFont']}px，"
              f"用到的字号 {r['fontSizes']}  {'过' if ok else '不过'}")
    b.close()
sys.exit(1 if fail else 0)
