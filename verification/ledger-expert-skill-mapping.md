# ledger 專家↔技能↔模組三態映射表

> 現況校正（2026-12-15，Julia）：本檔是**唯讀映射**，不是技能採納、不是路由改造、不是刪除。專家 id 是 `experts/*/EXPERT.md` 的 frontmatter name；技能是 `skills/*/SKILL.md`（27 張）；M1–M8 是 `governance/registry.json` 的模組 code；能力碼是 `METHOD.GOV.*`。權威現況以 `PYTHONPATH=scripts python3 -c 'import route_expert; route_expert.EXPERT_CARDS'`、registry 與各 SKILL.md 為準。

評估對象：9 個專家角色、27 個技能、8 個模組（24 能力）的對應；不含 Julia repo、不含 automation、不含刪除。

## 一句話結論

9 個專家中 **7 個是「已由技能承接的歷史別名」、2 個是「技能封面已補但路由卡尚未引用」的待接通別名**；沒有任何專家需要升格為唯一職責。控制入口 `ledger-control` 不對應專家，是第 27 張技能的跨域控制層。

## 三態定義

- **唯一職責**：某職責只有一個技能承接，且無其他專家共享 → 本輪無此類。
- **已由技能承接（歷史別名）**：專家卡的 duty 已被 EXPERT_CARDS 內的技能覆蓋，專家名只是路由歷史別名 → 7 個。
- **待接通（封面已補、路由未引用）**：`skills/` 有直接對應的封面，但 `EXPERT_CARDS[expert].skills` 尚未列入 → 2 個。

## 映射表（9 列，逐列 source_ref 可驗證）

| 專家 | 狀態 | 承接技能（EXPERT_CARDS 實值） | 關聯模組 |
|---|---|---|---|
| evidence-auditor | 已由技能承接（歷史別名） | ledger-guard, ledger-verify, graph-compare, layout-inspect, agent-gate, board-layout, scale-budget, test-map, work-panel, doc-lifecycle | M3／M5／M7／M8 |
| expert-router | 已由技能承接（歷史別名） | intent-restate, expert-route | M7 |
| goal-orchestrator | 已由技能承接（歷史別名） | goal-orchestrate, expert-route, expert-run, ledger-scan, ledger-verify, scenario-guard, agent-gate, work-panel | M6／M7 |
| greenfield-architect | 已由技能承接（歷史別名） | project-bootstrap, layout-inspect, doc-rebuild, ledger-scan, ledger-verify | M1／M3／M5 |
| ledger-steward | 已由技能承接（歷史別名） | ledger-scan, ledger-verify, ledger-decide, ledger-lesson, graph-compare, layout-inspect, agent-gate, work-panel, doc-lifecycle, doc-rebuild | M5／M6／M7 |
| loop-executor | **待接通** | ledger-scan, ledger-verify, doc-rebuild, graph-compare, agent-gate, work-panel, test-map, doc-lifecycle → `execution` 封面已建但**未在 EXPERT_CARDS.skills 內** | M5／M7 |
| platform-steward | 已由技能承接（歷史別名） | ledger-upgrade, agent-gate, scenario-guard, layout-inspect, board-layout, scale-budget, method-assets, asset-install, test-map, work-panel | M1／M5／M7／M8 |
| project-archaeologist | 已由技能承接（歷史別名） | project-discover, layout-inspect, graph-compare, ledger-scan, ledger-verify | M3／M5 |
| release-steward | **待接通** | ledger-verify, ledger-guard, graph-compare, scenario-guard, layout-inspect, agent-gate → `lifecycle` 封面已建但**未在 EXPERT_CARDS.skills 內** | M5／M7 |

跨域：`ledger-control`（新增第 27 張）不對應任何專家；它在 `skills/ledger-control/SKILL.md` 自述為唯讀 plan/status 入口，`write_entry=scripts/agent_gateway.py`，不取代任何單一專家。

## 落地落差（如實）

1. `skills/lifecycle`、`skills/execution`、`skills/ledger-control` 三張新封面已入技能清單（27 張，`route_expert --check-assets ok=true`），但 `EXPERT_CARDS` 的 `skills` 陣列尚未引用前三者的任何一個。
2. 這不讓 `--check-assets` 判錯（它只驗清單內的檔案 frontmatter／digest），但代表「封面存在 ≠ 路由會選它」；若現在删專家卡，路由仍只認舊技能別名。
3. 因此「捨棄多角色」的正確順序是：**先把三張新技能寫入 EXPERT_CARDS.skills（或改路由首選 skill-based）→ 再降專家為別名 → 最後才删卡**。本輪只做映射表，不改路由。

## 為何不選其他

🛑 沒有把 7 個「已承接」專家直接删掉：`EXPERT_CARDS` 仍以專家 id 為路由鍵，删了 `route_expert` 的 `archive/retire` 等意圖會找不到負責人。  
🛑 沒有把 `ledger-control` 算作第 10 個專家：它是跨域控制入口，不是角色。  
🛑 沒有把模組對應硬填成一個 id：專家—技能—能力碼是三對多關係，硬填會造假對應。  
🛑 沒有改 registry／能力碼／`Agent.role`：那些是向後相容邊界，不在本輪。

## 後續規劃

1. **優先 1**：把 `lifecycle`／`execution`／`ledger-control` 三張技能寫入 `EXPERT_CARDS.skills` 與 `route_expert` 的關鍵字表，出口＝`plan --intent '归档交付'` 與 `--intent '按任务卡开发'` 各自命中新技能、`check.sh` 全綠。
2. **優先 2**：讓路由首選 skill-based、專家 id 降為別名，出口＝舊入口向後相容、新入口可用、既有 1622 測試仍綠。
3. **優先 3**：實際删除 `experts/`／`.workbuddy/experts/` 另開不可逆決策題由你點頭；未點頭不碰。  
   Parked：改 registry 能力碼、改 `Agent.role`、里程碑 tag。

## 需要你決定

無；本輪只做映射表。下一步（優先 1）是改路由契約的可逆工作，我會另開工作項；删除專家模組仍等你明確點頭。

## 略過了什麼、風險

⚠️ 映射是依 `EXPERT_CARDS.duty` 與技能 description／Triggers 的語意對應，未逐條跑行為等價測試。  
⚠️ 模組關聯是依技能描述與能力碼主題推斷，非 registry 內的正式欄位；不可當成機械判據。  
⚠️ 本輪不改任何檔案，只新增本映射表；兩倉仍 0/0。  
🚫 沒改 ledger 既有檔、沒刪專家、沒建立 automation、沒開 PR。
