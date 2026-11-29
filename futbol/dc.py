"""Modelo de goles Dixon-Coles con ponderación temporal.

log λ_local     = μ + ventaja_local + ataque_local - defensa_visitante
log λ_visitante = μ + ataque_visitante - defensa_local
+ corrección ρ de Dixon-Coles para marcadores bajos (0-0, 1-0, 0-1, 1-1).

Da una matriz completa de probabilidades de marcador, de la que salen 1X2, más/menos
goles, ambos marcan, resultado exacto, hándicaps, etc.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize, minimize_scalar
from scipy.stats import poisson

from . import config

# Prior para equipos con pocos partidos en la ventana (normalmente recién ascendidos)
PROMOTED_PRIOR = (-0.20, -0.15)   # (ataque, defensa) en escala log
REG_STRENGTH = 2.0


class DixonColes:
    def __init__(self, half_life=config.DC_HALF_LIFE_DAYS, window=config.DC_WINDOW_DAYS):
        self.xi = np.log(2) / half_life
        self.window = window
        self.params = None

    def fit(self, matches: pd.DataFrame, ref_date: pd.Timestamp, current_teams: list[str] | None = None):
        m = matches[(matches.played) & (matches.date < ref_date) &
                    (matches.date >= ref_date - pd.Timedelta(days=self.window))]
        teams = sorted(set(m.home) | set(m.away) | set(current_teams or []))
        idx = {t: i for i, t in enumerate(teams)}
        n = len(teams)
        hi = m.home.map(idx).to_numpy()
        ai = m.away.map(idx).to_numpy()
        hg = m.fthg.to_numpy(float)
        ag = m.ftag.to_numpy(float)
        w = np.exp(-self.xi * (ref_date - m.date).dt.days.to_numpy(float))
        # prior: equipos con poca presencia en la ventana se acercan al perfil de ascendido
        presence = np.bincount(hi, weights=w, minlength=n) + np.bincount(ai, weights=w, minlength=n)
        prior_a = np.where(presence < 8, PROMOTED_PRIOR[0], 0.0)
        prior_d = np.where(presence < 8, PROMOTED_PRIOR[1], 0.0)

        def nll(theta):
            att, de, home, mu = theta[:n], theta[n:2 * n], theta[2 * n], theta[2 * n + 1]
            lh = np.exp(mu + home + att[hi] - de[ai])
            la = np.exp(mu + att[ai] - de[hi])
            ll = w * (hg * np.log(lh) - lh + ag * np.log(la) - la)
            pen = REG_STRENGTH * (np.sum((att - prior_a) ** 2) + np.sum((de - prior_d) ** 2))
            rh, ra = w * (hg - lh), w * (ag - la)        # residuos ponderados
            g_att = -(np.bincount(hi, rh, n) + np.bincount(ai, ra, n)) + 2 * REG_STRENGTH * (att - prior_a)
            g_de = (np.bincount(ai, rh, n) + np.bincount(hi, ra, n)) + 2 * REG_STRENGTH * (de - prior_d)
            g = np.concatenate([g_att, g_de, [-rh.sum(), -(rh.sum() + ra.sum())]])
            return -ll.sum() + pen, g

        x0 = np.zeros(2 * n + 2)
        x0[2 * n], x0[2 * n + 1] = 0.25, 0.1
        res = minimize(nll, x0, jac=True, method="L-BFGS-B")
        th = res.x
        att, de, home, mu = th[:n], th[n:2 * n], th[2 * n], th[2 * n + 1]
        lh = np.exp(mu + home + att[hi] - de[ai])
        la = np.exp(mu + att[ai] - de[hi])

        def neg_tau(rho):
            t = np.ones_like(lh)
            t = np.where((hg == 0) & (ag == 0), 1 - lh * la * rho, t)
            t = np.where((hg == 0) & (ag == 1), 1 + lh * rho, t)
            t = np.where((hg == 1) & (ag == 0), 1 + la * rho, t)
            t = np.where((hg == 1) & (ag == 1), 1 - rho, t)
            return -np.sum(w * np.log(np.clip(t, 1e-9, None)))

        rho = minimize_scalar(neg_tau, bounds=(-0.25, 0.25), method="bounded").x
        self.params = {"teams": idx, "att": att, "def": de, "home": home, "mu": mu, "rho": rho}
        return self

    def lambdas(self, home: str, away: str) -> tuple[float, float]:
        p = self.params
        i, j = p["teams"].get(home), p["teams"].get(away)
        ai_, di = (p["att"][i], p["def"][i]) if i is not None else PROMOTED_PRIOR
        aj, dj = (p["att"][j], p["def"][j]) if j is not None else PROMOTED_PRIOR
        return (float(np.exp(p["mu"] + p["home"] + ai_ - dj)),
                float(np.exp(p["mu"] + aj - di)))

    def score_matrix(self, home: str, away: str) -> np.ndarray:
        lh, la = self.lambdas(home, away)
        return score_matrix(lh, la, self.params["rho"])

    def ratings(self) -> pd.DataFrame:
        p = self.params
        return pd.DataFrame({"team": list(p["teams"]), "attack": p["att"], "defense": p["def"]}) \
            .assign(strength=lambda d: d.attack + d.defense).sort_values("strength", ascending=False)


def score_matrix(lh: float, la: float, rho: float = 0.0, max_goals=config.DC_MAX_GOALS) -> np.ndarray:
    g = np.arange(max_goals + 1)
    mat = np.outer(poisson.pmf(g, lh), poisson.pmf(g, la))
    mat[0, 0] *= 1 - lh * la * rho
    mat[0, 1] *= 1 + lh * rho
    mat[1, 0] *= 1 + la * rho
    mat[1, 1] *= 1 - rho
    return mat / mat.sum()


def markets_from_matrix(mat: np.ndarray) -> dict:
    hg, ag = np.indices(mat.shape)
    tot = hg + ag
    out = {
        ("1X2", "H"): mat[hg > ag].sum(), ("1X2", "D"): mat[hg == ag].sum(), ("1X2", "A"): mat[hg < ag].sum(),
        ("BTTS", "yes"): mat[(hg > 0) & (ag > 0)].sum(),
    }
    out[("BTTS", "no")] = 1 - out[("BTTS", "yes")]
    for line in (1.5, 2.5, 3.5):
        key = f"OU{str(line).replace('.', '')}"
        out[(key, "over")] = mat[tot > line].sum()
        out[(key, "under")] = 1 - out[(key, "over")]
    out[("EXP", "home_goals")] = float((hg * mat).sum())
    out[("EXP", "away_goals")] = float((ag * mat).sum())
    flat = [((i, j), mat[i, j]) for i in range(6) for j in range(6)]
    for (i, j), p in sorted(flat, key=lambda x: -x[1])[:8]:
        out[("SCORE", f"{i}-{j}")] = p
    return {k: float(v) for k, v in out.items()}
