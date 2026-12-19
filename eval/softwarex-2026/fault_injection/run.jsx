import './setup.js';
import React from 'react';
import { createRoot } from 'react-dom/client';
import { act } from 'react';
import PostCard, { formatPostValue } from './render-studio/src/components/Preview/PostCard.jsx';
import { checkSpec, checkRendered, recheckAgainstSource, numbersIn } from './render-studio/src/utils/postChecks.js';
import { buildPostSpec, guessShape } from './render-studio/src/utils/pdc.js';
import { getStarters } from './starters_shim.js';
import fs from 'fs';
import { createRequire } from 'module';
const require = createRequire(import.meta.url);

const [dbPath, outPath] = process.argv.slice(2);
// seeded RNG (mulberry32)
let seed = 20261219;
const rnd = () => { seed |= 0; seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
const pick = (arr) => arr[Math.floor(rnd() * arr.length)];

const initSqlJs = require('/tmp/evalrun/site_src/app/sql-wasm.js');
const SQL = await initSqlJs({ locateFile: f => '/tmp/evalrun/site_src/app/' + f });
const db = new SQL.Database(fs.readFileSync(dbPath));
const runSql = (sql) => { const x = db.exec(sql); const r = x[x.length - 1] || { columns: [], values: [] }; return { columns: r.columns, rows: r.values }; };
// the app's pdcQuery posts to /api/pdc/query; answer it from the local layer
globalThis.fetch = async (url, opts) => {
  const body = JSON.parse(opts.body || '{}');
  let data, ok = true;
  try { data = { ok: true, ...runSql(body.sql), sources: [] }; } catch (e) { ok = false; data = { error: e.message }; }
  return { ok, status: ok ? 200 : 400, json: async () => data };
};

const container = document.getElementById('root');
const root = createRoot(container);
async function render(spec) {
  await act(async () => { root.render(<PostCard spec={spec} />); });
  await act(async () => { await new Promise(r => setTimeout(r, 0)); });
  return container.querySelector('svg');
}
const fails = (checks) => new Set(checks.filter(c => c.level === 'fail').map(c => c.text));
const warns = (checks) => checks.filter(c => c.level === 'warn').length;

const starters = getStarters();
const bases = [], skipped = [];
for (const s of starters) {
  if (!['bar', 'line'].includes(s.chart)) { skipped.push({ id: s.id, why: `chart ${s.chart} not in scope` }); continue; }
  let res;
  try { res = runSql(s.sql); } catch (e) { skipped.push({ id: s.id, why: 'SQL does not run on SQLite: ' + e.message.slice(0, 80) }); continue; }
  if (!res.rows.length) { skipped.push({ id: s.id, why: 'no rows in v18 layer' }); continue; }
  const shape = guessShape(res, { label: s.label, value: s.value, chart: s.chart });
  const spec = buildPostSpec({ question: s.question, result: { ...res, sql: s.sql, sources: [{ publisher: 'test source' }] }, shape, unit: s.unit || '' });
  if (s.keepOrder) spec.keepOrder = true;
  bases.push({ id: s.id, spec });
}

async function allChecks(spec, mutateSvg) {
  const svg = (await render(spec)).cloneNode(true);
  if (mutateSvg) mutateSvg(svg);
  const c = checkSpec(spec), r = checkRendered(svg, spec), s = await recheckAgainstSource(spec);
  return { content: c, render: r, source: s };
}

const scaleNum = (raw, factor) => raw.replace(/-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?/, (m) => {
  const dec = (m.split('.')[1] || '').length; const v = parseFloat(m.replace(/,/g, '')) * factor;
  const s = v.toFixed(dec); return m.includes(',') ? Number(s).toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec }) : s;
});
const bumpLast = (raw) => raw.replace(/-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?/, (m) => {
  const dec = (m.split('.')[1] || '').length; const v = parseFloat(m.replace(/,/g, '')) + Math.pow(10, -dec);
  const s = v.toFixed(dec); return m.includes(',') ? Number(s).toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec }) : s;
});

