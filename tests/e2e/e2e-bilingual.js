/**
 * e2e-bilingual.js — verify all bilingual (zh-TW / English) dropdown options & buttons
 *
 * Run:
 *   docker run --rm --network sensory-skeleton_default \
 *     --volume "C:/tmp/pw-e2e:/work" --volume "C:/tmp/pw-screenshots:/screenshots" \
 *     --workdir /work mcr.microsoft.com/playwright:v1.51.1-noble node e2e-bilingual.js
 */
const { chromium } = require('playwright');
const path = require('path');

const BASE = process.env.BASE || 'http://nginx';
const SS = '/screenshots';

let n = 0;
const shot = async (page, name) => {
  n++;
  const f = path.join(SS, `bi_${String(n).padStart(2,'0')}_${name}.png`);
  await page.screenshot({ path: f, fullPage: false });
  console.log(`📸 ${f}`);
};
const wait = ms => new Promise(r => setTimeout(r, ms));

let passed = 0, failed = 0;
function check(label, value, expected) {
  const ok = expected.every(e => value.includes(e));
  if (ok) {
    console.log(`  ✅ ${label}`);
    passed++;
  } else {
    console.log(`  ❌ ${label}`);
    console.log(`     Expected to contain: ${expected.join(', ')}`);
    console.log(`     Actual: "${value}"`);
    failed++;
  }
}

