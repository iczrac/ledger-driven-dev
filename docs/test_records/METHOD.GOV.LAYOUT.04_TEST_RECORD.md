# 文件布局契约 测试记录

- schema: ledger-test-record/1
- cap_code: METHOD.GOV.LAYOUT.04
- cap_name: 文件布局契约
- source_report: governance/test_report.json
- source_digest: d5239ce7bb889927
- source_sha256: 490d32d92728fff07bd610a7fffcefe395698bd76e2158f8c57290c6d6d04b64
- report_generated_at: 2026-12-01 23:57 HKT
- generated_at: 2026-12-01T23:57:00+08:00
- time_basis: evidence_report
- 覆盖: ["tests/meta/test_layout.py"]
- 声明未覆盖: []
- 结果: 14 passed
- cases: ["_lld_test_layout_16165.LayoutDefinitionTest.test_check_catches_producer_drift", "_lld_test_layout_16165.LayoutDefinitionTest.test_cli_check_and_json", "_lld_test_layout_16165.LayoutDefinitionTest.test_definition_passes_selfcheck", "_lld_test_layout_16165.LayoutDefinitionTest.test_derived_layer_is_never_manual", "_lld_test_layout_16165.LayoutDefinitionTest.test_ledger_fields_are_not_files", "_lld_test_layout_16165.LayoutDefinitionTest.test_no_absolute_paths_in_definition", "_lld_test_layout_16165.LayoutDefinitionTest.test_render_is_deterministic_and_synced", "_lld_test_layout_16165.LayoutDiffTest.test_brownfield_draft_is_detected", "_lld_test_layout_16165.LayoutDiffTest.test_demo_is_governed_and_diff_is_readonly", "_lld_test_layout_16165.LayoutDiffTest.test_empty_project_is_bootstrap", "_lld_test_layout_16165.LayoutDiffTest.test_greenfield_bootstrap_has_eight_files", "_lld_test_layout_16165.LayoutDiffTest.test_ignored_cache_is_not_unexpected", "_lld_test_layout_16165.LayoutDiffTest.test_missing_target_fails_closed", "_lld_test_layout_16165.LayoutDiffTest.test_unexpected_governance_file_is_flagged"]

## 覆盖明细

| 测试文件 | 用例数 | 通过 | 未通过 |
| --- | --- | --- | --- |
| tests/meta/test_layout.py | 14 | 14 | 0 |

## 复算说明

本文件由 `scripts/gen_test_records.py` 从 `governance/test_report.json` 派生，**不要手改**。

- `source_digest` 取证据报告的 `evidence_binding.source_digest`（逐档源码摘要再摘要），是**主绑定锚点**：它证明这些用例在当前源码上跑过。报告重跑但源码不变时摘要不变，本记录仍然有效；源码变了则该对账失败，证据必须重跑；
- `source_sha256` 只是证据报告的字节摘要，作为兼容字段与字节留痕；报告时间戳变化会让它变动，但它不再是记录有效性的判据；
- `generated_at` / `report_generated_at` 取派生时的证据报告时刻（`time_basis: evidence_report`）：派生记录不自带墙钟时间，因此同一份报告重跑生成器得到逐字节相同的结果；
- `cases` 只含该能力声明的测试文件里**状态为 pass** 的真实用例，用例名逐字取自报告；
- 源码变化后重跑测试与生成器即刷新本记录；`--check` 会在记录与证据不一致时 exit 1。旧报告没有 `source_digest` 时本字段不写，护栏回退到 `source_sha256` 对账。

复核命令：

    python3 scripts/gen_test_records.py --check
