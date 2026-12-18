---
name: asset-install
description: |
  让技能在目标项目里真正可用：只读安装、逐文件清单、账本绑定、漂移检测。
  Triggers: "资产安装", "技能可用", "asset install", "installed assets",
  "SKILL.md 漂移", "SKILL.md 缺失", "upgrade M7"
license: MIT
metadata:
  scope: downstream
  author: iczrac
  version: "2.0.0"
  risk_level: write_with_guard
  related_skills: [method-assets, ledger-upgrade, agent-gate]
---

# Asset Install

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

- 升级后需要证明「Agent 在项目里能加载这批技能」，而不只是账本里有一个 digest；
- 项目内 `.workbuddy/skills/` 被人改过、缺文件、留着旧版本；
- 发布新 tag 后要把新技能推到已接入的项目。

## 核心判断

v1.1.0 只有 `governance_meta.method_assets` 摘要，目标项目里没有一份可加载的 SKILL.md。
v1.2.0 用 **只读部署副本** 解决：权威源仍是方法论仓库 tag，副本逐字节一致、禁止编辑。

| 层 | 内容 | 谁写 |
|---|---|---|
| 权威源 | `skills/*/SKILL.md` | 方法论仓库 + git tag |
| 部署副本 | `<P>/.workbuddy/skills/<name>/SKILL.md` | `asset_bundle.py` 的 `install --apply` |
| 副本清单 | `<P>/governance/ASSET_MANIFEST.json` | 同上（逐文件 sha256 + 整包 digest） |
| 账本绑定 | `governance_meta.installed_assets.digest` | `upgrade.py` M7 |

**不产生第二事实源**：副本是带 sha256 的只读产物，任何手改都会被判 drift；
清单只记哈希，不含规则正文；`method_assets` 摘要与 `installed_assets` 摘要同源同算法。

## 步骤

```bash
"${PYTHON:-python3}" scripts/asset_bundle.py --check
# 只读预演
"${PYTHON:-python3}" scripts/asset_bundle.py install --target P --json
# 人批准才写盘
"${PYTHON:-python3}" scripts/asset_bundle.py install --target P --apply \
    --approved-by "审批人姓名" --json
# 副本/清单/账本三方一致
"${PYTHON:-python3}" scripts/asset_bundle.py verify --target P --json
# installed_assets 项必须 pass
"${PYTHON:-python3}" scripts/upgrade.py --target P verify --json
```

日常升级不需要单独跑 install：`upgrade.py` 的 `apply` 的 M7 会统一备份、安装、绑定。
`rollback` 会恢复旧副本，并移除升级前不存在的安装产物（仅按 `.workbuddy/` 白名单）。

## 输出契约

`asset-install-verify/1`：`ok` / `digest` / `file_count` / `counts` / `errors[]`。
`ok=false` 时退出码 1，常见错误：

| id | 含义 | 修复 |
|---|---|---|
| `missing` | 副本缺失 | 重新批准安装 |
| `drift` | 副本内容与权威源不一致 | 重新批准安装（不要手改追平） |
| `manifest_*` | 清单缺失 / 摘要不符 / 文件集合不符 | 重新批准安装 |
| `ledger_binding` | 账本没绑当前摘要 | 跑 `upgrade.py` 的 `apply` 的 M7 |

## 禁止

- 在目标项目里编辑 `SKILL.md` 来「修好」校验；
- 为了让 `verify` 变绿手改 `ASSET_MANIFEST.json` 或 `installed_assets.digest`；
- 把整包资产复制进 `governance/` 造第二份规则；
- 跳过 `--approved-by` 自行安装。

## 失败处理

- `stale_protected`：旧清单里的文件被人改过，脚本不会删除，需人工比对后决定；
- `verify` 报 `missing` / `drift`：副本缺失或被改，重新人批准安装，不手改追平；
- Windows 等平台无 `fcntl` 不影响安装，但并发保护降级（见 `agent-gate`）。
