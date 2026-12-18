# 文档规范

文档不是装饰。这套方法里，文档与代码、能力点、决策一一对应；写错位置或写错状态，账本就失去可追溯性。

## 一、编号与命名

| 类别 | 规则 | 示例 |
|---|---|---|
| 主题文档 | `docs/NN-中文标题.md`，按主题而非版本划分，NN 即阅读顺序 | `docs/03-证据与可信.md` |
| 归档文档 | `docs/archive/`，只读历史，首行指向现况主题文档 | `docs/archive/README.md` |
| 规划文档 | `<project>/docs/plans/<HINT>_PLAN.md` 或 `*_ROADMAP.md` | `DATA_PIPELINE_PLAN.md` |
| 测试记录 | `<project>/docs/test_records/<CAP_CODE>_TEST_RECORD.md`（由生成器派生，禁止手改） | `METHOD.GOV.FEEDBACK.01_TEST_RECORD.md` |
| 决策 | 只在账本 `entries`，id `D-NNN`，永不复用 | `D-003` |
| 经验 | 只在账本 `agent_notes`（`kind=lesson`），id `AN-NNN`（迁入的旧条目保留 `L-NNN`）；候选 `LC-XXXXXX` | `AN-001` |
| 能力编码 | `{项目}.{模块}.{能力域}.{NN}` | `DEMO.CORE.PRICE.02` |

**文件名里的 HINT 必须与 `registry.json` 中该能力的 `hints` 匹配**，否则生成器识别不到，能力不会升级。这是最容易被忽略的约定，已沉淀为示例经验 `L-001`。

**测试记录是例外**：它由 `scripts/gen_test_records.py` 从测试报告派生，文件名用能力码一一对应
（`<CAP_CODE>_TEST_RECORD.md`），走 registry `caps[].test_records` 声明优先，不靠 HINT 匹配；
存量项目里的 `<HINT>_TEST_RECORD.md` 属旧格式（无机器字段），按 na 处理。

## 二、主题文档的写法

1. **标题** —— `# NN · 主题`；
2. **为什么** —— 不写清动机，读者无法判断是否适用；
3. **机制** —— 可机读的字段、规则、流程，配最小示例；
4. **怎么用** —— 命令或步骤，可直接复制；
5. **边界 / 反模式** —— 明确「不保证什么」。

只描述现况：不写「某版本起」「为什么这次改」。历史一句话指向 `CHANGELOG`。同一件事只在一篇里讲，别处链接过去。禁止只有口号没有机制的文档。

## 三、更新触发点

| 触发 | 必须更新 |
|---|---|
| 改账本字段、registry 格式、词表、历史或经验层 | `02-账本与本体格式`、`scripts/file_layout.py`（账本内字段）、`CHANGELOG` |
| 改判级、证据绑定、不变量、风险判据 | `03-证据与可信`、负向测试、`CHANGELOG` |
| 改角色 / 动作 / 技能 / 复述门 / 目标编排 | `04-agent接入与网关`、`agent_gateway.py`、`README` 文档地图 |
| 改看板视图 / 模板 / CSS / DOM / `PAGE_SIZE` / 规模阈值 | `05-视图与看板`、归一化本仓看板、`board_contract.py` 骨架摘要、`scale_budget.py` |
| 改工具副本、迁移、版本契约、产物路径 | `06-升级与安装`、`upgrade.py`、`file_layout.py`（重新 `--emit-md`）、`CHANGELOG` |
| 改技能 / 主题文档 | `method_assets.py` 的 `--check` 与 `asset_bundle.py` 的 `--check`（摘要必变）；技能或 STANDARD 变化时目标项目需重新批准升级（M5 + M7） |
| 改测试模块归属 | `tests/MODULES.json`、`MODULE_ID`、重跑 `--emit-md` 提交 `TEST_MODULES.md` |
| 改场景定义 | 重新 `--emit-md` 渲染 `SCENARIO_MATRIX.md`，同步探针 |
| 文档生命周期升硬门 | `skills/ledger-verify`、`skills/doc-lifecycle`、`03-证据与可信`、`RELEASE_CHECKLIST`；唯一条件：连续 10 次 CI 中 orphan / uncovered / obligation_missing / stale_unknown / suspect / stale / 信任告警 / 派生漂移 全为 0，任一指标不得为 n/a，且人工书面批准 |
| 任何发布 | `CHANGELOG`、`RELEASE_CHECKLIST` |

代码变了文档没变，视为改动未完成。`scripts/check.sh` 的内链检查只保证链接有效，不保证内容同步。

## 四、词表：按实体分型的状态机

**「状态词全项目统一」是错的**。不同实体本来就该有不同的状态机；把它们压成一个
词表会丢掉语义。统一的是**形式**而不是**取值**：任何状态词必须写成
`<Type>.field`，裸 `status` / `level` / `severity` 视为同形异义
（`polyseme_violation`）。`scripts/ontology.py` 同时读本表与各脚本里的真实枚举，
`build` 比对两者，`diff` 把不一致输出成 `affected_axis=ontology` 的观察。

