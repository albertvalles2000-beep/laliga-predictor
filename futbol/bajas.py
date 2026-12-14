"""Bajas y alineaciones.

Mientras no haya una fuente automática de alineaciones accesible, las bajas se registran a mano
(lesionados, sancionados, o titulares que no salen en el once confirmado):

    python -m futbol bajas add "Real Madrid" "Mbappé" DEL clave --fuente <enlace> --motivo "Lesión muscular en el muslo"
    python -m futbol bajas add "Valencia" "Mosquera" DEF titular --fuente <enlace> --motivo "Rotura de ligamento" --hasta 2027-03-15
    python -m futbol bajas hasta "Valencia" "Mosquera" 2027-03-15      (pone o cambia la fecha de vuelta de una baja ya apuntada)
    python -m futbol bajas list
    python -m futbol bajas clear

Cada baja ajusta los goles esperados del partido. Los ajustes son heurísticos (de la literatura
sobre impacto de jugadores) hasta tener histórico de alineaciones con el que estimarlos:
  - atacante (DEL) o centrocampista (MED) ausente  -> baja la producción de goles de su equipo
  - defensa (DEF) o portero (POR) ausente          -> sube la del rival
Una baja caduca después del siguiente partido de ese equipo, salvo que lleve fecha de vuelta (`--hasta`, la que da la
fuente): entonces sigue hasta esa fecha aunque el equipo juegue (pedido el 10/12/2026 para las lesiones largas).
"""
from __future__ import annotations

import json

import pandas as pd

from . import config
from .teams import canonical

PATH = config.DATA_DIR / "bajas.json"
# (efecto sobre goles propios, efecto sobre goles del rival) según posición e importancia
IMPACT = {
    ("DEL", "clave"): (-0.09, 0.0), ("DEL", "titular"): (-0.04, 0.0), ("DEL", "rotacion"): (-0.01, 0.0),
    ("MED", "clave"): (-0.05, 0.03), ("MED", "titular"): (-0.025, 0.015), ("MED", "rotacion"): (-0.01, 0.0),
    ("DEF", "clave"): (0.0, 0.06), ("DEF", "titular"): (0.0, 0.03), ("DEF", "rotacion"): (0.0, 0.01),
    ("POR", "clave"): (0.0, 0.08), ("POR", "titular"): (0.0, 0.04), ("POR", "rotacion"): (0.0, 0.0),
}
CAP = 0.25


def load() -> list[dict]:
    try:
        return json.loads(PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save(items: list[dict]) -> None:
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def _fecha(x: str) -> str:
    try:
        return pd.Timestamp(x).strftime("%Y-%m-%d")
    except Exception:
        raise ValueError(f"fecha de vuelta no válida: {x!r} (escríbela AAAA-MM-DD)")


def sigue(b: dict, fecha) -> bool:
    """¿Sigue de baja en esa fecha? Sin fecha de vuelta, sí (caduca con `expire`); con ella, hasta ese día incluido."""
    if not b.get("hasta"):
        return True
    f = pd.Timestamp(fecha)
    f = f.tz_localize(None) if f.tzinfo else f
    return f.normalize() <= pd.Timestamp(b["hasta"])


def add(team: str, player: str, pos: str, importance: str, fuente: str | None = None, motivo: str | None = None,
        hasta: str | None = None, fuentes: list[str] | None = None) -> dict:
    pos, importance = pos.upper(), importance.lower().replace("ó", "o")
    if (pos, importance) not in IMPACT:
        raise ValueError("posición: POR/DEF/MED/DEL; importancia: clave/titular/rotacion")
    item = {"equipo": canonical(team), "jugador": player, "pos": pos, "importancia": importance,
            "desde": pd.Timestamp.today().strftime("%Y-%m-%d")}
    if fuente:
        item["fuente"] = fuente
    if fuentes and len([f for f in fuentes if f]) > 1:     # las que la confirman (14/12/2026: tres medios si no hay oficial)
        item["fuentes"] = [f for f in fuentes if f]
    if motivo:      # qué tiene, en pocas palabras («Lesión muscular en el muslo», «Fractura de tibia y peroné»): se enseña en el panel
        item["motivo"] = motivo.strip().rstrip(".")
    if hasta:       # fecha de vuelta que da la fuente: la baja no caduca antes
        item["hasta"] = _fecha(hasta)
    items = load() + [item]
    save(items)
    return item


def set_hasta(team: str, player: str, hasta: str) -> int:
    """Pone (o cambia) la fecha de vuelta de una baja ya apuntada. Devuelve cuántas entradas ha tocado."""
    t, q, h, n = canonical(team), player.lower(), _fecha(hasta), 0
    items = load()
    for b in items:
        if b["equipo"] == t and b["jugador"].lower() == q:
            b["hasta"] = h
            n += 1
    if n:
        save(items)
    return n


def clear(team: str | None = None) -> None:
    save([] if team is None else [b for b in load() if b["equipo"] != canonical(team)])


def active_for(team: str, match_date: pd.Timestamp) -> list[dict]:
    return [b for b in load() if b["equipo"] == team and pd.Timestamp(b["desde"]) <= match_date + pd.Timedelta(days=1)
            and sigue(b, match_date)]


def multipliers(home: str, away: str, match_date: pd.Timestamp,
                extra: list[dict] | None = None) -> tuple[float, float, list[dict]]:
    """Factores multiplicativos para λ local y λ visitante (bajas manuales + `extra`,
    p. ej. las deducidas del once confirmado; sin duplicar jugadores)."""
    own = {home: 0.0, away: 0.0}
    opp = {home: 0.0, away: 0.0}
    used = []
    for team in (home, away):
        items = active_for(team, match_date)
        seen = {b["jugador"].lower() for b in items}
        items += [b for b in (extra or []) if b["equipo"] == team and b["jugador"].lower() not in seen]
        for b in items:
            if b.get("banquillo"):      # titular habitual que empieza en el banquillo: no es baja
                continue
            o, r = IMPACT[(b["pos"], b["importancia"])]
            own[team] += o
            opp[team] += r
            used.append(b)
    clip = lambda x: max(-CAP, min(CAP, x))
    mh = 1 + clip(own[home] + opp[away])
    ma = 1 + clip(own[away] + opp[home])
    return mh, ma, used


def expire(matches: pd.DataFrame) -> int:
    """Elimina bajas cuyo equipo ya ha jugado (con resultado) después de registrarlas. Las que llevan fecha de vuelta
    siguen hasta ese día, juegue o no el equipo."""
    items, keep = load(), []
    played = matches[matches.played]
    hoy = pd.Timestamp.today().normalize()
    for b in items:
        if b.get("hasta"):
            if hoy <= pd.Timestamp(b["hasta"]):
                keep.append(b)
            continue
        t, since = b["equipo"], pd.Timestamp(b["desde"])
        later = played[((played.home == t) | (played.away == t)) & (played.date >= since)]
        if later.empty:
            keep.append(b)
    save(keep)
    return len(items) - len(keep)


# ----------------------------------------------------------------------------
# Árbitro designado (se registra en el pre-partido cuando se publica la designación)
# ----------------------------------------------------------------------------
REF_PATH = config.DATA_DIR / "arbitros.json"


def set_referee(match_id: str, referee: str) -> None:
    try:
        d = json.loads(REF_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        d = {}
    d[match_id] = referee
    REF_PATH.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def referees_override() -> dict:
    try:
        return json.loads(REF_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
