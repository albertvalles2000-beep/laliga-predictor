"""Aprender de fuera: lo que dicen otros antes del partido y por qué fallamos después.

Dos registros en data/fuera.json, comunes a Primera y Segunda:

- **opiniones**: el pronóstico de un medio o de otro modelo sobre un partido (signo, marcador o probabilidades si las
  publica) y sus argumentos, resumidos con palabras propias, nunca copiados. Se apunta la hora: solo cuentan para
  comparar las opiniones apuntadas ANTES del inicio, igual que nuestras predicciones.
- **causas**: por qué falló cada punto importante de un partido (el resultado cuando teníamos favorito, los puntos de
  la lectura que veíamos probables, las tesis de la previa), después de leer crónicas. Una categoría fija y una
  frase concreta; «previsible» dice si con lo que se sabía antes del partido se podía haber visto.

`aprender` lo junta con lo nuestro: con qué frecuencia acierta cada fuente frente a nosotros en los mismos partidos,
quién tenía razón cuando no estábamos de acuerdo y qué causas de fallo se repiten. Lo previsible que se repite pasa a
«para probar» (skill experimento-motor); el azar se apunta para no corregir por él."""
from __future__ import annotations

import json
import re
import sqlite3

import numpy as np
import pandas as pd

from . import config

FICHERO = config.ROOT / "data" / "fuera.json"
DBS = {"Primera": config.ROOT / "data" / "futbol.db", "Segunda": config.ROOT / "data" / "segunda" / "futbol.db"}

# categoría → (qué es, ¿previsible con la información de antes?)
CATEGORIAS = {
    "azar": ("Azar normal: penalti fallado, rebote, paradón, poste, ocasiones claras falladas", False),
    "hecho": ("Hecho que cambia el partido: expulsión, lesión durante el partido", False),
    "marcador": ("El marcador cambió el guion: quien se adelanta pronto cede el balón y quien va por detrás se vuelca", False),
    "arbitro": ("Decisión arbitral o del VAR", False),
    "rotaciones": ("Once distinto del habitual: rotaciones por Europa o Copa, descansos", True),
    "bajas": ("Bajas o regresos que no teníamos o que pesaron más de lo previsto", True),
    "planteamiento": ("El entrenador cambió el plan: sistema, presión, bloque, marcajes", True),
    "contexto": ("Motivación y entorno: nada en juego, derbi, entrenador nuevo o en duda, crisis, calendario", True),
    "lectura": ("Nuestra lectura de los datos falló: el estilo o el cruce no funcionó como esperábamos", True),
    "dato": ("Dato equivocado o que faltaba: once, estadística, horario", True),
    "condiciones": ("Campo, clima, viaje", True),
}
P_PUNTO = 0.60          # puntos de la lectura que hay que explicar si fallan: los que veíamos probables
P_FAVORITO = 0.45       # resultado que hay que explicar: teníamos favorito y no ganó


def _liga() -> str:
    return "Segunda" if config.SEGUNDA else "Primera"


def cargar() -> dict:
    try:
        S = json.loads(FICHERO.read_text(encoding="utf-8"))
    except Exception:
        S = {}
    S.setdefault("opiniones", [])
    S.setdefault("causas", [])
    return S


def _guardar(S: dict) -> None:
    FICHERO.write_text(json.dumps(S, ensure_ascii=False, indent=1), encoding="utf-8")


def _ahora() -> str:
    return pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds")


def buscar(q: str, jugado: bool | None = None):
    """Partido por «Local - Visitante», por id o por un equipo (el más cercano a hoy). None si no hay uno claro."""
    from . import db
    m = db.load_matches()
    if jugado is not None:
        m = m[m.played == jugado]
    ql = q.strip().lower()
    hit = m[m.match_id.str.lower() == ql]
    if hit.empty:
        partes = [p.strip() for p in re.split(r"\s+[-–]\s+|\s+vs\.?\s+", ql) if p.strip()]
        if len(partes) == 2:
            a, b = partes
            hit = m[m.home.str.lower().str.contains(a, regex=False) & m.away.str.lower().str.contains(b, regex=False)]
        else:
            hit = m[m.home.str.lower().str.contains(ql, regex=False) | m.away.str.lower().str.contains(ql, regex=False)]
    if hit.empty:
        return None
    hoy = pd.Timestamp.today().normalize()
    return hit.assign(_d=(hit.date - hoy).abs()).sort_values("_d").iloc[0]


