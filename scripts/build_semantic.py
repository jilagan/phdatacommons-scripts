"""Build the PH Data Commons query layer: one read-only SQLite file.

Place graph (PSGC), statistical variables in long form, fact tables and
plain-named views. The browser runs it with sql.js; the planner (rule-based
or Gemini) reads schema.json.

usage: build_semantic.py <webdata> <sandbox> <bettergov_dir> <out_dir>
  bettergov_dir holds clones: audits, salaries, open-congress-data
  optional: <bettergov_dir>/../halalan holds OpenHalalan release files (winners.csv, votes.csv.gz) and an OpenHalalan clone
"""
import csv, glob, gzip, json, os, re, sqlite3, subprocess, sys, tomllib
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

DATA, SANDBOX, BG, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
DB = os.path.join(OUT, 'pdc.sqlite')
if os.path.exists(DB):
    os.remove(DB)
con = sqlite3.connect(DB)
cur = con.cursor()


def cityof(code):
    # Manila's 14 sub-municipalities roll up to one city, PH1380600
    if isinstance(code, str) and code.startswith('PH13806') and len(code) >= 9:
        return 'PH1380600'
    return code


def commit_of(path):
    try:
        return subprocess.check_output(['git', '-C', path, 'rev-parse', '--short', 'HEAD'], text=True).strip()
    except Exception:
        return ''


cur.executescript('''
CREATE TABLE dataset(id TEXT PRIMARY KEY, title TEXT, publisher TEXT, intermediary TEXT,
  licence TEXT, source_url TEXT, source_commit TEXT, stage TEXT, catalog_page TEXT, note TEXT);
CREATE TABLE place(code TEXT PRIMARY KEY, name TEXT, type TEXT, parent TEXT,
  region TEXT, province TEXT, population_2020 INTEGER);
CREATE TABLE place_alias(alias TEXT, code TEXT);
CREATE TABLE variable(id TEXT PRIMARY KEY, name TEXT, unit TEXT, description TEXT,
  dataset TEXT, level TEXT, periods TEXT);
CREATE TABLE observation(place TEXT, variable TEXT, period TEXT, value REAL);
''')

DATASETS = []
JOINS = []        # one entry per dataset join to the shared keys: method, matched, total, rate
JOIN_FLAGS = []   # every non-exact match, kept with its method and confidence (never dropped silently)


def join(dataset, key, level, method, matched, total, note=''):
    JOINS.append(dict(dataset=dataset, key=key, level=level, method=method, matched=int(matched), total=int(total),
                      rate=round(matched / total, 4) if total else None, note=note))


def dataset(**k):
    DATASETS.append(k)


# ---------------------------------------------------------------- places
cen = pd.read_csv(os.path.join(DATA, 'census_2020_barangay_population.csv'), dtype=str)
cen['population_2020'] = cen.population_2020.astype(int)
cen['city'] = cen.pcode_2020.str[:9].map(cityof)
cen['prov'] = cen.pcode_2020.str[:7]
cen['reg'] = cen.pcode_2020.str[:4]
rows = [('PH', 'Philippines', 'country', None, None, None, int(cen.population_2020.sum()))]
for reg, g in cen.groupby('reg'):
    rows.append((reg, g.region.iloc[0], 'region', 'PH', reg, None, int(g.population_2020.sum())))
for prov, g in cen.groupby('prov'):
    # PSGC gives each independent city (HUC, ICC) its own province-level code; name it after the city
    pname = g.province.iloc[0]
    if g.city.nunique() == 1:
        pname = g.city_municipality.iloc[0].strip() + (' (NCR)' if prov.startswith('PH13') else ' (independent city)')
    rows.append((prov, pname, 'province', prov[:4], prov[:4], prov, int(g.population_2020.sum())))
for city, g in cen.groupby('city'):
    rows.append((city, g.city_municipality.iloc[0].strip(), 'city', city[:7], city[:4], city[:7], int(g.population_2020.sum())))
for r in cen.itertuples():
    rows.append((r.pcode_2020, r.barangay, 'barangay', r.city, r.reg, r.prov, r.population_2020))
for dist, g in cen[cen.pcode_2020.str.startswith('PH13806')].groupby(cen.pcode_2020.str[:9]):
    rows.append((dist, f'City of Manila, district {dist[-2:]}', 'district', 'PH1380600', 'PH13', 'PH13806', int(g.population_2020.sum())))
cur.executemany('INSERT INTO place VALUES (?,?,?,?,?,?,?)', rows)
dataset(id='census-2020', title='2020 Census of Population, barangay counts', publisher='Philippine Statistics Authority',
        intermediary='', licence='Open (PSA)', source_url='https://psa.gov.ph/', source_commit='', stage='sandbox',
        catalog_page='d/barangay-population-2020/index.html', note='Population totals 108,817,812')


def norm(s):
    s = (s or '').lower().strip()
    s = re.sub(r'\(.*?\)', '', s)
    s = re.sub(r'\bcity of\b|\bcity\b|\bmunicipality of\b', '', s)
    s = s.replace('ñ', 'n')
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()


aliases = set()
for code, name, typ in cur.execute("SELECT code,name,type FROM place WHERE type NOT IN ('barangay','district')").fetchall():
    if typ == 'province' and name.endswith(('(NCR)', '(independent city)')):
        aliases.add((name.lower(), code))  # only the full name; the bare city name points to the city
        continue
    aliases.add((name.lower(), code))
    aliases.add((norm(name), code))
for code, name in cur.execute("SELECT code,name FROM place WHERE type='region'").fetchall():
    for inner in re.findall(r'\(([^)]+)\)', name):   # "Region III (Central Luzon)" -> "central luzon"
        aliases.add((inner.lower(), code)); aliases.add((norm(inner), code))
        if not inner.lower().endswith('region'):
            aliases.add((norm(inner) + ' region', code))
EXTRA = {'cordillera': 'Cordillera', 'cordillera region': 'Cordillera', 'qc': 'Quezon City', 'metro manila': 'National Capital Region (NCR)', 'ncr': 'National Capital Region (NCR)',
         'manila': 'City of Manila', 'davao': 'City of Davao', 'cebu city': 'City of Cebu', 'barmm': 'Bangsamoro',
         'car': 'Cordillera', 'mimaropa': 'MIMAROPA', 'calabarzon': 'CALABARZON'}
names = cur.execute("SELECT code,name,type FROM place WHERE type IN ('region','city')").fetchall()
for a, target in EXTRA.items():
    hits = [c for c, n, t in names if n == target] or [c for c, n, t in names if target.lower() in n.lower() and t == 'region']
    if hits:
        aliases.add((a, hits[0]))
