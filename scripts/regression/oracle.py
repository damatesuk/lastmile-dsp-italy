"""Oráculo independiente (Python) para la regresión: reimplementa las reglas del dashboard a partir de las constantes de datos del JSX."""
import re, json
from collections import defaultdict

def js2json(txt):
    txt = re.sub(r'//[^\n]*', '', txt)
    txt = re.sub(r'([{,]\s*)([A-Za-z_]\w*)\s*:', r'\1"\2":', txt); txt = re.sub(r',\s*,', ',', txt); txt = re.sub(r',\s*([\]}])', r'\1', txt); return json.loads(txt)

class Data:
    def __init__(self, path):
        s = open(path, encoding="utf-8").read(); self.s = s
        self.NETWORK = js2json(re.search(r'const NETWORK = (\[.*?\n\]);', s, re.S).group(1))
        dep = re.search(r'const ALL_DEPOT_DATA = \{\n(.*?)\n\};', s, re.S).group(1)
        self.DEPOT = {}
        for st in ["UIT4", "UIT1", "UIT7", "UBA1", "UIL7"]:
            blk = re.search(r'%s: \[(.*?)\n  \]' % st, dep, re.S).group(1)
            self.DEPOT[st] = js2json("[" + re.sub(r'//[^\n]*', '', blk) + "]")
        self.NCC_WEEKS = json.loads(re.search(r'const NCC_WEEKS = (\[.*?\]);', s).group(1))
        self.LATE_WEEKS = json.loads(re.search(r'const LATE_WEEKS = (\[.*?\]);', s).group(1))
        self.NCC_STN = json.loads(re.search(r'const NCC_STATION_WEEKLY = (\{.*?\});', s).group(1))
        self.LATE_STN = json.loads(re.search(r'const LATE_STN_WEEKLY = (\{.*?\});', s).group(1))
        self.GT15_STN = json.loads(re.search(r'const LATE_GT15_STN = (\{.*?\});', s).group(1))
        self.NCC_DRIVERS = [d for d in js2json("[" + re.search(r'const NCC_DRIVERS = \[\n(.*?)\n\];', s, re.S).group(1) + "]") if d]
        self.LATE_DRIVERS = [d for d in js2json("[" + re.search(r'const LATE_DRIVERS = \[\n(.*?)\n\];', s, re.S).group(1) + "]") if d]
        self.TID_NAME = dict(re.findall(r'"([A-Z0-9]+)":"([^"]+)"', re.search(r'const TID_NAME = \{(.*?)\n\};', s, re.S).group(1)))
        self.NCC_TID_MAP = dict(re.findall(r'"([^"]+)":"([A-Z0-9]+)"', re.search(r'const NCC_TID_MAP = \{(.*?)\n\};', s, re.S).group(1)))
        self.FLOW_ATTR = json.loads(re.search(r'const FLOW_ATTR = (\[.*?\]);', s).group(1)); self.FLOW_TID = json.loads(re.search(r'const FLOW_TID = (\[.*?\]);', s).group(1))
        self.FLOW = {}
        for line in re.search(r'const FLOW_WEEKS = \{\n(.*?)\n\};', s, re.S).group(1).splitlines():
            line = line.strip().rstrip(','); k, _, v = line.partition(':'); self.FLOW[json.loads(k)] = json.loads(v)
        prod = re.search(r'const PRODUCTIVITY = \{\n(.*?)\n\};', s, re.S).group(1); self.PROD = {}
        for st in ["UIT4", "UIT1", "UIT7", "UBA1", "UIL7"]:
            m = re.search(r'%s: \[(.*?)\n  \]' % st, prod, re.S); self.PROD[st] = js2json("[" + (m.group(1) if m else "") + "]") if m and m.group(1).strip() else []
        self.DAILY = {}
        for line in re.search(r'const DAILY = \{\n(.*?)\n\};', s, re.S).group(1).splitlines():
            line = line.strip().rstrip(','); k, _, v = line.partition(':'); self.DAILY[json.loads(k)] = json.loads(v)
        self.DATA_THROUGH = re.search(r'DATA_THROUGH = "([^"]+)"', s).group(1)
        self.periods = self._periods()
        self.flowKeys = set(self.FLOW)
        self.ev = self._events()

    # ── calendario ──
    @staticmethod
    def pk(y, w): return f"{y}-{w}"
    @staticmethod
    def sk(k): y, w = k.split("-W"); return int(y) * 100 + int(w)
    def _periods(self):
        P = {}
        def get(y, w):
            k = self.pk(y, w)
            if k not in P: P[k] = dict(key=k, year=y, week=w, n=int(w[1:]), sk=y * 100 + int(w[1:]), net=False, kpi=set(), drivers=False, flow=False, prod=set(), daily=set())
            return P[k]
        hasval = lambda r: any(v is not None for f, v in r.items() if f not in ("year", "week"))
        for r in self.NETWORK:
            if hasval(r): get(r["year"], r["week"])["net"] = True
        for st, rows in self.DEPOT.items():
            for r in rows:
                if hasval(r): get(r["year"], r["week"])["kpi"].add(st)
        for k in self.NCC_WEEKS + self.LATE_WEEKS:
            y, w = k.split("-"); get(int(y), w)["drivers"] = True
        for k in self.FLOW: y, w = k.split("-"); get(int(y), w)["flow"] = True
        for st, rows in self.PROD.items():
            for r in rows:
                if r.get("orders") or r.get("routes"): get(r["year"], r["week"])["prod"].add(st)
        import datetime as dt
        for iso, scopes in self.DAILY.items():
            d = dt.date.fromisoformat(iso); sun = d - dt.timedelta(days=(d.weekday() + 1) % 7)
            y = sun.year; w1 = self.sunday(y, 1)
            if self.sunday(y + 1, 1) <= sun: y += 1
            elif w1 > sun: y -= 1
            n = (sun - self.sunday(y, 1)).days // 7 + 1
            p = get(y, f"W{n}")
            for sc, row in scopes.items():
                if row and row.get("o"): p["daily"].add(sc)
        return sorted(P.values(), key=lambda p: p["sk"])
    @staticmethod
    def sunday(year, n):
        import datetime as dt
        d = dt.date(year, 1, 1); d = d - dt.timedelta(days=(d.weekday() + 1) % 7); return d + dt.timedelta(days=7 * (n - 1))

    # ── modelo de conductores (reimplementación independiente) ──
    def _events(self):
        iN = self.FLOW_ATTR.index("Not call compliant"); iL = self.FLOW_ATTR.index("Late Batch Ops Controllable")
        ncc = defaultdict(lambda: defaultdict(lambda: defaultdict(int))); late = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: {"n": 0, "g": 0, "est": False}))); cand = {"ncc": {}, "late": {}}
        for k, w in self.FLOW.items():
            ncc[k]; late[k]
            for d, ai, st, ti, n in w["r"]:
                tid = self.FLOW_TID[ti]
                if ai == iN: ncc[k][st][tid] += n
                if ai == iL: o = late[k][st][tid]; o["n"] += n; o["g"] += n if d == "late_gt15" else 0
        def stfor(stations, k, table):
            if len(stations) == 1: return stations[0], None
            c = [s for s in stations if table.get(s, {}).get(k, 0) > 0]
            return (c[0], None) if len(c) == 1 else ("?", c or stations)
        for d in self.NCC_DRIVERS:
            idd = self.NCC_TID_MAP.get(d["name"], d["name"])
            for k, n in d["w"].items():
                if not n or k in self.flowKeys: continue
                st, c = stfor(d["stations"], k, self.NCC_STN)
                if st == "?": cand["ncc"].setdefault(k, {})[idd] = c
                ncc[k][st][idd] += n
        for d in self.LATE_DRIVERS:
            for k, n in d["w"].items():
                if not n or k in self.flowKeys: continue
                st, c = stfor(d["s"], k, self.LATE_STN)
                if st == "?": cand["late"].setdefault(k, {})[d["tid"]] = c
                o = late[k][st][d["tid"]]; o["n"] += n
                if d.get("wg") and k in d["wg"]: o["g"] += d["wg"][k]
                else: o["g"] += int((n * (d["g"] / d["t"] if d["t"] else 0)) + 0.5); o["est"] = True  # redondeo como Math.round de JS
        return {"ncc": ncc, "late": late, "cand": cand}

    def summarize(self, keys, stations):
        sel = set(stations); ncc = {}; late = {}
        for k in keys:
            for st, byid in self.ev["ncc"].get(k, {}).items():
                uns = st == "?"
                if not uns and st not in sel: continue
                for idd, n in byid.items():
                    c = self.ev["cand"]["ncc"].get(k, {}).get(idd, []) if uns else None
                    if uns and not any(s in sel for s in c): continue
                    r = ncc.setdefault(idd, {"n": 0, "u": 0, "w": {}}); r["n"] += n; r["w"][k] = r["w"].get(k, 0) + n
                    if uns: r["u"] += n
            for st, byid in self.ev["late"].get(k, {}).items():
                uns = st == "?"
                if not uns and st not in sel: continue
                for idd, o in byid.items():
                    c = self.ev["cand"]["late"].get(k, {}).get(idd, []) if uns else None
                    if uns and not any(s in sel for s in c): continue
                    r = late.setdefault(idd, {"n": 0, "g": 0, "u": 0, "ug": 0, "w": {}}); r["n"] += o["n"]; r["g"] += o["g"]; r["w"][k] = r["w"].get(k, 0) + o["n"]
                    if uns: r["u"] += o["n"]; r["ug"] += o["g"]
        head = lambda T: sum(T.get(s, {}).get(k, 0) for k in keys for s in stations)
        return {"ncc": ncc, "late": late, "nccHead": head(self.NCC_STN), "lateHead": head(self.LATE_STN), "gHead": head(self.GT15_STN)}

    # ── KPIs semanales para un ámbito ──
    def orders_of(self, st, year, week):
        p = next((x for x in self.PROD.get(st, []) if x["year"] == year and x["week"] == week), None)
        if p and p.get("orders"): return p["orders"]
        fw = self.FLOW.get(self.pk(year, week)); return (fw or {}).get("o", {}).get(st, 0)
    def scope_values(self, year, week, stations, all_selected):
        net = next((x for x in self.NETWORK if x["year"] == year and x["week"] == week), None) if all_selected else None
        def agg(fld):
            s = n = 0
            for d in stations:
                r = next((x for x in self.DEPOT.get(d, []) if x["year"] == year and x["week"] == week), None)
                v = r.get(fld) if r else None
                if v is None: continue
                k = self.orders_of(d, year, week) or 1; s += v * k; n += k
            return s / n if n else None
        pick = lambda f: (net.get(f) if net and net.get(f) is not None else agg(f))
        out = {f: pick(f) for f in ("late", "ftfdf", "ftpdf", "pdnr", "fdnr", "ftdc", "rfc", "latePk", "latePkFW")}
        out["fondCtrl"] = net.get("ftfdfOC") if net and net.get("ftfdfOC") is not None else agg("fondCtrl")
        pd, fd = out["pdnr"], out["fdnr"]; out["dnr"] = round(pd + fd, 2) if pd is not None and fd is not None else (pd if pd is not None else fd)
        o = r = 0
        for d in stations:
            p = next((x for x in self.PROD.get(d, []) if x["year"] == year and x["week"] == week), None)
            if p: o += p.get("orders", 0); r += p.get("routes", 0)
        out["orders"] = o or None; out["routes"] = r or None; out["dpr"] = o / r if o and r else None
        return out
