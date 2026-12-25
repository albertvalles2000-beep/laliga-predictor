"""Mapa de tiros que se filtra y se compara (opción C de los bocetos, aprobada el 17/12/2026: «creo que la C»), en tres
dimensiones desde el 25/12/2026 (boceto aprobado; sustituye al campo plano). Va en Estadísticas, en la ficha de equipo y,
desde el 17/12/2026 («en cada jugador también»), en la ficha de jugador.

Dos modos sobre el mismo césped:
- «Uno encima del otro»: dos jugadores (o dos equipos) a la vez, cada uno con su color, con sus cifras enfrentadas. Con
  «Sin comparar», un solo equipo o jugador con los colores de siempre (gol, a puerta, fuera, bloqueado).
- «Zonas frente a la media»: el campo en casillas con la parte de sus tiros que sale de cada una, frente a la media de la
  liga (azul, más que la media; gris, menos).
Filtros de resultado, con qué, jugada y minuto. Solo Primera: en Segunda la narración no trae dónde fue cada tiro.

Cada tiro lleva su final en la portería (izquierda, centro o derecha y altura) cuando la narración lo dice (`final`); si no
casa con la narración, solo se dibuja su sitio.

Los tiros van en tiros/<temporada>.json (se publica junto al panel, como jugadores/ y onces/) y la escena, en
`futbol/tacto/` (`tiros.js`, `escena.js`, `three.min.js`, `grada.jpg`): todo se descarga cuando el mapa se acerca a la
vista. Hasta entonces, y sin WebGL, se ve el mapa dibujado de siempre.
"""
from __future__ import annotations

import html
import json
import re

from . import config, crests, db, tacto
from . import nombres as N

RES = ["gol", "puerta", "fuera", "palo", "bloqueado"]
CU = ["derecha", "izquierda", "cabeza", "otra"]
SI = ["juego", "contraataque", "corner", "balon_parado", "penalti"]


def final(texto: str, resultado: str) -> list[int] | None:
    """Dónde acabó el tiro según su narración: [lado, altura, por poco]. Lado 1 izquierda de quien ataca, -1 derecha, 0 sin
    lado (centro o sin decir); altura 0 baja o sin decir, 1 arriba, 2 al larguero, 3 por encima. None si no lo dice."""
    t = re.sub(r" by [^)]*\)", "", texto.split("Assisted by")[0])   # fuera el portero y su equipo
    izq = re.search(r"\bleft (corner|post)|to the left\b|(top|bottom) left", t)
    der = re.search(r"\bright (corner|post)|to the right\b|(top|bottom) right", t)
    lado = 1 if izq else -1 if der else 0
    alto = (3 if re.search("too high|high and wide", t) else 2 if "hits the bar" in t
            else 1 if re.search(r"top (left|right|centre)|high centre", t) else 0)
    poco = 1 if re.search(r"is close\b|just a bit", t) else 0
    if resultado in ("gol", "puerta") and not (lado or "centre of the goal" in t):
        return None
    if resultado == "fuera" and not (lado or alto == 3):
        return None
    if resultado == "palo" and not (lado or alto == 2):
        return None
    return [lado, alto, poco]


def _finales(sh) -> dict:
    """{índice de fila de `sh`: final}, casando cada tiro con su jugada en data/raw/espn_pbp (jugador y sitio; entre varias,
    la del minuto más cercano)."""
    ev = dict(db.query("SELECT match_id, event_id FROM espn_events").itertuples(index=False, name=None))
    jugadas: dict = {}
    out = {}
    for r in sh.itertuples():
        eid = str(ev.get(r.match_id, "")).split(".")[0]
        if eid not in jugadas:
            try:
                jugadas[eid] = json.loads((config.RAW_DIR / "espn_pbp" / f"{eid}.json").read_text(encoding="utf-8"))["plays"]
            except (OSError, ValueError, KeyError):
                jugadas[eid] = []
        c = [p for p in jugadas[eid] if (p.get("who") or [None])[0] == r.jugador and p.get("x") == r.x and p.get("y") == r.y]
        if c:
            p = min(c, key=lambda p: abs((p.get("sec") or 0) / 60 - r.minuto))
            f = final(p.get("txt") or "", r.resultado)
            if f:
                out[r.Index] = f
    return out


