## 复跑环境

- 执行模型：OpenAI Codex（非 Claude）。
- 复跑目录：全新 clone；原始输入仅从本机既有的 `sample_*.zip` 复制后，依 README 解压；未读取贷款级文件内容。
- 复跑基线：`fc5ccc6899c9aa52c4ca28d563e4cd5656130071`（当时的 main）。开始于 2026-11-30，结束于 2026-12-01；完整 `make all` 成功。
- 结果：`pytest` 66 passed；`leakage`、`split`、`repro`、`numbers`、`redline`、`data`、`training` 均为 ok。

## 差异

差异：无。

复跑结束时 `git status --porcelain` 仅为未跟踪的本地日志 `rerun.log`；`git diff --stat` 为空。已提交的生成物（`outputs/`、`docs/bad_counts_raw.md`、`data/manifest.sha256`、`app/data/agg/`、`reports/`）均未改动，因此无数字键需要用 `checks/check_repro.py` 展开差异。

## README 缺漏

- 踩坑：新 clone 不包含被 Git 忽略的 `data/raw/`，直接复制压缩包会失败。改动：在「怎么跑」中先写明 `mkdir -p data/raw`，再放入和解压 `sample_*.zip`。

## 代码审阅

- `src/crs/target.py:35-41`：24 个月的截尾通过首还款月加 23 个月与 `performance_cutoff` 比较实现；边界与「首月计为第 1 个月」一致，未发现 off-by-one。`loan_age.between(1, months)` 随后严格限制标签窗口。
- `src/crs/target.py:52-57`：在「先坏就算坏」口径下，`only_before_first_bad` 只把发生在首坏之前的剔除事件记为排除；这与坏样本不因随后宽限/剔除被抹掉的口径一致。
- `src/crs/frame.py:41-49`：建议后续硬化边界数据测试：代码按 `sample_{y}` 文件夹枚举，再按贷款号中的年份/季度筛选；而 `target.py:70-72` 已注明单个文件可含相邻年份贷款。若测试段首年记录落在前一年文件夹，可能遗漏。此次 `check_data` 与全流程复跑均通过，未观察到造成差异；这是边界覆盖风险，不是本次阻塞问题。
