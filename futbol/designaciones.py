"""Árbitros designados, de la fuente oficial: las designaciones del Comité Técnico de Árbitros (RFEF).

El CTA publica la víspera de cada jornada una noticia por día y liga («Estos son los árbitros para los partidos del
domingo 13 de diciembre en Primera División») con un PDF: fecha, local, visitante, hora, árbitro, asistentes, VAR…
Una designación oficial vale sola (regla de fuentes del 14/12/2026, `fuentes.py`), así que se apunta con
`bajas.set_referee` y el enlace del PDF queda en `data/[segunda/]designaciones.json`.

    python -m futbol [--liga 2] designaciones          # apunta los árbitros de los partidos pendientes
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import tempfile
import unicodedata
from pathlib import Path

from . import bajas, config, db
from .actas import equipo as _equipo

LISTA = "https://rfef.es/es/noticias/arbitros/designaciones"
RAIZ = "https://rfef.es"
UA = "LaboratorioLaLiga/1.0 (proyecto independiente de analisis de futbol; consultas por lotes)"
LIGA = "Segunda División" if config.SEGUNDA else "Primera División"
REGISTRO = config.DATA_DIR / "designaciones.json"
MAX_NOTICIAS = 6


def _n(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s).strip()


def _get(url: str):
    import requests
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
    except requests.RequestException:
        return None
    return r if r.status_code == 200 else None


def noticias() -> list[tuple[str, str]]:
    """(enlace, título) de las últimas noticias de designaciones de la liga, de la más nueva a la más vieja."""
    r = _get(LISTA)
    if r is None:
        return []
    out, vistos = [], set()
    for href, txt in re.findall(r'href="(/es/noticias/designaciones-[^"]+)"[^>]*>(.*?)</a>', r.text, re.S):
        t = html.unescape(re.sub(r"<[^>]+>|\s+", " ", txt)).strip()
        if not t or href in vistos or _n(LIGA) not in _n(t):
            continue
        vistos.add(href)
        out.append((RAIZ + href, t))
    return out[:MAX_NOTICIAS]


def _pdfs(noticia: str) -> list[str]:
    r = _get(noticia)
    if r is None:
        return []
    return sorted({RAIZ + h for h in re.findall(r'href="(/sites/default/files/designaciones[^"]+\.pdf[^"]*)"', r.text, re.I)})


_PARTIDO = re.compile(r"^\s*(\d{2}-\d{2}-\d{4})\s{2,}(.+?)\s{2,}(.+?)(?:\s{2,}(\d{1,2}:\d{2}))?\s*$")


def leer_pdf(url: str) -> list[dict]:
    """Partidos del PDF: fecha (AAAA-MM-DD), local, visitante, hora, árbitro y VAR, tal como los escribe el CTA."""
    r = _get(url)
    if r is None or not r.content.startswith(b"%PDF"):
        return []
    with tempfile.TemporaryDirectory() as d:          # el PDF es de fuera: se lee en una carpeta suya y se borra
        pdf = Path(d) / "designacion.pdf"
        pdf.write_bytes(r.content)
        try:
            txt = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True,
                                 timeout=60).stdout.decode("utf-8", "replace")
        except (OSError, subprocess.SubprocessError):
            return []
    out = []
    for ln in txt.splitlines():
        m = _PARTIDO.match(ln)
        if m:
            dd, mm, aa = m.group(1).split("-")
            out.append({"fecha": f"{aa}-{mm}-{dd}", "local": m.group(2).strip(), "visitante": m.group(3).strip(),
                        "hora": m.group(4) or "", "arbitro": "", "var": ""})
            continue
        if not out:
            continue
        a = re.search(r"(?<![\wº])[ÁA]rbitro:\s*(.+?)(?:\s{2,}|$)", ln)
        if a and not out[-1]["arbitro"]:
            out[-1]["arbitro"] = a.group(1).strip()
        v = re.search(r"(?<!A)VAR:\s*(.+?)(?:\s{2,}|$)", ln)
        if v and not out[-1]["var"]:
            out[-1]["var"] = v.group(1).strip()
    return [p for p in out if p["arbitro"]]


_NOMBRES_PILA = {"juan", "jose", "manuel", "luis", "carlos", "antonio", "francisco", "javier", "miguel", "angel", "alejandro",
                 "david", "daniel", "pablo", "jesus", "pedro", "alberto", "sergio", "ivan", "adrian", "mario", "jorge", "raul",
                 "ruben", "victor", "oscar", "eduardo", "fernando", "ricardo", "alvaro", "guillermo", "ignacio", "maria",
                 "andres", "jaime", "rafael", "isidro", "cesar", "hector", "gonzalo", "diego", "marcos", "enrique"}


# Nombre de pila de los dos árbitros de Primera con el mismo primer apellido, según las listas oficiales del CTA. Nuestra
# base guarda solo apellidos y la designación oficial puede traer el nombre de pila («Francisco José Hernández»): con
# esto se deshace el empate entre «Hernández Maeso» y «Hernández Hernández».
NOMBRE_PILA = {"Hernández Maeso": "Francisco José", "Hernández Hernández": "Alejandro José"}


def nombre_nuestro(rfef: str, conocidos: list[str], recientes: set | None = None) -> str | None:
    """«Luis Bestard» → «Bestard Servera»: el árbitro del histórico (apellidos, como BDFutbol) cuyos apellidos salen en
    el nombre de la RFEF. Si empatan varios («Carlos Muñiz»: Muñiz Muñoz y Muñiz Ruiz), el que pita esta temporada. Si
    no sale en el histórico (un árbitro nuevo), el nombre de la RFEF; si hay varios posibles, None."""
    tk = _n(rfef).split()
    resto = {t for t in tk[1:] if t not in {"de", "del", "la", "los"}}
    puntos = {}
    for c in set(conocidos):
        ct = _n(c).split()
        # Primera guarda apellidos («Bestard Servera»): el primero tiene que salir tras el nombre de pila. Segunda
        # guarda el nombre entero («Alejandro Ojaos Valera»): lo que da la RFEF tras el nombre tiene que estar dentro.
        comun = set(ct) & set(tk)
        if not comun - _NOMBRES_PILA:     # solo coinciden nombres de pila («Juan Manuel Gordillo» no es «Manuel Ruiz»)
            continue
        if ct and (ct[0] in tk[1:] or (resto and resto <= set(ct) and tk[0] in ct)):
            puntos[c] = len(comun)
    if not puntos:
        return rfef                                   # árbitro nuevo: el nombre tal como lo da la RFEF
    top = max(puntos.values())
    cand = [c for c, v in puntos.items() if v == top]
    if len(cand) > 1 and recientes:
        cand = [c for c in cand if c in recientes]
    if len(cand) > 1 and tk:                          # el nombre de pila de la designación deshace el empate
        cand = [c for c in cand if (_n(NOMBRE_PILA.get(c, "")).split() or [None])[0] == tk[0]]
    return cand[0] if len(cand) == 1 else None        # dudoso («Alejandro Hernández»): no se apunta, se mira a mano


def actualizar(verbose: bool = False) -> list[dict]:
    """Apunta el árbitro oficial de cada partido pendiente que ya tenga designación. Devuelve lo apuntado."""
    m = db.load_matches()
    equipos = sorted(set(m.home) | set(m.away))
    conocidos = m.referee.dropna().astype(str).tolist()
    jug = m[m.played]
    recientes = set(jug[jug.season == jug.season.max()].referee.dropna().astype(str)) if len(jug) else set()
    pend = m[~m.played]
    try:
        reg = json.loads(REGISTRO.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        reg = {}
    hechos = []
    for noticia, titulo in noticias():
        for pdf in _pdfs(noticia):
            for p in leer_pdf(pdf):
                h, a = _equipo(p["local"], equipos), _equipo(p["visitante"], equipos)
                if not h or not a:
                    if verbose:
                        print(f"  sin emparejar: {p['local']} - {p['visitante']}")
                    continue
                c = pend[(pend.home == h) & (pend.away == a)]
                if c.empty:
                    continue
                mid = c.sort_values("date").iloc[0].match_id
                nom = nombre_nuestro(p["arbitro"], conocidos, recientes)
                if not nom:
                    print(f"  {h} - {a}: «{p['arbitro']}» puede ser más de un árbitro del histórico; apúntalo con "
                          f"`arbitro \"{h}\" \"<apellidos>\" --fuente {pdf}`")
                    continue
                bajas.set_referee(mid, nom)
                reg[mid] = {"arbitro": nom, "rfef": p["arbitro"], "var": p["var"], "fecha": p["fecha"], "hora": p["hora"],
                            "fuente": pdf, "noticia": noticia}
                hechos.append({"partido": f"{h} - {a}", "arbitro": nom, "rfef": p["arbitro"], "fuente": pdf})
    if hechos:
        REGISTRO.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
    return hechos


def rellenar(paginas: int = 25, verbose: bool = False) -> list[dict]:
    """Árbitro de los partidos YA jugados de la temporada que no lo tienen (en Segunda ESPN no lo da en más de la mitad):
    recorre la lista de designaciones del CTA hacia atrás, página a página, y apunta el de cada partido con su PDF. Es una
    consulta por lotes de una sola vez; después basta `actualizar` antes de cada jornada."""
    m = db.load_matches()
    equipos = sorted(set(m.home) | set(m.away))
    jug = m[m.played]
    tem = jug.season.max()
    falta = jug[(jug.season == tem) & jug.referee.isna()]
    if falta.empty:
        return []
    desde = falta.date.min()
    conocidos = m.referee.dropna().astype(str).tolist()
    recientes = set(jug[jug.season == tem].referee.dropna().astype(str))
    try:
        reg = json.loads(REGISTRO.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        reg = {}
    hechos, vistas = [], set()
    import pandas as pd
    for pg in range(paginas):
        r = _get(LISTA + (f"?page={pg}" if pg else ""))
        if r is None:
            break
        lista = []
        for href, txt in re.findall(r'href="(/es/noticias/designaciones-[^"]+)"[^>]*>(.*?)</a>', r.text, re.S):
            t = html.unescape(re.sub(r"<[^>]+>|\s+", " ", txt)).strip()
            if t and href not in vistas and _n(LIGA) in _n(t):
                vistas.add(href)
                lista.append(RAIZ + href)
        fechas = []
        for noticia in lista:
            for pdf in _pdfs(noticia):
                for p in leer_pdf(pdf):
                    fechas.append(p["fecha"])
                    h, a = _equipo(p["local"], equipos), _equipo(p["visitante"], equipos)
                    if not h or not a:
                        continue
                    f = pd.Timestamp(p["fecha"])
                    c = falta[(falta.home == h) & (falta.away == a) & ((falta.date - f).abs() <= pd.Timedelta(days=1))]
                    if c.empty or c.iloc[0].match_id in reg:
                        continue
                    mid = c.iloc[0].match_id
                    nom = nombre_nuestro(p["arbitro"], conocidos, recientes)
                    if not nom:
                        if verbose:
                            print(f"  {h} - {a}: «{p['arbitro']}» puede ser más de un árbitro; se deja")
                        continue
                    bajas.set_referee(mid, nom)
                    reg[mid] = {"arbitro": nom, "rfef": p["arbitro"], "var": p["var"], "fecha": p["fecha"], "hora": p["hora"],
                                "fuente": pdf, "noticia": noticia}
                    hechos.append({"match_id": mid, "partido": f"{h} - {a}", "arbitro": nom})
        if verbose:
            print(f"  página {pg}: {len(lista)} noticias, {len(hechos)} árbitros apuntados")
        if fechas and min(fechas) < str(desde.date()):
            break
    if hechos:
        REGISTRO.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
        with db.connect() as con:            # para que valga ya, sin esperar al próximo refresco (que lo hace igual)
            con.executemany("UPDATE matches SET referee = ? WHERE match_id = ? AND referee IS NULL",
                            [(x["arbitro"], x["match_id"]) for x in hechos])
    return hechos