def datos(season: str, fichas: set | None = None) -> dict | None:
    """Todos los tiros de Liga de la temporada con posición, en filas cortas para el navegador."""
    from . import fichas_extra as FX
    sh = FX._tiros(season)
    if not FX._con_posicion(sh):
        return None
    sh = sh[sh.x.notna() & sh.y.notna()]
    m = FX._partidos(season)
    pl = m[m.played == 1]
    eqs = sorted(set(sh.team) | set(pl.home) | set(pl.away))
    ei = {t: i for i, t in enumerate(eqs)}
    jug = sorted(set(sh.jugador.dropna()) | set(sh.asistente.dropna()) - {""})
    ji = {j: i for i, j in enumerate(jug)}
    md = dict(zip(m.match_id, m.matchday)) if "matchday" in m else {}
    from . import report as _rp
    import urllib.parse as _up
    mids = sorted(set(sh.match_id))                      # a qué partido lleva «Ver el partido» (19/12/2026)
    pi = {x: i for i, x in enumerate(mids)}
    def _href(x):
        sl = _rp.slug(x)
        fs = fichas or set()
        return f"#{sl}-final" if f"{sl}-final" in fs else f"#{sl}" if sl in fs else f"#a/{_up.quote(x)}"
    fin = _finales(sh)
    rows = []
    for r in sh.itertuples():
        mi = float(r.minuto)
        minuto = int(mi) + 1 if r.parte == 2 else int(min(mi + 1, 45))   # el añadido va en el 45 y en el 90
        # la y va del revés (22/12/2026): en la base, y alta es la izquierda de quien ataca y el campo se dibuja atacando hacia arriba
        rows.append([ei[r.team], ji.get(r.jugador, -1), round(float(r.x), 1), round(100 - float(r.y), 1),
                     RES.index(r.resultado) if r.resultado in RES else 2, CU.index(r.cuerpo) if r.cuerpo in CU else 3,
                     SI.index(r.situacion) if r.situacion in SI else 0, minuto, ei.get(r.rival, -1),
                     int(md.get(r.match_id, 0) or 0), ji.get(r.asistente, -1) if r.resultado == "gol" else -1, pi[r.match_id]]
                    + fin.get(r.Index, []))
    npart = [int(((pl.home == t) | (pl.away == t)).sum()) for t in eqs]
    club = {r.jugador: r.team for r in sh.itertuples()}
    club.update({r.asistente: r.team for r in sh.itertuples() if r.asistente not in club})
    def _ficha(j):
        h = re.search(r"#j/[^'\"]+", _rp.jl(j, club.get(j)))
        return h.group(0) if h else ""
    return {"f": [_ficha(j) for j in jug], "eq": [N.oficial(t) for t in eqs], "el": [N.el(t) for t in eqs], "k": eqs, "s": [crests.tslug(t) for t in eqs], "n": npart, "j": jug, "l": [_href(x) for x in mids], "r": rows}


def escribir(season: str, fichas: set | None = None) -> int:
    """Escribe reports/tiros/<temporada>.json. Devuelve cuántos tiros lleva (0 si la liga no tiene posiciones)."""
    D = datos(season, fichas)
    if not D:
        return 0
    d = config.REPORTS_DIR / "tiros"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{season}.json").write_text(json.dumps(D, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return len(D["r"])


def bloque_html(team: str = "", dentro: str = "") -> str:
    """El contenedor que el navegador convierte en el mapa C. `team`: el equipo de la ficha (vacío en Estadísticas).
    `dentro`: el mapa dibujado que se ve hasta que carga la escena y si no hay WebGL."""
    return f"<div class='mtc' data-t='{html.escape(team, quote=True)}' data-tacto='tiros'>{dentro}</div>"


