"""Historial de entrenadores de cada club («Sus entrenadores» en la ficha de equipo de Primera y Segunda, 20/12/2026).

Quién entrenaba y cuándo sale de Wikidata (CC0): la propiedad «entrenador» (P286) del club con sus calificadores de inicio
(P580) y fin (P582). Una sola consulta SPARQL para todos los clubes; el resultado se guarda en
`data/entrenadores_historial.json` con la fecha de consulta y solo se repite si falta un club o tiene más de 30 días.
Wikimedia frena la dirección compartida de este entorno: si responde 429 o 403 no se insiste (un reintento al cabo de un
minuto como mucho) y se sigue con lo guardado.

Los partidos salen de nuestras dos bases (Primera desde 2000, Segunda desde 2021-22), solo de liga. Cuentan los del club entre
el inicio y el fin de cada etapa, en cualquiera de las dos ligas. Las fechas con solo el año (precisión 9, o 1 de enero)
no sirven: esa etapa no sale (misma regla que `entrenador_partidos.py`). La de ahora y el entrenador anterior de esta
temporada los manda `data/entrenadores_correcciones.json` sobre Wikidata."""
from __future__ import annotations

import html
import json
import re
import time
import unicodedata
import urllib.parse
from datetime import date, datetime

import pandas as pd
import requests

from . import config
from . import nombres as N

e = html.escape
SPARQL = "https://query.wikidata.org/sparql"
OUT = config.ROOT / "data" / "entrenadores_historial.json"
HUECOS = config.ROOT / "data" / "entrenadores_historial_huecos.json"   # etapas que Wikidata no tiene bien (fechas de solo año), una por club, con su fuente
MAX_DIAS = 30
_C: dict = {}
PANEL_EQUIPOS: set | None = None   # los equipos del panel que se compila (los pone equipos.build)

# Clubes cuyo Q no está en data/entrenadores.json (Ceuta y Real Sociedad B) o está mal (Málaga: ahí figura el filial
# «Atlético Malagueño»). Se buscan en la misma consulta por la etiqueta del club en español.
POR_ETIQUETA = {
    "Ceuta": r"^(Agrupaci[oó]n Deportiva Ceuta|Asociaci[oó]n Deportiva Ceuta|AD Ceuta|Club Atl[eé]tico de Ceuta)",
    "Real Sociedad B": r"^Real Sociedad de F[uú]tbol .?[\"“]?B[\"”]?",
    "Málaga": r"^M[aá]laga Club de F[uú]tbol$",
}
# nombres de entrenadores que no salen bien de «nombre y primer apellido»
CORTOS = {
    "Salvador González Marco": "Voro", "Salvador González": "Voro", "Voro González": "Voro",
    "Marcelino García Toral": "Marcelino", "Gennaro Gattuso": "Gattuso", "Gennaro Ivan Gattuso": "Gattuso",
    "Carlos Corberán": "Corberán", "Carlos Corberán Vallet": "Corberán", "José Bordalás": "Bordalás", "José Bordalás Jiménez": "Bordalás",
    "Rubén Baraja": "Baraja", "Rubén Baraja Vegas": "Baraja", "Albert Celades": "Celades", "Albert Celades López": "Celades",
    "Javier Aguirre": "Javier Aguirre", "Javier Aguirre Onaindía": "Javier Aguirre", "Javi Gracia": "Javi Gracia",
    "Javier Gracia Carlos": "Javi Gracia", "Francisco Javier García Pimienta": "García Pimienta",
    "Diego Pablo Simeone": "Simeone", "Diego Simeone": "Simeone", "Manuel Pellegrini": "Pellegrini", "Manuel Luis Pellegrini": "Pellegrini",
    "José Luis Mendilibar": "Mendilibar", "José Luis Mendilibar Etxebarria": "Mendilibar", "Quique Sánchez Flores": "Quique Sánchez Flores",
    "Enrique Sánchez Flores": "Quique Sánchez Flores", "José Luis Oltra": "Oltra", "Julen Lopetegui": "Lopetegui",
    "Julen Lopetegui Argote": "Lopetegui", "Ernesto Valverde": "Valverde", "Ernesto Valverde Tejedor": "Valverde",
    "Zinedine Zidane": "Zidane", "Carlo Ancelotti": "Ancelotti", "Pep Guardiola": "Guardiola", "Josep Guardiola": "Guardiola",
    "Luis Enrique": "Luis Enrique", "Luis Enrique Martínez": "Luis Enrique", "Unai Emery": "Emery", "Unai Emery Etxegoien": "Emery",
    "Joan Francesc Ferrer Sicilia": "Rubi", "Joan Francesc Ferrer": "Rubi", "Francesc Vilanova i Bayó": "Tito Vilanova",
    "Carlos Augusto Soares da Costa Faria Carvalhal": "Carvalhal", "Victor Veljko Paunović Ramírez": "Paunović",
    "Francisco Javier Rodríguez Vílchez": "Francisco", "Juan Francisco Funes Arjona": "Juanfran Funes",
    "Miguel Ángel Sánchez Muñoz": "Míchel", "Luis García Plaza": "Luis García Plaza",
}
# nombres compuestos: «Luis Miguel Ramis», no «Luis Miguel»
_COMPUESTO = {"luis miguel", "joan francesc", "josep maria", "josé luis", "josé ramón", "josé ángel", "josé antonio", "josé manuel",
              "josé maría", "juan carlos", "juan antonio", "juan manuel", "juan francisco", "miguel ángel", "francisco javier", "carlos alberto"}
