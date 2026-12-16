"""Explore-first layer for the standalone site: home map, dataset charts, place pages, story pages, JSON API.

Reads only the published files in DATA and the sandbox stats; writes HTML and JSON into SITE.
"""
import csv, gzip, json, re, unicodedata, collections, html
from pathlib import Path

e = html.escape


def _rows(p):
    p = Path(p)
    if not p.exists():
        return []
    op = gzip.open if p.suffix == '.gz' else open
    with op(p, 'rt', encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def n(x, d=0):
    return f'{x:,.{d}f}' if isinstance(x, (int, float)) else '—'


def peso(x):
    if x is None:
        return '—'
    return f'₱{x / 1e9:,.2f} B' if x >= 1e9 else f'₱{x / 1e6:,.1f} M' if x >= 1e6 else f'₱{x:,.0f}'


def bars(items, fmt=n, title='', link=None, note=''):
    """items: list of (label, value, href or None). Returns an HTML bar chart."""
    items = [i for i in items if i[1] is not None]
    if not items:
        return ''
    mx = max(v for _, v, _ in items) or 1
    rows = ''.join(f'<tr><td>{(f"<a href={chr(34)}{e(h)}{chr(34)}>{e(str(l))}</a>" if h else e(str(l)))}</td><td class="num">{fmt(v)}</td>'
                   f'<td class="bar"><span style="width:{100 * v / mx:.1f}%"></span></td></tr>' for l, v, h in items)
    return (f'<section class="panel chart"><h2>{e(title)}</h2><table class="plain bars"><tbody>{rows}</tbody></table>'
            + (f'<p class="note">{e(note)}</p>' if note else '') + '</section>')


def norm(t):
    t = unicodedata.normalize('NFKD', str(t)).encode('ascii', 'ignore').decode().upper()
    return re.sub(r'[^A-Z]', '', re.sub(r'\b(CITY|OF)\b', '', t))


class Places:
    def __init__(self, DATA, SANDBOX):
        DATA = Path(DATA)
        self.census = _rows(DATA / 'census_2020_barangay_population.csv')
        T = {}
        for r in self.census:
            c = r['pcode_2020'][:9]
            t = T.setdefault(c, {'code': c, 'name': r['city_municipality'], 'province': r['province'], 'region': r['region'], 'population_2020': 0, 'barangays': []})
            t['population_2020'] += int(r['population_2020'])
            t['barangays'].append({'code': r['pcode_2020'], 'name': r['barangay'], 'population_2020': int(r['population_2020']), 'urban_rural': r['urban_rural']})
        for c, t in T.items():
            if c.startswith('PH13806'):
                t['name'] = f'{t["name"]} ({c})'
        self.T = T
        cw = collections.Counter(r['pcode_2023'][:9] for r in _rows(DATA / 'barangay_crosswalk_2020_2023.csv'))
        for c, t in T.items():
            t['barangays_2023'] = cw.get(c, 0)
        # schools (NCR, by city name)
        byname = {norm(t['name']): c for c, t in T.items() if 'NCR' in t['region'] and not c.startswith('PH13806')}
        self.schools = collections.defaultdict(list)
        for r in _rows(DATA / 'ncr_school_directory.csv'):
            c = byname.get(norm(r['city']))
            if c:
                self.schools[c].append(r)
        self.flood = collections.defaultdict(list)
        for r in _rows(DATA / 'dpwh_flood_projects.csv'):
            if r.get('psgc_city_municipality'):
                self.flood[r['psgc_city_municipality']].append(r)
        self.ookla = {}
        ok = sorted(DATA.glob('ookla_speed_by_city_*.csv'))
        if ok:
            self.ookla_file = ok[-1].name
            for r in _rows(ok[-1]):
                self.ookla[r['psgc_city_municipality']] = r
        self.orgs = collections.defaultdict(list)
        for r in _rows(DATA / 'startuppulse_places.csv'):
            if r.get('psgc_city_municipality'):
                self.orgs[r['psgc_city_municipality']].append(r)
        self.no2 = _rows(DATA / 's5p_no2_metro_manila_daily.csv')
        sp = Path(SANDBOX) / 's5p' / 's5p_no2_stats.json' if SANDBOX else None
        self.no2_stats = json.load(open(sp)) if sp and sp.exists() else None

    def record(self, c):
        t = self.T[c]
        fl = self.flood.get(c, [])
        ok = self.ookla.get(c, {})
        rec = {k: t[k] for k in ('code', 'name', 'province', 'region', 'population_2020')}
        rec['barangays_2020'] = len(t['barangays'])
        rec['barangays_2023'] = t['barangays_2023']
        rec['schools_ncr_directory'] = len(self.schools.get(c, [])) if 'NCR' in t['region'] and not c.startswith('PH13806') else None
        rec['dpwh_flood'] = {'projects': len(fl), 'contract_cost_php': round(sum(_f(r['contract_cost_php']) or 0 for r in fl), 2),
                             'per_person_php': round(sum(_f(r['contract_cost_php']) or 0 for r in fl) / t['population_2020'], 2) if t['population_2020'] else None}
        rec['internet'] = {k: _f(ok.get(k)) for k in ('fixed_avg_download_mbps', 'fixed_avg_upload_mbps', 'fixed_tests', 'mobile_avg_download_mbps', 'mobile_tests')} if ok else None
        os_ = self.orgs.get(c, [])
        rec['organisations'] = [{'id': r['org_id'], 'name': r['name'], 'types': r['types'], 'level': r['level'], 'barangay': r['barangay']} for r in os_]
        rec['no2_metro_manila'] = self.no2_stats['monthly_mean_umol_m2'] if self.no2_stats and 'NCR' in t['region'] else None
        rec['barangays'] = t['barangays']
        return rec


def kpis(DATASETS, CHECKS, places):
    built = [d for d in DATASETS if d.get('kind') != 'linked' and d['status'] != 'prep']
    linked = [d for d in DATASETS if d.get('kind') == 'linked']
    rows = sum(d['rows'] or 0 for d in built)
    cp = sum(sum(1 for c in v['checks'] if c[3]) for v in CHECKS.values())
    ct = sum(len(v['checks']) for v in CHECKS.values())
    k = [(f'{len(built)} + {len(linked)}', 'datasets hosted + linked'), (n(rows), 'rows'), (f'{cp}/{ct}', 'build checks pass'),
         (n(len(places.T)), 'place pages'), ('Sandbox', 'stage of every dataset')]
    return '<div class="kpis">' + ''.join(f'<div class="kpi"><b>{a}</b><span>{b}</span></div>' for a, b in k) + '</div>'


def home_top(DATASETS, CHECKS, places, map_json):
    out = kpis(DATASETS, CHECKS, places)
    if map_json and Path(map_json).exists():
        out += ('<div class="homegrid"><section class="panel"><h2><span>Towns and cities</span><span class="seg" role="group" aria-label="Map measure">'
                '<button type="button" data-k="spd" aria-pressed="true">Internet speed</button><button type="button" data-k="fld">Flood spending</button>'
                '<button type="button" data-k="org">Startups and tech</button></span></h2>'
                '<div class="mapwrap"><svg id="phmap" role="img" aria-label="Map of Philippine cities and municipalities"></svg><div id="tip"></div></div>'
                '<div class="mapkey" id="mapkey"></div></section>'
                '<section class="panel"><h2 id="toph">Top towns</h2><table class="toplist"><tbody id="top"></tbody></table>'
                '<form class="filters" onsubmit="return false" style="border:0;border-top:1px solid var(--rule)"><label>Find a place <input type="search" id="pq" list="plist" placeholder="Town or city" autocomplete="off"></label></form>'
                '<datalist id="plist">' + ''.join(f'<option value="{e(t["name"])}, {e(t["province"])}" data-c="{c}">' for c, t in sorted(places.T.items(), key=lambda x: x[1]['name'])) + '</datalist>'
                '<p class="note">Choose a place to open its page: every dataset joined on its PSGC code.</p></section></div>'
                '<script type="application/json" id="towns">' + Path(map_json).read_text() + '</script><script src="home.js"></script>'
                '<script>(function(){var q=document.getElementById("pq"),o=[...document.querySelectorAll("#plist option")];q.addEventListener("change",function(){var m=o.find(function(x){return x.value===q.value});if(m)location.href="places/"+m.dataset.c+"/index.html";});})();</script>')
    return out


def chart_for(d, DATA, places, CHECKS):
    s = d['slug']
    T = places.T
    pl = lambda c: f'../../places/{c}/index.html'
    if s == 'barangay-population-2020':
        reg = collections.Counter()
        for r in places.census:
            reg[r['region']] += int(r['population_2020'])
        return bars([(k, v, None) for k, v in reg.most_common()], title='Population by region, 2020')
    if s == 'barangay-crosswalk-2020-2023' and d.get('match_types'):
        return bars([(k, v, None) for k, v in d['match_types'].items()], title='2023 barangays by how they were matched')
    if s == 'ncr-school-directory':
        return bars([(T[c]['name'], len(v), pl(c)) for c, v in sorted(places.schools.items(), key=lambda x: -len(x[1]))], title='Schools by city')
    if s == 'psic-2019':
        lv = collections.Counter(r['level'] for r in _rows(Path(DATA) / 'psic_2019.csv'))
        return bars([(k, lv.get(k, 0), None) for k in ('section', 'division', 'group', 'class', 'subclass')], title='Codes by level')
    if s == 'national-budget' and d.get('totals'):
        return bars([(f'{t["budget_type"]} {t["fiscal_year"]}', float(t['sum_of_rows_thousand_php']) / 1e9, None) for t in d['totals']],
                    fmt=lambda v: f'₱{v:,.2f} T', title='Total by budget file, ₱ trillion')
    if s == 'dpwh-flood-control':
        tot = sorted(((c, sum(_f(r['contract_cost_php']) or 0 for r in v)) for c, v in places.flood.items() if c in T), key=lambda x: -x[1])[:15]
        return bars([(T[c]['name'] + ', ' + T[c]['province'], v, pl(c)) for c, v in tot], fmt=peso, title='Top 15 towns by flood-control contract cost')
    if s == 'internet-speed-ookla':
        rows = [(c, _f(r['fixed_avg_download_mbps']), _f(r['fixed_tests']) or 0) for c, r in places.ookla.items() if c in T]
        top = sorted([x for x in rows if x[1] and x[2] >= 1000], key=lambda x: -x[1])[:10]
        low = sorted([x for x in rows if x[1] and x[2] >= 1000], key=lambda x: x[1])[:10]
        f = lambda v: f'{v:,.0f} Mbps'
        return (bars([(T[c]['name'] + ', ' + T[c]['province'], v, pl(c)) for c, v, _ in top], fmt=f, title='Fastest fixed broadband (towns with 1,000+ tests)')
                + bars([(T[c]['name'] + ', ' + T[c]['province'], v, pl(c)) for c, v, _ in low], fmt=f, title='Slowest fixed broadband (towns with 1,000+ tests)'))
    if s == 'no2-satellite-metro-manila' and places.no2_stats:
        mm = places.no2_stats['monthly_mean_umol_m2']
        return bars([(k, v, None) for k, v in mm.items()], fmt=lambda v: f'{v:,.1f}', title='Monthly mean tropospheric NO2, µmol/m²',
                    note='Days with 10 or more good-quality cells. August 2026 has few such days.') + no2_strip(places.no2)
    if s == 'startuppulse-places':
        top = sorted(((c, len(v)) for c, v in places.orgs.items() if c in T), key=lambda x: -x[1])[:15]
        return bars([(T[c]['name'], v, pl(c)) for c, v in top], title='Organisations by town (top 15)')
    return ''


def no2_strip(rows):
    vals = [(r['date'], _f(r['no2_trop_umol_m2_mean']), int(r['pixels_qa75'] or 0)) for r in rows]
    W, H = 730, 120
    good = [v for _, v, p in vals if v is not None and p >= 10]
    if not good:
        return ''
    mx = max(good)
    bw = W / len(vals)
    rects = ''.join(f'<rect x="{i * bw:.1f}" y="{H - 18 - (v / mx) * (H - 28):.1f}" width="{max(bw - 0.4, 0.6):.1f}" height="{(v / mx) * (H - 28):.1f}" fill="#0b5cad"><title>{d}: {v:.1f}</title></rect>'
                    for i, (d, v, p) in enumerate(vals) if v is not None and p >= 10 and v > 0)
    ticks = ''.join(f'<text x="{i * bw:.1f}" y="{H - 4}" font-size="10" fill="#66758a">{d[:7]}</text>' for i, (d, _, _) in enumerate(vals) if d.endswith('-01') and int(d[5:7]) % 2 == 0)
    return f'<section class="panel chart"><h2>Daily values (days with 10+ good cells)</h2><div style="padding:8px 14px"><svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Daily NO2 bars">{rects}{ticks}</svg></div></section>'


def place_page(c, rec, places, page):
    t = places.T[c]
    up = '../../'
    facts = [('Population, 2020', n(rec['population_2020'])), ('Barangays, 2020 census', n(rec['barangays_2020'])), ('Barangays, 2023 map', n(rec['barangays_2023'])),
             ('Province', rec['province'] or '—'), ('Region', rec['region']), ('PSGC code', c)]
    fl, it = rec['dpwh_flood'], rec['internet']
    k = [(n(rec['population_2020']), 'people (2020)'), (n(len(rec['organisations'])), 'startups and tech firms'),
         (peso(fl['contract_cost_php']) if fl['projects'] else '—', f'flood-control contracts ({fl["projects"]})'),
         (f'{it["fixed_avg_download_mbps"]:,.0f} Mbps' if it and it.get('fixed_avg_download_mbps') else '—', 'fixed download'),
         (n(rec['schools_ncr_directory']) if rec['schools_ncr_directory'] is not None else '—', 'schools (NCR directory)')]
    body = [f'<nav class="crumb"><a href="{up}places/index.html">All places</a></nav><header class="dhead"><span class="st st-linked">Place</span><h1>{e(t["name"])}</h1>'
            f'<p class="lede">{e(rec["province"] + ", " if rec["province"] else "")}{e(rec["region"])}</p></header>',
            '<div class="kpis">' + ''.join(f'<div class="kpi"><b>{a}</b><span>{b}</span></div>' for a, b in k) + '</div><div class="cols"><div class="main">']
    if rec['organisations']:
        body.append('<h2>Startups and tech firms <a class="lbl" href="' + up + 'd/startuppulse-places/index.html">dataset</a></h2><table class="plain"><thead><tr><th>Name</th><th>Type</th><th>Placed at</th></tr></thead><tbody>'
                    + ''.join(f'<tr><td><a href="https://jobenilagan.com/startuppulse/#/org/{e(o["id"])}">{e(o["name"])}</a></td><td>{e(o["types"])}</td><td>{e(o["barangay"] or "town only")}</td></tr>' for o in rec['organisations']) + '</tbody></table>')
    if fl['projects']:
        top = sorted(places.flood[c], key=lambda r: -(_f(r['contract_cost_php']) or 0))[:15]
        body.append(f'<h2>Flood-control contracts <a class="lbl" href="{up}d/dpwh-flood-control/index.html">dataset</a></h2><p>{fl["projects"]} project components, {peso(fl["contract_cost_php"])} in all, {peso(fl["per_person_php"])} per person. Largest 15:</p>'
                    '<table class="plain"><thead><tr><th>Project</th><th>Year</th><th>Contractor</th><th class="num">Cost</th></tr></thead><tbody>'
                    + ''.join(f'<tr><td>{e(r["description"])}</td><td>{e(r["infra_year"])}</td><td>{e(r["contractor"])}</td><td class="num">{peso(_f(r["contract_cost_php"]))}</td></tr>' for r in top) + '</tbody></table>')
    if it:
        body.append(f'<h2>Internet speed tests <a class="lbl" href="{up}d/internet-speed-ookla/index.html">dataset</a></h2><table class="plain"><tbody>'
                    f'<tr><td>Fixed download</td><td class="num">{n(it["fixed_avg_download_mbps"], 1)} Mbps</td><td class="num">{n(it["fixed_tests"])} tests</td></tr>'
                    f'<tr><td>Fixed upload</td><td class="num">{n(it["fixed_avg_upload_mbps"], 1)} Mbps</td><td></td></tr>'
                    f'<tr><td>Mobile download</td><td class="num">{n(it["mobile_avg_download_mbps"], 1)} Mbps</td><td class="num">{n(it["mobile_tests"])} tests</td></tr></tbody></table>')
    if rec['no2_metro_manila']:
        body.append(bars([(k, v, None) for k, v in rec['no2_metro_manila'].items()], fmt=lambda v: f'{v:,.1f}',
                         title='Metro Manila NO2 from space, monthly, µmol/m²', note='One value for all of Metro Manila, not this city alone.'))
    if rec['schools_ncr_directory']:
        body.append(f'<h2>Schools <a class="lbl" href="{up}d/ncr-school-directory/index.html">dataset</a></h2><p>{rec["schools_ncr_directory"]} schools in the NCR directory.</p>')
    body.append('<h2>Barangays <a class="lbl" href="' + up + 'd/barangay-population-2020/index.html">dataset</a></h2><table class="plain"><thead><tr><th>Barangay</th><th>Code</th><th>Urban/rural</th><th class="num">Population 2020</th></tr></thead><tbody>'
                + ''.join(f'<tr><td>{e(b["name"])}</td><td class="code">{b["code"]}</td><td>{e(b["urban_rural"])}</td><td class="num">{n(b["population_2020"])}</td></tr>' for b in sorted(rec['barangays'], key=lambda b: -b['population_2020'])) + '</tbody></table>')
    body.append('<h2>Budget</h2><p>National budget lines carry a region code only, so they cannot be split by town. See the <a href="' + up + 'd/national-budget/index.html">national budget</a>.</p>')
    body.append('</div><aside class="side"><h3>Facts</h3><dl class="facts">' + ''.join(f'<div><dt>{e(a)}</dt><dd>{e(str(b))}</dd></div>' for a, b in facts) + '</dl>'
                f'<h3>Data</h3><ul class="files"><li><a href="{up}api/p/{c}.json">{c}.json</a><span>Everything on this page, as JSON</span></li></ul></aside></div>')
    return page(t['name'] + ' | PH Data Commons', '\n'.join(body), depth=2)


def build_places(SITE, places, page):
    SITE = Path(SITE)
    (SITE / 'api' / 'p').mkdir(parents=True, exist_ok=True)
    idx = []
    for c in sorted(places.T):
        rec = places.record(c)
        (SITE / 'api' / 'p' / f'{c}.json').write_text(json.dumps(rec, ensure_ascii=False, separators=(',', ':')))
        out = SITE / 'places' / c
        out.mkdir(parents=True, exist_ok=True)
        (out / 'index.html').write_text(place_page(c, rec, places, page))
        it = rec['internet'] or {}
        idx.append((c, rec, it))
    trs = ''.join(f'<tr data-q="{e((r["name"] + " " + (r["province"] or "") + " " + r["region"]).lower())}"><td class="t"><a href="{c}/index.html">{e(r["name"])}</a><span class="sub">{e(r["province"] or "")}</span></td>'
                  f'<td>{e(r["region"])}</td><td class="num">{n(r["population_2020"])}</td><td class="num">{n(len(r["organisations"])) if r["organisations"] else ""}</td>'
                  f'<td class="num">{peso(r["dpwh_flood"]["contract_cost_php"]) if r["dpwh_flood"]["projects"] else ""}</td><td class="num">{n(it.get("fixed_avg_download_mbps")) if it.get("fixed_avg_download_mbps") else ""}</td></tr>'
                  for c, r, it in sorted(idx, key=lambda x: -x[1]['population_2020']))
    body = (f'<section class="intro"><h1>Places</h1><p>{n(len(idx))} cities and municipalities. Each page joins every dataset on the PSGC code.</p></section>'
            '<form class="filters" onsubmit="return false"><label>Search <input type="search" id="fq" placeholder="town, province or region" autocomplete="off"></label><span id="fcount"></span></form>'
            '<table class="ledger" id="cat"><thead><tr><th>Place</th><th>Region</th><th class="num">Population 2020</th><th class="num">Startups and tech</th><th class="num">Flood contracts</th><th class="num">Fixed Mbps</th></tr></thead><tbody>'
            + trs + '</tbody></table><script>(function(){var q=document.getElementById("fq"),o=document.getElementById("fcount"),r=[...document.querySelectorAll("#cat tbody tr")];function run(){var t=q.value.trim().toLowerCase().split(/\\s+/).filter(Boolean),s=0;r.forEach(function(x){var ok=t.every(function(w){return x.dataset.q.indexOf(w)>=0});x.hidden=!ok;if(ok)s++});o.textContent=s+" of "+r.length+" places";}q.addEventListener("input",run);run();})();</script>')
    (SITE / 'places').mkdir(exist_ok=True)
    (SITE / 'places' / 'index.html').write_text(page('Places | PH Data Commons', body, depth=1))


def build_stories(SITE, places, page):
    SITE = Path(SITE)
    T = places.T
    st = []
    # 1. startups vs population
    rows = [(c, len(v), T[c]['population_2020']) for c, v in places.orgs.items() if c in T]
    tot_o = sum(r[1] for r in rows)
    tot_p = sum(t['population_2020'] for t in T.values())
    top = sorted(rows, key=lambda r: -r[1])[:12]
    mt = [r for r in rows if T[r[0]]['name'] in ('City of Makati', 'City of Taguig')]
    mo, mp = sum(r[1] for r in mt), sum(r[2] for r in mt)
    qc = next((r for r in rows if T[r[0]]['name'] == 'Quezon City'), None)
    mk = next((r for r in rows if T[r[0]]['name'] == 'City of Makati'), None)
    lead = (f'Makati and Taguig hold {mo} of the {tot_o} placed organisations ({100 * mo / tot_o:.0f}%), with {100 * mp / tot_p:.1f}% of the population.'
            + (f' Quezon City, the largest city, has {qc[1]}: {1e5 * qc[1] / qc[2]:.1f} per 100,000 people, against {1e5 * mk[1] / mk[2]:.1f} in Makati.' if qc and mk else ''))
    tbl = ('<table class="plain"><thead><tr><th>Town</th><th class="num">Organisations</th><th class="num">Population 2020</th><th class="num">Per 100,000</th></tr></thead><tbody>'
           + ''.join(f'<tr><td><a href="../../places/{c}/index.html">{e(T[c]["name"])}</a></td><td class="num">{o}</td><td class="num">{n(p)}</td><td class="num">{1e5 * o / p:.1f}</td></tr>' for c, o, p in top) + '</tbody></table>')
    b1 = (f'<nav class="crumb"><a href="../index.html">All stories</a></nav><header class="dhead"><span class="st st-linked">Story</span><h1>Where the startups are</h1><p class="lede">{e(lead)}</p></header>'
          + bars([(T[c]['name'], 1e5 * o / p, f'../../places/{c}/index.html') for c, o, p in sorted(rows, key=lambda r: -1e5 * r[1] / r[2]) if o >= 3][:12], fmt=lambda v: f'{v:,.1f}',
                 title='Organisations per 100,000 people (towns with 3 or more)')
          + '<div class="main" style="margin-top:18px">' + tbl
          + '<h2>Read with care</h2><ul><li>Most placed organisations come from IBPAP, AAP and PSIA member lists, so counts follow registered offices.</li><li>354 organisations are placed at town level only.</li><li>Population is 2020; the business districts\' daytime population is far larger.</li></ul>'
          + '<p>Data: <a href="../../d/startuppulse-places/index.html">Startups and tech firms by town</a>, <a href="../../d/barangay-population-2020/index.html">2020 census</a>.</p></div>')
    st.append(('startups-and-population', 'Where the startups are', lead, b1))
    # 2. NO2
    if places.no2_stats:
        mm = places.no2_stats['monthly_mean_umol_m2']
        hi, lo = max(mm, key=mm.get), min(mm, key=mm.get)
        lead2 = (f'Over Metro Manila, nitrogen dioxide seen from space peaked in {hi} ({mm[hi]} µmol/m²) and was lowest in {lo} ({mm[lo]}), '
                 f'across {places.no2_stats["days_with_valid_pixels"]} days with a usable satellite pass out of {places.no2_stats["days"]}.')
        b2 = (f'<nav class="crumb"><a href="../index.html">All stories</a></nav><header class="dhead"><span class="st st-linked">Story</span><h1>Metro Manila NO2 through the year</h1><p class="lede">{e(lead2)}</p></header>'
              + bars([(k, v, None) for k, v in mm.items()], fmt=lambda v: f'{v:,.1f}', title='Monthly mean tropospheric NO2, µmol/m²') + no2_strip(places.no2)
              + '<div class="main" style="margin-top:18px"><h2>Read with care</h2><ul><li>Rain and cloud remove days: August 2026 has few usable days, so its low value is weak.</li>'
              '<li>This is a column over a box around Metro Manila, not street-level air. Clarity sensors measure street level; see <a href="../../d/clarity-air-sensors/index.html">Clarity</a>.</li></ul>'
              '<p>Data: <a href="../../d/no2-satellite-metro-manila/index.html">Nitrogen dioxide from space, Metro Manila, daily</a>.</p></div>')
        st.append(('metro-manila-no2', 'Metro Manila NO2 through the year', lead2, b2))
    # 3. flood spending vs internet speed
    rows3 = []
    for c, v in places.flood.items():
        if c in T and c in places.ookla and T[c]['population_2020'] >= 50000:
            cost = sum(_f(r['contract_cost_php']) or 0 for r in v)
            rows3.append((c, cost / T[c]['population_2020'], _f(places.ookla[c]['fixed_avg_download_mbps'])))
    if rows3:
        top3 = sorted(rows3, key=lambda r: -r[1])[:12]
        lead3 = (f'Among towns of 50,000 people or more, {T[top3[0][0]]["name"]} ({T[top3[0][0]]["province"]}) has the most flood-control contract money per person: '
                 f'{peso(top3[0][1])}. The list mixes provincial towns and cities; speed tests show how connected each one is.')
        b3 = (f'<nav class="crumb"><a href="../index.html">All stories</a></nav><header class="dhead"><span class="st st-linked">Story</span><h1>Flood-control money per person</h1><p class="lede">{e(lead3)}</p></header>'
              + bars([(T[c]['name'] + ', ' + T[c]['province'], v, f'../../places/{c}/index.html') for c, v, _ in top3], fmt=peso, title='Flood-control contract cost per person, towns of 50,000+')
              + '<div class="main" style="margin-top:18px"><table class="plain"><thead><tr><th>Town</th><th class="num">₱ per person</th><th class="num">Fixed Mbps</th></tr></thead><tbody>'
              + ''.join(f'<tr><td><a href="../../places/{c}/index.html">{e(T[c]["name"])}</a></td><td class="num">{peso(v)}</td><td class="num">{n(s)}</td></tr>' for c, v, s in top3) + '</tbody></table>'
              + '<h2>Read with care</h2><ul><li>Only the 9,855 project components published on Sumbong sa Pangulo (mostly 2022-2024), not the full DPWH record.</li><li>A project point can serve a larger area than its town.</li></ul>'
              '<p>Data: <a href="../../d/dpwh-flood-control/index.html">DPWH flood-control projects</a>, <a href="../../d/internet-speed-ookla/index.html">internet speed tests</a>.</p></div>')
        st.append(('flood-money-per-person', 'Flood-control money per person', lead3, b3))
    for slug, title, lead, body in st:
        (SITE / 'stories' / slug).mkdir(parents=True, exist_ok=True)
        (SITE / 'stories' / slug / 'index.html').write_text(page(title + ' | PH Data Commons', body, depth=2))
    idx = ('<section class="intro"><h1>Stories</h1><p>Short reads built on the cross-references. Each links to its data.</p></section>'
           '<table class="ledger"><tbody>' + ''.join(f'<tr><td class="t"><a href="{s}/index.html">{e(t)}</a><span class="sub">{e(l)}</span></td></tr>' for s, t, l, _ in st) + '</tbody></table>')
    (SITE / 'stories' / 'index.html').write_text(page('Stories | PH Data Commons', idx, depth=1))
    return [(s, t, l) for s, t, l, _ in st]


def build_api(SITE, DATASETS, CHECKS, REBUILD, places, page, furl):
    SITE = Path(SITE)
    (SITE / 'api' / 'd').mkdir(parents=True, exist_ok=True)
    lst = []
    for d in DATASETS:
        ck = CHECKS.get(d['slug'], {'checks': [], 'flow': []})
        rec = {'slug': d['slug'], 'title': d['title'], 'summary': d['short'], 'kind': d.get('kind', 'built'), 'stage': d['status'], 'coverage': d['coverage'],
               'rows': d['rows'], 'source': {'name': d['source'][0], 'url': d['source'][1]}, 'licence': d.get('licence', ''), 'attribution': d.get('attribution', ''),
               'files': [{'name': f, 'description': k, 'url': furl(f).replace('../../', '')} for f, k in d['files']],
               'columns': [{'name': a, 'description': b} for a, b in d['columns']], 'known_problems': d['problems'],
               'checks': [{'rule': r, 'expected': x, 'found': a, 'pass': ok} for r, x, a, ok in ck['checks']],
               'record_flow': [{'step': a, 'count': b, 'note': c} for a, b, c in ck['flow']],
               'rebuild_from_public_sources': REBUILD[d['slug']]['verdict'], 'page': f'd/{d["slug"]}/index.html'}
        (SITE / 'api' / 'd' / f'{d["slug"]}.json').write_text(json.dumps(rec, ensure_ascii=False, indent=1))
        lst.append({k: rec[k] for k in ('slug', 'title', 'kind', 'stage', 'coverage', 'rows')} | {'url': f'api/d/{d["slug"]}.json'})
    (SITE / 'api' / 'datasets.json').write_text(json.dumps(lst, ensure_ascii=False, indent=1))
    (SITE / 'api' / 'places.json').write_text(json.dumps([{'code': c, 'name': t['name'], 'province': t['province'], 'region': t['region'], 'population_2020': t['population_2020'], 'url': f'api/p/{c}.json'}
                                                           for c, t in sorted(places.T.items())], ensure_ascii=False))
    body = ('<section class="intro"><h1>API</h1><p>Static JSON files. No key, no rate limit, CORS-open through GitHub Pages.</p></section><div class="main">'
            '<table class="plain"><thead><tr><th>Endpoint</th><th>What it returns</th></tr></thead><tbody>'
            '<tr><td class="code"><a href="datasets.json">api/datasets.json</a></td><td>Every dataset: slug, title, stage, coverage, rows</td></tr>'
            '<tr><td class="code">api/d/&lt;slug&gt;.json</td><td>One dataset: source, licence, credit line, files, columns, known problems, checks, record flow. Example: <a href="d/startuppulse-places.json">startuppulse-places</a></td></tr>'
            '<tr><td class="code"><a href="places.json">api/places.json</a></td><td>Every city and municipality with its PSGC code</td></tr>'
            '<tr><td class="code">api/p/&lt;PSGC&gt;.json</td><td>One place, every dataset joined. Example: <a href="p/PH1376000.json">PH1376000</a></td></tr>'
            '<tr><td class="code"><a href="../manifest.json">manifest.json</a></td><td>Every data file with its SHA-256 and URL; check results</td></tr>'
            '</tbody></table><p>Data files themselves are CSV, linked from each dataset. Licences differ by dataset; each record says which.</p></div>')
    (SITE / 'api' / 'index.html').write_text(page('API | PH Data Commons', body, depth=1))
