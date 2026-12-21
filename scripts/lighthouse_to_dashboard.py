#!/usr/bin/env python3
"""
lighthouse_to_dashboard.py
==========================
Convierte las exportaciones CSV del dashboard QuickSight "AGL DSP Lighthouse"
en las constantes de datos de src/Dashboard.jsx y las fusiona en el fichero.

Entradas (carpeta data/lighthouse/<fecha>/):
  quality_metrics_by_station_*.csv   pivot "Metric by Show By..." con Show By = 4. By Station Code, granularidad semanal
  quality_metrics_network_*.csv      misma pivot con Show By = 5. By DSP Company
  business_metrics_by_station_*.csv  pivot "Business Metrics" (Orders / Routes) por estación y semana
  order_level_defects_*.csv          tabla "Order Level Data" (una fila por defecto de pedido)
  business_metrics_daily_*.csv, quality_metrics_daily_*.csv,
  business_metrics_network_daily_*.csv, quality_metrics_network_daily_*.csv   (opcionales) mismas pivots con
                                     Time Granularity = 1. Daily, últimas 5 semanas → const DAILY (pestaña PIP Tracker)

Uso:
  python3 scripts/lighthouse_to_dashboard.py data/lighthouse/2026-09-14 [--jsx src/Dashboard.jsx] [--dry-run]

Convenciones:
  * Semana Amazon = domingo→sábado. W1/2026 empieza el 28/12/2025. En 2026 coincide con la
    numeración ISO para lun–sáb; el domingo se cuenta en la semana siguiente.
  * NCC  = ior_attribution == "Not call compliant"
  * Late (tabla de conductores) = ior_attribution == "Late Batch Ops Controllable" (class_late + class_late_gt15)
  * pondFP / pondPP = recuento de attribution que contiene "FTPDF FP" / "FTPDF PP" ÷ Orders de la semana
  * PRODUCTIVITY (stops per route) = Orders ÷ Routes de Business Metrics, por estación y semana
  * FLOW_WEEKS (Defect Flow) = defectos a nivel de pedido agregados por semana/defecto/atribución/estación/TID (últimas 26 semanas)
  * Sólo se añaden semanas que aún no existen en el JSX (idempotente).
"""
import csv, json, re, sys, glob, os, datetime as dt, argparse
from pathlib import Path
from collections import defaultdict, OrderedDict

W1_2026 = dt.date(2025, 12, 28)
STATIONS = ["UIT4", "UIT1", "UIT7", "UBA1", "UIL7"]
CITY = {"UIT4": "Roma", "UIT1": "Milano", "UIT7": "Milano", "UBA1": "Bologna", "UIL7": "Milano"}
DEPOT_METRICS = {  # campo JSX -> metric_name QuickSight
    "late": "~ % Late > 15", "fondCtrl": "~ % FOND Ops controllable", "ftfdf": "% FTFDF",
    "pdnr": "% PDNR", "fdnr": "% FDNR", "ftdc": "% FTDC", "ftpdf": "% FTPDF",
    # métricas secundarias (pestaña Scorecard, desde 29/09/2026)
    "rfc": "% Route Fulfillment Compliance", "latePk": "% Late pickup routes", "latePkFW": "% Late pickup routes (First window)",
}
NET_METRICS = {"late": "~ % Late > 15", "fond": "~ % FOND Ops controllable", "pdnr": "% PDNR",
               "ftfdf": "% FTFDF", "ftfdfOC": "~ % FOND Ops controllable",
               "fdnr": "% FDNR", "ftdc": "% FTDC", "ftpdf": "% FTPDF",
               "rfc": "% Route Fulfillment Compliance", "latePk": "% Late pickup routes", "latePkFW": "% Late pickup routes (First window)"}
DAILY_METRICS = {  # campo JSX -> metric_name QuickSight (granularidad diaria)
    "late": "~ % Late > 15", "ftfdf": "% FTFDF", "fond": "~ % FOND Ops controllable", "ftpdf": "% FTPDF", "ftdc": "% FTDC",
    "pdnr": "% PDNR", "fdnr": "% FDNR", "miss": "% Missing Items", "dmg": "% Damage Items", "rfc": "% Route Fulfillment Compliance",
}
DAILY_KEEP_DAYS = 42
DEPOT_FIELDS = ["late", "fondCtrl", "ftfdf", "pdnr", "fdnr", "ftdc", "pondFP", "pondPP", "ftpdf", "rfc", "latePk", "latePkFW"]
NET_FIELDS = ["late", "fond", "pdnr", "ftfdf", "ftfdfOC", "fdnr", "ftdc", "ftpdf", "pondFP", "pondPP", "rfc", "latePk", "latePkFW"]

def week_of(datestr):
    d = dt.datetime.strptime(datestr[:10], "%Y-%m-%d").date()
    n = (d - W1_2026).days // 7 + 1
    year = 2026
    while n > 52:  # W1/2027 empezaría el 27/12/2026 (aprox.) — ajustar si hace falta
        n -= 52; year += 1
    return year, n

