"""Developer documentation: API cookbook served as a rich HTML page."""
from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(prefix="/docs", tags=["Docs"])

# ── Cookbook HTML ─────────────────────────────────────────────────────────────

_COOKBOOK_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>API Cookbook — Sensory Platform</title>
<style>
  *, *::before, *::after { box-sizing: border-box; }
  :root {
    --blue: #2563eb; --blue-lt: #dbeafe; --green: #16a34a; --green-lt: #dcfce7;
    --amber: #d97706; --amber-lt: #fef3c7; --red: #dc2626; --red-lt: #fee2e2;
    --gray-50: #f9fafb; --gray-100: #f3f4f6; --gray-200: #e5e7eb;
    --gray-500: #6b7280; --gray-700: #374151; --gray-900: #111827;
    --font-mono: 'Fira Code', 'Cascadia Code', Consolas, monospace;
    --sidebar-w: 240px;
  }
  body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
         color: var(--gray-900); background: #fff; font-size: 14px; line-height: 1.6; }

  /* ── Sidebar ── */
  nav.sidebar {
    position: fixed; top: 0; left: 0; width: var(--sidebar-w); height: 100vh;
    background: var(--gray-50); border-right: 1px solid var(--gray-200);
    overflow-y: auto; padding: 24px 0;
  }
  .sidebar-brand { padding: 0 20px 16px; font-weight: 700; font-size: 15px; color: var(--blue);
                   border-bottom: 1px solid var(--gray-200); margin-bottom: 12px; }
  .sidebar-brand span { color: var(--gray-500); font-weight: 400; font-size: 11px; display: block; margin-top: 2px; }
  .sidebar a { display: block; padding: 5px 20px; color: var(--gray-700); text-decoration: none;
               font-size: 13px; border-left: 3px solid transparent; }
  .sidebar a:hover, .sidebar a.active { background: var(--blue-lt); color: var(--blue);
                                        border-left-color: var(--blue); }
  .sidebar-section { padding: 12px 20px 4px; font-size: 10px; font-weight: 700; color: var(--gray-500);
                     text-transform: uppercase; letter-spacing: .06em; }

  /* ── Main content ── */
  main { margin-left: var(--sidebar-w); padding: 48px 56px; max-width: calc(var(--sidebar-w) + 860px); }
  h1 { font-size: 26px; color: var(--gray-900); margin: 0 0 8px; }
  h2 { font-size: 18px; color: var(--blue); margin: 48px 0 12px; padding-bottom: 8px;
       border-bottom: 2px solid var(--blue-lt); scroll-margin-top: 24px; }
  h3 { font-size: 14px; color: var(--gray-700); margin: 24px 0 8px; font-weight: 700; }
  p { margin: 0 0 12px; color: var(--gray-700); }
  a { color: var(--blue); }
  ul, ol { padding-left: 20px; margin: 8px 0 12px; }
  li { margin-bottom: 4px; }

  /* ── Code blocks ── */
  pre {
    background: #1e293b; color: #e2e8f0; border-radius: 8px; padding: 20px 24px;
    overflow-x: auto; font-family: var(--font-mono); font-size: 12.5px; line-height: 1.7;
    margin: 0 0 16px; position: relative;
  }
  pre .comment { color: #64748b; }
  pre .method  { color: #38bdf8; font-weight: 700; }
  pre .url     { color: #a5f3fc; }
  pre .header  { color: #86efac; }
  pre .json-k  { color: #fbbf24; }
  pre .json-v  { color: #a5f3fc; }
  pre .json-s  { color: #86efac; }
  pre .json-n  { color: #f472b6; }
  code { font-family: var(--font-mono); background: var(--gray-100); padding: 2px 6px;
         border-radius: 4px; font-size: 12px; color: #c026d3; }

  /* ── Badges ── */
  .method-badge { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 11px;
                  font-weight: 700; font-family: var(--font-mono); margin-right: 6px; }
  .GET    { background: var(--green-lt);  color: var(--green); }
  .POST   { background: var(--blue-lt);   color: var(--blue); }
  .PATCH  { background: var(--amber-lt);  color: var(--amber); }
  .DELETE { background: var(--red-lt);    color: var(--red); }

  /* ── Info boxes ── */
  .info-box { border-left: 4px solid var(--blue); background: var(--blue-lt);
              padding: 12px 16px; border-radius: 0 6px 6px 0; margin: 0 0 16px; font-size: 13px; }
  .warn-box { border-left: 4px solid var(--amber); background: var(--amber-lt);
              padding: 12px 16px; border-radius: 0 6px 6px 0; margin: 0 0 16px; font-size: 13px; }

  /* ── Step flow ── */
  .steps { counter-reset: step; }
  .step  { display: flex; gap: 16px; margin-bottom: 28px; }
  .step::before { counter-increment: step; content: counter(step);
                  min-width: 28px; height: 28px; border-radius: 50%;
                  background: var(--blue); color: #fff;
                  font-size: 12px; font-weight: 700;
                  display: flex; align-items: center; justify-content: center; flex-shrink: 0; margin-top: 2px; }
  .step-body { flex: 1; }
  .step-title { font-weight: 700; font-size: 14px; margin-bottom: 4px; }

  /* ── Response table ── */
  .resp-table { width: 100%; border-collapse: collapse; font-size: 12px; margin-bottom: 16px; }
  .resp-table th { background: var(--gray-50); padding: 6px 12px; text-align: left;
                   border-bottom: 1px solid var(--gray-200); font-size: 11px; font-weight: 700;
                   text-transform: uppercase; color: var(--gray-500); }
  .resp-table td { padding: 6px 12px; border-bottom: 1px solid var(--gray-100); vertical-align: top; }
  .resp-table code { background: none; color: #c026d3; }

  .divider { border: none; border-top: 1px solid var(--gray-200); margin: 40px 0; }

  /* ── Top bar ── */
  .topbar { display: flex; align-items: center; justify-content: space-between; margin-bottom: 28px; }
  .topbar-links a { margin-left: 16px; font-size: 13px; color: var(--blue); text-decoration: none;
                    padding: 6px 14px; border: 1px solid var(--blue-lt); border-radius: 6px;
                    background: var(--blue-lt); font-weight: 600; }
  .topbar-links a:hover { background: var(--blue); color: #fff; }

  @media (max-width: 768px) {
    nav.sidebar { display: none; }
    main { margin-left: 0; padding: 24px 20px; }
  }
</style>
</head>
<body>

<!-- ── Sidebar ── -->
<nav class="sidebar">
  <div class="sidebar-brand">Sensory Platform<span>API Cookbook v1</span></div>
  <div class="sidebar-section">Getting Started</div>
  <a href="#overview">Overview</a>
  <a href="#auth">Authentication</a>
  <a href="#errors">Errors</a>
  <div class="sidebar-section">Recipes</div>
  <a href="#recipe-quickstart">1. Quick Start</a>
  <a href="#recipe-analysis">2. Run an Analysis</a>
  <a href="#recipe-schedule">3. Schedule &amp; Auto-Assign</a>
  <a href="#recipe-export">4. Export Reports</a>
  <a href="#recipe-adv-stats">5. Advanced Statistics</a>
  <a href="#recipe-templates">6. Report Templates</a>
  <div class="sidebar-section">Reference</div>
  <a href="#methods">Analysis Methods</a>
  <a href="#question-types">Question Types</a>
  <a href="#links">Interactive Docs</a>
</nav>

<!-- ── Main ── -->
<main>
  <div class="topbar">
    <div>
      <h1>API Cookbook</h1>
      <p style="margin:0;color:var(--gray-500)">Sensory &amp; Consumer Research Platform — common workflows with curl examples</p>
    </div>
    <div class="topbar-links">
      <a href="/docs">Swagger UI</a>
      <a href="/redoc">ReDoc</a>
    </div>
  </div>

  <!-- ── Overview ── -->
  <h2 id="overview">Overview</h2>
  <p>The Sensory Platform API is a REST API served at <code>/api/v1/</code>.
  All request and response bodies are JSON. Dates are ISO-8601 UTC strings.
  UUIDs are lowercase hyphenated strings.</p>

  <h3>Base URL</h3>
  <pre>http://localhost:8000/api/v1</pre>

  <h3>Common headers</h3>
  <table class="resp-table">
    <thead><tr><th>Header</th><th>Required</th><th>Value</th></tr></thead>
    <tbody>
      <tr><td><code>Authorization</code></td><td>Yes (most routes)</td><td><code>Bearer &lt;access_token&gt;</code></td></tr>
      <tr><td><code>Content-Type</code></td><td>POST / PATCH</td><td><code>application/json</code></td></tr>
      <tr><td><code>Accept</code></td><td>No</td><td><code>application/json</code> (default)</td></tr>
    </tbody>
  </table>

  <!-- ── Auth ── -->
  <h2 id="auth">Authentication</h2>
  <p>The API uses OAuth2 password flow. Exchange credentials for a short-lived JWT access token and
  a long-lived refresh token. Pass the access token as a Bearer token on every subsequent request.</p>

  <h3><span class="method-badge POST">POST</span> /auth/token — get tokens</h3>
  <pre><span class="comment"># Login and capture the access token</span>
<span class="method">curl</span> -s -X POST <span class="url">http://localhost:8000/api/v1/auth/token</span> \\
  -H <span class="header">'Content-Type: application/json'</span> \\
  -d '{<span class="json-k">"email"</span>: <span class="json-s">"researcher@example.com"</span>, <span class="json-k">"password"</span>: <span class="json-s">"s3cret"</span>}' | jq .

<span class="comment"># Save the token</span>
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/token \\
  -H 'Content-Type: application/json' \\
  -d '{"email":"researcher@example.com","password":"s3cret"}' | jq -r .access_token)</pre>

  <h3><span class="method-badge POST">POST</span> /auth/refresh — renew access token</h3>
  <pre><span class="method">curl</span> -s -X POST <span class="url">http://localhost:8000/api/v1/auth/refresh</span> \\
  -H <span class="header">'Content-Type: application/json'</span> \\
  -d '{<span class="json-k">"refresh_token"</span>: <span class="json-s">"&lt;refresh_token&gt;"</span>}' | jq .access_token</pre>

  <!-- ── Errors ── -->
  <h2 id="errors">Error Responses</h2>
  <p>All errors follow RFC 9457 Problem Details. The <code>status</code> field mirrors the HTTP status code.
  Validation errors include a <code>detail</code> array with per-field messages.</p>
  <pre>{
  <span class="json-k">"type"</span>: <span class="json-s">"about:blank"</span>,
  <span class="json-k">"title"</span>: <span class="json-s">"Validation Error"</span>,
  <span class="json-k">"status"</span>: <span class="json-n">422</span>,
  <span class="json-k">"detail"</span>: [
    { <span class="json-k">"path"</span>: <span class="json-s">"method"</span>, <span class="json-k">"code"</span>: <span class="json-s">"invalid"</span>, <span class="json-k">"message"</span>: <span class="json-s">"Unsupported analysis method"</span> }
  ]
}</pre>

  <table class="resp-table">
    <thead><tr><th>Status</th><th>Meaning</th></tr></thead>
    <tbody>
      <tr><td>400</td><td>Bad request (malformed JSON, missing field)</td></tr>
      <tr><td>401</td><td>Missing or expired Bearer token</td></tr>
      <tr><td>403</td><td>Insufficient role for this action</td></tr>
      <tr><td>404</td><td>Resource not found</td></tr>
      <tr><td>409</td><td>Conflict (duplicate, state violation)</td></tr>
      <tr><td>422</td><td>Validation error — check <code>detail</code> array</td></tr>
    </tbody>
  </table>

  <hr class="divider">

  <!-- ═══ RECIPE 1: Quick Start ═══ -->
  <h2 id="recipe-quickstart">Recipe 1 — Quick Start (Study → Deploy → Evaluate)</h2>
  <p>The full lifecycle from creating a study to collecting responses in five steps.</p>

  <div class="steps">
    <div class="step">
      <div class="step-body">
        <div class="step-title">Create a study</div>
        <pre><span class="method">curl</span> -s -X POST <span class="url">http://localhost:8000/api/v1/studies</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> \\
  -H <span class="header">'Content-Type: application/json'</span> \\
  -d '{
    <span class="json-k">"code"</span>: <span class="json-s">"CHOC2024"</span>,
    <span class="json-k">"title"</span>: <span class="json-s">"Chocolate Bar Study"</span>,
    <span class="json-k">"method"</span>: <span class="json-s">"qda"</span>
  }' | jq '{id, code, title}'

STUDY_ID="&lt;id from response&gt;"</pre>
      </div>
    </div>

    <div class="step">
      <div class="step-body">
        <div class="step-title">Add questions to the study version</div>
        <pre><span class="comment"># First get the draft version id</span>
VERSION_ID=$(curl -s <span class="url">http://localhost:8000/api/v1/studies/$STUDY_ID/versions</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> | jq -r '.[0].id')

<span class="comment"># Add a 9-point hedonic scale question</span>
<span class="method">curl</span> -s -X POST <span class="url">http://localhost:8000/api/v1/study-versions/$VERSION_ID/questions</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> \\
  -H <span class="header">'Content-Type: application/json'</span> \\
  -d '{
    <span class="json-k">"order_no"</span>: <span class="json-n">1</span>,
    <span class="json-k">"type"</span>: <span class="json-s">"line_scale"</span>,
    <span class="json-k">"code"</span>: <span class="json-s">"OVERALL"</span>,
    <span class="json-k">"prompt"</span>: <span class="json-s">"Overall liking"</span>,
    <span class="json-k">"per_sample"</span>: <span class="json-n">true</span>,
    <span class="json-k">"is_required"</span>: <span class="json-n">true</span>,
    <span class="json-k">"config"</span>: { <span class="json-k">"min"</span>: <span class="json-n">0</span>, <span class="json-k">"max"</span>: <span class="json-n">15</span>, <span class="json-k">"anchor_lo"</span>: <span class="json-s">"Dislike extremely"</span>, <span class="json-k">"anchor_hi"</span>: <span class="json-s">"Like extremely"</span> }
  }'</pre>
      </div>
    </div>

    <div class="step">
      <div class="step-body">
        <div class="step-title">Add samples &amp; lock the version</div>
        <pre><span class="comment"># Add a sample (internal code must be uppercase alphanumeric)</span>
<span class="method">curl</span> -s -X POST <span class="url">http://localhost:8000/api/v1/study-versions/$VERSION_ID/samples</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> \\
  -H <span class="header">'Content-Type: application/json'</span> \\
  -d '{ <span class="json-k">"sample_id"</span>: <span class="json-s">"&lt;sample-uuid&gt;"</span>, <span class="json-k">"internal_code"</span>: <span class="json-s">"CHOC1"</span> }'

<span class="comment"># Lock version (no more edits after this)</span>
<span class="method">curl</span> -s -X POST <span class="url">http://localhost:8000/api/v1/study-versions/$VERSION_ID/lock</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> \\
  -H <span class="header">'Content-Type: application/json'</span> \\
  -d '{ <span class="json-k">"notes"</span>: <span class="json-s">"Approved for fieldwork"</span> }'</pre>
      </div>
    </div>

    <div class="step">
      <div class="step-body">
        <div class="step-title">Create a deployment</div>
        <pre><span class="method">curl</span> -s -X POST <span class="url">http://localhost:8000/api/v1/study-versions/$VERSION_ID/deployments</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> \\
  -H <span class="header">'Content-Type: application/json'</span> \\
  -d '{
    <span class="json-k">"name"</span>: <span class="json-s">"Panel A — June 2024"</span>,
    <span class="json-k">"mode"</span>: <span class="json-s">"in_booth"</span>,
    <span class="json-k">"opens_at"</span>: <span class="json-s">"2024-06-01T08:00:00Z"</span>,
    <span class="json-k">"closes_at"</span>: <span class="json-s">"2024-06-30T18:00:00Z"</span>,
    <span class="json-k">"target_n"</span>: <span class="json-n">60</span>
  }' | jq '{id, access_token}'

DEPLOYMENT_ID="&lt;id from response&gt;"
ACCESS_TOKEN="&lt;access_token — share this with panelists&gt;"</pre>
      </div>
    </div>

    <div class="step">
      <div class="step-body">
        <div class="step-title">Panelist starts an evaluation session</div>
        <div class="info-box">The runner app (<code>/run?token=&lt;access_token&gt;</code>) handles this automatically.
        For programmatic access the runner API is below.</div>
        <pre><span class="comment"># Start a session (returns session_token for subsequent calls)</span>
<span class="method">curl</span> -s -X POST <span class="url">http://localhost:8000/api/v1/run/sessions</span> \\
  -H <span class="header">'Content-Type: application/json'</span> \\
  -d '{ <span class="json-k">"deployment_token"</span>: <span class="json-s">"&lt;access_token&gt;"</span>, <span class="json-k">"panelist_token"</span>: <span class="json-s">"&lt;opt&gt;"</span> }'</pre>
      </div>
    </div>
  </div>

  <hr class="divider">

  <!-- ═══ RECIPE 2: Analysis ═══ -->
  <h2 id="recipe-analysis">Recipe 2 — Run an Analysis</h2>
  <p>Analyses are asynchronous. POST to enqueue, then poll until <code>status == "completed"</code>.</p>

  <h3>Enqueue an analysis job</h3>
  <pre><span class="method">curl</span> -s -X POST <span class="url">http://localhost:8000/api/v1/analyses</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> \\
  -H <span class="header">'Content-Type: application/json'</span> \\
  -d '{
    <span class="json-k">"study_version_id"</span>: <span class="json-s">"&lt;version-uuid&gt;"</span>,
    <span class="json-k">"deployment_id"</span>:    <span class="json-s">"&lt;deployment-uuid&gt;"</span>,
    <span class="json-k">"method"</span>: <span class="json-s">"anova_oneway"</span>,
    <span class="json-k">"parameters"</span>: { <span class="json-k">"question_code"</span>: <span class="json-s">"OVERALL"</span> }
  }' | jq '{id, status}'

ANALYSIS_ID="&lt;id&gt;"</pre>

  <h3>Poll for results</h3>
  <pre><span class="comment"># Loop until completed or failed (usually &lt;5s for small datasets)</span>
until [ "$(curl -s http://localhost:8000/api/v1/analyses/$ANALYSIS_ID \\
  -H "Authorization: Bearer $TOKEN" | jq -r .status)" != "running" ]; do
  sleep 1
done

<span class="comment"># Fetch result</span>
<span class="method">curl</span> -s <span class="url">http://localhost:8000/api/v1/analyses/$ANALYSIS_ID</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> | jq '.result'</pre>

  <h3>Common analysis parameters</h3>
  <table class="resp-table">
    <thead><tr><th>Method</th><th>Key parameters</th></tr></thead>
    <tbody>
      <tr><td><code>descriptive_stats</code></td><td><code>question_code</code></td></tr>
      <tr><td><code>anova_oneway</code></td><td><code>question_code</code></td></tr>
      <tr><td><code>anova_mixed</code></td><td><code>question_codes</code> (list)</td></tr>
      <tr><td><code>cata_cochran</code></td><td><code>question_code</code></td></tr>
      <tr><td><code>correspondence_analysis</code></td><td><code>question_code</code></td></tr>
      <tr><td><code>jar_penalty</code></td><td><code>jar_code</code>, <code>liking_code</code></td></tr>
      <tr><td><code>pca</code></td><td><code>question_codes</code> (list)</td></tr>
      <tr><td><code>spider_plot</code></td><td><code>question_codes</code> (list)</td></tr>
      <tr><td><code>binomial_discrimination</code></td><td><code>question_code</code>, <code>test_type</code></td></tr>
      <tr><td><code>dprime_thurstonian</code></td><td><code>question_code</code>, <code>test_type</code></td></tr>
      <tr><td><code>tds_dominance_curves</code></td><td><code>question_code</code></td></tr>
      <tr><td><code>ti_parameters</code></td><td><code>question_code</code></td></tr>
    </tbody>
  </table>

  <hr class="divider">

  <!-- ═══ RECIPE 3: Schedule ═══ -->
  <h2 id="recipe-schedule">Recipe 3 — Schedule &amp; Auto-Assign Panelists</h2>

  <h3>Create time slots in bulk</h3>
  <pre><span class="method">curl</span> -s -X POST <span class="url">http://localhost:8000/api/v1/deployments/$DEPLOYMENT_ID/schedule</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> \\
  -H <span class="header">'Content-Type: application/json'</span> \\
  -d '{
    <span class="json-k">"slots"</span>: [
      { <span class="json-k">"slot_time"</span>: <span class="json-s">"2024-06-10T09:00:00Z"</span>, <span class="json-k">"booth_no"</span>: <span class="json-n">1</span> },
      { <span class="json-k">"slot_time"</span>: <span class="json-s">"2024-06-10T09:00:00Z"</span>, <span class="json-k">"booth_no"</span>: <span class="json-n">2</span> },
      { <span class="json-k">"slot_time"</span>: <span class="json-s">"2024-06-10T10:00:00Z"</span>, <span class="json-k">"booth_no"</span>: <span class="json-n">1</span> }
    ]
  }'</pre>

  <h3>Auto-assign panelists (round-robin, conflict-aware)</h3>
  <pre><span class="method">curl</span> -s -X POST \\
  <span class="url">http://localhost:8000/api/v1/deployments/$DEPLOYMENT_ID/schedule/auto-assign</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> \\
  -H <span class="header">'Content-Type: application/json'</span> \\
  -d '{
    <span class="json-k">"panelist_ids"</span>: [<span class="json-s">"&lt;uuid-1&gt;"</span>, <span class="json-s">"&lt;uuid-2&gt;"</span>],
    <span class="json-k">"skip_conflicts"</span>: <span class="json-n">true</span>
  }' | jq '{assigned, skipped}'</pre>

  <h3>Export schedule as CSV</h3>
  <pre><span class="method">curl</span> -s <span class="url">"http://localhost:8000/api/v1/deployments/$DEPLOYMENT_ID/schedule?format=csv"</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> -o schedule.csv</pre>

  <hr class="divider">

  <!-- ═══ RECIPE 4: Export ═══ -->
  <h2 id="recipe-export">Recipe 4 — Export Reports</h2>
  <p>Exports are async jobs. POST to create, poll status, then download when <code>completed</code>.</p>

  <h3>Export a single analysis as PDF</h3>
  <pre><span class="method">curl</span> -s -X POST <span class="url">http://localhost:8000/api/v1/exports</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> \\
  -H <span class="header">'Content-Type: application/json'</span> \\
  -d '{
    <span class="json-k">"resource_type"</span>: <span class="json-s">"analysis"</span>,
    <span class="json-k">"resource_id"</span>:   <span class="json-s">"&lt;analysis-uuid&gt;"</span>,
    <span class="json-k">"export_type"</span>:   <span class="json-s">"pdf"</span>
  }' | jq '{id, status}'

EXPORT_ID="&lt;id&gt;"</pre>

  <h3>Poll &amp; download</h3>
  <pre><span class="comment"># Wait for completion</span>
until [ "$(curl -s http://localhost:8000/api/v1/exports/$EXPORT_ID \\
  -H "Authorization: Bearer $TOKEN" | jq -r .status)" = "completed" ]; do
  sleep 2
done

<span class="comment"># Download PDF</span>
<span class="method">curl</span> -s <span class="url">http://localhost:8000/api/v1/exports/$EXPORT_ID/download</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> \\
  -o "report.pdf"</pre>

  <h3>Export full study version report</h3>
  <pre><span class="method">curl</span> -s -X POST <span class="url">http://localhost:8000/api/v1/exports</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> \\
  -H <span class="header">'Content-Type: application/json'</span> \\
  -d '{
    <span class="json-k">"resource_type"</span>: <span class="json-s">"study_version"</span>,
    <span class="json-k">"resource_id"</span>:   <span class="json-s">"&lt;version-uuid&gt;"</span>,
    <span class="json-k">"export_type"</span>:   <span class="json-s">"pdf"</span>
  }'</pre>

  <div class="info-box">If a default <strong>report template</strong> is configured for your organisation,
  it is automatically applied to all PDF exports (custom CSS + header HTML).</div>

  <hr class="divider">

  <!-- ═══ RECIPE 5: Advanced Stats ═══ -->
  <h2 id="recipe-adv-stats">Recipe 5 — Advanced Statistics</h2>

  <h3>Friedman Rank Test</h3>
  <pre><span class="comment"># Rank data must be integer responses per panelist per sample</span>
<span class="method">curl</span> -s -X POST <span class="url">http://localhost:8000/api/v1/analyses</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> \\
  -H <span class="header">'Content-Type: application/json'</span> \\
  -d '{
    <span class="json-k">"study_version_id"</span>: <span class="json-s">"&lt;version-uuid&gt;"</span>,
    <span class="json-k">"deployment_id"</span>:    <span class="json-s">"&lt;deployment-uuid&gt;"</span>,
    <span class="json-k">"method"</span>: <span class="json-s">"friedman_rank"</span>,
    <span class="json-k">"parameters"</span>: { <span class="json-k">"question_code"</span>: <span class="json-s">"RANK_Q"</span>, <span class="json-k">"alpha"</span>: <span class="json-n">0.05</span> }
  }'</pre>

  <h3>Bradley-Terry preference model</h3>
  <pre><span class="comment"># Derives pairwise wins from hedonic score comparisons within each panelist</span>
<span class="method">curl</span> -s -X POST <span class="url">http://localhost:8000/api/v1/analyses</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> \\
  -H <span class="header">'Content-Type: application/json'</span> \\
  -d '{
    <span class="json-k">"study_version_id"</span>: <span class="json-s">"&lt;version-uuid&gt;"</span>,
    <span class="json-k">"deployment_id"</span>:    <span class="json-s">"&lt;deployment-uuid&gt;"</span>,
    <span class="json-k">"method"</span>: <span class="json-s">"bradley_terry"</span>,
    <span class="json-k">"parameters"</span>: { <span class="json-k">"question_code"</span>: <span class="json-s">"OVERALL"</span> }
  }'</pre>

  <h3>External Preference Mapping (PREFMAP)</h3>
  <pre><span class="comment"># Maps consumer hedonic scores onto a QDA PCA space
# Requires two deployments: one QDA, one consumer hedonic</span>
<span class="method">curl</span> -s -X POST <span class="url">http://localhost:8000/api/v1/analyses</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> \\
  -H <span class="header">'Content-Type: application/json'</span> \\
  -d '{
    <span class="json-k">"study_version_id"</span>: <span class="json-s">"&lt;version-uuid&gt;"</span>,
    <span class="json-k">"method"</span>: <span class="json-s">"preference_mapping"</span>,
    <span class="json-k">"parameters"</span>: {
      <span class="json-k">"qda_deployment_id"</span>:      <span class="json-s">"&lt;qda-deployment-uuid&gt;"</span>,
      <span class="json-k">"consumer_deployment_id"</span>: <span class="json-s">"&lt;consumer-deployment-uuid&gt;"</span>,
      <span class="json-k">"qda_question_codes"</span>:     [<span class="json-s">"SWEET"</span>, <span class="json-s">"BITTER"</span>, <span class="json-s">"AROMA"</span>],
      <span class="json-k">"hedonic_question_code"</span>:  <span class="json-s">"OVERALL"</span>,
      <span class="json-k">"model"</span>:                  <span class="json-s">"vector"</span>
    }
  }'</pre>

  <div class="info-box">Set <code>"model": "ideal"</code> for the quadratic ideal-point model.
  The vector model fits <em>hedonic ~ b0 + b1·PC1 + b2·PC2</em>;
  the ideal-point model adds quadratic and cross terms.</div>

  <h3>Multiple Factor Analysis (MFA)</h3>
  <pre><span class="comment"># Groups question codes into named blocks (e.g. one block per panel or instrument)
