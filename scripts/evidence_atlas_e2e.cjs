/* End-to-end browser QA of the real FastAPI app with synthetic connectors.
 *
 * Unlike the DOM and visual scripts, which serve index.html from a stub, this starts
 * tests/e2e_app_server.py (the real app, real headers, real access gate, fake
 * connectors) and drives Chromium through sign-in, searches, tabs and sign-out. It
 * fails on page errors, unexpected console errors (including Content-Security-Policy
 * violations), horizontal overflow and layout regressions. It does not contact any
 * live source and is not accessibility or clinical validation.
 */
'use strict';
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { spawn } = require('node:child_process');
const { chromium } = require('playwright');

const ROOT = path.join(__dirname, '..');
const OUT = process.env.MEDICAL_AI_E2E_OUT || '/tmp/medical-ai-evidence-atlas-e2e';
const TOKEN = 'e2e-synthetic-invite-' + crypto.randomBytes(18).toString('hex');
const QUESTIONS = [
  { text: 'What evidence exists about treatment X?', state: 'Research found, with important limits' },
  { text: 'What dose of treatment X should adults take?', state: 'We cannot verify this safety-related question' },
  { text: 'Is treatment X approved by the TGA in Australia?', state: 'We could not find a suitable source' },
];
const MODES = ['clinician', 'student', 'researcher'];
const VIEWPORTS = [{ name: 'desktop', width: 1280, height: 900 }, { name: 'mobile', width: 390, height: 844 }];

function startServer() {
  const python = process.env.PYTHON || 'python';
  const child = spawn(python, [path.join(ROOT, 'tests/e2e_app_server.py')], {
    cwd: ROOT, env: { ...process.env, MEDICAL_AI_E2E_TOKEN: TOKEN }, stdio: ['ignore', 'pipe', 'pipe'],
  });
  let stderr = '';
  child.stderr.on('data', chunk => { stderr += chunk; });
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('e2e server did not start:\n' + stderr)), 30000);
    child.stdout.on('data', chunk => {
      const match = String(chunk).match(/READY (\d+)/);
      if (match) { clearTimeout(timer); resolve({ child, base: `http://127.0.0.1:${match[1]}` }); }
    });
    child.on('exit', code => { clearTimeout(timer); reject(new Error(`e2e server exited ${code}:\n${stderr}`)); });
  });
}

async function search(page, question, mode) {
  await page.fill('#question', question);
  await page.selectOption('#user-mode', mode);
  await page.click('#submit');
  await page.waitForFunction(() => !document.getElementById('result').hidden
    && !document.getElementById('submit').disabled, null, { timeout: 15000 });
  return (await page.textContent('#state-code')).trim();
}

