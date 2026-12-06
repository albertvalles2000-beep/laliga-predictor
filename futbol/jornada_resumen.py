"""«La jornada en cinco líneas»: resumen corto de una jornada ya cerrada, hecho con las crónicas de sus partidos.

Dice qué leímos bien y qué no en el conjunto de la jornada. No habla de apuestas ni de cuotas (eso va en la ficha
y en Interno). Se escribe cuando la jornada está cerrada (todos sus partidos jugados y con crónica, salvo los
aplazados), lo revisa un agente nuevo contra el paquete y solo entonces se guarda. Se enseña en la Portada y en la
pestaña Jornada.
"""
from __future__ import annotations

import hashlib
import json
import re

import pandas as pd

from . import config, db

DIR = config.DATA_DIR / "jornadas"
VETADAS = ("apuesta", "apost", "combinada", "cuota", "recomendada")
MIN_LINEAS, MAX_LINEAS, MAX_LARGO = 3, 5, 240


def _temporada(m: pd.DataFrame) -> str:
    return str(m[m.played].season.max())


def partidos(md: int, m: pd.DataFrame | None = None) -> pd.DataFrame:
    m = db.load_matches() if m is None else m
    cur = m[m.season == _temporada(m)]
    return cur[pd.to_numeric(cur.matchday, errors="coerce") == md].sort_values("date")


def estado(md: int, m: pd.DataFrame | None = None) -> dict:
    """Cómo está la jornada: jugados, con crónica, por jugar y aplazados (los que se juegan más de dos días
    después del último jugado). Cerrada = se ha jugado más de la mitad, no queda ninguno por jugar que no sea
    aplazado y todos los jugados tienen crónica."""
    from . import analyst
    p = partidos(md, m)
    jug = p[p.played]
    sin = [f"{r.home} - {r.away}" for r in jug.itertuples() if not analyst.load_cronica(r.match_id)]
    pend = p[~p.played]
    ultimo = jug.date.max() if len(jug) else None
    aplaz = pend[pend.date > ultimo + pd.Timedelta(days=2)] if ultimo is not None else pend.iloc[0:0]
    por_jugar = pend.drop(aplaz.index)
    return {"jornada": md, "partidos": len(p), "jugados": len(jug), "sin_cronica": sin,
            "por_jugar": [f"{r.home} - {r.away}" for r in por_jugar.itertuples()],
            "aplazados": [f"{r.home} - {r.away}" for r in aplaz.itertuples()],
            "cerrada": bool(len(jug) and 2 * len(jug) > len(p) and not sin and por_jugar.empty)}   # un adelantado suelto no cierra nada


def ultima_cerrada(m: pd.DataFrame | None = None) -> int | None:
    m = db.load_matches() if m is None else m
    cur = m[(m.season == _temporada(m)) & m.played]
    mds = sorted({int(x) for x in pd.to_numeric(cur.matchday, errors="coerce").dropna()}, reverse=True)
    for md in mds[:4]:
        if estado(md, m)["cerrada"]:
            return md
    return None


def _ruta(md: int, m: pd.DataFrame | None = None):
    m = db.load_matches() if m is None else m
    return DIR / f"{_temporada(m)}-J{md:02d}.json"


def cargar(md: int | None = None, m: pd.DataFrame | None = None) -> dict | None:
    """El resumen de esa jornada o, sin jornada, el más reciente de la temporada."""
    m = db.load_matches() if m is None else m
    if md is None:
        fs = sorted(DIR.glob(f"{_temporada(m)}-J*.json"))
        path = fs[-1] if fs else None
    else:
        path = _ruta(md, m)
    if not path or not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None


def falta(m: pd.DataFrame | None = None) -> int | None:
    """La última jornada cerrada, si aún no tiene resumen."""
    m = db.load_matches() if m is None else m
    md = ultima_cerrada(m)
    return md if md is not None and not cargar(md, m) else None


def _seccion(txt: str, nombre: str) -> str:
    k = re.search(rf"\*\*{nombre}:\*\*\s*(.+?)(?=\n\s*\*\*[A-ZÁÉÍÓÚ][^*]+:\*\*|\Z)", txt or "", re.S)
    return k.group(1).strip() if k else ""


