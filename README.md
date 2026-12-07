# credit-risk-stability · 贷前风控模型跨期稳定性

## Summary

An origination-time credit risk project on the Freddie Mac Single-Family Loan-Level Dataset (1999–2026). It builds a WOE scorecard and a LightGBM challenger, then measures how they decay across vintages that span the 2008 crisis and COVID forbearance, with a stability dashboard and business recommendations (cutoff, approval lift, limits of reject inference). Every number in the reports is rendered from `outputs/metrics.json` or `config/`, and `make check` enforces leakage, time-split, reproducibility, number-provenance and data red-line checks. Raw loan data is never committed.

**Status:** data, target, split, the five `make check` checks, both models (`reports/model_comparison.md`), the cross-vintage stability analysis with recalibration rules (`reports/stability.md`) the Streamlit stability dashboard (`app/`) and the business conclusions (`reports/business.md`: champion / challenger at equal bad rate, cutoff counterfactual, marginal band, DTI, limits of reject inference) are in place.

## 这是什么

用 Freddie Mac 公开的房贷贷款级数据，做一个「贷前」违约模型，再看它在不同年份发放的贷款上表现怎么衰减、什么时候该重新校准。

- 目标：发放后 24 个月内逾期 90 天以上或进入止赎（`config/target.yaml`）。
- 切分：按发放季度，训练 2005–2010、验证 2013–2014、跨期测试 2017–2024Q2，相邻段隔 24 个月防止标签成熟期重叠（`config/split.yaml`）。
- 特征：只用发放时就知道的字段，每个字段标了可用时点（`config/features.yaml`）。
- 字段说明：`docs/field_manual.md`；按年坏样本数：`docs/bad_counts.md`。
- 模型：WOE 评分卡和 LightGBM 用同一切分，参数在 `config/model.yaml`；对比报告 `reports/model_comparison.md`（改模板 `reports/model_comparison.tmpl.md`，数字全部来自 `outputs/metrics.json`）。
- 业务结论：同等坏账率下 LightGBM 能多批多少、批准线（cutoff）怎么定、边缘客群、DTI 可负担性有没有增量信息、拒绝推断为什么做不了，参数在 `config/business.yaml`；报告 `reports/business.md`（数字来自 `outputs/business.json`），按季度批准率在 `app/data/agg/approval_quarterly.csv`。
- 稳定性：按季度 PSI / CSI / AUC、固定模型 vs 每年滚动重训、危机期和疫情宽限期敏感性、再校准规则回测，参数在 `config/stability.yaml`；报告 `reports/stability.md`（数字来自 `outputs/stability.json`），按季度汇总表在 `app/data/agg/`（看板只读这些表）。

## 怎么跑

```bash
make setup        # 安装依赖、启用提交钩子
# 新 clone 不会包含被忽略的 data/raw/ 目录，先创建它：
#   mkdir -p data/raw
# 把 Clarity 下载的 sample_YYYY.zip 放进 data/raw/，每个解压到同名文件夹（不进仓库）：
#   cd data/raw && for z in sample_*.zip; do unzip -q $z -d ${z%.zip}; done && cd ../..
#   结果是 data/raw/sample_2005/sample_orig_2005.txt 这样的路径；manifest 同时记 zip 和解压出的文件
# make all 依次跑下面每一步，本机实测约 45 分钟（bad-counts 约 5 分钟、model 约 21 分钟）
make manifest     # 原始文件 sha256 → data/manifest.sha256
make bad-counts   # 按年坏样本数 → docs/bad_counts_raw.md
make frame        # 建模表 → data/interim/model_frame.parquet（不进仓库）
make model        # 评分卡 + LightGBM → outputs/metrics.json、reports/figures/calibration.png
make stability-frame  # 2005–2024Q2 全部有标签年份（含隔离年）→ data/interim/stability_frame.parquet（不进仓库）
make stability    # 稳定性分析 → outputs/stability.json、app/data/agg/*.csv、reports/figures/stability_*.png
make business     # 业务结论 → outputs/business.json、app/data/agg/approval_quarterly.csv、reports/figures/business_*.png
make report       # reports/*.tmpl.md 的占位符 → reports/*.md
make check
```

## 看板（`app/`）

Streamlit 稳定性监控看板：选发放季度和模型，看 PSI（对训练期、对上线前一年）、AUC、坏账率、实际 / 预测违约比，以及特征 CSI 和按年回测。界面中文为主，首屏摘要分「中文摘要 / English summary」两个标签。

- 只读 `app/data/agg/*.csv`（按季度、按年汇总，`make stability` 生成）、渲染好的文案 `app/summary.md`（英文）、`app/summary_zh.md`（中文）和 `config/` 里的阈值；不读行级数据，也不读 `outputs/`。`tests/test_app.py` 在运行时记录看板实际打开的文件，白名单之外就报红。
- 文案数字：改 `app/summary_zh.tmpl.md` 和 `app/summary.tmpl.md`（两份结论要一致，占位符同 `reports/`），再跑 `PYTHONPATH=src uv run python app/render_copy.py`。`make stability` / `make report` 之后要重跑这一步，否则 `tests/test_app.py` 报「stale」；`check_numbers` 也扫 `app/**/*.md`。
- CI 不装 streamlit，`tests/test_app.py` 里要跑看板的 4 条（运行时读文件白名单、绕过红测、冒烟）在 CI 上跳过，改看板后本机跑上面那条命令；文案过期和 R1 规则一致性在 CI 上照跑。
- 漂移提示：R1 按 `config/stability.yaml` 的连续季度数判定，单季越线只给黄色提示，不算行动信号。
- 批准率：第 6 张指标卡，按 `config/business.yaml` 的批准线算（`make business` 生成 `approval_quarterly.csv`）。数据只有已放款贷款，没有被拒申请人，所以是「在现有放款里收紧」的反事实。

