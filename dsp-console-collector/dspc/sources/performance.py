# -*- coding: utf-8 -*-
"""Performance → getData: scorecard semanal, seguridad, tabla DA semanal, métricas suplementarias diarias/semanales.
Límites observados (22/12/2026): Weekly ≤ 6 semanas por llamada, Daily ≤ 7 días (más → HTTP 400)."""
import datetime as dt
import json

from ..artifacts import content_hash
from ..config import chunks, weeks_between, week_key, parse_week_key, week_range
from ..parsing import table_rows, iso_dt, week_key_from_data_date
from ..session import ApiError

WEEKLY_CHUNK = 6
DAILY_CHUNK = 7
GETDATA = "/performance/api/v1/getData"
WEEKLY_SETS = ["dsp_station_weekly_quality", "dsp_station_weekly_safety", "dsp_weekly_psb", "dsp_station_weekly_safety_netradyne"]
DA_SETS = ["da_dsp_station_weekly_performance", "da_dsp_station_weekly_quality"]
# Página Qualità (dsp_quality): conjuntos a grano nativo → dsp.perf_rows. (dataset, timeFrame, parámetros extra, ¿fila por conductor?)
QUALITY_SETS = [
    ("dsp_station_daily_quality", "Daily", {"program": "{program}"}, False),
    ("dsp_daily_rts", "Daily", {}, False),
    ("da_dsp_weekly_rts_deep_dive", "Weekly", {"program": "{program}"}, True),
    ("da_dsp_station_weekly_supplemental_quality", "Weekly", {}, True),
    ("da_dsp_weekly_rts", "Weekly", {}, True),
    ("da_dsp_daily_rts_deep_dive", "Daily", {"program": "{program}"}, True),
    ("da_dsp_station_daily_supplemental_quality", "Daily", {}, True),
    # página «Addetti alla consegna» (delivery_associate): motivos RTS por conductor y día, PSB diario por conductor
    ("da_dsp_daily_rts", "Daily", {}, True),
    ("da_dsp_daily_psb", "Daily", {}, True),
]
COMPANY_STATION = "ALL"   # pseudo-estación de la consola: totales de la empresa (todas las estaciones del DSP)


def _get_set(sess, store, dataset, station, dsp_code, time_frame, frm, to, extra=None, period_kind="range"):
    params = {"dataSetId": dataset, "dsp": dsp_code, "from": frm, "station": station, "timeFrame": time_frame, "to": to}
    if extra:
        params.update(extra)
    try:
        data, body = sess.get_json(GETDATA, params)
    except ApiError as e:
        store.save(f"performance.{dataset}", station, period_kind, f"{frm}..{to}", {"path": GETDATA, "params": params}, (e.body or "").encode(),
                   http_status=e.status, outcome="error", note=str(e)[:200])
        raise
    tables = table_rows(data)
    rows = tables.get(dataset, [])
    store.save(f"performance.{dataset}", station, period_kind, f"{frm}..{to}", {"path": GETDATA, "params": params}, body,
               row_count=len(rows), outcome="ok" if rows else "empty")
    return rows


def fetch_weekly(sess, store, station, dsp_code, k_from, k_to, datasets=WEEKLY_SETS, dsp_id=None, program="AMZL"):
    """Devuelve {dataset: [rows]} para las semanas k_from..k_to (en bloques de 6)."""
    out = {d: [] for d in datasets}
    keys = weeks_between(k_from, k_to)
    for block in chunks(keys, WEEKLY_CHUNK):
        for ds in datasets:
            extra = {"dspId": dsp_id, "program": program} if ds == "da_dsp_station_weekly_performance" and dsp_id else None
            out[ds].extend(_get_set(sess, store, ds, station, dsp_code, "Weekly", block[0], block[-1], extra))
    return out


