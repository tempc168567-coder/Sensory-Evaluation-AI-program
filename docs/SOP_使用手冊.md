# 感官品評平台 — 使用者操作手冊 (SOP)

> **系統定位**：內部自建的感官品評研究平台，功能對標 Compusense / RedJade。  
> **支援語言**：介面支援 繁體中文 / English / Français / 日本語 / Español / Deutsch。  
> **角色權限**：`admin` > `researcher` > `panel_manager` > `viewer`。

---

## 目錄

1. [研究 (Studies)](#1-研究-studies)  
   1.1 建立研究  
   1.2 問題 (Questions)  
   1.3 樣品 (Samples)  
   1.4 設計矩陣 (Design Matrix)  
   1.5 鎖定版本  
   1.6 部署 (Deployment)  
   1.7 平測台排程 (Panel Schedule)  
   1.8 電子郵件邀請 (Email Invitations)  
   1.9 分析 (Analytics)  
   1.10 平測小組表現 (Panel Performance)  
   1.11 匯出 (Exports)  
   1.12 排程報告 (Scheduled Reports)  
2. [平測員 (Panelists)](#2-平測員-panelists)  
3. [詞彙庫 (Lexicons)](#3-詞彙庫-lexicons)  
4. [報告範本 (Report Templates)](#4-報告範本-report-templates)  
5. [管理 (Admin)](#5-管理-admin)  
6. [平測員作答流程 (Runner SPA)](#6-平測員作答流程-runner-spa)  
7. [常見問題 FAQ](#7-常見問題-faq)

---

## 1. 研究 (Studies)

### 1.1 建立研究

**進入路徑**：首頁 `/studies` → 右上角「+ 建立研究」

| 欄位 | 說明 |
|------|------|
| **名稱 (Title)** | 研究的完整名稱，例如「2026 台灣綠茶偏好調查」 |
| **代碼 (Code)** | 唯一英數字代碼，例如 `TEA_2026`（系統自動帶入，可修改） |
| **方法 (Method)** | 選擇研究主要方法（`discrimination` / `consumer` / `descriptive` 等） |

建立後自動跳轉至**研究編輯器**，版本為 `v1 · draft`。

---

### 1.2 問題 (Questions)

**前置條件**：版本必須是 `draft` 狀態。  

#### 問題類型

| 類別 | 類型代碼 | 說明 |
|------|---------|------|
| **描述性** | `line_scale` | QDA 線刻度量表（0–15、連續值） |
| **消費者** | `hedonic_9pt` | 9 分喜好量表（1 非常不喜歡 ~ 9 非常喜歡） |
| | `hedonic_face` | 臉譜喜好量表（適合兒童研究） |
| | `cata` | CATA 選擇適合分析法（多選 checkbox） |
| | `rata` | RATA 強度評分選擇法 |
| | `jar` | JAR 恰好適合量表（3 / 5 / 7 levels） |
| | `category` | 類別量表（自定義選項） |
| | `rank` | 排名（拖曳或數字） |
| | `free_text` | 自由填寫 |
| | `demographic` | 人口統計（篩選題） |
| **辨別** | `triangle` | 三角測試（三杯中選奇數） |
| | `duo_trio` | 雙三角測試 |
| | `tetrad` | 四組測試 |
| | `two_afc` | 2-AFC 二選一強迫選擇 |
| | `three_afc` | 3-AFC 三選一強迫選擇 |

#### 新增問題

1. 在「**Questions**」區塊底部輸入**題目文字**，選擇**問題類型**，點擊「**+ Add**」。
2. `line_scale` 類型建立後會自動帶入預設 config（scale 0–15，step 0.5）。點擊題目右側 ⚙ 按鈕可展開 **Config 編輯器**：
   - `scale_min` / `scale_max` / `step`
   - `scale_type`：`unstructured_line`（一般） / `structured_line`（有刻度）
   - **Anchors**：可增刪錨點（at 值 + label + 可選 reference 樣品）
3. 若要使用**多語言題目**，點擊題目右側 🌐 按鈕，展開各語言欄位（繁中 / 法 / 日 / 西 / 德）填入翻譯後儲存。

#### 套用範本

點擊「**Use Template**」可從內建研究範本快速填入問題組合（例如 QDA、三角測試、Hedonic CTest），選擇範本後確認即會取代現有問題。

---

### 1.3 樣品 (Samples)

**前置條件**：版本必須是 `draft` 狀態。

#### 新增方式

研究中的樣品必須從**樣品目錄**（Products Catalog）選取，或現場快速建立。

**方式 A：從目錄選取（Select Existing）**

1. 目錄中有樣品時，預設顯示「**Select Existing**」分頁。
2. 從下拉選單選擇已存在的樣品（顯示格式：`產品名稱 (批次代碼)`）。
3. 填入**內部代碼 (Internal Code)**，例如 `PROD_A`（允許大寫英數及底線）。
4. 選填**盲碼 (Blind Code)**，例如 `101`（評測時顯示給平測員）。
5. 點擊「**+ Add Sample**」。

**方式 B：快速建立新樣品（New Sample）**

1. 點擊「**+ New Sample**」分頁（目錄為空時自動切換到此模式）。
2. 填入**產品名稱 (Product Name)**，選填**批次代碼 (Lot Code)**。
3. 填入**內部代碼**與**盲碼**（同上）。
4. 點擊「**Create & Add**」：系統會同步建立產品 + 樣品紀錄並加入研究。

#### 從其他版本複製樣品

在「**Copy Samples**」區塊選擇同一研究的另一個版本，點擊「**Copy**」可批量複製所有樣品。

---

### 1.4 設計矩陣 (Design Matrix)

**前置條件**：版本必須是 `draft` 且已加入至少 **2 個樣品**。

1. 在「**Design Matrix**」區塊，選擇**設計類型 (Design Type)**：
   - 辨別測試通常選 `triangle` / `duo_trio` 等對應類型。
2. 點擊「**Generate**」，系統依據樣品數量和設計類型自動生成平衡序列表（拉丁方 / Williams 設計等）。
3. 生成後可預覽 assignment table（每列代表一個評測 slot，包含樣品序列與正確盲碼）。

> **注意**：設計矩陣在版本鎖定後不可修改。

---

### 1.5 鎖定版本

完成問題、樣品、設計矩陣設定後，點擊右上角「**Lock Version**」鎖定版本。

- 鎖定後題目與樣品**不可再修改**。
- 之後的部署、分析、排程功能才會解鎖。
- 如需修改，須建立新版本（目前系統支援 v1 起連續編號）。

---

### 1.6 部署 (Deployment)

**前置條件**：版本必須是 `locked`。

#### 建立部署

| 欄位 | 說明 |
|------|------|
| **名稱** | 例如「第一梯次評測」 |
| **模式 (Mode)** | `in_booth`（現場）/ `online`（線上）/ `hybrid`（混合） |
| **開始時間** | 部署開放時間（ISO datetime） |
| **結束時間** | 部署關閉時間 |
| **目標人數** | 選填，達到此人數時系統不再接受新 session |

填寫後點擊「**Create**」建立部署（狀態為 `scheduled`）。

#### 開啟 / 關閉收集

- 點擊「**Open**」→ 狀態變為 `open`，平測員可使用 access token 開始作答。
- 點擊「**Close**」→ 狀態變為 `closed`，停止接收新 session。

#### 平測員連結

部署開啟後，每位平測員都有一個 access token，完整連結格式：

```
https://your-domain.com/run/?token=<ACCESS_TOKEN>
```

研究員可在部署區塊直接點擊「**Copy Link**」複製連結，或使用電子郵件邀請功能批量發送。

#### 即時統計

部署開放後，區塊會顯示即時統計（每 15 秒自動更新）：
- **完成 sessions 數**
- **進行中 sessions 數**
- **有效回應數**

---

### 1.7 平測台排程 (Panel Schedule)

**適用模式**：`in_booth`、`hybrid`。  
**前置條件**：版本 `locked`，且部署模式為現場型。

#### 建立排程

**手動新增 Slot**：
1. 在「**Panel Schedule**」區塊，填入**評測台 (Booths)**（逗號分隔，例如 `A1, A2, B1`）。
2. 新增**時間點**（點擊「+ Add Time」可加多個時段）。
3. 點擊「**Create Slots**」批量建立 booth × time 的評測名額。

**批量生成 Slot（Generate Modal）**：
1. 點擊「**Generate Slots**」。
2. 設定日期範圍、週幾（多選）、每日時段（可加多筆）、時區。
3. 點擊「**Generate**」，系統自動依週曆生成所有 slot（重複的自動略過）。

#### 指派平測員

- 每個 slot 右側有下拉選單，可選擇已建立的平測員，或選「—」清除指派。
- 點擊「**Auto-assign**」：系統依平測員剩餘次數自動平衡分配所有空 slot。

#### 刪除 Slot

點擊 slot 右側「× 刪除」可移除單一 slot。

---

### 1.8 電子郵件邀請 (Email Invitations)

**前置條件**：版本 `locked`，部署已建立。

1. 在「**Email Invitations**」區塊，從列表選取要邀請的平測員（支援搜尋）。
2. 點擊「**Send Invite**」，系統透過後台 worker 發送 HTML 邀請信（含個人 runner 連結）。
3. 列表顯示已邀請記錄（寄出時間、狀態）。

> **本地測試**：開發環境使用 MailHog（`http://localhost:8025`）攔截所有送出的郵件。

---

### 1.9 分析 (Analytics)

**前置條件**：版本 `locked`。

#### 提交分析任務

在「**Analyses**」區塊：

1. 選擇**分析方法**（見下表）。
2. 依方法填入必要參數（系統動態顯示相關欄位）。
3. 點擊「**Run Analysis**」，任務進入 RQ 後台佇列。
4. 任務狀態自動每 2 秒更新（`queued` → `running` → `done` / `failed`）。
5. 完成後展開分析結果卡片，即可查看統計表格與視覺化圖表。

#### 分析方法一覽

| 方法 | 代碼 | 適用問題類型 | 主要參數 |
|------|------|------------|---------|
| 二項式辨別 | `binomial_discrimination` | 辨別測試 | `test_type`、`chance_level`、`alpha` |
| d′ 瑟斯頓 | `dprime_thurstonian` | 辨別測試 | `test_type`、`alpha` |
| 描述統計 | `descriptive_stats` | 任何數值題 | `question_code` |
| 單因子 ANOVA | `anova_oneway` | hedonic | `question_code`、`alpha` |
| 混合模型 ANOVA | `anova_mixed` | line_scale (QDA) | `question_code`、`alpha` |
| CATA Cochran's Q | `cata_cochran` | CATA | `question_code` |
| 對應分析 CA | `correspondence_analysis` | CATA | `question_code`、`n_components` |
| JAR 懲罰分析 | `jar_penalty` | JAR + hedonic | `jar_question_code`、`hedonic_question_code` |
| 蜘蛛網圖 | `spider_plot` | line_scale (QDA) | `attribute_codes`（逗號分隔） |
| PCA 雙標圖 | `pca` | line_scale (QDA) | `attribute_codes`、`n_components` |
| MFA 多區塊 | `mfa` | line_scale (QDA) | `blocks`（格式見下）、`n_components` |
| 弗里德曼排名 | `friedman_rank` | rank | `question_code` |
| Bradley-Terry | `bradley_terry` | rank / preference | `question_code` |
| 偏好圖譜 | `preference_mapping` | line_scale + hedonic | `qda_question_codes`、`hedonic_question_code`、`model`、`n_components` |
| TDS 主導性曲線 | `tds_dominance_curves` | TDS 時間序列 | — |
| TI 參數 | `ti_parameters` | TI 時間序列 | — |
| 文字頻率 | `text_frequency` | free_text | `question_code` |

**MFA blocks 格式**（文字框，每行一個區塊）：
```
Panel A: sweetness, acidity, bitterness
Panel B: overall_flavor, aftertaste
```

#### 分析結果視覺化

| 方法 | 視覺化類型 |
|------|-----------|
| `binomial_discrimination` | 統計摘要表（n_correct、p-value、結論） |
| `anova_oneway` / `anova_mixed` | 均值橫條圖（mean ±SD）+ Tukey HSD 表 |
| `cata_cochran` | 頻率熱圖（term × sample，深藍=高頻）+ Cochran Q 表 |
| `correspondence_analysis` | SVG biplot（藍圓=樣品、橙×=詞彙） |
| `jar_penalty` | SVG 4 象限 penalty map（閾值 20% / 1.0）+ 摘要表 |
| `spider_plot` | SVG 雷達圖（多邊形，每樣品一色） |
| `pca` | SVG biplot（橘箭頭=屬性 loadings、藍圓=樣品） |
| `tds_dominance_curves` | SVG 時間序列折線圖（機率臨界線 + 顯著閾線） |
| `ti_parameters` | SVG TI 均值曲線 + Imax/Tmax/AUC 參數表 |

---

### 1.10 平測小組表現 (Panel Performance)

**前置條件**：版本 `locked`，部署中已有完成的 session。  
（每次 session 完成時系統會自動背景觸發計算，也可手動 Refresh）

1. 選擇**部署 (Deployment)**。
2. 選填**問題代碼 (Question Code)**（留空 = 計算所有數值題）。
3. 點擊「**Refresh**」。

#### 指標說明

| 指標 | 說明 | 顏色規則 |
|------|------|---------|
| **F-ratio / p** | 個別平測員單因子 ANOVA（樣品間辨別能力） | p < 0.05 = 可辨別 ✓ |
| **Discriminates** | 是否達統計顯著辨別（✓ 綠 / ✗ 紅） | — |
| **Agreement r** | Pearson r vs. 全組均值曲線（一致性） | ≥0.7 綠 / 0.4–0.7 黃 / <0.4 紅 |
| **Retest r** | rep1 vs. rep2 Pearson r（再測信度，需 ≥2 次重複） | 同上 |

---

### 1.11 匯出 (Exports)

**前置條件**：版本 `locked`。

#### CSV 匯出

1. 在「**Exports**」區塊，選擇**部署**（多部署時出現下拉選單）。
2. 點擊「**Export CSV**」，後台 worker 從 `v_responses_flat` 視圖產生 CSV。
3. 前端每 2 秒輪詢狀態（`queued` → `running` → `done`）。
4. 完成後點擊「**Download ↓**」下載。

**CSV 欄位**：`session_id`、`panelist_id`、`sample_code`、`blind_code`、`question_code`、`text_value`、`numeric_value`、`created_at` 等。

#### PDF / DOCX 報告

1. 點擊「**Export PDF**」或「**Export DOCX**」（格式選單）。
2. 系統套用組織預設的報告範本（CSS + Header）生成文件。
3. 同樣透過後台 worker 非同步產生，完成後顯示下載連結。

---

### 1.12 排程報告 (Scheduled Reports)

**前置條件**：版本 `locked`。

1. 在「**Scheduled Reports**」區塊點擊「**+ 新增**」。
2. 設定：
   - **名稱**：例如「週報」
   - **Cron 排程**：例如 `0 8 * * 1`（每週一早上 8 點）
   - **收件人 Email**（逗號分隔）
   - **格式**：PDF 或 DOCX
3. 儲存後，後台 scheduler 每 15 分鐘檢查一次，到點自動產生並寄送報告。
4. 可編輯或刪除已設定的排程。

---

## 2. 平測員 (Panelists)

**進入路徑**：頂部導覽 → **Panelists**

頁面分為三個分頁：

### 2.1 平測員列表 (Panelists Tab)

#### 搜尋與篩選

- **關鍵字搜尋**：依 external_id、display_name、email 搜尋。
- **Active Only**：勾選只顯示啟用中的平測員。
- **標籤篩選**：點擊標籤 chip 篩選含該標籤的平測員。

#### 查看與編輯

點擊平測員列展開詳情面板：

| 功能 | 說明 |
|------|------|
| **Edit** | 修改 display_name / email / phone / is_active |
| **Copy Portal Link** | 複製平測員自助入口連結（`/run/?portal=<TOKEN>`） |
| **Tags** | 顯示、新增、移除標籤 |
| **Demographics** | 顯示 JSONB 人口統計欄位 |
| **Anonymize** | GDPR 匿名化（清除 PII，不可逆） |
| **Delete** | 刪除平測員 |

#### 批量標籤操作

1. 勾選平測員左側 checkbox（可多選）。
2. 點擊「**Bulk Tag**」。
3. 選擇操作：**新增標籤** 或 **移除標籤**，輸入標籤名稱（逗號分隔）。
4. 確認執行。

### 2.2 小組管理 (Panels Tab)

**Panel（小組）** = 平測員集合，用於批量邀請或排程。

- **建立 Panel**：輸入名稱 → 「**Create**」。
- **展開 Panel**：點擊列表查看成員，可搜尋並新增平測員。
- **移除成員**：點擊成員右側「×」。
- **刪除 Panel**：點擊 Panel 右側「Delete」。

### 2.3 CSV 匯入 (Import Tab)

支援批量匯入平測員（`external_id` 重複時自動 UPDATE）。

#### CSV 格式

```csv
external_id,display_name,email,phone,age,gender
P001,王小明,wang@example.com,0912345678,28,M
P002,陳小華,chen@example.com,,35,F
```

- **必填**：`external_id`
- **選填標準欄**：`display_name`、`email`、`phone`
- **其他欄位**：自動存入 `demographics` JSONB
- **檔案大小限制**：10 MB

#### 操作步驟

1. 點擊「**Choose CSV file**」上傳檔案。
2. 點擊「**Import**」提交。
3. 前端每 2 秒輪詢 Job 狀態（`queued` → `running` → `done` / `failed`）。
4. 完成後顯示成功/失敗數量；若有錯誤列出 per-row 錯誤原因。

---

## 3. 詞彙庫 (Lexicons)

**進入路徑**：頂部導覽 → **Lexicons**

用途：建立組織共用的感官屬性詞彙，供 QDA 問題（`line_scale`）引用。

頁面分兩個分頁：

### 3.1 詞彙庫列表 (Lexicons Tab)

#### 建立詞彙庫

1. 點擊「**+ 新建 Lexicon**」。
2. 輸入名稱（必填）、描述（選填）、語言（選填）。
3. 點擊「**Create**」。

#### 管理詞彙庫

點擊詞彙庫列展開詳情：

| 功能 | 說明 |
|------|------|
| **搜尋並新增屬性** | 在搜尋框輸入屬性名稱，從全組織屬性庫搜尋後點擊新增至此詞彙庫 |
| **移除屬性** | 點擊屬性右側「×」 |
| **Publish** | 發布詞彙庫（狀態 `draft` → `published`），發布後為唯讀，可 Clone |
| **Clone** | 從已發布版本建立新 draft 副本（進行修訂） |
| **Delete** | 刪除 draft 詞彙庫（已發布的不可刪除） |

### 3.2 屬性管理 (Attributes Tab)

組織層級的屬性總庫。

| 功能 | 說明 |
|------|------|
| **搜尋** | 依名稱或 modality 搜尋屬性 |
| **Modality 篩選** | 篩選特定感官模態（例如 `taste`、`aroma`、`texture`） |
| **建立屬性** | 輸入名稱 + Modality（選填）→「**Create**」 |
| **Inline 編輯** | 點擊屬性名稱 inline 修改，點擊 ✓ 儲存 |
| **刪除** | 點擊「Delete」（已被詞彙庫引用的屬性不可刪除） |

---

## 4. 報告範本 (Report Templates)

**進入路徑**：頂部導覽 → **Report Templates**

用於自訂 PDF / DOCX 匯出的組織品牌樣式。

### 4.1 建立範本

1. 點擊「**+ New Template**」。
2. 填入：

| 欄位 | 說明 |
|------|------|
| **名稱** | 例如「Brand A 標準範本」 |
| **Header HTML** | 注入在報告首頁 `.page` 頂端的 HTML（可放 Logo、組織名稱） |
| **CSS Override** | 覆蓋預設 PDF 樣式（附加在 base CSS 之後） |
| **預設範本** | 勾選後設為組織預設（同時自動取消其他範本的預設） |

3. 點擊「**Save**」。

### 4.2 CSS Override 範例

```css
/* 更改主色系 */
h1, h2 { color: #003366; }

/* 調整 Logo 大小 */
.org-logo { max-width: 120px; }

/* 頁面邊距 */
.page { margin: 15mm 20mm; }
```

### 4.3 管理範本

- **Edit**：修改 HTML / CSS。
- **Set as Default**：設定為組織預設範本。
- **Delete**：刪除範本（預設範本不可刪除，需先指定其他範本為預設）。

> **運作邏輯**：匯出 PDF / DOCX 時，系統自動抓取組織的「預設範本」並套用。如無預設範本，則使用系統內建樣式。

---

## 5. 管理 (Admin)

**進入路徑**：`/admin`（僅 `admin` 角色可見）

頁面分五個分頁：

### 5.1 成員管理 (Members Tab)

列出組織所有使用者帳號。

| 功能 | 說明 |
|------|------|
| **修改角色** | 下拉選單選擇 `admin` / `researcher` / `panel_manager` / `viewer` |
| **啟用 / 停用** | 切換 is_active 狀態（停用者無法登入但資料保留） |
| **移除成員** | 從組織中移除（帳號刪除） |

### 5.2 邀請管理 (Invitations Tab)

邀請新使用者加入系統。

1. 輸入**電子郵件**、選擇**角色**。
2. 點擊「**Send Invitation**」，系統寄出邀請信（含一次性設定密碼連結）。
3. 列表顯示已送出的邀請（狀態：`pending` / `accepted` / `expired`）。

### 5.3 使用量統計 (Stats Tab)

顯示組織層級的使用統計：

- 研究總數、版本數、部署數
- 平測員總數、已完成 session 數
- 回應數量、匯出次數

### 5.4 系統設定 (Settings Tab)

| 設定項目 | 說明 |
|---------|------|
| **組織名稱** | 顯示於報告封面與 Runner SPA |
| **Consent 文字** | 線上部署時向匿名平測員顯示的同意書全文（支援 Markdown） |
| **Consent 版本** | 每次修改文字時遞增，系統記錄平測員同意的版本號 |

### 5.5 稽核日誌 (Audit Tab)

顯示組織內所有敏感操作記錄：

- 操作時間、執行者 Email
- 操作類型（`create` / `update` / `delete` / `lock` 等）
- 受影響的資源（resource_type + resource_id）
- 變更摘要（新舊值對照）

支援時間範圍篩選，可匯出 CSV。

---

## 6. 平測員作答流程 (Runner SPA)

**URL**：`https://your-domain.com/run/?token=<ACCESS_TOKEN>`

平測員端的獨立作答介面，無需帳號密碼，僅需 access token。

### 6.1 標準流程

```
開啟連結 → 輸入姓名/ID → 閱讀說明 → 開始評測
→ 依序作答每個樣品/問題 → 確認提交 → 完成畫面
```

### 6.2 題型作答說明

| 題型 | 操作方式 |
|------|---------|
| `triangle` / `duo_trio` | 點擊樣品按鈕選擇，再確認提交 |
| `hedonic_9pt` | 點擊 1–9 分按鈕 |
| `line_scale` | 拖曳連續滑桿（含 anchor 標籤與 reference panel） |
| `cata` | 多選 checkbox（支援 min/max 選取限制） |
| `jar` | 點擊量表按鈕（中間值標示 JAR 綠色徽章） |
| `tds` | 點擊屬性按鈕記錄主導性（計時器顯示），完成後點「Finish」 |
| `ti` | 拖曳強度滑桿（10 Hz 取樣記錄），完成後點「Finish」 |

### 6.3 語言切換

Runner SPA 右上角有語言選單，支援：繁中 / English / Français / 日本語 / Español / Deutsch。

### 6.4 自助入口 (Self-Service Portal)

**URL**：`https://your-domain.com/run/?portal=<PORTAL_TOKEN>`

平測員可查看個人資料、即將到來的評測排程、歷史 session 紀錄，並更新聯絡資訊。

---

## 7. 常見問題 FAQ

**Q1：鎖定版本後發現樣品加錯了怎麼辦？**  
A：目前版本鎖定後無法直接修改。建議在研究下建立新版本（v2），從 v1 複製樣品後修正，再重新鎖定並建立新的部署。

**Q2：設計矩陣生成後，平測員拿到的樣品順序是如何決定的？**  
A：平測員啟動 session 時，系統 lazy 從 assignment_table 取下一個未用的 slot，依 slot 的序列排列樣品。slot 按 FIFO 順序分配，確保每個序列組合都被平均使用。

**Q3：分析任務顯示 `failed` 怎麼辦？**  
A：進入 API 後台（`/api/v1/analyses/<id>`）查看 `error_message`。常見原因：資料量不足（三角測試需 ≥10 個回應做 binomial test）、問題代碼填錯、statistics module 計算異常。

**Q4：CSV 匯入時 `external_id` 重複會覆蓋舊資料嗎？**  
A：會 UPDATE 現有平測員的 `display_name`、`email`、`phone` 和 `demographics`，**不會刪除**任何資料。

**Q5：報告 PDF 沒有套用組織 Logo？**  
A：請確認 Report Templates 頁面有建立範本，並已設定為「預設範本（is_default = true）」，且 Header HTML 中包含 `<img>` 標籤。

**Q6：平測員連結分享後，Token 可以重複使用嗎？**  
A：可以。同一個 token 只允許建立一個 session，但平測員可以繼續使用已開啟的 session。關閉部署後 token 即失效。

**Q7：線上部署（online mode）如何讓陌生人參與？**  
A：使用「公開連結」（`GET /run/deployment-info`），Runner SPA 會先顯示 Consent 畫面，平測員同意後系統自動建立匿名 panelist（user_id=NULL）並開始評測。

---

*文件版本：2026-06-08　｜　感官品評平台 v1.0*
