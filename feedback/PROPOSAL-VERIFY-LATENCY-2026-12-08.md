# 验证耗时优化提案（2026-12-08）

> 来源：2026-12-01 ～ 12-08 工作日志逐条时间账复核（`.workbuddy/memory/2026-12-*.md`）。
> 载体：ledger 方法仓 `feedback/` 提案报告；三项均改方法仓，不触碰任何被治理目标项目。
> 格式：沿用本仓处方报告体例，并借用 julia 受控进化回路的三项严谨性——delta 标签、`Requirement`＋`Scenario`、检查必须真实存在。
> 顺序：提案 A（零权威源成本，已完成）→ 提案 B（价值前提已证伪，暂缓）→ 提案 C（收益明确，待执行）。
> 状态：**草稿**；A 已落地（本地运维层）；B/C 未执行、未升版、未改任何权威源。
> 修订（2026-12-08）：Ed 只读复核＋逐条读源码后修正四处——版本失效（2.37.0 已发→2.38.0）、709s 归因错误（S3 产证非重绑）、B 的 S0 只读契约冲突、C 的 git add 顺序矛盾。本次修订只改文档，不执行 B/C。

## 时间账基线（实测）

| 项 | 实测 | 状态 |
|---|---|---|
| 验证双跑（S3 一遍＋check.sh 再一遍） | 34 分钟，30 分钟重复 | 已消除（12-02 方案 A） |
| check.sh | 19 分钟 → 86 秒（含 50 条抽样重跑） | 已优化 |
| rebuild_all 首轮 vs 次轮 | 709s（12-03 改 scripts 后 S3 产证重跑）；次轮 4.4s（无新变化） | **非浪费**：产证必要成本 |
| ontology_digest 重绑两遍 | 秒级（apply noop 只改一个字段）；正常发版 M5 会写入，罕见场景 | **收益证伪**：非 12 分钟 |
| 前台长命令 SIGTERM 白跑 | 10+ 分钟／次，两次 | 已消除（提案 A，本地包装） |
| 提交后发现派生漂移→补提交 | 每轮 1 次补提交 | **仍重复**（提案 C 针对） |

最大的一块（双跑）已解决；SIGTERM 白跑由提案 A 消除。**原提案把 709s 误归因为重绑两遍——那是 S3 产证重跑（1416 用例串行约 900s，见 `2026-12-02.md:17`），与重绑无关。** 因此提案 B 的真实收益是秒级，被暂缓；提案 C 收益明确。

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

## 提案 B：`rebuild_all` 重绑前置（**价值前提已证伪，暂缓**）

> **裁决（2026-12-08，人拍板「先修订提案，暂不执行」）**：原提案宣称"首轮 709s→次轮 4.4s，省 12 分钟"是**误归因**。709s 来自 12-03 改 `scripts/gen_cli_manifest.py` 那轮，是 **S3 产证重跑**（1416 用例串行约 900s，见 `2026-12-02.md:17`），次轮 4.4s 仅因无新变化；与 ontology 重绑无关。真正的"重绑两遍"（`2026-12-07.md:19`）里重绑只是 `upgrade apply` noop 分支改一个字段（秒级），且正常发版 M5 路径会写 `ontology_digest`，该场景罕见。**真实收益是秒级，不值得一次发版级改动。** 以下保留修订后文本供将来重启参考，本轮不执行。

