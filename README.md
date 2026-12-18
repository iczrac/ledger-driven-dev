# Ledger-Driven Dev（账本驱动开发）

> 用**一份可机读的账本**取代散落的报告，把「做了什么、做到什么程度、对应哪些文档、下一步干什么」收敛成单一事实源；再由看板渲染成可视化，供人查阅、供 AI 规划与编码。

这是一套从真实项目迭代中沉淀出来的**开发与方法论 + 可复用模板**。它不绑定任何具体技术栈，只用标准库，复制模板即可接入你自己的项目。

同一套账本要服务两类场景：**历史项目无损接入**与**新项目从零起步**。为此方法内置了只读控制入口与写入网关：先只读判定项目状态与任务意图，再经网关按 reader／writer／releaser 三个角色授予写权限。

---

## 它是什么

项目迭代久了，决策散落、能力边界不清、文档与代码脱节、AI 接手时没有下一步。本方法用一份账本作唯一事实源：能力按四段式编码，完成度（L0–L5）由真实证据算出，`declared` 与 `verified` 分开，写入经默认拒绝的网关，看板离线可看。只用标准库。

> **完成度不是写出来的，是从证据里算出来的。**

## 安装与上手

需要 Python ≥ 3.10 与 git（入口脚本认 `PYTHON` 环境变量，否则找 `python3.13`–`python3.10`）。所有命令可用 `./ledger <command> [args...]` 调用（清单以 `cli_manifest.json` 为准），上手指南见 [CLI_GUIDE.html](verification/generated/CLI_GUIDE.html)。

```bash
# 看本仓看板：浏览器打开 governance/ledger-driven-dev.html

# 接入自己的项目：先只读判定
python3 scripts/ledger_control.py plan --target /path/to/project --intent "接手现有项目" --json
# 新项目（目录需先存在）
mkdir -p /path/to/new && git -C /path/to/new init -q
python3 scripts/init_project.py --target /path/to/new --code MYPROJ --name "我的项目" --intent "新建项目"
# 规划：登记能力点（编辑 governance/registry.json）→ 生成与校验 → 立项
cd /path/to/new
python3 governance/build_capability_model.py --root .
python3 governance/verify_ledger.py --root . --strict
python3 /path/to/ledger-driven-dev/scripts/ledger_decide.py --ledger governance/DECISION_LEDGER.json \
  --code <能力码> --title "MYPROJ · 能力建设 · 实现存储" --rationale "规划" \
  --target-level L3 --approved-by <人> --reason "本轮规划"
# 实现与单测写完后，一键收口（测试 → 产证 → 测试记录 → 同步 → 重算 → 校验 → 决策结案）
python3 /path/to/ledger-driven-dev/scripts/ledger_finish.py --root . --approved-by <人> --close-decisions
```

存量项目的接入步骤见 [概念与快速上手](docs/01-概念与快速上手.md)。本仓的统一门禁是 `bash scripts/check.sh`。

## 文档地图

| 文档 | 内容 |
|---|---|
| [01 概念与快速上手](docs/01-概念与快速上手.md) | 为什么、核心概念、循环协议、接入步骤、反模式 |
| [02 账本与本体格式](docs/02-账本与本体格式.md) | 账本字段、决策、编码、registry、历史与经验、本体、系统模型 |
| [03 证据与可信](docs/03-证据与可信.md) | 判级、证据分层、不变量、同代判据、风险、可追溯、硬门 |
| [04 agent 接入与网关](docs/04-agent接入与网关.md) | 技能、复述门、预检、网关与角色、受控目标 |
| [05 视图与看板](docs/05-视图与看板.md) | 视图、工作项、健康度、版面与规模 |
| [06 升级与安装](docs/06-升级与安装.md) | 文件布局、技能副本、升级与回滚、反向回流、自举 |
| [文档规范](docs/STANDARD.md) | 命名、写法、更新触发点、状态词表 |
| [贡献指南](CONTRIBUTING.md) | 开发循环、同步规则与发布流程 |

历史记录（只读，不描述现况）：[CHANGELOG](CHANGELOG.md)、[归档文档](docs/archive/README.md)、`feedback/` 下的现场证据与交付卡。

## 仓库结构

`scripts/` 工具脚本 · `templates/` 下发到目标项目的模板 · `skills/` 技能 · `tests/` 按开发模块组织的测试 · `governance/` 本仓自身的账本与看板 · `verification/generated/` 生成物 · `examples/golden-walkthrough/` 只读端到端演示。

## 文档门禁

活文档（`docs/NN-*.md`）门禁阻断：git 范围内它监看的文件改了，要改正文，或在提交信息里加 `Doc-Ack` trailer；生成区块须与代码一致。归档与其他文档的告警默认 shadow。升硬门须连续 10 次 CI 中 orphan / uncovered / obligation_missing / stale_unknown / suspect / stale / 信任告警 / 派生漂移全为 0，任一指标不得为 n/a，并经人工书面批准（见 [证据与可信](docs/03-证据与可信.md)）。

## License

MIT —— 可自由用于个人或商业项目。
