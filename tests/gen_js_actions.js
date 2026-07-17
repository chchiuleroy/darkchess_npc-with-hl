// 讀 content_cases.json，用 HTML 內的 JS policies 產生 action，存 js_actions.json
// 跟 python_actions.json 比對驗證 Python↔JS 行為等價
const fs = require('fs');
const path = require('path');

const HERE = __dirname;
const HTML = path.join(HERE, '..', 'darkchess_rtp_game.html');
const CASES = path.join(HERE, 'content_cases.json');
const OUT = path.join(HERE, 'js_actions.json');

const html = fs.readFileSync(HTML, 'utf8');
const m = html.match(/<script>([\s\S]*?)<\/script>/);
let inner = m[1].replace(/^\s*\(function\s*\(\)\s*\{\s*"use strict";/, '')
                .replace(/\}\)\(\);\s*$/, '');
inner = inner.replace(/initBoard\(\);\s*buildOddsTable\(\);\s*render\(\);/, '// stripped');

const stub = `
  const document = { getElementById: () => ({
    addEventListener: () => {}, appendChild: () => {}, removeChild: () => {},
    querySelector: () => null, querySelectorAll: () => [], setAttribute: () => {},
    removeAttribute: () => {}, focus: () => {}, style: {}, classList: { add: () => {}, remove: () => {}, toggle: () => {} },
    innerHTML: '', textContent: '', className: '', tabIndex: 0, dataset: {}, disabled: false, value: 'master',
  }), addEventListener: () => {}, createElement: () => ({
    addEventListener: () => {}, appendChild: () => {}, setAttribute: () => {}, focus: () => {},
    style: {}, classList: { add: () => {}, remove: () => {}, toggle: () => {} },
    dataset: {}, tabIndex: 0, className: '',
  }) };
`;

const cases = JSON.parse(fs.readFileSync(CASES, 'utf8')).cases;

const casesJson = JSON.stringify(cases);
const runner = `
const CASES = ${casesJson};

function buildBoard(cs) {
  if (cs.board) return cs.board.map(c => c ? {...c} : null);
  if (cs.board_setup === 'all_hidden_shuffled_seed42') {
    // 用 Fisher-Yates + 固定 seed（跟 Python numpy.default_rng(42).permutation 對齊比對困難，
    // 因為兩邊 PRNG 不同——此 case 只驗 Python 內部一致性，JS 端跳過）
    return null; // skip
  }
  return null;
}

const results = {};
for (const cs of CASES) {
  const board = buildBoard(cs);
  if (!board) {
    results[cs.name] = { _skipped: 'seed-based board not comparable across PRNGs' };
    continue;
  }
  results[cs.name] = {};
  for (const [key, fn] of [['baseline', POLICIES.master], ['v1', POLICIES.challenger], ['v2', POLICIES.elite]]) {
    try {
      const a = fn(board, cs.color_to_move);
      results[cs.name][key] = a ? { type: a.type, src: a.src, dst: a.dst === undefined ? null : a.dst } : null;
    } catch (e) {
      results[cs.name][key] = { error: e.message };
    }
  }
}
console.log('__JS_RESULTS__' + JSON.stringify(results));
`;

let capture = '';
const origLog = console.log;
console.log = (s) => { capture += (typeof s === 'string' ? s : JSON.stringify(s)) + '\\n'; };
try {
  eval(`(function(){ ${stub}\n${inner}\n${runner} })()`);
} finally {
  console.log = origLog;
}
const marker = '__JS_RESULTS__';
const idx = capture.indexOf(marker);
if (idx < 0) { console.log('no results'); process.exit(1); }
const rest = capture.substring(idx + marker.length);
// 找到第一個 \n（可能是真換行或字面上「\n」兩個字元）
const nlPos = Math.min(...['\n', '\\n'].map(s => { const i = rest.indexOf(s); return i < 0 ? rest.length : i; }));
const jsonStr = rest.substring(0, nlPos);
const results = JSON.parse(jsonStr);
fs.writeFileSync(OUT, JSON.stringify(results, null, 2));
console.log('→', OUT);
for (const name of Object.keys(results)) {
  console.log(' ', name, JSON.stringify(results[name]));
}
