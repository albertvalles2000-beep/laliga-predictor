"""«Cómo puede acabar la liga», en su página y con su evolución (c6, aprobada el 18/12/2026).

Para cada jornada se calcula, como se habría hecho antes de que empezara (solo lo jugado hasta entonces y el modelo
ajustado con eso), qué opciones tenía cada equipo de ser campeón, de acabar en Europa (o de subir, en Segunda) y de
bajar. Las jornadas ya pasadas no cambian: se guardan en data/[segunda/]evolucion.json y solo se calcula la nueva.
La página lleva las barras de puntos de siempre y un gráfico de líneas que se dibuja de un trazo."""
from __future__ import annotations

import html
import json

import pandas as pd

from . import config, crests, engine, nombres as N

e = html.escape
VERSION = 1      # súbela si cambia el cálculo: se rehacen todas las jornadas
PATH = config.DATA_DIR / "evolucion.json"


def _metricas() -> list[tuple[str, str, str]]:
    """(clave del cálculo, nombre en el botón, frase del eje)."""
    if config.SEGUNDA:
        return [("campeon", "Campeón", "de ser campeón"), ("zona1", "Ascenso directo", "de subir directo"),
                ("zona2", "Playoff o más", "de acabar en ascenso o playoff"), ("descenso", "Descenso", "de bajar")]
    return [("campeon", "Título", "de ser campeón"), ("top4", "Champions", "de acabar entre los cuatro primeros"),
            ("top6", "Europa", "de acabar entre los seis primeros"), ("descenso", "Descenso", "de bajar")]


