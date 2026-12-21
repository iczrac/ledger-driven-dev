# Changelog

本项目版本遵循语义化版本（SemVer）。

## [Unreleased]

文件修訂（owner 2026-12-21 新方向，item 136）：`docs/GOALS.md` 升為 v1.2（ledger 做成 Orca 外掛；人不簽字，定版決策由 agent 依獨立複核做；插入 R2.5 外掛 MVP；「不做」清單改寫），`docs/R2_CHARTER.md` 加「2026-12-21 修訂」一節，原文不動。只改文件，程式、工具與技能尚未照新方向調整。未升版、未打 tag。

能力進度再收緊（R2 工作單 2 窄範圍複核修正）：有 extend 的能力（能力本身或它實現的模組裡有檔案標 extend），沒有屬於自己的 planned 落點就不記「已有證據」，降為「施工中」並警告；這類能力除非自己是 new，共用模組裡的 new 檔不算它的進度。沒有改動、項目全缺的能力仍記「施工中」，另外警告。未升版、未打 tag。

能力進度定義收緊（R2 工作單 2 獨立複核修正）。項目＝`for` 含它的規則落點、它實現的模組的 files、它的 impl／tests；待做項＝planned 落點、change=new 的檔案、新能力的 impl／tests。依序套用：① 有 planned 落點的規則 `for` 必填且非空，否則 check 失敗；② 能力是 new／extend 或任一檔案是 new／extend 卻沒有待做項，記「已規劃」並警告；③ 待做項一個都沒出現，記「已規劃」；④ 有項目且全部都在，記「已有證據」；⑤ 其他記「施工中」，沒有項目記「已規劃」。另：新格式三個模型檔拒絕重複鍵（state.json 判漂移）；立項書 `versions` 定為 `{version, date, note}`；`convert --out` 另寫完整的 `not_converted.json`。未升版、未打 tag。

新圖紙格式與狀態層（R2 工作單 2）：`governance/model/` 三個檔，`charter.json`、`blueprint.json` 手寫（圖紙可放資料欄位、CLI／函式／JSON 介面、門檻值、檔案與寫入範圍、能力的 new／extend／keep），`state.json` 由 `model_core state --write` 計算（落點 planned／present、能力進度、等級按 `code` 取自能力模型，取不到標未知）；手寫 `state`／`status` 判錯，手改 `state.json` 判漂移，摘要只算兩個手寫檔。落點可標 `planned`：檔案還沒出現時檢查通過並列出清單。`model_core convert` 唯讀讀舊格式、輸出新格式，搬不過去的逐項列出。範例在 `examples/r2-demo/`。舊格式照舊可用；新舊格式都新增：空圖紙判錯、rule／test_intent／port 重複 id 判錯、`external` 端口不算孤端口、落點檔名的 Unicode 正規化要一致、大小寫提示一次給完整正確寫法。未升版、未打 tag。

空的 `--root`（`--root ""`、`--root=`，多半是變數沒設）原先經 `./ledger` 會查到本倉自己，現在入口對所有子命令、`model_core` 直接呼叫都回退出碼 2；補 `source_ref` 解析檢查的測試。未升版、未打 tag。

圖紙檢查核心的獨立複核修正（R2 工作單 1）：① 經 `./ledger` 傳相對的 `--root` 原先按本倉目錄解析（查到的是本倉自己，寫入類子命令也一樣），現按呼叫者目錄解析，只處理名稱恰好是 `--root` 的選項；② `model_core` 對欄位型別錯、不合法的落點路徑、巢狀過深的 JSON 回清楚訊息（退出碼 1），工具本身出錯回 2，`--root` 不是目錄由 1 改為 2；③ 落點的大小寫須與檔案系統完全一致，結尾 `/`、空段與 `.` 段判錯。更正上一條「本倉自身的檢查結果不變」的說明：port 缺 `id` 經 `system_model.py --json check` 仍丟 `KeyError: 'id'`（改在 `build_scene_manifest` 拋出），只有 `model_core` 單獨跑才是一般錯誤；port `id` 為 null、空字串或 0 時，`system_model.py` 比舊版多報一條錯誤。未升版、未打 tag。

圖紙檢查拆出下游可用的核心（R2 工作單 1）：`scripts/model_core.py check --root <專案>` 只讀檢查該專案的立項書與圖紙（構件、追溯、規則落點），落點只認 `test:`／`script:` 並相對專案解析，不帶本倉的治理規則與投影；`system_model.py` 重用它的檢查，本倉自身的檢查結果不變。[R2 立項書](docs/R2_CHARTER.md) 入倉。未升版、未打 tag。

活文档门禁第三次复核的补丁（2026-12-18；黄灯）：① 文档按 `NN-` 编号与 base 里的旧版配对，改名不再洗白；② 设了 `CI` 时找不到 base、退回后范围为空或在默认分支上退回一律判红（release.yml 改用上一个版本 tag 作 base），本机只警告；③ ack 要在该文件最后一次改动的提交或其后，只写文件名时名称在该文档监看清单里须唯一；④ 本机待贴的 ack 绑定 HEAD 与文件内容，HEAD 变了即失效并在下次 ack 时清掉；⑤ CI 的先验步骤补 rebuild_all 的 S1/S4/S5/S6 与 `rebuild_docs --check`，COVERAGE_MAP.json、DATA_FLOW.html 在干净 clone 里无法同代重算，在 ci.yml 与 docs/03 写明不在范围；⑥ 区块语法收到 `doc_blocks_syntax.py` 一处定义，模块说明改为现行做法。

活文档门禁换信任来源（2026-12-18；item 121 第二次只读复核仍红灯后改换做法）：账本里的基线与事件由写账本的人同时伪造，防不住。现改为比对 git 范围 base..HEAD（CI push 用 `github.event.before`，PR 用 merge-base，本机用 origin/main 的 merge-base，`--base` 可覆写）：范围内监看文件有改动、正文没有实质变化（拿掉空白、HTML 注释、生成区块后比对）、且没有覆盖全部这些文件的提交信息 `Doc-Ack` trailer 才判红；`ack` 只印 trailer，`sync` 停用，账本里的 `docs.sync` 基线删除（旧事件不动）。监看文件补 `governance/*.py`、`./` 与 `$ROOT/` 前缀、glob 与目录展开，展不开的提及在输出里警告。CI 在 `rebuild_all --force` 前先唯读核对已提交的投影同代（`system_model.py projections`）。

活文档门禁补洞（2026-12-18；item 121 只读复核红灯后）：① `sync` 参照 git 已提交的基线，只差空白、回到已提交内容、加空格再还原都不再算「文档已更新」，每次基线移动写历史事件，手改基线被判 baseline_tampered；② 监看清单改为 covers 的 impl ∪ 正文提到的 scripts/、templates/ 路径 ∪ 生成区块来源 ∪ 锚点测试文件，自动抽取、不需人签；③ 文档命令测试补齐 `$PY`／`python`／`python3.11`／行内反引号与续行注释，shell 入口只读源码不执行；④ 生成区块的网关过门顺序按 `evaluate()` 实际执行顺序核对，手写列标明「人写」；⑤ 锚点改为固定清单逐条验，补 L5 需 L4、复述门 `cap_anchored`、dry-run 不落审计的断言；⑥ ack 事件记 `acked_by` 与当下时间，理由须提到文件，持网关同一把锁并可 CAS。未升版、未打 tag。

文档与实际一致改由机器保证（2026-12-18；owner item 121）：① `docs/01`–`06` 的 8 处程序事实清单改为 `<!-- gen:名称 -->` 区块，由 `scripts/gen_doc_blocks.py` 渲染，`finalize.sh` 重生；② 文档与 README 代码块里的脚本命令由测试对照 `--help`；③ 行为主张带 `<!-- claim: … -->` 锚点；④ 活文档门禁转阻断：covers 的实现代码改了，须改正文或 `doc_lifecycle.py ack`，归档与其他文档仍 shadow。未升版、未打 tag。

测试并行的补强（16ef6c5 只读复核黄灯）：`LEDGER_TEST_JOBS` 只用于本仓测试——`check.sh` 的样本项目产证固定串行，`rebuild_all.py` 的目标不是入口所在仓时清掉该变量。`run_tests.py` 现在记录 `expectedFailure`（`skip`＋`expected_failure`，不算通过证据）与 `unexpectedSuccess`（`fail`，报告判红），并行 ID 对不上时列出缺少与多出的用例。一般提交，未升版、未打 tag。

复核 fb10fad 后的修正（2026-12-18；另一上下文只读复核黄灯）：① 验收章现记蓋章当时的 `accepted_model_digest` 与该任务证据摘要 `accepted_evidence_digest`；两者未变才保留原章，变了（含没记摘要的旧章）按本次批准人与日期重盖，原章完整移入该任务的 `previous_acceptances`。② 从未验收的施工链起跑不再第一次必红：finalize 在人审回填后重算容量与产品；固化的 `DIAG_SNAPSHOT.json` 不再存 `first_to_saturate`（它随验收改变，而快照是被验收的证据），`CAPACITY_SIMULATION.json` 与即时 `diagnose` 输出保留该栏。③ intent-to-add 只登记 `tests`／`scripts`／`templates`／`skills`，不吞 stderr，finalize 失败时撤销。④ 直译器转发脚本改用 POSIX 单引号。一般提交，未升版、未打 tag。

入口脚本先验 Python 版本，finalize 改动后一次即绿（2026-12-18；owner 拍板 item 117 第一批 E）：① 新增 `scripts/select_python.sh`，`finalize.sh`／`check.sh`／黄金范例开头统一选直译器（`PYTHON` 优先，否则 `python3.13`→`3.10`），不达 3.10 立即非 0 退出；`rebuild_all.py` 开头同线拦截；CI／release 钉 `PYTHON: python`。② 第一次必红的根因有两处：`DIAG_SNAPSHOT.json` 记录了覆盖层是否同代，而它的哈希又是覆盖层 health 依赖的证据 TI-EV-04（自指），快照内容一变就绑到过渡态，现快照不再记该两栏；新增测试文件在 git index 外被产证拒收，现 finalize 开头以 intent-to-add 登记新文件。③ 施工链重 bind 保留已验收任务的 `accepted_by`／`accepted_at`，`accept` 只给尚无批准人的任务盖章（原先每次 finalize 都按参数与当天日期全部重盖）。一般提交，未升版、未打 tag。

文档目标与代码成果对账修复（2026-12-17；owner 在对话中要求「全部完成」）：① `.workbuddy/` 技能副本经 `asset_bundle.py install` 重装，清掉专家组剔除后残留的 9 份 EXPERT.md 与 `expert-route`／`expert-run`，`installed_assets_binding` 转绿；② 校验器对 `status=achieved` 的目标做后置复核：按当前账本复算判据（`invariant_all` 取本次其它检查结果），任一回退即把 `goal_loop_valid` 判红并点名「目标:判据」，账本里的 achieved 记录不改写；③ 新增迁移 `M12-agent-notes`（只建空 `agent_notes` 容器，免批准），本仓已应用，`agent_notes_valid` 由 na 转为实判 pass；`docs/06` 迁移表补上 M12；④ 文档已由主题重组收敛，不再手抄本体数字，不另加对账；⑤ `spec_check.json` 启用 `required_files` 与 `broken_links`（`links.docs` 支持 glob，零匹配计命中），移除已不存在的 `experts/**` 扫描；⑥ 图纸确认门默认生效：出图命令不带 `--intent-file` 时消费当前目录 `intent.json`，失锁／未点头同样阻断，当前目录无 intent 才降级为提示。不变量仍 35 条。一般提交，未升版、未打 tag。
文档按主题重组，版本叙事归档（2026-12-17，Julia；owner「继续下一步」，item 116）：35 篇按版本累积的编号文档 `git mv` 到 `docs/archive/`（正文不改写，只加首行归档指向并下调相对链接），现况收敛为六篇主题文档 `docs/01`–`06`，对照表见 `docs/archive/README.md`；README 缩为入口页。`CHANGELOG` 与 `feedback/` 里指向旧文档的链接只改目标路径。`docs.registry` 的 35 条登记随文件迁到归档路径（`kind=record`，原 `source_hash` 保留，归档文件因加了首行指向会显示 `suspect`，待人复核后重绑），主题文档登记为 draft、owner／role／stale_after 待人逐篇批准。读文档原文的测试同步调整（归档指向、链接与机器契约取代逐句比对）。技能与 STANDARD 的链接有变，可安装摘要必变，目标项目需重新批准升级（M5 + M7）；`method_docs` 齐备下限 21→6。不新增功能、不改判定规则。一般提交，未升版、未打 tag。

本体收敛 4/4——health 由证据派生（2026-12-17）：`execution_overlays.json` 的 `health` 不再恒为 `unknown`，由证据摘要、施工链状态与整份测试报告推得（`ok`／`warn`／`fail`／`unknown`），每节点带 `health_basis`；目前没有节点级用例映射。账本五维健康分不变。一般提交，未升版、未打 tag。

本体收敛 3/4——规则只有一套（2026-12-17）：机械规则集只有账本不变量与既有检查。R1–R13 与图纸 4 条 `RUL-*` 删去自带的陈述与判定，只留 id、标题与 `checked_by` 索引（`invariant:`／`stage:`／`test:`／`script:`），落点由 `resolve_check` 机械核实并标明是否阻断（`check.sh` 系统模型阶段是 shadow，不阻断）；0 条删除。`diagnose` 的 `unbound_rules`／`ontology_external_rules`／`unbound_governance_rules` 合为 `unmapped_rules`（现为 0）；`ontology_projection.json` 与来源登记不再带 `rules`。不变量仍 35 条。一般提交，未升版、未打 tag。

本体收敛 2/4——型别只有一个登记处（2026-12-17）：`Event`／`StateMachine`／`Rule`／`Contract` 登记进 `ONTOLOGY.json`（带 `source_ref`），删除无实例、无字段、无代码引用的 `Claim`／`Outcome`／`Pattern`（`generalizesFrom` 的 range 改为 `Event`），合计 19 型；词表 `HistoryEvent.kind` 更名 `Event.kind`。`ontology_projection.json`（`ontology-projection/2`）不再自带 `defined`／`sourced_types` 清单，只留执行槽位与 `source_checks`。`ontology_digest` 改变，下游需重新批准升级。一般提交，未升版、未打 tag。

本体收敛 1/4——教训只有一个存放处（2026-12-17；owner 选「照建议收敛」）：`agent_notes` 是观察与教训的唯一存放处，`lessons` 只留派生的 `candidates`，`lessons.items` 移除。`lesson-confirm`（网关）与 `ledger_lesson.py` 写 `kind=lesson`、`status=confirmed` 的笔记，并新增**须人批准**（`--approved-by`，批准人不得是作者）。任务卡 `lessons`、控制面与看板只读笔记区。笔记 `scope` 统一为字符串或 match 对象（`capabilities/projects/domains/levels`），`kind=lesson` 必须有 `action`。升级迁移 `M11-lesson-notes` 原样搬移旧条目（保留原 id；`retired→archived`、`draft→proposed`、`author/model=migration`、`scope.decisions→evidence_refs`），未迁移前 `lessons_valid` 判红。另修门禁漏洞：`run_tests.py` 原先不记录 `subTest` 失败，整份报告会判绿；现在记为该用例 fail／error。下游需重新批准升级。不变量仍 35 条。一般提交，未升版、未打 tag。

帐本新增 `agent_notes` 区，让 agent 记录计划、观察与教训（2026-12-17；owner 在 Item 110 选「照设计加」）：只能经 `agent_gateway` 写入（`note-add`／`note-confirm`／`note-archive`，writer 角色；确认须人批准且批准人不得是作者；封存 proposed 不需批准，封存 confirmed 须人批准）。任务卡 `next_queue[].agent_notes` 与 `ledger_control.py plan`（新增 `--scope`）只附 confirmed 笔记；超过 30 天未确认的 proposed 由生成器告警、不改账本。等级、绑定、指纹、健康度等派生计算不读笔记（有隔离测试）。新增不变量 `agent_notes_valid`（无此区判 `na`），总数 34→35，全仓现行字面量同步。说明见 `docs/17`。工具副本有改动，下游需重新批准升级。一般提交，未升版、未打 tag。

看板檔名不再依賴 checkout 目錄名（2026-12-17，Julia）：剔除 demo-shop 後，把本倉 clone 到其他目錄名跑 `check.sh` 會紅 4 個階段（看板按目錄名解析成 `<目錄名>.html`）。`board_path` 改為優先取 `registry.json` 的可選欄位 `project.slug`（或 registry/2 中 `root="."` 專案的 `slug`），未宣告的專案行為不變；slug 不能當檔名時直接報錯。本倉宣告 `ledger-driven-dev`；`finalize.sh` 的看板預注入改走同一解析層。工具副本有改動，下游需重新批准升級；下游要獲得同樣效果須在自己的 registry 加 `project.slug`。一般提交，未升版、未打 tag。

剔除 demo-shop 範例，以本倉自身為唯一落地專案（2026-12-17，Julia；owner：「去掉 demo 案例，就用 ledger 本項目做專案」）：刪除 `examples/demo-shop/`（40 檔），工具副本由三份收為 `templates/`↔`governance/` 兩份。`check.sh`／CI 的看板、帳本、冪等、升級接入、工作台、規模預算等檢查改查本倉 `governance/`（會寫入的階段在本倉暫存副本上跑）；證據分層階段、獨立專案帳本校驗、activation 探針與需要受控狀態的測試改用 `tests/_sample.py` 在暫存目錄現場生成的樣本專案（不入庫）。本體詞表補上本倉帳本早已存在的頂層鍵 `retired_caps`／`execution`（原先只查 demo，未曾對本倉跑過）。本倉沒有獨立領域模型與行為事實源，系統模型的 P04（領域模型）／P07（行為視圖）過去由 demo-shop 的檔案充數，2026-12-17 起如實標 `missing`（裁決選 A），對應斷言由空清單改為精確等於這兩項。黃金範例改為對本倉執行（原腳本仍呼叫已刪除的專家腳本）。下游注意：看板模板與工具副本文字有改動，目標專案需重新批准升級。一般提交，未升版、未打 tag。

剔除专家组，权限改用三个一般角色（2026-12-17，Julia；owner 拍板「专家组就剔除处理 不留冗余」，取代 2026-12-16「不删 experts/」的决定）：删除 `experts/`（9 份 EXPERT.md）、`scripts/route_expert.py`、`scripts/expert_run.py`、技能 `expert-route`／`expert-run`、4 个专家专属测试、`docs/12-专家路由.md`、`docs/25-专家团自动编排.md`、`verification/ledger-expert-skill-mapping.md` 与能力点 `METHOD.GOV.ORCH.09`（能力 24→23）；`docs/19` 改名 `19-技能可用.md`。`agent_gateway.ROLE_POLICIES` 由 9 个专家角色改为 reader／writer／releaser，默认拒绝与人批准门不变，新增三角色最小权限测试；帐本 `access.agents` 与 `docs.registry` 的现行 role 映射到三角色，history／audit 等 append-only 纪录保留原值。`POST_UPGRADE` 去掉两步 route_expert（19→17 步），全仓字面量同步。`goal_loop` 每轮改为「生命周期闸门 → ledger_control 计划」，`compare_graphs` 的指派改为角色。可安装资产只剩技能（`method_assets`／`asset_bundle` 去掉 experts 组）。另：`test_doc_owner_batch` 的一次性重绑定测试不再要求现行文件内容永远等于当时雜湊（那会把文件冻结成不可改），改为只验每笔都在帐本历史里被批准过；批次规格去掉已删除文件。一般提交，未升版、未打 tag。

CI 轉綠：CLI 上手指南與 checkout 路徑、Python 版本無關（2026-12-16，Julia；owner 在 Item 104 選「開始修」）：遠端 CI 自 2026-12-07 起連續判紅。根因是 `gen_cli_guide.py` 先讓 argparse 依終端寬度折行、再用路徑前綴正則歸一，默認值的絕對路徑被切在不同位置，換個目錄就生成不同字節；另 Python 3.13 起 argparse 對共用 metavar 的選項改了寫法。修法：`COLUMNS` 釘極大值讓 argparse 不折行，倉庫根各形態精確整串替換為 `<repo>`，usage 由生成器按固定寬度重排，選項寫法由 `canonical_option` 跨版本歸一，歸一後仍有隨機器漂移的路徑即 fail-closed。第二個根因：`run_tests.py`（含 governance 與 demo-shop 兩份同步副本）的 case id 用絕對路徑的 sha256 命名模組，本機產生的測試記錄在 CI 路徑重算後對不上（S5 判紅），改為雜湊相對 import 根的 POSIX 路徑，全部 case id 一次性換名並重產證據。第三個根因（即 CI 上系統模型測試失敗）：`binding_advisory.py` 的符號索引（templates 與兩份副本）把 gitignore 的升級備份 `.ledger-upgrade/backups/` 也收進來，且 `os.walk` 未排序、多候選取第一個，本機與 CI 的綁定結論不同；派生的「綁定未達標」工作項因此在 open／done 間翻轉，帶動 `execution_overlays` 的 execution_digest 不同代。改為跳過 `.ledger-upgrade`／`.codegraph` 並排序走訪。新增路徑搬移、fail-closed、case id 位置無關與符號索引機器無關的測試；在 Linux＋Python 3.13 容器以 CI 路徑複跑 rebuild_all 與 check.sh 驗證。一般提交，未升版、未打 tag。

owner 2026-12-14 在 Item 72 選「接受，保留可追溯來源與草案標記」：`capacity_declarations.json` 的 capacity/load（由 `blueprint_design.json` 與 `build_loop.json` 實算）與 execution overlay 的 `phase_goals`（由 `goal_charter.json` 成功判準投影）視為正式值，但刻意維持 `human_owned=true`、`state=draft`、「非人填值」note 與每筆 `provenance`；overlay 的 `owner_approval` 仍為 null，工具不代簽。接受的是「值的地位」，不是把實算值改寫成人填值；`capacity_report` 的「宣告必須等於實算」同代判據不變。一般提交，未升版、未打 tag。

finalize 首次漂移根因修復（owner 2026-12-13 在 Item 55 選「修根因」）：重現證實 charter／registry 等模型變更後，S3 產證讀到舊的 model 派生產物（`build_loop.model_digest` 與 EV-* 摘要失配、視圖漂移），所以第一次紅、S5 重建後第二次才綠。`finalize.sh` 在 S3 前新增 3d–3o：bind／views／ontology／scene／registry／products／capacity／edges／execution／diagnose／build／accept 全部先同代重生；5e 只做回補。重現 probe（改 charter 標題）後單次 finalize 即綠，probe 已還原。一般提交，未升版、未打 tag。

第 3 批最小 guard（owner 2026-12-13 在 Item 53 選「只改 ledger_decide」）：`ledger_decide.py` 新增 `--approved-by`／`--reason`／`--approval-ref`／`--enforce`／`--json`；預設 shadow 缺欄位只警告，`--enforce` 才 fail-closed。寫入前取 `.ledger-write.lock`（flock，非阻塞），mutate 後用 `verify_ledger.fingerprint_state` 追加 `EV-DEC-###` 事件到 `history`（seq／before／after 由工具算），temp file＋`os.replace` 落盤、看板同步失敗即還原；Canonical repo 回填 execution_overlays 的 `last_decision`。新增 3 例測試（缺批准拒絕／shadow 警告／審計事件）。一般提交，未升版、未打 tag。

本體執行槽位與覆蓋層（owner 2026-12-13 指示：模型選路徑、人做使用驗證）：`ontology_projection.json` 新增 `execution_slots` 宣告 9 個槽位（lifecycle／issue_refs／phase_goals／work_item_refs／evidence_refs／owner_approval／capacity／health／last_event_ref），只宣告型別／基數／權威源與填寫者，不填值；新增 `execution_overlays.json`（human_owned、模型 digest＋執行 digest）按 20 個具體節點填引用值，資料取自 `build_loop`／`DECISION_LEDGER.work_items`／`capacity_declarations`，不複製內容。`system_model.py` 新增 `execution --apply`，`check`／`diagnose` 納入核對；`finalize` 加 `5f/14`。一般提交，未升版、未打 tag。

改進第 2 批（owner 2026-12-13 在 Item 51 選「M5 狀態＋度量資料源」）：`artifact_envelope.py` 新增 `status`（`--apply --approved-by`）子命令，由 M5 複核器只讀計算 4 個產物狀態並寫入 `verification/generated/ARTIFACT_STATUS.json`；規則＝內容摘要不符判 `stale`、缺 `generated_by`／`inputs`／`source_digest` 判 `declared`、齊全才 `verified`，描述檔的 `status` 仍不手改，blocking=false。Julia `metrics_report.py` 加 `source_contract`：M1/M4 computed、M2 contract_only（事件缺 first_pass/rework）、M3 unsupported（無成本統計），文件同步。測試 +3（ledger 2、Julia 1）。一般提交，未升版、未打 tag。

改進第 1 批（owner 2026-12-13 在 Item 51 選「help＋人讀摘要」）：`system_model --help` 的 views 改為動態 `len(VIEWS)`（目前 7 張，含 V6/V9），不再寫死五張；`diagnose --summary` 輸出 ≤10 行人讀摘要（high／med／ok／pressure），JSON 輸出不變。新增 2 例測試（`test_system_model.py` 31→33）；CLI_GUIDE 由 help 重生成。一般提交，未升版、未打 tag。

生成物目錄分層（owner 2026-12-12 選「完成 Item 49」）：`git mv` 35 個方法倉自我評估產物從 `docs/generated/` 到 `verification/generated/`；`docs/generated/` 只留 5 份項目級文檔。批量改寫引用、生成器輸出路徑、門禁／測試／評估工具：`rebuild_docs.py` 的 EVIDENCE_CHAIN、`blueprint.cli` 的圖紙檢查、`ontology.py`／`ontology_probe.py` 的 ONTOLOGY 路徑、`rebuild_all` S8 的 BLUEPRINT_GRAPH 路徑、Julia `milestone_eval` 的 scene 路徑。file_layout 新增兩層父目錄與方法倉白名單；history 以追加事件重新綁定 6 份文件的 source_hash（未改寫舊事件）。效果：file_layout 70 條目全綠、diff unexpected 0、temp 0、check.sh 全綠、里程碑 M0–M4 exit 全 true。一般提交，未升版、未打 tag。

生成物清理與自身重套（owner 2026-12-12 授權「過去歷史的生成物可以刪除、重新應用到自身項目、評估效果」）：刪除 11 個 `governance/.rebuild_all_test_report.*.tmp` 暫存；`file_layout.py` 把方法倉自身 10 個 governance 描述檔與 `system-model/`／`onto/` 兩個父目錄列為合法條目（不再誤報越界）；重新對本倉跑 registry／ontology／scene／views／build／accept 與完整 finalize。效果：file_layout check 68 條目全綠、diff unexpected 0、temp 0、模型 7 視圖／8 模組／24 能力／26 defined 本體型別全數同代。一般提交，未升版、未打 tag。

P1-B 容量資料契約與加壓模擬（owner 在 Item 48 選「容量資料與加壓」）：新增人持有 `capacity_declarations.json`（模板全 unknown，可填 capacity／load／unit／source_ref）、派生的 `capacity_profile.json` 與 `CAPACITY_SIMULATION.json`；`system_model.py` 新增 `capacity --apply` 與 `simulate --json`，以利用率排序、over／near／ok／upstream_pressure／unknown 分級，缺值如實 `pressure_result=not_run`、`first_to_saturate=unknown`。`finalize` 加 `5a2/14`，排在覆蓋圖／治理邊之前；`diagnose` 改讀模擬結果而非硬編碼 unknown。測試 +4 例（29→33）。一般提交，未升版、未打 tag。

P1-A 六產物補齊（owner 在 Item 48 選「補 P1-A 六個 missing 產物」）：`system_model.py products --apply --approved-by` 從既有權威源投影 P06 契約視圖（blueprint ports＋registry impl/tests）、P08 規則視圖（governance_edges R1–R13）、P15 複核報告（env／coverage／rules／products 分級 findings）、P16 提案索引（本倉 plans／revision-proposals）、P17 任務卡（DECISION_LEDGER.work_items＋build_loop）、P18 審計狀態（entries/history 與 write_gate 缺口）；`governance_edges` 的 missing 從 6 → 0。`finalize` 加 `5a/14`，且排在覆蓋圖與治理邊之前；測試 +5 例。一般提交，未升版、未打 tag。

