#!/usr/bin/env bash
# Programa las tareas del Laboratorio en el cron del usuario laboratorio (17/12/2026).
#   scripts/servidor/tareas.sh           todas las tareas (cuando el servidor ya trabaja solo)
#   scripts/servidor/tareas.sh --prueba  solo el refresco, sin commits ni push (mientras siguen las de claude.ai)
#   scripts/servidor/tareas.sh --quitar  quita todas
# Las horas son de Madrid: el servidor tiene que estar en esa zona (timedatectl set-timezone Europe/Madrid).
set -euo pipefail
D="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
T="$D/scripts/servidor/tarea.sh"
chmod +x "$T" "$D/scripts/servidor/reloj.py" 2>/dev/null || true
MARCA="# --- El Laboratorio ---"
ACTUAL="$(crontab -l 2>/dev/null | sed "/^$MARCA/,/^# --- fin ---/d" || true)"

case "${1:-}" in
  --quitar)
    printf '%s\n' "$ACTUAL" | crontab -
    echo "Tareas del Laboratorio quitadas del cron."; exit 0 ;;
  --prueba)
    BLOQUE="$MARCA
SHELL=/bin/bash
37 13,21 * * * LAB_PRUEBA=1 $T refresco
# --- fin ---" ;;
  "")
    BLOQUE="$MARCA
SHELL=/bin/bash
# Actualización (previas, recap, bajas): lunes y jueves
42 9 * * 1,4 $T actualizar
# Quiniela y previas de Segunda: viernes
33 9 * * 5 $T quiniela_segunda
# Refresco: martes a jueves por la noche; viernes a lunes tres veces
37 21 * * 2,3,4 $T refresco
37 13,17,21 * * 5,6,0,1 $T refresco
# Post partido (crónicas)
13 18 * * 6,0 $T post_partido
13 23 * * 5,6,0,1 $T post_partido
# Sanciones del Comité y árbitros: miércoles
41 19 * * 3 $T sanciones
# Resumen semanal: lunes
47 11 * * 1 $T resumen_semanal
# Onces probables de PitchAPI (prueba E8, hasta el 1/2/2027)
43 11 * * * $T onces_pitchapi
# Reloj: prepartidos 50 minutos antes de cada turno y resultados 115 minutos después
*/5 * * * * cd $D && $D/.venv/bin/python scripts/servidor/reloj.py >> $D/registro/reloj.log 2>&1
# --- fin ---" ;;
  *) echo "Uso: tareas.sh [--prueba|--quitar]"; exit 1 ;;
esac

mkdir -p "$D/registro"
printf '%s\n%s\n' "$ACTUAL" "$BLOQUE" | sed '/^$/N;/^\n$/D' | crontab -
echo "Programado. Así queda el cron:"; crontab -l
