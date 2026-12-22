"""Partidos de cada equipo en todas las competiciones (Liga, Copa del Rey, Supercopa y Europa) en la temporada en
curso, desde los calendarios públicos de ESPN (los mismos que ya usa context.py, con su caché). Sirve para la ficha de
partido: ver lo que ha hecho un equipo también en Copa y en Europa, en casa o fuera."""
from __future__ import annotations

import re

import pandas as pd

from . import config, nombres
from .context import ESPN, _get
from .teams import canonical

LIGAS = ("esp.1", "esp.2")
COMP = [("Copa del Rey", "Copa"), ("Supercopa", "Supercopa"), ("Champions", "Champions"), ("Europa League", "Europa League"),
        ("Conference", "Conference"), ("Super Cup", "Supercopa de Europa"), ("Club World", "Mundial de Clubes"),
        ("LALIGA 2", "Liga"), ("LaLiga 2", "Liga"), ("Segunda", "Liga"), ("LALIGA", "Liga"), ("LaLiga", "Liga")]
_IDS: dict | None = None
_CACHE: dict = {}


def _season_start() -> int:
    t = pd.Timestamp.today()
    return t.year if t.month >= 7 else t.year - 1


def ids() -> dict[str, str]:
    """Equipo (nombre del laboratorio) → id de ESPN, de los calendarios de Primera y Segunda de la temporada."""
    global _IDS
    if _IDS is not None:
        return _IDS
    y = _season_start()
    out = {}
    for lg in LIGAS:
        for yy in (y, y + 1):
            d = _get(f"{ESPN}/{lg}/scoreboard?dates={yy}&limit=1000", f"espn_sb_{lg}_{yy}.json", 86400)
            for ev in (d or {}).get("events", []):
                if pd.Timestamp(ev["date"]).tz_convert(None) < pd.Timestamp(f"{y}-07-01"):
                    continue
                for c in ev["competitions"][0]["competitors"]:
                    out[canonical(c["team"]["displayName"])] = c["team"]["id"]
    _IDS = out
    return out


def rival(op: dict) -> str:
    """Nombre del rival de un partido de ESPN. Si es un equipo de Primera o Segunda (por su id), el nombre del
    laboratorio; si no, el de ESPN tal cual. `canonical` busca por trozos del nombre y confundía a los rivales de Copa
    y de Europa: «Atlético Paso» salía como Atlético de Madrid, «UD Castellonense» como Castellón, «Rayo Majadahonda»
    como Rayo Vallecano y «Sporting CP» como Sporting Gijón."""
    t = (op or {}).get("team") or {}
    por_id = {v: k for k, v in ids().items()}
    return por_id.get(t.get("id")) or (t.get("displayName") or "").strip()


def _comp(name: str) -> str | None:
    for k, v in COMP:
        if k.lower() in (name or "").lower():
            return v
    return None


def partidos(team: str) -> pd.DataFrame:
    """Partidos terminados de la temporada en curso, en todas las competiciones oficiales."""
    if team in _CACHE:
        return _CACHE[team]
    tid = ids().get(team)
    rows = []
    if tid:
        y = _season_start()
        d = _get(f"{ESPN}/all/teams/{tid}/schedule?season={y}", f"espn_sched_{tid}_{y}.json", 6 * 3600, pause=0.2)
        for ev in (d or {}).get("events", []):
            comp = ev["competitions"][0]
            if not ((comp.get("status") or {}).get("type") or {}).get("completed"):
                continue
            lg = (ev.get("league") or {}).get("name") or (ev.get("league") or {}).get("abbreviation") or ""
            c = _comp(lg)
            me = [x for x in comp["competitors"] if x["team"]["id"] == tid]
            op = [x for x in comp["competitors"] if x["team"]["id"] != tid]
            if not c or not me or not op:
                continue
            sc = lambda x, k="value": (x.get("score") or {}).get(k) if isinstance(x.get("score"), dict) else x.get("score")
            try:
                gf, ga = int(float(sc(me[0]))), int(float(sc(op[0])))
            except (TypeError, ValueError):
                continue
            pf, pa = sc(me[0], "shootoutScore"), sc(op[0], "shootoutScore")
            st = ev.get("seasonType")
            nota = " ".join(n.get("headline") or "" for n in comp.get("notes") or [])
            rows.append({"date": pd.Timestamp(ev["date"]).tz_convert("Europe/Madrid").tz_localize(None), "comp": c,
                         "home": me[0].get("homeAway") == "home", "rival": rival(op[0]),
                         "gf": gf, "ga": ga, "pf": int(pf) if pf is not None else None, "pa": int(pa) if pa is not None else None,
                         "ronda": (st.get("name") if isinstance(st, dict) else "") or "", "nota": nota.strip(),
                         "yo": me[0]["team"].get("displayName") or ""})
    df = pd.DataFrame(rows, columns=["date", "comp", "home", "rival", "gf", "ga", "pf", "pa", "ronda", "nota", "yo"])
    _CACHE[team] = df.sort_values("date").reset_index(drop=True)
    return _CACHE[team]


