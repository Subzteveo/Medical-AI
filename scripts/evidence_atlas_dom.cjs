/* DOM execution complements browser QA; it does not establish visual/accessibility compliance. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { JSDOM, VirtualConsole } = require('jsdom');
const { fixtures, supportedFixture, mutations, unsafeUrls } = require('./provenance_test_cases.cjs');
const html = fs.readFileSync(process.env.MEDICAL_AI_HTML_PATH || path.join(__dirname, '../src/medical_ai/static/index.html'), 'utf8');

async function run() {
  const failures = [], errors = [];
  const virtualConsole = new VirtualConsole();
  virtualConsole.on('jsdomError', error => errors.push(error.message));
  let payload;
  const dom = new JSDOM(html, { url: 'https://fixture.invalid/', runScripts: 'dangerously', virtualConsole,
    beforeParse(window) { window.fetch = async () => ({ ok: true, json: async () => structuredClone(payload) }); },
  });
  const { window } = dom, document = window.document;
  for (const name of ['positive', ...Object.keys(mutations)]) {
    payload = structuredClone(supportedFixture);
    if (mutations[name]) mutations[name](payload);
    document.getElementById('question').value = 'Synthetic integrity fixture';
    document.getElementById('query-form').dispatchEvent(new window.Event('submit', { cancelable: true }));
    await new Promise(resolve => setImmediate(resolve));
    try {
      assert.equal(document.getElementById('submit').disabled, false);
      assert.equal(document.getElementById('result').hidden, false);
      const answer = document.getElementById('answer').textContent;
      const state = document.getElementById('state-code').textContent;
      if (name === 'positive') {
        assert.ok(answer.includes(supportedFixture.claims[0].claim_text));
        assert.equal(state, 'Research found, with important limits');
        assert.ok(document.querySelectorAll('#sources a').length > 0);
        assert.equal(document.querySelectorAll('.passport').length, payload.claims.length);
        assert.ok(document.querySelector('.passport blockquote').textContent.includes(payload.passages[0].text));
        assert.equal(document.querySelector('.passport mark').textContent, payload.claims[0].claim_text);
        assert.ok(document.querySelector('.passport').textContent.includes('Original source'));
        assert.ok(document.querySelector('.passport a').href.startsWith('https://'));
        assert.equal(document.querySelector('.passport').textContent.includes('Policy digest'), false);
        assert.ok(document.getElementById('boundaries').textContent.includes('Study quality not assessed'));
        assert.ok(document.getElementById('boundaries').textContent.includes('Australian medicine rules not checked'));
        assert.ok(document.getElementById('boundaries').textContent.includes('Not a complete comparison of studies'));
      } else {
        assert.equal(answer.includes(supportedFixture.claims[0].claim_text), false, 'Invalid claim disclosed');
        assert.equal(state, 'We could not check the source details');
        assert.equal(document.querySelectorAll('#sources a').length, 0);
        assert.equal(document.querySelectorAll('.passport').length, 0);
        assert.ok(document.getElementById('boundaries').textContent.includes('Source details could not be checked'));
      }
      assert.ok([...document.querySelectorAll('#result a')].every(link => new URL(link.href).protocol === 'https:'));
    } catch (error) { failures.push(name + ': ' + error.message); }
  }
  for (const name of ['insufficient', 'high', 'regulator']) {
    payload = fixtures[name];
    document.getElementById('query-form').dispatchEvent(new window.Event('submit', { cancelable: true }));
    await new Promise(resolve => setImmediate(resolve));
    if (name === 'insufficient') {
      // The fixture is an empty search: the page must say so, and must fall back to
      // the generic wording when the engine does not report an empty search.
      assert.ok(payload.trace.safety_flags.includes('RETRIEVAL_NO_RESULTS'));
      assert.equal(document.getElementById('state-code').textContent, 'No matching research was found');
      assert.ok(document.getElementById('answer').textContent.includes('That does not mean no research exists'));
      assert.ok(document.getElementById('trace').textContent.includes('What we searched for'));
      payload = structuredClone(payload);
      payload.trace.safety_flags = [];
      document.getElementById('query-form').dispatchEvent(new window.Event('submit', { cancelable: true }));
      await new Promise(resolve => setImmediate(resolve));
    }
    assert.equal(document.getElementById('state-code').textContent, ({ ANSWER_SUPPORTED_WITH_QUALIFICATIONS: 'Research found, with important limits', EVIDENCE_INSUFFICIENT: 'Not enough information to answer', HIGH_CONSEQUENCE_VERIFICATION_FAILED: 'We cannot verify this safety-related question', NO_AUTHORITATIVE_SOURCE: 'We could not find a suitable source' })[payload.status]);
    assert.equal(document.querySelectorAll('.passport').length, 0);
    assert.ok(document.getElementById('boundaries').textContent.includes('Study quality not assessed'), `${name}: missing study-quality limitation`);
    assert.ok(document.getElementById('boundaries').textContent.includes('Australian medicine rules not checked'), `${name}: missing source limitation`);
  }
  payload = structuredClone(fixtures.insufficient);
  payload.status = payload.trace.final_status = 'SOURCE_UNAVAILABLE';
  payload.trace.connectors_used = ['pubmed-eutils'];
  payload.trace.query_plan.retrieval_questions = ['first planned search', 'second planned search', 'third planned search'];
  payload.trace.safety_flags = ['RETRIEVAL_PARTS_TRUNCATED'];
  document.getElementById('query-form').dispatchEvent(new window.Event('submit', { cancelable: true }));
  await new Promise(resolve => setImmediate(resolve));
  assert.ok(document.getElementById('trace').textContent.includes('Planned searches (not all may have been attempted)'));
  assert.ok(document.getElementById('trace').textContent.includes('Only the first parts of this question were planned for search'));
  assert.equal(document.getElementById('trace').textContent.includes('What we searched for'), false);
  payload = structuredClone(supportedFixture);
  delete payload.claims[0].evidence_certainty;
  delete payload.sources[0].version;
  document.getElementById('query-form').dispatchEvent(new window.Event('submit', { cancelable: true }));
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(document.getElementById('state-code').textContent, ({ ANSWER_SUPPORTED_WITH_QUALIFICATIONS: 'Research found, with important limits', EVIDENCE_INSUFFICIENT: 'Not enough information to answer', HIGH_CONSEQUENCE_VERIFICATION_FAILED: 'We cannot verify this safety-related question', NO_AUTHORITATIVE_SOURCE: 'We could not find a suitable source' })[payload.status]);
  assert.ok(document.querySelector('.passport').textContent.includes('Read the supporting passage'));
  assert.equal(document.querySelector('.passport').textContent.includes('Evidence certainty:'), false);
  // Sources tab: keeps the built-in cards on failure or malformed data, then shows
  // the live directory when the server returns one.
  const directoryFixture = {
    entries: [
      { display_name: 'PubMed', status: 'live', jurisdiction: 'INTERNATIONAL', limitation: 'Synthetic PubMed description.' },
      { display_name: 'ClinicalTrials.gov', status: 'live', jurisdiction: 'INTERNATIONAL', limitation: 'Synthetic registry description.' },
      { display_name: 'Synthetic register', status: 'configured_fail_closed', jurisdiction: 'AU', limitation: 'Synthetic withheld source.' },
    ],
    planned: [{ name: 'TGA ARTG', note: 'Synthetic planned note.' }],
  };
  const pageFetch = window.fetch;
  for (const failure of [{ ok: false, status: 500, json: async () => ({}) }, { ok: true, json: async () => ({ entries: 'not-a-list', planned: [] }) },
    { ok: true, json: async () => ({ entries: [{ display_name: 'X', status: 'verified', limitation: 'x' }], planned: [] }) }]) {
    window.fetch = async () => failure;
    document.getElementById('tab-directory').click();
    await new Promise(resolve => setImmediate(resolve));
    assert.ok(document.getElementById('directory').textContent.includes('Australian medicines information'), 'built-in cards replaced on failure');
    assert.equal(document.getElementById('directory').textContent.includes('Searchable now'), false);
    assert.equal(document.getElementById('directory-note').hidden, true);
  }
  let directoryCalls = 0;
  window.fetch = async url => { directoryCalls += 1; assert.equal(url, '/v1/sources'); return { ok: true, json: async () => structuredClone(directoryFixture) }; };
  document.getElementById('tab-directory').click();
  await new Promise(resolve => setImmediate(resolve));
  const cards = [...document.querySelectorAll('#directory article')];
  assert.equal(cards.length, 4);
  assert.equal(cards.filter(card => card.textContent.includes('Searchable now')).length, 2);
  assert.ok(cards[2].textContent.includes('Connected, results withheld'));
  assert.ok(cards[2].querySelector('.pill.planned'));
  assert.ok(cards[3].textContent.includes('TGA ARTG') && cards[3].textContent.includes('Not available yet'));
  assert.equal(document.getElementById('directory-note').hidden, false);
  document.getElementById('tab-search').click();
  document.getElementById('tab-directory').click();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(directoryCalls, 1, 'directory fetched again after a successful load');
  document.getElementById('tab-search').click();
  window.fetch = pageFetch;
  // A rate-limited search explains the wait and leaves the form usable.
  const okFetch = window.fetch;
  window.fetch = async () => ({ ok: false, status: 429, json: async () => ({ detail: 'Too many requests' }) });
  document.getElementById('query-form').dispatchEvent(new window.Event('submit', { cancelable: true }));
  await new Promise(resolve => setImmediate(resolve));
  assert.ok(document.getElementById('status').textContent.includes('Too many searches. Wait a minute, then try again.'));
  assert.equal(document.getElementById('submit').disabled, false);
  assert.equal(document.getElementById('result').hidden, true);
  window.fetch = okFetch;
  for (const url of unsafeUrls) assert.equal(window.safeSourceUrl(url), null, url);
  for (const url of ['https://pubmed.ncbi.nlm.nih.gov/123/', 'HTTPS://example.org/article?q=a#span', 'https://example.org:8443/']) {
    assert.ok(window.safeSourceUrl(url), 'Permitted HTTPS link rejected');
  }
  dom.window.close();
  assert.deepEqual(errors, [], 'Unhandled page errors');
  assert.deepEqual(failures, [], 'DOM provenance regressions');
  console.log(`DOM QA passed: ${Object.keys(mutations).length} invalid responses withheld, valid positive control, ${unsafeUrls.length} unsafe-link controls.`);
}
run().catch(error => { console.error(error); process.exitCode = 1; });
