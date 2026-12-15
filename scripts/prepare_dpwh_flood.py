#!/usr/bin/env python3
"""DPWH flood-control projects, placed on 2023 barangays and joined to 2020 population.

Usage: python3 -I scripts/prepare_dpwh_flood.py <dpwh_jsonl> <boundaries_gdb> <data_dir> <old_export_json> <out_dir>
  dpwh_jsonl:      full pull of https://api.dpwh.bettergov.ph/projects (one project per line)
  boundaries_gdb:  PSA-NAMRIA administrative boundaries, 6 Nov 2023 (File Geodatabase)
  data_dir:        output of prepare_data.py (barangay_crosswalk_2020_2023.csv)
  old_export_json: BetterGov flood-control export of 31 Oct 2025 from the July 2026 archive (for the comparison only)
  out_dir:         where dpwh_flood_projects.csv, dpwh_flood_by_city.csv and dpwh_flood_stats.json go

Reads sources only. Writes new files only.
"""
import csv, json, re, sys, collections
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio

JSONL, GDB, DATA, OLD, OUT = map(Path, sys.argv[1:6])
OUT.mkdir(parents=True, exist_ok=True)
stats = {}

R = [json.loads(l) for l in open(JSONL, encoding='utf-8')]
stats['all_projects'] = len(R)
fc = [r for r in R if 'flood' in (r.get('category') or '').lower()]
kw = re.compile(r'flood|drainage|seawall|sea wall|revetment|dike|river control|slope protection', re.I)
stats['flood_category'] = len(fc)
stats['other_category_but_description_mentions_flood_words'] = sum(
    1 for r in R if 'flood' not in (r.get('category') or '').lower() and kw.search(r.get('description') or ''))
stats['categories_used'] = dict(collections.Counter(r['category'] for r in fc).most_common())

# ---- place each point in a 2023 barangay
adm4 = pyogrio.read_dataframe(GDB, layer='phl_admbnda_adm4_psa_namria_20231106',
                              columns=['ADM4_EN', 'ADM4_PCODE', 'ADM3_EN', 'ADM3_PCODE', 'ADM2_EN', 'ADM2_PCODE', 'ADM1_EN', 'ADM1_PCODE'])
adm4 = adm4.to_crs(4326) if adm4.crs and adm4.crs.to_epsg() != 4326 else adm4
pts = pd.DataFrame([{'contract_id': r['contractId'], 'lon': r.get('longitude'), 'lat': r.get('latitude')} for r in fc])
has = pts['lat'].notna() & pts['lon'].notna() & (pts['lat'] != 0)
g = gpd.GeoDataFrame(pts[has], geometry=gpd.points_from_xy(pts[has]['lon'], pts[has]['lat']), crs=4326)
j = gpd.sjoin(g, adm4, how='left', predicate='within').drop_duplicates('contract_id')
place = {row.contract_id: row for row in j.itertuples()}

# ---- 2020 population by 2023 barangay (from the audited crosswalk)
pop = {}
for x in csv.DictReader(open(DATA / 'barangay_crosswalk_2020_2023.csv', encoding='utf-8')):
    if x['population_2020']:
        pop[x['pcode_2023']] = int(float(x['population_2020']))

dup = collections.Counter((r['description'].strip().upper(), r.get('infraYear')) for r in fc)
rows = []
for r in fc:
    p = place.get(r['contractId'])
    in_bgy = p is not None and isinstance(getattr(p, 'ADM4_PCODE', None), str)
    loc = r.get('location') or {}
    rows.append({
        'contract_id': r['contractId'],
        'description': (r.get('description') or '').strip(),
        'category': r.get('category'),
        'status': r.get('status'),
        'budget_php': r.get('budget'),
        'progress_pct': r.get('progress'),
        'contractor': r.get('contractor'),
        'start_date': (r.get('startDate') or '')[:10],
        'completion_date': (r.get('completionDate') or '')[:10],
        'infra_year': r.get('infraYear'),
        'program_name': r.get('programName'),
        'source_of_funds': r.get('sourceOfFunds'),
        'dpwh_region': loc.get('region'),
        'dpwh_engineering_office': loc.get('province'),
        'latitude': r.get('latitude') if r.get('latitude') else '',
        'longitude': r.get('longitude') if r.get('longitude') else '',
        'pcode_2023': p.ADM4_PCODE if in_bgy else '',
        'barangay_2023': p.ADM4_EN if in_bgy else '',
        'city_municipality_2023': p.ADM3_EN if in_bgy else '',
        'city_pcode_2023': p.ADM3_PCODE if in_bgy else '',
        'province_2023': p.ADM2_EN if in_bgy else '',
        'region_2023': p.ADM1_EN if in_bgy else '',
        'location_check': ('no coordinates' if not r.get('latitude') else ('inside a 2023 barangay' if in_bgy else 'outside all 2023 barangays')),
        'same_description_and_year_as_another': 'yes' if dup[((r.get('description') or '').strip().upper(), r.get('infraYear'))] > 1 else '',
        'budget_missing': 'yes' if not r.get('budget') else '',
    })
