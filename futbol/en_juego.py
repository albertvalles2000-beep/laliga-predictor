"""«En juego hoy» (c8, aprobada el 18/12/2026): dos o tres datos de lo que está en juego en un partido que falta.

- una racha que, con el resultado que toca, iguala o supera la mejor (o la peor) del equipo en nuestra base;
- un campo donde el visitante no gana desde hace años (o donde el local no gana a ese rival);
- un jugador a un gol de una cifra redonda en la Liga de esta temporada.

Todo sale de nuestros partidos (Primera o Segunda, desde la primera temporada de la base) y solo de lo jugado antes del
partido, así que se puede comprobar. Se dice siempre «en Liga» y «en Primera/Segunda desde <año>»: la base no tiene
Copa ni Europa, ni los años del equipo en otra categoría."""
from __future__ import annotations

import html

import pandas as pd

from . import config, nombres as N

e = html.escape
_NUM = {1: "una", 2: "dos", 3: "tres", 4: "cuatro", 5: "cinco", 6: "seis", 7: "siete", 8: "ocho", 9: "nueve"}
_NUM_M = {1: "un", 2: "dos", 3: "tres", 4: "cuatro", 5: "cinco", 6: "seis", 7: "siete", 8: "ocho", 9: "nueve"}
_CACHE: dict = {}
REDONDAS = (10, 15, 20, 25, 30, 35, 40)


def _n(k: int, fem: bool = False) -> str:
    return (_NUM if fem else _NUM_M).get(k, str(k))


def _liga() -> str:
    return "Segunda" if config.SEGUNDA else "Primera"


def _seq(matches: pd.DataFrame, before) -> dict:
    """Por equipo, la lista de (fecha, resultado G/E/P) de lo jugado antes de `before`, en orden."""
    k = ("seq", str(before))
    if k in _CACHE:
        return _CACHE[k]
    m = matches[matches.played.astype(bool) & (pd.to_datetime(matches.date) < pd.Timestamp(before).tz_localize(None)
                                                if pd.Timestamp(before).tzinfo else pd.to_datetime(matches.date) < pd.Timestamp(before))]
    m = m.sort_values("date")
    out: dict = {}
    for r in m.itertuples():
        for t, gf, ga in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
            out.setdefault(t, []).append((pd.Timestamp(r.date), "G" if gf > ga else "E" if gf == ga else "P"))
    _CACHE[k] = out
    return out


def _rachas(seq: list, ok) -> tuple[int, int]:
    """(racha actual, mejor racha) de partidos seguidos que cumplen `ok`. Un hueco de más de 200 días (el equipo
    estuvo en otra categoría) corta la racha."""
    cur = best = 0
    prev = None
    for d, res in seq:
        if prev is not None and (d - prev).days > 200:
            cur = 0
        cur = cur + 1 if ok(res) else 0
        best = max(best, cur)
        prev = d
    return cur, best


def _racha_frases(t: str, seq: list, desde: str) -> list[tuple[int, int, str]]:
    """(peso, cifra, frase) de las rachas de `t` que el partido puede llevar a su marca."""
    out = []
    casos = (("G", lambda x: x == "G", 4, "Si gana", "victorias seguidas", "su mejor racha", 30, True),
             ("noP", lambda x: x != "P", 8, "Si no pierde", "partidos seguidos sin perder", "su mejor racha", 20, False),
             ("noG", lambda x: x != "G", 7, "Si no gana", "partidos seguidos sin ganar", "su peor racha", 18, False),
             ("P", lambda x: x == "P", 4, "Si pierde", "derrotas seguidas", "su peor racha", 16, True))
    for _k, ok, minimo, si, que, marca, peso, fem in casos:
        cur, best = _rachas(seq, ok)
        nueva = cur + 1
        if cur < 2 or nueva < minimo or nueva < best:
            continue
        verbo = "y supera" if nueva > best else "e iguala"
        if nueva > best:
            frase = f"{si}, {N.el(t)} llega a {_n(nueva, fem)} {que} en Liga, {marca} en {_liga()} desde {desde}."
        else:
            frase = f"{si}, {N.el(t)} llega a {_n(nueva, fem)} {que} en Liga {verbo} {marca} en {_liga()} desde {desde}."
        out.append((peso + (5 if nueva > best else 0), nueva, frase))
    return out