_PART = {"de", "del", "la", "las", "los", "da", "dos", "di", "van", "von", "el"}


def _plano(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c)).lower().strip()


def corto(nombre: str) -> str:
    """El nombre como se habla: el de las correcciones, el de la web si ya lo tiene, o nombre y primer apellido."""
    from .equipos import CONOCIDO
    n = re.sub(r"\s+", " ", (nombre or "").strip())
    if n in CORTOS:
        return CORTOS[n]
    if n in CONOCIDO:
        return CONOCIDO[n]
    t = n.split(" ")
    if len(t) <= 2:
        return n
    if " ".join(t[:2]).lower() in _COMPUESTO or t[1].lower() in ("san", "santa"):     # «Luis Miguel Ramis», «Beñat San José»
        return " ".join(t[:3])
    if t[1].lower() in _PART and len(t) >= 3:       # «Juan de la Cruz …»: no se parte el apellido
        return " ".join(t[:3] if t[2].lower() not in _PART else t[:4])
    return " ".join(t[:2])


# ------------------------------------------------------------------------------------------------------------ Wikidata
def _mapa_q() -> dict[str, str]:
    """equipo → Q de Wikidata del club, de `data/entrenadores.json` (ya hecho por `entrenadores.actualizar`)."""
    try:
        d = json.loads((config.ROOT / "data" / "entrenadores.json").read_text(encoding="utf-8"))
    except Exception:
        d = {}
    return {t: v["qid"] for t, v in d.items() if v.get("qid") and t not in POR_ETIQUETA}


def _consulta(qs: dict[str, str]) -> str:
    vals = " ".join(f"wd:{q}" for q in sorted(set(qs.values())))
    filtros = " || ".join(f'REGEX(?cl, "{r}", "i")' for r in POR_ETIQUETA.values())
    return f"""SELECT ?club ?clubLabel ?st ?coach ?coachLabel ?ini ?ip ?fin ?fp ?rolLabel ?paisLabel WHERE {{
  {{ VALUES ?club {{ {vals} }} }}
  UNION
  {{ ?club wdt:P31/wdt:P279* wd:Q476028 ; wdt:P17 wd:Q29 ; rdfs:label ?cl . FILTER(LANG(?cl) = "es" && ({filtros})) }}
  ?club p:P286 ?st . ?st ps:P286 ?coach .
  OPTIONAL {{ ?st pq:P580 ?ini . OPTIONAL {{ ?st pqv:P580/wikibase:timePrecision ?ip }} }}
  OPTIONAL {{ ?st pq:P582 ?fin . OPTIONAL {{ ?st pqv:P582/wikibase:timePrecision ?fp }} }}
  OPTIONAL {{ ?st pq:P3831 ?rol }}
  OPTIONAL {{ ?coach wdt:P27 ?pais }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "es,en". }} }}"""


def _pedir(q: str) -> tuple[list | None, str]:
    """Una consulta; con 429, 403 o 503 espera un minuto y lo intenta una vez más. Devuelve (filas | None, aviso)."""
    h = {"User-Agent": config.WIKIMEDIA_UA, "Accept": "application/sparql-results+json"}
    aviso = ""
    for i in range(2):
        try:
            r = requests.post(SPARQL, data={"query": q, "format": "json"}, headers=h, timeout=120)
            if r.status_code == 200:
                return r.json()["results"]["bindings"], ""
            aviso = f"Wikidata respondió {r.status_code}"
            if r.status_code not in (429, 403, 503):
                break
        except Exception as ex:
            aviso = f"Wikidata no respondió ({type(ex).__name__})"
        if i == 0:
            time.sleep(60)
    return None, aviso


def _v(b: dict, k: str):
    x = b.get(k)
    return x["value"] if x else None


def _fecha(v: str | None, prec: str | None) -> str | None:
    """«AAAA-MM-DD» si la fecha vale: con día, o con mes (el día 1 es de relleno). Solo año (precisión 9) o un 1 de enero
    con precisión de día (sospechoso: así se guardan los años sueltos) no valen."""
    if not v:
        return None
    try:
        p = int(prec) if prec else 11
    except ValueError:
        p = 11
    if p < 10:
        return None
    d = v[:10]
    return None if (p >= 11 and d[5:] == "01-01") else d