def _kickoff(r) -> pd.Timestamp:
    from .recap import kickoff_utc
    return kickoff_utc(pd.DataFrame([r])).iloc[0] if hasattr(r, "date") else pd.NaT


# ---------------------------------------------------------------- opiniones
def opinion(partido: str, fuente: str, url: str = "", signo: str | None = None, marcador: str | None = None,
            probs: list[float] | None = None, argumentos: list[str] | None = None, tipo: str = "previa") -> dict:
    r = buscar(partido)
    if r is None:
        raise ValueError(f"No encuentro el partido «{partido}».")
    if signo and signo.upper() not in ("1", "X", "2"):
        raise ValueError("El signo es 1, X o 2.")
    if marcador and not re.fullmatch(r"\d+-\d+", marcador):
        raise ValueError("El marcador va como 2-1.")
    if probs:
        if len(probs) != 3 or abs(sum(probs) - 1) > 0.03:
            raise ValueError("Las probabilidades son tres (1, X, 2) y suman 1.")
    if marcador and not signo:
        a, b = map(int, marcador.split("-"))
        signo = "1" if a > b else ("2" if b > a else "X")
    if probs and not signo:
        signo = "1X2"[int(np.argmax(probs))]
    ko = _kickoff(r)
    ahora = _ahora()
    antes = bool(pd.notna(ko) and pd.Timestamp(ahora) < ko and not bool(r.played))
    S = cargar()
    S["opiniones"] = [o for o in S["opiniones"] if not (o["match_id"] == r.match_id and o["fuente"].lower() == fuente.lower()
                                                         and o.get("tipo") == tipo)]
    o = {"liga": _liga(), "match_id": r.match_id, "partido": f"{r.home} - {r.away}", "fecha": str(r.date.date()),
         "fuente": fuente, "url": url, "tipo": tipo, "signo": signo.upper() if signo else None, "marcador": marcador,
         "probs": [round(float(x), 4) for x in probs] if probs else None, "argumentos": argumentos or [],
         "registrado": ahora, "antes_del_inicio": antes}
    S["opiniones"].append(o)
    _guardar(S)
    return o


# ---------------------------------------------------------------- lo que hay que explicar
def _nuestro_1x2(liga: str, mids: list[str]) -> dict:
    """1X2 nuestro emitido antes del inicio (la última predicción en vivo previa al partido)."""
    if not mids or not DBS[liga].exists():
        return {}
    ph = ",".join("?" * len(mids))
    with sqlite3.connect(DBS[liga]) as con:
        c = pd.read_sql(f"SELECT match_id, kind, outcome, prob, created_at FROM catalog WHERE kind IN ('live', 'backtest') "
                        f"AND market='1X2' AND match_id IN ({ph})", con, params=mids)
        m = pd.read_sql(f"SELECT * FROM matches WHERE match_id IN ({ph})", con, params=mids)
    if c.empty:
        return {}
    from .recap import kickoff_utc
    m["date"] = pd.to_datetime(m.date)
    ko = dict(zip(m.match_id, kickoff_utc(m)))
    live = c[c.kind == "live"]
    live = live[pd.to_datetime(live.created_at, utc=True, format="mixed") < pd.to_datetime(live.match_id.map(ko), utc=True)]
    # sin predicción en vivo (partidos de antes de guardarlas), la del backtest con datos hasta el día anterior
    c = pd.concat([live, c[(c.kind == "backtest") & ~c.match_id.isin(live.match_id)]])
    c = c.sort_values("created_at").drop_duplicates(["match_id", "outcome"], keep="last")
    out = {}
    for mid, g in c.groupby("match_id"):
        d = dict(zip(g.outcome, g.prob))
        if all(k in d for k in "1X2"):
            p = np.array([d["1"], d["X"], d["2"]], float)
            out[mid] = list(p / p.sum())
    return out


def _resultado(r) -> str | None:
    if not bool(r.played) or r.fthg != r.fthg:
        return None
    return "1" if r.fthg > r.ftag else ("2" if r.ftag > r.fthg else "X")


