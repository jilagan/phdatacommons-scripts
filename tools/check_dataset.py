"""Check a contributed dataset: manifest, build, keys, join rates, declared checks, privacy.

usage: python3 -I tools/check_dataset.py <report_dir> <dataset_dir> [<dataset_dir> ...]
Writes <report_dir>/report.md and report.json. Exit 1 when a check fails. Warnings never fail:
a join rate under the dataset's floor is a warning, so no dataset is blocked by matching alone.
"""
import csv, datetime, json, os, re, subprocess, sys, tempfile, unicodedata, urllib.request

SITE = os.environ.get('PDC_SITE', 'https://jobenilagan.com/phdatacommons-site')  # reference place list: <SITE>/api/places.json
REQUIRED = ['id', 'title', 'publisher', 'official', 'source_url', 'licence', 'retrieved', 'prepare', 'output', 'keys', 'columns']
KEY_KINDS = {'psgc', 'name+province', 'year', 'month', 'quarter', 'date', 'school_id', 'psic', 'uacs', 'startuppulse'}
PERSONAL_COL = re.compile(r'e-?mail|phone|mobile|birth|first_?name|last_?name|middle_?name|surname|\btin\b|sss|philhealth|pag-?ibig|home_?address|personal', re.I)
EMAIL = re.compile(r'[\w.+-]+@[\w-]+\.[\w.]+')
PHONE = re.compile(r'(\+63|\b0)9\d{2}[\s-]?\d{3}[\s-]?\d{4}\b')
PERIOD = {'year': re.compile(r'^(19|20)\d\d$'), 'month': re.compile(r'^(19|20)\d\d-(0[1-9]|1[0-2])$'),
          'quarter': re.compile(r'^(19|20)\d\d-Q[1-4]$'), 'date': re.compile(r'^(19|20)\d\d-\d\d-\d\d$')}


def norm(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'\b(city of|city|municipality of|province of)\b', ' ', s)
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()


_places = None
def places():
    global _places
    if _places is None:
        with urllib.request.urlopen(SITE + '/api/places.json', timeout=60) as r:
            pl = json.load(r)
        by = {p['c']: p for p in pl}
        prov = lambda p: by.get(p.get('p')) if p.get('t') == 'city' else None
        names = {}
        for p in pl:
            if p['t'] == 'city':
                pr = prov(p)
                keys = {norm(pr['n']) if pr else ''}
                if pr and '(' in pr['n']:  # independent and NCR cities have their own province-level code
                    reg = by.get(pr.get('p'))
                    keys |= {norm(pr['n'].split('(')[0]), norm(reg['n']) if reg else ''}
                    if pr['n'].endswith('(NCR)'):
                        keys |= {'metro manila', 'ncr', 'national capital region'}
                for k in keys:
                    names.setdefault((norm(p['n']), k), []).append(p['c'])
        _places = (by, names)
    return _places


