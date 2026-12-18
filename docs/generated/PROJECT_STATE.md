# PROJECT_STATE · METHOD Ledger-Driven Dev 方法论仓库（自举）

> 由 `scripts/rebuild_docs.py` 从账本与 `docs.registry` 渲染；派生文档禁止手改。

## 能力清单与等级/证据分层

| 编码 | 名称 | 当前等级 | 证据分层 | 目标等级 |
|---|---|---|---|---|
| METHOD.GOV.LAYOUT.04 | 文件布局契约 | L4 | verified | no_target |
| METHOD.GOV.ASSETS.05 | 方法资产清单 | L4 | verified | L5 |
| METHOD.GOV.ONTOLOGY.23 | 本體引擎：本體投影、詞表與同代守護 | L4 | verified | no_target |
| METHOD.GOV.VISUAL.12 | 架构图与数据流（v2.9.0）：账本驱动 SVG + 实时计数 + 可下钻节点 + 分组导航 | L4 | verified | no_target |
| METHOD.GOV.ANALYTICS.14 | 可视化分析层（v2.11.0）：热力图 + 趋势 + 证据链 + 健康度多维 + 卡片墙 + What-if | L4 | declared | L5 |
| METHOD.GOV.D3.15 | 本地 D3 离线交互层（v2.12.0）：追溯树 + D3 热力图 + 趋势图 + What-if 联动 | L4 | verified | L5 |
| METHOD.GOV.BLUEPRINT.19 | 架构图纸引擎（四层图 / 影响传导 / 解析模板） | L4 | verified | L5 |
| METHOD.GOV.TRACE.24 | 追溯引擎：Git／文檔追溯與來源投影 | L4 | verified | no_target |
| METHOD.GOV.TESTMAP.06 | 测试架构映射 | L4 | verified | no_target |
| METHOD.GOV.BINDING.07 | 符号绑定判据（dogfood 负向探针：测试用动态加载，绑定判据应抓不到） | L4 | declared | L5 |
| METHOD.GOV.RUNTIME.16 | 运行时风险入口（v2.15.0）：STATE 事件 → 精确能力点映射 → next_queue 只读重排 | L4 | verified | no_target |
| METHOD.GOV.DOCLIFE.17 | 文档信任硬门（契约/实现/单测齐备；check 仍 shadow，待人工批准升硬门） | L4 | verified | L5 |
| METHOD.GOV.EVIDENCE.20 | 证据账本（原始依据层 / 过期检测） | L4 | verified | L5 |
| METHOD.GOV.REBUILD.21 | 全链重算入口（改动 → 一致产物） | L4 | verified | no_target |
| METHOD.GOV.FEEDBACK.01 | 反向回流观察通道 | L4 | verified | L5 |
| METHOD.GOV.UPGRADE.02 | 升级与迁移引擎 | L4 | verified | no_target |
| METHOD.GOV.RESTATE.08 | 复述门（v2.4.0 补录）：结构化意图声明 + 机器锚定，路由前置 | L4 | verified | no_target |
| METHOD.GOV.PLAN.18 | 规划入口（一句人话 → 执行清单） | L4 | verified | no_target |
| METHOD.GOV.GATE.22 | 确认门（画图纸前人必须点头） | L4 | verified | no_target |
| METHOD.GOV.PANEL.03 | 节点工作台 | L4 | verified | no_target |
| METHOD.GOV.ANNOT.10 | 来源投影（v2.6.0 补录）：AI推断/人确认分组 + 完成定义派生 | L4 | verified | L5 |
| METHOD.GOV.BOARD.11 | 看板体验契约（v2.8.0）：语义结构 + 当前状态可见 + 搜索/跳转可达 + 响应式 | L4 | verified | L5 |
| METHOD.GOV.WORKBENCH.13 | 工作台视角（v2.10.0）：默认落点=工作台 + 今日焦点 + 可信度条 + 下一轮队列 + 入口矩阵 | L4 | verified | no_target |

## 待复核与过期文档