- **观察**：`rebuild_all` 存在"首轮判红但完成本体摘要重绑、再跑即绿"的两遍现象——S1 的 `ledger_digest_match` 在重绑前判，重绑动作藏在 S2 `upgrade apply` 的 noop 副作用里。
- **证据指针**：`scripts/rebuild_all.py:882`（`ledger_digest_match`）、`:967-973`（`noop` 判据含 `ontology_rebind_needed`）、`:1906-1909`（S0→S1→S2 顺序）；`scripts/upgrade.py:546-564`（noop 重绑定分支）；`.workbuddy/memory/2026-12-07.md:19`。
- **原提案的技术错误（已剔除）**：
  - ① "把重绑塞进 S0" 破坏 S0 契约——S0 明标"只读预检、恒跑"（`rebuild_all.py:786,751`），`planned_writes` 恒为 `[]`。
  - ② "动 19 步与 acceptance L1 post_steps"是误判——post_steps 由 `upgrade.py` 的 `POST_UPGRADE` 常量经 AST 抽取（`acceptance.py:199-205`），与 `rebuild_all` 编排无关。
  - ③ "改 `stage_rebuild_all` 跳过判据（摘要算法）"失准——`check.sh:732` 注释讲的是 `run_tests.py` 摘要算法；该 stage 实为三态判据（needs_run／failed／无法评估），非摘要跳过判据。
- **目标（若将来重启）**：在不破坏 S0 只读契约的前提下，让重绑成为显式前置动作，而非 S2 apply 的隐藏副作用。
- **修改内容（delta，仅作重启参考，本轮不执行）**：
  - `ADDED scripts/upgrade.py` 新增显式 `rebind` 子命令（只做 `ontology_digest` 重绑定＋备份＋append-only 日志），供编排显式调用。
  - `ADDED scripts/rebuild_all.py` 在 S0 与 S1 之间新增独立写盘阶段（**不塞 S0**），检测 `ontology_rebind_needed` 时调用上述 rebind。
  - `MODIFIED scripts/rebuild_all.py §S2Upgrade`：`Previously: 重绑作为 apply 副作用发生` → `S2 只校验已完成状态，不再承担重绑副作用`。
  - Requirement：`MUST 重绑在 S1 判据之前显式完成，S0 只读契约不变`。
  - Scenario 1：`WHEN ontology_rebind_needed=true THEN 一次 rebuild_all 后 --check needs_run=0、failed=0`。
  - Scenario 2：`WHEN S2 plan.noop=true 且无重绑需求 THEN S2 skipped，不产生写盘`。
  - 检查：`bash scripts/check.sh 的 stage_rebuild_all＋stage_preconditions；python3 scripts/acceptance.py --check`（均真实存在）；负面闭环用合成夹具注入 `ontology_rebind_needed=true`，不依赖仓库现状。
  - 送达角色档：不适用（非 julia 能力文件）。
- **回滚方式**：若将来执行，`git revert` 该升级 commit（连同产证同一 commit）。
- **影响评估**：改 `scripts/*` 属非 installable 组（`assets_need_m5` 只比 installable_digest，`upgrade.py:312-321`），不触发下游重批；但改权威源仍是**发版级**，需重采 baseline 并走 `upgrade.py apply --approved-by <人>`。不碰 ledger 契约。SOP 堆叠风险：中——新增子命令会进 `cli_manifest` 派生层，需重生成清单。
- **建议版本（若重启）**：**2.38.0**（2.37.0 已发，tag 与 HEAD `f48ffe3`）。版本宣告点需补齐：`scripts/upgrade.py:106`、`governance/DECISION_LEDGER.json:59978`、`governance/test_report.json:4`、`CHANGELOG.md:5`，另 Ed 指出漏列 `spec_check.json:4`、`cli_manifest.json`、`RELEASE_CHECKLIST.md:699-706`、`tests/core/test_v237_release.py:1`。

---

## 提案 C：原子收尾脚本（与 B 合并一次升级）

