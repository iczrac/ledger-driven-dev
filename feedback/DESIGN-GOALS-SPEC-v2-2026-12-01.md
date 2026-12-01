# ledger 设计目标规范与对齐标准 v2（草案）

> 版本：草案 v2.0（2026-12-01）｜性质：优化提案，**不是账本事实、不改权威源、不新增门禁**
> 基准：`feedback/DESIGN-FIRST-PRINCIPLES-2026-11-27.md`（唯一原方案）＋ `feedback/DESIGN-GOALS-SPEC-2026-12-01.md` v1.1（当前已生效对齐规范）＋ 2026-11-25 双仓边界拍板
> 状态：**未生效**。批准路径：`goal-propose` → 人批准 → 按家法改模板与生成器 → 重算派生物。未批准前一切以 v1.1 为准。
>
> **历史截面边界**：v1.1、11-27 原方案、`GOAL-REFRESH-2026-12-01.md`、`CHANGELOG.md` 与 `feedback/DELIVERY-*.md` 是当时快照，旧计数（31/32 条）是历史事实，不随本文改写。当前口径仍以 `verify()` 的 `add()` 调用点派生值为准。本文不回写任何历史文件。

> **实施状态（2026-12-01）**：§6.4 已落地，且补齐了「目标对齐」与「结果验证包」的只读投影，并追加图形化控制塔（指标卡、偏离度分段条、判据进度条、四镜状态），全部由 `control` 数据用原生 HTML/CSS 渲染，不引入后台、不新增数据字段；另加系统看板第 8 个视图「架构图」（事实源→生成器→投影→视图 ＋ 系统→项目→模块拓扑，原生 SVG，数字全部来自 `SYSTEM_DATA`）。原方案 A6 要求的**交付级** SBR/MBSE/KSB 图未混入本次落地，已单列账本待办 `W-TODO-001` 跟进；三套图已于 2026-12-01 晚按 11-27 原方案产出到 `feedback/A6-visual-model/`（SBR/MBSE/KSB 三层四图，53 个真实能力点，附事实基座与生成脚本）；**2026-12-02 iczrac 裁决建模基线由原方案换为 v2 实施现状**，三图与事实基座已按新基线重算、自检全绿，工作项 `W-TODO-001` 已通过 `work_panel.py close --apply --approved-by iczrac` 关单（`done`）。骨架仍来自 11-27 原方案（v2 §3.1 保留项），历史文件未回写。三项核心改动中，**只有控制塔已接入**：授权信封只做只读状态投影（`declared_not_enforced` / `not_declared`），`agent_gateway` 尚未消费 `authorization`；结果验证包只汇总机读证据，负向路径与 diff 如实标为 `not_available`，人工结论为 `not_recorded`。这两项若要从投影升级为行为，需另走 `goal-propose` → 人批准 → 改网关/证据契约，不在本次 §6.4 范围。

---

## 0. 摘要

v2 只做一件事：**把人从环路中间拿掉，放到环路两端**。

- 开头：人定目标、完成判据、证据形态，并签发一次**授权信封**。
- 中间：机器在信封内自动执行、自动取证、自动验证；默认拒绝、CAS、审计全部保留。
- 结尾：人做**结果验证**（目标是否达成、负向路径是否覆盖、有无异常），不再逐笔批写入。

三项核心改动：

1. **授权信封（Authorization envelope）**：一次批准，界内自动，越界才找人。
2. **结果验证包（Verification packet）**：人签“接受/驳回/重开目标”，不签“允许写入”。
3. **控制塔（Control tower）**：高维只读投影，一屏看目标、执行、证据、异常。

**不变**：单一事实源、默认拒绝、CAS 指纹、人批准红线（T3 不可逆）、审计 seq、派生物同代、双仓边界。
**不做**：不新增检查项、不新增流程步骤、不新增 Workflow、不新增审批门。控制塔是投影，不是门禁。

---

## 1. v1.1 仍存在的六个缺口（v2 的出发点）

| # | 缺口 | 现有表现 | v2 处置 |
|---|---|---|---|
| G1 | 审批前置 | 每步写入都要人批，等待成本高、注意力被稀释 | 授权信封一次批，界内自动 |
| G2 | 人看过程多于看结果 | 人批的是动作，不是目标是否达成 | 改为结果验证包 |
| G3 | `na` 可能沉默刷绿 | 少产候选即可让判据不适用 | `na` 预算作为控制塔投影指标（不新增不变量） |
| G4 | 证据契约偏文字 | `negative_cases` 靠文档纪律，ledger 侧无字段 | 机读化 `gate_id` / `source_of_truth` / `negative_cases` |
| G5 | 接线契约只覆盖经验通道 | 另外三类接口物件仍可能“写了没接” | 控制塔暴露接口缺口；推广 L3 模式 |
| G6 | 缺高维视角 | 目标/证据/异常散在多处，靠人脑拼 | 控制塔四镜一屏 |

