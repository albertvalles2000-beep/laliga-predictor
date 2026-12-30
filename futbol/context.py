"""Entorno del partido: árbitro, calendario real en todas las competiciones, viajes y clima.

Fuentes (todas permiten el acceso automático según su robots.txt; nos identificamos con un
User-Agent propio y cacheamos en disco para no repetir peticiones):
  - BDFutbol: árbitro y estadio de cada partido de LaLiga (una página por temporada).
  - ESPN: calendario de cada equipo en TODAS las competiciones (Liga, Champions, Europa League,
    Conference, Copa, Supercopa) con la ciudad del estadio.
  - Open-Meteo: geocodificación de ciudades y clima por hora (histórico y previsión).
"""
from __future__ import annotations

import json
import math
import re
import time
from html import unescape

import numpy as np
import pandas as pd
import requests

from . import config, db
from .teams import canonical

UA = "laliga-predictor/0.1 (proyecto personal de prediccion)"
SESSION = requests.Session()
SESSION.headers["User-Agent"] = UA
CACHE = config.RAW_DIR / "context"


def _get(url: str, name: str, max_age_s: float | None, kind: str = "json", pause: float = 0.5):
    path = CACHE / name
    if path.exists() and (max_age_s is None or time.time() - path.stat().st_mtime < max_age_s):
        txt = path.read_text(encoding="utf-8")
        return json.loads(txt) if kind == "json" else txt
    for i in range(3):
        try:
            r = SESSION.get(url, timeout=40)
            if r.status_code == 200:
                CACHE.mkdir(parents=True, exist_ok=True)
                txt = r.text
                path.write_text(txt, encoding="utf-8")
                time.sleep(pause)
                return r.json() if kind == "json" else txt
            if r.status_code in (403, 404, 405, 410):   # la web no deja: se usa la copia guardada, si la hay
                break
        except (requests.RequestException, ValueError):
            pass
        time.sleep(2 + 2 * i)
    if path.exists():
        txt = path.read_text(encoding="utf-8")
        return json.loads(txt) if kind == "json" else txt
    return None


# ----------------------------------------------------------------------------
# Árbitros y estadios (BDFutbol)
# ----------------------------------------------------------------------------
_ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
_TXT = lambda s: unescape(re.sub(r"<[^>]+>", " ", s)).strip()


def bdfutbol_season(start_year: int, current: bool = False) -> pd.DataFrame:
    code = f"{start_year}-{(start_year + 1) % 100:02d}"
    html = _get(f"https://www.bdfutbol.com/es/t/t{code}.html", f"bdf_{code}.html",
                12 * 3600 if current else None, kind="text", pause=2.0)
    if not html:
        return pd.DataFrame()
    rows = []
    for md, tr in re.findall(r"<tr[^>]*data-jornada='(\d+)'[^>]*>(.*?)</tr>", html, re.S):
        tds = _CELL.findall(tr)
        if len(tds) < 6:
            continue
        date = _TXT(tds[0])
        if not re.match(r"\d{2}/\d{2}/\d{4}", date):
            continue
        ref_m = re.search(r"href='\.\./r/r(\d+)\.html'>([^<]+)<", tds[5])
        rows.append({"date": pd.to_datetime(date, dayfirst=True), "home": canonical(_TXT(tds[1])),
                     "away": canonical(_TXT(tds[3])), "stadium": _TXT(tds[4]),
                     "referee": unescape(ref_m.group(2)).strip() if ref_m else None,
                     "referee_id": ref_m.group(1) if ref_m else None, "matchday_bdf": int(md)})
    return pd.DataFrame(rows)


def _calendario_guardado(code: str) -> pd.DataFrame:
    """Copia del calendario de Segunda que va en el repositorio (`data/segunda/calendario.json`). BDFutbol responde 403 a
    algunos servidores: en un entorno nuevo, sin copia local, Segunda se quedaba sin las jornadas que faltan (29/12/2026)."""
    path = config.DATA_DIR / "calendario.json"
    if not path.exists():
        return pd.DataFrame()
    d = json.loads(path.read_text(encoding="utf-8"))
    if d.get("temporada") != code:
        return pd.DataFrame()
    df = pd.DataFrame(d["partidos"], columns=["jornada", "home", "away", "fecha"])
    df["fecha"] = pd.to_datetime(df.fecha, errors="coerce")
    return df[["home", "away", "jornada", "fecha"]]


