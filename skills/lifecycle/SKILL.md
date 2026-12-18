---
name: lifecycle
description: |
  项目生命周期与发布闸门的技能封面：冻结 / 解冻 / 归档 / 能力退役 / 恢复登记 /
  领用 / 释放的状态裁决与人工批准门；冻结与归档期间只做只读取证，发布前只读核对
  文档状态能不能放行。
  Triggers: "冻结", "解冻", "归档", "移交", "发布窗口", "能力退役", "下线",
  "恢复登记", "任务领用", "释放租约", "发布门", "文档状态放行", "能不能解冻",
  "freeze", "unfreeze", "archive", "retire", "restore", "claim", "release"
license: MIT
metadata:
  scope: method-repo
  author: ledger-driven-dev
  version: "2.0.0"
  risk_level: write_with_approval
  related_skills: [scenario-guard, agent-gate, ledger-guard, ledger-verify, doc-lifecycle]
---

# Lifecycle（生命周期与发布闸门）

## 执行语境（先读）

本文命令示例中的 `scripts/xxx.py` 是**方法论仓库**（`ledger-driven-dev/`）内的权威工具路径，只在该仓库根目录执行才成立。

在已安装本体系的目标项目根目录下：

- 目标项目的 `scripts/` 下没有方法仓工具副本；照抄 `scripts/lifecycle.py` 一类命令会 file not found，不要照抄。
- 需要方法仓工具本体时，切到方法仓根目录执行。

## When to Use

- 要把项目从 `active` 切到 `frozen` / `archived`，或从 `frozen` 回到 `active`；
- 要登记某个能力编码退役 / 恢复登记，或处理同一编码的领用与释放；
- 冻结期有人要求写入，需要给出「拒绝 + 合法出口」而不是绕过；
- 发布前要一份只读的「文档状态能不能放行」结论（发布门）。

不适用：业务功能的开发顺序（`execution`）、能力等级与决策取代链（`ledger-decide`）、
文档正文的撰写与裁决（`doc-lifecycle` / 账本治理角色）。

## 三条硬边界（先记住，再动手）

1. **单一事实源**：状态只写账本内的 `lifecycle` / `retired_caps` / `execution` 字段。
   不新建 `LIFECYCLE.json` / `RUN_STATE.json` 之类的第二事实源。
2. **历史不可改写**：状态操作只追加账本内 append-only 的 `lifecycle.log`；
   **绝不写 `history.events`**——那条链由生成器维护，混入人工状态会让
   「末事件指纹 == 当前模型」失效。
3. **归档是终态**：需要继续开发就复制出新项目，不复活旧账本（否则历史会被改写成「从未交付过」）。

## Step by step

```bash
# 0) 先问「此刻允许什么动作」（只读预检，不写任何东西）
"${PYTHON:-python3}" scripts/scenario_guard.py --target P --json

# 1) 读当前状态、批准人、领用与退役清单（只读）
"${PYTHON:-python3}" scripts/lifecycle.py --target P --json status

# 2) 状态转换：需要人批准的动作先向人要到批准人姓名，不代填
"${PYTHON:-python3}" scripts/lifecycle.py --target P freeze --reason "发布窗口" --actor "release-bot"
"${PYTHON:-python3}" scripts/lifecycle.py --target P unfreeze --approved-by "张三"
"${PYTHON:-python3}" scripts/lifecycle.py --target P archive --approved-by "张三" --reason "交付完成"
"${PYTHON:-python3}" scripts/lifecycle.py --target P retire --code DEMO.CORE.ORDER.01 \
    --reason "被统一订单服务取代" --superseded-by DEMO.CORE.ORDER.02
"${PYTHON:-python3}" scripts/lifecycle.py --target P restore --code DEMO.CORE.ORDER.01 --reason "撤销退役登记"
"${PYTHON:-python3}" scripts/lifecycle.py --target P claim --code DEMO.API.QUERY.01 --actor "agent-1"
"${PYTHON:-python3}" scripts/lifecycle.py --target P release --code DEMO.API.QUERY.01 --actor "agent-1"

# 3) 多 Agent 场景：状态变更必须走唯一写入口，先 dry-run 再 apply
"${PYTHON:-python3}" scripts/agent_gateway.py --target P status --json
"${PYTHON:-python3}" scripts/agent_gateway.py --target P request --agent ci-agent \
    --action freeze --expect-fingerprint "$FP" --json
"${PYTHON:-python3}" scripts/agent_gateway.py --target P request --agent ci-agent \
    --action unfreeze --approved-by "张三" --expect-fingerprint "$FP" --apply --json

# 4) 发布门（只读）：文档状态有 stale / 未复核 plan / suspect 未清 → 不放行
"${PYTHON:-python3}" scripts/doc_lifecycle.py check --target P --json
"${PYTHON:-python3}" scripts/doc_lifecycle.py gate --target P --json

# 5) 状态变更后必须复验，不留红灯到下一轮
"${PYTHON:-python3}" governance/verify_ledger.py --root P --strict
bash scripts/check.sh
```

