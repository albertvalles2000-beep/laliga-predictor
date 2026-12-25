"""El porqué de cada apuesta («Más info»): razones con cifra a favor y en contra, y el HTML que las enseña.

Dos partes separadas (pedido el 19/12/2026: «ahí es donde aportamos valor»):

  A) `razones(market, outcome, home, away, match_id, M=None)`: cálculo puro, sin HTML. Solo usa partidos jugados antes
     de la fecha del partido, de la temporada en curso (más el cara a cara de siempre). Cada razón es un dict con
     `clave, grupo, signo (+1 a favor, -1 en contra), peso (>0), titulo, cifra, viz, frase, hecho` (y `suj`, `pred`,
     `dato` para quien lo quiera comprobar). `balance(razones)` = suma de peso x signo.
  B) `porque_html(r, home, away, res)`: la idea en una frase, tres razones en tarjetas, lo que puede torcerla y el pie.

El peso es lo lejos que está la cifra de la media de la liga: en desviaciones típicas entre equipos (cifras con
decimales) o en desviaciones de una frecuencia («siete de nueve») frente a la de la liga. Con menos de cuatro partidos
en la condición, la razón no sale.
"""
from __future__ import annotations

import hashlib
import html
import math
import re

import numpy as np
import pandas as pd

from . import bajas as _bj
from . import nombres

MIN_PART = 4          # partidos mínimos en una condición para que una razón salga
SHRINK = 0.85         # una frecuencia de pocos partidos vale algo menos que una cifra media
PESO_TOPE = 3.0
PESO_MIN = 0.3        # por debajo no es una razón: ruido

# --------------------------------------------------------------------------------------------------------------------
# utilidades de lengua
# --------------------------------------------------------------------------------------------------------------------


def _nl(k, fem: bool = False) -> str:
    from .report import _nl as f          # el de siempre (uno a nueve en letra); import tardío: report importa este módulo
    return f(k, fem)


def _n(k: int, fem: bool = False) -> str:
    return "cero" if int(k) == 0 else _nl(k, fem)


def _n_de(k: int) -> str:
    return "uno" if int(k) == 1 else _n(k)


def _d(v: float, nd: int = 1) -> str:
    return f"{v:.{nd}f}".replace(".", ",")


def _L(L: float) -> str:
    return f"{L:g}".replace(".", ",")


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _x(v: float, sg: str, pl: str, fem: bool = False) -> str:
    """«un gol», «dos goles», «1,4 goles»: del uno al nueve en letra, salvo con decimales."""
    r = round(float(v), 1)
    if r == 1.0:
        return f"{'una' if fem else 'un'} {sg}"
    if r == int(r):
        return f"{_n(int(r), fem)} {pl}"
    return f"{_d(r)} {pl}"


def _el(t: str) -> str:
    return nombres.el(t)


def _El(t: str) -> str:
    return nombres.el(t, True)


def _del(t: str) -> str:
    return nombres.del_(t)


def _adv(k: int, n: int) -> str:
    return "siempre" if k == n else "casi siempre" if k / n >= 0.75 else "a menudo"


# --------------------------------------------------------------------------------------------------------------------
# estadísticas y su lectura
# --------------------------------------------------------------------------------------------------------------------


def _col(d: pd.DataFrame, c: str) -> pd.Series:
    return pd.to_numeric(d[c], errors="coerce")


STATS = {
    "goles": dict(h=lambda d: _col(d, "fthg"), a=lambda d: _col(d, "ftag"), sg="gol", pl="goles", fem=False, c=True),
    "xg": dict(h=lambda d: _col(d, "hxg"), a=lambda d: _col(d, "axg"), sg="gol esperado", pl="goles esperados", fem=False, c=True),
    "g1": dict(h=lambda d: _col(d, "hthg"), a=lambda d: _col(d, "htag"), sg="gol", pl="goles", fem=False, c=False,
               parte=" en la primera parte", parte_t=" en la 1.ª parte"),
    "g2": dict(h=lambda d: _col(d, "fthg") - _col(d, "hthg"), a=lambda d: _col(d, "ftag") - _col(d, "htag"), sg="gol",
              pl="goles", fem=False, c=False, parte=" en la segunda parte", parte_t=" en la 2.ª parte"),
    "corners": dict(h=lambda d: _col(d, "hc"), a=lambda d: _col(d, "ac"), sg="córner", pl="córners", fem=False, c=True),
    "tarjetas": dict(h=lambda d: _col(d, "hy") + _col(d, "hr").fillna(0), a=lambda d: _col(d, "ay") + _col(d, "ar").fillna(0),
                     sg="tarjeta", pl="tarjetas", fem=True, c=False),
    "tiros": dict(h=lambda d: _col(d, "hs"), a=lambda d: _col(d, "as_"), sg="tiro", pl="tiros", fem=False, c=True),
    "apuerta": dict(h=lambda d: _col(d, "hst"), a=lambda d: _col(d, "ast"), sg="tiro a puerta", pl="tiros a puerta", fem=False, c=True),
    "faltas": dict(h=lambda d: _col(d, "hf"), a=lambda d: _col(d, "af"), sg="falta", pl="faltas", fem=True, c=True),
    "fj": dict(h=lambda d: _col(d, "hoff"), a=lambda d: _col(d, "aoff"), sg="fuera de juego", pl="fueras de juego", fem=False, c=False),
    "paradas": dict(h=lambda d: _col(d, "hsav"), a=lambda d: _col(d, "asav"), sg="parada", pl="paradas", fem=True, c=True),
    "posesion": dict(h=lambda d: _col(d, "hposs"), a=lambda d: 100 - _col(d, "hposs"), sg="%", pl="%", fem=False, c=True),
}
_COD = {"C": "corners", "T": "tarjetas", "TP": "apuerta", "TI": "tiros", "FJ": "fj", "PA": "paradas"}

# verbos: «ha sacado más de…» (pv), «saca» (pres) y para lo que concede el rival
_PV = {("goles", "f"): "marcado", ("goles", "c"): "encajado", ("corners", "f"): "sacado", ("corners", "c"): "concedido",
       ("tarjetas", "f"): "visto", ("tiros", "f"): "hecho", ("tiros", "c"): "concedido", ("apuerta", "f"): "hecho",
       ("apuerta", "c"): "concedido", ("faltas", "f"): "hecho", ("faltas", "c"): "recibido", ("fj", "f"): "sumado",
       ("paradas", "f"): "hecho", ("paradas", "c"): "forzado", ("xg", "f"): "creado", ("xg", "c"): "concedido",
       ("g1", "f"): "marcado", ("g2", "f"): "marcado"}
_PRES = {("goles", "f"): "marca", ("goles", "c"): "encaja", ("corners", "f"): "saca", ("corners", "c"): "concede",
         ("tarjetas", "f"): "ve", ("tiros", "f"): "hace", ("tiros", "c"): "concede", ("apuerta", "f"): "hace",
         ("apuerta", "c"): "concede", ("faltas", "f"): "hace", ("faltas", "c"): "recibe", ("fj", "f"): "suma",
         ("paradas", "f"): "hace", ("paradas", "c"): "fuerza", ("xg", "f"): "crea", ("xg", "c"): "concede"}

# cifras por equipo: (título corto, frase, rank (objeto, verbo singular, verbo plural), alto, bajo)
#   {E} = «El Barça», {x} = «dos goles», {cc} = «en casa» o «fuera»
_NUM = {
    ("goles", "f"): ("marca", "{E} marca {x} por partido {cc}", ("goles", "marca", "marcan"), "marca mucho {cc}", "marca poco {cc}"),
    ("goles", "c"): ("encaja", "{E} encaja {x} por partido {cc}", ("goles", "encaja", "encajan"), "encaja mucho {cc}", "encaja poco {cc}"),
    ("xg", "f"): ("crea peligro", "{E} crea {x} por partido {cc}", ("peligro", "crea", "crean"),
                  "crea mucho peligro {cc}", "crea poco peligro {cc}"),
    ("xg", "c"): ("concede peligro", "{E} concede {x} por partido {cc}", ("peligro", "concede", "conceden"),
                  "concede mucho peligro {cc}", "concede poco peligro {cc}"),
    ("corners", "f"): ("saca córners", "{E} saca {x} por partido {cc}", ("córners", "saca", "sacan"),
                       "saca muchos córners {cc}", "saca pocos córners {cc}"),
    ("corners", "c"): ("concede córners", "{E} concede {x} por partido {cc}", ("córners", "concede", "conceden"),
                       "concede muchos córners {cc}", "concede pocos córners {cc}"),
    ("tarjetas", "f"): ("ve tarjetas", "{E} ve {x} por partido {cc}", ("tarjetas", "ve", "ven"),
                        "ve muchas tarjetas {cc}", "ve pocas tarjetas {cc}"),
    ("tiros", "f"): ("tira", "{E} hace {x} por partido {cc}", ("", "tira", "tiran"), "tira mucho {cc}", "tira poco {cc}"),
    ("tiros", "c"): ("concede tiros", "{E} concede {x} por partido {cc}", ("tiros", "concede", "conceden"),
                     "concede muchos tiros {cc}", "concede pocos tiros {cc}"),
    ("apuerta", "f"): ("tira a puerta", "{E} hace {x} por partido {cc}", ("", "tira a puerta", "tiran a puerta"),
                       "tira mucho a puerta {cc}", "tira poco a puerta {cc}"),
    ("apuerta", "c"): ("concede tiros a puerta", "{E} concede {x} por partido {cc}", ("tiros a puerta", "concede", "conceden"),
                       "concede muchos tiros a puerta {cc}", "concede pocos tiros a puerta {cc}"),
    ("faltas", "f"): ("hace faltas", "{E} hace {x} por partido {cc}", ("faltas", "hace", "hacen"),
                      "hace muchas faltas {cc}", "hace pocas faltas {cc}"),
    ("faltas", "c"): ("recibe faltas", "{E} recibe {x} por partido {cc}", ("faltas", "recibe", "reciben"),
                      "recibe muchas faltas {cc}", "recibe pocas faltas {cc}"),
    ("fj", "f"): ("cae en fuera de juego", "{E} cae en {x} por partido {cc}", ("", "cae en fuera de juego", "caen en fuera de juego"),
                  "cae mucho en fuera de juego {cc}", "cae poco en fuera de juego {cc}"),
    ("paradas", "f"): ("paradas", "El portero {del} hace {x} por partido {cc}", ("paradas", "hace", "hacen"),
                       "hace muchas paradas {cc}", "hace pocas paradas {cc}"),
    ("paradas", "c"): ("paradas rivales", "Los porteros rivales hacen {x} por partido ante {e} {cc}", None,
                       "obliga a muchas paradas {cc}", "obliga a pocas paradas {cc}"),
}


