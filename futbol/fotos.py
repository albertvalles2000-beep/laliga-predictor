"""Fotos reales de los estadios (Wikimedia Commons, solo con licencia libre y con su crédito).

Para cada equipo se busca la foto principal del artículo de su estadio en Wikipedia; se comprueba en Commons
que la licencia permita reutilizarla (CC BY, CC BY-SA, CC0 o dominio público) y se guarda reducida en
data/fotos/<equipo>.jpg con su autor y licencia en data/fotos/creditos.json. Las peticiones van espaciadas
(Wikimedia limita el ritmo) y con un User-Agent identificado; lo ya descargado no se vuelve a pedir.
"""
from __future__ import annotations

import io
import json
import re
import time
import urllib.parse

import requests

from . import config

DIR = config.ROOT / "data" / "fotos"
CRED = DIR / "creditos.json"
UA = {"User-Agent": "laliga-predictor/0.1 (proyecto personal; panel de futbol)"}
OK_LIC = re.compile(r"^(CC BY(-SA)?( \d\.\d)?|CC0|Public domain|PD|Dominio público)", re.I)

# artículo del estadio en Wikipedia (es; si su foto principal no sirve se prueba en en)
STADIUM = {
    "Alavés": ("Estadio de Mendizorroza", "Mendizorrotza Stadium"),
    "Athletic Club": ("Estadio de San Mamés (2013)", "San Mamés Stadium"),
    "Atlético de Madrid": ("Estadio Metropolitano", "Metropolitano Stadium"),
    "Barcelona": ("Camp Nou", "Camp Nou"),
    "Celta de Vigo": ("Estadio de Balaídos", "Balaídos"),
    "Deportivo": ("Estadio de Riazor", "Estadio Riazor"),
    "Elche": ("Estadio Manuel Martínez Valero", "Estadio Manuel Martínez Valero"),
    "Espanyol": ("Estadio Cornellà-El Prat", "RCDE Stadium"),
    "Getafe": ("Coliseum (Getafe)", "Coliseum (Getafe)"),
    "Levante": ("Estadio Ciudad de Valencia", "Estadi Ciutat de València"),
    "Málaga": ("Estadio La Rosaleda", "La Rosaleda Stadium"),
    "Osasuna": ("Estadio El Sadar", "El Sadar Stadium"),
    "Racing": ("Campos de Sport de El Sardinero", "El Sardinero"),
    "Rayo Vallecano": ("Estadio de Vallecas", "Estadio de Vallecas"),
    "Real Betis": ("Estadio Benito Villamarín", "Estadio Benito Villamarín"),
    "Real Madrid": ("Estadio Santiago Bernabéu", "Santiago Bernabéu Stadium"),
    "Real Sociedad": ("Estadio de Anoeta", "Anoeta Stadium"),
    "Sevilla": ("Estadio Ramón Sánchez-Pizjuán", "Ramón Sánchez Pizjuán Stadium"),
    "Valencia": ("Estadio de Mestalla", "Mestalla Stadium"),
    "Villarreal": ("Estadio de la Cerámica", "Estadio de la Cerámica"),
    # Segunda
    "Albacete": ("Estadio Carlos Belmonte", "Estadio Carlos Belmonte"),
    "Almería": ("Estadio de los Juegos Mediterráneos", "Estadio de los Juegos Mediterráneos"),
    "Andorra": ("Estadio Nacional de Andorra", "Estadi Nacional"),
    "Burgos": ("Estadio Municipal de El Plantío", "Estadio Municipal de El Plantío"),
    "Castellón": ("Estadio Castalia", "Estadio Castalia"),
    "Celta B": ("Estadio de Balaídos", "Balaídos"),  # el Celta Fortuna juega en Balaídos en Segunda
    "Ceuta": ("Estadio Alfonso Murube", "Estadio Alfonso Murube"),
    "Cádiz": ("Estadio Nuevo Mirandilla", "Estadio Nuevo Mirandilla"),
    "Córdoba": ("Estadio Nuevo Arcángel", "Estadio Nuevo Arcángel"),
    "Eibar": ("Estadio Municipal de Ipurúa", "Ipurua Municipal Stadium"),
    "Eldense": ("Nuevo Pepico Amat", "Nuevo Pepico Amat"),
    "Girona": ("Estadio Municipal de Montilivi", "Estadi Montilivi"),
    "Granada": ("Estadio Nuevo Los Cármenes", "Estadio Nuevo Los Cármenes"),
    "Las Palmas": ("Estadio de Gran Canaria", "Estadio Gran Canaria"),
    "Leganés": ("Estadio Municipal de Butarque", "Estadio Municipal de Butarque"),
    "Mallorca": ("Estadio de Son Moix", "Estadi Mallorca Son Moix"),
    "Real Oviedo": ("Estadio Carlos Tartiere", "Estadio Carlos Tartiere"),
    "Real Sociedad B": ("Instalaciones de Zubieta", "Zubieta Facilities"),
    "Sabadell": ("Nova Creu Alta", "Nova Creu Alta"),
    "Sporting Gijón": ("Estadio El Molinón", "El Molinón"),
    "Tenerife": ("Estadio Heliodoro Rodríguez López", "Estadio Heliodoro Rodríguez López"),
    "Valladolid": ("Estadio José Zorrilla", "Estadio José Zorrilla"),
}
# nombre que se muestra cuando el título del artículo no sirve tal cual
NAME = {"Athletic Club": "San Mamés", "Getafe": "Coliseum", "Real Sociedad B": "Zubieta",
        "Almería": "Estadio de los Juegos Mediterráneos"}