def fetch_daily(sess, store, station, dsp_code, d_from, d_to, dataset="dsp_daily_supplemental_quality"):
    rows = []
    days = [d_from + dt.timedelta(days=i) for i in range((d_to - d_from).days + 1)]
    for block in chunks(days, DAILY_CHUNK):
        rows.extend(_get_set(sess, store, dataset, station, dsp_code, "Daily", block[0].isoformat(), block[-1].isoformat()))
    return rows


# ── normalización a filas de tablas ──
def _f(v):
    return None if v in (None, "", "null") else float(v)


def _i(v):
    return None if v in (None, "", "null") else int(float(v))


def scorecard_rows(station, quality_rows, safety_rows, artifact_id=None, retrieved_at=None):
    """Une calidad y seguridad por semana → filas de dsp.station_week_scorecard."""
    saf = {week_key_from_data_date(r.get("data_date") or r.get("date")): r for r in safety_rows}
    out = []
    for q in quality_rows:
        wk = week_key_from_data_date(q.get("data_date"))
        s = saf.get(wk, {})
        row = {
            "station": station, "year_week": wk,
            "overall_score": _f(q.get("dsp_metric")), "overall_tier": q.get("dsp_tier"), "final_tier": q.get("dsp_final_tier"),
            "dcr": _f(q.get("dcr_metric")), "dcr_tier": q.get("dcr_tier"),
            "dnr_dpmo": _i(q.get("dnr_dpmo_metric")), "dnr_dpmo_tier": q.get("dnr_dpmo_tier"), "ndnr_dpmo": _i(q.get("ndnr_dpmo")), "ndnr_dpmo_tier": q.get("ndnr_dpmo_tier"),
            "pod": _f(q.get("pod_metric")), "pod_tier": q.get("pod_tier"), "cc": _f(q.get("cc_metric")), "cc_tier": q.get("cc_tier"),
            "cdf_dpmo": _i(q.get("cdf_dpmo")), "cdf_dpmo_tier": q.get("cdf_dpmo_tier"),
            "customer_delivery_feedback": _f(q.get("customer_delivery_feedback_metric")), "customer_delivery_feedback_tier": q.get("customer_delivery_feedback_tier"),
            "dsc_dpmo": _i(q.get("dsc_dpmo")), "dsc_dpmo_tier": q.get("dsc_dpmo_tier"),
            "quality_score": _f(q.get("quality_swc_category_score")), "quality_metric": _f(q.get("quality_swc_category_metric")), "quality_tier": q.get("quality_swc_category_tier"),
            "safety_score": _f(q.get("safety_compl_category_score")), "safety_tier": q.get("safety_compl_category_tier"), "team_tier": q.get("cf_team_category_tier"),
            "dvic_compliance": _f(s.get("dvic_compliance")), "dvic_score": _f(s.get("dvic_score")), "dvic_tier": s.get("dvic_tier"), "vsa_score": _f(s.get("vsa_score")), "safety_status": s.get("status"),
            "delivered": _i(q.get("delivered_count")), "dispatched": _i(q.get("dispatched_count")),
            "source_last_updated": q.get("last_updated_time"), "safety_last_updated": s.get("last_updated_time"),
            "payload": q, "safety_payload": s or None, "availability": "published",
        }
        row["content_hash"] = content_hash({"q": q, "s": s})
        if artifact_id:
            row["artifact_id"] = artifact_id
        if retrieved_at:
            row["retrieved_at"] = retrieved_at
        out.append(row)
    return out


