"""Read DBM's own GAA spreadsheets (FY2020-2026) and write one compact table.

usage: prepare_dbm_gaa.py <dbm_dir> <dbm_budget_files.csv> <out_dir>
Writes dbm_gaa.csv.gz: fiscal_year, department_code, department, agency, region_code, expense_class, amount_php
(AMT in the sheets is in thousand PHP) and dbm_gaa_files.json with each file's SHA-256 checked against the trace CSV.
"""
import csv, gzip, hashlib, json, os, sys
from collections import defaultdict

DBM, TRACE, OUT = sys.argv[1:4]
os.makedirs(OUT, exist_ok=True)
want = {r['file_url'].rsplit('/', 1)[-1]: r for r in csv.DictReader(open(TRACE)) if r['kind'] == 'GAA' and r['file_url'].endswith(('.xls', '.xlsx'))}


def rows(path):
    if path.endswith('.xlsx'):
        import openpyxl
        ws = openpyxl.load_workbook(path, read_only=True).worksheets[0]
        yield from ws.iter_rows(values_only=True)
    else:
        import xlrd
        bk = xlrd.open_workbook(path, on_demand=True)
        for sh in bk.sheets():
            for i in range(sh.nrows):
                yield sh.row_values(i)


agg = defaultdict(float)
files = []
for name, meta in sorted(want.items(), key=lambda x: x[1]['fy']):
    path = os.path.join(DBM, name)
    h = hashlib.sha256(open(path, 'rb').read()).hexdigest()
    fy = int(meta['fy'])
    it = rows(path)
    head = None
    n = 0
    tot = 0.0
    for r in it:
        if head is None:
            if r and 'AMT' in [str(x).strip().upper() for x in r if x is not None]:
                head = [str(x).strip().upper() if x is not None else '' for x in r]
                ix = {k: head.index(k) for k in head if k}
            continue
        if not r or r[ix['AMT']] in (None, ''):
            continue
        try:
            amt = float(r[ix['AMT']]) * 1000
        except (TypeError, ValueError):
            continue
        g = lambda k: (str(r[ix[k]]).strip() if k in ix and r[ix[k]] not in (None, '') else '')
        dcode = g('DEPARTMENT')
        dcode = dcode.split('.')[0].zfill(2) if dcode else ''
        reg = g('UACS_REG_ID')
        reg = reg.split('.')[0].zfill(2) if reg else ''
        key = (fy, dcode, g('UACS_DPT_DSC'), g('UACS_AGY_DSC'), reg, g('UACS_EXP_DSC'))
        agg[key] += amt
        n += 1
        tot += amt
    files.append(dict(file=name, url=meta['file_url'], fy=fy, sha256=h, sha256_trace=meta['sha256'], match=h == meta['sha256'],
                      rows=n, total_php=tot, columns=head))
    print(name, fy, n, f'{tot/1e9:,.2f}B', 'hash ok' if h == meta['sha256'] else 'HASH DIFFERS', flush=True)
with gzip.open(os.path.join(OUT, 'dbm_gaa.csv.gz'), 'wt', newline='') as fo:
    w = csv.writer(fo)
    w.writerow(['fiscal_year', 'department_code', 'department', 'agency', 'region_code', 'expense_class', 'amount_php'])
    for k, v in sorted(agg.items()):
        w.writerow(list(k) + [round(v)])
json.dump(files, open(os.path.join(OUT, 'dbm_gaa_files.json'), 'w'), indent=1)
