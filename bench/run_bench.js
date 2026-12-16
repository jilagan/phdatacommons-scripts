/* Benchmark: plan each question, check it, run it, compare with the gold result.
   usage: node run_bench.js <pdc.sqlite> <schema.json> <places.json> <out.json> [planner=rules]
   A prediction is correct when it has the gold's row count and every gold column
   matches some predicted column as a multiset of values (numbers rounded to 0.01). */
const fs = require('fs'), path = require('path');
const initSqlJs = require(path.join(__dirname, '..', 'site_src', 'app', 'sql-wasm.js'));
const PDC = require(path.join(__dirname, '..', 'site_src', 'app', 'planner.js'));
const [dbf, schf, plf, outf] = process.argv.slice(2);
(async () => {
  const SQL = await initSqlJs({ locateFile: f => path.join(__dirname, '..', 'site_src', 'app', f) });
  const db = new SQL.Database(fs.readFileSync(dbf));
  const schema = JSON.parse(fs.readFileSync(schf)), places = JSON.parse(fs.readFileSync(plf));
  const ctx = PDC.makeCtx(schema, places);
  const qs = JSON.parse(fs.readFileSync(path.join(__dirname, 'questions.json')));
  const norm = v => typeof v === 'number' ? Math.round(v * 100) / 100 : v === null ? null : String(v);
  const colsOf = r => r.columns.map((c, i) => r.values.map(row => norm(row[i])).map(String).sort().join('|'));
  const run = sql => { const r = db.exec(sql); return r.length ? r[r.length - 1] : { columns: [], values: [] }; };
  const results = [];
  for (const q of qs) {
    const rec = { id: q.id, q: q.q, paraphrase: !!q.paraphrase };
    const t0 = Date.now();
    const plan = PDC.plan(q.q, ctx);
    rec.ms = Date.now() - t0;
    if (plan.error) { rec.status = 'no_plan'; results.push(rec); continue; }
    rec.sql = plan.sql;
    const g = PDC.guard(plan.sql, schema.tables, 5000);
    if (!g.ok) { rec.status = 'guard_fail'; rec.error = g.error; results.push(rec); continue; }
    let pred, gold;
    try { pred = run(g.sql); } catch (e) { rec.status = 'sql_error'; rec.error = String(e.message); results.push(rec); continue; }
    try { gold = run(q.gold); } catch (e) { rec.status = 'gold_error'; rec.error = String(e.message); results.push(rec); continue; }
    const pc = colsOf(pred), gc = colsOf(gold);
    const sameRows = pred.values.length === gold.values.length;
    const matched = gc.every(c => pc.includes(c));
    rec.status = sameRows && matched ? 'correct' : 'wrong';
    rec.rows = [pred.values.length, gold.values.length];
    results.push(rec);
  }
  const sum = set => {
    const n = set.length, c = set.filter(r => r.status === 'correct').length, valid = set.filter(r => ['correct', 'wrong'].includes(r.status)).length;
    return { questions: n, correct: c, valid_sql: valid, execution_accuracy: +(c / n).toFixed(3) };
  };
  const out = { date: new Date().toISOString(), planner: 'rules', db_sha_note: path.basename(dbf),
    all: sum(results), seen_patterns: sum(results.filter(r => !r.paraphrase)), paraphrases: sum(results.filter(r => r.paraphrase)), results };
  fs.writeFileSync(outf, JSON.stringify(out, null, 1));
  console.log(JSON.stringify({ all: out.all, seen: out.seen_patterns, paraphrases: out.paraphrases }));
  for (const r of results) if (r.status !== 'correct') console.log(r.id, r.status, r.rows || '', r.error || '', (r.sql || '').slice(0, 160));
})();
