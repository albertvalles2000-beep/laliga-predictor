"""ESPN: resultados al momento, estadísticas y alineaciones confirmadas.

- Resultados: rellena los partidos de la temporada actual que ya se han jugado pero que
  football-data aún no publica (tarda días). Incluye descanso, tiros, tiros a puerta,
  córners, faltas y tarjetas, así que el recap puede liquidar casi todos los mercados.
- Alineaciones: cuando ESPN publica el once confirmado (~1 h antes), detecta qué titulares
  habituales del equipo no juegan y los convierte en bajas automáticas para el prepartido.
ESPN no publica el árbitro de LaLiga.
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd
import requests

from . import config
from .teams import canonical

BASE = config.ESPN_BASE
CACHE = config.RAW_DIR / "espn"
SESSION = requests.Session()
SESSION.headers["User-Agent"] = "laliga-predictor/0.1"


def _get(url: str, cache_name: str | None = None, max_age_s: float | None = None) -> dict | None:
    """GET con caché en disco. max_age_s=None: la caché no caduca (partidos terminados)."""
    path = CACHE / cache_name if cache_name else None
    if path and path.exists() and (max_age_s is None or time.time() - path.stat().st_mtime < max_age_s):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    for i in range(3):
        try:
            r = SESSION.get(url, timeout=20)
            if r.status_code == 200:
                d = r.json()
                if path:
                    CACHE.mkdir(parents=True, exist_ok=True)
                    path.write_text(json.dumps(d), encoding="utf-8")
                return d
        except (requests.RequestException, ValueError):
            pass
        time.sleep(1 + i)
    return None


def available() -> bool:
    try:
        return SESSION.get(f"{BASE}/scoreboard", timeout=10).status_code == 200
    except requests.RequestException:
        return False


def events_on(day: pd.Timestamp, max_age_s: float | None = 1800) -> list[dict]:
    d = _get(f"{BASE}/scoreboard?dates={day:%Y%m%d}", f"sb_{day:%Y%m%d}.json", max_age_s)
    out = []
    for e in (d or {}).get("events", []):
        c = e["competitions"][0]
        teams = {x["homeAway"]: x for x in c["competitors"]}
        if "home" not in teams or "away" not in teams:
            continue
        out.append({"id": e["id"], "date": pd.Timestamp(e["date"]),
                    "home": canonical(teams["home"]["team"]["displayName"]),
                    "away": canonical(teams["away"]["team"]["displayName"]),
                    "status": e["status"]["type"]["name"], "completed": e["status"]["type"].get("completed", False),
                    "hora_ok": bool(c.get("timeValid", True))})
    return out


def _completed(d: dict | None) -> bool:
    try:
        return bool(d["header"]["competitions"][0]["status"]["type"]["completed"])
    except (KeyError, IndexError, TypeError):
        return False


def summary(event_id: str, final: bool) -> dict | None:
    """Terminado: caché permanente, pero SOLO si la copia guardada ya es la del final (la misma
    ruta se usa antes y durante el partido para leer el once; una copia de mitad de partido no
    vale como resultado). Pendiente: refresco cada 10 min."""
    url, name = f"{BASE}/summary?event={event_id}", f"sum_{event_id}.json"
    if not final:
        return _get(url, name, 600)
    d = _get(url, name, None)
    if not _completed(d):
        d = _get(url, name, 0)          # fuerza la descarga
        if not _completed(d):
            return None                 # aún no es definitivo: mejor sin resultado que con uno a medias
    return d


def _stat(team_box: dict, name: str) -> float:
    for s in team_box.get("statistics", []):
        if s.get("name") == name:
            try:
                return float(s.get("displayValue"))
            except (TypeError, ValueError):
                return np.nan
    return np.nan


def result_row(ev: dict, d: dict) -> dict | None:
    comp = d.get("header", {}).get("competitions", [{}])[0]
    by = {x.get("homeAway"): x for x in comp.get("competitors", [])}
    if "home" not in by or "away" not in by:
        return None
    box = {t.get("homeAway") or ("home" if i == 0 else "away"): t
           for i, t in enumerate(d.get("boxscore", {}).get("teams", []))}
    def ls(side, k):
        try:
            return float(by[side]["linescores"][k]["displayValue"])
        except (KeyError, IndexError, TypeError, ValueError):
            return np.nan
    row = {"home": ev["home"], "away": ev["away"], "fthg": float(by["home"]["score"]), "ftag": float(by["away"]["score"]),
           "hthg": ls("home", 0), "htag": ls("away", 0)}
    for side, p in (("home", "h"), ("away", "a")):
        b = box.get(side, {})
        row[f"{p}s" if p == "h" else "as_"] = _stat(b, "totalShots")
        row[f"{p}st"] = _stat(b, "shotsOnTarget")
        row[f"{p}c"] = _stat(b, "wonCorners")
        row[f"{p}f"] = _stat(b, "foulsCommitted")
        row[f"{p}y"] = _stat(b, "yellowCards")
        row[f"{p}r"] = _stat(b, "redCards")
    # A veces ESPN deja las tarjetas del equipo a cero aunque el partido las tuvo (8 partidos desde 2015, dos de
    # 2026-27; 18/12/2026): se cuentan también las de la narración y vale la cifra mayor.
    lado = {(by[s_].get("team") or {}).get("displayName"): s_ for s_ in ("home", "away")}
    nar = {("home", "Yellow Card"): 0, ("away", "Yellow Card"): 0, ("home", "Red Card"): 0, ("away", "Red Card"): 0}
    for k in d.get("keyEvents") or []:
        t, s_ = (k.get("type") or {}).get("text"), lado.get((k.get("team") or {}).get("displayName"))
        if (s_, t) in nar:
            nar[(s_, t)] += 1
    for side, p in (("home", "h"), ("away", "a")):
        for c, t in (("y", "Yellow Card"), ("r", "Red Card")):
            v = row[f"{p}{c}"]
            if nar[(side, t)] and (np.isnan(v) or v < nar[(side, t)]):
                row[f"{p}{c}"] = float(nar[(side, t)])
    return row


def fill_results(df: pd.DataFrame, season: str, today: pd.Timestamp | None = None) -> tuple[pd.DataFrame, int]:
    """Rellena con ESPN los partidos de `season` ya disputados que siguen sin resultado."""
    today = today or pd.Timestamp.now().normalize()
    pend = df[(df.season == season) & ~df.played & (df.date <= today)]
    if pend.empty:
        return df, 0
    df = df.copy()
    n = 0
    days = sorted(set(pend.date.dt.normalize()) | {today - pd.Timedelta(days=k) for k in range(0, 3)})
    for day in days:
        for ev in events_on(day, max_age_s=None if day < today - pd.Timedelta(days=2) else 300):   # 5 min: el resultado no espera media hora a que caduque la copia (13/12/2026)
            if not ev["completed"]:
                continue
            idx = df.index[(df.season == season) & (df.home == ev["home"]) & (df.away == ev["away"]) & ~df.played]
            if len(idx) == 0:
                continue
            d = summary(ev["id"], final=True)
            row = result_row(ev, d) if d else None
            if not row:
                continue
            i = idx[0]
            for k, v in row.items():
                if k not in ("home", "away"):
                    df.at[i, k] = v
            df.at[i, "played"] = True
            df.at[i, "source"] = "espn"
            n += 1
    return df, n


# ----------------------------------------------------------------------------
# Alineaciones
# ----------------------------------------------------------------------------
POS_MAP = [("G", "POR"), ("CD", "DEF"), ("LB", "DEF"), ("RB", "DEF"), ("D", "DEF"), ("SW", "DEF"),
           ("DM", "MED"), ("CM", "MED"), ("LM", "MED"), ("RM", "MED"), ("AM", "MED"), ("M", "MED"),
           ("CF", "DEL"), ("F", "DEL"), ("LW", "DEL"), ("RW", "DEL"), ("ST", "DEL")]


def pos_group(abbr: str | None) -> str:
    a = (abbr or "").upper()
    if a == "G":
        return "POR"
    if a in ("AM-L", "AM-R", "LW", "RW"):     # extremos: atacantes
        return "DEL"
    for k, v in POS_MAP:
        if a.startswith(k):
            return v
    return "MED"


def lineup(d: dict) -> dict:
    """{equipo: [(jugador, grupo_posición, titular), ...]} — vacío si no hay once publicado."""
    out = {}
    for r in d.get("rosters", []) or []:
        roster = r.get("roster", []) or []
        if not any(p.get("starter") for p in roster):
            continue
        out[canonical(r["team"]["displayName"])] = [
            (p["athlete"].get("displayName"), pos_group(p.get("position", {}).get("abbreviation")), bool(p.get("starter")),
             str(p["athlete"].get("id")), (p.get("position") or {}).get("abbreviation"))
            for p in roster]
        out["_formation_" + canonical(r["team"]["displayName"])] = r.get("formation")
    return out


def usage(team: str, before: pd.Timestamp, season_start: pd.Timestamp, last_n: int = 10) -> pd.DataFrame:
    """Titularidades de cada jugador en los últimos `last_n` partidos del equipo esta temporada."""
    starts = []
    day = before.normalize() - pd.Timedelta(days=1)
    games = 0
    while day >= season_start and games < last_n:
        for ev in events_on(day, max_age_s=None):
            if ev["completed"] and team in (ev["home"], ev["away"]):
                d = summary(ev["id"], final=True)
                lu = lineup(d or {}).get(team, [])
                if lu:
                    games += 1
                    for x in lu:
                        starts.append((x[0], x[1], int(x[2])))
        day -= pd.Timedelta(days=1)
    if not starts:
        return pd.DataFrame(columns=["jugador", "pos", "titular", "rate"])
    u = pd.DataFrame(starts, columns=["jugador", "pos", "titular"])
    g = u.groupby("jugador").agg(pos=("pos", lambda s: s.mode().iloc[0]), titular=("titular", "sum")).reset_index()
    g["rate"] = g.titular / games
    return g.sort_values("rate", ascending=False)


def _clave_nombre(n: str) -> tuple:
    """(inicial del nombre, apellido) sin tildes ni mayúsculas, para reconocer al mismo jugador con otro nombre."""
    import unicodedata
    t = "".join(c for c in unicodedata.normalize("NFD", str(n or "")) if unicodedata.category(c) != "Mn").lower().split()
    return (t[0][:1], t[-1]) if len(t) > 1 else (t[0] if t else "", "")


def auto_bajas(home: str, away: str, kickoff: pd.Timestamp, season_start: pd.Timestamp) -> tuple[list[dict], str]:
    """Bajas deducidas del once confirmado: titulares habituales (>=60% de titularidades en los
    últimos 10 partidos) que no salen de inicio. Devuelve (bajas, estado).
    Los que están en el banquillo van marcados con "banquillo": True y NO cuentan como baja: en el backtest
    (2022-26, Primera y Segunda) tratarlos como baja sobre las cuotas previas empeoraba el log-loss; no
    contarlos era lo mejor de las variantes probadas."""
    evs = [e for e in events_on(kickoff.normalize(), max_age_s=300) if e["home"] == home and e["away"] == away]
    if not evs:
        return [], "partido no encontrado en ESPN"
    d = summary(evs[0]["id"], final=False)
    lu = lineup(d or {})
    if home not in lu or away not in lu:
        return [], "alineaciones aún no publicadas"
    out = []
    for team in (home, away):
        xi = {x[0] for x in lu[team] if x[2]}
        conv = {x[0] for x in lu[team]}          # convocados: once + banquillo
        # ESPN cambia a veces el nombre de un partido a otro («Javier Guerra» / «Javi Guerra», 19/12/2026):
        # también vale la misma inicial y el mismo apellido
        xi_k = {_clave_nombre(n) for n in xi}
        conv_k = {_clave_nombre(n) for n in conv}
        u = usage(team, kickoff, season_start)
        from . import fichajes
        for r in u.itertuples():
            if not fichajes.sigue_en(team, r.jugador, kickoff):      # ya no está en el equipo: no es baja
                continue
            if r.rate >= 0.6 and r.jugador not in xi and _clave_nombre(r.jugador) not in xi_k:
                imp = "clave" if (r.rate >= 0.85 or r.pos == "POR") else "titular"
                out.append({"equipo": team, "jugador": r.jugador, "pos": r.pos, "importancia": imp,
                            "fuente": "once ESPN", "titularidades": f"{r.rate:.0%}",
                            "banquillo": r.jugador in conv or _clave_nombre(r.jugador) in conv_k})
    return out, "once confirmado"


def confirmed_lineups(target: pd.DataFrame, hours: float = 3.0) -> dict:
    """Once confirmado (ids ESPN y posiciones) de los partidos que empiezan pronto, para el análisis."""
    from .recap import kickoff_utc
    out = {}
    now = pd.Timestamp.now(tz="UTC")
    for r, k in zip(target.itertuples(), kickoff_utc(target)):
        if k is pd.NaT or not (now - pd.Timedelta(hours=1) <= k <= now + pd.Timedelta(hours=hours)):
            continue
        evs = [e for e in events_on(k.tz_convert(None).normalize(), max_age_s=300) if e["home"] == r.home and e["away"] == r.away]
        if not evs:
            continue
        lu = lineup(summary(evs[0]["id"], final=False) or {})
        if r.home in lu and r.away in lu:
            out[r.match_id] = {"home": [(x[3], x[4]) for x in lu[r.home] if x[2]],
                               "away": [(x[3], x[4]) for x in lu[r.away] if x[2]],
                               "formation": {"home": lu.get("_formation_" + r.home), "away": lu.get("_formation_" + r.away)},
                               "names": {x[3]: x[0] for t in (r.home, r.away) for x in lu[t] if x[0]}}
    return out
