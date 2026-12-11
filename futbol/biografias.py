"""De dónde viene cada jugador (respaldo de Wikidata, ver futbol/wikidata.py): nacionalidad, edad, altura, peso y su
trayectoria por clubes y ligas de todo el mundo, y su selección, de la API pública de ESPN (la misma fuente que el resto de datos de jugadores, con el
mismo User-Agent honesto y sin prisas). ESPN no publica el lugar de nacimiento: no se muestra.

Se guarda en data/jugadores_bio.json (y los nombres de equipos y ligas en data/espn_equipos.json) y solo se piden
los jugadores que falten: la biografía apenas cambia."""
from __future__ import annotations

import json
import re
import time

from . import config
from .espn import SESSION

BIO = config.ROOT / "data" / "jugadores_bio.json"
EQUIPOS = config.ROOT / "data" / "espn_equipos.json"
V3 = "https://site.web.api.espn.com/apis/common/v3/sports/soccer/esp.1/athletes/{id}"
LOG = "https://sports.core.api.espn.com/v2/sports/soccer/athletes/{id}/statisticslog"

# ligas de clubes que se enseñan (las demás entradas son copas, amistosos o competiciones europeas)
LIGAS = {"esp.1": "Primera", "esp.2": "Segunda", "esp.3": "Primera RFEF", "eng.1": "Premier League", "eng.2": "Championship",
         "eng.3": "League One", "ita.1": "Serie A", "ita.2": "Serie B", "ger.1": "Bundesliga", "ger.2": "2. Bundesliga",
         "fra.1": "Ligue 1", "fra.2": "Ligue 2", "por.1": "Liga Portugal", "por.2": "Liga Portugal 2", "ned.1": "Eredivisie",
         "ned.2": "Eerste Divisie", "bel.1": "Liga belga", "tur.1": "Superliga turca", "sco.1": "Premiership escocesa",
         "gre.1": "Superliga griega", "sui.1": "Superliga suiza", "aut.1": "Bundesliga austriaca", "den.1": "Superliga danesa",
         "nor.1": "Eliteserien", "swe.1": "Allsvenskan", "rus.1": "Liga rusa", "ukr.1": "Liga ucraniana", "cyp.1": "Liga chipriota",
         "isr.1": "Liga israelí", "ksa.1": "Liga saudí", "qat.1": "Liga catarí", "uae.1": "Liga de Emiratos", "usa.1": "MLS",
         "mex.1": "Liga MX", "arg.1": "Liga argentina", "bra.1": "Brasileirão", "uru.1": "Liga uruguaya", "col.1": "Liga colombiana",
         "chi.1": "Liga chilena", "ecu.1": "Liga ecuatoriana", "par.1": "Liga paraguaya", "per.1": "Liga peruana",
         "ven.1": "Liga venezolana", "jpn.1": "J1 League", "chn.1": "Superliga china", "aus.1": "A-League", "rou.1": "Liga rumana",
         "cro.1": "Liga croata", "srb.1": "Superliga serbia", "pol.1": "Ekstraklasa", "cze.1": "Liga checa", "irl.1": "Liga irlandesa"}
AÑO_NATURAL = ("usa.", "mex.", "arg.", "bra.", "uru.", "col.", "chi.", "ecu.", "par.", "per.", "ven.", "jpn.", "chn.",
               "nor.", "swe.", "irl.")   # ligas que se juegan por años, no por temporadas
def es_seleccion(slug: str) -> bool:
    """Competiciones de selecciones (las de clubes, como la Europa League o la Libertadores, no)."""
    if slug.startswith("fifa.") and not slug.startswith(("fifa.cwc", "fifa.intercontinental")):
        return True
    return bool(re.match(r"^(uefa\.(euro($|q|_)|nations)|caf\.(nations|cup_of_nations)|conmebol\.america|"
                         r"concacaf\.(gold|nations)|afc\.(asian|asiancup))", slug))
TORNEO = {"fifa.world": "Mundial", "uefa.euro": "Eurocopa", "conmebol.america": "Copa América", "caf.nations": "Copa África",
          "concacaf.gold": "Copa Oro", "afc.asian.cup": "Copa Asia", "uefa.nations": "Liga de Naciones"}
