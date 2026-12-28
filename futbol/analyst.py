"""El analista: dossier por partido, previa razonada con tesis comprobables, autopsia y cuaderno.

Flujo:
  1. `dossier(match_id)` reúne TODO lo relevante del partido en un expediente (JSON + texto):
     lo que dicen modelos y mercado, cómo llegan los equipos, qué se juegan, choque de estilos,
     once (confirmado o probable) y bajas, duelos por banda, jugadores clave, árbitro,
     calendario, clima, noticias y lecciones del cuaderno.
  2. Claude lee el dossier y escribe la previa: texto + TESIS concretas, cada una con una
     comprobación automática y una confianza (0-1). Se guarda sellada (SHA-256) antes del partido.
  3. `autopsia()` comprueba cada tesis con la estadística real cuando se juega el partido y mide
     si la confianza estaba bien calibrada.
  4. Las lecciones (qué razonamiento falló y por qué) se apuntan en el cuaderno, que el dossier
     incluye en las siguientes previas.

Vocabulario de comprobaciones (campo "stat" de cada tesis):
  resultado (1/X/2) · goles_local · goles_visitante · goles_total · ambos_marcan (1/0)
  posesion_local · faltas_local · faltas_visitante · faltas_total · tarjetas_local ·
  tarjetas_visitante · tarjetas_total · corners_local · corners_visitante · corners_total ·
  tiros_local · tiros_visitante · tiros_puerta_local · tiros_puerta_visitante · centros_local ·
  centros_visitante · goles_1a_parte
  jugador_tarjeta:<nombre> (1/0) · jugador_gol:<nombre> (1/0) · jugador_faltas_recibidas:<nombre> ·
  jugador_faltas_cometidas:<nombre> · jugador_tiros:<nombre> · jugador_tiros_puerta:<nombre>
Operadores: ">", ">=", "<", "<=", "==", "!=".
"""
from __future__ import annotations

import hashlib
import json
import unicodedata

import numpy as np
import pandas as pd

from . import config, db

DIR = config.DATA_DIR / "analisis"
CUADERNO = config.DATA_DIR / "cuaderno.md"
OPS = {">": np.greater, ">=": np.greater_equal, "<": np.less, "<=": np.less_equal,
       "==": np.equal, "!=": np.not_equal}


