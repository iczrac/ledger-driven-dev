# 黄金范例：一句话走完整条治理链

**可运行、可复算、全程只读**的端到端演示，对象就是本仓自身的账本与注册表。

## 运行

```bash
# 在 ledger-driven-dev 方法仓根目录
bash examples/golden-walkthrough/run.sh
```

四步链路（全部 `--json` 只读，无 `--apply`、无写盘）：

| 步骤 | 命令 | 说明 |
|---|---|---|
| 1 复述门 | `intent_restate.py --intent-file` | 人话 → 结构化声明 → 真实 registry/账本锚定 |
| 2 控制入口 | `ledger_control.py plan --intent` | 固定规则给出下一步技能；写入只走 `agent_gateway.py` |
| 3 来源投影 | `provenance_view.py --kind issue` | issue 按 `[AI推断]`/`[人确认]` 分组展示 |
| 4 完成定义 | `provenance_view.py --kind task` | 从任务卡派生 `definition_of_done`；队列为空时如实显示 `tasks=0` |

## 三个第一性原理在范例里的落点

1. **声明权 ≠ 伪造权**：步骤 1 的能力码 `METHOD.GOV.GATE.22` 必须在账本里真实存在，
   否则 `cap_anchored` 拒；人话照抄不算复述，`restate_nonempty` 拦。
2. **零新判定权**：步骤 2 的下一步技能来自固定关键词规则，入口只读、不代人判断。
3. **单一事实源**：步骤 3/4 不往账本加 `origin` / `definition_of_done` 字段——
   它们是把既有 `source` / `derived_from` / `owner` / `missing_evidence` 做只读投影。

## 可复算验证

```bash
bash examples/golden-walkthrough/run.sh > /tmp/a.log
bash examples/golden-walkthrough/run.sh > /tmp/b.log
diff /tmp/a.log /tmp/b.log   # 无差异
```
