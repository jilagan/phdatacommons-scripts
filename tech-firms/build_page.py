"""Write the PH Data Commons page for the tech, digital and data firms dataset.
Usage: build_page.py out/tech_firms.json site_dir"""
import json, sys, os, collections, html
src, site = sys.argv[1:3]
D = json.load(open(src)); R = D['records']; n = len(R)
D_all = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(src))), 'resolved.json')))['orgs']
E = html.escape
ms = collections.Counter(m['association'] for r in R for m in r['memberships'])
multi = sum(len({m['association'] for m in r['memberships']}) > 1 for r in R)
geo = [r for r in R if r['lat'] is not None]
prec = collections.Counter(r['geo']['precision'] for r in geo)
ncr = sum(r['region'] == 'NCR' for r in geo)
links = sum(bool(r['links']) for r in R)
er = sum(any(f.startswith('ER') for f in r['flags']) for r in R)
multi_geo = sum(any(f.startswith('GEO: ') and 'places match' in f for f in r['flags']) for r in R)
fallback = sum(any('fallback query' in f for f in r['flags']) for r in R)
name_mode = sum((r.get('address_source') or {}).get('kind') == 'OpenStreetMap' for r in geo)
types = collections.Counter(r['entity_type'] for r in R)
S = D.get('er', {})
def sz(p):
    b = os.path.getsize(p); return f'{b/1e6:.1f} MB' if b > 1e6 else f'{round(b/1e3)} KB'
out = os.path.dirname(src)
files = [('tech_firms.csv', 'CSV, one row per organisation'), ('memberships.csv', 'CSV, one row per association listing'),
         ('entity_resolution_log.csv', 'CSV, every merge and every flagged pair'), ('startuppulse_links.csv', 'CSV, links to StartupPulse records'),
         ('tech_firms.json', 'JSON, full records with aliases, address_source and geo')]
cols = [('id', 'Lab ID: "org:" plus a slug of the normalised name. Stable across rebuilds.'), ('name', 'Name as chosen from the listings'),
        ('entity_type', 'company, academe, association or non-profit, government'), ('sector_tags', 'it-bpm (IBPAP), software (PSIA), analytics-ai (AAP), startup'),
        ('in_ibpap', '1 if on the IBPAP member list on 15 Dec 2026'), ('in_aap', '1 if on the AAP member list'), ('in_psia', '1 if on the PSIA member list'),
        ('website', 'Website as the association lists it'), ('address', 'Street address'), ('city', 'City or municipality'), ('region', 'Region'),
        ('lat', 'Latitude'), ('lng', 'Longitude'), ('geo_precision', 'building, street, district, city or region'), ('geocoder', 'Geocoder used'),
        ('geo_query', 'Text sent to the geocoder'), ('osm', 'OpenStreetMap object matched'), ('address_source_kind', 'Where the address came from'),
        ('address_source_url', 'URL of the address source'), ('address_retrieved', 'Date the address was taken'),
        ('startuppulse_ids', 'Matching StartupPulse record IDs, with match confidence'), ('flags', 'Problems to check, separated by |')]
body = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tech, digital and data firms (IBPAP, AAP, PSIA members) | PH Data Commons</title>
<meta name="claude:search" content="A catalog of Philippine public datasets from the BUILD lab at Ateneo: barangay census and boundary crosswalk, NCR schools, industry codes, the national budget and startups. Each page lists the source, method, columns and known problems, in a ruled ledger layout.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Source+Serif+4:opsz,wght@8..60,400;8..60,600&family=Public+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../../style.css">

</head>
<body>
<header class="mast">
  <div class="wrap mast-in">
    <a class="brand" href="../../index.html">PH Data Commons</a>
    <span class="by">Ateneo BUILD</span>
  </div>
</header>
<main class="wrap">
<nav class="crumb"><a href="../../index.html">All datasets</a></nav>
<header class="dhead">
  <span class="st st-sandbox">Sandbox, not public</span>
  <h1>Tech, digital and data firms (IBPAP, AAP, PSIA members)</h1>
  <p class="lede">Member organisations of three Philippine industry associations, merged into one list, with addresses and map points.</p>
  <p class="src"><span class="lbl">Source</span> Public member directories of IBPAP, AAP and PSIA, read 15 Dec 2026; addresses from a Feb 2026 lab list and OpenStreetMap</p>
