#!/usr/bin/env python3
"""DPWH flood-control projects from the public Sumbong sa Pangulo export, placed on barangays.

Usage: python3 -I scripts/prepare_flood_spp.py <spp_geojson> <bgy_dir> <census_csv> <out_dir>
  spp_geojson: flood_control_projects.geojson from github.com/rukku/sumbongsapangulo.ph-datasets
  bgy_dir:     2023/geojson/municities/lowres/ from github.com/faeldon/philippines-json-maps, tag 2023-4q
               (OCHA COD-AB boundaries by NAMRIA and PSA, simplified, PSGC codes)
  census_csv:  census_2020_barangay_population.csv from prepare_package.py
  out_dir:     where dpwh_flood_projects.csv, dpwh_flood_by_city.csv and dpwh_flood_stats.json go

This is a fresh pull from public copies, used because the 29 Nov 2026 full API snapshot
(268,347 projects) was out of reach. It covers only the flood-control projects that the
Sumbong sa Pangulo site published in 2025. Reads sources only; writes new files only.
"""
import csv, glob, hashlib, json, sys, collections, datetime
from pathlib import Path

import geopandas as gpd
import pandas as pd

SRC, BGY, CENSUS, OUT = map(Path, sys.argv[1:5])
OUT.mkdir(parents=True, exist_ok=True)
stats = {'source_sha256': hashlib.sha256(SRC.read_bytes()).hexdigest()}

F = json.load(open(SRC, encoding='utf-8'))['features']
P = [f['properties'] for f in F]
stats['rows_in_source'] = len(P)
stats['distinct_contract_ids'] = len({p.get('ContractID') for p in P if p.get('ContractID')})
stats['distinct_project_ids'] = len({p.get('ProjectID') for p in P if p.get('ProjectID')})

# ---- barangay polygons
parts = []
for f in sorted(glob.glob(str(BGY / '*.json'))):
    parts.append(gpd.read_file(f)[['adm3_psgc', 'adm4_psgc', 'adm4_en', 'geometry']])
bg = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=4326)
stats['barangay_polygons'] = len(bg)

pts = pd.DataFrame([{'i': i, 'lon': p.get('Longitude'), 'lat': p.get('Latitude')} for i, p in enumerate(P)])
has = pts['lat'].notna() & pts['lon'].notna() & (pts['lat'] != 0) & (pts['lon'] != 0)
g = gpd.GeoDataFrame(pts[has], geometry=gpd.points_from_xy(pts[has]['lon'], pts[has]['lat']), crs=4326)
j = gpd.sjoin(g, bg, how='left', predicate='within').drop_duplicates('i')
place = {int(r.i): r for r in j.itertuples() if isinstance(r.adm4_psgc, (int, float)) and r.adm4_psgc == r.adm4_psgc}
# Points just off a simplified coastline or riverbank: take the nearest barangay within 1 km and mark the row.
miss = g[~g['i'].isin(list(place))].to_crs(32651)
near = gpd.sjoin_nearest(miss, bg.to_crs(32651), how='left', max_distance=1000, distance_col='dist_m').drop_duplicates('i')
nearby = {int(r.i): r for r in near.itertuples() if r.adm4_psgc == r.adm4_psgc}
place.update(nearby)

# ---- 2020 population by city or municipality (census codes match the polygons' PSGC at that level)
census = list(csv.DictReader(open(CENSUS, encoding='utf-8')))
mun_pop, mun_name = collections.Counter(), {}
for c in census:
    k = c['pcode_2020'][:9]
    mun_pop[k] += int(c['population_2020'])
    mun_name[k] = (c['city_municipality'], c['province'], c['region'])
bgy_name = {c['pcode_2020']: c['barangay'] for c in census}


def day(ms):
    return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).date().isoformat() if isinstance(ms, (int, float)) else ''


import re, unicodedata


def norm(t):
    t = unicodedata.normalize('NFKD', t or '').encode('ascii', 'ignore').decode().upper()
    t = re.sub(r'\(.*?\)', ' ', t)
    t = re.sub(r'\b(CITY|OF|MUNICIPALITY|CAPITAL)\b', ' ', t)
    return re.sub(r'[^A-Z0-9]', '', t)


