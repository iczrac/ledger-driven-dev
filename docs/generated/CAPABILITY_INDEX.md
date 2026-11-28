# CAPABILITY_INDEX · METHOD

> 每个编码对应文档 / 测试 / 代码 / 账本决策；路径相对项目根。

| 编码 | 等级 | 证据 | 文档 | 测试 | 代码 | 决策 |
|---|---|---|---|---|---|---|
| METHOD.GOV.FEEDBACK.01 | L5/declared | 反向回流观察通道 | `docs/test_records/METHOD.GOV.FEEDBACK.01_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.FEEDBACK.01_TEST_RECORD.md`, `tests/meta/test_feedback.py` | `scripts/ledger_feedback.py` | D-002, D-003, D-004, D-005, D-006, D-007, D-008, D-009 |
| METHOD.GOV.UPGRADE.02 | L5/declared | 升级与迁移引擎 | `docs/test_records/METHOD.GOV.UPGRADE.02_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.UPGRADE.02_TEST_RECORD.md`, `tests/meta/test_upgrade.py` | `scripts/upgrade.py` | D-009, D-010 |
| METHOD.GOV.PANEL.03 | L5/declared | 节点工作台 | `docs/test_records/METHOD.GOV.PANEL.03_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.PANEL.03_TEST_RECORD.md`, `tests/views/test_work_panel.py` | `scripts/work_panel.py` | — |
| METHOD.GOV.LAYOUT.04 | L5/declared | 文件布局契约 | `docs/generated/FILE_LAYOUT.md`, `docs/test_records/METHOD.GOV.LAYOUT.04_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.LAYOUT.04_TEST_RECORD.md`, `tests/meta/test_layout.py` | `scripts/file_layout.py` | D-009 |
| METHOD.GOV.ASSETS.05 | L5/declared | 方法资产清单 | `docs/test_records/METHOD.GOV.ASSETS.05_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.ASSETS.05_TEST_RECORD.md`, `tests/meta/test_platform_contract.py` | `scripts/method_assets.py` | — |
| METHOD.GOV.TESTMAP.06 | L5/declared | 测试架构映射 | `docs/test_records/METHOD.GOV.TESTMAP.06_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.TESTMAP.06_TEST_RECORD.md`, `tests/views/test_test_modules.py` | `scripts/test_modules.py` | — |
| METHOD.GOV.BINDING.07 | L5/declared | 符号绑定判据（dogfood 负向探针：测试用动态加载，绑定判据应抓不到） | `docs/test_records/METHOD.GOV.BINDING.07_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.BINDING.07_TEST_RECORD.md`, `tests/core/test_binding_advisory.py` | `templates/binding_advisory.py` | — |
| METHOD.GOV.RESTATE.08 | L5/declared | 复述门（v2.4.0 补录）：结构化意图声明 + 机器锚定，路由前置 | `docs/test_records/METHOD.GOV.RESTATE.08_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.RESTATE.08_TEST_RECORD.md`, `tests/routing/test_intent_restate.py` | `scripts/intent_restate.py` | D-002 |
| METHOD.GOV.ORCH.09 | L5/declared | 专家团编排（v2.5.0 补录）：交接链展开 + 命令分类 + 人工批准包 | `docs/test_records/METHOD.GOV.ORCH.09_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.ORCH.09_TEST_RECORD.md`, `tests/routing/test_expert_run.py` | `scripts/expert_run.py` | D-010 |
| METHOD.GOV.ANNOT.10 | L5/declared | 来源投影（v2.6.0 补录）：AI推断/人确认分组 + 完成定义派生 | `docs/test_records/METHOD.GOV.ANNOT.10_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.ANNOT.10_TEST_RECORD.md`, `tests/routing/test_provenance_view.py` | `scripts/provenance_view.py` | — |
| METHOD.GOV.BOARD.11 | L5/declared | 看板体验契约（v2.8.0）：语义结构 + 当前状态可见 + 搜索/跳转可达 + 响应式 | `docs/test_records/METHOD.GOV.BOARD.11_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.BOARD.11_TEST_RECORD.md`, `tests/views/test_board_views.py` | `scripts/board_contract.py`, `templates/index.html.template` | D-005, D-006, D-007, D-008, D-009 |
| METHOD.GOV.VISUAL.12 | L5/declared | 架构图与数据流（v2.9.0）：账本驱动 SVG + 实时计数 + 可下钻节点 + 分组导航 | `docs/test_records/METHOD.GOV.VISUAL.12_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.VISUAL.12_TEST_RECORD.md`, `tests/views/test_board_views.py` | `scripts/board_contract.py`, `templates/index.html.template` | — |
| METHOD.GOV.WORKBENCH.13 | L5/declared | 工作台视角（v2.10.0）：默认落点=工作台 + 今日焦点 + 可信度条 + 下一轮队列 + 入口矩阵 | `docs/test_records/METHOD.GOV.WORKBENCH.13_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.WORKBENCH.13_TEST_RECORD.md`, `tests/views/test_board_views.py` | `scripts/board_contract.py`, `templates/index.html.template` | — |
| METHOD.GOV.ANALYTICS.14 | L5/declared | 可视化分析层（v2.11.0）：热力图 + 趋势 + 证据链 + 健康度多维 + 卡片墙 + What-if | `docs/test_records/METHOD.GOV.ANALYTICS.14_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.ANALYTICS.14_TEST_RECORD.md`, `tests/core/test_maturity_analytics.py`, `tests/views/test_board_views.py` | `scripts/ontology.py`, `templates/build_capability_model.py` | D-008, D-009, D-013 |
| METHOD.GOV.D3.15 | L5/declared | 本地 D3 离线交互层（v2.12.0）：追溯树 + D3 热力图 + 趋势图 + What-if 联动 | `docs/32-本地D3可视化.md`, `docs/test_records/METHOD.GOV.D3.15_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.D3.15_TEST_RECORD.md`, `tests/core/test_maturity_analytics.py`, `tests/core/test_verify.py`, `tests/meta/test_upgrade.py`, `tests/views/test_board_views.py` | `scripts/file_layout.py`, `scripts/upgrade.py`, `templates/build_capability_model.py`, `templates/index.html.template` | D-009 |
| METHOD.GOV.RUNTIME.16 | L5/declared | 运行时风险入口（v2.15.0）：STATE 事件 → 精确能力点映射 → next_queue 只读重排 | `docs/test_records/METHOD.GOV.RUNTIME.16_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.RUNTIME.16_TEST_RECORD.md`, `tests/core/test_runtime_signals.py` | `scripts/runtime_signals.py`, `templates/build_capability_model.py` | D-012, D-014 |
| METHOD.GOV.DOCLIFE.17 | L0/declared | 文档信任硬门（已声明、待人工批准升硬门；尚无证据，不计入完成度） | — | — | — | — |
| METHOD.GOV.PLAN.18 | L5/declared | 规划入口（一句人话 → 执行清单） | `docs/test_records/METHOD.GOV.PLAN.18_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.PLAN.18_TEST_RECORD.md`, `tests/tooling/test_planner_plan.py` | `planner/cli.py`, `planner/match.py`, `planner/plan.py` | — |
| METHOD.GOV.BLUEPRINT.19 | L5/declared | 架构图纸引擎（四层图 / 影响传导 / 解析模板） | `docs/test_records/METHOD.GOV.BLUEPRINT.19_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.BLUEPRINT.19_TEST_RECORD.md`, `tests/tooling/test_blueprint_graph.py` | `blueprint/cli.py`, `blueprint/graph.py`, `blueprint/render.py`, `blueprint/template.py` | — |
| METHOD.GOV.EVIDENCE.20 | L5/declared | 证据账本（原始依据层 / 过期检测） | `docs/test_records/METHOD.GOV.EVIDENCE.20_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.EVIDENCE.20_TEST_RECORD.md`, `tests/tooling/test_evidence_ledger.py` | `evidence/cli.py`, `evidence/ledger.py` | D-012 |
| METHOD.GOV.REBUILD.21 | L5/declared | 全链重算入口（改动 → 一致产物） | `docs/test_records/METHOD.GOV.REBUILD.21_TEST_RECORD.md` | `docs/test_records/METHOD.GOV.REBUILD.21_TEST_RECORD.md`, `tests/core/test_rebuild_all_binding.py`, `tests/core/test_rebuild_all_stages.py` | `scripts/rebuild_all.py` | — |

## 关联

- `governance/CODE_INDEX.json`：机器可读编码索引（含 git 提交映射）；
- `docs/STANDARD.md`：命名、状态词与更新触发点。
