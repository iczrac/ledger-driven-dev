# 升级与迁移引擎 测试记录

- schema: ledger-test-record/1
- cap_code: METHOD.GOV.UPGRADE.02
- cap_name: 升级与迁移引擎
- source_report: governance/test_report.json
- source_digest: 75726c1ab12b53af
- source_sha256: 328b4376b11dbc42b9b34f67654eb397397cd90e15cdbfe3507f06d9f90dd0fe
- report_generated_at: 2026-12-01 21:28 HKT
- generated_at: 2026-12-01T21:28:00+08:00
- time_basis: evidence_report
- 覆盖: ["tests/meta/test_upgrade.py"]
- 声明未覆盖: []
- 结果: 20 passed
- cases: ["_lld_test_upgrade_54691.ProjectionPolicyTest.test_codec_copies_agree", "_lld_test_upgrade_54691.ProjectionPolicyTest.test_opted_out_report_does_not_trigger_m8", "_lld_test_upgrade_54691.ProjectionPolicyTest.test_policy_change_preserves_fingerprint_and_history", "_lld_test_upgrade_54691.UpgradeTest.test_apply_is_approved_backed_up_and_verifiable", "_lld_test_upgrade_54691.UpgradeTest.test_apply_is_idempotent", "_lld_test_upgrade_54691.UpgradeTest.test_apply_requires_human_approval", "_lld_test_upgrade_54691.UpgradeTest.test_cli_apply_without_approval_is_rejected", "_lld_test_upgrade_54691.UpgradeTest.test_cli_plan_json_is_deterministic_and_leak_free", "_lld_test_upgrade_54691.UpgradeTest.test_definitions_selfcheck", "_lld_test_upgrade_54691.UpgradeTest.test_plan_detects_tool_drift", "_lld_test_upgrade_54691.UpgradeTest.test_plan_is_read_only_deterministic_and_leak_free", "_lld_test_upgrade_54691.UpgradeTest.test_rollback_restores_state_and_writes_receipt", "_lld_test_upgrade_54691.UpgradeTest.test_two_digit_minor_is_semver_not_string", "_lld_test_upgrade_54691.UpgradeTest.test_unsupported_version_and_frozen_block", "_lld_test_upgrade_54691.UpgradeTest.test_verify_flags_stale_evidence", "_lld_test_upgrade_54691.UpgradeV130Test.test_m8_writes_activation_placeholder_without_report", "_lld_test_upgrade_54691.UpgradeV130Test.test_plan_converges_without_test_report", "_lld_test_upgrade_54691.UpgradeV130Test.test_plan_reports_ontology_rebind_need", "_lld_test_upgrade_54691.UpgradeV130Test.test_post_upgrade_report_is_generated_in_target", "_lld_test_upgrade_54691.UpgradeV130Test.test_post_upgrade_steps_are_conditional"]

## 覆盖明细

| 测试文件 | 用例数 | 通过 | 未通过 |
| --- | --- | --- | --- |
| tests/meta/test_upgrade.py | 20 | 20 | 0 |

## 复算说明

本文件由 `scripts/gen_test_records.py` 从 `governance/test_report.json` 派生，**不要手改**。

- `source_digest` 取证据报告的 `evidence_binding.source_digest`（逐档源码摘要再摘要），是**主绑定锚点**：它证明这些用例在当前源码上跑过。报告重跑但源码不变时摘要不变，本记录仍然有效；源码变了则该对账失败，证据必须重跑；
- `source_sha256` 只是证据报告的字节摘要，作为兼容字段与字节留痕；报告时间戳变化会让它变动，但它不再是记录有效性的判据；
- `generated_at` / `report_generated_at` 取派生时的证据报告时刻（`time_basis: evidence_report`）：派生记录不自带墙钟时间，因此同一份报告重跑生成器得到逐字节相同的结果；
- `cases` 只含该能力声明的测试文件里**状态为 pass** 的真实用例，用例名逐字取自报告；
- 源码变化后重跑测试与生成器即刷新本记录；`--check` 会在记录与证据不一致时 exit 1。旧报告没有 `source_digest` 时本字段不写，护栏回退到 `source_sha256` 对账。

复核命令：

    python3 scripts/gen_test_records.py --check
