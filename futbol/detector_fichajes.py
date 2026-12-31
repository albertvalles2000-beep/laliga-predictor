"""Detector de fichajes en prensa (como el de bajas; aprobado con «Fichajes» el 22/12/2026).

Lee los titulares guardados de las dos ligas (`data/news.json` y `data/segunda/news.json`), se queda con los que dan un
movimiento por hecho («nuevo jugador», «ficha a», «llega cedido», «rescinde», «firma hasta»…) y descarta los de rumor
(«cerca», «negocia», «interesa», «suena»…), los de entrenadores, las renovaciones, el femenino, los filiales y los agentes.
Agrupa por persona y cuenta los medios con la regla de siempre (`fuentes.validar`).

Desde el 30/12/2026 basta con que **un** titular lo dé por hecho: los otros medios cuentan si nombran al jugador y hablan de su
salida, su llegada o su cesión sin rumor (`_APOYO`). Antes los tres tenían que usar la fórmula exacta y se escaparon seis
operaciones cerradas (Thiago Pitarch, Eder García, Akhomach, Sato, Hamache y Arvelo).

No apunta nada: propone la orden `fichajes add` con los enlaces copiados tal cual. Quien la ejecute lee antes los
artículos y pone los datos que den.
"""
from __future__ import annotations

import html
import json
import re

import pandas as pd

from . import config, fichajes, fuentes, news
from .bajas import norm

# lo que en un titular da el movimiento por hecho
_HECHO = re.compile(
    r"(?i)\bnuev[oa] (?:jugador|refuerzo)\b|(?<!mueve )\bficha (?:a|al|por)\b|\banuncia (?:el fichaje|la incorporaci[oó]n|la cesi[oó]n|la llegada)\b"
    r"|\b(?:hace oficial|oficializa|presenta) (?:el fichaje|la incorporaci[oó]n|la cesi[oó]n|la llegada|a su nuevo)\b"
    r"|\bllega cedido\b|\b(?:se marcha|se va|sale|se desvincula) cedido\b|\bcedido al\b|\brescinde\b|\bfirma (?:hasta|por)\b"
    r"|\bya es (?:del\b|de la\b|jugador\b|nuevo jugador\b)|\brepesca a\b|\brescata a\b|\bcede (?:a|al)\b|\bjugar[áa] (?:cedido|en el)\b"
    r"|\bcierra (?:la cesi[oó]n|el fichaje) de\b|\b(?:hace oficial|oficializa) la (?:salida|marcha)\b"
    r"|\boficial\b(?=.*\b(?:fichaje|traspaso|cesi[oó]n|cedido|firma|nuevo jugador|llega)\b)"
    r"|\b(?:fichaje|traspaso|cesi[oó]n|nuevo jugador)\b(?=.*\boficial\b)")
# lo que suma un medio cuando otro ya lo da por hecho: habla de su llegada o su marcha
_APOYO = re.compile(
    r"(?i)\bcesi[oó]n\b|\bcedid[oa]\b|\bcede\b|\bfich\w+|\brefuerz\w+|\brefuerza\b|\bpresenta\w*\b|\bnuevo\b|\bsalida\b|\bmarcha\b|\bdeja\b"
    r"|\bdespedida\b|\bse despide\b|\bregres\w+|\bvuelve al\b|\bllega\w*\b|\bfirm\w+|\boficial\b|\btraspas\w+|\bincorpora\w*\b|\brescinde\b")
