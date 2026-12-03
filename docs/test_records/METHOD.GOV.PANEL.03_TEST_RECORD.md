# 节点工作台 测试记录

- schema: ledger-test-record/1
- cap_code: METHOD.GOV.PANEL.03
- cap_name: 节点工作台
- source_report: governance/test_report.json
- source_digest: 033da3bb24f6dae7
- source_sha256: 11ed206d3792ba982b469d592cdc7118b6f01aa9a975c8e0574c068eeca919de
- report_generated_at: 2026-12-03 18:50 HKT
- generated_at: 2026-12-03T18:50:00+08:00
- time_basis: evidence_report
- 覆盖: ["tests/views/test_work_panel.py"]
- 声明未覆盖: []
- 结果: 16 passed
- cases: ["_lld_test_work_panel_12109.CloseConditionTest.test_close_requires_resolution_when_condition_present", "_lld_test_work_panel_12109.CloseConditionTest.test_declared_capability_allows_open", "_lld_test_work_panel_12109.CloseConditionTest.test_file_exists_uses_project_root", "_lld_test_work_panel_12109.CloseConditionTest.test_manual_never_auto_satisfied", "_lld_test_work_panel_12109.CloseConditionTest.test_unknown_kind_is_rejected", "_lld_test_work_panel_12109.CloseConditionTest.test_verified_capability_blocks_open", "_lld_test_work_panel_12109.ImportReportTest.test_dry_run_and_human_approval", "_lld_test_work_panel_12109.ImportReportTest.test_empty_report_never_green", "_lld_test_work_panel_12109.ImportReportTest.test_three_adapters_autodetect", "_lld_test_work_panel_12109.WorkPanelTest.test_add_and_close_require_approval_and_are_deterministic", "_lld_test_work_panel_12109.WorkPanelTest.test_node_summary_scopes_work_items", "_lld_test_work_panel_12109.WorkPanelTest.test_sync_tests_binding_and_24_invariants", "_lld_test_work_panel_12109.WorkPanelTest.test_sync_tests_respects_opt_out_declaration", "_lld_test_work_panel_12109.WorkPanelTest.test_tampered_projection_fails_verifier", "_lld_test_work_panel_12109.WorkPanelTest.test_validation_rejects_bad_scope_and_refs", "_lld_test_work_panel_12109.WorkPanelTest.test_work_panel_check_on_demo_is_clean"]

## 覆盖明细

| 测试文件 | 用例数 | 通过 | 未通过 |
| --- | --- | --- | --- |
| tests/views/test_work_panel.py | 16 | 16 | 0 |

## 复算说明

本文件由 `scripts/gen_test_records.py` 从 `governance/test_report.json` 派生，**不要手改**。

- `source_digest` 取证据报告的 `evidence_binding.source_digest`（逐档源码摘要再摘要），是**主绑定锚点**：它证明这些用例在当前源码上跑过。报告重跑但源码不变时摘要不变，本记录仍然有效；源码变了则该对账失败，证据必须重跑；
- `source_sha256` 只是证据报告的字节摘要，作为兼容字段与字节留痕；报告时间戳变化会让它变动，但它不再是记录有效性的判据；
- `generated_at` / `report_generated_at` 取派生时的证据报告时刻（`time_basis: evidence_report`）：派生记录不自带墙钟时间，因此同一份报告重跑生成器得到逐字节相同的结果；
- `cases` 只含该能力声明的测试文件里**状态为 pass** 的真实用例，用例名逐字取自报告；
- 源码变化后重跑测试与生成器即刷新本记录；`--check` 会在记录与证据不一致时 exit 1。旧报告没有 `source_digest` 时本字段不写，护栏回退到 `source_sha256` 对账。

复核命令：

    python3 scripts/gen_test_records.py --check
