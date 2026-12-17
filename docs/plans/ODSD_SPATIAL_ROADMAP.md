# ODSD_SPATIAL_ROADMAP · 本體藍圖與空間通路

> 2026-12-17 註：`examples/demo-shop` 已剔除（owner 決定以本倉自身為唯一落地專案）。下文提及它的段落是當時的交付紀錄。

> 人寫、可改。本檔是規劃筆記，**不是**事實源，**不是** `docs/generated/` 派生物，**不是**已登記能力點。
> 可信決策仍只寫入 `governance/DECISION_LEDGER.json`。編號方法論文（`docs/NN-*.md`）升格前，須另開人批准決策。
> 本檔與下列文件的關係是**提案**：`docs/23-本体投影.md`、`docs/37-派生物同代与图系判据.md`、`docs/15-文件架构.md`。

日期：2026-12-10。方法倉現況錨點：`METHOD_VERSION` 2.40.0（以 `scripts/upgrade.py` 為準，本筆記不跟隨自動改寫）。

## 為什麼

用本體抽象全過程、全層面，再組織成藍圖，作為 AI 開發與迭代的核心載體，是本體驅動軟件開發（ODSD）、模型驅動開發與 Spec/Blueprint-driven 的組合。人與 Agent 要共用同一套可版本化的模型：可視化給人評審，機器可讀底層給 AI 生成與改碼。空間視覺化（含 visionOS）是同一模型的另一種投影，用來看見結構、狀態、關聯，並在批准後操作。

本筆記把這條路對上 ledger-driven-dev 已有主鏈，寫清缺口、目標目錄與分階段出口。P0 只落這份筆記。

## 判斷

- 方向與現有主鏈對齊。倉庫已有帳本單一事實源、證據四態、`blueprint-graph/1`、planner 影響分析、確認門（`METHOD.GOV.GATE.22`）。要補的是**業務領域層**。治理帳本保持一份。
- 現有本體是「收隱式」。`scripts/ontology.py` 把散落的治理枚舉收成可復算視圖（`<Type>.field`、公理、三類漂移）。它**不是**業務 Class / Relation / Rule / Event 的權威模型。`docs/23` 的憲法繼續有效：封閉世界、派生可刪光復算、OWL / RDF 不作唯一事實源（RDF 日後只能當側車導出）。
- 圖系已定，格子未滿。`docs/37` 定了四圖位（目標圖 / 架構地圖 / 證據圖 / 工作圖）、七行（架構 / 模組 / 數據流 / 接口契約 / 行為時序 / 規則決策 / 本體）、四列（目標 / 現狀 / 規劃 / 影響）。接口契約、行為時序、規則規劃態目前如實標缺。後續階段用來填這些格子，缺檔時 fail-closed，不硬湊空圖。
- 雙表示同源。人看圖，AI 讀 JSON。`blueprints/diagrams/` 與 `spatial/` 只派生。模型 digest 必須進入 `rebuild_all` 同代鏈（內容相等，不認 mtime）。脫鏈的圖會重演 `docs/37` 已修過的情況：檢查全綠，打開卻是舊數字。
- 空間界面消費快照。visionOS 與看板 `EMBED` 同類：讀 digest 錨定的投影。寫入只經現有 `scripts/agent_gateway.py` 與人批准 `--apply`。空間層不寫 `domain/`、不寫帳本、不寫 registry。

```mermaid
flowchart LR
  domain["domain 与 contracts 手写"]
  ledger["账本与 registry"]
  bp["blueprint 视图派生"]
  spatial["spatial manifest 派生"]
  vision["visionOS 只读"]
  domain --> bp
  ledger --> bp
  bp --> spatial --> vision
```

## 現狀與目標

| 層面 | 現狀（約 2.40.0） | 目標 | 落在哪一段 |
|---|---|---|---|
| 領域 | 無業務實體權威檔；ontology 只投影治理 | `domain/DOMAIN_MODEL.json`（`domain-model/1`） | P1 |
| 架構 | `blueprint/` 從源碼與 registry 推導 system / module / capability / component | 加上領域節點、`realizes` 邊、C4 切片 | P2 |
| 行為 | history 多為 change / genesis；行為行標缺 | 狀態機與關鍵序列入 `behavior/` | P3 |
| 實現契約 | 能力碼對到 impl / tests；接口行標缺 | `contracts/` 入庫並可生成契約行 | P3 |
| 雙表示 | HTML 圖 + `BLUEPRINT_GRAPH.json`；同代判據在 `docs/37` | 視圖 JSON + 生成圖，手改即漂移 | P2 |
| AI 迭代 | planner、ledger_control、julia `ledger-bridge` 只讀帳本 | 按四圖位打包領域與藍圖上下文 | P6 |
| 空間 | 本地 D3 二維看板 | `spatial-scene/1` → 桌面預覽 → visionOS 只讀 | P5 |

