# 反向回流 triage 报告（2026-12-07）

> 输入：来自真实存量项目落地的 10 条方法层摩擦（A1–A3、B1–B7）。
> 通道：`ledger_feedback export --note --apply --approved-by iczrac --out feedback/observations.jsonl`（append-only）。
> 观察包：`project:ad392eeda51e`，脱敏（无项目名 / 绝对路径 / 邮箱 / 密钥），`source_ref` 只写 `project:<sha12>`。
> 纪律声明：**只改方法仓**；未改任何被治理的目标项目；未手改账本或观察包（triage 全部经 `ledger_feedback triage --apply`）。

## 闭环口径

| 指标 | 基线 | 本轮后 |
|---|---|---|
| 观察总数 | 13 | 34（+10 摩擦 +11 自动采集，既有 13 条逐字段保留） |
| feedback_closed | 5 | **15**（+10 全部四产物收敛） |
| check ok | true | true |
| acceptance --check | pass | **pass** |
| 回归先失败后通过 | — | **5 条红 → 6/6 绿** |

report 聚合（按轴 / 阶段 / 处置）：
- phases：`manual=10`（本轮 10 条）、`runtime=11`、`verify=9`、`upgrade=4`
- dispositions：`regression=5`、`migration=4`、`invariant=4`、`scenario=2`、`wontfix=2`、`untriaged=17`
- axes：`general=12`、`registry=5`、`evidence=5`、`method_version=5`、`test_results=3`、`access=2`、`board_skeleton=1`、`ontology=1`

## A 组：已修但缺回归保护（实测本仓**全部未修**）

> 任务描述称「已修」，但逐条核对权威源发现 A1/A2/A3 在本仓均未落地——正是「不能假设本轮修复已同步」的反例。
> A1/A2 可就地修（只动 `scripts/*`，不触碰 installable_digest / 19 步 / L5 锚点 / registry schema），本轮 TDD 真修；
> A3 权威源是 `templates/verify_ledger.py`（installable + 不变量语义），属发版级，本轮只收敛产物 + 处方。

| id | obs_id | disposition | artifact_ref | 红→绿证据 |
|---|---|---|---|---|
| A1 | OBS-f43766039691 | regression | `tests/core/test_feedback_friction_regression.py::DigestOrderInvariantTest` | `test_order_independent`、`test_import_report_binding_order_independent` 修复前 FAIL，修复后 OK |
| A2 | OBS-5ddaab261aee | regression | `tests/core/test_feedback_friction_regression.py::MultiDirAndEmptyReportTest` | `test_parse_multi_dir`、`test_multi_dir_discovers_both`、`test_empty_report_does_not_overwrite` 修复前 ERROR/FAIL，修复后 OK |
| A3 | OBS-72acc6268c39 | regression | `tests/core/test_lesson_invariants.py` | 本轮只收敛产物；发版级，见下一版处方 |

**红→绿可重放**：红日志 `test_order_independent` / `test_import_report_binding_order_independent` / `test_parse_multi_dir` / `test_multi_dir_discovers_both` / `test_empty_report_does_not_overwrite`（5 条 FAIL/ERROR，Ran 6），绿日志 `Ran 6 ... OK`。测试 id 见 `/tmp/friction-red-final.log`（红阶段留证）。

### A1 真修要点
`scripts/run_tests.py` 的 `digest_inputs` 与 `scripts/work_panel.py::_binding_from_dirs` 原来按 `--source-dir` 传入顺序拼接摘要 → 同一组目录换序产生两个 digest。改为：**按 path 的 parts 元组全局排序 + 重叠路径去重**。排序键刻意用 parts 元组而非字符串——与 `rebuild_all.test_files` 既有不变量同源（病理路径 `tests/a/` 与 `tests/a-b/` 上字符串排序会给出相反顺序）。三份副本逐字节一致：`scripts/`、`governance/`、`examples/demo-shop/governance/` 的 `run_tests.py`。

### A2 真修要点
新增单一契约函数 `parse_test_dirs()`（逗号分隔 / 去空白 / 保序去重），`run()` 接受目录列表，`main()` 对 **0 用例空报告 fail-closed**（return 3，不触碰 out，避免 monorepo 根误用 `--dir tests` 洗掉权威报告）。保留「有 fail/error 仍写盘」的既有口径——失败用例是验证器判红的事实源，不可静默丢弃。

## B 组：待修方法层问题（按优先级，全部 triage，真修属下一版）

