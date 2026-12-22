"""Mapa de tiros que se filtra y se compara (opción C de los bocetos, aprobada el 17/12/2026: «creo que la C»). Va en
Estadísticas, en la ficha de equipo y, desde el 17/12/2026 («en cada jugador también»), en la ficha de jugador.

Dos modos en el mismo campo:
- «Uno encima del otro»: dos jugadores (o dos equipos) a la vez, cada uno con su color, con sus cifras enfrentadas. Con
  «Sin comparar», un solo equipo o jugador con los colores de siempre (gol, a puerta, fuera, bloqueado).
- «Zonas frente a la media»: el campo en casillas con la parte de sus tiros que sale de cada una, frente a la media de la
  liga (azul, más que la media; gris, menos).
Filtros de resultado, con qué, jugada y minuto. Solo Primera: en Segunda la narración no trae dónde fue cada tiro.

Los tiros van en tiros/<temporada>.json (se publica junto al panel, como jugadores/ y onces/) y se descargan cuando el
mapa entra en pantalla. Hasta entonces, en la ficha de equipo se ve el mapa dibujado de siempre.
"""
from __future__ import annotations

import html
import json

from . import config, crests
from . import nombres as N

RES = ["gol", "puerta", "fuera", "palo", "bloqueado"]
CU = ["derecha", "izquierda", "cabeza", "otra"]
SI = ["juego", "contraataque", "corner", "balon_parado", "penalti"]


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
    rows = []
    for r in sh.itertuples():
        mi = float(r.minuto)
        minuto = int(mi) + 1 if r.parte == 2 else int(min(mi + 1, 45))   # el añadido va en el 45 y en el 90
        # la y va del revés (22/12/2026): en la base, y alta es la izquierda de quien ataca y el campo se dibuja atacando hacia arriba
        rows.append([ei[r.team], ji.get(r.jugador, -1), round(float(r.x), 1), round(100 - float(r.y), 1),
                     RES.index(r.resultado) if r.resultado in RES else 2, CU.index(r.cuerpo) if r.cuerpo in CU else 3,
                     SI.index(r.situacion) if r.situacion in SI else 0, minuto, ei.get(r.rival, -1),
                     int(md.get(r.match_id, 0) or 0), ji.get(r.asistente, -1) if r.resultado == "gol" else -1, pi[r.match_id]])
    npart = [int(((pl.home == t) | (pl.away == t)).sum()) for t in eqs]
    return {"eq": [N.oficial(t) for t in eqs], "el": [N.el(t) for t in eqs], "k": eqs, "s": [crests.tslug(t) for t in eqs], "n": npart, "j": jug, "l": [_href(x) for x in mids], "r": rows}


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
    `dentro`: lo que se ve hasta que llegan los tiros (en la ficha de equipo, el mapa dibujado de siempre)."""
    espera = dentro or "<p class='note mtc-esp'>Cargando los tiros de la temporada…</p>"
    return f"<div class='mtc' data-t='{html.escape(team, quote=True)}'>{espera}</div>"


def estadisticas_html(season: str = "", cuerpo: bool = False) -> str:
    """El bloque de Estadísticas (Primera): los dos máximos goleadores uno encima del otro, de inicio. Va plegado (B22,
    20/12/2026: es secundario) con una línea a la vista: cuántos tiros y goles lleva la liga y quién más remata."""
    if config.LIGA != "1":
        return ""
    from .tema import pleg
    resumen = ""
    try:
        from . import fichas_extra as FX
        from . import report as _rp
        sh = FX._tiros(season)
        if len(sh):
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
              "frente a la media de la liga. Los filtros valen para los dos.</p>" + bloque_html())
    _mapa = pleg('Ver el mapa de tiros', cuerpo_, resumen)
    return _mapa if cuerpo else f"<section class='panel st-sec' id='est-mapa'><h2>Mapa de tiros</h2>{_mapa}</section>"


CSS = """
/* mapa de tiros C (17/12/2026) */
.mtc { --mA: #f0b23e; --mB: #4fc3f7; }   /* 18/12/2026: ámbar y celeste, que se separan bien sobre el césped (2C) */
.mtc .mtc-top { display: flex; flex-wrap: wrap; gap: 10px 14px; align-items: center; margin-bottom: 12px; }
.mtc .mtc-seg { display: inline-flex; box-shadow: 0 0 0 1px #cfd8e1 inset; }
.mtc .mtc-seg button { font: 600 12.5px var(--display, sans-serif); letter-spacing: .05em; text-transform: uppercase; color: #12263a; background: #fff;
  border: 0; padding: 9px 12px; min-height: 38px; cursor: pointer; }
.mtc .mtc-seg button[aria-pressed="true"] { background: #12263a; color: #fff; box-shadow: inset 0 -3px 0 #f0b23e; }
.mtc .mtc-who { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 12px; margin-bottom: 12px; }
.mtc .mtc-who > div { min-width: 0; }
.mtc .mtc-who h4 { display: flex; align-items: center; gap: 8px; margin: 0 0 6px; font: 400 18px/1.1 var(--titular, var(--display, sans-serif)); text-transform: uppercase; color: #12263a; }
.mtc .mtc-who h4 i { width: 12px; height: 12px; flex: none; }
.mtc .mtc-who h4.mtc-vac { color: #5b6b7a; font-size: 15px; }
.mtc .mtc-sel { display: flex; flex-wrap: wrap; gap: 6px; }
.mtc select { flex: 1 1 150px; min-width: 0; font: 500 14px var(--display, sans-serif); color: #12263a; background: #fff; border: 1px solid #cfd8e1;
  padding: 8px 10px; min-height: 40px; }
.mtc select:focus-visible, .mtc button:focus-visible { outline: 2px solid #f0b23e; outline-offset: 2px; }
.mtc .mtc-g { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr); gap: 18px; align-items: start; }
.mtc svg.mtc-p { display: block; width: 100%; height: auto; background: #2f7d45; }   /* césped con franjas (18/12/2026, opción A) */
.mtc svg.mtc-p .mtc-fr { fill: #2a7340; }   /* clase propia: .fr ya existe en el panel con width y height */
.mtc svg.mtc-p .lin { fill: none; stroke: rgba(255,255,255,.75); stroke-width: .35; }
.mtc svg.mtc-p .mtc-d circle { transform-box: fill-box; transform-origin: center; cursor: pointer;
  transition: transform .16s cubic-bezier(.2,.8,.2,1.4), opacity .2s; }
.mtc svg.mtc-p .c0 { fill: #f0b23e; stroke: #6b4300; stroke-width: .25; } .mtc svg.mtc-p .c1 { fill: #fff; stroke: rgba(0,0,0,.35); stroke-width: .2; }
.mtc svg.mtc-p .c2 { fill: rgba(255,255,255,.38); } .mtc svg.mtc-p .c4 { fill: #0f2a1a; fill-opacity: .6; }
.mtc svg.mtc-p .sA { fill: none; stroke: var(--mA); stroke-width: .42; } .mtc svg.mtc-p .sB { fill: none; stroke: var(--mB); stroke-width: .42; }
.mtc svg.mtc-p .sA.gl { fill: var(--mA); stroke: #6b4300; stroke-width: .22; } .mtc svg.mtc-p .sB.gl { fill: var(--mB); stroke: #0b4a66; stroke-width: .22; }
.mtc svg.mtc-p .apaga { opacity: .1; }
.mtc svg.mtc-p .mtc-d circle.on { transform: scale(1.9); }   /* la bola crece al pasar el ratón o tocarla, como en el mapa de antes */
.mtc svg.mtc-p rect.z { stroke: rgba(255,255,255,.5); stroke-width: .3; }
.mtc svg.mtc-p text { font: 600 2.6px var(--display, sans-serif); fill: #fff; text-anchor: middle; pointer-events: none; }
.mtc svg.mtc-p text.w { fill: #12263a; }
.mtc .mtc-foco { margin: 0 0 8px; flex-wrap: wrap; }
.mtc .mtc-foco button { white-space: nowrap; }
.mtc .mtc-foco button i { width: 10px; height: 10px; display: inline-block; margin-right: 6px; vertical-align: -1px; }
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
@media (max-width: 560px) {
  .mtc .mtc-ch { display: block; }
  .mtc .mtc-ch > small { display: block; margin-bottom: 6px; }
  .mtc .mtc-bs { display: flex; flex-wrap: nowrap; gap: 6px; padding: 2px 2px 5px; margin: -2px -2px -5px; overflow-x: auto; scroll-snap-type: x proximity; scrollbar-width: none; -webkit-overflow-scrolling: touch; }
  .mtc .mtc-bs::-webkit-scrollbar { display: none; }
  .mtc .mtc-ch button { height: 40px; min-height: 44px; } .mtc .mtc-ch.pp button { height: auto; }
} @media (max-width: 560px) { .mtc .mtc-foco button { padding: 8px 9px; font-size: 11.5px; } .mtc .mtc-who { grid-template-columns: minmax(0, 1fr); } .mtc .mtc-sel select { flex: 1 1 100%; min-height: 44px; } .mtc .mtc-st { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (prefers-reduced-motion: no-preference) {
  .mtc svg.mtc-p circle.in { animation: mtc-in .45s cubic-bezier(.2,.8,.2,1.3) backwards; animation-delay: calc(var(--i, 0) * 3ms); transform-box: fill-box; transform-origin: center; }
  @keyframes mtc-in { from { opacity: 0; transform: scale(.2); } }
}
@media (prefers-reduced-motion: reduce) { .mtc .mtc-ch button, .mtc .mtc-cmp .bb span i, .mtc svg.mtc-p .mtc-d circle { transition: none; } }
"""

JS = r"""<script>
(() => {   // mapa de tiros C (aprobado el 17/12/2026): filtros, uno encima del otro y zonas frente a la media
  if (!window.LAB_TEMPORADA) return;
  let datos = null;
  const carga = () => datos = datos || fetch('tiros/' + window.LAB_TEMPORADA + '.json').then(r => { if (!r.ok) throw new Error(r.status); return r.json(); });
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const mil = n => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  const pc = (a, b) => b ? Math.round(100 * a / b) : 0;
  const coma = (v, d) => v.toFixed(d).replace('.', ',');
  const TR = ["0-15'", "16-30'", "31-45'", "46-60'", "61-75'", "76'-final"];
  const tramo = m => Math.min(5, Math.max(0, Math.ceil(m / 15) - 1));
  const RG = {g: [0], p: [1], f: [2, 3], b: [4]}, CG = {d: [0], i: [1], c: [2]}, SG = {j: [0], k: [1], c: [2], b: [3], p: [4]};
  const CU_N = ['con la derecha', 'con la izquierda', 'de cabeza', ''], SI_N = ['en jugada', 'al contraataque', 'tras un córner', 'a balón parado', 'de penalti'];
  const enArea = r => r[2] >= 84.3 && r[3] >= 20.4 && r[3] <= 79.6;
  const campo = () => { const a = (100 - 84.3) * 1.2, p = (100 - 94.8) * 1.2, s = (100 - 88.6) * 1.2;
    return `<rect class="lin" x=".5" y=".5" width="99" height="59"/><rect class="lin" x="20.4" y=".5" width="59.2" height="${a}"/><rect class="lin" x="36.8" y=".5" width="26.4" height="${p}"/><circle class="lin" cx="50" cy="${s}" r=".5"/><path class="lin" d="M41 ${a} A9 9 0 0 0 59 ${a}"/><path class="lin" d="M38 60 A12 12 0 0 1 62 60"/><rect x="44.6" y="-1.2" width="10.8" height="1.6" fill="#fff"/>`; };
  const franjas = () => { let fr = ''; for (let y = 0; y < 60; y += 12) fr += `<rect class="mtc-fr" x="0" y="${y}" width="100" height="6"/>`; return fr; };   // debajo de las zonas
  const filtro = () => ({res: new Set(['g', 'p', 'f', 'b']), cu: new Set(['d', 'i', 'c']), si: new Set(['j', 'k', 'c', 'b', 'p']), tr: new Set([0, 1, 2, 3, 4, 5])});
  const clave = (G, v) => Object.keys(G).find(k => G[k].includes(v));
  const pasa = (r, F, sin) => { if (sin !== 'res' && !F.res.has(clave(RG, r[4]))) return false; const c = clave(CG, r[5]);
    if (sin !== 'cu' && (c ? !F.cu.has(c) : F.cu.size < 3)) return false; return (sin === 'si' || F.si.has(clave(SG, r[6]))) && (sin === 'tr' || F.tr.has(tramo(r[7]))); };
  const CLV = {cu: r => clave(CG, r[5]), si: r => clave(SG, r[6]), tr: r => tramo(r[7])};
  const quieto = matchMedia('(prefers-reduced-motion: reduce)');
  const cuenta = (b, a, z) => { if (quieto.matches || a === z) { b.textContent = z + ' %'; return; } const t0 = performance.now();   // las cifras cuentan, como en el resto del panel
    const paso = now => { const k = Math.min(1, (now - t0) / 500), v = Math.round(a + (z - a) * (1 - Math.pow(1 - k, 3))); b.textContent = v + ' %'; if (k < 1) requestAnimationFrame(paso); };
    requestAnimationFrame(paso); };
  const chips = () => { const g = (k, lab, op) => { const pp = k !== 'res'; return `<div class="mtc-ch${pp ? ' pp' : ''}" data-k="${k}"><small>${lab}</small><span class="mtc-bs">${op.map(([v, t, sw]) => `<button type="button" data-v="${v}" aria-pressed="true">${sw ? `<i style="${sw}"></i>` : ''}${pp ? `<span class="mtc-tx">${t}</span><span class="mtc-pp"><b>0 %</b><em></em></span>` : t}</button>`).join('')}</span></div>`; };
    return `<div class="mtc-f">${g('res', 'Resultado', [['g', 'Gol', 'background:#f0b23e'], ['p', 'A puerta', 'background:#fff;box-shadow:0 0 0 1px #12263a'], ['f', 'Fuera o al palo', 'background:#9fbfa8'], ['b', 'Bloqueado', 'background:#23402e']])}
      ${g('cu', 'Con qué', [['d', 'Derecha'], ['i', 'Izquierda'], ['c', 'Cabeza']])}${g('si', 'Jugada', [['j', 'En jugada'], ['k', 'Contra'], ['c', 'Córner'], ['b', 'Balón parado'], ['p', 'Penalti']])}
      ${g('tr', 'Minuto', TR.map((t, i) => [i, t]))}<p class="note mtc-ley">Debajo de cada filtro, qué parte de sus tiros fue así y cuántos acabaron en gol.</p></div>`; };

  function monta(caja, D) {
    const T = D.r, J = D.j, EQ = D.eq, NP = D.n;
    const yo = D.k.indexOf(caja.dataset.t);   // el equipo de la ficha; -1 en Estadísticas
    const quien = s => T.filter(r => s.todo ? r[1] === s.j : r[0] === s.t && (s.j < 0 || r[1] === s.j));   // «todo»: el jugador de la ficha con los tiros de todos sus equipos de la temporada
    const golesDe = t => { const c = {}; T.forEach(r => { if ((t < 0 || r[0] === t) && r[1] >= 0) { const k = r[0] + ':' + r[1]; c[k] = c[k] || [r[0], r[1], 0, 0]; c[k][2] += r[4] === 0; c[k][3]++; } });
      return Object.values(c).sort((a, b) => b[2] - a[2] || b[3] - a[3]); };
    let A, B;
    const jj = caja.dataset.j ? J.indexOf(caja.dataset.j) : -1;   // el jugador de la ficha de jugador (17/12/2026)
    if (yo >= 0) { A = {t: yo, j: jj, todo: jj >= 0}; B = {t: -2, j: -1}; }   // en la ficha: el equipo (o el jugador), sin comparar hasta que se elige otro
    else { const g = golesDe(-1), o = g.find(x => x[0] !== g[0][0]) || g[1]; A = {t: g[0][0], j: g[0][1]}; B = {t: o[0], j: o[1]}; }
    const S = {m: 'p', a: A, b: B, F: filtro(), foco: ''};
    const optsEq = (sel, sin) => (sin ? `<option value="-2"${sel === -2 ? ' selected' : ''}>Sin comparar</option>` : '') + EQ.map((t, i) => `<option value="${i}"${i === sel ? ' selected' : ''}>${esc(t)}</option>`).join('');
    const optsJug = (t, sel) => { if (t < 0) return '<option value="-1">Todo el equipo</option>';
      const c = {}; T.forEach(r => { if (r[0] === t && r[1] >= 0) c[r[1]] = (c[r[1]] || 0) + 1; });
      return '<option value="-1">Todo el equipo</option>' + Object.entries(c).sort((a, b) => b[1] - a[1]).map(([j, n]) => `<option value="${j}"${+j === sel ? ' selected' : ''}>${esc(J[j])} · ${n} ${n === 1 ? 'tiro' : 'tiros'}</option>`).join(''); };
    const col = (k, sin) => `<div data-w="${k}"><h4><i style="background:var(--m${k === 'a' ? 'A' : 'B'})"></i><span></span></h4><div class="mtc-sel"><select aria-label="Equipo">${optsEq(S[k].t, sin)}</select><select aria-label="Jugador">${optsJug(S[k].t, S[k].j)}</select></div></div>`;
    caja.innerHTML = `<div class="mtc-top"><span class="mtc-seg" role="group" aria-label="Qué ver"><button type="button" data-m="p" aria-pressed="true">Uno encima del otro</button><button type="button" data-m="z" aria-pressed="false">Zonas frente a la media</button></span></div>
      <div class="mtc-who">${col('a', false)}${col('b', true)}</div>
      <div class="mtc-g"><div><div class="mtc-seg mtc-foco" role="group" aria-label="Resaltar" hidden></div><svg class="mtc-p" viewBox="0 -2 100 62" role="img" aria-label="Mapa de tiros"><g>${franjas()}</g><g class="mtc-z"></g><g>${campo()}</g><g class="mtc-d"></g></svg><div class="mtc-k"></div><p class="note mtc-n"></p></div>
      <div class="mtc-side"><div class="mtc-c"></div>${chips()}</div></div>`;
    const $ = s => caja.querySelector(s);
    const nombre = s => s.t < 0 ? '' : s.j >= 0 ? J[s.j] : EQ[s.t];
    const puntos = (rows, cls) => {
      const d = rows.filter(r => r[2] >= 50 && r[2] < 99.5 && r[3] > 1 && r[3] < 99).sort((a, b) => (a[4] === 0) - (b[4] === 0));
      const rad = (d.length > 300 ? .8 : d.length > 120 ? 1 : 1.2) * (cls ? .9 : 1);
      return d.map((r, i) => { const g = r[4] === 0, k = cls ? cls + (g ? ' gl' : '') : 'c' + (r[4] === 3 ? 2 : r[4]);
        const R = (g ? (cls ? 1.3 : 1.6) : r[4] === 1 ? 1.15 : cls ? 1.1 : 1) * rad;
        return `<circle class="${k} in" style="--i:${Math.min(i, 250)}" cx="${r[3]}" cy="${((100 - r[2]) * 1.2).toFixed(1)}" r="${R.toFixed(2)}" data-g="${T.indexOf(r)}"/>`; }).join(''); };
    const ZX = [[94.8, 100], [88.6, 94.8], [84.3, 88.6], [75, 84.3], [50, 75]], ZY = [[0, 20.4], [20.4, 36.8], [36.8, 63.2], [63.2, 79.6], [79.6, 100]];
    const zc = rows => { const c = {}; rows.forEach(r => { const i = ZX.findIndex(([a, b]) => r[2] >= a && r[2] <= b), j = ZY.findIndex(([a, b]) => r[3] >= a && r[3] <= b); if (i >= 0 && j >= 0) c[i + ',' + j] = (c[i + ',' + j] || 0) + 1; }); return c; };
    const barras = filas => '<div class="mtc-cmp">' + filas.map(([l, a, b, d]) => { const m = Math.max(a, b) || 1, f = v => d ? coma(v, d) : mil(Math.round(v));
      return `<div class="r"><em class="${a > b ? 'w' : ''}">${f(a)}</em><div class="bb"><small>${l}</small><span><i style="width:${100 * a / m}%"></i></span><span><i style="width:${100 * b / m}%"></i></span></div><em class="${b > a ? 'w' : ''}">${f(b)}</em></div>`; }).join('') + '</div>';
    function dibuja() {
      caja.querySelectorAll('.mtc-seg button').forEach(b => b.setAttribute('aria-pressed', b.dataset.m === S.m ? 'true' : 'false'));
      const wb = caja.querySelector('[data-w="b"]'); wb.hidden = S.m === 'z';
      const dos = S.m === 'p' && S.b.t >= 0;
      ['a', 'b'].forEach(k => { const s = caja.querySelector(`[data-w="${k}"]`), h = s.querySelector('h4');
        h.querySelector('span').textContent = nombre(S[k]) || 'Comparar con…'; h.querySelector('i').hidden = !dos; h.classList.toggle('mtc-vac', S[k].t < 0);
        s.querySelectorAll('select')[1].disabled = S[k].t < 0; });
      const ra = quien(S.a).filter(r => pasa(r, S.F)), rb = dos ? quien(S.b).filter(r => pasa(r, S.F)) : [];
      if (S.m === 'p') {
        $('.mtc-z').innerHTML = '';
        if (!dos) S.foco = '';
        $('.mtc-d').innerHTML = dos ? puntos(rb, 'sB') + puntos(ra, 'sA') : puntos(ra);
        if (S.foco) $('.mtc-d').querySelectorAll(S.foco === 'a' ? '.sB' : '.sA').forEach(c => c.classList.add('apaga'));
        const fo = $('.mtc-foco'); fo.hidden = !dos;
        if (dos) fo.innerHTML = [['', 'Los dos'], ['a', nombre(S.a)], ['b', nombre(S.b)]].map(([v, t]) => `<button type="button" data-f="${v}" aria-pressed="${S.foco === v}">${v ? `<i style="background:var(--m${v.toUpperCase()})"></i>` : ''}${esc(t)}</button>`).join('');
        const sw = (v, g) => g ? `background:var(--m${v})` : `box-shadow:inset 0 0 0 2px var(--m${v})`;
        $('.mtc-k').innerHTML = dos ? `<span><i style="${sw('A', 1)}"></i>Gol de ${esc(nombre(S.a))}</span><span><i style="${sw('A', 0)}"></i>Tiro de ${esc(nombre(S.a))}</span><span><i style="${sw('B', 1)}"></i>Gol de ${esc(nombre(S.b))}</span><span><i style="${sw('B', 0)}"></i>Tiro de ${esc(nombre(S.b))}</span>`
          : '<span><i style="background:#f0b23e"></i>Gol</span><span><i style="background:#fff;box-shadow:0 0 0 1px #12263a"></i>A puerta</span><span><i style="background:#9fbfa8"></i>Fuera o al palo</span><span><i style="background:#23402e"></i>Bloqueado</span>';
        $('.mtc-n').textContent = 'Cada punto, un tiro de Liga de esta temporada; los tiros desde el propio campo no se dibujan. Pasa el ratón o toca un tiro para ver cómo fue.';
        const c = rows => { const n = rows.length; return {n, g: rows.filter(r => r[4] === 0).length, ap: rows.filter(r => r[4] <= 1).length,
          pe: rows.filter(r => r[2] >= 94.8 && r[3] >= 36.8 && r[3] <= 63.2).length, ar: rows.filter(enArea).length}; };
        const x = c(ra);
        if (dos) { const y = c(rb);
          $('.mtc-c').innerHTML = barras([['Tiros', x.n, y.n], ['Goles', x.g, y.g], ['Entre los palos', x.ap, y.ap], ['% que acaban en gol', pc(x.g, x.n), pc(y.g, y.n)],
            ['% en el área pequeña', pc(x.pe, x.n), pc(y.pe, y.n)], ['% en el área', pc(x.ar, x.n), pc(y.ar, y.n)], ['% desde fuera', pc(x.n - x.ar, x.n), pc(y.n - y.ar, y.n)]]);
        } else {
          const pp = S.a.j < 0 && NP[S.a.t] ? `<span><b>${coma(x.n / NP[S.a.t], 1)}</b>por partido</span>` : `<span><b>${pc(x.ar, x.n)} %</b>en el área</span>`;
          $('.mtc-c').innerHTML = `<div class="mtc-st"><span><b>${mil(x.n)}</b>${x.n === 1 ? 'tiro' : 'tiros'}</span><span><b>${x.g}</b>${x.g === 1 ? 'gol' : 'goles'}</span><span><b>${pc(x.g, x.n)} %</b>acaban en gol</span>${pp}</div>`;
        }
      } else {
        const L = T.filter(r => pasa(r, S.F)), ca = zc(ra), cl = zc(L), na = ra.length || 1, nl = L.length || 1, mas = [];
        let h = '';
        ZX.forEach(([x0, x1], i) => ZY.forEach(([y0, y1], j) => {
          const k = i + ',' + j, sa = (ca[k] || 0) / na, sl = (cl[k] || 0) / nl, d = sa - sl;
          const fill = d >= 0 ? `rgba(240,178,62,${Math.min(.9, .12 + d * 7).toFixed(2)})` : `rgba(10,32,20,${Math.min(.6, .1 - d * 5).toFixed(2)})`;
          const X = y0, Y = (100 - x1) * 1.2, W = y1 - y0, H = (x1 - x0) * 1.2;
          h += `<rect class="z" x="${X}" y="${Y}" width="${W}" height="${H}" fill="${fill}"><title>${Math.round(sa * 100)} % de sus tiros salen de aquí; la media de la liga, ${Math.round(sl * 100)} %</title></rect>`;
          if (sa >= .03 || sl >= .05) h += `<text x="${X + W / 2}" y="${Y + H / 2 + 1}" class="${d > .06 ? 'w' : ''}">${Math.round(sa * 100)} %</text>`;
          mas.push([d, i, j]);
        }));
        $('.mtc-z').innerHTML = h; $('.mtc-d').innerHTML = ''; $('.mtc-foco').hidden = true;
        $('.mtc-k').innerHTML = '<span><i style="background:rgba(240,178,62,.8);border-radius:0"></i>Más que la media</span><span><i style="background:rgba(10,32,20,.5);border-radius:0"></i>Menos que la media</span>';
        $('.mtc-n').textContent = 'Cada casilla, la parte de sus tiros que sale de ahí. Pasa el ratón por encima para ver también la de la liga.';
        const zn = ['el área pequeña', 'el punto de penalti', 'el borde del área', 'la frontal', 'lejos'], ln = ['por la izquierda', 'por la izquierda', 'por el centro', 'por la derecha', 'por la derecha'];
        mas.sort((a, b) => b[0] - a[0]); const sit = z => zn[z[1]] + (z[1] < 3 ? ' ' + ln[z[2]] : '');
        $('.mtc-c').innerHTML = ra.length ? `<div class="mtc-kv"><span>Tira más que la media desde<b>${sit(mas[0])}</b></span><span>Y menos desde<b>${sit(mas[mas.length - 1])}</b></span><span>Sus tiros<b>${mil(ra.length)}</b></span><span>Tiros de la liga<b>${mil(L.length)}</b></span></div>` : '<p class="note">Con estos filtros no hay tiros.</p>';
      }
      pintaPp(dos);
    }
    // % de cada botón: de los tiros que pasan los filtros de los otros grupos; con «Los dos» se suman, con A o B solo los de ese
    function pintaPp(dos) {
      const base = S.m === 'p' && dos ? (S.foco === 'a' ? quien(S.a) : S.foco === 'b' ? quien(S.b) : quien(S.a).concat(quien(S.b))) : quien(S.a);
      Object.keys(CLV).forEach(k => {
        const rows = base.filter(r => pasa(r, S.F, k)).filter(r => CLV[k](r) !== undefined), tot = rows.length;
        caja.querySelectorAll(`.mtc-ch[data-k="${k}"] button`).forEach(b => {
          const v = k === 'tr' ? +b.dataset.v : b.dataset.v, mine = rows.filter(r => CLV[k](r) === v), n = mine.length, g = mine.filter(r => r[4] === 0).length;
          const bb = b.querySelector('.mtc-pp b'), z = pc(n, tot), a = +(bb.dataset.v || 0); bb.dataset.v = z;
          cuenta(bb, a, z);
          b.querySelector('.mtc-pp em').textContent = g === 0 ? 'sin gol' : g === 1 ? '1 gol' : g + ' goles';
          b.classList.toggle('vacio', n === 0); });
      });
    }
    caja.addEventListener('change', ev => { const s = ev.target.closest('select'); if (!s) return;
      const w = s.closest('[data-w]').dataset.w, sels = s.parentNode.querySelectorAll('select');
      S[w].todo = false;
      if (s === sels[0]) { S[w].t = +s.value; S[w].j = -1; sels[1].innerHTML = optsJug(S[w].t, -1); } else S[w].j = +s.value;
      dibuja(); });
    caja.addEventListener('click', ev => {
      const fb = ev.target.closest('.mtc-foco button');
      if (fb) { S.foco = fb.dataset.f; dibuja(); return; }
      const m = ev.target.closest('.mtc-seg button');
      if (m) { S.m = m.dataset.m; dibuja(); return; }
      const b = ev.target.closest('.mtc-ch button'); if (!b) return;
      const g = b.closest('.mtc-ch'), k = g.dataset.k, val = x => k === 'tr' ? +x.dataset.v : x.dataset.v, set = S.F[k], todos = [...g.querySelectorAll('button')], v = val(b);
      if (set.size === todos.length) { set.clear(); set.add(v); }   // con todo encendido, el primer toque deja solo ese; los siguientes suman
      else if (set.has(v)) { if (set.size > 1) set.delete(v); else todos.forEach(x => set.add(val(x))); }
      else set.add(v);
      todos.forEach(x => x.setAttribute('aria-pressed', set.has(val(x)) ? 'true' : 'false'));
      dibuja(); });
    // la tarjeta de cada gol (la misma de la ficha de equipo y de jugador)
    let tip = null, on = null;
    let tmr = 0, fija = false;   // fija: al pulsar la bola la tarjeta se queda hasta pulsar fuera o Esc (19/12/2026)
    const quita = () => { clearTimeout(tmr); fija = false; if (on) on.classList.remove('on'); on = null; if (tip) tip.hidden = true; };
    const quitaLento = () => { if (fija) return; clearTimeout(tmr); tmr = setTimeout(quita, 300); };
    document.addEventListener('pointerdown', ev => { if (fija && !ev.target.closest('.fe-tip') && !ev.target.closest('svg.mtc-p')) quita(); });
    document.addEventListener('keydown', ev => { if (ev.key === 'Escape' && fija) quita(); });   // da tiempo a llegar a la tarjeta y pulsar el rival
    const pon = c => { clearTimeout(tmr); if (c === on) return; quita(); const r = T[+c.dataset.g]; if (!r) return;
      if (!tip) { tip = document.createElement('div'); tip.className = 'fe-tip'; tip.setAttribute('role', 'status'); document.body.appendChild(tip); tip.addEventListener('pointerenter', () => clearTimeout(tmr)); tip.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse') quitaLento(); }); }
      let como = r[6] === 4 ? 'de penalti' : [CU_N[r[5]], SI_N[r[6]]].filter(Boolean).join(', '); como = como ? como[0].toUpperCase() + como.slice(1) : '';
      const RN = ['Gol', 'Tiro a puerta', 'Tiro fuera', 'Tiro al palo', 'Tiro bloqueado'];
      tip.innerHTML = `<small>${RN[r[4]] || 'Tiro'} · minuto ${r[7]}${r[9] ? ' · jornada ' + r[9] : ''}</small><b>${esc(J[r[1]] || EQ[r[0]])}</b>` + (r[8] >= 0 ? `<span>Contra ${D.s && (window.LabSec && window.LabSec.hay ? window.LabSec.hay(D.s[r[8]]) : document.getElementById(D.s[r[8]])) ? `<a class="jp-tl" href="#${esc(D.s[r[8]])}">${esc(D.el[r[8]])}</a>` : esc(D.el[r[8]])}</span>` : '')
        + (como ? `<span>${esc(como)}</span>` : '') + (r[10] >= 0 ? `<span>Pase de ${esc(J[r[10]])}</span>` : '')
        + (D.l && D.l[r[11]] ? `<a class="fe-go" href="${esc(D.l[r[11]])}">Ver el partido <i>→</i></a>` : '');
      tip.hidden = false; c.classList.remove('in'); c.classList.add('on'); on = c; c.parentNode.appendChild(c);   // encima de las demás al crecer
      const b = c.getBoundingClientRect(), w = tip.offsetWidth, hh = tip.offsetHeight;
      tip.style.left = Math.max(8, Math.min(innerWidth - w - 8, b.left + b.width / 2 - w / 2)) + 'px';
      tip.style.top = (b.top - hh - 10 >= 8 ? b.top - hh - 10 : b.bottom + 10) + 'px'; };
    const busca = ev => { if (fija && ev.type === 'pointermove') return; const svg = $('svg.mtc-p'), r = svg.getBoundingClientRect(); if (!r.width) return;
      const ux = (ev.clientX - r.left) / r.width * 100, uy = (ev.clientY - r.top) / r.height * 62 - 2;
      let mejor = null, d0 = ev.pointerType === 'mouse' ? 3 : 5.5;
      svg.querySelectorAll('circle[data-g]:not(.apaga)').forEach(c => { const d = Math.hypot(c.cx.baseVal.value - ux, c.cy.baseVal.value - uy); if (d < d0) { d0 = d; mejor = c; } });
      if (mejor) { pon(mejor); if (ev.type === 'pointerdown') fija = true; } else if (ev.type === 'pointerdown') quita(); else quitaLento(); };
    const svg = $('svg.mtc-p');
    svg.addEventListener('pointermove', ev => { if (ev.pointerType === 'mouse') busca(ev); });
    svg.addEventListener('pointerdown', busca);
    svg.addEventListener('pointerleave', ev => { if (ev.pointerType === 'mouse') quitaLento(); });
    addEventListener('scroll', () => { if (on) quita(); }, {passive: true}); addEventListener('hashchange', quita);
    dibuja();
  }
  const arranca = caja => { if (caja.dataset.ok) return; caja.dataset.ok = '1';
    carga().then(D => monta(caja, D)).catch(() => { delete caja.dataset.ok; const n = caja.querySelector('.mtc-esp'); if (n) n.textContent = 'No se han podido cargar los tiros. Vuelve a intentarlo en un rato.'; }); };
  const io = 'IntersectionObserver' in window ? new IntersectionObserver(es => es.forEach(x => { if (x.isIntersecting) { io.unobserve(x.target); arranca(x.target); } }), {rootMargin: '400px 0px'}) : null;
  const mira = r => r.querySelectorAll('.mtc').forEach(c => io ? io.observe(c) : arranca(c));
  mira(document);
  window.MtcMira = mira;   // la ficha de jugador se monta al abrirla y llama aquí (17/12/2026)
  (window.__secIni = window.__secIni || []).push(sec => { if (sec) mira(sec); });   // fichas que se montan al abrirlas
})();
</script>"""
