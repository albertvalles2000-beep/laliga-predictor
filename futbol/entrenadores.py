"""Entrenador actual de cada equipo de Primera y Segunda, desde Wikidata (CC0): la declaración «entrenador» (P286) del
club que no tiene fecha de fin; si hay varias, la que empezó más tarde. Se guarda en data/entrenadores.json.

Wikidata tarda en recoger los cambios de banquillo (el 5/12/2026 daba mal seis de Segunda: Cádiz, Las Palmas, Sporting,
Leganés, Castellón y Albacete), así que cada vez que se carga se contrasta con la prensa ya descargada (`prensa()`):
los titulares que dicen «entrenador del X» o «técnico del X» con un nombre. Si la prensa reciente nombra a otro, manda
la prensa (con su enlace); si nombra al mismo, queda confirmado; si no dice nada, queda «sin confirmar».
data/entrenadores_correcciones.json (equipo → nombre) manda sobre todo lo demás."""
from __future__ import annotations

import json
import re
import sqlite3

import pandas as pd

from . import config
from .wikidata import _id, _norm, _q, _v

OUT = config.ROOT / "data" / "entrenadores.json"
FIX = config.ROOT / "data" / "entrenadores_correcciones.json"
# equipos cuyo nombre corto no basta para encontrar el club (etiqueta exacta del club en Wikidata)
ETIQUETA = {"Deportivo": "Real Club Deportivo de A Coruña", "Atlético de Madrid": "Atlético de Madrid", "Real Madrid": "Real Madrid Club de Fútbol",
            "Ceuta": "Club Atlético de Ceuta", "Granada": "Granada Club de Fútbol", "Sevilla": "Sevilla Fútbol Club",
            "Valencia": "Valencia Club de Fútbol", "Málaga": "Málaga Club de Fútbol", "Barcelona": "Fútbol Club Barcelona",
            "Leganés": "Club Deportivo Leganés"}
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
    try:
        antes = json.loads(OUT.read_text(encoding="utf-8"))
    except Exception:
        antes = {}
    out, puntos = {}, {}
    for t in _equipos():
        filial = t.endswith(" B")
        base = t[:-2] if filial else t
        tt = _toks(base) - STOP or _toks(base)
        best, score = None, 0.0
        fijo = next((q_ for q_, c in clubs.items() if ETIQUETA.get(t) and c["label"] == ETIQUETA[t]), None)
        # con etiqueta exacta no se busca otro parecido (1/1/2027: sin el Barça en la respuesta, salía el «Espanyol de Barcelona»)
        for qid, c in ({fijo: clubs[fijo]} if fijo else {} if ETIQUETA.get(t) else clubs).items():
            names = [c["label"]] + list(c["alts"])
            is_b = '"' in c["label"] or bool(re.search(r"\sB$", c["label"])) or any(x in c["label"] for x in ("Mestalla", "Promesas", "Atlètic", "Castilla"))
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
            dudoso = len(co) > 1 and (not start or start == (co[1][1] or "") or (any(not d for _, d in co[1:]) and start < "2025-07-01"))
            if dudoso:
                if t in antes:   # no se pierde lo que ya había (1/1/2027, Oviedo)
                    out[t] = antes[t]
                continue
            puntos[t] = score
            out[t] = {"entrenador": name, "desde": start or None, "qid": best, "club": clubs[best]["label"]}
        elif t in antes:   # Wikidata ya no trae a su club (23/12/2026, Leganés: salía el del filial): se queda lo de antes, que la prensa contrasta
            out[t] = antes[t]
    # un club es de un solo equipo: si dos se quedan con el mismo, vale el que más se parece y el otro vuelve a lo de antes
    for t in sorted(puntos, key=puntos.get):
        if any(o != t and out[o]["qid"] == out[t]["qid"] and puntos[o] > puntos[t] for o in puntos if o in out):
            previo = antes.get(t)
            if previo and previo.get("qid") != out[t]["qid"]:
                out[t] = previo
            else:
                out.pop(t)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    if verbose:
        print(f"Entrenadores: {len(out)} de {len(_equipos())} equipos")
    return out


