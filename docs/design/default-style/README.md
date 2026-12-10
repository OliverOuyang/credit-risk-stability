# 数据项目默认风格（MULT-860，第 3 轮，请 Oliver 确认复刻页这一版）

结论：第 3 轮按大厂分析页（阿里 Ant Design Pro、Vercel）重做，交 `round3/replica-report.html` 这一版请 Oliver 确认：浅灰底、白卡片、顶部指标卡一排、图卡加「看什么 / 所以呢」；配色沿用第 2 轮校验过的蓝 + 品红，红黄只表状态。一份 `tokens.toml` 同时管 HTML 总览、看板主题和两边 Python 画图用的颜色。本文只给设计判断，不改本仓库代码；确认后主力另派执行员搬进 `data-model-workflow`。

Oliver 12-09 回的「按推荐」，指的是开这张单、做「设计规范和总览页模板」（MULT-405 评论 01a259b8 的小项 4），不是选了某个方向——那时方向图还没出。所以本文标题仍是「待选方向」。

第 2 轮改了什么（按首审和顾问意见）：类别色去掉绿和橙，只留蓝、品红两色加灰基线，和状态色一起跑过色盲校验；「正常」不再用绿；补齐深色类别色和对比度自检脚本；tokens 覆盖到 Python 画图；第 4 节完成标准改成能跑的命令；字体栈补 PingFang SC；方向一补手机画面。

## 0. 第 3 轮：照大厂报告页重做（12-10 Oliver「做的太烂了，先参考大厂，再生图复刻」）

文件都在 `round3/`。做法三步：

1. **大厂参考**（真截图）：`ref-antd-pro-analysis.png`、`ref-antd-pro-monitor.png`（阿里 Ant Design Pro 的分析页、监控页）、`ref-vercel-geist-colors.png`（Vercel Geist 配色）。可取之处：浅灰底 + 白卡片 + 8px 圆角；顶部一排指标卡（大数字 + 迷你趋势 + 同比小字）；卡片头一条细线隔开标题和内容；中性灰阶分 10 档，强调色只有一个蓝。
2. **生图**：Codex（gpt-6-sol，免费）参照上面三张图出了 3 张，留 2 张：`gen-report.png`（报告页）、`gen-dashboard.png`（看板）。第 3 张用了双纵轴（反模式），没留。提示词里给了 4 个指标数（取自 MULT-663 看板截图，是旧一版结果），所以 PSI 0.593 和项目一致；其余数字和图里的解读（如「被明显低估」，方向是反的）是模型编的，只取样式，不信文字。
3. **复刻**：`report_demo.py` 用本项目真实结果文件（`outputs/stability.json`、`app/data/agg/quarterly.csv`）把报告页做成真网页 `replica-report.html`，截图 `replica-report-{desktop-light,desktop-dark,mobile-light}.png`，和参考图并排在 `compare-gen-vs-replica.png`。

复刻时有意没照抄参考图的三处：参考图把 AUC、PSI、实际/预测三种量画在同一根纵轴上，复刻拆成一图一个量；线尾名字用正文色加色段，不用系列色写字；颜色沿用第 2 轮校验过的蓝 `#2a78d6`、品红 `#c2449a`，没换成 Ant 的 `#1677ff`。

自检（命令可复跑）：`WB_CHROME=<Chrome 路径> python docs/design/default-style/round3/check_replica.py` 输出：390 宽「页面宽 390，图内最小字 12.15px，正文最小字 12px，用到的字号 12/14/16/24」；1440 宽「页面宽 1440，图内最小字 12.14px，用到的字号 12/14/16/24/30」，都过。`python docs/design/default-style/check_contrast.py` 按复刻页实际色值测 34 项（含侧栏选中底、主按钮白字、徽章底），全过。

这一轮改了第 6 节的字号规则：数字 30 / 页标题 24 / 卡片标题 16 / 正文 14 / 注释 12，共 5 档（大厂分析页都给指标数字单独一档；手机上数字降到 24）。

首屏指标卡的状态判断（第 3 轮审阅后改）：PSI 卡用「对上线前一年」的口径，和下面监控规则同一条行动线 0.25；实际 / 预测小于 0.8 标「高估」、大于 1.25 标「低估」，出容忍带用红色越线徽章。每张卡带 ⓘ 口径说明，较上季带百分比。

