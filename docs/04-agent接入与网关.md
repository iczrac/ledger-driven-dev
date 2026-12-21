# 04 · agent 接入与网关

声明的权限不是权限：判定是否安全的逻辑必须和写入动作处在同一个执行点。这一篇描述技能、控制入口、预检、复述门、网关与受控目标。演进过程见 [CHANGELOG](../CHANGELOG.md)。

## 一、技能与控制入口

`skills/*/SKILL.md` 是纯文本，可装进 WorkBuddy，也可作任意 agent 的 system prompt / tool spec。权威源是本仓库；目标项目经升级拿到只读副本（见 [06](06-升级与安装.md)）。技能清单以目录与 `asset_bundle.py` 的 `--check` 为准；只有声明 `scope: downstream` 的技能（下游循环用得到、且引用的指令在下游都解析得到，方法仓脚本按绝对路径调用）会装进下游项目，只服务方法仓自己的留在方法仓，按场景分组：

<!-- gen:skills -->
共 26 个技能（技能名来自目录；「场景分组（人写）」由本脚本与目录双向对账）。其中 13 个核心技能（`agent-gate`、`asset-install`、`execution`、`intent-restate`、`ledger-control`、`ledger-decide`、`ledger-finish`、`ledger-lesson`、`ledger-scan`、`ledger-verify`、`project-bootstrap`、`project-discover`、`work-panel`）声明 `scope: downstream`，会装进下游项目；其余 13 个依赖方法仓脚本，留在方法仓、不进可安装清单：

| 分组（人写） | 技能 |
| --- | --- |
| 控制与意图 | `ledger-control`、`intent-restate`、`goal-orchestrate`、`execution` |
| 进场 | `project-discover`、`project-bootstrap` |
| 账本循环 | `ledger-scan`、`ledger-verify`、`ledger-decide`、`ledger-finish`、`ledger-lesson`、`ledger-guard` |
| 写入前与状态 | `scenario-guard`、`lifecycle`、`agent-gate` |
| 文档与追溯 | `doc-rebuild`、`doc-lifecycle`、`graph-compare`、`layout-inspect` |
| 升级与规模 | `ledger-upgrade`、`method-assets`、`asset-install`、`board-layout`、`scale-budget` |
| 工作台 | `work-panel`、`test-map` |
<!-- /gen -->

`ledger_control.py` 的 `plan --intent "…"` 只读投影「下一步用哪个技能、要不要人批、写到哪」；未知意图不猜。`ledger_control.py` 的 `status` 另给能力数、等级分布、verified 覆盖与健康度（取自账本，缺则标 missing）。写入类的收尾由 `ledger_finish.py`（一键收口）与 `ledger_decide.py` 的 `done`（决策结案）承担，不放在只读的 `ledger_control` 里。`init_project.py` 会自动建目录、`git init`、写 `.gitignore`，结尾列出安装技能等后续命令。

最小消费路径：读 `capability_model.next_queue`（任务卡已带经验与笔记）、按 `missing_evidence` 补证据、重跑生成器与校验，发现可复用规律走经验确认。任何 `verify` 失败（`fail`）立即停；`na` 不是失败：规划阶段尚无任何证据的 L0 能力点，`registry_impls_exist` 判 `na`（实现待写），一旦它有了别的证据却缺实现就转为 `fail`。决策结案走 `ledger_decide.py` 的 `done`（对应能力达到决策目标等级才放行，被拒绝时不改任何文件；写到一半失败时账本与看板回到原字节，退出码 2）；结案只看生成器算出的真实等级，账本里自填的字段不采信；`verify` 对决策做账本内一致性与真实等级检查，防手动修改靠 `ledger_append_only.py` 默认沿 git 历史逐对比对（既有事件不得改写、转 `done` 必须追加结案事件、旧决策冻结名单不得再变、新追加的签字事件字段须齐全）。**威胁模型**：工具要防的是 agent 走捷径（用受支持的指令或参数取巧）和粗心的手动修改；蓄意手写账本 JSON（伪造事件、快照、转移纪录）不在工具防范范围内，交给 git 审查加 CI 的已提交状态检查；伪造证据本身（例如 CI 也会跑的假测试）、改写 git 历史（靠分支保护）同样不在范围内。`verify` 与只追加检查都不能防蓄意伪造，文档与技能都不得暗示它们能。实现写完用 `ledger_finish.py` 一键收口（只暂存不提交，结尾提示生成物有变化属正常、请提交）；经验候选用 `ledger_lesson.py` 的 list 子命令只读列出。批准人必须是人：人不在场时 Agent 停下来请人批准，或由人事先授权一个代号，试用时代填的名字要标明。README、docs、技能里调用方法仓脚本的命令示例（范围是 `scripts/` 下所有带 argparse 的脚本，含 `python3.11`、`$PY`、`~~~` 围栏、缩进代码块、`cd scripts && python3 X.py` 等写法），以及脚本运行时印出的 hint／fix／下一步命令（解释器统一写带引号的 `"${PYTHON:-python3}"`，由 `_cmdline.method_cmd` 组出；技能围栏、README 与 init 印出的下一步同样这样写——没设 `PYTHON` 时回落到 `python3`，版本不够得到版本守卫的退出码 2，而不是把 .py 当可执行文件跑出 126），由测试逐条交给脚本自己的 argparse 解析（子指令、必填参数、未知参数），示例与参数对不上、或示例无法解析，都会判红；只有「不要照抄」这类只写脚本名、不带参数的说明句被排除。注意 `agent_gateway.py` 的 `--target` 是顶层参数，写在 `request` 之前。子命令在前的脚本（`agent_gateway.py`、`asset_bundle.py`、`upgrade.py`、`ledger_runtime.py` 等），围栏外「脚本名＋它自己的子命令名」同样判失败，子命令名取自各脚本自己的解析器。

