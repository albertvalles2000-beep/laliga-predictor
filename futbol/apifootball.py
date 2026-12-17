"""API-Football (api-sports.io, plan gratis) en el prepartido: árbitro designado, cuotas reales y aviso de bajas.

Aprobado por el usuario el 13/12/2026 («sí» a conectarla empezando por árbitro y cuotas, y las bajas solo como aviso).

- La clave la pone el proxy de la red (está en los «Network secrets» del entorno): aquí no se lee ni se escribe ninguna.
- Plan gratis: 100 peticiones al día y 10 por minuto. Se gasta como mucho `MAX_DIA` al día (contador en
  `data/apifootball/uso.json`, compartido por las dos ligas) y se espera `PAUSA_S` entre peticiones.
- Por liga y temporada actual no deja; por fecha y por partido sí. Una petición por día trae todos los partidos del mundo
  (unos 800 kB) con el árbitro designado; se guarda en caché unas horas.
- Árbitro: solo se apunta si el partido no tiene ya uno puesto a mano; el nombre se pasa al formato del histórico
  («Díaz de Mera») cuando se reconoce.
- Cuotas: las de Bet365 si las da; si no, la mediana de las casas. Se guardan en `cuotas_api.json` de la liga y
  `picks.real_odds` las usa antes que las de football-data. En la web no se nombra ninguna casa.
- Bajas (solo Primera; en Segunda no hay): no se apunta ninguna. Las que da y no están en `bajas.json` salen como aviso
  (`avisos_bajas.json` y en pantalla) para buscar la fuente y el motivo antes de apuntarlas.
"""
from __future__ import annotations

import json
import os
import re
import statistics
import time
import unicodedata

import pandas as pd
import requests

from . import claves, config

# Apagada el 13/12/2026: API-Football suspende las cuentas gratis que llaman desde un proxy de salida compartido (como
# este entorno en la nube). Se enciende cuando la web tenga servidor propio con IP dedicada (entonces se levanta sola la
# suspensión, según su soporte). Decisión del usuario: esperar a la web en vez de pagar ahora.
# Con la web en el servidor propio se enciende con LAB_APIFOOTBALL=1 (sin la variable sigue apagada); la clave va en
# APIFOOTBALL_KEY (cabecera x-apisports-key, futbol/claves.py) porque allí no hay proxy que la ponga.
ACTIVA = os.environ.get("LAB_APIFOOTBALL", "").strip() == "1"
BASE = "https://v3.football.api-sports.io"
DIR = config.ROOT / "data" / "apifootball"          # contador y caché, comunes a las dos ligas
USO = DIR / "uso.json"
BLOQUEO = DIR / "bloqueo.json"                      # cuenta suspendida o sin acceso: no se insiste en unas horas
BLOQUEO_H = 6
CACHE = DIR / "cache"
CUOTAS = config.DATA_DIR / "cuotas_api.json"
AVISOS = config.DATA_DIR / "avisos_bajas.json"
LEAGUE = {"1": 140, "2": 141}                       # Primera, Segunda (Liga F es 142)
MAX_DIA = 70                                         # de 100: deja margen para pruebas y reintentos
PAUSA_S = 6.5                                        # 10 por minuto como máximo
FIX_MAX_AGE = 3 * 3600                               # la lista del día vale tres horas
ODDS_MAX_AGE = 1800
BET365 = 8

SESSION = requests.Session()
SESSION.headers["User-Agent"] = "laliga-predictor/0.1"
SESSION.headers.update(claves.cabecera("v3.football.api-sports.io"))   # sin la variable, la pone el proxy
_last = [0.0]


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z ]+", " ", s).strip()