# ----------------------------------------------------------------------------
# Contraste con la prensa
_NOMBRE = r"[A-ZÁÉÍÓÚÑ][\wáéíóúñüç'’-]+(?:\s+(?:de\s+|del\s+|la\s+)?[A-ZÁÉÍÓÚÑ‘'’][\wáéíóúñüç'’-]+){0,3}"
_CARGO = r"(?<!ex )(?<!ex-)(?<!segundo )(?<!\bex)\b(?:nuevo\s+)?(?:entrenador|t[eé]cnico)(?:\s+(?:del|de la|de los|de)\s+)"
_NO_ES = r"(?!\s+(?:B\b|Fortuna|Promesas|Atl[eè]tic\b|Castilla|Mestalla|femenin|Femenin|juvenil|Juvenil|sub-?\d))"
_PRE = r"(?:U\.?D\.? |C\.?D\.? |S\.?D\.? |R\.?C\.?D\.? |R\.?C\.? |Real |Club |C\.?F\.? )?"
ALIAS = {"Real Sociedad": ["Real Sociedad", r"Real(?!\s+[A-ZÁÉÍÓÚ])"], "Deportivo": ["Deportivo", "Dépor", "Depor"],
         "Sporting Gijón": ["Sporting de Gijón", "Sporting"], "Celta de Vigo": ["Celta de Vigo", "Celta"],
         "Celta B": ["Celta Fortuna", "Celta B"], "Real Sociedad B": ["Real Sociedad B", "Sanse"],
         "Atlético de Madrid": ["Atlético de Madrid", "Atlético", "Atleti"], "Athletic Club": ["Athletic Club", "Athletic"],
         "Barcelona": ["Barcelona", "Barça"], "Real Madrid": ["Real Madrid", "Madrid"], "Rayo Vallecano": ["Rayo Vallecano", "Rayo"],
         "Real Betis": ["Real Betis", "Betis"], "Real Oviedo": ["Real Oviedo", "Oviedo"], "Leganés": ["Leganés", "Lega"]}
# gentilicios que solo señalan a un equipo («el técnico pepinero»); los ambiguos (rojiblanco, amarillo, blanquiazul) no están
GENT = {"Leganés": ["pepinero"], "Getafe": ["azulón", "getafense"], "Málaga": ["malaguista"], "Cádiz": ["cadista"],
        "Sporting Gijón": ["sportinguista"], "Racing": ["racinguista"], "Real Oviedo": ["oviedista", "carbayón"],
        "Sevilla": ["sevillista"], "Real Betis": ["bético", "verdiblanco"], "Valencia": ["valencianista", "che"],
        "Celta de Vigo": ["celeste", "celtiña"], "Real Sociedad": ["txuri-urdin", "txuri urdin", "donostiarra"], "Eibar": ["armero"],
        "Valladolid": ["blanquivioleta", "pucelano"], "Elche": ["franjiverde", "ilicitano"], "Levante": ["granota", "levantinista"],
        "Espanyol": ["perico", "espanyolista"], "Osasuna": ["rojillo", "osasunista"], "Alavés": ["babazorro", "albiazul"],
        "Villarreal": ["groguet"], "Mallorca": ["bermellón", "mallorquinista"], "Granada": ["nazarí", "granadinista"],
        "Córdoba": ["blanquiverde", "cordobesista"], "Sabadell": ["arlequinado"], "Deportivo": ["deportivista", "blanquiazul coruñés"],
        "Barcelona": ["azulgrana", "culé", "blaugrana"], "Real Madrid": ["madridista", "merengue"], "Atlético de Madrid": ["colchonero"],
        "Rayo Vallecano": ["rayista", "franjirrojo"], "Tenerife": ["chicharrero", "tinerfeñista"], "Las Palmas": ["grancanario"],
        "Burgos": ["burgalés", "blanquinegro"], "Castellón": ["albinegro", "orellut"], "Ceuta": ["caballa", "ceutí"],
        "Athletic Club": ["athleticzale"], "Girona": ["gironí"], "Almería": ["almeriensista", "indálico"], "Albacete": ["albaceteño"],
        "Eldense": ["eldense"], "Andorra": ["andorrano", "tricolor"]}
