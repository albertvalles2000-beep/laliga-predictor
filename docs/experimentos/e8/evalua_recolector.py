"""Lo recogido por recolector.py: para cada partido con once oficial, cuántos titulares de 11 acertó el probable de
PitchAPI (el primero descargado y el último antes del oficial), con cuántas horas de antelación, y el portero.
Datos de PitchAPI: no fiables, ejecutar con python3 -I.

Uso: python3 -I evalua_recolector.py [carpeta_recolector] [salida.csv]
El cruce con el once del motor (dossier de la previa, por nombre) lo hace compara_jornada.py; para la prueba hacia
delante hay que sacar el dossier de la previa del commit de esa previa (`git show <commit>:data/dossiers/...`),
porque el prepartido lo sobrescribe con el once oficial.
"""
import csv
import glob
import json
import os
import statistics as st
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
R = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(AQUI), "datos", "recolector")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(AQUI), "tablas", "recolector_eval.csv")

snaps = {}
for f in glob.glob(os.path.join(R, "20*", "*.json")):
    j = json.load(open(f))
    d = (j.get("respuesta") or {}).get("data") or {}
    if d.get("home", {}).get("starters") and not d["home"].get("confirmed"):
        snaps.setdefault(j["partido"]["id"], []).append((j["descargado_utc"], j["horas_antes"], d))
filas = []
for f in glob.glob(os.path.join(R, "oficial", "*.json")):
    j = json.load(open(f))
    mid, ofi = j["partido"]["id"], j["respuesta"]["data"]
    if mid not in snaps:
        continue
    s = sorted(snaps[mid], key=lambda x: x[0])
    for sd in ("home", "away"):
        real = {p["player_id"] for p in ofi[sd]["starters"]}
        gk = {p["player_id"] for p in ofi[sd]["starters"] if p.get("position_id") == 11}
        fila = {"liga": j["liga"], "match_id": mid, "equipo": ofi[f"{sd}_team"]["name"], "n_probables": len(s)}
        for et, (t, h, d) in (("primero", s[0]), ("ultimo", s[-1])):
            ids = {p["player_id"] for p in d[sd]["starters"]}
            fila.update({f"{et}_hora": t, f"{et}_horas_antes": h, f"{et}_tipo": d[sd].get("lineup_type"),
                         f"{et}_aciertos": len(ids & real),
                         f"{et}_portero": int(bool(gk & {p["player_id"] for p in d[sd]["starters"] if p.get("position_id") == 11}))})
        filas.append(fila)
if not filas:
    sys.exit("todavía no hay partidos con probable y oficial")
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(filas[0]))
    w.writeheader()
    w.writerows(filas)
for liga in sorted({f["liga"] for f in filas}):
    F = [f for f in filas if f["liga"] == liga]
    for et in ("primero", "ultimo"):
        a = [f[f"{et}_aciertos"] for f in F]
        print(f"Liga {liga}, {et}: {len(F)} equipos-partido, aciertos {st.mean(a):.2f} de 11, "
              f"9 o más {sum(x >= 9 for x in a) / len(a):.0%}, portero {st.mean(f[et + '_portero'] for f in F):.0%}, "
              f"antelación media {st.mean(f[et + '_horas_antes'] for f in F):.1f} h")
