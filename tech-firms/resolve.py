"""Entity resolution for PSIA, IBPAP and AAP member lists (Dec 2026 pull),
the Feb 2026 Makati Creative Industries Drive lists, linked to StartupPulse.
Rules (merge only on high confidence; everything else is flagged, not merged):
  R1 same normalised name                                  -> merge (high)
  R2 same registrable domain AND core names equal/one is a prefix of the other -> merge (high)
  R3 same domain, names differ                             -> flag only
  R4 fuzzy name ratio >= 0.90, different/missing domain    -> flag only
  R5 same domain AND (acronym of the other name, or equal ignoring spaces/hyphens, or fuzzy >= 0.95) -> merge (high)
  Names with 'campus' keep geographic words, so campuses never merge with each other.
  StartupPulse links: same normalised name (high; medium if websites differ); same domain only
  (medium if fuzzy name >= 0.6, else low). Links never merge records.
"""
import os, json, re, sys, unicodedata, difflib, collections
RAW = '/home/user/assoc/raw'; OUT = sys.argv[1]
LEGAL = set('inc incorporated corp corporation co company ltd limited llc llp opc pte pty plc gmbh sa bv b v sas srl the'.split())
GEO = set('philippines philippine phils phil ph manila asia asian pacific apac global international rohq branch regional headquarters office center centre'.split())
GENERIC_DOMAINS = {'linkedin.com', 'google.com', 'facebook.com', 'gov.uk', 'about.google', 'bit.ly'}
SLD2 = {'com.ph','edu.ph','org.ph','net.ph','gov.ph','com.au','co.uk','com.hk','com.sg','gov.au','embassy.gov.au'}

def norm(s, drop_geo=True):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    s = s.replace('&', ' and ')
    s = re.sub(r'\(.*?\)', ' ', s)
    s = re.sub(r'[^a-z0-9 ]+', ' ', s)
    toks = [t for t in s.split() if t not in LEGAL and not (drop_geo and t in GEO)]
    return ' '.join(toks)

def regdom(site):
    if not site: return ''
    h = re.sub(r'^https?://', '', site.strip().lower()).split('/')[0].lstrip('.').removeprefix('www.')
    parts = h.split('.')
    for n in (3, 2):
        if len(parts) >= n and '.'.join(parts[-2:]) in SLD2 and n == 3: return '.'.join(parts[-3:])
    return '.'.join(parts[-2:]) if len(parts) >= 2 else h

def slug(s):
    return re.sub(r'-+', '-', re.sub(r'[^a-z0-9]+', '-', unicodedata.normalize('NFKD', s).encode('ascii','ignore').decode().lower())).strip('-')

recs = []  # each source row
def add(source, name, site, extra):
    recs.append(dict(source=source, name=name.strip(), site=(site or '').strip(), dom=regdom(site) if regdom(site) not in GENERIC_DOMAINS else '', **extra))

for l in open(f'{RAW}/psia_2026-12-15.txt'):
    if l.startswith('#') or not l.strip(): continue
    sec, site, note = (l.rstrip('\n').split('|') + [''])[:3]
    if 'link target wrong' in note:   # logo alt names the firm; PSIA page links it to another firm's site
        name = note.split(' (')[0]; site = ''
    else:
        name = note or ''
    add('psia_2026-12', name, site, dict(category=sec + ' Member', source_url='https://www.psia.org.ph/our-members', retrieved='2026-12-15', note=note))
for l in open(f'{RAW}/ibpap_2026-12-15.txt'):
    if l.startswith('#') or not l.strip(): continue
    name, site = l.rstrip('\n').split('|')
    add('ibpap_2026-12', name, site, dict(category='', source_url='https://ibpap.org/members', retrieved='2026-12-15'))
for l in open(f'{RAW}/aap_2026-12-15.txt'):
    if l.startswith('#') or not l.strip(): continue
    sec, name, site = l.rstrip('\n').split('|')
    add('aap_2026-12', name, site, dict(category=sec, source_url='https://www.aap.ph/our-members', retrieved='2026-12-15'))
feb = json.load(open('/home/user/assoc/drive/feb2026_assoc.json'))
for r in feb:
    add('makati_ci_feb2026_' + r['_tab'].lower(), r['Company Name'], r.get('Website') or '', dict(
        category=r.get('Category') or '', source_url=os.environ.get('MAKATI_CI_SHEET_URL', ''),
        retrieved='2026-02-17', prior=r))

# PSIA rows have only a domain: borrow a name from any other row with the same domain, else from the Feb PSIA list, else the domain
by_dom = collections.defaultdict(list)
for r in recs:
    if r['dom'] and r['name']: by_dom[r['dom']].append(r['name'])
for r in recs:
    if not r['name']:
        r['name'] = (by_dom.get(r['dom']) or [r['dom'] or r['site']])[0]
        r['name_from'] = 'borrowed from another list with the same domain' if r['dom'] in by_dom else 'domain only'

for i, r in enumerate(recs):
    r['i'] = i; r['n'] = norm(r['name']); r['n_geo'] = norm(r['name'], drop_geo=False)

parent = list(range(len(recs)))
def find(x):
    while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
    return x
def union(a, b): parent[find(a)] = find(b)

matchlog, flags = [], []
by_n = collections.defaultdict(list)
def key(r): return r['n_geo'] if 'campus' in r['n_geo'].split() else r['n']
for r in recs:
    if r['n']: by_n[key(r)].append(r['i'])
for n, ids in by_n.items():
    for j in ids[1:]:
        union(ids[0], j); matchlog.append(('R1', 'high', recs[ids[0]]['name'], recs[j]['name'], ''))
by_d = collections.defaultdict(list)
for r in recs:
    if r['dom']: by_d[r['dom']].append(r['i'])