繼承、不推翻：單一寫入紀律、派生物同代、證據四態、`scripts/file_layout.py` 的分層所有權。新路徑是增層，不是第二套治理哲學。

`blueprint/graph.py` 現有節點類型為 `component | module | capability | system`，邊為 `contains | depends`。領域節點與 `realizes` 是 P2 的 schema 擴展，本筆記不改該檔。

## 目標目錄

本輪不建立下列目錄，只登記意圖。

### CapabilityForge 旁（日後）

- `spatial-bridge/`：`spatial-scene/1`、從藍圖導出、桌面預覽。visionOS 工程與 Python 治理鏈分開，節點 id 與 blueprint 對齊。
- `ontology-extensions/`：`domain-model/1`、`behavior-model/1` 的 schema 與校驗器。成熟後可併回 `ledger-driven-dev`。

### 被治理專案（在 `docs/15` 七層上增路徑）

事實源（人寫或經確認門 / 網關寫入）：

- `domain/DOMAIN_MODEL.json`：實體、屬性、關係、約束、規則、事件
- `behavior/`：場景與狀態機
- `contracts/`：接口與錯誤契約

派生（禁止手改，納入同代重算）：

- `blueprints/views/`：C4 與七行切片
- `blueprints/diagrams/`：Mermaid / PlantUML / SVG
- `spatial/scene.manifest.json`：空間場景

帳本只**引用**上述路徑（決策條目的 `evidence`）。不另建 `DOMAIN_LEDGER.json`。不把領域正文寫進 `entries` 散文。`registry.json` 繼續描述工程能力；領域模型描述業務世界。兩者用 `realizes` 相連，不互相取代。

`docs/plans/*_ROADMAP.md` 的 HINT 約定見 `docs/STANDARD.md`。本檔檔名 `ODSD_SPATIAL_ROADMAP.md` 尚未寫入任何能力的 `hints`，生成器不會把它當成 L1 契約。這是有意的：它還不是已交付能力。

## 實施路線

每段有出口。上一段出口未滿足，不打開下一段的寫入面。

### P0 · 筆記入庫（本輪）

寫本檔。出口：檔案在 `docs/plans/`，文首標明非派生、非事實源、非能力點。不改帳本、生成器、`file_layout.py`、`blueprint/graph.py`、`ontology.py`。

### P1 · 領域事實源

定義 `domain-model/1`：實體、屬性、關係、約束、規則、事件。只讀校驗。`file_layout.py` 把 `domain/` 登記為 on-demand 事實源。

出口：`examples/demo-shop` 有一份迷你領域模型且校驗通過。此階段不寫入能力等級、不改 `registry` 數據形狀。若日後要改 registry 形狀，沿 `docs/23` 走需人批准的遷移，不在 P1 夾帶。實作時遵守已拍板第 4 條：擋住這份領域模型落地的舊校驗或相容分支先刪除，只留一條路徑。

P1 已落地：`scripts/domain_check.py`、`examples/demo-shop/domain/DOMAIN_MODEL.json`，`file_layout.py` 把 `domain/` 登記為 on-demand 事實源。`docs/15` 裡「路徑共 37 條」「registry 是唯一手寫清單」兩句已改掉，避免和領域事實源互相打架。

### P2 · 藍圖接領域

`blueprint/graph.py` 增加領域節點與 `realizes` 邊。C4 切片（context / container / component）寫入 `blueprints/views/`，並接入 `rebuild_all` 的同代階段（與 `docs/37` 的圖系階段同一紀律：digest 出現在對應產物中，不等則重生成）。

出口：架構行能從領域模型切出；手改視圖被判漂移。

P2 已落地：有 `domain/DOMAIN_MODEL.json` 時，圖增加 `domain` 節點與 `realizes` 邊；`blueprint.cli views` 寫出 `blueprints/views/` 的 context、container、component。`rebuild_all` 的 S8 在領域模型存在時跑 `views --check`，沒有領域模型的倉庫不跑這一步。demo-shop 的視圖已生成。

### P3 · 補標缺三行

`contracts/` 與 `behavior/`（狀態機、關鍵序列）生成接口行與行為行。規則決策的規劃態仍以帳本 `entries.status` 為準，缺規劃態就標缺。

出口：缺檔 fail-closed，不推斷、不美化。

P3 已落地：`contracts/` 與 `behavior/` 是事實源。`blueprint.cli rows` 只在兩目錄都有合法 JSON 時寫 `blueprints/rows/interface.json` 與 `behavior.json`。事件和實體必須已在領域模型裡聲明。規則決策行只看帳本 `entries.status` 是否為 `proposed` 或 `decided`；demo-shop 沒有這兩種狀態，所以不寫 `rules.json`，檢查結果標 `missing`。方法倉根目錄沒有這兩份事實源，圖系總覽仍把這三行標缺。

### P4 · 合成本體

`ontology.py build` 讀取領域模型，產出校驗視圖，仍是 `f(權威源)`。治理投影與領域模型衝突要能命名。預設只做派生對賬，不自動改帳本。把合成 digest 寫進帳本第七軸，須另開決策；P4 預設不做這次寫入。

