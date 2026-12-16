"""Datasets added on 16 Dec 2026: public inputs from the connectivity study, satellite air quality,
the StartupPulse cross-reference, and linked (not hosted) sources such as BetterGov.ph and Clarity.

add(DATASETS, REBUILD, DATA, SANDBOX) appends entries in the same shape build_site.py uses.
Extra keys: 'kind' ('built' or 'linked'), 'licence', 'attribution', 'access' (list of (label, value, url)), 'cite'.
"""
import json, shutil
from pathlib import Path


def _n(x):
    return f'{x:,}'


def add(DATASETS, REBUILD, DATA, SANDBOX):
    SANDBOX = Path(SANDBOX)

    # ------------------------------------------------ Ookla fixed and mobile speeds
    so = SANDBOX / 'ookla' / 'ookla_stats.json'
    if so.exists():
        st = json.load(open(so))
        tag = f"{st['year']}q{st['quarter']}"
        files = [(f'ookla_speed_by_city_{tag}.csv', 'CSV, one row per city or municipality'),
                 (f'ookla_fixed_tiles_ph_{tag}.csv.gz', 'CSV (gzip), one row per map tile, fixed broadband'),
                 (f'ookla_mobile_tiles_ph_{tag}.csv.gz', 'CSV (gzip), one row per map tile, mobile')]
        for f, _ in files:
            shutil.copy(SANDBOX / 'ookla' / f, DATA / f)
        fx, mb = st['types']['fixed'], st['types']['mobile']
        period = f"Q{st['quarter']} {st['year']}"
        DATASETS.append({
            'slug': 'internet-speed-ookla', 'kind': 'built',
            'title': f'Internet speed tests by town, {period}',
            'short': 'Speedtest results from Ookla\'s open data, cut to the Philippines and summed by city and municipality.',
            'status': 'sandbox', 'rows': fx['tiles_in_ph_municipalities'] + mb['tiles_in_ph_municipalities'], 'coverage': 'Whole country',
            'source': ('Ookla, Speedtest Global Fixed and Mobile Network Performance Maps (open data on AWS)', 'https://registry.opendata.aws/speedtest-global-performance/'),
            'licence': 'CC BY-NC-SA 4.0 (non-commercial use; share derived data under the same licence)',
            'attribution': f'Speedtest® by Ookla® Global Fixed and Mobile Network Performance Maps. Based on analysis by Ookla of Speedtest Intelligence® data for {period}. Provided by Ookla and accessed {st["retrieved"]}. Ookla trademarks used under license and reprinted with permission.',
            'facts': [('Period', period), ('Fixed tiles', _n(fx['tiles_in_ph_municipalities'])), ('Fixed tests', _n(fx['tests'])),
                      ('Mobile tiles', _n(mb['tiles_in_ph_municipalities'])), ('Mobile tests', _n(mb['tests'])),
                      ('Towns with fixed tests', _n(fx['municipalities_with_tiles'])), ('Pulled', st['retrieved'])],
            'files': files,
            'about': ['Ookla publishes average download and upload speeds, latency and test counts for map tiles about 600 m across, every quarter, under an open licence. We kept the tiles whose centre falls in a Philippine barangay and summed them by city and municipality, weighting each tile by its number of tests.',
                      'This is one of the public inputs used in the lab\'s broadband connectivity study. The study\'s own outputs belong to its client and are not published here.'],
            'problems': ['Tests are taken by people who choose to run Speedtest. Towns with few tests give unstable averages; check the tests column.',
                         'A tile is placed by its centre. Tiles on a town border count for one town only.',
                         f'{_n(fx["rows_in_bbox"] - fx["tiles_in_ph_municipalities"])} fixed and {_n(mb["rows_in_bbox"] - mb["tiles_in_ph_municipalities"])} mobile tiles inside the Philippine bounding box are not inside any barangay polygon (sea, or neighbouring countries) and are dropped.',
                         'Manila\'s figures are split across its sub-municipality codes (PH13806xx), as in the boundary file.',
                         'The licence is non-commercial. Do not use these tables in paid work.'],
            'columns': [('psgc_city_municipality', 'City or municipality code (PSGC, census 2020 form)'), ('city_municipality', 'Name from the 2020 census'),
                        ('population_2020', '2020 census population'), ('fixed_tiles / mobile_tiles', 'Tiles with tests'), ('fixed_tests / mobile_tests', 'Number of tests'),
                        ('fixed_devices / mobile_devices', 'Number of devices'), ('*_avg_download_mbps', 'Test-weighted mean download speed, Mbps'),
                        ('*_avg_upload_mbps', 'Test-weighted mean upload speed, Mbps'), ('quadkey (tile files)', 'Ookla tile key, zoom 16'),
                        ('avg_d_kbps / avg_u_kbps / avg_lat_ms (tile files)', 'As Ookla publishes them')],
            'method': [f'Read only the parquet row groups whose tile_x and tile_y statistics overlap the Philippines (fixed: {fx["row_groups_read"]}, mobile: {mb["row_groups_read"]}). Placed each tile centre in a 2023 barangay polygon. Summed by city code. Script: prepare_ookla.py.'],
            'cite': f'Ookla (2026). Speedtest Global Fixed and Mobile Network Performance Maps, {period}. Subset and town summaries by BUILD, Ateneo de Manila University, PH Data Commons, version 2026-12.',
        })
        REBUILD['internet-speed-ookla'] = {
            'verdict': 'yes',
            'inputs': [(f'Ookla open data, fixed tiles {period} (parquet)', fx['source_url'], f'Read {st["retrieved"]}, no key needed'),
                       (f'Ookla open data, mobile tiles {period} (parquet)', mb['source_url'], f'Read {st["retrieved"]}, no key needed'),
                       ('2023 barangay boundaries, philippines-json-maps release 2023-4q', 'https://github.com/faeldon/philippines-json-maps', 'Commit 209763a'),
                       ('2020 census (see the census dataset)', 'https://data.humdata.org/dataset/2020-census-total-population-by-barangay_admin4', 'Downloaded 30 Oct 2025')],
            'steps': [f'Run prepare_ookla.py {st["year"]} {st["quarter"]} <boundaries> <census csv> <out>.'],
            'gaps': [],
        }

    # ------------------------------------------------ Sentinel-5P NO2 over Metro Manila
    ss = SANDBOX / 's5p' / 's5p_no2_stats.json'
    if ss.exists():
        st = json.load(open(ss))
        shutil.copy(SANDBOX / 's5p' / 's5p_no2_metro_manila_daily.csv', DATA / 's5p_no2_metro_manila_daily.csv')
        mm = st['monthly_mean_umol_m2']
        hi = max(mm, key=mm.get) if mm else ''
        lo = min(mm, key=mm.get) if mm else ''
        DATASETS.append({
            'slug': 'no2-satellite-metro-manila', 'kind': 'built',
            'title': 'Nitrogen dioxide from space, Metro Manila, daily',
            'short': 'Tropospheric NO2 measured by the Copernicus Sentinel-5P satellite over Metro Manila, one value a day.',
            'status': 'sandbox', 'rows': st['days'], 'coverage': 'Metro Manila',
            'source': ('Copernicus Sentinel-5P (ESA, EU), TROPOMI Level 2 NO2, cloud-optimised copy on AWS by MEEO', 'https://registry.opendata.aws/sentinel5p/'),
            'licence': 'Copernicus Sentinel data terms: free and open, attribution required',
            'attribution': f'Contains modified Copernicus Sentinel data ({st["start"][:4]}-{st["end"][:4]}), processed by ESA and KNMI; cloud-optimised copy by MEEO on the Registry of Open Data on AWS. Retrieved {st["retrieved"]}.',
            'facts': [('Days', _n(st['days'])), ('Days with a usable pass', _n(st['days_with_valid_pixels'])), ('From', st['start']), ('To', st['end']),
                      ('Highest month', f'{hi}: {mm.get(hi, "")} µmol/m²' if hi else ''), ('Lowest month', f'{lo}: {mm.get(lo, "")} µmol/m²' if lo else ''), ('Pulled', st['retrieved'])],
            'files': [('s5p_no2_metro_manila_daily.csv', 'CSV, one row per day')],
            'about': ['Sentinel-5P passes over the Philippines once a day, around 1:30 PM. For each day we took the pass that covered a box around Metro Manila (longitude 120.90 to 121.15, latitude 14.35 to 14.80) and averaged the tropospheric NO2 column over pixels with quality value 0.75 or higher, the filter ESA recommends.',
                      'NO2 comes mostly from vehicles, power plants and industry. A column amount is not the same as what people breathe at street level; ground sensors such as Clarity\'s measure that.'],
            'problems': ['Cloudy days have no usable pixels. Rainy-season months have fewer days.',
                         'Pixels are about 5.5 by 3.5 km at nadir, resampled here to a 0.035 degree grid. The box holds about 90 grid cells, so this is a city-wide figure, not a street-level one.',
                         'The box is a rectangle. It includes parts of Manila Bay, Rizal and Cavite.',
                         'Values are from the offline (OFFL) product. ESA reprocesses the record from time to time; a later reprocessing will give slightly different numbers.'],
            'columns': [('date', 'UTC date of the pass'), ('orbit', 'Sentinel-5P orbit number'), ('pixels_any', 'Grid cells in the box with any value'),
                        ('pixels_qa75', 'Grid cells with quality value 0.75 or higher'), ('no2_trop_umol_m2_mean', 'Mean tropospheric NO2 column, micromoles per square metre'),
                        ('no2_trop_umol_m2_max', 'Highest cell in the box'), ('source_key', 'File read on the AWS mirror')],
            'method': ['Listed each day\'s files under COGT/OFFL/L2__NO2___ on s3://meeo-s5p, read only the box window of each cloud-optimised GeoTIFF over HTTP, and kept the pass with the most good-quality cells. Script: prepare_s5p_no2.py.'],
            'cite': f'European Union, Copernicus Sentinel-5P data ({st["start"][:4]}-{st["end"][:4]}). Daily Metro Manila extract by BUILD, Ateneo de Manila University, PH Data Commons, version 2026-12.',
        })
        REBUILD['no2-satellite-metro-manila'] = {
            'verdict': 'yes',
            'inputs': [('Sentinel-5P Level 2 NO2, cloud-optimised GeoTIFFs (s3://meeo-s5p/COGT/OFFL/L2__NO2___/)', 'https://meeo-s5p.s3.amazonaws.com/?list-type=2&prefix=COGT/OFFL/L2__NO2___/&delimiter=/', f'Read {st["retrieved"]}, no key needed'),
                       ('The same data at the source: Copernicus Data Space Ecosystem', 'https://dataspace.copernicus.eu/explore-data/data-collections/sentinel-data/sentinel-5p', 'Free account needed for downloads')],
            'steps': [f'Run prepare_s5p_no2.py {st["start"]} {st["end"]} <out>.'],
            'gaps': [],
        }

    # ------------------------------------------------ StartupPulse cross-reference
    sx = SANDBOX / 'xref' / 'xref_stats.json'
    if sx.exists():
        st = json.load(open(sx))
        for f in ('startuppulse_places.csv', 'city_profiles.csv'):
            shutil.copy(SANDBOX / 'xref' / f, DATA / f)
        lv = dict(st['level'])
        DATASETS.append({
            'slug': 'startuppulse-places', 'kind': 'built',
            'title': 'Startups and tech firms by town, with local data',
            'short': 'StartupPulse organisations placed on PSGC barangay and town codes, next to population, schools, flood-control spending and internet speed.',
            'status': 'sandbox', 'rows': st['with_point_in_ph_bbox'], 'coverage': 'Whole country',
            'source': ('StartupPulse, BUILD\'s public startup directory (read only; StartupPulse stays the record)', 'https://jobenilagan.com/startuppulse/'),
            'licence': 'Directory facts as StartupPulse publishes them, with its own source notes; location data from OpenStreetMap (ODbL), Wikidata (CC0) and PSA/NAMRIA boundaries (CC BY-IGO)',
            'attribution': f'StartupPulse (BUILD, Ateneo de Manila University), github.com/jilagan/startuppulse commit {st["startuppulse_commit"][:7]}, read {st["retrieved"]}. Map data © OpenStreetMap contributors.',
            'facts': [('Organisations in StartupPulse', _n(st['organisations_in_source'])), ('With a point in the Philippines', _n(st['with_point_in_ph_bbox'])),
                      ('Placed in a barangay', _n(lv.get('barangay', 0))), ('Placed at town level only', _n(lv.get('city only (pin is a city centre)', 0))),
                      ('Towns with at least one', _n(st['cities_with_orgs'])), ('StartupPulse commit', st['startuppulse_commit'][:7]), ('Read', st['retrieved'])],
            'files': [('city_profiles.csv', 'CSV, one row per town with organisations, and its local figures'),
                      ('startuppulse_places.csv', 'CSV, one row per organisation with its PSGC codes')],
            'about': ['Every StartupPulse organisation with a map point in the Philippines, placed in a 2023 barangay polygon. Where StartupPulse marks the point as a city centre, only the town code is kept, because the barangay would be wrong.',
                      'city_profiles.csv puts each town\'s organisations next to its 2020 population, the schools in the NCR directory, DPWH flood-control contracts and Ookla internet speeds. Metro Manila\'s satellite NO2 record is in its own dataset.',
                      'StartupPulse remains the record. Fix a company there, and the next rebuild here picks it up.'],
            'problems': [f'{_n(st["organisations_in_source"] - st["with_point_in_ph_bbox"])} StartupPulse records have no map point or are abroad, so they are not here.',
                         f'{_n(lv.get("city only (pin is a city centre)", 0))} organisations are placed at town level only.',
                         'Most organisations with points come from industry association member lists (IBPAP, AAP, PSIA), not from startup sources. Counts by town reflect where those firms register their offices.',
                         'Funding sums only rounds that StartupPulse reports in US dollars. Several rounds are still flagged as unverified there.',
                         f'School counts cover Metro Manila only, matched by city name ({_n(st["schools_matched_to_city"])} of {_n(st["schools_total"])}); Manila\'s schools are not split across its sub-municipality codes and are left out.'],
            'columns': [('org_id', 'StartupPulse record ID'), ('record_kind', 'StartupPulse record, tech firm from an association list, or unverified event startup'),
                        ('geo_precision', 'How precise StartupPulse says the point is'), ('psgc_barangay', 'Barangay code (blank when only the town is known)'),
                        ('psgc_city_municipality', 'Town code'), ('placement', 'Inside a polygon, or nearest within 1 km'), ('level', 'Barangay, or town only'),
                        ('rounds / funding_usd_reported', 'Funding rounds and USD total as StartupPulse reports them'),
                        ('organisations, startups, investors, tech_firms (city_profiles)', 'Counts per town'), ('orgs_per_100k_people', 'Organisations per 100,000 people (2020)'),
                        ('schools_ncr_directory', 'Schools in the NCR school directory'), ('dpwh_flood_*', 'DPWH flood-control projects and contract cost'),
                        ('ookla_*', 'Internet speed tests, see that dataset')],
            'method': ['Read companies.json at the pinned StartupPulse commit, placed points with the same barangay map used for the DPWH data, and joined the other tables on the town code. Script: prepare_xref.py.'],
            'cite': f'BUILD, Ateneo de Manila University (2026). Startups and tech firms by town. PH Data Commons, version 2026-12, from StartupPulse commit {st["startuppulse_commit"][:7]}.',
        })
        REBUILD['startuppulse-places'] = {
            'verdict': 'yes',
            'inputs': [('StartupPulse public data, site/data/companies.json', 'https://github.com/jilagan/startuppulse', f'Commit {st["startuppulse_commit"][:7]}'),
                       ('2023 barangay boundaries, philippines-json-maps release 2023-4q', 'https://github.com/faeldon/philippines-json-maps', 'Commit 209763a'),
                       ('Other tables: census, schools, DPWH, Ookla', '../../index.html', 'This catalogue')],
            'steps': ['Run prepare_xref.py <startuppulse checkout> <boundaries> <data dir> <flood dir> <ookla town csv> <out>.'],
            'gaps': ['StartupPulse facts carry their own sources and audit flags; see each record there.'],
        }

    # ------------------------------------------------ linked sources (not hosted here)
    linked = [
        {
            'slug': 'bettergov-open-budget', 'title': 'BetterGov.ph Open Budget Data',
            'short': 'NEP and GAA line items converted to JSON by BetterGov.ph. Our national budget tables are built from it.',
            'coverage': 'National government', 'licence': 'CC0 1.0 (repository); budget figures are DBM\'s',
            'url': 'https://github.com/bettergovph/open-budget-data',
            'attribution': 'BetterGov.ph, open-budget-data, commit db1b6c2 (read 29 Nov 2026). Original figures: Department of Budget and Management.',
            'access': [('Repository', 'git clone, no key', 'https://github.com/bettergovph/open-budget-data'), ('Explorer', 'budget.bettergov.ph', 'https://budget.bettergov.ph')],
            'about': ['BetterGov.ph is a volunteer civic-tech group, not a government body. We credit it as the intermediary for our national budget tables, and DBM as the publisher.'],
        },
        {
            'slug': 'bettergov-coa-audits', 'title': 'BetterGov.ph Public Audits (COA annual financial reports)',
            'short': 'Commission on Audit annual financial reports for national agencies (1997-2025) and local governments (2002-2025), as SQLite, CSV and an API.',
            'coverage': 'National and local government', 'licence': 'MIT (code and compiled data, per the repository); reports are COA\'s',
            'url': 'https://audits.bettergov.ph',
            'attribution': 'BetterGov.ph, audits (github.com/bettergovph/audits, commit 160f7df, read 16 Dec 2026). Original reports: Commission on Audit.',
            'access': [('Web explorer', 'audits.bettergov.ph', 'https://audits.bettergov.ph'), ('API', 'REST, OpenAPI 3.1, no key', 'https://audits.bettergov.ph/docs'),
                       ('Downloads', 'SQLite and 19 CSV tables, no key', 'https://audits-assets.bettergov.ph'), ('Repository', 'Scripts and QA ledger', 'https://github.com/bettergovph/audits')],
            'about': ['Local government rows carry PSGC codes, so they can be joined to the town tables here. We link rather than copy so their own fixes reach users directly.'],
        },
        {
            'slug': 'bettergov-salaries', 'title': 'BetterGov.ph Government Salaries (COA ROSA)',
            'short': 'Salaries and allowances of senior government officials from COA\'s annual reports, 2009-2025.',
            'coverage': 'National government', 'licence': 'MIT (per the repository); reports are COA\'s',
            'url': 'https://salaries.bettergov.ph',
            'attribution': 'BetterGov.ph, salaries (github.com/bettergovph/salaries, commit 9762a1a, read 16 Dec 2026). Original reports: Commission on Audit.',
            'access': [('Web explorer', 'salaries.bettergov.ph', 'https://salaries.bettergov.ph'), ('API', 'REST, CORS-open, no key', 'https://salaries.bettergov.ph/docs'),
                       ('Repository', 'Scripts', 'https://github.com/bettergovph/salaries')],
            'about': ['Names public officials with their pay, as COA publishes it. We link to it and do not copy the names here.'],
        },
        {
            'slug': 'bettergov-open-congress', 'title': 'BetterGov.ph Open Congress Data',
            'short': 'Bills, members, committees and congresses of the Philippine Congress, as files and a graph API.',
            'coverage': 'National government', 'licence': 'CC0 1.0 (per the repository)',
            'url': 'https://github.com/bettergovph/open-congress-data',
            'attribution': 'BetterGov.ph, open-congress-data (commit 6ee48ff, read 16 Dec 2026). Original records: Senate and House of Representatives.',
            'access': [('Repository', 'git clone, no key (about 780 MB)', 'https://github.com/bettergovph/open-congress-data'), ('API', 'open-congress-api', 'https://github.com/bettergovph/open-congress-api')],
            'about': ['Linked, not copied.'],
        },
        {
            'slug': 'clarity-air-sensors', 'title': 'Clarity air-quality sensors, Metro Manila (live)',
            'short': 'PM2.5 and NO2 from the low-cost sensors Breathe Metro Manila installed with Clarity Movement, shown live on Clarity OpenMap.',
            'coverage': 'Metro Manila', 'licence': 'Not stated publicly. Clarity\'s terms for reuse of OpenMap data are not confirmed; nothing is copied here.',
            'url': 'https://openmap.clarity.io',
            'attribution': 'Clarity Movement Co. and the Breathe Metro Manila coalition.',
            'access': [('Live map', 'Clarity OpenMap, public, no sign-in', 'https://openmap.clarity.io'),
                       ('API', 'Clarity REST API; needs an API key from the network owner (Breathe Metro Manila)', 'https://clarity.io/air-quality-monitoring-solution/cloud'),
                       ('Open copy', 'OpenAQ carries some Clarity networks; needs a free OpenAQ API key', 'https://explore.openaq.org')],
            'about': ['About 40 sensors in eight Metro Manila cities. BUILD hosts Breathe Metro Manila, so the lab can ask for a key and written terms; until then this entry only points to the live map.',
                      'Pairs with the satellite NO2 record: the satellite gives a daily city-wide column, the sensors give hourly street-level readings.'],
        },
        {
            'slug': 'copernicus-cams-air-quality', 'title': 'Copernicus CAMS air-quality forecasts and reanalysis',
            'short': 'Modelled PM2.5, PM10, NO2 and ozone for the whole world, including the Philippines, from the Copernicus Atmosphere Monitoring Service.',
            'coverage': 'Whole country', 'licence': 'Licence to Use Copernicus Products (free and open, attribution required); check each dataset on the Atmosphere Data Store',
            'url': 'https://ads.atmosphere.copernicus.eu',
            'attribution': 'Generated using Copernicus Atmosphere Monitoring Service information [year]. Neither the European Commission nor ECMWF is responsible for any use of this information.',
            'access': [('Atmosphere Data Store', 'Free ECMWF account and API key needed', 'https://ads.atmosphere.copernicus.eu'),
                       ('Copernicus Data Space Ecosystem', 'Sentinel-5P and other Sentinel data; STAC catalogue; free account for downloads', 'https://dataspace.copernicus.eu')],
            'about': ['No extract yet: every CAMS route needs an account key, which the lab does not have. The satellite NO2 dataset here uses a public mirror that needs none.'],
        },
    ]
    for L in linked:
        DATASETS.append({
            'slug': L['slug'], 'kind': 'linked', 'title': L['title'], 'short': L['short'], 'status': 'linked', 'rows': None, 'coverage': L['coverage'],
            'source': (L['title'], L['url']), 'licence': L['licence'], 'attribution': L['attribution'], 'access': L['access'],
            'facts': [('Hosted here', 'No, linked'), ('Checked', '16 Dec 2026')], 'files': [], 'about': L['about'], 'problems': [], 'columns': [], 'method': [],
        })
        REBUILD[L['slug']] = {'verdict': 'yes' if 'not confirmed' not in L['licence'] and 'needed' not in ' '.join(a[1] for a in L['access'][:1]) else 'no',
                              'inputs': [(a[0] + ': ' + a[1], a[2], '') for a in L['access']], 'steps': [], 'gaps': []}
