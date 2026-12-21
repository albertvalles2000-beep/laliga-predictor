"""«La jornada en cinco líneas»: resumen corto de una jornada ya cerrada.

Cuenta el fútbol de la jornada: quién sube y quién baja, las sorpresas, las goleadas y las rachas. No habla de
nosotros: ni lecturas, ni previsiones, ni aciertos, ni apuestas (pedido el 6/12/2026; el balance va en Interno). Se
escribe cuando la jornada está cerrada (todos sus partidos jugados y con crónica, salvo los aplazados), lo revisa un
agente nuevo contra el paquete y solo entonces se guarda. Se enseña en la Portada, en la pestaña Jornada y en
Temporada. Los resúmenes antiguos, que hablaban de la lectura, quedan en la clave «lectura» y solo se ven en Interno.
"""
from __future__ import annotations

import hashlib
import json
import re

import pandas as pd

from . import config, db, nombres

DIR = config.DATA_DIR / "jornadas"
VETADAS = ("apuesta", "apost", "combinada", "cuota", "recomendada")
# el resumen cuenta el fútbol, no cómo nos fue: nada de lecturas, previsiones, aciertos ni porcentajes
PROPIAS = re.compile(r"\b(lecturas?|le[ií]mos|acertamos|acertad[ao]s?|fallamos|errad[ao]s?|esper[aá]bamos|d[aá]bamos|"
                     r"previsi[oó]n(?:es)?|previst[ao]s?|pron[oó]stic\w*|predic\w*|simulaci\w*|nuestr[ao]s?|nos quedamos|descart[aá]bamos)\b|%", re.I)
MIN_LINEAS, MAX_LINEAS, MAX_LARGO = 3, 5, 240


def _temporada(m: pd.DataFrame) -> str:
    return str(m[m.played].season.max())


def partidos(md: int, m: pd.DataFrame | None = None) -> pd.DataFrame:
    m = db.load_matches() if m is None else m
    cur = m[m.season == _temporada(m)]
    return cur[pd.to_numeric(cur.matchday, errors="coerce") == md].sort_values("date")


def estado(md: int, m: pd.DataFrame | None = None, archivo: bool = False) -> dict:
    """Cómo está la jornada: jugados, con crónica, por jugar y aplazados (los que se juegan más de dos días
    después del último jugado). Cerrada = se ha jugado más de la mitad, no queda ninguno por jugar que no sea
    aplazado y todos los jugados tienen crónica. En modo archivo (jornadas antiguas, jugadas sin crónica) no se
    exige la crónica: basta con que todos estén jugados o aplazados."""
    from . import analyst
    p = partidos(md, m)
    jug = p[p.played]
    sin = [f"{r.home} - {r.away}" for r in jug.itertuples() if not analyst.load_cronica(r.match_id)]
    pend = p[~p.played]
    ultimo = jug.date.max() if len(jug) else None
    aplaz = pend[pend.date > ultimo + pd.Timedelta(days=2)] if ultimo is not None else pend.iloc[0:0]
    por_jugar = pend.drop(aplaz.index)
    return {"jornada": md, "partidos": len(p), "jugados": len(jug), "sin_cronica": sin,
            "por_jugar": [f"{r.home} - {r.away}" for r in por_jugar.itertuples()],
            "aplazados": [f"{r.home} - {r.away}" for r in aplaz.itertuples()],
            "cerrada": bool(len(jug) and 2 * len(jug) > len(p) and (archivo or not sin) and por_jugar.empty)}   # un adelantado suelto no cierra nada


def ultima_cerrada(m: pd.DataFrame | None = None) -> int | None:
    m = db.load_matches() if m is None else m
    cur = m[(m.season == _temporada(m)) & m.played]
    mds = sorted({int(x) for x in pd.to_numeric(cur.matchday, errors="coerce").dropna()}, reverse=True)
    for md in mds[:4]:
        if estado(md, m)["cerrada"]:
            return md
    return None


def jornadas_cerradas_archivo(m: pd.DataFrame | None = None) -> list[int]:
    """Jornadas de la temporada en curso cerradas en modo archivo (sin exigir crónicas), de la primera a la última."""
    m = db.load_matches() if m is None else m
    cur = m[(m.season == _temporada(m)) & m.played]
    mds = sorted({int(x) for x in pd.to_numeric(cur.matchday, errors="coerce").dropna()})
    return [md for md in mds if estado(md, m, archivo=True)["cerrada"]]


def archivo_falta(m: pd.DataFrame | None = None) -> list[int]:
    """Jornadas cerradas de la temporada sin resumen guardado (o con solo el antiguo, el de la lectura)."""
    m = db.load_matches() if m is None else m
    return [md for md in jornadas_cerradas_archivo(m) if not publico(cargar(md, m))]