# Each block is independently scaled before global PCA</span>
<span class="method">curl</span> -s -X POST <span class="url">http://localhost:8000/api/v1/analyses</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> \\
  -H <span class="header">'Content-Type: application/json'</span> \\
  -d '{
    <span class="json-k">"study_version_id"</span>: <span class="json-s">"&lt;version-uuid&gt;"</span>,
    <span class="json-k">"method"</span>: <span class="json-s">"mfa"</span>,
    <span class="json-k">"parameters"</span>: {
      <span class="json-k">"blocks"</span>: {
        <span class="json-k">"Panel A"</span>:    [<span class="json-s">"SWEET_A"</span>, <span class="json-s">"BITTER_A"</span>, <span class="json-s">"AROMA_A"</span>],
        <span class="json-k">"Panel B"</span>:    [<span class="json-s">"SWEET_B"</span>, <span class="json-s">"BITTER_B"</span>, <span class="json-s">"AROMA_B"</span>],
        <span class="json-k">"Instrument"</span>: [<span class="json-s">"MOISTURE"</span>, <span class="json-s">"HARDNESS"</span>]
      },
      <span class="json-k">"n_components"</span>: <span class="json-n">2</span>
    }
  }'</pre>

  <hr class="divider">

  <!-- ═══ RECIPE 6: Templates ═══ -->
  <h2 id="recipe-templates">Recipe 6 — Report Templates</h2>
  <p>Create a branded CSS override + header block; mark it as default to apply it automatically to all PDF exports.</p>

  <h3>Create a template</h3>
  <pre><span class="method">curl</span> -s -X POST <span class="url">http://localhost:8000/api/v1/report-templates</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> \\
  -H <span class="header">'Content-Type: application/json'</span> \\
  -d '{
    <span class="json-k">"name"</span>: <span class="json-s">"Acme Corp Branding"</span>,
    <span class="json-k">"is_default"</span>: <span class="json-n">true</span>,
    <span class="json-k">"css_override"</span>: "h1, h2 { color: #c0392b; } h2 { border-color: #f1948a; } .page { font-family: Georgia, serif; }",
    <span class="json-k">"header_html"</span>: "&lt;div style=\\"display:flex;align-items:center;gap:12px;margin-bottom:16px\\"&gt;&lt;img src=\\"data:image/png;base64,...\\" style=\\"height:36px\\"&gt;&lt;span style=\\"font-size:18px;font-weight:700\\"&gt;Acme Corp&lt;/span&gt;&lt;/div&gt;"
  }' | jq '{id, is_default}'</pre>

  <h3>List &amp; manage templates</h3>
  <pre><span class="comment"># List all templates for your org</span>
