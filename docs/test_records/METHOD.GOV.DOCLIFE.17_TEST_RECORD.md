# 文档信任硬门（契约/实现/单测齐备；check 仍 shadow，待人工批准升硬门） 测试记录

- schema: ledger-test-record/1
- cap_code: METHOD.GOV.DOCLIFE.17
- cap_name: 文档信任硬门（契约/实现/单测齐备；check 仍 shadow，待人工批准升硬门）
- source_report: governance/test_report.json
- source_digest: 19b309c056096575
- source_sha256: b7149fcb56a2aa7cf62d4306488579490b15f4da8546313dd52950065599530d
- report_generated_at: 2026-12-07 23:19 HKT
- generated_at: 2026-12-07T23:19:00+08:00
- time_basis: evidence_report
- 覆盖: ["tests/routing/test_doc_lifecycle_core.py", "tests/routing/test_doc_lifecycle_skill.py"]
- 声明未覆盖: []
- 结果: 19 passed
- cases: ["_lld_test_doc_lifecycle_core_63849.ApprovalGateTest.test_approve_requires_registration_signature_and_matching_hash", "_lld_test_doc_lifecycle_core_63849.CheckProjectionTest.test_check_five_invariants_pass_on_registered_doc", "_lld_test_doc_lifecycle_core_63849.CheckProjectionTest.test_check_flags_suspect_when_body_drifted_from_source_hash", "_lld_test_doc_lifecycle_core_63849.CheckProjectionTest.test_check_reports_stale_and_unknown_without_touching_ledger", "_lld_test_doc_lifecycle_core_63849.LintProjectionTest.test_contract_toggle_only_silences_declared_contracts", "_lld_test_doc_lifecycle_core_63849.LintProjectionTest.test_lint_reports_orphan_uncovered_and_obligation_missing", "_lld_test_doc_lifecycle_core_63849.PureContractTest.test_as_of_date_prefers_explicit_and_never_uses_system_clock", "_lld_test_doc_lifecycle_core_63849.PureContractTest.test_blank_meta_rejects_placeholder_blank_and_non_string", "_lld_test_doc_lifecycle_core_63849.PureContractTest.test_classify_routes_derived_plan_rationale_reference", "_lld_test_doc_lifecycle_core_63849.PureContractTest.test_contract_defaults_and_explicit_off_switch", "_lld_test_doc_lifecycle_core_63849.PureContractTest.test_has_covers_requires_nonempty_codes_or_decisions", "_lld_test_doc_lifecycle_core_63849.PureContractTest.test_stale_after_expired_is_tristate", "_lld_test_doc_lifecycle_skill_23576.DocLifecycleSkillTest.test_doc_rebuild_declares_project_state_and_check", "_lld_test_doc_lifecycle_skill_23576.DocLifecycleSkillTest.test_graph_compare_declares_rules_and_shadow", "_lld_test_doc_lifecycle_skill_23576.DocLifecycleSkillTest.test_ledger_guard_links_doc_lint", "_lld_test_doc_lifecycle_skill_23576.DocLifecycleSkillTest.test_ledger_verify_declares_five_doc_invariants", "_lld_test_doc_lifecycle_skill_23576.DocLifecycleSkillTest.test_scaffold_skeleton_never_compliant", "_lld_test_doc_lifecycle_skill_23576.DocLifecycleSkillTest.test_skill_exists_with_required_sections", "_lld_test_doc_lifecycle_skill_23576.DocLifecycleSkillTest.test_stale_plan_doc_fails_gate_with_path_and_reason"]

## 覆盖明细

| 测试文件 | 用例数 | 通过 | 未通过 |
| --- | --- | --- | --- |
| tests/routing/test_doc_lifecycle_core.py | 12 | 12 | 0 |
| tests/routing/test_doc_lifecycle_skill.py | 7 | 7 | 0 |

## 复算说明

本文件由 `scripts/gen_test_records.py` 从 `governance/test_report.json` 派生，**不要手改**。

- `source_digest` 取证据报告的 `evidence_binding.source_digest`（逐档源码摘要再摘要），是**主绑定锚点**：它证明这些用例在当前源码上跑过。报告重跑但源码不变时摘要不变，本记录仍然有效；源码变了则该对账失败，证据必须重跑；
- `source_sha256` 只是证据报告的字节摘要，作为兼容字段与字节留痕；报告时间戳变化会让它变动，但它不再是记录有效性的判据；
- `generated_at` / `report_generated_at` 取派生时的证据报告时刻（`time_basis: evidence_report`）：派生记录不自带墙钟时间，因此同一份报告重跑生成器得到逐字节相同的结果；
- `cases` 只含该能力声明的测试文件里**状态为 pass** 的真实用例，用例名逐字取自报告；
- 源码变化后重跑测试与生成器即刷新本记录；`--check` 会在记录与证据不一致时 exit 1。旧报告没有 `source_digest` 时本字段不写，护栏回退到 `source_sha256` 对账。

复核命令：

    python3 scripts/gen_test_records.py --check