# Manila sub-districts all roll up to the City of Manila name; keep codes reachable
cur.executemany('INSERT INTO place_alias VALUES (?,?)', sorted(a for a in aliases if a[0]))

city_codes = {r[0] for r in cur.execute("SELECT code FROM place WHERE type='city'")}
prov_codes = {r[0] for r in cur.execute("SELECT code FROM place WHERE type='province'")}

VARS = {}


def var(id, name, unit, description, ds, level):
    VARS[id] = dict(id=id, name=name, unit=unit, description=description, dataset=ds, level=level)


obs = []


def put(place, v, period, value):
    if value is None or (isinstance(value, float) and value != value):
        return
    obs.append((place, v, str(period), float(value)))


var('population', 'Population', 'people', 'Census 2020 population', 'census-2020', 'barangay+')
for code, pop in cur.execute("SELECT code,population_2020 FROM place WHERE type!='barangay'"):
    put(code, 'population', 2020, pop)

# ---------------------------------------------------------------- flood control (DPWH via Sumbong sa Pangulo)
fl = pd.read_csv(os.path.join(DATA, 'dpwh_flood_projects.csv'), dtype={'psgc_city_municipality': str, 'psgc_barangay': str})
dataset(id='dpwh-flood-control', title='DPWH flood-control projects', publisher='Department of Public Works and Highways',
        intermediary='Sumbong sa Pangulo (rukku/sumbongsapangulo.ph-datasets)', licence='Public government data',
        source_url='https://github.com/rukku/sumbongsapangulo.ph-datasets', source_commit='', stage='sandbox',
        catalog_page='d/dpwh-flood-control/index.html', note='9,855 components')
cols = ['contract_id', 'component_id', 'description', 'type_of_work', 'infra_year', 'funding_year', 'approved_budget_php',
        'contract_cost_php', 'contractor', 'start_date', 'completion_date_original', 'completion_date_actual', 'psgc_barangay', 'psgc_city_municipality',
        'city_municipality', 'province_as_listed', 'region_as_listed', 'latitude', 'longitude']
f2 = fl[cols].copy()
f2['city_municipality'] = f2.city_municipality.str.strip()
f2['psgc_city_municipality'] = f2.psgc_city_municipality.map(cityof)
f2['province_code'] = f2.psgc_city_municipality.str[:7]
f2['region_code'] = f2.psgc_city_municipality.str[:4]
f2.to_sql('flood_project', con, index=False)
var('flood_projects', 'Flood-control projects', 'projects', 'DPWH flood-control components, by funding year', 'dpwh-flood-control', 'city+')
var('flood_cost', 'Flood-control contract cost', 'PHP', 'Sum of contract cost, by funding year', 'dpwh-flood-control', 'city+')
for lvl in ['psgc_city_municipality', 'province_code', 'region_code']:
    g = f2.dropna(subset=[lvl]).groupby([lvl, 'funding_year']).agg(n=('component_id', 'count'), c=('contract_cost_php', 'sum'))
    for (p, y), r in g.iterrows():
        put(p, 'flood_projects', int(y), r.n)
        put(p, 'flood_cost', int(y), r.c)

# ---------------------------------------------------------------- Ookla
dataset(id='ookla-speeds', title='Internet speed tests (Ookla open data)', publisher='Ookla',
        intermediary='', licence='CC BY-NC-SA 4.0', source_url='https://github.com/teamookla/ookla-open-data',
        source_commit='', stage='sandbox', catalog_page='d/internet-speed-ookla/index.html',
        note='Speedtest by Ookla Global Fixed and Mobile Network Performance Maps')
for k, lab in [('fixed', 'Fixed broadband'), ('mobile', 'Mobile')]:
    var(f'{k}_download_mbps', f'{lab} download speed', 'Mbps', f'{lab} average download, test-weighted, by quarter', 'ookla-speeds', 'city+')
    var(f'{k}_tests', f'{lab} speed tests', 'tests', f'{lab} test count, by quarter', 'ookla-speeds', 'city+')
files = sorted(set(glob.glob(os.path.join(SANDBOX, 'ookla_hist', 'ookla_speed_by_city_*.csv')) +
                   glob.glob(os.path.join(DATA, 'ookla_speed_by_city_*.csv'))))
seen = set()
for f in files:
    tag = re.search(r'(\d{4})q(\d)', f)
    period = f'{tag.group(1)}-Q{tag.group(2)}'
    if period in seen:
        continue
    seen.add(period)
    o = pd.read_csv(f, dtype={'psgc_city_municipality': str})
    o['psgc_city_municipality'] = o.psgc_city_municipality.map(cityof)
    o['prov'] = o.psgc_city_municipality.str[:7]
    o['reg'] = o.psgc_city_municipality.str[:4]
    for k in ['fixed', 'mobile']:
        o[f'{k}_w'] = o[f'{k}_avg_download_mbps'] * o[f'{k}_tests']
        for lvl in ['psgc_city_municipality', 'prov', 'reg']:
            g = o.groupby(lvl).agg(t=(f'{k}_tests', 'sum'), w=(f'{k}_w', 'sum'))
            for p, r in g.iterrows():
                if r.t > 0:
                    put(p, f'{k}_tests', period, r.t)
                    put(p, f'{k}_download_mbps', period, round(r.w / r.t, 2))

# ---------------------------------------------------------------- NO2
dataset(id='s5p-no2', title='Sentinel-5P NO2 over Metro Manila', publisher='European Union, Copernicus Sentinel-5P',
        intermediary='Meteorological Environmental Earth Observation (public AWS mirror)', licence='Copernicus open licence',
        source_url='https://meeo-s5p.s3.amazonaws.com', source_commit='', stage='sandbox',
        catalog_page='d/no2-satellite-metro-manila/index.html', note='Box lon 120.90-121.15, lat 14.35-14.80')
var('no2_umol_m2', 'NO2 tropospheric column (Metro Manila box)', 'umol/m2', 'Monthly mean of days with 10+ good cells', 's5p-no2', 'region')
n = pd.read_csv(os.path.join(DATA, 's5p_no2_metro_manila_daily.csv'))
n = n[n.pixels_qa75 >= 10]
n['m'] = n.date.str[:7]
for m, v in n.groupby('m').no2_trop_umol_m2_mean.mean().items():
    put('PH13', 'no2_umol_m2', m, round(v, 1))

