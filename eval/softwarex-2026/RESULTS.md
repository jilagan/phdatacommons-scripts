# Results (run 19 Dec 2026, under PROTOCOL.md)

## Study 1. Held-out published figures
Run once, 19 Dec 2026, 13:11 Manila, rule-based planner from phdatacommons-site v18, layer pg-da0d7580. No fixes made before reporting.

- 16 of 18 pass. Lookup 5/6, aggregation 6/7, ranking 2/2, should-refuse 3/3.
- h-pop-08 "Population of the Bangsamoro region": wrong place. Our miss. The planner does not recognise "Bangsamoro region" as a region name.
- h-bud-05 "DepEd budget 2020": the layer gives PHP 554.2B, the item expected PHP 692.6B. Found later (19 Dec): an error in the item. PHP 692.6B is the education-sector total (DepEd 554.2 + SUCs 77.4 + CHED 47.9 + TESDA 13.2 in the FY2020 GAA rows), so the layer answered correctly. The score stays 16/18 because the protocol froze it.
- Files: heldout_published.json (items and sources), heldout_result.json (per-item output).

## Dev set re-run on v18
35 of 39 items pass, same as the published post-fix figure. The first recorded run in the scripts repo (eval/results/2026-12-17-rules-baseline.json) is 17 of 39. File: dev39_rerun_v18.json.

## Study 2. Fault injection into the accuracy checks
- Base figures: 9 starter queries with bar or line charts. Skipped: 1 map, 1 tile chart (out of scope), 3 POGO panel queries (table not in the v18 layer).
- False alarm: 1 of 9 correct figures (bills-per-congress). Its answer says "Congress 19", and the content check reads 19 as a data claim. Left out of the fault runs.
- 510 runs on the other 8 figures, seed 20261219, 5 repetitions per fault and size. 483 caught (94.7%).
- Render faults 217/230, all by the render check. Content faults 106/120, all by the content check. Source faults 160/160 by the source re-run, 28 of them also by the content check.
- Misses: bars under 2.5 px are not measured, so a wrong largest bar on a chart of tiny bars passes; altered numbers that equal a ratio or percentage change between chart values pass (14 of 120); faults below tolerance (0.75 px, or half the last printed digit) pass.
- Deviation from protocol: C2 ("change below printed precision") leaves the printed text identical, so it was run as a change to the last printed digit.
- Text-fit checks were not tested, because jsdom has no font metrics (measureText was stubbed).
- Files: fault_injection/run.jsx, setup.js, starters_src.js, starters_shim.js, fi_result.json.
