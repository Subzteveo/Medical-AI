/* Automated accessibility checks of the real app with synthetic connectors (chunk C13).
 *
 * Runs against the real FastAPI app (scripts/evidence_atlas_server.cjs) and checks:
 *   - axe-core (WCAG 2.0, 2.1 and 2.2 A/AA rules) on six pages, failing on any
 *     serious or critical violation and recording every violation;
 *   - a keyboard walkthrough: Tab order, the arrow-key tab pattern, and a visible focus
 *     indicator on every focused element, before and after a search;
 *   - reflow at 320 CSS px (WCAG 1.4.10) and 640 CSS px (200% of 1280): no horizontal scroll.
 *
 * The test browser context sets bypassCSP so axe-core can be injected. The app's
 * Content-Security-Policy is unchanged and is exercised by scripts/evidence_atlas_e2e.cjs.
 *
 * This is automated testing only. It is not a WCAG conformance claim, not an
 * accessibility audit, and not testing with real assistive technology.
 * Writes report.json; it contains no question, answer or passage text.
 */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const { startServer } = require('./evidence_atlas_server.cjs');

const AXE_PATH = require.resolve('axe-core/axe.min.js');
const AXE_VERSION = JSON.parse(fs.readFileSync(path.join(path.dirname(AXE_PATH), 'package.json'), 'utf8')).version;
const OUT = process.env.MEDICAL_AI_A11Y_OUT || '/tmp/medical-ai-evidence-atlas-a11y';
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'];
const BLOCKING = new Set(['serious', 'critical']);
const SUPPORTED = 'What evidence exists about treatment X?';
const WITHHELD = 'What dose of treatment X should adults take?';
const REFLOW_WIDTHS = [320, 640];
const REQUIRED_TAB_ORDER = ['sign-out', 'tab-search', 'question', 'user-mode', 'submit'];

const failures = [];
const fail = message => { failures.push(message); };

async function signIn(page, base, token) {
  await page.goto(base + '/');
  await page.fill('#pilot-token', token);
  await page.click('button[type=submit]');
  await page.waitForSelector('#query-form');
}

async function search(page, question) {
  await page.fill('#question', question);
  await page.click('#submit');
  await waitForResult(page);
}

async function waitForResult(page) {
  await page.waitForFunction(() => !document.getElementById('result').hidden
    && !document.getElementById('submit').disabled, null, { timeout: 15000 });
}

/** Visits the six pages in order, calling visit(page, name) on each. */
async function walkPages(browser, base, token, viewport, visit) {
  const context = await browser.newContext({ viewport, bypassCSP: true });
  try {
    const page = await context.newPage();
    await page.goto(base + '/');
    await page.waitForSelector('#pilot-token');
    await visit(page, 'access page (signed out)');
    await signIn(page, base, token);
    await visit(page, 'search (empty)');
    await search(page, SUPPORTED);
    await visit(page, 'result (supported)');
    await search(page, WITHHELD);
    await visit(page, 'result (withheld)');
    await page.click('[data-view=map]');
    await visit(page, 'how it works');
    await page.click('[data-view=directory]');
    await page.waitForFunction(() => !document.getElementById('directory-note').hidden, null, { timeout: 10000 });
    await visit(page, 'sources');
  } finally {
    await context.close();
  }
}

async function runAxe(page) {
  const present = await page.evaluate(() => typeof window.axe !== 'undefined');
  if (!present) await page.addScriptTag({ path: AXE_PATH });
  return page.evaluate(async tags => {
    const result = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
    return {
      version: window.axe.version,
      violations: result.violations.map(item => ({
        id: item.id, impact: item.impact, nodes: item.nodes.length,
        targets: item.nodes.slice(0, 5).map(node => node.target.join(' ')),
      })),
    };
  }, TAGS);
}

