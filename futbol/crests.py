"""Escudos oficiales (ESPN) incrustados como data URI, para el panel. Se descargan una vez y se guardan."""
from __future__ import annotations

import base64
import re
import io
import json
import urllib.request

from . import config
from .teams import canonical

PATH = config.ROOT / "data" / "crests.json"
LEAGUES = ("esp.1", "esp.2")
_C: dict | None = None


def refresh(verbose: bool = True) -> int:
    from PIL import Image
    out = load()
    for lg in LEAGUES:
        u = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{lg}/teams"
        d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "laliga-predictor"}), timeout=30))
        for t in d["sports"][0]["leagues"][0]["teams"]:
            t = t["team"]
            name = canonical(t["displayName"])
            logos = t.get("logos") or []
            if not logos or name in out:
                continue
            try:
                raw = urllib.request.urlopen(urllib.request.Request(logos[0]["href"], headers={"User-Agent": "laliga-predictor"}), timeout=30).read()
                im = Image.open(io.BytesIO(raw)).convert("RGBA")
                im.thumbnail((96, 96))
                b = io.BytesIO()
                im.save(b, "PNG", optimize=True)
                out[name] = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
            except Exception as ex:
                if verbose:
                    print(f"[escudos] {name}: {ex}")
    PATH.write_text(json.dumps(out))
    global _C
    _C = out
    if verbose:
        print(f"[escudos] {len(out)} equipos")
    return len(out)


def load() -> dict:
    global _C
    if _C is None:
        _C = json.loads(PATH.read_text()) if PATH.exists() else {}
    return _C


# ---- escudos de los clubes por los que pasó cada jugador (trayectoria de la ficha, 10/12/2026) ----
# Los de las ligas grandes de Europa salen de la misma fuente pública (ESPN) y se guardan aparte, más pequeños, para no
# mezclarlos con los de LaLiga (que se buscan por el nombre canónico del equipo).
FUERA = config.ROOT / "data" / "escudos_fuera.json"
LIGAS_FUERA = ("eng.1", "ita.1", "ger.1", "fra.1", "por.1", "ned.1",
               # 11/12/2026 (el usuario: «¿no se pueden buscar los escudos?»): más ligas de ESPN para las trayectorias
               "eng.2", "ita.2", "ger.2", "fra.2", "ned.2", "bel.1", "tur.1", "sco.1", "aut.1", "gre.1", "den.1", "sui.1",
               "nor.1", "rou.1", "isr.1", "arg.1", "bra.1", "uru.1", "chi.1", "col.1", "mex.1", "usa.1", "ksa.1", "aus.1",
               "swe.1", "rus.1", "jpn.1",
               # 17/12/2026 (el usuario: «siguen faltando muchos escudos»): la Copa trae clubes de Primera y Segunda RFEF
               "esp.copa_del_rey")
_F: dict | None = None


def refresh_fuera(verbose: bool = True) -> int:
    """Descarga una vez los escudos de las ligas de LIGAS_FUERA (las que ESPN da con sus equipos y escudos)."""
    from PIL import Image
    out = load_fuera()
    for lg in LIGAS_FUERA:
        u = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{lg}/teams"
        try:
            d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "laliga-predictor"}), timeout=30))
        except Exception as ex:   # una liga que ESPN ya no da no para las demás
            if verbose:
                print(f"[escudos] {lg}: {ex}")
            continue
        for t in d["sports"][0]["leagues"][0]["teams"]:
            t = t["team"]
            name, logos = t["displayName"], t.get("logos") or []
            if not logos or name in out:
                continue
            try:
                raw = urllib.request.urlopen(urllib.request.Request(logos[0]["href"], headers={"User-Agent": "laliga-predictor"}), timeout=30).read()
                im = Image.open(io.BytesIO(raw)).convert("RGBA")
                im.thumbnail((64, 64))
                b = io.BytesIO()
                im.save(b, "PNG", optimize=True)
                out[name] = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
            except Exception as ex:
                if verbose:
                    print(f"[escudos] {name}: {ex}")
    FUERA.write_text(json.dumps(out, ensure_ascii=False))
    global _F
    _F = out
    if verbose:
        print(f"[escudos] {len(out)} equipos de fuera")
    return len(out)


