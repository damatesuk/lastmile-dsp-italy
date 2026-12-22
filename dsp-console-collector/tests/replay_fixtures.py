# -*- coding: utf-8 -*-
"""Reproduce una ejecución del colector a partir de los fixtures (sin red) y la carga en un Supabase/PostgREST real.
Uso: SUPABASE_URL=http://127.0.0.1:3001 SUPABASE_SERVICE_KEY=<jwt> python3 tests/replay_fixtures.py [--twice]
Sirve como prueba de extremo a extremo del esquema, del cargador y de las vistas."""
import datetime as dt
import json
import os
import sys
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
F = ROOT / "tests" / "fixtures"
from dspc import config, parsing, cli  # noqa: E402
from dspc.artifacts import ArtifactStore  # noqa: E402
from dspc.sources import performance, invoices, harmony, home  # noqa: E402


def load(name):
    return json.loads((F / name).read_text(encoding="utf-8"))


def build_run(run_root: Path):
    run_id = "replay-" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S")
    run_dir = run_root / "runs" / run_id
    (run_dir / "rows").mkdir(parents=True, exist_ok=True)
    store = ArtifactStore(run_root / "raw", run_id)
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    # artefactos crudos (como los guardaría collect())
    q_body = (F / "getData_quality_W50-W51.json").read_bytes()
    s_body = (F / "getData_safety_W50-W51.json").read_bytes()
    d_body = (F / "getData_daily_1220-1221.json").read_bytes()
    store.save("performance.dsp_station_weekly_quality", "DIT8", "range", "2026-W50..2026-W51", {"path": performance.GETDATA}, q_body, row_count=1)
    store.save("performance.dsp_station_weekly_safety", "DIT8", "range", "2026-W50..2026-W51", {"path": performance.GETDATA}, s_body, row_count=1)
    store.save("performance.dsp_daily_supplemental_quality", "DIT8", "range", "2026-12-20..2026-12-21", {"path": performance.GETDATA}, d_body, row_count=2)
    ws_body = (F / "worksheets_2026-12-21.json").read_bytes()
    store.save("harmony.worksheets", "DIT8", "day", "2026-12-21", {"path": harmony.WORKSHEETS}, ws_body, row_count=2)
    zip_body = (F / "dspWeeklyReport_2026-12-20.zip").read_bytes()
    store.save("harmony.weekly_zip", "DIT8", "week", "2026-W52", {"path": harmony.WEEKLY_ZIP}, zip_body, ext="zip")
    w49_batch = (F / "batch_details_w49.json").read_bytes()
    store.save("invoices.getBatchDetails", "DIT8", "batch", load("invoices_table_completato.json")["rows"][0]["batchId"], {"path": "getBatchDetails"}, w49_batch)
    wsum = (F / "work_summaries_week.json").read_bytes()
    store.save("home.work_summaries", "DIT8", "range", "2026-12-20..2026-12-21", {"path": "getWorkSummaries"}, (F / "getWorkSummaries.json").read_bytes())
    store.save("harmony.work_summaries", "DIT8", "week", "2026-W52", {"path": harmony.SUMMARIES}, wsum)

    # filas normalizadas
    q = parsing.table_rows(load("getData_quality_W50-W51.json"))["dsp_station_weekly_quality"]
    s = parsing.table_rows(load("getData_safety_W50-W51.json"))["dsp_station_weekly_safety"]
    sc = performance.scorecard_rows("DIT8", q, s, retrieved_at=now)
    have = {r["year_week"] for r in sc}
    for wk in config.weeks_between("2026-W50", "2026-W51"):
        if wk not in have:
            sc.append({"station": "DIT8", "year_week": wk, "availability": "missing", "payload": {}, "content_hash": hashlib.sha256(wk.encode()).hexdigest(), "retrieved_at": now})
    cli._write_rows(run_dir, "station_week_scorecard", sc)
    daily = performance.supplemental_rows("DIT8", parsing.table_rows(load("getData_daily_1220-1221.json"))["dsp_daily_supplemental_quality"], "day", retrieved_at=now)
    cli._write_rows(run_dir, "station_metrics_daily", daily)
    # semana W52 a partir de los días (la supplemental semanal no está en fixtures): no se inventa → se omite station_metrics_weekly
    # totales de la empresa (station=ALL de la consola → estación «ALL»), sintéticos: W50 y W51
    cli._write_rows(run_dir, "station_metrics_weekly", performance.supplemental_rows("ALL", [
        {"data_date": "2026-50", "dispatched": 20000, "delivered": 18500, "dnr": 40, "dnr_dpmo": 2000, "return_to_station_all": 900, "rts_all_percent": 0.045, "completed_routes": 700, "pod_success_rate": 0.98, "delivery_success": 0.925, "last_updated_time": now},
        {"data_date": "2026-51", "dispatched": 21000, "delivered": 19600, "dnr": 38, "dnr_dpmo": 1810, "return_to_station_all": 850, "rts_all_percent": 0.04, "completed_routes": 720, "pod_success_rate": 0.981, "delivery_success": 0.933, "last_updated_time": now}], "week", retrieved_at=now))
    routes, execs = harmony.worksheet_rows("DIT8", load("worksheets_2026-12-21.json"), retrieved_at=now)
    # rutas sintéticas del 03/12/2026 con las cantidades de la factura W49 (21×Sameday 4h, 9×Sameday 3h30, 9×Multi-Use 3h, 2.008 km) para probar la conciliación
    synth = []
    spec = [("Sameday Parcel", "PT4H", 240, 21), ("Sameday Parcel", "PT3H30M", 210, 9), ("Multi-Use", "PT3H", 180, 9)]
    n = 0
    for st_name, dur, mins, cnt in spec:
        for i in range(cnt):
            n += 1
            km = 70 if n == 1 else 51
            synth.append({"work_order_id": f"2026-12-03-synthetic-{n}", "station": "DIT8", "service_date": "2026-12-03", "year_week": "2026-W49", "worksheet_id": "ws-synth", "version": 1,
                          "route_code": f"S{n}", "service_type_id": "st", "service_type_name": st_name, "shipments_planned": 50, "planned_duration": dur, "planned_minutes": mins,
                          "distance_planned_km": km, "reimbursable_km": km, "status": "SUBMITTED", "suppressed": False, "payload": {"synthetic": True}, "content_hash": f"synth-{n}", "retrieved_at": now})
    synth.append({"work_order_id": "2026-12-03-synthetic-sup", "station": "DIT8", "service_date": "2026-12-03", "year_week": "2026-W49", "worksheet_id": "ws-synth", "version": 1, "route_code": "SX", "service_type_id": "st",
                  "service_type_name": "Multi-Use", "shipments_planned": 10, "planned_duration": "PT3H", "planned_minutes": 180, "distance_planned_km": 40, "reimbursable_km": 40, "status": "SUBMITTED", "suppressed": True, "payload": {"synthetic": True}, "content_hash": "synth-sup", "retrieved_at": now})
    cli._write_rows(run_dir, "worksheet_routes", routes + synth)
    # conductores sintéticos W50 (la tabla real está restringida a ops/admin; aquí sólo para probar la vista)
    cli._write_rows(run_dir, "da_week_metrics", [
        {"station": "DIT8", "year_week": "2026-W50", "transporter_id": "ATESTTRANSPORTER1", "da_name": "Driver One", "delivered": 134, "dispatched": 137, "dnr": 1, "dnr_dpmo": 7463, "ndnr_dpmo": 0, "dcr": 0.9781, "pod": 1, "cc": 1, "cdf_dpmo": 7463, "customer_delivery_feedback": 0.8049, "dsc_dpmo": 7463, "escalations_count": 0, "payload": {"synthetic": True}, "content_hash": "da-1", "retrieved_at": now},
        {"station": "DIT8", "year_week": "2026-W50", "transporter_id": "ATESTTRANSPORTER2", "da_name": "Driver Two", "delivered": 98, "dispatched": 110, "dnr": 0, "dnr_dpmo": 0, "ndnr_dpmo": 0, "dcr": 0.8909, "pod": 0.95, "cc": 0.9, "cdf_dpmo": 0, "customer_delivery_feedback": 0.7, "dsc_dpmo": 0, "escalations_count": 1, "payload": {"synthetic": True}, "content_hash": "da-2", "retrieved_at": now}])
    cli._write_rows(run_dir, "worksheet_route_executions", execs)
    members = parsing.read_weekly_zip(zip_body)
    cli._write_rows(run_dir, "harmony_weekly_files", harmony.weekly_file_rows("DIT8", members, retrieved_at=now))
    w49 = load("invoices_table_completato.json")["rows"][0]
    r49 = invoices.invoice_row("COMPLETATO", w49, load("batch_details_w49.json"), load("invoice_details_w49.json"), [], retrieved_at=now)
    w50 = load("invoices_table_pronto.json")["rows"][0]
    r50 = invoices.invoice_row("PRONTO PER IL PAGAMENTO", w50, None, None, None, retrieved_at=now)
    cli._write_rows(run_dir, "invoices", [r49, r50])
    cli._write_rows(run_dir, "invoice_status_observations", [invoices.status_observation(r49, now), invoices.status_observation(r50, now)])
    # PDF: el fixture es el texto ya extraído (el PDF real no se guarda en el repo) → se sustituye el extractor
    sample_text = (F / "invoice_pdf_text_sample.txt").read_text(encoding="utf-8")
    invoices.pdf_text = lambda data: sample_text
    doc, lines = invoices.document_and_lines(r49, sample_text.encode("utf-8"))
    cli._write_rows(run_dir, "invoice_documents", [doc])
    cli._write_rows(run_dir, "invoice_lines", lines)
    # home → resumen de trabajo diario (tabla dsp-station-daily-work-summaries)
    wsum_rows = parsing.table_rows(load("getWorkSummaries.json")).get("dsp-station-daily-work-summaries", [])
    cli._write_rows(run_dir, "work_summaries_daily", home.work_summary_rows("DIT8", wsum_rows, retrieved_at=now))
    # harmony → estado de hojas de trabajo por día/proveedor (misma lógica que fetch_status_week, sin red)
    status_rows = []
    for day, by_prov in load("work_summaries_week.json").items():
        d = dt.date.fromisoformat(day)
        for prov, c in (by_prov or {}).items():
            status_rows.append({"station": "DIT8", "service_date": d.isoformat(), "year_week": config.week_key(d), "provider_id": prov,
                                "unverified": c.get("unverified"), "completed": c.get("completed"), "submitted": c.get("submitted"),
                                "disputed": c.get("disputed"), "dispute_resolved": c.get("disputeResolved"), "payload": c, "content_hash": hashlib.sha256(json.dumps(c, sort_keys=True).encode()).hexdigest()})
    cli._write_rows(run_dir, "worksheet_status_daily", status_rows)
    # página Qualità (sintético, nombres de campo del pageConfig dsp_quality): calidad diaria, motivos RTS, deep-dive RTS y suplemental por conductor (W50)
    qrows, rrows = [], []
    for k in range(7):
        d = (dt.date(2026, 12, 6) + dt.timedelta(days=k)).isoformat()
        qrows.append({"data_date": d, "dcr_metric": round(0.86 + k * 0.01, 4), "dnr_count": 3 + k, "dnr_dpmo_metric": 5000 + k * 100, "cc_metric": round(0.95 + k * 0.005, 4), "contacts": 40 + k, "contact_opportunity": 42 + k, "contact_miss": 2, "pod_metric": 0.98, "delivered_count": 600 + k * 10, "dispatched_count": 660 + k * 10, "last_updated_time": "2026-12-16T05:00:00Z"})
        rrows.append({"data_date": d, "rts_all": 60 - k, "rts_all_controllable": 20, "rts_all_exempted": 5, "rts_business_closed": 10, "rts_customer_unavailable": 25 - k, "rts_address_not_found": 8, "rts_no_secure_location": 6, "rts_inaccessible_delivery_location": 3, "rts_oodt": 4, "rts_damaged": 1, "rts_otp_not_available": 0, "rts_unsafe_due_to_dog": 0, "rts_locker_issue": 1, "rts_bad_weather": 0, "rts_rescheduled_by_customer": 2, "rts_object_missing": 0, "rts_other_category": 0, "last_updated_time": "2026-12-16T05:00:00Z"})
    cli._write_rows(run_dir, "perf_rows", performance.perf_rows("DIT8", "dsp_station_daily_quality", "day", qrows, retrieved_at=now))
    cli._write_rows(run_dir, "perf_rows", performance.perf_rows("DIT8", "dsp_daily_rts", "day", rrows, retrieved_at=now))
    # deep-dive RTS: UNA FILA POR PAQUETE (forma real verificada el 22/12/2026): Driver One 3 paquetes (2 CU + 1 BC), Driver Two 12 (7 CU, 2 BC, 3 sin código; 2 exentos)
    pk = []
    def _pkg(n, tid, name, reason, exempt=0, coaching="Contact compliant"):
        pk.append({"data_date": "2026-W50", "week_no": "50", "year": 2026, "transporter_id": tid, "da_name": name, "tracking_id": f"TBA{n:06d}", "delivery_planned_date": "2026-12-08",
                   "rts_reason_code": reason, "impacting_dcr": "Y", "weekly_coaching": coaching, "weekly_exemption": exempt, "weekly_exemption_reason": "Exempted" if exempt else "No Exemption Applied"})
    for n, r in enumerate(["CUSTOMER UNAVAILABLE", "CUSTOMER UNAVAILABLE", "BUSINESS CLOSED"]):
        _pkg(n, "ATESTTRANSPORTER1", "Driver One", r)
    for n, r in enumerate(["CUSTOMER UNAVAILABLE"] * 7 + ["BUSINESS CLOSED"] * 2 + ["NO RTS CODE SELECTED"] * 3, start=10):
        _pkg(n, "ATESTTRANSPORTER2", "Driver Two", r, exempt=1 if n in (10, 11) else 0, coaching="Not contact compliant")
    cli._write_rows(run_dir, "perf_rows", performance.perf_rows("DIT8", "da_dsp_weekly_rts_deep_dive", "week", pk, per_da=True, retrieved_at=now))
    cli._write_rows(run_dir, "perf_rows", performance.perf_rows("DIT8", "da_dsp_station_weekly_supplemental_quality", "week", [
        {"data_date": "2026-50", "transporter_id": "ATESTTRANSPORTER1", "da_name": "Driver One", "pod_success_rate": 1.0, "pod_success": 40, "pod_opportunity": 40, "delivery_success": 0.9781, "delivered": 134, "dispatched": 137, "dnr": 0, "dnr_dpmo": 0, "return_to_station_all": 3, "rts_all_percent": 0.0219, "rts_dpmo": 21898},
        {"data_date": "2026-50", "transporter_id": "ATESTTRANSPORTER2", "da_name": "Driver Two", "pod_success_rate": 0.95, "pod_success": 19, "pod_opportunity": 20, "delivery_success": 0.8909, "delivered": 98, "dispatched": 110, "dnr": 1, "dnr_dpmo": 10204, "return_to_station_all": 12, "rts_all_percent": 0.1091, "rts_dpmo": 109091}], per_da=True, retrieved_at=now))
    # página «Addetti alla consegna», pestaña diaria: suplemental diario por conductor (08/12)
    cli._write_rows(run_dir, "perf_rows", performance.perf_rows("DIT8", "da_dsp_station_daily_supplemental_quality", "day", [
        {"data_date": "2026-12-08", "transporter_id": "ATESTTRANSPORTER1", "da_name": "Driver One", "delivered": 41, "dispatched": 42, "delivery_success": 0.9762, "dnr": 0, "dnr_dpmo": 0, "return_to_station_all": 1, "rts_all_percent": 0.0238, "rts_dpmo": 23810, "pod_success_rate": 1.0, "pod_success": 12, "pod_opportunity": 12},
        {"data_date": "2026-12-08", "transporter_id": "ATESTTRANSPORTER2", "da_name": "Driver Two", "delivered": 30, "dispatched": 35, "delivery_success": 0.8571, "dnr": 1, "dnr_dpmo": 33333, "return_to_station_all": 5, "rts_all_percent": 0.1429, "rts_dpmo": 142857, "pod_success_rate": 0.9, "pod_success": 9, "pod_opportunity": 10}], per_da=True, retrieved_at=now))
    # página «Report supplementari»: un informe W50 ya archivado y uno sin fichero (sin local_path: en el replay no hay Storage)
    cli._write_rows(run_dir, "station_reports", [
        {"station": "DIT8", "year_week": "2026-W50", "dataset": "dsp_station_weekly_supp_reports", "name": "DIT8_W50_Safety_Report.xlsx", "created_at": "2026-12-14T06:00:00Z", "created_label": "14/12/2026",
         "sha256": "0" * 64, "byte_size": 24576, "content_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "storage_path": "dsp-raw/reports/DIT8/2026-W50/DIT8_W50_Safety_Report.xlsx", "download_status": "ok",
         "payload": {"name": "DIT8_W50_Safety_Report.xlsx"}, "content_hash": "fixture-report-1", "retrieved_at": now},
        {"station": "DIT8", "year_week": "2026-W50", "dataset": "dsp_station_weekly_quicksight_reports", "name": "DIT8_W50_Netradyne.pdf", "created_at": "2026-12-14T06:00:00Z", "created_label": "14/12/2026",
         "download_status": "error", "payload": {"name": "DIT8_W50_Netradyne.pdf"}, "content_hash": "fixture-report-2", "retrieved_at": now}])
    idx = store.flush_index()
    (run_dir / "collect.json").write_text(json.dumps({"station": "DIT8", "from": "2026-W50", "to": "2026-W52", "sources": ["replay"], "artifacts_index": str(idx), "finished_at": now}, indent=1))
    return run_dir


if __name__ == "__main__":
    settings = config.Settings({"SUPABASE_URL": os.environ["SUPABASE_URL"], "SUPABASE_SERVICE_KEY": os.environ["SUPABASE_SERVICE_KEY"], "SUPABASE_REST_PREFIX": os.environ.get("SUPABASE_REST_PREFIX", "/rest/v1"), "DSPC_STATE_DIR": "/tmp/dspc-replay"})
    run_dir = build_run(Path("/tmp/dspc-replay"))
    times = 2 if "--twice" in sys.argv else 1
    for i in range(times):
        rid, summary = cli.load_run(settings, run_dir, command="replay")
        print(f"run {i + 1}: {rid}\n" + json.dumps(summary, indent=1, ensure_ascii=False))