P1-A 治理邊綁定（owner 在 Item 48 選「規則／能力／證據綁邊」）：新增 `governance/system-model/governance_edges.json` 與 `GOVERNANCE_EDGES.html`，把終態規則 R1–R13 投影成 `governs`／`verifies` 邊（映射到既有 script／test 與 registry 能力，明標 `semantic_heuristic; human_review_required`）；原文件 19 項產物依表格實列 P01–P20（文件標 19、表格 20 列，如實記差異），其中 6 項 `missing`（契約／規則／複核／提案／任務卡／審計）。`system_model.py` 新增 `edges --apply`、`governance_edges` 同代核對與 diagnose 缺口；`finalize` 加 `5c/14` 與 `3c/14 CLI 預刷新`（`edges` 是 `system_model` 子命令，不新增 top-level command，故不改 guide_groups）。測試 25→29 例。一般提交，未升版、未打 tag。

P0 可信度基本面（owner 2026-12-12 在 Item 47 選「finalize 冪等＋覆蓋圖」）：①找到 finalize 第一次假紅根因——`3/14 看板預刷新` 重建骨架時把 S5 才注入的 `GOAL_WINDOW` 沖回占位，S3 的 dogfood 讀到舊值；補 `3b/14 GOAL_WINDOW 預注入`，在 S3 前用同一份 `governance/goal_window.py` 重算注入。②新增 `scripts/coverage_map.py`（A5／R13）與 `verification/generated/COVERAGE_MAP.json/html`，逐檔歸屬 model/code/config/tests/docs/derived/ci/unowned；`finalize` 加 `5b/14` 重算，目前 560 檔、unowned 0。③新增 4 例測試（覆蓋圖 2、finalize 接線 2）。一般提交，未升版、未打 tag。

本體投影補齊（延續原文件對照盤點）：新增 `governance/system-model/ontology_projection.json`（`ontology-projection/1`），把 `ONTOLOGY.json` 的 18 實體／8 關係投影為 26 個 `defined` 型別；`Event`／`StateMachine`／`Rule`／`Contract` 標 `requires_local_source`（4/30＝0.133，未過 stop 0.5）；13 條原規則標 `foreign` 外部來源，不冒充本地本體。`system_model.py` 新增 `ontology --apply`、V9 單檔視圖（共 7 張）、`ontology_projection` 同代核對與 diagnose 缺口；測試 23→25 例。一般提交，未升版、未打 tag。

補 M2/M4 空模組能力（owner 2026-12-12 在 Item 42 選「補 M2/M4 能力」）：只登錄**真實存在的實作與測試**，不生造能力。M2 本體引擎新增 `METHOD.GOV.ONTOLOGY.23`（impl：`scripts/ontology.py`／`scripts/ontology_probe.py`；tests：ontology／probe／sync_flag 三檔）；M4 追溯引擎新增 `METHOD.GOV.TRACE.24`（impl：`trace_common.py`／`trace_git.py`／`provenance_view.py`；tests：trace_arch_git／trace_docs／provenance_view 三檔）。registry 22→24 caps、8 modules 全數有 cap；`gen_test_records.py` 生成兩份可復算 L4 測試記錄（未用 skip／無用例檔案充數）；`registry_bridge` 核對改為「與 registry 實際數量相符且至少 22」，不再硬編碼 22。一般提交，未升版、未打 tag。

既有 22 能力接入（owner 2026-12-12 在 Item 42 選「接既有 22 能力」）：**只讀投影，不改圖紙本體**。新增 `governance/system-model/registry_bridge.json`（`registry-bridge/1`）從 `registry.json` 投影 8 模組／22 能力，每節點帶 `source_ref` 指回 registry；`system_model.py` 新增 `registry --apply --approved-by` 子命令、`registry_bridge` 同代核對與 V6 單檔 HTML 視圖；`diagnose` 列出「無能力模組 M2/M4」與「無 impl/tests 能力 0」。測試 21→23 例。一般提交，未升版、未打 tag（不是 M0–M4 里程碑）。

M2 補齊（owner 2026-12-12 在 Item 42 選「補 M2 其餘 3 個 test_intent」）：**不升版、不打新 tag**，符合「一般提交不升版不打 tag」的里程碑制度。

- `build_loop.json` 新增 `test_intents` 區塊：TI-01／TI-02／TI-03／TI-04 全數綁可重算證據並轉 `executed` → `accepted`（各帶 `accepted_by`／`accepted_at`）；M2 出口收緊為「五節點真實鏈＋4/4 測試意圖 accepted」。
- 新增 `verification/generated/DIAG_SNAPSHOT.json`（`diagnose --apply --approved-by <人>` 固定診斷快照，供 TI-04 的證據綁定）；`check` 核對 TI 證據摘要、狀態與綁定，漂移即紅。
- 測試 `test_system_model.py` 19→21 例（4/4 TI accepted、TI-04 證據漂移擋驗收）；M2 `accepted=5/5`、TI `4/4`、M0–M4 exit 全 true。
- 邊界：沒有新的能力里程碑，因此沒有 `v2.51.0`／新 tag；visionOS App、`capacity/load`、既有 22 能力整合仍未做。

### Fixed（Julia 反向評估 P1，仍屬 Unreleased）

- **tag 卡位**：`spec_check.release_tag` 現在接受本機 `refs/pending-release/<tag>`；`finalize.sh` 在提交前暫借該 ref（`git update-ref`，不推送、CI clone 看不到），收尾即清理並提示提交後改打 annotated tag。**不放寬遠端門禁**。
- **finalize 順序**：新增 `0/10 rebuild_docs 預刷新`，讓 S3 產證看到同代派生；原本改 CHANGELOG 後第一次必假紅（S3 紅、第二次才綠）的現象消失。
- **回歸測試**：`test_spec_check.py` +1（pending ref 通過、無 ref 仍 `missing_tag` 命中）；`test_finalize_guard.py` +2（預刷新在產證前、pending ref 是暫借且提交前清理）。

## [2.50.0] - 2026-12-12

M4 空間投影（owner 2026-12-12 在 Item 42 選「進 M4」）：做出唯讀 `scene.manifest.json` 與單檔桌面預覽；**visionOS App 未做**，App 不寫 JSON。

- **投影**：`system_model.py scene --apply --approved-by <人>` 從 charter／blueprint／build_loop 投影 25 節點／15 邊，節點 id 與 2D 模型逐字相同；同一 `model_digest`，`read_only=true`、`writer` 指向產生器。
- **桌面預覽**：`verification/generated/SPATIAL_PREVIEW.html` 單檔、固定 1600×900、inline SVG 等角投影；z 軸＝模型層級，容量／負載如實標 unknown，不加壓。
- **漂移防護**：`check` 把 scene 兩檔納入逐位元組比對（手改即紅），並核對 `read_only` 與節點 id 集合；缺檔時只警告（未建立不算 M4 出口）。
- **測試**：`test_system_model.py` 17→19 例（scene 只讀／id 對齊／unknown、手改 manifest 被抓）；`build_loop` 證據隨測試檔重新綁定，M2 仍 accepted=5/5。
- **里程碑 tag**：本 commit 打 annotated `v2.50.0` 與 `M4-spatial`；tag 訊息明寫「桌面預覽，visionOS 未做」。
- **邊界**：沒有 visionOS App／空間互動驗證；沒有 `capacity/load`；其餘 3 個 test_intent 仍 `planned`；既有 22 能力／8 模組宣告未納入。
- **驗證**：`finalize.sh` 十步全綠、`check.sh` 全綠、`spec_check release_tag` 命中 0、評估工具 M0–M4 `exit_met=true`。

## [2.49.0] - 2026-12-12

M3 診斷（owner 2026-12-12 在 Item 42 選「進 M3 診斷」）：先做可達性／孤端口／覆蓋缺口，**不加壓**——`capacity/load` 缺資料，如實標 unknown。

- **診斷工具**：`system_model.py diagnose --json`（唯讀、shadow，`ok=true` 只代表工具跑成功）。輸出 Reachability（goal→capability→module→test_intent→evidence）、孤端口、懸空 `realizes`／`test_intent`、終點模組、無能力／無測試的能力、無端口的模組、未綁模組的規則，以及 `unknowns.capacity/load=unknown`、`pressure_result=not_run`。
- **現況診斷**：`status=gaps_found`——孤端口 0、懸空 0；`terminal_modules=[MOD-VIEW]`、`unbound_rules=4`；**沒有把缺口抹成綠燈**。
- **出口證明**：在 temp 副本注入孤端口＋懸空 `realizes`＋懸空 `test_intent`，`check` 3/3 抓到、`diagnose` 的 `orphan_ports`／`dangling` 也抓到；工作樹零寫入。
- **門禁可見**：`check.sh` 的「系统模型（shadow）」階段加印 `[M3-DIAG]` 摘要（不新增階段、不影響退出碼）。
- **測試**：`test_system_model.py` 15→17 例（現況缺口如實標、注入故障被 diagnose 抓到）；`build_loop` 證據隨測試檔重新綁定，M2 仍 `accepted=5/5`。
- **里程碑 tag**：本 commit 打 annotated `v2.49.0` 與 `M3-sim`；tag 訊息明寫「診斷出口達成、加壓未做」。
- **邊界**：`capacity/load` 缺，沒有壓力模擬、沒有薄弱項加壓排名；`scene.manifest.json` 未做（M4）；既有 22 能力／8 模組宣告未納入。
- **驗證**：`finalize.sh` 十步全綠、`check.sh` 全綠、`spec_check release_tag` 命中 0、評估工具 M0/M1/M2/M3 全 `exit_met=true`。

## [2.48.0] - 2026-12-12

M2 施工閉環（owner 2026-12-12 在 Item 42 選「進 M2」）：取一條真實鏈「目標→能力→模組→測試→證據」做到全節點 accepted。

- **五節點鏈**：`GOAL-LEDGER-SYSTEM-TWIN-01` → `CAP-VIEW-GEN` → `MOD-VIEW` → `TI-03` → `EV-VIEW`，落在 `governance/system-model/build_loop.json`，以 `system-model-build-loop/1` 綁定同一 `model_digest`。
- **AI 施工**：`system_model.py build --apply --approved-by <人>` 由模型重新生成五張視圖（逐位元組等於既有產物），並為每個節點記錄**可重算的檔案摘要**（charter／blueprint／V1-V5-V7／測試檔），狀態轉 `executed`；不存第二份事實。
- **人審與驗收**：`accept --apply --approved-by <人>` 要求模型 `model_ok`、build_loop 摘要零漂移、五節點皆 `executed`；通過才轉 `accepted` 並記批准人／時間，重複 accept 拒絕。本切片的人審深度＝owner 的「進 M2」授權＋AI 逐位元組重生成 diff＋`check` 漂移判據；**不是全系統簽核**。
- **check 收緊**：build_loop 存在時納入 `check`，摘要失配／狀態非法／accepted 缺批准人皆紅；不存在時只警告（不影響 M1）。新增 3 例測試（全鏈 build→accept、摘要漂移擋驗收、缺批准人擋驗收），`test_system_model.py` 12→15 例。
- **里程碑 tag**：本 commit 打 annotated `v2.48.0` 與 `M2-build`；`M0-charter`／`M1-reviewed` checkpoint 與 `M1-done` 保留不刪。
- **邊界**：僅一條鏈 accepted；其餘 3 個 `test_intent` 仍 `planned`；MOD-VIEW 仍無 out／evidence 端口、規則未綁模組；無 `capacity/load`，不加壓；無 `scene.manifest.json`（M4 未做）。
- **驗證**：`finalize.sh` 十步全綠、`check.sh` 全綠、`spec_check release_tag` 命中 0、`system_model check build_loop.exit_met=true`、評估工具 M0/M1/M2 exit 全 true。

## [2.47.0] - 2026-12-12

M1 出口補足（owner 2026-12-12 在 Item 42 選「補 M1 出口」）：不再只是 checkpoint，M0／M1 出口判據實測通過。

- **M0 節點覆蓋**：`blueprint_design.json` 為 19 個圖節點（能力／模組／端口／規則／測試意圖）補上 `state`／`source_ref`／`metric`；`check` 現在對每個节点強制三欄，`source_ref` 只能解析到 `goal_charter.json` 的人批准路徑（`success_criteria.C1–C4`、`approval.approved_by`、`scope.out`），自指圖紙即紅。場景評估由 24 節點 15 缺欄位變成 **0 缺欄位**。
- **M1 三張專用視圖**：新增 `V1_CAPABILITY_COMPOSITION.html`、`V5_DATA_FLOW.html`、`V7_STATE.html`，連同既有立項圖／圖紙圖共五張單檔 HTML；固定 1600×900、inline SVG、外部連結 0。V5 如實標「終點模組 MOD-VIEW、證據端口 0、容量／負載 unknown 不加壓」。
- **model_digest 收緊**：改為 charter 與 design 的雙重摘要，任一模型變動都會讓視圖漂移；`check` 逐位元組比對五張圖（手改即紅），`views --apply` 只要求 `model_ok` 以便從漂移中重生。
- **測試**：`test_system_model.py` 8→12 例，新增缺欄位、模組自指、手改視圖、雙模型摘要四類負向證明。
- **里程碑 tag**：本 commit 打 `v2.47.0`（機器發版錨）與 `M1-done`（人讀里程碑）；`M0-charter`／`M1-reviewed` checkpoint 保留不刪，註解仍標「非出口」。
- **邊界**：`test_intents` 仍全 `planned`（M2 才轉 executed）；`capacity/load` 缺，不加壓；無 `scene.manifest.json`（M4 未做）；既有 22 能力／8 模組宣告未納入。
- **驗證**：`finalize.sh` 十步全綠、`check.sh` 全綠、`spec_check release_tag` 命中 0、`system_model check ok=True` 且五張圖零漂移；評估工具 `verification/milestone_eval.py` 顯示 M0/M1 exit_met=true。

## [2.46.0] - 2026-12-12

圖紙人審（`ai-inferred/draft` → `human-reviewed/reviewed`），owner 2026-12-12 拍板。這不是只翻旗標——審查過程找出並修掉三個真問題：

- **審前修正**：① 4 個能力的 `source_ref` 原自指圖紙或指向實作腳本，改指回立項判準 C1–C4（人批准的上游）；② 端口 `P-BP-OUT.provides` 原為 `CAP-VIEW-GEN`，與 `P-BP-IN.requires=CAP-BP-MODEL` 語意錯配，改為 `CAP-BP-MODEL`；③ `CAP-GAP-DIAG` 原無測試意圖，補 `TI-04`，並在 charter 補可量判準 C4「注入三類錯誤皆被抓到」。
- **工具強化**：`system_model.check` 新增三條機械判據——`source_ref` 自指、端口 provides/requires 語意錯配、`reviewed` 必須有 `review.reviewed_by`／`at`／`findings` 且不得仍標 `ai-inferred`；新增 `review --apply --approved-by <人> --note ...` 子命令（拒絕無批准人、拒絕檢查未過、拒絕重複審）。
- **審查記錄**：`blueprint_design.json.review` 記 5 條 findings（3 條修正＋2 條保留限制／待裁決），`reviewed_by=iczrac`、`charter_digest` 隨新 charter 重綁；兩張 HTML 由新 `model_digest` 重生成。
- **測試**：`test_system_model.py` 5→8 例（補端口語意錯配、source_ref 自指、review 流程）；修正測試自身缺點——review 測試原本會把 committed 圖紙改成 reviewed，已加 finally 還原，避免「測試說謊」汙染送出狀態。
- **邊界**：仍只覆蓋立項與圖紙；既有 22 能力／8 模組宣告未納入；`capacity/load` 缺，壓力模擬與 visionOS 不在本次範圍；`test_intents` 仍 `planned`，M2 才轉 executed。
- **驗證**：`finalize.sh` 十步全綠、`check.sh` 全綠、報告全數 passed、`load_errors=0`、`system_model check ok=True`。

## [2.45.0] - 2026-12-12

全域系統模型 M0/M1 第一版（owner 2026-12-12 授權「准，按 M0–M1 開工」，並限定「ledger 自身切片，先完成目標立項與圖紙設計繪製這前兩步，先不考慮現有組件」）。

- **立項模型**：`governance/system-model/goal_charter.json`（`goal-charter/1`）——問題、範圍（in/out）、三項假設、三條可量測驗收判準（各帶 `metric`／`target`／`how_to_measure`）、放棄條件、批准人。放棄條件已寫死：**若 `unsourced` 過半或兩張圖無法由同一模型重生成，就停止 M1**。
- **圖紙模型**：`governance/system-model/blueprint_design.json`（`blueprint-design/1`）——4 個能力、3 個模組群、4 個端口（in/out 型別配對）、4 條規則、3 個測試意圖；`goal_ref.digest` 綁到 charter 的正規化摘要；`provenance=ai-inferred`、`state=draft`，人尚未審。
- **工具**：`scripts/system_model.py` —— `check`（唯讀）、`bind --apply`（寫 goal_ref.digest）、`views --apply`（生成兩張單檔 HTML）。檢查包含必填欄位、判準可量測、id 唯一、`source_ref`、端口孤島／錯接、`realizes` 懸空、test_intent 懸空、`ai-inferred` 不得直接 approved。
- **視圖**：`verification/generated/GOAL_CHARTER.html`（立項圖）與 `BLUEPRINT_DESIGN.html`（圖紙設計圖），固定 1600×900 畫布、形狀與箭頭語意固定、附圖例；兩張都帶同一 `model_digest`，實測外部連結數 **0**、檔案 5.7K／6.2K。
- **門禁**：`check.sh` 新增「系统模型（shadow）」階段（只報告不阻斷）；`tests/tooling/test_system_model.py` 5 例全綠（含 digest 竄改、孤端口、ai-inferred 不得 approved、視圖重生成與無外部連結）。命令數 50→51，`guide_groups.py` 補分組，`CLI_GUIDE.html` 同步。
- **邊界**：**不碰既有 22 能力／8 模組宣告**、不寫帳本、不壓力模擬（`capacity/load` 缺）、不做 visionOS。模型仍須人審圖紙（`ai-inferred → reviewed`）。
- **驗證**：`finalize.sh` 十步全綠、`check.sh` 全綠、報告全數 passed、`load_errors=0`。

## [2.44.0] - 2026-12-12

修復 `gen_test_records.py` 的外科式 registry 改寫缺陷——v2.42.0 與 v2.43.0 各復現一次，每次升版都把 `governance/registry.json` 寫成無效 JSON（`Expecting ',' delimiter: line 32 column 11`），導致 S2／S5／S8 連紅、必須人工從 HEAD 還原。

- **根因**：`_patch_cap_block()` 把多行 `"test_records": [` 陣列改成單行時，沿用原收尾行的格式卻**丟掉尾逗號**；而 v2.42.0 起每個 cap 多了 `code`／`serves` 兩個鍵，`test_records` 不再是最後一個鍵，缺逗號立刻讓 JSON 失效。第二條路徑（在 `tests` 後面**新增** `test_records`）也有一樣的問題：插入行沒帶逗號就接著下一個鍵。
- **修法**：兩處都依照「原行／插入行後面是否還有鍵」決定是否補逗號；其餘文字不改，仍維持「外科式改寫、不重排 registry」的原本設計。
- **回歸測試**：`tests/core/test_gen_test_records.py` 新增 `RegistryTextPatchTest` 兩例（改寫多行陣列後面有 `code`、在 `tests` 後插入後面有 `code`）。先讓兩例紅（`JSONDecodeError: line 6/7 column 11`），修完後綠——與真實故障同一個錯。
- **端到端驗證**：在暫存 repo 升級到 2.44.0 並執行 `upgrade apply`，registry JSON 有效且與原檔零差異；再把一筆 `test_records` 改成假路徑後跑 `gen_test_records --update-registry`，改回正確宣告後 registry **仍有效**。
- **邊界**：只改 `scripts/gen_test_records.py` 與測試；未改 registry 內容、未改其他產生器。`templates/` 沒有這支的副本（TOOLING 七件不含它），不需要 `upgrade` 同步。
- **驗證**：`finalize.sh` 十步全綠（升版後 S2 不再壞 registry）；`check.sh` 全綠；報告 1542/1544+2 例＝1546、`load_errors=0`。

## [2.43.0] - 2026-12-12

A2 統一信封的第一增量（owner 2026-12-12 選「先補 authority/content_digest/status，缺的標 missing」）。**本版只建立旁掛描述層，產物本身尚未內嵌信封**；探針不接門禁。

- **schema**：新增 `ledger-artifact/1` 的實作於 `scripts/artifact_envelope.py`。`content_digest = sha256(canonical-json(payload))`（鍵排序、無空白、UTF-8），`strip_envelope()` 明確排除 `generated_at` 與信封欄位——對應終態 §4.5 的第一條規則。
- **描述檔**：`governance/artifact_envelopes.json` 登錄 4 個代表性產物（`ONTOLOGY.json`／`BLUEPRINT_GRAPH.json`／`EVIDENCE_LEDGER.json`／`test_report.json`），全部 `authority=derived`、`status=missing`。`status` 一律留 `missing`，因為終態要求它由 M5 複核器計算、產生者不得自填；`inputs` 缺的也如實寫 `missing`，不補造。
- **命令**：`artifact_envelope check --json`（唯讀、退出碼恆 0）逐檔重算並比對 `content_digest`；`emit` 只列重算值不落盤。`ledger_cli/guide_groups.py` 納入「校驗門禁」分組（fail-closed：新命令沒分組會讓指南生成紅，本次踩過並修好）。命令數 49→50。
- **負向實測**：在暫存目錄把 `ONTOLOGY.json` 的宣告 digest 改成 40 個 0，`check` 正確顯示 `DRIFT` 且**退出碼仍為 0**（shadow，不阻擋）；還原後 4/4 `OK`。
- **重算**：版本升 2.43.0 使 `test_report.json` 的 `method_version` 改變，描述檔 digest 隨之重算（ONTOLOGY 不變、另三檔更新）；最終 4/4 `match=true`。
- **再次踩到 `upgrade apply` 的文字補插缺陷**：升版後 S2 執行 `upgrade apply`，又把 `governance/registry.json` 寫成缺逗號的無效 JSON（`Expecting ',' delimiter: line 32 column 11`），S2／S5／S8 連紅。從 HEAD 還原 registry 即可（v2.42.0 的 8 模組與顯式 `code` 都在），這是**第二次**復現，已列為工具缺陷待修。
- **邊界**：未改任何產生器、未在產物內嵌信封、未接 `rebuild_all` 門禁、status 未由 M5 計算。下一步才做「內嵌＋接鏈」。
- **驗證**：`finalize.sh` 十步全綠；`check.sh` 全綠（34 條 32 pass + 2 na + 0 fail）；報告 `overall=pass`、1542/1544 passed、`load_errors=0`；`artifact_envelope check` 4/4 OK。

## [2.42.0] - 2026-12-12

架构收斂第一步（A3）：把 registry 的 modules 從 1 個 `GOV` 擴為 8 個終態角色 M1–M8，採**宣告式歸屬、不搬檔**；同步新增 A1 只讀陰影探針，不阻擋任何寫入。owner 2026-12-12 拍板「當作 2.42.0 的資料變更」「A1 先 shadow 觀察一陣」。

- **模組宣告**：`governance/registry.json` 的 `modules` 由 1 個（`GOV`，22 caps）改為 8 個（M1 權威源存取／M2 本體引擎／M3 藍圖生成器／M4 追溯引擎／M5 複核器／M6 記憶引擎／M7 迭代編排／M8 消費接口）。22 個能力碼以新增的 `caps[].code` **顯式釘死**，與 v2.41.0 的集合逐字相同（實測比對 `registry_codec.iter_caps()` 新舊 22 碼一致）；`impl`／`tests`／`test_records` 路徑完全未動。每個 cap 另加 `serves[]` 宣告跨角色次要歸屬，主歸屬＝所在 module。
- **如實留空的兩個角色**：**M2 本體引擎 0 caps、M4 追溯引擎 0 caps**——現有 22 個能力沒有一個以這兩個角色為主歸屬。`MODULE_MAP.md` 現在 8 列，兩列明寫「（无）」；這是架構缺口的誠實呈現，不硬塞能力進去。
- **寫入閘門陰影探針（A1）**：新增 `scripts/write_gate_shadow.py`（只讀、`--json`、退出碼恆 0、**不接門禁**）。靜態掃描 7 個目錄的帳本寫入呼叫，初判 gated／bypass／gate-impl。基線：`gated=3`、`bypass=8`、`gate-impl=1`；bypass 明確包含 `scripts/ledger_decide.py`（無批准人／無審計／不同步看板／非原子）。探針自述「heuristic 判讀，命中不代表已證實寫入」，需人工覆核後才會升級成擋門禁的檢查。
- **CLI 同步**：`gen_cli_manifest` 命令數 48→49；`ledger_cli/guide_groups.py` 把新命令放進「校驗門禁」組（fail-closed 分組若不補，指南生成會紅——本次踩過並修好）；`CLI_GUIDE.html` 同步。
- **邊界**：未搬任何檔案；`templates/` 與 `governance/` 7 檔雙副本仍由 `upgrade` S2 同步，視為部署機制不是第九角色；`tests/MODULES.json` 的 7 個**測試架構模組**是另一套概念，不與此處的治理角色混用。
- **驗證**：`finalize.sh` 十步全綠；報告 `overall=pass`、1542/1544 passed、2 skipped、`load_errors=0`；`check.sh` 34 條不變量 32 pass + 2 na + 0 fail；能力碼集合比對一致。

## [2.41.0] - 2026-12-12

把 ODSD 空间路线图（`docs/plans/ODSD_SPATIAL_ROADMAP.md`）的 P1–P4 从工作树收进版控，并让账本第七轴与派生物重新同代。此前 P1–P4 已实作但 27 档未提交、4 个提交未推送，账本 `ontology_digest` 停在上一版（`dcfc67fe…`）而工作树重算为 `2f8448bf…`——正是 `docs/37` 警告的「检查全绿、打开却是旧数字」。

- **领域事实源（P1）**：`scripts/domain_check.py`（只读校验）、`examples/demo-shop/domain/DOMAIN_MODEL.json`；`file_layout.py` 把 `domain/` 登记为 on-demand 事实源，`docs/15` 里「路径共 37 条」「registry 是唯一手写清单」两句过期描述已改。
- **蓝图接领域（P2）**：`blueprint/graph.py` 在有领域模型时增加 `domain` 节点与 `realizes` 边；新增 `blueprint/views.py`（C4 切片 context/container/component）与 `blueprint/rows.py`（七行里的接口行与行为行）；`rebuild_all` 新增 S8 在领域模型存在时跑 `views --check`。
- **补标缺三行（P3）**：`contracts/` 与 `behavior/` 入库；`rows` 只在两目录都有合法 JSON 时写 `interface.json` / `behavior.json`，事件与实体须已在领域模型声明；规则决策行只看账本 `entries.status`，demo-shop 无 `proposed`/`decided` 故如实标 `missing`。
- **合成本体（P4）**：`ontology.py` 的 `domain_projection` 只读领域模型，对账 `entity_type_collision` / `unknown_realized_by` 两类硬冲突；`unrealized_capability_domain` 只命名、不打红；结果不写入账本第七轴。
- **同代收束**：`scripts/ontology.py build --apply --approved-by iczrac` 重算投影，账本 `governance_meta.ontology_digest` 由 `dcfc67fe…` 更新为 `2f8448bf…`、`last_updated` 更新为 2026-12-12；`docs/15` 经 `doc_lifecycle batch-owner` + `batch-rebind`（批次 `A4-rebind-2410`，签名 iczrac）重绑 `source_hash=6e7ede07…`，只消除机械 suspect，不写 current/verified/covers/status。
- **产证**：`finalize.sh` 十步全绿——`rebuild_all`（S3 产证 1542/1544 passed、2 skipped；护栏 34 条 32 pass + 2 na + 0 fail）、`rebuild_docs --with-blueprint --force`、`build_system_board`、`gen_cli_manifest`（48 条命令）、`gen_cli_guide`、四条 `--check` 归零。**注意**：本次产证环境为 Python 3.11.18（上一版为 3.13.12）；`python3` 若解析到 3.9.x，`tests/adoption/test_bootstrap.py` 与 `tests/core/test_evidence_strength.py` 会因 PEP 604 注解无法导入而使报告 `load_errors` 非空、`overall=fail`。
- **边界**：不改 registry 数据形状、不改账本契约、不写能力等级、不把领域对账摘要写进第七轴、不建 `spatial-bridge/`；P5 空间通路与 P6 执行层未打开。`tests/fixtures/doc-sourcehash-rebind-A1-suspect19.json` 的 `docs/15` 摘要随本次重绑同步更新。

