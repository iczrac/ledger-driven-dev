# PROJECT_BRIEF · METHOD Ledger-Driven Dev 方法论仓库（自举）

> 本文件由 `scripts/rebuild_docs.py` 从 registry 与账本重建。请勿手改；修改事实源后重新生成。

## 为什么

单一事实源：决策、裁决、待办及能力索引的唯一写入点。

## 目标

- 覆盖 1 个模块、22 个能力点，能力编码为唯一身份证。
- 完成度只能由真实证据派生；证据消失则等级回落。
- 每个能力点都能对应到文档、测试、实现代码与账本决策。

## 现状（由账本派生）

- 整体完成度：0.95
- 等级分布：{"L0": 1, "L5": 21}
- 决策数：16

## 边界 / 状态词

- 决策：`proposed` / `decided` / `done` / `deferred` / `superseded`；
- 成熟度：`L0` 规划 → `L1` 契约 → `L2` 实现 → `L3` 单测 → `L4` 运行验证 → `L5` 生产闭环；
- 证据分层：`declared`（文件存在）/ `verified`（有通过的测试报告）。

## 关联

- `governance/registry.json`：唯一手写清单；
- `governance/DECISION_LEDGER.json`：决策、历史、经验与能力派生结果；
- `docs/generated/CAPABILITY_INDEX.md`：编码 ↔ 证据对应表。
