# 测试架构与模块映射（生成物）

> 由 `scripts/test_modules.py` 从 `tests/MODULES.json` 渲染。
> **不要手改**；增删测试请改清单并重跑 `--emit-md`。

共 7 个开发模块 · 61 个 `test_*.py` · 发现口径 `scripts/run_tests.py 的 sorted(tests.rglob('test_*.py'))；unittest discover 作为第二套交叉验证。`。

| 模块 id | 名称 | 覆盖域 | 所属脚本 | 测试文件 |
|---|---|---|---|---|
| `core` | 账本与生成器 | capability_model / history / evidence_tier / verify_ledger / test_records / path_scope | `templates/build_capability_model.py`, `templates/verify_ledger.py`, `scripts/run_tests.py`, `scripts/runtime_signals.py`, `scripts/gen_test_records.py` | `tests/core/test_generation.py`, `tests/core/test_path_scope.py`, `tests/core/test_declared_evidence.py`, `tests/core/test_history.py`, `tests/core/test_evidence_tier.py`, `tests/core/test_verify.py`, `tests/core/test_board_tristate.py`, `tests/core/test_evidence_adapter.py`, `tests/core/test_registry2.py`, `tests/core/test_registry_schema.py`, `tests/core/test_binding_advisory.py`, `tests/core/test_derived_issues.py`, `tests/core/test_maturity_analytics.py`, `tests/core/test_runtime_signals.py`, `tests/core/test_lesson_handoff.py`, `tests/core/test_test_record_evidence.py`, `tests/core/test_gen_test_records.py` |
| `adoption` | 新建与存量接入 | greenfield bootstrap / brownfield discovery | `scripts/init_project.py`, `scripts/discover_project.py` | `tests/adoption/test_bootstrap.py`, `tests/adoption/test_discovery.py` |
| `routing` | 专家路由与纪律 | route_expert / intent_restate / expert_run / provenance_view / skills / scenario_matrix | `scripts/route_expert.py`, `scripts/intent_restate.py`, `scripts/expert_run.py`, `scripts/provenance_view.py`, `scripts/scenario_matrix.py`, `scripts/ledger_decide.py`, `scripts/ledger_lesson.py`, `scripts/goal_ledger.py`, `scripts/goal_loop.py` | `tests/routing/test_doc_contracts.py`, `tests/routing/test_doc_lifecycle_skill.py`, `tests/routing/test_doc_routing.py`, `tests/routing/test_expert_run.py`, `tests/routing/test_goal_loop.py`, `tests/routing/test_intent_restate.py`, `tests/routing/test_provenance_view.py`, `tests/routing/test_routing.py`, `tests/routing/test_scenarios.py`, `tests/routing/test_skills.py` |
| `meta` | 元层：升级、接入、生命周期 | upgrade / agent_gateway / lifecycle / file_layout / platform contracts / feedback / ontology / acceptance / spec_check / system board / quality gate | `scripts/build_system_board.py`, `scripts/upgrade.py`, `scripts/agent_gateway.py`, `scripts/lifecycle.py`, `scripts/file_layout.py`, `scripts/doc_lifecycle.py`, `scripts/ledger_feedback.py`, `scripts/ontology.py`, `scripts/acceptance.py`, `scripts/spec_check.py`, `scripts/check.sh` | `tests/meta/test_acceptance.py`, `tests/meta/test_acceptance_fraction.py`, `tests/meta/test_agent_gateway.py`, `tests/meta/test_check_gate.py`, `tests/meta/test_doc_architecture.py`, `tests/meta/test_doc_execution_chain.py`, `tests/meta/test_doc_gate_truthfulness.py`, `tests/meta/test_dogfood.py`, `tests/meta/test_feedback.py`, `tests/meta/test_layout.py`, `tests/meta/test_lifecycle.py`, `tests/meta/test_ontology.py`, `tests/meta/test_platform_contract.py`, `tests/meta/test_upgrade.py`, `tests/meta/test_spec_check.py`, `tests/meta/test_spec_gate.py`, `tests/meta/test_schema_registry.py`, `tests/meta/test_system_board.py` |
| `traceability` | 可追溯闭环 | doc rebuild / architecture from docs / git trace / graph compare | `scripts/rebuild_docs.py`, `scripts/architect_from_docs.py`, `scripts/trace_git.py`, `scripts/compare_graphs.py` | `tests/traceability/test_alias_suspect.py`, `tests/traceability/test_compare_graphs.py`, `tests/traceability/test_dep_topology.py`, `tests/traceability/test_plan_input_scope.py`, `tests/traceability/test_plan_status.py`, `tests/traceability/test_trace_arch_git.py`, `tests/traceability/test_trace_docs.py` |
| `views` | 资产可用、工作台与看板视图 | asset_bundle / work_panel / index.html.template / test_modules | `scripts/asset_bundle.py`, `scripts/work_panel.py`, `scripts/board_contract.py`, `scripts/test_modules.py` | `tests/views/test_assets.py`, `tests/views/test_work_panel.py`, `tests/views/test_board_views.py`, `tests/views/test_test_modules.py` |
| `tooling` | 辅助工具链 | blueprint 图纸引擎 / evidence 证据账本 / planner 规划入口 | `blueprint/graph.py`, `blueprint/render.py`, `blueprint/template.py`, `evidence/ledger.py`, `evidence/cli.py`, `planner/match.py`, `planner/plan.py`, `planner/cli.py` | `tests/tooling/test_blueprint_graph.py`, `tests/tooling/test_evidence_ledger.py`, `tests/tooling/test_planner_plan.py` |

## 纪律

- 每个测试文件必须有 `MODULE_ID`，且与所在目录、清单三者一致；
- 模块名不得与 Python 标准库冲突，否则 `unittest discover` 会误解析；
- `run_tests.py` 的 `rglob` 与 `unittest discover` 是两套交叉验证，
  两者用例数必须相同（门禁里都跑）；
- `--target P` 可检查被治理项目的能力模块是否缺单测。
