"""Add the query service to a built standalone site.

Run after build_site.py --standalone. Moves the catalog index to catalog.html,
writes the Ask home page and the explorer pages, copies the query layer and the
front-end code, and writes JSON per place under api/p/.

usage: build_app.py <site_dir> <semantic_dir> <towns_json>
"""
import gzip, html, json, os, shutil, sqlite3, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE, SEM, TOWNS = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
sys.argv = sys.argv[:1]
APP = SITE / 'app'
APP.mkdir(exist_ok=True)

# catalog index moves aside; its links are relative to the same folder
idx = SITE / 'index.html'
if idx.exists() and 'id="askform"' not in idx.read_text():
    shutil.move(idx, SITE / 'catalog.html')

for f in ['app.js', 'planner.js', 'psic.js', 'worker.js', 'sql-wasm.js', 'sql-wasm.wasm', 'config.js']:
    src = ROOT / 'site_src' / 'app' / f
    if src.exists():
        shutil.copy(src, APP / f)
with open(SEM / 'pdc.sqlite', 'rb') as fi, gzip.open(APP / 'pdc.sqlite.gz', 'wb', compresslevel=9) as fo:
    shutil.copyfileobj(fi, fo)
shutil.copy(SEM / 'schema.json', APP / 'schema.json')
shutil.copy(TOWNS, APP / 'towns.json')

con = sqlite3.connect(SEM / 'pdc.sqlite')
places = []
for code, name, typ, parent, pop, pname in con.execute(
        "SELECT p.code, p.name, p.type, p.parent, p.population_2020, pa.name FROM place p LEFT JOIN place pa ON pa.code=p.parent "
        "WHERE p.type IN ('country','region','province','city')"):
    places.append({'c': code, 'n': name, 't': typ, 'p': parent, 'pop': pop, 'pn': pname if typ == 'city' else None})
aliases = {}
for a, code in con.execute('SELECT alias, code FROM place_alias'):
    aliases.setdefault(a, []).append(code)
if con.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='psic'").fetchone()[0]:
    (APP / 'psic.json').write_text(json.dumps([dict(zip(('code', 'level', 'title', 'section', 'description', 'inclusions', 'exclusions'), r)) for r in
        con.execute('SELECT code, level, title, section, description, inclusions, exclusions FROM psic')], separators=(',', ':'), ensure_ascii=False))
(APP / 'places.json').write_text(json.dumps({'places': places, 'aliases': aliases}, separators=(',', ':'), ensure_ascii=False))

# JSON per place
API = SITE / 'api' / 'p'
API.mkdir(parents=True, exist_ok=True)
var = {r[0]: {'name': r[1], 'unit': r[2], 'dataset': r[3]} for r in con.execute('SELECT id,name,unit,dataset FROM variable')}
obs = {}
for p, v, per, val in con.execute('SELECT place, variable, period, value FROM observation ORDER BY place, variable, period'):
    obs.setdefault(p, {}).setdefault(v, []).append([per, val])
for pl in places:
    d = {'code': pl['c'], 'name': pl['n'], 'type': pl['t'], 'parent': pl['p'], 'population_2020': pl['pop'],
         'variables': {v: {**var[v], 'series': s} for v, s in obs.get(pl['c'], {}).items()},
         'licence_note': 'Each variable keeps its source licence; see /app/schema.json datasets.'}
    (API / f"{pl['c']}.json").write_text(json.dumps(d, separators=(',', ':'), ensure_ascii=False))
(SITE / 'api' / 'places.json').write_text(json.dumps([{k: p[k] for k in ('c', 'n', 't', 'p')} for p in places], separators=(',', ':'), ensure_ascii=False))

# pages share build_site's template
sys.path.insert(0, str(ROOT / 'scripts'))
import importlib.util
spec = importlib.util.spec_from_file_location('tmpl', ROOT / 'scripts' / 'page_shell.py')
tmpl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tmpl)

SCRIPTS = '<script src="app/config.js"></script><script src="app/planner.js"></script><script src="app/psic.js"></script><script src="app/app.js" defer></script>'
nvars = con.execute('SELECT COUNT(*) FROM variable').fetchone()[0]
nobs = con.execute('SELECT COUNT(*) FROM observation').fetchone()[0]
nds = con.execute('SELECT COUNT(*) FROM dataset').fetchone()[0]
nbg = con.execute("SELECT COUNT(*) FROM dataset WHERE intermediary LIKE 'BetterGov%'").fetchone()[0]

