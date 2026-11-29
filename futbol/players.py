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
                      for k in d.get("keyEvents", []) or [] if (k.get("type") or {}).get("text") in keep_ev],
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
    subs = {}
    for k in d.get("keyEvents", []) or []:
        if (k.get("type") or {}).get("text") == "Substitution":
            parts = [p.get("athlete", {}).get("displayName") for p in k.get("participants", [])]
            mnt = _minute((k.get("clock") or {}).get("displayValue"))
            if len(parts) >= 2:
                subs[("in", parts[0])] = mnt
                subs[("out", parts[1])] = mnt
    reds = {}
    for k in d.get("keyEvents", []) or []:
        if (k.get("type") or {}).get("text") == "Red Card":
            for p in k.get("participants", []):
                reds[p.get("athlete", {}).get("displayName")] = _minute((k.get("clock") or {}).get("displayValue"))
    for r in d.get("rosters", []) or []:
        team = canonical(r["team"]["displayName"])
        side = r.get("homeAway")
        for p in r.get("roster", []) or []:
            name = p["athlete"].get("displayName")
            st = {s.get("name"): s.get("value") for s in p.get("stats", []) or []}
            starter = bool(p.get("starter"))
            if starter:
                start, end = 0.0, subs.get(("out", name), 90.0)
            elif ("in", name) in subs:
                start, end = subs[("in", name)], 90.0
            else:
                continue                      # suplente que no jugó
            end = min(end, reds.get(name, end))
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


def collect(first_season: int | None = None, verbose: bool = True, workers: int = 6) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Descarga (con caché) los resúmenes de todos los partidos jugados desde `first_season`."""
    from concurrent.futures import ThreadPoolExecutor
    first_season = config.FIRST_PLAYER_SEASON if first_season is None else first_season
    m = db.load_matches()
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
    ps = ps.drop_duplicates(["match_id", "player"])
    tb = tb.drop_duplicates(["match_id", "team"])
    db.save_table("player_stats", ps)
    db.save_table("team_box", tb)
    return ps, tb
