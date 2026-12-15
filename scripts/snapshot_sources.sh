#!/bin/bash
# Save untouched copies of third-party sources for PH Data Commons, with checksums.
# Usage: scripts/snapshot_sources.sh <snapshot_dir>
# Writes: open-budget-data_<commit>.bundle (git bundle of the exact commit),
#         dpwh_projects_<date>.jsonl.gz (full pull of api.dpwh.bettergov.ph/projects),
#         SHA256SUMS and snapshot_log.txt
set -euo pipefail
export PATH=/opt/homebrew/bin:/usr/bin:/bin:$PATH
OUT="$1"; mkdir -p "$OUT"; cd "$OUT"
LOG="$OUT/snapshot_log.txt"
echo "started $(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$LOG"

# 1. BetterGov open-budget-data at the commit used on 29 Nov 2026
COMMIT=db1b6c28b30b2000eeb6cc4203d58082f80fccde
TMP=$(mktemp -d)
git clone -q --depth 1 https://github.com/bettergovph/open-budget-data "$TMP/obd"
HEAD=$(git -C "$TMP/obd" rev-parse HEAD)
echo "open-budget-data HEAD $HEAD (expected $COMMIT)" >> "$LOG"
git -C "$TMP/obd" bundle create "$OUT/open-budget-data_${HEAD}.bundle" HEAD main 2>>"$LOG"
git -C "$TMP/obd" ls-tree -r HEAD > "$OUT/open-budget-data_${HEAD}_tree.txt"
rm -rf "$TMP"

# 2. DPWH projects via BetterGov's API
D=$(date -u +%Y-%m-%d)
/usr/bin/python3 - "$OUT/dpwh_projects_${D}.jsonl" <<'PY'
import json, sys, time, urllib.request, gzip
path = sys.argv[1]
page, n, total = 1, 0, None
with open(path, 'w', encoding='utf-8') as out:
    while True:
        url = f'https://api.dpwh.bettergov.ph/projects?page={page}&limit=5000'
        for attempt in range(5):
            try:
                req = urllib.request.Request(url, headers={'User-Agent': 'PH-Data-Commons/0.1 (Ateneo BUILD; research mirror)'})
                d = json.load(urllib.request.urlopen(req, timeout=120))
                break
            except Exception as e:
                time.sleep(2 ** attempt)
        else:
            sys.exit('failed page %d' % page)
        rows = d['data']['data']; pg = d['data']['pagination']; total = pg['totalCount']
        for r in rows:
            out.write(json.dumps(r, ensure_ascii=False) + '\n'); n += 1
        if not pg.get('hasNext'):
            break
        page += 1; time.sleep(1)
json.dump({'pulled_at_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
           'api': 'https://api.dpwh.bettergov.ph/projects', 'rows': n, 'total_reported': total,
           'summary': d['data'].get('summary')}, open(path + '.meta.json', 'w'), indent=1)
print('dpwh rows', n, total)
PY
gzip -n -9 "$OUT/dpwh_projects_${D}.jsonl"

shasum -a 256 *.bundle *.jsonl.gz *.meta.json *_tree.txt > SHA256SUMS
echo "finished $(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$LOG"
echo DONE >> "$LOG"