# en la entradilla solo vale lo que no deja duda
_HECHO_SM = re.compile(r"(?i)\banuncia (?:el fichaje|la incorporaci[oó]n|la cesi[oó]n)\b")
_RUMOR = re.compile(
    r"(?i)\bcerca\b|\bnegoci\w+|\bquiere[n]?\b|\binteresa\w*\b|\bpodr[íi]a\b|\bpuede\b|\bopci[oó]n(?!(?:es)? de compra)\b|\bsuena[n]?\b"
    r"|\bbusca\w*\b|\bse abre a\b|\bacuerdo con\b.*\bpara\b|\bpretend\w+|\bobjetivo\b|\bsondea\b|\bofrece\w*\b|\brumor\w*\b"
    r"|\btrabaja(?:n)? (?:en |por )?(?:la|el|su|para)\b|\btramita\w*\b|\btr[aá]mites\b"
    r"|\bcandidato\b|\bvigila\b|\bultima\w*\b|\bplantea\b|\bsigue la pista\b|\bpendiente\b|\blista\b|¿|\bfichajes pendientes\b")
_NO = re.compile(
    r"(?i)\bentrenador\w*|\bt[eé]cnico\b|\bbanquillo\b|\bm[ií]ster\b|\brenueva\w*|\brenovaci[oó]n\b|\bampl[ií]a su contrato\b"
    r"|\bfilial\b|\bjuvenil\w*|\bCastilla\b|\bAtl[eè]tic B\b|\bagente[s]?\b|\brepresentante\b|\bdirector (?:deportivo|general)\b"
    r"|\bpresidente\b")
_CARGO = re.compile(r"(?:director(?:a)? (?:deportivo|general|t[eé]cnico)|presidente|entrenador|t[eé]cnico|m[ií]ster|agente|representante)"
                    r"(?: \w+){0,2}?,? *$", re.I)
# lo que va justo detrás de esto no es el fichado: un club o un sitio («procedente del Rennes», «un equipo de Colombia»),
# quien ficha («el primer fichaje de Corona») o quien no está («sin Dituro»)
_ANTES_NO = re.compile(r"(?:\b(?:del|al|desde el|desde la|por el|en el|con el|equipo de|club de|liga de|sin)"
                       r"|\b(?:primer|segundo|tercer)(?:o)? (?:fichaje|refuerzo) de) *$", re.I)
_MAY = "A-ZÁÉÍÓÚÜÑÇØÅŠŽĆČĐŁ"
_MIN = "a-záéíóúüñçøåšžćčđłãõâêôàèìòùäëïöß'’\\-"
_NOMBRE = re.compile(rf"\b[{_MAY}][{_MIN}]+(?:[ \u00a0]+(?:(?:de|da|do|dos|del|van|von|le|la)[ \u00a0]+)?[{_MAY}][{_MIN}]+){{0,3}}")
# palabras con mayúscula que no son de nadie
_VACIAS = set(norm(
    "el la los las un una unos unas y o de del al a en con por para su sus se ya este esta ese asi como cuando quien que "
    "oficial mercado invernal invierno verano fichaje fichajes traspaso cesion primer primera segunda tercera liga ligue serie "
    "premier bundesliga championship copa champions europa conference leer real club deportivo deportiva atletico racing sporting "
    "union sociedad stade cf fc cd ud sd rcd ad ac sc fk lunes martes miercoles jueves viernes sabado domingo enero febrero marzo "
    "abril mayo junio julio agosto septiembre octubre noviembre diciembre condiciones refuerzo nuevo jugador lateral delantero "
    "central portero centrocampista extremo mediocentro francia inglaterra italia alemania portugal espana argentina brasil "
    "barca barsa atleti betis celta dépor depor martiricos pucela submarino pimenton blanquiazul franjiverde malaguismo hoy "
    "diario mundo marca as sport abc cope ser asi quien todo nada mas otro otra ex "
    "division mestalla nou estadio rival rivales navidad cantera braulio league sports best").split())


def _limpia(t: str) -> str:
    return " ".join(html.unescape(str(t or "")).replace("\u00a0", " ").split())


def _clubes() -> set:
    out = set()
    for t, al in news.NOMBRES.items():
        for x in [t, *al]:
            out |= set(norm(x).split())
    for n in fichajes.nuestros():
        out |= set(norm(n).split())
    return out


