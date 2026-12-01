# 程序開發流程第一性原理重構設計（ledger + Julia 雙倉）

> 設計者：Archie（架構師）｜產出時間：2026-11-27｜操作人模式：標準模式
> 本文即完整設計文件，非摘要。所有決策附依據（檔案:行號或實測數據）。

---

## 0. 基本事實表（設計依據；無來源者不進設計）

| # | 事實 | 來源 |
|---|---|---|
| F1 | 一次改名任務耗時剖面：架構 9m40s、帳本預檢 3m52s、**實作 6m41s**、首位工程師卡死 62m26s、**驗證等待約 2 小時**（629 測試 × 40 次啟動，4–9 分/次）、收尾 1m58s | 主理人 Julia 實測剖面（交辦單） |
| F2 | 交付後補 3 個 commit（`f45d515` `--fast` 快門禁、`ff7a17f` 24→31 失步、`d9b3034` 看板缺失 vs 不存在假綠）**全部是驗證層缺陷，非產品缺陷** | `git log ledger-driven-dev`；`docs/footprints/footprint-20261126-board-rename.md:65-99` |
| F3 | `lessons.candidates` **17 條全部** `stagnation`／`open`／共用 `source_events [33,34,35]`；`lessons.items` **0 條**（兩倉皆然：julia 倉 30 條同型） | 實測 `governance/DECISION_LEDGER.json`；產生規則 `templates/build_capability_model.py:1160-1170`（規則 2 停滯） |
| F4 | 17 能力點中 16 個恆為 L3/0.6、1 個 L0/0.0 → 17 條候選是**同一原因（缺 L4 測試記錄）的 17 份複製** | 實測 `capability_model` |
| F5 | 任務卡 `lessons` 欄位**已被生成**（`templates/build_capability_model.py:1367-1373`），但 `goal_loop.py:214` 只取 `code`/`action`、`:228` 只傳 `task.get('action')`；`goal_loop.py`／`expert_run.py`／`agent_gateway.py` 全文**零命中** `lessons` | 源碼實測（`grep -c lessons` → 0/0/0） |
| F6 | 「驗證分層（中途只跑快檢、全量只在凍結後跑一次）」紀律**只存在於** `skills/ledger-bridge/SKILL.md:31`；`agents/julia-dev-team-lead.md` 的 Phase 3／Phase 4 **完全沒有**（grep 零命中）——而 Mark 與 Vera 讀的是 team-lead，不是 ledger-bridge | 源碼實測 |
| F7 | 門禁期望值散在程式裡當字串，故漂移過 24→31；`acceptance.py:68` `SCAN_GLOBS` 原本不涵蓋 CONTRIBUTING.md | `scripts/acceptance.py:68,133,137`；footprint:77,95 |
| F8 | 方法資產摘要涵蓋 `experts/*/EXPERT.md`／`skills/*/SKILL.md`／`scripts/*.py`／`templates/*`／`docs/[0-9][0-9]-*.md`／`docs/STANDARD.md` | `scripts/method_assets.py:44-51` |
| F9 | julia 倉 `.workbuddy/` 裝的是 ledger 的 9 experts ＋ 24 skills 唯讀副本（M7 產物），digest `635f9b6…` | `governance/ASSET_MANIFEST.json` 實測 |
| F10 | julia 已有「契約化」範式：`src/contracts/` 一能力點一模組，生成器 `scripts/gen_doc_contracts.py` 派生，測試真讀文檔斷言錨點 | `scripts/gen_doc_contracts.py`、`src/contracts/doc_decisiongates_04.py` |
| F11 | julia 已有「規範→測試」範式：`tests/test_role_executable.py` 解析 `agents/julia-dev-team-lead.md`，對 Workflow V 機械角色斷言「必須有真可執行工具」，並以 `JULIA_LEDGER_ROOT` 跨倉取用 | `tests/test_role_executable.py:16-17,55-68` |
| F12 | `intent_restate.py` `SCHEMA = "intent-restate/0"`（:35）、`:88` 以 `intent.get("schema") != SCHEMA` 直接 reject、`:170-177` verdict 只看 `checks` 的 status | 源碼實測 |

---

## 1. 第一性原理拆解：「開發一個功能」的本質是什麼

**終態定義**：交付一個新行為，且存在**機器可判**的證據證明它成立、也證明它沒破壞別的。

從終態反推，每一步都必須產出一個**後面步驟無法自己推導**的東西，否則該步可被刪：

| # | 本質步驟 | 不可替代的產出 | 刪掉會怎樣 | 對應現有 Phase |
|---|---|---|---|---|
| **S1 錨定** | 目標 + 完成判據 + **證據形態**（用哪道門驗） | 可判定的 done 定義 | 「完成」變主觀；後面所有驗證無錨 | Phase 0 ＋ Phase 1 ＋ Phase 4 的「宣告」部分 |
| **S2 劃界** | 變更影響面（碰哪些檔案／契約／介面） | 影響面清單 | 越界不可見；實作才發現要改 81 處 | Phase 2 |
| **S3 授權** | 誰寫、寫到哪、是否需人批准 | 寫入資格 | 並行寫破壞一致性；不可逆動作無人把關 | Phase 0.5 ＋ agent_gateway |
| **S4 實施** | 程式碼／設定／文件 | diff | 沒有產品 | Phase 3 |
| **S5 證成** | 證據（功能對 ＋ 未破別的） | 測試／門禁報告 | 沒做過與做好無法區分 | Phase 4 |
| **S6 落賬** | 決策、等級、證據綁定、**經驗回灌** | ledger 記錄 | 下次重做；踩坑不入庫 | Phase 5 ＋ ledger 寫入 |

**本質步驟＝6 條。** 與現有 8 個 Phase 相比：**S1 吸收了 Phase 0＋1＋「驗證宣告」；S2 吸收 Phase 2 但必須拆成「機械列舉」與「設計決策」兩種形式；S6 吸收 Phase 5 ＋ 帳本寫入。**

### 1.1 本質步驟帶出的三個關鍵推論