def serie(matches: pd.DataFrame, sim_actual: pd.DataFrame | None = None) -> dict:
    """{"j": [jornadas], "t": {equipo: {clave: [probabilidades]}}}: antes de cada jornada hasta la que viene."""
    season = str(matches.season.max())
    s = matches[matches.season == season].copy()
    s["md"] = pd.to_numeric(s.matchday, errors="coerce")
    s = s[s.md.notna()]
    if s.empty:
        return {}
    pend = s[~s.played.astype(bool)]
    prox = int(pend.md.min()) if not pend.empty else int(s.md.max()) + 1
    try:
        cache = json.loads(PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    if cache.get("v") != VERSION or cache.get("season") != season:
        cache = {"v": VERSION, "season": season, "j": {}}
    claves = [k for k, _, _ in _metricas()]
    js = []
    for j in range(1, prox + 1):
        if j == prox and sim_actual is not None and not sim_actual.empty:
            d = sim_actual          # la de ahora es la del panel (la misma que las barras)
        elif str(j) in cache["j"] and j < prox:
            js.append(j)
            continue
        else:
            ini = s[s.md == j].date.min()
            if pd.isna(ini):
                continue
            d = engine.simulate_season(4000, seed=j, antes_de=pd.Timestamp(ini))
        cache["j"][str(j)] = {r.equipo: [round(float(getattr(r, k)), 4) for k in claves] for r in d.itertuples()}
        js.append(j)
    # solo se guardan las pasadas (la de ahora cambia con cada refresco)
    guarda = {**cache, "j": {k: v for k, v in cache["j"].items() if int(k) < prox}}
    try:
        PATH.write_text(json.dumps(guarda, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    except OSError:
        pass
    teams = sorted({t for j in js for t in cache["j"][str(j)]})
    return {"j": js, "t": {t: {k: [cache["j"][str(j)].get(t, [None] * len(claves))[i] for j in js] for i, k in enumerate(claves)}
                           for t in teams}}


def page_html(matches: pd.DataFrame, sim: pd.DataFrame, barras: str) -> str:
    """La página #como-acaba: las barras de puntos y la evolución jornada a jornada."""
    S = serie(matches, sim)
    if not S or len(S["j"]) < 2:
        return ""
    met = _metricas()
    eq = {t: {"n": N.corto(t), "c": crests.color(t), "cid": ""} for t in S["t"]}
    for t in eq:     # el escudo de cada club (la clase ya la lleva la página: crests.img la registra)
        crests.img(t, 18)
        import re as _re
        m = _re.search(r"crx-([\w-]+)", crests.img(t, 18))
        eq[t]["cid"] = m.group(1) if m else ""
    data = {"j": S["j"], "t": S["t"], "eq": eq, "m": [[k, b, f] for k, b, f in met]}
    btns = "".join(f"<button type='button' data-k='{k}' aria-pressed='{'true' if i == 0 else 'false'}'>{e(b)}</button>"
                   for i, (k, b, _f) in enumerate(met))
    return (f"<section class='detail cpa' id='como-acaba' hidden><a class='back' href='#v-temporada'>← La temporada</a>"
            f"{barras}"
            f"<section class='cpa-ev'><div class='sub-h'><h2>Cómo ha cambiado, jornada a jornada</h2></div>"
            f"<p class='lead2'>Lo que se veía antes de cada jornada, con lo jugado hasta entonces. Salen los equipos que en algún "
            f"momento han pasado del 3 %; al pasar el ratón o tocar el gráfico se ven las cifras de esa jornada.</p>"
            f"<div class='cpa-b' role='group' aria-label='Qué se mira'>{btns}</div>"
            f"<div class='box cpa-g'><svg class='cpa-svg' role='img' aria-label='Evolución jornada a jornada'></svg><div class='cpa-tip' hidden></div></div>"
            f"<script type='application/json' id='cpa-data'>{json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', chr(92) + 'u003c')}</script>"
            f"</section><a class='back' href='#v-temporada'>← La temporada</a></section>")


CSS = """
.cpa-h { margin: 6px 0 14px; } .cpa-h small { font: 700 11px var(--display); letter-spacing: .12em; text-transform: uppercase; color: var(--muted); }
.cpa-h h2 { margin: 2px 0 0; }
a.cpa-go { display: inline-flex; align-items: center; min-height: 44px; margin-top: 10px; padding: 0 16px; background: #12263a; color: #fff;
  font: 700 14px var(--display); text-decoration: none; border-bottom: 3px solid #f0b23e; transition: box-shadow .15s, transform .15s; }
a.cpa-go:hover { box-shadow: 0 8px 18px -10px rgba(18,38,58,.6); transform: translateY(-1px); }
.cpa-ev { margin-top: 22px; }
.cpa-b { display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0; }
.cpa-b button { min-height: 44px; padding: 0 14px; border: 1px solid var(--line); background: #fff; color: #12263a; font: 700 13.5px var(--display); cursor: pointer; }
.cpa-b button[aria-pressed="true"] { background: #12263a; color: #fff; border-color: #12263a; box-shadow: inset 0 -3px 0 #f0b23e; }
.cpa-g { position: relative; padding: 10px 8px 4px; }
.cpa-svg { display: block; width: 100%; height: auto; overflow: visible; }
.cpa-svg .ax { stroke: var(--line); stroke-width: 1; } .cpa-svg text { font: 500 11px var(--body); fill: var(--muted); }
.cpa-svg .ln { fill: none; stroke-width: 2.2; stroke-linejoin: round; stroke-linecap: round; }
.cpa-svg .lb text { font: 700 11.5px var(--display); fill: #12263a; } .cpa-svg .cur { stroke: #12263a; stroke-width: 1; stroke-dasharray: 3 3; }
.cpa-svg .dot { stroke: #fff; stroke-width: 2; }
.cpa-tip { position: absolute; top: 8px; min-width: 150px; padding: 8px 10px; background: #12263a; color: #fff; font: 500 12.5px/1.45 var(--body);
  box-shadow: 0 10px 22px -10px rgba(0,0,0,.6); pointer-events: none; }
.cpa-tip b { display: block; font: 700 12px var(--display); color: #f0b23e; letter-spacing: .06em; text-transform: uppercase; margin-bottom: 2px; }
.cpa-tip i { display: inline-block; width: 9px; height: 9px; margin-right: 6px; border-radius: 2px; }
.cpa-tip span { display: flex; justify-content: space-between; gap: 12px; } .cpa-tip em { font-style: normal; font-variant-numeric: tabular-nums; }
@media (prefers-reduced-motion: no-preference) { .cpa-svg .ln { stroke-dasharray: 1; stroke-dashoffset: 1; animation: cpa-tr 1.1s ease-out forwards; } }
@keyframes cpa-tr { to { stroke-dashoffset: 0; } }
"""

JS = r"""<script>
(() => {   // «Cómo ha cambiado, jornada a jornada» (c6): líneas por club que se dibujan de un trazo; cifras al pasar
 const init = root => {
  const box = root.querySelector && root.querySelector("#cpa-data"); if (!box || box.dataset.ok) return; box.dataset.ok = 1;
  const D = JSON.parse(box.textContent), sec = box.closest(".cpa-ev"), svg = sec.querySelector(".cpa-svg"), tip = sec.querySelector(".cpa-tip");
  const NS = "http://www.w3.org/2000/svg", L = 40, T = 12, B = 30;
  let W = 1000, H = 330, R = 170;   // en el móvil el gráfico se dibuja a su ancho real para que la letra no encoja
  const el = (n, a) => { const x = document.createElementNS(NS, n); for (const k in a) x.setAttribute(k, a[k]); return x; };
  const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const pc = v => v == null ? "–" : v >= .995 ? "más del 99 %" : v < .01 ? "menos del 1 %" : Math.round(100 * v) + " %";   // como las barras de arriba
  const PAL = ["#0072B2", "#D55E00", "#00875F", "#B3478A", "#8A6D00", "#12263a", "#7A4FBF", "#7f8c8d", "#0E8A9B"];   // contraste ≥ 3:1 sobre blanco y distintos entre sí
  let col = {};
  let k = D.m[0][0], ks = [];
  const x = i => L + (W - L - R) * (D.j.length > 1 ? i / (D.j.length - 1) : 0), y = v => T + (H - T - B) * (1 - v);
  function pinta() {
    const ki = D.m.findIndex(m => m[0] === k), an = Math.round(svg.getBoundingClientRect().width);
    if (an) { W = Math.max(320, Math.min(1000, an)); H = W < 640 ? 280 : 330; R = W < 640 ? 150 : 170; }
    ks = Object.keys(D.t).filter(t => Math.max(...D.t[t][k].map(v => v || 0)) >= .03)
      .sort((a, b) => (D.t[b][k].at(-1) || 0) - (D.t[a][k].at(-1) || 0)).slice(0, 9);
    col = {}; ks.forEach((t, n) => { col[t] = PAL[n % PAL.length]; });   // paleta fija por orden: el color del club en bruto a veces no se ve sobre blanco o se parece al de otro
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.textContent = "";
    [0, .25, .5, .75, 1].forEach(v => { svg.append(el("line", {class: "ax", x1: L, x2: W - R, y1: y(v), y2: y(v)}));
      const t = el("text", {x: L - 6, y: y(v) + 4, "text-anchor": "end"}); t.textContent = Math.round(v * 100) + " %"; svg.append(t); });
    const paso = Math.max(1, Math.ceil(D.j.length / 10));
    D.j.forEach((j, i) => { if (i % paso && i !== D.j.length - 1) return; const t = el("text", {x: x(i), y: H - 10, "text-anchor": "middle"});
      t.textContent = (i === D.j.length - 1 ? "J" : "") + j; svg.append(t); });
    const fin = [];
    ks.forEach((t, n) => {
      const vs = D.t[t][k], d = vs.map((v, i) => (i ? "L" : "M") + x(i).toFixed(1) + " " + y(v || 0).toFixed(1)).join(" ");
      const p = el("path", {class: "ln", d, stroke: col[t], pathLength: 1}); p.style.animationDelay = (n * 70) + "ms"; svg.append(p);
      fin.push([t, y(vs.at(-1) || 0)]);
    });
    fin.sort((a, b) => a[1] - b[1]);       // etiquetas al final de cada línea, sin pisarse
    let prev = -99; const g = el("g", {class: "lb"});
    fin.forEach(([t, yy]) => { yy = Math.max(yy, prev + 14); prev = yy; g.append(el("circle", {cx: W - R + 8, cy: yy, r: 3.5, fill: col[t]})); const tx = el("text", {x: W - R + 16, y: yy + 4});
      tx.textContent = D.eq[t].n + " " + pc(D.t[t][k].at(-1)); g.append(tx); });
    svg.append(g);
    svg.setAttribute("aria-label", "Evolución de las opciones " + D.m[ki][2] + ", jornada a jornada");
  }
  function muestra(ev) {
    const r = svg.getBoundingClientRect(), px = (ev.clientX - r.left) * W / r.width;
    const i = Math.max(0, Math.min(D.j.length - 1, Math.round((px - L) / ((W - L - R) / Math.max(1, D.j.length - 1)))));
    svg.querySelectorAll(".cur, .dot").forEach(n => n.remove());
    svg.append(el("line", {class: "cur", x1: x(i), x2: x(i), y1: T, y2: H - B}));
    ks.forEach(t => svg.append(el("circle", {class: "dot", cx: x(i), cy: y(D.t[t][k][i] || 0), r: 4.5, fill: col[t]})));
    const fil = ks.map(t => [t, D.t[t][k][i]]).sort((a, b) => (b[1] || 0) - (a[1] || 0));
    tip.innerHTML = `<b>Antes de la jornada ${D.j[i]}</b>` + fil.map(([t, v]) => `<span><span><i style="background:${esc(col[t])}"></i>${esc(D.eq[t].n)}</span><em>${pc(v)}</em></span>`).join("");
    tip.hidden = false;
    const bx = sec.querySelector(".cpa-g").getBoundingClientRect(), cx = ev.clientX - bx.left;
    tip.style.left = (cx > bx.width / 2 ? Math.max(4, cx - tip.offsetWidth - 14) : Math.min(bx.width - tip.offsetWidth - 4, cx + 14)) + "px";
  }
  svg.addEventListener("pointermove", muestra); svg.addEventListener("pointerdown", muestra);
  svg.addEventListener("pointerleave", () => { tip.hidden = true; svg.querySelectorAll(".cur, .dot").forEach(n => n.remove()); });
  sec.querySelectorAll(".cpa-b button").forEach(b => b.addEventListener("click", () => {
    k = b.dataset.k; sec.querySelectorAll(".cpa-b button").forEach(o => o.setAttribute("aria-pressed", String(o === b))); tip.hidden = true; pinta(); }));
  pinta();
  addEventListener("hashchange", () => { if (location.hash === "#como-acaba") pinta(); });   // al abrirla, las líneas se vuelven a dibujar
  let rz; const rd = () => { clearTimeout(rz); rz = setTimeout(() => { const w = Math.round(svg.getBoundingClientRect().width);
    if (w && Math.max(320, Math.min(1000, w)) !== W) pinta(); }, 120); };   // al verse por primera vez o al girar el móvil
  if (window.ResizeObserver) new ResizeObserver(rd).observe(svg); else addEventListener("resize", rd);
 };
 init(document); (window.__secIni = window.__secIni || []).push(init);
})();
</script>"""
