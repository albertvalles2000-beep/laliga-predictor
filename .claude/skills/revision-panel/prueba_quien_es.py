"""Prueba corta de «¿Quién es?» (futbol/quien_es.py): calendario y casillas. Desde la raíz del repositorio:

    python3 .claude/skills/revision-panel/prueba_quien_es.py

No necesita los paneles compilados; las casillas se prueban con node sobre el mismo código que lleva la página.
"""
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RAIZ))
from futbol import quien_es as q  # noqa: E402

mal = []


def comprueba(c, que):
    if not c:
        mal.append(que)


# calendario con datos inventados: estable, alterna y no repite
D = {"ligas": {}}
for letra, n in (("P", 100), ("L", 100)):
    ids = [f"{letra}{i}" for i in range(n)]
    D["ligas"][letra] = {"equipos": {f"e{i}": [f"E{i}"] * 3 + [""] for i in range(20)},
                         "j": [[p, p, f"e{i % 20}"] for i, p in enumerate(ids)], "fichas": {p: {"fama": i} for i, p in enumerate(ids)}}
hoy = q.DESDE
cal = q.calendario(D, None, hoy)
dias = sorted(cal)
comprueba(len(cal) == q.DIAS and dias[0] == q.DESDE.isoformat(), "120 días desde el primero")
comprueba(q.calendario(D, None, hoy) == cal, "el mismo calendario al repetirlo")
largo = q.calendario(D, cal, hoy + dt.timedelta(days=70))
comprueba(all(largo[k] == cal[k] for k in cal) and len(largo) > len(cal), "al alargarlo no cambia lo puesto")
for i, k in enumerate(sorted(largo)):
    comprueba(dt.date.fromisoformat(k) == q.DESDE + dt.timedelta(days=i), "días seguidos: " + k)
    comprueba(largo[k]["pid"][0] == q.clase(dt.date.fromisoformat(k)) == ("P" if i % 2 == 0 else "L"), "alternan: " + k)
ult = {}
for i, k in enumerate(sorted(largo)):
    p = largo[k]["pid"]
    comprueba(p not in ult or i - ult[p] >= q.SIN_REPETIR, "repetido antes de tiempo: " + p)
    ult[p] = i
comprueba(all(int(cal[k]["pid"][1:]) >= (70 if cal[k]["pid"][0] == "P" else 64) for k in dias[:60]), "empieza por los más conocidos de cada clase (30 de Primera; 30 de las 36 primeras leyendas)")

# el calendario guardado: revuelto, alterno, sin repetir y con respuestas que existen
texto = q.CALENDARIO.read_text(encoding="utf-8")
guardado = {k: q._lee(v) for k, v in json.loads(texto)["dias"].items()}
leyendas = json.loads(q.LEYENDAS.read_text(encoding="utf-8"))["j"]
ids = {"L" + x["q"][1:] for x in leyendas}
comprueba('"pid"' not in texto and not any(x["n"] in texto for x in leyendas), "el calendario no deja las respuestas a la vista")
for i, k in enumerate(sorted(guardado)):
    v = guardado[k]
    comprueba(dt.date.fromisoformat(k) == q.DESDE + dt.timedelta(days=i), "guardado, días seguidos: " + k)
    comprueba(v["pid"].startswith("L") == (i % 2 == 1) and v["pid"] == v["copia"]["j"][0], "guardado, alternan: " + k)
    comprueba(v["pid"] in ids if v["pid"].startswith("L") else v["pid"].isdigit(), "guardado, la respuesta existe: " + k)
comprueba(len({v["pid"] for v in guardado.values()}) == len(guardado) or len(guardado) > 2 * q.SIN_REPETIR, "guardado, sin repetir")

# las carreras repasadas a mano y las leyendas que salen de ellas
lista = {ln.split("|")[0].strip() for ln in (RAIZ / "data" / "leyendas_lista.txt").read_text(encoding="utf-8").splitlines()
         if ln.strip() and not ln.startswith("#")}
