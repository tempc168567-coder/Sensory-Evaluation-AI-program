# 感官品評平台 — 設計文件與實作 Skeleton

> 從規格討論到可執行 walking skeleton 的完整紀錄。
> 這份文件包含所有設計決策、ERD、API 規格、權限矩陣、系統架構、
> backlog、以及 Sprint 0 的全部 source code。

## 目錄

1. [專案概述](#1-專案概述)
2. [關鍵設計決策](#2-關鍵設計決策)
3. [資料模型 (ERD)](#3-資料模型-erd)
4. [PostgreSQL DDL](#4-postgresql-ddl)
5. [感官方法覆蓋對照](#5-感官方法覆蓋對照)
6. [REST API 規格](#6-rest-api-規格)
7. [OpenAPI YAML 骨架](#7-openapi-yaml-骨架)
8. [權限矩陣 & RLS](#8-權限矩陣--rls)
9. [系統架構與部署](#9-系統架構與部署)
10. [Production docker-compose](#10-production-docker-compose)
11. [Product Backlog](#11-product-backlog)
12. [Sprint 0 Skeleton — 檔案結構](#12-sprint-0-skeleton--檔案結構)
13. [Sprint 0 Skeleton — 程式碼](#13-sprint-0-skeleton--程式碼)
14. [Quick Start](#14-quick-start)
15. [後續開發指引](#15-後續開發指引)

---

## 1. 專案概述

要做一個類似 Compusense / RedJade 的感官品評平台，涵蓋整條 workflow：
研究設計 → 部署 → 收資料 → 分析 → 出報表 → 管 panel。

**用途**：內部自建系統（要實作）
**部署目標**：VM / docker-compose（單機或少量機器）
**Service 拆分**：Modular Monolith（單一 api process + 衛星 worker process）
**預期並發**：10+ panelist 同時上線
**支援方法範圍**：完整（辨別 + 描述 + 消費者 + 時序型 TDS/TI）

---

## 2. 關鍵設計決策

### 2.1 三層研究模型（Study / StudyVersion / Deployment）

不是 Study 一張表搞定。

- `Study`：邏輯容器（"2026 Q1 優酪乳配方比較"）
- `StudyVersion`：immutable 的快照（鎖住問卷、樣品、設計矩陣）
- `Deployment`：「這個版本在這段時間對哪群人開放」

理由：會遇到「同一個研究分兩波收，第二波改了一題」、「想把 v1 跟 v2 的資料合併分析」、
「審計時要還原當時受試者看到的版本」三種情境，三層架構是唯一乾淨的解。

**Lock 後 immutable** 由 DB trigger 強制。

### 2.2 Response 走 EAV + JSONB 混合，不要走純寬表

感官研究每個題型結構差太多——line scale 是浮點數、CATA 是 term 陣列、JAR 是 5 點類別、
TDS 是時序事件流。

設計：`Response` 主表 + `ResponseValue` 用 `value_type` 分流到對應欄位
（numeric / integer / text / boolean / json / timeseries_ref），
TDS/TI 時序資料另外掛 `TimeSeriesPoint` 子表。

### 2.3 Sample 跟 Serving 要分開

- `Sample`：「產品 A 配方 v3」這個邏輯物件
- `Serving`：「在某個 session、給某個 panelist、用 357 這個盲碼、第 2 順位呈現」這個事件

Williams design、carry-over 控制、盲碼追溯全部靠 Serving 表。

### 2.4 Panelist 的雙重身份

- `Panelist`：人本身
- `PanelMembership`：他在某個 panel（descriptive panel / consumer pool）的身份與訓練狀態
- Performance metrics（discrimination, repeatability）綁在 membership 上，不是綁在人上

### 2.5 Attribute / Lexicon 跨研究重用

獨立的 `Attribute` 表，研究透過 `StudyAttribute` 引用 + 可覆寫該研究的 scale 設定。
Lexicon publish 後不能改（要 clone）。

### 2.6 Design Matrix 預先算好

不要 runtime 隨機。建立研究時就把「panelist P1 在 session 1 看到的順序是 [357, 482, 619]」
這個分派表算完存起來。理由：(1) 可重現性，(2) 審計時知道實際分派，(3) Williams design
需要全域平衡，不能各自為政。

### 2.7 TDS/TI 時序資料用 BIGSERIAL + 月分區

整數 PK 比 UUID 省空間又利於 B-tree 局部性。
從 day one partition by month，使用 pg_partman 自動產 partition。

### 2.8 Panelist 認證跟 staff 不同機制

- Staff（researcher / panel manager / admin）用 JWT
- Panelist run-time 用 opaque token + Redis 存對應，可以即時 revoke

理由：JWT 不能 revoke；panelist session 可能要中止或 invalidate。

---
## 3. 資料模型 (ERD)
完整 ERD 的 mermaid 原始碼（22 個實體）：

```mermaid
erDiagram
  STUDY ||--o{ STUDY_VERSION : "has versions"
  STUDY_VERSION ||--o{ DEPLOYMENT : "deployed as"
  STUDY_VERSION ||--o{ QUESTION : contains
  STUDY_VERSION ||--o{ STUDY_SAMPLE : "uses"
  STUDY_VERSION ||--o{ STUDY_ATTRIBUTE : "uses"
  STUDY_VERSION ||--o{ DESIGN_MATRIX : "has design"
  QUESTION ||--o{ QUESTION_OPTION : has
  STUDY_ATTRIBUTE }o--|| ATTRIBUTE : references
  ATTRIBUTE }o--o{ LEXICON : "belongs to"
  PRODUCT ||--o{ SAMPLE : "has versions"
  STUDY_SAMPLE }o--|| SAMPLE : references
  DESIGN_MATRIX ||--o{ SESSION_PLAN : generates
  SESSION_PLAN ||--o{ SERVING : "specifies"
  SERVING }o--|| SAMPLE : "serves"
  SERVING }o--|| PANELIST : "to"
  DEPLOYMENT ||--o{ SESSION : "creates"
  SESSION }o--|| PANELIST : "by"
  SESSION ||--o{ RESPONSE : contains
  RESPONSE }o--|| QUESTION : answers
  RESPONSE }o--o| SERVING : "about sample"
  RESPONSE ||--o{ RESPONSE_VALUE : has
  RESPONSE_VALUE }o--o| ATTRIBUTE : "scored on"
  RESPONSE_VALUE ||--o{ TIMESERIES_POINT : "TDS/TI data"
  PANELIST ||--o{ PANEL_MEMBERSHIP : "belongs to"
  PANEL ||--o{ PANEL_MEMBERSHIP : "has"
  PANEL_MEMBERSHIP ||--o{ PERFORMANCE_METRIC : tracked
  PANELIST ||--o{ SCHEDULE_ASSIGNMENT : "assigned"
  DEPLOYMENT ||--o{ SCHEDULE_ASSIGNMENT : "schedules"
```

### ERD 關鍵點補充

**Question 跟 RESPONSE_VALUE 的 polymorphism**：`QUESTION.config` 是 jsonb，存題型相依的設定。
`RESPONSE_VALUE.value_type` 決定要去讀 numeric / text / json 哪一欄。分析模組走統一介面。

**SERVING 同時連 SESSION_PLAN 跟 RESPONSE**：PLAN 是預定要喝的，SERVING 是實際發生的事件。
RESPONSE 透過 serving_id 反查就能知道「這份打分是針對哪個 sample、第幾順位、盲碼幾號」。

**RESPONSE.serving_id nullable**：sample-independent 的題目（demographic、整體偏好）不需要綁 serving。
注意 partial unique index 處理 NULL distinct 的陷阱（見 schema.sql）。

**TIMESERIES_POINT 給 TDS/TI 用**：TDS 是事件流 (t_ms, attribute_code, intensity, event)；
TI 是連續取樣（10 Hz × 60-90 秒）。資料量大時 partition by month 或考慮 TimescaleDB。

**沒畫進來但會需要的表**（在 DDL 裡有）：User / Role / Permission、AuditLog、Notification、Attachment。

### 重要索引

- `RESPONSE.(session_id, question_id, serving_id)` UNIQUE
- 加 partial unique index `WHERE serving_id IS NULL`（防止 PG NULL distinct 漏洞）
- `RESPONSE_VALUE.attribute_id` index — 分析查詢全部從這裡走
- `TIMESERIES_POINT.(response_value_id, t_ms)` composite index
- `SCHEDULE_ASSIGNMENT.slot_start` index 給排程畫面用

---
## 4. PostgreSQL DDL
完整可執行的 schema.sql（PostgreSQL 15+，633 行）：

```sql
-- =============================================================================
-- Sensory & Consumer Research Platform — PostgreSQL DDL
-- Target: PostgreSQL 15+
-- Conventions:
--   * snake_case, plural table names
--   * UUID v7 preferred for time-ordered PKs (use gen_random_uuid() if v7 not available)
--   * TIMESTAMPTZ everywhere (never plain TIMESTAMP)
--   * Soft delete via deleted_at (nullable). Hard delete only for GDPR purges.
--   * Money/measurement: NUMERIC, never FLOAT.
--   * Free text: TEXT, never VARCHAR(n) unless protocol-driven.
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";        -- gen_random_uuid()
CREATE EXTENSION IF NOT EXISTS "pg_trgm";         -- fuzzy search on panelist names
CREATE EXTENSION IF NOT EXISTS "btree_gist";      -- exclusion constraints for schedule

-- For TDS/TI time-series, evaluate TimescaleDB later. Start with vanilla PG.

-- =============================================================================
-- 0. ENUM types
-- Rationale: ENUMs are faster and self-documenting vs CHECK constraints, but
-- adding values requires ALTER TYPE. For volatile vocabularies (e.g. attribute
-- categories) use lookup tables instead — see lexicons.
-- =============================================================================

CREATE TYPE user_role          AS ENUM ('admin','researcher','panel_manager','panelist','viewer');
CREATE TYPE study_method       AS ENUM ('discrimination','descriptive','consumer','tds','ti','mixed');
CREATE TYPE study_version_status AS ENUM ('draft','locked','archived');
CREATE TYPE deployment_mode    AS ENUM ('in_booth','online','hybrid');
CREATE TYPE deployment_status  AS ENUM ('scheduled','open','closed','cancelled');
CREATE TYPE question_type      AS ENUM (
  'line_scale','category','cata','rata','jar','hedonic_9pt','hedonic_face',
  'rank','tds','ti','free_text','demographic',
  'triangle','duo_trio','tetrad','paired_comparison','two_afc','three_afc'
);
CREATE TYPE design_type        AS ENUM ('williams','balanced_incomplete_block','complete_block','random','custom');
CREATE TYPE session_status     AS ENUM ('not_started','in_progress','completed','abandoned','invalidated');
CREATE TYPE value_type         AS ENUM ('numeric','integer','text','boolean','json','timeseries_ref');
CREATE TYPE panel_type         AS ENUM ('descriptive','consumer','expert','screening_pool');
CREATE TYPE membership_status  AS ENUM ('candidate','in_training','trained','active','suspended','retired');
CREATE TYPE performance_metric_kind AS ENUM (
  'discrimination','repeatability','agreement_with_panel','panelist_F','panelist_RV'
);
CREATE TYPE schedule_status    AS ENUM ('invited','confirmed','declined','attended','no_show','cancelled');
CREATE TYPE notification_channel AS ENUM ('email','sms','push','in_app');
CREATE TYPE tds_event          AS ENUM ('start','dominant','stop');

-- =============================================================================
-- 1. Identity & Access
-- Researchers / panel managers / panelists all live here. Panelists are linked
-- 1:1 to a users row when they have a login; anonymous consumer panelists may
-- have a panelists row without a users row (see panelists.user_id nullable).
-- =============================================================================

CREATE TABLE users (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email            CITEXT UNIQUE NOT NULL,        -- CITEXT = case-insensitive
  hashed_password  TEXT,                          -- nullable: SSO-only users
  full_name        TEXT NOT NULL,
  role             user_role NOT NULL DEFAULT 'viewer',
  locale           TEXT NOT NULL DEFAULT 'en-US',
  is_active        BOOLEAN NOT NULL DEFAULT TRUE,
  last_login_at    TIMESTAMPTZ,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  deleted_at       TIMESTAMPTZ
);
CREATE EXTENSION IF NOT EXISTS "citext";
CREATE INDEX idx_users_role ON users(role) WHERE deleted_at IS NULL;

-- Organizations / projects: optional but recommended even for single-tenant.
-- Lets you isolate "Beverage R&D" from "Snack Innovation" panels & studies.
CREATE TABLE organizations (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name       TEXT NOT NULL,
  slug       TEXT UNIQUE NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE organization_members (
  organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  role            user_role NOT NULL,
  joined_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (organization_id, user_id)
);

-- =============================================================================
-- 2. Lexicons & Attributes
-- Reusable across studies. An Attribute = a sensory descriptor (e.g. "vanilla",
-- "astringency") with definition + reference anchors. The Lexicon groups them
-- by domain ("Dairy descriptive 2025", "Coffee SCA"). One attribute can live in
-- multiple lexicons via attribute_lexicon_memberships.
-- =============================================================================

CREATE TABLE lexicons (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id UUID REFERENCES organizations(id),
  name            TEXT NOT NULL,
  domain          TEXT,                           -- 'dairy', 'coffee', 'wine'
  description     TEXT,
  is_published    BOOLEAN NOT NULL DEFAULT FALSE,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (organization_id, name)
);

CREATE TABLE attributes (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id UUID REFERENCES organizations(id),
  term            TEXT NOT NULL,                  -- 'vanilla'
  term_localized  JSONB NOT NULL DEFAULT '{}'::jsonb, -- {"zh-TW":"香草","ja":"バニラ"}
  definition      TEXT,
  -- anchors: {"low":{"label":"none","reference":"water"},
  --           "high":{"label":"intense","reference":"vanilla extract 0.1%"}}
  anchors         JSONB NOT NULL DEFAULT '{}'::jsonb,
  modality        TEXT,                           -- 'aroma','taste','texture','appearance','aftertaste'
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (organization_id, term)
);
CREATE INDEX idx_attributes_term_trgm ON attributes USING GIN (term gin_trgm_ops);

CREATE TABLE attribute_lexicon_memberships (
  lexicon_id    UUID NOT NULL REFERENCES lexicons(id) ON DELETE CASCADE,
  attribute_id  UUID NOT NULL REFERENCES attributes(id) ON DELETE CASCADE,
  display_order INT NOT NULL DEFAULT 0,
  PRIMARY KEY (lexicon_id, attribute_id)
);

-- =============================================================================
-- 3. Products & Samples
-- Product = the thing in the marketplace ("Brand X strawberry yogurt").
-- Sample = a specific batch/lot/formulation prepared for a study
--          ("Product X, formulation v3, lot 20260115").
-- This split is non-negotiable — without it you can't trace formulation
-- iterations or compare lot variation.
-- =============================================================================

CREATE TABLE products (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id UUID REFERENCES organizations(id),
  name            TEXT NOT NULL,
  brand           TEXT,
  category        TEXT,                           -- 'yogurt','beer','snack-bar'
  metadata        JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE samples (
  id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  product_id           UUID NOT NULL REFERENCES products(id),
  lot_code             TEXT,                      -- '20260115-A'
  formulation_version  TEXT,                      -- 'v3.2'
  prepared_at          TIMESTAMPTZ,
  prepared_by          UUID REFERENCES users(id),
  -- analytical: {"pH":4.2,"brix":12.5,"viscosity_cP":850}
  analytical           JSONB NOT NULL DEFAULT '{}'::jsonb,
  storage_conditions   TEXT,                      -- '4°C, dark'
  notes                TEXT,
  created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_samples_product ON samples(product_id);

-- =============================================================================
-- 4. Studies & Versions
-- Three-tier model: Study → StudyVersion → Deployment.
-- StudyVersion is IMMUTABLE once locked. To "edit a deployed study", create a
-- new version. Past responses always link to the version that produced them,
-- so analysis is always reproducible.
-- =============================================================================

CREATE TABLE studies (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id UUID REFERENCES organizations(id),
  code            TEXT NOT NULL,                  -- 'YOG-2026-Q1'
  title           TEXT NOT NULL,
  description     TEXT,
  method          study_method NOT NULL,
  owner_id        UUID NOT NULL REFERENCES users(id),
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  deleted_at      TIMESTAMPTZ,
  UNIQUE (organization_id, code)
);

CREATE TABLE study_versions (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  study_id        UUID NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
  version_no      INT NOT NULL,
  status          study_version_status NOT NULL DEFAULT 'draft',
  -- schema_snapshot: full denormalized copy of the questionnaire + samples +
  -- attributes at lock time. Belt-and-braces audit. If you ever migrate
  -- attribute definitions, the historical version still reads correctly.
  schema_snapshot JSONB,
  notes           TEXT,
  created_by      UUID NOT NULL REFERENCES users(id),
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  locked_at       TIMESTAMPTZ,
  locked_by       UUID REFERENCES users(id),
  UNIQUE (study_id, version_no)
);
CREATE INDEX idx_study_versions_status ON study_versions(study_id, status);

-- Trigger: prevent UPDATE on locked versions (only status → 'archived' allowed)
CREATE OR REPLACE FUNCTION enforce_locked_study_version()
RETURNS TRIGGER AS $$
BEGIN
  IF OLD.status = 'locked' AND NEW.status NOT IN ('locked','archived') THEN
    RAISE EXCEPTION 'Cannot modify a locked study version (id=%)', OLD.id;
  END IF;
  IF OLD.status = 'locked' AND (
       OLD.schema_snapshot IS DISTINCT FROM NEW.schema_snapshot OR
       OLD.version_no      IS DISTINCT FROM NEW.version_no
     ) THEN
    RAISE EXCEPTION 'Locked version content is immutable (id=%)', OLD.id;
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_study_versions_immutable
BEFORE UPDATE ON study_versions
FOR EACH ROW EXECUTE FUNCTION enforce_locked_study_version();

-- =============================================================================
-- 5. Questionnaire structure
-- Each StudyVersion owns its Questions. Questions can be:
--   * per_sample = TRUE  → asked once for each served sample (e.g. "how sweet?")
--   * per_sample = FALSE → asked once per session (demographics, overall pref)
-- =============================================================================

CREATE TABLE questions (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  study_version_id  UUID NOT NULL REFERENCES study_versions(id) ON DELETE CASCADE,
  block_id          UUID,                          -- optional grouping
  order_no          INT NOT NULL,
  type              question_type NOT NULL,
  code              TEXT,                          -- 'Q_SWEETNESS' for analysis
  prompt            TEXT NOT NULL,
  prompt_localized  JSONB NOT NULL DEFAULT '{}'::jsonb,
  -- config: type-dependent.
  --   line_scale  : {"min":0,"max":100,"anchors":[{"at":0,"label":"none"},{"at":100,"label":"intense"}],"step":0.1}
  --   jar         : {"levels":5,"labels":["far too little","slightly too little","JAR","slightly too much","far too much"]}
  --   cata        : {"min_select":0,"max_select":null,"randomize":true,"option_source":"inline|lexicon","lexicon_id":"..."}
  --   tds         : {"duration_ms":60000,"attribute_pool":["uuid1","uuid2",...],"allow_none":true}
  --   triangle    : {"odd_position":"random|fixed","blind_code_strategy":"3digit"}
  config            JSONB NOT NULL DEFAULT '{}'::jsonb,
  -- For per-sample questions on descriptive panels, link to attribute being rated
  attribute_id      UUID REFERENCES attributes(id),
  per_sample        BOOLEAN NOT NULL DEFAULT FALSE,
  is_required       BOOLEAN NOT NULL DEFAULT TRUE,
  -- branching: simple JSON-Logic style; runtime evaluator on the client
  show_when         JSONB,
  created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (study_version_id, order_no)
);
CREATE INDEX idx_questions_version ON questions(study_version_id);

CREATE TABLE question_options (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  question_id   UUID NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
  order_no      INT NOT NULL,
  label         TEXT NOT NULL,
  label_localized JSONB NOT NULL DEFAULT '{}'::jsonb,
  value         TEXT,                              -- canonical value if differs from label
  attribute_id  UUID REFERENCES attributes(id),    -- for CATA/RATA tying option → attribute
  UNIQUE (question_id, order_no)
);

-- Study-level attribute selection (for descriptive analysis ballots).
-- Overrides scale config from the global Attribute if needed.
CREATE TABLE study_attributes (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  study_version_id UUID NOT NULL REFERENCES study_versions(id) ON DELETE CASCADE,
  attribute_id     UUID NOT NULL REFERENCES attributes(id),
  display_order    INT NOT NULL DEFAULT 0,
  scale_override   JSONB,                          -- {"min":0,"max":15,...}
  is_required      BOOLEAN NOT NULL DEFAULT TRUE,
  UNIQUE (study_version_id, attribute_id)
);

-- =============================================================================
-- 6. Samples in study, blinding, design matrix
-- study_samples: which samples are in this version, and the canonical blind
-- label (may be overridden per serving for full randomization).
-- design_matrices: the experimental design (Williams, BIB, etc) — generated
-- once at lock time, stored as an explicit assignment_table for reproducibility.
-- =============================================================================

CREATE TABLE study_samples (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  study_version_id  UUID NOT NULL REFERENCES study_versions(id) ON DELETE CASCADE,
  sample_id         UUID NOT NULL REFERENCES samples(id),
  internal_code     TEXT NOT NULL,                 -- 'A','B','C' — researcher view
  -- default_blind_code may be NULL when each serving rotates its own code
  default_blind_code TEXT,
  display_order     INT NOT NULL DEFAULT 0,
  UNIQUE (study_version_id, sample_id),
  UNIQUE (study_version_id, internal_code)
);

CREATE TABLE design_matrices (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  study_version_id UUID NOT NULL REFERENCES study_versions(id) ON DELETE CASCADE,
  design_type      design_type NOT NULL,
  -- parameters: {"k":4,"replicates":3,"blocks":12,"random_seed":42}
  parameters       JSONB NOT NULL DEFAULT '{}'::jsonb,
  -- assignment_table: pre-computed plan, e.g.
  --   [{"panelist_slot":1,"session_no":1,"order":["A","B","C","D"],"blind_codes":[357,482,619,294]},...]
  -- panelist_slot is filled with real panelist_ids when scheduled.
  assignment_table JSONB NOT NULL,
  generated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =============================================================================
-- 7. Deployment
-- A locked StudyVersion can be deployed multiple times (Wave 1, Wave 2 etc.).
-- Each deployment has its own access window and (optionally) access token.
-- =============================================================================

CREATE TABLE deployments (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  study_version_id  UUID NOT NULL REFERENCES study_versions(id),
  name              TEXT NOT NULL,                 -- 'Wave 1 — Tainan booth'
  mode              deployment_mode NOT NULL,
  status            deployment_status NOT NULL DEFAULT 'scheduled',
  opens_at          TIMESTAMPTZ NOT NULL,
  closes_at         TIMESTAMPTZ NOT NULL,
  target_n          INT,                           -- target sample size
  -- token for unauthenticated panelist access (online consumer studies);
  -- null for booth/in-person where panelists are pre-assigned
  access_token      TEXT UNIQUE,
  config            JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_by        UUID NOT NULL REFERENCES users(id),
  created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CHECK (closes_at > opens_at)
);
CREATE INDEX idx_deployments_window ON deployments(opens_at, closes_at) WHERE status IN ('scheduled','open');

-- =============================================================================
-- 8. Panel & Panelists
-- Panelist = a person.  Panel = a group of panelists for a purpose.
-- Membership = role of a panelist in a panel with training/performance state.
-- =============================================================================

CREATE TABLE panelists (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id UUID REFERENCES organizations(id),
  -- nullable: anonymous consumer panelists may not have a login account
  user_id         UUID REFERENCES users(id) ON DELETE SET NULL,
  external_id     TEXT,                            -- recruiter-provided ID
  display_name    TEXT,                            -- nicknames for blinding researchers
  -- demographics is intentionally schemaless: privacy laws & study design vary.
  -- Examples: {"age":34,"gender":"F","income_bracket":"30-50k","city":"Tainan"}
  demographics    JSONB NOT NULL DEFAULT '{}'::jsonb,
  -- preferences: dietary restrictions, allergies, product-category usage
  preferences     JSONB NOT NULL DEFAULT '{}'::jsonb,
  contact         JSONB NOT NULL DEFAULT '{}'::jsonb,  -- {"email":"...","phone":"..."}
  consent         JSONB NOT NULL DEFAULT '{}'::jsonb,  -- IRB/GDPR consent records
  is_active       BOOLEAN NOT NULL DEFAULT TRUE,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  deleted_at      TIMESTAMPTZ
);
CREATE INDEX idx_panelists_external ON panelists(external_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_panelists_demographics ON panelists USING GIN (demographics jsonb_path_ops);

CREATE TABLE panels (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id UUID REFERENCES organizations(id),
  name            TEXT NOT NULL,
  type            panel_type NOT NULL,
  description     TEXT,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (organization_id, name)
);

CREATE TABLE panel_memberships (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  panel_id     UUID NOT NULL REFERENCES panels(id) ON DELETE CASCADE,
  panelist_id  UUID NOT NULL REFERENCES panelists(id) ON DELETE CASCADE,
  status       membership_status NOT NULL DEFAULT 'candidate',
  joined_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  left_at      TIMESTAMPTZ,
  notes        TEXT,
  UNIQUE (panel_id, panelist_id)
);
CREATE INDEX idx_panel_memberships_status ON panel_memberships(panel_id, status);

-- Performance metrics live on the membership, not on the panelist directly:
-- a person's discrimination ability differs by panel/study/modality.
CREATE TABLE performance_metrics (
  id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  panel_membership_id  UUID NOT NULL REFERENCES panel_memberships(id) ON DELETE CASCADE,
  study_version_id     UUID REFERENCES study_versions(id),
  attribute_id         UUID REFERENCES attributes(id),
  metric               performance_metric_kind NOT NULL,
  value                NUMERIC NOT NULL,
  -- meta: {"n":24,"alpha":0.05,"pvalue":0.012,"method":"mixed_ANOVA"}
  meta                 JSONB NOT NULL DEFAULT '{}'::jsonb,
  computed_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_perf_membership ON performance_metrics(panel_membership_id);
CREATE INDEX idx_perf_study      ON performance_metrics(study_version_id);

-- =============================================================================
-- 9. Scheduling
-- Time slots for panelists. Use TSTZRANGE + exclusion constraint so the DB
-- prevents double-booking the same panelist on the same booth.
-- =============================================================================

CREATE TABLE schedule_slots (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  deployment_id  UUID NOT NULL REFERENCES deployments(id) ON DELETE CASCADE,
  panelist_id    UUID NOT NULL REFERENCES panelists(id),
  booth_label    TEXT,                              -- 'Booth-3'; null for online
  slot           TSTZRANGE NOT NULL,
  status         schedule_status NOT NULL DEFAULT 'invited',
  invited_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  confirmed_at   TIMESTAMPTZ,
  attended_at    TIMESTAMPTZ,
  -- enforce: same panelist can't be in two slots that overlap
  EXCLUDE USING gist (panelist_id WITH =, slot WITH &&)
);
CREATE INDEX idx_schedule_deployment ON schedule_slots(deployment_id);
CREATE INDEX idx_schedule_panelist   ON schedule_slots(panelist_id);

CREATE TABLE notifications (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  panelist_id   UUID REFERENCES panelists(id) ON DELETE CASCADE,
  user_id       UUID REFERENCES users(id) ON DELETE CASCADE,
  channel       notification_channel NOT NULL,
  subject       TEXT,
  body          TEXT NOT NULL,
  related_type  TEXT,                              -- 'schedule_slot','deployment'
  related_id    UUID,
  scheduled_for TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  sent_at       TIMESTAMPTZ,
  delivery_meta JSONB NOT NULL DEFAULT '{}'::jsonb,  -- provider message-id, status
  CHECK (panelist_id IS NOT NULL OR user_id IS NOT NULL)
);
CREATE INDEX idx_notif_pending ON notifications(scheduled_for) WHERE sent_at IS NULL;

-- =============================================================================
-- 10. Sessions, Servings, Responses, Time-series
-- This is the data hot path. Optimize for write throughput and analytic reads.
-- =============================================================================

-- session_plans: the *planned* sample sequence for one panelist in one session.
-- Generated from design_matrices.assignment_table when a panelist confirms.
CREATE TABLE session_plans (
  id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  design_matrix_id   UUID NOT NULL REFERENCES design_matrices(id),
  deployment_id      UUID NOT NULL REFERENCES deployments(id),
  panelist_id        UUID NOT NULL REFERENCES panelists(id),
  session_no         INT NOT NULL DEFAULT 1,
  schedule_slot_id   UUID REFERENCES schedule_slots(id),
  created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (deployment_id, panelist_id, session_no)
);
CREATE INDEX idx_session_plans_deployment ON session_plans(deployment_id);

-- servings: one row per (sample shown to panelist in this session, at this
-- position, with this blind code). The audit anchor for any sample-related
-- response. served_at is set at run-time when the panelist actually receives
-- the sample.
CREATE TABLE servings (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  session_plan_id UUID NOT NULL REFERENCES session_plans(id) ON DELETE CASCADE,
  study_sample_id UUID NOT NULL REFERENCES study_samples(id),
  position        INT NOT NULL,                    -- 1st, 2nd, 3rd... served
  blind_code      TEXT NOT NULL,                   -- '357'
  served_at       TIMESTAMPTZ,
  notes           TEXT,
  UNIQUE (session_plan_id, position),
  UNIQUE (session_plan_id, blind_code)
);

-- sessions: actual run. One per (deployment, panelist, session_no).
-- For consumer online studies session_plan_id may be null (no design matrix).
CREATE TABLE sessions (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  deployment_id   UUID NOT NULL REFERENCES deployments(id),
  panelist_id     UUID NOT NULL REFERENCES panelists(id),
  session_plan_id UUID REFERENCES session_plans(id),
  session_no      INT NOT NULL DEFAULT 1,
  status          session_status NOT NULL DEFAULT 'not_started',
  started_at      TIMESTAMPTZ,
  completed_at    TIMESTAMPTZ,
  user_agent      TEXT,
  ip_hash         TEXT,                            -- hashed for anti-fraud, never raw IP
  invalidation_reason TEXT,                        -- when status='invalidated'
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_sessions_deployment ON sessions(deployment_id, status);
CREATE INDEX idx_sessions_panelist   ON sessions(panelist_id);

-- responses: one row per (session, question) — and per serving for per_sample
-- questions. serving_id is null for session-level questions (demographics, etc).
CREATE TABLE responses (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id    UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  question_id   UUID NOT NULL REFERENCES questions(id),
  serving_id    UUID REFERENCES servings(id),
  responded_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  duration_ms   INT,                               -- time spent on this question
  -- One response per (session, question, serving). serving_id NULL coalesced
  -- via a partial unique index below — Postgres treats NULL as distinct otherwise.
  UNIQUE (session_id, question_id, serving_id)
);
CREATE UNIQUE INDEX uq_responses_session_question_no_serving
  ON responses(session_id, question_id)
  WHERE serving_id IS NULL;
CREATE INDEX idx_responses_question ON responses(question_id);
CREATE INDEX idx_responses_serving  ON responses(serving_id);

-- response_values: the actual atomic answer(s). One response can produce many
-- values (e.g. a CATA selecting 5 terms = 5 rows; a descriptive ballot with 12
-- attributes scored = 12 rows). value_type dictates which column to read.
CREATE TABLE response_values (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  response_id   UUID NOT NULL REFERENCES responses(id) ON DELETE CASCADE,
  attribute_id  UUID REFERENCES attributes(id),    -- null for non-attribute questions
  option_id     UUID REFERENCES question_options(id),
  value_type    value_type NOT NULL,
  numeric_value NUMERIC,
  integer_value INT,
  text_value    TEXT,
  bool_value    BOOLEAN,
  json_value    JSONB,
  -- exactly one of the typed columns must be populated (excluding ts_ref which
  -- stores its data in timeseries_points)
  CHECK (
    (value_type = 'numeric'        AND numeric_value IS NOT NULL) OR
    (value_type = 'integer'        AND integer_value IS NOT NULL) OR
    (value_type = 'text'           AND text_value    IS NOT NULL) OR
    (value_type = 'boolean'        AND bool_value    IS NOT NULL) OR
    (value_type = 'json'           AND json_value    IS NOT NULL) OR
    (value_type = 'timeseries_ref')
  )
);
CREATE INDEX idx_rv_response  ON response_values(response_id);
CREATE INDEX idx_rv_attribute ON response_values(attribute_id);

-- timeseries_points: TDS/TI raw event stream. One response_value of type
-- 'timeseries_ref' is the parent. If volume becomes a problem (panel * samples
-- * 60s * 10Hz), partition by month or migrate to TimescaleDB hypertable.
CREATE TABLE timeseries_points (
  id                 BIGSERIAL PRIMARY KEY,
  response_value_id  UUID NOT NULL REFERENCES response_values(id) ON DELETE CASCADE,
  t_ms               INT NOT NULL,                 -- ms from start of evaluation
  attribute_id       UUID REFERENCES attributes(id),
  -- TDS uses event + (optional) intensity; TI uses intensity (continuous) only
  event              tds_event,
  intensity          NUMERIC
);
CREATE INDEX idx_ts_response_value ON timeseries_points(response_value_id, t_ms);

-- =============================================================================
-- 11. Audit log
-- Required for regulated industries and many client contracts. Append-only.
-- =============================================================================
CREATE TABLE audit_log (
  id           BIGSERIAL PRIMARY KEY,
  actor_id     UUID REFERENCES users(id),
  action       TEXT NOT NULL,                      -- 'study.lock','deployment.open',...
  entity_type  TEXT NOT NULL,
  entity_id    UUID NOT NULL,
  before       JSONB,
  after        JSONB,
  ip_hash      TEXT,
  at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_audit_entity ON audit_log(entity_type, entity_id);
CREATE INDEX idx_audit_actor  ON audit_log(actor_id, at DESC);

-- =============================================================================
-- 12. Views — convenience for analysis
-- =============================================================================

-- Flat response view: every atomic answer joined to its session, sample, panelist
CREATE VIEW v_responses_flat AS
SELECT
  s.deployment_id,
  d.study_version_id,
  sv.study_id,
  s.id            AS session_id,
  s.panelist_id,
  r.id            AS response_id,
  r.question_id,
  q.code          AS question_code,
  q.type          AS question_type,
  r.serving_id,
  sv2.sample_id,
  sv2.internal_code AS sample_internal_code,
  srv.blind_code,
  srv.position    AS serving_position,
  rv.id           AS response_value_id,
  rv.attribute_id,
  a.term          AS attribute_term,
  rv.value_type,
  rv.numeric_value,
  rv.integer_value,
  rv.text_value,
  rv.bool_value,
  rv.json_value,
  r.responded_at
FROM responses r
JOIN sessions s        ON s.id = r.session_id
JOIN deployments d     ON d.id = s.deployment_id
JOIN study_versions sv ON sv.id = d.study_version_id
JOIN questions q       ON q.id = r.question_id
LEFT JOIN servings srv ON srv.id = r.serving_id
LEFT JOIN study_samples sv2 ON sv2.id = srv.study_sample_id
JOIN response_values rv ON rv.response_id = r.id
LEFT JOIN attributes a ON a.id = rv.attribute_id;

-- =============================================================================
-- 13. Updated_at trigger (apply to mutable tables)
-- =============================================================================
CREATE OR REPLACE FUNCTION touch_updated_at()
RETURNS TRIGGER AS $$
BEGIN NEW.updated_at := NOW(); RETURN NEW; END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_users_updated         BEFORE UPDATE ON users         FOR EACH ROW EXECUTE FUNCTION touch_updated_at();
CREATE TRIGGER trg_studies_updated       BEFORE UPDATE ON studies       FOR EACH ROW EXECUTE FUNCTION touch_updated_at();
CREATE TRIGGER trg_lexicons_updated      BEFORE UPDATE ON lexicons      FOR EACH ROW EXECUTE FUNCTION touch_updated_at();
CREATE TRIGGER trg_panelists_updated     BEFORE UPDATE ON panelists     FOR EACH ROW EXECUTE FUNCTION touch_updated_at();

-- =============================================================================
-- END
-- =============================================================================
```

---
## 5. 感官方法覆蓋對照
每個 test 用「方法 → schema 對應 → 統計分析」三件一組呈現。
config 結構在 application layer 用 JSON Schema 驗證（zod / pydantic / JSON Schema 三選一）。

### A. 辨別測試（Discrimination tests）

#### A1. Triangle test

三杯，其中兩杯一樣、一杯不同，受試者挑出不同的那杯。chance = 1/3。

```json
{
  "type": "triangle",
  "config": {
    "sample_pair": ["study_sample_uuid_A", "study_sample_uuid_B"],
    "odd_position": "random",
    "presentation": "simultaneous",
    "blind_code_strategy": "3digit_random_per_session",
    "include_difference_direction_question": false
  }
}
```

Design matrix 在 lock 時就要算好 6 種可能順序（AAB, ABA, BAA, BBA, BAB, ABB）的平衡分派。
每個 panelist 拿到的 3 個 `servings` 都有獨立的 `blind_code`。

**RESPONSE_VALUE**：`value_type = 'text'`，`text_value` 存被選中的 blind_code。
**統計**：二項檢定 H₀: p = 1/3。輸出 p-value、estimated proportion correct、Thurstonian d′。

#### A2. Duo-Trio test

一杯參考（明示），兩杯未知，受試者挑出與參考相同的那杯。chance = 1/2。

```json
{
  "type": "duo_trio",
  "config": {
    "reference_sample": "study_sample_uuid_A",
    "test_samples": ["study_sample_uuid_A", "study_sample_uuid_B"],
    "reference_mode": "constant",
    "blind_code_strategy": "3digit_random_per_session"
  }
}
```

**統計**：二項檢定 H₀: p = 1/2。d′ 公式不同於 triangle（用 duo-trio 表）。

#### A3. Tetrad test

四杯分兩組（兩個 A、兩個 B），受試者把四杯分成兩堆。chance = 1/3。
**比 triangle 更有 power**，近年取代 triangle 的趨勢明顯。

`mode`：`unspecified`（純分組，最常見）或 `specified`（指定維度）。兩種 d′ 算法不同。

**RESPONSE_VALUE**：`value_type = 'json'`，json_value 存 `{"group1": ["357","482"], "group2": ["619","294"]}`。

#### A4. 2-AFC / 3-AFC

「哪一杯比較甜？」directional question。chance = 1/2 或 1/3。
跟 triangle 的關鍵差異：AFC 永遠綁一個 attribute。`questions.attribute_id` 必須填。

#### A5. Paired comparison

兩杯比一個維度。可擴展成 round-robin（N(N-1)/2 pair）做 Bradley-Terry。

**統計**：單 pair 是二項檢定；round-robin 用 Bradley-Terry / Thurstone Case V。

### B. 描述性分析（Descriptive analysis）

#### B1. QDA / Spectrum 描述性 ballot

```json
{
  "type": "line_scale",
  "per_sample": true,
  "attribute_id": "uuid_of_vanilla",
  "config": {
    "scale_min": 0,
    "scale_max": 15,
    "scale_type": "unstructured_line",
    "anchors": [
      {"at": 0,  "label": "none",     "reference": "water"},
      {"at": 7.5,"label": "moderate", "reference": "vanilla extract 0.05%"},
      {"at": 15, "label": "intense",  "reference": "vanilla extract 0.2%"}
    ],
    "step": 0.1,
    "show_reference_anchors_in_ui": true
  }
}
```

一個 ballot 通常 10-20 個 attribute = 10-20 個 `per_sample = true` questions。

**統計**：
- 基本：每個 (sample, attribute) 的 mean、SD、95% CI
- 核心：Mixed-model ANOVA，panelist 當 random effect
- 多重比較：Tukey HSD 或 Fisher's LSD
- Panel performance：每個 panelist 的 F-value、RV coefficient、test-retest correlation
- 視覺化：spider plot / PCA biplot / MFA

#### B2. Napping / Sorting / Projective mapping

把 sample 在 2D 平面上自由擺位。**統計**：MFA 跨 panelist 整合，輸出 consensus map + RV coefficient。

### C. 消費者測試（Consumer / Affective tests）

#### C1. 9-point hedonic

```json
{
  "type": "hedonic_9pt",
  "per_sample": true,
  "config": {
    "labels": [
      "Dislike extremely","Dislike very much","Dislike moderately","Dislike slightly",
      "Neither like nor dislike",
      "Like slightly","Like moderately","Like very much","Like extremely"
    ],
    "show_numbers": false,
    "modality_specific": false
  }
}
```

**RESPONSE_VALUE**：`value_type = 'integer'`，1-9。當 interval scale 已是業界慣例。

**統計**：mean ± SD、ANOVA + post-hoc、Penalty analysis（配 JAR）、MDPREF、PREFMAP。

#### C2. CATA（Check-All-That-Apply）

每個選項背後綁一個 `attribute_id`。**RESPONSE_VALUE**：被勾的選項各產生一筆
`value_type='boolean'`、`bool_value=true`、attribute_id 跟 option_id 都填。沒勾的不存。

**統計**：frequency table、Cochran's Q test per attribute、Correspondence analysis、CATA penalty-lift。

#### C3. JAR（Just-About-Right）— 重頭戲

**Penalty analysis** —— 把 JAR 折成 too little / JAR / too much 三組，
計算非 JAR 組相對 JAR 組的 mean liking drop，乘以該組的 frequency proportion，
得 penalty (mean drop) × penalty (% impact)。視覺化用 4-quadrant map。

必須在同一個 session 有 hedonic + JAR，分析模組要 join `responses` on `session_id, serving_id`。

#### C4. RATA（Rate-All-That-Apply）

CATA 的進階：勾選後還要在 1-N 強度 scale 打分。
**RESPONSE_VALUE**：每個被勾的選項產生一筆 `value_type='integer'`，integer_value = 強度分數。

#### C5. Purchase intent

```json
{
  "type": "category",
  "per_sample": false,
  "config": {
    "options": ["Definitely would not buy","Probably would not","Might or might not","Probably would","Definitely would buy"],
    "single_select": true
  }
}
```

**統計**：top-2-box / bottom-2-box 比例 + chi-square。

### D. 時序型方法（Temporal methods）

#### D1. TDS（Temporal Dominance of Sensations）

```json
{
  "type": "tds",
  "per_sample": true,
  "config": {
    "duration_ms": 60000,
    "attribute_pool": [
      {"attribute_id":"uuid_sweet","label":"Sweet"},
      {"attribute_id":"uuid_bitter","label":"Bitter"},
      {"attribute_id":"uuid_creamy","label":"Creamy"}
    ],
    "allow_none": true,
    "randomize_button_layout_per_panelist": true,
    "stop_button_required": true,
    "intensity_capture": false
  }
}
```

**RESPONSE_VALUE**：一筆 `value_type='timeseries_ref'`，TIMESERIES_POINT 掛在底下：

```
(response_value_id, t_ms, attribute_id, event,        intensity)
(rv1,                  0,  uuid_sweet, 'start',       null)
(rv1,                350, uuid_sweet, 'dominant',    null)
(rv1,               1820, uuid_bitter,'dominant',    null)
(rv1,               4500, null,        'dominant',    null)
(rv1,              60000, null,        'stop',        null)
```

**統計**：
- Dominance curves（每個 attribute 在每時間點被選為 dominant 的 panelist 比例）
- Significance bands（chance level + binomial confidence band）
- TDS difference curves（兩 sample 同 attribute 的 dominance proportion 差）

#### D2. TI（Time-Intensity）

針對單一指定 attribute，受試者在時間軸上**連續調整強度**。

```json
{
  "type": "ti",
  "per_sample": true,
  "attribute_id": "uuid_of_bitterness",
  "config": {
    "duration_ms": 90000,
    "intensity_scale": {"min": 0, "max": 100, "step": 1},
    "sampling_rate_hz": 10,
    "start_trigger": "panelist_first_input",
    "early_stop_allowed": true
  }
}
```

10 Hz × 90 秒 = 每個 (panelist, sample) 900 點。50 人 × 5 sample = 22.5 萬點/研究。

**統計**：每條 TI curve 萃取 Imax、Tmax、AUC、T_extinction、onset rate、decay rate，
然後對這些參數做跨樣本 ANOVA。

### E. 排序（Ranking）

```json
{
  "type": "rank",
  "per_sample": false,
  "config": {
    "samples": ["uuid_A","uuid_B","uuid_C","uuid_D"],
    "criterion": "overall_liking",
    "ties_allowed": false,
    "display": "drag_to_reorder"
  }
}
```

`value_type='json'`，json_value 存 `{"ranks":[{"blind_code":"357","rank":1},...]}`。

**統計**：Friedman test + post-hoc Nemenyi 或 Conover。

### 對照表

| Family | Method | question.type | response_value | Statistics |
|---|---|---|---|---|
| Discrim | Triangle | `triangle` | `text` blind code | Binomial vs 1/3; Thurstonian d′ (triangle table) |
| Discrim | Duo-Trio | `duo_trio` | `text` blind code | Binomial vs 1/2; d′ (duo-trio table) |
| Discrim | Tetrad | `tetrad` | `json` two groups | Binomial vs 1/3; d′ (tetrad table, higher power) |
| Discrim | 2-AFC / 3-AFC | `two_afc` / `three_afc` | `text` blind code | Binomial vs 1/2 or 1/3; directional d′ |
| Discrim | Paired comparison | `paired_comparison` | `text` blind code | Single: binomial. Round-robin: Bradley-Terry, Thurstone V |
| Descript | QDA / Spectrum ballot | `line_scale` × N attrs | `numeric` + attribute_id | Mixed ANOVA, Tukey HSD, spider plot, PCA, MFA |
| Descript | Napping / Projective | `json` | `json` coords | MFA consensus map, RV coefficient |
| Consumer | 9-point hedonic | `hedonic_9pt` | `integer` 1–9 | ANOVA, MDPREF, PREFMAP, top-2-box |
| Consumer | CATA | `cata` | `boolean` × N selected | Cochran's Q, correspondence analysis, penalty-lift |
| Consumer | JAR | `jar` | `integer` 1–5 | Penalty analysis (mean drop × % impact) |
| Consumer | RATA | `rata` | `integer` × N selected | Mean intensity, Friedman, correspondence analysis |
| Consumer | Purchase intent | `category` | `integer` index | Top-2-box %, chi-square |
| Temporal | TDS | `tds` | `timeseries_ref` + events | Dominance curves, significance bands, difference curves |
| Temporal | TI | `ti` | `timeseries_ref` + intensity samples | Imax, Tmax, AUC, onset/decay rates → ANOVA |
| Other | Ranking | `rank` | `json` rank list | Friedman + Nemenyi / Conover post-hoc |

### 未列入 MVP 但要記著

- 辨別擴充：A-Not-A、Same-Different、R-index ranking
- 描述進階：Free Choice Profiling（GPA）、Flash Profiling、Pivot Profile
- 消費者擴充：Best-Worst Scaling（MaxDiff）、Conjoint
- 時序擴充：TCATA（Temporal CATA）
- Operational：Hall test / CLT（不是 question type，是 deployment mode）

---
## 6. REST API 規格
### 全域慣例

| 項目 | 規格 |
|---|---|
| Base URL | `/api/v1` |
| Auth | `Authorization: Bearer <jwt>` for staff; `X-Session-Token: <token>` for panelist run-time |
| Content-Type | `application/json`（file upload 用 `multipart/form-data`） |
| Tenancy | `X-Organization-Id: <uuid>` header |
| Idempotency | 寫入端點接受 `Idempotency-Key: <client-uuid>` header |
| Timestamps | ISO 8601 UTC |
| Errors | RFC 7807 Problem Details |
| Rate limit | staff 600 req/min，panelist run-time 120 req/min |

### 標準錯誤碼

| HTTP | 用途 |
|---|---|
| 400 | 請求格式錯 |
| 401 | 沒帶 token 或 token 過期 |
| 403 | 帶了 token 但沒權限 |
| 404 | Resource 不存在或不屬於該 org |
| 409 | 業務規則衝突 |
| 410 | Deployment 已 closed |
| 422 | Schema 驗證失敗 |
| 423 | Resource locked |
| 429 | Rate limit |
| 500 | 伺服器內部錯 |

### 1. Auth & Organization

```
POST   /auth/login
POST   /auth/refresh
POST   /auth/logout
POST   /auth/sso/callback
GET    /auth/me

GET    /organizations
GET    /organizations/{org_id}
POST   /organizations/{org_id}/members
PATCH  /organizations/{org_id}/members/{user_id}
DELETE /organizations/{org_id}/members/{user_id}
```

JWT claims：`{sub: user_id, org: org_id, role, exp, iat, jti}`。
切 org 要重新 issue token 帶新 `org` claim。

### 2. Lexicon / Attribute / Product / Sample

```
GET    /lexicons
POST   /lexicons
GET    /lexicons/{id}
PATCH  /lexicons/{id}
DELETE /lexicons/{id}
POST   /lexicons/{id}/publish
POST   /lexicons/{id}/clone

GET    /attributes
POST   /attributes
GET    /attributes/{id}
PATCH  /attributes/{id}
POST   /attributes/{id}/lexicons
DELETE /attributes/{id}/lexicons/{lexicon_id}

GET    /products
POST   /products
GET    /products/{id}
PATCH  /products/{id}

GET    /products/{product_id}/samples
POST   /products/{product_id}/samples
GET    /samples/{id}
PATCH  /samples/{id}
```

### 3. Study 生命週期

#### 3.1 Study

```
GET    /studies
POST   /studies          {code, title, method, owner_id, description}
GET    /studies/{id}
PATCH  /studies/{id}
DELETE /studies/{id}
```

建立 study **自動產一個 version_no=1 的 draft**。

#### 3.2 Study Version

```
GET    /studies/{study_id}/versions
POST   /studies/{study_id}/versions     {from_version_no, notes}    # clone
GET    /studies/{study_id}/versions/{v}
PATCH  /studies/{study_id}/versions/{v}                              # 只能改 notes（draft）

POST   /studies/{study_id}/versions/{v}/lock         # draft → locked
POST   /studies/{study_id}/versions/{v}/archive      # locked → archived

GET    /studies/{study_id}/versions/{v}/preview      # panelist 視角預覽
```

Lock 是寫入路徑的關鍵 chokepoint—**所有業務驗證在這裡跑一次**：
- 每個 question 的 `config` 對 question_type 用 JSON Schema 驗證
- per_sample question 必須有 `study_samples`
- discrimination test 必須有 design_matrix
- descriptive ballot 的 attribute 必須在某個 lexicon 裡
- TDS 的 attribute_pool 必須全部存在於 study_attributes

#### 3.3 Questions / Options / Study attributes / Study samples

只在 draft 版本可寫；locked 後全部 403/423。

```
GET    /studies/{study_id}/versions/{v}/questions
POST   /studies/{study_id}/versions/{v}/questions
PATCH  /studies/{study_id}/versions/{v}/questions/{qid}
DELETE /studies/{study_id}/versions/{v}/questions/{qid}
POST   /studies/{study_id}/versions/{v}/questions/reorder

GET    /studies/{study_id}/versions/{v}/questions/{qid}/options
POST   /studies/{study_id}/versions/{v}/questions/{qid}/options
PATCH  /studies/{study_id}/versions/{v}/questions/{qid}/options/{oid}
DELETE /studies/{study_id}/versions/{v}/questions/{qid}/options/{oid}

GET    /studies/{study_id}/versions/{v}/attributes
POST   /studies/{study_id}/versions/{v}/attributes
DELETE /studies/{study_id}/versions/{v}/attributes/{study_attr_id}

GET    /studies/{study_id}/versions/{v}/samples
POST   /studies/{study_id}/versions/{v}/samples
PATCH  /studies/{study_id}/versions/{v}/samples/{study_sample_id}
DELETE /studies/{study_id}/versions/{v}/samples/{study_sample_id}
```

#### 3.4 Design matrix

```
GET    /studies/{study_id}/versions/{v}/design-matrices
POST   /studies/{study_id}/versions/{v}/design-matrices
DELETE /studies/{study_id}/versions/{v}/design-matrices/{id}
POST   /studies/{study_id}/versions/{v}/design-matrices/{id}/preview
```

Design matrix 計算必須 deterministic：同樣 parameters + seed 必須產同樣的 assignment_table。

#### 3.5 Deployment

```
GET    /deployments
POST   /studies/{study_id}/versions/{v}/deployments
GET    /deployments/{id}
PATCH  /deployments/{id}                       # 只能改 name, target_n, closes_at

POST   /deployments/{id}/open                  # scheduled → open
POST   /deployments/{id}/close                 # open → closed
POST   /deployments/{id}/cancel

GET    /deployments/{id}/progress
GET    /deployments/{id}/access-link
```

### 4. Panel & Panelist

```
GET    /panels
POST   /panels
GET    /panels/{id}
PATCH  /panels/{id}

GET    /panels/{id}/members
POST   /panels/{id}/members
PATCH  /panels/{id}/members/{membership_id}
DELETE /panels/{id}/members/{membership_id}

GET    /panelists
POST   /panelists
GET    /panelists/{id}
PATCH  /panelists/{id}
DELETE /panelists/{id}                         # soft delete

POST   /panelists/bulk-import
GET    /panelists/imports/{job_id}

GET    /panelists/{id}/history
GET    /panelists/{id}/performance

POST   /panelists/{id}/anonymize               # GDPR right-to-be-forgotten
```

Anonymize 不能 hard delete（response 還在跑分析）。
把 email/contact/demographics 改成 hash 或 redacted 字串。

### 5. Schedule & Notification

```
GET    /deployments/{id}/schedule-slots
POST   /deployments/{id}/schedule-slots
PATCH  /schedule-slots/{id}
DELETE /schedule-slots/{id}

POST   /deployments/{id}/schedule-slots/bulk
POST   /deployments/{id}/auto-schedule

GET    /notifications
POST   /notifications
POST   /notifications/{id}/cancel
POST   /notifications/templates/{key}/send
```

Schedule 衝突由 DB 端 GiST exclusion constraint 擋。
API 收到 23P01 轉成 409 含 conflicting_slot_id + range。

### 6. Field Run-time（panelist 端，獨立認證機制）

#### 6.1 Session 啟動

```
POST   /run/sessions
       Headers: X-Deployment-Token (online) OR X-Booth-Token (booth)
       Body: { panelist_id, consent_version, client_info }

       → 201
       { session_id, session_token, expires_at, questionnaire }
```

`session_token` 是 short-lived JWT 或 opaque token（claims: session_id, deployment_id, panelist_id, exp）。

#### 6.2 提交回應

```
POST   /run/sessions/{session_id}/responses
       Headers: X-Session-Token
       Body:
         { question_id, serving_id, duration_ms,
           values: [{attribute_id, value_type, numeric_value/...}],
           responded_at }
       → 201 {response_id, accepted}
       → 409  duplicate
       → 410  deployment closed
       → 422  value 型別跟 question.type 對不上

POST   /run/sessions/{session_id}/responses/batch
       → 207 Multi-Status
```

#### 6.3 TDS/TI 時序資料上傳

```
POST   /run/sessions/{session_id}/timeseries
       Body:
         { response_value_id,
           points: [{t_ms, attribute_id, event, intensity}] }
       → 201 {accepted_count}
       → 413 Payload Too Large — 超過 10000 點 / call
```

#### 6.4 Session 完成

```
POST   /run/sessions/{session_id}/complete    # 200 / 409 if missing required
POST   /run/sessions/{session_id}/abandon
GET    /run/sessions/{session_id}             # 重連時用
```

### 7. Analytics（Job resource，非同步）

```
POST   /analyses                  → 202 {analysis_id, status: queued}
GET    /analyses/{id}             → status, progress, result_url, error
GET    /analyses/{id}/result      → 完整 JSON 結果
DELETE /analyses/{id}

GET    /analyses
```

支援的 method：

| method | 適用 |
|---|---|
| `descriptive_stats` | 任何 numeric/integer |
| `anova_mixed` | descriptive |
| `binomial_discrimination` | discrimination |
| `dprime_thurstonian` | discrimination |
| `cata_cochran` | CATA |
| `correspondence_analysis` | CATA, RATA |
| `jar_penalty` | JAR + hedonic |
| `pca` | descriptive |
| `mfa` | multi-block |
| `tds_dominance_curves` | TDS |
| `ti_parameters` | TI |
| `friedman_rank` | rank |
| `bradley_terry` | paired comparison round-robin |
| `preference_mapping` | consumer + descriptive |

Result 格式統一：tables + figures（Vega-Lite spec，不回傳已 render 的 PNG）+ diagnostics。
匯出 PDF 才在 server-side 把 Vega spec render 成圖片。

### 8. Exports

```
POST   /exports          {type: csv|xlsx|pdf, resource, resource_id, options}
                         → 202 {export_id, status: queued}
GET    /exports/{id}     → status, download_url, expires_at

GET    /report-templates
POST   /report-templates    # admin only
```

---
## 7. OpenAPI YAML 骨架
骨架 12 個展開的 endpoints + 27 個 schemas（其他 80+ endpoints 照 pattern 加）：

```yaml
openapi: 3.1.0
info:
  title: Sensory & Consumer Research Platform API
  version: 0.1.0
  description: |
    Internal REST API for sensory research lifecycle:
    designing studies, deploying, collecting responses, analyzing.

    See /docs for narrative spec; this file is the machine-readable surface.
  contact: { name: Platform Team, email: platform@internal }

servers:
  - url: https://api.sensory.internal/api/v1
    description: Production
  - url: https://api-staging.sensory.internal/api/v1
    description: Staging

security:
  - bearerAuth: []

# =============================================================================
# Tags — group endpoints in Swagger UI
# =============================================================================
tags:
  - { name: Auth,        description: Login, refresh, SSO }
  - { name: Org,         description: Organizations and members }
  - { name: Lexicons,    description: Reusable attribute vocabularies }
  - { name: Attributes,  description: Sensory descriptors }
  - { name: Products,    description: Products and samples }
  - { name: Studies,     description: Study container }
  - { name: Versions,    description: Study versions (immutable when locked) }
  - { name: Questions,   description: Questionnaire structure }
  - { name: Design,      description: Experimental design matrices }
  - { name: Deployments, description: Deploying locked versions }
  - { name: Panels,      description: Panel and panelist management }
  - { name: Schedule,    description: Slot scheduling }
  - { name: Notifications, description: Email / SMS / push }
  - { name: Run,         description: Run-time panelist API }
  - { name: Analytics,   description: Async analysis jobs }
  - { name: Exports,     description: CSV / XLSX / PDF exports }

# =============================================================================
# Components
# =============================================================================
components:
  securitySchemes:
    bearerAuth:
      type: http
      scheme: bearer
      bearerFormat: JWT
    sessionToken:
      type: apiKey
      in: header
      name: X-Session-Token
    deploymentToken:
      type: apiKey
      in: header
      name: X-Deployment-Token

  parameters:
    OrgHeader:
      name: X-Organization-Id
      in: header
      required: true
      schema: { type: string, format: uuid }
    IdempotencyHeader:
      name: Idempotency-Key
      in: header
      required: false
      schema: { type: string }
    CursorParam:
      name: cursor
      in: query
      schema: { type: string }
    LimitParam:
      name: limit
      in: query
      schema: { type: integer, minimum: 1, maximum: 200, default: 50 }

  responses:
    Problem:
      description: RFC 7807 problem details
      content:
        application/problem+json:
          schema: { $ref: '#/components/schemas/Problem' }
    Unauthorized:
      description: Missing or invalid token
      content:
        application/problem+json:
          schema: { $ref: '#/components/schemas/Problem' }
    Forbidden:
      description: Token valid but no permission
      content:
        application/problem+json:
          schema: { $ref: '#/components/schemas/Problem' }
    NotFound:
      description: Resource not found in this org
      content:
        application/problem+json:
          schema: { $ref: '#/components/schemas/Problem' }
    Conflict:
      description: Business-rule conflict
      content:
        application/problem+json:
          schema: { $ref: '#/components/schemas/Problem' }
    Locked:
      description: Resource is locked (study version)
      content:
        application/problem+json:
          schema: { $ref: '#/components/schemas/Problem' }
    Validation:
      description: Request schema validation failed
      content:
        application/problem+json:
          schema: { $ref: '#/components/schemas/Problem' }

  schemas:

    # ---------- Common ----------
    Problem:
      type: object
      required: [type, title, status]
      properties:
        type:     { type: string, format: uri }
        title:    { type: string }
        status:   { type: integer }
        detail:   { type: string }
        instance: { type: string }
        errors:
          type: array
          items:
            type: object
            properties:
              path:    { type: string }
              code:    { type: string }
              message: { type: string }

    Page:
      type: object
      required: [items, page]
      properties:
        items:
          type: array
          items: {}
        page:
          type: object
          properties:
            next_cursor: { type: string, nullable: true }
            has_more:    { type: boolean }

    UUID: { type: string, format: uuid }
    Timestamp: { type: string, format: date-time }

    # ---------- Auth ----------
    LoginRequest:
      type: object
      required: [email, password]
      properties:
        email:    { type: string, format: email }
        password: { type: string, format: password }

    AuthResponse:
      type: object
      required: [access_token, token_type, expires_in, user]
      properties:
        access_token:  { type: string }
        token_type:    { type: string, enum: [Bearer] }
        expires_in:    { type: integer }
        refresh_token: { type: string }
        user:          { $ref: '#/components/schemas/User' }

    User:
      type: object
      required: [id, email, full_name, role]
      properties:
        id:        { $ref: '#/components/schemas/UUID' }
        email:     { type: string, format: email }
        full_name: { type: string }
        role:
          type: string
          enum: [admin, researcher, panel_manager, panelist, viewer]
        locale:    { type: string }
        organizations:
          type: array
          items: { $ref: '#/components/schemas/OrgSummary' }

    OrgSummary:
      type: object
      properties:
        id:   { $ref: '#/components/schemas/UUID' }
        name: { type: string }
        slug: { type: string }
        role: { type: string }

    # ---------- Study ----------
    StudyMethod:
      type: string
      enum: [discrimination, descriptive, consumer, tds, ti, mixed]

    StudyVersionStatus:
      type: string
      enum: [draft, locked, archived]

    Study:
      type: object
      required: [id, code, title, method, owner_id]
      properties:
        id:          { $ref: '#/components/schemas/UUID' }
        code:        { type: string }
        title:       { type: string }
        description: { type: string }
        method:      { $ref: '#/components/schemas/StudyMethod' }
        owner_id:    { $ref: '#/components/schemas/UUID' }
        versions:
          type: array
          items: { $ref: '#/components/schemas/StudyVersionSummary' }
        created_at:  { $ref: '#/components/schemas/Timestamp' }
        updated_at:  { $ref: '#/components/schemas/Timestamp' }

    StudyCreateRequest:
      type: object
      required: [code, title, method]
      properties:
        code:        { type: string, pattern: '^[A-Z0-9_-]+$' }
        title:       { type: string }
        description: { type: string }
        method:      { $ref: '#/components/schemas/StudyMethod' }
        owner_id:    { $ref: '#/components/schemas/UUID' }

    StudyVersionSummary:
      type: object
      properties:
        id:         { $ref: '#/components/schemas/UUID' }
        version_no: { type: integer }
        status:     { $ref: '#/components/schemas/StudyVersionStatus' }
        locked_at:  { $ref: '#/components/schemas/Timestamp' }

    StudyVersion:
      allOf:
        - $ref: '#/components/schemas/StudyVersionSummary'
        - type: object
          properties:
            study_id:        { $ref: '#/components/schemas/UUID' }
            notes:           { type: string }
            schema_snapshot: { type: object, additionalProperties: true }
            questions:
              type: array
              items: { $ref: '#/components/schemas/Question' }

    # ---------- Question ----------
    QuestionType:
      type: string
      enum:
        - line_scale
        - category
        - cata
        - rata
        - jar
        - hedonic_9pt
        - hedonic_face
        - rank
        - tds
        - ti
        - free_text
        - demographic
        - triangle
        - duo_trio
        - tetrad
        - paired_comparison
        - two_afc
        - three_afc

    Question:
      type: object
      required: [id, type, order_no, prompt]
      properties:
        id:           { $ref: '#/components/schemas/UUID' }
        type:         { $ref: '#/components/schemas/QuestionType' }
        order_no:     { type: integer }
        code:         { type: string }
        prompt:       { type: string }
        config:       { type: object, additionalProperties: true }
        attribute_id: { $ref: '#/components/schemas/UUID' }
        per_sample:   { type: boolean }
        is_required:  { type: boolean }
        options:
          type: array
          items: { $ref: '#/components/schemas/QuestionOption' }

    QuestionOption:
      type: object
      properties:
        id:           { $ref: '#/components/schemas/UUID' }
        order_no:     { type: integer }
        label:        { type: string }
        value:        { type: string }
        attribute_id: { $ref: '#/components/schemas/UUID' }

    # ---------- Deployment ----------
    DeploymentMode:    { type: string, enum: [in_booth, online, hybrid] }
    DeploymentStatus:  { type: string, enum: [scheduled, open, closed, cancelled] }

    Deployment:
      type: object
      required: [id, study_version_id, name, mode, opens_at, closes_at, status]
      properties:
        id:               { $ref: '#/components/schemas/UUID' }
        study_version_id: { $ref: '#/components/schemas/UUID' }
        name:             { type: string }
        mode:             { $ref: '#/components/schemas/DeploymentMode' }
        status:           { $ref: '#/components/schemas/DeploymentStatus' }
        opens_at:         { $ref: '#/components/schemas/Timestamp' }
        closes_at:        { $ref: '#/components/schemas/Timestamp' }
        target_n:         { type: integer }
        access_token:     { type: string, nullable: true }
        config:           { type: object, additionalProperties: true }

    # ---------- Run-time ----------
    SessionStartRequest:
      type: object
      required: [panelist_id]
      properties:
        panelist_id:      { $ref: '#/components/schemas/UUID' }
        consent_version:  { type: string }
        client_info:      { type: object, additionalProperties: true }

    SessionStartResponse:
      type: object
      required: [session_id, session_token, expires_at, questionnaire]
      properties:
        session_id:     { $ref: '#/components/schemas/UUID' }
        session_token:  { type: string }
        expires_at:     { $ref: '#/components/schemas/Timestamp' }
        questionnaire:  { type: object, additionalProperties: true }

    ResponseSubmit:
      type: object
      required: [question_id, values]
      properties:
        question_id:  { $ref: '#/components/schemas/UUID' }
        serving_id:   { $ref: '#/components/schemas/UUID' }
        duration_ms:  { type: integer }
        responded_at: { $ref: '#/components/schemas/Timestamp' }
        values:
          type: array
          items: { $ref: '#/components/schemas/ResponseValue' }

    ResponseValue:
      type: object
      required: [value_type]
      properties:
        attribute_id:  { $ref: '#/components/schemas/UUID' }
        option_id:     { $ref: '#/components/schemas/UUID' }
        value_type:    { type: string, enum: [numeric, integer, text, boolean, json, timeseries_ref] }
        numeric_value: { type: number }
        integer_value: { type: integer }
        text_value:    { type: string }
        bool_value:    { type: boolean }
        json_value:    { type: object, additionalProperties: true }

    TimeseriesBatch:
      type: object
      required: [response_value_id, points]
      properties:
        response_value_id: { $ref: '#/components/schemas/UUID' }
        points:
          type: array
          maxItems: 10000
          items:
            type: object
            required: [t_ms]
            properties:
              t_ms:         { type: integer }
              attribute_id: { $ref: '#/components/schemas/UUID' }
              event:        { type: string, enum: [start, dominant, stop] }
              intensity:    { type: number }

    # ---------- Analytics ----------
    AnalysisRequest:
      type: object
      required: [study_version_id, method, parameters]
      properties:
        study_version_id: { $ref: '#/components/schemas/UUID' }
        method:
          type: string
          enum:
            - descriptive_stats
            - anova_mixed
            - binomial_discrimination
            - dprime_thurstonian
            - cata_cochran
            - correspondence_analysis
            - jar_penalty
            - pca
            - mfa
            - tds_dominance_curves
            - ti_parameters
            - friedman_rank
            - bradley_terry
            - preference_mapping
        parameters: { type: object, additionalProperties: true }

    Analysis:
      type: object
      properties:
        id:           { $ref: '#/components/schemas/UUID' }
        status:       { type: string, enum: [queued, running, completed, failed] }
        progress:     { type: number, minimum: 0, maximum: 1 }
        method:       { type: string }
        result_url:   { type: string, format: uri }
        error:        { $ref: '#/components/schemas/Problem' }
        computed_at:  { $ref: '#/components/schemas/Timestamp' }

# =============================================================================
# Paths — abbreviated. Full surface in narrative spec.
# Only the most-used endpoints are spelled out here as templates.
# =============================================================================
paths:

  /auth/login:
    post:
      tags: [Auth]
      security: []
      summary: Email + password login
      requestBody:
        required: true
        content:
          application/json:
            schema: { $ref: '#/components/schemas/LoginRequest' }
      responses:
        '200':
          description: OK
          content:
            application/json:
              schema: { $ref: '#/components/schemas/AuthResponse' }
        '401': { $ref: '#/components/responses/Unauthorized' }

  /auth/me:
    get:
      tags: [Auth]
      summary: Current user + memberships
      responses:
        '200':
          description: OK
          content:
            application/json:
              schema: { $ref: '#/components/schemas/User' }
        '401': { $ref: '#/components/responses/Unauthorized' }

  /studies:
    parameters:
      - $ref: '#/components/parameters/OrgHeader'
    get:
      tags: [Studies]
      summary: List studies in org
      parameters:
        - $ref: '#/components/parameters/CursorParam'
        - $ref: '#/components/parameters/LimitParam'
        - { name: method, in: query, schema: { $ref: '#/components/schemas/StudyMethod' } }
        - { name: q, in: query, schema: { type: string } }
      responses:
        '200':
          description: OK
          content:
            application/json:
              schema: { $ref: '#/components/schemas/Page' }
    post:
      tags: [Studies]
      summary: Create study (auto-creates draft version 1)
      parameters:
        - $ref: '#/components/parameters/IdempotencyHeader'
      requestBody:
        required: true
        content:
          application/json:
            schema: { $ref: '#/components/schemas/StudyCreateRequest' }
      responses:
        '201':
          description: Created
          content:
            application/json:
              schema: { $ref: '#/components/schemas/Study' }
        '422': { $ref: '#/components/responses/Validation' }

  /studies/{study_id}:
    parameters:
      - $ref: '#/components/parameters/OrgHeader'
      - { name: study_id, in: path, required: true, schema: { $ref: '#/components/schemas/UUID' } }
    get:
      tags: [Studies]
      responses:
        '200':
          description: OK
          content:
            application/json:
              schema: { $ref: '#/components/schemas/Study' }
        '404': { $ref: '#/components/responses/NotFound' }

  /studies/{study_id}/versions/{version_no}/lock:
    parameters:
      - $ref: '#/components/parameters/OrgHeader'
      - { name: study_id,   in: path, required: true, schema: { $ref: '#/components/schemas/UUID' } }
      - { name: version_no, in: path, required: true, schema: { type: integer } }
    post:
      tags: [Versions]
      summary: Lock a draft version — runs full validation
      responses:
        '200':
          description: Locked
          content:
            application/json:
              schema: { $ref: '#/components/schemas/StudyVersion' }
        '422': { $ref: '#/components/responses/Validation' }
        '423': { $ref: '#/components/responses/Locked' }

  /studies/{study_id}/versions/{version_no}/deployments:
    parameters:
      - $ref: '#/components/parameters/OrgHeader'
      - { name: study_id,   in: path, required: true, schema: { $ref: '#/components/schemas/UUID' } }
      - { name: version_no, in: path, required: true, schema: { type: integer } }
    post:
      tags: [Deployments]
      summary: Create deployment for a locked version
      requestBody:
        required: true
        content:
          application/json:
            schema: { $ref: '#/components/schemas/Deployment' }
      responses:
        '201':
          description: Created
          content:
            application/json:
              schema: { $ref: '#/components/schemas/Deployment' }
        '409': { $ref: '#/components/responses/Conflict' }

  /run/sessions:
    post:
      tags: [Run]
      security:
        - deploymentToken: []
      summary: Start a panelist session
      requestBody:
        required: true
        content:
          application/json:
            schema: { $ref: '#/components/schemas/SessionStartRequest' }
      responses:
        '201':
          description: Session created
          content:
            application/json:
              schema: { $ref: '#/components/schemas/SessionStartResponse' }
        '410':
          description: Deployment closed
          content:
            application/problem+json:
              schema: { $ref: '#/components/schemas/Problem' }

  /run/sessions/{session_id}/responses:
    parameters:
      - { name: session_id, in: path, required: true, schema: { $ref: '#/components/schemas/UUID' } }
    post:
      tags: [Run]
      security:
        - sessionToken: []
      summary: Submit a single response
      parameters:
        - $ref: '#/components/parameters/IdempotencyHeader'
      requestBody:
        required: true
        content:
          application/json:
            schema: { $ref: '#/components/schemas/ResponseSubmit' }
      responses:
        '201':
          description: Accepted
          content:
            application/json:
              schema:
                type: object
                properties:
                  response_id: { $ref: '#/components/schemas/UUID' }
                  accepted:    { type: boolean }
        '409': { $ref: '#/components/responses/Conflict' }
        '410':
          description: Deployment closed
          content:
            application/problem+json:
              schema: { $ref: '#/components/schemas/Problem' }
        '422': { $ref: '#/components/responses/Validation' }

  /run/sessions/{session_id}/timeseries:
    parameters:
      - { name: session_id, in: path, required: true, schema: { $ref: '#/components/schemas/UUID' } }
    post:
      tags: [Run]
      security:
        - sessionToken: []
      summary: Batch upload TDS / TI time-series points
      requestBody:
        required: true
        content:
          application/json:
            schema: { $ref: '#/components/schemas/TimeseriesBatch' }
      responses:
        '201':
          description: Accepted
          content:
            application/json:
              schema:
                type: object
                properties:
                  accepted_count: { type: integer }
        '413':
          description: Payload too large — max 10000 points per call
          content:
            application/problem+json:
              schema: { $ref: '#/components/schemas/Problem' }

  /analyses:
    parameters:
      - $ref: '#/components/parameters/OrgHeader'
    post:
      tags: [Analytics]
      summary: Submit an analysis job
      requestBody:
        required: true
        content:
          application/json:
            schema: { $ref: '#/components/schemas/AnalysisRequest' }
      responses:
        '202':
          description: Queued
          content:
            application/json:
              schema: { $ref: '#/components/schemas/Analysis' }

  /analyses/{id}:
    parameters:
      - $ref: '#/components/parameters/OrgHeader'
      - { name: id, in: path, required: true, schema: { $ref: '#/components/schemas/UUID' } }
    get:
      tags: [Analytics]
      summary: Get analysis status / result url
      responses:
        '200':
          description: OK
          content:
            application/json:
              schema: { $ref: '#/components/schemas/Analysis' }
        '404': { $ref: '#/components/responses/NotFound' }
```

---
## 8. 權限矩陣 & RLS
### Role × Resource 權限矩陣

| Resource | admin | researcher | panel_manager | viewer | panelist (run-time) |
|---|---|---|---|---|---|
| organizations | RWDO | R | R | R | — |
| users / members | RWDO | R | R | — | — |
| lexicons | RWDO | RW | R | R | — |
| attributes | RWDO | RW | R | R | — |
| products / samples | RWDO | RW | R | R | — |
| studies (own) | RWDO | RWD | R | R | — |
| studies (others') | RWDO | R | R | R | — |
| study_versions: edit draft | RWD | RWD | — | — | — |
| study_versions: lock | W | W | — | — | — |
| deployments: create | W | W | — | — | — |
| deployments: open/close | W | W | W | — | — |
| panels / memberships | RWDO | R | RWD | R | — |
| panelists (PII) | RWDO | R (masked) | RWD | R (masked) | R own |
| schedule slots | RWDO | R | RWD | R | R own |
| notifications | RWDO | RW | RW | — | — |
| sessions: create (run) | — | — | — | — | W via token |
| responses: submit | — | — | — | — | W own session |
| sessions: invalidate | W | W | W | — | — |
| responses / results | R | R | R | R | — |
| analyses | RWDO | RWD | R | R | — |
| exports | RWDO | RWD | RWD | RW | — |
| audit log | R | — | — | — | — |

Legend: R = read, RW = +write, RWD = +delete, RWDO = +ownership, — = no access.

### Matrix 補充

**Researcher 看別人 panelist 的 PII 是 masked**——demographics 跟 contact 在 response 層級可用，
但 panelist 列表畫面看到的是 `panelist_039847`、年齡區段、email 只顯示 domain。

**Researcher 只能 lock 自己 owner 的 study version**——W 是有條件的，by-owner 過濾在 RLS 跟
application authz 都要做。

**Panel manager 不能 create study 但可以 open/close deployment**——分工：科學家設計，現場主管管執行。

**Audit log 只有 admin 能讀**。

### Row-Level Security sketch

每個 request 進來後，application 在 transaction 開頭：

```sql
SET LOCAL app.org_id   = '<org_uuid>';
SET LOCAL app.user_id  = '<user_uuid>';
SET LOCAL app.role     = 'researcher';
```

然後對每張帶 org_id 的表開 RLS policy：

```sql
ALTER TABLE studies ENABLE ROW LEVEL SECURITY;

CREATE POLICY studies_tenant_isolation ON studies
  USING (organization_id = current_setting('app.org_id')::uuid);

CREATE POLICY studies_researcher_write ON studies
  FOR UPDATE
  USING (
    organization_id = current_setting('app.org_id')::uuid
    AND (
      current_setting('app.role') IN ('admin')
      OR owner_id = current_setting('app.user_id')::uuid
    )
  );
```

對 run-time 的 panelist token，set 不同 GUC：

```sql
SET LOCAL app.session_id     = '<session_uuid>';
SET LOCAL app.panelist_id    = '<panelist_uuid>';
SET LOCAL app.deployment_id  = '<deployment_uuid>';
SET LOCAL app.role           = 'panelist';
```

對 responses 寫入：

```sql
CREATE POLICY responses_panelist_write ON responses
  FOR INSERT
  WITH CHECK (
    current_setting('app.role') = 'panelist'
    AND session_id = current_setting('app.session_id')::uuid
  );
```

---
## 9. 系統架構與部署
### 拓撲（VM / docker-compose + 10+ 並發）

```
Clients (3 SPAs)
├── Researcher portal (React)
├── Panelist runner (React, light)
└── Booth tablet (PWA, offline-capable)
        │
        ▼
nginx (TLS, static, reverse proxy)
        │
        ▼
Application containers
├── api (modular monolith, FastAPI, uvicorn × 4)
│     Modules: identity · studies · deployments · runtime
│              · panels · schedule · notifications · analytics · exports
└── worker (same codebase, RQ workers)
      Queues: analysis · exports · notifications
        │
        ▼
Stateful services
├── PostgreSQL 15 (primary + WAL backup)
├── Redis (job queue + cache + session tokens)
├── MinIO (S3-compatible object storage)
└── SMTP relay (external: SendGrid / Postmark)
```

### 為什麼選 Modular Monolith

**Microservices 的代價**：
- 分散式事務：「鎖定研究」要同時更新 study_versions.status、寫 audit_log、計算 schema_snapshot。
  Monolith 一個 DB transaction 解決。微服務要 Saga 或 outbox pattern。
- 本地開發：1 個 service + PG + Redis 是 30 秒啟動。5 個 service + 5 DB + Kafka 是 5 分鐘起跳。
- Team 規模：Microservices sweet spot 是服務數量 ≈ 團隊數量。

**但 analytics 跟 main API 不能共用 process**：一個分析跑 30 秒，期間 Python GIL 卡住，API thread 全部等。
所以拆成 api + worker，**同 codebase 不同 entry point**。

### 元件職責

**api (FastAPI, Python 3.12 + SQLAlchemy 2.0 + Pydantic v2)**
- 同步 HTTP 端點全部在這
- 4 個 uvicorn worker process，每 process 內部 asyncio
- 模組邊界靠目錄結構 + import-linter 強制

**worker (RQ + Redis)**
- analysis queue：concurrency = CPU/2，jobs 30s-5min
- exports queue：concurrency = 2，PDF 渲染 5-30s
- notifications queue：concurrency = 10，純 I/O 等 SMTP

**Scheduled jobs**：用 RQ-scheduler 或 APScheduler。不要 cron。

**PostgreSQL 設定**：
- `wal_level = replica`（從第一天就開）
- 每日 pg_dump 備份 + 連續 WAL archiving 到 object storage
- 32GB RAM 機器設 `shared_buffers = 8GB`
- 前置 PgBouncer transaction-mode pool
- `timeseries_points` 從 day one partition by month（pg_partman 自動）

**Redis**：
- maxmemory 512MB，allkeys-lru
- 每日 RDB snapshot 到 object storage
- **Panelist session token 放 Redis 不放 JWT**——JWT 不能 revoke

**Object storage**：MinIO 自架。10 並發不需要 S3。

**SMTP**：不要自架。SendGrid / Postmark / SES 任一。

### 觀測性（day one 最低配）

1. 結構化 JSON log（structlog）→ stdout → Loki + Grafana
2. /healthz + /readyz endpoints
3. Prometheus metrics（prometheus-fastapi-instrumentator）
4. 暫不上 OpenTelemetry tracing（拆 service 再上）
5. Sentry（self-hosted 或 cloud free tier）

### Request lifecycle 範例（TDS 600 點上傳）

```
1. Panelist tablet finishes 60s TDS, POSTs 600 points
   POST /api/v1/run/sessions/{id}/timeseries
   Headers: X-Session-Token
            │
            ▼
2. nginx: TLS terminate, rate-limit, proxy /api → api:8000
   Adds X-Request-Id, forwards X-Forwarded-For
            │
            ▼
3. api / runtime module
   ① Resolve session_token in Redis → {session, panelist, deployment}
   ② Validate batch (≤10000 pts, t_ms monotonic, attribute_ids in pool)
   ③ Open PG tx, SET LOCAL app.session_id = '...'
            │
            ▼
4. PostgreSQL
   RLS policy checks session_id matches GUC
   COPY timeseries_points (600 rows), commit
   Trigger: enqueue tds_ingest_summary job in Redis
            │
            ├── api: respond 201
            │   {"accepted_count": 600}
            │   Total RTT < 200 ms
            │   Panelist sees "next sample"
            │
            └── worker-analysis (async)
                Picks up job from queue
                Pre-aggregates curve
                Caches in Redis for dashboard
```

**Panelist 看到 "下一個樣品" 的訊號不等 worker**。
API 在 PG COMMIT 之後立刻回 201。Worker 在後台跑彙整。
同步 path 跟非同步 path 用 process 邊界隔開，但 codebase 跟 model 共用。

### 三件 day-one 該做、一件不該做

**該做**：
1. Server-side request tracing（FastAPI middleware 產 X-Request-Id）
2. 資料庫 migration 一律 reversible（Alembic upgrade + downgrade 都要寫）
3. .env.example 進 git，實際 .env 不進

**不該做**：
不要從第一天上 Kubernetes。docker-compose 撐到「兩個 booth 同時跑、30 並發」都夠。

---
## 10. Production docker-compose
16 個 service 的 production baseline：

```yaml
name: sensory-platform

x-app-base: &app-base
  image: sensory/api:${APP_VERSION:-latest}
  restart: unless-stopped
  env_file:
    - .env
  networks: [internal]
  depends_on:
    db:
      condition: service_healthy
    redis:
      condition: service_healthy
  logging:
    driver: json-file
    options: { max-size: "50m", max-file: "5" }

services:

  # ---------------------------------------------------------------------------
  # Edge: nginx serves SPA bundles + reverse-proxies /api
  # ---------------------------------------------------------------------------
  nginx:
    image: nginx:1.27-alpine
    restart: unless-stopped
    ports:
      - "443:443"
      - "80:80"
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/nginx.conf:ro
      - ./nginx/conf.d:/etc/nginx/conf.d:ro
      - spa-portal:/usr/share/nginx/html/portal:ro
      - spa-runner:/usr/share/nginx/html/runner:ro
      - spa-booth:/usr/share/nginx/html/booth:ro
      - certbot-data:/etc/letsencrypt:ro
      - certbot-www:/var/www/certbot:ro
    networks: [internal, edge]
    depends_on: [api]
    healthcheck:
      test: ["CMD", "wget", "-q", "--spider", "http://localhost/healthz"]
      interval: 30s
      timeout: 5s
      retries: 3

  certbot:
    image: certbot/certbot:latest
    restart: unless-stopped
    volumes:
      - certbot-data:/etc/letsencrypt
      - certbot-www:/var/www/certbot
    entrypoint: >
      sh -c "trap exit TERM;
             while :; do certbot renew --webroot -w /var/www/certbot;
                         sleep 12h & wait $${!}; done"

  # ---------------------------------------------------------------------------
  # Application
  # ---------------------------------------------------------------------------
  api:
    <<: *app-base
    command: >
      uvicorn api.main:app
        --host 0.0.0.0 --port 8000
        --workers 4 --proxy-headers
        --forwarded-allow-ips '*'
    deploy:
      resources:
        limits: { cpus: "4", memory: 4G }
        reservations: { cpus: "2", memory: 2G }
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/healthz"]
      interval: 30s
      timeout: 5s
      retries: 3

  worker-analysis:
    <<: *app-base
    command: >
      rq worker analysis
        --url redis://redis:6379/0
        --with-scheduler
    deploy:
      resources:
        limits: { cpus: "4", memory: 6G }

  worker-exports:
    <<: *app-base
    command: rq worker exports --url redis://redis:6379/0
    deploy:
      resources:
        limits: { cpus: "1", memory: 1G }

  worker-notifications:
    <<: *app-base
    command: rq worker notifications --url redis://redis:6379/0
    deploy:
      resources:
        limits: { cpus: "0.5", memory: 512M }

  scheduler:
    <<: *app-base
    command: python -m api.scheduler
    deploy:
      resources:
        limits: { cpus: "0.5", memory: 512M }

  # ---------------------------------------------------------------------------
  # Stateful: PG + Redis + MinIO
  # ---------------------------------------------------------------------------
  db:
    image: postgres:15-alpine
    restart: unless-stopped
    environment:
      POSTGRES_USER: ${PG_USER}
      POSTGRES_PASSWORD: ${PG_PASSWORD}
      POSTGRES_DB: ${PG_DB}
      PGDATA: /var/lib/postgresql/data/pgdata
    volumes:
      - db-data:/var/lib/postgresql/data
      - ./db/init:/docker-entrypoint-initdb.d:ro
      - ./db/postgresql.conf:/etc/postgresql/postgresql.conf:ro
      - db-wal:/var/lib/postgresql/wal
    command: postgres -c config_file=/etc/postgresql/postgresql.conf
    networks: [internal]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${PG_USER} -d ${PG_DB}"]
      interval: 10s
      timeout: 5s
      retries: 5
    deploy:
      resources:
        limits: { cpus: "4", memory: 12G }

  pgbouncer:
    image: edoburu/pgbouncer:latest
    restart: unless-stopped
    environment:
      DATABASES_HOST: db
      DATABASES_PORT: 5432
      DATABASES_USER: ${PG_USER}
      DATABASES_PASSWORD: ${PG_PASSWORD}
      DATABASES_DBNAME: ${PG_DB}
      POOL_MODE: transaction
      MAX_CLIENT_CONN: 200
      DEFAULT_POOL_SIZE: 25
    networks: [internal]
    depends_on:
      db: { condition: service_healthy }

  redis:
    image: redis:7-alpine
    restart: unless-stopped
    command: >
      redis-server
        --maxmemory 512mb
        --maxmemory-policy allkeys-lru
        --save 900 1
        --save 300 10
        --appendonly yes
    volumes:
      - redis-data:/data
    networks: [internal]
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 10s
      timeout: 3s

  minio:
    image: minio/minio:latest
    restart: unless-stopped
    command: server /data --console-address ":9001"
    environment:
      MINIO_ROOT_USER: ${MINIO_USER}
      MINIO_ROOT_PASSWORD: ${MINIO_PASSWORD}
    volumes:
      - minio-data:/data
    networks: [internal]
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:9000/minio/health/live"]
      interval: 30s

  # ---------------------------------------------------------------------------
  # Observability: lightweight stack
  # ---------------------------------------------------------------------------
  prometheus:
    image: prom/prometheus:latest
    restart: unless-stopped
    volumes:
      - ./obs/prometheus.yml:/etc/prometheus/prometheus.yml:ro
      - prom-data:/prometheus
    networks: [internal]
    deploy:
      resources:
        limits: { memory: 1G }

  grafana:
    image: grafana/grafana:latest
    restart: unless-stopped
    environment:
      GF_SECURITY_ADMIN_PASSWORD: ${GRAFANA_PASSWORD}
      GF_USERS_ALLOW_SIGN_UP: "false"
    volumes:
      - grafana-data:/var/lib/grafana
      - ./obs/grafana/provisioning:/etc/grafana/provisioning:ro
    networks: [internal]
    depends_on: [prometheus, loki]

  loki:
    image: grafana/loki:latest
    restart: unless-stopped
    volumes:
      - ./obs/loki-config.yml:/etc/loki/local-config.yaml:ro
      - loki-data:/loki
    networks: [internal]

  promtail:
    image: grafana/promtail:latest
    restart: unless-stopped
    volumes:
      - /var/lib/docker/containers:/var/lib/docker/containers:ro
      - /var/run/docker.sock:/var/run/docker.sock
      - ./obs/promtail-config.yml:/etc/promtail/config.yml:ro
    command: -config.file=/etc/promtail/config.yml
    networks: [internal]
    depends_on: [loki]

  # ---------------------------------------------------------------------------
  # Backup runner — cronned pg_dump + WAL push to MinIO
  # ---------------------------------------------------------------------------
  backup:
    build: ./backup
    restart: unless-stopped
    env_file: .env
    environment:
      PG_HOST: db
      MINIO_HOST: minio:9000
      BACKUP_CRON: "0 3 * * *"
    volumes:
      - db-wal:/wal:ro
    networks: [internal]
    depends_on: [db, minio]

networks:
  internal: { driver: bridge }
  edge:     { driver: bridge }

volumes:
  db-data:
  db-wal:
  redis-data:
  minio-data:
  spa-portal:
  spa-runner:
  spa-booth:
  certbot-data:
  certbot-www:
  prom-data:
  grafana-data:
  loki-data:
```

---
## 11. Product Backlog

# Sensory Platform — Product Backlog

> Estimation in **ideal-days** (1 ideal-day = one focused, uninterrupted productive day).
> Confidence: **H** high (under-estimate risk low), **M** medium, **L** low (likely to balloon).
> Multiply ideal-days by 1.6-2.0 for calendar-days to account for meetings, code review, etc.

---

## Sprint 0 — Walking Skeleton (2 weeks, ~10 ideal-days/dev)

**Goal**: `docker compose up` produces a stack where one happy path runs end-to-end with all infrastructure components alive. Every later story enriches a piece that already exists.

### Epic 0.1 — Repo, tooling, CI scaffold
| ID | Story | Tasks | Est | Conf |
|---|---|---|---|---|
| S0.1.1 | Monorepo skeleton with workspaces | git init, pnpm workspace, Python uv project, pre-commit hooks (ruff, black, mypy, prettier), editorconfig, README | 1.0 | H |
| S0.1.2 | Container build for api | Dockerfile (multi-stage, python 3.12-slim), entrypoint, healthcheck script | 0.5 | H |
| S0.1.3 | docker-compose baseline runs locally | Adapt the spec we drafted; only api+db+redis+nginx alive in this sprint | 1.0 | M |
| S0.1.4 | GitHub Actions CI | Lint + type-check + unit test on PR; build image on main; cache layers | 1.0 | M |
| S0.1.5 | .env.example with all required keys | Document every env var with comment | 0.25 | H |

### Epic 0.2 — Database baseline
| ID | Story | Tasks | Est | Conf |
|---|---|---|---|---|
| S0.2.1 | Apply schema.sql via Alembic | Convert hand-written DDL to first Alembic revision; alembic upgrade head idempotent | 1.0 | M |
| S0.2.2 | Connection layer with RLS context | SQLAlchemy engine, async session, context-manager that SET LOCAL app.org_id / user_id / role | 1.0 | M |
| S0.2.3 | Seed script for one org + admin user | python -m api.seed creates org, admin user with hashed pw | 0.5 | H |

### Epic 0.3 — Auth thin slice
| ID | Story | Tasks | Est | Conf |
|---|---|---|---|---|
| S0.3.1 | POST /auth/login with JWT issue | bcrypt verify, jose JWT signing, 1h expiry, refresh token in Redis | 1.0 | H |
| S0.3.2 | JWT middleware + current_user dependency | FastAPI Depends() that decodes JWT, loads user, populates request.state | 0.5 | H |
| S0.3.3 | GET /auth/me | Returns user + org memberships | 0.25 | H |
| S0.3.4 | Role guard decorator | `@require_role("researcher")` raises 403 | 0.25 | H |

### Epic 0.4 — Study thin slice
| ID | Story | Tasks | Est | Conf |
|---|---|---|---|---|
| S0.4.1 | studies module skeleton | models.py, schemas.py, repository.py, service.py, router.py — Hello-World layout | 0.5 | H |
| S0.4.2 | POST /studies creates study + draft v1 | Inside one tx; returns Study with versions[] | 1.0 | H |
| S0.4.3 | GET /studies, GET /studies/{id} | Cursor pagination, query by method/owner | 0.75 | H |
| S0.4.4 | POST /studies/{id}/versions/{v}/lock | No validation logic yet — just status flip + snapshot freeze + audit row | 1.0 | M |

### Epic 0.5 — Deployment + runtime thin slice
| ID | Story | Tasks | Est | Conf |
|---|---|---|---|---|
| S0.5.1 | POST /deployments | From locked version, simple insert; access_token = uuid hex | 0.5 | H |
| S0.5.2 | POST /run/sessions | Validates X-Deployment-Token; inserts session row; returns opaque session_token via Redis | 1.0 | M |
| S0.5.3 | POST /run/sessions/{id}/responses (single) | Insert response + response_values; no value-type validation yet | 1.0 | M |
| S0.5.4 | POST /run/sessions/{id}/complete | Status → completed; revoke session_token | 0.5 | H |

### Epic 0.6 — Analytics + worker thin slice
| ID | Story | Tasks | Est | Conf |
|---|---|---|---|---|
| S0.6.1 | worker container starts and connects to Redis | RQ worker, listens on `analysis` queue, registers job functions | 0.5 | H |
| S0.6.2 | POST /analyses fakes `descriptive_stats` | Enqueues job; job reads numeric responses; computes mean/SD; writes back to analyses table | 1.5 | M |
| S0.6.3 | GET /analyses/{id} polling | Returns status + result_url | 0.5 | H |

### Epic 0.7 — Observability minimum viable
| ID | Story | Tasks | Est | Conf |
|---|---|---|---|---|
| S0.7.1 | Structured JSON logging | structlog with request_id middleware, log to stdout | 0.5 | H |
| S0.7.2 | /healthz + /readyz endpoints | Check DB + Redis reachable | 0.25 | H |
| S0.7.3 | Prometheus instrumentation | prometheus-fastapi-instrumentator, expose /metrics | 0.5 | H |

### Epic 0.8 — End-to-end smoke test
| ID | Story | Tasks | Est | Conf |
|---|---|---|---|---|
| S0.8.1 | E2E happy path test | pytest test that hits real api against real db, runs login → create study → lock → deploy → submit one response → run analysis → poll result | 1.5 | M |
| S0.8.2 | README quickstart | Instructions to clone, .env, docker compose up, run seed, hit endpoints with curl | 0.5 | H |

**Sprint 0 total: ~17 ideal-days**. With 2 devs at 80% capacity for 10 working days each → 16 ideal-days, leaves no buffer. Recommended scope: cut S0.6.x if pressed, push to Sprint 1.

---

## Sprint 1 — MVP-α Discrimination, Part 1 (2 weeks)

**Goal**: Real triangle test from design to result. CSV export.

### Epic 1.1 — Question type framework
| ID | Story | Est | Conf |
|---|---|---|---|
| S1.1.1 | Question config JSON Schema registry — one schema per question_type, validated on lock | 1.5 | M |
| S1.1.2 | Per-type response value validator (matches config to value_type) | 1.0 | M |
| S1.1.3 | Migration: add question_options table operations to API | 0.5 | H |

### Epic 1.2 — Triangle test path
| ID | Story | Est | Conf |
|---|---|---|---|
| S1.2.1 | POST /studies/{id}/v/{v}/questions with type=triangle, sample_pair config | 1.0 | H |
| S1.2.2 | Design-matrix generator for triangle: 6 sequence permutations, balanced across panelists | 2.0 | L |
| S1.2.3 | Random 3-digit blind code generator with collision avoidance per session | 1.0 | M |
| S1.2.4 | Run-time API serves servings to panelist with blind codes | 1.0 | M |
| S1.2.5 | Response submission validates blind_code matches a serving in this session | 0.5 | H |

### Epic 1.3 — Binomial analysis
| ID | Story | Est | Conf |
|---|---|---|---|
| S1.3.1 | analysis method `binomial_discrimination` (scipy.stats.binomtest) | 1.0 | H |
| S1.3.2 | Result schema with p-value, proportion correct, CI | 0.5 | H |
| S1.3.3 | analysis method `dprime_thurstonian` triangle variant — uses sensR-equivalent lookup table | 1.5 | L |

### Epic 1.4 — CSV export
| ID | Story | Est | Conf |
|---|---|---|---|
| S1.4.1 | POST /exports type=csv resource=deployment | 0.5 | H |
| S1.4.2 | Worker renders CSV of v_responses_flat for one deployment, uploads to MinIO, signed URL | 1.5 | M |

---

## Sprint 2 — MVP-α Discrimination, Part 2 (2 weeks)

### Epic 2.1 — Duo-trio + tetrad + 2-AFC/3-AFC
| ID | Story | Est | Conf |
|---|---|---|---|
| S2.1.1 | Add question_types and configs for duo_trio, tetrad, two_afc, three_afc | 1.5 | H |
| S2.1.2 | Design-matrix variants for each test | 2.0 | M |
| S2.1.3 | d′ tables for duo-trio, tetrad, 2-AFC, 3-AFC | 1.0 | M |

### Epic 2.2 — Researcher SPA — Study Designer skeleton
| ID | Story | Est | Conf |
|---|---|---|---|
| S2.2.1 | React SPA bootstrap (Vite + TS + TanStack Router + TanStack Query) | 1.0 | H |
| S2.2.2 | Auto-generated TS API client from openapi.yaml (openapi-typescript) | 0.5 | H |
| S2.2.3 | Login page + auth context | 1.0 | H |
| S2.2.4 | Study list page | 1.0 | H |
| S2.2.5 | Study editor — basic form to add discrim questions | 2.0 | M |
| S2.2.6 | Lock button + validation error display | 1.0 | M |

### Epic 2.3 — Panelist runner SPA skeleton
| ID | Story | Est | Conf |
|---|---|---|---|
| S2.3.1 | Separate Vite build for runner; minimal CSS; large touch targets | 1.0 | H |
| S2.3.2 | Token-based session start page | 0.5 | H |
| S2.3.3 | Triangle test rendering with blind-code buttons | 1.5 | M |
| S2.3.4 | Auto-advance between samples; complete screen | 0.5 | H |

---

## Sprint 3-4 — MVP-β Consumer (4 weeks)

### Epic 3.1 — 9-point hedonic + category questions
- Question type implementation, integer scale renderer, ANOVA across samples

### Epic 3.2 — CATA
- option_source resolver (inline / lexicon), Cochran's Q analysis, correspondence analysis (use `prince` python lib)

### Epic 3.3 — JAR + penalty analysis
- Critical: penalty analysis joins JAR responses with hedonic responses on (session_id, serving_id)

### Epic 3.4 — Online consumer panel deployment
- Anonymous panelist creation flow, deployment access_token URL, consent capture

### Epic 3.5 — Bulk panelist import
- CSV upload → import job → async row-by-row processing with error report

**Sprint 3-4 total estimate**: ~32 ideal-days. Triangle test was the warm-up — these are the deepest analysis flows after descriptive.

---

## Sprint 5-6 — MVP Descriptive (4 weeks)

### Epic 5.1 — Lexicon and attribute management
- Full CRUD UI, attribute search, lexicon publication workflow

### Epic 5.2 — QDA-style ballot
- Multiple line_scale questions sharing samples, scale_override per study, anchor reference panel

### Epic 5.3 — Mixed-model ANOVA
- Uses `pingouin` for panelist random effect; outputs F-table, post-hoc Tukey
- This is the methodologically deepest analysis — needs sensory PhD review before signing off

### Epic 5.4 — Panel performance metrics
- Per-panelist F, RV coefficient, test-retest correlation
- Background job recomputes after each completed session

### Epic 5.5 — Spider plot + PCA biplot
- Vega-Lite spec from analysis result; client renders

---

## Sprint 7-8 — Temporal + Scheduling (4 weeks)

### Epic 7.1 — TDS capture
- Tablet UI with randomized attribute buttons; client timestamps event stream; batch upload on session complete

### Epic 7.2 — TI capture
- Continuous slider with 10 Hz sampling; offline buffering; batch upload

### Epic 7.3 — Time-series analysis
- Dominance curves (TDS): binning, binomial significance band, difference curves
- Curve-parameter extraction (TI): Imax, Tmax, AUC, onset/decay rates

### Epic 7.4 — Schedule management
- Slot creation UI, auto-scheduler heuristic, conflict detection via GiST exclusion constraint

### Epic 7.5 — Notification dispatcher
- SMTP integration, email templates (Jinja2), in_app notification feed

### Epic 7.6 — Booth tablet PWA
- Service worker, IndexedDB outbox, background sync, offline session continuation
- This is more work than it sounds — at least 1 person-week of dedicated PWA work

---

## Sprint 9-10 — Production hardening (4 weeks)

### Epic 9.1 — Row-Level Security policies
- Write policies for all tables, smoke test with cross-tenant probe

### Epic 9.2 — Audit log everywhere
- Trigger-based for status-changing tables; explicit log calls for non-DB events (lock, deploy)

### Epic 9.3 — GDPR anonymization
- POST /panelists/{id}/anonymize implementation that preserves response linkage

### Epic 9.4 — Backup and restore
- pg_dump + WAL archive to MinIO; documented restore runbook; quarterly restore drill scheduled

### Epic 9.5 — Observability dashboards
- Grafana dashboards for API latency, worker queue depth, PG health, business KPIs (active studies, sessions/day)

### Epic 9.6 — Load test
- k6 or Locust scripted scenario: 30 concurrent panelists, mixed question types, peak hour simulation
- Pass criteria: p95 response submit < 500ms, no errors

---

## Sprint 11-12 — V1.0 Polish (4 weeks)

### Epic 11.1 — PDF report templates
- Headless Chromium renders HTML/MJML template → PDF; per-org template upload

### Epic 11.2 — Advanced statistics
- PCA, MFA (multi-block), preference mapping (internal + external), Bradley-Terry

### Epic 11.3 — API documentation site
- ReDoc or Stoplight on /docs; cookbook with curl recipes; SDK examples

### Epic 11.4 — Bulk operations everywhere
- Bulk schedule create, bulk panelist tag, bulk sample link

### Epic 11.5 — Launch readiness
- Security review checklist, dependency audit, accessibility pass on SPA, browser matrix test

---

## Cross-cutting concerns (run in parallel across all sprints)

| Concern | Owner | Notes |
|---|---|---|
| Sensory methodology review | Domain expert (you?) | Every analysis method needs SME sign-off before "done" |
| Database migrations | Whoever touches schema | Every change is a reversible Alembic migration |
| Performance budget | Tech lead | p95 < 500ms for write endpoints, p95 < 1s for read endpoints |
| Security threat model review | Tech lead | At end of Sprint 0, 4, 9 |
| Documentation | Author of each story | At least one paragraph in /docs per shipped story |

---

## Risk register (top 5)

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Mixed-model ANOVA results don't match commercial tools (XLSTAT, SAS) | Med | Critical | Validate against published datasets early in Sprint 5 |
| TDS/TI dataset volume scales worse than projected | Low | High | Partition + monitor; have TimescaleDB as plan B |
| PWA offline sync edge cases (network flap mid-session) | High | Med | Dedicated end-to-end test scenarios for flap recovery |
| Single developer becomes bottleneck on sensory math | High | High | Pair-program math implementations; document the lookup tables |
| Spec drift between OpenAPI and implementation | Med | Med | CI step that runs schemathesis against running api |


---
## 12. Sprint 0 Skeleton — 檔案結構
```
api-skeleton/
├── Dockerfile
├── README.md
├── alembic.ini
├── docker-compose.yml          # walking-skeleton 用的簡化版
├── pyproject.toml
├── .env.example
├── api/
│   ├── __init__.py
│   ├── main.py                 # FastAPI assembly
│   ├── seed.py                 # 建立測試 org + admin
│   ├── health.py               # /healthz, /readyz
│   ├── core/                   # shared kernel
│   │   ├── __init__.py
│   │   ├── config.py           # Pydantic settings
│   │   ├── db.py               # async engine + RLS context manager
│   │   ├── security.py         # password hash + JWT
│   │   ├── errors.py           # RFC 7807 problem details
│   │   ├── deps.py             # FastAPI auth dependencies
│   │   ├── logging.py          # structlog
│   │   └── middleware.py       # request_id + access log
│   ├── modules/
│   │   ├── __init__.py
│   │   ├── identity/           # users, orgs, login
│   │   │   ├── __init__.py
│   │   │   ├── models.py
│   │   │   ├── schemas.py
│   │   │   ├── repository.py
│   │   │   ├── service.py
│   │   │   └── router.py
│   │   ├── studies/            # study CRUD (薄一片)
│   │   │   ├── __init__.py
│   │   │   └── router.py
│   │   ├── deployments/        # (placeholder)
│   │   ├── runtime/            # (placeholder)
│   │   └── analytics/          # (placeholder)
│   └── shared/                 # cross-module utilities
│       └── __init__.py
├── db/
│   ├── schema.sql              # baseline DDL (633 行)
│   └── migrations/
│       ├── env.py              # async Alembic env
│       └── versions/
│           └── 0001_baseline.py
└── tests/
    ├── __init__.py
    └── test_smoke.py           # E2E happy-path test
```

### 模組邊界規則（重要）

模組之間**不能直接 import**。`api.modules.studies` 不能 `from api.modules.identity.models import User`。
跨模組溝通：
1. 透過 `shared/events/` 的 event bus（post-Sprint 0）
2. 顯式 service-to-service call（service layer 暴露介面）

import-linter 在 CI 強制：

```bash
lint-imports
```

設定（已寫進 pyproject.toml）：

```ini
[[tool.importlinter.contracts]]
name = "Module isolation"
type = "independence"
modules = [
    "api.modules.identity",
    "api.modules.studies",
    "api.modules.deployments",
    "api.modules.runtime",
    "api.modules.analytics",
]
```

未來要拆成 microservices，每個 module folder 直接抽出去即可。

---
## 13. Sprint 0 Skeleton — 程式碼
以下檔案內容，按依賴順序排列：

### `pyproject.toml`

```toml
[project]
name = "sensory-api"
version = "0.1.0"
description = "Sensory & consumer research platform — modular monolith"
requires-python = ">=3.12"
dependencies = [
    "fastapi>=0.115",
    "uvicorn[standard]>=0.32",
    "sqlalchemy[asyncio]>=2.0",
    "alembic>=1.13",
    "asyncpg>=0.30",
    "pydantic>=2.9",
    "pydantic-settings>=2.5",
    "python-jose[cryptography]>=3.3",
    "passlib[bcrypt]>=1.7",
    "redis>=5.1",
    "rq>=2.0",
    "structlog>=24.4",
    "prometheus-fastapi-instrumentator>=7.0",
    "httpx>=0.27",
    "email-validator>=2.2",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.3",
    "pytest-asyncio>=0.24",
    "pytest-cov>=5.0",
    "ruff>=0.7",
    "mypy>=1.13",
    "import-linter>=2.1",
    "schemathesis>=3.36",
]

[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP", "N", "S", "C4"]
ignore = ["S101"]

[tool.mypy]
python_version = "3.12"
strict = true
plugins = ["pydantic.mypy"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]

[tool.importlinter]
root_package = "api"

[[tool.importlinter.contracts]]
name = "Module isolation"
type = "independence"
modules = [
    "api.modules.identity",
    "api.modules.studies",
    "api.modules.deployments",
    "api.modules.runtime",
    "api.modules.analytics",
]
```

### `.env.example`

```bash
APP_ENV=local
APP_VERSION=0.1.0

DATABASE_URL=postgresql+asyncpg://sensory:sensory@db:5432/sensory
DATABASE_POOL_SIZE=10
DATABASE_MAX_OVERFLOW=20

REDIS_URL=redis://redis:6379/0

JWT_SECRET=dev-only-change-in-prod
JWT_ACCESS_TTL_SECONDS=3600
JWT_REFRESH_TTL_SECONDS=1209600

SESSION_TOKEN_TTL_SECONDS=7200

LOG_LEVEL=INFO
LOG_FORMAT=console

CORS_ORIGINS=["http://localhost:5173","http://localhost:3000"]
```

### `Dockerfile`

```dockerfile
FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
      curl build-essential libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml ./
RUN pip install --upgrade pip && pip install .

COPY alembic.ini ./
COPY db ./db
COPY api ./api

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD curl -f http://localhost:8000/healthz || exit 1

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### `docker-compose.yml`

```yaml
name: sensory-skeleton

services:
  db:
    image: postgres:15-alpine
    environment:
      POSTGRES_USER: sensory
      POSTGRES_PASSWORD: sensory
      POSTGRES_DB: sensory
    ports:
      - "5432:5432"
    volumes:
      - db-data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U sensory"]
      interval: 5s
      retries: 10

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      retries: 5

  api:
    build: .
    environment:
      DATABASE_URL: postgresql+asyncpg://sensory:sensory@db:5432/sensory
      REDIS_URL: redis://redis:6379/0
      JWT_SECRET: dev-only-change-in-prod
      LOG_FORMAT: console
      LOG_LEVEL: INFO
      CORS_ORIGINS: '["http://localhost:5173","http://localhost:3000"]'
    ports:
      - "8000:8000"
    depends_on:
      db: { condition: service_healthy }
      redis: { condition: service_healthy }
    command: >
      sh -c "alembic upgrade head &&
             python -m api.seed &&
             uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload"
    volumes:
      - ./api:/app/api
      - ./db:/app/db

volumes:
  db-data:
```

### `alembic.ini`

```ini
[alembic]
script_location = db/migrations
file_template = %%(year)d%%(month).2d%%(day).2d_%%(rev)s_%%(slug)s
prepend_sys_path = .
version_path_separator = os
sqlalchemy.url =

[loggers]
keys = root,sqlalchemy,alembic

[handlers]
keys = console

[formatters]
keys = generic

[logger_root]
level = WARN
handlers = console
qualname =

[logger_sqlalchemy]
level = WARN
handlers =
qualname = sqlalchemy.engine

[logger_alembic]
level = INFO
handlers =
qualname = alembic

[handler_console]
class = StreamHandler
args = (sys.stderr,)
level = NOTSET
formatter = generic

[formatter_generic]
format = %(levelname)-5.5s [%(name)s] %(message)s
datefmt = %H:%M:%S
```

### `README.md`

```markdown
# Sensory API — Walking Skeleton

Modular monolith FastAPI service. One thin slice end-to-end:
`login → /auth/me → create study → list studies`.

## Quick start

```bash
docker compose up --build
```

Wait ~30 seconds. The api container will:
1. Wait for db and redis to be healthy
2. Run `alembic upgrade head` (applies schema.sql)
3. Run `python -m api.seed` (creates admin@example.com / admin1234)
4. Start uvicorn with auto-reload

Then in another shell:

```bash
# Health
curl http://localhost:8000/healthz
curl http://localhost:8000/readyz

# Login
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@example.com","password":"admin1234"}' \
  | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

ORG_ID=$(curl -s http://localhost:8000/api/v1/auth/me \
  -H "Authorization: Bearer $TOKEN" \
  | python -c "import sys,json;print(json.load(sys.stdin)['organizations'][0]['id'])")

# Create study
curl -X POST http://localhost:8000/api/v1/studies \
  -H "Authorization: Bearer $TOKEN" \
  -H "X-Organization-Id: $ORG_ID" \
  -H 'Content-Type: application/json' \
  -d '{"code":"SMK-001","title":"First study","method":"consumer"}'

# List
curl http://localhost:8000/api/v1/studies \
  -H "Authorization: Bearer $TOKEN" \
  -H "X-Organization-Id: $ORG_ID"
```

## Swagger UI

http://localhost:8000/docs

## Run tests

```bash
pip install -e ".[dev]"
docker compose up -d
pytest tests/test_smoke.py
```

## Directory layout

```
api/
  core/                shared kernel (config, db, security, errors, deps, middleware)
  modules/             one folder per domain module, independent
    identity/          users, orgs, login
    studies/           study CRUD
    deployments/       (placeholder)
    runtime/           (placeholder)
    analytics/         (placeholder)
  shared/              cross-cutting reusable utilities
  health.py            health probes
  main.py              FastAPI assembly
  seed.py              dev seed
db/
  schema.sql           hand-authored baseline DDL
  migrations/          Alembic revisions on top of baseline
tests/
  test_smoke.py        end-to-end smoke
```

## Module boundaries

Modules cannot import each other directly. Cross-module integration
goes through the `shared/events/` bus (post-Sprint 0) or explicit
service-to-service calls. This is enforced by `import-linter`:

```bash
lint-imports
```

## What's next (Sprint 1)

- Question type framework with JSON Schema config validation
- Triangle test path: questions, samples, design matrix, blind codes
- Binomial discrimination analysis as RQ job
- CSV export from worker
- Researcher SPA bootstrap

See `BACKLOG.md` for the full plan.
```

### `api/__init__.py`

*(empty marker file for Python package)*

### `api/core/__init__.py`

*(empty marker file for Python package)*

### `api/core/config.py`

```python
"""Centralized config from environment variables."""
from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = Field(default="local", description="local | dev | staging | prod")
    app_version: str = Field(default="0.1.0")

    database_url: str = Field(
        default="postgresql+asyncpg://sensory:sensory@db:5432/sensory",
        description="async SQLAlchemy DSN",
    )
    database_pool_size: int = 10
    database_max_overflow: int = 20

    redis_url: str = Field(default="redis://redis:6379/0")

    jwt_secret: str = Field(default="dev-secret-change-me")
    jwt_algorithm: str = "HS256"
    jwt_access_ttl_seconds: int = 3600
    jwt_refresh_ttl_seconds: int = 60 * 60 * 24 * 14

    session_token_ttl_seconds: int = 60 * 60 * 2

    log_level: str = "INFO"
    log_format: str = Field(default="json", description="json | console")

    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])


@lru_cache
def get_settings() -> Settings:
    return Settings()
```

### `api/core/logging.py`

```python
"""Structured logging with request_id propagation."""
import logging
import sys
import uuid
from contextvars import ContextVar

import structlog
from structlog.contextvars import bind_contextvars, clear_contextvars

from api.core.config import get_settings

_request_id_var: ContextVar[str] = ContextVar("request_id", default="")


def configure_logging() -> None:
    settings = get_settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level)

    processors: list = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
    ]
    if settings.log_format == "json":
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer())

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(level),
        cache_logger_on_first_use=True,
    )


def new_request_id() -> str:
    rid = uuid.uuid4().hex
    _request_id_var.set(rid)
    bind_contextvars(request_id=rid)
    return rid


def clear_request_context() -> None:
    clear_contextvars()


def get_logger(name: str = __name__) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name)
```

### `api/core/db.py`

```python
"""Database engine, session factory, and RLS context manager.

CRITICAL DESIGN POINT:
Every request runs inside a transaction with RLS GUC variables set.
The engine pool is shared; what differs per-request is the GUC state
which Postgres binds to the transaction (via SET LOCAL).

`tenant_session()` is the contract for application code:
  async with tenant_session(org_id, user_id, role) as session:
      ...

Background jobs use `system_session()` which bypasses RLS by setting
app.role = 'system'. RLS policies must permit system role explicitly.
"""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from api.core.config import get_settings


_settings = get_settings()

engine = create_async_engine(
    _settings.database_url,
    pool_size=_settings.database_pool_size,
    max_overflow=_settings.database_max_overflow,
    pool_pre_ping=True,
    echo=False,
)

SessionFactory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


Role = Literal["admin", "researcher", "panel_manager", "viewer", "panelist", "system"]


@asynccontextmanager
async def tenant_session(
    *,
    org_id: UUID,
    user_id: UUID,
    role: Role,
    extra: dict[str, str] | None = None,
) -> AsyncIterator[AsyncSession]:
    """Yield an AsyncSession with SET LOCAL applied for the duration of one tx."""
    async with SessionFactory() as session:
        async with session.begin():
            await session.execute(text("SET LOCAL app.org_id = :v"), {"v": str(org_id)})
            await session.execute(text("SET LOCAL app.user_id = :v"), {"v": str(user_id)})
            await session.execute(text("SET LOCAL app.role = :v"), {"v": role})
            if extra:
                for k, v in extra.items():
                    await session.execute(text(f"SET LOCAL app.{k} = :v"), {"v": v})
            yield session


@asynccontextmanager
async def system_session() -> AsyncIterator[AsyncSession]:
    """For background jobs / migrations / seed scripts. Bypasses tenant scoping."""
    async with SessionFactory() as session:
        async with session.begin():
            await session.execute(text("SET LOCAL app.role = 'system'"))
            yield session


@asynccontextmanager
async def panelist_session(
    *,
    session_id: UUID,
    panelist_id: UUID,
    deployment_id: UUID,
    org_id: UUID,
) -> AsyncIterator[AsyncSession]:
    """Panelist run-time context — different RLS keys."""
    async with SessionFactory() as session:
        async with session.begin():
            await session.execute(text("SET LOCAL app.role = 'panelist'"))
            await session.execute(text("SET LOCAL app.org_id = :v"), {"v": str(org_id)})
            await session.execute(text("SET LOCAL app.session_id = :v"), {"v": str(session_id)})
            await session.execute(text("SET LOCAL app.panelist_id = :v"), {"v": str(panelist_id)})
            await session.execute(
                text("SET LOCAL app.deployment_id = :v"), {"v": str(deployment_id)}
            )
            yield session
```

### `api/core/security.py`

```python
"""Password hashing and JWT issuance / validation."""
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from jose import JWTError, jwt
from passlib.context import CryptContext

from api.core.config import get_settings


_pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return _pwd.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return _pwd.verify(plain, hashed)


def issue_access_token(
    *,
    user_id: UUID,
    org_id: UUID,
    role: str,
    ttl_seconds: int | None = None,
) -> tuple[str, datetime]:
    settings = get_settings()
    ttl = ttl_seconds or settings.jwt_access_ttl_seconds
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=ttl)
    payload = {
        "sub": str(user_id),
        "org": str(org_id),
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": _new_jti(),
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, expires_at


def decode_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError as exc:
        raise InvalidTokenError(str(exc)) from exc


class InvalidTokenError(Exception):
    pass


def _new_jti() -> str:
    import secrets
    return secrets.token_urlsafe(16)
```

### `api/core/errors.py`

```python
"""RFC 7807 problem-details exceptions and FastAPI handlers."""
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse


class ProblemDetail(Exception):
    """Base class for HTTP problems formatted per RFC 7807."""

    def __init__(
        self,
        *,
        status: int,
        title: str,
        detail: str | None = None,
        type_: str = "about:blank",
        errors: list[dict[str, Any]] | None = None,
    ) -> None:
        self.status = status
        self.title = title
        self.detail = detail
        self.type = type_
        self.errors = errors or []
        super().__init__(title)


class NotFound(ProblemDetail):
    def __init__(self, resource: str, id_: str | None = None) -> None:
        super().__init__(
            status=404,
            title="Not found",
            detail=f"{resource} {id_!r} not found" if id_ else f"{resource} not found",
        )


class Unauthorized(ProblemDetail):
    def __init__(self, detail: str = "Authentication required") -> None:
        super().__init__(status=401, title="Unauthorized", detail=detail)


class Forbidden(ProblemDetail):
    def __init__(self, detail: str = "Insufficient permissions") -> None:
        super().__init__(status=403, title="Forbidden", detail=detail)


class Conflict(ProblemDetail):
    def __init__(self, detail: str) -> None:
        super().__init__(status=409, title="Conflict", detail=detail)


class LockedResource(ProblemDetail):
    def __init__(self, detail: str) -> None:
        super().__init__(status=423, title="Locked", detail=detail)


class Validation(ProblemDetail):
    def __init__(self, errors: list[dict[str, Any]], detail: str = "Validation failed") -> None:
        super().__init__(status=422, title="Validation failed", detail=detail, errors=errors)


async def problem_handler(_request: Request, exc: ProblemDetail) -> JSONResponse:
    body = {
        "type": exc.type,
        "title": exc.title,
        "status": exc.status,
        "detail": exc.detail,
    }
    if exc.errors:
        body["errors"] = exc.errors
    return JSONResponse(body, status_code=exc.status, media_type="application/problem+json")
```

### `api/core/deps.py`

```python
"""FastAPI dependencies: extract auth context from headers and inject into handlers."""
from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, Header, Request

from api.core.errors import Forbidden, Unauthorized
from api.core.security import InvalidTokenError, decode_token


@dataclass(frozen=True, slots=True)
class AuthContext:
    user_id: UUID
    org_id: UUID
    role: str
    jti: str


async def current_auth(
    request: Request,
    authorization: str | None = Header(default=None),
    x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
) -> AuthContext:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise Unauthorized("Missing Bearer token")
    token = authorization[7:]
    try:
        claims = decode_token(token)
    except InvalidTokenError as exc:
        raise Unauthorized(f"Invalid token: {exc}") from exc

    sub = claims.get("sub")
    org_claim = claims.get("org")
    role = claims.get("role")
    jti = claims.get("jti", "")

    if not (sub and org_claim and role):
        raise Unauthorized("Token missing required claims")

    if x_organization_id and x_organization_id != org_claim:
        raise Forbidden("Token org does not match X-Organization-Id header")

    ctx = AuthContext(
        user_id=UUID(sub),
        org_id=UUID(org_claim),
        role=role,
        jti=jti,
    )
    request.state.auth = ctx
    return ctx


def require_role(*allowed: str):
    """Return a dependency that asserts the auth ctx role is in allowed."""
    async def _checker(auth: AuthContext = Depends(current_auth)) -> AuthContext:
        if auth.role not in allowed and auth.role != "admin":
            raise Forbidden(f"Role {auth.role} not allowed; requires one of {allowed}")
        return auth
    return _checker
```

### `api/core/middleware.py`

```python
"""HTTP middleware: request_id assignment, structured access log."""
import time

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from api.core.logging import clear_request_context, get_logger, new_request_id


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        rid = request.headers.get("X-Request-Id") or new_request_id()
        request.state.request_id = rid
        logger = get_logger("http")
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("request_failed", method=request.method, path=request.url.path)
            raise
        finally:
            duration_ms = (time.perf_counter() - start) * 1000
            logger.info(
                "request_handled",
                method=request.method,
                path=request.url.path,
                duration_ms=round(duration_ms, 1),
            )
            clear_request_context()
        response.headers["X-Request-Id"] = rid
        return response
```

### `api/shared/__init__.py`

*(empty marker file for Python package)*

### `api/modules/__init__.py`

*(empty marker file for Python package)*

### `api/modules/identity/__init__.py`

*(empty marker file for Python package)*

### `api/modules/identity/models.py`

```python
"""SQLAlchemy models for identity module."""
from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Shared declarative base. In production use a single base per project."""


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    email: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    hashed_password: Mapped[str | None] = mapped_column(String, nullable=True)
    full_name: Mapped[str] = mapped_column(String, nullable=False)
    role: Mapped[str] = mapped_column(String, nullable=False, default="viewer")
    locale: Mapped[str] = mapped_column(String, nullable=False, default="en-US")
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    slug: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class OrganizationMember(Base):
    __tablename__ = "organization_members"

    organization_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("organizations.id"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String, nullable=False)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    user: Mapped[User] = relationship(lazy="joined")
    organization: Mapped[Organization] = relationship(lazy="joined")
```

### `api/modules/identity/schemas.py`

```python
"""Pydantic schemas for identity endpoints."""
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class OrgMembership(BaseModel):
    id: UUID
    name: str
    slug: str
    role: str


class UserPublic(BaseModel):
    id: UUID
    email: EmailStr
    full_name: str
    role: str
    locale: str
    organizations: list[OrgMembership] = []


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in: int
    expires_at: datetime
    user: UserPublic
```

### `api/modules/identity/repository.py`

```python
"""Repository = the only file in this module allowed to construct SQL.

All other modules talk to identity via the service layer.
"""
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Organization, OrganizationMember, User


class UserRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email, User.deleted_at.is_(None))
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def by_id(self, user_id: UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def memberships(self, user_id: UUID) -> list[tuple[OrganizationMember, Organization]]:
        stmt = (
            select(OrganizationMember, Organization)
            .join(Organization, OrganizationMember.organization_id == Organization.id)
            .where(OrganizationMember.user_id == user_id)
        )
        rows = await self.session.execute(stmt)
        return [(m, o) for m, o in rows]
```

### `api/modules/identity/service.py`

```python
"""Identity business logic. Routes call into here, never directly into repository."""
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import get_settings
from api.core.errors import Unauthorized
from api.core.security import issue_access_token, verify_password

from .repository import UserRepo
from .schemas import AuthResponse, OrgMembership, UserPublic


class IdentityService:
    def __init__(self, session: AsyncSession) -> None:
        self.repo = UserRepo(session)

    async def login(self, email: str, password: str) -> AuthResponse:
        user = await self.repo.by_email(email)
        if not user or not user.hashed_password:
            raise Unauthorized("Invalid credentials")
        if not verify_password(password, user.hashed_password):
            raise Unauthorized("Invalid credentials")
        if not user.is_active:
            raise Unauthorized("Account disabled")

        memberships = await self.repo.memberships(user.id)
        if not memberships:
            raise Unauthorized("User has no organization membership")

        primary_membership, primary_org = memberships[0]

        token, expires_at = issue_access_token(
            user_id=user.id,
            org_id=primary_org.id,
            role=primary_membership.role,
        )

        user.last_login_at = datetime.now(timezone.utc)

        return AuthResponse(
            access_token=token,
            expires_in=get_settings().jwt_access_ttl_seconds,
            expires_at=expires_at,
            user=UserPublic(
                id=user.id,
                email=user.email,
                full_name=user.full_name,
                role=user.role,
                locale=user.locale,
                organizations=[
                    OrgMembership(id=o.id, name=o.name, slug=o.slug, role=m.role)
                    for m, o in memberships
                ],
            ),
        )

    async def me(self, user_id) -> UserPublic:
        user = await self.repo.by_id(user_id)
        if not user:
            raise Unauthorized("User not found")
        memberships = await self.repo.memberships(user.id)
        return UserPublic(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            locale=user.locale,
            organizations=[
                OrgMembership(id=o.id, name=o.name, slug=o.slug, role=m.role)
                for m, o in memberships
            ],
        )
```

### `api/modules/identity/router.py`

```python
"""Identity HTTP routes: /auth/login, /auth/me."""
from fastapi import APIRouter, Depends

from api.core.db import system_session, tenant_session
from api.core.deps import AuthContext, current_auth

from .schemas import AuthResponse, LoginRequest, UserPublic
from .service import IdentityService

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login", response_model=AuthResponse)
async def login(payload: LoginRequest) -> AuthResponse:
    async with system_session() as session:
        svc = IdentityService(session)
        return await svc.login(payload.email, payload.password)


@router.get("/me", response_model=UserPublic)
async def me(auth: AuthContext = Depends(current_auth)) -> UserPublic:
    async with tenant_session(
        org_id=auth.org_id, user_id=auth.user_id, role=auth.role
    ) as session:
        svc = IdentityService(session)
        return await svc.me(auth.user_id)
```

### `api/modules/studies/__init__.py`

*(empty marker file for Python package)*

### `api/modules/studies/router.py`

```python
"""Studies module — walking-skeleton slice: list and create."""
from datetime import datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from api.core.db import tenant_session
from api.core.deps import AuthContext, require_role
from api.modules.identity.models import Base

router = APIRouter(prefix="/studies", tags=["Studies"])


class Study(Base):
    __tablename__ = "studies"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(nullable=False)
    title: Mapped[str] = mapped_column(nullable=False)
    description: Mapped[str | None] = mapped_column(nullable=True)
    method: Mapped[str] = mapped_column(nullable=False)
    owner_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(nullable=False)
    updated_at: Mapped[datetime] = mapped_column(nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(nullable=True)


class StudyCreateRequest(BaseModel):
    code: str = Field(pattern=r"^[A-Z0-9_-]+$")
    title: str
    method: str = Field(pattern=r"^(discrimination|descriptive|consumer|tds|ti|mixed)$")
    description: str | None = None


class StudyPublic(BaseModel):
    id: UUID
    code: str
    title: str
    method: str
    description: str | None
    owner_id: UUID
    created_at: datetime


async def _list(session: AsyncSession, org_id: UUID) -> list[Study]:
    stmt = (
        select(Study)
        .where(Study.organization_id == org_id, Study.deleted_at.is_(None))
        .order_by(Study.created_at.desc())
        .limit(50)
    )
    return list((await session.execute(stmt)).scalars().all())


@router.get("", response_model=list[StudyPublic])
async def list_studies(
    auth: AuthContext = Depends(require_role("researcher", "viewer", "panel_manager")),
) -> list[StudyPublic]:
    async with tenant_session(
        org_id=auth.org_id, user_id=auth.user_id, role=auth.role
    ) as session:
        rows = await _list(session, auth.org_id)
        return [StudyPublic.model_validate(r, from_attributes=True) for r in rows]


@router.post("", response_model=StudyPublic, status_code=201)
async def create_study(
    payload: StudyCreateRequest,
    auth: AuthContext = Depends(require_role("researcher")),
) -> StudyPublic:
    now = datetime.utcnow()
    study = Study(
        id=uuid4(),
        organization_id=auth.org_id,
        code=payload.code,
        title=payload.title,
        description=payload.description,
        method=payload.method,
        owner_id=auth.user_id,
        created_at=now,
        updated_at=now,
    )
    async with tenant_session(
        org_id=auth.org_id, user_id=auth.user_id, role=auth.role
    ) as session:
        session.add(study)
    return StudyPublic.model_validate(study, from_attributes=True)
```

### `api/modules/deployments/__init__.py`

*(empty marker file for Python package)*

### `api/modules/runtime/__init__.py`

*(empty marker file for Python package)*

### `api/modules/analytics/__init__.py`

*(empty marker file for Python package)*

### `api/health.py`

```python
"""Health and readiness probes."""
from fastapi import APIRouter
from redis.asyncio import Redis
from sqlalchemy import text

from api.core.config import get_settings
from api.core.db import engine

router = APIRouter(tags=["Health"])


@router.get("/healthz")
async def liveness() -> dict:
    return {"status": "alive"}


@router.get("/readyz")
async def readiness() -> dict:
    settings = get_settings()
    checks: dict[str, str] = {}
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        checks["db"] = "ok"
    except Exception as exc:
        checks["db"] = f"fail: {exc.__class__.__name__}"

    try:
        client = Redis.from_url(settings.redis_url)
        await client.ping()
        await client.aclose()
        checks["redis"] = "ok"
    except Exception as exc:
        checks["redis"] = f"fail: {exc.__class__.__name__}"

    ready = all(v == "ok" for v in checks.values())
    return {"ready": ready, "checks": checks}
```

### `api/main.py`

```python
"""FastAPI application entry point.

Assembly only: imports module routers, registers middleware, error handlers.
No business logic here.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from api.core.config import get_settings
from api.core.errors import ProblemDetail, problem_handler
from api.core.logging import configure_logging, get_logger
from api.core.middleware import RequestContextMiddleware
from api.health import router as health_router
from api.modules.identity.router import router as identity_router
from api.modules.studies.router import router as studies_router


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()

    app = FastAPI(
        title="Sensory & Consumer Research Platform API",
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestContextMiddleware)

    app.add_exception_handler(ProblemDetail, problem_handler)

    app.include_router(health_router)
    app.include_router(identity_router, prefix="/api/v1")
    app.include_router(studies_router, prefix="/api/v1")

    Instrumentator().instrument(app).expose(app)

    get_logger().info("app_started", env=settings.app_env, version=settings.app_version)
    return app


app = create_app()
```

### `api/seed.py`

```python
"""Seed script: create one organization and one admin user.

Run inside the api container:
  docker compose exec api python -m api.seed
"""
import asyncio
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import text

from api.core.db import system_session
from api.core.logging import configure_logging, get_logger
from api.core.security import hash_password


async def seed() -> None:
    configure_logging()
    log = get_logger("seed")

    org_id = uuid4()
    user_id = uuid4()
    now = datetime.now(timezone.utc)

    async with system_session() as session:
        existing = await session.execute(
            text("SELECT id FROM users WHERE email = :e"),
            {"e": "admin@example.com"},
        )
        if existing.first():
            log.info("seed_skipped", reason="admin@example.com exists")
            return

        await session.execute(
            text(
                "INSERT INTO organizations (id, name, slug, created_at) "
                "VALUES (:id, :name, :slug, :now)"
            ),
            {"id": str(org_id), "name": "Acme Sensory Lab", "slug": "acme", "now": now},
        )
        await session.execute(
            text(
                "INSERT INTO users "
                "(id, email, hashed_password, full_name, role, locale, is_active, "
                " created_at, updated_at) "
                "VALUES (:id, :email, :pw, :name, :role, :locale, true, :now, :now)"
            ),
            {
                "id": str(user_id),
                "email": "admin@example.com",
                "pw": hash_password("admin1234"),
                "name": "Admin User",
                "role": "admin",
                "locale": "en-US",
                "now": now,
            },
        )
        await session.execute(
            text(
                "INSERT INTO organization_members (organization_id, user_id, role, joined_at) "
                "VALUES (:o, :u, 'admin', :now)"
            ),
            {"o": str(org_id), "u": str(user_id), "now": now},
        )

    log.info("seed_done", org_id=str(org_id), user_id=str(user_id), email="admin@example.com")


if __name__ == "__main__":
    asyncio.run(seed())
```

### `db/migrations/env.py`

```python
"""Alembic env.py — async-friendly migration runner."""
import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from api.core.config import get_settings


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = get_settings()
config.set_main_option("sqlalchemy.url", settings.database_url)

target_metadata = None


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

### `db/migrations/versions/0001_baseline.py`

```python
"""baseline schema

Revision ID: 0001_baseline
Revises:
Create Date: 2026-05-17 10:00:00.000000

Applies the hand-authored schema.sql wholesale. Subsequent migrations
build on this with normal Alembic operations.
"""
from pathlib import Path

from alembic import op


revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql_path = Path(__file__).parent.parent.parent / "schema.sql"
    sql = sql_path.read_text(encoding="utf-8")
    op.execute(sql)


def downgrade() -> None:
    op.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
```

### `tests/__init__.py`

*(empty marker file for Python package)*

### `tests/test_smoke.py`

```python
"""End-to-end smoke test for the walking skeleton.

Runs against a live container stack:
  docker compose up -d
  pytest tests/test_smoke.py

Verifies the happy path: login → me → create study → list studies.
"""
import os

import httpx
import pytest

BASE = os.environ.get("API_BASE", "http://localhost:8000")


@pytest.fixture(scope="module")
def client():
    return httpx.Client(base_url=BASE, timeout=10.0)


def test_healthz(client: httpx.Client) -> None:
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["status"] == "alive"


def test_readyz(client: httpx.Client) -> None:
    r = client.get("/readyz")
    assert r.status_code == 200
    body = r.json()
    assert body["ready"] is True
    assert body["checks"]["db"] == "ok"
    assert body["checks"]["redis"] == "ok"


def test_login_and_create_study(client: httpx.Client) -> None:
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "admin1234"},
    )
    assert r.status_code == 200, r.text
    auth = r.json()
    token = auth["access_token"]
    assert auth["user"]["email"] == "admin@example.com"
    org_id = auth["user"]["organizations"][0]["id"]

    headers = {
        "Authorization": f"Bearer {token}",
        "X-Organization-Id": org_id,
    }

    r = client.get("/api/v1/auth/me", headers=headers)
    assert r.status_code == 200, r.text

    code = f"SMK-{os.urandom(3).hex().upper()}"
    r = client.post(
        "/api/v1/studies",
        headers=headers,
        json={
            "code": code,
            "title": "Smoke test study",
            "method": "consumer",
            "description": "created by E2E test",
        },
    )
    assert r.status_code == 201, r.text
    study = r.json()
    assert study["code"] == code

    r = client.get("/api/v1/studies", headers=headers)
    assert r.status_code == 200, r.text
    assert any(s["code"] == code for s in r.json())
```

---
## 14. Quick Start

```bash
# 從 master.md 把所有檔案還原到 api-skeleton/ 後：
cd api-skeleton
cp .env.example .env             # 編輯 JWT_SECRET 等
docker compose up --build

# 等 ~30 秒，api 容器會：
# 1. Wait for db and redis healthy
# 2. alembic upgrade head (套用 schema.sql)
# 3. python -m api.seed (建立 admin@example.com / admin1234)
# 4. uvicorn --reload
```

### 驗證 happy path

```bash
# Health
curl http://localhost:8000/healthz
curl http://localhost:8000/readyz

# Login
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@example.com","password":"admin1234"}' \
  | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

ORG_ID=$(curl -s http://localhost:8000/api/v1/auth/me \
  -H "Authorization: Bearer $TOKEN" \
  | python -c "import sys,json;print(json.load(sys.stdin)['organizations'][0]['id'])")

# Create study
curl -X POST http://localhost:8000/api/v1/studies \
  -H "Authorization: Bearer $TOKEN" \
  -H "X-Organization-Id: $ORG_ID" \
  -H 'Content-Type: application/json' \
  -d '{"code":"SMK-001","title":"First study","method":"consumer"}'

# List
curl http://localhost:8000/api/v1/studies \
  -H "Authorization: Bearer $TOKEN" \
  -H "X-Organization-Id: $ORG_ID"
```

### Swagger UI

打開 http://localhost:8000/docs

### 跑 pytest

```bash
pip install -e ".[dev]"
docker compose up -d
pytest tests/test_smoke.py
```

---

## 15. 後續開發指引

### Sprint 1 要做什麼

根據 BACKLOG.md，Sprint 1 的核心 epic：

1. **Question type framework**：JSON Schema registry，每個 question_type 一個 schema，
   在 study version lock 時驗證 config 結構是否合法
2. **Triangle test path**：questions 端點、design matrix generator、blind code generator、
   run-time API serve servings 給 panelist
3. **Binomial analysis**：scipy.stats.binomtest + Thurstonian d′ lookup table（triangle variant）
4. **CSV export**：worker 渲染 `v_responses_flat` 為 CSV，上傳 MinIO，回 signed URL
5. **Researcher SPA bootstrap**：Vite + React + TanStack Router + TanStack Query
6. **Panelist runner SPA bootstrap**：獨立 build，輕量，大按鈕

### 給 Claude Code 的 context 提醒

當你在 Claude Code 接續開發時，這幾件事一定要保持：

1. **模組獨立性**：新功能進新模組時，先決定它屬於哪個 module。
   跨模組溝通透過 service interface 或 event，**不要**直接 import 別人的 models / repository。
   import-linter 會擋。

2. **每個寫入端點先想 idempotency**：accept `Idempotency-Key` header，Redis 24h cache response。
   特別是 panelist 端的 response submit，網路不穩會 retry。

3. **Study version lock 是寫入路徑 chokepoint**：所有業務驗證集中在這。每加一種 question type
   都要在 lock validator 註冊它的 JSON Schema。

4. **每個分析方法都要有 SME（感官統計專家）驗證**：跑 ANOVA 數字跟 XLSTAT / SAS 對得上才算 done。
   建議找一份已發表論文的 dataset 當 reference。

5. **TIMESERIES_POINT 永遠用 COPY 不用 INSERT**：900 點 INSERT 是 900 個 statement，
   COPY 是一個 batch。差 10-100 倍效能。

6. **Alembic migration 一定要寫 downgrade()**：上線後想 rollback 才不會抓狂。

7. **Panelist token 用 Redis 不要用 JWT**：可以即時 revoke。

### 設計文件對應的 Backlog 位置

- Sprint 0 walking skeleton（這份 skeleton code 已實作）
- Sprint 1-2 MVP-α discrimination ← 接下來做
- Sprint 3-4 MVP-β consumer
- Sprint 5-6 MVP descriptive
- Sprint 7-8 Temporal + scheduling
- Sprint 9-10 Production hardening
- Sprint 11-12 V1.0 polish

每個 Sprint 細項見 [Section 11](#11-product-backlog)。

### 風險清單

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Mixed-model ANOVA 結果跟商用工具對不上 | Med | Critical | Sprint 5 early validate against published datasets |
| TDS/TI dataset 量超過預期 | Low | High | Partition + monitor; TimescaleDB 當 plan B |
| PWA offline sync edge cases | High | Med | 專屬 E2E 測試場景 for network flap recovery |
| 單一開發者卡感官數學 bottleneck | High | High | Pair-program math; document lookup tables |
| OpenAPI 跟 implementation drift | Med | Med | CI step 跑 schemathesis 對 running api |

---

## 文件結束

此份文件由設計討論 → ERD → DDL → API spec → 架構 → backlog → skeleton code 一條龍生出。
有任何決策回頭看不確定為什麼這樣設，搜尋 [Section 2](#2-關鍵設計決策) 或對應段落的 rationale 註解。

祝你 Sprint 1 開發順利。
