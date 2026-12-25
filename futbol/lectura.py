"""Motor de lectura de partidos (método: docs/manual_analista.md).

1. xG propio a partir de la narración jugada a jugada (zona, parte del cuerpo, cómo llegó la ocasión).
2. Métricas de cada equipo en cada partido, ordenadas por momentos del juego (ataque organizado, defensa
   organizada, transiciones, balón parado) y por estado del marcador.
3. Perfil de un equipo antes de un partido (sus últimos partidos, con más peso a los recientes) y su
   percentil frente a la liga.
4. Cruce de perfiles: dónde se decide el partido (punto fuerte de uno contra punto débil del otro).
5. Guion: cómo arranca, escenarios por marcador y qué vigilar.
6. Evaluación de la lectura después del partido.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config, db
from . import nombres as N

K_SHRINK = 40.0
PEN_XG = 0.76
N_PERFIL = 19          # partidos que entran en el perfil (≈ media temporada)
HALF_LIFE = 10.0       # vida media del peso (en partidos)


# ============================================================================ xG propio
def fit_xg(S: pd.DataFrame) -> dict:
    """Probabilidad de gol por tipo de tiro: tasa observada con contracción jerárquica
    (zona → zona+cuerpo → zona+cuerpo+asistencia+situación)."""
    s = S[S.situacion != "penalti"].copy()
    s["g"] = (s.resultado == "gol").astype(float)
    glob = s.g.mean()
    lv1 = s.groupby("zona").g.agg(["sum", "count"])
    t1 = {z: (r["sum"] + K_SHRINK * glob) / (r["count"] + K_SHRINK) for z, r in lv1.iterrows()}
    lv2 = s.groupby(["zona", "cuerpo"]).g.agg(["sum", "count"])
    t2 = {k: (r["sum"] + K_SHRINK * t1[k[0]]) / (r["count"] + K_SHRINK) for k, r in lv2.iterrows()}
    lv3 = s.groupby(["zona", "cuerpo", "asistencia", "situacion"]).g.agg(["sum", "count"])
    t3 = {k: (r["sum"] + K_SHRINK * t2[k[:2]]) / (r["count"] + K_SHRINK) for k, r in lv3.iterrows()}
    return {"glob": glob, "t1": t1, "t2": t2, "t3": t3}


def xg_of(S: pd.DataFrame, M: dict) -> np.ndarray:
    out = []
    for z, c, a, si in zip(S.zona, S.cuerpo, S.asistencia, S.situacion):
        if si == "penalti":
            out.append(PEN_XG)
            continue
        out.append(M["t3"].get((z, c, a, si), M["t2"].get((z, c), M["t1"].get(z, M["glob"]))))
    return np.array(out)


# ============================================================================ métricas por partido
def _state_minutes(goals: pd.DataFrame, end: float = 94.0) -> dict:
    """Minutos que cada lado pasó ganando / empatando / perdiendo."""
    t, gh, ga = 0.0, 0, 0
    out = {"home": {-1: 0.0, 0: 0.0, 1: 0.0}, "away": {-1: 0.0, 0: 0.0, 1: 0.0}}
    for g in goals.sort_values("minuto").itertuples():
        mn = min(max(float(g.minuto), t), end)
        d = int(np.sign(gh - ga))
        out["home"][d] += mn - t
        out["away"][-d] += mn - t
        t = mn
        if g.side == "home":
            gh += 1
        else:
            ga += 1
    d = int(np.sign(gh - ga))
    out["home"][d] += end - t
    out["away"][-d] += end - t
    return out


# Partidos sin tiros en la narración también en la tabla, con la estadística oficial del partido. En Segunda la narración
# solo trae los goles desde 2024-25 y los 0-0 se quedaban fuera (99 partidos, el 8-9 %): los perfiles salían inflados
# (Mallorca, 5/12/2026: tres 0-0 de sus ocho últimos partidos sin contar). Prueba de 5/12/2026 sobre los mismos partidos,
# verdad oficial: ECM de tiros −0,90 % (2024-25) y −1,73 % (2025-26), córners −0,26 % y −0,19 %, MAE de posesión −0,52 %
# y −0,32 %; en 2026-27, −0,21 %, −0,03 % y −0,36 %. Primera no cambia (su narración es completa).
SIN_TIROS = True


def team_match_table(force: bool = False, sin_tiros: bool = SIN_TIROS, guardar: bool = True) -> pd.DataFrame:
    """Una fila por equipo y partido con las métricas de los momentos del juego (cacheada en la base).
    `sin_tiros`: incluye también los partidos sin ningún tiro en la narración pero con estadística del partido (los 0-0
    de Segunda desde 2024-25, donde la narración solo trae los goles). `guardar=False` no toca la caché (experimentos)."""
    if not force:
        try:
            T = db.query("SELECT * FROM lectura_tm")
            if not T.empty:
                return T
        except Exception:
            pass
    S = db.query("SELECT * FROM pbp_shots")
    E = db.query("SELECT * FROM pbp_events")
    G = db.query("SELECT * FROM pbp_goals")
    tb = db.load_table("team_box")
    m = db.load_matches().set_index("match_id")
    M = fit_xg(S)
    S["xg"] = xg_of(S, M)
    S["area"] = S.zona.isin(["area_pequena", "area_centro", "area_lado", "penalti", "angulo"])
    rows = []
    gby = dict(tuple(G.groupby("match_id"))) if len(G) else {}
    sby = dict(tuple(S.groupby("match_id")))
    eby = dict(tuple(E.groupby("match_id")))
    tbi = {(r.match_id, r.side): r for r in tb.itertuples()} if tb is not None else {}
    mids = list(sby)
    if sin_tiros and tb is not None:
        jugados = set(m.index[m.played == 1]) if "played" in m.columns else set(m.index)
        mids += sorted((set(tb.match_id) & jugados) - set(sby))
    vacio = S.iloc[0:0]
    for mid in mids:
        s = sby.get(mid, vacio)
        if mid not in m.index:
            continue
        r = m.loc[mid]
        e = eby.get(mid, pd.DataFrame(columns=E.columns))
        mins = _state_minutes(gby.get(mid, pd.DataFrame(columns=["minuto", "side"])))
        for side, rs in (("home", "away"), ("away", "home")):
            team = r.home if side == "home" else r.away
            a, c = s[s.side == side], s[s.side == rs]
            ea, ec = e[e.side == side], e[e.side == rs]
            box, rbox = tbi.get((mid, side)), tbi.get((mid, rs))
            n_a = max(len(a), 1)
            row = {"match_id": mid, "season": r.season, "date": r.date, "team": team, "side": side,
                   "rival": r.away if side == "home" else r.home,
                   # ---- ataque organizado
                   "tiros": len(a), "xg": a.xg.sum(), "goles": int((a.resultado == "gol").sum()),
                   "xg_tiro": a.xg.mean() if len(a) else np.nan, "pct_area": a.area.mean() if len(a) else np.nan,
                   "pct_centro": (a.asistencia.isin(["centro", "pase_cabeza"])).sum() / n_a,
                   "pct_filtrado": (a.asistencia == "pase_filtrado").sum() / n_a,
                   "pct_individual": (a.asistencia == "sin_asistencia").sum() / n_a,
                   "pct_lejano": (a.zona.isin(["fuera_area", "lejos"])).sum() / n_a,
                   "pct_izq": (a.lado == "izq").sum() / n_a, "pct_der": (a.lado == "der").sum() / n_a,
                   "top_tirador": (a.jugador.value_counts().iloc[0] / n_a) if len(a) else np.nan,
                   # ---- transición defensa→ataque
                   "tiros_contra": int((a.situacion == "contraataque").sum()),
                   "xg_contra": a[a.situacion == "contraataque"].xg.sum(),
                   # ---- balón parado
                   "tiros_abp": int(a.situacion.isin(["corner", "balon_parado"]).sum()),
                   "xg_abp": a[a.situacion.isin(["corner", "balon_parado"])].xg.sum(),
                   "goles_abp": int((a.situacion.isin(["corner", "balon_parado"]) & (a.resultado == "gol")).sum()),
                   "corners": int((ea.tipo == "Corner Awarded").sum()),
                   "tiros_cabeza": int((a.cuerpo == "cabeza").sum()),
                   # ---- defensa organizada (lo que concede)
                   "tiros_c": len(c), "xg_c": c.xg.sum(), "goles_c": int((c.resultado == "gol").sum()),
                   "xg_tiro_c": c.xg.mean() if len(c) else np.nan,
                   "pct_area_c": c.area.mean() if len(c) else np.nan,
                   "cabeza_c": int((c.cuerpo == "cabeza").sum()),
                   "pct_izq_c": (c.lado == "izq").sum() / max(len(c), 1), "pct_der_c": (c.lado == "der").sum() / max(len(c), 1),
                   # ---- transición ataque→defensa (lo que concede al contraataque)
                   "tiros_contra_c": int((c.situacion == "contraataque").sum()),
                   "xg_contra_c": c[c.situacion == "contraataque"].xg.sum(),
                   "tiros_abp_c": int(c.situacion.isin(["corner", "balon_parado"]).sum()),
                   "xg_abp_c": c[c.situacion.isin(["corner", "balon_parado"])].xg.sum(),
                   "corners_c": int((ec.tipo == "Corner Awarded").sum()),
                   # ---- presión / altura (faltas que comete el equipo, según dónde)
                   "faltas": int((ea.tipo == "Foul").sum()),   # todas (una fila por falta; «detalle» dice dónde)
                   "faltas_alto": int(((ea.tipo == "Foul") & (ea.detalle == "campo_rival")).sum()),
                   "faltas_bajo": int(((ea.tipo == "Foul") & (ea.detalle == "campo_propio")).sum()),
                   "fueras_juego": int((ea.tipo == "Offside").sum()),
                   "fueras_juego_provocados": int((ec.tipo == "Offside").sum()),
                   "amarillas": int((ea.tipo == "Yellow Card").sum()),
                   }
            # ---- partidos sin narración detallada (Segunda desde 2024-25: solo goles): fuera las métricas de la
            # narración; tiros y córners de la estadística básica del partido
            detalle = (len(a) + len(c) >= 8) and (len(ea) + len(ec) >= 10)
            row["detalle"] = int(detalle)
            if not detalle:
                for k in list(row):
                    if k not in ("match_id", "season", "date", "team", "side", "rival", "detalle", "goles", "goles_c"):
                        row[k] = np.nan
                hs, as_, hc, ac = (getattr(r, x, np.nan) for x in ("hs", "as_", "hc", "ac"))
                own, opp = (hs, as_) if side == "home" else (as_, hs)
                ownc, oppc = (hc, ac) if side == "home" else (ac, hc)
                row.update({"tiros": own, "tiros_c": opp, "corners": ownc, "corners_c": oppc})
                # sin narración los goles salen del marcador oficial (un partido sin tiros narrados no es un 0-0)
                gh_, ga_ = getattr(r, "fthg", np.nan), getattr(r, "ftag", np.nan)
                if gh_ == gh_ and ga_ == ga_:
                    row["goles"], row["goles_c"] = (int(gh_), int(ga_)) if side == "home" else (int(ga_), int(gh_))
            # ---- tiros y córners: recuento oficial del partido cuando lo hay. La narración de 2022-26 se deja ~20 % de
            # los córners y ~5 % de los tiros (la de 2026-27 ya cuadra con el oficial); mezclar las dos medidas sesgaba
            # perfiles y medias de la liga. Con el oficial, el error cuadrático frente a lo real baja en las dos ligas y
            # en los dos periodos (Primera, córners −9 % / −16,5 %, tiros −2,5 % / −1 %; Segunda −8,5 % / −0,7 % y
            # −1,5 % / −0,3 %; 2022-24 / 2024-26).
            if detalle:
                hs, as_, hc, ac = (getattr(r, x, np.nan) for x in ("hs", "as_", "hc", "ac"))
                own, opp = (hs, as_) if side == "home" else (as_, hs)
                ownc, oppc = (hc, ac) if side == "home" else (ac, hc)
                for k, v in (("tiros", own), ("tiros_c", opp), ("corners", ownc), ("corners_c", oppc)):
                    if v == v and v is not None:
                        row[k] = float(v)
            # ---- estado del marcador: tiros y xG por 90 ganando / empatando / perdiendo
            for st, nm in ((1, "gan"), (0, "emp"), (-1, "per")):
                mi = mins[side][st] if detalle else 0.0
                aa = a[np.sign(a.estado) == st]
                cc = c[np.sign(c.estado) == -st]
                row[f"min_{nm}"] = mi
                row[f"tiros_{nm}"] = len(aa)
                row[f"xg_{nm}"] = aa.xg.sum()
                row[f"tiros_c_{nm}"] = len(cc)
            # ---- estadística de equipo (ESPN)
            # ESPN deja a 0 lo que no da: en Segunda desde 2024-25 faltan centros, balones largos e intercepciones (y en
            # 2024-26 también pases, entradas y despejes). Un 0 en esos recuentos es dato que falta, no un 0 de verdad.
            if box is not None:
                nz = lambda v: float(v) if v == v and v else np.nan
                pases, largos = nz(box.totalPasses), nz(box.totalLongBalls)
                ent, inter = nz(box.totalTackles), nz(box.interceptions)
                row.update({"posesion": box.possessionPct if box.possessionPct and box.possessionPct > 0 else np.nan,
                            "pases": pases,
                            "precision": (box.accuratePasses / pases) if pases == pases else np.nan,
                            "pct_largo": largos / pases,
                            "centros": nz(box.totalCrosses), "despejes": nz(box.totalClearance),
                            "acc_def": ent + inter + (box.foulsCommitted or 0)})
                rp = nz(rbox.totalPasses) if rbox is not None else np.nan
                if row["acc_def"] == row["acc_def"] and row["acc_def"] and rp == rp:
                    row["ppda"] = rp / row["acc_def"]
            rows.append(row)
    T = pd.DataFrame(rows)
    # presión: de las faltas con ubicación en la narración (campo propio o rival; las de banda no dicen cuál), % en
    # campo rival
    ub = T.faltas_alto + T.faltas_bajo
    T["faltas_ubicadas"] = ub
    T["pct_faltas_alto"] = np.where(ub > 0, T.faltas_alto / ub.where(ub > 0, 1), np.nan)
    riv = T[["match_id", "team", "faltas_alto"]].rename(columns={"team": "rival", "faltas_alto": "faltas_alto_c"})
    T = T.merge(riv, on=["match_id", "rival"], how="left")
    if guardar:
        with db.connect() as con:
            T.to_sql("lectura_tm", con, if_exists="replace", index=False)
    return T


# ============================================================================ perfiles
# (columna, nombre, momento, «más es» para el texto)
METRICAS = [
    ("posesion", "posesión", "ataque", "más balón"),
    ("precision", "precisión de pase", "ataque", "más precisión"),
    ("pct_largo", "juego directo (balón largo)", "ataque", "más directo"),
    ("centros", "centros por partido", "ataque", "más centros"),
    ("tiros", "tiros por partido", "ataque", "más tiros"),
    ("xg", "xG por partido", "ataque", "más peligro"),
    ("xg_tiro", "calidad de sus ocasiones (xG por tiro)", "ataque", "mejores ocasiones"),
    ("pct_area", "tiros desde dentro del área", "ataque", "más dentro del área"),
    ("pct_centro", "ocasiones tras centro", "ataque", "más por centro"),
    ("pct_filtrado", "ocasiones tras pase filtrado", "ataque", "más por dentro"),
    ("pct_lejano", "tiros desde fuera", "ataque", "más desde lejos"),
    ("tiros_c", "tiros que concede", "defensa", "concede más"),
    ("xg_c", "xG que concede", "defensa", "concede más peligro"),
    ("xg_tiro_c", "calidad de lo que concede", "defensa", "concede mejores ocasiones"),
    ("cabeza_c", "remates de cabeza que concede", "defensa", "sufre más por alto"),
    ("ppda", "pases que deja dar al rival por acción defensiva (PPDA)", "defensa", "presiona menos"),
    ("pct_faltas_alto", "faltas en campo rival (presión alta)", "defensa", "presiona más arriba"),
    ("fueras_juego_provocados", "fueras de juego que provoca (línea alta)", "defensa", "línea más alta"),
    ("tiros_contra", "tiros al contraataque", "transicion_of", "más contra"),
    ("tiros_contra_c", "tiros que concede al contraataque", "transicion_def", "sufre más a la contra"),
    ("tiros_abp", "tiros a balón parado", "abp", "más balón parado"),
    ("xg_abp", "xG a balón parado", "abp", "más peligro a balón parado"),
    ("tiros_abp_c", "tiros a balón parado que concede", "abp", "sufre más a balón parado"),
    ("corners", "córners a favor", "abp", "más córners"),
]
EXTRA = ["pct_izq", "pct_der", "pct_izq_c", "pct_der_c", "tiros_cabeza", "corners_c", "faltas_alto_c", "faltas_alto"]
MOMENTOS = {"ataque": "Ataque organizado", "defensa": "Defensa organizada", "transicion_def": "Tras perder el balón",
            "transicion_of": "Tras recuperarlo", "abp": "Balón parado"}


def _weights(n: int) -> np.ndarray:
    w = 0.5 ** (np.arange(n)[::-1] / HALF_LIFE)
    return w / w.sum()


def profile(T: pd.DataFrame, team: str, before, n: int = N_PERFIL) -> dict | None:
    """Perfil del equipo con sus últimos `n` partidos antes de `before` (más peso a los recientes)."""
    g = T[(T.team == team) & (pd.to_datetime(T.date) < pd.Timestamp(before))].sort_values("date").tail(n)
    if len(g) < 5:
        return None
    w = _weights(len(g))
    out = {"n": len(g)}
    for col in [c for c, *_ in METRICAS] + EXTRA:
        v = g[col].to_numpy(float) if col in g else np.full(len(g), np.nan)
        ok = ~np.isnan(v)
        out[col] = float(np.sum(v[ok] * w[ok]) / w[ok].sum()) if ok.any() else np.nan
    # estado del marcador: tiros por 90 en cada estado (con los mismos partidos)
    for nm in ("gan", "emp", "per"):
        mi = g[f"min_{nm}"].sum()
        out[f"t90_{nm}"] = 90 * g[f"tiros_{nm}"].sum() / mi if mi >= 60 else np.nan
        out[f"tc90_{nm}"] = 90 * g[f"tiros_c_{nm}"].sum() / mi if mi >= 60 else np.nan
        out[f"min_{nm}"] = mi
    # goles frente a xG solo con los partidos que tienen narración (sin ella no hay xG: sumar sus goles inflaba la cifra)
    ok = g.xg.notna() & g.xg_c.notna()
    out["n_xg"] = int(ok.sum())
    out["goles_vs_xg"] = float(g.goles[ok].sum() - g.xg[ok].sum()) if ok.sum() >= 5 else np.nan
    out["goles_c_vs_xg"] = float(g.goles_c[ok].sum() - g.xg_c[ok].sum()) if ok.sum() >= 5 else np.nan
    return out


def league_ref(T: pd.DataFrame, before, seasons: int = 2) -> pd.DataFrame:
    """Distribución de los perfiles de equipo de la liga (para los percentiles)."""
    d = pd.Timestamp(before)
    ss = sorted(T[pd.to_datetime(T.date) < d].season.unique())[-seasons:]
    g = T[T.season.isin(ss) & (pd.to_datetime(T.date) < d)]
    cols = [c for c, *_ in METRICAS if c in g] + [c for c in ("faltas_alto", "faltas_alto_c") if c in g]   # las dos últimas, para la media de la liga del punto de presión
    return g.groupby(["season", "team"])[cols].mean()


def pct(ref: pd.DataFrame, col: str, v: float) -> float:
    s = ref[col].dropna()
    if not len(s) or v != v:
        return np.nan
    return float((s < v).mean())


NIVEL = [(0.9, "muy alto"), (0.7, "alto"), (0.3, "medio"), (0.1, "bajo"), (-1, "muy bajo")]


def nivel(p: float) -> str:
    return next(n for t, n in NIVEL if p >= t) if p == p else "sin datos"


# ============================================================================ predicción por canal (cruce de perfiles)
CANALES = [("tiros", "tiros_c", "tiros"), ("xg", "xg_c", "xG"), ("tiros_cabeza", "cabeza_c", "remates de cabeza"),
           ("tiros_contra", "tiros_contra_c", "tiros al contraataque"), ("tiros_abp", "tiros_abp_c", "tiros a balón parado"),
           ("corners", "corners_c", "córners")]


def league_means(T: pd.DataFrame, before, seasons: int = 2) -> dict:
    d = pd.Timestamp(before)
    ss = sorted(T[pd.to_datetime(T.date) < d].season.unique())[-seasons:]
    g = T[T.season.isin(ss) & (pd.to_datetime(T.date) < d)]
    out = {c: float(g[c].mean()) for c in set(sum(([a, b] for a, b, _ in CANALES), [])) if c in g}
    # factor de campo: lo que produce el de casa (o el de fuera) frente a la media. Con él, el error del cruce baja en
    # todos los canales (tiros −5/−7 %, xG −3/−4 %, córners −2/−3 %; Primera 2024-26 y 2022-24); pesar más los partidos
    # en el mismo campo ayuda menos y combinarlo con el factor no suma.
    if "side" in g and len(g):
        out["_campo"] = {s_: {f: float(g[g.side == s_][f].mean() / g[f].mean()) if g[f].mean() else 1.0
                              for f, _, _ in CANALES if f in g} for s_ in ("home", "away")}
    return out


# contracción hacia la media de la liga (en «partidos equivalentes»); se ajusta con valor_lectura()
# ajustado con Primera 2022-24; balón parado reajustado (k=20 → 50: error cuadrático −0,6 % / −0,8 % en 2024-26 / 2022-24):
# con 20 exageraba los extremos (esperaba 2,3 tiros a balón parado y salían 1,8)
SHRINK = {"tiros": 10, "xg": 10, "tiros_cabeza": 30, "tiros_contra": 40, "tiros_abp": 50, "corners": 20}


def esperado(A: dict, B: dict, lm: dict, shrink: dict | None = None, lado: str | None = None) -> dict:
    """Lo que esperamos de A en este partido en cada canal: lo suyo × lo que concede B / media de la liga,
    con los dos números acercados a la media según cuántos partidos los sostienen y, si se sabe dónde juega A
    («home» / «away»), el factor de campo de la liga."""
    fc = (lm.get("_campo") or {}).get(lado, {}) if lado else {}
    shrink = SHRINK if shrink is None else shrink
    out = {}
    for f, c, _ in CANALES:
        a, b, mu = A.get(f), B.get(c), lm.get(f)
        if not all(v is not None and v == v for v in (a, b, mu)) or mu <= 0:
            out[f] = np.nan
            continue
        k = shrink.get(f, 0)
        na_, nb_ = A.get("n", N_PERFIL), B.get("n", N_PERFIL)
        a = (na_ * a + k * mu) / (na_ + k)
        b = (nb_ * b + k * mu) / (nb_ + k)
        out[f] = a * b / mu * fc.get(f, 1.0)
    return out


POS_COEF = (51.509, 0.848, -0.887)
# sobredispersión (binomial negativa): r. Tiros y córners reajustados con el recuento oficial y lo esperado ya mezclado
# con el modelo (log-verosimilitud mejor en 2022-24, 2024-26 y 2026-27, Primera y Segunda; con r=10 en tiros el
# intervalo del 60 % prometía un 65 % y cubría un 74 %)
DISP = {"tiros": 15.0, "corners": 10.0, "tiros_cabeza": 6.0, "tiros_abp": 10.0,
        "faltas_alto": 40.0}   # faltas en campo rival: máxima verosimilitud 47 (2022-24) y 95 (2024-26); con 40 el intervalo
                               # cumple a menos de 3 puntos de lo previsto en los dos periodos (8/12/2026)


def _dist(mu: float, col: str = ""):
    """Distribución predictiva de un recuento: binomial negativa si el recuento varía más que una Poisson."""
    from scipy.stats import nbinom, poisson
    r = DISP.get(col)
    return nbinom(r, r / (r + mu)) if r else poisson(mu)


# Márgenes de la lectura (10/12/2026, pedido por el usuario: «que acierten 4 de cada 5»). Hasta entonces los
# intervalos eran del 60 % y la posesión ±8 (prometían 2 de cada 3 y cumplían eso: 66,7 % frente a 66,9 % en Primera
# 2026-27). No cambia lo que se espera de cada equipo, solo lo ancho que es el margen que damos por bueno.
COBERTURA = 0.8
POS_MARGEN = 11      # puntos de posesión: ±11 cubre el 83 % en Primera (POS_SD 8,1) y el 78 % en Segunda (8,9)


def cobertura(mu: float, col: str = "", cover: float = COBERTURA) -> tuple[float, float, float]:
    """Intervalo central (lo, hi) y su probabilidad exacta de contener el valor real. Con recuentos bajos, un
    intervalo «del 80 %» de números enteros cubre más (con 0,7 de media, 0-2 cubre el 97 %): por eso cada
    punto de la lectura lleva su probabilidad, y la nota se compara con lo esperado y no con un 80 % fijo."""
    D = _dist(mu, col)
    lo, hi = D.ppf((1 - cover) / 2), D.ppf(1 - (1 - cover) / 2)
    return float(lo), float(hi), float(D.cdf(hi) - (D.cdf(lo - 1) if lo > 0 else 0.0))


def poisson_ok(real: float, mu: float, cover: float = COBERTURA, col: str = "") -> bool:
    """¿Cae el valor real dentro del intervalo central (80 %) esperado?"""
    if mu != mu or real != real or mu <= 0:
        return False
    lo, hi, _ = cobertura(mu, col, cover)
    return lo <= real <= hi


def p_mas(mu_a: float, mu_b: float, col: str = "tiros") -> float:
    """P(A ≥ B) con las dos distribuciones predictivas (empate cuenta como cumplido)."""
    Da, Db = _dist(mu_a, col), _dist(mu_b, col)
    k = np.arange(0, int(max(mu_a, mu_b) * 4 + 30))
    return float(np.sum(Db.pmf(k) * Da.sf(k - 1)))


# error típico de la posesión prevista (la cifra del panel, mitad lectura y mitad modelo). Primera, 8,1 desde el 11/12/2026
# (aprobado por el usuario): el residuo medido es 8,18 (2022-24) y 8,08 (2024-26); con 8,9, ±11 prometía 78,4 % y cumplía
# 82,6 %, 81,4 % y 81,5 % (2024-26, 2022-24, 2026-27); con 8,1 queda a +0,4, −1,2 y −0,6 puntos y la log-verosimilitud
# mejora en las tres. Segunda se queda en 8,9: en 2026-27 el residuo es 9,3 y con menos prometería de más (manual, sección 6).
POS_SD = 8.9 if config.SEGUNDA else 8.1
K_PRESION = 50.0      # concentración beta-binomial del % de faltas en campo rival. Reajustada el 8/12/2026 con las faltas
                      # bien leídas (una vez cada una y todas con su ubicación; antes venían dobles y la mitad sin sitio,
                      # y el 6 de entonces tapaba ese ruido). Máxima verosimilitud 40 (2022-24) y 72 (2024-26); con 50, lo
                      # cumplido queda a 0,5 y 1,0 puntos de lo previsto en los dos periodos (con 6, 11 puntos por encima)
PESO_PRESION = 0.3    # el % previsto es la media de la liga más esta parte de lo que el equipo se aparta de ella: el perfil
                      # solo predice peor que la media. Ajustado en un periodo y comprobado en el otro (w 0,29 y 0,34):
                      # error cuadrático −4,1 % en 2022-24 y en 2024-26, −5,3 % en 2026-27 (Primera)


# ============================================================================ cruces y guion
def _f(v, d=1):
    return f"{v:.{d}f}".replace(".", ",") if v == v else "–"


def _ft(v) -> str:
    """Para el texto: «6», no «6,0» (regla de los textos, 12/12/2026)."""
    t = _f(v)
    return t[:-2] if t.endswith(",0") else t


_LETRA = {1: "una", 2: "dos", 3: "tres", 4: "cuatro", 5: "cinco", 6: "seis", 7: "siete", 8: "ocho", 9: "nueve", 10: "diez"}


def _escenario_pub(k: str, nx: str, ny: str, gana: float, saca: float, f_gan: float, f_per: float) -> str:
    """«Si marca primero…» como lo diría un periodista, para la página (18/12/2026, «frases que suenan a máquina»). El texto
    del dossier («empata o remonta en el 32 % de los casos…») sigue igual porque `hechos` lo lee; aquí van menos cifras,
    del uno al diez en letra, y un giro distinto según el lado (`k`) y el partido, para que no se repita en toda la página."""
    d = lambda v: _LETRA.get(max(1, min(10, round(10 * v))), str(round(10 * v)))
    el, El, del_, al = N.el(nx), N.el(nx, True), N.del_(nx), N.al(nx)
    el_y, El_y = N.el(ny), N.el(ny, True)
    v = (sum(map(ord, min(nx, ny) + max(nx, ny))) + (k == "a")) % 2      # 0 o 1: los dos lados del partido, distintos
    if gana >= 0.75:
        t = (f"Con el 1-0, {el} casi nunca lo suelta: gana {d(gana)} de cada diez partidos que empieza ganando." if v == 0 else
             f"Si {el} se adelanta, el partido queda muy de cara: lo acaba ganando {d(gana)} de cada diez veces.")
    elif gana >= 0.55:
        t = (f"Con ventaja, {el} tendría mucho ganado, aunque {el_y} saca algo en {d(saca)} de cada diez partidos así." if v == 0 else
             f"Un gol {del_} pondría el partido de su lado, pero no lo cerraría: {el_y} rasca un punto o más {d(saca)} de cada diez veces.")
    elif gana >= 0.45:
        t = (f"Ni con el 1-0 estaría hecho: {el_y} empata o gana casi la mitad de las veces." if v == 0 else
             f"Adelantarse no le basta {al}: la mitad de las veces {el_y} acaba sacando algo.")
    else:
        t = (f"Incluso por detrás, {el_y} seguiría con ventaja: saca algo {d(saca)} de cada diez veces." if v == 0 else
             f"Aunque marque {el}, el favorito sigue siendo {el_y}, que saca algo {d(saca)} de cada diez veces.")
    cuanto = lambda x: "algo" if x < 0.15 else "bastante" if x < 0.3 else "mucho"
    # varias formas de decir lo mismo, elegidas por el partido y el lado, para que «guardar la ropa» no salga en
    # todas las fichas (18/12/2026, pedido por el usuario)
    hx = sum(map(ord, nx + "|" + ny + k))
    if f_gan < 0.8:
        c, m = cuanto(1 - f_gan), (
            f" {El} suele recular con el marcador a favor y llega {cuanto(1 - f_gan)} menos.",
            f" Por delante, {el} tiende a guardar la ropa.",
            f" {El} da un paso atrás en cuanto marca y le cuesta más pisar el área.",
            f" {El} defiende el resultado en cuanto se pone por delante.",
            f" Cuando gana, {el} prefiere esperar y deja de buscar el segundo.",
            f" {El} no suele ir a por más cuando tiene el partido de cara.")
        t += m[hx % len(m)]
    if f_per > 1.12:
        m = (f" {El_y}, en cambio, se va arriba cuando pierde y llega {cuanto(f_per - 1)} más.",
             f" Y {el_y} no se esconde cuando va por detrás: es cuando más llega.",
             f" {El_y} se suelta cuando va perdiendo y se vuelca arriba.",
             f" Por detrás, {el_y} adelanta líneas y aprieta de verdad.",
             f" {El_y} saca su mejor versión cuando le toca remar.")
        t += m[(hx // 7) % len(m)]
    return t


def _unos(v) -> str:
    """«unos 8», no «unos 8,0»: con «unos» no van decimales; por debajo de 4 la cifra exacta (2,4) dice más."""
    return f"unos {round(v)}" if v == v and v >= 4 else _ft(v)


# Un cruce («X debería … más de lo normal») solo si es más probable que sí que que no, con margen: P(lo real supera lo
# habitual de la liga en ese campo) ≥ 0,60. Esa probabilidad está bien calibrada (Primera 2022-26: prevista y real
# coinciden por tramos en córners, cabeza, balón parado y contragolpe). Con la regla anterior (lo esperado ≥ 1,3 veces lo
# habitual) los cruces de cabeza se cumplían un 54 % (prometían 63 %) y los de contragolpe un 33 %; con esta, un 63-68 %.
P_CRUCE = 0.60

# canal: (qué debería hacer, nombre, por dónde hace daño, cómo lo suele hacer)
VERBO = {"tiros_cabeza": ("rematar de cabeza más de lo normal", "remates de cabeza", "el juego aéreo", "Remata de cabeza {x} veces por partido"),
         "tiros_contra": ("encontrar más contragolpes de lo normal", "tiros al contragolpe", "la contra", "Tira {x} veces por partido a la contra"),
         "tiros_abp": ("tirar más a balón parado de lo normal", "tiros a balón parado", "el balón parado", "Tira {x} veces por partido a balón parado"),
         "corners": ("forzar más córners de lo normal", "córners", "el balón parado", "Saca {x} por partido")}


# Punto de presión con el NÚMERO de faltas en campo rival y no con el porcentaje (8/12/2026, pedido por el usuario).
# Previsto = (media de la liga + PESO_FALTAS_ALTO × lo que el equipo se aparta) × (lo que «recibe» el rival / media)^EXP_FALTAS_RIVAL.
# Ajustado en un periodo y comprobado en el otro (Primera): habilidad frente a la media de la liga +7,0 % (2024-26) y
# +8,5 % (2022-24), +5,1 % en 2026-27; el porcentaje daba +1,1 y +0,7 %. Pesos ajustados 0,67/0,59 y exponentes 0,40/0,45.
PESO_FALTAS_ALTO = 0.6
EXP_FALTAS_RIVAL = 0.4


def _faltas_alto_esp(X, Y, ref: pd.DataFrame):
    """Faltas en campo rival que esperamos del equipo X contra Y (nan si falta algún dato)."""
    try:
        m = float(ref["faltas_alto"].mean()); p = float(X.get("faltas_alto")); q = float(Y.get("faltas_alto_c"))
    except (KeyError, TypeError, ValueError):
        return np.nan
    if not (m == m and p == p and q == q) or m <= 0 or q <= 0:
        return np.nan
    return float((m + PESO_FALTAS_ALTO * (p - m)) * (q / m) ** EXP_FALTAS_RIVAL)


def _presion(p, ref: pd.DataFrame):
    """% de faltas en campo rival que esperamos: el del equipo acercado a la media de la liga (PESO_PRESION)."""
    m = ref["pct_faltas_alto"].mean() if "pct_faltas_alto" in ref else np.nan
    if p is None or p != p or m != m:
        return p
    return float(m + PESO_PRESION * (p - m))


def _cruce_pub(nx, ny, vb, nom, v, mu, ld, saca, concede, media_c) -> str:
    """El cruce «X debería forzar más córners de lo normal» contado para la página, con dos cifras como mucho."""
    def n(x):
        if not (x == x and x >= 0):
            return ""
        return (_LETRA.get(round(x), str(round(x))) if round(x) <= 10 else str(round(x))) if x >= 4 else _ft(x)
    pre = "unos " if v == v and v >= 4 else ""
    t = (f"{N.el(nx, True)} debería {vb}: se le esperan {pre}{n(v)} {nom}, cuando lo habitual "
         f"{'en casa' if ld == 'home' else 'fuera de casa'} ronda {'los ' if mu >= 4 else ''}{n(mu)}.")
    try:
        flojo = float(concede) > 1.1 * float(media_c)
    except (TypeError, ValueError):
        flojo = False
    if flojo:
        t += f" {N.el(ny, True)} concede bastante por ahí."
    return t


def cruces(A: dict, B: dict, ref: pd.DataFrame, na: str, nb: str, lm: dict | None = None, mod: dict | None = None) -> list[dict]:
    """Dónde se decide: canales en los que un equipo debería producir muy por encima de la media de la liga
    (su fuerza × la debilidad del rival) y choques de estilo. Ordenados por fuerza."""
    P = lambda prof, col: pct(ref, col, prof.get(col, np.nan))
    out = []
    if lm:
        for X, Y, nx, ny, ld in ((A, B, na, nb, "home"), (B, A, nb, na, "away")):
            ex = esperado(X, Y, lm, lado=ld)
            if mod:
                ex["corners"] = _mezcla(ex.get("corners"), mod.get("hc" if ld == "home" else "ac"), "corners")
            for f, c, nombre in CANALES:
                if f in ("tiros", "xg"):
                    continue
                mu, v = lm.get(f), ex.get(f)
                if not (mu and v == v) or v < 0.6:
                    continue
                mu = mu * (lm.get("_campo") or {}).get(ld, {}).get(f, 1.0)   # media de la liga en ese campo
                p_sup = float(_dist(v, f).sf(np.floor(mu)))                   # P(lo real supera lo habitual)
                if p_sup >= P_CRUCE:
                    vb, nom, via, suele = VERBO[f]
                    out.append({"fuerza": round(min(0.99, p_sup), 2), "momento": {"tiros_cabeza": "ataque", "tiros_contra": "transicion_of",
                                "tiros_abp": "abp", "corners": "abp"}[f],
                                # sin «local»/«visitante»: el panel los cambia por el nombre del club y salía
                                # «lo habitual para el Real Betis es 5,5» cuando el Betis saca 5,3 (12/12/2026)
                                "texto": f"{N.el(nx, True)} debería {vb}. Se le esperan {_unos(v)} {nom}, y la media de los equipos "
                                         f"{'de casa' if ld == 'home' else 'que juegan fuera'} es {_ft(mu)}. "
                                         f"{suele.format(x=_ft(X.get(f)))} y {N.el(ny)} concede {_ft(Y.get(c))}.",
                                # para la página: dos cifras como mucho, en letra, y sin la media de la liga al decimal
                                # (18/12/2026, «frases que suenan a máquina»); «texto» sigue igual para el dossier
                                "pub": _cruce_pub(nx, ny, vb, nom, v, mu, ld, X.get(f), Y.get(c), lm.get(c)),
                                "resumen": f"{via} {N.del_(nx)}", "res_n": via, "res_t": nx,
                                "vigilar": f"{nom.capitalize()} {N.del_(nx)}", "check": (nx, f, "poisson", v)})

    def add(fuerza, momento, texto, vigilar, check=None, resumen=""):
        if fuerza == fuerza and fuerza >= 0.55:
            out.append({"fuerza": round(float(fuerza), 2), "momento": momento, "texto": texto, "vigilar": vigilar, "check": check,
                        "resumen": resumen})

    for X, Y, nx, ny in ((A, B, na, nb), (B, A, nb, na)):
        # 3. presión alta contra salida frágil
        f = np.sqrt(P(X, "pct_faltas_alto") * (1 - P(Y, "precision")))
        pp, pase = P(Y, "precision"), f"{_f(100 * Y['precision'], 0)} % de sus pases"
        # el adjetivo depende de dónde está de verdad el rival en la liga (antes decía siempre «de lo más bajo»)
        salida = (f"Y {N.al(ny)} le cuesta sacar el balón jugado: acierta el {pase}, de los porcentajes más bajos de la liga." if pp <= 0.2
                  else f"Y {N.el(ny)} acierta el {pase}, por debajo de la media de la liga." if pp <= 0.45
                  else f"{N.el(ny, True)} acierta el {pase}.")
        add(f, "defensa", f"{N.el(nx, True)} presiona arriba: el {_f(100 * X['pct_faltas_alto'], 0)} % de sus faltas las hace en campo rival. "
                          f"{salida}",
            f"Faltas {N.del_(nx)} en campo rival", (nx, "faltas_alto", "poisson", _faltas_alto_esp(X, Y, ref)),
            f"la presión {N.del_(nx)} sobre la salida {N.del_(ny)}")
        # 4. bloque bajo contra posesión sin profundidad
        f = np.sqrt(P(Y, "posesion") * (1 - P(Y, "pct_area")) * (1 - P(X, "posesion")))
        # 18/12/2026, del revés (decisión del usuario): el punto era «tirará tanto o más de lejos que su media» y se cumplía un
        # 42-50 % en las dos ligas (motor2-2, manual sección 6). Ahora se vigila lo contrario: que pise el área como mínimo como suele.
        add(f, "ataque", f"{N.el(ny, True)} tendrá el balón ({_f(Y['posesion'], 0)} % de media) y tira mucho de lejos: solo el "
                         f"{_f(100 * Y['pct_area'], 0)} % de sus tiros salen de dentro del área. Contra un rival que suele dejar el balón, como "
                         f"{N.el(nx)}, pasará mucho rato cerca del área y puede pisarla más de lo que dice su media.",
            f"Tiros {N.del_(ny)} desde dentro del área", (ny, "pct_area", ">="),
            f"la paciencia {N.del_(ny)} ante un rival que le deja el balón")
        # 6. banda contra banda (perspectiva del atacante en los dos lados)
        for lado, nombre in (("izq", "izquierda"), ("der", "derecha")):
            fb = Y.get(f"pct_{lado}_c", np.nan)   # proporción de tiros que concede por esa banda
            if X.get(f"pct_{lado}", 0) >= 0.36 and fb == fb and fb >= 0.33:
                add(0.6 + min(0.3, (X[f"pct_{lado}"] - 0.33) + (fb - 0.30)), "ataque",
                    f"{N.el(nx, True)} ataca sobre todo por la {nombre} (de ahí sale el {_f(100 * X[f'pct_{lado}'], 0)} % de sus tiros), justo "
                    f"por donde más sufre {N.el(ny)}: el {_f(100 * fb, 0)} % de los tiros que recibe.", f"La banda {nombre} {N.del_(nx)}",
                    (nx, f"pct_{lado}", ">="), f"la banda {nombre} {N.del_(nx)}")
    out.sort(key=lambda x: -x["fuerza"])
    return out


def guion(A: dict, B: dict, na: str, nb: str, lam: tuple | None, lm: dict | None = None, fecha=None) -> dict:
    """Arranque, escenarios por marcador y señales en directo."""
    # posesión del local: ajuste lineal (Primera 2020-24; fuera de muestra 2024-26: error medio 6,65 puntos frente a 7,6)
    pos_a = (POS_COEF[0] + POS_COEF[1] * (A["posesion"] - 50) + POS_COEF[2] * (B["posesion"] - 50)
             if A.get("posesion") == A.get("posesion") and B.get("posesion") == B.get("posesion") else np.nan)
    if lm:
        tir_a, tir_b = esperado(A, B, lm, lado="home")["tiros"], esperado(B, A, lm, lado="away")["tiros"]
    else:
        tir_a, tir_b = (A["tiros"] + B["tiros_c"]) / 2, (B["tiros"] + A["tiros_c"]) / 2
    esc, flujo_info = [], {}
    if lam:
        # simulador minuto a minuto con el efecto del marcador (futbol/flujo.py; validado: con el primer gol y su
        # minuto conocidos, log-loss del resultado final 0,768 frente a 0,782 sin efecto, Primera 2024-26)
        from . import flujo
        try:
            Tb = team_match_table()
            Tb = Tb[(Tb.detalle == 1) & (pd.to_datetime(Tb.date) < pd.Timestamp(fecha))] if fecha is not None else Tb[Tb.detalle == 1]
            lh_f, la_f = flujo.factores_liga(Tb, "home"), flujo.factores_liga(Tb, "away")
            fh = flujo.factores_equipo(Tb, na, fecha, liga=lh_f) if fecha is not None else lh_f
            fa = flujo.factores_equipo(Tb, nb, fecha, liga=la_f) if fecha is not None else la_f
            S = flujo.simular(lam[0], lam[1], fh, fa)
        except Exception:
            S, fh, fa = None, None, None
        if S:
            flujo_info = {"S": S, "fh": fh, "fa": fa}
            pct_ = lambda v: f"{100 * v:.0f} %"
            for k, nx, ny, fx, fy in (("h", na, nb, fh, fa), ("a", nb, na, fa, fh)):
                c = S.get(f"si_{k}_primero")
                if not c:
                    continue
                gana, emp, rem = (c["1"], c["X"], c["2"]) if k == "h" else (c["2"], c["X"], c["1"])
                diez = lambda v: f"{round(10 * v):.0f} de cada 10"
                if gana >= 0.75:
                    txt = f"Lo normal es que lo cierre: {N.el(nx)} gana {diez(gana)} veces que se adelanta."
                elif gana >= 0.55:
                    txt = (f"Tendría mucho ganado ({N.el(nx)} gana {diez(gana)} veces), pero {N.el(ny)} "
                           f"empata o remonta en el {pct_(emp + rem)} de los casos.")
                elif gana >= 0.45:
                    txt = f"Ni así está hecho: {N.el(ny)} empata o remonta casi la mitad de las veces ({pct_(emp + rem)})."
                else:
                    txt = (f"Ni con el gol a favor sería favorito: {N.el(ny)} empata o remonta en el {pct_(emp + rem)} de los casos.")
                if fx["gan"] < 0.8:
                    txt += f" Por delante, {N.el(nx)} suele echarse atrás y genera un {pct_(1 - fx['gan'])} menos de peligro."
                if fy["per"] > 1.12:
                    txt += f" {N.el(ny, True)} aprieta cuando pierde y genera un {pct_(fy['per'] - 1)} más de peligro."
                esc.append({"k": f"Marca primero {N.el(nx)}", "p": S[f"primero_{k}"], "texto": txt, "cond": c, "lado": k,
                            "pub": _escenario_pub(k, nx, ny, gana, emp + rem, fx["gan"], fy["per"])})
            a30, s2 = S["primer_gol_antes_30"], S["primer_gol_2a_parte"]
            # «primer gol suele llegar pronto» y «primer gol puede tardar» los lee hechos._guion: no se cambian
            txt0 = (f"Un 0-0 es raro. El primer gol suele llegar pronto, antes del 30' en el {pct_(a30)} de los casos."
                    if a30 >= 0.55 else
                    f"El primer gol puede tardar. En un {pct_(s2)} de los casos no llega hasta la segunda parte.")
            esc.append({"k": "Sin goles", "p": S["sin_goles"], "texto": txt0, "lado": ""})
    return {"posesion_a": pos_a, "tiros_a": tir_a, "tiros_b": tir_b, "escenarios": esc, "flujo": flujo_info}


def resumen(L: dict, pg=None) -> list[str]:
    """El partido en tres o cuatro frases, con los números del motor: quién tendrá el balón, quién generará más,
    dónde se puede decidir y cuánto pesa el primer gol."""
    h, a = L["home"], L["away"]
    g = L["guion"]
    E = g.get("esperado") or {}
    S = (g.get("flujo") or {}).get("S") or {}
    raw = L.get("raw") or {}
    out = []
    pa = g.get("posesion_a")
    if pa == pa and pa is not None:
        dueno, otro, pd_ = (h, a, pa) if pa >= 50 else (a, h, 100 - pa)
        po = (raw.get("B" if otro == a else "A") or {}).get("posesion")
        if pd_ >= 58:
            out.append(f"{N.el(dueno, True)} tendrá el balón (en torno al {pd_:.0f} %) y {N.el(otro)}"
                       + (", que juega con poco balón, esperará su momento." if po == po and po is not None and po < 46 else " tendrá que defender mucho rato."))
        elif pd_ >= 53:
            out.append(f"{N.el(dueno, True)} llevará algo más la iniciativa ({pd_:.0f} % de posesión esperada).")
        else:
            out.append("El balón estará repartido, sin un dueño claro.")
    eh, ea = E.get(h) or {}, E.get(a) or {}
    xh, xa, th, ta = eh.get("xg"), ea.get("xg"), eh.get("tiros"), ea.get("tiros")
    if all(v == v and v is not None for v in (th, ta)):
        if xh and xa and xh == xh and xa == xa:
            hi, lo, xhi, xlo, thi, tlo = (h, a, xh, xa, th, ta) if xh >= xa else (a, h, xa, xh, ta, th)
            r = xhi / max(xlo, 0.05)
            menos = thi < tlo - 0.5   # genera más peligro con menos tiros
            if r >= 1.4:
                out.append(f"{N.el(hi, True)} debería generar bastante más peligro"
                           + (f", aunque con menos tiros: {_f(xhi, 2)} de xG en {thi:.0f} tiros, por {_f(xlo, 2)} en {tlo:.0f} {N.del_(lo)}."
                              if menos else f": unos {thi:.0f} tiros y {_f(xhi, 2)} de xG, por {tlo:.0f} y {_f(xlo, 2)} {N.del_(lo)}."))
            elif r >= 1.12:
                out.append(f"{N.el(hi, True)} debería tirar menos pero con más peligro ({_f(xhi, 2)} de xG en {thi:.0f} tiros, "
                           f"por {_f(xlo, 2)} en {tlo:.0f} {N.del_(lo)})." if menos else
                           f"{N.el(hi, True)} debería llegar algo más y mejor ({thi:.0f} tiros y {_f(xhi, 2)} de xG, "
                           f"por {tlo:.0f} y {_f(xlo, 2)} {N.del_(lo)}).")
            else:
                out.append(f"En ocasiones están muy parejos: unos {th:.0f} tiros {N.del_(h)} y {ta:.0f} {N.del_(a)}, con un xG casi igual "
                           f"({_f(xh, 2)} y {_f(xa, 2)}).")
        else:
            out.append(f"Se esperan unos {th:.0f} tiros {N.del_(h)} y {ta:.0f} {N.del_(a)}.")
    # ¿coincide el volumen con la pegada? (el modelo de goles pesa también la calidad y el nivel de cada equipo)
    gb = S.get("base") if S else None
    if gb is not None and xh and xa and xh == xh and xa == xa:
        gh_, ga_ = float(gb[0]), float(gb[1])
        if (xh - xa) * (gh_ - ga_) < 0 and abs(gh_ - ga_) >= 0.4:
            fav, otro = (h, a) if gh_ > ga_ else (a, h)
            out.append(f"Pero el modelo de goles, que mira también el nivel de cada equipo, da favorito {N.al(fav)}: "
                       f"{_f(max(gh_, ga_))} goles por {_f(min(gh_, ga_))} {N.del_(otro)}.")
    cx = []
    for c in L.get("cruces", []):
        if c.get("resumen") and c["resumen"] not in [x["resumen"] for x in cx]:
            cx.append(c)
    if cx:
        a0 = cx[0]
        if len(cx) > 1 and a0.get("res_t") and a0.get("res_t") == cx[1].get("res_t"):
            out.append(f"El partido se puede decidir en {a0['res_n']} y {cx[1]['res_n']} {N.del_(a0['res_t'])}.")
        else:
            out.append(f"El partido se puede decidir en {a0['resumen']}" + (f" y en {cx[1]['resumen']}." if len(cx) > 1 else "."))
    if S:
        ph, pa_ = S.get("primero_h", 0), S.get("primero_a", 0)
        k, q, p_ = ("h", h, ph) if ph >= pa_ else ("a", a, pa_)
        if pg and all(v == v for v in pg):      # las cifras del mercado «Primer gol», las mismas que ve quien lee la ficha
            p_ = pg[0] if k == "h" else pg[1]
        c = S.get(f"si_{k}_primero") or {}
        gana = c.get("1" if k == "h" else "2", 0)
        if gana >= 0.75:
            out.append(f"Y el primer gol pesa mucho: si lo marca {N.el(q)} ({100 * p_:.0f} % de opciones), gana {round(10 * gana):.0f} de cada 10 veces.")
        elif gana < 0.55:
            out.append("Marque quien marque primero, el partido seguirá abierto.")
    return out


# Mezcla con el modelo de mercados (el que pone precio a tiros y córners): peso del modelo. Validado en Primera,
# ajustado en 2022-24 y comprobado en 2024-26 (y al revés): tiros −0,3/−0,5 %, córners −0,2/−1,8 %, posesión −1,7/−2,4 %
# de error medio frente a cualquiera de los dos por separado. Los dos aciertan parecido y se complementan.
MEZCLA = {"tiros": 0.7, "corners": 0.7, "posesion": 0.5}
# Segunda: en tiros la lectura pesa más (con el recuento oficial, mejor peso del modelo 0,3 en 2022-24 y 0,4 en
# 2024-26; con 0,4, error cuadrático −0,9 % y −0,7 % frente a 0,7). En córners la diferencia no llega al 0,5 %.
if config.SEGUNDA:
    MEZCLA = {**MEZCLA, "tiros": 0.4}

# Tiros con la fuerza que dicen las cuotas (motor11, 10/12/2026). En los partidos desiguales el favorito tira más, y el
# débil menos, de lo que dicen la lectura y el modelo mezclados. Sobre la cifra ya mezclada: local × exp(β·s) y
# visitante × exp(−β·s), con s = ln(P local / P visitante) de las cuotas del partido (Bet365; si faltan, odds_*).
# β elegido en un periodo y comprobado en el otro, error cuadrático de los tiros de cada equipo (recuento oficial):
# Primera β 0,03 en los dos ajustes, −1,01 % (2024-26) y −0,81 % (2022-24), 2026-27 −5,1 %; Segunda β 0,04 en los dos,
# −0,97 % y −0,77 %, 2026-27 +0,6 %. Log-verosimilitud (binomial negativa, r 15) mejor en las cuatro celdas. La
# ganancia está en el cuarto de partidos más desigual (−3,1 % y −2,4 %). En córners no pasa (−0,5/−0,35 % y +0,1/−0,3 %).
BETA_CUOTAS_TIROS = 0.03
if config.SEGUNDA:
    BETA_CUOTAS_TIROS = 0.04


def _fuerza_cuotas(r) -> float | None:
    """ln(P local / P visitante) según las cuotas del partido (el margen de la casa se cancela en el cociente)."""
    for h, a in (("b365_h", "b365_a"), ("odds_h", "odds_a")):
        try:
            oh, oa = float(r.get(h)), float(r.get(a))
        except (TypeError, ValueError):
            continue
        if oh == oh and oa == oa and oh > 1 and oa > 1:
            return float(np.log(oa / oh))
    return None


def modelo_exp(match_id: str) -> dict:
    """Lo que esperaba el modelo de mercados antes del partido: tiros, córners y posesión de cada lado
    (última predicción en vivo anterior al inicio; si no la hay, la del backtest)."""
    try:
        q = db.query("SELECT outcome, value, run_id, created_at, kind FROM predictions WHERE match_id=? AND model='blend' "
                     "AND market='EXP' AND outcome IN ('hs','as','hc','ac','hposs')", (match_id,))
    except Exception:
        return {}
    if q.empty:
        return {}
    lv = q[q.kind == "live"]
    if not lv.empty:
        from .recap import pre_kickoff
        lv = pre_kickoff(lv.assign(match_id=match_id), db.load_matches())
    q = lv if not lv.empty else q[q.kind == "backtest"]
    if q.empty:
        return {}
    q = q[q.run_id == q.sort_values("created_at").run_id.iloc[-1]]
    return {k: float(v) for k, v in zip(q.outcome, q.value) if v == v}


def _mezcla(lect, mod, col):
    w = MEZCLA[col]
    if mod is None or mod != mod:
        return lect
    if lect is None or lect != lect:
        return mod
    return w * mod + (1 - w) * lect


# Parte de cada cosa que llega antes del descanso (narración jugada a jugada, Primera 2023-26)
PRIMERA_PARTE = {"tiros": 0.451, "corners": 0.477, "tiros_cabeza": 0.441, "tiros_abp": 0.449, "tiros_contra": 0.45}


def _n9(k: int) -> str:
    """Del uno al nueve en letra, en una frase («tres o más»); «uno» porque no lleva nombre detrás."""
    return "uno" if k == 1 else N.letra9(str(k))


def _vigilar(c: dict) -> str:
    """Señal para el directo con su umbral al descanso: lo normal si la lectura va bien (≥ 50 % de que pase)."""
    ck = c.get("check") or ()
    if len(ck) >= 4 and ck[2] == "poisson" and ck[1] in PRIMERA_PARTE and ck[3] == ck[3]:
        umbral = lambda D: max((k for k in range(0, 30) if D.sf(k - 1) >= 0.5), default=0)
        k = umbral(_dist(ck[3] * PRIMERA_PARTE[ck[1]], ck[1]))
        if k >= 1:
            return f"{c['vigilar']}: {_n9(k)} o más al descanso"
        k = umbral(_dist(ck[3], ck[1]))   # tan pocos que al descanso no dicen nada: en el partido
        if k >= 1:
            return f"{c['vigilar']}: {_n9(k)} o más en el partido"
    return c["vigilar"]


def lectura(match_id: str, once: dict | None = None) -> dict | None:
    """Lectura completa de un partido (antes de que se juegue, con los datos hasta ese día). `once`:
    {equipo: set(jugadores)} del once confirmado; en los ya jugados se usa el once que salió."""
    m = db.load_matches().set_index("match_id")
    if match_id not in m.index:
        return None
    r = m.loc[match_id]
    T = team_match_table()
    A, B = profile(T, r.home, r.date), profile(T, r.away, r.date)
    if not A or not B:
        return None
    ref = league_ref(T, r.date)
    lam = None
    try:
        c = db.query("SELECT outcome, prob FROM catalog WHERE kind='live' AND match_id=? AND market='_PARAM'", (match_id,))
        if c.empty:
            c = db.query("SELECT outcome, prob_raw AS prob FROM catalog WHERE match_id=? AND market='_PARAM'", (match_id,))
        d = dict(zip(c.outcome, c.prob))
        if "lh" in d and "la" in d:
            lam = (float(d["lh"]), float(d["la"]))
    except Exception:
        pass
    if lam is None:   # goles esperados a partir del 1X2 y el +2,5 publicados
        try:
            from . import markets as mk
            c = db.query("SELECT market, outcome, prob, created_at FROM catalog WHERE kind='live' AND match_id=? "
                         "AND ((market='1X2') OR (market='TOT2.5' AND outcome='más'))", (match_id,))
            if not c.empty:
                c = c.sort_values("created_at").groupby(["market", "outcome"]).tail(1)
                d = {(a, b): v for a, b, v in zip(c.market, c.outcome, c.prob)}
                if all(k in d for k in (("1X2", "1"), ("1X2", "2"), ("TOT2.5", "más"))):
                    lam = mk.fit_lambdas(d[("1X2", "1")], d[("1X2", "2")], d[("TOT2.5", "más")], (1.4, 1.1))
        except Exception:
            pass
    if lam is None:   # sin predicción guardada (partidos antiguos): goles esperados a partir de las cuotas
        try:
            from . import markets as mk
            from .engine import market_implied
            mi = market_implied(m.reset_index()[m.reset_index().match_id == match_id]).dropna()
            if len(mi):
                x = mi.iloc[0]
                lam = mk.fit_lambdas(float(x.mH), float(x.mA), float(x.mO), (1.4, 1.1))
        except Exception:
            pass
    perfiles = {}
    for nm, X in ((r.home, A), (r.away, B)):
        perfiles[nm] = {mo: [{"col": col, "nombre": nombre, "valor": X.get(col), "pct": pct(ref, col, X.get(col, np.nan)),
                              "mas": mas} for col, nombre, mom, mas in METRICAS if mom == mo] for mo in MOMENTOS}
        perfiles[nm]["_n"] = int(X.get("n", N_PERFIL))
        perfiles[nm]["_estado"] = {k: X.get(k) for k in ("t90_gan", "t90_emp", "t90_per", "tc90_gan", "tc90_emp", "tc90_per")}
        perfiles[nm]["_suerte"] = {"goles_vs_xg": X["goles_vs_xg"], "goles_c_vs_xg": X["goles_c_vs_xg"], "n": X.get("n_xg", X["n"])}
    lm = league_means(T, r.date)
    mod = modelo_exp(match_id)
    cx = cruces(A, B, ref, r.home, r.away, lm, mod)
    gu = guion(A, B, r.home, r.away, lam, lm, fecha=r.date)
    gu["esperado"] = {r.home: esperado(A, B, lm, lado="home"), r.away: esperado(B, A, lm, lado="away")}
    if mod:   # lo que espera el modelo de mercados, mezclado (ver MEZCLA)
        for t, sd in ((r.home, "h"), (r.away, "a")):
            E = gu["esperado"][t]
            E["tiros"] = _mezcla(E.get("tiros"), mod.get(f"{sd}s"), "tiros")
            E["corners"] = _mezcla(E.get("corners"), mod.get(f"{sd}c"), "corners")
        s_cuotas = _fuerza_cuotas(r)   # el favorito según las cuotas tira algo más (ver BETA_CUOTAS_TIROS)
        if s_cuotas is not None:
            for t, signo in ((r.home, 1.0), (r.away, -1.0)):
                E = gu["esperado"][t]
                if E.get("tiros") == E.get("tiros") and E.get("tiros") is not None:
                    E["tiros"] = E["tiros"] * float(np.exp(signo * BETA_CUOTAS_TIROS * s_cuotas))
        gu["tiros_a"], gu["tiros_b"] = gu["esperado"][r.home]["tiros"], gu["esperado"][r.away]["tiros"]
        if mod.get("hposs") is not None:
            gu["posesion_a"] = _mezcla(gu["posesion_a"], mod["hposs"], "posesion")
        gu["modelo"] = mod
    # once confirmado: el xG esperado baja por los titulares habituales que no juegan
    gu["once"] = {}
    try:
        if once is None and bool(r.played):
            tit_all = _titulares()
            once = {t: tit_all.get((match_id, t)) for t in (r.home, r.away)}
        if once:
            tit_all = _titulares()
            for t in (r.home, r.away):
                xi = once.get(t)
                if not xi:
                    continue
                share, fuera = xg_ausentes(T, tit_all, t, r.date, set(xi))
                if share > 0 and gu["esperado"][t].get("xg") == gu["esperado"][t].get("xg"):
                    antes = gu["esperado"][t]["xg"]
                    gu["esperado"][t]["xg"] = antes * (1 - ALFA_ONCE * share)
                    gu["once"][t] = {"fuera": fuera, "xg_antes": antes, "xg_despues": gu["esperado"][t]["xg"]}
    except Exception:
        pass
    # la liga en cada cifra (media y extremos de los equipos de las dos últimas temporadas): la escala de «Cómo juega cada uno»
    liga = {c: {"media": float(ref[c].mean()), "min": float(ref[c].min()), "max": float(ref[c].max())}
            for c in ref.columns if ref[c].notna().any()}
    return {"match_id": match_id, "home": r.home, "away": r.away, "perfiles": perfiles, "cruces": cx[:4], "guion": gu,
            "vigilar": [_vigilar(c) for c in cx[:3]], "raw": {"A": A, "B": B}, "liga": liga}


def markdown(L: dict) -> str:
    """Bloque de texto para el dossier del analista."""
    if not L:
        return ""
    na, nb = L["home"], L["away"]
    out = ["## Lectura por momentos del juego (motor, últimos partidos de cada equipo, percentil frente a la liga)"]
    # equipos sin narración en sus últimos partidos (menos de 5 con ella: Segunda desde 2024-25)
    sin = [nm for nm in (na, nb) if L["perfiles"][nm]["_suerte"]["goles_vs_xg"] != L["perfiles"][nm]["_suerte"]["goles_vs_xg"]]
    for nm in (na, nb):
        P = L["perfiles"][nm]
        out.append(f"### {nm}")
        for mo, titulo in MOMENTOS.items():
            items = [x for x in P[mo] if x["pct"] == x["pct"]]
            if not items:
                continue
            txt = "; ".join(f"{x['nombre']} {_f(100 * x['valor'], 0) + ' %' if x['col'].startswith('pct_') or x['col'] == 'precision' else (_f(x['valor'], 0) + ' %' if x['col'] == 'posesion' else _f(x['valor'], 2 if x['col'].startswith('xg') else 1))}"
                            f" ({nivel(x['pct'])})" for x in items)
            out.append(f"- **{titulo}**: {txt}")
        e = P["_estado"]
        if nm not in sin and any(v == v and v is not None for v in e.values()):
            out.append(f"- **Según el marcador** (tiros por 90 / concedidos por 90): ganando {_f(e['t90_gan'])}/{_f(e['tc90_gan'])}, "
                       f"empatando {_f(e['t90_emp'])}/{_f(e['tc90_emp'])}, perdiendo {_f(e['t90_per'])}/{_f(e['tc90_per'])}")
        s = P["_suerte"]
        if s["goles_vs_xg"] == s["goles_vs_xg"]:
            sg = lambda v: ("+" if v > 0.05 else "−" if v < -0.05 else "") + _f(abs(v))
            out.append(f"- **Goles frente a xG** en sus {s['n']} partidos con narración: marcados {sg(s['goles_vs_xg'])}, "
                       f"encajados {sg(s['goles_c_vs_xg'])} (positivo en marcados = definición por encima de lo normal; "
                       "en encajados = recibe más de lo que concede)")
    if sin:
        out.append(f"- _Sin narración jugada a jugada en los últimos partidos de {' ni de '.join(sin)} (ESPN no la da en Segunda desde 2024-25), "
                   "y sin centros ni balones largos en la estadística: no hay xG, tiros según el marcador, remates de cabeza, contras "
                   "ni tiros a balón parado. "
                   "La lectura se apoya en posesión, pases, tiros y córners; no escribas tesis sobre lo que falta._")
    if L["cruces"]:
        out.append("### Dónde se decide (cruces)")
        out += [f"- [{MOMENTOS[c['momento']]}] {c['texto']} (fuerza {_f(c['fuerza'], 2)})" for c in L["cruces"]]
    elif sin:
        out.append("### Dónde se decide (cruces)")
        out.append("- Sin cruces claros: los que salen de la narración (cabeza, contra, balón parado, bandas, presión) no se pueden "
                   "calcular sin ella, y en córners ninguno de los dos se sale de lo habitual.")
    g = L["guion"]
    out.append("### Guion")
    out.append(f"- Arranque: posesión esperada de {na} ~{_f(g['posesion_a'], 0)} %; tiros esperados {na} {_f(g['tiros_a'])} · {nb} {_f(g['tiros_b'])}.")
    for e in g["escenarios"]:
        out.append(f"- {e['k']} ({_f(100 * e['p'], 0)} %): {e['texto']}")
    if L["vigilar"]:
        out.append("- Qué vigilar: " + "; ".join(L["vigilar"]) + ".")
    for t, o in (g.get("once") or {}).items():
        out.append(f"- Once de {t}: sin {', '.join(f'{p} ({100 * x:.0f} % del xG)' for p, x in o['fuera'][:4])}; "
                   f"xG esperado de {_f(o['xg_antes'], 2)} a {_f(o['xg_despues'], 2)}.")
    # punto de partida de las tesis de lectura
    from scipy.stats import nbinom, poisson
    STAT = {"tiros_cabeza": "tiros_cabeza", "tiros_abp": "tiros_balon_parado", "tiros_contra": "tiros_contraataque",
            "corners": "corners", "tiros": "tiros"}
    out.append("### Números esperados por canal (punto de partida de las tesis de lectura; stat = <nombre>_local / _visitante)")
    for nm, suf in ((na, "local"), (nb, "visitante")):
        ex = L["guion"].get("esperado", {}).get(nm, {})
        parts = []
        for f, st in STAT.items():
            mu = ex.get(f)
            if mu is None or mu != mu:
                continue
            r_ = DISP.get(f)
            sf = (lambda k: float(nbinom.sf(k - 1, r_, r_ / (r_ + mu)))) if r_ else (lambda k: float(poisson.sf(k - 1, mu)))
            ks = [1, 2, 3] if mu < 4 else [int(mu) - 2, int(mu), int(mu) + 2]
            parts.append(f"{st}_{suf}: media {_f(mu)} · " + " · ".join(f"≥{k}: {100 * sf(k):.0f} %" for k in ks if k > 0))
        if ex.get("xg") == ex.get("xg"):
            parts.append(f"xg_{suf}: {_f(ex.get('xg'), 2)}")
        out.append(f"- {nm}: " + " | ".join(parts))
    if not sin:   # salen de la narración: sin ella no se pueden comprobar
        out.append("- Otras stats de lectura: pct_tiros_area_<lado> (en %), faltas_campo_rival_<lado>, fueras_juego_<lado>, tiros_tras_centro_<lado>.")
    return "\n".join(out)


# ============================================================================ evaluación de la lectura
def _team_avg(T: pd.DataFrame, team: str, before, col: str) -> float:
    g = T[(T.team == team) & (pd.to_datetime(T.date) < pd.Timestamp(before))].sort_values("date").tail(N_PERFIL)
    if col not in g or len(g) < 5:
        return np.nan
    w = _weights(len(g)); v = g[col].to_numpy(float); ok = ~np.isnan(v)
    return float(np.sum(v[ok] * w[ok]) / w[ok].sum()) if ok.any() else np.nan


def evaluate(match_id: str, L: dict | None = None, T: pd.DataFrame | None = None) -> dict | None:
    """Compara la lectura previa con lo que pasó. Cada punto vale 1 si se cumplió (nota = media)."""
    T = team_match_table() if T is None else T
    L = L or lectura(match_id)
    real = T[T.match_id == match_id]
    if L is None or real.empty:
        return None
    R = {r.team: r for r in real.itertuples()}
    na, nb = L["home"], L["away"]
    if na not in R or nb not in R:
        return None
    m = db.load_matches().set_index("match_id")
    date = m.loc[match_id].date
    puntos = []
    g = L["guion"]
    from scipy.stats import norm
    if g["posesion_a"] == g["posesion_a"] and R[na].posesion == R[na].posesion and R[na].posesion > 0:
        puntos.append({"punto": f"Posesión de {na} ~{_f(g['posesion_a'], 0)} % (±{POS_MARGEN})", "real": f"{_f(R[na].posesion, 0)} %",
                       "ok": abs(R[na].posesion - g["posesion_a"]) <= POS_MARGEN, "p": float(2 * norm.cdf(POS_MARGEN / POS_SD) - 1),
                       "_m": ({"col": "posesion", "side": "home", "mu": g["posesion_a"], "margen": POS_MARGEN}, R[na].posesion)})
    for nm, esp in ((na, g["tiros_a"]), (nb, g["tiros_b"])):
        puntos.append({"punto": f"Tiros de {nm} ~{_f(esp)}", "real": str(R[nm].tiros), "ok": poisson_ok(R[nm].tiros, esp, col="tiros"),
                       "p": cobertura(esp, "tiros")[2],
                       "_m": ({"col": "tiros", "side": "home" if nm == na else "away", "mu": esp}, R[nm].tiros)})
    quien = na if g["tiros_a"] >= g["tiros_b"] else nb
    otro = nb if quien == na else na
    ea, eb = (g["tiros_a"], g["tiros_b"]) if quien == na else (g["tiros_b"], g["tiros_a"])
    # el empate a tiros cuenta como cumplido y p_mas promete P(A ≥ B): por eso la frase dice «tanto o más».
    # Probado el 6/12/2026 contar el empate como fallo (A > B con P(A > B)): en Primera 2026-27 la diferencia entre
    # previsto y real pasa de 2,6 a 6,8 puntos y en Segunda 2026-27 de 1,9 a 3,2; no se adopta (manual, sección 6).
    puntos.append({"punto": f"{quien} tira tanto o más que {otro}", "real": f"{R[quien].tiros}-{R[otro].tiros}",
                   "ok": R[quien].tiros >= R[otro].tiros, "p": p_mas(ea, eb),
                   "_m": ({"col": "quien", "side": "home" if quien == na else "away", "mu": ea, "mu_b": eb}, None)})
    for c in L["cruces"]:
        if not c.get("check"):
            continue
        team, col, op = c["check"][:3]
        v = getattr(R[team], col, np.nan)
        if op == "binom":   # % de faltas en campo rival: beta-binomial (varía más de un partido a otro que una binomial)
            from scipy.stats import betabinom
            p0 = c["check"][3]
            n_ = getattr(R[team], "faltas_ubicadas", 0)
            n_ = int(n_) if n_ == n_ and n_ is not None else 0
            if p0 is None or p0 != p0 or v != v or n_ < 4:
                continue
            Bb = betabinom(n_, max(p0, 0.01) * K_PRESION, max(1 - p0, 0.01) * K_PRESION)
            lo, hi = Bb.ppf((1 - COBERTURA) / 2), Bb.ppf(1 - (1 - COBERTURA) / 2)
            k_ = round(v * n_)
            rot = c['vigilar'].replace("Faltas ", "De las faltas ", 1).replace(" en campo rival", ", las que hace en campo rival")
            puntos.append({"punto": f"{rot} ~{_f(100 * p0, 0)} %", "real": f"{_f(100 * v, 0)} %",
                           "ok": bool(lo <= k_ <= hi), "p": float(Bb.cdf(hi) - (Bb.cdf(lo - 1) if lo > 0 else 0.0))})
            continue
        if op == "poisson":
            ref = c["check"][3]
            if ref is None or ref != ref or v != v:
                continue
            ok = poisson_ok(v, ref, col=col)
            puntos.append({"punto": f"{c['vigilar']} ~{_f(ref)}", "real": _f(v, 0), "ok": bool(ok), "p": cobertura(ref, col)[2],
                           "_m": ({"col": col, "side": "home" if team == na else "away", "mu": ref}, v)})
            continue
        ref = _team_avg(T, team, date, col)
        if ref != ref or v != v:
            continue
        ok = v >= ref if op == ">=" else v <= ref
        puntos.append({"punto": c["vigilar"], "real": f"{_f(v if not col.startswith('pct_') else 100 * v, 0 if col.startswith('pct_') else 1)}"
                       f" (su media {_f(ref if not col.startswith('pct_') else 100 * ref, 0 if col.startswith('pct_') else 1)})", "ok": bool(ok),
                       "p": 0.5})
    # 18/12/2026: en cada fallo, si lo explica el marcador (futbol/marcador.py; manual, sección 6, motor2-1)
    ctx = None
    if any(not p["ok"] and "_m" in p for p in puntos):
        try:
            from . import marcador as MC
            rr = m.loc[match_id]
            gl = db.query("SELECT minuto, side FROM pbp_goals WHERE match_id = ?", (match_id,))
            ctx = MC.contexto(gl, rr.fthg, rr.ftag, MC.lambdas_cuotas(rr))
        except Exception:
            ctx = None
    for p in puntos:
        mm = p.pop("_m", None)
        if p["ok"]:
            continue
        if mm is None or ctx is None:
            p["marcador"] = "sin cálculo"
            continue
        from . import marcador as MC
        try:
            p["marcador"] = MC.causa(mm[0], mm[1], ctx)
        except Exception:
            p["marcador"] = "sin cálculo"
    nota = float(np.mean([p["ok"] for p in puntos])) if puntos else np.nan
    esperada = float(np.mean([p.get("p", 0.6) for p in puntos])) if puntos else np.nan
    return {"match_id": match_id, "nota": nota, "esperada": esperada, "puntos": puntos}


def backtest(seasons: list[str], verbose: bool = True) -> pd.DataFrame:
    """Nota de la lectura en todos los partidos de esas temporadas (lectura hecha solo con datos anteriores)."""
    T = team_match_table()
    m = db.load_matches()
    ids = m[m.season.isin(seasons) & m.played & m.match_id.isin(set(T.match_id))].sort_values("date").match_id
    rows = []
    for mid in ids:
        L = lectura(mid)
        ev = evaluate(mid, L, T) if L else None
        if not ev:
            continue
        for p in ev["puntos"]:
            tipo = ("posesión" if p["punto"].startswith("Posesión") else "tiros" if (p["punto"].startswith("Tiros de") and not _es_cruce(p, L))
                    else "quién tira más" if ("o más que" in p["punto"] or "tira más" in p["punto"])
                    else "cruce: " + next((c["momento"] for c in L["cruces"] if p["punto"].startswith(c["vigilar"])), "?"))
            rows.append({"match_id": mid, "tipo": tipo, "ok": p["ok"], "p": p.get("p", np.nan)})
    D = pd.DataFrame(rows)
    if verbose and len(D):
        print(D.groupby("tipo").agg(cumplido=("ok", "mean"), esperado=("p", "mean"), n=("ok", "count")).round(3).to_string())
        print("nota media de lectura:", round(D.groupby("match_id").ok.mean().mean(), 3))
    return D


def valor_lectura(seasons: list[str], shrink: dict | None = None) -> pd.DataFrame:
    """¿Aporta el cruce de perfiles? Error medio por canal: predicción por cruce (lo mío × lo que concede el rival)
    frente a la media propia sin mirar al rival. Menos error = mejor lectura."""
    T = team_match_table()
    m = db.load_matches()
    ids = set(m[m.season.isin(seasons) & m.played].match_id)
    rows = []
    for r in T[T.match_id.isin(ids)].sort_values("date").itertuples():
        A, B = profile(T, r.team, r.date), profile(T, r.rival, r.date)
        if not A or not B:
            continue
        lm = league_means(T, r.date)
        ex = esperado(A, B, lm, shrink, lado=r.side)
        for f, c, nombre in CANALES:
            v = getattr(r, f)
            if v != v or ex[f] != ex[f] or A.get(f) != A.get(f):
                continue
            rows.append({"canal": nombre, "real": v, "lectura": ex[f], "media_propia": A[f]})
    D = pd.DataFrame(rows)
    out = D.groupby("canal").apply(lambda g: pd.Series({
        "error_lectura": (g.real - g.lectura).abs().mean(), "error_media_propia": (g.real - g.media_propia).abs().mean(), "n": len(g)}))
    out["mejora_%"] = 100 * (1 - out.error_lectura / out.error_media_propia)
    return out.round(3)


# ============================================================================ nota de la temporada
LECTURA_VERSION = 17  # súbelo al cambiar el motor: se recalculan las evaluaciones guardadas (17: el cruce «desde fuera del área» pasa a «desde dentro del área», del revés, 18/12/2026; 16: «desde fuera del área» deja de contar como tiros de cada equipo, 18/12/2026; 15: POS_SD 8,1 en Primera, 11/12/2026; 11: faltas bien leídas, K_PRESION 50 y presión acercada a la media, 8/12/2026; 13: tiros con la fuerza de las cuotas, BETA_CUOTAS_TIROS; 14: márgenes del 80 % en vez del 60 % y posesión ±11, 10/12/2026)


def _es_cruce(p: dict, L: dict) -> bool:
    """El punto sale de un cruce. «Tiros del X desde fuera del área» también empieza por «Tiros de» y se contaba
    con los tiros de cada equipo (arreglado el 18/12/2026)."""
    return any(p["punto"].startswith(c["vigilar"]) for c in (L or {}).get("cruces", []))


def _tipo(p: dict, L: dict) -> str:
    if p["punto"].startswith("Posesión"):
        return "posesión"
    if p["punto"].startswith("Tiros de") and not _es_cruce(p, L):
        return "tiros de cada equipo"
    if "o más que" in p["punto"] or "tira más" in p["punto"]:
        return "quién tira más"
    mo = next((c["momento"] for c in L["cruces"] if p["punto"].startswith(c["vigilar"])), None)
    return "cruce: " + MOMENTOS.get(mo, "otro").lower() if mo else "cruce"


def season_scores(season: str, verbose: bool = False) -> pd.DataFrame:
    """Evaluación de la lectura de cada partido jugado de la temporada (guardada en lectura_eval; solo se
    calculan los que faltan)."""
    try:
        have = db.query("SELECT * FROM lectura_eval WHERE season=? AND version=?", (season, LECTURA_VERSION))
    except Exception:
        have = pd.DataFrame()
    m = db.load_matches()
    T = team_match_table()
    played = m[(m.season == season) & m.played & m.match_id.isin(set(T.match_id))].sort_values("date")
    todo = [x for x in played.match_id if have.empty or x not in set(have.match_id)]
    rows = []
    for mid in todo:
        L = lectura(mid)
        ev = evaluate(mid, L, T) if L else None
        r = played[played.match_id == mid].iloc[0]
        if not ev or not ev["puntos"]:
            rows.append({"match_id": mid, "season": season, "matchday": r.matchday, "home": r.home, "away": r.away,
                         "tipo": "_sin_lectura", "punto": "", "real": "", "ok": np.nan, "p": np.nan, "version": LECTURA_VERSION})
            continue
        for p in ev["puntos"]:
            rows.append({"match_id": mid, "season": season, "matchday": r.matchday, "home": r.home, "away": r.away,
                         "tipo": _tipo(p, L), "punto": p["punto"], "real": p["real"], "ok": float(p["ok"]),
                         "p": float(p.get("p", np.nan)), "marcador": p.get("marcador"), "version": LECTURA_VERSION})
    if rows:
        new = pd.DataFrame(rows)
        with db.connect() as con:
            try:
                con.execute("DELETE FROM lectura_eval WHERE season=? AND version<>?", (season, LECTURA_VERSION))
            except Exception:
                pass
            try:   # columna nueva: probabilidad de cada punto
                cols = [x[1] for x in con.execute("PRAGMA table_info(lectura_eval)").fetchall()]
                if cols and "p" not in cols:
                    con.execute("ALTER TABLE lectura_eval ADD COLUMN p REAL")
                if cols and "marcador" not in cols:   # 18/12/2026: causa «marcador» calculada de cada fallo
                    con.execute("ALTER TABLE lectura_eval ADD COLUMN marcador TEXT")
            except Exception:
                pass
            new.to_sql("lectura_eval", con, if_exists="append", index=False)
        have = pd.concat([have, new], ignore_index=True) if not have.empty else new
        if verbose:
            print(f"  evaluadas {len(todo)} lecturas nuevas")
    return have[have.tipo != "_sin_lectura"] if not have.empty else have


# ============================================================================ perfiles según el once
ONCE_COLS = ("xg", "tiros", "xg_c", "tiros_c", "posesion")
K_ONCE = 6.0          # partidos «sin él» que hacen falta para fiarse a medias del efecto


def _titulares() -> dict:
    ps = db.load_table("player_stats")
    ps = ps[ps.starter == 1]
    return {k: set(g.player) for k, g in ps.groupby(["match_id", "team"])}


def efectos_jugadores(T: pd.DataFrame, tit: dict, team: str, before, n: int = 38) -> dict:
    """Para cada titular habitual (≥ 50 % de titularidades), cuánto cambia el juego del equipo cuando NO juega:
    media sin él − media de todos los partidos, contraída según cuántos partidos hay sin él."""
    g = T[(T.team == team) & (pd.to_datetime(T.date) < pd.Timestamp(before))].sort_values("date").tail(n)
    g = g[[(mid, team) in tit for mid in g.match_id]]
    if len(g) < 10:
        return {}
    starts = {}
    for mid in g.match_id:
        for pl in tit[(mid, team)]:
            starts[pl] = starts.get(pl, 0) + 1
    out = {}
    for pl, c in starts.items():
        rate = c / len(g)
        if rate < 0.5:
            continue
        sin = g[[pl not in tit[(mid, team)] for mid in g.match_id]]
        if len(sin) < 2:
            continue
        w = len(sin) / (len(sin) + K_ONCE)
        out[pl] = {"rate": rate, "n_sin": len(sin),
                   **{c_: float(w * (sin[c_].mean() - g[c_].mean())) for c_ in ONCE_COLS if c_ in g and sin[c_].notna().any()}}
    return out


def ajuste_once(T: pd.DataFrame, tit: dict, team: str, before, xi: set) -> tuple[dict, list]:
    """Corrección del perfil por los titulares habituales que no están en el once."""
    ef = efectos_jugadores(T, tit, team, before)
    fuera = [pl for pl in ef if pl not in xi]
    d = {c_: sum(ef[pl].get(c_, 0.0) for pl in fuera) for c_ in ONCE_COLS}
    return d, fuera


def valor_once(seasons: list[str]) -> pd.DataFrame:
    """¿Mejora la lectura al ajustar los perfiles con el once real? Error medio con y sin ajuste."""
    T = team_match_table()
    tit = _titulares()
    m = db.load_matches()
    ids = set(m[m.season.isin(seasons) & m.played].match_id)
    rows = []
    for r in T[T.match_id.isin(ids) & (T.detalle == 1)].sort_values("date").itertuples():
        xa, xb = tit.get((r.match_id, r.team)), tit.get((r.match_id, r.rival))
        if not xa or not xb:
            continue
        A, B = profile(T, r.team, r.date), profile(T, r.rival, r.date)
        if not A or not B:
            continue
        lm = league_means(T, r.date)
        da, _ = ajuste_once(T, tit, r.team, r.date, xa)
        db_, _ = ajuste_once(T, tit, r.rival, r.date, xb)
        A2 = {**A, **{c: A[c] + da.get(c, 0) for c in ONCE_COLS if A.get(c) == A.get(c)}}
        B2 = {**B, **{c: B[c] + db_.get(c, 0) for c in ONCE_COLS if B.get(c) == B.get(c)}}
        e0, e1 = esperado(A, B, lm, lado=r.side), esperado(A2, B2, lm, lado=r.side)
        for c in ("xg", "tiros"):
            if getattr(r, c) == getattr(r, c):
                rows.append({"canal": c, "real": getattr(r, c), "sin_once": e0[c], "con_once": e1[c],
                             "cambia": abs(e1[c] - e0[c]) > 1e-9})
        if r.posesion == r.posesion and A.get("posesion") == A.get("posesion") and B.get("posesion") == B.get("posesion"):
            p0 = POS_COEF[0] + POS_COEF[1] * (A["posesion"] - 50) + POS_COEF[2] * (B["posesion"] - 50)
            p1 = POS_COEF[0] + POS_COEF[1] * (A2["posesion"] - 50) + POS_COEF[2] * (B2["posesion"] - 50)
            if r.side == "away":
                p0, p1 = (POS_COEF[0] + POS_COEF[1] * (B["posesion"] - 50) + POS_COEF[2] * (A["posesion"] - 50),
                          POS_COEF[0] + POS_COEF[1] * (B2["posesion"] - 50) + POS_COEF[2] * (A2["posesion"] - 50))
                p0, p1 = 100 - p0, 100 - p1
            rows.append({"canal": "posesion", "real": r.posesion, "sin_once": p0, "con_once": p1, "cambia": abs(p1 - p0) > 1e-9})
    D = pd.DataFrame(rows)
    out = D.groupby("canal").apply(lambda g: pd.Series({
        "error_sin_once": (g.real - g.sin_once).abs().mean(), "error_con_once": (g.real - g.con_once).abs().mean(),
        "n": len(g), "partidos_con_ajuste": int(g.cambia.sum())}))
    out["mejora_%"] = 100 * (1 - out.error_con_once / out.error_sin_once)
    return out.round(3)


# ---------------------------------------------------------------------------- ajuste por once (solo xG a favor)
ALFA_ONCE = 0.3       # parte del xG del titular ausente que NO cubre su sustituto (ajustado en 2024-25;
                      # fuera de muestra 2025-26: error del xG esperado 0,524 frente a 0,530 sin ajuste)
_PX: dict = {}


def _xg_jugadores() -> pd.Series:
    if "px" not in _PX:
        S = db.query("SELECT match_id, team, jugador, zona, cuerpo, asistencia, situacion, resultado FROM pbp_shots")
        S["xg"] = xg_of(S, fit_xg(S))
        _PX["px"] = S.groupby(["match_id", "team", "jugador"]).xg.sum()
    return _PX["px"]


def xg_ausentes(T: pd.DataFrame, tit: dict, team: str, before, xi: set) -> tuple[float, list]:
    """Parte del xG del equipo (últimos 38 partidos) que generan los titulares habituales (≥ 60 %) que no
    están en el once."""
    px = _xg_jugadores()
    g = T[(T.team == team) & (pd.to_datetime(T.date) < pd.Timestamp(before))].sort_values("date").tail(38)
    g = g[[(mid, team) in tit for mid in g.match_id]]
    if len(g) < 10 or g.xg.sum() <= 0:
        return 0.0, []
    sh = {}
    for mid in g.match_id:
        for pl in tit[(mid, team)]:
            v = sh.setdefault(pl, [0, 0.0])
            v[0] += 1
            v[1] += float(px.get((mid, team, pl), 0.0))
    recientes = set().union(*[tit[(mid, team)] for mid in g.match_id.tail(8)])   # siguen en la rotación
    fuera = [(pl, v[1] / g.xg.sum()) for pl, v in sh.items() if v[0] / len(g) >= 0.6 and pl not in xi and pl in recientes]
    return float(sum(x for _, x in fuera)), sorted(fuera, key=lambda x: -x[1])
