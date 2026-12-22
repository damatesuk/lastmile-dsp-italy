# -*- coding: utf-8 -*-
"""Strumento di riepilogo del lavoro (Harmony): estado de hojas por día, hojas de trabajo (rutas) por día, ZIP semanal."""
import datetime as dt
import json

from ..artifacts import content_hash
from ..config import week_key
from ..parsing import read_weekly_zip, iso_duration_minutes

SUMMARIES = "/harmony/api/v2/work-summaries"
WORKSHEETS = "/harmony/api/v2/worksheets"
WEEKLY_ZIP = "/harmony/api/v2/worksheets/dspWeeklyReport.zip"


def fetch_status_week(sess, store, station, service_area_id, sunday):
    params = {"serviceAreaId": service_area_id, "sunday": sunday.isoformat()}
    data, body = sess.get_json(SUMMARIES, params)
    store.save("harmony.work_summaries", station, "week", week_key(sunday), {"path": SUMMARIES, "params": params}, body, row_count=len(data or {}), outcome="ok" if data else "empty")
    rows = []
    for day, by_prov in (data or {}).items():
        d = dt.date.fromisoformat(day)
        for prov, c in (by_prov or {}).items():
            rows.append({"station": station, "service_date": d.isoformat(), "year_week": week_key(d), "provider_id": prov,
                         "unverified": c.get("unverified"), "completed": c.get("completed"), "submitted": c.get("submitted"),
                         "disputed": c.get("disputed"), "dispute_resolved": c.get("disputeResolved"), "payload": c, "content_hash": content_hash(c)})
    return rows


def fetch_worksheets_day(sess, store, station, service_area_id, provider_id, day):
    params = {"localDate": day.isoformat(), "providerId": provider_id, "serviceAreaId": service_area_id}
    data, body = sess.get_json(WORKSHEETS, params)
    items = data if isinstance(data, list) else []
    store.save("harmony.worksheets", station, "day", day.isoformat(), {"path": WORKSHEETS, "params": params}, body, row_count=len(items), outcome="ok" if items else "empty")
    return items


def worksheet_item_rows(station, items, artifact_id=None, retrieved_at=None):
    """Elementos de la hoja de trabajo que NO son órdenes de trabajo (observado 22/12/2026): DSP_SCHEDULING_AGREEMENT (acuerdo de
    bloque por tipo de servicio) y SHIPMENT_BY_SERVICE (envíos entregados / elegibles para pago por tipo de servicio y programa)."""
    out = []
    for w in items:
        if "workOrderId" in w:
            continue
        d = dt.date.fromisoformat(w["localDate"])
        pk = (w.get("packageDetails") or [{}])[0] if isinstance(w.get("packageDetails"), list) else {}
        row = {"station": station, "service_date": d.isoformat(), "year_week": week_key(d), "worksheet_id": w.get("worksheetId") or "",
               "item_type": w.get("type") or "UNKNOWN", "service_type_id": w.get("serviceTypeId") or "", "provider_id": w.get("dspProviderId") or w.get("providerId"),
               "service_type_name": w.get("serviceTypeName"), "program_type": w.get("programType"), "status": w.get("status"), "suppressed": w.get("suppressed"),
               "version": int(w["version"]) if str(w.get("version") or "").isdigit() else None,
               "planned_duration": w.get("plannedDuration"), "planned_minutes": iso_duration_minutes(w.get("plannedDuration")),
               "delivered_shipments": w.get("deliveredShipments"), "delivered_shipments_swa": w.get("deliveredShipmentsSWA"),
               "payment_eligible_delivered": w.get("paymentEligibleDeliveredPackages"), "payment_eligible_pickup": w.get("paymentEligiblePickupPackages"),
               "program_eligible_for_payment": w.get("isProgramTypeEligibleForPayment"), "package_total": pk.get("totalCount"),
               "source_last_updated": w.get("lastUpdatedTime"), "payload": w, "content_hash": content_hash(w)}
        if artifact_id:
            row["artifact_id"] = artifact_id
        if retrieved_at:
            row["retrieved_at"] = retrieved_at
        out.append(row)
    return out