看板按 `gen-dashboard.png` 的版式走（筛选条 + 5 张指标卡 + 2×2 图表卡）。已核对 Streamlit 1.68：`st.metric` 原生支持 `border=True` 和 `chart_data`（迷你趋势线），指标卡做得出来；卡头细线不是原生的，要用 `st.container(border=True)` 加小标题近似。选定后先做一张卡试，再铺开。

## 1. 对标（截图在 `docs/design/refs/`）

| 参考 | 可取之处 | 出处 |
|---|---|---|
| `refs/owid.png` | 标题一句话、副标题说口径，线尾直接写系列名，数据来源固定在图下 | Our World in Data，ourworldindata.org/grapher/life-expectancy |
| `refs/govuk-colours.png` | 同一变量在所有图里用同一颜色；没有分组的柱子全用一种颜色；一张图最多 4 个系列；红黄绿（RAG）另作状态方案 | UK Government Analysis Function，「Data visualisation: colours」 |
| `refs/datawrapper.png` | 色板分三层：强调色、类别色、灰色（对照和「其他」），各管各的 | Datawrapper Blog，「A detailed guide to colors in data vis style guides」（2022） |
| `refs/streamlit-theme.png` | 主题能设浅深两套和 `chartCategoricalColors`；但代码里显式写了 `alt.Scale(range=...)` 的图不吃主题，颜色仍要从 tokens 读 | docs.streamlit.io，config.toml 参考的 Theme 一节 |

## 2. 现状（自评，满分 25）

截图：`docs/design/shots/MULT-860/before-*.png`（Playwright，1440×900 和 390×844，浅深各截；本仓库没有总览页布局检查脚本，**布局检查未跑**）。

看板截图沿用 `docs/design/shots/MULT-663/after-*.png`，在提交 `36ff127`（MULT-663）截的。本机这次起 Streamlit 时 `uv` 报「拒绝访问」没起来。之后主题没变的出处：`git diff --stat 36ff127 HEAD -- .streamlit/config.toml` 无输出；`git diff 36ff127 HEAD -- app/streamlit_app.py` 只多了批准率指标卡，颜色字典没动。

| 项 | HTML 总览页 | Streamlit 看板 |
|---|---|---|
| 层级 | 4：标题就是结论，每节一张图加四问（`before-stability-desktop-light.png`） | 4：首屏指标卡 → 摘要 → 图 |
| 对齐与间距 | 3：图固定 760 宽居中，两侧大块空白；图框套在节卡片里；间距多为 6 / 10 / 14 | 4 |
| 一致性 | 2：18 种字号；概念卡的绿 / 紫 / 灰底沿用 11-23 Multica 总结页「平台 / 已通 / 本机」的颜色，这里没有含义 | 4 |
| 密度与留白 | 3：手机上「三个指标」概念图整张缩小，字约 5px（`before-stability-mobile-light.png`） | 4 |
| 配色 | 2：系列颜色用了状态红黄绿——「固定模型」红、「多批」红、DTI 三段灰 / 绿 / 红（`before-business-desktop-light-full.png`） | 4：中性底 + 蓝；扣 1 分是回测「去掉危机」用绿，和状态绿撞 |
| **合计** | **14/25** | **20/25** |

数字出处（在仓库根目录跑）：
- 18 种字号：`grep -o 'font-size:[0-9.]*px' reports/overview/style.css | sort -u | wc -l`
- 124 个类、两份总览页用到 25 个：
  ```bash
  n=0; u=0; for c in $(grep -o '\.[a-z][a-z0-9-]*' reports/overview/style.css | sort -u | tr -d .); do n=$((n+1)); grep -qE "class=\"([^\"]* )?$c( [^\"]*)?\"" reports/*_overview.html && u=$((u+1)); done; echo "$n $u"
  ```

## 3. 保留什么

