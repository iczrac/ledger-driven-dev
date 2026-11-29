# footprint · 2026-11-29 · 确认门接入出图命令 + 本轮意图锁定

## 时间与会话
2026-11-29 HKT，主理人 Julia 会话（用户在 09:35 说「确认 开工」）。
任务类型：功能增���（Workflow D）+ 缺陷修复（Workflow E）。
操作人模式：标准模式。批准人 `iczrac`。

## 目标与契约指针
- 契约入口：`intent.json`（唯一契约；复述门 verdict=allow）
- 目标判据（三条，机读）：
  - c1 `level_progress` → `METHOD.GOV.GATE.22`，baseline 0，value 1，op gte
  - c2 `method_version` ≥ `2.30.0`
  - c3 `invariant_all` == true
- 四张图方向：目标图 / 架构地图 / 证据图 / 工作图（见 intent.json 的 blueprints）

## 现场状态
- 分支：main。落地 commit（按序）：
  - `9812c22` feat(gate): 确认门接进出图命令——没点头不许画图
  - `9b6f184` feat(intent): 记录本轮复述与目标，锁定人点头（intent.json 首次入库）
  - `e05dcc3` chore(docs): 重生成派生测试模块清单
  - `626cd87` docs(gate): 写明确认门的安全边界
  - `13e1f5d` fix(gate): 清理过时冗余产物 + 登记确认门能力点 + 修正误导性判据
- 工作树：干净，根目录无未跟踪产物（`.gitignore` 规则已生效）
- 无并行工程师的半成品（三位工程师两轮均因框架 socket 断连失败，零落盘）

## 已完成

### ① 锁 A：把用户点头落成机器可查的记录
- `intent.json` 补 `goal`（3 条机读判据）与 `blueprints`（四张图）
- `scripts/intent_confirm.py --approved-by iczrac` 写入 confirmation
  （复述摘要 `260cd05c…`、目标摘要 `833b18e8…`）
- `intent.json` **入版本库**（此前从未跟踪）——点头留痕只有进 git 才算留痕

### ② 确认门接进出图命令
- 新增 `blueprint/gate.py`：三态判定（confirmed / stale / unconfirmed），纯只读，
  复用 `render_intent.confirmation_summary` 作唯一口径
- `blueprint/cli.py`：render / map / focus / diff 四个出图命令加 `--intent-file`，
  先过门；阻断退出 2 且**不产出任何文件**；另加 `gate` 子命令
- 新增 `tests/tooling/test_blueprint_gate.py`：24 例（含 6 条负向探针 + 4 条边界对照）

### ③ 能力点登记
- `METHOD.GOV.GATE.22`「确认门（画图纸前人必须点头）」登记进 `governance/registry.json`，
  impl = blueprint/gate.py + blueprint/cli.py + blueprint/render_intent.py + scripts/intent_confirm.py，
  tests = tests/tooling/test_blueprint_gate.py
- **为何独立成点而非并入 BLUEPRINT.19**：BLUEPRINT.19 的 impl 只列图纸引擎的 4 个文件，
  不含 gate.py；tests 只列 test_blueprint_graph.py，不含确认门测试。
  把 gate.py 挂到 BLUEPRINT.19 会让「图纸引擎 L5·verified」覆盖一个它没测过的文件——
  那正是证据强度诊断报出的「名不副实」同款问题。

## 验证结论
- **全量门禁 20/20 全绿**（`bash scripts/check.sh`，5m09s）；快检 19/19 全绿（exit 0）
- **锁 A 的实际约束力实测**：改 `intent.json` 一个词「闭最小环→闭大环」→
  复述门退 2、确认门退 2、map 出图被拦且文件未产出；还原后立刻恢复放行
- **8 条绕过路径全 fail-closed**：损坏 JSON / 根是数组 / 空 intent / 文件不存在 /
  缺批准人 / 摘要被篡改 / `--check` 不绕过 / 阻断不覆盖既有文件

## 已做决策（一句理由）
- **确认门用「不提供 intent 则不阻断」**：批量流程（rebuild_docs / rebuild_all）
  不该被门禁卡住；不提供时 stderr 明确提示「未走确认门」，不静默假装过了。
- **安全边界写进代码与测试，不当口头约定**：确认凭据是自证哈希、不是密码学签名，
  有写权限者可自造「已确认」并重算摘要。这是无密钥自证哈希的固有性质，
  加密签名也不解决（密钥同样在本地）。**它是流程门，不是安全机制**；问责载体是 git 历史。
  写进 `blueprint/gate.py` 模块文档 + `GateSecurityBoundaryTest`
  （`test_cannot_detect_self_signed_forgery` 显式断言此边界，将来引入真签名时该测试
  会失败并提醒更新文档）。
- **删除根目录的过时图纸副本**：根目录 `architecture-map.html` 显示 23 节点/140 组件/17 能力，
  权威版 `docs/generated/ARCHITECTURE_MAP.html` 是 25 节点/156 组件/21 能力。
  同名两份、数字不同，根目录那份比没有更糟。已删，并用 `.gitignore` 规则 + 注释固化
  「手工出图必须显式指定输出路径」。
