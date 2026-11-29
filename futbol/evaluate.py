"""Evaluación de predicciones contra resultados reales y contra el mercado."""
from __future__ import annotations

import numpy as np
import pandas as pd

EPS = 1e-12
BINARY = {"OU15": 1.5, "OU25": 2.5, "OU35": 3.5}


def realized(matches: pd.DataFrame) -> pd.DataFrame:
    """Resultado real por mercado: match_id, market, actual (outcome ganador)."""
    m = matches[matches.played]
    rows = []
    tot = m.fthg + m.ftag
    rows.append(pd.DataFrame({"match_id": m.match_id, "market": "1X2",
                              "actual": np.select([m.fthg > m.ftag, m.fthg == m.ftag], ["H", "D"], "A")}))
    for key, line in BINARY.items():
        rows.append(pd.DataFrame({"match_id": m.match_id, "market": key,
                                  "actual": np.where(tot > line, "over", "under")}))
    rows.append(pd.DataFrame({"match_id": m.match_id, "market": "BTTS",
                              "actual": np.where((m.fthg > 0) & (m.ftag > 0), "yes", "no")}))
    rows.append(pd.DataFrame({"match_id": m.match_id, "market": "SCORE",
                              "actual": m.fthg.astype(int).astype(str) + "-" + m.ftag.astype(int).astype(str)}))
    corners = m.hc + m.ac
    cards = m.hy + m.ay + 2 * (m.hr.fillna(0) + m.ar.fillna(0))
    for name, s, lines in (("CORNERS", corners, (8.5, 9.5, 10.5)), ("CARDS", cards, (3.5, 4.5, 5.5))):
        ok = s.notna()
        for line in lines:
            rows.append(pd.DataFrame({"match_id": m.match_id[ok], "market": f"{name}{str(line).replace('.', '')}",
                                      "actual": np.where(s[ok] > line, "over", "under")}))
    return pd.concat(rows, ignore_index=True)


def market_probs(matches: pd.DataFrame) -> pd.DataFrame:
    """Probabilidades implícitas del mercado (sin margen) para 1X2 y OU2.5."""
    m = matches.dropna(subset=["odds_h", "odds_d", "odds_a"])
    inv = 1 / m[["odds_h", "odds_d", "odds_a"]].to_numpy()
    inv = inv / inv.sum(1, keepdims=True)
    rows = [pd.DataFrame({"match_id": m.match_id, "model": "mercado", "market": "1X2", "outcome": o,
                          "value": inv[:, k]}) for k, o in enumerate("HDA")]
    m2 = matches.dropna(subset=["odds_o25", "odds_u25"])
    inv2 = 1 / m2[["odds_o25", "odds_u25"]].to_numpy()
    inv2 = inv2 / inv2.sum(1, keepdims=True)
    rows += [pd.DataFrame({"match_id": m2.match_id, "model": "mercado", "market": "OU25", "outcome": o,
                           "value": inv2[:, k]}) for k, o in enumerate(["over", "under"])]
    return pd.concat(rows, ignore_index=True)


def score(preds: pd.DataFrame, matches: pd.DataFrame, markets=("1X2", "OU25", "BTTS", "OU15", "OU35",
                                                              "CORNERS95", "CARDS45")) -> pd.DataFrame:
    """Métricas por modelo y mercado: log-loss, Brier, acierto del favorito, nº partidos."""
    real = realized(matches)
    p = preds[preds.market.isin(markets)].merge(real, on=["match_id", "market"])
    if p.empty:
        return pd.DataFrame()
    p["hit"] = (p.outcome == p.actual).astype(float)
    out = []
    for (model, market), g in p.groupby(["model", "market"]):
        wide = g.pivot_table(index="match_id", columns="outcome", values="value")
        act = g.drop_duplicates("match_id").set_index("match_id")["actual"].reindex(wide.index)
        P = wide.to_numpy()
        Y = (wide.columns.to_numpy()[None, :] == act.to_numpy()[:, None]).astype(float)
        P = P / P.sum(1, keepdims=True)
        ll = -np.log(np.clip((P * Y).sum(1), EPS, 1)).mean()
        brier = ((P - Y) ** 2).sum(1).mean()
        acc = (wide.columns.to_numpy()[P.argmax(1)] == act.to_numpy()).mean()
        row = {"model": model, "market": market, "n": len(wide), "log_loss": ll, "brier": brier, "acierto": acc}
        if market == "1X2" and set(wide.columns) == {"H", "D", "A"}:
            cp = np.cumsum(wide[["H", "D", "A"]].to_numpy() / wide[["H", "D", "A"]].to_numpy().sum(1, keepdims=True), 1)
            cy = np.cumsum((np.array(["H", "D", "A"])[None, :] == act.to_numpy()[:, None]).astype(float), 1)
            row["rps"] = (((cp - cy) ** 2)[:, :2].sum(1) / 2).mean()
        out.append(row)
    return pd.DataFrame(out).sort_values(["market", "log_loss"]).reset_index(drop=True)


def calibration(preds: pd.DataFrame, matches: pd.DataFrame, model="blend", market="1X2", bins=10) -> pd.DataFrame:
    """Tabla de calibración: cuando decimos 60%, ¿ocurre ~60% de las veces?"""
    real = realized(matches)
    p = preds[(preds.model == model) & (preds.market == market)].merge(real, on=["match_id", "market"])
    p["hit"] = (p.outcome == p.actual).astype(float)
    p["bin"] = pd.cut(p.value, np.linspace(0, 1, bins + 1), include_lowest=True)
    t = p.groupby("bin", observed=True).agg(pred=("value", "mean"), real=("hit", "mean"), n=("hit", "size"))
    return t.reset_index()


def biggest_misses(preds: pd.DataFrame, matches: pd.DataFrame, model="blend", n=15) -> pd.DataFrame:
    """Partidos donde el modelo dio menos probabilidad al resultado que ocurrió."""
    real = realized(matches)
    p = preds[(preds.model == model) & (preds.market == "1X2")].merge(real, on=["match_id", "market"])
    p = p[p.outcome == p.actual].nsmallest(n, "value")
    return p.merge(matches[["match_id", "date", "home", "away", "fthg", "ftag"]], on="match_id")[
        ["date", "home", "away", "fthg", "ftag", "actual", "value"]]