# ---------------------------------------------------------------- Breathe Metro Manila air sensors (Clarity network)
clar = os.path.join(SANDBOX, 'clarity', 'bmm_clarity_hourly.csv')
if os.path.exists(clar):
    dataset(id='bmm-clarity', title='Breathe Metro Manila air sensors (Clarity network), hourly', publisher='Breathe Metro Manila',
            intermediary='Clarity Movement Co. sensor network, via the BMM API', licence='Published with permission of Breathe Metro Manila; credit BMM and Clarity',
            source_url='https://bmm-api.jbilagan.workers.dev/aqi/history-range-all', source_commit='', stage='sandbox', catalog_page='',
            note='Low-cost PM2.5 sensors; AQI is computed from PM2.5 by the BMM API. Short window: the API keeps about 3 days.')
    cl = pd.read_csv(clar, dtype={'psgc_city_municipality': str, 'psgc_barangay': str})
    cl['psgc_city_municipality'] = cl.psgc_city_municipality.map(cityof)
    cl[['ds_id', 'sensor_name', 'hour', 'aqi', 'pm25', 'lat', 'lon', 'psgc_barangay', 'psgc_city_municipality']].to_sql('air_sensor_reading', con, index=False)
    var('sensor_pm25', 'PM2.5 from BMM sensors (daily mean)', 'ug/m3', 'Mean of hourly sensor readings in the town, by Manila day', 'bmm-clarity', 'city')
    cl['day'] = (pd.to_datetime(cl.hour, utc=True) + pd.Timedelta(hours=8)).dt.strftime('%Y-%m-%d')
    for (c_, d_), v_ in cl.dropna(subset=['psgc_city_municipality', 'pm25']).groupby(['psgc_city_municipality', 'day']).pm25.mean().items():
        put(c_, 'sensor_pm25', d_, round(v_, 1))

# ---------------------------------------------------------------- Copernicus CAMS air quality and UV (via Open-Meteo)
camsf = os.path.join(SANDBOX, 'cams', 'cams_daily.csv')
if os.path.exists(camsf):
    dataset(id='cams', title='Copernicus CAMS air quality and UV index, 53 towns, daily', publisher='Copernicus Atmosphere Monitoring Service (ECMWF)',
            intermediary='Open-Meteo air-quality API', licence='CC BY 4.0. Generated using Copernicus Atmosphere Monitoring Service information',
            source_url='https://open-meteo.com/en/docs/air-quality-api', source_commit='', stage='sandbox', catalog_page='',
            note='Model output (CAMS global, about 40 km grid), not measurements. One point per town.')
    cm = pd.read_csv(camsf)
    cm.to_sql('air_quality_daily', con, index=False)
    cm['m'] = cm.day.str[:7]
    for col, vid, nm, unit in [('pm2_5', 'cams_pm25', 'PM2.5 (CAMS model, monthly mean)', 'ug/m3'), ('pm10', 'cams_pm10', 'PM10 (CAMS model, monthly mean)', 'ug/m3'),
                               ('no2', 'cams_no2', 'NO2 at ground (CAMS model, monthly mean)', 'ug/m3'), ('o3', 'cams_o3', 'Ozone (CAMS model, monthly mean)', 'ug/m3'),
                               ('uv_max', 'uv_index', 'UV index, daily peak (CAMS, monthly mean)', 'index')]:
        var(vid, nm, unit, nm + ', from daily values', 'cams', 'city')
        for (c_, m_), v_ in cm.groupby(['code', 'm'])[col].mean().items():
            put(c_, vid, m_, round(v_, 2))

# ---------------------------------------------------------------- organisations (StartupPulse)
dataset(id='startuppulse', title='StartupPulse organisations, placed by barangay', publisher='BUILD, Ateneo (StartupPulse)',
        intermediary='', licence='CC BY 4.0', source_url='https://github.com/jilagan/startuppulse', source_commit='',
        stage='sandbox', catalog_page='d/startuppulse-places/index.html', note='Funding is as reported in public news')
sp = pd.read_csv(os.path.join(DATA, 'startuppulse_places.csv'), dtype={'psgc_city_municipality': str, 'psgc_barangay': str})
sp['psgc_city_municipality'] = sp.psgc_city_municipality.map(cityof)
sp[['org_id', 'name', 'types', 'sectors', 'rounds', 'funding_usd_reported', 'psgc_barangay', 'psgc_city_municipality',
    'barangay', 'city_municipality', 'level', 'lat', 'lng']].to_sql('organisation', con, index=False)
var('organisations', 'Organisations (StartupPulse)', 'organisations', 'Startups, investors and tech firms placed in the place', 'startuppulse', 'city+')
var('startups', 'Startups (StartupPulse)', 'organisations', 'Organisations typed Startup', 'startuppulse', 'city+')
sp['prov'] = sp.psgc_city_municipality.str[:7]
sp['reg'] = sp.psgc_city_municipality.str[:4]
sp['is_startup'] = sp.types.fillna('').str.contains('Startup')
for lvl in ['psgc_city_municipality', 'prov', 'reg']:
    g = sp.dropna(subset=[lvl]).groupby(lvl).agg(n=('org_id', 'count'), s=('is_startup', 'sum'))
    for p, r in g.iterrows():
        put(p, 'organisations', 2026, r.n)
        put(p, 'startups', 2026, r.s)

# ---------------------------------------------------------------- schools (NCR)
dataset(id='ncr-schools', title='NCR school directory (merged)', publisher='Department of Education',
        intermediary='BUILD merge of DepEd lists', licence='Public government data', source_url='', source_commit='',
        stage='sandbox', catalog_page='d/ncr-school-directory/index.html', note='3,071 schools; 809 without school ID')
sc = pd.read_csv(os.path.join(DATA, 'ncr_school_directory.csv'), dtype=str)
sc[['school_id', 'name', 'city', 'grade_level', 'latitude', 'longitude']].to_sql('school', con, index=False)

# ---------------------------------------------------------------- budget (BetterGov open-budget-data)
dataset(id='bettergov-budget', title='National budget (GAA and NEP) line items', publisher='Department of Budget and Management',
        intermediary='BetterGov.PH (open-budget-data)', licence='CC0 1.0', source_url='https://github.com/bettergovph/open-budget-data',
        source_commit='db1b6c2', stage='sandbox', catalog_page='d/national-budget/index.html',
        note='Amounts in thousand PHP in the source; stored here in PHP')
parts = []
for f in sorted(glob.glob(os.path.join(DATA, 'budget_*_20*.csv.gz'))):
    b = pd.read_csv(f, dtype=str, usecols=['fiscal_year', 'budget_type', 'department', 'org_name', 'region_code', 'region',
                                            'object_name', 'amount_thousand_php', 'row_kind'])
    b = b[b.row_kind == 'line item']
    b['amount'] = pd.to_numeric(b.amount_thousand_php, errors='coerce') * 1000
    parts.append(b.groupby(['fiscal_year', 'budget_type', 'department', 'region_code', 'region'], dropna=False)
                 .amount.sum().reset_index())