## 二、复述门

意图没听懂就路由是危险的。复述门要求 agent 把理解写成结构化声明，由机器锚定校验：

```json
{"schema": "intent-restate/0", "raw_intent": "用户原话", "restatement": "自己的话复述",
 "intents": ["code"], "capabilities": ["METHOD.GOV.RESTATE.08"],
 "write_scope": ["docs/test_records/**"], "open_questions": []}
```

校验：schema、复述非照抄、意图合法、<!-- claim: tests/meta/test_doc_claims.py::DocumentedBehaviorTest.test_restate_gate_does_not_read_registry_codes -->能力码能在账本（能力模型、任务队列、工作项 `scope`）里找到、写入范围合法、只读意图不得写、无多业务意图竞争、`meta` 元指令一律要人确认（有没有开放问题都是如此）。任一 reject → `reject`；否则有待澄清 → `need_clarification`；否则 `allow`（退出码 2 / 1 / 0）。

```bash
python3 scripts/intent_restate.py --target . --intent-file intent.json --json
```

## 三、写入前预检

```bash
python3 scripts/scenario_guard.py --target P --expect-fingerprint "$FP" --strict
```

账本不变量回答「账本有没有坏」，预检回答「现在能不能动」：证据新鲜度、并发指纹、冻结／归档、版本兼容、git 完整性、批准人、脱敏。有 `block` 时按 `fix` 处理。

场景空间由 [场景矩阵](../verification/generated/SCENARIO_MATRIX.md) 定义（`scripts/scenario_matrix.py` 单一定义，每个「已覆盖」都有探针）。推导公理：状态完备、证据对当前源码有效、单点写入、时间可逆、未知即停止、边界闭合。已知残差包括多仓联合门禁与生成器全量重算成本。

生命周期状态（`lifecycle.py`）：冻结期拒绝写入（`unfreeze`、`status`、`release` 除外），经网关请求时只放行 `unfreeze`；归档为终态。`unfreeze`／`archive` 必须人批准。

## 四、网关

`agent_gateway.py`（`agent-gate/1`）是给 agent 的唯一写入口，默认拒绝。一次请求依次过门，任一 `deny` 整体拒绝（括号内是返回结果里的检查 id）：

<!-- gen:gateway-gates -->
共 13 道门，顺序与 `evaluate()` 的执行顺序一致（检查 id 与顺序来自代码，括号前的说明文字是人写的）：

1. 账本有 `access` 登记（未升级即拒）（`access_registry`）
2. 动作在白名单（`known_action`）
3. agent 已登记且启用（`agent_identity`）
4. 角色有权（`role_policy`）
5. 能力码在 `scopes` 内（设了 `scopes` 且动作带能力码时）（`scope_policy`）
6. 指纹 CAS（`cas_fingerprint`）
7. 依赖手写清单的动作带 `registry_sha256`（`registry_cas`）
8. 需批准的动作有人批准且非自批（`human_approval`）
9. 生命周期允许写入（`lifecycle_state`）
10. 账本版本受支持（`ledger_version`）
11. 该能力码无他人租约（`lease_free`）
12. `revision` 一致（`revision`）
13. 场景预检未阻止（`preflight`）
<!-- /gen -->

### 角色

