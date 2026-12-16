"""Town-level SVG paths for the home-page map, with three measures per town.

Usage: prepare_home_map.py <bgy_dir> <ookla_city_csv> <flood_by_city_csv> <city_profiles_csv> <out_json>
"""
import sys, os, json, math
import pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from geo_ph import barangays

bgy, ook, flood, prof, out = sys.argv[1:6]
bg = barangays(bgy)
towns = bg.dissolve('psgc_city_municipality').reset_index()[['psgc_city_municipality', 'geometry']]
towns['geometry'] = towns.geometry.simplify(0.012, preserve_topology=True)
o = pd.read_csv(ook).set_index('psgc_city_municipality')
f = pd.read_csv(flood).set_index('psgc_city_municipality')
p = pd.read_csv(prof).set_index('psgc_city_municipality')
minx, miny, maxx, maxy = 116.9, 4.5, 126.7, 21.2
k = math.cos(math.radians(12.5))
W = 600
sx = W / ((maxx - minx) * k)
H = round((maxy - miny) * sx)


def pt(x, y):
    return f'{(x - minx) * k * sx:.1f} {(maxy - y) * sx:.1f}'


def ring(r):
    c = list(r.coords)
    return 'M' + 'L'.join(pt(x, y) for x, y in c) + 'Z'


rows = []
for t in towns.itertuples():
    g = t.geometry
    polys = [g] if g.geom_type == 'Polygon' else list(getattr(g, 'geoms', []))
    d = ''.join(ring(pl.exterior) for pl in polys if pl.area > 2e-6)
    if not d:
        continue
    c = t.psgc_city_municipality
    name = o['city_municipality'].get(c) if c in o.index else None
    rows.append({'c': c, 'n': name if isinstance(name, str) else '', 'd': d,
                 'spd': float(o['fixed_avg_download_mbps'].get(c)) if c in o.index and pd.notna(o['fixed_avg_download_mbps'].get(c)) else None,
                 'fld': float(f['contract_cost_per_person_php'].get(c)) if c in f.index and pd.notna(f['contract_cost_per_person_php'].get(c)) else None,
                 'org': int(p['organisations'].get(c)) if c in p.index else 0})
json.dump({'w': W, 'h': H, 'towns': rows}, open(out, 'w'), separators=(',', ':'))
print(len(rows), W, H, os.path.getsize(out))
