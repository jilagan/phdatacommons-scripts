/* PSIC 2019 suggester: BM25 over class and subclass titles, descriptions and inclusions,
   with a small synonym table for words businesses use about themselves (fintech, BPO, SaaS).
   A suggestion, never an official code. Works in the browser (window.PSIC) and in node. */
(function (root) {
  'use strict';
  const STOP = new Set('a an and or of the in on for to with by from as at is are be its their this that other others n e c nec etc e g i e such activities activity services service including include includes except not which who than into'.split(' '));
  const stem = w => w.replace(/(ies)$/, 'y').replace(/(ing|ed|es|s)$/, '').replace(/(al|ic)$/, '');
  const toks = s => String(s || '').toLowerCase().replace(/e-commerce/g, 'ecommerce').replace(/[^a-z0-9]+/g, ' ').split(' ')
    .filter(w => w.length > 1 && !STOP.has(w)).map(stem).filter(w => w.length > 1);

  // Words people use for their business, expanded into PSIC's own wording
  const SYN = [
    [/\b(fintech|payments?|e-?wallet|mobile wallet|remittance|e-?money)\b/, 'other activities auxiliary to financial service activities auxiliary financial'],
    [/\b(lending app|digital lending|microfinance|consumer loans?)\b/, 'other credit granting'],
    [/\b(bank|banking)\b/, 'universal banking commercial banking monetary intermediation deposits'],
    [/\b(vc|venture capital|investor|investment|private equity|fund)\b/, 'trusts funds similar financial entities investment holding activities'],
    [/\b(insurtech|insurance)\b/, 'insurance non-life insurance agents brokers'],
    [/\b(e-?commerce|ecommerce|marketplace|online store|online shop)\b/, 'retail sale via internet mail order houses'],
    [/\b(saas|software|app|apps|platform|b2b)\b/, 'computer programming software publishing'],
    [/\b(custom software|software development|programming|developers?|dev shop)\b/, 'computer programming activities programming'],
    [/\b(contact cent(er|re)|call cent(er|re)|voice)\b/, 'call centers activities voice call centers'],
    [/\b(it-?bpm|bpo|outsourcing|back-?office|non-?voice|shared services)\b/, 'back-office operations activities non-voice back-office'],
    [/\b(analytics|data science|big data|data)\b/, 'data processing hosting related activities'],
    [/\b(ai|artificial intelligence|machine learning)\b/, 'other information technology computer service computer programming'],
    [/\b(cyber ?security|it services|managed services|systems integration|it consulting)\b/, 'computer consultancy computer facilities management other information technology'],
    [/\b(cloud|hosting|data cent(er|re))\b/, 'data processing hosting related activities'],
    [/\b(logistics|freight|warehousing)\b/, 'warehousing support activities transportation freight'],
    [/\b(courier|parcel|last-?mile)\b/, 'courier activities courier'],
    [/\b(university|college|degree programs?)\b/, 'higher education higher education'],
    [/\b(edtech|education|school|training|e-?learning)\b/, 'education support activities other education'],
    [/\b(healthtech|health|telemedicine|clinic|medical)\b/, 'human health activities medical practice'],
    [/\b(agritech|agriculture|farm|farming)\b/, 'support activities crop production agricultural'],
    [/\b(proptech|real estate|property)\b/, 'real estate activities fee contract basis buying selling renting'],
    [/\b(game|games|gaming|esports)\b/, 'software publishing software publishing'],
    [/\b(media|content|film|animation)\b|\bvideo(?! games?)\b/, 'motion picture video television programme production'],
    [/\b(marketing|advertising|digital agency|adtech)\b/, 'advertising agency'],
    [/\b(consulting|consultancy|advisory)\b/, 'management consultancy'],
    [/\b(mobile network|cellular|prepaid load|mobile data)\b/, 'wireless telecommunications activities'],
    [/\b(fixed-?line|landline|fib(er|re)|broadband|isp|internet service|cable)\b/, 'wired telecommunications activities wired'],
    [/\b(telecom|telco)\b/, 'telecommunications'],
    [/\b(cleantech|solar|renewable|energy|power)\b/, 'electric power generation transmission distribution'],
    [/\b(travel|tourism|booking)\b/, 'travel agency tour operator reservation'],
    [/\b(food ?tech|restaurant|food delivery|cloud kitchen)\b/, 'restaurants mobile food service'],
    [/\b(ride-?hailing|mobility|transport app)\b/, 'other passenger land transport'],
    [/\b(hr ?tech|recruitment|staffing|jobs)\b/, 'employment placement agencies'],
    [/\b(legal ?tech|law)\b/, 'legal activities'],
    [/\b(accounting|bookkeeping|tax)\b/, 'accounting bookkeeping auditing tax consultancy'],
    [/\b(pharmacy|pharmacies|drugstores?|botika)\b/, 'retail sale pharmaceutical medical goods specialized stores'],
    [/\b(hardware|iot|robotics|electronics)\b/, 'manufacture electronic components computers'],
    [/\b(incubator|accelerator)\b/, 'business support service activities'],
    [/\b(association|chamber|industry group)\b/, 'business employers membership organizations']
  ];

  function build(rows) {
    // rows: [{code, level, title, description, inclusions, exclusions, section, division, grp, cls}]
    const byCode = {};
    for (const r of rows) byCode[r.code] = r;
    const docs = rows.filter(r => r.level === 'class' || r.level === 'subclass').map(r => {
      const cls = r.level === 'class' ? r : byCode[r.code.slice(0, 4)] || {};
      const grp = byCode[r.code.slice(0, 3)] || {};
      const tf = new Map();
      const add = (s, w) => toks(s).forEach(x => tf.set(x, (tf.get(x) || 0) + w));
      add(r.title, 3); add(r.description, 1); add(r.inclusions, 1); add(cls.title, r.level === 'subclass' ? 1 : 0); add(grp.title, 1);
      let len = 0; tf.forEach(v => len += v);
      return { code: r.code, cls: r.code.slice(0, 4), tf, len };
    });
    const df = new Map();
    docs.forEach(d => d.tf.forEach((_, w) => df.set(w, (df.get(w) || 0) + 1)));
    const avg = docs.reduce((a, d) => a + d.len, 0) / docs.length;
    return { byCode, docs, df, avg, N: docs.length };
  }

  function expand(text) {
    const low = String(text || '').toLowerCase();
    const extra = SYN.filter(([re]) => re.test(low)).map(([, s]) => s);
    return { text: low + ' ' + extra.join(' '), expanded: extra.length };
  }

  function suggest(ix, text, k) {
    const ex = expand(text);
    const q = [...new Set(toks(ex.text))];
    const k1 = 1.2, b = 0.75;
    const best = new Map(); // class code -> {score, code}
    for (const d of ix.docs) {
      let s = 0;
      for (const w of q) {
        const f = d.tf.get(w); if (!f) continue;
        const n = ix.df.get(w);
        s += Math.log(1 + (ix.N - n + 0.5) / (n + 0.5)) * (f * (k1 + 1)) / (f + k1 * (1 - b + b * d.len / ix.avg));
      }
      if (s > 0 && (!best.has(d.cls) || best.get(d.cls).score < s)) best.set(d.cls, { score: s, code: d.code });
    }
    const ranked = [...best.entries()].sort((a, c) => c[1].score - a[1].score).slice(0, k || 5);
    const out = ranked.map(([cls, v]) => {
      const C = ix.byCode[cls] || {}, sub = ix.byCode[v.code] || {};
      const path = [C.section, cls.slice(0, 2), cls.slice(0, 3), cls].map(c => ix.byCode[c]).filter(Boolean).map(r => ({ code: r.code, level: r.level, title: r.title }));
      return { class: cls, title: C.title, subclass: v.code !== cls ? v.code : null, subclass_title: v.code !== cls ? sub.title : null, score: +v.score.toFixed(2), path, exclusions: C.exclusions || null };
    });
    if (out.length) {
      const s1 = out[0].score, s2 = out[1] ? out[1].score : 0;
      const words = toks(text).length;
      let conf = s1 >= 6 && s1 >= 1.4 * s2 ? 'high' : s1 >= 3.5 && s1 >= 1.15 * s2 ? 'medium' : 'low';
      if (words < 3 && conf === 'high') conf = 'medium';
      out[0].confidence = conf;
      out[0].why = `${conf} confidence: top score ${s1.toFixed(1)} vs ${s2.toFixed(1)} for the next class${ex.expanded ? '; business terms were expanded into PSIC wording' : ''}${words < 3 ? '; very short input' : ''}.`;
    }
    return out;
  }

  const api = { build, suggest, toks };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.PSIC = api;
})(this);