def actualizar(equipos: list[str] | None = None, forzar: bool = False, verbose: bool = True) -> dict:
    """Guarda en `data/entrenadores_historial.json` {«equipos»: {equipo: {q, club, etapas:[…]}}, «consultado»: fecha}.
    Solo consulta si falta un club o lo guardado tiene más de 30 días."""
    try:
        g = json.loads(OUT.read_text(encoding="utf-8"))
    except Exception:
        g = {}
    qs = _mapa_q()
    todos = sorted(set(qs) | set(POR_ETIQUETA) | set(equipos or []))
    hoy = date.today()
    try:
        viejo = (hoy - datetime.strptime(g.get("consultado", "")[:10], "%Y-%m-%d").date()).days > MAX_DIAS
    except Exception:
        viejo = True
    falta = [t for t in todos if t not in (g.get("equipos") or {}) and t in (set(qs) | set(POR_ETIQUETA))]
    if g and not forzar and not viejo and not falta:
        return g
    res, aviso = _pedir(_consulta(qs))
    if res is None:
        if verbose:
            print(f"[aviso] {aviso}: se sigue con el historial guardado ({len(g.get('equipos') or {})} clubes).")
        g["_aviso"] = aviso
        return g
    por_club: dict[str, dict] = {}
    for b in res:
        qid = _v(b, "club").rsplit("/", 1)[-1]
        c = por_club.setdefault(qid, {"club": _v(b, "clubLabel"), "est": {}})
        st = _v(b, "st")
        x = c["est"].setdefault(st, {"entrenador": _v(b, "coachLabel"), "q": _v(b, "coach").rsplit("/", 1)[-1], "ini": None, "fin": None,
                                      "ip": _v(b, "ip"), "fp": _v(b, "fp"), "paises": [], "ini_cruda": _v(b, "ini"), "fin_cruda": _v(b, "fin"), "rol": []})
        x["ini"] = x["ini"] or _fecha(_v(b, "ini"), _v(b, "ip"))
        x["fin"] = x["fin"] or _fecha(_v(b, "fin"), _v(b, "fp"))
        if _v(b, "paisLabel") and _v(b, "paisLabel") not in x["paises"]:
            x["paises"].append(_v(b, "paisLabel"))
        if _v(b, "rolLabel") and _v(b, "rolLabel") not in x["rol"]:
            x["rol"].append(_v(b, "rolLabel"))
    # equipo → club: por Q, o por la etiqueta para los que no tenían
    eq = {}
    for t, q in qs.items():
        if q in por_club:
            eq[t] = q
    for t, rx in POR_ETIQUETA.items():
        for q, c in por_club.items():
            if q not in eq.values() and re.search(rx, c["club"] or "", re.I):
                eq[t] = q
                break
    out = {}
    for t, q in eq.items():
        c = por_club[q]
        et = []
        for x in c["est"].values():
            et.append({"entrenador": x["entrenador"], "q": x["q"], "ini": x["ini"], "fin": x["fin"],
                       "ini_mes": bool(x["ini"] and str(x["ip"]) == "10"), "fin_mes": bool(x["fin"] and str(x["fp"]) == "10"), "paises": x["paises"], "ini_cruda": x["ini_cruda"][:10] if x["ini_cruda"] else None,
                       "fin_cruda": x["fin_cruda"][:10] if x["fin_cruda"] else None, "rol": x["rol"]})
        et.sort(key=lambda z: (z["ini"] or "", z["fin"] or "9999"))
        out[t] = {"q": q, "club": c["club"], "etapas": et}
    g = {"consultado": hoy.isoformat(), "equipos": {**(g.get("equipos") or {}), **out}}
    OUT.write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
    if verbose:
        print(f"Historial de entrenadores: {len(out)} clubes de {len(todos)}.")
    return g


# ------------------------------------------------------------------------------------------------------ las etapas
def _toks(s: str) -> set[str]:
    return {t for t in re.split(r"[^a-z]+", _plano(s)) if len(t) >= 3}


def _misma_persona(a: str, b: str) -> bool:
    ta, tb = _toks(a), _toks(b)
    ult = lambda x: (_plano(x).split() or [""])[-1]
    return bool(ta and tb) and (ta <= tb or tb <= ta or (len(ta & tb) >= 2 and ult(a) == ult(b)))   # «Quique» y «Enrique» Sánchez Flores sí; Luis García Plaza y Luis García Fernández no


def _ts(s: str | None) -> pd.Timestamp | None:
    try:
        return pd.Timestamp(s) if s else None
    except Exception:
        return None


# Interinos que Wikidata no marca como tales (pedido por el usuario el 20/12/2026): por Q del entrenador.
# Voro (Salvador González Marco) siempre fue interino en el Valencia.
INTERINOS_Q = {"Q460497"}


def _interino(x: dict) -> bool:
    return x.get("q") in INTERINOS_Q or any(re.search(r"interin|caretaker", r, re.I) for r in x.get("rol") or [])


def _paises_bio(team: str) -> list:
    """Países del entrenador de ahora según su biografía (para el recién llegado que Wikidata aún no tiene en el club)."""
    try:
        from . import entrenadores
        return list(((entrenadores.ficha(team) or {}).get("bio") or {}).get("paises") or [])
    except Exception:
        return []