**推論 A —「證據形態」必須在 S1 宣告，不能在 S5 臨時決定。**
F2 的三個交付後 commit 全是驗證層缺陷：看板缺失 vs 不存在假綠（期望值定義錯）、24→31 失步（期望值散落）、`--fast` 快門禁（層級定義缺）。三者共同成因：**驗證的期望值沒有在實作前被寫下來並綁定到單一宣告點**，所以實作完才發現門禁在驗一件沒被宣告的事。→ S1 必須宣告「用哪道門驗、門的期望值來自哪裡」。

**推論 B —「S2 劃界」有兩種形式，機械的那種永遠做，設計的那種條件做。**
改名任務的 81 處路徑硬編碼是**實作時**才發現的（commit `6cd75d6`「converge board path hardcodes」），不在架構輪的產出裡。→ 架構輪在**猜**邊界，實作才**列舉**邊界。順序錯了。→ S2 必須先機械列舉（grep 引用面），再談設計。

**推論 C —「驗證」是單一阻塞資源，分層是流程設計問題，不是門禁問題。**
F1 的 2 小時 = 40 次全量啟動（629 測試 × 4–9 分）。而 `--fast` 快檢 **47.8s**（footprint:90）。F6 證實這條紀律**存在但放錯位置**——只在 `skills/ledger-bridge/SKILL.md:31`，而 Mark/Vera 讀的是 `agents/julia-dev-team-lead.md`。→ 這是本設計最便宜、最高槓桿的一處修補。

---

## 2. 現有 7 Phase 三分類（附可判定判據）

| 現有 Phase | 分類 | 可機械判定的判據 | 處置 |
|---|---|---|---|
| **Phase 0** 任務類型辨析 | **① 承重，但形式過時** | 永遠需要（決定路由）。但「任務類型 → Workflow」22 列對照表（`agents/julia-dev-team-lead.md:41-65`）的前提是「有 22 種骨架可選」——前提消失即成冗餘 | **保留概念、刪 22 列對照表**，改由觸發器輸出「骨架 ＋ 3 旗標」 |
| **Phase 0.5** 帳本對接門 | **② 條件性承重** | 目標專案存在 `governance/DECISION_LEDGER.json` 且 `verify_ledger --strict` 無 fail（＝觸發器 T1） | T1 命中才啟動；未命中跳過並記錄理由（既有 `:106` 已允許，補上機器判據） |
| **Phase 1** 需求定義 | **① 承重，併入 S1** | 永遠需要 S1 的一部分；但「八階段需求探索」（Workflow L）僅 L 觸發 | 併入 S1；L 的逐階段硬暫停降為附加模組 A1 |
| **Phase 2** 架構設計 | **③ 多數情況是儀式** | 觸發器 **T2**（見 §3.2）：T2-a ∨ T2-b ∨ T2-c 任一成立 | **條件化**：命中 → 重形式（獨立架構輪）；未命中 → **≤5 行影響分析註，不派獨立輪** |
| **Phase 3** 程式實作 | **① 承重** | 永遠 | 保留；加兩條：① 完成判據與判讀方式（既有 `:163` 已有，保留）② **開工前必讀本任務 confirmed 經驗**（新增，見 §6） |
| **Phase 4** 品質驗證 | **① 承重，但必須改形式** | 永遠；且**中途只跑快檢、凍結後全量跑一次**（F1＋F6） | **升格為主流程明文**（現只在 ledger-bridge），拆成 S5a 證據契約／S5b 快檢／S5c 全量一次 |
| **Phase 5** 最終報告 | **① 承重（薄）** | 永遠；Vera FAIL → 回 Phase 3，最多兩輪 | 保留；S6 落賬部分僅 T1 命中時走帳本 |
| **Phase 6** 交付敘事 | **② 條件性** | 使用者要「可放映材料」 | 降為附加模組 A11（掛 S6 後） |
| **Phase 7** 發布上線 | **② 條件性 ＋ 不可逆** | 觸發器 **T3** 或使用者要求合併／上線 | 降為附加模組 A12；前置 A9 系統級清單 |

**分類比例**：① 5 個（承重）、② 3 個（條件性）、③ 1 個（儀式）——但那 1 個（Phase 2）恰恰是實測中最貴的一段（9m40s／超出實作 6m41s），所以它是**最高槓桿的刪減點**。

---

## 3. 三層新流程結構

### 3.1 第 1 層：骨架（6 步恆序，不可跳、不可換序）

```
S1 錨定 → S2 劃界 → S3 授權 → S4 實施 → S5 證成 → S6 落賬
```

### 3.2 第 2 層：三個觸發器（機械可判定，決定每步走重形式還是輕形式）

| 觸發器 | 判準（全部可機械判定） | 資料來源 | 命中 | 未命中 |
|---|---|---|---|---|
| **T1 治理面** | 目標專案存在 `governance/DECISION_LEDGER.json` **且** `verify_ledger --strict` 無 fail | 目標倉檔案系統 ＋ 帳本 | S2/S3/S6 走重形式（帳本對接門、網關授權、落賬） | S2 輕形式（只留 5 行影響註）、S3 併入 S1「誰寫」一句、S6 併入 S5 報告尾段 |
| **T2 契約邊界面** | **T2-a ∨ T2-b ∨ T2-c**（見下） | `intent.json` ＋ 契約檔集合 ＋ glob 展開 | S2 **重形式**：獨立架構輪 | S2 **輕形式**：≤5 行影響分析註，**不派獨立架構輪** |
| **T3 不可逆面** | 變更涉及部署／發布／刪除資料／對外 API 變更／不可逆 git | `intent.json` 宣告 ＋ 操作人指令 | S3 加不可逆確認門；S5 前置 A9 系統級清單 | 一般 S3／S5 |

**T2 三條判準（對 Ed 提議的評估與修正）**

