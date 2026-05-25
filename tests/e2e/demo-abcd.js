/**
 * demo-abcd.js — full end-to-end demo: study ABCD
 *   Consumer study (Hedonic 9-pt + CATA), 3 samples, 12 simulated panelists
 *   Analyses: ANOVA, CATA Cochran's Q, Correspondence Analysis
 *   PDF report export
 */
const { chromium } = require('playwright');
const path = require('path');

const BASE = process.env.BASE || 'http://nginx';
const SS = '/screenshots';
const wait = ms => new Promise(r => setTimeout(r, ms));
let n = 0;
const shot = async (page, name) => {
  n++;
  const f = path.join(SS, `abcd_${String(n).padStart(2,'0')}_${name}.png`);
  await page.screenshot({ path: f, fullPage: false });
  console.log(`📸 ${f}`);
};

// ── API helpers ────────────────────────────────────────────────────────────────
// Bearer-auth call (researcher endpoints)
async function api(page, method, path_, body, token) {
  return page.evaluate(async ({ method, path_, body, token, base }) => {
    const r = await fetch(`${base}/api/v1${path_}`, {
      method,
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    });
    const text = await r.text();
    try { return { status: r.status, data: JSON.parse(text) }; }
    catch { return { status: r.status, data: text }; }
  }, { method, path_, body, token, base: BASE });
}

// Deployment-token call (runner endpoints: create panelist / start session)
async function depApi(page, method, path_, body, depToken) {
  return page.evaluate(async ({ method, path_, body, depToken, base }) => {
    const r = await fetch(`${base}/api/v1${path_}`, {
      method,
      headers: {
        'Content-Type': 'application/json',
        'X-Deployment-Token': depToken,
      },
      body: body ? JSON.stringify(body) : undefined,
    });
    const text = await r.text();
    try { return { status: r.status, data: JSON.parse(text) }; }
    catch { return { status: r.status, data: text }; }
  }, { method, path_, body, depToken, base: BASE });
}

// Session-token call (submit response / complete session)
async function sessApi(page, method, path_, body, sessToken) {
  return page.evaluate(async ({ method, path_, body, sessToken, base }) => {
    const r = await fetch(`${base}/api/v1${path_}`, {
      method,
      headers: {
        'Content-Type': 'application/json',
        'X-Session-Token': sessToken,
      },
      body: body ? JSON.stringify(body) : undefined,
    });
    const text = await r.text();
    try { return { status: r.status, data: JSON.parse(text) }; }
    catch { return { status: r.status, data: text }; }
  }, { method, path_, body, sessToken, base: BASE });
}

