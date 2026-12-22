# -*- coding: utf-8 -*-
"""Pruebas sin red: calendario, parsers, normalización de filas, puntos de control del 22/12/2026, carga idempotente (Supabase simulado)."""
import datetime as dt
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
F = ROOT / "tests" / "fixtures"

from dspc import config, parsing  # noqa: E402
from dspc.sources import performance, invoices, harmony, home  # noqa: E402


def load(name):
    return json.loads((F / name).read_text(encoding="utf-8"))


# ── calendario Amazon (dom–sáb, W1 = semana que contiene el 1 de enero) ──
def test_week_calendar_matches_console():
    assert config.week_key(dt.date(2026, 12, 6)) == "2026-W50"
    assert config.week_key(dt.date(2026, 12, 12)) == "2026-W50"
    assert config.week_key(dt.date(2026, 12, 13)) == "2026-W51"
    assert config.week_key(dt.date(2026, 12, 20)) == "2026-W52"
    assert config.week_range(2026, 50) == (dt.date(2026, 12, 6), dt.date(2026, 12, 12))
    assert config.week_key(dt.date(2026, 1, 1)) == "2026-W1" and config.week_key(dt.date(2025, 12, 28)) == "2026-W1"  # cambio de año
    assert config.week_key(dt.date(2025, 12, 27)) == "2025-W52"
    assert config.weeks_between("2025-W51", "2026-W2") == ["2025-W51", "2025-W52", "2026-W1", "2026-W2"]
    assert config.weeks_between("2026-W49", "2026-W51") == ["2026-W49", "2026-W50", "2026-W51"]


def test_chunking_limits():
    assert [len(c) for c in config.chunks(config.weeks_between("2026-W40", "2026-W52"), performance.WEEKLY_CHUNK)] == [6, 6, 1]
    days = [dt.date(2026, 12, 1) + dt.timedelta(days=i) for i in range(20)]
    assert [len(c) for c in config.chunks(days, performance.DAILY_CHUNK)] == [7, 7, 6]


# ── parsers ──
def test_date_parsers():
    assert parsing.date_us("12/05/2026") == dt.date(2026, 12, 5)        # MM/DD/YYYY de la tabla de facturas
    assert parsing.date_yyyymmdd("20261205") == dt.date(2026, 12, 5)
    assert parsing.date_dmy_mon("17-Dec-2026") == dt.date(2026, 12, 17)
    assert parsing.week_key_from_data_date("2026-50") == "2026-W50" and parsing.week_key_from_data_date("2026-W50") == "2026-W50"
    assert parsing.iso_dt("2026-12-17T12:35:51.181367595Z").isoformat().startswith("2026-12-17T12:35:51.181367+00:00")


def test_durations():
    assert parsing.iso_duration_minutes("PT4H") == 240 and parsing.iso_duration_minutes("PT3H30M") == 210 and parsing.iso_duration_minutes(None) is None
    assert parsing.italian_duration_minutes("3 ora") == 180 and parsing.italian_duration_minutes("4 ora") == 240
    assert parsing.italian_duration_minutes("3 ora 30 minuti") == 210 and parsing.italian_duration_minutes("2,5 ore") == 150


def test_table_rows_decodes_json_strings():
    t = parsing.table_rows(load("getData_daily_1220-1221.json"))
    assert len(t["dsp_daily_supplemental_quality"]) == 2 and t["dsp_daily_supplemental_quality"][1]["dispatched"] == 841


# ── scorecard: punto de control DIT8 W50 ──
def test_scorecard_rows_checkpoint_w50():
    q = parsing.table_rows(load("getData_quality_W50-W51.json"))["dsp_station_weekly_quality"]
    s = parsing.table_rows(load("getData_safety_W50-W51.json"))["dsp_station_weekly_safety"]
    rows = performance.scorecard_rows("DIT8", q, s)
    assert len(rows) == 1
    r = rows[0]
    assert r["year_week"] == "2026-W50" and r["overall_tier"] == "POOR" and r["overall_score"] == 42.84
    assert r["dcr"] == 0.8975 and r["cc"] == 0.9775 and r["dnr_dpmo"] == 5789 and r["dvic_compliance"] == 85.71 and r["vsa_score"] == 100
    assert r["delivered"] == 4146 and r["dispatched"] == 4628 and r["availability"] == "published"
    assert r["content_hash"] == performance.scorecard_rows("DIT8", q, s)[0]["content_hash"]     # hash estable
    # W51 no publicada: no se inventa una fila a partir de W50
    assert all(x["year_week"] != "2026-W51" for x in rows)