carreras = q.carreras()                                     # revienta si una línea no se entiende
nombres = [n for n, _ in carreras]
comprueba(len(set(nombres)) == len(nombres), "carreras, un nombre repetido")
nacido = {x["n"]: int(x["fn"][:4]) for x in leyendas}
for n, etapas in carreras:
    comprueba(n in lista, "carreras, no está en la lista: " + n)
    comprueba(n in nacido, "carreras, no está en los datos: " + n)
    for club, d, h in etapas:
        comprueba(h is None or d <= h, f"carreras, años al revés: {n}, {club}")
        if n in nacido:
            comprueba(15 <= d - nacido[n] and (h or d) - nacido[n] <= 46, f"carreras, edad imposible: {n}, {club} {d}-{h}")
L, _, _, _ = q._las_leyendas([], {})
por = {j[0]: j for j in L["j"]}
comprueba(all(por[p][1] in nombres for p in L["fichas"]), "puede salir una leyenda que no está en el fichero")
comprueba('"gol' not in json.dumps(L, ensure_ascii=False) and '"pj"' not in json.dumps(L), "quedan goles o partidos en las leyendas")
comprueba(all(v["pid"] in L["fichas"] for v in guardado.values() if v["pid"].startswith("L")), "el calendario trae una leyenda que no puede salir")

# las casillas de unas parejas, con el código de la página
trozo = q.PLANTILLA[q.PLANTILLA.index("/* ---------------------------------------------------------------- datos */"):
                    q.PLANTILLA.index("/* ---------------------------------------------------------------- las casillas */")]
j = lambda pid, eq, pos, nac, fn, cm, gol: [pid, pid, eq, pos, nac, "", fn, cm, gol, 0]
eq = {"a": ["A", "A", "A", "ca"], "b": ["B", "B", "B", "cb"], "c": ["C", "C", "C", "cc"]}
E = {"desde": "2026-12-22", "k": "x", "cal": "", "puestos": q.PUESTOS, "cont": q.CONTINENTE, "cr": {}, "bd": {}, "ligas": {
    "P": {"equipos": eq, "fichas": {"h": {"paso": [["cb", ""]]}}, "j": [
        j("h", "a", 1, ["España"], "2000-01-01", 185, 5), j("igual", "a", 1, ["España"], "2000-01-01", 185, 5),
        j("cerca", "b", 2, ["Francia"], "1998-01-01", 182, 3), j("lejos", "c", 11, ["Japón"], "1990-01-01", 170, 20)]},
    "L": {"equipos": eq, "fichas": {"h": {"paso": [["a", ""], ["b", ""]]}}, "j": [
        j("h", "a", 7, ["Brasil"], "1960-05-05", 180, 5), j("cerca", "b", 12, ["Argentina"], "1957-01-01", 183, 6),
        j("lejos", "c", 0, ["España"], "1970-01-01", 190, None)]}}}
espera = {("P", "igual"): [["ok", 0]] * 6,
          ("P", "cerca"): [["casi", 0], ["casi", 0], ["casi", 0], ["casi", -1], ["casi", 1], ["casi", 1]],
          ("P", "lejos"): [["no", 0], ["no", 0], ["no", 0], ["no", -1], ["no", 1], ["no", -1]],
          ("L", "cerca"): [["casi", 0], ["no", 0], ["casi", 0], ["casi", 1], ["casi", -1], ["casi", -1]],
          ("L", "lejos"): [["no", 0], ["no", 0], ["no", 0], ["no", -1], ["no", -1], ["no", 0]]}
js = ("const E=" + json.dumps(E) + ";E.cal='e30=';E.cal=Buffer.from([...'{}'].map(c=>c.charCodeAt(0)^120)).toString('base64');"
      "const document={},matchMedia=()=>({}),localStorage=undefined,num=String;\n" + trozo +
      "\nconsole.log(JSON.stringify(" + json.dumps(list(espera)) + ".map(([l,a])=>comparar(l,L[l].por[a],L[l].por.h).map(c=>[c.e,c.d]))));")
r = subprocess.run(["node", "-e", js], capture_output=True, text=True)
if r.returncode:
    mal.append("casillas: " + r.stderr.strip()[-400:])
else:
    for clave, sale in zip(espera, json.loads(r.stdout)):
        comprueba(sale == espera[clave], f"casillas {clave}: {sale}")

print("\n".join("FALLA: " + m for m in mal[:20]) or "Todo bien.")
sys.exit(1 if mal else 0)
