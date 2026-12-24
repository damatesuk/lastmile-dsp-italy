# -*- coding: utf-8 -*-
"""CLI del colector DSP Console.
  dspc login                      — ventana visible: el operador inicia sesión en Amazon (MFA) una vez; el perfil queda guardado
  dspc check                      — comprueba la sesión sin tocar la UI
  dspc discover                   — registro de estaciones, regiones de facturas, manifiesto de datasets/campos
  dspc backfill --station DIT8 --from 2026-W49 --to 2026-W51 [--sources …] [--dry-run]
  dspc sync --station DIT8 [--weeks 3]   — semanas recientes + facturas abiertas + instantáneas del día
  dspc load --run <carpeta>       — carga en Supabase las filas normalizadas de una ejecución (p. ej. tras un dry-run)
  dspc reconcile --station DIT8 --week 2026-W50 [--checkpoints fichero.json]
"""
import argparse
import datetime as dt
import json
import logging
import socket
import sys
import time
from pathlib import Path

from .config import Settings, VERSION, weeks_between, week_range, parse_week_key, week_key, today_local, iso
from .session import ConsoleSession, NeedsLogin, ApiError
from .artifacts import ArtifactStore, content_hash
from .sources import performance, home, harmony, invoices, reports

log = logging.getLogger("dspc")
ALL_SOURCES = ["scorecard", "da", "weekly", "daily", "quality", "reports", "work", "snapshots", "harmony_status", "worksheets", "weekly_zip", "invoices", "manifest"]


def _run_dir(settings, run_id):
    d = settings.state_dir / "runs" / run_id
    (d / "rows").mkdir(parents=True, exist_ok=True)
    return d


