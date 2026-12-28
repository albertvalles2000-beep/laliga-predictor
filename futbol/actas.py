"""Actas públicas del Comité de Disciplina de la RFEF (una por jornada) para contrastar las tarjetas.

Cada jornada la RFEF publica un PDF con los amonestados y las suspensiones de Primera y de Segunda. Aquí se descarga
(una petición por jornada, con nuestro agente de usuario, y se guarda el texto en data[/segunda]/actas/), se lee y se
compara con el recuento de ESPN jugador a jugador:

- amonestado en el acta y sin amarilla en ESPN  → falta una (+1);
- amarilla en ESPN y sin amonestación en el acta → sobra una (−1), salvo que viera la roja en ese partido.

Solo se aplica solo lo que no deja dudas: el nombre del acta casa con un único jugador del equipo y todas las líneas del
equipo en esa jornada han casado. Lo demás se lista como «por mirar» en `python -m futbol [--liga 2] tarjetas` y en
`comprobar`. Las correcciones apuntadas a mano (tarjetas_correcciones.json) mandan sobre las automáticas.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
import unicodedata

import pandas as pd

from . import config, db

DIR = config.DATA_DIR / "actas"
META = DIR / "indice.json"
BASE = "https://rfef.es/sites/default/files/sanciones/"
UA = "LaboratorioLaLiga/1.0 (proyecto independiente de analisis de futbol; consultas por lotes)"
PREF = "Segunda_Division" if config.SEGUNDA else "Primera_Division"
REINTENTO = 20 * 3600          # un acta que no está no se vuelve a pedir hasta pasadas 20 horas
MAX_POR_PASADA = 6

# club del acta → nombre nuestro, cuando no sale solo de las palabras
CLUB = {"rc celta fortuna": "Celta B", "real sociedad de futbol sad b": "Real Sociedad B", "real sociedad de futbol": "Real Sociedad",
        "rc celta de vigo": "Celta de Vigo", "club atletico de madrid": "Atlético de Madrid", "athletic club": "Athletic Club",
        "real racing club de santander": "Racing", "rc deportivo": "Deportivo", "rcd espanyol de barcelona": "Espanyol",
        "real sporting de gijon": "Sporting Gijón", "rayo vallecano de madrid": "Rayo Vallecano", "real betis balompie": "Real Betis",
        "real madrid cf": "Real Madrid", "fc barcelona": "Barcelona", "real oviedo": "Real Oviedo", "real valladolid cf": "Valladolid",
        "club atletico osasuna": "Osasuna", "deportivo alaves": "Alavés", "albacete balompie": "Albacete", "ad ceuta fc": "Ceuta",
        "ce sabadell fc": "Sabadell", "fc andorra": "Andorra", "ud las palmas": "Las Palmas", "ud almeria": "Almería",
        "cd castellon": "Castellón", "cd leganes": "Leganés", "cd eldense": "Eldense", "cd tenerife": "Tenerife"}
_PALABRAS_CLUB = {"cf", "fc", "cd", "ud", "sd", "rcd", "rc", "ad", "ce", "sad", "club", "de", "real", "futbol", "balompie", "b"}


def _n(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s).strip()


def _tok(s: str) -> set:
    return {t for t in _n(s).split() if len(t) > 1}


def _meta() -> dict:
    try:
        return json.loads(META.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _urls(j: int) -> list[str]:
    return [f"{BASE}{PREF}_J{j}.pdf", f"{BASE}{PREF}_J_{j}.pdf", f"{BASE}{PREF}_J_{j}_0.pdf", f"{BASE}{PREF}_J{j}_0.pdf"]


def _temporada() -> str:
    m = db.load_matches()
    y = int(str(m[m.played].season.max())[:4])
    return f"{y}-{y + 1}"


def descargar(j: int) -> str | None:
    """Baja el acta de la jornada `j` y guarda su texto. Devuelve el enlace o None si no está publicada."""
    import requests
    DIR.mkdir(parents=True, exist_ok=True)
    meta = _meta()
    for u in _urls(j):
        try:
            r = requests.get(u, headers={"User-Agent": UA}, timeout=30)
        except requests.RequestException:
            continue
        if r.status_code != 200 or not r.content.startswith(b"%PDF"):
            if r.status_code in (403, 429):          # nos piden parar: no se insiste
                break
            continue
        pdf = DIR / f"J{j}.pdf"
        pdf.write_bytes(r.content)
        try:
            txt = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, timeout=60).stdout.decode("utf-8", "replace")
        except (OSError, subprocess.SubprocessError):
            txt = ""
        pdf.unlink(missing_ok=True)
        if "AMONESTACI" not in txt.upper() and "SUSPENSI" not in txt.upper():
            continue
        if not re.search(r"Temporada:\s*" + _temporada(), txt):   # los nombres de fichero se repiten de un año a otro
            continue
        (DIR / f"J{j}.txt").write_text(txt, encoding="utf-8")
        meta[str(j)] = {"url": u, "visto": int(time.time())}
        META.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        return u
    meta[str(j)] = {"url": None, "visto": int(time.time())}
    META.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return None


_LINEA = re.compile(r'^\s*([^"(),]+,[^"()]*?)(?:\s*"([^"]*)")?\s*\((.+?)\s*\)\s*$')   # el alias entre comillas no siempre está


def leer(j: int) -> dict | None:
    """{"jornada", "fecha" (del acuerdo), "url", "amonestados": [...], "suspensiones": [...]} del acta guardada."""
    f = DIR / f"J{j}.txt"
    if not f.exists():
        return None
    txt = f.read_text(encoding="utf-8")
    m = re.search(r"ADOPTADOS EL (\d{2})-(\d{2})-(\d{4})", txt)
    fecha = f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None
    m = re.search(r"JORNADA:\s*\d+\s*\((\d{2})-(\d{2})-(\d{4})\)", txt)
    dia = f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None
    cuerpo = txt.split("II-ENTRENADORES")[0]
    amon, susp, sec, izq, der = [], [], "", "", ""

    def cierra():
        nonlocal izq, der
        mm = _LINEA.match(re.sub(r"\s+", " ", izq)) if izq else None
        if mm and sec and not sec.startswith("AMONEST"):
            d = re.sub(r"\s+", " ", der).strip()
            n = re.match(r"(\d+) partidos? de suspensi", d)
            susp.append({"nombre": mm.group(1).strip(), "alias": (mm.group(2) or "").strip(), "club": mm.group(3).strip(),
                         "partidos": int(n.group(1)) if n else 0, "motivo": d, "seccion": sec})
        izq, der = "", ""

    for ln in cuerpo.splitlines():
        if "Real Federación Española" in ln or "COMUNICACION PUBLICA" in ln or "COMITÉ DE DISCIPLINA" in ln:
            continue
        t = re.match(r"^\s*\d+\.-\s*(.+?)\s*$", ln)
        if t:
            cierra()
            sec = t.group(1).upper()
            continue
        if not ln.strip() or not sec:
            continue
        if sec.startswith("AMONEST"):
            mm = _LINEA.match(ln)
            if mm:
                amon.append({"nombre": mm.group(1).strip(), "alias": (mm.group(2) or "").strip(), "club": mm.group(3).strip()})
            continue
        ind = len(ln) - len(ln.lstrip())
        if ind > 20:                                   # solo la columna de la derecha (motivo que sigue)
            der += " " + ln.strip()
            continue
        partes = re.split(r"\s{3,}", ln.strip(), maxsplit=1)
        if izq.rstrip().endswith(")") and ("," in partes[0] or '"' in partes[0]):
            cierra()
        if not izq and der:
            der = ""
        izq += " " + partes[0]
        if len(partes) > 1:
            der += " " + partes[1]
    cierra()
    for x in susp:                                     # quien cumple ciclo vio amarilla esa jornada y solo sale en esta sección
        if "ACUMULACI" in x["seccion"] and not any(y["nombre"] == x["nombre"] and y["club"] == x["club"] for y in amon):
            amon.append({"nombre": x["nombre"], "alias": x["alias"], "club": x["club"]})
    return {"jornada": j, "fecha": fecha, "dia": dia, "url": (_meta().get(str(j)) or {}).get("url"),
            "amonestados": amon, "suspensiones": susp}


def equipo(club: str, equipos: list[str]) -> str | None:
    k = _n(club)
    if k in CLUB:
        return CLUB[k] if CLUB[k] in equipos else None
    tk = _tok(club) - _PALABRAS_CLUB
    cand = [e for e in equipos if (_tok(e) - _PALABRAS_CLUB) and (_tok(e) - _PALABRAS_CLUB) <= tk]
    return max(cand, key=len) if cand else None


def _pref(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def _sin_h(s: str) -> str:
    return s.replace("h", "")          # «Christian» y «Cristian», «Jhon» y «Jon»


def emparejar(ent: dict, plantilla: list[str]) -> str | None:
    """Jugador nuestro (nombre de ESPN) que es el del acta, solo si es el único que casa con claridad."""
    ap, _, nom = ent["nombre"].partition(",")
    S, G, AL = _tok(ap), _tok(nom), _tok(ent.get("alias", ""))
    primero = (_n(ap).split() or [""])[0]              # el primer apellido pesa más que el segundo
    notas = []
    for p in plantilla:
        P = _tok(p)
        if not P:
            continue
        if (len(P) >= 2 and P <= (G | AL)) or (AL and P <= AL):   # «Lamine Yamal» va como nombre de pila; «Juanjo», como alias
            notas.append((4.0 if P == AL else 3.0, p))
            continue
        ape = 0.0
        for t in P:
            for x in S:
                if t == x:
                    ape = max(ape, 2.5 if x == primero else 2.0)
                elif min(len(t), len(x)) >= 5 and (t in x or x in t):
                    ape = max(ape, 2.0 if len(P) == 1 else 1.5)
                elif _pref(t, x) >= 4:
                    ape = max(ape, 1.0)
        alias = 1.5 if P & AL or any(min(len(t), len(x)) >= 4 and (t in x or x in t) for t in P for x in AL) else 0.0
        nombre = 1.0 if any(t == x or _pref(t, x) >= 4 or _sin_h(t) == _sin_h(x) for t in P for x in G | AL) else 0.0
        if ape == 2.0 and not alias and not nombre and len(S) >= 2 and not (P & {primero}):
            continue        # solo el segundo apellido: «CARRACEDO GARCIA, CHRISTIAN» no es «Eder García» (14/12/2026)
        if (ape >= 1 or alias) and ape + alias + nombre >= 2:
            notas.append((ape + alias + nombre, p))
    if not notas:
        return None
    notas.sort(reverse=True)
    if len(notas) > 1 and notas[0][0] - notas[1][0] < 1.0:
        return None
    return notas[0][1]


def _datos():
    matches = db.load_matches()
    ps = db.load_table("player_stats")
    season = matches[matches.played].season.max()
    pl = matches[matches.played & (matches.season == season)][["match_id", "date", "matchday", "home", "away"]]
    p = ps[ps.match_id.isin(set(pl.match_id))]
    return pl, p


def actualizar(verbose: bool = False) -> list[int]:
    """Descarga las actas de las jornadas jugadas que falten (pocas por pasada). Devuelve las jornadas nuevas."""
    pl, _ = _datos()
    meta, ahora, nuevas, n = _meta(), time.time(), [], 0
    ult = pd.to_datetime(pl.date).groupby(pl.matchday).max()
    for j in sorted(int(x) for x in pl.matchday.dropna().unique()):
        m = meta.get(str(j))
        if (DIR / f"J{j}.txt").exists() or (m and not m.get("url") and ahora - m.get("visto", 0) < REINTENTO):
            continue
        if (pd.Timestamp.now() - ult[j]).days < 2:     # el Comité se reúne unos días después de la jornada
            continue
        if n >= MAX_POR_PASADA:
            break
        n += 1
        u = descargar(j)
        if u:
            nuevas.append(j)
        if verbose:
            print(f"  acta J{j}: {u or 'no publicada (o con otro nombre)'}")
        time.sleep(1.0)
    return nuevas


APODOS = DIR / "apodos.json"


def _apodos() -> dict:
    try:
        return json.loads(APODOS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def contraste() -> dict:
    """{"ajustes": [...seguros, en el formato de tarjetas_correcciones], "dudas": [...], "jornadas": [...leídas],
    "sin_acta": [...], "suspensiones": [...de la última acta]}"""
    pl, p = _datos()
    equipos = sorted(set(pl.home) | set(pl.away))
    plantilla = {t: sorted(g.player.dropna().unique()) for t, g in p.groupby("team")}
    jornadas = sorted(int(x) for x in pl.matchday.dropna().unique())
    actas_ = {j: a for j in jornadas if (a := leer(j))}
    apodos, nuevos = _apodos(), False

    def quien_es(t, e, g=None):
        k = f"{t}|{e['nombre']}"
        if apodos.get(k) in plantilla.get(t, []):
            return apodos[k]
        if g is not None:                              # primero entre los que jugaron ese partido
            q = emparejar(e, sorted(g[g.yellowCards.fillna(0) > 0].player)) or emparejar(e, sorted(g.player))
            if q:
                return q
        return emparejar(e, plantilla.get(t, []))

    def partidos(j, a):
        ref = pd.Timestamp(a["dia"] or a["fecha"])
        pj = pl[pl.matchday == j]
        por_eq, raros = {}, []
        for e in a["amonestados"]:
            t = equipo(e["club"], equipos)
            (por_eq.setdefault(t, []) if t else raros).append(e)
        for t in equipos:
            mt = pj[(pj.home == t) | (pj.away == t)]
            if mt.empty or abs((pd.Timestamp(mt.iloc[0].date) - ref).days) > 4:   # aplazado: esta acta no es la de su partido
                continue
            g = p[(p.match_id == mt.iloc[0].match_id) & (p.team == t)]
            if not g.empty:
                yield t, str(mt.iloc[0].date)[:10], g, por_eq.get(t, [])
        for e in raros:
            yield None, None, None, [e]

    for j, a in actas_.items():                        # 1.ª pasada: apodos por descarte (uno sin casar a cada lado)
        for t, dia, g, ents in partidos(j, a):
            if t is None:
                continue
            sin = [e for e in ents if quien_es(t, e, g) is None]
            casados = {quien_es(t, e, g) for e in ents} - {None}
            libres = sorted(set(g[g.yellowCards.fillna(0) > 0].player) - casados - set(g[g.redCards.fillna(0) > 0].player))
            if len(sin) == 1 and len(libres) == 1:
                apodos[f"{t}|{sin[0]['nombre']}"] = libres[0]
                nuevos = True
    if nuevos:
        DIR.mkdir(parents=True, exist_ok=True)
        APODOS.write_text(json.dumps(apodos, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")

    ajustes, dudas, ultima = [], [], None
    for j, a in actas_.items():
        ultima = a
        for t, dia, g, ents in partidos(j, a):
            if t is None:
                dudas.append({"jornada": j, "equipo": ents[0]["club"], "jugador": ents[0]["nombre"], "tipo": "club sin reconocer",
                              "fuente": a["url"]})
                continue
            en_espn = set(g[g.yellowCards.fillna(0) > 0].player)
            rojas = set(g[g.redCards.fillna(0) > 0].player)
            casados, limpio = set(), True
            for e in ents:
                quien = quien_es(t, e, g)
                if quien is None:
                    limpio = False
                    dudas.append({"jornada": j, "equipo": t, "jugador": f"{e['nombre']} «{e['alias']}»", "fecha": dia,
                                  "tipo": "amonestado en el acta que no sé a quién corresponde", "fuente": a["url"]})
                    continue
                casados.add(quien)
            mas, menos, banq = [], [], []
            for quien in sorted(casados - en_espn):
                d = {"equipo": t, "jugador": quien, "fecha": dia, "ajuste": 1, "auto": True, "jornada": j,
                     "motivo": f"El acta de la jornada {j} recoge una amonestación que ESPN no apunta", "fuente": a["url"]}
                if quien in set(g.player):
                    mas.append(d)
                else:                                  # amonestado sin jugar (banquillo): ESPN no tiene fila suya ese día
                    banq.append({**d, "sin_fila": True, "match_id": g.match_id.iloc[0],
                                 "motivo": f"El acta de la jornada {j} recoge una amonestación en el banquillo, que ESPN no apunta"})
            for quien in sorted(en_espn - casados - rojas):
                menos.append({"equipo": t, "jugador": quien, "fecha": dia, "ajuste": -1, "auto": True, "jornada": j,
                              "motivo": f"ESPN apunta una amarilla que el acta de la jornada {j} no recoge", "fuente": a["url"]})
            if banq and (menos or not limpio):         # ¿banquillo, o ESPN se la dio a otro? Se mira a mano
                limpio = False
                dudas += [{**d, "tipo": "amonestado en el acta sin haber jugado, y ESPN da una amarilla a otro: ¿es la misma?"} for d in banq]
            else:
                ajustes += banq
            if not ents and menos:                     # el equipo no sale en el acta: no es la de su partido
                dudas += [{**d, "tipo": "el acta no trae a este equipo: no se toca"} for d in menos]
            elif not limpio:
                dudas += [{**d, "tipo": "amarilla de ESPN que no veo en el acta (hay nombres del acta sin casar)"} for d in menos]
                ajustes += mas
            elif mas and menos:                        # puede ser un nombre mal casado: se mira a mano
                dudas += [{**d, "tipo": "en el mismo partido el acta da una a uno y ESPN a otro: ¿es el mismo jugador?"} for d in mas + menos]
            else:
                ajustes += mas + menos
    leidas = sorted(actas_)
    return {"ajustes": ajustes, "dudas": dudas, "jornadas": leidas, "sin_acta": [j for j in jornadas if j not in leidas],
            "suspensiones": [{**x, "equipo": equipo(x["club"], equipos), "jornada": ultima["jornada"], "fuente": ultima["url"]}
                             for x in (ultima or {}).get("suspensiones", [])]}


_MEM: dict = {}


def ajustes() -> list[dict]:
    """Ajustes seguros para sanciones.status(). No sale a internet: solo lee las actas ya guardadas."""
    try:
        clave = tuple(sorted((f.name, f.stat().st_mtime_ns) for f in DIR.glob("J*.txt")))
    except OSError:
        return []
    if not clave:
        return []
    if _MEM.get("clave") != clave:
        try:
            _MEM["v"] = contraste()["ajustes"]
        except Exception:
            _MEM["v"] = []
        _MEM["clave"] = clave
    return _MEM["v"]


def ciclo(team: str, jornada, equipos: list[str], plantilla: list[str]) -> set | None:
    """Quién cumple ciclo de amarillas según el acta de esa jornada (nombres nuestros). None si no hay acta, no trae al
    equipo o algún nombre no se puede casar: entonces vale el recuento. Con acta, manda ella (Isaac Romero, 28/12/2026)."""
    try:
        a = leer(int(jornada))
    except (TypeError, ValueError):
        return None
    if not a or not any(equipo(x["club"], equipos) == team for x in a["amonestados"]):
        return None
    out = set()
    for s in a["suspensiones"]:
        if "ACUMULACI" in s["seccion"] and equipo(s["club"], equipos) == team:
            jug = emparejar(s, plantilla)
            if not jug:
                return None
            out.add(jug)
    return out


RESUMEN = DIR / "contraste.json"


def guardar() -> dict:
    """Deja el contraste en data[/segunda]/actas/contraste.json (lo leen las comprobaciones)."""
    c = contraste()
    DIR.mkdir(parents=True, exist_ok=True)
    RESUMEN.write_text(json.dumps({"hecho": pd.Timestamp.now(tz="Europe/Madrid").isoformat(timespec="minutes"), **c},
                                  ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return c


def informe(c: dict | None = None) -> str:
    c = c or contraste()
    L = [f"Actas leídas: jornadas {', '.join(map(str, c['jornadas'])) or 'ninguna'}."]
    if c["sin_acta"]:
        L.append(f"Sin acta (no publicada, con otro nombre o partido aplazado): jornadas {', '.join(map(str, c['sin_acta']))}.")
    L.append(f"\nAjustes que se aplican solos ({len(c['ajustes'])}):")
    for a in c["ajustes"]:
        L.append(f"  J{a['jornada']} {a['equipo']} · {a['jugador']}: {'+1' if a['ajuste'] > 0 else '−1'} ({a['motivo']})")
    L.append(f"\nPor mirar a mano ({len(c['dudas'])}):")
    for d in c["dudas"]:
        L.append(f"  J{d['jornada']} {d['equipo']} · {d['jugador']}: {d['tipo']} · {d.get('fuente') or ''}")
    if c["suspensiones"]:
        L.append(f"\nSuspensiones del acta de la jornada {c['suspensiones'][0]['jornada']}:")
        for s in c["suspensiones"]:
            L.append(f"  {s['equipo'] or s['club']} · {s['alias'] or s['nombre']}: {s['motivo'][:110]}")
    return "\n".join(L)


# ----------------------------------------------------------------------------------------- sanciones del Comité como bajas
def _motivo_baja(s: dict) -> str:
    sec, d = s.get("seccion", "").upper(), s.get("motivo", "").lower()
    if "ACUMULACI" in sec:
        m = "Sancionado por acumulación de amarillas"
    elif "DOBLE" in sec or "doble amonestaci" in d:
        m = "Sancionado por doble amarilla"
    elif "expulsión directa" in d or "expulsion directa" in d or "violenta" in d:
        m = "Sancionado por roja directa"
    else:
        m = "Sancionado por el Comité de Competición"
    return m + (f" ({s['partidos']} partidos)" if s.get("partidos", 0) > 1 else "")


def sanciones_pendientes(jornadas: int = 2) -> list[dict]:
    """Suspensiones de las últimas actas que aún no se han cumplido y no están en las bajas: equipo, jugador (nombre
    nuestro), pos, importancia, motivo, hasta (día del último partido que se pierde) y fuente (el acta)."""
    from . import bajas
    from .analysis import group
    from .convocatoria import mismo
    matches, ps = db.load_matches(), db.load_table("player_stats")
    season = matches[matches.played].season.max()
    cur = matches[matches.season == season]
    equipos = sorted(set(cur.home) | set(cur.away))
    psn = ps[ps.match_id.isin(set(cur.match_id))]
    hechas = [j for j in sorted({int(k) for k, v in _meta().items() if k.isdigit() and (v or {}).get("url")})][-jornadas:]
    ya = bajas.load()
    out = []
    for j in hechas:
        a = leer(j)
        if not a or not a.get("url"):
            continue
        for s in a["suspensiones"]:
            n = s.get("partidos") or 0
            t = equipo(s["club"], equipos)
            if n < 1 or not t:
                continue
            dia = pd.Timestamp(a.get("dia") or a.get("fecha"))
            mt = cur[(cur.home == t) | (cur.away == t)].copy()
            d = pd.to_datetime(mt.date)
            mt["d"] = d.dt.tz_localize(None) if d.dt.tz is not None else d
            jugados = mt[mt.played & (mt.d.dt.normalize() > dia.normalize())]
            resto = n - len(jugados)
            prox = mt[~mt.played].sort_values("d")
            if resto < 1 or prox.empty:
                continue                               # ya cumplida
            ult = prox.iloc[min(resto, len(prox)) - 1].d
            p = psn[psn.team == t]
            jug = emparejar(s, sorted(set(p.player)))
            if not jug:
                out.append({"equipo": t, "jugador": None, "acta": s["nombre"], "fuente": a["url"]})
                continue
            if any(b["equipo"] == bajas.canonical(t) and mismo(b["jugador"], jug) for b in ya):
                continue
            pj = p[p.player == jug]
            nt = max(1, len(set(p.match_id)))
            tit = pj.starter.fillna(False).astype(bool).sum() / nt if len(pj) else 0
            pos = pj.pos.dropna().mode()
            g = group(pos.iloc[0]) if len(pos) else "MED"
            out.append({"equipo": t, "jugador": jug, "acta": s["nombre"], "pos": g,
                        "importancia": "clave" if tit >= 0.85 else "titular" if tit >= 0.5 else "rotacion",
                        "motivo": _motivo_baja(s), "hasta": ult.strftime("%Y-%m-%d"), "fuente": a["url"], "jornada": j})
    return out
