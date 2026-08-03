-- =============================================================================
-- Sensory & Consumer Research Platform — PostgreSQL DDL
-- Target: PostgreSQL 15+
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";
CREATE EXTENSION IF NOT EXISTS "btree_gist";

-- =============================================================================
-- 0. ENUM types
-- =============================================================================

CREATE TYPE user_role          AS ENUM ('admin','researcher','panel_manager','panelist','viewer');
CREATE TYPE study_method       AS ENUM ('discrimination','descriptive','consumer','tds','ti','mixed');
CREATE TYPE study_version_status AS ENUM ('draft','locked','archived');
CREATE TYPE deployment_mode    AS ENUM ('in_booth','online','hybrid');
CREATE TYPE deployment_status  AS ENUM ('scheduled','open','closed','cancelled');
CREATE TYPE question_type      AS ENUM (
  'line_scale','category','cata','rata','jar','hedonic_9pt','hedonic_face',
  'rank','tds','ti','free_text','demographic',
  'triangle','duo_trio','tetrad','paired_comparison','two_afc','three_afc',
  'dfc','tcata'
);
CREATE TYPE design_type        AS ENUM ('williams','balanced_incomplete_block','complete_block','random','custom','triangle','duo_trio','tetrad','paired_comparison','two_afc','three_afc');
CREATE TYPE session_status     AS ENUM ('not_started','in_progress','completed','abandoned','invalidated','screened_out','quota_full');
CREATE TYPE value_type         AS ENUM ('numeric','integer','text','boolean','json','timeseries_ref');
CREATE TYPE panel_type         AS ENUM ('descriptive','consumer','expert','screening_pool');
CREATE TYPE membership_status  AS ENUM ('candidate','in_training','trained','active','suspended','retired');
CREATE TYPE performance_metric_kind AS ENUM (
  'discrimination','repeatability','agreement_with_panel','panelist_F','panelist_RV'
);
-- schedule_status enum removed — schedule_slots.status is now plain TEXT ('open','booked','cancelled')
CREATE TYPE notification_channel AS ENUM ('email','sms','push','in_app');
CREATE TYPE tds_event          AS ENUM ('start','dominant','stop','check','uncheck');

-- =============================================================================
-- 1. Identity & Access
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "citext";

CREATE TABLE users (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email            CITEXT UNIQUE NOT NULL,
  hashed_password  TEXT,
  full_name        TEXT NOT NULL,
  role             user_role NOT NULL DEFAULT 'viewer',
  locale           TEXT NOT NULL DEFAULT 'en-US',
  is_active        BOOLEAN NOT NULL DEFAULT TRUE,
  last_login_at    TIMESTAMPTZ,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  deleted_at       TIMESTAMPTZ
);
CREATE INDEX idx_users_role ON users(role) WHERE deleted_at IS NULL;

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
-- =============================================================================

CREATE TABLE lexicons (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id UUID REFERENCES organizations(id),
  name            TEXT NOT NULL,
  domain          TEXT,
  description     TEXT,
  is_published    BOOLEAN NOT NULL DEFAULT FALSE,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (organization_id, name)
);