def por_explicar(dias: int = 7) -> list[dict]:
    """Partidos jugados en los últimos días con los puntos importantes que fallaron y si ya tienen causa."""
    from . import db
    from .lectura import LECTURA_VERSION
    liga = _liga()
    m = db.load_matches()
    hoy = pd.Timestamp.today().normalize()
    J = m[m.played & (m.date >= hoy - pd.Timedelta(days=dias)) & (m.date <= hoy)].sort_values("date")
    if J.empty:
        return []
    mids = list(J.match_id)
    p1 = _nuestro_1x2(liga, mids)
    with sqlite3.connect(DBS[liga]) as con:
        ph = ",".join("?" * len(mids))
        cols = [x[1] for x in con.execute("PRAGMA table_info(lectura_eval)").fetchall()]
        mc = ", marcador" if "marcador" in cols else ""
        L = pd.read_sql(f"SELECT match_id, tipo, punto, real, ok, p{mc} FROM lectura_eval WHERE version = ? AND ok = 0 AND p >= ? "
                        f"AND match_id IN ({ph})", con, params=[LECTURA_VERSION, P_PUNTO, *mids])
    try:
        from . import analyst
        au = analyst.autopsy(m)
        au = au[au.match_id.isin(mids) & (au.estado == "fallo")]
    except Exception:
        au = pd.DataFrame()
    S = cargar()
    hechas = {(c["match_id"], c["clave"]) for c in S["causas"]}
    out = []
    for r in J.itertuples():
        puntos = []
        res = _resultado(r)
        p = p1.get(r.match_id)
        if p and res:
            k = int(np.argmax(p))
            if p[k] >= P_FAVORITO and "1X2"[k] != res:
                quien = (r.home, "el empate", r.away)[k]
                puntos.append({"clave": "resultado", "texto": f"Resultado: el favorito era {quien} y salió {res} ({int(r.fthg)}-{int(r.ftag)})",
                               "p": float(p[k])})
        for x in L[L.match_id == r.match_id].sort_values("p", ascending=False).itertuples():
            # 18/12/2026: causa «marcador» calculada (futbol/marcador.py); «marcador» es una pista, no la causa apuntada
            mk_ = getattr(x, "marcador", None)
            nota_ = {"marcador": " · calculado: lo explica el marcador", "no es el marcador": " · calculado: no es el marcador"}.get(mk_, "")
            puntos.append({"clave": f"lectura|{x.punto}", "texto": f"Lectura: {x.punto} (real {x.real}){nota_}", "p": float(x.p),
                           "marcador_calculado": mk_})
        if len(au):
            for x in au[au.match_id == r.match_id].itertuples():
                puntos.append({"clave": f"tesis|{x.n}", "texto": f"Tesis {x.n}: {x.tesis} (real {x.real})", "p": float(x.confianza)})
        for pt in puntos:
            pt["hecha"] = (r.match_id, pt["clave"]) in hechas
        out.append({"match_id": r.match_id, "partido": f"{r.home} - {r.away}", "marcador": f"{int(r.fthg)}-{int(r.ftag)}",
                    "fecha": str(r.date.date()), "puntos": puntos})
    return out


def causa(partido: str, punto: str, categoria: str, texto: str, fuentes: list[str] | None = None,
          previsible: str | None = None) -> dict:
    """Apunta por qué falló un punto. `punto` es la clave que da `por-explicar` (resultado, lectura|…, tesis|n) o un
    texto libre para otro fallo que merezca la pena."""
    categoria = categoria.lower().replace("á", "a")
    if categoria not in CATEGORIAS:
        raise ValueError("Categoría desconocida. Usa: " + ", ".join(CATEGORIAS))
    r = buscar(partido, jugado=True)
    if r is None:
        raise ValueError(f"No encuentro un partido jugado «{partido}».")
    if previsible is None:
        previsible = "si" if CATEGORIAS[categoria][1] else "no"
    previsible = previsible.lower().replace("í", "i").replace(" ", "-")
    if previsible not in ("si", "no", "en-parte"):
        raise ValueError("previsible: si, no o en-parte.")
    S = cargar()
    S["causas"] = [c for c in S["causas"] if not (c["match_id"] == r.match_id and c["clave"] == punto)]
    c = {"liga": _liga(), "match_id": r.match_id, "partido": f"{r.home} - {r.away}", "fecha": str(r.date.date()),
         "marcador": f"{int(r.fthg)}-{int(r.ftag)}", "clave": punto, "categoria": categoria, "causa": texto,
         "previsible": previsible, "fuentes": fuentes or [], "registrado": _ahora()}
    S["causas"].append(c)
    _guardar(S)
    return c


