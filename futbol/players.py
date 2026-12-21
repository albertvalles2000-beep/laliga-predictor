"""Base de datos de jugadores y estilo de juego (ESPN, 2015-16 en adelante).

Por cada partido de LaLiga guarda:
  - player_stats: una fila por jugador (titular/suplente, posición, sitio en la formación, minutos,
    faltas cometidas y recibidas, amarillas, rojas, tiros, tiros a puerta, goles, asistencias,
    fueras de juego).
  - team_box: estadística de equipo (posesión, pases, precisión, centros, balones largos,
    entradas, tiros bloqueados, fueras de juego, paradas) y formación.
Los resúmenes de partidos terminados se cachean para siempre (no cambian).
"""
from __future__ import annotations

import json
import re
import time

import numpy as np
import pandas as pd
import requests

from . import config, db
from .teams import canonical

BASE = config.ESPN_BASE
CACHE = config.RAW_DIR / "espn_full"
UA = "laliga-predictor/0.1 (proyecto personal de prediccion)"
SESSION = requests.Session()
SESSION.headers["User-Agent"] = UA
TEAM_STATS = ["possessionPct", "totalPasses", "accuratePasses", "totalCrosses", "accurateCrosses",
              "totalLongBalls", "accurateLongBalls", "totalTackles", "effectiveTackles", "blockedShots",
              "offsides", "saves", "interceptions", "totalClearance", "foulsCommitted", "wonCorners",
              "totalShots", "shotsOnTarget"]
PLAYER_STATS = ["foulsCommitted", "foulsSuffered", "yellowCards", "redCards", "totalShots", "shotsOnTarget",
                "totalGoals", "goalAssists", "offsides", "saves", "shotsFaced", "goalsConceded"]


def compact(d: dict) -> dict:
    """Solo lo que usamos de un resumen de ESPN (~10 KB en vez de ~300 KB)."""
    if not isinstance(d, dict) or "rosters" not in d:
        return d
    keep_ev = {"Goal", "Goal - Header", "Penalty - Scored", "Own Goal", "Yellow Card", "Red Card", "Substitution"}
    return {
        "header": {"competitions": [{"competitors": [
            {"homeAway": c.get("homeAway"), "score": c.get("score"), "team": {"displayName": c["team"]["displayName"]},
             "linescores": c.get("linescores")} for c in d.get("header", {}).get("competitions", [{}])[0].get("competitors", [])]}]},
        "rosters": [{"team": {"displayName": r["team"]["displayName"]}, "homeAway": r.get("homeAway"),
                     "formation": r.get("formation"),
                     "roster": [{"starter": p.get("starter"), "athlete": {"displayName": p["athlete"].get("displayName"),
                                                                       "id": p["athlete"].get("id")},
                                 "position": {"abbreviation": (p.get("position") or {}).get("abbreviation")},
                                 "formationPlace": p.get("formationPlace"), "subbedIn": p.get("subbedIn"),
                                 "subbedOut": p.get("subbedOut"),
                                 "stats": [{"name": s_.get("name"), "value": s_.get("value")} for s_ in p.get("stats", [])]}
                                for p in r.get("roster", [])]} for r in d.get("rosters", [])],
        "gameInfo": {"officials": [{"displayName": o.get("displayName"), "order": o.get("order")}
                                   for o in ((d.get("gameInfo") or {}).get("officials") or [])]},
        "keyEvents": [{"type": {"text": (k.get("type") or {}).get("text")}, "clock": k.get("clock"),
                       "team": {"displayName": (k.get("team") or {}).get("displayName")},
                       "participants": [{"athlete": {"displayName": a.get("athlete", {}).get("displayName")}}
                                        for a in k.get("participants", [])]}
                      for k in d.get("keyEvents", []) or [] if (k.get("type") or {}).get("text") in keep_ev
                      or "Goal" in ((k.get("type") or {}).get("text") or "")],
        "boxscore": {"teams": [{"team": {"displayName": t["team"]["displayName"]}, "homeAway": t.get("homeAway"),
                                "statistics": [{"name": s_.get("name"), "displayValue": s_.get("displayValue")}
                                               for s_ in t.get("statistics", [])]}
                               for t in d.get("boxscore", {}).get("teams", [])]},
    }


