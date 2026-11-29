"""Persistencia en SQLite: partidos, predicciones (inmutables) y ejecuciones."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager

import pandas as pd

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS predictions (
    match_id    TEXT NOT NULL,
    kind        TEXT NOT NULL,      -- 'backtest' | 'live'
    model       TEXT NOT NULL,      -- 'dc' | 'ml' | 'blend'
    market      TEXT NOT NULL,      -- '1X2', 'OU25', 'BTTS', 'SCORE', 'EXP', ...
    outcome     TEXT NOT NULL,      -- 'H','D','A','over','under','yes','no','2-1', 'home_goals'...
    value       REAL NOT NULL,      -- probabilidad (o valor esperado si market='EXP')
    created_at  TEXT NOT NULL,      -- momento en que se emitió la predicción (antes del partido)
    run_id      TEXT NOT NULL,
    PRIMARY KEY (match_id, kind, model, market, outcome, run_id)
);
CREATE INDEX IF NOT EXISTS ix_pred_match ON predictions(match_id, kind);
CREATE TABLE IF NOT EXISTS runs (
    run_id      TEXT PRIMARY KEY,
    kind        TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    notes       TEXT
);
CREATE TABLE IF NOT EXISTS catalog (
    match_id TEXT NOT NULL, kind TEXT NOT NULL, run_id TEXT NOT NULL, created_at TEXT NOT NULL,
    market TEXT NOT NULL, outcome TEXT NOT NULL,
    prob_raw REAL NOT NULL,      -- probabilidad del modelo antes de calibrar
    prob REAL NOT NULL,          -- probabilidad final (calibrada con lo aprendido)
    result TEXT                  -- win / lose / void cuando se conoce el resultado
);
CREATE INDEX IF NOT EXISTS ix_cat ON catalog(kind, match_id);
CREATE TABLE IF NOT EXISTS picks (
    kind TEXT NOT NULL, run_id TEXT NOT NULL, created_at TEXT NOT NULL,
    ptype TEXT NOT NULL,         -- seguro / combinada1..3 / valor
    match_id TEXT, legs TEXT NOT NULL, odds REAL NOT NULL, prob REAL,
    result TEXT, profit REAL     -- liquidación: win / lose / void y beneficio por unidad
);
CREATE TABLE IF NOT EXISTS player_preds (
    kind TEXT NOT NULL, run_id TEXT NOT NULL, created_at TEXT NOT NULL, match_id TEXT NOT NULL,
    player_id TEXT, jugador TEXT, team_side TEXT, market TEXT NOT NULL, prob REAL NOT NULL, result TEXT
);
CREATE TABLE IF NOT EXISTS calibrators (
    run_id TEXT NOT NULL, market TEXT NOT NULL, a REAL, b REAL, n INTEGER, created_at TEXT
);
CREATE TABLE IF NOT EXISTS recaps (
    created_at TEXT NOT NULL, title TEXT, payload TEXT
);
CREATE TABLE IF NOT EXISTS blend_weights (
    run_id      TEXT NOT NULL,
    market      TEXT NOT NULL,
    w_dc        REAL NOT NULL,
    n_samples   INTEGER NOT NULL,
    created_at  TEXT NOT NULL
);
"""


@contextmanager
def connect():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(config.DB_PATH)
    try:
        con.executescript(SCHEMA)
        yield con
        con.commit()
    finally:
        con.close()


def save_matches(df: pd.DataFrame) -> None:
    out = df.copy()
    out["date"] = out["date"].dt.strftime("%Y-%m-%d")
    with connect() as con:
        out.to_sql("matches", con, if_exists="replace", index=False)


def load_matches() -> pd.DataFrame:
    with connect() as con:
        df = pd.read_sql("SELECT * FROM matches", con)
    df["date"] = pd.to_datetime(df["date"])
    df["played"] = df["played"].astype(bool)
    return df


def save_predictions(rows: pd.DataFrame, run_id: str, kind: str, notes: str = "") -> None:
    if rows.empty:
        return
    now = pd.Timestamp.now(tz="UTC").isoformat()
    rows = rows.assign(kind=kind, run_id=run_id)
    if "created_at" not in rows:
        rows["created_at"] = now
    with connect() as con:
        con.execute("INSERT OR REPLACE INTO runs VALUES (?,?,?,?)", (run_id, kind, now, notes))
        rows[["match_id", "kind", "model", "market", "outcome", "value", "created_at", "run_id"]] \
            .to_sql("predictions", con, if_exists="append", index=False)


def clear_kind(kind: str) -> None:
    with connect() as con:
        con.execute("DELETE FROM predictions WHERE kind=?", (kind,))
        con.execute("DELETE FROM runs WHERE kind=?", (kind,))


def load_predictions(kind: str | None = None) -> pd.DataFrame:
    q, p = "SELECT * FROM predictions", ()
    if kind:
        q, p = q + " WHERE kind=?", (kind,)
    with connect() as con:
        return pd.read_sql(q, con, params=p)


def save_blend_weights(run_id: str, weights: dict[str, tuple[float, int]]) -> None:
    now = pd.Timestamp.now(tz="UTC").isoformat()
    with connect() as con:
        con.executemany("INSERT INTO blend_weights VALUES (?,?,?,?,?)",
                        [(run_id, m, w, n, now) for m, (w, n) in weights.items()])


def clear_table_kind(table: str, kind: str) -> None:
    with connect() as con:
        con.execute(f"DELETE FROM {table} WHERE kind=?", (kind,))


def append(table: str, df: pd.DataFrame) -> None:
    if df is None or df.empty:
        return
    with connect() as con:
        have = [r[1] for r in con.execute(f"PRAGMA table_info({table})").fetchall()]
        for c in df.columns:   # columnas nuevas (p. ej. cuotas de bet365): se añaden a la tabla existente
            if have and c not in have:
                con.execute(f'ALTER TABLE {table} ADD COLUMN "{c}"')
        df.to_sql(table, con, if_exists="append", index=False, chunksize=50000)


def query(sql: str, params=()) -> pd.DataFrame:
    with connect() as con:
        return pd.read_sql(sql, con, params=params)


def execute_many(sql: str, rows) -> None:
    with connect() as con:
        con.executemany(sql, rows)


def save_table(name: str, df: pd.DataFrame) -> None:
    with connect() as con:
        df.to_sql(name, con, if_exists="replace", index=False)


def load_table(name: str) -> pd.DataFrame | None:
    with connect() as con:
        ok = con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
        return pd.read_sql(f"SELECT * FROM {name}", con) if ok else None