def _etapas_equipo(team: str) -> list[dict]:
    """Las etapas de `team` con fechas buenas, cortadas una detrás de otra y con lo de esta temporada de las correcciones
    encima. Cada una: {nom, q, ini, fin (None = hoy), ahora, interino, ini_mes, fin_mes}. Sin partidos todavía."""
    from . import entrenadores
    from .equipos import _llegada
    h = (_hist().get("equipos") or {}).get(team) or {}
    W = [{**x, "ini": _ts(x.get("ini")), "fin": _ts(x.get("fin"))} for x in h.get("etapas", []) if x.get("ini")]
    d = entrenadores.cargar().get(team) or {}
    C = d.get("entrenador")
    ahora = None
    if C:
        desde, prec = _llegada(team, C, d.get("desde"))
        mismos = [x for x in W if _misma_persona(x["entrenador"], C)]
        ini = desde if (desde is not None and prec in ("dia", "mes")) else None
        if ini is None:                  # sin día ni mes con fuente: la etapa abierta de Wikidata, si es él
            ab = [x for x in mismos if x["fin"] is None]
            ini = ab[-1]["ini"] if ab else None
        if ini is not None:
            q = next((x["q"] for x in mismos), None)
            ahora = {"entrenador": C, "q": q, "ini": ini, "fin": None, "rol": ["interino"] if d.get("interino") else [],
                     "ini_mes": prec == "mes", "fin_mes": False, "ahora": True,
                     "paises": next((x.get("paises") for x in mismos if x.get("paises")), None) or _paises_bio(team)}
            # lo de Wikidata sobre él, o sobre quien venga después, lo sustituye lo nuestro
            W = [x for x in W if not _misma_persona(x["entrenador"], C) and x["ini"] < ini]
            if d.get("antes") and d.get("antes_hasta"):
                ah = _ts(d["antes_hasta"])
                prev = [x for x in W if _misma_persona(x["entrenador"], d["antes"]) and x["ini"] <= ah]
                if prev:
                    prev[-1]["fin"] = ah if prev[-1]["fin"] is None else min(prev[-1]["fin"], ah)
                    prev[-1]["fijo"] = True
        else:
            W = [x for x in W if x["fin"] is not None]   # no sabemos desde cuándo está el de ahora: lo abierto de Wikidata no vale
    # etapas anteriores que solo están en la corrección (`previas`: el interino de antes del entrenador nuevo, 20/12/2026):
    # lo de Wikidata sobre esa misma persona que se solape con ellas se quita
    try:      # lo que Wikidata guarda solo con el año (Valverde, 2022-2026) y encaja entre dos etapas con fecha exacta (20/12/2026)
        huecos = (json.loads(HUECOS.read_text(encoding="utf-8")).get(team)) or []
    except Exception:
        huecos = []
    for pv in list(d.get("previas") or []) + huecos:
        a_, b_ = _ts(pv.get("ini")), _ts(pv.get("fin"))
        if a_ is None or not pv.get("entrenador"):
            continue
        W = [x for x in W if not (_misma_persona(x["entrenador"], pv["entrenador"])
                                  and x["ini"] <= (b_ if b_ is not None else pd.Timestamp.max)
                                  and (x["fin"] is None or x["fin"] >= a_))]
        W.append({"entrenador": pv["entrenador"], "q": next((x.get("q") for x in (_hist().get("equipos") or {}).get(team, {}).get("etapas", [])
                                                           if _misma_persona(x["entrenador"], pv["entrenador"])), None),
                  "ini": a_, "fin": b_, "rol": ["interino"] if pv.get("interino") else [], "ini_mes": bool(pv.get("ini_mes")), "fin_mes": bool(pv.get("fin_mes")),
                  "fijo": True, "paises": []})
    if ahora:
        W.append(ahora)
    W.sort(key=lambda x: (x["ini"], x["fin"] if x["fin"] is not None else pd.Timestamp.max))
    for i, x in enumerate(W):
        sig = next((y for y in W[i + 1:] if y["ini"] > x["ini"]), None)
        if sig is not None:
            corte = sig["ini"] - pd.Timedelta(days=1)
            if x["fin"] is None or x["fin"] > corte:
                if not x.get("fijo") or x["fin"] is None:
                    x["fin"], x["fin_mes"] = corte, False
        if x["fin"] is not None and x["fin"] < x["ini"]:
            x["fin"] = x["ini"]
    return W


def _hist() -> dict:
    if "h" not in _C:
        try:
            _C["h"] = json.loads(OUT.read_text(encoding="utf-8"))
        except Exception:
            _C["h"] = {}
    return _C["h"]