# título de la tarjeta (mucho, poco) y cómo se dice el dato con cifra: «crea 2,7 goles esperados por partido fuera»
_NT = {
    ("goles", "f"): ("Muchos goles marcados", "Pocos goles marcados"), ("goles", "c"): ("Muchos goles encajados", "Pocos goles encajados"),
    ("xg", "f"): ("Mucho peligro creado", "Poco peligro creado"), ("xg", "c"): ("Mucho peligro concedido", "Poco peligro concedido"),
    ("corners", "f"): ("Muchos córners sacados", "Pocos córners sacados"), ("corners", "c"): ("Muchos córners concedidos", "Pocos córners concedidos"),
    ("tarjetas", "f"): ("Muchas tarjetas", "Pocas tarjetas"),
    ("tiros", "f"): ("Muchos tiros", "Pocos tiros"), ("tiros", "c"): ("Muchos tiros concedidos", "Pocos tiros concedidos"),
    ("apuerta", "f"): ("Muchos tiros a puerta", "Pocos tiros a puerta"),
    ("apuerta", "c"): ("Muchos tiros a puerta concedidos", "Pocos tiros a puerta concedidos"),
    ("faltas", "f"): ("Muchas faltas cometidas", "Pocas faltas cometidas"), ("faltas", "c"): ("Muchas faltas recibidas", "Pocas faltas recibidas"),
    ("fj", "f"): ("Muchos fueras de juego", "Pocos fueras de juego"),
    ("paradas", "f"): ("Muchas paradas", "Pocas paradas"), ("paradas", "c"): ("Muchas paradas rivales", "Pocas paradas rivales"),
}
_VP = {
    ("goles", "f"): "marca {x} por partido {cc}", ("goles", "c"): "encaja {x} por partido {cc}",
    ("xg", "f"): "crea {x} por partido {cc}", ("xg", "c"): "concede {x} por partido {cc}",
    ("corners", "f"): "saca {x} por partido {cc}", ("corners", "c"): "concede {x} por partido {cc}",
    ("tarjetas", "f"): "ve {x} por partido {cc}", ("tiros", "f"): "hace {x} por partido {cc}", ("tiros", "c"): "concede {x} por partido {cc}",
    ("apuerta", "f"): "hace {x} por partido {cc}", ("apuerta", "c"): "concede {x} por partido {cc}",
    ("faltas", "f"): "hace {x} por partido {cc}", ("faltas", "c"): "recibe {x} por partido {cc}",
    ("fj", "f"): "cae en {x} por partido {cc}", ("paradas", "f"): "hace {x} por partido {cc}",
    ("paradas", "c"): "fuerza {x} por partido {cc}",
}


class _P:
    """Los partidos de un equipo (o de la liga) vistos desde su lado: `loc` dice si en cada fila juega en casa."""

    def __init__(self, df: pd.DataFrame, loc):
        self.df = df
        self.loc = np.asarray(loc, bool)
        self._c: dict = {}

    @property
    def n(self) -> int:
        return len(self.df)

    def v(self, stat: str, lado: str) -> np.ndarray:
        k = (stat, lado)
        if k not in self._c:
            S = STATS[stat]
            h, a = S["h"](self.df).to_numpy(float), S["a"](self.df).to_numpy(float)
            f, c = np.where(self.loc, h, a), np.where(self.loc, a, h)
            self._c[(stat, "f")], self._c[(stat, "c")] = f, c
        return self._c[k]


# --------------------------------------------------------------------------------------------------------------------
# sucesos (lo que se mira contar en cada partido)
# --------------------------------------------------------------------------------------------------------------------


class _Ev:
    def __init__(self, key, tipo, calc, **kw):
        self.key, self.tipo, self.calc = key, tipo, calc
        self.__dict__.update(kw)


def ev_res(tipo: str, m: int = 0) -> _Ev:
    f = {
        "gana": lambda d, gf, gc: d > 0, "pierde": lambda d, gf, gc: d < 0, "no_gana": lambda d, gf, gc: d <= 0, "no_pierde": lambda d, gf, gc: d >= 0,
        "empata": lambda d, gf, gc: d == 0, "no_empata": lambda d, gf, gc: d != 0,
        "gana_a_cero": lambda d, gf, gc: (d > 0) & (gc == 0), "no_marca": lambda d, gf, gc: gf == 0,
        "marca": lambda d, gf, gc: gf > 0, "encaja": lambda d, gf, gc: gc > 0, "a_cero": lambda d, gf, gc: gc == 0,
        "gana_por": lambda d, gf, gc: d >= m, "pierde_por": lambda d, gf, gc: d <= -m,
        "no_pierde_por": lambda d, gf, gc: d > -m, "no_gana_por": lambda d, gf, gc: d < m,
    }[tipo]

    def calc(P):
        gf, gc = P.v("goles", "f"), P.v("goles", "c")
        return ~np.isnan(gf - gc), f(gf - gc, gf, gc)
    return _Ev(f"res:{tipo}:{m}", "res", calc, rt=tipo, m=m)


def ev_tot(stat: str, L: float, mas: bool) -> _Ev:
    def calc(P):
        t = P.v(stat, "f") + P.v(stat, "c")
        return ~np.isnan(t), (t > L) if mas else (t < L)
    return _Ev(f"tot:{stat}:{L}:{int(mas)}", "tot", calc, stat=stat, L=L, mas=mas)


def ev_eq(stat: str, L: float, mas: bool, lado: str = "f") -> _Ev:
    def calc(P):
        t = P.v(stat, lado)
        return ~np.isnan(t), (t > L) if mas else (t < L)
    return _Ev(f"eq:{stat}:{L}:{int(mas)}:{lado}", "eq", calc, stat=stat, L=L, mas=mas, lado=lado)


def ev_btts(si: bool) -> _Ev:
    def calc(P):
        gf, gc = P.v("goles", "f"), P.v("goles", "c")
        both = (gf > 0) & (gc > 0)
        return ~np.isnan(gf + gc), both if si else ~both
    return _Ev(f"btts:{int(si)}", "btts", calc, si=si)


def ev_s1x2(stat: str, mas: bool) -> _Ev:
    def calc(P):
        f, c = P.v(stat, "f"), P.v(stat, "c")
        return ~np.isnan(f + c), (f > c) if mas else (f <= c)
    return _Ev(f"s1x2:{stat}:{int(mas)}", "s1x2", calc, stat=stat, mas=mas)


# --------------------------------------------------------------------------------------------------------------------
# contexto: los partidos de antes del partido
# --------------------------------------------------------------------------------------------------------------------


class _Ctx:
    def __init__(self, M: pd.DataFrame, mid: str, h: str, a: str):
        self.h, self.a, self.mid = h, a, mid
        self.ok = False
        x = M[M.match_id == mid]
        if x.empty:
            return
        self.fecha, self.season = x.iloc[0].date, x.iloc[0].season
        J = M[M.played.astype(bool) & (M.date < self.fecha)]
        self.J = J
        self.T = J[J.season == self.season].reset_index(drop=True)
        self.ok = len(self.T) >= 8
        self._c: dict = {}

    def tp(self, team: str, cond: str) -> _P:
        k = ("tp", team, cond)
        if k not in self._c:
            T = self.T
            if cond == "h":
                d = T[T.home == team]
                self._c[k] = _P(d, np.ones(len(d), bool))
            elif cond == "a":
                d = T[T.away == team]
                self._c[k] = _P(d, np.zeros(len(d), bool))
            else:    # los últimos seis, de cualquier condición
                d = T[(T.home == team) | (T.away == team)].sort_values("date", kind="stable").tail(6)
                self._c[k] = _P(d, (d.home == team).to_numpy())
        return self._c[k]

    def lg(self, cond: str) -> _P:
        k = ("lg", cond)
        if k not in self._c:
            T = self.T
            if cond == "h":
                self._c[k] = _P(T, np.ones(len(T), bool))
            elif cond == "a":
                self._c[k] = _P(T, np.zeros(len(T), bool))
            else:
                self._c[k] = _P(pd.concat([T, T], ignore_index=True), np.r_[np.ones(len(T), bool), np.zeros(len(T), bool)])
        return self._c[k]

    def h2h(self, S: str) -> _P | None:
        d = self.J[((self.J.home == self.h) & (self.J.away == self.a)) | ((self.J.home == self.a) & (self.J.away == self.h))]
        d = d.sort_values("date", kind="stable").tail(6)
        return _P(d, (d.home == S).to_numpy()) if len(d) >= 2 else None

    def stat_ok(self, stat: str) -> bool:
        k = ("ok", stat)
        if k not in self._c:
            S = STATS[stat]
            T = self.T
            self._c[k] = bool(len(T) >= 8 and S["h"](T).notna().mean() >= 0.85 and S["a"](T).notna().mean() >= 0.85)
        return self._c[k]

    def liga(self, stat: str, cond: str, lado: str):
        """Media de cada equipo de la liga en esa condición: (dict equipo->media, media de medias, desviación entre equipos)."""
        k = ("liga", stat, cond, lado)
        if k not in self._c:
            T, S = self.T, STATS[stat]
            h, a = S["h"](T), S["a"](T)
            if cond == "h":
                g, f, c = T.home, h, a
            else:
                g, f, c = T.away, a, h
            df = pd.DataFrame({"g": g, "v": f if lado == "f" else c}).dropna()
            gb = df.groupby("g").v
            med = gb.mean()[gb.count() >= MIN_PART]
            if len(med) < 8 or med.std(ddof=0) < 1e-9:
                self._c[k] = None
            else:
                self._c[k] = (med.to_dict(), float(med.mean()), float(med.std(ddof=0)))
        return self._c[k]

    def p0(self, ev: _Ev, cond: str):
        k = ("p0", ev.key, cond)
        if k not in self._c:
            ok, hit = ev.calc(self.lg(cond))
            self._c[k] = float(np.clip(hit[ok].mean(), 0.04, 0.96)) if ok.sum() >= 20 else None
        return self._c[k]

    def ppg(self):
        if "ppg" not in self._c:
            T = self.T
            pts, pj = {}, {}
            for h_, a_, gh, ga in zip(T.home, T.away, T.fthg, T.ftag):
                ph = 3 if gh > ga else 1 if gh == ga else 0
                pa = 3 if ga > gh else 1 if gh == ga else 0
                pts[h_], pts[a_] = pts.get(h_, 0) + ph, pts.get(a_, 0) + pa
                pj[h_], pj[a_] = pj.get(h_, 0) + 1, pj.get(a_, 0) + 1
            v = {t: pts[t] / pj[t] for t in pts if pj[t] >= MIN_PART}
            if len(v) < 8:
                self._c["ppg"] = None
            else:
                s = pd.Series(v)
                self._c["ppg"] = (v, float(s.mean()), float(s.std(ddof=0)))
        return self._c["ppg"]

    def dif_pares(self):
        """Distribución de |diferencia de puntos por partido| entre todas las parejas de la liga."""
        if "dp" not in self._c:
            pg = self.ppg()
            if not pg:
                self._c["dp"] = None
            else:
                xs = list(pg[0].values())
                d = np.array([abs(xs[i] - xs[j]) for i in range(len(xs)) for j in range(i + 1, len(xs))])
                self._c["dp"] = (float(d.mean()), float(d.std()), float(d.max()))
        return self._c["dp"]


# --------------------------------------------------------------------------------------------------------------------
# razones: lo que se cuenta de cada suceso
# --------------------------------------------------------------------------------------------------------------------


def _lugar(cond: str, n: int, cc: str) -> dict:
    if cond == "x":
        return dict(lg=f"de los {_nl(n)} últimos cara a cara de Liga", td=f"los {_nl(n)} últimos cara a cara de Liga",
                    z=f"en los {_nl(n)} últimos cara a cara de Liga")
    if cond == "t":
        return dict(lg=f"de sus {_nl(n)} últimos partidos", td=f"sus {_nl(n)} últimos partidos",
                    z=f"en sus {_nl(n)} últimos partidos")
    return dict(lg=f"de sus {_nl(n)} partidos {cc}", td=f"todos sus {_nl(n)} partidos {cc}", z=cc)


