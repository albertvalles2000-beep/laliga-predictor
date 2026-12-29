"""Descarga y unificación de datos de partidos.

Produce una única tabla `matches` con una fila por partido (jugado o por jugar):
fecha, equipos, resultado, estadísticas, cuotas de mercado y árbitro (si la fuente lo trae).
"""
from __future__ import annotations

import io
import re
from datetime import date, datetime

import numpy as np
import pandas as pd
import requests

from . import config, db
from .teams import KNOWN, canonical

SESSION = requests.Session()
SESSION.headers["User-Agent"] = "laliga-predictor/0.1"


def season_label(start_year: int) -> str:
    return f"{start_year}-{(start_year + 1) % 100:02d}"


def fd_code(start_year: int) -> str:
    return f"{start_year % 100:02d}{(start_year + 1) % 100:02d}"


def current_season_start(today: date | None = None) -> int:
    today = today or date.today()
    return today.year if today.month >= 7 else today.year - 1


# ----------------------------------------------------------------------------
# Descarga con caché
# ----------------------------------------------------------------------------
def _fetch(urls: list[str], cache_name: str, refresh: bool) -> str | None:
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    path = config.RAW_DIR / cache_name
    if path.exists() and not refresh:
        return path.read_text(encoding="utf-8")
    for url in urls:
        try:
            r = SESSION.get(url, timeout=30)
        except requests.RequestException:
            continue
        if r.status_code == 200 and len(r.content) > 200:
            try:
                text = r.content.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = r.content.decode("latin-1")
            path.write_text(text, encoding="utf-8")
            return text
    return path.read_text(encoding="utf-8") if path.exists() else None


# ----------------------------------------------------------------------------
# football-data.co.uk
# ----------------------------------------------------------------------------
STAT_COLS = {
    "HTHG": "hthg", "HTAG": "htag", "HxG": "hxg", "AxG": "axg", "HS": "hs", "AS": "as_", "HST": "hst", "AST": "ast",
    "HF": "hf", "AF": "af", "HC": "hc", "AC": "ac", "HY": "hy", "AY": "ay", "HR": "hr", "AR": "ar",
}
# Preferencia de cuotas: Pinnacle cierre > Pinnacle > media cierre > media > Bet365
ODDS_1X2 = [("PSCH", "PSCD", "PSCA"), ("PSH", "PSD", "PSA"), ("AvgCH", "AvgCD", "AvgCA"),
            ("AvgH", "AvgD", "AvgA"), ("BbAvH", "BbAvD", "BbAvA"), ("B365H", "B365D", "B365A")]
ODDS_OU = [("PC>2.5", "PC<2.5"), ("P>2.5", "P<2.5"), ("AvgC>2.5", "AvgC<2.5"),
           ("Avg>2.5", "Avg<2.5"), ("BbAv>2.5", "BbAv<2.5"), ("B365>2.5", "B365<2.5")]
# Cuotas "para apostar": media de casas ANTES del cierre (lo que encuentra quien apuesta 1-2 días antes)
BET_1X2 = [("AvgH", "AvgD", "AvgA"), ("BbAvH", "BbAvD", "BbAvA"), ("B365H", "B365D", "B365A")]
BET_OU = [("Avg>2.5", "Avg<2.5"), ("BbAv>2.5", "BbAv<2.5"), ("B365>2.5", "B365<2.5")]
BET_AH = [("AHh", "AvgAHH", "AvgAHA"), ("BbAHh", "BbAvAHH", "BbAvAHA"), ("AHh", "B365AHH", "B365AHA")]


def _coalesce(df: pd.DataFrame, options: list[tuple]) -> list[pd.Series]:
    n = len(options[0])
    out = [pd.Series(np.nan, index=df.index) for _ in range(n)]
    for opt in options:
        if all(c in df.columns for c in opt):
            for i, c in enumerate(opt):
                out[i] = out[i].fillna(pd.to_numeric(df[c], errors="coerce"))
    return out


