// usage: node eval/run_psic_eval.js <psic.json> <psic_cases.json> <out.json>
const fs = require('fs'), path = require('path');
const PSIC = require(path.join(__dirname, '..', 'site_src', 'app', 'psic.js'));
const [pf, cf, outf] = process.argv.slice(2);
const ix = PSIC.build(JSON.parse(fs.readFileSync(pf)));
const res = JSON.parse(fs.readFileSync(cf)).cases.map(([text, gold]) => {
  const s = PSIC.suggest(ix, text, 5);
  const top = s[0] || {};
  const outcome = top.class === gold ? 'exact class' : (top.class || '').slice(0, 3) === gold.slice(0, 3) ? 'same group' : s.slice(0, 3).some(x => x.class === gold) ? 'in top 3' : 'wrong';
  return { text, gold, top: top.class, top_title: top.title, confidence: top.confidence, top3: s.slice(0, 3).map(x => x.class), outcome };
});
const n = k => res.filter(r => r.outcome === k).length;
const byConf = {}; for (const r of res) { byConf[r.confidence] = byConf[r.confidence] || { n: 0, exact: 0 }; byConf[r.confidence].n++; byConf[r.confidence].exact += r.outcome === 'exact class'; }
const summary = { cases: res.length, exact: n('exact class'), same_group: n('same group'), in_top3: n('in top 3'), wrong: n('wrong'), by_confidence: byConf };
fs.writeFileSync(outf, JSON.stringify({ summary, results: res }, null, 1));
console.log(JSON.stringify(summary)); res.forEach(r => console.log(r.outcome.padEnd(11), r.gold, r.top, r.confidence, '|', r.text.slice(0, 50), '->', r.top_title));