def _ruta(md: int, m: pd.DataFrame | None = None):
    m = db.load_matches() if m is None else m
    return DIR / f"{_temporada(m)}-J{md:02d}.json"


def cargar(md: int | None = None, m: pd.DataFrame | None = None) -> dict | None:
    """El resumen de esa jornada o, sin jornada, el más reciente de la temporada."""
    m = db.load_matches() if m is None else m
    if md is None:
        fs = sorted(DIR.glob(f"{_temporada(m)}-J*.json"))
        path = fs[-1] if fs else None
    else:
        path = _ruta(md, m)
    if not path or not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None


def publico(J: dict | None) -> list[str]:
    """Las líneas que se enseñan al público: solo las de un resumen que cuenta el fútbol de la jornada."""
    return list(J.get("lineas") or []) if J and J.get("estilo") == "futbol" else []


def equipos_en(txt: str, equipos) -> list[str]:
    """Equipos que nombra una frase, por orden de aparición (del nombre más largo al más corto, para que «Atlético de
    Madrid» no cuente como «Madrid»)."""
    var = sorted({(v, t) for t in equipos for v in (t, nombres.corto(t)) if v}, key=lambda x: -len(x[0]))
    masc, pos = txt, {}
    for v, t in var:
        for m_ in re.finditer(rf"(?<!\w){re.escape(v)}(?!\w)", masc):
            pos.setdefault(t, m_.start())
            masc = masc[:m_.start()] + " " * len(v) + masc[m_.end():]
    return [t for t, _ in sorted(pos.items(), key=lambda x: x[1])]


# cómo se nombra a un club en los textos además de su nombre y su corto («la Real», «el Dépor»)
_EN_TEXTO = {"Real Sociedad": [r"(?<=\b[Ll]a )Real(?! Madrid)(?! Sociedad)"], "Deportivo de La Coruña": [r"Dépor", r"Deportivo"],
             "Atlético de Madrid": [r"Atleti"], "Athletic Club": [r"Athletic"], "Celta de Vigo": [r"Celta"],
             "Real Betis": [r"Betis"], "Rayo Vallecano": [r"Rayo"]}


def resalta(html_: str, equipos) -> str:
    """Equipos y marcadores en negrita dentro de un texto corto de tarjeta (18/12/2026, boceto C: «como un periódico»).
    `html_` ya viene escapado (y quizá con los jugadores enlazados): solo se toca el texto fuera de etiquetas y de enlaces.
    Los equipos se buscan por su nombre, su corto y cómo se les llama en los textos; el artículo («el», «la») no va en negrita."""
    pats = []
    for t in equipos or []:
        for v in {t, nombres.corto(t)}:
            if v:
                pats.append(rf"(?<!\w){re.escape(v)}(?!\w)")
        pats += _EN_TEXTO.get(t, [])
    pats.sort(key=len, reverse=True)
    rx = re.compile("|".join(pats + [r"(?<![\d,.'])\d{1,2}-\d{1,2}(?![\d'])"]))
    out, dentro = [], 0
    for trozo in re.split(r"(<[^>]+>)", html_):
        if trozo.startswith("<"):
            if re.match(r"<a[\s>]", trozo):
                dentro += 1
            elif trozo.startswith("</a"):
                dentro = max(0, dentro - 1)
            out.append(trozo)
        else:
            out.append(trozo if dentro or not trozo else rx.sub(lambda m: f"<b class='k mq'>{m.group(0)}</b>" if re.fullmatch(r"\d{1,2}-\d{1,2}", m.group(0)) else f"<b class='k'>{m.group(0)}</b>", trozo))
    return "".join(out)


def ordinal(n) -> str:
    """«8.º» con la «º» en otra letra y volada (en Anton se leía «8.0»; 20/12/2026). Clase `ord` en tema.CSS_COHER."""
    return f"{n}.<sup class='ord'>º</sup>"


def dato_html(txt: str, marcador: bool = True) -> str:
    """La cifra que se enseña en grande en la tarjeta: el primer marcador de la frase o, si no hay (o no vale: `marcador`
    falso), su primera cifra con unidad."""
    m_ = re.search(r"(?<![\d,.])(\d{1,2})-(\d{1,2})(?![\d'])", txt) if marcador else None
    if m_:
        return f"<b class='j5k-d'>{m_.group(1)}<i>-</i>{m_.group(2)}</b>"
    m_ = re.search(r"(?<![\d,.])(\d+(?:,\d+)?) (goles|puntos|victorias|derrotas|empates|partidos|tiros)", txt)
    return f"<b class='j5k-d'>{m_.group(1)}<small>{m_.group(2)}</small></b>" if m_ else ""


