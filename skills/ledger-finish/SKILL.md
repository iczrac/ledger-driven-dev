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

下游循环的「收口 → 结案 → 运行证据」三步：立项（`ledger-decide`）、实现（`execution`）之后。

## 步骤

```bash
# 1. 一键收口：暂存证据文件 → 跑测试 → 产证 → 测试记录 → 同步 → 重算 → 校验；失败即停并印下一步
"${PYTHON:-python3}" <方法仓>/scripts/ledger_finish.py --root . --approved-by <人> --close-decisions

# 2. 结案（不带 --close-decisions 时手动结）：只看生成器算出的真实等级，不达标会拒绝并说明缺什么
"${PYTHON:-python3}" <方法仓>/scripts/ledger_decide.py done --root . --id D-002 --approved-by <人> --reason "证据达标"

# 3. L5 运行证据（registry 里 governance_gate=true 才需要）：真的运行能力，不能是测试运行
"${PYTHON:-python3}" <方法仓>/scripts/ledger_runtime.py record --root . --code <能力码> \
    --run "<运行该能力的命令>" --approved-by <人> --reason "<确认命令确实执行了该能力的依据>"
"${PYTHON:-python3}" <方法仓>/scripts/ledger_runtime.py status --root .

# 4. 账本只追加检查（收口会自动跑；单独查）
"${PYTHON:-python3}" <方法仓>/scripts/ledger_append_only.py --root .
```

## 批准人（`--approved-by`）

批准人必须是人，不得是执行的 Agent。人不在场时，Agent 不要自己编一个名字：**停下来请人批准**，或由人**事先授权一个代号**（写进任务说明或对话里，再用这个代号）。沙盒试用时 Agent 代填的名字（例如 `trial-owner`）只是试用代填，不是真人批准，要在记录里和回报里标明。

## 收口之后要提交

`ledger_finish` 只暂存、不提交。收口之后账本、看板、测试报告、测试记录这些生成物有变化属正常，请提交（命令结尾也会印出来）；提交之后下一次只追加检查才有新的比对基线：

```bash
git add -A
git commit -m "<说明>"
```

## 硬纪律

1. **结案只看真实等级**：账本里自己填的字段（例如结案事件的 `level_reached`）一律不采信；
2. **L5 要独立运行证据**：与当前实现版本绑定，实现一变就过期降回 L4（降级重算要带 `--allow-regress`，否则生成器拒绝写盘）；unittest／pytest／`run_tests` 不算；
3. **批准人由人给**：`--approved-by` 不得是执行的 Agent；
4. **不手改账本**：状态、事件、运行证据记录都只经上面的命令写；粗心的手动修改会被只追加检查（对照 git 历史）抓到；蓄意手写账本 JSON 不在工具防范范围内（见下面的威胁模型）。

## 威胁模型

**威胁模型**：工具要防的是 agent 走捷径（用受支持的指令或参数取巧）和粗心的手动修改；蓄意手写账本 JSON（伪造事件、快照、转移纪录）不在工具防范范围内，交给 git 审查加 CI 的已提交状态检查；伪造证据本身（例如 CI 也会跑的假测试）、改写 git 历史（靠分支保护）同样不在范围内。`verify` 与只追加检查都不能防蓄意伪造，文档与技能都不得暗示它们能。

## 失败处理

| 现象 | 处理 |
|---|---|
| `[FAIL] append-only` | 有人改了既有事件或手改了状态；还原后重跑。旧账本先 `ledger_append_only.py` 的 `freeze` 冻结旧决策名单 |
| 结案被拒 | 按提示补证据（缺契约/实现/单测/记录），重跑收口再结案 |
| 运行证据被拒（测试运行） | 换成运行能力本身的命令 |
