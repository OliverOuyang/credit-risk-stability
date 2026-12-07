<!-- 模板：改 app/summary_zh.tmpl.md，再跑 `PYTHONPATH=src uv run python app/render_copy.py`。数字全部是占位符，从 outputs/stability.json、outputs/metrics.json 或 config/ 渲染；app/summary_zh.md 过期时 tests/test_app.py 报红。英文版是 app/summary.tmpl.md，两份结论要一致。 -->

**一句话**：评分卡和 LightGBM 两个贷前违约模型，用 {{config.split.segments.train.start}}–{{config.split.segments.train.end}} 发放的 Freddie Mac 房贷训练一次，再按发放季度监控到 {{stability.quarters.last}}，共 {{stability.quarters.n}} 个季度。违约 = 发放后 {{config.target.performance_months}} 个月内逾期 90 天以上或进入止赎。

- **漂移报警要和近期比。** 和训练期比，测试期 {{stability.quarters.test}} 个季度里评分卡有 {{stability.rules.scorecard.test_quarters_act}} 个超过行动线 {{stability.psi_thresholds.1}}，主因是利率（测试期利率 CSI 平均 {{stability.csi_mean_test.original_interest_rate:.2f}}）。改成和每年上线前一年的全部申请比（固定口径），连续 {{config.stability.rules.consecutive_quarters}} 个季度越线才报警，评分卡只在 {{stability.rules.scorecard.ref_rolling_fired_act}} 报警，对应再融资潮和加息。
- **固定模型的区分度 2017–2020 年下降、之后回升（评分卡 AUC {{stability.annual.2017.scorecard.fixed.auc.est:.3f}} → {{stability.annual.2020.scorecard.fixed.auc.est:.3f}} → 2024 年 {{stability.annual.2024.scorecard.fixed.auc.est:.3f}}），比重训差的部分有一块来自训练集里的危机年份。** 每年重训比固定模型显著更好的年份：评分卡 {{stability.rules.scorecard.years_rolling_better}}；只把危机年份从老训练集删掉，就在 {{stability.rules.scorecard.years_no_crisis_better}} 显著更好。
- **两个固定模型都高估违约。** 危机和疫情以外的时期，实际 / 预测违约：评分卡 {{stability.periods.normal.scorecard.oe:.2f}}，LightGBM {{stability.periods.normal.lightgbm.oe:.2f}}。用 {{config.stability.recalibration.fit_year_back}} 年前（表现期已满）的数据做 Platt 再校准，评分卡落进容忍带 {{config.stability.rules.oe_band.0}}–{{config.stability.rules.oe_band.1}} 的只有 {{stability.rules.scorecard.years_policy_in_band}} 年（它的参照年在验证段里）；升级到人工复核的年份按「维持原模型」算，所以这个数偏悲观。滚动重训的模型同样不准，校准要靠人工判断。
- **建议。** 区分度的证据支持每年重训：训练集去掉危机年份，疫情宽限年份剔除或降权（2024 年 LightGBM 的滚动训练窗含疫情年份，和去掉危机的固定模型比，AUC 差 {{stability.annual.2024.lightgbm.delta_rolling_minus_no_crisis.est:.4f}}，区间刚好跨 0，证据偏弱），再加利率等宏观因素的人工判断。
- **2019–2020 年的下跌要小心读。** 疫情宽限不晚于第一次坏事件（含同月）的贷款被剔出主样本（先坏后宽限的留下算坏），观察到的坏账率因此偏低（2019 年发放：剔除后 {{stability.annual.2019.sample.bad_rate:.2%}}，保留时 {{stability.annual.2019.sample.bad_rate_incl_assisted:.2%}}，宽限期内的逾期也算成违约）；2020 年的 AUC 下跌有一部分来自这个口径，2019 年不是。

页面上的数字全部来自汇总表（`app/data/agg/`）和项目配置，不用、也不发布单笔贷款数据。
