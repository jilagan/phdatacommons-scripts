# PH Data Commons: build scripts

Scripts that build the PH Data Commons catalog of Philippine public datasets, run by BUILD at the John Gokongwei School of Management, Ateneo de Manila University. Each dataset page in the catalog lists its public sources, versions, retrieval dates and known problems. This repository holds the code only. It holds no data.

## Datasets and their public inputs

| Dataset | Public inputs | Script |
| :- | :- | :- |
| Barangay population, 2020 census | PSA 2020 CPH barangay totals on HDX (`2020-census-total-popn-brgy_adm4_new-pcode.xlsx`) | `prepare_package.py` (or `prepare_data.py`) |
| Barangay crosswalk, 2020 to 2023 | Data package [doi:10.5281/zenodo.25122958](https://doi.org/10.5281/zenodo.25122958) (`crosswalk_before_repair.csv`, `rematch.py`), census above | `prepare_package.py` |
| NCR school directory | Data package (`ncr_schools_pass2.csv`, `schools_pass2.py`); DepEd SY 2020-21 masterlist PDF | `prepare_package.py` |
| PSIC 2019 | PSA PSIC PDF; data package (`psic_pass2.py`) | `prepare_package.py` |
| National budget, 2020 to 2026 | [bettergovph/open-budget-data](https://github.com/bettergovph/open-budget-data) at commit `db1b6c28b30b2000eeb6cc4203d58082f80fccde` (CC0) | `prepare_budget.py` |
| DPWH flood-control projects | [rukku/sumbongsapangulo.ph-datasets](https://github.com/rukku/sumbongsapangulo.ph-datasets) at `6bab47bc15961b9200fbcf7204ade378d3e80200`; [faeldon/philippines-json-maps](https://github.com/faeldon/philippines-json-maps/releases/tag/2023-4q) at `209763ab80e8a3def8446fad878a726749128942` | `prepare_flood_spp.py` |

## Build

    python3 -I scripts/prepare_package.py <extraction-pipelines-data> <data_dir> [<census_text>]
    python3 -I scripts/prepare_budget.py <open-budget-data clone> <sandbox_dir>/budget
    python3 -I scripts/prepare_flood_spp.py <flood_control_projects.geojson> <philippines-json-maps>/2023/geojson/municities/lowres <data_dir>/census_2020_barangay_population.csv <sandbox_dir>/flood_spp
    python3 -I scripts/build_site.py <data_dir> <site_dir> <sandbox_dir> --with-data

`extraction-pipelines-data` is the unpacked Zenodo package. Python 3 with openpyxl (census workbook), geopandas and pyogrio (flood control).

`provenance/` holds one record per dataset: every step from the publisher to the file, with URLs, commits, retrieval dates, licences and SHA-256 checksums. `STAGES.md` gives the rules for the sandbox, review and core stages.

## What is not public yet

- Crosswalk: the first build (February 2026) used a script that is not public. A rebuild starts from the November 2026 audit file in the data package.
- NCR schools: the first-pass file (3,854 records) still holds school-head names, and the scraped DepEd web lists were not archived publicly.
- Startup database: not released yet.

## Query service

`scripts/build_semantic.py` joins the datasets into one SQLite query layer (places by PSGC, years, fact tables). `scripts/build_app.py` writes the site's Ask, Map, Timeline, Gallery, Classify and Eval pages. `site_src/app/planner.js` turns questions into SQL. `scripts/export_pg.py` and `supabase/functions/pdc-query` serve the same layer from a read-only Postgres schema, so browsers get query results only.

`eval/run_all.sh <semantic_dir> <places.json> <psic.json> <out_dir>` reruns every evaluation: published figures (`eval/published.json`, each with its source), hand-checked place joins, PSIC classification (development and held-out cases) and the benchmark (`bench/`).

## Contributing a dataset

See [CONTRIBUTING.md](CONTRIBUTING.md). Each dataset lives in `datasets/<id>/` with a `dataset.json`, a `prepare.py` and a README. Pull requests are checked automatically (`tools/check_dataset.py`), and the report is posted as a comment.

## Licence

Code: MIT. Data built by these scripts keeps the licence of its sources (see each provenance record).