SUPP_FIELDS = {
    "dispatched": "dispatched", "delivered": "delivered", "dnr": "dnr", "dnr_dpmo": "dnr_dpmo",
    "rts_all": "return_to_station_all", "rts_all_pct": "rts_all_percent", "rts_dpmo": "rts_dpmo",
    "rts_bc": "return_to_station_bc", "rts_cu": "return_to_station_cu", "rts_nsl": "return_to_station_nsl", "rts_oodt": "return_to_station_oodt",
    "rts_uta": "return_to_station_uta", "rts_utl": "return_to_station_utl", "rts_other": "rts_other",
    "delivery_attempt": "delivery_attempt", "delivery_attempt_pct": "delivery_attempt_percent", "delivery_success": "delivery_success",
    "delivery_success_dsp": "delivery_success_dsp", "first_day_delivery_success_pct": "first_day_delivery_success_percent",
    "pod_opportunity": "pod_opportunity", "pod_success": "pod_success", "pod_bypass": "pod_bypass", "pod_success_rate": "pod_success_rate",
    "pod_inappropriate_photos": "pod_inappropriate_photos", "pde_photos_taken": "pde_photos_taken",
    "shipment_zone_per_hour": "shipment_zone_per_hour", "completed_routes": "completed_routes", "next_day_routes": "next_day_routes",
    "transferred_out": "transferred_out", "rejected_packages": "rejected_packages", "packages_not_on_van": "packages_not_on_van",
    "address_not_found": "address_not_found", "customer_not_available": "customer_not_available", "payment_not_ready": "payment_not_ready",
    "unbucketed_delivery_misses": "unbucketed_delivery_misses",
}
INT_FIELDS = {"dispatched", "delivered", "dnr", "dnr_dpmo", "rts_all", "rts_dpmo", "rts_bc", "rts_cu", "rts_nsl", "rts_oodt", "rts_uta", "rts_utl", "rts_other",
              "delivery_attempt", "pod_opportunity", "pod_success", "pod_bypass", "pod_inappropriate_photos", "pde_photos_taken", "completed_routes", "next_day_routes",
              "transferred_out", "rejected_packages", "packages_not_on_van", "address_not_found", "customer_not_available", "payment_not_ready", "unbucketed_delivery_misses"}


def supplemental_rows(station, rows, grain, artifact_id=None, retrieved_at=None):
    """Filas de dsp.station_metrics_daily (grain='day') o _weekly (grain='week')."""
    out = []
    for r in rows:
        dd = r.get("data_date")
        row = {"station": station}
        if grain == "day":
            d = dt.date.fromisoformat(dd[:10])
            row["service_date"] = d.isoformat()
            row["year_week"] = week_key(d)
        else:
            row["year_week"] = week_key_from_data_date(dd)
        for col, src in SUPP_FIELDS.items():
            v = r.get(src)
            row[col] = (_i(v) if col in INT_FIELDS else _f(v))
        row["source_last_updated"] = r.get("last_updated_time")
        row["payload"] = r
        row["content_hash"] = content_hash(r)
        if artifact_id:
            row["artifact_id"] = artifact_id
        if retrieved_at:
            row["retrieved_at"] = retrieved_at
        out.append(row)
    return out


def da_rows(station, perf_rows, quality_rows, artifact_id=None, retrieved_at=None):
    """Tabla semanal de conductores: performance y quality traen las mismas columnas; se prefiere performance y se completa con quality."""
    by = {}
    for src in (quality_rows, perf_rows):
        for r in src:
            k = (week_key_from_data_date(r.get("data_date")), r.get("transporter_id"))
            by.setdefault(k, {}).update({kk: vv for kk, vv in r.items() if vv is not None})
    out = []
    for (wk, tid), r in by.items():
        row = {"station": station, "year_week": wk, "transporter_id": tid, "da_name": r.get("da_name"), "provider_id": r.get("provider_id"),
               "delivered": _i(r.get("delivered")), "dispatched": _i(r.get("dispatched")), "dnr": _i(r.get("dnr")), "dnr_dpmo": _i(r.get("dnr_dpmo_metric")),
               "ndnr_dpmo": _i(r.get("ndnr_dpmo")), "dcr": _f(r.get("dcr_metric")), "pod": _f(r.get("pod_metric")), "cc": _f(r.get("cc_metric")),
               "cdf_dpmo": _i(r.get("cdf_dpmo")), "customer_delivery_feedback": _f(r.get("customer_delivery_feedback_metric")), "dsc_dpmo": _i(r.get("dsc_dpmo")),
               "escalations_count": _i(r.get("escalations_count")), "source_last_updated": r.get("last_updated_time"), "payload": r, "content_hash": content_hash(r)}
        if artifact_id:
            row["artifact_id"] = artifact_id
        if retrieved_at:
            row["retrieved_at"] = retrieved_at
        out.append(row)
    return out


