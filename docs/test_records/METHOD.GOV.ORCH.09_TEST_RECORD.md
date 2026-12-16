# 专家团编排（v2.5.0 补录）：交接链展开 + 命令分类 + 人工批准包 测试记录

- schema: ledger-test-record/1
- cap_code: METHOD.GOV.ORCH.09
- cap_name: 专家团编排（v2.5.0 补录）：交接链展开 + 命令分类 + 人工批准包
- source_report: governance/test_report.json
- source_digest: 22ee0e19aa62cfbe
- source_sha256: 35e436f1a0889d5e0d3b5db9b40fab526f207ff59874c8afa602441019f4cbdd
- report_generated_at: 2026-12-16 22:24 HKT
- generated_at: 2026-12-16T22:24:00+08:00
- time_basis: evidence_report
- 覆盖: ["tests/routing/test_expert_run.py"]
- 声明未覆盖: []
- 结果: 25 passed
- cases: ["_lld_test_expert_run_bc0c.ClassifyCommandTest.test_approval_tokens_win", "_lld_test_expert_run_bc0c.ClassifyCommandTest.test_dry_run_init_project_is_readonly", "_lld_test_expert_run_bc0c.ClassifyCommandTest.test_readonly_commands", "_lld_test_expert_run_bc0c.ClassifyCommandTest.test_unknown_command_is_manual", "_lld_test_expert_run_bc0c.ClassifyCommandTest.test_write_commands_without_readonly_flag_are_approval", "_lld_test_expert_run_bc0c.NewSkillRoutingTest.test_archive_intent_routes_to_release_steward", "_lld_test_expert_run_bc0c.NewSkillRoutingTest.test_check_assets_still_ok_with_linked_skills", "_lld_test_expert_run_bc0c.NewSkillRoutingTest.test_execution_and_lifecycle_linked_in_expert_cards", "_lld_test_expert_run_bc0c.NewSkillRoutingTest.test_normal_route_output_omits_per_file_hashes", "_lld_test_expert_run_bc0c.NewSkillRoutingTest.test_render_shows_skill_first", "_lld_test_expert_run_bc0c.NewSkillRoutingTest.test_skill_first_marks_low_confidence_as_advisory", "_lld_test_expert_run_bc0c.NewSkillRoutingTest.test_skill_first_never_invents_skills", "_lld_test_expert_run_bc0c.NewSkillRoutingTest.test_skill_first_projection_maps_intent_to_real_skills", "_lld_test_expert_run_bc0c.NewSkillRoutingTest.test_task_card_intent_routes_to_loop_executor", "_lld_test_expert_run_bc0c.OrchestrateTest.test_approval_bundle_aggregates_write_commands", "_lld_test_expert_run_bc0c.OrchestrateTest.test_chain_matches_route_handoff", "_lld_test_expert_run_bc0c.OrchestrateTest.test_deterministic_bytes", "_lld_test_expert_run_bc0c.OrchestrateTest.test_fail_closed_on_meta_intent", "_lld_test_expert_run_bc0c.OrchestrateTest.test_hardcoded_placeholder_absent", "_lld_test_expert_run_bc0c.OrchestrateTest.test_intent_file_only_recorded_as_source", "_lld_test_expert_run_bc0c.OrchestrateTest.test_no_new_judgement_authority", "_lld_test_expert_run_bc0c.OrchestrateTest.test_ready_intent_produces_chain", "_lld_test_expert_run_bc0c.OrchestrateTest.test_target_display_transmitted_to_commands", "_lld_test_expert_run_bc0c.RenderTest.test_render_halt", "_lld_test_expert_run_bc0c.RenderTest.test_render_ready"]

## 覆盖明细

| 测试文件 | 用例数 | 通过 | 未通过 |
| --- | --- | --- | --- |
| tests/routing/test_expert_run.py | 25 | 25 | 0 |

## 复算说明

本文件由 `scripts/gen_test_records.py` 从 `governance/test_report.json` 派生，**不要手改**。

- `source_digest` 取证据报告的 `evidence_binding.source_digest`（逐档源码摘要再摘要），是**主绑定锚点**：它证明这些用例在当前源码上跑过。报告重跑但源码不变时摘要不变，本记录仍然有效；源码变了则该对账失败，证据必须重跑；
- `source_sha256` 只是证据报告的字节摘要，作为兼容字段与字节留痕；报告时间戳变化会让它变动，但它不再是记录有效性的判据；
- `generated_at` / `report_generated_at` 取派生时的证据报告时刻（`time_basis: evidence_report`）：派生记录不自带墙钟时间，因此同一份报告重跑生成器得到逐字节相同的结果；
- `cases` 只含该能力声明的测试文件里**状态为 pass** 的真实用例，用例名逐字取自报告；
- 源码变化后重跑测试与生成器即刷新本记录；`--check` 会在记录与证据不一致时 exit 1。旧报告没有 `source_digest` 时本字段不写，护栏回退到 `source_sha256` 对账。

复核命令：

    python3 scripts/gen_test_records.py --check
