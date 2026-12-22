#!/bin/bash
# Sincronización diaria del DSP Console: comprueba la sesión y carga las últimas semanas (+ facturas abiertas + instantáneas del día)
# para cada estación de DSPC_STATIONS (.env; por defecto DIT8). Pensado para launchd (com.otl.dspc-daily) en cualquier Mac.
set -u
cd "$(dirname "$0")"
mkdir -p logs
LOG="logs/dspc_$(date +%Y-%m-%d).log"
exec >> "$LOG" 2>&1
echo "══════ $(date '+%d/%m/%Y %H:%M:%S') — inicio ($(hostname -s)) ══════"
. .venv/bin/activate
STATIONS="$(grep -E '^DSPC_STATIONS=' .env 2>/dev/null | cut -d= -f2- | tr -d '"'"'"' ')"
STATIONS="${DSPC_STATION:-${STATIONS:-DIT8}}"
WEEKS="${DSPC_WEEKS:-3}"
notify() { command -v osascript >/dev/null 2>&1 && osascript -e "display notification \"$1\" with title \"DSP Console\"" >/dev/null 2>&1 || true; }
python dspc.py check; rc=$?
if [ $rc -ne 0 ]; then
  echo "NEEDS_LOGIN — ejecute: cd $(pwd) && . .venv/bin/activate && python dspc.py login"
  notify "Sesión caducada: ejecute 'python dspc.py login' en $(hostname -s)"
  exit 3
fi
rc=0
for st in ${STATIONS//,/ }; do
  echo "── $st ──"
  python dspc.py sync --station "$st" --weeks "$WEEKS" || rc=$?
done
[ $rc -eq 0 ] || notify "Sync con errores (rc=$rc) — ver logs/$(basename "$LOG")"
# limpieza de registros antiguos (> 60 días)
find logs -name 'dspc_*.log' -mtime +60 -delete 2>/dev/null
echo "══════ $(date '+%H:%M:%S') — fin (rc=$rc) ══════"
exit $rc
