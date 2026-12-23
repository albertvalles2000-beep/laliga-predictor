"""«A favor y en contra» (19/12/2026, bocetos A, B y C aprobados): lo que cada equipo hace y lo que concede.

- A «Espejo» (ficha de un partido sin jugar, pestaña Análisis): local a la izquierda y visitante a la derecha, por cifra lo
  que hace (barra llena) y lo que le hacen (barra clara), con la media de la liga escrita y las etiquetas de los tres
  primeros y los tres últimos. Arriba, «Lo que más destaca» con dos o tres frases.
- B «El cruce» (pestaña Mercados): lo que saca uno contra lo que concede el otro, en frase y en números, con lo que
  esperamos (las predicciones EXP del blend) y la raya ámbar si el cruce es claro.
- C «Ficha de equipo»: tabla de pizarra con a favor, en contra y los dos puestos, en total, en casa y fuera.

Cuatro grupos por orden de importancia: Ataque, Balón, Defensa y Disciplina. En B, Ataque y Disciplina van abiertos y
Balón y Defensa plegados; en A (desde el 21/12/2026) solo Ataque va abierto. Los datos salen de `matches` (partidos jugados de la temporada en curso) y de `team_box`; se
calculan una sola vez por compilación con `preparar(matches)`. Una cifra que falte o esté vacía en más de la mitad de los
partidos no sale (en Segunda, centros, balones largos e intercepciones).

Uso desde report.py: `_af.preparar(matches)` antes de montar las fichas y, en cada ficha de un partido sin jugar,
`_af.espejo_html(home, away)` y `_af.cruce_html(home, away, E)`. Los estilos y el script de los selectores van pegados
a la primera ficha de equipo (`recursos()`), con guarda para no duplicarse.
"""
from __future__ import annotations

import html
import json
import re

import numpy as np
import pandas as pd

from . import crests, nombres

e = html.escape

# clave, nombre, grupo, decimales, es %, (verbo a favor, verbo en contra), sustantivo de las frases, claves del blend (local, visitante)
# «en contra» = lo que hace el rival en sus partidos. La posesión no tiene «en contra» (es 100 menos la suya).
FIGS = [
    ("gol", "Goles", "Ataque", 2, False, ("marca", "encaja"), "goles", ("home_goals", "away_goals")),
    ("sho", "Tiros", "Ataque", 1, False, ("tira", "le tiran"), "tiros", ("hs", "as")),
    ("sot", "Tiros a puerta", "Ataque", 1, False, ("tira", "le tiran"), "tiros a puerta", ("hst", "ast")),
    ("cor", "Córners", "Ataque", 1, False, ("saca", "concede"), "córners", ("hc", "ac")),
    ("cen", "Centros", "Ataque", 1, False, ("centra", "le centran"), "centros", None),
    ("off", "Fueras de juego", "Ataque", 1, False, ("le pitan", "provoca"), "fueras de juego", ("hoff", "aoff")),
    ("pos", "Posesión", "Balón", 0, True, ("tiene", None), "posesión", ("hposs", "aposs")),
    ("pas", "Pases", "Balón", 0, False, ("da", "le dan"), "pases", None),
    ("pre", "Precisión del pase", "Balón", 1, True, ("acierta", "le aciertan"), "precisión", None),
    ("lar", "Balones largos", "Balón", 1, False, ("juega", "le juegan"), "balones largos", None),
    ("par", "Paradas", "Defensa", 1, False, ("para", "le paran"), "paradas", ("hsav", "asav")),
    ("ent", "Entradas ganadas", "Defensa", 1, False, ("gana", "le ganan"), "entradas", None),
    ("int", "Intercepciones", "Defensa", 1, False, ("hace", "le hacen"), "intercepciones", None),
    ("des", "Despejes", "Defensa", 1, False, ("hace", "le hacen"), "despejes", None),
    ("blo", "Tiros bloqueados", "Defensa", 1, False, ("bloquea", "le bloquean"), "tiros", None),
    ("fal", "Faltas", "Disciplina", 1, False, ("hace", "recibe"), "faltas", None),
    ("tar", "Tarjetas", "Disciplina", 2, False, ("ve", "provoca"), "tarjetas", ("hcards", "acards")),
]
FIG = {f[0]: f for f in FIGS}
GRUPOS = ("Ataque", "Balón", "Defensa", "Disciplina")
PLEGADOS = ("Balón", "Defensa")           # «El cruce» (y la tabla de equipo): Ataque y Disciplina, abiertos
PLEGADOS_ESPEJO = ("Balón", "Defensa", "Disciplina")   # 21/12/2026 (P17, opción A): en el Espejo de la ficha, solo Ataque abierto
SIN_CONTRA = {"pos"}
# columnas de team_box; las que valen 0 cuando ESPN no las dio se cuentan como vacías
_TB = {"cen": "totalCrosses", "lar": "totalLongBalls", "ent": "effectiveTackles", "int": "interceptions",
       "des": "totalClearance", "blo": "blockedShots", "pas": "totalPasses"}
_TB_CERO_VACIO = {"cen", "lar", "ent", "int", "des"}
_ORD = {2: "segundo", 3: "tercer"}   # «el tercer equipo», no «el tercero equipo»
# peso de cada cifra en «Lo que más destaca»: lo que decide partidos primero
_PESO_DEST = {"gol": 1.8, "sho": 1.5, "sot": 1.5, "par": 0.8, "cor": 0.75, "cen": 0.8, "off": 0.7,
              "pas": 0.8, "lar": 0.7, "ent": 0.8, "int": 0.7, "des": 0.6, "blo": 0.7, "fal": 0.8, "tar": 0.9}


