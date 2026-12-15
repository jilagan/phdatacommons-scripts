#!/usr/bin/env python3
"""Build the static PH Data Commons site.

Usage: python3 -I scripts/build_site.py <data_dir> <site_dir> [<sandbox_data_dir>] [--with-data]
  sandbox_data_dir: if given, also builds private preview pages for sandbox datasets
  data_dir: output of prepare_data.py (CSV files and stats.json)
  site_dir: where the HTML goes. Data files are copied to site_dir/data only with --with-data.
"""
import json, shutil, sys, html
from pathlib import Path

args = [a for a in sys.argv[1:] if not a.startswith('--')]
WITH_DATA = '--with-data' in sys.argv
DATA, SITE = map(Path, args[:2])
SANDBOX = Path(args[2]) if len(args) > 2 else None   # sandbox data dir; sandbox pages are built only when given
ROOT = Path(__file__).resolve().parent.parent
S = json.load(open(DATA / 'stats.json'))
e = html.escape


def n(x):
    return f'{x:,}'


def fsize(name):
    p = DATA / name
    if not p.exists():
        return ''
    b = p.stat().st_size
    return f'{b / 1e6:.1f} MB' if b >= 1e6 else f'{b / 1e3:.0f} KB'


c, x, s, p = S['census'], S['crosswalk'], S['schools'], S['psic']
DOI = 'https://doi.org/10.5281/zenodo.25122958'
PKG_NOTE = 'Same version as the published data package (Zenodo, doi:10.5281/zenodo.25122958, CC BY 4.0). The package is the reference copy; this file is copied from it unchanged except for column names.'