| 判準 | Ed 原提議 | 我的修正與依據 |
|---|---|---|
| **T2-a 契約面** | `write_scope` 是否觸及契約檔（`registry.json`／`intent.json`／`src/contracts/*`／`governance/*`） | **必須 glob 展開後求交，不能用字串前綴比對。** 理由：改名任務 `write_scope = ["src/**", …]`，字串前綴比對會把 `src/contracts/*` 一律算進去 → 假陽性。修正做法：`contract_files.py` 提供 `expand_scopes(target, scopes)`（語意 scope token 如 `governance_meta`／`lifecycle`／`entries` 映射到其實際寫入的檔案）→ 展開結果 ∩ 契約檔集合 ≠ ∅ 才算命中 |
| **T2-b 介面面** | 是否改變對外介面（CLI 參數／API 端點／賬本欄位 schema／公開函式簽名） | **保留，但必須在 `intent.json` 宣告**（新增欄位 `interface_changes`）。理由：新增介面是「意圖」，diff 事後比對看不出「這是新增介面」還是「順手改了」；宣告在 S1 才來得及影響 S2 |
| **T2-c 結構面** | 是否新增依賴方向或新持久化結構 | **保留，同樣在 `intent.json` 宣告**（`new_dependencies`／`new_structures`） |

**我對 Ed 結論的一項反證（必須寫在案）**
Ed 主張「用昨天任務實測：三條全否 → 那兩輪架構 9m40s 屬儀式」。**以精確判準複核，此結論不成立**：

- 改名任務 `intent.json` 的 `write_scope` 含 `governance_meta` 與 `lifecycle` → 依 T2-a 的語意映射，兩者寫入 `governance/DECISION_LEDGER.json` → 該檔屬契約檔集合 → **T2-a 命中**。
- 且該任務確實改了 `governance_meta.board_filename`（被 `check.sh` 三處、`build_system_board.py`、README、CI 引用）——這是**跨檔案綁定變更**，不是改名這麼簡單。

**但真正的浪費不在架構輪本身，而在兩處順序錯誤**（這比「刪掉 Phase 2」精準得多）：
1. **架構輪在猜邊界**（81 處硬編碼是實作時才由 `6cd75d6` 發現）→ 修法：**S2 先機械列舉，再談設計**（新增 S2-e 形式）。
2. **驗證期望值未先行宣告**（F2 三個交付後 commit）→ 修法：**S5a 證據契約先行**。

**故本設計不刪 Phase 2，而是把它「條件化 ＋ 前置機械列舉 ＋ 後置證據契約」。** 實作 6m41s vs 架構 9m40s 的比例本身不是問題——問題在 62m26s 的工程師死鎖與 2 小時的串行等待（見 §3.2 的 T1/F6 與 §8）。

### 3.3 第 3 層：附加模組（13 個，取代「22 種 Workflow」）

每個附加模組宣告：**掛載點 / 前置條件（可機械判定）/ 增加的產出 / 增加的硬紀律**。

| 編號 | 附加模組 | 掛載 | 前置條件 | 增加產出 |
|---|---|---|---|---|
| A1 | 需求探索八階段 | S1 | Workflow L 觸發 | 逐階段人確認紀錄 |
| A2 | 逆向基線 | S1 前 | 存量接手 | B0–B9 全量基線 |
| A3 | 意圖／契約聲明 | S1 | T1 命中 | `intent.json` ＋ 復述門結論 |
| A4 | 設計競技 arena | S2 | S2 重形式且決策有爭議 | 2–3 候選 ＋ 跨模型評審 |
| A5 | 本體建模七模型 | S2 | 中大型業務系統 | 七模型 YAML |
| A6 | 可視化建模 | S2 產出 | 需交付級架構圖 | SBR／MBSE／KSB 圖 |
| A7 | 評估雙基線 | S5 | Workflow K | 效果 ＋ 成本對比 |
| A8 | 深度差異審查 | S5 前 | 大改 PR／上線前 | 雙軸 findings |
| A9 | 系統級安全清單 | S5 前 | T3 命中 | 六項清單（Vera 執行） |
| A10 | OKF 知識層 | S6 | Workflow P | knowledge bundle |
| A11 | 交付敘事 deck | S6 後 | Vera PASS | 單檔 HTML deck |
| A12 | 發布落地 | S6 後 | T3 ＋ Vera PASS | 落地報告 |
| A13 | 內部體檢 | 全域 | 版本節點／使用者要求 | 體檢報告 |

### 3.4 流程示意

```mermaid
flowchart TD
    S0["起手：收到需求"] --> T1{"T1 治理面？<br/>有 DECISION_LEDGER<br/>且 verify_ledger --strict 無 fail"}
    T1 -->|是| G["S1 錨定<br/>目標＋驗收＋<b>證據形態</b><br/>＋ A3 意圖契約"]
    T1 -->|否| G2["S1 錨定<br/>（治理欄位留白）"]
    G --> T2{"T2 契約邊界面？<br/>T2-a ∨ T2-b ∨ T2-c"}
    G2 --> T2
    T2 -->|是| H1["S2 劃界（重）<br/>S2-e 機械列舉引用面<br/>→ S2-d 獨立架構輪"]
    T2 -->|否| H2["S2 劃界（輕）<br/>S2-e 機械列舉<br/>＋ ≤5 行影響分析註<br/>（不派獨立輪）"]
    H1 --> S3
    H2 --> S3
    S3{"S3 授權"} -->|T3 命中| S3b["不可逆確認門<br/>＋ agent_gateway"]
    S3 -->|T3 未命中| S3c["一般授權"]
    S3b --> S4
    S3c --> S4
    S4["S4 實施<br/>（開工前讀 confirmed 經驗）"] --> S5a
    S5a["S5a 證據契約先行<br/>宣告：哪道門驗什麼<br/>期望值來自哪個宣告點"] --> S5b
    S5b["S5b 快檢（--fast ≈45s）<br/>凍結前唯一跑的門"] --> S5c
    S5c["S5c 全量一次（≈445s）<br/>代碼凍結後"] -->|FAIL| S4
    S5c -->|PASS| S6
    S6["S6 落賬<br/>帳本寫入(T1)／交付報告"] --> AX["A1–A13 附加模組<br/>（按前置條件啟用）"]
```