def _campo(matches: pd.DataFrame, home: str, away: str, before, desde: str) -> list[tuple[int, int, str]]:
    """El visitante que no gana en ese campo (o el local que no gana en casa a ese rival) desde hace mucho."""
    b = pd.Timestamp(before)
    b = b.tz_localize(None) if b.tzinfo else b
    m = matches[matches.played.astype(bool) & (matches.home == home) & (matches.away == away) & (pd.to_datetime(matches.date) < b)]
    m = m.sort_values("date")
    if len(m) < 5:
        return []
    out = []
    for quien, gana in ((away, lambda r: r.ftag > r.fthg), (home, lambda r: r.fthg > r.ftag)):
        k, ult = 0, None
        for r in m.itertuples():
            if gana(r):
                k, ult = 0, pd.Timestamp(r.date)
            else:
                k += 1
        if k < 5:
            continue
        veces = f"{_n(k, True)} visitas" if quien == away else f"{_n(k, False)} partidos"
        if quien == away:
            frase = (f"{N.el(away, True)} no gana en Liga en el campo {N.del_(home)} desde {ult.year} ({veces})." if ult is not None else
                     f"{N.el(away, True)} no ha ganado nunca en Liga en el campo {N.del_(home)} desde {desde}: {veces}.")
        else:
            frase = (f"{N.el(home, True)} no gana en casa {N.al(away)} en Liga desde {ult.year} ({veces})." if ult is not None else
                     f"{N.el(home, True)} no ha ganado nunca en casa {N.al(away)} en Liga desde {desde}: {veces}.")
        out.append((12 + k, k, frase, quien))
    return out


def _goles(r, before) -> list[tuple[int, int, str]]:
    """Jugadores a un gol de una cifra redonda en la Liga de esta temporada (sin los que son baja)."""
    from . import bajas as _bj
    from . import db
    k = ("ps", str(r.season))
    if k not in _CACHE:
        ps = db.load_table("player_stats")
        mt = db.load_matches()[["match_id", "season", "date"]]
        ps = ps.merge(mt, on="match_id")
        _CACHE[k] = N.un_nombre(ps[ps.season == r.season])      # un nombre por jugador (23/12/2026)
    ps = _CACHE[k]
    b = pd.Timestamp(before)
    b = b.tz_localize(None) if b.tzinfo else b
    ps = ps[pd.to_datetime(ps.date) < b]
    out = []
    tot = ps.groupby("player").totalGoals.sum()   # todos los de la liga, para decir qué puesto ocupa (18/12/2026, pedido suyo)

    def puesto(n: int) -> str:
        pos = int((tot > n).sum()) + 1
        emp = int((tot == n).sum()) - 1
        con = "" if emp <= 0 else f", empatado con {('otro', 'otros dos', 'otros tres', 'otros cuatro')[emp - 1]}" if emp <= 4 else f", empatado con {emp} más"
        if pos == 1:
            return " y es el máximo goleador" if emp <= 0 else f" y va primero entre los goleadores{con}"
        return f" y es el {pos}.º máximo goleador{con}"

    for t in (r.home, r.away):
        from . import fichajes as _fc
        fuera = {x["jugador"] for x in _bj.active_for(t, b)} | _fc.se_fue(t, b)
        g = ps[ps.team == t].groupby("player").totalGoals.sum()
        for p, n in g.items():
            n = int(n)
            if n + 1 in REDONDAS and p not in fuera:
                out.append((10 + n, n + 1, f"{p} lleva {_n(n)} goles en esta Liga{puesto(n)}: con uno más llega a {_vecesn(n + 1)}.", p, t))
    return out


