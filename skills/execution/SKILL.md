---
name: execution
description: |
  循环执行的技能封面：从任务队列一次只取一张任务卡，按缺口补齐契约 / 实现 / 单测 /
  测试记录，跑预检与门禁，把证据交回账本治理侧；不改账本派生字段、不批量清队列。
  Triggers: "实现这个能力", "按任务卡开发", "补单测", "补契约", "修 bug", "写代码",
  "跑测试报告", "这条任务卡怎么做", "implement", "code", "fix", "write test"
license: MIT
metadata:
  scope: downstream
  author: ledger-driven-dev
  version: "2.0.0"
  risk_level: write_with_guard
  related_skills: [test-map, scenario-guard, agent-gate, ledger-guard, ledger-decide]
---

# Execution（一次一卡地推进证据）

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

- 手上已有一张任务卡（队列里的下一条），要把它从当前等级推进到目标等级；
- 任务卡指出的证据缺口是契约 / 实现 / 单测 / 测试记录中的某几项；
- 需要一份可交回去的实测报告，而不是「我跑过了」。

不适用：决定做哪一条（`ledger-decide` / 账本治理侧）、生命周期状态转换（`lifecycle`）、
全量质量门禁的定义（`ledger-guard`）。

## 五条纪律

1. **一次一卡**：不批量清队列；任务卡自带等级缺口、文档指向与已确认经验。
2. **经验先读**：拿到卡片先看 `lessons`，前人踩过的坑优先于自己的直觉。
3. **证据决定等级**：写完测试文件不等于通过；需要实测报告时用 `run_tests.py` 产证。
4. **不碰派生字段**：`level` / `completion` / `history` / 看板 `EMBED` 只由生成器写，
   本技能**不具备**、也不宣称具备改写它们的能力。
5. **校验失败即停**：不把红灯留到下一轮。

## Step by step

```bash
# 0) 动手前先确认「此刻能不能动」（只读预检）
"${PYTHON:-python3}" scripts/scenario_guard.py --target P --json

# 1) 读队列里的下一张卡：code / level → target_level / missing_evidence / docs / lessons
"${PYTHON:-python3}" scripts/ledger_control.py plan --target P --intent "按任务卡开发" --json

# 2) 需要新增一条 proposed 决策时，走决策入口（一次一能力，引用真实证据）
"${PYTHON:-python3}" scripts/ledger_decide.py --ledger P/governance/DECISION_LEDGER.json \
    --code DEMO.API.QUERY.01 --title "补齐接口单测" --rationale "任务卡缺 L3 证据" --json

# 3) 多 Agent 场景：写动作一律走唯一写入口，先 dry-run 再 apply
"${PYTHON:-python3}" scripts/agent_gateway.py --target P status --json
"${PYTHON:-python3}" scripts/agent_gateway.py --target P request --agent ci-agent \
    --action code --code DEMO.API.QUERY.01 --expect-fingerprint "$FP" --json

# 4) 按缺口补：契约 → 实现 → 单测 → 测试记录（测试记录是派生层，不手写）
cd P && "${PYTHON:-python3}" governance/run_tests.py --dir tests --top . --out governance/test_report.json --label project

# 5) 收口与复验（跑测试、产证、测试记录、同步、重算、校验；批准人由人给）
"${PYTHON:-python3}" scripts/ledger_finish.py --root P --approved-by <人>
"${PYTHON:-python3}" governance/verify_ledger.py --root P --strict
```

## 输入 / 输出契约

| 项 | 值 |
|---|---|
| 输入 | 一张任务卡（队列下一条）；账本 `capability_model.next_queue` 与 `lessons`（只读） |
| 允许写 | `src/**`、`tests/**`、`docs/**` 正文（一次一张卡）；新增 `proposed` 决策经 `ledger_decide.py` |
| 禁止写 | `level` / `completion` / `history.events` / 看板 `EMBED`；手写测试记录；清空或重写既有测试让报告变绿 |
| 输出 | 逐条证据路径 + 实测报告（passed/total、overall）+ 校验结论 |
| 唯一写入口 | `scripts/agent_gateway.py`（Agent 场景）；底层脚本是人工逃生舱，不作为 Agent 工具暴露 |

## 失败与停止条件

| 情况 | 处理 |
|---|---|
| 任务卡描述含糊或指向不存在的路径 | 退回账本治理侧，不自行脑补 |
| 同一能力已有未完结的 `proposed` 决策 | 停止重复立项 |
| 测试失败 | 修实现或如实记录阻塞，**不删测试、不改断言换绿** |
| `scenario_guard` 出现 `block` | 先修阻塞项，不继续写。读法：加 `--json`，看 `blocked_actions`（被拦的动作，非空就停）、`allowed_actions`（可以做的）和每条 `checks[]` 的 `blocks`／`fix`（缺什么、怎么修）；默认退出码 0 表示「读成功」，要让存在 block 时退出码非 0 用 `--strict`（退出码 2）。`lifecycle`（冻结／归档）见 `agent-gate`。 |
| 门禁或账本校验未全绿 | 停在本轮，不交回「已完成」 |
| 需要产品取舍 / 放弃能力 | 停下来问人 |

## 与其他技能的边界

- 不决定业务优先级、不批量清队列、不替账本治理侧确认经验。
- 不写 `docs.registry` / `docs.obligations` 裁决字段（属账本治理侧）；文档正文的义务裁决也交回去。
- 不做生命周期状态转换（`lifecycle`）、不升级治理骨架（`ledger-upgrade`）。
- 保证的是「按证据把一张卡推进到下一级」，不保证方案是最优解；架构权衡与范围变更回到人和账本治理侧。

## 交接模板

```
任务卡：<CODE.DOMAIN.ITEM.NN>（<level> → <target_level>）
已补证据：契约 / 实现 / 单测 / 测试记录（逐条给路径）
实测报告：passed/total，overall=<pass|fail>
账本变化：生成器重跑后的等级与 tier（不手填）
校验：<结论>  下一负责人：<skill|角色>
停止条件：<任务卡歧义 | 证据路径不存在 | 校验失败 | 无>
```