# ----------------------------------------------------------------------------
# Cómo va en cada competición (para la ficha del equipo y la del partido)
RONDA = {"first round": "primera ronda", "second round": "segunda ronda", "third round": "tercera ronda",
         "round of 32": "dieciseisavos", "round of 16": "octavos", "quarterfinals": "cuartos", "semifinals": "semifinales",
         "final": "final", "league phase": "fase liga", "knockout round playoffs": "playoff", "knockout phase playoffs": "playoff",
         "playoff round": "previa", "qualifying": "previa"}
SIGUIENTE = {"primera ronda": "segunda ronda", "segunda ronda": "dieciseisavos", "tercera ronda": "dieciseisavos",
             "dieciseisavos": "octavos", "octavos": "cuartos", "cuartos": "semifinales", "semifinales": "final", "playoff": "octavos"}


def con_articulo(r: str) -> str:
    """La ronda con su artículo: «los octavos», «las semifinales», «la final», «la segunda ronda», «el playoff»."""
    if r in ("dieciseisavos", "octavos", "cuartos"):
        return f"los {r}"
    if r == "semifinales":
        return "las semifinales"
    if r == "playoff":
        return "el playoff"
    if r in ("final", "primera ronda", "segunda ronda", "tercera ronda", "previa"):
        return f"la {r}"
    return r
EURO = {"Champions": "uefa.champions", "Europa League": "uefa.europa", "Conference": "uefa.europa.conf"}
EURO_PJ = {"Champions": 8, "Europa League": 8, "Conference": 6}


def ronda_es(r: str) -> str:
    r = (r or "").strip().lower()
    for k, v in RONDA.items():
        if r.startswith(k):
            return v
    return r


def ganador(x) -> str | None:
    """'yo', 'rival' o None (ida, o empate sin desempate) de un partido de eliminatoria."""
    nota = (x.nota or "").lower()
    if "1st leg" in nota:
        return None
    if "aggregate" in nota or "advance" in nota:
        yo = (x.yo or "").lower()
        trozo = nota.split(" - ")[-1]
        palabras = [w for w in re.split(r"\W+", yo) if len(w) > 3]
        return "yo" if any(w in trozo for w in palabras) else "rival"
    if x.gf != x.ga:
        return "yo" if x.gf > x.ga else "rival"
    if x.pf is not None and x.pf == x.pf and x.pa is not None and x.pa == x.pa:
        return "yo" if x.pf > x.pa else "rival"
    return None


