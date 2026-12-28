"""Sanciones y apercibidos por tarjetas en liga (con la estadística de jugadores de ESPN).

Reglas de LaLiga (simplificadas): 5 amarillas en liga = 1 partido de sanción (y de nuevo a las 10, 15...);
roja (directa o por doble amarilla) = al menos 1 partido; las dos amarillas de una doble amarilla no
cuentan para el ciclo. Se considera sancionado para el siguiente partido de liga quien cumplió el ciclo o
vio roja en el ÚLTIMO partido de su equipo (si se lo perdió por otra causa, la sanción podría seguir
pendiente: caso raro que no se modela). Apercibido: a una amarilla del siguiente ciclo.

El recuento de ESPN no siempre coincide con las actas: el Comité anula tarjetas y a veces ESPN apunta una de más.
Las diferencias comprobadas se guardan en data[/segunda]/tarjetas_correcciones.json, una por línea, con el partido,
el ajuste (-1 quita una amarilla, +1 la añade), el motivo y la fuente; sin fuente no se apunta ninguna.
Además, futbol/actas.py lee las actas del Comité de Disciplina de la RFEF y aplica solo lo que no deja dudas.
"""
from __future__ import annotations

import json

import pandas as pd

from . import config, db, nombres

CORR = config.DATA_DIR / "tarjetas_correcciones.json"