def _uso() -> dict:
    try:
        return json.loads(USO.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def restantes() -> int:
    hoy = pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d")
    return MAX_DIA - int(_uso().get(hoy, 0))


def _get(path: str, cache_name: str, max_age_s: float) -> dict | None:
    """GET con caché en disco y tope diario. Devuelve None si no hay cupo o la petición falla."""
    f = CACHE / cache_name
    if f.exists() and time.time() - f.stat().st_mtime < max_age_s:
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    try:
        b = json.loads(BLOQUEO.read_text(encoding="utf-8"))
        if time.time() - b.get("t", 0) < BLOQUEO_H * 3600:
            if not _last[1:]:
                print(f"API-Football: sin acceso desde {b.get('cuando')} ({b.get('motivo')}); no lo intento hasta "
                      f"dentro de {BLOQUEO_H} horas.")
                _last.append(1.0)
            return None
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    if restantes() <= 0:
        print(f"API-Football: cupo del día gastado ({MAX_DIA}); sigo sin ella.")
        return None
    espera = PAUSA_S - (time.time() - _last[0])
    if espera > 0:
        time.sleep(espera)
    hoy = pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d")
    u = _uso()
    u = {k: v for k, v in u.items() if k >= (pd.Timestamp(hoy) - pd.Timedelta(days=7)).strftime("%Y-%m-%d")}
    u[hoy] = int(u.get(hoy, 0)) + 1
    DIR.mkdir(parents=True, exist_ok=True)
    USO.write_text(json.dumps(u, indent=1), encoding="utf-8")
    _last[0] = time.time()
    try:
        r = SESSION.get(BASE + path, timeout=40)
    except requests.RequestException as e:
        print(f"API-Football: sin respuesta ({type(e).__name__}).")
        return None
    if r.status_code != 200:
        print(f"API-Football: respuesta {r.status_code} en {path.split('?')[0]}.")
        return None
    try:
        d = r.json()
    except ValueError:
        return None
    if d.get("errors"):
        err = d["errors"]
        print(f"API-Football: {err}")
        if isinstance(err, dict) and ("access" in err or "token" in err):
            BLOQUEO.write_text(json.dumps({"t": time.time(), "cuando": pd.Timestamp.now(tz="Europe/Madrid").strftime(
                "%d/%m %H:%M"), "motivo": "cuenta suspendida o sin acceso"}, ensure_ascii=False), encoding="utf-8")
        return None
    CACHE.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(d), encoding="utf-8")
    return d


# ---------------------------------------------------------------- partidos del día

def fixtures_dia(day: pd.Timestamp) -> list[dict]:
    """Partidos de la liga actual ese día (UTC), con árbitro. Una petición por día (caché de tres horas)."""
    d = _get(f"/fixtures?date={day:%Y-%m-%d}", f"fx_{day:%Y%m%d}.json", FIX_MAX_AGE)
    if not d:
        return []
    lid = LEAGUE.get(config.LIGA)
    return [f for f in d.get("response", []) if f.get("league", {}).get("id") == lid]


def casar(fx: list[dict], partidos: pd.DataFrame) -> dict:
    """{match_id: fixture} casando por equipos (nombre canónico) y fecha."""
    from .teams import canonical
    idx = {}
    for f in fx:
        h, a = canonical(f["teams"]["home"]["name"]), canonical(f["teams"]["away"]["name"])
        idx[(h, a, f["fixture"]["date"][:10])] = f
    out = {}
    for r in partidos.itertuples():
        for dd in (0, -1, 1):          # la fecha del histórico va en hora local; la de la API, en UTC
            k = (r.home, r.away, (r.date + pd.Timedelta(days=dd)).strftime("%Y-%m-%d"))
            if k in idx:
                out[r.match_id] = idx[k]
                break
    return out


# ---------------------------------------------------------------- árbitro

def nombre_arbitro(api_name: str, conocidos: list[str]) -> str:
    """«Isidro Diaz de Mera Escuderos» -> «Díaz de Mera» si está en el histórico; si no, el nombre limpio."""
    toks = _norm(api_name.replace(",", " ")).split()
    best = ""
    for k in conocidos:
        kt = _norm(k).split()
        if kt and any(toks[i:i + len(kt)] == kt for i in range(len(toks) - len(kt) + 1)) and len(k) > len(best):
            best = k
    if best:
        return best
    for k in conocidos:                # «Morales Moreno Pablo» -> «Pablo Morales Moreno» (otro orden)
        kt = set(_norm(k).split())
        if len(kt) >= 2 and kt <= set(toks) and len(k) > len(best):
            best = k
    if best:
        return best
    if "," in api_name:               # «Gonzalez Gonzalez, Zulema»: los apellidos van delante
        return api_name.split(",")[0].strip()
    return api_name.strip()


