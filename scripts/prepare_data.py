#!/usr/bin/env python3
"""Build the public CSV files for PH Data Commons from the source files.

Usage: python3 -I scripts/prepare_data.py <archive_dir> <sources_dir> <out_dir>
  archive_dir: unpacked PH-Data-Commons.zip (25 Jul 2026 archive), folder PH-Data-Commons/
  sources_dir: copies of the Case 1 and Case 2 files (crosswalk, PSIC)
  out_dir:     where the CSV and GeoJSON files and stats.json go

Reads sources only. Writes new files only.
"""
import csv, json, re, sys, collections
from pathlib import Path

import openpyxl

ARC, SRC, OUT = map(Path, sys.argv[1:4])
OUT.mkdir(parents=True, exist_ok=True)
stats = {}


def write_csv(name, rows, fields):
    with open(OUT / name, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: ('' if r.get(k) is None else r.get(k)) for k in fields})


# ---------------------------------------------------------------- census 2020
wb = openpyxl.load_workbook(ARC / 'data/datasets/2020-census-total-popn-brgy_adm4_new-pcode.xlsx', read_only=True)
it = wb['2020 CPH'].iter_rows(values_only=True)
hdr = [str(h).split('\n')[0].strip() for h in next(it)]
census = []
for r in it:
    if not any(v is not None for v in r):
        continue
    d = dict(zip(hdr, r))
    if d.get('2020 Census Popn') is None:
        # one header-like row in the source file ("City of Isabela (Not a Province)", no population)
        continue
    code = str(d['New 10 PCODE']).strip()
    if not code.startswith('PH'):
        code = 'PH' + code
    census.append({
        'pcode_2020': code,
        'barangay': d['Barangay'],
        'old_names': d.get('Bgy_Old names'),
        'city_municipality': d['Mun_City'],
        'province': d['Province'],
        'region': d['Region'],
        'urban_rural': d.get('Urban / Rural'),
        'population_2020': d['2020 Census Popn'],
    })
by_code = {c['pcode_2020']: c for c in census}
write_csv('census_2020_barangay_population.csv', census,
          ['pcode_2020', 'barangay', 'old_names', 'city_municipality', 'province', 'region', 'urban_rural', 'population_2020'])
stats['census'] = {
    'rows': len(census),
    'population_total': sum(c['population_2020'] or 0 for c in census),
    'regions': len({c['region'] for c in census}),
    'provinces': len({(c['region'], c['province']) for c in census}),
    'cities_municipalities': len({(c['province'], c['city_municipality']) for c in census}),
}

# ---------------------------------------------------------------- crosswalk
X = list(csv.DictReader(open(SRC / 'crosswalk_2020_to_2023_audited.csv', encoding='utf-8')))
uses = collections.Counter(x['PCODE_2020'] for x in X if x['PCODE_2020'])
EXPLAIN = {
    'PCODE_EXACT': 'Same 10-digit code in both years',
    'NAME_NORMALIZED': 'Matched on barangay and city name after normalizing spelling',
    'AUDIT_NAME_CITY': 'Matched on name and city in the 2026 audit (was labelled a new barangay)',
    'POST_2020_BARANGAY': 'No 2020 census record; likely created after the 2020 census',
    'AUDIT_UNRESOLVED': 'Audit could not settle the match; left without a 2020 code',
    'AUDIT_CODE_REASSIGNED': 'Code join corrected in the 2026 audit',
    'FUZZY_NAME_MATCH': 'Matched on a close but not exact name',
}
rows = []
for x in X:
    c = by_code.get(x['PCODE_2020'], {})
    rows.append({
        'pcode_2023': x['PCODE_2023'], 'barangay_2023': x['NAME_2023'], 'city_municipality_2023': x['CITY_2023'],
        'pcode_2020': x['PCODE_2020'], 'barangay_2020': c.get('barangay'), 'city_municipality_2020': c.get('city_municipality'),
        'population_2020': c.get('population_2020'),
        'match_type': x['match_type'],
        'shared_2020_code': 'yes' if x['PCODE_2020'] and uses[x['PCODE_2020']] > 1 else '',
        'audit_note': x.get('audit_change', ''),
    })
write_csv('barangay_crosswalk_2020_2023.csv', rows,
          ['pcode_2023', 'barangay_2023', 'city_municipality_2023', 'pcode_2020', 'barangay_2020',
           'city_municipality_2020', 'population_2020', 'match_type', 'shared_2020_code', 'audit_note'])
matched20 = {x['PCODE_2020'] for x in X if x['PCODE_2020']}
stats['crosswalk'] = {
    'rows': len(X),
    'match_types': dict(collections.Counter(x['match_type'] for x in X).most_common()),
    'match_type_explain': EXPLAIN,
    'rows_sharing_a_2020_code': sum(1 for r in rows if r['shared_2020_code']),
    'census_records_not_joined': sum(1 for c in census if c['pcode_2020'] not in matched20),
    'census_population_not_joined': sum(c['population_2020'] or 0 for c in census if c['pcode_2020'] not in matched20),
}

# ---------------------------------------------------------------- NCR schools
LGU = {'caloocan': 'Caloocan', 'las pinas': 'Las Piñas', 'makati': 'Makati', 'malabon': 'Malabon',
       'mandaluyong': 'Mandaluyong', 'manila': 'Manila', 'marikina': 'Marikina', 'muntinlupa': 'Muntinlupa',
       'navotas': 'Navotas', 'paranaque': 'Parañaque', 'pasay': 'Pasay', 'pasig': 'Pasig', 'pateros': 'Pateros',
       'quezon city': 'Quezon City', 'san juan': 'San Juan', 'taguig': 'Taguig', 'valenzuela': 'Valenzuela'}


