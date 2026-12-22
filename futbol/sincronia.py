"""Sincronía de lo publicado: que un mismo dato salga igual en todas las páginas y en todos sus sitios.

Lee los HTML ya compilados (sin navegador, una pasada por fichero) y cruza lo que enseñan con la base y entre sí:
día, hora, 1 X 2, las dos apuestas, «La apuesta de la jornada», marcadores, goleadores, clasificación, goleadores y
asistentes de la temporada, bajas, entrenador y canal de televisión. Solo lee; lo que no encuentra en una página no
cuenta como diferencia (salvo las apuestas y el canal en los sitios que siempre los llevan).
"""
from __future__ import annotations

import html
import json
import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict

import pandas as pd
from lxml import etree

from . import config

ROOT = config.ROOT
# (fichero dentro de reports/, nombre que se enseña, liga del fichero; None = lleva varias)
PAGINAS = (("panel.html", "Primera", "1"), ("segunda/panel.html", "Segunda", "2"), ("ligaf/panel.html", "Liga F", "F"),
           ("portada/panel.html", "Portada", None), ("quiniela/panel.html", "Quiniela", None),
           ("interno/panel.html", "Interno", "1"), ("segunda/interno/panel.html", "Interno Segunda", "2"))
LIGAS = {"1": "Primera", "2": "Segunda", "F": "Liga F"}
MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
SIN_HORA, NADA = "sin hora", "(no sale)"
_RE_XSEC = re.compile(r"""<script\b[^>]*type=["']text/x-sec["'][^>]*data-sec=["']([^"']+)["'][^>]*>(.*?)</script>""", re.S)


def abrir_fichas(texto: str) -> str:
    """Las fichas cerradas, listas para leer. Hoy van en <template data-sec>, que el lector ya recorre; si pasan a
    <script type="text/x-sec"> con el contenido escapado, se deshace aquí (único sitio que hay que tocar)."""
    if "text/x-sec" not in texto:
        return texto

    def abre(m):
        c = m.group(2)
        c = html.unescape(c) if c.lstrip().startswith("&lt;") else c.replace("<\\/", "</")
        return f'<template data-sec="{m.group(1)}">{c}</template>'

    return _RE_XSEC.sub(abre, texto)


def _arbol(texto: str):
    # el árbol simple de lxml (sin las clases de lxml.html), que es bastante más rápido con páginas de 17 MB
    return etree.fromstring(abrir_fichas(texto).encode("utf-8"), etree.HTMLParser(encoding="utf-8", huge_tree=True))


def _txt(el) -> str:
    return "".join(el.itertext(tag=etree.Element))


