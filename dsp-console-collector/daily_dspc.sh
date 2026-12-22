#!/bin/bash
# Sincronización diaria del DSP Console (DIT8): comprueba la sesión y carga las últimas semanas + facturas abiertas + instantáneas.
set -u
cd "$(dirname "$0")"
mkdir -p logs
LOG="logs/dspc_$(date +%Y-%m-%d).log"
exec >> "$LOG" 2>&1
echo "══════ $(date '+%d/%m/%Y %H:%M:%S') — inicio ══════"
. .venv/bin/activate
python dspc.py check; rc=$?
if [ $rc -ne 0 ]; then echo "NEEDS_LOGIN — ejecute: cd $(pwd) && . .venv/bin/activate && python dspc.py login"; exit 3; fi
python dspc.py sync --station "${DSPC_STATION:-DIT8}" --weeks "${DSPC_WEEKS:-3}"; rc=$?
echo "══════ $(date '+%H:%M:%S') — fin (rc=$rc) ══════"
exit $rc