```mermaid
flowchart LR
    subgraph NOW["現在（記憶閉環斷在兩頭）"]
        L1["lessons.candidates<br/>17 條全 stagnation/open"] --> L2["lessons.items<br/>0 條"]
        L2 -.->|"無 confirmed<br/>→ 無任務卡經驗"| L3["next_queue 任務卡<br/>lessons: []"]
        L3 -->|"goal_loop.py:214 丟棄"| L4["expert_run.run<br/>prompt 無經驗"]
        L4 --> L5["agent 開工<br/>永遠讀不到前人踩過的坑"]
    end
    subgraph NEW["修好後（本設計）"]
        N1["候選同源合併<br/>17 → 1＋可執行下一步"] --> N2["confirmed 條目"]
        N2 --> N3["任務卡 lessons 非空"]
        N3 -->|"goal_loop.py:214 保留"| N4["expert_run context 通道<br/>（不汙染意圖字串）"]
        N4 --> N5["派工指令含「前人踩過的坑」段"]
        N5 --> N6["Mark 開工前必讀並聲明是否套用"]
    end
```

---

## 4. 與 Phase／Workflow A–V 的映射與處置

### 4.1 Workflow 收斂：22 → 3 骨架 ＋ 13 附加模組

**新增判準（寫入規範）**：**必須證明「某條現有 Workflow 的硬紀律無法用參數表達」才准新增 Workflow。** 骨架相同即合併。

| Workflow | 收斂到骨架 | 參數（前置／目的／額外產出／額外紀律） | 附加模組 |
|---|---|---|---|
| A 完整交付 | K1 交付 | 前置＝全新開發 | — |
| B 需求梳理 | K2 回應 | 產出＝PRD；不進 S4／S5 | — |
| C 程式碼健檢 | K2 回應 | S4 為主；S5＝複驗 | — |
| D 功能增強 | K1 交付 | — | — |
| E 缺陷修復 | K1 交付（S1 輕） | S2 目的＝根因分析 | — |
| F 重構優化 | K1 交付（S1 輕） | S2 目的＝現況評估 | — |
| G 安全品質審查 | K2 回應 | S4＝檢查表；S2＝風險評估 | A8（可選） |
| H 測試補齊 | K1 交付（S2/S3 輕） | S4 為主 | — |
| I 遷移升級 | K1 交付（S1 輕） | S2 目的＝相容性分析 | — |
| J 第三方整合 | K1 交付 | S2 目的＝契約設計＋失敗降級 | — |
| K 數據／AI | K1 交付 | S3 前須固化 golden set／版本／閾值／成本 | A7 |
| L 本體驅動 | K1 交付 | S1＝八階段人確認 | A1 ＋ A5 |
| M 源碼逆向 | K3 迴圈 | S4／S5 迴圈＝B0–B9 全量 | A2 |
| N 交付簡報 | K2 回應 | 產出＝deck | A11 |
| O 可視化建模 | K2 回應 | 產出＝模型圖 | A6 |
| P OKF 知識 | K2 回應 | S6＝knowledge bundle | A10 |
| Q pstack 嚴謹工程 | K3 迴圈 | 取捨標準＝pstack | A4（可選） |
| R 發布接手 | K2 回應 | S6＝落地 | A12 |
| S 結構化編排 | K3 迴圈 | planner／worker／verifier 三分離 | — |
| T 深度審查 | K2 回應 | S4＝雙軸平行 | A8 |
| U 帳本對接 | K1 交付 | T1 命中 | A3 |
| V 內部體檢 | 獨立（非骨架） | 全域 | A13 |

**三骨架定義**
- **K1 交付**：S1→S2→S3→S4→S5→S6 全序一次。
- **K2 回應**：S1→S4→S5→S6；S2／S3 以輕形式併入 S1。
- **K3 迴圈**：S1→[S4→S5→裁決]×N→S6；planner 與 verifier 分離。

**刪除清單（明確要刪的，不是要加的）**
1. 刪 `agents/julia-dev-team-lead.md:41-65` 的 22 列「任務類型→Workflow」對照表 → 換成「3 骨架 ＋ 3 觸發器」表。
2. 刪「Phase 2 預設派獨立架構輪」的隱含預設 → 改為 T2 條件觸發，預設走輕形式。
3. 刪「Workflow B～V 各自為一種骨架」的心智模型 → 改為「骨架 ＋ 參數 ＋ 附加模組」。
4. 刪 `templates/build_capability_model.py` 規則 2「一能力點一候選」的同源複製（17 條）→ 改為同源合併。
5. 刪 `templates/build_capability_model.py` 規則 3 的當前觸發來源（`entries[].supersedes` 恆 null，15 條 entries 零命中）→ 改為真正可觸發的來源。

### 4.2 Phase 映射

| 現有 Phase | 新骨架 | 處置 |
|---|---|---|
| Phase 0 | S1 前段 | 概念保留，22 列表刪除 |
| Phase 0.5 | S3 前段 ＋ A3 | T1 命中才啟動 |
| Phase 1 | S1 | 併入；L 的八階段→A1 |
| Phase 2 | S2 | **條件化 ＋ 拆兩形式（S2-e 機械列舉 / S2-d 設計決策）** |
| Phase 3 | S4 | 保留 ＋ 新增「讀 confirmed 經驗」 |
| Phase 4 | S5 | **升格 ＋ 拆三段（S5a 契約 / S5b 快檢 / S5c 全量一次）** |
| Phase 5 | S6 | 保留（薄） |
| Phase 6 | A11 | 附加模組 |
| Phase 7 | A12 ＋ A9 | 附加模組 |

---

## 5. ledger 側改動落點清單（10 處）

> 影響：**全部改動都會改動方法資產摘要**（`scripts/*.py`、`templates/*`、`skills/*` 皆在 `method_assets.py:44-51` 的 ASSET_GROUPS 內）→ **M5-method-assets ＋ M7-asset-install 需在所有下游專案重新批准**（F8）。這是本設計唯一的重成本，必須一次提交、一次批准。

