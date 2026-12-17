#!/usr/bin/env bash
# Lanza una tarea del Laboratorio en el servidor propio con Claude Code (17/12/2026).
#   scripts/servidor/tarea.sh <nombre>            nombre = un fichero de scripts/servidor/tareas/<nombre>.md
#   scripts/servidor/tarea.sh prepartido <inicio> (lo lanza el reloj, 50 minutos antes)
#   scripts/servidor/tarea.sh resultado <inicio>  (lo lanza el reloj, 115 minutos después)
# Lee las claves de ~/.claves_laboratorio, se pone al día con GitHub, le da a Claude Code las órdenes de la tarea y
# guarda lo que responde en registro/. Dos tareas no trabajan a la vez: la segunda espera su turno.
set -uo pipefail

D="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$D" || exit 1
NOMBRE="${1:?Falta el nombre de la tarea}"
INICIO="${2:-}"
mkdir -p registro
SELLO="$(date +%Y-%m-%d_%H%M)"
LOG="registro/${SELLO}_${NOMBRE}.log"

# Claves y datos del titular (solo los lee este proceso; nunca se imprimen)
if [ -f "$HOME/.claves_laboratorio" ]; then set -a; . "$HOME/.claves_laboratorio"; set +a; fi
export LAB_WEB=1
export LAB_WEB_DIR="${LAB_WEB_DIR:-/var/www/laboratorio}"
export PATH="$HOME/.local/bin:$PATH"
. "$D/.venv/bin/activate"

# Turno: los prepartidos esperan como mucho 20 minutos (después ya no sirven); el resto, hasta tres horas
ESPERA=10800
[ "$NOMBRE" = "prepartido" ] && ESPERA=1200
exec 9>"$D/registro/.turno.lock"
if ! flock -w "$ESPERA" 9; then
  echo "$(date '+%F %T') $NOMBRE $INICIO: otra tarea seguía trabajando y no dio tiempo" >> registro/saltadas.log
  exit 0
fi

git pull -q --rebase --autostash origin main >> "$LOG" 2>&1 || echo "Aviso: git pull falló" >> "$LOG"

case "$NOMBRE" in
  prepartido) ORDEN="$(python -c "from futbol import prepartidos as P; print(P.texto_tarea('$INICIO'))")" ;;
  resultado)  ORDEN="$(python -c "from futbol import prepartidos as P; print(P.texto_resultado('$INICIO'))")" ;;
  *) F="scripts/servidor/tareas/$NOMBRE.md"
     [ -f "$F" ] || { echo "No existe $F" >> "$LOG"; exit 1; }
     ORDEN="$(cat "$F")" ;;
esac

PRUEBA=""
if [ "${LAB_PRUEBA:-0}" = "1" ]; then
  PRUEBA="MODO PRUEBA: no hagas git commit ni git push (las tareas de claude.ai siguen trabajando a la vez). Publica en la web del servidor igualmente."
fi

PREAMBULO="Estás en el SERVIDOR PROPIO de El Laboratorio, no en claude.ai. El proyecto está en $D: ignora cualquier ruta /home/user/laliga-predictor de las órdenes y no lo vuelvas a clonar; las dependencias ya están instaladas (python es el del entorno .venv). Publicar es la skill publicar-paneles, sección «En el servidor»: compilar y \`python -m futbol publicar-web\`. Aquí no hay artifacts de claude.ai: no uses las herramientas Artifact, ArtifactData, create_trigger, delete_trigger, update_trigger, list_sessions ni archive_session (los prepartidos y resultados los lanza solo el reloj del servidor, scripts/servidor/reloj.py). Lo que el usuario apunta en las páginas internas (cuotas de bet365, quinielas, boletos) está en data/web/. Las claves están en el entorno: nunca las imprimas, las copies ni las busques. $PRUEBA Responde en español; tu respuesta se guarda en el registro del servidor.

$ORDEN"

echo "=== $(date '+%F %T') · $NOMBRE $INICIO" >> "$LOG"
SALIDA="$(mktemp)"
timeout 4h claude -p "$PREAMBULO" --permission-mode bypassPermissions --output-format json > "$SALIDA" 2>> "$LOG"
CODIGO=$?
# La respuesta va al registro y lo que costó (con clave de la API) a registro/gasto.csv, para saber el gasto real
python - "$SALIDA" "$LOG" "$NOMBRE" <<'PY'
import csv, datetime, json, os, sys
salida, log, nombre = sys.argv[1:4]
try:
    d = json.load(open(salida, encoding="utf-8"))
except (OSError, ValueError):
    d = {}
with open(log, "a", encoding="utf-8") as f:
    f.write((d.get("result") or open(salida, encoding="utf-8", errors="replace").read()) + "\n")
coste = d.get("total_cost_usd")
if coste is not None:
    ruta = os.path.join(os.path.dirname(log), "gasto.csv")
    nuevo = not os.path.exists(ruta)
    with open(ruta, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if nuevo:
            w.writerow(["fecha", "tarea", "dolares", "minutos", "turnos"])
        w.writerow([datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), nombre, round(coste, 4),
                    round((d.get("duration_ms") or 0) / 60000, 1), d.get("num_turns")])
PY
mv "$SALIDA" "registro/.ultima_salida.json"
echo "=== fin $(date '+%F %T') · código $CODIGO" >> "$LOG"

# El resumen de los lunes se deja también en la parte interna de la web
if [ "$NOMBRE" = "resumen_semanal" ] && [ -d "$LAB_WEB_DIR/interno" ]; then
  cp "$LOG" "$LAB_WEB_DIR/interno/resumen_semanal.txt"
fi

# Registros de más de 60 días, fuera
find "$D/registro" -maxdepth 1 -name '*.log' -mtime +60 -delete 2>/dev/null
exit 0