def paquete(md: int) -> str:
    """Todo lo que el redactor y el revisor pueden usar: resultado, veredicto y comparación de cada crónica."""
    from . import analyst
    m = db.load_matches()
    st = estado(md, m)
    out = [f"# {config.LEAGUE_SHORT} · jornada {md} · paquete para «La jornada en cinco líneas»", "",
           f"Partidos jugados: {st['jugados']} de {st['partidos']}."
           + (f" Aplazados (no cuentan): {', '.join(st['aplazados'])}." if st["aplazados"] else "")
           + (f" POR JUGAR: {', '.join(st['por_jugar'])}." if st["por_jugar"] else "")
           + (f" SIN CRÓNICA: {', '.join(st['sin_cronica'])}." if st["sin_cronica"] else ""), "",
           "Normas: de tres a cinco líneas, una frase cada una, de 240 caracteres como mucho. Solo hechos que estén en este "
           "paquete. Qué leímos bien y qué no en el conjunto de la jornada: patrones que se repiten en varios partidos antes "
           "que un partido suelto. Tono objetivo, sin autoelogio. Nada de apuestas, combinadas ni cuotas. Porcentajes solo "
           "si están aquí.", ""]
    n = {"acertada": 0, "parcial": 0, "errada": 0}
    for r in partidos(md, m).itertuples():
        if not r.played:
            continue
        c = analyst.load_cronica(r.match_id) or {}
        v = c.get("veredicto", "sin crónica")
        if v in n:
            n[v] += 1
        out += [f"## {r.home} {int(r.fthg)}-{int(r.ftag)} {r.away} ({pd.Timestamp(r.date):%d/%m})", f"Veredicto de la lectura: {v}."]
        if c.get("acertamos"):
            out.append("Acertamos: " + " | ".join(c["acertamos"]))
        if c.get("fallamos"):
            out.append("Fallamos: " + " | ".join(c["fallamos"]))
        for s in ("Previsión", "Comparación"):
            t = _seccion(c.get("cronica", ""), s)
            if t:
                out.append(f"{s}: {t}")
        out.append("")
    out.insert(4, f"Veredictos de las lecturas: {n['acertada']} acertadas, {n['parcial']} parciales y {n['errada']} erradas.")
    return "\n".join(out)


def huella(doc: dict) -> str:
    return hashlib.sha256(json.dumps({"lineas": doc.get("lineas")}, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def validar(doc: dict) -> list[str]:
    ls = doc.get("lineas")
    if not (isinstance(ls, list) and all(isinstance(x, str) for x in ls)):
        return ["falta 'lineas' (lista de frases)"]
    errs = []
    if not MIN_LINEAS <= len(ls) <= MAX_LINEAS:
        errs.append(f"deben ser de {MIN_LINEAS} a {MAX_LINEAS} líneas (hay {len(ls)})")
    for i, x in enumerate(ls, 1):
        if not 30 <= len(x.strip()) <= MAX_LARGO:
            errs.append(f"línea {i}: entre 30 y {MAX_LARGO} caracteres (tiene {len(x.strip())})")
        if not x.strip().endswith((".", "?", "!")):
            errs.append(f"línea {i}: debe ser una frase completa, con su punto")
        bad = [w for w in VETADAS if w in x.lower()]
        if bad:
            errs.append(f"línea {i}: el resumen no habla de apuestas ni de cuotas ({', '.join(bad)})")
    return errs


def guardar_revision(md: int, veredicto: dict, doc: dict) -> str:
    from . import revision
    errs = revision.validar(veredicto)
    if errs:
        raise ValueError("; ".join(errs))
    m = db.load_matches()
    v = {**veredicto, "jornada": md, "huella": huella(doc), "hecha": pd.Timestamp.now(tz="UTC").isoformat()}
    d = DIR / "revisiones"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{_temporada(m)}-J{md:02d}__{v['hecha'][:19].replace(':', '')}.json"
    path.write_text(json.dumps(v, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(path)


def vigente(md: int, doc: dict) -> tuple[bool, str]:
    """¿Hay una revisión de este texto exacto sin afirmaciones falsas ni sin fuente?"""
    from . import revision
    m = db.load_matches()
    h, revs = huella(doc), []
    for f in sorted((DIR / "revisiones").glob(f"{_temporada(m)}-J{md:02d}__*.json")):
        try:
            v = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if v.get("huella") == h:
            revs.append(v)
    if not revs:
        return False, ("No hay revisión de este texto. Pasa el paquete (`jornada-resumen paquete`) y el resumen a un agente nuevo, "
                       "guarda su veredicto con `jornada-resumen revision` y vuelve a guardar. Cualquier cambio pide revisarlo otra vez.")
    b = revision.bloqueantes(revs[-1])
    if b:
        return False, "La revisión encontró afirmaciones que no se sostienen:\n- " + "\n- ".join(
            f"[{a['estado']}] {a['texto']}" + (f" → {a['correccion']}" if a.get("correccion") else "") for a in b)
    return True, f"Revisado: {len(revs[-1]['afirmaciones'])} afirmaciones comprobadas, ninguna falsa ni sin fuente."


def guardar(md: int, doc: dict) -> str:
    m = db.load_matches()
    errs = validar(doc)
    st = estado(md, m)
    if not st["cerrada"]:
        errs.append("la jornada no está cerrada"
                    + (f": por jugar {', '.join(st['por_jugar'])}" if st["por_jugar"] else "")
                    + (f"; sin crónica {', '.join(st['sin_cronica'])}" if st["sin_cronica"] else ""))
    if errs:
        raise ValueError("; ".join(errs))
    ok, motivo = vigente(md, doc)
    if not ok:
        raise ValueError("No se guarda sin revisión independiente. " + motivo)
    out = {"liga": config.LEAGUE_SHORT, "temporada": _temporada(m), "jornada": md, "lineas": [x.strip() for x in doc["lineas"]],
           "revision": huella(doc), "created_at": pd.Timestamp.now(tz="UTC").isoformat()}
    DIR.mkdir(parents=True, exist_ok=True)
    path = _ruta(md, m)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(path)