def _get(url: str, name: str, max_age: float | None) -> dict | None:
    path = CACHE / name
    if path.exists() and (max_age is None or time.time() - path.stat().st_mtime < max_age):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    for i in range(3):
        try:
            r = SESSION.get(url, timeout=25)
            if r.status_code == 200:
                CACHE.mkdir(parents=True, exist_ok=True)
                d = r.json()
                if name.startswith("sum_"):
                    d = compact(d)
                path.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
                time.sleep(0.25)
                return d
            if r.status_code in (400, 404):
                return None
        except (requests.RequestException, ValueError):
            pass
        time.sleep(2 + 2 * i)
    return None


def _minute(clock: str | None) -> float:
    m = re.match(r"(\d+)'(?:\+(\d+))?", clock or "")
    return float(m.group(1)) + (float(m.group(2)) if m.group(2) else 0) if m else np.nan


def parse_summary(d: dict, match_id: str) -> tuple[list[dict], list[dict]]:
    players, teams = [], []
    # minutos: titulares 0 -> salida; suplentes entrada -> 90
    # Por (equipo, nombre): dos jugadores con el mismo nombre en equipos distintos no se pisan. Un keyEvent sin equipo
    # (cachés viejas) se guarda con equipo None y solo sirve de respaldo.
    subs = {}
    reds = {}

    def _eq(k):
        n = (k.get("team") or {}).get("displayName")
        return canonical(n) if n else None

    for k in d.get("keyEvents", []) or []:
        tipo = (k.get("type") or {}).get("text")
        if tipo == "Substitution":
            parts = [p.get("athlete", {}).get("displayName") for p in k.get("participants", [])]
            mnt = _minute((k.get("clock") or {}).get("displayValue"))
            if len(parts) >= 2:
                subs[("in", _eq(k), parts[0])] = mnt
                subs[("out", _eq(k), parts[1])] = mnt
        elif tipo == "Red Card":
            for p in k.get("participants", []):
                reds[(_eq(k), p.get("athlete", {}).get("displayName"))] = _minute((k.get("clock") or {}).get("displayValue"))
    for r in d.get("rosters", []) or []:
        team = canonical(r["team"]["displayName"])
        side = r.get("homeAway")
        for p in r.get("roster", []) or []:
            name = p["athlete"].get("displayName")
            st = {s.get("name"): s.get("value") for s in p.get("stats", []) or []}
            starter = bool(p.get("starter"))
            s_out = subs.get(("out", team, name), subs.get(("out", None, name), 90.0))
            s_in = subs.get(("in", team, name), subs.get(("in", None, name)))
            if starter:
                start, end = 0.0, s_out
            elif s_in is not None:
                start, end = s_in, 90.0
            else:
                continue                      # suplente que no jugó
            end = min(end, reds.get((team, name), reds.get((None, name), end)))
            row = {"match_id": match_id, "team": team, "side": side, "player": name,
                   "player_id": p["athlete"].get("id"), "pos": (p.get("position") or {}).get("abbreviation"),
                   "place": p.get("formationPlace"), "starter": starter,
                   "minutes": max(float(end) - float(start), 1.0) if not np.isnan(end) else np.nan}
            for s in PLAYER_STATS:
                row[s] = st.get(s, np.nan)
            players.append(row)
        offs = sorted((d.get("gameInfo") or {}).get("officials") or [], key=lambda o: o.get("order") or 99)
        teams.append({"match_id": match_id, "team": team, "side": side, "formation": r.get("formation"),
                      "referee": offs[0].get("displayName") if offs else None})
    box = d.get("boxscore", {}).get("teams", [])
    for t in box:
        team = canonical(t["team"]["displayName"])
        vals = {s.get("name"): s.get("displayValue") for s in t.get("statistics", [])}
        for row in teams:
            if row["team"] == team:
                for s in TEAM_STATS:
                    try:
                        row[s] = float(vals.get(s)) if vals.get(s) not in (None, "") else np.nan
                    except ValueError:
                        row[s] = np.nan
    return players, teams