## [2.40.0] - 2026-12-08

把 v2.39.0 的两处原子收尾工具缺陷回填进 ledger 的反向回流层，补齐「发现→triage→回归测试」闭环——此前只就地改脚本、写注释与发版文档，未进 `observations.jsonl`，工具层零测试覆盖。

- **观察登记**：新增 2 条 observation（`OBS-1e03fc930c3f` / `OBS-2ae54522193e`），用权威 `make_obs` 确定性生成、append-only 幂等合并（不跑 `export --target .` 避免 dogfood 噪音污染观察包）；经 `ledger_feedback triage --apply --approved-by iczrac` 收敛为 regression，`artifact_ref` 指向回归测试类。
- **回归测试**：新增 `tests/meta/test_finalize_guard.py`（9 条），静态锁 finalize 的 CLI 双派生链接线与四链 `--check` 顺序、行为负向证明版本锚守卫「同代跳过 / 落后触发 / 缺报告 fail-closed」；登记进 `tests/MODULES.json` meta 模块，先入 index 再产证。
- **边界**：不改 finalize.sh 行为（v2.39.0 已就地修复），只补可复算的保护网；不碰 ledger 契约、不改任何被治理目标项目。版本锚、CHANGELOG、RELEASE_CHECKLIST 与全部派生物同 commit 收口。

## [2.39.0] - 2026-12-08

补齐原子收尾脚本的最后两条派生链：上一版 CLI 清单与上手指南不在 `finalize.sh` 覆盖范围，升版后仍需手动重生成——本版把二者纳入同一原子入口。

- **四链归零**：`scripts/finalize.sh` 从 6 步扩到 10 步——在 `rebuild_all` 之后、`git add` 之前补 `gen_cli_manifest.py --target .` 与 `gen_cli_guide.py --target .` 重算，并补两者 `--check` 归零；顺序固定为「全链产证 → 派生文档 → 看板 → 清单重算 → 指南重算 → 四链 `--check` → 暂存」，任一环非 0 即中止且不暂存。
- **依赖顺序**：清单从 `scripts/*.py` + `governance/*.py` 的 AST 与 `upgrade.py METHOD_VERSION` 派生、指南又从清单与各命令 `--help` 派生，故排在 `rebuild_all`（S2 升级改写治理副本）之后重算；`rebuild_docs --check` 不覆盖 `CLI_GUIDE.html`，故清单/指南各自显式归零，不借派生链 A 的绿灯。
- **版本锚守卫（幂等）**：S3 的「跳过」判据只看 `tests/**` 摘要、不看版本；升版只改 `METHOD_VERSION` 而 tests 未变时 S3 被跳过，报告 `method_version` 停在旧版、`stage_tests` 判红（v2.38.0 踩过）。在 `rebuild_all` 后加守卫：比对报告 `method_version` 与 `acceptance.constants()['version']`，同代零操作，落后才强制 `--stages S3 --force` 重跑。本次发版即靠它暴露并刷新了停留在 2.38.0 的报告。
- **边界**：仍是独立 shell，不进 `cli_manifest`、不改 ledger 契约、不动被治理目标项目；路径由脚本位置推导，跨机可拷贝。CHANGELOG、RELEASE_CHECKLIST、版本锚与全部派生物同 commit 收口。

## [2.38.0] - 2026-12-08

落地「验证耗时优化」提案 C：把提交前的派生归零与暂存收成单一原子入口，消除「提交 → 发现派生漂移 → 补提交」的返工。

- **原子收尾**：新增 `scripts/finalize.sh`（独立 shell，不进 `cli_manifest`、不触发 installable_digest），固定顺序 `rebuild_all → rebuild_docs --with-blueprint --force → build_system_board build --apply → rebuild_docs --check → rebuild_all --check → git add -A`；任一步非 0 即中止且不暂存。路径由脚本位置推导，无硬编码用户名，跨机可拷贝。
- **顺序修正**：两条 `--check` 排在 `git add` 之前（原提案把 `git add` 排在 check 前，与「任一步非 0 即不暂存」自相矛盾），全绿才暂存。
- **提案 B 暂缓**：709s 经核实是 S3 产证重跑而非重绑两遍，秒级收益不值一次发版级改动；提案文件已按 Ed 复核修正四处（版本失效、归因、S0 只读契约、C 顺序）。
- **边界**：不碰 ledger 契约（PASS 语义／证据格式／写入边界不变）；不改任何被治理目标项目；提案 A（`run-long.sh`）属本地运维层不进仓。

## [2.37.0] - 2026-12-08

把反向回流 triage 留下的发版级处方一次落地：10 条真实摩擦全部四产物收敛，A1/A2 已在 v2.36.1 前序提交修复，本版处理 A3/B1–B7 中可机械收敛的部分。

- **零新增账本事实源**：`resolve_test_report()` 给测试报告一个显式默认路径（`<root>/governance/test_report.json`）与 fail-closed 显式参数，`--check` 与生成器共用同一路径解析；`registry.evidence_source_dirs` 成为证据绑定目录的单一声明点，优先级 registry > `--source-dir` > 自动探测，声明目录不存在即 fail-closed，旧项目无字段时行为不变。
- **升级链纠偏**：POST_UPGRADE 第 1 步从写死 `--dir tests` 改为枚举 `tests` + `projects/*/tests`，交给 `parse_test_dirs` 解析；仍严格 19 步。第 32 条不变量在消费端拦截 0 用例报告，与产出端 fail-closed 双端闭合。
- **测试记录迁移**：`gen_test_records.py` 识别旧手写路径为生成器路径别名，`upgrade.py` 新增需 `--approved-by` 的 M10 外科式迁移；只在新路径文件已存在时收敛，不重排 registry。
- **不变量语义**：同源候选键纳入 `root_cause.signature`（无 signature 维持旧口径）；测试记录 NA 分出「声明了测试但报告未覆盖」并给出 closure/triage_hint；未入库文件明确提示 `git add`；均只改 detail 语义，不新增不变量条数。
- **复验**：16 条新回归 + 既有 lesson/test_record/upgrade/acceptance 测试通过；全链、派生、看板、CLI 指南重算归零；`feedback_closed=15`。

## [2.36.0] - 2026-12-06

按「首次打开看板的陌生人」视角优化工作台可读性，只改叙述呈现，不改任何计算口径或账本事实。

- **第一性原理**：同一个页面出现三个都叫「健康度」的数字（工作侧 74 / work_health 84 / 综合 95），旧版只在图例写扣分公式，读者会把两套不同算法当成同一个数的前后不一致。本版把两套口径并列说清：工作侧是扣分制、综合是五维加权，各自回答不同问题，明确「不要相加或互相比大小」。
- **使用体验**：新增「怎么读这一页」说明区，用账本真实字段叙述数据来源与条目数（不是硬编码结论）；健康度五维英文键改为中文名（证据新鲜度 / 测试通过率 / 待裁决积压 / 已验证覆盖 / 工作健康度），英文键缩为副行、原 detail 保留供核对；公式与 `declared` / `verified` / `L0–L5` 名词解释收进 `details`，默认收起；统计卡「项目健康度」正名为「工作侧健康度」，「绑定测试用例」悬浮说明通过 / 跳过 / 失败拆分；信托条英文 `verified` 改「已验证覆盖」、哈希改「数据快照」，各加悬浮释义。
- **机器判据**：`HEALTH_LABELS` / `HEALTH_DESC` 与 `STATUS` / `W_STATUS` 同层，只做展示映射，不进本体、不进账本；`recomputeHealth()` 的权重与扣分公式、`HEALTH_WEIGHTS`、`deriveAnalytics()` 全部未动；`VISUAL_NEEDLES` / `WORKBENCH_NEEDLES` / `GOAL_WINDOW_NEEDLES` 三组锚点逐项核对无缺；模板 JS `node --check` 通过。
- **统一 CLI 上手化**：新增 `scripts/gen_cli_guide.py` → `verification/generated/CLI_GUIDE.html`，从 `cli_manifest.json`（含本生成器，47 条命令）+ 47/47 真实 `--help` 派生六区单页说明书（速览 / 选路 / 闭环 / 命令黄页 / 避坑 / 权威源）。`ledger --help` 加三步引导；`ledger --list` 按 8 组场景展示（映射与 HTML 共用 `ledger_cli/guide_groups.py`）；未知命令唯一后缀提示（`verify_ledger` → `governance_verify_ledger`），不引入命令别名、不新增账本事实源。
- **复算纪律**：说明书钉 `COLUMNS` / `LC_ALL` / `PYTHONDONTWRITEBYTECODE`，并对 help 中的运行时绝对路径（argparse 折行的 `default=Path`）做归一化，禁止本机磁盘名写入生成物；`--check` 内存渲染逐字节比对；新增 `tests/tooling/test_cli_guide.py` 11 条断言（双射分组 / 46 唯一卡片 / 漂移判红 / 无绝对路径 / 静态边界）；`check.sh` 加 `stage_cli_guide`（在 shadow 之前）；`file_layout.py` 登记 NOT_IN_TARGET；四份 `goal_window.py` 同步 `CLI_GUIDE` 视图标签且逐字节一致。
- **边界**：零新增账本事实源；说明区的每个数字都从 `VIEW_DATA` / `recomputeHealth()` 派生，不写死结论、不替人下判断；看板仍是只读投影，不手改生成物。

## [2.35.0] - 2026-12-04

按 v2.34.0 试用评估的纠偏结论，修正架构视图「名不副实」与其余 P1/P2；三层名称与数据来源如实化。

- **第一性原理**：图不能把「意图声明的愿望」画成「系统实有的事实」。v2.34.0 第②层取自 `intent.blueprints` 的四张规划蓝图，系统其实已有 7 张 `docs/generated/*.html`；把愿望当实现，是叙述层伪装事实层。本版第②层改投影实存文件清单，层间不再画不连节点的装饰箭头（避免被读成依赖边），并撤回「C4 / 目的—实现架构图」的不实定位，正名为「目标对齐架构视图」。
- **使用体验**：第②层 7 张实有图节点点击打开真实 HTML；③层 0 事件版本不再画空框；搜索态目标卡片被过滤时点击自动清搜索并如实提示，不再静默无反应；③层超 6 列给出「另有 N 列未显示」明示。
- **机器判据**：`goal_window.py` 新增 `views_projection()`（只读扫描 `docs/generated/*.html` 的实存文件名清单、固定显示名映射、确定性排序），不嵌图内容 sha256——图在 S8 生成、看板 GOAL_WINDOW 在 S5 注入，嵌摘要会引入「摘要→重嵌→生成器再跑」永不收敛漂移；`_semver_key` 按 SemVer 把预发布段排在同名正式版之前；新增 3 条自举回归（预发布序 / 实存视图 / 旧 bad-seq 容错）。`GOAL_WINDOW_NEEDLES` 绑定 `data-view-path` 与 `window.open(new URL(` 到 Python 载体；四份 goal_window.py 逐字节一致。
- **边界**：三层仍是既有数据的只读投影，零新增账本事实源；第②层只证明「文件真实存在」，不主张图内容正确或已审；`intent.blueprints` 保留为设计意图对照，不再冒充实现。

## [2.34.0] - 2026-12-04

把 v2.33.0 的「版本轨迹图」重做为「目的—实现架构图」，并修复试用评估发现的 P0 正确性与 P1 可读性缺陷。

- **架构图化**：从一维时间轴改为「① 目的（意图/目标/判据）→ ② 实现方案（intent 蓝图定义的四张图系）→ ③ 落地追踪（有事件的版本列）」三层结构，层间箭头连接、节点全部可下钻。一张图同时回答「为什么做 / 怎么实现 / 哪个版本落地」；所有节点来自既有 GOAL_WINDOW 投影，零新增账本事实源。
- **P0 修复（版本轴语义序）**：`goal_window.py` 版本排序原按 `(date, version字符串)` 字典序，同日多版本倒流（11-20 当天 2.9.0~2.13.0 排成 2.10→2.13→2.3→…→2.9），事件贴到字典序末位 2.9.0 而非语义最新 2.13.0；改 `_semver_key` 语义序，补 `at=11-20` 同类回归断言。此前 5 条真实事件落在单版本日恰好避开，属潜伏错误。
- **P1 修复（可读性）**：旧图 `gwHit` 空查询恒 true 致 61 节点全平铺、间距小于圆直径而重叠；新图只画有事件的版本 + 首尾锚点，事件竖排分列，彻底消除重叠与配图框遮挡。
- **P2 修复**：审计 seq 非数字容错（`_seq_num`），补边界回归测试。
- **复验**：P0/P2 回归单测通过；Chrome headless 实渲染确认三层清晰可读、无重叠遮挡。

## [2.33.0] - 2026-12-04

目标对齐窗口增加「版本轨迹图」：把目标审计事件按时间戳贴到 CHANGELOG 版本轴，与事实配图同屏下钻。

- **第一性原理**：目标「怎么随时间变」不能靠散落的文字列表去脑补。事件（create / propose / approve-change / advance / achieve）与版本（CHANGELOG）都是既有事实，按时间就近贴到同一坐标即可回答「哪个版本前后目标发生了什么」，无需新增账本事实源。
- **使用体验**：在「目标对齐」页顶部六步导航加「版本轨迹图」锚点；SVG 图上事件点按动作分道、点击下钻到原始意图 / 决策链 / 当前目标；右上角事实配图只引用目标 id 与判据/审计计数。图注明确「时间相邻不等于因果断言」。
- **机器判据**：`goal_window.py` 增加纯函数 `timeline_projection()`（只读、确定性、事件按时间排序），`GOAL_WINDOW.timeline` 由自举测试逐字节复算；`GOAL_WINDOW_NEEDLES` 绑定 `gw-track` 渲染实现到 Python 载体。
- **边界**：贴轴只是时间映射，不推断因果、不改账本、不写第二事实源；事件早于首个版本时如实留空，不强行挂靠；配图不生成新结论。

## [2.32.0] - 2026-12-04

新增「目标对齐窗口」：把项目原始意图、设计基线、目标编排、决策链与版本轨迹串成一条只读时间线。

- **第一性原理**：「项目当初为什么做、后来怎么调整」不能靠人记。信息分散在 `intent.json`、设计基线、`goals/proposals/audit`、决策链与 `CHANGELOG.md` 时，看板再漂亮也回答不了回顾问题；把多源事实投影到同一窗口，且每个来源带路径与 sha256，才能既可读又可复算。派生判断（描述/判据/方向锁是否与 intent 一致）只比较已有事实，不写第二账本。
- **使用体验**：主导航加「目标对齐」页签，顶部五步锚点可直接跳转；对齐检查绿/红一眼可见；长内容（复述、判据、提议理由、审计、决策依据、全部版本）用 `details` 渐进披露；搜索跨五段过滤，窄屏沿用自动换行导航，不引入左右滑动。
- **机器判据**：新增 `scripts/goal_window.py` 纯函数投影与第三数据段 `GOAL_WINDOW`；`board_contract` 归一化该段骨架摘要，并在自举测试里逐字节比对投影结果。`GOAL_WINDOW_NEEDLES` 把视图契约绑定到 Python 载体，避免「只写在模板里没人验」。
- **边界**：不改 `intent.json`、设计基线、账本事实与历史决策；不手改看板 HTML；缺失来源如实标 `exists=false`，不补造内容。

## [2.31.0] - 2026-12-04

发版 v2.31.0：把 v2.30.0 之后累积的产证口径、文档债、CLI 清单化与 CI 分层一并发出。

三处「自证失真」修正（基线 v2.30.0）：

- **第一性原理**：门禁显示的每个数字都必须从被描述的那个事实源派生。一旦人抄写数字，抄写点就成了第二事实源；事实源变了而抄写点没变，门禁依然全绿——这种「看着自洽其实撒谎」比没有门禁更危险。同理，测试结论必须绑定环境指纹：没有 Python / OS / git sha / 依赖清单的报告，无法判断「同一份报告」来自何处。
- **实测代价**：不变量条数在 commit `1f61258` 由 32 增至 34 时只改了 `docs/08` 的标题与末节，check.sh 五处、`docs/08` 正文与 `evidence_strength` 文档字符串全部漏改；修前 `literal_drift` 命中 **0/129**（词表只认紧跟「不变量」三字、扫描范围不含 check.sh 与子目录技能），扩面后在同一份旧文本上实测命中 **10** 处。干净 clone 首次跑全量测试，12 个「零写入」用例被导入生成的 `__pycache__/*.pyc` 误判为红，另有 3 条因检出目录名变化而假红；本机全量测试实跑 **816 秒**、门禁全量 36.42 秒 / 84 个 PASS。新增固定种子抽样重跑以换取「报告不会永远正确」，代价是门禁多跑一批用例（条数可用 `LEDGER_SAMPLE_TESTS` 调整）。
- **不变量条数唯一派生**：check.sh 启动时从 `acceptance.constants()` 取条数并用于阶段表短名与全部文案；docs/08、CONTRIBUTING、相关文档与技能说明不再抄数，改引用派生点。literal_drift 词表纳入「三态不变量 / 护栏 / 检查」及语境词，扫描范围纳入 `scripts/check.sh` 与 `skills/**/SKILL.md`；新增 9 条负向测试，篡改任一处为 33 必须点名文件与行号。
- **测试自密封**：快照排除 `__pycache__` / `.pytest_cache` / `*.pyc`，`run_tests.py` 在入口设置 `sys.dont_write_bytecode` 并向子进程传递；dogfood 看板路径改为显式取实际存在的看板，platform_contract 的 slug 断言改用注入夹具，`tests/MODULES.json` 随之同步。新增连跑两次结果一致的回归。
- **全绿新定义与抽样**：报告新增 `env` / `generated_at` / `method_version`；门禁三判据为「报告与源码摘要一致 + 报告 itself 全绿 + 环境指纹匹配」，git sha 仅作溯源、不要求等于当前 HEAD；按可复现种子抽样重跑默认 50 条。docs/08 与 README 同步口径。
- **边界**：未改 registry 条目、未把文档批量置 current、未填 stale_after 占位值、未改 feedback/；文档债只给方案待人工批准。

方案 A（owner 按目录批次批准，人工拍板后执行）：

- **第一性原理**：owner 是「谁负责」的声明，不是「已核验」的背书；两者写进同一个字段，就等于用一次批量操作伪造了 44 篇文档的信任。因此新增 `batch-owner` 写入口只允许写 owner/role（与真实审阅日），结构性地拒绝 status/verified/source_hash/covers 字段；未登记文档按 draft 登记，24 篇 suspect 原样保留，current 计数恒为 0。
- **实测代价**：三批 44 篇（A1 根文档 38 / A2 派生 5 / A3 现场记录 1）各留一份逐篇 sha256 规格与签名理由进历史链；执行前门禁 orphan=28 / obligation_missing=70 / stale_unknown=42 / suspect=24，执行后 orphan=26 / obligation_missing=31 / stale_unknown=5 / suspect=24。剩余 26 篇孤儿为 `docs/test_records/*` 与 4 篇派生，属决策②范围，未在本次批量置 current 或填占位日期；8 条新增测试锁定 fail-closed 与幂等。

统一 CLI 与机读清单（第 1 层 + 第 2 层）：

- **第一性原理**：命令清单若靠人抄，就与硬编码不变量同一失败模式；唯一事实源必须能从权威源逐字节派生，dispatcher 只是薄壳，不重写治理逻辑。
- **第 1 层**：`gen_cli_manifest.py` 从 `scripts/*.py` 与 `governance/*.py` 的 AST 派生 `cli_manifest.json`，登记命令、`--json` 支持与写盘/只读语义；`check.sh` 新增一致性阶段，清单漂移即 fail。
- **第 2 层**：`ledger_cli/` + `./ledger` 按清单透传参数与退出码，禁止 import 领域模块；新增密封测试锁住 wrapper parity、help 与静态领域导入门禁。
- **边界**：第 3 层 pip 打包与 MCP 不在本版范围。

看板导航与 CI 产证：

- **导航体验**：标签改为自动换行的网格，溢出视图收进「更多」下拉，支持点选/外部点击/Esc 收起；不再要求左右滑动。
- **CI 分层**：`evidence` 单版本在 CI 内强制重算报告后跑完整门禁，`matrix` 多版本只跑 `--fast`；所有 checkout 取完整历史，`release_tag` 判据不再被浅克隆误伤。
- **证据强度跨仓口径**：共享测试档支持消除 julia 侧假红；看板影子诊断常态可见；源码侧防复发断言接入门禁。

## [2.30.0] - 2026-12-01

派生物同代纪律（图系 + 确认门 + 全链重算入口 + 证据强度）：

- **根因**：`blueprint/` / `evidence/` / `planner/` 三个新工具包在 `scripts/`、`templates/`、`governance/` 里的 `import` 引用数**全是 0**——质量很高（都已入账 L5·verified），但不在任何默认工作流里；6 张图**从来不在任何重算阶段里**，事实源变了它们悄悄过期，而 `rebuild_all --check` 全绿。这是本方法论最怕的一类事故：**看着自洽，其实撒谎**。
- **判据**：新增 `docs/37-派生物同代与图系判据.md`——五条判据（派生物同代一律内容相等不认 mtime；派生物必须被重算链覆盖；账本写入即同步看板；未入库的测试文件会静默降级证据分层须先提交再跑全链；图系的四图位与七行 + 三条诚实边界）。
- **S8 图纸派生阶段**（S6 之后、S7 之前）：判据 = 每张图的模型 digest 必须出现在对应 HTML 里。实测：账本 tier 回正后 6 张图里 **5 张**过期而 `--check` 全绿；现在改账本后 `--check` 能任一指出过期图。
- **看板同步收敛**（`scripts/board_embed.py`）：生成器与 `planner work-items --apply` 共用同一实现。此前待办落账只写账本不写看板 → 产证必红 → 全链要跑**两遍**才绿；现在落账即同步，**一次**就够。
- **未入库守卫**（S3 产证前）：未入库的**测试**文件会被产证绑进报告 inputs，而生成器按 `git ls-files` 判定路径全集 → 报告不可复现 → **全部 tier 保守降级为 declared**，而降级后「账本 == 重算」→ 入口在证据分层已变差时**仍报绿**。实测：新测试文件产证后 39 秒才提交 → tier 全线掉级。现提前拦住并给可执行提示。
- **发版型决策走上正规通道**：新增 `ledger_decide.decide_release`（scope=METHOD、不绑 `next_queue` 能力码、落地即 `done`）与网关动作 `decide-release`（单写者 + CAS + 人批准 + 审计链）。既有 13 条发版决策历史上**全部是手工写进账本的**（git diff 里就是 `+ "id": "D-014"`），绕过纪律。
- **证据强度诊断**定位三个名不副实的 L5 绿灯（`BOARD.11` / `VISUAL.12` / `WORKBENCH.13` 共用同一对实现与测试文件，三份 L4 记录除标题外逐字相同）。已全部进入账本待办（`unplanned_failures` 3 → 0），并把 `confirm_owner` 待办严重度从 `low` 修正为 `high`（归属被冒领 = L5 绿灯是假的，与缺文件/重取证据同级）。
- **证据图红灯清单改为始终显示**：红灯进待办后从「迭代入口」变「红灯已被跟踪」，但不能从页面消失——否则页面从「有 3 个问题」变成「没问题」。
- **图系**：四图位（目标图 / 架构地图 / 证据图 / 工作图）+ 七行对象维度（架构 / 模块 / 数据流 / 接口契约 / 行为时序 / 规则决策 / 本体）+ 四状态列。模块行与数据流行四列齐全、本体行覆盖现状与影响；接口契约 / 行为时序 / 规则决策三行**如实标缺**（缺事实源，不硬凑空图）。新增图系总览页 `verification/generated/BLUEPRINT_INDEX.html`（数据驱动，计数取自各图自己的模型）。
- **版本**：本次一并发出此前累积未发的 11-25 变更（下列各节原为 `[Unreleased]`），并升 `METHOD_VERSION` 2.29.0 → 2.30.0；`spec_check.json` 的 `version.canonical` 同步 2.30.0。目标判据 c2（`method_version ≥ 2.30.0`，人已点头锁定）随之达成。

C6 假绿修正 + 判据补洞 + ledger-guard 失步修正（本节变更随 v2.30.0 一并发出）：

- **C6 根因**：`templates/verify_ledger.py` 的看板检查只有一条分支——`add("board_embed_synced", True, "未提供看板，跳过")`。`ok=True` ⇒ status=pass，于是两种完全不同的情况都被记成「通过」：没有看板的老项目（应 na）与**显式指定看板路径却找不到**（应 fail）。后者就是假绿：门禁传错看板路径照样报绿，并掩盖了看板改名引入的一处真实回归。
- **C6 修复**：`verify()` 新增 `board_specified` 参数，`main()` 把「CLI 是否显式给了 `--board`」与「默认解析到的看板」分开传；三态语义——看板存在 → pass（照常校验 EMBED）；显式指定却不存在 → fail（「看板文件不存在：<path>」）；未指定且没有可用看板 → na（合法未启用，**不计入 pass 也不计入 fail**）。老项目无看板不会由 na 转 fail，批量阻断不发生；主仓自校验（`stage_verify_main` 不传 `--board`）仍经默认解析校验看板 EMBED，覆盖不丢。31 条不变量条数与 id 集合不变。
- **A 判据补洞**：`scripts/acceptance.py` 的 `SCAN_GLOBS` 纳入 `CONTRIBUTING.md` 与 `RELEASE_CHECKLIST.md`；词表新增 `FRACTION_TOKEN`（「N/N」形式，**分母是总数**），语境闸门限定「不变量 / verify / 校验 / 检查」，覆盖率（20/47）、单测数（476/476）、规模预算（50 / 100 / 50 / 3）、序号（第 28/29 条）一律不比对；发布日志按 `##` 二级标题分节做**小节级历史豁免**（标题带版本号/日期即「当时」的口径），不是整文件豁免。
- **D 真失步**：`skills/ledger-guard/SKILL.md` 同一文件 L40 写「31 条不变量」、L49 写「18/18」——自相矛盾。L49 改为「31（30 pass + 1 na）」，与 L40 一致；显式分解补上 `--only-doc-lifecycle`（原只列 `--only-idempotence`）。按 Ed 拍板 #3，`--fast` **未**写入该技能文件（只记在 `CONTRIBUTING.md`）。
- **顺带修正的同类漂移**：新检测器点名三处与 D 同类的陈旧总数——`skills/ledger-guard/SKILL.md`（18/18）、`experts/evidence-auditor/EXPERT.md`（不变量 21/21 ×2）、`experts/loop-executor/EXPERT.md`（校验 21/21）——后两处改为 30/31（主仓实测 30 pass + 1 na / 31 条）。不改则 literal_drift 必红；不改就等于把同类漂移留在原地复发。
- **负向证明**：`tests/core/test_board_tristate.py` 6 条（显式缺失 → fail 且 `--strict` 退出码 1；无看板 → na；na 既不计入 pass 也不计入 fail；看板存在仍 pass；默认解析到的看板仍被校验）；`tests/meta/test_acceptance_fraction.py` 10 条（陈旧总数被点名、正确总数不报、语境外分数字样不误伤、序号不误判、发布日志历史节归 review、当前节仍受检、扫描范围确实纳入两个新文件）。`tests/MODULES.json` 与两处 `MODULE_ID` 同步（6 模块 / 55 测试文件）。
- **副本同步**：`templates/verify_ledger.py` ↔ `governance/verify_ledger.py` ↔ `examples/demo-shop/governance/verify_ledger.py` 三份逐 byte 一致（`cmp` 通过）。
- **摘要重绑与升级链**：改动使 method_assets 摘要 `36a031c2c3a1c38` → `61821d8d516f8386`、ontology 摘要 `5e1863a11f44` → `6824fdec8770`；按升级器自己的链 `plan → apply --approved-by iczrac → verify` 一次收口，`upgrade_complete=true`（12 pass / 0 warn / 0 block）。证据摘要按 re-baseline 流程「`run_tests.py` → `work_panel.py sync-tests` → `build_capability_model.py --strict-evidence`」原子重算，不放宽 verify、不手改摘要。
- **目标项目需重新批准升级（M5 + M7）**：`julia-dev-squad` 的安装副本未变，`tool_hashes` / `method_assets` / `installed_assets` / `ontology_binding` 四项 warn（block=0）——**待人批准后**由 M7 安装器同步，本轮未对该仓跑 apply、未手改其副本（其 `governance/verify_ledger.py` 仍与改动前的权威源逐 byte 一致）。