def parse_football_data(text: str, start_year: int) -> pd.DataFrame:
    raw = pd.read_csv(io.StringIO(text), on_bad_lines="skip")
    raw = raw.dropna(subset=["HomeTeam", "AwayTeam", "Date"])
    out = pd.DataFrame({
        "season": season_label(start_year),
        "date": pd.to_datetime(raw["Date"], dayfirst=True, format="mixed", errors="coerce"),
        "time": raw.get("Time", pd.Series(None, index=raw.index)),
        "home": raw["HomeTeam"].map(canonical),
        "away": raw["AwayTeam"].map(canonical),
        "fthg": pd.to_numeric(raw["FTHG"], errors="coerce") if "FTHG" in raw else np.nan,
        "ftag": pd.to_numeric(raw["FTAG"], errors="coerce") if "FTAG" in raw else np.nan,
    })
    for src, dst in STAT_COLS.items():
        out[dst] = pd.to_numeric(raw[src], errors="coerce") if src in raw else np.nan
    out["referee"] = raw["Referee"] if "Referee" in raw else None
    out["odds_h"], out["odds_d"], out["odds_a"] = _coalesce(raw, ODDS_1X2)
    out["odds_o25"], out["odds_u25"] = _coalesce(raw, ODDS_OU)
    out["bet_h"], out["bet_d"], out["bet_a"] = _coalesce(raw, BET_1X2)
    out["bet_o25"], out["bet_u25"] = _coalesce(raw, BET_OU)
    out["ah_line"], out["bet_ahh"], out["bet_aha"] = _coalesce(raw, BET_AH)
    # bet365 por separado: es la casa del usuario (se muestran sus cuotas cuando las hay)
    out["b365_h"], out["b365_d"], out["b365_a"] = _coalesce(raw, [("B365H", "B365D", "B365A")])
    out["b365_o25"], out["b365_u25"] = _coalesce(raw, [("B365>2.5", "B365<2.5")])
    out["b365_ahh"], out["b365_aha"] = _coalesce(raw, [("B365AHH", "B365AHA")])
    # apertura y cierre de Pinnacle (referencia para medir CLV) y cierre de bet365
    out["ps_open_h"], out["ps_open_d"], out["ps_open_a"] = _coalesce(raw, [("PSH", "PSD", "PSA")])
    out["ps_close_h"], out["ps_close_d"], out["ps_close_a"] = _coalesce(raw, [("PSCH", "PSCD", "PSCA")])
    out["ps_open_o25"], out["ps_open_u25"] = _coalesce(raw, [("P>2.5", "P<2.5")])
    out["ps_close_o25"], out["ps_close_u25"] = _coalesce(raw, [("PC>2.5", "PC<2.5")])
    out["b365c_h"], out["b365c_d"], out["b365c_a"] = _coalesce(raw, [("B365CH", "B365CD", "B365CA")])
    out["source"] = "football-data"
    return out.dropna(subset=["date"])


# ----------------------------------------------------------------------------
# openfootball (formato Football.TXT)
# ----------------------------------------------------------------------------
_DATE_RE = re.compile(r"^\s*(?:[A-Z][a-z]{2}\s+)?([A-Z][a-z]{2})\s+(\d{1,2})(?:\s+(\d{4}))?\s*$")
_MATCH_RE = re.compile(
    r"^\s+(?:(\d{1,2}[:.]\d{2})\s+)?(.+?)\s+v\s+(.+?)"
    r"(?:\s+(\d+)-(\d+)(?:\s+\((\d+)-(\d+)\))?)?\s*(?:\[.*\])?\s*$")
_MD_RE = re.compile(r"(?:Matchday|Jornada)\s+(\d+)", re.I)


def parse_openfootball(text: str, start_year: int) -> pd.DataFrame:
    rows, md, cur, year, last_month = [], None, None, start_year, None
    for line in text.splitlines():
        line = line.split("@")[0].rstrip()  # quita estadio si lo hubiera
        if not line.strip() or line.lstrip().startswith(("#", "=")):
            continue
        m = _MD_RE.search(line)
        if m and " v " not in line:
            md = int(m.group(1))
            continue
        m = _DATE_RE.match(line)
        if m:
            mon, day, yr = m.groups()
            month = datetime.strptime(mon, "%b").month
            if yr:
                year = int(yr)
            elif last_month and month < last_month and last_month >= 7 and month < 7:
                year += 1
            last_month = month
            cur = date(year, month, int(day))
            continue
        m = _MATCH_RE.match(line)
        if m and cur:
            t, h, a, fh, fa, hh, ha = m.groups()
            rows.append({
                "season": season_label(start_year), "date": pd.Timestamp(cur),
                "time": t.replace(".", ":") if t else None, "matchday": md,
                "home": canonical(h), "away": canonical(a),
                "fthg": float(fh) if fh else np.nan, "ftag": float(fa) if fa else np.nan,
                "hthg": float(hh) if hh else np.nan, "htag": float(ha) if ha else np.nan,
                "source": "openfootball",
            })
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------
# Unificación
# ----------------------------------------------------------------------------
def _assign_matchdays(df: pd.DataFrame) -> pd.Series:
    """Aproxima la jornada como el nº de partido del equipo con más partidos jugados."""
    md = pd.Series(np.nan, index=df.index)
    for _, g in df.sort_values(["date"]).groupby("season"):
        count: dict[str, int] = {}
        for idx, r in g.iterrows():
            n = max(count.get(r.home, 0), count.get(r.away, 0)) + 1
            count[r.home] = count.get(r.home, 0) + 1
            count[r.away] = count.get(r.away, 0) + 1
            md[idx] = n
    return md


