# 既有问题复查（2026-12-01）

> 目的：回答「除了已写进 A6 交付清单的 `METHOD.GOV.VISUAL.12`，还有没有别的既有问题没标上」。
> 范围：ledger-driven-dev 与 julia-dev-squad；证据为 2026-12-01 当晚实跑的门禁、账本校验、全链检查与看板投影。
> 本文件是**只读盘点**，不改账本、不改权威源、不升版、不修问题。标注「未标」指未写进 `feedback/A6-visual-model/index.md`，不等于整个项目从未记录。
>
> **状态更新（2026-12-01 23:35）**：第 2 项已按人批准完成升级（详见 `feedback/JULIA-UPGRADE-RUNBOOK-2026-12-01.md` §七）；第 6 项 `stale_derived` 归零、`na` 由 4 变 5（L-6 两条已启用且为正常 na），偏离度 2 → 1。第 3、4、5 项仍未处理。
>
> **状态更新（2026-12-01 23:58）**：第 3 项已修复——`rebuild_all.py` 的产证脚本路径改为唯一宣告的候选列表（`scripts/run_tests.py` → `governance/run_tests.py`），S0 前置与 S3 执行共用同一次解析。实测 `rebuild_all --target julia-dev-squad --check --json` 由 exit 1 变 exit 0（S0 ran、S3/S5 skipped），主仓全链重算 exit 0、全链一致。第 4、5 项仍未处理。
>
> **状态更新（2026-12-02 00:22）**：第 4 项已完成——`rebuild_docs.py --target . --with-blueprint --force` 从账本 + registry 重算 6 份派生文档，`--check` 由 `hand_edited=6 / mismatch=6` 变全 0；差异为正常事实源同步（新增 `METHOD.GOV.GATE.22`、能力 21→22、决策 15→16）。完整 `check.sh` exit 0、`rebuild_all --check` exit 0。第 5 项（doc_lifecycle 215 条 shadow）仍未处理，与第 4 项是两条独立链，本次未受影响。
>
> **状态更新（2026-12-02 01:05）**：第 6 项口径已定——iczrac 裁决 **julia 维持 `test_results=opt-out`**，不改账本、不撤销已批准声明、不接目标编排；控制塔 `na=5 > 2` 与偏离度 1 如实保留，仅在本文补明 5 项 `na` 的真实含义（详见 §二.6）。第 4 项同日收口；第 5 项仍是唯一未处理的既有问题。
>
> **状态更新（2026-12-02 01:50）**：第 1 项已修复——三个 high 待办 owner 统一为 `73928031+iczrac@users.noreply.github.com`，8 条看板断言按领域拆到专属测试档（ANALYTICS.14 / D3.15 / BOARD.11 / VISUAL.12 / WORKBENCH.13 各归其位），VISUAL/WORKBENCH 自有断言改为调用 `board_contract.view_contract_missing()` 行使可核对 Python 载体；`evidence_strength` 由 `fail 3` 变 `fail 0`，三个待办已关。第 5 项（doc_lifecycle 215 条 shadow）仍是唯一未处理的既有问题。

## 一、结论速览

| # | 问题 | 门禁影响 | A6 清单状态 | 项目其他记录 |
|---|---|---|---|---|
| 1 | `EVID-STRENGTH` 三能力点证据 fail（BOARD.11 / VISUAL.12 / WORKBENCH.13） | shadow，不阻断 | VISUAL.12 已标；另两条只在诊断摘录中出现 | **已修复**：证据归属真实拆分，`fail 3 → fail 0`，三个 high 待办已关（详见 §二.1） |
| 2 | julia 方法版本仍 2.29.0，ledger 已 2.30.0；7 个工具副本待同步，`verify_ledger.py` 缺 L-6 | julia 自身 check 全绿，但升级计划 `noop=false`、需批准 | **未标** | **已解决**：iczrac 批准，`afe4fdc` 升级到 2.30.0 并重取证 |
| 3 | `rebuild_all --target julia-dev-squad --check` exit 1（S0 前置不满足） | 跨仓全链检查失败，julia 自带 check 全绿 | **未标** | **已修复**：跨仓 `--check` exit 0；主仓全链重算 exit 0，4 条新测试覆盖两种布局 |
| 4 | 6 份 `docs/generated/*` 派生文档报 `hand-edited` / `mismatch`，不在 rebuild_all S8 覆盖内 | shadow，不阻断 | **未标** | **已修复**：`rebuild_docs.py --with-blueprint --force` 重算 6 份，`--check` 全 0；与 S8 是两条独立派生链，已各自同代 |
| 5 | 文档生命周期 shadow 债务 215 条（orphan 27 / suspect 24 / uncovered 53 / obligation_missing 69 / stale_unknown 42） | shadow，不阻断；`DOC_STRICT=1` 才会升为阻断 | **未标** | `check.sh` 每轮打印汇总，未入 A6 清单 |
| 6 | 控制塔 `na_over_budget=1`、`stale_derived=1`（julia），偏离度 2 | 只读投影，不替代红线 | 前文答复已说明，A6 清单未列 | **部分解决**：`stale_derived=0`，`na=5 > 2`（L-6 正常 na），偏离度 1 |

