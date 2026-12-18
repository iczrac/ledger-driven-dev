# Ledger-Driven Dev（账本驱动开发）

> 用**一份可机读的账本**取代散落的报告，把「做了什么、做到什么程度、对应哪些文档、下一步干什么」收敛成单一事实源；再由看板渲染成可视化，供人查阅、供 AI 规划与编码。

这是一套从真实项目迭代中沉淀出来的**开发与方法论 + 可复用模板**。它不绑定任何具体技术栈，只用标准库，复制模板即可接入你自己的项目。

同一套账本要服务两类场景：**历史项目无损接入**与**新项目从零起步**。为此方法内置了只读控制入口与写入网关：先只读判定项目状态与任务意图，再经网关按 reader／writer／releaser 三个角色授予写权限。

---

## 它是什么

项目迭代久了，决策散落、能力边界不清、文档与代码脱节、AI 接手时没有下一步。本方法用一份账本作唯一事实源：能力按四段式编码，完成度（L0–L5）由真实证据算出，`declared` 与 `verified` 分开，写入经默认拒绝的网关，看板离线可看。只用标准库。

> **完成度不是写出来的，是从证据里算出来的。**

## 安装与上手

需要 Python ≥ 3.10 与 git。`./ledger` 和 `check.sh` 这类 shell 入口先认 `PYTHON` 环境变量；没设时先依序找 PATH 上的 python3.13 到 python3.10，都没有才往更高版本找。Python 入口脚本只检查版本（不够就以退出码 2 报错并给出 `PYTHON` 用法），不会自己换解释器。文档与脚本印出的命令写 `"${PYTHON:-python3}"`：没设 `PYTHON` 时回落到 `python3`，版本不够照样得到友好的退出码 2。`check.sh` 比对的是产出 `governance/test_report.json` 的解释器版本：换了版本要重新产出，运行 `bash scripts/finalize.sh <人>`。所有命令可用 `./ledger <command> [args...]` 调用（清单以 `cli_manifest.json` 为准），上手指南见 [CLI_GUIDE.html](verification/generated/CLI_GUIDE.html)。

```bash
# 0. 指定一个 ≥ 3.10 的解释器（系统默认的 python3 可能更旧；旧版本下脚本会以退出码 2 报错并列出本机可用的解释器）
export PYTHON=python3.11
# 看本仓看板：浏览器打开 governance/ledger-driven-dev.html

# 1. 接入自己的项目：先只读判定
"${PYTHON:-python3}" scripts/ledger_control.py plan --target /path/to/project --intent "接手现有项目" --json
# 新项目（目录不存在会自动创建，并 git init、写 .gitignore；结尾列出接下来要跑的命令）
"${PYTHON:-python3}" scripts/init_project.py --target /path/to/new --code MYPROJ --name "我的项目" --intent "新建项目"
# 2. 安装技能（只读副本，需人批准：<人> 填真人的名字或事先授权的代号）
"${PYTHON:-python3}" scripts/asset_bundle.py install --target /path/to/new --apply --approved-by <人>
# 3. 规划：登记能力点（编辑 governance/registry.json）→ 生成与校验 → 立项
cd /path/to/new
"${PYTHON:-python3}" governance/build_capability_model.py --root .
"${PYTHON:-python3}" governance/verify_ledger.py --root . --strict
"${PYTHON:-python3}" /path/to/ledger-driven-dev/scripts/ledger_decide.py --ledger governance/DECISION_LEDGER.json \
  --code <能力码> --title "MYPROJ · 能力建设 · 实现存储" --rationale "规划" \
  --target-level L3 --approved-by <人> --reason "本轮规划"
# 4. 实现与单测写完后，一键收口（测试 → 产证 → 测试记录 → 同步 → 重算 → 校验 → 决策结案）
"${PYTHON:-python3}" /path/to/ledger-driven-dev/scripts/ledger_finish.py --root . --approved-by <人> --close-decisions
# 5. 收口只暂存不提交：生成物有变化属正常，请提交
git add -A
git commit -m "实现 + 收口"
```

几点要说明：

- **为什么写 `"${PYTHON:-python3}"`**：它是 `./ledger` 和 shell 入口认的环境变量，脚本打印出来的命令也用它（Python 入口脚本本身只检查版本）；每条示例都能被测试按脚本自己的参数解析器检查；`./ledger` 是方法仓里的分发器，下游项目里没有。
- **批准人**：`--approved-by` 必须是人，不得是执行的 Agent。人不在场时 Agent 要停下来请人批准，或由人事先授权一个代号；沙盒试用时 Agent 代填的名字只是试用代填，不是真人批准，要标明。
- **登记能力点**：`governance/registry.json` 是唯一允许手改的输入文件（没有专门的登记指令）。生成器每次重算会重排它的版面并补写 `test_records`，改之前先重新读一遍。完整示例见下面两段（技能 [project-bootstrap](skills/project-bootstrap/SKILL.md) 里也有）。
- **相对路径**：`--ledger governance/DECISION_LEDGER.json` 这类相对路径要求当前目录是项目根目录。
- **测试目录**：`tests/` 及其子目录要有 `__init__.py`，否则标准 `unittest discover -s tests -t .` 加载不了，`run_tests.py` 会给出告警。

登记能力点的两个完整示例。**在既有 module 下新增一个 cap**（追加到该 module 的 `caps` 数组）：

```json
{"name": "导出", "domain": "EXPORT", "impl": ["notes/export.py"], "tests": ["tests/unit/test_export.py"]}
```

**新增一个 module**（追加到顶层 `modules` 数组；`code` 是能力码第二段，`domain` 是第三段）：

```json
{
  "code": "CLI",
  "name": "命令行",
  "src": ["notes/"],
  "caps": [
    {"name": "命令", "domain": "CMD", "impl": ["notes/cli.py"], "tests": ["tests/unit/test_cli.py"]}
  ]
}
```

存量项目的接入步骤见 [概念与快速上手](docs/01-概念与快速上手.md)。本仓的统一门禁是 `bash scripts/check.sh`。

## 文档地图

| 文档 | 内容 |
|---|---|
| [项目目标 GOALS](docs/GOALS.md) | ledger 最后要做到什么、现在差多少、照什么顺序补（方向文件，owner 定版） |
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
