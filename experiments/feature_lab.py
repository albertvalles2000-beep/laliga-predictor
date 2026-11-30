"""Laboratorio de variables para estadísticas secundarias (córners, tarjetas, faltas, tiros, fueras de juego,
paradas, posesión). Walk-forward: para cada temporada de prueba se entrena con todo lo anterior.
Una variable/bloque se acepta solo si reduce el error en las TRES temporadas de prueba.
Error: desviación de Poisson media (conteos) o error cuadrático medio (posesión).
"""
from __future__ import annotations

import sys

import lightgbm as lgb
import numpy as np
import pandas as pd

from futbol import ml
from futbol.features import feature_columns

TEST = ["2023-24", "2024-25", "2025-26"]
TARGETS = ["hc", "ac", "hcards", "acards", "fouls", "hst", "ast", "hs", "as", "hoff", "aoff", "hsav", "asav", "hposs"]


def candidates(f: pd.DataFrame) -> dict[str, list[str]]:
    eps = 1e-6
    lg = lambda c: f[c].mean()
    new = {}
    # 1. cruce de estilos: lo que genera uno x lo que concede el otro (relativo a la media de la liga)
    for s in ("wonCorners", "totalShots", "totalCrosses", "offsides", "foulsCommitted"):
        new.setdefault("cruces", [])
        for a, b in (("h", "a"), ("a", "h")):
            c = f"x_{a}_{s}"
            f[c] = f[f"{a}_sty_{s}"] * f[f"{b}_con_{s}"] / (lg(f"{a}_sty_{s}") + eps)
            new["cruces"].append(c)
    f["x_poss_gap"] = f.h_sty_possessionPct - f.a_sty_possessionPct
    f["x_poss_clash"] = f.h_sty_possessionPct + f.a_con_possessionPct - f.a_sty_possessionPct - f.h_con_possessionPct
    new["cruces"] += ["x_poss_gap", "x_poss_clash"]
    # 2. árbitro x tipo de partido
    f["r_close"] = 1 / (1 + (f.d_elo.abs() / 100))
    f["r_cards_close"] = f.ref_cards * f.r_close
    f["r_cards_derby"] = f.ref_cards * f.derby.fillna(0)
    f["r_cards_xi"] = f.ref_cards * (f.h_xi_cards + f.a_xi_cards)
    f["r_fouls_sty"] = f.ref_fouls * (f.h_sty_foulsCommitted + f.a_sty_foulsCommitted) / (lg("h_sty_foulsCommitted") * 2 + eps)
    f["r_stakes"] = f.ref_cards * (1 / (1 + f[["h_gap_releg", "a_gap_releg"]].abs().min(1).fillna(30)))
    new["arbitro_x"] = ["r_close", "r_cards_close", "r_cards_derby", "r_cards_xi", "r_fouls_sty", "r_stakes"]
    # 3. calidad del once frente al habitual (ya existe para ataque; se añade tiros/faltas/tarjetas)
    for a in ("h", "a"):
        for s in ("xi_shots", "xi_fouls_comm", "xi_cards"):
            usual = f.groupby(f"{'home' if a == 'h' else 'away'}")[f"{a}_{s}"].transform(lambda x: x.shift(1).rolling(10, min_periods=3).mean())
            f[f"q_{a}_{s}_vs_usual"] = f[f"{a}_{s}"] - usual
    new["once_vs_habitual"] = [c for c in f.columns if c.startswith("q_")]
    # 4. cansancio: combinaciones de descanso, Europa y viajes
    for a in ("h", "a"):
        f[f"t_{a}_short_rest"] = (f[f"{a}_rest_all"] < 4).astype(float)
        f[f"t_{a}_euro_short"] = f[f"{a}_prev_euro"].fillna(0) * f[f"t_{a}_short_rest"]
        f[f"t_{a}_load"] = f[f"{a}_games14_all"] * (1 + f[f"{a}_km14"].fillna(0) / 5000)
    f["t_min_rest"] = f[["h_rest_all", "a_rest_all"]].min(1)
    new["cansancio"] = [c for c in f.columns if c.startswith("t_")]
    # 5. dominio esperado (sin signo): partidos desequilibrados generan córners/tiros de un lado
    f["g_elo_abs"] = f.d_elo.abs()
    f["g_xg_dom"] = (f.h_xgf5 - f.a_xgf5).abs()
    new["dominio"] = ["g_elo_abs", "g_xg_dom"]
    return new


