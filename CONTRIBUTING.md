# 贡献指南

本项目的核心不是代码量，而是**纪律**。任何改动都必须保持三个性质：可复算、可验证、可追溯。

## 开发循环

```
改代码/文档 → 重跑生成器 → verify --strict → 跑门禁 → 写决策 → 提交
```

一条命令完成验证：

```bash
bash scripts/check.sh
```

它依次跑 20 个阶段：单元测试（复用 `rebuild_all` S3 报告 + 实时摘要复算 + `discover` 枚举核对）→ 测试架构映射 → 证据分层 → 账本校验（不变量条数由校验器实时派生）→ 主账本自校验 → 场景矩阵 → 文件布局 → 文档生命周期（shadow）→ 升级与多 Agent 接入端到端 → 资产/骨架/规模/节点工作台契约 → 生成器幂等 → 模板/示例同步与看板 EMBED → 反向回流 → 本体层 → 脱敏与文档内链 → 规范自查 → 验收契约 → 前置条件。**任何阶段失败都不得提交**。本地与 CI 跑的是同一份脚本，不允许出现"本地过了 CI 挂了"。

## 验证分层

门禁有两档，用途不同，**不可互相替代**：

| 档位 | 命令 | 实测耗时 | 用途 |
|---|---|---|---|
| 中途快检 | `bash scripts/check.sh --fast` | 约 35s（<1 分钟） | 实施过程中的自检 |
| 全量门禁 | `bash scripts/check.sh` | 约 35s（<1 分钟） | **提交前的唯一依据** |

> **实测值，随仓库规模变化，成本估算以实测为准。**（2026-12-02 QA 实测：全量连续两次
> 35s/36s，快检 35s。测试阶段改为复用 `rebuild_all` S3 报告并实时复算摘要，不再重跑
> 用例，因此快检与全量已同价——快检保留的是「非提交依据」的语义边界，不是速度差。
> 提交前仍必须跑全量。**先跑 `rebuild_all` 产证**：测试文件变更后不重算，门禁判红。
> 数字的唯一来源是 `scripts/check.sh` 里的 `FULL_GATE_COST` / `FAST_GATE_COST` 常量。）

- **实施过程中**用 `bash scripts/check.sh --fast`，不要为改一行代码去等一次全量。
- **提交前必须**再跑一次全量 `bash scripts/check.sh`。
- **全量门禁是唯一的提交依据**；快检结果**不可**作为提交依据。快检的输出会明示
  「中途快检，非提交依據」——不要把「快检通过」读成「可以提交了」。
- 全量里约 95% 的时间在「测试」那一关——它把本仓用例套件按**双口径**（unittest
  discover 与 `run_tests.py`）跑了两遍。
- 快检 = 全量阶段表去掉「测试」那一关，
  覆盖其余全部阶段。因此**模板/示例同步、看板 EMBED、文档内链等
  契约检查仍在快检内**——它们不是"可以省的部分"。上次看板改名引入的门禁回归就是
  被「同步」阶段抓到的，快检若漏掉它，等于把同一个坑再挖一次。

## 改动的规则

