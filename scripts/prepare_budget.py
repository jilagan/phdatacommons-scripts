#!/usr/bin/env python3
"""National budget (GAA and NEP), 2020-2026, from BetterGov.ph's open-budget-data (CC0).

Usage: python3 -I scripts/prepare_budget.py <open_budget_data_dir> <out_dir>
  open_budget_data_dir: a clone of github.com/bettergovph/open-budget-data
  out_dir: where budget_<type>_<year>.csv.gz, budget_totals.csv and budget_stats.json go

Reads the clone only. Amounts are in thousand pesos, as in DBM's files.
"""
import csv, glob, gzip, io, json, subprocess, sys, collections
from pathlib import Path

SRC, OUT = map(Path, sys.argv[1:3])
OUT.mkdir(parents=True, exist_ok=True)
D = SRC / 'data'


def load(p):
    return json.load(open(D / p, encoding='utf-8'))


orgs = {o['uacs_code']: o for o in load('organization/organizations.json')}
depts = {d.get('code') or d.get('department_code'): d.get('description') for d in load('organization/departments.json')}
funds = {f['uacs_code']: f['description'] for f in load('funding_source/funding_sources.json')}
objs = {o['uacs_code']: o['description'] for o in load('object_code/sub_objects.json')}
obj8 = {o['uacs_code']: o['description'] for o in load('object_code/objects.json')}


def obj_name(code):
    # 10-digit sub-object; codes ending in 00 have no sub-object, so fall back to the 8-digit object
    if not code:
        return ''
    return objs.get(code) or (obj8.get(code[:8], '') if code.endswith('00') else '')
regions = {r['code']: r['description'] for r in load('location/regions.json')}

try:
    commit = subprocess.run(['git', '-C', str(SRC), 'log', '-1', '--format=%H %cI'], capture_output=True, text=True).stdout.strip()
except Exception:
    commit = ''

FIELDS = ['fiscal_year', 'budget_type', 'row_id', 'prexc_fpap_id', 'description', 'department', 'org_uacs_code', 'org_name',
          'region_code', 'region', 'funding_uacs_code', 'funding_source', 'object_uacs_code', 'object_name',
          'amount_thousand_php', 'row_kind']
totals = []
stats = {'source_commit': commit, 'files': {}}
for y in range(2020, 2027):
    for t in ('gaa', 'nep'):
        files = sorted(glob.glob(str(D / f'budget/{y}/items/{t}_{y}_batch_*.json')))
        if not files:
            continue
        name = f'budget_{t}_{y}.csv.gz'
        c = collections.Counter()
        grand = []
        kept_sum = 0.0
        miss = collections.Counter()
        # mtime=0 and no file name in the header, so reruns give the same checksum
        with open(OUT / name, 'wb') as raw, gzip.GzipFile(filename='', fileobj=raw, mode='wb', mtime=0) as gz, \
                io.TextIOWrapper(gz, encoding='utf-8', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS)
            w.writeheader()
            for f in files:
                for r in json.load(open(f, encoding='utf-8')):
                    c['rows_in_source'] += 1
                    a = r.get('amount') or 0.0
                    org = r.get('org_uacs_code')
                    pid = r.get('prexc_fpap_id') or ''
                    if not org and set(pid) <= {'0'} and not (r.get('description') or '').strip():
                        grand.append(a)          # the file's grand-total row
                        c['grand_total_rows'] += 1
                        continue
                    if not org and a == 0:
                        c['heading_rows_dropped'] += 1   # hierarchy labels with no amount
                        continue
                    kind = 'line item' if org else 'no agency code'
                    c[kind] += 1
                    if a < 0:
                        c['negative_amounts'] += 1
                    o = orgs.get(org) if org else None
                    if org and not o:
                        miss['org'] += 1
                    if r.get('object_uacs_code') and not obj_name(r['object_uacs_code']):
                        miss['object'] += 1
                    if r.get('funding_uacs_code') and r['funding_uacs_code'] not in funds:
                        miss['funding'] += 1
                    kept_sum += a
                    w.writerow({
                        'fiscal_year': y, 'budget_type': t.upper(), 'row_id': r.get('id'), 'prexc_fpap_id': pid,
                        'description': (r.get('description') or '').strip(),
                        'department': depts.get(o['department_code']) if o else '',
                        'org_uacs_code': org or '', 'org_name': o['description'] if o else '',
                        'region_code': r.get('region_code') or '', 'region': regions.get(r.get('region_code') or '', ''),
                        'funding_uacs_code': r.get('funding_uacs_code') or '', 'funding_source': funds.get(r.get('funding_uacs_code') or '', ''),
                        'object_uacs_code': r.get('object_uacs_code') or '', 'object_name': obj_name(r.get('object_uacs_code') or ''),
                        'amount_thousand_php': a, 'row_kind': kind,
                    })
        gt = sum(grand) if grand else None
        totals.append({'budget_type': t.upper(), 'fiscal_year': y, 'grand_total_thousand_php': gt if gt is not None else '',
                       'sum_of_rows_thousand_php': kept_sum,
                       'difference_thousand_php': (kept_sum - gt) if gt is not None else '',
                       'grand_total_rows_in_source': len(grand),
                       'sum_of_all_source_rows_thousand_php': kept_sum + sum(grand)})
        stats['files'][f'{t.upper()} {y}'] = {**c, 'unmatched_codes': dict(miss), 'grand_total': gt, 'sum_kept': kept_sum, 'file': name}
        print(t.upper(), y, dict(c), dict(miss), 'grand', gt, 'kept', kept_sum, flush=True)

with open(OUT / 'budget_totals.csv', 'w', newline='', encoding='utf-8') as fh:
    w = csv.DictWriter(fh, fieldnames=list(totals[0].keys()))
    w.writeheader()
    w.writerows(totals)
json.dump(stats, open(OUT / 'budget_stats.json', 'w'), indent=1, ensure_ascii=False)
