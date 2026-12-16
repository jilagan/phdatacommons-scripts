// Server parity, step 1: fingerprint every benchmark, eval and gallery query on the offline SQLite copy.
// usage: node eval/server_parity.js <pdc.sqlite> <schema.json> <places.json> <out.json>
// Fingerprint = row count, sum of numeric cells (each rounded to 0.01), total length of text cells.
// Step 2 sends the same SQL to the pdc-query function and compares (see eval/README or the ledger).
const fs = require('fs'), path = require('path');
const A = path.join(__dirname, '..', 'site_src', 'app');
const initSqlJs = require(path.join(A, 'sql-wasm.js'));
const PDC = require(path.join(A, 'planner.js'));
const [dbf, schf, plf, outf] = process.argv.slice(2);
(async () => {
  const SQL = await initSqlJs({ locateFile: f => path.join(A, f) });
  const db = new SQL.Database(fs.readFileSync(dbf));
  const schema = JSON.parse(fs.readFileSync(schf)), ctx = PDC.makeCtx(schema, JSON.parse(fs.readFileSync(plf)));
  const qs = [];
  for (const q of JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'bench', 'questions.json')))) { qs.push(['bench:' + q.id, q.q]); if (q.gold) qs.push(['gold:' + q.id, null, q.gold]); }
  for (const it of JSON.parse(fs.readFileSync(path.join(__dirname, 'published.json'))).items) qs.push(['eval:' + it.id, it.q]);
  const seeds = [...fs.readFileSync(path.join(A, 'app.js'), 'utf8').matchAll(/\['[A-Za-z ]+', '([^']+)'\]/g)].map(m => m[1]);
  seeds.forEach((q, i) => qs.push(['gallery:' + i, q]));
  ['PSIC 6201', 'Firms in PSIC 8222', 'Firms by PSIC class'].forEach((q, i) => qs.push(['psic:' + i, q]));
  const out = [];
  for (const [id, q, gold] of qs) {
    const sql0 = gold || (PDC.plan(q, ctx) || {}).sql;
    if (!sql0) continue;
    const g = PDC.guard(sql0, schema.tables, 5000);
    if (!g.ok) continue;
    let r;
    try { const x = db.exec(g.sql); r = x.length ? x[x.length - 1] : { columns: [], values: [] }; } catch (e) { out.push({ id, q, sql: g.sql, local_error: String(e.message) }); continue; }
    let num = 0, txt = 0;
    for (const row of r.values) for (const v of row) { if (typeof v === 'number') num += Math.round(v * 100) / 100; else if (typeof v === 'string') txt += v.length; }
    out.push({ id, q, sql: g.sql, rows: r.values.length, numsum: num, txtlen: txt, ordered: /order\s+by/i.test(g.sql) });
  }
  fs.writeFileSync(outf, JSON.stringify(out));
  console.log(out.length, 'queries;', out.filter(x => x.local_error).length, 'local errors');
})();
