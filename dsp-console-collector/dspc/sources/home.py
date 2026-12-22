# -*- coding: utf-8 -*-
"""Pagina iniziale: resúmenes de trabajo diarios, cortex (operativa del día), planificación semanal, flota."""
import datetime as dt
import json

from ..artifacts import content_hash
from ..config import chunks, week_key
from ..parsing import table_rows

WORK = "/performance/api/v1/getWorkSummaries"
CORTEX = "/performance/api/v2/getCortexData"
WEEKLY = "/scheduling/home/api/v2/weekly-summary"
CAPACITY = "/fleet-management/api/v2/capacity"
VEHICLES = "/fleet-management/api/vehicles"


def fetch_work_summaries(sess, store, station, dsp_id, service_area_id, d_from, d_to, block_days=31):
    """getWorkSummaries acepta un rango; se pide por bloques de ≤ 31 días."""
    rows = []
    days = [d_from + dt.timedelta(days=i) for i in range((d_to - d_from).days + 1)]
    for block in chunks(days, block_days):
        params = {"dspId": dsp_id, "from": block[0].isoformat(), "to": block[-1].isoformat(), "serviceAreaId": service_area_id}
        data, body = sess.get_json(WORK, params)
        t = table_rows(data)
        part = t.get("dsp-station-daily-work-summaries", [])
        store.save("home.work_summaries", station, "range", f"{block[0]}..{block[-1]}", {"path": WORK, "params": params}, body, row_count=len(part), outcome="ok" if part else "empty")
        rows.extend(part)
    return rows


def work_summary_rows(station, rows, artifact_id=None, retrieved_at=None):
    out = []
    for r in rows:
        d = dt.date.fromisoformat(r["data_date"][:10])
        row = {"station": station, "service_date": d.isoformat(), "year_week": week_key(d),
               "completed": r.get("completed"), "scheduled": r.get("scheduled"), "dsp_late_cancel": r.get("dsp_late_cancel"),
               "amzl_late_cancel": r.get("amzl_late_cancel"), "training_day": r.get("training_day"), "delta": r.get("delta"),
               "payload": r, "content_hash": content_hash(r)}
        if artifact_id:
            row["artifact_id"] = artifact_id
        if retrieved_at:
            row["retrieved_at"] = retrieved_at
        out.append(row)
    return out


def fetch_snapshots(sess, store, station, dsp_id, service_area_id, provider_id, today):
    """Instantáneas del día (hora de observación = retrieved_at): cortex, planificación semanal, capacidad y vehículos de flota."""
    snaps = []
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    for key, path, params in (
        ("home.cortex", CORTEX, {"dspId": dsp_id, "serviceAreaId": service_area_id, "to": today.isoformat()}),
        ("home.weekly_summary", WEEKLY, {"serviceAreaId": service_area_id, "date": today.isoformat(), "providerId": provider_id}),
        ("fleet.capacity", CAPACITY, {}),
        ("fleet.vehicles", VEHICLES, {"vehicleStatuses": "ACTIVE,MAINTENANCE,PENDING"}),
    ):
        try:
            data, body = sess.get_json(path, params or None)
        except Exception as e:  # noqa: BLE001
            store.save(key, station, "snapshot", today.isoformat(), {"path": path, "params": params}, str(e).encode(), outcome="error", note=str(e)[:200])
            continue
        if key == "home.cortex":
            data = table_rows(data).get("dsp-station-cortex", [])
        store.save(key, station if key.startswith("home.") else None, "snapshot", today.isoformat(), {"path": path, "params": params}, body)
        snaps.append({"station": station, "observed_at": now, "snapshot_date": today.isoformat(), "source_key": key, "payload": data, "content_hash": content_hash(data)})
    return snaps