async function run() {
  fs.mkdirSync(OUT, { recursive: true });
  const { child, base } = await startServer();
  const browser = await chromium.launch();
  const problems = [];
  try {
    for (const vp of VIEWPORTS) {
      const context = await browser.newContext({ viewport: { width: vp.width, height: vp.height }, acceptDownloads: true });
      const page = await context.newPage();
      const expected401 = new Set();
      page.on('pageerror', error => problems.push(`${vp.name} page error: ${error.message}`));
      page.on('console', message => {
        if (message.type() !== 'error') return;
        const text = message.text();
        // Deliberate wrong-code and signed-out requests produce 401 resource errors.
        if (/status of 401/.test(text) && expected401.size) return;
        problems.push(`${vp.name} console error: ${text}`);
      });

      await page.goto(base + '/');
      expected401.add('access');
      await page.fill('#pilot-token', 'not-the-invitation-code-' + 'x'.repeat(10));
      await page.click('button[type=submit]');
      await page.waitForFunction(() => document.getElementById('access-status').textContent.includes('not accepted'));
      expected401.delete('access');
      await page.fill('#pilot-token', TOKEN);
      await page.click('button[type=submit]');
      await page.waitForSelector('#query-form');

      const claimsByMode = new Map();
      for (const mode of MODES) {
        for (const question of QUESTIONS) {
          const state = await search(page, question.text, mode);
          assert.equal(state, question.state, `${vp.name}/${mode}: ${question.text}`);
          // The real /v1/answer-states catalogue supplies the next step for every state.
          const next = (await page.textContent('#state-next')).trim();
          assert.ok(next.startsWith('Next step: '), `${vp.name}/${mode}: no next step for ${question.state}`);
          const claimTexts = await page.$$eval('#answer .claim-text', nodes => nodes.map(node => node.textContent).sort());
          const key = question.text;
          if (!claimsByMode.has(key)) claimsByMode.set(key, claimTexts);
          assert.deepEqual(claimTexts, claimsByMode.get(key), `${vp.name}/${mode}: findings differ between modes`);
        }
      }
      assert.ok(claimsByMode.get(QUESTIONS[0].text).length > 0, `${vp.name}: the supported search showed no finding`);
      // Researcher download: the saved file is the checked result with its trace id.
      await search(page, QUESTIONS[0].text, 'researcher');
      const traceId = (await page.textContent('#record-id')).replace('Search record: ', '').trim();
      assert.match(traceId, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
      const [download] = await Promise.all([page.waitForEvent('download'), page.click('#export-result')]);
      assert.equal(download.suggestedFilename(), `medical-ai-answer-${traceId}.json`);
      const saved = JSON.parse(fs.readFileSync(await download.path(), 'utf8'));
      assert.equal(saved.trace.trace_id, traceId);
      assert.equal(typeof saved.exported_at, 'string');
      assert.ok(saved.use_notice.includes('research'));
      const record = await page.evaluate(async id => {
        const response = await fetch('/v1/evidence/trace/' + id, { credentials: 'same-origin' });
        return { status: response.status, cache: response.headers.get('cache-control'), body: await response.json() };
      }, traceId);
      assert.equal(record.status, 200);
      assert.equal(record.cache, 'no-store');
      assert.equal(record.body.trace_id, traceId);
      assert.equal(JSON.stringify(record.body).toLowerCase().includes(QUESTIONS[0].text.toLowerCase()), false, 'trace record holds the question');
      await search(page, QUESTIONS[0].text, 'clinician');
      const dimensionRows = await page.$$eval('.dimensions dt', nodes => nodes.length);
      assert.ok(dimensionRows >= 6, `${vp.name}: evidence dimensions missing (${dimensionRows} rows)`);
      await page.screenshot({ path: path.join(OUT, `${vp.name}-result.png`), fullPage: true });

      const layout = await page.evaluate(() => {
        const span = document.querySelector('.footer span');
        const last = document.querySelector('.footer span:last-child');
        return {
          overflow: document.documentElement.scrollWidth > window.innerWidth,
          footerLeft: span.getBoundingClientRect().left,
          footerRight: window.innerWidth - last.getBoundingClientRect().right,
        };
      });
      assert.equal(layout.overflow, false, `${vp.name}: horizontal overflow`);
      assert.ok(layout.footerLeft >= 12, `${vp.name}: footer text touches the left edge (${layout.footerLeft}px)`);
      assert.ok(layout.footerRight >= 12, `${vp.name}: footer text touches the right edge (${layout.footerRight}px)`);

      for (const view of ['map', 'directory', 'search']) {
        await page.click(`[data-view=${view}]`);
        assert.equal(await page.isVisible(`#view-${view}`), true, `${vp.name}: ${view} view hidden`);
      }
      await page.click('[data-view=directory]');
      await page.waitForFunction(() => !document.getElementById('directory-note').hidden, null, { timeout: 10000 });
      const live = await page.$$eval('#directory article', cards => cards.filter(card => card.textContent.includes('Searchable now')).map(card => card.querySelector('h3').textContent));
      assert.deepEqual(live, ['PubMed', 'ClinicalTrials.gov'], `${vp.name}: live sources`);
      await page.screenshot({ path: path.join(OUT, `${vp.name}-sources.png`), fullPage: true });
      await page.click('[data-view=search]');

      await page.click('#sign-out');
      await page.waitForSelector('#pilot-token');
      expected401.add('signed-out');
      const status = await page.evaluate(async () => (await fetch('/v1/evidence/query', {
        method: 'POST', headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ question: 'signed out check' }),
      })).status);
      assert.equal(status, 401, `${vp.name}: query after sign-out`);
      await context.close();
    }
  } finally {
    await browser.close();
    child.kill('SIGTERM');
  }
  assert.deepEqual(problems, [], 'Browser problems during end-to-end run');
  console.log(`E2E QA passed: real app, ${VIEWPORTS.length} viewports, ${MODES.length * QUESTIONS.length} searches each, sign-in, tabs, sign-out.`);
}

run().catch(error => { console.error(error); process.exitCode = 1; });