P2 投影宣告防复发（双保险，原 C2/C3 合并；本节变更随 v2.30.0 一并发出）：

- **唯一判据**：`templates/registry_codec.py` 责任扩张为「registry codec ＋ 投影宣告 codec」，新增 `PROJECTION_POLICY_SCHEMA='projection-policy/1'`、`projection_opted_out()`、`policy_error()`；无宣告时行为完全不变（ledger 主账 616/617 不被破坏、demo 投影保留），宣告非法时 fail-closed。四副本（templates / ledger governance / demo governance / julia governance 的 registry_codec.py、verify_ledger.py、build_capability_model.py）逐 byte 一致，julia 侧由 M3 升级同步、不手改 adopted copy。
- **三向 fail-closed**：升级器 M8 与 `work_panel.py sync-tests` 认 opt-out（后者早退 `noop=True/policy=opt-out/cases=0`，无写入不需批准）；`verify_ledger` #24/#31 在「opt-out＋投影存在」时判 FAIL 而非 na、「opt-out＋无投影」判 na、「无宣告＋投影存在」仍走原绑定校验，policy 非法两条皆 FAIL，检查 ID 与总数不变；生成器在 opt-out 时不计 cases，健康分 `test_pass_rate` 保持 n/a。
- **负向证明**：`tests/meta/test_upgrade.py` 锁 codec 副本一致、opt-out 报告不触发 M8 且二次 plan noop、policy 变更不改 fingerprint / history 事件数且 #18/#19 PASS；`tests/views/test_work_panel.py` 锁 sync-tests 早退不写；`tests/core/test_verify.py` 锁 opt-out＋自洽投影 FAIL 非 na；`tests/core/test_maturity_analytics.py` 锁投影 cases 不计入健康分。
- **re-baseline**：P1 新增测试使 committed 报告 617 与 discover 618 的已知差异，在本轮按「报告重生成 → `work_panel.py sync-tests` → `build_capability_model.py` 重算 → 看板重建」原子单元一次收口；本轮共新增 6 个测试方法，报告重新对齐为 624 cases（623 pass + 1 skip），主账第 24/#31 条仍走正常绑定、detail=623/624，无 opt-out 语义退化。ontology 投影由 `python3 scripts/ontology.py build --apply --approved-by iczrac` 生成器重算（非手改 `docs/generated/`）；不放宽 verify、不手改摘要。
- **边界宣告（Ed Q5）**：方法论语义向后相容增量（仅防复发）；版本号刻意不升；method_assets／ontology 摘要已 re-baseline。ontology 摘要变动来自 `build_capability_model.py` / `verify_ledger.py`（两者在 `ontology.py SOURCE_FILES`），`registry_codec.py` 不在其中。

P1 门禁盲区修复（防复发，使用者选 C；本节变更随 v2.30.0 一并发出）：

- **根因**：`check.sh` 原第 17 阶段的 `stage_verify` 只验 `examples/demo-shop` 账本，主账本 analytics 陈旧投影（547/547 对 616/617）可以穿透门禁，直到 `verify_ledger --root . --strict` 单独执行才暴露（Task#20 F-1）。
- **修复**：新增第 18 阶段 `stage_verify_main`，以默认参数运行 `python3 governance/verify_ledger.py --root . --strict`；`tests/meta/test_spec_gate.py` 锁函数定义 / run 接线 / 全绿枚举三处，并在临时副本写坏 `analytics.test_pass_rate.detail` 证明该阶段非零，抽掉接线后静态断言必须失效。历史「第 17 阶段」文字不改写。
- **静态差异宣告（已知量）**：本次新增一个测试方法后，committed `governance/test_report.json` = 617 cases、`unittest discover` = 618 cases，差值 1 为已知且刻意保留；committed 报告不重生成，`check.sh` 用 `mktemp` 报告且只断言 `total>=170`，demo 独立 3 cases 报告豁免。下次任何 re-baseline 必须把「报告重生成 → `work_panel.py sync-tests` → `build_capability_model.py` 重算 → 看板重建」当一个原子单元，否则第 24 条 `test_results.source_sha256` 陈旧 FAIL（与 Task#20 F-1 同根因）。

发版前收口（2026-11-26，使用者拍板 A）：

- **O4 原子口径收敛**：`RELEASE_CHECKLIST.md` 的提交边界改为「机器可判定的边界 = 发版／回滚边界（版本锚 + tag 或当前全绿 HEAD）」，不再要求每个中间 commit 各自全绿；中间非绿状态如实记录、不得当回滚点，若需要可逐个回滚的中间快照则合为一个全绿 commit。julia `skills/self-evolution/SKILL.md` 同步同一口径；既有 CHANGELOG／进化日志中的历史条目不改写。
- **O3 发布模板数字**：`.github/workflows/release.yml` 的 Release body 按实测改为 617 个标准库测试（双发现口径）、测试架构映射、31 条账本不变量、60 场景矩阵；「31 条目文件布局」等其余文字保留。
- **upgrade 摘要重绑**：`upgrade plan --json --approved-by iczrac` 出现 M5-method-assets 摘要 delta 后 `upgrade apply` 重绑方法资产摘要，`verify` 目标 block=0 / warn=0 / `upgrade_complete=true`；证据摘要过期按升级器 re-baseline 流程重跑，不放宽 verify。
- **版本与推送边界**：`METHOD_VERSION` 已升 2.30.0（julia compat `min_version` 仍 2.29.0，属兄弟仓锚点，不随本仓升）；本节变更随 v2.30.0 一并发出。

健康度 0/0 顯示誤導修復（使用者拍板 A，Ed 有條件採納；**本节变更随 v2.30.0 一并发出**）：

- **根因**：比值型維度分母為 0 時被記為 `0`，再與其餘維度加權平均，julia 健康分被壓成 75；77 分與 n/a 是兩回事，不能混為一談。
- **正解**：分母為 0 的維度標 `status="na"` / `score=null` / `effective_weight=0`，test detail 精確為 `n/a (未投影)`、verified 為 `n/a (无能力点)`；`weight` 保留名義值（向後相容）。`overall` 改為 `Σ(score×effective_weight) / Σ(weight for ok)`，無 ok 維度則 `null`；Python `math.floor` half-up 與前端 `Math.round(n*10)/10` 對齊。
- **覆蓋度揭露**：`health.coverage = {applied, total, na_dims, weight_base}` 同步寫入 `summary.health_coverage`；看板同一 trustbar 元素在 partial 時必須印「综合健康度（{applied}/{total} 維；測試未投影）{overall}」，na 維度顯示 n/a、中色、寬度 0；推薦行動被抑制並給 `recommendation_note`，不得靜默歸零。
- **雙向 fail-closed**：第 28 條重算有效權重、`na_dims` 必須同時等於 score=null 集合與由 ledger/model 重算的 na 集合；第 31 條有 cases 必 ok、無 cases 必 na，`0/0` 或假 `x/y` 一律 fail，schema 非法不降級 na。第 24 條不改。
- **規則文字**：規則 15 後補「任何比值型指標分母為 0 時一律標 n/a、排除加權並揭露覆蓋度，不得記為 0；檢查器須雙向驗證 n/a 與真相狀態。」（julia 側僅作 ledger 規則的消費介面說明，不另立第二份規範）。
- **測試**：`tests/core/test_maturity_analytics.py` 新增 T1（空 cases / cases=[] / verified total=0）、T2（真 cases 保留舊公式與名義權重）、T4b（Python/JS NA 字串、有效權重公式、coverage 鍵名靜態契約）；`tests/core/test_verify.py` 新增 T3（有 cases 偽造 na、無 cases 殘留 `0/0` 皆 #28/#31 雙 fail，:75/:88 回歸）；`tests/meta/test_system_board.py` 新增 T5（`test_pass_rate=null` 如實投影）。共享 fixture `tests/fixtures/health_equivalence.json` 四組；`tests/tools/compare_health_equivalence.py` 在 CI 獨立 node 步骤比對 Python canonical 與前端 `recomputeHealth`，本地 `check.sh` 保持零 node 依賴。
- **驗證**：ledger 主帳 91.7、demo 90.2 不變；`METHOD_VERSION` / `spec_check.json` compat `min_version` 在该轮均为 2.29.0；`upgrade plan --json --approved-by iczrac` 的 M5-method-assets 摘要 delta 出現後 `upgrade apply` 已重綁 canonical→工具副本與摘要，再 `verify` / 重建投影 / `check.sh` 全綠。

原子化提交残留声明（2026-11-26，使用者拍板「如实标注残留」）：按派生一致性边界拆分后，Ed 只读复核与独立复现均证实**中间 commit 非绿**，与本版新增的「每个中间 commit 各自全绿」口径不符，如实记录、不重写历史。

- **实测**：`92691fe`（引入 `executable_claims` 判据）命中 `executable_claims=18`——18 份 Skill 的 `scripts/ledger_entry.py` 假命令到 `6eb4a4b` 才清。julia 侧 `ef1c9af` 命中 `generated_drift=5`、`8c23ab4` 命中 `generated_drift=12`——权威源先改、dist 到 `13db23b` 才重算。
- **有效回滚点**：本说明时点=2026-11-26 原子化拆分收口（3 commits 后）。当时的有效全绿快照 = 两仓 HEAD（ledger `c207117`、julia `13db23b`）；上一个全绿锚 = `origin/main`（ledger `eb6813e`、julia `bb0d330`）。其后 ledger `04575ff`、julia `4cb6604`+`7dbe767` 补瑕疵注记与派生重算，当前全绿 HEAD 已前移，回滚须以当前全绿 HEAD 为准；不得把非绿的中间 hash 当回滚点。
- **历史处理**：两仓均未 push、未升版、未打 tag；本轮不 amend / rebase / squash。若将来要真正满足中间全绿，须新一轮明确授权重写本地历史。

边界审查修正（使用者拍板「都修」）；不改 `METHOD_VERSION`，随下个正式版本一并发布。

- **契约登记补齐（错位 A）**：`governance/onto/schemas.json` 从 10 条增至 13 条，补登 `system-board-data/3`（`external_file` 指向工作区系统看板产物）、`system-board-build/1`、`system-board-check/1`，兑现 v2.29.0「全部结构化契约登记」约定。三条 `file` 均指向 `scripts/build_system_board.py`，由既有 `test_all_declared_schemas_are_real` 校验契约串真实存在；`ids_declared` 断言同步 10 → 13。`schemas.json` 不在 `ontology.py SOURCE_FILES`，`ontology_digest` 保持 `768c3e5f…` 不变。
- **组合事实字段对齐（错位 B）**：ledger `D-015` 与 julia `D-002` 的 category 由「组合协同／治理协同」统一为约定的「组合锚」，各补 `compat_evidence`（provider／provider_version=2.29.0、consumer／consumer_version=1.10.15、validated_at=2026-11-25、approved_by）。两仓均通过 `ledger_io.write_ledger` 唯一入口写入，账本与项目看板 EMBED 同步；双方对称，不设中央事实源。
- **守护测试**：`tests/meta/test_system_board.py` 新增两条——三类系统看板契约必须在登记本体可查；工作区双方组合事实必须 category=组合锚、字段完整且完全对称（兄弟仓不在工作区时 skip，不破坏测试独立性）。
- **验证**：`test_schema_registry` 4/4、`test_system_board` 14/14；两仓 `verify_ledger --strict` 退出码 0（未通过项均为 `na`）；`ontology.py check` 零漂移；系统看板重生成后 `check` `match=true`。

护栏审计后修正（未改 `METHOD_VERSION`，随下个正式版本发布）：

- **spec_check 从「造好未装」变为门禁**：仓库根新增最小 `spec_check.json`，只启用既有门禁未覆盖的四项——`version`（配置锚 ↔ `METHOD_VERSION`）、`ontology_integrity`（schema 登记的 `translates_to`）、`release_tag`（`v2.29.0` 在位）、`executable_claims`（显式命令须落到真实文件）；`check.sh` 新增第 17 阶段 `stage_spec`。术语/派生/必备文件/链接/布局已有各自阶段，不重复造检查器；`compat` 依赖兄弟仓，不进本仓 CI。`tests/meta/test_spec_gate.py` 含版本漂移、坏引用与可执行主张的负向证明，`tests/MODULES.json` 与派生文档同步。
- **删掉纸面唯一入口**：18 份 Skill 中「目标项目走 `scripts/ledger_entry.py --check-all`」的承诺被删除（该脚本从未存在），保留下一行真实口径——目标项目无 `scripts/` 命令副本，路由与校验按技能步骤在方法仓执行；已安装副本同步刷新。
- **文档口径对齐当前事实**：`skills/ledger-verify` 及 docs 08/11/12/14/17/21 中「24 条检查」统一为当前 31 条；历史版本条目（如 v2.29.0「17 节全绿」）保留原样，不改写历史。
- **验证口径**：`spec_check --target .` 四项适用、零命中；`test_spec_gate` 8/8；全量门禁见本轮交付记录。

可执行主张判据（第九判据，根因修复；未改 `METHOD_VERSION`）：

- **第一性原理**：`ledger_entry.py` 之所以能作为纸面承诺存活，是因为资产摘要只证明「副本 = 权威源」，不证明「权威源为真」；断链检查又只扫 Markdown 链接，不扫文档里的显式命令。修法不是再写一段纪律，而是把「文档命令 → 真实文件」变成机械判据。
- **`executable_claims`**：扫 `claims.docs` 中 `python3|bash|sh <path>.py|sh` 形式的显式命令，按本仓 → `claims.external` 声明的兄弟仓 → `claims.exceptions` 顺序解析。例外必须写在 `spec_check.json` 单点登记，含 `reason` / `approved_by` / `expires_on`，禁通配、过期即命中；配置结构错、兄弟仓缺失、文件不可读一律 fail-closed。不扫反引号里的布局路径、产物名与 `xxx` 占位符，避免制造假阳性。
- **首次实战命中**：新判据启用即抓到 julia-dev-squad 三份 README（根/简中/英文）写了不存在的 `python3 scripts/register_expert.py`，已改为真实加载方式；同类纸面承诺第二次被机械抓到，印证判据不是空转。
- **负向证明**：`test_spec_gate` 新增 4 条——假命令命中、例外缺批准/过期失效、兄弟仓声明存在性验证、exception 覆盖 external 未解析的交互用例；空配置 n/a 8 → 9，判据数量口径在自查器/README/Workflow V/julia 门禁文案同步为九项。
- **Ed 复核修正**：只读复核发现「external 前缀命中即短路」会让合规例外不可达（provenance 沦为纸面承诺）；已改为兄弟仓未解析时回退查例外，并用交互负向测试证明有效例外放行、过期例外命中。跨仓同名碰撞仍为已知取捨，不通过放宽前缀掩盖。

安装边界 fail-closed（P1，同一判据复用；未改 `METHOD_VERSION`）：

- **边界拦截**：`asset_bundle.py` 新增 `check_claims()`，复用 `spec_check.check_executable_claims`，只扫将被安装的权威源文件，配置仍从同一份 `spec_check.json` 的 `claims` 节读取（external / exceptions 单点登记）。三个入口共用：dry-run 计划显示 `claim_hits`，`--check` 自检纳入资产定义检查，`install --apply` 命中即拒绝写盘；`upgrade.py check` 经既有 `installed_check` 自动获得同一拦截，未复制第二份扫描器。
- **负向证明**：`tests/views/test_assets.py` 新增 `AssetClaimGuardTest` 2 条——注入假命令后 dry-run 报命中、定义自检报错、apply 被拒且未写盘；缺 `spec_check.json` 视为 `spec_config_unreadable` 命中，真实命令存在则零命中（14/14 通过）。
- **发布硬项**：`RELEASE_CHECKLIST.md` 新增 Unreleased 节，把两仓门禁、主张判据、资产边界、升级器自检与人工贴输出写成可复算命令，任一失败即不得升版本 / 打 tag / 发版；不勾选替代执行。
- **验证口径**：`asset_bundle --check` 通过（33 个文件）；`upgrade.py check` 通过；真实基线 `check_claims` 95 条主张零命中。

## [2.29.0] - 2026-11-25

**决策依据（第一性原理）**：多项目独立开发、组合使用（CapabilityForge 双仓为首个实例）暴露三类组合层摩擦——①两仓 8+ 个 schema 各自声明、关系靠散文与记忆；②组合兼容（julia v1.10.14 × ledger v2.28.0）靠人脑对照；③文档型仓库（julia-dev 主体为 SKILL.md/agents）在代码型发现器下产不出有意义的草稿。三者同为「组合治理」主题，同版落地：schema 登记本体统管表达与转译、compat 判据统管兼容、discover spec-repo 模式统管文档资产接入。登记本体取薄形态：只声明接口面（id/owner/version/fields/consumers/translates_to），不复制语义细节，校验复用既有 ontology_integrity 判据——零新校验器。

