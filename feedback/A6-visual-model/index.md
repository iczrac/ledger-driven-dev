# A6 交付级架构图 · 交付清单

- 工作项：`W-TODO-001`（owner `iczrac`，2026-12-02 按基线确认收口为 `done`）
- 建模基线：**v2 实施现状**（2026-12-02 iczrac 确认换基线；骨架 S1–S6 / T1–T3 / A1–A13 仍来自 11-27 原方案，v2 §3.1 明确保留）
- 完成日期：2026-12-01（首产）／2026-12-02（换基线重算）
- 定位：**给人看的展示投影**，不作门禁判定依据（`docs/24` §五）；换基线不改任何门禁与账本字段

---

## 一、三套交付图（对应原方案 A6 的 SBR／MBSE／KSB）

| 规范 | 文件 | 内容 | 自检 |
|---|---|---|---|
| SBR v2.0 | `sbr.svg` / `sbr.html` | 1600×900，8 组件（人 / 复述门 / 网关 / 账本 / 全链 / 门禁 / 看板 / Julia），结构-行为-关系三维，10 条贝塞尔连线，数据流/控制流/反馈流/关键路径图例 | 7/7：画布、5–9 组件、无孤立、图例、贝塞尔、箭头、关键路径 |
| MBSE | `mbse.svg` / `mbse.html` | SysML 五层（需求/功能/逻辑/物理/行为）30 元素，R1–R6 六条真实需求，每个下游元素 `«refine»` 到需求，构造型齐全 | 7/7：五层、30 元素、父节点存在、构造型、追溯线、说明、XML |
| KSB v3.6 | `knowledge_top.html` / `knowledge_middle.html` / `knowledge_bottom.html` / `knowledge_learning_path.html` + `知识体系_CapabilityForge.md` + `knowledge_graph.json` | 三层四图：90 节点 / 143 边 / 53 真实能力点，全局配色联动，领域边界界定齐全，学习路线 LR-DAG | 6/6：边界、≥50 点、53 能力点、四图、配色、JSON |

生成脚本：`make_sbr.py` / `make_mbse.py` / `make_ksb.py`（可复算，输出逐字节稳定）。
事实来源：`A6-FACTS.md`（每数字标注 codegraph / 账本 / 文档出处）。

---

## 二、规范出处与许可

三套规范来自 `PJZer0/visual-model`，**CC BY 4.0**（Copyright 2026 sharptoolbox），可自由引用、改编、再分发，需注明出处。

- `SBR_v2.md` — SBR Structure-Behavior-Relation v2.0
- `MBSE.md` — MBSE（SysML 五层）
- `KSB_V4.md` — 文件名标 V4，内容标 **v3.6**（以内容为准）

本项目只引用规范方法，未把规范纳入方法资产（沿用 `docs/24` §五「不纳入」的既定结论）。

---

## 三、CDN 与离线说明

- SBR / MBSE：纯 SVG，无外部依赖，离线可看。
- KSB 顶层/底层/路线图按规范用 D3.js v7 / ECharts v5 / dagre-d3 CDN；中间层纯 HTML/CSS 无依赖。
- 每张 KSB 图在 CDN 未加载时显示明文提示，不白屏；结构化数据始终在 `knowledge_graph.json`，可离线读取。

---

## 四、既有问题：`METHOD.GOV.VISUAL.12` 证据强度 fail（2026-12-02 已收口）

> **收口结果**：2026-12-02 iczrac 统一三个 high 待办 owner 后，按「真实拆分、不造绿」原则修复证据归属：8 条断言拆到领域专属测试档，`test_board_analytics_contract` 归还 `ANALYTICS.14`、`test_local_d3_contract` 归还 `D3.15`；VISUAL.12 / WORKBENCH.13 的自有断言改为调用 `board_contract.view_contract_missing()`，行使可核对 Python 载体。实测 `scripts/evidence_strength.py --root .` 由 `fail 3` 变 `fail 0`（22 能力点、`DOC_LIFE.17` 仍为正常 na），三个待办已由 `work_panel.py close --apply --approved-by iczrac` 关闭。以下原始诊断作为**历史截面**保留，不回写。

> **既有问题，非本次 A6 引入。** 2026-12-01 复跑 `bash scripts/check.sh --fast` 的「证据强度（shadow）」阶段仍报 fail；该阶段是**只读诊断，不阻断门禁**（门禁整体 PASS），但 A6 关联能力点的证据不能被说成已核对通过。

原始诊断（摘录）：