bud = pd.concat(parts)
bud['fiscal_year'] = bud.fiscal_year.astype(int)
bud['source'] = 'BetterGov.PH open-budget-data'
# GAA straight from DBM's own spreadsheets when present (FY2020-2026); BetterGov's GAA rows stay out, its NEP rows stay in
dbmf = os.path.join(SANDBOX, 'dbm', 'dbm_gaa.csv.gz')
dbm_note = None
if os.path.exists(dbmf):
    dg = pd.read_csv(dbmf, dtype={'department_code': str, 'region_code': str})
    files = json.load(open(os.path.join(SANDBOX, 'dbm', 'dbm_gaa_files.json')))
    regname = dict(bud.dropna(subset=['region_code']).drop_duplicates('region_code')[['region_code', 'region']].values)
    regname['00'] = 'Nationwide / central office (no region tag)'
    dg['region'] = dg.region_code.map(regname)
    dg['budget_type'] = 'GAA'
    dg['source'] = 'DBM GAA spreadsheet'
    bg_gaa = bud[bud.budget_type == 'GAA'].groupby('fiscal_year').amount.sum()
    dbm_tot = dg.groupby('fiscal_year').amount_php.sum()
    dbm_note = {int(y): (float(dbm_tot[y]), float(bg_gaa.get(y, 0))) for y in dbm_tot.index}
    bud = pd.concat([bud[bud.budget_type != 'GAA'],
                     dg.rename(columns={'amount_php': 'amount'})[['fiscal_year', 'budget_type', 'department', 'agency', 'region_code', 'region', 'expense_class', 'amount', 'source']]])
    dataset(id='dbm-gaa', title='General Appropriations Act, FY2020-2026 (DBM spreadsheets)', publisher='Department of Budget and Management',
            intermediary='', licence='Government work, no copyright (RA 8293 s.176)', source_url='https://www.dbm.gov.ph/index.php/budget-documents-archives',
            source_commit='', stage='sandbox', catalog_page='',
            note='Amounts in thousand PHP in the source; stored in PHP. Totals equal the enacted GAA each year.',
            original={'publisher': 'Department of Budget and Management', 'url': 'https://www.dbm.gov.ph/index.php/budget-documents-archives',
                      'documents': len(files), 'verified': sum(f['match'] for f in files), 'checked': '2026-12-16',
                      'text': f"Read directly from {len(files)} DBM GAA spreadsheets (" + ', '.join(f['file'] for f in files) + "), each matched by SHA-256 to the file on dbm.gov.ph."})
bud.to_sql('budget', con, index=False)
var('budget_gaa', 'National budget allotted to the region (GAA)', 'PHP', 'GAA line items tagged to the region', 'dbm-gaa' if dbm_note else 'bettergov-budget', 'region')
reg_map = {}
for code, name in cur.execute("SELECT code,name FROM place WHERE type='region'"):
    reg_map[norm(name)] = code
for (y, rc, rn), v in bud[bud.budget_type == 'GAA'].groupby(['fiscal_year', 'region_code', 'region']).amount.sum().items():
    code = 'PH' + str(rc).zfill(2) if str(rc).isdigit() else None
    if code in {r for r in reg_map.values()}:
        put(code, 'budget_gaa', y, v)

# ---------------------------------------------------------------- COA LGU audits (BetterGov audits)
audits = os.path.join(BG, 'audits')
dataset(id='bettergov-coa-lgu', title='COA annual financial reports of LGUs, 2002-2025', publisher='Commission on Audit',
        intermediary='BetterGov.PH (coa-audits)', licence='MIT', source_url='https://github.com/bettergovph/coa-audits',
        source_commit=commit_of(audits), stage='sandbox', catalog_page='d/bettergov-coa-audits/index.html', note='Per-LGU financials, opinions and finding amounts')
rows_fin, rows_op = [], []
by_name = defaultdict(set)
for code, name, prov in cur.execute("SELECT c.code, c.name, p.name FROM place c JOIN place p ON p.code=c.parent WHERE c.type='city'"):
    by_name[(norm(name), norm(prov))].add(code)
    by_name[(norm(name), '')].add(code)
unmatched = 0
for f in sorted(glob.glob(os.path.join(audits, 'web/public/data/regions/*.json'))):
    d = json.load(open(f))
    for slug, l in d['lgus'].items():
        m = l['meta']
        ps = (m.get('psgc') or '')
        code = None
        if m['type'] in ('city', 'municipality'):
            code = 'PH' + ps[:7]
            if code not in city_codes:
                code = None
        elif m['type'] == 'province':
            code = 'PH' + ps[:5]
            if code not in prov_codes:
                code = None
        if code is None and m['type'] in ('city', 'municipality'):
            hit = by_name.get((norm(m['name']), norm(m.get('province')))) or by_name.get((norm(m['name']), ''))
            if hit and len(hit) == 1:
                code = next(iter(hit))
                JOIN_FLAGS.append(('bettergov-coa-lgu', f"{m['name']}, {m.get('province') or ''}", code, 'name+province', 0.9))
        if code is None:
            unmatched += 1
        for x in l.get('financials', []):
            rows_fin.append((slug, m['name'], m['type'], m.get('region'), code, x['fy'], x.get('assets'), x.get('liabilities'),
                             x.get('revenue'), x.get('expenses'), x.get('surplus'), x.get('cashEnd'), x.get('sourceFile'), x.get('sourcePage')))
        for x in l.get('opinions', []):
            rows_op.append((slug, m['name'], m['type'], code, x['fy'], x.get('opinion')))
cur.execute('CREATE TABLE lgu_finance(lgu_slug TEXT, lgu_name TEXT, lgu_type TEXT, coa_region TEXT, place TEXT, year INTEGER, '
            'assets REAL, liabilities REAL, revenue REAL, expenses REAL, surplus REAL, cash_end REAL, source_file TEXT, source_page INTEGER)')
cur.executemany('INSERT INTO lgu_finance VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)', rows_fin)
cur.execute('CREATE TABLE lgu_audit_opinion(lgu_slug TEXT, lgu_name TEXT, lgu_type TEXT, place TEXT, year INTEGER, opinion TEXT)')
cur.executemany('INSERT INTO lgu_audit_opinion VALUES (?,?,?,?,?,?)', rows_op)
for v, lab in [('revenue', 'LGU revenue'), ('expenses', 'LGU expenses'), ('assets', 'LGU assets')]:
    var(f'lgu_{v}', lab, 'PHP', f'{lab} from COA annual financial reports', 'bettergov-coa-lgu', 'city, province')