DATASETS = [
    {
        'slug': 'barangay-population-2020',
        'title': 'Barangay population, 2020 census',
        'short': 'Population of every barangay on census day, 1 May 2020.',
        'status': 'sandbox', 'rows': c['rows'], 'coverage': 'Whole country',
        'source': ('Philippine Statistics Authority, 2020 Census of Population and Housing, barangay totals with 2023 P-codes, '
                   'as published on the Humanitarian Data Exchange', 'https://data.humdata.org/dataset/2020-census-total-population-by-barangay_admin4'),
        'facts': [('Reference date', '1 May 2020'), ('Barangays', n(c['rows'])),
                  ('Regions', str(c['regions'])), ('Provinces', str(c['provinces'])),
                  ('Cities and municipalities', n(c['cities_municipalities'])),
                  ('Sum of rows', n(c['population_total']))],
        'files': [('census_2020_barangay_population.csv', 'CSV')],
        'about': ['One row per barangay, as PSA counted it in 2020. We copied the figures from PSA\'s spreadsheet and changed nothing except column names. '
                  'Use this table when you need 2020 population and the 2020 barangay codes.',
                  'To put these figures on the 2023 boundary map, use the 2020 to 2023 crosswalk, which carries the same population.'],
        'problems': [
            f'The rows add up to {n(c["population_total"])}. PSA\'s published national total for 2020 is 109,035,343. We have not traced the {n(109035343 - c["population_total"])} difference.',
            'The source file has one stray row ("City of Isabela (Not a Province)") with no population. We dropped it.',
            f'Barangay names follow PSA\'s spelling in 2020. Some have changed since. The old_names column holds earlier names where PSA listed them ({n(c["with_old_names"])} rows).',
            'The licence on the HDX page for this file has not been confirmed yet.',
        ],
        'columns': [('pcode_2020', '10-digit barangay code used in 2020, with PH prefix'), ('barangay', 'Barangay name'),
                    ('old_names', 'Earlier names, if PSA listed any'), ('city_municipality', 'City or municipality'),
                    ('province', 'Province'), ('region', 'Region'), ('urban_rural', 'U or R, from the 2020 census'),
                    ('population_2020', 'Persons counted')],
        'method': ['Downloaded from HDX in October 2025 and kept unchanged. Read with a script; no figures edited. Row count and total match the copy used in the paper.'],
    },
    {
        'slug': 'barangay-crosswalk-2020-2023',
        'title': 'Barangay crosswalk, 2020 to 2023',
        'short': 'Links each barangay on the 2023 boundary map to its 2020 census record.',
        'status': 'sandbox', 'rows': x['rows'], 'coverage': 'Whole country',
        'source': ('Built by the lab from PSA 2020 census barangay codes and the PSA and NAMRIA administrative boundaries of 6 Nov 2023', ''),
        'facts': [('2023 barangays', n(x['rows'])),
                  ('2020 barangays joined', f'{n(x["census_joined"])} of {n(x["census_barangays"])}'),
                  ('Matched by code', n(x['match_types'].get('PCODE_EXACT', 0))),
                  ('No 2020 record', n(x['rows_without_census'])),
                  ('Codes used twice', n(x['codes_used_twice'])),
                  ('Version', '12 Dec 2026')],
        'files': [('barangay_crosswalk_2020_2023.csv', 'CSV')],
        'about': ['Barangay codes changed between the 2020 census and the 2023 boundary release. This table says which 2020 record each 2023 barangay corresponds to, and how it was matched.',
                  'Rows matched by code are the safest. Check the others before you rely on them. The 2020 population of the matched record is included, so you can map it on 2023 boundaries.',
                  'Same version as the published data package (Zenodo, doi:10.5281/zenodo.25122958, CC BY 4.0), with the 2020 names and population joined from the census file on pcode_2020.'],
        'match_types': x['match_types'],
        'explain': {
            'PCODE_EXACT': 'Same 10-digit code in both years, and the names agree',
            'NAME_NORMALIZED': 'Matched on barangay and city name after normalizing spelling',
            'AUDIT_NAME_CITY': 'Matched on name and city in the November 2026 audit (had been labelled a new barangay)',
            'FIX_NAME_CITY': 'Matched on name within the same town in the December 2026 repair',
            'POST_2020_BARANGAY': 'No 2020 census record; likely created after the 2020 census',
            'FIX_UNMATCHED_NAME_CONFLICT': 'Code match removed because the names disagree; no same-name 2020 record found',
            'AUDIT_CODE_REASSIGNED': 'Code join corrected in the November 2026 audit',
            'FUZZY_NAME_MATCH': 'Matched on a close but not exact name',
            'AUDIT_UNRESOLVED': 'Audits could not settle the match; left without a 2020 code',
        },
        'problems': [
            f'{n(x["census_not_joined"])} census barangays, holding {n(x["population_not_joined"])} people, are not linked to any 2023 barangay. Joined and left-out population add up to the census total of {n(x["census_population"])}.',
            f'{n(x["rows_without_census"])} 2023 barangays have no 2020 record: {n(x["match_types"].get("POST_2020_BARANGAY", 0))} likely created after 2020, {n(x["match_types"].get("FIX_UNMATCHED_NAME_CONFLICT", 0))} where the names disagree and no same-name record exists, and {n(x["match_types"].get("AUDIT_UNRESOLVED", 0))} unresolved. We have not confirmed each "created after 2020" row.',
            'Five code matches still join barangays whose names differ. Four are spelling variants (Liuan/Liwan, Dipili/Depili, Alucao Weste, Barangay North (29)). One, Bagumbong (2023) and Bagong (2020) in Mamasapano, is doubtful.',
            'Codes in BARMM were reassigned between 2020 and 2023. In the December 2026 repair, 66 code matches whose names disagreed were removed and 261 units rematched by name within the same town. A human check of 15 such rows found 12 were different places.',
        ],
        'columns': [('pcode_2023', 'Barangay code on the 2023 boundary map'), ('barangay_2023', 'Name on the 2023 map'),
                    ('city_municipality_2023', 'City or municipality on the 2023 map'), ('pcode_2020', '2020 census code, blank if none'),
                    ('barangay_2020', 'Name in the 2020 census'), ('city_municipality_2020', 'City or municipality in the 2020 census'),
                    ('population_2020', '2020 population of the matched record'), ('match_type', 'How the row was matched (see table above)'), ('audit_note', 'What the November or December 2026 audit changed'),
                    ('previous_pcode_2020', '2020 code before the change, if any'), ('previous_match_type', 'match_type before the change, if any')],
        'method': ['Matched in passes: same code, same normalized name and city, then rows left over. Run with a script, no model calls.',
                   'Audited in November 2026 (all name matches checked by rule, samples checked by hand) and repaired in December 2026 after a second human rater checked 30 rows.'],
    },
    {
        'slug': 'ncr-school-directory',
        'title': 'NCR school directory',
        'short': 'Public and private schools in Metro Manila, merged from three DepEd lists.',
        'status': 'sandbox', 'rows': s['rows'], 'coverage': 'National Capital Region',
        'source': ('DepEd SY 2020-2021 Masterlist of Schools, the DepEd NCR list of recognized private schools, and the eBEIS school list',
                   'https://www.deped.gov.ph/wp-content/uploads/2021/06/SY-2020-2021-Masterlist-of-Schools-Address-only-1-1.pdf'),
        'facts': [('Schools', n(s['rows'])), ('Records merged', f'{n(s["merged_away"])} into {n(s["merge_groups"])} groups'),
                  ('With a DepEd school ID', n(s['with_school_id'])),
                  ('With a street-level point', n(s['with_street_point'])),
                  ('City centre only', n(s['city_centre_only'])),
                  ('Version', '12 Dec 2026')],
        'files': [('ncr_school_directory.csv', 'CSV')],
        'about': ['Schools in the 16 cities and one municipality of Metro Manila. It combines the 2020-2021 DepEd masterlist (read from a 544-page PDF), DepEd NCR\'s list of recognized private schools, and the eBEIS list.',
                  f'Records that are the same school were merged in a second pass: by school ID and name ({n(s["merge_groups_by_basis"]["id and name"])} groups), ID only ({n(s["merge_groups_by_basis"]["id only"])}), or name and city ({n(s["merge_groups_by_basis"]["name and city"])}). source_lists says which lists each school came from.',
                  PKG_NOTE],
        'by_source': {'In one list': s['by_source_count']['1'], 'In two lists': s['by_source_count']['2'], 'In all three lists': s['by_source_count']['3']},
        'by_city': s['by_city'],
        'problems': [
            f'{n(s["city_centre_only"])} schools could only be placed at the centre of their city. We removed those coordinates.',
            f'{n(s["outside_ncr"])} records listed under San Pedro (Laguna) are outside NCR and were set aside.',
            f'{s["kept_apart_groups"]} groups share a name and city but carry two different school IDs. They are kept apart.',
            'DepEd\'s SY 2024-25 report, as compiled by TeacherPH, counts 2,541 schools in NCR. This list has more. It mixes school years and may include private schools that have closed.',
            'Points come from OpenStreetMap address search. We have not checked them street by street.',
            'School-head names in the original lists are not included.',
        ],
        'columns': [('school_id', 'DepEd school ID, blank if none could be read'), ('name', 'School name'), ('address', 'Address as listed'),
                    ('barangay', 'Barangay, where listed'), ('city', 'City or municipality, one name per LGU'), ('grade_level', 'Grades offered, where listed'),
                    ('source_lists', 'Which DepEd lists the school appears in'), ('records_merged', 'How many source records were merged into this row'),
                    ('merge_basis', 'What the merge was based on'), ('latitude', 'Blank if only the city centre was found'),
                    ('longitude', 'Blank if only the city centre was found'), ('location_quality', 'street, name search, or city centre only')],
        'method': ['PDF read with a custom table parser; web lists scraped with a browser script; addresses geocoded with OpenStreetMap Nominatim. No model calls in the merge.',
                   'A second rater checked 30 merge groups by hand.'],
    },
    {
        'slug': 'psic-2019',
        'title': 'Philippine Standard Industrial Classification 2019',
        'short': 'PSA\'s list of industry codes, from section down to sub-class, as a table.',
        'status': 'sandbox', 'rows': p['rows'], 'coverage': 'Classification',
        'source': ('Philippine Statistics Authority, 2019 Philippine Standard Industrial Classification (PDF)', ''),
        'facts': [('Rows', n(p['rows'])), ('Sections', str(p['levels'].get('section', 0))), ('Divisions', str(p['levels'].get('division', 0))),
                  ('Groups', str(p['levels'].get('group', 0))), ('Classes', str(p['levels'].get('class', 0))), ('Sub-classes', n(p['levels'].get('subclass', 0))),
                  ('Version', '12 Dec 2026')],
        'files': [('psic_2019.csv', 'CSV')],
        'about': ['Every code in the 2019 PSIC with its title, its place in the hierarchy, the PSIC 1994, ISIC Rev. 4 and ACIC codes it maps to, and its description, inclusions and exclusions.',
                  f'This is the second pass. The first pass missed {n(p["rows"] - p["first_pass_rows"])} entries and cut many titles short; this one was rebuilt from the PDF layout by script and checked against a second PDF reader.',
                  PKG_NOTE],
        'problems': [
            f'Sub-class {", ".join(p["subclass_missing_mapping"])} has no mapping code in the PDF itself ("B06800 part" only).',
            f'{p["contents_page_differs"]} section and division titles differ from the PDF\'s contents page. We keep the title as printed at the entry; the contents page has typos ("FORESTRYAND", "ACTIVITES").',
            'Section rows carry no codes from other classifications.',
        ],
        'columns': [('code', 'PSIC code'), ('level', 'section, division, group, class or subclass'), ('title', 'Title'),
                    ('section', 'Section letter'), ('division', 'Division code'), ('group', 'Group code'), ('class', 'Class code'),
                    ('psic1994', 'PSIC 1994 code(s)'), ('isic4', 'ISIC Rev. 4 code'), ('acic', 'ACIC code'),
                    ('description', 'Text below the title'), ('inclusions', 'Inclusions'), ('exclusions', 'Exclusions'), ('page', 'PDF page')],
        'method': ['Text read from the PDF layout by script. Checked against a second PDF reader (PyMuPDF): titles 2,233 of 2,233, mapping codes 1,360 of 1,360 and text fields 961 of 961 agree.'],
    },
    {
        'slug': 'startups',
        'title': 'Philippine startup and investor database',
        'short': 'Startups, investors and support organizations, with funding rounds and news.',
        'status': 'prep', 'rows': None, 'coverage': 'Philippines and abroad',
        'source': ('StartupPulse, the lab\'s live startup database, rebuilt from the old StartupPulse database', 'https://claude.ai/artifact/DpfJvT6oRUk5JAVA8xhC6d'),
        'facts': [('Organizations', '720'), ('People', '341'), ('Typed relationships', '577'), ('News articles', '2,357'), ('Records fixed after rating', '21 (12 Dec 2026)'), ('Counts as of', '12 Dec 2026, frozen copy')],
        'files': [],
        'about': ['The database lives in its own app, StartupPulse, linked above: directory, company and person pages, funding rounds, news, merge tool and change log. Students add and edit records there.',
                  'The copy reported in the extraction-pipeline paper (Case 4) is kept frozen as the paper\'s record: https://claude.ai/artifact/FWNujUFF6eXd4S5xatJcHo. The counts on this page are from that frozen copy; the live app may differ.',
                  'Duplicates have been merged, entity types fixed to one list of 15, and investment, founding, partnership and acquisition links stored separately. A download will be listed here once a cleaned export passes the release check.'],
        'problems': ['185 records hold only a name. 10 of 348 startups have a founding year.',
                     'Records that came from hard-coded VC portfolio lists are flagged unverified; some may carry the wrong country.',
                     'Some investors still appear twice (Wavemaker, Coatue, a16z and Andreessen Horowitz, and others).'],
        'columns': [], 'method': [],
    },
]

