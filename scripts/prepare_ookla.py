"""Extract Philippine tiles from Ookla Open Data (CC BY-NC-SA 4.0) and summarise by city/municipality.

Usage: prepare_ookla.py <year> <quarter> <bgy_dir> <census_csv> <out_dir>
Reads only the parquet row groups whose tile_x/tile_y statistics intersect the Philippines bbox.
"""
import sys, json, glob, hashlib, datetime
import fsspec, pyarrow.parquet as pq, pyarrow.compute as pc, pandas as pd, geopandas as gpd

BBOX = (116.0, 4.2, 127.0, 21.5)
year, q, munidir, census_csv, out = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
month = {"1": "01", "2": "04", "3": "07", "4": "10"}[q]
stats = {"year": int(year), "quarter": int(q), "retrieved": datetime.date.today().isoformat(), "types": {}}
fs = fsspec.filesystem("https")
sys.path.insert(0, __import__("os").path.dirname(__file__))
from geo_ph import barangays
munis = barangays(munidir)
cen = pd.read_csv(census_csv, dtype=str)
for typ in ("fixed", "mobile"):
    url = f"https://ookla-open-data.s3.amazonaws.com/parquet/performance/type={typ}/year={year}/quarter={q}/{year}-{month}-01_performance_{typ}_tiles.parquet"
    pf = pq.ParquetFile(fs.open(url, block_size=8 * 1024 * 1024))
    md = pf.metadata
    names = [md.row_group(0).column(i).path_in_schema for i in range(md.row_group(0).num_columns)]
    ix, iy = names.index("tile_x"), names.index("tile_y")
    keep = []
    for g in range(md.num_row_groups):
        sx, sy = md.row_group(g).column(ix).statistics, md.row_group(g).column(iy).statistics
        if sx.max >= BBOX[0] and sx.min <= BBOX[2] and sy.max >= BBOX[1] and sy.min <= BBOX[3]:
            keep.append(g)
    t = pf.read_row_groups(keep, columns=["quadkey", "tile_x", "tile_y", "avg_d_kbps", "avg_u_kbps", "avg_lat_ms", "tests", "devices"])
    m = pc.and_(pc.and_(pc.greater_equal(t["tile_x"], BBOX[0]), pc.less_equal(t["tile_x"], BBOX[2])),
                pc.and_(pc.greater_equal(t["tile_y"], BBOX[1]), pc.less_equal(t["tile_y"], BBOX[3])))
    df = t.filter(m).to_pandas()
    pts = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.tile_x, df.tile_y), crs=4326)
    j = gpd.sjoin(pts, munis[["psgc_barangay", "psgc_city_municipality", "geometry"]], predicate="within", how="left").drop(columns=["index_right", "geometry"])
    j = j[~j.index.duplicated()]
    inph = j[j.psgc_city_municipality.notna()].copy()
    inph.to_csv(f"{out}/ookla_{typ}_tiles_ph_{year}q{q}.csv.gz", index=False, compression="gzip")
    inph["d_w"] = inph.avg_d_kbps * inph.tests
    inph["u_w"] = inph.avg_u_kbps * inph.tests
    g = inph.groupby("psgc_city_municipality").agg(tiles=("quadkey", "size"), tests=("tests", "sum"), devices=("devices", "sum"), d_w=("d_w", "sum"), u_w=("u_w", "sum"))
    g[f"avg_download_mbps"] = (g.d_w / g.tests / 1000).round(2)
    g[f"avg_upload_mbps"] = (g.u_w / g.tests / 1000).round(2)
    g = g.drop(columns=["d_w", "u_w"]).add_prefix(f"{typ}_").reset_index()
    stats["types"][typ] = {"source_url": url, "row_groups_read": len(keep), "rows_in_bbox": int(len(df)), "tiles_in_ph_municipalities": int(len(inph)),
                           "tests": int(inph.tests.sum()), "municipalities_with_tiles": int(g.shape[0])}
    if typ == "fixed":
        allg = g
    else:
        allg = allg.merge(g, on="psgc_city_municipality", how="outer")
names = cen.drop_duplicates("pcode_2020").assign(psgc_city_municipality=lambda d: d.pcode_2020.str.slice(0, 9))
pop = names.assign(population_2020=names.population_2020.astype(int)).groupby("psgc_city_municipality").agg(
    city_municipality=("city_municipality", "first"), province=("province", "first"), region=("region", "first"), population_2020=("population_2020", "sum")).reset_index()
allg = pop.merge(allg, on="psgc_city_municipality", how="right")
allg.to_csv(f"{out}/ookla_speed_by_city_{year}q{q}.csv", index=False)
stats["cities_rows"] = int(len(allg))
json.dump(stats, open(f"{out}/ookla_stats.json", "w"), indent=1)
print(json.dumps(stats, indent=1))