---

## 2. v2 三项核心改动

### 2.1 授权信封

在 `intent.json` 增加可选顶层 `authorization`。它**不是新门禁**，只是把 `agent_gateway` 原有的批准条件参数化：

| 字段 | 含义 | 判据来源 |
|---|---|---|
| `scope` | 允许写入的路径／契约面 | `contract_files.expand_scopes()`（L-2 唯一宣告点） |
| `allowed_triggers` | 已预判的 T1/T2/T3 子集 | 原方案触发器定义 |
| `budget` | 写入次数、文件数、循环数上限 | `goal_loop` 循环预算 |
| `expires_at` | 自动过期时间 | 账本时间戳，不用机器当前时间 |
| `auto_approve_if` | CAS 匹配 ∧ 证据契约完整 ∧ 未越界 ∧ 未超预算 | 既有 `verify_ledger` / `agent_gateway` |
| `forbidden` | 不可逆动作黑名单 | T3 清单 |

判定规则：

- 信封内且 `auto_approve_if` 全真 → 网关自动批准，写审计 `auto-approved under envelope`。
- 越界、超预算、证据不全、命中 `forbidden` → 进异常队列找人，**不阻塞其他任务**。
- T3 不可逆动作仍需人确认，但预先打包成一次确认，不回到逐步审批。
- 信封未声明时，行为与 v1.1 完全相同（向后兼容）。

### 2.2 结果验证包

人在 S5c/S6 收到一份包，而不是待批动作列表：

| 字段 | 内容 |
|---|---|
| `goal` | `id` / `status` / `stop_reason` / `current_loop` / `loop_budget` |
| `evidence` | 不变量 pass/fail/na 计数、负向路径覆盖、`na` 预算状态、同代状态 |
| `exceptions` | 越界请求、T3 待确认、信封过期、待人裁决项 |
| `diff` | 与上次控制塔视图相比：哪里变了、哪里没变 |

人只签三种结论：`accept goal` / `reject` / `reopen`。**目标级人工触点目标 ≤ 2 次**（定目标、验结果）。

### 2.3 控制塔

定位：**只读派生视图**，不是后台、不是第二事实源、不是新门禁。由 `build_system_board.py` 从各项目账本生成，与 `system.html` 同一条生成链；由生成器（独立验证侧）产出，不由执行 agent 自报。

四镜：

- **目标镜**：目标、循环预算、偏离度、`stop_reason`
- **执行镜**：当前 S1–S6 阶段、在跑任务、执行 agent
- **证据镜**：不变量、负向路径、`na` 预算、同代状态
- **异常镜**：越界请求、T3、待人裁决、信封过期

一个综合量：**目标偏离度**（仅用于“一眼看偏没偏”，不替代任何红线判据）：

```
deviation = evidence_fail + na_over_budget + drift + out_of_envelope + stale_derived
```

各分项均为非负整数；红线仍逐条独立判，不允许用总分掩盖单项红灯。

---

## 3. 与 v1.1 的关系

### 3.1 保留

- 单一基准、双仓边界、不做清单、可复算优于信任、三态语义。
- S1–S6 六步恒序、T1/T2/T3 三触发器、13 附加模组。
- 默认拒绝网关、CAS、人批准、审计 seq、派生物同代。
- 经验独立 `context` 通道、L-6 三态不变量、门禁期望值 AST 派生。

### 3.2 改变

| 项 | v1.1 | v2 |
|---|---|---|
| 人审批时机 | 每步写入前 | 目标设定 + 结果验证 |
| 人签的内容 | 允许写入 | 接受/驳回/重开目标 |
| 写入授权 | 逐次人批 | 信封内自动，越界升级 |
| 高维视角 | 分散在账本与看板 | 控制塔一屏 |
| `na` | 仅三态语义 | 三态语义 + 预算投影 |

### 3.3 明确不新增

- 不新增不变量、不新增门禁、不新增流程步骤。
- 不新增 Workflow、不新增角色、不新增审批门。
- `na` 预算与偏离度是**投影指标**；若要升级为硬判据，必须另走 `goal-propose` → 人批准。

---

## 4. 授权信封最小示例

