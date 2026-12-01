# CapabilityForge 双仓治理工程 · 知识体系（KSB）

> 生成方式：按 KSB v3.6 规范，从两仓 `DECISION_LEDGER.json` 真实能力点自动抽取；
> 建模基线：v2 实施现状（2026-12-02 iczrac 确认）；骨架来源：11-27 原方案（v2 §3.1 保留）。

> 输入材料：两仓账本（22+31 能力点）、`DESIGN-GOALS-SPEC-v2-2026-12-01.md`、`DESIGN-GOALS-SPEC-2026-12-01.md`、`DESIGN-FIRST-PRINCIPLES-2026-11-27.md`，满足 §2.2 材料约束。

## 〇、领域边界界定（§2.3 强制）

- **领域**：CapabilityForge 双仓治理工程
- **核心定义**：以 DECISION_LEDGER 为单一事实源、以 S1–S6 六步为骨架、以 T1/T2/T3 为触发器、以 v2 控制塔为一屏视图的 Agent 编程治理方法体系，覆盖 ledger 方法仓与 julia 执行仓。
- **包含**：六步骨架 S1–S6、三触发器 T1/T2/T3、13 附加模组 A1–A13、34 条三态不变量、L0–L5 能力等级、agent_gateway 授权、rebuild_all 全链派生、经验闭环、看板与控制塔投影
- **不包含**：通用软件工程全流程（如敏捷/Scrum 仪式）、纯前端可视化框架教程、与账本无关的业务领域建模
- **前置依赖**：JSON / Git 基础、Python CLI、fail-closed 与 CAS 概念
- **目标受众与用途**：工程应用（团队对齐与 Agent 执行）
- **典型场景**：新任务按 S1–S6 落地并产证；目标推进与终态收口；全链派生重算与看板复核

## 一、顶层知识：领域主干

### 骨架前段 S1–S3

S1 锚定、S2 划界、S3 授权

### 骨架后段 S4–S6

S4 实施、S5 证成、S6 落账

### 触发器 T1/T2/T3

T1 治理面：有账本且 verify 无 fail、T2 契约边界：a 契约面 / b 介面变更 / c 新结构、T3 不可逆面：确认门 + 系统级清单

### 附加模组 A1–A13

A1 需求探索八阶段、A2 逆向基线、A3 意图/契约声明、A4 设计竞技 arena、A5 本体建模七模型、A6 可视化建模、A7 评估双基线、A8 深度差异审查、A9 系统级安全清单、A10 OKF 知识层、A11 交付叙事 deck、A12 发布落地…

### 能力等级 L0–L5

L0 规划中、L1 契约已定、L2 代码已落地、L3 单测覆盖、L4 运行验证、L5 生产闭环

### ledger 治理能力

反向回流观察通道、升级与迁移引擎、节点工作台、文件布局契约、方法资产清单、测试架构映射、符号绑定判据（dogfood 负向探针：测试用动态加载，绑定判据应抓不到）、复述门（v2.4.0 补录）：结构化意图声明 + 机器锚定，路由前置、专家团编排（v2.5.0 补录）：交接链展开 + 命令分类 + 人工批准包、来源投影（v2.6.0 补录）：AI推断/人确认分组 + 完成定义派生、看板体验契约（v2.8.0）：语义结构 + 当前状态可见 + 搜索/跳转可达 + 响应式、架构图与数据流（v2.9.0）：账本驱动 SVG + 实时计数 + 可下钻节点 + 分组导航…

### julia 专家团

Julia（团队主理人/总编排）、Ed（决策顾问/裁决）、Luca（ledger 联络官）、Remy（产品经理）、Archie（架构师）、Mark（工程师）、Vera（QA 工程师）、Tracey（逆向工程师）、Della（交付设计师）、Knox（知识策展人）、Ship（发布工程师）

### julia 技能与基建

Agent Friendly Cli、Codebase Reverse、Consulting Html Ppt、Decision Gates、Deep Diff Review、Ledger Bridge、Llm Knowledge Base、Okf Consume、Okf Format、Okf Generate、Ontology Driven Dev、Ontology Modeling…

## 二、中间层知识：多维矩阵

维度一 = 层级（S 骨架 / T 触发 / A 模组 / 能力点）；维度二 = 证据等级（L0–L5）。

| 等级 | 含义 | 能力点数 |
|---|---|---|
| L0 | 规划中 | 1 |
| L1 | 契约已定 | 0 |
| L2 | 代码已落地 | 0 |
| L3 | 单测覆盖 | 0 |
| L4 | 运行验证 | 31 |
| L5 | 生产闭环 | 21 |

## 三、最底层知识：知识网络

共 **90 节点 / 143 边**，其中真实能力点 **53** 个。
边类型：`contains`（主干→分支）、`depends`（能力点→等级、A6→S2）。

## 四、学习路线（§2.6 强制）

L0 规划 → L1 契约 → L2 实现 → L3 单测 → L4 运行记录 → L5 生产闭环；
先读 S1–S3（锚定/划界/授权），再读 S4–S6（实施/证成/落账），最后看触发器与附加模组。

## 附录 A：图表索引

- `knowledge_top.html` — 顶层 D3.js 中心双侧思维导图（展开到三级）
- `knowledge_middle.html` — 中间层分类矩阵
- `knowledge_bottom.html` — 底层 ECharts 分组聚类知识图谱
- `knowledge_learning_path.html` — D3.js + dagre-d3 左到右学习路线 DAG
- `knowledge_graph.json` — 四图同源结构化数据

## 附录 B：规范与出处

建模规范：visual-model / KSB v3.6（文件名 KSB_V4.md，内容标 v3.6），CC BY 4.0，PJZer0/visual-model。
本知识体系仅作给人看的展示投影，不作门禁判定依据（docs/24）。