</header>
<div class="cols">
<div class="main">
<p>Every organisation listed on 15 Dec 2026 as a member of the IT and Business Process Association of the Philippines (IBPAP), the Analytics and Artificial Intelligence Association of the Philippines (AAP) or the Philippine Software Industry Association (PSIA). Organisations on more than one list appear once, with each listing kept as an alias.</p>
<p>AAP here is aap.ph, the analytics and AI association. The lab&#x27;s Feb 2026 sheet labelled it an animation association by mistake. The Animation Council of the Philippines is a separate IBPAP member.</p>
<p>The dataset is built so it can later hold other tech, digital and data firms under the same IDs. It also links to StartupPulse records where the same company appears there.</p>
<h2 id="problems">Known problems</h2><ol class="problems">
<li>{n - len(geo)} of {n} organisations have no map point. Most are IBPAP members found only by name, with no address on the member list and no match in OpenStreetMap. Company websites were not read for addresses in this round.</li>
<li>{name_mode} points come from an OpenStreetMap place matched by name. A name match can pick a branch or a namesake. {multi_geo} of these have more than one matching place more than 5 km apart; the first was used and the record is flagged.</li>
<li>Addresses for {len(geo) - name_mode} organisations come from the lab&#x27;s Feb 2026 list made for a Makati creative industries mapping. They were not re-checked on 15 Dec 2026. {fallback} of them could not be found as a full address and were placed on a shorter form (building, district or city); see geo_precision.</li>
<li>The Feb 2026 list carried its own map points from Mapbox. Some were wrong (for example an office placed on a Quezon City street with the same name as a Makati one), and Mapbox terms bar republishing them. All points here are new OpenStreetMap lookups.</li>
<li>{er} organisations carry an ER flag: a pair that may be the same organisation (same website domain with different names, or very similar names). These pairs were not merged. See entity_resolution_log.csv.</li>
<li>Two PSIA logos link to another company&#x27;s website (Dexcom and Flexisource). They are kept under the name on the logo.</li>
<li>{len(D_all) - n} organisations on the Feb 2026 list are on none of the three lists now. They are left out.</li>
<li>The member pages were read once. They are not archived, so a later rebuild may see a different list.</li>
</ol>
<h2 id="provenance">Where this came from</h2><ol class="prov">
<li><span class="pstep">Published</span> IBPAP member directory <span class="tag tag-non">Association list</span><span class="pd"><a href="https://www.ibpap.org/members">https://www.ibpap.org/members</a> · all 33 pages read 15 Dec 2026 · {ms['IBPAP']} listings</span></li>
<li><span class="pstep">Published</span> AAP member page <span class="tag tag-non">Association list</span><span class="pd"><a href="https://aap.ph/our-members">https://aap.ph/our-members</a> · read 15 Dec 2026 · {ms['AAP']} listings in five sections (industry, solutions providers, academe, government and non-profit, startups)</span></li>
<li><span class="pstep">Published</span> PSIA member page <span class="tag tag-non">Association list</span><span class="pd"><a href="https://psia.org.ph/our-members">https://psia.org.ph/our-members</a> · logo grid; names and websites read from logo links, 15 Dec 2026 · {ms['PSIA']} listings</span></li>
<li><span class="pstep">Earlier list</span> BUILD lab, Makati creative industries mapping, Feb 2026 <span class="tag tag-non">Lab file, not public</span><span class="pd">252 association rows with addresses gathered from company websites and directories. Used for addresses only.</span></li>
<li><span class="pstep">Geocoded</span> OpenStreetMap through Nominatim and Photon <span class="tag tag-off">ODbL</span><span class="pd">15 Dec 2026 · one request every 1.5 to 3 seconds · {len(geo)} points</span></li>
<li><span class="pstep">Processed</span> BUILD lab <span class="pd">15 Dec 2026 · listings in: {sum(ms.values())} current plus 252 from Feb · organisations out: {n} · scripts <code>resolve.py</code>, <code>build_queries.py</code>, <code>build_dataset.py</code></span></li>
</ol>
<h2 id="rebuild">Rebuild from public sources</h2><p><span class="st st-draft">Partly</span> The member lists, OpenStreetMap and the scripts are public. The Feb 2026 address list is a lab file, and the member pages change over time. The raw lists as read on 15 Dec 2026 are saved with the data.</p>
<table class="plain"><thead><tr><th>Public input</th><th>Version and retrieval</th></tr></thead><tbody>
<tr><td><a href="https://www.ibpap.org/members">IBPAP members</a></td><td>Read 15 Dec 2026 (raw list ibpap_2026-12-15.txt)</td></tr>
<tr><td><a href="https://aap.ph/our-members">AAP members</a></td><td>Read 15 Dec 2026 (aap_2026-12-15.txt)</td></tr>
<tr><td><a href="https://psia.org.ph/our-members">PSIA members</a></td><td>Read 15 Dec 2026 (psia_2026-12-15.txt)</td></tr>
<tr><td><a href="https://nominatim.openstreetmap.org/">OpenStreetMap via Nominatim</a></td><td>Queried 15 Dec 2026; each record keeps its query and OSM object</td></tr>
</tbody></table>
<h3>Steps</h3><ol><li>Read the three member pages into the raw lists.</li><li>Run resolve.py to merge listings into organisations.</li><li>Run build_queries.py, geocode each query on Nominatim one per 2 seconds, then run build_dataset.py.</li></ol>
<h3>What is not public yet</h3><ul><li>The Feb 2026 address list (a lab Google Sheet). Its addresses are in this dataset with their recorded source, so they can be checked one by one.</li><li>Snapshots of the member pages. None were archived.</li></ul>
<h2 id="er">How duplicates were merged</h2>
<p>Each listing became one alias. Listings were merged into one organisation when they had the same normalised name (legal suffixes such as Inc. and Corp. removed), or the same website domain and one name starting with the other, or the same domain and an acronym or near-identical spelling. Same domain with different names, and very similar names on different domains, were flagged and not merged. Campus names keep their place, so two campuses of one university stay apart. Every merge and flag is in entity_resolution_log.csv.</p>
<p>{links} organisations match a StartupPulse record by name or website. Each link has a rule and a confidence (high, medium, low). Low links are leads to check.</p>
<h2>Columns</h2><table class="plain"><tbody>''' + ''.join(f'<tr><td class="code">{c}</td><td>{E(t)}</td></tr>' for c, t in cols) + f'''</tbody></table>
</div><aside class="side">
<dl class="facts"><div><dt>Organisations</dt><dd>{n:,}</dd></div><div><dt>Listings: IBPAP / AAP / PSIA</dt><dd>{ms['IBPAP']} / {ms['AAP']} / {ms['PSIA']}</dd></div><div><dt>On two or more lists</dt><dd>{multi}</dd></div><div><dt>Companies</dt><dd>{types['company']}</dd></div><div><dt>Schools and universities</dt><dd>{types['academe']}</dd></div><div><dt>With a map point</dt><dd>{len(geo)}</dd></div><div><dt>Point at building level</dt><dd>{prec['building']}</dd></div><div><dt>In Metro Manila</dt><dd>{ncr}</dd></div><div><dt>Linked to StartupPulse</dt><dd>{links}</dd></div><div><dt>Pulled</dt><dd>15 Dec 2026</dd></div></dl>
<h3>Download</h3><ul class="files">''' + ''.join(f'<li><button type="button" class="dl" data-f="../../data/{f}">{f}</button><span>{d} &middot; {sz(os.path.join(out, f))}</span></li>' for f, d in files) + '''</ul>
<h3>Cite</h3><p class="cite">BUILD, Ateneo de Manila University (2026). <i>Tech, digital and data firms (IBPAP, AAP, PSIA members)</i>. PH Data Commons. Version 2026-12, sandbox. Map data &copy; OpenStreetMap contributors, ODbL.</p>
</aside></div>
<p class="dlmsg" id="dlmsg" role="status"></p><script src="../../dl.js"></script>
</main>
<footer class="wrap foot">
  <p>PH Data Commons is run by BUILD, John Gokongwei School of Management, Ateneo de Manila University. Each dataset page lists its sources and known problems.</p>
  <p class="draftnote">Private preview. Not yet released. Includes sandbox datasets.</p>
</footer>
</body>
</html>
'''
os.makedirs(f'{site}/d/tech-firms', exist_ok=True)
open(f'{site}/d/tech-firms/index.html', 'w').write(body)
idx = open(f'{site}/index.html').read()
row = f'''<tr>
<td class="t"><a href="d/tech-firms/index.html">Tech, digital and data firms (IBPAP, AAP, PSIA members)</a><span class="sub">Members of three industry associations, merged into one list, with addresses and map points.</span></td>
<td class="num">{n:,}</td>
<td>Philippines</td>
<td><span class="st st-sandbox">Sandbox, not public</span></td>
<td><a href="d/tech-firms/index.html#rebuild" class="st st-draft">Partly</a></td>
</tr>
</tbody>'''
if 'd/tech-firms/' not in idx:
    idx = idx.replace('</tr>\n</tbody>', '</tr>' + row, 1)
open(f'{site}/index.html', 'w').write(idx)
print('ok', n, len(geo), dict(prec))
