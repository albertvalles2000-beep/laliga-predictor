"""Prueba corta de «Juegos del día» (futbol/juegos.py y futbol/quien_es.py): calendario, duelos congelados y página. Desde
la raíz del repositorio:

    python3 .claude/skills/revision-panel/prueba_juegos.py

No escribe en data/ (lo que se guarda va a una carpeta temporal) ni enseña quién es el escondido de ningún día. La parte de
la página necesita reports/jugadores (el panel de Primera compilado).
"""
import datetime as dt
import json
import random
import shutil
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RAIZ))
from futbol import juegos as j, quien_es as q  # noqa: E402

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
L, _, _, _ = q._las_leyendas([])
por = {j[0]: j for j in L["j"]}
comprueba(all(por[p][1] in nombres for p in L["fichas"]), "puede salir una leyenda que no está en el fichero")
comprueba('"gol' not in json.dumps(L, ensure_ascii=False) and '"pj"' not in json.dumps(L), "quedan goles o partidos en las leyendas")
comprueba(all(v["pid"] in L["fichas"] for v in guardado.values() if v["pid"].startswith("L")), "el calendario trae una leyenda que no puede salir")



# los duelos, con gente inventada
def inventa(semilla):
    rnd = random.Random(semilla)
    jug = [[f"J{i}", i % 20, "Delantero", rnd.randint(0, 20), rnd.randint(0, 14), rnd.randint(0, 80), rnd.randint(0, 12),
            rnd.randint(0, 90), rnd.randint(165, 198), rnd.randint(17, 38), rnd.randint(500, 1600)] for i in range(240)]
    T = [[f"E{i}", i, rnd.randint(8, 45), rnd.randint(120, 320), rnd.randint(50, 130), rnd.randint(20, 60)] for i in range(20)]
    return j.preguntas(jug, T)


R, OTRA = inventa(1), inventa(2)
cortos = [f"E{i}" for i in range(20)]
for n in range(40):
    dia = (q.DESDE + dt.timedelta(days=n)).isoformat()
    d = j.duelos(dia, R)
    comprueba(len(d) == 10 and len({x[0] for x in d}) == 10, "diez preguntas distintas: " + dia)
    comprueba(all(a[3] != b[3] for _, a, b in d), "un empate: " + dia)
    de_equipo = lambda k: k.startswith("e")
    for equipos in (True, False):
        salen = [x[0] for k, a, b in d if de_equipo(k) == equipos for x in (a, b)]
        comprueba(len(salen) == len(set(salen)), "repetido en un día: " + dia)
    comprueba(d == j.duelos(dia, R), "no salen iguales dos veces: " + dia)
poca = [(r[0], r[1][:3], *r[2:]) if i < 6 else r for i, r in enumerate(R)]
comprueba(0 < len(j.duelos(q.DESDE.isoformat(), poca)) <= 10, "con poca gente revienta o no sale nada")

hoy = q.DESDE + dt.timedelta(days=5)
k = lambda n: (hoy + dt.timedelta(days=n)).isoformat()
uno = j._congela({}, hoy, R, cortos, "1 de diciembre")
comprueba(sorted(uno) == [k(n) for n in range(j.DIAS)], "veintiún días contando hoy")
comprueba(j._congela({}, hoy, R, cortos, "1 de diciembre") == uno, "los duelos guardados no salen iguales dos veces")
viejo = dict(uno, **{k(-1): uno[k(0)], k(-2): uno[k(0)]})
dos = j._congela(viejo, hoy, OTRA, cortos, "2 de diciembre")
comprueba(k(-2) not in dos and dos[k(-1)] == uno[k(0)] and dos[k(0)] == uno[k(0)], "cambia lo guardado hasta hoy")
comprueba(all(dos[k(n)] != uno[k(n)] for n in range(1, j.DIAS)), "los días futuros no se recalculan")
sin = [c if c != q._lee(uno[k(0)])["mas"][0][1][1] else "Otro" for c in cortos]
tres = j._congela(uno, hoy, R, sin, "3 de diciembre")
comprueba(tres[k(0)] != uno[k(0)] and all(x[1] in sin for d in q._lee(tres[k(0)])["mas"] for x in d[1:]),
          "un equipo guardado que ya no está")
comprueba(all(x[1] in cortos for d in q._lee(uno[k(0)])["mas"] for x in d[1:]), "los equipos se guardan por su nombre")

# la página entera, guardando en una carpeta temporal
antes = {f: f.read_bytes() for f in (q.CALENDARIO, j.DUELOS) if f.exists()}
if not list((RAIZ / "reports" / "jugadores").glob("20??-??.json")):
    print("Sin reports/jugadores: la parte de la página no se prueba.")
else:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shutil.copy2(q.CALENDARIO, tmp / "quien_es.json")
        original, q.CALENDARIO = q.CALENDARIO, tmp / "quien_es.json"
        hoy = max(dt.date.today(), q.DESDE)
        monta = lambda: j.datos_pagina(hoy, duelos_en=tmp / "juegos.json", fotos_en=tmp / "fotos")
        B, _, usadas = monta()
        guardado = (tmp / "juegos.json").read_bytes()
        B2, _, _ = monta()
        comprueba(B == B2 and (tmp / "juegos.json").read_bytes() == guardado, "la página no sale igual dos veces")
        q.CALENDARIO = original
        comprueba(len(B["dias"]) == j.DIAS, "faltan días en la página")
        claro = json.dumps(B["dias"], ensure_ascii=False)
        for f, v in B["dias"].items():
            x = q._lee(v)
            comprueba(x["es"]["n"] not in claro, "un escondido a la vista: " + f)
            comprueba(len(x["mas"]) == 10 and all(a[3] != b[3] and a[1] < len(B["eq"]) and b[1] < len(B["eq"])
                                                 for _, a, b in x["mas"]), "duelos mal montados: " + f)
            comprueba(bool(x["u"]), "sin fecha del último partido: " + f)
        comprueba(all((tmp / "fotos" / f"{n}.webp").exists() for n in usadas), "falta alguna foto")
        # los datos de la comparación: bien formados, y el país y el puesto los mismos que en las pistas
        entero = lambda v, a, b: v is None or (type(v) is int and a <= v <= b)
        comprueba(B["ps"] == q.PUESTOS and len({tuple(p) for p in B["pa"]}) == len(B["pa"]) and all(n for n, _ in B["pa"]),
                  "listas de puestos o de países mal")
        for letra, filas in B["bus"].items():
            for r in filas:
                comprueba(len(r) == 9 and entero(r[4], 0, len(B["ps"]) - 1) and entero(r[5], 0, len(B["pa"]) - 1) and
                          entero(r[6], *((14, 50) if letra == "P" else (1880, 2015))) and entero(r[7], 140, 220) and
                          entero(r[8], 0, 100), f"datos de comparación mal en {letra}: {r[0]}")
        for f, v in B["dias"].items():
            es = q._lee(v)["es"]
            r = next((x for x in B["bus"][es["t"]] if x[0] == es["p"]), None)
            comprueba(r is not None and len(es["c"]) == 4 and es["pa"] == es["c"][0][0] == ("" if r[5] is None else B["pa"][r[5]][0])
                      and es["po"] == ("" if r[4] is None else B["ps"][r[4]]), "la pista y la comparación no dicen lo mismo: " + f)
comprueba({f: f.read_bytes() for f in antes} == antes, "la prueba ha escrito en data/")

print("\n".join("FALLA: " + m for m in mal[:20]) or "Todo bien.")
sys.exit(1 if mal else 0)