# ---------------------------------------------------------------------------- lectura de piezas sueltas
def _sin_tildes(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", str(s or "")) if not unicodedata.combining(c)).lower()


def _es(el, c: str) -> bool:
    return c in (el.get("class") or "").split()


def _q(el, tag: str, c: str = ""):
    """Los `tag` con la clase `c` dentro de `el` (recorrido directo: mucho más rápido que XPath en páginas de 17 MB)."""
    return [x for x in el.iter(tag) if x is not el and (not c or _es(x, c))]


def _uno(el, tag: str, c: str = ""):
    r = _q(el, tag, c)
    return r[0] if r else None


def _t(el) -> str:
    return " ".join(_txt(el).split()) if el is not None else ""


def _sid(href: str) -> str:
    h = (href or "").rsplit("#", 1)[-1]
    return h[:-6] if h.endswith("-final") else h


def _fecha(texto: str) -> str | None:
    """«Sábado 2 de enero», «sáb 2 ene» o «2027-01-02» → «2/1»."""
    s = _sin_tildes(texto)
    m = re.search(r"\b\d{4}-(\d\d)-(\d\d)\b", s)
    if m:
        return f"{int(m[2])}/{int(m[1])}"
    m = re.search(r"\b(\d{1,2}) (?:de )?(" + "|".join(MESES) + r")[a-z]*", s)
    return f"{int(m[1])}/{MESES.index(m[2]) + 1}" if m else None


def _hora(texto: str) -> str:
    m = re.search(r"\b(\d{1,2}):(\d\d)\b", texto or "")
    return f"{int(m[1]):02d}:{m[2]}" if m else SIN_HORA


def _iso(iso: str) -> pd.Timestamp:
    return pd.Timestamp(iso).tz_convert("Europe/Madrid")


def _pct(els) -> str | None:
    v = [re.sub(r"\D", "", _t(x)) for x in els]
    return "/".join(v) if len(v) == 3 and all(v) else None


def _marcador(texto: str) -> str | None:
    m = re.search(r"(\d+)\D*?(\d+)", texto or "")
    return f"{m[1]}-{m[2]}" if m else None


def _num(texto) -> str:
    return re.sub(r"(?<=\d)\.(?=\d{3}\b)", "", str(texto).strip()).lstrip("+") or "0"


def _equipo_de(el) -> str | None:
    """El equipo de un bloque, por su escudo (data-t)."""
    r = el.xpath(".//*[@data-t]")
    return r[0].get("data-t") if r else None


def _apuesta(fila) -> tuple[str, str] | None:
    """(selección, cuota) de una fila .rc-r."""
    b = fila.find(".//b")
    if b is None:
        return None
    partes = [s for s in b if s.tag == "span"]
    sel = " + ".join(" ".join((_txt(p)[1:] if p.find("i") is not None else _txt(p)).split())
                     for p in partes) if partes else _t(b)
    cu = [b for x in fila.iter("span") if _es(x, "rc-o") or _es(x, "rc-cu") for b in x.findall("b")]
    return sel, (_t(cu[0]) if cu else "")


# ---------------------------------------------------------------------------- lo que dice la base
def _partidos(liga: str) -> pd.DataFrame:
    """Los partidos de una liga con su identificador de ficha, fecha y hora de España."""
    if liga == "F":
        from .ligaf_panel import por_confirmar
        d = pd.DataFrame(json.loads((ROOT / "data" / "ligaf" / "partidos.json").read_text(encoding="utf-8")))
        ko = pd.to_datetime(d.date, utc=True).dt.tz_convert("Europe/Madrid")
        m = pd.DataFrame({"match_id": d.id.astype(str), "home": d.home, "away": d.away, "date": ko,
                          "played": d.played.astype(bool), "fthg": d.hg, "ftag": d.ag})
        m = m[m.date >= pd.Timestamp("2026-07-01", tz="Europe/Madrid")].copy()
        pc = por_confirmar(m)
        m["sid"] = "f-" + m.match_id
        m["hora"] = [SIN_HORA if p else f"{k:%H:%M}" for k, p in zip(m.date, pc)]
        m["matchday"] = 0
    else:
        from .recap import kickoff_utc
        from .report import slug
        with sqlite3.connect(f"file:{_base(liga) / 'futbol.db'}?mode=ro", uri=True) as con:
            m = pd.read_sql("SELECT match_id, season, matchday, date, time, home, away, played, fthg, ftag FROM matches", con)
        m["date"] = pd.to_datetime(m.date)
        m["played"] = m.played.astype(bool)
        m = m[m.season == m[m.played].season.max()].copy()
        ko = kickoff_utc(m).dt.tz_convert("Europe/Madrid")
        con_hora = m.time.notna() & (m.time.astype(str).str.strip() != "")
        m["hora"] = [f"{k:%H:%M}" if h else SIN_HORA for k, h in zip(ko, con_hora)]
        m["date"] = [k if h else d.tz_localize("Europe/Madrid") for k, h, d in zip(ko, con_hora, m.date)]
        m["sid"] = m.match_id.map(slug)
    m["dia"] = [f"{d.day}/{d.month}" for d in m.date]
    return m.sort_values("date")


def _base(liga: str):
    return ROOT / "data" / ("segunda" if liga == "2" else ".")


def _json(p, vacio):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return vacio


class Datos:
    """Lo que dice la base de cada liga: partidos a vigilar, 1 X 2, apuestas, clasificación, jugadores y bajas."""

    def __init__(self, avisos: list):
        from .equipos import tslug
        from . import bajas as BJ
        self.tslug = tslug
        self.m, self.prox, self.jug, self.partido, self.base = {}, {}, {}, {}, {}
        self.siguiente, self.nombres_eq, self.bajas, self.bajas_fecha = {}, {}, {}, {}
        self.jornada_f = {f"f-{k}": v.get("jornada") for k, v in _json(ROOT / "data" / "ligaf" / "apuestas.json", {}).items()}
        hoy = pd.Timestamp.now(tz="Europe/Madrid").normalize()
        for lg in LIGAS:
            try:
                m = _partidos(lg)
            except Exception as ex:
                avisos.append(("aviso", LIGAS[lg], f"Sincronía: no se pudieron leer los partidos de la base ({ex})."))
                continue
            self.m[lg] = m
            pend = m[~m.played & (m.date >= hoy - pd.Timedelta(days=1))]
            if lg == "F":
                self.prox[lg] = set(pend.sid.head(16))
            else:
                self.prox[lg] = set(pend[pend.matchday.isin(pend.matchday.drop_duplicates().head(2))].sid)
            pj = m[m.played]
            if lg == "F":
                self.jug[lg] = set(pj.tail(16).sid)
            else:
                ult = pj.groupby("matchday").date.max().sort_values().tail(2).index
                self.jug[lg] = set(pj[pj.matchday.isin(ult)].sid)
            for r in m.itertuples():
                self.partido[r.sid] = (lg, r)
            for t in set(m.home) | set(m.away):
                self.nombres_eq[(lg, tslug(t))] = t
                q = pend[(pend.home == t) | (pend.away == t)]
                if len(q):
                    self.siguiente[(lg, tslug(t))] = q.iloc[0].sid
            self._clasificacion(lg, pj)
            if lg != "F":
                for f, nombre in ((self._apuestas, "apuestas"), (self._jugadores, "jugadores")):
                    try:
                        f(lg, m)
                    except Exception as ex:
                        avisos.append(("aviso", LIGAS[lg], f"Sincronía: no se pudo leer la base de {nombre} ({ex})."))
                items = _json(_base(lg) / "bajas.json", [])
                def apuntadas(t, dia):   # las de bajas.json vigentes ese día
                    return {_sin_tildes(b["jugador"]).strip() for b in items if b["equipo"] == t and not b.get("banquillo")
                            and pd.Timestamp(b["desde"]) <= dia + pd.Timedelta(days=1) and BJ.sigue(b, dia)}

                for r in pend[pend.sid.isin(self.prox[lg])].itertuples():
                    for t in (r.home, r.away):
                        k = (r.sid, tslug(t))
                        self.bajas[k] = apuntadas(t, r.date.tz_localize(None))
                        # quien vuelve antes del partido sale en la ficha de equipo (la de hoy) y no en la del partido:
                        # es lo correcto y no cuenta como diferencia
                        self.bajas_fecha[k] = apuntadas(t, hoy.tz_localize(None)) ^ self.bajas[k]
        for sid, (lg, r) in self.partido.items():
            if sid in self.prox.get(lg, ()):
                self.base[(lg, sid, "día")] = r.dia
                self.base[(lg, sid, "hora")] = r.hora
            elif sid in self.jug.get(lg, ()):
                self.base[(lg, sid, "marcador")] = f"{int(r.fthg)}-{int(r.ftag)}"

    def _clasificacion(self, lg, pj):
        st = defaultdict(lambda: [0, 0, 0])
        for r in pj.itertuples():
            for t, a, b in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
                s = st[self.tslug(t)]
                s[0] += 1
                s[1] += int(a - b)
                s[2] += 3 if a > b else (1 if a == b else 0)
        for t, (n, dg, pts) in st.items():
            self.base[(lg, t, "partidos jugados")] = str(n)
            self.base[(lg, t, "diferencia de goles")] = str(dg)
            self.base[(lg, t, "puntos")] = str(pts)

    def _apuestas(self, lg, m):
        from .report import _sel_text, pct3
        with sqlite3.connect(f"file:{_base(lg) / 'futbol.db'}?mode=ro", uri=True) as con:
            picks = pd.read_sql("SELECT match_id, ptype, legs, odds, run_id, created_at FROM picks WHERE kind='live' "
                                "AND (ptype='recomendada' OR ptype LIKE 'partido%')", con)
            run = pd.read_sql("SELECT run_id FROM runs WHERE kind='live' ORDER BY created_at DESC LIMIT 1", con).run_id.iloc[0]
            cat = pd.read_sql("SELECT match_id, outcome, prob FROM catalog WHERE run_id=? AND market='1X2'", con, params=(run,))
        ult = picks.sort_values("created_at").groupby("match_id").run_id.last()
        for r in m[m.sid.isin(self.prox[lg])].itertuples():
            g = dict(zip(cat[cat.match_id == r.match_id].outcome, cat[cat.match_id == r.match_id].prob))
            if len(g) == 3:
                self.base[(lg, r.sid, "1 X 2")] = "/".join(str(v) for v in pct3([g["1"], g["X"], g["2"]]))
            if r.match_id not in ult.index:
                continue
            q = picks[(picks.match_id == r.match_id) & (picks.run_id == ult[r.match_id])]
            for tipo, nombre in (("recomendada", "recomendada"), ("partido2", "con más cuota")):
                x = q[q.ptype == tipo]
                sel, cu = NADA, NADA
                if len(x):
                    legs = json.loads(x.legs.iloc[-1])
                    sel = " + ".join(" ".join(_sel_text(l["market"], l["outcome"], r.home, r.away).split()) for l in legs)
                    cu = f"{x.odds.iloc[-1]:.2f}".replace(".", ",")
                self.base[(lg, r.sid, nombre)] = sel
                self.base[(lg, r.sid, "cuota " + nombre)] = cu

    def _jugadores(self, lg, m):
        with sqlite3.connect(f"file:{_base(lg) / 'futbol.db'}?mode=ro", uri=True) as con:
            p = pd.read_sql("SELECT match_id, player_id, totalGoals g, goalAssists a FROM player_stats", con)
        s = p[p.match_id.isin(set(m.match_id))].groupby("player_id")[["g", "a"]].sum()
        for pid, x in s.iterrows():
            self.base[(lg, str(pid), "goles")] = str(int(x.g))
            self.base[(lg, str(pid), "asistencias")] = str(int(x.a))


# ---------------------------------------------------------------------------- recogida de lo que enseña cada página
class Obs:
    def __init__(self, D: Datos):
        self.D, self.v, self.quien = D, defaultdict(list), {}

    def pon(self, lg, ref, dato, valor, sitio):
        if valor is not None and lg:
            self.v[(lg, ref, dato)].append((valor, sitio))

    def partido(self, sid, dato, valor, sitio, jugado=False):
        """Anota un dato de un partido si es de los vigilados (por jugar o recién jugado)."""
        x = self.D.partido.get(sid)
        if x and sid in (self.D.jug if jugado else self.D.prox).get(x[0], ()):
            self.pon(x[0], sid, dato, valor, sitio)

    def cuando(self, sid, texto, sitio, hora=True):
        self.partido(sid, "día", _fecha(texto), sitio)
        if hora:
            self.partido(sid, "hora", _hora(texto), sitio)

    def apuestas(self, sid, caja, sitio, completa=True):
        hay = set()
        for fila in _q(caja, "div", "rc-r"):
            a = _apuesta(fila)
            if not a:
                continue
            nombre = "recomendada" if "p" in (fila.get("class") or "").split() else "con más cuota"
            hay.add(nombre)
            self.partido(sid, nombre, a[0], sitio)
            self.partido(sid, "cuota " + nombre, a[1], sitio)
        for nombre in ("recomendada", "con más cuota"):
            if completa and nombre not in hay:
                self.partido(sid, nombre, NADA, sitio)

    def apuesta_jornada(self, sid, texto, sitio):
        """«La apuesta de la jornada»: partido y apuesta, comparados jornada a jornada."""
        x = self.D.partido.get(sid)
        if x and sid in self.D.prox.get(x[0], ()):
            jor = self.D.jornada_f.get(sid) if x[0] == "F" else int(x[1].matchday)
            self.pon(x[0], f"jornada {jor}", "apuesta de la jornada", f"{x[1].home}-{x[1].away}, {texto}", sitio)

    def racha(self, raiz, pagina):
        """Las casillas de racha: cada una lleva el marcador de su partido, con los goles del equipo delante."""
        for i in raiz.iter("i"):
            if i.get("data-p") is None:
                continue
            mar = _marcador(i.get("data-s"))
            if mar:
                if i.get("data-c") != "c":
                    mar = "-".join(reversed(mar.split("-")))
                self.partido(_sid(i.get("data-p")), "marcador", mar, f"{pagina}: casillas de racha", jugado=True)

    def bajas(self, sid, equipo, nombres, sitio):
        if (sid, equipo) in self.D.bajas:
            lg = self.D.partido[sid][0]
            self.pon(lg, f"{sid}|{equipo}", "bajas", frozenset(_sin_tildes(n).strip() for n in nombres), sitio)

    def entrenador(self, lg, equipo, nombre, sitio):
        if nombre:
            self.pon(lg, equipo, "entrenador", nombre.replace("(interino)", "").strip(), sitio)


def _clasif_fila(o, lg, eq, puesto, pj, dg, pts, sitio):
    for dato, v in (("puesto", puesto), ("partidos jugados", pj), ("diferencia de goles", dg), ("puntos", pts)):
        if v is not None:
            o.pon(lg, eq, dato, _num(re.sub(r"[.º]+$", "", str(v))), sitio)


def _lideres(o, lg, dato, filas, sitio):
    """filas = [(id de jugador, cifra)] en el orden en que salen: la cifra de cada uno y las cinco primeras cifras."""
    for pid, v in filas:
        o.pon(lg, pid, dato, _num(v), sitio)
    if len(filas) >= 5:
        o.pon(lg, "los cinco primeros", "cifras de " + dato, " ".join(_num(v) for _, v in filas[:5]), sitio)


def _nombres_baja(lis):
    out = []
    for li in lis:
        b = li.find(".//b")
        if b is not None:
            out.append(_t(b))
    return out


def lee_panel(o: Obs, raiz, lg: str, pag: str):
    """Primera, Segunda, Liga F e Interno."""
    D = o.D
    o.racha(raiz, pag)   # también las de «Tu equipo» y las tarjetas
    secs = {s.get("id"): s for s in raiz.iter("section") if s.get("id")}

    # Jornada: filas, Partido de la jornada, franja de bajas y «La apuesta de la jornada»
    jornadas = secs.get("jornadas")
    if jornadas is not None:
        for a in _q(jornadas, "a", "fx"):
            sid = _sid(a.get("href"))
            if "done" in (a.get("class") or "").split():
                o.partido(sid, "marcador", _marcador(_t(_uno(a, "span", "sc"))), f"{pag}: fila de Jornada", jugado=True)
                continue
            sitio = f"{pag}: fila de Jornada"
            o.partido(sid, "hora", _hora(_t(_uno(a, "span", "tm"))), sitio)
            if a.get("data-ko"):
                k = _iso(a.get("data-ko"))
                o.partido(sid, "día", f"{k.day}/{k.month}", sitio + " (cuenta interna)")
                o.partido(sid, "hora", f"{k:%H:%M}", sitio + " (cuenta interna)")
            dias = a.getparent().getprevious()
            if dias is not None and dias.get("data-day"):
                o.partido(sid, "día", _fecha(dias.get("data-day")), sitio)
            ox = _uno(a, "span", "ox")
            if ox is not None:
                v = [re.sub(r"\D", "", "".join(s.xpath("text()"))) for s in _q(ox, "span", "o")]
                o.partido(sid, "1 X 2", "/".join(v) if len(v) == 3 else None, sitio)
        for jd in (d for d in jornadas.findall("div") if _es(d, "jd")):
            hero = _uno(jd, "div", "ph-hero")
            sid = _sid(hero.get("data-href")) if hero is not None else ""
            if hero is not None:
                lee_hero(o, hero, sid, f"{pag}: Partido de la jornada")
            fr = _uno(jd, "div", "st-pl-d")
            if fr is not None:
                for caja in _q(fr, "div", "bjt"):
                    o.bajas(sid, _equipo_de(caja), _nombres_baja(_q(caja, "li", "bjc")), f"{pag}: franja del Partido de la jornada")
    for a in _q(raiz, "a", "potd"):
        sid = _sid(a.get("href"))
        pv = _uno(a, "span", "pv")
        x = D.partido.get(sid)
        if pv is not None and x and sid in D.prox.get(x[0], ()):
            o.apuesta_jornada(sid, _t(pv.find("b")), f"{pag}: La apuesta de la jornada")

    # Apuestas: casillas y billetes
    for b in _q(raiz, "button", "apk"):
        if "apk-j" in b.get("class").split():
            continue
        sid, sitio = _sid(b.get("data-m")), f"{pag}: casilla de Apuestas"
        o.cuando(sid, _t(_uno(b, "small")), sitio)
        r = _uno(b, "span", "apk-r")
        if r is not None:
            o.partido(sid, "recomendada", _t(r.find("b")), sitio)
            o.partido(sid, "cuota recomendada", _t(r.find("em")), sitio)
    for p in _q(raiz, "div", "apm"):
        if p.get("data-m") is None or _es(p, "apm-jug"):
            continue
        sid, sitio = _sid(p.get("data-m")), f"{pag}: billete de Apuestas"
        o.cuando(sid, _t(_uno(p, "small")), sitio)
        o.apuestas(sid, p, sitio)

    # fichas de partido
    for sec_id, s in secs.items():
        if not sec_id.startswith(("p-", "f-")) or sec_id.startswith(("ap-", "p-ap")):
            continue
        sid = _sid(sec_id)
        if sec_id.endswith("-final") or "jugada" in (s.get("class") or "").split():
            lee_ficha_jugada(o, s, sid, pag)
        else:
            lee_ficha(o, s, sid, pag)

    # clasificación: la de Jornada y las tablas de la pestaña Clasificación (van en un JSON)
    for caja in (d for d in raiz.iter("div") if d.get("id") == "clasificacion"):
        for i, tr in enumerate(caja.xpath(".//tbody/tr"), 1):
            td = tr.findall("td")
            if len(td) >= 5:
                _clasif_fila(o, lg, _equipo_de(tr), _t(td[0]), _t(td[2]), _t(td[3]), _t(td[4]), f"{pag}: clasificación de Jornada")
    for sc in (x for x in raiz.iter("script") if x.get("id") == "clasif-data"):
        for i, r in enumerate(json.loads(sc.text).get("general", []), 1):
            t, pj, _g, _e, _p, gf, gc, pts = r
            _clasif_fila(o, lg, D.tslug(t), i, pj, gf - gc, pts, f"{pag}: pestaña Clasificación de la ficha")

    # Equipos: tarjetas
    for c in (x for x in raiz.iter("div", "a") if _es(x, "tm-c")):
        eq = _equipo_de(c)
        sitio = f"{pag}: tarjeta de Equipos"
        m = re.search(r"(\d+)\s*pts\s*·\s*(\d+)\s*PJ", _t(_uno(c, "span", "m")))
        _clasif_fila(o, lg, eq, _t(_uno(c, "span", "p")) or None, m[2] if m else None, None, m[1] if m else None, sitio)
        te = _uno(c, "span", "te")
        if te is not None:
            o.entrenador(lg, eq, _t(te.find(".//a") if te.find(".//a") is not None else te).replace("Entrenador: ", ""), sitio)
        nx = _t(_uno(c, "span", "nx"))
        sid = D.siguiente.get((lg, eq))
        if nx and sid:
            r = D.partido[sid][1]
            casa = D.tslug(r.home) == eq
            o.partido(sid, "día", _fecha(nx), sitio)
            o.pon(lg, eq, "próximo partido en casa o fuera", nx.rsplit("·", 1)[-1].strip(), sitio)
            o.pon(lg, eq, "próximo partido en casa o fuera", "en casa" if casa else "fuera", "base")

    # «Tu equipo»
    for tpl in _q(raiz, "template", "tu-t"):
        a = _uno(tpl, "a", "tu-pr")
        if a is not None:
            sid, txt = _sid(a.get("href")), _t(a.find(".//span"))
            o.partido(sid, "hora", _hora(txt), f"{pag}: Tu equipo")
            if _fecha(txt) and "semana" not in txt:
                o.partido(sid, "día", _fecha(txt), f"{pag}: Tu equipo")
        d = _t(_uno(tpl, "div", "tu-d"))
        m = re.match(r"(\d+)\.\S*\s*·\s*(\d+) puntos? · (\d+) partidos?", d)
        if m:
            _clasif_fila(o, lg, tpl.get("data-t"), m[1], m[3], None, m[2], f"{pag}: Tu equipo")

    # fichas de equipo
    for sec_id, s in secs.items():
        if sec_id.startswith("t-") and "team" in (s.get("class") or "").split():
            lee_equipo(o, s, sec_id, lg, pag)

    # goleadores y asistentes
    for caja in (d for a_ in _q(raiz, "aside", "jside") for d in a_.findall("div") if _es(d, "ld1")):
        dato = "goles" if "goles" in _t(_uno(caja, "h4")) else "asistencias"
        a = _uno(caja, "a", "ld-top")
        if a is None:
            continue
        v = _uno(a, "span", "ld-v")
        filas = [(_sid(a.get("href")).replace("j/", ""), (v.text or "") if v is not None else "")]
        for li in _q(caja, "li"):
            p = _uno(li, "a", "pl")
            if p is not None:
                filas.append((_sid(p.get("href")).replace("j/", ""), _t(li.find("em"))))
        _lideres(o, lg, dato, filas, f"{pag}: líderes de Jornada")
    est = secs.get("est-jugadores")
    tabla = _uno(est, "table", "sortt") if est is not None else None
    if tabla is not None:
        cab = [_t(x) for x in tabla.xpath(".//thead//th")]
        col = {"goles": cab.index("Goles"), "asistencias": cab.index("Asist.")}
        filas = {k: [] for k in col}
        for tr in tabla.xpath(".//tbody/tr"):
            td = tr.findall("td")
            a = _uno(td[1], "a", "pl")
            if a is None:
                continue
            for k, i in col.items():
                filas[k].append((_sid(a.get("href")).replace("j/", ""), td[i].get("data-v")))
        for k, f in filas.items():
            _lideres(o, lg, k, sorted(f, key=lambda x: -float(x[1] or 0)), f"{pag}: tabla de Estadísticas")


def lee_hero(o: Obs, hero, sid, sitio):
    lab = _q(hero, "div", "ph-lab")
    if lab:
        txt = _t(lab[0].findall("span")[-1])
        if _fecha(txt):
            o.cuando(sid, txt, sitio)
    pl = _uno(hero, "div", "ph-pl")
    if pl is not None:
        o.partido(sid, "1 X 2", _pct(_q(pl, "b")), sitio)


def lee_ficha(o: Obs, s, sid, pag):
    """La ficha de un partido por jugar: cabecera, Resumen, Apuestas, historias, bajas."""
    if sid not in o.D.prox.get(o.D.partido.get(sid, ("",))[0], ()):
        return
    lg, r = o.D.partido[sid]
    eqs = (o.D.tslug(r.home), o.D.tslug(r.away))
    cab = _uno(s, "header", "fh")
    if cab is not None:
        sitio = f"{pag}: cabecera de la ficha"
        c = _uno(cab, "div", "fh-c")
        if c is not None and c.find("small") is not None:
            o.partido(sid, "día", _fecha(_t(c.find("small"))), sitio)
            o.partido(sid, "hora", _hora(_t(c.find("strong"))), sitio)
        o.partido(sid, "1 X 2", _pct([b for d in _q(cab, "div", "fh-p") for b in d.findall("b")]), sitio)
        tv = _uno(cab, "span", "fh-tv")
        if lg != "F":
            o.partido(sid, "canal de TV", _t(tv.find("b")) if tv is not None else NADA, sitio)
        for eq, lado in zip(eqs, ("h", "a")):
            caja = next((d for d in _q(cab, "div", "fh-t") if _es(d, lado)), None)
            if caja is None:
                continue
            co = _uno(caja, "small", "fh-co")
            if co is not None:
                o.entrenador(lg, eq, _t(co).replace("Entrenador:", ""), sitio)
            ps = _uno(caja, "small", "fh-ps")
            m = re.match(r"(\d+)\.\S*\s+(\d+) pts$", _t(ps))
            if m:
                _clasif_fila(o, lg, eq, m[1], None, None, m[2], sitio)
    for cls, nombre in (("rc-pn", "Resumen de la ficha"), ("apm-pn", "pestaña Apuestas de la ficha")):
        caja = _uno(s, "div", cls)
        if caja is not None:
            o.apuestas(sid, caja, f"{pag}: {nombre}")
    cov = _uno(s, "div", "hs-cov")
    if cov is not None:
        sitio = f"{pag}: historias de la previa"
        txt = _t(cov.find("h5"))
        if _fecha(txt):
            o.cuando(sid, txt, sitio)
        p3 = _uno(cov, "div", "hs-p3-l")
        if p3 is not None:
            o.partido(sid, "1 X 2", _pct(_q(p3, "b")), sitio)
    tk = _uno(s, "div", "hs-tk")
    if tk is not None:
        sitio = f"{pag}: historias (la apuesta)"
        m_, q = _uno(tk, "div", "hs-tk-m"), _uno(tk, "div", "hs-tk-q")
        if m_ is not None:
            o.partido(sid, "recomendada", _t(m_), sitio)
            o.partido(sid, "cuota recomendada", _t(q.find("b")) if q is not None else None, sitio)
        a = _uno(tk, "div", "hs-tk-a")
        if a is not None:
            o.partido(sid, "con más cuota", _t(a.find("b")), sitio)
            o.partido(sid, "cuota con más cuota", _t(a.find("i")), sitio)
    for cls, caja_c, fila_c, nombre in (("bj2-p", "bjt", "bjc", "bloque Bajas de la ficha"), (None, "hs-bj", "hs-bj-p", "historias (bajas)")):
        zona = _uno(s, "div", cls) if cls else s
        if zona is None:
            continue
        cajas = _q(zona, "div", caja_c)
        hay = {}
        for caja in cajas:
            filas = _q(caja, "li" if cls else "div", fila_c)
            hay[_equipo_de(caja)] = [_t(f.find(".//b")) for f in filas if f.find(".//b") is not None]
        if cls or cajas:
            for eq in eqs:
                o.bajas(sid, eq, hay.get(eq, []), f"{pag}: {nombre}")


def lee_ficha_jugada(o: Obs, s, sid, pag):
    cab = _uno(s, "header", "fh")
    if cab is None:
        return
    sitio = f"{pag}: cabecera de la ficha jugada"
    hsc = _uno(cab, "div", "hsc")
    mar = _marcador(_t(hsc)) if hsc is not None else None
    o.partido(sid, "marcador", mar, sitio, jugado=True)
    listas = []
    for lado in ("h", "a"):
        lis = [li for d in _q(cab, "div", "fh-t") if _es(d, lado) for ul in _q(d, "ul", "fh-gl") for li in ul.findall("li")]
        goles = Counter()
        for li in lis:
            txt = _t(li)
            n = len(re.findall(r"\d+(?:'?\+\d+)?'", txt))
            nombre = re.split(r"\s+(?:\(?p\.?p\.?\)?\s*)?\d+(?:\+\d+)?'", txt)[0]
            goles[_apellido(nombre)] += n or 1
        listas.append(goles)
    if mar and any(listas):
        o.partido(sid, "goleadores", _goles_txt(listas), sitio, jugado=True)
        o.partido(sid, "goles en la lista de goleadores", "-".join(str(sum(c.values())) for c in listas), sitio, jugado=True)
        o.partido(sid, "goles en la lista de goleadores", mar, "su propio marcador", jugado=True)


def _apellido(n: str) -> str:
    if "en propia" in _sin_tildes(n):
        return "propia"
    n = re.sub(r"\(?p\.\s?p\.\)?|\bpp\b", " ", _sin_tildes(n)).split()
    return n[-1] if n else ""


def _goles_txt(listas) -> str:
    return " | ".join(", ".join(f"{n}×{c}" for n, c in sorted(l.items())) or "-" for l in listas)


def lee_equipo(o: Obs, s, eq, lg, pag):
    D = o.D
    cab = _uno(s, "header", "tm-h")
    if cab is not None:
        sitio = f"{pag}: ficha de equipo"
        for p in _q(cab, "p"):
            txt = _t(p)
            m = re.match(r"(\d+)\.\S*\s*·\s*(\d+) puntos?\b.*goles (\d+)-(\d+)", txt)
            if m:
                _clasif_fila(o, lg, eq, m[1], None, int(m[3]) - int(m[4]), m[2], sitio)
            if txt.startswith("Entrenador:"):
                o.entrenador(lg, eq, _t(p.find(".//a/b")), sitio)
        nx = _uno(cab, "a", "tm-nx")
        if nx is not None:
            sid, txt = _sid(nx.get("href")), _t(_uno(nx, "span", "tm-nx-d"))
            o.cuando(sid, txt, sitio + " (próximo partido)")
            sig = D.siguiente.get((lg, eq))
            if sig:
                o.pon(lg, eq, "próximo partido", sid, sitio)
                o.pon(lg, eq, "próximo partido", sig, "base")
    for a in _q(s, "a", "tz"):
        sid = _sid(a.get("href"))
        x = D.partido.get(sid)
        b = a.find("b")
        mar = _marcador(_t(b)) if b is not None else None
        if x and mar and a.get("href").endswith("-final"):
            if D.tslug(x[1].home) != eq:
                mar = "-".join(reversed(mar.split("-")))
            o.partido(sid, "marcador", mar, f"{pag}: tira de partidos de la ficha de equipo", jugado=True)
    pl = _uno(s, "div", "pl-bj")
    sid = D.siguiente.get((lg, eq))
    if sid:
        o.bajas(sid, eq, _nombres_baja(_q(pl, "li")) if pl is not None else [], f"{pag}: ficha de equipo")


def lee_portada(o: Obs, raiz):
    D = o.D
    for a in _q(raiz, "a", "hero-a"):
        lee_hero(o, a, _sid(a.get("href")), "Portada: Partido de la jornada")
    for a in _q(raiz, "a", "mc"):
        sid, sitio = _sid(a.get("href")), "Portada: tarjeta de Próximos partidos"
        arriba = _uno(a, "div", "mc-top")
        cuando = next((x for x in arriba.findall("span") if x.get("data-day")), None) if arriba is not None else None
        if cuando is not None:
            o.partido(sid, "día", _fecha(cuando.get("data-day")), sitio)
            o.partido(sid, "hora", _hora(_t(cuando)), sitio)
        p = _uno(a, "div", "mc-p")
        if p is not None:
            o.partido(sid, "1 X 2", _pct(_q(p, "em", "pc")), sitio)
        tv = _uno(a, "span", "mc-tv")
        if D.partido.get(sid, ("F",))[0] != "F":
            o.partido(sid, "canal de TV", _t(tv) if tv is not None else NADA, sitio)
    for a in _q(raiz, "a", "cd"):
        sid, sitio = _sid(a.get("href")), "Portada: cuenta atrás"
        if a.get("data-ko"):
            k = _iso(a.get("data-ko"))
            o.partido(sid, "día", f"{k.day}/{k.month}", sitio)
            o.partido(sid, "hora", f"{k:%H:%M}", sitio)
        w = _uno(a, "span", "cd-w")
        if w is not None:
            o.partido(sid, "hora", _hora(_t(w)), sitio)
    for d in _q(raiz, "div", "ptpick"):
        a, pl, sm = _uno(d, "a", "pk-btn"), _uno(d, "b", "pk-l"), _uno(d, "span", "pk-m")
        if a is None or pl is None:
            continue
        sid, sitio = _sid(a.get("href")), "Portada: La apuesta de la jornada"
        o.apuesta_jornada(sid, _t(pl), sitio)
        txt = _t(sm.find("small")) if sm is not None and sm.find("small") is not None else ""
        if _fecha(txt):
            o.cuando(sid, txt, sitio, hora=bool(re.search(r"\d:\d\d", txt)))
    # resultados
    for cls, sc, nombre in (("tk-i", ("b", "tk-s"), "barra de resultados"), ("kr", ("span", "kr-sc"), "Resultados y crónicas"),
                            ("ur", ("span", "ur-s"), "Resultados (Liga F)")):
        for a in _q(raiz, "a", cls):
            sid = _sid(a.get("href"))
            el = _uno(a, *sc)
            o.partido(sid, "marcador", _marcador(_t(el)) if el is not None else None, f"Portada: {nombre}", jugado=True)
            g = _uno(a, "div", "kr-g")
            if g is None:
                continue
            listas = []
            for ul in g.findall("ul"):
                c = Counter()
                for li in ul.findall("li"):
                    m = re.match(r"(.*?)\s*(?:×(\d+))?$", _t(li))
                    c[_apellido(m[1])] += int(m[2] or 1)
                listas.append(c)
            o.partido(sid, "goleadores", _goles_txt(listas), f"Portada: {nombre}", jugado=True)
    # clasificaciones y goleadores
    from . import nombres
    cortos = {}
    for (lg, slug), t in D.nombres_eq.items():
        cortos[(lg, _sin_tildes(nombres.corto(t)))] = slug
    for d in _q(raiz, "div", "tb"):
        lg = (d.get("data-lg") or "").upper()
        for a in d.xpath(".//ol/li/a"):
            tn = _uno(a, "span", "tn")
            nom = _t(tn.find("span")) if tn is not None else ""
            eq = _sid(a.get("href"))
            if not eq.startswith("t-"):
                eq = _equipo_de(a) or cortos.get((lg, _sin_tildes(nom)))
            pj, dg = _uno(a, "span", "pj"), _uno(a, "span", "dg")
            _clasif_fila(o, lg, eq, _t(_uno(a, "span", "n")), _t(pj) if pj is not None else None,
                         _t(dg) if dg is not None else None, _t(a.find("b")), "Portada: clasificación")
    for d in _q(raiz, "div", "gsb"):
        lg, sitio = (d.get("data-lg") or "").upper(), "Portada: goleadores"
        jid = lambda a: re.sub(r"^j[-/]", "", _sid(a.get("href")))
        top = _uno(d, "a", "gl")
        primero = []
        if top is not None:
            v = _uno(top, "span", "gl-n")
            primero = [(jid(top), v.text or "")]
        for cls, dato, ini in (("grl", "goles", primero), ("ga", "asistencias", [])):
            caja = _uno(d, "div", cls)
            if caja is not None:
                _lideres(o, lg, dato, ini + [(jid(a), _t(a.find("em"))) for a in _q(caja, "a", "gr")], sitio)


def lee_quiniela(o: Obs, raiz):
    for a in _q(raiz, "a", "qrow"):
        el = _uno(a, "span", "qsc")
        o.partido(_sid(a.get("href")), "marcador", _marcador(_t(el)) if el is not None else None, "Quiniela: boleto", jugado=True)


def lee_jugadores(o: Obs, avisos: list):
    """Las fichas de jugador (reports/…/jugadores): goles y asistencias de la temporada en cada división (quien ha
    jugado en dos clubes, o en filial y primer equipo, tiene varias filas: se suman las de la misma división)."""
    for ruta, pag in (("jugadores", "Primera"), ("segunda/jugadores", "Segunda")):
        for p in (ROOT / "reports" / ruta).glob("*.json"):
            d = _json(p, None)
            if d is None:
                avisos.append(("aviso", pag, f"Sincronía: no se pudo leer {p.name}."))
                continue
            for pid, x in d.get("j", {}).items():
                for lg, letra in (("1", "P"), ("2", "S")):
                    filas = [t for t in x.get("tr", []) if t.get("t") == d.get("temporada") and t.get("l") == letra]
                    if not filas:
                        continue
                    o.quien[(lg, pid)] = f"{x.get('n')} ({filas[-1].get('e')})"
                    for dato, k in (("goles", "gol"), ("asistencias", "asi")):
                        if (lg, pid, dato) in o.v:
                            o.pon(lg, pid, dato, str(int(sum(t.get(k, 0) for t in filas))), f"ficha de jugador ({pag})")


# ---------------------------------------------------------------------------- cruce
def _ver(v) -> str:
    if isinstance(v, frozenset):
        return ", ".join(sorted(v)) or "ninguna"
    return str(v)


def _ref(o: Obs, lg, ref) -> str:
    D = o.D
    sid, _, eq = ref.partition("|")
    if sid in D.partido:
        r = D.partido[sid][1]
        t = f"{r.home}-{r.away}"
        return f"{t} ({D.nombres_eq.get((lg, eq), eq)})" if eq else t
    return D.nombres_eq.get((lg, ref)) or o.quien.get((lg, ref)) or ref


def _sitios(ss) -> str:
    c = Counter(ss)
    l = [s + (f" (×{n})" if n > 1 else "") for s, n in c.items()]
    return ", ".join(l[:4]) + (f" y {len(l) - 4} sitios más" if len(l) > 4 else "")


def cruza(o: Obs) -> list[tuple[str, str, str]]:
    """[(liga, dato, texto)] con cada dato que no dice lo mismo en todas partes."""
    out = []
    for (lg, ref, dato), vistos in sorted(o.v.items(), key=lambda x: (x[0][0], x[0][2], x[0][1])):
        base = o.D.base.get((lg, ref, dato))
        por = defaultdict(list)
        for v, s in vistos:
            por[v].append(s)
        if dato == "bajas":
            clave = tuple(ref.split("|"))
            oficial = o.D.bajas.get(clave, set())
            fuera = o.D.bajas_fecha.get(clave, set())
            vistos, por = por, defaultdict(list)
            for v, s in vistos.items():
                por[v - fuera].extend(s)
            faltan = [f"{', '.join(sorted(oficial - v))} en {_sitios(s)}" for v, s in por.items() if oficial - v]
            if len(por) > 1:
                txt = "; ".join(f"«{_ver(v)}» en {_sitios(s)}" for v, s in por.items())
            elif faltan:
                txt = "faltan respecto a bajas.json: " + "; ".join(faltan)
            else:
                continue
        elif dato == "entrenador":
            # «García Pimienta» y el nombre completo son el mismo
            pal = [set(_sin_tildes(v).split()) for v in por]
            if all(a <= b or b <= a for a in pal for b in pal):
                continue
            txt = "; ".join(f"«{v}» en {_sitios(s)}" for v, s in por.items())
        else:
            if base is not None:
                por[base].append("la base")
            if len(por) < 2:
                continue
            txt = "; ".join(f"«{_ver(v)}» en {_sitios(s)}" for v, s in por.items())
        out.append((lg, dato, f"{_ref(o, lg, ref)} · {dato}: {txt}."))
    return out


def recoge(paginas: dict | None = None, avisos: list | None = None, datos: Datos | None = None) -> Obs:
    """Lee las páginas (`paginas`: {ruta en reports: texto}, para pruebas; si no, las del disco)."""
    avisos = [] if avisos is None else avisos
    o = Obs(datos or Datos(avisos))
    for ruta, pag, lg in PAGINAS:
        try:
            if paginas is not None:
                if ruta not in paginas:
                    continue
                texto = paginas[ruta]
            else:
                p = ROOT / "reports" / ruta
                if not p.exists():
                    avisos.append(("aviso", pag, f"Sincronía: no está reports/{ruta}."))
                    continue
                texto = p.read_text(encoding="utf-8")
            raiz = _arbol(texto)
            if pag == "Portada":
                lee_portada(o, raiz)
            elif pag == "Quiniela":
                lee_quiniela(o, raiz)
            else:
                lee_panel(o, raiz, lg, pag)
            del raiz, texto
        except Exception as ex:
            avisos.append(("aviso", pag, f"Sincronía: no se pudo leer la página ({type(ex).__name__}: {ex})."))
    if paginas is None:
        try:
            lee_jugadores(o, avisos)
        except Exception as ex:
            avisos.append(("aviso", "Jugadores", f"Sincronía: no se pudieron leer las fichas ({ex})."))
    # canal de TV: lo que dicen los tv.json
    for lg, sitio in (("1", ROOT / "data" / "tv.json"), ("2", ROOT / "data" / "segunda" / "tv.json")):
        tv = _json(sitio, {}).get("partidos", {})
        for sid in o.D.prox.get(lg, ()):
            if (lg, sid, "canal de TV") in o.v:
                c = (tv.get(o.D.partido[sid][1].match_id) or {}).get("canales")
                o.pon(lg, sid, "canal de TV", " · ".join(c) if c else NADA, "tv.json")
    return o


def comprobar(out: list, tope: int = 25) -> None:
    """Para `comprobar.run`: un error por cada dato que no coincide (como mucho `tope` por liga)."""
    avisos: list = []
    o = recoge(avisos=avisos)
    out.extend(avisos)
    difs = cruza(o)
    for lg, nombre in LIGAS.items():
        mias = [t for l, _, t in difs if l == lg]
        out.extend(("error", nombre, "Sincronía: " + t) for t in mias[:tope])
        if len(mias) > tope:
            out.append(("error", nombre, f"Sincronía: y {len(mias) - tope} diferencias más."))
        if not mias:
            n = sum(1 for k in o.v if k[0] == lg)
            if n:
                out.append(("ok", nombre, f"Sincronía: {n} datos iguales en todos los sitios donde salen."))
