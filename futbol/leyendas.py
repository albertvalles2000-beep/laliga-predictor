"""Leyendas para «¿Quién es?»: futbolistas retirados (o ya fuera) que pasaron por Primera.

La lista (nombre, año de nacimiento, puesto y club con el que se les recuerda) está en data/leyendas_lista.txt; los datos
(fecha de nacimiento, altura, países y cada club con años, partidos y goles) se piden a la fuente pública de `wikidata.py`
y se guardan en data/leyendas.json. No va en el refresco: los retirados no cambian. Para volver a pedirlos:

    python -m futbol.leyendas
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json

from . import config
from . import wikidata as W

LISTA = config.ROOT / "data" / "leyendas_lista.txt"
DATOS = config.ROOT / "data" / "leyendas.json"
CACHE = config.ROOT / "data" / "raw" / "leyendas"
CLUB = {"RM": "Real Madrid", "BAR": "Barcelona", "ATM": "Atlético de Madrid", "ATH": "Athletic", "VAL": "Valencia",
        "SEV": "Sevilla", "BET": "Real Betis", "RSO": "Real Sociedad", "DEP": "Deportivo", "ZAR": "Zaragoza",
        "VIL": "Villarreal", "ESP": "Espanyol", "CEL": "Celta", "MLL": "Mallorca", "SPO": "Sporting", "OVI": "Oviedo",
        "RAC": "Racing", "TEN": "Tenerife", "VLD": "Valladolid", "LPA": "Las Palmas", "MLG": "Málaga", "OSA": "Osasuna",
        "ALB": "Albacete", "ALV": "Alavés", "CAD": "Cádiz", "COM": "Compostela", "EIB": "Eibar", "GET": "Getafe",
        "HUE": "Huesca", "LEV": "Levante", "SAL": "Salamanca"}
PUESTO = {"P": "Portero", "C": "Central", "LD": "Lateral derecho", "LI": "Lateral izquierdo", "MC": "Centrocampista",
          "MP": "Mediapunta", "E": "Extremo", "D": "Delantero"}


def lista() -> list[dict]:
    out = []
    for ln in LISTA.read_text(encoding="utf-8").splitlines():
        if ln.strip() and not ln.startswith("#"):
            n, anio, pos, club = [x.strip() for x in ln.split("|")][:4]
            out.append({"n": n, "anio": int(anio), "pos": PUESTO[pos], "club": CLUB[club]})
    return out


def _pide(consulta: str) -> list[dict]:
    """La consulta, guardada lo que dure el día: si se corta a medias, al repetir no se vuelve a pedir lo que ya llegó."""
    f = CACHE / f"{dt.date.today()}-{hashlib.sha1(consulta.encode()).hexdigest()[:16]}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    res = W._q(consulta)
    if res is None:
        raise SystemExit("La fuente no responde (límite de peticiones o tiempo): no se guarda nada.")
    CACHE.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return res


def _candidatos(nombres: list[str]) -> dict:
    """{nombre: {QID: [año, enlaces]}} de los futbolistas que se llaman así (nombre o alias, en es, mul o en)."""
    out: dict = {}
    for i in range(0, len(nombres), 60):
        vals = " ".join(f"{json.dumps(n, ensure_ascii=False)}@{lg}" for n in nombres[i:i + 60] for lg in ("es", "mul", "en"))
        for b in _pide(f"""SELECT ?l ?p ?d ?n WHERE {{ VALUES ?l {{ {vals} }} ?p rdfs:label|skos:altLabel ?l ;
              wdt:P106 wd:Q937857 ; wdt:P569 ?d ; wikibase:sitelinks ?n . }}"""):
            c = out.setdefault(b["l"]["value"], {})
            c[W._id(b["p"]["value"])] = [int(b["d"]["value"][:4]), int(b["n"]["value"]), b["d"]["value"][:10]]
        print(f"  nombres {min(i + 60, len(nombres))} de {len(nombres)}", flush=True)
    return out


def _buscados(nombres: list[str]) -> dict:
    """Segunda vuelta para los que no salen por el nombre tal cual: el buscador de la propia fuente."""
    out: dict = {}
    for i in range(0, len(nombres), 8):
        vals = " ".join(json.dumps(n, ensure_ascii=False) for n in nombres[i:i + 8])
        for b in _pide(f"""SELECT ?b ?p ?d ?n WHERE {{ VALUES ?b {{ {vals} }}
              SERVICE wikibase:mwapi {{ bd:serviceParam wikibase:api "EntitySearch" ; wikibase:endpoint "www.wikidata.org" ;
                mwapi:search ?b ; mwapi:language "es" . ?p wikibase:apiOutputItem mwapi:item . }}
              ?p wdt:P106 wd:Q937857 ; wdt:P569 ?d ; wikibase:sitelinks ?n . }}"""):
            c = out.setdefault(b["b"]["value"], {})
            c[W._id(b["p"]["value"])] = [int(b["d"]["value"][:4]), int(b["n"]["value"]), b["d"]["value"][:10]]
    return out


def _detalles(qids: list[str]) -> dict:
    D = {q: {"cm": 0, "nac": [], "dep": [], "cl": {}} for q in qids}
    for i in range(0, len(qids), 80):
        vals = " ".join(f"wd:{q}" for q in qids[i:i + 80])
        for b in _pide(f"""SELECT ?p ?alt ?nac ?dep WHERE {{ VALUES ?p {{ {vals} }}
              OPTIONAL {{ ?p p:P2048/psn:P2048/wikibase:quantityAmount ?alt }}
              OPTIONAL {{ ?p wdt:P27 ?c . ?c rdfs:label ?nac FILTER(LANG(?nac) = "es") }}
              OPTIONAL {{ ?p wdt:P1532 ?s . ?s rdfs:label ?dep FILTER(LANG(?dep) = "es") }} }}"""):
            d = D[W._id(b["p"]["value"])]
            if "alt" in b and not d["cm"]:
                d["cm"] = round(float(b["alt"]["value"]) * 100)
            for k in ("nac", "dep"):
                if k in b and b[k]["value"] not in d[k]:
                    d[k].append(b[k]["value"])
        for b in _pide(f"""SELECT ?p ?st ?t ?tLabel ?pais ?ini ?fin ?pj ?gol ?sel WHERE {{ VALUES ?p {{ {vals} }}
              ?p p:P54 ?st . ?st ps:P54 ?t . OPTIONAL {{ ?t wdt:P17 ?pais }}
              OPTIONAL {{ ?st pq:P580 ?ini }} OPTIONAL {{ ?st pq:P582 ?fin }} OPTIONAL {{ ?st pq:P1350 ?pj }}
              OPTIONAL {{ ?st pq:P1351 ?gol }}
              BIND(EXISTS {{ ?t wdt:P31/wdt:P279* wd:Q6979593 }} AS ?sel)
              SERVICE wikibase:label {{ bd:serviceParam wikibase:language "es,mul,en". }} }}"""):
            d = D[W._id(b["p"]["value"])]
            num = lambda k: int(float(b[k]["value"])) if k in b else None
            d["cl"].setdefault(W._id(b["st"]["value"]), {
                "t": b.get("tLabel", {}).get("value", ""), "q": W._id(b["t"]["value"]),
                "es": b.get("pais", {}).get("value", "").endswith("/Q29"),
                "d": int(b["ini"]["value"][:4]) if "ini" in b else None,
                "h": int(b["fin"]["value"][:4]) if "fin" in b else None,
                "pj": num("pj"), "g": num("gol"), "sel": b.get("sel", {}).get("value") == "true"})
        print(f"  fichas {min(i + 80, len(qids))} de {len(qids)}", flush=True)
    return D


def descarga() -> None:
    L = lista()
    C = _candidatos([x["n"] for x in L])
    faltan = [x["n"] for x in L if not any(abs(v[0] - x["anio"]) <= 3 for v in C.get(x["n"], {}).values())]
    for n, c in _buscados(faltan).items():
        C.setdefault(n, {}).update(c)
    elegidos, sin, otro_anio = [], [], []
    for x in L:
        c = C.get(x["n"], {})
        cerca = [(q, v) for q, v in c.items() if abs(v[0] - x["anio"]) <= 3]
        if not cerca:
            sin.append(f"{x['n']} ({x['anio']})" + (": solo con otro año, " + ", ".join(str(v[0]) for v in c.values()) if c else ""))
            continue
        q, v = max(cerca, key=lambda kv: (kv[1][0] == x["anio"], kv[1][1]))
        if v[0] != x["anio"]:
            otro_anio.append({"n": x["n"], "lista": x["anio"], "fuente": v[0]})
        elegidos.append({**x, "q": q, "fn": v[2], "anio": v[0], "enlaces": v[1]})
    D = _detalles([e["q"] for e in elegidos])
    for e in elegidos:
        d = D[e["q"]]
        e.update(cm=d["cm"], nac=d["nac"], dep=d["dep"], etapas=sorted(d["cl"].values(), key=lambda s: (s["d"] or 0, s["h"] or 9999, s["t"])))
    DATOS.write_text(json.dumps({"pedido": dt.date.today().isoformat(), "sin": sin, "otro_anio": otro_anio, "j": elegidos},
                                ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(elegidos)} leyendas en {DATOS.name}; {len(sin)} sin encontrar; {len(otro_anio)} con otro año de nacimiento")


if __name__ == "__main__":
    descarga()
