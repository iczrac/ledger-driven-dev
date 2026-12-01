# ledger 设计目标规范与对齐标准

> 版本：草案 v1.1（2026-12-01，L-2/L-6 落地后同步状态与计数）｜性质：对齐规范，**不是账本事实、不改权威源**
> 唯一基准：`feedback/DESIGN-FIRST-PRINCIPLES-2026-11-27.md`（架构师 Archie 原方案）＋ v2.30.0 已落地事实 ＋ 2026-11-25 双仓边界拍板（README 382 行）
> 用途：后续沟通、派工、验收、复盘的统一依据。凡与本文件冲突的口头表述，以原方案与本文件为准。
>
> **历史截面边界**：`DESIGN-FIRST-PRINCIPLES-2026-11-27.md`、`GOAL-REFRESH-2026-12-01.md`、
> `CHANGELOG.md` 与 `feedback/DELIVERY-*.md` 是**当时的快照**，其中的旧计数（如 31/32 条）是历史事实，
> 不随本次同步改写。当前口径以 `verify()` 的 `add()` 调用点派生值为准（现为 34 条）；
> 门禁扫描范围已排除上述历史文件，不要把两者混为一谈。

---

## 一、规范基线（不可绕过）

1. **单一基准**：设计目标只有一份源头——11-27 原方案。其他文档（含 `GOAL-REFRESH-2026-12-01.md`）都是它的投影或后续建议，不得反向覆盖。
2. **边界拍板**：**「真相与规则」在 ledger，「人与流程」在 julia**。判准放 ledger 供跨仓一致，派工／沟通放 julia。两边不得互相复制实现。
3. **明确不做清单（原方案 §8）**：不新增检查项、不新增流程步骤、不新增 Workflow、不增加主理人确认门。本规范只**收编已存在的纪律**，不创造新仪式。
4. **可复算优于信任**：任何目标状态必须从事实源重算得出；手改生成物无效。
5. **三态语义**：`pass / na / fail` 不可混用；`0` 是“已判且无命中”，`na` 是“前置缺失、判据不适用”。

---

## 二、目标范围

### 2.1 范围内（ledger 拥有）

| 层 | 内容 | 权威落点 |
|---|---|---|
| L1 流程骨架 | S1 锚定 → S2 划界 → S3 授权 → S4 实施 → S5 证成 → S6 落账（6 步恒序，不可跳、不可换序） | 原方案 §3.1；ledger 为规则源 |
| L2 触发器 | T1 治理面、T2 契约边界面（a/b/c）、T3 不可逆面——全部机械可判定 | L-1 `intent_restate.py`、L-2 `contract_files.py` |
| L3 组合与模组 | 3 骨架（K1 交付／K2 回应／K3 循环）＋ 13 附加模组，取代原 22 种 Workflow | 原方案 §3.3／§4.1 |
| 证据链 | 产证 → 证据投影 → 取证校验 → 证据账本 → 图纸派生 → 看板 EMBED | `rebuild_all.py`（S0–S8） |
| 写入控制 | 默认拒绝、身份／角色／scope／CAS／registry 摘要／人批准／租约／审计 | `agent_gateway.py` |
| 经验闭环 | 候选生成 → 人确认 → 附卡 → 取卡 → 独立 context 通道 → 派工 → 消费 | L-3／L-4／L-5／L-7 |
| 目标编排 | 方向锁、循环预算、终态保护、人批准提议 | `goal_loop.py`／`goal_ledger.py` |

### 2.2 范围外（ledger 不拥有）

- julia 的角色行为、工作流编排、操作人沟通、翻译层纪律（J-1～J-8 归 julia）。
- 业务功能事实与项目数据（归各项目账本）。
- 组合层中央事实源（不存在；组合锚由消费方声明，见 README 383 行）。
- 工作区户口簿（`CapabilityForge/governance/`，只登记不产事实）。

---

## 三、优先顺序（以原方案 §8 为准，其余为后续）