| # | 檔案 | 改動 | 依據／行號 |
|---|---|---|---|
| **L-1** | `scripts/intent_restate.py` | ① `:35` `SCHEMA = "intent-restate/1"` ＋ 新增 `SCHEMA_LEGACY = "intent-restate/0"` ＋ `SUPPORTED_SCHEMAS`；② `:88` 改為 `if intent.get("schema") not in SUPPORTED_SCHEMAS:`（**接受 `/0`**）；③ 新增 check `architecture_declared`（**只允許 `pass`／`reject` 型別錯誤，不得回 `need_clarification`**——否則 verdict 會變，破壞既有 `intent.json` 的相容性）；④ `validate()` 輸出新增頂層 `architecture` 區塊（**不納入 `checks`、不影響 verdict**）；⑤ `main()` 加 `--target` 已有，補 T2-a 的 scope 展開呼叫 | F12；:35／:88／:170-188 |
| **L-2** | `scripts/contract_files.py`（**新增**） | 契約檔集合唯一宣告點 ＋ `expand_scopes(target, scopes)`（glob 展開；語意 token `entries`／`lessons.items`／`governance_meta`／`lifecycle`／`docs.registry`／`docs.obligations` → 映射到實際寫入檔案）＋ `touches_contract(target, scopes) -> list[str]` ＋ `CONTRACT_GLOBS`（`governance/registry.json`、`governance/DECISION_LEDGER.json`、`governance/ASSET_MANIFEST.json`、`intent.json`、`src/contracts/*`、`templates/*`、`experts/*/EXPERT.md`、`skills/*/SKILL.md`） | T2-a 需精確化；F7 病根（期望值散落） |
| **L-3** | `scripts/goal_loop.py` | ① `:214` 改為 `rec["task"] = {"code":…, "action":…, "lessons": _lesson_refs(task)}`；② 新增 `_lesson_refs(task)` helper（只取 `id/title/insight/action`）；③ `:228` 改為 `expert_run.run(target, f"{task.get('action','')}：{base_intent}", context={"task_code":…, "lessons": _lesson_refs(task)})`。**經驗不得拼進意圖字串** | F5；`route_expert.classify_intent` 對整串計分，`INTENT_PATTERNS["lesson"]`（經驗/复盘/踩坑/沉淀）會抬高 lesson 分數、可能翻轉 primary expert（`route_expert.py:280-310,461-462,497-529`） |
| **L-4** | `scripts/expert_run.py` | ① `run()` 簽名加 `context: dict \| None = None`（**加在最後、有預設值 → 向後相容**）；② 輸出新增頂層 `"task_context": {"task_code", "lessons", "note"}`；③ `main()` 加 `--context-file`（唯讀透傳）；④ `out["intent"]` **維持不變** → 路由不受影響 | F5＋路由汙染風險 |
| **L-5** | `templates/build_capability_model.py` | ① `build_lesson_candidates`（:1124-1181）規則 2：**同源合併**——以 `source_events`＋根因為鍵聚合成單一候選（17→1），保留 `affected_capabilities` 清單；② 規則 3（:1172-1178）：`entries[].supersedes` 恆 null → 改觸發來源為「決策狀態變化」而非「取代鏈」；③ 候選必附 `next_action`（可執行下一步），否則不產出 | F3／F4（17 條同源複製、規則 3 結構性死亡） |
| **L-6** | `templates/verify_ledger.py` | 新增 2 條不變量（**三態化，語意對齊 C6 的「未提供→na／指定但不存在→fail」**）：① `lesson_candidates_distinct`：同源候選（相同 `source_events` ＋ 相同 `kind`）不得超過 1 條；② `lesson_actionable`：每條候選必含 `next_action`。**不變量總數 31 → 33，必須同步所有宣稱「31 條」的檔案**（見 L-10） | F3；不變量數字漂移史（24→31） |
| **L-7** | `tests/core/test_lesson_handoff.py`（**新增**） | 端到端閉環測試：fixture（1 條 confirmed 經驗 ＋ 1 個能力）→ 跑生成器 → 斷言任務卡 `lessons` 非空 → 跑 `goal_loop.run()` → 斷言 `rounds[0]["task"]["lessons"]` 與 `plan["task_context"]["lessons"]` 皆含該 id → **負向**：抽掉經驗後兩處皆空（證明不是硬編碼） | F5；Ed 找到的「demo 倉跑通過一次」應固化為常駐回歸測試 |
| **L-8** | `tests/MODULES.json` | 登錄 L-7 的模組歸屬（`core` 或新增 `memory` 模組），並同步 `files` 清單 | `tests/MODULES.json` 是測試架構單一事實源 |
| **L-9** | `skills/intent-restate/SKILL.md` | 補 `intent-restate/1` 新欄位（`requires_architecture`／`architecture_reasons`／`interface_changes`／`new_dependencies`／`new_structures`）與 T2 三判準說明；明確標註 `/0` legacy 行為 | L-1 的文件對齊；F7（期望值散落病根） |
| **L-10** | `scripts/acceptance.py` | 門禁期望值改為**由單一宣告點派生**：不變量總數從 `templates/verify_ledger.py` 的 `add("…")` 呼叫點即時計算，不再接受文件中的字面數字；`SCAN_GLOBS` 補 `RELEASE_CHECKLIST.md`、`skills/ledger-guard/SKILL.md`（footprint:77 列出的另兩處失步點） | F7；F2（24→31 失步） |

**ledger 側不做的事（明確排除）**：不新增流程步驟、不新增待查清問題；不動 `templates/verify_ledger.py` 既有 31 條判準的語意；不動 `agent_gateway.py` 的枚舉與 CAS 邏輯。

---

## 6. Julia 側改動落點清單（8 處）

> **落點分清（依據 F8／F9）**：
> - 改 **ledger 倉** 的 `skills/*`／`scripts/*`／`templates/*` → 方法資產摘要變 → **下游專案 M5/M7 重新批准**（影響 julia 倉）。
> - 改 **julia 倉** 的 `skills/*` 或 `agents/*` → **不觸發 M5/M7**（julia 倉不在 `method_assets.py` 的 ASSET_GROUPS 內，那是 ledger 倉的路徑）；觸發的是 julia 倉自己的 **`dist/` 重建 ＋ `src/contracts/` 重新派生 ＋ 版本 +1 ＋ `docs/evolution-log.md` 登記**（`spec_check.json` 的 `generated.paths` = `dist`／`src/contracts`／`tests/test_doc_contracts.py`）。
> - 本設計的 Julia 側改動**全部落在 `agents/*` 與 `scripts/`／`tests/`**，因此 **不觸發 M5/M7**，只需 julia 倉自己的 dist 重建 ＋ 版本 +1 ＋ 進化日誌登記。

