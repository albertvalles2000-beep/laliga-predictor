"""Causa «marcador» calculada: dice si un punto fallado de la lectura lo explica el marcador.

Adoptado el 18/12/2026 (prueba motor2-1, manual sección 6; visto bueno del usuario). Lo esperado se recalcula con los
minutos que cada equipo pasó de verdad ganando, empatando y perdiendo, frente a los que se esperaban con los goles de
las cuotas:
- tiros y córners: μ · Σ f·min / Σ f·E[min], con f_emp = 1 y f_gan, f_per ajustados en 2022-26 por máxima
  verosimilitud de la binomial negativa;
- posesión: μ + b · (Δ − E[Δ]) / 94, con Δ = minutos perdiendo − minutos ganando.
Si lo real cae dentro del margen recalculado, el fallo es del marcador. A posteriori el error baja en las 18 celdas
(tiros −3 a −6 %, córners −4 a −9 %, posesión −10 a −20 %). En Segunda los tiros quedan sin cálculo: el factor
«ganando» salió a los dos lados de 1 (0,98 y 1,03) y no cumplió la condición de signo fijada antes.

No cambia lo que se predice: sirve para el diario y para `por-explicar` («Para probar» cuenta solo los fallos que no
son del marcador)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import nbinom

from . import config

FIN = 94.0
COBERTURA = 0.8            # el margen de la lectura (80 %)
# (f_gan, f_per) de tiros y córners y b de posesión, ajustados en 2022-26 (motor2-1, columna 2022-26 → 2026-27)
FACTORES = {
    "Primera": {"tiros": (0.932, 1.210), "corners": (0.721, 1.307), "posesion": 7.30},
    "Segunda": {"tiros": None, "corners": (0.764, 1.276), "posesion": 9.13},
}
R_DISP = {"tiros": 15.0, "corners": 10.0}

MARCADOR, NO_MARCADOR, SIN_CALCULO = "marcador", "no es el marcador", "sin cálculo"


def _liga() -> str:
    return "Segunda" if config.SEGUNDA else "Primera"


def minutos_esperados(lh: float, la: float, fin: float = FIN) -> np.ndarray:
    """Minutos que el LOCAL espera pasar ganando / empatando / perdiendo, con goles de Poisson repartidos por tramos
    como en flujo.INTENSIDAD (cadena minuto a minuto sobre la diferencia de goles)."""
    from . import flujo
    it = np.repeat(flujo.INTENSIDAD, 5)[: int(fin)]
    it = it / it.sum()
    D = np.zeros(17); D[8] = 1.0          # diferencia −8..+8
    out = np.zeros(3)
    for t in range(int(fin)):
        out += [D[9:].sum(), D[8], D[:8].sum()]
        ph, pa = lh * it[t], la * it[t]
        Dn = D * (1 - ph - pa)
        Dn[1:] += D[:-1] * ph
        Dn[:-1] += D[1:] * pa
        D = Dn
    return out


def lambdas_cuotas(r) -> tuple[float, float] | None:
    """Goles esperados de local y visitante con las cuotas del partido (1X2 y +2,5, sin margen)."""
    try:
        from . import markets as mk
        inv = np.array([1 / float(r.bet_h), 1 / float(r.bet_d), 1 / float(r.bet_a)])
        io = np.array([1 / float(r.bet_o25), 1 / float(r.bet_u25)])
        if not (np.isfinite(inv).all() and np.isfinite(io).all()):
            return None
        inv, io = inv / inv.sum(), io / io.sum()
        return tuple(float(x) for x in mk.fit_lambdas(inv[0], inv[2], io[0], (1.4, 1.1)))
    except Exception:
        return None


def contexto(goals: pd.DataFrame, fthg, ftag, lam) -> dict | None:
    """Minutos reales y esperados por estado del marcador, para los dos lados. None si faltan goles con minuto o cuotas."""
    from .lectura import _state_minutes
    if lam is None or goals is None or len(goals) != int(fthg) + int(ftag):
        return None
    mins = _state_minutes(goals)
    E = minutos_esperados(*lam)
    return {"home": {"min": (mins["home"][1], mins["home"][0], mins["home"][-1]), "e": (E[0], E[1], E[2])},
            "away": {"min": (mins["away"][1], mins["away"][0], mins["away"][-1]), "e": (E[2], E[1], E[0])}}


def _k(f, mins, emins) -> float:
    fg, fp = f
    num = fg * mins[0] + mins[1] + fp * mins[2]
    den = fg * emins[0] + emins[1] + fp * emins[2]
    return float(num / den) if den > 0 else 1.0


def causa(m: dict, real, ctx: dict | None, liga: str | None = None) -> str:
    """m: {"col": tiros|corners|posesion|quien, "side": home|away, "mu": …} (para «quién», también "mu_b").
    real: el valor del partido (para «quién», la pareja (tiros del que debía tirar más, tiros del otro))."""
    liga = liga or _liga()
    F = FACTORES[liga]
    col = m.get("col")
    if ctx is None or col not in ("tiros", "corners", "posesion", "quien"):
        return SIN_CALCULO
    lado = ctx[m["side"]]
    if col == "posesion":
        dd = ((lado["min"][2] - lado["min"][0]) - (lado["e"][2] - lado["e"][0])) / FIN
        pm = m["mu"] + F["posesion"] * dd
        return MARCADOR if abs(float(real) - pm) <= m.get("margen", 11) else NO_MARCADOR
    f = F["corners" if col == "corners" else "tiros"]
    if f is None:
        return SIN_CALCULO
    if col == "quien":
        otro = ctx["away" if m["side"] == "home" else "home"]
        ma, mb = m["mu"] * _k(f, lado["min"], lado["e"]), m["mu_b"] * _k(f, otro["min"], otro["e"])
        r = R_DISP["tiros"]
        Da, Db = nbinom(r, r / (r + ma)), nbinom(r, r / (r + mb))
        kk = np.arange(0, 80)
        p_ab = float(np.sum(Db.pmf(kk) * Da.sf(kk - 1)))   # P(A ≥ B) con lo recalculado
        return MARCADOR if p_ab < 0.5 else NO_MARCADOR
    mm = m["mu"] * _k(f, lado["min"], lado["e"])
    r = R_DISP[col]
    Dd = nbinom(r, r / (r + mm))
    lo, hi = Dd.ppf((1 - COBERTURA) / 2), Dd.ppf(1 - (1 - COBERTURA) / 2)
    return MARCADOR if lo <= float(real) <= hi else NO_MARCADOR