def _reserva_liga(sh) -> str:
    """El dibujo de reserva de Estadísticas: los dos máximos goleadores (de distinto equipo) uno encima del otro, como arranca
    la escena."""
    from . import fichas_extra as FX
    from . import report as _rp
    t = sh.dropna(subset=["jugador"]).assign(es_gol=lambda d: d.resultado == "gol")
    g = t.groupby(["team", "jugador"]).es_gol.agg(["sum", "size"]).sort_values(["sum", "size"], ascending=False)
    if len(g) < 2:
        return ""
    a = g.index[0]
    b = next((k for k in g.index[1:] if k[0] != a[0]), g.index[1])
    puntos, ley = "", ""
    for (eq, nom), color in ((b, "#4fc3f7"), (a, "#f0b23e")):
        d = t[(t.team == eq) & (t.jugador == nom) & t.x.notna() & (t.x >= 50) & (t.x < 99.5) & (t.y > 1) & (t.y < 99)].sort_values("es_gol")
        puntos += "".join(f"<circle cx='{100 - r.y:.1f}' cy='{(100 - r.x) * 1.2:.1f}' r='{1.3 if r.es_gol else 1.1}' "
                          + (f"style='fill:{color}'" if r.es_gol else f"style='fill:none;stroke:{color};stroke-width:.42'") + "/>"
                          for r in d.itertuples())
        ley = f"<span><i style='background:{color}'></i>{_rp.jl(nom, eq)}</span>" + ley
    return (f"<div class='fe-mt'><svg class='fe-v' viewBox='0 0 100 60' role='img' aria-label='Mapa de tiros de {html.escape(a[1], quote=True)} y "
            f"{html.escape(b[1], quote=True)}'>{FX._campo()}{puntos}</svg><div class='fe-mt-k'>{ley}<span>Relleno, gol</span></div></div>")


def estadisticas_html(season: str = "", cuerpo: bool = False) -> str:
    """El bloque de Estadísticas (Primera): los dos máximos goleadores uno encima del otro, de inicio. Va plegado (B22,
    20/12/2026: es secundario) con una línea a la vista: cuántos tiros y goles lleva la liga y quién más remata."""
    if config.LIGA != "1":
        return ""
    from .tema import pleg
    resumen, reserva = "", ""
    try:
        from . import fichas_extra as FX
        from . import report as _rp
        sh = FX._tiros(season)
        if len(sh):
            reserva = _reserva_liga(sh)
            miles = lambda v: f"{int(v):,}".replace(",", ".")
            g = int((sh.resultado == "gol").sum())
            resumen = f"{miles(len(sh))} tiros y {miles(g)} goles esta temporada"
            try:   # 21/12/2026: la cabecera de Estadísticas cuenta los goles de los marcadores (521); los tiros, los de jugadores (504)
                _m = _rp.MATCHES_REF.get("m")
                _mm = _m[(_m.season == season) & _m.played] if _m is not None else None
                _pp = int((_mm.fthg + _mm.ftag).sum()) - g if _mm is not None and len(_mm) else 0
                if _pp > 0:
                    resumen += " (sin el gol en propia puerta)" if _pp == 1 else f" (sin {'los ' + N.letra9(miles(_pp))} en propia puerta)"
            except Exception:
                pass
            vc = sh.dropna(subset=["jugador"]).groupby("jugador").size().sort_values(ascending=False)
            if len(vc):
                nom = vc.index[0]
                eq = sh[sh.jugador == nom].team.iloc[-1]
                resumen += f" · El que más remata: {_rp.jl(nom, eq)}, {int(vc.iloc[0])}"
    except Exception:
        resumen = ""
    cuerpo_ = ("<p class='note'>Elige dos jugadores o dos equipos y compáralos en el mismo campo, o mira desde dónde tira un equipo "
              "frente a la media de la liga. Los filtros valen para los dos.</p>" + bloque_html(dentro=reserva))
    _mapa = pleg('Ver el mapa de tiros', cuerpo_, resumen)
    return _mapa if cuerpo else f"<section class='panel st-sec' id='est-mapa'><h2>Mapa de tiros</h2>{_mapa}</section>"