def _guarda_calendario(code: str, df: pd.DataFrame) -> None:
    if len(df) < 400:   # incompleto: no pisa la copia buena
        return
    filas = [[int(r.jornada), r.home, r.away, None if pd.isna(r.fecha) else f"{r.fecha:%Y-%m-%d}"]
             for r in df.sort_values(["jornada", "home"]).itertuples()]
    txt = '{"temporada": "%s", "partidos": [\n%s\n]}\n' % (code, ",\n".join(json.dumps(f, ensure_ascii=False) for f in filas))
    path = config.DATA_DIR / "calendario.json"
    if not path.exists() or path.read_text(encoding="utf-8") != txt:
        path.write_text(txt, encoding="utf-8")


def calendario_segunda(start_year: int) -> pd.DataFrame:
    """Calendario oficial de Segunda (BDFutbol): jornada de cada partido, jugado o por jugar. La fecha de un
    aplazado es la original, así que de aquí solo se toma el número de jornada. Si BDFutbol no responde, la copia guardada."""
    code = f"{start_year}-{(start_year + 1) % 100:02d}"
    html = _get(f"https://www.bdfutbol.com/es/t/t{code}2a.html", f"bdf_{code}_2a.html", 12 * 3600, kind="text", pause=2.0)
    if not html:
        return _calendario_guardado(code)
    rows = []
    for md, tr in re.findall(r"<tr[^>]*data-jornada='(\d+)'[^>]*>(.*?)</tr>", html, re.S):
        tds = _CELL.findall(tr)
        if len(tds) < 4 or not _TXT(tds[1]) or not _TXT(tds[3]):
            continue
        fecha = pd.to_datetime(_TXT(tds[0]), format="%d/%m/%Y", errors="coerce")
        rows.append({"home": canonical(_TXT(tds[1])), "away": canonical(_TXT(tds[3])), "jornada": int(md), "fecha": fecha})
    df = pd.DataFrame(rows)
    if len(df) < 400:
        return _calendario_guardado(code)
    _guarda_calendario(code, df)
    return df


def _misma_temporada(key: pd.DataFrame) -> pd.DataFrame:
    """Una fila por partido: la de su misma temporada (la que empieza en agosto) y la fecha más cercana. Antes valía
    cualquiera a menos de 200 días y se elegía por orden alfabético: si el mismo partido se jugaba en mayo y en agosto, los
    dos se quedaban con el mismo árbitro (128 casos comprobados con ESPN el 29/12/2026)."""
    d = (key.date - key.date_r).abs()
    ano = lambda s: (s - pd.DateOffset(months=7)).dt.year      # noqa: E731
    ok = key.date_r.notna() & (ano(key.date) == ano(key.date_r)) & (d <= pd.Timedelta(days=200))
    return key[ok].assign(_d=d[ok]).sort_values("_d").drop_duplicates("match_id").drop(columns="_d")