def poner_arbitros(casados: dict, matches: pd.DataFrame) -> list[str]:
    from . import bajas
    puestos = bajas.referees_override()
    conocidos = sorted(set(matches.referee.dropna().astype(str)), key=len, reverse=True)
    out = []
    for mid, f in casados.items():
        api = (f["fixture"].get("referee") or "").strip()
        if not api:
            continue
        nom = nombre_arbitro(api, conocidos)
        if mid in puestos:
            if _norm(puestos[mid]) != _norm(nom):
                out.append(f"{mid}: ya tenía «{puestos[mid]}»; API-Football dice «{api}». Lo dejo como estaba.")
            continue
        bajas.set_referee(mid, nom)
        n = int((matches.referee == nom).sum())
        out.append(f"{mid}: árbitro {nom} (API-Football: «{api}»; {n} partidos suyos en el histórico).")
    return out


# ---------------------------------------------------------------- cuotas

def _mapa(bet: str, value: str):
    """(mercado, resultado) nuestro para una apuesta de la API, o None."""
    v = str(value)
    ou = re.fullmatch(r"(Over|Under) (\d+\.5)", v)
    if bet == "Match Winner":
        return ("1X2", {"Home": "1", "Draw": "X", "Away": "2"}.get(v))
    if bet == "Double Chance":
        return ("DOBLE", {"Home/Draw": "1X", "Home/Away": "12", "Draw/Away": "X2"}.get(v))
    if bet == "Home/Away":
        return ("DNB", {"Home": "1", "Away": "2"}.get(v))
    if bet == "Both Teams Score":
        return ("BTTS", {"Yes": "sí", "No": "no"}.get(v))
    if bet == "Both Teams Score - First Half":
        return ("BTTS_H1", {"Yes": "sí", "No": "no"}.get(v))
    if bet == "Both Teams To Score - Second Half":
        return ("BTTS_H2", {"Yes": "sí", "No": "no"}.get(v))
    if bet == "First Half Winner":
        return ("HT_1X2", {"Home": "1", "Draw": "X", "Away": "2"}.get(v))
    if bet == "Second Half Winner":
        return ("H2_1X2", {"Home": "1", "Draw": "X", "Away": "2"}.get(v))
    pre = {"Goals Over/Under": "TOT", "Goals Over/Under First Half": "H1_TOT",
           "Goals Over/Under - Second Half": "H2_TOT", "Total - Home": "L_TOT", "Total - Away": "V_TOT"}.get(bet)
    if pre and ou:
        return (f"{pre}{ou.group(2)}", "más" if ou.group(1) == "Over" else "menos")
    return None


def leer_cuotas(d: dict) -> dict | None:
    """{"book": "bet365"|"media", "update": ..., "odds": {"MERCADO|resultado": cuota}}."""
    resp = (d or {}).get("response") or []
    if not resp:
        return None
    books = resp[0].get("bookmakers", [])
    todas: dict[str, list[float]] = {}
    b365: dict[str, float] = {}
    for b in books:
        for bet in b.get("bets", []):
            for v in bet.get("values", []):
                m = _mapa(bet.get("name", ""), v.get("value"))
                if not m or not m[1]:
                    continue
                try:
                    o = float(v.get("odd"))
                except (TypeError, ValueError):
                    continue
                if o <= 1:
                    continue
                k = f"{m[0]}|{m[1]}"
                todas.setdefault(k, []).append(o)
                if b.get("id") == BET365:
                    b365[k] = o
    if not todas:
        return None
    if b365:
        return {"book": "bet365", "update": resp[0].get("update"), "odds": b365}
    return {"book": "media", "update": resp[0].get("update"),
            "odds": {k: round(statistics.median(v), 3) for k, v in todas.items()}}


