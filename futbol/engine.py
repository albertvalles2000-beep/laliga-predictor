"""Orquestación: entrenar, predecir, mezclar modelos y aprender de los aciertos/fallos."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config, db
from .dc import DixonColes, markets_from_matrix
from .evaluate import realized
from .features import build_features
from .ml import MLModels

BLENDED_MARKETS = ("1X2", "OU25", "BTTS")
W_GRID = np.linspace(0, 1, 21)


def dc_predict(dc: DixonColes, df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for r in df.itertuples():
        for (market, outcome), v in markets_from_matrix(dc.score_matrix(r.home, r.away)).items():
            rows.append((r.match_id, market, outcome, v))
    return pd.DataFrame(rows, columns=["match_id", "market", "outcome", "value"])


def learn_blend_weights(history: pd.DataFrame, real: pd.DataFrame, lookback=config.BLEND_LOOKBACK) -> dict:
    """Para cada mercado busca el peso w (DC) vs 1-w (ML) que minimiza el log-loss
    en las últimas `lookback` predicciones ya evaluadas. Así el sistema da más peso
    al modelo que mejor lo está haciendo recientemente."""
    weights = {}
    if history.empty:
        return {m: (0.5, 0) for m in BLENDED_MARKETS}
    h = history[history.market.isin(BLENDED_MARKETS)].merge(real, on=["match_id", "market"])
    for market in BLENDED_MARKETS:
        g = h[h.market == market]
        wide = g.pivot_table(index=["match_id", "outcome", "actual"], columns="model", values="value").dropna()
        if wide.empty or not {"dc", "ml"} <= set(wide.columns):
            weights[market] = (0.5, 0)
            continue
        wide = wide.reset_index()
        wide = wide[wide.outcome == wide.actual]
        ids = wide.match_id.drop_duplicates().iloc[-lookback:]
        wide = wide[wide.match_id.isin(ids)]
        dcv, mlv = wide.dc.to_numpy(float), wide.ml.to_numpy(float)
        losses = [-np.log(np.clip(w * dcv + (1 - w) * mlv, 1e-12, 1)).mean() for w in W_GRID]
        weights[market] = (float(W_GRID[int(np.argmin(losses))]), int(len(wide)))
    return weights


def blend(dc_rows: pd.DataFrame, ml_rows: pd.DataFrame, weights: dict) -> pd.DataFrame:
    a = dc_rows.assign(model="dc")
    b = ml_rows.assign(model="ml")
    both = pd.concat([a, b])
    wide = both.pivot_table(index=["match_id", "market", "outcome"], columns="model", values="value").reset_index()
    def mix(r):
        if r.market in weights and not np.isnan(r.get("dc", np.nan)) and not np.isnan(r.get("ml", np.nan)):
            w = weights[r.market][0]
            return w * r.dc + (1 - w) * r.ml
        return r.dc if not np.isnan(r.get("dc", np.nan)) else r.ml
    if "ml" not in wide:
        wide["ml"] = np.nan
    if "dc" not in wide:
        wide["dc"] = np.nan
    wide["value"] = wide.apply(mix, axis=1)
    out = wide[["match_id", "market", "outcome", "value"]].copy()
    # renormaliza 1X2 tras mezclar
    m = out.market == "1X2"
    out.loc[m, "value"] = out[m].groupby("match_id").value.transform(lambda s: s / s.sum())
    return pd.concat([a, b, out.assign(model="blend")], ignore_index=True)


def train_and_predict(feats: pd.DataFrame, matches: pd.DataFrame, targets_df: pd.DataFrame,
                      ref_date: pd.Timestamp, weights: dict, ml: MLModels | None = None):
    """Entrena (si hace falta) y predice `targets_df`. Devuelve (filas, modelo_ml)."""
    if ml is None:
        train = feats[feats.played & (feats.date < ref_date) &
                      (feats.season.str[:4].astype(int) >= config.FIRST_TRAIN_SEASON)]
        ml = MLModels().fit(train, ref_date)
    teams = sorted(set(targets_df.home) | set(targets_df.away))
    dc = DixonColes().fit(matches, ref_date, current_teams=teams)
    rows = blend(dc_predict(dc, targets_df), ml.predict(targets_df), weights)
    return rows, ml, dc


# ----------------------------------------------------------------------------
# Backtest walk-forward
# ----------------------------------------------------------------------------
def backtest(first_season: int = 2015, retrain_every: int = config.ML_RETRAIN_EVERY_WEEKS,
             verbose: bool = True) -> pd.DataFrame:
    matches = db.load_matches()
    feats = build_features(matches)
    feats["week"] = feats.date.dt.to_period("W-MON").dt.start_time
    test = feats[feats.played & (feats.season.str[:4].astype(int) >= first_season)]
    real = realized(matches)
    history = pd.DataFrame({"match_id": pd.Series(dtype=str), "model": pd.Series(dtype=str),
                            "market": pd.Series(dtype=str), "outcome": pd.Series(dtype=str),
                            "value": pd.Series(dtype=float)})
    all_rows, ml, last_train_season, weeks_since = [], None, None, 0
    weeks = sorted(test.week.unique())
    run_id = f"backtest-{pd.Timestamp.now():%Y%m%d-%H%M%S}"
    weight_log = {}
    for i, wk in enumerate(weeks):
        block = test[test.week == wk]
        start = block.date.min()
        season = block.season.iloc[0]
        if ml is None or season != last_train_season or weeks_since >= retrain_every:
            ml, last_train_season, weeks_since = None, season, 0
        weights = learn_blend_weights(history, real)
        rows, ml, _ = train_and_predict(feats, matches, block, start, weights, ml)
        weeks_since += 1
        rows["created_at"] = start.isoformat()
        all_rows.append(rows)
        history = pd.concat([history, rows[rows.model.isin(["dc", "ml"]) &
                                           rows.market.isin(BLENDED_MARKETS)]], ignore_index=True)
        weight_log[season] = weights
        if verbose and (i % 20 == 0 or i == len(weeks) - 1):
            ws = ", ".join(f"{k}: w_dc={v[0]:.2f}" for k, v in weights.items())
            print(f"  [{i + 1}/{len(weeks)}] {wk:%Y-%m-%d} {season}  pesos -> {ws}", flush=True)
    out = pd.concat(all_rows, ignore_index=True)
    db.clear_kind("backtest")
    db.save_predictions(out, run_id, "backtest", notes=f"walk-forward desde {first_season}")
    db.save_blend_weights(run_id, learn_blend_weights(history, real))
    return out


# ----------------------------------------------------------------------------
# Predicción en vivo + aprendizaje continuo
# ----------------------------------------------------------------------------
def current_weights(real: pd.DataFrame) -> dict:
    """Pesos de mezcla aprendidos de TODAS las predicciones evaluadas (backtest + en vivo)."""
    preds = db.load_predictions()
    preds = preds[preds.model.isin(["dc", "ml"]) & preds.market.isin(BLENDED_MARKETS)]
    # en vivo puede haber varias versiones por partido: nos quedamos con la última emitida antes del partido
    preds = preds.sort_values("created_at").drop_duplicates(["match_id", "model", "market", "outcome"], keep="last")
    return learn_blend_weights(preds, real)


def predict_upcoming(days_ahead: int = 10, today: pd.Timestamp | None = None, store: bool = True):
    matches = db.load_matches()
    feats = build_features(matches)
    real = realized(matches)
    weights = current_weights(real)
    pending = feats[~feats.played].sort_values("date")
    if pending.empty:
        return None
    today = today or pd.Timestamp.today().normalize()
    last_played = matches[matches.played].date.max()
    # Partidos a predecir: próximos `days_ahead` días desde hoy. Si los datos están
    # desactualizados se avisa (habrá partidos ya disputados sin resultado en la fuente).
    stale = pending[pending.date < today]
    target = pending[(pending.date >= today) & (pending.date <= today + pd.Timedelta(days=days_ahead))]
    if target.empty:
        target = pending[pending.matchday == pending.matchday.min()]
    ref = min(target.date.min(), today)
    rows, ml, dc = train_and_predict(feats, matches, target, ref, weights)
    run_id = f"live-{pd.Timestamp.now():%Y%m%d-%H%M%S}"
    if store:
        db.save_predictions(rows, run_id, "live", notes=f"datos hasta {last_played:%Y-%m-%d}")
        db.save_blend_weights(run_id, weights)
    return {"rows": rows, "target": target, "weights": weights, "dc": dc, "ml": ml,
            "last_played": last_played, "stale_count": len(stale), "run_id": run_id, "feats": feats}


def simulate_season(n_sims: int = 10000, seed: int = 0) -> pd.DataFrame:
    """Monte Carlo de lo que queda de temporada con Dixon-Coles: probabilidad de
    campeón, Champions (top 4), Europa (top 6/7) y descenso."""
    matches = db.load_matches()
    season = matches.season.max()
    s = matches[matches.season == season]
    teams = sorted(set(s.home) | set(s.away))
    ref = s[~s.played].date.min() if (~s.played).any() else s.date.max()
    dc = DixonColes().fit(matches, ref, current_teams=teams)
    rng = np.random.default_rng(seed)
    idx = {t: i for i, t in enumerate(teams)}
    pts = np.zeros(len(teams)); gd = np.zeros(len(teams))
    for r in s[s.played].itertuples():
        h, a = idx[r.home], idx[r.away]
        pts[h] += 3 if r.fthg > r.ftag else 1 if r.fthg == r.ftag else 0
        pts[a] += 3 if r.ftag > r.fthg else 1 if r.fthg == r.ftag else 0
        gd[h] += r.fthg - r.ftag; gd[a] += r.ftag - r.fthg
    rem = s[~s.played]
    lam = np.array([dc.lambdas(r.home, r.away) for r in rem.itertuples()]).reshape(-1, 2)
    hi = rem.home.map(idx).to_numpy(); ai = rem.away.map(idx).to_numpy()
    HG = rng.poisson(lam[:, 0], size=(n_sims, len(rem)))
    AG = rng.poisson(lam[:, 1], size=(n_sims, len(rem)))
    P = np.tile(pts, (n_sims, 1)); G = np.tile(gd, (n_sims, 1))
    hp = np.where(HG > AG, 3, np.where(HG == AG, 1, 0)); ap = np.where(AG > HG, 3, np.where(HG == AG, 1, 0))
    for k in range(len(rem)):
        P[:, hi[k]] += hp[:, k]; P[:, ai[k]] += ap[:, k]
        G[:, hi[k]] += HG[:, k] - AG[:, k]; G[:, ai[k]] += AG[:, k] - HG[:, k]
    order = np.argsort(-(P * 1000 + G + rng.random(P.shape) * 1e-3), axis=1)
    pos = np.empty_like(order)
    rows_ = np.arange(n_sims)[:, None]
    pos[rows_, order] = np.arange(len(teams))[None, :] + 1
    n = len(teams)
    return pd.DataFrame({
        "equipo": teams, "puntos_actuales": pts.astype(int), "puntos_esperados": P.mean(0).round(1),
        "campeon": (pos == 1).mean(0), "top4": (pos <= 4).mean(0), "top6": (pos <= 6).mean(0),
        "descenso": (pos > n - 3).mean(0), "posicion_media": pos.mean(0).round(1),
    }).sort_values("puntos_esperados", ascending=False).reset_index(drop=True)
