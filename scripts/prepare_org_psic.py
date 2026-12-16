"""Suggest PSIC classes for StartupPulse (layer organisation table) and tech-firm records.

usage: prepare_org_psic.py <data_dir> <semantic_dir> <tech_firms.csv> <sandbox_dir>
Writes <sandbox>/psic/psic.json, orgs.json and org_psic.csv. Needs node.
The class is a machine suggestion from names and sector tags only, with a confidence note.
"""
import csv, json, os, sqlite3, subprocess, sys
from pathlib import Path
DATA, SEM, TF, SB = map(Path, sys.argv[1:5])
out = SB / 'psic'; out.mkdir(parents=True, exist_ok=True)
rows = []
with open(DATA / 'psic_2019.csv', newline='', encoding='utf-8') as f:
    for r in csv.DictReader(f):
        rows.append({'code': r['code'], 'level': r['level'], 'title': r['title'], 'section': r['section'], 'description': r['description'],
                     'inclusions': r['inclusions'], 'exclusions': r['exclusions']})
(out / 'psic.json').write_text(json.dumps(rows, ensure_ascii=False))
orgs = []
con = sqlite3.connect(SEM / 'pdc.sqlite')
for oid, name, types, sectors in con.execute('SELECT org_id, name, types, sectors FROM organisation'):
    orgs.append({'id': oid, 'source': 'startuppulse', 'name': name, 'text': ' '.join(x for x in [name, (types or '').replace(';', ' '), (sectors or '').replace(';', ',')] if x)})
with open(TF, newline='', encoding='utf-8') as f:
    for r in csv.DictReader(f):
        tags = (r.get('sector_tags') or '').replace(';', ', ')
        orgs.append({'id': r['id'], 'source': 'tech-firms', 'name': r['name'], 'text': ' '.join(x for x in [r['name'], r.get('entity_type') or '', tags] if x)})
(out / 'orgs.json').write_text(json.dumps(orgs, ensure_ascii=False))
subprocess.run(['node', str(Path(__file__).parent / 'classify_orgs.js'), str(out / 'psic.json'), str(out / 'orgs.json'), str(out / 'org_psic.csv')], check=True)