def _entrenadores() -> set:
    """Los apellidos de los entrenadores de las dos ligas: un titular de fichajes los nombra, pero no son el fichado."""
    out = set()
    for p in (config.ROOT / "data" / "entrenadores.json", config.ROOT / "data" / "segunda" / "entrenadores.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            continue
        for x in d.values():
            n = norm((x or {}).get("entrenador") if isinstance(x, dict) else x).split()
            if n:
                out.add(n[-1])
    return out


def _de_banquillo(noticias: list) -> set:
    """Quien en estos días sale como entrenador en algún titular o entradilla (el que aún no está en `entrenadores.json`)."""
    out = set()
    for x in noticias:
        for t in (_limpia(x.get("title")), _limpia(x.get("summary"))):
            for m in _NOMBRE.finditer(t):
                if (re.search(r"(?i)(?:entrenador|t[eé]cnico|m[ií]ster)(?: argentino| uruguayo| italiano| portugu[eé]s)?,? *$", t[:m.start()])
                        or re.match(r"(?i),? (?:es (?:el )?)?(?:nuevo )?(?:entrenador|t[eé]cnico)\b", t[m.end():])):
                    out.add(norm(m.group(0)).split()[-1])
    return out


def _personas(texto: str, fuera: set) -> list[str]:
    """Los nombres propios de un texto, sin clubes, meses, medios ni cargos (el director deportivo no es el fichado)."""
    out = []
    for m in _NOMBRE.finditer(texto):
        ws = m.group(0).split()
        while ws and norm(ws[0]) in (_VACIAS | fuera):
            ws = ws[1:]
        while ws and norm(ws[-1]) in (_VACIAS | fuera):
            ws = ws[:-1]
        if not ws:
            continue
        antes = texto[:texto.index(ws[0], m.start())]      # lo que va delante del nombre
        if _CARGO.search(antes) or _ANTES_NO.search(antes):
            continue
        n = " ".join(ws)
        if len(norm(ws[-1])) >= 4 and not all(norm(w) in (_VACIAS | fuera) for w in ws):
            out.append(n)
    return out


def titulares(dias: float = 8, ahora: pd.Timestamp | None = None) -> list[dict]:
    """Los titulares de las dos ligas de los últimos `dias`."""
    ahora = ahora or pd.Timestamp.now()
    out, vistos = [], set()
    for p in (config.ROOT / "data" / "news.json", config.ROOT / "data" / "segunda" / "news.json"):
        try:
            L = json.loads(p.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            continue
        for x in L:
            f = pd.to_datetime(x.get("date"), errors="coerce")
            if pd.isna(f) or f < ahora - pd.Timedelta(days=dias) or x.get("link") in vistos:
                continue
            vistos.add(x.get("link"))
            out.append({**x, "f": f})
    return out


def hecho(titulo: str, entradilla: str = "") -> bool:
    """¿El titular da por hecho un movimiento de un jugador del primer equipo?"""
    t, s = _limpia(titulo), _limpia(entradilla)
    if _RUMOR.search(t) or _NO.search(t) or news._OTRA.search(t + " " + s) or news._ELLAS.search(s):
        return False
    return bool(_HECHO.search(t) or _HECHO_SM.search(s))


def _mismo(n: str, nombres: list[str]) -> bool:
    """¿El nombre es de la misma persona? «Eder García» sí con «Eder García» o «García»; «Aitor García» no."""
    a = norm(n).split()
    for m in nombres:
        b = norm(m).split()
        if a[-1] == b[-1] and (len(a) == 1 or len(b) == 1 or a[0] == b[0]):
            return True
    return False


def detecta(dias: float = 8, ahora: pd.Timestamp | None = None, noticias: list | None = None, con_apuntados: bool = False) -> list[dict]:
    """[{jugador, enlaces, medios, vale, explicacion, titulares, fecha, comando}], primero los que ya pasan la regla.
    `con_apuntados`: también los que ya están en `fichajes.json` (para las pruebas)."""
    N = titulares(dias, ahora) if noticias is None else [{**x, "f": pd.to_datetime(x.get("date"))} for x in noticias]
    fuera = _clubes()
    tecnicos = _entrenadores() | _de_banquillo(N)
    grupos: dict = {}
    for x in N:
        t, s = _limpia(x.get("title")), _limpia(x.get("summary"))
        if not hecho(t, s):
            continue
        # la persona: si el titular la nombra, esa; si no («ficha a un ex del Barça»), las de la entradilla
        quien = _personas(t, fuera) or _personas(s, fuera)
        for n in quien:
            if norm(n.split()[-1]) in tecnicos:
                continue
            grupos.setdefault(norm(n.split()[-1]), []).append((n, x))
    firmes = {ap: len(L) for ap, L in grupos.items()}     # el nombre se toma de quien lo da por hecho
    # los demás medios: el titular nombra a alguien ya dado por hecho y habla de su llegada o su marcha, sin rumor
    for x in N:
        t, s = _limpia(x.get("title")), _limpia(x.get("summary"))
        if not _APOYO.search(t + " " + s) or _RUMOR.search(t) or _NO.search(t) or news._OTRA.search(t + " " + s) or news._ELLAS.search(s):
            continue
        for n in _personas(t, fuera):
            ap = norm(n.split()[-1])
            if ap in grupos and all(x is not y for _, y in grupos[ap]) and _mismo(n, [m for m, _ in grupos[ap]]):
                grupos[ap].append((n, x))
    ya = {norm(w) for f in fichajes.load() for w in f["jugador"].split()[1:] or f["jugador"].split()}
    out = []
    for ap, L in grupos.items():
        if ap in ya and not con_apuntados:
            continue
        F = L[:firmes[ap]]
        nombre = max((n for n, _ in F), key=lambda n: (len(n.split()) > 1, sum(1 for m, _ in F if m == n), -len(n)))
        enl, vistos, xs = [], set(), []
        for _, x in sorted(L, key=lambda z: z[1]["f"], reverse=True):
            md = fuentes._medio(fuentes.dominio(x.get("link")) or "")
            if x.get("link") and md not in vistos:
                vistos.add(md)
                enl.append(x["link"])
                xs.append(x)
        if not enl:
            continue
        vale, por = fuentes.validar(enl)
        fecha = min(x["f"] for x in xs).strftime("%Y-%m-%d")
        cmd = (f'python -m futbol fichajes add "{nombre}" --de "<club>" --a "<club>" --tipo <traspaso|cesion|libre|fin_cesion|rescision> '
               f'--pos <POR|DEF|MED|DEL> --puesto "<puesto>" --fecha {fecha} ' + " ".join(f"--fuente {u}" for u in enl))
        out.append({"jugador": nombre, "enlaces": enl, "medios": len(vistos), "vale": vale, "explicacion": por, "fecha": fecha,
                    "titulares": [f"{x.get('source')}: {_limpia(x.get('title'))}" for x in xs[:5]], "comando": cmd})
    return sorted(out, key=lambda c: (not c["vale"], -c["medios"], c["jugador"]))


def informe(dias: float = 8) -> str:
    c = detecta(dias)
    if not c:
        return "Detector de fichajes: nada nuevo que la prensa dé por hecho en estos días."
    L = [f"Detector de fichajes: {sum(x['vale'] for x in c)} pasan la regla y {sum(not x['vale'] for x in c)} se quedan en duda."]
    for x in c:
        L.append(f"- {x['jugador']}: {'PASA' if x['vale'] else 'duda'} ({x['explicacion']})")
        L += [f"    {t}" for t in x["titulares"]]
        if x["vale"]:
            L.append(f"    {x['comando']}")
    L.append("Antes de apuntar: leer los artículos; el precio, solo si lo dice una fuente oficial.")
    return "\n".join(L)