def collect(first_season: int | None = None, verbose: bool = True, workers: int = 6,
            matches: pd.DataFrame | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Descarga (con caché) los resúmenes de todos los partidos jugados desde `first_season`.

    `matches`: la tabla de partidos recién construida. La ingesta la pasa porque todavía no la ha guardado: con la de la
    base, los partidos que acaban de terminar se quedaban sin estadística ni narración hasta la ingesta siguiente."""
    from concurrent.futures import ThreadPoolExecutor
    first_season = config.FIRST_PLAYER_SEASON if first_season is None else first_season
    m = db.load_matches() if matches is None else matches
    m = m[m.played & (m.season.str[:4].astype(int) >= first_season)]
    key = {(r.date.strftime("%Y%m%d"), r.home, r.away): r.match_id for r in m.itertuples()}
    today = pd.Timestamp.today().normalize()
    days = [pd.Timestamp(d) for d in sorted(m.date.dt.normalize().unique())]

    def sb(day):
        recent = day >= today - pd.Timedelta(days=3)
        return day, _get(f"{BASE}/scoreboard?dates={day:%Y%m%d}", f"sb_{day:%Y%m%d}.json", 3600 if recent else None)

    events = []
    with ThreadPoolExecutor(workers) as ex:
        for day, d in ex.map(sb, days):
            for e in (d or {}).get("events", []):
                c = e["competitions"][0]
                if not e["status"]["type"].get("completed"):
                    continue
                tm = {x["homeAway"]: canonical(x["team"]["displayName"]) for x in c["competitors"]}
                mid = key.get((day.strftime("%Y%m%d"), tm.get("home"), tm.get("away"))) or \
                    key.get(((day - pd.Timedelta(days=1)).strftime("%Y%m%d"), tm.get("home"), tm.get("away")))
                if mid:
                    events.append((e["id"], mid))
    if events:   # mapa evento ESPN -> partido (lo usa first_goals)
        db.save_table("espn_events", pd.DataFrame(events, columns=["event_id", "match_id"]).drop_duplicates("match_id"))
    # incremental: solo los partidos que aún no están en la base
    old_ps, old_tb = db.load_table("player_stats"), db.load_table("team_box")
    have = set(old_ps.match_id) if old_ps is not None and not old_ps.empty else set()
    events = [ev for ev in events if ev[1] not in have]
    if verbose:
        print(f"  {len(events)} partidos nuevos en ESPN", flush=True)
    if not events and old_ps is not None:
        return old_ps, old_tb
    P, T = [], []

    def one(ev):
        eid, mid = ev
        d = _get(f"{BASE}/summary?event={eid}", f"sum_{eid}.json", None)
        return parse_summary(d, mid) if d else ([], [])

    with ThreadPoolExecutor(workers) as ex:
        for i, (p, t) in enumerate(ex.map(one, events)):
            P += p
            T += t
            if verbose and i % 500 == 0:
                print(f"  [{i}/{len(events)}] jugadores {len(P)}", flush=True)
    ps = pd.concat([old_ps, pd.DataFrame(P)] if old_ps is not None else [pd.DataFrame(P)], ignore_index=True)
    tb = pd.concat([old_tb, pd.DataFrame(T)] if old_tb is not None else [pd.DataFrame(T)], ignore_index=True)
    ps = ps.drop_duplicates(["match_id", "side", "player"])
    tb = tb.drop_duplicates(["match_id", "team"])
    db.save_table("player_stats", ps)
    db.save_table("team_box", tb)
    return ps, tb


def rehacer_repetidos(verbose: bool = False) -> int:
    """Rehace en `player_stats` los partidos en que un mismo nombre sale en los dos equipos (dos «Juanjo»): antes se
    perdía una fila y los minutos se mezclaban. Lee solo las cachés `sum_<evento>.json` (sin red) y deja igual el resto
    de filas y `team_box`. Devuelve cuántos partidos ha rehecho."""
    ps, ev = db.load_table("player_stats"), db.load_table("espn_events")
    if ps is None or ps.empty or ev is None or ev.empty:
        return 0
    en_ps = set(ps.match_id)
    nuevas, hechos = [], []
    for eid, mid in zip(ev.event_id, ev.match_id):
        if mid not in en_ps:
            continue
        path = CACHE / f"sum_{eid}.json"
        if not path.exists():
            continue
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        lados = [{(p.get("athlete") or {}).get("displayName") for p in r.get("roster", []) or []}
                 for r in d.get("rosters", []) or []]
        if len(lados) < 2 or not (lados[0] & lados[1] - {None}):
            continue
        filas, _ = parse_summary(d, mid)
        if not filas:
            continue
        nuevas += filas
        hechos.append(mid)
        if verbose:
            print(f"  {mid}: {sorted((lados[0] & lados[1]) - {None})}", flush=True)
    if not hechos:
        return 0
    resto = ps[~ps.match_id.isin(hechos)]
    nuevo = pd.concat([resto, pd.DataFrame(nuevas)], ignore_index=True)
    nuevo = nuevo.drop_duplicates(["match_id", "side", "player"])
    db.save_table("player_stats", nuevo[[c for c in ps.columns if c in nuevo.columns]
                                        + [c for c in nuevo.columns if c not in ps.columns]])
    return len(hechos)


GOAL_TYPES = {"Goal", "Goal - Header", "Penalty - Scored", "Own Goal", "Goal - Volley", "Goal - Free-kick"}
# Tramos del primer gol: 0 = 1-15', 1 = 16-30', 2 = 31-45'+, 3 = 46-60', 4 = 61-90'+
FG_EDGES = (15, 30, 45, 60)


def _fg_bucket(clock: str | None) -> tuple[int, float] | None:
    m = re.match(r"(\d+)'(?:\+(\d+))?", clock or "")
    if not m:
        return None
    base, extra = int(m.group(1)), int(m.group(2) or 0)
    if base <= 45 and (extra or base <= 45):
        t = 0 if base <= 15 else 1 if base <= 30 else 2
    else:
        t = 3 if base <= 60 else 4
    return t, base + extra / 100


def first_goals() -> pd.DataFrame:
    """Primer gol de cada partido (desde los resúmenes de ESPN en caché): fg_w 0 sin goles / 1 local /
    2 visitante, y fg_t el tramo de minutos. Los goles en propia puerta cuentan para el beneficiado."""
    ev = db.load_table("espn_events")
    if ev is None or ev.empty:
        return pd.DataFrame(columns=["match_id", "fg_w", "fg_t"])
    out = []
    for eid, mid in zip(ev.event_id, ev.match_id):
        path = CACHE / f"sum_{eid}.json"
        if not path.exists():
            continue
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        comp = d.get("header", {}).get("competitions", [{}])[0].get("competitors", [])
        side = {canonical(c["team"]["displayName"]): c.get("homeAway") for c in comp}
        score = sum(int(c.get("score") or 0) for c in comp)
        goals = []
        for k in d.get("keyEvents", []) or []:
            if (k.get("type") or {}).get("text") in GOAL_TYPES:
                b = _fg_bucket((k.get("clock") or {}).get("displayValue"))
                s = side.get(canonical((k.get("team") or {}).get("displayName")))
                if b and s:
                    goals.append((b[1], b[0], s))
        if score == 0:
            out.append((mid, 0, 0))
        elif goals:
            _, t, s = min(goals)
            out.append((mid, 1 if s == "home" else 2, t))
    return pd.DataFrame(out, columns=["match_id", "fg_w", "fg_t"])


def _fueras_sin_dato(df: pd.DataFrame) -> pd.DataFrame:
    """Fueras de juego que ESPN no dio: en Segunda 2024-25 y 2025-26 los deja a 0 en todos los partidos (lo normal es
    que acaben 0-0 un 4 %). En una temporada con más de la mitad de partidos 0-0 en fueras de juego, esos ceros pasan a
    «sin dato» y el modelo no aprende de ellos. Prueba (11/12/2026, E4b del manual; entreno hasta julio de 2026 y prueba en
    2026-27): error cuadrático de los fueras de juego de Segunda −62 % (local) y −42 % (visitante); en Primera no cambia nada."""
    if "hoff" not in df or "aoff" not in df:
        return df
    jug = df.hoff.notna() & df.aoff.notna()
    cero = jug & (df.hoff == 0) & (df.aoff == 0)
    parte = cero[jug].groupby(df.season[jug]).mean()
    malas = set(parte.index[parte > 0.5])
    if malas:
        df = df.copy()
        df.loc[cero & df.season.isin(malas), ["hoff", "aoff"]] = np.nan
    return df


def enrich_matches(df: pd.DataFrame) -> pd.DataFrame:
    """Añade a los partidos: fueras de juego, paradas y posesión (ESPN) y el primer gol (quién y cuándo)."""
    df = df.drop(columns=[c for c in ("hoff", "aoff", "hsav", "asav", "hposs", "fg_w", "fg_t") if c in df.columns])
    tb = db.load_table("team_box")
    if tb is not None and not tb.empty:
        for side, p in (("home", "h"), ("away", "a")):
            t = tb[tb.side == side].drop_duplicates("match_id").set_index("match_id")
            df[f"{p}off"] = df.match_id.map(t.offsides)
            df[f"{p}sav"] = df.match_id.map(t.saves)
            if side == "home":
                df["hposs"] = df.match_id.map(t.possessionPct)
        df = _fueras_sin_dato(df)
    fg = first_goals()
    if not fg.empty:
        fg = fg.set_index("match_id")
        df["fg_w"], df["fg_t"] = df.match_id.map(fg.fg_w), df.match_id.map(fg.fg_t)
    return df