# ---------------------------------------------------------------------------------------------------------------
# Datos nuevos (aprobados el 18/12/2026, todos: «todos molan pero no los metamos todos en cada partido, 3 o 4 datos»)
_MES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")


def _cuando(f) -> str:
    """«diciembre de 2025» si la fecha trae mes; «2021» si solo trae año."""
    f = str(f or "")
    if len(f) >= 7 and f[4] == "-":
        return f"{_MES[int(f[5:7]) - 1]} de {f[:4]}"
    return f[:4]


def _vecesn(k: int) -> str:
    return _n(k) if k < 10 else str(k)


def _historial(matches: pd.DataFrame, b) -> dict:
    """Por equipo, [(fecha, en casa, goles a favor, en contra)] de liga antes de `b`, en orden."""
    k = ("hist", str(b))
    if k in _CACHE:
        return _CACHE[k]
    m = matches[matches.played.astype(bool) & (pd.to_datetime(matches.date) < b)].sort_values("date")
    out: dict = {}
    for r in m.itertuples():
        d = pd.Timestamp(r.date)
        out.setdefault(r.home, []).append((d, True, int(r.fthg), int(r.ftag)))
        out.setdefault(r.away, []).append((d, False, int(r.ftag), int(r.fthg)))
    _CACHE[k] = out
    return out


def _seguidos(xs: list, ok) -> int:
    """Cuántos de los últimos `xs` (en orden) cumplen `ok` seguidos; un hueco de más de 200 días corta la cuenta."""
    k, prev = 0, None
    for x in reversed(xs):
        if prev is not None and (prev - x[0]).days > 200:
            break
        if not ok(x):
            break
        k, prev = k + 1, x[0]
    return k


def _racha_curso(t: str, H: list) -> list[dict]:
    """La racha que lleva ahora (aunque no sea su marca): la más larga de las cuatro."""
    casos = ((lambda x: x[2] > x[3], 3, "victorias seguidas", True, 9),
             (lambda x: x[2] >= x[3], 5, "partidos seguidos sin perder", False, 8),
             (lambda x: x[2] <= x[3], 5, "partidos seguidos sin ganar", False, 8),
             (lambda x: x[2] < x[3], 3, "derrotas seguidas", True, 8))
    best = None
    for ok, minimo, que, fem, peso in casos:
        k = _seguidos(H, ok)
        if k >= minimo and (best is None or k - minimo > best[0]):
            best = (k - minimo, k, que, fem, peso)
    if not best:
        return []
    _, k, que, fem, peso = best
    return [dict(peso=peso + k, n=k, txt=f"{N.el(t, True)} lleva {_n(k, fem) if k < 10 else k} {que} en Liga.", tipo="racha", team=t)]


def _goles_eq(t: str, H: list, venue: str) -> list[dict]:
    """Marcando o sin marcar, porterías a cero y partidos con goles (o cerrados)."""
    out = []
    k = _seguidos(H, lambda x: x[2] > 0)
    if k >= 6:
        out.append(dict(peso=8 + k, n=k, txt=f"{N.el(t, True)} ha marcado en sus {_vecesn(k)} últimos partidos de Liga.", tipo="marca", team=t))
    k = _seguidos(H, lambda x: x[2] == 0)
    if k >= 3:
        out.append(dict(peso=9 + k, n=k, txt=f"{N.el(t, True)} lleva {_vecesn(k)} partidos seguidos sin marcar en Liga.", tipo="marca", team=t))
    casa = venue == "home"
    Hv = [x for x in H if x[1] == casa]
    lugar = "en casa" if casa else "fuera de casa"
    k = _seguidos(Hv, lambda x: x[3] == 0)
    if k >= 3:
        out.append(dict(peso=9 + k, n=k, txt=f"{N.el(t, True)} no encaja {lugar} desde hace {_vecesn(k)} partidos de Liga.", tipo="cero", team=t))
    else:
        k = _seguidos(H, lambda x: x[3] == 0)
        if k >= 3:
            out.append(dict(peso=9 + k, n=k, txt=f"{N.el(t, True)} lleva {_vecesn(k)} partidos seguidos sin encajar en Liga.", tipo="cero", team=t))
    k = _seguidos(Hv, lambda x: x[2] + x[3] >= 3)
    if k >= 4:
        out.append(dict(peso=7 + k, n=k, txt=f"Los {_vecesn(k)} últimos partidos {N.del_(t)} {lugar} han tenido tres goles o más.", tipo="goles", team=t))
    else:
        k = _seguidos(Hv, lambda x: x[2] + x[3] <= 2)
        if k >= 6:
            out.append(dict(peso=6 + k, n=k, txt=f"Los {_vecesn(k)} últimos partidos {N.del_(t)} {lugar} se han quedado en dos goles o menos.", tipo="goles", team=t))
    return out