def run(ds_dir, tmp):
    res = {'dataset': os.path.basename(ds_dir.rstrip('/')), 'fail': [], 'warn': [], 'info': [], 'joins': []}
    F, W, I = res['fail'].append, res['warn'].append, res['info'].append
    try:
        m = json.load(open(os.path.join(ds_dir, 'dataset.json')))
    except Exception as e:
        F(f'dataset.json could not be read: {e}')
        return res
    for k in REQUIRED:
        if k not in m or m[k] in ('', None, {}):
            F(f'dataset.json is missing "{k}"')
    if m.get('id') != res['dataset']:
        F(f'id "{m.get("id")}" must match the folder name "{res["dataset"]}"')
    if not str(m.get('source_url', '')).startswith('https://'):
        F('source_url must be an https link to the original publisher\'s file or page')
    if m.get('intermediary') and not m.get('intermediary_url'):
        W('intermediary given without intermediary_url; reviewers will ask for the link')
    try:
        datetime.date.fromisoformat(str(m.get('retrieved')))
    except ValueError:
        F('retrieved must be a date like 2026-12-17')
    if str(m.get('licence', '')).lower() in ('', 'unknown', 'none'):
        F('licence must be stated as the source states it')
    elif not m.get('licence_url'):
        W('licence_url is missing')
    for kname, k in (m.get('keys') or {}).items():
        if k.get('kind') not in KEY_KINDS:
            F(f'key "{kname}" has kind "{k.get("kind")}"; use one of {sorted(KEY_KINDS)}')
    if res['fail']:
        return res
    # build
    out = os.path.join(tmp, res['dataset'])
    os.makedirs(out, exist_ok=True)
    req = os.path.join(ds_dir, 'requirements.txt')
    if os.path.exists(req):
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '-r', req], check=False)
    try:
        p = subprocess.run([sys.executable, '-I', os.path.join(ds_dir, m['prepare']), out], capture_output=True, text=True, timeout=1800)
    except subprocess.TimeoutExpired:
        F('prepare script ran longer than 30 minutes')
        return res
    tail = (p.stdout + p.stderr).strip().splitlines()[-8:]
    res['build_log'] = tail
    if p.returncode:
        F(f'prepare script failed (exit {p.returncode})')
        return res
    sha = [l for l in tail if 'sha256' in l.lower()]
    I(sha[0] if sha else 'prepare script printed no source sha256')
    path = os.path.join(out, m['output'])
    if not os.path.exists(path):
        F(f'prepare script wrote no {m["output"]}')
        return res
    with open(path, newline='', encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    res['rows'] = len(rows)
    if not rows:
        F('the output has no rows')
        return res
    cols = list(rows[0])
    I(f'{len(rows):,} rows, {len(cols)} columns')
    for c in cols:
        if c not in m['columns']:
            F(f'column "{c}" is not described in dataset.json "columns"')
    # privacy
    allow = set(m.get('allow_columns', {}))
    for c in cols:
        if PERSONAL_COL.search(c) and c not in allow:
            F(f'column "{c}" looks like personal data; remove it, or explain in "allow_columns" why it is public')
    hits = sum(1 for r in rows for v in r.values() if v and (EMAIL.search(v) or PHONE.search(v)))
    if hits:
        F(f'{hits} cells contain an email address or a mobile number')
    # keys and join rates
    floor = float(m.get('join_floor', 0.9))
    for kname, k in m['keys'].items():
        col, kind = k.get('column'), k['kind']
        if kind == 'name+province':
            if not all(x in cols for x in (k.get('name_column', ''), k.get('province_column', ''))):
                F(f'key "{kname}" needs name_column and province_column in the output')
                continue
        elif col not in cols:
            F(f'key column "{col}" is not in the output')
            continue
        vals = [r.get(col, '') for r in rows] if col else []
        if kind == 'psgc':
            by, _ = places()
            how = {}
            for v in vals:
                v = v.strip()
                h = 'exact' if v in by else 'barangay in a known town' if re.match(r'^PH\d{10}$', v) and v[:9] in by else 'not a known PSGC code'
                how[h] = how.get(h, 0) + 1
            matched = len(vals) - how.get('not a known PSGC code', 0)
            res['joins'].append({'key': kname, 'kind': kind, 'matched': matched, 'total': len(vals), 'rate': matched / len(vals), 'methods': how})
        elif kind == 'name+province':
            _, names = places()
            how = {}
            for r in rows:
                n, pv = norm(r[k['name_column']]), norm(r[k['province_column']])
                c = sorted(set(names.get((n, pv), [])))
                h = 'exact name in province' if c and len(c) == 1 else 'ambiguous' if c else 'no match'
                how[h] = how.get(h, 0) + 1
            matched = how.get('exact name in province', 0)
            res['joins'].append({'key': kname, 'kind': kind, 'matched': matched, 'total': len(rows), 'rate': matched / len(rows), 'methods': how})
        elif kind in PERIOD:
            bad = sum(1 for v in vals if not PERIOD[kind].match(v.strip()))
            if bad:
                F(f'{bad} values in "{col}" are not in {kind} form (for example ' + {'year': '2024', 'month': '2024-07', 'quarter': '2024-Q3', 'date': '2024-07-31'}[kind] + ')')
        elif kind == 'psic':
            bad = sum(1 for v in vals if not re.match(r'^(\d{2,5}|[A-U])$', v.strip()))
            if bad:
                F(f'{bad} values in "{col}" are not PSIC codes')
        elif kind == 'school_id':
            bad = sum(1 for v in vals if not re.match(r'^\d{6}$', v.strip()))
            if bad:
                W(f'{bad} values in "{col}" are not six-digit DepEd school IDs')
    for j in res['joins']:
        if j['rate'] < floor:
            W(f'key "{j["key"]}" matched {j["rate"]:.1%}, under the floor of {floor:.0%}. Unmatched rows stay in the data, flagged; this does not block the dataset.')
    # declared checks
    for c in m.get('checks', []):
        kind = c.get('check')
        if kind == 'not_null':
            n = sum(1 for r in rows if not (r.get(c['column']) or '').strip())
            (F if n else I)(f'not_null {c["column"]}: {n} empty')
        elif kind == 'range':
            bad = 0
            for r in rows:
                try:
                    x = float(r[c['column']])
                    bad += ('min' in c and x < c['min']) or ('max' in c and x > c['max'])
                except (ValueError, KeyError):
                    bad += 1
            (F if bad else I)(f'range {c["column"]}: {bad} outside [{c.get("min", "")}, {c.get("max", "")}] or not numbers')
        elif kind == 'unique':
            seen, dup = set(), 0
            for r in rows:
                t = tuple(r.get(x) for x in c['columns'])
                dup += t in seen
                seen.add(t)
            (F if dup else I)(f'unique {"+".join(c["columns"])}: {dup} duplicates')
        elif kind == 'allowed':
            bad = sum(1 for r in rows if r.get(c['column']) not in c['values'])
            (F if bad else I)(f'allowed values {c["column"]}: {bad} others')
        else:
            W(f'unknown check "{kind}" was skipped')
    return res


def md(results):
    out = ['## Dataset check', '']
    for r in results:
        status = 'fails' if r['fail'] else 'passes, with warnings' if r['warn'] else 'passes'
        out.append(f'### `{r["dataset"]}` {status}')
        for x in r['fail']:
            out.append(f'- Fail: {x}')
        for x in r['warn']:
            out.append(f'- Warning: {x}')
        for x in r['info']:
            out.append(f'- {x}')
        if r['joins']:
            out += ['', '| Key | Kind | Matched | Rate | How |', '| :- | :- | -: | -: | :- |']
            out += [f'| {j["key"]} | {j["kind"]} | {j["matched"]:,} of {j["total"]:,} | {j["rate"]:.1%} | ' +
                    ', '.join(f'{k} {v:,}' for k, v in j['methods'].items()) + ' |' for j in r['joins']]
        out.append('')
    out.append('Merging this pull request adds the dataset at the sandbox stage. See STAGES.md for review and core.')
    return '\n'.join(out)


if __name__ == '__main__':
    rep, dirs = sys.argv[1], sys.argv[2:]
    os.makedirs(rep, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        results = [run(d, tmp) for d in dirs if os.path.basename(d.rstrip('/')) != '_template']
    json.dump(results, open(os.path.join(rep, 'report.json'), 'w'), indent=1)
    open(os.path.join(rep, 'report.md'), 'w').write(md(results) if results else 'No dataset folders changed.')
    print(open(os.path.join(rep, 'report.md')).read())
    sys.exit(1 if any(r['fail'] for r in results) else 0)