_NO_NOMBRE = {"el", "la", "los", "las", "un", "una", "su", "que", "y", "ya", "oficial", "tras", "sin", "con", "nuevo", "como", "al", "es", "será", "sera"}


def _alias(team: str) -> list[str]:
    return ALIAS.get(team) or [re.escape(team)]


def _limpio(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s or "")).replace("\xa0", " ").strip()


def _votos(team: str, items: list[dict]) -> list[tuple[str, str, str]]:
    """(nombre, fecha, enlace) de cada noticia que nombra al entrenador de `team` de forma explícita."""
    filial = team.endswith(" B")
    eq = r"(?:" + "|".join(_alias(team)) + r")\b" + ("" if filial else _NO_ES)
    cargo_eq = _CARGO + _PRE + eq
    if GENT.get(team):
        cargo_eq = r"(?:" + cargo_eq + r"|(?<!ex )(?<!segundo )\b(?:nuevo\s+)?(?:entrenador|t[eé]cnico)\s+(?:" + "|".join(GENT[team]) + r")\b)"
    pats = [re.compile(r"(" + _NOMBRE + r")\s*,?\s+" + cargo_eq),                      # «Nico Larcamón, entrenador del Sporting»
            re.compile(cargo_eq + r"\s*,\s*(" + _NOMBRE + r")")]                      # «El entrenador de Osasuna, Jagoba Arrasate»
    tit = re.compile(r"^(" + _NOMBRE + r")\s*(?:,[^:]{0,60})?:\s")                    # «Larcamón: "…"» + «El técnico del Sporting…»
    hay = re.compile(cargo_eq)
    out = []
    for x in items:
        t, r = _limpio(x.get("title")), _limpio(x.get("summary"))
        txt = t + " . " + r
        if not hay.search(txt):
            continue
        def vale(n_: str | None) -> str | None:
            n_ = (n_ or "").strip(" ‘'’\"“”.,")
            toks = _norm(n_)
            return n_ if toks and len(n_) >= 4 and not (set(re.split(r"\W+", n_.lower())) & _NO_NOMBRE) else None

        nombre = None
        for p in pats:
            for m in p.finditer(txt):
                nombre = nombre or vale(m.group(1))
        if not nombre:
            m = tit.match(t)
            # solo si el resumen EMPIEZA por el cargo: «El técnico del Valencia valora…»
            if m and re.match(r"^(?:El|La)\s+" + cargo_eq, r):
                nombre = vale(m.group(1))
        if not nombre:
            continue
        out.append((nombre, (x.get("date") or "")[:10], x.get("link") or ""))
    return out


