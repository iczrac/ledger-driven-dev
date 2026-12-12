# 反向回流观察通道 测试记录

- schema: ledger-test-record/1
- cap_code: METHOD.GOV.FEEDBACK.01
- cap_name: 反向回流观察通道
- source_report: governance/test_report.json
- source_digest: 3ca23f37ddb1190c
- source_sha256: 469342de9c651764754313108ca5dc3b866123ba61e0e1fee4125a0d48e8ecfc
- report_generated_at: 2026-12-13 04:59 HKT
- generated_at: 2026-12-13T04:59:00+08:00
- time_basis: evidence_report
- 覆盖: ["tests/meta/test_feedback.py"]
- 声明未覆盖: []
- 结果: 13 passed
- cases: ["_lld_test_feedback_36762.AppendOnlyTest.test_existing_row_wins_over_fresh_open_row", "_lld_test_feedback_36762.AppendOnlyTest.test_export_creates_file_when_absent", "_lld_test_feedback_36762.AppendOnlyTest.test_export_preserves_closed_evidence_and_is_idempotent", "_lld_test_feedback_36762.AppendOnlyTest.test_merge_is_idempotent_and_order_stable", "_lld_test_feedback_36762.ClosureTest.test_artifact_ref_must_exist", "_lld_test_feedback_36762.ClosureTest.test_closed_without_disposition_fails_then_passes", "_lld_test_feedback_36762.ClosureTest.test_fingerprint_blocks_manual_edit", "_lld_test_feedback_36762.ClosureTest.test_triage_requires_artifact_for_four_products", "_lld_test_feedback_36762.ClosureTest.test_wontfix_needs_reason_but_no_artifact", "_lld_test_feedback_36762.ExportTest.test_read_only_and_idempotent", "_lld_test_feedback_36762.ExportTest.test_redact_is_data_driven_not_hardcoded", "_lld_test_feedback_36762.ExportTest.test_version_gap_and_legacy_verifier_are_observations", "_lld_test_feedback_36762.ExportTest.test_write_requires_human_approval"]

## 覆盖明细

| 测试文件 | 用例数 | 通过 | 未通过 |
| --- | --- | --- | --- |
| tests/meta/test_feedback.py | 13 | 13 | 0 |

## 复算说明

本文件由 `scripts/gen_test_records.py` 从 `governance/test_report.json` 派生，**不要手改**。

- `source_digest` 取证据报告的 `evidence_binding.source_digest`（逐档源码摘要再摘要），是**主绑定锚点**：它证明这些用例在当前源码上跑过。报告重跑但源码不变时摘要不变，本记录仍然有效；源码变了则该对账失败，证据必须重跑；
- `source_sha256` 只是证据报告的字节摘要，作为兼容字段与字节留痕；报告时间戳变化会让它变动，但它不再是记录有效性的判据；
- `generated_at` / `report_generated_at` 取派生时的证据报告时刻（`time_basis: evidence_report`）：派生记录不自带墙钟时间，因此同一份报告重跑生成器得到逐字节相同的结果；
- `cases` 只含该能力声明的测试文件里**状态为 pass** 的真实用例，用例名逐字取自报告；
- 源码变化后重跑测试与生成器即刷新本记录；`--check` 会在记录与证据不一致时 exit 1。旧报告没有 `source_digest` 时本字段不写，护栏回退到 `source_sha256` 对账。

复核命令：

    python3 scripts/gen_test_records.py --check