async function focusInfo(page) {
  return page.evaluate(() => {
    const el = document.activeElement;
    if (!el || el === document.body || el === document.documentElement) return null;
    const box = el.getBoundingClientRect();
    const style = getComputedStyle(el);
    const hiddenByStyle = style.visibility === 'hidden' || style.display === 'none' || Boolean(el.closest('[hidden]'));
    const inViewport = box.right > 0 && box.bottom > 0 && box.left < window.innerWidth && box.top < window.innerHeight;
    const outline = style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) > 0;
    const shadow = style.boxShadow !== 'none';
    const href = el.getAttribute('href');
    return {
      key: el.id || el.tagName.toLowerCase() + (href ? `[href=${href}]` : ''),
      tag: el.tagName.toLowerCase(),
      inPassport: Boolean(el.closest('details.passport')),
      visible: box.width > 0 && box.height > 0 && !hiddenByStyle && inViewport,
      indicator: outline || shadow,
    };
  });
}

function checkStop(context, info) {
  if (info === null) { fail(`keyboard: ${context}: focus is on the page body, not on an element`); return; }
  if (!info.visible) fail(`keyboard: ${context}: ${info.key} has focus but is not visible`);
  if (!info.indicator) fail(`keyboard: ${context}: ${info.key} has focus but no visible focus indicator`);
}

/** Presses Tab once. Tabbing past the last control leaves the document (focus on body), which is not a failure. */
async function pressTab(page, context, record) {
  await page.keyboard.press('Tab');
  const info = await focusInfo(page);
  if (info !== null) {
    checkStop(context, info);
    record.push(info.key);
  }
  return info;
}

async function keyboardWalk(browser, base, token) {
  const report = { tab_order: [], tab_keys: [], after_search: { focused: null, to_passport: [], reached_passport: false, reached_sign_out: false } };
  // The page sets scroll-behavior:smooth and turns it off for prefers-reduced-motion. Emulating that
  // preference makes focus scrolling instant, so a control is measured where it ends up.
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, bypassCSP: true, reducedMotion: 'reduce' });
  try {
    const page = await context.newPage();
    await signIn(page, base, token);
    await page.goto(base + '/');
    await page.waitForSelector('#query-form');
    await page.evaluate(() => { if (document.activeElement) document.activeElement.blur(); });

    for (let i = 0; i < 14 && !report.tab_order.includes('submit'); i += 1) await pressTab(page, 'fresh workbench', report.tab_order);
    let cursor = 0;
    for (const key of report.tab_order) if (key === REQUIRED_TAB_ORDER[cursor]) cursor += 1;
    if (cursor !== REQUIRED_TAB_ORDER.length) {
      fail(`keyboard: Tab order from a fresh workbench does not reach ${REQUIRED_TAB_ORDER.join(', ')} in that order (saw ${report.tab_order.join(', ')})`);
    }

    // The tabs follow the ARIA tabs pattern: Tab reaches the selected tab, arrow keys move between tabs.
    await page.focus('#tab-search');
    const arrows = [['ArrowRight', 'tab-map'], ['ArrowRight', 'tab-directory'], ['ArrowRight', 'tab-search'], ['End', 'tab-directory'], ['Home', 'tab-search']];
    for (const [key, expected] of arrows) {
      await page.keyboard.press(key);
      const info = await focusInfo(page);
      checkStop(`after ${key}`, info);
      report.tab_keys.push(info ? info.key : null);
      if (!info || info.key !== expected) fail(`keyboard: ${key} on the tabs should focus ${expected}, focused ${info ? info.key : 'nothing'}`);
    }

    await page.fill('#question', SUPPORTED);
    await page.focus('#submit');
    await page.keyboard.press('Enter');
    await waitForResult(page);
    const landed = await focusInfo(page);
    checkStop('after a search', landed);
    report.after_search.focused = landed ? landed.key : null;

    for (let i = 0; i < 250 && !(report.after_search.reached_passport && report.after_search.reached_sign_out); i += 1) {
      const info = await pressTab(page, 'after a search', report.after_search.to_passport);
      if (!info) continue;
      if (info.tag === 'summary' && info.inPassport) report.after_search.reached_passport = true;
      if (info.key === 'sign-out') report.after_search.reached_sign_out = true;
    }
    if (!report.after_search.reached_passport) fail('keyboard: the evidence passport summary was not reached by Tab after a search');
    if (!report.after_search.reached_sign_out) fail('keyboard: sign-out was not reached by Tab after a search');
  } finally {
    await context.close();
  }
  return report;
}

