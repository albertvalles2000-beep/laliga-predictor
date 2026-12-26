"""Correcciones a mano de las fichas de jugador: mandan sobre lo que llega de ESPN y Wikidata.

Viven en data/jugadores_correcciones.json, por id de ESPN del jugador (el de la ficha, #j/<id>). Campos:
  nac, fn (AAAA-MM-DD), lugar, pais_nac, cm, wiki, pos     → sustituyen el dato
  clubes: [{"e", "d", "h", "pj", "gol"}]                    → sustituye la trayectoria entera
  añadir_clubes: [...]                                      → añade etapas
  quitar_clubes: ["Huachipato", ...]                        → quita etapas (basta parte del nombre)
  selecciones: [{"e", "d", "h", "pj", "gol"}]               → sustituye las selecciones
  quitar_selecciones: ["Euskadi", ...]
  quitar_temporadas: ["2015-16 Granada", ...]               → quita filas de «Temporada a temporada» (otro jugador con
                                                              el mismo id de ESPN); basta la temporada o temporada y club
  nombre, nombre_bueno                                      → cómo lo escribe la fuente y cómo se llama
  nota: «por qué» (queda en el fichero, no en la ficha)
Se añaden con `python -m futbol corregir-jugador <id o nombre> ...` o editando el fichero."""
from __future__ import annotations

import hashlib
import json
import unicodedata

from . import config

FILE = config.ROOT / "data" / "jugadores_correcciones.json"
AYUDA = __doc__.split("\n\n", 1)[1]


def _n(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", str(s)) if not unicodedata.combining(c)).lower()


def _cid(team: str) -> str:
    return hashlib.md5(team.encode()).hexdigest()[:8]


def cargar() -> dict:
    try:
        d = json.loads(FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return {k: v for k, v in d.items() if not k.startswith("_")}


def guardar(todas: dict) -> None:
    FILE.write_text(json.dumps({"_ayuda": AYUDA, **dict(sorted(todas.items()))}, ensure_ascii=False, indent=1), encoding="utf-8")


def _club(c: dict) -> dict:
    return {"e": c["e"], "c": _cid(c["e"]), **{k: c[k] for k in ("d", "h", "pj", "gol") if c.get(k) not in (None, "")}}


def nombres_buenos() -> dict:
    """{id: nombre bien escrito} de las correcciones con «nombre_bueno»: la fuente escribe mal o dos veces el nombre. Se corrige
    al leer (`nombres.un_nombre`), nunca en la base."""
    return {k: v["nombre_bueno"] for k, v in cargar().items() if isinstance(v, dict) and v.get("nombre_bueno")}


def mapa_nombres() -> dict:
    """{nombre como viene: nombre bueno}, para el texto que llega solo con el nombre (narración, portada guardada)."""
    return {v["nombre"]: v["nombre_bueno"] for v in cargar().values() if isinstance(v, dict) and v.get("nombre") and v.get("nombre_bueno")}


def aplicar(rec: dict, c: dict | None) -> dict:
    """Aplica la corrección `c` a la ficha `rec` (la del JSON de jugadores)."""
    if not c or set(c) <= {"nombre", "nombre_bueno", "nota"}:      # solo el nombre: ya viene corregido
        return rec
    B = rec.setdefault("b", {})
    for campo, clave in (("nac", "nac"), ("fn", "fn"), ("lugar", "lu"), ("pais_nac", "pl"), ("cm", "cm"), ("wiki", "wiki")):
        if c.get(campo) not in (None, ""):
            B[clave] = c[campo]
    if c.get("pos"):
        rec["p"] = c["pos"]
    if c.get("clubes") is not None:
        B["wcl"], B["et"], B["mano"] = [_club(x) for x in c["clubes"]], [], 1
    if c.get("añadir_clubes"):
        nuevos = [_club(x) for x in c["añadir_clubes"]]
        if B.get("wcl") or not B.get("et"):
            B["wcl"] = sorted((B.get("wcl") or []) + nuevos, key=lambda x: str(x.get("d") or ""))
        else:                                  # trayectoria de ESPN: mismo formato que sus etapas
            B["et"] = sorted(B["et"] + [{"l": [], "n": 1, **x} for x in nuevos], key=lambda x: str(x.get("d") or ""))
    for q in c.get("quitar_clubes") or []:
        for k in ("wcl", "et"):
            B[k] = [x for x in B.get(k) or [] if _n(q) not in _n(x["e"])]
    if c.get("selecciones") is not None:
        B["wsel"], B["sel"] = [{k: v for k, v in x.items() if v not in (None, "")} for x in c["selecciones"]], []
    for q in c.get("quitar_selecciones") or []:
        for k in ("wsel", "sel"):
            B[k] = [x for x in B.get(k) or [] if _n(q) not in _n(x["e"])]
    for q in c.get("quitar_temporadas") or []:
        t, _, e = str(q).partition(" ")
        rec["tr"] = [x for x in rec.get("tr") or [] if not (x.get("t") == t and (not e or _n(e) in _n(x.get("e", ""))))]
    B["corr"] = 1
    return rec


def buscar_id(texto: str) -> list[tuple[str, str, str]]:
    """(id, nombre, equipo) de los jugadores cuyo id o nombre coincide."""
    out = []
    for path in (config.ROOT / "reports" / "jugadores", config.ROOT / "reports" / "segunda" / "jugadores"):
        for f in sorted(path.glob("*.json"))[-1:]:
            for pid, j in json.loads(f.read_text(encoding="utf-8"))["j"].items():
                if texto == pid or _n(texto) in _n(j["n"]):
                    out.append((pid, j["n"], j["e"]))
    return out
