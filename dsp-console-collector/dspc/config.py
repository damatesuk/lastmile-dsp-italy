# -*- coding: utf-8 -*-
"""Configuración del colector DSP Console: rutas, .env, calendario Amazon (dom–sáb, Europe/Rome)."""
import datetime as dt
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent          # dsp-console-collector/
REPO = ROOT.parent                                      # lastmile-dsp-italy/
TZ = ZoneInfo("Europe/Rome")
BASE_URL = "https://logistics.amazon.it"
VERSION = "0.1.0"


def load_env(path=None):
    """Carga .env (clave=valor) sin imprimirlo. Las credenciales nunca se registran ni se devuelven al cliente."""
    env = {}
    p = Path(path or os.environ.get("DSPC_ENV") or ROOT / ".env")
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            env[k.strip()] = v.strip().strip('"').strip("'")
    env.update({k: v for k, v in os.environ.items() if k.startswith(("DSPC_", "SUPABASE_"))})
    return env


class Settings:
    def __init__(self, env=None):
        env = env if env is not None else load_env()
        self.env = env
        self.profile_dir = Path(env.get("DSPC_PROFILE_DIR") or Path.home() / ".dspc-profile").expanduser()
        self.raw_dir = Path(env.get("DSPC_RAW_DIR") or REPO / "data" / "dspconsole" / "raw").expanduser()
        self.state_dir = Path(env.get("DSPC_STATE_DIR") or REPO / "data" / "dspconsole").expanduser()
        self.supabase_url = env.get("SUPABASE_URL", "").rstrip("/")
        self.supabase_key = env.get("SUPABASE_SERVICE_KEY", "")
        self.rest_prefix = env.get("SUPABASE_REST_PREFIX", "/rest/v1")      # "" para un PostgREST local
        self.dsp_code = env.get("DSPC_DSP_CODE", "LSRL")
        self.company_totals = env.get("DSPC_COMPANY_TOTALS", "1") != "0"       # también station=ALL (totales de la empresa) en weekly/daily
        self.console_program = env.get("DSPC_PROGRAM", "").strip() or None          # programa de reporting de la consola (AMZL por defecto para FLEXPRESS)
        self.monitored_stations = [x.strip().upper() for x in env.get("DSPC_STATIONS", "DIT8").split(",") if x.strip()]   # estaciones activas en el dashboard
        self.dsp_id = env.get("DSPC_DSP_ID", "")                       # companyId (uuid)
        self.provider_id = env.get("DSPC_PROVIDER_ID", "")             # amzn1.flex.provider.v1.…
        self.headless = env.get("DSPC_HEADLESS", "1") != "0"
        self.timeout_ms = int(env.get("DSPC_TIMEOUT_MS", "45000"))
        self.stations_file = self.state_dir / "stations.json"
        self.state_file = Path(env.get("DSPC_STATE_FILE") or self.state_dir / "state.json").expanduser()   # cookies exportadas (gitignored)

    def stations(self):
        """Registro de estaciones descubierto (code → {service_area_id, region_id, …})."""
        if self.stations_file.exists():
            return json.loads(self.stations_file.read_text(encoding="utf-8"))
        return {}


# ── Calendario Amazon: semana dom–sáb; W1 = semana que contiene el 1 de enero (misma regla que el dashboard) ──
def week1_sunday(year):
    jan1 = dt.date(year, 1, 1)
    return jan1 - dt.timedelta(days=(jan1.weekday() + 1) % 7)


def week_of(d):
    """(year, week) Amazon para una fecha local."""
    sun = d - dt.timedelta(days=(d.weekday() + 1) % 7)
    y = sun.year
    if week1_sunday(y + 1) <= sun:
        y += 1
    elif week1_sunday(y) > sun:
        y -= 1
    return y, (sun - week1_sunday(y)).days // 7 + 1


def week_key(d):
    y, w = week_of(d)
    return f"{y}-W{w}"


def parse_week_key(k):
    y, w = k.split("-W")
    return int(y), int(w)


def week_sunday(year, week):
    return week1_sunday(year) + dt.timedelta(days=7 * (week - 1))


def week_range(year, week):
    s = week_sunday(year, week)
    return s, s + dt.timedelta(days=6)


def weeks_between(k_from, k_to):
    """Lista de claves 'YYYY-Wn' de k_from a k_to inclusive (cruza el año)."""
    y, w = parse_week_key(k_from)
    y2, w2 = parse_week_key(k_to)
    out = []
    d = week_sunday(y, w)
    end = week_sunday(y2, w2)
    while d <= end:
        out.append(week_key(d))
        d += dt.timedelta(days=7)
    return out


def chunks(seq, n):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def today_local():
    return dt.datetime.now(TZ).date()


def iso(d):
    return d.isoformat()