FIXTURE_URLS = [
    "https://www.football-data.co.uk/fixtures.csv",
    "https://raw.githubusercontent.com/Nimbusglo/football-data-mirror/HEAD/data/fixtures.csv",
    "https://raw.githubusercontent.com/ggiordy3198/football-data-mirror/HEAD/fixtures.csv",
]
FIXTURE_COLS = ["date", "time", "referee", "odds_h", "odds_d", "odds_a", "odds_o25", "odds_u25",
                "bet_h", "bet_d", "bet_a", "bet_o25", "bet_u25", "ah_line", "bet_ahh", "bet_aha",
                "b365_h", "b365_d", "b365_a", "b365_o25", "b365_u25", "b365_ahh", "b365_aha"]


FX_CUBIERTOS: set[tuple[str, str]] = set()   # partidos (local, visitante) que trajo el último fixtures.csv leído


def apply_fixtures(df: pd.DataFrame, refresh: bool) -> pd.DataFrame:
    """Próxima jornada desde fixtures.csv: fecha/hora reales, árbitro (si lo hay) y cuotas actuales."""
    FX_CUBIERTOS.clear()
    txt = _fetch(FIXTURE_URLS, "fixtures.csv", refresh)
    if not txt:
        return df
    fx = pd.read_csv(io.StringIO(txt), on_bad_lines="skip")
    fx = fx[fx["Div"] == config.FD_LEAGUE_CODE]
    if fx.empty:      # la fuente no lista ningún partido de esta liga: valen los horarios ya vistos
        return _horarios_vistos(df.copy(), pd.DataFrame(columns=["home", "away", "date", "time"]), season_label(current_season_start()))
    fx = parse_football_data(fx.to_csv(index=False), current_season_start())
    FX_CUBIERTOS.update(zip(fx.home, fx.away))
    df = df.copy()
    for c in FIXTURE_COLS:
        if c not in df:
            df[c] = np.nan
    key = df.set_index(["home", "away"]).index
    pending = ~df.played
    season = season_label(current_season_start())
    new = []
    for r in fx.itertuples():
        hit = np.where(pending & (key == (r.home, r.away)))[0]
        if len(hit):
            i = df.index[hit[0]]
            for c in FIXTURE_COLS:
                v = getattr(r, c)
                if v is not None and not (isinstance(v, float) and np.isnan(v)) and not pd.isna(v):
                    df.at[i, c] = v
        elif not ((df.season == season) & (df.home == r.home) & (df.away == r.away)).any():
            # partido que el calendario aún no tiene (p. ej. Segunda sin calendario de openfootball)
            new.append({**{c: getattr(r, c) for c in FIXTURE_COLS}, "home": r.home, "away": r.away,
                        "season": season, "played": False, "fthg": np.nan, "ftag": np.nan, "source": "fixtures"})
    if new:
        df = _append_pending(df, pd.DataFrame(new))
    return _horarios_vistos(df, fx, season)