fields = list(rows[0].keys())
with open(OUT / 'dpwh_flood_projects.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    w.writerows(rows)

# ---- totals by 2023 city or municipality, with 2020 population of its barangays
bgy_city = adm4[['ADM4_PCODE', 'ADM3_PCODE', 'ADM3_EN', 'ADM2_EN', 'ADM1_EN']].drop_duplicates('ADM4_PCODE')
city_pop = collections.Counter()
city_unmatched_bgy = collections.Counter()
for b in bgy_city.itertuples():
    if b.ADM4_PCODE in pop:
        city_pop[b.ADM3_PCODE] += pop[b.ADM4_PCODE]
    else:
        city_unmatched_bgy[b.ADM3_PCODE] += 1
names = {b.ADM3_PCODE: (b.ADM3_EN, b.ADM2_EN, b.ADM1_EN) for b in bgy_city.itertuples()}
agg = collections.defaultdict(lambda: {'projects': 0, 'budget_php': 0.0})
for r in rows:
    if r['city_pcode_2023']:
        a = agg[r['city_pcode_2023']]
        a['projects'] += 1
        a['budget_php'] += r['budget_php'] or 0
with open(OUT / 'dpwh_flood_by_city.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f)
    w.writerow(['city_pcode_2023', 'city_municipality_2023', 'province_2023', 'region_2023', 'projects_with_location',
                'budget_php', 'population_2020', 'budget_php_per_person', 'barangays_without_2020_population'])
    for k in sorted(names):
        a = agg.get(k, {'projects': 0, 'budget_php': 0.0})
        pp = city_pop.get(k, 0)
        w.writerow([k, *names[k], a['projects'], round(a['budget_php'], 2), pp or '',
                    round(a['budget_php'] / pp, 2) if pp else '', city_unmatched_bgy.get(k, 0)])

# ---- checks
fcb = [r for r in fc]
stats.update({
    'with_coordinates': sum(1 for r in rows if r['latitude'] != ''),
    'no_coordinates': sum(1 for r in rows if r['location_check'] == 'no coordinates'),
    'outside_all_barangays': sum(1 for r in rows if r['location_check'] == 'outside all 2023 barangays'),
    'placed_in_barangay': sum(1 for r in rows if r['pcode_2023']),
    'budget_missing_or_zero': sum(1 for r in rows if r['budget_missing']),
    'budget_total_php': sum(r['budget_php'] or 0 for r in rows),
    'completed': sum(1 for r in fcb if r.get('status') == 'Completed'),
    'completed_with_amount_paid_zero': sum(1 for r in fcb if r.get('status') == 'Completed' and not r.get('amountPaid')),
    'same_description_and_year_rows': sum(1 for r in rows if r['same_description_and_year_as_another']),
    'by_status': dict(collections.Counter(r['status'] for r in rows).most_common()),
    'by_infra_year': dict(sorted(collections.Counter(r['infra_year'] for r in rows).items())),
    'dpwh_region_values': dict(collections.Counter(r['dpwh_region'] for r in rows).most_common()),
    'cities_with_projects': len(agg),
})
# point region vs DPWH region label (Central Office and blanks excluded)
def rkey(v):
    v = (v or '').upper()
    for k, tag in (('NATIONAL CAPITAL', 'NCR'), ('CORDILLERA', 'CAR'), ('NEGROS ISLAND', 'NIR'), ('BANGSAMORO', 'BARMM'), ('BARMM', 'BARMM'), ('MIMAROPA', 'IV-B')):
        if k in v:
            return tag
    m = re.search(r'REGION\s+([IVX]+(?:-[AB])?)\b', v)
    return m.group(1) if m else v


rc = collections.Counter()
for r in rows:
    r['region_check'] = ''
    if r['region_2023'] and r['dpwh_region'] and r['dpwh_region'] != 'Central Office':
        a, b = rkey(r['dpwh_region']), rkey(r['region_2023'])
        if a == b:
            r['region_check'] = 'same region'
        elif a == 'NIR' and b in ('VI', 'VII'):
            r['region_check'] = 'differs: Negros Island Region created 2024'
        elif b == 'BARMM' or a == 'BARMM':
            r['region_check'] = 'differs: BARMM area'
        else:
            r['region_check'] = 'differs: check location'
        rc[r['region_check']] += 1
stats['region_check'] = dict(rc.most_common())
with open(OUT / 'dpwh_flood_projects.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)

# ---- comparison with the October 2025 export
old = json.load(open(OLD, encoding='utf-8'))['data']
oid = {o.get('ContractID') for o in old if o.get('ContractID')}
nid = {r['contractId'] for r in fc}
allid = {r['contractId'] for r in R}
stats['oct2025_export'] = {
    'rows': len(old), 'distinct_contract_ids': len(oid),
    'in_current_flood_category': len(oid & nid),
    'in_current_data_other_category': len((oid & allid) - nid),
    'not_in_current_data': len(oid - allid),
    'has_creator_editor_fields': any('Creator' in o or 'Editor' in o for o in old[:50]),
}
json.dump(stats, open(OUT / 'dpwh_flood_stats.json', 'w'), indent=1, ensure_ascii=False)
print(json.dumps(stats, indent=1, ensure_ascii=False))
