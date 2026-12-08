# 验证耗时优化提案（2026-12-08）

> 来源：2026-12-01 ～ 12-08 工作日志逐条时间账复核（`.workbuddy/memory/2026-12-*.md`）。
> 载体：ledger 方法仓 `feedback/` 提案报告；三项均改方法仓，不触碰任何被治理目标项目。
> 格式：沿用本仓处方报告体例，并借用 julia 受控进化回路的三项严谨性——delta 标签、`Requirement`＋`Scenario`、检查必须真实存在。
> 顺序：提案 A（零权威源成本，先止血）→ 提案 B（最大剩余项）→ 提案 C（与 B 合并一次升级）。
> 状态：**草稿，未执行、未升版、未改任何权威源**；待逐项拍板。

## 时间账基线（实测）

| 项 | 实测 | 状态 |
|---|---|---|
| 验证双跑（S3 一遍＋check.sh 再一遍） | 34 分钟，30 分钟重复 | 已消除（12-02 方案 A） |
| check.sh | 19 分钟 → 86 秒（含 50 条抽样重跑） | 已优化 |
| rebuild_all 首轮（重绑两遍） | 709s；次轮 4.4s | **仍重复** |
| 前台长命令 SIGTERM 白跑 | 10+ 分钟／次，两次 | **仍重复** |
| 提交后发现派生漂移→补提交 | 每轮 1 次补提交 | **仍重复** |

最大的一块（双跑）已解决。以下三项针对剩余重复，都是流程顺序问题，不是算力问题。

---

## 提案 A：长命令后台执行固化（先做，零权威源成本）

- **观察**：`rebuild_all` 等长命令在前台执行两次被 SIGTERM（exit 143/137），每次 10+ 分钟产证作废，并留下 0 字节临时文件与中间态 ONTOLOGY 需手工重算。纪律"必须后台跑"只存在于工作日志，未固化到任何工具。
- **证据指针**：`.workbuddy/memory/2026-12-07.md:12`（SIGTERM 两次）、`:18`（abort 留中间态）；`scripts/rebuild_all.py` 的 10+ 分钟产证阶段；`~/.workbuddy/local-tools/reinstall-julia.sh:9`（反例：硬编码 `/Users/administrator/.workbuddy`，换机即失效，故本脚本必须路径无关）。
- **目标**：`~/.workbuddy/local-tools/` 下新增本地运维包装脚本（与既有 `reinstall-julia.sh` 同类，**不进任何 git 仓**，避免触发权威源升版链）。
- **修改内容（delta）**：
  - `ADDED ~/.workbuddy/local-tools/run-long.sh`：把任意长命令包成可后台启动的任务＋完成标记＋实时日志；固定用法为 `run-long.sh <命令…>`，由调用方以 background 方式启动，前台只回传任务 id，完成写标记文件；异常退出保留完整日志不清临时文件。
  - Requirement 1：`MUST` 对 `rebuild_all`、`upgrade.py apply`、全量 `check.sh` 等长命令，以 background 方式经本脚本启动，禁止直接前台调用。
  - Requirement 2：`MUST` 脚本内部所有路径经 `$HOME` 展开，不硬编码用户名或绝对路径；拷到另一台机子（用户名不同）即可运行，无需改脚本。
  - Scenario 1：`WHEN` 需跑全链产证 `THEN` 命令以 background 任务启动，会话不被前台超时 SIGTERM 中断，完成后从标记文件取 exit code。
  - Scenario 2：`WHEN` 脚本被拷到另一用户名的机子 `THEN` 日志与标记路径均由 `$HOME` 解析，启动、记日志、写标记三步均正常。
  - 检查：`人工（本地运维自检：run-long.sh --selftest 模拟正常退出、异常退出、路径无关各一次）`。**该脚本不在 check.sh 内，不宣称机械门禁。**
  - 送达角色档：不适用（非 julia 能力文件）。
- **回滚方式**：删除 `~/.workbuddy/local-tools/run-long.sh`，无仓库变更。
- **影响评估**：不碰 ledger 契约（不改 PASS 语义／证据格式／写入边界）；不改任何 installable 资产；不发版、不升版。SOP 堆叠风险：仅在本地运维层加一个包装，不进权威源，风险低。
- **建议版本**：不适用（非仓内文件）。

---

## 提案 B：`rebuild_all` 重绑前置（最大剩余项，发版级处方）

