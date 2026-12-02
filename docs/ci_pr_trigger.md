# PR 不触发 pull_request 运行（MULT-667）

时间均为 UTC，2026-12-02。

## 原因

GitHub 平台事故，不是本仓库的问题（根据时间吻合和事件迟到推断；GitHub 未单独确认本仓库受影响）。

- [Incident with Webhooks and Actions](https://stspg.io/1vhl5mtky7g3)：16:26 开始，写本文时（18:17）仍在调查。状态页原文：部分 Actions 运行会延迟或起不来；17:42 起 Pull Requests 也降级。
- 最后一次正常触发是 10:23（#14，MULT-590）。之后到 17:25（#15）之间仓库没有新的 PR 活动，所以“10:23 之后不触发”实际是 17:25 之后。
- 事件是迟到，不是全没了：#17 在 17:44 建，head `e81431d` 的 pull_request 运行 18:14 才出现（晚约 30 分钟）；#18 在 17:56 建，运行 18:12 才出现（晚约 16 分钟），「受保护文件」正确报红。
- 复现：临时草稿 PR #20（空提交，18:16:59 建），到 18:19:40 只有 push 运行，没有 pull_request 运行；已关、分支已删。事故期间，这么短的观察分不出迟到还是丢失。
- 同一时段 push 运行照常出现。为什么只有 pull_request 受影响：未知。
- 有些事件可能永远不会补。GitHub 在 2026-11-09 事故复盘里写过 Actions 会跳过超过 30 分钟的事件；#15、#16、#19 写本文时没有 pull_request 运行。

连带问题（本仓库自己的）：`protected` 只在 pull_request 时跑，事件丢了以后页面显示「跳过」或没有这一项；`main` 没有分支保护和 ruleset，什么都拦不住合并。#18 就在 `protected` 红的状态下可以合并（该次改动用户已在 MULT-657 确认）。

## 已排除

- 工作流文件：10:23 前后没改过，状态 active。
- 仓库 Actions 设置：启用，允许全部 action。
- PR 状态：不冲突、非草稿的 PR 一样不触发；作者是仓库主人。
- webhook：仓库没有自建 webhook（`hooks` 返回空），没有投递记录可查；Actions 的事件投递在 GitHub 内部，看不到。
- 额度：公开仓库用标准 runner 不扣分钟数，且同期 push 运行正常。账单接口需要 `user` 权限，没有查。

## 推荐修法

事故本身只能等 GitHub 修好。丢掉的事件要补，就往 PR 分支再推一个提交。

建议再让 `protected` 不只依赖 pull_request 事件。改 `.github/workflows/check.yml`（受保护路径，要 Oliver 确认；本单不改）：

```yaml
  protected:
    if: github.ref != 'refs/heads/main'
    ...
        run: uv run python -m checks.dmw protected --base origin/${{ github.base_ref || 'main' }}
```

步骤：开分支改这两行 → 开 PR → 本机跑 `uv run python -m checks.dmw protected --base origin/main`（会报改了工作流文件）→ Oliver 确认后合并。

- 最大副作用：改受保护文件的分支，push 时就会红（还没开 PR 也红）；事件正常时每个提交会有两份 `protected` 结果。push 时固定和 `main` 比，目标不是 `main` 的分支会多报。
- 局限：push 事件在别的事故里同样可能丢；没有分支保护，红了或缺了也能点合并。所以合并前仍要看到 `protected` 是成功（失败则要有确认），「跳过」或缺失不算过，此时本机跑上面那条命令。
- 修好后怎么验证：推一个只改 `checks/` 下注释的临时分支，不开 PR，应看到 push 运行里 `protected` 变红；再推一个只改 `docs/` 的临时分支，应为绿。看完删分支。

没推荐「设必过检查」：GitHub 把条件跳过的 job [当通过](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-jobs-with-conditions)，单加它拦不住现在这种情况，还会在事故时卡住合并、挡住直接推 `main`。