总览页：
- 骨架：顶栏锚点导航 → H1 问句 + 一句结论 + 原文出处一行 → 每节「标题就是结论 → 一张图 → 看什么 / 看到什么 / 为什么 / 所以呢」→ 页尾局限。（`overview_tpl.py` 的 `page` / `sec` / `QA`）
- 画图：`charts.py` 的线尾直接标名、灰底标时期、虚线标阈值、95% 区间须线。
- 深浅两套：`prefers-color-scheme` 加 `data-theme` 手动覆盖；数字列 `tabular-nums`；正文行长不超过 80 字。

看板：
- 浅深两套中性底、`baseRadius 8px`；标题字号改成 `headingFontSizes = ["24px", "16px", "14px"]`，`metricValueFontSize = "30px"`，和总览页五档对齐。
- 「同一模型全站同色」的做法（`COLORS` 字典），值按第 5 节换。
- 指标卡带问号说明，红黄绿只给增减和 R1 越线徽章，中英摘要分页签。

不保留：回测三方案「灰 + 绿 + 紫」。绿和状态绿撞，改成「颜色 = 模型、线型 = 训练方式」（第 5 节）。

## 4. 改什么（下个项目照这个出，本项目不回改）

下面的命令都在下个项目的仓库根目录跑。生成物指 `reports/*_overview.html`、`.streamlit/config.toml`、`reports/overview/style.css` 的 `:root` 段。

| # | 在哪 | 为什么 | 怎么改 |
|---|---|---|---|
| 1 | 总览脚本和看板里的系列颜色 | 类别用了状态色，「固定模型」「多批」被读成「坏」 | 系列一律取 `cat-1`、`cat-2`、`base`；红黄只给越线、观察徽章和阈值线 |
| 2 | 配色分散在 `style.css`、`config.toml`、`streamlit_app.py` 的 `COLORS / VARIANT_COLORS / INKS` | 同一项目两份配色，改一处漏一处；图里显式 `alt.Scale(range=...)` 不吃主题 | 一份 `design/tokens.toml`（浅深两套：底、卡片、文字、次要文字、线、网格、时期底色、强调、强调文字、类别 2 色、基线灰、状态 2 色）。`make tokens` 生成 `style.css` 的 `:root` 和 `config.toml` 的 `[theme.light/dark]`；Python 画图用 `tomllib` 读同一份 |
| 3 | `style.css` 字号和间距 | 18 种字号，间距 6 / 10 / 14 混用 | 字号五档 30 / 24 / 16 / 14 / 12（指标数字 / 页标题 / 卡片标题 / 正文 / 注释）；间距用 4 的倍数 |
| 4 | `style.css` 体量和命名 | 124 个类只用到 25 个；`arch`、`lane-h`、`mock`、`fd-*` 是 11-23 总结页遗留；`--mc / --lf / --loc / --must / --should / --may` 带着别处的含义 | 模板只带用到的类；变量改中性名：`--bg`、`--card`、`--ink`、`--ink2`、`--muted`、`--line`、`--line2`、`--grid`、`--accent`、`--accent-text`、`--accent-bg`、`--btn`、`--shadow`、`--cat1`、`--cat2`、`--base`、`--bad`、`--bad-bg`、`--warn`、`--warn-bg`（和 `round3/replica-report.html` 一致） |
| 5 | 「先看懂三个指标」概念卡 | 绿 / 紫 / 灰底没含义；手机上整张 SVG 缩小到看不清 | 改成 HTML 卡片：白卡 + 顶部 3px `cat-1` 线，三张一样；手机纵向排 |
| 6 | 图的容器 | 节卡片里再套一层图框；760 宽居中 | 图只留一层边框，左对齐正文列，宽度跟正文列（上限 960）；手机按 360 宽重画，不整张缩小 |
| 7 | 线尾名字、图例的文字颜色 | 现在用系列色写字，蓝、品红、灰在白卡上不到 4.5:1 | 名字用正文色，前面放 12px 系列色线段（线型和线一致）；单系列不要图例，标题里说清楚 |
| 8 | 状态徽章 | 「正常」用绿，会和类别色、和「好」混 | 只有越线（红，▲）、观察（黄，!）上色；正常用次要文字色加 ✓；三个都带文字 |
| 9 | 看板右上角「Deploy」 | 本地跑时露出开发者菜单，截图里多余 | `config.toml` 加 `[client] toolbarMode = "minimal"`（Streamlit 1.68 说明：只显示外部设置的菜单项，没有就整个隐藏） |

