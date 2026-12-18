---
name: ledger-decide
description: |
  从 capability_model.next_queue 取一条任务，按纪律生成 proposed 决策写入账本。
  强制"一能力一决策"、证据引用、稳定 id 分配；禁止手改等级、禁止直接 done。
  Triggers: "下一轮做什么", "定个决策", "写一条 proposed", "把任务变决策",
  "立项", "规划下一轮", "create decision", "plan next capability"
license: MIT
metadata:
  scope: downstream
  author: ledger-driven-dev
  version: "2.0.0"
  risk_level: write_with_guard
  related_skills: [ledger-scan, ledger-verify, ledger-lesson]
---

# Ledger Decide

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

`ledger-scan` 之后、`next_queue` 非空、需要为某个能力正式立项时。

## 输入 / 输出契约

| 项 | 值 |
|---|---|
| 输入 | 账本路径 + 目标能力 `code`（来自 `next_queue`） |
| 输出 | 在 `entries` 追加一条 `status: proposed` 决策，返回其 id |
| 副作用 | 写 `entries` 与一条 `history` 审计事件；不改 `capability_model` / `lessons` |

## 步骤

```bash
# 1. 先看任务卡（含缺失证据、文档、经验）
"${PYTHON:-python3}" - <<'PY'
import json
d=json.load(open('governance/DECISION_LEDGER.json'))
for t in d['capability_model']['next_queue'][:3]:
    print(t['code'], t['level'], '→', t['target_level'], t['missing_evidence'], t['lessons'])
PY

# 2. 用脚本写入 proposed（自动检查重复、分配 id、填证据）
"${PYTHON:-python3}" scripts/ledger_decide.py --ledger governance/DECISION_LEDGER.json \
    --code DEMO.API.QUERY.01 --title "DEMO · 能力建设 · 补齐订单查询接口单测" \
    --rationale "next_queue rank 1，缺契约/单测/测试记录" --target-level L3 \
    --approved-by <人> --reason "本轮规划"
#    标题必须是三段式「项目短名 · 类型 · 简述」；--target-level 是结案的证据门槛。
#    写入后下游项目会自动重算投影，不用再手动跑生成器。

# 3. 验证（决策变更不应破坏任何不变量）
"${PYTHON:-python3}" governance/verify_ledger.py --root . --strict

# 4. 实现完成后结案（只认证据：能力没达到决策目标等级就拒绝并说明缺什么）
"${PYTHON:-python3}" scripts/ledger_decide.py done --ledger governance/DECISION_LEDGER.json \
    --id D-002 --approved-by <人> --reason "单测通过，证据达标"
# 或者在下游项目一键收口（不要和上一条同时跑）
"${PYTHON:-python3}" <方法仓>/scripts/ledger_finish.py --root . --approved-by <人> --close-decisions
```

## 登记能力点：registry.json 是唯一允许手改的输入

`governance/registry.json` 是唯一允许手改的输入文件（没有专门的登记指令：登记能力点就是编辑它）。生成器每次重算会**重排它的版面并补写 `test_records` 声明**，所以每次改之前先重新读一遍文件，别凭记忆里的文本去替换。

**示例一：在既有 module 下新增一个 cap**——把下面这个对象追加到该 module 的 `caps` 数组里：

```json
{"name": "导出", "domain": "EXPORT", "impl": ["notes/export.py"], "tests": ["tests/unit/test_export.py"]}
```

**示例二：新增一个 module**——把下面这个对象追加到顶层 `modules` 数组里（module 的 `code` 是能力码第二段，`caps` 里的 `domain` 是第三段）：

```json
{
  "code": "CLI",
  "name": "命令行",
  "src": ["notes/"],
  "caps": [
    {"name": "命令", "domain": "CMD", "impl": ["notes/cli.py"], "tests": ["tests/unit/test_cli.py"]}
  ]
}
```

改完先跑生成器与 `verify --strict`；实现与单测还没写时照样可以先登记，规划阶段 verify 不会失败。

## 批准人（`--approved-by`）

批准人必须是人，不得是执行的 Agent。人不在场时，Agent 不要自己编一个名字：**停下来请人批准**，或由人**事先授权一个代号**（写进任务说明或对话里，再用这个代号）。沙盒试用时 Agent 代填的名字（例如 `trial-owner`）只是试用代填，不是真人批准，要在记录里和回报里标明。

## 硬纪律

1. **一能力一决策**：已有未完结 `proposed` 时拒绝重复立项；
2. **证据必须真实**：`evidence` 引用真实路径或能力 code，不写"稍后补"；
3. **不做价值裁决**：优先级由人定，你只提供任务卡和选项；
4. **写入只能 proposed**：`done` 只能经 `ledger_decide.py` 的 `done`（或 `ledger_finish.py` 的 `--close-decisions`）流转，且对应能力已达决策目标等级；结案只看生成器算出的真实等级（账本里自填的字段不采信），防手改靠 `ledger_append_only.py` 沿 git 历史逐对比对；立项的 `--target-level` 必须高于能力当前等级；
5. **取代而非改写**：推翻旧决策用 `supersedes`，不删旧条目。

## 威胁模型

**威胁模型**：工具要防的是 agent 走捷径（用受支持的指令或参数取巧）和粗心的手动修改；蓄意手写账本 JSON（伪造事件、快照、转移纪录）不在工具防范范围内，交给 git 审查加 CI 的已提交状态检查；伪造证据本身（例如 CI 也会跑的假测试）、改写 git 历史（靠分支保护）同样不在范围内。`verify` 与只追加检查都不能防蓄意伪造，文档与技能都不得暗示它们能。

## 失败处理

| 现象 | 处理 |
|---|---|
| 目标 code 不在 `next_queue` | 先 `ledger-scan`；若已达 L5 则无需立项 |
| 已有未结 `proposed` | 不写新条目，向人报告现有决策 id 与状态 |
| verify 失败 | 停止，按 `ledger-verify` 修复表处理 |
