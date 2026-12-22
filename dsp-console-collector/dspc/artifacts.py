# -*- coding: utf-8 -*-
"""Almacén de artefactos crudos: cada respuesta de origen se guarda con su hash, parámetros y hora de descarga."""
import datetime as dt
import hashlib
import json
from pathlib import Path


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def content_hash(obj) -> str:
    """Hash estable de un objeto JSON (claves ordenadas) para detectar cambios de contenido."""
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8"))


class ArtifactStore:
    def __init__(self, raw_dir: Path, run_id: str):
        self.dir = Path(raw_dir) / run_id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.index = []

    def save(self, source_key, station, period_kind, period_key, request, body: bytes, ext="json", http_status=200,
             content_type=None, row_count=None, outcome="ok", note=None):
        safe = f"{source_key}__{station or 'ALL'}__{(period_key or 'na').replace('/', '-').replace(':', '-')}".replace(" ", "_")
        path = self.dir / f"{safe}.{ext}"
        n = 1
        while path.exists():
            n += 1
            path = self.dir / f"{safe}__{n}.{ext}"
        path.write_bytes(body)
        rec = {
            "source_key": source_key, "station": station, "period_kind": period_kind, "period_key": period_key,
            "request": request, "http_status": http_status, "content_type": content_type, "byte_size": len(body),
            "sha256": sha256(body), "local_path": str(path), "row_count": row_count,
            "retrieved_at": dt.datetime.now(dt.timezone.utc).isoformat(), "outcome": outcome, "note": note,
        }
        self.index.append(rec)
        return rec

    def flush_index(self):
        (self.dir / "index.json").write_text(json.dumps(self.index, indent=1, ensure_ascii=False), encoding="utf-8")
        return self.dir / "index.json"