# ── métricas de estación: punto de control 21/12/2026 ──
def test_daily_rows_checkpoint_1221():
    rows = performance.supplemental_rows("DIT8", parsing.table_rows(load("getData_daily_1220-1221.json"))["dsp_daily_supplemental_quality"], "day")
    r = {x["service_date"]: x for x in rows}["2026-12-21"]
    assert (r["dispatched"], r["delivered"], r["dnr"], r["rts_all"], r["rts_dpmo"], r["completed_routes"]) == (841, 781, 0, 17, 20214, 44)
    assert round(r["rts_all_pct"] * 100, 2) == 2.02 and r["year_week"] == "2026-W52"
    r20 = {x["service_date"]: x for x in rows}["2026-12-20"]
    assert r20["dnr"] == 6 and r20["year_week"] == "2026-W52"


# ── facturas: W49 y W50 ──
def test_invoice_rows_checkpoints():
    w49 = load("invoices_table_completato.json")["rows"][0]
    r = invoices.invoice_row("COMPLETATO", w49, load("batch_details_w49.json"), load("invoice_details_w49.json"), [])
    assert r["station"] == "DIT8" and r["amount"] == "26600.98" and r["currency"] == "EUR"
    assert r["invoice_date"] == "2026-12-05" and r["invoice_date_raw"] == "12/05/2026"        # MM/DD/YYYY validado contra INVOICE_DATE
    assert r["invoice_week"] == 49 and r["service_period_start"] == "2026-11-28" and r["service_period_start_v2"] == "2026-11-29" and r["service_period_end"] == "2026-12-05"
    assert r["workflow_tab"] == "COMPLETATO" and r["approval_status"] == "APPROVED" and r["status"] == "PAID_V2" and r["govt_approval_status"] == "APPROVED"
    assert r["payment_date"] == "2026-12-17" and r["expected_payment_date"] is None and r["dispute_due_date"] == "2026-12-14" and r["batch_version"] == 3
    w50 = load("invoices_table_pronto.json")["rows"][0]
    r2 = invoices.invoice_row("PRONTO PER IL PAGAMENTO", w50, None, None, None)
    assert r2["amount"] == "68565.24" and r2["status"] == "PENDING_PAYMENT_V2" and r2["workflow_tab"] == "PRONTO PER IL PAGAMENTO"
    assert r2["expected_payment_date"] == "2026-12-27" and r2["payment_date"] is None and r2["invoice_date"] == "2026-12-12"   # pendiente: fecha prevista, no pago
    obs = invoices.status_observation(r2, "2026-12-22T10:00:00+00:00")
    assert obs["status"] == "PENDING_PAYMENT_V2" and obs["amount"] == "68565.24"
    assert invoices.TABS["PRONTO PER IL PAGAMENTO"] == ("APPROVED", "READY_FOR_PAYMENT_V2") and invoices.TABS["COMPLETATO"] == ("APPROVED", "PAID_V2")


def test_invoice_pdf_text_lines_do_not_inflate_total():
    """PDF real W49 (líneas de servicio): resumen 4 líneas, detalle 12; neto = total − IVA; los tres totales se conservan sin «corregir»."""
    p = parsing.parse_invoice_pdf_text((F / "invoice_pdf_text_sample.txt").read_text(encoding="utf-8"))
    assert len(p["summary"]) == 4 and len(p["detail"]) == 12 and p["unparsed"] == []
    s0 = p["summary"][0]
    assert (s0["quantity"], s0["unit_price"], s0["tax_amount"], s0["total_amount"], s0["net_amount"]) == (86, 163.85, 3100.30, 17191.40, 14091.10)
    assert p["totals"] == {"importo dovuto": 26600.50, "subtotale": 21803.69, "importo iva": 4796.81, "importo totale": 26600.50}
    assert round(sum(l["total_amount"] for l in p["summary"]), 2) == 26600.98          # = importe de la consola; el PDF imprime 26.600,50 (−0,48)
    assert round(sum(l["total_amount"] for l in p["detail"]), 2) == 26600.98
    d0 = p["detail"][0]
    assert d0["service_date"] == dt.date(2026, 12, 3) and d0["tax_rate"] == 22 and d0["tax_amount"] == 176.85 and d0["total_amount"] == 980.55 and d0["net_amount"] == 803.70
    # conciliación registrada en el documento
    row = {"batch_id": "b", "draft_invoice_number": "d", "amount": "26600.98", "currency": "EUR"}
    invoices.pdf_text = lambda data: (F / "invoice_pdf_text_sample.txt").read_text(encoding="utf-8")
    doc, lines = invoices.document_and_lines(row, b"%PDF-fake")
    rec = json.loads(doc["parse_note"])["reconciliation"]
    assert doc["parsed"] and len(lines) == 16 and rec["pdf_importo_totale"] == 26600.50 and rec["console_amount"] == 26600.98 and rec["diff_console_vs_pdf_total"] == 0.48 and rec["diff_console_vs_sum_summary"] == 0.0


