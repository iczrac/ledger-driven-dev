# FILE_LAYOUT · 引入方案后的文件布局

> 本文件由 `scripts/file_layout.py` 从布局定义渲染；请勿手改。
> schema `file-layout/1` · 条目 75 · 引入后新增 70 项 · 账本内字段 13 项。
> 看板路径模式 `governance/{board}`：由 `scripts/board_path.py` 按目标治理目录解析；表中展示中性占位符，实际文件名取自解析结果。

## 分层含义

| 层 | 含义 |
|---|---|
| 业务层 | 引入前就存在的代码 / 测试 / 文档，方法只规定命名约定，不搬迁、不改写 |
| 事实源层 | 唯一需要人维护或裁决的输入；所有结论都从这里复算 |
| 派生层 | 由脚本从事实源重算，禁止手改；改事实源后重跑即可 |
| 工具层 | 模板复制进目标项目的可执行副本，只读运行，升级靠同步模板 |
| 资产层 | 技能的只读部署副本，唯一权威源仍是方法论仓库 tag |
| 草稿层 | 存量接入时的临时候选，人工确认前不得成为事实源 |
| 运行时层 | 升级备份与写入互斥锁；不属于事实源、不参与结论复算、不进 governance/ |

## 目录与文件清单

「写入」列：manual 人写 / bootstrap 初始化写一次 / rewrite 全量重算 / write-if-absent 默认跳过 / append-only 只追加 / read-only 只读。