if SANDBOX:
    import csv as _csv
    bs = json.load(open(SANDBOX / 'budget' / 'budget_stats.json'))
    bt = list(_csv.DictReader(open(SANDBOX / 'budget' / 'budget_totals.csv')))
    def tr(v):
        return f'{float(v) / 1e9:,.3f}' if v not in ('', None) else ''
    gaa20 = next(t for t in bt if t['budget_type'] == 'GAA' and t['fiscal_year'] == '2020')
    dbl = sum(1 for t in bt if float(t['sum_of_all_source_rows_thousand_php']) > float(t['sum_of_rows_thousand_php']) * 1.5)
    DATASETS.append({
        'slug': 'national-budget', 'title': 'National budget, 2020 to 2026',
        'short': 'Every line of the National Expenditure Program and the General Appropriations Act, one table per year.',
        'status': 'sandbox', 'rows': sum(v.get('line item', 0) + v.get('no agency code', 0) for v in bs['files'].values()), 'coverage': 'National government',
        'source': ('Department of Budget and Management (DBM), National Expenditure Program and General Appropriations Act; files obtained through BetterGov.ph, which is not a government body', ''),
        'facts': [('Files', str(len(bt))), ('Years', 'NEP 2020-2026, GAA 2020-2025'), ('Amounts in', 'thousand pesos'), ('Saved', '29 Nov 2026')],
        'files': [],
        'about': ['One table per budget document and year, with agency, region, fund and expense names decoded from their UACS codes. Amounts are in thousand pesos, as DBM publishes them.',
                  'Each source file carries a grand-total row and empty heading rows. We drop those, so the remaining rows add up to the budget total.'],
        'totals': bt,
        'problems': [
            f'Adding up every row of the source double-counts the budget in {dbl} of the {len(bt)} files, because a grand-total row sits beside the line items. Our tables drop those rows. Across the {len(bt)} files the rows then add up to ₱{sum(float(t["sum_of_rows_thousand_php"]) for t in bt) / 1e9:,.1f} trillion; with every source row, ₱{sum(float(t["sum_of_all_source_rows_thousand_php"]) for t in bt) / 1e9:,.1f} trillion. BetterGov\'s README gives ₱106.9 trillion, which we could not reproduce.',
            f'The GAA 2020 file adds up to ₱{tr(gaa20["sum_of_rows_thousand_php"])} trillion, against a 2020 budget of ₱4.1 trillion. It has no automatic appropriations and no grand-total row. It is incomplete.',
            'Line items carry a region code, not a province, city or barangay. The budget cannot be mapped below region.',
            'About 60 rows a year have no agency code. They are automatic appropriations such as interest payments and the National Tax Allotment. They are kept and marked.',
            'The NEP 2026 file uses funding codes in a format the UACS lookup does not contain, so its funding source names are blank.',
            'A few hundred rows a year carry an agency code that is not in the UACS organization list, so the agency name is blank.',
            'Every figure comes from BetterGov\'s conversion. We have not yet checked it against DBM\'s own files.',
        ],
        'columns': [('fiscal_year', 'Budget year'), ('budget_type', 'NEP or GAA'), ('row_id', 'BetterGov row ID'), ('prexc_fpap_id', 'Program, activity or project code'),
                    ('description', 'Line description'), ('department', 'Department'), ('org_uacs_code', 'Agency or operating unit code'), ('org_name', 'Agency or operating unit'),
                    ('region_code', 'UACS region code'), ('region', 'Region'), ('funding_uacs_code', 'Fund code'), ('funding_source', 'Fund name'),
                    ('object_uacs_code', 'Expense code'), ('object_name', 'Expense name'), ('amount_thousand_php', 'Amount, thousand pesos'),
                    ('row_kind', '"line item", or "no agency code" for automatic appropriations')],
        'method': ['Read the converted JSON files at the saved commit. Dropped grand-total rows and heading rows with no amount. Decoded codes with BetterGov\'s copies of the UACS tables.'],
    })
    fp = SANDBOX / 'flood_spp' / 'dpwh_flood_stats.json'
    fs = json.load(open(fp)) if fp.exists() else None
    if fs:
        # copy the tables next to the other data files so they are listed and shipped like them
        for nm in ('dpwh_flood_projects.csv', 'dpwh_flood_by_city.csv'):
            shutil.copy(SANDBOX / 'flood_spp' / nm, DATA / nm)
        mc = fs['municipality_check']
        DATASETS.append({
            'slug': 'dpwh-flood-control', 'title': 'DPWH flood-control projects',
            'short': 'Flood-control contracts of the Department of Public Works and Highways, placed on barangays, with 2020 population by town.',
            'status': 'sandbox', 'rows': fs['rows_in_source'], 'coverage': 'Whole country',
            'source': ('Department of Public Works and Highways (DPWH) project records, as published on the Sumbong sa Pangulo site; taken from a public GitHub copy', 'https://github.com/rukku/sumbongsapangulo.ph-datasets'),
            'facts': [('Project components', n(fs['rows_in_source'])), ('Contracts', n(fs['distinct_contract_ids'])),
                      ('Placed in a barangay', n(fs['placed_in_barangay'] + fs['placed_nearest_within_1km'])),
                      ('Cities and municipalities', n(fs['cities_with_projects'])),
                      ('Contract cost, total', f'₱{fs["contract_cost_total_php"] / 1e9:,.1f} billion'),
                      ('Infrastructure years', '2018-2025'), ('Pulled', '15 Dec 2026')],
            'files': [('dpwh_flood_projects.csv', 'CSV, one row per project component'), ('dpwh_flood_by_city.csv', 'CSV, totals by city or municipality')],
            'about': ['Every flood-control project component the Sumbong sa Pangulo site published in 2025, with its point placed on the 2023 barangay map and the 2020 population of its city or municipality.',
                      'This is a fresh pull from public copies, made on 15 Dec 2026. It is not the full DPWH pull of 29 Nov 2026 (268,347 projects, 30,306 in flood categories), which is saved in the lab\'s files and will replace it. This copy holds only the 9,855 components that site listed.',
                      'A project\'s point is where DPWH plotted it; the area it serves can be larger.'],
            'problems': [
                f'{n(fs["placed_nearest_within_1km"])} points fall just outside every barangay polygon, mostly on coasts and riverbanks where the simplified boundaries cut corners. We placed them in the nearest barangay within 1 km and marked them in location_check. {n(fs["more_than_1km_from_any_barangay"])} are further than 1 km and are not placed.',
                f'For {n(mc.get("differs", 0))} projects the point falls in a different city or municipality from the one DPWH lists. Some sit on a town border; some points may be wrong. See municipality_check.',
                f'{n(fs["contract_ids_on_more_than_one_row"])} contract IDs appear on more than one row: a contract can cover several project components.',
                f'{n(fs["same_description_and_year_rows"])} rows share a description and year with another row.',
                'Coverage is uneven by year: most rows are 2022 to 2024, with few before 2021 and 35 in 2025.',
                'Per-person figures for small towns are large and swing with one contract.',
                'Every record comes through the Sumbong sa Pangulo site and a volunteer GitHub copy. We have not yet checked it against DPWH\'s own portal.',
            ],
            'columns': [('contract_id', 'DPWH contract ID'), ('project_id', 'DPWH project ID'), ('component_id', 'Project component ID'), ('description', 'Project description'),
                        ('type_of_work', 'Type of work'), ('infra_type', 'Infrastructure type'), ('program', 'Program'), ('infra_year', 'Infrastructure program year'),
                        ('funding_year', 'Funding year'), ('approved_budget_php', 'Approved budget for the contract, pesos'), ('contract_cost_php', 'Contract cost, pesos'),
                        ('contractor', 'Contractor'), ('start_date', 'Start date as listed'), ('completion_date_original', 'Original completion date'),
                        ('completion_date_actual', 'Actual completion date'), ('region_as_listed', 'Region as DPWH lists it'), ('province_as_listed', 'Province as listed'),
                        ('municipality_as_listed', 'City or municipality as listed'), ('legislative_district', 'Congressional district'),
                        ('engineering_office', 'District engineering office'), ('latitude', 'Latitude'), ('longitude', 'Longitude'),
                        ('psgc_barangay', 'Barangay PSGC code at the point'), ('barangay', 'Barangay'), ('psgc_city_municipality', 'City or municipality code'),
                        ('city_municipality', 'City or municipality at the point'), ('location_check', 'How the point was placed'),
                        ('municipality_check', 'Whether the point\'s town matches the listed town'), ('same_description_and_year_as_another', '"yes" if another row has the same description and year')],
            'method': ['Took the GeoJSON at commit 6bab47b of github.com/rukku/sumbongsapangulo.ph-datasets unchanged. Placed each point in a 2023 barangay polygon from github.com/faeldon/philippines-json-maps (release 2023-4q, simplified OCHA COD-AB boundaries by NAMRIA and PSA, CC BY-IGO). Summed 2020 census population by city or municipality code.'],
        })
    else:
        DATASETS.append({
            'slug': 'dpwh-flood-control', 'title': 'DPWH flood-control projects',
            'short': 'Flood-control contracts of the Department of Public Works and Highways, placed on barangays.',
            'status': 'sandbox', 'rows': None, 'coverage': 'Whole country',
            'source': ('Department of Public Works and Highways (DPWH) project records', ''),
            'facts': [], 'files': [], 'about': ['Not built in this run.'], 'problems': [], 'columns': [], 'method': [],
        })