本机预览（只绑 127.0.0.1）：

```bash
uv run --with-requirements app/requirements.txt streamlit run app/streamlit_app.py --server.address 127.0.0.1
# 打开 http://127.0.0.1:8501
uv run --with-requirements app/requirements.txt pytest -q tests/test_app.py   # 含 AppTest：运行时读文件白名单、冒烟测试
```

部署（Streamlit Community Cloud，免费、公开）：在 share.streamlit.io 用 GitHub 登录 → Create app → 仓库 `OliverOuyang/credit-risk-stability`、分支 `main`、入口 `app/streamlit_app.py`。依赖读入口同目录的 `app/requirements.txt`（不用 `uv.lock`，免得看板依赖改动牵动 `check_repro` 的锁文件哈希）。仓库更新后云端自动重新部署。

## 硬检查（`make check`）

`make check` 跑测试和 `checks/checks.yaml` 里的 7 个检查，任何一个不过就退出码 1 并列出违规位置；GitHub Actions 每次 push 和 PR 都跑。`make setup` 启用提交钩子，提交前对暂存文件跑红线检查。

检查用的公共库是 `checks/dmw.py`（来自 oliver-agent-kit 的 skill `data-model-workflow`，不要直接改这份拷贝）：

- 每个检查有三种结果：通过（0）、有问题（1）、没查成（3，比如 CI 上没有建模表）。没查成不会当通过。
- 有数据的机器上跑 `make check-record`：所有检查都真跑一遍，先重建建模表，再写 `outputs/data_check_record.json`（数据指纹、配置哈希、`src/` 和 `checks/` 的代码哈希、提交、各项结果），提交进仓库。CI 上没查成的项，只有这份记录还对得上当前数据和配置才算过，否则红：「本机重跑 `make check-record`」。
- `outputs/metrics.json`、`stability.json`、`business.json` 带 `provenance`（数据指纹、流水线配置哈希、`src/` 代码哈希、提交、依赖锁、种子、跑了几次），`check_repro` 核对它和当前一致。`crs.frame` 建表前先校验原始数据和 `data/manifest.sha256` 一致；换数据要先 `make manifest` 再提交。
- CI 先跑反向测试（合成数据，只证明检查代码会报红，不代表数据检查过）。
- `checks/protected.txt` 里的路径（`config/`、`checks/`、结果文件、参考指标等）在 PR 里有改动，CI 的 protected 任务就红，要 Oliver 在 Multica 单上确认后再合（临时办法，MULT-581）。

| 检查 | 拦什么 | 放行名单 |
| --- | --- | --- |
| `check_leakage` | 模型特征不是发放时可得；建模表里出现非特征列；训练段单特征 AUC 超过门槛 | `config/leakage_allowlist.yaml` |
| `check_split` | 相邻段不满 24 个月隔离期；测试段离表现截止不够；非日历截尾；某段坏样本不够下限；建模表里贷款跨段、分错段、未截尾 | — |
| `check_repro` | 依赖没锁；开发子集跑两次指标不一致，或和提交的参考值不一致 | — |
| `check_numbers` | 报告、作品集页、看板文案里的数字对不上 `metrics.json`、`config/` 或常量名单 | `config/constants_allowlist.yaml` |
| `check_redline` | 原始和中间数据、行级数据文件、Notebook 输出、贷款号、原始行样例、密钥 | `config/redline_allowlist.yaml` |
| `check_data` | 手造贷款测标签规则（提前还清、宽限、截尾、窗口边界）；建模表按年贷款数、坏样本数和 `docs/bad_counts_raw.md` 对不上；重复或格式不对的贷款号；字段超出官方取值范围、缺失率超限；原始文件行数和对账表不符 | 阈值在 `config/data_checks.yaml` |
| `check_training` | LightGBM 早停没触发或停得过早；训练段和验证段 AUC 差距超限；LightGBM 的差距比评分卡大太多（过拟合） | 阈值在 `config/model.yaml` 的 `training_checks` |

- 建模表约定：`data/interim/model_frame.parquet`，一行一笔贷款，列为特征加 `loan_id`、`segment`、`bad`、`first_payment_date` 等（见 `checks/common.py`）。有这个文件时，防泄漏和时间切分检查会连数据一起查。
- 有数据才查：`check_data` 的建模表对账、取值范围、缺失率和原始行数要本机有 `data/interim`、`data/raw`。CI 没有这两样，这几项报「没查成」，靠检查记录覆盖。
- 原始文件指纹：`make verify-raw` 重算 sha256 并和 `data/manifest.sha256` 比对。

## 数据许可

数据来自 [Freddie Mac Single-Family Loan-Level Dataset](https://www.freddiemac.com/research/datasets/sf-loanlevel-dataset)，按其条款仅作非商业研究使用。本仓库只发布代码、配置、汇总结果和图，不包含、也不能还原任何贷款级原始数据。
