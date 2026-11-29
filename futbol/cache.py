"""Caché en disco de cálculos pesados que no cambian mientras no haya resultados nuevos."""
from __future__ import annotations

import hashlib
import pickle

from . import config

DIR = config.RAW_DIR / "cache"


def _path(name: str):
    return DIR / f"{name}.pkl"


def get(name: str, key: str):
    p = _path(name)
    if not p.exists():
        return None
    try:
        with p.open("rb") as fh:
            c = pickle.load(fh)
        return c["value"] if c.get("key") == key else None
    except Exception:
        return None


def put(name: str, key: str, value) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    with _path(name).open("wb") as fh:
        pickle.dump({"key": key, "value": value}, fh, protocol=pickle.HIGHEST_PROTOCOL)


def peek(name: str):
    """El último valor guardado con ese nombre, sea cual sea su clave (o None)."""
    p = _path(name)
    if not p.exists():
        return None
    try:
        with p.open("rb") as fh:
            return pickle.load(fh).get("value")
    except Exception:
        return None


def key(*parts) -> str:
    return hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()