def wkey(y, n): return f"{y}-W{n}"
def pct(v): return round(float(v) * 100, 2) if v not in ("", None) else None

def one(pattern, folder):
    f = sorted(glob.glob(os.path.join(folder, pattern)))
    if not f: sys.exit(f"Falta fichero {pattern} en {folder}")
    return f[-1]

def read(f): return list(csv.DictReader(open(f, encoding="utf-8-sig")))

def js_obj_to_json(txt):
    """Convierte literales JS ({name:"x",w:{"2025-W1":1}}) a JSON válido."""
    txt = re.sub(r'([{,]\s*)([A-Za-z_]\w*)\s*:', r'\1"\2":', txt)
    txt = re.sub(r',\s*,', ',', txt)          # elisiones ",," en arrays
    txt = re.sub(r',\s*([\]}])', r'\1', txt)  # comas finales
    return json.loads(txt)

def dump_js(obj):
    """JSON compacto con claves sin comillas cuando son identificadores (estilo del JSX)."""
    s = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return re.sub(r'"([A-Za-z_]\w*)":', r'\1:', s)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder"); ap.add_argument("--jsx", default="src/Dashboard.jsx"); ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--refresh", type=int, default=2, help="nº de semanas más recientes del export que se recalculan siempre (la semana en curso llega parcial); 0 = ninguna")
    ap.add_argument("--refresh-all", action="store_true", help="recalcula todas las semanas presentes en el export")
    a = ap.parse_args()

    # ── 1. Métricas semanales por estación ─────────────────────────────
    depot = defaultdict(dict)   # (stn, wk) -> {field: val}
    for r in read(one("quality_metrics_by_station_W*.csv", a.folder)):
        stn = r["Show 4. By Station Code"]; y, n = week_of(r["Time Granularity (2. Weekly)"])
        for fld, mname in DEPOT_METRICS.items():
            if r["metric_name"] == mname:
                depot[(stn, (y, n))][fld] = pct(r["Metric (CUSTOM)"])
    network = defaultdict(dict)
    for r in read(one("quality_metrics_network_W*.csv", a.folder)):
        y, n = week_of(r["Time Granularity (2. Weekly)"])
        for fld, mname in NET_METRICS.items():
            if r["metric_name"] == mname:
                network[(y, n)][fld] = pct(r["Metric (CUSTOM)"])
    orders = {}
    for r in read(one("business_metrics_by_station_W*.csv", a.folder)):
        orders[(r["Show 4. By Station Code"], week_of(r["Time Granularity"]))] = int(r["Orders"] or 0)

    # ── 2. Defectos a nivel de pedido ──────────────────────────────────
    rows = read(one("order_level_defects_W*.csv", a.folder))
    pond = defaultdict(lambda: {"FP": 0, "PP": 0})
    ncc_stn = defaultdict(lambda: defaultdict(int)); ncc_drv = defaultdict(lambda: {"stations": set(), "w": defaultdict(int)})
    late_stn = defaultdict(lambda: defaultdict(int)); gt15_stn = defaultdict(lambda: defaultdict(int))
    late_drv = defaultdict(lambda: {"s": set(), "l": 0, "g": 0, "w": defaultdict(int), "wg": defaultdict(int)})
    weeks = set()
    for r in rows:
        stn = r["delivery_station_code"]; y, n = week_of(r["delivery_date"]); wk = wkey(y, n); weeks.add((y, n))
        attr = r["ior_attribution"]; tid = r["transporter_id"]
        if "FTPDF FP" in attr: pond[(stn, (y, n))]["FP"] += 1
        if "FTPDF PP" in attr: pond[(stn, (y, n))]["PP"] += 1
        if attr == "Not call compliant":
            ncc_stn[stn][wk] += 1; ncc_drv[tid]["stations"].add(stn); ncc_drv[tid]["w"][wk] += 1
        if attr == "Late Batch Ops Controllable":
            late_stn[stn][wk] += 1; late_drv[tid]["s"].add(stn); late_drv[tid]["w"][wk] += 1
            if r["ior_defect"] == "class_late_gt15": gt15_stn[stn][wk] += 1; late_drv[tid]["g"] += 1; late_drv[tid]["wg"][wk] += 1
            else: late_drv[tid]["l"] += 1
    for (stn, w), o in orders.items():  # 0 cuando hay pedidos pero ningún defecto FTPDF
        if o and (stn, w) in depot:
            c = pond.get((stn, w), {"FP": 0, "PP": 0})
            depot[(stn, w)]["pondFP"] = round(100 * c["FP"] / o, 2); depot[(stn, w)]["pondPP"] = round(100 * c["PP"] / o, 2)
    net_orders = defaultdict(int); net_pond = defaultdict(lambda: {"FP": 0, "PP": 0})
    for (stn, w), o in orders.items():
        net_orders[w] += o; c = pond.get((stn, w), {"FP": 0, "PP": 0}); net_pond[w]["FP"] += c["FP"]; net_pond[w]["PP"] += c["PP"]
    for w, o in net_orders.items():
        if o and w in network:
            network[w]["pondFP"] = round(100 * net_pond[w]["FP"] / o, 2); network[w]["pondPP"] = round(100 * net_pond[w]["PP"] / o, 2)
    # Semanas con filas a nivel de pedido en este export: el export es la instantánea más reciente de esas semanas, así que
    # las tablas por estación, las filas de conductores y FLOW_WEEKS se vuelven a cargar enteras para ellas (antes sólo se
    # recargaban las semanas «refresh» y un conductor cuyos eventos cambiaban de atribución conservaba el recuento antiguo:
    # W37/W38 de 2026 quedaron con 48/25 eventos NCC en conductores frente a 46/24 en la pivot por estación).
    order_keys = {wkey(*w) for w in weeks}
    weeks = sorted(weeks | set(w for _, w in depot))
    print(f"Semanas en los datos: {[wkey(*w) for w in weeks]}")
    data_through = max((r["delivery_date"][:10] for r in rows), default=None)  # última fecha con datos (pestaña Scorecard: semana parcial)
    # Semanas «abiertas»: se borran del JSX y se vuelven a cargar (la semana en curso llega parcial y crece cada día)
    refresh = set(weeks) if a.refresh_all else set(weeks[-a.refresh:]) if a.refresh > 0 else set()
    refresh_keys = {wkey(*w) for w in refresh}
    if refresh: print(f"Semanas que se recalculan: {sorted(refresh_keys, key=lambda k: int(k.split('-W')[1]))}")
    def drop_week_lines(block):
        """Quita las filas {year:Y,week:"WN",…} de las semanas a recalcular (y líneas vacías)."""
        keep = []
        for line in block.split("\n"):
            mm = re.search(r'year:(\d{4}),week:"W(\d+)"', line)
            if mm and (int(mm.group(1)), int(mm.group(2))) in refresh: continue
            if line.strip() == "": continue
            keep.append(line)
        return "\n".join(keep)

    # ── 3. Fusionar en Dashboard.jsx ───────────────────────────────────
    src = open(a.jsx, encoding="utf-8").read()
    orig = src
    def existing_weeks(block):  # devuelve {(year, n)} presentes en un bloque de datos
        return set((int(y), int(n)) for y, n in re.findall(r'year:(\d{4}),week:"W(\d+)"', block))

    # 3a. ALL_DEPOT_DATA
    for stn in STATIONS:
        m = re.search(r'(\n  %s: \[\n)(.*?)(\n  \],)' % stn, src, re.S)
        if not m: print(f"AVISO: no encuentro el bloque {stn} en ALL_DEPOT_DATA"); continue
        blk = drop_week_lines(m.group(2)); have = existing_weeks(blk); new_lines = []
        for w in weeks:
            d = depot.get((stn, w))
            if not d or w in have: continue
            row = OrderedDict([("year", w[0]), ("week", f"W{w[1]}")])
            for fld in DEPOT_FIELDS:
                row[fld] = d.get(fld)
            new_lines.append("    " + dump_js(row) + ",")
        if new_lines or blk != m.group(2):
            src = src.replace(m.group(0), m.group(1) + blk + ("\n" + "\n".join(new_lines) if new_lines else "") + m.group(3))
            print(f"{stn}: +{len(new_lines)} semanas (recalculadas incluidas)")
        else: print(f"{stn}: sin semanas nuevas")

    # 3b. NETWORK
    m = re.search(r'(const NETWORK = \[\n)(.*?)(\n\];)', src, re.S)
    blk = drop_week_lines(m.group(2)); have = existing_weeks(blk); new_lines = []
    for w in weeks:
        d = network.get(w)
        if not d or w in have: continue
        row = OrderedDict([("year", w[0]), ("week", f"W{w[1]}")])
        for fld in NET_FIELDS: row[fld] = d.get(fld)
        new_lines.append("  " + dump_js(row) + ",")
    if new_lines or blk != m.group(2):
        src = src.replace(m.group(0), m.group(1) + blk + ("\n" + "\n".join(new_lines) if new_lines else "") + m.group(3)); print(f"NETWORK: +{len(new_lines)} semanas (recalculadas incluidas)")

    # 3c. Semanas de defectos + tablas por estación (JSON en una línea)
    def merge_json_const(name, newdata, src):
        m = re.search(r'const %s = (\{.*?\});' % name, src)
        cur = json.loads(m.group(1))
        for stn in cur:
            for k in refresh_keys | order_keys: cur[stn][k] = 0
        for stn, wks in newdata.items():
            cur.setdefault(stn, {})
            for wk, v in wks.items(): cur[stn][wk] = v
        for stn in cur:  # rellenar con 0 las semanas nuevas sin defectos
            for w in weeks: cur[stn].setdefault(wkey(*w), 0)
        return src.replace(m.group(0), f"const {name} = {json.dumps(cur, separators=(',', ':'))};")
    for name in ["NCC_WEEKS", "LATE_WEEKS"]:
        m = re.search(r'const %s = (\[.*?\]);' % name, src); cur = json.loads(m.group(1))
        for w in weeks:
            if wkey(*w) not in cur: cur.append(wkey(*w))
        src = src.replace(m.group(0), f"const {name} = {json.dumps(cur, separators=(',', ':'))};")
    src = merge_json_const("NCC_STATION_WEEKLY", ncc_stn, src)
    src = merge_json_const("LATE_STN_WEEKLY", late_stn, src)
    src = merge_json_const("LATE_GT15_STN", gt15_stn, src)

    # 3d. TID -> nombre (para NCC usamos nombre cuando lo conocemos)
    m = re.search(r'const TID_NAME = \{(.*?)\n\};', src, re.S)
    tid_name = dict(re.findall(r'"([A-Z0-9]+)":"([^"]+)"', m.group(1)))
    def drv_name(tid): return tid_name.get(tid, f"ID:{tid[:12]}")

    # 3e. NCC_DRIVERS (fusión por nombre)
    m = re.search(r'const NCC_DRIVERS = \[\n(.*?)\n\];', src, re.S)
    ncc_list = js_obj_to_json("[" + m.group(1) + "]"); ncc_list = [d for d in ncc_list if d]
    for d in ncc_list:
        for k in refresh_keys | order_keys: d["w"].pop(k, None)
        d["total"] = sum(d["w"].values())
    by_name = {d["name"]: d for d in ncc_list}
    new_weeks = [wkey(*w) for w in weeks]
    for tid, info in ncc_drv.items():
        name = drv_name(tid); stns = sorted(info["stations"])
        d = by_name.get(name)
        if not d:
            loc = CITY.get(stns[0], "?") if len(stns) == 1 else ("Roma" if "UIT4" in stns else "Milano")
            d = {"name": name, "loc": loc, "stations": stns, "total": 0, "w": {}}; ncc_list.append(d); by_name[name] = d
        for s in stns:
            if s not in d["stations"]: d["stations"].append(s)
        for wk, v in info["w"].items(): d["w"][wk] = v
        d["total"] = sum(d["w"].values())
    ncc_list = [d for d in ncc_list if d["total"] > 0]
    ncc_list.sort(key=lambda d: -d["total"])
    src = src.replace(m.group(0), "const NCC_DRIVERS = [\n" + ",\n".join("  " + dump_js(d) for d in ncc_list) + "\n];")
    # actualizar NCC_TID_MAP con los nuevos nombres conocidos
    m2 = re.search(r'(const NCC_TID_MAP = \{)(.*?)(\n\};)', src, re.S)
    have_map = set(re.findall(r'"([^"]+)":"[A-Z0-9]+"', m2.group(2))); add = []
    for tid in ncc_drv:
        nm = drv_name(tid)
        if nm not in have_map: add.append(f'"{nm}":"{tid}"'); have_map.add(nm)
    if add: src = src.replace(m2.group(0), m2.group(1) + m2.group(2) + "\n  " + ",".join(add) + "," + m2.group(3))

    # 3f. LATE_DRIVERS (fusión por TID)
    m = re.search(r'const LATE_DRIVERS = \[\n(.*?)\n\];', src, re.S)
    late_list = js_obj_to_json("[" + m.group(1) + "]"); late_list = [d for d in late_list if d]
    export_keys = {wkey(*w) for w in weeks}
    for d in late_list:
        d.setdefault("wg", {})
        # se quitan: semanas recalculadas y semanas del export sin detalle gt15 (wg) — se vuelven a cargar con detalle
        for k in list(d["w"].keys()):
            if k in refresh_keys or k in order_keys or (k in export_keys and k not in d["wg"]):
                t_old = d["w"].pop(k); g_old = d["wg"].pop(k, None)
                if g_old is None: g_old = round(t_old * (d["g"] / d["t"])) if d["t"] else 0  # estimación para semanas antiguas
                d["g"] = max(0, d["g"] - g_old); d["l"] = max(0, d["l"] - (t_old - g_old)); d["t"] = d["l"] + d["g"]
    by_tid = {d["tid"]: d for d in late_list}
    for tid, info in late_drv.items():
        d = by_tid.get(tid)
        if not d: d = {"tid": tid, "s": sorted(info["s"]), "l": 0, "g": 0, "t": 0, "w": {}, "wg": {}}; late_list.append(d); by_tid[tid] = d
        for s_ in info["s"]:
            if s_ not in d["s"]: d["s"].append(s_)
        d.setdefault("wg", {})
        for wk, v in info["w"].items():
            if wk in d["w"]: continue  # ya cargada con detalle y no recalculada
            g = info["wg"].get(wk, 0)
            d["w"][wk] = v; d["wg"][wk] = g; d["g"] += g; d["l"] += v - g
        d["t"] = d["l"] + d["g"]
    for d in late_list:  # cuando todas las semanas tienen detalle, los totales se recalculan exactos
        if d["w"] and all(k in d["wg"] for k in d["w"]):
            d["t"] = sum(d["w"].values()); d["g"] = sum(d["wg"].values()); d["l"] = d["t"] - d["g"]
    late_list = [d for d in late_list if d["t"] > 0]
    late_list.sort(key=lambda d: -d["t"])
    src = src.replace(m.group(0), "const LATE_DRIVERS = [\n" + ",\n".join("  " + dump_js(d) for d in late_list) + "\n];")

    # 3h. PRODUCTIVITY — stops per route (Orders ÷ Routes) por estación y semana
    prod = defaultdict(dict)
    for (stn, w), o in orders.items():
        prod[stn][w] = o
    routes = {}
    for r in read(one("business_metrics_by_station_W*.csv", a.folder)):
        routes[(r["Show 4. By Station Code"], week_of(r["Time Granularity"]))] = int(r["Routes"] or 0)
    if "const PRODUCTIVITY = {" not in src:
        tpl = ("// ─── PRODUCTIVITY — stops per route (Orders ÷ Routes) por estación y semana ─\n"
               "// Fuente: QuickSight Lighthouse › Business Metrics (Show By = Station Code, semanal).\n"
               "// Lo rellena scripts/lighthouse_to_dashboard.py — no editar a mano.\n"
               "const PRODUCTIVITY = {\n" + "".join(f"  {stn}: [\n  ],\n" for stn in STATIONS) + "};\n"
               "// Objetivo stops/route por estación (P75 de las semanas cargadas al crearse; editable a mano)\n"
               "const SPR_TARGET = {};\n\n")
        src = src.replace("function getStatusConfig(d) {", tpl + "function getStatusConfig(d) {", 1)
    m = re.search(r'const PRODUCTIVITY = \{\n(.*?)\n\};', src, re.S)
    body = m.group(1)
    for stn in STATIONS:
        bm = re.search(r'(  %s: \[\n)(.*?)(  \],)' % stn, body, re.S)
        if not bm:
            body = body.rstrip("\n") + f"\n  {stn}: [\n  ],"; bm = re.search(r'(  %s: \[\n)(.*?)(  \],)' % stn, body, re.S)
        blk = drop_week_lines(bm.group(2)); have = existing_weeks(blk); new_lines = []
        for w in sorted(set(k[1] for k in orders if k[0] == stn)):
            if w in have: continue
            o = orders.get((stn, w), 0); rt = routes.get((stn, w), 0)
            if not (o or rt): continue
            new_lines.append(f'    {{year:{w[0]},week:"W{w[1]}",orders:{o},routes:{rt}}},\n')
        if new_lines or blk != bm.group(2):
            body = body.replace(bm.group(0), bm.group(1) + (blk + "\n" if blk.strip() else "") + "".join(new_lines) + bm.group(3))
            print(f"PRODUCTIVITY {stn}: +{len(new_lines)} semanas (recalculadas incluidas)")
    src = src.replace(m.group(0), "const PRODUCTIVITY = {\n" + body + "\n};")
    # objetivo = percentil 75 de stops/route por estación (sólo si aún no está definido)
    mt = re.search(r'const SPR_TARGET = \{(.*?)\};', src, re.S)
    if mt is not None and not mt.group(1).strip():
        tg = {}
        for stn in STATIONS:
            vals = sorted(orders[(s_, w)] / routes[(s_, w)] for (s_, w) in orders if s_ == stn and routes.get((s_, w)))
            if vals:
                k = 0.75 * (len(vals) - 1); lo = int(k); hi = min(lo + 1, len(vals) - 1)
                tg[stn] = round(vals[lo] + (vals[hi] - vals[lo]) * (k - lo), 1)
        src = src.replace(mt.group(0), "const SPR_TARGET = {" + ",".join(f"{k}:{v}" for k, v in tg.items()) + "};")
        print("SPR_TARGET (P75):", tg)

    # 3i. DEFECT FLOW por semana — pedido-nivel agregado por (defecto, atribución, estación, TID)
    FLOW_KEEP_WEEKS = 26
    def parse_js_array(name):
        mm = re.search(r'const %s = (\[.*?\]);' % name, src, re.S)
        return (json.loads(mm.group(1)) if mm else []), mm
    flow_attr, m_attr = parse_js_array("FLOW_ATTR"); flow_tid, m_tid = parse_js_array("FLOW_TID")
    m_weeks = re.search(r'const FLOW_WEEKS = \{\n(.*?)\n\};', src, re.S)
    flow_weeks = {}
    if m_weeks:
        for line in m_weeks.group(1).splitlines():
            line = line.strip().rstrip(",")
            if not line: continue
            k, _, v = line.partition(":"); flow_weeks[json.loads(k)] = json.loads(v)
    for k in refresh_keys | order_keys: flow_weeks.pop(k, None)
    aidx = {a: i for i, a in enumerate(flow_attr)}; tidx = {t: i for i, t in enumerate(flow_tid)}
    def idx(table, index, val):
        if val not in index: index[val] = len(table); table.append(val)
        return index[val]
    agg = defaultdict(lambda: defaultdict(int)); dorders = defaultdict(lambda: defaultdict(set))
    for r in rows:
        y, n = week_of(r["delivery_date"]); wk = wkey(y, n)
        if wk in flow_weeks: continue  # semana ya cargada
        stn = r["delivery_station_code"]; d = r["ior_defect"].replace("class_", "")
        agg[wk][(d, idx(flow_attr, aidx, r["ior_attribution"]), stn, idx(flow_tid, tidx, r["transporter_id"]))] += 1
        dorders[wk][stn].add(r["order_id"])
    added = 0
    for wk, combos in agg.items():
        y, n = int(wk.split("-W")[0]), int(wk.split("-W")[1])
        flow_weeks[wk] = {"o": {stn: orders.get((stn, (y, n)), 0) for stn in STATIONS if (stn, (y, n)) in orders},
                          "d": {stn: len(ids) for stn, ids in dorders[wk].items()},
                          "r": [[d, ai, stn, ti, c] for (d, ai, stn, ti), c in sorted(combos.items(), key=lambda kv: -kv[1])]}
        added += 1
    def wsort(k): y, n = k.split("-W"); return int(y) * 100 + int(n)
    keep = sorted(flow_weeks, key=wsort)[-FLOW_KEEP_WEEKS:]
    flow_weeks = {k: flow_weeks[k] for k in keep}
    body = "\n".join(f'{json.dumps(k)}:{json.dumps(v, separators=(",", ":"), ensure_ascii=False)},' for k in keep for v in [flow_weeks[k]])
    new_block = ("// ─── DEFECT FLOW por semana — generado por scripts/lighthouse_to_dashboard.py ──\n"
                 "// FLOW_WEEKS[semana] = { o: pedidos por estación, d: pedidos con defecto por estación,\n"
                 "//   r: [[defecto, idxFLOW_ATTR, estación, idxFLOW_TID, nº defectos], …] }\n"
                 f"const FLOW_ATTR = {json.dumps(flow_attr, ensure_ascii=False)};\n"
                 f"const FLOW_TID = {json.dumps(flow_tid)};\n"
                 "const FLOW_WEEKS = {\n" + body + "\n};\n")
    if m_weeks:
        start = src.index("const FLOW_ATTR = ") if m_attr else m_weeks.start()
        # sustituye desde el comentario de cabecera (si existe) hasta el cierre de FLOW_WEEKS
        hdr = src.rfind("// ─── DEFECT FLOW por semana", 0, start); start = hdr if hdr != -1 else start
        src = src[:start] + new_block + src[m_weeks.end() + 1:]
    else:
        src = src.replace("function getStatusConfig(d) {", new_block + "\nfunction getStatusConfig(d) {", 1)
    print(f"FLOW_WEEKS: +{added} semanas (total {len(keep)}, {len(flow_attr)} atribuciones, {len(flow_tid)} TIDs)")

    # 3k. VENTANAS DE RUTA — hoja «RFC - Deep Dive» (estación × día × hora de ventana) + «Summary by DA» (conductor × día)
    #     + ventana de cada pedido con retraso (Order Level View). Los dos exports sólo traen los últimos ~8 / ~13 días, así que
    #     se acumulan en data/windows/ (upsert por clave; la fila más reciente gana; carpeta versionada) y las constantes se regeneran enteras.
    WIN_KEEP_DAYS = 84
    store = Path(a.folder).resolve().parent.parent / "windows"; store.mkdir(parents=True, exist_ok=True)  # data/windows/ (versionado: data/lighthouse/ está en .gitignore)
    def upsert_store(pattern, store_file, key_fields):
        cur = {}
        if (store / store_file).exists():
            for r in read(store / store_file): cur[tuple(r[k] for k in key_fields)] = r
        files = sorted(glob.glob(os.path.join(a.folder, pattern)))
        for f in files:
            for r in read(f): cur[tuple(r[k] for k in key_fields)] = r
        if cur:
            rows_ = list(cur.values()); cols = list(rows_[0].keys())
            with open(store / store_file, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rows_)
        return list(cur.values()), len(files)
    rfc_rows, n_rfc = upsert_store("rfc_windows_*.csv", "rfc_windows.csv", ("Station Code", "Route Start Date", "Time Window Start"))
    da_rows, n_da = upsert_store("da_summary_*.csv", "da_summary.csv", ("transporter_id", "delivery_date"))
    if rfc_rows or da_rows:
        ival = lambda v: int(float(v)) if v not in ("", None, "null") else 0
        day_of = lambda v: v[:10]
        # ventana de cada pedido con retraso (Order Level View)
        late_win = defaultdict(lambda: [0, 0, 0])  # (día, estación, hora) -> [late, gt15, pickup delay]
        da_win = defaultdict(lambda: [0, 0])       # (tid, día, hora) -> [late, gt15]
        for r in rows:
            if r["ior_defect"] not in ("class_late", "class_late_gt15"): continue
            ws = r.get("delivery_window_start_datetime", "")
            if len(ws) < 13: continue
            d, h = ws[:10], str(int(ws[11:13]))
            k = late_win[(d, r["delivery_station_code"], h)]; k[0] += 1
            if r["ior_defect"] == "class_late_gt15": k[1] += 1
            if r["ior_attribution"] == "Pickup Delay": k[2] += 1
            kk = da_win[(r["transporter_id"], d, h)]; kk[0] += 1
            if r["ior_defect"] == "class_late_gt15": kk[1] += 1
        all_days = sorted({day_of(r["Route Start Date"]) for r in rfc_rows} | {day_of(r["delivery_date"]) for r in da_rows} | {d for d, _, _ in late_win})
        last_day = all_days[-1] if all_days else data_through
        min_day = (dt.date.fromisoformat(last_day) - dt.timedelta(days=WIN_KEEP_DAYS - 1)).isoformat()
        win_days = defaultdict(lambda: defaultdict(dict))
        for r in rfc_rows:
            d = day_of(r["Route Start Date"])
            if d < min_day: continue
            win_days[d][r["Station Code"]][str(ival(r["Time Window Start"]))] = [ival(r["LMDP Routes"]), ival(r["SUI Accepted"]), ival(r["Executed Routes"]), 0, 0, 0]
        for (d, stn, h), (l, g, pd_) in late_win.items():
            if d < min_day: continue
            cell = win_days[d][stn].setdefault(h, [None, None, None, 0, 0, 0]); cell[3] = l; cell[4] = g; cell[5] = pd_
        hours = sorted({int(h) for d in win_days.values() for stn in d.values() for h in stn})
        da_days = defaultdict(dict)
        for r in da_rows:
            d = day_of(r["delivery_date"])
            if d < min_day: continue
            da_days[r["transporter_id"]][d] = [ival(r["total_orders"]), ival(r["total_blocks"]), ival(r["total_late_15"]), ival(r["total_ftfdf"]), ival(r["total_ftpdf"]), ival(r["total_ftdc"]), ival(r["total_pdnr"]), ival(r["total_fdnr"]), ival(r["total_item_missing"]), ival(r["total_item_qual"]), r["station_code"]]
        da_win_out = defaultdict(lambda: defaultdict(dict))
        for (tid, d, h), v in da_win.items():
            if d >= min_day: da_win_out[tid][d][h] = v
        js = lambda o: json.dumps(o, separators=(",", ":"), ensure_ascii=False)
        # cobertura de cada feed: [primer día, último día] — el dashboard distingue «cero medido» (día dentro del feed de pedidos sin retrasos) de «pendiente» (día posterior)
        rfc_days_all = sorted(d for d in {day_of(r["Route Start Date"]) for r in rfc_rows} if d >= min_day)
        da_days_all = sorted(d for d in {day_of(r["delivery_date"]) for r in da_rows} if d >= min_day)
        order_days = sorted(d for d in {r["delivery_date"][:10] for r in rows} if d >= min_day)
        coverage = {"rfc": [rfc_days_all[0], rfc_days_all[-1]] if rfc_days_all else None, "late": [order_days[0], order_days[-1]] if order_days else None, "da": [da_days_all[0], da_days_all[-1]] if da_days_all else None}
        coverage = {k: v for k, v in coverage.items() if v}
        new_block = ("// ─── VENTANAS DE RUTA — generado por scripts/lighthouse_to_dashboard.py (no editar a mano) ──\n"
                     "// WIN_DAYS[día][estación][hora] = [rutas LMDP, aceptadas SUI, ejecutadas, pedidos con retraso, retraso +15, de ellos «Pickup Delay»]\n"
                     "//   (rutas: hoja RFC - Deep Dive, acumulada desde el 13/12/2026; retrasos: Order Level View por delivery_window_start)\n"
                     "// DA_DAYS[tid][día] = [pedidos, bloques, late+15, ftfdf, ftpdf, ftdc, pdnr, fdnr, missing, damaged, estación] (hoja DA Level View › Summary by DA)\n"
                     "// DA_WIN[tid][día][hora] = [pedidos con retraso, retraso +15] (Order Level View)\n"
                     "// WIN_COVERAGE = fechas [primera, última] cubiertas por cada feed: rfc (RFC Deep Dive), late (Order Level View: un día sin retrasos dentro del rango es un cero medido; después = pendiente), da (Summary by DA)\n"
                     f"const WIN_COVERAGE = {js(coverage)};\n"
                     f"const WIN_HOURS = {js(hours)};\n"
                     f"const WIN_DAYS = {js({d: dict(v) for d, v in sorted(win_days.items())})};\n"
                     f"const DA_DAYS = {js({t: dict(sorted(v.items())) for t, v in sorted(da_days.items())})};\n"
                     f"const DA_WIN = {js({t: {d: dict(v) for d, v in sorted(dd.items())} for t, dd in sorted(da_win_out.items())})};\n")
        m_win = re.search(r"// ─── VENTANAS DE RUTA — generado.*?\nconst DA_WIN = .*?;\n", src, re.S)
        if m_win: src = src[:m_win.start()] + new_block + src[m_win.end():]
        else: src = src.replace("function getStatusConfig(d) {", new_block + "\nfunction getStatusConfig(d) {", 1)
        print(f"VENTANAS: RFC {len(rfc_rows)} filas ({n_rfc} ficheros nuevos), DA {len(da_rows)} filas ({n_da} nuevos); días {min_day} → {last_day}; horas {hours}; "
              f"WIN_DAYS {sum(len(v) for v in win_days.values())} estación-días, DA_DAYS {sum(len(v) for v in da_days.values())} conductor-días, DA_WIN {sum(len(x) for v in da_win_out.values() for x in v.values())} celdas; cobertura {coverage}")

    # 3j. DAILY — métricas diarias por estación y red (pestaña PIP Tracker); opcional
    daily_files = sorted(glob.glob(os.path.join(a.folder, "quality_metrics_daily_*.csv")))
    if daily_files:
        def tcol(rows): return next(c for c in rows[0] if c.startswith("Time Granularity"))
        daily = defaultdict(lambda: defaultdict(dict))  # day -> scope -> {field: val}
        def load_quality(pattern, scope_col, scope_name=None):
            rows_ = read(one(pattern, a.folder)); tc = tcol(rows_)
            for r in rows_:
                scope = scope_name or r[scope_col]
                for fld, mname in DAILY_METRICS.items():
                    if r["metric_name"] == mname:
                        daily[r[tc][:10]][scope][fld] = pct(r["Metric (CUSTOM)"])
        def load_business(pattern, scope_col, scope_name=None):
            rows_ = read(one(pattern, a.folder)); tc = tcol(rows_)
            for r in rows_:
                scope = scope_name or r[scope_col]
                daily[r[tc][:10]][scope]["o"] = int(r["Orders"] or 0); daily[r[tc][:10]][scope]["r"] = int(r["Routes"] or 0)
        load_quality("quality_metrics_daily_*.csv", "Show 4. By Station Code")
        load_business("business_metrics_daily_*.csv", "Show 4. By Station Code")
        if glob.glob(os.path.join(a.folder, "quality_metrics_network_daily_*.csv")):
            load_quality("quality_metrics_network_daily_*.csv", None, "NETWORK")
            load_business("business_metrics_network_daily_*.csv", None, "NETWORK")
        days = sorted(daily)[-DAILY_KEEP_DAYS:]
        out = {d: {sc: dict(sorted(v.items())) for sc, v in sorted(daily[d].items())} for d in days}
        new_block = ("// ─── DAILY — métricas diarias (últimas semanas) por estación y red — generado por scripts/lighthouse_to_dashboard.py ──\n"
                     "// DAILY[\"YYYY-MM-DD\"][estación|NETWORK] = { o: pedidos, r: rutas, late, ftfdf, fond (FOND OC), ftpdf, ftdc, pdnr, fdnr, miss, dmg, rfc (en %) }\n"
                     "const DAILY = {\n" + "\n".join(f'{json.dumps(d)}:{json.dumps(v, separators=(",", ":"))},' for d, v in out.items()) + "\n};\n")
        md = re.search(r'// ─── DAILY — .*?\nconst DAILY = \{\n.*?\n\};\n', src, re.S)
        if md: src = src.replace(md.group(0), new_block)
        else: src = src.replace("function getStatusConfig(d) {", new_block + "\nfunction getStatusConfig(d) {", 1)
        print(f"DAILY: {len(days)} días ({days[0]} → {days[-1]}), ámbitos {sorted(set(sc for d in out.values() for sc in d))}")
    else:
        print("DAILY: sin ficheros *_daily_*.csv — se mantiene el bloque existente (si lo hay)")

    # 3g. cabecera de rango en el comentario de datos
    last = weeks[-1]; src = src.replace("(Order-Level, W47/25–W7/26)", f"(Order-Level, W47/25–W{last[1]}/{str(last[0])[2:]})")

    if data_through and re.search(r'const DATA_THROUGH = "[^"]*";', src):
        src = re.sub(r'const DATA_THROUGH = "[^"]*";', f'const DATA_THROUGH = "{data_through}";', src, count=1); print(f"DATA_THROUGH = {data_through}")

    if a.dry_run: print("--dry-run: no se escribe nada"); return
    if src != orig:
        open(a.jsx, "w", encoding="utf-8").write(src); print(f"Escrito {a.jsx} ({len(src)} bytes)")
    else: print("Sin cambios")

if __name__ == "__main__": main()