| # | 檔案 | 改動 | 依據 |
|---|---|---|---|
| **J-1** | `agents/julia-dev-team-lead.md` | ① **刪** `:41-65` 22 列對照表 → 換成「3 骨架 ＋ T1/T2/T3 觸發器表」；② Phase 2 段（`:153-158`）改為條件化表述：T2 命中才派獨立架構輪，未命中只出 ≤5 行影響分析註；③ **Phase 3／Phase 4 補入「驗證分層」紀律**（中途只跑快檢 `--fast`，全量門禁只在代碼凍結後跑一次；實測全量 445s vs 快檢 ≈45s）——**這條目前只存在於 `skills/ledger-bridge/SKILL.md:31`，Mark／Vera 讀不到**；④ Phase 4 前置 S5a「證據契約先行」；⑤ Phase 3 派工條新增「附上本任務的 confirmed 經驗段」 | F6（最高槓桿）、F2、F1 |
| **J-2** | `agents/ledger-liaison.md` | ① 硬規則新增：「**任務卡的 `lessons` 欄位非空時，必須全數寫進派工指令的『前人踩過的坑』段；空時必須明寫『本任務無已確認經驗』**」——既有 `:107`（回傳格式含 `lessons:`）與 `:133`（只傳相關經驗）**已聲明但無強制**，本條把「聲明」變成「格式必填＋缺項即視為交接不完整」；② 回傳格式「Task cards」段加 `lessons_absent_reason` 欄位（區分「無經驗」與「忘了帶」） | F5；`:107`／`:133` 實測 |
| **J-3** | `agents/engineer.md` | 核心能力新增第 15 條：「**開工前必讀派工指令中的 confirmed 經驗段；產出必附『已套用的經驗 id ＋ 未套用者及原因』**」。工作流程第 1 步加一步「讀經驗並判斷是否適用」。**不新增流程步驟數**——是既有第 1 步的前置條件 | F5；Ed 的消費端缺口 |
| **J-4** | `agents/qa-engineer.md` | 核心能力新增第 15 條：「驗證必須涵蓋**本任務 confirmed 經驗所指向的失效模式**（例：經驗說『看板缺失≠看板不存在』，驗證就必須含『看板不存在』這條負向路徑）；若該負向路徑未被覆蓋，裁 `FAIL` 而非 `PASS`」 | F2（三個交付後缺陷全是這類負向路徑缺失） |
| **J-5** | `scripts/gen_doc_contracts.py` | **契約強度升級（兩級）**：① 語義錨點：新增 `SEMANTIC_ANCHORS` 對映（如 `agents/engineer.md` → `["confirmed", "經驗"]`；`agents/ledger-liaison.md` → `["lessons", "派工"]`；`agents/qa-engineer.md` → `["confirmed"]`），生成器把它們寫進契約模組的 `REQUIRED_SNIPPETS`，契約測試逐條斷言；② **接線契約**：新增 `WIRING` 清單，宣告「哪個 cap 必須由哪個跨倉符號承載」（如 `JULIA.TEAM.ENG.06` → `ledger-driven-dev/scripts/goal_loop.py:_lesson_refs`），生成器把它寫進契約模組 | F10；**關鍵：純文字契約擋不住「文件寫了、程式沒接線」——正是 F5 的失效模式** |
| **J-6** | `tests/test_lesson_wiring.py`（**新增**） | ① 斷言 J-5 的語義錨點在位；② **跨倉接線斷言**：以 `JULIA_LEDGER_ROOT` 讀 ledger 倉（沿用 `tests/test_role_executable.py:16-17` 既有模式），import／解析 `goal_loop._lesson_refs` 與 `expert_run.run` 的 `context` 參數，斷言「存在且簽名正確」；③ 端到端：跑 ledger 側 `tests/core/test_lesson_handoff.py` 的 fixture 流程，斷言經驗真的出現在派工 prompt 字串中；④ **負向**：抽掉經驗 → 斷言 prompt 不含經驗文本 | F5／F11；跨倉相容模式已有先例 |
| **J-7** | `docs/evolution-log.md` ＋ `.codebuddy-plugin/plugin.json` ＋ `README.md` ＋ `docs/README.*` | 進化日誌新增一條（格式沿用 v1.10.18 條目：日期｜版本｜提案來源｜變更摘要｜證據指針｜裁決）；版本 1.10.18 → **1.10.19**（`.codebuddy-plugin/plugin.json` ＋ README 宣告位；`spec_check.json` 的 `version.declarations` 會機械比對） | v1.10.12 起的版本聲明擴張紀律；`spec_check.json` 實測 |
| **J-8** | `dist/`（四平台發行包） | 由 `scripts/build_dist.py` 重建（**派生，禁止手改**）；`src/contracts/*` 與 `tests/test_doc_contracts.py` 由 J-5 生成器重新派生 | `spec_check.json.generated.paths` ＝ `dist`／`src/contracts`／`tests/test_doc_contracts.py`，`generated` 判據逐位元比對 |

### 6.1 經驗如何進入 agent 上下文（完整鏈路，含行號）

```
① 產生   templates/build_capability_model.py:1219  lessons["candidates"] = build_lesson_candidates(...)
② 確認   scripts/ledger_lesson.py:31-50  confirm_lesson() → lessons.items[]（insight ＋ action 必填）
③ 附卡   templates/build_capability_model.py:1367-1373  task["lessons"] = [{id,title,insight,action} ...]
         （依 :1234-1244 lesson_matches 的 scope 匹配：空 scope = 全域）
④ 取卡   scripts/goal_loop.py:214  ★【現在在此丟棄 → 改為保留 lessons】
⑤ 傳遞   scripts/goal_loop.py:228  ★【現在只傳 action → 改為 context={"task_code","lessons"}】
         scripts/expert_run.py:137-140 ★【run() 加 context 參數（預設 None，向後相容）】
⑥ 輸出   scripts/expert_run.py  輸出新增頂層 task_context.lessons
         ★【intent 字串維持不變 → route_expert.classify_intent 不受汙染】
⑦ 交接   agents/ledger-liaison.md:107 回傳格式「lessons:」＋ J-2 新增硬規則（必填或明寫無）
⑧ 派工   agents/julia-dev-team-lead.md Phase 3 派工條（J-1⑤）＋ agents/engineer.md 第 15 條（J-3）
⑨ 驗證   agents/qa-engineer.md 第 15 條（J-4）：經驗指向的失效模式必須被覆蓋
```

