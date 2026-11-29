"""Mercados de jugador: ¿verá tarjeta?, ¿marcará?, ¿hará al menos un tiro a puerta?

Para cada titular, un modelo (LightGBM, binario) aprendido con todos los partidos desde 2015-16
combina, con datos anteriores al partido:
  - su perfil: amarillas, faltas cometidas/recibidas, tiros, goles por 90 y minutos habituales;
  - su duelo: si defiende una banda, cuántas faltas provocan los atacantes rivales de esa banda;
  - el partido: árbitro (tarjetas y faltas por partido), derbi, posesión esperada, diferencia de
    nivel y lo que encaja el rival.
Se compara siempre con el cálculo ingenuo (su tasa por minuto) y se calibra con el histórico.
"""
from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd

MARKETS = {
    "tarjeta": ("Verá tarjeta", lambda d: ((d.yellowCards.fillna(0) + d.redCards.fillna(0)) > 0).astype(int), "p_yellowCards"),
    "gol": ("Marcará", lambda d: (d.totalGoals.fillna(0) > 0).astype(int), "p_totalGoals"),
    "tiro_puerta": ("Al menos un tiro a puerta", lambda d: (d.shotsOnTarget.fillna(0) > 0).astype(int), "p_shotsOnTarget"),
    "tiros2": ("Al menos 2 tiros", lambda d: (d.totalShots.fillna(0) >= 2).astype(int), "p_totalShots"),
    "faltas_com": ("Al menos 2 faltas cometidas", lambda d: (d.foulsCommitted.fillna(0) >= 2).astype(int), "p_foulsCommitted"),
    "faltas_rec": ("Al menos 2 faltas recibidas", lambda d: (d.foulsSuffered.fillna(0) >= 2).astype(int), "p_foulsSuffered"),
}
SHORT = {"tarjeta": "Tarjeta", "gol": "Gol", "tiro_puerta": "Tiro a puerta", "tiros2": "2+ tiros",
         "faltas_com": "2+ faltas cometidas", "faltas_rec": "2+ faltas recibidas"}
NOT_IN_BET365 = {"faltas_com", "faltas_rec"}   # solo análisis (no se ofrecen como apuesta de jugador)
# liquidación con la fila del jugador en player_stats
HIT = {"tarjeta": lambda x: (x.yellowCards or 0) + (x.redCards or 0) > 0, "gol": lambda x: (x.totalGoals or 0) > 0,
       "tiro_puerta": lambda x: (x.shotsOnTarget or 0) > 0, "tiros2": lambda x: (x.totalShots or 0) >= 2,
       "faltas_com": lambda x: (x.foulsCommitted or 0) >= 2, "faltas_rec": lambda x: (x.foulsSuffered or 0) >= 2}
PARAMS = dict(n_estimators=250, learning_rate=0.03, num_leaves=8, min_child_samples=200, reg_lambda=10.0,
              subsample=0.8, subsample_freq=1, colsample_bytree=0.7, random_state=0, verbose=-1)
BASE_COLS = ["exp_min", "min_hist", "p_foulsCommitted", "p_foulsSuffered", "p_yellowCards", "p_totalShots",
             "p_shotsOnTarget", "p_totalGoals", "p_goalAssists", "opp_drawn_facing", "opp_comm_facing",
             "opp_total_comm", "is_home", "g_POR", "g_DEF", "g_MED", "g_DEL", "wide"]
MATCH_COLS = ["ref_cards", "ref_fouls", "derby", "team_poss_exp", "elo_edge", "opp_ga10", "team_gf10"]


def assemble(pr: pd.DataFrame, feats: pd.DataFrame) -> pd.DataFrame:
    """Añade al jugador las variables del partido vistas desde su equipo."""
    f = feats.set_index("match_id")
    d = pr.copy()
    d["is_home"] = (d.side == "home").astype(float)
    for g in ("POR", "DEF", "MED", "DEL"):
        d[f"g_{g}"] = (d.grupo == g).astype(float)
    d["wide"] = d.banda.isin(["L", "R"]).astype(float)
    pick = lambda col: d.match_id.map(f[col]) if col in f.columns else np.nan
    h = d.is_home == 1
    d["ref_cards"], d["ref_fouls"], d["derby"] = pick("ref_cards"), pick("ref_fouls"), pick("derby")
    d["team_poss_exp"] = np.where(h, pick("x_h_poss_exp"), pick("x_a_poss_exp"))
    d["elo_edge"] = np.where(h, pick("elo_diff"), -pick("elo_diff"))
    d["opp_ga10"] = np.where(h, pick("a_ga10"), pick("h_ga10"))
    d["team_gf10"] = np.where(h, pick("h_gf10"), pick("a_gf10"))
    return d


def naive(d: pd.DataFrame, rate_col: str) -> np.ndarray:
    return 1 - np.exp(-d[rate_col].to_numpy(float) * d.exp_min.to_numpy(float) / 90)


class PlayerMarkets:
    def __init__(self):
        self.models = {}

    def fit(self, d: pd.DataFrame):
        X = d[BASE_COLS + MATCH_COLS].to_numpy(float)
        for k, (_, tgt, _) in MARKETS.items():
            self.models[k] = lgb.LGBMClassifier(**PARAMS).fit(X, tgt(d))
        return self

    def predict(self, d: pd.DataFrame) -> pd.DataFrame:
        X = d[BASE_COLS + MATCH_COLS].to_numpy(float)
        out = d[["match_id", "player_id", "jugador", "side", "grupo", "banda", "exp_min"]].copy()
        for k in MARKETS:
            out[k] = self.models[k].predict_proba(X)[:, 1]
        return out


def _logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def train_live(d: pd.DataFrame, seasons: pd.Series) -> "PlayerMarkets":
    """Modelo final: calibración (Platt) aprendida en la última temporada completa sin usarla para
    entrenar, y después reentreno con todo."""
    from scipy.optimize import minimize
    last = sorted(seasons.unique())[-2] if seasons.nunique() > 2 else None
    cal = {}
    if last is not None:
        tr, va = d[seasons < last], d[seasons == last]
        M0 = PlayerMarkets().fit(tr)
        P0 = M0.predict(va)
        for k, (_, tgt, _) in MARKETS.items():
            x, y = _logit(P0[k].to_numpy()), tgt(va).to_numpy().astype(float)
            f = lambda t: -(y * np.log(1 / (1 + np.exp(-(t[0] * x + t[1])))) +
                            (1 - y) * np.log(1 - 1 / (1 + np.exp(-(t[0] * x + t[1]))))).sum() + 20 * ((t[0] - 1) ** 2 + t[1] ** 2)
            cal[k] = tuple(minimize(f, [1.0, 0.0], method="L-BFGS-B", bounds=[(0.5, 1.5), (-1, 1)]).x)
    M = PlayerMarkets().fit(d)
    M.cal = cal
    return M


def predict_calibrated(M: "PlayerMarkets", d: pd.DataFrame) -> pd.DataFrame:
    out = M.predict(d)
    for k, (a, b) in getattr(M, "cal", {}).items():
        out[k] = 1 / (1 + np.exp(-(a * _logit(out[k].to_numpy()) + b)))
    return out
