# julia-dev-squad 治理升级 Runbook（2.29.0 → 2.30.0）

> 状态：**已按 iczrac 批准执行完成**（2026-12-01）；§二～§六为批准要求与可复跑命令，§七为实际执行记录。本文件不改账本、不改权威源。
> 日期：2026-12-01　|　方法论仓：`ledger-driven-dev`（v2.30.0）　|　目标仓：`julia-dev-squad`（升级前 v2.29.0，现 v2.30.0）

---

## 一、现状（只读实测）

| 项 | 值 | 来源 |
|---|---|---|
| 版本 | `from_method=2.29.0` → `to_method=2.30.0` | `upgrade.py --target ../julia-dev-squad plan --json` |
| 是否需升级 | `noop=false`；`approval_required=true`；`risk=medium`；`blocks=[]` | 同上 |
| 迁移步骤 | M3-tool-sync、M4-method-version、M5-method-assets、M6-board-skeleton、M7-asset-install | 同上 |
| 工具副本 | 7 个中 6 个 in-sync，`governance/verify_ledger.py` drifted（1465 行 vs 权威 1501 行，缺 L-6 两条判据） | 同上 + `diff` |
| 看板骨架 | `match=false`，原因「CSS / DOM / JS 骨架与权威模板不同」 | `board_contract.py --target ../julia-dev-squad check --json` |
| 安装资产 | 33 份中 12 份 drifted，0 missing | `upgrade plan` / `asset_bundle.py verify --target ../julia-dev-squad --json` |
| 本体绑定 | `binding: ontology_digest 与权威源本体投影不一致` | `ontology.py check --target ../julia-dev-squad` |
| 账本不变量 | 28 pass + 4 na + 0 fail（4 na 均有声明口径） | `verify_ledger.py --root ../julia-dev-squad --strict` |
| 升级前 verify | 6 项 warn：method_version / tool_hashes / method_assets / board_skeleton / installed_assets / ontology_binding | `upgrade.py --target ../julia-dev-squad verify --json` |
| 工作树 | 两仓均干净；julia `ahead 3`（未 push），ledger `ahead 7`（未 push） | `git status -sb` |

注意：`rebuild_all --target julia-dev-squad --check` 会 exit 1（S0 前置写死 `scripts/run_tests.py`，julia 实际用 `governance/run_tests.py`）。这是跨仓入口口径差异，**不要用它判断 julia 升级是否成功**；julia 自身 `scripts/check.sh` 才是权威门禁。

---

## 二、批准要求（执行前必须明确）

1. **升级本身必须由人批准**。`upgrade.py apply` 在没有 `--approved-by` 时直接拒绝；AI 不得自批。批准人姓名会被写进 julia 账本 `governance_meta.upgrade_log[].approved_by`，成为审计事实。
2. **`--approved-by <批准人>` 一次授权覆盖 5 个迁移**，包括两个 `requires_approval=true` 的步骤：
   - `M6-board-skeleton`：用权威模板重建 julia 看板 CSS/DOM/JS 骨架（数据段保留当前账本）。
   - `M7-asset-install`：把 9 个专家 + 24 个技能装成项目级只读副本，其中 12 份会被覆盖；项目内手改副本会被判漂移。
3. **另有 3 个写操作需要同一批准人**：
   - 升级前基线观察包：`ledger_feedback.py export ... --apply --approved-by <批准人>`
   - 证据回归后同步工作项：`work_panel.py sync-tests --apply --approved-by <批准人>`
   - 升级后观察包：`ledger_feedback.py export ... --apply --approved-by <批准人>`
4. **批准范围要说清**：本次只授权「2.29.0 → 2.30.0 的治理骨架升级 + 重新取证 + 复验 + 两仓各自提交」，不含 push、不含 A6 基线裁决、不含证据契约变更。
5. **回滚同样需要人批准**：`upgrade.py rollback --backup-id <id> --approved-by <批准人>`。apply 输出会给 backup id；回滚前先确认快照路径。
6. **证据会先降级再恢复**：M3 改工具源码 → `evidence_binding` 失效 → `verified` 静默回落 `declared`；必须按 §四 重跑 `run_tests.py` 与生成器重新取证，不能拿升级前的旧报告宣称 verified。