def deviance(y, mu, cont):
    if cont:
        return float(np.mean((y - mu) ** 2))
    mu = np.clip(mu, 1e-6, None)
    t = np.where(y > 0, y * np.log(np.where(y > 0, y, 1) / mu), 0)
    return float(2 * np.mean(t - (y - mu)))


def run(f: pd.DataFrame, extra_groups: dict[str, list[str]], base_cols: list[str], seasons=None,
        only: dict[str, list[str]] | None = None, seeds=(0,)):
    t = ml.targets(f)
    rows = []
    for season in seasons or TEST:
        tr, te = f[f.season < season], f[f.season == season]
        ref = te.date.min()
        age = (ref - tr.date).dt.days.to_numpy(float)
        w = 0.5 ** (age / ml.RECENCY_HALF_LIFE_DAYS)
        for name in (only or TARGETS):
            grp = ml.TARGET_GROUPS[name]
            cols = [c for c in base_cols if ml._group_of(c) is None or ml._group_of(c) in grp]
            y, yt = t.loc[tr.index, name].to_numpy(float), t.loc[te.index, name].to_numpy(float)
            ok, okt = ~np.isnan(y), ~np.isnan(yt)
            cont = name in ml.CONTINUOUS
            params = {**ml.REG_PARAMS, "objective": "regression"} if cont else ml.REG_PARAMS
            if okt.sum() < 50:
                continue
            for var, add in [("base", [])] + [(k, v) for k, v in extra_groups.items() if not only or k in only[name]]:
                X = tr[cols + add].to_numpy(float)
                mu = np.mean([lgb.LGBMRegressor(**{**params, "random_state": sd}).fit(X[ok], y[ok], sample_weight=w[ok])
                              .predict(te[cols + add].to_numpy(float)[okt]) for sd in seeds], axis=0)
                rows.append((season, name, var, deviance(yt[okt], mu, cont)))
    return pd.DataFrame(rows, columns=["season", "target", "variant", "err"])


if __name__ == "__main__":
    f = pd.read_pickle(sys.argv[1])
    base = feature_columns(f)
    nn, nu = f[base].notna().sum(), f[base].nunique()
    base = [c for c in base if nu[c] >= 2 and nn[c] >= 100]
    new = candidates(f)
    if len(sys.argv) > 3 and sys.argv[3] == "confirm":
        only = {"ac": ["cruces"], "as": ["cruces"], "hc": ["cruces"], "hoff": ["cruces"], "hs": ["cruces", "cansancio", "dominio"],
                "aoff": ["cansancio"], "hsav": ["cansancio", "once_vs_habitual"], "acards": ["once_vs_habitual"]}
        r = run(f, new, base, seasons=["2021-22", "2022-23", "2026-27"], only=only, seeds=(0, 1, 2))
    else:
        r = run(f, new, base)
    r.to_csv(sys.argv[2], index=False)
    p = r.pivot_table(index=["target", "season"], columns="variant", values="err")
    rel = p.drop(columns="base").div(p.base, axis=0) - 1
    print((rel * 100).round(2).to_string())
    print("\nResumen (media % y nº temporadas que mejora):")
    g = rel.groupby(level=0)
    print(pd.concat({"media%": (g.mean() * 100).round(2), "mejora_en": (g.apply(lambda x: (x < 0).sum()))}, axis=1).to_string())
