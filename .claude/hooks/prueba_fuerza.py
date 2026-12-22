"""Pruebas de la fuerza por equipo en los córners: `python3 .claude/hooks/prueba_fuerza.py` (tiene que decir «0 fallos»).

`futbol/fuerza.py` mezcla los córners del modelo con un Poisson de ataque y defensa (solo Primera). Las cifras de referencia
son las del experimento del 22/12/2026 para una semana de enero de 2022. Solo lee la base."""
import os
import sqlite3
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, RAIZ)
sys.dont_write_bytecode = True
os.environ["LIGA"] = "1"

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from futbol import config, fuerza  # noqa: E402

fallos = []


def comprueba(ok, que):
    if not ok:
        fallos.append(que)


con = sqlite3.connect(f"file:{config.DB_PATH}?mode=ro", uri=True)
m = pd.read_sql("SELECT match_id, date, home, away, played, hc, ac FROM matches", con)
con.close()
m["date"] = pd.to_datetime(m.date)
m["played"] = m.played.astype(bool)

# tres partidos de la semana del 18/01/2022: (media del Poisson para el local, para el visitante)
REF = {"2021-22_Cádiz_Espanyol": (5.008852, 5.468596), "2021-22_RealBetis_Alavés": (5.773726, 3.849210),
       "2021-22_CeltadeVigo_Osasuna": (4.423018, 3.674477)}
obj = m[m.match_id.isin(REF)]
fecha = pd.Timestamp("2022-01-18")
filas = pd.DataFrame([(i, mk, oc, 5.0) for i in REF for mk, oc in (("EXP", "hc"), ("EXP", "ac"), ("EXP", "hst"), ("DISP", "hc"))],
                     columns=["match_id", "market", "outcome", "value"])

comprueba(fuerza.ACTIVO and fuerza.CIFRAS == ("hc", "ac"), "en Primera está activo y solo toca los córners")
out = fuerza.mezcla(filas, obj, m, fecha)
toca = (out.market == "EXP") & out.outcome.isin(["hc", "ac"])
comprueba(len(obj) == 3, "los tres partidos de referencia siguen en la base")
comprueba(out[~toca].equals(filas[~toca]), "las demás cifras y la dispersión no cambian")
for r in out[toca].itertuples():
    esp = np.sqrt(5.0 * REF[r.match_id][0 if r.outcome == "hc" else 1])
    comprueba(abs(r.value - esp) < 1e-5, f"{r.match_id} {r.outcome}: {r.value:.6f}, se esperaba {esp:.6f}")

# nada de lo jugado desde la fecha de referencia entra en el ajuste
otro = m.copy()
otro.loc[otro.date >= fecha, ["hc", "ac"]] = 20.0
comprueba(fuerza.mezcla(filas, obj, otro, fecha).equals(out), "lo posterior a la fecha no cambia la cifra")

# un equipo sin historial tiene efecto 0: todos los desconocidos valen lo mismo
nuevos = pd.DataFrame({"match_id": ["n1", "n2"], "home": ["Uno", "Tres"], "away": ["Dos", "Cuatro"]})
mu = fuerza.esperado(nuevos, m, fecha, ("hc", "ac"))
comprueba(mu is not None and np.allclose(mu.loc["n1"], mu.loc["n2"]) and mu.loc["n1", 0] > mu.loc["n1", 1],
          "sin historial: la media de la liga, con el local por delante")

# sin partidos suficientes o apagado, se queda como estaba
comprueba(fuerza.mezcla(filas, obj, m, pd.Timestamp("2000-09-01")).equals(filas), "con pocos partidos no toca nada")
fuerza.ACTIVO = False
comprueba(fuerza.mezcla(filas, obj, m, fecha) is filas, "apagado no toca nada")

segunda = subprocess.run([sys.executable, "-B", "-c", "from futbol import fuerza; print(fuerza.ACTIVO)"], cwd=RAIZ,
                         env={**os.environ, "LIGA": "2"}, capture_output=True, text=True)
comprueba(segunda.stdout.strip() == "False", "en Segunda está apagado")

for f in fallos:
    print("FALLO:", f)
print(f"{len(fallos)} fallos")
sys.exit(1 if fallos else 0)