def worksheet_rows(station, items, artifact_id=None, retrieved_at=None):
    """→ (routes, executions) a partir de los elementos WORK_ORDER; el resto va a worksheet_item_rows()."""
    routes, execs = [], []
    for w in items:
        if "workOrderId" not in w:
            continue
        d = dt.date.fromisoformat(w["localDate"])
        pm = iso_duration_minutes(w.get("plannedDuration"))
        dist = w.get("distancePlanned") or {}
        reimb = w.get("reimbursableDistance") or {}
        r = {"work_order_id": w["workOrderId"], "station": station, "service_date": d.isoformat(), "year_week": week_key(d),
             "worksheet_id": w.get("worksheetId"), "version": w.get("version"), "route_code": w.get("routeCode"),
             "service_type_id": w.get("serviceTypeId"), "service_type_name": w.get("serviceTypeName"),
             "shipments_planned": w.get("shipmentsPlanned"), "planned_duration": w.get("plannedDuration"), "planned_minutes": pm,
             "distance_planned_km": dist.get("amount") if (dist.get("unit") or "KILOMETERS").upper().startswith("KILO") else None,
             "reimbursable_km": reimb.get("amount") if (reimb.get("unit") or "KILOMETERS").upper().startswith("KILO") else None,
             "status": w.get("status"), "suppressed": w.get("suppressed"), "worksheet_issue": json.dumps(w.get("worksheetIssue")) if w.get("worksheetIssue") not in (None, "") else None,
             "created_by": w.get("createdBy"), "source_last_updated": w.get("lastUpdatedTime"), "payload": w, "content_hash": content_hash(w)}
        if artifact_id:
            r["artifact_id"] = artifact_id
        if retrieved_at:
            r["retrieved_at"] = retrieved_at
        routes.append(r)
        for pid, e in (w.get("providerExecutionDetails") or {}).items():
            pk = (e.get("packageDetails") or [{}])[0]
            execs.append({"work_order_id": w["workOrderId"], "executing_provider_id": pid, "parent_provider_id": e.get("parentProviderId"),
                          "check_in": e.get("checkInTime"), "check_out": e.get("checkOutTime"),
                          "shipments_delivered": e.get("shipmentsDelivered"), "shipments_delivered_from_sheet": e.get("shipmentsDeliveredFromSheet"),
                          "shipments_returned": e.get("shipmentsReturned"), "shipments_swa": e.get("shipmentsSWA"),
                          "payment_eligible_delivered": pk.get("paymentEligibleDeliveredPackages"), "payment_eligible_pickup": pk.get("paymentEligiblePickupPackages"),
                          "payment_eligible_total": pk.get("paymentEligibleTotalPackages"), "package_total": pk.get("totalCount"), "payload": e})
    return routes, execs


def fetch_weekly_zip(sess, store, station, service_area_id, provider_id, local_date):
    """Descarga el ZIP semanal (semana de local_date) y devuelve sus miembros parseados."""
    params = {"localDate": local_date.isoformat(), "providerId": provider_id, "serviceAreaId": service_area_id, "demoInProd": "false", "demoInProdOverride": "", "end": "1"}
    status, body, headers = sess.get(WEEKLY_ZIP, params, expect="zip")
    ctype = headers.get("content-type", "")
    ok = body[:2] == b"PK"
    members = read_weekly_zip(body) if ok else []
    sunday = local_date - dt.timedelta(days=(local_date.weekday() + 1) % 7)
    rec = store.save("harmony.weekly_zip", station, "week", week_key(sunday), {"path": WEEKLY_ZIP, "params": params}, body, ext="zip",
                     content_type=ctype, row_count=sum(len(m["rows"]) for m in members), outcome="ok" if ok and members else ("error" if not ok else "empty"),
                     note=None if ok else f"no es un ZIP ({ctype}, {len(body)} bytes)")
    return members, rec


def weekly_file_rows(station, members, artifact_id=None, retrieved_at=None):
    out = []
    for m in members:
        sunday = m["sunday"]
        if not sunday:
            continue
        d0 = dt.date.fromisoformat(sunday)
        for i, row in enumerate(m["rows"], 1):
            sd = row.get("Data") or row.get("Date")
            rec = {"station": station, "week_sunday": sunday, "year_week": week_key(d0), "member": m["key"], "line_no": i,
                   "service_date": sd if sd and len(sd) == 10 else None, "row": row, "row_hash": content_hash(row)}
            if artifact_id:
                rec["artifact_id"] = artifact_id
            if retrieved_at:
                rec["retrieved_at"] = retrieved_at
            out.append(rec)
    return out
