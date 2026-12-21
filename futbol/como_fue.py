"""El resumen corto de «Cómo fue»: dos o tres frases sobre un partido jugado.

La ficha de un partido jugado enseñaba en «Cómo fue» el primer párrafo de la crónica. Ahora, si hay un resumen propio,
enseña ese: quién marcó y cuándo, el momento que decidió el partido y cómo quedan en la tabla. Se escribe a la vez que
la crónica (que está sellada y no se toca), se guarda aparte y lo revisa un agente nuevo contra el paquete
(`python -m futbol [--liga 2] como-fue paquete`), igual que «La jornada en cinco líneas» (jornada_resumen.py).

    data/[segunda/]como_fue.json                   {"<match_id>": {"texto", "revision" (sha256 del texto), "created_at"}}
    data/[segunda/]como_fue_revisiones/<id>.json   el veredicto del revisor ligado a la huella del texto

El panel solo llama a `texto(match_id)`: el texto guardado o None (entonces se enseña el primer párrafo de la crónica).
"""
from __future__ import annotations

import hashlib
import json
import re

import pandas as pd

from . import config, db, jornada_resumen as jr

MIN_CARACTERES, MAX_CARACTERES, MIN_FRASES, MAX_FRASES, MAX_PALABRAS = 120, 330, 2, 3, 30
# el resumen cuenta el partido: nada de nosotros ni de apuestas (sin distinguir mayúsculas)
VETADAS = ("apuesta", "apost", "combinada", "cuota", "recomendada", "simulaci", "pronóstic", "previa", "lectura",
           "esperábamos", "nuestra", "nosotros", "%")

_CACHE: dict = {}


def _ruta():
    return config.DATA_DIR / "como_fue.json"


def _dir_rev():
    return config.DATA_DIR / "como_fue_revisiones"


