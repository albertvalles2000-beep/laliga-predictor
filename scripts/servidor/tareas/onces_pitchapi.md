Recogida diaria de los onces probables de PitchAPI para la prueba hacia delante E8 (aprobada por el usuario el 13/12/2026). Es una tarea corta: no toques nada más del proyecto.
1. Si la fecha de hoy es posterior al 2027-02-01, la recogida ha terminado: no hagas nada y responde en una línea que hay que quitar esta tarea del cron del servidor (scripts/servidor/tareas.sh).
2. Ejecuta: `python -I docs/experimentos/e8/recolector.py --ligas 1 --salida data/onces_pitchapi`. Si para con 401/403 o PitchAPI no responde, no insistas: responde en una línea con el error y no hagas commit.
3. Commit solo de `data/onces_pitchapi/` (`git add data/onces_pitchapi`) con el mensaje «E8: onces probables de PitchAPI del <fecha>» y push.
4. Responde en una línea: cuántos partidos por jugar y cuántos oficiales nuevos guardó.
