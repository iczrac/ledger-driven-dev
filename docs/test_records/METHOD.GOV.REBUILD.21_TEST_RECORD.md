# 全链重算入口（改动 → 一致产物） 测试记录

- schema: ledger-test-record/1
- cap_code: METHOD.GOV.REBUILD.21
- cap_name: 全链重算入口（改动 → 一致产物）
- source_report: governance/test_report.json
- source_digest: afd21617789305e0
- source_sha256: 09fc7c1164e132155eb7f0bc0f856f13027b85737c3cc52acf40652d45a963b3
- report_generated_at: 2026-11-28 14:23 HKT
- generated_at: 2026-11-28T14:23:00+08:00
- time_basis: evidence_report
- 覆盖: ["tests/core/test_rebuild_all_binding.py", "tests/core/test_rebuild_all_stages.py"]
- 声明未覆盖: []
- 结果: 30 passed
- cases: ["_lld_test_rebuild_all_binding_6712.BindingContractTest.test_empty_and_missing_inputs_do_not_crash", "_lld_test_rebuild_all_binding_6712.BindingContractTest.test_nested_paths_use_parts_tuple_order", "_lld_test_rebuild_all_binding_6712.BindingContractTest.test_report_digest_is_recomputable_from_its_own_inputs", "_lld_test_rebuild_all_binding_6712.BindingContractTest.test_single_file_digest_matches_authoritative_source", "_lld_test_rebuild_all_binding_6712.BindingContractTest.test_verify_report_binding_accepts_fresh_and_rejects_tampered", "_lld_test_rebuild_all_stages_51679.ContextInvalidateTest.test_invalidate_makes_facts_reload_from_disk", "_lld_test_rebuild_all_stages_51679.ContextInvalidateTest.test_stage_sees_updated_facts_after_execute", "_lld_test_rebuild_all_stages_51679.RebalAllLockAndRecheckTest.test_read_only_check_does_not_need_the_lock", "_lld_test_rebuild_all_stages_51679.RebalAllLockAndRecheckTest.test_stage_reassesses_criteria_after_execute", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_dry_run_prints_plan_and_writes_nothing", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_empty_graph_helpers_do_not_crash", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_empty_tests_directory_fails_precondition", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_exit_0_when_every_stage_criterion_holds", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_exit_1_when_approved_by_missing", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_exit_1_when_precondition_missing", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_exit_1_when_target_is_not_a_repo", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_exit_2_when_criteria_do_not_hold", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_exit_3_when_managed_command_crashes", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_exit_4_when_another_instance_holds_the_lock", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_failure_state_table_has_all_six_keys", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_missing_report_is_a_drift_not_a_crash", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_red_report_is_still_written_to_disk", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_s3_invalidates_when_governance_is_rewritten_during_evidence", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_s3_invalidates_when_source_changes_during_evidence", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_s3_reruns_and_names_the_changed_file_when_digest_tampered", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_s3_reruns_when_a_new_test_file_appears", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_s3_skips_when_report_binding_matches_live_files", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_sync_tests_runs_before_the_generator", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_two_check_runs_write_nothing", "_lld_test_rebuild_all_stages_51679.RebuildAllStagesTest.test_unknown_stage_name_is_rejected"]

## 覆盖明细

| 测试文件 | 用例数 | 通过 | 未通过 |
| --- | --- | --- | --- |
| tests/core/test_rebuild_all_binding.py | 5 | 5 | 0 |
| tests/core/test_rebuild_all_stages.py | 25 | 25 | 0 |

## 复算说明

本文件由 `scripts/gen_test_records.py` 从 `governance/test_report.json` 派生，**不要手改**。

- `source_digest` 取证据报告的 `evidence_binding.source_digest`（逐档源码摘要再摘要），是**主绑定锚点**：它证明这些用例在当前源码上跑过。报告重跑但源码不变时摘要不变，本记录仍然有效；源码变了则该对账失败，证据必须重跑；
- `source_sha256` 只是证据报告的字节摘要，作为兼容字段与字节留痕；报告时间戳变化会让它变动，但它不再是记录有效性的判据；
- `generated_at` / `report_generated_at` 取派生时的证据报告时刻（`time_basis: evidence_report`）：派生记录不自带墙钟时间，因此同一份报告重跑生成器得到逐字节相同的结果；
- `cases` 只含该能力声明的测试文件里**状态为 pass** 的真实用例，用例名逐字取自报告；
- 源码变化后重跑测试与生成器即刷新本记录；`--check` 会在记录与证据不一致时 exit 1。旧报告没有 `source_digest` 时本字段不写，护栏回退到 `source_sha256` 对账。

复核命令：

    python3 scripts/gen_test_records.py --check