| 路径 | 层 | 来源 | 出现时机 | 谁写 | 写入 | 手改 | git | 含义 / 保护 |
|---|---|---|---|---|---|---|---|---|
| `src/` | 业务层 | 引入前可能已有 | 原有资产，不强制 | 开发者 | `manual` | 可 | 建议提交 git | 实现代码。registry 的 impls 必须指向这里真实存在的文件。　保护：registry.impls 路径校验。 |
| `tests/` | 业务层 | 引入前可能已有 | 原有资产，不强制 | 开发者 | `manual` | 可 | 建议提交 git | 单元测试。文件名与 unit_test 声明匹配，测试报告绑定其内容摘要。　保护：evidence_binding 源码摘要。　注：测试源码改动后 verified 会自动回落 declared，需重跑测试报告。 |
| `docs/` | 业务层 | 引入前可能已有 | 原有资产，不强制 | 开发者 | `manual` | 可 | 建议提交 git | 文档根目录；其下再分 plans（人工）/ test_records（由测试报告派生）/ generated（机器渲染）。　保护：doc_index 路径校验。 |
| `docs/plans/` | 业务层 | 引入前可能已有 | 原有资产，不强制 | 开发者 | `manual` | 可 | 建议提交 git | 规划文档 <HINT>_PLAN.md / *_ROADMAP.md，是 L1 契约证据之一。　保护：HINT 文件名匹配。　注：HINT 必须与 registry 的能力 hints 一致，否则生成器识别不到。 |
| `docs/footprints/` | 业务层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | 主理人 / 工程师 / QA | `manual` | 可 | 建议提交 git | 工作现场草稿：时间与会话 / 契约指针 / 现场状态 / 已完成 / 已做决策 / 开放问题 / 恢复点。　保护：文件名含日期与主题；描述的 HEAD 须与当前一致否则即视为过期。　注：足跡是草稿不是事实源。过期足跡（描述的 HEAD 已不是当前 HEAD）必须删除或改写，不得留着让人误以为还有活没干。可信事实进 ledger，长期知识进 OKF。 |
| `docs/test_records/` | 派生层 | 引入前可能已有 | 跑对应命令后才出现（不出现属正常） | gen_test_records.py | `rewrite` | 禁 | 建议提交 git | 测试记录 <CAP_CODE>_TEST_RECORD.md，是 L4 运行验证证据；由生成器从 governance/test_report.json 派生。　保护：registry test_records 声明 / source_sha256 对账 / 用例真实性 / 时间序。　注：禁止手改：重跑 scripts/gen_test_records.py 即可复算；文件名用能力码一一对应，不靠 hints 匹配（registry 声明优先）。存量项目里的手写旧记录缺机器字段，按 na 处理而非 fail。 |
| `domain/` | 事实源层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | 开发者 | `manual` | 可 | 建议提交 git | 业务领域事实源目录。未出现表示该项目尚未建领域模型。　保护：domain_check.py schema domain-model/1。　注：与 src/domain/ 的实现代码分开：这里是可校验的模型，不是 Python 包。 |
| `blueprints/` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | blueprint/views.py | `rewrite` | 禁 | 建议提交 git | 由领域模型与图纸切出的架构视图目录。没有领域模型时不出现。　保护：views --check 内容相等。　注：手改即漂移。重跑 blueprint.cli views 复算。 |
| `blueprints/views/` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | blueprint/views.py | `rewrite` | 禁 | 建议提交 git | C4 切片：context.json、container.json、component.json。　保护：views --check 内容相等。 |
| `blueprints/views/context.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | blueprint/views.py | `rewrite` | 禁 | 建议提交 git | 系统与领域实体的上下文视图。　保护：digest 与领域切片一致。 |
| `blueprints/views/container.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | blueprint/views.py | `rewrite` | 禁 | 建议提交 git | 模块容器视图。　保护：digest 与领域切片一致。 |
| `blueprints/views/component.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | blueprint/views.py | `rewrite` | 禁 | 建议提交 git | 实现领域实体的能力与组件视图。　保护：digest 与领域切片一致。 |
| `blueprints/rows/` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | blueprint/rows.py | `rewrite` | 禁 | 建议提交 git | 接口契约行与行为时序行。规则决策行仅在账本有规划态时出现。　保护：rows --check 内容相等；缺事实源不写空图。 |
| `blueprints/rows/interface.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | blueprint/rows.py | `rewrite` | 禁 | 建议提交 git | 接口契约行。　保护：digest 与 contracts/ 一致。 |
| `blueprints/rows/behavior.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | blueprint/rows.py | `rewrite` | 禁 | 建议提交 git | 行为时序行：状态机与关键序列。　保护：digest 与 behavior/ 一致。 |
| `contracts/` | 事实源层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | 开发者 | `manual` | 可 | 建议提交 git | 接口契约事实源。没有这个目录就不生成接口行。　保护：interface-contract/1 / 实体必须已在领域模型声明。　注：与 src/contracts 的实现代码分开。 |
| `behavior/` | 事实源层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | 开发者 | `manual` | 可 | 建议提交 git | 行为事实源：状态机与关键序列。没有这个目录就不生成行为行。　保护：state-machine/1 与 sequence/1 / 事件必须已在领域模型声明。 |
| `behavior/state_machines/` | 事实源层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | 开发者 | `manual` | 可 | 建议提交 git | 状态机 JSON。　保护：state-machine/1。 |
| `behavior/sequences/` | 事实源层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | 开发者 | `manual` | 可 | 建议提交 git | 关键序列 JSON。　保护：sequence/1。 |
| `domain/DOMAIN_MODEL.json` | 事实源层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | 开发者 | `manual` | 可 | 建议提交 git | 领域模型：实体、属性、关系、约束、规则、事件。schema 固定 domain-model/1。　保护：schema domain-model/1 / 引用必须落到已声明实体。　注：只读校验见 scripts/domain_check.py。不写入账本、不改变能力等级。 |
| `governance/` | 事实源层 | 引入方案后新增 | 治理骨架必需 | init_project.py | `bootstrap` | 禁 | 建议提交 git | 治理目录：事实源、派生报告与工具副本都收敛在此，不另建管理项目。　保护：scenario_guard 越界文件检查。　注：此目录出现清单外的自制报告 / 第二份账本会被 --diff 报为越界。 |
| `governance/registry.json` | 事实源层 | 引入方案后新增 | 治理骨架必需 | 人（唯一手写清单） | `manual` | 可 | 建议提交 git | 能力注册表：项目信息、模块清单、impls / hints / unit_test 声明。工程能力的手写清单；业务领域见 domain/DOMAIN_MODEL.json。　保护：registry_impls_exist / component_paths_exist。　注：新建为空清单；存量接入来自人工确认后的 registry.draft.json。多人同改仍需 git 合并。 |
| `governance/DECISION_LEDGER.json` | 事实源层 | 引入方案后新增 | 治理骨架必需 | 生成器 / 决策脚本 / 生命周期脚本 | `rewrite` | 禁 | 建议提交 git | 单一事实源：entries 决策、capability_model 派生结果、history、lessons、lifecycle 全在这里。　保护：35 条不变量 / --expect-fingerprint CAS / frozen 冻结 / 看板 EMBED 同步。　注：可以写 entries（经 ledger_decide.py），但 level / completion / history / EMBED 一律自动派生，禁止手改。 |
| `governance/<项目目录名>.html` | 派生层 | 引入方案后新增 | 治理骨架必需 | build_capability_model.py / lifecycle.py / upgrade.py / board_contract.py | `rewrite` | 禁 | 建议提交 git | 可视化看板；EMBED 与账本逐字节等价，CSS/DOM/JS 骨架与权威模板一致、按 PAGE_SIZE 分批渲染。　保护：board_embed_synced 不变量 + 去 EMBED 后的骨架 sha256（board_contract.py）。　注：lifecycle.py 改状态时同步 EMBED；禁止在项目里改样式，换版面要改模板并发版再由 upgrade 归一。 |
| `governance/vendor/` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | upgrade.py | `rewrite` | 禁 | 建议提交 git | 治理目录下的本地前端依赖目录；当前只放 D3，避免 CDN 与后端依赖。　保护：relative file:// path。　注：由 upgrade.py 创建；目录内文件必须逐项登记，禁止手工塞入第二套事实源。 |
| `governance/vendor/d3.v7.min.js` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | upgrade.py | `rewrite` | 禁 | 建议提交 git | 本地 D3 v7 运行时：供追溯树、趋势与热力图做离线交互，不访问 CDN、不引后端。　保护：upgrade.py TOOLING 摘要一致 / file:// 相对路径加载 / hasD3() 降级。　注：由方法仓下发；删除后看板自动回退原生 SVG / details 树，禁止在项目内改版本。 |
| `governance/LEGACY_DECISIONS.json` | 事实源层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | init_project.py / ledger_append_only.py freeze | `write-if-absent` | 禁 | 建议提交 git | 旧决策冻结名单：只有名单上的旧条目免除「目标等级／写入事件」要求，名单外没有来历的新条目判红。　保护：ledger_append_only.py（名单一经提交不得再变）/ verify decision_refs_valid。　注：init 时只含 D-001；已有账本用 ledger_append_only.py freeze 生成；提交后不得改动。 |
| `governance/runtime/` | 事实源层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | ledger_runtime.py | `append-only` | 禁 | 建议提交 git | L5 独立运行证据：<能力码>.json，记录真实运行的命令、时间、环境指纹、结果、输出摘要，并绑定实现版本摘要（source digest）。　保护：verified_tier_traceable（记录结构 / 不是测试运行 / 与模型记录的实现版本同代）。　注：只由 scripts/ledger_runtime.py record 追加；实现一变记录即过期，能力降回 L4。 |
| `governance/test_report.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | run_tests.py | `rewrite` | 禁 | 可提交（便于离线审计）或 CI 重跑 | 机器可读测试报告，schema ledger-test-report/1；是 verified 证据的唯一来源。　保护：evidence_binding 逐文件 sha256 / --strict-evidence。　注：报告绑定测试源码内容摘要；源码一改就判 stale，verified 回落 declared。 |
| `governance/TARGET_ARCHITECTURE.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | architect_from_docs.py | `write-if-absent` | 禁 | 可提交（便于离线审计）或 CI 重跑 | 从规范文档抽取的目标架构：目标 / 模块 / 能力编码 / 依赖 / target_level。　保护：置信度 warnings。　注：结构化抽取而非自然语言理解；差异只报告，不自动回写 registry。 |
| `governance/GIT_TRACE.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | trace_git.py | `write-if-absent` | 禁 | 可提交（便于离线审计）或 CI 重跑 | 提交 → 变更路径 → 模块 / 能力编码 / 决策 id / 历史事件序号的映射。　保护：只读 git log --name-only。　注：不信任 commit message，只认真实变更路径；force-push 重写历史无法本地证明。 |
| `governance/GRAPH_DIFF.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | compare_graphs.py | `write-if-absent` | 禁 | 可提交（便于离线审计）或 CI 重跑 | 规划图 vs 实际图的机器可读差异，附开发顺序、执行角色与前置条件。　保护：五态比对 + next_queue。 |
| `governance/CODE_INDEX.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | code_index.py | `write-if-absent` | 禁 | 可提交（便于离线审计）或 CI 重跑 | 能力编码 ↔ 文档 / 测试 / 实现代码 / 决策 / 历史事件 / git 提交的全链路索引。　保护：四段式编码一致性。　注：编码是跨 artifact 的唯一身份证，不要另起一套编号。 |
| `docs/generated/` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | rebuild_docs.py / compare_graphs.py | `write-if-absent` | 禁 | 建议提交 git | 机器渲染的规范化文档目录，与人工 docs/ 物理隔离，避免误改生成物。　保护：可逐字节复现 / 无绝对路径。　注：需要长期人工补充时请换文件名，不要手改这里的生成物。 |
| `docs/generated/PROJECT_BRIEF.md` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | rebuild_docs.py | `write-if-absent` | 禁 | 建议提交 git | 规范化项目简报：目标、范围、现状、状态词、边界。　保护：默认不覆盖。 |
| `docs/generated/MODULE_MAP.md` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | rebuild_docs.py | `write-if-absent` | 禁 | 建议提交 git | 模块地图：模块 → 目录 → 能力编码，回答「东西在哪」。　保护：默认不覆盖。 |
| `docs/generated/CAPABILITY_INDEX.md` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | rebuild_docs.py | `write-if-absent` | 禁 | 建议提交 git | 能力索引：编码 → 文档 / 测试 / 代码 / 决策 / 等级。　保护：默认不覆盖。 |
| `docs/generated/PROJECT_STATE.md` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | rebuild_docs.py | `write-if-absent` | 禁 | 建议提交 git | 账本与 docs.registry 的只读状态投影：能力等级/证据分层、待复核文档、队列与最近变更。　保护：可逐字节复现 / --check 只读比对。　注：派生文档禁止手改；从账本与登记重算。 |
| `docs/generated/ARCHITECTURE_MAP.html` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | rebuild_docs.py | `write-if-absent` | 禁 | 建议提交 git | 架构地图：系统 + 模块一屏看完，点模块卡片展开组件；由架构图纸引擎渲染。　保护：可逐字节复现 / --check 只读比对 / 无绝对路径。　注：与 blueprint.cli map 逐字节同源；图纸不接进派生链就会漂移，故并入 docs/generated/。 |
| `verification/generated/EVIDENCE_CHAIN.md` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | rebuild_docs.py | `write-if-absent` | 禁 | 建议提交 git | 证据链摘要：能力码 → 实现载体（声明 + 图纸扫描）→ 单测 → 测试记录 → 等级/证据分层。　保护：可逐字节复现 / --check 只读比对。　注：派生文档禁止手改；图纸只扫 .py 模块，非 Python 载体单列一节等人确认。 |
| `docs/generated/GRAPH_DIFF.md` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | compare_graphs.py | `write-if-absent` | 禁 | 建议提交 git | 规划图与实际图差异的人类可读报告与开发顺序。　保护：默认不覆盖。 |
| `governance/registry.draft.json` | 草稿层 | 引入方案后新增 | 仅存量接入路径出现 | discover_project.py / 人 | `write-if-absent` | 禁 | 可提交（便于离线审计）或 CI 重跑 | 存量项目盘点草稿，schema registry-draft/1。人工确认后才被 adopt 消费。　保护：只读发现 / 默认不覆盖 / 需人工精简。　注：草稿不是事实源；重复跑 discover 不会覆盖它。 |
| `governance/ADOPTION_REPORT.md` | 草稿层 | 引入方案后新增 | 仅存量接入路径出现 | discover_project.py | `write-if-absent` | 禁 | 可提交（便于离线审计）或 CI 重跑 | 人类可读的接入盘点报告：候选模块、能力点、置信度、风险与下一步。　保护：只读发现 / 截断与无测试告警。 |
| `governance/build_capability_model.py` | 工具层 | 引入方案后新增 | 治理骨架必需 | init_project.py（复制模板） | `bootstrap` | 禁 | 建议提交 git | 生成器副本：从 registry + 证据重算账本与看板。　保护：check.sh 模板/示例逐字节同步 / --no-generator 可跳过。　注：不要在目标项目里改这份副本；升级方法论后同步 templates/ 版本。 |
| `governance/goal_window.py` | 工具层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | init_project.py / upgrade.py（复制模板） | `bootstrap` | 禁 | 建议提交 git | 目标对齐窗口投影器副本：从 intent / 设计基线 / 账本 / CHANGELOG 派生只读数据段。　保护：check.sh 模板/示例逐字节同步 / upgrade.py TOOLING 摘要一致。　注：不要在目标项目里改；方法仓升级后由 upgrade.py 同步。 |
| `governance/verify_ledger.py` | 工具层 | 引入方案后新增 | 治理骨架必需 | init_project.py（复制模板） | `bootstrap` | 禁 | 建议提交 git | 校验器副本：回答「账本内部坏没坏」。　保护：35 条不变量 / 模板同步。　注：与 scenario_guard.py 分工：后者回答「现在能不能动它」，未复制进目标项目。 |
| `governance/registry_codec.py` | 工具层 | 引入方案后新增 | 治理骨架必需 | init_project.py（复制模板） | `bootstrap` | 禁 | 建议提交 git | registry schema/2 唯一编码与容器归一化契约，供生成器和校验器共同消费。　保护：唯一 code_namespace / cap_code / normalize_projects / iter_caps。　注：禁止在目标项目里改写；code 规则只在本方法的权威模板维护。 |
| `governance/run_tests.py` | 工具层 | 引入方案后新增 | 治理骨架必需 | init_project.py（复制 scripts/） | `bootstrap` | 禁 | 建议提交 git | 测试报告生成器副本，产出 governance/test_report.json。　保护：报告含源码绑定摘要。　注：工具副本之一：让项目脱离本仓库也能独立复算证据（v2.1.2 起共 5 个，v2.3.0 增至 6 个）。 |
| `governance/board_path.py` | 工具层 | 引入方案后新增 | 治理骨架必需 | init_project.py（复制模板） | `bootstrap` | 禁 | 建议提交 git | 看板路径解析层副本：规范名与迁移兼容读的唯一来源，杜绝 index.html 硬编码串味。　保护：逐字节模板同步 / 以治理目录完整路径为键。　注：禁止在目标项目里改写；改名策略由方法仓统一切换并随工具副本下发。 |
| `governance/binding_advisory.py` | 工具层 | 引入方案后新增 | 治理骨架必需 | init_project.py（复制模板） | `bootstrap` | 禁 | 建议提交 git | 证据绑定 advisory 副本：查「声明的测试」与「声明的实现」之间有无调用关系。　保护：符号级绑定 advisory / 模板同步。　注：shadow 门禁：只晒 [UNBOUND] 不否决；由生成器在重算时调用，独立成模块是让生成器主体保持在模块大小硬限之下。 |
| `governance/derived_issues.py` | 工具层 | 引入方案后新增 | 治理骨架必需 | init_project.py（复制模板） | `bootstrap` | 禁 | 建议提交 git | 把非 bound 能力投影成可认领 issue（issue_set = h(binding_status)）。　保护：派生 issue / 生成器调用。　注：v2.3.0 起共 6 个工具副本；issue 是账本视图而非手工第二事实源，独立成模块让生成器主体保持在模块大小硬限之下。 |
| `.workbuddy/` | 资产层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | asset_bundle.py | `write-if-absent` | 禁 | 可提交（便于离线审计）或 CI 重跑 | 平台项目级 Agent 资产目录；升级 M7 后才有内容，权威源仍是方法论仓库。　保护：asset_bundle.py verify 逐文件 sha256 / manifest 整包摘要。　注：这里只放由治理升级安装的副本；用户自己放的技能不属于治理清单，不会被删除。 |
| `.workbuddy/skills/` | 资产层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | asset_bundle.py | `rewrite` | 禁 | 可提交（便于离线审计）或 CI 重跑 | 可被 Agent 平台直接加载的技能副本，每个技能一个 <name>/SKILL.md。　保护：frontmatter name 与目录名一致 / 逐字节副本校验。　注：禁止在项目内编辑；改技能要改方法论仓库并发版，再由 M7 重新安装。 |
| `governance/ASSET_MANIFEST.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | asset_bundle.py | `rewrite` | 禁 | 建议提交 git | 已安装资产的只读清单；证明副本与权威源逐字节一致、没有多余旧版本。　保护：逐文件 sha256 + 整包 digest + 账本 installed_assets 绑定。　注：不是第二事实源：它只记录 sha256，不含规则正文；权威源是方法论仓库 tag。 |
| `.ledger-upgrade/` | 运行时层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | upgrade.py | `write-if-absent` | 禁 | 不建议提交（本地临时产物） | 升级备份根目录；跑过 upgrade.py apply 后才出现。　保护：manifest 只存相对路径 / 路径不含 ..。　注：备份是时间戳快照，不是活跃状态；放在项目根而不在 governance/，避免分裂事实源。 |
| `.ledger-upgrade/backups/` | 运行时层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | upgrade.py | `write-if-absent` | 禁 | 不建议提交（本地临时产物） | 每次升级一个目录：<UTC>-<账本摘要前 8 位>/manifest.json + 被改文件的副本。　保护：rollback 需 --approved-by。　注：manifest.json 列相对路径与 sha256；rollback 按清单逐文件恢复并记录到 upgrade_log。 |
| `.ledger-write.lock` | 运行时层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | agent_gateway.py | `write-if-absent` | 禁 | 不建议提交（本地临时产物） | 多 Agent 写入网关的 OS 级互斥锁文件，保证读-判-写原子。　保护：fcntl.flock 锁内重读账本并重新判定。　注：瞬态协调文件，不是事实源；无 fcntl 的平台降级为告警（见 E6 边界）。 |
| `verification/` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | human / system_model.py | `write-if-absent` | 禁 | 建议提交 git | 方法倉自身的唯讀評估與驗證產物目錄。　保护：只放方法倉自我評估產物，不進被治理項目。　注：與 docs/generated/（項目級 5 份）隔離，避免方法倉產物跟著進項目。 |
| `verification/generated/` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | system_model.py / rebuild_docs.py | `rewrite` | 禁 | 建议提交 git | 方法倉自我評估的机器渲染產物，不進被治理項目。　保护：model_digest／registry_digest 同代；禁止手改。　注：由 generators 重建；docs/generated/ 只留 5 份項目級文檔。 |
| `governance/system-model/` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | system_model.py | `rewrite` | 禁 | 建议提交 git | 方法倉自身系統模型的描述與投影目錄，不進被治理項目。　保护：model_digest 同代／source_ref 不自指。　注：其下 capacity_declarations.json 是人持有模板，其餘為唯讀投影；禁止手改派生欄位。 |
| `governance/model/` | 事实源层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | human / model_core.py | `write-if-absent` | 禁 | 建议提交 git | 新格式模型：charter.json 與 blueprint.json 手寫，state.json 由工具算。　保护：state.json 只由 model_core 寫，手改判漂移。　注：摘要只算前兩個檔；圖紙不得手寫 state／status。 |
| `governance/onto/` | 事实源层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | human | `write-if-absent` | 禁 | 建议提交 git | 方法倉自身的本體 schema 宣告目錄，不進被治理項目。　保护：onto.schemas 由人維護，不由工具覆寫。　注：此目錄是方法倉自身的一小部分，不應被 --diff 判為第二事實源。 |
| `governance/artifact_envelopes.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | system_model.py / artifact_envelope.py / ontology.py | `rewrite` | 禁 | 建议提交 git | 方法倉自身治理模型的描述／投影，不進被治理項目。　保护：model_digest／registry_digest 同代；禁止手改派生欄位。　注：ontology_sources.json 是人維護的來源對照；capacity_declarations 是人持有模板；其餘為唯讀投影，以 source_ref 指回權威源。 |
| `governance/onto/schemas.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | system_model.py / artifact_envelope.py / ontology.py | `rewrite` | 禁 | 建议提交 git | 方法倉自身治理模型的描述／投影，不進被治理項目。　保护：model_digest／registry_digest 同代；禁止手改派生欄位。　注：ontology_sources.json 是人維護的來源對照；capacity_declarations 是人持有模板；其餘為唯讀投影，以 source_ref 指回權威源。 |
| `governance/system-model/blueprint_design.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | system_model.py / artifact_envelope.py / ontology.py | `rewrite` | 禁 | 建议提交 git | 方法倉自身治理模型的描述／投影，不進被治理項目。　保护：model_digest／registry_digest 同代；禁止手改派生欄位。　注：ontology_sources.json 是人維護的來源對照；capacity_declarations 是人持有模板；其餘為唯讀投影，以 source_ref 指回權威源。 |
| `governance/system-model/build_loop.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | system_model.py / artifact_envelope.py / ontology.py | `rewrite` | 禁 | 建议提交 git | 方法倉自身治理模型的描述／投影，不進被治理項目。　保护：model_digest／registry_digest 同代；禁止手改派生欄位。　注：ontology_sources.json 是人維護的來源對照；capacity_declarations 是人持有模板；其餘為唯讀投影，以 source_ref 指回權威源。 |
| `governance/system-model/capacity_declarations.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | system_model.py / artifact_envelope.py / ontology.py | `rewrite` | 禁 | 建议提交 git | 方法倉自身治理模型的描述／投影，不進被治理項目。　保护：model_digest／registry_digest 同代；禁止手改派生欄位。　注：ontology_sources.json 是人維護的來源對照；capacity_declarations 是人持有模板；其餘為唯讀投影，以 source_ref 指回權威源。 |
| `governance/system-model/capacity_profile.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | system_model.py / artifact_envelope.py / ontology.py | `rewrite` | 禁 | 建议提交 git | 方法倉自身治理模型的描述／投影，不進被治理項目。　保护：model_digest／registry_digest 同代；禁止手改派生欄位。　注：ontology_sources.json 是人維護的來源對照；capacity_declarations 是人持有模板；其餘為唯讀投影，以 source_ref 指回權威源。 |
| `governance/system-model/execution_inputs.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | system_model.py / artifact_envelope.py / ontology.py | `rewrite` | 禁 | 建议提交 git | 方法倉自身治理模型的描述／投影，不進被治理項目。　保护：model_digest／registry_digest 同代；禁止手改派生欄位。　注：ontology_sources.json 是人維護的來源對照；capacity_declarations 是人持有模板；其餘為唯讀投影，以 source_ref 指回權威源。 |
| `governance/system-model/execution_overlays.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | system_model.py / artifact_envelope.py / ontology.py | `rewrite` | 禁 | 建议提交 git | 方法倉自身治理模型的描述／投影，不進被治理項目。　保护：model_digest／registry_digest 同代；禁止手改派生欄位。　注：ontology_sources.json 是人維護的來源對照；capacity_declarations 是人持有模板；其餘為唯讀投影，以 source_ref 指回權威源。 |
| `governance/system-model/goal_charter.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | system_model.py / artifact_envelope.py / ontology.py | `rewrite` | 禁 | 建议提交 git | 方法倉自身治理模型的描述／投影，不進被治理項目。　保护：model_digest／registry_digest 同代；禁止手改派生欄位。　注：ontology_sources.json 是人維護的來源對照；capacity_declarations 是人持有模板；其餘為唯讀投影，以 source_ref 指回權威源。 |
| `governance/system-model/governance_edges.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | system_model.py / artifact_envelope.py / ontology.py | `rewrite` | 禁 | 建议提交 git | 方法倉自身治理模型的描述／投影，不進被治理項目。　保护：model_digest／registry_digest 同代；禁止手改派生欄位。　注：ontology_sources.json 是人維護的來源對照；capacity_declarations 是人持有模板；其餘為唯讀投影，以 source_ref 指回權威源。 |
| `governance/system-model/ontology_projection.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | system_model.py / artifact_envelope.py / ontology.py | `rewrite` | 禁 | 建议提交 git | 方法倉自身治理模型的描述／投影，不進被治理項目。　保护：model_digest／registry_digest 同代；禁止手改派生欄位。　注：ontology_sources.json 是人維護的來源對照；capacity_declarations 是人持有模板；其餘為唯讀投影，以 source_ref 指回權威源。 |
| `governance/system-model/ontology_sources.json` | 事实源层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | 人维护（本体本地来源登录） | `manual` | 可 | 建议提交 git | 方法倉自身治理模型的描述／投影，不進被治理項目。　保护：build_ontology_projection 逐项机械核实；核实不过退回 requires_local_source 并记 verify_error。　注：ontology_sources.json 是人維護的來源對照；capacity_declarations 是人持有模板；其餘為唯讀投影，以 source_ref 指回權威源。 |
| `governance/system-model/registry_bridge.json` | 派生层 | 引入方案后新增 | 跑对应命令后才出现（不出现属正常） | system_model.py / artifact_envelope.py / ontology.py | `rewrite` | 禁 | 建议提交 git | 方法倉自身治理模型的描述／投影，不進被治理項目。　保护：model_digest／registry_digest 同代；禁止手改派生欄位。　注：ontology_sources.json 是人維護的來源對照；capacity_declarations 是人持有模板；其餘為唯讀投影，以 source_ref 指回權威源。 |