| id | obs_id | disposition | artifact_ref | 本轮状态 |
|---|---|---|---|---|
| B1【高】 | OBS-cf58eb540041 | migration | `scripts/upgrade.py` | 处方（发版级） |
| B2【高】 | OBS-81d66f9a6d11 | migration | `scripts/gen_test_records.py` | 处方（发版级） |
| B3【高】 | OBS-db73827280df | scenario | `tests/core/test_test_record_evidence.py` | 处方（发版级） |
| B4【中】 | OBS-15789895ba82 | invariant | `scripts/work_panel.py` | 处方（发版级） |
| B5【中】 | OBS-a4e23b1c231c | invariant | `governance/build_capability_model.py` | 处方（发版级） |
| B6【中】 | OBS-2e861455ccc0 | scenario | `governance/verify_ledger.py` | 处方（发版级） |
| B7【中】 | OBS-fb9b40f9f515 | migration | `scripts/work_panel.py` | 处方（发版级，**含 baseline 重采**） |

发版级判据（架构裁决，逐条核实）：
- A3/B3/B6 权威源 `templates/verify_ledger.py`、B5 权威源 `templates/build_capability_model.py` ∈ `INSTALLABLE_GROUPS` → 改动触发 `installable_digest` + M5 下游重批；且改 34 条不变量语义 → 须重采 baseline。
- B1 受 `test_upgrade.py` 的 `len==19` 双断言、`acceptance.py` L1 `post_steps`、POST_UPGRADE 字面量断言、`DECISION_LEDGER` 已记录的 plan 四重保护。
- B4/B7 的 `default_source_dirs` 是 `acceptance.py:117` 的 `L5_ANCHORS[0]`，且被 `test_evidence_adapter.py` 契约钉死。
- B2 的 registry `test_records` 声明迁移涉及 schema 与人工批准的数据改写。

## 剩余 open 项与下一版处方（v2.37.0）

按依赖顺序：

1. **B5 + B7 前置**：在 `governance/` 与 `templates/build_capability_model.py` 同步引入 `resolve_test_report()` 单一路径解析；`--test-report` 缺报告 fail-closed（或明确默认值），`--check` 与 build 共用该函数。→ 走 M5 + 重采 baseline。
2. **B7 单一声明点**：`registry.evidence_source_dirs` 显式声明（进版本控制）> `--source-dir` 覆盖 > `default_source_dirs()` 兜底；声明目录不存在 fail-closed，禁止静默回退；无该字段的旧项目继续探测（兼容）。改 `default_source_dirs` 前先过 L5 锚点评审。
3. **B1 模板**：把 POST_UPGRADE step1 的 `--dir tests` 改为 monorepo 可用多目录（复用本轮 `parse_test_dirs`），空报告门禁纳入不变量；因 `len==19` 保护，必须同一步内替换字面量、不新增步骤。→ 走发版 + 重采 baseline。
4. **B2 声明迁移**：在 `upgrade.py` 增加 registry `test_records` 旧→新路径迁移步骤；`gen_test_records.py` 识别旧路径别名自动收敛；迁移需 `--approved-by`。
5. **A3/B3/B6 不变量语义**：`verify_ledger.py`（governance+templates 双份）分别加入 signature 同源键、NA 两种情形分流（"声明了测试但报告未覆盖"产出可 triage 观察）、untracked 记录显式提示入库；双份逐字节一致。→ 走 M5 + 重采 baseline。

### B7 baseline 重采与锚点处理方案（单独说明）

- **锚点**：`default_source_dirs` 是 `acceptance.py` 的 L5 锚点（`L5_ANCHORS`），`scripts/acceptance.py` 的 `evidence_adapter` 契约（H1 布局探测 / H2 classname 映射）直接引用其函数体关键字。改它必须：① 同步 `scripts/acceptance.py` 的锚点词表与契约文档；② 走 `upgrade.py apply --approved-by iczrac` 的 M5；③ 重跑 `acceptance.py --check` 确认 L1/literal 归零。
- **baseline 重采**：registry `evidence_source_dirs` 是新字段，registry 字节变化会传导到 `source_ref`（`project:<sha12>`）与观察包指纹。必须在改 registry **之前**导出 baseline（`ledger_feedback export --out feedback/baseline.jsonl --phase baseline`），改后复导到 `feedback/observations.jsonl`（append-only，按 `obs_id` 幂等合并，既有 triage 不丢），再 diff；`source_ref` 变化属预期，不可手改观察包掩盖。
- **顺序**：`PRE_UPGRADE baseline → schema 迁移(带批准) → M5 apply → 复导 after-upgrade → rebuild_all 全链 → check.sh 全绿`。任何一步跳过都会让「升级前摩擦」永久丢失。
