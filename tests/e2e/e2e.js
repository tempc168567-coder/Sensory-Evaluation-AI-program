const { chromium } = require('playwright');
const path = require('path');

const BASE = process.env.BASE || 'http://nginx';
const SS = '/screenshots';

let n = 0;
const shot = async (page, name) => {
  n++;
  const f = path.join(SS, `${String(n).padStart(2,'0')}_${name}.png`);
  await page.screenshot({ path: f });
  console.log(`📸 ${f}`);
};
const wait = ms => new Promise(r => setTimeout(r, ms));

(async () => {
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox','--disable-setuid-sandbox'] });
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  const consoleErrors = [];
  const failedRequests = [];
  page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()); });
  page.on('requestfailed', r => failedRequests.push(`${r.method()} ${r.url()} → ${r.failure()?.errorText}`));

  try {
    // ── 1. Login ─────────────────────────────────────────────────────
    console.log('\n=== 1. Login ===');
    await page.goto(`${BASE}/`);
    await page.waitForSelector('input[type="email"]', { timeout: 20000 });
    await shot(page, 'login');

    await page.fill('input[type="email"]', 'admin@example.com');
    await page.fill('input[type="password"]', 'admin1234');
    await page.click('button[type="submit"]');
    await page.waitForURL(`${BASE}/studies`, { timeout: 15000 });
    await wait(800);
    await shot(page, 'study_list');
    console.log('✅ Logged in.');

    // ── 2. Open first existing study ─────────────────────────────────
    console.log('\n=== 2. Open study editor ===');
    const firstStudyId = await page.evaluate(async () => {
      for (const k of Object.keys(localStorage)) {
        const v = localStorage.getItem(k);
        try {
          const p = JSON.parse(v);
          if (p && (p.access_token || p.token)) {
            const jwt = p.access_token || p.token;
            const r = await fetch('/api/v1/studies', { headers: { Authorization: `Bearer ${jwt}` } });
            const d = await r.json();
            const arr = Array.isArray(d) ? d : (d.items || []);
            return arr.length > 0 ? arr[0].id : null;
          }
        } catch(_) {}
      }
      // Try cookies/session storage
      const r = await fetch('/api/v1/studies');
      if (r.ok) { const d = await r.json(); const a = Array.isArray(d)?d:(d.items||[]); return a[0]?.id||null; }
      return null;
    });
    console.log(`  First study ID: ${firstStudyId}`);

    const viewAllLinks = page.locator('a, button').filter({ hasText: /view all|查看全部/i });
    const nLinks = await viewAllLinks.count();
    console.log(`  "View all" elements: ${nLinks}`);
    if (nLinks > 0) {
      await viewAllLinks.first().click();
      await wait(2000);
    } else if (firstStudyId) {
      await page.goto(`${BASE}/studies/${firstStudyId}`);
      await wait(2000);
    }
    await shot(page, 'study_editor');
    console.log(`✅ Study editor: ${page.url()}`);

    // ── 3. Scroll through editor sections ────────────────────────────
    console.log('\n=== 3. Editor sections ===');
    const qSection = page.locator('h2, h3, [class*="section"]', { hasText: /question|問題/i }).first();
    if (await qSection.isVisible({ timeout: 3000 }).catch(() => false)) {
      await qSection.scrollIntoViewIfNeeded();
      await shot(page, 'questions_section');
      console.log('✅ Questions section');
    }
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await wait(600);
    await shot(page, 'deployment_section');
    const tokenEl = await page.locator('input[readonly]').first().inputValue().catch(() => null);
    const codeEl = await page.locator('code').first().textContent().catch(() => null);
    console.log(`  Token/link in UI: ${(tokenEl || codeEl || '').slice(0, 80)}`);

    // ── 4. Create a new study via the modal ───────────────────────────
    console.log('\n=== 4. Create New Study ===');
    await page.goto(`${BASE}/studies`);
    await wait(800);

    const newStudyBtn = page.locator('button', { hasText: /新增研究|new study/i }).first();
    await newStudyBtn.click();
    await wait(500);
    const dialog = page.locator('dialog, [role="dialog"]').first();
    await dialog.waitFor({ timeout: 5000 });
    await shot(page, 'new_study_modal');

    const uniqueCode = `PW${Date.now().toString().slice(-6)}`;
    await dialog.locator('input').first().fill(uniqueCode);
    await dialog.locator('input').nth(1).fill('UI Created Test Study');
    const methodSel = dialog.locator('select').first();
    const methodOpts = await methodSel.locator('option').allTextContents();
    const discOpt = methodOpts.find(o => /discrimination/i.test(o));
    if (discOpt) await methodSel.selectOption({ label: discOpt });

    await shot(page, 'new_study_filled');
    await dialog.locator('button', { hasText: /建立|create/i }).click();
    await wait(2000);
    await shot(page, 'after_create_study');
    const postCreateUrl = page.url();
    console.log(`✅ After create. URL: ${postCreateUrl}`);

    // ── 5. Study editor walk ──────────────────────────────────────────
    console.log('\n=== 5. Study editor full walk ===');
    let editorUrl = postCreateUrl;
    if (!editorUrl.includes('/studies/')) {
      const newCard = page.locator('a, button').filter({ hasText: /UI Created Test Study/i }).first();
      if (await newCard.isVisible({ timeout: 3000 }).catch(() => false)) {
        await newCard.click();
        await wait(1500);
        editorUrl = page.url();
      }
    }
    if (editorUrl.includes('/studies/')) {
      await page.evaluate(() => window.scrollTo(0, 0));
      await shot(page, 'editor_top');
      const headings = await page.locator('h2, h3, h4').allTextContents();
      console.log('  Headings:', headings.slice(0, 10).join(' | '));
      await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight / 2));
      await shot(page, 'editor_mid');
      await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
      await wait(400);
      await shot(page, 'editor_bottom');
      console.log('✅ Editor sections captured');
    } else {
      console.log('⚠️  Did not navigate into editor');
    }

    // ── 6. Runner SPA — no-token ──────────────────────────────────────
    console.log('\n=== 6. Runner SPA (no token) ===');
    const runner = await ctx.newPage();
    const runnerErrors = [];
    const runnerFailed = [];
    runner.on('console', m => { if (m.type() === 'error') runnerErrors.push(m.text()); });
    runner.on('requestfailed', r => runnerFailed.push(`${r.method()} ${r.url()} → ${r.failure()?.errorText}`));
    await runner.goto(`${BASE}/run/`);
    await wait(1500);
    await runner.screenshot({ path: path.join(SS, `${String(++n).padStart(2,'0')}_runner_no_token.png`) });
    const noTokenText = await runner.locator('body').textContent();
    console.log('  No-token message:', noTokenText.replace(/\s+/g,' ').slice(0,120).trim());

    // ── 7. Runner SPA — with valid token ──────────────────────────────
    console.log('\n=== 7. Runner SPA (with token) ===');

    // First: create a fresh panelist via API so we can complete a full session
    const depInfo = await runner.evaluate(async () => {
      const loginR = await fetch('/api/v1/auth/login', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: 'admin@example.com', password: 'admin1234' })
      });
      const { access_token } = await loginR.json();

      // Find open deployment
      const studies = await fetch('/api/v1/studies', {
        headers: { Authorization: `Bearer ${access_token}` }
      }).then(r => r.json());

      for (const study of (Array.isArray(studies) ? studies : [])) {
        const vers = await fetch(`/api/v1/studies/${study.id}/versions`, {
          headers: { Authorization: `Bearer ${access_token}` }
        }).then(r => r.json()).catch(() => []);
        for (const v of (Array.isArray(vers) ? vers : [])) {
          if (v.status !== 'locked') continue;
          const deps = await fetch(`/api/v1/studies/${study.id}/versions/${v.version_no}/deployments`, {
            headers: { Authorization: `Bearer ${access_token}` }
          }).then(r => r.json()).catch(() => []);
          const open = (Array.isArray(deps) ? deps : []).find(d => d.status === 'open');
          if (!open) continue;

          // Create a fresh panelist for this study
          const newCode = `PWPANELIST-${Date.now()}`;
          const panResp = await fetch('/api/v1/panelists', {
            method: 'POST',
            headers: {
              Authorization: `Bearer ${access_token}`,
              'Content-Type': 'application/json'
            },
            body: JSON.stringify({ name: 'PW Test Panelist', email: `pw${Date.now()}@test.com` })
          }).then(r => r.json()).catch(() => null);
          console.log('[dep-info] panelist create:', JSON.stringify(panResp));

          return {
            depToken: open.access_token,
            depId: open.id,
            studyTitle: study.title,
            panelistId: panResp?.id || null,
            accessToken: access_token
          };
        }
      }
      return null;
    });

    console.log('  Open deployment found:', JSON.stringify(depInfo));

    if (depInfo) {
      // Track runner network requests for debugging
      runner.on('response', async resp => {
        const url = resp.url();
        if (url.includes('/api/v1/') && resp.status() >= 400) {
          let body = '';
          try { body = await resp.text(); } catch(_) {}
          runnerErrors.push(`HTTP ${resp.status()} ${url} → ${body.slice(0,200)}`);
        }
      });

      await runner.goto(`${BASE}/run/?token=${depInfo.depToken}`);
      await wait(2500);
      await runner.screenshot({ path: path.join(SS, `${String(++n).padStart(2,'0')}_runner_loaded.png`) });
      const rb = await runner.locator('body').textContent();
      console.log('  Runner body preview:', rb.replace(/\s+/g,' ').slice(0,200).trim());

      const startBtn = runner.locator('button', { hasText: /start|開始/i }).first();
      const hasStart = await startBtn.isVisible({ timeout: 6000 }).catch(() => false);
      console.log('  Start button visible:', hasStart);

      if (hasStart) {
        // Use newly created panelist UUID, or fall back to a seeded one
        const panToUse = depInfo.panelistId || 'cccccccc-0000-0000-0000-000000000001';
        console.log(`  Using panelist ID: ${panToUse}`);

        const panIdInput = runner.locator('input[placeholder*="xxx"], input[type="text"], input[name*="panelist"], input[id*="panelist"]').first();
        const hasPanInput = await panIdInput.isVisible({ timeout: 2000 }).catch(() => false);
        if (hasPanInput) {
          await panIdInput.fill(panToUse);
          console.log('  Filled panelist ID');
        } else {
          // Check all inputs
          const allInputs = await runner.locator('input').count();
          console.log(`  Input count: ${allInputs}`);
          if (allInputs > 0) {
            await runner.locator('input').first().fill(panToUse);
            console.log('  Filled first available input');
          }
        }
        await shot(runner, 'runner_start_screen');
        await startBtn.click();
        console.log('  Clicked Start — waiting 4s...');
        await wait(4000);
        await runner.screenshot({ path: path.join(SS, `${String(++n).padStart(2,'0')}_runner_cups.png`) });

        const bodyAfterStart = await runner.locator('body').textContent();
        console.log('  Body after start:', bodyAfterStart.replace(/\s+/g,' ').slice(0,300).trim());

        // Find cup buttons — text is "Sample###" or bare "###"
        const cupBtns = runner.locator('button').filter({ hasText: /Sample\d+|\b\d{3}\b/ });
        const nCups = await cupBtns.count();
        console.log(`  Cup buttons found: ${nCups}`);
        const allBtns = await runner.locator('button').allTextContents();
        console.log('  All button texts:', allBtns.slice(0, 10));

        if (nCups >= 1) {
          const cup1Text = (await cupBtns.nth(0).textContent()).trim();
          await cupBtns.nth(0).click();
          await wait(800);
          await runner.screenshot({ path: path.join(SS, `${String(++n).padStart(2,'0')}_cup_selected.png`) });
          console.log(`✅ Cup selected: "${cup1Text}"`);

          const confirmBtn = runner.locator('button', { hasText: /confirm|submit|確認|next|continue|送出/i }).first();
          const hasConfirm = await confirmBtn.isVisible({ timeout: 3000 }).catch(() => false);
          if (hasConfirm) {
            await confirmBtn.click();
            await wait(3000);
            await runner.screenshot({ path: path.join(SS, `${String(++n).padStart(2,'0')}_after_confirm.png`) });
            console.log('✅ Confirmed selection');

            const doneText = await runner.locator('body').textContent();
            const isComplete = /thank|complet|finish|謝謝|完成/i.test(doneText);
            console.log(`  Complete screen: ${isComplete}`);
            if (isComplete) {
              await runner.screenshot({ path: path.join(SS, `${String(++n).padStart(2,'0')}_COMPLETE.png`) });
              console.log('✅ COMPLETE SCREEN VISIBLE');
            } else {
              console.log('  Body:', doneText.replace(/\s+/g,' ').slice(0,300).trim());
            }
          } else {
            console.log('⚠️  Confirm button not found');
            const btns2 = await runner.locator('button').allTextContents();
            console.log('  Buttons after cup click:', btns2.slice(0, 10));
          }
        } else {
          console.log('⚠️  No cup buttons found');
          await runner.screenshot({ path: path.join(SS, `${String(++n).padStart(2,'0')}_runner_no_cups.png`) });
        }
      } else {
        console.log('⚠️  Start button not visible');
        await runner.screenshot({ path: path.join(SS, `${String(++n).padStart(2,'0')}_runner_no_start.png`) });
      }

      // Runner errors
      if (runnerErrors.length > 0) {
        console.log('\n--- Runner API errors ---');
        runnerErrors.slice(0, 5).forEach(e => console.log(' ', e.slice(0, 160)));
      }
      if (runnerFailed.length > 0) {
        console.log('\n--- Runner failed requests ---');
        runnerFailed.slice(0, 5).forEach(e => console.log(' ', e.slice(0, 160)));
      }
    } else {
      console.log('⚠️  No open deployment found');
    }

    // ── Summary ───────────────────────────────────────────────────────
    console.log('\n=== Console Errors (main page) ===');
    if (consoleErrors.length === 0) {
      console.log('  None');
    } else {
      consoleErrors.slice(0, 8).forEach(e => console.log('  ❌', e.slice(0, 120)));
    }
    console.log('\n✅ Frontend e2e complete.');

  } catch (err) {
    console.error('\n❌ FATAL:', err.message, err.stack);
    try { await page.screenshot({ path: path.join(SS, '99_fatal.png') }); } catch(_) {}
    process.exit(1);
  } finally {
    await browser.close();
  }
})();