def _arbitros_guardados(matches: pd.DataFrame, nuevos: pd.DataFrame) -> pd.DataFrame:
    """Árbitro de cada partido de Primera: lo que da BDFutbol y, donde falte, la copia del repositorio
    (`data/arbitros_hist.json`, desde 2015-16), que se completa con lo nuevo. Sin ella, un entorno nuevo al que BDFutbol
    le responda 403 perdía el historial de los árbitros (29/12/2026)."""
    path = config.DATA_DIR / "arbitros_hist.json"
    hist = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    m = matches[["match_id", "season", "date", "home", "away"]]
    if not nuevos.empty:
        k = m.merge(nuevos.dropna(subset=["referee"])[["home", "away", "date", "referee"]], on=["home", "away"], suffixes=("", "_r"))
        k = _misma_temporada(k)
        k = k[k.season >= "2015-16"]
        junto = {**hist, **dict(zip(k.match_id, k.referee))}
        if junto != hist:
            path.write_text(json.dumps(junto, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    falta = m[m.match_id.isin(hist)].copy()
    if not nuevos.empty:
        tiene = set(k.match_id)
        falta = falta[~falta.match_id.isin(tiene)]
    falta["referee"] = falta.match_id.map(hist)
    falta["stadium"] = None
    frames = [f for f in (nuevos, falta[["date", "home", "away", "referee", "stadium"]]) if not f.empty]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def referees(matches: pd.DataFrame, current_start: int) -> pd.DataFrame:
    if config.SEGUNDA:   # BDFutbol no publica los árbitros de Segunda: se toman de los resúmenes de ESPN
        tb = db.load_table("team_box")
        if tb is None or tb.empty or "referee" not in tb:
            return pd.DataFrame()
        r = tb.dropna(subset=["referee"]).drop_duplicates("match_id")[["match_id", "referee"]]
        r = r.merge(matches[["match_id", "date", "home", "away"]], on="match_id")
        return r.drop(columns="match_id").assign(stadium=None)
    first = int(matches.season.str[:4].astype(int).min())
    frames = [bdfutbol_season(y, current=(y >= current_start - 1)) for y in range(first, current_start + 1)]
    frames = [f for f in frames if not f.empty]
    return _arbitros_guardados(matches, pd.concat(frames, ignore_index=True) if frames else pd.DataFrame())


# ----------------------------------------------------------------------------
# Calendario en todas las competiciones (ESPN)
# ----------------------------------------------------------------------------
ESPN = "https://site.api.espn.com/apis/site/v2/sports/soccer"
OFFICIAL = {"LALIGA", "UEFA Champions League", "UEFA Europa League", "UEFA Europa Conference League",
            "UEFA Conference League", "Copa del Rey", "Spanish Supercopa", "UEFA Super Cup",
            "FIFA Club World Cup", "Spanish LALIGA", "LaLiga"}
EURO = {"UEFA Champions League", "UEFA Europa League", "UEFA Europa Conference League", "UEFA Conference League",
        "UEFA Super Cup", "FIFA Club World Cup"}


def espn_team_ids(years: range) -> dict[str, str]:
    ids = {}
    for y in years:
        d = _get(f"{ESPN}/{config.ESPN_LEAGUE}/scoreboard?dates={y}&limit=1000", f"espn_sb_{y}.json",
                 None if y < pd.Timestamp.today().year else 86400)
        for e in (d or {}).get("events", []):
            for c in e["competitions"][0]["competitors"]:
                ids[canonical(c["team"]["displayName"])] = c["team"]["id"]
    return ids


def _rival(op: dict, teams_ids: dict[str, str]) -> str:
    """Rival por id de ESPN (equipo de la liga) o, si no lo es, su nombre de ESPN tal cual: `canonical` confunde a los
    rivales de Copa y Europa («Atlético Paso» → Atlético de Madrid, «Sporting CP» → Sporting Gijón)."""
    t = (op or {}).get("team") or {}
    return {v: k for k, v in teams_ids.items()}.get(t.get("id")) or (t.get("displayName") or "").strip()


FIXTURE_LIGAS = {"esp.1": "LALIGA", "esp.2": "LALIGA 2", "esp.copa_del_rey": "Copa del Rey",
                 "uefa.champions": "UEFA Champions League", "uefa.europa": "UEFA Europa League",
                 "uefa.europa.conf": "UEFA Conference League"}


def _fixtures_pendientes(teams_ids: dict[str, str], rows: list[dict], current_start: int) -> list[dict]:
    """Partidos aún por jugar de la temporada en curso. El calendario `all/teams/.../schedule` solo trae los jugados:
    sin esto, antes de un partido «juega en Europa después» y «días hasta el siguiente» salían siempre vacíos (en el
    entrenamiento, con partidos ya jugados, sí estaban: sesgo entre entrenar y predecir)."""
    desde = pd.Timestamp(f"{current_start}-07-01")
    jugadas = {}
    for r in rows:
        if r["date"] >= desde:
            jugadas.setdefault(r["team"], set()).add(r["competition"])
    out = []
    now = pd.Timestamp.now(tz="UTC").tz_convert(None)
    for team, tid in teams_ids.items():
        comps = " ".join(jugadas.get(team, set())).lower()
        ligas = [config.ESPN_LEAGUE] + [lg for lg, clave in (("esp.copa_del_rey", "copa del rey"), ("uefa.champions", "champions"),
                                                            ("uefa.europa", "europa league"), ("uefa.europa.conf", "conference"))
                                        if clave in comps]
        for lg in dict.fromkeys(ligas):
            d = _get(f"{ESPN}/{lg}/teams/{tid}/schedule?fixture=true", f"espn_fix_{lg}_{tid}.json", 6 * 3600, pause=0.2)
            for e in (d or {}).get("events", []):
                comp = e["competitions"][0]
                if ((comp.get("status") or {}).get("type") or {}).get("completed"):
                    continue
                fecha = pd.Timestamp(e["date"]).tz_convert(None)
                if fecha < now - pd.Timedelta(hours=6):
                    continue
                me = [c for c in comp["competitors"] if c["team"]["id"] == tid]
                op = [c for c in comp["competitors"] if c["team"]["id"] != tid]
                if not me or not op:
                    continue
                v = comp.get("venue") or {}
                out.append({"team": team, "date": fecha, "competition": FIXTURE_LIGAS.get(lg, lg),
                            "home": me[0].get("homeAway") == "home", "opponent": _rival(op[0], teams_ids),
                            "city": (v.get("address") or {}).get("city"), "country": (v.get("address") or {}).get("country")})
    return out


def espn_schedules(teams_ids: dict[str, str], seasons: range, current_start: int) -> pd.DataFrame:
    rows = []
    for team, tid in teams_ids.items():
        for y in seasons:
            d = _get(f"{ESPN}/all/teams/{tid}/schedule?season={y}", f"espn_sched_{tid}_{y}.json",
                     6 * 3600 if y >= current_start else None, pause=0.2)
            for e in (d or {}).get("events", []):
                lg = (e.get("league") or {}).get("name") or (e.get("league") or {}).get("abbreviation") or ""
                comp = e["competitions"][0]
                me = [c for c in comp["competitors"] if c["team"]["id"] == tid]
                op = [c for c in comp["competitors"] if c["team"]["id"] != tid]
                if not me or not op:
                    continue
                v = comp.get("venue") or {}
                rows.append({"team": team, "date": pd.Timestamp(e["date"]).tz_convert(None), "competition": lg,
                             "home": me[0].get("homeAway") == "home", "opponent": _rival(op[0], teams_ids),
                             "city": (v.get("address") or {}).get("city"), "country": (v.get("address") or {}).get("country")})
    rows += _fixtures_pendientes(teams_ids, rows, current_start)
    df = pd.DataFrame(rows).drop_duplicates(["team", "date"])
    df["official"] = df.competition.isin(OFFICIAL) | df.competition.str.contains("LALIGA|Champions|Europa|Conference|Copa del Rey|Supercopa", case=False, regex=True)
    df["euro"] = df.competition.isin(EURO) | df.competition.str.contains("Champions|Europa|Conference|Super Cup|Club World", case=False, regex=True)
    return df[df.official].sort_values(["team", "date"]).reset_index(drop=True)


# ----------------------------------------------------------------------------
# Ciudades, distancias y clima (Open-Meteo)
# ----------------------------------------------------------------------------
TEAM_CITY = {
    "Alavés": "Vitoria-Gasteiz", "Albacete": "Albacete", "Almería": "Almería", "Athletic Club": "Bilbao",
    "Atlético de Madrid": "Madrid", "Barcelona": "Barcelona", "Real Betis": "Sevilla", "Cádiz": "Cádiz",
    "Celta de Vigo": "Vigo", "Compostela": "Santiago de Compostela", "Córdoba": "Córdoba", "Eibar": "Eibar",
    "Elche": "Elche", "Espanyol": "Cornellà de Llobregat", "Extremadura": "Almendralejo", "Getafe": "Getafe",
    "Gimnàstic": "Tarragona", "Girona": "Girona", "Granada": "Granada", "Hércules": "Alicante", "Huesca": "Huesca",
    "Deportivo": "A Coruña", "Las Palmas": "Las Palmas de Gran Canaria", "Leganés": "Leganés", "Lleida": "Lleida",
    "Levante": "Valencia", "Logroñés": "Logroño", "Málaga": "Málaga", "Mallorca": "Palma", "Mérida": "Mérida",
    "Murcia": "Murcia", "Numancia": "Soria", "Osasuna": "Pamplona", "Real Oviedo": "Oviedo", "Real Madrid": "Madrid",
    "Recreativo": "Huelva", "Salamanca": "Salamanca", "Racing": "Santander", "Sevilla": "Sevilla",
    "Real Sociedad": "San Sebastián", "Sporting Gijón": "Gijón", "Tenerife": "Santa Cruz de Tenerife",
    "Valencia": "Valencia", "Valladolid": "Valladolid", "Rayo Vallecano": "Madrid", "Villarreal": "Villarreal",
    "Xerez": "Jerez de la Frontera", "Zaragoza": "Zaragoza",
    "Alcorcón": "Alcorcón", "Amorebieta": "Amorebieta-Etxano", "Andorra": "Andorra la Vella", "Burgos": "Burgos",
    "Cartagena": "Cartagena", "Castellón": "Castellón de la Plana", "Celta B": "Vigo", "Ceuta": "Ceuta",
    "Cultural Leonesa": "León", "Eldense": "Elda", "Racing Ferrol": "Ferrol", "Fuenlabrada": "Fuenlabrada",
    "Ibiza": "Ibiza", "Lugo": "Lugo", "Mirandés": "Miranda de Ebro", "Ponferradina": "Ponferrada",
    "Sabadell": "Sabadell", "Real Sociedad B": "San Sebastián", "Villarreal B": "Villarreal",
}


PAIS_ISO = {"spain": "ES", "españa": "ES", "andorra": "AD", "england": "GB", "scotland": "GB", "wales": "GB", "northern ireland": "GB",
            "germany": "DE", "france": "FR", "italy": "IT", "portugal": "PT", "netherlands": "NL", "belgium": "BE", "switzerland": "CH",
            "austria": "AT", "greece": "GR", "turkey": "TR", "türkiye": "TR", "denmark": "DK", "sweden": "SE", "norway": "NO",
            "poland": "PL", "czechia": "CZ", "czech republic": "CZ", "croatia": "HR", "serbia": "RS", "ukraine": "UA", "russia": "RU",
            "romania": "RO", "hungary": "HU", "bulgaria": "BG", "cyprus": "CY", "israel": "IL", "azerbaijan": "AZ", "kazakhstan": "KZ",
            "slovakia": "SK", "slovenia": "SI", "ireland": "IE", "republic of ireland": "IE", "finland": "FI", "monaco": "MC",
            "usa": "US", "united states": "US", "saudi arabia": "SA", "morocco": "MA"}


# Equipos cuya ciudad el buscador coloca mal o no encuentra: coordenadas fijas (comprobadas el 7/12/2026 en el mismo
# buscador con el nombre oficial). «Villarreal» devolvía una aldea de Badajoz, a 600 km de Vila-real: todos los viajes
# del Villarreal y el tiempo de sus partidos en casa salían de allí. «Amorebieta-Etxano» no devolvía nada.
TEAM_COORD = {"Villarreal": (39.938, -0.101), "Villarreal B": (39.938, -0.101), "Amorebieta": (43.217, -2.733)}
# Sedes que ESPN escribe de una forma que el buscador no conoce → nombre que sí conoce. Lo que no está aquí y no se
# encuentra («Asturias», «Cantabria», «Valle de Aranguren») se queda sin coordenadas: ese viaje no se cuenta.
CITY_ALIAS = {"andorra la vieja": "Andorra la Vella", "orense": "Ourense", "villagarcía de arosa": "Vilagarcía de Arousa",
              "l´hospitalet de llobregat, barcelona": "L'Hospitalet de Llobregat", "bodø/glimt": "Bodø"}


def geocode(city, country=None) -> tuple[float, float] | None:
    if not isinstance(city, str) or not city.strip():
        return None
    city = CITY_ALIAS.get(city.strip().lower(), city)
    country = country if isinstance(country, str) else None
    key = re.sub(r"[^a-z0-9]+", "_", f"{city}_{country or ''}".lower())
    d = _get(f"https://geocoding-api.open-meteo.com/v1/search?name={requests.utils.quote(city)}&count=5&language=es",
             f"geo_{key}.json", None, pause=0.2)
    res = (d or {}).get("results") or []
    if country:
        code = PAIS_ISO.get(country.strip().lower())
        if code:
            # ESPN da el país en inglés («Spain») y el buscador responde en español: se compara el código del país.
            # Antes no coincidía nunca y Córdoba, León, Mérida, Cartagena o Zamora salían en América (6/12/2026).
            ok = {code, "AD"} if code == "ES" else {code}
            res = [r for r in res if r.get("country_code") in ok]      # sin coincidencia: desconocida, no otro continente
        else:
            pref = [r for r in res if (r.get("country") or "").lower().startswith(country.lower()[:4])]
            res = pref or res
    if not res:
        return None
    return float(res[0]["latitude"]), float(res[0]["longitude"])


def km(a, b) -> float:
    if a is None or b is None:
        return np.nan
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def team_coords() -> dict[str, tuple[float, float]]:
    out = {}
    for t, c in TEAM_CITY.items():
        g = TEAM_COORD.get(t) or geocode(c, "España")
        if g:
            out[t] = g
    return out


WX_STATE = {"blocked": False}


def _fetch_json(url: str):
    if WX_STATE["blocked"]:
        return None
    for i in range(3):
        try:
            r = SESSION.get(url, timeout=90)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 429:
                # cupo de Open-Meteo: si es el diario, se deja para la próxima ejecución
                if "daily" in r.text.lower() or "day" in r.text.lower() or i == 2:
                    WX_STATE["blocked"] = True
                    return None
                time.sleep(65)
                continue
            if r.status_code in (400, 403, 404):
                return None
        except (requests.RequestException, ValueError):
            pass
        time.sleep(5 + 5 * i)
    return None


WX_VARS = "temperature_2m,precipitation,wind_speed_10m"


def weather_at(coord: tuple[float, float], kickoffs: pd.Series) -> pd.DataFrame:
    """Clima en cada hora de inicio (UTC): temperatura, lluvia (3 h) y viento. Histórico vía
    archivo de Open-Meteo y previsión para los próximos 16 días. Solo se guardan las horas
    de partido, no la serie completa."""
    lat, lon = round(coord[0], 2), round(coord[1], 2)
    today = pd.Timestamp.today().normalize()
    ko = pd.to_datetime(kickoffs).dt.floor("h")
    out = []
    hist = ko[ko < today - pd.Timedelta(days=6)]
    if len(hist):
        d = _fetch_json(f"https://archive-api.open-meteo.com/v1/archive?latitude={lat}&longitude={lon}"
                        f"&start_date={hist.min():%Y-%m-%d}&end_date={hist.max():%Y-%m-%d}&hourly={WX_VARS}&timezone=GMT")
        if d and "hourly" in d:
            out.append(pd.DataFrame(d["hourly"]))
        time.sleep(12.0)   # cada petición larga pesa mucho en el cupo por minuto de Open-Meteo
    if (ko >= today - pd.Timedelta(days=7)).any():
        f = _fetch_json(f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&hourly={WX_VARS}"
                        f"&past_days=7&forecast_days=16&timezone=GMT")
        if f and "hourly" in f:
            out.append(pd.DataFrame(f["hourly"]))
    if not out:
        return pd.DataFrame()
    w = pd.concat(out, ignore_index=True)
    w["time"] = pd.to_datetime(w["time"])
    w = w.drop_duplicates("time", keep="last").set_index("time").sort_index()
    w["rain3"] = w.precipitation.rolling(3, min_periods=1).sum()
    idx = w.index.get_indexer(ko, method="nearest", tolerance=pd.Timedelta(hours=2))
    res = pd.DataFrame({"ko": ko.to_numpy()})
    ok = idx >= 0
    for col, src in (("wx_temp", "temperature_2m"), ("wx_rain", "rain3"), ("wx_wind", "wind_speed_10m")):
        vals = np.full(len(ko), np.nan)
        vals[ok] = w[src].to_numpy()[idx[ok]]
        res[col] = vals
    return res


WX_COLS = ["match_id", "wx_temp", "wx_rain", "wx_wind"]


def _clima_guardado() -> pd.DataFrame:
    """El clima ya pedido: la caché y, si el entorno es nuevo, la copia del repositorio (rehacerla entera agota el cupo
    diario de Open-Meteo). La caché manda si las dos tienen el partido."""
    partes = [pd.read_csv(p) for p in (config.DATA_DIR / "clima.csv", CACHE / "wx_matches.csv") if p.exists()]
    if not partes:
        return pd.DataFrame(columns=WX_COLS)
    d = pd.concat(partes, ignore_index=True).reindex(columns=WX_COLS).dropna(subset=["wx_temp"])
    return d.drop_duplicates("match_id", keep="last")


def clima_partidos(m: pd.DataFrame) -> pd.DataFrame:
    """Clima de cada partido desde 2014-15 (`m` lleva `ko`, la hora de inicio). Pide lo que falta y guarda lo ya jugado."""
    coords = team_coords()
    old = _clima_guardado()
    today = pd.Timestamp.today().normalize()
    # se reutiliza lo histórico; lo reciente/futuro (previsión) se vuelve a pedir
    fijo = set(m[m.date < today - pd.Timedelta(days=7)].match_id)
    keep = old[old.match_id.isin(fijo)]
    need = m[(m.season.str[:4].astype(int) >= 2014) & ~m.match_id.isin(keep.match_id)]
    new = []
    # primero lo próximo (previsión) y luego el histórico que falte, temporada a temporada
    need = need.assign(_fut=need.date >= today - pd.Timedelta(days=7)).sort_values(["_fut", "date"], ascending=[False, False])
    for team, g in need.groupby("home", sort=False):
        c = coords.get(team)
        if c is None or WX_STATE["blocked"]:
            continue
        wres = weather_at(c, g.ko)
        if not wres.empty:
            new.append(pd.DataFrame({"match_id": g.match_id.to_numpy(), "wx_temp": wres.wx_temp.to_numpy(),
                                     "wx_rain": wres.wx_rain.to_numpy(), "wx_wind": wres.wx_wind.to_numpy()}))
    allwx = pd.concat([keep] + new, ignore_index=True) if new else keep
    if allwx.empty:
        return pd.DataFrame(columns=WX_COLS).astype({c: float for c in WX_COLS[1:]})
    CACHE.mkdir(parents=True, exist_ok=True)
    allwx.to_csv(CACHE / "wx_matches.csv", index=False)
    copia = allwx[allwx.match_id.isin(fijo)].dropna(subset=["wx_temp"]).sort_values("match_id")
    if len(copia) >= len(keep):
        copia.round(1).to_csv(config.DATA_DIR / "clima.csv", index=False)
    return allwx


# ----------------------------------------------------------------------------
# Variables de contexto por partido
# ----------------------------------------------------------------------------
def build(matches: pd.DataFrame, current_start: int, verbose: bool = True) -> pd.DataFrame:
    """Tabla por match_id con variables de contexto (NaN donde no hay dato)."""
    from .recap import kickoff_utc
    m = matches.copy()
    m["ko"] = kickoff_utc(m).dt.tz_convert(None)
    m["ko"] = m["ko"].fillna(m.date + pd.Timedelta(hours=19))
    out = pd.DataFrame({"match_id": m.match_id})

    # 1) árbitro
    try:
        refs = referees(m, current_start)
        if not refs.empty:
            r = refs.drop_duplicates(["home", "away", "date"])
            key = m[["match_id", "home", "away", "date"]].merge(r, on=["home", "away"], how="left", suffixes=("", "_r"))
            key = _misma_temporada(key)
            out = out.merge(key[["match_id", "referee", "stadium"]], on="match_id", how="left")
            if verbose:
                print(f"[contexto] árbitro conocido en {out.referee.notna().sum()} partidos")
    except Exception as ex:
        print(f"[aviso] árbitros no disponibles: {ex}")

    # 2) calendario real en todas las competiciones (desde 2014-15)
    try:
        y0 = max(2014, int(m.season.str[:4].astype(int).min()))
        ids = espn_team_ids(range(y0, current_start + 2))
        teams = set(m[m.season.str[:4].astype(int) >= y0].home)
        sched = espn_schedules({t: i for t, i in ids.items() if t in teams}, range(y0, current_start + 1), current_start)
        coords = team_coords()
        city_c = {}
        def ccoord(city, country):
            if not city:
                return None
            k = (city, country)
            if k not in city_c:
                city_c[k] = geocode(city, country)
            return city_c[k]
        feats = []
        by_team = {t: g.reset_index(drop=True) for t, g in sched.groupby("team")}
        for r in m.itertuples():
            row = {"match_id": r.match_id}
            for side, team in (("h", r.home), ("a", r.away)):
                g = by_team.get(team)
                if g is None or r.season[:4] < str(y0):
                    continue
                d = g.date.to_numpy()
                ko = np.datetime64(r.ko)
                i_prev = np.searchsorted(d, ko - np.timedelta64(6, "h")) - 1
                i_next = np.searchsorted(d, ko + np.timedelta64(6, "h"))
                if i_prev >= 0:
                    row[f"{side}_rest_all"] = min((ko - d[i_prev]) / np.timedelta64(1, "D"), 30)
                    row[f"{side}_prev_euro"] = float(g.euro.iloc[i_prev] and (ko - d[i_prev]) / np.timedelta64(1, "D") <= 8)
                    # kilómetros del último viaje (si jugó fuera)
                    pv = g.iloc[i_prev]
                    row[f"{side}_prev_trip_km"] = 0.0 if pv.home else km(coords.get(team), ccoord(pv.city, pv.country))
                if i_next < len(d):
                    row[f"{side}_next_all"] = min((d[i_next] - ko) / np.timedelta64(1, "D"), 30)
                    row[f"{side}_next_euro"] = float(g.euro.iloc[i_next] and (d[i_next] - ko) / np.timedelta64(1, "D") <= 8)
                w14 = (d >= ko - np.timedelta64(14, "D")) & (d < ko - np.timedelta64(6, "h"))
                row[f"{side}_games14_all"] = float(w14.sum())
                row[f"{side}_euro30"] = float(((d >= ko - np.timedelta64(30, "D")) & (d < ko) & g.euro.to_numpy()).sum())
                trips = g[w14 & ~g.home.to_numpy()]
                # un viaje a una sede sin coordenadas no se cuenta (antes dejaba toda la suma sin dato: `nan or 0` es nan)
                row[f"{side}_km14"] = float(np.nansum([km(coords.get(team), ccoord(t.city, t.country)) for t in trips.itertuples()]))
            row["a_travel_km"] = km(coords.get(r.away), coords.get(r.home))
            feats.append(row)
        out = out.merge(pd.DataFrame(feats), on="match_id", how="left")
        if verbose:
            print(f"[contexto] calendario completo de {len(by_team)} equipos ({len(sched)} partidos oficiales)")
    except Exception as ex:
        print(f"[aviso] calendario ESPN no disponible: {ex}")

    # 3) clima a la hora del partido en la ciudad del local (desde 2014-15; caché por partido)
    try:
        wx = clima_partidos(m)
        out = out.merge(wx, on="match_id", how="left")
        if verbose:
            print(f"[contexto] clima en {out.wx_temp.notna().sum()} partidos"
                  + (" (cupo diario de Open-Meteo agotado: se completará en próximas ejecuciones)" if WX_STATE["blocked"] else ""))
    except Exception as ex:
        print(f"[aviso] clima no disponible: {ex}")
    return out