def tabla_europa(comp: str) -> dict:
    """Clasificación de la fase liga (ESPN): equipo → puesto, puntos, partidos, ganados, empatados, perdidos y zona."""
    lg = EURO.get(comp)
    if not lg:
        return {}
    y = _season_start()
    d = _get(f"https://site.api.espn.com/apis/v2/sports/soccer/{lg}/standings?season={y}", f"espn_st_{lg}_{y}.json", 6 * 3600)
    out = {}
    por_id = {v: k for k, v in ids().items()}   # por id, no por nombre: «Sporting CP» no es el Sporting de Gijón
    for ch in (d or {}).get("children") or []:
        es = (ch.get("standings") or {}).get("entries") or []
        for e_ in es:
            s = {x["name"]: x.get("value") for x in e_.get("stats", [])}
            t_ = e_.get("team") or {}
            out[por_id.get(str(t_.get("id"))) or (t_.get("displayName") or "").strip()] = {
                "pos": int(s.get("rank") or 0), "n": len(es), "pts": int(s.get("points") or 0), "pj": int(s.get("gamesPlayed") or 0),
                "g": int(s.get("wins") or 0), "e": int(s.get("ties") or 0), "p": int(s.get("losses") or 0),
                "gf": int(s.get("pointsFor") or 0), "gc": int(s.get("pointsAgainst") or 0),
                "zona": ((e_.get("note") or {}).get("description") or "").lower()}
    return out


def _zona(z: str, cerrada: bool) -> str:
    if "round of 16" in z:
        return "Clasificado para octavos" if cerrada else "En puestos de octavos"
    if "playoff" in z:
        return "Jugará el playoff" if cerrada else "En puestos de playoff"
    if "eliminat" in z:
        return "Eliminado" if cerrada else "Hoy estaría fuera"
    return ""


def competiciones(team: str) -> list[dict]:
    """Copa y Europa de la temporada: [{comp, estado, detalle, ok (True sigue / False fuera / None en juego), partidos}]."""
    try:
        x = partidos(team)
    except Exception:
        return []
    out = []
    for comp in ("Copa", "Supercopa", "Champions", "Europa League", "Conference", "Supercopa de Europa", "Mundial de Clubes"):
        y = x[x.comp == comp]
        tab = tabla_europa(comp).get(team) if comp in EURO else None
        if y.empty and not tab:
            continue
        ult = y.iloc[-1] if len(y) else None
        r = ronda_es(ult.ronda) if ult is not None else ""
        estado, detalle, ok = "", "", None
        if comp in EURO and (ult is None or r in ("fase liga", "")):
            if tab:
                cerrada = tab["pj"] >= EURO_PJ[comp]
                estado = f"{tab['pos']}.º de {tab['n']}"
                z = _zona(tab["zona"], cerrada)
                detalle = (nombres.letra9(f"{tab['pts']} puntos en {tab['pj']} partidos") + (f" · {z[:1].lower() + z[1:]}" if z else "")
                           + ("" if cerrada else (lambda q: f" · le queda{'' if q == 1 else 'n'} {nombres.letra9(str(q))}")(EURO_PJ[comp] - tab['pj'])))
                detalle = detalle[:1].upper() + detalle[1:]
                ok = (False if "eliminat" in tab["zona"] else True) if cerrada else None
        elif ult is not None:
            g = ganador(ult)
            pen = f", {int(ult.pf)}-{int(ult.pa)} en los penaltis" if ult.pf == ult.pf and ult.pf is not None and ult.gf == ult.ga else ""
            marc = f"{ult.gf}-{ult.ga}{pen}"
            if "1st leg" in (ult.nota or "").lower():
                estado, detalle = f"Ida de {r}", f"{marc} ante {nombres.el(ult.rival)}"
            elif g == "yo":
                sig = SIGUIENTE.get(r, "")
                estado = "Campeón" if r == "final" else (f"Pasa a {con_articulo(sig)}" if sig else "Sigue vivo")
                detalle, ok = (f"{'Ganó' if r == 'final' else 'Pasó'} {con_articulo(r)} ante {nombres.el(ult.rival)} ({marc})" if r
                               else f"Ganó {nombres.al(ult.rival)} ({marc})"), True
            elif g == "rival":
                estado = "Subcampeón" if r == "final" else "Eliminado"
                detalle, ok = f"Cayó {'en ' + con_articulo(r) + ' ' if r else ''}ante {nombres.el(ult.rival)} ({marc})", False
            else:
                estado, detalle = r.capitalize(), f"{marc} ante {ult.rival}"
        out.append({"comp": comp, "estado": estado, "detalle": detalle, "ok": ok,
                    "partidos": [dict(r_._asdict()) for r_ in y.itertuples(index=False)]})
    return out
