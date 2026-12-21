#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Informe por conductor (DA) para adjuntar a procedimientos internos:
retrasos, pedidos no entregados (FTDC) y NCC de uno o varios transportistas
frente a la media de sus compañeros de la misma estación, por periodo.

Fuentes (todas Amazon Lighthouse, ya descargadas por el pipeline):
  • Order Level View  → data/lighthouse/<fecha>/order_level_defects_*.csv  (pedidos con defecto, ~12 semanas)
  • DA Level View     → data/windows/da_summary.csv                         (pedidos entregados por DA y día, desde 06/12/2026)
  • FLOW_WEEKS        → src/Dashboard.jsx                                   (defectos por DA y semana, W27→)

Uso:
  python scripts/driver_report.py --station UIT4 --tids A24QXY3T6QD6HI,AVG0Z3EKUPTYE \
      --orders data/lighthouse/2026-12-20/order_level_defects_W27-W52.csv --out /tmp/report.json

No escribe nombres en el repositorio: el JSON de salida sí los lleva (va a data/reports/, ignorado por git).
"""
import argparse, csv, json, re, sys, collections, datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "regression"))
from oracle import Data  # parser de las constantes del dashboard

LATE = ("class_late", "class_late_gt15")
# Causas FTFDF que Amazon atribuye al conductor (excluida NCC, que se informa aparte)
FTFDF_DRIVER = ("Driver out of time", "Not geocompliant")
# Causas FTFDF imputables al cliente / entorno (justificadas)
FTFDF_CUSTOMER = ("Customer unavailable", "Access issue/no safe location", "Road closures", "Customer called CS", "Unsafe due to dog")


def amazon_week(d):
    """Semana Amazon (dom→sáb). W1/2026 empieza el 28/12/2025."""
    w1 = dt.date(2025, 12, 28)
    n = (d - w1).days // 7 + 1
    return f"2026-W{n}"


def week_range(w):
    n = int(w.split("W")[1]); start = dt.date(2025, 12, 28) + dt.timedelta(days=7 * (n - 1))
    return start, start + dt.timedelta(days=6)


def stats_orders(rows):
    c = collections.Counter()
    for r in rows:
        d, a = r["ior_defect"], r["ior_attribution"]
        if d in LATE:
            c["late"] += 1
            if d == "class_late_gt15":
                c["late15"] += 1
                if a == "Pickup Delay": c["late15_pickup"] += 1
        elif d == "class_ftdc":
            c["ftdc"] += 1; c["ftdc:" + a] += 1
        elif d == "class_ftfdf":
            c["ftfdf"] += 1
            if a == "Not call compliant": c["ncc"] += 1
            elif a in FTFDF_DRIVER: c["ftfdf_driver"] += 1
            elif a in FTFDF_CUSTOMER: c["ftfdf_customer"] += 1
            else: c["ftfdf_other"] += 1
        elif d == "class_pdnr": c["pdnr"] += 1
        elif d == "class_fdnr": c["fdnr"] += 1
        elif d == "class_item_missing": c["item_miss"] += 1
        elif d == "class_item_qual": c["item_qual"] += 1
        c["defects"] += 1
    # días distintos con cada tipo de defecto (un retraso de salida afecta a toda la ruta: los días son más robustos que los pedidos)
    for key, cond in (("late_days", lambda r: r["ior_defect"] in LATE), ("late15_days", lambda r: r["ior_defect"] == "class_late_gt15"),
                      ("ftdc_days", lambda r: r["ior_defect"] == "class_ftdc"), ("ncc_days", lambda r: r["ior_attribution"] == "Not call compliant"),
                      ("defect_days", lambda r: True)):
        c[key] = len({r["_d"] for r in rows if cond(r)})
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--station", default="UIT4")
    ap.add_argument("--tids", required=True, help="transporter_id separados por coma")
    ap.add_argument("--orders", required=True, help="CSV Order Level View (pedidos con defecto)")
    ap.add_argument("--da", default=str(ROOT / "data/windows/da_summary.csv"))
    ap.add_argument("--dashboard", default=str(ROOT / "src/Dashboard.jsx"))
    ap.add_argument("--periods", default="W51:2026-12-13:2026-12-19;December to date:2026-12-01:2026-12-31;November:2026-11-01:2026-11-30")
    ap.add_argument("--flow-weeks", default="27-51", help="rango de semanas Amazon del histórico FLOW_WEEKS")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    D = Data(a.dashboard)
    tids = [t.strip() for t in a.tids.split(",") if t.strip()]
    names = {t: D.TID_NAME.get(t, t) for t in tids}

    orders = [r for r in csv.DictReader(open(a.orders, encoding="utf-8-sig")) if r["delivery_station_code"] == a.station]
    for r in orders: r["_d"] = dt.date.fromisoformat(r["delivery_date"][:10])
    data_min, data_max = min(r["_d"] for r in orders), max(r["_d"] for r in orders)

    da = [r for r in csv.DictReader(open(a.da, encoding="utf-8-sig")) if r["station_code"] == a.station]
    for r in da: r["_d"] = dt.date.fromisoformat(r["delivery_date"][:10])
    da_min, da_max = (min(r["_d"] for r in da), max(r["_d"] for r in da)) if da else (None, None)

    # Comprobación de coherencia: Late+15 por DA (Order Level) = total_late_15 (DA Level) en el rango común
    chk = {}
    if da:
        lo, hi = max(data_min, da_min), min(data_max, da_max)
        o15 = sum(1 for r in orders if lo <= r["_d"] <= hi and r["ior_defect"] == "class_late_gt15")
        d15 = sum(int(r["total_late_15"]) for r in da if lo <= r["_d"] <= hi)
        chk = {"from": lo.isoformat(), "to": hi.isoformat(), "order_level_late15": o15, "da_level_late15": d15}

    out = {"station": a.station, "generated": dt.date.today().isoformat(), "names": names,
           "order_level_range": [data_min.isoformat(), data_max.isoformat()],
           "da_level_range": [da_min.isoformat() if da_min else None, da_max.isoformat() if da_max else None],
           "consistency_check": chk, "periods": [], "flow": {}}

    for spec in a.periods.split(";"):
        label, d0, d1 = spec.split(":"); d0, d1 = dt.date.fromisoformat(d0), dt.date.fromisoformat(d1)
        d1_eff = min(d1, data_max)
        sel = [r for r in orders if d0 <= r["_d"] <= d1_eff]
        by_tid = collections.defaultdict(list)
        for r in sel: by_tid[r["transporter_id"]].append(r)
        # Denominador (pedidos entregados) sólo donde existe DA Level View
        da_sel = [r for r in da if d0 <= r["_d"] <= d1_eff] if da else []
        da_by = collections.defaultdict(collections.Counter)
        for r in da_sel:
            c = da_by[r["transporter_id"]]
            c["orders"] += int(r["total_orders"]); c["blocks"] += int(r["total_blocks"]); c["days"] += 1
            c["late15_da"] += int(r["total_late_15"]); c["ftdc_da"] += int(r["total_ftdc"]); c["ftfdf_da"] += int(r["total_ftfdf"])
        da_lo = max(d0, da_min) if da_sel else None; da_hi = min(d1_eff, da_max) if da_sel else None
        active = set(t for t, c in da_by.items() if c["orders"] > 0) if da_sel else set(by_tid)
        peers = [t for t in active if t not in tids]
        P = {"label": label, "from": d0.isoformat(), "to": d1_eff.isoformat(), "requested_to": d1.isoformat(),
             "denominator_from": da_lo.isoformat() if da_lo else None, "denominator_to": da_hi.isoformat() if da_hi else None,
             "n_peers": len(peers), "peer_basis": "DA Level View (DAs with ≥1 delivered order)" if da_sel else "Order Level View (DAs with ≥1 defective order)",
             "drivers": {}, "peers": {}}
        def pack(tt):
            # estadísticas por DA y suma (los «días con…» se suman por DA, no se unen)
            c = collections.Counter(); dsum = collections.Counter()
            for t in tt:
                ct = stats_orders(by_tid.get(t, []))
                if da_sel:
                    # numerador de % sobre los mismos días que el denominador
                    c2 = stats_orders([r for r in by_tid.get(t, []) if da_lo <= r["_d"] <= da_hi])
                    ct["late_in_denom"] = c2["late"]; ct["late15_in_denom"] = c2["late15"]; ct["ftdc_in_denom"] = c2["ftdc"]; ct["ncc_in_denom"] = c2["ncc"]
                    ct["late15_days_in_denom"] = c2["late15_days"]
                c.update(ct); dsum.update(da_by.get(t, {}))
            return c, dsum
        for t in tids:
            c, dsum = pack([t]); P["drivers"][t] = {"counts": dict(c), "da": dict(dsum)}
        c, dsum = pack(peers); n = max(len(peers), 1)
        P["peers"] = {"counts_total": dict(c), "da_total": dict(dsum), "n": len(peers),
                      "avg": {k: round(v / n, 2) for k, v in c.items()}, "avg_da": {k: round(v / n, 1) for k, v in dsum.items()}}
        out["periods"].append(P)

    # Histórico semanal (FLOW_WEEKS): defectos por DA y semana
    w0, w1 = [int(x) for x in a.flow_weeks.split("-")]
    ncc_i = D.FLOW_ATTR.index("Not call compliant"); drv_i = [D.FLOW_ATTR.index(x) for x in FTFDF_DRIVER if x in D.FLOW_ATTR]
    idx = {t: (D.FLOW_TID.index(t) if t in D.FLOW_TID else None) for t in tids}
    weeks = []
    for n in range(w0, w1 + 1):
        w = f"2026-W{n}"
        if w not in D.FLOW: continue
        per = collections.defaultdict(collections.Counter)
        for cls, ai, st, ti, k in D.FLOW[w]["r"]:
            if st != a.station: continue
            c = per[ti]
            if cls in ("late", "late_gt15"): c["late"] += k
            if cls == "late_gt15": c["late15"] += k
            if cls == "ftdc": c["ftdc"] += k
            if cls == "ftfdf":
                c["ftfdf"] += k
                if ai == ncc_i: c["ncc"] += k
                elif ai in drv_i: c["ftfdf_driver"] += k
            if cls in ("pdnr", "fdnr"): c["dnr"] += k
            c["defects"] += k
        peers = [t for t in per if t not in idx.values()]
        pc = collections.Counter()
        for t in peers: pc.update(per[t])
        s, e = week_range(w)
        weeks.append({"week": w, "from": s.isoformat(), "to": e.isoformat(), "n_das": len(per), "n_peers": len(peers),
                      "drivers": {t: dict(per.get(idx[t], {})) if idx[t] is not None else {} for t in tids},
                      "peers_total": dict(pc)})
    out["flow"] = {"weeks": weeks, "from": weeks[0]["from"] if weeks else None, "to": weeks[-1]["to"] if weeks else None}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    json.dump(out, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("OK →", a.out, "| periods:", [p["label"] for p in out["periods"]], "| flow weeks:", len(weeks), "| check:", chk)


if __name__ == "__main__":
    main()
