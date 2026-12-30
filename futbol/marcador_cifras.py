# -*- coding: utf-8 -*-
"""Las cifras dentro del marcador (25/12/2026, boceto A «Dentro del marcador», aprobado).

En la cabecera de la ficha del partido jugado, entre el marcador y la franja de abajo, va una fila de casillas (goles, tiros, a
puerta, posesión, xG, córners, faltas, tarjetas; en Liga F, paradas). Al tocar una (o al deslizar el marcador, o con las flechas)
la cifra ocupa el sitio del marcador y las listas de goleadores pasan a ser las de esa cifra.

El servidor solo añade a la cabecera los datos (`data-mq`); todo lo demás lo monta el JavaScript al abrir la ficha, así que sin
JavaScript queda la cabecera de siempre. Las cifras son las de `partido_campo.cifras`. El `.hsc` del resultado no se toca: las
otras cifras van en capas aparte (etiquetas SPAN, que la barra fija no lee)."""
from __future__ import annotations

import json
import re

from . import partido_campo as PC

# (clave, nombre de la fila en `partido_campo.cifras`), en el orden de las casillas; las paradas (Liga F) van donde el xG
_ORDEN = (("t", "Tiros"), ("p", "Tiros a puerta"), ("po", "Posesión"), ("x", "Goles esperados (xG)"), ("pa", "Paradas"),
          ("c", "Córners"), ("f", "Faltas"), ("tj", "Tarjetas"))