# (general, ninguno, todos): lo que dice la frase de la tarjeta de un suceso de resultado
_RES_T = {
    "gana": ("ha ganado {k} {lg}", "no ha ganado {z}", "ha ganado {td}"),
    "pierde": ("ha perdido {k} {lg}", "no ha perdido {z}", "ha perdido {td}"),
    "no_gana": ("no ha ganado en {k} {lg}", "ha ganado {td}", "no ha ganado {z}"),
    "no_pierde": ("no ha perdido en {k} {lg}", "ha perdido {td}", "no ha perdido {z}"),
    "empata": ("ha empatado {k} {lg}", "no ha empatado {z}", "ha empatado {td}"),
    "no_empata": ("no ha empatado en {k} {lg}", "ha empatado {td}", "no ha empatado {z}"),
    "gana_a_cero": ("ha ganado sin encajar {k} {lg}", "no ha ganado sin encajar {z}", "ha ganado sin encajar {td}"),
    "no_marca": ("se ha quedado sin marcar en {k} {lg}", "ha marcado en {td}", "no ha marcado {z}"),
    "marca": ("ha marcado en {k} {lg}", "no ha marcado {z}", "ha marcado en {td}"),
    "encaja": ("ha encajado en {k} {lg}", "no ha encajado {z}", "ha encajado en {td}"),
    "a_cero": ("ha dejado la portería a cero en {k} {lg}", "ha encajado en {td}", "ha dejado la portería a cero en {td}"),
    "gana_por": ("ha ganado por {m} o más goles en {k} {lg}", "no ha ganado por {m} o más goles {z}",
                 "ha ganado por {m} o más goles en {td}"),
    "pierde_por": ("ha perdido por {m} o más goles en {k} {lg}", "no ha perdido por {m} o más goles {z}",
                   "ha perdido por {m} o más goles en {td}"),
    "no_pierde_por": ("no ha perdido por {m} o más goles en {k} {lg}", "ha perdido por {m} o más goles en {td}",
                      "no ha perdido por {m} o más goles {z}"),
    "no_gana_por": ("no ha ganado por {m} o más goles en {k} {lg}", "ha ganado por {m} o más goles en {td}",
                    "no ha ganado por {m} o más goles {z}"),
}
_RES_NOM = {"pierde": "derrotas", "gana": "victorias", "no_gana": "partidos sin ganar", "no_pierde": "partidos sin perder", "empata": "empates",
            "no_empata": "partidos sin empate", "gana_a_cero": "victorias sin encajar", "no_marca": "partidos sin marcar",
            "marca": "partidos con gol", "encaja": "partidos encajando", "a_cero": "porterías a cero",
            "gana_por": "victorias por {m} o más", "pierde_por": "derrotas por {m} o más",
            "no_pierde_por": "sin perder por {m} o más", "no_gana_por": "sin ganar por {m} o más"}
_MAS = {2: "dos", 3: "tres", 4: "cuatro"}
# lo que se cuenta cuando la razón va en contra: «ha perdido cinco de ocho» y no «no ha perdido en tres de ocho»
_COMP = {"no_pierde": "pierde", "pierde": "no_pierde", "no_gana": "gana", "gana": "no_gana", "no_empata": "empata",
         "empata": "no_empata", "marca": "no_marca", "no_marca": "marca", "encaja": "a_cero", "a_cero": "encaja",
         "gana_por": "no_gana_por", "no_gana_por": "gana_por", "pierde_por": "no_pierde_por", "no_pierde_por": "pierde_por"}


def _balance(P: _P) -> str:
    gf, gc = P.v("goles", "f"), P.v("goles", "c")
    e_, p_ = int((gf == gc).sum()), int((gf < gc).sum())
    g = int((gf > gc).sum())
    tr = [f"{_nl(k, True)} {sg if k == 1 else pl}" for k, sg, pl in ((g, "victoria", "victorias"), (e_, "empate", "empates"),
                                                                       (p_, "derrota", "derrotas")) if k]
    return tr[0] if len(tr) == 1 else ", ".join(tr[:-1]) + " y " + tr[-1] if tr else ""


def _pred_res(ev: _Ev, T: str, cond: str, k: int, n: int, cc: str, R: str = "") -> str:
    t, m = ev.rt, ev.m
    mm = _MAS.get(m, str(m))
    if cond == "x":
        if not R or k != n:
            return ""
        if t == "gana":
            return f"ha ganado los últimos {_nl(n)} partidos contra {_el(R)}"
        if t == "no_pierde":
            return f"lleva {_nl(n)} partidos sin perder contra {_el(R)}"
        return ""
    if cond == "t":
        if t == "gana" and k >= 2:
            return f"llega con {_n(k, True)} victorias en sus {_nl(n)} últimos partidos"
        if t == "no_gana" and k == n:
            return f"lleva {_nl(n)} jornadas sin ganar"   # n es la racha entera (`_razon_freq` la alarga más allá de seis)
        if t == "no_pierde" and k == n:
            return f"lleva {_nl(n)} jornadas sin perder"
    return ""


def _pred_tot(stat: str, L: float, mas: bool, k: int, n: int, cond: str) -> str:
    S = STATS[stat]
    parte, nom, Lf, r = S.get("parte", ""), S["pl"], _L(L), k / n
    if stat in ("goles", "g1", "g2") and L == 0.5:
        if mas:
            if cond in ("t", "x"):
                return f"han acabado {'todos' if k == n else 'casi todos' if r >= .75 else 'muchos'} con goles{parte}"
            return ("siempre tienen goles" if k == n else "casi siempre tienen goles" if r >= .75 else "suelen tener goles") + parte
        if cond in ("t", "x"):
            return f"han acabado {'todos' if k == n else 'casi todos' if r >= .75 else 'muchos'} sin goles{parte}"
        return ("siempre acaban sin goles" if k == n else "casi siempre acaban sin goles" if r >= .75 else "suelen acabar sin goles") + parte
    if cond in ("t", "x"):
        q = "todos" if k == n else "casi todos" if r >= .75 else "muchos"
        return f"han acabado {q} con {'más' if mas else 'menos'} de {Lf} {nom}{parte}"
    if mas:
        return f"{'siempre pasan' if k == n else 'casi siempre pasan' if r >= .75 else 'suelen pasar'} de {Lf} {nom}{parte}"
    return f"{'nunca pasan' if k == n else 'casi nunca pasan' if r >= .75 else 'no suelen pasar'} de {Lf} {nom}{parte}"


_RES_NOM2 = {   # (singular, plural, femenino) del nombre que lleva el título de la tarjeta
    "gana": ("victoria", "victorias", True), "pierde": ("derrota", "derrotas", True), "empata": ("empate", "empates", False),
    "no_gana": ("partido sin ganar", "partidos sin ganar", False), "no_pierde": ("partido sin perder", "partidos sin perder", False),
    "no_empata": ("partido sin empate", "partidos sin empate", False), "gana_a_cero": ("victoria sin encajar", "victorias sin encajar", True),
    "no_marca": ("partido sin marcar", "partidos sin marcar", False), "marca": ("partido con gol", "partidos con gol", False),
    "encaja": ("partido encajando", "partidos encajando", False), "a_cero": ("portería a cero", "porterías a cero", True),
    "gana_por": ("victoria por {m} o más", "victorias por {m} o más", True), "pierde_por": ("derrota por {m} o más", "derrotas por {m} o más", True),
    "no_pierde_por": ("partido sin perder por {m} o más", "partidos sin perder por {m} o más", False),
    "no_gana_por": ("partido sin ganar por {m} o más", "partidos sin ganar por {m} o más", False),
}


def _suf(cond: str, n: int) -> str:
    return {"h": " en casa", "a": " fuera", "t": f" (últimos {_nl(n)})", "x": " (cara a cara)"}[cond]


def _quita(suj: str, frase: str) -> str:
    """El predicado de una frase que empieza por su sujeto (sin el punto final)."""
    f = frase.strip().rstrip(".")
    return f[len(suj) + 1:] if f.startswith(suj + " ") else ""


