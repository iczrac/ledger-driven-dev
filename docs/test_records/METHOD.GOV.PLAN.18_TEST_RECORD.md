# 规划入口（一句人话 → 执行清单） 测试记录

- schema: ledger-test-record/1
- cap_code: METHOD.GOV.PLAN.18
- cap_name: 规划入口（一句人话 → 执行清单）
- source_report: governance/test_report.json
- source_digest: 302a4498d551b046
- source_sha256: 9430e84355ef9a1343cc3d18d51037b843e0ff270414d91eb03d446ced45f504
- report_generated_at: 2026-12-13 04:31 HKT
- generated_at: 2026-12-13T04:31:00+08:00
- time_basis: evidence_report
- 覆盖: ["tests/tooling/test_planner_plan.py"]
- 声明未覆盖: []
- 结果: 40 passed
- cases: ["_lld_test_planner_plan_42764.EmptyInputTest.test_empty_graph_and_evidence", "_lld_test_planner_plan_42764.EmptyInputTest.test_graph_without_edges", "_lld_test_planner_plan_42764.EvidenceTodoTest.test_confirm_ownership_when_no_component", "_lld_test_planner_plan_42764.EvidenceTodoTest.test_evidence_state_matches_evidence_cli", "_lld_test_planner_plan_42764.EvidenceTodoTest.test_four_states_counted", "_lld_test_planner_plan_42764.EvidenceTodoTest.test_todo_kind_per_state", "_lld_test_planner_plan_42764.ExplainTest.test_explain_contains_key_phrases", "_lld_test_planner_plan_42764.ExplainTest.test_explain_lists_todos_and_impact", "_lld_test_planner_plan_42764.ExplainTest.test_explain_when_no_match_says_it_is_new_feature", "_lld_test_planner_plan_42764.ExplainTest.test_short_name_strips_version_tail", "_lld_test_planner_plan_42764.MatchTest.test_cross_word_fragment_is_not_a_reason", "_lld_test_planner_plan_42764.MatchTest.test_empty_graph_does_not_crash", "_lld_test_planner_plan_42764.MatchTest.test_empty_intent_gives_no_hit", "_lld_test_planner_plan_42764.MatchTest.test_hit_capability_chinese_name", "_lld_test_planner_plan_42764.MatchTest.test_hit_capability_chinese_name_exact", "_lld_test_planner_plan_42764.MatchTest.test_hit_capability_code", "_lld_test_planner_plan_42764.MatchTest.test_hit_component_directory", "_lld_test_planner_plan_42764.MatchTest.test_hit_component_file_name", "_lld_test_planner_plan_42764.MatchTest.test_hit_component_path", "_lld_test_planner_plan_42764.MatchTest.test_hit_module_name", "_lld_test_planner_plan_42764.MatchTest.test_single_generic_word_is_not_a_hit", "_lld_test_planner_plan_42764.MatchTest.test_vague_intent_keeps_candidates_but_no_hit", "_lld_test_planner_plan_42764.OrderTest.test_order_because_is_human_readable", "_lld_test_planner_plan_42764.OrderTest.test_undepended_capability_comes_first", "_lld_test_planner_plan_42764.PlannerIntentFileEntryTest.test_declared_and_matched_capabilities_disagreement_is_reported", "_lld_test_planner_plan_42764.PlannerIntentFileEntryTest.test_entry_writes_nothing", "_lld_test_planner_plan_42764.PlannerIntentFileEntryTest.test_gate_allow_produces_the_plan", "_lld_test_planner_plan_42764.PlannerIntentFileEntryTest.test_gate_need_clarification_stops_with_exit_1", "_lld_test_planner_plan_42764.PlannerIntentFileEntryTest.test_gate_reject_stops_and_reports_the_conclusion", "_lld_test_planner_plan_42764.PlannerIntentFileEntryTest.test_missing_intent_file_is_a_clear_usage_error", "_lld_test_planner_plan_42764.PlannerIntentFileEntryTest.test_plain_intent_path_output_is_unchanged", "_lld_test_planner_plan_42764.RealRepoTest.test_board_intent_hits_with_high_confidence", "_lld_test_planner_plan_42764.RealRepoTest.test_email_intent_does_not_hit", "_lld_test_planner_plan_42764.RealRepoTest.test_plan_schema", "_lld_test_planner_plan_42764.SingleSourceOfTruthTest.test_legacy_ledger_without_state_falls_back_to_one_judgment", "_lld_test_planner_plan_42764.SingleSourceOfTruthTest.test_planner_defines_no_state_constants", "_lld_test_planner_plan_42764.SingleSourceOfTruthTest.test_planner_follows_ledger_state_instead_of_rejudging", "_lld_test_planner_plan_42764.SingleSourceOfTruthTest.test_planner_has_no_own_state_judgment", "_lld_test_planner_plan_42764.SingleSourceOfTruthTest.test_planner_reads_state_from_evidence_ledger", "_lld_test_planner_plan_42764.SingleSourceOfTruthTest.test_state_source_is_ledger_when_state_present"]

## 覆盖明细

| 测试文件 | 用例数 | 通过 | 未通过 |
| --- | --- | --- | --- |
| tests/tooling/test_planner_plan.py | 40 | 40 | 0 |

## 复算说明

本文件由 `scripts/gen_test_records.py` 从 `governance/test_report.json` 派生，**不要手改**。

- `source_digest` 取证据报告的 `evidence_binding.source_digest`（逐档源码摘要再摘要），是**主绑定锚点**：它证明这些用例在当前源码上跑过。报告重跑但源码不变时摘要不变，本记录仍然有效；源码变了则该对账失败，证据必须重跑；
- `source_sha256` 只是证据报告的字节摘要，作为兼容字段与字节留痕；报告时间戳变化会让它变动，但它不再是记录有效性的判据；
- `generated_at` / `report_generated_at` 取派生时的证据报告时刻（`time_basis: evidence_report`）：派生记录不自带墙钟时间，因此同一份报告重跑生成器得到逐字节相同的结果；
- `cases` 只含该能力声明的测试文件里**状态为 pass** 的真实用例，用例名逐字取自报告；
- 源码变化后重跑测试与生成器即刷新本记录；`--check` 会在记录与证据不一致时 exit 1。旧报告没有 `source_digest` 时本字段不写，护栏回退到 `source_sha256` 对账。

复核命令：

    python3 scripts/gen_test_records.py --check