for r in rows_fin:
    if r[4]:
        put(r[4], 'lgu_revenue', r[5], r[8])
        put(r[4], 'lgu_expenses', r[5], r[9])
        put(r[4], 'lgu_assets', r[5], r[6])
fnd = []
for f in sorted(glob.glob(os.path.join(audits, 'web/public/data/findings/*.json'))):
    d = json.load(open(f))
    for slug, years in d.items():
        for y, items in years.items():
            fnd.append((slug, int(y), len(items), sum((i.get('amt') or 0) for i in items)))
cur.execute('CREATE TABLE lgu_audit_findings(lgu_slug TEXT, year INTEGER, findings INTEGER, amount_php REAL)')
cur.executemany('INSERT INTO lgu_audit_findings VALUES (?,?,?,?)', fnd)
var('audit_findings', 'COA audit findings', 'findings', 'Number of audit findings in the LGU annual audit', 'bettergov-coa-lgu', 'city, province')
slug2code = {r[0]: r[4] for r in rows_fin if r[4]}
for slug, y, k, a in fnd:
    if slug in slug2code:
        put(slug2code[slug], 'audit_findings', y, k)

# ---------------------------------------------------------------- salaries (BetterGov salaries): agency aggregates only
sal = os.path.join(BG, 'salaries')
dataset(id='bettergov-salaries', title='Salaries of officials (COA ROSA), agency totals', publisher='Commission on Audit',
        intermediary='BetterGov.PH (salaries)', licence='MIT', source_url='https://github.com/bettergovph/salaries',
        source_commit=commit_of(sal), stage='sandbox', catalog_page='d/bettergov-salaries/index.html',
        note='Only agency-by-year totals are loaded. Names of officials are left out.')
rows = []
for a in json.load(open(os.path.join(sal, 'public/data/departments.json'))):
    for y, cnt, tot, avg in a.get('series', []):
        rows.append((a['agency'], a.get('sector'), a.get('region') or None, y, cnt, tot, avg))
cur.execute('CREATE TABLE salary_agency_year(agency TEXT, sector TEXT, region TEXT, year INTEGER, officials INTEGER, total_pay_php REAL, avg_pay_php REAL)')
cur.executemany('INSERT INTO salary_agency_year VALUES (?,?,?,?,?,?,?)', rows)

# ---------------------------------------------------------------- congress (BetterGov open-congress-data)
cong = os.path.join(BG, 'open-congress-data')
dataset(id='bettergov-congress', title='Bills filed in Congress', publisher='Senate and House of Representatives',
        intermediary='BetterGov.PH (open-congress-data)', licence='CC0 1.0', source_url='https://github.com/bettergovph/open-congress-data',
        source_commit=commit_of(cong), stage='sandbox', catalog_page='d/bettergov-open-congress/index.html', note='Bill title, date filed, chamber, congress')


def read_bill(f):
    try:
        d = tomllib.load(open(f, 'rb'))
    except Exception:
        return None
    m = d.get('meta', {})
    if d.get('type') != 'bill':
        return None
    subj = m.get('subjects') or []
    u = (m.get('download_url_sources') or [''])[0]
    hdoc = 1 if u.startswith('https://docs.congress.hrep.online/legisdocs/') else 0
    return (d.get('subtype'), m.get('congress'), m.get('bill_number'), (m.get('title') or m.get('congress_website_title') or m.get('long_title') or '')[:120],
            m.get('date_filed'), m.get('scope'), '; '.join(subj)[:100] if isinstance(subj, list) else '', hdoc)


bill_files = glob.glob(os.path.join(cong, 'data/document/*/*/*.toml'))
with ProcessPoolExecutor() as ex:
    bills = [b for b in ex.map(read_bill, bill_files, chunksize=500) if b]
cur.execute('CREATE TABLE bill(chamber TEXT, congress INTEGER, number INTEGER, title TEXT, date_filed TEXT, scope TEXT, subjects TEXT, house_doc INTEGER)')
cur.executemany('INSERT INTO bill VALUES (?,?,?,?,?,?,?,?)', bills)
# the chamber's own page or document for each bill, built from the patterns open-congress-data records (Senate permalink; House legisdocs PDF where one exists)
cur.execute("""CREATE VIEW v_bill_source AS SELECT chamber, congress, number, title,
  CASE WHEN chamber = 'SB' THEN 'https://web.senate.gov.ph/lis/bill_res.aspx?congress=' || congress || '&q=SBN-' || number
       WHEN house_doc = 1 THEN 'https://docs.congress.hrep.online/legisdocs/basic_' || congress || '/HB' || printf('%05d', number) || '.pdf' END AS source_url
  FROM bill""")