def _txt_freq(ev: _Ev, T: str, cond: str, k: int, n: int, P: _P, R: str = ""):
    """(título, frase, sujeto, predicado) de una frecuencia «k de n». El predicado solo vale si lo normal es que pase.
    Título: lo que cuenta la cifra, corto y sin dos puntos. Predicado: el dato concreto («ha ganado seis de sus ocho partidos»)."""
    cc = {"h": "en casa", "a": "fuera", "t": "", "x": ""}[cond]
    lu = _lugar(cond, n, cc)
    E, e, d = _El(T), _el(T), _del(T)
    sf = _suf(cond, n)
    if ev.tipo == "res":
        gen, cero, todo = _RES_T[ev.rt]
        mm = _MAS.get(ev.m, str(ev.m))
        f = (cero if k == 0 else todo if k == n else gen).format(k=_n_de(k), m=mm, **lu)
        bal = ""
        if (ev.rt == "gana" and k == 0) or (ev.rt == "no_gana" and k == n):
            bal = _balance(P)
        frase = f"{E} {f}" + (f": {bal}." if bal else ".")
        sg, pl, fem = _RES_NOM2[ev.rt]
        nom = (sg if k == 1 else pl).format(m=mm)
        num = (("Ninguna" if fem else "Ningún") if k == 0 else _cap(_nl(k, fem)))
        cuenta = f"{num} {nom} en {_nl(n)}"
        titulo = cuenta if cond == "t" else f"{cuenta} cara a cara" if cond == "x" else f"{cuenta}, {cc}"
        if ev.rt in ("no_pierde_por", "no_gana_por"):
            titulo = f"Sin {'perder' if ev.rt == 'no_pierde_por' else 'ganar'} por {mm} o más{sf}"
        pred = _pred_res(ev, T, cond, k, n, cc, R) or f
        return titulo, frase, e, pred
    if ev.tipo in ("tot", "btts"):
        if cond == "t":
            tot_ = f"los {_nl(n)} últimos partidos {d}"
        elif cond == "x":
            tot_ = f"los {_nl(n)} últimos cara a cara de Liga"
        else:
            tot_ = f"los {_nl(n)} partidos {d} {cc}"
        ddn = tot_
        suj = tot_ if k == n else f"{_n_de(k)} de {tot_}"
        pj = "han acabado"
        if cond != "x":                          # con el equipo de sujeto: «El Girona ha jugado siete de sus ocho partidos fuera con…»
            X = lu["td"] if k == n else f"{_n_de(k)} {lu['lg']}"
            suj, pj = e, "ha jugado"
        if ev.tipo == "btts":
            si = ev.si
            titulo = f"Partidos con goles de los dos{sf}" if si else f"Partidos con un equipo a cero{sf}"
            qué = "marcaron los dos" if si else "uno de los dos se quedó sin marcar"
            frase = (f"En {_n_de(k)} de {ddn} {qué}." if 0 < k < n else f"En {ddn} {qué}." if k == n else f"En ninguno de {ddn} {qué}.")
            fin = 'goles de los dos' if si else 'un equipo a cero'
            return titulo, frase, suj, (f"han acabado con {fin}" if cond == "x" else f"{pj} {X} con {fin}")
        S = STATS[ev.stat]
        mas, Lf, nom, parte = "más" if ev.mas else "menos", _L(ev.L), S["pl"], S.get("parte", "")
        titulo = f"Partidos con {mas} de {Lf} {nom}{S.get('parte_t', '')}{sf}"
        if k == 0:
            frase = f"En ninguno de {ddn} hubo {mas} de {Lf} {nom}{parte}."
        elif k == n:
            frase = f"En {ddn} hubo {mas} de {Lf} {nom}{parte}."
        else:
            frase = f"En {_n_de(k)} de {ddn} hubo {mas} de {Lf} {nom}{parte}."
        tot = P.v(ev.stat, "f") + P.v(ev.stat, "c")
        tot = tot[~np.isnan(tot)]
        _med = _x(tot.mean(), S['sg'], S['pl'], S['fem'])
        frase += f" {'Sale' if _med.split()[0] in ('un', 'una') else 'Salen'} {_med} de media{parte}."
        if cond == "x":
            if ev.stat in ("goles", "g1", "g2") and ev.L == 0.5:
                pred = f"han tenido goles{parte}" if ev.mas else f"han acabado sin goles{parte}"
            else:
                pred = f"han acabado con {mas} de {Lf} {nom}{parte}"
        elif ev.stat in ("goles", "g1", "g2") and ev.L == 0.5:
            pred = (f"ha visto goles{parte} en {X}" if ev.mas else f"no ha visto goles{parte} en {X}")
        else:
            pred = f"{pj} {X} con {mas} de {Lf} {nom}{parte}"
        return titulo, frase, suj, pred
    if ev.tipo == "eq":
        S = STATS[ev.stat]
        own = ev.lado == "f"
        pv = _PV.get((ev.stat, ev.lado), "hecho")
        mas, Lf, nom = ("más" if ev.mas else "menos"), _L(ev.L), S["pl"]
        suj = f"el portero {d}" if ev.stat == "paradas" and own else e
        SUJ = _cap(suj)
        if ev.stat == "posesion":
            Lp = f"{int(ev.L)} %".replace(" ", "\u00a0")
            if own:
                titulo = f"Partidos con {mas} del {Lp} de posesión{sf}"
                gen = f"{E} ha tenido {mas} del {Lp} de posesión en {_n_de(k)} {lu['lg']}."
                frase = gen if 0 < k < n else (f"{E} ha tenido {mas} del {Lp} de posesión en {lu['td']}." if k == n
                                               else f"{E} no ha tenido {mas} del {Lp} de posesión {lu['z']}.")
                sj = E
            else:
                titulo = f"Rivales con {mas} del {Lp} de posesión{sf}"
                frase = f"Los rivales {'han tenido' if ev.mas else 'no han llegado a tener'} {'más' if ev.mas else ''} del {Lp} de posesión ante {e} en {_n_de(k)} {lu['lg']}.".replace("  ", " ")
                sj = "Los rivales"
            pred = _quita(sj, frase)
            xs = P.v("posesion", ev.lado)
            xs = xs[~np.isnan(xs)]
            frase += f" Su media es del {round(xs.mean())}\u00a0%."
            return titulo, frase, (e if own else f"los rivales {d}"), pred
        if ev.stat == "goles" and ev.L == 0.5:
            if own:
                titulo = (f"Partidos con gol{sf}" if ev.mas else f"Partidos sin marcar{sf}")
                if ev.mas:
                    frase = (f"{E} ha marcado en {_n_de(k)} {lu['lg']}." if 0 < k < n else
                             f"{E} ha marcado en {lu['td']}." if k == n else f"{E} no ha marcado {lu['z']}.")
                else:
                    frase = (f"{E} se ha quedado sin marcar en {_n_de(k)} {lu['lg']}." if 0 < k < n else
                             f"{E} no ha marcado {lu['z']}." if k == n else f"{E} ha marcado en {lu['td']}.")
            else:
                titulo = (f"Partidos encajando{sf}" if ev.mas else f"Porterías a cero{sf}")
                if ev.mas:
                    frase = (f"{E} ha encajado en {_n_de(k)} {lu['lg']}." if 0 < k < n else
                             f"{E} ha encajado en {lu['td']}." if k == n else f"{E} no ha encajado {lu['z']}.")
                else:
                    frase = (f"{E} ha dejado la portería a cero en {_n_de(k)} {lu['lg']}." if 0 < k < n else
                             f"{E} no ha encajado {lu['z']}." if k == n else f"{E} ha encajado en {lu['td']}.")
            pred = _quita(E, frase)
            xs = P.v("goles", ev.lado)
            xs = xs[~np.isnan(xs)]
            frase += f" Su media es de {_x(xs.mean(), 'gol', 'goles')} por partido."
            return titulo, frase, e, pred
        if ev.stat == "paradas" and not own:
            titulo = f"Partidos con {mas} de {Lf} paradas del rival{sf}"
        else:
            lado_t = (" a favor" if own else " en contra") if S["c"] and ev.stat != "paradas" else ""
            titulo = f"Partidos con {mas} de {Lf} {nom}{lado_t}{sf}"
        if own:
            if k == 0:
                frase = f"{SUJ} no ha {pv} {mas} de {Lf} {nom} {lu['z']}."
            elif k == n:
                frase = f"{SUJ} ha {pv} {mas} de {Lf} {nom} en {lu['td']}."
            else:
                frase = f"{SUJ} ha {pv} {mas} de {Lf} {nom} en {_n_de(k)} {lu['lg']}."
            sj = SUJ
        else:
            frase = (f"{E} ha {pv} {mas} de {Lf} {nom} en {_n_de(k)} {lu['lg']}." if 0 < k < n else
                     f"{E} ha {pv} {mas} de {Lf} {nom} en {lu['td']}." if k == n else f"{E} no ha {pv} {mas} de {Lf} {nom} {lu['z']}.")
            sj = E
        pred = _quita(sj, frase)
        xs = P.v(ev.stat, ev.lado)
        xs = xs[~np.isnan(xs)]
        frase += f" Su media es de {_x(xs.mean(), S['sg'], S['pl'], S['fem'])} por partido."
        return titulo, frase, suj, pred
    if ev.tipo == "s1x2":
        S = STATS[ev.stat]
        pv = _PV.get((ev.stat, "f"), "hecho")
        nom = S["pl"]
        suj = f"el portero {d}" if ev.stat == "paradas" else e
        if ev.mas:
            titulo = f"Partidos con más {nom} que el rival{sf}"
            frase = (f"{_cap(suj)} ha {pv} más {nom} que su rival en {_n_de(k)} {lu['lg']}." if 0 < k < n else
                     f"{_cap(suj)} ha {pv} más {nom} que su rival en {lu['td']}." if k == n else
                     f"{_cap(suj)} no ha {pv} más {nom} que su rival {lu['z']}.")
        else:
            titulo = f"Partidos sin superar al rival en {nom}{sf}"
            frase = (f"{_cap(suj)} no ha {pv} más {nom} que su rival en {_n_de(k)} {lu['lg']}." if 0 < k < n else
                     f"{_cap(suj)} no ha {pv} más {nom} que su rival {lu['z']}." if k == n else
                     f"{_cap(suj)} ha {pv} más {nom} que su rival en {lu['td']}.")
        return titulo, frase, suj, _quita(_cap(suj), frase)
    return "", "", "", ""


def _razon_freq(ctx: _Ctx, ev: _Ev, T: str, cond: str, grupo: str, clave: str, esc: float = 1.0, h2h_S: str | None = None):
    if cond == "x":
        P = ctx.h2h(h2h_S)
        if P is None:
            return None
        pb = "t"
    else:
        P = ctx.tp(T, cond)
        pb = cond
    ok, hit = ev.calc(P)
    n = int(ok.sum())
    if n < (2 if cond == "x" else MIN_PART):
        return None
    k = int(hit[ok].sum())
    if cond == "t" and ev.tipo == "res" and ev.rt in ("no_gana", "no_pierde") and k == n:
        # 21/12/2026: una racha que llena la ventana de seis se cuenta entera (la de verdad, la misma de «Rachas»), no «al menos seis»
        d = ctx.T[(ctx.T.home == T) | (ctx.T.away == T)].sort_values("date", kind="stable")
        P2 = _P(d, (d.home == T).to_numpy())
        ok2, hit2 = ev.calc(P2)
        racha = 0
        for v_, o_ in zip(hit2[::-1], ok2[::-1]):
            if not o_ or not v_:
                break
            racha += 1
        if racha > n:
            P, n, k = _P(d.tail(racha), (d.tail(racha).home == T).to_numpy()), racha, racha
    p0 = ctx.p0(ev, pb)
    if p0 is None:
        return None
    pr = k / n
    z = (pr - p0) / math.sqrt(p0 * (1 - p0) / n)
    if cond == "x" and abs(pr - p0) < 0.3:
        return None
    if cond == "x":
        esc *= math.sqrt(min(1.0, n / 6))
    peso = min(PESO_TOPE if cond != "x" else 1.8, abs(z) * SHRINK * esc)
    if peso < PESO_MIN:
        return None
    signo = 1 if pr > p0 else -1
    if signo > 0 and pr < 0.5:      # por encima de la liga pero aún por debajo de la mitad: no es argumento a favor
        return None
    if signo < 0 and ev.tipo == "res" and ev.rt in _COMP:      # en contra: se cuenta lo que pasó, no lo que no pasó
        ev, k, p0, pr = ev_res(_COMP[ev.rt], ev.m), n - k, 1 - p0, 1 - pr
    R = ctx.a if T == ctx.h else ctx.h
    titulo, frase, suj, pred = _txt_freq(ev, T, cond, k, n, P, R)
    if not frase:
        return None
    if n <= 10:
        viz = {"tipo": "casillas", "n": n, "k": k}
    else:
        viz = {"tipo": "barra", "v": pr, "media": p0, "max": 1.0, "txt": f"liga {round(p0 * 10)} de 10"}
    hecho = f"{suj} {pred}" if signo > 0 and pred else ""
    return dict(clave=clave, grupo=grupo, signo=signo, peso=peso, titulo=titulo, cifra=f"{k} de {n}", viz=viz, frase=frase,
                hecho=hecho, suj=suj if hecho else "", pred=pred if hecho else "",
                dato=dict(tipo="freq", equipo=T, cond=cond, ev=ev.key, k=k, n=n, p0=round(p0, 3), S=h2h_S))


