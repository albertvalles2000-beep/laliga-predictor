"""Biografía completa de cada jugador desde Wikidata (base de datos abierta detrás de Wikipedia, licencia CC0):
lugar de nacimiento y su país, nacionalidades, altura, todos sus clubes con los años de entrada y salida (y partidos y
goles cuando constan) y sus selecciones, con enlace a su artículo de Wikipedia.

Se consulta por lotes con el punto SPARQL público (pocas consultas grandes, con pausas: lo que pide Wikimedia a los
clientes automáticos). Cada jugador se encuentra por su fecha de nacimiento (la de ESPN) y su nombre. Se guarda en
data/jugadores_bio.json, en la clave «wd» de cada jugador; ESPN queda de respaldo."""
from __future__ import annotations

import json
import re
import time
import unicodedata

import requests

from . import config

SPARQL = "https://query.wikidata.org/sparql"
BIO = config.ROOT / "data" / "jugadores_bio.json"
S = requests.Session()
S.headers["User-Agent"] = "LaboratorioLaLiga/1.0 (proyecto independiente de analisis de futbol; consultas por lotes)"
PAUSA = 4.0


def _q(query: str) -> list[dict]:
    for i in range(5):
        try:
            r = S.get(SPARQL, params={"query": query, "format": "json"}, timeout=90)
            if r.status_code == 200:
                time.sleep(PAUSA)
                return r.json()["results"]["bindings"]
            if r.status_code in (429, 503):
                time.sleep(float(r.headers.get("Retry-After", 30)) + 5)
                continue
        except Exception:
            pass
        time.sleep(10 * (i + 1))
    return None   # falló (límite de Wikimedia o tiempo): no es lo mismo que «no hay datos»


def _v(b, k):
    x = b.get(k)
    return x["value"] if x else None


def _id(uri):
    return uri.rsplit("/", 1)[-1] if uri else None


def _norm(s: str) -> list[str]:
    s = "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c)).lower()
    return [t for t in re.split(r"[^a-z]+", s) if len(t) >= 3]


def candidatos(fechas: list[str]) -> list[dict]:
    """Futbolistas nacidos en esas fechas (AAAA-MM-DD)."""
    out = []
    for i in range(0, len(fechas), 100):
        vals = " ".join(f'"{f}T00:00:00Z"^^xsd:dateTime' for f in fechas[i:i + 100])
        q = f"""SELECT ?p ?l ?le ?dob WHERE {{ VALUES ?dob {{ {vals} }} ?p wdt:P569 ?dob ; wdt:P106 wd:Q937857 .
          OPTIONAL {{ ?p rdfs:label ?l FILTER(LANG(?l) = "es") }} OPTIONAL {{ ?p rdfs:label ?le FILTER(LANG(?le) = "en") }} }}"""
        for b in _q(q) or []:
            out.append({"q": _id(_v(b, "p")), "n": _v(b, "l") or _v(b, "le") or "", "ne": _v(b, "le") or "", "fn": (_v(b, "dob") or "")[:10]})
    return out


def emparejar(jugadores: dict, cands: list[dict]) -> dict:
    """{id ESPN: QID} si coinciden la fecha de nacimiento y al menos una parte del nombre."""
    por_fecha = {}
    for c in cands:
        por_fecha.setdefault(c["fn"], []).append(c)
    out = {}
    for pid, (nombre, fn) in jugadores.items():
        mejor, best = None, 0
        tn = set(_norm(nombre))
        for c in por_fecha.get(fn, []):
            tc = set(_norm(c["n"])) | set(_norm(c["ne"]))
            sc = len(tn & tc)
            if sc > best:
                mejor, best = c["q"], sc
        if mejor:
            out[pid] = mejor
    return out