## 账本内字段（不是 governance/ 下的独立文件）

| 字段 | 写入者 | 方式 | 含义 |
|---|---|---|---|
| `capability_model` | build_capability_model.py | rewrite | 能力等级、完成度、组件树、文档索引、next_queue 的派生结果；禁止手改。 |
| `history.events` | build_capability_model.py | append-only | 状态指纹链；末事件指纹必须等于当前能力模型指纹。 |
| `entries` | ledger_decide.py | manual | 决策 D-NNN；人裁决，AI 只能新增 proposed。 |
| `lessons.candidates` | 生成器 | 派生 | 自动识别的经验候选；确认后写入 agent_notes，这里不存经验本身。 |
| `lifecycle / lifecycle.log` | lifecycle.py | state-field / append-only | 冻结、归档、批准人、状态变更日志。**不是 governance/lifecycle.log 文件**。 |
| `retired_caps / execution.claims` | lifecycle.py | state-field | 退役编码登记与任务领用锁，保证编码不复用、同码不被两个执行者同时领用。 |
| `provenance` | init_project.py | bootstrap | 接入来源（template / 草稿相对路径）、模式与意图，外部绝对路径自动脱敏。 |
| `governance_meta / upgrade_log` | upgrade.py | state-field / append-only | 版本七轴、已应用迁移、工具 sha256 与升级/回滚日志。**不是 UPGRADE_LOG.md 文件**。 |
| `governance_meta.method_assets / board_skeleton / installed_assets` | upgrade.py | state-field | 整包资产摘要、看板骨架摘要，以及项目级已安装副本的逐文件绑定；三者任一漂移都要重新批准升级。 |
| `work_items` | work_panel.py | state-field | 节点级 TODO / issue 的唯一写入点；scope 可指向项目、模块或四段式能力编码。 |
| `agent_notes` | agent_gateway.py（agent 经网关写入）/ ledger_lesson.py | state-field | 观察与教训的唯一存放处（含计划附注）；人确认后才随任务卡下发，等级、指纹与健康度不读它。 |
| `test_results` | work_panel.py sync-tests | state-field | 测试报告的可验证投影（source_sha256 绑定原报告）；供工作台显示模块/组件级逐用例结果。 |
| `access / access.audit` | agent_gateway.py | state-field / append-only | Agent 名册、编码租约、revision 与写入审计。**不是 AGENTS.yaml 或独立审计日志**。 |