const FAULTS = [
  { id: 'R1', layer: 'render', sizes: [null], applies: b => b.spec.data.length > 0, make: (b) => ({ svg: svg => { const el = pick([...svg.querySelectorAll('[data-vlabel]')]); if (!el) return 'na'; el.textContent = formatPostValue(+el.dataset.value * 1.1, b.spec.unit); } }) },
  { id: 'R2', layer: 'render', sizes: [0.01, 0.05, 0.2], applies: b => b.spec.chart === 'bar', make: (b, s) => ({ svg: svg => { const el = pick([...svg.querySelectorAll('[data-bar]')]); if (!el) return 'na'; el.setAttribute('width', String(+el.getAttribute('width') * (1 + s))); } }) },
  { id: 'R3', layer: 'render', sizes: [0.01, 0.05, 0.2], applies: b => b.spec.chart === 'line', make: (b, s) => ({ svg: svg => { const pts = [...svg.querySelectorAll('[data-pt]')]; if (pts.length < 2) return 'na'; const ys = pts.map(p => +p.getAttribute('cy')); const range = Math.max(...ys) - Math.min(...ys) || 1; const el = pick(pts); el.setAttribute('cy', String(+el.getAttribute('cy') - s * range)); } }) },
  { id: 'R4', layer: 'render', sizes: [null], applies: b => b.spec.data.length > 1, make: (b) => ({ svg: svg => { const ls = [...svg.querySelectorAll('[data-vlabel]')]; if (ls.length < 2) return 'na'; const el = pick(ls); const other = pick(b.spec.data.filter(d => String(d.label) !== el.dataset.vlabel && +d.value !== +el.dataset.value)); if (!other) return 'na'; el.setAttribute('data-value', String(other.value)); el.textContent = formatPostValue(other.value, b.spec.unit); } }) },
  { id: 'R5', layer: 'render', sizes: [null], applies: b => b.spec.chart === 'bar', make: () => ({ svg: svg => { const el = pick([...svg.querySelectorAll('[data-bar]')]); if (!el) return 'na'; el.remove(); } }) },
  { id: 'C1', layer: 'content', sizes: [0.05, 0.2], applies: b => numbersIn(b.spec.answer).length > 0, make: (b, s) => { const c = pick(numbersIn(b.spec.answer)); return { spec: sp => ({ ...sp, answer: sp.answer.replace(c.raw, scaleNum(c.raw, 1 + s)) }) }; } },
  { id: 'C2', layer: 'content', sizes: [null], applies: b => numbersIn(b.spec.answer).length > 0, make: (b) => { const c = pick(numbersIn(b.spec.answer)); return { spec: sp => ({ ...sp, answer: sp.answer.replace(c.raw, bumpLast(c.raw)) }) }; } },
  { id: 'S1', layer: 'source', sizes: [0.001, 0.05, 0.2], applies: b => b.spec.data.length > 0, make: (b, s) => { const i = Math.floor(rnd() * b.spec.data.length); return { spec: sp => ({ ...sp, data: sp.data.map((d, j) => j === i ? { ...d, value: d.value * (1 + s) } : d) }) }; } },
  { id: 'S2', layer: 'source', sizes: [null], applies: b => b.spec.data.length > 0, make: (b) => { const i = Math.floor(rnd() * b.spec.data.length); return { spec: sp => ({ ...sp, data: sp.data.map((d, j) => j === i ? { ...d, label: d.label + ' (renamed)' } : d) }) }; } },
];
const REPS = 5;
const out = { bases: [], skipped, runs: [] };
for (const b of bases) {
  const clean = await allChecks(b.spec);
  const cf = { content: [...fails(clean.content)], render: [...fails(clean.render)], source: [...fails(clean.source)] };
  const falseAlarm = cf.content.length + cf.render.length + cf.source.length > 0;
  out.bases.push({ id: b.id, chart: b.spec.chart, rows: b.spec.data.length, answer: b.spec.answer, clean_fails: cf, clean_warns: warns(clean.content) + warns(clean.render) + warns(clean.source), checks: clean.content.length + clean.render.length + clean.source.length });
  if (falseAlarm) continue;
  for (const f of FAULTS) {
    if (!f.applies(b)) continue;
    for (const size of f.sizes) for (let rep = 0; rep < REPS; rep++) {
      const m = f.make(b, size);
      const spec = m.spec ? m.spec(b.spec) : b.spec;
      let na = false;
      const res = await allChecks(spec, m.svg ? (svg) => { if (m.svg(svg) === 'na') na = true; } : null);
      if (na) continue;
      const by = {};
      for (const L of ['content', 'render', 'source']) { const cl = new Set(cf[L]); by[L] = [...fails(res[L])].filter(t => !cl.has(t)); }
      out.runs.push({ base: b.id, fault: f.id, layer: f.layer, size, rep, detected: Object.values(by).some(a => a.length), by_layer: Object.fromEntries(Object.entries(by).map(([k, v]) => [k, v.length > 0])), first_fail: Object.values(by).flat()[0] || null });
    }
  }
}
fs.writeFileSync(outPath, JSON.stringify(out, null, 1));
// summary
const key = r => r.fault + (r.size != null ? '@' + r.size : '');
const agg = {};
for (const r of out.runs) { const k = key(r); agg[k] = agg[k] || { n: 0, det: 0, content: 0, render: 0, source: 0 }; agg[k].n++; agg[k].det += r.detected; for (const L of ['content', 'render', 'source']) agg[k][L] += r.by_layer[L]; }
console.log('bases', bases.length, 'skipped', skipped.length, 'false alarms', out.bases.filter(x => x.clean_fails.content.length + x.clean_fails.render.length + x.clean_fails.source.length).length);
console.table(agg);
process.exit(0);