```json
{
  "schema": "intent-restate/1",
  "authorization": {
    "scope": ["governance_meta", "lifecycle"],
    "allowed_triggers": ["T1", "T2-a"],
    "budget": {"writes": 12, "files": 40, "loops": 1},
    "expires_at": "2026-12-02 19:00 HKT",
    "auto_approve_if": ["cas_match", "evidence_contract_complete", "scope_ok", "budget_ok"],
    "forbidden": ["force_push", "delete_data", "deploy", "external_api_change"]
  }
}
```

旧 `intent.json` 无 `authorization` 字段时走 v1.1 原路径，不改判据、不改 verdict。

---

## 5. 结果验证包最小示例

```json
{
  "goal_id": "G-CLOSE-LOOP-01",
  "status": "achieved",
  "stop_reason": "success_criteria",
  "evidence": {
    "invariants": "34/34",
    "negative_paths_covered": true,
    "na_budget": {"used": 0, "limit": 2},
    "derived_aligned": true
  },
  "exceptions": [],
  "diff": {"changed": [], "unchanged": ["goal_status", "drift"]},
  "human_decision": "accept"
}
```

---

## 6. 控制塔视图规划

### 6.1 落点与生成链

| 项 | 规划 |
|---|---|
| 唯一骨架 | `templates/system_index.html.template` |
| 数据构建 | `scripts/build_system_board.py:build_data()` 新增顶层 `control` |
| 输出 | `governance/system.html`，新增第 7 个 tab `data-v="control"` |
| 前端 | 新增 `renderControl()`；`VIEWS` 数组加 `'control'`；`setMode` 白名单同步 |
| Schema | `system-board-data/3` → `system-board-data/4`（新增顶层键，向后不兼容需显式升版） |
| 禁止 | 手改 `governance/system.html`；手改 `SYSTEM_DATA` 数据段 |

系统看板当前为内嵌 `SYSTEM_DATA` 的静态生成物；控制塔默认沿用此模式，**无需后台**。可选二期增加纯前端 `fetch` 覆盖显示，但仍以生成物为准，不引入第二事实源。

### 6.2 数据字段投影

| 镜 | 字段 | 来源 | 备注 |
|---|---|---|---|
| 目标镜 | `goals[]` | 各项目 `DECISION_LEDGER.json` 的 `goals` / `goal_loop` 输出 | 需在 `ledger_detail()` 增投 `goals` |
| 执行镜 | `active_tasks[]` | `work_items` 中 `status=open/in_progress` | 已有 `work_items` 投影，补阶段字段 |
| 证据镜 | `invariants`, `na_budget`, `derived_aligned` | `verify_ledger --strict --json` 与 `rebuild_all --check` 的构建时输出 | 只读脚本输出，不新造事实 |
| 异常镜 | `exceptions[]` | `work_items` 红项 + `audit` 越界/T3 事件 + 信封过期 | 由 builder 复算，不写账 |
| 目标对齐 | `goal_alignment[]` | `goals.success_criteria` / `proposals` / `direction_lock` / `audit` | `met` 口径同项目看板：`status=achieved` 才视为全部判据 met；问题项只提示，不新增门禁 |
| 结果验证包 | `verification_packet` | 证据计数、`na` 预算、`history.stale_status`、异常 | 负向路径与 diff 未机读，如实标 `not_available`；人工结论 `not_recorded`，不伪造签署 |
| 信封状态 | `envelope` | `intent.json.authorization` | `declared_not_enforced` / `not_declared`；网关尚未消费，不冒充生效 |
| 图形化 | `ctl-kpis` / `ctl-bar` / `ctl-mirrors` | 仅消费 `control` 顶层已有字段 | 原生 HTML/CSS，无新数据字段、无后台、无 `setInterval`；偏离度分项条与各红灯独立显示 |
| 架构图 | `view-arch` / `archShell()` | 仅消费 `SYSTEM_DATA.projects` / `meta` / `control` / `compat` | 第 8 个视图；四层架构与系统→项目→模块拓扑均为原生 SVG 只读投影，不新增数据字段；A6 交付级产物另列 `W-TODO-001` |
| 综合 | `deviation` | 上述四项确定性求和 | 不使用机器当前时间，保证幂等 |

`as_of` 继续取各账本 `last_updated` 最大值；停滞时数相对该值计算，不用机器当前时间（沿用现有纪律）。

### 6.3 视图行为

- `standard` 与 `expert` 模式可见；`novice` 模式暂隐藏，避免信息过载。
- 统计卡新增“目标偏离度”入口，点击跳控制塔。
- 红灯如实呈现，不因难看隐藏；`na` 用三态标签，不把 `na` 画成绿。
- 无 `setInterval`，不自动刷新；账本更新后按家法重生成即可。

