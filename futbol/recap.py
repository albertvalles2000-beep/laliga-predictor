"""Recap: qué se acertó y qué no, y qué se aprende de ello.

Tras cada jornada:
  1. Liquida todas las selecciones del catálogo predichas (win / lose / void).
  2. Liquida las recomendaciones (seguros, combinadas, valor) y calcula beneficio por unidad.
  3. Resume: aciertos esperados vs reales, beneficio, mayores sorpresas y mercados que han
     fallado más de lo previsto. Esas liquidaciones alimentan la calibración de la siguiente
     predicción, que es como el sistema aprende.
Solo cuenta la última versión emitida ANTES del inicio de cada partido.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import db
from . import markets as mk

# ---------------------------------------------------------------------------- la recomendación de cada partido
# Como mucho dos por partido (desde el 1 de diciembre de 2026):
#   «la recomendada»: simple de mercado principal con cuota 1,50-1,80, la más probable (ptype «recomendada»).
#     Backtest 2015-26 (4.117 partidos): 60,2 % previsto, 61,2 % real, cuota media 1,59.
#   «con más cuota»: la combinada conservadora del partido, cuota 2,00-2,50 (ptype «partido2»).
#     Backtest 2015-26 (4.315 partidos): 44,0 % previsto, 46,2 % real, cuota media 2,04.
# Lo demás son estimaciones: se enseñan, pero no son la recomendación ni cuentan en el balance.
REC_DESDE = "2026-12-01"
REC_TIPOS = ("recomendada", "partido2")
REC_NOMBRE = {"recomendada": "La recomendada", "partido2": "Con más cuota"}


def es_recomendada(P: pd.DataFrame, desde: str | None = None) -> pd.Series:
    """Qué apuestas guardadas eran la recomendación del partido. `desde`: en vivo, solo cuentan las publicadas con
    este criterio (antes se recomendaban otras cosas)."""
    if P is None or P.empty:
        return pd.Series(False, index=getattr(P, "index", None), dtype=bool)
    mask = P.ptype.isin(REC_TIPOS)
    if desde and "created_at" in P:
        mask &= P.created_at.astype(str) >= desde
    return mask



def rec_balance(matches: pd.DataFrame, md: int | None = None) -> dict:
    """Aciertos de las apuestas recomendadas, para la portada: en vivo (publicadas antes del partido, desde REC_DESDE)
    y en la prueba con temporadas pasadas, por tipo."""
    out = {"vivo": {"n": 0, "w": 0}, "prueba": {}}
    lv = valid_live_picks(matches)
    if not lv.empty:
        d = lv[es_recomendada(lv, REC_DESDE) & lv.result.isin(["win", "lose"])]
        out["vivo"] = {"n": int(len(d)), "w": int((d.result == "win").sum())}
        jor = pd.to_numeric(matches.set_index("match_id").matchday, errors="coerce")
        dj = d.assign(md=d.match_id.map(jor)).dropna(subset=["md"])
        if md is not None:   # la jornada en curso o, si aún no tiene ninguna resuelta, la anterior (un adelantado suelto
            dj = dj[dj.md <= md]   # de una jornada futura no cuenta como «la última»)
        if not dj.empty:
            j = int(dj.md.max())
            g = dj[dj.md == j]
            season = matches[matches.played].season.max()
            pend = int(((matches.season == season) & (pd.to_numeric(matches.matchday, errors="coerce") == j) & ~matches.played).sum())
            out["jornada"] = {"md": j, "n": int(len(g)), "w": int((g.result == "win").sum()), "pend": pend}
    bt = db.query("SELECT ptype, result FROM picks WHERE kind='backtest' AND result IN ('win','lose') AND ptype IN ('recomendada', 'partido2')")
    for t, g in bt.groupby("ptype"):
        out["prueba"][t] = {"n": int(len(g)), "w": int((g.result == "win").sum())}
    return out


def kickoff_utc(matches: pd.DataFrame) -> pd.Series:
    """Hora de inicio en UTC (football-data publica horas del Reino Unido)."""
    t = matches.time.fillna("21:00").astype(str).str.slice(0, 5)
    local = pd.to_datetime(matches.date.dt.strftime("%Y-%m-%d") + " " + t, errors="coerce")
    return local.dt.tz_localize("Europe/London", ambiguous="NaT", nonexistent="shift_forward").dt.tz_convert("UTC")


def pre_kickoff(df: pd.DataFrame, matches: pd.DataFrame) -> pd.DataFrame:
    """Solo filas emitidas ANTES del inicio de su partido (las demás no cuentan ni enseñan)."""
    ko = dict(zip(matches.match_id, kickoff_utc(matches)))
    created = pd.to_datetime(df.created_at, utc=True, format="mixed")
    k = pd.to_datetime(df.match_id.map(ko), utc=True)
    return df[(created < k).to_numpy()]


def _settle_leg(leg: dict, info: pd.DataFrame, cache: dict):
    """Devuelve (estado, beneficio_si_sencilla) para una pata."""
    mid = leg["match_id"]
    if mid not in info.index:
        return None, None
    r = info.loc[mid]
    if not r.played:
        return None, None
    if leg["market"] == "AH":
        from .picks import settle_ah
        pr = settle_ah(leg["outcome"], r, leg["odds"])
        if pr is None:
            return None, None
        return ("win" if pr > 0 else "void" if pr == 0 else "lose"), pr
    if mid not in cache:
        cache[mid] = mk.actual_values(r)
    res = mk.settle(leg["market"], leg["outcome"], cache[mid])
    if res is None:
        return None, None
    return res, (leg["odds"] - 1 if res == "win" else 0.0 if res == "void" else -1.0)


def settle_picks(p: pd.DataFrame, matches: pd.DataFrame) -> pd.DataFrame:
    info = matches.set_index("match_id")
    cache: dict = {}
    res, prof = [], []
    for r in p.itertuples():
        legs = json.loads(r.legs)
        states = [_settle_leg(l, info, cache) for l in legs]
        if len(legs) == 1:
            st, pr = states[0]
            res.append(st)
            prof.append(pr if pr is not None else np.nan)
            continue
        sts = [s for s, _ in states]
        if "lose" in sts:
            res.append("lose"); prof.append(-1.0)
        elif any(s is None for s in sts):
            res.append(None); prof.append(np.nan)
        elif all(s == "void" for s in sts):
            res.append("void"); prof.append(0.0)
        else:
            if str(r.ptype).startswith("partido") and all(s_ == "win" for s_ in sts):
                odds = r.odds          # mismo partido: cuota de la combinada (las patas están correlacionadas)
            else:
                odds = np.prod([l["odds"] for l, (s, _) in zip(legs, states) if s == "win"])
            res.append("win"); prof.append(float(odds - 1))
    return p.assign(result=res, profit=prof)


# ----------------------------------------------------------------------------
# Liquidación de lo pendiente en la base de datos (predicciones en vivo)
# ----------------------------------------------------------------------------
def settle_pending(matches: pd.DataFrame) -> tuple[int, int]:
    from .learning import settle_match
    played = set(matches[matches.played].match_id)
    pend = db.query("SELECT DISTINCT match_id FROM catalog WHERE kind='live' AND result IS NULL")
    ids = [m for m in pend.match_id if m in played]
    rows = {r.match_id: r for r in matches[matches.match_id.isin(ids)].itertuples()}
    upd = []
    for mid in ids:
        for (mkey, oc), r in settle_match(rows[mid]).items():
            upd.append((r, mid, mkey, oc))
    if upd:
        db.execute_many("UPDATE catalog SET result=? WHERE kind='live' AND match_id=? AND market=? AND outcome=?", upd)
    # mercados de jugador: tarjeta / gol / tiro a puerta (anulada si no jugó)
    jp = db.query("SELECT rowid AS rid, match_id, player_id, market FROM player_preds WHERE kind='live' AND result IS NULL")
    pst = db.load_table("player_stats")
    if not jp.empty and pst is not None:
        jp = jp[jp.match_id.isin(played)]
        st = pst.assign(player_id=pst.player_id.astype(str)).set_index(["match_id", "player_id"])
        upd_j = []
        for r in jp.itertuples():
            k = (r.match_id, str(r.player_id))
            if k not in st.index:
                if r.match_id in set(pst.match_id):
                    upd_j.append(("void", int(r.rid)))
                continue
            x = st.loc[k]
            x = x.iloc[0] if isinstance(x, pd.DataFrame) else x
            from .player_markets import HIT
            if r.market not in HIT:
                continue
            hit = HIT[r.market](x)
            upd_j.append(("win" if hit else "lose", int(r.rid)))
        if upd_j:
            db.execute_many("UPDATE player_preds SET result=? WHERE rowid=?", upd_j)
    pp = db.query("SELECT rowid AS rid, * FROM picks WHERE kind='live' AND result IS NULL")
    n_p = 0
    if not pp.empty:
        s = settle_picks(pp, matches)
        s = s[s.result.notna()]
        db.execute_many("UPDATE picks SET result=?, profit=? WHERE rowid=?",
                        [(r.result, float(r.profit), int(r.rid)) for r in s.itertuples()])
        n_p = len(s)
    return len(ids), n_p


def valid_live_picks(matches: pd.DataFrame) -> pd.DataFrame:
    """Recomendaciones en vivo emitidas antes del inicio de TODOS sus partidos (última versión)."""
    p = db.query("SELECT rowid AS rid, * FROM picks WHERE kind='live'")
    if p.empty:
        return p
    ko = dict(zip(matches.match_id, kickoff_utc(matches)))
    created = pd.to_datetime(p.created_at, utc=True)
    first_ko = p.legs.map(lambda s: min((ko.get(l["match_id"]) for l in json.loads(s)
                                         if ko.get(l["match_id"]) is not pd.NaT), default=pd.NaT))
    p = p[(created < pd.to_datetime(first_ko, utc=True))].copy()
    # «recomendada» (la simple de cada partido) también es de un solo partido: sin ella no salía en ningún balance
    singles = p[p.ptype.isin(["recomendada", "seguro", "valor"]) | p.ptype.str.startswith("partido")]
    last_run = singles.groupby("match_id").run_id.transform("max")
    singles = singles[singles.run_id == last_run]
    comb = p[p.ptype.str.startswith("combinada")].copy()
    comb["first_ko"] = first_ko[comb.index]
    last_c = comb.groupby("first_ko").run_id.transform("max")
    comb = comb[comb.run_id == last_c].drop(columns="first_ko")
    return pd.concat([singles, comb], ignore_index=True)


# ----------------------------------------------------------------------------
# Resumen
# ----------------------------------------------------------------------------
def summarize(p: pd.DataFrame) -> pd.DataFrame:
    """Aciertos y beneficio por tipo de recomendación."""
    p = p[p.result.notna() & (p.result != "void")].copy()
    if p.empty:
        return pd.DataFrame()
    p["kind_"] = np.where(p.ptype.str.startswith("combinada"), "combinada",
                          np.where(p.ptype.str.startswith("partido"), "combinada_partido", p.ptype))
    p["win"] = (p.result == "win").astype(float)
    g = p.groupby("kind_").agg(apuestas=("win", "size"), aciertos=("win", "sum"), esperado=("prob", "mean"),
                               cuota_media=("odds", "mean"), beneficio=("profit", "sum"))
    g["acierto"] = g.aciertos / g.apuestas
    g["roi"] = g.beneficio / g.apuestas
    return g.reset_index().rename(columns={"kind_": "tipo"})


def match_recap(match_ids: list[str], matches: pd.DataFrame, kind: str = "live") -> list[dict]:
    """Detalle por partido: predicción vs realidad y recomendaciones acertadas/falladas."""
    if not match_ids:
        return []
    ph = ",".join("?" * len(match_ids))
    cat = db.query(f"SELECT * FROM catalog WHERE kind=? AND match_id IN ({ph})", (kind, *match_ids))
    if kind == "live":
        cat = pre_kickoff(cat, matches)
    cat = cat.sort_values("created_at").drop_duplicates(["match_id", "market", "outcome"], keep="last")
    p = valid_live_picks(matches) if kind == "live" else db.query("SELECT * FROM picks WHERE kind=?", (kind,))
    info = matches.set_index("match_id")
    out = []
    for mid in match_ids:
        r = info.loc[mid]
        c = cat[cat.match_id == mid]
        if c.empty or not r.played:
            continue
        d = {(a, b): v for a, b, v in zip(c.market, c.outcome, c.prob)}
        res = {(a, b): v for a, b, v in zip(c.market, c.outcome, c.result)}
        winner = "1" if r.fthg > r.ftag else "X" if r.fthg == r.ftag else "2"
        # «otro» agrupa todos los marcadores raros: no es un marcador que se pueda nombrar
        scores = sorted([(o, v) for (m, o), v in d.items() if m == "MARCADOR" and o != "otro"], key=lambda x: -x[1])
        # Las 10 selecciones más probables predichas: ¿cuántas se cumplieron?
        top = c[(c.prob >= 0.6) & (c.prob <= 0.95)].sort_values("prob", ascending=False)
        settled = top[top.result.isin(["win", "lose"])]
        surprise = c[c.result == "win"].nsmallest(3, "prob")
        legs = []
        rec_ = es_recomendada(p, REC_DESDE if kind == "live" else None) if not p.empty else pd.Series(dtype=bool)
        for q in p.itertuples():
            for l in json.loads(q.legs):
                if l["match_id"] == mid:
                    st = mk.settle(l["market"], l["outcome"], mk.actual_values(r)) if l["market"] != "AH" else q.result
                    legs.append({"tipo": "combinada" if q.ptype.startswith("combinada") else q.ptype,
                                 "seleccion": mk.label(l["market"], l["outcome"]) if l["market"] != "AH"
                                 else f"Hándicap asiático {l['outcome']}",
                                 "prob": l["prob"], "cuota": l["odds"], "resultado": st,
                                 "recomendada": bool(rec_.get(q.Index, False))})
        out.append({
            "match_id": mid, "fecha": r.date.strftime("%d/%m"), "local": r.home, "visitante": r.away,
            "marcador": f"{int(r.fthg)}-{int(r.ftag)}",
            "prob_resultado": d.get(("1X2", winner), np.nan),
            "pred_1x2": [d.get(("1X2", k), np.nan) for k in ("1", "X", "2")],
            "marcador_mas_probable": scores[0][0] if scores else "",
            "prob_marcador_real": d.get(("MARCADOR", f"{int(r.fthg)}-{int(r.ftag)}"), np.nan),
            "seguros_cumplidos": int((settled.result == "win").sum()), "seguros_total": int(len(settled)),
            "seguros_esperado": float(settled.prob.sum()),
            "sorpresas": [mk.label(a, b) + f" ({100 * v:.0f}%)" for a, b, v in
                          zip(surprise.market, surprise.outcome, surprise.prob)],
            "recomendaciones": legs,
        })
    return out


def group_performance(hist: pd.DataFrame) -> pd.DataFrame:
    """Brier y acierto por grupo de mercados (resultado, goles, córners, tarjetas...)."""
    h = hist[hist.result.isin(["win", "lose"])].copy()
    if h.empty:
        return pd.DataFrame()
    h["grupo"] = h.market.map(lambda k: mk.BY_KEY[k].group if k in mk.BY_KEY else "?")
    h["win"] = (h.result == "win").astype(float)
    h["sq"] = (h.prob - h.win) ** 2
    h["hit_fav"] = ((h.prob >= 0.5) == (h.win == 1)).astype(float)
    g = h.groupby("grupo").agg(selecciones=("win", "size"), prob_media=("prob", "mean"), real=("win", "mean"),
                               brier=("sq", "mean"))
    return g.reset_index()


def drift_markets(hist: pd.DataFrame, min_n: int = 30) -> pd.DataFrame:
    """Mercados donde la realidad se aleja más de lo predicho (candidatos a corregir)."""
    h = hist[hist.result.isin(["win", "lose"])].copy()
    h["win"] = (h.result == "win").astype(float)
    g = h.groupby(["market", "outcome"]).agg(n=("win", "size"), pred=("prob", "mean"), real=("win", "mean"))
    g = g[g.n >= min_n]
    g["desvio"] = g.real - g.pred
    g = g.reindex(g.desvio.abs().sort_values(ascending=False).index).head(8).reset_index()
    g["seleccion"] = [mk.label(a, b) for a, b in zip(g.market, g.outcome)]
    return g


def save_recap(title: str, payload: dict) -> None:
    db.execute_many("INSERT INTO recaps VALUES (?,?,?)",
                    [(pd.Timestamp.now(tz="UTC").isoformat(), title, json.dumps(payload, ensure_ascii=False,
                                                                                default=float))])
