"""Modelos de machine learning sobre las variables pre-partido.

- Clasificadores (gradient boosting, LightGBM) para 1X2, más/menos 2,5 goles y ambos marcan.
- Regresores Poisson para las estadísticas de CADA equipo: córners, tarjetas, tiros, tiros a
  puerta, y totales de faltas y rojas. Con la sobredispersión estimada (binomial negativa).
Los partidos recientes pesan más (vida media configurable), porque el fútbol cambia.
"""
from __future__ import annotations

import warnings

import lightgbm as lgb
import numpy as np
import pandas as pd

from .config import SEGUNDA
from .features import feature_columns

warnings.filterwarnings("ignore", category=UserWarning)

# Muy regularizado a propósito: el fútbol tiene mucho ruido y un modelo flexible sobreajusta
# (validado en 2023-26: log-loss 1X2 0.982 -> 0.961).
CLF_PARAMS = dict(n_estimators=300, learning_rate=0.015, num_leaves=6, min_child_samples=150,
                  reg_lambda=10.0, subsample=0.8, subsample_freq=1, colsample_bytree=0.4,
                  random_state=0, verbose=-1)
REG_PARAMS = dict(objective="poisson", n_estimators=200, learning_rate=0.03, num_leaves=8,
                  min_child_samples=100, reg_lambda=5.0, subsample=0.8, subsample_freq=1,
                  colsample_bytree=0.5, random_state=0, verbose=-1)
RECENCY_HALF_LIFE_DAYS = 5 * 365
# Validado 2023-26 (entrenar con lo anterior a cada temporada y predecirla): acortar la vida media
# EMPEORA casi todos los mercados (1X2, córners, tarjetas, tiros), porque lo reciente ya entra por las
# variables (forma, Elo, estilo, once, bajas) y más historia enseña mejor cómo se traducen. Excepción
# consistente en las tres temporadas: más/menos 2,5 goles, mejor con 2 años.
HALF_LIFE_BY = {"over25": 2 * 365}

# estadística -> cómo se calcula a partir de las columnas del partido
STATS = {
    "hc": lambda d: d.hc, "ac": lambda d: d.ac,
    "hcards": lambda d: d.hy + d.hr.fillna(0), "acards": lambda d: d.ay + d.ar.fillna(0),
    "hst": lambda d: d.hst, "ast": lambda d: d.ast,
    "hs": lambda d: d.hs, "as": lambda d: d.as_,
    "fouls": lambda d: d.hf + d.af, "reds": lambda d: d.hr + d.ar,
    # ESPN (desde 2015-16 en Primera): fueras de juego, paradas del portero y posesión del local
    "hoff": lambda d: d.hoff if "hoff" in d else np.nan, "aoff": lambda d: d.aoff if "aoff" in d else np.nan,
    "hsav": lambda d: d.hsav if "hsav" in d else np.nan, "asav": lambda d: d.asav if "asav" in d else np.nan,
    "hposs": lambda d: d.hposs if "hposs" in d else np.nan,
}
CONTINUOUS = {"hposs"}   # media y desviación típica (normal), no binomial negativa

# Derbi clásico y tarjetas (experimento del 20/12/2026, sección 6 del manual; protocolo experimento-motor): en los 157
# derbis de 2015-27 se ven más tarjetas de las que espera el modelo (real/esperado 1,19; f ajustado 1,17 y 1,22 en los dos
# periodos); aplicar ×1,20 baja el ECM de los derbis un 17,9 % (2024-26) y un 4,3 % (2022-24), sube la log-verosimilitud
# +3,7 y +2,3 %, mejora en 9 de 12 temporadas y más/menos de tarjetas en derbis -11,7 y -5,9 % de log-loss. Se multiplican
# las tarjetas esperadas de los dos equipos; las faltas NO cambian. Los filiales (Real Sociedad B, Celta B...) no cuentan.
DERBI_TARJETAS = 1.20