def _leer() -> dict:
    try:
        d = json.loads(_ruta().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def texto(match_id: str) -> str | None:
    """El resumen corto guardado de ese partido o None. Carga el JSON una sola vez por proceso y liga."""
    k = str(_ruta())
    if k not in _CACHE:
        _CACHE[k] = _leer()
    e = _CACHE[k].get(match_id)
    t = e.get("texto") if isinstance(e, dict) else None
    return t if isinstance(t, str) and t.strip() else None


def huella(t: str) -> str:
    return hashlib.sha256((t or "").strip().encode("utf-8")).hexdigest()


# ------------------------------------------------------------------------------------------------ validación

def _frases(t: str) -> list[str]:
    return [x for x in re.split(r"(?<=[.!?])\s+", t.strip()) if x]


def _primer_parrafo(match_id: str) -> str:
    """El primer párrafo de la crónica guardada, tal cual y sin la etiqueta en negrita del apartado."""
    from . import analyst
    c = (analyst.load_cronica(match_id) or {}).get("cronica", "")
    return next((p.strip() for p in re.split(r"\n\s*\n", c) if p.strip()), "")


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\*+", "", t or "")).strip().lower()


def validar(t, match_id: str | None = None) -> list[str]:
    if not isinstance(t, str) or not t.strip():
        return ["falta el texto"]
    t = t.strip()
    errs = []
    if not MIN_CARACTERES <= len(t) <= MAX_CARACTERES:
        errs.append(f"entre {MIN_CARACTERES} y {MAX_CARACTERES} caracteres en total (tiene {len(t)})")
    fr = _frases(t)
    if not MIN_FRASES <= len(fr) <= MAX_FRASES:
        errs.append(f"deben ser de {MIN_FRASES} a {MAX_FRASES} frases (hay {len(fr)})")
    if not t.endswith((".", "?", "!")):
        errs.append("debe acabar en una frase completa, con su punto")
    for i, f in enumerate(fr, 1):
        n = len(f.split())
        if n > MAX_PALABRAS:
            errs.append(f"frase {i}: {MAX_PALABRAS} palabras como mucho (tiene {n})")
    bad = [w for w in VETADAS if w in t.lower()]
    if bad:
        errs.append("el resumen cuenta el partido, no habla de nosotros ni de apuestas (" + ", ".join(bad) + ")")
    # del uno al nueve en letra, salvo marcadores y minutos («3-1», «en el 90+2'», «el minuto 5»)
    for k in re.finditer(r"(?<![\d,.+/:\-–'º])([1-9])(?![\d,.'’/:\-–+º])", re.sub(r"(?i)\bminuto\s+\d+", "", t)):
        errs.append(f"el {k.group(1)} va en letra (los números del uno al nueve, salvo marcadores y minutos)")
        break
    if match_id and _norm(t) in (_norm(_primer_parrafo(match_id)), _norm(re.sub(r"^\*\*[^*]+\*\*:?\s*", "", _primer_parrafo(match_id)))):
        errs.append("es igual que el primer párrafo de la crónica: tiene que ser un resumen propio")
    return errs


# ------------------------------------------------------------------------------------------------ partidos

def _temporada(m: pd.DataFrame) -> str:
    return str(m[m.played].season.max())


def buscar(q: str, m: pd.DataFrame | None = None):
    """Un partido jugado de la temporada en curso por match_id o por «Local - Visitante» (sin mayúsculas)."""
    m = db.load_matches() if m is None else m
    cur = m[(m.season == _temporada(m)) & m.played]
    q = q.strip()
    r = cur[cur.match_id.str.lower() == q.lower()]
    if r.empty and " - " in q:
        a, b = (x.strip().lower() for x in q.split(" - ", 1))
        r = cur[(cur.home.str.lower() == a) & (cur.away.str.lower() == b)]
        if r.empty:
            r = cur[cur.home.str.lower().str.contains(a, regex=False) & cur.away.str.lower().str.contains(b, regex=False)]
    return None if r.empty else r.sort_values("date").iloc[-1]


def falta(m: pd.DataFrame | None = None) -> pd.DataFrame:
    """Partidos de la temporada en curso con crónica guardada y sin resumen corto."""
    from . import analyst
    m = db.load_matches() if m is None else m
    cur = m[(m.season == _temporada(m)) & m.played].sort_values(["date", "match_id"])
    sel = [r.Index for r in cur.itertuples() if analyst.load_cronica(r.match_id) and not texto(r.match_id)]
    return cur.loc[sel]


def paquete(match_ids: list[str]) -> str:
    """Normas y, por partido, todo lo que el redactor y el revisor pueden usar."""
    from . import analyst
    m = db.load_matches()
    out = [f"# {config.LEAGUE_SHORT} · paquete para el resumen de «Cómo fue»", "",
           "Normas: dos o tres frases, de 120 a 330 caracteres en total y de 30 palabras como mucho cada una. Cuenta el partido: "
           "quién marcó y cuándo, el momento que lo decidió y cómo quedan en la tabla o qué racha siguen. En pasado. Los clubes, "
           "como se dicen («el Barça», «el Atlético»). Del uno al nueve, en letra, salvo marcadores y minutos («en el 90+2'»). "
           "No se habla de nosotros ni de apuestas: el programa rechaza el texto si contiene apuesta, apost, combinada, cuota, "
           "recomendada, simulaci, pronóstic, previa, lectura, esperábamos, nuestra, nosotros o «%», o si es igual que el primer "
           "párrafo de la crónica. Solo hechos de este paquete; el revisor comprueba cada afirmación contra él.", ""]
    num = lambda x: "" if pd.isna(x) else str(int(x))
    for mid in match_ids:
        r = m[m.match_id == mid].iloc[0]
        cur = m[(m.season == r.season) & m.played]
        antes_df = cur[(cur.date < r.date) & (cur.match_id != r.match_id)]
        despues_df = pd.concat([antes_df, cur[cur.match_id == r.match_id]]).sort_values("date")
        antes, despues = jr._tabla(antes_df), jr._tabla(despues_df)
        out.append(f"## {r.home} {int(r.fthg)}-{int(r.ftag)} {r.away} ({pd.Timestamp(r.date):%d/%m/%Y}, jornada {num(pd.to_numeric(r.matchday, errors='coerce'))}) · {r.match_id}")
        if not pd.isna(r.hthg):
            out.append(f"Al descanso: {int(r.hthg)}-{int(r.htag)}.")
        try:
            pg = db.query("select minuto, side, propia from pbp_goals where match_id = ?", (mid,))
        except Exception:
            pg = pd.DataFrame(columns=["minuto", "side", "propia"])
        try:
            ps = db.query("select team, player, totalGoals, redCards from player_stats where match_id = ?", (mid,))
        except Exception:
            ps = pd.DataFrame(columns=["team", "player", "totalGoals", "redCards"])
        g = pg.sort_values("minuto")
        if len(g):
            mins = lambda side: ", ".join(f"{int(x.minuto) + 1 if x.minuto < 90 else 90}'" + (" (propia puerta)" if x.propia else "")
                                          for x in g[g.side == side].itertuples())
            out.append(f"Minutos de los goles: {r.home}: {mins('home') or 'ninguno'}; {r.away}: {mins('away') or 'ninguno'}.")
        gol = ps[ps.totalGoals > 0]
        if len(gol):
            out.append("Goleadores: " + "; ".join(f"{x.player} ({x.team}{', ' + str(int(x.totalGoals)) if x.totalGoals > 1 else ''})" for x in gol.itertuples()) + ".")
        roj = ps[ps.redCards > 0]
        out.append("Expulsados: " + ("; ".join(f"{x.player} ({x.team})" for x in roj.itertuples()) if len(roj) else "ninguno") + ".")
        if not pd.isna(r.hs):
            out.append(f"Tiros (a puerta): {r.home} {num(r.hs)} ({num(r.hst)}); {r.away} {num(r.as_)} ({num(r.ast)}). Córners: {num(r.hc)}-{num(r.ac)}.")
        out.append("Clasificación (con los partidos jugados antes de ese día; el «después» suma este partido):")
        for t in (r.home, r.away):
            a, d = antes.get(t), despues.get(t)
            out.append(f"- {t}: antes {f'{a[0]}.º con {a[1]} puntos en {a[2]} partidos' if a else 'sin partidos'}; "
                       f"después {f'{d[0]}.º con {d[1]} puntos en {d[2]} partidos' if d else '-'}.")
        rs = [f"{t}, {x}" for t in (r.home, r.away) for x in [jr._racha(despues_df, t)] if x]
        out.append("Rachas tras el partido: " + ("; ".join(rs) if rs else "ninguna destacable") + ".")
        c = (analyst.load_cronica(mid) or {}).get("cronica", "")
        out += ["", "Crónica completa (para contrastar; el resumen no la copia):", c.strip() or "(sin crónica guardada)", ""]
    return "\n".join(out)


# ------------------------------------------------------------------------------------------------ revisión y guardado

def guardar_revision(match_id: str, veredicto: dict, t: str) -> str:
    from . import revision
    errs = revision.validar(veredicto)
    if errs:
        raise ValueError("; ".join(errs))
    v = {"match_id": match_id, "huella": huella(t), "hecha": pd.Timestamp.now(tz="UTC").isoformat(),
         "afirmaciones": veredicto["afirmaciones"]}
    d = _dir_rev()
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{match_id}.json"
    path.write_text(json.dumps(v, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(path)


def vigente(match_id: str, t: str) -> tuple[bool, str]:
    """¿Hay una revisión de este texto exacto sin afirmaciones falsas ni sin fuente?"""
    from . import revision
    try:
        v = json.loads((_dir_rev() / f"{match_id}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        v = {}
    if v.get("huella") != huella(t):
        return False, "no hay revisión de este texto (pasa el paquete y el resumen a un agente nuevo y guarda su veredicto con `como-fue revision`)"
    b = revision.bloqueantes(v)
    if b:
        return False, "la revisión encontró afirmaciones que no se sostienen: " + "; ".join(
            f"[{a['estado']}] {a['texto']}" + (f" → {a['correccion']}" if a.get("correccion") else "") for a in b)
    return True, f"revisado: {len(v['afirmaciones'])} afirmaciones comprobadas, ninguna falsa ni sin fuente"


def guardar(resumenes: dict) -> tuple[list[str], list[tuple[str, str]]]:
    """Guarda los resúmenes válidos y con revisión limpia del texto exacto. Devuelve (guardados, [(id, motivo)])."""
    m = db.load_matches()
    datos = _leer()
    ok, no = [], []
    for mid, t in resumenes.items():
        if m[(m.match_id == mid) & m.played].empty:
            no.append((mid, "no es un partido jugado"))
            continue
        errs = validar(t, mid)
        if not errs:
            bien, motivo = vigente(mid, t)
            if not bien:
                errs.append(motivo)
        if errs:
            no.append((mid, "; ".join(errs)))
            continue
        datos[mid] = {"texto": t.strip(), "revision": huella(t), "created_at": pd.Timestamp.now(tz="UTC").isoformat()}
        ok.append(mid)
    if ok:
        _ruta().parent.mkdir(parents=True, exist_ok=True)
        _ruta().write_text(json.dumps(datos, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
        _CACHE.pop(str(_ruta()), None)
    return ok, no