---

## 三、执行前只读预演（现在可跑，不写盘）

以下命令全部从 `ledger-driven-dev/` 目录执行：

```bash
cd /Volumes/LQVault/RacAIWorkingRoom/CapabilityForge/ledger-driven-dev
P=../julia-dev-squad

# 1. 升级计划（只读）
python3 scripts/upgrade.py --target "$P" plan --json | tee /tmp/julia-upgrade-plan.json

# 2. 升级后复验当前状态（应为 6 项 warn）
python3 scripts/upgrade.py --target "$P" verify --json

# 3. 确认工作树干净、无未提交改动污染
git -C "$P" status -sb
git status -sb
```

判读条件：`blocks=[]`、`noop=false`、`approval_required=true`；若有 blocks，先解阻，不得强行 apply。

---

## 四、执行与复跑命令（需人批准后逐条运行）

### 4.1 升级前基线（可选但建议）

```bash
cd /Volumes/LQVault/RacAIWorkingRoom/CapabilityForge/ledger-driven-dev
P=../julia-dev-squad
APPROVER='<批准人>'

python3 scripts/ledger_feedback.py export --target "$P" \
  --out "$P/feedback/baseline.jsonl" --phase baseline \
  --apply --approved-by "$APPROVER" --json
```

### 4.2 应用升级（唯一写治理骨架的动作）

```bash
python3 scripts/upgrade.py --target "$P" apply \
  --approved-by "$APPROVER" --json | tee /tmp/julia-upgrade-apply.json
```

从输出里记下 `backup` id，例如 `20261201T....Z-........`。预期 `noop=false`、`migrations` 含 M3/M4/M5/M6/M7、`to=2.30.0`。

### 4.3 重新取证（M3 后必须做）

```bash
# a. 用 julia 自己的产证脚本重跑测试报告
(cd "$P" && python3 governance/run_tests.py --dir tests --top . \
  --out governance/test_report.json --label project)

# b. 从真实报告生成 L4 测试记录并同步 registry
python3 scripts/gen_test_records.py --root "$P" --update-registry

# c. 把报告投影回工作项
python3 scripts/work_panel.py --target "$P" sync-tests \
  --apply --approved-by "$APPROVER" --json

# d. 严格证据模式重算能力模型
(cd "$P" && python3 governance/build_capability_model.py --root . \
  --test-report governance/test_report.json --strict-evidence)
```

### 4.4 升级后复验（逐条应全绿或明确 n/a）

```bash
# 账本不变量（julia 权威入口）
(cd "$P" && python3 governance/verify_ledger.py --root . --strict)

# 升级七轴复验：6 项 warn 应消失
python3 scripts/upgrade.py --target "$P" verify --json

# 看板骨架 / 规模预算 / 资产 / 场景 / 布局 / 网关 / 路由 / 工作台
python3 scripts/board_contract.py --target "$P" check --json
python3 scripts/scale_budget.py --target "$P" --json --check
python3 scripts/method_assets.py --check
python3 scripts/scenario_guard.py --target "$P" --strict
python3 scripts/file_layout.py --diff --target "$P" --strict
python3 scripts/agent_gateway.py --target "$P" status --json
python3 scripts/route_expert.py --target "$P" --intent 校验账本 --json
python3 scripts/route_expert.py --target "$P" --check-assets --json
python3 scripts/asset_bundle.py --check
python3 scripts/asset_bundle.py verify --target "$P" --json
python3 scripts/work_panel.py --target "$P" check --json
python3 scripts/work_panel.py --target "$P" nodes --json
python3 scripts/test_modules.py --check
python3 scripts/ontology.py check --target "$P"

# julia 自身全量门禁（最终判据）
(cd "$P" && bash scripts/check.sh)
```

### 4.5 派生视图与观察包

```bash
# 系统看板是父目录的生成物，julia 账本变化后需重生成
cd /Volumes/LQVault/RacAIWorkingRoom/CapabilityForge
python3 ledger-driven-dev/scripts/build_system_board.py --system-root . \
  build --apply --approved-by "$APPROVER"
python3 ledger-driven-dev/scripts/build_system_board.py --system-root . check

# 升级后观察包
cd ledger-driven-dev
python3 scripts/ledger_feedback.py export --target "$P" \
  --out "$P/feedback/observations.jsonl" --phase after-upgrade \
  --apply --approved-by "$APPROVER" --json
```