# «Lo que más destaca» (19/12/2026): frases a mano para cada cifra y lado, para que se lean como se habla («al que más tiros le paran»,
# no «al que más paradas le paran»). REL: lo que va detrás de «es el equipo …» con «más» y con «menos»; PRED: lo que hace el otro,
# con la cifra en {n}.
_REL = {
    ("gol", "f"): "que {m} goles marca", ("gol", "c"): "que {m} goles encaja",
    ("sho", "f"): "que {m} tiros hace", ("sho", "c"): "al que {m} tiros le hacen",
    ("sot", "f"): "que {m} tiros a puerta hace", ("sot", "c"): "al que {m} tiros a puerta le hacen",
    ("cor", "f"): "que {m} córners saca", ("cor", "c"): "que {m} córners concede",
    ("cen", "f"): "que {m} centros hace", ("cen", "c"): "al que {m} centros le hacen",
    ("off", "f"): "al que {m} fueras de juego le pitan", ("off", "c"): "que {m} fueras de juego provoca",
    ("pos", "f"): "que {m} posesión tiene",
    ("pas", "f"): "que {m} pases da", ("pas", "c"): "al que {m} pases le dan",
    ("pre", "f"): "con {M} precisión en el pase", ("pre", "c"): "cuyos rivales pasan con {M} precisión",
    ("lar", "f"): "que {m} balones largos juega", ("lar", "c"): "al que {m} balones largos le juegan",
    ("par", "f"): "que {m} paradas hace", ("par", "c"): "al que {m} tiros le paran",
    ("ent", "f"): "que {m} entradas gana", ("ent", "c"): "al que {m} entradas le ganan",
    ("int", "f"): "que {m} intercepciones hace", ("int", "c"): "al que {m} intercepciones le hacen",
    ("des", "f"): "que {m} despejes hace", ("des", "c"): "al que {m} despejes le hacen",
    ("blo", "f"): "que {m} tiros bloquea", ("blo", "c"): "al que {m} tiros le bloquean",
    ("fal", "f"): "que {m} faltas hace", ("fal", "c"): "que {m} faltas recibe",
    ("tar", "f"): "que {m} tarjetas ve", ("tar", "c"): "contra el que {m} tarjetas ven los rivales",
}
_PRED = {
    ("gol", "f"): "marca {n} goles", ("gol", "c"): "encaja {n} goles",
    ("sho", "f"): "hace {n} tiros", ("sho", "c"): "recibe {n} tiros",
    ("sot", "f"): "hace {n} tiros a puerta", ("sot", "c"): "recibe {n} tiros a puerta",
    ("cor", "f"): "saca {n} córners", ("cor", "c"): "concede {n} córners",
    ("cen", "f"): "hace {n} centros", ("cen", "c"): "recibe {n} centros",
    ("off", "f"): "ve pitados {n} fueras de juego", ("off", "c"): "provoca {n} fueras de juego",
    ("pos", "f"): "tiene {n} de posesión",
    ("pas", "f"): "da {n} pases", ("pas", "c"): "deja dar {n} pases",
    ("pre", "f"): "acierta el {n} de sus pases", ("pre", "c"): "deja que sus rivales acierten el {n} de sus pases",
    ("lar", "f"): "juega {n} balones largos", ("lar", "c"): "recibe {n} balones largos",
    ("par", "f"): "hace {n} paradas", ("par", "c"): "ve parados {n} tiros",
    ("ent", "f"): "gana {n} entradas", ("ent", "c"): "pierde {n} entradas",
    ("int", "f"): "hace {n} intercepciones", ("int", "c"): "sufre {n} intercepciones",
    ("des", "f"): "hace {n} despejes", ("des", "c"): "obliga al rival a {n} despejes",
    ("blo", "f"): "bloquea {n} tiros", ("blo", "c"): "ve bloqueados {n} tiros",
    ("fal", "f"): "hace {n} faltas", ("fal", "c"): "recibe {n} faltas",
    ("tar", "f"): "ve {n} tarjetas", ("tar", "c"): "provoca {n} tarjetas a sus rivales",
}
_COMO = {"h": "Como local", "a": "Como visitante"}


# ------------------------------------------------------------------------------------------------ cálculo
class Datos:
    """Medias y puestos de la temporada. ctx: 'tot' (todos), 'h' (en casa) y 'a' (fuera). Columnas «<clave>_f» y «<clave>_c»."""
    def __init__(self):
        self.figs: list[str] = []
        self.media: dict = {}     # (equipo, ctx) -> {col: valor}
        self.n: dict = {}         # (equipo, ctx) -> partidos
        self.puesto: dict = {}    # (ctx, col) -> {equipo: puesto}
        self.liga: dict = {}      # (ctx, col) -> media de la liga en esa situación
        self.nt: dict = {}        # (ctx, col) -> equipos con dato
        self.equipos: set = set()

    def v(self, t, ctx, col):
        x = self.media.get((t, ctx), {}).get(col)
        return None if x is None or x != x else float(x)

    def r(self, t, ctx, col):
        return self.puesto.get((ctx, col), {}).get(t)


ACTUAL: Datos | None = None
_CLAVE = None


def _val_tb(tb: pd.DataFrame, idx) -> dict:
    """De team_box, por partido, el valor de cada lado (local, visitante). Un partido con totalPasses == 0 en alguno de los
    dos equipos no cuenta para las cifras de team_box (ESPN no dio datos y quedaron en 0)."""
    out = {}
    if tb is None or tb.empty:
        return out
    H = tb[tb.side == "home"].drop_duplicates("match_id").set_index("match_id")
    A = tb[tb.side == "away"].drop_duplicates("match_id").set_index("match_id")
    ids = H.index.intersection(A.index)
    ok = ids[((H.loc[ids, "totalPasses"].fillna(0) > 0) & (A.loc[ids, "totalPasses"].fillna(0) > 0)).to_numpy()]
    g = lambda D, c: pd.to_numeric(D.loc[ok, c], errors="coerce").reindex(idx).astype(float)
    for k, col in _TB.items():
        if col not in H.columns or col not in A.columns:
            continue
        h, a = g(H, col), g(A, col)
        if k in _TB_CERO_VACIO:
            h, a = h.where(h > 0), a.where(a > 0)
        out[k] = (h, a)
    ha, aa = g(H, "accuratePasses"), g(A, "accuratePasses")
    ht, at = g(H, "totalPasses"), g(A, "totalPasses")
    out["pre"] = (100 * ha / ht, 100 * aa / at)
    out["pos"] = (g(H, "possessionPct"), g(A, "possessionPct"))
    return out


def preparar(matches: pd.DataFrame, team_box: pd.DataFrame | None = None, season: str | None = None, guardar: bool = True) -> Datos:
    """Calcula todo de una pasada con pandas sobre la temporada y lo deja en `ACTUAL`. Si ya está calculado para estos
    mismos partidos jugados, no repite."""
    global ACTUAL, _CLAVE
    if not guardar:
        return _calcula(matches, team_box, season)
    pl = matches[matches.played.astype(bool)]
    season = season or (pl.season.max() if len(pl) else None)
    clave = (season, len(pl), int(pl.fthg.fillna(0).sum() + pl.ftag.fillna(0).sum()), team_box is None)
    if ACTUAL is not None and _CLAVE == clave:
        return ACTUAL
    ACTUAL, _CLAVE = _calcula(matches, team_box, season), clave
    return ACTUAL


def _calcula(matches: pd.DataFrame, team_box: pd.DataFrame | None, season: str | None) -> Datos:
    D = Datos()
    pl = matches[matches.played.astype(bool)]
    season = season or (pl.season.max() if len(pl) else None)
    m = pl[pl.season == season].drop_duplicates("match_id").set_index("match_id")
    if m.empty:
        return D
    if team_box is None:
        try:
            from . import db
            team_box = db.load_table("team_box")
        except Exception:
            team_box = None
    num = lambda c: pd.to_numeric(m[c], errors="coerce").astype(float) if c in m else pd.Series(np.nan, index=m.index)
    own = {"gol": (num("fthg"), num("ftag")), "sho": (num("hs"), num("as_")), "sot": (num("hst"), num("ast")),
           "cor": (num("hc"), num("ac")), "off": (num("hoff"), num("aoff")), "par": (num("hsav"), num("asav")),
           "fal": (num("hf"), num("af")), "tar": (num("hy") + num("hr"), num("ay") + num("ar"))}
    own.update(_val_tb(team_box, m.index))
    filas = []
    for ctx, eq, (i0, i1) in (("h", m.home, (0, 1)), ("a", m.away, (1, 0))):
        d = pd.DataFrame({"team": eq.to_numpy(), "ctx": ctx}, index=m.index)
        for k, par in own.items():
            d[k + "_f"] = par[i0].to_numpy()
            if k not in SIN_CONTRA:
                d[k + "_c"] = par[i1].to_numpy()
        filas.append(d)
    L = pd.concat(filas, ignore_index=True)
    # una cifra que falta (o está vacía) en más de la mitad de los partidos no sale
    buenas = [k for k, *_ in FIGS if k in own and L[k + "_f"].notna().mean() >= .5
              and (k in SIN_CONTRA or L[k + "_c"].notna().mean() >= .5)]
    D.figs = buenas
    vc = [c for c in L.columns if c not in ("team", "ctx") and c.rsplit("_", 1)[0] in buenas]
    D.equipos = set(L.team)
    for ctx in ("tot", "h", "a"):
        S = L if ctx == "tot" else L[L.ctx == ctx]
        mu = S.groupby("team")[vc].mean()
        n = S.groupby("team").size()
        rk = mu.rank(ascending=False, method="min")
        for t in mu.index:
            D.media[(t, ctx)] = {c: (None if pd.isna(x) else float(x)) for c, x in mu.loc[t].items()}
            D.n[(t, ctx)] = int(n[t])
        for c in vc:
            D.puesto[(ctx, c)] = {t: int(r) for t, r in rk[c].dropna().items()}
            D.liga[(ctx, c)] = float(S[c].mean()) if S[c].notna().any() else None
            D.nt[(ctx, c)] = int(mu[c].notna().sum())
    return D