def _write_rows(run_dir, table, rows):
    p = run_dir / "rows" / f"{table}.jsonl"
    with p.open("a", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
    return len(rows)


def _station_info(settings, code):
    st = settings.stations().get(code)
    if not st:
        raise SystemExit(f"estación {code} no está en {settings.stations_file}: ejecute `dspc discover`")
    return st


# ── comandos ──
def cmd_login(settings, args):
    with ConsoleSession(settings, headless=False) as s:
        print("Inicie sesión en la ventana del navegador (correo, contraseña y MFA). No cierre la ventana; el proceso espera hasta", args.wait, "minutos.")
        s.interactive_login(wait_minutes=args.wait)
    print("OK: sesión guardada. Ejecute `dspc check` para verificarla en modo headless.")
    if getattr(args, "sync", False):
        # tras iniciar sesión, sincronizar de inmediato (la sesión del portal caduca en horas: aprovecharla mientras está viva)
        for st in settings.monitored_stations:
            print(f"── sync {st} ──")
            a = argparse.Namespace(station=st, weeks=args.weeks, sources=None, dry_run=False)
            cmd_sync(settings, a)


def cmd_check(settings, args):
    """Comprueba la sesión headless; si ha caducado intenta renovarla (navegación / perfil persistente) antes de pedir `dspc login`."""
    ok = False
    with ConsoleSession(settings) as s:
        try:
            s.require_login()
            ok = True
        except NeedsLogin:
            ok = False
    print("sesión:", "OK" if ok else "CADUCADA — ejecute `dspc login`")
    return 0 if ok else 2


def cmd_discover(settings, args):
    run_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-discover"
    store = ArtifactStore(settings.raw_dir, run_id)
    with ConsoleSession(settings) as s:
        s.require_login()
        mine, body = s.get_json("/dspconsolev2/api/getStations")
        store.save("console.getStations", None, "snapshot", "stations", {"path": "/dspconsolev2/api/getStations"}, body)
        regions, body = s.get_json("/flex/api/getOperationalRegions")
        store.save("flex.getOperationalRegions", None, "snapshot", "regions", {"path": "/flex/api/getOperationalRegions"}, body)
        mine = set(mine or [])
        stations = {}
        for r in regions or []:
            for a in r.get("basicServiceAreas") or []:
                if a.get("serviceAreaID") in mine:
                    stations[a["defaultStationCode"]] = {"service_area_id": a["serviceAreaID"], "service_area_name": a["serviceAreaName"], "region_id": r["regionID"], "region_name": r["regionName"],
                                                        "operating_entity": a.get("operatingEntity"), "program": ",".join(a.get("programTypes") or []), "time_zone": a.get("timeZone"),
                                                        "dsp_code": settings.dsp_code, "dsp_id": settings.dsp_id or None, "provider_id": settings.provider_id or None}
        inv_regions = invoices.fetch_regions(s, store)
        settings.state_dir.mkdir(parents=True, exist_ok=True)
        manifest = performance.page_manifest(s, store, config_dir=settings.state_dir)
    settings.stations_file.write_text(json.dumps(stations, indent=1, ensure_ascii=False), encoding="utf-8")
    (settings.state_dir / "invoice_regions.json").write_text(json.dumps([{"regionID": r.get("regionID"), "regionName": r.get("regionName"),
        "serviceAreas": [{"id": a.get("serviceAreaID"), "name": a.get("serviceAreaName"), "station": a.get("defaultStationCode")} for a in r.get("serviceAreas") or []]} for r in inv_regions], indent=1, ensure_ascii=False), encoding="utf-8")
    (settings.state_dir / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    store.flush_index()
    print(f"estaciones: {', '.join(sorted(stations))}\nregiones de facturas: {', '.join(r.get('regionName', '?') for r in inv_regions)}\nmanifiesto: {settings.state_dir / 'manifest.json'}")
    if not args.dry_run and settings.supabase_url:
        from .loader import Supabase
        sb = Supabase(settings.supabase_url, settings.supabase_key, rest_prefix=settings.rest_prefix)
        # sólo las estaciones monitorizadas (DSPC_STATIONS, por defecto DIT8) quedan activas → son las que lista el dashboard
        sb.upsert("stations", [{"code": c, **v, "active": c in settings.monitored_stations} for c, v in stations.items()])
        sb.upsert("metric_manifest", _manifest_rows(manifest))
        print("Supabase: stations y metric_manifest actualizados")


def _manifest_rows(manifest):
    """Una fila por métrica (metric_key único): la misma columna aparece en varias páginas de la consola → se fusionan (breakdowns = páginas)."""
    byk = {}
    rows = []
    for pid, pc in manifest.items():
        if "error" in pc:
            continue
        for t in pc.get("tables") or []:
            for c in t.get("columns") or []:
                if c.get("field"):
                    rows.append({"metric_key": f"performance.{t['table']}.{c['field']}", "source_key": f"performance.{t['table']}", "field": c["field"], "portal_label": c.get("title"),
                                 "grain": "weekly" if "weekly" in (t["table"] or "") else "daily", "period_basis": "data_date", "extraction": "api_json", "review_status": "auto"})
        for sc in pc.get("scores") or []:
            rows.append({"metric_key": f"performance.{sc['table']}.{sc['id']}", "source_key": f"performance.{sc['table']}", "field": sc.get("value") or "", "portal_label": sc.get("title"),
                         "grain": "weekly", "period_basis": "data_date", "extraction": "api_json", "review_status": "auto"})
        for r in rows:
            r.setdefault("breakdowns", [])
            if pid not in r["breakdowns"]:
                r["breakdowns"].append(pid)
            prev = byk.get(r["metric_key"])
            if prev:
                prev["breakdowns"] = sorted(set(prev["breakdowns"]) | set(r["breakdowns"]))
                prev["portal_label"] = prev["portal_label"] or r["portal_label"]
            else:
                byk[r["metric_key"]] = r
        rows = []
    return list(byk.values())


def collect(settings, station, k_from, k_to, sources, run_id, store, run_dir, with_pdf=True):
    """Recoge las fuentes para la estación y el rango de semanas; escribe artefactos crudos y filas normalizadas (jsonl)."""
    st = _station_info(settings, station)
    sa, prov, dsp_id = st["service_area_id"], st.get("provider_id") or settings.provider_id, st.get("dsp_id") or settings.dsp_id
    y0, w0 = parse_week_key(k_from)
    y1, w1 = parse_week_key(k_to)
    d_from, _ = week_range(y0, w0)
    _, d_to = week_range(y1, w1)
    d_to = min(d_to, today_local())
    counts = {}
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    with ConsoleSession(settings) as s:
        s.require_login()
        if "scorecard" in sources or "da" in sources:
            sets = []
            if "scorecard" in sources:
                sets += performance.WEEKLY_SETS
            if "da" in sources:
                sets += performance.DA_SETS
            data = performance.fetch_weekly(s, store, station, settings.dsp_code, k_from, k_to, datasets=sets, dsp_id=dsp_id)
            if "scorecard" in sources:
                rows = performance.scorecard_rows(station, data.get("dsp_station_weekly_quality", []), data.get("dsp_station_weekly_safety", []), retrieved_at=now)
                # semanas pedidas sin fila publicada → disponibilidad «missing» (nunca se rellena con cero)
                have = {r["year_week"] for r in rows}
                for wk in weeks_between(k_from, k_to):
                    if wk not in have and week_range(*parse_week_key(wk))[1] <= today_local():
                        rows.append({"station": station, "year_week": wk, "availability": "missing", "payload": {}, "content_hash": content_hash({"missing": wk}), "retrieved_at": now})
                counts["station_week_scorecard"] = _write_rows(run_dir, "station_week_scorecard", rows)
            if "da" in sources:
                counts["da_week_metrics"] = _write_rows(run_dir, "da_week_metrics", performance.da_rows(station, data.get("da_dsp_station_weekly_performance", []), data.get("da_dsp_station_weekly_quality", []), retrieved_at=now))
        # totales de la empresa (station=ALL en la consola) se guardan como estación «ALL» — una vez por ejecución, no por estación
        targets = [station] + ([performance.COMPANY_STATION] if settings.company_totals and station == settings.monitored_stations[0] else [])
        # la página usa los conjuntos dsp_agg_* con station=ALL (los conjuntos por estación devuelven 0 filas con ALL — verificado 22/12)
        if "weekly" in sources:
            for st_code in targets:
                ds = "dsp_agg_weekly_supplemental_quality" if st_code == performance.COMPANY_STATION else "dsp_weekly_supplemental_quality"
                data = performance.fetch_weekly(s, store, st_code, settings.dsp_code, k_from, k_to, datasets=[ds])
                counts["station_metrics_weekly"] = counts.get("station_metrics_weekly", 0) + _write_rows(run_dir, "station_metrics_weekly", performance.supplemental_rows(st_code, data[ds], "week", retrieved_at=now))
        if "daily" in sources:
            for st_code in targets:
                ds = "dsp_agg_daily_supplemental_quality" if st_code == performance.COMPANY_STATION else "dsp_daily_supplemental_quality"
                rows = performance.fetch_daily(s, store, st_code, settings.dsp_code, d_from, d_to, dataset=ds)
                counts["station_metrics_daily"] = counts.get("station_metrics_daily", 0) + _write_rows(run_dir, "station_metrics_daily", performance.supplemental_rows(st_code, rows, "day", retrieved_at=now))
        if "reports" in sources:
            # página «Report supplementari»: lista semanal de informes + descarga de cada fichero (→ bucket dsp-raw al cargar)
            by_ds = reports.fetch_reports(s, store, station, settings.dsp_code, k_from, k_to)
            files = reports.download_reports(s, store, station, by_ds)
            counts["station_reports"] = _write_rows(run_dir, "station_reports", reports.report_rows(station, by_ds, files, retrieved_at=now))
        if "quality" in sources:
            # página Qualità: calidad diaria de estación, motivos RTS, deep-dive por conductor (RLS ops) → dsp.perf_rows
            # el parámetro `program` de la consola es el programa de reporting (AMZL / AMXL / …), no el programType del área de servicio (FLEXPRESS)
            prog = settings.console_program or ("AMZL" if "AMZL" in (st.get("operating_entity") or "").upper() or (st.get("program") or "") == "FLEXPRESS" else (st.get("program") or "AMZL").split(",")[0])
            qs = performance.fetch_quality_sets(s, store, station, settings.dsp_code, k_from, k_to, d_from, d_to, program=prog)
            n = 0
            for ds, info in qs.items():
                n += _write_rows(run_dir, "perf_rows", performance.perf_rows(station, ds, info["grain"], info["rows"], per_da=info["per_da"], retrieved_at=now))
            counts["perf_rows"] = n
        if "work" in sources:
            rows = home.fetch_work_summaries(s, store, station, dsp_id, sa, d_from, d_to)
            counts["work_summaries_daily"] = _write_rows(run_dir, "work_summaries_daily", home.work_summary_rows(station, rows, retrieved_at=now))
        if "snapshots" in sources:
            counts["operational_snapshots"] = _write_rows(run_dir, "operational_snapshots", home.fetch_snapshots(s, store, station, dsp_id, sa, prov, today_local()))
        if "harmony_status" in sources or "weekly_zip" in sources:
            for wk in weeks_between(k_from, k_to):
                sun, sat = week_range(*parse_week_key(wk))
                if sun > today_local():
                    continue
                if "harmony_status" in sources:
                    counts["worksheet_status_daily"] = counts.get("worksheet_status_daily", 0) + _write_rows(run_dir, "worksheet_status_daily", harmony.fetch_status_week(s, store, station, sa, sun))
                if "weekly_zip" in sources:
                    members, rec = harmony.fetch_weekly_zip(s, store, station, sa, prov, min(sat, today_local()))
                    counts["harmony_weekly_files"] = counts.get("harmony_weekly_files", 0) + _write_rows(run_dir, "harmony_weekly_files", harmony.weekly_file_rows(station, members, retrieved_at=now))
        if "worksheets" in sources:
            d = d_from
            while d <= d_to:
                items = harmony.fetch_worksheets_day(s, store, station, sa, prov, d)
                routes, execs = harmony.worksheet_rows(station, items, retrieved_at=now)
                counts["worksheet_routes"] = counts.get("worksheet_routes", 0) + _write_rows(run_dir, "worksheet_routes", routes)
                counts["worksheet_route_executions"] = counts.get("worksheet_route_executions", 0) + _write_rows(run_dir, "worksheet_route_executions", execs)
                counts["worksheet_items"] = counts.get("worksheet_items", 0) + _write_rows(run_dir, "worksheet_items", harmony.worksheet_item_rows(station, items, retrieved_at=now))
                d += dt.timedelta(days=1)
        if "invoices" in sources:
            table = invoices.fetch_table(s, store, st["region_id"], st.get("region_name"))
            inv_rows, obs, docs, lines = [], [], [], []
            for tab, r in table:
                if r.get("serviceArea") != station:
                    continue
                det = invoices.fetch_batch(s, store, station, r["batchId"], r.get("draftInvoiceNumber"), with_pdf=with_pdf)
                row = invoices.invoice_row(tab, r, det["batch"], det["details"], det["disputes"], retrieved_at=now)
                inv_rows.append(row)
                obs.append(invoices.status_observation(row, now))
                if det["pdf"]:
                    doc, ln = invoices.document_and_lines(row, det["pdf"])
                    docs.append(doc)
                    lines.extend(ln)
            counts["invoices"] = _write_rows(run_dir, "invoices", inv_rows)
            counts["invoice_status_observations"] = _write_rows(run_dir, "invoice_status_observations", obs)
            counts["invoice_documents"] = _write_rows(run_dir, "invoice_documents", docs)
            counts["invoice_lines"] = _write_rows(run_dir, "invoice_lines", lines)
        if "manifest" in sources:
            (run_dir / "manifest.json").write_text(json.dumps(performance.page_manifest(s, store), indent=1, ensure_ascii=False), encoding="utf-8")
    idx = store.flush_index()
    (run_dir / "collect.json").write_text(json.dumps({"station": station, "from": k_from, "to": k_to, "sources": sources, "counts": counts, "artifacts_index": str(idx), "finished_at": now}, indent=1), encoding="utf-8")
    return counts


# tabla → (source_key del artefacto que la origina, columna de la fila con la clave de periodo)
ARTIFACT_OF = {
    "station_week_scorecard": ("performance.dsp_station_weekly_quality", "year_week"),
    "station_metrics_weekly": ("performance.dsp_weekly_supplemental_quality|performance.dsp_agg_weekly_supplemental_quality", "year_week"),
    "station_metrics_daily": ("performance.dsp_daily_supplemental_quality|performance.dsp_agg_daily_supplemental_quality", "service_date"),
    "station_reports": ("reports.file", "year_week"),
    "da_week_metrics": ("performance.da_dsp_station_weekly_performance", "year_week"),
    "work_summaries_daily": ("home.work_summaries", "service_date"),   # artefacto por día
    "worksheet_status_daily": ("harmony.work_summaries", "year_week"),
    "worksheet_routes": ("harmony.worksheets", "service_date"),
    "worksheet_items": ("harmony.worksheets", "service_date"),
    "harmony_weekly_files": ("harmony.weekly_zip", "year_week"),
    "invoices": ("invoices.getBatchDetails", "batch_id"),
    "invoice_documents": ("invoices.getInvoiceDocument", "draft_invoice_number"),
    "invoice_lines": ("invoices.getInvoiceDocument", "draft_invoice_number"),
}


def _period_contains(period_key, key):
    """¿La clave de periodo del artefacto ('2026-W46..2026-W51', '2026-12-14..2026-12-20', '2026-W50', '2026-12-21', batchId) cubre la clave de la fila?"""
    if not period_key or key is None:
        return False
    key = str(key)
    if period_key == key:
        return True
    if ".." not in period_key:
        return False
    a, b = period_key.split("..", 1)
    try:
        if "-W" in a:
            return parse_week_key(a) <= parse_week_key(key) <= parse_week_key(b)
        return a <= key[:10] <= b
    except (ValueError, AttributeError):
        return False


def _link_artifacts(table, rows, index, art_ids):
    """Rellena artifact_id en cada fila a partir del índice de artefactos (source_key + periodo) → trazabilidad fila ↔ respuesta cruda."""
    spec = ARTIFACT_OF.get(table)
    if table == "perf_rows" and index and art_ids:
        # cada fila sabe su dataset → artefacto performance.<dataset> cuyo periodo la cubre
        n = 0
        for r in rows:
            r.pop("artifact_id", None)
            key = r.get("period_key") if r.get("grain") == "week" else r.get("service_date")
            for rec in index:
                if rec["source_key"] == f"performance.{r['dataset']}" and rec.get("outcome") in ("ok", "empty") and rec["sha256"] in art_ids and rec.get("station") in (None, r.get("station")) and _period_contains(rec.get("period_key"), key):
                    r["artifact_id"] = art_ids[rec["sha256"]]; n += 1; break
        return n
    if not spec or not index or not art_ids:
        for r in rows:
            r.pop("artifact_id", None)
        return 0
    source_key, col = spec
    keys = set(source_key.split("|"))
    cands = [rec for rec in index if rec["source_key"] in keys and rec.get("outcome") in ("ok", "empty") and rec["sha256"] in art_ids]
    n = 0
    for r in rows:
        r.pop("artifact_id", None)
        for rec in cands:
            if (rec.get("station") in (None, r.get("station"))) and _period_contains(rec.get("period_key"), r.get(col)):
                r["artifact_id"] = art_ids[rec["sha256"]]
                n += 1
                break
    return n


def load_run(settings, run_dir, command="load", args=None):
    """Carga las filas jsonl de una ejecución en Supabase: registra la ejecución y los artefactos, enlaza artifact_id por hash, upsert idempotente, scorecard con histórico."""
    from .loader import Supabase
    sb = Supabase(settings.supabase_url, settings.supabase_key, rest_prefix=settings.rest_prefix)
    run_dir = Path(run_dir).expanduser()
    if not (run_dir / "rows").is_dir():
        # ruta relativa al directorio de ejecuciones (data/dspconsole/runs/<id>) o sólo el id de la ejecución
        for cand in (settings.state_dir / "runs" / run_dir.name, settings.state_dir / "runs" / str(run_dir)):
            if (cand / "rows").is_dir():
                run_dir = cand
                break
        else:
            raise SystemExit(f"ejecución no encontrada: {run_dir} (esperaba una carpeta con rows/; las ejecuciones están en {settings.state_dir / 'runs'})")
    meta = json.loads((run_dir / "collect.json").read_text(encoding="utf-8")) if (run_dir / "collect.json").exists() else {}
    run_id = sb.start_run(command, args or meta, host=socket.gethostname(), version=VERSION)
    summary = {}
    try:
        idx_path = Path(meta["artifacts_index"]) if meta.get("artifacts_index") else None
        if idx_path and not idx_path.is_file():
            idx_path = run_dir.parent.parent / "raw" / run_dir.name / "index.json"      # mismo id de ejecución bajo raw/
        index = json.loads(idx_path.read_text(encoding="utf-8")) if idx_path and idx_path.is_file() else []
        art_ids = sb.register_artifacts(run_id, index) if index else {}
        # semanas de reporting cubiertas
        if meta.get("from") and meta.get("to"):
            y0, w0 = parse_week_key(meta["from"]); y1, w1 = parse_week_key(meta["to"])
            sb.rpc("fill_weeks", {"from_date": iso(week_range(y0, w0)[0]), "to_date": iso(week_range(y1, w1)[1] + dt.timedelta(days=7))})
        order = ["station_metrics_weekly", "station_metrics_daily", "station_week_scorecard", "da_week_metrics", "perf_rows", "station_reports", "work_summaries_daily", "operational_snapshots",
                 "worksheet_status_daily", "worksheet_routes", "worksheet_route_executions", "worksheet_items", "harmony_weekly_files", "invoices", "invoice_status_observations", "invoice_documents", "invoice_lines"]
        for table in order:
            p = run_dir / "rows" / f"{table}.jsonl"
            if not p.exists():
                continue
            rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
            linked = _link_artifacts(table, rows, index, art_ids)
            if linked:
                summary[f"{table}.linked"] = linked
            if table == "station_week_scorecard":
                res = {}
                for r in rows:
                    out = sb.rpc("upsert_scorecard", {"p": r})
                    res[out] = res.get(out, 0) + 1
                summary[table] = res
            elif table == "station_reports":
                up = 0
                for r in rows:
                    lp = r.pop("local_path", None)
                    if lp and Path(lp).is_file() and r.get("sha256"):
                        r["storage_path"] = sb.upload("dsp-raw", f"reports/{r['station']}/{r['year_week']}/{reports.safe_name(r['name'])}", Path(lp).read_bytes(), r.get("content_type") or "application/octet-stream")
                        up += 1
                summary[table] = sb.upsert(table, rows)
                summary["station_reports.uploaded"] = up
            else:
                summary[table] = sb.upsert(table, rows)
                if table == "perf_rows":
                    summary["perf_rows.pruned_groups"] = sb.prune_perf_rows(rows)      # filas obsoletas de los periodos recargados
        sb.finish_run(run_id, "succeeded", summary)
    except Exception as e:  # noqa: BLE001
        sb.finish_run(run_id, "failed", summary, error=str(e)[:800])
        raise
    return run_id, summary


def cmd_backfill(settings, args):
    sources = [x.strip() for x in args.sources.split(",")] if args.sources else [x for x in ALL_SOURCES if x != "manifest"]
    run_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S") + f"-backfill-{args.station}"
    store = ArtifactStore(settings.raw_dir, run_id)
    run_dir = _run_dir(settings, run_id)
    try:
        counts = collect(settings, args.station, args.frm, args.to, sources, run_id, store, run_dir, with_pdf=not args.no_pdf)
    except NeedsLogin as e:
        store.flush_index()
        (run_dir / "collect.json").write_text(json.dumps({"status": "needs_login", "error": str(e)}), encoding="utf-8")
        print("NEEDS_LOGIN:", e, "\n→ ejecute `dspc login` en el Mac y repita el comando.")
        return 3
    print("recogido:", json.dumps(counts))
    if args.dry_run:
        print("dry-run: filas en", run_dir / "rows", "— cargue con `dspc load --run", run_dir, "`")
        return 0
    rid, summary = load_run(settings, run_dir, "backfill", vars(args))
    print("cargado en Supabase, run", rid, json.dumps(summary))
    return 0


def cmd_sync(settings, args):
    today = today_local()
    k_to = week_key(today)
    k_from = week_key(today - dt.timedelta(days=7 * (args.weeks - 1)))
    args.frm, args.to, args.sources, args.dry_run, args.no_pdf = k_from, k_to, args.sources, args.dry_run, False
    return cmd_backfill(settings, args)


def cmd_load(settings, args):
    rid, summary = load_run(settings, args.run, "load", {"run": str(args.run)})
    print("run", rid, json.dumps(summary))


def cmd_reconcile(settings, args):
    """Compara el origen (lectura fresca), Supabase y los puntos de control documentados para una semana."""
    from .loader import Supabase
    st = _station_info(settings, args.station)
    sb = Supabase(settings.supabase_url, settings.supabase_key, rest_prefix=settings.rest_prefix)
    run_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-reconcile"
    store = ArtifactStore(settings.raw_dir, run_id)
    report = {"station": args.station, "week": args.week, "checks": []}
    with ConsoleSession(settings) as s:
        s.require_login()
        data = performance.fetch_weekly(s, store, args.station, settings.dsp_code, args.week, args.week, datasets=["dsp_station_weekly_quality", "dsp_weekly_supplemental_quality"])
    src_sc = {r["data_date"]: r for r in data["dsp_station_weekly_quality"]}
    src_wk = {r["data_date"]: r for r in data["dsp_weekly_supplemental_quality"]}
    db_sc = sb.select("station_week_scorecard", {"station": f"eq.{args.station}", "year_week": f"eq.{args.week}"})
    db_wk = sb.select("station_metrics_weekly", {"station": f"eq.{args.station}", "year_week": f"eq.{args.week}"})
    def chk(name, a, b):
        report["checks"].append({"check": name, "source": a, "supabase": b, "ok": a == b})
    sc = src_sc.get(args.week); dsc = db_sc[0] if db_sc else None
    chk("scorecard present", bool(sc), bool(dsc) and dsc.get("availability") == "published")
    if sc and dsc:
        chk("overall score", float(sc["dsp_metric"]), float(dsc["overall_score"])); chk("dcr", float(sc["dcr_metric"]), float(dsc["dcr"])); chk("cc", float(sc["cc_metric"]), float(dsc["cc"]))
    wk = src_wk.get(args.week); dwk = db_wk[0] if db_wk else None
    if wk and dwk:
        chk("dispatched", int(wk["dispatched"]), dwk["dispatched"]); chk("delivered", int(wk["delivered"]), dwk["delivered"]); chk("dnr", int(wk["dnr"]), dwk["dnr"])
    if args.checkpoints:
        cps = json.loads(Path(args.checkpoints).read_text(encoding="utf-8"))
        for cp in cps:
            if cp.get("station") == args.station and cp.get("week") == args.week:
                for k, v in cp.get("expect", {}).items():
                    got = (dsc or {}).get(k, (dwk or {}).get(k))
                    report["checks"].append({"check": f"checkpoint {k}", "expected": v, "supabase": got, "ok": got == v or (isinstance(v, (int, float)) and got is not None and abs(float(got) - float(v)) < 1e-6)})
    store.flush_index()
    print(json.dumps(report, indent=1, ensure_ascii=False, default=str))
    return 0 if all(c["ok"] for c in report["checks"]) else 1


def main(argv=None):
    ap = argparse.ArgumentParser(prog="dspc", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--env", help="ruta del .env (por defecto dsp-console-collector/.env)")
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("login"); p.add_argument("--sync", action="store_true", help="tras el login, sincronizar las estaciones monitorizadas"); p.add_argument("--weeks", type=int, default=3); p.add_argument("--wait", type=int, default=10)
    sub.add_parser("check")
    p = sub.add_parser("discover"); p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("backfill"); p.add_argument("--station", required=True); p.add_argument("--from", dest="frm", required=True); p.add_argument("--to", required=True)
    p.add_argument("--sources", help=",".join(ALL_SOURCES)); p.add_argument("--dry-run", action="store_true"); p.add_argument("--no-pdf", action="store_true")
    p = sub.add_parser("sync"); p.add_argument("--station", required=True); p.add_argument("--weeks", type=int, default=3); p.add_argument("--sources"); p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("load"); p.add_argument("--run", required=True)
    p = sub.add_parser("reconcile"); p.add_argument("--station", required=True); p.add_argument("--week", required=True); p.add_argument("--checkpoints")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="[%(asctime)s] %(levelname)s %(message)s", datefmt="%H:%M:%S")
    from .config import load_env
    settings = Settings(load_env(args.env))
    fn = {"login": cmd_login, "check": cmd_check, "discover": cmd_discover, "backfill": cmd_backfill, "sync": cmd_sync, "load": cmd_load, "reconcile": cmd_reconcile}[args.cmd]
    rc = fn(settings, args)
    sys.exit(rc or 0)
