"""Fuerza de ataque y defensa de cada equipo: un Poisson por equipo mezclado con el modelo de mercados (córners).

log(media) = constante + local + ataque del equipo + defensa del rival, con ridge (penalización `RIDGE` × media de la
cifra: equivale a tantos «partidos» de prior) y los partidos pesados por antigüedad (0,5^(días / `VIDA_DIAS`)). Se ajusta
en cada predicción solo con partidos anteriores a la fecha de referencia; no se guarda.

Prueba del 22/12/2026 (sección 6 del manual; protocolo experimento-motor). Segunda confirmación, con temporadas que no se
habían mirado y las constantes fijadas antes: Primera 2015-16 a 2018-19 (A) y 2019-20 a 2021-22 (B), contra la base de
producción (una semilla, reentrenada cada 4 semanas), córners de cada equipo:
- error cuadrático medio -1,93 % (A) y -1,22 % (B); log-verosimilitud (binomial negativa) +10,2 y +6,5 milésimas;
- log-loss de las líneas de córners ya calibradas -0,78 % y -0,36 % (también mejora con los calibradores del modelo de
  antes, que son los que hay en vivo: -0,78 % y -0,39 %);
- error de calibración entre 0,55 y 0,85: 1,10 → 0,93 puntos (A) y 1,03 → 1,35 (B), dentro del límite de +0,5.
Tiros a puerta NO entra: mejora el error y el log-loss, pero empeora la calibración (+1,18 y +0,74 puntos). En Segunda
tampoco: no hay temporadas sin mirar con las que confirmarlo.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import SEGUNDA

PESO = 0.5           # mezcla: modelo^(1-PESO) × Poisson^PESO
VIDA_DIAS = 365      # vida media del peso de cada partido
RIDGE = 5            # penalización de ataque y defensa = RIDGE × media de la cifra
CIFRAS = ("hc", "ac")
ACTIVO = not SEGUNDA

PARES = {("hc", "ac"): ("hc", "ac")}   # cifras (local, visitante) -> columnas de `matches`
PESO_MINIMO = 0.02   # los partidos que pesan menos (más de 5 años y medio) no cuentan
PARTIDOS_MINIMOS = 200
ITERACIONES, TOLERANCIA = 50, 1e-8


def _ajusta(local: np.ndarray, fuera: np.ndarray, y_local: np.ndarray, y_fuera: np.ndarray, peso: np.ndarray,
            n_equipos: int) -> np.ndarray | None:
    """Newton para [constante, local, ataque..., defensa...]. None si no converge."""
    T, n = n_equipos, len(local)
    P = 2 + 2 * T
    y, w = np.r_[y_local, y_fuera], np.r_[peso, peso]
    idx = np.stack([np.zeros(2 * n, int), np.ones(2 * n, int), 2 + np.r_[local, fuera], 2 + T + np.r_[fuera, local]], 1)
    val = np.ones((2 * n, 4))
    val[n:, 1] = 0.0                       # la fila del visitante no lleva el término de local
    pares = (idx[:, :, None] * P + idx[:, None, :]).ravel()
    cruz = val[:, :, None] * val[:, None, :]
    media = float(np.sum(w * y) / w.sum())
    if not media > 0:
        return None
    ridge = np.full(P, RIDGE * media)
    ridge[:2] = 1e-8
    beta = np.zeros(P)
    beta[0] = np.log(media)
    for _ in range(ITERACIONES):
        mu = np.exp(np.clip((beta[idx] * val).sum(1), -5, 6))
        g = np.bincount(idx.ravel(), ((w * (y - mu))[:, None] * val).ravel(), P) - ridge * beta
        H = np.bincount(pares, ((w * mu)[:, None, None] * cruz).ravel(), P * P).reshape(P, P)
        H[np.diag_indices(P)] += ridge
        try:
            paso = np.linalg.solve(H, g)
        except np.linalg.LinAlgError:
            return None
        s = np.abs(paso).max()
        if not np.isfinite(s):
            return None
        beta = beta + paso * min(1.0, 0.5 / max(s, 1e-12))
        if s < TOLERANCIA:
            return beta
    return None


def esperado(objetivo: pd.DataFrame, matches: pd.DataFrame, ref_date: pd.Timestamp,
             columnas: tuple[str, str]) -> pd.DataFrame | None:
    """Media del Poisson para cada partido de `objetivo` (índice match_id; columnas 0 local, 1 visitante), con los
    partidos jugados antes de `ref_date`. Un equipo sin historial tiene efecto 0. None si faltan datos o no converge."""
    ch, ca = columnas
    if ch not in matches or ca not in matches:
        return None
    m = matches[matches.played.astype(bool) & (matches.date < ref_date) & matches[ch].notna() & matches[ca].notna()]
    m = m.sort_values(["date", "match_id"])
    peso = 0.5 ** ((ref_date - m.date).dt.days.to_numpy(float) / VIDA_DIAS)
    m, peso = m[peso > PESO_MINIMO], peso[peso > PESO_MINIMO]
    if len(m) < PARTIDOS_MINIMOS:
        return None
    equipos = sorted(set(m.home) | set(m.away) | set(objetivo.home) | set(objetivo.away))
    num = {t: i for i, t in enumerate(equipos)}
    T = len(equipos)
    beta = _ajusta(m.home.map(num).to_numpy(), m.away.map(num).to_numpy(), m[ch].to_numpy(float),
                   m[ca].to_numpy(float), peso, T)
    if beta is None:
        return None
    h, a = objetivo.home.map(num).to_numpy(), objetivo.away.map(num).to_numpy()
    out = pd.DataFrame({0: np.exp(beta[0] + beta[1] + beta[2 + h] + beta[2 + T + a]),
                        1: np.exp(beta[0] + beta[2 + a] + beta[2 + T + h])}, index=objetivo.match_id.to_numpy())
    return out


def mezcla(filas: pd.DataFrame, objetivo: pd.DataFrame, matches: pd.DataFrame, ref_date: pd.Timestamp) -> pd.DataFrame:
    """`filas`: lo que devuelve `MLModels.predict(objetivo)`. Cambia las medias (`market='EXP'`) de `CIFRAS` por
    modelo^(1-PESO) × Poisson^PESO; todo lo demás, y la dispersión, queda igual."""
    if not ACTIVO:
        return filas
    out = filas.copy()
    for cifras, columnas in PARES.items():
        if not set(cifras) <= set(CIFRAS):
            continue
        mu = esperado(objetivo, matches, pd.Timestamp(ref_date), columnas)
        if mu is None:
            continue
        for lado, cifra in enumerate(cifras):
            sel = (out.market == "EXP") & (out.outcome == cifra)
            base = out.loc[sel, "value"].to_numpy(float)
            glm = out.loc[sel, "match_id"].map(mu[lado]).to_numpy(float)
            nuevo = np.maximum(base, 1e-3) ** (1 - PESO) * np.maximum(glm, 1e-3) ** PESO
            out.loc[sel, "value"] = np.where(np.isfinite(nuevo), nuevo, base)
    return out