CSS = """
/* mapa de tiros C (17/12/2026) */
.mtc { --mA: #f0b23e; --mB: #4fc3f7; position: relative; }   /* 18/12/2026: ámbar y celeste, que se separan bien sobre el césped (2C) */
.mtc:not(.mtc-3dok) { overflow: hidden; }
.mtc.mtc-3dok > :not(.mtc-vivo) { display: none; }   /* el dibujo de reserva se va cuando la escena ya se ve */
.mtc .mtc-vivo { text-align: left; }
.mtc .mtc-vivo.mtc-esperando { position: absolute; left: 0; right: 0; top: 0; visibility: hidden; }
.mtc .mtc-top { display: flex; flex-wrap: wrap; gap: 10px 14px; align-items: center; margin-bottom: 12px; }
.mtc .mtc-seg { display: inline-flex; box-shadow: 0 0 0 1px #cfd8e1 inset; }
.mtc .mtc-seg button { font: 600 12.5px var(--display, sans-serif); letter-spacing: .05em; text-transform: uppercase; color: #12263a; background: #fff;
  border: 0; padding: 9px 12px; min-height: 38px; cursor: pointer; }
.mtc .mtc-seg button[aria-pressed="true"] { background: #12263a; color: #fff; box-shadow: inset 0 -3px 0 #f0b23e; }
.mtc .mtc-who { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 12px; margin-bottom: 12px; }
.mtc .mtc-who > div { min-width: 0; }
.mtc .mtc-who .mtc-sw { display: block; height: 4px; margin-bottom: 6px; }
.mtc .mtc-who .mtc-sw[hidden] { display: block; visibility: hidden; }
.mtc .mtc-sel { display: flex; flex-wrap: wrap; gap: 6px; }
.mtc select { flex: 1 1 150px; min-width: 0; font: 500 14px var(--display, sans-serif); color: #12263a; background: #fff; border: 1px solid #cfd8e1;
  padding: 8px 10px; min-height: 40px; }
.mtc select:focus-visible, .mtc button:focus-visible { outline: 2px solid #f0b23e; outline-offset: 2px; }
.mtc .mtc-g { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 18px; align-items: start; margin-top: 14px; }
/* la escena: caja azul marino con el campo, los dos nombres arriba, la tarjeta del tiro y los botones abajo */
.mtc .mtc-3d { position: relative; overflow: hidden; height: min(78svh, 640px); min-height: 440px; background: #040b14; color: #fff; container-type: inline-size;
  -webkit-user-select: none; user-select: none; -webkit-tap-highlight-color: transparent; }
.mtc .mtc-3d canvas { position: absolute; inset: 0; width: 100%; height: 100%; display: block; }
.mtc .mtc-3d canvas.gl { opacity: 0; transition: opacity .8s; } .mtc .mtc-3d.ok canvas.gl { opacity: 1; }
.mtc .mtc-3d canvas.ov { touch-action: pan-y; cursor: grab; } .mtc .mtc-3d canvas.ov:active { cursor: grabbing; }
.mtc .mtc-3d canvas.ov:focus-visible { outline: 3px solid #f0b23e; outline-offset: -3px; }
.mtc .mtc-3d::after { content: ""; position: absolute; inset: 0; pointer-events: none; background: linear-gradient(180deg, rgba(4,12,22,.72), rgba(4,12,22,0) 26%, rgba(4,12,22,0) 72%, rgba(4,12,22,.8)); }
.mtc .mtc-cab { position: absolute; z-index: 2; left: 16px; right: 16px; top: 14px; display: flex; justify-content: space-between; gap: 16px; pointer-events: none; transition: opacity .3s; }
.mtc .mtc-jg { max-width: 48%; min-width: 0; display: grid; gap: 2px; justify-items: start; transition: opacity .25s; } .mtc .mtc-jg.b { text-align: right; justify-items: end; margin-left: auto; }
.mtc .mtc-jg[hidden] { display: none; } .mtc .mtc-jg.apagado { opacity: .55; }
.mtc .mtc-jg a.mtc-nm { pointer-events: auto; max-width: 100%; overflow-wrap: anywhere; font: 400 clamp(22px, 4.2cqw, 46px)/1.15 var(--titular, "Anton", sans-serif); color: #f6bb4a; text-decoration: none; }
.mtc .mtc-jg.b a.mtc-nm { color: #6fd0ff; } .mtc .mtc-jg a.mtc-nm[href]:hover { background: rgba(255,255,255,.12); }
.mtc .mtc-jg .mtc-sub { margin: 0; text-align: inherit; font: 700 clamp(14px, 1.8cqw, 19px)/1.3 var(--display, sans-serif); color: #fff; font-variant-numeric: tabular-nums; }
.mtc .mtc-pie { position: absolute; z-index: 3; left: 12px; right: 12px; bottom: 12px; display: flex; flex-wrap: wrap; gap: 6px; justify-content: center; transition: opacity .3s; }
.mtc .mtc-pie[hidden] { display: none; }
.mtc .mtc-foco { display: flex; flex-wrap: wrap; gap: 6px; justify-content: center; min-width: 0; } .mtc .mtc-foco[hidden] { display: none; }
.mtc .mtc-pie button { font: 700 15px var(--display, sans-serif); color: #fff; background: rgba(10,24,38,.72); border: 0; border-radius: 0; min-height: 44px; min-width: 44px; padding: 0 14px; cursor: pointer;
  touch-action: manipulation; display: inline-flex; align-items: center; justify-content: center; gap: 7px; transition: transform .16s cubic-bezier(.23,1,.32,1), background-color .16s, color .16s; }
.mtc .mtc-pie button i { width: 10px; height: 10px; flex: none; }
.mtc .mtc-pie button[aria-pressed="true"] { background: #fff; color: #0a1826; }
.mtc .mtc-pie button.mtc-ver { background: #f0b23e; color: #0a1826; } .mtc .mtc-pie button[hidden] { display: none; }
.mtc .mtc-pie button:active { transform: scale(.97); } .mtc .mtc-3d button:focus-visible, .mtc .mtc-3d a:focus-visible { outline: 3px solid #f0b23e; outline-offset: 2px; }
.mtc .mtc-ficha { position: absolute; z-index: 3; left: 50%; bottom: 70px; width: min(560px, calc(100% - 24px)); display: grid; grid-template-columns: 44px minmax(0, 1fr) 44px; align-items: center; gap: 6px;
  padding: 10px 6px; background: rgba(8,24,40,.95); border-left: 4px solid var(--c, #f0b23e); transform: translate(-50%, 16px); opacity: 0; visibility: hidden; transition: transform .28s cubic-bezier(.23,1,.32,1), opacity .2s, visibility .2s; }
.mtc .mtc-ficha.on { transform: translate(-50%, 0); opacity: 1; visibility: visible; }
.mtc .mtc-ficha > div { text-align: center; min-width: 0; }
.mtc .mtc-ficha b { display: block; font: 400 20px/1.25 var(--titular, "Anton", sans-serif); color: #fff; }
.mtc .mtc-ficha .mtc-det { margin: 4px 0 0; text-align: center; font: 500 15px/1.4 var(--display, sans-serif); color: #e4ebf2; } .mtc .mtc-ficha .mtc-det strong { font-weight: 700; color: #fff; }
.mtc .mtc-ficha a.mtc-l { color: inherit; text-decoration: none; } .mtc .mtc-ficha a.mtc-l:hover { background: rgba(255,255,255,.14); }
.mtc .mtc-ficha a.mtc-go { white-space: nowrap; display: inline-flex; align-items: center; min-height: 44px; margin-bottom: -10px; padding: 0 8px; font: 700 12.5px var(--display, sans-serif); letter-spacing: .08em; text-transform: uppercase; color: #f0b23e; text-decoration: none; }
.mtc .mtc-ficha a.mtc-go i { font-style: normal; margin-left: 6px; }
.mtc .mtc-ficha button { width: 44px; height: 44px; padding: 0; border: 0; background: none; color: #fff; font: 400 24px/1 var(--titular, sans-serif); cursor: pointer; }
.mtc .mtc-3d.viendo .mtc-cab, .mtc .mtc-3d.viendo .mtc-pie { opacity: 0; pointer-events: none; }
.mtc .mtc-3d.viendo .mtc-ficha { bottom: 10px !important; }   /* mientras vuela el balón, la tarjeta baja y deja ver la portería */
.mtc .mtc-k { display: flex; flex-wrap: wrap; gap: 6px 14px; margin-top: 8px; font: 500 12.5px var(--display, sans-serif); color: var(--muted, #5b6b7a); }
.mtc .mtc-k i { display: inline-block; width: 11px; height: 11px; border-radius: 50%; margin-right: 5px; vertical-align: -1px; }
.mtc .mtc-side { display: grid; gap: 12px; min-width: 0; }
.mtc .mtc-st { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; }
.mtc .mtc-st span { background: #f1f4f7; padding: 8px 10px; display: grid; font: 600 10.5px var(--display, sans-serif); letter-spacing: .08em; text-transform: uppercase; color: #5b6b7a; }
.mtc .mtc-st b { font: 400 28px/1 var(--titular, var(--display, sans-serif)); color: #12263a; letter-spacing: 0; font-variant-numeric: tabular-nums; }
.mtc .mtc-cmp { display: grid; gap: 8px; }
.mtc .mtc-cmp .r { display: grid; grid-template-columns: 52px minmax(0, 1fr) 52px; gap: 8px; align-items: center; }
.mtc .mtc-cmp em { font: 400 19px var(--titular, var(--display, sans-serif)); font-style: normal; color: #26323e; font-variant-numeric: tabular-nums; }
.mtc .mtc-cmp em:last-child { text-align: right; }
.mtc .mtc-cmp em.w { color: #12263a; text-decoration: underline 3px #f0b23e; text-underline-offset: 4px; }
.mtc .mtc-cmp .bb { display: grid; grid-template-columns: 1fr 1fr; gap: 3px; position: relative; padding-top: 14px; }
.mtc .mtc-cmp .bb small { position: absolute; top: 0; left: 0; right: 0; text-align: center; font: 700 9.5px var(--display, sans-serif); letter-spacing: .12em; text-transform: uppercase; color: #5b6b7a; }
.mtc .mtc-cmp .bb span { height: 9px; background: #e3e9ef; display: flex; }
.mtc .mtc-cmp .bb span:first-of-type { justify-content: flex-end; }
.mtc .mtc-cmp .bb span i { display: block; height: 100%; transition: width .5s cubic-bezier(.2,.8,.2,1); }
.mtc .mtc-cmp .bb span:first-of-type i { background: var(--mA); } .mtc .mtc-cmp .bb span:last-of-type i { background: var(--mB); }
.mtc .mtc-kv { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.mtc .mtc-kv span { background: #f1f4f7; padding: 10px 12px; display: grid; gap: 2px; font: 600 11px var(--display, sans-serif); letter-spacing: .06em; text-transform: uppercase; color: #5b6b7a; }
.mtc .mtc-kv b { font: 400 20px/1.1 var(--titular, var(--display, sans-serif)); color: #12263a; letter-spacing: 0; }
.mtc .mtc-f { display: grid; gap: 8px; }
.mtc .mtc-ch { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.mtc .mtc-ch > small { min-width: 74px; font: 700 11px var(--display, sans-serif); letter-spacing: .14em; text-transform: uppercase; color: #5b6b7a; }
.mtc .mtc-ch button { font: 700 12px var(--display, sans-serif); letter-spacing: .04em; color: #12263a; background: #fff; border: 0; border-radius: 2px; flex: none; scroll-snap-align: start;
  box-shadow: 0 1px 3px rgba(18,38,58,.14), 0 1px 1px rgba(18,38,58,.06), inset 0 -2px 0 #f0b23e; padding: 0 12px; height: 34px; min-height: 34px; cursor: pointer; display: inline-flex; align-items: center; gap: 6px;
  transition: color .15s, box-shadow .15s, background-color .15s; }
.mtc .mtc-ch button[aria-pressed="false"] { background: transparent; color: #8a97a5; box-shadow: inset 0 0 0 1px #d5dde5; }
.mtc .mtc-ch button[aria-pressed="false"] i { opacity: .4; }
@media (hover: hover) { .mtc .mtc-ch button[aria-pressed="false"]:hover { color: #12263a; } }
.mtc .mtc-bs { display: contents; }
.mtc .mtc-side, .mtc .mtc-f, .mtc .mtc-c { grid-template-columns: minmax(0, 1fr); min-width: 0; } .mtc .mtc-ch { min-width: 0; max-width: 100%; }   /* el carril de botones con % ya no ensancha la ficha en el móvil */
/* porcentaje de cada filtro y cuántos goles (19/12/2026): dentro del mismo botón, debajo del texto */
.mtc .mtc-ch.pp { align-items: stretch; } .mtc .mtc-ch.pp > small { align-self: center; }
.mtc .mtc-ch.pp button { height: auto; min-height: 44px; padding: 5px 12px 6px; flex-direction: column; justify-content: center; align-items: flex-start; gap: 1px; line-height: 1.15; }
.mtc .mtc-ch.pp button .mtc-pp { display: flex; align-items: baseline; gap: 6px; white-space: nowrap; }
.mtc .mtc-ch.pp button .mtc-pp b { font: 400 17px/1 var(--titular, var(--display, sans-serif)); letter-spacing: 0; font-variant-numeric: tabular-nums; }
.mtc .mtc-ch.pp button .mtc-pp em { font: 500 11px var(--display, sans-serif); font-style: normal; letter-spacing: .02em; color: #6b7886; }
.mtc .mtc-ch button.vacio { opacity: .55; }
.mtc .mtc-ley { margin: 2px 0 0; font-size: 12.5px; }
.mtc .mtc-ch button i { width: 10px; height: 10px; display: inline-block; border-radius: 50%; }
.mtc .note { text-align: justify; }
@media (max-width: 900px) { .mtc .mtc-g { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 700px) { .mtc .mtc-3d { height: min(68svh, 540px); min-height: 420px; } .mtc .mtc-pie button { font-size: 13.5px; padding: 0 10px; } .mtc .mtc-ficha b { font-size: 18px; } .mtc .mtc-ficha .mtc-det { font-size: 14px; } }
@media (max-width: 560px) {
  .mtc .mtc-ch { display: block; }
  .mtc .mtc-ch > small { display: block; margin-bottom: 6px; }
  .mtc .mtc-bs { display: flex; flex-wrap: nowrap; gap: 6px; padding: 2px 2px 5px; margin: -2px -2px -5px; overflow-x: auto; scroll-snap-type: x proximity; scrollbar-width: none; -webkit-overflow-scrolling: touch; }
  .mtc .mtc-bs::-webkit-scrollbar { display: none; }
  .mtc .mtc-ch button { height: 40px; min-height: 44px; } .mtc .mtc-ch.pp button { height: auto; }
} @media (max-width: 560px) { .mtc .mtc-who { grid-template-columns: minmax(0, 1fr); } .mtc .mtc-sel select { flex: 1 1 100%; min-height: 44px; } .mtc .mtc-st { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (prefers-reduced-motion: reduce) { .mtc .mtc-ch button, .mtc .mtc-cmp .bb span i, .mtc .mtc-3d * { transition: none !important; } }
"""

# lo único que corre al abrir el panel: el cargador de las piezas que se tocan (trae tacto/tiros.js al acercarse)
JS = tacto.CARGADOR
