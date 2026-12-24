"""Lista oficial de la quiniela y sus resultados, jornada a jornada.

La web de Loterías y Apuestas del Estado bloquea el acceso automatizado, así que se lee de una web pública que
reproduce el boleto oficial y el escrutinio (combinacionganadora.com), con un User-Agent identificado y una sola
petición por actualización. Si un día no responde, el panel sigue con lo guardado.
"""
from __future__ import annotations

import html
import json
import re
import urllib.request

from . import config

URL = "https://www.combinacionganadora.com/quiniela/resultados/"
OUT = config.ROOT / "data" / "quiniela_oficial.json"
MESES = {m: i for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                                      "septiembre", "octubre", "noviembre", "diciembre"], 1)}
ALIAS = {"Racing De Santander": "Racing", "Racing de Santander": "Racing", "Sporting de Gijón": "Sporting Gijón", "Betis": "Real Betis",
         "Celta": "Celta de Vigo", "Athletic": "Athletic Club", "Ath. Bilbao": "Athletic Club", "At. Madrid": "Atlético de Madrid",
         "R. Sociedad": "Real Sociedad", "R. Madrid": "Real Madrid", "R. Oviedo": "Real Oviedo", "Oviedo": "Real Oviedo",
         "Deportivo de La Coruña": "Deportivo", "Dep. Coruña": "Deportivo", "Valladolid": "Valladolid", "Rayo": "Rayo Vallecano",
         "Athletic de Bilbao": "Athletic Club", "FC Andorra": "Andorra", "CD. Castellón": "Castellón", "Cd. Castellón": "Castellón",
         "UD Las Palmas": "Las Palmas", "CD Tenerife": "Tenerife", "Sporting": "Sporting Gijón"}


def _lines(text: str) -> list[str]:
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", text, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", "\n", t))
    return [l.strip() for l in t.splitlines() if l.strip()]


def _team(name: str) -> str:
    """Solo se normalizan los equipos de Primera y Segunda con nombre inequívoco; el resto (selecciones,
    europeos, femeninos) se deja tal cual."""
    from . import crests
    if name in ALIAS:
        return ALIAS[name]
    return name if name in crests.load() else name


def parse(text: str) -> list[dict]:
    L = _lines(text)
    out, i = [], 0
    date_re = re.compile(r"^(Lunes|Martes|Miércoles|Jueves|Viernes|Sábado|Domingo), (\d{1,2}) (\w+) (\d{4})$")
    while i < len(L):
        m = date_re.match(L[i])
        if not m:
            i += 1
            continue
        fecha = f"{int(m.group(4)):04d}-{MESES.get(m.group(3).lower(), 0):02d}-{int(m.group(2)):02d}"
        j, partidos = i + 1, []
        while j < len(L) and len(partidos) < 15 and not date_re.match(L[j]):
            if L[j].isdigit() and int(L[j]) == len(partidos) + 1 and j + 3 < len(L) and L[j + 2] == "-":
                loc, vis = L[j + 1], L[j + 3]
                gl = gv = None
                k = j + 4
                if k + 1 < len(L) and re.fullmatch(r"\d+", L[k]) and re.fullmatch(r"-\d+", L[k + 1]):
                    gl, gv = int(L[k]), int(L[k + 1][1:])
                    k += 2
                fin = k < len(L) and L[k].startswith("Fin")
                partidos.append({"n": len(partidos) + 1, "local": _team(loc), "visitante": _team(vis),
                                 "goles": [gl, gv] if gl is not None else None, "final": bool(fin)})
                j = k
            else:
                j += 1
        if len(partidos) == 15:
            out.append({"fecha": fecha, "partidos": partidos})
        i = j
    return out


