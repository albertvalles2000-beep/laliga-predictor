"""Narración jugada a jugada de ESPN (play-by-play): la materia prima para leer partidos.

Cada partido trae ~100-130 jugadas con tipo (tiro a puerta, fuera, bloqueado, gol, falta, córner, fuera de
juego, regate, cambio...), minuto, equipo, jugadores, texto descriptivo y posición en el campo (x, y entre 0
y 1). Del texto de los tiros se extrae la parte del cuerpo, la zona y cómo llegó la ocasión (centro, pase
filtrado, córner, balón parado, contraataque...). Se guarda compacto en data/raw/espn_pbp/<evento>.json y,
procesado, en las tablas pbp_shots y pbp_events de la base de cada liga.
"""
from __future__ import annotations

import json
import re
import time

import pandas as pd
import requests

from . import config, db
from .teams import canonical

CACHE = config.RAW_DIR / "espn_pbp"
UA = {"User-Agent": "laliga-predictor/0.1 (proyecto personal de prediccion)"}
KEEP = ("Shot On Target", "Shot Off Target", "Shot Blocked", "Shot Hit Woodwork", "Goal", "Goal - Header", "Goal - Free-kick",
        "Penalty - Scored", "Penalty - Missed", "Penalty - Saved", "Own Goal", "Foul", "Offside", "Corner Awarded",
        "Take On", "Yellow Card", "Red Card", "Substitution", "Handball", "Halftime", "End Regular Time")


def _compact(d: dict) -> dict:
    """Jugadas que nos interesan. ESPN narra cada falta en dos líneas de la misma jugada («Foul by X (Equipo).» y
    «Y (Rival) wins a free kick in the defensive half.») y el texto de la jugada es solo una de las dos: antes se
    guardaba la falta dos veces con ese texto y la mitad se quedaba sin ubicación. Ahora va una vez, con las dos."""
    plays, faltas = [], {}
    for c in d.get("commentary") or []:
        p = c.get("play")
        if not p:
            continue
        t = (p.get("type") or {}).get("text") or ""
        if t not in KEEP and "Goal" not in t and "Shot" not in t and "Penalty" not in t:
            continue
        pid = p.get("id")
        if t == "Foul" and pid is not None:
            lineas = [x for x in (c.get("text"), p.get("text")) if x]
            if pid in faltas:
                e = faltas[pid]
                e["_l"] += [x for x in lineas if x not in e["_l"]]
                continue
        e = {"t": t, "txt": p.get("text") or c.get("text") or "", "per": (p.get("period") or {}).get("number"),
             "sec": (p.get("clock") or {}).get("value"), "min": (p.get("clock") or {}).get("displayValue"),
             "team": canonical((p.get("team") or {}).get("displayName") or ""),
             "who": [((a.get("athlete") or {}).get("displayName")) for a in p.get("participants") or []],
             "x": p.get("fieldPositionX"), "y": p.get("fieldPositionY"),
             "x2": p.get("fieldPosition2X"), "y2": p.get("fieldPosition2Y")}
        if t == "Foul" and pid is not None:
            e["id"], e["_l"] = str(pid), list(dict.fromkeys(lineas))
            faltas[pid] = e
        plays.append(e)
    for e in faltas.values():   # «Foul by …» delante: así se sabe quién la hace y dónde
        e["txt"] = " ".join(sorted(e.pop("_l"), key=lambda x: not x.startswith("Foul by")))
    return {"plays": plays, "v": 2}