def _num(v):
    """El valor como número, o None si no hay dato (un NaN no es un 0)."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if v == v else None


def _minuto(mn) -> str:
    n = re.findall(r"\d+", str(mn or ""))
    return (f"{n[0]}+{n[1]}'" if len(n) > 1 else f"{n[0]}'") if n else ""


def _tops(filas: list, k: int = 3) -> list:
    """De [(nombre, valor, minutos, id)], los `k` de más valor (a igual valor, quien más jugó)."""
    v = [(n, x, m or 0, p) for n, x, m, p in ((n, _num(x), _num(m), p) for n, x, m, p in filas) if x and x > 0]
    v.sort(key=lambda z: (-z[1], -z[2]))
    return [[n, int(x), p] for n, x, _, p in v[:k]]


def _tarjetas(ev: list, pid) -> list:
    out = [[], []]
    for z in ev:
        if z.get("tipo") not in ("A", "R"):
            continue
        s = 0 if z.get("lado") == "home" else 1
        icono = "A" if z["tipo"] == "A" else ("D" if z.get("doble") else "R")
        out[s].append([z.get("quien") or "", _minuto(z.get("min")), pid(z.get("quien") or "", s), icono])
    return out


def _con_actas(tj: list, r, pid) -> list:
    """Las amonestaciones que recoge el acta y la fuente de los minutos no nombra (26/12/2026): el nombre, sin minuto, si falta gente
    para la cifra de la casilla."""
    try:
        from . import actas
        dia = f"{r.date:%Y-%m-%d}"
        for s, (eq, a, b) in enumerate(((r.home, "hy", "hr"), (r.away, "ay", "ar"))):
            faltan = int((_num(getattr(r, a, None)) or 0) + (_num(getattr(r, b, None)) or 0)) - len(tj[s])
            for z in actas.ajustes():
                if faltan > 0 and z["equipo"] == eq and z["fecha"] == dia and int(z.get("ajuste", 0)) > 0 and all(z["jugador"] != x[0] for x in tj[s]):
                    tj[s].append([z["jugador"], "", pid(z["jugador"], s), "A"]); faltan -= 1
    except Exception as ex:
        print(f"[aviso] las tarjetas del acta de {r.match_id}: {ex}")
    return tj


def _pares(lados: list) -> list | None:
    """Las listas de líneas fijas («Pases · Buenos»; los rótulos los pone el JavaScript, que así no viajan en cada ficha):
    [[valor, …], [valor, …]], o None si no hay nada."""
    out = [[v for v in lado] for lado in lados]
    return out if any(v is not None for lado in out for v in lado) else None


def _datos(r, lf: bool, listas: dict) -> dict | None:
    F = {x[0]: x for x in PC.cifras(r, paradas=lf)}
    c = []
    for k, nombre in _ORDEN:
        x = F.get(nombre)
        if x:
            c.append([k, x[3], x[4]] + [int(v) if v == int(v) else round(v, 2) for v in x[1:3]])
    if not c:
        return None
    return {"c": c, "l": {k: v for k, v in listas.items() if v and any(v) and any(z[0] == k for z in c)}}


def _attr(d: dict | None) -> str:
    if not d:
        return ""
    s = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
    return " data-mq='" + s.replace("&", "&amp;").replace("'", "&#39;").replace("<", "&lt;").replace(">", "&gt;") + "'"


def hay(r, lf: bool = False) -> bool:
    """¿La cabecera de este partido lleva cifras? Entonces «El partido en cifras» no se repite debajo."""
    return bool(PC.cifras(r, paradas=lf))


def atributo(R, r) -> str:
    """Primera y Segunda: el `data-mq` de la cabecera de un partido jugado."""
    eq = (r.home, r.away)

    def pid(nombre, s):
        m = re.search(r"href='#j/([^']+)'", R.jl(nombre, eq[s]))
        return m.group(1) if m else ""

    listas: dict = {}
    try:
        ps = R.db.query("SELECT side, player, minutes, totalShots, shotsOnTarget, foulsCommitted FROM player_stats WHERE match_id=?",
                        (r.match_id,))
        for k, col in (("t", "totalShots"), ("p", "shotsOnTarget"), ("f", "foulsCommitted")):
            listas[k] = []
            for s, sd in enumerate(("home", "away")):
                q = ps[ps.side == sd]
                top = _tops([(n, v, m, "") for n, v, m in zip(q.player, q[col], q.minutes)])
                listas[k].append([[n, v, pid(n, s)] for n, v, _ in top])
        listas["tj"] = _con_actas(_tarjetas(R.incidencias(r.match_id)["ev"], pid), r, pid)
        tb = R.db.query("SELECT side, totalPasses, accuratePasses, totalCrosses, accurateCrosses FROM team_box WHERE match_id=?",
                        (r.match_id,))
        T = {x.side: x for x in tb.itertuples()}
        pases, centros = [], []
        for sd in ("home", "away"):
            x = T.get(sd)
            tot, bue = (_num(x.totalPasses), _num(x.accuratePasses)) if x else (None, None)
            pases.append((None if tot is None else int(tot), None if bue is None or not tot else f"{100 * bue / tot:.0f}\u00a0%"))
            tot, bue = (_num(x.totalCrosses), _num(x.accurateCrosses)) if x else (None, None)
            centros.append((None if tot is None else int(tot), None if bue is None else int(bue)))
        listas["po"] = _pares(pases)
        listas["c"] = _pares(centros)
        F = {x[0]: x for x in PC.cifras(r)}
        xg, tiros = F.get("Goles esperados (xG)"), F.get("Tiros")
        if xg and tiros:
            listas["x"] = _pares([(f"{xg[i] / tiros[i]:.2f}".replace(".", ",") if tiros[i] else None,) for i in (1, 2)])
    except Exception as ex:
        print(f"[aviso] los nombres del marcador de {r.match_id}: {ex}")
    return _attr(_datos(r, False, listas))


def atributo_lf(x, d: dict, inc: dict, pids: dict) -> str:
    """Liga F: el mismo atributo con el resumen de ESPN (`d`), las incidencias en el formato de Primera y los id de jugadora."""
    pid = lambda nombre, s: str(pids.get(str(nombre)) or "")
    jug = d.get("jug") or []
    listas: dict = {}
    for k, col in (("t", "sh"), ("p", "sot"), ("pa", "sv")):
        listas[k] = [[[n, v, pid(n, s)] for n, v, _ in _tops([(j["j"], j.get(col), j.get("min"), "") for j in jug if j["s"] == lado])]
                     for s, lado in enumerate("ha")]
    listas["tj"] = _tarjetas(inc.get("ev") or [], pid)
    est = d.get("est") or {}

    def par(lado, tot, bue, pc):
        e = est.get(lado) or {}
        t, b = _num(e.get(tot)), _num(e.get(bue))
        return (None if t is None else int(t), None if b is None or (pc and not t) else (f"{100 * b / t:.0f}\u00a0%" if pc else int(b)))
    listas["po"] = _pares([par(s, "totalPasses", "accuratePasses", True) for s in "ha"])
    # sin centros: ESPN no los da en Liga F (sale 0 en todos los partidos, y un 0 así no es un dato). Los córners, solo con su cifra
    return _attr(_datos(x, True, listas))


CSS = """
/* 25/12/2026 · las cifras dentro del marcador (futbol/marcador_cifras.py). Todo esto lo crea el JavaScript */
.fh.mq-on .fh-row { touch-action: pan-y; cursor: grab; user-select: none; -webkit-user-select: none; }
.fh.mq-on .fh-row:active { cursor: grabbing; }
.fh.mq-on .fh-row:focus-visible { outline: 3px solid var(--ambar, #f0b23e); outline-offset: 2px; }
.fh.mq-on .fh-c { position: relative; }
.fh.mq-on { overflow-x: clip; }      /* las capas que esperan a los lados no ensanchan la página */
.mq-w { position: relative; justify-self: stretch; display: grid; justify-items: start; }      /* los goleadores, del mismo ancho que antes */
.fh-t.a .mq-w { justify-items: end; }
.mq-l { position: absolute; top: 0; margin: 8px 0 0; padding: 0; list-style: none; display: grid; gap: 2px; font: 500 13px var(--display); color: #fff; text-shadow: 0 1px 4px rgba(0,0,0,.8); }
.mq-l li { display: block; line-height: 1.35; text-align: left; overflow-wrap: anywhere; }
.fh-t.a .mq-l li { text-align: right; }
.mq-l b { font-weight: 700; color: var(--ambar, #f0b23e); white-space: nowrap; }
.mq-l a.pl { color: #fff !important; font-weight: 700; display: inline-block; padding: 1px 3px; margin: -1px -3px; }
html body .detail .fh .mq-l a.pl::after { content: none; }      /* la zona de toque ampliada pisaba el nombre de abajo */
.mq-l i { display: inline-block; width: 8px; height: 11px; margin: 0 5px; vertical-align: -1px; background: #f5c400; box-shadow: 0 0 0 .5px rgba(0,0,0,.5); }
.mq-l i.R { background: #d7261e; }
.mq-l i.D { margin-right: 8px; box-shadow: 3px 2px 0 #d7261e; }
.mq-l li.mq-x { display: none; } .mq-l li.mq-mas { color: #c9d6e2; }
.fh .mq-tit { position: absolute; left: 50%; font: 700 12px/1.2 var(--display); letter-spacing: .1em; text-transform: uppercase; color: var(--navy, #12263a); background: #fff; padding: 2px 9px; white-space: nowrap; pointer-events: none; }
.fh .mq-n { position: absolute; left: 50%; width: 0; font-family: var(--titular); font-weight: 400; line-height: 1; color: #fff; text-shadow: 0 4px 18px rgba(0,0,0,.6); pointer-events: none; font-variant-numeric: tabular-nums; }
.mq-n b { position: absolute; top: 0; right: var(--g); font-weight: 400; white-space: nowrap; transform-origin: 100% 50%; }
.mq-n b:last-child { right: auto; left: var(--g); transform-origin: 0 50%; }
.mq-n i { position: absolute; left: -13px; top: 50%; width: 26px; height: 8px; margin-top: -4px; background: var(--ambar, #f0b23e); transform: skewX(-20deg); }
.mq-ti { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); gap: 4px; }
.mq-ti button { display: grid; gap: 5px; justify-items: center; align-content: center; min-width: 0; min-height: 66px; padding: 9px 2px 10px; border: 0; border-radius: 0; cursor: pointer; color: #fff;
  background: rgba(9,24,40,.82); touch-action: manipulation; transition: background-color .18s, color .18s; }
.mq-ti button small { font: 500 14px/1 var(--display); color: #cfdae5; white-space: nowrap; }
.mq-ti button b { font: 400 21px/1 var(--titular); white-space: nowrap; }
.mq-ti button b i { font-style: normal; color: var(--ambar, #f0b23e); margin: 0 5px; }
.mq-ti button[aria-pressed='true'] { background: #fff; color: var(--navy, #12263a); box-shadow: inset 0 -4px 0 var(--ambar, #f0b23e); }
.mq-ti button[aria-pressed='true'] small { color: #4c6178; }
.mq-ti button:focus-visible { outline: 3px solid var(--ambar, #f0b23e); outline-offset: 2px; }
@media (hover: hover) { .mq-ti button:not([aria-pressed='true']):hover { background: #1d3a57; } }
.mq-vh { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
/* en la recogida y en la barra fija sale siempre el resultado */
.fh.an-tapa .mq-n, .fh.an-viaja .mq-n, .fh.an-tapa .mq-tit, .fh.an-viaja .mq-tit { visibility: hidden !important; }
.an-cab .cr, .an-cab .crx, .fmini .cr, .fmini .crx { scale: none !important; }
@media (max-width: 640px) {
  .fh .mq-tit { font-size: 11px; letter-spacing: .06em; padding: 2px 6px; }
  .mq-n i { left: -8px; width: 16px; height: 6px; margin-top: -3px; }
  .mq-l { font-size: 12px; margin-top: 6px; }
  .mq-w, .fh-t.a .mq-w { justify-items: center; }
  .mq-l li, .fh-t.a .mq-l li { text-align: center; line-height: 1.3; }
  .mq-l li.mq-x { display: none; } .mq-l li.mq-mas { display: block; color: #c9d6e2; }
  .mq-l i { margin: 0 3px; } .mq-l i.D { margin-right: 6px; }
  .mq-l a.pl { padding-block: 4px; margin-block: 0; }      /* 24 px de zona, sin pisarse */
  .mq-ti { grid-auto-flow: row; grid-template-columns: repeat(12, minmax(0, 1fr)); }
  .mq-ti button { min-height: 58px; grid-column: span var(--sp, 3); }
  .mq-ti button small { font-size: 13px; }
  .mq-ti button b { font-size: 19px; } .mq-ti button b i { margin: 0 3px; }
}
@media (max-width: 360px) { .mq-ti button b { font-size: 17px; } .mq-ti button small { font-size: 12px; } }
"""

JS = r"""<script>
(() => {   /* 25/12/2026 · las cifras dentro del marcador (futbol/marcador_cifras.py): se monta al abrir cada ficha */
  const QUIETO = matchMedia("(prefers-reduced-motion: reduce)"), MOVIL = matchMedia("(max-width: 640px)");
  const T = { g: ["Goles", "Final"], t: ["Tiros", "Tiros"], p: ["A puerta", "Tiros a puerta"], po: ["Posesión", "Posesión"], x: ["xG", "Goles esperados"],
    pa: ["Paradas", "Paradas"], c: ["Córners", "Córners"], f: ["Faltas", "Faltas"], tj: ["Tarjetas", "Tarjetas"] };
  const muelle = (x, k, d) => ({ x, v: 0, o: x, paso(dt) {
    if (QUIETO.matches) { const m = this.x !== this.o; this.x = this.o; this.v = 0; return m; }
    let n = Math.ceil(dt / .006); const h = dt / n; while (n--) { this.v += ((this.o - this.x) * k - this.v * d) * h; this.x += this.v * h; }
    if (Math.abs(this.o - this.x) < .0008 * Math.max(1, Math.abs(this.o)) && Math.abs(this.v) < .01 * Math.max(1, Math.abs(this.o) * .2)) { this.x = this.o; this.v = 0; return false; }
    return true; } });
  const motor = f => { let id = 0, u = 0; const b = n => { id = 0; const d = Math.min(.034, (n - (u || n - 16)) / 1000); u = n; if (f(d)) id = requestAnimationFrame(b); else u = 0; };
    return () => { if (!id) id = requestAnimationFrame(b); }; };
  const cl = (x, a, b) => Math.min(b, Math.max(a, x));
  const el = (tag, cls, txt) => { const n = document.createElement(tag); if (cls) n.className = cls; if (txt !== undefined) n.textContent = txt; return n; };
  const ST = new WeakMap();
  const PAR = { po: ["Pases", "Buenos"], c: ["Centros", "Buenos"], x: ["Por tiro"] };      /* rótulos de las listas fijas */

  function lista(filas, visita, tarjetas) {
    const ul = el("ul", "mq-l"); ul.style.visibility = "hidden";
    filas.forEach((x, i) => {
      const [nom, val, pid, ico] = x, li = el("li"), quien = pid ? el("a", "pl", nom) : document.createTextNode(nom), v = el("b", "", String(val));
      if (pid) quien.href = "#j/" + pid;
      if (tarjetas) { const c = el("i", ico); c.title = ico === "A" ? "Amarilla" : ico === "D" ? "Segunda amarilla y roja" : "Roja";
        if (visita) li.append(v, c, quien); else li.append(quien, c, v); if (i >= 3 && filas.length > 4) li.className = "mq-x"; }      /* cuatro líneas como mucho: con más, el alto reservado dejaba un hueco (30/12/2026) */
      else if (visita && pid) li.append(v, " ", quien); else li.append(quien, " ", v);
      ul.append(li);
    });
    const mas = filas.length > 4 ? filas.length - 3 : 0;
    if (tarjetas && mas > 0) ul.append(el("li", "mq-mas", "y " + (mas === 1 ? "una" : mas) + " más"));
    return ul;
  }

  function monta(fh) {
    let D; try { D = JSON.parse(fh.dataset.mq); } catch (e) { return null; }
    const row = fh.querySelector(".fh-row"), c = row && row.querySelector(":scope > .fh-c"), hsc = c && c.querySelector(":scope > .hsc"),
      fin = c && c.querySelector(":scope > .fh-fin"), eq = row && [row.querySelector(":scope > .fh-t.h"), row.querySelector(":scope > .fh-t.a")];
    if (!hsc || !fin || !eq[0] || !eq[1]) return null;
    const goles = hsc.textContent.split("-").map(x => +x.trim());
    const C = [{ k: "g", h: String(goles[0]), a: String(goles[1]), vh: goles[0], va: goles[1] }]
      .concat(D.c.map(x => ({ k: x[0], h: x[1], a: x[2], vh: x[3], va: x[4] })));
    const s = { fh, row, c, hsc, fin, eq, C, sel: 0, ar: null, w: 0, L: [] };
    s.esc = eq.map(t => t.querySelector(":scope > .cr, :scope > .crx"));
    s.wr = eq.map(t => { const w = el("div", "mq-w"), g = t.querySelector(".fh-gl"); if (g) w.append(g); t.querySelector(".fh-tx").append(w); return w; });
    C.forEach((d, i) => {
      const l = { x: muelle(0, 210, 26), p: muelle(i ? 0 : 1, 210, 28), listas: [] };
      if (!i) l.listas = s.wr.map(w => w.querySelector(".fh-gl"));
      else {
        l.tit = el("span", "mq-tit", T[d.k][1]); l.n = el("span", "mq-n");
        l.a = el("b", "", d.h); l.b = el("b", "", d.a); l.n.append(l.a, el("i"), l.b);
        [l.tit, l.n].forEach(n => { n.style.visibility = "hidden"; n.setAttribute("aria-hidden", "true"); c.append(n); });
        l.listas = s.wr.map((w, lado) => {
          let f = D.l[d.k] && D.l[d.k][lado];
          if (f && PAR[d.k]) f = f.map((v, j) => [PAR[d.k][j], v, ""]).filter(x => x[1] !== null);
          if (!f || !f.length) return null;
          const u = lista(f, lado, d.k === "tj"); w.append(u); return u; });
      }
      s.L.push(l);
    });
    const ti = s.ti = el("div", "mq-ti"), n = C.length, arriba = n > 4 ? Math.ceil(n / 2) : n;
    ti.setAttribute("role", "group"); ti.setAttribute("aria-label", "Cifras del partido");
    C.forEach((d, i) => {
      const b = el("button"), v = el("b"), sin = x => x.replace(/\s*%/, "");
      b.type = "button"; b.dataset.i = i; b.setAttribute("aria-pressed", i ? "false" : "true"); b.setAttribute("aria-label", T[d.k][1 - (d.k === "g")] + ": " + d.h + " a " + d.a);
      b.style.setProperty("--sp", 12 / (i < arriba ? arriba : n - arriba));
      v.append(sin(d.h), el("i", "", "-"), sin(d.a)); b.append(el("small", "", T[d.k][0]), v); ti.append(b);
    });
    s.voz = el("span", "mq-vh"); s.voz.setAttribute("aria-live", "polite");
    row.after(ti); fh.append(s.voz); fh.classList.add("mq-on");
    row.tabIndex = 0; row.setAttribute("role", "group"); row.setAttribute("aria-label", "Marcador y cifras del partido; flechas para cambiar de cifra");
    s.eh = muelle(1, 190, 17); s.ea = muelle(1, 190, 17);
    s.va = motor(dt => {
      let v = false;
      if (!(s.ar && s.ar.on)) s.L.forEach(l => { if (l.x.paso(dt)) v = true; if (l.p.paso(dt)) v = true; });
      if (s.eh.paso(dt)) v = true; if (s.ea.paso(dt)) v = true;
      pinta(s); return v;
    });
    eventos(s);
    if ("ResizeObserver" in window) {      /* otro ancho, o las letras que acaban de llegar */
      const ro = new ResizeObserver(() => mide(s)); ro.observe(row); s.wr.forEach(w => ro.observe(w));
    }
    ST.set(fh, s); mide(s);
    return s;
  }

  /* posición dentro de la cabecera sin contar transformaciones (las entradas de escudos y filas mueven, no cambian el sitio) */
  const sitio = (n, raiz) => { let x = 0, y = 0; for (let e = n; e && e !== raiz; e = e.offsetParent) { x += e.offsetLeft; y += e.offsetTop; } return { x, y, w: n.offsetWidth, h: n.offsetHeight }; };

  function mide(s) {
    const { fh, row } = s; if (!row.clientWidth) return;
    const ancho_fila = s.w = row.clientWidth;
    const movil = MOVIL.matches, R = sitio(row, fh), H = sitio(s.hsc, fh), F = sitio(s.fin, fh), C = sitio(s.c, fh);
    const centro = H.x + H.w / 2, cuerpo = getComputedStyle(s.hsc).fontSize, hueco = movil ? 14 : 30;
    /* las listas: debajo de la racha, donde los goleadores, al ancho de su columna */
    let bajo = 0;
    s.wr.forEach((w, lado) => {
      const W = sitio(w, fh), E = sitio(s.eq[lado], fh);
      const ancho = movil ? E.w : Math.min(280, lado ? W.x + W.w - E.x : E.x + E.w - W.x);
      w.querySelectorAll(":scope > .mq-l").forEach(u => {
        u.style.width = ancho + "px";
        u.style.left = (movil ? E.x + E.w / 2 - ancho / 2 - W.x : lado ? W.w - ancho : 0) + "px";
        bajo = Math.max(bajo, W.y + u.offsetHeight + parseFloat(getComputedStyle(u).marginTop));
      });
    });
    s.ti.style.marginTop = Math.max(0, Math.ceil(bajo - R.y - R.h)) + "px";      /* el alto queda reservado: la cabecera no cambia al tocar */
    /* las cifras: centradas en el marcador, sin pisar escudos ni nombres */
    s.L.forEach((l, i) => {
      if (!i) return;
      l.tit.style.top = (F.y - C.y) + "px"; l.tit.style.left = (centro - C.x) + "px";
      Object.assign(l.n.style, { top: (H.y - C.y) + "px", left: (centro - C.x) + "px", height: H.h + "px", fontSize: cuerpo });
      l.n.style.setProperty("--g", hueco + "px");
      [l.a, l.b].forEach((b, lado) => {
        let libre = ancho_fila / 2;
        s.eq[lado].querySelectorAll(":scope > .cr, :scope > .crx, .fh-n b, .fh-co, .fh-ps, .fm").forEach(n => {
          const q = sitio(n, fh);
          if (!q.w || q.y + q.h <= H.y + H.h * .1 || q.y >= H.y + H.h * .9) return;
          libre = Math.min(libre, lado ? q.x - centro : centro - q.x - q.w);
        });
        b.style.lineHeight = H.h + "px";
        const k = Math.min(1, Math.max(.3, (libre - hueco - 4) / (b.offsetWidth || 1)));
        b.style.transform = k < 1 ? "scale(" + k.toFixed(3) + ")" : "";
      });
    });
    pinta(s);
  }

  function pinta(s) {
    s.L.forEach((l, i) => {
      const p = cl(l.p.x, 0, 1), x = l.x.x, quieto = p > .999 && Math.abs(x) < .05, fuera = p < .01;
      const op = quieto ? "" : p.toFixed(3), tx = quieto ? "" : "translateX(" + x.toFixed(1) + "px)";
      if (!i) { s.hsc.style.opacity = op; s.fin.style.opacity = op; s.hsc.style.visibility = s.fin.style.visibility = fuera ? "hidden" : ""; }
      else {
        l.tit.style.visibility = l.n.style.visibility = fuera ? "hidden" : ""; l.tit.style.opacity = l.n.style.opacity = op;
        l.tit.style.transform = "translateX(calc(-50% + " + x.toFixed(1) + "px))"; l.n.style.transform = tx;
      }
      l.listas.forEach(u => { if (u) { u.style.visibility = fuera ? "hidden" : ""; u.style.opacity = op; u.style.transform = tx; } });
    });
    [s.eh, s.ea].forEach((m, i) => { if (s.esc[i]) s.esc[i].style.scale = Math.abs(m.x - 1) < .001 ? "" : m.x.toFixed(4); });
  }

  const paso = s => MOVIL.matches ? 70 : 150;
  function elige(s, i) {
    s.sel = i; const W = paso(s), d = s.C[i], tot = d.vh + d.va, k = tot ? d.vh / tot : .5;
    s.L.forEach((l, j) => { l.x.o = j === i ? 0 : Math.sign(j - i) * W; l.p.o = j === i ? 1 : 0; if (j !== i && l.p.x < .01) l.x.x = l.x.o; });
    /* el escudo del que va por delante crece un poco; en Goles, los dos a su tamaño */
    s.eh.o = i ? 1 + .32 * (cl(k, .5, .9) - .5) : 1; s.ea.o = i ? 1 + .32 * (cl(1 - k, .5, .9) - .5) : 1;
    s.ti.querySelectorAll("button").forEach((b, j) => b.setAttribute("aria-pressed", j === i ? "true" : "false"));
    s.voz.textContent = i ? T[d.k][1] + ": " + d.h + " a " + d.a : "Goles: " + d.h + " a " + d.a;
    s.va();
  }

  function eventos(s) {
    const row = s.row;
    s.ti.addEventListener("click", ev => { const b = ev.target.closest("button"); if (b) elige(s, +b.dataset.i); });
    [row, s.ti].forEach(z => z.addEventListener("keydown", ev => {
      const d = { ArrowRight: 1, ArrowLeft: -1 }[ev.key]; if (!d || !s.C[s.sel + d]) return;
      ev.preventDefault(); ev.stopPropagation(); elige(s, s.sel + d);
      if (z === s.ti) s.ti.children[s.sel].focus();
    }));
    row.addEventListener("dragstart", ev => ev.preventDefault());
    row.addEventListener("pointerdown", ev => { if (ev.button) return; s.ar = { x0: ev.clientX, y0: ev.clientY, x: ev.clientX, t: ev.timeStamp, v: 0, id: ev.pointerId, on: 0 }; });
    row.addEventListener("pointermove", ev => {
      const a = s.ar; if (!a || ev.pointerId !== a.id) return;
      const d = ev.clientX - a.x0;
      if (!a.on) {
        if (Math.abs(d) < 7) return;
        if (Math.abs(ev.clientY - a.y0) > Math.abs(d)) { s.ar = null; return; }
        a.on = 1; try { row.setPointerCapture(ev.pointerId); } catch (e) {}
      }
      const dt = Math.max(1, ev.timeStamp - a.t); a.v += ((ev.clientX - a.x) / dt - a.v) * .5; a.x = ev.clientX; a.t = ev.timeStamp;
      const W = paso(s), tope = s.sel === 0 && d > 0 || s.sel === s.C.length - 1 && d < 0, D = tope ? d * .2 : cl(d, -W, W), f = cl(Math.abs(D) / W, 0, 1);
      s.L.forEach((l, j) => {
        const k = j - s.sel; l.x.v = l.p.v = 0;
        if (!k) { l.x.x = D; l.p.x = tope ? 1 : 1 - f * 1.15; }
        else if (k === -Math.sign(D) && !tope) { l.x.x = D + k * W; l.p.x = f * 1.15 - .1; }
        else l.p.x = 0;
      });
      s.va();
    });
    const fin = ev => {
      const a = s.ar; if (!a || ev.pointerId !== a.id) return;
      s.ar = null; if (!a.on) return;
      const come = c => { c.preventDefault(); c.stopPropagation(); };      /* soltar sobre un nombre no lo abre */
      row.addEventListener("click", come, { capture: true, once: true }); setTimeout(() => row.removeEventListener("click", come, true), 60);
      const d = a.x - a.x0 + (ev.timeStamp - a.t < 90 ? a.v * 160 : 0), W = paso(s), n = ev.type === "pointerup" && Math.abs(d) > W * .42 ? -Math.sign(d) : 0;
      const x = s.L.map(l => l.x.x);
      elige(s, cl(s.sel + n, 0, s.C.length - 1));
      s.L.forEach((l, j) => { if (l.p.x > .01) l.x.x = x[j]; l.x.v = a.v * 1000; });
      s.va();
    };
    row.addEventListener("pointerup", fin); row.addEventListener("pointercancel", fin);
  }

  function prepara(d) {
    const fh = d && !d.hidden && d.querySelector(":scope > .fh[data-mq]"); if (!fh) return;
    const s = ST.get(fh); if (!s) monta(fh); else mide(s);
  }
  /* justo al destaparse la ficha, antes de pintarla (y antes de las animaciones que miden la cabecera) */
  new MutationObserver(m => m.forEach(x => { if (x.target.classList.contains("detail")) prepara(x.target); }))
    .observe(document.body, { subtree: true, attributes: true, attributeFilter: ["hidden"] });
  document.querySelectorAll(".detail:not([hidden])").forEach(prepara);
  (window.__secIni = window.__secIni || []).push(d => { if (d.matches && d.matches(".detail")) prepara(d); });
})();
</script>"""
