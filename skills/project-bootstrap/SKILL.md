---
name: project-bootstrap
description: |
  项目治理初始化：支持 greenfield 新建与 adopt 存量接入两种模式；
  从模板或已确认草稿生成 registry/账本/看板，记录来源 provenance，不覆盖既有文件。
  Triggers: "初始化项目", "新建项目骨架", "立项", "接入历史项目", "生成治理骨架",
  "bootstrap", "scaffold", "init project", "adopt project"
license: MIT
metadata:
  scope: downstream
  author: ledger-driven-dev
  version: "2.0.0"
  risk_level: write_with_guard
  related_skills: [project-discover, ledger-scan, ledger-verify]
---

# Project Bootstrap

## 执行语境（先读）

下游项目里没有 `scripts/`。本文里写 `scripts/xxx.py` 的方法仓脚本，一律用**方法仓的绝对路径**调用，
并把参数指向本项目（`--root`／`--target`／`--ledger`）：

```bash
"${PYTHON:-python3}" <方法仓>/scripts/xxx.py --root .
```

`<方法仓>` 就是项目根 `.ledger-method-repo` 文件里记录的路径（安装技能时写入，已被 `.gitignore`，不入库）。
写 `governance/xxx.py` 的是项目内的工具副本，直接在项目根调用。

**换机器、换用户后**：`.ledger-method-repo` 不存在或路径失效，`asset_bundle.py` 的 `verify` 会报 `method_repo`。
在新机器上的方法仓里重跑下面这条命令即可重新记录：

```bash
"${PYTHON:-python3}" <方法仓>/scripts/asset_bundle.py install --target <本项目绝对路径> --apply --approved-by <人>
```

## When to Use

目标是空目录（新建），或存量项目的发现草稿已被人确认。

## 输入 / 输出契约

| 项 | 值 |
|---|---|
| 输入 | `--target`、`--code`、`--name`、`--mode greenfield\|adopt`、可选 `--from-draft` / `--intent` |
| 输出 | `governance/{registry.json,DECISION_LEDGER.json,index.html,build_capability_model.py,verify_ledger.py,run_tests.py}` |
| 副作用 | 写治理骨架；既有文件默认跳过；账本写入 `provenance` 与一条 `D-001` 接入事实 |
| 保护 | 草稿、源码、既有账本永不自动改写；外部路径只保留文件名 |

## 步骤

```bash
# 新建：空目录
"${PYTHON:-python3}" scripts/init_project.py --target /path/to/new --code NEW --name "新项目" --intent "新建项目"

# 接入：已确认草稿
"${PYTHON:-python3}" scripts/init_project.py --target /path/to/legacy --mode adopt \
  --from-draft /path/to/legacy/governance/registry.draft.json --code LEG --intent "接手历史项目"

# 两种模式都必须做：
cd /path/to/project && "${PYTHON:-python3}" governance/build_capability_model.py --root . --dry-run
"${PYTHON:-python3}" governance/verify_ledger.py --root . --strict
```

## 登记能力点：registry.json 是唯一允许手改的输入

`governance/registry.json` 是唯一允许手改的输入文件（没有专门的登记指令：登记能力点就是编辑它）。生成器每次重算会**重排它的版面并补写 `test_records` 声明**，所以每次改之前先重新读一遍文件，别凭记忆里的文本去替换。

**示例一：在既有 module 下新增一个 cap**——把下面这个对象追加到该 module 的 `caps` 数组里：

```json
{"name": "导出", "domain": "EXPORT", "impl": ["notes/export.py"], "tests": ["tests/unit/test_export.py"]}
```

**示例二：新增一个 module**——把下面这个对象追加到顶层 `modules` 数组里（module 的 `code` 是能力码第二段，`caps` 里的 `domain` 是第三段）：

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

改完先跑生成器与 `verify --strict`；实现与单测还没写时照样可以先登记，规划阶段 verify 不会失败。

## 解读输出

- `跳过（已存在）` → 保护生效；确认是否该人工合并，不要顺手加 `--force`；
- `provenance.source=template` 表示新建；`governance/registry.draft.json` 表示来自盘点；
- `D-001` 只记录接入事实，不代表任何能力完成；
- dry-run 显示的高等级若与事实不符，先查 `impl` 路径是否误命中。

## 禁止

- 禁止在目标非空时按 greenfield 直接写入；先停下请人澄清边界；
- 禁止初始化时手填 `level` / `completion` / `history.events` / 看板内嵌数据；
- 禁止用 `--force` 绕过冲突而不记录原因；
- 禁止替人决定哪些历史决策作废——旧资料保留为证据。

## 失败处理

| 现象 | 处理 |
|---|---|
| adopt 找不到草稿 | 退出码 2；先跑 `project-discover`，或显式给 `--from-draft` |
| 草稿 JSON 不合法 | 修正草稿；必须是对象且含 `modules` 数组 |
| 目标目录不存在 | 退出码 2，确认路径 |
| `verify --strict` 失败 | 修 registry 配置后重跑生成器，不手改账本 |