# Final de temporada y tarjetas, solo Primera (experimento del 20/12/2026, sección 6 del manual, fila «Final de temporada y
# tarjetas»; aprobado por el usuario el mismo día): en las jornadas 32-38 el modelo espera más tarjetas de las que salen
# (real − esperado −0,33 ±0,09 por partido; real/esperado 0,935; antes, −0,00 / −0,04 / −0,03), un escalón y no una tendencia.
# Con × f desde la jornada 32 (f ajustado 0,921 en 2024-26 y 0,887 en 2022-24; fijado 0,934 con 2015-26 entero) el ECM de esos
# partidos baja un 3,39 % (2024-26) y un 1,31 % (2022-24), la log-verosimilitud sube +0,99 y +0,45 %, mejora en 9 de 11
# temporadas y, ajustado solo con 2015-22, baja un 2,16 % en 2022-26. En Segunda y Liga F, no. Se multiplican las tarjetas
# esperadas de los dos equipos (amarillas + rojas oficiales); las faltas NO cambian. No toca lo guardado del backtest.
FINAL_TARJETAS = 0.934
FINAL_DESDE_JORNADA = 32   # de 38 en Primera

# Hora y día del partido (20/12/2026): faltas del partido en Primera × factor; ECM de los partidos afectados −2,13 / −1,81 %
# (prueba 2024-26 / 2022-24), −1,29 / −1,06 % en todos, −4,0 % en 2026-27. Tarjetas, córners y Segunda, no.
HORA_FALTAS = {"temprano": 1.034, "noche": 0.975, "entre": 0.985}


def franja_dia(df: pd.DataFrame):
    """(temprano, noche, entre): booleanos por partido. Hora de Madrid: antes de las 16:00, desde las 20:00, lunes a jueves.
    Sin hora conocida no hay factor; si algo falla, todo False."""
    n = len(df)
    nada = (np.zeros(n, bool), np.zeros(n, bool), np.zeros(n, bool))
    try:
        from . import db
        from .recap import kickoff_utc
        d = df
        if "date" not in d or "time" not in d:
            m = db.load_matches()[["match_id", "date", "time"]].drop_duplicates("match_id").set_index("match_id")
            d = pd.DataFrame({"date": df.match_id.map(m.date).to_numpy(), "time": df.match_id.map(m.time).to_numpy()})
        d = pd.DataFrame({"date": pd.to_datetime(d["date"]).to_numpy(), "time": d["time"].to_numpy()})
        t = d["time"].astype(object)
        conocida = (t.notna() & t.astype(str).str.strip().ne("") & t.astype(str).str.lower().ne("nan")
                    & t.astype(str).str.lower().ne("none")).to_numpy()
        ko = kickoff_utc(d).dt.tz_convert("Europe/Madrid")
        ok = conocida & ko.notna().to_numpy()
        h = (ko.dt.hour + ko.dt.minute / 60).to_numpy(float)
        dow = ko.dt.dayofweek.to_numpy(float)
        return (ok & (h < 16), ok & (h >= 20), ok & (dow <= 3))
    except Exception:
        return nada


DERBIS_CLASICOS = {frozenset(p) for p in (
    ("Real Madrid", "Atlético de Madrid"), ("Barcelona", "Espanyol"), ("Sevilla", "Real Betis"),
    ("Athletic Club", "Real Sociedad"), ("Valencia", "Levante"), ("Valencia", "Villarreal"),
    ("Celta de Vigo", "Deportivo"), ("Sporting Gijón", "Real Oviedo"), ("Las Palmas", "Tenerife"),
    ("Zaragoza", "Huesca"), ("Málaga", "Granada"))}


def es_derbi(local: str, visitante: str) -> bool:
    """¿Es uno de los derbis clásicos (en cualquier orden y en cualquiera de las dos ligas)?"""
    return frozenset((local, visitante)) in DERBIS_CLASICOS


ARBITRO_HUECO_MAX = 0.02   # por encima, el modelo ya aprendió partidos sin árbitro (Segunda) y se le deja el hueco