| 序 | 事项 | 原方案定位 | 当前状态（2026-12-01 实测） |
|---|---|---|---|
| 1 | **J-1 验证分层写入 team-lead Phase 3/4** | 最高杠杆、零结构成本 | ✅ 已落地：`agents/julia-dev-team-lead.md:170-173` |
| 2 | **L-3＋L-4＋L-7 经验传递闭环** | 唯一“文件声明、程序丢弃”落差 | ✅ 已落地：`_lesson_refs`、`task_context`、`tests/core/test_lesson_handoff.py` |
| 3 | **L-5 同源候选合并（17→1）** | 通道通后再合并 | ⚠️ 待核对（未见合并证据） |
| 4 | **L-2 `contract_files.py`（T2-a 机械列举）** | 判准唯一宣告点 | ✅ 已落地：唯一宣告点＋glob 求交，接入 `intent_restate` gate/main |
| 5 | **L-6 两条不变量**（`lesson_candidates_distinct`／`lesson_actionable`） | 防候选复制、防不可执行 | ✅ 已落地：三副本逐字同步，真实账本 34/34 pass |
| 6 | **派生物同代与全链一次绿**（v2.30.0） | 后补纪律，已入 S8 | ✅ `rebuild_all --check needs_run=0` |
| 7 | **6 个 open 工作项收口** | 组织落地 | ⚠️ 仍 6 个 open |
| 8 | **DOCLIFE.17 升 L1、verified 19→22** | 证据覆盖 | ⚠️ 19/22（86.4%） |
| 9 | **发布边界裁决**（tag 后 6 提交） | 人工裁决项 | ⚠️ 未裁决 |

**排序原则**：先机器保证（判准、通道、门禁），再人工裁决（归属、发布）；先消除“看着自洽其实撒谎”，再追求数字好看。

---

## 四、衡量指标（现状 → 目标 → 判据）

| 指标 | 现状 | 目标 | 机器判据 | 判读角色 |
|---|---|---|---|---|
| 全链同代 | `needs_run=0` | 保持 | `rebuild_all.py --target . --check` | evidence-auditor |
| 账本不变量 | 34/34 pass（含 L-6 两条） | 保持 | `verify_ledger.py --root . --strict` | evidence-auditor |
| 系统看板一致 | `match=true` | 保持 | `build_system_board.py … check` | platform-steward |
| 目标终态 | `G-CLOSE-LOOP-01 achieved` | 保持 | `goal_loop --goal-id … --json` | goal-orchestrator |
| 能力等级 | 22 点：L5×21、L0×1 | DOCLIFE.17 ≥ L1 | `capability_model.summary` | ledger-steward |
| verified 覆盖 | 19/22（86.4%） | 22/22 | `evidence_tier_distribution` | evidence-auditor |
| 工作健康 | 76（3 issues） | open → 0 | `work_items` 状态计数 | loop-executor |
| 健康度总分 | 92.5 | 不单独追求分数，看短板维度 | `analytics.health` | release-steward |
| T2-a 机械判定 | `contract_files.py` 缺失 | 存在且被 `intent_restate` 调用 | 文件存在＋单测 | expert-router |
| 经验闭环 | 通道已接 | 候选合并完成、覆盖率可查 | `test_lesson_handoff.py` | ledger-steward |

**红线**：健康度是投影，不是目标；不允许为抬高分数而放宽判据或把 `fail` 改 `na`。

---

## 五、取舍原则（冲突时按此裁决）

1. **新增优先于扩权？不。** 必须先证明“现有硬纪律无法用参数表达”才准新增 Workflow（原方案 §4.1）。
2. **条件化优于预设**：Phase 2 默认轻形式，T2 命中才派独立架构轮；不做“每个任务都走全套”。
3. **机械判定优于人工判断**：T1/T2/T3 全部可机械判定；“我判断要改架构”不构成 T2 命中。
4. **单一宣告点优于散落字面量**：门禁期望值从脚本实时派生（L-10），杜绝 24→31 漂移史重演。
5. **结构化 context 优于拼 intent**：经验走独立通道；拼进 intent 会污染 `route_expert` 子串计分、翻转 primary expert（原方案 §6.1）。
6. **向后兼容**：`intent-restate/0` 继续接受；`expert_run.run(context=None)` 保持旧签名可用。
7. **经验不带写入权**：经验是背景，不是指令；写资格仍只由 `agent_gateway` 决定。
8. **先提交测试再跑全链**：未入库测试会被产证绑定，但 `git ls-files` 看不见 → tier 静默降级为 declared。
9. **快检不是提交依据**：中途只跑 `--fast`，全量门禁只在代码冻结后跑一次；两者角色不可互换。
10. **人批准不可代劳**：归属确认、发布边界、目标提议批准必须留人痕；Agent 只提议。
11. **组合层不设中央事实源**：兼容锚由消费方声明，联合链路由双方各记一条 evidence 互为对照。
12. **不变量三态化**：新增检查必须定义 `na` 语义（未提供→na／指定但不存在→fail），否则不许入链。

---

## 六、与产品需求／使用者体验／工程实现的一致性要求

### 6.1 产品需求

