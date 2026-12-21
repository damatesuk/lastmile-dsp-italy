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
        self.WIN_DAYS = json.loads(re.search(r'const WIN_DAYS = (\{.*?\});', s).group(1))
        self.DA_DAYS = json.loads(re.search(r'const DA_DAYS = (\{.*?\});', s).group(1))
        m = re.search(r'const WIN_COVERAGE = (\{.*?\});', s); self.WIN_COVERAGE = json.loads(m.group(1)) if m else {}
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
            y, w = self.week_of_day(iso); p = get(y, w)
            for sc, row in scopes.items():
                if row and row.get("o"): p["daily"].add(sc)
        for p in P.values(): p.setdefault("routes", set()); p.setdefault("lates", False); p.setdefault("da", set())
        for iso, stns in getattr(self, "WIN_DAYS", {}).items():
            y, w = self.week_of_day(iso); p = get(y, w); p.setdefault("routes", set()); p.setdefault("lates", False); p.setdefault("da", set())
            for st, hrs in stns.items():
                for v in hrs.values():
                    if v[0] is not None: p["routes"].add(st)
                    if v[3] > 0: p["lates"] = True
        for dd in getattr(self, "DA_DAYS", {}).values():
            for iso, v in dd.items():
                if v[0]: y, w = self.week_of_day(iso); p = get(y, w); p.setdefault("routes", set()); p.setdefault("lates", False); p.setdefault("da", set()); p["da"].add(v[10])
        return sorted(P.values(), key=lambda p: p["sk"])
    def week_of_day(self, iso):
        import datetime as dt
        d = dt.date.fromisoformat(iso); sun = d - dt.timedelta(days=(d.weekday() + 1) % 7)
        y = sun.year
        if self.sunday(y + 1, 1) <= sun: y += 1
        elif self.sunday(y, 1) > sun: y -= 1
        return y, f"W{(sun - self.sunday(y, 1)).days // 7 + 1}"
    def week_days(self, year, week):
        import datetime as dt
        s = self.sunday(year, int(week[1:])); return [(s + dt.timedelta(days=i)).isoformat() for i in range(7)]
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
    ORDER_FIELDS = ["late", "ftfdf", "ftpdf", "pdnr", "fdnr", "ftdc", "fondCtrl"]; ROUTE_FIELDS = ["rfc", "latePk"]
    def scope_counts(self, year, week, stations, all_selected):
        """Recuentos por métrica (round(% × población)) y agregado Σ/Σ — reimplementación independiente de scopeCounts()."""
        net = next((x for x in self.NETWORK if x["year"] == year and x["week"] == week), None) if all_selected else None
        fw = self.FLOW.get(self.pk(year, week), {})
        out = {"key": self.pk(year, week), "orders": 0, "routes": 0, "n": {}, "den": {}, "val": {}, "exact": {}, "unavailable": {}, "contrib": {}, "hasData": False}
        for d in stations:
            p = next((x for x in self.PROD.get(d, []) if x["year"] == year and x["week"] == week), None)
            o = (p or {}).get("orders") or fw.get("o", {}).get(d, 0) or 0; r = (p or {}).get("routes") or 0
            out["orders"] += o; out["routes"] += r
            if o or r: out["contrib"][d] = {"orders": o, "routes": r}
        out["stationRows"] = [d for d in stations if any(x["year"] == year and x["week"] == week and x.get("late") is not None for x in self.DEPOT.get(d, []))]
        pairs = {}
        def put(f, v, den):
            if v is not None: pairs.setdefault(f, []).append((v, den or 0))
        if net:
            for f in self.ORDER_FIELDS: put(f, net.get("ftfdfOC") if f == "fondCtrl" else net.get(f), out["orders"])
            for f in self.ROUTE_FIELDS: put(f, net.get(f), out["routes"])
            put("latePkFW", net.get("latePkFW"), 0)
        else:
            for d in stations:
                r = next((x for x in self.DEPOT.get(d, []) if x["year"] == year and x["week"] == week), None)
                if not r: continue
                c = out["contrib"].get(d, {})
                for f in self.ORDER_FIELDS: put(f, r.get(f), c.get("orders"))
                for f in self.ROUTE_FIELDS: put(f, r.get(f), c.get("routes"))
                put("latePkFW", r.get("latePkFW"), 0)
        jsround = lambda x: int(x + 0.5) if x >= 0 else -int(-x + 0.5)
        for f, ps in pairs.items():
            out["hasData"] = True
            if f == "latePkFW":
                if len(ps) == 1: out["val"][f] = ps[0][0]; out["exact"][f] = True
                else: out["val"][f] = None; out["unavailable"][f] = "fw"
                continue
            if all(den > 0 for _, den in ps):
                out["n"][f] = sum(jsround(v * den / 100) for v, den in ps); out["den"][f] = sum(den for _, den in ps)
                out["val"][f] = round(100 * out["n"][f] / out["den"][f] + 1e-9, 2); out["exact"][f] = True
            else:
                out["val"][f] = round(sum(v for v, _ in ps) / len(ps) + 1e-9, 2); out["exact"][f] = len(ps) == 1
        return out
    def scope_range(self, keys, stations, all_selected):
        plist = [p for p in self.periods if p["key"] in set(keys)]
        weeks = [c for c in (self.scope_counts(p["year"], p["week"], stations, all_selected) for p in plist) if c["hasData"]]
        out = {"keys": [c["key"] for c in weeks], "orders": sum(c["orders"] for c in weeks), "routes": sum(c["routes"] for c in weeks), "n": {}, "den": {}, "val": {}, "exact": {}, "unavailable": {}, "contrib": {}}
        for c in weeks:
            for d, x in c["contrib"].items():
                o = out["contrib"].setdefault(d, {"orders": 0, "routes": 0, "weeks": 0}); o["orders"] += x["orders"]; o["routes"] += x["routes"]; o["weeks"] += 1
        for f in self.ORDER_FIELDS + self.ROUTE_FIELDS + ["latePkFW"]:
            ws = [c for c in weeks if c["val"].get(f) is not None or c["unavailable"].get(f)]
            if not ws: out["val"][f] = None; continue
            if len(ws) == 1:
                c = ws[0]; out["val"][f] = c["val"].get(f); out["exact"][f] = c["exact"].get(f, False)
                if c["n"].get(f) is not None: out["n"][f] = c["n"][f]; out["den"][f] = c["den"][f]
                if c["unavailable"].get(f): out["unavailable"][f] = c["unavailable"][f]
                continue
            if f == "latePkFW": out["val"][f] = None; out["unavailable"][f] = "fw"; continue
            if all(c["exact"].get(f) and c["den"].get(f) and c["n"].get(f) is not None for c in ws):
                out["n"][f] = sum(c["n"][f] for c in ws); out["den"][f] = sum(c["den"][f] for c in ws); out["val"][f] = round(100 * out["n"][f] / out["den"][f] + 1e-9, 2); out["exact"][f] = True
            else:
                vs = [c["val"][f] for c in ws if c["val"].get(f) is not None]; out["val"][f] = round(sum(vs) / len(vs) + 1e-9, 2) if vs else None; out["exact"][f] = False
        v = out["val"]
        if len(weeks) == 1 or not (out["exact"].get("pdnr") and out["exact"].get("fdnr")):
            v["dnr"] = round(v["pdnr"] + v["fdnr"] + 1e-9, 2) if v.get("pdnr") is not None and v.get("fdnr") is not None else (v.get("pdnr") if v.get("pdnr") is not None else v.get("fdnr"))
        else:
            out["n"]["dnr"] = out["n"]["pdnr"] + out["n"]["fdnr"]; out["den"]["dnr"] = out["den"]["pdnr"]; v["dnr"] = round(100 * out["n"]["dnr"] / out["den"]["dnr"] + 1e-9, 2)
        if len(weeks) == 1 and out["n"].get("pdnr") is not None and out["n"].get("fdnr") is not None: out["n"]["dnr"] = out["n"]["pdnr"] + out["n"]["fdnr"]; out["den"]["dnr"] = out["den"]["pdnr"]
        res = dict(out); res.update({f: v.get(f) for f in self.ORDER_FIELDS + self.ROUTE_FIELDS + ["latePkFW", "dnr"]})
        res["orders"] = out["orders"] or None; res["routes"] = out["routes"] or None; res["dpr"] = out["orders"] / out["routes"] if out["orders"] and out["routes"] else None
        return res
    def scope_values(self, year, week, stations, all_selected):
        return self.scope_range([self.pk(year, week)], stations, all_selected)
    def routes_in(self, keys, stations):
        ks = set(keys); ex = 0; days = set()
        for iso, stns in self.WIN_DAYS.items():
            y, w = self.week_of_day(iso)
            if self.pk(y, w) not in ks: continue
            for st in stations:
                for v in stns.get(st, {}).values():
                    if v[0] is not None: ex += v[2]; days.add(iso)
        return ex, len(days)
    def win_model(self, keys, stations):
        """Modelo de la pestaña Time windows: totales por feed, tasa sobre celdas cubiertas, mapa día × ventana."""
        cov = self.WIN_COVERAGE; lf, lt = cov.get("late", ["9999", "0000"])
        starts = sorted(x[0] for x in cov.values()); ends = sorted(x[1] for x in cov.values())
        gmin, gmax = starts[0], ends[-1]
        plist = [p for p in self.periods if p["key"] in set(keys)]
        days = sorted(iso for p in plist for iso in self.week_days(p["year"], p["week"]) if gmin <= iso <= gmax)
        tot = {"late": 0, "gt15": 0, "exec": 0, "lmdp": 0, "sui": 0, "compliant": 0, "windows": 0, "pd": 0}; ovl = {"gt15": 0, "late": 0, "exec": 0, "days": set()}
        hours = {}; heat = []; rfc_days = []; measured = []; pending = []; outside = 0
        for iso in days:
            state = "measured" if lf <= iso <= lt else ("pending" if iso > lt else "none")
            row = {"iso": iso, "gt15": 0, "late": 0, "exec": None, "rfc": False, "state": state}
            for st in stations:
                w = self.WIN_DAYS.get(iso, {}).get(st)
                if not w: continue
                st_rfc = any(v[0] is not None for v in w.values())
                if st_rfc: row["rfc"] = True
                for h, v in w.items():
                    c = hours.setdefault(int(h), {"h": int(h), "late": 0, "gt15": 0, "exec": 0, "lmdp": 0, "rfcDays": 0, "covDays": 0, "covGt15": 0, "covExec": 0})
                    has = v[0] is not None
                    if has:
                        tot["lmdp"] += v[0]; tot["sui"] += v[1]; tot["exec"] += v[2]; tot["windows"] += 1; tot["compliant"] += 1 if v[2] >= v[0] else 0
                        c["lmdp"] += v[0]; c["exec"] += v[2]; c["rfcDays"] += 1; row["exec"] = (row["exec"] or 0) + v[2]
                    tot["late"] += v[3]; tot["gt15"] += v[4]; tot["pd"] += v[5]; c["late"] += v[3]; c["gt15"] += v[4]; row["late"] += v[3]; row["gt15"] += v[4]
                    if has and state == "measured": c["covDays"] += 1; c["covGt15"] += v[4]; c["covExec"] += v[2]; ovl["gt15"] += v[4]; ovl["late"] += v[3]; ovl["exec"] += v[2]; ovl["days"].add(iso)
                    elif (not has) and st_rfc and state == "measured": outside += v[4]
            if row["rfc"]: rfc_days.append(iso)
            if state == "measured": measured.append(iso)
            elif state == "pending": pending.append(iso)
            heat.append(row)
        da_days = sorted({iso for dd in self.DA_DAYS.values() for iso, v in dd.items() if v[10] in stations and self.pk(*self.week_of_day(iso)) in set(keys)})
        drivers = len({tid for tid, dd in self.DA_DAYS.items() if any(v[10] in stations and self.pk(*self.week_of_day(iso)) in set(keys) for iso, v in dd.items())})
        return {"days": days, "tot": tot, "ovl": {"gt15": ovl["gt15"], "late": ovl["late"], "exec": ovl["exec"], "days": sorted(ovl["days"]), "rate": round(ovl["gt15"] / ovl["exec"] + 1e-9, 2) if ovl["exec"] else None},
                "hours": sorted(hours.values(), key=lambda c: c["h"]), "heat": heat, "heatTotal": sum(r["gt15"] for r in heat), "rfcDays": rfc_days, "measured": measured, "pending": pending, "daDays": da_days, "drivers": drivers, "outsideRfc": outside}