# Bloques de variables de contexto y en qué modelos entran. Validado fuera de muestra
# (entreno 2005-22, prueba 2022-26): el árbitro mejora tarjetas (-1,3%) y faltas (-2,9%);
# el calendario real/viajes mejora córners; ninguno mejora 1X2 ni goles (añaden ruido).
GROUPS = {
    "once": lambda c: any(k in c for k in ("_xi_", "_rotations", "_regulars_out", "_back5", "_formation_change")),
    "estilo": lambda c: "_sty_" in c or "_con_" in c or c.endswith(("_poss_exp", "_cross_exp")),
    "duelos": lambda c: "_duel_" in c or c.endswith("_top_dribbler"),
    "motivacion": lambda c: any(k in c for k in ("gap_top4", "gap_europe", "gap_releg", "games_left",
                                                 "nothing_to_play")) or c == "derby",
    "ref": lambda c: c.startswith("ref_"),
    "cal": lambda c: any(k in c for k in ("rest_all", "next_all", "_euro", "games14_all", "euro30", "km14",
                                          "trip_km", "travel_km")),
    "wx": lambda c: c.startswith("wx_"),
    "cruces": lambda c: "_xcr_" in c,
}
# Jugadores/estilo (selección en 2022-24, confirmado en 2024-26): faltas -5,3% con el once; tarjetas del
# visitante -0,7% con los duelos por banda; tiros a puerta -1,2%; córners -0,4/-0,7%; +2,5 -0,5%.
# En 1X2 ninguno mejora fuera de muestra.
# Laboratorio dic-2026 (prueba apuntada en la sección 6 del manual; elegir en 2023-26 y confirmar en 2021-23 + 2026-27):
# cruce de estilos, árbitro x tipo de partido, once frente al habitual (tiros/faltas/tarjetas), cansancio
# combinado y dominio esperado. Solo se confirmó el cruce de estilos para fueras de juego del local.
TARGET_GROUPS = {
    "result": set(), "over25": {"once", "duelos"}, "btts": {"once", "motivacion"},
    "hcards": {"ref", "cal", "once", "motivacion"}, "acards": {"ref", "cal", "duelos"},
    "fouls": {"ref", "cal", "once"}, "reds": {"ref", "cal"},
    "hc": {"cal", "once"}, "ac": {"cal", "duelos", "estilo"},
    "hst": {"once"}, "ast": {"once"}, "hs": {"once"}, "as": {"once"},
    "hoff": {"estilo", "once", "cruces"}, "aoff": {"estilo", "once"}, "hsav": {"estilo", "once"}, "asav": {"estilo", "once"},
    "hposs": {"estilo", "once"},
}


def _group_of(col: str) -> str | None:
    for g, f in GROUPS.items():
        if f(col):
            return g
    return None


def targets(df: pd.DataFrame) -> pd.DataFrame:
    t = pd.DataFrame(index=df.index)
    t["result"] = np.select([df.fthg > df.ftag, df.fthg == df.ftag], ["H", "D"], "A")
    t["over25"] = ((df.fthg + df.ftag) > 2.5).astype(int)
    t["btts"] = ((df.fthg > 0) & (df.ftag > 0)).astype(int)
    for k, f in STATS.items():
        t[k] = f(df)
    return t


