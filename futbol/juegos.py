"""«Juegos del día»: dos juegos diarios en una página, «¿Quién es?» y «¿Quién más?» (reports/juegos/panel.html).

«¿Quién es?» adivina al escondido del calendario (futbol/quien_es.py): cinco pistas (país; partidos y titularidades o
años en Primera; desde cuándo en su club o edad al llegar; número de clubes; las iniciales) y, con cada intento, una fila que
lo compara con el escondido (puesto, país, edad, altura y goles; en leyendas, año de nacimiento y clubes de LaLiga).
«¿Quién más?» son diez duelos entre dos jugadores o dos equipos de Primera con cifras de la temporada.

    datos_pagina(hoy)  -> lo que come la página (escondidos, duelos y fotos de los próximos días)
    build()            -> compila la página y sus fotos      (python -m futbol juegos)
    franja_html(url)   -> la franja de la Portada que lleva a los juegos

La página está en juegos_pagina.html y la franja en juegos_franja.html. Los duelos se guardan revueltos en data/juegos.json:
los días ya puestos hasta hoy no cambian (un refresco no cambia la partida de nadie) y los que vienen se recalculan.
Con LAB_JUEGOS_PRUEBA=1 se escribe además reports/juegos/prueba.html, con el enganche `window.__j` de las pruebas;
panel.html, la que se publica, no lo lleva nunca.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import random
import re
import sqlite3
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
from PIL import Image

from . import banderas, config, crests, fondo, fotos, nombres, quien_es as Q, tema

PAGINA = Path(__file__).with_name("juegos_pagina.html")
FRANJA = Path(__file__).with_name("juegos_franja.html")
SALIDA = config.ROOT / "reports" / "juegos" / "panel.html"
FOTOS = SALIDA.parent / "fotos"
DUELOS = config.ROOT / "data" / "juegos.json"
BASE = config.ROOT / "data" / "futbol.db"          # los juegos son de Primera, sea cual sea la liga elegida
DIAS = 21                                          # días que lleva la página, contando hoy
PREGUNTAS = 10
MESES = ("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre").split()
NUMEROS = ["", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve"]
VAR = {"Deportivo": 2, "Celta de Vigo": 2}         # la foto de estadio que se prefiere
FOCO = {"Celta de Vigo": {"zoom": 1.75, "x": .5, "y": .7}}
ENTRADA = ("eldense.jpg", "tenerife.jpg", "sporting-gijon.jpg", "albacete--4.jpg", "real-oviedo.jpg")
PRUEBA = SALIDA.with_name("prueba.html")           # solo para las pruebas: la que se publica no lleva el enganche
PRUEBA_JS = ("window.__j = { pon: (x, g) => { ES = x; G.es = { i: g || [], fin: 0 }; }, G: () => G, A: () => A, MAS: () => MAS, "
             "ES: () => ES, gana, es, hub, mas, dia, texto, enlace, prueba: __P__ };")


# ---------------------------------------------------------------------------------------------------- piezas
class _Fotos:
    """Las fotos que usa la página: crédito, encuadre y la copia ligera en WebP."""

    def __init__(self, carpeta: Path):
        self.carpeta, self.cred, self.usadas = carpeta, {}, set()

    def __call__(self, fn: str, cred: dict, quien: str, esc_: float, mov: float, foco: dict | None = None) -> list:
        nombre = fn.removesuffix(".jpg")
        if fn not in self.cred:
            destino, origen = self.carpeta / f"{nombre}.webp", fotos.DIR / fn
            if not destino.exists() or destino.stat().st_mtime < origen.stat().st_mtime:
                self.carpeta.mkdir(parents=True, exist_ok=True)
                im = Image.open(origen).convert("RGB")
                im.thumbnail((1200, 1200))
                im.save(destino, "WEBP", quality=60, method=6)
            self.cred[fn] = [quien, cred["autor"], cred["lic"], cred.get("url", "")]
            self.usadas.add(nombre)
        (s1, p1), (s2, p2) = fotos.pos(fn, esc_, foco), fotos.pos(fn, mov, foco)
        return [nombre, s1, p1, s2, p2]


def _cred_de(fn: str) -> tuple[str, dict] | None:
    """(equipo, crédito) de un fichero de data/fotos."""
    for equipo, c in fotos.load().items():
        sl = fotos.slug(equipo)
        if fn == sl + ".jpg":
            return equipo, c
        m = re.fullmatch(re.escape(sl) + r"--(\d)\.jpg", fn)
        if m:
            return equipo, (c.get("otras") or {}).get(m[1]) or c
    return None


class _Escudos(dict):
    """Escudos de la página, una sola vez cada uno y en pequeño."""

    def pon(self, uri: str | None, clave: str) -> str:
        if uri and clave not in self:
            self[clave] = Q._escudo(uri)
        return clave if uri else ""


def _edad(nacido: str, hoy: dt.date) -> int:
    f = dt.date.fromisoformat(nacido)
    return hoy.year - f.year - ((hoy.month, hoy.day) < (f.month, f.day))


def _num(n: int, uno: str, varios: str) -> str:
    return f"{n} {uno if n == 1 else varios}"


# ---------------------------------------------------------------------------------------------------- ¿Quién es?
def _foto_club(club: str, foto: _Fotos) -> list:
    if club in fotos.load():
        fn, c = fotos.variante(club, VAR.get(club, 1))[:2]
        if fn:
            return foto(fn, c, club, 2.1, .62, FOCO.get(club) if fn == "celta-de-vigo--2.jpg" else None)
    equipo, c = _cred_de("valladolid.jpg")
    return foto("valladolid.jpg", c, equipo, 2.1, .62)


def _pais(letra: str, j: list, J: dict) -> tuple[str, str, bool]:
    """(país, código de su bandera, ¿es su selección?) de una fila. En Primera manda la selección con la que juega, si la
    hay. La usan la pista y la comparación, para que no se contradigan."""
    if letra == "P":
        sx = ((J["j"].get(j[0]) or {}).get("b") or {}).get("sx") or {}
        if sx.get("a") and sx.get("fl"):
            return sx["p"], sx["fl"], True
    return (j[4][0] if j[4] else ""), j[5], False


def _comparable(letra: str, j: list, J: dict, hoy: dt.date, paises: dict) -> list:
    """[puesto, país, edad (en leyendas, año de nacimiento), altura en cm, goles de la temporada (en leyendas, clubes de
    LaLiga)] de una fila, para comparar un intento con el escondido. El puesto y el país son índices; lo que falta, None."""
    pais, bandera, _ = _pais(letra, j, J)
    i = paises.setdefault((pais, bandera), len(paises)) if pais else None
    t = (_edad(j[6], hoy) if letra == "P" else int(j[6][:4])) if j[6] else None
    return [j[3] if j[3] >= 0 else None, i, t, j[7] or None, j[8]]


def _escondido(letra: str, pid: str, j: list, yo: list, f: dict, equipo: list, D: dict, J: dict, temporada: str,
               escudos: _Escudos, foto: _Fotos) -> dict:
    """Las cinco pistas y la carrera de un escondido. `j` es su fila (la del calendario), `yo` la que se compara con los
    intentos (la de ahora, si sigue en los datos), `f` su ficha y `equipo` el de ahora (o el de su lista). Cada pista es
    [en grande, debajo] y, si hace falta, el rótulo corto de la franja plegada."""
    pais, bandera, seleccion = _pais(letra, yo, J)
    c1 = [pais, "su selección" if seleccion else "su país"]
    if letra == "P":
        x = J["j"].get(pid)           # puede haber dejado ya la plantilla: entonces vale la copia del calendario
        pj, ti = (Q._suma(x, temporada, "pj"), Q._suma(x, temporada, "ti")) if x else (f.get("pj", 0), None)
        if ti is None or not pj:
            c2 = [_num(pj, "partido", "partidos"), "esta temporada"]
        else:
            c2 = [_num(pj, "partido", "partidos"),
                  ("todos" if ti == pj else "ninguno" if not ti else str(ti)) + " de titular esta temporada"]
        ult = f["fila"][-1]
        actual = bool(x) and ult[5] == "hoy" and ult[1] is None and ult[3] == x["c"]        # ¿sigue en ese club?
        primero = next((e[0] for e in f["fila"] if e[0]), None)
        if actual and ult[0]:
            c3 = [f"Desde {ult[0]}", "en su club", "en su club"]
        elif primero:
            c3 = [str(primero), "el año en que empieza su trayectoria", "empezó"]
        else:
            c3 = ["Sin fecha", "no sabemos desde cuándo está en su club"]
        n = len({e[2] for e in f["fila"]})
        c4 = ["Un solo club", "en toda su carrera"] if n == 1 else [f"{n} clubes", "contando el de ahora" if actual else "en su carrera"]
        club = x["e"] if x else equipo[1]
    else:
        c2 = ([f"{f['de']}–{f['a']}", "de su primer a su último año en Primera"] if f.get("a") else
              [f"Desde {f['de']}", "en Primera"]) + ["en Primera"]
        c3 = [f"{f['de'] - int(yo[6][:4])} años", "cumplía el año que llegó a Primera", "al llegar"]
        n, m = len({e[2] for e in f["fila"]}), len(f["paso"])
        if n == 1:
            c4 = ["Un solo club", "en toda su carrera"]
        else:
            c4 = [f"{n} clubes", "todos, de LaLiga" if m == n else (NUMEROS[m] if m < 10 else str(m)) + " de ellos, de LaLiga"]
        club = next(q for _, _, q in Q.CLUBES.values() if crests.tslug(q) == j[2])
    escudo = escudos.pon(D["cr"].get(equipo[3]), equipo[3])
    fila = [[e[0], e[1], e[2].replace("\u00ad", ""), escudos.pon(D["cr"].get(e[3]), e[3]) if e[3] else "", e[4]] for e in f["fila"]]
    return {"t": letra, "p": pid, "n": j[1], "b": banderas.uri(bandera), "c": [c1, c2, c3, c4], "pa": pais,
            "po": Q.PUESTOS[yo[3]] if yo[3] >= 0 else "", "e": [equipo[0], escudo], "fo": _foto_club(club, foto), "fi": fila}


# ---------------------------------------------------------------------------------------------------- ¿Quién más?
def _gente(J: dict, temporada: str, hoy: dt.date, escudos: _Escudos, foto: _Fotos) -> tuple[dict, list]:
    """(equipos {nombre: [índice, corto, escudo, foto]}, jugadores de Primera con 500 minutos o más)."""
    equipos, jug = {}, []
    for v in J["j"].values():
        if v["l"] != "Primera":
            continue
        s = {k: Q._suma(v, temporada, k) for k in ("min", "gol", "asi", "tir", "am", "sv")}
        if s["min"] < 500:
            continue
        e = v["e"]
        if e not in equipos:
            fn, c = fotos.variante(e, VAR.get(e, 1))[:2]
            if not fn:
                _, c = _cred_de("valladolid.jpg")
                fn = "valladolid.jpg"
            equipos[e] = [len(equipos), nombres.corto(e), escudos.pon(J["cr"].get(v["c"], ""), v["c"]),
                          foto(fn, c, e, 1.22, 1.0, FOCO.get(e))]
        b = v.get("b") or {}
        edad = _edad(b["fn"], hoy) if b.get("fn") else 0
        jug.append([v["n"], equipos[e][0], v["p"], s["gol"], s["asi"], s["tir"], s["am"], s["sv"], b.get("cm") or 0, edad, s["min"]])
    return equipos, jug


def _cifras_equipos(equipos: dict, temporada: str, base: Path) -> tuple[list, str]:
    """([nombre, índice, goles, tiros, córners, amarillas] de cada equipo, fecha del último partido contado)."""
    con = sqlite3.connect(f"file:{base}?mode=ro", uri=True)
    try:
        M = pd.read_sql("SELECT * FROM matches WHERE season = ? AND fthg IS NOT NULL", con, params=(temporada,))
    finally:
        con.close()
    T = []
    for e, (i, corto, _, _) in equipos.items():
        h, a = M[M.home == e], M[M.away == e]
        T.append([corto, i, int(h.fthg.sum() + a.ftag.sum()), int(h.hs.sum() + a.as_.sum()), int(h.hc.sum() + a.ac.sum()),
                  int(h.hy.sum() + a.ay.sum())])
    ult = str(max(M.date))[:10] if len(M) else ""
    return T, (f"{int(ult[8:])} de {MESES[int(ult[5:7]) - 1]}" if ult else "")


def preguntas(jug: list, T: list) -> list:
    """(clave, candidatos, columna de la cifra, paso mínimo entre los dos, gana el menor, es de equipos)."""
    G = [j for j in jug if j[3] + j[4] >= 5 or j[10] >= 1250]
    return [
        ("gol", [j for j in jug if j[3] >= 3], 3, 2, 0, 0), ("asi", [j for j in jug if j[4] >= 2], 4, 1, 0, 0),
        ("tir", [j for j in jug if j[5] >= 18], 5, 5, 0, 0), ("ama", [j for j in G if j[6] >= 1], 6, 2, 0, 0),
        ("par", [j for j in jug if j[7] >= 20], 7, 6, 0, 0), ("alt", [j for j in G if j[8] > 150], 8, 4, 0, 0),
        ("jov", [j for j in G if j[9] > 15], 9, 2, 1, 0), ("egol", T, 2, 2, 0, 1), ("etir", T, 3, 8, 0, 1),
        ("ecor", T, 4, 4, 0, 1), ("eama", T, 5, 3, 0, 1)]


def duelos(dia: str, R: list) -> list:
    """Los duelos de un día: [clave, [nombre, equipo, puesto, cifra], [ídem]]. Los mismos datos dan los mismos duelos."""
    rnd = random.Random(f"al-segundo-palo/quien-mas/{dia}")
    orden = list(R)
    rnd.shuffle(orden)
    out, vistos, clubes = [], set(), {}

    def intenta(r) -> bool:
        k, xs, col, m, _, e = r
        n = len(out)
        lo, hi = (2 * m, 99999) if n < 3 else (m, 6 * m) if n < 7 else (max(1, m / 2), 3 * m)
        for intento in range(4000):
            a, b = rnd.sample(xs, 2)
            d = abs(a[col] - b[col])
            ca, cb = a[1], b[1]
            tope = 2 if intento < 2500 else 9            # como mucho dos veces el mismo club, si se puede
            if ca != cb and max(1, lo) <= d <= hi and not {(e, a[0]), (e, b[0])} & vistos \
                    and clubes.get(ca, 0) < tope and clubes.get(cb, 0) < tope:
                break
        else:
            return False
        vistos.update({(e, a[0]), (e, b[0])})
        for q in (ca, cb):
            clubes[q] = clubes.get(q, 0) + 1
        out.append([k, [a[0], a[1], "" if e else a[2], a[col]], [b[0], b[1], "" if e else b[2], b[col]]])
        return True

    for minimo in (8, 2):          # a principio de temporada puede no haber gente: antes que quedarse corto, con menos
        cola = [r for r in orden if len(r[1]) >= minimo]
        primeras = cola[:PREGUNTAS]
        g = next((i for i, r in enumerate(primeras) if r[0] == "gol"), None)
        if g and not out:
            primeras[0], primeras[g] = primeras[g], primeras[0]          # se empieza por los goles, si tocan
        cola = primeras + cola[PREGUNTAS:]
        avanza = True
        while avanza and len(out) < PREGUNTAS:     # primero una vez cada pregunta; si faltan, otra pareja
            avanza = False
            for r in cola:
                if len(out) < PREGUNTAS:
                    avanza = intenta(r) or avanza
        if len(out) >= PREGUNTAS:
            break
    return out


def _vale(s: str, indices: dict) -> bool:
    """¿Se puede montar un día guardado? (que se entienda y que sus equipos sigan estando)."""
    try:
        return all(x[1] in indices for d in Q._lee(s)["mas"] for x in d[1:])
    except (ValueError, KeyError, TypeError, IndexError):
        return False


def _congela(guardado: dict, hoy: dt.date, R: list, cortos: list, u: str) -> dict:
    """{fecha: duelos revueltos, con los equipos por su nombre}: desde ayer hasta el último día de la página. Lo guardado
    hasta hoy no se toca; lo de después se recalcula."""
    indices = {c: i for i, c in enumerate(cortos)}
    out = {}
    ayer = (hoy - dt.timedelta(days=1)).isoformat()
    if ayer in guardado:
        out[ayer] = guardado[ayer]
    for i in range(DIAS):
        f = hoy + dt.timedelta(days=i)
        k = f.isoformat()
        if f <= hoy and k in guardado and _vale(guardado[k], indices):
            out[k] = guardado[k]
            continue
        mas = [[d[0]] + [[x[0], cortos[x[1]], x[2], x[3]] for x in d[1:]] for d in duelos(k, R)]
        out[k] = Q._revuelve({"mas": mas, "u": u})
    return out


def _escribe(path: Path, texto: str) -> None:
    """Escribe solo si cambia y de golpe."""
    if path.exists() and path.read_text(encoding="utf-8") == texto:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(texto, encoding="utf-8")
    os.replace(tmp, path)


# ---------------------------------------------------------------------------------------------------- la página
def datos_pagina(hoy: dt.date, prueba: bool = False, *, escribe: bool = True, duelos_en: Path = DUELOS,
                 fotos_en: Path = FOTOS, base: Path = BASE) -> tuple[dict, list, set]:
    """(lo que lee la página, los escondidos de prueba, las fotos usadas). Con `escribe` se guardan el calendario y los duelos."""
    D = Q.datos(hoy)
    cal = Q._al_dia(D, hoy, escribe=escribe)
    temporada, J = Q._plantillas()
    escudos, foto = _Escudos(), _Fotos(fotos_en)

    # la gente de cada liga, con los escondidos del calendario que ya no estén en los datos
    equipos_de, filas = {}, {}
    for letra, L in D["ligas"].items():
        equipos_de[letra], filas[letra] = dict(L["equipos"]), list(L["j"])
        hay = {j[0] for j in filas[letra]}
        for f, v in cal.items():
            if Q.clase(dt.date.fromisoformat(f)) != letra:
                continue
            equipos_de[letra].setdefault(v["copia"]["j"][2], v["copia"]["equipo"])
            if v["pid"] not in hay:
                filas[letra].append(v["copia"]["j"])
                hay.add(v["pid"])

    por_id = {letra: {j[0]: j for j in xs} for letra, xs in filas.items()}

    def escondido(letra, pid, j, f):
        return _escondido(letra, pid, j, por_id[letra][pid], f, equipos_de[letra][j[2]], D, J, temporada, escudos, foto)

    equipos, jug = _gente(J, temporada, hoy, escudos, foto)
    T, u = _cifras_equipos(equipos, temporada, base)
    cortos = [v[1] for v in equipos.values()]
    guardado = json.loads(duelos_en.read_text(encoding="utf-8"))["dias"] if duelos_en.exists() else {}
    fijos = _congela(guardado, hoy, preguntas(jug, T), cortos, u)
    if escribe:
        _escribe(duelos_en, json.dumps({"dias": dict(sorted(fijos.items()))}, indent=0) + "\n")

    dias = {}
    indices = {c: i for i, c in enumerate(cortos)}
    for i in range(DIAS):
        f = (hoy + dt.timedelta(days=i)).isoformat()
        v, letra = cal[f], Q.clase(dt.date.fromisoformat(f))
        x = Q._lee(fijos[f])
        mas = [[d[0]] + [[a[0], indices[a[1]], a[2], a[3]] for a in d[1:]] for d in x["mas"]]
        dias[f] = {"es": escondido(letra, v["pid"], v["copia"]["j"], v["copia"]["ficha"]), "mas": mas, "u": x["u"]}

    pru = []
    if prueba:                     # gente que NO está en el calendario, para probar sin destapar ningún día
        ya = {v["pid"] for v in cal.values()}
        for letra, L in D["ligas"].items():
            F, por = L["fichas"], {j[0]: j for j in L["j"]}
            pru += [escondido(letra, p, por[p], F[p]) for p in sorted(F, key=lambda p: -F[p]["fama"]) if p not in ya]

    paises: dict = {}             # (país, bandera) → índice, cada uno una sola vez
    buscar = {letra: [[j[0], j[1], equipos_de[letra][j[2]][0], escudos.pon(D["cr"].get(equipos_de[letra][j[2]][3]),
                                                                           equipos_de[letra][j[2]][3]),
                       *_comparable(letra, j, J, hoy, paises)] for j in filas[letra]]
              for letra in D["ligas"]}
    entrada = []
    for fn in ENTRADA:
        equipo, c = _cred_de(fn)
        entrada.append(foto(fn, c, equipo, 1.1, 1.6))
    B = {"eq": [v[1:] for v in equipos.values()], "cr": escudos, "bus": buscar, "ps": Q.PUESTOS,
         "pa": [[p, banderas.uri(b)] for p, b in paises], "fr": entrada, "cred": sorted(foto.cred.values()),
         "url": config.PANEL_URLS["g"], "desde": Q.DESDE.isoformat(), "ficha": config.PANEL_URLS["1"] + "#j-", "k": Q.CLAVE,
         "dias": {f: Q._revuelve(v) for f, v in dias.items()}}
    return B, pru, foto.usadas


def _js(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def build() -> str:
    hoy = dt.datetime.now(ZoneInfo("Europe/Madrid")).date()
    prueba = os.environ.get("LAB_JUEGOS_PRUEBA") == "1"
    B, pru, usadas = datos_pagina(hoy, prueba)
    html = (PAGINA.read_text(encoding="utf-8").replace("__MARCA__", tema.marca_svg("j-logo"))
            .replace("__PORTADA__", config.PANEL_URLS["h"])
            .replace("/*FONDO*/", fondo.CSS_FONDO + "\n:root { --corte: 560px !important; } :root:has(.qm.es) { --corte: 400px !important; }"))
    html = html.replace("__D__", _js(B))          # los datos, lo último: nada de dentro se toma por una marca
    _escribe(SALIDA, html.replace("__PRUEBA__", ""))
    if prueba:
        _escribe(PRUEBA, html.replace("__PRUEBA__", PRUEBA_JS.replace("__P__", _js(pru))))
    for f in FOTOS.glob("*.webp"):      # las de una compilación anterior que ya no usa la página
        if f.stem not in usadas:
            f.unlink()
    return str(SALIDA)


# ---------------------------------------------------------------------------------------------------- la franja de la Portada
def franja_html(url: str) -> str:
    """La franja de «Juegos del día» en la Portada: las dos mitades, cada una con su foto."""
    out = FRANJA.read_text(encoding="utf-8").replace("__URL__", url).replace("__DESDE__", Q.DESDE.isoformat())
    for i, fn in enumerate(("tenerife.jpg", "real-oviedo.jpg")):
        out = out.replace(f"__F{i}__", fn).replace(f"__E{i}__", fotos.estilo(fn, 7.5, 2.4))
    return out