<span class="method">curl</span> -s <span class="url">http://localhost:8000/api/v1/report-templates</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> | jq '.[] | {id, name, is_default}'

<span class="comment"># Change default to another template</span>
<span class="method">curl</span> -s -X PATCH <span class="url">http://localhost:8000/api/v1/report-templates/&lt;template-id&gt;</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span> \\
  -H <span class="header">'Content-Type: application/json'</span> \\
  -d '{ <span class="json-k">"is_default"</span>: <span class="json-n">true</span> }'

<span class="comment"># Delete a template</span>
<span class="method">curl</span> -s -X DELETE <span class="url">http://localhost:8000/api/v1/report-templates/&lt;template-id&gt;</span> \\
  -H <span class="header">"Authorization: Bearer $TOKEN"</span></pre>

  <hr class="divider">

  <!-- ── Analysis Methods Reference ── -->
  <h2 id="methods">Analysis Methods Reference</h2>
  <table class="resp-table">
    <thead><tr><th>Method</th><th>Input data</th><th>Result highlights</th></tr></thead>
    <tbody>
      <tr><td><code>descriptive_stats</code></td><td>Any numeric question</td><td>mean, SD, N per sample</td></tr>
      <tr><td><code>binomial_discrimination</code></td><td>Correct/incorrect responses</td><td>p-value, d′, test type</td></tr>
      <tr><td><code>dprime_thurstonian</code></td><td>Correct/incorrect responses</td><td>d′, β, standard error</td></tr>
      <tr><td><code>anova_oneway</code></td><td>Numeric question, ≥2 samples</td><td>F, p, η², post-hoc Holm</td></tr>
      <tr><td><code>anova_mixed</code></td><td>Multiple numeric questions</td><td>RM-ANOVA per attribute, η²</td></tr>
      <tr><td><code>cata_cochran</code></td><td>CATA (checkbox) question</td><td>Cochran Q, frequency heatmap</td></tr>
      <tr><td><code>correspondence_analysis</code></td><td>CATA question</td><td>CA biplot, explained inertia</td></tr>
      <tr><td><code>jar_penalty</code></td><td>JAR scale + liking question</td><td>Penalty scores, mean drop</td></tr>
      <tr><td><code>spider_plot</code></td><td>Multiple numeric questions</td><td>Radar chart data per sample</td></tr>
      <tr><td><code>pca</code></td><td>Multiple numeric questions</td><td>PC scores, loadings, % var</td></tr>
      <tr><td><code>mfa</code></td><td>Multiple blocks of questions</td><td>Global + partial coordinates, block inertia</td></tr>
      <tr><td><code>tds_dominance_curves</code></td><td>TDS time-series question</td><td>Dominance rate curves, significance bands</td></tr>
      <tr><td><code>ti_parameters</code></td><td>TI time-series question</td><td>Imax, Tmax, AUC, onset/decay slopes</td></tr>
      <tr><td><code>friedman_rank</code></td><td>Integer rank question</td><td>χ², p, Nemenyi CD, post-hoc matrix</td></tr>
      <tr><td><code>bradley_terry</code></td><td>Hedonic scores → pairwise wins</td><td>Worth scores, ranking, win-rate matrix</td></tr>
      <tr><td><code>preference_mapping</code></td><td>QDA + consumer hedonic data</td><td>Consumer vectors/ideal points, R²</td></tr>
    </tbody>
  </table>

  <!-- ── Question Types ── -->
  <h2 id="question-types">Question Types</h2>
  <table class="resp-table">
    <thead><tr><th>Type string</th><th>Config keys</th><th>Notes</th></tr></thead>
    <tbody>
      <tr><td><code>line_scale</code></td><td><code>min, max, anchor_lo, anchor_hi</code></td><td>Continuous slider</td></tr>
      <tr><td><code>category</code></td><td><code>options</code> list</td><td>Single-select radio</td></tr>
      <tr><td><code>multi_select</code></td><td><code>options</code> list</td><td>CATA checkbox grid</td></tr>
      <tr><td><code>ranking</code></td><td><code>options</code> list</td><td>Drag-to-rank, stores integer rank</td></tr>
      <tr><td><code>jar_scale</code></td><td><code>anchor_lo, anchor_hi, n_points</code></td><td>JAR 5-point scale</td></tr>
      <tr><td><code>text</code></td><td><code>max_length</code></td><td>Free text comment</td></tr>
      <tr><td><code>tds</code></td><td><code>attributes, duration_s</code></td><td>Time-Dominance Sensing</td></tr>
      <tr><td><code>time_intensity</code></td><td><code>attribute, duration_s, sample_rate_hz</code></td><td>Continuous TI trace</td></tr>
    </tbody>
  </table>

  <!-- ── Links ── -->
  <h2 id="links">Interactive Documentation</h2>
  <ul>
    <li><a href="/docs">Swagger UI</a> — Try every endpoint directly in the browser with request builder</li>
    <li><a href="/redoc">ReDoc</a> — Clean read-only reference with full schema explorer</li>
    <li><a href="/openapi.json">openapi.json</a> — Machine-readable OpenAPI 3.1 schema (import into Postman, Stoplight, etc.)</li>
  </ul>

  <div class="warn-box">
    <strong>Postman / Insomnia tip:</strong> Import <code>GET /openapi.json</code> directly as an OpenAPI 3.1 collection.
    Set a collection-level variable <code>access_token</code> and add <code>Authorization: Bearer {{access_token}}</code>
    as a collection header.
  </div>
</main>

<script>
  // Highlight active sidebar link based on scroll position
  const headings = [...document.querySelectorAll('h2[id]')];
  const links = [...document.querySelectorAll('.sidebar a')];
  function update() {
    const y = window.scrollY + 80;
    let active = headings[0];
    for (const h of headings) { if (h.offsetTop <= y) active = h; }
    links.forEach(a => a.classList.toggle('active', a.getAttribute('href') === '#' + (active?.id ?? '')));
  }
  window.addEventListener('scroll', update, { passive: true });
  update();
</script>
</body>
</html>"""


@router.get("/cookbook", response_class=HTMLResponse, include_in_schema=False)
async def cookbook() -> str:
    """Developer cookbook — common workflows with curl examples."""
    return _COOKBOOK_HTML