/** Positive control: axe must report violations on a page that has them, or its zero counts mean nothing. */
async function axeControl(browser) {
  const context = await browser.newContext({ bypassCSP: true });
  try {
    const page = await context.newPage();
    await page.setContent('<!doctype html><html><body><img src="x.png"><button></button><input type="text"></body></html>');
    const found = await runAxe(page);
    const ids = found.violations.map(item => item.id);
    for (const expected of ['html-has-lang', 'image-alt', 'button-name', 'label']) {
      if (!ids.includes(expected)) fail(`axe control: a deliberately faulty page did not report ${expected} (axe is not detecting)`);
    }
    return ids.length;
  } finally {
    await context.close();
  }
}

async function run() {
  fs.mkdirSync(OUT, { recursive: true });
  const server = await startServer();
  let browser;
  const report = { axe_version: AXE_VERSION, tags: TAGS, control_violation_groups: 0, pages: [], keyboard: {}, reflow: {}, failures };
  try {
    // Launch inside the try: if the browser will not start, the server started above must still be stopped,
    // or its open pipes keep Node running instead of reporting the failure.
    browser = await chromium.launch();
    report.control_violation_groups = await axeControl(browser);
    await walkPages(browser, server.url, server.token, { width: 1280, height: 900 }, async (page, name) => {
      const found = await runAxe(page);
      if (found.version !== AXE_VERSION) fail(`axe: the page ran axe ${found.version}, expected ${AXE_VERSION}`);
      report.pages.push({ name, violations: found.violations });
      for (const item of found.violations) {
        if (BLOCKING.has(item.impact)) fail(`axe: ${name}: ${item.id} (${item.impact}) on ${item.nodes} node(s): ${item.targets.join(' | ')}`);
      }
    });

    report.keyboard = await keyboardWalk(browser, server.url, server.token);

    for (const width of REFLOW_WIDTHS) {
      report.reflow[width] = [];
      await walkPages(browser, server.url, server.token, { width, height: 800 }, async (page, name) => {
        const measured = await page.evaluate(() => ({ scroll_width: document.documentElement.scrollWidth, inner_width: window.innerWidth }));
        const ok = measured.scroll_width <= measured.inner_width;
        report.reflow[width].push({ name, ...measured, ok });
        if (!ok) fail(`reflow: ${name} at ${width}px scrolls horizontally (${measured.scroll_width}px wide)`);
      });
    }
  } finally {
    if (browser) await browser.close();
    await server.stop();
    fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify(report, null, 2) + '\n');
  }
  const counted = report.pages.reduce((total, entry) => total + entry.violations.length, 0);
  console.log(`axe ${AXE_VERSION}: ${report.pages.length} pages, ${counted} violation group(s) recorded (${report.pages.map(entry => `${entry.name}: ${entry.violations.length}`).join('; ')}).`);
  if (failures.length) {
    console.error(`Accessibility QA FAILED with ${failures.length} problem(s):`);
    for (const message of failures) console.error(' - ' + message);
    process.exitCode = 1;
    return;
  }
  console.log(`Accessibility QA passed: axe on ${report.pages.length} pages, keyboard walkthrough, reflow at ${REFLOW_WIDTHS.join(' and ')} px. Report: ${path.join(OUT, 'report.json')}`);
}

run().catch(error => { console.error(error); process.exitCode = 1; });