def _horarios_vistos(df: pd.DataFrame, fx: pd.DataFrame, season: str) -> pd.DataFrame:
    """Recuerda la fecha y la hora que fixtures.csv dio a cada partido (`data/horarios.json`). La fuente deja de listar
    algunos partidos el mismo día (pasó el 9/12/2026 con el Rayo-Athletic aplazado): sin esto, el partido volvía a su
    fecha original, ya pasada, y desaparecía de la jornada. Solo se usa lo que la fuente publicó; no se inventa nada."""
    import json
    path = config.DATA_DIR / "horarios.json"
    try:
        mem = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        mem = {}
    en_fuente = set()
    for r in fx.itertuples():
        d = pd.to_datetime(r.date, errors="coerce")
        if pd.isna(d):
            continue
        k = f"{season}|{r.home}|{r.away}"
        en_fuente.add(k)
        t = r.time if isinstance(r.time, str) else ""
        mem[k] = {"date": f"{d:%Y-%m-%d}", "time": t}
    hoy = pd.Timestamp.now().normalize()
    for i in df.index[(~df.played) & (df.season == season)]:
        k = f"{season}|{df.at[i, 'home']}|{df.at[i, 'away']}"
        v = mem.get(k)
        if not v or k in en_fuente:
            continue
        d = pd.to_datetime(v["date"])
        actual = pd.to_datetime(df.at[i, "date"], errors="coerce")
        if d >= hoy - pd.Timedelta(days=1) and (pd.isna(actual) or actual < hoy):      # la fecha que tiene ya pasó: vale la vista
            df.at[i, "date"] = d
            if v.get("time"):
                df.at[i, "time"] = v["time"]
    mem = {k: v for k, v in mem.items() if pd.to_datetime(v["date"]) >= hoy - pd.Timedelta(days=3)}
    try:
        path.write_text(json.dumps(mem, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    except OSError:
        pass
    return df


ESPN_HORARIOS_DIAS = 28     # días hacia delante en los que se pide a ESPN el calendario con hora
ESPN_HORARIOS_UA = "AlSegundoPalo/1.0 (calendario de LaLiga; uso editorial)"


def _espn_marcador(day: pd.Timestamp, sesion: requests.Session, max_age_s: float = 6 * 3600):
    """Marcador de ESPN de un día, con la caché de `espn.events_on` (mismo fichero). Devuelve (json, parar):
    parar=True si ESPN rechaza al cliente (403, 406 o 429): no se insiste ni se reintenta."""
    import json
    import time
    path = config.RAW_DIR / "espn" / f"sb_{day:%Y%m%d}.json"
    if path.exists() and time.time() - path.stat().st_mtime < max_age_s:
        try:
            return json.loads(path.read_text(encoding="utf-8")), False
        except ValueError:
            pass
    try:
        r = sesion.get(f"{config.ESPN_BASE}/scoreboard?dates={day:%Y%m%d}", timeout=20)
    except requests.RequestException:
        return None, False
    time.sleep(0.3)
    if r.status_code in (403, 406, 429):
        return None, True
    if r.status_code != 200:
        return None, False
    try:
        d = r.json()
    except ValueError:
        return None, False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(d), encoding="utf-8")
    return d, False


def apply_espn_horarios(df: pd.DataFrame, dias: int = ESPN_HORARIOS_DIAS, hoy: pd.Timestamp | None = None,
                        marcador=None) -> pd.DataFrame:
    """Fecha y hora de los partidos por jugar que fixtures.csv aún no trae (solo da la semana siguiente) desde el
    calendario de ESPN de los próximos `dias` días. Manda fixtures.csv donde lo trae. Solo se toma la hora si ESPN la
    da como válida (`timeValid`); la base guarda `time` en hora del Reino Unido (como football-data; ver
    `recap.kickoff_utc`), así que se convierte de UTC a Europe/London. Sin hora válida solo se toma la fecha, y solo si
    la que tiene la base ya pasó. Lo visto se apunta en `data/horarios.json`. ESPN es un complemento: si falla o rechaza
    al cliente, se sigue sin él. `marcador(día) -> (json, parar)` permite probarlo sin red."""
    import json
    hoy = (hoy or pd.Timestamp.today()).normalize()
    season = season_label(current_season_start(hoy.date()))
    if marcador is None:
        sesion = requests.Session()
        sesion.headers["User-Agent"] = ESPN_HORARIOS_UA
        marcador = lambda d: _espn_marcador(d, sesion)      # noqa: E731
    vistos: dict[str, dict] = {}
    for k in range(dias + 1):
        day = hoy + pd.Timedelta(days=k)
        d, parar = marcador(day)
        if parar:
            print("[aviso] ESPN rechaza las peticiones (403/406/429): sin horarios de ESPN")
            break
        for e in (d or {}).get("events", []):
            try:
                c = e["competitions"][0]
                eq = {x["homeAway"]: x for x in c["competitors"]}
                h = canonical(eq["home"]["team"]["displayName"])
                a = canonical(eq["away"]["team"]["displayName"])
                st = e["status"]["type"]
                ko = pd.Timestamp(e["date"])
            except (KeyError, IndexError, TypeError, ValueError):
                continue
            if st.get("completed") or st.get("name") != "STATUS_SCHEDULED" or pd.isna(ko):
                continue
            ko = ko.tz_convert("Europe/London") if ko.tzinfo else ko.tz_localize("UTC").tz_convert("Europe/London")
            vistos[(h, a)] = {"fecha": ko.tz_localize(None).normalize(), "hora": f"{ko:%H:%M}",
                              "valida": bool(c.get("timeValid", False))}
    if not vistos:
        return df
    df = df.copy()
    pend = df.index[(~df.played) & (df.season == season)]
    mem_nuevo: dict[str, dict] = {}
    n = 0
    for i in pend:
        h, a = df.at[i, "home"], df.at[i, "away"]
        v = vistos.get((h, a))
        if v is None or (h, a) in FX_CUBIERTOS:        # fixtures.csv manda en la semana que cubre
            continue
        actual = pd.to_datetime(df.at[i, "date"], errors="coerce")
        if v["valida"]:
            df.at[i, "date"] = v["fecha"]
            df.at[i, "time"] = v["hora"]
            mem_nuevo[f"{season}|{h}|{a}"] = {"date": f"{v['fecha']:%Y-%m-%d}", "time": v["hora"]}
            n += 1
        elif pd.isna(actual) or actual < hoy:          # sin hora fiable: solo la fecha, y solo si la de la base ya pasó
            df.at[i, "date"] = v["fecha"]
            n += 1
    if mem_nuevo:
        path = config.DATA_DIR / "horarios.json"
        try:
            mem = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            mem = {}
        mem.update(mem_nuevo)
        mem = {k: v for k, v in mem.items() if pd.to_datetime(v["date"]) >= hoy - pd.Timedelta(days=3)}
        try:
            path.write_text(json.dumps(mem, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
        except OSError:
            pass
    if n:
        print(f"[ESPN] fecha u hora de {n} partidos que fixtures.csv aún no trae")
    return df


FECHAS_REALES_DIAS = 10   # días hacia atrás en los que se busca en ESPN la fecha en que se jugó cada partido


def fechas_reales(df: pd.DataFrame, season: str, mirar: bool = True) -> pd.DataFrame:
    """Partidos aplazados o reanudados ya jugados. football-data apunta el resultado en la fila de la fecha original
    (el Rayo-Athletic de la jornada 8, suspendido en el 24' el 10/10, se terminó el 9/12/2026 y quedó con fecha del
    10/10): el partido salía en «Cómo llegan»
    como uno de octubre, el descanso del Athletic no lo contaba y la ficha no encontraba sus jugadores en ESPN. Se mira en
    ESPN qué día se jugó cada partido terminado de los últimos días y, si difiere en más de dos días, se guarda en
    `data/fechas_reales.json` (sin caducidad) y se aplica siempre. Solo se usa la fecha que publica ESPN."""
    import json
    path = config.DATA_DIR / "fechas_reales.json"
    try:
        mem = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        mem = {}
    antes = dict(mem)
    if mirar:
        from . import espn
        hoy = pd.Timestamp.today().normalize()
        cur = df[(df.season == season) & df.played]
        fecha = {(h, a): pd.to_datetime(d, errors="coerce") for h, a, d in zip(cur.home, cur.away, cur.date)}
        for k in range(FECHAS_REALES_DIAS + 1):
            for ev in espn.events_on(hoy - pd.Timedelta(days=k), max_age_s=None if k > 3 else 6 * 3600):
                d0 = fecha.get((ev["home"], ev["away"]))
                if not ev["completed"] or d0 is None or pd.isna(d0):
                    continue
                ko = ev["date"].tz_convert("Europe/London")       # football-data usa hora del Reino Unido
                d = ko.tz_localize(None).normalize()
                if abs((d - d0.normalize()).days) > 2:
                    mem[f"{season}|{ev['home']}|{ev['away']}"] = {"date": f"{d:%Y-%m-%d}", "time": f"{ko:%H:%M}",
                                                                  "fecha_fuente": f"{d0:%Y-%m-%d}"}
    for k, v in mem.items():
        s, h, a = k.split("|")
        idx = df.index[(df.season == s) & (df.home == h) & (df.away == a) & df.played]
        if len(idx):
            df.loc[idx[0], "date"] = pd.Timestamp(v["date"])
            df.loc[idx[0], "time"] = v["time"]
            if k not in antes:
                print(f"[fechas] {h} - {a} se jugó el {v['date']} (la fuente lo tenía el {v['fecha_fuente']})")
    if mem != antes:
        path.write_text(json.dumps(mem, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    return df


def _append_pending(df: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """Añade partidos pendientes con una jornada estimada (partidos jugados del equipo + 1)."""
    season = new.season.iloc[0]
    cur = df[df.season == season]
    gp = pd.concat([cur.home, cur.away]).value_counts()
    md_now = cur.matchday.max() if len(cur) else 0
    new = new.copy()
    new["matchday"] = [float(max(gp.get(h, 0), gp.get(a, 0), md_now - 1 if pd.notna(md_now) else 0) + 1)
                       for h, a in zip(new.home, new.away)]
    return pd.concat([df, new], ignore_index=True).sort_values(["date", "time", "home"], na_position="last").reset_index(drop=True)


def add_upcoming_espn(df: pd.DataFrame, days: int = 10) -> pd.DataFrame:
    """Próximas jornadas desde el calendario de ESPN: añade los partidos que las fuentes anteriores no tienen y pone
    la fecha y la hora confirmadas a los que ya están (el calendario de openfootball solo da una fecha nominal de la
    jornada, sin hora)."""
    from . import espn
    season = season_label(current_season_start())
    today = pd.Timestamp.today().normalize()
    have = set(zip(df[df.season == season].home, df[df.season == season].away))
    new = []
    df = df.copy()
    for k in range(days + 1):
        day = today + pd.Timedelta(days=k)
        for ev in espn.events_on(day, max_age_s=6 * 3600):
            if ev["completed"]:
                continue
            ko = ev["date"].tz_convert("Europe/London")       # football-data usa hora del Reino Unido
            if (ev["home"], ev["away"]) in have:
                idx = df.index[(df.season == season) & (df.home == ev["home"]) & (df.away == ev["away"]) & ~df.played]
                if len(idx) and ev.get("hora_ok", True) and ev.get("status") == "STATUS_SCHEDULED":
                    df.at[idx[0], "date"] = ko.tz_localize(None).normalize()
                    df.at[idx[0], "time"] = f"{ko:%H:%M}"
                continue
            new.append({"home": ev["home"], "away": ev["away"], "season": season, "played": False,
                        "date": ko.tz_localize(None).normalize(), "time": f"{ko:%H:%M}",
                        "fthg": np.nan, "ftag": np.nan, "source": "espn"})
            have.add((ev["home"], ev["away"]))
    return _append_pending(df, pd.DataFrame(new)) if new else df


def build_matches(refresh_current: bool = True, today: date | None = None) -> pd.DataFrame:
    cur = current_season_start(today)
    frames = []
    for y in range(config.FIRST_SEASON, cur + 1):
        code = fd_code(y)
        refresh = refresh_current and y >= cur - 1
        txt = _fetch([u.format(code=code) for u in config.FD_URLS], f"fd_{code}.csv", refresh)
        fd = parse_football_data(txt, y) if txt else pd.DataFrame()
        of = pd.DataFrame()
        if y >= config.OPENFOOTBALL_FIRST:
            s = f"{y}-{(y + 1) % 100:02d}"
            otxt = _fetch([config.OPENFOOTBALL_URL.format(season=s)], f"of_{code}.txt", refresh)
            of = parse_openfootball(otxt, y) if otxt else pd.DataFrame()
        if not fd.empty and not of.empty:
            # football-data manda (trae estadísticas); openfootball aporta jornada,
            # partidos futuros y resultados que football-data aún no tenga.
            fd = fd.merge(of[["home", "away", "matchday"]], on=["home", "away"], how="left")
            extra = of.merge(fd[["home", "away"]], on=["home", "away"], how="left", indicator=True)
            extra = extra[extra["_merge"] == "left_only"].drop(columns="_merge")
            frames += [fd, extra]
        elif not fd.empty:
            frames.append(fd)
        elif not of.empty:
            frames.append(of)
    df = pd.concat(frames, ignore_index=True)
    df = df.sort_values(["date", "time", "home"], na_position="last").reset_index(drop=True)
    if "matchday" not in df:
        df["matchday"] = np.nan
    df["matchday"] = pd.to_numeric(df["matchday"], errors="coerce").fillna(_assign_matchdays(df))
    df["played"] = df["fthg"].notna() & df["ftag"].notna()
    for c in FIXTURE_COLS:
        if c not in df:
            df[c] = np.nan
    df["referee"] = df["referee"].astype(object)
    df["time"] = df["time"].astype(object)
    df = apply_fixtures(df, refresh_current)
    if refresh_current:
        try:
            df = apply_espn_horarios(df)
        except Exception as ex:
            print(f"[aviso] horarios de ESPN sin aplicar: {ex}")
        try:
            df = add_upcoming_espn(df)
        except Exception as ex:
            print(f"[aviso] calendario de ESPN no disponible: {ex}")
    if refresh_current:   # resultados al momento desde ESPN para lo que football-data aún no tiene
        try:
            from . import espn
            df, n = espn.fill_results(df, season_label(cur))
            if n:
                print(f"[ESPN] {n} resultados recientes añadidos")
        except Exception as ex:   # ESPN es un complemento: si falla, se sigue sin él
            print(f"[aviso] ESPN no disponible: {ex}")
    try:
        df = fechas_reales(df, season_label(cur), mirar=refresh_current)
    except Exception as ex:
        print(f"[aviso] fechas de los aplazados sin corregir: {ex}")
    if config.SEGUNDA:   # sin calendario de openfootball la jornada se estima: manda el calendario oficial si se puede leer
        try:
            from . import context
            cal = context.calendario_segunda(cur)
            if len(cal) >= 400:   # el calendario entero (22 equipos: 462 partidos); si viene incompleto no se usa
                jor = dict(zip(zip(cal.home, cal.away), cal.jornada))
                m = df.season == season_label(cur)
                of = pd.Series([jor.get(k) for k in zip(df.home[m], df.away[m])], index=df.index[m], dtype=float)
                df.loc[m, "matchday"] = of.fillna(df.loc[m, "matchday"])
                # partidos del calendario que ninguna otra fuente trae todavía (jornadas lejanas): fecha nominal, sin hora
                have = set(zip(df.home[m], df.away[m]))
                nuevos = [{"season": season_label(cur), "matchday": float(r.jornada), "date": r.fecha, "time": None,
                           "home": r.home, "away": r.away, "played": False, "fthg": np.nan, "ftag": np.nan, "source": "calendario"}
                          for r in cal.drop_duplicates(["home", "away"]).itertuples()
                          if (r.home, r.away) not in have and r.home in KNOWN and r.away in KNOWN and pd.notna(r.fecha)]
                if nuevos:
                    df = pd.concat([df, pd.DataFrame(nuevos)], ignore_index=True)
                    print(f"[calendario] {len(nuevos)} partidos de Segunda por jugar añadidos")
                    if refresh_current:   # su día y hora, si LaLiga ya los ha publicado (ESPN, los próximos 28 días)
                        df["date"] = pd.to_datetime(df["date"])
                        df["played"] = df["played"].astype(bool)
                        df = apply_espn_horarios(df)
        except Exception as ex:   # si falla, se queda la jornada estimada
            print(f"[aviso] calendario oficial de Segunda no disponible: {ex}")
    df["match_id"] = df["season"] + "_" + df["home"].str.replace(" ", "") + "_" + df["away"].str.replace(" ", "")
    df = df.drop_duplicates("match_id", keep="first")
    unknown = sorted(set(df.home) - KNOWN)
    if unknown:
        print(f"[aviso] equipos sin normalizar: {unknown}")
    cols = ["match_id", "season", "matchday", "date", "time", "home", "away", "played",
            "fthg", "ftag", "hthg", "htag", "hxg", "axg", "hs", "as_", "hst", "ast", "hf", "af", "hc", "ac",
            "hy", "ay", "hr", "ar", "referee", "odds_h", "odds_d", "odds_a", "odds_o25",
            "odds_u25", "bet_h", "bet_d", "bet_a", "bet_o25", "bet_u25", "ah_line", "bet_ahh", "bet_aha",
            "b365_h", "b365_d", "b365_a", "b365_o25", "b365_u25", "b365_ahh", "b365_aha",
            "ps_open_h", "ps_open_d", "ps_open_a", "ps_close_h", "ps_close_d", "ps_close_a", "ps_open_o25", "ps_open_u25",
            "ps_close_o25", "ps_close_u25", "b365c_h", "b365c_d", "b365c_a", "source"]
    for c in cols:
        if c not in df:
            df[c] = np.nan
    return df[cols].reset_index(drop=True)


CONTEXT_MAX_AGE_H = 6


def corrige_tarjetas(df: pd.DataFrame) -> pd.DataFrame:
    """Tarjetas guardadas a cero que el acta de los jugadores desmiente (18/12/2026: 33 casillas en Primera y 35 en Segunda
    desde 2015, dos partidos de 2026-27). Las fuentes de la tabla de partidos traen algún 0 que no es; como la tabla se
    rehace en cada refresco, la corrección va aquí: si el equipo tiene 0 (o nada) y sus jugadores suman tarjetas, valen
    las de los jugadores."""
    ps = db.load_table("player_stats")
    if ps is None or ps.empty:
        return df
    g = ps.groupby(["match_id", "side"])[["yellowCards", "redCards"]].sum()
    for col, st, sd in (("hy", "yellowCards", "home"), ("ay", "yellowCards", "away"), ("hr", "redCards", "home"), ("ar", "redCards", "away")):
        if col not in df:
            continue
        try:
            v = g[st].xs(sd, level="side")
        except KeyError:
            continue
        nuevo = df.match_id.map(v)
        cur = pd.to_numeric(df[col], errors="coerce")
        m = df.played.astype(bool) & (cur.isna() | (cur == 0)) & (nuevo > 0)
        df.loc[m, col] = nuevo[m].astype(float)
    return df


def ingest(refresh: bool = True, with_context: bool = True, quick: bool = False) -> pd.DataFrame:
    """quick=True (prepartido): reutiliza el contexto pesado si tiene menos de 6 h."""
    import time as _t
    df = build_matches(refresh_current=refresh)
    if with_context:
        try:
            from . import context, news
            stamp = config.RAW_DIR / "cache" / "context.stamp"
            fresh = quick and stamp.exists() and _t.time() - stamp.stat().st_mtime < CONTEXT_MAX_AGE_H * 3600
            ctx = db.load_table("context") if fresh else None
            if ctx is None:
                ctx = context.build(df, current_season_start())
                stamp.parent.mkdir(parents=True, exist_ok=True)
                stamp.write_text(pd.Timestamp.now().isoformat())
            if "referee" in ctx:
                ref = dict(zip(ctx.match_id, ctx.referee))
                df["referee"] = df["referee"].where(df["referee"].notna(), df.match_id.map(ref))
            db.save_table("context", ctx)
            from . import players
            players.collect(config.FIRST_PLAYER_SEASON, verbose=False, matches=df)   # jugadores y estilo (solo baja lo nuevo)
            cur = df[df.season == df.season.max()]
            news.refresh(sorted(set(cur.home) | set(cur.away)))
            try:   # canal de TV de la prensa (c4): dos medios de acuerdo
                from . import tv
                tv.actualiza(df)
            except Exception as ex:
                print(f"[aviso] canal de TV no disponible: {ex}")
        except Exception as ex:   # el contexto es un complemento: si falla, se sigue sin él
            print(f"[aviso] contexto no disponible: {ex}")
    from .bajas import referees_override
    ov = referees_override()
    if ov:   # árbitros designados registrados a mano para partidos aún no jugados
        df["referee"] = df["referee"].astype(object)
        m = df.match_id.isin(ov) & df["referee"].isna()
        df.loc[m, "referee"] = df.loc[m, "match_id"].map(ov)
    try:   # fueras de juego, paradas, posesión y primer gol (ESPN)
        from . import players
        df = players.enrich_matches(df)
    except Exception as ex:
        print(f"[aviso] estadística extra de ESPN no disponible: {ex}")
    try:
        df = corrige_tarjetas(df)
    except Exception as ex:
        print(f"[aviso] corrección de tarjetas no aplicada: {ex}")
    db.save_matches(df)
    try:   # foto de las cuotas actuales de los partidos pendientes
        up = df[~df.played & df.bet_h.notna()][["match_id", "bet_h", "bet_d", "bet_a", "bet_o25", "bet_u25",
                                                 "ah_line", "bet_ahh", "bet_aha", "b365_h", "b365_d", "b365_a",
                                                 "b365_o25", "b365_u25"]].copy()
        if not up.empty:
            up["taken_at"] = pd.Timestamp.now(tz="UTC").isoformat()
            db.append("odds_snapshots", up)
    except Exception as ex:
        print(f"[aviso] no se guardó la foto de cuotas: {ex}")
    return df