def _cara(matches: pd.DataFrame, home: str, away: str, b) -> list[dict]:
    """Racha contra ese rival en cualquier campo."""
    m = matches[matches.played.astype(bool) & (pd.to_datetime(matches.date) < b)
                & (((matches.home == home) & (matches.away == away)) | ((matches.home == away) & (matches.away == home)))].sort_values("date")
    if len(m) < 4:
        return []
    out = []
    for t, o in ((home, away), (away, home)):
        xs = [(pd.Timestamp(r.date), r.home == t, int(r.fthg if r.home == t else r.ftag), int(r.ftag if r.home == t else r.fthg)) for r in m.itertuples()]
        sin = 0
        for x in reversed(xs):
            if x[2] > x[3]:
                break
            sin += 1
        gana = 0
        for x in reversed(xs):
            if x[2] <= x[3]:
                break
            gana += 1
        if sin >= 6:
            ult = next((x[0] for x in reversed(xs) if x[2] > x[3]), None)
            cola = f"desde {ult.year}" if ult is not None else "en nuestra base"
            out.append(dict(peso=11 + sin, n=sin, txt=f"{N.el(t, True)} no gana {N.al(o)} en Liga {cola}: {_vecesn(sin)} partidos.", tipo="campo", team=t))
        elif gana >= 4:
            out.append(dict(peso=11 + gana, n=gana, txt=f"{N.el(t, True)} ha ganado sus {_vecesn(gana)} últimos partidos de Liga contra {N.el(o)}.", tipo="campo", team=t))
    return out


def _ps(season, b) -> pd.DataFrame:
    from . import db
    k = ("ps", str(season))
    if k not in _CACHE:
        ps = db.load_table("player_stats")
        mt = db.load_matches()[["match_id", "season", "date"]]
        ps = ps.merge(mt, on="match_id")
        _CACHE[k] = N.un_nombre(ps[ps.season == season])
    ps = _CACHE[k]
    return ps[pd.to_datetime(ps.date) < b]


def _puesto(tot: pd.Series, n: int, que: str, que1: str) -> str:
    pos = int((tot > n).sum()) + 1
    emp = int((tot == n).sum()) - 1
    con = "" if emp <= 0 else (f", empatado con {('otro', 'otros dos', 'otros tres', 'otros cuatro')[emp - 1]}" if emp <= 4 else f", empatado con {emp} más")
    if pos == 1:
        return f" y es {que1}" if emp <= 0 else f" y va primero{con}"
    return f" y es el {pos}.º {que}{con}"


