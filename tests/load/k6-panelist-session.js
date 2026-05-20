/**
 * Epic 9.6 — Load Test: 30 concurrent panelists, triangle discrimination test
 *
 * Pass criteria (from backlog):
 *   p95 submit_response < 500 ms
 *   p95 session_start   < 1000 ms
 *   error rate          < 1 %
 *
 * Prerequisites:
 *   - k6 installed (https://grafana.com/docs/k6/latest/get-started/installation/)
 *   - API running with seed data (make dev → make seed-dev, or use prod with ADMIN_* env vars)
 *   - Seeded sample IDs present (api/seed.py creates them on first run)
 *
 * Usage:
 *   k6 run tests/load/k6-panelist-session.js
 *   BASE_URL=https://staging.example.com k6 run tests/load/k6-panelist-session.js
 *   k6 run --out csv=results/load-$(date +%Y%m%dT%H%M).csv tests/load/k6-panelist-session.js
 *   k6 run --out experimental-prometheus-rw tests/load/k6-panelist-session.js  # → Grafana
 */
import http from 'k6/http'
import { check, sleep } from 'k6'
import { Trend, Rate, Counter } from 'k6/metrics'

// ── Config ────────────────────────────────────────────────────────────────────

const BASE_URL       = __ENV.BASE_URL       || 'http://localhost'
const ADMIN_EMAIL    = __ENV.ADMIN_EMAIL    || 'admin@example.com'
const ADMIN_PASSWORD = __ENV.ADMIN_PASSWORD || 'admin1234'

// Fixed IDs from api/seed.py — always present after `make seed-dev`
const SAMPLE_A_ID = 'bbbbbbbb-0000-0000-0000-000000000001'
const SAMPLE_B_ID = 'bbbbbbbb-0000-0000-0000-000000000002'

// ── Custom metrics ─────────────────────────────────────────────────────────────

const sessionStartMs  = new Trend('session_start_ms', true)
const submitMs        = new Trend('submit_response_ms', true)
const completeMs      = new Trend('complete_session_ms', true)
const errors          = new Rate('panelist_errors')
const sessionsOk      = new Counter('sessions_completed_ok')

// ── Load shape & thresholds ───────────────────────────────────────────────────

export const options = {
  scenarios: {
    panelist_sessions: {
      executor: 'ramping-vus',
      startVUs: 0,
      stages: [
        { duration: '30s', target: 30 },   // ramp-up
        { duration: '2m',  target: 30 },   // sustained peak (30 concurrent panelists)
        { duration: '30s', target: 0 },    // ramp-down
      ],
    },
  },
  thresholds: {
    // ── Primary pass criteria ─────────────────────────────────────────────────
    'submit_response_ms':          ['p(95)<500'],
    // ── Secondary ─────────────────────────────────────────────────────────────
    'session_start_ms':            ['p(95)<1000'],
    'complete_session_ms':         ['p(95)<500'],
    'panelist_errors':             ['rate<0.01'],
    // ── Named-request aliases (visible in k6 cloud / Grafana) ─────────────────
    'http_req_duration{name:consent}':  ['p(95)<500'],
    'http_req_duration{name:start}':    ['p(95)<1000'],
    'http_req_duration{name:submit}':   ['p(95)<500'],
    'http_req_duration{name:complete}': ['p(95)<500'],
    'http_req_failed':                  ['rate<0.01'],
  },
}

// ── Setup: create study fixture once, share deployment token with all VUs ─────

