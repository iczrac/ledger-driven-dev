---
name: ledger-finish
description: |
  下游项目的收口与运行证据：实现写完后一条命令跑完测试、产证、测试记录、同步、重算、校验，
  并把证据达标的决策结案；开启 governance_gate 的项目用它记录 L5 的独立运行证据。
  Triggers: "收口", "实现写完了", "结案", "把决策改成 done", "升 L5", "运行证据",
  "finish", "close decision", "runtime evidence"
license: MIT
metadata:
  scope: downstream
  author: ledger-driven-dev
  version: "2.0.0"
  risk_level: write_with_guard
  related_skills: [ledger-decide, ledger-verify, execution]
---

# Ledger Finish

## 执行语境（先读）

下游项目里没有 `scripts/`。本文里写 `scripts/xxx.py` 的方法仓脚本，一律用**方法仓的绝对路径**调用，
并把参数指向本项目（`--root`／`--target`／`--ledger`）：

```bash
python3 <方法仓>/scripts/xxx.py --root .
```

`<方法仓>` 就是安装技能时记录在 `governance/ASSET_MANIFEST.json` 的 `method_repo` 字段。
写 `governance/xxx.py` 的是项目内的工具副本，直接在项目根调用。

## When to Use

下游循环的「收口 → 结案 → 运行证据」三步：立项（`ledger-decide`）、实现（`execution`）之后。

## 步骤

```bash
# 1. 一键收口：暂存证据文件 → 跑测试 → 产证 → 测试记录 → 同步 → 重算 → 校验；失败即停并印下一步
python3 <方法仓>/scripts/ledger_finish.py --root . --approved-by <人> --close-decisions

# 2. 结案（不带 --close-decisions 时手动结）：只看生成器算出的真实等级，不达标会拒绝并说明缺什么
python3 <方法仓>/scripts/ledger_decide.py done --root . --id D-002 --approved-by <人> --reason "证据达标"

# 3. L5 运行证据（registry 里 governance_gate=true 才需要）：真的运行能力，不能是测试运行
python3 <方法仓>/scripts/ledger_runtime.py record --root . --code <能力码> \
    --run "<运行该能力的命令>" --approved-by <人>
python3 <方法仓>/scripts/ledger_runtime.py status --root .

# 4. 账本只追加检查（收口会自动跑；单独查）
python3 <方法仓>/scripts/ledger_append_only.py --root .
```

## 硬纪律

1. **结案只看真实等级**：账本里自己填的字段（例如结案事件的 `level_reached`）一律不采信；
2. **L5 要独立运行证据**：与当前实现版本绑定，实现一变就过期降回 L4；unittest／pytest／`run_tests` 不算；
3. **批准人由人给**：`--approved-by` 不得是执行的 Agent；
4. **不手改账本**：状态、事件、运行证据记录都只经上面的命令写；手改会被只追加检查（对照 git 历史）抓到。

## 失败处理

| 现象 | 处理 |
|---|---|
| `[FAIL] append-only` | 有人改了既有事件或手改了状态；还原后重跑。旧账本先 `ledger_append_only.py freeze` 冻结旧决策名单 |
| 结案被拒 | 按提示补证据（缺契约/实现/单测/记录），重跑收口再结案 |
| 运行证据被拒（测试运行） | 换成运行能力本身的命令 |
