/* PH Data Commons rule-based planner and SQL guard.
   Turns a plain-language question into one SELECT over the query layer.
   Runs in the browser (window.PDC) and in node (module.exports) for the benchmark.
   Gemini replaces plan() when a key is configured; guard() checks every query either way. */
(function (root) {
  'use strict';

  const ADDITIVE = new Set(['flood_cost', 'flood_projects', 'fixed_tests', 'mobile_tests', 'audit_findings']);
  const STOP = new Set(['bay', 'del', 'sur', 'norte', 'city', 'san', 'santa', 'general', 'new', 'mobile', 'fixed', 'internet',
    'speed', 'budget', 'flood', 'population', 'region', 'province', 'top', 'most', 'pay', 'data', 'philippines', 'luna', 'magsaysay',
    'bonifacio', 'rizal', 'quezon', 'roxas', 'del pilar', 'aurora', 'victoria', 'union', 'progreso', 'liberty', 'mercedes', 'lopez',
    'alfonso', 'santo tomas', 'pilar', 'concepcion', 'trinidad', 'esperanza', 'paz', 'jose', 'maria', 'enrique', 'carmen', 'dolores',
    'salvador', 'garcia', 'jones', 'magallanes', 'cuenca', 'banaue', 'average', 'total', 'cost', 'bills', 'senate', 'house',
    'opinion', 'audit', 'per', 'person', 'compare', 'versus', 'trend', 'map', 'show', 'list', 'which', 'what', 'where', 'how',
    'many', 'number', 'count', 'in', 'of', 'and', 'the', 'by', 'for', 'to', 'over', 'time', 'year', 'quarter', 'month', 'since',
    'lowest', 'highest', 'cities', 'towns', 'municipalities', 'provinces', 'regions', 'department', 'agency', 'agencies']);
  // Place-name words kept only when the question frames them as a place ("in Rizal", "Quezon province")
  const FRAMED_ONLY = new Set(['rizal', 'quezon', 'aurora', 'union', 'luna', 'magsaysay', 'bonifacio', 'roxas', 'victoria', 'pilar',
    'concepcion', 'trinidad', 'esperanza', 'paz', 'carmen', 'dolores', 'jones', 'garcia', 'lopez', 'mercedes', 'alfonso', 'salvador',
    'magallanes', 'cuenca', 'banaue', 'santo tomas', 'del pilar', 'liberty', 'progreso', 'jose', 'maria', 'enrique']);

  const ACRO = new Set(['ncr', 'qc']);
  // words that say nothing about which measure is wanted; anything else unmatched means we lack the data
  const GENERIC = new Set(['the', 'and', 'for', 'how', 'are', 'was', 'what', 'whats', 'show', 'tell', 'give', 'about', 'data', 'stats', 'statistics', 'info', 'information', 'profile', 'facts', 'summary', 'overview', 'city', 'town', 'province', 'region', 'municipality', 'many', 'much', 'with', 'from', 'this', 'that', 'there', 'have', 'does', 'is', 'of', 'in', 'me', 'all', 'latest', 'current', 'now', 'today', 'figures', 'numbers', 'number', 'count', 'total', 'size']);
  const norm = s => (s || '').toLowerCase().replace(/ñ/g, 'n').replace(/\(.*?\)/g, ' ')
    .replace(/\bcity of\b|\bmunicipality of\b/g, ' ').replace(/[^a-z0-9]+/g, ' ').trim();
  const q1 = s => "'" + String(s).replace(/'/g, "''") + "'";

  function wantsVars(q, ctx) {
    const v = [];
    const have = id => !ctx || !!ctx.vars[id];
    const has = re => re.test(q);
    const flood = has(/flood/);
    if (flood && has(/project|how many|number of|count/)) v.push('flood_projects');
    if (flood && (has(/cost|spend|money|contract|peso|php|amount|budget|worth|billion|million/) || !v.length)) v.push('flood_cost');
    const net = has(/internet|broadband|wifi|wi-fi|speed|download|mbps|connectivity/);
    if (net) {
      const mob = has(/mobile|cellular|cell|4g|5g|lte/);
      if (has(/\btests?\b/)) v.push(mob ? 'mobile_tests' : 'fixed_tests');
      else v.push(mob ? 'mobile_download_mbps' : 'fixed_download_mbps');
    }
    if (has(/\bno2\b|nitrogen|air pollution|air quality|pollution/)) v.push('no2_umol_m2');
    if (has(/startups?\b/)) v.push('startups');
    else if (has(/organi[sz]ations?|companies|firms|tech firms|investors/)) v.push('organisations');
    if (has(/finding/)) v.push('audit_findings');
    if (!flood && has(/revenue|income/)) v.push('lgu_revenue');
    if (!flood && has(/expense|expenditure/)) v.push('lgu_expenses');
    if (has(/\bassets?\b/)) v.push('lgu_assets');
    if (has(/\bwomen\b|female|gender/) && has(/elect|official|councilor|mayor|winner|seat|politic/)) v.push('local_winners_women_share');
    if (has(/dynast|same surname|shared surname|surname|political famil/)) v.push('local_seats_shared_surname');
    if (has(/mayor/) && has(/candidate|contest|opponent|running/)) v.push('mayor_candidates');
    if (has(/mayor/) && has(/margin|landslide|close race|competitive/)) v.push('mayor_margin_pts');
    if (has(/mayor/) && has(/votes|turnout|voters/) && !has(/margin/)) v.push('mayor_votes');
    if (has(/\bpm ?2(\.| )?5\b|particulate/)) v.push(has(/sensor|bmm|clarity|breathe/) || !have('cams_pm25') ? 'sensor_pm25' : 'cams_pm25');
    if (has(/\bpm ?10\b/)) v.push('cams_pm10');
    if (has(/\buv\b|ultraviolet|sun index/)) v.push('uv_index');
    if (has(/\bozone\b|\bo3\b/)) v.push('cams_o3');
    if (has(/population|people|residents|populous|populated|inhabitants/) && !has(/per (person|capita|resident|100k|100,000)/)) v.push('population');
    return [...new Set(v)];
  }

  function findPlaces(q, ctx) {
    const words = norm(q).split(' ').filter(Boolean);
    const raw = ' ' + q.toLowerCase() + ' ';
    const out = [];
    const used = new Array(words.length).fill(false);
    for (let n = 5; n >= 1; n--) {
      for (let i = 0; i + n <= words.length; i++) {
        if (used.slice(i, i + n).some(Boolean)) continue;
        const g = words.slice(i, i + n).join(' ');
        const codes = ctx.aliases[g];
        if (!codes) continue;
        if (n === 1 && ((g.length < 4 && !ACRO.has(g)) || (STOP.has(g) && !FRAMED_ONLY.has(g)))) continue;
        if (FRAMED_ONLY.has(g)) {
          const framed = new RegExp('\\b(in|of|for|vs|versus|and|from|' + '|' + ')\\s+' + g.replace(/ /g, '\\s+') + '\\b').test(raw.replace(/ñ/g, 'n')) ||
            new RegExp('\\b' + g + '\\s+(province|city|town|municipality)\\b').test(raw);
          if (!framed) continue;
        }
        let best = codes.map(c => ctx.byCode[c]).filter(Boolean);
        const wantProv = new RegExp('\\b' + g + '\\s+province\\b').test(raw) || /\bprovince of\b/.test(raw);
        const wantCity = new RegExp('\\b' + g + '\\s+city\\b').test(raw) || new RegExp('\\bcity of\\s+' + g).test(raw);
        if (wantProv) best = best.filter(p => p.t === 'province').length ? best.filter(p => p.t === 'province') : best;
        else if (wantCity) best = best.filter(p => p.t === 'city').length ? best.filter(p => p.t === 'city') : best;
        best.sort((a, b) => (rank(b) - rank(a)));
        if (!best.length) continue;
        out.push({ code: best[0].c, name: best[0].n, type: best[0].t, at: i });
        for (let k = i; k < i + n; k++) used[k] = true;
      }
    }
    out.sort((a, b) => a.at - b.at);
    return out;
    function rank(p) { return ({ region: 3e9, province: 2e9, city: 1e9 }[p.t] || 0) * 0 + (p.pop || 0) + (p.t === 'region' ? 1e9 : 0); }
  }

  function years(q) {
    const ys = [...q.matchAll(/\b(19[89]\d|20[0-3]\d)\b/g)].map(m => +m[1]);
    const qm = q.match(/\b(20\d\d)\s*-?\s*q([1-4])\b/) || q.match(/\bq([1-4])\s*(?:of\s*)?(20\d\d)\b/);
    let quarter = null;
    if (qm) quarter = qm[1].length === 4 ? `${qm[1]}-Q${qm[2]}` : `${qm[2]}-Q${qm[1]}`;
    return { ys, quarter };
  }

  function level(q) {
    if (/\b(by|per|each|every|across|all|which|what) (provinces?)\b|\bprovinces\b/.test(q)) return 'province';
    if (/\b(by|per|each|every|across|all|which|what) (regions?)\b|\bregions\b/.test(q)) return 'region';
    if (/\b(most|least|largest|smallest|highest|lowest|biggest|richest|poorest)\b[a-z ]{0,30}\b(region|province)\b/.test(q)) return /province\b/.test(q.match(/\b(region|province)\b/)[0]) ? 'province' : 'region';
    if (/\bcities|\btowns|municipalit|\bby (city|town)|\blgus\b|\bwhich (city|town)|\bwhat (city|town)/.test(q)) return 'city';
    return null;
  }

  function scopeCond(alias, place) {
    if (!place) return '';
    if (place.type === 'region') return ` AND ${alias}.region = ${q1(place.code)}`;
    if (place.type === 'province') return ` AND ${alias}.province = ${q1(place.code)}`;
    return '';
  }

  function periodCond(v, t, ctx, alias) {
    const a = alias || 'o';
    const vi = ctx.vars[v] || {};
    const quarterly = /Q/.test(vi.periods || '');
    const monthly = /\d{4}-\d{2}\b/.test(vi.periods || '') && !quarterly;
    if (t.quarter && quarterly) return { cond: ` AND ${a}.period = ${q1(t.quarter)}`, label: t.quarter };
    if (t.ys.length === 1) {
      const y = t.ys[0];
      if (quarterly) return { cond: ` AND ${a}.period = (SELECT MAX(period) FROM observation WHERE variable = ${q1(v)} AND period LIKE '${y}-%')`, label: `latest quarter of ${y}` };
      if (monthly) return { cond: ` AND ${a}.period LIKE '${y}-%'`, label: String(y), sum: false, avg: true };
      return { cond: ` AND ${a}.period = '${y}'`, label: String(y) };
    }
    if (t.ys.length >= 2) {
      const lo = Math.min(...t.ys), hi = Math.max(...t.ys);
      return { cond: ` AND substr(${a}.period,1,4) BETWEEN '${lo}' AND '${hi}'`, label: `${lo} to ${hi}`, sum: ADDITIVE.has(v) };
    }
    if (ADDITIVE.has(v) && !quarterly) return { cond: '', label: 'all years', sum: true };
    return { cond: ` AND ${a}.period = (SELECT MAX(period) FROM observation WHERE variable = ${q1(v)})`, label: 'latest period' };
  }

  function plan(question, ctx) {
    const q = ' ' + question.toLowerCase().replace(/[?!.]+/g, ' ').replace(/\s+/g, ' ') + ' ';
    const t = years(q);
    const topm = q.match(/\b(top|bottom|first)\s+(\d{1,3})\b/) || q.match(/\b(\d{1,3})\s+(highest|lowest|largest|biggest|smallest|most|least|fastest|slowest)\b/) ||
      q.match(/\b(highest|lowest|largest|biggest|smallest|most|least|fastest|slowest)\s+(\d{1,3})\b/);
    let N = topm ? +(topm[2] && /^\d+$/.test(topm[2]) ? topm[2] : topm[1]) : null;
    const asc = /\b(lowest|least|smallest|slowest|bottom|fewest|worst)\b/.test(q);
    const rankWords = /\b(top|highest|most|largest|biggest|fastest|lowest|least|smallest|slowest|bottom|fewest|rank|ranking|best|worst|leading)\b/.test(q);
    const trend = /over time|trend|by year|per year|each year|every year|yearly|annual|since|history|historical|over the years|through the years|timeline|by quarter|quarterly|by month|monthly|through the year|changed|change|growth|grown/.test(q) || t.ys.length >= 2;
    const perCap = /per (person|capita|resident|head)/.test(q);
    const per100k = /per 100 ?k|per 100,000|per hundred thousand/.test(q);
    const places = findPlaces(q, ctx);
    const totalWords = /\b(total|overall|how many|all years|cumulative|altogether)\b/.test(q);
    if (!places.length && (/\b(philippines|nationwide|whole country|national total)\b/.test(q) || (totalWords && !rankWords && !/\bby\b|\bper (city|town|province|region)\b|\beach\b/.test(q))))
      places.push({ code: 'PH', name: 'Philippines', type: 'country', at: 0 });
    const lvl = level(q);
    const plan = { question, planner: 'rules' };

    // ---------- PSIC: classify a business, look up a code, list firms by suggested class
    if (/\bpsic\b|industrial classification|\bclassify\b/.test(q)) {
      const has = t => ctx.schema && ctx.schema.tables && ctx.schema.tables[t];
      const code = q.match(/\b(\d{4,5})\b/);
      const cm = question.match(/(?:classify|psic (?:code|class) (?:for|of)|what psic (?:code|class) (?:is|fits|for))\s*:?\s*(.+)$/i);
      if (cm && !code) return Object.assign(plan, { classify: cm[1].trim(), explanation: 'Suggests PSIC 2019 classes for a business description. Open the Classify page for the top five with their code paths.' });
      if (code && /\b(firms?|companies|businesses|startups|organi[sz]ations|records)\b/.test(q) && has('org_psic')) {
        const c = code[1].slice(0, 4);
        plan.sql = `SELECT o.name, o.source, o.class, o.class_title, o.confidence FROM org_psic o WHERE o.class = ${q1(c)} ORDER BY o.confidence, o.name LIMIT 500`;
        plan.chart = { type: 'table' };
        plan.explanation = `StartupPulse and tech-firm records whose suggested PSIC class is ${c}. Suggestions are machine-made from names and sector tags; confidence is shown.`;
        return plan;
      }
      if (/\b(firms?|companies|businesses|startups|organi[sz]ations|records)\b/.test(q) && has('org_psic')) {
        plan.sql = `SELECT o.class, o.class_title, COUNT(*) AS records FROM org_psic o WHERE o.class <> '' GROUP BY o.class, o.class_title ORDER BY records DESC LIMIT 30`;
        plan.chart = { type: 'bar', x: 'class_title', y: 'records' };
        plan.explanation = 'StartupPulse and tech-firm records by suggested PSIC class (machine suggestion from names and sector tags).';
        return plan;
      }
      if (code && has('psic')) {
        plan.sql = `SELECT code, level, title, description, inclusions, exclusions FROM psic WHERE code = ${q1(code[1])} OR (code LIKE ${q1(code[1] + '%')} AND length(code) = ${code[1].length + 1}) ORDER BY code`;
        plan.chart = { type: 'table' };
        plan.explanation = `PSIC 2019 entry ${code[1]} and its subclasses, from PSA.`;
        return plan;
      }
      if (has('psic')) {
        plan.sql = `SELECT code, title FROM psic WHERE level = 'section' ORDER BY code`;
        plan.chart = { type: 'table' };
        plan.explanation = 'PSIC 2019 sections, from PSA. Ask "PSIC 6201" for one code, or "classify <a business description>".';
        return plan;
      }
    }

    // ---------- fact-table intents
    if (/\bbills?\b|legislation|\blaws?\b/.test(q)) {
      const tm = q.match(/\b(?:about|on|regarding|related to|mentioning|with)\s+([a-z0-9 \-]+?)\s*(?:by|in|per|over|filed|since|$)/);
      let topic = tm ? tm[1].trim().replace(/^(the|a|an)\s+/, '') : '';
      if (/^(congress|year|chamber|time)$/.test(topic)) topic = '';
      const ch = /\bsenate\b/.test(q) ? "'SB'" : /\bhouse\b/.test(q) ? "'HB'" : null;
      const cong = q.match(/\b(\d{1,2})(?:st|nd|rd|th)\s+congress\b/);
      let where = 'WHERE 1=1';
      if (topic) where += ` AND (lower(title) LIKE ${q1('%' + topic + '%')} OR lower(subjects) LIKE ${q1('%' + topic + '%')})`;
      if (ch) where += ` AND chamber = ${ch}`;
      if (cong) where += ` AND congress = ${+cong[1]}`;
      if (/\blist|which|show me the|titles?\b/.test(q) && topic) {
        return done(plan, `SELECT b.chamber, b.congress, b.number, b.title, b.date_filed, s.source_url FROM bill b JOIN v_bill_source s ON s.chamber = b.chamber AND s.congress = b.congress AND s.number = b.number ${where.replace(/\b(title|subjects|chamber|congress)\b/g, 'b.$1')} ORDER BY b.date_filed DESC LIMIT ${N || 50}`,
          { type: 'table' }, `Bills${topic ? ` mentioning "${topic}"` : ''}, newest first.`);
      }
      return done(plan, `SELECT congress, CASE chamber WHEN 'SB' THEN 'Senate' ELSE 'House' END AS chamber, COUNT(*) AS bills FROM bill ${where} GROUP BY congress, chamber ORDER BY congress`,
        { type: 'line', x: 'congress', y: 'bills', series: 'chamber' }, `Bills filed${topic ? ` mentioning "${topic}" in the title or subjects` : ''}, by Congress and chamber.`);
    }
    if (/contractor/.test(q)) {
      let where = "WHERE contractor IS NOT NULL AND contractor <> ''";
      const pl = places[0];
      if (pl) where += pl.type === 'city' ? ` AND psgc_city_municipality = ${q1(pl.code)}` : pl.type === 'province' ? ` AND province_code = ${q1(pl.code)}` : pl.type === 'region' ? ` AND region_code = ${q1(pl.code)}` : '';
      if (t.ys.length === 1) where += ` AND funding_year = ${t.ys[0]}`;
      return done(plan, `SELECT contractor, COUNT(*) AS projects, SUM(contract_cost_php) AS contract_cost_php FROM flood_project ${where} GROUP BY contractor ORDER BY contract_cost_php DESC LIMIT ${N || 10}`,
        { type: 'bar', x: 'contractor', y: 'contract_cost_php' }, `Flood-control contractors${pl ? ' in ' + pl.name : ''}${t.ys.length === 1 ? ', funding year ' + t.ys[0] : ''}, by total contract cost.`);
    }
    if (/opinion|unqualified|unmodified|disclaimer|adverse|qualified/.test(q)) {
      const pl = places.find(p => p.type === 'city' || p.type === 'province');
      if (pl) return done(plan, `SELECT year, opinion FROM lgu_audit_opinion WHERE place = ${q1(pl.code)} ORDER BY year`,
        { type: 'table' }, `COA audit opinion on ${pl.name}, by year.`);
      const y = t.ys[0] || 2025;
      if (trend) return done(plan, `SELECT year, opinion, COUNT(*) AS lgus FROM lgu_audit_opinion WHERE opinion IS NOT NULL GROUP BY year, opinion ORDER BY year`,
        { type: 'line', x: 'year', y: 'lgus', series: 'opinion' }, 'COA audit opinions on LGUs, count per year.');
      return done(plan, `SELECT opinion, COUNT(*) AS lgus FROM lgu_audit_opinion WHERE year = ${y} GROUP BY opinion ORDER BY lgus DESC`,
        { type: 'bar', x: 'opinion', y: 'lgus' }, `COA audit opinions on LGUs, ${y}.`);
    }
    if (/salar|compensation|\bpay\b|paid|earn/.test(q)) {
      const avg = /average|mean|per official/.test(q);
      const col = avg ? 'avg_pay_php' : 'total_pay_php';
      if (trend) {
        const am = q.match(/\b(?:of|for|at|in)\s+(?:the\s+)?([a-z][a-z ]+?)\s*(?:over|by|since|trend|$)/);
        const ag = am ? am[1].trim() : '';
        return done(plan, `SELECT year, SUM(total_pay_php) AS total_pay_php, SUM(officials) AS officials FROM salary_agency_year${ag ? ` WHERE lower(agency) LIKE ${q1('%' + ag + '%')}` : ''} GROUP BY year ORDER BY year`,
          { type: 'line', x: 'year', y: 'total_pay_php' }, `Pay of officials reported to COA${ag ? ` at agencies matching "${ag}"` : ', all agencies'}, by year.`);
      }
      const y = t.ys[0] || 2025;
      return done(plan, `SELECT agency, sector, officials, ${col} FROM salary_agency_year WHERE year = ${y} ORDER BY ${col} ${asc ? 'ASC' : 'DESC'} LIMIT ${N || 10}`,
        { type: 'bar', x: 'agency', y: col }, `${avg ? 'Average' : 'Total'} pay of officials by agency, ${y} (COA salary reports, agency totals).`);
    }
    if (/\bschools?\b/.test(q)) {
      return done(plan, `SELECT city, COUNT(*) AS schools FROM school GROUP BY city ORDER BY schools ${asc ? 'ASC' : 'DESC'}${N ? ' LIMIT ' + N : ''}`,
        { type: 'bar', x: 'city', y: 'schools' }, 'Schools in the NCR directory, by city. NCR only.');
    }
    if (/\b(budget|appropriation|gaa|nep|allocation)\b/.test(q) && !/flood/.test(q)) {
      const type = /\bnep\b|proposed|expenditure program/.test(q) ? 'NEP' : 'GAA';
      const y = t.ys[0] || (type === 'GAA' ? 2025 : 2026);
      if (trend) return done(plan, `SELECT fiscal_year, SUM(amount) AS amount_php FROM budget WHERE budget_type = '${type}'${deptCond(q)} GROUP BY fiscal_year ORDER BY fiscal_year`,
        { type: 'line', x: 'fiscal_year', y: 'amount_php' }, `National budget (${type})${deptLabel(q)}, by year.`);
      if ((totalWords || /\bnational budget\b/) && !/\bby\b|\bper\b|\beach\b/.test(q) && lvl !== 'region' && !places.some(p => p.type === 'region'))
        return done(plan, deptPat(q) ? `SELECT department, fiscal_year, SUM(amount) AS amount_php FROM budget WHERE budget_type = '${type}' AND fiscal_year = ${y}${deptCond(q)} GROUP BY department, fiscal_year`
          : `SELECT fiscal_year, SUM(amount) AS amount_php FROM budget WHERE budget_type = '${type}' AND fiscal_year = ${y} GROUP BY fiscal_year`,
          { type: 'number', x: 'fiscal_year', y: 'amount_php' }, `Total national budget (${type}) ${y}${deptLabel(q)}.`);
      if (lvl === 'region' || places.some(p => p.type === 'region')) {
        return done(plan, `SELECT region, SUM(amount) AS amount_php FROM budget WHERE budget_type = '${type}' AND fiscal_year = ${y}${deptCond(q)} GROUP BY region ORDER BY amount_php DESC`,
          { type: 'bar', x: 'region', y: 'amount_php' }, `National budget (${type}) ${y}${deptLabel(q)}, by region tag of the line item.`);
      }
      return done(plan, `SELECT department, SUM(amount) AS amount_php FROM budget WHERE budget_type = '${type}' AND fiscal_year = ${y}${deptCond(q)} GROUP BY department ORDER BY amount_php ${asc ? 'ASC' : 'DESC'} LIMIT ${N || 10}`,
        { type: 'bar', x: 'department', y: 'amount_php' }, `National budget (${type}) ${y}, by department.`);
    }
    if (/\b(list|which|name|names)\b/.test(q) && /startups?|organi[sz]ations|companies|firms/.test(q) && places.length) {
      const pl = places[0];
      const col = pl.type === 'city' ? 'psgc_city_municipality' : null;
      const where = col ? `${col} = ${q1(pl.code)}` : `substr(psgc_city_municipality,1,${pl.type === 'province' ? 7 : 4}) = ${q1(pl.code)}`;
      const st = /startups?/.test(q) ? " AND types LIKE '%Startup%'" : '';
      return done(plan, `SELECT name, types, sectors, funding_usd_reported, barangay, city_municipality FROM organisation WHERE ${where}${st} ORDER BY funding_usd_reported DESC NULLS LAST, name LIMIT ${N || 100}`,
        { type: 'table' }, `${st ? 'Startups' : 'Organisations'} placed in ${pl.name} (StartupPulse).`);
    }
    if (/\b(list|which)\b.*\bflood\b.*\bprojects?\b/.test(q) && places.length) {
      const pl = places[0];
      const col = { city: 'psgc_city_municipality', province: 'province_code', region: 'region_code' }[pl.type] || 'psgc_city_municipality';
      return done(plan, `SELECT contract_id, description, contractor, funding_year, contract_cost_php, city_municipality FROM flood_project WHERE ${col} = ${q1(pl.code)}${t.ys.length === 1 ? ' AND funding_year = ' + t.ys[0] : ''} ORDER BY contract_cost_php DESC LIMIT ${N || 50}`,
        { type: 'table' }, `Flood-control projects in ${pl.name}, largest first.`);
    }

    // ---------- statistical-variable intents
    let vars = wantsVars(q, ctx).filter(v => ctx.vars[v]);
    if (!vars.length && (perCap || per100k) && /flood/.test(q)) vars = ['flood_cost'];
    if (!vars.length) {
      const placeWords = new Set(places.flatMap(p => norm(p.name).split(' ')).concat(['philippines', 'nationwide', 'national']));
      const left = norm(q).split(' ').filter(w => w.length >= 3 && !/^\d+$/.test(w) && !GENERIC.has(w) && !placeWords.has(w) && !STOP.has(w));
      if (places.length && !left.length) vars = ['population'];
      else if (left.length) return { question, planner: 'rules', error: `The commons has no data on "${left.join(' ')}". It covers population, flood-control spending, internet speed, air quality, startups, LGU finances and audits, the national budget, salaries by agency, bills and local elections.` };
      else return { question, planner: 'rules', error: 'I could not match this question to a variable. Try one of the examples, or name a topic: population, flood-control cost, internet speed, NO2, startups, LGU revenue, audit findings, budget, salaries, bills.' };
    }
    const v = vars[0];
    const V = ctx.vars[v];
    const name = V ? V.name : v;
    const pc = perCap || per100k;
    const pcExpr = (val, place) => per100k ? `${val} * 100000.0 / (SELECT value FROM observation WHERE place = ${place} AND variable = 'population')`
      : `${val} * 1.0 / (SELECT value FROM observation WHERE place = ${place} AND variable = 'population')`;
    const vcol = (pc ? (per100k ? '_per_100k' : '_per_person') : '');
    const unit = V ? V.unit : '';

    // Two variables at once: scatter by place
    if (vars.length >= 2 && !trend && !/population/.test(vars[1])) {
      const [a, b] = vars;
      const L = lvl || 'city';
      const pa = periodCond(a, t, ctx, 'x'), pb = periodCond(b, t, ctx, 'y');
      const ag = (p) => p.sum ? 'SUM' : 'AVG';
      const sql = `SELECT p.code, p.name AS place, ${ag(pa)}(x.value) AS ${a}, (SELECT ${ag(pb)}(y.value) FROM observation y WHERE y.place = p.code AND y.variable = '${b}'${pb.cond}) AS ${b} FROM observation x JOIN place p ON p.code = x.place WHERE x.variable = '${a}' AND p.type = '${L}'${pa.cond}${scopeCond('p', places.find(p => p.type !== 'city'))} GROUP BY p.code HAVING ${b} IS NOT NULL ORDER BY ${a} DESC`;
      return done(plan, sql, { type: 'scatter', x: b, y: a, label: 'place' }, `${ctx.vars[a].name} (${pa.label}) against ${ctx.vars[b].name} (${pb.label}), one dot per ${L === 'city' ? 'city or municipality' : L}.`);
    }

    const pcList = places.filter(p => ['city', 'province', 'region', 'country'].includes(p.type));
    // Trend
    if (trend) {
      let targets = pcList.filter(p => !(lvl && p.type !== lvl && rankWords));
      if (!targets.length) targets = [{ code: 'PH', name: 'Philippines', type: 'country' }];
      if (v === 'no2_umol_m2') targets = [{ code: 'PH13', name: 'Metro Manila', type: 'region' }];
      const lo = t.ys.length ? Math.min(...t.ys) : null, hi = t.ys.length >= 2 ? Math.max(...t.ys) : null;
      let cond = '';
      if (lo && hi) cond = ` AND substr(o.period,1,4) BETWEEN '${lo}' AND '${hi}'`;
      else if (lo && /since|from/.test(q)) cond = ` AND substr(o.period,1,4) >= '${lo}'`;
      else if (lo) cond = ` AND substr(o.period,1,4) = '${lo}'`;
      const val = pc ? pcExpr('o.value', 'o.place') : 'o.value';
      const sql = `SELECT o.period, p.name AS place, ${val} AS ${v}${vcol} FROM observation o JOIN place p ON p.code = o.place WHERE o.variable = '${v}' AND o.place IN (${targets.map(x => q1(x.code)).join(', ')})${cond} ORDER BY o.period, p.name`;
      return done(plan, sql, { type: 'line', x: 'period', y: v + vcol, series: 'place' }, `${name}${pc ? (per100k ? ' per 100,000 people' : ' per person') : ''} over time for ${targets.map(x => x.name).join(', ')}.`);
    }

    const pr = periodCond(v, t, ctx, 'o');
    // One place, one value (or a comparison of a few named places)
    if (pcList.length && !lvl && !rankWords || pcList.length >= 2 && !lvl) {
      const agg = pr.sum ? 'SUM(o.value)' : pr.avg ? 'AVG(o.value)' : 'MAX(o.value)';
      const val = pc ? pcExpr(agg, 'o.place') : agg;
      const sql = `SELECT p.name AS place, ${val} AS ${v}${vcol} FROM observation o JOIN place p ON p.code = o.place WHERE o.variable = '${v}' AND o.place IN (${pcList.map(x => q1(x.code)).join(', ')})${pr.cond} GROUP BY o.place ORDER BY ${v}${vcol} DESC`;
      return done(plan, sql, { type: pcList.length === 1 ? 'number' : 'bar', x: 'place', y: v + vcol, unit }, `${name}${pc ? (per100k ? ' per 100,000 people' : ' per person') : ''}, ${pr.label}, for ${pcList.map(x => x.name).join(' and ')}.`);
    }

    // Ranking or map across places
    let L = lvl || (pcList[0] && pcList[0].type === 'region' ? 'province' : 'city');
    if (pcList[0] && pcList[0].type === 'province' && !lvl) L = 'city';
    if (v === 'no2_umol_m2') return done(plan, `SELECT o.period, o.value AS no2_umol_m2 FROM observation o WHERE o.variable = 'no2_umol_m2' ORDER BY o.period`,
      { type: 'line', x: 'period', y: 'no2_umol_m2' }, 'NO2 over the Metro Manila box, monthly means. This dataset has one area only.');
    const scope = pcList.find(p => p.type === 'region' || p.type === 'province');
    const agg = pr.sum ? 'SUM(o.value)' : pr.avg ? 'AVG(o.value)' : 'MAX(o.value)';
    const val = pc ? pcExpr(agg, 'p.code') : agg;
    const parentCol = L === 'city' ? ', (SELECT name FROM place WHERE code = p.parent) AS province' : L === 'province' ? ', (SELECT name FROM place WHERE code = p.region) AS region' : '';
    const minPop = pc ? ` AND p.population_2020 >= ${L === 'city' ? 20000 : 0}` : '';
    const limit = rankWords || N ? ` LIMIT ${N || 10}` : '';
    const sql = `SELECT p.code, p.name AS place${parentCol}, ${val} AS ${v}${vcol} FROM observation o JOIN place p ON p.code = o.place WHERE o.variable = '${v}' AND p.type = '${L}'${pr.cond}${scopeCond('p', scope)}${minPop} GROUP BY p.code ORDER BY ${v}${vcol} ${asc ? 'ASC' : 'DESC'}${limit}`;
    const what = { city: 'cities and municipalities', province: 'provinces', region: 'regions' }[L];
    return done(plan, sql, { type: limit ? 'bar' : 'map', x: 'place', y: v + vcol, code: 'code', unit },
      `${name}${pc ? (per100k ? ' per 100,000 people' : ' per person') : ''}, ${pr.label}, ${what}${scope ? ' in ' + scope.name : ''}${limit ? `, ${asc ? 'bottom' : 'top'} ${N || 10}` : ''}${pc && L === 'city' ? '. Towns under 20,000 people are left out of per-person rankings' : ''}.`);
  }

  const DEPTWORDS = [[/\bjudiciary\b|\bcourts?\b/, '%judiciary%'], [/\bjustice\b/, '%(doj)%'], [/\bpublic works\b/, '%(dpwh)%'], [/\beducation\b/, '%(deped)%'],
    [/\bhealth\b/, '%(doh)%'], [/\bdefen[cs]e\b/, '%(dnd)%'], [/\bsocial welfare\b/, '%(dswd)%'], [/\bagriculture\b/, '%(da)%'], [/\binterior\b/, '%(dilg)%'],
    [/\btransportation\b/, '%(dotr)%'], [/\bcongress\b/, '%(congress)%'], [/\bstate universities\b|\bsucs?\b/, '%(sucs)%']];
  function deptPat(q) {
    const m = q.match(/\b(dpwh|deped|doh|dnd|dilg|dswd|da|dotr|denr|dict|ched|dost|dof|dbm|dole|doj|dti|dfa|neda|tesda|comelec|coa)\b/);
    if (m) return '%(' + m[1] + ')%';
    for (const [re, pat] of DEPTWORDS) if (re.test(q)) return pat;
    return null;
  }
  function deptCond(q) {
    const pat = deptPat(q);
    return pat ? ` AND lower(department) LIKE ${q1(pat)}` : '';
  }
  function deptLabel(q) {
    const pat = deptPat(q);
    return pat ? ' for ' + pat.replace(/[%()]/g, '').toUpperCase() : '';
  }

  function done(plan, sql, chart, explanation) {
    plan.sql = sql; plan.chart = chart; plan.explanation = explanation;
    return plan;
  }

  // ---------- guard: one read-only statement over known tables, with a row cap
  const FORBID = /\b(insert|update|delete|drop|create|alter|replace|attach|detach|pragma|vacuum|reindex|analyze|begin|commit|rollback|savepoint|release|load_extension|readfile|writefile|edit|fts3_tokenizer)\b/i;
  function guard(sql, tables, maxRows) {
    if (!sql || typeof sql !== 'string') return { ok: false, error: 'No SQL.' };
    let s = sql.replace(/--[^\n]*/g, ' ').replace(/\/\*[\s\S]*?\*\//g, ' ').trim().replace(/;\s*$/, '');
    const noStrings = s.replace(/'(?:[^']|'')*'/g, "''");
    if (noStrings.includes(';')) return { ok: false, error: 'Only one statement is allowed.' };
    if (!/^(select|with)\b/i.test(s)) return { ok: false, error: 'Only SELECT queries are allowed.' };
    if (FORBID.test(noStrings)) return { ok: false, error: 'The query uses a word that is not allowed: ' + noStrings.match(FORBID)[0] };
    const known = new Set(Object.keys(tables).map(t => t.toLowerCase()));
    const ctes = new Set([...noStrings.matchAll(/\b([a-z_][a-z0-9_]*)\s+as\s*\(/gi)].map(m => m[1].toLowerCase()));
    const refs = [...noStrings.matchAll(/\b(?:from|join)\s+([a-z_][a-z0-9_]*)/gi)].map(m => m[1].toLowerCase());
    const bad = refs.filter(r => !known.has(r) && !ctes.has(r) && r !== 'select');
    if (bad.length) return { ok: false, error: 'Unknown table: ' + [...new Set(bad)].join(', ') };
    if (/sqlite_/i.test(noStrings)) return { ok: false, error: 'System tables are not available.' };
    const cap = maxRows || 5000;
    const out = /\blimit\s+\d+\s*$/i.test(s) ? s : `SELECT * FROM (${s}) LIMIT ${cap}`;
    return { ok: true, sql: out, tables: [...new Set(refs.filter(r => known.has(r)))] };
  }

  // Which datasets an executed query touched: tables, plus variable ids named in it
  function provenance(sql, schema) {
    const ds = new Set();
    const low = sql.toLowerCase();
    for (const [t, list] of Object.entries(schema.table_datasets || {})) {
      if (new RegExp('\\b(from|join)\\s+' + t + '\\b').test(low)) {
        let l = list;
        // the budget table holds DBM's GAA rows and BetterGov's NEP rows; name only the one the query reads
        if (t === 'budget' && /budget_type\s*=\s*'gaa'/.test(low)) l = list.filter(d => d !== 'bettergov-budget');
        if (t === 'budget' && /budget_type\s*=\s*'nep'/.test(low)) l = list.filter(d => d !== 'dbm-gaa');
        l.forEach(d => ds.add(d));
      }
    }
    if (/\b(observation|v_obs)\b/.test(low)) {
      for (const v of schema.variables) if (low.includes("'" + v.id + "'")) ds.add(v.dataset);
      if (/'population'|\bplace\b/.test(low)) ds.add('census-2020');
    }
    return schema.datasets.filter(d => ds.has(d.id));
  }


  // Mix saved charts: wrap each saved query as a CTE and join them on what they share.
  // Place charts join on place code; time series stack as series; category charts join on the category.
  function partKind(part) {
    const ch = part.chart || {}, sql = part.sql || '';
    if (ch.x === 'period' || /^\s*select\s+o\.period\b/i.test(sql)) return 'period';
    if (ch.code === 'code' || /^\s*select\s+p\.code\b/i.test(sql)) return 'place';
    return 'category';
  }
  const sqlStr = t => "'" + String(t).replace(/'/g, "''") + "'";
  const pretty = c => String(c || '').replace(/_php$/, '').replace(/_mbps$/, ' Mbps').replace(/_/g, ' ');
  function mix(parts) {
    if (!parts || parts.length < 2) return { error: 'Pick at least two charts to mix.' };
    if (parts.length > 4) return { error: 'Mix up to four charts at a time.' };
    const kinds = parts.map(partKind);
    const title = 'Mix: ' + parts.map(p => p.title || p.q).join(' + ');
    const kindsPlace = kinds.every(k => k === 'place');
    // In a place mix the first chart sets the places; later charts lose their top-N cut so every place can match.
    const body = (p, i) => { let q = String(p.sql).trim().replace(/;\s*$/, ''); if (kindsPlace && i > 0) q = q.replace(/\s+limit\s+\d+\s*$/i, ''); return q; };
    const ctes = 'WITH ' + parts.map((p, i) => `m${i + 1} AS (${body(p, i)})`).join(', ');
    const names = new Set();
    const uniq = c => { let n = c, k = 2; while (names.has(n)) n = c + '_' + k++; names.add(n); return n; };
    if (kinds.every(k => k === 'place')) {
      names.add('code'); names.add('place');
      const cols = [];
      parts.forEach((p, i) => {
        const ch = p.chart || {};
        const vs = [ch.y].concat(ch.type === 'scatter' && ch.x && ch.x !== 'place' && !names.has(ch.x) ? [ch.x] : []).filter(Boolean);
        vs.forEach(v => cols.push([`m${i + 1}.${v}`, uniq(v)]));
      });
      const joins = parts.slice(1).map((p, i) => `LEFT JOIN m${i + 2} ON m${i + 2}.code = m1.code`).join(' ');
      const sql = `${ctes} SELECT m1.code, m1.place, ${cols.map(([e, n]) => `${e} AS ${n}`).join(', ')} FROM m1 ${joins} ORDER BY ${cols[0][1]} DESC`;
      return { question: title, planner: 'mix', sql, chart: { type: 'scatter', x: cols[1][1], y: cols[0][1], label: 'place' },
        explanation: `Joins the ${parts.length} charts on place code. The first chart sets the places (its top-N cut stays); the others add their values for those places.` };
    }
    if (kinds.every(k => k === 'period')) {
      const ys = parts.map(p => (p.chart || {}).y);
      const same = ys.every(y => y === ys[0]);
      const val = same ? ys[0] : 'index_first_period_100';
      const u = parts.map((p, i) => {
        const ch = p.chart || {};
        const ser = ch.series ? (same ? `m${i + 1}.${ch.series}` : `m${i + 1}.${ch.series} || ${sqlStr(' · ' + pretty(ch.y))}`) : sqlStr(pretty(ch.y));
        return `SELECT m${i + 1}.period AS period, ${ser} AS series, m${i + 1}.${ch.y} AS value FROM m${i + 1}`;
      }).join(' UNION ALL ');
      const sql = same
        ? `${ctes}, u AS (${u}) SELECT period, series, value AS ${val} FROM u ORDER BY period, series`
        : `${ctes}, u0 AS (${u}), u AS (SELECT substr(period, 1, 4) AS period, series, AVG(value) AS value FROM u0 GROUP BY 1, 2) SELECT period, series, ROUND(value * 100.0 / (SELECT u2.value FROM u u2 WHERE u2.series = u.series AND u2.value IS NOT NULL AND u2.value <> 0 ORDER BY u2.period LIMIT 1), 1) AS ${val} FROM u ORDER BY period, series`;
      return { question: title, planner: 'mix', sql, chart: { type: 'line', x: 'period', y: val, series: 'series' },
        explanation: same ? 'Puts the time series on one chart.' : 'Puts the time series on one chart by year (quarters and months are averaged). They measure different things, so each line is indexed to 100 at its first year.' };
    }
    if (kinds.every(k => k === 'category')) {
      const xs = parts.map(p => (p.chart || {}).x);
      if (!xs[0] || !xs.every(x => x === xs[0])) return { error: 'These charts are grouped by different things (' + [...new Set(xs)].join(', ') + '), so there is nothing to join them on.' };
      const x = xs[0]; names.add(x);
      const cols = parts.map((p, i) => [`m${i + 1}.${(p.chart || {}).y}`, uniq((p.chart || {}).y)]);
      const joins = parts.slice(1).map((p, i) => `LEFT JOIN m${i + 2} ON m${i + 2}.${x} = m1.${x}`).join(' ');
      const sql = `${ctes} SELECT m1.${x}, ${cols.map(([e, n]) => `${e} AS ${n}`).join(', ')} FROM m1 ${joins}`;
      return { question: title, planner: 'mix', sql, chart: { type: 'table' }, explanation: `Joins the charts on ${pretty(x)}.` };
    }
    const label = { place: 'places', period: 'time series', category: 'categories' };
    return { error: 'These charts can\'t be joined: they mix ' + [...new Set(kinds.map(k => label[k]))].join(' and ') + '. Mix places with places, or time series with time series. "Open as dashboard" shows them side by side.' };
  }

  function makeCtx(schema, places) {
    const byCode = {}, aliases = {};
    for (const p of places.places) byCode[p.c] = p;
    for (const [a, codes] of Object.entries(places.aliases)) aliases[a] = codes;
    const vars = {};
    for (const v of schema.variables) vars[v.id] = v;
    return { byCode, aliases, vars, schema };
  }

  const api = { plan, guard, provenance, makeCtx, norm, mix, partKind };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.PDC = api;
})(typeof self !== 'undefined' ? self : this);
