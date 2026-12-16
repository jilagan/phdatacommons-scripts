"""Copernicus CAMS air quality and UV for 53 towns, via Open-Meteo (CC BY 4.0).

Inputs: points.json (code, name, lat, lon) and batch_<n>.json responses of
air-quality-api.open-meteo.com with hourly pm2_5, pm10, nitrogen_dioxide, ozone,
uv_index, uv_index_clear_sky; batches of 10 points in points.json order.
Output: cams_daily.csv, one row per town and Manila day: means of pollutants, max of UV.
usage: prepare_cams.py <cams_dir> <out_dir>
"""
import glob, json, os, re, sys
import pandas as pd

IN, OUT = sys.argv[1:3]
os.makedirs(OUT, exist_ok=True)
pts = json.load(open(os.path.join(IN, 'points.json')))
files = sorted(glob.glob(os.path.join(IN, 'batch_*.json')), key=lambda f: int(re.search(r'batch_(\d+)', f).group(1)))
resp = []
for f in files:
    d = json.load(open(f))
    resp.extend(d if isinstance(d, list) else [d])
assert len(resp) == len(pts), (len(resp), len(pts))
frames = []
for p, r in zip(pts, resp):
    assert abs(r['latitude'] - p['lat']) < 0.3 and abs(r['longitude'] - p['lon']) < 0.3, (p, r['latitude'], r['longitude'])
    h = pd.DataFrame(r['hourly'])
    h['code'] = p['code']
    frames.append(h)
h = pd.concat(frames)
h['day'] = h.time.str[:10]
agg = h.groupby(['code', 'day']).agg(pm2_5=('pm2_5', 'mean'), pm10=('pm10', 'mean'), no2=('nitrogen_dioxide', 'mean'),
                                     o3=('ozone', 'mean'), uv_max=('uv_index', 'max'), uv_clear_sky_max=('uv_index_clear_sky', 'max'),
                                     hours=('pm2_5', 'count')).reset_index().round(2)
agg.to_csv(os.path.join(OUT, 'cams_daily.csv'), index=False)
print(json.dumps({'towns': agg.code.nunique(), 'days': agg.day.nunique(), 'rows': len(agg), 'first': agg.day.min(), 'last': agg.day.max(),
                  'hourly_rows': len(h), 'missing_pm25_hours': int(h.pm2_5.isna().sum())}, indent=1))