# ---------------------------------------------------------------- resumen para aprender
def _resultados() -> dict:
    out = {}
    for liga, path in DBS.items():
        if not path.exists():
            continue
        with sqlite3.connect(path) as con:
            m = pd.read_sql("SELECT match_id, fthg, ftag, played FROM matches WHERE played = 1", con)
        for r in m.itertuples():
            out[r.match_id] = "1" if r.fthg > r.ftag else ("2" if r.ftag > r.fthg else "X")
    return out


def comparar() -> dict:
    """Fuentes de fuera frente a nosotros, solo en partidos jugados con opinión apuntada antes del inicio."""
    S = cargar()
    O = pd.DataFrame([o for o in S["opiniones"] if o.get("antes_del_inicio") and o.get("signo")])
    if O.empty:
        return {"fuentes": [], "desacuerdos": []}
    res = _resultados()
    O["real"] = O.match_id.map(res)
    O = O[O.real.notna()]
    if O.empty:
        return {"fuentes": [], "desacuerdos": []}
    nuestro = {}
    for liga in DBS:
        g = O[O.liga == liga]
        nuestro.update(_nuestro_1x2(liga, list(g.match_id.unique())))
    O["nuestro"] = O.match_id.map(lambda k: "1X2"[int(np.argmax(nuestro[k]))] if k in nuestro else None)
    O["p_real_nuestra"] = [nuestro[k]["1X2".index(r)] if k in nuestro else np.nan for k, r in zip(O.match_id, O.real)]
    fuentes = []
    for f, g in O[O.nuestro.notna()].groupby("fuente"):
        n = len(g)
        ell = g.probs.dropna()
        ll = None
        if len(ell):
            gg = g[g.probs.notna()]
            ll = {"n": int(len(gg)), "ellos": float(np.mean([-np.log(max(p["1X2".index(r)], 1e-6)) for p, r in zip(gg.probs, gg.real)])),
                  "nosotros": float(np.mean(-np.log(np.clip(gg.p_real_nuestra.astype(float), 1e-6, 1))))}
        dis = g[g.signo != g.nuestro]
        fuentes.append({"fuente": f, "n": n, "aciertan": float((g.signo == g.real).mean()),
                        "nosotros": float((g.nuestro == g.real).mean()), "desacuerdos": int(len(dis)),
                        "razon_ellos": int((dis.signo == dis.real).sum()), "razon_nosotros": int((dis.nuestro == dis.real).sum()),
                        "logloss": ll})
    dis = O[O.nuestro.notna() & (O.signo != O.nuestro)].sort_values("fecha", ascending=False)
    ejemplos = [{"partido": r.partido, "fecha": r.fecha, "fuente": r.fuente, "ellos": r.signo, "nosotros": r.nuestro, "real": r.real,
                 "argumentos": r.argumentos[:2]} for r in dis.head(12).itertuples()]
    return {"fuentes": sorted(fuentes, key=lambda x: -x["n"]), "desacuerdos": ejemplos}


def _una_por_partido(C: pd.DataFrame) -> pd.DataFrame:
    """Una causa por (partido, categoría): si hay varias, la más larga (la que lleva más información)."""
    C = C.assign(_len=C.causa.fillna("").str.len())
    C = C.sort_values(["_len", "registrado"], ascending=[False, True], kind="stable")
    return C.drop_duplicates(["match_id", "categoria"]).drop(columns="_len")


def causas_resumen(dias: int = 28) -> dict:
    S = cargar()
    C = pd.DataFrame(S["causas"])
    if C.empty:
        return {"n": 0}
    C["fecha"] = pd.to_datetime(C.fecha)
    hoy = pd.Timestamp.today().normalize()
    rec = C[C.fecha >= hoy - pd.Timedelta(days=dias)]
    tabla = []
    for cat, (desc, prev) in CATEGORIAS.items():
        t, r_ = int((C.categoria == cat).sum()), int((rec.categoria == cat).sum())
        if t:
            tabla.append({"categoria": cat, "descripcion": desc, "total": t, "recientes": r_, "previsible": prev,
                          "partidos": int(C[C.categoria == cat].match_id.nunique())})
    U = _una_por_partido(C)
    return {"n": int(len(C)), "recientes": int(len(rec)), "previsibles": float((C.previsible != "no").mean()),
            "tabla": sorted(tabla, key=lambda x: -x["total"]),
            "lectura": [{"partido": r.partido, "fecha": str(r.fecha.date()), "causa": r.causa}
                        for r in U[U.categoria == "lectura"].sort_values("fecha", ascending=False, kind="stable").head(10).itertuples()],
            "ultimas": [{"partido": r.partido, "fecha": str(r.fecha.date()), "categoria": r.categoria, "causa": r.causa}
                        for r in U.sort_values(["fecha", "registrado"], ascending=False, kind="stable").head(12).itertuples()]}


