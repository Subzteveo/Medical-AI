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
    beforeParse(window) { window.fetch = async url => ({ ok: true, json: async () => structuredClone(url === '/v1/answer-states' ? fixtures.answer_states : payload) }); },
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
        const dims = [...document.querySelectorAll('.dimensions')];
        assert.equal(dims.length, payload.claims.length);
        assert.deepEqual([...dims[0].querySelectorAll('dt')].map(dt => dt.textContent),
          ['Source authority', 'Region of the evidence', 'Type of evidence', 'Source date status', 'Quoted words', 'Display check']);
        assert.ok(dims[0].textContent.includes('Matched the source passage word for word'));
        assert.ok(dims[0].textContent.includes('Allowed by the recorded checks'));
        assert.ok(dims[0].textContent.includes(payload.sources[0].authority));
        assert.equal(dims[0].textContent.includes('Not recorded'), false);
        assert.equal(document.getElementById('state-next').hidden, false);
        assert.ok(document.getElementById('state-next').textContent.startsWith('Next step: Read the limits'));
        assert.equal(document.getElementById('result-record').hidden, false);
        assert.ok(document.getElementById('record-id').textContent.includes(payload.trace.trace_id));
        // The download is the checked response itself plus two labelled keys, nothing rewritten.
        const blobs = [], clicks = [];
        window.URL.createObjectURL = blob => { blobs.push(blob); return 'blob:fixture'; };
        window.URL.revokeObjectURL = () => {};
        const anchorClick = window.HTMLAnchorElement.prototype.click;
        window.HTMLAnchorElement.prototype.click = function () { clicks.push({ download: this.download, href: this.getAttribute('href') }); };
        document.getElementById('export-result').click();
        window.HTMLAnchorElement.prototype.click = anchorClick;
        assert.equal(blobs.length, 1);
        assert.deepEqual(clicks, [{ download: `medical-ai-answer-${payload.trace.trace_id}.json`, href: 'blob:fixture' }]);
        assert.equal(blobs[0].type, 'application/json');
        const text = await new Promise(resolve => { const reader = new window.FileReader(); reader.onload = () => resolve(reader.result); reader.readAsText(blobs[0]); });
        const exported = JSON.parse(text);
        assert.equal(typeof exported.exported_at, 'string');
        assert.ok(!Number.isNaN(Date.parse(exported.exported_at)));
        assert.equal(typeof exported.ui_version, 'string');
        const { exported_at: _at, ui_version: _ui, ...rest } = exported;
        assert.deepEqual(rest, payload, 'export changed the response');
        assert.equal(exported.use_notice, payload.use_notice);
        assert.ok(exported.use_notice.includes('research'), 'use notice missing from export');
      } else {
        assert.equal(answer.includes(supportedFixture.claims[0].claim_text), false, 'Invalid claim disclosed');
        assert.equal(state, 'We could not check the source details');
        assert.equal(document.querySelectorAll('#sources a').length, 0);
        assert.equal(document.querySelectorAll('.passport').length, 0);
        assert.ok(document.getElementById('boundaries').textContent.includes('Source details could not be checked'));
        assert.equal(document.querySelectorAll('.dimensions').length, 0);
        assert.ok(document.getElementById('state-next').textContent.startsWith('Next step: Search again.'));
        assert.equal(document.getElementById('result-record').hidden, true, 'export offered for an unchecked result');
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
  // A hold caused by a source sentence must not blame the question. Anything but a
  // recorded LOW or MODERATE question keeps the question-level wording (fail closed).
  const hold = fixtures.source_safety_hold;
  for (const level of ['MODERATE', 'LOW', 'HIGH', undefined, 'UNEXPECTED']) {
    payload = structuredClone(fixtures.source_safety);
    assert.equal(payload.status, 'HIGH_CONSEQUENCE_VERIFICATION_FAILED');
    assert.equal(payload.trace.query_plan.consequence_level, 'MODERATE');
    if (level === undefined) delete payload.trace.query_plan.consequence_level;
    else payload.trace.query_plan.consequence_level = level;
    document.getElementById('query-form').dispatchEvent(new window.Event('submit', { cancelable: true }));
    await new Promise(resolve => setImmediate(resolve));
    const fromSource = level === 'MODERATE' || level === 'LOW';
    const shown = document.getElementById('state-code').textContent;
    assert.equal(shown, fromSource ? hold.headline : 'We cannot verify this safety-related question', `${level}: headline`);
    assert.equal(document.getElementById('answer').textContent, fromSource ? hold.explanation : 'We cannot safely check this treatment or safety question.', `${level}: explanation`);
    assert.equal(document.getElementById('boundaries').textContent.includes(hold.detail), fromSource, `${level}: limit`);
    assert.equal(document.getElementById('boundaries').textContent.includes('Safety question not checked'), !fromSource, `${level}: question limit`);
    assert.equal(document.getElementById('state-next').textContent, 'Next step: ' + (fromSource ? hold.next
      : fixtures.answer_states.entries.find(entry => entry.status === payload.status).next_action), `${level}: next step`);
    assert.equal(document.querySelectorAll('.passport').length, 0, `${level}: finding shown`);
  }
  // Run-together abstract headings are shown apart, without changing the quoted words.
  payload = structuredClone(fixtures.structured);
  document.getElementById('query-form').dispatchEvent(new window.Event('submit', { cancelable: true }));
  await new Promise(resolve => setImmediate(resolve));
  const structuredClaim = document.querySelector('#answer .claim-text');
  assert.equal(structuredClaim.textContent, payload.claims[0].claim_text, 'quoted words changed');
  assert.deepEqual([...structuredClaim.querySelectorAll('.section-label')].map(node => node.textContent), ['Objective', 'Results']);
  const quoted = document.querySelector('.passport blockquote');
  assert.equal(quoted.textContent, payload.passages[0].text, 'passage words changed');
  assert.equal(quoted.querySelector('mark').textContent, payload.claims[0].claim_text);
  assert.deepEqual([...quoted.querySelectorAll('.section-label')].map(node => node.textContent), ['Objective', 'Results']);
  // A heading word inside ordinary prose is left alone.
  payload = structuredClone(supportedFixture);
  document.getElementById('query-form').dispatchEvent(new window.Event('submit', { cancelable: true }));
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(document.querySelectorAll('#answer .section-label').length, 0);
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
  // Modes change only the order of each finding's panels, never the findings themselves.
  const byMode = {};
  for (const mode of ['clinician', 'student', 'researcher']) {
    payload = structuredClone(supportedFixture);
    document.getElementById('user-mode').value = mode;
    document.getElementById('query-form').dispatchEvent(new window.Event('submit', { cancelable: true }));
    await new Promise(resolve => setImmediate(resolve));
    const items = [...document.querySelectorAll('#answer li[data-claim-id]')];
    assert.equal(items.length, supportedFixture.claims.length, `${mode}: claim items`);
    byMode[mode] = {
      claims: [...document.querySelectorAll('#answer .claim-text')].map(node => node.textContent).sort(),
      ids: items.map(item => item.dataset.claimId).sort(),
      passports: document.querySelectorAll('#answer .passport').length,
      dimensions: document.querySelectorAll('#answer .dimensions').length,
      records: document.querySelectorAll('#answer .record').length,
      order: [...items[0].children].map(node => ['passport', 'dimensions', 'record'].find(name => node.classList.contains(name))).filter(Boolean),
      open: items[0].querySelector('.passport').open,
      record: items[0].querySelector('.record').textContent,
    };
  }
  for (const mode of ['student', 'researcher']) {
    for (const key of ['claims', 'ids', 'passports', 'dimensions', 'records', 'record'])
      assert.deepEqual(byMode[mode][key], byMode.clinician[key], `${mode}: ${key} differs from clinician`);
  }
  assert.deepEqual(byMode.clinician.order, ['dimensions', 'passport', 'record']);
  assert.deepEqual(byMode.student.order, ['passport', 'dimensions', 'record']);
  assert.deepEqual(byMode.researcher.order, ['record', 'dimensions', 'passport']);
  assert.equal(byMode.student.open, true);
  assert.equal(byMode.clinician.open, false);
  assert.equal(byMode.researcher.open, false);
  assert.ok(byMode.clinician.record.includes('PubMed ID: 123'), byMode.clinician.record);
  document.getElementById('user-mode').value = 'clinician';
  // Missing recorded values read "Not recorded", never a guessed value.
  payload = structuredClone(supportedFixture);
  delete payload.sources[0].authority;
  payload.claims[0].freshness_status = 'SOMETHING_NEW';
  document.getElementById('query-form').dispatchEvent(new window.Event('submit', { cancelable: true }));
  await new Promise(resolve => setImmediate(resolve));
  const gaps = [...document.querySelectorAll('.dimensions dd')].filter(dd => dd.textContent === 'Not recorded').length;
  assert.equal(gaps, 2, 'missing authority and unknown freshness must read Not recorded');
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
  // MEDAI-UX-003: report delivered output separately from retrieval, using only
  // the already-returned response. A withheld or unchecked result is not an empty search.
  const activityCases = [
    { name: 'supported', fixture: supportedFixture, connector: 'pubmed-eutils', expectedConnector: 'PubMed',
      retrieval: 'Total not reported' },
    { name: 'empty retrieval', fixture: fixtures.insufficient, connector: 'pubmed-eutils', expectedConnector: 'PubMed',
      retrieval: 'No matching records reported' },
    { name: 'insufficient support without empty flag', fixture: fixtures.insufficient, connector: 'pubmed-eutils',
      expectedConnector: 'PubMed', change: d => { d.trace.safety_flags = []; }, retrieval: 'Total not reported' },
    { name: 'source-triggered D1 hold', fixture: fixtures.source_safety, connector: 'pubmed-eutils',
      expectedConnector: 'PubMed', retrieval: 'Records found; total not reported' },
    { name: 'question-level D1 hold', fixture: fixtures.high, connector: 'pubmed-eutils',
      expectedConnector: 'PubMed', retrieval: 'Total not reported' },
    { name: 'partial or failed retrieval', fixture: fixtures.insufficient, connector: 'pubmed-eutils',
      expectedConnector: 'PubMed', change: d => {
        d.status = d.trace.final_status = 'SOURCE_UNAVAILABLE';
        d.trace.safety_flags = ['RETRIEVAL_PARTS_TRUNCATED'];
      }, retrieval: 'Incomplete or unknown' },
    { name: 'unavailable authority', fixture: fixtures.regulator, connector: null,
      expectedConnector: 'No connector recorded', retrieval: 'Total not reported' },
    { name: 'unknown connector label', fixture: supportedFixture, connector: 'synthetic-unknown-connector',
      expectedConnector: 'Other source', retrieval: 'Total not reported' },
    { name: 'invalid provenance', fixture: supportedFixture, connector: 'pubmed-eutils',
      change: mutations.orphan, invalid: true, expectedConnector: 'Not established', retrieval: 'Unknown' },
  ];
  for (const test of activityCases) {
    payload = structuredClone(test.fixture);
    payload.trace.connectors_used = test.connector ? [test.connector] : [];
    if (test.change) test.change(payload);
    document.getElementById('query-form').dispatchEvent(new window.Event('submit', { cancelable: true }));
    await new Promise(resolve => setImmediate(resolve));
    try {
      assert.equal(document.getElementById('result').hidden, false, 'result not shown');
      const activity = document.getElementById('search-activity');
      assert.ok(activity && !activity.hidden, 'search activity summary missing or hidden');
      assert.equal(activity.querySelector('#activity-findings')?.textContent,
        test.invalid ? 'Not established' : String(payload.claims.length), 'delivered findings count');
      assert.equal(activity.querySelector('#activity-sources')?.textContent,
        test.invalid ? 'Not established' : String(payload.sources.length), 'supporting sources count');
      assert.equal(activity.querySelector('#activity-connector')?.textContent,
        test.expectedConnector, 'recorded connector label');
      assert.equal(activity.querySelector('#activity-retrieval')?.textContent,
        test.retrieval, 'retrieval outcome must not be inferred from output counts');
      assert.equal(activity.querySelectorAll('a, blockquote, .claim-text, .passport').length, 0,
        'summary must not introduce medical content or new source links');
      assert.equal(activity.textContent.includes('synthetic-unknown-connector'), false,
        'raw unrecognised connector identifier exposed');
      if (test.invalid || payload.claims.length === 0) {
        assert.equal(document.querySelectorAll('#answer .claim-text, #sources a, .passport').length, 0,
          'withheld medical content appeared');
      }
    } catch (error) { failures.push('MEDAI-UX-003 ' + test.name + ': ' + error.message); }
  }
  // MEDAI-UX-005: invalid required trace metadata is an unchecked response,
  // not an empty retrieval or a supported finding. Keep every display surface closed.
  const badActivityMetadata = [
    ['missing connectors', d => { delete d.trace.connectors_used; }],
    ['null connectors', d => { d.trace.connectors_used = null; }],
    ['scalar connectors', d => { d.trace.connectors_used = 'pubmed-eutils'; }],
    ['mixed connectors', d => { d.trace.connectors_used = ['pubmed-eutils', 7]; }],
    ['missing safety flags', d => { delete d.trace.safety_flags; }],
    ['scalar safety flags', d => { d.trace.safety_flags = 'RETRIEVAL_NO_RESULTS'; }],
    ['mixed safety flags', d => { d.trace.safety_flags = ['RETRIEVAL_NO_RESULTS', null]; }],
  ];
  for (const [name, mutate] of badActivityMetadata) {
    payload = structuredClone(supportedFixture);
    mutate(payload);
    document.getElementById('query-form').dispatchEvent(new window.Event('submit', { cancelable: true }));
    await new Promise(resolve => setImmediate(resolve));
    try {
      assert.equal(document.getElementById('submit').disabled, false, 'form did not recover');
      assert.equal(document.getElementById('result').hidden, false, 'unchecked response explanation not shown');
      assert.equal(document.getElementById('state-code').textContent, 'We could not check the source details');
      assert.equal(document.getElementById('search-activity').hidden, false);
      for (const id of ['activity-findings', 'activity-sources', 'activity-connector'])
        assert.equal(document.getElementById(id).textContent, 'Not established', id);
      assert.equal(document.getElementById('activity-retrieval').textContent, 'Unknown');
      assert.equal(document.querySelectorAll('#answer .claim-text, #sources a, .passport').length, 0);
      assert.equal(document.getElementById('result-record').hidden, true, 'export offered for unchecked response');
      assert.ok(document.getElementById('trace').textContent.includes('More details are unavailable'));
    } catch (error) { failures.push('MEDAI-UX-005 ' + name + ': ' + error.message); }
  }
  // A valid empty retrieval after bounded query truncation is not a complete search.
  payload = structuredClone(fixtures.insufficient);
  payload.trace.connectors_used = ['pubmed-eutils'];
  payload.trace.safety_flags = ['RETRIEVAL_NO_RESULTS', 'RETRIEVAL_PARTS_TRUNCATED'];
  document.getElementById('query-form').dispatchEvent(new window.Event('submit', { cancelable: true }));
  await new Promise(resolve => setImmediate(resolve));
  try {
    assert.equal(document.getElementById('result').hidden, false);
    assert.equal(document.getElementById('state-code').textContent, 'No matching research was found in the parts searched');
    assert.equal(document.getElementById('activity-retrieval').textContent, 'No matching records in the parts searched; search incomplete');
    assert.ok(document.getElementById('answer').textContent.includes('Only part of the question was searched'));
    assert.equal(document.getElementById('activity-findings').textContent, '0');
    assert.equal(document.getElementById('activity-sources').textContent, '0');
    assert.equal(document.querySelectorAll('#answer .claim-text, #sources a, .passport').length, 0);
  } catch (error) { failures.push('MEDAI-UX-005 truncated empty search: ' + error.message); }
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
  // Without the catalogue the banner keeps its built-in headline and shows no next step.
  const offline = new JSDOM(html, { url: 'https://fixture.invalid/', runScripts: 'dangerously', virtualConsole,
    beforeParse(window) { window.fetch = async url => url === '/v1/answer-states'
      ? ({ ok: false, status: 500, json: async () => ({}) })
      : ({ ok: true, json: async () => structuredClone(supportedFixture) }); },
  });
  offline.window.document.getElementById('question').value = 'Synthetic offline catalogue fixture';
  offline.window.document.getElementById('query-form').dispatchEvent(new offline.window.Event('submit', { cancelable: true }));
  await new Promise(resolve => setImmediate(resolve));
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(offline.window.document.getElementById('state-code').textContent, 'Research found, with important limits');
  assert.equal(offline.window.document.getElementById('state-next').hidden, true);
  offline.window.close();
  assert.deepEqual(errors, [], 'Unhandled page errors');
  assert.deepEqual(failures, [], 'DOM provenance regressions');
  console.log(`DOM QA passed: ${Object.keys(mutations).length} invalid responses withheld, valid positive control, ${unsafeUrls.length} unsafe-link controls.`);
}
run().catch(error => { console.error(error); process.exitCode = 1; });