- **观察**：`rebuild_all` 首轮必然判红、但顺带完成本体摘要重绑，次轮才全绿——首轮 709s、次轮 4.4s。根因是重绑动作藏在 S2 `upgrade apply` 的"noop 重绑定"副作用里，而 S1 的 `ledger_digest_match` 判据在重绑之前就判。
- **证据指针**：`scripts/rebuild_all.py:968-973`（`noop` 判据已含 `ontology_rebind_needed`，但重绑仍由 S2 apply 执行）；`:985-993`（全量摘要与可安装摘要分开说的设计 R10）；`.workbuddy/memory/2026-12-03.md:148`（709s／4.4s）、`2026-12-07.md:19`（S1 依赖重绑、先跑一次再跑即绿）。
- **目标**：`scripts/rebuild_all.py` 的 S0 预检／S1／S2 阶段编排；连带 `scripts/check.sh` 的 `stage_rebuild_all` 跳过判据（`scripts/check.sh:732` 注释已警示摘要算法改动会失准）。
- **修改内容（delta）**：
  - `MODIFIED scripts/rebuild_all.py §S0Precheck`：`Previously: S0 只读预检，不写盘` → `S0 预检检测到 ontology_rebind_needed 时，显式执行一次本体摘要重绑定（带 --approved-by），使 S1 的 ledger_digest_match 在首轮即可成立`。
  - `MODIFIED scripts/rebuild_all.py §S2Upgrade`：`Previously: noop 判据含 ontology_rebind_needed 但重绑作为 apply 副作用发生` → `S2 不再承担重绑副作用；重绑统一由 S0 显式完成，S2 只校验已完成状态`。
  - `MODIFIED scripts/check.sh §stage_rebuild_all`：`Previously: 以摘要判定是否跳过全链` → `重绑前置后同步更新跳过判据，避免摘要算法变化导致入口失准`。
  - Requirement：`MUST 全链产证在首轮即达到完成态，不得依赖"先判红完成重绑、再跑一轮"的两遍语义`。
  - Scenario 1：`WHEN 账本本体摘要需重绑 THEN 一次 rebuild_all 执行后 --check needs_run=0、failed=0`。
  - Scenario 2：`WHEN S2 plan.noop=true 且无重绑需求 THEN S2 skipped，不产生写盘`。
  - 检查：`检查：bash scripts/check.sh 的 stage_rebuild_all＋stage_preconditions；python3 scripts/acceptance.py --check`（三者均真实存在）；负面闭环用合成夹具注入 `ontology_rebind_needed=true`，不依赖仓库现状。
  - 送达角色档：不适用（非 julia 能力文件）。
- **回滚方式**：`git revert` 本次升级 commit（连同产证同一 commit）。
- **影响评估**：改 `scripts/*` 属非 installable 组（不触发 installable_digest），但改 `rebuild_all` 摘要编排会动 19 步与 acceptance L1 post_steps 假设，属**发版级**，需重采 baseline 并走 `upgrade.py apply --approved-by iczrac`。不碰 ledger 契约的 PASS 语义／证据格式／写入边界（只改编排顺序，不改判据强度）。SOP 堆叠风险：低——合并两遍为一遍，是简化而非新增。
- **建议版本**：2.37.0（与 12-07 处方同版合并）。

---

## 提案 C：原子收尾脚本（与 B 合并一次升级）

- **观察**：多次出现"提交后又发现 3 份 `docs/generated/*` 漂移，补提交`——根因是 feedback 文档在重算期间被改动，派生物与事实源不同代。正确顺序 `rebuild_all 全链 → rebuild_docs → 看板 → git add` 已在项目记忆里，但未固化。
- **证据指针**：`.workbuddy/memory/2026-12-02.md:9`（`ba6de5d` → 补提交 `34fd5ec`）、`:13`（两条派生链各自归零）；项目 `MEMORY.md`：派生链各自归零纪律。
- **目标**：`scripts/` 下新增原子收尾入口（或并入既有 ledger dispatcher 的 `finalize` 子命令）。
- **修改内容（delta）**：
  - `ADDED scripts/finalize.sh`（或 `ledger finalize`）：固定顺序执行 `python3 scripts/rebuild_all.py --target . --approved-by <人> → python3 scripts/rebuild_docs.py --with-blueprint --force → python3 scripts/build_system_board.py build --apply --approved-by <人> → git add -A → python3 scripts/rebuild_docs.py --check ＋ python3 scripts/rebuild_all.py --check`；任一步非 0 即中止且不 git add。
  - Requirement：`MUST 提交前的派生归零与暂存走单一原子入口，不得手工拼接多步`。
  - Scenario：`WHEN 权威源改动完成准备提交 THEN 一次 finalize 后双派生链 --check 归零、工作树无未暂存生成物`。
  - 检查：`检查：bash scripts/check.sh 的 stage_doc_lifecycle＋stage_rebuild_all；python3 scripts/rebuild_docs.py --check；python3 scripts/rebuild_all.py --check`（命令与 stage 均已核实存在）。
  - 送达角色档：不适用（非 julia 能力文件）。
- **回滚方式**：`git revert` 该升级 commit；新增脚本随 commit 一并回退。
- **影响评估**：若做成新 CLI 子命令会触发 `cli_manifest.json` 与 `CLI_GUIDE` 重生成（方法仓自身派生层，非目标项目必需文件）；若做成独立 shell 脚本则不触发。倾向后者以降成本。不碰 ledger 契约。SOP 堆叠风险：低——固化既有顺序，不新增判据。
- **建议版本**：2.37.0（与 B 同批）。

---

## 明确不纳入

- **方案 3（抽样 N 从 50 降到 20–30）**：属门禁口径变更，省 15–20 秒但削弱"报告永远正确"防线。不纳入本批；如要动须单独拍板。
- **自动 push**：不可逆转外部操作，按协作纪律必须人授权，不自动化。
- **julia 侧同步改动**：三项均为 ledger 方法仓内部流程，不涉及 julia 能力文件，不进 julia 进化回路。

## 提交前须确认（起草阶段未做，执行阶段补）

1. 提案 B 的 `rebuild_all` 摘要编排改动是否触发 `installable_digest`（预期不触发，需 `upgrade plan --json` 实测）。
2. 三份提案的 `ledger_feedback export/triage` 观察 id——执行时按正规通道录入，不手改 observations.jsonl。
3. Ed 只读复核三份提案（本轮未做；提案 A 属运维、B/C 属发版级，复核重点为 B 的 19 步／acceptance 影响面）。
