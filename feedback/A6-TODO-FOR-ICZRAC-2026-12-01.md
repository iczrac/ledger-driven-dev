# A6 待办单 · 交付级架构图（SBR / MBSE / KSB）

> 收件人：iczrac　|　发出日期：2026-12-01　|　来源：CapabilityForge / ledger-driven-dev

> **进展（2026-12-01 晚）**：三套交付图已按 11-27 原方案产出，落在 `feedback/A6-visual-model/`（SBR / MBSE / KSB 三层四图，53 个真实能力点，附 `A6-FACTS.md` 事实基座与三个可复算生成脚本）。
>
> **已收口（2026-12-02）**：iczrac 确认建模基线换为 **v2 实施现状**（骨架 S1–S6 / T1–T3 / A1–A13 仍来自 11-27 原方案，属 v2 §3.1 保留项）。三图与事实基座已按新基线重算并通过全部自检；`W-TODO-001` 已通过 `work_panel.py close --apply --approved-by iczrac` 关单。本单保留作历史截面与交付索引，账本工作项状态以 `DECISION_LEDGER.json` 为准。

---

## 一、工作项卡（账本原文）

| 字段 | 值 |
| --- | --- |
| ID | `W-TODO-001` |
| 类型 | `todo` |
| 范围 | `PROJECT` |
| 状态 | `open` |
| 优先级 | `med` |
| 负责人 | `iczrac` |
| 标题 | A6 交付级架构图（SBR/MBSE/KSB）待补 |
| 关联能力 | `METHOD.GOV.VISUAL.12` |
| 关联文档 | `feedback/DESIGN-FIRST-PRINCIPLES-2026-11-27.md` |

**账本 detail 原文**：
> 系统看板已落地只读架构图（事实源→生成器→投影→视图 ＋ 系统→项目→模块拓扑），但原方案 A6 要求的交付级建模产物（SBR/MBSE/KSB 图）尚未完成，单列待办跟进。

---

## 二、原方案依据

11-27 第一性原理方案 §3.3 附加模组表：

| 模组 | 名称 | 挂载阶段 | 触发 | 交付物 |
| --- | --- | --- | --- | --- |
| A6 | 可视化建模 | S2 产出 | 需交付级架构图 | SBR／MBSE／KSB 图 |

§3.5 触发链：`O 可视化建模` → `K2 回应` → 产出＝模型图 → A6。

即：**A6 属于 S2 阶段的正式交付物，不是看板展示件**。触发条件是"需要交付级架构图"，判收标准是拿到 SBR／MBSE／KSB 三类图，而非任意一张示意图。

---

## 三、已完成与未完成的边界（避免误判）

**已完成（看板级，只读投影）** — 系统看板第 8 个视图「架构图」，原生 SVG、数字全部来自 `SYSTEM_DATA`，无后台、无新数据字段：

1. 四层架构：事实源 → 生成器 → 投影 → 视图
2. 拓扑：系统 → 项目 → 模块

**图已产出（A6 本项）** — 基线先按 11-27 原方案，待 iczrac 确认：

- [x] SBR 图 — `feedback/A6-visual-model/sbr.svg`（1600×900，8 组件，10 条贝塞尔关系）
- [x] MBSE 图 — `feedback/A6-visual-model/mbse.svg`（SysML 五层 30 元素，R1–R6 需求追溯）
- [x] KSB 交付物 — `feedback/A6-visual-model/`（知识文档 + 三层四图，90 节点 / 53 真实能力点）

图示清单、规范出处（CC BY 4.0）与待确认项见 `feedback/A6-visual-model/index.md`。
当前 `W-TODO-001` 仍为 `open`：图已成但**基线待确认**，不擅自 close；已被控制塔「执行镜」收录。

---

## 四、确认结果（2026-12-02）

1. **建模基线**：iczrac 选「改按 v2 现状」，三图已按 v2 实施现状重算（SBR 数字、MBSE 需求层、KSB 领域定义同步）。`W-TODO-001` 随之关闭。
2. **交付物落点（维持）**：留在 `feedback/A6-visual-model/`，不进方法资产、不触发 M5/M7；与系统看板架构图视图分工明确。
3. **`METHOD.GOV.VISUAL.12` 证据强度 fail（2026-12-02 已收口）**：owner 统一后按真实归属拆分 8 条断言、VISUAL/WORKBENCH 自有断言落到可核对 Python 载体；实测 `fail 3 → fail 0`（`DOC_LIFE.17` 正常 na 不变），三个 high 待办已关。历史诊断与收口明细见 `feedback/A6-visual-model/index.md` §四。
4. **优先级与节点**：本工作项已关闭，无后续节点。

---

## 五、引用

- 账本工作项：`governance/DECISION_LEDGER.json` → `work_items[W-TODO-001]`
- 原方案：`feedback/DESIGN-FIRST-PRINCIPLES-2026-11-27.md`（§3.3 A6、§3.5 O）
- v2 实施状态：`feedback/DESIGN-GOALS-SPEC-v2-2026-12-01.md`（§6.2 架构图行、实施状态段）
- 相关提交：`40363a5` — 系统看板新增架构图并单列 A6 待办

> 本单为转发用摘录，账本仍是唯一事实源；如需改状态，请通过工作项唯一写入口 `scripts/work_panel.py` 操作。