def etapas(team: str) -> list[dict]:
    """Las etapas de `team` con sus partidos de liga (Primera desde 2000, Segunda desde 2021-22), de la más reciente a la más antigua.
    Una etapa sin partidos en nuestros datos no sale."""
    from . import entrenador_partidos as EP
    from .equipos import nombre_entrenador
    if ("e", team) in _C:
        return _C[("e", team)]
    out = []
    for x in _etapas_equipo(team):
        a, b = x["ini"], x["fin"]
        filas, parcial = [], None
        for cod, _lg, _ in EP._LIGAS:
            ns = EP._nombres_club(team, cod)
            df = EP._base(cod) if ns else None
            if df is None or df.empty:
                continue
            sel = df[df.home.isin(ns) | df.away.isin(ns)]
            sel = sel[sel.date >= a]
            if b is not None:
                sel = sel[(sel.date < b) if (x["fin_mes"] and b.day == 1) else (sel.date <= b)]
            for r in sel.itertuples():
                casa = r.home in ns
                filas.append([r.fthg if casa else r.ftag, r.ftag if casa else r.fthg, r.date, r.season])
        if not filas and not x.get("ahora"):
            continue            # sin partidos no sale, salvo el de ahora (el recién llegado que aún no ha debutado, 20/12/2026)
        # ¿están todos sus partidos? Un hueco largo antes del primero que tenemos (la etapa empezó antes de nuestros datos, o el club
        # jugaba en otra categoría) o a mitad de la etapa deja la cuenta corta: se dice desde cuándo vale
        filas.sort(key=lambda f: f[2])
        prev = a
        for f in filas:
            if (f[2] - prev).days > (100 if prev is a else 130):
                parcial = f[3]
            prev = f[2]
        g = sum(f[0] > f[1] for f in filas); em = sum(f[0] == f[1] for f in filas); n = len(filas)
        out.append({**x, "nom": nombre_entrenador(x["entrenador"]) if x.get("ahora") else corto(x["entrenador"]), "n": n, "g": int(g), "e": int(em), "p": int(n - g - em), "pts": int(3 * g + em),
                    "gf": int(sum(f[0] for f in filas)), "gc": int(sum(f[1] for f in filas)), "parcial": parcial,
                    "interino": bool(x.get("ahora") and "interino" in (x.get("rol") or [])) or _interino(x)})
    out.sort(key=lambda z: (z["ini"], z["fin"] if z["fin"] is not None else pd.Timestamp.max), reverse=True)
    # Wikidata no lo tiene todo: si entre una etapa y la anterior el club jugó más de tres partidos de liga sin entrenador
    # apuntado, lo anterior queda cortado por el hueco (no se dice «desde 2004» con nueve años sin nadie en medio)
    fechas = pd.concat([d[d.home.isin(EP._nombres_club(team, c)) | d.away.isin(EP._nombres_club(team, c))].date
                        for c, _l, _ in EP._LIGAS for d in [EP._base(c)]]) if out else pd.Series(dtype="datetime64[ns]")
    for i in range(len(out) - 1):
        nuevo, viejo = out[i], out[i + 1]
        if viejo["fin"] is None:
            continue
        if int(((fechas > viejo["fin"]) & (fechas < nuevo["ini"])).sum()) > 3:
            out = out[:i + 1]
            break
    _C[("e", team)] = out
    return out


def entrenador_en(team: str, fecha) -> dict | None:
    """Quién entrenaba a `team` el día `fecha` (partidos jugados, 20/12/2026): {nom, ahora} con el nombre como se habla y si es el
    de ahora (el único con ficha). `None` si no se sabe con día: sin etapa que lo cubra o con el día en el mes de un cambio que
    Wikidata solo da por mes. Quien llama se queda entonces con el de ahora."""
    from .equipos import nombre_entrenador
    k = ("ee", team)
    if k not in _C:
        try:
            _C[k] = _etapas_equipo(team)
        except Exception:
            _C[k] = []
    t = _ts(str(fecha)[:10])
    if t is None:
        return None
    for x in _C[k]:
        fin = x["fin"] if x["fin"] is not None else pd.Timestamp.max
        if not (x["ini"] <= t <= fin):
            continue
        if (x.get("ini_mes") and (t.year, t.month) == (x["ini"].year, x["ini"].month)) or \
           (x.get("fin_mes") and x["fin"] is not None and (t.year, t.month) == (x["fin"].year, x["fin"].month)):
            return None
        ah = bool(x.get("ahora"))
        return {"nom": nombre_entrenador(x["entrenador"]) if ah else corto(x["entrenador"]), "ahora": ah}
    return None


# ---------------------------------------------------------------------------------------------------------- el bloque
MES = ["ene.", "feb.", "mar.", "abr.", "may.", "jun.", "jul.", "ago.", "sept.", "oct.", "nov.", "dic."]
_NUM = ["", "Un", "Dos", "Tres", "Cuatro", "Cinco", "Seis", "Siete", "Ocho", "Nueve", "Diez", "Once", "Doce", "Trece", "Catorce", "Quince"]


def _f(v: float) -> str:
    return f"{v:.2f}".replace(".", ",")


def _mes(t: pd.Timestamp) -> str:
    return f"{MES[t.month - 1]} {t.year}"


def _periodo(x: dict) -> str:
    a = _mes(x["ini"])
    if x["fin"] is None:
        return f"{a} – hoy"
    b = _mes(x["fin"])
    return a if a == b else f"{a} – {b}"


def _temporada(t: pd.Timestamp) -> int:
    return t.year if t.month >= 7 else t.year - 1


def _enlaces(team: str) -> dict[str, str]:
    """Nombre → ancla de la ficha de entrenador, para los que tienen ficha en este panel (los de ahora de cada equipo)."""
    from . import entrenadores
    from .equipos import ent_id
    k = ("lk",)
    if k not in _C:
        _C[k] = [(v["entrenador"], ent_id(t), t) for t, v in entrenadores.cargar().items() if v.get("entrenador")]
    return _C[k]


def _ancla(nombre: str, team: str, ahora: bool) -> str | None:
    from .equipos import ent_id
    if ahora:
        return ent_id(team)
    # solo los equipos de este panel: los de Segunda no tienen ficha en el de Primera (y al revés)
    cand = {a for n, a, t in _enlaces(team) if (PANEL_EQUIPOS is None or t in PANEL_EQUIPOS) and _misma_persona(n, nombre)}
    return next(iter(cand)) if len(cand) == 1 else None


