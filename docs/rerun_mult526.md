## 复跑环境

- 执行模型：OpenAI Codex（gpt-5.6-terra，非 Claude）。
- 复跑目录：全新 clone；原始输入仅从本机既有的 `sample_*.zip` 复制后，依 README 解压；未读取贷款级文件内容。
- 复跑基线：`fc5ccc6899c9aa52c4ca28d563e4cd5656130071`（当时的 main）。开始于 2026-11-30，结束于 2026-11-30 01:02 PST（09:02 UTC）；完整 `make all` 成功。后续 main 的 PR #12、#13 还改了管道代码（含 provenance 与 manifest 闸门），本次未重新训练覆盖这些代码，但不涉及已比对的数字产物。
- 结果：`pytest` 66 passed；`leakage`、`split`、`repro`、`numbers`、`redline`、`data`、`training` 均为 ok。

## 差异

差异：无。

复跑结束时 `git status --porcelain` 仅为未跟踪的本地日志 `rerun.log`；`git diff --stat` 为空。已提交的生成物（`outputs/`、`docs/bad_counts_raw.md`、`data/manifest.sha256`、`app/data/agg/`、`reports/`）均未改动，因此无数字键需要用 `checks/check_repro.py` 展开差异。原 `rerun.log` 已在提交报告前清理；2026-12-02 用同一复跑目录重跑 `make check` 替代留存证据：66 passed，7 项检查均为 ok，复查时工作树仅有临时 `check.log`。

## README 缺漏

- 踩坑：新 clone 不包含被 Git 忽略的 `data/raw/`，直接复制压缩包会失败。改动：在「怎么跑」中先写明 `mkdir -p data/raw`，再放入和解压 `sample_*.zip`。

## 代码审阅

- `src/crs/target.py:35-41`：24 个月的截尾通过首还款月加 23 个月与 `performance_cutoff` 比较实现；边界与「首月计为第 1 个月」一致，未发现 off-by-one。`loan_age.between(1, months)` 随后严格限制标签窗口。
- `src/crs/target.py:9-13, 23-25`：读取使用 0 基列下标；代码注释称其来自官方 `file_layout.xlsx`，但该文件不随仓库或 README 提供，故本次未能独立逐列核对。已核对代码涵盖的字段名称与 `docs/field_manual.md` 的贷款号、首还款月、逾期状态、贷款账龄、零余额码、宽限/灾害/延期字段一致；仍建议将官方布局的版本或校验表纳入测试资产。
- `src/crs/target.py:52-59`：`only_before_first_bad` 只保证剔除事件发生在首坏之前才排除；宽限/灾害/延期标记不分先后，窗口内出现即设 `assisted=1`。后续主样本会删除 assisted 贷款；例如第 10 个月已坏、第 15 个月进宽限的贷款仍会移出主样本。这是 `config/target.yaml` 对 DDLPI 宽限呈现逾期的有意处理，不等同于「先坏就算坏」。按 `docs/bad_counts_raw.md`，受影响坏样本为 `bads_incl_assisted - bads_main`；例如 2019 年为 2,204（2,315 - 111），2020 年为 729（832 - 103）。是否调整此业务口径需主力/用户决定。
- `src/crs/frame.py:41-49`：建议后续硬化边界数据测试：代码按 `sample_{y}` 文件夹枚举，再按贷款号中的年份/季度筛选；而 `target.py:72-75` 已注明单个文件可含相邻年份贷款。若测试段首年记录落在前一年文件夹，可能遗漏。此次 `check_data` 与全流程复跑均通过，未观察到造成差异；这是边界覆盖风险，不是本次阻塞问题，补测试超出本单允许路径。