def _jugadores(r, t: str, b, fuera: set) -> list[dict]:
    """Marca seguido, asistencias y portero."""
    ps = _ps(r.season, b)
    out = []
    pt = ps[(ps.team == t) & (ps.minutes > 0)].sort_values("date")
    for p, g in pt.groupby("player"):
        if p in fuera:
            continue
        k = 0
        for v in reversed(g.totalGoals.tolist()):
            if v <= 0:
                break
            k += 1
        if k >= 3:
            out.append(dict(peso=10 + k, n=k, txt=f"{p} ha marcado en sus {_vecesn(k)} últimos partidos de Liga.", tipo="jmarca", team=t, jug=p))
    tot = ps.groupby("player").goalAssists.sum()
    for p, n in ps[ps.team == t].groupby("player").goalAssists.sum().items():
        n = int(n)
        if n + 1 in (5, 10, 15, 20) and p not in fuera and int((tot > n).sum()) < 5:
            out.append(dict(peso=8 + n // 2, n=n + 1, txt=(f"{p} lleva {_n(n, True) if n < 10 else n} asistencias en esta Liga"
                                                          f"{_puesto(tot, n, 'que más da', 'el que más da')}: con una más llega a {_vecesn(n + 1)}."),
                            tipo="asis", team=t, jug=p))
    gk = pt[pt.pos == "G"]
    if len(gk):
        p = gk.groupby("player").minutes.sum().idxmax()      # el portero que más juega
        if p not in fuera:
            g = gk[gk.player == p]
            k = 0
            for v in reversed(g.goalsConceded.tolist()):
                if v > 0:
                    break
                k += 1
            ceros = int(((g.goalsConceded == 0) & (g.minutes >= 85)).sum())
            if k >= 3:
                out.append(dict(peso=11 + k, n=k, txt=f"{p} lleva {_vecesn(k)} partidos seguidos sin encajar en Liga.", tipo="portero", team=t, jug=p))
            elif ceros + 1 in (5, 10, 15, 20):
                out.append(dict(peso=8, n=ceros + 1, txt=f"{p} lleva {_n(ceros, True) if ceros < 10 else ceros} porterías a cero en esta Liga: con una más llega a {_vecesn(ceros + 1)}.",
                                tipo="portero", team=t, jug=p))
    return out


def _club_es(nombre: str, team: str) -> bool:
    """¿El club de una trayectoria es `team` (y no su filial)?"""
    from . import crests
    try:
        k, _, fil = crests.club(nombre)
    except Exception:
        return False
    return k == team and not fil


def _personas(r, t: str, o: str, b, fuera: set, primero: bool) -> list[dict]:
    """El entrenador ante su ex equipo o en su estreno, y un jugador ante su ex equipo."""
    out = []
    try:
        from . import entrenadores
        f = entrenadores.ficha(t) or {}
    except Exception:
        f = {}
    co = f.get("entrenador")
    if co:
        from . import report as _R
        nom = _R._nombre_ent(co)
        lk = ("ent", t, nom)
        for c in (f.get("bio") or {}).get("clubes") or []:
            if c.get("fin") and _club_es(c.get("club") or "", o):
                out.append(dict(peso=20, n="ex", txt=f"{nom} se mide {N.al(o)}, al que entrenó hasta {_cuando(c['fin'])}.",
                                tipo="ent", team=t, lk=lk))
                break
        if primero and f.get("desde"):
            d = pd.Timestamp(f["desde"])
            if (b - d).days <= 70:
                m = MREF.get("m")
                if m is not None:
                    hechos = m[m.played.astype(bool) & (pd.to_datetime(m.date) >= d) & (pd.to_datetime(m.date) < b) & ((m.home == t) | (m.away == t))]
                    if not len(hechos):
                        out.append(dict(peso=22, n="1.º", txt=f"Primer partido de {nom} en el banquillo {N.del_(t)}.", tipo="estreno", team=t, lk=lk))
                    elif r.home == t and not len(hechos[hechos.home == t]):
                        out.append(dict(peso=18, n="1.º", txt=f"Primer partido de {nom} en casa con {N.el(t)}.", tipo="estreno", team=t, lk=lk))
    # jugador ante su ex: el que más juega de los que pasaron por el rival (no por su filial)
    try:
        import json
        from . import config as _cf
        bio = _CACHE.get("bio")
        if bio is None:
            bio = _CACHE["bio"] = json.loads((_cf.DATA_DIR / "jugadores_bio.json").read_text(encoding="utf-8"))
        ps = _ps(r.season, b)
        if "psall" not in _CACHE:
            from . import db
            pa = db.load_table("player_stats")[["match_id", "team", "player_id", "minutes"]]
            pa = pa[pa.minutes > 0].merge(db.load_matches()[["match_id", "season", "date"]], on="match_id")
            _CACHE["psall"] = pa
        pa = _CACHE["psall"]
        pa = pa[pd.to_datetime(pa.date) < b]
        g = ps[(ps.team == t) & (ps.minutes > 0)].groupby(["player_id", "player"]).minutes.sum().sort_values(ascending=False)
        for (pid, p), mins in g.items():
            if mins < 300 or p in fuera:
                continue
            # tiene que haber jugado con el primer equipo del rival en Liga (no basta la cantera: Yeremay y el Madrid)
            temps = sorted(pa[(pa.player_id == pid) & (pa.team == o)].season.unique())
            if not temps:
                continue
            x = bio.get(str(pid)) or {}
            cuando = None
            for c in (x.get("wd") or {}).get("cl") or []:
                if (not c.get("sel") and c.get("d") and c.get("h") and c["d"] != c["h"] and _club_es(c.get("e") or "", o)
                        and int(c["d"]) <= int(str(temps[0])[:4]) and int(c["h"]) >= int(str(temps[-1])[:4])):
                    cuando = f"de {c['d']} a {c['h']}"
            if not cuando:
                cuando = (f"en la temporada {temps[0]}" if len(temps) == 1 else f"de la {temps[0]} a la {temps[-1]}")
            out.append(dict(peso=12, n="ex", txt=f"{p} se mide {N.al(o)}, donde jugó {cuando}.", tipo="exjug", team=t, jug=p))
            break
    except Exception:
        pass
    return out


