# A6 事实基座（三张图共用的唯一数据来源）

> 生成日期：2026-12-02　|　用途：SBR / MBSE / KSB 三套交付图的组件、连线、数字只能来自本文件
> 采集方式：codegraph v1.6.7（两仓索引，2026-12-02 重新同步）+ 两仓账本 + 系统看板控制塔投影
> 纪律：本文件是摘录，不是第二事实源；如与账本/源码冲突，以账本/源码为准并重新生成图。

## 0. 建模基线（2026-12-02 换基线决策）

| 项 | 口径 |
|---|---|
| 建模基线 | **v2 实施现状**（2026-12-01 落地：控制塔、图形化、系统看板架构图，`system-board-data/4`） |
| 结构来源 | 11-27 原方案的 S1–S6 六步、T1/T2/T3 触发器、A1–A13 附加模组；v2 §3.1 明确保留，故骨架不变 |
| 历史边界 | 11-27 原方案、`DESIGN-GOALS-SPEC-2026-12-01.md` v1.1 是历史截面，旧计数（31/32 条、L3×31）不回写 |
| 决策人 | iczrac（2026-12-02 确认：A6 三图基线由「原方案暂定」改为「v2 实施现状」） |
| 交付边界 | 三图仍是给人看的展示投影，不作门禁判定依据（`docs/24` §五）；换基线不改变任何门禁与账本字段 |

> 换基线只影响图的建模口径与本文数字，不改 `DESIGN-FIRST-PRINCIPLES-2026-11-27.md`，也不把 v2 草案升为权威源。

---

## 1. 代码规模（codegraph status 实测，2026-12-02 同步后）

| 仓库 | 文件 | 节点 | 边 | 语言 |
|---|---|---|---|---|
| ledger-driven-dev | 197 | 5,726 | 13,320 | Python 194（184 带符号）/ YAML 2 / JavaScript 1 |
| julia-dev-squad | 47 | 654 | 1,371 | Python 47 |

ledger 节点构成：method 1,647 / import 1,343 / function 1,296 / variable 971 / class 265 / file 195 / constant 9。
换基线日实测较 2026-12-01 快照增加 3 文件、54 节点、137 边（新增 v2 控制塔与架构图相关测试/模板）。

## 2. 账本读写边界（codegraph explore，2026-12-02）

| 符号 | 位置 | 调用者 | 测试 |
|---|---|---|---|
| `load_ledger` | `scripts/ledger_io.py:36` | 16（5 文件：`upgrade.py` / `board_contract.py` / `work_panel.py` / `agent_gateway.py` / `asset_bundle.py`） | `tests/tooling/test_work_items.py` |
| `write_ledger` | `scripts/ledger_io.py:64` | 9（4 文件：`work_panel.py` / `agent_gateway.py` / `asset_bundle.py` / `upgrade.py`） | `tests/tooling/test_work_items.py` |
| `ledger_binding` | `scripts/asset_bundle.py:126` | 3 | 3 跳内无测试 |
| `ledger_detail` | `scripts/build_system_board.py` | 1 | 3 跳内无测试 |

`load_ledger` 失败语义：损坏/非对象一律 `ValueError`，交由调用方 fail-closed（源码 `:36-45`）。

## 3. 全链阶段（codegraph query，`scripts/rebuild_all.py` 类定义行号，2026-12-02）

`S0Precheck`(789) → `S1Ontology`(852) → `S2Upgrade`(924) → `S3Evidence`(1040) → `S4Projection`(1275) → `S5Verify`(1416) → `S6EvidenceLedger`(1558) → `S8Blueprints`(1687) → `S7Downstream`(1821)。共 9 个阶段类。

`S6EvidenceLedger` 源码注释：证据账本输入是账本 + 测试报告，都是链产物，必须排在 S5 之后，否则记录上一代事实。

## 4. 网关（`scripts/agent_gateway.py` 实测）

- `ROLE_POLICIES` 9 个角色（`:80`）：expert-router / greenfield-architect / project-archaeologist / ledger-steward / evidence-auditor / loop-executor / release-steward / platform-steward / goal-orchestrator。
- `ACTIONS` 28 个动作（`:103`）：`ledger-write` 与 `permit-only` 两类；goal-create/approve/reject 带 `approval=True` 且 `approver != agent`。
- `evaluate()` 在 `:209`（角色/动作校验在 `:237`）；入口 `request()` 在 `:465`。