<!-- gen:gateway-roles -->
| 角色 | 可做 |
| --- | --- |
| `reader` | `status`、`verify` |
| `writer` | `decide`、`lesson-confirm`、`lesson-dismiss`、`claim`、`release`、`retire`、`restore`、`generate`、`code`、`bootstrap`、`discover`、`goal-create`、`goal-approve`、`goal-reject`、`goal-advance`、`goal-achieve`、`goal-deactivate`、`goal-pause`、`goal-resume`、`goal-propose`、`note-add`、`note-confirm`、`note-archive`、`status`、`verify` |
| `releaser` | `decide-release`、`freeze`、`unfreeze`、`archive`、`upgrade-plan`、`status`、`verify` |
<!-- /gen -->

权威定义是 `ROLE_POLICIES` 与 `ACTIONS`；`agent_gateway.py` 的 `check` 校验写入动作都在白名单。`ledger-write` 动作由网关调用既有纯函数落盘；`permit-only` 动作只签带指纹的许可，由底层工具自带 `--expect-fingerprint` 执行。

### 账本内 access

`access/1`：`revision`、`agents[]`（id、role、enabled、scopes、批准人）、`leases[]`、`audit[]`（append-only；只记 `--apply` 成功的写入、许可与注册；<!-- claim: tests/meta/test_doc_claims.py::DocumentedBehaviorTest.test_dry_run_leaves_no_audit -->dry-run 不落审计，<!-- claim: tests/meta/test_doc_claims.py::DocumentedBehaviorTest.test_denied_apply_leaves_no_audit -->被拒请求也不落审计）。并发靠三层：`fcntl` 文件锁（锁内重读并重判）、指纹 CAS、租约 + revision。

### 接入步骤

```bash
# 1) 项目先完成升级（建立 access，见 06）
# 2) 人批准注册；agent 不得自注册
python3 scripts/agent_gateway.py --target P register --agent ci-agent --role writer \
  --approved-by 张三 --scope METHOD.GOV. --apply
# 3) 取票据
python3 scripts/agent_gateway.py --target P status --json
# 4) 先 dry-run，allow 后再 --apply
python3 scripts/agent_gateway.py --target P request --agent ci-agent \
  --action claim --code METHOD.GOV.RESTATE.08 --expect-fingerprint "$FP" --json
```

编码动作用 `--action code`（另带 `--expect-registry-sha`）取得许可，改完后重跑测试与生成器。接入平台时应只把 `agent_gateway.py` 的 `status/request` 注册为写工具；`ledger_decide.py`、`ledger_lesson.py`、`lifecycle.py` 是人工逃生舱。`deny` 后不得换 id 或换动作重试。

### agent_notes 动作

| 动作 | 人批准 |
|---|---|
| `note-add`（一律 `proposed`） | 否 |
| `note-confirm` | 要；批准人不得是执行 agent、作者或任何已登记 agent |
| `note-archive`（`proposed`） | 否 |
| `note-archive`（`confirmed`） | 要 |

经验确认走 `lesson-confirm`（须人批准），同样写入 `agent_notes`。`proposed` 超过 30 天生成器只告警。字段见 [02](02-账本与本体格式.md)。

## 五、受控目标

账本 `goals`（`goals/1`）：`goal_id`、描述、机读判据、`max_loops`／`current_loop`、状态（`active`／`paused`／`achieved`／`deactivated`）、授权人与批准人、`direction_lock`（描述与判据的摘要）、提议与审计。

- **方向锁**：执行侧擅改描述或判据会被不变量 `goal_loop_valid` 抓到；调整只能 `goal-propose`，人 `goal-approve` 后重算。
- **预算**：`goal-advance` 超过 `max_loops` 会被拒；`goal_loop.py` 在预算用尽仍未达成时给出 `goal-deactivate`，连续 `stall_limit`（默认 2）轮无进展时给出 `goal-pause`。
<!-- gen:goal-metrics -->
- 判据 `metric`：`cap_level`、`queue_empty`、`invariant_all`、`method_version`、`level_progress`；未知值判 false。
<!-- /gen -->
- `goal_loop.py` 只读预演，只输出轨迹与**待批准的网关命令**，自己不落盘。

```bash
python3 scripts/goal_loop.py --target P --goal-id G-001 --json
```

## 六、运行时风险

风险信号只影响任务队列排序，见 [03 第六节](03-证据与可信.md)。

## 七、边界

- 网关是策略执行点，**不是 OS 沙箱**：拿到 shell 与项目目录的 agent 仍可直调底层脚本；强隔离需要容器或只读挂载。
- 不自动合并 `registry.json`，只做摘要漂移检测。
- `fcntl` 是 POSIX；Windows 降级并告警；不做跨主机锁。
- 不替人决定优先级，不持有外部凭据。