class MLModels:
    def __init__(self):
        self.models: dict = {}
        self.alpha: dict[str, float] = {}   # sobredispersión: var = mu + alpha * mu^2
        self.cols: list[str] = []

    def fit(self, train: pd.DataFrame, ref_date: pd.Timestamp):
        cols = feature_columns(train)
        # descarta variables sin información (constantes o casi sin datos, p. ej. xG histórico)
        nn = train[cols].notna().sum()
        nu = train[cols].nunique()
        self.cols = [c for c in cols if nu[c] >= 2 and nn[c] >= 100]
        # columnas de cada modelo: base + bloques de contexto que ese mercado ha demostrado aprovechar
        self.cols_by = {name: [c for c in self.cols if _group_of(c) is None or _group_of(c) in grp]
                        for name, grp in TARGET_GROUPS.items()}
        # Árbitro sin designar (experimento del 18/12/2026, sección 6 del manual): si en el entreno casi nunca falta el
        # árbitro (Primera), el modelo no sabe qué hacer con el hueco y las faltas previstas se van (error +14 % y +20 %
        # en 2022-24 y 2024-26). Hasta la designación se le da el árbitro medio de los dos últimos años.
        rc = [c for c in self.cols if c.startswith("ref_")]
        self.ref_hueco = float(train["ref_n"].fillna(0).eq(0).mean()) if "ref_n" in train else 1.0
        self.ref_medio = (train[train.date >= ref_date - pd.Timedelta(days=730)][rc].mean().to_dict() if rc else {})
        t = targets(train)
        age = (ref_date - train.date).dt.days.to_numpy(float)
        w = 0.5 ** (age / RECENCY_HALF_LIFE_DAYS)
        Xc = lambda name: train[self.cols_by[name]].to_numpy(float)
        wt = lambda name: 0.5 ** (age / HALF_LIFE_BY.get(name, RECENCY_HALF_LIFE_DAYS))
        for name in ("result", "over25", "btts"):
            self.models[name] = lgb.LGBMClassifier(**CLF_PARAMS).fit(Xc(name), t[name], sample_weight=wt(name))
        for name in STATS:
            y = t[name].to_numpy(float)
            ok = ~np.isnan(y)
            if ok.sum() < 500:
                continue
            X = Xc(name)
            params = {**REG_PARAMS, "objective": "regression"} if name in CONTINUOUS else REG_PARAMS
            m = lgb.LGBMRegressor(**params).fit(X[ok], y[ok], sample_weight=w[ok])
            self.models[name] = m
            mu = m.predict(X[ok])
            if name in CONTINUOUS:   # desviación típica del error (para la normal)
                self.alpha[name] = float(np.std(y[ok] - mu))
            else:
                self.alpha[name] = float(max(0.0, (np.mean((y[ok] - mu) ** 2) - mu.mean()) / np.mean(mu ** 2)))
        return self

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        """Devuelve filas largas: match_id, market, outcome, value."""
        df = self._arbitro_medio(df)
        Xc = lambda name: df[self.cols_by[name]].to_numpy(float)
        ids = df.match_id.to_numpy()
        out = []
        m = self.models["result"]
        P = m.predict_proba(Xc("result"))
        for k, cls in enumerate(m.classes_):
            out.append(pd.DataFrame({"match_id": ids, "market": "1X2", "outcome": cls, "value": P[:, k]}))
        for name, mk, pos, neg in (("over25", "OU25", "over", "under"), ("btts", "BTTS", "yes", "no")):
            p = self.models[name].predict_proba(Xc(name))[:, 1]
            out.append(pd.DataFrame({"match_id": ids, "market": mk, "outcome": pos, "value": p}))
            out.append(pd.DataFrame({"match_id": ids, "market": mk, "outcome": neg, "value": 1 - p}))
        derbi = np.array([es_derbi(h, a) for h, a in zip(df.home, df.away)]) if "home" in df else np.zeros(len(df), bool)
        final = (pd.to_numeric(df["round"], errors="coerce").fillna(0).to_numpy(float) >= FINAL_DESDE_JORNADA
                 if "round" in df and not SEGUNDA else np.zeros(len(df), bool))
        temprano, noche, entre = franja_dia(df) if "fouls" in self.models and not SEGUNDA else (None,) * 3
        for name in STATS:
            if name in self.models:
                mu = self.models[name].predict(Xc(name))
                if name in ("hcards", "acards"):   # único sitio: de aquí salen todos los mercados de tarjetas
                    mu = np.where(derbi, mu * DERBI_TARJETAS, mu)
                    if not SEGUNDA:   # solo Primera, jornada 32 en adelante
                        mu = np.where(final, mu * FINAL_TARJETAS, mu)
                if name == "fouls" and not SEGUNDA:   # solo el total de faltas del partido, solo Primera
                    mu = (mu * np.where(temprano, HORA_FALTAS["temprano"], 1) * np.where(noche, HORA_FALTAS["noche"], 1)
                          * np.where(entre, HORA_FALTAS["entre"], 1))
                out.append(pd.DataFrame({"match_id": ids, "market": "EXP", "outcome": name, "value": mu}))
                out.append(pd.DataFrame({"match_id": ids, "market": "DISP", "outcome": name,
                                         "value": self.alpha[name]}))
        return pd.concat(out, ignore_index=True)

    def _arbitro_medio(self, df: pd.DataFrame) -> pd.DataFrame:
        """Partidos sin árbitro conocido → el árbitro medio, solo si el entreno casi no tenía huecos (menos de un 2 %)."""
        medio = getattr(self, "ref_medio", None)
        if not medio or getattr(self, "ref_hueco", 1.0) >= ARBITRO_HUECO_MAX or "ref_n" not in df:
            return df
        sin = df["ref_n"].fillna(0).eq(0)
        if not sin.any():
            return df
        df = df.copy()
        for c, v in medio.items():
            if c in df and v == v:
                df[c] = df[c].astype(float)
                df.loc[sin, c] = v
        return df

    def importances(self, df: pd.DataFrame, n_repeats=3) -> pd.Series:
        """Importancia por permutación del modelo 1X2 (qué variables pesan más)."""
        from sklearn.inspection import permutation_importance
        X = df[self.cols_by["result"]].to_numpy(float)
        y = targets(df)["result"]
        r = permutation_importance(self.models["result"], X, y, scoring="neg_log_loss",
                                   n_repeats=n_repeats, random_state=0)
        return pd.Series(r.importances_mean, index=self.cols_by["result"]).sort_values(ascending=False)