PAIS = {"Spain": "España", "France": "Francia", "Portugal": "Portugal", "Brazil": "Brasil", "Argentina": "Argentina",
        "Uruguay": "Uruguay", "Morocco": "Marruecos", "Ghana": "Ghana", "Senegal": "Senegal", "Nigeria": "Nigeria",
        "Cameroon": "Camerún", "Ivory Coast": "Costa de Marfil", "Côte d'Ivoire": "Costa de Marfil", "Mali": "Malí",
        "Algeria": "Argelia", "Tunisia": "Túnez", "Egypt": "Egipto", "Germany": "Alemania", "Italy": "Italia",
        "England": "Inglaterra", "Netherlands": "Países Bajos", "Belgium": "Bélgica", "Croatia": "Croacia", "Serbia": "Serbia",
        "Switzerland": "Suiza", "Austria": "Austria", "Denmark": "Dinamarca", "Sweden": "Suecia", "Norway": "Noruega",
        "Poland": "Polonia", "Czechia": "Chequia", "Czech Republic": "Chequia", "Slovakia": "Eslovaquia", "Slovenia": "Eslovenia",
        "Hungary": "Hungría", "Romania": "Rumanía", "Greece": "Grecia", "Turkey": "Turquía", "Türkiye": "Turquía",
        "Ukraine": "Ucrania", "Russia": "Rusia", "Georgia": "Georgia", "Armenia": "Armenia", "Albania": "Albania",
        "Kosovo": "Kosovo", "Bosnia-Herzegovina": "Bosnia", "Bosnia and Herzegovina": "Bosnia", "Montenegro": "Montenegro",
        "North Macedonia": "Macedonia del Norte", "Iceland": "Islandia", "Ireland": "Irlanda", "Republic of Ireland": "Irlanda",
        "Scotland": "Escocia", "Wales": "Gales", "Northern Ireland": "Irlanda del Norte", "United States": "Estados Unidos",
        "USA": "Estados Unidos", "Mexico": "México", "Canada": "Canadá", "Colombia": "Colombia", "Venezuela": "Venezuela",
        "Ecuador": "Ecuador", "Peru": "Perú", "Paraguay": "Paraguay", "Chile": "Chile", "Bolivia": "Bolivia",
        "Japan": "Japón", "South Korea": "Corea del Sur", "Korea Republic": "Corea del Sur", "China PR": "China",
        "Australia": "Australia", "Equatorial Guinea": "Guinea Ecuatorial", "Guinea": "Guinea", "Guinea-Bissau": "Guinea-Bisáu",
        "Cape Verde": "Cabo Verde", "Cape Verde Islands": "Cabo Verde", "Gabon": "Gabón", "DR Congo": "RD Congo",
        "Congo DR": "RD Congo", "Burkina Faso": "Burkina Faso", "Gambia": "Gambia", "Angola": "Angola", "Mozambique": "Mozambique",
        "Dominican Republic": "República Dominicana", "Honduras": "Honduras", "Costa Rica": "Costa Rica", "Panama": "Panamá",
        "Cuba": "Cuba", "Haiti": "Haití", "Jamaica": "Jamaica", "Israel": "Israel", "Iran": "Irán", "Iraq": "Irak",
        "Saudi Arabia": "Arabia Saudí", "Finland": "Finlandia", "Luxembourg": "Luxemburgo", "Andorra": "Andorra",
        "Lithuania": "Lituania", "Latvia": "Letonia", "Estonia": "Estonia", "Belarus": "Bielorrusia", "Moldova": "Moldavia",
        "Bulgaria": "Bulgaria", "Cyprus": "Chipre", "Malta": "Malta", "Venezuela ": "Venezuela", "Sierra Leone": "Sierra Leona",
        "Togo": "Togo", "Benin": "Benín", "Zambia": "Zambia", "Zimbabwe": "Zimbabue", "South Africa": "Sudáfrica",
        "Kenya": "Kenia", "Tanzania": "Tanzania", "Uganda": "Uganda", "Mauritania": "Mauritania", "Comoros": "Comoras",
        "Philippines": "Filipinas", "Indonesia": "Indonesia", "New Zealand": "Nueva Zelanda", "Curaçao": "Curazao",
        "Suriname": "Surinam", "Guatemala": "Guatemala", "El Salvador": "El Salvador", "Nicaragua": "Nicaragua",
        "Basque Country": "Euskadi", "Catalonia": "Cataluña", "Galicia": "Galicia", "Andalusia": "Andalucía"}
POSICION = {"Goalkeeper": "Portero", "Defender": "Defensa", "Midfielder": "Centrocampista", "Forward": "Delantero"}