def prensa(dias: int = 45, hoy: str | None = None) -> dict:
    """Equipo → {nombre, votos, ultima, fuente} con el entrenador que la prensa de los últimos `dias` días nombra más
    (se agrupa por apellido: «Larcamón» y «Nico Larcamón» son el mismo; se enseña la forma más larga)."""
    items = []
    for f in (config.ROOT / "data" / "news.json", config.ROOT / "data" / "segunda" / "news.json"):
        try:
            items += json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            pass
    hoy = hoy or pd.Timestamp.now().strftime("%Y-%m-%d")
    lim = (pd.Timestamp(hoy) - pd.Timedelta(days=dias)).strftime("%Y-%m-%d")
    vistos, rec = set(), []
    for x in items:
        k = (x.get("link") or x.get("title"))
        if k in vistos or not (lim <= (x.get("date") or "")[:10] <= hoy):
            continue
        vistos.add(k)
        rec.append(x)
    out = {}
    for t in _equipos():
        g: dict[str, list] = {}
        for nombre, fecha, link in sorted(_votos(t, rec), key=lambda v: -len(v[0])):
            toks = set(_norm(nombre))
            k = next((a for a in g if toks & set(a.split())), " ".join(sorted(toks)))   # «Raúl» y «Raúl González Blanco», el mismo
            g.setdefault(k, []).append((nombre, fecha, link))
        if not g:
            continue
        # el más nombrado; a igualdad, el más reciente
        k = max(g, key=lambda a: (len(g[a]), max(v[1] for v in g[a])))
        vs = sorted(g[k], key=lambda v: v[1])
        # un relevo: si otro nombre aparece DESPUÉS del último voto del más nombrado y con 2 o más noticias, manda el nuevo
        for a, va in g.items():
            if a != k and len(va) >= 2 and min(v[1] for v in va) > vs[-1][1]:
                k, vs = a, sorted(va, key=lambda v: v[1])
        out[t] = {"nombre": max((v[0] for v in vs), key=len), "votos": len(vs), "ultima": vs[-1][1], "fuente": vs[-1][2],
                  "otros": {max((v[0] for v in va), key=len): len(va) for a, va in g.items() if a != k}}
    return out


_COMUN = {"garcia", "fernandez", "gonzalez", "martinez", "lopez", "sanchez", "perez", "rodriguez", "gomez", "jose", "luis", "juan",
          "francisco", "javier", "carlos", "alberto", "antonio", "manuel", "sergio", "martin", "ramos", "alvarez", "jimenez"}


def _nombrado(team: str, nombre: str, hoy: str | None = None, dias: int = 30) -> int:
    """Noticias recientes del equipo que citan el apellido del entrenador (sin contar nombres y apellidos muy comunes)."""
    toks = [x for x in _norm(nombre) if len(x) >= 5 and x not in _COMUN]
    if not toks:
        return 0
    hoy = hoy or pd.Timestamp.now().strftime("%Y-%m-%d")
    lim = (pd.Timestamp(hoy) - pd.Timedelta(days=dias)).strftime("%Y-%m-%d")
    n, vistos = 0, set()
    for f in (config.ROOT / "data" / "news.json", config.ROOT / "data" / "segunda" / "news.json"):
        try:
            items = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        for x in items:
            if x.get("team") != team or not (lim <= (x.get("date") or "")[:10] <= hoy) or x.get("link") in vistos:
                continue
            vistos.add(x.get("link"))
            if set(_norm(_limpio(x.get("title")) + " " + _limpio(x.get("summary")))) & set(toks):
                n += 1
    return n


def contrastar(d: dict, hoy: str | None = None) -> dict:
    """Añade a cada equipo `estado`: «confirmado» (la prensa nombra al mismo), «prensa» (la prensa nombra a otro: se
    cambia el nombre y se guarda el enlace) o «sin confirmar» (la prensa no dice nada; además, si el mismo entrenador
    figura en dos clubes, el de fecha más antigua se quita)."""
    try:
        pr = prensa(hoy=hoy)
    except Exception:
        pr = {}
    out = {t: dict(e) for t, e in d.items()}
    for t in set(out) | set(pr):
        e, p = out.get(t), pr.get(t)
        if p and e and set(_norm(p["nombre"])) & set(_norm(e["entrenador"])):
            e.update(estado="confirmado", fuente=p["fuente"], visto=p["ultima"])
        elif p and (p["votos"] >= 2 or not e or not any(set(_norm(o)) & set(_norm(e["entrenador"])) for o in p["otros"])):
            # la prensa nombra a otro y a nuestro entrenador no lo nombra nadie (con un solo titular basta: dice «técnico del X»)
            out[t] = {"entrenador": p["nombre"], "desde": None, "estado": "prensa", "fuente": p["fuente"], "visto": p["ultima"],
                      "antes": (e or {}).get("entrenador")}
        elif e:
            e["estado"] = "confirmado" if _nombrado(t, e["entrenador"], hoy) >= 3 else "sin confirmar"
    # el mismo nombre en dos banquillos: el que no está confirmado (o el más antiguo) sobra
    por = {}
    for t, e in out.items():
        por.setdefault(e["entrenador"], []).append(t)
    for nombre, ts in por.items():
        if len(ts) > 1:
            ts.sort(key=lambda t: (out[t].get("estado") in ("confirmado", "prensa"), out[t].get("desde") or ""), reverse=True)
            for t in ts[1:]:
                if out[t].get("estado") == "sin confirmar":
                    out.pop(t)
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
    d = contrastar(d)
    try:
        for t, n in json.loads(FIX.read_text(encoding="utf-8")).items():
            d[t] = {**d.get(t, {}), "entrenador": n, "desde": None, "corregido": True} if isinstance(n, str) else {**d.get(t, {}), **n}
    except Exception:
        pass
    _MEM = d
    return d