# ---------------------------------------------------------------- rebuild from public sources
# verdict: yes = every input is public and named with a version; partly = some step needs a lab-only file or script; no = not yet
SCRIPTS_NOTE = 'The lab scripts named below are in the PH Data Commons repository, which is private for now. Scripts marked "Zenodo" are public in the paper\'s data package.'
REBUILD = {
    'barangay-population-2020': {
        'verdict': 'yes',
        'inputs': [('PSA 2020 census barangay totals, file 2020-census-total-popn-brgy_adm4_new-pcode.xlsx, sheet "2020 CPH"', 'https://data.humdata.org/dataset/2020-census-total-population-by-barangay_admin4',
                    'Downloaded 30 Oct 2025. Lab copy SHA-256 f98dff5d5c6d87f5ed016954d362069508ac4f9e5316a9c1e8d84b4e004f49cc')],
        'steps': ['Download the workbook from the HDX page.', 'Run prepare_data.py (reads the workbook) or prepare_package.py (reads its text) to get census_2020_barangay_population.csv. Expect 41,983 rows adding up to 108,817,812.'],
        'gaps': ['This build read the lab\'s saved copy. We have not yet compared it byte for byte with the file HDX serves today. If HDX has replaced the file, its checksum will differ from the one above.'],
    },
    'barangay-crosswalk-2020-2023': {
        'verdict': 'partly',
        'inputs': [('2020 census workbook (see the census dataset)', 'https://data.humdata.org/dataset/2020-census-total-population-by-barangay_admin4', 'Downloaded 30 Oct 2025'),
                   ('PSA and NAMRIA boundaries, phl_adm_psa_namria_20231106_GDB.gdb.zip (OCHA COD-AB)', 'https://data.humdata.org/dataset/cod-ab-phl', 'Version of 6 Nov 2023; saved 29 Nov 2026, SHA-256 acbdc031e155f67c96988bfa1e301ecc7fa26f6fb794171cea98baef88a8d423'),
                   ('Data package: crosswalk_before_repair.csv, rematch.py, audit files', 'https://doi.org/10.5281/zenodo.25122958', 'Published 12 Dec 2026, CC BY 4.0')],
        'steps': ['From the package, run rematch.py on crosswalk_before_repair.csv and the census workbook (Zenodo). This gives crosswalk_after_repair.csv.', 'Run prepare_package.py to rename columns and join 2020 names and population.'],
        'gaps': ['The first build (February 2026) was done by a lab script written inside a client project. That script is not public, so the table can be rebuilt from the November audit onward, not from the raw boundaries.'],
    },
    'ncr-school-directory': {
        'verdict': 'partly',
        'inputs': [('DepEd SY 2020-2021 Masterlist of Schools (PDF, 544 pages)', 'https://www.deped.gov.ph/wp-content/uploads/2021/06/SY-2020-2021-Masterlist-of-Schools-Address-only-1-1.pdf', 'Read October 2025'),
                   ('DepEd NCR list of recognized private schools (web page)', 'https://www.depedncr.com.ph/recognitions-recognition/', 'Scraped 27-28 Oct 2025'),
                   ('eBEIS school masterlist (web)', 'https://ebeis.deped.gov.ph/', 'Scraped October 2025'),
                   ('Data package: ncr_schools_pass2.csv, schools_pass2.py, merge groups, audit files', 'https://doi.org/10.5281/zenodo.25122958', 'Published 12 Dec 2026, CC BY 4.0')],
        'steps': ['Parse the PDF and scrape the two web lists; merge and geocode with OpenStreetMap Nominatim (first pass, 3,854 records).', 'Run schools_pass2.py on that file (Zenodo) to get the 3,071 schools.'],
        'gaps': ['The first-pass file (ncr_schools_merged.json, 3,854 records) is not public. It holds school-head names, so it needs those removed before it can be deposited.',
                 'The two web lists change over time and were not archived publicly. A rerun today would scrape different pages.',
                 'Nominatim results can change as OpenStreetMap is edited.'],
    },
    'psic-2019': {
        'verdict': 'yes',
        'inputs': [('PSA, 2019 Updates to the 2009 Philippine Standard Industrial Classification (PDF)', 'https://psa.gov.ph/classification/psic/', 'Downloaded March 2026'),
                   ('Data package: psic_2019_pass2.csv, psic_pass2.py, second-reader check', 'https://doi.org/10.5281/zenodo.25122958', 'Published 12 Dec 2026, CC BY 4.0')],
        'steps': ['Run pdftotext -layout on the PDF.', 'Run psic_pass2.py on the text (Zenodo). Expect 2,233 entries; compare with second_reader_check_pymupdf.json.'],
        'gaps': ['The exact PDF file name and checksum were not recorded in March 2026. Record them at the next download.'],
    },
    'national-budget': {
        'verdict': 'yes',
        'inputs': [('BetterGov open-budget-data (DBM NEP 2020-2026 and GAA 2020-2025, converted)', 'https://github.com/bettergovph/open-budget-data', 'Commit db1b6c28b30b2000eeb6cc4203d58082f80fccde (8 Oct 2025), CC0')],
        'steps': ['Fetch that commit: git fetch --depth 1 origin db1b6c28b30b2000eeb6cc4203d58082f80fccde.', 'Run prepare_budget.py. Rebuilt on 15 Dec 2026; totals match the 29 Nov build (₱67.2 trillion kept rows).'],
        'gaps': ['BetterGov is an intermediary. The figures have not been checked against DBM\'s own NEP and GAA files.'],
    },
    'dpwh-flood-control': {
        'verdict': 'yes',
        'inputs': [('Sumbong sa Pangulo flood-control projects, flood_control_projects.geojson', 'https://github.com/rukku/sumbongsapangulo.ph-datasets', 'Commit 6bab47bc15961b9200fbcf7204ade378d3e80200 (2 Sep 2025); SHA-256 f5ed09ef48b092e25ffddd59035be768355530107d2bdd94a73b0cfd65a91b9e'),
                   ('Barangay boundaries, 2023/geojson/municities/lowres (OCHA COD-AB, simplified)', 'https://github.com/faeldon/philippines-json-maps/releases/tag/2023-4q', 'Commit 209763ab80e8a3def8446fad878a726749128942'),
                   ('2020 census (see the census dataset)', 'https://data.humdata.org/dataset/2020-census-total-population-by-barangay_admin4', 'Downloaded 30 Oct 2025')],
        'steps': ['Clone both repositories at those commits.', 'Run prepare_flood_spp.py with the GeoJSON, the boundary folder and the census table. Pulled 15 Dec 2026.'],
        'gaps': ['The GitHub copy is a volunteer mirror of the Sumbong sa Pangulo site. The original site has not been archived by the lab.',
                 'The lab\'s fuller DPWH pull of 29 Nov 2026 (268,347 projects, from BetterGov\'s API) is kept only in the lab\'s files. It is not public, so this page uses the public copy.'],
    },
    'startups': {
        'verdict': 'no',
        'inputs': [('Data package: 50-record AI-labelled sample and the loader report only', 'https://doi.org/10.5281/zenodo.25122958', 'Published 12 Dec 2026')],
        'steps': [],
        'gaps': ['The database was built by extracting records from news articles and company pages with a model. The old database dump and the extraction inputs are not public.',
                 'A cleaned export, with its sources listed per record, is planned for release after the identifier check.'],
    },
}
VERDICT = {'yes': ('Yes', 'st-review'), 'partly': ('Partly', 'st-draft'), 'no': ('Not yet', 'st-prep')}