def _razon_num(ctx: _Ctx, stat: str, T: str, cond: str, lado: str, buen: int, grupo: str, clave: str):
    if (stat, lado) not in _NUM or not ctx.stat_ok(stat) or (lado == "c" and not STATS[stat]["c"]):
        return None
    P = ctx.tp(T, cond)
    v = P.v(stat, lado)
    v = v[~np.isnan(v)]
    if len(v) < MIN_PART:
        return None
    lig = ctx.liga(stat, cond, lado)
    if lig is None:
        return None
    vals, mu, sd = lig
    m = float(v.mean())
    z = (m - mu) / sd
    peso = min(PESO_TOPE, abs(z))
    if peso < PESO_MIN:
        return None
    signo = buen * (1 if z > 0 else -1)
    tit, frase, rank, hi, lo = _NUM[(stat, lado)]
    cc = "en casa" if cond == "h" else "fuera"
    E, e, d = _El(T), _el(T), _del(T)
    S = STATS[stat]
    if stat == "posesion":
        frase_ = f"{E} tiene el balón un {round(m)}\u00a0% del tiempo {cc}"
        cifra = f"{round(m)} %"
        txt = f"media {round(mu)} %"
        titulo = f"Balón {d} {cc}"
    else:
        x = _x(m, S["sg"], S["pl"], S["fem"])
        frase_ = frase.format(E=E, x=x, cc=cc, e=e, **{"del": d})
        cifra = _d(m)
        txt = f"media {_d(mu)}"
        titulo = (f"{E} {tit} {cc}" if stat != "paradas" else (f"Paradas {d} {cc}" if lado == "f" else f"Paradas ante {e} {cc}"))
    r = 1 + sum(1 for x_ in vals.values() if x_ > m + 1e-9)
    N = len(vals)
    alto = z > 0
    rr = r if alto else N - r + 1
    mm = "más" if alto else "menos"
    if rank and N >= 12:
        obj, sg, pl = rank
        core = lambda w, vb: f"{w} que {mm} {obj} {vb}".replace("  ", " ")
        if rr == 1:
            frase_ += ", " + core("el equipo", sg)
        elif rr == 2:
            frase_ += ", " + core("el segundo equipo", sg)
        elif rr == 3:
            frase_ += ", " + core("el tercer equipo", sg)
        elif rr <= 6:
            frase_ += ", " + core(f"de los {_nl(rr)} equipos", pl)
    frase_ += "."
    mx = max(max(vals.values()), m)
    mx = math.ceil(mx * 1.06 * 10) / 10
    nt = _NT.get((stat, lado))
    if stat == "posesion":
        titulo = f"{'Mucho' if alto else 'Poco'} balón {cc}"
    elif nt:
        titulo = f"{nt[0] if alto else nt[1]} {cc}"
    if stat == "paradas" and lado == "f":
        suj = f"el portero {d}"
    else:
        suj = e
    # el dato concreto: el puesto entre los equipos de la liga o, si no hay puestos, la cifra
    cifra_pred = "" if stat == "posesion" else _VP[(stat, lado)].format(x=_x(m, S["sg"], S["pl"], S["fem"]), cc=cc)
    if stat == "posesion":
        pred = f"tiene el balón un {round(m)}\u00a0% del tiempo {cc}"
        pred2 = ""
    else:
        pred, pred2 = cifra_pred, ""
        if rank and N >= 12 and rr <= 6:
            obj, sg, pl = rank
            if rr == 1:
                pred = f"es el que {mm} {obj} {sg} {cc}".replace("  ", " ")
            elif rr <= 3:
                pred = f"es de los {_nl(rr + (1 if rr == 2 else 0))} equipos que {mm} {obj} {pl} {cc}".replace("  ", " ")
            else:
                pred = f"es de los {_nl(rr)} equipos que {mm} {obj} {pl} {cc}".replace("  ", " ")
            pred2 = cifra_pred
    ok = signo > 0 and peso >= 0.5
    return dict(clave=clave, grupo=grupo, signo=signo, peso=peso, titulo=titulo, cifra=cifra,
                viz={"tipo": "barra", "v": m, "media": mu, "max": mx, "txt": txt}, frase=frase_,
                hecho=f"{suj} {pred}" if ok else "", suj=suj if ok else "", pred=pred if ok else "", pred2=pred2 if ok else "",
                dato=dict(tipo="num", equipo=T, cond=cond, stat=stat, lado=lado, v=round(m, 3), n=len(v), mu=round(mu, 3)))


def _razon_ppg(ctx: _Ctx, T: str, buen: int, grupo: str, clave: str):
    pg = ctx.ppg()
    if not pg or T not in pg[0]:
        return None
    vals, mu, sd = pg
    m = vals[T]
    z = (m - mu) / sd
    peso = min(PESO_TOPE, abs(z))
    if peso < PESO_MIN:
        return None
    signo = buen * (1 if z > 0 else -1)
    r = 1 + sum(1 for x_ in vals.values() if x_ > m + 1e-9)
    N = len(vals)
    alto = z > 0
    rr = r if alto else N - r + 1
    frase = f"{_El(T)} suma {_x(m, 'punto', 'puntos')} por partido"
    if N >= 12 and rr <= 6:
        frase += ", " + ("el mejor de la liga" if alto and rr == 1 else "el peor de la liga" if not alto and rr == 1 else
                         f"el {['', '', 'segundo', 'tercer', 'cuarto', 'quinto', 'sexto'][rr]} {'mejor' if alto else 'peor'} de la liga"
                         if rr > 1 else "")
    frase += "."
    mx = math.ceil(max(max(vals.values()), m) * 1.06 * 10) / 10
    pt = _x(m, "punto", "puntos")
    pred = f"suma {pt} por partido"
    if N >= 12 and rr <= 6:
        ord_ = ["", "", "segundo", "tercer", "cuarto", "quinto", "sexto"][rr]
        pred += (", el mejor de la liga" if alto and rr == 1 else ", el peor de la liga" if rr == 1 else
                 f", el {ord_} {'mejor' if alto else 'peor'} de la liga")
    return dict(clave=clave, grupo=grupo, signo=signo, peso=peso, titulo=f"{'Muchos' if alto else 'Pocos'} puntos por partido", cifra=_d(m),
                viz={"tipo": "barra", "v": m, "media": mu, "max": mx, "txt": f"media {_d(mu)}"}, frase=frase,
                hecho=f"{_el(T)} {pred}" if signo > 0 else "", suj=_el(T) if signo > 0 else "", pred=pred if signo > 0 else "",
                dato=dict(tipo="ppg", equipo=T, v=round(m, 3), mu=round(mu, 3)))


def _razon_nivel(ctx: _Ctx, buen: int, grupo: str, clave: str):
    """Cuánto de igualados van los dos (para el empate y para «sin empate»)."""
    pg, dp = ctx.ppg(), ctx.dif_pares()
    if not pg or not dp or ctx.h not in pg[0] or ctx.a not in pg[0]:
        return None
    ph, pa = pg[0][ctx.h], pg[0][ctx.a]
    d = abs(ph - pa)
    z = (d - dp[0]) / dp[1]
    peso = min(PESO_TOPE, abs(z))
    if peso < PESO_MIN:
        return None
    cerca = z < 0
    signo = buen * (1 if cerca else -1)       # buen=+1: lo que ayuda es estar igualados
    h_, a_ = _el(ctx.h), _el(ctx.a)
    frase = (f"{_El(ctx.h)} suma {_d(ph)} puntos por partido y {a_}, {_d(pa)}: van casi a la par." if cerca else
             f"{_El(ctx.h)} suma {_d(ph)} puntos por partido y {a_}, {_d(pa)}: hay distancia entre los dos.")
    pred = (f"entre {h_} y {a_} solo hay {_x(d, 'punto', 'puntos')} por partido de diferencia" if cerca else
            f"entre {h_} y {a_} hay {_x(d, 'punto', 'puntos')} por partido de diferencia")
    suj = ""
    return dict(clave=clave, grupo=grupo, signo=signo, peso=peso, titulo="Muy igualados" if cerca else "Mucha distancia entre los dos",
                cifra=_d(d), viz={"tipo": "barra", "v": d, "media": dp[0], "max": math.ceil(dp[2] * 10) / 10, "txt": f"media {_d(dp[0])}"},
                frase=frase, hecho=pred if signo > 0 else "",
                suj=suj, pred=pred if signo > 0 else "",
                dato=dict(tipo="nivel", h=ctx.h, a=ctx.a, d=round(d, 3)))


def _razon_derbi(ctx: _Ctx, mas: bool, grupo: str):
    """Derbi clásico y tarjetas (20/12/2026, `ml.DERBI_TARJETAS`): a favor de «más» tarjetas, en contra de «menos»."""
    from .ml import DERBI_TARJETAS, es_derbi
    if not es_derbi(ctx.h, ctx.a):
        return None
    x = "1,2"
    return dict(clave="derbi:tarjetas", grupo=f"{grupo}:derbi", signo=1 if mas else -1, peso=1.5, titulo="Es un derbi", cifra=f"×{x}",
                viz=None, frase=f"Es un derbi: en los clásicos se ven unas {x} veces más tarjetas de lo normal.",
                hecho="", suj="", pred="", dato=dict(tipo="derbi", h=ctx.h, a=ctx.a, factor=DERBI_TARJETAS))


_ACC: dict = {}


def _acentos_nombre(n: str) -> str:
    """El nombre de un jugador con sus tildes («Pablo Ramon» → «Pablo Ramón») si la base de esta liga lo conoce; si no, tal cual."""
    import unicodedata
    llano = lambda w: "".join(c for c in unicodedata.normalize("NFD", str(w)) if unicodedata.category(c) != "Mn").lower()
    try:
        from . import report
        mp = report.mapa_acentos()
    except Exception:
        return n
    if n in mp:
        return mp[n]
    clave = id(mp)
    if _ACC.get("k") != clave:
        idx: dict = {}
        for v in mp.values():
            idx.setdefault(llano(v), set()).add(v)
        _ACC.clear()
        _ACC.update(k=clave, idx=idx)
    c = _ACC["idx"].get(llano(n), set())
    return next(iter(c)) if len(c) == 1 else n



def _razones_bajas(ctx: _Ctx, reglas: dict, grupo: str):
    """Bajas de titulares o clave que ayudan o estorban a la selección. reglas: {equipo: {"att": ±1, "def": ±1}}."""
    out = []
    for team, rg in reglas.items():
        try:
            its = [b for b in _bj.active_for(team, ctx.fecha) if not b.get("banquillo") and b.get("importancia") in ("clave", "titular")]
        except Exception:
            its = []
        if not its:
            continue
        trozos = []
        if rg.get("att") and rg.get("att") == rg.get("def"):
            trozos.append((rg["att"], its, ""))
        else:
            for g, pos, tag in (("att", ("DEL", "MED"), "en el ataque"), ("def", ("DEF", "POR"), "en la defensa")):
                if rg.get(g):
                    xs = [b for b in its if b["pos"] in pos]
                    if xs:
                        trozos.append((rg[g], xs, tag))
        for s, xs, tag in trozos:
            w = sum(1.3 if b["importancia"] == "clave" else 0.9 for b in xs)
            peso = min(2.2, w)
            nm = [_acentos_nombre(b["jugador"]) for b in xs]
            lista = nm[0] if len(nm) == 1 else f"{nm[0]} y {nm[1]}" if len(nm) == 2 else f"{nm[0]}, {nm[1]} y " + ("uno más" if len(nm) == 3 else f"otros {_nl(len(nm) - 2)}")
            mot = f" ({xs[0]['motivo'][:1].lower() + xs[0]['motivo'][1:]})" if len(xs) == 1 and xs[0].get("motivo") else ""
            frase = f"{_El(team)} no cuenta con {lista}{mot}."
            out.append(dict(clave=f"bajas:{team}:{','.join(sorted(nm))}", grupo=f"{grupo}:bajas:{team}:{tag}", signo=int(s), peso=peso,
                            titulo=f"Bajas {tag} {_del(team)}".replace("  ", " "),
                            cifra=f"{len(xs)} titular" + ("" if len(xs) == 1 else "es") + " de baja", viz=None, frase=frase,
                            hecho=f"{_el(team)} llega sin {lista}" if s > 0 else "", suj=_el(team) if s > 0 else "",
                            pred=f"llega sin {lista}" if s > 0 else "",
                            dato=dict(tipo="bajas", equipo=team, n=len(xs), jugadores=nm)))
    return out