export function setup() {
  const tag = `LDT${Date.now()}`   // unique code per run (pattern: ^[A-Z0-9_-]+$)

  // 1. Admin login
  const loginRes = http.post(
    `${BASE_URL}/api/v1/auth/login`,
    JSON.stringify({ email: ADMIN_EMAIL, password: ADMIN_PASSWORD }),
    { headers: { 'Content-Type': 'application/json' } },
  )
  if (!check(loginRes, { 'login 200': (r) => r.status === 200 })) {
    throw new Error(`Login failed: ${loginRes.status} — ${loginRes.body}`)
  }
  const { access_token } = loginRes.json()
  const auth = {
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${access_token}`,
    },
  }

  // 2. Create study (also auto-creates version_no=1 as draft)
  const studyRes = http.post(
    `${BASE_URL}/api/v1/studies`,
    JSON.stringify({ code: tag, title: `Load Test ${tag}`, method: 'discrimination' }),
    auth,
  )
  if (!check(studyRes, { 'create study 201': (r) => r.status === 201 })) {
    throw new Error(`Create study failed: ${studyRes.status} — ${studyRes.body}`)
  }
  const study = studyRes.json()
  const vno = 1  // auto-created by create_study handler

  // 3. Add triangle question to version 1
  const qRes = http.post(
    `${BASE_URL}/api/v1/studies/${study.id}/versions/${vno}/questions`,
    JSON.stringify({
      code: 'Q1',
      prompt: 'Select the odd sample out',
      type: 'triangle',
      is_required: true,
      per_sample: false,
      config: {},
    }),
    auth,
  )
  if (!check(qRes, { 'create question 201': (r) => r.status === 201 })) {
    throw new Error(`Create question failed: ${qRes.status} — ${qRes.body}`)
  }
  const question = qRes.json()

  // 4. Link seeded samples A + B as study samples
  const ssARes = http.post(
    `${BASE_URL}/api/v1/studies/${study.id}/versions/${vno}/samples`,
    JSON.stringify({ sample_id: SAMPLE_A_ID, internal_code: 'A', display_order: 1 }),
    auth,
  )
  const ssBRes = http.post(
    `${BASE_URL}/api/v1/studies/${study.id}/versions/${vno}/samples`,
    JSON.stringify({ sample_id: SAMPLE_B_ID, internal_code: 'B', display_order: 2 }),
    auth,
  )
  if (
    !check(ssARes, { 'add sample A 201': (r) => r.status === 201 }) ||
    !check(ssBRes, { 'add sample B 201': (r) => r.status === 201 })
  ) {
    throw new Error(`Add samples failed: A=${ssARes.status} B=${ssBRes.status}`)
  }

  // 5. Generate triangle design matrix (120 slots → buffer for ramp iterations)
  const dmRes = http.post(
    `${BASE_URL}/api/v1/studies/${study.id}/versions/${vno}/design-matrices`,
    JSON.stringify({ design_type: 'triangle', n_panelists: 120, parameters: {} }),
    auth,
  )
  if (!check(dmRes, { 'design matrix 201': (r) => r.status === 201 })) {
    throw new Error(`Design matrix failed: ${dmRes.status} — ${dmRes.body}`)
  }

  // 6. Lock version
  const lockRes = http.post(
    `${BASE_URL}/api/v1/studies/${study.id}/versions/${vno}/lock`,
    JSON.stringify({}),
    auth,
  )
  if (!check(lockRes, { 'lock version 200': (r) => r.status === 200 })) {
    throw new Error(`Lock version failed: ${lockRes.status} — ${lockRes.body}`)
  }

  // 7. Create deployment (window: now → +3 h, plenty of time for the test)
  const now   = new Date()
  const later = new Date(now.getTime() + 3 * 60 * 60 * 1000)
  const depRes = http.post(
    `${BASE_URL}/api/v1/studies/${study.id}/versions/${vno}/deployments`,
    JSON.stringify({
      name: `Load Test Dep ${tag}`,
      mode: 'online',
      opens_at: now.toISOString(),
      closes_at: later.toISOString(),
      target_n: 120,
    }),
    auth,
  )
  if (!check(depRes, { 'create deployment 201': (r) => r.status === 201 })) {
    throw new Error(`Create deployment failed: ${depRes.status} — ${depRes.body}`)
  }
  const dep = depRes.json()

  // 8. Open deployment
  const openRes = http.post(`${BASE_URL}/api/v1/deployments/${dep.id}/open`, null, auth)
  if (!check(openRes, { 'open deployment 200': (r) => r.status === 200 })) {
    throw new Error(`Open deployment failed: ${openRes.status}`)
  }
  const openDep = openRes.json()

  console.log(`✓ Test fixture created — deployment: ${dep.id}  token: ${openDep.access_token}`)

  return {
    deploymentToken: openDep.access_token,
    questionId: question.id,
  }
}

// ── VU default: consent → session → respond → complete ───────────────────────

export default function (data) {
  const { deploymentToken, questionId } = data

  const depHeaders = {
    headers: {
      'Content-Type': 'application/json',
      'X-Deployment-Token': deploymentToken,
    },
  }

  // ── Step 1: Consent → create anonymous panelist ───────────────────────────
  const pRes = http.post(
    `${BASE_URL}/api/v1/run/panelists`,
    JSON.stringify({ consent_version: 'v1.0', client_info: {} }),
    { ...depHeaders, tags: { name: 'consent' } },
  )
  if (!check(pRes, { 'panelist 201': (r) => r.status === 201 })) {
    errors.add(1)
    return
  }
  const { panelist_id } = pRes.json()

  // ── Step 2: Start session ─────────────────────────────────────────────────
  const t0 = Date.now()
  const sRes = http.post(
    `${BASE_URL}/api/v1/run/sessions`,
    JSON.stringify({ panelist_id, locale: 'en', client_info: {} }),
    { ...depHeaders, tags: { name: 'start' } },
  )
  sessionStartMs.add(Date.now() - t0)

  if (!check(sRes, { 'session 201': (r) => r.status === 201 })) {
    errors.add(1)
    return
  }
  const { session_id, session_token, questionnaire } = sRes.json()

  const sessHeaders = {
    headers: {
      'Content-Type': 'application/json',
      'X-Session-Token': session_token,
    },
  }

  // Simulate reading / tasting time (1–4 s)
  sleep(Math.random() * 3 + 1)

  // ── Step 3: Submit response ────────────────────────────────────────────────
  // Pick the first serving from the questionnaire (any answer is valid for load test)
  const servings    = (questionnaire && questionnaire.servings) ? questionnaire.servings : []
  const serving     = servings[0] || null
  const blindCode   = serving ? serving.blind_code : 'XXX'
  const servingId   = serving ? serving.id : null

  const t1 = Date.now()
  const rRes = http.post(
    `${BASE_URL}/api/v1/run/sessions/${session_id}/responses`,
    JSON.stringify({
      question_id: questionId,
      serving_id: servingId,
      duration_ms: Math.floor(Math.random() * 5000 + 1000),
      values: [{ value_type: 'text', text_value: blindCode }],
    }),
    { ...sessHeaders, tags: { name: 'submit' } },
  )
  submitMs.add(Date.now() - t1)

  if (!check(rRes, { 'response 201': (r) => r.status === 201 })) {
    errors.add(1)
    return
  }

  sleep(0.5)

  // ── Step 4: Complete session ───────────────────────────────────────────────
  const t2 = Date.now()
  const cRes = http.post(
    `${BASE_URL}/api/v1/run/sessions/${session_id}/complete`,
    null,
    { ...sessHeaders, tags: { name: 'complete' } },
  )
  completeMs.add(Date.now() - t2)

  if (check(cRes, { 'complete 200': (r) => r.status === 200 })) {
    sessionsOk.add(1)
  } else {
    errors.add(1)
  }

  sleep(1)
}

// ── Teardown: nothing to clean up (test data is disposable) ──────────────────
// export function teardown(data) {}