def frase_html(frase: str, es: list[dict], team: str) -> str:
    """La frase escapada con cada entrenador que tiene ficha en este panel como enlace (21/12/2026: «Luis García Plaza» no se pulsaba).
    Los de antes que ya no entrenan en Primera ni en Segunda no tienen ficha: quedan como texto."""
    import re
    t = e(frase)
    for x in sorted(es, key=lambda x: -len(x["nom"])):
        an = _ancla(x["entrenador"], team, bool(x.get("ahora")))
        nom = e(x["nom"])
        if not an or nom not in t:
            continue
        trozos = re.split(r"(<a .*?</a>)", t)
        for i in range(0, len(trozos), 2):
            if nom in trozos[i]:
                trozos[i] = trozos[i].replace(nom, f"<a class='en-a' href='#{an}'>{nom}</a>", 1)
                break
        t = "".join(trozos)
    return t


def resumen(es: list[dict]) -> str:
    """La frase de la vista: cuántos, desde cuándo, cuántos interinos, el mejor por puntos y el de ahora."""
    ps = {}
    for x in es:
        ps.setdefault(x["q"] or _plano(x["nom"]), []).append(x)
    n = len(ps)
    desde = min(x["ini"].year for x in es)
    inte = sum(any(x["interino"] for x in v) for v in ps.values())
    s = ((f"{_NUM[n]} entrenadores" if n <= 15 else f"{n} entrenadores") if n > 1 else "Un solo entrenador") + f" desde {desde}"
    s += (f", {N.letra9(str(inte))} de ellos interinos" if inte > 1 else ", uno de ellos interino" if inte == 1 else "") + "."
    elig = [x for x in es if x["n"] >= 10]
    mejor = max(elig, key=lambda x: (x["pts"] / x["n"], x["n"])) if elig else None
    ya = next((x for x in es if x.get("ahora")), None)
    if ya is not None and not ya["n"]:
        if mejor is not None:
            s += f" El que más puntos sacó por partido, {mejor['nom']} ({_f(mejor['pts'] / mejor['n'])}); el de ahora, {ya['nom']}, aún no ha debutado."
        else:
            s += f" El de ahora, {ya['nom']}, aún no ha debutado."
        return s
    if mejor is not None and ya is not None and mejor is ya:
        s += f" El que más puntos sacó por partido es el de ahora, {ya['nom']} ({_f(ya['pts'] / ya['n'])})."
    else:
        if mejor is not None:
            s += f" El que más puntos sacó por partido, {mejor['nom']} ({_f(mejor['pts'] / mejor['n'])})"
            s += ";" if ya is not None else "."
        if ya is not None:
            s += (f" el de ahora, {ya['nom']}, lleva {_f(ya['pts'] / ya['n'])}." if mejor is not None
                  else f" El de ahora, {ya['nom']}, lleva {_f(ya['pts'] / ya['n'])} puntos por partido.")
    return s


def _fila(x: dict, team: str, i: int) -> str:
    nom = e(x["nom"])
    an = _ancla(x["entrenador"], team, bool(x.get("ahora")))
    nombre = f"<a class='en-a' href='#{an}'><b>{nom}</b></a>" if an else f"<b>{nom}</b>"
    from . import banderas as _bd
    pais = next((p for p in x.get("paises") or [] if _bd.codigo(p)), None)
    bf = _bd.html(pais).replace("<i ", f"<i title='{e(pais)}' ", 1) if pais else ""
    nombre = f"<span class='ho-nm'>{bf}{nombre}</span>" if bf else nombre
    tag = ("<em class='ho-g now'>Ahora</em>" if x.get("ahora") else "") + ("<em class='ho-g int'>Interino</em>" if x["interino"] else "")
    fin = x["fin"] or pd.Timestamp.today()
    sub = _periodo(x) + (f" · solo desde {x['parcial']}" if x["parcial"] else "")
    p = x["pts"] / x["n"] if x["n"] else 0
    if not x["n"]:      # el recién llegado, aún sin partidos con nosotros
        return (f"<div class='ho-r ho-now' data-i='{x['ini']:%Y%m%d}' data-p='0' data-n='0' data-t='{_temporada(fin)}' data-x='0' style='--i:{min(i, 12)}'>"
                f"<div class='ho-n'>{nombre}{tag}<small>{e(sub)}</small></div>"
                f"<div class='ho-c ho-0'><span class='ho-pj'><b>0</b><small>partidos</small></span><span class='ho-sd'>Aún no ha debutado</span></div></div>")
    return (f"<div class='ho-r{' ho-now' if x.get('ahora') else ''}' data-i='{x['ini']:%Y%m%d}' data-p='{round(p * 100)}' data-n='{x['n']}' "
            f"data-t='{_temporada(fin)}' data-x='{int(x['interino'])}' style='--i:{min(i, 12)}'>"
            f"<div class='ho-n'>{nombre}{tag}<small>{e(sub)}</small></div>"
            f"<div class='ho-c'><span class='ho-pj'><b>{x['n']}</b><small>partidos</small></span>"
            f"<span class='ho-v'><b class='cV'>{x['g']}</b> V · <b class='cE'>{x['e']}</b> E · <b class='cD'>{x['p']}</b> D</span>"
            f"<span class='ho-pp'><b>{_f(p)}</b><i><u style='width:{min(100, round(p / 3 * 100))}%'></u></i><small>pts/partido</small></span>"
            f"<span class='ho-go'><b>{x['gf']}-{x['gc']}</b><small>goles</small></span></div></div>")


