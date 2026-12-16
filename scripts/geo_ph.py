"""Shared loader for 2023 barangay polygons (faeldon/philippines-json-maps, tag 2023-4q, municities/lowres)."""
import glob
import pandas as pd, geopandas as gpd


def barangays(bgy_dir):
    parts = [gpd.read_file(f)[['adm3_psgc', 'adm4_psgc', 'adm4_en', 'geometry']] for f in sorted(glob.glob(str(bgy_dir) + '/*.json'))]
    bg = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=4326)
    bg['psgc_barangay'] = 'PH' + bg['adm4_psgc'].astype('int64').astype(str).str.zfill(10)
    bg['psgc_city_municipality'] = bg['psgc_barangay'].str.slice(0, 9)
    return bg[['psgc_barangay', 'psgc_city_municipality', 'adm4_en', 'geometry']]


def place_points(df, lon, lat, bg, near_m=1000):
    """Point-in-polygon, then nearest barangay within near_m metres. Adds psgc_barangay, psgc_city_municipality, placement."""
    ok = df[lat].notna() & df[lon].notna()
    g = gpd.GeoDataFrame(df[ok].copy(), geometry=gpd.points_from_xy(df.loc[ok, lon], df.loc[ok, lat]), crs=4326)
    j = gpd.sjoin(g, bg, how='left', predicate='within')
    j = j[~j.index.duplicated()]
    miss = j[j.psgc_barangay.isna()].drop(columns=['index_right', 'psgc_barangay', 'psgc_city_municipality', 'adm4_en'])
    out = df.copy()
    out['psgc_barangay'] = j['psgc_barangay']
    out['psgc_city_municipality'] = j['psgc_city_municipality']
    out['placement'] = j['psgc_barangay'].notna().map({True: 'in a barangay', False: ''})
    if len(miss):
        nb = gpd.sjoin_nearest(miss.to_crs(32651), bg.to_crs(32651), how='left', max_distance=near_m, distance_col='dist_m')
        nb = nb[~nb.index.duplicated()]
        nb = nb[nb.psgc_barangay.notna()]
        out.loc[nb.index, 'psgc_barangay'] = nb['psgc_barangay']
        out.loc[nb.index, 'psgc_city_municipality'] = nb['psgc_city_municipality']
        out.loc[nb.index, 'placement'] = f'nearest barangay within {near_m} m'
    out.loc[ok & out.psgc_barangay.isna(), 'placement'] = 'outside all barangays'
    out.loc[~ok, 'placement'] = 'no coordinates'
    return out
