"""Join correctness: run the place matcher on hand-checked cases and report the join table from the layer.
usage: run_join_eval.py <pdc.sqlite> <joins.json> <out.json>"""
import json, os, sqlite3, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
from place_match import Matcher
db, cases, out = sys.argv[1:4]
con = sqlite3.connect(db)
M = Matcher(con.execute("SELECT c.code,c.name,p.name,c.region FROM place c JOIN place p ON p.code=c.parent WHERE c.type='city'").fetchall())
name = dict(con.execute("SELECT code,name FROM place").fetchall())
res = []
for prov, town, want in json.load(open(cases))['matcher_cases']:
    code, how, conf = M.match_how(prov, town)
    got = name.get(code)
    res.append(dict(source=f'{town}, {prov}', expected=want, got=got, method=how, confidence=conf, pass_=(got == want)))
rep = [dict(zip(['dataset', 'key', 'level', 'method', 'matched', 'total', 'rate', 'note'], r)) for r in con.execute('SELECT * FROM join_report')]
flags = dict(con.execute('SELECT method, COUNT(*) FROM join_flag GROUP BY method').fetchall())
s = dict(cases=len(res), pass_=sum(r['pass_'] for r in res))
json.dump(dict(summary=s, cases=res, join_report=rep, flags=flags), open(out, 'w'), indent=1)
print(s)
for r in res:
    print('PASS' if r['pass_'] else 'FAIL', r['source'], '->', r['got'], r['method'], r['confidence'], '' if r['pass_'] else f"(expected {r['expected']})")