### 6.4 落地步骤（按家法）

1. 改 `templates/system_index.html.template`：加 tab、section、`renderControl()`、`VIEWS`、mode 白名单、统计卡入口。**不改生成的 HTML**。
2. 改 `scripts/build_system_board.py`：新增 `control_projection()`，从 `ledgers` 投影 `goals` / `work_items` / `audit` / 验证结果；`build_data()` 加 `control` 键；schema 升 `/4`。
3. 改 `tests/meta/test_system_board.py`：断言 `control` 键存在、tab 数为 7、`check` 返回 `match=true`、`deviation` 公式确定性。
4. 新测试文件先 `git add`，满足 S3「先入库再产证」。
5. `templates/*` 属于 `method_assets.ASSET_GROUPS` → 触发 **M5-method-assets**；仅当 `installed` 摘要漂移时才追加 M7-asset-install。需人批准一次，一次提交。
6. 重生成系统看板：`python3 ledger-driven-dev/scripts/build_system_board.py --system-root . build --apply --approved-by <人>`。
7. 跑 `rebuild_all.py --target . --check`；若 S6/S8 因骨架摘要变化判红，按续跑入口重算，不手改派生物。
8. 验收：账本 `34/34`、门禁 pass drift=0、`rebuild_all needs_run=0`、系统看板 `match=true`、单测全绿、工作树干净后提交。

### 6.5 验收清单

- [ ] `SYSTEM_DATA.control` 由账本重算得出，手改后 `check` 必须判红。
- [ ] 骨架摘要与模板一致，证明没人手改 HTML。
- [ ] 四镜字段齐全，`deviation` 公式可复算、无当前时间依赖。
- [ ] `na` 显示为 `na`，不混入 pass；红线单项红灯不被总分掩盖。
- [ ] `novice` 模式不露出控制塔；`standard/expert` 可见。
- [ ] 模板改动有对应 M5 批准包（M7 仅在 installed 摘要漂移时追加），派生物同代。

---

## 7. 衡量指标

| 指标 | 现状 | v2 目标 | 判据 |
|---|---|---|---|
| 每目标人工审批次数 | N 次逐步批 | ≤ 2（定目标 + 验结果） | 审计中 `approved-by` 事件计数 |
| 界内自动批准率 | 0 | 越高越好，异常率越低越好 | `auto-approved under envelope` / 总写入 |
| 异常升级率 | — | 可观测、可收敛 | 异常镜计数 |
| `na` 预算命中 | 无预算 | 0 超预算 | `na_budget.used <= limit` |
| 目标偏离度 | 无统一量 | 0 或可解释 | `deviation` 公式 |
| 结果验证覆盖率 | — | 100% 目标带 verification packet | 目标镜计数 |
| 控制塔新鲜度 | 无 | `match=true` + `needs_run=0` | 生成器 check |

**红线**：偏离度是导航，不是目标；不得为降低偏离度而放宽判据或把 `fail` 改 `na`。

---

## 8. 检查重点／责任角色／确认标准（v2 增量）

- [ ] **信封是否一次批准、界内自动？**
  - 责任：goal-orchestrator、ledger-steward
  - 确认：`intent.authorization` 存在；审计显示 `auto-approved under envelope`；无逐步人批事件。
- [ ] **越界与 T3 是否仍找人？**
  - 责任：release-steward
  - 确认：异常镜有越界/T3 项；T3 人批准留痕；未被自动放行。
- [ ] **人是否在验结果而非批动作？**
  - 责任：decision-advisor
  - 确认：verification packet 含 `human_decision`；人签的是目标结论，不是写入许可。
- [ ] **控制塔是否只读派生、无第二事实源？**
  - 责任：platform-steward
  - 确认：`build_system_board.py check` match=true；手改数据段会被判红；无后台服务。
- [ ] **`na` 与负向路径是否如实呈现？**
  - 责任：evidence-auditor
  - 确认：`na` 三态标签正确；`negative_paths_covered=false` 时不能显示全绿。

---

## 9. 批准与生效

1. 本文为草案，**未批准不执行**，不改账本、不改能力等级、不关红灯。
2. 人批准后，先走 `goal-propose` 把 v2 目标入账（如需），再按 §6.4 顺序实施。
3. 实施完成后更新 v1.1 为 v2.0 正式版，并保留本草案作为历史截面，不回写旧计数。

> 一句话：v2 不是少做安全，而是把安全从“人盯每一步”换成“机器盯每一步、人盯目标与结果”；控制塔则是让这件事终于有了一块高维只读的观察面。
