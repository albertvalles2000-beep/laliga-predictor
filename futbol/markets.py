"""Catálogo completo de mercados de un partido.

Cada selección se define con UNA regla (predicado) sobre el resultado del partido. Esa misma
regla sirve para:
  1. calcular la probabilidad, sumando la distribución conjunta de resultados posibles, y
  2. liquidar la apuesta cuando llega el resultado real (recap).
Así la predicción y la evaluación son siempre coherentes.

Distribuciones:
  - Goles: Poisson por equipo y por mitad (1ª y 2ª parte), ajustadas para reproducir las
    probabilidades finales de 1X2 y más/menos 2,5 de la mezcla de modelos.
  - Córners, tarjetas, tiros y tiros a puerta por equipo; faltas y rojas totales:
    binomial negativa con media del modelo ML y sobredispersión estimada.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np
from scipy.optimize import minimize
from scipy.stats import nbinom, poisson

from . import config

HALF_MAX = 8          # goles máximos por equipo y mitad en la rejilla
PAIR_MAX = {"corners": 24, "cards": 12, "sot": 22, "shots": 45, "offsides": 15, "saves": 16}
POSS_MAX = 100        # posesión del local en % (entero)
FG_BUCKETS = (15, 30, 45, 60, 90)   # tramos del primer gol: 1-15, 16-30, 31-45+, 46-60, 61-90+
TOTAL_MAX = {"fouls": 70, "reds": 6}


def fmt(x: float, signed: bool = False) -> str:
    return (f"{x:+.1f}" if signed else f"{x:.1f}").replace(".", ",")


@dataclass
class Market:
    key: str
    name: str
    group: str
    grid: str
    outcomes: list[tuple[str, str, Callable]]
    void: Callable | None = None
    tier: str = "prop"            # 'main' (margen típico ~5%) o 'prop' (~8%)
    masks: dict = field(default_factory=dict, repr=False)

    @property
    def binary(self) -> bool:
        return len(self.outcomes) == 2 and self.void is None


# ----------------------------------------------------------------------------
# Definición del catálogo
# ----------------------------------------------------------------------------
def _yn(pred):
    return [("sí", "Sí", pred), ("no", "No", lambda g, p=pred: ~p(g))]


def _ou(val, line):
    return [("más", f"Más de {fmt(line)}", lambda g: val(g) > line),
            ("menos", f"Menos de {fmt(line)}", lambda g: val(g) < line)]


def _three(a, b, labels=("Local", "Igual", "Visitante")):
    return [("1", labels[0], lambda g: a(g) > b(g)), ("X", labels[1], lambda g: a(g) == b(g)),
            ("2", labels[2], lambda g: a(g) < b(g))]


def build_catalog() -> list[Market]:
    M: list[Market] = []
    add = lambda *a, **k: M.append(Market(*a, **k))
    H, A = (lambda g: g["h"]), (lambda g: g["a"])
    T = lambda g: g["h"] + g["a"]
    H1, A1 = (lambda g: g["h1"]), (lambda g: g["a1"])
    H2, A2 = (lambda g: g["h"] - g["h1"]), (lambda g: g["a"] - g["a1"])

    # --- Resultado
    add("1X2", "Resultado final", "Resultado", "goals", _three(H, A, ("Gana local", "Empate", "Gana visitante")), tier="main")
    add("DOBLE", "Doble oportunidad", "Resultado", "goals", [
        ("1X", "Local o empate", lambda g: g["h"] >= g["a"]), ("X2", "Empate o visitante", lambda g: g["h"] <= g["a"]),
        ("12", "Local o visitante", lambda g: g["h"] != g["a"])], tier="main")
    add("DNB", "Empate no válido", "Resultado", "goals", [
        ("1", "Local", lambda g: g["h"] > g["a"]), ("2", "Visitante", lambda g: g["h"] < g["a"])],
        void=lambda g: g["h"] == g["a"], tier="main")
    add("HT_1X2", "Resultado al descanso", "Mitades", "goals", _three(H1, A1, ("Local", "Empate", "Visitante")))
    add("H2_1X2", "Resultado de la 2ª parte", "Mitades", "goals", _three(H2, A2, ("Local", "Empate", "Visitante")))
    htft = []
    for c1, l1, f1 in _three(H1, A1, ("1", "X", "2")):
        for c2, l2, f2 in _three(H, A, ("1", "X", "2")):
            htft.append((f"{c1}/{c2}", f"{l1}/{l2}", lambda g, f1=f1, f2=f2: f1(g) & f2(g)))
    add("HT_FT", "Descanso / Final", "Mitades", "goals", htft)
    add("MARGEN", "Margen de victoria", "Resultado", "goals", [
        ("L1", "Local por 1", lambda g: g["h"] - g["a"] == 1), ("L2", "Local por 2", lambda g: g["h"] - g["a"] == 2),
        ("L3+", "Local por 3 o más", lambda g: g["h"] - g["a"] >= 3), ("X", "Empate", lambda g: g["h"] == g["a"]),
        ("V1", "Visitante por 1", lambda g: g["a"] - g["h"] == 1), ("V2", "Visitante por 2", lambda g: g["a"] - g["h"] == 2),
        ("V3+", "Visitante por 3 o más", lambda g: g["a"] - g["h"] >= 3)])
    for line in (-2.5, -1.5, 1.5, 2.5):
        add(f"HCP_L{line:+.1f}", f"Hándicap local {fmt(line, True)}", "Hándicap", "goals",
            _yn(lambda g, l=line: g["h"] - g["a"] + l > 0), tier="main")
        add(f"HCP_V{line:+.1f}", f"Hándicap visitante {fmt(line, True)}", "Hándicap", "goals",
            _yn(lambda g, l=line: g["a"] - g["h"] + l > 0), tier="main")
    add("GANA_AMBAS_L", "Local gana ambas partes", "Mitades", "goals", _yn(lambda g: (H1(g) > A1(g)) & (H2(g) > A2(g))))
    add("GANA_AMBAS_V", "Visitante gana ambas partes", "Mitades", "goals", _yn(lambda g: (A1(g) > H1(g)) & (A2(g) > H2(g))))

    # --- Goles
    for line in (0.5, 1.5, 2.5, 3.5, 4.5, 5.5):
        add(f"TOT{line}", f"Total goles {fmt(line)}", "Goles", "goals", _ou(T, line), tier="main")
    for line in (0.5, 1.5, 2.5, 3.5):
        add(f"L_TOT{line}", f"Goles del local {fmt(line)}", "Goles por equipo", "goals", _ou(H, line))
        add(f"V_TOT{line}", f"Goles del visitante {fmt(line)}", "Goles por equipo", "goals", _ou(A, line))
    add("BTTS", "Ambos marcan", "Goles", "goals", _yn(lambda g: (g["h"] > 0) & (g["a"] > 0)), tier="main")
    add("EXACTOS", "Goles exactos", "Goles", "goals",
        [(str(k), f"{k} goles", lambda g, k=k: T(g) == k) for k in range(6)] + [("6+", "6 o más", lambda g: T(g) >= 6)])
    add("PAR", "Total de goles par/impar", "Goles", "goals", [
        ("par", "Par", lambda g: T(g) % 2 == 0), ("impar", "Impar", lambda g: T(g) % 2 == 1)])
    add("CS_L", "Local deja la portería a cero", "Goles por equipo", "goals", _yn(lambda g: g["a"] == 0))
    add("CS_V", "Visitante deja la portería a cero", "Goles por equipo", "goals", _yn(lambda g: g["h"] == 0))
    add("WTN_L", "Local gana sin encajar", "Goles por equipo", "goals", _yn(lambda g: (g["h"] > 0) & (g["a"] == 0)))
    add("WTN_V", "Visitante gana sin encajar", "Goles por equipo", "goals", _yn(lambda g: (g["a"] > 0) & (g["h"] == 0)))
    add("L_AMBAS", "Local marca en ambas partes", "Mitades", "goals", _yn(lambda g: (H1(g) > 0) & (H2(g) > 0)))
    add("V_AMBAS", "Visitante marca en ambas partes", "Mitades", "goals", _yn(lambda g: (A1(g) > 0) & (A2(g) > 0)))
    for line in (0.5, 1.5, 2.5):
        add(f"H1_TOT{line}", f"Goles 1ª parte {fmt(line)}", "Mitades", "goals", _ou(lambda g: H1(g) + A1(g), line))
        add(f"H2_TOT{line}", f"Goles 2ª parte {fmt(line)}", "Mitades", "goals", _ou(lambda g: H2(g) + A2(g), line))
    add("BTTS_H1", "Ambos marcan en la 1ª parte", "Mitades", "goals", _yn(lambda g: (H1(g) > 0) & (A1(g) > 0)))
    add("BTTS_H2", "Ambos marcan en la 2ª parte", "Mitades", "goals", _yn(lambda g: (H2(g) > 0) & (A2(g) > 0)))
    add("MITAD", "Mitad con más goles", "Mitades", "goals", [
        ("1ª", "1ª parte", lambda g: H1(g) + A1(g) > H2(g) + A2(g)),
        ("igual", "Igual", lambda g: H1(g) + A1(g) == H2(g) + A2(g)),
        ("2ª", "2ª parte", lambda g: H1(g) + A1(g) < H2(g) + A2(g))])
    add("MARCADOR", "Resultado exacto", "Marcador", "goals",
        [(f"{i}-{j}", f"{i}-{j}", lambda g, i=i, j=j: (g["h"] == i) & (g["a"] == j)) for i in range(5) for j in range(5)]
        + [("otro", "Otro", lambda g: (g["h"] > 4) | (g["a"] > 4))])

    # --- Combinadas del mismo partido (crear apuesta)
    combos = {
        "1_Y_BTTS": ("Gana local y ambos marcan", lambda g: (g["h"] > g["a"]) & (g["a"] > 0)),
        "2_Y_BTTS": ("Gana visitante y ambos marcan", lambda g: (g["a"] > g["h"]) & (g["h"] > 0)),
        "1_Y_MAS15": ("Gana local y más de 1,5", lambda g: (g["h"] > g["a"]) & (T(g) > 1.5)),
        "2_Y_MAS15": ("Gana visitante y más de 1,5", lambda g: (g["a"] > g["h"]) & (T(g) > 1.5)),
        "1_Y_MAS25": ("Gana local y más de 2,5", lambda g: (g["h"] > g["a"]) & (T(g) > 2.5)),
        "2_Y_MAS25": ("Gana visitante y más de 2,5", lambda g: (g["a"] > g["h"]) & (T(g) > 2.5)),
        "1_Y_MENOS35": ("Gana local y menos de 3,5", lambda g: (g["h"] > g["a"]) & (T(g) < 3.5)),
        "2_Y_MENOS35": ("Gana visitante y menos de 3,5", lambda g: (g["a"] > g["h"]) & (T(g) < 3.5)),
        "1X_Y_MAS15": ("Local o empate y más de 1,5", lambda g: (g["h"] >= g["a"]) & (T(g) > 1.5)),
        "X2_Y_MAS15": ("Visitante o empate y más de 1,5", lambda g: (g["a"] >= g["h"]) & (T(g) > 1.5)),
        "1X_Y_MENOS35": ("Local o empate y menos de 3,5", lambda g: (g["h"] >= g["a"]) & (T(g) < 3.5)),
        "X2_Y_MENOS35": ("Visitante o empate y menos de 3,5", lambda g: (g["a"] >= g["h"]) & (T(g) < 3.5)),
        "BTTS_Y_MAS25": ("Ambos marcan y más de 2,5", lambda g: (g["h"] > 0) & (g["a"] > 0) & (T(g) > 2.5)),
        "NOBTTS_Y_MENOS25": ("No marcan ambos y menos de 2,5", lambda g: ~((g["h"] > 0) & (g["a"] > 0)) & (T(g) < 2.5)),
    }
    for k, (name, pred) in combos.items():
        add(k, name, "Crear apuesta", "goals", _yn(pred))

    # --- Estadísticas por equipo
    def team_block(grid, short, label, group, tot_lines, h_lines, a_lines):
        for line in tot_lines:
            add(f"{short}_TOT{line}", f"{label} totales {fmt(line)}", group, grid, _ou(T, line))
        for line in h_lines:
            add(f"{short}_L{line}", f"{label} del local {fmt(line)}", group, grid, _ou(H, line))
        for line in a_lines:
            add(f"{short}_V{line}", f"{label} del visitante {fmt(line)}", group, grid, _ou(A, line))
        add(f"{short}_1X2", f"Más {label.lower()}", group, grid, _three(H, A))

    team_block("corners", "C", "Córners", "Córners", (7.5, 8.5, 9.5, 10.5, 11.5, 12.5),
               (3.5, 4.5, 5.5, 6.5, 7.5), (2.5, 3.5, 4.5, 5.5))
    team_block("cards", "T", "Tarjetas", "Tarjetas", (2.5, 3.5, 4.5, 5.5, 6.5), (0.5, 1.5, 2.5, 3.5), (0.5, 1.5, 2.5, 3.5))
    team_block("sot", "TP", "Tiros a puerta", "Tiros", (6.5, 7.5, 8.5, 9.5, 10.5, 11.5), (2.5, 3.5, 4.5, 5.5, 6.5),
               (1.5, 2.5, 3.5, 4.5, 5.5))
    team_block("shots", "TI", "Tiros", "Tiros", (19.5, 21.5, 23.5, 25.5, 27.5), (9.5, 11.5, 13.5, 15.5),
               (7.5, 9.5, 11.5, 13.5))
    for line in (20.5, 22.5, 24.5, 26.5, 28.5):
        add(f"F_TOT{line}", f"Faltas totales {fmt(line)}", "Faltas", "fouls", _ou(lambda g: g["t"], line))
    add("ROJA", "Habrá tarjeta roja", "Tarjetas", "reds", _yn(lambda g: g["t"] > 0))
    # --- ESPN: fueras de juego, paradas y posesión
    team_block("offsides", "FJ", "Fueras de juego", "Fueras de juego", (2.5, 3.5, 4.5, 5.5), (0.5, 1.5, 2.5, 3.5),
               (0.5, 1.5, 2.5, 3.5))
    team_block("saves", "PA", "Paradas", "Porteros", (3.5, 4.5, 5.5, 6.5, 7.5), (1.5, 2.5, 3.5, 4.5), (1.5, 2.5, 3.5, 4.5))
    for line in (40.5, 45.5, 50.5, 55.5, 60.5):
        add(f"POS_L{line}", f"Posesión del local {fmt(line)} %", "Posesión", "poss", _ou(lambda g: g["t"], line))
    # --- Primer gol: quién y cuándo
    W, TT = (lambda g: g["w"]), (lambda g: g["t"])
    add("PG", "Primer gol", "Primer gol", "first", [("1", "Local", lambda g: W(g) == 1), ("2", "Visitante", lambda g: W(g) == 2),
                                                     ("0", "Sin goles", lambda g: W(g) == 0)])
    add("PG15", "Gol antes del minuto 16", "Primer gol", "first", _yn(lambda g: (W(g) > 0) & (TT(g) == 0)))
    add("PG30", "Gol antes del minuto 31", "Primer gol", "first", _yn(lambda g: (W(g) > 0) & (TT(g) <= 1)))
    add("PG2T", "El primer gol llega en la 2ª parte", "Primer gol", "first", _yn(lambda g: (W(g) > 0) & (TT(g) >= 3)))
    add("PG_L30", "El local marca el primer gol antes del 31'", "Primer gol", "first", _yn(lambda g: (W(g) == 1) & (TT(g) <= 1)))
    add("PG_V30", "El visitante marca el primer gol antes del 31'", "Primer gol", "first", _yn(lambda g: (W(g) == 2) & (TT(g) <= 1)))
    return M


GROUP_ORDER = ["Resultado", "Hándicap", "Goles", "Goles por equipo", "Mitades", "Primer gol", "Marcador", "Crear apuesta",
               "Córners", "Tarjetas", "Tiros", "Faltas", "Fueras de juego", "Porteros", "Posesión"]
CATALOG = sorted(build_catalog(), key=lambda m: GROUP_ORDER.index(m.group))   # orden estable por grupo
BY_KEY = {m.key: m for m in CATALOG}


# ----------------------------------------------------------------------------
# Rejillas de resultados posibles (los índices son fijos -> máscaras precalculadas)
# ----------------------------------------------------------------------------
def _grid_arrays(grid: str) -> dict:
    if grid == "goals":
        h1, a1, h2, a2 = np.indices((HALF_MAX + 1,) * 4)
        return {"h": h1 + h2, "a": a1 + a2, "h1": h1, "a1": a1}
    if grid in PAIR_MAX:
        h, a = np.indices((PAIR_MAX[grid] + 1,) * 2)
        return {"h": h, "a": a}
    if grid == "poss":
        return {"t": np.arange(POSS_MAX + 1)}
    if grid == "first":
        w, t = np.indices((3, len(FG_BUCKETS)))
        return {"w": w, "t": t}
    return {"t": np.arange(TOTAL_MAX[grid] + 1)}


_ARR = {g: _grid_arrays(g) for g in ("goals", *PAIR_MAX, *TOTAL_MAX, "poss", "first")}
for _m in CATALOG:
    _g = _ARR[_m.grid]
    _m.masks = {code: np.asarray(pred(_g), bool) for code, _, pred in _m.outcomes}
    if _m.void:
        _m.masks["__void__"] = np.asarray(_m.void(_g), bool)


# Identificador del EVENTO que cubre cada selección: dos selecciones con la misma máscara
# son la misma apuesta (p. ej. "Hándicap visitante +1,5: Sí" == "Hándicap local -1,5: No").
EVENT_ID = {}
for _m in CATALOG:
    for _code, _, _ in _m.outcomes:
        EVENT_ID[(_m.key, _code)] = f"{_m.grid}:{hash(_m.masks[_code].tobytes())}"

# Selecciones "No" que sí ofrecen las casas habitualmente
BETTABLE_NO = {"BTTS", "ROJA", "BTTS_H1", "BTTS_H2", "CS_L", "CS_V"}


# Mercados que NO ofrece bet365 en LaLiga: se calculan para el análisis, pero nunca se recomiendan
# (mercados seguros, combinadas). Si el usuario detecta otro que no existe, se añade aquí.
NOT_IN_BET365_GROUPS = {"Faltas", "Fueras de juego", "Posesión", "Porteros"}
NOT_IN_BET365_KEYS = {"PG15", "PG30", "PG2T", "PG_L30", "PG_V30"}


def in_bet365(market: str) -> bool:
    m = BY_KEY.get(market)
    return m is not None and m.group not in NOT_IN_BET365_GROUPS and market not in NOT_IN_BET365_KEYS


def bettable(market: str, outcome: str) -> bool:
    return (outcome != "no" or market in BETTABLE_NO) and in_bet365(market)


def _nb_pmf(mu: float, alpha: float, kmax: int) -> np.ndarray:
    k = np.arange(kmax + 1)
    if alpha < 1e-4:
        p = poisson.pmf(k, mu)
    else:
        n = 1 / alpha
        p = nbinom.pmf(k, n, n / (n + mu))
    return p / p.sum()


def _normal_pmf(mu: float, sd: float, kmax: int) -> np.ndarray:
    from scipy.stats import norm
    k = np.arange(kmax + 1)
    sd = max(float(sd if sd == sd else 8.0), 1.0)
    p = norm.cdf(k + 0.5, mu, sd) - norm.cdf(k - 0.5, mu, sd)
    return p / p.sum()


def first_goal_grid(lh: float, la: float, fh: float, fa: float, th: float = 0.0) -> np.ndarray:
    """P(quién marca primero, en qué tramo): procesos de Poisson por equipo con intensidad distinta en cada
    mitad (la misma hipótesis que la rejilla de goles por mitades). Fila 0 = sin goles."""
    P = np.zeros((3, len(FG_BUCKETS)))
    S, t0 = 1.0, 0
    for b, t1 in enumerate(FG_BUCKETS):
        first_half = t1 <= 45
        rh = lh * (fh if first_half else 1 - fh) / 45
        ra = la * (fa if first_half else 1 - fa) / 45
        tot, d = rh + ra, t1 - t0
        pb = S * (1 - np.exp(-tot * d))
        if tot > 0:
            P[1, b], P[2, b] = pb * rh / tot, pb * ra / tot
        S *= np.exp(-tot * d)
        t0 = t1
    P[0, 0] = S
    if th:   # con más empates, más 0-0: el «sin goles» sale de la misma rejilla y el resto se reparte en proporción
        p00 = float(rejilla(lh, la, th)[0, 0])
        if S < 1:
            P[1:] *= (1 - p00) / (1 - S)
        P[0, 0] = p00
    return P


def goals_grid(lh: float, la: float, fh: float, fa: float, th: float = 0.0) -> np.ndarray:
    """Rejilla de marcadores por mitades. `th`: los marcadores finales de empate × (1 + th) (ver fit_rejilla)."""
    k = np.arange(HALF_MAX + 1)
    ph1, pa1 = poisson.pmf(k, lh * fh), poisson.pmf(k, la * fa)
    ph2, pa2 = poisson.pmf(k, lh * (1 - fh)), poisson.pmf(k, la * (1 - fa))
    P = np.einsum("i,j,k,l->ijkl", ph1, pa1, ph2, pa2)
    if th:
        h1, a1, h2, a2 = np.indices(P.shape)
        P = P * (1 + th * (h1 + h2 == a1 + a2))
    return P / P.sum()


# Empate en la rejilla (motor14, 10/12/2026; adoptado solo en Primera, aprobado por el usuario). Con dos λ de Poisson
# independientes y tres objetivos (local, visitante y más de 2,5) la rejilla no reproduce el 1X2 que se le pide (las
# cuotas, porque el peso del modelo frente al mercado sale 0,00-0,10 en todo el backtest): se come 1,5 puntos de empate
# (24,5 % frente al 26,0 % de Bet365, todas las temporadas). Un tercer parámetro por partido, th (marcadores de empate
# × (1 + th), th medio 0,10), resuelto para dar exactamente los tres objetivos; nada ajustado con resultados.
# Prueba (backtest, sin tocar el total de goles): log-loss del 1X2 −0,0008 (2022-24) y −0,0012 (2024-26), −0,0052 en
# 2026-27; marcador exacto −0,0004 y −0,0008; ambos marcan calibrado −0,0010 y −0,0006. En Segunda no pasa (ambos
# marcan calibrado +0,0016 y +0,0034): allí la rejilla sigue como estaba.
EMPATE_REJILLA = not config.SEGUNDA
_KR = np.arange(13)
_HR, _AR = np.indices((13, 13))


def rejilla(lh: float, la: float, th: float = 0.0) -> np.ndarray:
    """Marcador final (13 × 13): Poisson independientes con los empates × (1 + th)."""
    P = np.outer(poisson.pmf(_KR, lh), poisson.pmf(_KR, la))
    if th:
        P = P * (1 + th * (_HR == _AR))
    return P / P.sum()


def fit_rejilla(p_home: float, p_away: float, p_over25: float, lam0: tuple[float, float]) -> tuple[float, float, float]:
    """λ local, λ visitante y th de empate que reproducen 1X2 y +2,5 (th = 0 en Segunda: ver EMPATE_REJILLA)."""
    lh, la = fit_lambdas(p_home, p_away, p_over25, lam0)
    if not EMPATE_REJILLA or not all(v == v for v in (p_home, p_away, p_over25)):
        return lh, la, 0.0
    win, loss, over = _HR > _AR, _HR < _AR, _HR + _AR > 2.5

    def loss_fn(x):
        P = rejilla(np.exp(x[0]), np.exp(x[1]), 0.9 * np.tanh(x[2]))
        return (P[win].sum() - p_home) ** 2 + (P[loss].sum() - p_away) ** 2 + (P[over].sum() - p_over25) ** 2

    res = minimize(loss_fn, [np.log(lh), np.log(la), 0.1], method="Nelder-Mead",
                   options={"xatol": 1e-6, "fatol": 1e-12, "maxiter": 3000})
    return float(np.exp(res.x[0])), float(np.exp(res.x[1])), float(0.9 * np.tanh(res.x[2]))


def params_de_probs(p_h0: float, p_a0: float, p_x: float | None = None) -> tuple[float, float, float]:
    """λ local, λ visitante y th a partir de lo que guarda el catálogo: P(el local no marca), P(el visitante no marca)
    y P(empate) en crudo. Sin th (Segunda, o sin empate guardado), λ = −ln P(no marca)."""
    lh0, la0 = -np.log(max(p_h0, 1e-9)), -np.log(max(p_a0, 1e-9))
    if not EMPATE_REJILLA or p_x is None or p_x != p_x:
        return float(lh0), float(la0), 0.0
    diag = _HR == _AR

    def loss_fn(x):
        P = rejilla(np.exp(x[0]), np.exp(x[1]), 0.9 * np.tanh(x[2]))
        return (P[0].sum() - p_h0) ** 2 + (P[:, 0].sum() - p_a0) ** 2 + (P[diag].sum() - p_x) ** 2

    res = minimize(loss_fn, [np.log(max(lh0, 1e-3)), np.log(max(la0, 1e-3)), 0.1], method="Nelder-Mead",
                   options={"xatol": 1e-6, "fatol": 1e-12, "maxiter": 3000})
    return float(np.exp(res.x[0])), float(np.exp(res.x[1])), float(0.9 * np.tanh(res.x[2]))


def fit_lambdas(p_home: float, p_away: float, p_over25: float, lam0: tuple[float, float]) -> tuple[float, float]:
    """λ local/visitante cuyas probabilidades (Poisson) reproducen 1X2 y +2,5 de la mezcla."""
    k = np.arange(13)
    hg, ag = np.indices((13, 13))
    win, loss, over = hg > ag, hg < ag, hg + ag > 2.5

    def loss_fn(x):
        lh, la = np.exp(x)
        P = np.outer(poisson.pmf(k, lh), poisson.pmf(k, la))
        return ((P[win].sum() - p_home) ** 2 + (P[loss].sum() - p_away) ** 2 + (P[over].sum() - p_over25) ** 2
                + 0.002 * np.sum((x - np.log(lam0)) ** 2))

    res = minimize(loss_fn, np.log(lam0), method="Nelder-Mead", options={"xatol": 1e-4, "fatol": 1e-8})
    return tuple(np.exp(res.x))


def match_catalog(lh: float, la: float, fh: float, fa: float, stats: dict, th: float = 0.0) -> list[tuple[str, str, float]]:
    """Probabilidad de cada selección del catálogo. `stats`: {nombre: (media, alpha)}; `th`: empates (fit_rejilla)."""
    grids = {"goals": goals_grid(lh, la, fh, fa, th)}
    pairs = {"corners": ("hc", "ac"), "cards": ("hcards", "acards"), "sot": ("hst", "ast"), "shots": ("hs", "as"),
             "offsides": ("hoff", "aoff"), "saves": ("hsav", "asav")}
    if "hposs" in stats:
        grids["poss"] = _normal_pmf(*stats["hposs"], POSS_MAX)
    if lh == lh and la == la:
        grids["first"] = first_goal_grid(lh, la, fh, fa, th)
    for g, (kh, ka) in pairs.items():
        if kh in stats and ka in stats:
            grids[g] = np.outer(_nb_pmf(*stats[kh], PAIR_MAX[g]), _nb_pmf(*stats[ka], PAIR_MAX[g]))
    for g in TOTAL_MAX:
        if g in stats:
            grids[g] = _nb_pmf(*stats[g], TOTAL_MAX[g])
    out = []
    for m in CATALOG:
        P = grids.get(m.grid)
        if P is None:
            continue
        pv = float(P[m.masks["__void__"]].sum()) if m.void else 0.0
        for code, _, _ in m.outcomes:
            out.append((m.key, code, float(P[m.masks[code]].sum()) / max(1 - pv, 1e-12)))
    return out


# ----------------------------------------------------------------------------
# Liquidación con el resultado real
# ----------------------------------------------------------------------------
def actual_values(r) -> dict:
    """Valores reales de un partido (fila de `matches`) para cada rejilla. NaN si no hay dato."""
    def v(x):
        return np.nan if x is None or (isinstance(x, float) and np.isnan(x)) else float(x)
    hy, ay, hr, ar = v(r.hy), v(r.ay), v(r.hr), v(r.ar)
    return {
        "goals": {"h": v(r.fthg), "a": v(r.ftag), "h1": v(r.hthg), "a1": v(r.htag)},
        "corners": {"h": v(r.hc), "a": v(r.ac)},
        "cards": {"h": hy + (0 if np.isnan(hr) else hr), "a": ay + (0 if np.isnan(ar) else ar)},
        "sot": {"h": v(r.hst), "a": v(r.ast)},
        "shots": {"h": v(r.hs), "a": v(r.as_)},
        "fouls": {"t": v(r.hf) + v(r.af)},
        "reds": {"t": hr + ar},
        "offsides": {"h": v(getattr(r, "hoff", np.nan)), "a": v(getattr(r, "aoff", np.nan))},
        "saves": {"h": v(getattr(r, "hsav", np.nan)), "a": v(getattr(r, "asav", np.nan))},
        "poss": {"t": float(np.round(v(getattr(r, "hposs", np.nan))))},
        "first": {"w": v(getattr(r, "fg_w", np.nan)), "t": v(getattr(r, "fg_t", np.nan))},
    }


def settle(market_key: str, outcome: str, actual: dict) -> str | None:
    """'win' | 'lose' | 'void' | None (sin datos para liquidar)."""
    m = BY_KEY.get(market_key)
    if m is None:
        return None
    g = actual[m.grid]
    needed = {"t"} if m.grid in TOTAL_MAX or m.grid == "poss" else {"w", "t"} if m.grid == "first" else {"h", "a"}
    if m.grid == "goals" and m.group == "Mitades":
        needed = {"h", "a", "h1", "a1"}
    if any(np.isnan(g[k]) for k in needed):
        return None
    arr = {k: np.asarray(int(x)) if not np.isnan(x) else np.asarray(0) for k, x in g.items()}
    if m.void and bool(m.void(arr)):
        return "void"
    pred = dict((c, p) for c, _, p in m.outcomes)[outcome]
    return "win" if bool(pred(arr)) else "lose"


def label(market_key: str, outcome: str) -> str:
    m = BY_KEY[market_key]
    o = dict((c, l) for c, l, _ in m.outcomes)[outcome]
    return f"{m.name}: {o}"


# ----------------------------------------------------------------------------
# Pronósticos «de verdad»: una escalera de líneas (tiros 6,5 / 7,5 / 8,5…) es UNA predicción (un rango)
# ----------------------------------------------------------------------------
import re as _re

_LADDER = _re.compile(r"^(.*?)(\d+\.5)$")


def ladder_of(key: str):
    """(base, línea) si el mercado es una línea más/menos de una escalera; None si no."""
    m = _LADDER.match(key)
    if not m or key.startswith("HCP") or key not in BY_KEY:
        return None
    outs = {o for o, *_ in BY_KEY[key].outcomes}
    return (m.group(1), float(m.group(2))) if {"más", "menos"} <= outs else None


def base_name(key: str) -> str:
    return _re.sub(r"\s*\d+[.,]5\s*$", "", BY_KEY[key].name).strip()


def condensed(probs: dict, results: dict | None = None, hi: float = 0.9, lo: float = 0.1) -> list[dict]:
    """Un pronóstico por estadística (rango con ~80 %) y uno por mercado (su opción más probable).
    probs: {(market, outcome): prob}; results: {(market, outcome): 'win'|'lose'|'void'} opcional."""
    ladders, single = {}, {}
    for (k, o), p in probs.items():
        if k not in BY_KEY:
            continue
        lad = ladder_of(k)
        if lad:
            if o == "más":
                ladders.setdefault(lad[0], {})[lad[1]] = (k, p)
        else:
            single.setdefault(k, []).append((o, p))
    out = []
    for base, lines in ladders.items():
        ls = sorted(lines)
        po = {l: lines[l][1] for l in ls}
        a = max([l for l in ls if po[l] >= hi], default=None)
        b = min([l for l in ls if po[l] <= lo], default=None)
        if a is None and b is None:
            continue
        k0 = lines[ls[0]][0]
        lo_i = int(a + 0.5) if a is not None else 0
        txt = (f"entre {lo_i} y {int(b - 0.5)}" if a is not None and b is not None else
               f"{lo_i} o más" if a is not None else f"como mucho {int(b - 0.5)}")
        prob = (po[a] if a is not None else 1.0) - (po[b] if b is not None else 0.0)
        hit = None
        if results:
            ra = results.get((lines[a][0], "más")) if a is not None else "win"
            rb = results.get((lines[b][0], "más")) if b is not None else "lose"
            if ra in ("win", "lose") and rb in ("win", "lose"):
                hit = ra == "win" and rb == "lose"
        out.append({"tipo": "rango", "grupo": BY_KEY[k0].group, "nombre": base_name(k0), "texto": txt,
                    "prob": float(prob), "hit": hit, "orden": GROUP_ORDER.index(BY_KEY[k0].group) if BY_KEY[k0].group in GROUP_ORDER else 99})
    for k, os_ in single.items():
        o, p = max(os_, key=lambda x: x[1])
        lab = dict((c, l) for c, l, *_ in BY_KEY[k].outcomes).get(o, o)
        r = results.get((k, o)) if results else None
        out.append({"tipo": "mercado", "grupo": BY_KEY[k].group, "nombre": BY_KEY[k].name, "texto": lab,
                    "prob": float(p), "hit": None if r not in ("win", "lose") else r == "win",
                    "orden": GROUP_ORDER.index(BY_KEY[k].group) if BY_KEY[k].group in GROUP_ORDER else 99})
    return sorted(out, key=lambda x: (x["orden"], x["tipo"] != "rango", x["nombre"]))


# Rango del ~80 % de cada estadística, con la misma distribución que usan las líneas del catálogo
RANGE_STATS = [  # (grupo, nombre, componentes, bases de escalera a las que sustituye)
    ("Goles", "Total goles", ("_gh", "_ga"), "TOT"),
    ("Goles por equipo", "Goles del local", ("_gh",), "L_TOT"),
    ("Goles por equipo", "Goles del visitante", ("_ga",), "V_TOT"),
    ("Tiros", "Tiros totales", ("hs", "as"), "TI_TOT"),
    ("Tiros", "Tiros del local", ("hs",), "TI_L"),
    ("Tiros", "Tiros del visitante", ("as",), "TI_V"),
    ("Tiros", "Tiros a puerta totales", ("hst", "ast"), "TP_TOT"),
    ("Tiros", "Tiros a puerta del local", ("hst",), "TP_L"),
    ("Tiros", "Tiros a puerta del visitante", ("ast",), "TP_V"),
    ("Córners", "Córners totales", ("hc", "ac"), "C_TOT"),
    ("Córners", "Córners del local", ("hc",), "C_L"),
    ("Córners", "Córners del visitante", ("ac",), "C_V"),
    ("Tarjetas", "Tarjetas totales", ("hcards", "acards"), "T_TOT"),
    ("Tarjetas", "Tarjetas del local", ("hcards",), "T_L"),
    ("Tarjetas", "Tarjetas del visitante", ("acards",), "T_V"),
    ("Faltas", "Faltas totales", ("fouls",), "F_TOT"),
    ("Fueras de juego", "Fueras de juego totales", ("hoff", "aoff"), "FJ_TOT"),
    ("Fueras de juego", "Fueras de juego del local", ("hoff",), "FJ_L"),
    ("Fueras de juego", "Fueras de juego del visitante", ("aoff",), "FJ_V"),
    ("Porteros", "Paradas totales", ("hsav", "asav"), "PA_TOT"),
    ("Porteros", "Paradas del portero local", ("hsav",), "PA_L"),
    ("Porteros", "Paradas del portero visitante", ("asav",), "PA_V"),
    ("Posesión", "Posesión del local (%)", ("hposs",), "POS_L"),
]
RANGE_BASES = {b for *_, b in RANGE_STATS}
REAL_KEYS = {"_gh": "fthg", "_ga": "ftag", "hs": "hs", "as": "as_", "hst": "hst", "ast": "ast", "hc": "hc", "ac": "ac",
             "hcards": "hcards", "acards": "acards", "fouls": "fouls"}


def stat_ranges(lh: float, la: float, stats: dict, real: dict | None = None, cover: float = 0.8) -> list[dict]:
    """Para cada estadística: lo más probable, la media y el rango central que concentra ~`cover`.
    stats: {nombre: (media, alpha)}; real: {componente: valor} para comprobar si cayó dentro."""
    comp = {"_gh": _nb_pmf(lh, 0, 15), "_ga": _nb_pmf(la, 0, 15)} if lh == lh and la == la else {}
    for k, (mu, al) in stats.items():
        if mu == mu and mu is not None:
            al = float(al if al == al and al is not None else 0)
            comp[k] = _normal_pmf(float(mu), al or 8.0, POSS_MAX) if k == "hposs" else _nb_pmf(float(mu), al, 60 if k != "fouls" else 80)
    out = []
    t = (1 - cover) / 2
    for grp, name, parts, base in RANGE_STATS:
        if not all(p in comp for p in parts):
            continue
        pmf = comp[parts[0]]
        for p in parts[1:]:
            pmf = np.convolve(pmf, comp[p])
        cdf = np.cumsum(pmf)
        a = int(np.searchsorted(cdf, t, side="right"))
        b = int(np.searchsorted(cdf, 1 - t, side="left"))
        prob = float(cdf[b] - (cdf[a - 1] if a > 0 else 0))
        a50 = int(np.searchsorted(cdf, 0.25, side="right"))
        b50 = int(np.searchsorted(cdf, 0.75, side="left"))
        rv = None
        if real is not None:
            vals = [real.get(p) for p in parts]
            rv = None if any(v is None or v != v for v in vals) else int(sum(vals))
        out.append({"tipo": "rango", "grupo": grp, "nombre": name, "texto": f"entre {a} y {b}" if a < b else f"{a}",
                    "lo": a, "hi": b, "lo50": a50, "hi50": b50, "moda": int(np.argmax(pmf)), "media": float(np.dot(np.arange(len(pmf)), pmf)),
                    "prob": prob, "real": rv, "hit": None if rv is None else a <= rv <= b, "base": base,
                    "orden": GROUP_ORDER.index(grp) if grp in GROUP_ORDER else 99})
    return out


def predictions_summary(probs: dict, results: dict | None, lh: float, la: float, stats: dict,
                        real: dict | None = None) -> list[dict]:
    """Los pronósticos del partido, uno por estadística o mercado: rangos para las estadísticas
    y la opción más probable de cada mercado; las escaleras restantes (goles por parte), su línea más igualada."""
    rng = stat_ranges(lh, la, stats, real)
    covered = {x["base"] for x in rng}
    out = list(rng)
    ladders = {}
    for (k, o), p in probs.items():
        lad = ladder_of(k) if k in BY_KEY else None
        if lad and lad[0] not in covered and o == "más":
            ladders.setdefault(lad[0], []).append((abs(p - 0.5), k, p))
    for base, ls in ladders.items():
        _, k, p = min(ls)
        o, pp = ("más", p) if p >= 0.5 else ("menos", 1 - p)
        r = results.get((k, o)) if results else None
        out.append({"tipo": "linea", "grupo": BY_KEY[k].group, "nombre": BY_KEY[k].name, "texto": label(k, o).split(": ")[-1],
                    "prob": float(pp), "hit": None if r not in ("win", "lose") else r == "win",
                    "orden": GROUP_ORDER.index(BY_KEY[k].group) if BY_KEY[k].group in GROUP_ORDER else 99})
    single = {}
    for (k, o), p in probs.items():
        if k in BY_KEY and not ladder_of(k):
            single.setdefault(k, []).append((o, p))
    for k, os_ in single.items():
        o, p = max(os_, key=lambda x: x[1])
        r = results.get((k, o)) if results else None
        lab = dict((c, l) for c, l, *_ in BY_KEY[k].outcomes).get(o, o)
        out.append({"tipo": "mercado", "grupo": BY_KEY[k].group, "nombre": BY_KEY[k].name, "texto": lab,
                    "prob": float(p), "hit": None if r not in ("win", "lose") else r == "win",
                    "orden": GROUP_ORDER.index(BY_KEY[k].group) if BY_KEY[k].group in GROUP_ORDER else 99})
    return sorted(out, key=lambda x: (x["orden"], {"rango": 0, "linea": 1, "mercado": 2}[x["tipo"]], x["nombre"]))
