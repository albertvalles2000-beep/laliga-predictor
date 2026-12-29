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
# y la nota de cada lectura (`lectura_eval`): en un contenedor nuevo se tardaba más de 20 minutos en rehacerla (29/12/2026);
# `player_preds`, los mercados de jugador emitidos, que se perdían con el contenedor
EXTRA_TABLES = ["pbp_shots", "pbp_events", "pbp_goals", "lectura_eval", "player_preds"]
CATEGORICAL = {"kind", "model", "market", "outcome", "run_id", "result", "ptype", "created_at"}


def _encoge(path, n: int) -> bool:
    """¿La copia guardada tiene bastante más de lo que hay ahora en la base? Entonces no se pisa: casi siempre es un contenedor
    nuevo a medio cargar (29/12/2026: la narración de once temporadas estuvo a punto de quedarse en la actual)."""
    import pyarrow.parquet as pq
    if not path.exists():
        return False
    antes = pq.ParquetFile(path).metadata.num_rows
    if n >= 0.9 * antes or antes < 100:
        return False
    print(f"[aviso] {path.name}: la base tiene {n} filas y la copia guardada {antes}; no se pisa. Si es a propósito, borra antes la copia.")
    return True


def export() -> dict:
    STORE.mkdir(parents=True, exist_ok=True)
    sizes = {}
    for t in TABLES:
        df = db.query(f"SELECT * FROM {t}")
        for c in df.columns:
            if c in CATEGORICAL:
                df[c] = df[c].astype("category")
        path = STORE / f"{t}.parquet"
        if _encoge(path, len(df)):
            continue
        df.to_parquet(path, compression="zstd", index=False)
        sizes[t] = path.stat().st_size
    for t in EXTRA_TABLES:
        try:
            df = db.query(f"SELECT * FROM {t}")
        except Exception:
            continue
        path = STORE / f"{t}.parquet"
        if _encoge(path, len(df)):
            continue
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