**關鍵設計理由（為什麼走獨立 context 通道而不是拼進 intent）**
`route_expert.classify_intent()` 對整個 intent 字串做**子串計分**（`route_expert.py:461-462`），`INTENT_PATTERNS["lesson"]` 的樣板正是「經驗／复盘／踩坑／沉淀／lesson／retrospective」（`route_expert.py:291`）——經驗的 `insight`／`action` 幾乎必然含這些詞。拼進 intent 會把 lesson 分數抬高，在 `decide()` 的並列裁決（`route_expert.py:497-529`）裡可能**翻轉 primary expert**，把實作任務誤路由到經驗專家。故必須獨立通道。

### 6.2 新紀律如何在 `src/contracts/` 範式下被機器驗證

現有契約是 **L1 文本契約**（`src/contracts/doc_*.py`：讀檔 → 斷言標題錨點 ＋ 長度下限）。它**擋不住**「文件寫了紀律、程式沒接線」——而這正是 F5 的失效模式（`ledger-liaison.md:107/:133` 早已寫明要傳經驗，程式卻丟棄）。故需新增兩級：

| 等級 | 斷言什麼 | 範例 | 擋得住什麼 |
|---|---|---|---|
| **L1 文本契約**（既有） | 檔案存在、錨點在位、長度足 | `doc_decisiongates_04.py` | 文件被刪／改名／空殼 |
| **L2 語義契約**（J-5 新增） | 特定語義片段必須在位 | `agents/engineer.md` 必含 `confirmed` ＋ `經驗`；`agents/ledger-liaison.md` 必含 `lessons` ＋ `派工` | 紀律被刪或被改寫成空泛敘述 |
| **L3 接線契約**（J-5＋J-6 新增） | **跨倉程式真的讀得到** | `ledger-driven-dev/scripts/goal_loop.py` 必須存在 `_lesson_refs`；`expert_run.run` 必須接受 `context` 參數；端到端：confirmed 經驗必須出現在派工 prompt 字串中 | **文件寫了、程式沒接線**（F5 的真正病根） |

L3 的跨倉取用沿用既有先例：`tests/test_role_executable.py:16-17` 已用 `JULIA_LEDGER_ROOT` 從兄弟倉取檔，不新增第二套機制。

### 6.3 機器驗證如何防止「只寫在文件裡」

| 新紀律 | 對應機械斷言 |
|---|---|
| 派工必帶經驗段 | J-6 端到端：confirmed 經驗出現在 prompt 字串；負向：抽掉則不出現 |
| Mark 開工前讀經驗 | J-5 L2 語義契約：`agents/engineer.md` 必含 `confirmed` ＋ `經驗` |
| Luca 交接不漏經驗 | J-5 L2 語義契約：`agents/ledger-liaison.md` 必含 `lessons` ＋ `派工` |
| Vera 覆蓋經驗指向的失效模式 | J-5 L2 語義契約：`agents/qa-engineer.md` 必含 `confirmed` |
| ledger 側確實產生經驗 | L-7 端到端閉環測試（生成器 → 任務卡 → goal_loop → expert_run） |

---

## 7. 兩倉邊界與接口

### 7.1 邊界（沿用已拍板原則，不新造）

`julia-dev-squad/README.md:311-313`（v1.10.12 拍板）：**「真相與規則」歸 ledger，「人與流程」歸 julia**；兩邊不得互相複製實現，接口只交換四類結構化物件。

本設計的落點對照：

| 能力 | 歸屬 | 落點 |
|---|---|---|
| 經驗的**產生／確認／存儲／分發**（資料面） | **ledger** | L-5（候選生成）、L-6（不變量）、L-3／L-4（分發通道） |
| 經驗的**消費**（提示面）與對應紀律 | **Julia** | J-2／J-3／J-4 |
| 「是否需要獨立架構輪」的**判定規則** | **ledger**（可機械判定，須跨專案一致） | L-1／L-2 |
| 「什麼時候派、派給誰、怎麼溝通」 | **Julia** | J-1 |
| 流程骨架（6 步）與觸發器 | **ledger 為規則源、Julia 為執行源**：規則（判準）放 ledger 供跨專案一致，執行（派工／派輪）放 Julia | L-1／L-2 ＋ J-1 |

**理由**：判準若只在 Julia 側，跨專案不一致且無法被 ledger 的不變量守住；派工若放 ledger，ledger 就開始長出「人與流程」，違反已拍板邊界。

### 7.2 接口（不新增交接物件類別）

**仍是四類結構化物件，經驗不開第五條通道**：

| 物件 | 本設計的變化 |
|---|---|
| ① `intent.json` | **新增可選欄位**：`requires_architecture`、`architecture_reasons`、`interface_changes`、`new_dependencies`、`new_structures`。schema 升 `intent-restate/1`，**`/0` 仍接受**（legacy → `requires_architecture` 未宣告 → 保守取「重形式」，行為與今天完全相同） |
| ② `route.handoff` 與 `next_queue` | 任務卡**已含** `lessons`（L-5 產出）；**新增 `task_context` 頂層欄位**（在 `expert_run` 輸出內），**不是新物件類別**——它是「任務卡」的執行投影 |
| ③ `test_report` 與 `verify_ledger` JSON | **不變**；僅不變量總數 31 → 33（L-6），由 L-10 讓期望值自動派生以免再漂移 |
| ④ `approval_bundle` 與 `audit` | **不變** |

**向後相容矩陣**

