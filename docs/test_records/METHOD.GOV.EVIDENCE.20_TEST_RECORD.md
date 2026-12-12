# 证据账本（原始依据层 / 过期检测） 测试记录

- schema: ledger-test-record/1
- cap_code: METHOD.GOV.EVIDENCE.20
- cap_name: 证据账本（原始依据层 / 过期检测）
- source_report: governance/test_report.json
- source_digest: 5a21eb59090e9246
- source_sha256: 98d8b5b11674a640121daab51b2fe0680f8294603506e9d8d709431e66ca5f96
- report_generated_at: 2026-12-12 22:11 HKT
- generated_at: 2026-12-12T22:11:00+08:00
- time_basis: evidence_report
- 覆盖: ["tests/tooling/test_evidence_ledger.py"]
- 声明未覆盖: []
- 结果: 16 passed
- cases: ["_lld_test_evidence_ledger_65451.LedgerTest.test_build_extracts_evidence", "_lld_test_evidence_ledger_65451.LedgerTest.test_build_freezes_four_states", "_lld_test_evidence_ledger_65451.LedgerTest.test_check_accepts_legacy_ledger_without_state", "_lld_test_evidence_ledger_65451.LedgerTest.test_check_rejects_absolute_path", "_lld_test_evidence_ledger_65451.LedgerTest.test_check_rejects_bad_sha256_and_wrong_summary", "_lld_test_evidence_ledger_65451.LedgerTest.test_check_rejects_invalid_state", "_lld_test_evidence_ledger_65451.LedgerTest.test_check_rejects_state_inconsistent_with_facts", "_lld_test_evidence_ledger_65451.LedgerTest.test_diff_catches_digest_and_freshness_change", "_lld_test_evidence_ledger_65451.LedgerTest.test_explain_distinguishes_digest_states", "_lld_test_evidence_ledger_65451.LedgerTest.test_explain_is_human_chinese", "_lld_test_evidence_ledger_65451.LedgerTest.test_explain_marks_missing_and_stale", "_lld_test_evidence_ledger_65451.LedgerTest.test_explain_unknown_cap", "_lld_test_evidence_ledger_65451.LedgerTest.test_frozen_state_covers_all_four_values", "_lld_test_evidence_ledger_65451.LedgerTest.test_missing_evidence_reported", "_lld_test_evidence_ledger_65451.LedgerTest.test_report_bound_false_when_not_in_report", "_lld_test_evidence_ledger_65451.LedgerTest.test_unbound_evidence_has_no_fabricated_digest"]

## 覆盖明细

| 测试文件 | 用例数 | 通过 | 未通过 |
| --- | --- | --- | --- |
| tests/tooling/test_evidence_ledger.py | 16 | 16 | 0 |

## 复算说明

本文件由 `scripts/gen_test_records.py` 从 `governance/test_report.json` 派生，**不要手改**。

- `source_digest` 取证据报告的 `evidence_binding.source_digest`（逐档源码摘要再摘要），是**主绑定锚点**：它证明这些用例在当前源码上跑过。报告重跑但源码不变时摘要不变，本记录仍然有效；源码变了则该对账失败，证据必须重跑；
- `source_sha256` 只是证据报告的字节摘要，作为兼容字段与字节留痕；报告时间戳变化会让它变动，但它不再是记录有效性的判据；
- `generated_at` / `report_generated_at` 取派生时的证据报告时刻（`time_basis: evidence_report`）：派生记录不自带墙钟时间，因此同一份报告重跑生成器得到逐字节相同的结果；
- `cases` 只含该能力声明的测试文件里**状态为 pass** 的真实用例，用例名逐字取自报告；
- 源码变化后重跑测试与生成器即刷新本记录；`--check` 会在记录与证据不一致时 exit 1。旧报告没有 `source_digest` 时本字段不写，护栏回退到 `source_sha256` 对账。

复核命令：

    python3 scripts/gen_test_records.py --check