```
[EVID-STRENGTH] 合计：22 个能力点 · fail 3 个（METHOD.GOV.BOARD.11,METHOD.GOV.VISUAL.12,METHOD.GOV.WORKBENCH.13）
[EVID-STRENGTH] METHOD.GOV.VISUAL.12  fail  fail  fail  fail  [载体形态=unscannable]
  证据集合与 METHOD.GOV.BOARD.11,METHOD.GOV.WORKBENCH.13 逐字相同 |
  自有断言只落在**不可核对的载体**上（['templates/index.html.template']）——
  声明了但治理模型扫不到，绑定门禁与图纸都看不见它，等级仍靠旁证撑起 |
  记录领了别人的断言：test_board_analytics_contract→属于 METHOD.GOV.ANALYTICS.14
```

三项判据逐条说明：

| 判据 | 结果 | 具体问题 |
|---|---|---|
| S1 证据集合唯一性 | fail | 与 `METHOD.GOV.BOARD.11`、`METHOD.GOV.WORKBENCH.13` 的证据集合逐字相同，无法区分三者各自证明了什么 |
| S2 载体可核对性 | fail | 可核对载体 = 治理模型 `SymbolIndex` 能索引的 Python 模块；VISUAL.12 声明的 impl 只有 `templates/index.html.template`，模板不在可核对集合，自有断言行使不到可核对载体 |
| S3 记录归属一致性 | fail | 测试记录领了别人的断言：`test_board_analytics_contract` 属于 `METHOD.GOV.ANALYTICS.14` |

影响与边界：

- A6 与 `METHOD.GOV.VISUAL.12` 目前只有「声明关联」，没有治理模型能核对的自有证据，能力等级靠旁证撑起。
- 本目录三图放在 `feedback/`，按 `docs/24` §五不纳入方法资产；因此**既不修复也不恶化**该诊断。
- 图形本身按既定口径只作展示投影，不作门禁判定依据；本问题不影响三图的内容真实性，但影响「A6 证据是否已核对」的表述。

转正路径（需人批准，不在本次 A6 范围）：把自有断言落到可核对的 Python 载体（或明确改声明口径）、拆开三份逐字相同的证据集合、把 `test_board_analytics_contract` 归还 `METHOD.GOV.ANALYTICS.14`，再走证据契约变更 → 人批准 → S5 复验。

同根因的 `METHOD.GOV.BOARD.11`（`mixed`）与 `METHOD.GOV.WORKBENCH.13`（`unscannable`）也 fail，各有独立 high 待办；本清单只记 A6 关联的 VISUAL.12，其余项目级既有问题见 `feedback/EXISTING-ISSUES-AUDIT-2026-12-01.md`。

---

## 五、基线确认与遗留

1. **建模基线（已确认）**：2026-12-02 iczrac 裁决由「11-27 原方案暂定」换为 **v2 实施现状**；三图与 `A6-FACTS.md` 已按新基线重算（SBR 节点数字、MBSE R1–R6 需求层、KSB 输入材料与领域定义均同步）。骨架仍来自 11-27 原方案，属 v2 §3.1 明确保留项，不回写历史文件。
2. **交付物落点（维持）**：留在 `feedback/A6-visual-model/`，不进方法资产、不触发整包升级；与系统看板第 8 视图「架构图」分工——后者是只读投影，前者是交付级产物。
3. **是否纳入门禁（维持）**：按 `docs/24` 结论保持为展示投影；若要求机器校验图形，需另走 `goal-propose` → 人批准 → 证据契约变更。
4. **W-TODO-001（已收口）**：基线确认后通过 `work_panel.py close --id W-TODO-001 --apply --approved-by iczrac` 关单，关闭依据为「三图按 v2 现状重算完成 + 基线经人确认」。控制塔执行镜不再显示该待办。
5. **VISUAL.12 证据短板（已收口）**：详见 §四的收口结果。`VISUAL.12` 与 `BOARD.11` / `WORKBENCH.13` 三条同根因问题已于 2026-12-02 一并修复并关单；三图本身不修复也不恶化该问题。

---

## 六、复验命令

```bash
cd ledger-driven-dev/feedback/A6-visual-model
python3 make_sbr.py && python3 make_mbse.py && python3 make_ksb.py
python3 -c "import xml.etree.ElementTree as E; E.parse('sbr.svg'); E.parse('mbse.svg'); print('XML_OK')"
python3 -c "import json; json.load(open('knowledge_graph.json')); print('JSON_OK')"
```
