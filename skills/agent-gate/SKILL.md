---
name: agent-gate
description: |
  多 Agent 接入网关：默认拒绝的身份、角色、scopes、CAS 指纹、registry 摘要、租约、
  人批准门与 append-only 审计。让不同 Agent 只能经唯一写入口控制开发。
  Triggers: "接入 Agent", "注册 Agent", "多 Agent", "权限", "越权", "并发写入",
  "谁能改账本", "审计", "租约", "agent gate", "access control", "register agent"
license: MIT
metadata:
  scope: downstream
  author: ledger-driven-dev
  version: "2.0.0"
  risk_level: policy_enforcement
  related_skills: [ledger-upgrade, scenario-guard, ledger-verify]
---

# 多 Agent 接入网关（agent-gate）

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

## 输入 / 输出契约

| 命令 | 输入 | 输出 | 副作用 |
|---|---|---|---|
| `status` | `--target P [--json]` | `agent-gate/1`：access schema、agents、leases、审计条数、`registry_sha256`、`current_fingerprint` | **无** |
| `register` | `--agent id --role r --approved-by <人> [--scope PREFIX] --apply` | 登记结果 | **需人批准**；加一条 audit |
| `request` | `--agent id --action a [--code C] --expect-fingerprint FP [--expect-registry-sha S] [--apply]` | `agent-gate/1`：decision / checks / permit / applied / audit | 默认 dry-run；`--apply` 才写 |
| `check` | — | 角色与动作定义自检 | **无** |

退出码：allow → 0；deny → 1；定义自检失败 → 2。

## 九道门（按顺序，任一 deny 即整体拒绝）

```
access_registry → known_action → agent_identity → role_policy → scope_policy
→ cas_fingerprint → registry_cas → human_approval
→ lifecycle_state / ledger_version / lease_free / revision / preflight
```

`preflight` 复用 `scenario_guard.collect()+evaluate()`，把 `blocked_actions` 映射到本次动作。
`registry_cas` 是 F7 的**检测**：手写清单改过就拒绝，但仍由 git 人工合并，不自动合并。

## 接入流程

```bash
# 0) 前置：项目必须已升级（access 登记由 M2 建立）
"${PYTHON:-python3}" scripts/upgrade.py --target P plan --json
"${PYTHON:-python3}" scripts/upgrade.py --target P apply --approved-by <人>
# 按 post_upgrade 的 17 步重新取证、核对资产/版面/预算并复验

# 1) 取票据
"${PYTHON:-python3}" scripts/agent_gateway.py --target P status --json
FP=<status.current_fingerprint>   RS=<status.registry_sha256>

# 2) 人批准注册（Agent 不得自注册，--approved-by 不得等于 --agent）
"${PYTHON:-python3}" scripts/agent_gateway.py --target P register \
  --agent ci-agent --role writer --approved-by <人> --apply

# 3) 先 dry-run，再 apply
"${PYTHON:-python3}" scripts/agent_gateway.py --target P request --agent ci-agent \
  --action claim --code DEMO.API.QUERY.01 --expect-fingerprint "$FP" --json
"${PYTHON:-python3}" scripts/agent_gateway.py --target P request --agent ci-agent \
  --action claim --code DEMO.API.QUERY.01 --expect-fingerprint "$FP" --apply --json

# 4) 编码类动作只签许可，由底层工具带同一指纹执行
"${PYTHON:-python3}" scripts/agent_gateway.py --target P request --agent ci-agent \
  --action code --code DEMO.API.QUERY.01 --expect-fingerprint "$FP" \
  --expect-registry-sha "$RS" --json
```

## 平台注入约定

```
inject : 本技能（skills/agent-gate/SKILL.md）作为权限说明；角色只有 reader / writer / releaser 三个
tools  : agent_gateway.py 的 status／request 子命令（唯一写工具）
         scenario_guard.py（只读工具）
NOT    : ledger_decide.py / ledger_lesson.py / lifecycle.py（人工逃生舱，不暴露给 Agent）
```

## 角色权限速查

| 角色 | 网关亲写 | 只签许可 |
|---|---|---|
| `reader` | — | status / verify |
| `writer` | decide / lesson-confirm / lesson-dismiss / claim / release / retire / restore / goal-* / note-add / note-confirm（人批准）/ note-archive（封存 confirmed 须人批准） | code / generate / bootstrap / discover / status / verify |
| `releaser` | decide-release / freeze / unfreeze / archive | upgrade-plan / status / verify |

`unfreeze` / `archive` 必须 `--approved-by <人>`，且不得等于 `--agent`；`goal-create` / `goal-approve` / `goal-reject` 同样须人批准。
未列出的角色一律拒绝：角色只有上表三个。

## 失败处理

| denied_by | 处理 |
|---|---|
| `access_registry` | 先跑 `ledger-upgrade` 的 apply（人批准） |
| `agent_identity` | 请人 register；**不要换 id 重试** |
| `role_policy` / `scope_policy` | 改由有权角色执行，不借用他人身份 |
| `cas_fingerprint` / `revision` | 重新读账本取新指纹，合并变更后再请求 |
| `registry_cas` | 重读 `registry.json`，用 git 人工合并冲突 |
| `lease_free` | 等对方 `release`，或由人清理超时租约 |
| `human_approval` | 向人要批准人姓名 |
| `lifecycle_state` / `ledger_version` / `preflight` | 按对应 `fix` 处理，无 `--force` 通道 |

## 纪律

- `deny` 后**不得**换 agent id / 换动作 / 直接调底层脚本绕过；改由有权角色执行。
- 许可与拒绝都写 `access.audit`（append-only）；`revision` 每次写入 +1。
- 账本 + 看板 EMBED 由 `ledger_io.write_ledger()` 一起写，35 条不变量不破。
- 网关是**策略执行点，不是 OS 沙箱**：有 shell 的 Agent 仍可绕过，强隔离靠容器 / 只读挂载 / CI 白名单。
- 不新建 `AGENTS.yaml` / 独立审计日志；不手改 `audit` 或 `revision`。

详见 [agent接入与网关](../../docs/04-agent接入与网关.md) 与 [升级与安装](../../docs/06-升级与安装.md)。