- **观察**：多次出现"提交后又发现 3 份 `docs/generated/*` 漂移，补提交`——根因是 feedback 文档在重算期间被改动，派生物与事实源不同代。正确顺序 `rebuild_all 全链 → rebuild_docs → 看板 → git add` 已在项目记忆里，但未固化。
- **证据指针**：`.workbuddy/memory/2026-12-02.md:9`（`ba6de5d` → 补提交 `34fd5ec`）、`:13`（两条派生链各自归零）；项目 `MEMORY.md`：派生链各自归零纪律。
- **目标**：`scripts/` 下新增原子收尾入口（或并入既有 ledger dispatcher 的 `finalize` 子命令）。
- **修改内容（delta）**：
  - `ADDED scripts/finalize.sh`（独立 shell；**不采用 `ledger finalize` 子命令**——分发层只认 manifest 登录的命令，新增子命令会触发 `cli_manifest` 重生成）：固定顺序执行 `python3 scripts/rebuild_all.py --target . --approved-by <人> → python3 scripts/rebuild_docs.py --with-blueprint --force → python3 scripts/build_system_board.py build --apply --approved-by <人> → python3 scripts/rebuild_docs.py --check → python3 scripts/rebuild_all.py --check → git add -A`；任一步非 0 即中止，且**不执行 git add**。
  - Requirement：`MUST 提交前的派生归零与暂存走单一原子入口，双派生链 --check 全绿后才 git add`。
  - Scenario：`WHEN 权威源改动完成准备提交 THEN 一次 finalize 后双派生链 --check 归零、工作树无未暂存生成物`。
  - 检查：`检查：bash scripts/check.sh 的 stage_doc_lifecycle＋stage_rebuild_all；python3 scripts/rebuild_docs.py --check；python3 scripts/rebuild_all.py --check`（命令与 stage 均已核实存在）。
  - 送达角色档：不适用（非 julia 能力文件）。
- **修订说明**：原提案把 `git add -A` 排在两条 `--check` **之前**，与其自身"任一步非 0 即不 git add"的约束自相矛盾（check 失败时文件已暂存）。本次把两条 `--check` 移到 `git add -A` 之前，全绿才暂存。
- **回滚方式**：`git revert` 该升级 commit；新增脚本随 commit 一并回退。
- **影响评估**：若做成新 CLI 子命令会触发 `cli_manifest.json` 与 `CLI_GUIDE` 重生成（方法仓自身派生层，非目标项目必需文件）；若做成独立 shell 脚本则不触发。倾向后者以降成本。不碰 ledger 契约。SOP 堆叠风险：低——固化既有顺序，不新增判据。
- **建议版本**：2.38.0（2.37.0 已发；B 暂缓，C 若执行需单独发版）。Ed 指出版本宣告点还需补 `spec_check.json:4`、`cli_manifest.json`、`RELEASE_CHECKLIST.md:699-706`、`tests/core/test_v237_release.py:1`。

---

## 明确不纳入

- **方案 3（抽样 N 从 50 降到 20–30）**：属门禁口径变更，省 15–20 秒但削弱"报告永远正确"防线。不纳入本批；如要动须单独拍板。
- **自动 push**：不可逆转外部操作，按协作纪律必须人授权，不自动化。
- **julia 侧同步改动**：三项均为 ledger 方法仓内部流程，不涉及 julia 能力文件，不进 julia 进化回路。

## 提交前须确认（起草阶段未做，执行阶段补）

1. ~~Ed 只读复核三份提案~~ **已完成（2026-12-08）**：A 属运维无异议；B/C 判「需修改」——四处错误已在本文件修订（版本失效、709s 误归因、S0 只读契约、C 的 git add 顺序），并剔除 B 的「19 步／post_steps」误判。
2. 人拍板（2026-12-08）：**提案 B 先修订、暂不执行**；提案 C 收益明确、待执行；发版授权范围＝本地提交＋打 tag，不 push。
3. 提案 C 执行时：`upgrade plan --json` 实测是否触发 `installable_digest`（改 `scripts/` 预期不触发）；按 `ledger_feedback export/triage` 正规通道录入观察 id，不手改 observations.jsonl。
4. 若将来重启提案 B：`upgrade.py` 新增 rebind 子命令会进 `cli_manifest` 派生层，须重生成清单；版本 2.38.0 的 8 个宣告点逐一同步，缺一判红。