_JUGADOS: dict = {}


def _jugados(equipos) -> list[tuple]:
    """Partidos jugados de la temporada en curso de la liga de esos equipos: (jornada, fecha, local, visitante, goles,
    goles). La Portada pinta las dos ligas en la misma pasada, así que se mira en las dos bases y vale la que los tiene."""
    import sqlite3
    if not _JUGADOS:
        for nombre, p in (("1", config.ROOT / "data" / "futbol.db"), ("2", config.ROOT / "data" / "segunda" / "futbol.db")):
            try:
                with sqlite3.connect(p) as con:
                    rs = con.execute("SELECT season, matchday, date, home, away, fthg, ftag FROM matches WHERE played = 1").fetchall()
            except sqlite3.Error:
                rs = []
            if rs:
                t = max(r[0] for r in rs)
                _JUGADOS[nombre] = [(r[1], r[2], r[3], r[4], int(r[5]), int(r[6])) for r in rs if r[0] == t and r[5] is not None]
    eq = set(equipos)
    mejor = max(_JUGADOS.values(), key=lambda L: sum(1 for x in L[:400] if x[2] in eq), default=[])
    return mejor


def partido_de(txt: str, equipos, md: int | None = None) -> tuple | None:
    """El partido del marcador de una frase («El Valencia ganó 0-3 en Getafe» → Getafe 0-3 Valencia): local, visitante y
    goles en el orden del partido, aunque la frase ponga primero al ganador."""
    m_ = re.search(r"(?<![\d,.])(\d{1,2})-(\d{1,2})(?![\d'])", txt)
    if not m_:
        return None
    a, b = int(m_.group(1)), int(m_.group(2))
    nom = set(equipos_en(txt, equipos))
    c = [x for x in _jugados(equipos) if x[2] in nom and x[3] in nom and {(x[4], x[5]), (x[5], x[4])} & {(a, b)}
         and (md is None or x[0] is None or x[0] != x[0] or int(x[0]) == int(md))]
    if not c:
        # el marcador de la frase no es el final de ningún partido («igualó un 2-0 en Oviedo»): si la jornada tiene un solo
        # partido entre dos equipos que nombra la frase, va su resultado real (Oviedo 2-2 Celta B), no el «2-0»
        if md is None:
            return None
        de_md = [x for x in _jugados(equipos) if x[0] == x[0] and x[0] is not None and int(x[0]) == int(md)]
        c = [x for x in de_md if x[2] in nom and x[3] in nom]
        if len(c) == 1:
            return c[0][2], c[0][3], c[0][4], c[0][5]
        # la frase nombra a uno solo («El Barça ganó 0-6 en La Rosaleda», 18/12/2026): si la jornada tiene un único
        # partido suyo con ese marcador exacto, es ese (antes salía el 0-6 con los escudos del Barça y del Madrid)
        c = [x for x in de_md if (x[2] in nom or x[3] in nom) and {(x[4], x[5]), (x[5], x[4])} & {(a, b)}]
        return (c[0][2], c[0][3], c[0][4], c[0][5]) if len(c) == 1 else None
    x = max(c, key=lambda x: ((x[4], x[5]) == (a, b), str(x[1])))   # mejor el que cuadra en el orden escrito; si no, el último
    return x[2], x[3], x[4], x[5]


def _es_final(txt: str, nom, equipos, md) -> bool:
    """¿El primer marcador de la frase es el resultado final de un partido de esa jornada de alguno de los equipos que nombra?"""
    m_ = re.search(r"(?<![\d,.])(\d{1,2})-(\d{1,2})(?![\d'])", txt)
    if not m_:
        return False
    a, b = int(m_.group(1)), int(m_.group(2))
    return any((x[2] in nom or x[3] in nom) and {(x[4], x[5]), (x[5], x[4])} & {(a, b)}
               for x in _jugados(equipos) if x[0] == x[0] and x[0] is not None and int(x[0]) == int(md))


def _puestos(nom, equipos, md) -> list[tuple]:
    """(equipo, puesto antes, puesto después) de los equipos nombrados que cambiaron de puesto en la jornada `md`, los que
    más se movieron primero (máximo dos)."""
    if md is None:
        return []
    J = _jugados(equipos)
    if not J:
        return []
    df = pd.DataFrame([{"home": x[2], "away": x[3], "fthg": x[4], "ftag": x[5], "md": x[0]} for x in J])
    # la tabla justo después de la jornada `md` frente a la de justo antes, solo con los partidos hasta ella (comparar con todo
    # lo jugado hoy mezclaba la jornada siguiente y los partidos adelantados)
    mdf = df.md.astype(float)
    ahora = _tabla(df[mdf <= float(md)])
    antes = _tabla(df[mdf < float(md)])
    mov = [(t, antes[t][0], ahora[t][0]) for t in nom if t in antes and t in ahora and antes[t][0] != ahora[t][0]]
    mov.sort(key=lambda x: -abs(x[1] - x[2]))
    return mov[:2]