def desde_ligaf(M: pd.DataFrame, resumenes: dict) -> Datos:
    """Liga F: las cifras de equipo de cada partido salen del resumen de ESPN (`est`). Ahí hay tiros, a puerta, córners,
    faltas, tarjetas, fueras de juego, paradas, posesión, pases (y su precisión), tiros bloqueados, entradas y despejes;
    no hay centros, balones largos ni intercepciones. Un partido sin cifras (o con pases a 0) no cuenta. No toca `ACTUAL`."""
    q = M[M.played.astype(bool)].copy()
    rows, tb = [], []
    f = lambda d, k: pd.to_numeric(d.get(k), errors="coerce") if d else np.nan
    for r in q.itertuples():
        est = (resumenes.get(str(r.match_id)) or resumenes.get(str(getattr(r, "id", ""))) or {}).get("est") or {}
        h, a = est.get("h") or {}, est.get("a") or {}
        ok = bool(h) and bool(a) and f(h, "totalPasses") > 0 and f(a, "totalPasses") > 0
        v = lambda d, k: f(d, k) if ok else np.nan
        rows.append({"match_id": r.match_id, "season": r.season, "home": r.home, "away": r.away, "played": True,
                     "fthg": r.fthg, "ftag": r.ftag,
                     "hs": v(h, "totalShots"), "as_": v(a, "totalShots"), "hst": v(h, "shotsOnTarget"), "ast": v(a, "shotsOnTarget"),
                     "hc": v(h, "wonCorners"), "ac": v(a, "wonCorners"), "hf": v(h, "foulsCommitted"), "af": v(a, "foulsCommitted"),
                     "hy": v(h, "yellowCards"), "ay": v(a, "yellowCards"), "hr": v(h, "redCards"), "ar": v(a, "redCards"),
                     "hoff": v(h, "offsides"), "aoff": v(a, "offsides"), "hsav": v(h, "saves"), "asav": v(a, "saves")})
        if ok:
            for lado, d in (("home", h), ("away", a)):
                tb.append({"match_id": r.match_id, "side": lado, **{k: f(d, k) for k in
                           ("possessionPct", "totalPasses", "accuratePasses", "blockedShots", "effectiveTackles", "totalClearance")}})
    if not rows:
        return Datos()
    return _calcula(pd.DataFrame(rows), pd.DataFrame(tb) if tb else pd.DataFrame(columns=["match_id", "side"]), None)


# ------------------------------------------------------------------------------------------------ utilidades
def _n(v, dec: int, pct: bool = False) -> str:
    if v is None or v != v:
        return "—"
    s = f"{v:,.{dec}f}".replace(",", "§").replace(".", ",").replace("§", ".")
    return s + ("\u202f%" if pct else "")


def _pu(r) -> str:
    return f"{r}.º"


def _luminancia(h: str) -> float:
    c = [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]


def _color_club(t: str) -> str | None:
    """El color del club si da al menos 3:1 de contraste sobre blanco (primero el del escudo, luego los de la camiseta)."""
    cand = [crests.color(t)]
    try:
        cand += list(crests.kit(t)[:2])
    except Exception:
        pass
    for c in cand:
        if isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c) and 1.05 / (_luminancia(c) + .05) >= 3:
            return c
    return None


def colores(home: str, away: str) -> tuple[str, str]:
    """Cada equipo con el color de su club (si da 3:1 sobre blanco y los dos se distinguen); si no, el azul marino del
    boceto para el local y el azul para el visitante."""
    ch, ca = _color_club(home), _color_club(away)
    if ch and ca:
        rgb = lambda h: [int(h[i:i + 2], 16) for i in (1, 3, 5)]
        if sum((p - q) ** 2 for p, q in zip(rgb(ch), rgb(ca))) ** .5 >= 110:
            return ch, ca
    return "#12263a", "#2563b8"


def _tslug(t: str) -> str:
    from .equipos import tslug
    return tslug(t)


def _crest(t: str, s: int) -> str:
    return crests.img(t, s)


def _lk(t: str, texto: str) -> str:
    return f"<a class='eq-lk' href='#{_tslug(t)}'>{texto}</a>"


def _el(t: str, mayus: bool = False, prep: str = "") -> str:
    """«el <Racing>» con el nombre en negrita y pulsable; `prep` «de» o «a» contrae («del», «al»)."""
    if prep == "de":
        art = nombres.del_(t)
    elif prep == "a":
        art = nombres.al(t)
    else:
        art = nombres.el(t)
    n = nombres.corto(t)
    pre = art[:-len(n)] if art.endswith(n) else art + " "
    if mayus:
        pre = pre[:1].upper() + pre[1:]
    return f"{e(pre)}<a class='eq-lk af-k' href='#{_tslug(t)}'><b>{e(n)}</b></a>"


def _tag(r: int, N: int, verbo: str) -> str:
    le = verbo.startswith("le ")
    pre = "al que" if le else "que"
    if r <= 3:
        return f"{_pu(r)} {pre} más {verbo}"
    n = N - r + 1
    if n <= 3:
        return f"{('al que' if le else 'el que') if n == 1 else _pu(n) + ' ' + pre} menos {verbo}"
    return ""


def _donde(ctx: str) -> str:
    return {"h": "en casa", "a": "fuera"}.get(ctx, "")


def _vacio(D: Datos | None):
    return D is None or not D.figs or not D.media


# ------------------------------------------------------------------------------------------------ A · Espejo
def _barra(v, m, escala) -> str:
    w = 0 if v is None else min(100, v / escala * 100)
    x = 0 if m is None else min(100, m / escala * 100)
    return f"<span class='af-bar'><i class='af-f' style='width:{w:.1f}%'></i><i class='af-mk' style='--x:{x:.1f}%'></i></span>"


def _item(D: Datos, t: str, ctx: str, k: str, lado: str, escala: float, mir: bool) -> str:
    f = FIG[k]
    col = f"{k}_{lado}"
    v, m, r, N = D.v(t, ctx, col), D.liga.get((ctx, col)), D.r(t, ctx, col), D.nt.get((ctx, col), 0)
    verbo = f[5][0 if lado == "f" else 1]
    tag = _tag(r, N, verbo) if r else ""
    nb = f"<div class='af-nb'><small>{e(verbo)}</small><b>{_n(v, f[3], f[4])}</b></div>"
    pie = f"<span class='af-md'>media {_n(m, f[3], f[4])}</span>" + (f"<em class='af-tg'>{e(tag)}</em>" if tag else "")
    barra = _barra(v, m, escala)
    if lado == "c":
        barra = barra.replace("class='af-f'", "class='af-f lt'")
    bc = f"<div class='af-bc'>{barra}<div class='af-ft'>{pie}</div></div>"
    return f"<div class='af-it{' mir' if mir else ''}'>{nb}{bc}</div>"


