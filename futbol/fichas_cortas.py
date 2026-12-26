"""Fichas cortas (25/12/2026): todo nombre se puede pulsar, también el de quien está en las bajas o en los fichajes y no ha
jugado este año (Rodrygo, Akieme). Aquí se decide quiénes son y con qué id van (`#j/<id>`); la ficha la monta el mismo
mecanismo que las demás (`jugadores.build` y el visor): cabecera, club, puesto, estado con su motivo y vuelta y, si los
tenemos, «De dónde viene» y «Con la selección». No se inventa nada.

El id es el del fichaje, el de sus temporadas anteriores en Primera o Segunda (por el nombre) o, si no hay, uno propio
(`x-<equipo>-<nombre>`). No escribe en ninguna base."""
from __future__ import annotations

import re
import sqlite3

import pandas as pd

from . import config

_CACHE: dict = {}
POSICIONES = {"POR": "Portero", "DEF": "Defensa", "MED": "Centrocampista", "DEL": "Delantero"}


def _plano(s: str) -> str:
    from .bajas import norm
    return norm(s)


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", _plano(s)).strip("-")


def _filas() -> pd.DataFrame:
    """Jugadores con minutos de las dos bases: (season, team, player, pid, liga)."""
    from .jugadores import LIGAS
    from .nombres import un_nombre
    partes = []
    for liga, path in LIGAS.items():
        if not path.exists():
            continue
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as con:
            x = pd.read_sql("SELECT p.match_id, p.player_id, p.player, p.team, m.season FROM player_stats p JOIN matches m "
                            "USING(match_id) WHERE p.minutes > 0 AND p.player_id IS NOT NULL", con)
        partes.append(un_nombre(x).assign(liga=liga))
    return pd.concat(partes, ignore_index=True) if partes else pd.DataFrame(columns=["player_id", "player", "team", "season", "liga"])


def lista() -> list[dict]:
    """Los de la liga del panel: [{pid, equipo, jugador, pos (puesto escrito), baja, fichaje}]."""
    if config.LIGA in _CACHE:
        return _CACHE[config.LIGA]
    out: list[dict] = []
    try:
        from . import bajas as BJ, fichajes
        from .convocatoria import mismo
        D = _filas()
        if not D.empty:
            D["pid"] = D.player_id.map(lambda v: str(int(float(v))))
            liga = "Segunda" if config.SEGUNDA else "Primera"
            temporada = D[D.liga == liga].season.max()
            hoy_t = D[D.season == temporada]
            equipos = set(hoy_t[hoy_t.liga == liga].team)
            jugado = {t: set(g.player) for t, g in hoy_t.groupby("team")}
            jugo_id = set(hoy_t[hoy_t.liga == liga].pid)
            por_nombre: dict = {}
            for r in D.sort_values("season").itertuples():
                por_nombre.setdefault(_plano(r.player), {})[r.pid] = r.team
            vistos: dict = {}

            def anota(equipo, jugador, pos, baja=None, fichaje=None):
                if equipo not in equipos or not jugador:
                    return
                if any(_plano(n) == _plano(jugador) or mismo(jugador, n) for n in jugado.get(equipo, ())):
                    return                      # ha jugado este año con ese club: ya tiene su ficha
                k = (equipo, _plano(jugador))
                if k in vistos:
                    x = vistos[k]
                    x["baja"], x["fichaje"] = x["baja"] or baja, x["fichaje"] or fichaje
                    return
                pid = str((fichaje or {}).get("pid") or "")
                if not pid:
                    ids = por_nombre.get(_plano(jugador), {})
                    mios = [p for p, t in ids.items() if t == equipo] or list(ids)
                    pid = mios[0] if len(mios) == 1 else f"x-{_slug(equipo)}-{_slug(jugador)}"
                if pid in jugo_id:
                    return                      # ha jugado este año (con otro nombre o en otro club): vale su ficha
                vistos[k] = {"pid": pid, "equipo": equipo, "jugador": jugador, "pos": pos, "baja": baja, "fichaje": fichaje}
                out.append(vistos[k])

            hoy = pd.Timestamp.now().normalize()
            for f in fichajes.del_mercado():
                pos = f.get("puesto") or ""
                anota(f["a"], f["jugador"], (pos[:1].upper() + pos[1:]) or POSICIONES.get(f.get("pos"), ""), fichaje=f)
            for b in fichajes.sin_idos(BJ.load()):
                if BJ.sigue(b, hoy):
                    anota(b.get("equipo"), b.get("jugador"), POSICIONES.get(b.get("pos"), ""), baja=b)
    except Exception as ex:
        print(f"[aviso] fichas cortas: {ex}")
        return out
    _CACHE[config.LIGA] = out
    return out


def ids() -> dict:
    """{(equipo, nombre): id} para que `report.jl` los enlace."""
    return {(x["equipo"], x["jugador"]): x["pid"] for x in lista()}


def estado(x: dict) -> dict | None:
    """El «st» de la ficha (como `fichas_datos.estados_jugadores`), con el motivo sin repetir el plazo."""
    b = x.get("baja")
    if not b:
        return None
    from . import bajas as BJ
    from . import report as R
    mot = str(b.get("motivo") or "")
    low = mot.lower()
    if re.search(r"sanci|roja|amarilla", low):
        hv = str(b.get("hasta") or "")[:10]
        vt = BJ.vuelta(hv, mot)
        return {"k": "san", "v": "", "m": mot, "t": mot, "s": "por roja" if "roja" in low else "por amarillas" if "amarilla" in low else "",
                **({"vt": vt, "hv": hv} if vt else {})}
    les = re.search(r"lesi|rotur|fractur|esguinc|distens|sobrecarg|contractur|ligament|menisc|tend[ií]|muscul|gemelo|rodilla|tobillo|pubalgia|cirug|operad|edema|elongac|hombro|isquio|aductor|cu[aá]driceps|fisura|luxaci", low)
    v = str(b.get("hasta") or "")[:10]
    vt = BJ.vuelta(v, mot)
    texto = (R._re_plazo.sub("", mot).strip() or mot) if vt else mot
    return {"k": "les" if les else "baj", "v": v, "m": mot, "t": texto, **({"vt": vt} if vt else {})}