def de(team: str) -> dict | None:
    return cargar().get(team)


# ---------------------------------------------------------------------------- ficha del entrenador
BIO = config.ROOT / "data" / "entrenadores_bio.json"
TRAY = config.ROOT / "data" / "entrenadores_trayectoria.json"


def bios(refrescar: bool = False) -> dict:
    """Biografía de cada entrenador (Wikidata, CC0): nacimiento, lugar, nacionalidades, foto y clubes que ha entrenado
    con sus fechas. Dos consultas para todos (quién es el entrenador en el club y su ficha); se guarda en
    data/entrenadores_bio.json por equipo y se renueva cada 7 días."""
    import time, urllib.parse
    try:
        guardado = json.loads(BIO.read_text(encoding="utf-8"))
    except Exception:
        guardado = {}
    if guardado and not refrescar and time.time() - BIO.stat().st_mtime < 7 * 86400:
        return guardado
    eq = {t: v for t, v in cargar().items() if v.get("qid") and v.get("entrenador")}
    quien = {}
    vals = " ".join(sorted({"wd:" + v["qid"] for v in eq.values()})) or "wd:Q0"
    r = _q(f'''SELECT ?club ?c ?cLabel ?ini WHERE {{ VALUES ?club {{ {vals} }}
      ?club p:P286 ?st . ?st ps:P286 ?c . OPTIONAL {{ ?st pq:P580 ?ini }}
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "es,en". }} }}''')
    if r is None:
        return guardado
    for t, v in eq.items():
        nom = set(_norm(v["entrenador"]))
        cand = [(len(nom & set(_norm(_v(b, "cLabel") or ""))), _v(b, "ini") or "", _id(_v(b, "c")))
                for b in r if _id(_v(b, "club")) == v["qid"]]
        cand = [c for c in cand if c[0] >= min(2, len(nom))]
        if cand:
            quien[t] = max(cand)[2]
    # 18/12/2026 (Paco López, Málaga, sin trayectoria): si el club no está en Wikidata o aún no tiene al entrenador
    # nuevo, se busca a la persona por su nombre. `qid_persona` en las correcciones manda; si no, solo vale cuando hay
    # una única persona con ese nombre que sea entrenador de fútbol (ocupación o algún banquillo en P286).
    todos = cargar()
    for t, v in todos.items():
        if v.get("qid_persona"):
            quien[t] = v["qid_persona"]
    nom_ = _por_nombre({t: v["entrenador"] for t, v in todos.items() if v.get("entrenador") and t not in quien})
    quien.update(nom_)
    if not quien:
        return guardado
    vals = " ".join(sorted({"wd:" + q for q in quien.values()}))
    r = _q(f'''SELECT ?c ?cLabel ?nac ?lugarLabel ?paisLabel ?img ?club ?clubLabel ?ini ?fin WHERE {{
      VALUES ?c {{ {vals} }}
      OPTIONAL {{ ?c wdt:P569 ?nac }} OPTIONAL {{ ?c wdt:P19 ?lugar }} OPTIONAL {{ ?c wdt:P27 ?pais }} OPTIONAL {{ ?c wdt:P18 ?img }}
      OPTIONAL {{ ?club p:P286 ?st . ?st ps:P286 ?c . OPTIONAL {{ ?st pq:P580 ?ini }} OPTIONAL {{ ?st pq:P582 ?fin }} }}
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "es,en". }} }}''')
    if r is None:
        return guardado
    por = {}
    for b in r:
        q = _id(_v(b, "c"))
        d = por.setdefault(q, {"qid": q, "nombre": _v(b, "cLabel"), "nac": (_v(b, "nac") or "")[:10] or None,
                               "lugar": _v(b, "lugarLabel"), "paises": [], "img": None, "clubes": {}})
        if _v(b, "paisLabel") and _v(b, "paisLabel") not in d["paises"]:
            d["paises"].append(_v(b, "paisLabel"))
        if _v(b, "img"):
            d["img"] = urllib.parse.unquote(_v(b, "img").rsplit("/", 1)[-1])
        if _v(b, "club"):
            k = (_v(b, "clubLabel"), (_v(b, "ini") or "")[:10])
            d["clubes"][f"{k[0]}|{k[1]}"] = {"club": k[0], "ini": k[1] or None, "fin": (_v(b, "fin") or "")[:10] or None}
    for d in por.values():
        if isinstance(d["clubes"], dict):
            d["clubes"] = sorted(d["clubes"].values(), key=lambda c: c["ini"] or "0000", reverse=True)
    out = {t: {**por[q], "por_nombre": t in nom_} for t, q in quien.items() if q in por}
    BIO.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def _por_nombre(nombres: dict) -> dict:
    """equipo → qid del entrenador buscado por su nombre exacto (etiqueta o alias en español o inglés)."""
    if not nombres:
        return {}
    lit = lambda n, l: '"' + n.replace('\\', '').replace('"', '') + '"@' + l
    vals = " ".join(lit(n, l) for n in sorted(set(nombres.values())) for l in ("es", "en"))
    r = _q(f'''SELECT DISTINCT ?n ?c WHERE {{ VALUES ?n {{ {vals} }} ?c rdfs:label|skos:altLabel ?n . ?c wdt:P31 wd:Q5 .
      {{ ?c wdt:P106 wd:Q628099 }} UNION {{ ?c p:P286 [] }} UNION {{ [] wdt:P286 ?c }} }}''')
    if not r:
        return {}
    por = {}
    for b in r:
        por.setdefault(_v(b, "n"), set()).add(_id(_v(b, "c")))
    return {t: next(iter(por[n])) for t, n in nombres.items() if len(por.get(n, ())) == 1}


def ficha(team: str) -> dict | None:
    """Entrenador del equipo con su biografía, si Wikidata la tiene y es la misma persona (el nombre coincide)."""
    c = de(team)
    if not c or not c.get("entrenador"):
        return None
    b = bios().get(team) or {}
    if b and not (set(_norm(b.get("nombre") or "")) & set(_norm(c["entrenador"]))):
        b = {}   # la prensa ha cambiado el banquillo y Wikidata aún no: sin biografía antes que una equivocada
    # trayectoria sacada de la prensa o del club cuando Wikidata no la tiene o la tiene a medias (Paco López, 18/12/2026)
    try:
        tr = json.loads(TRAY.read_text(encoding="utf-8")).get(c["entrenador"])
    except Exception:
        tr = None
    if b.get("por_nombre"):
        # encontrado por su nombre: de Wikidata valen los datos personales, no el recorrido, que suele estar a medias
        # (Lobera solo con el Delhi Dynamos, Paco López solo con el Mestalla)
        b = {**b, "clubes": []}
    if tr and tr.get("clubes"):
        b = {**b, "nombre": b.get("nombre") or c["entrenador"], "clubes": tr["clubes"], "fuentes_tray": tr.get("fuentes", [])}
    return {**c, "bio": b}
