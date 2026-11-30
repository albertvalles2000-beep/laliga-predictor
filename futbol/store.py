"""Persistencia portátil: exporta/importa la memoria del sistema en Parquet comprimido.

La base SQLite (cientos de MB) no cabe en git. Lo que hay que conservar —predicciones
emitidas, catálogo liquidado, recomendaciones, recaps y lo aprendido— se guarda en
data/store/*.parquet (decenas de MB). Los partidos se vuelven a descargar.
"""
from __future__ import annotations

import pandas as pd

from . import config, db

STORE = config.DATA_DIR / "store"
TABLES = ["predictions", "catalog", "picks", "calibrators", "recaps", "blend_weights", "runs"]
# narración jugada a jugada ya procesada (motor de lectura): cara de volver a descargar, se guarda tal cual
EXTRA_TABLES = ["pbp_shots", "pbp_events", "pbp_goals"]
CATEGORICAL = {"kind", "model", "market", "outcome", "run_id", "result", "ptype", "created_at"}


def export() -> dict:
    STORE.mkdir(parents=True, exist_ok=True)
    sizes = {}
    for t in TABLES:
        df = db.query(f"SELECT * FROM {t}")
        for c in df.columns:
            if c in CATEGORICAL:
                df[c] = df[c].astype("category")
        path = STORE / f"{t}.parquet"
        df.to_parquet(path, compression="zstd", index=False)
        sizes[t] = path.stat().st_size
    for t in EXTRA_TABLES:
        try:
            df = db.query(f"SELECT * FROM {t}")
        except Exception:
            continue
        path = STORE / f"{t}.parquet"
        df.to_parquet(path, compression="zstd", index=False)
        sizes[t] = path.stat().st_size
    return sizes


def restore_if_needed() -> bool:
    """Si la base no existe (entorno nuevo) pero hay exportación, la reconstruye."""
    if config.DB_PATH.exists() or not (STORE / "catalog.parquet").exists():
        return False
    with db.connect():
        pass   # crea el esquema
    for t in TABLES:
        path = STORE / f"{t}.parquet"
        if path.exists():
            df = pd.read_parquet(path)
            for c in df.columns:
                if isinstance(df[c].dtype, pd.CategoricalDtype):
                    df[c] = df[c].astype(object)
            db.append(t, df)
    with db.connect() as con:
        for t in EXTRA_TABLES:
            path = STORE / f"{t}.parquet"
            if path.exists():
                pd.read_parquet(path).to_sql(t, con, if_exists="replace", index=False)
    return True
