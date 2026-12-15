"""Assemble the tech, digital and data firms dataset from resolved.json + Nominatim results.
Usage: build_dataset.py resolved.json queries.json nominatim.json photon.json outdir
Nominatim results are used where present; Photon (same OSM data) for the rest."""
import json, re, sys, csv, difflib, math, collections, unicodedata
res, qf, gf, pf, outdir = sys.argv[1:6]
d = json.load(open(res)); Q = json.load(open(qf))
def unify_nom(h):
    return dict(lat=h[0], lng=h[1], osm=h[2], cls=h[3], typ=h[4], at=h[5], rank=h[6], display=h[7], name=h[8] or '', geocoder='Nominatim (OpenStreetMap)', city=None, state=None)
def unify_ph(h):
    disp = ', '.join(x for x in [h[5], (h[6] + ' ' + h[7]).strip(), h[8], h[9], h[10], h[11], 'Philippines'] if x)
    at = {'house': 'building' if (h[5] or h[6]) else 'road', 'street': 'road', 'locality': 'suburb', 'district': 'suburb', 'city': 'city', 'county': 'city', 'state': 'state'}.get(h[4], h[4])
    return dict(lat=h[0], lng=h[1], osm={'N': 'node', 'W': 'way', 'R': 'relation'}.get(h[2][0], '') + '/' + h[2].split('/')[1], cls=h[3].split('/')[0], typ=h[3].split('/')[1],
                at=at, rank=None, display=disp, name=h[5], geocoder='Photon (Komoot), OpenStreetMap data', city=h[9], state=h[10])
G = {}
for k, v in json.load(open(gf)).items():
    if v.get('hits'): G[int(k)] = dict(v, hits=[unify_nom(h) for h in v['hits']])
for k, v in json.load(open(pf)).items():
    if int(k) in G: continue
    G[int(k)] = dict(v, hits=[unify_ph(h) for h in v['hits']]) if v.get('hits') else v
orgs = [o for o in d['orgs'] if o['memberships']]
assert len(orgs) == len(Q)
TODAY = '2026-12-15'
LEGAL = set('inc incorporated corp corporation corporations co company ltd limited llc llp opc pte pty plc gmbh sa bv sas srl the of and philippines philippine phils phil ph global'.split())
def toks(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'\(.*?\)', ' ', s.replace('&', ' and '))
    return [t for t in re.sub(r'[^a-z0-9 ]+', ' ', s).split() if t not in LEGAL]
GENERIC = {'center', 'centre', 'building', 'office', 'offices', 'group', 'branch', 'main', 'campus', 'tower', 'headquarters', 'hq', 'site'}
PLACES = set('manila makati taguig pasig quezon cebu davao iloilo bacolod baguio clark pampanga laguna cavite batangas alabang ortigas bgc mandaluyong cagayan oro naga dumaguete tarlac bulacan lipa angeles muntinlupa paranaque pasay mandaue lapu zamboanga legazpi tacloban general santos'.split())
BAD_CLASS = {'highway', 'place', 'boundary', 'natural', 'waterway', 'railway', 'route', 'landuse'}
REGIONS = ['Metro Manila', 'Calabarzon', 'Central Luzon', 'Central Visayas', 'Western Visayas', 'Eastern Visayas', 'Ilocos Region',
           'Cagayan Valley', 'Bicol Region', 'Mimaropa', 'Zamboanga Peninsula', 'Northern Mindanao', 'Davao Region', 'Soccsksargen',
           'Caraga', 'Cordillera Administrative Region', 'Bangsamoro', 'Negros Island Region']
