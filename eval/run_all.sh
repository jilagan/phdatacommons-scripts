#!/bin/sh
# Run every PH Data Commons evaluation against one build of the query layer.
# usage: eval/run_all.sh <semantic_dir> <towns_or_places.json> <psic.json> <out_dir>
# semantic_dir holds pdc.sqlite and schema.json (scripts/build_semantic.py output).
set -e
SEM=$1; PLACES=$2; PSIC=$3; OUT=$4
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$OUT"
node "$HERE/run_eval.js" "$SEM/pdc.sqlite" "$SEM/schema.json" "$PLACES" "$HERE/published.json" "$OUT/published.json"
python3 -I "$HERE/run_join_eval.py" "$SEM/pdc.sqlite" "$HERE/joins.json" "$OUT/joins.json"
node "$HERE/run_psic_eval.js" "$PSIC" "$HERE/psic_cases.json" "$OUT/psic_dev.json"
node "$HERE/run_psic_eval.js" "$PSIC" "$HERE/psic_heldout.json" "$OUT/psic_heldout.json"
node "$HERE/../bench/run_bench.js" "$SEM/pdc.sqlite" "$SEM/schema.json" "$PLACES" "$OUT/bench.json"
echo "results in $OUT"
