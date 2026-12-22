# -*- coding: utf-8 -*-
"""Carga en Supabase (PostgREST, esquema `dsp`) con la clave de servicio — sólo desde el Mac; claves idempotentes y hash de contenido."""
import datetime as dt
import json
import logging
import ssl
import urllib.error
import urllib.request

log = logging.getLogger("dspc.loader")
RETRIES = 4
BATCH = 400

# tabla → columnas de conflicto (clave idempotente)
KEYS = {
    "stations": "code", "reporting_weeks": "year_week", "metric_manifest": "metric_key",
    "source_artifacts": "id", "import_runs": "id",
    "station_metrics_daily": "station,service_date", "station_metrics_weekly": "station,year_week",
    "da_week_metrics": "station,year_week,transporter_id",
    "work_summaries_daily": "station,service_date", "operational_snapshots": "station,source_key,observed_at",
    "worksheet_status_daily": "station,service_date,provider_id", "worksheet_routes": "work_order_id",
    "worksheet_route_executions": "work_order_id,executing_provider_id", "harmony_weekly_files": "station,week_sunday,member,line_no",
    "worksheet_items": "station,service_date,worksheet_id,item_type,service_type_id",
    "perf_rows": "station,dataset,period_key,row_key",
    "station_reports": "station,year_week,dataset,name",
    "invoices": "batch_id", "invoice_status_observations": "batch_id,observed_at", "invoice_documents": "batch_id,draft_invoice_number",
    "invoice_lines": "batch_id,draft_invoice_number,section,line_no",
}


class SupabaseError(Exception):
    pass