PROV = {'Calabarzon': 'Laguna Batangas Cavite Rizal Quezon', 'Central Luzon': 'Pampanga Bulacan Tarlac Nueva_Ecija Bataan Zambales Aurora',
        'Central Visayas': 'Cebu Bohol Siquijor', 'Western Visayas': 'Iloilo Capiz Aklan Antique Guimaras', 'Negros Island Region': 'Negros_Occidental Negros_Oriental',
        'Ilocos Region': 'Ilocos_Norte Ilocos_Sur La_Union Pangasinan', 'Cagayan Valley': 'Cagayan Isabela Nueva_Vizcaya Quirino Batanes',
        'Bicol Region': 'Albay Camarines_Norte Camarines_Sur Catanduanes Masbate Sorsogon', 'Mimaropa': 'Palawan Marinduque Romblon Occidental_Mindoro Oriental_Mindoro',
        'Eastern Visayas': 'Leyte Southern_Leyte Samar Eastern_Samar Northern_Samar Biliran', 'Zamboanga Peninsula': 'Zamboanga_del_Norte Zamboanga_del_Sur Zamboanga_Sibugay',
        'Northern Mindanao': 'Misamis_Oriental Misamis_Occidental Bukidnon Lanao_del_Norte Camiguin', 'Davao Region': 'Davao_del_Sur Davao_del_Norte Davao_Oriental Davao_de_Oro Davao_Occidental',
        'Soccsksargen': 'South_Cotabato Cotabato Sultan_Kudarat Sarangani', 'Caraga': 'Agusan_del_Norte Agusan_del_Sur Surigao_del_Norte Surigao_del_Sur Dinagat_Islands',
        'Cordillera Administrative Region': 'Benguet Abra Apayao Ifugao Kalinga Mountain_Province'}
P2R = {p.replace('_', ' '): r for r, ps in PROV.items() for p in ps.split()}
def region_city(disp, city=None, state=None):
    if state:
        reg = 'NCR' if state == 'Metro Manila' else P2R.get(state, state)
        c = re.sub(r'^City of ', '', (city or '').strip())
        if c and not re.search(r'Manila District$', c):
            return reg, re.sub(r'^(Pasig|Makati|Taguig|Muntinlupa|Marikina|Valenzuela|Navotas|Malabon|Mandaluyong) City$', r'\1', c)
        disp = ', '.join(p for p in disp.split(',') if p.strip() != c)
    parts = [p.strip() for p in disp.split(',')]
    reg = next((r for r in REGIONS if r in parts), '')
    if reg == 'Metro Manila': reg = 'NCR'
    if not reg:
        pv = next((p for p in parts if p in P2R), None)
        reg = P2R.get(pv, '')
    city = ''
    skip = set(REGIONS) | set(P2R) | {'Philippines', 'Metro Manila'}
    k = len(parts) - 1
    while k >= 0 and (parts[k] in skip or re.fullmatch(r'\d{4}', parts[k]) or re.search(r'Manila District$|^Capital District$', parts[k])):
        k -= 1
    if k >= 0: city = re.sub(r'^City of ', '', parts[k])
    city = re.sub(r' (First|Second) District$| District \d+$', '', city)
    city = re.sub(r'^(Pasig|Makati|Taguig|Muntinlupa|Marikina|Valenzuela|Navotas|Malabon|Mandaluyong) City$', r'\1', city)
    return (reg or ('NCR' if state == 'Metro Manila' else P2R.get(state or '', state or ''))), city
def precision(addresstype, cls, k, mode):
    if mode == 'name': return 'building'
    at = addresstype or ''
    if at in ('building', 'office', 'amenity', 'shop', 'tourism', 'commercial', 'house', 'leisure', 'craft', 'company') or cls in ('building', 'office', 'amenity', 'shop', 'tourism'):
        return 'building'
    if at in ('road', 'street'): return 'street'
    if at in ('suburb', 'quarter', 'neighbourhood', 'city_block', 'retail', 'industrial', 'residential', 'village', 'hamlet', 'isolated_dwelling', 'square'): return 'district'
    if at in ('city', 'town', 'municipality', 'borough', 'city_district'): return 'city'
    if at in ('state', 'province', 'region', 'county'): return 'region'
    return 'district'
def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    return 6371 * 2 * math.asin(math.sqrt(math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2))
ETYPE = [(re.compile(r'universit|college|institute of technology|school|iacademy|pamantasan|academy|trainocate|informatics|ciit|acumen', re.I), 'academe'),
         (re.compile(r'association|council|chamber|foundation|stiftung|cooperative|embassy|great place to work', re.I), 'association or non-profit'),
         (re.compile(r'bangko sentral|government service insurance|gsis', re.I), 'government')]