BAD_FILE = re.compile(r"map|mapa|location|plano|plan\b|logo|escudo|crest|\.svg$|\.png$|\.gif$", re.I)


def name(team: str) -> str:
    """Nombre del estadio para mostrar ("" si no lo tenemos)."""
    return NAME.get(team) or STADIUM.get(team, ("",))[0]


def slug(team: str) -> str:
    import unicodedata
    t = "".join(c for c in unicodedata.normalize("NFKD", team) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")


def _get(url: str, params: dict | None = None, tries: int = 5):
    wait = 4
    for _ in range(tries):
        r = requests.get(url, params=params, headers=UA, timeout=30)
        if r.status_code == 429:
            time.sleep(wait)
            wait *= 2
            continue
        r.raise_for_status()
        return r
    raise RuntimeError("Wikimedia sigue limitando el ritmo (429)")


def _lead_file(lang: str, title: str) -> str | None:
    r = _get(f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(title.replace(' ', '_'))}")
    src = (r.json().get("originalimage") or {}).get("source", "")
    if not src:
        return None
    parts = urllib.parse.unquote(src.split("?")[0]).split("/")
    # .../commons/thumb/e/ee/<Archivo.jpg>/3840px-<Archivo.jpg>: el nombre real es el penúltimo tramo
    name = parts[-2] if "thumb" in parts and len(parts) >= 2 else parts[-1]
    name = re.sub(r"^\d+px-", "", name)
    return None if BAD_FILE.search(name) else name


def _info(fname: str) -> dict | None:
    r = _get("https://commons.wikimedia.org/w/api.php", {
        "action": "query", "format": "json", "titles": f"File:{fname}", "prop": "imageinfo",
        "iiprop": "url|extmetadata", "iiurlwidth": 1280})  # 1280: tamaño estándar de Wikimedia (los demás se limitan más)
    pages = r.json().get("query", {}).get("pages", {})
    ii = next(iter(pages.values()), {}).get("imageinfo")
    if not ii:
        return None
    ii = ii[0]
    md = ii.get("extmetadata", {})
    val = lambda k: re.sub(r"<[^>]+>", "", (md.get(k) or {}).get("value", "")).strip()
    return {"file": fname, "lic": val("LicenseShortName"), "lic_url": val("LicenseUrl"), "autor": val("Artist")[:80] or "Autor desconocido",
            "url": ii.get("descriptionurl", ""), "thumb": ii.get("thumburl", "")}


def refresh(teams: list[str] | None = None, verbose: bool = True) -> dict:
    from PIL import Image
    DIR.mkdir(parents=True, exist_ok=True)
    cred = json.loads(CRED.read_text()) if CRED.exists() else {}
    for team in teams or list(STADIUM):
        if team in cred and (DIR / f"{slug(team)}.jpg").exists():
            continue
        es, en = STADIUM.get(team, (None, None))
        got, fallo = None, False
        for lang, title in (("es", es), ("en", en)):
            if not title:
                continue
            try:
                fname = _lead_file(lang, title)
                time.sleep(3)
                if not fname:
                    continue
                info = _info(fname)
                time.sleep(3)
                if info and OK_LIC.search(info["lic"]) and info["thumb"]:
                    got = info
                    break
                if verbose and info:
                    print(f"  {team}: {fname} descartada (licencia «{info['lic']}»)")
            except Exception as ex:
                fallo = True
                if verbose:
                    print(f"  {team}: {ex}")
        if not got:
            if verbose:
                print(f"✗ {team}: " + ("no se pudo consultar (se reintentará)" if fallo else "sin foto libre"))
            continue
        try:
            raw = _get(got["thumb"]).content
        except Exception as ex:
            if verbose:
                print(f"  {team}: {ex} (se reintentará en el próximo refresco)")
            time.sleep(10)
            continue
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        im.thumbnail((1280, 1280))
        im.save(DIR / f"{slug(team)}.jpg", "JPEG", quality=74, optimize=True, progressive=True)
        cred[team] = {k: got[k] for k in ("file", "lic", "lic_url", "autor", "url")}
        CRED.write_text(json.dumps(cred, ensure_ascii=False, indent=1))
        if verbose:
            print(f"✓ {team}: {got['file']} · {got['lic']} · {got['autor']}")
        time.sleep(4)
    return cred


def load() -> dict:
    return json.loads(CRED.read_text()) if CRED.exists() else {}


ENC = DIR / "encuadres.json"
_enc: dict = {}


def encuadres() -> dict:
    """Qué foto va en cada sitio y dónde mira cada una (data/fotos/encuadres.json, hecho a mano el 9/12/2026):
    «usos» dice la foto de la ficha de partido (1), la Portada (2) y la ficha de equipo (3), siempre interiores con
    césped y grada cuando los hay (una cadena vacía es «sin foto»: mejor el color del club que una fachada); «foco» es el punto de interés de cada foto (x, y en fracción: la línea donde se
    juntan grada y césped), con «zoom» y «techo» (parte de arriba que no se enseña) si hacen falta."""
    if not _enc and ENC.exists():
        _enc.update(json.loads(ENC.read_text()))
    return _enc


def variante(team: str, n: int) -> tuple[str, dict | None]:
    """Fichero y crédito de la foto del estadio para el sitio n (1 = ficha de partido, 2 = Portada, 3 = ficha de equipo).
    Manda `encuadres.json`; si no dice nada, la variante n o la anterior que exista."""
    c = load().get(team)
    if not c:
        return "", None
    us = encuadres().get("usos", {}).get(slug(team)) or {}
    fn = us.get(str(n))
    if fn == "":   # «sin foto»: la única que hay no sirve (una fachada, por ejemplo); va el color del club
        return "", None
    if fn and (DIR / fn).exists():
        k = re.search(r"--(\d)\.jpg$", fn)
        return fn, ((c.get("otras") or {}).get(k.group(1)) or c) if k else c
    for k in range(n, 1, -1):
        v = (c.get("otras") or {}).get(str(k))
        if v and (DIR / f"{slug(team)}--{k}.jpg").exists():
            return f"{slug(team)}--{k}.jpg", v
    return f"{slug(team)}.jpg", c


def pos(fn: str, ancho: float, foco: dict | None = None) -> tuple[str, str]:
    """(background-size, background-position) para enseñar la foto `fn` en una caja de proporción `ancho` (ancho/alto)
    centrada en su punto de interés. Sin datos de la foto, `cover` y centrada. `foco` cambia el encuadre del catálogo
    en un sitio concreto (Liga F: las fotos neutras se acercan al césped)."""
    f = encuadres().get("foco", {}).get(fn)
    if f and foco:
        f = {**f, **foco}
    if not f:
        return "cover", "center"
    z = f.get("zoom", 1.0)
    prop = f["w"] / f["h"]
    if ancho >= prop:                      # la caja es más apaisada: la foto ocupa el ancho y sobra alto
        w, h = z, z * ancho / prop         # tamaño de la foto en anchos y altos de caja
    else:
        w, h = z * prop / ancho, z
    def p(foco, tam, minimo=0.0):
        if tam <= 1.001:
            return 50.0
        d = min(max(foco * tam - 0.5, minimo * tam), tam - 1)   # lo que se desplaza la foto, en cajas
        return round(100 * max(d, 0) / (tam - 1), 1)
    size = "cover" if z == 1.0 else (f"{round(100 * w, 1)}% auto")
    return size, f"{p(f['x'], w)}% {p(f['y'], h, f.get('techo', 0.0))}%"


def estilo(fn: str, escritorio: float, movil: float, foco: dict | None = None) -> str:
    """Variables CSS con el encuadre de la foto en ordenador (--bs, --bp) y en móvil (--bsm, --bpm)."""
    (s1, p1), (s2, p2) = pos(fn, escritorio, foco), pos(fn, movil, foco)
    return f"--bs:{s1};--bp:{p1};--bsm:{s2};--bpm:{p2};"


def credit(team: str) -> str:
    c = load().get(team)
    return f"Foto: {c['autor']} · {c['lic']} · Wikimedia Commons" if c else ""


def copy_to(folder) -> list[str]:
    """Copia las fotos junto a un panel (se publican como ficheros del artefacto: fotos/<equipo>.jpg)."""
    import shutil
    from pathlib import Path
    out = Path(folder) / "fotos"
    out.mkdir(parents=True, exist_ok=True)
    names = []
    for f in DIR.glob("*.jpg"):
        dst = out / f.name
        if not dst.exists() or dst.stat().st_mtime < f.stat().st_mtime:
            shutil.copy2(f, dst)
        names.append(f.name)
    return names


def solo_usadas(page: str) -> str:
    """Deja en el pie de `page` el crédito de las fotos que la página enseña de verdad (11/12/2026): el pie común las
    citaba todas, también en Liga F y la Quiniela, que no llevan ninguna."""
    from html import escape as e
    from .report import fotos_credits
    todas = fotos_credits()
    if not todas or f"<p>{todas}</p>" not in page:
        return page
    usadas = set(re.findall(r"fotos/([\w.-]+\.jpg)", page))
    partes = []
    for t, v in sorted(load().items()):
        sl = slug(t)
        fs = ([v] if f"{sl}.jpg" in usadas else []) + [o for k, o in sorted((v.get("otras") or {}).items())
                                                        if f"{sl}--{k}.jpg" in usadas]
        vistos, out = set(), []
        for f in fs:
            k = f.get("url") or (f["autor"], f["lic"])
            if k in vistos:
                continue
            vistos.add(k)
            lic = e(f["lic"]).replace(".", "&#46;")
            if f.get("lic_url"):
                lic = f"<a href='{e(f['lic_url'])}' target='_blank' rel='noopener license'>{lic}</a>"
            aut = f"<a href='{e(f['url'])}' target='_blank' rel='noopener'>{e(f['autor'])}</a>" if f.get("url") else e(f["autor"])
            out.append(f"{aut} ({lic}{', ' + e(f['cambios']) if f.get('cambios') else ''})")
        if out:
            partes.append(f"{e(name(t) or t)}, " + " y ".join(out))
    nuevo = ("<p>Fotos de estadios (Wikimedia Commons y Flickr), que se enseñan recortadas y con el color ajustado: "
             + "; ".join(partes) + ".</p>") if partes else ""
    if "tacto/tiros" in page or 'data-tacto="tiros"' in page or "data-tacto='tiros'" in page:   # la grada del mapa de tiros en 3D
        nuevo += ("<p>Grada del mapa de tiros: <a href='https://commons.wikimedia.org/wiki/File:Anoeta_estadioa_31,_Donostia,_Gipuzkoa,_Euskal_Herria.jpg' "
                  "target='_blank' rel='noopener'>foto de Anoeta de Bhgh543bgf</a>, desenfocada (<a href='https://creativecommons.org/licenses/by-sa/4.0/deed.es' "
                  "target='_blank' rel='noopener license'>CC BY-SA 4&#46;0</a>).</p>")
    page = page.replace(f"<p>{todas}</p>", nuevo)
    if not partes:   # y sin la frase del aviso legal que remite a esos créditos
        page = page.replace(" Fotos de estadios: Wikimedia Commons, con el autor y la licencia de cada una al pie de la página.", "")
    return page