出口：衝突可命名；校驗過程不寫 `DECISION_LEDGER.json`。

P4 已落地：`ontology.py` 的 `domain_projection` 只讀 `domain/DOMAIN_MODEL.json`。沒有這份檔時，方法倉的本體投影與 digest 保持原樣。有檔時對賬兩類硬衝突：領域實體與治理實體類型同名（`entity_type_collision`）、`realized_by` 對不上 registry 能力域（`unknown_realized_by`）。registry 裡還沒有領域實體承接的能力域記成 `unrealized_capability_domain`，只命名、不把檢查打紅。結果不寫入帳本第七軸。P2 改過 `blueprint/graph.py` 之後，派生投影 `verification/generated/ONTOLOGY.json` 與 `ONTOLOGY.md` 已按權威源重算；帳本裡既有的 `ontology_digest` 沒有跟著改。

### P5 · 空間通路

先定 `spatial-scene/1`，節點 id 對齊 blueprint。`spatial-bridge` 導出 manifest，並提供瀏覽器預覽（依賴、證據態可見）。visionOS 只讀 App 排在預覽穩定之後。

出口：demo-shop 場景可在桌面預覽中看到依賴與證據態。App 不寫任何 JSON。只讀要維持幾個發布週期，見「已拍板」第 2 條，預覽穩定且出現第一個寫入需求時再定。

建議的空間能力階梯（寫進 App 排期，不在 P5 一次做完）：

1. 桌面預覽：同一 manifest。
2. visionOS 只讀：節點、邊、顏色表示等級或證據態。
3. 凝視與展開：子圖、歷史、決策，仍只讀。
4. 可操作：產生網關請求（任務卡、跑測試），由人批准。
5. 標註回流：觀察寫入既有 `feedback/observations.jsonl` 通道，不新造事實源。

### P6 · 執行層

`julia-dev-squad` 增加只讀上下文技能：按四圖位打包路徑給 Agent。改 `domain/` 或 `contracts/` 之前走確認門（`intent_confirm` / GATE.22）。技能不帶 `--apply`，與現有 `ledger-bridge` 同一邊界。

出口：技能只組上下文與批准包，不寫帳本、不寫領域檔。

版本節奏：P1–P2 適合 ledger 小版本。改 registry 形狀則走大版本與人批准遷移。

## 尚未打開

P0 的限制已結束。P1 只打開 `domain/` 與 `file_layout.py`。下面仍然不做：

- 不建 `spatial-bridge/`、`ontology-extensions/`、`spatial/`
- 不把領域對賬摘要寫進帳本第七軸
- 不把 OWL / RDF 當主存
- 不把本筆記登記進 `governance/registry.json`
- 不把領域模型寫進帳本能力等級

## 已拍板

2026-12-10 人點頭。以下四條約束 P1 以後的實作。改判時在本節追加一條並標明取代哪一條，保留舊句，方便對照。

1. **領域模型落在各專案 `domain/`。** P1 只服務當下這一個被治理專案。第二個專案要複用同一批實體、否則就要複製貼上時，再抽到 `ontology-extensions` 並釘版本。
2. **空間層只消費快照。** 任何寫入走 `agent_gateway` 與人批准。只讀要維持幾個發布週期，等到桌面預覽能穩定查看依賴與證據態、且出現第一個寫入需求時再定。
3. **帳本只引用路徑。** 領域變更寫進既有決策條目的 `evidence`。不建 `DOMAIN_LEDGER.json`。
4. **擋住後續開發的程式與校驗直接移除。** 領域模型、藍圖、空間通路只留一條路徑。既有校驗、相容分支、雙寫或適配層若使下一階段無法落地，先刪掉。出現具體回歸時，再加回能對上該回歸的最小判據。不為已放棄的呼叫方式保留舊入口。

這四條先記在本筆記。P1 產出真實的 `domain/` 檔案之前，不寫入 `DECISION_LEDGER.json`。`ledger_decide.py` 只接受 `next_queue` 裡的能力碼；發版通道會把尚未落地的裁決標成 `done`；手改帳本還要同步看板 EMBED。在領域檔出現前先占一個 `D-NNN`，本身就是要避開的包袱。有檔案可當 `evidence` 時再入帳。

## 關聯

- `docs/15-文件架构.md`：被治理專案的目錄所有權；本路線只增路徑。
- `docs/23-本体投影.md`：治理本體的五條憲法；領域層不得變成第二事實源。
- `docs/37-派生物同代与图系判据.md`：四圖位、七行、四列與同代判據。
- `docs/STANDARD.md`：規劃文檔命名；本檔尚未綁定能力 hints。
- `blueprint/graph.py`：現行 `blueprint-graph/1`。
- `planner/plan.py`：人話到清單，影響分析已消費藍圖。
- `scripts/agent_gateway.py`：日後空間操作的唯一寫入口。
