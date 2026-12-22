#!/bin/bash
# Instalación en un Mac (MacBook o Mac mini) del colector del DSP Console y de su tarea diaria (launchd).
# Idempotente: se puede volver a ejecutar. No imprime secretos. Uso:  bash setup_mac.sh [HH:MM]   (hora local de la tarea, por defecto 08:15)
set -eu
cd "$(dirname "$0")"
ROOT="$(pwd)"
HOUR="${1:-08:15}"
LABEL="com.otl.dspc-daily"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

say_() { printf '\n▶ %s\n' "$*"; }

# 1) Python ≥ 3.11 (Homebrew python@3.12 si el del sistema es más antiguo)
say_ "Python"
PY=""
for cand in python3.13 python3.12 python3.11 python3; do
  if command -v "$cand" >/dev/null 2>&1; then
    v="$("$cand" -c 'import sys; print(sys.version_info[0]*100+sys.version_info[1])')"
    if [ "$v" -ge 311 ]; then PY="$cand"; break; fi
  fi
done
if [ -z "$PY" ]; then
  if command -v brew >/dev/null 2>&1; then
    echo "No hay Python ≥ 3.11: instalando python@3.12 con Homebrew…"; brew install python@3.12; PY="$(brew --prefix)/bin/python3.12"
  else
    echo "Falta Python ≥ 3.11 y no hay Homebrew. Instale Homebrew (https://brew.sh) o Python desde python.org y vuelva a ejecutar."; exit 2
  fi
fi
echo "usando $($PY --version) ($PY)"

# 2) Entorno virtual + dependencias + Chromium de Playwright
say_ "Entorno virtual y dependencias"
[ -d .venv ] || "$PY" -m venv .venv
. .venv/bin/activate
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt
python -m playwright install chromium

# 3) .env (nunca se imprime)
say_ "Configuración (.env)"
if [ ! -f .env ]; then
  cp .env.example .env
  chmod 600 .env
  echo "Se ha creado .env a partir de .env.example — rellene SUPABASE_URL, SUPABASE_SERVICE_KEY, DSPC_DSP_ID, DSPC_PROVIDER_ID y DSPC_STATIONS:"
  echo "    open -e $ROOT/.env"
  echo "y vuelva a ejecutar este script cuando esté guardado."
  exit 0
fi
chmod 600 .env
missing=0
for k in SUPABASE_URL SUPABASE_SERVICE_KEY DSPC_DSP_ID DSPC_PROVIDER_ID; do
  if ! grep -Eq "^$k=.+" .env || grep -Eq "^$k=<" .env; then echo "  falta $k en .env"; missing=1; fi
done
[ "$missing" -eq 0 ] || { echo "Complete .env y vuelva a ejecutar."; exit 2; }
echo ".env completo"

# 4) Sesión del DSP Console (inicio de sesión interactivo con MFA, sólo la primera vez o cuando caduque)
say_ "Sesión del DSP Console"
if python dspc.py check >/dev/null 2>&1; then
  echo "sesión: OK"
else
  echo "No hay sesión válida. Se abre una ventana de Chromium: inicie sesión en logistics.amazon.it (correo, contraseña, MFA)."
  python dspc.py login
  python dspc.py check
fi

# 5) Tarea diaria (launchd, usuario actual). El plist se genera desde la plantilla con las rutas de este Mac.
say_ "Tarea diaria ($LABEL a las $HOUR)"
mkdir -p "$HOME/Library/LaunchAgents" logs
H="${HOUR%%:*}"; M="${HOUR##*:}"
sed -e "s|__ROOT__|$ROOT|g" -e "s|__HOME__|$HOME|g" -e "s|__HOUR__|$((10#$H))|g" -e "s|__MINUTE__|$((10#$M))|g" com.otl.dspc-daily.plist.template > "$PLIST"
launchctl bootout "gui/$(id -u)" "$PLIST" >/dev/null 2>&1 || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
launchctl enable "gui/$(id -u)/$LABEL"
echo "instalada: $PLIST"
launchctl print "gui/$(id -u)/$LABEL" 2>/dev/null | grep -E "state|last exit" | sed 's/^/  /' || true

say_ "Comprobación inicial (estaciones, manifiesto)"
python dspc.py discover
echo
echo "Listo. Prueba manual ahora:   cd $ROOT && . .venv/bin/activate && bash daily_dspc.sh && tail -20 logs/dspc_$(date +%Y-%m-%d).log"
echo "Ejecutar la tarea a mano:     launchctl kickstart -k gui/$(id -u)/$LABEL"
echo "Quitar la tarea:              launchctl bootout gui/$(id -u) $PLIST"
