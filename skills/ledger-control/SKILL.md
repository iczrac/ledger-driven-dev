---
name: ledger-control
description: |
  账本控制入口的技能封面（只读）：把一句人话意图投影成「下一步用哪个技能、要不要人批准、
  写入只能走哪里」，并只读呈现账本状态、生命周期、队列笔数与已安装资产摘要。
  只 plan / status，不 run、不代签、不写任何文件。
  Triggers: "控制 ledger", "ledger control", "下一步", "下一步该用什么", "用哪个 skill",
  "该用哪个技能", "这件事要不要人批", "写入走哪里", "账本现在什么状态",
  "plan", "status", "只读投影"
license: MIT
metadata:
  scope: downstream
  author: ledger-driven-dev
  version: "2.0.0"
  risk_level: read_only
  related_skills: [ledger-guard, ledger-decide, lifecycle, execution]
---

# Ledger Control（只读控制入口）

## 执行语境（先读）

下游项目里没有 `scripts/`。本文里写 `scripts/xxx.py` 的方法仓脚本，一律用**方法仓的绝对路径**调用，
并把参数指向本项目（`--root`／`--target`／`--ledger`）：

```bash
"${PYTHON:-python3}" <方法仓>/scripts/xxx.py --root .
```

`<方法仓>` 就是项目根 `.ledger-method-repo` 文件里记录的路径（安装技能时写入，已被 `.gitignore`，不入库）。
写 `governance/xxx.py` 的是项目内的工具副本，直接在项目根调用。

**换机器、换用户后**：`.ledger-method-repo` 不存在或路径失效，`asset_bundle.py` 的 `verify` 会报 `method_repo`。
在新机器上的方法仓里重跑下面这条命令即可重新记录：

```bash
"${PYTHON:-python3}" <方法仓>/scripts/asset_bundle.py install --target <本项目绝对路径> --apply --approved-by <人>
```

## When to Use

- 不知道现在该用哪个技能，想先要一份**只读**的「下一步」投影；
- 想确认某件事要不要人批准、写入只能走哪个入口；
- 想在不碰任何文件的前提下看账本状态、生命周期、队列笔数与已安装资产摘要。

不适用：真正执行动作（写码、冻结、决策、升级）、跑门禁（`ledger-guard`）、
决定业务优先级（人与账本治理侧）。

## 只做两件事

| 命令 | 作用 | 副作用 |
|---|---|---|
| `plan` | 意图 → `phase` / `next_skills` / `write_entry` / `approval_required` / `evidence_refs` / `stop_conditions` | **无** |
| `status` | 只读呈现账本状态、lifecycle、next_queue 笔数、installed_assets 摘要 | **无** |

**不做**：不 run、不 apply、不代签、不建自动化、不写任何文件、不改账本、
不把 `missing` / `n/a` 当成 `0`。

## Step by step

```bash
# 1) 意图投影（只读）
"${PYTHON:-python3}" scripts/ledger_control.py plan --target P --intent "校验账本" --json
"${PYTHON:-python3}" scripts/ledger_control.py plan --target P --intent "初始化项目" --json
"${PYTHON:-python3}" scripts/ledger_control.py plan --target P --intent "冻结项目" --json

# 2) 状态投影（只读）
"${PYTHON:-python3}" scripts/ledger_control.py status --target P --json

# 3) 真正要动手时：按投影结果切到对应技能，写入一律经唯一写入口
"${PYTHON:-python3}" scripts/agent_gateway.py --target P status --json
```

## 输入 / 输出契约

| 项 | 值 |
|---|---|
| 输入 | 目标项目根 `P`；`governance/DECISION_LEDGER.json` 与 `governance/registry.json`（只读） |
| 输出 | `ledger-control/1`：`phase` / `next_skills` / `write_entry` / `approval_required` + `approval_who` / `evidence_refs`（`source_ref` + `sha16`）/ `stop_conditions` / `readonly=true` |
| 缺档 | 一律标 `missing`（摘要留空），不猜、不用默认值顶替 |
| 退出码 | 0 权威档齐备；1 有权威档缺失（输出仍完整）；2 用法错误 |

## 纪律

- **不猜**：意图未命中固定关键词表时明说 `unknown`、`next_skills` 为空，请人补充意图。
- **不凭造技能**：`next_skills` 只能指向权威源里真实存在的技能目录；命中但不存在的一律剔除并写进 `stop_conditions`。
- **不代签**：需要人批准的动作只报告「要人批、批准人不得等于执行 Agent」，不替人填 `--approved-by`。
- **不写**：所有写动作走 `scripts/agent_gateway.py`；本技能不提供 run / apply。
- **不越权判断**：输出是规则投影，不是裁决；优先级、范围与取舍回到人和账本治理侧。

## 失败与停止条件

| 情况 | 处理 |
|---|---|
| 账本或 registry 缺失 / 不可读 | 输出仍完整但标 `missing`，退出码 1；先补治理骨架或接入盘点 |
| 意图 `unknown` | 不猜；请人补充意图 |
| `approval_required=true` | 停下来向人取批准人姓名，不代填、不换 Agent id 重试 |
| 需要真正执行动作 | 交回对应技能；本入口不执行 |

## 与其他技能的边界

- 本技能是唯一的控制入口：负责「该用哪个技能 + 要不要人批 + 写到哪」；权限由网关 reader／writer／releaser 三角色执行。
- 不执行门禁、不产证、不改账本；`ledger-guard` / `ledger-verify` 才是校验入口。
- 不做生命周期状态转换（`lifecycle`）、不写码（`execution`）、不立项（`ledger-decide`）。