STATUS = {'review': ('Ready for review', 'st-review'), 'draft': ('Draft, known errors', 'st-draft'), 'prep': ('In preparation', 'st-prep'), 'sandbox': ('Sandbox, not public', 'st-sandbox')}


def page(title, body, depth=0, extra_head=''):
    up = '../' * depth
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="claude:search" content="A catalog of Philippine public datasets from the BUILD lab at Ateneo: barangay census and boundary crosswalk, NCR schools, industry codes, the national budget and startups. Each page lists the source, method, columns and known problems, in a ruled ledger layout.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Source+Serif+4:opsz,wght@8..60,400;8..60,600&family=Public+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{up}style.css">
{extra_head}
</head>
<body>
<header class="mast">
  <div class="wrap mast-in">
    <a class="brand" href="{up}index.html">PH Data Commons</a>
    <span class="by">Ateneo BUILD</span>
  </div>
</header>
<main class="wrap">
{body}
</main>
<footer class="wrap foot">
  <p>PH Data Commons is run by BUILD, John Gokongwei School of Management, Ateneo de Manila University. Each dataset page lists its sources and known problems.</p>
  <p class="draftnote">Private preview. Not yet released.{' Includes sandbox datasets.' if SANDBOX else ''}</p>
</footer>
</body>
</html>
'''


# ---------------------------------------------------------------- index
rows = []
for d in DATASETS:
    lab, cls = STATUS[d['status']]
    rows.append(f'''<tr>