def tarjetas_html(lineas, equipos, img, esc, md: int | None = None, enlaza=None, linea=None) -> str:
    """Las líneas del resumen, una tarjeta por línea: escudos de los equipos que nombra, la cifra en grande y la frase.
    `img(equipo)` pinta el escudo y `esc` escapa el texto (cada página tiene los suyos); `enlaza`, si se da, pinta la
    frase con los nombres de los jugadores enlazados a su ficha, y `linea`, la línea de goles bajo el marcador. Si la cifra es un marcador, sus dos escudos van en el
    orden del partido (local y visitante) y un tercer equipo que nombre la frase va aparte y más pequeño (11/12/2026:
    «Valencia, Getafe y Levante · 0-3» se leía como si el Valencia hubiera perdido 0-3)."""
    out = ""
    vistos: set = set()
    for i, l in enumerate(lineas, 1):
        nom = equipos_en(l, equipos)
        p = partido_de(l, equipos, md)
        mov = None
        if p and (p[0], p[1]) in vistos:
            # 20/12/2026: el mismo partido ya salió en otra tarjeta con su marcador grande; esta historia es de la tabla y
            # lleva su propia cifra (los puestos de quien sube o baja, con sus escudos), no el marcador repetido
            mov = _puestos(nom, equipos, md)
            if mov:
                # el protagonista es de quien habla la frase («el Levante sale del descenso»), no el rival que también se mueve
                _vb = r"(?:sube|sale|baja|cae|entra|pasa|salta|escala|adelanta|supera|deja|se queda|queda|se mete|se hunde|recupera|cede|regresa|vuelve)"
                _suj = lambda t: any(re.search(rf"(?<!\w){re.escape(v)}\s+{_vb}\b", l) for v in (t, nombres.corto(t)) if v)
                mov.sort(key=lambda z: (not _suj(z[0]), -abs(z[1] - z[2])))
                cr = "".join(img(t) for t, _, _ in mov)
                dato = f"<b class='j5k-d'><span>{ordinal(mov[0][1])}</span><i>→</i><span>{ordinal(mov[0][2])}</span><small>{esc(mov[0][0])}</small></b>"
            else:
                cr, dato = "".join(img(t) for t in nom[:3]), dato_html(l, marcador=False)
        elif p:
            vistos.add((p[0], p[1]))
            otros = [t for t in nom if t not in p[:2]][:1]
            cr = (img(p[0]) + img(p[1]) + (f"<span class='j5k-x' title='También sale: {esc(otros[0])}'>{img(otros[0])}</span>" if otros else ""))
            dato = f"<b class='j5k-d'>{p[2]}<i>-</i>{p[3]}</b>"
            if linea:     # `linea(local, visitante)`: la línea pequeña con el minuto de cada gol, debajo del marcador
                dato += linea(p[0], p[1]) or ""
        else:   # con la jornada sabida, un marcador que no es el final de un partido de los equipos que nombra no va en grande
            cr, dato = "".join(img(t) for t in nom[:3]), dato_html(l, marcador=md is None or _es_final(l, nom, equipos, md))
        out += f"<div class='j5k'><span class='j5k-t'><span class='j5k-c'>{cr}</span><em>{i}</em></span>{dato}<p>{resalta(enlaza(l) if enlaza else esc(l), equipos)}</p></div>"
    return out


def cifras_html(js) -> str:
    """La jornada en cifras: goles, goles por partido y cómo se repartieron los resultados. `js` = [partidos, goles,
    victorias locales, empates, victorias visitantes]."""
    if not js or not js[0]:
        return ""
    n, g, L, E, V = js
    seg = "".join(f"<span class='{c}' style='flex:{v}'></span>" for c, v in (("l", L), ("x", E), ("v", V)) if v)
    return (f"<div class='j5-n'><span><b>{g}</b><small>goles</small></span><span><b>{g / n:.1f}".replace(".", ",") + "</b><small>por partido</small></span></div>"
            f"<div class='j5-r' role='img' aria-label='{L} {"victoria local" if L == 1 else "victorias locales"}, {E} {"empate" if E == 1 else "empates"} y {V} {"victoria visitante" if V == 1 else "victorias visitantes"}'>"
            f"<div class='j5-b'>{seg}</div><div class='j5-l'><span class='l'>Gana el local<b>{L}</b></span><span class='x'>Empate<b>{E}</b></span><span class='v'>Gana el visitante<b>{V}</b></span></div></div>")