def _arbitro(r, matches: pd.DataFrame, b) -> list[dict]:
    """Cómo le va a cada equipo con el árbitro del partido."""
    ref = getattr(r, "referee", None)
    try:
        from . import arbitro as _arb
        ref = _arb._designados().get(r.match_id) or ref
    except Exception:
        pass
    if not isinstance(ref, str) or not ref.strip():
        return []
    ref = ref.strip()
    m = matches[matches.played.astype(bool) & (pd.to_datetime(matches.date) < b) & (matches.referee.astype(str).str.strip() == ref)]
    out = []
    for t in (r.home, r.away):
        x = m[(m.home == t) | (m.away == t)]
        n = len(x)
        if n < 5:
            continue
        w = int(((x.home == t) & (x.fthg > x.ftag)).sum() + ((x.away == t) & (x.ftag > x.fthg)).sum())
        if w / n >= 0.7 or w == 0 or (n >= 8 and w / n <= 0.15):
            txt = (f"Con {ref} de árbitro, {N.el(t)} ha ganado {_vecesn(w)} de sus {_vecesn(n)} partidos de Liga." if w else
                   f"Con {ref} de árbitro, {N.el(t)} no ha ganado ninguno de sus {_vecesn(n)} partidos de Liga.")
            out.append(dict(peso=10 + (3 if w == 0 or w / n >= 0.8 else 0), n=f"{w}/{n}", txt=txt[0].upper() + txt[1:], tipo="arb", team=t,
                            lk=("arb", t, ref)))
    return out


