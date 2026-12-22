# -*- coding: utf-8 -*-
"""Página «Report supplementari» (dsp_supp_reports): lista semanal de informes descargables por estación.
Dos orígenes de datos (pageConfig 22/12/2026): dsp_station_weekly_supp_reports (ConfigurableDataProvider) y
dsp_station_weekly_quicksight_reports (QuickSightReportsDataProvider); la tabla muestra name + formattedCreationDate y
el nombre enlaza a ${downloadUrl}. Se piden semana a semana (la página usa count=1) y se descarga cada fichero."""
import datetime as dt
import re
from ..artifacts import content_hash
from ..config import weeks_between
from ..parsing import week_key_from_data_date
from ..session import ApiError
from .performance import _get_set

REPORT_SETS = ["dsp_station_weekly_supp_reports", "dsp_station_weekly_quicksight_reports"]
_SAFE = re.compile(r"[^A-Za-z0-9._ ()\-]+")


def safe_name(name):
    return _SAFE.sub("_", (name or "report").strip())[:180] or "report"


def fetch_reports(sess, store, station, dsp_code, k_from, k_to, datasets=REPORT_SETS):
    """→ {dataset: [(year_week, row)]} — una llamada por semana y conjunto; los errores HTTP quedan como artefactos y no detienen la ejecución."""
    out = {ds: [] for ds in datasets}
    for wk in weeks_between(k_from, k_to):
        for ds in datasets:
            try:
                rows = _get_set(sess, store, ds, station, dsp_code, "Weekly", wk, wk)
            except ApiError:
                continue
            out[ds].extend((wk, r) for r in rows)
    return out


def download_reports(sess, store, station, by_ds, max_bytes=50 * 1024 * 1024):
    """Descarga cada fichero (downloadUrl presignada o relativa) → artefacto reports.file; devuelve {(ds, wk, name): rec}."""
    files = {}
    for ds, items in by_ds.items():
        for wk, r in items:
            url = r.get("downloadUrl") or r.get("download_url") or r.get("url")
            name = r.get("name") or r.get("fileName") or r.get("reportName")
            if not url or not name:
                continue
            ext = (name.rsplit(".", 1)[-1].lower() if "." in name else "bin")[:8]
            try:
                status, body, headers = sess.get(url, expect="bytes")
            except ApiError as e:
                files[(ds, wk, name)] = store.save("reports.file", station, "week", f"{wk}/{safe_name(name)}", {"path": url.split("?")[0], "dataset": ds, "name": name},
                                                   b"", ext=ext, http_status=e.status, outcome="error", note=str(e)[:200])
                continue
            if len(body) > max_bytes:
                body = body[:max_bytes]
            files[(ds, wk, name)] = store.save("reports.file", station, "week", f"{wk}/{safe_name(name)}", {"path": url.split("?")[0], "dataset": ds, "name": name},
                                               body, ext=ext, content_type=headers.get("content-type"), outcome="ok")
    return files


def report_rows(station, by_ds, files, retrieved_at=None):
    """→ filas de dsp.station_reports. local_path (ruta en la máquina que recoge) la usa el cargador para subir el fichero al bucket y no se persiste."""
    out = []
    for ds, items in by_ds.items():
        for wk, r in items:
            name = r.get("name") or r.get("fileName") or r.get("reportName")
            if not name:
                continue
            yw = week_key_from_data_date(r.get("data_date")) if re.fullmatch(r"\d{4}-W?\d{1,2}", str(r.get("data_date") or "")) else wk
            created = r.get("date") or r.get("creationDate") or r.get("createdAt")
            if isinstance(created, (int, float)):
                created = dt.datetime.fromtimestamp(created / (1000 if created > 1e11 else 1), tz=dt.timezone.utc).isoformat()
            rec = files.get((ds, wk, name)) or {}
            payload = {k: v for k, v in r.items() if k not in ("downloadUrl", "download_url", "url")}     # las URL presignadas caducan: no se guardan
            row = {"station": station, "year_week": yw, "dataset": ds, "name": name, "created_at": created, "created_label": r.get("formattedCreationDate"),
                   "sha256": rec.get("sha256") if rec.get("outcome") == "ok" else None, "byte_size": rec.get("byte_size") if rec.get("outcome") == "ok" else None,
                   "content_type": rec.get("content_type"), "download_status": rec.get("outcome") or "no_url",
                   "source_last_updated": r.get("last_updated_time"), "payload": payload, "content_hash": content_hash(payload),
                   "local_path": rec.get("local_path") if rec.get("outcome") == "ok" else None}
            if retrieved_at:
                row["retrieved_at"] = retrieved_at
            out.append(row)
    return out