def cuotas_guardadas() -> dict:
    try:
        return json.loads(CUOTAS.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


_CACHE_CUOTAS: dict = {}


def cuota(match_id: str, market: str, outcome: str) -> tuple[float, str] | None:
    """Cuota real guardada de API-Football para ese partido y mercado (o None)."""
    if "d" not in _CACHE_CUOTAS:
        _CACHE_CUOTAS["d"] = cuotas_guardadas()
    e = _CACHE_CUOTAS["d"].get(match_id)
    if not e:
        return None
    o = e.get("odds", {}).get(f"{market}|{outcome}")
    return (float(o), e.get("book", "media")) if o else None


def bajar_cuotas(casados: dict) -> list[str]:
    g = cuotas_guardadas()
    out = []
    for mid, f in casados.items():
        fid = f["fixture"]["id"]
        d = _get(f"/odds?fixture={fid}", f"odds_{fid}.json", ODDS_MAX_AGE)
        c = leer_cuotas(d)
        if not c:
            out.append(f"{mid}: sin cuotas en API-Football.")
            continue
        c["fixture"] = fid
        c["bajada"] = pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds")
        g[mid] = c
        out.append(f"{mid}: {len(c['odds'])} cuotas ({c['book']}).")
    CUOTAS.write_text(json.dumps(g, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    _CACHE_CUOTAS.clear()
    return out


# ---------------------------------------------------------------- bajas (solo aviso)

def avisar_bajas(casados: dict, partidos: pd.DataFrame) -> list[str]:
    if config.LIGA != "1":
        return []
    from . import bajas
    from .teams import canonical
    apuntadas = bajas.load()
    eq = partidos.set_index("match_id")
    try:
        av = json.loads(AVISOS.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        av = {}
    out = []
    for mid, f in casados.items():
        fid = f["fixture"]["id"]
        d = _get(f"/injuries?fixture={fid}", f"inj_{fid}.json", ODDS_MAX_AGE)
        if not d:
            continue
        lista = []
        for x in d.get("response", []):
            team = canonical(x["team"]["name"])
            nom = x["player"]["name"]                       # «J. Alvarez»
            ape = _norm(nom.split(".")[-1]).split()
            ya = any(b.get("equipo") == team and ape and all(t in _norm(b.get("jugador", "")).split() for t in ape)
                     for b in apuntadas)
            if not ya:
                lista.append({"equipo": team, "jugador": nom, "tipo": x["player"].get("type"),
                              "motivo": x["player"].get("reason")})
        av[mid] = {"fixture": fid, "visto": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"), "sin_apuntar": lista}
        r = eq.loc[mid] if mid in eq.index else None
        nombre = f"{r.home} - {r.away}" if r is not None else mid
        if lista:
            out.append(f"{nombre}: {len(lista)} bajas que da API-Football y no están apuntadas (buscar fuente y motivo):")
            out += [f"   · {b['jugador']} ({b['equipo']}): {b['motivo']} [{b['tipo']}]" for b in lista]
        else:
            out.append(f"{nombre}: las bajas de API-Football ya están apuntadas.")
    AVISOS.write_text(json.dumps(av, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    return out


# ---------------------------------------------------------------- entrada desde el prepartido

def actualizar(partido: str | None = None, horas: float = 3.0, cuotas: bool = True) -> None:
    """Árbitro, cuotas y aviso de bajas de los partidos que empiezan en las próximas `horas` (o del pedido).
    Nunca rompe el prepartido: cualquier fallo se cuenta y se sigue sin la API."""
    if not ACTIVA:
        return
    try:
        from . import db, recap
        m = db.load_matches()
        pend = m[~m.played].copy()
        if pend.empty:
            return
        ko = recap.kickoff_utc(pend)
        now = pd.Timestamp.now(tz="UTC")
        if partido:
            q = partido.lower()
            sel = pend[(pend.match_id.str.lower() == q) | pend.home.str.lower().str.contains(q, regex=False) |
                       pend.away.str.lower().str.contains(q, regex=False)].sort_values("date").head(1)
        else:
            sel = pend[((ko >= now - pd.Timedelta(hours=1)) & (ko <= now + pd.Timedelta(hours=horas))).to_numpy()]
        if sel.empty:
            return
        fx = []
        for day in sorted({d.normalize() for d in recap.kickoff_utc(sel).dt.tz_convert(None)}):
            fx += fixtures_dia(pd.Timestamp(day))
        casados = casar(fx, sel)
        if not casados:
            print("API-Football: no encuentro estos partidos en su lista.")
            return
        print(f"API-Football ({len(casados)} partidos; quedan {restantes()} peticiones hoy):")
        for linea in poner_arbitros(casados, m):
            print("  " + linea)
        if cuotas:
            for linea in bajar_cuotas(casados):
                print("  " + linea)
        for linea in avisar_bajas(casados, sel):
            print("  " + linea)
    except Exception as e:  # noqa: BLE001 — la API es un extra: el prepartido sigue sin ella
        print(f"API-Football: fallo ({type(e).__name__}: {e}); sigo sin ella.")