## 二、逐条证据

### 1. 证据强度三项 fail（与 A6 直接相关）

实跑：`bash scripts/check.sh --fast` → 阶段「证据强度（shadow）」：

```
[EVID-STRENGTH] 合计：22 个能力点 · fail 3 个（METHOD.GOV.BOARD.11,METHOD.GOV.VISUAL.12,METHOD.GOV.WORKBENCH.13）
```

- `VISUAL.12`：`unscannable`，自有断言只落在 `templates/index.html.template`；已由 A6 清单 §四完整记录。
- `BOARD.11`：`mixed`，1/2 载体可核对（3/4 自有断言可核对）。
- `WORKBENCH.13`：`unscannable`，与 VISUAL.12 同型。
- 三者共同问题：证据集合逐字相同、`test_board_analytics_contract` 属 `ANALYTICS.14`。

账本中已有三个独立 high 待办：`W-PLAN-METHOD-GOV-BOARD-11-OWNER-738583f8`、`W-PLAN-METHOD-GOV-VISUAL-12-OWNER-afac4541`、`W-PLAN-METHOD-GOV-WORKBENCH-13-OWNER-ac19de2b`，关闭条件是**人确认归属**，不是跑过测试。

- **已修复（2026-12-02 凌晨）**：iczrac 确认三个待办 owner 统一为 `73928031+iczrac@users.noreply.github.com`，并授权「其余归属由 AI 决策」。按判据做真实拆分：8 条看板断言移到领域专属测试档——`test_board_analytics_contract` → `ANALYTICS.14`，`test_local_d3_contract` → `D3.15`，`test_board_visual_contract` → `VISUAL.12`，`test_board_workbench_contract` → `WORKBENCH.13`，其余 4 条通用/BOARD 契约留 `BOARD.11`；VISUAL/WORKBENCH 的自有断言由「只读模板」改为调用 `board_contract.view_contract_missing()`，行使可核对 Python 载体。实测 `evidence_strength --root .` 为 `fail 0`（22 能力点，`DOC_LIFE.17` 正常 na）。三个待办经 `work_panel.py close --apply --approved-by iczrac` 关单。诊断快照测试同步更新：真实仓断言零红灯，负向闭环改用注入合成三红灯的夹具，不依赖仓库现状。

### 2. julia 方法版本落后（最值得补标）

实跑：`python3 scripts/upgrade.py --target ../julia-dev-squad plan --json`：

- `from_method=2.29.0` → `to_method=2.30.0`，`noop=false`、`risk=medium`、`approval_required=true`、需本体重绑。
- `M3-tool-sync` 列出 7 个工具副本待同步；写集 16 个文件，含 `governance/verify_ledger.py`、账本、看板、专家/技能副本与资产摘要。
- 直证：`templates/verify_ledger.py` 与 `ledger-driven-dev/governance/verify_ledger.py` 均为 1501 行、sha256 `e9de65f6…`；`julia-dev-squad/governance/verify_ledger.py` 只有 1465 行、sha256 `4a835da5…`。差异正是 L-6 两条判据 `lesson_candidates_distinct` / `lesson_actionable`。
- 后果：julia 账本 `28/32 pass + 4 na`，其中 `test_results_binding_valid`、`analytics_test_results_detail_valid` 为已声明 opt-out，`goal_loop_valid` 为旧账本未启用目标编排，`test_record_evidence_valid` 为范围内无记录。`na` 不是 fail，但控制塔按预算判 `na=4 > 2`。
- 需要人批准一次升级，再重算能力模型与取证。
- **已解决（2026-12-01 晚）**：经 iczrac 批准执行 `upgrade apply`（backup `20261201T153203Z-1b233059`），重跑测试与严格证据能力模型后，`upgrade verify` 12/12 pass、`board match=true`、资产/本体检查通过、`check.sh` 全绿；`verify_ledger` 变为 29 pass + 5 na + 0 fail（L-6 两条为正常 na）。提交 `afe4fdc`，未 push。完整命令与执行记录见 `feedback/JULIA-UPGRADE-RUNBOOK-2026-12-01.md`。