CREATE TABLE attributes (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id UUID REFERENCES organizations(id),
  term            TEXT NOT NULL,
  term_localized  JSONB NOT NULL DEFAULT '{}'::jsonb,
  definition      TEXT,
  anchors         JSONB NOT NULL DEFAULT '{}'::jsonb,
  modality        TEXT,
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
-- =============================================================================

CREATE TABLE products (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id UUID REFERENCES organizations(id),
  name            TEXT NOT NULL,
  brand           TEXT,
  category        TEXT,
  metadata        JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE samples (
  id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  product_id           UUID NOT NULL REFERENCES products(id),
  lot_code             TEXT,
  formulation_version  TEXT,
  prepared_at          TIMESTAMPTZ,
  prepared_by          UUID REFERENCES users(id),
  analytical           JSONB NOT NULL DEFAULT '{}'::jsonb,
  storage_conditions   TEXT,
  notes                TEXT,
  created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_samples_product ON samples(product_id);

-- =============================================================================
-- 4. Studies & Versions
-- =============================================================================

CREATE TABLE studies (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id UUID REFERENCES organizations(id),
  code            TEXT NOT NULL,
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
  schema_snapshot JSONB,
  notes           TEXT,
  created_by      UUID NOT NULL REFERENCES users(id),
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  locked_at       TIMESTAMPTZ,
  locked_by       UUID REFERENCES users(id),
  UNIQUE (study_id, version_no)
);
CREATE INDEX idx_study_versions_status ON study_versions(study_id, status);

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
-- =============================================================================

CREATE TABLE questions (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  study_version_id  UUID NOT NULL REFERENCES study_versions(id) ON DELETE CASCADE,
  block_id          UUID,
  order_no          INT NOT NULL,
  type              question_type NOT NULL,
  code              TEXT,
  prompt            TEXT NOT NULL,
  prompt_localized  JSONB NOT NULL DEFAULT '{}'::jsonb,
  config            JSONB NOT NULL DEFAULT '{}'::jsonb,
  attribute_id      UUID REFERENCES attributes(id),
  per_sample        BOOLEAN NOT NULL DEFAULT FALSE,
  is_required       BOOLEAN NOT NULL DEFAULT TRUE,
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
  value         TEXT,
  attribute_id  UUID REFERENCES attributes(id),
  UNIQUE (question_id, order_no)
);

CREATE TABLE study_attributes (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  study_version_id UUID NOT NULL REFERENCES study_versions(id) ON DELETE CASCADE,
  attribute_id     UUID NOT NULL REFERENCES attributes(id),
  display_order    INT NOT NULL DEFAULT 0,
  scale_override   JSONB,
  is_required      BOOLEAN NOT NULL DEFAULT TRUE,
  UNIQUE (study_version_id, attribute_id)
);

-- =============================================================================
-- 6. Samples in study, blinding, design matrix
-- =============================================================================

CREATE TABLE study_samples (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  study_version_id  UUID NOT NULL REFERENCES study_versions(id) ON DELETE CASCADE,
  sample_id         UUID NOT NULL REFERENCES samples(id),
  internal_code     TEXT NOT NULL,
  default_blind_code TEXT,
  display_order     INT NOT NULL DEFAULT 0,
  UNIQUE (study_version_id, sample_id),
  UNIQUE (study_version_id, internal_code)
);

CREATE TABLE design_matrices (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  study_version_id UUID NOT NULL REFERENCES study_versions(id) ON DELETE CASCADE,
  design_type      design_type NOT NULL,
  parameters       JSONB NOT NULL DEFAULT '{}'::jsonb,
  assignment_table JSONB NOT NULL,
  generated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =============================================================================
-- 7. Deployment
-- =============================================================================

CREATE TABLE deployments (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  study_version_id  UUID NOT NULL REFERENCES study_versions(id),
  name              TEXT NOT NULL,
  mode              deployment_mode NOT NULL,
  status            deployment_status NOT NULL DEFAULT 'scheduled',
  opens_at          TIMESTAMPTZ NOT NULL,
  closes_at         TIMESTAMPTZ NOT NULL,
  target_n          INT,
  access_token      TEXT UNIQUE,
  config            JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_by        UUID NOT NULL REFERENCES users(id),
  created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CHECK (closes_at > opens_at)
);
CREATE INDEX idx_deployments_window ON deployments(opens_at, closes_at) WHERE status IN ('scheduled','open');

-- =============================================================================
-- 8. Panel & Panelists
-- =============================================================================

CREATE TABLE panelists (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id UUID REFERENCES organizations(id),
  user_id         UUID REFERENCES users(id) ON DELETE SET NULL,
  external_id     TEXT,
  display_name    TEXT,
  demographics    JSONB NOT NULL DEFAULT '{}'::jsonb,
  preferences     JSONB NOT NULL DEFAULT '{}'::jsonb,
  contact         JSONB NOT NULL DEFAULT '{}'::jsonb,
  consent         JSONB NOT NULL DEFAULT '{}'::jsonb,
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

CREATE TABLE performance_metrics (
  id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  panel_membership_id  UUID NOT NULL REFERENCES panel_memberships(id) ON DELETE CASCADE,
  study_version_id     UUID REFERENCES study_versions(id),
  attribute_id         UUID REFERENCES attributes(id),
  metric               performance_metric_kind NOT NULL,
  value                NUMERIC NOT NULL,
  meta                 JSONB NOT NULL DEFAULT '{}'::jsonb,
  computed_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_perf_membership ON performance_metrics(panel_membership_id);
CREATE INDEX idx_perf_study      ON performance_metrics(study_version_id);

-- =============================================================================
-- 9. Scheduling
-- =============================================================================

CREATE TABLE schedule_slots (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  deployment_id UUID NOT NULL REFERENCES deployments(id) ON DELETE CASCADE,
  panelist_id   UUID REFERENCES panelists(id),
  booth_label   TEXT NOT NULL,
  slot_time     TIMESTAMPTZ NOT NULL,
  status        TEXT NOT NULL DEFAULT 'open',
  created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (deployment_id, booth_label, slot_time)
);
CREATE INDEX idx_schedule_slots_deployment ON schedule_slots(deployment_id, slot_time);

CREATE TABLE notifications (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  panelist_id   UUID REFERENCES panelists(id) ON DELETE CASCADE,
  user_id       UUID REFERENCES users(id) ON DELETE CASCADE,
  channel       notification_channel NOT NULL,
  subject       TEXT,
  body          TEXT NOT NULL,
  related_type  TEXT,
  related_id    UUID,
  scheduled_for TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  sent_at       TIMESTAMPTZ,
  delivery_meta JSONB NOT NULL DEFAULT '{}'::jsonb,
  CHECK (panelist_id IS NOT NULL OR user_id IS NOT NULL)
);
CREATE INDEX idx_notif_pending ON notifications(scheduled_for) WHERE sent_at IS NULL;

-- =============================================================================
-- 10. Sessions, Servings, Responses, Time-series
-- =============================================================================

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

CREATE TABLE servings (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  session_plan_id UUID NOT NULL REFERENCES session_plans(id) ON DELETE CASCADE,
  study_sample_id UUID NOT NULL REFERENCES study_samples(id),
  position        INT NOT NULL,
  blind_code      TEXT NOT NULL,
  served_at       TIMESTAMPTZ,
  notes           TEXT,
  UNIQUE (session_plan_id, position),
  UNIQUE (session_plan_id, blind_code)
);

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
  ip_hash         TEXT,
  invalidation_reason TEXT,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_sessions_deployment ON sessions(deployment_id, status);
CREATE INDEX idx_sessions_panelist   ON sessions(panelist_id);

-- One row per (deployment, quota, session): a session claims a quota cell the
-- first time its screener answers match the quota condition. Counting claims
-- enforces the quota limit (see deployments.config->'screener'->'quotas').
CREATE TABLE quota_claims (
  deployment_id  UUID NOT NULL REFERENCES deployments(id) ON DELETE CASCADE,
  quota_name     TEXT NOT NULL,
  session_id     UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (deployment_id, quota_name, session_id)
);

CREATE TABLE responses (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id    UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  question_id   UUID NOT NULL REFERENCES questions(id),
  serving_id    UUID REFERENCES servings(id),
  responded_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  duration_ms   INT,
  UNIQUE (session_id, question_id, serving_id)
);
CREATE UNIQUE INDEX uq_responses_session_question_no_serving
  ON responses(session_id, question_id)
  WHERE serving_id IS NULL;
CREATE INDEX idx_responses_question ON responses(question_id);
CREATE INDEX idx_responses_serving  ON responses(serving_id);

CREATE TABLE response_values (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  response_id   UUID NOT NULL REFERENCES responses(id) ON DELETE CASCADE,
  attribute_id  UUID REFERENCES attributes(id),
  option_id     UUID REFERENCES question_options(id),
  value_type    value_type NOT NULL,
  numeric_value NUMERIC,
  integer_value INT,
  text_value    TEXT,
  bool_value    BOOLEAN,
  json_value    JSONB,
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

CREATE TABLE timeseries_points (
  id                 BIGSERIAL PRIMARY KEY,
  response_value_id  UUID NOT NULL REFERENCES response_values(id) ON DELETE CASCADE,
  t_ms               INT NOT NULL,
  attribute_id       UUID REFERENCES attributes(id),
  event              tds_event,
  intensity          NUMERIC
);
CREATE INDEX idx_ts_response_value ON timeseries_points(response_value_id, t_ms);

-- =============================================================================
-- 11. Audit log
-- =============================================================================
CREATE TABLE audit_log (
  id           BIGSERIAL PRIMARY KEY,
  actor_id     UUID REFERENCES users(id),
  action       TEXT NOT NULL,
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
-- 12. Views
-- =============================================================================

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
-- 13. Updated_at trigger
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
