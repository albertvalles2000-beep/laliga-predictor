"""Orquestación: entrenar, predecir, mezclar modelos y aprender de los aciertos/fallos."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import config, db
from .dc import DixonColes, markets_from_matrix
from .evaluate import realized
from .features import build_features
from . import bajas, fuerza, learning, picks, recap
from . import markets as mk
from .ml import STATS, MLModels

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


MKT_GRID = np.linspace(0, 1, 21)


def market_implied(df: pd.DataFrame) -> pd.DataFrame:
    """Probabilidades implícitas (sin margen) de las cuotas 'para apostar' (medias pre-cierre)."""
    o = df[["match_id", "bet_h", "bet_d", "bet_a", "bet_o25", "bet_u25"]].copy()
    inv = 1 / o[["bet_h", "bet_d", "bet_a"]]
    s3 = inv.sum(1)
    inv2 = 1 / o[["bet_o25", "bet_u25"]]
    s2 = inv2.sum(1)
    return pd.DataFrame({"match_id": o.match_id, "mH": inv.bet_h / s3, "mD": inv.bet_d / s3, "mA": inv.bet_a / s3,
                         "mO": inv2.bet_o25 / s2}).set_index("match_id")


def learn_market_weights(blend_hist: pd.DataFrame, matches: pd.DataFrame, lookback: int = 1500) -> dict:
    """Peso del modelo frente al mercado (1 = solo modelo, 0 = solo cuotas), que minimiza el
    log-loss en las predicciones ya evaluadas. El mercado es el rival a batir: el sistema
    aprende cuánto de su opinión propia aporta información que las cuotas no tienen."""
    out = {"1X2": 1.0, "OU25": 1.0}
    if blend_hist is None or blend_hist.empty:
        return out
    mk_ = market_implied(matches).dropna()
    played = matches[matches.played].set_index("match_id")
    b = blend_hist[blend_hist.model == "blend"]
    w1 = b[b.market == "1X2"].pivot_table(index="match_id", columns="outcome", values="value")
    w1 = w1.join(mk_, how="inner").join(played[["fthg", "ftag"]], how="inner").tail(lookback)
    if len(w1) > 200:
        res = np.select([w1.fthg > w1.ftag, w1.fthg == w1.ftag], [0, 1], 2)
        P = w1[["H", "D", "A"]].to_numpy(); M = w1[["mH", "mD", "mA"]].to_numpy()
        ll = [-np.log(np.clip((w * P + (1 - w) * M)[np.arange(len(res)), res], 1e-12, 1)).mean() for w in MKT_GRID]
        out["1X2"] = float(MKT_GRID[int(np.argmin(ll))])
    w2 = b[(b.market == "OU25") & (b.outcome == "over")].set_index("match_id")[["value"]]
    w2 = w2.join(mk_, how="inner").join(played[["fthg", "ftag"]], how="inner").tail(lookback)
    if len(w2) > 200:
        y = ((w2.fthg + w2.ftag) > 2.5).to_numpy(float)
        ll = []
        for w in MKT_GRID:
            q = np.clip(w * w2.value.to_numpy() + (1 - w) * w2.mO.to_numpy(), 1e-12, 1 - 1e-12)
            ll.append(-(y * np.log(q) + (1 - y) * np.log(1 - q)).mean())
        out["OU25"] = float(MKT_GRID[int(np.argmin(ll))])
    return out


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
                      ref_date: pd.Timestamp, weights: dict, ml: MLModels | None = None, allow_recent: bool = False):
    """Entrena (si hace falta) y predice `targets_df`. Devuelve (filas, modelo_ml, dc)."""
    if ml is None:
        train = feats[feats.played & (feats.date < ref_date) &
                      (feats.season.str[:4].astype(int) >= config.FIRST_TRAIN_SEASON)]
        from . import cache
        from .ml import TARGET_GROUPS
        k = cache.key("ml-v6", len(train), train.match_id.iloc[-1] if len(train) else "", ref_date.date(),
                      len(train.columns), sorted(TARGET_GROUPS.items()))
        ml = cache.get("ml", k)
        sig = (len(train.columns), str(sorted(TARGET_GROUPS.items())), "ml-v6")
        if ml is None and allow_recent:
            # en vivo: si hay un modelo de hace ≤ 3 días al que le faltan pocos partidos, se reutiliza (el reentreno
            # completo lo hacen las actualizaciones programadas); un resultado más apenas cambia los modelos
            meta = cache.peek("ml-meta") or {}
            if (meta.get("sig") == sig and (ref_date - pd.Timestamp(meta.get("date"))).days <= 3
                    and 0 <= len(train) - meta.get("n", 0) <= 40):
                ml = cache.peek("ml")
        if ml is None:
            ml = MLModels().fit(train, ref_date)
            cache.put("ml", k, ml)
            cache.put("ml-meta", "x", {"sig": sig, "date": str(ref_date), "n": len(train)})
    teams = sorted(set(targets_df.home) | set(targets_df.away))
    dc = DixonColes().fit(matches, ref_date, current_teams=teams)
    # córners de Primera: el modelo mezclado con la fuerza de ataque y defensa de cada equipo (futbol/fuerza.py)
    mlr = fuerza.mezcla(ml.predict(targets_df), targets_df, matches, ref_date)
    rows = blend(dc_predict(dc, targets_df), mlr, weights)
    return rows, ml, dc


def half_fractions(matches: pd.DataFrame, ref: pd.Timestamp) -> tuple[float, float]:
    """Fracción de goles que se marcan en la 1ª parte (local, visitante), últimos 5 años."""
    m = matches[matches.played & (matches.date < ref) & (matches.date >= ref - pd.Timedelta(days=5 * 365))]
    m = m.dropna(subset=["hthg", "htag"])
    if len(m) < 200:
        return 0.44, 0.44
    return float(m.hthg.sum() / m.fthg.sum()), float(m.htag.sum() / m.ftag.sum())


def catalog_rows(rows: pd.DataFrame, target: pd.DataFrame, fh: float, fa: float,
                 use_bajas: bool = False, mkt_w: dict | None = None,
                 auto: dict | None = None) -> tuple[pd.DataFrame, dict]:
    """Catálogo completo (probabilidad cruda) para cada partido de `target`.
    Si hay cuotas, 1X2 y +2,5 se combinan con el mercado según el peso aprendido."""
    piv = rows.pivot_table(index="match_id", columns=["model", "market", "outcome"], values="value")
    mimp = market_implied(target)
    mkt_w = mkt_w or {"1X2": 1.0, "OU25": 1.0}
    out, bajas_used = [], {}
    for r in target.itertuples():
        p = piv.loc[r.match_id]
        g = lambda model, m, o: float(p.get((model, m, o), np.nan))
        lam0 = (g("dc", "EXP", "home_goals"), g("dc", "EXP", "away_goals"))
        pH, pA, pO = g("blend", "1X2", "H"), g("blend", "1X2", "A"), g("blend", "OU25", "over")
        mm = mimp.loc[r.match_id]
        if not np.isnan(mm.mH):
            w = mkt_w["1X2"]
            pH, pA = w * pH + (1 - w) * mm.mH, w * pA + (1 - w) * mm.mA
        if not np.isnan(mm.mO):
            w = mkt_w["OU25"]
            pO = w * pO + (1 - w) * mm.mO
        lh, la, th = mk.fit_rejilla(pH, pA, pO, lam0)
        if use_bajas:
            mh, ma, used = bajas.multipliers(r.home, r.away, r.date, (auto or {}).get(r.match_id))
            lh, la = lh * mh, la * ma
            if used:
                bajas_used[r.match_id] = used
        stats = {}
        for k in STATS:
            mu, al = g("ml", "EXP", k), g("ml", "DISP", k)
            if mu == mu:
                stats[k] = (max(mu, 0.01), al if al == al else 0.0)
        for mkey, oc, pr in mk.match_catalog(lh, la, fh, fa, stats, th):
            out.append((r.match_id, mkey, oc, pr))
        for k, v in (("lh", lh), ("la", la), ("fh", fh), ("fa", fa), ("th", th)):
            out.append((r.match_id, "_PARAM", k, v))
    return pd.DataFrame(out, columns=["match_id", "market", "outcome", "prob_raw"]), bajas_used


MIN_MODEL_WEIGHT = 0.10   # por debajo, el modelo no ha demostrado aportar sobre las cuotas


LADDER: dict = {"last": None}   # no en DataFrame.attrs: pandas lo copiaría en cada operación


def make_picks(cat: pd.DataFrame, matches: pd.DataFrame, rel, lo=2.0, hi=4.0, mkt_w: dict | None = None,
               ladder: bool = False):
    """`ladder`: además deja en LADDER["last"] la escalera de combinadas para el generador del panel."""
    c = picks.enrich(cat, matches, rel)
    safe = picks.safest(c)
    pool = picks.combo_pool(c)
    combo_list = picks.combos(pool, lo, hi)
    rp = picks.rec_por_partido(picks.recomendada(c))   # las combinadas del partido no chocan con su recomendada
    if ladder:
        both = {mid: picks.sgp_both(g, lo, hi, rec=rp.get(mid)) for mid, g in c.groupby("match_id")}
        sgp = {mid: v[0] for mid, v in both.items()}
        names = matches.set_index("match_id")[["home", "away"]]
        pool_n = pool.join(names, on="match_id")
        lad = {"sgp": {mid: v[1] for mid, v in both.items()}, "multi": picks.combo_ladder(pool_n)}
    else:
        sgp = {mid: picks.same_match_combos(g, lo, hi, rec=rp.get(mid)) for mid, g in c.groupby("match_id")}
        lad = None
    mkt_w = mkt_w or {"1X2": 0.0, "OU25": 0.0}
    vals = picks.value_bets(c, matches, lo, hi)
    params = cat[cat.market == "_PARAM"]
    ah = picks.ah_value(params, matches, lo, hi)
    vals = pd.concat([vals, ah], ignore_index=True) if not ah.empty else vals
    # Solo se recomienda "valor" donde el modelo ha demostrado información propia frente al mercado
    if not vals.empty:
        ok = np.where(vals.market == "TOT2.5", mkt_w["OU25"], mkt_w["1X2"]) >= MIN_MODEL_WEIGHT
        vals = vals[ok].reset_index(drop=True)
    LADDER["last"] = lad
    return c, safe, combo_list, vals, sgp


# ----------------------------------------------------------------------------
# Backtest walk-forward
# ----------------------------------------------------------------------------
def backtest(first_season: int = config.FIRST_BACKTEST_SEASON, retrain_every: int = config.ML_RETRAIN_EVERY_WEEKS,
             verbose: bool = True) -> pd.DataFrame:
    matches = db.load_matches()
    feats = build_features(matches)
    feats["week"] = feats.date.dt.to_period("W-MON").dt.start_time
    test = feats[feats.played & (feats.season.str[:4].astype(int) >= first_season)]
    real = realized(matches)
    history = pd.DataFrame({"match_id": pd.Series(dtype=str), "model": pd.Series(dtype=str),
                            "market": pd.Series(dtype=str), "outcome": pd.Series(dtype=str),
                            "value": pd.Series(dtype=float)})
    all_rows, cat_hist, pick_rows, blend_hist = [], [], [], []
    mkt_w = {"1X2": 1.0, "OU25": 1.0}
    ml, last_train_season, weeks_since = None, None, 0
    cal, rel, cal_season = {}, None, None
    weeks = sorted(test.week.unique())
    run_id = f"backtest-{pd.Timestamp.now():%Y%m%d-%H%M%S}"
    for i, wk in enumerate(weeks):
        block = test[test.week == wk]
        start = block.date.min()
        season = block.season.iloc[0]
        if ml is None or season != last_train_season or weeks_since >= retrain_every:
            ml, last_train_season, weeks_since = None, season, 0
        if season != cal_season and cat_hist:
            # al empezar cada temporada, re-aprende calibración y fiabilidad con todo lo anterior
            h = pd.concat(cat_hist, ignore_index=True)
            cal = learning.fit_calibrators(h)
            rel = learning.reliability(h)
            cal_season = season
            mkt_w = learn_market_weights(pd.concat(blend_hist), matches)
        weights = learn_blend_weights(history, real)
        rows, ml, _ = train_and_predict(feats, matches, block, start, weights, ml)
        weeks_since += 1
        rows["created_at"] = start.isoformat()
        all_rows.append(rows)
        history = pd.concat([history, rows[rows.model.isin(["dc", "ml"]) &
                                           rows.market.isin(BLENDED_MARKETS)]], ignore_index=True)
        blend_hist.append(rows[(rows.model == "blend") & rows.market.isin(["1X2", "OU25"])])
        fh, fa = half_fractions(matches, start)
        cat, _ = catalog_rows(rows, block, fh, fa, mkt_w=mkt_w)
        cat = learning.apply_calibration(cat, cal)
        params = cat[cat.market == "_PARAM"]
        cat = learning.settle_catalog(cat[cat.market != "_PARAM"], matches)
        cat["created_at"] = start.isoformat()
        cat_hist.append(cat)
        c, safe, combo_list, vals, sgp = make_picks(pd.concat([cat, params]), matches, rel, mkt_w=mkt_w)
        pr = picks.to_rows(safe, combo_list, vals, sgp, picks.recomendada(c), sgp_prob="prob_modelo")
        pr["created_at"] = start.isoformat()
        pick_rows.append(pr)
        if verbose and (i % 20 == 0 or i == len(weeks) - 1):
            ws = ", ".join(f"{k}: w_dc={v[0]:.2f}" for k, v in weights.items())
            print(f"  [{i + 1}/{len(weeks)}] {wk:%Y-%m-%d} {season}  pesos -> {ws} | calibrados {len(cal)} | "
                  f"modelo/mercado 1X2 {mkt_w['1X2']:.2f} OU {mkt_w['OU25']:.2f}",
                  flush=True)
    out = pd.concat(all_rows, ignore_index=True)
    db.clear_kind("backtest")
    db.save_predictions(out, run_id, "backtest", notes=f"walk-forward desde {first_season}")
    db.save_blend_weights(run_id, learn_blend_weights(history, real))
    catalog = pd.concat(cat_hist, ignore_index=True).assign(kind="backtest", run_id=run_id)
    db.clear_table_kind("catalog", "backtest")
    db.append("catalog", catalog[["match_id", "kind", "run_id", "created_at", "market", "outcome",
                                  "prob_raw", "prob", "result"]])
    allp = pd.concat(pick_rows, ignore_index=True).assign(kind="backtest", run_id=run_id)
    db.clear_table_kind("picks", "backtest")
    allp = recap.settle_picks(allp, matches)
    db.append("picks", allp[["kind", "run_id", "created_at", "ptype", "match_id", "legs", "odds", "prob",
                             "result", "profit"]])
    return out


def replay_backtest(verbose: bool = True) -> pd.DataFrame:
    """Rehace el catálogo, la calibración y las apuestas del backtest con las predicciones ya guardadas, sin volver a
    entrenar los modelos (minutos en vez de hora y media). Para cuando cambia la rejilla o el catálogo y no los
    modelos. Mismo orden y mismas reglas que backtest(): cada semana solo usa lo anterior."""
    matches = db.load_matches()
    pred = db.query("SELECT match_id, model, market, outcome, value, created_at FROM predictions WHERE kind='backtest'")
    if pred.empty:
        raise SystemExit("No hay predicciones del backtest guardadas: hace falta `python -m futbol backtest`.")
    cat_hist, pick_rows, blend_hist = [], [], []
    mkt_w = {"1X2": 1.0, "OU25": 1.0}
    cal, rel, cal_season = {}, None, None
    run_id = f"backtest-replay-{pd.Timestamp.now():%Y%m%d-%H%M%S}"
    weeks = sorted(pred.created_at.unique())
    for i, created in enumerate(weeks):
        rows = pred[pred.created_at == created]
        ids = rows.match_id.unique()
        block = matches[matches.match_id.isin(ids)].sort_values(["date", "match_id"])
        start = pd.Timestamp(created)
        season = block.season.iloc[0]
        if season != cal_season and cat_hist:
            h = pd.concat(cat_hist, ignore_index=True)
            cal = learning.fit_calibrators(h)
            rel = learning.reliability(h)
            cal_season = season
            mkt_w = learn_market_weights(pd.concat(blend_hist), matches)
        blend_hist.append(rows[(rows.model == "blend") & rows.market.isin(["1X2", "OU25"])])
        fh, fa = half_fractions(matches, start)
        cat, _ = catalog_rows(rows, block, fh, fa, mkt_w=mkt_w)
        cat = learning.apply_calibration(cat, cal)
        params = cat[cat.market == "_PARAM"]
        cat = learning.settle_catalog(cat[cat.market != "_PARAM"], matches)
        cat["created_at"] = created
        cat_hist.append(cat)
        c, safe, combo_list, vals, sgp = make_picks(pd.concat([cat, params]), matches, rel, mkt_w=mkt_w)
        pr = picks.to_rows(safe, combo_list, vals, sgp, picks.recomendada(c), sgp_prob="prob_modelo")
        pr["created_at"] = created
        pick_rows.append(pr)
        if verbose and (i % 40 == 0 or i == len(weeks) - 1):
            print(f"  [{i + 1}/{len(weeks)}] {created[:10]} {season} | calibrados {len(cal)} | "
                  f"modelo/mercado 1X2 {mkt_w['1X2']:.2f} OU {mkt_w['OU25']:.2f}", flush=True)
    catalog = pd.concat(cat_hist, ignore_index=True).assign(kind="backtest", run_id=run_id)
    db.clear_table_kind("catalog", "backtest")
    db.append("catalog", catalog[["match_id", "kind", "run_id", "created_at", "market", "outcome",
                                  "prob_raw", "prob", "result"]])
    allp = pd.concat(pick_rows, ignore_index=True).assign(kind="backtest", run_id=run_id)
    allp = recap.settle_picks(allp, matches)
    db.clear_table_kind("picks", "backtest")
    db.append("picks", allp[["kind", "run_id", "created_at", "ptype", "match_id", "legs", "odds", "prob",
                             "result", "profit"]])
    try:
        picks.fit_sgp_calibration()
    except Exception as ex:
        print(f"[aviso] calibración de combinadas: {ex}")
    return allp


def params_from_catalog(cat: pd.DataFrame) -> pd.DataFrame:
    """Reconstruye λ local/visitante (y el empate de la rejilla, th) del catálogo guardado: P(local no marca),
    P(visitante no marca) y P(empate) en crudo (markets.params_de_probs)."""
    z = cat[(cat.market.isin(["L_TOT0.5", "V_TOT0.5"]) & (cat.outcome == "menos"))
            | ((cat.market == "1X2") & (cat.outcome == "X"))]
    w = z.assign(k=z.market + z.outcome).pivot_table(index="match_id", columns="k", values="prob_raw")
    rows = []
    for mid, r in w.iterrows():
        lh, la, th = mk.params_de_probs(r["L_TOT0.5menos"], r["V_TOT0.5menos"], r.get("1X2X"))
        rows += [(mid, "_PARAM", "lh", lh), (mid, "_PARAM", "la", la), (mid, "_PARAM", "th", th)]
    out = pd.DataFrame(rows, columns=["match_id", "market", "outcome", "prob_raw"])
    out["prob"] = out.prob_raw
    return out


def rebuild_backtest_picks(lo: float = 2.0, hi: float = 4.0, verbose: bool = True) -> pd.DataFrame:
    """Regenera las recomendaciones del backtest desde el catálogo guardado (sin re-entrenar).
    La fiabilidad de cada temporada se calcula solo con temporadas anteriores."""
    matches = db.load_matches()
    cat = db.query("SELECT match_id, created_at, market, outcome, prob_raw, prob, result FROM catalog "
                   "WHERE kind='backtest'")
    cat["week"] = pd.to_datetime(cat.created_at).dt.to_period("W-MON").dt.start_time
    season = cat.match_id.str[:7]
    cat["season"] = season
    out, rel, rel_season = [], None, None
    for wk, g in cat.groupby("week", sort=True):
        s_ = g.season.iloc[0]
        if s_ != rel_season:
            past = cat[cat.season < s_]
            rel = learning.reliability(past) if not past.empty else None
            rel_season = s_
        full = pd.concat([g, params_from_catalog(g)], ignore_index=True)
        c_, safe, combo_list, vals, sgp = make_picks(full, matches, rel, lo, hi)
        pr = picks.to_rows(safe, combo_list, vals, sgp, picks.recomendada(c_), sgp_prob="prob_modelo")
        pr["created_at"] = g.created_at.iloc[0]
        out.append(pr)
    allp = pd.concat(out, ignore_index=True).assign(kind="backtest", run_id="backtest-rebuild")
    allp = recap.settle_picks(allp, matches)
    db.clear_table_kind("picks", "backtest")
    db.append("picks", allp[["kind", "run_id", "created_at", "ptype", "match_id", "legs", "odds", "prob",
                             "result", "profit"]])
    try:   # corrección de la probabilidad conjunta de las combinadas del partido con el histórico
        picks.fit_sgp_calibration()
    except Exception as ex:
        print(f"[aviso] calibración de combinadas: {ex}")
    return allp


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


def settled_history() -> pd.DataFrame:
    """Todo el catálogo ya liquidado (backtest + última versión en vivo de cada partido)."""
    h = db.query("SELECT match_id, kind, created_at, market, outcome, prob_raw, prob, result "
                 "FROM catalog WHERE result IS NOT NULL")
    live = recap.pre_kickoff(h[h.kind == "live"], db.load_matches()).sort_values("created_at")
    live = live.drop_duplicates(["match_id", "market", "outcome"], keep="last")
    bt = h[(h.kind == "backtest") & ~h.match_id.isin(set(live.match_id))]
    return pd.concat([bt, live], ignore_index=True)


def _calibracion() -> tuple:
    """Calibradores y acierto histórico por mercado (con todo lo ya liquidado), guardados en la caché local."""
    from . import cache
    nset = db.query("SELECT COUNT(*) n, MAX(created_at) m FROM catalog WHERE result IS NOT NULL").iloc[0]
    kc = cache.key("cal-v1", int(nset.n), nset.m)
    cr = cache.get("calibracion", kc)
    if cr is None:
        hist = settled_history()
        cr = (learning.fit_calibrators(hist) if not hist.empty else {}, learning.reliability(hist) if not hist.empty else None)
        cache.put("calibracion", kc, cr)
    return cr


def con_lo_guardado(res: dict, matches: pd.DataFrame, lo: float = 2.0, hi: float = 4.0) -> dict | None:
    """Pone en `res` (una pasada sin guardar) los números de la última predicción en vivo: probabilidades, marcadores y
    apuestas son los que se emitieron, no los de ahora. Sirve en un contenedor nuevo, donde se ha perdido la instantánea del
    panel (`last_report.pkl` no va al repositorio): el 29/12/2026 el refresco emitió por eso una predicción que nadie había
    pedido. None si no se puede (la última predicción ya se jugó o faltan partidos en `res`). Los mercados de jugador no se
    guardan en el repositorio y salen de la pasada nueva."""
    last = db.query("SELECT run_id FROM runs WHERE kind='live' ORDER BY created_at DESC LIMIT 1")
    if last.empty or not res or res.get("empty"):
        return None
    rid = last.run_id.iloc[0]
    cat = db.query("SELECT match_id, market, outcome, prob_raw, prob FROM catalog WHERE kind='live' AND run_id=?", (rid,))
    cat = cat[~cat.match_id.isin(set(matches[matches.played].match_id))].reset_index(drop=True)
    ids = set(cat.match_id)
    if not ids or not ids <= set(res["target"].match_id):
        return None
    rows = db.query("SELECT match_id, market, outcome, value, model FROM predictions WHERE kind='live' AND run_id=?", (rid,))
    c, safe, combo_list, vals, sgp = make_picks(cat, matches, _calibracion()[1], lo, hi, mkt_w=res["mkt_w"], ladder=True)
    rec = picks.recomendada(c)
    # las apuestas tienen que ser las que se emitieron: si alguna sale distinta, se avisa
    g = db.query("SELECT ptype, match_id, legs FROM picks WHERE kind='live' AND run_id=? AND match_id IS NOT NULL", (rid,))
    leg = lambda js: sorted((l["market"], l["outcome"]) for l in json.loads(js))      # noqa: E731
    nue = picks.to_rows(safe, combo_list, vals, sgp, rec)
    clave = lambda d: sorted((r.ptype, r.match_id, leg(r.legs)) for r in d.itertuples() if r.match_id in ids)      # noqa: E731
    dif = [x for x in clave(g) if x not in clave(nue)]
    if dif:
        print(f"[aviso] {len(dif)} apuestas no salen como se emitieron: {dif[:4]}")
    sel = lambda d: {k: v for k, v in (d or {}).items() if k in ids}      # noqa: E731
    pl = res["players"]
    return {**res, "rows": rows[rows.match_id.isin(ids)].reset_index(drop=True),
            "target": res["target"][res["target"].match_id.isin(ids)], "catalog": c, "safe": safe, "rec": rec,
            "combos": combo_list, "values": vals, "sgp": sgp, "ladder": LADDER["last"], "bajas": sel(res["bajas"]),
            "auto": sel(res["auto"]), "lineups": sel(res["lineups"]), "run_id": rid, "apuestas_distintas": len(dif),
            "players": pl[pl.match_id.isin(ids)].reset_index(drop=True) if len(pl) else pl}


def predict_upcoming(days_ahead: int = 10, today: pd.Timestamp | None = None, store: bool = True,
                     lo: float = 2.0, hi: float = 4.0, hours_ahead: float | None = None,
                     match_filter: str | None = None, lineup_hours: float = 3.0):
    matches = db.load_matches()
    try:   # once confirmado de los partidos inminentes: entra en las variables de jugadores/duelos
        from . import espn
        lineups = espn.confirmed_lineups(matches[~matches.played], hours=6.0 if match_filter else lineup_hours)
    except Exception:
        lineups = {}
    feats = build_features(matches, lineups=lineups)
    real = realized(matches)
    weights = current_weights(real)
    pending = feats[~feats.played].sort_values("date")
    if pending.empty:
        return None
    now = pd.Timestamp.now()
    today = today or now.normalize()
    last_played = matches[matches.played].date.max()
    stale = pending[pending.date < today]
    target = pending[(pending.date >= today) & (pending.date <= today + pd.Timedelta(days=days_ahead))]
    if not target.empty and not match_filter and hours_ahead is None:
        # La jornada entera: con la ventana justa, el partido del lunes de después de un parón se quedaba con la
        # predicción vieja (Betis - Alavés, 24/12/2026). Los aplazados lejos de su jornada siguen fuera.
        jornadas = set(zip(target.season, target.matchday))
        resto = pending[(pending.date > target.date.max()) & (pending.date <= today + pd.Timedelta(days=days_ahead + 4))]
        dentro = [j in jornadas for j in zip(resto.season, resto.matchday)]
        if any(dentro):
            target = pd.concat([target, resto[dentro]])
    ko_all = recap.kickoff_utc(target)
    target = target[~(ko_all < pd.Timestamp.now(tz="UTC")).to_numpy()]      # excluye partidos ya empezados
    if match_filter:              # un partido concreto (botón "prepartido" del panel)
        q = match_filter.lower()
        sel = (target.match_id.str.lower() == q) | target.home.str.lower().str.contains(q, regex=False) | \
            target.away.str.lower().str.contains(q, regex=False)
        target = target[sel].head(1)
        if target.empty:
            return {"target": target, "empty": True}
    if hours_ahead is not None:   # modo pre-partido: solo lo que empieza en las próximas horas
        ko = target.date + pd.to_timedelta(target.time.fillna("21:00").astype(str) + ":00")
        target = target[(ko >= now - pd.Timedelta(hours=1)) & (ko <= now + pd.Timedelta(hours=hours_ahead))]
        if target.empty:
            return {"target": target, "empty": True}
    if target.empty:
        target = pending[pending.matchday == pending.matchday.min()]
    ref = min(target.date.min(), today)
    rows, ml, dc = train_and_predict(feats, matches, target, ref, weights, allow_recent=True)
    from . import cache
    cal, rel = _calibracion()
    fh, fa = half_fractions(matches, ref)
    bh = db.load_predictions()
    bh = bh[(bh.model == "blend") & bh.market.isin(["1X2", "OU25"])].sort_values("created_at") \
        .drop_duplicates(["match_id", "market", "outcome"], keep="last")
    mkt_w = learn_market_weights(bh, matches)
    auto, lineup_status = {}, {}
    # Once confirmado desde ESPN: en el prepartido y, en cualquier predicción, para los partidos que
    # empiezan en las próximas 3 h (así ninguna versión posterior pierde el ajuste por alineaciones).
    try:
        from . import espn
        ko = recap.kickoff_utc(target)
        now_utc = pd.Timestamp.now(tz="UTC")
        season_start = matches[matches.season == matches.season.max()].date.min()
        for (r, k) in zip(target.itertuples(), ko):
            soon = k is not pd.NaT and now_utc - pd.Timedelta(hours=1) <= k <= now_utc + pd.Timedelta(hours=3)
            if match_filter or hours_ahead is not None or soon:
                b, st = espn.auto_bajas(r.home, r.away, k.tz_convert(None) if k is not pd.NaT else r.date, season_start)
                auto[r.match_id], lineup_status[r.match_id] = b, st
    except Exception as ex:
        lineup_status = {mid: f"ESPN no disponible ({ex})" for mid in target.match_id}
    # Sanciones automáticas (ciclo de amarillas o roja en el último partido): solo en el primer partido
    # pendiente de cada equipo y si aún no hay once confirmado (el once ya refleja la ausencia).
    try:
        from . import sanciones
        st_s, seen_t = sanciones.status(matches), set()
        confirmed = {mid for mid, st in lineup_status.items() if st == "once confirmado"}   # el once ya refleja las ausencias
        for r in target.sort_values("date").itertuples():
            for t in (r.home, r.away):
                if t in seen_t:
                    continue
                seen_t.add(t)
                if r.match_id not in confirmed:
                    auto[r.match_id] = auto.get(r.match_id, []) + sanciones.as_bajas(t, st_s)
    except Exception as ex:
        print(f"[sanciones] no disponibles: {ex}")
    cat, bajas_used = catalog_rows(rows, target, fh, fa, use_bajas=True, mkt_w=mkt_w, auto=auto)
    params = cat[cat.market == "_PARAM"]
    cat = pd.concat([learning.apply_calibration(cat[cat.market != "_PARAM"], cal),
                     params.assign(prob=params.prob_raw)], ignore_index=True)
    c, safe, combo_list, vals, sgp = make_picks(cat, matches, rel, lo, hi, mkt_w=mkt_w, ladder=True)
    rec = picks.recomendada(c)
    # mercados de jugador (tarjeta, gol, tiro a puerta) para los titulares (confirmados o probables)
    player_tbl = pd.DataFrame()
    try:
        from . import player_markets as pmk
        from .features import LAST
        PR = LAST.get("player_rows")
        if PR is not None and not PR.empty:
            hist = PR[PR.minutes.notna()] if "minutes" in PR else PR.iloc[0:0]
            hist = hist.merge(matches[["match_id", "season"]], on="match_id")
            kp = cache.key("pm-v2", len(hist), hist.match_id.iloc[-1] if len(hist) else "")
            PM = cache.get("player_markets", kp)
            if PM is None:
                PM = pmk.train_live(pmk.assemble(hist, feats), hist.season)
                cache.put("player_markets", kp, PM)
            up = PR[PR.match_id.isin(set(target.match_id))]
            if not up.empty:
                player_tbl = pmk.predict_calibrated(PM, pmk.assemble(up, feats))
    except Exception as ex:
        print(f"[aviso] mercados de jugador no disponibles: {ex}")
    run_id = f"live-{now:%Y%m%d-%H%M%S}"
    created = pd.Timestamp.now(tz="UTC").isoformat()
    if store:
        db.save_predictions(rows, run_id, "live", notes=f"datos hasta {last_played:%Y-%m-%d}")
        db.save_blend_weights(run_id, weights)
        db.append("catalog", cat[cat.market != "_PARAM"].assign(kind="live", run_id=run_id, created_at=created,
                                                                result=None)[
            ["match_id", "kind", "run_id", "created_at", "market", "outcome", "prob_raw", "prob", "result"]])
        pr = picks.to_rows(safe, combo_list, vals, sgp, rec).assign(kind="live", run_id=run_id, created_at=created,
                                                          result=None, profit=np.nan)
        db.append("picks", pr[["kind", "run_id", "created_at", "ptype", "match_id", "legs", "odds", "prob",
                               "result", "profit"]])
        db.execute_many("INSERT INTO calibrators VALUES (?,?,?,?,?,?)",
                        [(run_id, k, a, b, n, created) for k, (a, b, n) in cal.items()])
        jp = pd.DataFrame()
        if not player_tbl.empty:
            jp = player_tbl.melt(id_vars=["match_id", "player_id", "jugador", "side"], value_vars=[c for c in player_tbl.columns if c in __import__("futbol.player_markets", fromlist=["MARKETS"]).MARKETS],
                                 var_name="market", value_name="prob").rename(columns={"side": "team_side"})
            jp = jp.assign(kind="live", run_id=run_id, created_at=created, result=None)
            db.append("player_preds", jp[["kind", "run_id", "created_at", "match_id", "player_id", "jugador", "team_side",
                                          "market", "prob", "result"]])
        # sello SHA-256 de lo emitido (se sube a GitHub con la memoria: fecha externa verificable)
        from . import seal
        seal.seal(run_id, created, cat[cat.market != "_PARAM"], pr, jp)
    return {"rows": rows, "target": target, "weights": weights, "dc": dc, "ml": ml, "catalog": c,
            "safe": safe, "rec": rec, "combos": combo_list, "values": vals, "sgp": sgp, "ladder": LADDER["last"], "cal": cal, "bajas": bajas_used, "auto": auto, "mkt_w": mkt_w,
            "lineups": lineup_status, "players": player_tbl,
            "last_played": last_played, "stale_count": len(stale), "run_id": run_id, "feats": feats,
            "range": (lo, hi)}


def simulate_season(n_sims: int = 10000, seed: int = 0, antes_de=None) -> pd.DataFrame:
    """Monte Carlo de lo que queda de temporada con Dixon-Coles: probabilidad de
    campeón, Champions (top 4), Europa (top 6/7) y descenso.

    Con `antes_de` (una fecha) se hace como se habría hecho entonces: solo cuenta lo jugado antes de esa fecha y el
    modelo se ajusta con eso (la evolución de «Cómo puede acabar la liga», c6 del 18/12/2026)."""
    matches = db.load_matches()
    season = matches.season.max()
    if antes_de is not None:
        _ad = pd.Timestamp(antes_de)
        matches = matches.assign(played=matches.played.astype(bool) & (pd.to_datetime(matches.date) < _ad))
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
    rem = s[~s.played][["home", "away"]]
    # La base solo trae el calendario que ya se conoce (en Segunda, las dos próximas jornadas): los cruces de ida y
    # vuelta que faltan se añaden para simular la temporada entera (cada equipo recibe una vez a cada rival).
    hay = set(zip(s.home, s.away))
    falta = [(h, a_) for h in teams for a_ in teams if h != a_ and (h, a_) not in hay]
    if falta:
        rem = pd.concat([rem, pd.DataFrame(falta, columns=["home", "away"])], ignore_index=True)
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
    # Plazas de ascenso y de playoff: los filiales no pueden subir, así que se cuentan solo los equipos que sí pueden
    # (si el Sanse acaba 2.º, el ascenso directo es para el 3.º). La posición en la tabla (campeón, descenso) no cambia.
    el = np.array([not (config.SEGUNDA and config.es_filial(t)) for t in teams])
    epos = np.empty_like(order)
    epos[rows_, order] = np.where(el[order], np.cumsum(el[order], axis=1), 10 ** 6)
    return pd.DataFrame({
        "equipo": teams, "puntos_actuales": pts.astype(int), "puntos_esperados": P.mean(0).round(1),
        "campeon": (pos == 1).mean(0), "top4": (pos <= 4).mean(0), "top6": (pos <= 6).mean(0),
        "zona1": (epos <= config.ZONES[0] + 1).mean(0), "zona2": (epos <= config.ZONES[1] + 1).mean(0),
        "descenso": (pos > n - config.ZONES[2]).mean(0), "posicion_media": pos.mean(0).round(1),
    }).sort_values("puntos_esperados", ascending=False).reset_index(drop=True)