- **schema 登记本体**：新增 `governance/onto/schemas.json`（schema-registry/1），登记两仓全部 10 个结构化契约（spec-check/1、julia-ledger-onto/0.1、ledger-test-report/1、node-test-results/1、registry/2、acceptance/1、access/1、goals/1、maturity-analytics/1、登记格式自身）；转译边 `translates_to` 由 spec_check `ontology_integrity` 的 ref_fields 机制校验，**无新判据代码**。新增 `tests/meta/test_schema_registry.py`（4 条）：全登记零命中、每个 schema 串在其声明文件中真实存在（防登记漂移）、坏引用命中、重复 id 命中。
- **spec_check 第八判据 `compat`**（配置节 `compat.anchors`）：每锚声明兄弟仓相对路径 + 版本源（file+json_key 或 file+regex）+ min_version，semver 比较机械校验；repo 缺失/坏配置/版本不可读/解析失败/低于锚——一律 fail-closed。启用按 key 存在性判定（沿用 v2.28.0 教训）。测试 25 → 29 条；空配置 n/a 7 → 8。
- **discover_project spec-repo 模式**：识别规则＝代码文件占比 ≤25%（或绝对值 ≤3）且存在 SKILL.md / agents/*.md 结构化标记；命中后以文档结构为能力点候选——TEAM（agents）、SKILLS（SKILL.md）、INFRA（残余源码）三模块产草稿，仍只读、人工确认制不变。测试 11 → 14 条（正反向：文档仓命中、代码仓不误判、置信度）。
- **组合治理约定**（README 边界节）：组合锚在消费方 spec_check.json 声明；联合链跑通双方账本各记 evidence（category=组合锚），互为对照不设中央事实源；全部契约登记进 schemas.json。
- `METHOD_VERSION` 2.28.0 → 2.29.0；`upgrade apply`（approved_by `iczrac`，backup `20261125T112409Z-61b58853`）；单测 584 → 598（+14）；check.sh 17 节全绿（69 PASS，目标版本 2.29.0）。
- 实测代价：发现器适配初版把 spec 分支的 `warnings.append` 放在 `warnings` 初始化之前，UnboundLocalError 被自有单测当场抓住——教训与 v2.27.0/v2.28.0 同款：新分支的变量生命周期必须先于其使用。

## [2.28.0] - 2026-11-25

**决策依据（第一性原理）**：julia-dev v1.1.0→v1.10.13 共 20 个版本只作为 commit 存在、零 tag 零 Release，而人工补课后靠纪律记忆维持——「记得打 tag」与「版本号文本一致」是同类可判定事实，不该依赖人记得。缺失文件有 `required` 判据兜底、版本失步有 `version` 判据兜底，唯独「当前版本是否有对应发版标签」仍靠目测，这是第七个可判定盲区。判据落 spec_check 第七类，保持「通用判据归本仓库、使用者只配不建」的边界原则。

- `scripts/spec_check.py` 新增第七类判据 `release_tag`（配置节 `release_tag`）：权威版本号（复用 `version` 判据的 canonical 解析，不新增第二版本源）必须已有对应 git tag，前缀可配（默认 `v`）；`release_tag: {}` 即启用默认前缀——按 key 存在性判定启用而非真值，避免空对象被误判 n/a。非 git 仓库 / 权威版本缺失 / git 不可用 / tag 不存在一律记命中（fail-closed），`git tag --list` 只读。
- `tests/meta/test_spec_check.py` 19 → 25 条：tag 存在通过（exit 0）、tag 缺失命中、非 git 仓库 fail-closed、release_tag 无 version 节 fail-closed（no_canonical_version）、自定义前缀、缺配置 n/a。夹具 `_git_repo_with_tag` 建最小 git 仓（tag 必须指向 commit）。
- `METHOD_VERSION` 2.27.0 → 2.28.0；`upgrade apply`（M4/M5/M7，approved_by `iczrac`，backup `20261125T084321Z-39f31dd4`）。
- 首个使用者 julia-dev 接入 `release_tag` 配置：其发布纪律（tag+Release+zip+同步副本四件套）从 README 条款升级为机械判据——今后版本号改了而没打 tag，自查立即红。
- 实测代价：初版用真值判断 `if not cfg.get("release_tag")` 致空对象配置被静默 n/a，被两条负向单测当场抓住（0 != 1），改按 key 存在性判定——教训同 v2.27.0：fail-closed 的判据先要保证自己的「启用语义」不被真值 falsy 坑。

## [2.27.0] - 2026-11-25

**决策依据（第一性原理）**：上一轮已证明「同一概念多处声明」是三起真实缺陷的共同病根（成员旧名残留、多语言版本失步、链接路径漂移），而治理动作只是事后抓到。根治要把「概念唯一声明点」变成机器载体：声明文件里每个概念一条记录、一个稳定 id，改名史记入 aliases，其余位置只许引用 id——漂移从「靠走查发现」变为「判据必然命中」。判据落点经权衡：本仓库已有 `ontology.py`（把自身隐式本体收成派生契约，f(权威源) 语义），与本判据分工不同——后者面向任意仓库的**显式声明文件**做一致性验证，配置驱动、零领域知识，因此并入 spec_check 做第六类判据，而不是扩展 ontology.py。声明格式选 JSON 而非 YAML：spec_check 纪律第一条是零第三方依赖，PyYAML 不可引入；JSON 由 stdlib 解析，YAML 承载待依赖策略明确后再开放。

- `scripts/spec_check.py` 新增第六类判据 `ontology_integrity`（配置节 `ontology`）：声明文件 id 唯一（跨文件全局）；`ref_fields` 引用必须可解析（无孤儿，id 形字符串强制解析 fail-closed）；`name` 与 `aliases` 在同 collection 内互不冲突且 alias ≠ 自身现名（改名史唯一记录处）；`path_fields` 映射的非空值必须是真实存在的仓库相对路径（映射不落真的平台适配在首跑即会被拦）。文件不可读 / JSON 非法 / 顶层非对象 fail-closed；缺配置节报 `n/a` 不冒充 `0`。
- `tests/meta/test_spec_check.py` 13 → 19 条：新增 6 条本体判据正反向证明（合法登记通过、duplicate_id、unresolved_ref、别名与现名冲突、映射路径缺失、JSON 非法 fail-closed、缺配置 n/a）；空配置 n/a 计数 5 → 6。
- `METHOD_VERSION` 2.26.0 → 2.27.0；`upgrade apply`（M4/M5，approved_by `iczrac`，backup `20261125T054536Z-1573d691`）。
- 首个使用者 julia-dev 同步落地 `onto/actors.json`（11 角色 + 改名史 Mike/Rick/Kona + 四平台路径映射），v0.1 薄版：只冻结「身份与映射」，流程细节仍留 markdown，避免在概念变动期制造第二失步源。
- 实测代价：开发中一次自噬缺陷——`_ontology_entries` 与 `check_ontology` 双重解包 `cfg.get("ontology")` 导致判据静默空转（entries=0 假通过），被自有单测负向证明当场抓住，修正为单点解包。声明文件选 JSON 放弃 YAML 的人类可读性，换取零依赖可移植性。


## [2.26.0] - 2026-11-25

**决策依据（第一性原理）**：规范型仓库（主体是 Markdown 规范、无代码符号可绑定的包）的错误从不先出现在运行时——改名漏一处 CJK 相邻旧名、多处版本号失步、生成物被手改、链接指向已删除文件，这些都可判定，就必须交给判据而不是人工走查的运气。边界重划后（联合使用原则：真相与规则归本仓库、人与流程归执行层），这类通用自查判据属于「真相与规则」，理应在本仓库实现为通用工具，而不是让每个执行层仓库自建第二套检查器。

- 新增 `scripts/spec_check.py`（schema `spec-check/1`）：配置驱动的规范型仓库自查器，五类判据——`forbidden_terms` 术语残留（ASCII 词自动按独立词匹配，用 ASCII 环视规避 `\b` 把汉字当词符的假阴性教训）、`version` 版本一致（canonical + 任意声明位置）、`generated` 派生漂移（快照→重建→逐字节比对→按快照还原，检查等效只读）、`required` 必备文件、`links` 相对链接解析。缺配置节报 `n/a` 不冒充 `0`；不可读 fail-closed；配置文件自身自动排除出扫描。
- 新增 `tests/meta/test_spec_check.py`（13 条）：五类判据的正反向证明、0 与 n/a 口径、等效只读还原（changed 还原 / created 删除）、`--no-rebuild` 跳过、退出码 0/1/2。登记 `tests/MODULES.json` meta 模块并重渲染 `verification/generated/TEST_MODULES.md`。
- `METHOD_VERSION` 2.25.1 → 2.26.0；`upgrade apply` 重绑（M4/M5/M7，approved_by `iczrac`，backup `20261125T021453Z-0c0d635d`）；`method_assets=0778ea8f6fb8c14d...`（113 → 114 文件，scripts 36 → 37）。
- README 新增「边界分工（联合使用原则）」节；与执行层仓库（julia-dev）README 的同名节互为对照。
- 实测代价：单测 547 → 560（+13，1 skipped 与基线一致）；`bash scripts/check.sh` 17 节全绿 `CHECK_EXIT=0`（测试 560/560）；`upgrade verify` pass / `upgrade_complete=true`；`verify_ledger --strict` 30/31 pass、1 na（`goal_loop_valid`，与 v2.25.1 基线一致）。首个使用者 julia-dev 接入后首跑即抓到三条真实缺陷（多语言 README 版本号失步、plugin.json 成员旧名残留、语言切换链接路径错误），验证判据有效性；其间一条测试夹具因部分环境 mkdir shim 不认非 recursive `exist_ok` 而失败，夹具改用 `parents=True` 修复——产品行为（rebuild 失败如实上报 fail-closed）不受影响。


## [2.25.1] - 2026-11-24

**决策依据（第一性原理）**：拍板的作用不是再写一句口号，而是把解释空间收敛成可复算条件。硬门条件必须列出全部指标与 `n/a` 约束；批准人必须是明确的人；派生文档去留必须由布局 presence 裁决；一次性会话授权不能升格为长期身份。

- 裁决一：升硬门采用唯一可判定条件——连续 10 次 CI 中 `orphan`、`uncovered`、`obligation_missing`、`stale_unknown`、`suspect`、`stale`、`信任告警`、`派生漂移` 全为 0，任一指标不得为 `n/a`，且人工书面批准；当前继续保持 shadow，`--strict` 不进 CI。
- 裁决二：`owner` / `role` / `stale_after` 只能由人逐篇批准，禁止批量填充占位值或批量置 current；长期批准人为仓库维护者 `iczrac`。本轮未补写任何 owner、role、stale_after，也未修改任何 docs.registry status。
- 裁决三：五份 `docs/generated/` 派生文档最终全部保持 `presence=on-demand`；`PROJECT_STATE.md` 不改为 required，删除后由生成器重建；不为了让门禁变绿而提交其余四份。
- 裁决四：`user-approved-execution-chain` 仅作历史一次性会话授权，不作为长期 current 签名或 owner 指派身份。
- 同步：`skills/ledger-verify`、`skills/doc-lifecycle`、`docs/08`、`docs/STANDARD`、`docs/10`、`docs/15`、`README`、`RELEASE_CHECKLIST` 统一口径；新增三项回归测试锁定裁决，单测 544 → 547（+3）。
- 实测代价：为了让本体投影与 STANDARD 新口径同步，`ontology_digest` 重算为 `768c3e5f9884255...`；`owner` / `coverage` 告警保持原样，不通过批量补值归零。权威链按 M4/M5/M7 重绑：`method_assets=5e6eeef7f62a523...`、`installed_assets=4791beea74879c0e...`，`upgrade verify` 12 pass / 0 warn / `upgrade_complete=true`；账本复验 30/31 pass、1 na（目标项目需重新批准升级）。最终 `bash scripts/check.sh`：`Ran 547 tests`、`OK`、`CHECK_EXIT=0`；文档节 `orphan=0 / suspect=7 / stale=n/a / 信任告警=2 / uncovered=26 / obligation_missing=42 / stale_unknown=42 / 派生漂移=0`。

## [2.25.0] - 2026-11-24

**决策依据（第一性原理）**：门禁里的数字必须回答「判据执行了几篇、命中几篇、判据是否适用」。把未生成的 on-demand 派生文档报成「文件缺失」，和把 owner/stale_after 全空的文档报成 `stale=0`，都是用口径不一致制造假绿；缺 `stale_after` 被当作「不过期」则是 fail-open。修复只能来自共享事实源、真实判据和三态语义，不能靠缩范围、批量补值或批量 current。

- 复现判定：派生存在性口径冲突与 `--doc PROJECT_STATE.md` 缩范围 = 已证实（全量 `--check` 3 处「文件缺失」而 `file_layout --check` 退出 0）；义务/覆盖两条不变量只在文案 = 已证实（`owner` 仅出现在 seed 写 `None` 与骨架占位；42 篇 owner 非空 0、stale_after 非空 0、真实 covers 16）；缺 `stale_after` 被当未过期 = 已证实（`_stale_after_expired` 对缺失/占位/非法一律返回 `False`）。
- 工作流 A：`file_layout.py` 新增 `presence_for()`；`rebuild_docs.py --check` 以它为唯一存在性事实源，全量检查，缺失的 on-demand 文档落入 `not_applicable`，存在但不等重算落入 `hand-edited`，必需缺失落入 `missing`。`check.sh` 删除 `--doc` 缩范围，显示 `checked` 与 `not_applicable`。选择方案甲：方案乙把 missing 延后到 strict，会让 shadow 期继续隐藏真实缺口，也无法凭“稳定”积累升硬门证据。
- 工作流 B：`doc_lifecycle.py` 的 `lint` / `check` 真正消费 `owner` / `role` / `stale_after` 与 `covers`：非骨架文档缺义务字段报 `obligation_missing`；`covers.codes` 与 `covers.decisions` 全空报 `uncovered`；覆盖率作为 `metrics.coverage.ratio` 一等输出。方法仓 lint 从 0 issue 变为 68 issue（obligation_missing=42、uncovered=26，覆盖率 16/42）。
- 工作流 C：`_stale_after_expired(value, as_of)` 改为三态 `expired` / `fresh` / `unknown`；缺键、占位符与非法字符串一律 `unknown`，单列 `stale_unknown`，不计入 `stale`。`as_of` 显式参数优先，否则从账本 `last_updated` 派生，不读机器当前时间。
- 工作流 D/E：门禁把 `0` 与 `n/a` 区分，并为每个指标打印判据名与已判篇数；`PROJECT_STATE.md`、`README.md`、`docs/10-AI集成.md`、`docs/15-文件架构.md` 同步口径；`ledger-verify` 的五条不变量逐条指向真实函数。新增 `tests/meta/test_doc_gate_truthfulness.py`（9 条），登记进 `tests/MODULES.json` 并重新渲染 `TEST_MODULES.md`。不改 feedback/、不新增专家或技能、不加第三方依赖、不修改 registry 中任何 status。
- 实测代价：单测 535 → 544（+9；1 skipped 与基线一致，`run_tests` 543/544 passed）；方法仓 gate issue 从 0 变为 114（obligation_missing=42、uncovered=26、stale_unknown=42、suspect=4），全部 shadow 告警、退出码 0；`--strict` 阶段实测退出码 1。全量派生检查 `checked=1`、`not_applicable=3`、漂移 0。资产与版本按 M4/M5/M7 重绑：`method_assets=eed1f5e5540e4617`（113 文件）、`installed_assets=2ce3462460b0`（33 文件，9 专家 / 24 技能）、`ontology=beb2146190093602`，`upgrade verify` 12 pass / 0 warn / `upgrade_complete=true`，目标项目需重新批准升级。

## [2.24.0] - 2026-11-24

**第一性原理**：文档的信任只能由可复算的指纹、登记与人工签名派生；事实源只有账本与 registry，任何"看起来绿了"的批量标记都是伪造信任。派生文档只允许由事实源重算，不允许手改；规划图只允许来自人的声明，不允许拿账本现状投影自证。

**对外宣称澄清（不改写历史条目）**：v2.22.0 的 CHANGELOG 写了"修订 doc-rebuild（PROJECT_STATE + `--check`）"与"ledger-guard 串起 doc lint 与义务门禁"，实测当时只改了技能文案，代码没有落地——`rebuild_docs.py` 中 `PROJECT_STATE` 出现 0 次，`check.sh` 无文档节，`scripts/` 与 `.github/` 中除 `doc_lifecycle.py` 自身外无调用点。本版把两处承诺真正实装，并补上可复现的负向测试。

- 复现判定：孤岛调用点 = 已证实；`check.sh` 无文档节 = 已证实；`PROJECT_STATE` 缺失与 41 篇全 orphan = 已证实；"verify_ledger 无文档类判据" = 部分成立（有一条 `doc_paths_exist`，校验能力 `doc_index` 路径，非文档生命周期信任判据）。
- 工作流 A：`scripts/check.sh` 新增「文档生命周期（shadow）」节，输出 orphan / suspect / stale / 信任告警 / 派生漂移的数量与具体文件清单；默认退出码 0，仅 `--strict` 阻断；收尾汇总由 16 节增至 17 节。`doc_lifecycle.py` 新增 `gate` 子命令；`skills/ledger-verify` 的五条文档不变量逐条标注实现来源；升硬门条件写为"连续 10 次 CI orphan=0 且 warn=0 + 人工批准"。
- 工作流 B：`scripts/rebuild_docs.py` 真正生成 `docs/generated/PROJECT_STATE.md`（能力等级/证据分层、待复核与过期文档、`next_queue` 前 5 条、最近变更），全部取自账本与 `docs.registry`；新增 `--check` 只读比对，手改即点名文件并返回非 0；生成物无时间戳，连续两次逐字节相同；账本为空时给 fail-closed 提示而不崩。`scripts/file_layout.py` 纳入单一事实源并重新渲染 `FILE_LAYOUT.md`，README / STANDARD / 08 / 10 / 15 / 28 同步。
- 工作流 C：`doc_lifecycle.py` 新增 `seed`（确定性初判：generated→derived、plans/计划→plan、编号文档/STANDARD→rationale；`covers` 从正文能力码与决策 id 抽取；全部 `status=draft`、`verified` 为空）与 `approve`（无签名或无可复算 `source_hash` 一律拒绝升 current）；登记写入 `governance/DECISION_LEDGER.json#docs.registry`，并追加 ledger-steward 历史事件，未新建第二登记表。自身仓 42 篇（原 41 + PROJECT_STATE）全部登记，lint orphan 归零、draft=42、verified=0。
- 工作流 D：README / STANDARD / 08 / 10 的专家、技能、路径与字段计数改为从代码派生；`literal_drift` 0 漂移；单测 523 → 535（只增不减，新增 12 条覆盖门禁 warn/strict、幂等、手改、播种、无签名拒绝、E1/E2）。
- 工作流 E1：`compare_graphs.py` 取消"未声明目标默认 L5"，新增 `no_target`，不参与对齐与完成度；回测：自身仓 16 条 `in_progress` → 16 条 `no_target`，`in_progress=0`。E2：规划码唯一来源改为 registry 人工声明（`committed` / `target_level` / `depends_on`），CAPABILITY_INDEX 仅作现状投影；自身仓声明一条未实现能力后 `planned=17 / actual=16 / planned_only=1`，不再恒等。
- 实测代价：`check.sh` 增加一节（16→17），单测多 12 条；`PROJECT_STATE.md` 的"最近变更"排除文档登记记账事件，避免与 registry 自指漂移；`method_assets=9873b08f850e7c77…`、`installed_assets=648c282a990b1a77…`、`ontology=beb2146190093602…`，按 M4/M5/M7 重绑，目标项目需重新批准升级。

## [2.23.0] - 2026-11-24

**docs 文件架构规范化**：三类分层不动，修四处口径漂移，索引与权威源对齐。

- 独立复现：编号文档 01–36 连续无缺口；三层物理隔离（人工编号文档 / STANDARD / generated 派生）已规范化，不动。发现四处真实漂移：`scaffold` 示例用单数 `docs/plan/`（与 `file_layout` 的 `docs/plans/` 冲突）、STANDARD 第六节混列双作用域 generated、file_layout 与 `15-文件架构` 残留 `docs/01-21`、README 人工索引漏列 9 篇且计数过时。
- 修复：`doc_lifecycle.py` 路径统一 `docs/plans/`；STANDARD 第六节改为双作用域表（目标项目 4 份 / 方法仓自身 5 份 + 指向 FILE_LAYOUT 权威清单）；file_layout 与 15 改为 `docs/NN-方法论文档`；README 补列 24–29/34–36 并从代码派生修正技能 24/专家 9 计数。
- 权威链：`METHOD_VERSION=2.23.0`，`upgrade plan`（M4/M5，无 blocks）→ `apply --approved-by user-approved-v2.23.0` → `verify` 全 pass → `plan` noop；ontology 投影按 `ontology.py build --apply` 重建并绑 1aa0f02348e0178b。
- 资产：`method_assets=71dc5673ccd5b50e`、`installed_assets=3ae603cad0acad77`；method_docs 36 篇不变；新增 `tests/meta/test_doc_architecture.py`（6 用例：编号连续/三层隔离/双作用域/路径口径/01-21 残留/README 覆盖）；单测 517→523。
- 边界：不新增第 10 专家、不改 feedback/、不加依赖、不放宽判据；不重构已规范化的编号与分层。

## [2.22.0] - 2026-11-24

**文档生命周期维度**：路由、六份专家契约与技能三层同步补齐，文档从"人肉同步"升为可复算的裁决对象。

- 独立复现：三条文档意图（整理过期文档 / 规范化补过期标记 / 文档与代码对不上）实测全部 `intents=[]` 并触发澄清，兜底落到 `ledger-steward`（low），并非任务书推测的 plan/verify。意图表实为 13 类（非 14），`doc-rebuild` 技能 triggers 认文档但路由表不认——不一致已证实。
- 工作流 A：`INTENT_PATTERNS` 新增 `doc` 类（中英文触发词 22 条）；冲突唯一负责人规则——doc+code 判 `ledger-steward`（唯一写入方 + 交接链），doc+verify 判 `evidence-auditor`（只读审计优先，不得写文档），三者并存触发澄清 fail-closed；`FOLLOW_UP["doc"]`、`HANDOFF_CHAIN["doc"]`、`intent_restate.VALID_INTENTS/SCOPES` 同步。
- 工作流 B：六份专家契约原地修订（不新增第 10 位专家），每份写清职责边界/允许/禁止/停止/交接；文档写权互斥——`docs.registry` / `docs.obligations` 仅 `ledger-steward`，`docs/**` 正文仅 `loop-executor`，草稿仅 `project-archaeologist`，`evidence-auditor` / `release-steward` / `goal-orchestrator` 只读。
- 工作流 C：新增 `doc-lifecycle` 技能（scaffold / lint / mark-stale / clear-suspect / check），骨架含 `<!-- 待人工填写 -->` 必判 incomplete，不自动写"为什么"正文，不绕过账本改 ledger；修订 `doc-rebuild`（PROJECT_STATE + `--check` + 派生文档禁止手改）、`ledger-verify`（五项文档不变量先 shadow）、`ledger-guard`（串起 doc lint 与义务门禁）、`graph-compare`（可执行规则断言 + suspect + 旧集合差保留 shadow 一版）。
- 五项文档不变量（覆盖完整 / 派生可复算 / 信任一致 / 义务已声明 / 无孤儿）先 shadow：只告警不改状态，升硬门须人批准。
- `doc-lifecycle check` 的 stale 判据为 shadow 只读投影：读 `docs.registry` 的 `stale_after`，过期且未复核即报 issue（含具体文件与原因），不写账本状态；独立复现确认此前仅有文档承诺、代码未实现，已 TDD 补齐。
- 资产：专家契约 6 改 / 技能 23→24（+1 改 4）/ 已安装资产 32→33；`method_assets=5a7a02203d937fb8`、`installed_assets=3ae603cad0acad77`；已按官方升级执行 M4/M5/M7 重绑，目标项目需重新批准安装才能使用新副本。
- 实测：单测 495 → 517（+22：doc 路由 8 / 契约互斥 7 / 技能纪律 7，含骨架不可信与 stale 过期两项负向）；`feedback/` 未改，未加第三方依赖。

## [2.21.0] - 2026-11-24

**目标架构对账链可信度收口**：四项缺口先独立复现再分笔修复；规划图不再拿讲解示例当目标，规划图缺失不再反向假警，同层顺序与同义异码只晒不裁决。

- 第一性原理：`compare_graphs.py` 的结论要能回答「图纸是否可信」。若规划码混入文档示例、规划图为空却给出确定 diff、开发顺序靠字典序、同义异码被当成两个能力，那么报告越漂亮越是在制造假绿灯。修法是「权威源唯一、缺证据就声明不可采信、不确定只给 shadow、不改 status/level」。
- C（部分成立，commit `f702cad`）：`build()` 输出 `plan_status=absent|empty|partial|present`；规划图缺失/为空/部分时给 warning，报告首行明确「漂移结论不可采信」；`execution_order` 的权威指向 `architect_from_docs.py`，不再让读者误以为是比对器现场算出的顺序。
- B（已证实，commit `ec94fdc`）：规划码唯一来源改为 `CAPABILITY_INDEX.md`（账本确定性投影）；其他手写文档里的四段码只增强 `target_level` / `depends_on`，`MODULE_MAP` 保持 codec fail-closed。实测此前 21 个规划码混入 5 个示例码（23.8%：`DEMO.*` / `MYPROJ.*` / `X1`），改为唯一来源后规划码 16 个全为 `METHOD.*`，污染归零。
- A（部分成立，commit `579ac0c`）：`depends_on` 同层稳定拓扑排序，环检测写入 `dep_cycles` 作 shadow warning；稀疏/全空依赖退化为原 `next_queue` 顺序，不改能力等级与证据。
- D（部分成立，commit `4338a7d`）：`impl_hint` 与实际 `artifact_paths()` 按路径末 3 段归一化；同模块且实现相同或交集写双向 `alias_matches`，进入 `shadow_pairs(kind=alias_suspect)`；不改 `status` / `level`，不自动合并同义码。
- 技能权威源：17 份 `SKILL.md` 补「执行语境（先读）」，目标项目内不要照抄 `scripts/xxx.py`，统一走单一入口；消除文档里的断链路径。
- 文档：`docs/13-可追溯性.md` 同步四项权威口径与实测代价；`tests/MODULES.json` 与 `verification/generated/TEST_MODULES.md` 随新增 4 个测试模块同步。
- 实测代价：单测 476 → 495（+19）；`method_assets=476fb36e597eb6866`、`installed_assets=a344b3e9c84d3494`、`ontology_digest=137fb6cdab5b7b80f`；`feedback/` 未改。
- 边界：本版只改判定与报告口径，不改账本事实、不改能力等级；主仓推广与账本重绑须单独批准，不随本版自动生效。

## [2.20.1] - 2026-11-23

**结构化暂停范围**：让人工裁决的“暂停”真正约束 `next_queue`。

- 第一性原理：`next_queue` 是唯一入口；若裁决已写“HELM 暂停，不补测试刷分”，队列仍把 HELM 排在前两位，那么执行者按队列干活就是在制造假绿灯。问题不在人不守纪律，而在裁决与投影之间没有机器可消费的契约。
- 实现：`entries[].paused_scopes` 成为唯一结构化暂停字段；只认 `status=done` 且未被 `superseded_by` 取代的条目，按 project code 整段排除。生成器不解析散文里的“暂停”，字段缺失的历史账本保持原顺序，避免从文字猜测造成误排除。
- 影响：`diff_queue_risk` 现在同时校验队列成员与风险注解；暂停导致成员缺失也算可复算漂移，不能靠手删账本条目绕过。
- 文档：`docs/05-循环协议.md` 补充 SELECT 的暂停规则；模板与示例工具副本同步。
- 边界：本版只提供机制，不替任何项目写入 `paused_scopes`；把既有裁决结构化和重绑账本仍需在目标项目单独批准执行。
- 实测代价：单测 473 → 476（+3）；权威模板、示例副本与方法仓自举账本同步。

## [2.20.0] - 2026-11-23

**四项疑似缺陷独立核实后的证据口径收口**：先复现再判定，按判定分四处落地，不把“看起来像 bug”直接当 bug 修。

- 第一性原理：本项目的承诺是“完成度不是写出来的，是从证据里算出来的”。四组现象的共同根因都是**权威源与消费端断开**：草稿码绕开 codec、测试报告不绑定源码、文档抽码另起规则、人写数字不回读校验器。因此修法是“权威处严格、比对处可解释、计数只从代码派生”，不放宽既有判据。
- A（部分成立，commit `ad13c5d`）：`discover_project.sanitize_code` 收敛段内非字母数字字符，`init_project.py` 在 adopt 落盘前用唯一 codec 校验草稿；非法码返回 2 并报出草稿文件、原码、建议码与“四段式”口径。声称的“必须人工精简草稿”属既定设计，未采纳。
- B（部分成立，commit `8c0bc62`）：`run_tests.py --source-dir` 把被测源码纳入 `evidence_binding.inputs`；README 改为按绑定内容陈述承诺，缺省仍只绑测试文件，避免改变既有 38 文件口径。实测仅改源码即触发 `changed:ledger_feedback.py`，verified 回落 declared。
- C（部分成立，commit `8abd095`）：反向双报复现；畸形码并非“静默接受后落盘失败”，而是被宽松抽码静默丢弃或触发空列 unpack 崩溃。`trace_common` 统一候选扫描与四段式归一，`architect_from_docs.py` 对非法码 fail-closed 并给出文件/行号/合法写法，空能力列回退到已抽编码；`compare_graphs.py` 新增 `shadow_pairs` / `shadow_match`，同义异码仍保留 planned_only / actual_only 与专家口径，只加“疑似同一能力”提示，不自动合并。发布前完善：`shadow_pairs` 全量对进 JSON、人读报告单列小节，warnings 仅显示前 5 组并指向 JSON，避免大批量同义异码淹没摘要。
- D（已证实，commit `494f62d`）：README 7 处写 30 条，而 `verify_ledger.py` 的 `add()` 去重后是 31 条；`literal_drift` 因词表不认“条”且 expect 无该键而漏检。现在 `expect.invariants` 由该文件的 AST 派生，词表纳入“条”但排除“第 N 条”序号与小于 20 的子集计数。新旧门禁对齐后共修正 52 处字面量（含 README 7 处与首次暴露的 24/26/27/30 条历史口径），派生文档由既有生成器重算；最终扫描 108 文件、0 漂移、10 处历史复核。`feedback/` 未改。
- 实测代价：单测 461 → 473（+12），发布前门禁内单测 473/473 passed、耗时约 220 秒；版本重绑按官方升级流程执行 M3/M4/M5/M7 与一次同版 M5 增量重绑，`method_assets` / `installed_assets` / `ontology_digest` 最终为 `5c1e275a20b4e337` / `145683f532bc89ab` / `72b9e5bb96da3ad0`，自举账本与看板 EMBED 同步。全量门禁 16 阶段全绿；`feedback/` 未改，`feedback_closed = 7`。

## [2.19.0] - 2026-11-22

**风险下降判据与关闭回路**：把「信号变旧」「风险下降」「人工裁决关闭」三件事分开。

- 新增 `docs/36-风险下降判据.md`：severity 与 freshness 正交；风险下降须同主体、同口径、
  方向改善且持续，并最终由 operator 写入显式关闭决策。衰减、跨母体、单点、猜指标一律 fail-closed。
- `runtime_signals.py` 新增 `extract_metric_trend` / `risk_outcome` / `signal_disposition`：
  只读对照客观指标方向与衰减方向（`divergent/aligned/n/a`），并从账本决策判定关闭状态。
- 关闭判据复用既有决策 schema（evidence 锚点 + 有效 status + 显式关闭意图），
  「引用但不关警报」正确判 `open`；观察器永不自动关闭。
- 测试 446→461；真实事件实证异口径链与单点值均拒绝；方法仓与目标仓的纯函数逐字节一致。

## [2.18.0] - 2026-11-22

**投影新鲜度可见化**：陈旧信号不能再伪装成风险下降。

- 新增 `signal_age_days` / `decay_factor`：显式 `as_of` 才启用线性衰减，7 天过期出队；
  无时间 / 不可解析 / 过期一律 fail-closed。
- `project_signals(..., as_of=...)` 输出 `observed_at / age_days / decay_factor` 使投影可复算；
  不传 `as_of` 保持既有形状。
- 目标仓投影工具 `--apply` 缺 `--as-of` 直接 BLOCK；新增只读反馈报告说明「衰减只表示信号变旧」。

## [2.17.0] - 2026-11-21

**运行时映射 fail-closed**：operator 警报不得变成补证据任务。

- `project_signals` 过滤 `alert-operator` 类信号；COVERAGE 别名移除裸 `coverage/frontier` 字面词，
  防止按文件名把运行时缺陷误挂到无关能力点。
- 补两条回归测试；重建投影后两条 operator 信号从 `next_queue` 撤回，记为显式 open 警报。

## [2.16.0] - 2026-11-21

**投影新鲜度不变量**：健康度明细不能再落后于测试证据。

- 新增第 31 条不变量 `analytics_test_results_detail_valid`：从 `test_results.cases` 实算 pass/total，核对 `summary` 与 `test_pass_rate.detail`，不一致即 fail-closed。
- 修正 v2.15.0 遗留的明细陈旧：437/437 报告下健康明细仍写 418/418；本版按权威口径重算。
- 第 31 条归入已有分析层能力 `METHOD.GOV.ANALYTICS.14`；新增 `docs/35-投影新鲜度不变量.md`，验证器三份副本同步。

## [2.15.0] - 2026-11-21

**运行时风险入口**：让 `next_queue` 既能回答“缺什么证据”，也能回答“现场正发生什么”。

- 新增 `scripts/runtime_signals.py`：从 `STATE/events/*.md` 解析 `## E<n>` 事件块，产出带 `source_file / id / confidence` 的可追溯信号；unknown 与无域命中 fail-closed。
- Slice 1 域级重排：在内存副本按 `(-risk, completion, code)` 抬高风险域，不写盘、不改等级/证据。
- Slice 2 精确映射 + 生成器接入：`capability_hits / project_signals / apply_risk_signals_exact` 按显式 code → 完整 code → 语义词表映射能力点，歧义即丢弃；`build_capability_model.py --runtime-signals` 只在命中时注入 `risk_score / risk_signal / risk_evidence`，`--check` 同步检查风险漂移。
- 真实只读取证：17 个事件块 → 3 条精确投影；队列头号任务由“补证据”转为带原文可追溯的运行时风险点，原 rank1 降 rank3。收紧泛词「覆蓋」后，非审计事件不再误伤。
- 新增能力点 `METHOD.GOV.RUNTIME.16`、`docs/34-运行时风险入口.md`、两份脱敏取证报告；测试 418→437，方法版本升至 2.15.0。

## [2.14.0] - 2026-11-21

**推广探路驱动的目标编排加固**：让循环能表达治理目标、能识别空转、能在验证门 fail-closed。

- `goal_ledger` 新增 `method_version`（语义版本比较）与 `level_progress`（能力等级相对基线提升）两个判据指标，含参数校验与未知 op 一律 false 的 fail-closed 语义。
- `goal_loop` 新增进展指纹（任务 + 相关能力等级 + 方法版本）与 `stall_limit`（默认 2）：连续无进展即 `stagnated` 暂停并给四要素结构化提议，不再烧满 `max_loops` 后才失活；新增 `--stall-limit` CLI。
- 第 30 条不变量扩展：账本侧拒绝非法新判据（未知 metric / 非法版本 / 缺 baseline）；单测新增 9 例。
- 取证报告 `feedback/GOAL-PROMOTE-DRYRUN.md`：在干净 clone 上以 v2.13 验证器复跑推广目标，发现旧账本 43 处 `unbound_verified` 脏数据在验证门被正确拦下（报告初写 5 处系验证器只打印前 5 个）——推广的第一道门是账本合规，不是目标循环。人批准后按可复算路径在 clone 修复全部 43 处（bound 29 保 verified / 其余 14 降 declared + 派生 issue），验证门升至 30/30 全绿，复跑正确触发 `stagnated`。

## [2.13.0] - 2026-11-20

**目标编排监督者**：在授权预算内对单一目标做受控自动循环，方向锁定、人批准调整。

- 账本新增 `goals/1`：目标对象、方向锁 `sha256(description+success_criteria)`、机读成功判据、`max_loops/current_loop` 预算、状态机与逐动作审计。
- 新增 `goal-orchestrator` 专家与 `goal-orchestrate` 技能：只读监督者，不直接写事实源。
- `agent_gateway` 新增 `goal-create/propose/approve/reject/advance/achieve/deactivate/pause/resume`；create/approve/reject 必须人 `--approved-by`，其余由预算授权但仍走统一审计。
- 新增 `scripts/goal_loop.py`：默认 dry-run，每轮重路由 → 队列 → expert-run 计划 → verify_ledger → 方向检查 → 推进 → 判据评估；超预算 `deactivated`，达标 `achieved`，输出结构化轨迹与待批准命令。
- 路由新增 `goal` 意图高置信指向 goal-orchestrator；第 30 条不变量 `goal_loop_valid` 守护方向锁与终态纪律；升级 M9 初始化 goals 字段。

## [2.12.0] - 2026-11-20

**本地 D3 离线交互**：在不联网、不引后端、不改事实源的前提下，让看板能追、能试。

- 引入本地 `templates/vendor/d3.v7.min.js`（v7.9.0），模板以相对路径加载；缺失时三个视图自动回退原生 SVG / DOM。
- Python 新增 `analytics.timeline` 与 `analytics.lineage`（`trace-lineage/1`）：趋势横轴摘要与“能力→决策→证据→状态”树，全部只读派生。
- D3 强化能力热力图与成熟度趋势，并新增可展开/收合的“追溯链”视图；点击节点钻取证据。
- What-if 同步更新趋势末点、追溯状态节点和变更高亮，仍只改 `VIEW_DATA` 内存副本。
- 新增第 29 条不变量 `analytics_d3_projection_valid`、能力点 `METHOD.GOV.D3.15`、决策 `D-009` 与 `docs/32-本地D3可视化.md`。

## [2.11.0] - 2026-11-20

**可视化分析层**：把账本数字翻译成可判断的热力图、趋势、证据链与 What-if。

- Python 生成层新增 `analytics`：能力点 L0–L5 时间序列、与前一快照的差异摘要、健康度五维、推荐行动与健康增益；`next_queue` 卡片带 `health_impact`。
- 看板新增「能力热力图 / 成熟度趋势 / 任务卡片墙」三个视图，原有 `data-v` 全部保留；工作台补五维健康度进度条。
- 热力图、趋势图、卡片墙共用证据链钻取面板；`localStorage` 标记自上次查看以来变化的能力点与工作项。
- What-if 只在内存副本中试算，不写账本、不改不变量；Python 与前端共用同一组健康度权重。
- 新增第 28 条不变量 `analytics_maturity_valid` 与能力点 `METHOD.GOV.ANALYTICS.14`；新增 `docs/31-可视化分析层.md`。

## [2.10.0] - 2026-11-20

**工作台视角**：突破「账本列表 + 一堆标签」的原框架，默认落点改为工作台。

- 打开先看「今日焦点」：阻塞 / 失败用例 / 证据待补三张结论卡，各自带处理入口。
- 新增可信度条：证据新鲜度、verified 覆盖、完成度、报告绑定、数据来源徽标第一眼可见。
- 新增入口矩阵：把工作项 / 架构图 / 数据流 / 能力地图 / 术语 / 设计理念收成可下钻卡片。
- 下一轮队列从 SELECT 缺口派生，焦点工作项按阻塞优先；搜索现在能过滤工作台与图形节点（命中高亮）。
- 图形区支持窄屏横向滚动；上下文与页脚标明数据来自内嵌快照还是实时 JSON。
- 新能力点 `METHOD.GOV.WORKBENCH.13`，能力模型 12→13；单测 381；修复升级器把 2.10.0 当旧版本比较的语义版本缺陷；主项目推广仍待确认。

## [2.9.0] - 2026-11-20

**架构图与数据流**：把「为什么这样设计」和「数据怎么流」做成可下钻的看板投影。

- 新增「设计理念」视图：七条原则，每条含为什么 / 界面落点 / 反例；上下文条可一键进入。
- 新增「架构图」视图：权威源 → 生成器 → 投影 → 视图四层 SVG，节点带实时计数并可点击/键盘下钻。
- 新增「数据流」视图：声明链、写入链、本体链三条链路；每条边标注当前账本规模，数字来自 `DATA` / `ONTO_TERMS`。
- 导航降噪：首屏 7 个高频入口，其余收进「更多视图」；跳进隐藏视图时自动展开。
- 新能力点 `METHOD.GOV.VISUAL.12`，能力模型 11→12；单测 379；守门测试先红后绿。
- 图形与理念都是投影，不新增账本字段、不复制第二事实源；主项目推广仍待确认。

## [2.8.0] - 2026-11-20

**看板体验**：只改呈现层，不新增账本字段、不改判定规则、不复制第二事实源。

- 权威模板新增语义结构（skip link / nav / main / footer）、粘性导航、当前视图上下文条；
  搜索词与钻取作用域以可移除 chip 显示，统计卡可直接跳转到对应视图。
- 搜索框加清除按钮，`/` 聚焦、`Esc` 清除；展开/收起带状态与 `aria-expanded`；
  小屏两列、减少动态效果、打印样式。视图元信息由 `VIEW_META` 描述，不存账本事实。
- 新契约测试 `tests/views/test_board_views.py::test_board_ux_contract` 先红后绿；
  能力模型 10→11（10 verified + 1 declared，BINDING.07 负向探针保留）；
  单测 378。看板骨架由 `board_contract.normalize` 带批准人归一化到方法仓与示例。
- 方法仓账本补录 D-005 发版决策，`METHOD_VERSION` 2.7.0→2.8.0；主项目推广仍待确认。

## [2.7.0] - 2026-11-20

**真实自举 + 看板接本体**：修复「方法论仓库不用自己的账本开发自己」的断链，
让账本重新等于真实开发历史；看板术语视图从纯硬编码改为消费本体投影。

**A · 自举闭环**：
- 方法仓账本此前停在 v2.3.0、无 `governance_meta`（从未走过 M1-M8）。
  本版补齐版本轴绑定字段：`method_version=2.7.0` / `method_assets` / `board_skeleton` /
  `installed_assets` / `ontology_digest`，全部由 upgrade apply 生成（带批准人）。
- 补录 v2.4.0 / v2.5.0 / v2.6.0 三条实际已发生的发版决策（status=done，
  证据指向真实 CHANGELOG / 交付卡 / 实现脚本），走 `ledger_io.write_ledger`
  唯一写入口，看板 EMBED 同步。
- 三个新元工具登记为方法仓能力点（`METHOD.GOV.RESTATE.08` / `ORCH.09` /
  `ANNOT.10`），测试静态 import 实现可 bound；能力模型 7→10，
  9 verified + 1 declared（BINDING.07 负向探针诚实保留），
  `账本=f(registry,仓库,报告)` 逐字段可复算。
- 新增 `tests/meta/test_dogfood.py` 守门测试（6 条），先红后绿锁定自举状态。

**B · 看板术语接本体**：
- 权威模板新增第二个数据段 `ONTO_TERMS`（与 EMBED 同范式）：由
  `board_contract.normalize` 从 `verification/generated/ONTOLOGY.json` 注入 11 条
  `ubiquitous_language`，骨架摘要归一化该段以保持稳定。
- 「术语与实现」视图新增「本体投影词表」区（标注机器派生来源），
  与原 21 条概念解说、6 条思路、7 条实现并列——两类术语语义层次不同，
  不相互替代。`ledger_io.sync_board` 只管 EMBED，不触碰本体段，无写入冲突。
- 方法仓 + 示例看板骨架统一归一（digest `ba37cd40…`），M6 迁移推送。

无新治理不变量、无新账本字段；本体投影与来源投影范式不变。
全量门禁 EXIT=0、377 单测、27 不变量绿。

## [2.6.0] - 2026-11-20

**来源投影与完成定义**：借鉴外部方法论「让 AI 产出与人确认可区分」的思路，
但**不往账本加字段**——issue 早有 `source=derived`/`derived_from`（机器控制）与
`owner`/`owner_note`/`detail`（人补、重算保留），decision 早有 `status: proposed→done`。
再加 `origin` 字段就是同一事实两处表达，违背单一事实源。

- `provenance_view.py`（新增只读投影脚本，进 scripts 摘要但不进治理工具副本）：
  `projection = f(账本)`，把 issue/decision 既有字段按 `[AI推断]`（勿手改）/
  `[人确认]`（人补）白名单分组；从任务卡 `target_level`+`missing_evidence`
  派生 `definition_of_done`（含 `verified⟺bound` 达标条件与可运行复验命令）。
  不写回账本、不改 27 不变量、不参与写入链——P2「不改治理规则」由此保证。
- 黄金范例 `examples/golden-walkthrough/`（可运行、可复算、零写盘）：六步串起
  复述门→路由→编排→批准包→来源投影→完成定义；演示 fail-closed 对照。
  放在 examples 不进资产摘要，不触发额外整包安装。
- 新文档 `docs/26-来源投影与完成定义`；10 条单测（先红后绿）；版本 2.5.0→2.6.0。
- 七模型 YAML / 8 段硬暂停 / code-paas 一律不引入。

## [2.5.0] - 2026-11-20

**专家团自动编排：把路由链变成可执行分工 + 人工批准包**。P0 先修路由，
P1 再让「链 → 行动」落地——目标是尽量全 AI 驱动，但保留人必须保留的批准点。

**P0 · 路由修复**（不新增资产）
- 未识别的非空指令 → `needs_clarification`，点名 `intent.json` 复述路径，
  `confidence` 诚实降为 `low`；空意图仍按现状默认路由，向后兼容。
- `route` 意图恢复为合法强候选，由 `expert-router` 承接（只读、不写入），
  并补齐其专属只读命令集（原落到默认 `--help`）。
- `route.handoff.chain` 新增多跳交接链（3 跳，确定性），为编排器铺路。

**P1 · expert-run 编排器**（新元工具 + 新技能，触发整包升级）
- `expert_run.py`（新增，不进治理工具副本）：沿交接链展开逐跳专家契约
  （skills/writes/EXPERT.md）+ 命令分类（readonly/approval/manual）+ 人工批准包。
  **零新判定权**：负责人/链/命令全部来自 `route_expert` 与 `EXPERT_CARDS`；
  **默认 dry-run 零执行**：不跑命令、不写文件、不碰账本；
  **fail-closed**：路由未通过时 chain 与批准包为空，只给 halt_reason。
  结论 `run = f(intent, target, route_expert, EXPERT_CARDS, commands_for)` 可复算。
- 新技能 `expert-run`（21→22）+ `docs/25-专家团自动编排` + 11 条单测（先红后绿）。
- 命令分类保守：写授权标志压过只读标志，内联 `python3 -c` 归 manual，
  宁可归 approval 不误判 readonly；批准包命令透传真实 target，复制即可执行。

## [2.4.0] - 2026-11-20

**复述门：让意图被听懂之后再路由**。v2.3.0 建立专家团闭环后暴露一个真实的洞：
`route_expert.py` 面对「让专家团接管全流程」这类编排元指令返回 `intents=[]`，
照常路由——意图没被听懂，机器却往下走了。本版在路由之前补一道只读门禁。

- `intent_restate.py`（新增元工具，不进治理工具副本）：把人话变成结构化
  `intent.json`（意图/能力 code/写入范围/开放问题），再用真实 registry 与
  账本机器校验。8 道校验延续 v2.2.0「声明权 ≠ 伪造权」：防幻觉能力码、
  只读意图越权写入、多意图竞争、元指令未披露都会被拦。结论三态
  `allow / need_clarification / reject`（退出码 0/1/2），`结论 = f(声明, registry, 账本)`
  可复算、只读、零第三方依赖。
- `route_expert.py` 接入前置：新增 `--intent-file`，提供时先跑复述门，非 allow
  即 `route.blocked=true` 并把 `fix` 并入 `needs_clarification`；不提供时行为
  与旧版完全一致（向后兼容）。
- 新增技能 `intent-restate` 与 [24-复述门](docs/archive/24-复述门.md)；更新 README /
  10-AI集成 / 12-专家路由 / 19-专家与技能可用的技能数与引用。
- 11 条单元测试（routing 模块）全绿；原型阶段经 10 个边界样本压测，先红后绿
  修掉「只读越权写入」与「多意图竞争」两个真实漏洞。
- **评估并否决图形化检查方案**：外部图形建模 prompt 规范零代码、不可机读，
  违背可复算，不纳入资产，只作给人看的展示投影参考。

## [2.3.0] - 2026-11-20

**派生 issue 闭环 + 方法仓自举**。v2.2.0 让 `verified⟺bound`，14 个能力诚实
降级——但只报警不闭环的红灯会退化成红灯疲劳。本版把「非 bound 能力」自动
投影成可认领的 issue，并让方法仓先用这套门禁治理自己（dogfood），验证可靠
后再推广到真实项目。

- `derived_issues.py`（新增工具副本，工具数 5→6）：`issue_set = h(binding_status)`。
  每个非 bound 能力恰好一条 `source=derived` 的 issue，固定 id、机器控制
  status/severity/close_condition，人工 owner/owner_note/detail 一律保留；
  能力转 bound 自动关单并写依据。`close_condition.kind` 复用 `capability_verified`
  （v2.2.0 起等价 bound），不新增关单语义。
- 不变量 #27 `binding_issues_derived`（26→27）：非 bound 缺 issue、或已 bound
  仍 open，均 fail；旧账本无 binding_status 时 na。
- 生成器 `--check` 覆盖派生 issue：手删/篡改 issue 报漂移，可复算判据扩展为
  「账本 = f(registry, 仓库, 报告)」含 issue 投影。
- **方法仓自举**：`governance/` 落地方法仓自身（6 个主链脚本为能力点），
  同一套绑定门禁、派生 issue、27 不变量先作用于方法仓自己。
- 配套：init_project / upgrade TOOLING / scale_probe / check.sh / file_layout /
  method_assets / 测试清单同步登记第 6 个工具副本；ontology 重建。

## [2.2.0] - 2026-11-19

**绑定硬门禁：verified ⟺ bound**。v2.1.2 把「声明的测试是否真测到实现」以
shadow advisory 晒了半个月，证明判据判得对（10 个 unbound 能力全库零测试
触达实现）；本版把它升为硬门禁，堵死**「声明权 = 伪造权」**——v2.1.x 只要
往 `caps[].tests` 塞任意一条 pass 测试路径就能把能力刷成 verified。

- `judge_tier(unit_tests, report, binding_status)`：`verified` 改双条件，
  必须有报告 pass **且** 符号绑定 `bound`；via1/unbound/no_impl/no_tests
  一律降 declared（via1 隔一层编排不算直接证明）；
- 新 `binding_status_of_tests()` 从 `binding_advisory.py` 抽出，生成器在
  `build()` 内基于**实际证据**（`ev["unit_test"]` + `ev["impl"]`）计算，
  不是 registry 原始声明（demo 用 hints 派生，两者不同源）；`binding_status`
  写进账本 cnode；
- 第 7 条不变量 `verified_tier_traceable` 扩展：verified 必须带
  `binding_status=bound`，手改 tier 或抹字段都会被抓（2 条负向用例）；
- 4 条 judge_tier 负向用例（unbound/no_impl/via1 拒绝、bound 放行）+ 2 条
  防篡改用例，构成「伪造通道被堵」的双向证明；
- `EVIDENCE_TIER_SPEC` / docs 03、08、11、23 同步；ontology 派生重建。

主仓预期：verified 43 → 29（恰好等于 bound 数），14 个存疑能力诚实回落
declared。registry 数据未动——不靠改声明把数字做绿，靠机制让数字不可伪造。

## [2.1.2] - 2026-11-19

**证据绑定与资产对账**。v2.1.0 把证据来源钉死在 registry 声明，但留下两个
「写了就信」的死角：声明的测试与声明的实现之间**配对**是否成立，靠文件名
关键词猜；同一份专家/技能资产，安装器与路由器各算各的摘要，后者算完只打印
不对账。本版把两个死角都放到灯下。

### 符号级证据绑定 advisory（shadow 门禁）

- 新增独立模块 `binding_advisory.py`（生成器保持 1439 行，低于 1500
  模块大小硬限；`resolve_declared`/`glob_files` 由生成器注入，避免循环
  import）；`SymbolIndex` 让测试 import 的名字沿 `__init__.py` 再导出链
  解析到定义文件，按项目就近消歧（`projects/<x>` 内不串味）；
- 每次重算输出 `[BIND]` 摘要与逐条 `[UNBOUND]` 告警：bound（直接绑定）/
  via1（经一跳编排层触达，附桥接文件）/ unbound / no_impl / no_tests；
- `--binding-report <path>` 输出机器可读 JSON，供映射修正的人审消费；
- **不改 level / tier、不影响退出码**——判据先在 CI 晒出问题、被证明
  判得对，之后才升级为硬门禁。实测主仓 47 能力：bound 29 / via1 3 /
  unbound 10 / no_impl 1 / no_tests 4。

### 资产摘要统一与对账

- `route_expert.py` 的摘要规范化与 `asset_bundle.py` 的 `sha256-files-v1`
  完全一致（安装前缀 + 按路径排序 + 尾换行）：同一份资产从权威源算与从
  安装副本算得到同一个值；
- `--check-assets` 不再只打印摘要：清单存在时逐文件比对 sha256 + 整包
  摘要对账，任一不符即 fail-closed；无清单时显式 `manifest_checked=false`；
- 负向证明：篡改任一副本一个字节，逐文件与整包同时报警（3 个新用例）。

### 两条新不变量（24 → 26）

- **#25 `work_items_owned`**：未完结（open/doing/blocked）的工作项必须写
  owner（人或专家名），写不出必须写 `owner_note` 说明缺口。AI 不凭空指派
  owner——规矩不是替谁填，而是让缺口可见；
- **#26 `installed_assets_binding`**：`.workbuddy` 只读副本逐文件 sha256
  与 `ASSET_MANIFEST` 一致、整包摘要与账本 `installed_assets.digest` 一致
  （未安装资产时 na）。副本被改、清单过期、账本漂移三者任一即 fail。
  该不变量随 verify_ledger 部署，主仓 CI 与 pre-commit 无需新增步骤。

## [2.1.1] - 2026-11-19

**术语与实现视图**。看板此前有十个视图，全部回答「账本里有什么」；
没有一个视图回答「这套方法论怎么读」。新接手的人看到 D-NNN、verified、
漂移、M1–M8 这些词，只能翻文档逐个查——而文档与页面分离，注定漂移。

本版在看板新增第 11 个视图「术语与实现」，三个分区：

- **专有词汇表 / 术语释义**：20 条核心术语（账本、取代链、registry 声明、
  L2/L3/L5、verified/declared、漂移与 `--check`、可复算、干净检出、
  方法仓、三副本、四层摘要、append-only、fail-closed、专家路由…）；
- **编码思路**：6 条原则——单一事实源、派生优先、证据先于权威、
  两级门禁分工、破坏必经人批准、摘要绑定一切；
- **关键实现解说**：7 个关键件的职责与判定逻辑
  （生成器 / 不变量校验 / 测试报告 / 升级迁移 / 看板契约 / 资产安装与路由 /
  双仓门禁）。

### 纪律

- 内容与仓库实现同源：解说的是**当前实现**，不是愿景；改实现必须同步改模板；
- 视图数据是模板静态内容而非账本数据：术语是方法论事实，对所有项目一致，
  所以放权威模板，随 M6 归一化推送，禁止项目内手改；
- 遵守既有契约：分批走 `PAGE_SIZE`，样式只复用既有类，搜索框可过滤术语，
  视图契约测试同步锁定新锚点；
- 版面文档「十个视图」改为十一个；骨架摘要变更由各项目经 upgrade 重绑。

### 复验

- 模板契约测试新增 4 个锚点断言（`data-v="glossary"` / `renderGlossary` /
  三个内容数组）；
- `check.sh` 全绿（含脱敏：视图内容不含来源项目内部名词）；
- 示例项目看板经 `normalize` 重建，骨架摘要与权威模板一致；
- 目标项目经 `upgrade apply` 重绑后：账本不变量全绿、`--check` 无漂移、
  `upgrade verify` 全过。

## [2.1.0] - 2026-11-19

**声明驱动证据**。v2.0.3 让账本只描述仓库里有的东西；这一版追问下一层：
账本描述的东西，是不是它自己？

v1.8.0 曾让生成器从账本既有 `evidence` 派生 hints，形成
「账本 → hints → 证据 → 账本」的闭环。表面上是省配置，实质是自证。
实测办法很直接：把 47 个能力的 `evidence` 全部抹空再重算——
**20 个 L5 全部塌成 L2，verified 从 20 归零**。那份账本从仓库里重建不出来。

同一次审计还查出三类真实污染：

- **跨项目**：项目根写 `.` 时，`unit_test_dir` 展开成 `projects/*/tests`，
  于是内容项目能力的「摄入/发布决策」拿了 4 个交易项目的决策测试当证据；
- **同形异义**：`security` 同时是「证券池」与「安全边界」，安全边界能力
  因此挂着 3 个证券池测试；
- **宽词碰撞**：`risk` / `portfolio` 让两个不同能力共用同一份四件套，
  其中还混进了部署脚本测试。

### 本版内容

- registry 新增 `caps[].tests` / `caps[].test_records`：精确路径声明，
  逐条校验「存在且已入库」；声明了却找不到的文件按缺失处理并打印 `[WARN]`；
- 删除 `evidence_hints()`：生成器不再回读账本派生证据，`hints` 只来自 registry；
- 测试/记录扫描限制在能力所属项目子树（由 `impl` 前缀推导），杜绝跨项目串味；
- 新增 `--check` 漂移门禁：重算结果与已写账本不一致即 `exit 1` 并打印差异，
  把「账本 = f(registry, 仓库, 报告)」变成可执行判据；
- 新增 `tests/core/test_declared_evidence.py` 5 条负向证明：账本内容不得影响
  派生结果、声明缺失必须降级、扫描不得跨项目、差异比较能发现漂移；
- 目标项目 47 个能力全部改为显式声明：移除 5 条跨项目证据、3 条同形异义证据、
  若干宽词噪声，补入 24 个此前未被匹配的真实测试文件；
- 验收判据 `no_regression_guard` 从「必须有 evidence_hints」改为
  「必须有证据解析入口（`resolve_declared` 或 `evidence_hints`）+ `no_regress`」。

### 结果（目标项目实测）

| 指标 | 2.0.3 | 2.1.0 |
|---|---|---|
| 抹空证据后重算差异 | 20 个 L5 → L2，verified 0 | **0 处差异，verified 仍 43** |
| 声明测试文件 | 0（全靠账本自证） | 133（全部入库） |
| verified | 20/47 | **43/47** |
| 报告用例 | 182（24 文件） | **1290（127 文件）** |

仍未 verified 的 4 个本来就一条测试都没有（RSCOV.04 / ARES.DECIDE.02 / HELM×2）——
空就写空，不拿别的项目的测试凑数。

### 边界

- 声明只校验**存在与归属**，不校验语义相关性；「这个测试是否真的在测这个能力」
  仍需人审。本版做的是把这件事变得可 diff、可复核，而不是自动化判断；
- 本轮 133 个声明文件里有 6 个在干净检出里跑不绿（集成测试需外部服务、RSS/浏览器需网络与凭据），
  它们的能力保持原状，未计入 verified；
- `manual` 型关闭条件仍需人主动关闭；多副本同步税未处理。

## [2.0.3] - 2026-11-19

**路径全集补丁**。v2.0.2 把强制点搬到了机器上，随即暴露了机器上第一条真话：
主仓 24 条不变量在本机全绿，在干净检出里必红 2 条。根因不是账本写错，而是
生成器把「本机文件系统」当成了「仓库事实」——它把被 .gitignore 的 `data/`、
`logs/`、`*.egg-info` 和一份未入库的临时测试写进了架构树与证据索引。

于是出现最坏的一类绿灯：它只在作者机器上成立，别人一 clone 就是假的。
CI 因此只能加一张「本地产物放行名单」——而放行名单本身就是说谎的许可证。

### 本版内容

- 生成器新增 `RepoScope`：路径全集取自 `git ls-files`，仓库里没有的路径一律
  不进账本（源码扫描 / 单测证据 / 测试记录 / 文档索引 / 组件树全部收窄）；
- 非 git 环境退回文件系统全集，但打印 `[WARN]` 自报未核对，不假装验过；
- `norm_existing_path`：「存在但未入库」视同不存在，让 registry 指向仓库外
  文件这件事在校验阶段暴露，而不是悄悄写进账本；
- 新增 `tests/core/test_path_scope.py` 6 条负向证明：先造出本机有、仓库没有的
  文件与目录，再断言它们不出现；
- 主仓删除 CI 的 `doc_paths_exist` / `component_paths_exist` 放行名单，
  门禁回到「任一不变量失败即 exit 1」；
- 文档：`docs/08-可信性校验.md` 新增「路径全集：账本只描述仓库」一节。

### 边界

本版只保证「账本不引用仓库外路径」，不扩大证据覆盖（verified 仍 20/47）；
`manual` 型关闭条件仍需人主动关闭；多副本同步税未处理（模板改动仍需三处同步）。

## [2.0.2] - 2026-11-19

**业务诚信补丁**。v2.0.1 之后做了一次真实价值评估，暴露一个比任何功能都严重的问题：
24 条不变量全绿的同时，目标项目 3 条 `work_items` 全部已经完成却仍挂 `open`
（registry 已拆分、test_report.json 已存在、目标能力已 verified）。
结构自洽掩盖了业务说谎——看板与 `next_queue` 会指挥下一个执行者去做已完成的事。

### 本版内容

- 工作项新增 `close_condition`：`capability_verified` / `file_exists` / `manual`；
- 不变量 #22 `work_items_valid` 扩展语义：关闭条件已被证据满足却仍 `open/doing` 判失败
  （不新增第 25 条，避免契约膨胀）；判定不了的条件一律视为未满足，宁可漏关不可误关；
- `work_panel.py close` 支持 `--resolution` / `--close-condition`；声明了关闭条件的
  工作项关闭时必须写明依据，并记录 `closed_by` / `closed_at`；
- 修 README 两处漂移：测试文件数不再写死（以 `tests/MODULES.json` 为准）、
  删掉「不做 `registry/2` 数据迁移」这句与 v2.0.1 事实相反的话。

### 边界

`manual` 条件无法机器判定，此类工作项仍需人主动关闭；本版只保证「能判定的不许说谎」。

## [2.0.1] - 2026-11-19

**registry schema/2 容器版**。v2.0.0 修好了四段码生成，但 registry 仍是
`project` + 平坦 `modules[]`；多项目 monorepo 只是把项目段内嵌在模块码里，
本体 A4 的「registry 与 capability_model 项目基数一致」靠账本维持单项目掩盖。
本版把容器层契约化：新增唯一 codec，支持 `schema=registry/2` + `projects[]`，
同时保留单项目双读；目标项目的 registry 数据形状迁移仍须人批准、备份与重绑。

### 本版内容

- 新增 `templates/registry_codec.py`，统一 `code_namespace` / `cap_code` /
  `normalize_projects` / `iter_caps`，成为生成器、校验器与可追溯投影器的唯一 codec；
- 生成器遍历归一化后的 projects[]，summary.projects 不再硬编码为 1；
- 校验器不变量 #9 与 `trace_common.iter_caps()` 改为消费同一 codec，堵住
  `trace_common` 裸拼五段码的盲区；
- 第四工具副本 `governance/registry_codec.py` 纳入 TOOLING、布局契约、
  初始化与逐字节同步门禁；
- `acceptance/1` 第七层（L7）四项机器断言：`registry_schema_doc` /
  `registry_schema_test` / `registry_codec_contract` / `registry_dual_read`；
- `tests/core/test_registry_schema.py` 7 项专项覆盖双读、稳定码与唯一 codec。

### 边界

本版只交付工具链契约；真实 registry 从单项目容器迁移为四项目 `projects[]`
属于破坏性数据迁移，需人批准、带清单备份、append-only 审计与独立复放核实。

## [2.0.0] - 2026-11-19

**registry/2 多项目编码契约版**。承接 v1.8.0 交付核实与用户「a」（正式立项 v2.0.0
破坏性迁移授权）：v1.8.0 的工具层已能保证证据适配与不降级，但主仓 registry 的
`project.code=<ROOT>` + `module.code=<PROJ>.DATA` 会被生成器拼成 5 段码
`<ROOT>.<PROJ>.DATA.READY.01`，写盘后 24 不变量跌为 21 pass / 3 fail。本版从根上
修复编码契约：生成器新增 `code_namespace()`，module/cap code 均经它生成，
产出合法 4 段码并保持单项目模板双写兼容；P1 的真实 verified 升级随之可安全落盘。

### 决策依据（第一性原理）

「判据绿 ≠ 结果绿」：v1.8.0 的 `no_regress()` 靠剥离前缀对齐得出「降级 0」，
但写盘把 5 段码写进权威账本，校验器的 `CODE_RE`（4 段）立即判非法。教育是：
判据必须与写盘结果同格式，不能靠对齐技巧绕过。本版让生成器直接产出与账本、
校验器一致的 4 段码，从源头消除失配，而不是继续在判据层打补丁。

### 本版内容

- `templates/build_capability_model.py` 新增 `code_namespace(project_code, module_code)`：
  module_code 含项目段（首段大写）时直接用，否则补 project_code 前缀；
- `build()` 的 module code 与 cap code 均改经命名空间生成，无 5 段码泄漏；
- `acceptance/1` 第六层（L6）四项机器断言：`code_namespace` / `registry2_contract` /
  `no_prefix_leak` / `cap_code_format`；
- `tests/core/test_registry2.py` 9 项专项（双写 / 4 段 / 无泄漏 / no_regress 对齐 /
  真实账本 47 code 合法）；
- 单项目模板 `DEMO.DATA.READY.01` 双写兼容，示例项目不受影响。

### 顺延

| 版本 | 内容 | 状态 |
|---|---|---|
| v1.9.0 | Risk & Evidence（polarity / confidence / contradicting evidence）+ Agent Autonomy Ladder | 顺延 |
| v2.0.0 | `registry/2` 多项目编码契约 / P1 数据迁移 | **本版发布** |
| 待定 | Semantic Graph（Statement 再化 / K3 推理机 / 最小割集 RCA） | 顺延，须先满足 P1–P3（P1 本版满足） |

## [1.8.0] - 2026-11-18

**证据适配与不降级版**。承接 v1.7.0 交付核实与用户「先做 a」的真实执行：
P1 未被满足的根因不是「主仓没有测试」（主仓有 1,248 个自有测试文件、
12,186 个可收集用例），而是方法论仓与生成器的四处适配缺口。本版把这四处
缺口产品化为机器保证，**不碰主仓权威数据**；主仓 registry / capability_model
的修复作为独立的人批准数据迁移方案另行处理。

### 决策依据（第一性原理）

选项 A（人批准真实证据绑定）在写盘前被证伪： runners 能产出 19 passed 的真实
JUnit，合规映射也能让 `judge_tier` 命中 `verified`，但生成器用现有 registry
重算会把 47 个能力从 `L5:20/L3:22/L2:5` 降到 `L2:46/L0:1` —— 绿灯没拿到，
既有等级先毁。按「诚实 > 绿灯」「先确认数据正常再重建快照」停止写盘，
转以工具层根治：先保证重算不降级，再谈升级 verified。

### 新增：acceptance/1 第五层（L5）

四项机器断言：`evidence_adapter`（work_panel 布局探测 + classname→file + 空绑定拒绝）、
`no_regression_guard`（生成器 hints 派生 + 不降级门禁）、`l5_contract_doc`、
`evidence_end_to_end`。`only_preconditions` 范围仍为原 L4 三项，v1.7.0 语义不变。
统一门禁从 15 阶段扩到 16 阶段。

### 缺口 → 实现

- **A 空绑定判绿**：`work_panel.default_source_dirs()` 探测根 `src/tests` 或
  `projects/*/{src,tests}`；空 `evidence_binding.inputs` 时 `overall=fail`。
- **B JUnit 无 file**：`work_panel.classname_to_file()` 按账本 unit_tests 白名单
  反解 basename，命中不到返回空串（不猜）。
- **C 目录失配**：生成器 `_monorepo_dirs()` 把单目录扩展为 `projects/*` 同名目录。
- **D hints 失配**：生成器 `evidence_hints()` 从账本既有 evidence 派生文件名 stem。
- **不降级门禁**：`no_regress()` 比较 code→level，任何下降即 `[BLOCK]` 拒绝写盘；
  `--allow-regress` 仅供人批准的数据迁移显式绕过。

### 验证

真实探针报告（19 passed）在新模板上 `build()`：level 保持 `L5:20/L3:22/L2:5`、
降级数 0、`verified=9`；此前一次「降级 0」是 code 前缀失配造成的假阴性，已纠正。
264/264 单测、16 阶段门禁、`acceptance/1` 十项全 PASS。

### 边界

语义图仍顺延（P1 最终满足需主仓数据迁移 + 人批准）；主仓账本与 registry
在本版未被写盘；`ontology_digest` 因 SOURCE_FILES 含被改脚本而变化，S4 需重绑。

## [1.7.0] - 2026-11-18

「一致性与可适配性」收敛版。**修的是「规划与发布是否一致、无测试报告项目
能否诚实降级、未激活状态能否被账本表达」，不是新增治理对象**；已引入项目
需人批准重绑一次资产摘要。

### 决策依据（第一性原理）

用户授权落实 A（完整 S1 → S2 → S3 → S4 → 发版 + `P` 重绑），但语义图的三项
启动前置条件在本版起点全部未满足：P1 `P` 的真实 CI 报告（无 `tests/`、
无 `test_report.json`、47 能力仍 `declared`）、P2 `ontology.py check` 的 A2
可判定、P3 规划一致性机器断言。按 `feedback/ACCEPTANCE-1.7.0-PRECONDITIONS.md`
的 R4 / G6，**语义图顺延**，本版只做 R1–R3：不把 `declared` 伪装成 `verified`，
不把 6 条 `open` 观察勾成闭环，也不为改一句路线图单独发一版。

顺序不可交换：S1 固化证据 → S2 先把 G1–G3 落成 `acceptance.py` 第四层机器
断言并刻意红灯（13 阶段绿 / 2 阶段红）→ S3 实现 R1–R3 转绿 → S4 人批准
重绑 `P` → 发版。

### 新增：`acceptance.py` 第四层（G1–G3）

- G1 `roadmap_consistency`：抽 `docs/23` 第七节与 `CHANGELOG` 的 1.7.0 段落，
  断言两处都含 `v1.7.0 / v1.8.0 / v1.9.0 / v2.0.0` 顺延锚点与「收敛版」，
  且不再出现「v1.6.0 才做语义图」；由机器判定而非人眼复核。
- G2 `conditional_sop`：静态断言 `POST_UPGRADE` 三条取证命令带 shell 守卫与
  `SKIP / status=na`；动态在空 `tests/` fixture 上真实执行，断言不生成
  `governance/test_report.json`。`POST_UPGRADE` 长度仍为 19。
- G3 `activation_placeholder`：在临时副本上真实调用 `upgrade.apply()`，
  断言无报告项目写入 `governance_meta.activation`（`state=unbound`），
  且 24 条三态不变量仍 `23 pass + 1 na`、`all_active=false`。
- `scripts/check.sh` 新增第 15 阶段 `stage_preconditions`（`--preconditions`
  只跑 L4）；检测器自测由 16 个扩到 20 个，全部绿灯且不断言仓库红绿。

### 修复 / 收敛

- **R1 规划一致性**：`docs/23` 第七节改为顺延表，与本版 `CHANGELOG`、
  `RELEASE_CHECKLIST.md` 一致；失配不再靠人眼复核挂着。
- **R2 条件化 SOP**：`POST_UPGRADE` 的取证与 `sync-tests` 命令对无 `tests/`、
  无报告项目降级为显式 `na` + 可审计 skip 记录，绝不伪造报告。
- **R3 M8 `activation` 占位**：`plan()` 把 `governance_meta.activation` 缺失
  纳入 M8 触发条件；`apply()` 写入 `evidence-activation/1` 的 `unbound` 占位，
  使「证据能力未激活」成为可判定账本事实而非 `null`。`verify` 仍 12 项、
  `upgrade_complete` 仍九项判据，三态语义不回归。
- 顺带修 `scripts/ontology.py digest` 的非 `--json` 文本输出（`KeyError: 'mode'`）；
  该缺陷不影响任何摘要与门禁，S1 基线已如实记录。

### 版本提升的成本与边界

`METHOD_VERSION` 与 28 份资产 frontmatter 统一 1.7.0；`docs/16` 的当前示例值
同步，历史引用（tag `v1.6.0`、「v1.5.0 起」）保留。`ontology.py` 的
`SOURCE_FILES` 不含版本脚本、编号文档与 `acceptance.py`，因此
`ontology_digest` 不变；但 `scripts/upgrade.py` / `docs/23` / frontmatter 均在
`ASSET_GROUPS`，`method_assets.digest` 必变，`P` 需一次性人批准
`M4 + M5 + M7` 重绑并留新备份与回滚命令。

### 顺延表（与 `docs/23` 第七节机器校验一致）

| 版本 | 内容 | 状态 |
|---|---|---|
| v1.7.0 | 一致性与可适配性收敛版（R1–R3） | **本版发布** |
| v1.8.0 | Risk & Evidence（polarity / confidence / contradicting evidence） | 顺延 |
| v1.9.0 | Agent Autonomy Ladder | 顺延 |
| v2.0.0 | `registry/2` 多项目数据契约 | 不变，需人批准数据迁移 |
| 待定 | Semantic Graph（Statement 再化 / K3 推理机 / 最小割集 RCA） | 再次顺延，须先满足 P1–P3 |

未做（留后续）：语义图（P1–P3 缺一不可）、`registry/2`。设计内告警
E7 `cardinality_contradiction`、`evidence_rebaseline=na`、`scale_budget`
项目文件阈值均如实保留，未掩盖。

## [1.6.0] - 2026-11-18

验收契约与写入语义的收口版。**修的是「怎么证明修好了」和「证据会不会被自己删掉」，
不是新增治理对象**；已引入项目需人批准重绑一次摘要。

### 决策依据

v1.5.0 之后出现两个必须按序处理的问题：

1. 正文里的计数（六轴 / 18 步 / 11 项 / 八项）与 `upgrade.py` 的真实常量
   （七轴 / 19 步 / 12 项 / 九项）漂移了 27 处，而门禁全绿 —— 测试只证明代码自洽，
   不证明文档没有在骗人。
2. `ledger_feedback.py export` 的覆盖写会把已收敛的 triage 证据抹掉：
   第 19 步 SOP 在真实项目上重跑，观察包从 13 行变 10 行、4 条闭环证据全部消失。
   **反向回流闭环能产证据，却不能保住证据**，这是根因级缺陷。

顺序按「先定义验收，再改权威源」：S1 本地固化升级前后证据（不 push / 不打 tag）
→ S2 写会失败的负向回归与第 14 个门禁阶段（刻意红灯）→ S3 让三层验收转绿
→ S4 人批准重绑目标项目 → 本版统一发版。任何一步反过来做，都无法证明改动有效。

发版时否决了「把版本号从资产摘要口径剥离」：`upgrade.py` 既是权威工具又定义版本，
其 sha 属于 `tools` 轴与 `scripts` 资产；剥离等于让版本标识与规则内容脱钩，正是
本系统要防的第二事实源。**发版触发实例重绑是正确语义**。真正该解耦的是测试里的
硬编码版本号 —— `test_acceptance.py` 改为从 `upgrade.py` 动态读取。

### 新增：`scripts/acceptance.py`（`acceptance/1`）

- 期望值全部从 `upgrade.py` 的 **AST** 抽取（版本 / 七轴 / 1 pre / 19 post /
  12 个 verify id / 9 个判据 id），检测器里不写死任何计数。
- 三层判定：`L1` 字面量扫描手写源、资产与生成器源（含派生文件），按行级历史豁免
  区分 `drift` 与 `review`；`L2` 三份派生文档必须可由各自生成器复算；
  `L3` 用真实 export 探针验证观察包 append-only、已收敛 triage 证据不丢、
  `obs_id` 去重、重复导出幂等。
- `--check` 非零退出；`scripts/check.sh` 新增第 14 阶段 `stage_acceptance`。
- 16 个绿灯自测只证明检测器本身有效，不断言当前仓库是红是绿；S3 转绿后仍全通过。
- 扫描范围含 `scripts/*.py`，因此找出了 11 个文档复核没发现的根因：
  2 份派生文件的漂移源头在 **4 个生成器源码**里。只改派生文件会让 `L2` 立刻变红。

### 修复

- **`ledger_feedback.py` append-only**：新增 `merge_observations()` 纯函数，
  `export` 写盘改为「读既有行 → 按 `obs_id` 合并 → 既有行优先 → 确定性顺序」，
  已收敛 triage 证据永不被覆盖；`triage` 的整体重写语义保持不变；
  payload 的 `count` / `sha256` / `observations` 与 `merge` 统计反映实际写入结果。
  4 个新增回归，`docs/22` 补写入契约。
- **27 处计数漂移**：先改 4 个生成器源，再用 `--emit-md` 重算派生文件，
  从未手改 `docs/generated/`；10 处历史演进陈述逐条确认并补版本边界，不伪装成当前值。
  `upgrade.py` / `docs/16` 写明「计数以代码常量为准，由 `acceptance.py` 校验」。
- **`stage_scenarios` 误判**：原先唯一用 `git diff --exit-code`（与 HEAD 比）检查
  派生文件，把合法重算当成手改；统一到另两阶段的「临时重算 + `cmp`」只读口径。
- 因 `ledger_feedback.py` / `scenario_matrix.py` 属于 `ontology.py` 的 `SOURCE_FILES`，
  重算第七轴 `ontology_digest`：`c399ff18… → e258dec1…`。

### 版本提升的成本与边界

- `METHOD_VERSION` 与 28 份资产 frontmatter 统一 1.6.0；`docs/16` 的示例值同步，
  历史性「v1.5.0 起」保留。
- 本体的 `SOURCE_FILES` 刻意不含版本脚本，因此**升版本不改 `ontology_digest`**；
  但 `scripts/upgrade.py` 在资产摘要作用域内，`method_assets.digest` 必变，
  已引入项目需再跑一次 M4 + M5 + M7 并复验。
- 未做（留后续）：条件化第 1/2/15 步 SOP、M8 `activation` 占位、`registry/2`
  多项目数据契约。设计内告警 E7 `cardinality_contradiction`、
  `evidence_rebaseline=na`、`scale_budget` 项目文件阈值均未掩盖。

## [1.5.0] - 2026-11-18

本体投影层落地。**只改方法论仓库权威源，不触碰任何已引入项目的账本数据契约、
不自动升级任何项目、不改 `registry` 数据形状。**

### 决策依据

这套系统早就在隐式回答本体四问（实体 / 取值域 / 关系基数 / 公理），问题不是
「要不要有本体」，而是「要不要把散落的答案收成一份可机器复算的元契约」。
取证发现 `docs/STANDARD.md` 第四章只声明 4 类状态机、实际运行 9 套以上；
账本 `fields` 只自述 5 个字段而实际条目有 12 个；`registry.project` 是单数 dict
而派生能力模型有 4 个项目。**没有任何机器能命名这是一条基数公理违例**，
所以此前只能靠「不跑生成器重算」人为回避。

关键判断：本体一旦变成第二份手维护的事实，`registry.json` 的覆辙会原样重演。
因此唯一自洽的形态是 `ONTOLOGY = f(权威源)` 的**派生只读投影**：删光派生文件
也能逐字节复原。另外「状态词全项目统一」这句抽象本身是错的——9 套状态机属于
9 类实体，本体统一的是 `<Type>.field` 形式，不是取值。

顺序上本体必须排在 `registry/2` 之前：**先定义什么合法，再改数据长什么样**。

### 新增：`scripts/ontology.py`

- `build` 用 AST 从 `docs/STANDARD.md` 词表 + 6 个脚本的真实枚举 + 校验器
  `add()` 的 24 个不变量 id 抽取 TBox，输出确定性 `ledger-ontology/1`；
  每个来源带 `sha256`，每条关系带 `derivation` 与 `source_ref`（无孤儿边）。
- `check` 校验投影同步、来源绑定、幂等、声明值 ↔ 代码枚举一致、词表分型；
  `--target P` 只读检查三类漂移：`polyseme_violation` /
  `cardinality_contradiction` / `undeclared_entity` + `undeclared_value`。
  未升级项目记 `na`，不把「未启用」算成通过。
- `diff --target P` 复用 `ledger_feedback.make_obs` 输出
  `affected_axis=ontology` 观察，走 v1.4.0 四产物 triage 闭环；
  `emit-md` / `digest` 提供只读视图与摘要。写盘一律需 `--apply --approved-by`。
- 不引入 OWL / RDF / 图数据库 / 开放世界语义；零第三方依赖、无时间戳。

### 词表与第七轴

- `docs/STANDARD.md` 第四章改写为 **18 个 `<Type>.field` 分型取值域**，
  并把 `level` / `evidence_tier` / `severity` / `confidence` 四条序数尺度解耦。
  只改代码不改词表判 `undeclared_value`，只改词表不改代码判 `undeclared_entity`。
- `verification/generated/ONTOLOGY.json` + `ONTOLOGY.md` 为派生只读投影。
- `upgrade.py apply` 在 **M5 分支**写入 `governance_meta.ontology_digest`
  （第七轴，只存摘要不复制本体）；`verify` 新增 `ontology_binding`
  （`pass` / `na` / `warn`）。**8 条迁移与 19 步升级后流程保持不变**。

### 真实闭环

首次对存量多项目仓库运行 `diff`，把此前模糊的 monorepo gap 命名为
`cardinality_contradiction`（4 个项目 vs 单数 project，命中 A4），
并 triage 成 `tests/meta/test_ontology.py` 的负向回归。观察包从
**12 条 / 3 收敛**变为 **13 条 / 4 收敛**。

### 验证

- 新增 `tests/meta/test_ontology.py` 12 个回归（含「先失败后通过」、
  非法状态词、伪造单项目 registry、幂等、无批准人写盘被拒、第七轴绑定）；
  `tests/MODULES.json` 纳管 23 个测试文件。
- `scripts/check.sh` 新增「本体层」阶段（共 13 阶段），并在「升级与接入」
  阶段校验升级后的第七轴绑定。
- `docs/23-本体投影.md`；28 份资产 frontmatter 与 `METHOD_VERSION` 统一 1.5.0。

### 边界

`registry/2` 多项目契约仍留 **v2.0.0** 且需人批准数据迁移；语义图、
风险/证据语义、Agent 自治阶梯顺延 v1.6.0 / v1.7.0 / v1.8.0。

## [1.4.0] - 2026-11-18

反向回流闭环（L0 元层）落地。**只改方法论仓库权威源，不触碰任何已引入项目的账本
数据契约、不自动升级任何项目。**

### 决策依据

升级链原本是单向的：方法论仓库 → M1–M8 → 目标项目。真实试用踩到的坑如果只落在
目标项目的 `work_items` 里，下一个项目会重踩。两条判据决定顺序：

1. 治理系统的产出不是版本号，而是「下一个项目不再重踩」；测试全绿只证明自洽，
   不证明有效。
2. **基线不可后补**：升级后再采集，就永久丢掉了「升级前有哪些摩擦」。

因此「建反馈通道」必须排在「升级某个具体项目」之前，且两者不是二选一。

### 新增：`scripts/ledger_feedback.py`

- `export`：只读采集 `work_items` / `lessons.candidates` / `upgrade_log` /
  结构字段缺口 / 目标项目校验器的 `fail|na|warn` / 版本落差 / 校验器代际 /
  `--note` 人工补充，产出 `ledger-observations/1` JSONL。
- **绝不写目标项目**；写观察包需 `--apply --approved-by <人>`；
  `obs_id` 由内容派生，重复导出幂等，不含时间戳。
- 脱敏为数据驱动：项目标识从目标项目自己的 registry / 账本提取，代码里零硬编码
  项目名词；额外词表由 `--terms` 注入且不进仓库；绝对路径 / 邮箱 / 密钥按形状替换。
- `triage` 把观察收敛为四产物（`invariant` / `scenario` / `migration` /
  `regression`）或 `wontfix`；`check` 校验内容指纹、**产物引用必须指向真实文件**、
  关闭理由非空；`report` 按轴聚合。

### 升级流程变为「前 1 步 + 后 19 步」

- 新增 `PRE_UPGRADE`：升级动作之前导出 `feedback/baseline.jsonl`。
- `POST_UPGRADE` 末步（第 19 步）导出 `feedback/observations.jsonl`，供 diff 与 triage。
- `plan()` 输出新增 `pre_upgrade`；`check_definitions()` 校验首步 / 末步均为观察导出。

### 第一个真实观察包

`feedback/observations.jsonl`：12 条来自真实存量项目（多项目 monorepo、混合测试栈）
的匿名观察，`feedback_closed=3`（三态校验器、激活状态、外部报告适配器各自指向
真实产物），其余 9 条保持 `open` 作为后续版本处方。契约与协议见
`docs/22-反向回流.md`。

### 门禁与测试

- `check.sh` 新增 `反向回流` 阶段：闭环校验、`feedback_closed ≥ 1`、导出幂等。
- 新增 9 个回归（只读与幂等 / 写盘纪律 / 数据驱动脱敏 / 版本落差可观察 /
  **先失败后通过**的闭环 / 产物引用存在性 / 内容指纹 / 四产物必填 / wontfix），
  测试架构清单同步纳管 `tests/meta/test_feedback.py`。
- 28 份专家 / 技能资产 frontmatter 统一 1.4.0；`METHOD_VERSION` 同步。

## [1.3.0] - 2026-11-18

从「引入试用」反向回流的第一批：修掉假绿灯、永久待办与取证入口错配。
只改方法论仓库权威源，**不触碰任何已引入项目的账本数据契约**。

### R1 绿灯三态：`na` 不再算 `pass`

- 现象：校验器第 24 条在 `test_results` 缺失时直接记通过；`upgrade.py verify()`
  在「无实测报告」时同样记 `pass`。于是「24/24 全绿」可以出现在证据根本
  没接上的项目上——与 v0.5.0 修过的假绿灯属同一类。
- 修复：每条不变量返回 `status = pass | fail | na`，保留 `ok` 兼容旧调用方；
  `--strict` 只对 `fail` 返回 1；新增 `--require-active` 让 `na` 也算失败；
  `--json` 增加 `na` / `all_active` / `activation.inactive` 明示未启用项。
  `upgrade.py verify()` 的 `evidence_rebaseline` 无报告时改记 `na`，
  `summary` 增加 `na` 计数；`upgrade_complete` 明确只回答「升级动作是否完成」，
  不再被误读为「证据已激活」。

### R2 M8 永久 pending：迁移判定与写盘行为对齐

- 现象：`plan()` 把 `test_results` 键缺失当作待办，`apply()` 在没有实测报告时
  又不写这个键，于是每次升级都判 M8、`noop` 永假（v1.2.0 → v1.2.1 已重现）。
- 修复：新增 `_projection_stale()`——只有「报告存在但投影缺失 /
  `source_sha256` 过期」才需要 M8；无报告是合法的 `declared` 状态（E2），
  不再构成永久待办。无报告项目的第二次 `plan` 现在收敛为 `noop=True`。

### R3 取证入口：报告契约开放化

- 现象：`POST_UPGRADE` 第 1 步跑的是方法论仓库自身 `scripts/run_tests.py`，
  第 2 步却在目标项目消费该报告；且 `run_tests.py` 只支持 unittest discover，
  混合测试栈的项目无法产出报告，能力永远停在 `declared`。
- 修复：第 1 步改为在目标项目侧运行 `governance/run_tests.py`（仓库自测
  回归 CI）；`work_panel.py` 新增 `import-report`，把 JUnit XML、jest JSON
  或任意符合 `ledger-test-report/1` 的 JSON 规范化成同一份报告，带
  `source_adapter` 与同源 `evidence_binding`（路径全部项目根相对）。
  默认 dry-run，写盘需 `--apply --approved-by <人>`；空用例报告判
  `overall=fail`，绝不伪造全绿。规范化后仍走既有 `sync-tests` →
  生成器 `--strict-evidence` 链路。

**新增 7 个回归用例**（合计 202），24 条不变量、`check.sh` 全绿。
资产 frontmatter 版本统一 1.3.0；`method_assets` 摘要变化，
已升级项目需重新批准升级（M4 + M5）重绑。

## [1.2.1] - 2026-11-18

把 v1.2.0 首次接入一个真实存量项目（多项目 monorepo）时暴露的集成缺陷修掉。

### 修复：资产检查器不把项目自有技能当成方法论资产

- 现象：目标项目 `.workbuddy/skills/` 本来就有 17 个自有技能，其中一个没有
  `description` frontmatter。`route_expert.py --check-assets` 全量枚举目录，
  把它的格式差异判成方法论资产 `incomplete`，`post_upgrade` 第 18 步因此失败——
  而 28 份只读副本其实逐字节正确。
- 根因：`asset_root()` 选了项目级 `.workbuddy/` 后，`load_assets()` 没有区分
  「清单内安装的副本」与「项目本来就有的技能」。
- 修复：新增 `installed_manifest_paths()`，从 `governance/ASSET_MANIFEST.json`
  读 28 条清单路径作为 scope；`load_assets()` / `check_assets()` / `build()`
  只消费清单内资产，输出带 `scoped` / `asset_count`。清单缺失或 root 非项目级
  资产目录时保持全量枚举，方法论仓库自身行为不变。
- 负向证明：2 个新用例——项目自有技能缺 description 时仍 `ok`；清单内副本被删
  仍 fail-closed（`tests/views/test_assets.py`）。

### 引入试用附带发现（不属于本仓库缺陷）

- 旧账本缺 `history` / `lessons` 两个新版字段；用生成器自身的 `evolve()` 建立
  genesis 基线即可，不需要重算能力等级（该存量项目 47 个能力点等级一字未动）。
- 旧账本一条决策证据含机器绝对路径，触发 `scenario_guard` 的 `path_hygiene`
  BLOCK；归一为 `~/...` 后 24/24 不变量全绿、预检 0 block 可写。
- 多项目 monorepo 与单项目 registry 契约不匹配（场景矩阵 E7 gap）仍然成立；
  本次试用不运行生成器重算，避免把 4 项目结构压成 1 个。

**195 个 unittest 用例**（+2）、24 条不变量、`check.sh` 全绿。
资产 frontmatter 版本统一为 1.2.1；`method_assets` / `installed_assets` 摘要变化，
已升级项目需重新批准升级（M5 + M7）重绑。

## [1.2.0] - 2026-11-18

三个深化要求：专家和 skill 要**升级到可用**、测试文件要**按开发模块重新组织**、
看板要**深化成能显示 TODO / issue / 测试结果的工作台**。核对后发现 v1.1.0 的三处
都停在「可证明」而非「可使用」：

- `route_expert.py` 用硬编码 `EXPERT_CARDS` 路由，不读 `EXPERT.md` / `SKILL.md`；
  升级链路不往目标项目装资产，`method_assets.py` 只算摘要，目标项目里没有一份可加载的技能。
- `tests/` 17 个 `test_*.py` 扁平排列、按脚本横切命名；`check.sh` 里甚至并存
  `unittest discover` 与 `run_tests.py` 两套发现口径，却没有模块归属映射。
- 看板 8 个 tab / 4 个 `render*` 函数，`next_queue` 不渲染、`test_report.json` 只有汇总徽章；
  一个项目负责人看完看板，仍要回到聊天记录、issue 列表与 CI 日志里找答案。

### 新增：资产可用层

- **`scripts/asset_bundle.py`**（`asset-bundle/1`）：把 8 份 `EXPERT.md`、20 份 `SKILL.md`
  装成目标项目 `.workbuddy/{experts,skills}/` 下的**只读部署副本**，写
  `governance/ASSET_MANIFEST.json` 并在 `governance_meta.installed_assets` 绑定逐文件摘要。
  权威源仍是方法论仓库 tag；副本逐字节一致、禁止项目内编辑，手改即 `drift`，
  唯一修复是重新人批准安装。安装默认 dry-run、幂等；被人改过的旧副本列 `stale_protected` 保留。
- **`route_expert.py` 的 `load_assets()` / `asset_root()` / `--check-assets`**：路由真正读取
  `EXPERT.md` / `SKILL.md` frontmatter（`name` / `description` / `Triggers:`），
  优先消费目标项目已安装副本，缺文件即报 `incomplete`；不再用旧硬编码卡片指挥新骨架。
- **技能 `asset-install`**：`.workbuddy/` 只读副本、清单与账本绑定、M7、verify、禁止事项与失败处理。

### 新增：测试架构层

- **`tests/MODULES.json`**：6 个开发模块（`core` / `adoption` / `routing` / `meta` /
  `traceability` / `views`）、21 个测试文件的唯一清单。
- 每个测试文件带 `MODULE_ID` 自证归属；`scripts/run_tests.py` 的 `rglob("test_*.py")`、
  `unittest discover -s tests` 与清单三方交叉验证，模块名避开 Python 标准库冲突。
- **`scripts/test_modules.py`**：`--check` 校验清单 / `MODULE_ID` / 发现口径 / 语法；
  `--target P` 汇总目标项目每个能力模块的 `doc_index.unit_tests`，输出 `modules_without_tests[]`；
  `--emit-md` 渲染 `verification/generated/TEST_MODULES.md`。
- **技能 `test-map`**：测试模块映射与目标项目单测缺口。

### 新增：节点工作台

- 账本内新增 `work_items`（`PROJECT` / 模块 / 四段式能力编码三种作用域，上级向下覆盖）
  与 `test_results`（`node-test-results/1`，用 `source_sha256` 绑定 `test_report.json` 原始字节）。
- **`scripts/work_panel.py`**：`check` / `nodes` / `sync-tests` / `add` / `close`；
  写动作默认 dry-run 且必须 `--approved-by`；派生聚合由 `nodes` 与看板 JS 按同一规则复算、
  **不落盘**，因此不产生第三份事实源。
- **`templates/index.html.template`**：tab 8 → **10**（新增 `workbench` / `work`），
  `nodeWork()` / `workStripHtml()` 在模块、组件、能力点节点上显示 TODO / issue /
  逐用例结果与健康度；空账本不崩；骨架摘要由 `17f3dfba…` 归一到 `735bcd09…`。
- **技能 `work-panel`**：工作项数据契约、健康度公式与写入纪律。

### 单一事实源同步

- `upgrade.py`：版本五轴 → **六轴**（新增 `installed_assets`）；迁移 M1–M6 → **M1–M8**
  （M7 资产安装、M8 工作台字段）；`post_upgrade` 11 → **18 步**；`verify` 9 → **11 项**；
  `upgrade_complete` 需八项关键检查全 pass；回滚按白名单移除升级前不存在的副本。
- 校验器 21 → **24 条不变量**：`work_items_valid` / `work_item_refs_valid` /
  `test_results_binding_valid`；示例副本逐字节同步。
- `scenario_matrix.py`：54 → **60 场景 / 10 轴**，新增 U4 / U5 / V1 / V2 / V3 / T6；
  有效覆盖率 82.4% → **84.2%**（47 covered / 7 partial / 5 by-design / 1 gap）。
- `file_layout.py`：27 → **31 路径条目 / 12 账本内字段**，新增资产层 `.workbuddy/`、
  `.workbuddy/skills/`、`.workbuddy/experts/`、`governance/ASSET_MANIFEST.json`。
- `scale_budget.py`：9 → **10 项预算**，新增 `work_items`（warn 500 / hard 2000）。
- `check.sh`：测试阶段改为 `unittest discover` + `run_tests.py` 双口径并断言绑定 21 个
  模块内测试文件；新增「测试架构」阶段；升级端到端与契约阶段纳入
  `asset_bundle verify` / `work_panel check` / `route_expert --check-assets`。
- 新增 `docs/19-专家与技能可用.md`、`docs/20-测试架构与模块映射.md`、
  `docs/21-节点工作台与看板视图.md`（共 21 篇编号文档）；全仓数量 / 版本口径同步到 1.2.0。

### 结果与边界

**193 个 unittest 用例**（新增 21 个）、24 条不变量、`check.sh` 全绿。
诚实保留：生成器全量重算无增量索引（S2 `partial`）；E7 monorepo 联合门禁仍是唯一 `gap`；
网关仍是策略执行点而非 OS 沙箱；只读副本依赖 `verify` 主动检查，不是文件系统级只读保护；
`ledger_version` 数据契约迁移仍需人工专用方案。**没有引入第二事实源**。

## [1.1.0] - 2026-11-18

三个反问：专家和 skill 是否一起升级、项目 HTML 是否已有统一样式避免差异化版面、
项目大且需生成的文件数量多时是否有对应考量。核对后发现这三者都是**一致性约束**，
v1.0.0 只有隐含约定、没有可校验契约：

- 专家 / 技能 / 路由卡 / 模板 / 文档随仓库 tag 发版，但目标账本没记录这批资产；
  用旧专家卡指挥新骨架，`verify` 仍全绿。
- 看板同步器与 21 条不变量只校验 `EMBED` 数据段；项目手改 CSS、删 tab 或留着旧模板，
  `board_embed_synced` 照样通过，呈现规则分裂。
- 治理层文件数本来就固定，但账本 / 看板体积、历史事件全量快照与浏览器 DOM
  没有任何预算、分页或可复现基准。

### 新增

- **`scripts/method_assets.py`**（`method-assets/1`）：只读扫描 6 组资产
  （experts / skills / scripts / templates / 编号文档 / STANDARD），按相对路径聚合 sha256。
  摘要写进账本内 `governance_meta.method_assets`；任一资产变化 → `plan` 列 M5、
  `verify` 的 `method_assets` 变 warn、`upgrade_complete=false`。**资产不复制进目标项目**。
- **`scripts/board_contract.py`**（`board-contract/1`）：把 EMBED 换成占位符后对剩余全部字节
  取骨架 sha256；`check` 只读、`normalize` 默认 dry-run 且需人批准。
  `upgrade.py` 新增 M6，用唯一模板重建 CSS/DOM/JS，数据段仍由账本同步。
- **`templates/index.html.template`**：新增 `const PAGE_SIZE=200` 与通用 `moreHtml` / `bindMore`，
  条目 / 时间线 / 架构 / 模块 / 能力 / 历史 / 经验七个视图统一分批渲染；CSS 不变。
- **`scripts/scale_budget.py`**（`scale-budget/1`）：9 条阈值只读预算，报
  `ok / warn / exceed`；渲染上限直接从模板解析，避免口径漂移；不落盘报告、不拆账本。
- **`scripts/scale_probe.py`**（`scale-probe/1`）：临时目录合成大项目并真实跑生成器，
  量化耗时与体积。实测 50 能力/100 文件 → 0.135s、账本 184 KiB；
  400 能力/500 文件/30 事件 → 0.723s、2.1 MiB；
  1000 能力/1500 文件/80 事件 → 4.406s、9.4 MiB；**治理文件数始终为 4**。
- **三个技能**：`method-assets` / `board-layout` / `scale-budget`（共 17 个技能）；
  `platform-steward` 与 `evidence-auditor` 挂上新技能，路由 `migrate` 意图与推荐命令同步。
- **`docs/18-规模化与版面契约.md`**：三问的完整答案、阈值表、实测基准、超预算流程与反模式；
  `docs/16` 升为版本五轴 / 六条迁移 / 11 步 `post_upgrade` / 9 项 `verify`。

### 单一事实源同步

- `scenario_matrix.py`：50 → **54 场景 / 8 轴**，新增 U3、F8、S1（covered）与 S2（partial）；
  有效覆盖率 82.0% → **82.4%**（41 covered / 7 partial / 5 by-design / 1 gap）。
- `file_layout.py`：仍 27 条路径，账本内字段 9 → **10**（`method_assets` / `board_skeleton`）；
  `NOT_IN_TARGET` 对齐 `docs/01-18`，示例看板按新模板归一。
- `upgrade.py`：版本三轴 → **五轴**，M1–M6 迁移，`post_upgrade` 8 → **11 步**，
  `verify` 7 → **9 项**，`upgrade_complete` 需六项全 pass。
- `check.sh` 新增「资产与版面契约」阶段（`method_assets --check` / `board_contract check` /
  `scale_budget --check` / `scale_probe` 小档），`stage_sync` 增加示例骨架一致性检查。

### 结果与边界

**172 个 unittest 用例**（新增 16 个契约专项）、21 条不变量、`check.sh` 全绿。
诚实保留：生成器全量重算无增量索引（S2 `partial`）；E7 monorepo 联合门禁仍是唯一 `gap`；
F7 只检测 registry 漂移不自动合并；网关仍是策略执行点而非 OS 沙箱；
`ledger_version` 数据契约迁移仍需人工专用方案。

## [1.0.0] - 2026-11-17

从第一性原理回答四个问题：还应该补什么、怎么升级、升级后有没有流程、不同 Agent 如何接入控制开发。
结论是 v0.9.0 缺的不是功能，而是**两个层级**：

- **元层**：判定规则本身会变。已交付项目的 3 个工具副本会悄悄落后于模板，账本却仍自称可信；
  升级没有计划/备份/回滚/批准人；工具源码一变，`evidence_binding` 失配会让 `verified` 静默回落 `declared`。
- **接入控制层**：权限写在七份 `EXPERT.md` 的散文里，路由输出的是建议，guard 只读；
  Agent 只要有 shell 就能直接跑 `ledger_decide.py` / `lifecycle.py` 绕过全部纪律。
  **声明的权限不是权限，在写入口强制执行的最小权限才是权限。**

### 新增

- **`scripts/ledger_io.py`**：账本 + 看板 EMBED 的唯一落盘原语、sha256 内容摘要、registry 摘要、指纹取值。
  此前每个写入脚本各写一份，新写入口漏掉同步就会破 `board_embed_synced`。
- **`scripts/upgrade.py`**（`upgrade-plan/1` / `upgrade-apply/1` / `upgrade-verify/1`）：
  版本三轴（`method_version` / `ledger_version` / 3 个工具 sha256）写进账本内 `governance_meta`；
  `plan` 只读且确定性、`apply` 需人批准并先写带清单的备份、`verify` 7 项只读复验、
  `rollback` 按清单恢复并写回执。4 条迁移全部**只加字段**，因此不追加 `history.events`。
  `post_upgrade` 固定 8 步，把「重新绑定证据」变成升级流程的一部分。
- **`scripts/agent_gateway.py`**（`agent-gate/1`）：默认拒绝的九道门（身份 / 角色 / scopes / CAS /
  registry 摘要 / 人批准 / 生命周期 / 租约 / 场景预检），`status` / `register` / `request` / `check`；
  `ledger-write` 动作由网关亲自调用既有纯函数，`permit-only` 只签带指纹的许可。
  账本内 `access` 存名册、租约、`revision` 与 append-only `audit`，不新建第二事实源。
  并发三锁：`fcntl.flock` + 指纹 CAS + 编码租约；权限授予者 ≠ 被授权者。
- **硬耦合**：升级的 M2 建立默认拒绝的 `access` 登记；没有它，网关拒绝一切 Agent 请求。
  想让多个 Agent 接手开发，必然先经过一次有人批准的升级。
- **第八个专家 `platform-steward`** 与两个技能 `ledger-upgrade` / `agent-gate`；
  `route_expert.py` 新增 `access` 意图、`migrate`/`access` 元层分支（优先于项目状态）与升级/接入推荐命令。
- **`docs/16-升级与迁移.md`、`docs/17-多Agent接入控制.md`**：六阶段升级流程、升级后状态机、
  平台注入约定、角色权限矩阵，以及「策略执行点 ≠ OS 沙箱」的诚实边界。

### 单一事实源同步

- `scenario_matrix.py`：44 → **50 场景 / 7 轴**（新增 U 升级、G 接入两组）；
  T2 `partial→covered`、F7 `gap→partial`（检测漂移但不自动合并）、新增 G4 `by-design`；
  有效覆盖率 79.5% → **82.0%**，每项的探针都落在真实测试里。
- `file_layout.py`：24 → **27 条目**，新增运行时层 `.ledger-upgrade/` / `.ledger-write.lock`；
  账本内字段 7 → **9**（`governance_meta` / `access`），`NOT_IN_TARGET` 对齐 `docs/01-17`。
- `check.sh` 新增「升级与接入」端到端阶段：在临时副本上跑 plan→apply→verify→register→
  dry-run→apply→未注册拒绝，最后验证 21 条不变量仍全绿。
- `README` / `STANDARD` / `10-AI集成` / `12-专家路由` / `14-场景矩阵` / `15-文件架构` /
  `RELEASE_CHECKLIST` 与 `layout-inspect` 技能全面对齐。

### 验证

- 测试 127 → **156**（新增 12 个升级专项、15 个网关专项，另补 2 个元层路由用例）。
- `check.sh` 全绿：156 测试 / 证据分层 / 21 不变量 / 50 场景 / 27 条目布局 /
  升级与接入端到端 / 幂等 / 同步 / 脱敏 / 文档链接。

### 仍诚实保留的边界

E7 monorepo 多项目与跨仓联合门禁（唯一 `gap`）；F7 只检测 `registry.json` 漂移不自动合并；
G4 有 shell 的 Agent 仍可绕过网关，强隔离需容器 / 只读挂载 / CI 白名单；
`fcntl` 在 Windows 降级为告警；`ledger_version` 数据契约迁移仍需人工写专用方案。

## [0.9.0] - 2026-11-17

补齐「引入这套方案后，项目文件架构到底发生什么变化」。此前答案散落在 README 目录树、
初始化脚本 docstring 与各脚本的默认输出参数里，无法回答「哪些能改、哪些是生成物、
账本内字段是不是文件」，也无法发现示例骨架与实际初始化产物的漂移。

### 新增

- **`scripts/file_layout.py`**：`file-layout/1`，被治理项目文件布局的单一事实源 ——
  24 个目录 / 文件条目、7 个账本内字段、6 类「不会进入目标项目」的内容；
  每条标注分层、来源、出现时机、写入者、写入方式、能否手改、git 策略、保护机制与含义。
- **`--check`**：除定义自检外，逐条核对产出脚本源码里是否仍写着该文件名；
  清单与代码漂移直接失败（并有负向测试证明该检查不是摆设）。
- **`--diff --target P`**：全程只读，输出 `bootstrap / skeleton / governed` 阶段、
  已在位条目、缺失必需骨架、按需未跑产物，以及 `governance/` 下的越界文件
  （可能是第二事实源）；`--strict` 可直接进 CI。
- **`--emit-md`**：渲染 `verification/generated/FILE_LAYOUT.md` 目录全量表，与定义逐字节同源。
- **`docs/15-文件架构.md`**：引入前后目录树（greenfield / adopt 两种）、目录含义、
  五层所有权矩阵、生命周期时序、编码贯通链路、git 策略与反模式。
- **第十二个技能 `layout-inspect`**；`route_expert.py` 五张专家卡接入布局技能，其中四张附 `--diff` 推荐命令。
- `check.sh` 新增「文件布局」阶段：清单自检、渲染同步、示例骨架 `--diff --strict`、
  第 3 个工具副本 `cmp` 同步。

### 一致性修复

- 示例补齐 `governance/run_tests.py` 工具副本（v0.5 时代骨架缺它），纳入逐字节同步门禁。
- `init_project.py` docstring 从「生成器副本」对齐为实际 6 个文件 / 3 个工具副本；
  `lifecycle.py` 澄清 `lifecycle.log` 是**账本内 append-only 数组字段**，不是独立文件。
- `RELEASE_CHECKLIST.md` 历史记录「4 个文件正确生成」修正为 6 个。

### 验证

- 测试 113 → **127**（新增 14 个布局专项：自检、漂移拦截、渲染幂等、只读哈希、
  三态判定、越界报告、草稿层、缓存忽略、缺目录 fail-closed）。
- `check.sh` 全绿：127 测试 / 证据分层 / 21 条不变量 / 场景矩阵 / 文件布局 /
  幂等 / 同步 / 脱敏 / 文档链接。

## [0.8.1] - 2026-11-17

### 修复

- `scenario_guard.py` 的路径脱敏正则会把 `file://` 的 `e:/`、`https://` 的 `s:/`
  误判为 Windows 盘符绝对路径，导致项目被**假冻结**。收紧为「前面不邻 URI scheme 字符、
  后面不再跟斜杠」；真实 `/Users/...` 与 `C:/...` 仍被拦截。
- 新增负向用例证明 URL 不误报、真实绝对路径仍命中；测试 112 → **113**。

## [0.8.0] - 2026-11-17

从第一性原理反查「各种场景的流程应用」，发现 v0.7.0 的两类公理级盲区：证据只做了空间维度（文件存在）没做时间维度（证据是否过期），以及只有项目入口没有项目出口（冻结/归档/退役）。本期把场景覆盖变成可复算的矩阵，并补齐高危缺口。

### 新增

- **`scripts/scenario_matrix.py`**：44 个场景的单一事实源，覆盖 6 条公理 / 6 个轴；`--check` 自检定义、`--emit-md` 渲染 `verification/generated/SCENARIO_MATRIX.md`。covered 必须有探针、gap 必须写代价，覆盖状态由测试复算。
- **`scripts/scenario_guard.py`**：`scenario-preflight/1`，14 项只读预检（版本契约、冻结/归档、证据绑定与新鲜度、并发 CAS、退役冲突、任务锁、看板同步、git、脱敏、模板、扫描截断），输出 `allowed_actions` / `blocked_actions` / `route_hint`。
- **`scripts/lifecycle.py`**：冻结 / 解冻 / 归档 / 能力退役 / 任务领用的唯一写入口。状态写进账本内 `lifecycle` / `retired_caps` / `execution` 与 append-only `lifecycle.log`，**不新建第二事实源、不碰 history.events**，并自动同步看板 EMBED。
- **证据时间维度**：`run_tests.py` 报告新增 `evidence_binding`（逐测试文件 sha256）；生成器 `check_freshness()` 重算，源码变化即回落 `declared`；`--strict-evidence` 拒绝未绑定报告。
- **并发 CAS**：生成器 `--expect-fingerprint`，读取时指纹与当前不符则退出码 2、不写盘。
- **生命周期 fail-closed**：`frozen` / `archived` 下生成器拒绝写入；`unfreeze` / `archive` 强制 `--approved-by`。
- **第七个专家 `release-steward`** 与技能 `scenario-guard`；路由新增 `archive` / `migrate` / `retire` / `resume` 意图与 frozen/archived 状态。
- **`docs/14-场景矩阵.md`**：六公理推导、场景收敛判据、真缺漏清单、诚实保留的 2 个 gap 与 6 个 partial、四条端到端 playbook。

### 验证

- 测试 79 → **112**（场景矩阵 23 + 生命周期 10）；`check.sh` 新增场景矩阵阶段，幂等阶段启用 `--strict-evidence`。
- 21 条账本内部不变量保持不变；新检查独立成层，避免旧账本因上下文变化被误判腐化。

## [0.7.0] - 2026-11-17

用五个反问检验方法本身，并把每个"能"落成可复现脚本：文档重建、目标架构、git 追踪、规划/实际图比对、编码全链路对应。全部产物默认非破坏性，沿用同一套编码与专家路由。

### 新增

- **`scripts/rebuild_docs.py`**：从 registry + 账本渲染 `docs/generated/{PROJECT_BRIEF,MODULE_MAP,CAPABILITY_INDEX}.md`；剥离账本仓库根前缀、路径相对化、逐字节可复现，默认跳过既有文件。
- **`scripts/architect_from_docs.py`**：文档 → `TARGET_ARCHITECTURE.json`（`target-arch/1`），抽取目标、模块/入口、编码、`依赖: CODE`、`目标: L3`；置信度与警告明确降级，不与文件系统草稿混淆。
- **`scripts/trace_git.py`**：只读 `git log --name-only`，把真实变更路径映射到模块、能力编码、账本 `entry_ids` 与历史 `event_seqs`，产出 `GIT_TRACE.json`；不信任 commit message 自述。
- **`scripts/compare_graphs.py`**：规划图（目标架构，缺失时退回 registry）vs 实际图（账本）逐能力比对，五态 `aligned/in_progress/not_started/planned_only/actual_only`；输出 `GRAPH_DIFF.json` + `GRAPH_DIFF.md`，按 `next_queue` 给开发顺序、执行专家与前置条件。
- **`scripts/code_index.py`** + **`scripts/trace_common.py`**：共享路径归一与能力展开；`CODE_INDEX.json` 把 `PROJ.MODULE.DOMAIN.NN` 映射到文档/测试/代码/账本事件/决策/git 提交。
- **两个技能** `doc-rebuild` / `graph-compare`；专家路由技能表与建议命令同步更新。
- **`docs/13-可追溯性.md`**：逐条回答五个反问，给出完整闭环命令、状态语义、边界与反模式。

### 验证

- 新增 19 个 unittest 用例（文档重建/编码索引 7、文档架构/git 追踪 6、规划实际比对 6），总计 **79 个**，全在临时目录运行。
- `bash scripts/check.sh` 全绿：79 测试 / 证据分层 / 21 不变量 / 幂等 / 同步 / 脱敏 / 文档链接。
- 负向覆盖：无 git 仓库退出码 2、空文档降级为 `low`、既有产物不被覆盖、planned_only/actual_only 分派到正确专家。

## [0.6.0] - 2026-11-17

把「谁来动手」纳入同一套可信体系：新增确定性专家路由与两类项目入口。历史项目先盘点、草稿人工确认后才接入；新项目从最小骨架起步。写权限按角色拆分，冲突与损坏一律 fail-closed。

### 新增

- **专家路由** `scripts/route_expert.py`：只读扫描账本/registry/源码/测试/文档状态，结合中英文意图确定性选出唯一负责人；输出 `expert-route/1` JSON，含 `detected_mode`、`needs_clarification`、`handoff` 与建议命令。账本损坏、意图互斥、显式模式与事实冲突时冻结或要求澄清。
- **存量项目发现** `scripts/discover_project.py`：只读盘点历史资产，产出 `registry.draft.json` 与 `ADOPTION_REPORT.md`；文件数/能力数有上限，警告（无测试、无文档、扫描截断）全部保留；既有草稿默认跳过，`--force` 才覆盖；路径相对化，不写账本与源码。
- **双模式初始化** `init_project.py --mode greenfield|adopt --from-draft --intent`：接入模式消费已确认草稿，账本写入 `provenance`（mode/source/intent/discovery）与 `D-001` 接入事实；绝不覆盖既有治理文件，外部路径只保留文件名。
- **六种专家角色**：新增 `expert-router`、`greenfield-architect`、`project-archaeologist`、`evidence-auditor`、`loop-executor`，原 `ledger-steward` 保持 governed 状态默认负责人；每份 `EXPERT.md` 含权限矩阵、停止条件与交接模板。
- **三个技能**：`expert-route`、`project-discover`、`project-bootstrap`，与原有五个技能共同构成八技能接口。
- **文档** `docs/12-专家路由.md`：第一性原理推导、专家名册、路由优先级、新建/接入两条完整路径、交接协议与反模式。
- **测试** 新增 23 个用例（`test_routing` / `test_discovery` / `test_bootstrap`），覆盖状态识别、冲突澄清、fail-closed、输出确定性、只读盘点、非破坏性与接入后生成+21 条校验通过。

### 修复

- 全文过时表述统一为 21 条不变量（此前 README/技能/指南/发布说明仍写 18 条）；校验器 docstring 补齐实际 21 项编号，并同步示例副本。
- `init_project.py` 的草稿缺失/格式错误统一返回退出码 2，便于 CI 与编排层区分「输入不合法」和「运行失败」。

## [0.5.0] - 2026-11-17

从第一性原理修复判定层的根本断裂：原 L0-L5 只看证据文件是否存在，空测试文件也能拿 L3 绿灯——一套宣称消灭假绿灯的方法自己在制造假绿灯。引入正交的证据分层，让完成度能区分"写了测试"与"测试真过了"。

### 新增

- **证据分层** `evidence_tier`：`declared`（文件存在）/ `verified`（有通过的测试报告）。等级回答"做到哪级"，分层回答"证据是声明还是实测"，两者正交。看板每个能力点显示徽章，规模栏显示 verified 覆盖率。
- **`scripts/run_tests.py`**：标准库 unittest 跑测试，产出 `ledger-test-report/1` JSON 报告（每用例文件/状态/耗时）。导入失败计 fail、0 用例计 fail，防止"0 用例假通过"。报告路径归一，不含机器绝对路径。
- **生成器 `--test-report`**：读报告判定 verified（文件名 basename 匹配 + status=pass + overall=pass）；不传则行为与旧版一致。tier 进入历史指纹（真实升级记为事件，报告元数据不进指纹，重跑幂等）。任务卡携带 tier 与 `needs_runtime_verification`。
- **校验器 +3 条不变量**（共 21 条）：`evidence_tier_valid`、`verified_tier_traceable`、`verified_tier_not_premature`，离线验证账本内部自洽，防手改 verified。
- **`docs/11-证据分层.md`**：完整讲清第一性断裂、正交维度、报告格式、判定规则、防腐化与 CI 衔接。
- **check.sh 证据分层阶段**：生成实测报告 → 确认整体通过 → 再进账本校验；幂等阶段带同一份报告保证 verified 稳态不漂移。

### 修复

- 示例 demo-shop 的 3 个测试原为 pytest 函数风格，与"零依赖标准库 unittest"承诺不一致；改为 `unittest.TestCase`，报告现在能捕获它们。
- 历史测试对 schema 迁移（新增 tier 字段）敏感：幂等/新增证据测试改为先跑一次建立基线，再断言稳态，区分"一次性迁移"与"幂等失败"。

## [0.4.0] - 2026-11-17

补齐三份契约：角色（Expert）、动作（Skill）、工程（文档 / 测试 / CI/CD）。方法从"给人读的说明书"变成"AI 可直接接手的接口"。

### 新增

- **账本治理专家** `experts/ledger-steward/EXPERT.md`：角色、五条信念、权限矩阵、标准工作流、决策/经验写入模板、停止条件与边界。
- **五个技能** `skills/`：ledger-scan、ledger-verify、ledger-decide、ledger-lesson、ledger-guard，标准 SKILL.md frontmatter，每个含触发词、输入输出契约、命令、禁止事项与失败处理。
- **可执行脚本** `scripts/ledger_decide.py`（从 next_queue 写 proposed，拒绝重复立项）、`scripts/ledger_lesson.py`（确认/驳回经验，强制 insight + action）、`scripts/check.sh`（本地/CI/发布前统一门禁）。纪律在代码层强制，不依赖 Agent 记得。
- **文档标准化** `CONTRIBUTING.md`、`docs/STANDARD.md`（命名/章节/状态词/更新触发点）、`docs/10-AI集成.md`（安装与平台无关消费路径）。
- **测试套件** `tests/` 30 个 unittest 用例：生成契约、指纹与历史幂等、校验器负向注入、技能纪律；零第三方依赖，全部在临时目录运行。
- **CI/CD** `.github/workflows/ci.yml`（Python 3.10-3.13 矩阵 + 看板 JS 语法）与 `release.yml`（tag 触发，先门禁后打包）。

### 修复

- 看板 EMBED 同步把"状态未变、内容相同"误判为"未找到标记"——跨分钟重跑正常、同分钟重跑失败。改为先检查标记存在，替换用 lambda 避免反斜杠转义。由统一门禁的幂等阶段发现并验证。

## [0.3.0] - 2026-11-17

补齐时间维度：账本不只记录「现在是什么」，还记录「怎么走到今天」与「学到的东西如何复用」。

### 新增

- **历史层**：对派生状态（等级/完成度/证据/文档索引/决策引用）计算稳定指纹；仅真实变化才追加 append-only 事件，重跑幂等。事件含 diff 与完整 `state_digest`，可回放任意时点。
- **经验层**：从历史自动识别 `downgrade` / `stagnation` / `superseded_decision` 三类候选（稳定 id 去重）；人确认后写成 `items`，`next_queue` 任务卡按 scope 自动携带已确认经验。
- **校验扩展到 18 条**：新增历史链连贯、事件指纹自证、末事件与当前状态一致、经验条目合法、候选去重、任务卡只引用 confirmed 经验。校验器独立实现指纹算法，与生成器交叉验证。
- **看板两视图**：「演进历史」时间线（等级迁移红绿高亮、指纹链、状态快照回放）与「经验库」（已确认/候选分区、来源事件可跳转）；能力点展开可见相关经验与变更历史。
- **文档** [09-历史与经验](docs/archive/09-历史与经验.md)，并更新 README / 05-循环协议 / 08-可信性校验。

### 修复

- 经验候选去重曾把所有已存在 open 候选都排除，导致候选在「消失—重现」间交替；改为只排除 dismissed 与已转成条目的候选，连续三次重跑验证幂等。

## [0.2.0] - 2026-11-17

从第一性原理出发，补齐「可信」与「驱动」两个核心承诺的机制。

### 新增

- **可信性校验器** `verify_ledger.py`：11 条不变量机器化检查（编码格式/唯一性、完成度与等级一致、文档与组件路径存在、决策引用与取代链一致、registry 来源真实性、看板与账本同步）。支持 `--json`（CI/AI 可读）与 `--strict`（失败返回非零退出码）。已通过负向测试验证能抓到注入的腐化。
- **SELECT 任务队列** `capability_model.next_queue`：生成器把循环协议的 SELECT 步骤机器化，产出按完成度升序的任务列表，每条含目标编码、等级跃迁、具体动作、缺失证据、关联文档与决策。dry-run 同样打印。
- **文档** [08-可信性校验](docs/archive/08-可信性校验.md)，并更新 05-循环协议（VERIFY 增加账本自洽层、SELECT 改为机器化产出）。
- `init_project.py` 初始化时一并复制校验器，并提示校验步骤。

## [0.1.0] - 2026-11-17

首个可发布版本：从真实项目迭代中沉淀的方法论与可复用模板。

### 新增

- **决策账本**：单一事实源，含状态机（proposed/decided/done/deferred/superseded）与取代链。
- **四段式能力编码** `{项目}.{模块}.{能力域}.{序号}` 与 L0-L5 成熟度判定（证据驱动、禁止手填、可回落）。
- **嵌套组件树**：从真实目录提取 目录→子目录→文件，深度/规模可控，关键模块优先。
- **文档索引**：每个能力点 8 类文档索引 + 关联决策，路径存在性校验，看板可见可点。
- **循环协议**：SCAN→SELECT→PLAN→EXECUTE→VERIFY→VISUALIZE，供 AI 规划与编码消费。
- **可复用模板**：`build_capability_model.py`（仅标准库、路径参数化）、`index.html.template`、`registry.example.json`。
- **一键初始化脚本** `init_project.py`。
- **脱敏示例** `examples/demo-shop`，含已生成的账本与可离线打开的看板。
- **七篇方法论文档** + README + LICENSE。

### 设计取舍

- 只用 Python 标准库，零第三方依赖；
- 看板离线可用（内嵌账本副本），联网时优先 fetch 实时数据；
- 可复算优先于可编辑：只手写 registry，其余自动生成。
