"""Archivo de partidos jugados para el panel: buscador y ficha «qué esperábamos y qué pasó».

Para cada partido jugado desde 2015-16 guarda, en un JSON por temporada (reports/archivo/<temporada>.json,
que el panel carga solo al abrir un partido):
  - resultado, descanso y estadística real (tiros, a puerta, córners, tarjetas, faltas, posesión);
  - el pronóstico emitido ANTES del partido: 1X2, goles esperados y estadística esperada;
  - las ~312 selecciones del catálogo con su probabilidad y si se cumplieron.
Partidos de la era «en vivo»: la última predicción en vivo previa al inicio. Anteriores: el backtest
walk-forward (solo con lo que se sabía antes de cada partido).
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import config, db
from . import markets as mk

OUT = config.REPORTS_DIR / "archivo"
PRON = config.DATA_DIR / "archivo_pron.json"
EXP_KEYS = ["hs", "as", "hst", "ast", "hc", "ac", "hcards", "acards", "fouls", "hoff", "aoff", "hsav", "asav", "hposs"]
RES = {"win": 1, "lose": 0, "void": 2}


def labels() -> tuple[list[list], dict]:
    sel, idx = [], {}
    for m in mk.CATALOG:
        for o, *_ in m.outcomes:
            idx[(m.key, o)] = len(sel)
            sel.append([mk.label(m.key, o), m.group])
    return sel, idx


def _num(v, nd=None):
    if v is None or (isinstance(v, float) and np.isnan(v)) or pd.isna(v):
        return None
    return round(float(v), nd) if nd is not None else int(float(v))


def _live_catalog(matches: pd.DataFrame) -> pd.DataFrame:
    from .recap import pre_kickoff
    c = db.query("SELECT match_id, run_id, created_at, market, outcome, prob, prob_raw, result FROM catalog "
                 "WHERE kind='live' AND result IS NOT NULL")
    if c.empty:
        return c
    c = pre_kickoff(c, matches)
    last = c.groupby("match_id").run_id.transform("max")
    return c[c.run_id == last]


def _exp(kind: str, ids: list[str], matches: pd.DataFrame) -> dict:
    if not ids:
        return {}
    q = ",".join("?" * len(ids))
    model = "blend"
    pe = db.query(f"SELECT match_id, run_id, created_at, market, outcome, value FROM predictions WHERE kind=? AND model=? "
                  f"AND market IN ('EXP', 'DISP') AND match_id IN ({q})", (kind, model, *ids))
    if (pe.empty or not (pe.market == "DISP").any()) and kind == "live":
        pe2 = db.query(f"SELECT match_id, run_id, created_at, market, outcome, value FROM predictions WHERE kind=? AND model='ml' "
                       f"AND market IN ('EXP', 'DISP') AND match_id IN ({q})", (kind, *ids))
        pe = pd.concat([pe, pe2[~pe2.set_index(['match_id', 'market', 'outcome']).index.isin(
            pe.set_index(['match_id', 'market', 'outcome']).index)]], ignore_index=True) if not pe.empty else pe2
    if pe.empty:
        return {}
    if kind == "live":
        from .recap import pre_kickoff
        pe = pre_kickoff(pe, matches)
        pe = pe[pe.run_id == pe.groupby("match_id").run_id.transform("max")]
    return {mid: {"EXP": dict(zip(g[g.market == "EXP"].outcome, g[g.market == "EXP"].value)),
                  "DISP": dict(zip(g[g.market == "DISP"].outcome, g[g.market == "DISP"].value))}
            for mid, g in pe.groupby("match_id")}


def build(seasons: list[str] | None = None, verbose: bool = True) -> dict:
    from . import videos
    """Escribe el índice y los JSON de las temporadas indicadas (todas si None). Devuelve el índice."""
    OUT.mkdir(parents=True, exist_ok=True)
    sel, idx = labels()
    matches = db.load_matches()
    played = matches[matches.played & (matches.season.str[:4].astype(int) >= config.FIRST_BACKTEST_SEASON)].copy()
    tb = db.load_table("team_box")
    poss = {}
    if tb is not None and not tb.empty:
        for mid, g in tb.groupby("match_id"):
            s = dict(zip(g.side, g.possessionPct))
            pr = [_num(s.get("home"), 1), _num(s.get("away"), 1)]
            if all(x is not None and x > 0 for x in pr):   # ESPN deja la caja vacía (posesión 0) en unos 45 partidos: sin dato
                poss[mid] = pr
    live = _live_catalog(matches)
    # El orden de esta lista no puede cambiar: los ficheros de las temporadas ya subidas la citan por posición. Va en el
    # repositorio porque `reports/` se pierde con el contenedor (29/12/2026: rehecha en otro orden, habría descolocado once temporadas)
    pn_path = PRON
    pn = json.loads(pn_path.read_text(encoding="utf-8")) if pn_path.exists() else []
    pn_idx = {k: i for i, k in enumerate(pn)}
    live_ids = set(live.match_id) if not live.empty else set()
    todo = sorted(played.season.unique()) if seasons is None else seasons
    for season in todo:
        ms = played[played.season == season]
        if ms.empty:
            continue
        ids = list(ms.match_id)
        q = ",".join("?" * len(ids))
        bt = db.query(f"SELECT match_id, market, outcome, prob, prob_raw, result FROM catalog WHERE kind='backtest' "
                      f"AND match_id IN ({q})", tuple(ids))
        cat = pd.concat([bt[~bt.match_id.isin(live_ids)],
                         live[live.match_id.isin(ids)].drop(columns=["run_id", "created_at"])], ignore_index=True)
        exp = {**_exp("backtest", [i for i in ids if i not in live_ids], matches),
               **_exp("live", [i for i in ids if i in live_ids], matches)}
        by = {mid: g for mid, g in cat.groupby("match_id")}
        out = {}
        for r in ms.itertuples():
            g = by.get(r.match_id)
            if g is None:
                continue
            d = {(a, b): (p, pr, res) for a, b, p, pr, res in zip(g.market, g.outcome, g.prob, g.prob_raw, g.result)}
            p1 = [_num(d.get(("1X2", o), (np.nan,))[0], 3) for o in ("1", "X", "2")]
            lam = [_num(-np.log(max(d[(k, "menos")][1], 1e-9)), 2) if (k, "menos") in d else None
                   for k in ("L_TOT0.5", "V_TOT0.5")]
            ed = exp.get(r.match_id, {"EXP": {}, "DISP": {}})
            e, disp = ed["EXP"], ed["DISP"]
            rows = []
            for (a, b), (p, _, res) in d.items():
                i = idx.get((a, b))
                if i is not None and res in RES and p == p:
                    rows.append([i, int(round(100 * p)), RES[res]])
            rows.sort(key=lambda x: x[0])
            cards = lambda y, rr: None if pd.isna(y) else int(y) + (0 if pd.isna(rr) else int(rr))
            # pronósticos resumidos: un rango por estadística y la opción más probable de cada mercado
            pq = []
            try:
                stats = {k: (e[k], disp.get(k, 0.0)) for k in EXP_KEYS if k in e}
                real = {"_gh": r.fthg, "_ga": r.ftag, "hs": r.hs, "as": r.as_, "hst": r.hst, "ast": r.ast, "hc": r.hc,
                        "ac": r.ac, "hcards": cards(r.hy, r.hr), "acards": cards(r.ay, r.ar),
                        "fouls": None if pd.isna(r.hf) or pd.isna(r.af) else r.hf + r.af,
                        **{k: (None if pd.isna(getattr(r, k, np.nan)) else (round(float(getattr(r, k))) if k == "hposs" else getattr(r, k)))
                           for k in ("hoff", "aoff", "hsav", "asav", "hposs")}}
                probs = {k: v[0] for k, v in d.items()}
                resd = {k: v[2] for k, v in d.items()}
                for x in mk.predictions_summary(probs, resd, lam[0] or np.nan, lam[1] or np.nan, stats, real):
                    key = f"{x['grupo']}|{x['nombre']}|{x['tipo']}"
                    if key not in pn_idx:
                        pn_idx[key] = len(pn)
                        pn.append(key)
                    h = 2 if x["hit"] is None else int(bool(x["hit"]))
                    row_ = [pn_idx[key], x["texto"], int(round(100 * x["prob"])), h]
                    if x["tipo"] == "rango":
                        row_ += [x["moda"], x["lo50"], x["hi50"], x["real"]]
                    pq.append(row_)
            except Exception:
                pq = []
            out[r.match_id] = {
                "src": "live" if r.match_id in live_ids else "backtest",
                "s": [_num(r.fthg), _num(r.ftag), _num(r.hthg), _num(r.htag)],
                "st": [_num(r.hs), _num(r.as_), _num(r.hst), _num(r.ast), _num(r.hc), _num(r.ac),
                       cards(r.hy, r.hr), cards(r.ay, r.ar), _num(r.hf), _num(r.af)],
                "pos": poss.get(r.match_id), "p": p1, "lam": lam,
                "e": [_num(e.get(k), 1) for k in EXP_KEYS], "r": rows, "pq": pq,
                "ref": r.referee if isinstance(r.referee, str) else None}
            if (pd.Timestamp.now() - pd.Timestamp(r.date).tz_localize(None)).days < 330 and not pd.isna(r.fthg):
                try:  # resumen en vídeo del canal oficial (o la búsqueda en el canal si aún no está localizado)
                    url, exacto = videos.link(r.home, r.away, r.date, int(r.fthg), int(r.ftag))
                    out[r.match_id]["v"] = [url, int(exacto)]
                except Exception:
                    pass
        (OUT / f"{season}.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        if verbose:
            print(f"  archivo {season}: {len(out)} partidos", flush=True)
    pn_path.write_text(json.dumps(pn, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    index = {"sel": sel, "pn": pn, "m": [[r.match_id, f"{r.date:%Y-%m-%d}", r.season, _num(r.matchday), r.home, r.away,
                                  _num(r.fthg), _num(r.ftag), 1 if r.match_id in live_ids else 0]
                                 for r in played.sort_values("date", ascending=False).itertuples()]}
    (OUT / "indice.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return index


def files() -> dict:
    """Mapa de ficheros para publicar con el artifact: {"archivo/<x>.json": ruta}."""
    return {f"archivo/{p.name}": str(p) for p in sorted(OUT.glob("*.json")) if p.name != "pron.json"}