# 11/12/2026: los clubes que ya no están en esas ligas (el Mirandés, el Lugo, el Leicester…) salen de las temporadas pasadas
# de ESPN (su API «core» sí da los equipos de cada temporada; la de siempre solo da los de ahora)
PASADAS = {**{lg: range(2003, 2026) for lg in ("esp.1", "esp.2")},
           **{lg: range(2010, 2026) for lg in ("eng.1", "ita.1", "ger.1", "fra.1", "por.1", "ned.1", "bel.1")},
           **{lg: range(2012, 2026) for lg in ("eng.2", "ita.2", "ger.2", "fra.2")},
           "esp.copa_del_rey": range(2010, 2026)}


def refresh_pasadas(verbose: bool = True) -> int:
    """Añade a los escudos de fuera los de los equipos que jugaron esas ligas en temporadas pasadas (una vez; sin prisa)."""
    import time
    from PIL import Image
    out = dict(load_fuera())
    ua = {"User-Agent": "laliga-predictor"}
    get = lambda u: json.load(urllib.request.urlopen(urllib.request.Request(u, headers=ua), timeout=30))
    vistos: dict[str, str] = {}
    for lg, anios in PASADAS.items():
        for a in anios:
            try:
                d = get(f"https://sports.core.api.espn.com/v2/sports/soccer/leagues/{lg}/seasons/{a}/teams?limit=100")
            except Exception as ex:
                if verbose:
                    print(f"[escudos] {lg} {a}: {ex}")
                continue
            for it in d.get("items", []):
                m = re.search(r"/teams/(\d+)", it.get("$ref", ""))
                if m:
                    vistos.setdefault(m.group(1), lg)
            time.sleep(0.2)
    nuevos = 0
    for tid, lg in vistos.items():
        try:
            t = get(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{lg}/teams/{tid}")["team"]
        except Exception:
            continue
        name, logos = t.get("displayName"), t.get("logos") or []
        time.sleep(0.15)
        if not name or not logos or name in out or _FEM.search(name):
            continue
        try:
            raw = urllib.request.urlopen(urllib.request.Request(logos[0]["href"], headers=ua), timeout=30).read()
            im = Image.open(io.BytesIO(raw)).convert("RGBA")
            im.thumbnail((64, 64))
            b = io.BytesIO()
            im.save(b, "PNG", optimize=True)
            out[name] = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
            nuevos += 1
        except Exception as ex:
            if verbose:
                print(f"[escudos] {name}: {ex}")
    tmp = FUERA.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False))
    tmp.replace(FUERA)
    global _F, _IDX
    _F, _IDX = out, None
    if verbose:
        print(f"[escudos] {len(vistos)} equipos vistos, {nuevos} escudos nuevos; {len(out)} de fuera en total")
    return nuevos


def load_fuera() -> dict:
    global _F
    if _F is None:
        _F = json.loads(FUERA.read_text()) if FUERA.exists() else {}
    return _F


_FEM = re.compile(r"Femenino|FEM$| F$|CFF")
_GEN = {"fc", "cf", "sc", "ac", "acf", "as", "sl", "fk", "afc", "sad", "club", "de", "del", "futbol", "football", "calcio", "ssc", "sk",
        "cd", "ud", "sd", "rcd", "rc", "the", "04", "05", "29", "1909", "1", "kaa", "krc", "gnk", "nk", "vfb", "vfl", "fsv", "rb", "f", "c", "s",
        "a", "l", "k", "u", "us", "ss", "societa", "sportiva", "unione", "clube", "asociacion", "deportiva", "centre", "d", "esports"}
# palabras que llevan muchos clubes: con una sola no basta (el Arenteiro no es el Deportivo)
_COMUN = {"deportivo", "racing", "sporting", "athletic", "real", "union", "atletico", "club", "social", "cultural", "recreativo", "olympique",
          "stade", "sport", "royal", "city", "united"}