def _fila_a(D: Datos, h: str, a: str, k: str, vista: str) -> str:
    f = FIG[k]
    c1, c2 = ("h", "a") if vista == "sit" else ("tot", "tot")
    lados = ("f",) if k in SIN_CONTRA else ("f", "c")
    vals = [D.v(h, c1, f"{k}_{s}") for s in lados] + [D.v(a, c2, f"{k}_{s}") for s in lados]
    vals += [D.liga.get((c, f"{k}_{s}")) for c in {c1, c2} for s in lados]
    escala = max([x for x in vals if x is not None] or [1]) * 1.12 or 1
    izq = "".join(_item(D, h, c1, k, s, escala, True) for s in lados)
    der = "".join(_item(D, a, c2, k, s, escala, False) for s in lados)
    return f"<div class='af-ra'><div class='af-s h'>{izq}</div><div class='af-rn'>{e(f[1])}</div><div class='af-s a'>{der}</div></div>"


def _grupos(D: Datos, fila, ks_ok=None, plegados=PLEGADOS) -> str:
    out = ""
    for g in GRUPOS:
        ks = [f[0] for f in FIGS if f[2] == g and f[0] in D.figs and (ks_ok is None or ks_ok(f[0]))]
        if not ks:
            continue
        cuerpo = "".join(fila(k) for k in ks)
        if g in plegados:
            out += f"<details class='pl-dd af-dd'><summary>{g}</summary><div class='af-gb'>{cuerpo}</div></details>"
        else:
            out += f"<section class='af-g'><h4 class='af-gh'>{g}</h4>{cuerpo}</section>"
    return out


def _ctx_valido(D: Datos, h: str, a: str) -> bool:
    return (h, "h") in D.media and (a, "a") in D.media


def _nt(v, dec: int, pct: bool = False) -> str:
    """Como `_n`, pero en una frase «5,0» se dice «5» (las frases no llevan decimales en cero)."""
    t = _n(v, dec, pct)
    return t.replace(",0", "", 1) if dec == 1 and ",0" in t and not t.split(",0")[1][:1].isdigit() else t


def destacados(D: Datos, h: str, a: str, maximo: int = 3) -> list[str]:
    """«Lo que más destaca»: las frases de los cruces más claros. Cada una dice dónde está un equipo en una cifra (en su
    situación: el local en casa, el visitante fuera) y, detrás, qué hace el otro en esa misma cifra."""
    cand = []
    for t, ctx, o, octx in ((h, "h", a, "a"), (a, "a", h, "h")):
        for k in D.figs:
            if k in ("pos", "pre"):
                continue
            for lado in ("f", "c"):
                col = f"{k}_{lado}"
                r, N, v, m = D.r(t, ctx, col), D.nt.get((ctx, col), 0), D.v(t, ctx, col), D.liga.get((ctx, col))
                if not r or not m or v is None or N < 8 or not (r <= 3 or r > N - 3):
                    continue
                extremo = min(r, N - r + 1)
                # por importancia (pedido del usuario el 19/12: «córners no es lo más importante, primero tiros»)
                peso = _PESO_DEST.get(k, 1.0)
                cand.append((abs(v / m - 1) * (1.5 if extremo == 1 else 1) * peso, k, lado, t, ctx, o, octx, r, N, v, m))
    cand.sort(key=lambda x: -x[0])
    usadas, out, elegidas = set(), [], []
    for _, k, lado, t, ctx, o, octx, r, N, v, m in cand:
        rel = _REL.get((k, lado))
        if k in usadas or not rel:
            continue
        usadas.add(k)
        elegidas.append(k)
        f = FIG[k]
        mas = r <= 3
        pos = r if mas else N - r + 1
        rel = rel.format(m="más" if mas else "menos", M="más" if mas else "menos")
        cuerpo = f"es el equipo {rel}" if pos == 1 else f"es el {_ORD[pos]} equipo {rel}"
        txt = (f"{_COMO[ctx]}, {_el(t)} {cuerpo}: <b>{_nt(v, f[3], f[4])}</b> por partido "
               f"(la media es {_nt(m, f[3], f[4])}).")
        ol = "c" if lado == "f" else "f"
        vo = D.v(o, octx, f"{k}_{ol}")
        pr = _PRED.get((k, ol))
        if vo is not None and pr:
            txt += f" {_COMO[octx]}, {_el(o)} {pr.format(n='<b>' + _nt(vo, f[3], f[4]) + '</b>')} por partido."
        out.append(txt)
        if len(out) >= maximo:
            break
    # y se leen en el orden de la tabla (Ataque primero: goles, tiros, a puerta…), no por lo llamativo
    orden = {k: i for i, k in enumerate(FIG)}
    return [x for _, x in sorted(zip(elegidas, out), key=lambda p: orden.get(p[0], 99))]


def destacados_equipo(D: Datos, t: str, el, maximo: int = 3) -> list[str]:
    """«Lo que más destaca» de un equipo solo (ficha de equipo de Liga F, 20/12/2026): las cifras donde está entre los tres
    primeros o los tres últimos de la liga, las que decidirían partidos primero. `el(t)` da «El Barça» con su artículo."""
    cand = []
    for k in D.figs:
        if k in ("pos", "pre"):
            continue
        for lado in ("f", "c"):
            col = f"{k}_{lado}"
            r, N, v, m = D.r(t, "tot", col), D.nt.get(("tot", col), 0), D.v(t, "tot", col), D.liga.get(("tot", col))
            if not r or not m or v is None or N < 8 or not (r <= 3 or r > N - 3):
                continue
            extremo = min(r, N - r + 1)
            cand.append((abs(v / m - 1) * (1.5 if extremo == 1 else 1) * _PESO_DEST.get(k, 1.0), k, lado, r, N, v, m))
    cand.sort(key=lambda x: -x[0])
    usadas, out, elegidas = set(), [], []
    for _, k, lado, r, N, v, m in cand:
        rel = _REL.get((k, lado))
        if k in usadas or not rel:
            continue
        usadas.add(k)
        elegidas.append(k)
        f = FIG[k]
        mas = r <= 3
        pos = r if mas else N - r + 1
        rel = rel.format(m="más" if mas else "menos", M="más" if mas else "menos")
        cuerpo = f"es el equipo {rel}" if pos == 1 else f"es el {_ORD[pos]} equipo {rel}"
        out.append(f"{el(t)} {cuerpo}: <b>{_nt(v, f[3], f[4])}</b> por partido (la media es {_nt(m, f[3], f[4])}).")
        if len(out) >= maximo:
            break
    orden = {k: i for i, k in enumerate(FIG)}
    return [x for _, x in sorted(zip(elegidas, out), key=lambda p: orden.get(p[0], 99))]


