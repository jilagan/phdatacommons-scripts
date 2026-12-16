"""Cross-reference StartupPulse organisations with PH Data Commons datasets by PSGC code.

StartupPulse stays the source of truth: this reads site/data/companies.json from a pinned commit of the
public repo github.com/jilagan/startuppulse and writes nothing back.

Usage: prepare_xref.py <startuppulse_repo_dir> <bgy_dir> <data_dir> <sandbox_flood_dir> <ookla_city_csv> <out_dir>
Outputs: startuppulse_places.csv (one row per organisation with a point in the Philippines)
         city_profiles.csv       (one row per city/municipality that has at least one organisation)
         xref_stats.json
"""
import sys, os, json, csv, subprocess, collections, datetime
import pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from geo_ph import barangays, place_points

sp, bgy_dir, data_dir, flood_dir, ookla_csv, out = sys.argv[1:7]
commit = subprocess.run(['git', '-C', sp, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
orgs = json.load(open(os.path.join(sp, 'site/data/companies.json'), encoding='utf-8'))
bg = barangays(bgy_dir)

CITY_FLAGS = ('GEO: point is the centre of the city', 'GEO: city centroid only', 'GEO: full address not found')
rows = []
for oid, o in orgs.items():
    lat, lng = o.get('lat'), o.get('lng')
    if lat is None or lng is None or not (4.2 <= lat <= 21.5 and 116 <= lng <= 127):
        continue
    prec = (o.get('geo') or {}).get('precision', '')
    city_only = prec == 'city' or any(str(f).startswith(CITY_FLAGS) for f in o.get('flags') or [])
    usd = sum(r.get('amount') or 0 for r in o.get('rounds') or [] if r.get('currency') == 'USD')
    php = sum(r.get('amount') or 0 for r in o.get('rounds') or [] if r.get('currency') == 'PHP')
    kind = 'tech firm (IBPAP/AAP/PSIA list)' if oid.startswith('tf-') else 'event or programme startup (unverified)' if oid.startswith('ev-') else 'StartupPulse record'
    rows.append({'org_id': oid, 'name': o.get('name'), 'types': '; '.join(o.get('types') or []), 'sectors': '; '.join(o.get('sectors') or []),
                 'record_kind': kind, 'geo_precision': prec, 'lat': lat, 'lng': lng, 'city_only': city_only,
                 'rounds': len(o.get('rounds') or []), 'funding_usd_reported': usd or '', 'funding_php_reported': php or ''})
df = place_points(pd.DataFrame(rows), 'lng', 'lat', bg)
# A city-centre pin says nothing about the barangay: keep only the city code for those.
df['level'] = df['city_only'].map({True: 'city only (pin is a city centre)', False: 'barangay'})
df.loc[df.city_only, 'psgc_barangay'] = ''
df.loc[df.psgc_city_municipality.isna(), 'level'] = 'not placed'

census = pd.read_csv(os.path.join(data_dir, 'census_2020_barangay_population.csv'), dtype={'population_2020': int})
census['psgc_city_municipality'] = census.pcode_2020.str.slice(0, 9)
cities = census.groupby('psgc_city_municipality').agg(city_municipality=('city_municipality', 'first'), province=('province', 'first'),
                                                     region=('region', 'first'), population_2020=('population_2020', 'sum'), barangays=('pcode_2020', 'size'))
# Manila's barangays sit under sub-municipality codes (PH13806xx); say so in the name.
sub = cities.index.str.startswith('PH13806')
cities.loc[sub, 'city_municipality'] = cities.loc[sub, 'city_municipality'] + ' (sub-municipality ' + cities.index[sub] + ')'
bname = dict(zip(census.pcode_2020, census.barangay))
df['barangay'] = df.psgc_barangay.map(bname).fillna('')
df['city_municipality'] = df.psgc_city_municipality.map(cities.city_municipality).fillna('')
df = df.drop(columns=['city_only'])
df.to_csv(os.path.join(out, 'startuppulse_places.csv'), index=False)

schools = pd.read_csv(os.path.join(data_dir, 'ncr_school_directory.csv'), dtype=str)
flood = pd.read_csv(os.path.join(flood_dir, 'dpwh_flood_by_city.csv'))
ook = pd.read_csv(ookla_csv)

placed = df[df.level != 'not placed']
g = placed.groupby('psgc_city_municipality')
prof = pd.DataFrame({
    'organisations': g.size(),
    'startups': g.apply(lambda x: x.types.str.contains('Startup').sum()),
    'investors': g.apply(lambda x: x.types.str.contains('VC|Angel|Corporate VC').sum()),
    'tech_firms': g.apply(lambda x: (x.record_kind.str.startswith('tech firm')).sum()),
    'orgs_with_reported_rounds': g.apply(lambda x: (x.rounds > 0).sum()),
    'funding_usd_reported': g.apply(lambda x: pd.to_numeric(x.funding_usd_reported, errors='coerce').sum()),
    'orgs_placed_at_city_level_only': g.apply(lambda x: x.level.str.startswith('city').sum()),
})
prof = prof.join(cities, how='left')
prof['orgs_per_100k_people'] = (prof.organisations / prof.population_2020 * 1e5).round(2)
# Schools: the directory's city column is complete (many rows have no coordinates), so count by city name.
import re, unicodedata
def norm(t):
    t = unicodedata.normalize('NFKD', str(t)).encode('ascii', 'ignore').decode().upper()
    return re.sub(r'[^A-Z]', '', re.sub(r'\b(CITY|OF)\b', '', t))
ncr = cities[cities.region.str.contains('NCR') & ~cities.index.str.startswith('PH13806')]
code_by_name = {norm(n): c for c, n in ncr.city_municipality.items()}
sc_counts = schools.city.map(lambda n: code_by_name.get(norm(n))).value_counts()
prof = prof.join(sc_counts.rename('schools_ncr_directory'), how='left')
prof = prof.join(flood.set_index('psgc_city_municipality')[['projects', 'contract_cost_php']].rename(columns={'projects': 'dpwh_flood_projects', 'contract_cost_php': 'dpwh_flood_contract_cost_php'}), how='left')
okc = [c for c in ook.columns if c.endswith('mbps') or c.endswith('_tests')]
prof = prof.join(ook.set_index('psgc_city_municipality')[okc].add_prefix('ookla_'), how='left')
prof = prof.reset_index().rename(columns={'index': 'psgc_city_municipality'})
lead = ['psgc_city_municipality', 'city_municipality', 'province', 'region', 'population_2020', 'barangays']
prof = prof[lead + [c for c in prof.columns if c not in lead]].sort_values('organisations', ascending=False)
prof.to_csv(os.path.join(out, 'city_profiles.csv'), index=False)

st = {'startuppulse_repo': 'https://github.com/jilagan/startuppulse', 'startuppulse_commit': commit, 'retrieved': datetime.date.today().isoformat(),
      'organisations_in_source': len(orgs), 'with_point_in_ph_bbox': len(df),
      'placement': collections.Counter(df.placement).most_common(), 'level': collections.Counter(df.level).most_common(),
      'cities_with_orgs': int(len(prof)), 'schools_matched_to_city': int(sc_counts.sum()), 'schools_total': int(len(schools))}
json.dump(st, open(os.path.join(out, 'xref_stats.json'), 'w'), indent=1)
print(json.dumps(st, indent=1))
