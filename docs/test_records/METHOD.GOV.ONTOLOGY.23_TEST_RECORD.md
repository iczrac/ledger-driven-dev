# 本體引擎：本體投影、詞表與同代守護 测试记录

- schema: ledger-test-record/1
- cap_code: METHOD.GOV.ONTOLOGY.23
- cap_name: 本體引擎：本體投影、詞表與同代守護
- source_report: governance/test_report.json
- source_digest: 6638eafbf8ef64eb
- source_sha256: a42f875269e5ad2d18c8c11df5acf5ac3f7ed431bffadac961fb0eced840ad56
- report_generated_at: 2026-12-21 19:20 HKT
- generated_at: 2026-12-21T19:20:00+08:00
- time_basis: evidence_report
- 覆盖: ["tests/meta/test_ontology.py", "tests/tooling/test_ontology_probe.py", "tests/core/test_ontology_sync_flag.py"]
- 声明未覆盖: []
- 结果: 40 passed
- cases: ["_lld_test_ontology_85fd.OntologyTest.test_build_is_deterministic", "_lld_test_ontology_85fd.OntologyTest.test_check_catches_cardinality_contradiction", "_lld_test_ontology_85fd.OntologyTest.test_check_catches_illegal_status_and_recovers", "_lld_test_ontology_85fd.OntologyTest.test_check_catches_polyseme_and_undeclared_entity", "_lld_test_ontology_85fd.OntologyTest.test_diff_emits_valid_ontology_observations", "_lld_test_ontology_85fd.OntologyTest.test_domain_collision_is_named", "_lld_test_ontology_85fd.OntologyTest.test_domain_projection_names_gaps_without_writing_ledger", "_lld_test_ontology_85fd.OntologyTest.test_generated_projection_is_read_only_and_synced", "_lld_test_ontology_85fd.OntologyTest.test_invariant_ids_follow_verifier_edits_within_one_process", "_lld_test_ontology_85fd.OntologyTest.test_no_orphan_source_refs_and_relations", "_lld_test_ontology_85fd.OntologyTest.test_polyseme_is_disambiguated_not_unified", "_lld_test_ontology_85fd.OntologyTest.test_unupgraded_project_reports_binding_as_na", "_lld_test_ontology_85fd.OntologyTest.test_upgrade_binds_seventh_axis", "_lld_test_ontology_85fd.OntologyTest.test_value_domains_match_real_code_enums", "_lld_test_ontology_85fd.OntologyTest.test_write_requires_human_approval", "_lld_test_ontology_probe_d98d.CliTest.test_bad_schema_is_usage_error_not_crash", "_lld_test_ontology_probe_d98d.CliTest.test_diagnostic_mode_exits_zero_even_when_red", "_lld_test_ontology_probe_d98d.CliTest.test_json_output_shape", "_lld_test_ontology_probe_d98d.CliTest.test_missing_file_is_usage_error", "_lld_test_ontology_probe_d98d.CliTest.test_strict_exits_two_when_undeclared", "_lld_test_ontology_probe_d98d.CliTest.test_strict_exits_zero_when_clean", "_lld_test_ontology_probe_d98d.CoverageGapTest.test_counts_reflect_graph", "_lld_test_ontology_probe_d98d.CoverageGapTest.test_undrawable_entities_listed_not_red", "_lld_test_ontology_probe_d98d.CoverageGapTest.test_undrawable_relations_listed_not_red", "_lld_test_ontology_probe_d98d.FailClosedTest.test_bad_graph_schema_raises", "_lld_test_ontology_probe_d98d.FailClosedTest.test_bad_onto_schema_raises", "_lld_test_ontology_probe_d98d.FailClosedTest.test_empty_entity_types_raises", "_lld_test_ontology_probe_d98d.FailClosedTest.test_missing_nodes_raises", "_lld_test_ontology_probe_d98d.ProbeMechanismTest.test_case_insensitive_entity_match", "_lld_test_ontology_probe_d98d.ProbeMechanismTest.test_exact_relation_match_no_fuzzy", "_lld_test_ontology_probe_d98d.ProbeMechanismTest.test_ok_when_all_vocabulary_declared", "_lld_test_ontology_probe_d98d.ProbeMechanismTest.test_undeclared_node_type_is_named", "_lld_test_ontology_probe_d98d.ProbeMechanismTest.test_undeclared_relation_is_named", "_lld_test_ontology_probe_d98d.RealRepoSmokeTest.test_real_repo_vocabulary_all_declared", "_lld_test_ontology_sync_flag_2212.OntologySyncFlagTest.test_clean_repo_is_synced", "_lld_test_ontology_sync_flag_2212.OntologySyncFlagTest.test_generated_drift_makes_flag_false", "_lld_test_ontology_sync_flag_2212.OntologySyncFlagTest.test_generated_sync_errors_are_exact_matches", "_lld_test_ontology_sync_flag_2212.OntologySyncFlagTest.test_missing_derived_file_is_reported_and_flagged", "_lld_test_ontology_sync_flag_2212.OntologySyncFlagTest.test_ok_semantics_unchanged", "_lld_test_ontology_sync_flag_2212.OntologySyncFlagTest.test_undeclared_entity_is_not_mistaken_for_generated_drift"]

## 覆盖明细

| 测试文件 | 用例数 | 通过 | 未通过 |
| --- | --- | --- | --- |
| tests/meta/test_ontology.py | 15 | 15 | 0 |
| tests/tooling/test_ontology_probe.py | 19 | 19 | 0 |
| tests/core/test_ontology_sync_flag.py | 6 | 6 | 0 |

## 复算说明

本文件由 `scripts/gen_test_records.py` 从 `governance/test_report.json` 派生，**不要手改**。

- `source_digest` 取证据报告的 `evidence_binding.source_digest`（逐档源码摘要再摘要），是**主绑定锚点**：它证明这些用例在当前源码上跑过。报告重跑但源码不变时摘要不变，本记录仍然有效；源码变了则该对账失败，证据必须重跑；
- `source_sha256` 只是证据报告的字节摘要，作为兼容字段与字节留痕；报告时间戳变化会让它变动，但它不再是记录有效性的判据；
- `generated_at` / `report_generated_at` 取派生时的证据报告时刻（`time_basis: evidence_report`）：派生记录不自带墙钟时间，因此同一份报告重跑生成器得到逐字节相同的结果；
- `cases` 只含该能力声明的测试文件里**状态为 pass** 的真实用例，用例名逐字取自报告；
- 源码变化后重跑测试与生成器即刷新本记录；`--check` 会在记录与证据不一致时 exit 1。旧报告没有 `source_digest` 时本字段不写，护栏回退到 `source_sha256` 对账。

复核命令：

    python3 scripts/gen_test_records.py --check