# nombre de Wikidata (en español) -> nombre del escudo guardado, cuando no se parecen
_ALIAS = {"Reims": "Stade de Reims", "Rennes": "Stade Rennais", "Auxerre": "AJ Auxerre", "Wolverhampton": "Wolverhampton Wanderers",
          "Ajax": "Ajax Amsterdam", "Zaragoza": "Real Zaragoza", "Alcorcón": "AD Alcorcón", "Ibiza": "UD Ibiza", "Borussia Dortmund": "B. Dortmund", "F. C. Bayern Múnich": "Bayern M.", "Bayern de Múnich": "Bayern M.",
          "Paris Saint-Germain FC": "PSG", "Manchester United": "Manch. United", "Sporting de Portugal": "Sporting", "Sporting Clube de Portugal": "Sporting",
          "F.K. Bodø/Glimt": "Bodoglimt", "Lille Olympique Sporting Club": "Lille", "Olympique de Lyon": "Lyon", "Club Brujas": "Brujas",
          "Napoli": "Nápoles", "SSC Napoli": "Nápoles", "Inter de Milán": "Inter De Milán", "Sporting de Gijón": "Sporting Gijón",
          "Olympique de Marsella": "Marseille", "Eintracht Fráncfort": "Eintracht Frankfurt", "Stade Brestois 29": "Brest", "1. FC Colonia": "1. FC Cologne",
          "Hamburgo SV": "Hamburg SV", "Fútbol Club Oporto": "Porto", "Sporting Clube de Braga": "Braga", "Royal Sporting Club Anderlecht": "Anderlecht",
          "Lorient-Bretagne Sud": "Lorient",
          # 11/12/2026: con las ligas nuevas de ESPN
          "Salzburgo": "RB Salzburg", "Red Bull Salzburgo": "RB Salzburg", "Genk": "Racing Genk", "KRC Genk": "Racing Genk",
          "Copenhague": "F.C. København", "FC Copenhague": "F.C. København", "Gante": "KAA Gent", "Oporto": "FC Porto",
          "West Ham": "West Ham United", "Sociedade Esportiva Palmeiras": "Palmeiras", "Clube de Regatas do Flamengo": "Flamengo",
          "Brøndby": "Brøndby IF", "Girondins de Burdeos": "Bordeaux", "Burdeos": "Bordeaux", "Nàstic": "Gimnàstic de Tarragona",
          "Nàstic de Tarragona": "Gimnàstic de Tarragona", "Reus": "Reus Deportiu", "CF Reus Deportiu": "Reus Deportiu",
          "FC Red Bull Salzburgo": "RB Salzburg", "FC Girondins de Burdeos": "Bordeaux"}
_SIGLAS = {"ad", "cd", "ud", "sd", "ce", "cf", "fc", "cp", "sad"}
# nombres que se parecen a un escudo guardado pero son de otro club: se quedan con las siglas
_NO_ES = {"Vitoria", "CD Vitoria", "Club Deportivo Vitoria"}   # filial del Eibar, no el Vitória portugués
# filiales con nombre propio -> primer equipo (se usa su escudo)
_PADRE = {"Bilbao Athletic": "Athletic Club", "Basconia": "Athletic Club", "Barcelona Atlètic": "Barcelona", "Real Madrid Castilla": "Real Madrid",
          "Valencia Mestalla": "Valencia", "Osasuna Promesas": "Osasuna", "Español B": "Espanyol", "Sevilla Atlético": "Sevilla",
          # 14/12/2026: filiales con nombre propio que salían con siglas en las trayectorias
          "Atlético Malagueño": "Málaga", "Club Recreativo Granada": "Granada", "Recreativo Granada": "Granada",
          "Club Atlético Osasuna Promesas": "Osasuna", "Real Betis Balompié B": "Real Betis", "Betis Deportivo": "Real Betis",
          "Villarreal Club de Fútbol B": "Villarreal", "Atlético Madrileño": "Atlético de Madrid", "Real Valladolid Promesas": "Real Valladolid"}
FILIAL = re.compile(r'\s+(B|C|"C"|II)$|\s+(Promesas|Mestalla|Castilla|Atlètic|Juvenil|Vetusta|Fortuna)$|^(Bilbao Athletic|Basconia|Sevilla Atlético|Betis Deportivo|Atlético Malagueño|Atlético Madrileño|(Club )?Recreativo Granada)$')