def bloque_html(team: str, matches: pd.DataFrame) -> str:
    """«Sus entrenadores»: una frase y, plegado, el listado filtrable. Sin al menos dos etapas con partidos no sale nada."""
    from . import report as R
    from . import tema
    es = etapas(team)
    if len(es) == 1 and es[0]["n"] >= 100 and es[0]["fin"] is None:
        # un solo entrenador con muchos partidos (el Betis de Pellegrini): Wikidata no trae fechas de los de antes, pero «solo ha tenido
        # uno desde 2020» es cierto. Sin listado ni filtros: su fila, a la vista (20/12/2026)
        x = es[0]
        frase = f"Un solo entrenador desde {x['ini'].year}, {x['nom']}, con {_f(x['pts'] / x['n'])} puntos por partido en {x['n']} partidos de liga."
        return R._cap("", "Sus entrenadores", f"<div class='ho-w'><p class='pl-res'>{frase_html(frase, es, team)}</p><div class='ho-b ho-uno'><div class='ho-l'>{_fila(x, team, 0)}</div></div></div>", "ho-s")
    if len(es) < 2:
        return ""
    cur = _temporada(pd.Timestamp.today())
    try:
        s = str(matches.season.max())
        cur = int(s[:4])
    except Exception:
        pass
    personas = len({x["q"] or _plano(x["nom"]) for x in es})
    hay_int = any(x["interino"] for x in es)
    seg = lambda cl, lab, ops: (f"<div class='ho-seg' role='group' aria-label='{lab}' data-k='{cl}'>"
                                + "".join(f"<button type='button' data-v='{v}' aria-pressed='{'true' if on else 'false'}'>{e(t)}</button>" for v, t, on in ops) + "</div>")
    filtros = ("<div class='ho-f'>"
               + seg("pe", "Periodo", [("5", "Últimas 5 temporadas", 0), ("10", "Últimas 10", 1), ("0", "Todas", 0)])
               + seg("or", "Ordenar", [("i", "Más recientes", 1), ("p", "Más puntos por partido", 0), ("n", "Más partidos", 0)])
               + ("<label class='ho-ck'><input type='checkbox' class='ho-si'><span>Sin interinos</span></label>" if hay_int else "") + "</div>")
    filas = "".join(_fila(x, team, i) for i, x in enumerate(es))
    cuerpo = (f"<div class='ho-b' data-cur='{cur}'>{filtros}<div class='ho-l'>{filas}</div>"
              "<p class='ho-vac' hidden>Ningún entrenador con estos filtros.</p>"
              "<p class='note'>Solo partidos de liga: Primera desde el año 2000 y Segunda desde la temporada 2021-22.</p></div>")
    boton = N.letra9(f"Ver sus {personas} entrenadores")
    pl = tema.pleg(boton, cuerpo, frase_html(resumen(es), es, team), "ho-dd")
    return R._cap("", "Sus entrenadores", f"<div class='ho-w'>{pl}</div>", "ho-s")


