"""Build out.csv for this dataset from its public source.

usage: python3 -I prepare.py <out_dir>
Download the source from the URL in dataset.json, keep it unchanged, and write <out_dir>/out.csv.
Print the SHA-256 of the raw file so reviewers can match it. Use only the standard library,
or list extra packages in requirements.txt next to this file.
"""
import csv, hashlib, json, os, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
meta = json.load(open(os.path.join(HERE, 'dataset.json')))
out = sys.argv[1]
os.makedirs(out, exist_ok=True)

raw = urllib.request.urlopen(meta['source_url'], timeout=120).read()
print('source sha256', hashlib.sha256(raw).hexdigest())

rows = []  # parse raw into rows of {psgc, year, value}
with open(os.path.join(out, meta['output']), 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(meta['columns']))
    w.writeheader()
    w.writerows(rows)
