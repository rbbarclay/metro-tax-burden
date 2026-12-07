import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { parseAmount, formatMoney, formatPercent, formatRate, formatHours } from '../ui.js';

// Plan section 8: every page keeps a visible "not tax advice" note.
const NOTE = 'Estimate for planning. Not tax advice.';
const PAGES = ['index.html', 'methodology.html'];
const read = (name) => readFileSync(new URL(`../${name}`, import.meta.url), 'utf8');

test('every page carries the not-tax-advice note', () => {
  for (const page of PAGES) assert.ok(read(page).includes(NOTE), page);
});

test('privacy: no page has a form or named inputs, and scripts store nothing (plan section 10)', () => {
  for (const page of PAGES) {
    const html = read(page).replace(/<!--[\s\S]*?-->/g, '');
    assert.ok(!/<form\b/i.test(html), page);
    assert.ok(!/<(input|select|textarea)\b[^>]*\bname=/i.test(html), page);
  }
  for (const script of ['app.js', 'methodology.js', 'ui.js']) {
    const js = read(script).replace(/^\s*\/\/.*$/gm, ''); // code only, not comments
    for (const banned of ['localStorage', 'sessionStorage', 'document.cookie', 'location.search', 'history.']) {
      assert.ok(!js.includes(banned), `${script}: ${banned}`);
    }
  }
});

test('methodology page has every required section (build plan M7)', () => {
  const html = read('methodology.html');
  for (const id of ['definitions', 'components', 'local-taxes', 'limitations', 'sources', 'privacy']) {
    assert.ok(html.includes(`id="${id}"`), id);
  }
  for (const topic of ['Deductions and credits', 'Renters', 'Different periods', 'Sales tax approximation', 'Local tax coverage']) {
    assert.ok(html.includes(topic), topic);
  }
});

test('parseAmount: positive numbers with optional $ and commas', () => {
  assert.equal(parseAmount('25'), 25);
  assert.equal(parseAmount('$52,000'), 52000);
  assert.equal(parseAmount(' 1,200.50 '), 1200.5);
  for (const bad of ['', '0', '-5', 'abc', '1.2.3', '5e3']) assert.equal(parseAmount(bad), null, bad);
});

test('formatters', () => {
  assert.equal(formatMoney(14444.64), '$14,445');
  assert.equal(formatMoney(29.18, { cents: true }), '$29.18');
  assert.equal(formatPercent(0.231484), '23.1%');
  assert.equal(formatPercent(0.4635, 0), '46%');
  assert.equal(formatRate(0.087848), '8.785%');
  assert.equal(formatRate(0.06), '6%');
  assert.equal(formatHours(40.124), '40.1 hours');
  assert.equal(formatHours(1), '1.0 hour');
});
