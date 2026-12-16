"""Breathe Metro Manila air sensors (Clarity network), hourly, placed by barangay.

Reads two responses of the BMM API (bmm-api.jbilagan.workers.dev, which holds
the Clarity key server-side):
  sensors.json      /aqi/nearest?lat=14.5995&lon=120.9842&nearby=500
  history_30d.json  /aqi/history-range-all?days=30
usage: prepare_clarity.py <in_dir> <bgy_dir> <out_dir>
"""
import json, os, sys
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import geo_ph

IN, BGY, OUT = sys.argv[1:4]
os.makedirs(OUT, exist_ok=True)
s = json.load(open(os.path.join(IN, 'sensors.json')))
sensors = [s['nearest']] + s.get('nearby', [])
sen = pd.DataFrame([{'ds_id': x['ds_id'], 'sensor_name': x['sensor_name'], 'lat': x['lat'], 'lon': x['lon']} for x in sensors]).drop_duplicates('ds_id')
bg = geo_ph.barangays(BGY)
sen = geo_ph.place_points(sen, 'lon', 'lat', bg, near_m=1000)
h = json.load(open(os.path.join(IN, 'history_30d.json')))
rows = []
for ds, entries in h.items():
    for e in entries:
        rows.append({'ds_id': ds, 'hour': e.get('hour'), 'aqi': e.get('aqi'), 'pm25': e.get('pm25')})
hr = pd.DataFrame(rows)
hr = hr.merge(sen[['ds_id', 'sensor_name', 'lat', 'lon', 'psgc_barangay', 'psgc_city_municipality']], on='ds_id', how='left')
hr = hr.sort_values(['ds_id', 'hour'])
hr.to_csv(os.path.join(OUT, 'bmm_clarity_hourly.csv'), index=False)
sen.to_csv(os.path.join(OUT, 'bmm_clarity_sensors.csv'), index=False)
stats = {'sensors_listed': len(sen), 'sensors_with_history': int(hr.ds_id.nunique()), 'hourly_rows': len(hr),
         'placed_in_town': int(sen.psgc_city_municipality.notna().sum()),
         'first_hour': str(hr.hour.min()), 'last_hour': str(hr.hour.max()),
         'history_ids_without_location': int(hr[hr.lat.isna()].ds_id.nunique())}
json.dump(stats, open(os.path.join(OUT, 'clarity_stats.json'), 'w'), indent=1)
print(json.dumps(stats, indent=1))
