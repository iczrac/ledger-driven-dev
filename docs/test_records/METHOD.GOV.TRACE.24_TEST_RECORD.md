# 追溯引擎：Git／文檔追溯與來源投影 测试记录

- schema: ledger-test-record/1
- cap_code: METHOD.GOV.TRACE.24
- cap_name: 追溯引擎：Git／文檔追溯與來源投影
- source_report: governance/test_report.json
- source_digest: 92014d058c4339f3
- source_sha256: 29d8107a25ef33f1ce8fa4b11636977e2b163113b0eea9ed661687a877f36d49
- report_generated_at: 2026-12-13 19:05 HKT
- generated_at: 2026-12-13T19:05:00+08:00
- time_basis: evidence_report
- 覆盖: ["tests/traceability/test_trace_arch_git.py", "tests/traceability/test_trace_docs.py", "tests/routing/test_provenance_view.py"]
- 声明未覆盖: []
- 结果: 25 passed
- cases: ["_lld_test_trace_arch_git_51725.TraceArchGitTest.test_architect_empty_docs_warns", "_lld_test_trace_arch_git_51725.TraceArchGitTest.test_architect_is_non_destructive", "_lld_test_trace_arch_git_51725.TraceArchGitTest.test_dependency_is_extracted_from_docs", "_lld_test_trace_arch_git_51725.TraceArchGitTest.test_docs_to_target_architecture", "_lld_test_trace_arch_git_51725.TraceArchGitTest.test_git_trace_maps_paths_to_capabilities_and_events", "_lld_test_trace_arch_git_51725.TraceArchGitTest.test_git_trace_requires_repo_and_respects_existing", "_lld_test_trace_arch_git_51725.TraceArchGitTest.test_malformed_capability_code_fails_closed_with_actionable_hint", "_lld_test_trace_arch_git_51725.TraceArchGitTest.test_module_map_empty_caps_column_infers_codes_without_crash", "_lld_test_trace_docs_37017.TraceDocsTest.test_code_index_consumes_git_trace", "_lld_test_trace_docs_37017.TraceDocsTest.test_code_index_maps_all_artifacts", "_lld_test_trace_docs_37017.TraceDocsTest.test_code_index_non_destructive", "_lld_test_trace_docs_37017.TraceDocsTest.test_rebuild_docs_creates_canonical_set", "_lld_test_trace_docs_37017.TraceDocsTest.test_rebuild_docs_dry_run_writes_nothing", "_lld_test_trace_docs_37017.TraceDocsTest.test_rebuild_docs_is_non_destructive_and_forceable", "_lld_test_trace_docs_37017.TraceDocsTest.test_rebuild_docs_json_summary", "_lld_test_provenance_view_22550.CliTest.test_bad_ledger_path", "_lld_test_provenance_view_22550.ProjectionTest.test_decision_provenance_groups", "_lld_test_provenance_view_22550.ProjectionTest.test_definition_of_done_derived", "_lld_test_provenance_view_22550.ProjectionTest.test_deterministic_bytes", "_lld_test_provenance_view_22550.ProjectionTest.test_issue_provenance_groups", "_lld_test_provenance_view_22550.ProjectionTest.test_kind_filter", "_lld_test_provenance_view_22550.ProjectionTest.test_labels_present", "_lld_test_provenance_view_22550.ProjectionTest.test_no_mutation_of_ledger", "_lld_test_provenance_view_22550.ProjectionTest.test_no_new_fields_in_ledger", "_lld_test_provenance_view_22550.ProjectionTest.test_real_ledger_projects"]

## 覆盖明细

| 测试文件 | 用例数 | 通过 | 未通过 |
| --- | --- | --- | --- |
| tests/traceability/test_trace_arch_git.py | 8 | 8 | 0 |
| tests/traceability/test_trace_docs.py | 7 | 7 | 0 |
| tests/routing/test_provenance_view.py | 10 | 10 | 0 |

## 复算说明

本文件由 `scripts/gen_test_records.py` 从 `governance/test_report.json` 派生，**不要手改**。

- `source_digest` 取证据报告的 `evidence_binding.source_digest`（逐档源码摘要再摘要），是**主绑定锚点**：它证明这些用例在当前源码上跑过。报告重跑但源码不变时摘要不变，本记录仍然有效；源码变了则该对账失败，证据必须重跑；
- `source_sha256` 只是证据报告的字节摘要，作为兼容字段与字节留痕；报告时间戳变化会让它变动，但它不再是记录有效性的判据；
- `generated_at` / `report_generated_at` 取派生时的证据报告时刻（`time_basis: evidence_report`）：派生记录不自带墙钟时间，因此同一份报告重跑生成器得到逐字节相同的结果；
- `cases` 只含该能力声明的测试文件里**状态为 pass** 的真实用例，用例名逐字取自报告；
- 源码变化后重跑测试与生成器即刷新本记录；`--check` 会在记录与证据不一致时 exit 1。旧报告没有 `source_digest` 时本字段不写，护栏回退到 `source_sha256` 对账。

复核命令：

    python3 scripts/gen_test_records.py --check