- 需求必须以 `intent.json` 承载，S1 就宣告目标、完成判据与**证据形态**（用哪道门验）。
- `intent-restate/1` 的新字段（`requires_architecture`／`architecture_reasons`／`interface_changes`／`new_dependencies`／`new_structures`）只由人在产 PRD 时定义；`/0` 保留兼容。
- T2-a 由 `contract_files.expand_scopes()` 从 `write_scope` **机械重算并覆盖宣告值**；宣告与重算不一致 → `need_clarification`。
- 目标判据优先机读；确需人工裁决的（归属确认、发布边界）必须在文档中显式标注“人工裁决项，非机读”。

### 6.2 使用者体验

- 验证分层是 UX 纪律：执行者不得为改一行代码等全量；验收者不得把“快检全绿”读成“可提交”。
- 操作人模式只改变界面（语言层级、询问方式、验收呈现），**不改变安全层**；三模式共用同一套不可逆门禁。
- 看板必须从账本投影，可下钻到能力／文档／决策／测试路径；红灯如实呈现，不因难看而隐藏。
- 待办卡必须带 `lessons`：非空时全数写入派工“前人踩过的坑”段；空时明写“本任务无已确认经验”。

### 6.3 工程实现

- 规则（判准）与执行（派工）分离：ledger 出规则，julia 出执行，接口只交换四类结构化物件。
- 任何权威源改动都会改 `method_assets.digest` → M5/M7 需在下游重批，必须一次提交、一次批准。
- 生成物（`docs/generated/*`、`governance/*.html`、系统看板）只能由生成器重算；手改计入漂移。
- 新增纪律必须同时有“可机器验证的断言”，否则视为写在散文里、不算落地。

---

## 七、检查重点／责任角色／确认标准（条列）

### 7.1 目标锚定与范围

- [ ] **检查重点**：每个任务是否先宣告目标、完成判据、证据形态，且可追溯到原方案某一条。
  - **责任角色**：decision-advisor（裁决）、goal-orchestrator（落目标）
  - **确认标准**：`intent.json` 有 `schema` 与判据；`goal_loop --json` 输出 `verdict` 与 `stop_reason`；无“做完再定义完成”。
- [ ] **检查重点**：是否越界——ledger 侧出现角色／派工纪律，或 julia 侧复制证据判准。
  - **责任角色**：platform-steward、ledger-liaison
  - **确认标准**：README 382 行边界表逐项对照；接口只交换契约／路由／证据／批准包。
- [ ] **检查重点**：是否触发本规范“不做清单”（新增检查项／流程步骤／Workflow／确认门）。
  - **责任角色**：release-steward
  - **确认标准**：新增任何一项必须先给出“现有参数无法表达”的书面证明，否则驳回。

### 7.2 流程骨架与触发器

- [ ] **检查重点**：6 步是否恒序、无跳步、无换序。
  - **责任角色**：loop-executor
  - **确认标准**：派工轨迹含 S1–S6 各段产出；轻形式也必须有占位说明，不可静默略过。
- [ ] **检查重点**：T1 是否机械判定（有 `DECISION_LEDGER.json` 且 `verify --strict` 无 fail）。
  - **责任角色**：ledger-steward
  - **确认标准**：`verify_ledger --strict` 输出 0 fail；否则 T1 未命中，治理栏位留白并记录理由。
- [ ] **检查重点**：T2-a 是否 glob 展开后求交，而非字串前缀比对。
  - **责任角色**：expert-router
  - **确认标准**：`contract_files.expand_scopes()` 存在且返回写入档集合；`touches_contract()` 输出非空才算 T2-a 命中；单测覆盖“`src/**` 前缀不得假阳性”。
- [ ] **检查重点**：T2-b／T2-c 是否在 `intent.json` 宣告（介面变更／新依赖／新结构）。
  - **责任角色**：expert-router、decision-advisor
  - **确认标准**：新介面是“意图”，事后 diff 不作为宣告依据；未宣告即 T2-b/c 未命中。
- [ ] **检查重点**：T3 不可逆面是否加不可逆确认门与系统级清单。
  - **责任角色**：release-steward
  - **确认标准**：部署／发布／删数据／对外 API 变更／不可逆 git 命中任一，即有 A9 清单＋人批准。

### 7.3 验证与证据

- [ ] **检查重点**：证据形态是否在 S1 宣告，而非 S5 临时决定。
  - **责任角色**：evidence-auditor
  - **确认标准**：S5a 证据契约存在；F2 三个交付后缺陷（假绿／失步／层级缺）对应判据均被覆盖。
- [ ] **检查重点**：中途是否只用快检、冻结后是否只跑一次全量。
  - **责任角色**：qa-engineer（Vera）
  - **确认标准**：`--fast` 结果不得作为提交依据；全量门禁在代码冻结后执行且仅一次；两者不可互换。