def detalles(qids: list[str], lote: int = 120) -> dict:
    """Por QID: nacimiento, nacionalidades, altura, artículo de Wikipedia y clubes/selecciones con fechas y cifras."""
    D = {q: {"cl": [], "nac": []} for q in qids}
    for i in range(0, len(qids), lote):
        vals = " ".join(f"wd:{q}" for q in qids[i:i + lote])
        # nacimiento, altura y artículo
        for b in _q(f"""SELECT ?p ?lugarLabel ?paisLabel ?alt ?art WHERE {{ VALUES ?p {{ {vals} }}
              OPTIONAL {{ ?p wdt:P19 ?lugar . OPTIONAL {{ ?lugar wdt:P17 ?pais }} }}
              OPTIONAL {{ ?p p:P2048/psn:P2048/wikibase:quantityAmount ?alt }}
              OPTIONAL {{ ?art schema:about ?p ; schema:isPartOf <https://es.wikipedia.org/> }}
              SERVICE wikibase:label {{ bd:serviceParam wikibase:language "es,en". }} }}""") or []:
            d = D[_id(_v(b, "p"))]
            d["lugar"] = d.get("lugar") or _v(b, "lugarLabel")
            d["pais_nac"] = d.get("pais_nac") or _v(b, "paisLabel")
            if _v(b, "alt") and not d.get("cm"):
                a = float(_v(b, "alt"))
                d["cm"] = round(a * 100) if a < 3 else round(a)
            d["wiki"] = d.get("wiki") or _v(b, "art")
        # nacionalidades
        for b in _q(f"""SELECT ?p ?cLabel WHERE {{ VALUES ?p {{ {vals} }} ?p wdt:P27 ?c .
              SERVICE wikibase:label {{ bd:serviceParam wikibase:language "es,en". }} }}""") or []:
            d = D[_id(_v(b, "p"))]
            if _v(b, "cLabel") and _v(b, "cLabel") not in d["nac"]:
                d["nac"].append(_v(b, "cLabel"))
        # clubes y selecciones
        res = _q(f"""SELECT ?p ?t ?tLabel ?ini ?fin ?pj ?gol ?sel WHERE {{ VALUES ?p {{ {vals} }} ?p p:P54 ?st . ?st ps:P54 ?t .
              OPTIONAL {{ ?st pq:P580 ?ini }} OPTIONAL {{ ?st pq:P582 ?fin }} OPTIONAL {{ ?st pq:P1350 ?pj }} OPTIONAL {{ ?st pq:P1351 ?gol }}
              BIND(EXISTS {{ ?t wdt:P31/wdt:P279* wd:Q6979593 }} AS ?sel)
              SERVICE wikibase:label {{ bd:serviceParam wikibase:language "es,en". }} }}""")
        if res is None:
            for q in qids[i:i + lote]:
                D[q]["_fallo"] = True
        for b in res or []:
            d = D[_id(_v(b, "p"))]
            d["cl"].append({"e": _v(b, "tLabel"), "d": (_v(b, "ini") or "")[:4] or None, "h": (_v(b, "fin") or "")[:4] or None,
                            "pj": int(float(_v(b, "pj"))) if _v(b, "pj") else None, "gol": int(float(_v(b, "gol"))) if _v(b, "gol") else None,
                            "sel": _v(b, "sel") == "true"})
    for d in D.values():   # sin duplicados, en orden y con nombres cortos
        vistos, cl = set(), []
        for c in sorted(d["cl"], key=lambda c: (c["d"] or c["h"] or "9999", c["h"] or "9999")):
            c["e"] = seleccion(c["e"]) if c.get("sel") else club(c["e"])
            k = (c["e"], c["d"], c["h"])
            if c["e"] and k not in vistos:
                vistos.add(k)
                cl.append({k2: v for k2, v in c.items() if v not in (None, False)})
        d["cl"] = cl
    return D


# nombres oficiales largos → como se dicen
CLUBES = {"Fútbol Club Barcelona": "Barcelona", "Real Madrid Club de Fútbol": "Real Madrid", "Club Atlético de Madrid": "Atlético de Madrid",
          "Real Club Deportivo de A Coruña": "Deportivo", "Real Club Deportivo de La Coruña": "Deportivo", "Real Club Celta de Vigo": "Celta de Vigo",
          "Real Club Deportivo Mallorca": "Mallorca", "Real Club Deportivo Espanyol": "Espanyol", "Real Club Deportivo Espanyol de Barcelona": "Espanyol",
          "Sevilla Fútbol Club": "Sevilla", "Real Betis Balompié": "Real Betis", "Valencia Club de Fútbol": "Valencia", "Villarreal Club de Fútbol": "Villarreal",
          "Real Sociedad de Fútbol": "Real Sociedad", "Club Atlético Osasuna": "Osasuna", "Getafe Club de Fútbol": "Getafe", "Levante Unión Deportiva": "Levante",
          "Rayo Vallecano de Madrid": "Rayo Vallecano", "Real Racing Club de Santander": "Racing de Santander", "Málaga Club de Fútbol": "Málaga",
          "Deportivo Alavés": "Alavés", "Elche Club de Fútbol": "Elche", "Real Valladolid Club de Fútbol": "Valladolid", "Granada Club de Fútbol": "Granada",
          "Cádiz Club de Fútbol": "Cádiz", "Unión Deportiva Las Palmas": "Las Palmas", "Unión Deportiva Almería": "Almería", "Real Sporting de Gijón": "Sporting de Gijón",
          "Real Oviedo": "Oviedo", "Sociedad Deportiva Eibar": "Eibar", "Club Deportivo Leganés": "Leganés", "Girona Futbol Club": "Girona",
          "Real Zaragoza": "Zaragoza", "Sporting Clube de Portugal": "Sporting de Portugal", "Sport Lisboa e Benfica": "Benfica",
          "Futebol Clube do Porto": "Oporto", "Vitória Sport Clube": "Vitória de Guimarães", "Olympique de Marsella": "Olympique de Marsella"}