def fetch(event_id: str, final: bool = True, rehacer: bool = False) -> dict | None:
    """Jugadas de un partido (caché para siempre si ya terminó; `rehacer` la vuelve a bajar)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{event_id}.json"
    if final and path.exists() and not rehacer:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    for i in range(3):
        try:
            r = requests.get(f"{config.ESPN_BASE}/summary", params={"event": event_id}, headers=UA, timeout=25)
            if r.status_code == 200:
                out = _compact(r.json())
                if final and out["plays"]:
                    path.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
                return out
        except requests.RequestException:
            pass
        time.sleep(2 * (i + 1))
    return None


def collect(first_season: str | None = None, pause: float = 0.25, verbose: bool = True) -> int:
    """Descarga las jugadas de todos los partidos jugados que aún no están en caché."""
    m = db.load_matches()
    ev = db.load_table("espn_events")
    ev = ev[ev.match_id.isin(set(m[m.played].match_id))]
    if first_season:
        ev = ev[ev.match_id.str[:7] >= first_season]
    CACHE.mkdir(parents=True, exist_ok=True)
    have = {p.stem for p in CACHE.glob("*.json")}
    todo = [str(e) for e in ev.event_id.astype(str) if str(e) not in have]
    if verbose:
        print(f"{config.LEAGUE_SHORT}: {len(todo)} partidos por descargar ({len(have)} ya en caché)", flush=True)
    n = 0
    for i, e in enumerate(todo, 1):
        if fetch(e):
            n += 1
        if verbose and i % 200 == 0:
            print(f"  {i}/{len(todo)}", flush=True)
        time.sleep(pause)
    return n


def recollect(first_season: str, pause: float = 0.3, verbose: bool = True) -> int:
    """Vuelve a bajar los partidos cuya caché es anterior al arreglo de las faltas (sin «v»: cada falta dos veces
    y la mitad sin ubicación). Si ESPN no devuelve jugadas, se queda la caché que había."""
    m = db.load_matches()
    ev = db.load_table("espn_events")
    ev = ev[ev.match_id.isin(set(m[m.played & (m.season >= first_season)].match_id))]
    todo = []
    for e in ev.event_id.astype(str):
        path = CACHE / f"{e}.json"
        try:
            if path.exists() and json.loads(path.read_text(encoding="utf-8")).get("v", 1) >= 2:
                continue
        except json.JSONDecodeError:
            pass
        todo.append(e)
    if verbose:
        print(f"{config.LEAGUE_SHORT}: {len(todo)} partidos por volver a bajar", flush=True)
    n = 0
    for i, e in enumerate(todo, 1):
        out = fetch(e, rehacer=True)
        n += int(bool(out and out.get("plays")))
        if verbose and i % 100 == 0:
            print(f"  {i}/{len(todo)} ({n} bien)", flush=True)
        time.sleep(pause)
    return n


# ---------------------------------------------------------------------------- tiros
OWN_TEAM_IS_PLAYER = False  # en «Own Goal» el equipo de la jugada es el que se beneficia (comprobado con el marcador)
ZONES = [("six yard box", "area_pequena"), ("very close range", "area_pequena"), ("penalty", "penalti"),
         ("centre of the box", "area_centro"), ("left side of the box", "area_lado"), ("right side of the box", "area_lado"),
         # «from a difficult angle and long range» es un tiro de lejos (suele ser una falta lateral): manda la distancia
         ("long range", "lejos"), ("difficult angle", "angulo"), ("outside the box", "fuera_area"),
         ("more than 35 yards", "lejos"), ("own half", "lejos")]


def shot_features(txt: str, t: str) -> dict:
    s = txt.lower()
    body = "cabeza" if "header" in s or "Header" in t else ("izquierda" if "left footed" in s else ("derecha" if "right footed" in s else "otra"))
    zone = next((z for k, z in ZONES if k in s), "otra")
    if "penalty" in t.lower() or "penalty" in s and "box" not in s:
        zone = "penalti"
    # los goles de falta directa vienen sin zona («from a free kick with a right footed shot to the top left corner») y
    # las faltas falladas con ella («from outside the box ... from a direct free kick»): sin esto la zona «otra» era
    # casi toda goles y cada gol de falta valía un xG cercano a 1
    if zone == "otra" and "from a free kick" in s:
        zone = "fuera_area"
    if "with a cross" in s:
        assist = "centro"
    elif "through ball" in s:
        assist = "pase_filtrado"
    elif "headed pass" in s:
        assist = "pase_cabeza"
    elif "following a corner" in s or "from a corner" in s:
        assist = "corner"
    elif "following a set piece" in s or "set piece situation" in s or "free kick" in s:
        assist = "balon_parado"
    elif "fast break" in s:
        assist = "contraataque"
    elif "assisted by" in s:
        assist = "pase"
    else:
        assist = "sin_asistencia"
    # La situación sale del texto y no de la asistencia: «with a cross following a set piece situation» es balón
    # parado aunque la asistencia sea un centro (antes se iba a «juego»: 1.597 tiros de Primera, un 12 % del canal), y
    # «to the bottom left corner ... Goal awarded following VAR Review» no es un córner (64 goles).
    if "fast break" in s:
        situation = "contraataque"
    elif "following a corner" in s or "from a corner" in s:
        situation = "corner"
    elif "following a set piece" in s or "set piece situation" in s or "free kick" in s:
        situation = "balon_parado"
    elif zone == "penalti":
        situation = "penalti"
    else:
        situation = "juego"
    outcome = ("gol" if ("Goal" in t or "Penalty - Scored" in t) and "Own" not in t else
               "puerta" if "On Target" in t or "Saved" in t else "bloqueado" if "Blocked" in t else
               "palo" if "Woodwork" in t or "hits the" in s and ("post" in s or "bar" in s) else "fuera")
    lado = "izq" if "left side" in s or "left wing" in s else ("der" if "right side" in s or "right wing" in s else "centro")
    return {"cuerpo": body, "zona": zone, "asistencia": assist, "situacion": situation, "resultado": outcome, "lado": lado}


def _minute(p: dict) -> float:
    sec = p.get("sec")
    if sec is not None:
        return float(sec) / 60
    mm = re.match(r"(\d+)", str(p.get("min") or ""))
    return float(mm.group(1)) if mm else float("nan")


def _con_lo_anterior(tabla: str, nueva: pd.DataFrame, hechos: set, validos: set) -> pd.DataFrame:
    try:
        v = db.load_table(tabla)
    except Exception:
        return nueva
    v = v[~v.match_id.isin(hechos) & v.match_id.isin(validos)]
    if v.empty:
        return nueva
    return pd.concat([v, nueva], ignore_index=True) if len(nueva) else v.reset_index(drop=True)


def build_tables(verbose: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Tablas pbp_shots (un tiro por fila) y pbp_events (faltas, fueras de juego, córners, regates, tarjetas)
    con el marcador de cada momento, para todos los partidos con jugadas en caché."""
    m = db.load_matches()
    ev = db.load_table("espn_events")
    ev = ev[ev.match_id.isin(set(m.match_id))]
    info = m.set_index("match_id")
    shots, evs, goals, check = [], [], [], [0, 0]
    hechos = set()
    for mid, eid in zip(ev.match_id, ev.event_id.astype(str)):
        path = CACHE / f"{eid}.json"
        if not path.exists() or mid not in info.index:
            continue
        r = info.loc[mid]
        try:
            plays = json.loads(path.read_text(encoding="utf-8"))["plays"]
        except Exception:
            continue
        hechos.add(mid)
        gh = ga = 0
        vistas = set()
        for p in plays:
            t, team = p["t"], p["team"]
            if t == "Foul":   # caché antigua: la misma falta viene dos veces con el mismo texto
                k = p.get("id") or (p["txt"], team, p.get("sec"), tuple(p.get("who") or []))
                if k in vistas:
                    continue
                vistas.add(k)
            side = "home" if team == r.home else ("away" if team == r.away else None)
            mn = _minute(p)
            state = (gh - ga) if side == "home" else (ga - gh) if side == "away" else 0
            # las jugadas «VAR - Goal Awarded / Not Awarded» son la decisión, no un tiro ni otro gol: hasta 2021-22 la
            # narración las trae además del gol y contarlas daba un tiro y un gol de más (157 partidos de Primera)
            var = t.startswith("VAR")
            is_shot = ("Shot" in t or "Goal" in t or ("Penalty" in t and "Awarded" not in t)) and "Own Goal" not in t and not var
            if is_shot and side:
                f = shot_features(p["txt"], t)
                shots.append({"match_id": mid, "season": r.season, "team": team, "side": side,
                              "rival": r.away if side == "home" else r.home, "jugador": (p["who"] or [None])[0],
                              "asistente": p["who"][1] if len(p["who"]) > 1 else None, "minuto": mn, "parte": p["per"],
                              "estado": max(-3, min(3, state)), "x": p["x"], "y": p["y"], **f})
            elif t in ("Foul", "Offside", "Corner Awarded", "Take On", "Yellow Card", "Red Card", "Handball"):
                txt = p["txt"]
                det = ""
                if t == "Foul":
                    det = ("campo_rival" if "in the defensive half" in txt else "campo_propio" if "in the attacking half" in txt
                           else "banda" if "wing" in txt else "penalti" if "Penalty conceded" in txt
                           else "falta" if txt.startswith("Foul by") else "")
                elif t in ("Offside", "Corner Awarded"):   # el equipo va en el texto («Offside, X.» / «Corner, X.»)
                    mm = re.match(r"(?:Offside|Corner),\s+([^.]+)\.", txt)
                    if mm:
                        team = canonical(mm.group(1).strip())
                        side = "home" if team == r.home else ("away" if team == r.away else None)
                        state = (gh - ga) if side == "home" else (ga - gh) if side == "away" else 0
                if side:
                    evs.append({"match_id": mid, "season": r.season, "team": team, "side": side, "tipo": t, "detalle": det,
                                "minuto": mn, "estado": max(-3, min(3, state)), "x": p["x"], "y": p["y"]})
            if ("Goal" in t or "Penalty - Scored" in t) and side and not var:
                own = "Own Goal" in t
                # gol en propia: el texto dice «Own Goal by X, Equipo»; suma al rival de ese equipo
                scorer_side = ({"home": "away", "away": "home"}[side] if own and OWN_TEAM_IS_PLAYER else side)
                if scorer_side == "home":
                    gh += 1
                else:
                    ga += 1
                goals.append({"match_id": mid, "minuto": mn, "side": scorer_side, "propia": own})
        check[0] += 1
        check[1] += int(r.played and (gh, ga) != (int(r.fthg), int(r.ftag)))
    S, E, G = pd.DataFrame(shots), pd.DataFrame(evs), pd.DataFrame(goals)
    # Los partidos sin narración en el disco conservan lo que ya había en la base: en un contenedor nuevo solo se baja la
    # temporada en curso, y rehacer las tablas borraba las anteriores (29/12/2026: de 100.368 tiros quedaban 4.725)
    S, E, G = (_con_lo_anterior(n, d, hechos, set(info.index)) for n, d in (("pbp_shots", S), ("pbp_events", E), ("pbp_goals", G)))
    with db.connect() as con:
        S.to_sql("pbp_shots", con, if_exists="replace", index=False)
        E.to_sql("pbp_events", con, if_exists="replace", index=False)
        G.to_sql("pbp_goals", con, if_exists="replace", index=False)
    if verbose:
        print(f"  marcador reconstruido distinto del real en {check[1]} de {check[0]} partidos")
    if verbose:
        print(f"{config.LEAGUE_SHORT}: {len(S)} tiros y {len(E)} acciones en {S.match_id.nunique() if len(S) else 0} partidos")
    return S, E