def falta(m: pd.DataFrame | None = None) -> int | None:
    """La última jornada cerrada, si aún no tiene resumen (o solo tiene el antiguo, que hablaba de la lectura)."""
    m = db.load_matches() if m is None else m
    md = ultima_cerrada(m)
    return md if md is not None and not publico(cargar(md, m)) else None


def _seccion(txt: str, nombre: str) -> str:
    """Un apartado de la crónica («Resultado: …» o «**Resultado:** …») hasta el apartado siguiente."""
    k = re.search(rf"(?:\*\*)?{nombre}(?:\s*\([^)]*\))?:(?:\*\*)?\s*(.+?)(?=\s*(?:\*\*)?(?:Previsión|Resultado|Comparación|Lección)(?:\s*\([^)]*\))?:|\Z)",
                  txt or "", re.S)
    return k.group(1).strip() if k else ""


def _tabla(p: pd.DataFrame) -> dict:
    """Clasificación con los partidos dados: equipo → (puesto, puntos, jugados). Mismo orden que el panel."""
    st: dict = {}
    for r in p.itertuples():
        for t, gf, ga in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
            d = st.setdefault(t, {"pj": 0, "pts": 0, "dg": 0, "gf": 0})
            d["pj"] += 1; d["dg"] += int(gf - ga); d["gf"] += int(gf); d["pts"] += 3 if gf > ga else (1 if gf == ga else 0)
    orden = sorted(st, key=lambda t: (-st[t]["pts"], -st[t]["dg"], -st[t]["gf"]))
    return {t: (i, st[t]["pts"], st[t]["pj"]) for i, t in enumerate(orden, 1)}


def tabla_jornada(m: pd.DataFrame, md: int) -> tuple[dict, dict]:
    """Clasificación antes y después de la jornada `md` (la temporada en curso de `m`), con el mismo corte que el paquete
    del resumen: un partido adelantado suelto no mueve el «antes»."""
    cur = m[(m.season == _temporada(m)) & m.played]
    jug = cur[cur.matchday == md]
    if jug.empty:
        return {}, {}
    fin = jug.date.max()
    ini = jug[jug.date >= fin - pd.Timedelta(days=5)].date.min()
    antes = _tabla(cur[(cur.date < ini) & ~cur.match_id.isin(jug.match_id)])
    return antes, _tabla(cur[(cur.date <= fin) | cur.match_id.isin(jug.match_id)])


def historia_tag(txt: str, p: tuple | None, lider: str = "") -> str:
    """La etiqueta de una historia de la jornada, por lo que cuenta la frase."""
    low = txt.lower()
    if p and ("después de ir perdiendo" in low or "remont" in low):
        return "La remontada"
    if lider and p and lider in p[:2] and "líder" in low:
        return "El líder"
    if p and abs(p[2] - p[3]) >= 3:
        return "La goleada"
    if "descenso" in low or "último" in low or "colista" in low:
        return "Abajo"
    if "seguidas" in low or "sin perder" in low or "sin ganar" in low:
        return "La racha"
    if "sube" in low:
        return "Sube"
    return "La jornada"


def _racha(cur: pd.DataFrame, team: str) -> str:
    """La racha del equipo con sus partidos jugados (los dados): victorias, derrotas, sin ganar o sin perder seguidos."""
    g = cur[(cur.home == team) | (cur.away == team)].sort_values("date")
    res = ["G" if (r.fthg > r.ftag) == (r.home == team) and r.fthg != r.ftag else ("E" if r.fthg == r.ftag else "P") for r in g.itertuples()]
    if not res:
        return ""
    def cuenta(ok):
        n = 0
        for x in reversed(res):
            if not ok(x):
                break
            n += 1
        return n
    gan, per = cuenta(lambda x: x == "G"), cuenta(lambda x: x == "P")
    sin_ganar, sin_perder = cuenta(lambda x: x != "G"), cuenta(lambda x: x != "P")
    if gan >= 3:
        return f"{gan} victorias seguidas"
    if per >= 3:
        return f"{per} derrotas seguidas"
    if sin_perder >= 5:
        return f"{sin_perder} partidos sin perder"
    if sin_ganar >= 5:
        return f"{sin_ganar} partidos sin ganar"
    return ""


def _fin_de_semana(jug: pd.DataFrame) -> tuple:
    """La ventana de cinco días con más partidos de la jornada (el fin de semana de siempre; la más temprana si empatan):
    (primer día, último día). Lo que cae fuera es adelantado o aplazado."""
    fechas = sorted(pd.Timestamp(d) for d in jug.date)
    ini = max(fechas, key=lambda d: (sum(1 for x in fechas if d <= x <= d + pd.Timedelta(days=4)), -d.value))
    return ini, ini + pd.Timedelta(days=4)