# ── Harmony ──
def test_worksheet_rows_durations_and_exclusions():
    routes, execs = harmony.worksheet_rows("DIT8", load("worksheets_2026-12-21.json"))
    assert len(routes) == 2 and len(execs) == 1      # los elementos sin workOrderId (acuerdo DSP, envíos por servicio) no son rutas
    items = harmony.worksheet_item_rows("DIT8", load("worksheets_2026-12-21.json"))
    assert {i["item_type"] for i in items} == {"DSP_SCHEDULING_AGREEMENT", "SHIPMENT_BY_SERVICE"}
    sbs = next(i for i in items if i["item_type"] == "SHIPMENT_BY_SERVICE")
    assert sbs["delivered_shipments"] == 781 and sbs["payment_eligible_delivered"] == 781 and sbs["package_total"] == 841 and sbs["program_type"] == "AMZL"
    agr = next(i for i in items if i["item_type"] == "DSP_SCHEDULING_AGREEMENT")
    assert agr["planned_minutes"] == 210 and agr["service_type_name"] == "Sameday Parcel" and agr["version"] == 5
    r = {x["route_code"]: x for x in routes}
    assert r["SA_A39"]["planned_minutes"] == 240 and r["SA_A39"]["distance_planned_km"] == 71 and r["SA_A39"]["suppressed"] is False and r["SA_A39"]["year_week"] == "2026-W52"
    assert r["MU_B02"]["planned_minutes"] == 210 and r["MU_B02"]["suppressed"] is True
    e = execs[0]
    assert e["executing_provider_id"] == "ATESTTRANSPORTER" and e["shipments_delivered"] == 25 and e["payment_eligible_delivered"] == 25 and e["package_total"] == 27
    assert e["check_in"].startswith("2026-12-21T05:13") and e["check_out"].startswith("2026-12-21T09:53")


def test_weekly_zip_members():
    members = parsing.read_weekly_zip((F / "dspWeeklyReport_2026-12-20.zip").read_bytes())
    keys = {m["key"]: m for m in members}
    assert set(keys) == {"unplanned_delay", "package_report", "weekly_report", "service_details"}
    assert keys["service_details"]["sunday"] == "2026-12-20" and keys["service_details"]["header"][-1] == "Escluso?"
    rows = harmony.weekly_file_rows("DIT8", members)
    sd = [x for x in rows if x["member"] == "service_details"]
    assert len(sd) == 2 and sd[1]["row"]["Escluso?"] == "sì" and sd[1]["service_date"] == "2026-12-21" and sd[1]["year_week"] == "2026-W52"
    assert parsing.italian_duration_minutes(sd[1]["row"]["Durata pianificata"]) == 210
    assert {x["member"] for x in rows} == set(keys)


def test_work_summary_rows():
    rows = home.work_summary_rows("DIT8", parsing.table_rows(load("getWorkSummaries.json"))["dsp-station-daily-work-summaries"])
    assert rows[0]["service_date"] == "2026-12-21" and rows[0]["completed"] == 44 and rows[0]["scheduled"] == 44 and rows[0]["year_week"] == "2026-W52"