def _si_gana(r, matches: pd.DataFrame, b) -> list[dict]:
    """Qué pasaría con una victoria, con la tabla de hoy (sin contar lo que hagan los demás)."""
    m = matches[matches.played.astype(bool) & (matches.season == r.season) & (pd.to_datetime(matches.date) < b)]
    if m.empty:
        return []
    teams = sorted(set(matches[matches.season == r.season].home) | set(matches[matches.season == r.season].away))
    pts = {t: 0 for t in teams}
    dg = {t: 0 for t in teams}
    for x in m.itertuples():
        pts[x.home] += 3 if x.fthg > x.ftag else 1 if x.fthg == x.ftag else 0
        pts[x.away] += 3 if x.ftag > x.fthg else 1 if x.fthg == x.ftag else 0
        dg[x.home] += x.fthg - x.ftag; dg[x.away] += x.ftag - x.fthg
    orden = sorted(teams, key=lambda t: (-pts[t], -dg[t], t))
    n = len(orden)
    seg = bool(config.SEGUNDA)
    zonas = ([("ascenso", 2, "entraría en los puestos de ascenso directo"), ("playoff", 6, "entraría en los puestos de playoff")] if seg else
             [("champions", 4, "entraría en los puestos de Champions")])
    desc = n - 4 if seg else n - 3     # último puesto que se salva (18.º de 22 en Segunda, 17.º de 20 en Primera)
    out = []
    for t in (r.home, r.away):
        pos = orden.index(t) + 1
        p3 = pts[t] + 3
        txt, peso = None, 0
        lider = orden[0]
        if pos > 1 and p3 > pts[lider]:
            txt, peso = "se pondría líder", 26
        else:
            for _, z, frase in zonas:
                if pos > z and p3 > pts[orden[z - 1]]:
                    txt, peso = frase, 20
                    break
            if not txt and pos > desc and p3 > pts[orden[desc - 1]]:
                txt, peso = "saldría del descenso", 24
        if txt:
            out.append(dict(peso=peso, n="+3", txt=f"Si gana, {N.el(t)} {txt}, a falta de lo que hagan los demás.",
                            tipo="tabla", team=t))
    return out


MREF: dict = {}
MAX_DATOS = 4


def datos(r, matches: pd.DataFrame) -> list[dict]:
    """Hasta tres datos para el partido `r` (una fila de matches que falta)."""
    desde = str(matches.season.min())[:4]
    S = _seq(matches, r.date)
    cand = []
    fut = matches[~matches.played.astype(bool)]
    for t in (r.home, r.away):
        # la racha y los goles, solo en el próximo partido de cada equipo: en uno posterior dependen de lo que pase antes
        antes = fut[((fut.home == t) | (fut.away == t)) & (pd.to_datetime(fut.date) < pd.to_datetime(r.date))]
        if len(antes):
            continue
        cand += [dict(peso=w, n=n, txt=f, tipo="racha", team=t) for w, n, f in _racha_frases(t, S.get(t, []), desde)]
    cand += [dict(peso=w, n=n, txt=f, tipo="campo", team=q) for w, n, f, q in _campo(matches, r.home, r.away, r.date, desde)]
    try:
        cand += [dict(peso=w, n=n, txt=f, tipo="gol", team=t, jug=p) for w, n, f, p, t in _goles(r, r.date)
                 if not len(fut[((fut.home == t) | (fut.away == t)) & (pd.to_datetime(fut.date) < pd.to_datetime(r.date))])]
    except Exception:
        pass
    # los datos nuevos del 18/12/2026
    MREF["m"] = matches
    b = pd.Timestamp(r.date)
    b = b.tz_localize(None) if b.tzinfo else b
    H = _historial(matches, b)
    try:
        from . import bajas as _bj
        fuera_ = {t: {x["jugador"] for x in _bj.active_for(t, b)} for t in (r.home, r.away)}
    except Exception:
        fuera_ = {r.home: set(), r.away: set()}
    from . import fichajes as _fc          # ni los que ya se han ido
    fuera_ = {t: v | _fc.se_fue(t, b) for t, v in fuera_.items()}
    proximo = {}
    for t, o, v in ((r.home, r.away, "home"), (r.away, r.home, "away")):
        antes = fut[((fut.home == t) | (fut.away == t)) & (pd.to_datetime(fut.date) < pd.to_datetime(r.date))]
        proximo[t] = not len(antes)
        for fn in ((lambda: _racha_curso(t, H.get(t, [])) + _goles_eq(t, H.get(t, []), v) + _jugadores(r, t, b, fuera_[t]))
                   if proximo[t] else (lambda: []),
                   lambda: _personas(r, t, o, b, fuera_[t], proximo[t])):
            try:
                cand += fn()
            except Exception as ex:
                print(f"[aviso] en juego hoy ({t}): {ex}")
    for fn in (lambda: _cara(matches, r.home, r.away, b), lambda: _arbitro(r, matches, b),
               lambda: _si_gana(r, matches, b) if all(proximo.values()) else []):
        try:
            cand += fn()
        except Exception as ex:
            print(f"[aviso] en juego hoy ({r.home}-{r.away}): {ex}")
    cand.sort(key=lambda x: -x["peso"])
    # como mucho un dato de cada tipo por equipo, cuatro en total y repartidos entre los dos (pedido el 18/12/2026: «3 o 4
    # datos», «mitad y mitad»): primero dos de cada uno como mucho; si uno no tiene, el otro llega a tres
    out, vistos = [], set()
    for tope in (2, 3):
        for c in cand:
            key = (c["tipo"], c["team"])
            if key in vistos or c in out or sum(x["team"] == c["team"] for x in out) >= tope:
                continue
            if c["tipo"] in ("racha", "marca", "cero", "goles") and sum(x["tipo"] in ("racha", "marca", "cero", "goles") for x in out) >= 2:
                continue          # que no sean todo rachas
            vistos.add(key)
            out.append(c)
            if len(out) == MAX_DATOS:
                break
        if len(out) == MAX_DATOS:
            break
    out.sort(key=lambda x: -x["peso"])
    return out