| 文档 | 原因 |
|---|---|
| docs/STANDARD.md | status=draft 待人工复核 |
| docs/archive/01-问题与原则.md | status=draft 待人工复核 |
| docs/archive/02-决策账本.md | status=draft 待人工复核 |
| docs/archive/03-编码与成熟度.md | status=draft 待人工复核 |
| docs/archive/04-嵌套组件与文档索引.md | status=draft 待人工复核 |
| docs/archive/05-循环协议.md | status=draft 待人工复核 |
| docs/archive/06-落地指南.md | status=draft 待人工复核 |
| docs/archive/07-反模式与边界.md | status=draft 待人工复核 |
| docs/archive/08-可信性校验.md | status=draft 待人工复核 |
| docs/archive/09-历史与经验.md | status=draft 待人工复核 |
| docs/archive/10-AI集成.md | status=draft 待人工复核 |
| docs/archive/11-证据分层.md | status=draft 待人工复核 |
| docs/archive/13-可追溯性.md | status=draft 待人工复核 |
| docs/archive/14-场景矩阵.md | status=draft 待人工复核 |
| docs/archive/15-文件架构.md | status=draft 待人工复核 |
| docs/archive/16-升级与迁移.md | status=draft 待人工复核 |
| docs/archive/17-多Agent接入控制.md | status=draft 待人工复核 |
| docs/archive/18-规模化与版面契约.md | status=draft 待人工复核 |
| docs/archive/19-技能可用.md | status=draft 待人工复核 |
| docs/archive/20-测试架构与模块映射.md | status=draft 待人工复核 |
| docs/archive/21-节点工作台与看板视图.md | status=draft 待人工复核 |
| docs/archive/22-反向回流.md | status=draft 待人工复核 |
| docs/archive/23-本体投影.md | status=draft 待人工复核 |
| docs/archive/24-复述门.md | status=draft 待人工复核 |
| docs/archive/26-来源投影与完成定义.md | status=draft 待人工复核 |
| docs/archive/27-自举闭环.md | status=draft 待人工复核 |
| docs/archive/28-看板体验.md | status=draft 待人工复核 |
| docs/archive/29-架构图与数据流.md | status=draft 待人工复核 |
| docs/archive/30-工作台视角.md | status=draft 待人工复核 |
| docs/archive/31-可视化分析层.md | status=draft 待人工复核 |
| docs/archive/32-本地D3可视化.md | status=draft 待人工复核 |
| docs/archive/33-目标编排监督者.md | status=draft 待人工复核 |
| docs/archive/34-运行时风险入口.md | status=draft 待人工复核 |
| docs/archive/35-投影新鲜度不变量.md | status=draft 待人工复核 |
| docs/archive/36-风险下降判据.md | status=draft 待人工复核 |
| docs/archive/37-派生物同代与图系判据.md | status=draft 待人工复核 |
| docs/footprints/footprint-20261129-gate-confirm.md | status=draft 待人工复核 |

## next_queue（前 5 条）

| 编码 | 动作 | 等级 | 目标等级 |
|---|---|---|---|
| METHOD.GOV.ANALYTICS.14 | governance_gate 开启 + 与当前实现版本绑定的独立运行证据（ledger_runtime.py record）（当前缺口：没有运行证据记录 governance/runtime/METHOD.GOV.ANALYTICS.14.json） | L4 | L5 |
| METHOD.GOV.ANNOT.10 | governance_gate 开启 + 与当前实现版本绑定的独立运行证据（ledger_runtime.py record）（当前缺口：没有运行证据记录 governance/runtime/METHOD.GOV.ANNOT.10.json） | L4 | L5 |
| METHOD.GOV.ASSETS.05 | governance_gate 开启 + 与当前实现版本绑定的独立运行证据（ledger_runtime.py record）（当前缺口：没有运行证据记录 governance/runtime/METHOD.GOV.ASSETS.05.json） | L4 | L5 |
| METHOD.GOV.BINDING.07 | governance_gate 开启 + 与当前实现版本绑定的独立运行证据（ledger_runtime.py record）（当前缺口：没有运行证据记录 governance/runtime/METHOD.GOV.BINDING.07.json） | L4 | L5 |
| METHOD.GOV.BLUEPRINT.19 | governance_gate 开启 + 与当前实现版本绑定的独立运行证据（ledger_runtime.py record）（当前缺口：没有运行证据记录 governance/runtime/METHOD.GOV.BLUEPRINT.19.json） | L4 | L5 |

## 文档生命周期指标口径

> 0 表示「判据已执行且无命中」；n/a 表示前置数据缺失、判据不适用。所有数字都由 `scripts/doc_lifecycle.py gate` 的同名判据复算。

| 指标 | 判据 | 已判 | 计数 |
|---|---|---|---|
| 覆盖完整 | covers.codes / covers.decisions 非空 | 76 | 9（真实覆盖 67/76） |
| 义务已声明 | owner / role / stale_after 已填写 | 76 | 30 |
| 过期 | _stale_after_expired(value, as_of=2026-12-18) | 46 | 0 |
| 无法判过期 | _stale_after_expired(...) == unknown | 76 | 30 |

## 最近变更

| seq | 类型 | 摘要 |
|---|---|---|
| 194 | doc_registry_cover_batch | approved_by=1, batch=1, modified=1, note=1, reason=1, role=1, scope=1, signed_by=1, writable_fields=1 |
| 195 | doc_registry_owner_batch | added=1, approved_by=1, batch=1, note=1, reason=1, role=1, scope=1, signed_by=1, writable_fields=3 |
| 196 | doc_registry_cover_batch | approved_by=1, batch=1, modified=1, note=1, reason=1, role=1, scope=1, signed_by=1, writable_fields=1 |