class Supabase:
    def __init__(self, url, service_key, schema="dsp", rest_prefix="/rest/v1"):
        if not url or not service_key:
            raise SupabaseError("SUPABASE_URL / SUPABASE_SERVICE_KEY no configurados en .env")
        self.url = url.rstrip("/") + (rest_prefix or "")     # Supabase: /rest/v1; PostgREST local: ""
        self.key = service_key
        self.schema = schema
        self.ctx = ssl.create_default_context()

    def _req(self, method, path, body=None, headers=None, params=None, attempt=0):
        url = f"{self.url}/{path}"
        if params:
            from urllib.parse import urlencode
            url += "?" + urlencode(params)
        h = {"apikey": self.key, "Authorization": f"Bearer {self.key}", "Content-Type": "application/json",
             "Accept-Profile": self.schema, "Content-Profile": self.schema}
        if headers:
            h.update(headers)
        data = json.dumps(body, default=str).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=120, context=self.ctx) as r:
                txt = r.read().decode("utf-8")
                return json.loads(txt) if txt.strip() else None
        except urllib.error.HTTPError as e:
            raise SupabaseError(f"{method} {path} → HTTP {e.code}: {e.read().decode('utf-8', 'ignore')[:400]}") from e
        except (ssl.SSLError, ConnectionError, TimeoutError, urllib.error.URLError, http.client.HTTPException) as e:
            # fallo transitorio de red/TLS (p. ej. SSLV3_ALERT_BAD_RECORD_MAC a mitad de carga): las cargas son idempotentes → reintento
            if attempt >= RETRIES - 1:
                raise SupabaseError(f"{method} {path} → red/TLS tras {RETRIES} intentos: {e}") from e
            time.sleep(2.0 * (attempt + 1))
            return self._req(method, path, body, headers, params, attempt=attempt + 1)

    def upsert(self, table, rows, on_conflict=None, ignore_duplicates=False):
        if not rows:
            return 0
        oc = on_conflict or KEYS.get(table)
        if oc:
            # PostgREST/Postgres rechazan dos filas con la misma clave en un mismo lote («cannot affect row a second time»): se conserva la última
            kcols = [c.strip() for c in oc.split(",")]
            dedup = {}
            for r in rows:
                dedup[tuple(str(r.get(c)) for c in kcols)] = r
            rows = list(dedup.values())
        n = 0
        for i in range(0, len(rows), BATCH):
            chunk = rows[i:i + BATCH]
            keys = sorted({k for r in chunk for k in r})          # PostgREST exige las mismas claves en todos los objetos del lote
            chunk = [{k: r.get(k) for k in keys} for r in chunk]
            self._req("POST", table, chunk, headers={"Prefer": f"resolution={'ignore' if ignore_duplicates else 'merge'}-duplicates,return=minimal"},
                      params={"on_conflict": oc} if oc else None)
            n += len(chunk)
        return n

    def insert(self, table, rows, returning=False):
        if not rows:
            return [] if returning else 0
        out = self._req("POST", table, rows, headers={"Prefer": "return=representation" if returning else "return=minimal"})
        return out if returning else len(rows)

    def update(self, table, match: dict, values: dict):
        params = {k: f"eq.{v}" for k, v in match.items()}
        return self._req("PATCH", table, values, headers={"Prefer": "return=minimal"}, params=params)

    def delete(self, table, params: dict):
        """DELETE con filtros PostgREST (p. ej. {"station": "eq.DIT8", "retrieved_at": "lt.2026-…"}); exige al menos un filtro."""
        if not params:
            raise ValueError("delete sin filtros")
        return self._req("DELETE", table, headers={"Prefer": "return=minimal"}, params=params)

    def prune_perf_rows(self, rows):
        """Semántica de instantánea para dsp.perf_rows: tras cargar un periodo (estación, conjunto, period_key), las filas de ese
        periodo que la consola ya no devuelve (recogidas en una ejecución anterior) se eliminan. Necesario para los conjuntos a
        nivel de paquete (da_*_rts_deep_dive: una fila por tracking_id) y para conductores que desaparecen de un periodo."""
        groups = {}
        for r in rows:
            if not r.get("retrieved_at"):
                continue
            g = groups.setdefault((r["station"], r["dataset"]), {"periods": set(), "min_retrieved": r["retrieved_at"]})
            g["periods"].add(r["period_key"])
            g["min_retrieved"] = min(g["min_retrieved"], r["retrieved_at"])
        pruned = 0
        for (station, dataset), g in groups.items():
            periods = sorted(g["periods"])
            for i in range(0, len(periods), 50):
                chunk = ",".join(f'"{p}"' for p in periods[i:i + 50])
                self.delete("perf_rows", {"station": f"eq.{station}", "dataset": f"eq.{dataset}", "period_key": f"in.({chunk})",
                                          "retrieved_at": f"lt.{g['min_retrieved']}"})
                pruned += 1
        return pruned

    def upload(self, bucket, object_path, data: bytes, content_type="application/octet-stream"):
        """Sube (o reemplaza) un objeto en Storage con la clave de servicio: POST /storage/v1/object/<bucket>/<path> (x-upsert)."""
        url = self.url.rsplit("/rest/v1", 1)[0].rstrip("/") + f"/storage/v1/object/{bucket}/{object_path}"
        req = urllib.request.Request(url, data=data, method="POST",
                                     headers={"apikey": self.key, "Authorization": f"Bearer {self.key}", "Content-Type": content_type, "x-upsert": "true"})
        for attempt in range(RETRIES):
            try:
                with urllib.request.urlopen(req, timeout=120, context=self.ctx) as r:
                    r.read()
                return f"{bucket}/{object_path}"
            except urllib.error.HTTPError as e:
                raise SupabaseError(f"upload {object_path} → HTTP {e.code}: {e.read().decode('utf-8', 'ignore')[:300]}") from e
            except (ssl.SSLError, ConnectionError, TimeoutError, urllib.error.URLError, http.client.HTTPException) as e:
                if attempt >= RETRIES - 1:
                    raise SupabaseError(f"upload {object_path} → red/TLS tras {RETRIES} intentos: {e}") from e
                time.sleep(2.0 * (attempt + 1))

    def select(self, table, params=None):
        return self._req("GET", table, params=params) or []

    def rpc(self, fn, args):
        return self._req("POST", f"rpc/{fn}", args)

    # ── ejecuciones ──
    def start_run(self, command, args, host=None, version=None):
        row = self.insert("import_runs", [{"command": command, "args": args, "host": host, "collector_version": version}], returning=True)
        return row[0]["id"]

    def finish_run(self, run_id, status, summary=None, error=None):
        self.update("import_runs", {"id": run_id}, {"finished_at": dt.datetime.now(dt.timezone.utc).isoformat(), "status": status, "summary": summary or {}, "error": error})

    def register_artifacts(self, run_id, index):
        rows = []
        for rec in index:
            rows.append({"run_id": run_id, "source_key": rec["source_key"], "station": rec["station"], "period_kind": rec["period_kind"], "period_key": rec["period_key"],
                         "request": rec["request"], "http_status": rec["http_status"], "content_type": rec.get("content_type"), "byte_size": rec["byte_size"], "sha256": rec["sha256"],
                         "storage_path": rec.get("storage_path"), "row_count": rec.get("row_count"), "retrieved_at": rec["retrieved_at"], "outcome": rec["outcome"], "note": rec.get("note")})
        out = self.insert("source_artifacts", rows, returning=True) if rows else []
        return {r["sha256"]: r["id"] for r in out}