# ---------------------------------------------------------------- elections (COMELEC via OpenHalalan): town aggregates only, no names
HAL = os.path.join(os.path.dirname(os.path.abspath(BG)), 'halalan')
elec_note = None
if os.path.exists(os.path.join(HAL, 'winners.csv')):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from place_match import Matcher
    M = Matcher(cur.execute("SELECT c.code,c.name,p.name,c.region FROM place c JOIN place p ON p.code=c.parent WHERE c.type='city'").fetchall())
    dataset(id='comelec-openhalalan', title='Local election results 2001-2025 (town aggregates)', publisher='Commission on Elections (COMELEC)',
            intermediary='OpenHalalan (R. Leung), Zenodo doi:10.5281/zenodo.17783099', licence='ODbL 1.0',
            source_url='https://github.com/RobertRLeung/OpenHalalan', source_commit=commit_of(os.path.join(os.path.dirname(os.path.abspath(BG)), 'bg2', 'OpenHalalan')),
            stage='sandbox', catalog_page='', note='Built from OpenHalalan release data-latest (raw COMELEC scrapes). Only town-level counts and shares enter the layer; no candidate names.')
    LOCAL = {'MAYOR', 'VICE MAYOR', 'COUNCILOR'}
    w = pd.read_csv(os.path.join(HAL, 'winners.csv'), low_memory=False, usecols=['Last Name', 'Position', 'Year', 'Province', 'City', 'Sex'])
    w = w[w.Position.isin(LOCAL) & w.City.notna()]
    keys = w[['Province', 'City']].drop_duplicates()
    how = [M.match_how(p_, c_) for p_, c_ in keys.itertuples(index=False)]
    keys['code'] = [h_[0] for h_ in how]
    for (p_, c_), (cd, mth, cf) in zip(keys[['Province', 'City']].itertuples(index=False), how):
        if mth != 'exact':
            JOIN_FLAGS.append(('comelec-openhalalan', f'{c_}, {p_}', cd, mth, cf))
    join('comelec-openhalalan', 'COMELEC province + town name', 'city', 'name: exact, spelling fix, prefix, fuzzy in province',
         sum(h_[0] is not None for h_ in how), len(how),
         ', '.join(f'{k} {v}' for k, v in sorted(Counter(h_[1] for h_ in how).items())))
    w = w.merge(keys, on=['Province', 'City'])
    elec_unmatched = int(keys.code.isna().sum()); elec_towns = int(keys.code.notna().sum())
    w = w[w.code.notna()]
    # one COMELEC town per PSGC code and year; if two spellings land on one code in a year, keep the larger
    sizes = w.groupby(['code', 'Year', 'Province', 'City']).size().reset_index(name='n').sort_values('n')
    keep = sizes.drop_duplicates(['code', 'Year'], keep='last')[['code', 'Year', 'Province', 'City']]
    elec_collide = len(sizes) - len(keep)
    w = w.merge(keep, on=['code', 'Year', 'Province', 'City'])
    var('local_winners_women_share', 'Women among elected local officials', '%', 'Share of mayor, vice mayor and councilor seats won by women (sex as recorded by OpenHalalan). Provinces and regions: weighted by seats.', 'comelec-openhalalan', 'city, province, region')
    var('local_seats_shared_surname', 'Local seats held by a shared surname', '%', 'Share of the town\'s mayor, vice mayor and councilor seats won by someone whose last name another winner in the same town and election also has. A rough dynasty measure; computed without publishing names. Provinces and regions: weighted by seats.', 'comelec-openhalalan', 'city, province, region')
    for (code, yr), g in w.groupby(['code', 'Year']):
        sx = g.Sex.dropna()
        if len(sx) >= 5:
            put(code, 'local_winners_women_share', yr, round(100 * (sx == 'F').mean(), 1))
        ln = g['Last Name'].fillna('').str.upper().str.strip()
        ln = ln[ln != '']
        if len(ln) >= 5:
            cnt = ln.map(ln.value_counts())
            put(code, 'local_seats_shared_surname', yr, round(100 * (cnt > 1).mean(), 1))
    v = pd.read_csv(os.path.join(HAL, 'votes.csv.gz'), low_memory=False, usecols=['year', 'province', 'city', 'position', 'votes'])
    v = v[(v.position == 'MAYOR') & v.city.notna() & (v.year >= 2010)]
    vk = v[['province', 'city']].drop_duplicates()
    vk['code'] = [M.match(p_, c_) for p_, c_ in vk.itertuples(index=False)]
    v = v.merge(vk, on=['province', 'city'])
    v = v[v.code.notna()]
    vs = v.groupby(['code', 'year', 'province', 'city']).votes.sum().reset_index().sort_values('votes').drop_duplicates(['code', 'year'], keep='last')
    v = v.merge(vs[['code', 'year', 'province', 'city']], on=['code', 'year', 'province', 'city'])
    var('mayor_candidates', 'Candidates for mayor', 'candidates', 'Number of mayoral candidates with votes recorded. Provinces and regions: average per town.', 'comelec-openhalalan', 'city, province, region')
    var('mayor_votes', 'Votes cast for mayor', 'votes', 'Total votes for all mayoral candidates (a turnout proxy). 2013 is partial in the source. Provinces and regions: sum of towns.', 'comelec-openhalalan', 'city, province, region')
    var('mayor_margin_pts', 'Winning margin for mayor', 'percentage points', 'Winner\'s vote share minus the runner-up\'s; 100 when unopposed. Provinces and regions: average per town.', 'comelec-openhalalan', 'city, province, region')
    for (code, yr), g in v.groupby(['code', 'year']):
        vv = sorted(g.votes.fillna(0).astype(float), reverse=True)
        tot = sum(vv)
        if tot <= 0:
            continue
        put(code, 'mayor_candidates', yr, len(vv))
        put(code, 'mayor_votes', yr, tot)
        put(code, 'mayor_margin_pts', yr, round(100 * (vv[0] - (vv[1] if len(vv) > 1 else 0)) / tot, 1))
    # province and region roll-ups: shares weighted by seats, votes summed, candidates and margins averaged over towns
    parent = dict(cur.execute("SELECT code, parent FROM place WHERE type='city'").fetchall())
    seats = w.groupby(['code', 'Year']).size().to_dict()
    roll = defaultdict(lambda: defaultdict(list))
    for (pl, vid, per, val) in obs:
        if vid in ('local_winners_women_share', 'local_seats_shared_surname', 'mayor_candidates', 'mayor_votes', 'mayor_margin_pts') and pl in parent:
            wt = seats.get((pl, int(per)), 1) if vid.startswith('local_') else 1
            for up in (parent[pl], parent[pl][:4]):
                roll[(up, vid, per)]['v'].append((val, wt))
    for (up, vid, per), d in roll.items():
        vals = d['v']
        if vid == 'mayor_votes':
            put(up, vid, per, sum(x for x, _ in vals))
        else:
            put(up, vid, per, round(sum(x * k for x, k in vals) / sum(k for _, k in vals), 1))
    elec_note = (elec_towns, elec_unmatched, elec_collide)

# ---------------------------------------------------------------- observations, variables, views
# national totals from region rows: sums for counts and money, test-weighted means for speeds
regions = {r[0] for r in cur.execute("SELECT code FROM place WHERE type='region'")}
agg = defaultdict(float)
tests = {}
for p, v, per, val in obs:
    if p in regions and v in ('flood_cost', 'flood_projects', 'organisations', 'startups', 'fixed_tests', 'mobile_tests', 'budget_gaa'):
        agg[(v, per)] += val
    if p in regions and v.endswith('_tests'):
        tests[(p, v[:-6], per)] = val
for p, v, per, val in obs:
    if p in regions and v.endswith('_download_mbps'):
        k = v.replace('_download_mbps', '')
        t = tests.get((p, k, per), 0)
        agg[(v + '#w', per)] += val * t
        agg[(v + '#t', per)] += t
for (v, per), val in list(agg.items()):
    if v.endswith('#w'):
        t = agg[(v[:-2] + '#t', per)]
        if t:
            put('PH', v[:-2], per, round(val / t, 2))
    elif not v.endswith('#t'):
        put('PH', v, per, val)
cur.executemany('INSERT INTO observation VALUES (?,?,?,?)', obs)
for v in VARS.values():
    ps = [r[0] for r in cur.execute('SELECT DISTINCT period FROM observation WHERE variable=? ORDER BY period', (v['id'],))]
    v['periods'] = f'{ps[0]}..{ps[-1]} ({len(ps)})' if ps else ''
    cur.execute('INSERT INTO variable VALUES (:id,:name,:unit,:description,:dataset,:level,:periods)', v)