PAGE_IDS = ("dsp_dashboard_overview", "station_dsp_metrics", "dsp_delivery_overview", "dsp_quality", "dsp_safety", "delivery_associate", "dsp_supp_reports")


def _cols(t):
    return [{"field": c.get("field") or c.get("dataField") or c.get("key"), "title": c.get("title") or c.get("header")} for c in t.get("columns") or []]


def _tpl_list(pc, key):
    v = pc.get(key) or []
    return list(v.values()) if isinstance(v, dict) else v


def page_manifest(sess, store, page_ids=PAGE_IDS, config_dir=None):
    """Manifiesto de datasets/campos a partir de getPageConfig (declarativo). Con config_dir guarda además la configuración
    completa de cada página en pageconfig_<pid>.json (gitignored) para poder replicar tablas/gráficos sin volver a la consola."""
    out = {}
    for pid in page_ids:
        try:
            data, body = sess.get_json("/performance/api/v1/getPageConfig", {"page": pid})
        except ApiError as e:
            out[pid] = {"error": str(e)}
            continue
        store.save(f"performance.pageConfig.{pid}", None, "snapshot", pid, {"path": "/performance/api/v1/getPageConfig", "params": {"page": pid}}, body)
        if config_dir:
            (config_dir / f"pageconfig_{pid}.json").write_bytes(body if isinstance(body, bytes) else json.dumps(data, ensure_ascii=False).encode("utf-8"))
        pc = (data or {}).get("pageConfiguration") or {}
        out[pid] = {
            "format": "new" if pc.get("sectionGroupTemplates") or pc.get("tabTemplates") else "old",
            "dataSourceIds": [d.get("id") for d in _tpl_list(pc, "dataSources")],
            "sections": [{"id": g.get("id"), "title": g.get("title"), "tabs": g.get("tabIds") or g.get("tabs")} for g in _tpl_list(pc, "sectionGroupTemplates")],
            "charts": [{"id": t.get("id"), "title": t.get("title"), "dataSourceId": (t.get("dataSource") or {}).get("id") or t.get("dataSourceId"),
                        "fields": [m.get("field") or m.get("dataField") or m.get("key") for m in (t.get("metrics") or t.get("series") or t.get("lines") or [])]} for t in _tpl_list(pc, "chartTemplates")],
            "sheets": [{"id": t.get("id"), "title": t.get("title"), "columns": _cols(t)} for t in _tpl_list(pc, "sheetTemplates")],
            "workforceTables": [{"id": t.get("id"), "title": t.get("title"), "columns": _cols(t)} for t in _tpl_list(pc, "workforceTableTemplates")],
            "dashboardMetrics": [{"id": t.get("id"), "title": t.get("title"), "field": t.get("field") or t.get("dataField")} for t in _tpl_list(pc, "dashboardMetricTemplates")],
            "title": (pc.get("pageTemplate") or {}).get("title"),
            "dataSources": [{"id": d.get("id"), "dateConfig": d.get("dateConfig"), "provider": d.get("dataProviderId")} for d in _tpl_list(pc, "dataSources")],
            "tabs": [{"id": t.get("id"), "title": t.get("title"), "timeFrame": t.get("timeFrame"), "dataSourceIds": t.get("dataSourceIds"), "picker": t.get("timePicker")} for t in _tpl_list(pc, "tabTemplates")],
            "tables": [{"id": t.get("id"), "title": t.get("title"), "table": (t.get("dataSource") or {}).get("ddbTable"), "dataSourceId": (t.get("dataSource") or {}).get("id") or t.get("dataSourceId"),
                        "csv": bool(t.get("csvDownloadFormat")), "columns": _cols(t)} for t in _tpl_list(pc, "tableTemplates")],
            "scores": [{"id": s.get("id"), "title": s.get("title"), "value": s.get("scoreValue"), "tier": s.get("tierValue"), "table": (s.get("dataSource") or {}).get("ddbTable")} for s in _tpl_list(pc, "scoreTemplates")],
            "scoreSummaries": [{"id": s.get("id"), "table": (s.get("dataSource") or {}).get("ddbTable"), "categories": [c.get("title") for c in s.get("categories") or []]} for s in _tpl_list(pc, "scoreSummaryTemplates")],
        }
    return out


