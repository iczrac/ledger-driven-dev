# EVIDENCE_CHAIN · 证据链摘要

> 由 `scripts/rebuild_docs.py --with-blueprint` 从「账本 + registry + 架构图纸」派生；派生文档禁止手改。
> 同一份输入 → 逐字节相同的产物；`scripts/check.sh` 的文档生命周期阶段会逐字节比对本文件。

## 图纸概况

- 图纸 schema：`blueprint-graph/1`
- 节点：系统 1 / 模块 18 / 组件 234 / 能力点 23
- 边：contains 316 / depends 369
- 数据源：`python3 -m blueprint.cli scan --root . --registry governance/registry.json`

## 能力点 → 实现载体 → 证据

| 能力编码 | 名称 | 等级/分层 | 声明实现载体（registry） | 图纸实现载体（扫描） | 单测 | 测试记录 | 决策 |
|---|---|---|---|---|---|---|---|
| METHOD.GOV.LAYOUT.04 | 文件布局契约 | L5/verified | `scripts/file_layout.py` | `scripts/file_layout.py` | `tests/meta/test_layout.py` | `docs/test_records/METHOD.GOV.LAYOUT.04_TEST_RECORD.md` | D-009 |
| METHOD.GOV.ASSETS.05 | 方法资产清单 | L5/verified | `scripts/method_assets.py` | `scripts/method_assets.py` | `tests/meta/test_platform_contract.py` | `docs/test_records/METHOD.GOV.ASSETS.05_TEST_RECORD.md` | — |
| METHOD.GOV.ONTOLOGY.23 | 本體引擎：本體投影、詞表與同代守護 | L5/verified | `scripts/ontology.py`, `scripts/ontology_probe.py` | `scripts/ontology.py`, `scripts/ontology_probe.py` | `tests/meta/test_ontology.py`, `tests/tooling/test_ontology_probe.py`, `tests/core/test_ontology_sync_flag.py` | `docs/test_records/METHOD.GOV.ONTOLOGY.23_TEST_RECORD.md` | — |
| METHOD.GOV.VISUAL.12 | 架构图与数据流（v2.9.0）：账本驱动 SVG + 实时计数 + 可下钻节点 + 分组导航 | L5/verified | `scripts/board_contract.py`, `templates/index.html.template` | `scripts/board_contract.py` | `tests/views/test_board_visual_views.py` | `docs/test_records/METHOD.GOV.VISUAL.12_TEST_RECORD.md` | — |
| METHOD.GOV.ANALYTICS.14 | 可视化分析层（v2.11.0）：热力图 + 趋势 + 证据链 + 健康度多维 + 卡片墙 + What-if | L5/declared | `templates/build_capability_model.py`, `scripts/ontology.py` | `scripts/ontology.py`, `templates/build_capability_model.py` | `tests/core/test_maturity_analytics.py`, `tests/views/test_board_analytics_views.py` | `docs/test_records/METHOD.GOV.ANALYTICS.14_TEST_RECORD.md` | D-008, D-009, D-013 |
| METHOD.GOV.D3.15 | 本地 D3 离线交互层（v2.12.0）：追溯树 + D3 热力图 + 趋势图 + What-if 联动 | L5/verified | `templates/build_capability_model.py`, `templates/index.html.template`, `scripts/upgrade.py`, `scripts/file_layout.py` | `scripts/file_layout.py`, `scripts/upgrade.py`, `templates/build_capability_model.py` | `tests/core/test_maturity_analytics.py`, `tests/views/test_board_d3_views.py`, `tests/core/test_verify.py`, `tests/meta/test_upgrade.py` | `docs/test_records/METHOD.GOV.D3.15_TEST_RECORD.md` | D-009 |
| METHOD.GOV.BLUEPRINT.19 | 架构图纸引擎（四层图 / 影响传导 / 解析模板） | L5/verified | `blueprint/graph.py`, `blueprint/render.py`, `blueprint/template.py`, `blueprint/cli.py` | `blueprint/cli.py`, `blueprint/graph.py`, `blueprint/render.py`, `blueprint/template.py` | `tests/tooling/test_blueprint_graph.py` | `docs/test_records/METHOD.GOV.BLUEPRINT.19_TEST_RECORD.md` | D-016 |
| METHOD.GOV.TRACE.24 | 追溯引擎：Git／文檔追溯與來源投影 | L5/verified | `scripts/trace_common.py`, `scripts/trace_git.py`, `scripts/provenance_view.py` | `scripts/provenance_view.py`, `scripts/trace_common.py`, `scripts/trace_git.py` | `tests/traceability/test_trace_arch_git.py`, `tests/traceability/test_trace_docs.py`, `tests/routing/test_provenance_view.py` | `docs/test_records/METHOD.GOV.TRACE.24_TEST_RECORD.md` | D-009 |
| METHOD.GOV.TESTMAP.06 | 测试架构映射 | L5/verified | `scripts/test_modules.py` | `scripts/test_modules.py` | `tests/views/test_test_modules.py` | `docs/test_records/METHOD.GOV.TESTMAP.06_TEST_RECORD.md` | — |
| METHOD.GOV.BINDING.07 | 符号绑定判据（dogfood 负向探针：测试用动态加载，绑定判据应抓不到） | L5/declared | `templates/binding_advisory.py` | `templates/binding_advisory.py` | `tests/core/test_binding_advisory.py` | `docs/test_records/METHOD.GOV.BINDING.07_TEST_RECORD.md` | — |
| METHOD.GOV.RUNTIME.16 | 运行时风险入口（v2.15.0）：STATE 事件 → 精确能力点映射 → next_queue 只读重排 | L5/verified | `scripts/runtime_signals.py`, `templates/build_capability_model.py` | `scripts/runtime_signals.py`, `templates/build_capability_model.py` | `tests/core/test_runtime_signals.py` | `docs/test_records/METHOD.GOV.RUNTIME.16_TEST_RECORD.md` | D-012, D-014 |
| METHOD.GOV.DOCLIFE.17 | 文档信任硬门（契约/实现/单测齐备；check 仍 shadow，待人工批准升硬门） | L5/verified | `docs/03-证据与可信.md`, `skills/doc-lifecycle/SKILL.md`, `scripts/doc_lifecycle.py`, `scripts/gen_doc_blocks.py`, `scripts/doc_blocks_syntax.py` | `scripts/doc_blocks_syntax.py`, `scripts/doc_lifecycle.py`, `scripts/gen_doc_blocks.py` | `tests/routing/test_doc_lifecycle_core.py`, `tests/routing/test_doc_lifecycle_skill.py`, `tests/meta/test_doc_blocks.py`, `tests/meta/test_doc_live_gate.py`, `tests/meta/test_ci_committed_state.py` | `docs/test_records/METHOD.GOV.DOCLIFE.17_TEST_RECORD.md` | — |
| METHOD.GOV.EVIDENCE.20 | 证据账本（原始依据层 / 过期检测） | L5/verified | `evidence/ledger.py`, `evidence/cli.py` | `evidence/cli.py`, `evidence/ledger.py` | `tests/tooling/test_evidence_ledger.py` | `docs/test_records/METHOD.GOV.EVIDENCE.20_TEST_RECORD.md` | D-012, D-016 |
| METHOD.GOV.REBUILD.21 | 全链重算入口（改动 → 一致产物） | L5/verified | `scripts/rebuild_all.py` | `scripts/rebuild_all.py` | `tests/core/test_rebuild_all_binding.py`, `tests/core/test_rebuild_all_stages.py` | `docs/test_records/METHOD.GOV.REBUILD.21_TEST_RECORD.md` | D-016 |
| METHOD.GOV.FEEDBACK.01 | 反向回流观察通道 | L5/verified | `scripts/ledger_feedback.py` | `scripts/ledger_feedback.py` | `tests/meta/test_feedback.py` | `docs/test_records/METHOD.GOV.FEEDBACK.01_TEST_RECORD.md` | D-002, D-003, D-004, D-005, D-006, D-007, D-008, D-009 |
| METHOD.GOV.UPGRADE.02 | 升级与迁移引擎 | L5/verified | `scripts/upgrade.py` | `scripts/upgrade.py` | `tests/meta/test_upgrade.py` | `docs/test_records/METHOD.GOV.UPGRADE.02_TEST_RECORD.md` | D-009, D-010, D-017 |
| METHOD.GOV.RESTATE.08 | 复述门（v2.4.0 补录）：结构化意图声明 + 机器锚定，路由前置 | L5/verified | `scripts/intent_restate.py` | `scripts/intent_restate.py` | `tests/routing/test_intent_restate.py` | `docs/test_records/METHOD.GOV.RESTATE.08_TEST_RECORD.md` | D-002 |
| METHOD.GOV.PLAN.18 | 规划入口（一句人话 → 执行清单） | L5/verified | `planner/plan.py`, `planner/match.py`, `planner/cli.py` | `planner/cli.py`, `planner/match.py`, `planner/plan.py` | `tests/tooling/test_planner_plan.py` | `docs/test_records/METHOD.GOV.PLAN.18_TEST_RECORD.md` | D-016 |
| METHOD.GOV.GATE.22 | 确认门（画图纸前人必须点头） | L5/verified | `blueprint/gate.py`, `blueprint/cli.py`, `blueprint/render_intent.py`, `scripts/intent_confirm.py` | `blueprint/cli.py`, `blueprint/gate.py`, `blueprint/render_intent.py`, `scripts/intent_confirm.py` | `tests/tooling/test_blueprint_gate.py` | `docs/test_records/METHOD.GOV.GATE.22_TEST_RECORD.md` | D-010, D-016 |
| METHOD.GOV.PANEL.03 | 节点工作台 | L5/verified | `scripts/work_panel.py` | `scripts/work_panel.py` | `tests/views/test_work_panel.py` | `docs/test_records/METHOD.GOV.PANEL.03_TEST_RECORD.md` | — |
| METHOD.GOV.ANNOT.10 | 来源投影（v2.6.0 补录）：AI推断/人确认分组 + 完成定义派生 | L5/verified | `scripts/provenance_view.py` | `scripts/provenance_view.py` | `tests/routing/test_provenance_view.py` | `docs/test_records/METHOD.GOV.ANNOT.10_TEST_RECORD.md` | — |
| METHOD.GOV.BOARD.11 | 看板体验契约（v2.8.0）：语义结构 + 当前状态可见 + 搜索/跳转可达 + 响应式 | L5/verified | `scripts/board_contract.py`, `templates/index.html.template` | `scripts/board_contract.py` | `tests/views/test_board_views.py` | `docs/test_records/METHOD.GOV.BOARD.11_TEST_RECORD.md` | D-005, D-006, D-007, D-008, D-009, D-016 |
| METHOD.GOV.WORKBENCH.13 | 工作台视角（v2.10.0）：默认落点=工作台 + 今日焦点 + 可信度条 + 下一轮队列 + 入口矩阵 | L5/verified | `scripts/board_contract.py`, `templates/index.html.template` | `scripts/board_contract.py` | `tests/views/test_board_workbench_views.py` | `docs/test_records/METHOD.GOV.WORKBENCH.13_TEST_RECORD.md` | — |