# ---------------------------------------------------------------------------------------------------- estilos y script
CSS = """
.ho-go b { white-space: nowrap; }
.ho-w p.pl-res { text-align: justify; line-height: 1.5; margin: 0 0 4px; }
.ho-dd .ho-b { padding-top: 2px; }
.ho-f { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 18px; margin-bottom: 8px; }
.ho-seg { display: flex; flex-wrap: wrap; gap: 4px; max-width: 100%; }
.ho-seg button { flex: none; border: 0; border-radius: 0; background: transparent; color: #12263a; min-height: 40px; padding: 0 14px; white-space: nowrap; cursor: pointer;
  font: 700 12.5px var(--display, sans-serif); text-transform: uppercase; letter-spacing: .05em; transition: background-color .15s; }
.ho-seg button:hover { background: #eef2f6; }
.ho-seg button[aria-pressed="true"] { background: #12263a; color: #fff; box-shadow: inset 0 -3px 0 #f0b23e; }
.ho-ck { display: inline-flex; align-items: center; gap: 8px; min-height: 44px; padding: 0 4px; cursor: pointer; font: 700 12.5px var(--display, sans-serif); text-transform: uppercase; letter-spacing: .05em; color: #12263a; }
.ho-ck input { width: 20px; height: 20px; accent-color: #12263a; margin: 0; cursor: pointer; }
.ho-r { display: grid; grid-template-columns: minmax(0, 1.5fr) minmax(0, 2.5fr); gap: 14px; align-items: center; padding: 11px 0 11px 10px; border-top: 1px solid var(--line, #e3e9ef); }
.ho-r[hidden] { display: none; }
.ho-now { background: linear-gradient(90deg, rgba(240,178,62,.14), transparent 70%); box-shadow: inset 3px 0 0 #f0b23e; }
.ho-n { min-width: 0; } .ho-nm { display: inline-flex; align-items: center; gap: 7px; max-width: 100%; } .ho-nm .bdr { --h: 14px; } .ho-n a.en-a { font-size: 15.5px; } .ho-n b { color: #12263a; font-weight: 700; font-size: 15.5px; }
.ho-n small, .ho-c small { display: block; font: 500 12px var(--display, sans-serif); color: var(--muted, #5a6673); }
.ho-g { font: 700 10px var(--display, sans-serif); font-style: normal; text-transform: uppercase; letter-spacing: .08em; padding: 2px 6px; margin-left: 7px; vertical-align: 2px; white-space: nowrap; }
.ho-g.now { background: #f0b23e; color: #12263a; } .ho-g.int { background: #e8edf2; color: #12263a; }
.ho-c { display: grid; grid-template-columns: 64px minmax(0, 1.3fr) minmax(0, 1.2fr) 64px; gap: 12px; align-items: center; }
.ho-c b { font: 400 22px/1 var(--titular, "Anton", sans-serif); color: #12263a; font-variant-numeric: tabular-nums; }
.ho-v { font: 700 13px var(--display, sans-serif); color: var(--muted, #5a6673); white-space: nowrap; } .ho-v b { font-size: 20px; }
.ho-v b.cV { color: #2e7d4f; } .ho-v b.cE { color: #5d6975; } .ho-v b.cD { color: #b3362b; }
.ho-pp { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 2px 10px; align-items: center; } .ho-pp small { grid-column: 1 / -1; }
.ho-pp i { display: block; height: 6px; background: #eef1f4; } .ho-pp u { display: block; height: 100%; background: #12263a; text-decoration: none; }
.ho-c.ho-0 { grid-template-columns: 64px minmax(0, 1fr); } .ho-sd { font: 700 13px var(--display, sans-serif); color: var(--muted, #5a6673); }
.ho-vac { margin: 10px 0 0; color: var(--muted, #5a6673); font: 600 14px var(--display, sans-serif); }
details.ho-dd[open] .ho-r { animation: ho-in .3s ease backwards; animation-delay: calc(var(--i, 0) * 28ms); }
@keyframes ho-in { from { opacity: 0; transform: translateY(6px); } }
@media (max-width: 700px) {
  .ho-seg button { min-height: 44px; padding: 0 12px; }
  .ho-r { grid-template-columns: minmax(0, 1fr); gap: 6px; padding: 10px 0 10px 8px; }
  .ho-c { grid-template-columns: auto auto minmax(0, 1fr) auto; gap: 10px; align-items: end; }
  .ho-c b { font-size: 18px; } .ho-v b { font-size: 16px; } .ho-v { font-size: 11.5px; } .ho-c small { font-size: 10.5px; }
  .ho-pp { grid-template-columns: auto minmax(20px, 1fr); }
}
@media (prefers-reduced-motion: reduce) { details.ho-dd[open] .ho-r { animation: none; } .ho-seg button { transition: none; } }
"""

JS = r"""(() => {
  if (window.HoEnt) return; window.HoEnt = 1;
  const aplica = b => {
    const L = b.querySelector(".ho-l"), S = b._s || (b._s = { pe: 10, or: "i", si: 0 });
    const R = b._r || (b._r = Array.from(L.children));
    const cur = +b.dataset.cur, k = { i: "i", p: "p", n: "n" }[S.or];
    R.sort((x, y) => (y.dataset[k] - x.dataset[k]) || (y.dataset.i - x.dataset.i));
    let n = 0;
    R.forEach(r => {
      const ok = (!S.pe || +r.dataset.t >= cur - S.pe + 1) && !(S.si && r.dataset.x === "1");
      r.hidden = !ok; if (ok) n++; L.appendChild(r);
    });
    b.querySelector(".ho-vac").hidden = n > 0;
  };
  document.addEventListener("click", ev => {
    const t = ev.target.closest && ev.target.closest(".ho-seg button"); if (!t) return;
    const g = t.parentNode, b = g.closest(".ho-b"); if (!b) return;
    const S = b._s || (b._s = { pe: 10, or: "i", si: 0 });
    Array.from(g.children).forEach(x => x.setAttribute("aria-pressed", x === t ? "true" : "false"));
    S[g.dataset.k] = g.dataset.k === "pe" ? +t.dataset.v : t.dataset.v;
    aplica(b);
  });
  document.addEventListener("change", ev => {
    const t = ev.target; if (!t.classList || !t.classList.contains("ho-si")) return;
    const b = t.closest(".ho-b"); if (!b) return;
    (b._s || (b._s = { pe: 10, or: "i", si: 0 })).si = t.checked ? 1 : 0; aplica(b);
  });
  document.addEventListener("toggle", ev => {
    const d = ev.target; if (d.classList && d.classList.contains("ho-dd") && d.open) { const b = d.querySelector(".ho-b"); if (b && !b._r) aplica(b); }
  }, true);
})();"""


def recursos() -> str:
    """Estilos y script de «Sus entrenadores» (una vez por página, con el resto de recursos de Equipos)."""
    return f"<style id='ho-css'>{CSS}</style><script>{JS}</script>"