# --------------------------------------------------------------------------------------------------------------------
# qué mercado es y qué se mira en cada uno
# --------------------------------------------------------------------------------------------------------------------

_re_hcp = re.compile(r"HCP_([LV])([+-])(\d)\.5$")
_re_tot = re.compile(r"(H1_|H2_)?TOT(\d+\.5)$")
_re_lt = re.compile(r"([LV])_TOT(\d+\.5)$")
_re_stl = re.compile(r"(TP|TI|FJ|PA|C|T)_(TOT|L|V)(\d+\.5)$")
_re_st1 = re.compile(r"(TP|TI|FJ|PA|C|T)_1X2$")
_re_cr1 = re.compile(r"(1X|X2|1|2)_Y_(MAS|MENOS)(\d)(\d)$")


def _unidades(m: str, o: str, h: str, a: str) -> tuple[str, list[dict]] | None:
    """(familia, unidades). Cada unidad es una idea que se comprueba sola. None si no sabemos tratarlo."""
    def res(S, tipo, mm=0):
        return dict(u="res", S=S, R=a if S == h else h, tipo=tipo, m=mm)
    if m == "1X2":
        if o == "1":
            return "res", [res(h, "gana")]
        if o == "2":
            return "res", [res(a, "gana")]
        if o == "X":
            return "x", [dict(u="emp", modo="X")]
    if m == "DNB" and o in ("1", "2"):
        return "dnb", [res(h if o == "1" else a, "dnb")]
    if m == "DOBLE":
        if o == "1X":
            return "doble", [res(h, "no_pierde")]
        if o == "X2":
            return "doble", [res(a, "no_pierde")]
        if o == "12":
            return "12", [dict(u="emp", modo="12")]
    if m in ("WTN_L", "WTN_V") and o == "sí":
        return "res", [res(h if m.endswith("L") else a, "gana_a_cero")]
    mh = _re_hcp.match(m)
    if mh and o in ("sí", "no"):
        eq = h if mh.group(1) == "L" else a
        rv = a if eq == h else h
        k = int(mh.group(3)) + 1
        if (mh.group(2), o) in (("+", "sí"), ("-", "no")):
            prot = eq if mh.group(2) == "+" else rv
            return "hcp", [res(prot, "prot", k)]
        tiene = eq if mh.group(2) == "-" else rv
        return "res", [res(tiene, "gana_por", k)]
    mt = _re_tot.match(m)
    if mt and o in ("más", "menos"):
        scope = {"H1_": "g1", "H2_": "g2", None: "goles"}[mt.group(1)]
        return ("tot_mas" if o == "más" else "tot_menos"), [dict(u="tot", stat=scope, L=float(mt.group(2)), mas=o == "más")]
    ml = _re_lt.match(m)
    if ml and o in ("más", "menos"):
        return ("eq_mas" if o == "más" else "eq_menos"), [dict(u="eq", stat="goles", Q=h if ml.group(1) == "L" else a,
                                                                L=float(ml.group(2)), mas=o == "más")]
    if m == "BTTS" and o in ("sí", "no"):
        return ("btts_si" if o == "sí" else "btts_no"), [dict(u="btts", si=o == "sí")]
    if m in ("CS_L", "CS_V") and o in ("sí", "no"):
        return "cs", [dict(u="cs", Q=h if m == "CS_L" else a, si=o == "sí")]
    me = _re_stl.match(m)
    if me and o in ("más", "menos"):
        st = _COD[me.group(1)]
        if me.group(2) == "TOT":
            return ("tot_mas" if o == "más" else "tot_menos"), [dict(u="tot", stat=st, L=float(me.group(3)), mas=o == "más")]
        return ("eq_mas" if o == "más" else "eq_menos"), [dict(u="eq", stat=st, Q=h if me.group(2) == "L" else a,
                                                                L=float(me.group(3)), mas=o == "más")]
    ms = _re_st1.match(m)
    if ms and o in ("1", "2"):
        return "s1x2", [dict(u="s1x2", stat=_COD[ms.group(1)], S=h if o == "1" else a)]
    mf = re.match(r"F_TOT(\d+\.5)$", m)
    if mf and o in ("más", "menos"):
        return ("tot_mas" if o == "más" else "tot_menos"), [dict(u="tot", stat="faltas", L=float(mf.group(1)), mas=o == "más")]
    mp = re.match(r"POS_L(\d+\.5)$", m)
    if mp and o in ("más", "menos"):
        return ("eq_mas" if o == "más" else "eq_menos"), [dict(u="eq", stat="posesion", Q=h, L=float(mp.group(1)), mas=o == "más")]
    if o == "sí":
        mc = _re_cr1.match(m)
        if mc:
            S = h if mc.group(1) in ("1", "1X") else a
            r1 = res(S, "gana" if mc.group(1) in ("1", "2") else "no_pierde")
            return "combo", [r1, dict(u="tot", stat="goles", L=float(f"{mc.group(3)}.{mc.group(4)}"), mas=mc.group(2) == "MAS")]
        mb = re.match(r"(1|2)_Y_BTTS$", m)
        if mb:
            return "combo", [res(h if mb.group(1) == "1" else a, "gana"), dict(u="btts", si=True)]
        if m == "BTTS_Y_MAS25":
            return "combo", [dict(u="btts", si=True), dict(u="tot", stat="goles", L=2.5, mas=True)]
        if m == "NOBTTS_Y_MENOS25":
            return "combo", [dict(u="btts", si=False), dict(u="tot", stat="goles", L=2.5, mas=False)]
    return None


def _unidad(ctx: _Ctx, u: dict, pre: str) -> list[dict]:
    """Las razones de una unidad."""
    h, a = ctx.h, ctx.a
    out: list = []
    add = lambda r: out.append(r) if r else None
    cnd = lambda t: "h" if t == h else "a"

    def freq(T, cond, ev, g, esc=1.0, **kw):
        add(_razon_freq(ctx, ev, T, cond, f"{pre}{g}", f"{ev.key}:{T}:{cond}", esc, **kw))

    def num(stat, T, lado, buen, g):
        add(_razon_num(ctx, stat, T, cnd(T), lado, buen, f"{pre}{g}", f"num:{stat}:{lado}:{T}"))

    tipo = u["u"]
    if tipo == "res":
        S, R, t, mm = u["S"], u["R"], u["tipo"], u["m"]
        evS, evR = {
            "gana": ("gana", "no_gana"), "dnb": ("gana", "no_gana"), "no_pierde": ("no_pierde", "no_gana"),
            "gana_por": ("gana_por", "pierde_por"), "prot": ("no_pierde_por", "no_gana_por"),
            "gana_a_cero": ("gana_a_cero", "no_marca"),
        }[t]
        eS, eR = ev_res(evS, mm), ev_res(evR, mm)
        freq(S, cnd(S), eS, "resS")
        freq(R, cnd(R), eR, "resR")
        freq(S, "t", eS, "formaS")
        freq(R, "t", eR, "formaR")
        freq(S, "x", eS, "h2h", 0.8, h2h_S=S)
        if t == "dnb":
            freq(R, cnd(R), ev_res("empata"), "empR", 0.7)
            freq(S, cnd(S), ev_res("empata"), "empS", 0.7)
        roles = [(S, "f", +1, "atqS"), (S, "c", -1, "defS"), (R, "f", -1, "atqR"), (R, "c", +1, "defR")]
        if t == "prot":
            roles = [(S, "c", -1, "defS"), (R, "f", -1, "atqR")]
        for st in ("goles", "xg"):
            for T, lado, b, g in roles:
                num(st, T, lado, b, g)
        add(_razon_ppg(ctx, S, +1, f"{pre}ppgS", f"ppg:{S}"))
        add(_razon_ppg(ctx, R, -1, f"{pre}ppgR", f"ppg:{R}"))
        out += _razones_bajas(ctx, {S: {"att": -1, "def": -1}, R: {"att": +1, "def": +1}}, pre)
    elif tipo == "emp":
        X = u["modo"] == "X"
        for T in (h, a):
            freq(T, cnd(T), ev_res("empata" if X else "no_empata"), f"emp{cnd(T)}")
            freq(T, "t", ev_res("empata" if X else "no_empata"), f"empf{cnd(T)}")
        freq(h, "x", ev_res("empata" if X else "no_empata"), "h2h", 0.8, h2h_S=h)
        b = -1 if X else +1                      # con muchos goles hay menos empates
        for st in ("goles", "xg"):
            for T in (h, a):
                for lado in ("f", "c"):
                    num(st, T, lado, b, f"{lado}{cnd(T)}")
        add(_razon_nivel(ctx, +1 if X else -1, f"{pre}nivel", "nivel"))
    elif tipo == "tot":
        st, L, mas = u["stat"], u["L"], u["mas"]
        if not ctx.stat_ok(st):
            return out
        ev = ev_tot(st, L, mas)
        for T in (h, a):
            freq(T, cnd(T), ev, f"f{cnd(T)}")
            freq(T, "t", ev, f"f6{cnd(T)}")
        freq(h, "x", ev, "h2h", 0.8, h2h_S=h)
        b = 1 if mas else -1
        if st == "tarjetas":
            add(_razon_derbi(ctx, mas, pre))
        if st in ("goles", "corners", "tiros", "apuerta", "faltas", "tarjetas", "fj", "paradas"):
            for T in (h, a):
                for lado in ("f", "c"):
                    for s2 in ((st, "xg") if st == "goles" else (st,)):
                        num(s2, T, lado, b, f"{lado}{cnd(T)}")
        if st in ("goles", "g1", "g2"):
            out += _razones_bajas(ctx, {T: {"att": -b, "def": +b} for T in (h, a)}, pre)
    elif tipo == "eq":
        Q, st, L, mas = u["Q"], u["stat"], u["L"], u["mas"]
        if not ctx.stat_ok(st):
            return out
        R = a if Q == h else h
        b = 1 if mas else -1
        if st == "tarjetas":
            add(_razon_derbi(ctx, mas, pre))
        freq(Q, cnd(Q), ev_eq(st, L, mas, "f"), "q")
        freq(Q, "t", ev_eq(st, L, mas, "f"), "q6")
        if STATS[st]["c"]:
            freq(R, cnd(R), ev_eq(st, L, mas, "c"), "r")
        num(st, Q, "f", b, "q")
        if STATS[st]["c"]:
            num(st, R, "c", b, "r")
        if st == "goles":
            num("xg", Q, "f", b, "q")
            num("xg", R, "c", b, "r")
            out += _razones_bajas(ctx, {Q: {"att": -b, "def": 0}, R: {"att": 0, "def": +b}}, pre)
    elif tipo == "btts":
        si = u["si"]
        ev = ev_btts(si)
        for T in (h, a):
            freq(T, cnd(T), ev, f"b{cnd(T)}")
            freq(T, "t", ev, f"b6{cnd(T)}")
            freq(T, cnd(T), ev_res("marca" if si else "no_marca"), f"atq{cnd(T)}")
            freq(T, cnd(T), ev_res("encaja" if si else "a_cero"), f"def{cnd(T)}")
        freq(h, "x", ev, "h2h", 0.8, h2h_S=h)
        b = 1 if si else -1
        for st in ("goles", "xg"):
            for T in (h, a):
                num(st, T, "f", b, f"atq{cnd(T)}")
                num(st, T, "c", b, f"def{cnd(T)}")
        out += _razones_bajas(ctx, {T: {"att": -b, "def": +b} for T in (h, a)}, pre)
    elif tipo == "cs":
        Q, si = u["Q"], u["si"]
        R = a if Q == h else h
        freq(Q, cnd(Q), ev_res("a_cero" if si else "encaja"), f"def{cnd(Q)}")
        freq(R, cnd(R), ev_res("no_marca" if si else "marca"), f"atq{cnd(R)}")
        freq(Q, "t", ev_res("a_cero" if si else "encaja"), "q6")
        freq(R, "t", ev_res("no_marca" if si else "marca"), "r6")
        b = 1 if si else -1
        for st in ("goles", "xg"):
            num(st, Q, "c", -b, f"def{cnd(Q)}")
            num(st, R, "f", -b, "atq" + cnd(R))
        out += _razones_bajas(ctx, {Q: {"att": 0, "def": -b}, R: {"att": +b, "def": 0}}, pre)
    elif tipo == "s1x2":
        S, st = u["S"], u["stat"]
        if not ctx.stat_ok(st):
            return out
        R = a if S == h else h
        freq(S, cnd(S), ev_s1x2(st, True), "s")
        freq(R, cnd(R), ev_s1x2(st, False), "r")
        num(st, S, "f", +1, "sf")
        num(st, R, "f", -1, "rf")
        if STATS[st]["c"]:
            num(st, S, "c", -1, "sc")
            num(st, R, "c", +1, "rc")
    return out


