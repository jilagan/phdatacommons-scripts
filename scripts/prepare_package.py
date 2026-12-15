#!/usr/bin/env python3
"""Prepare the catalog's data files from the published data package of the extraction-pipeline paper.

Usage: python3 -I scripts/prepare_package.py <package_dir> <data_dir> [<census_text>]
  package_dir: the unpacked extraction-pipelines-data/ folder (Zenodo, doi:10.5281/zenodo.25122958)
  data_dir: where the CSV files and stats.json go
  census_text: optional. Tab-separated text of PSA's 2020 barangay workbook (2020-census-total-popn-brgy_adm4_new-pcode.xlsx,
               sheet "2020 CPH"), as a text export of the workbook gives it. Empty cells are dropped in that text, so a row with
               no old name has 12 fields and one with an old name has 13.

Reads the package only; never writes into it. The catalog serves the same versions the paper reports
(crosswalk after the 12 Dec 2026 repair, NCR schools second pass, PSIC 2019 second pass).
"""
import csv, collections, hashlib, json, sys
from pathlib import Path

import re
PKG, OUT = map(Path, sys.argv[1:3])
CENSUS = Path(sys.argv[3]) if len(sys.argv) > 3 else None
OUT.mkdir(parents=True, exist_ok=True)
stats = {'package': {'doi': '10.5281/zenodo.25122958', 'files': {}}}


def read(rel):
    p = PKG / rel
    stats['package']['files'][rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return list(csv.DictReader(open(p, encoding='utf-8')))


def write_csv(name, rows, fields):
    with open(OUT / name, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: ('' if r.get(k) is None else r.get(k)) for k in fields})


# ---------------------------------------------------------------- census 2020 (optional)
by_code = {}
if CENSUS:
    raw = CENSUS.read_text(encoding='utf-8')
    stats['census_source_sha256'] = hashlib.sha256(raw.encode('utf-8')).hexdigest()
    census, skipped = [], []
    for line in raw.split('\n'):
        if not re.match(r'\t\d', line):
            continue
        r = line.split('\t')[1:]
        if len(r) == 12:
            r = r[:10] + [''] + r[10:]
        if len(r) != 13 or r[11] not in ('U', 'R') or not r[12].isdigit():
            skipped.append(r[:2] + r[8:9])   # the City of Isabela province line has no population
            continue
        census.append({'pcode_2020': r[1], 'barangay': r[8], 'old_names': r[10], 'city_municipality': r[6],
                       'province': r[4], 'region': r[2], 'urban_rural': r[11], 'population_2020': int(r[12])})
    assert len(skipped) == 1, skipped
    by_code = {c['pcode_2020']: c for c in census}
    assert len(by_code) == len(census)
    write_csv('census_2020_barangay_population.csv', census, list(census[0]))
    stats['census'] = {
        'rows': len(census), 'skipped': skipped,
        'population_total': sum(c['population_2020'] for c in census),
        'regions': len({c['region'] for c in census}),
        'provinces': len({(c['region'], c['province']) for c in census}),
        'cities_municipalities': len({(c['province'], c['city_municipality']) for c in census}),
        'with_old_names': sum(1 for c in census if c['old_names']),
        'urban': sum(1 for c in census if c['urban_rural'] == 'U'),
    }

# ---------------------------------------------------------------- crosswalk (after repair)
X = read('case2_crosswalk/crosswalk_after_repair.csv')
C = json.load(open(PKG / 'case2_crosswalk/counts_after_repair.json'))
rows = [{'pcode_2023': x['PCODE_2023'], 'barangay_2023': x['NAME_2023'], 'city_municipality_2023': x['CITY_2023'],
         'pcode_2020': x['PCODE_2020'],
         'barangay_2020': by_code.get(x['PCODE_2020'], {}).get('barangay'),
         'city_municipality_2020': by_code.get(x['PCODE_2020'], {}).get('city_municipality'),
         'population_2020': by_code.get(x['PCODE_2020'], {}).get('population_2020'),
         'match_type': x['match_type'], 'audit_note': x['audit_change'],
         'previous_pcode_2020': x['old_PCODE_2020'], 'previous_match_type': x['old_match_type']} for x in X]