def correcciones() -> list[dict]:
    """[{"equipo", "jugador", "fecha" (AAAA-MM-DD del partido), "ajuste", "motivo", "fuente"}]"""
    try:
        d = json.loads(CORR.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []
    return [c for c in d if isinstance(c, dict) and c.get("jugador") and c.get("fecha") and c.get("fuente")]


def status(matches: pd.DataFrame | None = None, ps: pd.DataFrame | None = None) -> dict:
    """{equipo: {"sancionados": [...], "apercibidos": [...]}} para el próximo partido de liga de cada equipo."""
    matches = db.load_matches() if matches is None else matches
    ps = db.load_table("player_stats") if ps is None else ps
    if ps is None or ps.empty:
        return {}
    season = matches[matches.played].season.max()
    played = matches[matches.played & (matches.season == season)][["match_id", "date", "matchday", "home", "away"]]
    p = ps[ps.match_id.isin(set(played.match_id))].merge(played[["match_id", "date"]], on="match_id")
    if p.empty:
        return {}
    p = p.sort_values("date")
    y, r = p.yellowCards.fillna(0), p.redCards.fillna(0)
    p = p.assign(am=y.where(r == 0, 0), roja=(r > 0).astype(int))   # doble amarilla: no cuenta para el ciclo
    dia = p.date.astype(str).str[:10]
    manual = correcciones()                                         # tarjetas anuladas o mal apuntadas, con fuente
    hechas = {(c.get("equipo"), c["jugador"], str(c["fecha"])[:10]) for c in manual}
    try:                                                            # y lo que sale solo de las actas de la RFEF (futbol/actas.py)
        from . import actas
        auto = [c for c in actas.ajustes() if (c["equipo"], c["jugador"], c["fecha"]) not in hechas]
    except Exception:
        auto = []
    extra = []
    for c in manual + auto:                                         # lo apuntado a mano manda sobre lo automático
        m = (p.team == c.get("equipo")) & (p.player == c["jugador"]) & (dia == str(c["fecha"])[:10])
        if m.any():
            p.loc[m, "am"] = (p.loc[m, "am"] + int(c.get("ajuste", -1))).clip(lower=0)
        elif c.get("sin_fila") and int(c.get("ajuste", 0)) > 0:     # amonestado en el banquillo: no jugó y no tiene fila
            f = p[p.match_id == c.get("match_id")]
            if not f.empty:
                extra.append({"match_id": c["match_id"], "team": c["equipo"], "player": c["jugador"], "date": f.date.iloc[0],
                              "starter": 0, "am": 1, "roja": 0})
    # los ajustes ya están cruzados con el nombre de cada fila; ahora, un solo nombre por jugador (23/12/2026)
    u = nombres.un_nombre(p)
    if extra:                                                       # el del banquillo (sin id), con el mismo nombre
        suyo = dict(zip(zip(p.team, p.player.str.strip()), u.player))
        for x in extra:
            x["player"] = suyo.get((x["team"], x["player"].strip()), x["player"].strip())
        u = pd.concat([u, pd.DataFrame(extra)], ignore_index=True).sort_values("date")
    p = u
    p["acum"] = p.groupby(["team", "player"]).am.cumsum()
    out = {}
    jorn = dict(zip(played.match_id, played.matchday))
    equipos = sorted(set(played.home) | set(played.away))
    for team, g in p.groupby("team"):
        last_mid = played[(played.home == team) | (played.away == team)].sort_values("date").match_id.iloc[-1]
        last = g[g.match_id == last_mid]
        usage = g.groupby("player").starter.apply(lambda s: s.tail(10).mean())
        pos = g.groupby("player").pos.agg(lambda s: s.mode().iat[0] if len(s.mode()) else None)
        susp, warn = [], []
        for x in last.itertuples():
            if x.roja:
                susp.append({"jugador": x.player, "motivo": "roja (al menos 1 partido)", "titularidades": float(usage.get(x.player, 0)),
                             "pos": pos.get(x.player)})
            elif x.am > 0 and x.acum % 5 == 0:
                susp.append({"jugador": x.player, "motivo": f"ciclo de amarillas ({int(x.acum)}.ª)", "titularidades": float(usage.get(x.player, 0)),
                             "pos": pos.get(x.player)})
        # con el acta de esa jornada ya publicada, el ciclo lo dice ella y no nuestro recuento (28/12/2026)
        try:
            from . import actas
            oficial = actas.ciclo(team, jorn.get(last_mid), equipos, sorted(g.player.dropna().unique()))
        except Exception:
            oficial = None
        de_mas = set()
        if oficial is not None:
            de_mas = {s["jugador"] for s in susp if s["motivo"].startswith("ciclo") and s["jugador"] not in oficial}
            susp = [s for s in susp if s["jugador"] not in de_mas]
            for pl in sorted(oficial - {s["jugador"] for s in susp}):
                susp.append({"jugador": pl, "motivo": "ciclo de amarillas", "titularidades": float(usage.get(pl, 0)), "pos": pos.get(pl)})
        tot = g.groupby("player").am.sum()
        # el ciclo que ya consta en un acta anterior se cierra ahí y se cuenta desde cero: José María Giménez cumplió su
        # sanción en la jornada 16 y salía con cuatro por una amarilla que ESPN no apuntó (28/12/2026)
        cerrado = {}
        try:
            from . import actas
            nombres_t = sorted(g.player.dropna().unique())
            for x in played[(played.home == team) | (played.away == team)].sort_values("date").itertuples():
                for pl in (actas.ciclo(team, x.matchday, equipos, nombres_t) or ()):
                    cerrado[pl] = x.date
        except Exception:
            cerrado = {}
        for pl, a in tot.items():
            if pl in cerrado and pl not in de_mas:
                a = g[(g.player == pl) & (g.date > cerrado[pl])].am.sum()
            a = a - 1 if pl in de_mas else a
            if a % 5 == 4 and pl not in {s["jugador"] for s in susp}:
                warn.append({"jugador": pl, "amarillas": int(a), "titularidades": float(usage.get(pl, 0))})
        out[team] = {"sancionados": susp, "apercibidos": sorted(warn, key=lambda w: -w["titularidades"])}
    from . import fichajes          # el que se ha ido no está sancionado ni apercibido en su antiguo equipo (22/12/2026)
    for team, d in out.items():
        for k in ("sancionados", "apercibidos"):
            d[k] = [x for x in d[k] if fichajes.sigue_en(team, x["jugador"])]
    return out


GROUP = {"G": "POR", "GK": "POR"}


def as_bajas(team: str, st: dict) -> list[dict]:
    """Sancionados con peso real (titulares habituales) en el formato de bajas.py."""
    from .analysis import group as _group
    out = []
    for s in st.get(team, {}).get("sancionados", []):
        if s["titularidades"] < 0.5:
            continue
        g = _group(s["pos"]) if s.get("pos") else "MED"
        out.append({"equipo": team, "jugador": s["jugador"], "pos": g if g in ("POR", "DEF", "MED", "DEL") else "MED",
                    "importancia": "clave" if s["titularidades"] >= 0.85 else "titular", "fuente": f"sanción: {s['motivo']}"})
    return out
