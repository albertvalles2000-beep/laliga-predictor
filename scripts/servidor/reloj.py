"""Reloj del servidor propio (17/12/2026): cron lo llama cada 5 minutos.

Hace lo que en claude.ai hacían las tareas de un solo uso «Prepartido automático …» y «Resultado automático …»:
50 minutos antes de cada turno (partidos de Primera y Segunda que empiezan a la misma hora) lanza el prepartido, y 115
minutos después del inicio, el resultado. Cada turno se lanza una sola vez: lo apunta en registro/reloj.json.
Los turnos salen de futbol/prepartidos.py, el mismo código que usan las tareas de claude.ai.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

D = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(D))

import pandas as pd  # noqa: E402

from futbol import prepartidos as P  # noqa: E402

REG = D / "registro" / "reloj.json"
VENTANA_MIN = 20     # si el servidor estuvo parado, aún se lanza hasta 20 minutos tarde (el prepartido mira la hora)


def cargar() -> dict:
    try:
        return json.loads(REG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def lanzar(tipo: str, inicio: str) -> None:
    (D / "registro").mkdir(exist_ok=True)
    with open(D / "registro" / "reloj.log", "a", encoding="utf-8") as log:
        log.write(f"{pd.Timestamp.now(tz='Europe/Madrid'):%F %T} lanza {tipo} {inicio}\n")
    subprocess.Popen([str(D / "scripts" / "servidor" / "tarea.sh"), tipo, inicio], cwd=D,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def main() -> None:
    reg = cargar()
    ahora = pd.Timestamp.now(tz="UTC")
    ventana = pd.Timedelta(minutes=VENTANA_MIN)
    # turnos que empiezan en las próximas 2 horas o empezaron en las últimas 3 (para el resultado)
    turnos: dict[str, list] = {}
    for p in P.todos(2, atras=3):
        turnos.setdefault(p["inicio"], []).append(p)
    for inicio in sorted(turnos):
        ko = pd.Timestamp(inicio)
        for tipo, cuando in (("prepartido", P.lanzar(inicio)), ("resultado", P.lanzar_res(inicio))):
            clave = f"{tipo} {inicio}"
            if clave in reg or not (cuando <= ahora < cuando + ventana):
                continue
            if tipo == "prepartido" and ahora >= ko:
                continue
            reg[clave] = ahora.strftime("%Y-%m-%dT%H:%M:%SZ")
            lanzar(tipo, inicio)
    # se olvida lo de hace más de 10 días
    limite = ahora - pd.Timedelta(days=10)
    reg = {k: v for k, v in reg.items() if pd.Timestamp(k.split(" ", 1)[1]) > limite}
    REG.parent.mkdir(exist_ok=True)
    REG.write_text(json.dumps(reg, indent=1, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
