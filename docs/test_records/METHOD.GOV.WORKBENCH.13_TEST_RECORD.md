# 工作台视角（v2.10.0）：默认落点=工作台 + 今日焦点 + 可信度条 + 下一轮队列 + 入口矩阵 测试记录

- schema: ledger-test-record/1
- cap_code: METHOD.GOV.WORKBENCH.13
- cap_name: 工作台视角（v2.10.0）：默认落点=工作台 + 今日焦点 + 可信度条 + 下一轮队列 + 入口矩阵
- source_report: governance/test_report.json
- source_digest: 968d8b7eca3ff88b
- source_sha256: 940e39ab1433394c16055512c4f7adac2f741f4c8da6341c243dedc7593ee40b
- report_generated_at: 2026-11-27 21:06 HKT
- generated_at: 2026-11-27T21:06:00+08:00
- time_basis: evidence_report
- 覆盖: ["tests/views/test_board_views.py"]
- 声明未覆盖: []
- 结果: 8 passed
- cases: ["_lld_test_board_views_42991.BoardViewsTest.test_board_analytics_contract", "_lld_test_board_views_42991.BoardViewsTest.test_board_contract_and_budget_include_new_views", "_lld_test_board_views_42991.BoardViewsTest.test_board_ux_contract", "_lld_test_board_views_42991.BoardViewsTest.test_board_visual_contract", "_lld_test_board_views_42991.BoardViewsTest.test_board_workbench_contract", "_lld_test_board_views_42991.BoardViewsTest.test_local_d3_contract", "_lld_test_board_views_42991.BoardViewsTest.test_template_has_all_work_views_and_anchors", "_lld_test_board_views_42991.BoardViewsTest.test_work_views_degrade_without_data"]

## 覆盖明细

| 测试文件 | 用例数 | 通过 | 未通过 |
| --- | --- | --- | --- |
| tests/views/test_board_views.py | 8 | 8 | 0 |

## 复算说明

本文件由 `scripts/gen_test_records.py` 从 `governance/test_report.json` 派生，**不要手改**。

- `source_digest` 取证据报告的 `evidence_binding.source_digest`（逐档源码摘要再摘要），是**主绑定锚点**：它证明这些用例在当前源码上跑过。报告重跑但源码不变时摘要不变，本记录仍然有效；源码变了则该对账失败，证据必须重跑；
- `source_sha256` 只是证据报告的字节摘要，作为兼容字段与字节留痕；报告时间戳变化会让它变动，但它不再是记录有效性的判据；
- `generated_at` / `report_generated_at` 取派生时的证据报告时刻（`time_basis: evidence_report`）：派生记录不自带墙钟时间，因此同一份报告重跑生成器得到逐字节相同的结果；
- `cases` 只含该能力声明的测试文件里**状态为 pass** 的真实用例，用例名逐字取自报告；
- 源码变化后重跑测试与生成器即刷新本记录；`--check` 会在记录与证据不一致时 exit 1。旧报告没有 `source_digest` 时本字段不写，护栏回退到 `source_sha256` 对账。

复核命令：

    python3 scripts/gen_test_records.py --check
