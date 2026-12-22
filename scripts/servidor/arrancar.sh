#!/usr/bin/env bash
# Primera puesta en marcha del Laboratorio en el servidor propio (17/12/2026). Se lanza una vez, como el usuario
# laboratorio, después de instalar el programa (pasos 6 a 8 de docs/servidor.md). Tarda: puede pasar de una hora.
#   nohup scripts/servidor/arrancar.sh > ~/arranque.log 2>&1 &
set -uo pipefail
D="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$D"
if [ -f "$HOME/.claves_laboratorio" ]; then set -a; . "$HOME/.claves_laboratorio"; set +a; fi
export LAB_WEB=1 LAB_WEB_DIR="${LAB_WEB_DIR:-/var/www/laboratorio}"
. "$D/.venv/bin/activate"
mkdir -p registro data/web
paso() { echo; echo "=== $(date '+%F %T') · $*"; }

git config user.name >/dev/null || git config user.name "Servidor del Laboratorio"
git config user.email >/dev/null || git config user.email "servidor@laboratorio.invalid"

paso "Bases de datos desde la memoria del repositorio y partidos nuevos (Primera)"
python -m futbol ingest || exit 1
paso "Lo mismo para Segunda"
python -m futbol --liga 2 ingest || exit 1
paso "Narración y cifras de jugadores"
python -m futbol jugadas --desde 2026-27; python -m futbol --liga 2 jugadas --desde 2026-27
paso "Páginas: Primera, Segunda, Quiniela, Liga F y Portada"
python -m futbol report && python -m futbol --liga 2 report && python -m futbol quiniela-panel \
  && python -m futbol ligaf && python -m futbol quien-es && python -m futbol portada || exit 1
paso "Comprobaciones"
python -m futbol comprobar || true
paso "Copiar la web a $LAB_WEB_DIR"
python -m futbol publicar-web || exit 1
paso "Hecho. La web ya está en $LAB_WEB_DIR. Siguiente: el dominio (paso 10) y las tareas (paso 11)."
