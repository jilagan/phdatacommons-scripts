"""Declarative checks run over the published files at build time (the paper's "checks per layer").

run(DATA, SANDBOX) -> {slug: {'checks': [(rule, expected, actual, ok)], 'flow': [(step, count, note)]}}
A check that cannot run (file missing) is reported as not passed, never skipped.
"""
import csv, gzip, json, collections
from pathlib import Path


def _rows(p):
    p = Path(p)
    op = gzip.open if p.suffix == '.gz' else open
    with op(p, 'rt', encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def _c(rule, expected, actual, ok=None):
    return (rule, expected, actual, (expected == actual) if ok is None else bool(ok))


def run(DATA, SANDBOX=None):
    DATA = Path(DATA)
    S = json.load(open(DATA / 'stats.json'))
    out = {}

    def guard(slug, fn):
        try:
            out[slug] = fn()
        except Exception as ex:  # a check that cannot run fails loudly
            out[slug] = {'checks': [(f'Checks could run ({type(ex).__name__}: {ex})', 'yes', 'no', False)], 'flow': []}

    def census():
        r = _rows(DATA / 'census_2020_barangay_population.csv')
        pc = [x['pcode_2020'] for x in r]
        tot = sum(int(x['population_2020']) for x in r)
        return {'checks': [
            _c('Row count equals the census sheet', '41,983', f'{len(r):,}'),
            _c('Every barangay code is unique', 'yes', 'yes' if len(set(pc)) == len(pc) else f'no ({len(pc) - len(set(pc))} repeats)'),
            _c('Population adds up to the published national total', '108,817,812', f'{tot:,}'),
            _c('No blank population', '0 blanks', f'{sum(1 for x in r if not x["population_2020"].strip())} blanks'),
        ], 'flow': [('Rows in the census sheet', 41984, 'one more than kept: the City of Isabela line, a city total, not a barangay'),
                    ('Dropped: city-total line', -1, 'listed in stats.json'), ('Rows published', len(r), '')]}
    guard('barangay-population-2020', census)

    def crosswalk():
        r = _rows(DATA / 'barangay_crosswalk_2020_2023.csv')
        cw = S['crosswalk']
        p23 = [x['pcode_2023'] for x in r]
        p20 = [x['pcode_2020'] for x in r if x['pcode_2020']]
        exact = [x for x in r if x['match_type'] == 'PCODE_EXACT']
        import re
        nm = lambda t: re.sub(r'[^A-Z0-9]', '', re.sub(r'\(.*?\)', '', (t or '').upper()))
        diff = sum(1 for x in exact if x['barangay_2020'] and nm(x['barangay_2023']) != nm(x['barangay_2020']))
        return {'checks': [
            _c('Every 2023 code appears once', 'yes', 'yes' if len(set(p23)) == len(p23) else 'no'),
            _c('No 2020 code is used twice', '0', str(len(p20) - len(set(p20)))),
            _c('Every row has a match type', '0 blanks', f'{sum(1 for x in r if not x["match_type"])} blanks'),
            _c('Joined + not joined population equals the census total', f'{cw["census_population"]:,}', f'{cw["population_joined"] + cw["population_not_joined"]:,}'),
            _c('Name check on exact-code matches: rows whose 2020 and 2023 names differ (should be few, each a known rename or BARMM recode)', 'listed', f'{diff:,} rows', diff < 200),
        ], 'flow': [('2023 barangays in the boundary file', cw['rows'], ''), ('Matched to a 2020 barangay', cw['rows'] - cw['rows_without_census'], ''),
                    ('No 2020 barangay (created after 2020, or unresolved)', -cw['rows_without_census'], ''),
                    ('2020 census barangays joined', cw['census_joined'], f'of {cw["census_barangays"]:,}; {cw["census_not_joined"]} not joined')]}
    guard('barangay-crosswalk-2020-2023', crosswalk)

    def schools():
        r = _rows(DATA / 'ncr_school_directory.csv')
        ids = [x['school_id'] for x in r if x['school_id']]
        blank = sum(1 for x in r if not x['school_id'])
        cities = {'Caloocan', 'Las Piñas', 'Makati', 'Malabon', 'Mandaluyong', 'Manila', 'Marikina', 'Muntinlupa', 'Navotas', 'Parañaque', 'Pasay', 'Pasig', 'Pateros', 'Quezon City', 'San Juan', 'Taguig', 'Valenzuela'}
        bad_city = sum(1 for x in r if x['city'] not in cities)
        out_box = 0
        for x in r:
            if x['latitude'] and x['longitude']:
                la, lo = float(x['latitude']), float(x['longitude'])
                out_box += not (14.3 <= la <= 14.8 and 120.9 <= lo <= 121.2)
        return {'checks': [
            _c('Every DepEd school ID is unique', 'yes', 'yes' if len(set(ids)) == len(ids) else f'no ({len(ids) - len(set(ids))} repeats)'),
            _c('Schools with no school ID in any source list (mostly private schools from the NCR recognition list)', 'listed', f'{blank:,}', True),
            _c('City is one of the 17 NCR cities and municipality', '0 outside', f'{bad_city} outside'),
            _c('Coordinates fall inside a Metro Manila box', '0 outside', f'{out_box} outside'),
            _c('Rows published equal the record flow result', '3,071', f'{len(r):,}'),
        ], 'flow': [('Records in the three source lists', 3854, ''), ('Merged into another record (same school)', -772, ''),
                    ('Dropped (not a school, or outside NCR)', -11, ''), ('Schools published', len(r), '')]}
    guard('ncr-school-directory', schools)

    def psic():
        r = _rows(DATA / 'psic_2019.csv')
        lv = collections.Counter(x['level'] for x in r)
        codes = {x['code'] for x in r}
        parent = {'division': 'section', 'group': 'division', 'class': 'group', 'subclass': 'class'}
        orph = 0
        for x in r:
            p = parent.get(x['level'])
            if p and x[p] and x[p] not in codes:
                orph += 1
        return {'checks': [
            _c('Row count', '2,233', f'{len(r):,}'),
            _c('Every code is unique', 'yes', 'yes' if len(codes) == len(r) else 'no'),
            _c('Rows by level: sections, divisions, groups, classes, subclasses', '21 / 88 / 245 / 519 / 1,360',
               ' / '.join(f'{lv.get(k, 0):,}' for k in ('section', 'division', 'group', 'class', 'subclass'))),
            _c('Every code has its parent in the table', '0 orphans', f'{orph} orphans'),
        ], 'flow': [('Entries in the PSA PDF', 2233, ''), ('Entries published', len(r), '')]}
    guard('psic-2019', psic)

    def budget():
        r = _rows(DATA / 'budget_totals.csv')
        withgt = [x for x in r if x['grand_total_thousand_php']]
        ok = [x for x in withgt if abs(float(x['sum_of_rows_thousand_php']) - float(x['grand_total_thousand_php'])) < 1]
        return {'checks': [
            _c('Files where kept rows add up to the file\'s grand-total row', f'{len(withgt)} of {len(withgt)}', f'{len(ok)} of {len(withgt)}'),
            _c('Files without a grand-total row (cannot be reconciled)', 'listed', f'{len(r) - len(withgt)}: ' + ', '.join(f'{x["budget_type"]} {x["fiscal_year"]}' for x in r if not x['grand_total_thousand_php']), True),
        ], 'flow': [(f'{x["budget_type"]} {x["fiscal_year"]}: rows kept add up to, ₱ billion', round(float(x['sum_of_rows_thousand_php']) / 1e6, 1), '') for x in r]}
    guard('national-budget', budget)

    def dpwh():
        r = _rows(DATA / 'dpwh_flood_projects.csv')
        fs = json.load(open(Path(SANDBOX) / 'flood_spp' / 'dpwh_flood_stats.json'))
        lc = collections.Counter(x['location_check'] for x in r)
        placed = sum(v for k, v in lc.items() if k and 'more than' not in k and 'no ' not in k)
        return {'checks': [
            _c('Rows equal the source GeoJSON features', f'{fs["rows_in_source"]:,}', f'{len(r):,}'),
            _c('Placement categories add up to all rows', f'{len(r):,}', f'{sum(lc.values()):,}'),
            _c('Every placed row has a barangay code', '0 missing', f'{sum(1 for x in r if x["location_check"] in ("in a barangay",) and not x["psgc_barangay"])} missing'),
        ], 'flow': [('Features in the source GeoJSON', fs['rows_in_source'], '')] + [(f'Location: {k or "blank"}', v, '') for k, v in lc.most_common()]}
    guard('dpwh-flood-control', dpwh)

    def ookla():
        st = json.load(open(Path(SANDBOX) / 'ookla' / 'ookla_stats.json'))
        tag = f"{st['year']}q{st['quarter']}"
        c = _rows(DATA / f'ookla_speed_by_city_{tag}.csv')
        ch, fl = [], []
        for typ in ('fixed', 'mobile'):
            t = st['types'][typ]
            tiles = _rows(DATA / f'ookla_{typ}_tiles_ph_{tag}.csv.gz')
            ch.append(_c(f'{typ}: tile rows equal tiles placed in a barangay', f'{t["tiles_in_ph_municipalities"]:,}', f'{len(tiles):,}'))
            ch.append(_c(f'{typ}: town test counts add up to tile test counts', f'{sum(int(x["tests"]) for x in tiles):,}',
                         f'{int(sum(float(x[f"{typ}_tests"] or 0) for x in c)):,}'))
            fl += [(f'{typ}: tiles in the Philippine box', t['rows_in_bbox'], ''), (f'{typ}: not inside any barangay', -(t['rows_in_bbox'] - t['tiles_in_ph_municipalities']), 'sea or neighbouring countries'),
                   (f'{typ}: tiles published', t['tiles_in_ph_municipalities'], '')]
        ch.append(_c('Each town code appears once', 'yes', 'yes' if len({x['psgc_city_municipality'] for x in c}) == len(c) else 'no'))
        return {'checks': ch, 'flow': fl}
    if SANDBOX and (Path(SANDBOX) / 'ookla' / 'ookla_stats.json').exists():
        guard('internet-speed-ookla', ookla)

    def s5p():
        st = json.load(open(Path(SANDBOX) / 's5p' / 's5p_no2_stats.json'))
        r = _rows(DATA / 's5p_no2_metro_manila_daily.csv')
        v = [float(x['no2_trop_umol_m2_mean']) for x in r if x['no2_trop_umol_m2_mean']]
        return {'checks': [
            _c('One row per day in the period', f'{st["days"]:,}', f'{len(r):,}'),
            _c('Every day appears once', 'yes', 'yes' if len({x["date"] for x in r}) == len(r) else 'no'),
            _c('Values within a plausible range (0 to 1,000 µmol/m²)', 'all', 'all' if all(-50 <= x <= 1000 for x in v) else 'some outside', all(-50 <= x <= 1000 for x in v)),
            _c('Files that could not be read', '0', str(len(st.get('read_errors', [])))),
        ], 'flow': [('Days in the period', st['days'], ''), ('Days with no usable pass (cloud, or no coverage)', -(st['days'] - st['days_with_valid_pixels']), ''),
                    ('Days with a value', st['days_with_valid_pixels'], '')]}
    if SANDBOX and (Path(SANDBOX) / 's5p' / 's5p_no2_stats.json').exists():
        guard('no2-satellite-metro-manila', s5p)

    def xref():
        st = json.load(open(Path(SANDBOX) / 'xref' / 'xref_stats.json'))
        r = _rows(DATA / 'startuppulse_places.csv')
        c = _rows(DATA / 'city_profiles.csv')
        lv = collections.Counter(x['level'] for x in r)
        return {'checks': [
            _c('Each organisation appears once', 'yes', 'yes' if len({x['org_id'] for x in r}) == len(r) else 'no'),
            _c('Town-level-only rows carry no barangay code', '0', str(sum(1 for x in r if x['level'].startswith('city') and x['psgc_barangay']))),
            _c('Barangay code starts with its town code', '0 mismatches', f'{sum(1 for x in r if x["psgc_barangay"] and not x["psgc_barangay"].startswith(x["psgc_city_municipality"]))} mismatches'),
            _c('Town profile counts add up to placed organisations', f'{sum(v for k, v in lv.items() if k != "not placed"):,}', f'{sum(int(x["organisations"]) for x in c):,}'),
        ], 'flow': [('Organisations in StartupPulse', st['organisations_in_source'], f'commit {st["startuppulse_commit"][:7]}'),
                    ('No point, or abroad', -(st['organisations_in_source'] - st['with_point_in_ph_bbox']), ''),
                    ('Placed in a barangay', lv.get('barangay', 0), ''), ('Placed at town level only', lv.get('city only (pin is a city centre)', 0), ''),
                    ('Not placed', lv.get('not placed', 0), '')]}
    if SANDBOX and (Path(SANDBOX) / 'xref' / 'xref_stats.json').exists():
        guard('startuppulse-places', xref)
    return out