def fetch_quality_sets(sess, store, station, dsp_code, k_from, k_to, d_from, d_to, program="AMZL", sets=QUALITY_SETS):
    """Descarga los conjuntos de la página Qualità en bloques (6 semanas / 7 días) → {dataset: {"grain": …, "rows": […]}}.
    Un conjunto no disponible (HTTP 4xx) se registra como artefacto con outcome=error y no interrumpe los demás."""
    out = {}
    for ds, tf, extra, per_da in sets:
        ex = {k: (v.format(program=program) if isinstance(v, str) else v) for k, v in extra.items()}
        rows = []
        try:
            if tf == "Weekly":
                for block in chunks(weeks_between(k_from, k_to), WEEKLY_CHUNK):
                    rows.extend(_get_set(sess, store, ds, station, dsp_code, "Weekly", block[0], block[-1], ex or None))
            else:
                days = [d_from + dt.timedelta(days=i) for i in range((d_to - d_from).days + 1)]
                for block in chunks(days, DAILY_CHUNK):
                    rows.extend(_get_set(sess, store, ds, station, dsp_code, "Daily", block[0].isoformat(), block[-1].isoformat(), ex or None))
        except ApiError as e:
            rows = []
        out[ds] = {"grain": "week" if tf == "Weekly" else "day", "per_da": per_da, "rows": rows}
    return out


def perf_rows(station, dataset, grain, rows, per_da=False, artifact_id=None, retrieved_at=None):
    """→ filas de dsp.perf_rows (una por periodo [× conductor | × paquete]).
    Clave de fila en los conjuntos da_*: tracking_id (+ fecha prevista) cuando el conjunto es a nivel de paquete (rts_deep_dive),
    si no el transporter_id / provider_id del conductor."""
    out = []
    for r in rows:
        dd = r.get("data_date") or r.get("date")
        if not dd:
            continue
        if grain == "day":
            d = dt.date.fromisoformat(dd[:10])
            period, yw, sd = d.isoformat(), week_key(d), d.isoformat()
        else:
            period = yw = week_key_from_data_date(dd)
            sd = None
        if per_da and r.get("tracking_id"):
            # clave natural de Amazon: country_program_providerid_trackingid[_planneddeliverydate] → el mismo paquete puede constar
            # para dos conductores el mismo día (dos intentos / dos eventos RTS): verificado en vivo (W49–W50: 1.025 filas, 1.006 paquetes·fecha)
            rk = "|".join([r["tracking_id"], r.get("delivery_planned_date") or "", r.get("transporter_id") or r.get("provider_id") or ""])
        elif per_da:
            rk = r.get("transporter_id") or r.get("provider_id") or ""
        else:
            rk = ""
        row = {"station": station, "dataset": dataset, "grain": grain, "period_key": period, "row_key": rk,
               "year_week": yw, "service_date": sd, "source_last_updated": r.get("last_updated_time"), "payload": r, "content_hash": content_hash(r)}
        if artifact_id:
            row["artifact_id"] = artifact_id
        if retrieved_at:
            row["retrieved_at"] = retrieved_at
        out.append(row)
    return out