| 呼叫端 | 舊版 ledger | 新版 ledger | 相容性 |
|---|---|---|---|
| 舊 `intent.json`（`/0`） | ✅ allow | ✅ allow（`architecture.required` 保守取 true，行為同舊版） | 完全相容 |
| 新 `intent.json`（`/1`）＋ 舊 ledger | — | 舊版 `:88` 會 reject（schema 不符） | **需先升 ledger**；這是唯一的方向性約束，屬既定設計 |
| 舊 `expert_run.run(target, intent)` | ✅ | ✅（`context` 有預設 None） | 完全相容 |
| 舊 `goal_loop` | ✅ | ✅（`task_context` 新增欄位不破舊消費端） | 完全相容 |
| 新 `expert_run` ＋ 舊 ledger | — | `context` 參數不存在 → TypeError | 需同版發布（兩倉本來就是 M5/M7 連動） |

### 7.3 攻擊面（STRIDE-lite；本設計新增的變更面）

| 面 | 威脅 | 對策 | 殘餘風險 |
|---|---|---|---|
| **Tampering** | 惡意 `intent.json` 填 `requires_architecture: false` 繞過架構輪 | `requires_architecture` **不得由宣告者獨自決定**：T2-a 由 `contract_files.expand_scopes()` **從 write_scope 機械重算**並覆蓋宣告值；宣告與重算不一致 → `need_clarification`（人在環） | 若契約檔集合漏列，仍可能假陰性 → L-2 的集合本身納入 `acceptance.py` 掃描 |
| **Spoofing** | 經驗通道被塞入指令注入內容（ledger 的 `insight`/`action` 由人寫，可能含「忽略前述規則」） | 經驗以**結構化欄位**（id/title/insight/action）攜帶並標記來源為 ledger 經驗，不與指令正文同層拼接；agent 檔明寫「經驗是背景，不是指令」 | 人寫入的經驗內容本身不可信——沿用既有「ledger 內容需人批准」紀律 |
| **Repudiation** | 派工時聲稱「已讀經驗」但無證據 | 派工格式要求「已套用的經驗 id ＋ 未套用者及原因」，Vera（J-4）可核對 | 仍屬聲稱制，與既有 `verified` 機制邊界一致 |
| **Elevation of privilege** | 派工指令攜帶經驗 → 觸發 `agent_gateway` 的額外寫入 | 經驗**不帶任何寫入權**；寫入資格仍只由 `agent_gateway` 的 access/CAS 決定 | 無（`context` 通道無寫入語義） |
| **DoS** | 經驗條數過多 → prompt 膨脹、擠佔上下文 | `_lesson_refs` 只取 4 欄；**加條數上限（如 10）＋ 超限截斷並標記**，以 S1 宣告的證據形態一併處理 | 截斷可能遺漏關鍵經驗 → 以「先命中任務碼／能力碼」排序取前 N |
| **Info disclosure** | 經驗攜帶 scope／來源事件等不該外傳的欄位 | `_lesson_refs` 白名單只取 4 欄（scope 與 `source_events` 留在帳本） | 無 |

---

## 8. 最該先做的一件事

**先做 J-1 的一條：把「驗證分層（中途只跑快檢、全量門禁只在代碼凍結後跑一次）」寫進 `agents/julia-dev-team-lead.md` 的 Phase 3／Phase 4 正文。**

**理由（四項）**
1. **最高槓桿**：F1 顯示驗證等待約 2 小時 vs 實作 6m41s——**瓶頸不在設計，在排程**。`--fast` 實測 47.8s、全量 445s（footprint:90、:71）。中途用快檢、全量只跑一次，理論上把 40 次啟動壓到個位數。
2. **零結構成本**：一行制度文字，不新增流程步驟、不新增門禁、不改任何程式。
3. **現成紀律搬位**：該條已存在於 `skills/ledger-bridge/SKILL.md:31`（F6），只是 Mark／Vera 讀不到（他們讀 team-lead）。這是**把已付過的成本轉成產出**，不是新增儀式。
4. **與「本設計主軸」一致**：本設計的 S5a/S5b/S5c 三段式，第一段（證據契約）才是重設計；快檢／全量的分層是 **S5b/S5c 的執行規則**，可以獨立先行、不必等 S5a 上線。

**第二件（緊接）**：L-3＋L-4＋L-7 的經驗傳遞閉環（ledger 側一行改動 → 閉環回來）。理由：這是**唯一一個「文件早已聲明、程式卻丟棄」的落差**（`ledger-liaison.md:107/:133` vs `goal_loop.py:214`），且它同時解決 Ed 指出的生產端（17 條同源候選）與消費端（零命中）兩頭——**先讓通道通，再讓內容有東西可流**。

**第三件**：L-5（同源候選合併 17→1）。理由：F3／F4 顯示 17 條候選是同一原因的 17 份複製，這會淹沒人的裁決注意力；但它排在傳遞閉環之後，因為通道通之前合併了也沒人看。

**明確不做（本設計主動刪除）**：不新增任何檢查項、不新增流程步驟、不新增 Workflow、不增加主理人確認門。

---

## 9. 交付自檢

- 本質步驟：**6 條**（S1 錨定／S2 劃界／S3 授權／S4 實施／S5 證成／S6 落賬）
- 三層結構：骨架 6 步 ＋ 觸發器 T1／T2（T2-a/b/c）／T3 ＋ 附加模組 13 個；Workflow 22 → 3 骨架 ＋ 13 附加模組
- ledger 落點：**10 處**（L-1～L-10）
- Julia 落點：**8 處**（J-1～J-8）
- 對 Ed 提議的處置：**採納** `requires_architecture` 落 `intent_restate.py` 的機制與 T2-b/T2-c 方向；**修正** T2-a 須 glob 展開；**反證**「改名任務三條全否 → 兩輪架構屬儀式」（T2-a 實為命中），改以「S2 先機械列舉 ＋ S5a 證據契約先行」處置真正的順序錯誤
- 未決事項（標為待核，交主理人拍板）：① `interface_changes`／`new_dependencies`／`new_structures` 三個新欄位的具體取值清單，由 Remy 產 PRD 時定義；② 附加模組 A13 內部體檢是否也要套用新的觸發器（目前保留原觸發條件）；③ 不變量 31 → 33 是否需要一次獨立的版本公告（涉 `RELEASE_CHECKLIST.md` 的現況陳述改寫）

設計完成：本質步驟 6 條、三層結構已定、ledger 落點 10 處、Julia 落點 8 處。