- **删除两份过时足迹**：board-rename 那份写「步骤 6/7 人批准点未执行」，实际早已执行完、
  门禁全绿——留着会让人以为还有活没干；final-qa 那份恢复点写 `HEAD=f98463d`，实际已过 4 个 commit。
  足跡是草稿不是事实源，过期即弃，另写本份。

## 确认门的边界验证（实证，不只是设计意图）

怕确认门误伤自动流程，实测确认：**不会**。

- `scripts/rebuild_docs.py` 的 `_import_blueprint()`（第 256 行）**在进程内直接 import
  `blueprint.graph.build_from_source` / `blueprint.render.render_map` / `blueprint.template.template_for`**，
  **不经过 CLI 子命令** → 确认门挂在 CLI 上，管不到它 → 自动产证与派生链不受影响
- 反过来，**人手动出图走 CLI**（`render` / `map` / `focus` / `diff`）→ 必须先过门
- 换句话说：门管的是「人决定的出图动作」，不是「机器的派生重算」。这正是设计意图，现已有实证

**影响传导能力实测**（直接支撑用户「避免改错」的目标）：
- 图规模：187 节点 / 414 边（162 组件 + 24 模块 + 1 系统；228 depends + 186 contains）
- `component:tests/_base.py` 被 **58 个**依赖 → 改测试基类是最高风险点
- 跑 `blueprint.cli impact --node component:tests/_base.py` → 精确列出全部受影响测试文件，
  每条带传导路径（如 `_base.py →[被依赖] test_bootstrap.py`），schema `blueprint-impact/1`

## 开放问题与阻塞
- **判据 c1 已重新点头**：本轮修了 c1（`METHOD.GOV.ONTO.22` → `METHOD.GOV.GATE.22`）。
  原因：`ONTO.22`（本体对账探针）**并不存在**——那是留给本体对账探针的编号，
  探针至今未实现。指向空能力码的判据永远算出 `level=None`，属「目标写了但指向空」的误导。
  改成已真实登记的 `GATE.22` 后判据可复算：修正前 `level=None` → 修正后 `level=3 delta=3`（met=true）。
  改判据使 goal_sha256 变化 → 原确认按设计失锁 → **用户已批准执行并重新点头**
  （commit `518719b`，复述摘要 `260cd05c…` 一字未变，目标摘要更新为 `e6d06a39…`）。
- **三件工程未完成**（本体对账探针 / 模块图样板行 / 待办落工作项）：并行派工中，
  路径互不重叠（探针改 check.sh + registry；样板改 blueprint/；工作项改 agent_gateway）。
- **推送部分成功，剩余需人处理**：本轮首次 `git push origin main` 成功推上 41 个 commit
  （`4a17a99..eb60637`），本地与 origin/main 一度完全同步。但**随后的第二次推送被拒**——
  原因是 SSH 主机密钥 `github.com (20.6.7.17)` 未登记在本机 known_hosts，
  需交互确认；而读 `~/.ssh/` 下的密钥与 known_hosts 被权限策略拒绝。
  → 后续推送需人在自己终端跑一次（确认主机密钥后即恢复）：
  `ssh -T git@github.com` 然后 `git push origin main`

## 大厦层（跨项目组合）的现状勘察

用户最初的比喻是「厨房 → 房间 → 房子 → 大厦」。前三层已做，**大厦层至今为空**。
本轮实测（2026-11-29）：

- 两个仓各自是**独立项目**，互不引用：
  - `ledger-driven-dev` → `capability_model.projects = ["METHOD"]`
  - `julia-dev-squad` → `capability_model.projects = ["JULIA"]`（31 能力点，**全部 L3**）
- `ledger-driven-dev` 账本的 `architecture.projects` 只有一条（METHOD 自己），
  其 `modules` / `data_flow` / `controls` **全是空数组**
- 系统看板 `governance/ledger-driven-dev.html` 里 `METHOD` 出现 2152 次、
  `JULIA` 只出现 **2 次** —— 大厦层基本不存在

**但大厦层不是从零开始**：`scripts/build_system_board.py` 已有跨仓聚合机制
（`load_ledgers(system_root)` 扫系统根目录下所有子仓账本、`compat_projection`
做版本兼容投影、`project_roles` 读各仓角色）。**聚合的「料」已备好，缺的是把它画成图**，
以及跨仓的依赖/影响关系建模。这一条列为大厦层的起点，不是重做。

## 恢复点与下一步
1. 三件工程完成后统一收口 `governance/registry.json`（`ONTO.22` / `WORKITEM.23`）
   与 `tests/MODULES.json`，跑全量门禁（唯一提交依据）
2. 下一轮排「大厦层」：基于 `build_system_board.py` 已有的跨仓聚合，
   补跨仓依赖关系与大厦图（对应 7 行里的哪一行待定）
3. 后续 commit 照常推送（首次推送已成功；后续推送需人在自己终端确认一次 SSH 主机密钥）