def espejo_html(home: str, away: str, D: Datos | None = None, panel: bool = False) -> str:
    """Boceto A. Por defecto se enseña «<Local> en casa · <Visitante> fuera»; el otro botón, la temporada entera de cada uno."""
    D = D or ACTUAL
    if _vacio(D) or not _ctx_valido(D, home, away):
        return ""
    ch, ca = colores(home, away)
    th = (f"<div class='af-th'><div class='af-tt h'>{_lk(home, f'<b>{e(nombres.corto(home))}</b>')}{_crest(home, 44)}</div><div class='af-tm'></div>"
          f"<div class='af-tt a'>{_crest(away, 44)}{_lk(away, f'<b>{e(nombres.corto(away))}</b>')}</div></div>")
    vistas = ""
    for v in ("sit", "tot"):
        cuerpo = _grupos(D, lambda k, v=v: _fila_a(D, home, away, k, v), plegados=PLEGADOS_ESPEJO)
        vistas += f"<div class='af-v' data-v='{v}'{'' if v == 'sit' else ' hidden'}>{th}{cuerpo}</div>"
    dest = destacados(D, home, away)
    lead = ("<div class='af-lead'><h4>Lo que más destaca</h4>" + "".join(f"<p>{x}</p>" for x in dest) + "</div>") if dest else ""
    sel = ("<div class='af-sel' role='group' aria-label='Qué partidos se cuentan'>"
           f"<button type='button' data-af='v:sit' aria-pressed='true'>{e(nombres.corto(home))} en casa · {e(nombres.corto(away))} fuera</button>"
           "<button type='button' data-af='v:tot' aria-pressed='false'>Esta temporada</button></div>")
    leg = ("<p class='af-leg'><i class='af-mk-l'></i>La marca de la barra es la media de la liga en esa situación (los locales en casa, "
           "los visitantes fuera). Barra llena: lo que hace el equipo. Barra clara: lo que le hacen. El 1.º es el que más.</p>")
    # 20/12/2026 (C2): la entradilla dice de qué partidos sale la comparación (con cuántos)
    _pj = lambda x: f"{x} {'partido' if x == 1 else 'partidos'}"
    nh, na_ = D.n.get((home, "h")), D.n.get((away, "a"))
    nth, nta = D.n.get((home, "tot")), D.n.get((away, "tot"))
    nn = {"sit": f"esta temporada, {nombres.corto(home)} en casa{f' ({_pj(nh)})' if nh else ''} y {nombres.corto(away)} fuera{f' ({_pj(na_)})' if na_ else ''}",
          "tot": f"esta temporada, todos sus partidos{f' ({nth} y {nta})' if nth and nta else ''}"}
    box = (f"<div class='af-box af-a' data-n='{e(json.dumps(nn, ensure_ascii=False))}' style='--ch:{ch};--ca:{ca}'>"
           f"<p class='af-sub'>Medias por partido · <span class='af-cn'>{e(nn['sit'])}</span></p>"
           f"{lead}{sel}{vistas}{leg}</div>")
    return f"<div class='panel'><h3>A favor y en contra</h3>{box}</div>" if panel else box


# ------------------------------------------------------------------------------------------------ B · El cruce
def _clara(a, b, ma, mb) -> bool:
    if None in (a, b, ma, mb) or not ma or not mb:
        return False
    da, db = a / ma - 1, b / mb - 1
    return (da > .10 and db > .10) or (da < -.10 and db < -.10)


def _celda(etq: str, v, m, escala, f, claro: bool) -> str:
    w = 0 if v is None else min(100, v / escala * 100)
    x = 0 if m is None else min(100, m / escala * 100)
    return (f"<div class='af-cl'><small>{etq}</small><b>{_n(v, f[3], f[4])}</b>"
            f"<span class='af-bar'><i class='af-f{' lt' if claro else ''}' style='width:{w:.1f}%'></i><i class='af-mk' style='--x:{x:.1f}%'></i></span>"
            f"<i class='af-lg'>media {_n(m, f[3], f[4])}</i></div>")


def _esp(E: dict, k: str, lado: int):
    """Lo que esperamos de una cifra para el local (0) o el visitante (1); None si no hay."""
    ks = FIG[k][7]
    if not ks or not E:
        return None
    if k == "pos":
        h = E.get("hposs")
        return None if h is None else (h if lado == 0 else 100 - h)
    x = E.get(ks[lado])
    return None if x is None or x != x else float(x)


# nombre en «Estadísticas previstas» (markets.RANGE_STATS) de cada cifra del cruce, para el local y el visitante
_RANGO = {"gol": ("Goles del local", "Goles del visitante"), "sho": ("Tiros del local", "Tiros del visitante"),
          "sot": ("Tiros a puerta del local", "Tiros a puerta del visitante"), "cor": ("Córners del local", "Córners del visitante"),
          "off": ("Fueras de juego del local", "Fueras de juego del visitante"), "tar": ("Tarjetas del local", "Tarjetas del visitante"),
          "par": ("Paradas del portero local", "Paradas del portero visitante")}


_SIN_PREV = ("cen", "fal")   # cifras de Ataque y Disciplina que sí comparten bloque con otras que tienen previsión


def _probable(PS: dict | None, k: str, lado: int) -> str:
    """Lo mismo que enseña «Estadísticas previstas» para esa cifra: lo más probable y, entre paréntesis, el margen amplio."""
    x = (PS or {}).get(_RANGO.get(k, ("", ""))[lado])
    if not x:
        return ""
    r = f" (de {x['lo']} a {x['hi']})" if x["lo"] < x["hi"] else ""
    return f"<em>Lo más probable: {x['moda']}{r}</em>"


def _ex_box(f, ex, PS, k: str, lado: int) -> str:
    if ex is None:
        return "<span class='af-arr'>→</span><div class='af-ex vac'><small>Media esperada</small><b>—</b><em>Sin previsión</em></div>"
    return (f"<span class='af-arr'>→</span><div class='af-ex'><small>Media esperada</small><b>{_n(ex, 1, f[4])}</b>"
            f"{_probable(PS, k, lado) or '<em>&nbsp;</em>'}</div>")


def _fila_b(D: Datos, E: dict, k: str, t1: str, c1: str, t2: str, c2: str, lado: int, ch: str, ca: str, PS: dict | None = None) -> str:
    """t1 saca en su situación c1 y t2 concede en la suya c2; `lado` 0 si t1 es el local."""
    f = FIG[k]
    a, b = D.v(t1, c1, f"{k}_f"), D.v(t2, c2, f"{k}_c")
    ma, mb = D.liga.get((c1, f"{k}_f")), D.liga.get((c2, f"{k}_c"))
    cl = _clara(a, b, ma, mb)
    vf, vc = f[5]
    ex = _esp(E, k, lado)
    sent = f"{e(f[1])} {_el(t1, False, 'de')}: {e(vf)} <b>{_n(a, f[3], f[4])}</b> {_donde(c1)} y "
    sent += (f"{_el(t2, False, 'a')} {e(vc)} " if vc.startswith("le ") else f"{_el(t2)} {e(vc)} ") + f"<b>{_n(b, f[3], f[4])}</b> {_donde(c2)}"
    if ex is not None:
        sent += f" → media esperada <b>{_n(ex, 1, f[4])}</b>"
    escala = max([x for x in (a, b, ma, mb) if x is not None] or [1]) * 1.12 or 1
    col1, col2 = (ch, ca) if lado == 0 else (ca, ch)
    celdas = (f"<div class='af-cw' style='--c:{col1}'>{_celda(e(nombres.corto(t1)) + ' ' + e(vf), a, ma, escala, f, False)}</div>"
              "<span class='af-vs'>contra</span>"
              f"<div class='af-cw' style='--c:{col2}'>{_celda(e(nombres.corto(t2)) + ' ' + e(vc), b, mb, escala, f, True)}</div>")
    if ex is not None or k in _SIN_PREV:       # las mismas columnas en todas las filas del bloque: sin previsión, casilla vacía
        celdas += _ex_box(f, ex, PS, k, lado)
    return f"<div class='af-cr{' clara' if cl else ''}'><p class='af-sn'>{sent}</p><div class='af-vz'>{celdas}</div></div>"