- [ ] **检查重点**：未入库测试是否先提交再跑全链。
  - **责任角色**：loop-executor
  - **确认标准**：`git ls-files` 含全部测试文件；`rebuild_all --check needs_run=0` 且 tier 未静默降级。
- [ ] **检查重点**：派生物是否与事实源同代（内容相等，不认 mtime）。
  - **责任角色**：platform-steward
  - **确认标准**：6/6 图纸 digest 命中、`EMBED == 账本`、系统看板 `match=true`。

### 7.4 经验闭环

- [ ] **检查重点**：候选是否同源合并，而非一能力点一候选复制。
  - **责任角色**：ledger-steward
  - **确认标准**：`lesson_candidates_distinct` 不变量存在且无 fail；每条候选含 `next_action`。
- [ ] **检查重点**：经验是否走独立 context 通道、未拼进 intent。
  - **责任角色**：ledger-steward、expert-router
  - **确认标准**：`goal_loop._lesson_refs` 与 `expert_run.run(context=…)` 在位；`out["intent"]` 不含经验文本；路由未被污染。
- [ ] **检查重点**：派工是否带“前人踩过的坑”段，空时是否明写无。
  - **责任角色**：ledger-liaison（Luca）、team-lead（Julia）
  - **确认标准**：非空 `lessons` 全数写入派工；空时写“本任务无已确认经验”；缺项视为交接不完整。
- [ ] **检查重点**：执行者是否开工前读经验并声明套用情况。
  - **责任角色**：engineer（Mark）
  - **确认标准**：产出附“已套用经验 id ＋ 未套用者及原因”；Vera 可核对。
- [ ] **检查重点**：验收是否覆盖经验指向的失效模式（负向路径）。
  - **责任角色**：qa-engineer（Vera）
  - **确认标准**：负向路径未覆盖则裁 FAIL，不得以正向全绿代替。

### 7.5 写入控制与人工裁决

- [ ] **检查重点**：所有写入是否经网关，且带 CAS 指纹与人批准。
  - **责任角色**：ledger-steward、platform-steward
  - **确认标准**：`agent_gateway request` 带 `--expect-fingerprint` 与 `--approved-by`；审计 seq 可查；默认拒绝未被绕过。
- [ ] **检查重点**：归属确认（3 项）与发布边界是否由人裁决留痕。
  - **责任角色**：decision-advisor、release-steward
  - **确认标准**：工作项关闭原因含批准人；tag 后 6 提交有书面裁决；不得由 Agent 自行判定“算已发布”。
- [ ] **检查重点**：目标提议是否只写 proposals、批准后才重算方向锁。
  - **责任角色**：goal-orchestrator
  - **确认标准**：`goal-propose` 四要素齐全；`goal-approve` 有批准人；终态目标不可再循环。

### 7.6 组合与发布边界

- [ ] **检查重点**：组合锚是否由消费方声明，未设中央事实源。
  - **责任角色**：platform-steward
  - **确认标准**：`spec_check.json` 的 `compat.anchors` 含目标仓相对路径＋版本源＋`min_version`；`compat` 判据通过。
- [ ] **检查重点**：联合链跑通是否双方各记一条 evidence 互为对照。
  - **责任角色**：release-steward
  - **确认标准**：两仓 `DECISION_LEDGER.json` 均有 category=`组合锚` 条目，含双方版本与跑通时间。
- [ ] **检查重点**：权威源改动是否一次提交、一次批准 M5/M7。
  - **责任角色**：release-steward
  - **确认标准**：`method_assets.digest` 变化有对应批准包；下游重绑完成；不得零散发版。

---

## 八、落地对账（本规范发布时）

| 原方案落点 | 状态 | 证据 |
|---|---|---|
| J-1 验证分层 | 已落地 | `julia-dev-squad/agents/julia-dev-team-lead.md:170-173` |
| L-3 `_lesson_refs` | 已落地 | `scripts/goal_loop.py:194` |
| L-4 `task_context` | 已落地 | `scripts/expert_run.py:159,244` |
| L-7 端到端测试 | 文件存在 | `tests/core/test_lesson_handoff.py` |
| L-2 `contract_files.py` | 已落地 | `scripts/contract_files.py`；`tests/routing/test_contract_files.py` 10 例 |
| L-6 两条不变量 | 已落地 | `verify_ledger.py` 的 `lesson_candidates_distinct`／`lesson_actionable`；`tests/core/test_lesson_invariants.py` 6 例 |
| L-5 同源合并 | 待核对 | 未见合并证据 |

> 本文件为草案，不改账本、不改能力等级、不关红灯。任何条目入账须走 `goal-propose` → 人批准。
