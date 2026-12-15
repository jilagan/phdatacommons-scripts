"""Extract the Feb 2026 Makati Creative Industries association tabs from the Drive export."""
import openpyxl, json, sys
src = sys.argv[1]; out = sys.argv[2]
wb = openpyxl.load_workbook(src, read_only=True)
rows = []
for tab in ['PSIA', 'IBPAP', 'AAP', 'GDAP']:
    it = wb[tab].iter_rows(values_only=True)
    hdr = [str(h).strip() if h else '' for h in next(it)]
    for i, r in enumerate(it, start=2):
        d = dict(zip(hdr, r))
        if not d.get('Company Name'): continue
        d = {k: (v.strip() if isinstance(v, str) else v) for k, v in d.items() if k}
        d['_tab'] = tab; d['_row'] = i
        rows.append(d)
json.dump(rows, open(out, 'w'), indent=1, default=str)
print(len(rows), {t: sum(1 for r in rows if r['_tab'] == t) for t in ['PSIA','IBPAP','AAP','GDAP']})