def _bloque_b(D: Datos, E: dict, k: str, home: str, away: str, ch: str, ca: str, PS: dict | None = None) -> str:
    f = FIG[k]
    if k == "pos":
        a, b = D.v(home, "h", "pos_f"), D.v(away, "a", "pos_f")
        ma, mb = D.liga.get(("h", "pos_f")), D.liga.get(("a", "pos_f"))
        sent = f"Posesión: {_el(home)} tiene <b>{_n(a, 0, True)}</b> en casa y {_el(away)} <b>{_n(b, 0, True)}</b> fuera"
        eh, ea = _esp(E, "pos", 0), _esp(E, "pos", 1)
        if eh is not None:
            sent += f" → media esperada <b>{_n(eh, 0, True)}</b> y <b>{_n(ea, 0, True)}</b>"
        cel = (f"<div class='af-cw' style='--c:{ch}'>{_celda(e(nombres.corto(home)) + ' tiene', a, ma, 100.0, f, False)}</div><span class='af-vs'>contra</span>"
               f"<div class='af-cw' style='--c:{ca}'>{_celda(e(nombres.corto(away)) + ' tiene', b, mb, 100.0, f, False)}</div>")
        if eh is not None:
            pl = (PS or {}).get("Posesión del local (%)")
            cel += (f"<span class='af-arr'>→</span><div class='af-ex'><small>Media esperada</small><b>{_n(eh, 0)}–{_n(ea, 0)}</b>"
                    f"<em>{'Lo más probable: ' + str(pl['moda']) + ' %' if pl else '&nbsp;'}</em></div>")
        lin = f"<div class='af-cr'><p class='af-sn'>{sent}</p><div class='af-vz'>{cel}</div></div>"
    else:
        lin = _fila_b(D, E, k, home, "h", away, "a", 0, ch, ca, PS) + _fila_b(D, E, k, away, "a", home, "h", 1, ch, ca, PS)
    extra = ""
    if k == "fal" and E and E.get("fouls") is not None:
        extra = (f"<p class='af-nt'>De las faltas solo tenemos la previsión del partido entero: <b>{_n(E['fouls'], 1)}</b>. "
                 "Por equipo no la hay, de ahí las casillas en blanco.</p>")
    elif k == "cen":
        extra = "<p class='af-nt'>De los centros no hay previsión del partido, de ahí las casillas en blanco.</p>"
    return f"<div class='af-bk'><h5>{e(f[1])}</h5>{lin}{extra}</div>"


def cruce_html(home: str, away: str, E: dict | None = None, D: Datos | None = None, panel: bool = True, ps: list | None = None) -> str:
    """Boceto B. `E`: las predicciones EXP del blend del partido ({'hc': 6.3, ..., 'fouls': 24.4, 'hposs': 48.2, 'home_goals': 2.3...})."""
    D = D or ACTUAL
    if _vacio(D) or not _ctx_valido(D, home, away):
        return ""
    E = E or {}
    PS = {x["nombre"]: x for x in (ps or []) if x.get("tipo") == "rango"}   # «Estadísticas previstas» del mismo partido
    ch, ca = colores(home, away)
    cuerpo = _grupos(D, lambda k: _bloque_b(D, E, k, home, away, ch, ca, PS),
                     ks_ok=lambda k: k == "pos" or D.liga.get(("h", f"{k}_c")) is not None)
    sub = (f"<p class='af-sub'>{e(nombres.corto(home))} en casa · {e(nombres.corto(away))} fuera · "
           "lo que saca uno contra lo que concede el otro</p>")
    leg = ("<p class='af-leg'><i class='af-mk-l'></i>La marca es la media de la liga en esa situación. Raya ámbar: los dos números "
           "están a más de un 10 % de la media y del mismo lado, así que el cruce es claro. La media esperada es el promedio de lo que prevemos; "
           "«lo más probable» es el resultado que más se repetiría, por eso puede ser algo menor.</p>")
    box = f"<div class='af-box af-b' style='--ch:{ch};--ca:{ca}'>{sub}{cuerpo}{leg}</div>"
    if not panel:
        return box
    # 20/12/2026, orden nuevo de la ficha, aprobado por el usuario: «El cruce» se queda con las frases de «Lo que más destaca» y un
    # enlace a «A favor y en contra» de Análisis, donde está la tabla completa (la misma, una sola vez)
    dest = destacados(D, home, away)
    lead = ("<div class='af-lead'><h4>Lo que más destaca</h4>" + "".join(f"<p>{x}</p>" for x in dest) + "</div>") if dest else ""
    go = "<button type='button' class='go-tab af-go' data-go='analisis' data-sec='.ax-af'>Ver a favor y en contra</button>"
    return f"<div class='panel'><h3>El cruce</h3>{lead}{go}</div>"


# ------------------------------------------------------------------------------------------------ C · Ficha de equipo
def _fila_c(D: Datos, t: str, ctx: str, k: str) -> str:
    f = FIG[k]

    def celda(lado):
        col = f"{k}_{lado}"
        v, r = D.v(t, ctx, col), D.r(t, ctx, col)
        if lado == "c" and k in SIN_CONTRA:
            return "<td class='n'>—</td><td><span class='af-pu'>—</span></td>"
        top = r is not None and (r <= 3 or r > D.nt.get((ctx, col), 0) - 3)
        return (f"<td class='n'>{_n(v, f[3], f[4])}</td>"
                f"<td><span class='af-pu{' top' if top else ''}'>{_pu(r) if r else '—'}</span></td>")
    return f"<tr><th scope='row'>{e(f[1])}</th>{celda('f')}{celda('c')}</tr>"


def tabla_equipo_html(team: str, D: Datos | None = None) -> str:
    """Boceto C: tabla de pizarra con a favor, en contra y puesto, en total, en casa y fuera."""
    D = D or ACTUAL
    if _vacio(D) or (team, "tot") not in D.media:
        return ""
    cuerpos, n = "", {}
    for ctx in ("tot", "h", "a"):
        if (team, ctx) not in D.media:
            continue
        n[ctx] = D.n[(team, ctx)]
        filas = ""
        for g in GRUPOS:
            ks = [f[0] for f in FIGS if f[2] == g and f[0] in D.figs]
            if ks:
                filas += f"<tr class='af-gr'><th colspan='5'>{g}</th></tr>" + "".join(_fila_c(D, team, ctx, k) for k in ks)
        cuerpos += f"<tbody data-c='{ctx}'{'' if ctx == 'tot' else ' hidden'}>{filas}</tbody>"
    nt = max(D.nt.values() or [20])
    btn = lambda c, t_, on: f"<button type='button' data-af='c:{c}' aria-pressed='{'true' if on else 'false'}'>{t_}</button>"
    sel = f"<div class='af-sel'>{btn('tot', 'Total', 1)}{btn('h', 'En casa', 0) if 'h' in n else ''}{btn('a', 'Fuera', 0) if 'a' in n else ''}</div>"
    pj = lambda x: f"{x} {'partido' if x == 1 else 'partidos'}"
    return (f"<div class='af-box af-c' data-n='{e(json.dumps({c: pj(v) for c, v in n.items()}))}'><p class='af-sub'>Por partido · esta temporada · "
            f"<span class='af-cn'>{pj(n['tot'])}</span></p>{sel}"
            "<div class='af-tw'><table class='af-pz'><thead><tr><th>Cifra</th><th>A favor</th><th>Puesto</th><th>En contra</th><th>Puesto</th></tr></thead>"
            f"{cuerpos}</table></div>"
            f"<p class='af-leg'>Medias por partido. Puesto entre los {nt} equipos de la liga: el 1.º es el que más. En ámbar, los tres primeros y los tres últimos. "
            "«A favor» es lo que hace el equipo; «en contra», lo que le hacen los rivales en sus partidos.</p></div>")