## 5. 不变量与账本（两仓 `governance/DECISION_LEDGER.json`）

- ledger-driven-dev：`verify_ledger --strict` **34/34 pass**，na=0，全链 `needs_run=0`，系统看板 `match=true`。
- julia-dev-squad（2.30.0 升级后）：**29 pass / 0 fail / 5 na**（4 项为声明 opt-out 或无候选，1 项为旧账本未启用目标编排）；`test_results` 维持 opt-out，`approved_by=iczrac`。
- `verify_ledger.py` 三副本逐字一致：`templates/` / `governance/` / `examples/demo-shop/governance/`（`verify()` 均在 `:564`，`main()` 均在 `:1441`，1,501 行）。

## 6. 能力点（两仓账本 `capability_model`，2026-12-02 实测）

| 仓库 | 能力点 | 模块 | 等级分布 | verified |
|---|---|---|---|---|
| ledger-driven-dev | 22 | METHOD.GOV（1） | L5×21 / L0×1 | 19/22（86.4%），declared 3 |
| julia-dev-squad | 31 | JULIA.TEAM 11 / JULIA.SKILL 19 / JULIA.INFRA 1 | L4×31（升级后由 L3 升 L4） | 31/31（100%） |

合计 **53 个真实能力点**，作为 KSB 底层知识节点（满足 KSB §2.5 的 ≥50 要求）。
等级定义（ledger `capability_model.levels`）：L0 规划中 / L1 契约已定 / L2 代码已落地 / L3 单测覆盖 / L4 运行验证 / L5 生产闭环。

## 7. v2 实施现状指标（替代 v1.1 §4，作为 MBSE 需求层基线）

来源：`SYSTEM_DATA.control`（`system-board-data/4`，2026-12-01 23:57 HKT 截面）。

| ID | v2 指标 | 当前实测 | 判据 |
|---|---|---|---|
| R1 | 目标对齐 | 1/1（`G-CLOSE-LOOP-01 achieved`，三判据全 met） | `_goal_alignment()` |
| R2 | 账本不变量 | ledger 34/34、julia 29 pass/0 fail | `verify_ledger --strict` |
| R3 | 派生同代与视图 | 系统看板 `match=true`、schema 4、8 视图 | `build_system_board.py check` |
| R4 | 目标偏离度 | 1 = evidence_fail 0 + na 超预算 1 + drift 0 + 越界 0 + stale 0 | `control.summary.deviation` |
| R5 | na 预算 | julia 5/2（已批准口径偏离），ledger 0/2 | `checks[].status=na` 计数 |
| R6 | 写入控制 | 网关 CAS + 人批准；信封状态 `not_declared`（未冒充生效） | `agent_gateway` / `_envelope_status()` |

结果验证包 2 份；负向路径与 diff 如实标 `not_available`，人工结论 `not_recorded`。

## 8. 骨架来源（11-27 原方案，历史截面，不随换基线回写）

- 六步骨架 S1 锚定 → S2 划界 → S3 授权 → S4 实施 → S5 证成 → S6 落账。
- 三触发器 T1 治理面 / T2 契约边界（a/b/c）/ T3 不可逆面。
- 13 附加模组 A1–A13；A6 = 可视化建模，挂载 S2 产出，交付 SBR/MBSE/KSB 图。
- 来源：`feedback/DESIGN-FIRST-PRINCIPLES-2026-11-27.md` §3.3；v2 §3.1 明确保留骨架，故三图结构来源不变、建模基线改为 v2 现状。

## 9. 图形化边界（docs/24 结论，不变）

SBR/MBSE/KSB 是「把图画得更专业」的 prompt 规范：零代码、无校验器、无机器可读输出、无退出码，**进不了 fail-closed 链**。
所以本目录三张图只作**给人看的展示投影**，门禁判定仍来自可机读 JSON 校验。
来源：`docs/24-复述门.md` §五；`feedback/DELIVERY-2.4.0.md` §一、§五。