def _plain(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", str(s)) if not unicodedata.combining(c)).lower().strip()


# ----------------------------------------------------------------------------
# Valor real de cada estadística
# ----------------------------------------------------------------------------
def actual(stat: str, r, tb: pd.DataFrame | None, ps: pd.DataFrame | None):
    """Valor real de `stat` en el partido (fila de matches), o None si no hay dato."""
    def v(x):
        return None if x is None or (isinstance(x, float) and np.isnan(x)) else float(x)
    hy = lambda c, rr: (v(getattr(r, c)) or 0) + (v(getattr(r, rr)) or 0)
    base = {
        "goles_local": v(r.fthg), "goles_visitante": v(r.ftag),
        "goles_total": v(r.fthg + r.ftag) if v(r.fthg) is not None else None,
        "ambos_marcan": float(r.fthg > 0 and r.ftag > 0) if v(r.fthg) is not None else None,
        "resultado": ("1" if r.fthg > r.ftag else "X" if r.fthg == r.ftag else "2") if v(r.fthg) is not None else None,
        "goles_1a_parte": v(r.hthg + r.htag) if v(r.hthg) is not None else None,
        "faltas_local": v(r.hf), "faltas_visitante": v(r.af),
        "faltas_total": v(r.hf + r.af) if v(r.hf) is not None else None,
        "tarjetas_local": hy("hy", "hr") if v(r.hy) is not None else None,
        "tarjetas_visitante": hy("ay", "ar") if v(r.ay) is not None else None,
        "corners_local": v(r.hc), "corners_visitante": v(r.ac),
        "corners_total": v(r.hc + r.ac) if v(r.hc) is not None else None,
        "tiros_local": v(r.hs), "tiros_visitante": v(r.as_),
        "tiros_puerta_local": v(r.hst), "tiros_puerta_visitante": v(r.ast),
    }
    base["tarjetas_total"] = (base["tarjetas_local"] + base["tarjetas_visitante"]) \
        if base["tarjetas_local"] is not None and base["tarjetas_visitante"] is not None else None
    if stat in base:
        return base[stat]
    if tb is not None and not tb.empty:
        t = tb.set_index("side")
        tm = {"posesion_local": ("home", "possessionPct"), "centros_local": ("home", "totalCrosses"),
              "centros_visitante": ("away", "totalCrosses")}
        if stat in tm and tm[stat][0] in t.index:
            x = v(t.loc[tm[stat][0], tm[stat][1]])
            return None if x == 0 and tm[stat][1] == "totalCrosses" else x   # ESPN deja a 0 los centros que no da
    # tesis de lectura (motor de lectura, narración jugada a jugada): <métrica>_local / <métrica>_visitante
    LECT = {"tiros_cabeza": "tiros_cabeza", "tiros_balon_parado": "tiros_abp", "tiros_contraataque": "tiros_contra",
            "xg": "xg", "pct_tiros_area": "pct_area", "faltas_campo_rival": "faltas_alto", "fueras_juego": "fueras_juego",
            "tiros_tras_centro": None}
    for k, col in LECT.items():
        for suf, side in (("_local", "home"), ("_visitante", "away")):
            if stat == k + suf:
                try:
                    T = db.query("SELECT * FROM lectura_tm WHERE match_id=? AND side=?", (r.match_id, side))
                except Exception:
                    return None
                if T.empty:
                    return None
                if col is None:   # tiros tras centro = % tras centro × tiros
                    return v(T.pct_centro.iloc[0] * T.tiros.iloc[0])
                x = v(T[col].iloc[0])
                return 100 * x if x is not None and col.startswith("pct_") else x
    if ":" in stat and ps is not None and not ps.empty:
        kind, name = stat.split(":", 1)
        rowp = ps[ps.player.map(_plain) == _plain(name)]
        if rowp.empty:
            rowp = ps[ps.player.map(_plain).str.contains(_plain(name), regex=False)]
        played = not rowp.empty
        col = {"jugador_tarjeta": "yellowCards", "jugador_gol": "totalGoals",
               "jugador_faltas_recibidas": "foulsSuffered", "jugador_faltas_cometidas": "foulsCommitted",
               "jugador_tiros": "totalShots", "jugador_tiros_puerta": "shotsOnTarget"}.get(kind)
        if col is None or not played:
            return "no_jugo" if col else None
        x = rowp.iloc[0]
        if kind == "jugador_tarjeta":
            return float((v(x.yellowCards) or 0) + (v(x.redCards) or 0) > 0)
        if kind == "jugador_gol":
            return float((v(x.totalGoals) or 0) > 0)
        return v(x[col])
    return None


def check(thesis: dict, r, tb, ps) -> tuple[str, object]:
    val = actual(thesis["stat"], r, tb, ps)
    if val is None:
        return "sin_dato", None
    if val == "no_jugo":
        return "anulada", "no jugó"
    target = thesis["valor"]
    if isinstance(val, str) or isinstance(target, str):
        ok = (str(val) == str(target)) if thesis["op"] == "==" else (str(val) != str(target))
    else:
        ok = bool(OPS[thesis["op"]](val, float(target)))
    return ("acierto" if ok else "fallo"), val


# ----------------------------------------------------------------------------
# Guardar previa (sellada) y autopsia
# ----------------------------------------------------------------------------
def validate(doc: dict) -> list[str]:
    errs = []
    if not doc.get("previa"):
        errs.append("falta el texto de la previa")
    for i, t in enumerate(doc.get("tesis", [])):
        for k in ("texto", "stat", "op", "valor", "confianza"):
            if k not in t:
                errs.append(f"tesis {i + 1}: falta '{k}'")
        if t.get("op") not in OPS:
            errs.append(f"tesis {i + 1}: operador no válido")
        c = t.get("confianza", 0)
        if not (0.5 <= float(c) <= 0.99):
            errs.append(f"tesis {i + 1}: la confianza debe estar entre 0,5 y 0,99")
    return errs


TESIS_MIN = 0.70   # 10/12/2026, pedido por el usuario: las tesis se escriben para acertar unas 4 de cada 5


def _model_table(match_id: str) -> list[str]:
    try:
        from . import thesis_model
        return thesis_model.table(thesis_model.dists(match_id))
    except Exception:
        return []


def comprobar_bajas(match_id: str, doc: dict) -> list[str]:
    """Bajas de la previa frente a la convocatoria oficial y las bajas registradas (futbol/convocatoria.py).
    Devuelve los errores; los avisos se imprimen."""
    from . import convocatoria
    m = db.load_matches()
    r = m[m.match_id == match_id]
    if r.empty:
        return []
    r = r.iloc[0]
    texto = doc.get("previa", "") + "\n" + "\n".join(t.get("texto", "") for t in doc.get("tesis", []))
    errores, avisos = convocatoria.comprobar_previa(r.home, r.away, r.date, texto)
    for a in avisos:
        print("[aviso] " + a)
    return errores


def save(match_id: str, doc: dict, sin_revision: str | None = None) -> str:
    errs = validate(doc)
    if errs:
        raise ValueError("; ".join(errs))
    errs = comprobar_bajas(match_id, doc)
    if errs:
        raise ValueError("No se sella: la previa da bajas que no están confirmadas.\n- " + "\n- ".join(errs))
    from . import revision
    ok, motivo = revision.vigente(match_id, doc)
    if not ok and not sin_revision:
        raise ValueError("No se sella sin revisión independiente. " + motivo)
    if ok:
        print(motivo)
        doc = {**doc, "revision": revision.huella(doc)}
    else:
        print(f"[aviso] Sellada SIN revisión: {sin_revision}")
        doc = {**doc, "sin_revision": sin_revision}
    try:   # probabilidad del modelo de cada tesis (para comparar después analista frente a modelo)
        from . import thesis_model
        Dm = thesis_model.dists(match_id)
        for t in doc.get("tesis", []):
            pm = thesis_model.prob(t, Dm)
            t["p_modelo"] = None if pm is None else round(pm, 4)
            if pm is not None and pm < TESIS_MIN:
                print(f"[aviso] tesis «{t['texto'][:60]}»: el modelo le da {pm:.0%}. Las tesis van entre el 75 y el 92 % "
                      "(acertar 4 de cada 5): busca un umbral más seguro.")
            if pm is not None and abs(float(t["confianza"]) - pm) > 0.15:
                print(f"[aviso] tesis «{t['texto'][:60]}»: confianza {float(t['confianza']):.0%} frente a {pm:.0%} del modelo. "
                      "Si no hay un motivo concreto, ajústala.")
    except Exception as ex:
        print(f"[aviso] sin probabilidades del modelo para las tesis: {ex}")
    DIR.mkdir(parents=True, exist_ok=True)
    doc = {**doc, "match_id": match_id, "created_at": pd.Timestamp.now(tz="UTC").isoformat()}
    body = json.dumps(doc, ensure_ascii=False, sort_keys=True)
    doc["sha256"] = hashlib.sha256(body.encode("utf-8")).hexdigest()
    path = DIR / f"{match_id}__{doc['created_at'][:19].replace(':', '')}.json"
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(path)


CRONICAS = config.DATA_DIR / "cronicas"


CIFRAS = {"tiros": ("hs", "as_"), "tiros a puerta": ("hst", "ast"), "córners": ("hc", "ac"), "faltas": ("hf", "af")}


def cifras_partido(r) -> dict:
    """Estadística del partido (local, visitante) que puede nombrar una crónica."""
    return {k: [None if pd.isna(r[c]) else int(r[c]) for c in cols] for k, cols in CIFRAS.items()}


def save_cronica(match_id: str, doc: dict, sin_revision: str | None = None) -> str:
    """Crónica posterior al partido: cómo pensábamos que sería y cómo fue (lectura global). Tono objetivo:
    hechos y números frente a lo esperado, sin autoelogios; separar lo que fue razonamiento de lo que fue azar.
    {"cronica": markdown, "veredicto": "acertada|parcial|errada", "acertamos": [...], "fallamos": [...]}"""
    errs = []
    if not isinstance(doc.get("cronica"), str) or len(doc["cronica"]) < 80:
        errs.append("falta 'cronica' (texto de al menos unas líneas)")
    if doc.get("veredicto") not in ("acertada", "parcial", "errada"):
        errs.append("'veredicto' debe ser acertada, parcial o errada")
    for k in ("acertamos", "fallamos"):
        if k in doc and not (isinstance(doc[k], list) and all(isinstance(x, str) for x in doc[k])):
            errs.append(f"'{k}' debe ser una lista de frases")
    m = db.load_matches()
    row = m[m.match_id == match_id]
    if row.empty or not bool(row.played.iloc[0]):
        errs.append("el partido aún no tiene resultado")
    if errs:
        raise ValueError("; ".join(errs))
    from . import revision
    ok, motivo = revision.vigente(match_id, doc, "cronica")
    if not ok and not sin_revision:
        raise ValueError("No se guarda sin revisión independiente. " + motivo)
    CRONICAS.mkdir(parents=True, exist_ok=True)
    marca = {"revision": revision.huella_cronica(doc)} if ok else {"sin_revision": sin_revision}
    print(motivo if ok else f"[aviso] Guardada SIN revisión: {sin_revision}")
    doc = {k: doc[k] for k in ("cronica", "veredicto", "acertamos", "fallamos") if k in doc}
    doc.update(marca)
    doc.update(match_id=match_id, created_at=pd.Timestamp.now(tz="UTC").isoformat())
    # Con qué cifras se escribió: ESPN las corrige uno o dos días después y `comprobar` avisa si ya no son las mismas.
    doc["cifras"] = cifras_partido(row.iloc[0])
    doc["sha256"] = hashlib.sha256(json.dumps(doc, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    path = CRONICAS / f"{match_id}.json"
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(path)


def load_cronica(match_id: str) -> dict | None:
    path = CRONICAS / f"{match_id}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def load_all() -> list[dict]:
    if not DIR.exists():
        return []
    out = []
    for p in sorted(DIR.glob("*.json")):
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            pass
    return out


def latest_pre_kickoff(matches: pd.DataFrame) -> dict:
    """Última previa de cada partido emitida antes de su inicio."""
    from .recap import kickoff_utc
    ko = dict(zip(matches.match_id, kickoff_utc(matches)))
    best = {}
    for d in load_all():
        k = ko.get(d["match_id"])
        if k is not pd.NaT and k is not None and pd.Timestamp(d["created_at"]) < k:
            if d["match_id"] not in best or d["created_at"] > best[d["match_id"]]["created_at"]:
                best[d["match_id"]] = d
    return best


_ESTILO_NOMBRE = {"possessionPct": "posesión", "totalPasses": "pases", "pass_acc": "precisión de pase", "totalCrosses": "centros",
                  "long_share": "juego directo (balón largo)", "totalTackles": "entradas", "totalClearance": "despejes",
                  "interceptions": "intercepciones", "foulsCommitted": "faltas", "wonCorners": "córners", "totalShots": "tiros",
                  "offsides": "fueras de juego"}


def autopsy(matches: pd.DataFrame) -> pd.DataFrame:
    """Comprueba las tesis de las previas cuyos partidos ya se jugaron."""
    ps = db.load_table("player_stats")
    tb = db.load_table("team_box")
    info = matches.set_index("match_id")
    rows = []
    for mid, d in latest_pre_kickoff(matches).items():
        if mid not in info.index or not info.loc[mid].played:
            continue
        r = next(matches[matches.match_id == mid].itertuples())
        tbm = tb[tb.match_id == mid] if tb is not None else None
        psm = ps[ps.match_id == mid] if ps is not None else None
        for i, t in enumerate(d.get("tesis", [])):
            est, val = check(t, r, tbm, psm)
            rows.append({"match_id": mid, "fecha": r.date, "partido": f"{r.home} - {r.away}", "n": i + 1,
                         "tesis": t["texto"], "stat": t["stat"], "op": t["op"], "valor": t["valor"],
                         "confianza": float(t["confianza"]), "p_modelo": t.get("p_modelo"), "real": val, "estado": est})
    return pd.DataFrame(rows)


def track_record(au: pd.DataFrame) -> dict:
    a = au[au.estado.isin(["acierto", "fallo"])]
    if a.empty:
        return {}
    y = (a.estado == "acierto").astype(float)
    out = {"tesis": int(len(a)), "aciertos": int(y.sum()), "acierto": float(y.mean()),
           "confianza_media": float(a.confianza.mean()), "brier": float(((a.confianza - y) ** 2).mean())}
    if "p_modelo" in a and a.p_modelo.notna().any():   # ¿mejora el analista al modelo en las mismas tesis?
        b = a[a.p_modelo.notna()]
        yb = (b.estado == "acierto").astype(float)
        out.update(con_modelo=int(len(b)), brier_analista=float(((b.confianza - yb) ** 2).mean()),
                   brier_modelo=float(((b.p_modelo.astype(float) - yb) ** 2).mean()))
    return out


# ----------------------------------------------------------------------------
# Cuaderno de lecciones
# ----------------------------------------------------------------------------
def add_lesson(text: str, partido: str = "") -> None:
    CUADERNO.parent.mkdir(parents=True, exist_ok=True)
    new = not CUADERNO.exists()
    with CUADERNO.open("a", encoding="utf-8") as f:
        if new:
            f.write("# Cuaderno del analista\n\nLecciones aprendidas en las autopsias. Se leen antes de cada previa.\n\n")
        f.write(f"- {pd.Timestamp.today():%Y-%m-%d}{' · ' + partido if partido else ''}: {text.strip()}\n")


def lessons(n: int = 25) -> list[str]:
    if not CUADERNO.exists():
        return []
    return [l[2:] for l in CUADERNO.read_text(encoding="utf-8").splitlines() if l.startswith("- ")][-n:]


# ----------------------------------------------------------------------------
# Dossier del partido
# ----------------------------------------------------------------------------
def _pct(x):
    return "–" if x is None or x != x else f"{100 * x:.0f}%"


def _sanciones(r) -> dict:
    """Sancionados y apercibidos de cada equipo para su próximo partido (solo partidos sin jugar)."""
    if bool(getattr(r, "played", False)):
        return {}
    try:
        from . import sanciones
        st = sanciones.status()
        return {t: st.get(t, {"sancionados": [], "apercibidos": []}) for t in (r.home, r.away)}
    except Exception:
        return {}


_REG: dict = {}


def _registro(pid, team: str, fecha) -> dict:
    """Lo que lleva de verdad el jugador en la Liga de esta temporada, para citarlo: `profile` acerca las cifras a la media del
    puesto (sirve para predecir, no para contarlo) y las previas del 28/12/2026 decían 0,74 goles de Zabiri, que lleva 0,94."""
    if "ps" not in _REG:
        m = db.load_matches()
        m = m[m.season == m.season.max()]
        p = db.load_table("player_stats")
        _REG["ps"] = p[p.match_id.isin(set(m.match_id))].assign(date=lambda d: d.match_id.map(dict(zip(m.match_id, m.date))))
    p = _REG["ps"]
    p = p[(p.player_id == pid) & (p.team == team) & (p.date < pd.Timestamp(fecha))]
    mins = float(p.minutes.fillna(0).sum())
    if mins < 180:
        return {}
    cols = ("totalShots", "totalGoals", "foulsSuffered", "foulsCommitted", "yellowCards")
    t = {c: int(p[c].fillna(0).sum()) for c in cols}
    return {"real": {**t, "minutes": int(mins)}, "real90": {c: round(v * 90 / mins, 3) for c, v in t.items()}}


def dossier(match_id: str, state: dict | None = None) -> tuple[dict, str]:
    """Expediente completo del partido. `state` permite reutilizar cálculos pesados entre partidos
    (claves: matches, feats, an, lineups). Devuelve (dict, texto legible)."""
    from . import analysis, espn, news
    from .features import build_features
    st = state or {}
    matches = st.get("matches") if st.get("matches") is not None else db.load_matches()
    feats = st.get("feats") if st.get("feats") is not None else build_features(matches)
    r = feats[feats.match_id == match_id].iloc[0]
    an = st.get("an")
    lineups = st.get("lineups", {})
    if an is None:
        ps, tb = db.load_table("player_stats"), db.load_table("team_box")
        _, an = analysis.build(ps, tb, matches, lineups)
    # once: confirmado (ESPN) o probable
    lu = lineups.get(match_id)
    if lu:
        xi = {"home": lu["home"], "away": lu["away"]}
        xi_src = "once confirmado (ESPN)"
    else:
        from .features import LAST as _L
        ex = _L.get("out_players", {})
        xi = {sd: [(i, an.pos.get(i)) for i in an.once_probable(t, ex.get(t))] for sd, t in (("home", r.home), ("away", r.away))}
        xi_src = "once probable (titulares más habituales; aún no hay alineación oficial)"
    cat = db.query("SELECT market, outcome, prob, run_id FROM catalog WHERE kind='live' AND match_id=?", (match_id,))
    cat = cat[cat.run_id == cat.run_id.max()] if not cat.empty else cat
    P = {(a, b): p for a, b, p in zip(cat.market, cat.outcome, cat.prob)}
    pr = db.query("SELECT market, outcome, value, run_id, model FROM predictions WHERE kind='live' AND match_id=?", (match_id,))
    pr = pr[pr.run_id == pr.run_id.max()] if not pr.empty else pr
    E = {(a, b, c): v for a, b, c, v in zip(pr.model, pr.market, pr.outcome, pr.value)}
    snaps = db.load_table("odds_snapshots")
    move = None
    if snaps is not None and not snaps.empty:
        s = snaps[snaps.match_id == match_id].sort_values("taken_at")
        if len(s) >= 2:
            f, l = s.iloc[0], s.iloc[-1]
            imp = lambda x: (1 / x.bet_h) / (1 / x.bet_h + 1 / x.bet_d + 1 / x.bet_a)
            move = {"desde": f.taken_at[:16], "hasta": l.taken_at[:16], "cuota_local": [f.bet_h, l.bet_h],
                    "cuota_empate": [f.bet_d, l.bet_d], "cuota_visitante": [f.bet_a, l.bet_a],
                    "cambio_prob_local_pp": round(100 * (imp(l) - imp(f)), 1)}
    played = matches[matches.played]

    def form(team, n=5):
        g = played[((played.home == team) | (played.away == team)) & (played.date < r.date)].sort_values("date").tail(n)
        out = []
        for x in g.itertuples():
            h = x.home == team
            gf, ga = (x.fthg, x.ftag) if h else (x.ftag, x.fthg)
            out.append(f"{x.date:%d/%m} {'vs' if h else 'en'} {x.away if h else x.home} {int(gf)}-{int(ga)} "
                       f"{'G' if gf > ga else 'E' if gf == ga else 'P'}")
        return out

    league_style = {}
    for s_ in analysis.STYLE:
        if s_ in getattr(an, "sin_dato", set()):
            league_style[s_] = None
            continue
        vals = [v.get(s_) for v in an.style_for.values() if v.get(s_) is not None]
        league_style[s_] = float(np.mean(vals)) if vals else None
    style = {t: {"propio": {k: round(v, 3) for k, v in an.style_for[t].items()},
                 "concede": {k: round(v, 3) for k, v in an.style_against[t].items()}} for t in (r.home, r.away)}
    key_players = {}
    for sd, t in (("home", r.home), ("away", r.away)):
        prof = [{**an.profile(i), **_registro(i, t, r.date)} for i, _ in xi[sd]]
        key_players[t] = {
            "amenaza": sorted(prof, key=lambda p: -(p["totalShots"] + 3 * p["totalGoals"]))[:3],
            "provocan_faltas": sorted(prof, key=lambda p: -p["foulsSuffered"])[:2],
            "candidatos_tarjeta": sorted(prof, key=lambda p: -p["yellowCards"])[:3],
        }
    h2h = played[((played.home == r.home) & (played.away == r.away)) | ((played.home == r.away) & (played.away == r.home))]
    h2h = [f"{x.date:%Y-%m-%d} {x.home} {int(x.fthg)}-{int(x.ftag)} {x.away}" for x in h2h.sort_values("date").tail(5).itertuples()]
    # la base solo tiene la Liga regular: se añaden los cruces de esta temporada en Copa o Europa y se avisa del resto
    try:
        from . import todas
        tp = todas.partidos(r.home)
        for x in tp[(tp.rival == r.away) & (tp.comp != "Liga")].itertuples():
            h2h.append(f"{x.date:%Y-%m-%d} {x.comp}: " + (f"{r.home} {x.gf}-{x.ga} {r.away}" if x.home else f"{r.away} {x.ga}-{x.gf} {r.home}"))
    except Exception:
        pass
    h2h.append("(solo Liga regular, más la Copa y Europa de esta temporada: faltan los playoff de ascenso y las copas de otros años; "
               "no escribas «no se enfrentan desde…» ni «último precedente» sin comprobarlo)")
    g = lambda c: (None if pd.isna(r.get(c)) else float(r.get(c)))
    nw = {t: [{"fecha": x.date[:10], "titular": x.title, "señales": x.signals} for x in news.week(t, pd.Timestamp.now()).itertuples()]
          for t in (r.home, r.away)}
    D = {
        "partido": {"id": match_id, "local": r.home, "visitante": r.away, "fecha": f"{r.date:%Y-%m-%d}",
                    "hora_uk": r.time if isinstance(r.time, str) else None, "jornada": g("matchday"),
                    "estadio": None, "arbitro": r.referee if isinstance(r.referee, str) else None,
                    "arbitro_tarjetas_partido": g("ref_cards"), "arbitro_faltas_partido": g("ref_fouls"),
                    "arbitro_victorias_local": g("ref_home_win"), "arbitro_partidos": g("ref_n"),
                    "derbi": bool(g("derby"))},
        "modelo": {"1X2": [P.get(("1X2", k)) for k in ("1", "X", "2")],
                   "mas_2_5": P.get(("TOT2.5", "más")), "ambos_marcan": P.get(("BTTS", "sí")),
                   "corners_esperados": [E.get(("ml", "EXP", "hc")), E.get(("ml", "EXP", "ac"))],
                   "tarjetas_esperadas": [E.get(("ml", "EXP", "hcards")), E.get(("ml", "EXP", "acards"))],
                   "faltas_esperadas_total": E.get(("ml", "EXP", "fouls")),
                   "tiros_esperados": [E.get(("ml", "EXP", "hs")), E.get(("ml", "EXP", "as"))],
                   "solo_modelo_1X2_sin_cuotas": [E.get(("blend", "1X2", k)) for k in ("H", "D", "A")]},
        "mercado": {"cuotas_1X2": [g("bet_h"), g("bet_d"), g("bet_a")], "cuota_mas_2_5": g("bet_o25"),
                    "linea_handicap_asiatico": g("ah_line"), "movimiento": move},
        "forma": {r.home: form(r.home), r.away: form(r.away)},
        "nivel": {"elo": [g("h_elo"), g("a_elo")], "tendencia_elo_5": [g("h_elo_trend5"), g("a_elo_trend5")],
                  "posicion": [g("h_position"), g("a_position")], "puntos_por_partido": [g("h_season_ppg"), g("a_season_ppg")],
                  "goles_favor_10": [g("h_gf10"), g("a_gf10")], "goles_contra_10": [g("h_ga10"), g("a_ga10")],
                  "tiros_puerta_10": [g("h_sotf10"), g("a_sotf10")], "xg_5": [g("h_xgf5"), g("a_xgf5")],
                  "xg_contra_5": [g("h_xga5"), g("a_xga5")], "eficacia_10": [g("h_conv10"), g("a_conv10")]},
        "motivacion": {t: {f"puntos_sobre_{config.ZONE_NAMES[0].replace(' ', '_')}": g(f"{p}_gap_top4"),
                           f"puntos_sobre_{config.ZONE_NAMES[1]}": g(f"{p}_gap_europe"),
                           "puntos_sobre_descenso": g(f"{p}_gap_releg"), "jornadas_restantes": g(f"{p}_games_left")}
                       for t, p in ((r.home, "h"), (r.away, "a"))},
        "calendario": {t: {"dias_descanso": g(f"{p}_rest_all"), "viene_de_europa": bool(g(f"{p}_prev_euro") or 0),
                           "juega_europa_despues": bool(g(f"{p}_next_euro") or 0), "partidos_14_dias": g(f"{p}_games14_all"),
                           "km_14_dias": g(f"{p}_km14")} for t, p in ((r.home, "h"), (r.away, "a"))},
        "viaje_visitante_km": g("a_travel_km"),
        "clima": {"temperatura": g("wx_temp"), "lluvia_mm": g("wx_rain"), "viento_kmh": g("wx_wind")},
        "estilo": style, "estilo_media_liga": {k: (round(v, 3) if v else v) for k, v in league_style.items()},
        "estilo_sin_dato": sorted(getattr(an, "sin_dato", set())),
        "once": {"fuente": xi_src,
                 r.home: [an.profile(i) for i, _ in xi["home"]], r.away: [an.profile(i) for i, _ in xi["away"]],
                 "formacion_habitual": {t: (analysis.usual_formation(an.formations[t])
                                            if an.formations[t] else None) for t in (r.home, r.away)}},
        "duelos_banda": an.duels(xi)[:4],
        "jugadores_clave": key_players,
        "prob_modelo": _model_table(match_id),
        "sanciones": _sanciones(r),
        "cara_a_cara": h2h,
        "noticias": nw,
        "lecciones_cuaderno": lessons(),
    }
    try:   # lectura por momentos del juego (motor futbol/lectura.py, método en docs/manual_analista.md)
        from . import lectura as _lec
        once_conf = None
        if lu:   # once confirmado (ESPN): la lectura descuenta el xG de los titulares habituales que no juegan
            once_conf = {t: {x["jugador"] for x in D["once"].get(t, []) if x.get("jugador")} for t in (r.home, r.away)}
        D["lectura"] = _lec.markdown(_lec.lectura(match_id, once=once_conf))
    except Exception as ex:
        D["lectura"] = f"(lectura no disponible: {ex})"
    try:
        from . import convocatoria
        D["convocatoria"] = convocatoria.resumen(r.home, r.away, r.date)
    except Exception as ex:
        D["convocatoria"] = {"error": str(ex)}
    return D, render(D)


def render(D: dict) -> str:
    p, m = D["partido"], D["modelo"]
    L, V = p["local"], p["visitante"]
    lines = [f"# {L} - {V} · {p['fecha']} · jornada {p['jornada']:.0f}" if p["jornada"] else f"# {L} - {V}",
             f"Árbitro: {p['arbitro'] or 'pendiente'}"
             + (f" ({p['arbitro_tarjetas_partido']:.1f} tarjetas y {p['arbitro_faltas_partido']:.1f} faltas por partido, "
                f"{_pct(p['arbitro_victorias_local'])} victorias locales, {p['arbitro_partidos']:.0f} partidos)"
                if p["arbitro_tarjetas_partido"] else "") + (" · DERBI" if p["derbi"] else ""), "",
             "## Modelo y mercado",
             f"- 1X2 final: {' / '.join(_pct(x) for x in m['1X2'])} · solo modelo (sin cuotas): "
             f"{' / '.join(_pct(x) for x in m['solo_modelo_1X2_sin_cuotas'])}",
             f"- +2,5: {_pct(m['mas_2_5'])} · ambos marcan: {_pct(m['ambos_marcan'])}",
             f"- Córners esperados {m['corners_esperados']} · tarjetas {m['tarjetas_esperadas']} · faltas totales "
             f"{m['faltas_esperadas_total']} · tiros {m['tiros_esperados']}",
             f"- Cuotas 1X2 {D['mercado']['cuotas_1X2']} · +2,5 {D['mercado']['cuota_mas_2_5']} · "
             f"movimiento: {D['mercado']['movimiento'] or 'sin datos aún'}", "",
             "## Cómo llegan"]
    for t in (L, V):
        lines.append(f"- {t}: {' | '.join(D['forma'][t])}")
    n = D["nivel"]
    lines += [f"- Elo {n['elo']} (tendencia {n['tendencia_elo_5']}) · posición {n['posicion']} · ppg {n['puntos_por_partido']}",
              f"- Goles a favor/contra (10): {n['goles_favor_10']} / {n['goles_contra_10']} · tiros a puerta {n['tiros_puerta_10']} "
              f"· xG 5 {n['xg_5']} / contra {n['xg_contra_5']} · eficacia {n['eficacia_10']}", "",
              f"## Qué se juegan\n- {json.dumps(D['motivacion'], ensure_ascii=False)}",
              f"## Calendario y viaje\n- {json.dumps(D['calendario'], ensure_ascii=False)} · viaje visitante {D['viaje_visitante_km']} km",
              f"## Clima\n- {D['clima']}", "", "## Estilo (media liga entre paréntesis)"]
    ls = D["estilo_media_liga"]
    falta = set(D.get("estilo_sin_dato") or [])

    def num(d, k, fmt):
        v = d.get(k)
        return "sin dato" if k in falta or v is None or v != v else fmt.format(v).replace(".", ",").replace("%", " %").replace("  %", " %")
    for t in (L, V):
        s = D["estilo"][t]["propio"]
        c = D["estilo"][t]["concede"]
        lp = ls.get("possessionPct")
        lines.append(f"- {t}: posesión {num(s, 'possessionPct', '{:.0f} %')}" + (f" ({lp:.0f} %)".replace(".", ",") if lp else "") +
                     f" · pases {num(s, 'totalPasses', '{:.0f}')} · precisión {num(s, 'pass_acc', '{:.0%}')} · centros {num(s, 'totalCrosses', '{:.1f}')} "
                     f"· juego directo {num(s, 'long_share', '{:.0%}')} · entradas {num(s, 'totalTackles', '{:.1f}')} · despejes {num(s, 'totalClearance', '{:.1f}')} "
                     f"· faltas {num(s, 'foulsCommitted', '{:.1f}')} · concede: tiros {num(c, 'totalShots', '{:.1f}')}, córners {num(c, 'wonCorners', '{:.1f}')}, "
                     f"centros {num(c, 'totalCrosses', '{:.1f}')}"
                     if s else f"- {t}: sin datos de estilo")
    if falta:
        lines.append(f"- _ESPN no da esta temporada: {', '.join(sorted(_ESTILO_NOMBRE.get(k, k) for k in falta))}. No escribas tesis sobre eso._")
    if D.get("lectura"):
        lines += ["", D["lectura"]]
    lines += ["", f"## Once ({D['once']['fuente']}) · formación habitual {D['once']['formacion_habitual']}"]
    for t in (L, V):
        lines.append(f"- {t}: " + ", ".join(f"{x['jugador']} ({x['pos']})" for x in D["once"][t]))
    if D.get("convocatoria") and "error" not in D["convocatoria"]:
        from . import convocatoria
        lines += convocatoria.markdown(D["convocatoria"], L, V)
    if D.get("sanciones"):
        lines += ["", "## Sanciones y apercibidos (calculado con las tarjetas de liga)"]
        for t, v in D["sanciones"].items():
            sa = ", ".join(f"{x['jugador']} ({x['motivo']}, titular {x['titularidades']:.0%} de los últimos 10)" for x in v["sancionados"]) or "ninguno"
            ap = ", ".join(f"{x['jugador']} ({x['amarillas']} am.)" for x in v["apercibidos"] if x["titularidades"] >= 0.3) or "ninguno relevante"
            lines.append(f"- {t} · sancionados: {sa} · apercibidos: {ap}")
    lines += ["", "## Duelos por banda (faltas recibidas/cometidas y amarillas por 90')"]
    for d in D["duelos_banda"]:
        a = ", ".join(f"{x['jugador']} {x['foulsSuffered']:.1f} rec" for x in d["atacantes"])
        f = ", ".join(f"{x['jugador']} {x['foulsCommitted']:.1f} com / {x['yellowCards']:.2f} am" for x in d["defensores"])
        lines.append(f"- Atacan {L if d['atacan'] == 'home' else V} por banda {d['banda_ataque']}: {a}  VS  {f} "
                     f"(riesgo tarjeta {d['riesgo_tarjeta']})")
    lines += ["", "## Jugadores clave",
              "*Todas las cifras son por 90 minutos jugados (no por partido) en la Liga de esta temporada: al escribirlas, «por 90 "
              "minutos». El modelo usa las suyas, acercadas a la media del puesto; esas no se escriben.*"]
    for t, k in D["jugadores_clave"].items():
        n = lambda x, s, d=1: f"{(x.get('real90') or x).get(s, x[s]):.{d}f}"
        lt = lambda x: (f"; {x['real']['totalGoals']} goles y {x['real']['totalShots']} tiros en {x['real']['minutes']} minutos" if x.get("real") else "")
        lines.append(f"- {t} · amenaza: " + ", ".join(f"{x['jugador']} ({n(x, 'totalShots')} tiros/90, {n(x, 'totalGoals', 2)} goles/90{lt(x)})" for x in k["amenaza"])
                     + " · provocan faltas: " + ", ".join(f"{x['jugador']} ({n(x, 'foulsSuffered')} faltas recibidas/90)" for x in k["provocan_faltas"])
                     + " · tarjetas: " + ", ".join(f"{x['jugador']} ({n(x, 'yellowCards', 2)} amarillas/90)" for x in k["candidatos_tarjeta"]))
    if D.get("prob_modelo"):
        lines += ["", "## Probabilidades del modelo (punto de partida de las tesis)",
                  "La confianza de cada tesis debe partir de estos números. Apártate solo con un motivo concreto que el modelo "
                  "no vea (baja confirmada, once, contexto) y escríbelo en la tesis; si no, usa el número del modelo."] + D["prob_modelo"]
    lines += ["", f"## Cara a cara\n- " + " | ".join(D["cara_a_cara"]), "", "## Noticias de la semana"]
    for t, items in D["noticias"].items():
        for x in items[:5]:
            lines.append(f"- {t} {x['fecha']} {x['señales']} {x['titular']}")
    lines += ["", "## Lecciones del cuaderno"] + [f"- {x}" for x in D["lecciones_cuaderno"]] if D["lecciones_cuaderno"] else []
    return "\n".join(lines)