# ------------------------------------------------------------------------------------------------ estilos y script
CSS_AFAVOR = """
.af-box { --ch: #12263a; --ca: #2563b8; min-width: 0; }
.af-sub { text-align: left; margin: 0 0 12px; font: 600 11.5px var(--display, "Roboto Condensed", sans-serif); text-transform: uppercase; letter-spacing: .1em; color: #5a6673; }
.af-leg { margin: 14px 0 0; font-size: 12.5px; line-height: 1.5; color: #5a6673; text-align: justify; hyphens: auto; -webkit-hyphens: auto; }
.af-mk-l { display: inline-block; width: 2px; height: 12px; background: #12263a; margin-right: 8px; vertical-align: -1px; }
.af-nt { margin: 8px 14px 0; font-size: 13px; line-height: 1.5; color: #5a6673; text-align: justify; hyphens: auto; -webkit-hyphens: auto; }
.af-lead { margin: 0 0 16px; padding: 12px 16px 6px; background: #fff; border-left: 4px solid #f0b23e; box-shadow: 0 1px 2px rgba(18,38,58,.08), 0 10px 24px -20px rgba(18,38,58,.45); }
.af-lead h4 { margin: 0 0 8px; font: 700 12px var(--display, sans-serif); text-transform: uppercase; letter-spacing: .1em; color: #12263a; }
.af-lead p { margin: 0 0 9px; font-size: 14px; line-height: 1.55; color: #14202b; text-align: justify; hyphens: auto; -webkit-hyphens: auto; }
a.eq-lk.af-k b { font-weight: 700; color: #12263a; }
.af-sel { display: flex; flex-wrap: wrap; gap: 4px; margin: 0 0 14px; border-bottom: 1px solid #e3e9f0; padding-bottom: 4px; }
.af-sel button { flex: none; border: 0; border-radius: 0; background: transparent; color: #12263a; min-height: 44px; padding: 0 14px; cursor: pointer; text-align: left;
  font: 700 12.5px var(--display, sans-serif); text-transform: uppercase; letter-spacing: .05em; transition: background-color .15s; }
.af-sel button:hover { background: #eef2f6; }
.af-sel button[aria-pressed="true"]:hover { background: #12263a; }
.af-sel button[aria-pressed="true"] { background: #12263a; color: #fff; box-shadow: inset 0 -3px 0 #f0b23e; }
.af-sel button:focus-visible { outline: 2px solid #f0b23e; outline-offset: 2px; }
.af-gh { margin: 18px 0 0; padding: 0 0 6px; font: 400 15px/1 var(--titular, "Anton", sans-serif); text-transform: uppercase; letter-spacing: .05em; color: #12263a; border-bottom: 2px solid #12263a; }
details.af-dd { margin-top: 14px; } details.af-dd > summary { margin-top: 0; }
.af-gb { margin-top: 4px; }
.af-th { display: grid; grid-template-columns: minmax(0, 1fr) 118px minmax(0, 1fr); column-gap: 10px; align-items: center; padding: 10px 0; border-bottom: 1px solid #e3e9f0; }
.af-tt { display: flex; align-items: center; gap: 12px; min-width: 0; } .af-tt.h { justify-content: flex-end; }
.af-tt a.eq-lk { color: inherit; text-decoration: none; min-width: 0; }
.af-tt b { font: 400 26px/1 var(--titular, "Anton", sans-serif); text-transform: uppercase; letter-spacing: .03em; color: #12263a; overflow-wrap: anywhere; }
.af-ra { display: grid; grid-template-columns: minmax(0, 1fr) 118px minmax(0, 1fr); column-gap: 10px; align-items: start; padding: 14px 0; border-bottom: 1px solid #e3e9f0; }
.af-g .af-ra:last-child, .af-gb .af-ra:last-child { border-bottom: 0; }
.af-rn { align-self: center; text-align: center; font: 400 15.5px/1.2 var(--titular, "Anton", sans-serif); text-transform: uppercase; letter-spacing: .03em; color: #12263a; text-wrap: balance; }
.af-s { display: flex; flex-direction: column; gap: 10px; min-width: 0; }
.af-it { display: flex; align-items: flex-start; gap: 12px; min-width: 0; }
.af-it.mir { flex-direction: row-reverse; }
.af-nb { flex: none; width: 64px; display: flex; flex-direction: column; gap: 2px; text-align: left; }
.af-it.mir .af-nb { text-align: right; }
.af-nb small { font: 600 11px var(--display, sans-serif); text-transform: uppercase; letter-spacing: .07em; color: #5a6673; line-height: 1.1; }
.af-nb b { font: 400 22px/1.05 var(--titular, "Anton", sans-serif); color: #12263a; font-variant-numeric: tabular-nums; }
.af-bc { flex: 1; min-width: 0; padding-top: 9px; }
.af-bar { position: relative; display: block; height: 8px; background: #f3f6fa; min-width: 40px; }
.af-f { position: absolute; top: 0; bottom: 0; left: 0; display: block; background: var(--ch); }
.af-f.lt { opacity: .42; }
.af-it.mir .af-f { left: auto; right: 0; }
.af-s.a .af-f { background: var(--ca); }
.af-mk { position: absolute; top: -4px; bottom: -4px; left: var(--x); width: 2px; background: #12263a; transform: translateX(-1px); }
.af-it.mir .af-mk { left: auto; right: var(--x); transform: translateX(1px); }
.af-ft { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; margin-top: 6px; }
.af-md { white-space: nowrap; }
.af-it.mir .af-ft { justify-content: flex-end; }
.af-md { font: 600 11px var(--display, sans-serif); text-transform: uppercase; letter-spacing: .06em; color: #5a6673; }
.af-tg { display: inline-block; font: 700 10.5px var(--display, sans-serif); font-style: normal; text-transform: uppercase; letter-spacing: .03em; text-wrap: balance; color: #12263a; background: #f0b23e; padding: 3px 7px 2px; border-radius: 1px; }
.af-bk { margin: 18px 0 0; }
.af-bk h5 { margin: 0 0 8px; font: 400 15px/1 var(--titular, "Anton", sans-serif); text-transform: uppercase; letter-spacing: .05em; color: #12263a; padding-bottom: 6px; border-bottom: 1px solid #e3e9f0; }
.af-cr { padding: 12px 14px 14px; background: #fff; border-bottom: 1px solid #e3e9f0; border-left: 5px solid transparent; }
.af-cr.clara { border-left-color: #f0b23e; background: #fffdf8; }
.af-sn { margin: 0 0 10px; font-size: 14px; line-height: 1.5; color: #14202b; text-align: justify; hyphens: auto; -webkit-hyphens: auto; }
.af-sn b { font-weight: 700; color: #12263a; }
.af-vz { display: flex; align-items: center; gap: 14px; }
.af-cw { flex: 1; min-width: 0; display: flex; }
.af-cw .af-f { background: var(--c); }
.af-cl { flex: 1; background: #f3f6fa; padding: 9px 12px 10px; min-width: 0; display: grid; grid-template-columns: 1fr auto; column-gap: 10px; row-gap: 5px; align-items: end; }
.af-cl small { grid-column: 1; font: 600 10.5px var(--display, sans-serif); text-transform: uppercase; letter-spacing: .07em; color: #5a6673; }
.af-cl b { grid-column: 2; grid-row: 1 / 3; text-align: right; font: 400 26px/1 var(--titular, "Anton", sans-serif); color: #12263a; font-variant-numeric: tabular-nums; }
.af-cl .af-bar { grid-column: 1; background: #e3e9f0; min-width: 0; }
.af-cl .af-lg { grid-column: 1 / -1; font: 600 10.5px var(--display, sans-serif); font-style: normal; color: #5a6673; text-transform: uppercase; letter-spacing: .06em; }
.af-vs { font: 600 11px var(--display, sans-serif); text-transform: uppercase; letter-spacing: .1em; color: #5a6673; }
.af-arr { font: 400 24px var(--titular, "Anton", sans-serif); color: #f0b23e; }
.af-ex { flex: none; width: 150px; background: #fdf0d5; padding: 9px 12px 8px; text-align: center; box-shadow: inset 0 -3px 0 #f0b23e; }
.af-ex small { display: block; font: 700 10.5px var(--display, sans-serif); text-transform: uppercase; letter-spacing: .08em; color: #12263a; }
.af-ex b { font: 400 30px/1.1 var(--titular, "Anton", sans-serif); color: #12263a; }
.af-ex em { display: block; margin-top: 3px; font: 600 10.5px/1.25 var(--display, sans-serif); font-style: normal; letter-spacing: .03em; color: #5a6673; text-wrap: balance; }
.af-ex.vac { background: #f3f6fa; box-shadow: inset 0 -3px 0 #d7dee6; } .af-ex.vac b { color: #7b8794; }
.af-tw { overflow-x: auto; }
table.af-pz { width: 100%; border-collapse: collapse; font-size: 14px; }
.af-pz thead th { background: #12263a; color: #fff; font: 600 11.5px var(--display, sans-serif); text-transform: uppercase; letter-spacing: .09em; padding: 11px 14px; text-align: right; }
.af-pz thead th:first-child { text-align: left; }
.af-pz td, .af-pz tbody th { padding: 11px 14px; border-bottom: 1px solid #e3e9f0; background: #fff; text-align: right; }
.af-pz tbody th { text-align: left; font: 600 14px var(--body, sans-serif); color: #12263a; }
.af-pz tr.af-gr th { background: #f3f6fa; font: 700 11.5px var(--display, sans-serif); text-transform: uppercase; letter-spacing: .12em; color: #12263a; padding: 9px 14px 7px; box-shadow: inset 4px 0 0 #f0b23e; }
.af-pz td.n { font: 400 22px/1 var(--titular, "Anton", sans-serif); color: #12263a; width: 22%; font-variant-numeric: tabular-nums; }
.af-pz td:nth-child(3), .af-pz td:nth-child(5) { width: 14%; }
.af-pu { display: inline-block; min-width: 44px; text-align: center; font: 600 12px var(--display, sans-serif); letter-spacing: .06em; color: #5a6673; padding: 3px 7px 2px; }
.af-pu.top { background: #f0b23e; color: #12263a; font-weight: 700; }
.af-pz tbody tr:last-child th, .af-pz tbody tr:last-child td { border-bottom: 2px solid #12263a; }
@media (prefers-reduced-motion: no-preference) {
  .af-f { transform-origin: left center; animation: af-barra .7s cubic-bezier(.2,.7,.2,1) backwards .12s; }
  .af-it.mir .af-f { transform-origin: right center; }
  @keyframes af-barra { from { transform: scaleX(0); } }
}
@media (max-width: 700px) {
  .af-th { grid-template-columns: 1fr 1fr; } .af-th .af-tm { display: none; }
  .af-tt b { font-size: 20px; } .af-tt { gap: 8px; } .af-tt.h { justify-content: flex-end; flex-direction: row-reverse; } .af-tt.a { justify-content: flex-end; }
  .af-sel button { padding: 8px 12px; font-size: 11.5px; flex: 1 1 100%; } .af-c .af-sel button { flex: 1 1 0; text-align: center; padding: 8px 6px; }
  .af-ra { grid-template-columns: 1fr 1fr; gap: 6px 14px; }
  .af-rn { grid-column: 1 / -1; grid-row: 1; text-align: left; padding: 0 0 2px; font-size: 15px; display: flex; align-items: center; gap: 8px; }
  .af-rn::after { content: ""; flex: 1; height: 1px; background: #e3e9f0; }
  .af-s.h { grid-column: 1; grid-row: 2; } .af-s.a { grid-column: 2; grid-row: 2; }
  .af-it, .af-it.mir { flex-direction: column; align-items: stretch; gap: 4px; }
  .af-nb, .af-it.mir .af-nb { width: auto; flex-direction: row; justify-content: space-between; align-items: baseline; text-align: left; }
  .af-bc { padding-top: 0; }
  .af-it.mir .af-f { left: 0; right: auto; transform-origin: left center; }
  .af-it.mir .af-mk { left: var(--x); right: auto; transform: translateX(-1px); }
  .af-it.mir .af-ft { justify-content: flex-start; }
  .af-vz { flex-wrap: wrap; gap: 8px; } .af-cw { flex: 1 1 40%; } .af-vs, .af-arr { display: none; }
  .af-ex { flex: 1 1 100%; width: auto; display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; padding: 8px 14px 6px; } .af-ex b { font-size: 28px; }
  .af-ex em { flex: 1 1 100%; text-align: left; margin-top: 2px; }
  .af-cr { padding: 12px 10px 14px; }
  table.af-pz { table-layout: fixed; }
  .af-pz thead th, .af-pz td, .af-pz tbody th { padding: 9px 4px; } .af-pz thead th { font-size: 9.5px; letter-spacing: .03em; }
  .af-pz thead th:first-child, .af-pz tbody th { width: 35%; padding-left: 8px; } .af-pz td.n { width: 17.5%; font-size: 16px; } .af-pz td:nth-child(3), .af-pz td:nth-child(5) { width: 15%; }
  .af-pu { min-width: 0; width: 100%; font-size: 10.5px; letter-spacing: .02em; padding: 3px 0 2px; } .af-pz tbody th { font-size: 11px; line-height: 1.15; white-space: normal; overflow-wrap: break-word; letter-spacing: 0; }
  .af-pz tr.af-gr th { padding: 8px 8px 6px; width: auto; }
  .af-lead { padding: 10px 12px 4px; } .af-lead p { font-size: 13.5px; }
}
"""

JS_AFAVOR = """(function () {
  if (window.__afavor) return; window.__afavor = 1;
  document.addEventListener('click', function (ev) {
    var b = ev.target.closest && ev.target.closest('button[data-af]'); if (!b) return;
    var box = b.closest('.af-box'); if (!box) return;
    var p = b.getAttribute('data-af').split(':'), tipo = p[0], v = p[1];
    box.querySelectorAll('.af-sel button').forEach(function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
    if (tipo === 'v') box.querySelectorAll('.af-v').forEach(function (x) { x.hidden = x.getAttribute('data-v') !== v; });
    else box.querySelectorAll('table.af-pz > tbody').forEach(function (x) { x.hidden = x.getAttribute('data-c') !== v; });
    var n = {}; try { n = JSON.parse(box.getAttribute('data-n') || '{}'); } catch (e) {}
    var c = box.querySelector('.af-cn'); if (c && n[v]) c.textContent = n[v];
  });
})();"""


def recursos() -> str:
    """Estilos y script para pegar en la página (van con la primera ficha de equipo; el script se guarda de duplicarse)."""
    return f"<style id='afavor-css'>{CSS_AFAVOR}</style><script>{JS_AFAVOR}</script>"