for d in DATASETS:
    cur.execute('INSERT INTO dataset VALUES (:id,:title,:publisher,:intermediary,:licence,:source_url,:source_commit,:stage,:catalog_page,:note)', d)

cur.executescript('''
CREATE INDEX ix_obs ON observation(variable, place, period);
CREATE INDEX ix_place_parent ON place(parent);
CREATE INDEX ix_place_type ON place(type);
CREATE INDEX ix_alias ON place_alias(alias);
CREATE INDEX ix_flood_city ON flood_project(psgc_city_municipality);
CREATE INDEX ix_fin ON lgu_finance(place, year);
CREATE VIEW v_city AS SELECT c.code, c.name AS city, p.name AS province, r.name AS region, c.population_2020
  FROM place c JOIN place p ON p.code=c.parent JOIN place r ON r.code=c.region WHERE c.type='city';
CREATE VIEW v_province AS SELECT p.code, p.name AS province, r.name AS region, p.population_2020
  FROM place p JOIN place r ON r.code=p.region WHERE p.type='province';
CREATE VIEW v_obs AS SELECT o.place, pl.name AS place_name, pl.type AS place_type, o.variable, v.name AS variable_name,
  v.unit, o.period, o.value FROM observation o JOIN place pl ON pl.code=o.place JOIN variable v ON v.id=o.variable;
''')
con.commit()

# ---------------------------------------------------------------- original agency documents (source trace)
TRACE = '/mnt/project-files/ph-data-commons/source-trace/coa_pdfs.csv'
chk_trace = None
if os.path.exists(TRACE):
    tr = pd.read_csv(TRACE, dtype=str)
    cur.execute('CREATE TABLE source_document(filename TEXT, kind TEXT, scope TEXT, year INTEGER, title TEXT, publisher TEXT, '
                'url TEXT, sha256 TEXT, intermediary_sha256 TEXT, match TEXT, pages INTEGER, checked_at TEXT)')
    cur.executemany('INSERT INTO source_document VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                    [(r.filename, r.kind, r.scope, int(r.year), r.title, 'Commission on Audit', r.coa_pdf_url, r.coa_sha256, r.bettergov_sha256,
                      r.match, int(r.pages), r.checked_at) for r in tr.itertuples()])
    day = str(tr.checked_at.dropna().max())[:10]
    for d in DATASETS:
        if d['id'] in ('bettergov-coa-lgu', 'bettergov-salaries'):
            sub = tr[tr.kind == ('AFR' if d['id'] == 'bettergov-coa-lgu' else 'ROSA')]
            nv = int((sub.match == 'yes').sum())
            d['original'] = {'publisher': 'Commission on Audit', 'url': sub.coa_page.iloc[0], 'documents': int(len(sub)), 'verified': nv, 'checked': day,
                             'text': f"{nv} of {len(sub)} COA PDFs fetched from coa.gov.ph on {day} are byte-identical to BetterGov's copies (SHA-256)."}
    chk_trace = (int((tr.match == 'yes').sum()), len(tr))
    con.commit()

# ---------------------------------------------------------------- PSIC 2019 (PSA)
psf = os.path.join(DATA, 'psic_2019.csv')
if os.path.exists(psf):
    ps = pd.read_csv(psf, dtype=str)
    ps = ps.rename(columns={'group': 'grp', 'class': 'cls'})
    ps[['code', 'level', 'title', 'section', 'division', 'grp', 'cls', 'isic4', 'description', 'inclusions', 'exclusions']].to_sql('psic', con, index=False)
    dataset(id='psic-2019', title='Philippine Standard Industrial Classification 2019', publisher='Philippine Statistics Authority', intermediary='',
            licence='Open (PSA)', source_url='https://psa.gov.ph/classification/psic', source_commit='', stage='sandbox',
            catalog_page='d/psic-2019/index.html', note=f'{len(ps):,} codes: sections, divisions, groups, classes, subclasses')
    opf = os.path.join(SANDBOX, 'psic', 'org_psic.csv')
    if os.path.exists(opf):
        op = pd.read_csv(opf, dtype=str)
        op.to_sql('org_psic', con, index=False)
        dataset(id='psic-suggested', title='Suggested PSIC classes for StartupPulse and tech-firm records (machine suggestion)', publisher='PH Data Commons (BUILD)',
                intermediary='', licence='CC BY 4.0', source_url='', source_commit='', stage='sandbox', catalog_page='',
                note='Keyword (BM25) match of each record\'s name, type and sector tags against PSIC titles and descriptions. A suggestion with a confidence label, not an official code.')
    con.commit()

# ---------------------------------------------------------------- join report (intake step)
coa_all = cur.execute('SELECT COUNT(DISTINCT lgu_slug), COUNT(DISTINCT CASE WHEN place IS NOT NULL THEN lgu_slug END) FROM lgu_finance').fetchone()
join('bettergov-coa-lgu', 'COA LGU (PSGC in source, else name + province)', 'city, province', 'code, then name', coa_all[1], coa_all[0],
     'Unmatched are mostly LGUs renamed or merged before 2020')
fxa = fl.dropna(subset=['psgc_city_municipality']).copy(); fxa['code'] = fxa.psgc_city_municipality.map(cityof)
join('dpwh-flood-control', 'PSGC city code in source', 'city', 'code', fxa.code.isin(city_codes).sum(), len(fl),
     f'{len(fl) - len(fxa)} rows have no PSGC code')
org_n = cur.execute('SELECT COUNT(*), SUM(psgc_city_municipality IS NOT NULL) FROM organisation').fetchone()
join('startuppulse', 'coordinates dropped into 2023 barangay boundaries, then 2020 crosswalk', 'barangay', 'point in polygon', org_n[1] or 0, org_n[0])
bud_n = cur.execute("SELECT COUNT(*), SUM(region_code IN ('01','02','03','04','05','06','07','08','09','10','11','12','13','14','15','16','17','18','19','00')) FROM budget").fetchone()
join('dbm-gaa', 'UACS region code', 'region', 'code (00 = central office, no region)', bud_n[1] or 0, bud_n[0])
cur.execute('CREATE TABLE join_report(dataset TEXT, key TEXT, level TEXT, method TEXT, matched INTEGER, total INTEGER, rate REAL, note TEXT)')
cur.executemany('INSERT INTO join_report VALUES (:dataset,:key,:level,:method,:matched,:total,:rate,:note)', JOINS)
cur.execute('CREATE TABLE join_flag(dataset TEXT, source_key TEXT, code TEXT, method TEXT, confidence REAL)')
cur.executemany('INSERT INTO join_flag VALUES (?,?,?,?,?)', JOIN_FLAGS)
con.commit()
FLOORS = {}
ff = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'eval', 'join_floors.json')
if os.path.exists(ff):
    FLOORS = json.load(open(ff))
