import re, difflib, collections
def norm(s):
    s = (s or '').lower().strip(); s = re.sub(r'\(.*?\)', '', s)
    s = re.sub(r'\bcity of\b|\bcity\b|\bmunicipality of\b', '', s); s = s.replace('ñ', 'n')
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()
FIX = {'kaloocan': 'caloocan', 'kalookan': 'caloocan', 'bumbaran': 'amai manabilang', 'ozamis': 'ozamiz', 'jetafe': 'getafe', 'pozzorubio': 'pozorrubio', 'sal lapadan': 'sallapadan',
       'pres c p garcia': 'president carlos p garcia', 'pres carlos p garcia': 'president carlos p garcia', 'shariff aguak': 'shariff aguak'}
class Matcher:
    def __init__(self, rows):  # rows: (code, name, province_name, region_code)
        self.by = collections.defaultdict(set); self.prov = {}; self.inprov = collections.defaultdict(dict)
        for code, name, prov, reg in rows:
            n = norm(name)
            p = None if prov.endswith(('(NCR)', '(independent city)')) else norm(prov)
            self.by[n].add(code); self.prov[code] = (p, reg)
            if p: self.inprov[p][n] = code
        self.provnames = list(self.inprov)
    def pick(self, cands, p):
        same = [x for x in cands if self.prov[x][0] and (self.prov[x][0] == p or self.prov[x][0].startswith(p) or p.startswith(self.prov[x][0]))]
        if len(same) == 1: return same[0]
        if p.startswith('ncr'):
            c = [x for x in cands if self.prov[x][1] == 'PH13']
            return c[0] if len(c) == 1 else None
        if not same:
            c = [x for x in cands if self.prov[x][0] is None]   # independent cities sit under their geographic province in COMELEC files
            if len(c) == 1: return c[0]
            if len(cands) == 1: return next(iter(cands))
        return None
    def match(self, prov, city):
        return self.match_how(prov, city)[0]

    def match_how(self, prov, city):
        """Return (code, method, confidence). method: exact, spelling-fix, prefix, fuzzy, none."""
        p, n0 = norm(prov), norm(city)
        n = re.sub(r'\s+capital$', '', n0); fixed = FIX.get(n, n)
        toks = fixed.split()
        for k in range(len(toks), 0, -1):   # "lapu lapu opon" -> "lapu lapu"; "balagtas bigaa" -> "balagtas"
            c = self.by.get(' '.join(toks[:k]))
            if c:
                r = self.pick(c, p)
                if r:
                    if k < len(toks): return r, 'prefix', 0.9
                    if fixed != n: return r, 'spelling-fix', 0.95
                    return r, 'exact', 1.0
        # fuzzy within the province
        pk = p if p in self.inprov else (difflib.get_close_matches(p, self.provnames, 1, 0.85) or [None])[0]
        if pk:
            m = difflib.get_close_matches(fixed, list(self.inprov[pk]), 1, 0.8)
            if m:
                return self.inprov[pk][m[0]], 'fuzzy', round(difflib.SequenceMatcher(None, fixed, m[0]).ratio(), 2)
        return None, 'none', 0.0