<td class="t"><a href="d/{d['slug']}/index.html">{e(d['title'])}</a><span class="sub">{e(d['short'])}</span></td>
<td class="num{'' if d['rows'] else ' none'}">{n(d['rows']) if d['rows'] else '&mdash;'}</td>
<td>{e(d['coverage'])}</td>
<td><span class="st {cls}">{lab}</span></td>
<td><a href="d/{d['slug']}/index.html#rebuild" class="st {VERDICT[REBUILD[d['slug']]['verdict']][1]}">{VERDICT[REBUILD[d['slug']]['verdict']][0]}</a></td>
</tr>''')
body = f'''
<section class="intro">
  <h1>Philippine public data, with the problems written down.</h1>
  <p>Datasets the lab has collected or built from government sources. Every page says where the data came from, how it was made, and what is wrong with it that we know of.</p>
</section>
<table class="ledger">
<thead><tr><th>Dataset</th><th class="num">Rows</th><th>Coverage</th><th>Status</th><th>Rebuild from public sources</th></tr></thead>
<tbody>
{''.join(rows)}
</tbody>
</table>
<section class="legend">
  <p><span class="st st-review">Ready for review</span> Checked against its sources. Problems are listed on the page.</p>
  <p><span class="st st-draft">Draft, known errors</span> Usable for codes and counts. Check text fields against the source.</p>
  <p><span class="st st-prep">In preparation</span> Not available yet.</p>
  {'<p><span class="st st-sandbox">Sandbox, not public</span> New data under check. Shown only in this private preview.</p>' if SANDBOX else ''}
