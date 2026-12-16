/* PH Data Commons front end: ask, explore, dashboards. No framework, no CDN. */
(function () {
  'use strict';
  const $ = (s, el) => (el || document).querySelector(s);
  const h = (tag, attrs, ...kids) => {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === 'class') el.className = v; else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else if (v !== null && v !== undefined && v !== false) el.setAttribute(k, v);
    }
    for (const k of kids.flat()) if (k !== null && k !== undefined && k !== false) el.append(k.nodeType ? k : String(k));
    return el;
  };
  const SVGNS = 'http://www.w3.org/2000/svg';
  const s = (tag, attrs, ...kids) => {
    const el = document.createElementNS(SVGNS, tag);
    for (const [k, v] of Object.entries(attrs || {})) if (v !== null && v !== undefined) el.setAttribute(k, v);
    for (const k of kids.flat()) if (k !== null && k !== undefined) el.append(k.nodeType ? k : document.createTextNode(String(k)));
    return el;
  };
  const BASE = document.body.dataset.base || '';
  const CFG = window.PDC_CONFIG || {};

  // ------------------------------------------------------------ formatting
  function fmt(v, col) {
    if (v === null || v === undefined) return '';
    if (typeof v !== 'number') return String(v);
    const c = (col || '').toLowerCase();
    const a = Math.abs(v);
    if (/php|cost|amount|revenue|expenses|assets|pay/.test(c)) {
      if (/per_person|per_100k|avg/.test(c)) return '₱' + v.toLocaleString('en-PH', { maximumFractionDigits: a < 100 ? 2 : 0 });
      if (a >= 1e12) return '₱' + (v / 1e12).toFixed(2) + 'T';
      if (a >= 1e9) return '₱' + (v / 1e9).toFixed(2) + 'B';
      if (a >= 1e6) return '₱' + (v / 1e6).toFixed(1) + 'M';
      return '₱' + v.toLocaleString('en-PH', { maximumFractionDigits: 0 });
    }
    if (/year|congress|number$|^code$/.test(c)) return String(v);
    if (Number.isInteger(v)) return v.toLocaleString('en-PH');
    return v.toLocaleString('en-PH', { maximumFractionDigits: a < 10 ? 2 : 1 });
  }
  const label = c => (c || '').replace(/_php$/, ' (PHP)').replace(/_mbps$/, ' (Mbps)').replace(/_umol_m2$/, ' (µmol/m²)')
    .replace(/_per_100k$/, ' per 100k').replace(/_per_person$/, ' per person').replace(/_/g, ' ').replace(/^./, x => x.toUpperCase());
  const esc = t => String(t).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  // ------------------------------------------------------------ data + engine
  let schemaP, placesP, townsP, worker, seq = 0;
  const pending = new Map();
  const getSchema = () => schemaP || (schemaP = fetch(BASE + 'app/schema.json').then(r => r.json()));
  const getPlaces = () => placesP || (placesP = fetch(BASE + 'app/places.json').then(r => r.json()));
  const getTowns = () => townsP || (townsP = fetch(BASE + 'app/towns.json').then(r => r.json()));
  function startWorker() {
    worker = new Worker(BASE + 'app/worker.js');
    worker.onmessage = e => { const p = pending.get(e.data.id); if (p) { pending.delete(e.data.id); clearTimeout(p.t); p.res(e.data); } };
  }
  // Server first: queries run on the read-only server database and only results come back.
  // The in-browser copy (19 MB download) is the offline mode: add #local to the address, or it starts by itself if the server is down.
  let engine = /[#&]local\b/.test(location.hash) || !CFG.QUERY_URL ? 'local' : 'server';
  const engineInfo = () => engine;
  async function queryServer(sql, timeoutMs) {
    const ac = new AbortController(), t = setTimeout(() => ac.abort(), timeoutMs || 20000);
    try {
      const r = await fetch(CFG.QUERY_URL, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sql }), signal: ac.signal });
      if (r.status >= 500 || r.status === 404) throw new Error('server ' + r.status);
      const j = await r.json();
      return j.ok ? { ok: true, columns: j.columns, rows: j.rows, ms: j.ms, engine: 'server' } : { ok: false, error: j.error, engine: 'server' };
    } finally { clearTimeout(t); }
  }
  let healthP;
  const serverReady = () => healthP || (healthP = fetch(CFG.QUERY_URL).then(r => r.json()).then(j => !!(j.ok && j.layer && j.layer.rows > 0)).catch(() => false));
  async function query(sql, timeoutMs) {
    if (engine === 'server' && !(await serverReady())) engine = 'local';
    if (engine === 'server') {
      try { return await queryServer(sql, timeoutMs); }
      catch (e) { console.warn('Server query failed, using the offline copy', e); engine = 'local'; }
    }
    return queryLocal(sql, timeoutMs);
  }
  function queryLocal(sql, timeoutMs) {
    if (!worker) startWorker();
    const id = ++seq;
    return new Promise(res => {
      const t = setTimeout(() => {
        pending.delete(id); worker.terminate(); worker = null;
        res({ ok: false, error: 'The query ran longer than ' + Math.round((timeoutMs || 20000) / 1000) + ' seconds and was stopped.' });
      }, timeoutMs || 20000);
      pending.set(id, { res, t });
      worker.postMessage({ id, sql });
    });
  }
  let ctxP;
  const getCtx = () => ctxP || (ctxP = Promise.all([getSchema(), getPlaces()]).then(([sc, pl]) => PDC.makeCtx(sc, pl)));

  // ------------------------------------------------------------ planners
  let aiOn = null;
  async function aiAvailable() {
    if (!CFG.ASK_URL) return false;
    if (aiOn !== null) return aiOn;
    try { const r = await fetch(CFG.ASK_URL, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{"question":""}' }); aiOn = r.status === 400; }
    catch (e) { aiOn = false; }
    return aiOn;
  }
  async function planWithGemini(question, prev) {
    const r = await fetch(CFG.ASK_URL, {
      method: 'POST', headers: { 'Content-Type': 'application/json', ...(CFG.ASK_KEY ? { apikey: CFG.ASK_KEY, Authorization: 'Bearer ' + CFG.ASK_KEY } : {}) },
      body: JSON.stringify({ question, previous: prev || null })
    });
    if (!r.ok) throw new Error('AI planner unavailable (' + r.status + ')');
    const j = await r.json();
    return { question, planner: j.model || 'gemini', sql: j.sql, chart: j.chart || { type: 'table' }, explanation: j.explanation || '' };
  }

  async function answer(question, opts) {
    const ctx = await getCtx();
    const sc = ctx.schema;
    let plan, steps = [];
    const useAI = !(opts && (opts.rulesOnly || opts.sql)) && await aiAvailable();
    if (opts && opts.sql) plan = { question, planner: opts.planner || 'saved', sql: opts.sql, chart: opts.chart || { type: 'table' }, explanation: opts.explanation || '', parts: opts.parts };
    else if (useAI) {
      try { plan = await planWithGemini(question); } catch (e) { steps.push('AI planner failed: ' + e.message + '. Used the rule-based planner.'); plan = PDC.plan(question, ctx); }
    } else plan = PDC.plan(question, ctx);
    if (plan.error) return { plan, error: plan.error, steps };
    for (let attempt = 0; attempt < 2; attempt++) {
      const g = PDC.guard(plan.sql, sc.tables, 5000);
      if (!g.ok) {
        steps.push('Check failed: ' + g.error);
        if (useAI && attempt === 0) { plan = await planWithGemini(question, { sql: plan.sql, error: g.error }); continue; }
        return { plan, error: 'The query did not pass the safety check: ' + g.error, steps };
      }
      steps.push('Passed the check: one read-only query on known tables, at most 5,000 rows.');
      const r = await query(g.sql);
      if (!r.ok) {
        steps.push('Query error: ' + r.error);
        if (useAI && attempt === 0) { plan = await planWithGemini(question, { sql: plan.sql, error: r.error }); continue; }
        return { plan, error: r.error, steps };
      }
      steps.push(`Ran in ${r.ms} ms ${r.engine === "server" ? "on the server database" : "on the offline copy in this browser"}, ${r.rows.length.toLocaleString()} rows.`);
      return { plan, result: r, steps, sources: PDC.provenance(plan.sql, sc), checks: sc.checks };
    }
  }

  // ------------------------------------------------------------ charts
  const W = 760;
  function colIndex(res, name, fallbackNumeric) {
    let i = res.columns.indexOf(name);
    if (i < 0 && fallbackNumeric) i = res.columns.findIndex((c, k) => res.rows.length && typeof res.rows[0][k] === 'number' && !/code|year|period|congress/.test(c));
    return i;
  }
  function blues(n) { const c = ['#e8eef6', '#c6d6ea', '#94b3d6', '#5d8bbd', '#2f62a0', '#0b3f7a', '#002a52']; return c.slice(0, n); }

  function barChart(res, ch) {
    const xi = colIndex(res, ch.x) >= 0 ? colIndex(res, ch.x) : res.columns.findIndex((c, k) => typeof res.rows[0][k] === 'string');
    const yi = colIndex(res, ch.y, true);
    if (xi < 0 || yi < 0) return null;
    const rows = res.rows.slice(0, 30);
    const max = Math.max(...rows.map(r => Math.abs(+r[yi] || 0))) || 1;
    const lw = 240, bh = 20, gap = 4, H = rows.length * (bh + gap) + 8;
    const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, class: 'chart', role: 'img' });
    rows.forEach((r, k) => {
      const y = 4 + k * (bh + gap), w = (W - lw - 110) * Math.abs(+r[yi] || 0) / max;
      const name = String(r[xi] ?? '').slice(0, 38);
      svg.append(s('text', { x: lw - 8, y: y + 14, 'text-anchor': 'end', class: 'lab' }, name),
        s('rect', { x: lw, y, width: Math.max(w, 1), height: bh, class: 'bar' }, s('title', {}, `${r[xi]}: ${fmt(r[yi], res.columns[yi])}`)),
        s('text', { x: lw + w + 6, y: y + 14, class: 'val' }, fmt(r[yi], res.columns[yi])));
    });
    return svg;
  }

  function lineChart(res, ch) {
    const xi = colIndex(res, ch.x), yi = colIndex(res, ch.y, true), si = ch.series ? res.columns.indexOf(ch.series) : -1;
    if (xi < 0 || yi < 0) return null;
    const xs = [...new Set(res.rows.map(r => String(r[xi])))].sort((a, b) => (isNaN(a) || isNaN(b)) ? a.localeCompare(b) : a - b);
    const series = new Map();
    for (const r of res.rows) { const k = si >= 0 ? String(r[si]) : label(res.columns[yi]); if (!series.has(k)) series.set(k, new Map()); series.get(k).set(String(r[xi]), +r[yi]); }
    const vals = res.rows.map(r => +r[yi]).filter(v => !isNaN(v));
    let lo = Math.min(0, ...vals), hi = Math.max(...vals) || 1;
    const H = 300, L = 70, R = 150, T = 14, B = 36;
    const X = i => L + (W - L - R) * (xs.length === 1 ? 0.5 : i / (xs.length - 1));
    const Y = v => T + (H - T - B) * (1 - (v - lo) / (hi - lo || 1));
    const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, class: 'chart', role: 'img' });
    for (let k = 0; k <= 4; k++) { const v = lo + (hi - lo) * k / 4; svg.append(s('line', { x1: L, x2: W - R, y1: Y(v), y2: Y(v), class: 'grid' }), s('text', { x: L - 6, y: Y(v) + 4, 'text-anchor': 'end', class: 'tick' }, fmt(v, res.columns[yi]))); }
    const step = Math.ceil(xs.length / 10);
    xs.forEach((x, i) => { if (i % step === 0 || i === xs.length - 1) svg.append(s('text', { x: X(i), y: H - 14, 'text-anchor': 'middle', class: 'tick' }, x)); });
    const pal = ['#003a70', '#c8102e', '#f2a900', '#0b8a6a', '#7a4fa3', '#0b5cad', '#8a5a00', '#5a6b7d'];
    const ends = [];
    [...series.entries()].slice(0, 8).forEach(([name, m], k) => {
      const pts = xs.map((x, i) => m.has(x) && !isNaN(m.get(x)) ? [X(i), Y(m.get(x))] : null);
      let d = '', pen = false;
      for (const p of pts) { if (!p) { pen = false; continue; } d += (pen ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1); pen = true; }
      svg.append(s('path', { d, class: 'ln', stroke: pal[k % pal.length] }));
      pts.forEach((p, i) => p && svg.append(s('circle', { cx: p[0], cy: p[1], r: xs.length > 40 ? 1.5 : 3, fill: pal[k % pal.length] }, s('title', {}, `${name}, ${xs[i]}: ${fmt(m.get(xs[i]), res.columns[yi])}`))));
      const last = [...pts].reverse().find(Boolean);
      if (last) ends.push([last[1], name, pal[k % pal.length]]);
    });
    ends.sort((a, b) => a[0] - b[0]);
    for (let i = 1; i < ends.length; i++) if (ends[i][0] - ends[i - 1][0] < 13) ends[i][0] = ends[i - 1][0] + 13;
    ends.forEach(([y, name, c]) => svg.append(s('text', { x: W - R + 6, y: y + 4, class: 'lab', fill: c }, name.slice(0, 22))));
    return svg;
  }

  function scatterChart(res, ch) {
    const xi = colIndex(res, ch.x), yi = colIndex(res, ch.y), li = res.columns.indexOf(ch.label || 'place');
    if (xi < 0 || yi < 0) return null;
    const rows = res.rows.filter(r => r[xi] != null && r[yi] != null);
    const xv = rows.map(r => +r[xi]), yv = rows.map(r => +r[yi]);
    const logY = Math.max(...yv) / (Math.min(...yv.filter(v => v > 0)) || 1) > 1000;
    const tY = v => logY ? Math.log10(Math.max(v, 1)) : v;
    const H = 360, L = 70, R = 20, T = 14, B = 40;
    const x0 = Math.min(...xv), x1 = Math.max(...xv), y0 = Math.min(...yv.map(tY)), y1 = Math.max(...yv.map(tY));
    const X = v => L + (W - L - R) * (v - x0) / (x1 - x0 || 1), Y = v => T + (H - T - B) * (1 - (tY(v) - y0) / (y1 - y0 || 1));
    const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, class: 'chart', role: 'img' });
    svg.append(s('text', { x: W / 2, y: H - 6, 'text-anchor': 'middle', class: 'tick' }, label(res.columns[xi])),
      s('text', { x: 12, y: T + 4, class: 'tick' }, label(res.columns[yi]) + (logY ? ' (log scale)' : '')));
    svg.append(s('line', { x1: L, x2: W - R, y1: H - B, y2: H - B, class: 'grid' }), s('line', { x1: L, x2: L, y1: T, y2: H - B, class: 'grid' }),
      s('text', { x: L, y: H - B + 14, class: 'tick' }, fmt(x0, res.columns[xi])), s('text', { x: W - R, y: H - B + 14, 'text-anchor': 'end', class: 'tick' }, fmt(x1, res.columns[xi])),
      s('text', { x: L - 6, y: H - B, 'text-anchor': 'end', class: 'tick' }, fmt(Math.min(...yv), res.columns[yi])), s('text', { x: L - 6, y: T + 18, 'text-anchor': 'end', class: 'tick' }, fmt(Math.max(...yv), res.columns[yi])));
    rows.forEach(r => svg.append(s('circle', { cx: X(+r[xi]), cy: Y(+r[yi]), r: 3, class: 'dot' }, s('title', {}, `${li >= 0 ? r[li] : ''}: ${fmt(r[xi], res.columns[xi])}, ${fmt(r[yi], res.columns[yi])}`))));
    return svg;
  }

  async function mapChart(res, ch) {
    const ci = res.columns.indexOf(ch.code || 'code'), yi = colIndex(res, ch.y, true);
    if (ci < 0 || yi < 0) return null;
    const towns = await getTowns();
    const val = new Map(res.rows.map(r => [r[ci], +r[yi]]));
    const keyLen = res.rows.length ? String(res.rows[0][ci]).length : 9;
    const look = c => val.get(keyLen >= 9 ? c : c.slice(0, keyLen));
    const vs = [...val.values()].filter(v => !isNaN(v)).sort((a, b) => a - b);
    const q = [...new Set([1, 2, 3, 4, 5, 6].map(k => vs[Math.floor(vs.length * k / 7)]))];
    const col = blues(7).slice(7 - q.length - 1);
    const fill = v => v == null || isNaN(v) ? '#eef0f3' : col[q.filter(t => v > t).length];
    const svg = s('svg', { viewBox: `0 0 ${towns.w} ${towns.h}`, class: 'map', role: 'img' });
    const nm = new Map(res.rows.map(r => [r[ci], r[res.columns.indexOf('place')]]));
    for (const t of towns.towns) {
      const k = keyLen >= 9 ? t.c : t.c.slice(0, keyLen);
      const v = look(t.c);
      svg.append(s('path', { d: t.d, fill: fill(v), class: 'town' }, s('title', {}, `${nm.get(k) || t.n}: ${v == null ? 'no data' : fmt(v, res.columns[yi])}`)));
    }
    const wrap = h('div', { class: 'mapwrap' }, svg);
    const leg = h('div', { class: 'legend' }, h('span', {}, label(res.columns[yi])));
    [vs[0], ...q].forEach((t, k) => leg.append(h('i', { style: `background:${col[k]}` }), h('span', {}, t == null ? '' : fmt(t, res.columns[yi]) + '+')));
    leg.append(h('i', { style: 'background:#eef0f3' }), h('span', {}, 'no data'));
    wrap.append(leg);
    return wrap;
  }

  function numberCard(res, ch) {
    const yi = colIndex(res, ch.y, true);
    if (yi < 0 || !res.rows.length) return null;
    const r = res.rows[0];
    return h('div', { class: 'bignum' }, h('b', {}, fmt(r[yi], res.columns[yi])), h('span', {}, label(res.columns[yi]) + (r[0] && typeof r[0] === 'string' ? ' · ' + r[0] : '')));
  }

  function table(res) {
    const t = h('table', { class: 'grid' });
    t.append(h('thead', {}, h('tr', {}, res.columns.map(c => h('th', {}, label(c))))));
    const tb = h('tbody');
    res.rows.slice(0, 200).forEach(r => tb.append(h('tr', {}, r.map((v, k) => h('td', { class: typeof v === 'number' ? 'n' : '' }, typeof v === 'string' && /^https:\/\//.test(v) ? h('a', { href: v, rel: 'noopener' }, 'source') : fmt(v, res.columns[k]))))));
    t.append(tb);
    const csv = [res.columns.join(','), ...res.rows.map(r => r.map(v => v == null ? '' : /[",\n]/.test(String(v)) ? '"' + String(v).replace(/"/g, '""') + '"' : v).join(','))].join('\n');
    const dl = h('a', { class: 'btn ghost', href: URL.createObjectURL(new Blob([csv], { type: 'text/csv' })), download: 'ph-data-commons-answer.csv' }, 'Download CSV');
    return h('div', { class: 'tablewrap' }, t, h('div', { class: 'tablefoot' }, `${res.rows.length.toLocaleString()} rows${res.rows.length > 200 ? ', first 200 shown' : ''}`, dl));
  }

  async function chartFor(res, ch) {
    if (!res.rows.length) return h('p', { class: 'empty' }, 'No rows matched.');
    const type = ch && ch.type;
    try {
      if (type === 'bar') return barChart(res, ch);
      if (type === 'line') return lineChart(res, ch);
      if (type === 'scatter') return scatterChart(res, ch);
      if (type === 'map') return await mapChart(res, ch);
      if (type === 'number') return numberCard(res, ch);
    } catch (e) { console.warn(e); }
    return null;
  }

  // ------------------------------------------------------------ answer card
  async function renderAnswer(out, a, opts) {
    out.innerHTML = '';
    const card = h('article', { class: 'answer' });
    card.append(h('header', {}, h('h2', {}, a.plan.question), h('p', { class: 'expl' }, a.plan.explanation || '')));
    if (a.error) {
      card.append(h('p', { class: 'err' }, a.error));
      out.append(card); return card;
    }
    const viz = await chartFor(a.result, a.plan.chart);
    const main = h('div', { class: 'ans-main' });
    if (viz) main.append(viz);
    main.append(table(a.result));
    const side = h('aside', { class: 'ans-side' });
    side.append(h('h3', {}, 'How this was answered'),
      h('p', { class: 'meta' }, 'Planner: ' + (a.plan.planner === 'rules' ? 'rule-based (no AI)' : a.plan.planner)),
      h('ol', { class: 'steps' }, a.steps.map(x => h('li', {}, x))),
      h('details', { open: true }, h('summary', {}, 'SQL'), h('pre', { class: 'sql' }, a.plan.sql)));
    side.append(h('h3', {}, 'Sources'));
    const ul = h('ul', { class: 'srcs' });
    for (const d of a.sources) {
      ul.append(h('li', {},
        h('b', {}, d.title), h('br'),
        'Publisher: ' + d.publisher, d.intermediary ? h('span', {}, h('br'), 'Via: ' + d.intermediary) : '',
        d.original ? h('span', { class: 'orig' }, h('br'), h('a', { href: d.original.url }, 'Original documents'), ': ' + d.original.text) : '', h('br'),
        'Licence: ' + d.licence, d.source_commit ? ' · commit ' + d.source_commit : '', ' ',
        h('span', { class: 'st st-' + d.stage }, d.stage[0].toUpperCase() + d.stage.slice(1)),
        d.catalog_page ? h('span', {}, ' ', h('a', { href: BASE + d.catalog_page }, 'dataset page')) : d.source_url ? h('span', {}, ' ', h('a', { href: d.source_url }, 'source')) : ''));
    }
    side.append(ul);
    const ok = a.checks.filter(c => c.ok).length;
    side.append(h('p', { class: 'meta' }, `Query-layer checks on this build: ${ok} of ${a.checks.length} pass. Every dataset is at the sandbox stage.`));
    if (!(opts && opts.noPin)) {
      side.append(h('div', { class: 'acts' },
        h('button', { class: 'btn', onclick: e => { saveToGallery(a); e.target.textContent = 'Saved to gallery'; } }, 'Save to gallery'),
        h('button', { class: 'btn ghost', onclick: e => { pin(a); e.target.textContent = 'Pinned to dashboard'; } }, 'Pin to dashboard'),
        h('a', { class: 'btn ghost', href: a.plan.planner === 'mix' ? BASE + 'gallery.html#mix=' + b64(a.plan.parts || []) : BASE + 'index.html#q=' + encodeURIComponent(a.plan.question) }, 'Link to this answer')));
    }
    card.append(h('div', { class: 'ans-body' }, main, side));
    out.append(card);
    return card;
  }

  // ------------------------------------------------------------ dashboards
  const DKEY = 'pdc.dashboard.v1';
  const loadDash = () => { try { return JSON.parse(localStorage.getItem(DKEY)) || []; } catch (e) { return []; } };
  const saveDash = d => localStorage.setItem(DKEY, JSON.stringify(d));
  function pin(a) { const d = loadDash(); d.push({ q: a.plan.question, sql: a.plan.sql, chart: a.plan.chart, explanation: a.plan.explanation, planner: a.plan.planner, parts: a.plan.parts }); saveDash(d); }
  const GKEY = 'pdc.gallery.v1';
  const loadGal = () => { try { return JSON.parse(localStorage.getItem(GKEY)) || []; } catch (e) { return []; } };
  const saveGal = d => localStorage.setItem(GKEY, JSON.stringify(d));
  const itemOf = p => ({ title: p.question, q: p.question, sql: p.sql, chart: p.chart, explanation: p.explanation, planner: p.planner, parts: p.parts });
  function saveToGallery(a) { const g = loadGal(); g.unshift(Object.assign(itemOf(a.plan), { id: 'u' + Date.now().toString(36), saved: new Date().toISOString().slice(0, 10) })); saveGal(g); }
  const b64 = o => btoa(unescape(encodeURIComponent(JSON.stringify(o)))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  const unb64 = t => JSON.parse(decodeURIComponent(escape(atob(t.replace(/-/g, '+').replace(/_/g, '/')))));

  // ------------------------------------------------------------ pages
  const EXAMPLES = [
    'Top 10 cities by flood-control contract cost per person',
    'Fixed broadband download speed by province',
    'Internet speed in Makati vs Davao over time',
    'LGU revenue of Quezon City over time',
    'COA audit opinions on LGUs in 2024',
    'National budget 2025 by department',
    'Bills about flood control by Congress',
    'Women among elected local officials by province',
    'Winning margin for mayor in Makati vs Taguig over time',
    'Startups per 100k people, top 15 cities',
    'Flood-control cost vs fixed download speed by province',
    'NO2 over Metro Manila by month',
    'Largest flood-control contractors in 2023',
    'Total pay of officials by agency in 2024'
  ];

  async function pageAsk() {
    const form = $('#askform'), inp = $('#q'), out = $('#answer');
    const chips = $('#examples');
    EXAMPLES.forEach(x => chips.append(h('button', { type: 'button', class: 'chip', onclick: () => { inp.value = x; go(); } }, x)));
    $('#plannerNote').textContent = 'Checking the AI planner…';
    aiAvailable().then(on => { $('#plannerNote').textContent = on ? 'Questions go to Gemini 2.5 Flash, which writes the SQL; the site checks it before it runs. The rule-based planner takes over if Gemini fails.' :
      'Answers come from a rule-based planner while the Gemini planner is off. It handles questions like the examples.'; });
    async function go() {
      const q = inp.value.trim(); if (!q) return;
      const cm = q.match(/^(?:classify|psic (?:code|class) (?:for|of))\s*:?\s*(.+)$/i);
      if (cm && !/\b\d{4,5}\b/.test(q)) { location.href = BASE + 'classify.html#t=' + encodeURIComponent(cm[1]); return; }
      last = q; history.replaceState(null, '', '#q=' + encodeURIComponent(q));
      out.innerHTML = engine === 'server' ? '<p class="loading">Running the query…</p>' : '<p class="loading">Loading the offline copy of the data (about 19 MB, once) and running the query…</p>';
      const a = await answer(q);
      await renderAnswer(out, a);
    }
    form.addEventListener('submit', e => { e.preventDefault(); go(); });
    let last = null;
    const fromHash = () => { const m = location.hash.match(/#q=(.+)/); if (m && decodeURIComponent(m[1]) !== last) { last = decodeURIComponent(m[1]); inp.value = last; go(); } };
    window.addEventListener('hashchange', fromHash);
    fromHash();
    getCtx();
  }

  async function pageDashboard() {
    const out = $('#dash'), m = location.hash.match(/#d=(.+)/);
    let items = m ? unb64(m[1]) : loadDash();
    const shared = !!m;
    $('#dashnote').textContent = shared ? 'A shared dashboard. Save it to keep a copy in this browser.' : (items.length ? 'Saved in this browser. Share it with the link below.' : 'Nothing pinned yet. Ask a question and press "Pin to dashboard".');
    const bar = $('#dashbar');
    if (items.length) {
      const link = location.origin + location.pathname + '#d=' + b64(items);
      bar.append(h('input', { class: 'sharelink', value: shared ? location.href : link, readonly: true, onclick: e => e.target.select() }),
        h('button', { class: 'btn', onclick: e => { navigator.clipboard && navigator.clipboard.writeText(shared ? location.href : link); e.target.textContent = 'Copied'; } }, 'Copy share link'));
      if (shared) bar.append(h('button', { class: 'btn ghost', onclick: () => { saveDash(items); location.hash = ''; location.reload(); } }, 'Save to this browser'));
    }
    for (const [i, it] of items.entries()) {
      const slot = h('section', { class: 'dashitem' });
      out.append(slot);
      const a = await answer(it.q, { sql: it.sql, chart: it.chart, explanation: it.explanation, planner: it.planner, parts: it.parts });
      const card = await renderAnswer(slot, a, { noPin: true });
      if (!shared) card.querySelector('header').append(h('button', { class: 'btn ghost small', onclick: () => { const d = loadDash(); d.splice(i, 1); saveDash(d); location.reload(); } }, 'Remove'));
    }
  }

  async function pagePlace() {
    window.addEventListener('hashchange', () => location.reload());
    const code = (location.hash.match(/#([A-Z0-9]+)/) || [])[1] || 'PH';
    const ctx = await getCtx();
    const out = $('#place');
    const p = await query(`SELECT p.code, p.name, p.type, p.population_2020, pa.code, pa.name, (SELECT name FROM place WHERE code=p.region) FROM place p LEFT JOIN place pa ON pa.code=p.parent WHERE p.code='${code.replace(/'/g, '')}'`);
    if (!p.ok || !p.rows.length) { out.textContent = 'Place not found.'; return; }
    const [c, name, type, pop, parentCode, parentName, regionName] = p.rows[0];
    document.title = name + ' · PH Data Commons';
    const crumbs = h('nav', { class: 'crumb' });
    const anc = await query(`WITH RECURSIVE up(code,name,parent,d) AS (SELECT code,name,parent,0 FROM place WHERE code='${c}' UNION ALL SELECT p.code,p.name,p.parent,d+1 FROM place p JOIN up ON p.code=up.parent) SELECT code,name FROM up WHERE d>0 ORDER BY d DESC`);
    anc.rows.forEach(([ac, an]) => crumbs.append(h('a', { href: '#' + ac }, an), ' › '));
    out.append(crumbs, h('h1', {}, name), h('p', { class: 'meta' }, `${type === 'city' ? 'City or municipality' : type[0].toUpperCase() + type.slice(1)} · PSGC ${c.slice(2)} · population ${pop ? pop.toLocaleString() : 'n/a'} (2020)`));
    const obs = await query(`SELECT o.variable, o.period, o.value FROM observation o WHERE o.place='${c}' ORDER BY o.variable, o.period`);
    const by = new Map();
    obs.rows.forEach(([v, per, val]) => { if (!by.has(v)) by.set(v, []); by.get(v).push([per, val]); });
    const grid = h('div', { class: 'tiles' });
    for (const v of ctx.schema.variables) {
      const ser = by.get(v.id); if (!ser) continue;
      const last = ser[ser.length - 1];
      const tile = h('div', { class: 'tile' }, h('span', { class: 'tname' }, v.name), h('b', {}, fmt(last[1], v.unit === 'PHP' ? 'php' : v.id)), h('span', { class: 'tper' }, last[0] + (v.unit && v.unit !== 'PHP' ? ' · ' + v.unit : '')));
      if (ser.length > 1) {
        const vals = ser.map(x => x[1]), lo = Math.min(...vals), hi = Math.max(...vals);
        const pts = vals.map((y, i) => `${(i / (vals.length - 1) * 200).toFixed(1)},${(36 - (y - lo) / (hi - lo || 1) * 32).toFixed(1)}`).join(' ');
        tile.append(s('svg', { viewBox: '0 0 200 40', class: 'spark' }, s('polyline', { points: pts }), s('title', {}, `${ser[0][0]} to ${last[0]}`)));
        tile.append(h('a', { class: 'tlink', href: BASE + `index.html#q=${encodeURIComponent(v.name + ' in ' + name + ' over time')}` }, 'Ask about this'));
      }
      grid.append(tile);
    }
    out.append(grid);
    if (type !== 'barangay') {
      const kids = await query(`SELECT code, name, type, population_2020 FROM place WHERE parent='${c}' ORDER BY population_2020 DESC`);
      if (kids.rows.length) {
        const ul = h('ul', { class: 'kids' });
        kids.rows.forEach(([kc, kn, kt, kp]) => ul.append(h('li', {}, kt === 'barangay' ? kn : h('a', { href: '#' + kc }, kn), h('span', {}, kp ? kp.toLocaleString() : ''))));
        out.append(h('h2', {}, `Places in ${name} (${kids.rows.length})`), ul);
      }
    }
    if (type === 'city' || type === 'province') {
      out.append(h('p', { class: 'meta' }, h('a', { href: BASE + 'api/p/' + c + '.json' }, 'This place as JSON')));
    }
  }

  async function pagePlaces() {
    const pl = await getPlaces();
    const inp = $('#pq'), list = $('#plist');
    const items = pl.places.filter(p => p.t !== 'barangay' && p.t !== 'district');
    function show() {
      const q = PDC.norm(inp.value);
      list.innerHTML = '';
      items.filter(p => !q || PDC.norm(p.n).includes(q)).slice(0, 300).forEach(p => list.append(h('li', {}, h('a', { href: 'place.html#' + p.c }, p.n), h('span', {}, ({ region: 'Region', province: 'Province', city: 'City/municipality', country: 'Country' })[p.t] + (p.pn ? ' · ' + p.pn : '')), h('span', { class: 'n' }, p.pop ? p.pop.toLocaleString() : ''))));
    }
    inp.addEventListener('input', show); show();
  }

  async function pageMap() {
    const ctx = await getCtx();
    const sel = $('#mvar'), lvl = $('#mlvl'), per = $('#mper'), out = $('#mapout');
    ctx.schema.variables.filter(v => v.id !== 'no2_umol_m2').forEach(v => sel.append(h('option', { value: v.id }, v.name)));
    const params = new URLSearchParams(location.hash.slice(1));
    if (params.get('v')) sel.value = params.get('v');
    if (params.get('l')) lvl.value = params.get('l');
    async function periods() {
      const r = await query(`SELECT DISTINCT period FROM observation WHERE variable='${sel.value}' ORDER BY period DESC`);
      per.innerHTML = '';
      if (/^flood_/.test(sel.value)) per.append(h('option', { value: 'all' }, 'All years (sum)'));
      per.append(h('option', { value: '' }, 'Latest'));
      r.rows.forEach(([p]) => per.append(h('option', { value: p }, p)));
      if (params.get('p')) { per.value = params.get('p'); params.delete('p'); }
    }
    async function draw() {
      const v = sel.value, L = lvl.value, p = per.value;
      location.hash = `v=${v}&l=${L}${p ? '&p=' + p : ''}`;
      const pc = p === 'all' ? '1=1' : p ? `o.period='${p}'` : `o.period=(SELECT MAX(period) FROM observation WHERE variable='${v}')`;
      const sql = `SELECT p.code, p.name AS place, ${p === 'all' ? 'SUM' : 'MAX'}(o.value) AS ${v} FROM observation o JOIN place p ON p.code=o.place WHERE o.variable='${v}' AND p.type='${L}' AND ${pc} GROUP BY p.code ORDER BY ${v} DESC`;
      const a = await answer(`Map of ${ctx.vars[v].name} by ${L}${p === 'all' ? ', all years' : p ? ', ' + p : ''}`, { sql, chart: { type: 'map', code: 'code', y: v }, explanation: ctx.vars[v].description + '.', planner: 'map explorer' });
      await renderAnswer(out, a);
    }
    sel.addEventListener('change', async () => { await periods(); draw(); });
    lvl.addEventListener('change', draw); per.addEventListener('change', draw);
    await periods(); draw();
  }

  async function pageTimeline() {
    const ctx = await getCtx(), pl = await getPlaces();
    const sel = $('#tvar'), inp = $('#tplaces'), out = $('#tout'), dl = $('#tplist');
    ctx.schema.variables.forEach(v => sel.append(h('option', { value: v.id }, v.name)));
    pl.places.filter(p => p.t !== 'barangay' && p.t !== 'district').forEach(p => dl.append(h('option', { value: p.n + (p.pn ? ' — ' + p.pn : '') + ' [' + p.c + ']' })));
    const params = new URLSearchParams(location.hash.slice(1));
    sel.value = params.get('v') || 'fixed_download_mbps';
    let chosen = (params.get('p') || 'PH1380300,PH1130700,PH0730600').split(',').filter(Boolean);
    const chipsEl = $('#tchips');
    function chips() {
      chipsEl.innerHTML = '';
      chosen.forEach(c => chipsEl.append(h('span', { class: 'chip on' }, (ctx.byCode[c] || {}).n || c, h('button', { onclick: () => { chosen = chosen.filter(x => x !== c); chips(); draw(); } }, '×'))));
    }
    inp.addEventListener('change', () => { const m = inp.value.match(/\[([A-Z0-9]+)\]$/); if (m && !chosen.includes(m[1])) { chosen.push(m[1]); chips(); draw(); } inp.value = ''; });
    sel.addEventListener('change', draw);
    async function draw() {
      const v = sel.value;
      location.hash = `v=${v}&p=${chosen.join(',')}`;
      if (!chosen.length) { out.innerHTML = ''; return; }
      const sql = `SELECT o.period, p.name AS place, o.value AS ${v} FROM observation o JOIN place p ON p.code=o.place WHERE o.variable='${v}' AND o.place IN (${chosen.map(c => "'" + c + "'").join(',')}) ORDER BY o.period`;
      const a = await answer(`${ctx.vars[v].name}: ${chosen.map(c => (ctx.byCode[c] || {}).n || c).join(', ')}`, { sql, chart: { type: 'line', x: 'period', y: v, series: 'place' }, explanation: ctx.vars[v].description + '.', planner: 'timeline explorer' });
      await renderAnswer(out, a);
    }
    chips(); draw();
  }

  async function pageData() {
    const sc = await getSchema();
    const tb = $('#vars');
    sc.variables.forEach(v => { const d = sc.datasets.find(x => x.id === v.dataset) || {}; tb.append(h('tr', {}, h('td', {}, h('code', {}, v.id)), h('td', {}, v.name), h('td', {}, v.unit), h('td', {}, v.periods), h('td', {}, d.publisher + (d.intermediary ? ' via ' + d.intermediary : '')))); });
    const tt = $('#tables');
    Object.entries(sc.tables).forEach(([t, x]) => tt.append(h('tr', {}, h('td', {}, h('code', {}, t)), h('td', {}, x.kind), h('td', { class: 'n' }, x.rows.toLocaleString()), h('td', {}, x.columns.join(', ')))));
    const ds = $('#dsets');
    sc.datasets.forEach(d => ds.append(h('tr', {}, h('td', {}, d.catalog_page ? h('a', { href: BASE + d.catalog_page }, d.title) : d.title), h('td', {}, d.publisher), h('td', {}, d.intermediary || ''), h('td', {}, d.licence), h('td', {}, d.source_commit || ''), h('td', {}, h('span', { class: 'st st-' + d.stage }, d.stage)))));
    const ck = $('#checks');
    sc.checks.forEach(c => ck.append(h('li', { class: c.ok ? 'ok' : 'bad' }, (c.ok ? 'Pass: ' : 'Fail: ') + c.check + ' (' + c.detail + ')')));
  }


  // ------------------------------------------------------------ gallery
  const SEEDS = [
    ['Broadband', 'Fixed broadband download speed by province'],
    ['Broadband', 'Mobile download speed by province'],
    ['Broadband', 'Internet speed in Makati vs Davao over time'],
    ['Broadband', 'Internet speed in Cebu City over time'],
    ['People', 'Population by province'],
    ['Flood control', 'Flood-control contract cost by province'],
    ['Flood control', 'Top 10 cities by flood-control contract cost per person'],
    ['Flood control', 'Largest flood-control contractors in 2023'],
    ['LGU finance', 'LGU revenue by province'],
    ['LGU finance', 'LGU revenue of Quezon City over time'],
    ['LGU finance', 'LGU revenue of Davao City over time'],
    ['Audits', 'COA audit opinions on LGUs in 2024'],
    ['Audits', 'COA audit opinions on LGUs in 2023'],
    ['Startups', 'Startups per 100k people, top 15 cities'],
    ['Startups', 'Startups by province'],
    ['Air', 'NO2 over Metro Manila by month'],
    ['Schools', 'Schools by city'],
    ['Budget', 'National budget 2025 by department'],
    ['Congress', 'Bills about flood control by Congress'],
    ['Elections', 'Women among elected local officials by province'],
    ['Elections', 'Local seats held by a shared surname by province'],
    ['Elections', 'Winning margin for mayor in Makati vs Taguig over time'],
    ['Air', 'PM2.5 by city, CAMS model'],
    ['Air', 'UV index in Makati vs Cebu City over time']
  ];
  const KIND = { place: 'Places', period: 'Time series', category: 'Categories' };

  async function pageGallery() {
    const ctx = await getCtx();
    const sel = new Map();
    const bar = $('#galbar'), out = $('#mixout'), mine = $('#galmine'), seeds = $('#galseeds');
    const count = h('span', { class: 'meta' }, 'Pick two to four charts.');
    const mixBtn = h('button', { class: 'btn', disabled: true, onclick: () => doMix([...sel.values()]) }, 'Mix into one chart');
    const dashBtn = h('button', { class: 'btn ghost', disabled: true, onclick: () => {
      const items = [...sel.values()].map(it => ({ q: it.title, sql: it.sql, chart: it.chart, explanation: it.explanation, planner: it.planner, parts: it.parts }));
      location.href = BASE + 'dashboard.html#d=' + b64(items);
    } }, 'Open as dashboard');
    const clearBtn = h('button', { class: 'btn ghost', onclick: () => { sel.clear(); document.querySelectorAll('.gcard input').forEach(x => { x.checked = false; x.closest('.gcard').classList.remove('on'); }); upd(); } }, 'Clear');
    bar.append(count, mixBtn, dashBtn, clearBtn);
    function upd() {
      const n = sel.size, kinds = new Set([...sel.values()].map(PDC.partKind));
      count.textContent = n ? `${n} picked` + (kinds.size > 1 ? ' (different kinds: dashboard only)' : '') : 'Pick two to four charts.';
      mixBtn.disabled = n < 2 || n > 4; dashBtn.disabled = n < 1;
    }
    async function doMix(parts) {
      const m = PDC.mix(parts.map(p => ({ title: p.title, q: p.q, sql: p.sql, chart: p.chart })));
      out.innerHTML = '';
      if (m.error) { out.append(h('p', { class: 'err' }, m.error)); out.scrollIntoView({ behavior: 'smooth' }); return; }
      history.replaceState(null, '', '#mix=' + b64(parts.map(p => ({ title: p.title, q: p.q, sql: p.sql, chart: p.chart }))));
      out.append(h('p', { class: 'loading' }, 'Running the mix…'));
      const a = await answer(m.question, { sql: m.sql, chart: m.chart, explanation: m.explanation, planner: 'mix', parts: parts.map(p => ({ title: p.title, q: p.q, sql: p.sql, chart: p.chart })) });
      await renderAnswer(out, a);
      out.scrollIntoView({ behavior: 'smooth' });
    }
    function card(it, removable) {
      const kind = PDC.partKind(it);
      const cb = h('input', { type: 'checkbox', 'aria-label': 'Pick ' + it.title });
      const thumb = h('div', { class: 'gthumb' }, h('span', { class: 'meta' }, 'Loading…'));
      const el = h('article', { class: 'gcard' },
        h('label', { class: 'gpick' }, cb, h('span', {}, it.tag ? it.tag + ' · ' : '', KIND[kind] || kind, it.planner === 'mix' ? ' · mix' : '')),
        h('h3', {}, it.title), thumb,
        h('div', { class: 'acts' },
          h('a', { class: 'btn ghost small', href: it.planner === 'mix' && it.parts ? BASE + 'gallery.html#mix=' + b64(it.parts) : BASE + 'index.html#q=' + encodeURIComponent(it.q) }, 'Open'),
          removable ? h('button', { class: 'btn ghost small', onclick: () => { saveGal(loadGal().filter(x => x.id !== it.id)); el.remove(); sel.delete(it.id); upd(); } }, 'Remove') : null));
      cb.addEventListener('change', () => { if (cb.checked) sel.set(it.id, it); else sel.delete(it.id); el.classList.toggle('on', cb.checked); upd(); });
      return [el, thumb];
    }
    const jobs = [];
    const g = loadGal();
    if (!g.length) mine.append(h('p', { class: 'meta' }, 'Nothing saved yet. Press "Save to gallery" under any answer, or save a mix below.'));
    for (const it of g) { const [el, th] = card(it, true); mine.append(el); jobs.push([it, th]); }
    for (const [i, [tag, q]] of SEEDS.entries()) {
      const p = PDC.plan(q, ctx);
      if (p.error) continue;
      const it = { id: 's' + i, tag, title: q, q, sql: p.sql, chart: p.chart, explanation: p.explanation, planner: p.planner };
      const [el, th] = card(it, false); seeds.append(el); jobs.push([it, th]);
    }
    const m = location.hash.match(/#mix=(.+)/);
    if (m) { try { await doMix(unb64(m[1])); } catch (e) { out.append(h('p', { class: 'err' }, 'This mix link could not be read.')); } }
    for (const [it, th] of jobs) {
      const gq = PDC.guard(it.sql, ctx.schema.tables, 5000);
      const r = gq.ok ? await query(gq.sql) : { ok: false, error: gq.error };
      th.innerHTML = '';
      if (!r.ok) { th.append(h('p', { class: 'err' }, r.error)); continue; }
      const ch = it.chart && it.chart.type === 'map' ? Object.assign({}, it.chart, { type: 'bar' }) : it.chart;
      const v = await chartFor(r.rows.length > 12 && ch && ch.type === 'bar' ? { columns: r.columns, rows: r.rows.slice(0, 12) } : r, ch);
      th.append(v || h('p', { class: 'meta' }, `${r.rows.length.toLocaleString()} rows: ${r.columns.slice(0, 4).map(label).join(', ')}`));
    }
  }

  // ------------------------------------------------------------ PSIC classify
  async function pageClassify() {
    const inp = $('#ct'), out = $('#cout'), chips = $('#cex');
    out.append(h('p', { class: 'loading' }, 'Loading PSIC 2019…'));
    const rows = await fetch(BASE + 'app/psic.json').then(r => r.json());
    const ix = PSIC.build(rows);
    out.innerHTML = '';
    ['Mobile wallet and electronic payments app', 'Coffee shop chain serving espresso drinks', 'Voice call center providing customer support',
     'Courier and parcel delivery company', 'Private university offering college degrees', 'Bakery making pandesal'].forEach(x =>
      chips.append(h('button', { type: 'button', class: 'chip', onclick: () => { inp.value = x; go(); } }, x)));
    function go() {
      const t = inp.value.trim(); if (!t) return;
      history.replaceState(null, '', '#t=' + encodeURIComponent(t));
      const s = PSIC.suggest(ix, t, 5);
      out.innerHTML = '';
      if (!s.length) { out.append(h('p', { class: 'err' }, 'No PSIC class matched these words. Describe what the business does, for example "sells medicines in a pharmacy".')); return; }
      out.append(h('p', { class: 'note' }, s[0].why + ' This is a suggestion to check against PSA\'s wording, never an official code.'));
      s.forEach((x, i) => out.append(h('article', { class: 'pcard' + (i ? '' : ' top') },
        h('h3', {}, h('code', {}, x.class), ' ', x.title, i ? null : h('span', { class: 'st st-' + x.confidence }, x.confidence)),
        x.subclass ? h('p', { class: 'meta' }, 'Closest subclass: ', h('code', {}, x.subclass), ' ', x.subclass_title) : null,
        h('p', { class: 'meta' }, x.path.map(p => p.code + ' ' + p.title).join(' › ')),
        x.exclusions ? h('details', {}, h('summary', {}, 'Excludes'), h('p', { class: 'meta' }, x.exclusions)) : null,
        h('p', { class: 'meta' }, 'Score ', String(x.score), ' · ', h('a', { href: BASE + 'index.html#q=' + encodeURIComponent('PSIC ' + x.class) }, 'Full PSIC entry'), ' · ',
          h('a', { href: BASE + 'index.html#q=' + encodeURIComponent('Firms in PSIC ' + x.class) }, 'Firms with this suggested class')))));
    }
    $('#cform').addEventListener('submit', e => { e.preventDefault(); go(); });
    const m = location.hash.match(/#t=(.+)/); if (m) { inp.value = decodeURIComponent(m[1]); go(); }
  }

  async function pageHome() {
    await pageAsk();
  }

  const pages = { home: pageHome, classify: pageClassify, gallery: pageGallery, dashboard: pageDashboard, place: pagePlace, places: pagePlaces, map: pageMap, timeline: pageTimeline, data: pageData };
  const pg = document.body.dataset.page;
  if (pages[pg]) pages[pg]().catch(e => { console.error(e); const m = document.querySelector('main'); m && m.append(h('p', { class: 'err' }, 'Error: ' + e.message)); });
  window.PDCAPP = { answer, query, engine: engineInfo };
})();
