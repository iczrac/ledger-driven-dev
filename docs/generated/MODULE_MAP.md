# MODULE_MAP · METHOD

> 由单一事实源重建；`src` 是组件树扫描入口。

## 模块与能力编码

| 模块 | 名称 | 扫描入口 | 能力编码 |
|---|---|---|---|
| M1 | 權威源存取 | scripts | METHOD.GOV.LAYOUT.04, METHOD.GOV.ASSETS.05 |
| M2 | 本體引擎 | scripts/ontology.py, scripts/ontology_probe.py | METHOD.GOV.ONTOLOGY.23 |
| M3 | 藍圖生成器 | scripts, templates, blueprint | METHOD.GOV.VISUAL.12, METHOD.GOV.ANALYTICS.14, METHOD.GOV.D3.15, METHOD.GOV.BLUEPRINT.19 |
| M4 | 追溯引擎 | scripts/trace_common.py, scripts/trace_git.py, scripts/provenance_view.py | METHOD.GOV.TRACE.24 |
| M5 | 複核器 | scripts, templates, docs, skills, evidence | METHOD.GOV.TESTMAP.06, METHOD.GOV.BINDING.07, METHOD.GOV.RUNTIME.16, METHOD.GOV.DOCLIFE.17, METHOD.GOV.EVIDENCE.20, METHOD.GOV.REBUILD.21 |
| M6 | 記憶引擎 | scripts | METHOD.GOV.FEEDBACK.01 |
| M7 | 迭代編排 | scripts, planner, blueprint | METHOD.GOV.UPGRADE.02, METHOD.GOV.RESTATE.08, METHOD.GOV.ORCH.09, METHOD.GOV.PLAN.18, METHOD.GOV.GATE.22 |
| M8 | 消費接口 | scripts, templates | METHOD.GOV.PANEL.03, METHOD.GOV.ANNOT.10, METHOD.GOV.BOARD.11, METHOD.GOV.WORKBENCH.13 |

## 边界

- 模块边界来自 registry `modules[].src`，不是自动猜测；
- 架构树由生成器从真实目录重算。