def fetch(verbose: bool = True) -> list[dict]:
    """Descarga y guarda las jornadas (se fusionan con las ya guardadas). Se leen tres páginas: el listado de
    resultados, la portada de la quiniela (trae la jornada en curso aunque no esté acabada) y la página del
    último domingo, por si el listado aún no la incluye."""
    import datetime as _dt
    saved = load()
    today = _dt.date.today()
    sunday = today - _dt.timedelta(days=(today.weekday() + 1) % 7)
    urls = [URL, "https://www.combinacionganadora.com/quiniela/", f"{URL}{sunday:%Y-%m-%d}/"]
    new, errs, vistas = [], [], set()
    ua = {"User-Agent": "LaboratorioLaLiga/1.0 (proyecto independiente de analisis de futbol; consultas por lotes)"}
    n_base, i = len(urls), 0
    while i < len(urls):
        u = urls[i]; i += 1
        try:
            page = urllib.request.urlopen(urllib.request.Request(u, headers=ua), timeout=30).read().decode("utf-8", "replace")
            new += parse(page)
            if i <= n_base:   # solo desde las páginas base; las de cada fecha no se siguen
                vistas |= set(re.findall(r"/quiniela/resultados/(\d{4}-\d{2}-\d{2})/", page))
        except Exception as ex:
            errs.append(f"{u}: {ex}")
        if i == n_base:
            # el selector de fechas ya trae la próxima jornada (la del domingo mientras se juega la del miércoles). Se leen
            # las de la última semana que falten y solo la PRÓXIMA por jugar: más adelante la página trae cruces de relleno.
            # La próxima se elige entre TODAS las fechas, guardadas o no, y se vuelve a leer siempre: el 4/12 la del 6 ya
            # estaba guardada, «la próxima sin guardar» resultó ser la del 9 y se guardó con cruces de relleno
            # («Roma Femenino – Sporting Gijón», «Real Sociedad – 1»), que luego nunca se volvían a leer.
            recientes = sorted(f for f in vistas if _dt.date.fromisoformat(f) >= today - _dt.timedelta(days=7))
            pasadas = [f for f in recientes if _dt.date.fromisoformat(f) < today and f not in saved]
            futuras = [f for f in recientes if _dt.date.fromisoformat(f) >= today][:1]
            urls += [f"{URL}{f}/" for f in pasadas + futuras if f"{URL}{f}/" not in urls]
    if not new:
        if verbose:
            print(f"[quiniela] no se pudo leer la lista oficial: {errs}")
        return sorted(saved.values(), key=lambda j: j["fecha"])
    # fuera las jornadas sin cruces de verdad (la página pone «?» mientras no se conocen)
    new = [j for j in new if j.get("partidos") and not any("?" in (x["local"] + x["visitante"]) for x in j["partidos"])
           and not _relleno(j["partidos"])]
    from zoneinfo import ZoneInfo
    ahora = _dt.datetime.now(ZoneInfo("Europe/Madrid")).strftime("%H:%M")
    for j in new:
        old = saved.get(j["fecha"])
        # no perder resultados ya guardados si una página trae la jornada con menos datos
        if old and sum(1 for x in old["partidos"] if x.get("goles")) > sum(1 for x in j["partidos"] if x.get("goles")):
            continue
        # hora de Madrid de esta lectura: el marcador «en juego» es una foto fija y se enseña a qué hora se tomó
        for x in j["partidos"]:
            if x.get("goles") and not x.get("final"):
                x["visto"] = ahora
            else:
                x.pop("visto", None)
        _femenino_suelto(j["partidos"])
        saved[j["fecha"]] = j
    # la hora solo sirve mientras se juega: con 3 días o más (el «viejo» de report_quiniela.py) la jornada está terminada aunque
    # la fuente no la marque, y sin quitarla el fichero cambiaba en cada lectura
    for j in saved.values():
        if (today - _dt.date.fromisoformat(j["fecha"])).days >= 3:
            for x in j["partidos"]:
                x.pop("visto", None)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(saved, ensure_ascii=False, indent=1))
    if verbose:
        print(f"[quiniela] {len(new)} jornadas leídas ({len(saved)} guardadas)")
    return sorted(saved.values(), key=lambda j: j["fecha"])


def _relleno(partidos: list[dict]) -> bool:
    """Cruces de relleno de una jornada sin publicar: un equipo repetido o un «equipo» que es un número."""
    eq = [x[k] for x in partidos for k in ("local", "visitante")]
    return len(set(eq)) < len(eq) or any(str(t).strip().isdigit() for t in eq)


# Clubes que solo salen en noches europeas: si la jornada trae tres o más, un «Sporting» contra un rival de fuera es el
# de Portugal, no el de Gijón (salía «Sporting Gijón 3-1 Galatasaray» con el escudo del de Gijón).
EUROPEOS = {"PSG", "Liverpool", "Arsenal", "Manchester City", "Manch. United", "B. Dortmund", "Bayern", "Inter De Milán", "Juventus",
            "Milan", "Nápoles", "Roma", "Porto", "Benfica", "PSV", "Ajax", "Galatasaray", "Chelsea", "Tottenham", "Aston Villa",
            "Leipzig", "Brujas", "Lens", "Marseille", "Olympique de Marsella", "Newcastle", "Leverkusen", "Atalanta", "Celtic", "Feyenoord"}


def _sporting(partidos: list[dict]) -> None:
    from .teams import KNOWN
    eq = {x[k] for x in partidos for k in ("local", "visitante")}
    if len(eq & EUROPEOS) < 3:
        return
    for x in partidos:
        for yo, rival in (("local", "visitante"), ("visitante", "local")):
            if x[yo] == "Sporting Gijón" and x[rival] not in KNOWN:
                x[yo] = "Sporting"


_FEM = re.compile(r" (?:FEM|Fem|F|Femenino)\.?$")


def _femenino_suelto(partidos: list[dict]) -> None:
    """La fuente le pone a veces la marca de femenino a un solo equipo de un partido masculino («Coventry – Chelsea F»,
    27/12/2026). En uno femenino la llevan los dos, salvo el Madrid CFF, que la tiene en el nombre."""
    for x in partidos:
        for yo, rival in (("local", "visitante"), ("visitante", "local")):
            if _FEM.search(x[yo]) and not _FEM.search(x[rival]) and "CFF" not in x[rival]:
                x[yo] = _FEM.sub("", x[yo])


def load() -> dict:
    d = json.loads(OUT.read_text()) if OUT.exists() else {}
    for j in d.values():
        for x in j["partidos"]:
            x["local"], x["visitante"] = ALIAS.get(x["local"], x["local"]), ALIAS.get(x["visitante"], x["visitante"])
        _femenino_suelto(j["partidos"])
        _sporting(j["partidos"])
    return d