PAGES = {
    'index.html': ('home', 'PH Data Commons: ask Philippine public data', f'''
<section class="askhead">
  <h1>Ask Philippine public data</h1>
  <p class="sub">{nds} datasets joined by place and year, {nbg} of them from BetterGov.PH. Each answer shows its SQL and its sources.</p>
  <form id="askform" class="askform" autocomplete="off">
    <input id="q" name="q" type="search" placeholder="e.g. flood-control cost per person by province, 2024" aria-label="Your question">
    <button class="btn" type="submit">Ask</button>
  </form>
  <div id="examples" class="chips"></div>
  <p class="note" id="plannerNote"></p>
</section>
<div id="answer"></div>
<section class="strip">
  <a href="map.html"><b>Map</b><span>Any variable by town, province or region</span></a>
  <a href="timeline.html"><b>Timeline</b><span>One variable, several places, over time</span></a>
  <a href="places.html"><b>Places</b><span>1,6xx towns, 8x provinces, 17 regions</span></a>
  <a href="classify.html"><b>Classify</b><span>Suggest a PSIC industry code for a business</span></a>
  <a href="gallery.html"><b>Gallery</b><span>Saved charts you can mix into one</span></a>
  <a href="dashboard.html"><b>Dashboard</b><span>Pinned answers, shareable by link</span></a>
  <a href="catalog.html"><b>Datasets</b><span>Sources, checks, stages, downloads</span></a>
  <a href="data.html"><b>API</b><span>{nvars} variables, {nobs:,} values, SQLite file</span></a>
</section>'''),
    'dashboard.html': ('dashboard', 'Dashboard · PH Data Commons', '''
<h1 class="pt">Dashboard</h1><p class="note" id="dashnote"></p><div id="dashbar" class="dashbar"></div><div id="dash"></div>'''),
    'gallery.html': ('gallery', 'Gallery · PH Data Commons', '''
<h1 class="pt">Gallery</h1>
<p class="note">Saved charts. Pick two to four and mix them into one: place charts join on the place (first chart sets the places), time series share one axis, and category charts join on the category. Every mix is a new SQL query you can read, save back here, re-mix and share by link.</p>
<div id="galbar" class="dashbar galbar"></div>
<div id="mixout"></div>
<h2>Your saved charts</h2><p class="meta">Kept in this browser. Share one by its link.</p><div id="galmine" class="gallery"></div>
<h2>Starter gallery</h2><div id="galseeds" class="gallery"></div>'''),
    'classify.html': ('classify', 'Classify a business (PSIC) · PH Data Commons', '''
<h1 class="pt">Classify a business</h1>
<p class="note">Describe what a business does. The page suggests PSIC 2019 classes from PSA's own titles, descriptions and inclusions, with the code path, a confidence note and what the class excludes. It runs in your browser. Suggestions are not official codes.</p>
<form id="cform" class="askform" autocomplete="off"><input id="ct" type="search" placeholder="e.g. fiber broadband provider using wired lines" aria-label="Business description"><button class="btn" type="submit">Suggest</button></form>
<div id="cex" class="chips"></div><div id="cout"></div>
<p class="meta">Tested on 24 tuning cases and 16 held-out cases; scores are on the <a href="eval.html">Eval</a> page. StartupPulse and tech-firm records carry suggestions too: ask "firms by PSIC class".</p>'''),
    'place.html': ('place', 'Place · PH Data Commons', '<div id="place" class="placepage"></div>'),
    'places.html': ('places', 'Places · PH Data Commons', '''
<h1 class="pt">Places</h1><p class="note">Regions, provinces, cities and municipalities, by PSGC. Each place page lists every value the commons holds for it.</p>
<input id="pq" class="search" type="search" placeholder="Find a place"><ul id="plist" class="plist"></ul>'''),
    'map.html': ('map', 'Map · PH Data Commons', '''
<h1 class="pt">Map explorer</h1>
<div class="controls"><label>Variable <select id="mvar"></select></label>
<label>Level <select id="mlvl"><option value="city">Cities and municipalities</option><option value="province">Provinces</option><option value="region">Regions</option></select></label>
<label>Period <select id="mper"></select></label></div><div id="mapout"></div>'''),
    'timeline.html': ('timeline', 'Timeline · PH Data Commons', '''
<h1 class="pt">Timeline explorer</h1>
<div class="controls"><label>Variable <select id="tvar"></select></label>
<label>Add a place <input id="tplaces" list="tplist" placeholder="Type a place name"><datalist id="tplist"></datalist></label></div>
<div id="tchips" class="chips"></div><div id="tout"></div>'''),
    'data.html': ('data', 'API and data · PH Data Commons', f'''
<h1 class="pt">API and data</h1>
<p class="note">Everything here is static and needs no key. The query layer is one SQLite file; open it in any SQLite tool.</p>
<ul class="apilist">
<li><a href="app/pdc.sqlite.gz">app/pdc.sqlite.gz</a> The whole query layer (gzip, about 19 MB).</li>
<li><a href="app/schema.json">app/schema.json</a> Tables, columns, variables, datasets and checks.</li>
<li><a href="api/places.json">api/places.json</a> Every place with its PSGC code and parent.</li>
<li><code>api/p/&lt;code&gt;.json</code> Every value for one place, for example <a href="api/p/PH1380300.json">api/p/PH1380300.json</a> (Makati).</li>
<li><a href="manifest.json">manifest.json</a> Every download with its SHA-256.</li>
</ul>
<h2>Checks on the query layer</h2><ul id="checks" class="checks"></ul>
<h2>Datasets</h2><table class="grid"><thead><tr><th>Dataset</th><th>Publisher</th><th>Intermediary</th><th>Licence</th><th>Source commit</th><th>Stage</th></tr></thead><tbody id="dsets"></tbody></table>
<h2>Variables</h2><table class="grid"><thead><tr><th>Id</th><th>Name</th><th>Unit</th><th>Periods</th><th>Source</th></tr></thead><tbody id="vars"></tbody></table>
<h2>Tables</h2><table class="grid"><thead><tr><th>Name</th><th>Kind</th><th>Rows</th><th>Columns</th></tr></thead><tbody id="tables"></tbody></table>'''),
}
counts = con.execute("SELECT SUM(type='city'), SUM(type='province'), SUM(type='region') FROM place").fetchone()
import importlib.util as _u
_sp = _u.spec_from_file_location('eval_page', ROOT / 'scripts' / 'eval_page.py'); _ev = _u.module_from_spec(_sp); _sp.loader.exec_module(_ev)
ev = _ev.eval_page(ROOT)
if ev:
    PAGES['eval.html'] = ('eval', 'How we test the answers · PH Data Commons', ev)
for fname, (pg, title, body) in PAGES.items():
    body = body.replace('1,6xx towns, 8x provinces, 17 regions', f'{counts[0]:,} towns, {counts[1]} provinces, {counts[2]} regions')
    (SITE / fname).write_text(tmpl.shell(title, body, pg, SCRIPTS))
print('app pages written; places', len(places))