| 你改了什么 | 必须同步做什么 |
|---|---|
| `templates/build_capability_model.py` | 复制到 `examples/demo-shop/governance/`，重跑生成器，跑门禁 |
| `templates/verify_ledger.py` | 同步示例副本；若新增检查项，补负向测试 |
| `templates/index.html.template` | 用 `board_contract.py --target examples/demo-shop normalize --apply --approved-by <人> --no-backup` 同步示例骨架；`sync_board` 保证 EMBED 一致；跑 `node --check` 与 `board_contract.py check`（骨架摘要必变，会触发所有项目 M6） |
| `templates/system_index.html.template` / `scripts/build_system_board.py` | 重生成 `CapabilityForge/governance/system.html`（`--apply --approved-by <人>`）；跑 `build_system_board.py check` 与 `tests/meta/test_system_board.py`；系统看板是生成物，禁止在项目里手改 HTML |
| `scripts/scale_budget.py` 的 `BUDGETS` / 模板 `PAGE_SIZE` | 同步 `18-规模化与版面契约` 的阈值表与基准，重跑 `scale_probe.py` 取证 |
| `templates/registry.example.json` | 确认 `init_project.py` 产出的骨架仍可被生成器消费 |
| `scripts/` 下脚本 | 补 `tests/` 用例；技能脚本的纪律必须被测试证明 |
| 新增 / 移动 `tests/test_*.py` | 同步 `tests/MODULES.json` 的模块清单与每个文件的 `MODULE_ID`；跑 `test_modules.py --check` 与双发现口径 |
| 改 `experts/` / `skills/` 正文 | 重跑 `method_assets.py --check` 与 `asset_bundle.py --check`；两个摘要都必变，目标项目需重新批准升级（M5 + M7） |
| 改 `work_items` / `test_results` 契约 | 同步 `work_panel.py`、`verify_ledger.py` 三条不变量、`templates/index.html.template` 的 `nodeWork()` / `workStripHtml()` 与 docs/21 |
| `docs/NN-*.md` | 遵守 [文档规范](docs/STANDARD.md)；更新 `README.md` 导航 |
| `experts/` / `skills/` / `docs/NN-*.md` | 更新 [AI 集成](docs/10-AI集成.md) 的能力清单；`method_assets.py --check` 会通过但摘要必变，须在 CHANGELOG 说明「目标项目需要重新批准升级（M5）」 |
| 新增 / 改名产物路径 | 更新 [文件架构](docs/15-文件架构.md) 与 `scripts/file_layout.py`，重跑 `--emit-md` 提交生成物 |
| `scripts/upgrade.py` 的 TOOLING / MIGRATIONS / METHOD_VERSION / POST_UPGRADE | 更新 [升级与迁移](docs/16-升级与迁移.md)、`skills/ledger-upgrade`、`experts/platform-steward` 与 CHANGELOG；确认 `post_upgrade` 引用的脚本存在 |
| `scripts/agent_gateway.py` 的 ACTIONS / ROLE_POLICIES | 更新 [多 Agent 接入控制](docs/17-多Agent接入控制.md)、[AI 集成](docs/10-AI集成.md) 与 `route_expert.py` 专家卡；`check` 会校验白名单 |
| `scripts/scenario_matrix.py` | 重跑 `--emit-md` 提交 `SCENARIO_MATRIX.md`，`covered` 必须有真实探针 |

**只允许维护一份 `registry.json` 和一份账本**。不要新建平行报告来记录本该进账本的决策；
`governance_meta` / `access` / `upgrade_log` / `audit` / `work_items` / `test_results`
都是账本内字段，不要另建同名文件。`.workbuddy/` 里的专家/技能是**只读部署副本**，
不是第二事实源：权威源仍是本仓库，改资产要在这里改、发版、再由 M7 重新安装。

## 新增能力 / 决策 / 经验

- **新能力**：先改 `registry.json`，重跑生成器，确认等级符合预期；
- **新决策**：用 `ledger-decide` 或 `scripts/ledger_decide.py` 写 `proposed`；不手改 `capability_model`；
- **决策被推翻**：用 `supersedes` / `superseded_by` 建取代链，不删旧条目；
- **新经验**：用 `ledger-lesson` 确认候选，`insight` 与 `action` 缺一不可。

## 提交约定

- commit message 用动词开头：`add 经验层`、`fix 幂等误判`、`docs 补 AI 集成`；
- 一个提交只做一件事，便于回滚；
- 不要在提交里同时改生成器和账本数据，除非账本是生成器重算的必然结果。

## 发布

见 [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md)。顺序：`bash scripts/check.sh` 全绿 → 打 tag → CI 的 release workflow 产出归档。

## 零依赖承诺

运行时与测试都只用 Python 标准库。不要引入 pytest、requests 等第三方依赖——CI 环境必须开箱即跑。看板是纯 HTML/JS，不引外部 CDN。
