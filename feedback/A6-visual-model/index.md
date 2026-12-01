# A6 交付级架构图 · 交付清单

- 工作项：`W-TODO-001`（owner `iczrac`，当前 `open` / `med`）
- 建模基线：**11-27 原方案**（提出方暂定，待 iczrac 确认）
- 完成日期：2026-12-01
- 定位：**给人看的展示投影**，不作门禁判定依据（`docs/24` §五）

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

## 四、待确认（提交 iczrac）

1. **建模基线**：三张图按 11-27 原方案建模，属提出方暂定，待 iczrac 确认；若改用 v2 实施现状为基线，三图需重算。
2. **交付物落点**：当前放在 `feedback/A6-visual-model/`（不进方法资产、不触发整包升级）。是否需挪到正式交付目录或纳入看板，待人裁决。
3. **是否纳入门禁**：按 `docs/24` 结论保持为展示投影；若要求机器校验图形，需另走 `goal-propose` → 人批准 → 证据契约变更。
4. **W-TODO-001 状态**：图已成但基线待确认，工作项仍保持 `open`；确认后再决定是否 close 或补条件。
5. **关联能力点证据短板（既有问题，非本次引入）**：`check.sh --fast` 的 shadow 诊断显示 `METHOD.GOV.VISUAL.12`（A6 关联能力）失败，自有断言只落在 `templates/index.html.template` 这一治理模型扫不到的载体上，且记录了别人的断言（`test_board_analytics_contract` 属 `METHOD.GOV.ANALYTICS.14`）。本目录图文件置于 `feedback/`，不改变该诊断；若要把 A6 升到可核对证据，需另走 capacibility 证据契约变更与人批准。

---

## 五、复验命令

```bash
cd ledger-driven-dev/feedback/A6-visual-model
python3 make_sbr.py && python3 make_mbse.py && python3 make_ksb.py
python3 -c "import xml.etree.ElementTree as E; E.parse('sbr.svg'); E.parse('mbse.svg'); print('XML_OK')"
python3 -c "import json; json.load(open('knowledge_graph.json')); print('JSON_OK')"
```
