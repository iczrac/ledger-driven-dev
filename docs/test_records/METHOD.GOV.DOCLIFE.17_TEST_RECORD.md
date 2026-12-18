# 文档信任硬门（契约/实现/单测齐备；check 仍 shadow，待人工批准升硬门） 测试记录

- schema: ledger-test-record/1
- cap_code: METHOD.GOV.DOCLIFE.17
- cap_name: 文档信任硬门（契约/实现/单测齐备；check 仍 shadow，待人工批准升硬门）
- source_report: governance/test_report.json
- source_digest: 25badc1c7f7cbc12
- source_sha256: 8344fd47363721daee8d896f8dd7872e7fff29c1ef521458fa241e7b34e52449
- report_generated_at: 2026-12-18 10:21 HKT
- generated_at: 2026-12-18T10:21:00+08:00
- time_basis: evidence_report
- 覆盖: ["tests/routing/test_doc_lifecycle_core.py", "tests/routing/test_doc_lifecycle_skill.py", "tests/meta/test_doc_blocks.py", "tests/meta/test_doc_live_gate.py"]
- 声明未覆盖: []
- 结果: 47 passed
- cases: ["_lld_test_doc_lifecycle_core_ade1.ApprovalGateTest.test_approve_requires_registration_signature_and_matching_hash", "_lld_test_doc_lifecycle_core_ade1.CheckProjectionTest.test_check_five_invariants_pass_on_registered_doc", "_lld_test_doc_lifecycle_core_ade1.CheckProjectionTest.test_check_flags_suspect_when_body_drifted_from_source_hash", "_lld_test_doc_lifecycle_core_ade1.CheckProjectionTest.test_check_reports_stale_and_unknown_without_touching_ledger", "_lld_test_doc_lifecycle_core_ade1.LintProjectionTest.test_contract_toggle_only_silences_declared_contracts", "_lld_test_doc_lifecycle_core_ade1.LintProjectionTest.test_lint_reports_orphan_uncovered_and_obligation_missing", "_lld_test_doc_lifecycle_core_ade1.PureContractTest.test_as_of_date_prefers_explicit_and_never_uses_system_clock", "_lld_test_doc_lifecycle_core_ade1.PureContractTest.test_blank_meta_rejects_placeholder_blank_and_non_string", "_lld_test_doc_lifecycle_core_ade1.PureContractTest.test_classify_routes_derived_plan_rationale_reference", "_lld_test_doc_lifecycle_core_ade1.PureContractTest.test_contract_defaults_and_explicit_off_switch", "_lld_test_doc_lifecycle_core_ade1.PureContractTest.test_has_covers_requires_nonempty_codes_or_decisions", "_lld_test_doc_lifecycle_core_ade1.PureContractTest.test_stale_after_expired_is_tristate", "_lld_test_doc_lifecycle_skill_0910.DocLifecycleSkillTest.test_doc_rebuild_declares_project_state_and_check", "_lld_test_doc_lifecycle_skill_0910.DocLifecycleSkillTest.test_graph_compare_declares_rules_and_shadow", "_lld_test_doc_lifecycle_skill_0910.DocLifecycleSkillTest.test_ledger_guard_links_doc_lint", "_lld_test_doc_lifecycle_skill_0910.DocLifecycleSkillTest.test_ledger_verify_declares_five_doc_invariants", "_lld_test_doc_lifecycle_skill_0910.DocLifecycleSkillTest.test_scaffold_skeleton_never_compliant", "_lld_test_doc_lifecycle_skill_0910.DocLifecycleSkillTest.test_skill_exists_with_required_sections", "_lld_test_doc_lifecycle_skill_0910.DocLifecycleSkillTest.test_stale_plan_doc_fails_gate_with_path_and_reason", "_lld_test_doc_blocks_d779.DocBlocksTest.test_finalize_and_check_run_the_generator", "_lld_test_doc_blocks_d779.DocBlocksTest.test_gate_table_has_the_execution_order_of_evaluate", "_lld_test_doc_blocks_d779.DocBlocksTest.test_hand_edited_block_is_red_and_regeneration_restores_it", "_lld_test_doc_blocks_d779.DocBlocksTest.test_hand_written_columns_are_labelled_inside_the_block", "_lld_test_doc_blocks_d779.DocBlocksTest.test_new_invariant_without_group_fails_closed", "_lld_test_doc_blocks_d779.DocBlocksTest.test_removed_marker_is_red", "_lld_test_doc_blocks_d779.DocBlocksTest.test_reordering_gates_is_red", "_lld_test_doc_blocks_d779.DocBlocksTest.test_repo_blocks_match_the_code", "_lld_test_doc_blocks_d779.DocBlocksTest.test_source_change_is_red", "_lld_test_doc_live_gate_30b2.LiveDocGateTest.test_ack_needs_substantive_reason_naming_the_file", "_lld_test_doc_live_gate_30b2.LiveDocGateTest.test_ack_records_reason_without_touching_signed_fields", "_lld_test_doc_live_gate_30b2.LiveDocGateTest.test_ack_requires_reason_agent_and_a_pending_change", "_lld_test_doc_live_gate_30b2.LiveDocGateTest.test_ack_takes_the_write_lock_and_checks_fingerprint", "_lld_test_doc_live_gate_30b2.LiveDocGateTest.test_added_and_deleted_files_count_as_change", "_lld_test_doc_live_gate_30b2.LiveDocGateTest.test_check_sh_and_finalize_wire_the_gate", "_lld_test_doc_live_gate_30b2.LiveDocGateTest.test_code_change_makes_covering_doc_suspect", "_lld_test_doc_live_gate_30b2.LiveDocGateTest.test_doc_without_covers_is_still_watched_by_its_mentions", "_lld_test_doc_live_gate_30b2.LiveDocGateTest.test_editing_the_doc_body_satisfies", "_lld_test_doc_live_gate_30b2.LiveDocGateTest.test_every_baseline_move_writes_history", "_lld_test_doc_live_gate_30b2.LiveDocGateTest.test_expired_review_blocks_live_doc_only", "_lld_test_doc_live_gate_30b2.LiveDocGateTest.test_hand_edited_baseline_is_detected", "_lld_test_doc_live_gate_30b2.LiveDocGateTest.test_missing_baseline_blocks_until_sync", "_lld_test_doc_live_gate_30b2.LiveDocGateTest.test_real_edit_then_revert_cannot_launder_a_code_change", "_lld_test_doc_live_gate_30b2.LiveDocGateTest.test_real_repo_docs_mention_only_watched_paths", "_lld_test_doc_live_gate_30b2.LiveDocGateTest.test_regenerated_block_alone_does_not_satisfy", "_lld_test_doc_live_gate_30b2.LiveDocGateTest.test_space_edit_then_restore_cannot_launder_a_code_change", "_lld_test_doc_live_gate_30b2.LiveDocGateTest.test_watch_list_is_covers_plus_body_mentions_plus_sources", "_lld_test_doc_live_gate_30b2.LiveDocGateTest.test_whitespace_only_doc_edit_is_not_an_update"]