## 声明了但图纸未收录的实现载体

> 图纸（`blueprint.cli scan`）只收录 Python 模块（`*.py`）；治理侧绑定判据（`binding_advisory.SymbolIndex`）同样只做 Python 符号级解析。以下声明不是 .py 模块，两套口径都看不见它们：它们仍可能是真实实现载体（如 HTML 模板），但**声明存在 ≠ 证据可核对**——不可符号级解析的载体不能作为 `verified` 的证据依据。需要人工确认载体形态，或把实现收敛到可核对载体。

| 能力编码 | 声明路径 |
|---|---|
| METHOD.GOV.VISUAL.12 | `templates/index.html.template` |
| METHOD.GOV.D3.15 | `templates/index.html.template` |
| METHOD.GOV.DOCLIFE.17 | `docs/03-证据与可信.md` |
| METHOD.GOV.DOCLIFE.17 | `skills/doc-lifecycle/SKILL.md` |
| METHOD.GOV.BOARD.11 | `templates/index.html.template` |
| METHOD.GOV.WORKBENCH.13 | `templates/index.html.template` |

## 关联

- `docs/generated/ARCHITECTURE_MAP.html`：架构地图（点模块卡片展开组件）；
- `docs/generated/CAPABILITY_INDEX.md`：按账本声明列的对应表；
- `governance/registry.json`：唯一手写清单；
- `governance/DECISION_LEDGER.json`：等级与证据分层的派生来源。
