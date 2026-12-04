"""Entrenador actual de cada equipo de Primera y Segunda, desde Wikidata (CC0): la declaración «entrenador» (P286) del
club que no tiene fecha de fin; si hay varias, la que empezó más tarde. Se guarda en data/entrenadores.json.
data/entrenadores_correcciones.json (equipo → nombre) manda sobre lo descargado, para un cambio de banquillo que
Wikidata aún no recoja."""
from __future__ import annotations

import json
import sqlite3

import pandas as pd

from . import config
from .wikidata import _id, _norm, _q, _v

OUT = config.ROOT / "data" / "entrenadores.json"
FIX = config.ROOT / "data" / "entrenadores_correcciones.json"
# equipos cuyo nombre corto no basta para encontrar el club (etiqueta exacta del club en Wikidata)
ETIQUETA = {"Deportivo": "Real Club Deportivo de A Coruña", "Atlético de Madrid": "Atlético de Madrid", "Real Madrid": "Real Madrid Club de Fútbol",
            "Ceuta": "Club Atlético de Ceuta", "Granada": "Granada Club de Fútbol", "Sevilla": "Sevilla Fútbol Club",
            "Valencia": "Valencia Club de Fútbol"}
STOP = {"club", "futbol", "real", "deportivo", "sociedad", "union", "atletico", "sad", "balompie", "fc", "cf", "ud", "sd", "cd", "rcd"}


def _equipos() -> list[str]:
    from . import quiniela
    out = set()
    for path in quiniela.DBS.values():
        if path.exists():
            with sqlite3.connect(path) as con:
                m = pd.read_sql("SELECT home, away, season FROM matches", con)
            cur = m[m.season == m.season.max()]
            out |= set(cur.home) | set(cur.away)
    return sorted(out)


def _toks(s: str) -> set[str]:
    return set(_norm(s))


def actualizar(verbose: bool = True) -> dict:
    q = '''SELECT ?club ?clubLabel ?alt ?coach ?coachLabel ?start WHERE {
      VALUES ?pais { wd:Q29 wd:Q228 } ?club wdt:P17 ?pais ; wdt:P31/wdt:P279* wd:Q476028 ; p:P286 ?st . ?st ps:P286 ?coach .
      FILTER NOT EXISTS { ?st pq:P582 ?end }
      OPTIONAL { ?st pq:P580 ?start }
      OPTIONAL { ?club skos:altLabel ?alt . FILTER(LANG(?alt) = "es") }
      SERVICE wikibase:label { bd:serviceParam wikibase:language "es,en". } }'''
    r = _q(q)
    if r is None:
        if verbose:
            print("Wikidata no respondió; se mantiene lo guardado.")
        try:
            return json.loads(OUT.read_text(encoding="utf-8"))
        except Exception:
            return {}
    clubs = {}
    for b in r:
        c = clubs.setdefault(_id(_v(b, "club")), {"label": _v(b, "clubLabel"), "alts": set(), "coaches": {}})
        if _v(b, "alt"):
            c["alts"].add(_v(b, "alt"))
        c["coaches"][_v(b, "coachLabel")] = max(c["coaches"].get(_v(b, "coachLabel")) or "", (_v(b, "start") or "")[:10])
    out = {}
    for t in _equipos():
        filial = t.endswith(" B")
        base = t[:-2] if filial else t
        tt = _toks(base) - STOP or _toks(base)
        best, score = None, 0.0
        fijo = next((q_ for q_, c in clubs.items() if ETIQUETA.get(t) and c["label"] == ETIQUETA[t]), None)
        for qid, c in ({fijo: clubs[fijo]} if fijo else clubs).items():
            names = [c["label"]] + list(c["alts"])
            is_b = '"' in c["label"] or any(x in c["label"] for x in ("Mestalla", "Promesas", "Atlètic", "Castilla"))
            if is_b != filial:
                continue
            for n in names:
                nt = _toks(n) - STOP or _toks(n)
                if not nt:
                    continue
                ft, fn = _toks(base), _toks(n)
                s = len(tt & nt) / len(tt | nt) + (0.5 if tt <= nt else 0) + 0.3 * len(ft & fn) / len(ft | fn) + (5 if fijo else 0)
                if s > score:
                    best, score = qid, s
        if best and score >= 0.6:
            co = sorted(clubs[best]["coaches"].items(), key=lambda kv: kv[1] or "", reverse=True)
            name, start = co[0]
            # varias declaraciones abiertas: solo se fía si la más reciente tiene fecha y es posterior a las demás
            if len(co) > 1 and (not start or start == (co[1][1] or "")):
                continue
            if len(co) > 1 and any(not d for _, d in co[1:]) and start < "2025-07-01":
                continue
            out[t] = {"entrenador": name, "desde": start or None, "qid": best, "club": clubs[best]["label"]}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    if verbose:
        print(f"Entrenadores: {len(out)} de {len(_equipos())} equipos")
    return out


_MEM: dict | None = None


def cargar() -> dict:
    """Lo guardado (se renueva solo si tiene más de 3 días) con las correcciones a mano encima."""
    global _MEM
    if _MEM is not None:
        return _MEM
    import time
    if not OUT.exists() or time.time() - OUT.stat().st_mtime > 3 * 86400:
        try:
            actualizar(verbose=False)
        except Exception:
            pass
    try:
        d = json.loads(OUT.read_text(encoding="utf-8"))
    except Exception:
        d = {}
    try:
        for t, n in json.loads(FIX.read_text(encoding="utf-8")).items():
            d[t] = {**d.get(t, {}), "entrenador": n, "desde": None, "corregido": True} if isinstance(n, str) else {**d.get(t, {}), **n}
    except Exception:
        pass
    _MEM = d
    return d


def de(team: str) -> dict | None:
    return cargar().get(team)