# ── carga idempotente con Supabase simulado ──
class FakeSB:
    def __init__(self):
        self.tables = {}
        self.runs = []
        self.rpcs = []
    def start_run(self, *a, **k):
        self.runs.append("start"); return "run-1"
    def finish_run(self, *a, **k):
        self.runs.append(a[1])
    def register_artifacts(self, run_id, index):
        return {}
    def rpc(self, fn, args):
        self.rpcs.append(fn)
        if fn == "upsert_scorecard":
            key = (args["p"]["station"], args["p"]["year_week"]); t = self.tables.setdefault("station_week_scorecard", {})
            if key in t and t[key]["content_hash"] == args["p"]["content_hash"]:
                return "unchanged"
            res = "updated" if key in t else "inserted"; t[key] = args["p"]; return res
        return None
    def upsert(self, table, rows, on_conflict=None, ignore_duplicates=False):
        from dspc.loader import KEYS
        cols = KEYS[table].split(","); t = self.tables.setdefault(table, {})
        for r in rows:
            t[tuple(r[c] for c in cols)] = r
        return len(rows)


def test_load_run_is_idempotent(tmp_path, monkeypatch):
    import dspc.loader as loader
    from dspc import cli
    fake = FakeSB()
    monkeypatch.setattr(loader, "Supabase", lambda *a, **k: fake)
    run_dir = tmp_path / "run"; (run_dir / "rows").mkdir(parents=True)
    q = parsing.table_rows(load("getData_quality_W50-W51.json"))["dsp_station_weekly_quality"]; s = parsing.table_rows(load("getData_safety_W50-W51.json"))["dsp_station_weekly_safety"]
    cli._write_rows(run_dir, "station_week_scorecard", performance.scorecard_rows("DIT8", q, s))
    daily = performance.supplemental_rows("DIT8", parsing.table_rows(load("getData_daily_1220-1221.json"))["dsp_daily_supplemental_quality"], "day")
    cli._write_rows(run_dir, "station_metrics_daily", daily + daily)     # columna repetida / reintento: misma fila dos veces
    (run_dir / "collect.json").write_text(json.dumps({"from": "2026-W50", "to": "2026-W51", "artifacts_index": "missing.json"}))
    settings = config.Settings({"SUPABASE_URL": "https://x.supabase.co", "SUPABASE_SERVICE_KEY": "k"})
    rid, summary = cli.load_run(settings, run_dir)
    assert summary["station_week_scorecard"] == {"inserted": 1} and len(fake.tables["station_metrics_daily"]) == 2
    rid, summary = cli.load_run(settings, run_dir)                      # repetición → sin duplicados, scorecard sin cambios
    assert summary["station_week_scorecard"] == {"unchanged": 1} and len(fake.tables["station_metrics_daily"]) == 2 and fake.runs[-1] == "succeeded"
    assert "fill_weeks" in fake.rpcs


def test_missing_week_marked_not_zero():
    """Una semana pedida sin scorecard publicado se registra como «missing», nunca como cero ni copiando la anterior."""
    q = parsing.table_rows(load("getData_quality_W50-W51.json"))["dsp_station_weekly_quality"]
    rows = performance.scorecard_rows("DIT8", q, [])
    have = {r["year_week"] for r in rows}
    missing = [wk for wk in config.weeks_between("2026-W50", "2026-W51") if wk not in have]
    assert missing == ["2026-W51"]


def test_upsert_dedupes_rows_with_same_key(monkeypatch):
    """Dos filas con la misma clave en un lote (reintento, columna repetida, misma métrica en dos páginas) → una sola petición sin duplicados."""
    import dspc.loader as loader
    sb = loader.Supabase("https://x.supabase.co", "k")
    sent = []
    monkeypatch.setattr(sb, "_req", lambda method, path, body=None, headers=None, params=None: sent.append(body))
    n = sb.upsert("station_metrics_daily", [{"station": "DIT8", "service_date": "2026-12-21", "delivered": 1}, {"station": "DIT8", "service_date": "2026-12-21", "delivered": 2}, {"station": "DIT8", "service_date": "2026-12-20", "delivered": 3}])
    assert n == 2 and len(sent[0]) == 2 and {r["delivered"] for r in sent[0]} == {2, 3}
    from dspc import cli
    manifest = {"p1": {"tables": [{"table": "dsp_station_weekly_quality", "columns": [{"field": "dcr_metric", "title": "DCR"}]}]},
                "p2": {"tables": [{"table": "dsp_station_weekly_quality", "columns": [{"field": "dcr_metric", "title": "DCR"}, {"field": "cc_metric", "title": "CC"}]}]}}
    rows = cli._manifest_rows(manifest)
    assert sorted(r["metric_key"] for r in rows) == ["performance.dsp_station_weekly_quality.cc_metric", "performance.dsp_station_weekly_quality.dcr_metric"]
    assert next(r for r in rows if r["field"] == "dcr_metric")["breakdowns"] == ["p1", "p2"]