stats = collections.Counter(); rows = []
for i, (o, q) in enumerate(zip(orgs, Q)):
    g = G.get(i) or {}
    rec = dict(id=o['id'], name=o['name'], domains=o['domains'], website=next((a['site'] for a in o['aliases'] if a['site'] and 'linkedin' not in a['site']), ''),
               memberships=[dict(association=a['source'].split('_')[0].upper(), listed_as=a['name'], category=a['category'], source_url=a['source_url'], retrieved=a['retrieved'])
                            for a in o['aliases'] if a['source'].endswith('2026-12')],
               aliases=[dict(source=a['source'], name=a['name'], **({'name_from': a['name_from']} if a.get('name_from') else {})) for a in o['aliases']],
               links=o['links'], flags=[])
    rec['entity_type'] = next((t for rx, t in ETYPE if rx.search(o['name'])), 'company')
    cats = {m['category'] for m in rec['memberships']}
    if any('Academe' in c for c in cats): rec['entity_type'] = 'academe'
    if any('GOCC' in c for c in cats) and rec['entity_type'] == 'company': rec['entity_type'] = 'association or non-profit'
    tags = set()
    for m in rec['memberships']:
        tags.add({'IBPAP': 'it-bpm', 'PSIA': 'software', 'AAP': 'analytics-ai'}[m['association']])
        if 'Startup' in m['category']: tags.add('startup')
    rec['sector_tags'] = sorted(tags)
    hit = None
    if g.get('hits'):
        if q['mode'] == 'address':
            hit = g['hits'][0]; k = g['k']
            rec['address'] = q['address']
            src = (q.get('address_src') or '').strip()
            rec['address_source'] = dict(url=rec['website'] or None, retrieved='2026-02-17', archive=None,
                kind='company website' if re.search(r'official|website', src, re.I) else ('business directory' if src else 'unknown'),
                note=f'Address collected Feb 2026 for the Makati Creative Industries mapping; source recorded there as "{src}". Not re-checked on {TODAY}.')
        else:
            base = re.sub(r'\(.*?\)', '', o['name']).split(' / ')[0]
            campus = set(toks(base.split(' - ', 1)[1])) - {'campus', 'university', 'city'} if ' - ' in base else set()
            core = toks(base)
            ok = []
            for h in g['hits']:
                ht = toks(h['name'] or h['display'].split(',')[0])
                sim = difflib.SequenceMatcher(None, ' '.join(core), ' '.join(ht)).ratio()
                if h['cls'] in BAD_CLASS: continue
                if not core or not ht: continue
                if campus and not campus <= set(ht): continue
                extra = set(ht) - set(core) - GENERIC
                if len(core) == 1:
                    good = set(core) <= set(ht) and not (extra - PLACES)
                else:
                    good = (set(core) <= set(ht) and len(extra - PLACES) <= 2) or (sim >= 0.9 and core[0] == ht[0])
                if good and (set(ht) - set(core)) & PLACES and re.search(r'chamber|association|council', o['name'], re.I): good = False
                if good:
                    h = dict(h, branch=sorted(extra & PLACES - set(toks(o['name']))))
                    ok.append(h)
            if ok:
                hit = ok[0]; k = g['k']
                far = [h for h in ok[1:] if km((float(hit['lat']), float(hit['lng'])), (float(h['lat']), float(h['lng']))) > 5]
                if hit.get('branch'): rec['flags'].append(f"GEO: matched an OpenStreetMap place named for {', '.join(hit['branch']).title()}; it may be a branch, not the head office")
                if far: rec['flags'].append(f'GEO: {len(far) + 1} OpenStreetMap places match this name; the first was used')
                rec['address'] = hit['display']
                rec['address_source'] = dict(url=f"https://www.openstreetmap.org/{hit['osm']}", retrieved=TODAY, archive=None, kind='OpenStreetMap',
                    note='Address is the OpenStreetMap place matched by name; check against the company website.')
            else:
                stats['name hits rejected'] += 1
    if hit:
        reg, city = region_city(hit['display'], hit['city'], hit['state'])
        rec.update(city=city, region=reg, country='PH', lat=round(float(hit['lat']), 6), lng=round(float(hit['lng']), 6))
        prec = precision(hit['at'], hit['cls'], k, q['mode'])
        if q['mode'] == 'address' and prec == 'building' and hit['cls'] not in ('building',):
            # a shop, bank or office returned for an address query: trust it only if its name is in the query
            # or the org's name, or the query's house number appears in the match
            hn = set(re.findall(r'\b(\d{1,4}[A-Z]?(?:-[A-Z0-9]+)?)\b', g['q'])) - set(re.findall(r'\b(\d{4})\b\s*,\s*Philippines', g['q']))
            ht = set(toks(hit['name'] or ''))
            ot = set(toks(re.sub(r'\(.*?\)', '', o['name'])))
            named = ht and (ht <= set(toks(g['q'])) or ht <= ot or (ot and ot <= ht))
            numbered = any(re.search(r'(^|, )' + re.escape(x) + r',', hit['display']) for x in hn)
            if not (named or numbered):
                prec = 'district'
                rec['flags'].append(f'GEO: placed at a nearby OpenStreetMap place ("{hit["name"]}"), not the building itself')
        rec['geo'] = dict(lat=rec['lat'], lng=rec['lng'], precision=prec, geocoder=hit['geocoder'],
                          query=g['q'], osm=hit['osm'], osm_class=f"{hit['cls']}/{hit['typ']}", place_rank=hit['rank'], geocoded_at=TODAY, license='ODbL',
                          matched=hit['display'])
        if q['mode'] == 'address' and k > 0: rec['flags'].append(f'GEO: full address not found; matched fallback query {k + 1} ("{g["q"]}")')
        stats['geocoded ' + rec['geo']['precision']] += 1
    else:
        rec.update(address=q.get('address') if q['mode'] == 'address' else None, city=None, region=None, country='PH', lat=None, lng=None, geo=None)
        if q.get('placeholder'): rec['flags'].append(f'ADDRESS: Feb 2026 list says "{q["placeholder"]}"')
        stats['not geocoded'] += 1
        if not rec.get('address_source') and rec['address']:
            rec['address_source'] = dict(url=rec['website'] or None, retrieved='2026-02-17', archive=None, kind='company website', note='From the Feb 2026 Makati Creative Industries mapping; not geocoded.')
    for f in d['flags']:
        if o['name'] in (f[2], f[3]) or any(a['name'] in (f[2], f[3]) for a in o['aliases']):
            other = f[3] if f[2] in [a['name'] for a in o['aliases']] + [o['name']] else f[2]
            rec['flags'].append(f'ER {f[0]}: possible same organisation as "{other}" ({f[1]})')
    rec['flags'] = list(dict.fromkeys(rec['flags']))
    rows.append(rec)