QUITAR = [r"\bAssociation Football Club\b", r"\bFootball Club\b", r"\bFutebol Clube\b", r"\bFútbol Club\b", r"\bFutbol Club\b",
          r"\bClub de Fútbol\b", r"\bClub de Futbol\b", r"\bFußball-Club\b", r"\bFootball\b", r"\bCalcio\b", r"\bF\.C\.", r"\bA\.F\.C\.",
          r"\bS\.p\.A\.", r"\b(Sociedad Deportiva|Club Deportivo|Unión Deportiva|Real Club Deportivo)\b(?= (?!de\b|del\b|de la\b)\w)"]


def club(n: str) -> str:
    if not n:
        return n
    m = re.match(r'^(.*?)\s+"?B"?$', n)   # filiales: «… "B"» → «<club> B»
    if m:
        return f"{club(m.group(1))} B"
    if n in CLUBES:
        return CLUBES[n]
    x = n
    for pat in QUITAR:
        x = re.sub(pat, "", x)
    x = re.sub(r"\s+", " ", x).strip(" .,-")
    return x or n


def seleccion(n: str) -> str:
    """«Selección de fútbol sub-21 de España» → «España sub-21»."""
    m = re.match(r"(?i)selecci[oó]n (?:absoluta )?(?:de fútbol |de futbol |femenina de fútbol )?(sub-\d+ |olímpica )?(?:de |del |de la |de los )?(.+)$", n or "")
    if not m:
        return n
    pais_ = m.group(2).strip()
    pais_ = re.sub(r"^(el|la|los|las) ", "", pais_)
    return pais_[:1].upper() + pais_[1:] + (f" {m.group(1).strip()}" if m.group(1) else "")


def completar(verbose: bool = True) -> int:
    """Repite, en lotes pequeños, los jugadores emparejados que se quedaron sin clubes (consultas que no respondieron)."""
    bio = json.loads(BIO.read_text(encoding="utf-8"))
    falta = {pid: b["wd"]["q"] for pid, b in bio.items() if (b.get("wd") or {}).get("q") and not b["wd"].get("cl")}
    if not falta:
        return 0
    det = detalles(sorted(set(falta.values())), lote=40)
    n = 0
    for pid, q in falta.items():
        d = det.get(q, {})
        if d.get("_fallo"):
            continue
        d = {k: v for k, v in d.items() if v and not k.startswith("_")}
        if d.get("cl"):
            n += 1
        bio[pid]["wd"] = {**bio[pid]["wd"], **d}
    BIO.write_text(json.dumps(bio, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    if verbose:
        print(f"  completados {n} de {len(falta)}")
    return n


def actualizar(solo_faltan: bool = True, verbose: bool = True) -> int:
    """Añade la biografía de Wikidata a los jugadores de data/jugadores_bio.json que tengan fecha de nacimiento."""
    bio = json.loads(BIO.read_text(encoding="utf-8")) if BIO.exists() else {}
    nombres = {}
    for path in (config.ROOT / "reports" / "jugadores", config.ROOT / "reports" / "segunda" / "jugadores"):
        for f in sorted(path.glob("*.json"))[-1:]:
            for pid, j in json.loads(f.read_text(encoding="utf-8"))["j"].items():
                nombres[pid] = j["n"]
    jug = {pid: (nombres.get(pid, ""), b.get("fn")) for pid, b in bio.items()
           if b.get("fn") and nombres.get(pid) and (not solo_faltan or "wd" not in b)}
    if not jug:
        return 0
    cands = candidatos(sorted({fn for _, fn in jug.values()}))
    par = emparejar(jug, cands)
    if verbose:
        print(f"  {len(cands)} candidatos en Wikidata; emparejados {len(par)} de {len(jug)}", flush=True)
    det = detalles(sorted(set(par.values())))
    for pid in jug:
        q = par.get(pid)
        bio[pid]["wd"] = ({"q": q, **{k: v for k, v in det.get(q, {}).items() if v and not k.startswith("_")}} if q else {})
    BIO.write_text(json.dumps(bio, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return len(par)