# --------------------------------------------------------------------------------------------------------------------
# API de cálculo
# --------------------------------------------------------------------------------------------------------------------
_CTX: dict = {}


def _matches():
    from . import report
    M = report.MATCHES_REF.get("m")
    if M is None:
        from . import db
        M = db.load_matches()
    return M


def _ctx(M, mid: str, h: str, a: str) -> _Ctx:
    k = (id(M), len(M), mid, h, a)
    if k not in _CTX:
        if len(_CTX) > 300:
            _CTX.clear()
        _CTX[k] = _Ctx(M, mid, h, a)
    return _CTX[k]


def familia(market: str, outcome: str, home: str, away: str) -> str | None:
    x = _unidades(market, outcome, home, away)
    return x[0] if x else None


def razones(market: str, outcome: str, home: str, away: str, match_id: str, M: pd.DataFrame | None = None) -> list[dict]:
    """Las razones a favor (signo +1) y en contra (-1) de una selección, de más a menos peso. Solo cuenta lo jugado antes del
    partido, de esta temporada (y el cara a cara). Una lista vacía quiere decir que no sabemos tratar ese mercado o que no
    hay partidos suficientes."""
    x = _unidades(market, outcome, home, away)
    if not x:
        return []
    M = _matches() if M is None else M
    ctx = _ctx(M, match_id, home, away)
    if not ctx.ok:
        return []
    fam, us = x
    out: list = []
    for i, u in enumerate(us):
        out += _unidad(ctx, u, f"u{i}:" if len(us) > 1 else "")
    por_clave: dict = {}
    for r in out:
        por_clave.setdefault(r["clave"], []).append(r)
    out = []
    for rs in por_clave.values():
        if len({x["signo"] for x in rs}) > 1:      # en una apuesta de dos ideas, lo que sube una y baja la otra no cuenta
            continue
        out.append(max(rs, key=lambda x: x["peso"]))
    mejor: dict = {}
    for r in out:
        r["unidad"] = fam
        g = r["grupo"]
        if g not in mejor or r["peso"] > mejor[g]["peso"]:
            mejor[g] = r
    return sorted(mejor.values(), key=lambda r: -r["peso"])


def balance(razones_: list[dict]) -> float:
    """Suma de peso x signo: positivo si lo que va a favor pesa más que lo que va en contra."""
    return float(sum(r["peso"] * r["signo"] for r in razones_))


# --------------------------------------------------------------------------------------------------------------------
# la idea en una frase
# --------------------------------------------------------------------------------------------------------------------
_TAIL = {    # la cobertura del empate, dentro de la misma frase
    "dnb": [", y si acaba en empate, se devuelve el dinero.", ", y si empatan, el dinero vuelve.",
            ", y con un empate no se pierde nada."],
    "doble": [", y con el empate también se cobra.", ", y si empatan, también se cobra."],
    "12": [", y solo un empate la estropea.", ", y solo se pierde si empatan."],
}


def _hash(s: str, n: int) -> int:
    return int(hashlib.md5(s.encode("utf-8")).hexdigest(), 16) % n


def _clausula(r: dict, sin_peligro: bool = False) -> str:
    pred = r["pred"]
    if sin_peligro and "peligro" in pred and r.get("pred2"):
        pred = r["pred2"]
    return f"{r['suj']} {pred}".strip()


_CUANTOS = {"uno", "un", "una", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "10", "11", "12", "13", "14", "15", "16", "17", "18", "19",
            "ninguno", "todos", "sus", "los"}


def _unir(r1: dict, r2: dict | None, v: int) -> list[str]:
    """Las formas de decir dos hechos: el segundo no repite el sujeto si es el mismo, y una sola vez «peligro»."""
    c1 = _clausula(r1)
    if not r2:
        return [_cap(c1)]
    if r1["suj"] and r1["suj"] == r2["suj"]:
        p1, p2 = r1["pred"], r2["pred2"] if ("peligro" in r1["pred"] and "peligro" in r2["pred"] and r2.get("pred2")) else r2["pred"]
        for cc in (" en casa", " fuera"):
            if p1.endswith(cc) and p2.endswith(cc):
                p1 = p1[:-len(cc)]
        # «ha perdido por dos o más goles en cuatro… y en cinco de sus ocho partidos fuera», sin repetir el verbo
        w1, w2, c = p1.split(), p2.split(), 0
        while c < min(len(w1), len(w2)) and w1[c] == w2[c]:
            c += 1
        if c >= 2 and c < len(w2) and w2[c] in _CUANTOS:
            p2 = " ".join(w2[c - 1 if w2[c - 1] in ("en", "de", "con", "a") else c:])
        return [_cap(f"{r1['suj']} {p1}{', y ' if ',' in p1 else ' y '}{p2}")]
    c2 = _clausula(r2, sin_peligro="peligro" in c1)
    outs = []
    if len(c1) + len(c2) <= 150:
        outs += [f"{_cap(c1)}, y {c2}"] if "," in c1 else [f"{_cap(c1)} y {c2}", f"{_cap(c1)}, y {c2}"]
    if len(c1) <= 85 and len(c2) <= 85:
        outs.append(f"{_cap(c1)}. {_cap(c2)}")
    return outs or [_cap(c1)]


def _clase(r: dict) -> tuple:
    d = r.get("dato", {})
    return (d.get("tipo"), d.get("cond"))


def _idea(fam: str, hechos: list[dict], semilla: str, umbral: float = 0.65) -> str:
    hs = [x for x in hechos if x.get("hecho")]
    if not hs:
        return ""
    if umbral:
        hs = [x for x in hs if x["peso"] >= umbral] or hs[:1]
    h1, resto = hs[0], hs[1:]
    tails = _TAIL.get(fam)
    if tails:                                   # apuesta con empate cubierto: un solo hecho y la cobertura en la misma frase
        return _cap(_clausula(h1)) + tails[_hash(semilla + "t", len(tails))]

    def pref(x):
        mismo, dc = x["suj"] == h1["suj"], _clase(x) != _clase(h1)
        de = x.get("dato", {}).get("equipo") != h1.get("dato", {}).get("equipo")
        return 0 if mismo and dc else 1 if de and dc else 2 if de else 3 if dc else 4
    c1 = _clausula(h1)
    cand = [x for x in resto if not ("peligro" in c1 and "peligro" in x["pred"] and not x.get("pred2"))
            and not (x["pred"].startswith("llega sin") and c1.count("llega sin"))]   # «llega sin» una sola vez en la frase
    h2 = min(cand, key=pref) if cand else None
    formas = _unir(h1, h2, 0)
    return formas[_hash(semilla + "u", len(formas))] + "."


# --------------------------------------------------------------------------------------------------------------------
# HTML
# --------------------------------------------------------------------------------------------------------------------
CSS_PORQUE = """
/* El porqué de cada apuesta (19/12/2026, boceto aprobado): idea, tres razones con cifra, lo que puede torcerla y el pie */
.rc-mx:has(.pq) { border-left: 0; padding-left: 0; margin-top: 8px; }
.pq { display: flex; flex-direction: column; align-items: stretch; gap: 12px; text-transform: none; width: 100%; }
.rc-mx .pq > * { align-self: stretch; min-width: 0; }   /* llenan el ancho de la tarjeta, no solo lo que mide su contenido */
.pq * { box-sizing: border-box; }
.pq-lab { display: block; font: 700 11.5px var(--etiqueta, var(--display)); text-transform: uppercase; letter-spacing: .12em; color: var(--muted); margin: 0 0 6px; }
.pq-idea { background: #fff; box-shadow: 0 1px 0 rgba(18,38,58,.08), 0 14px 30px -22px rgba(18,38,58,.45); border-left: 5px solid var(--ambar); padding: 14px 18px 16px; }
.rc-mx .pq-idea p { margin: 0; font: 600 18px/1.4 var(--lectura, var(--body)); color: var(--navy); text-align: justify; hyphens: auto; }
.pq-rz { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 230px), 1fr)); gap: 12px; }
.pq-card { background: #fff; box-shadow: 0 1px 0 rgba(18,38,58,.08), 0 14px 30px -22px rgba(18,38,58,.45); padding: 13px 15px 15px; display: flex; flex-direction: column; gap: 8px; min-width: 0; }
.pq-t { font: 700 11.5px/1.25 var(--etiqueta, var(--display)); text-transform: uppercase; letter-spacing: .08em; color: var(--muted); overflow-wrap: anywhere; }
.pq-n { font: 400 38px/1 var(--titular, var(--display)); color: var(--navy); letter-spacing: .01em; white-space: nowrap; }
.pq-cas { display: flex; gap: 3px; flex-wrap: nowrap; }
.pq-cas i { display: block; flex: 1 1 0; min-width: 0; max-width: 20px; aspect-ratio: 1; background: #dfe5ec; }
.pq-cas i.on { background: var(--navy); }
.pq-br { display: flex; align-items: center; gap: 10px; }
.pq-bar { position: relative; flex: 1; height: 10px; background: #f1f4f8; min-width: 40px; }
.pq-bar .f { position: absolute; left: 0; top: 0; bottom: 0; background: var(--navy); }
.pq-bar .m { position: absolute; top: -5px; bottom: -5px; width: 3px; background: var(--ambar); transform: translateX(-1.5px); }
.pq-br small { flex: none; font: 600 11px var(--etiqueta, var(--display)); text-transform: uppercase; letter-spacing: .07em; color: var(--muted); white-space: nowrap; }
.rc-mx .pq-card p { margin: 2px 0 0; font: 400 13.5px/1.5 var(--lectura, var(--body)); color: var(--fg); text-align: justify !important; text-justify: inter-word; hyphens: auto; -webkit-hyphens: auto; overflow-wrap: break-word; }
.pq-tor { display: flex; gap: 12px; align-items: flex-start; background: #fff; box-shadow: 0 1px 0 rgba(18,38,58,.08), 0 14px 30px -22px rgba(18,38,58,.45); border-left: 5px solid #5b6b7c; padding: 13px 18px 14px; }
.pq-tor svg { flex: none; margin-top: 1px; }
.pq-tor .pq-lab { color: #5b6b7c; margin-bottom: 4px; }
.rc-mx .pq-tor p { margin: 0; font: 400 14px/1.55 var(--lectura, var(--body)); color: var(--fg); text-align: justify; hyphens: auto; }
.pq-pie { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
.pq-tg { display: inline-block; font: 700 11px var(--etiqueta, var(--display)); text-transform: uppercase; letter-spacing: .08em; color: var(--navy); background: var(--ambar); padding: 4px 8px 3px; white-space: nowrap; }
.pq-tg.l { background: #fff; box-shadow: 0 1px 0 rgba(18,38,58,.08), 0 8px 18px -14px rgba(18,38,58,.5); }
.pq-pie .pq-h { flex-basis: 100%; font: 400 13px var(--lectura, var(--body)); color: var(--muted); }
@media (min-width: 601px) { .pq-rz.c4 { grid-template-columns: repeat(2, 1fr); } }
@media (max-width: 600px) { .pq-rz { grid-template-columns: 1fr; } .rc-mx .pq-idea p { font-size: 16.5px; } .pq-tg { white-space: normal; text-wrap: balance; } }
"""

