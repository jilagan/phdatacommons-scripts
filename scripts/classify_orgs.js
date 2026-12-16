// Suggest a PSIC 2019 class for each organisation record (machine suggestion, never official).
// usage: node scripts/classify_orgs.js <psic.json> <orgs.json> <out.csv>
// orgs.json: [{id, source, name, text}]
const fs = require('fs'), path = require('path');
const PSIC = require(path.join(__dirname, '..', 'site_src', 'app', 'psic.js'));
const [pf, of, outf] = process.argv.slice(2);
const ix = PSIC.build(JSON.parse(fs.readFileSync(pf)));
const q = v => { const s = v === null || v === undefined ? '' : String(v); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
const rows = [['org_id', 'source', 'name', 'input_text', 'class', 'class_title', 'subclass', 'subclass_title', 'second_class', 'confidence', 'score', 'method']];
const conf = {};
for (const o of JSON.parse(fs.readFileSync(of))) {
  const s = PSIC.suggest(ix, o.text, 3);
  if (!s.length) { rows.push([o.id, o.source, o.name, o.text, '', '', '', '', '', 'none', '', 'psic.js BM25 v1']); conf.none = (conf.none || 0) + 1; continue; }
  const t = s[0];
  // inputs are names and sector tags, not business descriptions: never more than medium
  if (t.confidence === 'high') t.confidence = 'medium';
  conf[t.confidence] = (conf[t.confidence] || 0) + 1;
  rows.push([o.id, o.source, o.name, o.text, t.class, t.title, t.subclass || '', t.subclass_title || '', s[1] ? s[1].class : '', t.confidence, t.score, 'psic.js BM25 v1 over PSIC 2019 text; input is name + sector tags only, so confidence is capped at medium']);
}
fs.writeFileSync(outf, rows.map(r => r.map(q).join(',')).join('\n') + '\n');
console.log(JSON.stringify({ records: rows.length - 1, by_confidence: conf }));
