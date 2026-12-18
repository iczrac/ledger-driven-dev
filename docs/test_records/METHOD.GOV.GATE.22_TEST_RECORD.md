# 确认门（画图纸前人必须点头） 测试记录

- schema: ledger-test-record/1
- cap_code: METHOD.GOV.GATE.22
- cap_name: 确认门（画图纸前人必须点头）
- source_report: governance/test_report.json
- source_digest: 2d0dd868cffbe8ee
- source_sha256: fa3e5fa88027ad4cc1696c57a6df1d949ead4d9caadb14207ec51e117ba5ca2b
- report_generated_at: 2026-12-18 17:24 HKT
- generated_at: 2026-12-18T17:24:00+08:00
- time_basis: evidence_report
- 覆盖: ["tests/tooling/test_blueprint_gate.py"]
- 声明未覆盖: []
- 结果: 25 passed
- cases: ["_lld_test_blueprint_gate_9a6e.GateCliTest.test_focus_and_diff_also_gated", "_lld_test_blueprint_gate_9a6e.GateCliTest.test_gate_json_output_has_state", "_lld_test_blueprint_gate_9a6e.GateCliTest.test_gate_subcommand_confirmed_exit_zero", "_lld_test_blueprint_gate_9a6e.GateCliTest.test_gate_subcommand_unconfirmed_exit_two", "_lld_test_blueprint_gate_9a6e.GateCliTest.test_map_allowed_when_confirmed", "_lld_test_blueprint_gate_9a6e.GateCliTest.test_map_blocked_when_unconfirmed", "_lld_test_blueprint_gate_9a6e.GateCliTest.test_no_intent_anywhere_does_not_block_but_warns", "_lld_test_blueprint_gate_9a6e.GateCliTest.test_omitted_flag_still_consumes_cwd_intent", "_lld_test_blueprint_gate_9a6e.GateCliTest.test_render_blocked_when_stale", "_lld_test_blueprint_gate_9a6e.GateEvaluateTest.test_confirmed_passes", "_lld_test_blueprint_gate_9a6e.GateEvaluateTest.test_goal_change_makes_stale", "_lld_test_blueprint_gate_9a6e.GateEvaluateTest.test_note_mentions_reason", "_lld_test_blueprint_gate_9a6e.GateEvaluateTest.test_restatement_change_makes_stale", "_lld_test_blueprint_gate_9a6e.GateEvaluateTest.test_schema_is_stable", "_lld_test_blueprint_gate_9a6e.GateEvaluateTest.test_unconfirmed_blocks", "_lld_test_blueprint_gate_9a6e.GateLoadTest.test_broken_json_blocks", "_lld_test_blueprint_gate_9a6e.GateLoadTest.test_load_intent_raises_on_missing", "_lld_test_blueprint_gate_9a6e.GateLoadTest.test_missing_file_blocks", "_lld_test_blueprint_gate_9a6e.GateLoadTest.test_non_object_root_blocks", "_lld_test_blueprint_gate_9a6e.GateNoRegressionTest.test_confirm_subcommand_still_works", "_lld_test_blueprint_gate_9a6e.GateNoRegressionTest.test_impact_not_gated", "_lld_test_blueprint_gate_9a6e.GateSecurityBoundaryTest.test_blocks_accidental_drift", "_lld_test_blueprint_gate_9a6e.GateSecurityBoundaryTest.test_blocks_missing_approver", "_lld_test_blueprint_gate_9a6e.GateSecurityBoundaryTest.test_blocks_tampered_digest", "_lld_test_blueprint_gate_9a6e.GateSecurityBoundaryTest.test_cannot_detect_self_signed_forgery"]

## 覆盖明细

| 测试文件 | 用例数 | 通过 | 未通过 |
| --- | --- | --- | --- |
| tests/tooling/test_blueprint_gate.py | 25 | 25 | 0 |

## 复算说明

本文件由 `scripts/gen_test_records.py` 从 `governance/test_report.json` 派生，**不要手改**。

- `source_digest` 取证据报告的 `evidence_binding.source_digest`（逐档源码摘要再摘要），是**主绑定锚点**：它证明这些用例在当前源码上跑过。报告重跑但源码不变时摘要不变，本记录仍然有效；源码变了则该对账失败，证据必须重跑；
- `source_sha256` 只是证据报告的字节摘要，作为兼容字段与字节留痕；报告时间戳变化会让它变动，但它不再是记录有效性的判据；
- `generated_at` / `report_generated_at` 取派生时的证据报告时刻（`time_basis: evidence_report`）：派生记录不自带墙钟时间，因此同一份报告重跑生成器得到逐字节相同的结果；
- `cases` 只含该能力声明的测试文件里**状态为 pass** 的真实用例，用例名逐字取自报告；
- 源码变化后重跑测试与生成器即刷新本记录；`--check` 会在记录与证据不一致时 exit 1。旧报告没有 `source_digest` 时本字段不写，护栏回退到 `source_sha256` 对账。

复核命令：

    python3 scripts/gen_test_records.py --check