**完成标准**（每条能跑）：

1. `grep -nE "status-(bad|warn)" reports/overview/*.py app/*.py` 每一处都在徽章或阈值线的代码里（人工看一遍清单）；`grep -nE "#[0-9a-fA-F]{6}" reports/overview/*.py app/*.py` 无输出
2. `git grep -nE "#[0-9a-fA-F]{6}" -- . ':!design/tokens.toml' ':!.streamlit/config.toml' ':!reports/overview/style.css' ':!reports/*_overview.html' ':!docs/'` 无输出；改 tokens 一个值后 `make tokens && git diff --stat` 只动生成物
3. `grep -oE 'font-size:[0-9.]+px' reports/overview/style.css | sort -u` 只出 12、14、16、24、30；`grep -oE '(margin|padding|gap):[^;}]+' reports/overview/style.css | grep -oE '[0-9]+px' | sort -u` 每个值都能被 4 整除
4. `grep -cE -- '--(mc|lf|loc|must|should|may)\b' reports/overview/style.css` 为 0；类名逐个在示例页里查得到（同第 2 节命令）
5. 照 `round3/check_replica.py` 跑：390 和 1440 宽下页面不横向滚动，正文和图内最小字 ≥ 12px
6. Playwright 读 `figure` 和 `.qa` 的 `getBoundingClientRect().left` 相等；390 宽下 SVG 缩放比 ≥ 1
7. `python docs/design/default-style/check_contrast.py` 退出码 0；`grep -n 'style="fill:{col}' reports/overview/charts.py` 无输出
8. 徽章 HTML 里每个都有文字；`grep -c 'status-ok' reports/overview/style.css` 为 0
9. 截图右上角没有 Deploy

## 5. 方向：第 3 轮起只交一个版本

第 3 轮按 Oliver 的要求照大厂重做，交 `round3/replica-report.html` 这一个版本请确认。下面第 1、2 轮的三个方向留档：方向一的配色和规则沿用到复刻页（token 见下表，已换成复刻页实际值）；方向二、三是第 1 轮旧图，不再拿来比。

**复刻页 token**（`round3/replica-report.html` 的 `:root`，`check_contrast.py` 测的就是这组）

| token | 浅 | 深 |
|---|---|---|
| 底 `--bg` / 卡片 `--card` | `#f5f5f5` / `#ffffff` | `#141414` / `#1f1f1f` |
| 文字 `--ink` / 次要 `--ink2` / 注释 `--muted` | `#1f1f1f` / `#595959` / `#6b6b6b` | `#f0f0f0` / `#bfbfbf` / `#8c8c8c` |
| 线 `--line` / 边框 `--line2` / 网格 `--grid` | `#f0f0f0` / `#d9d9d9` / `#f0f0f0` | `#303030` / `#424242` / `#2a2a2a` |
| 强调 `--accent` / 强调文字 `--accent-text` / 选中底 `--accent-bg` / 主按钮 `--btn` | `#2a78d6` / `#1f68c4` / `#e8f1fc` / `#1f68c4` | `#3987e5` / `#5ba0f0` / `#14243a` / `#1f68c4` |
| 类别 `--cat1`（评分卡）/ `--cat2`（LightGBM）/ 基线 `--base` | `#2a78d6` / `#c2449a` / `#8c8c8c` | `#3987e5` / `#c2449a` / `#8a8a8a` |
| 状态 `--bad` / `--bad-bg`、`--warn` / `--warn-bg` | `#b42318` / `#fdecea`、`#8f5300` / `#fdf3e2` | `#f2836f` / `#3a1d19`、`#e6b25c` / `#35281a` |
| 阴影 `--shadow` | 三层 2–6px 淡阴影 | 无 |

以下是第 2 轮的三个方向（留档）。

**方向一：统一到看板那套（推荐）** — `direction-1-unify-dashboard.png`（桌面浅 / 深）、`direction-1-mobile.png`（390 宽浅 / 深）