def html_(r, matches: pd.DataFrame, jl=None) -> str:
    """El bloque «En juego hoy» de la ficha del partido (vacío si no hay nada que contar)."""
    from . import crests
    try:
        xs = datos(r, matches)
    except Exception as ex:
        print(f"[aviso] en juego hoy ({r.home}-{r.away}): {ex}")
        return ""
    if not xs:
        return ""
    lis = []
    for i, x in enumerate(xs):
        txt = e(x["txt"])
        if x.get("jug") and jl:
            txt = txt.replace(e(x["jug"]), jl(x["jug"], x["team"]), 1)
        lk = x.get("lk")
        if lk and lk[0] == "ent":     # el entrenador y el árbitro también se pueden pulsar
            from .equipos import tslug
            txt = txt.replace(e(lk[2]), f"<a class='en-a' href='#ent-{tslug(lk[1])}'>{e(lk[2])}</a>", 1)
        elif lk and lk[0] == "arb":
            from . import arbitro as _arb
            txt = txt.replace(e(lk[2]), _arb.arb_a(lk[2]), 1)
        nn = str(x["n"])
        if nn == "ex":      # «Ley del EX», con EX en mayúsculas (pedido el 18/12/2026)
            cifra = "<b class='ejh-x'>Ley del EX</b>"
        else:
            cifra = f"<b{' class=ejh-s' if len(nn) > 2 else ''}>{e(nn)}</b>"
        lis.append(f"<li style='--i:{i}'><span class='ejh-n'>{crests.img(x['team'], 22)}{cifra}</span><p>{txt}</p></li>")
    return f"<div class='panel ejh'><h3>En juego hoy</h3><ul class='ejh-l'>{''.join(lis)}</ul></div>"


CSS = """
.ejh-l { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; align-content: start; }
.ejh-l li { display: grid; grid-template-columns: 74px minmax(0, 1fr); align-items: center; gap: 12px; padding: 10px 12px; background: var(--surface-2, #f1f4f8); border-left: 3px solid #f0b23e; }
.ejh-n { display: flex; align-items: center; gap: 6px; } .ejh-n b { font: 400 30px/1 var(--titular, "Anton"), sans-serif; color: #12263a; }
.ejh-n b.ejh-s { font-size: 21px; letter-spacing: .01em; }
.ejh-n b.ejh-x { display: block; font-size: 20px; line-height: .98; text-transform: uppercase; }   /* «LEY DEL EX», todo en grande (18/12/2026) */
.ejh-l p { margin: 0; font: 400 15px/1.45 var(--body); text-align: justify; color: var(--fg); }
@media (prefers-reduced-motion: no-preference) { .ejh-l li { animation: mv-up .45s cubic-bezier(.2,.7,.2,1) backwards; animation-delay: calc(var(--i, 0) * 70ms); } }
"""