for j in JOINS:
    fl_ = FLOORS.get(j['dataset'])
    j['status'] = 'ok' if fl_ is None or j['rate'] is None or j['rate'] >= fl_ else 'below floor'
    j['floor'] = fl_

# ---------------------------------------------------------------- checks on the layer
checks = []


def chk(name, ok, detail):
    checks.append(dict(check=name, ok=bool(ok), detail=detail))


pop = cur.execute("SELECT value FROM observation WHERE place='PH' AND variable='population'").fetchone()[0]
chk('Population total equals census', pop == 108817812, f'{int(pop):,}')
fc = cur.execute("SELECT SUM(value) FROM observation WHERE variable='flood_cost' AND place IN (SELECT code FROM place WHERE type='city')").fetchone()[0]
fx = fl.dropna(subset=['psgc_city_municipality', 'funding_year']).copy()
fx['code'] = fx.psgc_city_municipality.map(cityof)
off = fx[~fx.code.isin(city_codes)]
src = fx.contract_cost_php.sum() - off.contract_cost_php.sum()
chk('Flood cost by city equals project rows', abs(fc - src) < 1,
    f'PHP {fc:,.0f}; {len(off)} projects (PHP {off.contract_cost_php.sum():,.0f}) sit in codes with no census town: {", ".join(sorted(off.code.unique()))}')
bt = cur.execute('SELECT COUNT(*) FROM bill').fetchone()[0]
chk('Bills loaded', bt > 100000, f'{bt:,} bills from {len(bill_files):,} files')
mf = cur.execute('SELECT COUNT(DISTINCT lgu_slug), COUNT(DISTINCT CASE WHEN place IS NOT NULL THEN lgu_slug END) FROM lgu_finance WHERE year>=2024').fetchone()
ma = cur.execute('SELECT COUNT(DISTINCT lgu_slug), COUNT(DISTINCT CASE WHEN place IS NOT NULL THEN lgu_slug END) FROM lgu_finance').fetchone()
chk('COA LGUs reporting 2024-2025 joined to PSGC places', mf[1] / mf[0] > 0.97,
    f'{mf[1]:,} of {mf[0]:,}; all years {ma[1]:,} of {ma[0]:,} (the rest are old or renamed LGUs)')
if elec_note:
    et, eu, ec = elec_note
    chk('Election towns joined to PSGC places', eu <= 25,
        f'{et:,} COMELEC town spellings matched, {eu} not (mostly the 8 BARMM Special Geographic Area towns created after the 2020 census); {ec} same-year spelling collisions dropped')
if dbm_note:
    bt = pd.read_csv(os.path.join(DATA, 'budget_totals.csv'))
    bg_full = {int(r.fiscal_year): float(r.sum_of_rows_thousand_php) * 1000 for r in bt[bt.budget_type == 'GAA'].itertuples()}
    ENACTED = {2020: 4.100e12, 2021: 4.506e12, 2022: 5.0236e12, 2023: 5.268e12, 2024: 5.7676e12, 2025: 6.3263e12, 2026: 6.7932e12}  # headline GAA totals
    chk('GAA totals from DBM spreadsheets equal the enacted totals', all(abs(dbm_note[y][0] - ENACTED[y]) / ENACTED[y] < 0.001 for y in dbm_note if y in ENACTED),
        '; '.join(f'{y}: PHP {a/1e12:.3f}T' + (f' (BetterGov file PHP {bg_full[y]/1e12:.3f}T)' if y in bg_full else ' (no BetterGov GAA file)') for y, (a, b) in sorted(dbm_note.items())) +
        '. Before 16 Dec the layer kept only rows with an agency code, which dropped Automatic and New General Appropriations; the DBM build keeps every row.')
low = [j for j in JOINS if j['status'] != 'ok']
chk('Join match rates at or above their floors (warning only, never blocks)', not low,
    '; '.join(f"{j['dataset']} {100*j['rate']:.1f}%" for j in JOINS) + (('. Below floor: ' + ', '.join(j['dataset'] for j in low)) if low else '') +
    f'. {len(JOIN_FLAGS)} non-exact matches kept in join_flag with method and confidence.')
if chk_trace:
    chk('Original COA PDFs match the intermediary copies', chk_trace[0] == chk_trace[1], f'{chk_trace[0]} of {chk_trace[1]} SHA-256 matches against coa.gov.ph')
chk('No names of officials in the layer', 'name' not in [c[1] for c in cur.execute('PRAGMA table_info(salary_agency_year)')], 'agency totals only')

# ---------------------------------------------------------------- schema for the planner
schema = {'joins': JOINS, 'tables': {}, 'variables': [dict(v) for v in VARS.values()], 'datasets': DATASETS, 'checks': checks}
for (t, typ) in cur.execute("SELECT name,type FROM sqlite_master WHERE type IN ('table','view') ORDER BY name").fetchall():
    cols = [c[1] for c in con.execute(f'PRAGMA table_info({t})')]
    n = con.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]
    schema['tables'][t] = {'kind': typ, 'columns': cols, 'rows': n}
TABLE_DATASET = {'flood_project': ['dpwh-flood-control'], 'organisation': ['startuppulse'], 'school': ['ncr-schools'],
                 'budget': ['dbm-gaa', 'bettergov-budget'], 'lgu_finance': ['bettergov-coa-lgu'], 'lgu_audit_opinion': ['bettergov-coa-lgu'],
                 'lgu_audit_findings': ['bettergov-coa-lgu'], 'source_document': ['bettergov-coa-lgu', 'bettergov-salaries'], 'psic': ['psic-2019'], 'org_psic': ['psic-suggested', 'psic-2019'], 'salary_agency_year': ['bettergov-salaries'],
                 'bill': ['bettergov-congress'], 'v_bill_source': ['bettergov-congress'], 'air_sensor_reading': ['bmm-clarity'], 'air_quality_daily': ['cams'], 'place': ['census-2020'], 'v_city': ['census-2020'], 'v_province': ['census-2020']}
schema['table_datasets'] = TABLE_DATASET
con.execute('VACUUM')
con.close()
json.dump(schema, open(os.path.join(OUT, 'schema.json'), 'w'), indent=1)
print(json.dumps(checks, indent=1))
print('observations', len(obs), 'size', os.path.getsize(DB) // 1024, 'KB', 'unmatched COA LGUs', unmatched)
