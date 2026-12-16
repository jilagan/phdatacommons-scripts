"""Daily Sentinel-5P tropospheric NO2 over a Metro Manila box, from the public AWS mirror of Copernicus data (s3://meeo-s5p, COGT/OFFL).

Usage: prepare_s5p_no2.py <start YYYY-MM-DD> <end YYYY-MM-DD> <out_dir>
Box: lon 120.90-121.15, lat 14.35-14.80. Keeps pixels with qa_value >= 0.75 (ESA's recommended filter for NO2).
Contains modified Copernicus Sentinel data [year], processed by ESA / KNMI; mirror by MEEO.
"""
import sys, re, json, datetime, urllib.request, urllib.parse, csv
from concurrent.futures import ThreadPoolExecutor
import numpy as np, rasterio
from rasterio.windows import from_bounds

BOX = (120.90, 14.35, 121.15, 14.80)
BASE = 'https://meeo-s5p.s3.amazonaws.com/'
errors = []
start, end, out = datetime.date.fromisoformat(sys.argv[1]), datetime.date.fromisoformat(sys.argv[2]), sys.argv[3]


def fetch(u, tries=5):
    import time
    for i in range(tries):
        try:
            return urllib.request.urlopen(u, timeout=60).read().decode()
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


def day(d):
    import os
    cache = f'{out}/.days/{d}.json'
    if os.path.exists(cache):
        return json.load(open(cache))
    r = _day(d)
    os.makedirs(f'{out}/.days', exist_ok=True)
    json.dump(r, open(cache, 'w'))
    return r


def _day(d):
    pre = f'COGT/OFFL/L2__NO2___/{d:%Y/%m/%d}/'
    keys, tok = [], None
    while True:
        u = BASE + f'?list-type=2&prefix={pre}' + (f'&continuation-token={urllib.parse.quote(tok)}' if tok else '')
        x = fetch(u)
        keys += re.findall(r'<Key>([^<]*PRODUCT_nitrogendioxide_tropospheric_column_4326\.tif)</Key>', x)
        m = re.search(r'<NextContinuationToken>([^<]*)', x)
        if not m: break
        tok = m.group(1)
    best = None
    for k in keys:
        t0, t1 = re.search(r'NO2____(\d{8}T\d{6})_(\d{8}T\d{6})', k).groups()
        h0, h1 = t0[9:11], t1[9:11]
        if not ('03' <= h0 <= '06' or '03' <= h1 <= '07'):
            continue
        no2 = None
        for attempt in range(3):
            try:
                with rasterio.open('/vsicurl/' + BASE + k) as r:
                    w = from_bounds(*BOX, r.transform)
                    no2 = r.read(1, window=w, boundless=True, fill_value=r.nodata).astype('float64')
                    nod = r.nodata
                with rasterio.open('/vsicurl/' + BASE + k.replace('PRODUCT_nitrogendioxide_tropospheric_column', 'PRODUCT_qa_value')) as q:
                    qa = q.read(1, window=from_bounds(*BOX, q.transform), boundless=True, fill_value=0).astype('float64')
                break
            except Exception:
                no2 = None
                __import__('time').sleep(3)
        if no2 is None:
            errors.append(k)
            continue
        if qa.max() > 1.5: qa = qa / 100.0
        ok = (no2 != nod) & np.isfinite(no2) & (qa >= 0.75)
        n_all = int(((no2 != nod) & np.isfinite(no2)).sum())
        if n_all == 0:
            continue
        row = {'date': d.isoformat(), 'orbit': re.search(r'_(\d{5})_03_', k).group(1), 'pixels_any': n_all, 'pixels_qa75': int(ok.sum()),
               'no2_trop_umol_m2_mean': round(float(no2[ok].mean()) * 1e6, 1) if ok.any() else '',
               'no2_trop_umol_m2_max': round(float(no2[ok].max()) * 1e6, 1) if ok.any() else '', 'source_key': k}
        if best is None or row['pixels_qa75'] > best['pixels_qa75']:
            best = row
    return best or {'date': d.isoformat(), 'orbit': '', 'pixels_any': 0, 'pixels_qa75': 0, 'no2_trop_umol_m2_mean': '', 'no2_trop_umol_m2_max': '', 'source_key': ''}


days = [start + datetime.timedelta(i) for i in range((end - start).days + 1)]
with ThreadPoolExecutor(24) as ex:
    rows = list(ex.map(day, days))
with open(f'{out}/s5p_no2_metro_manila_daily.csv', 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader(); w.writerows(rows)
valid = [r for r in rows if r['no2_trop_umol_m2_mean'] != '']
months = {}
for r in valid:
    if r['pixels_qa75'] < 10:  # a handful of cells is too noisy for a city-wide figure
        continue
    months.setdefault(r['date'][:7], []).append(r['no2_trop_umol_m2_mean'])
st = {'box': BOX, 'start': str(start), 'end': str(end), 'days': len(rows), 'days_with_valid_pixels': len(valid),
      'monthly_rule': 'days with 10 or more good-quality cells', 'days_with_10_or_more_cells': sum(1 for r in valid if r['pixels_qa75'] >= 10), 'monthly_mean_umol_m2': {k: round(sum(v) / len(v), 1) for k, v in sorted(months.items())},
      'read_errors': errors, 'retrieved': datetime.date.today().isoformat(), 'source': BASE + 'COGT/OFFL/L2__NO2___/'}
json.dump(st, open(f'{out}/s5p_no2_stats.json', 'w'), indent=1)
print(json.dumps(st, indent=1))