## 不会进入被治理项目的内容

| 方法论仓库路径 | 原因 |
|---|---|
| `skills/（权威源）` | 方法论仓库里的技能**原文**不进项目源码；v1.2.0 起由 asset_bundle.py 把逐字节只读副本装到 .workbuddy/，整包摘要写进 governance_meta.method_assets、副本清单写进 installed_assets。 |
| `scripts/、templates/、tests/` | 方法论自身的工具、模板与测试；只有 3 个脚本副本落到 governance/。 |
| `docs/NN-方法论文档、docs/archive/、docs/STANDARD.md` | 方法论文档，属于本仓库而非被治理项目。 |
| `verification/generated/SCENARIO_MATRIX.md、FILE_LAYOUT.md、TEST_MODULES.md、CLI_GUIDE.html` | 本仓库的机器渲染矩阵与统一 CLI 上手指南（由 gen_cli_guide.py 从 manifest + 各命令 --help 派生）；目标项目只会得到 docs/generated/ 下那 5 份项目级文档。 |
| `cli_manifest.json` | 方法论仓库自身的统一 CLI 机读能力清单：由 scripts/gen_cli_manifest.py 从 scripts/*.py + governance/*.py 的 AST 派生，幂等且可被 --check 核对；不是被治理项目的文件，故不进治理骨架，也不得手改。 |
| `ledger_cli/、ledger` | 方法论仓库自身的统一 CLI 分发层：只读取 cli_manifest.json 并透传子脚本参数与退出码，不实现治理逻辑、不进被治理项目；命令能力仍以清单为唯一事实源。 |
| `examples/、.github/workflows/、CHANGELOG.md、RELEASE_CHECKLIST.md` | 示例、CI 与发布资产，属于方法论仓库。 |
| `全仓 .git/` | git 元数据；trace_git.py 只读取证，不写入、不重写历史。 |

## 复算方式

```bash
python3 scripts/file_layout.py --check
python3 scripts/file_layout.py --diff --target /path/to/project --strict
```

`--check` 会逐条核对产出脚本源码中是否仍写着该文件名，
清单与代码漂移时直接失败；`--diff` 全程只读。