def acronym(a, b):
    sa, sb = a.replace(' ', ''), b.replace(' ', '')
    if sa == sb: return True
    for x, y in ((a, b), (b, a)):
        if ' ' not in x and len(x) >= 3 and x == ''.join(t[0] for t in y.split()): return True
    return False
PLACES = set('campus city quezon makati taguig pasig manila cebu davao iloilo bacolod clark fairview dasmarinas lipa malolos sarmiento nasugbu alangilan alabang ortigas bgc mandaluyong laguna batangas cavite pampanga baguio dagupan binangonan zamboanga cubao'.split())
def core_ok(a, b):
    a, b = a.split(), b.split()
    if not a or not b: return False
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    return long_[:len(short)] == short and not (set(long_[len(short):]) & PLACES)
for d, ids in by_d.items():
    for j in ids[1:]:
        a, b = recs[ids[0]], recs[j]
        if find(a['i']) == find(b['i']): continue
        an, bn = (a['n_geo'], b['n_geo']) if 'campus' in (a['n_geo'] + ' ' + b['n_geo']).split() else (a['n'], b['n'])
        if core_ok(a['n_geo'], b['n_geo']) or core_ok(a['n'], b['n']) and 'campus' not in (a['n_geo']+' '+b['n_geo']).split():
            union(a['i'], b['i']); matchlog.append(('R2', 'high', a['name'], b['name'], d))
        elif acronym(norm(a['name']), norm(b['name'])) or acronym(a['n_geo'], b['n_geo']) or difflib.SequenceMatcher(None, an, bn).ratio() >= 0.95:
            union(a['i'], b['i']); matchlog.append(('R5', 'high', a['name'], b['name'], d))
        else:
            flags.append(('R3', 'same domain, names differ: not merged', a['name'], b['name'], d))
# R4 fuzzy across clusters
reps = {}
for r in recs: reps.setdefault(find(r['i']), r)
keys = list(reps.items())
for x in range(len(keys)):
    for y in range(x + 1, len(keys)):
        a, b = keys[x][1], keys[y][1]
        if not a['n'] or not b['n'] or find(a['i']) == find(b['i']): continue
        rt = difflib.SequenceMatcher(None, a['n'], b['n']).ratio()
        if rt >= 0.9:
            flags.append(('R4', f'fuzzy name {rt:.2f}: not merged', a['name'], b['name'], a['dom'] + ' / ' + b['dom']))

clusters = collections.defaultdict(list)
for r in recs: clusters[find(r['i'])].append(r)
pri = {'ibpap_2026-12': 0, 'aap_2026-12': 1, 'psia_2026-12': 2}
orgs, used = [], set()
for root, rs in clusters.items():
    rs.sort(key=lambda r: (pri.get(r['source'], 3), r.get('name_from') is not None, -len(r['name'])))
    best = rs[0]
    base = 'org:' + (slug(norm(best['name'], drop_geo=False)) or slug(best['dom']))
    oid = base; k = 2
    while oid in used: oid = f'{base}-{k}'; k += 1
    used.add(oid)
    orgs.append(dict(id=oid, name=best['name'], domains=sorted({r['dom'] for r in rs if r['dom']}),
        memberships=sorted({r['source'].split('_')[0].upper() for r in rs if r['source'].endswith('2026-12')}),
        aliases=[dict(source=r['source'], name=r['name'], site=r['site'], category=r['category'], source_url=r['source_url'], retrieved=r['retrieved'], **({'name_from': r['name_from']} if r.get('name_from') else {})) for r in rs],
        _prior=[r['prior'] for r in rs if r.get('prior')], _n={r['n'] for r in rs}))

# StartupPulse links (read-only)
sp = []
for l in open('/home/user/assoc/sp/companies.jsonl'):
    i = l.find('{')
    if i < 0: continue
    try: d = json.loads(l[i:])
    except Exception: continue
    data = d.get('data') or {}
    names = [data.get('name') or ''] + [a if isinstance(a, str) else (a.get('name') or '') for a in (data.get('aliases') or [])]
    sp.append(dict(id=d['id'], names=names, n={norm(x) for x in names if norm(x)}, dom=regdom(data.get('website') or '')))
links = 0; sp_flags = []
for o in orgs:
    o['links'] = []
    for s in sp:
        if o['_n'] & s['n']:
            rule, conf = ('name', 'high') if (not s['dom'] or s['dom'] in o['domains']) else ('name, different website', 'medium')
        elif s['dom'] and s['dom'] in o['domains'] and s['dom'] not in GENERIC_DOMAINS:
            rt = max(difflib.SequenceMatcher(None, a, b).ratio() for a in o['_n'] for b in (s['n'] or {''}))
            rule, conf = f'domain only (name similarity {rt:.2f})', 'medium' if rt >= 0.6 else 'low'
        else: continue
        o['links'].append(dict(db='startuppulse', id=s['id'], name=s['names'][0], rule=rule, confidence=conf))
    links += bool(o['links'])
for o in orgs: o['_n'] = sorted(o['_n'])
json.dump(dict(orgs=orgs, matchlog=matchlog, flags=flags), open(OUT, 'w'), indent=1, default=str)
src_counts = collections.Counter(r['source'] for r in recs)
print('source rows', dict(src_counts), 'total', len(recs))
print('orgs', len(orgs), 'merges', collections.Counter(m[0] for m in matchlog), 'flags', collections.Counter(f[0] for f in flags))
print('orgs in current lists', sum(1 for o in orgs if o['memberships']), 'multi-assoc', sum(1 for o in orgs if len(o['memberships']) > 1))
print('linked to StartupPulse', links, collections.Counter(l['confidence'] for o in orgs for l in o['links']))
