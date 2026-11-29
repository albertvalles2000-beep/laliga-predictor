"""Modelos de machine learning sobre las variables pre-partido.

- Clasificadores (gradient boosting, LightGBM) para 1X2, más/menos 2.5 goles y ambos marcan.
- Regresores Poisson para córners totales y tarjetas totales.
Los partidos recientes pesan más (vida media configurable), porque el fútbol cambia.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from scipy.stats import poisson
import lightgbm as lgb

from .features import feature_columns

warnings.filterwarnings("ignore", category=UserWarning)

# Muy regularizado a propósito: el fútbol tiene mucho ruido y un modelo flexible sobreajusta
# (validado en 2023-26: log-loss 1X2 0.982 -> 0.961).
CLF_PARAMS = dict(n_estimators=300, learning_rate=0.015, num_leaves=6, min_child_samples=150,
                  reg_lambda=10.0, subsample=0.8, subsample_freq=1, colsample_bytree=0.4,
                  random_state=0, verbose=-1)
REG_PARAMS = dict(objective="poisson", n_estimators=200, learning_rate=0.04, num_leaves=12,
                  min_child_samples=60, reg_lambda=2.0, subsample=0.8, subsample_freq=1,
                  colsample_bytree=0.6, random_state=0, verbose=-1)
RECENCY_HALF_LIFE_DAYS = 5 * 365
CORNER_LINES = (8.5, 9.5, 10.5)
CARD_LINES = (3.5, 4.5, 5.5)


def targets(df: pd.DataFrame) -> pd.DataFrame:
    t = pd.DataFrame(index=df.index)
    t["result"] = np.select([df.fthg > df.ftag, df.fthg == df.ftag], ["H", "D"], "A")
    t["over25"] = ((df.fthg + df.ftag) > 2.5).astype(int)
    t["btts"] = ((df.fthg > 0) & (df.ftag > 0)).astype(int)
    t["corners"] = df.hc + df.ac
    t["cards"] = df.hy + df.ay + 2 * (df.hr.fillna(0) + df.ar.fillna(0))
    return t


class MLModels:
    def __init__(self):
        self.models: dict = {}
        self.cols: list[str] = []

    def fit(self, train: pd.DataFrame, ref_date: pd.Timestamp):
        cols = feature_columns(train)
        # descarta variables sin información (constantes o casi sin datos, p. ej. xG histórico)
        nn = train[cols].notna().sum()
        nu = train[cols].nunique()
        self.cols = [c for c in cols if nu[c] >= 2 and nn[c] >= 100]
        X = train[self.cols].to_numpy(float)
        t = targets(train)
        age = (ref_date - train.date).dt.days.to_numpy(float)
        w = 0.5 ** (age / RECENCY_HALF_LIFE_DAYS)
        for name in ("result", "over25", "btts"):
            self.models[name] = lgb.LGBMClassifier(**CLF_PARAMS).fit(X, t[name], sample_weight=w)
        for name in ("corners", "cards"):
            ok = t[name].notna().to_numpy()
            if ok.sum() > 500:
                self.models[name] = lgb.LGBMRegressor(**REG_PARAMS).fit(
                    X[ok], t[name][ok], sample_weight=w[ok])
        return self

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        """Devuelve filas largas: match_id, market, outcome, value."""
        X = df[self.cols].to_numpy(float)
        ids = df.match_id.to_numpy()
        out = []
        m = self.models["result"]
        P = m.predict_proba(X)
        for k, cls in enumerate(m.classes_):
            out.append(pd.DataFrame({"match_id": ids, "market": "1X2", "outcome": cls, "value": P[:, k]}))
        for name, mk, pos, neg in (("over25", "OU25", "over", "under"), ("btts", "BTTS", "yes", "no")):
            p = self.models[name].predict_proba(X)[:, 1]
            out.append(pd.DataFrame({"match_id": ids, "market": mk, "outcome": pos, "value": p}))
            out.append(pd.DataFrame({"match_id": ids, "market": mk, "outcome": neg, "value": 1 - p}))
        for name, lines in (("corners", CORNER_LINES), ("cards", CARD_LINES)):
            if name not in self.models:
                continue
            mu = self.models[name].predict(X)
            out.append(pd.DataFrame({"match_id": ids, "market": "EXP", "outcome": name, "value": mu}))
            for line in lines:
                p_over = 1 - poisson.cdf(np.floor(line), mu)
                key = f"{name.upper()}{str(line).replace('.', '')}"
                out.append(pd.DataFrame({"match_id": ids, "market": key, "outcome": "over", "value": p_over}))
                out.append(pd.DataFrame({"match_id": ids, "market": key, "outcome": "under", "value": 1 - p_over}))
        return pd.concat(out, ignore_index=True)

    def importances(self, df: pd.DataFrame, n_repeats=3) -> pd.Series:
        """Importancia por permutación del modelo 1X2 (qué variables pesan más)."""
        from sklearn.inspection import permutation_importance
        X = df[self.cols].to_numpy(float)
        y = targets(df)["result"]
        r = permutation_importance(self.models["result"], X, y, scoring="neg_log_loss",
                                   n_repeats=n_repeats, random_state=0)
        return pd.Series(r.importances_mean, index=self.cols).sort_values(ascending=False)