| token | 浅 | 深 |
|---|---|---|
（第 2 轮 token 已被上面复刻页的表取代。）

- 只有两个类别色：蓝、品红。没有绿、橙、黄，避开红黄绿。本项目一张图最多两个模型，回测图里三种训练方式都是评分卡，用「颜色 = 模型、线型 = 训练方式」区分：实线每年重训、点线去掉危机、灰虚线固定模型（基线）。超过两个彩色系列就拆小图，或者归进灰色「其他」。
- 校验：`palette_check.txt`（dataviz 技能的 `validate_palette.js`，`--pairs all`，含红色盲、绿色盲、蓝黄色盲模拟）。蓝 ↔ 品红：浅色色盲 ΔE 10.4、正常视力 24.0；深色 12.7 / 24.2，全过。类别 ↔ 状态 8 对，最近的是品红 ↔ 越线红（浅色）色盲 ΔE 16.2、正常 17.1，全过（目标色盲 ≥ 8、正常 ≥ 15）。
- 对比度：`check_contrast.py`（第 3 轮已按复刻页更新）。文字 ≥ 4.5、图形 ≥ 3，浅深 34 项全过。
- 字体：HTML 用 `"PingFang SC", "Microsoft YaHei", "Noto Sans SC", system-ui, sans-serif`（Mac 苹方、Windows 雅黑、Linux 思源）。看板不设 `font`，用 Streamlit 默认 sans-serif，中文按系统回落到同样的苹方 / 雅黑；Streamlit 1.68 的 `font` 只认 sans-serif / serif / monospace、`fontFaces` 里定义的字体或字体 CSS 链接，不直接认系统字体名，所以不在主题里写死。
- 得：两份产出一眼是一家；看板只换颜色字典和加 `toolbarMode`。失：总览页没有衬线标题的「报告感」；类别只有两色，系列多的图要拆。

**方向二：报告感，衬线标题 + 墨绿** — `direction-2-report-serif.png`（第 1 轮图，配色没按第 2 轮重做）
- 保留总览页底色 `#f5f6f3`、墨绿 `#1d5d74`（深 `#6fb6cf`），看板跟着改；标题用 Noto Serif SC。
- 得：读起来像一份报告，给甲方看更正式。失：看板要换主色，衬线字体要用 `fontFaces` 加载（Mac、Windows 都不自带 Noto Serif SC，Windows 会回落到宋体）；图里的赭色 `#c26a2e` 靠近状态黄，选它的话类别色要按方向一的做法重挑重验。

**方向三：只修硬伤，两边各自保留** — `direction-3-fix-only.png`（第 1 轮图）
- 两边各用现在的配色，只换系列颜色、收字号、修手机。
- 得：改动最小。失：两套强调色继续并存；总览页的类别墨绿和状态绿同值，图里线和「正常」徽章同色。

## 6. 推荐方向一，临时规范 5 行

1. 字号 5 档：30 指标数字 / 24 页标题 / 16 卡片标题 / 14 正文 / 12 注释、轴、徽章；手机上不小于 12px。
2. 颜色 3 层：中性（底、卡片、文字、线）→ 一个强调蓝 → 类别两色按实体固定、全站同色，灰只给基线和「其他」；红、黄只表状态，状态必须带图标和文字，「正常」不上色。
3. 版式照大厂分析页：浅灰底、白卡片、8px 圆角、卡片头细线；顶部指标卡一排（数字 + 迷你趋势 + 较上期），下面「图卡 2/3 + 看什么 / 所以呢 1/3」；间距 4 的倍数，卡片不套卡片。
4. 每张图：标题一句结论；线尾用正文色写名字、配系列色线段；最多 4 个系列，彩色最多 2 个；单系列不要图例。
5. 一份 `tokens.toml` 生成 `style.css`、`config.toml`，Python 画图读同一份；桌面和 390 宽手机、浅深两套都截图看过，`check_contrast.py` 和色盲校验都过才算完。

## 7. 不做

- 不改本仓库的总览页和看板（单子写明）；第 4 节是下个项目的模板要求。
- 不写进 `data-model-workflow`，方向选定后主力另派执行员搬。
- 打印 / 导出 PDF 不在本单范围。