// ── Main ───────────────────────────────────────────────────────────────────────
(async () => {
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox', '--disable-setuid-sandbox'] });
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();

  try {
    // Navigate first so page.evaluate fetch() has correct origin
    await page.goto(`${BASE}/`);
    await page.waitForLoadState('domcontentloaded');

    // ── 1. Login ──────────────────────────────────────────────────────────────
    console.log('\n=== 1. 登入 ===');
    const loginRes = await api(page, 'POST', '/auth/login', { email: 'admin@example.com', password: 'admin1234' });
    if (loginRes.status !== 200) throw new Error(`Login failed: ${JSON.stringify(loginRes.data)}`);
    const TOKEN = loginRes.data.access_token;
    console.log('✅ 登入成功');

    // ── 2. Create study ABCD ──────────────────────────────────────────────────
    console.log('\n=== 2. 建立研究 ABCD ===');
    const studyCode = `ABCD${Date.now().toString().slice(-4)}`;
    const studyRes = await api(page, 'POST', '/studies', {
      code: studyCode,
      title: 'ABCD',
      method: 'consumer',
      description: '消費者喜好測試 — Hedonic 9-pt + CATA',
    }, TOKEN);
    if (studyRes.status !== 201) throw new Error(`Create study failed: ${JSON.stringify(studyRes.data)}`);
    const studyId = studyRes.data.id;
    console.log(`✅ 研究建立: ${studyId} (${studyCode})`);

    // Get version 1
    const versRes = await api(page, 'GET', `/studies/${studyId}/versions`, null, TOKEN);
    if (!versRes.data || !versRes.data.length) throw new Error('No versions found');
    const version = versRes.data[0];
    const versionId = version.id;   // UUID used for analytics / export
    const vNo = version.version_no; // 1
    console.log(`  版本 ID: ${versionId} (v${vNo}, ${version.status})`);

    // ── 3. Add questions ──────────────────────────────────────────────────────
    console.log('\n=== 3. 新增問題 ===');

    // Q1: Hedonic 9-pt (no options needed)
    const q1Res = await api(page, 'POST', `/studies/${studyId}/versions/${vNo}/questions`, {
      prompt: '整體喜好程度 (Overall Liking)',
      type: 'hedonic_9pt',
      code: 'overall_liking',
      order_no: 1,
      per_sample: true,
      config: {},
    }, TOKEN);
    if (q1Res.status !== 201) throw new Error(`Q1 failed: ${JSON.stringify(q1Res.data)}`);
    const q1Id = q1Res.data.id;
    console.log(`  ✅ Q1 hedonic_9pt: ${q1Id}`);

    // Q2: CATA — include options inline
    const cataTerms = [
      { label: '甜 (Sweet)',   order_no: 1 },
      { label: '酸 (Sour)',    order_no: 2 },
      { label: '苦 (Bitter)',  order_no: 3 },
      { label: '果香 (Fruity)', order_no: 4 },
      { label: '花香 (Floral)', order_no: 5 },
      { label: '奶油 (Creamy)', order_no: 6 },
    ];
    const q2Res = await api(page, 'POST', `/studies/${studyId}/versions/${vNo}/questions`, {
      prompt: '請選擇所有適合的描述詞 (Select all that apply)',
      type: 'cata',
      code: 'attributes',
      order_no: 2,
      per_sample: true,
      config: {},
      options: cataTerms,
    }, TOKEN);
    if (q2Res.status !== 201) throw new Error(`Q2 failed: ${JSON.stringify(q2Res.data)}`);
    const q2Id = q2Res.data.id;
    console.log(`  ✅ Q2 cata (${cataTerms.length} options): ${q2Id}`);

    // ── 4. Add samples ────────────────────────────────────────────────────────
    console.log('\n=== 4. 新增樣品 ===');
    // Use pre-seeded samples from DB (LOT-A/B/C)
    const sampleDefs = [
      { sample_id: 'bbbbbbbb-0000-0000-0000-000000000001', internal_code: 'PRODA', default_blind_code: '101', display_order: 0 },
      { sample_id: 'bbbbbbbb-0000-0000-0000-000000000002', internal_code: 'PRODB', default_blind_code: '202', display_order: 1 },
      { sample_id: 'bbbbbbbb-0000-0000-0000-000000000003', internal_code: 'PRODC', default_blind_code: '303', display_order: 2 },
    ];
    const sampleIds = [];  // study_samples.id values (not samples.id)
    for (const s of sampleDefs) {
      const r = await api(page, 'POST', `/studies/${studyId}/versions/${vNo}/samples`, s, TOKEN);
      if (r.status !== 201) {
        console.log(`  ⚠️  sample ${s.internal_code}: ${r.status} ${JSON.stringify(r.data)}`);
        continue;
      }
      sampleIds.push(r.data.id);
      console.log(`  ✅ ${s.internal_code} (blind ${s.default_blind_code}) → study_sample ${r.data.id}`);
    }
    if (sampleIds.length < 2) throw new Error('Need at least 2 samples');

    // ── 5. Generate design matrix ─────────────────────────────────────────────
    console.log('\n=== 5. 產生設計矩陣 ===');
    const dmRes = await api(page, 'POST', `/studies/${studyId}/versions/${vNo}/design-matrices`, {
      design_type: 'complete_block',
      n_panelists: 12,
    }, TOKEN);
    if (dmRes.status !== 201) throw new Error(`Design matrix failed: ${JSON.stringify(dmRes.data)}`);
    console.log(`  ✅ 設計矩陣: ${dmRes.data.design_type}, ${dmRes.data.assignment_table.length} slots`);

    // ── 6. Lock version ───────────────────────────────────────────────────────
    console.log('\n=== 6. 鎖定版本 ===');
    const lockRes = await api(page, 'POST', `/studies/${studyId}/versions/${vNo}/lock`, null, TOKEN);
    if (lockRes.status !== 200) throw new Error(`Lock failed: ${JSON.stringify(lockRes.data)}`);
    console.log('  ✅ 版本已鎖定');

    // ── 7. Create & open deployment ───────────────────────────────────────────
    console.log('\n=== 7. 建立並開放部署 ===');
    const now = new Date();
    const future = new Date(now.getTime() + 30 * 24 * 3600 * 1000);
    const depRes = await api(page, 'POST', `/studies/${studyId}/versions/${vNo}/deployments`, {
      name: 'ABCD 正式場次',
      mode: 'online',
      opens_at: now.toISOString(),
      closes_at: future.toISOString(),
    }, TOKEN);
    if (depRes.status !== 201) throw new Error(`Deployment failed: ${JSON.stringify(depRes.data)}`);
    const depId = depRes.data.id;
    const depToken = depRes.data.access_token;
    console.log(`  ✅ 部署建立: ${depId}`);

    const openRes = await api(page, 'POST', `/deployments/${depId}/open`, null, TOKEN);
    if (openRes.status !== 200) throw new Error(`Open failed: ${JSON.stringify(openRes.data)}`);
    console.log('  ✅ 部署已開放');

    // ── 8. Simulate 12 panelist sessions ─────────────────────────────────────
    console.log('\n=== 8. 模擬 12 位品評員作答 ===');

    // Hedonic profiles by study_sample_id (index in sampleIds[])
    // sampleIds[0]=PRODA (high liking), [1]=PRODB (mid), [2]=PRODC (low)
    const hedonicByIdx = [
      [8,7,8,9,7,8,8,9,7,8,9,7],  // PRODA: liked
      [5,6,5,4,6,5,5,6,4,5,6,5],  // PRODB: neutral
      [3,2,3,4,2,3,3,2,4,3,2,3],  // PRODC: disliked
    ];
    // CATA profiles: option indices (0=sweet,1=sour,2=bitter,3=fruity,4=floral,5=creamy)
    const cataByIdx = [
      [[0,3,4],[0,3],[0,4],[0,3,4],[0,4],[0,3],[3,4],[0,3,4],[0,4],[0,3],[0,3,4],[0,4]],   // A: sweet/fruity/floral
      [[1,2],[1,2],[1],[2],[1,2],[1,2],[1],[1,2],[2],[1],[1,2],[1,2]],                       // B: sour/bitter
      [[2,5],[5,2],[2],[5,2],[2,5],[2,5],[2],[2,5],[5,2],[2],[2,5],[5,2]],                   // C: bitter/creamy
    ];

    let sessionCount = 0;
    for (let pan = 0; pan < 12; pan++) {
      // Create anonymous panelist
      const panRes = await depApi(page, 'POST', '/run/panelists', { consent_version: 'v1.0' }, depToken);
      if (panRes.status !== 201) {
        console.log(`  ⚠️  pan ${pan+1} create failed: ${panRes.status} ${JSON.stringify(panRes.data)}`);
        continue;
      }
      const panelistId = panRes.data.panelist_id;

      // Start session
      const sessRes = await depApi(page, 'POST', '/run/sessions', { panelist_id: panelistId }, depToken);
      if (sessRes.status !== 201) {
        console.log(`  ⚠️  pan ${pan+1} session failed: ${sessRes.status} ${JSON.stringify(sessRes.data)}`);
        continue;
      }
      const sessId = sessRes.data.session_id;
      const sessToken = sessRes.data.session_token;
      const questionnaire = sessRes.data.questionnaire || {};
      const servings = questionnaire.servings || [];
      const questions = questionnaire.questions || [];

      const hedonicQ = questions.find(q => q.type === 'hedonic_9pt');
      const cataQ    = questions.find(q => q.type === 'cata');

      // Submit response for each serving
      for (const serving of servings) {
        const ssId = serving.study_sample_id;  // study_samples.id UUID
        const ssIdx = sampleIds.indexOf(ssId);
        if (ssIdx === -1) {
          console.log(`  ⚠️  unknown study_sample_id ${ssId}`);
          continue;
        }

        // Hedonic response
        if (hedonicQ) {
          const score = hedonicByIdx[ssIdx][pan];
          await sessApi(page, 'POST', `/run/sessions/${sessId}/responses`, {
            question_id: hedonicQ.id,
            serving_id: serving.id,
            values: [{ value_type: 'numeric', numeric_value: score }],
          }, sessToken);
        }

        // CATA response — one value per selected option (bool_value: true)
        if (cataQ && cataQ.options) {
          const selectedIndices = cataByIdx[ssIdx][pan] ?? [];
          const values = selectedIndices
            .map(i => cataQ.options[i])
            .filter(Boolean)
            .map(opt => ({ value_type: 'boolean', option_id: opt.id, bool_value: true }));
          if (values.length > 0) {
            await sessApi(page, 'POST', `/run/sessions/${sessId}/responses`, {
              question_id: cataQ.id,
              serving_id: serving.id,
              values,
            }, sessToken);
          }
        }
      }

      // Complete session
      const completeRes = await sessApi(page, 'POST', `/run/sessions/${sessId}/complete`, null, sessToken);
      if (completeRes.status !== 200) {
        console.log(`  ⚠️  pan ${pan+1} complete: ${completeRes.status} ${JSON.stringify(completeRes.data)}`);
      }
      sessionCount++;
      process.stdout.write(`  品評員 ${pan+1}/12 完成\r`);
    }
    console.log(`\n  ✅ ${sessionCount} 位品評員作答完畢`);

    // ── 9. Open browser, navigate to study ───────────────────────────────────
    console.log('\n=== 9. 開啟瀏覽器查看研究 ===');
    await page.goto(`${BASE}/`);
    await page.waitForSelector('input[type="email"]', { timeout: 15000 });
    await page.fill('input[type="email"]', 'admin@example.com');
    await page.fill('input[type="password"]', 'admin1234');
    await page.click('button[type="submit"]');
    await page.waitForURL(`**\/studies`, { timeout: 15000 });
    await wait(800);

    await page.goto(`${BASE}/studies/${studyId}`);
    await wait(2500);
    await shot(page, 'study_editor');

    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight / 3));
    await wait(500);
    await shot(page, 'samples_design');

    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight * 2 / 3));
    await wait(500);
    await shot(page, 'deployment_section');
    console.log('✅ 研究頁面截圖完成');

    // ── 10. Run analyses ──────────────────────────────────────────────────────
    console.log('\n=== 10. 執行分析 ===');

    // ANOVA one-way
    const anovaRes = await api(page, 'POST', '/analyses', {
      study_version_id: versionId,
      deployment_id: depId,
      method: 'anova_oneway',
      parameters: { question_code: 'overall_liking' },
    }, TOKEN);
    if (anovaRes.status !== 202) throw new Error(`ANOVA failed: ${anovaRes.status} ${JSON.stringify(anovaRes.data)}`);
    console.log(`  ✅ ANOVA 已提交: ${anovaRes.data.id}`);

    // CATA Cochran's Q
    const cataAnalRes = await api(page, 'POST', '/analyses', {
      study_version_id: versionId,
      deployment_id: depId,
      method: 'cata_cochran',
      parameters: { question_code: 'attributes' },
    }, TOKEN);
    if (cataAnalRes.status !== 202) throw new Error(`CATA failed: ${cataAnalRes.status} ${JSON.stringify(cataAnalRes.data)}`);
    console.log(`  ✅ CATA Cochran's Q 已提交: ${cataAnalRes.data.id}`);

    // Correspondence analysis
    const caRes = await api(page, 'POST', '/analyses', {
      study_version_id: versionId,
      deployment_id: depId,
      method: 'correspondence_analysis',
      parameters: { question_code: 'attributes' },
    }, TOKEN);
    if (caRes.status !== 202) throw new Error(`CA failed: ${caRes.status} ${JSON.stringify(caRes.data)}`);
    console.log(`  ✅ 對應分析已提交: ${caRes.data.id}`);

    // Wait for analyses to complete
    console.log('  等待分析完成...');
    let attempts = 0;
    while (attempts < 20) {
      await wait(3000);
      const listRes = await api(page, 'GET', `/analyses?study_version_id=${versionId}`, null, TOKEN);
      if (!Array.isArray(listRes.data)) break;
      const done  = listRes.data.filter(a => a.status === 'completed').length;
      const failed = listRes.data.filter(a => a.status === 'failed').length;
      const total = listRes.data.length;
      process.stdout.write(`  ${done}/${total} 完成 (${failed} 失敗)\r`);
      if (done + failed >= total && total >= 3) break;
      attempts++;
    }
    console.log('\n  ✅ 分析作業完成');

    // Show analysis results summary
    const finalList = await api(page, 'GET', `/analyses?study_version_id=${versionId}`, null, TOKEN);
    if (Array.isArray(finalList.data)) {
      finalList.data.forEach(a => {
        const sig = a.results?.summary ? JSON.stringify(a.results.summary).slice(0, 80) : '';
        console.log(`  [${a.status}] ${a.method} ${sig}`);
      });
    }

    // ── 11. Screenshot analyses in browser ────────────────────────────────────
    console.log('\n=== 11. 截圖分析圖表 ===');
    await page.goto(`${BASE}/studies/${studyId}`);
    await wait(3000);
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight * 0.55));
    await wait(1500);
    await shot(page, 'analyses_list');

    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await wait(1000);
    await shot(page, 'analyses_bottom');
    console.log('✅ 分析截圖完成');

    // ── 12. Export PDF report ──────────────────────────────────────────────────
    console.log('\n=== 12. 匯出 PDF 報告 ===');
    const exportRes = await api(page, 'POST', '/exports', {
      resource_type: 'study_version',
      resource_id: versionId,
      export_type: 'pdf',
    }, TOKEN);
    if (exportRes.status !== 202) {
      console.log(`  ⚠️  Export: ${exportRes.status} ${JSON.stringify(exportRes.data)}`);
    } else {
      const exportId = exportRes.data.id;
      console.log(`  ✅ PDF 匯出任務已建立: ${exportId}`);
      for (let i = 0; i < 15; i++) {
        await wait(2000);
        const statusRes = await api(page, 'GET', `/exports?resource_id=${versionId}`, null, TOKEN);
        const exp = Array.isArray(statusRes.data) && statusRes.data.find(e => e.id === exportId);
        if (exp?.status === 'completed') {
          console.log(`  ✅ PDF 完成: /api/v1/exports/${exportId}/download`);
          break;
        }
        process.stdout.write(`  等待 PDF... (${exp?.status})\r`);
      }
    }

    // Final screenshot
    await page.goto(`${BASE}/studies/${studyId}`);
    await wait(2000);
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await wait(1500);
    await shot(page, 'export_section');

    await page.goto(`${BASE}/studies`);
    await wait(1500);
    await shot(page, 'study_list_final');

    console.log('\n══════════════════════════════════════════');
    console.log('✅ ABCD 研究完整試跑完成');
    console.log(`   研究 ID     : ${studyId}`);
    console.log(`   研究代碼    : ${studyCode}`);
    console.log(`   版本 ID     : ${versionId}`);
    console.log(`   部署 ID     : ${depId}`);
    console.log(`   品評員      : ${sessionCount} 位`);
    console.log(`   分析        : ANOVA + CATA Cochran's Q + 對應分析`);
    console.log(`   截圖        : ${n} 張`);
    console.log('══════════════════════════════════════════');

  } catch (err) {
    console.error('\n❌ FATAL:', err.message);
    try { await page.screenshot({ path: path.join(SS, 'abcd_99_fatal.png') }); } catch(_) {}
    process.exit(1);
  } finally {
    await browser.close();
  }
})();