json.dump(dict(dataset='tech-digital-data-firms', stage='sandbox', built=TODAY, n=len(rows), stats=stats, records=rows), open(f'{outdir}/tech_firms.json', 'w'), indent=1, ensure_ascii=False)
cols = ['id', 'name', 'entity_type', 'sector_tags', 'in_ibpap', 'in_aap', 'in_psia', 'website', 'address', 'city', 'region', 'lat', 'lng', 'geo_precision', 'geocoder', 'geo_query', 'osm', 'address_source_kind', 'address_source_url', 'address_retrieved', 'startuppulse_ids', 'flags']
with open(f'{outdir}/tech_firms.csv', 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(cols)
    for r in rows:
        ms = {m['association'] for m in r['memberships']}; g = r.get('geo') or {}; s = r.get('address_source') or {}
        w.writerow([r['id'], r['name'], r['entity_type'], ';'.join(r['sector_tags']), int('IBPAP' in ms), int('AAP' in ms), int('PSIA' in ms), r['website'], r['address'] or '', r['city'] or '', r['region'] or '',
                    r['lat'] if r['lat'] is not None else '', r['lng'] if r['lng'] is not None else '', g.get('precision', ''), g.get('geocoder', ''), g.get('query', ''), g.get('osm', ''),
                    s.get('kind', ''), s.get('url') or '', s.get('retrieved', ''), ';'.join(f"{l['id']}({l['confidence']})" for l in r['links']), ' | '.join(r['flags'])])
with open(f'{outdir}/memberships.csv', 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['org_id', 'association', 'listed_as', 'category', 'source_url', 'retrieved'])
    for r in rows:
        for m in r['memberships']: w.writerow([r['id'], m['association'], m['listed_as'], m['category'], m['source_url'], m['retrieved']])
with open(f'{outdir}/entity_resolution_log.csv', 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['rule', 'decision', 'name_a', 'name_b', 'shared_domain'])
    for m in d['matchlog']: w.writerow([m[0], 'merged (' + m[1] + ')', m[2], m[3], m[4]])
    for f in d['flags']: w.writerow([f[0], f[1], f[2], f[3], f[4]])
with open(f'{outdir}/startuppulse_links.csv', 'w', newline='') as fh:
    w = csv.writer(fh); w.writerow(['org_id', 'org_name', 'startuppulse_id', 'startuppulse_name', 'rule', 'confidence'])
    for r in rows:
        for l in r['links']: w.writerow([r['id'], r['name'], l['id'], l['name'], l['rule'], l['confidence']])
print(len(rows), dict(stats), 'flags', sum(bool(r['flags']) for r in rows))