def lgu(city):
    c = (city or '').lower().replace('ñ', 'n').replace('kalookan', 'caloocan')
    for k in sorted(LGU, key=len, reverse=True):
        if k in c:
            return LGU[k]
    return ''


nn = lambda s: re.sub(r'[^a-z0-9]', '', (s or '').lower())
S = json.load(open(ARC / 'data/datasets/ncr_schools_merged.json'))['data']
first = {}
out = []
for r in S:
    city = lgu(r.get('city'))
    key = (nn(r.get('name')), city)
    dup_of = ''
    if r.get('name') and key in first:
        dup_of = first[key]
    elif r.get('name'):
        first[key] = r.get('school_id')
    fallback = r.get('geocoded_method') == 'city_center_fallback'
    out.append({
        'school_id': r.get('school_id'),
        'name': (r.get('name') or '').strip(),
        'address': (r.get('address') or '').strip(),
        'barangay': (r.get('barangay') or '').title() if r.get('barangay') else '',
        'city': city,
        'city_as_listed': r.get('city'),
        'grade_level': r.get('grade_level'),
        'source_list': r.get('source'),
        'latitude': '' if fallback else r.get('latitude'),
        'longitude': '' if fallback else r.get('longitude'),
        'location_quality': 'city centre only (no point)' if fallback else ('name search' if r.get('geocoded_method') == 'name_search' else 'street'),
        'likely_duplicate_of': dup_of,
    })
# Check each point against the NCR barangay boundaries in the archive (PSA/NAMRIA, as used by the old app)
from shapely.geometry import shape, Point
from shapely.ops import unary_union
from shapely.prepared import prep
bg = json.load(open(ARC / 'data/geojson/ncr_barangays_official.geojson'))
by_city = collections.defaultdict(list)
for f in bg['features']:
    by_city[lgu(f['properties']['City'])].append(shape(f['geometry']).buffer(0))
city_poly = {k: prep(unary_union(v).buffer(0.002)) for k, v in by_city.items()}   # about 200 m of slack
for o in out:
    o['point_outside_city'] = ''
    if o['latitude'] != '' and o['city'] in city_poly:
        if not city_poly[o['city']].contains(Point(float(o['longitude']), float(o['latitude']))):
            o['point_outside_city'] = 'yes'
write_csv('ncr_school_directory.csv', out,
          ['school_id', 'name', 'address', 'barangay', 'city', 'city_as_listed', 'grade_level', 'source_list',
           'latitude', 'longitude', 'location_quality', 'point_outside_city', 'likely_duplicate_of'])
feats = [{'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [round(float(o['longitude']), 6), round(float(o['latitude']), 6)]},
          'properties': {'id': o['school_id'], 'n': o['name'], 'c': o['city'], 'd': 1 if o['likely_duplicate_of'] else 0}}
         for o in out if o['latitude'] != '' and o['longitude'] != '']
json.dump({'type': 'FeatureCollection', 'features': feats}, open(OUT / 'ncr_school_directory.geojson', 'w'), separators=(',', ':'))
stats['schools'] = {
    'rows': len(out),
    'by_source': dict(collections.Counter(o['source_list'] for o in out).most_common()),
    'by_city': dict(sorted(collections.Counter(o['city'] or '(unknown)' for o in out).items())),
    'city_spellings_in_source': len({r.get('city') for r in S}),
    'with_street_point': sum(1 for o in out if o['location_quality'] == 'street'),
    'with_name_search_point': sum(1 for o in out if o['location_quality'] == 'name search'),
    'city_centre_only': sum(1 for o in out if o['location_quality'].startswith('city centre')),
    'points_outside_city': sum(1 for o in out if o['point_outside_city']),
    'points_outside_city_by_city': dict(collections.Counter(o['city'] for o in out if o['point_outside_city']).most_common()),
    'likely_duplicates': sum(1 for o in out if o['likely_duplicate_of']),
    'unique_after_likely_duplicates': sum(1 for o in out if not o['likely_duplicate_of']),
    'school_heads_removed': sum(1 for r in S if r.get('head')),
}

# ---------------------------------------------------------------- PSIC 2019
H = json.load(open(SRC / 'psic_2019_extracted_llm_cleanup_haiku_resume.json'))
prow = []
for r in H:
    t = re.sub(r'\s+', ' ', r.get('title') or '').strip()
    flag = ''
    if not t:
        flag = 'title missing'
    elif re.fullmatch(r'\d{4,6}', t):
        flag = 'title is a code, not a name'
    elif t.endswith((',', '(', ' and', ' or', ' of', ';')) or t.count('(') > t.count(')'):
        flag = 'title looks cut off'
    prow.append({
        'code': r.get('code'), 'level': r.get('hierarchical_level'), 'title': t,
        'section': r.get('section'), 'division': r.get('division'), 'group': r.get('group'), 'class': r.get('class'),
        'description': re.sub(r'\s+', ' ', r.get('description') or '').strip(),
        'model_edited': 'yes' if 'llm_cleanup_pass_haiku' in (r.get('flags') or []) else '',
        'check_flag': flag,
    })
write_csv('psic_2019_index_draft.csv', prow,
          ['code', 'level', 'title', 'section', 'division', 'group', 'class', 'description', 'model_edited', 'check_flag'])
stats['psic'] = {
    'rows': len(prow),
    'levels': dict(collections.Counter(p['level'] for p in prow).most_common()),
    'flags': dict(collections.Counter(p['check_flag'] or 'none' for p in prow).most_common()),
    'model_edited': sum(1 for p in prow if p['model_edited']),
}

json.dump(stats, open(OUT / 'stats.json', 'w'), indent=1, ensure_ascii=False)
print(json.dumps(stats, indent=1, ensure_ascii=False))