def _load(path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _get(url: str) -> dict | None:
    for i in range(3):
        try:
            r = SESSION.get(url, timeout=20)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return None
        except Exception:
            pass
        time.sleep(1.5 * (i + 1))
    return None


def _nombre_equipo(ref: str, cache: dict) -> str:
    tid = re.search(r"teams/(\d+)", ref).group(1)
    if tid not in cache:
        d = _get(ref.replace("http://", "https://")) or {}
        cache[tid] = d.get("displayName") or d.get("name") or ""
    return cache[tid]


def pais(x: str) -> str:
    """Nombre en español; las categorías inferiores, «España sub-21»."""
    m = re.match(r"^(.+?) U(\d\d)$", x or "")
    if m:
        return f"{PAIS.get(m.group(1), m.group(1))} sub-{m.group(2)}"
    return PAIS.get(x, x)


def temporada(slug: str, año: int) -> str:
    return str(año) if slug.startswith(AÑO_NATURAL) else f"{año}-{(año + 1) % 100:02d}"


def ficha(pid: str, eq: dict) -> dict | None:
    """Biografía y trayectoria de un jugador (dos consultas más los equipos que aún no se conocían)."""
    a = (_get(V3.format(id=pid)) or {}).get("athlete")
    if not a:
        return None
    out = {"nac": pais(a.get("citizenship") or ""), "fn": (a.get("dateOfBirth") or "")[:10] or None,
           "pos": POSICION.get((a.get("position") or {}).get("name"), None)}
    if not out["fn"] and a.get("displayDOB"):   # «15/6/1994»
        d, m, y = (a["displayDOB"].split("/") + ["", "", ""])[:3]
        out["fn"] = f"{y}-{int(m):02d}-{int(d):02d}" if y else None
    h = re.match(r"(\d+)' (\d+)", a.get("displayHeight") or "")
    out["cm"] = round((int(h.group(1)) * 12 + int(h.group(2))) * 2.54) if h else None
    w = re.match(r"(\d+)", a.get("displayWeight") or "")
    out["kg"] = round(int(w.group(1)) * 0.4536) if w else None
    log = _get(LOG.format(id=pid)) or {}
    clubes, sel = [], {}
    for en in log.get("entries", []):
        mm = re.search(r"leagues/([^/]+)/seasons/(\d+)", en.get("season", {}).get("$ref", ""))
        if not mm:
            continue
        slug, año = mm.group(1), int(mm.group(2))
        equipos = [s["team"]["$ref"] for s in en.get("statistics", []) if s.get("type") == "team" and s.get("team")]
        if slug in LIGAS:
            for ref in equipos:
                clubes.append({"t": temporada(slug, año), "a": año, "e": _nombre_equipo(ref, eq), "l": LIGAS[slug]})
        elif es_seleccion(slug) and equipos:
            nm = _nombre_equipo(equipos[0], eq)
            if nm:
                s = sel.setdefault(nm, {"torneos": set(), "desde": año})
                s["desde"] = min(s["desde"], año)
                base = next((v for k, v in TORNEO.items() if slug.startswith(k) and "qual" not in slug and "worldq" not in slug), None)
                if base:
                    s["torneos"].add(f"{base} {año}")
    vistos, unicos = set(), []
    for c in sorted(clubes, key=lambda c: (c["a"], c["e"])):
        if (c["t"], c["e"], c["l"]) not in vistos and c["e"]:
            vistos.add((c["t"], c["e"], c["l"]))
            unicos.append({k: v for k, v in c.items() if k != "a"})
    out["cl"] = unicos
    # selección absoluta (la que no es sub-x) primero
    out["sel"] = [{"e": pais(k), "desde": v["desde"], "t": sorted(v["torneos"])}
                  for k, v in sorted(sel.items(), key=lambda kv: (" U" in kv[0], kv[1]["desde"]))]
    return out


MEZCLA = "La fecha de nacimiento no cuadra con su trayectoria: ESPN mezcla a dos jugadores con el mismo nombre."


def _año(v) -> int | None:
    m = re.match(r"^(\d{4})", str(v or ""))
    return int(m[1]) if m else None


def coherencia(b: dict, base: tuple[int, int] | None = None) -> str:
    """¿Cuadra la fecha de nacimiento con lo que jugó? ESPN junta a veces a dos jugadores del mismo nombre en una ficha
    (Andrés Fernández, portero del Almería: nacido en 1998, en Chile, y en la liga uruguaya desde 2006).
    `base`: (primera, última) temporada en que juega en nuestra base de Primera y Segunda.
    «ok»; «trayectoria» (las temporadas de ESPN empiezan antes de los 15 años, pero Wikidata tiene a un futbolista con
    ese nombre y esa fecha: valen los datos personales, no la trayectoria de ESPN) o «descartar» (no vale nada)."""
    by = _año(b.get("fn"))
    if not by:
        return "ok"
    if base and (base[0] - by < 15 or base[1] - by > 45):     # en Primera o Segunda con 14 años, o con 46
        return "descartar"
    ys = [a for c in b.get("cl") or [] if (a := _año(c.get("t")))]
    if ys and min(ys) - by < 15:                                # en una liga de mayores antes de los 15 años
        return "trayectoria" if (b.get("wd") or {}).get("q") else "descartar"
    return "ok"


def depurar(bio: dict, bases: dict | None = None) -> list[str]:
    """Aplica `coherencia` a lo guardado: lo que no vale se marca como descartado (así no se vuelve a pedir ni lo usa
    ninguna página, tampoco las banderas) y a lo que solo falla la trayectoria se le quita. Devuelve los ids tocados."""
    tocados = []
    for pid, b in bio.items():
        if not isinstance(b, dict) or not b or b.get("descartado"):
            continue
        c = coherencia(b, (bases or {}).get(pid))
        if c == "descartar":
            bio[pid] = {"descartado": MEZCLA}
            tocados.append(pid)
        elif c == "trayectoria" and (b.get("cl") or b.get("sel")):
            b["cl"], b["sel"] = [], []
            tocados.append(pid)
    return tocados


def bases() -> dict[str, tuple[int, int]]:
    """id → (primera, última) temporada con minutos en nuestra base de Primera y Segunda."""
    import sqlite3
    out: dict = {}
    for path in (config.ROOT / "data" / "futbol.db", config.ROOT / "data" / "segunda" / "futbol.db"):
        if not path.exists():
            continue
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as con:
            for pid, a, z in con.execute("SELECT player_id, MIN(substr(match_id, 1, 4)), MAX(substr(match_id, 1, 4)) FROM player_stats "
                                         "WHERE minutes > 0 GROUP BY player_id"):
                k, a, z = str(pid), int(a), int(z)
                o = out.get(k)
                out[k] = (min(a, o[0]), max(z, o[1])) if o else (a, z)
    return out


def actualizar(ids: list[str], pausa: float = 0.25, verbose: bool = True) -> int:
    """Pide la biografía de los jugadores que falten. Devuelve cuántos se han añadido."""
    bio, eq = _load(BIO), _load(EQUIPOS)
    falta = [str(i) for i in ids if str(i) not in bio]
    n = 0
    bs = bases() if falta else {}
    for k, pid in enumerate(falta, 1):
        f = ficha(pid, eq)
        if f and coherencia(f, bs.get(pid)) == "descartar":
            f = {"descartado": MEZCLA}
        bio[pid] = f or {}
        n += bool(f)
        time.sleep(pausa)
        if k % 50 == 0 or k == len(falta):
            BIO.write_text(json.dumps(bio, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            EQUIPOS.write_text(json.dumps(eq, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            if verbose:
                print(f"  {k}/{len(falta)} jugadores · {len(eq)} equipos conocidos", flush=True)
    return n


def cargar() -> dict:
    return _load(BIO)


def actualizar_actuales(pausa: float = 0.25) -> int:
    """Biografía de los jugadores de esta temporada (Primera y Segunda) que aún no la tengan."""
    import sqlite3
    ids = set()
    for path in (config.ROOT / "data" / "futbol.db", config.ROOT / "data" / "segunda" / "futbol.db"):
        if path.exists():
            with sqlite3.connect(path) as con:
                ult = con.execute("SELECT MAX(substr(match_id, 1, 7)) FROM player_stats").fetchone()[0]
                ids |= {str(r[0]) for r in con.execute("SELECT DISTINCT player_id FROM player_stats WHERE match_id LIKE ?", (f"{ult}%",))}
    n = actualizar(sorted(ids), pausa=pausa, verbose=False)
    print(f"Biografías nuevas (ESPN): {n}")
    try:   # y lo de Wikidata (lugar de nacimiento, cantera, selecciones) para los que aún no lo tengan
        from . import wikidata
        print(f"Emparejados en Wikidata: {wikidata.actualizar(solo_faltan=True, verbose=False)}")
    except Exception as ex:
        print(f"[aviso] Wikidata: {ex}")
    return n