</section>
'''
SITE.mkdir(parents=True, exist_ok=True)
(SITE / 'index.html').write_text(page('PH Data Commons', body))


# ---------------------------------------------------------------- dataset pages
def dl(items):
    return '<dl class="facts">' + ''.join(f'<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>' for k, v in items) + '</dl>'


for d in DATASETS:
    lab, cls = STATUS[d['status']]
    src_name, src_url = d['source']
    src = f'<a href="{e(src_url)}">{e(src_name)}</a>' if src_url else e(src_name)
    parts = [f'''<nav class="crumb"><a href="../../index.html">All datasets</a></nav>
<header class="dhead">
  <span class="st {cls}">{lab}</span>
  <h1>{e(d['title'])}</h1>
  <p class="lede">{e(d['short'])}</p>
  <p class="src"><span class="lbl">Source</span> {src}</p>
</header>
<div class="cols">
<div class="main">''']
    for para in d['about']:
        parts.append(f'<p>{e(para)}</p>')
    if d.get('map'):
        parts.append('''<figure class="mapfig">
<div id="map" aria-label="Map of schools with a street-level location"></div>
<figcaption><span class="key k1"></span> School with a street-level location <span class="key k2"></span> Likely duplicate. Schools placed only at their city centre are not shown.</figcaption>
</figure>''')
    if d['problems']:
        parts.append('<h2 id="problems">Known problems</h2><ol class="problems">' + ''.join(f'<li>{e(t)}</li>' for t in d['problems']) + '</ol>')
    if d.get('match_types'):
        parts.append('<h2>How rows were matched</h2><table class="plain"><thead><tr><th>match_type</th><th>Meaning</th><th class="num">Rows</th></tr></thead><tbody>'
                     + ''.join(f'<tr><td class="code">{e(k)}</td><td>{e(d["explain"].get(k, ""))}</td><td class="num">{n(v)}</td></tr>' for k, v in d['match_types'].items())
                     + '</tbody></table>')
    if d.get('by_source'):
        parts.append('<h2>Rows by source list</h2><table class="plain"><tbody>'
                     + ''.join(f'<tr><td>{e(k)}</td><td class="num">{n(v)}</td></tr>' for k, v in d['by_source'].items()) + '</tbody></table>')
    if d.get('by_city'):
        mx = max(d['by_city'].values())
        parts.append('<h2>Rows by city</h2><table class="plain bars"><tbody>'
                     + ''.join(f'<tr><td>{e(k)}</td><td class="num">{n(v)}</td><td class="bar"><span style="width:{100 * v / mx:.1f}%"></span></td></tr>' for k, v in d['by_city'].items())
                     + '</tbody></table>')
    pv = ROOT / 'provenance' / f"{d['slug']}.json"
    if pv.exists():
        P = json.load(open(pv))
        items = []
        for st in P['chain']:
            who = e(st.get('who', ''))
            tag = ''
            if st.get('official') is True:
                tag = '<span class="tag tag-off">Official source</span>'
            elif st.get('official') is False:
                tag = '<span class="tag tag-non">Not a government body</span>' if 'BetterGov' in st.get('who', '') else '<span class="tag tag-non">Not official</span>'
            bits = []
            for k, lab in (('what', ''), ('when', ''), ('url', ''), ('commit', 'Commit '), ('licence', 'Licence: '), ('file', 'File '), ('rows', 'Rows: '),
                           ('rows_in', 'Rows in: '), ('rows_out', 'Rows out: '), ('script', 'Script '), ('note', '')):
                v = st.get(k)
                if v in (None, ''):
                    continue
                if k == 'url':
                    bits.append(f'<a href="{e(v)}">{e(v)}</a>')
                elif k in ('file', 'script', 'commit'):
                    bits.append(f'{lab}<code>{e(str(v))}</code>')
                else:
                    bits.append(e(lab + (f'{v:,}' if isinstance(v, int) else str(v))))
            if st.get('sha256'):
                bits.append(f'SHA-256 <code title="{e(st["sha256"])}">{e(st["sha256"][:16])}…</code>')
            items.append(f'<li><span class="pstep">{e(st.get("step", ""))}</span> {who} {tag}<span class="pd">{" · ".join(bits)}</span></li>')
        parts.append('<h2 id="provenance">Where this came from</h2><ol class="prov">' + ''.join(items) + '</ol>')
    if d.get('totals'):
        parts.append('<h2>Totals by file</h2><table class="plain"><thead><tr><th>File</th><th class="num">Rows add up to, ₱ trillion</th><th class="num">Grand-total row, ₱ trillion</th><th class="num">All source rows, ₱ trillion</th></tr></thead><tbody>'
                     + ''.join(f'<tr><td class="code">{t["budget_type"]} {t["fiscal_year"]}</td><td class="num">{tr(t["sum_of_rows_thousand_php"])}</td><td class="num">{tr(t["grand_total_thousand_php"]) or "none"}</td><td class="num">{tr(t["sum_of_all_source_rows_thousand_php"])}</td></tr>' for t in d['totals'])
                     + '</tbody></table>')
    rb = REBUILD.get(d['slug'])
    if rb:
        vl, vc = VERDICT[rb['verdict']]
        h = [f'<h2 id="rebuild">Rebuild from public sources</h2><p><span class="st {vc}">{vl}</span> {e(SCRIPTS_NOTE)}</p>']
        h.append('<table class="plain"><thead><tr><th>Public input</th><th>Version and retrieval</th></tr></thead><tbody>'
                 + ''.join(f'<tr><td><a href="{e(u)}">{e(nm)}</a></td><td>{e(v)}</td></tr>' for nm, u, v in rb['inputs']) + '</tbody></table>')
        if rb['steps']:
            h.append('<h3>Steps</h3><ol>' + ''.join(f'<li>{e(t)}</li>' for t in rb['steps']) + '</ol>')
        if rb['gaps']:
            h.append('<h3>What is not public yet</h3><ul>' + ''.join(f'<li>{e(t)}</li>' for t in rb['gaps']) + '</ul>')
        parts.append(''.join(h))
    if d['columns']:
        parts.append('<h2>Columns</h2><table class="plain"><tbody>'
                     + ''.join(f'<tr><td class="code">{e(k)}</td><td>{e(v)}</td></tr>' for k, v in d['columns']) + '</tbody></table>')
    if d['method']:
        parts.append('<h2>How it was made</h2>' + ''.join(f'<p>{e(t)}</p>' for t in d['method']))
    parts.append('</div><aside class="side">')
    parts.append(dl(d['facts']))
    if d['files']:
        parts.append('<h3>Download</h3><ul class="files">' + ''.join(
            f'<li><button type="button" class="dl" data-f="../../data/{e(f)}">{e(f)}</button><span>{e(kind)} &middot; {fsize(f)}</span></li>' for f, kind in d['files']) + '</ul>')
        parts.append('<h3>Cite</h3><p class="cite">BUILD, Ateneo de Manila University (2026). <i>' + e(d['title']) + '</i>. PH Data Commons. Version 2026-12. Data package: <a href="https://doi.org/10.5281/zenodo.25122958">doi:10.5281/zenodo.25122958</a>.</p>')
    parts.append('</aside></div>')
    head = ''
    body = '\n'.join(parts)
    if d['files']:
        body += '\n<p class="dlmsg" id="dlmsg" role="status"></p><script src="../../dl.js"></script>'
    if d.get('map'):
        head = '<link rel="stylesheet" href="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.css">'
        body += '\n<script src="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js"></script>\n<script src="../../map.js"></script>'
    out = SITE / 'd' / d['slug']
    out.mkdir(parents=True, exist_ok=True)
    (out / 'index.html').write_text(page(d['title'] + ' | PH Data Commons', body, depth=2, extra_head=head))

shutil.copy(ROOT / 'site_src' / 'style.css', SITE / 'style.css')
shutil.copy(ROOT / 'site_src' / 'dl.js', SITE / 'dl.js')
if WITH_DATA:
    (SITE / 'data').mkdir(exist_ok=True)
    for f in DATA.iterdir():
        if f.suffix in ('.csv', '.geojson'):
            shutil.copy(f, SITE / 'data' / f.name)
print('built', SITE)