_WARN = ("<svg width='28' height='28' viewBox='0 0 28 28' aria-hidden='true'><path d='M14 3 L26 24 H2 Z' fill='none' stroke='#5b6b7c' "
         "stroke-width='2.2' stroke-linejoin='round'/><rect x='12.8' y='10' width='2.4' height='8' fill='#5b6b7c'/>"
         "<rect x='12.8' y='19.5' width='2.4' height='2.4' fill='#5b6b7c'/></svg>")
e = html.escape


def _viz(v) -> str:
    if not v:
        return ""
    if v["tipo"] == "casillas":
        return "<div class='pq-cas' aria-hidden='true'>" + "".join(f"<i class='{'on' if i < v['k'] else ''}'></i>" for i in range(v["n"])) + "</div>"
    mx = max(v["max"], 1e-9)
    return (f"<div class='pq-br' aria-hidden='true'><span class='pq-bar'><span class='f' style='width:{min(100, v['v'] / mx * 100):.1f}%'></span>"
            f"<span class='m' style='left:{min(100, v['media'] / mx * 100):.1f}%'></span></span><small>{e(v['txt'])}</small></div>")


def _txt(t: str, equipos) -> str:
    """Frase plana a HTML escapado, con los jugadores (y entrenadores) como enlace a su ficha (#j/<id>)."""
    try:
        from . import report
        h = report._enlaza_nombres(t, equipos)
        # el punto final no puede caer solo en otra línea tras el icono del último nombre (móvil)
        return re.sub(r"(<a [^>]*>[^<]*</a>)([.,;:]+)$", r"<span style='white-space:nowrap'>\1\2</span>", h)
    except Exception:
        return e(t)


def _card(r: dict, equipos=()) -> str:
    return (f"<div class='pq-card'><div class='pq-t'>{e(r['titulo'])}</div><div class='pq-n'>{e(r['cifra'])}</div>{_viz(r['viz'])}"
            f"<p>{_txt(r['frase'], equipos)}</p></div>")


def _cada(p: float) -> str:
    dz = ("ninguna", "una", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez")
    pc = round(100 * p)
    k = max(1, min(10, round(pc / 10)))
    if k == 10:
        return "casi siempre"
    return ("casi " if pc - 10 * k <= -2 else "algo más de " if pc - 10 * k >= 2 else "") + f"{dz[k]} de cada diez veces"


def _prob_pie(r: dict, res: dict | None):
    p = float(r["prob"])
    l0 = r["legs"][0]
    cat = (res or {}).get("catalog")
    if len(r["legs"]) == 1 and l0["market"] == "DOBLE" and l0["outcome"] in ("1X", "X2") and cat is not None:
        cm = cat[cat.match_id == l0["match_id"]]
        P = {(x, y): float(v) for x, y, v in zip(cm.market, cm.outcome, cm.prob)}
        k = "1" if l0["outcome"] == "1X" else "2"
        if ("1X2", k) in P and ("1X2", "X") in P:
            p = (round(100 * P[("1X2", k)]) + round(100 * P[("1X2", "X")])) / 100
    return p


def _elegir(por_pata: list[list[dict]], extra_sem: str):
    """Razones a favor: la mejor de cada pata y se rellena con las siguientes hasta tres (una pata) o cuatro (varias)."""
    fav = [[r for r in rs if r["signo"] > 0] for rs in por_pata]
    if not any(r["peso"] >= 0.35 for rs in fav for r in rs):
        return [], None
    tope = 3 if len(por_pata) == 1 else 4
    elegidas: list = []
    usados: set = set()
    for rs in fav:                                   # al menos una por pata
        if rs and len(elegidas) < tope:
            elegidas.append(rs[0])
            usados.add(rs[0]["clave"])
    resto = sorted([r for rs in fav for r in rs if r["clave"] not in usados], key=lambda r: -r["peso"])
    for r in resto:
        if len(elegidas) >= tope:
            break
        elegidas.append(r)
    elegidas.sort(key=lambda r: -r["peso"])
    contra = [r for rs in por_pata for r in rs if r["signo"] < 0 and r["peso"] >= 0.8]
    contra = max(contra, key=lambda r: r["peso"]) if contra else None
    return elegidas, contra


def _sin_repetir(por_pata: list[list[dict]]) -> list[list[dict]]:
    """Una misma cifra no sale dos veces en una apuesta de varias patas; si en una ayuda y en otra estorba, no sale."""
    if len(por_pata) < 2:
        return por_pata
    claves: dict = {}
    for i, rs in enumerate(por_pata):
        for x in rs:
            claves.setdefault(x["clave"], []).append((i, x))
    quitar: set = set()
    for c, lst in claves.items():
        if len(lst) < 2:
            continue
        if len({x["signo"] for _, x in lst}) > 1:
            quitar |= {(c, i) for i, _ in lst}
        else:
            top = max(lst, key=lambda t: t[1]["peso"])[0]
            quitar |= {(c, i) for i, _ in lst if i != top}
    return [[x for x in rs if (x["clave"], i) not in quitar] for i, rs in enumerate(por_pata)]


def _bajas_sin_repetir(por_pata: list[list[dict]]) -> list[list[dict]]:
    """Las bajas de un mismo equipo no salen dos veces en una apuesta («3 bajas» y «Bajas en el ataque» con los mismos
    nombres): de las que comparten algún jugador se queda la más concreta (la de menos jugadores)."""
    todas = [(i, x) for i, rs in enumerate(por_pata) for x in rs if x.get("dato", {}).get("tipo") == "bajas"]
    quitar: set = set()
    kept: list = []
    for i, x in sorted(todas, key=lambda t: (len(t[1]["dato"]["jugadores"]), -t[1]["peso"])):
        d = x["dato"]
        if any(k["dato"]["equipo"] == d["equipo"] and k["signo"] == x["signo"] and set(k["dato"]["jugadores"]) & set(d["jugadores"]) for k in kept):
            quitar.add((i, x["clave"]))
        else:
            kept.append(x)
    return [[x for x in rs if (i, x["clave"]) not in quitar] for i, rs in enumerate(por_pata)]


def porque_html(r: dict, home: str, away: str, res: dict | None = None) -> str:
    """El «Más info» de una apuesta: idea, tres razones, lo que puede torcerla y el pie. Sin razones útiles, el de siempre."""
    from . import report
    res = res or report.RES_REF.get("res") or {}
    por_pata: list = []
    fams: list = []
    mid = r["legs"][0]["match_id"] if r.get("legs") else ""
    for l in r.get("legs", []):
        try:
            rs = razones(l["market"], l["outcome"], home, away, l["match_id"])
        except Exception as ex:
            print(f"[aviso] razones ({home}-{away}, {l['market']}): {ex}")
            rs = []
        por_pata.append(rs)
        fams.append(familia(l["market"], l["outcome"], home, away))
    por_pata = _bajas_sin_repetir(_sin_repetir(por_pata))
    elegidas, contra = _elegir(por_pata, mid)
    cuenta_t: dict = {}
    for x in elegidas:
        cuenta_t[x["titulo"]] = cuenta_t.get(x["titulo"], 0) + 1
    elegidas = [dict(x, titulo=f"{x['titulo']} {_del(x['dato']['equipo'])}") if cuenta_t[x["titulo"]] > 1 and x.get("dato", {}).get("equipo")
                else x for x in elegidas]
    viejo = getattr(report, "_porque_rec_viejo", None)
    if not elegidas:
        return viejo(r, home, away, res, as_html=True) if viejo else ""
    sem = f"{mid}|" + "+".join(f"{l['market']}:{l['outcome']}" for l in r["legs"])
    ids_el = {x["clave"] for x in elegidas}
    # los dos hechos que van a la idea: el más fuerte de cada pata (o los dos más fuertes de la única)
    if len(por_pata) == 1:
        hs = [x for x in sorted(por_pata[0], key=lambda x: -x["peso"]) if x["signo"] > 0 and x["hecho"] and x["clave"] in ids_el]
    else:
        hs = []
        for rs in por_pata:
            c = [x for x in rs if x["signo"] > 0 and x["hecho"] and x["clave"] in ids_el]
            if c:
                hs.append(max(c, key=lambda x: x["peso"]))
        hs = sorted(hs, key=lambda x: -x["peso"])
    fam = fams[0] if len(fams) == 1 else "combo"
    idea = _idea(fam, hs, sem, 0.65 if len(por_pata) == 1 else 0.0)
    if not idea:                       # ningún hecho con sujeto y verbo: lo que haya, como frase suelta
        idea = elegidas[0]["frase"]
    p = _prob_pie(r, res)
    cuota = f"{1 / p:.2f}".replace(".", ",")
    tor = ""
    if contra:
        tor = (f"<div class='pq-tor'>{_WARN}<div><span class='pq-lab'>Lo que puede torcerla</span><p>{_txt(contra['frase'], (home, away))}</p></div></div>")
    return ("<div class='pq'>"
            f"<div class='pq-idea'><span class='pq-lab'>Por qué</span><p>{_txt(idea, (home, away))}</p></div>"
            f"<div class='pq-rz{" c4" if len(elegidas) == 4 else ""}'>{''.join(_card(x, (home, away)) for x in elegidas)}</div>{tor}"
            f"<div class='pq-pie'><span class='pq-tg l'>Sale {e(_cada(p))}</span><span class='pq-tg'>Cuota justa {cuota}</span>"
            "<span class='pq-h'>Si la casa paga más, hay valor.</span></div></div>")
