"""Body of the site's Eval page, built from eval/results/latest/*.json (eval/run_all.sh output)."""
import html, json
from pathlib import Path


def eval_page(root):
    R = Path(root) / 'eval' / 'results' / 'latest'
    if not (R / 'published.json').exists():
        return None
    E = lambda x: html.escape(str(x if x is not None else ''))
    pub = json.loads((R / 'published.json').read_text())
    joins = json.loads((R / 'joins.json').read_text())
    pd, ph = (json.loads((R / f).read_text())['summary'] for f in ('psic_dev.json', 'psic_heldout.json'))
    bench = json.loads((R / 'bench.json').read_text())['all']
    srv = json.loads((R / 'server_parity.json').read_text()) if (R / 'server_parity.json').exists() else None
    ps = pub['summary']

    def num(v):
        return f'{v:,.0f}' if isinstance(v, (int, float)) and abs(v) >= 100 else E(v)

    def exp(r):
        x = r['expected']
        return 'refuse' if x.get('refuse') else x.get('value', x.get('top', ''))

    src = pub['sources']
    rows = ''.join(
        f'<tr class="{"ok" if r["pass"] else "bad"}"><td><code>{E(r["id"])}</code></td><td>{E(r["cat"])}</td><td>{E(r["q"])}</td>'
        f'<td class="n">{num(exp(r))}</td><td class="n">{num(r.get("got"))}</td><td>{E(r["outcome"])}</td>'
        f'<td><a href="{E(src.get(r["src"], {}).get("url", ""))}">{E(src.get(r["src"], {}).get("publisher", r["src"]))}</a></td></tr>'
        for r in pub['results'])
    cats = ''.join(f'<tr><td>{E(c)}</td><td class="n">{v["pass"]} of {v["n"]}</td></tr>' for c, v in ps['by_category'].items())
    jr = ''.join(f'<tr><td>{E(j["dataset"])}</td><td>{E(j["key"])}</td><td class="n">{j["matched"]:,} of {j["total"]:,}</td>'
                 f'<td class="n">{j["rate"] * 100:.1f}%</td><td>{E(j["note"])}</td></tr>' for j in joins['join_report'])
    jc = ''.join(f'<tr class="{"ok" if c["pass_"] else "bad"}"><td>{E(c["source"])}</td><td>{E(c["expected"])}</td><td>{E(c["got"])}</td>'
                 f'<td>{E(c["method"])}</td><td class="n">{c["confidence"]}</td></tr>' for c in joins['cases'])
    nflags = sum(joins['flags'].values()) if isinstance(joins['flags'], dict) else len(joins['flags'])
    srvh = (f'<h2>5. Server database parity</h2><p>{srv["same"]} of {srv["total"]} benchmark and eval queries return the same rows on the '
            f'server database as on the offline copy. {E(srv.get("note", ""))}</p>') if srv else ''
    return f'''
<h1 class="pt">How we test the answers</h1>
<p class="note">These checks run on every build of the query layer and can be rerun with <code>eval/run_all.sh</code> in the scripts repository. Last run {E(ps["run_at"][:10])}, rule-based planner.</p>
<div class="kpis kpis4"><div class="kpi"><b>{ps["pass"]} of {ps["items"]}</b><span>published figures matched</span></div><div class="kpi"><b>{bench["correct"]} of {bench["questions"]}</b><span>benchmark questions correct</span></div>
<div class="kpi"><b>{joins["summary"]["pass_"]} of {joins["summary"]["cases"]}</b><span>hand-checked place joins right</span></div><div class="kpi"><b>{ph["exact"]} of {ph["cases"]}</b><span>held-out PSIC cases exact</span></div></div>
<h2>1. Published figures</h2>
<p>We collected figures that agencies and newspapers published (PSA census counts, DBM budget totals, DPWH flood-control totals, Ookla speeds) and asked the commons the same question. A figure passes when the answer is within 2%, or the item's own tolerance, for the right place and year. Some questions should be refused, such as GDP or crime, because the commons does not hold that data. The first run passed 19 of 39. Planner fixes brought it to {ps["pass"]}. The misses that remain are differences in definition, shown in the table.</p>
<table class="grid"><thead><tr><th>Kind of question</th><th>Passed</th></tr></thead><tbody>{cats}</tbody></table>
<table class="grid"><thead><tr><th>Id</th><th>Kind</th><th>Question</th><th>Published</th><th>Commons</th><th>Outcome</th><th>Source</th></tr></thead><tbody>{rows}</tbody></table>
<h2>2. Benchmark questions</h2><p>{bench["questions"]} questions with hand-written reference SQL. An answer is correct when its rows match the reference: {bench["correct"]} correct, {bench["valid_sql"]} with valid SQL.</p>
<h2>3. Joins</h2><p>Datasets join on PSGC place codes, year, and keys such as school ID and PSIC. Each join records its match rate against a floor. A rate below the floor warns and never blocks a dataset. Matches that are not exact carry a method and a confidence ({nflags} flags, table <code>join_flag</code>).</p>
<table class="grid"><thead><tr><th>Dataset</th><th>Key</th><th>Matched</th><th>Rate</th><th>Methods</th></tr></thead><tbody>{jr}</tbody></table>
<p>Hand-checked cases for the place matcher: hard spellings, renamed cities, the same name in different provinces.</p>
<table class="grid"><thead><tr><th>Source text</th><th>Expected</th><th>Matched</th><th>Method</th><th>Confidence</th></tr></thead><tbody>{jc}</tbody></table>
<h2>4. PSIC classification</h2>
<p>The <a href="classify.html">Classify</a> page suggests PSIC 2019 classes. It was tuned on {pd["cases"]} development cases ({pd["exact"]} exact after tuning), then scored once on {ph["cases"]} held-out cases written before tuning: {ph["exact"]} exact, {ph["same_group"]} in the same group, {ph["in_top3"]} in the top three, {ph["wrong"]} wrong. Suggestions on StartupPulse and tech-firm records come from names and sector tags only, so their confidence is capped at medium.</p>
{srvh}'''