### 3. 跨仓全链检查入口不一致

实跑：`python3 scripts/rebuild_all.py --target julia-dev-squad --check --json`：

- `exit_code=1`；`S0` 状态 `precondition`：`前置不满足：缺少必需脚本：scripts/run_tests.py`。
- 实情：julia 的产证脚本在 `governance/run_tests.py`（存在且可用），而 rebuild_all 常量 `TOOL_RUN_TESTS = "scripts/run_tests.py"` 写死为方法论仓布局。
- 对照：`bash julia-dev-squad/scripts/check.sh` 全绿（规范自查 / Knox / 单元测试 / 账本 / 模型复算）。
- 这是**跨仓检查口径差异**，不是 julia 门禁失败；但用统一入口扫双项目时会得到假失败，容易误判。
- **已修复（2026-12-01 晚）**：`scripts/rebuild_all.py` 把 `TOOL_RUN_TESTS` 单常量改为唯一宣告点 `TOOL_RUN_TESTS_CANDIDATES = ("scripts/run_tests.py", "governance/run_tests.py")`，`Context.run_tests()` 按目标仓解析，S0 前置与 S3 执行共用同一次结果；两布局并存时优先 `scripts/`，主仓行为不变。`tests/core/test_rebuild_all_stages.py` 补 4 例（governance 布局前置、并存优先级、双缺失点名、S3 实执行路径）。实测跨仓 `--check` exit 0（S0 ran / S3 skipped / S5 skipped）；主仓按 `rebuild_all --approved-by iczrac` 全链重算 exit 0，1404 用例（1403 pass + 1 已知 skip）· 34 pass + 0 na + 0 fail。

### 4. 六份派生文档漂移（shadow）

实跑：`python3 scripts/rebuild_docs.py --target . --check --json`：

```
counts: checked=6, hand_edited=6, mismatch=6, missing=0, not_applicable=0
```

涉及：`ARCHITECTURE_MAP.html`、`CAPABILITY_INDEX.md`、`EVIDENCE_CHAIN.md`、`MODULE_MAP.md`、`PROJECT_BRIEF.md`、`PROJECT_STATE.md`（均在 `docs/generated/`）。

- 与 `rebuild_all` S8 的 6 张蓝图（MODULE_ROW / GOAL_SNAPSHOT / EVIDENCE_MAP / DATA_FLOW / ONTOLOGY_MAP / BLUEPRINT_INDEX）是**两条不同派生链**；S8 全绿不代表这 6 份文档同代。
- 只在 `check.sh` 的 shadow 阶段提示，不阻断提交。
- `docs/15-文件架构.md` 说这些文件 `presence=on-demand`、存在即必须由事实源逐字节重算；当前状态与这条纪律不符。
- **已修复（2026-12-02 00:22）**：按 `docs/15-文件架构.md` 的规定（`presence=on-demand`，存在即必须可复算）直接重算而非删除——`python3 scripts/rebuild_docs.py --target . --with-blueprint --force --json` 重写 6 份；`--check` 复查 `checked=6, hand_edited=0, mismatch=0, missing=0, not_applicable=0`。差异是正常事实源同步：新增 `METHOD.GOV.GATE.22`，能力数 21→22、决策数 15→16，`PROJECT_STATE.md` 能力表同步。未手改任何生成物。复验：完整 `check.sh` exit 0、`rebuild_all --check` exit 0、S8 蓝图仍同代——两条派生链各自归零。

### 5. 文档生命周期 shadow 债务

实跑：`python3 scripts/doc_lifecycle.py gate --target . --json`：

- `orphan=27`（未登记于 `docs.registry`）
- `suspect=24`（正文与登记 `source_hash` 不一致）
- `uncovered=53`（覆盖率 16/69）
- `obligation_missing=69`（owner / role / stale_after 全缺）
- `stale_unknown=42`（无法判断是否过期；`stale` 本身 n/a）
- `trust=2`（`doc_coverage` / `doc_obligation` 警告）

合计 215 条 `[文档告警]`。该阶段设计为 shadow，只有 `DOC_STRICT=1` 才升为阻断；属长期基线债务，非本次 A6 引入。

### 6. 控制塔两项偏离

实跑：从 `SYSTEM_DATA.control` 读取：

- 升级前：`na_over_budget=1`（julia `invariant_na=4`）、`stale_derived=1`、`deviation=2`。
- 升级后（2026-12-01 晚重生成系统看板）：`na_over_budget=1`（`invariant_na=5`，含 L-6 两条正常 na）、`stale_derived=0`、`deviation=1`；`goals_total=1 / goals_aligned=1`、`evidence_fail=0`、`drift=0`、`out_of_envelope=0`。
- 信封 `not_declared`、人工结论 `not_recorded`，均为 v2 草案已标明的未接入项。