def paquete(md: int, archivo: bool = False) -> str:
    """Todo lo que el redactor y el revisor pueden usar: el fútbol de la jornada (resultados, goles, rachas y
    clasificación antes y después). Nada de nuestras previsiones ni de cómo nos fue.

    Con `archivo` (jornadas antiguas, para el archivo de todas las jornadas) la clasificación se cuenta por jornada y no por
    fechas: antes = jugados de jornadas anteriores a `md`; después = jugados de jornadas hasta `md`."""
    from . import analyst
    m = db.load_matches()
    st = estado(md, m, archivo=archivo)
    cur = m[(m.season == _temporada(m)) & m.played]
    jor = partidos(md, m)
    jug = jor[jor.played]
    fin = jug.date.max()
    if archivo:
        mdn = pd.to_numeric(cur.matchday, errors="coerce")
        antes = _tabla(cur[mdn < md])
        hasta = cur[mdn <= md].sort_values("date")
        w_ini, w_fin = _fin_de_semana(jug)
    else:
        ini = jug[jug.date >= fin - pd.Timedelta(days=5)].date.min()      # un adelantado suelto no mueve el «antes»
        antes = _tabla(cur[(cur.date < ini) & ~cur.match_id.isin(jug.match_id)])
        hasta = cur[(cur.date <= fin) | cur.match_id.isin(jug.match_id)]
    despues = _tabla(hasta)
    n = len(despues)
    zonas = ("ascenso directo: 1.º y 2.º; playoff: del 3.º al 6.º; descenso: los cuatro últimos" if config.SEGUNDA
             else "Champions: del 1.º al 4.º; Europa: 5.º y 6.º; descenso: los tres últimos")
    out = [f"# {config.LEAGUE_SHORT} · jornada {md} · paquete para «La jornada en cinco líneas»" + (" (ARCHIVO)" if archivo else ""), "",
           f"Partidos jugados: {st['jugados']} de {st['partidos']}."
           + (f" Aplazados (no cuentan): {', '.join(st['aplazados'])}." if st["aplazados"] else "")
           + (f" POR JUGAR: {', '.join(st['por_jugar'])}." if st["por_jugar"] else "")
           + (f" SIN CRÓNICA: {', '.join(st['sin_cronica'])}." if st["sin_cronica"] and not archivo else ""), "",
           "Normas: de tres a cinco líneas, una frase cada una, de 240 caracteres como mucho. Cuenta el fútbol de la jornada: "
           "quién sube y quién baja, las sorpresas, las goleadas, las rachas que siguen o se cortan y cómo queda la tabla por "
           "arriba y por abajo. Solo hechos que estén en este paquete. No se habla de nosotros: ni lecturas, ni previsiones, "
           "ni aciertos o fallos, ni porcentajes, ni apuestas o cuotas. Frases de periódico sobrio, sin adjetivos de relleno. "
           "Los equipos, como se habla («el Barça», «el Atlético», «el Madrid»; nunca «el Barcelona»), y del uno al nueve en letra "
           "(«cinco puntos», no «5 puntos»), salvo marcadores, fechas y minutos. "
           "Cada línea va en una tarjeta aparte en la Portada: tiene que entenderse sola, con su propio sujeto, sin «Detrás,», "
           "«Ese punto…», «También» ni nada que dependa de la línea anterior.", ""]
    if archivo:
        out[-1:] = ["Es un resumen de ARCHIVO: la jornada ya pasó. Los puestos y los puntos son los de entonces (los de la tabla de "
                    "cerrar esta jornada, no los de hoy) y las líneas van en pasado, sin hablar de «hoy», «ahora» ni «actualmente». "
                    "Los partidos de la jornada jugados fuera de su fin de semana llevan la nota «aplazado» o «adelantado» con su fecha: "
                    "si una línea los cuenta, que lo diga.", ""]
    gl = int(jug.fthg.sum() + jug.ftag.sum())
    loc, emp, vis = int((jug.fthg > jug.ftag).sum()), int((jug.fthg == jug.ftag).sum()), int((jug.fthg < jug.ftag).sum())
    out += ["## La jornada en números",
            f"Goles: {gl} en {len(jug)} partidos. Victorias locales: {loc}. Empates: {emp}. Victorias visitantes: {vis}.", ""]
    try:
        ps = db.query("select match_id, team, player, totalGoals, redCards from player_stats where match_id in (%s)"
                      % ",".join("?" * len(jug)), tuple(jug.match_id))
    except Exception:
        ps = pd.DataFrame(columns=["match_id", "team", "player", "totalGoals", "redCards"])
    try:
        pg = db.query("select match_id, minuto, side, propia from pbp_goals where match_id in (%s)" % ",".join("?" * len(jug)), tuple(jug.match_id))
    except Exception:
        pg = pd.DataFrame(columns=["match_id", "minuto", "side", "propia"])
    num = lambda x: "" if pd.isna(x) else str(int(x))
    out.append("## Partidos")
    for r in jug.itertuples():
        nota = ""
        if archivo:
            d = pd.Timestamp(r.date)
            if d > w_fin:
                nota = f" — aplazado, se jugó el {d:%d/%m}"
            elif d < w_ini:
                nota = f" — adelantado, se jugó el {d:%d/%m}"
        out.append(f"### {r.home} {int(r.fthg)}-{int(r.ftag)} {r.away} ({pd.Timestamp(r.date):%d/%m}){nota}")
        sin = "sin partidos, 0 puntos" if archivo else "sin partidos"
        pos = lambda t: (f"{t} {antes[t][0]}.º con {antes[t][1]} puntos" if t in antes else f"{t} {sin}")
        out.append(f"Antes de la jornada: {pos(r.home)}; {pos(r.away)}.")
        if not pd.isna(r.hthg):
            out.append(f"Al descanso: {int(r.hthg)}-{int(r.htag)}.")
        g = pg[pg.match_id == r.match_id].sort_values("minuto")
        if len(g):
            mins = lambda side: ", ".join(f"{int(x.minuto) + 1 if x.minuto < 90 else 90}'" + (" (propia puerta)" if x.propia else "")
                                          for x in g[g.side == side].itertuples())
            out.append(f"Minutos de los goles: {r.home}: {mins('home') or 'ninguno'}; {r.away}: {mins('away') or 'ninguno'}.")
        q = ps[ps.match_id == r.match_id]
        gol = q[q.totalGoals > 0]
        if len(gol):
            out.append("Goleadores: " + "; ".join(f"{x.player} ({x.team}{', ' + str(int(x.totalGoals)) if x.totalGoals > 1 else ''})" for x in gol.itertuples()) + ".")
        roj = q[q.redCards > 0]
        if len(roj):
            out.append("Expulsados: " + "; ".join(f"{x.player} ({x.team})" for x in roj.itertuples()) + ".")
        if not pd.isna(r.hs):
            out.append(f"Tiros (a puerta): {r.home} {num(r.hs)} ({num(r.hst)}); {r.away} {num(r.as_)} ({num(r.ast)}). Córners: {num(r.hc)}-{num(r.ac)}.")
        rs = [f"{t}, {x}" for t in (r.home, r.away) for x in [_racha(hasta, t)] if x]
        if rs:
            out.append("Rachas tras el partido: " + "; ".join(rs) + ".")
        t = _seccion((analyst.load_cronica(r.match_id) or {}).get("cronica", ""), "Resultado")
        if t:
            out.append(f"Cómo fue (de nuestra crónica): {t}")
        out.append("")
    out += [f"## Clasificación antes y después de la jornada ({zonas})"
            + (f"\nLa tabla «después» es la de cerrar la jornada {md}: los partidos jugados " + ("de la jornada 1" if md == 1 else f"de las jornadas 1 a {md}") + ", sea cuando sea que se jugaran."
               if archivo else ""),
            "Puesto después (puesto antes) · equipo · puntos después (antes) · partidos jugados"]
    for t, (i, pts, pj) in sorted(despues.items(), key=lambda kv: kv[1][0]):
        a = antes.get(t)
        mov = "" if not a or a[0] == i else (f", sube {a[0] - i}" if a[0] > i else f", baja {i - a[0]}")
        out.append(f"{i}.º ({a[0] if a else '-'}.º{mov}) · {t} · {pts} ({a[1] if a else 0}) · {pj}")
    # partidos de jornadas anteriores (aplazados) jugados después del cierre: cambian la tabla de hoy, así que el
    # redactor no puede dar un puesto actual sin contarlos (lo vio el redactor de la jornada 17 de Segunda, 10/12/2026)
    luego = cur[(cur.date > fin) & ~cur.match_id.isin(jug.match_id)]
    if len(luego) and not archivo:
        out += ["", "## Jugados después de la jornada (cambian la clasificación de hoy)",
                "La tabla de arriba es la del cierre de la jornada. Si una línea habla del puesto de ahora, ten en cuenta estos:"]
        out += [f"- {pd.Timestamp(r.date):%d/%m}: {r.home} {int(r.fthg)}-{int(r.ftag)} {r.away} (jornada {int(r.matchday)})"
                for r in luego.sort_values("date").itertuples()]
    return "\n".join(out)