(async () => {
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox','--disable-setuid-sandbox'] });
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();

  try {
    // ── Login ─────────────────────────────────────────────────────────────
    console.log('\n=== Login ===');
    await page.goto(`${BASE}/`);
    await page.waitForSelector('input[type="email"]', { timeout: 20000 });
    await page.fill('input[type="email"]', 'admin@example.com');
    await page.fill('input[type="password"]', 'admin1234');
    await page.click('button[type="submit"]');
    await page.waitForURL(`${BASE}/studies`, { timeout: 15000 });
    await wait(1000);
    console.log('✅ Logged in');

    // ── 1. New Study modal — Method dropdown ──────────────────────────────
    console.log('\n=== 1. New Study modal — 研究方法下拉 ===');
    const newBtn = page.locator('button').filter({ hasText: /新建研究|new study/i }).first();
    await newBtn.click();
    await page.locator('[role="dialog"], dialog').waitFor({ timeout: 5000 });
    await wait(400);
    await shot(page, 'new_study_modal');

    const methodSel = page.locator('[role="dialog"] select, dialog select').first();
    const methodOpts = await methodSel.locator('option').allTextContents();
    console.log('  方法選項:', methodOpts.join(' | '));
    check('辨別測試 (Discrimination)', methodOpts.join(' '), ['辨別測試', 'Discrimination']);
    check('描述分析 (Descriptive)',    methodOpts.join(' '), ['描述分析', 'Descriptive']);
    check('消費者測試 (Consumer)',     methodOpts.join(' '), ['消費者測試', 'Consumer']);
    check('TDS 時域主導性',            methodOpts.join(' '), ['TDS 時域主導性']);
    check('TI 時域強度',               methodOpts.join(' '), ['TI 時域強度']);
    check('混合 (Mixed)',              methodOpts.join(' '), ['混合', 'Mixed']);

    // 建立一個新研究進 editor
    const code = `BITEST${Date.now().toString().slice(-5)}`;
    await page.locator('[role="dialog"] input, dialog input').first().fill(code);
    await page.locator('[role="dialog"] input, dialog input').nth(1).fill('中英測試研究');
    await page.locator('[role="dialog"] button, dialog button').filter({ hasText: /建立|create/i }).click();
    await wait(2500);
    const editorUrl = page.url();
    console.log(`\n  Editor URL: ${editorUrl}`);
    if (!editorUrl.includes('/studies/')) {
      console.log('⚠️  未進入 editor，嘗試導覽...');
      const link = page.locator('a').filter({ hasText: '中英測試研究' }).first();
      if (await link.isVisible({ timeout: 3000 }).catch(() => false)) await link.click();
      await wait(1500);
    }
    await shot(page, 'editor_top');

    // ── 2. Question type dropdown ─────────────────────────────────────────
    console.log('\n=== 2. 問題類型下拉 ===');
    await page.evaluate(() => window.scrollTo(0, 0));
    await wait(400);
    const qSelects = page.locator('select');
    const nSelects = await qSelects.count();
    console.log(`  找到 ${nSelects} 個 select`);

    let qTypeOpts = [];
    for (let i = 0; i < nSelects; i++) {
      const opts = await qSelects.nth(i).locator('option').allTextContents();
      const vals = await qSelects.nth(i).locator('option').evaluateAll(els => els.map(e => e.value));
      if (vals.some(v => ['cata','line_scale','hedonic_9pt','triangle'].includes(v))) {
        qTypeOpts = opts;
        console.log(`  問題類型 select #${i}: ${opts.slice(0,5).join(' | ')} ...`);
        break;
      }
    }
    if (qTypeOpts.length > 0) {
      check('線刻度量表 (Line Scale)',     qTypeOpts.join(' '), ['線刻度量表', 'Line Scale']);
      check('CATA 選擇適合分析法',         qTypeOpts.join(' '), ['CATA 選擇適合分析法']);
      check('JAR 恰好適合量表',            qTypeOpts.join(' '), ['JAR 恰好適合量表']);
      check('RATA 強度評分選擇法',         qTypeOpts.join(' '), ['RATA 強度評分選擇法']);
      check('9分喜好量表 (Hedonic 9-pt)',  qTypeOpts.join(' '), ['9分喜好量表', 'Hedonic 9-pt']);
      check('三角測試 (Triangle)',          qTypeOpts.join(' '), ['三角測試', 'Triangle']);
      check('自由填寫 (Free Text)',         qTypeOpts.join(' '), ['自由填寫', 'Free Text']);
      check('人口統計 (Demographic)',       qTypeOpts.join(' '), ['人口統計', 'Demographic']);
      await shot(page, 'question_type_select');
    } else {
      console.log('  ⚠️  未找到問題類型 select（版本可能已鎖定）');
    }

    // ── 3. Design matrix dropdown ─────────────────────────────────────────
    console.log('\n=== 3. 設計矩陣下拉 ===');
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await wait(800);
    await shot(page, 'design_matrix_area');

    const allSelects = page.locator('select');
    const totalSelects = await allSelects.count();
    let dmOpts = [];
    for (let i = 0; i < totalSelects; i++) {
      const vals = await allSelects.nth(i).locator('option').evaluateAll(els => els.map(e => e.value));
      // Design matrix select has 'williams' or 'balanced_incomplete_block' — not in question type select
      if (vals.some(v => ['williams','balanced_incomplete_block','random'].includes(v))) {
        dmOpts = await allSelects.nth(i).locator('option').allTextContents();
        console.log(`  設計類型 select #${i}: ${dmOpts.join(' | ')}`);
        break;
      }
    }
    if (dmOpts.length > 0) {
      check('三角測試 (Triangle) design',                   dmOpts.join(' '), ['三角測試', 'Triangle']);
      check('雙三角測試 (Duo-Trio)',                        dmOpts.join(' '), ['雙三角測試', 'Duo-Trio']);
      check('威廉斯拉丁方格 (Williams Latin Square)',       dmOpts.join(' '), ['威廉斯拉丁方格', 'Williams']);
      check('平衡不完全區塊 (Balanced Incomplete Block)',   dmOpts.join(' '), ['平衡不完全區塊', 'Balanced']);
      check('隨機 (Random)',                                dmOpts.join(' '), ['隨機', 'Random']);
    } else {
      console.log('  ⚠️  未找到設計類型 select（新建 study 需先加樣品）');
    }

    // ── 4. Locked study — analysis / test-type / deployment-mode dropdowns ─
    console.log('\n=== 4. 分析方法下拉（需已鎖定 study）===');
    const lockedStudy = await page.evaluate(async () => {
      for (const k of Object.keys(localStorage)) {
        try {
          const p = JSON.parse(localStorage.getItem(k));
          const jwt = p?.access_token || p?.token;
          if (!jwt) continue;
          const studies = await fetch('/api/v1/studies', { headers: { Authorization: `Bearer ${jwt}` } }).then(r => r.json()).catch(() => []);
          for (const s of (Array.isArray(studies) ? studies : [])) {
            const vers = await fetch(`/api/v1/studies/${s.id}/versions`, { headers: { Authorization: `Bearer ${jwt}` } }).then(r => r.json()).catch(() => []);
            const locked = (Array.isArray(vers) ? vers : []).find(v => v.status === 'locked');
            if (locked) return { studyId: s.id, versionNo: locked.version_no };
          }
        } catch(_) {}
      }
      return null;
    });

    if (lockedStudy) {
      await page.goto(`${BASE}/studies/${lockedStudy.studyId}`);
      await wait(2000);
      await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
      await wait(800);
      await shot(page, 'locked_study_bottom');

      const freshSelects = page.locator('select');
      const freshCount = await freshSelects.count();

      // Analysis methods
      let analysisOpts = [];
      for (let i = 0; i < freshCount; i++) {
        const vals = await freshSelects.nth(i).locator('option').evaluateAll(els => els.map(e => e.value));
        if (vals.some(v => ['binomial_discrimination','cata_cochran','pca','tds_dominance_curves'].includes(v))) {
          analysisOpts = await freshSelects.nth(i).locator('option').allTextContents();
          console.log(`  分析方法 select #${i}: ${analysisOpts.slice(0,4).join(' | ')} ...`);
          break;
        }
      }
      if (analysisOpts.length > 0) {
        check('二項式辨別 (Binomial Discrimination)', analysisOpts.join(' '), ['二項式辨別', 'Binomial Discrimination']);
        check('CATA 科克倫Q',                         analysisOpts.join(' '), ['CATA 科克倫Q', 'Cochran']);
        check('CATA 對應分析',                         analysisOpts.join(' '), ['CATA 對應分析', 'Correspondence']);
        check('JAR 懲罰分析',                          analysisOpts.join(' '), ['JAR 懲罰分析', 'Penalty']);
        check('蜘蛛網圖 (Spider Plot)',                analysisOpts.join(' '), ['蜘蛛網圖', 'Spider']);
        check('主成分分析雙標圖 (PCA Biplot)',         analysisOpts.join(' '), ['主成分分析雙標圖', 'PCA']);
        check('TDS 主導性曲線',                        analysisOpts.join(' '), ['TDS 主導性曲線', 'Dominance']);
        check('TI 參數與均值曲線',                     analysisOpts.join(' '), ['TI 參數與均值曲線', 'Parameters']);
        check('文字頻率 (Text — Word Frequency)',      analysisOpts.join(' '), ['文字頻率', 'Word Frequency']);
        await shot(page, 'analysis_method_select');
      } else {
        console.log('  ⚠️  未找到分析方法 select');
      }

      // Test type dropdown
      let testTypeOpts = [];
      for (let i = 0; i < freshCount; i++) {
        const vals = await freshSelects.nth(i).locator('option').evaluateAll(els => els.map(e => e.value));
        if (vals.some(v => ['triangle','duo_trio','tetrad'].includes(v))) {
          testTypeOpts = await freshSelects.nth(i).locator('option').allTextContents();
          break;
        }
      }
      if (testTypeOpts.length > 0) {
        console.log('\n=== 5. 測試類型下拉 ===');
        console.log('  測試類型:', testTypeOpts.join(' | '));
        check('三角測試 (Triangle, p=1/3)',   testTypeOpts.join(' '), ['三角測試', 'Triangle', '1/3']);
        check('雙三角測試 (Duo-Trio, p=1/2)', testTypeOpts.join(' '), ['雙三角測試', 'Duo-Trio', '1/2']);
      }

      // Deployment mode dropdown
      let depModeOpts = [];
      for (let i = 0; i < freshCount; i++) {
        const vals = await freshSelects.nth(i).locator('option').evaluateAll(els => els.map(e => e.value));
        if (vals.some(v => ['online','hybrid','in_booth'].includes(v))) {
          depModeOpts = await freshSelects.nth(i).locator('option').allTextContents();
          break;
        }
      }
      if (depModeOpts.length > 0) {
        console.log('\n=== 6. 部署模式下拉 ===');
        console.log('  部署模式:', depModeOpts.join(' | '));
        check('線上 (Online)', depModeOpts.join(' '), ['線上', 'Online']);
        check('混合 (Hybrid)', depModeOpts.join(' '), ['混合', 'Hybrid']);
      }
    } else {
      console.log('  ⚠️  沒有已鎖定的 study，跳過分析方法驗證');
    }

    // ── 7. Admin page — role dropdown ─────────────────────────────────────
    console.log('\n=== 7. Admin 角色下拉 ===');
    await page.goto(`${BASE}/admin`);
    await wait(1500);
    await shot(page, 'admin_page');

    const adminSelects = page.locator('select');
    const adminSelectCount = await adminSelects.count();
    let roleOpts = [];
    for (let i = 0; i < adminSelectCount; i++) {
      const vals = await adminSelects.nth(i).locator('option').evaluateAll(els => els.map(e => e.value));
      if (vals.some(v => ['researcher','admin','viewer','panel_manager'].includes(v))) {
        roleOpts = await adminSelects.nth(i).locator('option').allTextContents();
        console.log('  角色選項:', roleOpts.join(' | '));
        break;
      }
    }
    if (roleOpts.length > 0) {
      check('研究員 (Researcher)',           roleOpts.join(' '), ['研究員', 'Researcher']);
      check('評測小組管理員 (Panel Manager)', roleOpts.join(' '), ['評測小組管理員', 'Panel Manager']);
      check('檢視者 (Viewer)',                roleOpts.join(' '), ['檢視者', 'Viewer']);
      check('管理員 (Admin)',                 roleOpts.join(' '), ['管理員', 'Admin']);
    } else {
      console.log('  ⚠️  未找到角色 select');
    }

    // ── 8. Lexicons page — Publish button ─────────────────────────────────
    console.log('\n=== 8. Lexicons 發布按鈕 ===');
    await page.goto(`${BASE}/lexicons`);
    await wait(1500);
    await shot(page, 'lexicons_page');

    const publishBtns = page.locator('button').filter({ hasText: /發布|Publish/i });
    const publishCount = await publishBtns.count();
    if (publishCount > 0) {
      const btnText = await publishBtns.first().textContent();
      console.log(`  發布按鈕文字: "${btnText}"`);
      check('發布 (Publish) button', btnText, ['發布', 'Publish']);
    } else {
      console.log('  ⚠️  未找到發布按鈕（可能詞彙庫已全部發布）');
    }

    // ── Summary ───────────────────────────────────────────────────────────
    console.log(`\n${'='.repeat(50)}`);
    console.log(`✅ 通過: ${passed}  ❌ 失敗: ${failed}`);
    console.log(`${'='.repeat(50)}`);
    if (failed > 0) process.exit(1);

  } catch (err) {
    console.error('\n❌ FATAL:', err.message);
    try { await page.screenshot({ path: path.join(SS, 'bi_99_fatal.png') }); } catch(_) {}
    process.exit(1);
  } finally {
    await browser.close();
  }
})();