def test_perf_rows_native_grain():
    """Conjuntos de la página Qualità → dsp.perf_rows: clave por periodo (y conductor en da_*), semana Amazon, payload íntegro."""
    daily = [{"data_date": "2026-12-08", "dcr_metric": 0.91, "dnr_dpmo_metric": 4100, "dc_dpmo": 20000, "cc_metric": 0.98, "contacts": 50, "contact_opportunity": 51, "contact_miss": 1, "last_updated_time": "2026-12-09T05:00:00Z"}]
    rows = performance.perf_rows("DIT8", "dsp_station_daily_quality", "day", daily)
    assert rows[0]["period_key"] == "2026-12-08" and rows[0]["year_week"] == "2026-W50" and rows[0]["row_key"] == "" and rows[0]["payload"]["dc_dpmo"] == 20000
    da = [{"data_date": "2026-50", "transporter_id": "ATEST1", "da_name": "X", "rts_all": 3, "rts_customer_unavailable": 2, "dc_dpmo": 15000}]
    rows = performance.perf_rows("DIT8", "da_dsp_weekly_rts_deep_dive", "week", da, per_da=True)
    assert rows[0]["period_key"] == "2026-W50" and rows[0]["row_key"] == "ATEST1" and rows[0]["service_date"] is None
    assert performance.perf_rows("DIT8", "x", "day", [{"no_date": 1}]) == []


def test_perf_rows_package_level_key():
    from dspc.sources.performance import perf_rows
    rows = [{"data_date": "2026-W49", "transporter_id": "T1", "tracking_id": "TBA1", "delivery_planned_date": "2026-12-03", "rts_reason_code": "CUSTOMER UNAVAILABLE"},
            {"data_date": "2026-W49", "transporter_id": "T1", "tracking_id": "TBA2", "delivery_planned_date": "2026-12-03", "rts_reason_code": "BUSINESS CLOSED"},
            {"data_date": "2026-W49", "transporter_id": "T2", "da_name": "X"}]
    out = perf_rows("DIT8", "da_dsp_weekly_rts_deep_dive", "week", rows, per_da=True)
    assert [r["row_key"] for r in out] == ["TBA1|2026-12-03|T1", "TBA2|2026-12-03|T1", "T2"]
    assert len({(r["station"], r["dataset"], r["period_key"], r["row_key"]) for r in out}) == 3
    # el mismo paquete con dos conductores el mismo día son dos eventos RTS distintos (clave natural de Amazon incluye providerId)
    two = perf_rows("DIT8", "da_dsp_weekly_rts_deep_dive", "week", [dict(rows[0]), dict(rows[0], transporter_id="T9")], per_da=True)
    assert len({r["row_key"] for r in two}) == 2


def test_report_rows_and_safe_name():
    from dspc.sources.reports import report_rows, safe_name
    by_ds = {"dsp_station_weekly_supp_reports": [("2026-W50", {"name": "DIT8 W50 / Safety.xlsx", "date": 1797228000000, "formattedCreationDate": "14/12/2026", "downloadUrl": "https://s3/x?sig=secret"})]}
    files = {("dsp_station_weekly_supp_reports", "2026-W50", "DIT8 W50 / Safety.xlsx"): {"outcome": "ok", "sha256": "abc", "byte_size": 10, "content_type": "application/octet-stream", "local_path": "/tmp/x"}}
    rows = report_rows("DIT8", by_ds, files, retrieved_at="2026-12-22T22:00:00+00:00")
    assert rows[0]["year_week"] == "2026-W50" and rows[0]["sha256"] == "abc" and rows[0]["download_status"] == "ok"
    assert "downloadUrl" not in rows[0]["payload"] and rows[0]["created_at"].startswith("2026-12-14")   # la URL presignada no se persiste
    assert safe_name("DIT8 W50 / Safety.xlsx") == "DIT8 W50 _ Safety.xlsx"
