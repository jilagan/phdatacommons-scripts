"""Build Nominatim query candidates per org. Address-based for orgs with a known address,
name-based POI search for the rest."""
import json, re, sys
d = json.load(open(sys.argv[1])); out = sys.argv[2]
FLOOR = re.compile(r'\b(\d+(st|nd|rd|th)?\s*(&|and|-)\s*\d+(st|nd|rd|th)?\s*floors?|\d+(st|nd|rd|th)?[\s-]*(floors?|flr\.?|/f|f)\b|(lgf|ugf|gf|g/f)\b|(units?|suites?|rooms?|rm\.?|u-?)\s*[\w-]+(\s*(&|and)\s*[\w-]+)?|floors?\s*\d+(\s*-\s*\d+)?|penthouse|ph\d+|\d+f\b)', re.I)
def clean(a):
    a = re.sub(r'\(.*?\)', ' ', a)
    a = FLOOR.sub(' ', a)
    a = re.sub(r'\s*,\s*', ', ', a); a = re.sub(r'(,\s*)+', ', ', a); a = re.sub(r'\s+', ' ', a)
    return a.strip(' ,')
qs = []
for o in d['orgs']:
    if not o['memberships']: continue
    pri = [p for p in o['_prior'] if p.get('Address 1')]
    if pri:
        p = pri[0]; a = clean(p['Address 1']); parts = [x.strip() for x in a.split(',') if x.strip()]
        cand = [a + ', Philippines']
        if len(parts) >= 3: cand.append(', '.join(parts[1:]) + ', Philippines')   # drop building name
        if len(parts) >= 2: cand.append(parts[0] + ', ' + parts[-1] + ', Philippines')  # building + city
        city = (p.get('City') or '').split('(')[0].strip()
        if city: cand.append(city + ', Philippines')
        qs.append(dict(id=o['id'], mode='address', address=p['Address 1'], address_src=p.get('Address Source'), q=list(dict.fromkeys(cand))))
    else:
        nm = o['name']
        nm2 = re.sub(r'\s*\(.*?\)', '', nm).split(' / ')[0].strip()
        qs.append(dict(id=o['id'], mode='name', name=nm, q=list(dict.fromkeys([nm2])) ))
json.dump(qs, open(out, 'w'))
print(len(qs), sum(q['mode']=='address' for q in qs))
for q in qs[:5]: print(q['q'])