| 实体 | 字段 | 取值域 | 实现来源 |
|---|---|---|---|
| Agent | role | reader · releaser · writer | scripts/agent_gateway.py#ROLE_POLICIES |
| Capability | evidence_tier | declared · verified | templates/build_capability_model.py#EVIDENCE_TIER_SPEC |
| Capability | level | L0 · L1 · L2 · L3 · L4 · L5 | templates/build_capability_model.py#LEVELS |
| Check | status | fail · na · pass | templates/verify_ledger.py#三态语义 |
| Decision | status | decided · deferred · done · proposed · superseded | entries[].status |
| Event | kind | change · genesis · manual | templates/build_capability_model.py#HISTORY_SPEC |
| Lesson | status | archived · confirmed · proposed | templates/registry_codec.py#NOTE_STATUSES |
| LessonCandidate | status | dismissed · open | templates/build_capability_model.py#LESSONS_SPEC |
| Observation | affected_axis | access · board_skeleton · evidence · general · hygiene · installed_assets · ledger_version · lifecycle · method_assets · method_version · ontology · registry · scale · test_results · tool_hashes · work_items | scripts/ledger_feedback.py#AXES |
| Observation | disposition | invariant · migration · regression · scenario · wontfix | scripts/ledger_feedback.py#DISPOSITIONS |
| Observation | severity | high · low · med | scripts/ledger_feedback.py#make_obs |
| Observation | status | closed · open | feedback/observations.jsonl |
| Scenario | status | by-design · covered · gap · partial | scripts/scenario_matrix.py#STATUSES |
| TestReport | source_adapter | auto · jest · junit · ledger | scripts/work_panel.py#ADAPTERS |
| TestResult | case_status | error · fail · pass · skip | scripts/work_panel.py#CASE_STATUSES |
| WorkItem | kind | issue · todo | scripts/work_panel.py#KINDS |
| WorkItem | severity | high · low · med | scripts/work_panel.py#SEVERITIES |
| WorkItem | status | blocked · doing · done · open | scripts/work_panel.py#STATUSES |

四条序数尺度互不换算，也不得互相替代：`level`（能力成熟度，完成度恒等于
`level / 5`）、`evidence_tier`（证据层级）、`severity`（风险严重度）、
`confidence`（断言置信度，必须可回溯到 `evidence_binding`）。

新增状态词的正确流程：先改实现里的枚举 → 同步改本表 → 跑下面的命令 → 再跑 `check` 子命令。

```bash
python3 scripts/ontology.py build --apply --approved-by <人>
```

只改代码不改本表会被判 `undeclared_value`；只改本表不改代码会被判
`undeclared_entity`。

## 五、路径约定

- 账本中所有路径相对**仓库根**，不用绝对路径、不用 `../` 拼接；
- 看板点击时统一拼接 `../../ + path`（看板位于 `governance/`）；
- 路径必须真实存在，`verify_ledger.py` 会逐条检查；不写空链占位。
- **证据报告**：`governance/test_report.json` 用相对路径（相对运行 cwd），不写机器绝对路径；schema 固定 `ledger-test-report/1`。

## 六、生成文档目录（双作用域）

`docs/generated/` 在两个作用域下都有，但**内容不同，不能混列**——这是「区分」的关键：

| 作用域 | 目录 | 生成物 | 生产者 | 是否入方法资产摘要 |
|---|---|---|---|---|
| 目标项目 | `<project>/docs/generated/` | `PROJECT_BRIEF.md` / `MODULE_MAP.md` / `CAPABILITY_INDEX.md` / `PROJECT_STATE.md` / `GRAPH_DIFF.md` | `rebuild_docs.py` / `compare_graphs.py` | 否（项目派生层） |
| 方法论仓库自身 | `ledger-driven-dev/verification/generated/` | `SCENARIO_MATRIX.md` / `FILE_LAYOUT.md` / `TEST_MODULES.md` / `ONTOLOGY.md` / `ONTOLOGY.json` | `scenario_matrix.py` / `file_layout.py` / `test_modules.py` / `ontology.py` | 否（派生不纳入） |

两类都**不是人工文档**：不要长期手改，改事实源后重跑；需要保留人工补充时用不同文件名。
生成文档必须无机器绝对路径、可逐字节复现，并默认跳过既有文件（`--force` 才覆盖）。
权威的全量目录清单在 [`generated/FILE_LAYOUT.md`](../verification/generated/FILE_LAYOUT.md)，由 `scripts/file_layout.py` 的 `--emit-md` 渲染，
不要在本节手抄第二份清单。

## 七、反模式

- **散落报告**：把决策写进新的 Markdown 而不是账本 —— 账本随即失去唯一性；
- **手写完成度**：看起来美观，实际摧毁可复算性，校验器会抓；
- **手写 verified**：把能力 `evidence_tier` 手改为 `verified` 而无测试报告依据 —— `verified_tier_traceable` 会抓；
- **空链占位**：先写个"待补文档"路径 —— 路径检查失败，且给人虚假完整感；
- **改写历史**：删掉降级事件 —— 历史链断裂，校验器会抓；
- **无行动的经验**：只写"要重视" —— 无法进入任务卡，等于没写；
- **口径分裂**：CI 用一套命令、本地用另一套 —— 必然出现"本地过了 CI 挂了"。
- **治理目录里另起报告**：在 `governance/` 新建自制状态文档 —— 第二事实源，布局 `--diff` 会报越界。
- **把账本内字段当文件找**：`lifecycle.log` / `capability_model` / `governance_meta` / `access` 是 JSON 字段，补建同名文件会分裂状态。
- **把权限写成文档就算完成**：角色说明只是散文，必须同时有 `agent_gateway.py` 的执行点；没有默认拒绝，散文不是权限。
- **在项目里改 CSS 追平版面**：模板才是唯一版式事实源；项目内改样式只会制造第二套呈现规则，并被骨架摘要判为漂移。
- **项目变大就拆账本 / 删历史事件**：治理文件数本来就固定，体积靠预算与分批渲染管理；拆账本会破坏单一事实源。
- **升级只跑 apply 不跑 post_upgrade**：工具源码变了但证据过期，`verified` 会静默回落 `declared`。