if not by_code:
    for r in rows:
        for k in ('barangay_2020', 'city_municipality_2020', 'population_2020'):
            del r[k]
write_csv('barangay_crosswalk_2020_2023.csv', rows, list(rows[0]))
uses = collections.Counter(x['PCODE_2020'] for x in X if x['PCODE_2020'])
stats['crosswalk'] = {
    'rows': len(X),
    'match_types': dict(collections.Counter(x['match_type'] for x in X).most_common()),
    'census_barangays': C['census_records'] - 1,          # one row is the City of Isabela province line, not a barangay
    'census_joined': C['census_matched_distinct'],
    'census_not_joined': C['census_records'] - 1 - C['census_matched_distinct'],
    'population_not_joined': C['absent_population'],
    'census_population': C['census_population'],
    'codes_used_twice': sum(1 for v in uses.values() if v > 1),
    'rows_without_census': C['rows_without_census'],
    'rows_changed_by_audits': sum(1 for x in X if x['audit_change']),
}
if by_code:
    joined = sum(r['population_2020'] or 0 for r in rows)
    stats['crosswalk']['population_joined'] = joined
    assert joined + C['absent_population'] == C['census_population'], (joined, C['absent_population'])

# ---------------------------------------------------------------- NCR schools (second pass)
S = read('case3_schools/ncr_schools_pass2.csv')
SS = json.load(open(PKG / 'case3_schools/summary.json'))
out = []
for r in S:
    fb = r['geocoded_method'] == 'city_center_fallback'
    out.append({
        'school_id': r['school_id'], 'name': r['name'], 'address': r['address'], 'barangay': r['barangay'], 'city': r['city'],
        'grade_level': r['grade_level'], 'source_lists': r['sources'], 'records_merged': r['merged_from'], 'merge_basis': r['merge_basis'],
        'latitude': '' if fb else r['latitude'], 'longitude': '' if fb else r['longitude'],
        'location_quality': 'city centre only (no point)' if fb else ('name search' if r['geocoded_method'] == 'name_search' else 'street'),
    })
write_csv('ncr_school_directory.csv', out, list(out[0]))
missed = read('case3_schools/C3d_possible_missed_duplicates.csv')
stats['schools'] = {
    'rows': len(out),
    'input_records': SS['input_records'],
    'merged_away': SS['records_merged_away'],
    'merge_groups': SS['merge_groups'],
    'merge_groups_by_basis': SS['merge_groups_by_basis'],
    'outside_ncr': SS['outside_ncr'],
    'with_school_id': sum(1 for o in out if o['school_id']),
    'by_source_count': SS['output_by_source_count'],
    'by_city': dict(sorted(collections.Counter(o['city'] for o in out).items())),
    'with_street_point': sum(1 for o in out if o['location_quality'] == 'street'),
    'with_name_search_point': sum(1 for o in out if o['location_quality'] == 'name search'),
    'city_centre_only': sum(1 for o in out if o['location_quality'].startswith('city centre')),
    'kept_apart_groups': SS['name_city_groups_kept_apart_two_ids'],
    'first_pass_missed_pairs_sampled': len(missed),
}

# ---------------------------------------------------------------- PSIC 2019 (second pass)
P = read('case1_psic/psic_2019_pass2.csv')
V = json.load(open(PKG / 'case1_psic/verify.json'))
R = json.load(open(PKG / 'case1_psic/second_reader_check_pymupdf.json'))
write_csv('psic_2019.csv', P, list(P[0]))
stats['psic'] = {
    'rows': len(P),
    'levels': dict(collections.Counter(p['level'] for p in P).most_common()),
    'geometry_checked': V['B_geometry']['compared'], 'geometry_agree': V['B_geometry']['agree'],
    'subclass_missing_mapping': [m[0] for m in V['C_hierarchy']['subclass_missing_mapping']],
    'contents_page_differs': len(V['A_contents']['differ']),
    'first_pass_rows': V['D_vs_pass1']['pass1_records'],
    'second_reader': {k: v for k, v in R.items() if isinstance(v, (int, str))} if isinstance(R, dict) else {},
}

json.dump(stats, open(OUT / 'stats.json', 'w'), indent=1, ensure_ascii=False)
print(json.dumps({k: v for k, v in stats.items() if k != 'package'}, indent=1, ensure_ascii=False))