### 4.6 回滚（仅在复验失败且人批准时）

```bash
python3 scripts/upgrade.py --target "$P" rollback \
  --backup-id '<apply输出的backup id>' --approved-by "$APPROVER" --json
python3 scripts/upgrade.py --target "$P" verify --json
```

---

## 五、完成判据

| 判据 | 期望 |
|---|---|
| `upgrade.py verify --json` | 6 项 warn 全部转 pass/不适用；无 fail |
| `board_contract.py --target P check --json` | `match=true` |
| `asset_bundle.py verify --target P --json` | 无 drift / missing |
| `ontology.py check --target P` | binding 通过 |
| `verify_ledger.py --root P --strict` | 0 fail；若仍有 na，必须逐条有声明口径 |
| `bash P/scripts/check.sh` | 全绿 |
| `build_system_board.py ... check` | `match=true` |
| 两仓 `git status` | 干净；变更各自提交，不混仓 |

不把 `rebuild_all --target julia-dev-squad --check` 的 exit 1 当失败，也不在本次顺手改它——那是另一条跨仓入口问题，已记在 `EXISTING-ISSUES-AUDIT-2026-12-01.md` §二.3。

---

## 六、提交边界与风险

- 提交分两仓：julia 提交升级写集与重取证产物；ledger 提交本报告/必要的生成物。两仓均**不 push**（当前分别 ahead 3 / ahead 7）。
- `upgrade apply` 会创建审计备份（`.ledger-upgrade/backups/<id>/`），回滚前不要清理。
- M6 会覆盖 julia 看板骨架、M7 会覆盖 12 份专家/技能副本；若项目内有自定义，必须先人工确认，因为升级按「项目内不得自定义」纪律处理。
- 本次不处理：证据契约变更、A6 建模基线裁决、doc_lifecycle 的 215 条 shadow 债、6 份派生文档漂移。

---

## 七、执行记录（2026-12-01，已按上述批准完成）

- 批准人：`iczrac`；`upgrade apply` 输出 `backup=20261201T153203Z-1b233059`，`from=2.29.0` → `to=2.30.0`，5 个迁移全部执行（M3/M4/M5/M6/M7）。
- 升级前观察包：`julia-dev-squad/feedback/baseline.jsonl`，45 条，method_version 2.29.0。
- 重新取证：`governance/run_tests.py` 55/55 passed；生成 31 份 L4 测试记录；`work_panel sync-tests` 因 julia 声明 test_results opt-out 而 noop；`build_capability_model --strict-evidence` 重算后 31 个 verified、覆盖率 100%。
- 注意：新生成的测试记录必须先 `git add` 入 git index，`verify_ledger` 的「测试记录未入库」判据才通过；按正规顺序暂存后 0 fail。
- `upgrade verify --json`：`pass=12 / warn=0 / block=0 / na=0`；`board_contract check match=true`；`asset_bundle verify` 0 errors；`ontology.py check` 通过。
- `verify_ledger --strict`：29 pass + 5 na + 0 fail。5 项 na＝L-6 两条（无候选，新判据启用后的正常 na）＋`test_results_binding_valid`／`analytics_test_results_detail_valid`（已声明 opt-out）＋`goal_loop_valid`（旧账本未启用目标编排）。
- `bash julia-dev-squad/scripts/check.sh` 全绿；系统看板重生成后 `match=true`，控制塔偏离度由 2 降为 1（`na_over_budget=1` 仍在，来源为上述 5 项 na 超过预算 2；`stale_derived` 已归零）。
- 升级后观察包：`julia-dev-squad/feedback/observations.jsonl`，45 条，method_version 2.30.0。
- julia 仓提交：`afe4fdc` — `chore(governance): 批准升级至方法版本 2.30.0 并重取证据`（38 文件，本地 ahead 4，未 push）。
- 仍未处理：`rebuild_all --target julia-dev-squad --check` 的 S0 前置路径差异（见既有问题盘点），以及 §六 列出的边界项。