**2026-12-02 口径裁决（iczrac）：维持 opt-out，不追绿。** julia 账本 `governance_meta.projection_policy.test_results = "opt-out"` 是 `approved_by: iczrac` 的既有声明（理由：刻意不投影节点测试结果，证据能力以 declared/activation 明示，健康分 `test_pass_rate` 保持 n/a）。据此：

| # | 不变量 | 状态 | 性质 | 说明 |
|---|---|---|---|---|
| 33 | `lesson_candidates_distinct` | na | 无可判对象 | julia `lessons.candidates=[]`，L-6 判据对空候选明确跳过 |
| 34 | `lesson_actionable` | na | 无可判对象 | 同上；有真实候选后才可判 pass/fail |
| 24 | `test_results_binding_valid` | na | 声明退出 | opt-out 下无 `test_results` 投影，无绑定可对账；若声明退出却仍有投影会 fail |
| 31 | `analytics_test_results_detail_valid` | na | 声明退出 | 同上；若恢复投影却未同步重算能力模型会 fail-closed |
| 30 | `goal_loop_valid` | na | 旧账本未启用 | julia `goals.items=[]`，目标编排未启用；主 ledger 已启用并通过 `G-CLOSE-LOOP-01` |

- 控制塔按数量计（`NA_BUDGET_LIMIT=2`），`5 > 2` → `na_over_budget=1`，这是**如实投影，不是失败**，也不是 julia 门禁红。
- 不撤销 opt-out、不接目标编排：前者会改变 julia「刻意不投影、健康分 n/a」的设计口径，后者单独做（`na` 5→4）仍超预算，二者都属价值取舍，需人批准；本次人已明确选择不追绿。
- 不为降偏离度改 `na` 预算规则或删判据——那会掩盖真实口径，违背诚实披露纪律。偏离度 1 作为**已知且已裁决的保留项**留在控制塔。
- 若要改变此口径，唯一入口是 iczrac 重新批准 `projection_policy` 变更，随后 `work_panel sync-tests` 写回投影、重算能力模型、重生成系统看板；不得手改账本或看板。

## 三、已排除，不算问题

- `test_real_ledger_codes_match_namespace_rule`：唯一跳过用例，条件是「主仓账本不在预期路径（当前仓库即为主仓时属正常）」，按设计跳过。
- `check.sh` 中 6 行 `[FAIL] 目标目录不存在：…/repo/nope`：负向路径测试打印，外层 `[PASS] 测试`，不是失败。
- A6 三图使用 CDN、KSB 文件名 V4 内容 v3.6：都已在 `A6-visual-model/index.md` §二/§三明示。
- 本地提交尚未 push：操作状态，不是设计或证据缺陷。
- `governance/system.html` 位于父目录、不在 ledger git 仓：生成物，由生成器复现，已在前文说明。

## 四、建议的标记动作

1. 在 `A6-visual-model/index.md` §四补一句：另两条同根因 fail（BOARD.11 / WORKBENCH.13）各有 high 待办，A6 只关心 VISUAL.12 这条关联。
2. 将 §二.2～§二.5 作为项目级既有问题另行立项；它们不属于 A6 交付物，不应混进 A6 的完成判据。
3. §二.2 已按 iczrac 批准处理完成（提交 `afe4fdc`），命令与执行记录见 `feedback/JULIA-UPGRADE-RUNBOOK-2026-12-01.md`；不要再手改 `verify_ledger.py` 副本。
4. 若要修 §二.4：用 `rebuild_docs.py --force` 从事实源重算，不要手改生成物；先确认这 6 份是否仍需存在。
5. §二.3 已修复，不必再为跨仓入口假失败单独立项；后续若新增下游项目布局，只需在 `TOOL_RUN_TESTS_CANDIDATES` 追加路径，不要在各阶段另写硬编码。
6. §二.4 已修复，不必再问「这 6 份是否仍需存在」——`docs/15` 已规定存在即必须可复算，重算即可；后续派生文档漂移统一用 `rebuild_docs.py --with-blueprint --force`，不要手改 `docs/generated/*`。
7. §二.6 已裁决：维持 julia `test_results` opt-out，偏离度 1 作为已知保留项；不要再为「把 na 降到 2」反复拍板，也不得为追绿改判据或预算规则。

> 本文件只记录与建议，不替人做裁决；所有「未标」项均未改动账本、权威源、门禁配置或看板。
