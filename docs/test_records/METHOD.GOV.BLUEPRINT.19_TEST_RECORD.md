# 架构图纸引擎（四层图 / 影响传导 / 解析模板） 测试记录

- schema: ledger-test-record/1
- cap_code: METHOD.GOV.BLUEPRINT.19
- cap_name: 架构图纸引擎（四层图 / 影响传导 / 解析模板）
- source_report: governance/test_report.json
- source_digest: ac7c5a15d6d117b5
- source_sha256: 9c6f2439250410be40c57752eb29434370f9707036575a251fab9c5690328da4
- report_generated_at: 2026-11-28 23:20 HKT
- generated_at: 2026-11-28T23:20:00+08:00
- time_basis: evidence_report
- 覆盖: ["tests/tooling/test_blueprint_graph.py"]
- 声明未覆盖: []
- 结果: 49 passed
- cases: ["_lld_test_blueprint_graph_60738.BlueprintDocsDerivationTest.test_chain_lists_declared_carriers_and_flags_non_python_ones", "_lld_test_blueprint_graph_60738.BlueprintDocsDerivationTest.test_check_detects_hand_edited_blueprint_product", "_lld_test_blueprint_graph_60738.BlueprintDocsDerivationTest.test_main_repo_board_caps_declare_the_real_carriers", "_lld_test_blueprint_graph_60738.BlueprintDocsDerivationTest.test_map_is_clickable_and_expandable", "_lld_test_blueprint_graph_60738.BlueprintDocsDerivationTest.test_products_are_byte_identical_across_runs", "_lld_test_blueprint_graph_60738.BlueprintDocsDerivationTest.test_products_are_registered_in_file_layout", "_lld_test_blueprint_graph_60738.BlueprintDocsDerivationTest.test_with_blueprint_writes_map_and_chain", "_lld_test_blueprint_graph_60738.BlueprintDocsDerivationTest.test_without_flag_blueprint_products_are_not_written", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_capability_name_not_raw_code", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_check_detects_cycle", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_cli_scan_and_render_end_to_end", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_contains_edges", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_depends_edges_from_ast", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_determinism_and_no_absolute_paths", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_impact_cycle_terminates_with_visited", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_impact_mixed_contains_and_depends_path", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_impact_no_false_depends", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_impact_reverse_depends", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_impact_up", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_negative_dangling_edge_fails_check", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_negative_fake_import_not_extracted", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_override_add_edge", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_override_add_node", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_override_precedence", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_override_remove_edge", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_render_diff", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_render_svg_valid_and_human_readable", "_lld_test_blueprint_graph_60738.BlueprintGraphTest.test_schema_and_layers", "_lld_test_blueprint_graph_60738.BlueprintTemplateTest.test_cli_scan_autodetect_matches_explicit", "_lld_test_blueprint_graph_60738.BlueprintTemplateTest.test_cli_scan_with_template_and_ext_override", "_lld_test_blueprint_graph_60738.BlueprintTemplateTest.test_invalid_schema_raises", "_lld_test_blueprint_graph_60738.BlueprintTemplateTest.test_list_templates_at_least_two", "_lld_test_blueprint_graph_60738.BlueprintTemplateTest.test_load_builtin_templates", "_lld_test_blueprint_graph_60738.BlueprintTemplateTest.test_load_template_by_path", "_lld_test_blueprint_graph_60738.BlueprintTemplateTest.test_regex_depends_from_builtin_template", "_lld_test_blueprint_graph_60738.BlueprintTemplateTest.test_regex_depends_from_path_template", "_lld_test_blueprint_graph_60738.BlueprintTemplateTest.test_regex_missing_regex_raises", "_lld_test_blueprint_graph_60738.BlueprintTemplateTest.test_template_for_detects_javascript", "_lld_test_blueprint_graph_60738.BlueprintTemplateTest.test_template_for_detects_python", "_lld_test_blueprint_graph_60738.BlueprintTemplateTest.test_template_for_fallback_python", "_lld_test_blueprint_graph_60738.BlueprintTemplateTest.test_template_none_equals_explicit_python_template", "_lld_test_blueprint_graph_60738.BlueprintTemplateTest.test_unknown_dependency_kind_raises", "_lld_test_blueprint_graph_60738.BlueprintTemplateTest.test_unknown_template_id_raises", "_lld_test_blueprint_graph_60738.BlueprintViewsTest.test_cli_map_focus_end_to_end", "_lld_test_blueprint_graph_60738.BlueprintViewsTest.test_render_and_map_help_state_their_scenarios", "_lld_test_blueprint_graph_60738.BlueprintViewsTest.test_render_empty_graph_no_crash", "_lld_test_blueprint_graph_60738.BlueprintViewsTest.test_render_focus_valid_svg", "_lld_test_blueprint_graph_60738.BlueprintViewsTest.test_render_map_focus_highlight", "_lld_test_blueprint_graph_60738.BlueprintViewsTest.test_render_map_valid_html"]

## 覆盖明细

| 测试文件 | 用例数 | 通过 | 未通过 |
| --- | --- | --- | --- |
| tests/tooling/test_blueprint_graph.py | 49 | 49 | 0 |

## 复算说明

本文件由 `scripts/gen_test_records.py` 从 `governance/test_report.json` 派生，**不要手改**。

- `source_digest` 取证据报告的 `evidence_binding.source_digest`（逐档源码摘要再摘要），是**主绑定锚点**：它证明这些用例在当前源码上跑过。报告重跑但源码不变时摘要不变，本记录仍然有效；源码变了则该对账失败，证据必须重跑；
- `source_sha256` 只是证据报告的字节摘要，作为兼容字段与字节留痕；报告时间戳变化会让它变动，但它不再是记录有效性的判据；
- `generated_at` / `report_generated_at` 取派生时的证据报告时刻（`time_basis: evidence_report`）：派生记录不自带墙钟时间，因此同一份报告重跑生成器得到逐字节相同的结果；
- `cases` 只含该能力声明的测试文件里**状态为 pass** 的真实用例，用例名逐字取自报告；
- 源码变化后重跑测试与生成器即刷新本记录；`--check` 会在记录与证据不一致时 exit 1。旧报告没有 `source_digest` 时本字段不写，护栏回退到 `source_sha256` 对账。

复核命令：

    python3 scripts/gen_test_records.py --check