def huella(doc: dict) -> str:
    return hashlib.sha256(json.dumps({"lineas": doc.get("lineas")}, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def validar(doc: dict) -> list[str]:
    ls = doc.get("lineas")
    if not (isinstance(ls, list) and all(isinstance(x, str) for x in ls)):
        return ["falta 'lineas' (lista de frases)"]
    errs = []
    if not MIN_LINEAS <= len(ls) <= MAX_LINEAS:
        errs.append(f"deben ser de {MIN_LINEAS} a {MAX_LINEAS} líneas (hay {len(ls)})")
    for i, x in enumerate(ls, 1):
        if not 30 <= len(x.strip()) <= MAX_LARGO:
            errs.append(f"línea {i}: entre 30 y {MAX_LARGO} caracteres (tiene {len(x.strip())})")
        if not x.strip().endswith((".", "?", "!")):
            errs.append(f"línea {i}: debe ser una frase completa, con su punto")
        bad = [w for w in VETADAS if w in x.lower()]
        if bad:
            errs.append(f"línea {i}: el resumen no habla de apuestas ni de cuotas ({', '.join(bad)})")
        prop = sorted({k.group(0).lower() for k in PROPIAS.finditer(x)})
        if prop:
            errs.append(f"línea {i}: el resumen cuenta el fútbol de la jornada, no cómo nos fue ({', '.join(prop)})")
    return errs


def guardar_revision(md: int, veredicto: dict, doc: dict) -> str:
    from . import revision
    errs = revision.validar(veredicto)
    if errs:
        raise ValueError("; ".join(errs))
    m = db.load_matches()
    v = {**veredicto, "jornada": md, "huella": huella(doc), "hecha": pd.Timestamp.now(tz="UTC").isoformat()}
    d = DIR / "revisiones"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{_temporada(m)}-J{md:02d}__{v['hecha'][:19].replace(':', '')}.json"
    path.write_text(json.dumps(v, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(path)


def vigente(md: int, doc: dict) -> tuple[bool, str]:
    """¿Hay una revisión de este texto exacto sin afirmaciones falsas ni sin fuente?"""
    from . import revision
    m = db.load_matches()
    h, revs = huella(doc), []
    for f in sorted((DIR / "revisiones").glob(f"{_temporada(m)}-J{md:02d}__*.json")):
        try:
            v = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if v.get("huella") == h:
            revs.append(v)
    if not revs:
        return False, ("No hay revisión de este texto. Pasa el paquete (`jornada-resumen paquete`) y el resumen a un agente nuevo, "
                       "guarda su veredicto con `jornada-resumen revision` y vuelve a guardar. Cualquier cambio pide revisarlo otra vez.")
    b = revision.bloqueantes(revs[-1])
    if b:
        return False, "La revisión encontró afirmaciones que no se sostienen:\n- " + "\n- ".join(
            f"[{a['estado']}] {a['texto']}" + (f" → {a['correccion']}" if a.get("correccion") else "") for a in b)
    return True, f"Revisado: {len(revs[-1]['afirmaciones'])} afirmaciones comprobadas, ninguna falsa ni sin fuente."


def guardar(md: int, doc: dict, archivo: bool = False) -> str:
    """Guarda el resumen. Con `archivo` (jornadas antiguas sin crónica) no se exigen las crónicas, solo que todos los
    partidos estén jugados o aplazados, y el fichero lleva `"archivo": true`."""
    m = db.load_matches()
    errs = validar(doc)
    st = estado(md, m, archivo=archivo)
    if not st["cerrada"]:
        errs.append("la jornada no está cerrada"
                    + (f": por jugar {', '.join(st['por_jugar'])}" if st["por_jugar"] else "")
                    + (f"; sin crónica {', '.join(st['sin_cronica'])}" if st["sin_cronica"] and not archivo else ""))
    if errs:
        raise ValueError("; ".join(errs))
    ok, motivo = vigente(md, doc)
    if not ok:
        raise ValueError("No se guarda sin revisión independiente. " + motivo)
    out = {"liga": config.LEAGUE_SHORT, "temporada": _temporada(m), "jornada": md, "estilo": "futbol",
           "lineas": [x.strip() for x in doc["lineas"]],
           "revision": huella(doc), "created_at": pd.Timestamp.now(tz="UTC").isoformat()}
    if archivo:
        out["archivo"] = True
    prev = cargar(md, m) or {}
    vieja = prev.get("lectura") or (prev.get("lineas") if prev.get("estilo") != "futbol" else None)
    if vieja:
        out["lectura"] = vieja          # el resumen antiguo (cómo leímos la jornada) se conserva para Interno
    DIR.mkdir(parents=True, exist_ok=True)
    path = _ruta(md, m)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(path)
