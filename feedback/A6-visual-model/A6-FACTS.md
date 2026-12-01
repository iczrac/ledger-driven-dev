# A6 事实基座（三张图共用的唯一数据来源）

> 生成日期：2026-12-01　|　用途：SBR / MBSE / KSB 三套交付图的组件、连线、数字只能来自本文件
> 采集方式：codegraph v1.6.7（两仓索引，2026-12-01 21:25 建）+ 两仓账本 + 原方案文档
> 纪律：本文件是摘录，不是第二事实源；如与账本/源码冲突，以账本/源码为准并重新生成图。

---

## 1. 代码规模（codegraph status 实测）

| 仓库 | 文件 | 节点 | 边 | 语言 |
|---|---|---|---|---|
| ledger-driven-dev | 194 | 5,672 | 13,183 | Python 191 / YAML 2 |
| julia-dev-squad | 47 | 654 | 1,371 | Python 47 |

ledger 节点构成：method 1,641 / import 1,337 / function 1,274 / variable 954 / class 265 / file 192 / constant 9。

## 2. 账本读写边界（codegraph explore `ledger write governance`）

| 符号 | 位置 | 调用者 | 测试 |
|---|---|---|---|
| `load_ledger` | `scripts/ledger_io.py:36` | 19（`upgrade.py` / `board_contract.py` / `work_panel.py` / `agent_gateway.py` / `asset_bundle.py`） | `tests/tooling/test_work_items.py` |
| `write_ledger` | `scripts/ledger_io.py:64` | 12（`work_panel.py` / `agent_gateway.py` / `asset_bundle.py` / `upgrade.py`） | `tests/tooling/test_work_items.py` |
| `ledger_binding` | `scripts/asset_bundle.py:126` | 3 | 3 跳内无测试 |
| `ledger_detail` | `scripts/build_system_board.py:406` | 1 | 3 跳内无测试 |

`load_ledger` 失败语义：损坏/非对象一律 `ValueError`，交由调用方 fail-closed（源码 `:36-45`）。

## 3. 全链阶段（codegraph query，`scripts/rebuild_all.py` 类定义）

`S0Precheck`(766) → `S1Ontology`(824) → `S2Upgrade`(896) → `S3Evidence`(1012) → `S4Projection`(1247) → `S5Verify`(1388) → `S6EvidenceLedger`(1530) → `S8Blueprints`(1659) → `S7Downstream`(1793)。共 9 个阶段类。

`S6EvidenceLedger` 源码注释（`:1530-1535`）：证据账本输入是账本 + 测试报告，都是链产物，必须排在 S5 之后，否则记录上一代事实。

## 4. 网关（`scripts/agent_gateway.py` 实测）

- `ROLE_POLICIES` 9 个角色（`:80`）：expert-router / greenfield-architect / project-archaeologist / ledger-steward / evidence-auditor / loop-executor / release-steward / platform-steward / goal-orchestrator。
- `ACTIONS` 28 个动作（`:103`）：`ledger-write` 与 `permit-only` 两类；goal-create/approve/reject 带 `approval=True` 且 `approver != agent`。
- 入口 `request()` 在 `:465`；`evaluate()` 在 `:237` 校验 `action in ROLE_POLICIES[role]`。

## 5. 不变量与账本（`governance/DECISION_LEDGER.json`）

- 不变量 **34/34 pass**（`verify_ledger.py --strict`）。
- `verify_ledger.py` 三副本逐字一致：`templates/` / `governance/` / `examples/demo-shop/governance/`（codegraph 显示三处 `verify()` 均在同一行 `:564`，`main` 在 `:1469`）。
- 全链 `needs_run=0`；系统看板 `match=true`。

## 6. 能力点（两仓账本 `capability_model`）

| 仓库 | 能力点 | 模块 | 等级分布 | verified |
|---|---|---|---|---|
| ledger-driven-dev | 22 | METHOD.GOV（1） | L5×21 / L0×1 | 19/22（86.4%） |
| julia-dev-squad | 31 | JULIA.TEAM 11 / JULIA.SKILL 19 / JULIA.INFRA 1 | L3×31 | 31/31 |

合计 **53 个真实能力点**，作为 KSB 底层知识节点（满足 KSB §2.5 的 ≥50 要求）。

等级定义（ledger `capability_model.levels`）：L0 规划中 / L1 契约已定 / L2 代码已落地 / L3 单测覆盖 / L4 运行验证 / L5 生产闭环。

## 7. 设计目标（v1.1 规范 §4 真实指标）

| ID | 指标 | 现状 | 判据 |
|---|---|---|---|
| R1 | 全链同代 | `needs_run=0` | `rebuild_all.py --check` |
| R2 | 账本不变量 | 34/34 | `verify_ledger.py --strict` |
| R3 | 系统看板一致 | `match=true` | `build_system_board.py check` |
| R4 | 目标终态 | `G-CLOSE-LOOP-01 achieved` | `goal_loop --json` |
| R5 | verified 覆盖 | 19/22（86.4%） | `evidence_tier_distribution` |
| R6 | 写入控制 | 网关 CAS + 人批准 | `agent_gateway` |

来源：`feedback/DESIGN-GOALS-SPEC-2026-12-01.md` §4。

## 8. 原方案结构（11-27 第一性原理方案）

- 六步骨架 S1 锚定 → S2 划界 → S3 授权 → S4 实施 → S5 证成 → S6 落账。
- 三触发器 T1 治理面 / T2 契约边界（a/b/c）/ T3 不可逆面。
- 13 附加模组 A1–A13；A6 = 可视化建模，挂载 S2 产出，交付 SBR/MBSE/KSB 图。
- 来源：`feedback/DESIGN-FIRST-PRINCIPLES-2026-11-27.md` §3.3。

## 9. 图形化边界（docs/24 结论）

SBR/MBSE/KSB 是「把图画得更专业」的 prompt 规范：零代码、无校验器、无机器可读输出、无退出码，**进不了 fail-closed 链**。
所以本目录三张图只作**给人看的展示投影**，门禁判定仍来自可机读 JSON 校验。
来源：`docs/24-复述门.md` §五；`feedback/DELIVERY-2.4.0.md` §一、§五。