def patrones(dias: int = 28) -> list[dict]:
    """Patrones para el diario: causas previsibles que se repiten y fuentes que nos ganan cuando discrepamos."""
    out = []
    S = cargar()
    C = pd.DataFrame(S["causas"])
    if len(C):
        C["fecha"] = pd.to_datetime(C.fecha)
        rec = C[(C.fecha >= pd.Timestamp.today().normalize() - pd.Timedelta(days=dias)) & (C.previsible != "no")]
        for (liga, cat), g in rec.groupby(["liga", "categoria"]):
            m = int(g.match_id.nunique())
            if m >= 4:
                cuenta = f"{m} partidos" if len(g) == m else f"{len(g)} fallos en {m} partidos"
                out.append({"clave": f"causa|{liga}|{cat}", "tipo": "causa", "n": m, "z": float(m),
                            "texto": f"{liga} · fallos por {cat} ({CATEGORIAS[cat][0].split(':')[0].lower()}): {cuenta} en "
                                     f"las últimas {dias // 7} semanas. Ejemplo: {g.iloc[-1].partido}, {g.iloc[-1].causa}",
                            "sentido": "previsible"})
    for f in comparar()["fuentes"]:
        d = f["desacuerdos"]
        if d >= 12:
            # ¿nos ganan cuando discrepamos? binomial contra 50 %
            z = (f["razon_ellos"] - f["razon_nosotros"]) / np.sqrt(max(f["razon_ellos"] + f["razon_nosotros"], 1))
            if z >= 2:
                out.append({"clave": f"prensa|{f['fuente']}", "tipo": "prensa", "n": d, "z": round(float(z), 1),
                            "texto": f"{f['fuente']} acierta más cuando no estamos de acuerdo: {f['razon_ellos']} frente a "
                                     f"{f['razon_nosotros']} en {d} desacuerdos. Estudiar qué ven que no vemos.",
                            "sentido": "nos ganan"})
    return out


# ---------------------------------------------------------------- prensa recogida (feeds de los diarios)
def _limpio(t: str) -> str:
    import html as _h
    t = re.sub(r"<[^>]+>", "", _h.unescape(t or ""))
    return re.sub(r"\s+", " ", t.replace("Leer", "")).strip()


def prensa(partido: str, dias_antes: int = 4, dias_despues: int = 3) -> tuple[object, list[dict]]:
    """Titulares y entradillas de los feeds de prensa (data/news.json) sobre un partido: antes (previas, bajas,
    pronósticos) y después (crónicas, declaraciones, polémicas). Para leer el artículo entero, su enlace."""
    from . import nombres
    r = buscar(partido)
    if r is None:
        raise ValueError(f"No encuentro el partido «{partido}».")
    try:
        N = json.loads((config.DATA_DIR / "news.json").read_text(encoding="utf-8"))
    except Exception:
        N = []
    d0 = (r.date - pd.Timedelta(days=dias_antes)).strftime("%Y-%m-%d")
    d1 = (r.date + pd.Timedelta(days=dias_despues)).strftime("%Y-%m-%d")

    def claves(eq):
        ks = {eq.lower(), nombres.corto(eq).lower()}
        return {k for k in ks if len(k) >= 4}
    kh, ka = claves(r.home), claves(r.away)
    out, vistos = [], set()
    for x in N:
        f = x.get("date", "")[:10]
        if not (d0 <= f <= d1):
            continue
        t = f"{x.get('title', '')} {x.get('summary', '')}".lower()
        h, a = any(k in t for k in kh), any(k in t for k in ka)
        if not (h or a) or x.get("title") in vistos:
            continue
        vistos.add(x.get("title"))
        out.append({"fecha": x.get("date", "")[:16], "fuente": x.get("source", ""), "titulo": _limpio(x.get("title")),
                    "entradilla": _limpio(x.get("summary"))[:400], "enlace": x.get("link", ""), "los_dos": h and a,
                    "momento": "antes" if f < r.date.strftime("%Y-%m-%d") else ("día" if f == r.date.strftime("%Y-%m-%d") else "después")})
    out.sort(key=lambda x: (not x["los_dos"], x["fecha"]))
    return r, out