## 输入 / 输出契约

| 项 | 值 |
|---|---|
| 输入 | 项目根 `P`；账本 `governance/DECISION_LEDGER.json` 的 `lifecycle` / `retired_caps` / `execution` / `access`（只读） |
| 写入口 | `scripts/lifecycle.py`（人工逃生舱）与 `scripts/agent_gateway.py`（Agent 唯一写入口） |
| 输出 | 账本内 `lifecycle` / `retired_caps` / `execution` / `lifecycle.log` 字段；看板 EMBED 由脚本同步 |
| 只读输出 | `lifecycle.py` 的 `status`（状态 / 批准人 / 领用 / 退役清单）、`scenario_guard.py`（`scenario-preflight/1`）、`doc_lifecycle.py` 的 `check`（`doc-lifecycle/1`） |
| 退出码 | `lifecycle.py`：0 成功 / 1 状态不合法或参数缺失 / 2 账本不可读；`agent_gateway.py`：0 允许 / 1 拒绝 / 2 定义自检失败 |

## 失败与停止条件

| 情况 | 处理 |
|---|---|
| `unfreeze` / `archive` 缺 `--approved-by` | `lifecycle.py` 直接拒绝；向人提问要批准人，**不代填、不换 Agent id 重试** |
| 项目处于 `frozen` 而请求的是写动作 | 拒绝；冻结期只允许 `unfreeze` / `status` / `release` 一类动作 |
| 项目处于 `archived` | 所有写动作一律拒绝（含 `lifecycle` 自身）；建议复制新项目 |
| `scenario_guard` 出现任一 `block` | 先修阻塞项，不做状态转换 |
| 能力已 `retire` 但 `registry.json` 仍声明该能力 | 提示人工移除声明，**不要自己改清单** |
| 同一编码被不同 actor 重复 `claim` | 拒绝；先让对方 `release` |
| 发布门发现 `stale` / 未复核 plan / `suspect` 未清 | 阻塞并列出文件与原因；裁决属账本治理角色，不在本技能 |

## 与其他技能的边界

- **不写 `history.events`**、不改能力等级 / 完成度 / 看板 EMBED：那些是生成器的派生层。
- **不自行批准**：`unfreeze` / `archive` 是批准动作不是技术动作；没有批准人就停下来问人。
- 不写 `docs/**` 正文、不写 `docs.registry` / `docs.obligations`：发布门只**只读**核对文档状态，
  裁决与补正文分别交 `doc-lifecycle` 与执行侧技能。
- 不决定业务优先级、不放弃能力：那属于人 + 账本治理角色。
- 不新建第二事实源、不手改 `access.audit` / `access.revision`。

## 交接模板

```
状态：<active|frozen|archived>  批准人：<name|无>
阻塞动作：<blocked_actions>  退役编码：<code → superseded_by>
在执行领用：<code / actor / at>
发布门：<blocked|allowed>  阻塞文档：<path:reason>
下一步负责人：<skill|角色>  前置条件：<...>
```
