# Evaluation protocol for the SoftwareX paper (written 19 Dec 2026, 13:30 Manila, before either study was run)

Joben approved both studies on 19 Dec 2026 ("Yes add them"). Nothing in the planner, the query layer or the accuracy checks is changed after this protocol is written. Results are reported as they come out, including misses and false alarms.

## Code and data versions
- Query layer: browser copy `site/app/pdc.sqlite.gz` from phdatacommons-site v18 (commit 2b9f5a9, 18 Dec 2026; same build as server layer pg-da0d7580).
- Planner: `site/app/planner.js` from the same commit (rule-based planner; the LLM path is not tested).
- Scorer: `eval/run_eval.js` from jilagan/phdatacommons-scripts 363a7a6, unchanged except that its paths point at the v18 planner.
- Render Studio: Ateneo-BUILD/render-studio release v1.0.0 (`src/utils/postChecks.js`, `src/utils/pdc.js`, `src/components/Preview/PostCard.jsx`), unchanged.

## Study 1. Published figures, held out
Purpose: the existing 39-item set was used to fix the planner (first recorded run 17 of 39, after fixes 35 of 39), so it is not a fair test. This study adds items that were never used for tuning.

1. Write the held-out items into `heldout_published.json` before running anything against the layer. Each item has a question typed as a user would type it, the published value, the publisher's document and URL, and the expected place and year. Values are taken from the publisher's own page, not from the layer.
2. Coverage: census 2020 population of places and regions not in the 39-item set; enacted GAA totals for years not in the set; questions the layer should refuse because it holds no such data.
3. Scoring is the existing rule: pass when the answer is within 2% (or the item's own tolerance) for the right place and year, or when a should-refuse item is refused.
4. Run once. Report pass count, outcome per item, and for each miss whether the cause is ours (planner, join) or the source's (definition differs). No fixes are made before the numbers go into the paper.

## Study 2. Fault injection into the accuracy checks
Purpose: measure how often the three check layers flag a known error, and how often they raise a failure on a correct post.

Base posts: every starter query in `src/utils/pdcStarters.js` that runs on the v18 SQLite layer, turned into a post with the app's own `buildPostSpec` (same function the Data library uses), rendered with `PostCard` in a headless DOM (jsdom). A base post must have no `fail` before faults are added. Base posts that fail are reported as false alarms and left out of the fault runs.

Faults (one per run, seed 20261219, position chosen at random among eligible rows):
- R1 value label text changed (drawn text no longer matches its value)
- R2 bar drawn at the wrong length, three sizes: 1%, 5% and 20% of its correct length
- R3 line point drawn at the wrong height, three sizes: 1%, 5% and 20% of the plotted range
- R4 value label shows another row's value
- R5 one bar not drawn
- C1 a number in the answer sentence changed by 5% or 20%
- C2 a number in the answer sentence changed below its printed precision (expected to pass the content check; included to show the limit)
- S1 one data row in the post differs from the re-run query (stale value), at 0.1%, 5% and 20%
- S2 one data row's label no longer appears in the re-run query

The source check re-runs the post's saved SQL on the same local layer (in the app this goes to the server; the comparison code is the same function `recheckAgainstSource`, with `pdcQuery` pointed at the local layer).

Measures: detection = the run produces at least one `fail` that the clean post did not have, from any layer; also reported by layer. False alarm = a `fail` on a clean post. Warnings are counted separately and do not count as detection.

Known limit stated in advance: text-fit checks need real font metrics, which jsdom lacks, so they are not evaluated. Map posts need the boundary file and are excluded.