dup = collections.Counter(((p.get('ProjectDescription') or '').strip().upper(), p.get('InfraYear')) for p in P)
rows = []
for i, p in enumerate(P):
    r = place.get(i)
    code = 'PH%010d' % int(r.adm4_psgc) if r is not None else ''
    mk = code[:9]
    cost = p.get('ContractCost')
    rows.append({
        'contract_id': p.get('ContractID'), 'project_id': p.get('ProjectID'), 'component_id': p.get('ProjectComponentID'),
        'description': (p.get('ProjectDescription') or '').strip(), 'type_of_work': p.get('TypeofWork'), 'infra_type': p.get('infra_type'),
        'program': p.get('Program'), 'infra_year': p.get('InfraYear'), 'funding_year': p.get('FundingYear'),
        'approved_budget_php': p.get('ABC'), 'contract_cost_php': cost, 'contractor': p.get('Contractor'),
        'start_date': p.get('StartDate'), 'completion_date_original': day(p.get('CompletionDateOriginal')), 'completion_date_actual': p.get('CompletionDateActual'),
        'region_as_listed': p.get('Region'), 'province_as_listed': p.get('Province'), 'municipality_as_listed': p.get('Municipality'),
        'legislative_district': p.get('LegislativeDistrict'), 'engineering_office': p.get('DistrictEngineeringOffice') or p.get('ImplementingOffice'),
        'latitude': p.get('Latitude'), 'longitude': p.get('Longitude'),
        'psgc_barangay': code, 'barangay': bgy_name.get(code) or (r.adm4_en if r is not None else ''),
        'psgc_city_municipality': mk, 'city_municipality': mun_name.get(mk, ('',))[0] if mk else '',
        'location_check': ('within 1 km of a barangay (nearest taken)' if i in nearby else 'in a barangay') if r is not None else ('no coordinates' if not has[i] else 'more than 1 km from any barangay'),
        'municipality_check': '' if r is None or not p.get('Municipality') else ('same' if norm(p.get('Municipality')) == norm(mun_name.get(mk, ('',))[0]) else 'differs'),
        'same_description_and_year_as_another': 'yes' if dup[((p.get('ProjectDescription') or '').strip().upper(), p.get('InfraYear'))] > 1 else '',
    })
write_fields = list(rows[0])
with open(OUT / 'dpwh_flood_projects.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=write_fields); w.writeheader(); w.writerows(rows)

by = collections.defaultdict(lambda: [0, 0.0])
for r in rows:
    if r['psgc_city_municipality']:
        by[r['psgc_city_municipality']][0] += 1
        by[r['psgc_city_municipality']][1] += float(r['contract_cost_php'] or 0)
city_rows = []
for k, (cnt, amt) in sorted(by.items(), key=lambda kv: -kv[1][1]):
    nm, prov, reg = mun_name.get(k, ('', '', ''))
    pop = mun_pop.get(k)
    city_rows.append({'psgc_city_municipality': k, 'city_municipality': nm, 'province': prov, 'region': reg, 'projects': cnt,
                      'contract_cost_php': round(amt, 2), 'population_2020': pop or '',
                      'contract_cost_per_person_php': round(amt / pop, 2) if pop else ''})
with open(OUT / 'dpwh_flood_by_city.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(city_rows[0])); w.writeheader(); w.writerows(city_rows)

lc = collections.Counter(r['location_check'] for r in rows)
stats.update({
    'placed_in_barangay': lc['in a barangay'], 'placed_nearest_within_1km': lc['within 1 km of a barangay (nearest taken)'],
    'no_coordinates': lc['no coordinates'], 'more_than_1km_from_any_barangay': lc['more than 1 km from any barangay'],
    'cities_with_projects': len(city_rows), 'cities_without_population': sum(1 for c in city_rows if not c['population_2020']),
    'contract_cost_total_php': round(sum(float(r['contract_cost_php'] or 0) for r in rows), 2),
    'contract_cost_missing_or_zero': sum(1 for r in rows if not r['contract_cost_php']),
    'same_description_and_year_rows': sum(1 for r in rows if r['same_description_and_year_as_another']),
    'contract_ids_on_more_than_one_row': sum(1 for v in collections.Counter(r['contract_id'] for r in rows).values() if v > 1),
    'infra_years': dict(sorted(collections.Counter(str(r['infra_year']) for r in rows).items())),
    'type_of_work_top': dict(collections.Counter(r['type_of_work'] for r in rows).most_common(8)),
    'municipality_check': dict(collections.Counter(r['municipality_check'] or 'not checked' for r in rows)),
    'completed_with_actual_date': sum(1 for r in rows if r['completion_date_actual']),
})
json.dump(stats, open(OUT / 'dpwh_flood_stats.json', 'w'), indent=1, ensure_ascii=False)
print(json.dumps(stats, indent=1, ensure_ascii=False))
