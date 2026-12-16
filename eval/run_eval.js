// Score the question service against published figures.
// usage: node eval/run_eval.js <pdc.sqlite> <schema.json> <places.json> <published.json> <out.json> [planner=rules]
const fs = require('fs'), path = require('path');
const PDC = require(path.join(__dirname, '..', 'site_src', 'app', 'planner.js'));
const initSqlJs = require(path.join(__dirname, '..', 'site_src', 'app', 'sql-wasm.js'));
const [dbf, schf, plf, benchf, outf] = process.argv.slice(2);
const norm = s => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
const YEARCOLS = ['period', 'year', 'fiscal_year', 'congress'];

(async () => {
  const SQL = await initSqlJs({ locateFile: f => path.join(__dirname, '..', 'site_src', 'app', f) });
  const db = new SQL.Database(fs.readFileSync(dbf));
  const schema = JSON.parse(fs.readFileSync(schf)), places = JSON.parse(fs.readFileSync(plf));
  const bench = JSON.parse(fs.readFileSync(benchf));
  const ctx = PDC.makeCtx(schema, places);
  const out = [];
  for (const it of bench.items) {
    const e = it.expect, r = { id: it.id, cat: it.cat, q: it.q, expected: e, src: it.src || null, note: it.note || null };
    const plan = PDC.plan(it.q, ctx);
    r.sql = plan.sql || null; r.planner = plan.planner;
    let res = null;
    if (!plan.error) {
      const g = PDC.guard(plan.sql, schema.tables, 5000);
      if (g.ok) { try { const x = db.exec(g.sql)[0]; res = x ? { columns: x.columns, rows: x.values } : { columns: [], rows: [] }; } catch (err) { r.error = err.message; } }
      else r.error = g.error;
    } else r.error = plan.error;
    const answered = res && res.rows.length > 0;
    if (!answered) {
      r.got = null;
      r.outcome = e.refuse || e.refuse_ok ? 'refused correctly' : 'refused or no answer';
    } else if (e.refuse) {
      r.got = res.rows[0]; r.outcome = e.year ? 'wrong year' : 'answered when it should refuse';
    } else if (e.top) {
      const lab = res.rows[0].find(v => typeof v === 'string' && !/^PH\d*$/.test(v));
      r.got = lab; r.outcome = norm(lab).includes(norm(e.top)) ? 'correct' : 'wrong value';
    } else {
      const cols = res.columns;
      const numeric = k => res.rows.some(row => typeof row[k] === 'number');
      let vi = plan.chart && plan.chart.y ? cols.indexOf(plan.chart.y) : -1;
      if (vi < 0 || !numeric(vi)) vi = [...cols.keys()].reverse().find(k => numeric(k) && !/code|^number$/.test(cols[k]) && !YEARCOLS.includes(cols[k]));
      let rows = res.rows;
      if (e.place) {
        const p = norm(e.place);
        const hit = rows.filter(row => row.some(v => typeof v === 'string' && norm(v).includes(p)));
        if (hit.length) rows = hit; else r.place_found = false;
      }
      const yi = cols.findIndex(c => YEARCOLS.includes(c));
      if (e.year && yi >= 0) {
        const hy = rows.filter(row => String(row[yi]).startsWith(String(e.year)));
        if (hy.length) rows = hy; else r.year_found = String(rows[0][yi]);
      }
      const vals = rows.map(row => row[vi]).filter(v => typeof v === 'number');
      const v = vals.length === 1 ? vals[0] : (e.place || yi >= 0 ? vals[0] : null);
      r.got = v; r.got_rows = res.rows.length;
      const targets = e.values || [e.value];
      const rel = v == null ? null : Math.min(...targets.map(t => Math.abs(v - t) / Math.abs(t)));
      r.rel_error = rel;
      const tol = it.tol || 0.02;
      if (v == null) r.outcome = 'no single value';
      else if (r.place_found === false) r.outcome = 'wrong place';
      else if (r.year_found !== undefined) r.outcome = 'wrong year';
      else if (it.cat === 'wrong year' && e.year && rel > 0.001) r.outcome = 'wrong year';
      else if (rel <= 0.001) r.outcome = 'exact';
      else if (rel <= tol) r.outcome = 'within tolerance';
      else r.outcome = 'wrong value';
    }
    r.pass = ['exact', 'within tolerance', 'correct', 'refused correctly'].includes(r.outcome);
    out.push(r);
  }
  const by = {};
  for (const r of out) { by[r.cat] = by[r.cat] || { n: 0, pass: 0 }; by[r.cat].n++; by[r.cat].pass += r.pass; }
  const outcomes = {}; for (const r of out) outcomes[r.outcome] = (outcomes[r.outcome] || 0) + 1;
  const summary = { run_at: new Date().toISOString(), planner: process.argv[7] || 'rules', items: out.length, pass: out.filter(r => r.pass).length, by_category: by, outcomes };
  fs.writeFileSync(outf, JSON.stringify({ summary, sources: bench.sources, results: out }, null, 1));
  console.log(JSON.stringify(summary, null, 1));
  for (const r of out) console.log(r.pass ? 'PASS' : 'FAIL', r.id, r.outcome, JSON.stringify(r.got), r.rel_error != null ? (100 * r.rel_error).toFixed(2) + '%' : '', r.error ? r.error.slice(0, 60) : '');
})();
