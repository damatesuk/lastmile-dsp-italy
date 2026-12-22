#!/usr/bin/env python3
"""Genera src/hoursData.js (pestaña Horas) a partir de data/hours/*.csv.

Fuentes:
  data/hours/deputy_daily.csv     — agregados diarios de Deputy por estación (horas de fichaje, turnos, bajas, ausencias)
  data/hours/dit8_sold_daily.csv  — bloques facturables de DIT8 (dsp.worksheet_routes: SUBMITTED y no suprimidos)
Las horas vendidas de UIT1/UIT4/UIL7 no se guardan aquí: la pestaña las calcula con DAILY (rutas × horas de bloque).
"""
import csv, json, os, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "hours")
OUT = os.path.join(ROOT, "src", "hoursData.js")
COLS = ["rostered_driver_h", "worked_driver_h", "driver_shifts", "drivers", "mgmt_rostered_h", "mgmt_worked_h", "sick_h",
        "injury_h", "other_paid_leave_h", "unpaid_leave_h", "driver_paid_leave_h", "no_show_n", "no_show_h"]
KEYS = ["r", "w", "s", "dc", "mr", "mw", "sk", "ij", "pl", "ul", "ld", "nn", "nh"]  # claves cortas en el bundle


def num(v):
    f = float(v)
    return int(f) if f == int(f) else round(f, 1)


def main():
    days = {}
    for row in csv.DictReader(open(os.path.join(SRC, "deputy_daily.csv"), encoding="utf-8")):
        days.setdefault(row["date"], {})[row["station"]] = [num(row[c]) for c in COLS]
    sold = {}
    for row in csv.DictReader(open(os.path.join(SRC, "dit8_sold_daily.csv"), encoding="utf-8")):
        sold[row["date"]] = [int(row["billable_routes"]), num(row["billable_hours"])]
    dates = sorted(days)
    data = {"generated": datetime.date.today().isoformat(), "from": dates[0], "to": dates[-1], "keys": KEYS,
            "days": {d: days[d] for d in dates}, "dit8Sold": dict(sorted(sold.items())),
            "dit8SoldFrom": min(sold), "dit8SoldTo": max(sold)}
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("// Generado por scripts/hours_build.py — no editar a mano.\n")
        f.write("// HOURS.days[día][estación] = valores en el orden de HOURS.keys; dit8Sold[día] = [bloques facturables, horas]\n")
        f.write("export const HOURS = " + json.dumps(data, separators=(",", ":")) + ";\n")
    print(f"hoursData.js: {len(dates)} días ({dates[0]} → {dates[-1]}), DIT8 vendidas {min(sold)} → {max(sold)}")


if __name__ == "__main__":
    main()