## 覆盖明细

| 测试文件 | 用例数 | 通过 | 未通过 |
| --- | --- | --- | --- |
| tests/routing/test_doc_lifecycle_core.py | 12 | 12 | 0 |
| tests/routing/test_doc_lifecycle_skill.py | 7 | 7 | 0 |
| tests/meta/test_doc_blocks.py | 9 | 9 | 0 |
| tests/meta/test_doc_live_gate.py | 19 | 19 | 0 |

## 复算说明

本文件由 `scripts/gen_test_records.py` 从 `governance/test_report.json` 派生，**不要手改**。

- `source_digest` 取证据报告的 `evidence_binding.source_digest`（逐档源码摘要再摘要），是**主绑定锚点**：它证明这些用例在当前源码上跑过。报告重跑但源码不变时摘要不变，本记录仍然有效；源码变了则该对账失败，证据必须重跑；
- `source_sha256` 只是证据报告的字节摘要，作为兼容字段与字节留痕；报告时间戳变化会让它变动，但它不再是记录有效性的判据；
- `generated_at` / `report_generated_at` 取派生时的证据报告时刻（`time_basis: evidence_report`）：派生记录不自带墙钟时间，因此同一份报告重跑生成器得到逐字节相同的结果；
- `cases` 只含该能力声明的测试文件里**状态为 pass** 的真实用例，用例名逐字取自报告；
- 源码变化后重跑测试与生成器即刷新本记录；`--check` 会在记录与证据不一致时 exit 1。旧报告没有 `source_digest` 时本字段不写，护栏回退到 `source_sha256` 对账。

复核命令：

    python3 scripts/gen_test_records.py --check