def _pl(s: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()


def _nk(s: str) -> str:
    return " ".join(w for w in re.split(r"[^a-z0-9]+", _pl(s)) if w and w not in _GEN)


_IDX: dict | None = None


def _indice() -> dict:
    """Escudos guardados (de LaLiga y de fuera, sin los femeninos): nombre normalizado -> (nombre, data URI)."""
    global _IDX
    if _IDX is None:
        _IDX = {}
        from .banderas import ISO
        selecciones = (set(ISO) | {"S. Marino", "Rep. Irlanda", "Repub. Checa", "Bosnia-Herzegovina"}) - {"Andorra"}
        for k, v in list(load_fuera().items()) + list(load().items()):   # LaLiga manda si coinciden
            if not _FEM.search(k) and k not in selecciones:   # los escudos de las selecciones no son de ningún club
                _IDX[_nk(k)] = (k, v)
        # «AD Alcorcón» también como «alcorcon» (solo siglas delante, y si nadie más se llama así)
        for nk_, par in list(_IDX.items()):
            t = nk_.split()
            if len(t) >= 2 and t[0] in _SIGLAS:
                k2 = " ".join(t[1:])
                if k2 not in _COMUN:
                    _IDX.setdefault(k2, par)
    return _IDX


# palabras que no distinguen a un club español: «Real Valladolid», «Unión Deportiva Almería», «Deportivo de La Coruña»
# (11/12/2026: salían con siglas en las trayectorias); la palabra que lo distingue tiene que ser del club
_GEN_ES = {"real", "club", "union", "deportiva", "deportivo", "sociedad", "la", "balompie", "futbol", "agrupacion", "atletico", "ad", "ce", "cd", "ud", "sd"}


def _canon_seguro(e: str):
    """canonical() busca palabras sueltas («sporting», «atlético»): solo vale si todas las palabras del nombre son de ese club
    (si no, el Olhanense saldría con el escudo del Sporting de Gijón)."""
    from .teams import canonical, _KEYWORDS, FD_NAMES
    r = FD_NAMES.get(e) or canonical(e)
    if not r or r == e:
        return r
    ok = set(_nk(r).split()) | {w for kw, cn in _KEYWORDS if cn == r for w in kw.split()} | _GEN_ES
    return r if all(w in ok for w in _nk(e).split()) else None


def _busca(e: str):
    idx, base = _indice(), {**load_fuera(), **load()}
    for cand in (e, _ALIAS.get(e), _canon_seguro(e)):
        if cand and cand in base and not _FEM.search(cand):
            return cand, base[cand]
    k = _nk(e)
    if k in idx:
        return idx[k]
    k2 = " ".join(w for w in k.split() if w not in _GEN_ES)   # «Sociedad Deportiva Huesca» -> «huesca»
    if k2 and k2 != k and k2 in idx:
        return idx[k2]
    # nombre largo con la ciudad detrás (14/12/2026: Eder Sarabia salía sin el escudo del Espanyol): «Real Club Deportivo
    # Espanyol de Barcelona» -> «espanyol», «Sport Lisboa e Benfica» -> «benfica». Solo con cuatro palabras o más, y vale la
    # primera palabra con escudo propio de seis letras o más (así «Inter Miami» no sale con el del Inter)
    ws_ = k.split()
    if len(ws_) >= 4:
        for w in ws_:
            if w in _GEN_ES or w in ("de", "del", "e", "y", "el", "los", "las", "sport", "fc", "cf", "club"):
                continue
            if len(w) >= 6 and w in idx and w not in _COMUN:
                return idx[w]
    # «Atalanta Bergamasca» -> «Atalanta»: el nombre empieza por la palabra del escudo y le sobra como mucho otra, y esa palabra
    # no la comparte ningún otro escudo (así el Inter no sale con el del Milan, ni el Círculo de Brujas con el del Brujas)
    ws, w0 = set(k.split()), (k.split() or [""])[0]
    for nk_, par in idx.items():
        t = nk_.split()
        if (len(t) == 1 and t[0] == w0 and len(ws) <= 2 and len(t[0]) >= 5 and t[0] not in _COMUN
                and sum(t[0] in o.split() for o in idx) == 1):
            return par
        if len(t) >= 2 and set(t) <= ws:
            return par
    return None


def club(e: str):
    """Escudo de un club de la trayectoria: (nombre del escudo, data URI, es filial) o (None, None, filial)."""
    fil = bool(FILIAL.search(e))
    if e in _NO_ES or _nk(e) == "vitoria":
        return (None, None, fil)
    r = _busca(e)
    if not r:
        padre = _PADRE.get(e) or (FILIAL.sub("", e) if fil else None)
        r = _busca(padre) if padre else None
    return (r[0], r[1], fil) if r else (None, None, fil)


_USED: dict = {}


def reset_used() -> None:
    _USED.clear()


def css() -> str:
    """Reglas CSS de los escudos usados en la página (una por escudo)."""
    # sin el atajo `background`: borraba la imagen de los escudos que llegan después con las fichas de jugador (23/12/2026)
    base = ".crx{display:inline-block;flex:none;vertical-align:middle;width:var(--s);height:var(--s);background-position:center;background-size:contain;background-repeat:no-repeat}"
    return base + "".join(f".crx-{k}{{background-image:url({v})}}" for k, v in _USED.items())


def with_crests(page: str) -> str:
    """Mete el CSS de los escudos usados en el primer bloque de estilos de la página."""
    return page.replace("</style>", css() + "</style>", 1)


def tslug(team: str) -> str:
    """Id de la ficha del equipo en el panel (#t-…)."""
    import unicodedata
    t = "".join(c for c in unicodedata.normalize("NFKD", team) if not unicodedata.combining(c))
    return "t-" + re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-").lower()


def img(team: str, size: int = 24, cls: str = "cr") -> str:
    src = load().get(team) or load_fuera().get(team) or load_fuera().get(_ALIAS.get(team, ""))   # los de fuera: Quiniela europea
    if not src:   # equipos modestos sin escudo en las fuentes: escudo genérico con iniciales
        words = [w for w in re.sub(r"^(CD|CF|UD|SD|RC|CD\.)\s+", "", team).split() if w[0].isalpha()]
        ini = "".join(w[0] for w in words[:2]).upper() or team[:2].upper()
        return (f'<svg class="{cls}" data-t="{tslug(team)}" width="{size}" height="{size}" viewBox="0 0 32 34" aria-hidden="true">'
                f'<path d="M16 2 L29 6 V16 C29 24 23 29 16 31 C9 29 3 24 3 16 V6 Z" fill="#1b3550" stroke="#0f1e2e" stroke-width="1"/>'
                f'<text x="16" y="20" text-anchor="middle" font-family="Roboto Condensed, Arial" font-weight="700" font-size="11" fill="#fff">{ini}</text></svg>')
    # cada escudo se guarda una sola vez por página (en el CSS) y aquí solo se referencia: la página pesa mucho menos
    import hashlib
    cid = hashlib.md5(team.encode()).hexdigest()[:8]
    _USED[cid] = src
    return f'<i class="{cls} crx crx-{cid}" data-t="{tslug(team)}" style="--s:{size}px" aria-hidden="true"></i>'


_COL: dict = {}
# color de la equipación (gradas del campo del local); si falta, se deduce del escudo
KIT = {"Real Madrid": "#e9e9e6", "Barcelona": "#a50044", "Atlético de Madrid": "#cb3524", "Athletic Club": "#ee2523",
       "Real Sociedad": "#0067b1", "Real Betis": "#0bb363", "Villarreal": "#ffe667", "Sevilla": "#e9e9e6", "Valencia": "#e9e9e6",
       "Celta de Vigo": "#8ac3ee", "Osasuna": "#c8102e", "Getafe": "#005999", "Espanyol": "#007fc8", "Rayo Vallecano": "#e9e9e6",
       "Mallorca": "#c8102e", "Alavés": "#005aa7", "Girona": "#d4202c", "Las Palmas": "#ffe400", "Leganés": "#0a4da2",
       "Valladolid": "#5d2a83", "Deportivo": "#1d5fae", "Racing": "#e9e9e6", "Levante": "#003e7e", "Elche": "#e9e9e6",
       "Málaga": "#0b6fb8", "Real Oviedo": "#0054a6", "Sporting Gijón": "#d71920", "Almería": "#d71920", "Cádiz": "#ffe100",
       "Granada": "#c8102e", "Eibar": "#a50044", "Burgos": "#e9e9e6", "Albacete": "#e9e9e6", "Tenerife": "#e9e9e6",
       "Córdoba": "#0b7a3e", "Castellón": "#e9e9e6", "Huesca": "#a50044", "Zaragoza": "#e9e9e6", "Mirandés": "#d71920",
       "Eldense": "#0b4f9c", "Andorra": "#004b93", "Sabadell": "#0067b1", "Ceuta": "#e9e9e6", "Cultural Leonesa": "#e9e9e6",
       "Celta B": "#8ac3ee", "Real Sociedad B": "#0067b1", "Racing Ferrol": "#0b5c9e", "Villarreal B": "#ffe667"}


# Primera equipación: (color base, color secundario, dibujo) — dibujo: liso, rayas, franja (horizontal), banda (diagonal)
KITS = {
    "Real Madrid": ("#ffffff", "#1b2a5e", "liso"), "Barcelona": ("#a50044", "#004d98", "rayas"),
    "Atlético de Madrid": ("#cb3524", "#ffffff", "rayas"), "Athletic Club": ("#ee2523", "#ffffff", "rayas"),
    "Real Sociedad": ("#0067b1", "#ffffff", "rayas"), "Real Betis": ("#0bb363", "#ffffff", "rayas"),
    "Villarreal": ("#ffe667", "#005187", "liso"), "Sevilla": ("#ffffff", "#d71920", "liso"), "Valencia": ("#ffffff", "#111111", "liso"),
    "Celta de Vigo": ("#8ac3ee", "#ffffff", "liso"), "Osasuna": ("#c8102e", "#0a2240", "liso"), "Getafe": ("#005999", "#005999", "liso"),
    "Espanyol": ("#007fc8", "#ffffff", "rayas"), "Rayo Vallecano": ("#ffffff", "#e2001a", "banda"),
    "Alavés": ("#005aa7", "#ffffff", "rayas"), "Deportivo": ("#1d5fae", "#ffffff", "rayas"), "Racing": ("#ffffff", "#0b6e3a", "liso"),
    "Levante": ("#003e7e", "#b4003a", "rayas"), "Elche": ("#ffffff", "#0b7a3e", "franja"), "Málaga": ("#0b6fb8", "#ffffff", "rayas"),
    "Mallorca": ("#c8102e", "#111111", "liso"), "Girona": ("#d4202c", "#ffffff", "rayas"), "Las Palmas": ("#ffe400", "#0055a5", "liso"),
    "Almería": ("#d71920", "#ffffff", "rayas"), "Castellón": ("#111111", "#ffffff", "rayas"), "Granada": ("#c8102e", "#ffffff", "franja"),
    "Eibar": ("#a50044", "#004d98", "rayas"), "Burgos": ("#ffffff", "#111111", "liso"), "Albacete": ("#ffffff", "#c8102e", "liso"),
    "Tenerife": ("#ffffff", "#0b4f9c", "liso"), "Córdoba": ("#0b7a3e", "#ffffff", "rayas"), "Huesca": ("#a50044", "#004d98", "rayas"),
    "Zaragoza": ("#ffffff", "#0b4f9c", "liso"), "Mirandés": ("#d71920", "#111111", "liso"), "Sporting Gijón": ("#d71920", "#ffffff", "rayas"),
    "Real Oviedo": ("#0054a6", "#ffffff", "liso"), "Cádiz": ("#ffe100", "#0b4f9c", "liso"), "Ceuta": ("#ffffff", "#111111", "liso"),
    "Cultural Leonesa": ("#ffffff", "#111111", "liso"), "Andorra": ("#004b93", "#ffd200", "liso"), "Valladolid": ("#5d2a83", "#ffffff", "rayas"),
    "Leganés": ("#0a4da2", "#ffffff", "rayas"), "Celta B": ("#8ac3ee", "#ffffff", "liso"), "Real Sociedad B": ("#0067b1", "#ffffff", "rayas"),
    "Villarreal B": ("#ffe667", "#005187", "liso"), "Eldense": ("#0b4f9c", "#d71920", "rayas"), "Sabadell": ("#0067b1", "#ffffff", "liso"),
    "Racing Ferrol": ("#0b6e3a", "#ffffff", "liso"),
}


# Segunda equipación (la habitual de cada club): se usa cuando el visitante choca con el local
AWAY_KITS = {
    "Real Madrid": ("#1b2a5e", "#ffffff", "liso"), "Barcelona": ("#ffffff", "#a50044", "liso"),
    "Atlético de Madrid": ("#1b2a5e", "#cb3524", "liso"), "Athletic Club": ("#111111", "#ee2523", "liso"),
    "Real Sociedad": ("#111111", "#0067b1", "liso"), "Real Betis": ("#111111", "#0bb363", "liso"),
    "Villarreal": ("#0b4f9c", "#ffe667", "liso"), "Sevilla": ("#d71920", "#ffffff", "liso"), "Valencia": ("#111111", "#f28c28", "liso"),
    "Celta de Vigo": ("#111111", "#8ac3ee", "liso"), "Osasuna": ("#ffffff", "#c8102e", "liso"), "Getafe": ("#ffffff", "#005999", "liso"),
    "Espanyol": ("#111111", "#f28c28", "liso"), "Rayo Vallecano": ("#111111", "#e2001a", "banda"), "Alavés": ("#ffffff", "#005aa7", "liso"),
    "Deportivo": ("#111111", "#1d5fae", "liso"), "Racing": ("#111111", "#0b6e3a", "liso"), "Levante": ("#ffffff", "#003e7e", "liso"),
    "Elche": ("#0b7a3e", "#ffffff", "liso"), "Málaga": ("#111111", "#0b6fb8", "liso"), "Mallorca": ("#111111", "#c8102e", "liso"),
    "Girona": ("#ffffff", "#d4202c", "liso"), "Las Palmas": ("#0055a5", "#ffe400", "liso"), "Sporting Gijón": ("#ffffff", "#d71920", "liso"),
    "Real Oviedo": ("#ffffff", "#0054a6", "liso"), "Almería": ("#111111", "#d71920", "liso"), "Granada": ("#ffffff", "#c8102e", "liso"),
    "Zaragoza": ("#0b4f9c", "#ffffff", "liso"), "Cádiz": ("#0b4f9c", "#ffe100", "liso"), "Castellón": ("#ffffff", "#111111", "liso"),
}


def kit(team: str) -> tuple[str, str, str]:
    return KITS.get(team) or (color(team), "#ffffff", "liso")


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def kits_for(home: str, away: str) -> tuple[tuple, tuple]:
    """Equipaciones del partido: el visitante viste la segunda si su primera se parece a la del local."""
    kh, ka = kit(home), kit(away)
    near = lambda a, b: sum((x - y) ** 2 for x, y in zip(_rgb(a), _rgb(b))) ** .5 < 110
    if near(kh[0], ka[0]):
        ka = AWAY_KITS.get(away) or (("#1b2a5e", "#ffffff", "liso") if sum(_rgb(kh[0])) > 500 else ("#ffffff", ka[0], "liso"))
        if near(kh[0], ka[0]):
            ka = ("#1b2a5e", "#ffffff", "liso") if sum(_rgb(kh[0])) > 500 else ("#ffffff", "#1b2a5e", "liso")
    return kh, ka


def color(team: str, default: str = "#1b3550") -> str:
    """Color principal del escudo (el más frecuente que no sea blanco, negro ni transparente)."""
    if team in KIT:
        return KIT[team]
    if team in _COL:
        return _COL[team]
    src = load().get(team)
    out = default
    if src:
        try:
            from PIL import Image
            im = Image.open(io.BytesIO(base64.b64decode(src.split(",", 1)[1]))).convert("RGBA").resize((48, 48))
            cnt = {}
            for r, g, b, a in im.getdata():
                if a < 200:
                    continue
                mx, mn = max(r, g, b), min(r, g, b)
                if mx > 225 and mn > 200 or mx < 40 or (mx - mn) < 40:      # blanco, negro o gris
                    continue
                k = (r // 24 * 24, g // 24 * 24, b // 24 * 24)
                cnt[k] = cnt.get(k, 0) + 1
            if cnt:
                r, g, b = max(cnt, key=cnt.get)
                out = f"#{r:02x}{g:02x}{b:02x}"
        except Exception:
            pass
    _COL[team] = out
    return out


# ----------------------------------------------------------------------------
# Escudos de equipos de fuera de LaLiga (quiniela: europeos, femeninos, selecciones)
# ----------------------------------------------------------------------------
MEN = ["esp.1", "esp.2", "esp.copa_del_rey", "esp.3", "aut.1", "cyp.1", "nor.1", "ukr.1", "aze.1", "gre.1", "sui.1", "cze.1", "rou.1", "eng.1", "eng.2", "ita.1", "ger.1", "fra.1", "por.1", "ned.1", "bel.1", "tur.1",
       "sco.1", "uefa.champions", "uefa.europa", "uefa.europa.conf"]
WOMEN = ["esp.w.1", "uefa.wchampions", "eng.w.1"]
NATIONS = ["fifa.worldq.uefa", "uefa.nations"]
ALIAS_X = {"nápoles": "napoli", "milan": "ac milan", "bayern m.": "bayern münchen", "b. dortmund": "borussia dortmund",
           "brujas": "club brugge", "manch. united": "manchester united", "psg": "paris saint-germain", "paris sg": "paris saint-germain",
           "inter de milán": "internazionale", "ol lyonnes": "lyon", "s. praga": "slavia prague", "slavia praga": "slavia prague",
           "sl. bratislava": "slovan bratislava", "r. unión sg": "union st.-gilloise", "lille losc": "lille", "plzen": "viktoria plzen",
           "aek atenas": "aek athens", "bodoglimt": "bodo/glimt", "csu craiova": "universitatea craiova", "lask linz": "lask",
           "leipzig": "rb leipzig", "sporting": "sporting cp", "hacken": "bk häcken", "austria viena": "austria vienna",
           "leuven": "oh leuven", "real madrid cf": "real madrid", "atlético madrid": "atlético de madrid", "athletic de bilbao": "athletic club",
           "r. zaragoza": "zaragoza", "r. sociedad b": "real sociedad b", "cd. castellón": "castellón", "fc andorra": "andorra",
           "bosnia-herzegovina": "bosnia y herzegovina", "rep. irlanda": "república de irlanda", "repub. checa": "chequia",
           "s. marino": "san marino", "celta fortuna": "celta", "chelsea": "chelsea", "bournemouth": "afc bournemouth",
           "brighton": "brighton & hove albion", "logroño": "dux logroño", "badalona": "badalona women", "roma": "as roma"}


def _norm(n: str) -> str:
    import unicodedata
    n = unicodedata.normalize("NFKD", n.lower()).encode("ascii", "ignore").decode()
    for w in (" femenino", " fem", " women", " w"):
        n = n.replace(w, "")
    n = re.sub(r"\b(fc|cf|cd|sd|ud|afc|sc|club|de futbol)\b\.?", " ", n)
    return re.sub(r"\s+", " ", n).strip(" .")


def _women(name: str) -> bool:
    return bool(re.search(r"(Femenino|FEM\b| F$|Women|Madrid CFF)", name))


def extend(names: list[str], verbose: bool = True) -> int:
    """Busca y guarda escudos para nombres que aún no tienen (fuzzy sobre listas de equipos de ESPN)."""
    import difflib
    from PIL import Image
    have = load()
    todo = [n for n in names if n not in have]
    if not todo:
        return 0
    pools = {}
    for kind, lgs in (("men", MEN), ("women", WOMEN), ("nat", NATIONS)):
        idx = {}
        for lg in lgs:
            u = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{lg}/teams?limit=500&lang=es&region=es"
            try:
                d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "laliga-predictor"}), timeout=30))
                for t in d["sports"][0]["leagues"][0]["teams"]:
                    t = t["team"]
                    if t.get("logos"):
                        idx.setdefault(_norm(t["displayName"]), t["logos"][0]["href"])
            except Exception:
                continue
        pools[kind] = idx
    added = 0
    for n in todo:
        base = re.sub(r"\s+(Femenino|FEM|F)$", "", n).strip()
        key = ALIAS_X.get(base.lower(), base)
        nk = _norm(key)
        order = (["women", "nat"] if _women(n) else ["men", "nat"])
        url = None
        cands_k = [nk, _norm(base)]
        for kind in order:
            pool = pools.get(kind, {})
            for k_ in cands_k:
                if k_ in pool:
                    url = pool[k_]
                    break
                sub = [p_ for p_ in pool if re.search(rf"\b{re.escape(k_)}\b", p_) or (len(p_) > 3 and re.search(rf"\b{re.escape(p_)}\b", k_))]
                if len(sub) == 1:
                    url = pool[sub[0]]
                    break
                c = difflib.get_close_matches(k_, list(pool), n=1, cutoff=0.82)
                if c:
                    url = pool[c[0]]
                    break
            if url:
                break
        if not url and _women(n):   # el femenino de un club: su escudo de club
            pool = pools.get("men", {})
            c = difflib.get_close_matches(nk, list(pool), n=1, cutoff=0.82)
            url = pool[c[0]] if c else None
        if not url:
            if verbose:
                print(f"[escudos] sin escudo: {n}")
            continue
        try:
            raw = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "laliga-predictor"}), timeout=30).read()
            im = Image.open(io.BytesIO(raw)).convert("RGBA")
            im.thumbnail((64, 64))
            b = io.BytesIO()
            im.save(b, "PNG", optimize=True)
            have[n] = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
            added += 1
        except Exception:
            continue
    PATH.write_text(json.dumps(have))
    if verbose:
        print(f"[escudos] {added} añadidos")
    return added
