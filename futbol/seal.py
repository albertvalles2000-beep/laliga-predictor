"""Sellado de previas: prueba de que una predicción no se modificó después de emitirla.

Al guardar cada predicción en vivo se calcula una huella SHA-256 de su contenido exacto (los
312 pronósticos de cada partido y las recomendaciones) y se añade a data/seals.jsonl, que se
sube a GitHub en el mismo momento. El commit de GitHub fija una fecha externa: si alguien
cambiara después una probabilidad en la base de datos, la huella ya no coincidiría.

    python -m futbol verificar        # recalcula todas las huellas y las compara
"""
from __future__ import annotations

import hashlib
import json

import pandas as pd

from . import config, db

PATH = config.DATA_DIR / "seals.jsonl"


def _payload(run_id: str, created_at: str, cat: pd.DataFrame, picks: pd.DataFrame,
             players: pd.DataFrame | None = None) -> bytes:
    c = cat[["match_id", "market", "outcome", "prob_raw", "prob"]].copy()
    c["prob_raw"] = c.prob_raw.astype(float).round(10)
    c["prob"] = c.prob.astype(float).round(10)
    c = c.sort_values(["match_id", "market", "outcome"]).values.tolist()
    p = picks[["ptype", "match_id", "legs", "odds", "prob"]].copy()
    p["odds"] = p.odds.astype(float).round(10)
    p["prob"] = p.prob.astype(float).round(10)
    p = p.fillna("").astype(str).sort_values(["ptype", "match_id", "legs"]).values.tolist()
    doc = {"run_id": run_id, "created_at": created_at, "catalog": c, "picks": p}
    if players is not None and not players.empty:
        j = players[["match_id", "jugador", "market", "prob"]].copy()
        j["prob"] = j.prob.astype(float).round(10)
        doc["jugadores"] = j.astype(str).sort_values(["match_id", "jugador", "market"]).values.tolist()
    return json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def seal(run_id: str, created_at: str, cat: pd.DataFrame, picks: pd.DataFrame,
         players: pd.DataFrame | None = None) -> str:
    h = hashlib.sha256(_payload(run_id, created_at, cat, picks, players)).hexdigest()
    rec = {"run_id": run_id, "created_at": created_at, "sha256": h, "n_pronosticos": int(len(cat)),
           "n_recomendaciones": int(len(picks)), "partidos": sorted(set(cat.match_id))}
    PATH.parent.mkdir(parents=True, exist_ok=True)
    with PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return h


def load() -> list[dict]:
    try:
        return [json.loads(l) for l in PATH.read_text(encoding="utf-8").splitlines() if l.strip()]
    except FileNotFoundError:
        return []


def verify() -> pd.DataFrame:
    """Recalcula la huella de cada previa sellada a partir de la base de datos."""
    out = []
    for rec in load():
        cat = db.query("SELECT match_id, market, outcome, prob_raw, prob FROM catalog WHERE kind='live' AND run_id=?",
                       (rec["run_id"],))
        pk = db.query("SELECT ptype, match_id, legs, odds, prob FROM picks WHERE kind='live' AND run_id=?",
                      (rec["run_id"],))
        jp = db.query("SELECT match_id, jugador, market, prob FROM player_preds WHERE kind='live' AND run_id=?",
                      (rec["run_id"],))
        h = hashlib.sha256(_payload(rec["run_id"], rec["created_at"], cat, pk, jp)).hexdigest()
        out.append({"run_id": rec["run_id"], "emitida": rec["created_at"][:19], "partidos": len(rec["partidos"]),
                    "estado": "intacta" if h == rec["sha256"] else ("sin datos" if cat.empty else "MODIFICADA")})
    return pd.DataFrame(out)
