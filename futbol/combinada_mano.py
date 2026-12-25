"""«La combinada, a mano» de la pestaña Apuestas de la ficha del partido (25/12/2026, boceto aprobado; sustituye a la
combinada a la carta). Se arrastran o se tocan apuestas a un boleto y cada una enseña la cuota que se tendría con ella.

Las cuotas salen de la rejilla de marcadores del teclado de «Todos los mercados» (`teclado._celdas`, ya ajustada al 1 X 2
de la tabla): una apuesta sola lleva la cuota de la tabla, y varias juntas, la suma de los marcadores en que se cumplen
todas. El panel solo trae los datos; las casillas las pinta el JS al montar la ficha y sin JavaScript el bloque no sale."""
from __future__ import annotations

import html

from . import crests
from . import nombres as N
from . import tacto
from . import teclado as tk

e = html.escape
# las dieciséis apuestas, en el orden en que las pinta el JS (nunca hándicap asiático)
CLAVES = [("1X2", "1"), ("1X2", "X"), ("1X2", "2"), ("DOBLE", "1X"), ("DOBLE", "X2"), ("BTTS", "sí"), ("BTTS", "no"),
          ("TOT1.5", "más"), ("TOT2.5", "más"), ("TOT3.5", "más"), ("TOT2.5", "menos"), ("TOT3.5", "menos"),
          ("L_TOT0.5", "más"), ("L_TOT1.5", "más"), ("V_TOT0.5", "más"), ("V_TOT1.5", "más")]


def bloque(cm, home: str, away: str, mid: str) -> str:
    """El bloque entero; vacío si al partido le falta algún mercado. `cm`: tabla de mercados (market, outcome, prob)."""
    d = {(a, b): float(v) for a, b, v in zip(cm.market, cm.outcome, cm.prob)}
    if any(d.get(k) is None or d[k] != d[k] or d[k] <= 0 for k in CLAVES):
        return ""
    celdas = tk._celdas(d)
    if celdas is None:
        return ""
    h, a = N.corto(home), N.corto(away)
    datos = {"g": [round(v * 1e7) for fila in celdas for v in fila], "p": [round(d[k], 6) for k in CLAVES],
             "q": [f"{1 / d[k]:.2f}".replace(".", ",") for k in CLAVES], "n": [h, a], "de": [N.del_(home), N.del_(away)]}
    return (f"<div class='panel cm-pn' hidden><h3>La combinada, a mano</h3><div class='cm' data-cm='{e(mid)}'>{tacto.datos(datos)}"
            f"<div class='cm-gp'></div><div class='cm-tk'><div class='cm-pa'>"
            f"<div class='cm-ca'>{crests.img(home, 32)}<span>{e(h)} - {e(a)}</span>{crests.img(away, 32)}</div>"
            "<div class='cm-li'></div><div class='cm-to'><div><small>Cuota justa</small><small class='cm-ve'></small></div>"
            "<b aria-hidden='true'>-</b></div></div></div>"
            "<p class='cm-av' aria-live='polite'></p><span class='cm-sr' aria-live='polite'></span></div></div>")


CSS = """
.cm-pn[hidden] { display: none !important; }
.cm { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 400px); gap: clamp(20px, 4vw, 56px); align-items: start; text-align: left; -webkit-tap-highlight-color: transparent; }
.cm-gp { display: grid; gap: 18px; min-width: 0; }
.cm-gp h4 { margin: 0 0 7px; font: 700 15px/1.2 "Roboto Condensed", Arial, sans-serif; text-transform: uppercase; letter-spacing: .06em; color: #4c6178; }
.cm-gp section { display: block; }
.cm-gp section > div { display: flex; flex-wrap: wrap; gap: 7px; }
.cm-ch { display: flex; align-items: center; justify-content: space-between; gap: 10px; min-height: 44px; max-width: 100%; margin: 0; border: 0; border-radius: 0; background: #fff; color: #12263a; box-shadow: 0 3px 10px rgba(10,28,48,.14); padding: 0 6px 0 13px; font: 700 16px/1.2 "Roboto Condensed", Arial, sans-serif; text-align: left; cursor: pointer; position: relative; touch-action: pan-y; -webkit-user-select: none; user-select: none; transition: transform .16s cubic-bezier(.23,1,.32,1), background-color .16s, opacity .2s; }
.cm-ch:active { transform: scale(.97); }
.cm-ch:focus-visible, .cm-ln button:focus-visible { outline: 3px solid #f0b23e; outline-offset: 2px; }
@media (hover: hover) { .cm-ch:hover { background: #fff7e6; } }
.cm-ch em { flex: none; min-width: 3em; padding: 7px 7px 6px; background: #fbe2ac; color: #12263a; font: 400 17px/1 "Anton", Impact, sans-serif; font-style: normal; font-variant-numeric: tabular-nums; text-align: center; }
.cm-ch.no { opacity: .42; }
.cm-ch.no em { background: #dfe6ed; }
.cm-ch.den { background: #12263a; color: #fff; }
.cm-ch.den em { background: none; padding-inline: 2px; min-width: 0; color: #f0b23e; }
@media (hover: hover) { .cm-ch.den:hover { background: #1d3a57; } }
.cm-ch.cm-vo { position: fixed; z-index: 50; left: 0; top: 0; max-width: none; box-shadow: 0 18px 40px rgba(10,28,48,.36); cursor: grabbing; transition: none; pointer-events: none; }
.cm-ch.ni { animation: cm-ni .34s; }
@keyframes cm-ni { 20% { transform: translateX(-7px); } 45% { transform: translateX(6px); } 70% { transform: translateX(-4px); } }
.cm-tk { position: relative; min-width: 0; padding-top: 26px; }
.cm-tk::before { content: ""; position: absolute; top: 0; left: -10px; right: -10px; height: 32px; background: #f0b23e; box-shadow: inset 0 -6px 0 #c98a17; z-index: 2; }
.cm-pa { --z: 12px; background: #12263a; color: #fff; box-shadow: 0 18px 40px rgba(10,28,48,.22); filter: drop-shadow(0 8px 14px rgba(10,28,48,.18)); transform-origin: 50% 0; padding: 26px 20px 30px; -webkit-mask: conic-gradient(from -45deg at bottom, #0000, #000 1deg 89deg, #0000 90deg) 50% 100% / var(--z) 100% repeat-x; mask: conic-gradient(from -45deg at bottom, #0000, #000 1deg 89deg, #0000 90deg) 50% 100% / var(--z) 100% repeat-x; }
.cm-ca { display: flex; align-items: center; gap: 10px; font: 400 23px/1.2 "Anton", Impact, sans-serif; color: #fff; padding-bottom: 14px; border-bottom: 2px dashed #4a6480; }
.cm-ca span { min-width: 0; }
.cm-li { min-height: 112px; padding: 8px 0; display: grid; align-content: start; }
.cm-pn .cm-li p { margin: 0; padding: 26px 8px; text-align: center; color: #b9c9d9 !important; font: 700 16px/1.3 "Roboto Condensed", Arial, sans-serif; }
.cm-ln { display: grid; grid-template-columns: minmax(0, 1fr) 44px; align-items: center; font: 400 19px/1.25 "Anton", Impact, sans-serif; color: #fff; border-bottom: 1px solid #2a4663; }
.cm-ln button { min-width: 44px; min-height: 44px; border: 0; border-radius: 0; background: none; color: #b9c9d9; font: 400 26px/1 "Roboto Condensed", Arial, sans-serif; padding: 0; cursor: pointer; }
@media (hover: hover) { .cm-ln button:hover { background: #edf2f7; } }
.cm-to { display: flex; justify-content: space-between; align-items: end; gap: 10px; border-top: 2px dashed #4a6480; padding-top: 14px; }
.cm-to small { display: block; font: 700 15px/1.3 "Roboto Condensed", Arial, sans-serif; color: #b9c9d9; }
.cm-to b { font: 400 58px/1 "Anton", Impact, sans-serif; color: #f0b23e; font-variant-numeric: tabular-nums; }
.cm-tk.so .cm-pa { background: #1f4263; }
.cm-pn .cm-av { grid-column: 1 / -1; min-height: 1.4em; margin: -6px 0 0; font: 700 16px/1.4 "Roboto Condensed", Arial, sans-serif; color: #12263a; }
.cm-sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
@media (max-width: 760px) {
  .cm { display: flex; flex-direction: column; align-items: stretch; gap: 20px; }
  .cm-tk { order: -1; position: sticky; top: calc(var(--ab-h, 0px) + var(--cm-t, 0px)); z-index: 5; margin-inline: 4px; transition: top .22s ease; }
  .detail:has(> .ix-w > .ix-nav.baja) .cm-tk { top: calc(var(--ab-h, 0px) + var(--cm-t, 0px) - var(--cm-ix, 0px)); }
  .cm-pa { padding: 16px 14px 24px; }
  .cm-ca { display: none; }
  .cm-li { min-height: 64px; max-height: 30svh; overflow-y: auto; overscroll-behavior: contain; padding: 4px 0; }
  .cm-pn .cm-li p { padding: 14px 0; }
  .cm-ln { font-size: 17px; }
  .cm-to { padding-top: 8px; }
  .cm-to b { font-size: 42px; }
}
@media (prefers-reduced-motion: reduce) { .cm * { transition-duration: .01s !important; animation: none !important; } }
"""

JS = r"""<script>
(() => {   // «La combinada, a mano»: se prepara al montar la ficha; nada más hasta que se toca
  const RED = matchMedia("(prefers-reduced-motion: reduce)").matches, OUT = "cubic-bezier(.23,1,.32,1)";
  const MEM = window.__cmMem || (window.__cmMem = new Map());   // lo puesto en cada partido mientras la página siga abierta
  const GRUPOS = [["Resultado", 0, 5], ["Goles", 5, 12], ["Goles de cada uno", 12, 16]];
  const SALE = [(i, j) => i > j, (i, j) => i === j, (i, j) => i < j, (i, j) => i >= j, (i, j) => i <= j, (i, j) => i && j, (i, j) => !i || !j,
    (i, j) => i + j > 1, (i, j) => i + j > 2, (i, j) => i + j > 3, (i, j) => i + j < 3, (i, j) => i + j < 4, i => i > 0, i => i > 1, (i, j) => j > 0, (i, j) => j > 1];
  const MASC = SALE.map(f => Array.from({length: 36}, (_, k) => !!f(Math.floor(k / 6), k % 6)));
  const cl = (x, a, b) => Math.min(b, Math.max(a, x));
  const fm = x => x >= 100 ? String(Math.round(x)) : x.toFixed(2).replace(".", ",");
  const muelle = (x, k, d) => ({x, v: 0, o: x, paso(dt) { if (RED) { const m = this.x !== this.o; this.x = this.o; this.v = 0; return m; }
    let n = Math.ceil(dt / .006); const h = dt / n; while (n--) { this.v += ((this.o - this.x) * k - this.v * d) * h; this.x += this.v * h; }
    if (Math.abs(this.o - this.x) < .0008 * Math.max(1, Math.abs(this.o)) && Math.abs(this.v) < .01 * Math.max(1, Math.abs(this.o) * .2)) { this.x = this.o; this.v = 0; return false; }
    return true; }});
  const motor = f => { let id = 0, u = 0; const b = n => { id = 0; const d = Math.min(.034, (n - (u || n - 16)) / 1000); u = n; if (f(d)) id = requestAnimationFrame(b); else u = 0; };
    return () => { if (!id) id = requestAnimationFrame(b); }; };
  const io = new IntersectionObserver(es => es.forEach(v => { if (v.isIntersecting) coloca(v.target); }));
  function coloca(q) {   // el boleto del móvil se queda justo debajo de las barras fijas de la ficha
    const d = q.closest(".detail"); if (!d || !window.LabResta) return;
    const ix = d.querySelector(":scope > .ix-w");
    q.style.setProperty("--cm-t", window.LabResta(d) + "px"); q.style.setProperty("--cm-ix", (ix ? ix.offsetHeight : 0) + "px");
  }
  function monta(q) {
    if (q._cm) return;
    const D = JSON.parse(q.querySelector(".tc-d").textContent), $ = s => q.querySelector(s);
    const gp = $(".cm-gp"), tk = $(".cm-tk"), pa = $(".cm-pa"), li = $(".cm-li"), tot = $(".cm-to b"), ve = $(".cm-ve"), av = $(".cm-av"), sr = $(".cm-sr");
    const [H, A] = D.n, [dH, dA] = D.de, mid = q.dataset.cm;
    const TXT = ["Gana " + H, "Empate", "Gana " + A, H + " o empate", A + " o empate", "Ambos marcan: Sí", "Ambos marcan: No",
      "Más de 1,5", "Más de 2,5", "Más de 3,5", "Menos de 2,5", "Menos de 3,5",
      "Goles " + dH + ": Más de 0,5", "Goles " + dH + ": Más de 1,5", "Goles " + dA + ": Más de 0,5", "Goles " + dA + ": Más de 1,5"];
    const cruce = L => MASC[0].map((_, k) => L.every(i => MASC[i][k]));
    const P = L => {   // probabilidad de que se cumplan todas: una sola, la de la tabla
      if (!L.length) return 1;
      const m = cruce(L); if (!m.some(Boolean)) return 0;
      if (L.length === 1) return D.p[L[0]];
      const sola = L.find(i => MASC[i].every((v, k) => v === m[k]));
      const s = sola !== undefined ? D.p[sola] : m.reduce((t, v, k) => v ? t + D.g[k] / 1e7 : t, 0);
      return Math.min(s, ...L.map(i => D.p[i]));
    };
    let EN = (MEM.get(mid) || []).slice(), aviso = 0, ar = null, tocada = -1e9;
    const B = [];
    for (const [t, a, b] of GRUPOS) {
      const s = document.createElement("section"), c = document.createElement("div"); s.innerHTML = "<h4>" + t + "</h4>"; s.append(c); gp.append(s);
      for (let i = a; i < b; i++) { const o = document.createElement("button"); o.type = "button"; o.className = "cm-ch"; o.dataset.i = i;
        o.append(document.createElement("span"), document.createElement("em")); o.firstChild.textContent = TXT[i]; c.append(o); B[i] = o; }
    }
    const n1 = muelle(0, 150, 24), gi = muelle(0, 60, 4.4);
    const va = motor(dt => { const a = n1.paso(dt), b = gi.paso(dt);
      tot.textContent = !EN.length && !n1.o ? "-" : EN.length === 1 && n1.x === n1.o ? D.q[EN[0]] : fm(Math.max(1, n1.x));
      pa.style.transform = gi.x ? "rotate(" + gi.x.toFixed(3) + "deg)" : ""; return a || b; });
    const cuota = L => L.length === 1 ? D.q[L[0]] : fm(1 / P(L));
    const estado = i => {   // cómo queda cada casilla con lo que ya hay
      if (EN.includes(i)) return "den";
      if (!EN.length) return "";
      const m = cruce(EN), z = cruce([...EN, i]);
      return !z.some(Boolean) ? "no" : z.every((v, k) => v === m[k]) ? "ya" : "";
    };
    function pon() {
      MEM.set(mid, EN.slice());
      B.forEach((o, i) => { const s = estado(i), fuera = s === "no" || s === "ya";
        o.classList.toggle("den", s === "den"); o.classList.toggle("no", fuera);
        o.setAttribute("aria-pressed", s === "den"); o.setAttribute("aria-disabled", fuera);
        o.lastChild.textContent = s === "den" ? "Quitar" : s === "no" ? "No va" : s === "ya" ? "Igual" : cuota([...EN, i]); });
      li.textContent = "";
      if (!EN.length) li.innerHTML = "<p>Suelta aquí tu primera apuesta</p>";
      const lineas = {};
      for (const i of EN) { const d = document.createElement("div"); d.className = "cm-ln";
        const s = document.createElement("span"), x = document.createElement("button"); s.textContent = TXT[i] + (i > 6 && i < 12 ? " goles" : ""); x.type = "button"; x.textContent = "×";
        x.setAttribute("aria-label", "Quitar " + TXT[i]); x.onclick = () => quita(i); d.append(s, x); li.append(d); lineas[i] = d; }
      const p = EN.length ? P(EN) : 0, c = Math.round(p * 100);
      ve.textContent = EN.length ? "Sale " + (c < 1 ? "menos de una" : c === 1 ? "una" : c) + " de cada 100 veces" : "";
      sr.textContent = EN.length ? "Cuota justa " + cuota(EN) + ". " + ve.textContent : "";
      n1.o = EN.length ? 1 / p : 0; va(); return lineas;
    }
    function quita(i) {
      const k = EN.indexOf(i), teclado = li.contains(document.activeElement) && document.activeElement.matches(":focus-visible");
      EN = EN.filter(x => x !== i); gi.v += RED ? 0 : 26; pon();
      if (teclado) { const x = li.querySelectorAll("button"); (x[Math.min(k, x.length - 1)] || B[i]).focus({preventScroll: true}); }
    }
    const dice = t => { av.textContent = t; clearTimeout(aviso); aviso = setTimeout(() => { av.textContent = ""; }, 3200); };
    function mete(i, x, soltada) {
      if (EN.includes(i)) { quita(i); return; }
      const s = estado(i), o = B[i];
      if (s) { o.classList.remove("ni"); void o.offsetWidth; o.classList.add("ni");
        dice(s === "no" ? "«" + TXT[i] + "» no puede salir a la vez que lo que ya llevas." : "«" + TXT[i] + "» ya va dentro: no cambia la cuota."); return; }
      const r = o.getBoundingClientRect(); av.textContent = ""; EN.push(i);
      const ln = pon()[i];
      if (RED) return;
      const t = pa.getBoundingClientRect(); gi.v += cl(((x === undefined ? t.left + t.width * .7 : x) - (t.left + t.width / 2)) / t.width * -90, -45, 45) || 20; va();
      if (li.scrollHeight > li.clientHeight) li.scrollTop = li.scrollHeight;
      if (!soltada) { const d = ln.getBoundingClientRect(); ln.animate([{transform: "translate(" + (r.left - d.left) + "px," + (r.top - d.top) + "px)", opacity: .4}, {transform: "none", opacity: 1}], {duration: 340, easing: OUT}); }
    }
    // arrastrar: la casilla va con el dedo (en vertical, con el dedo, manda la página); un toque también vale
    const mueve = ev => {
      if (!ar || ev.pointerId !== ar.id) return;
      const dx = ev.clientX - ar.x0, dy = ev.clientY - ar.y0;
      if (!ar.v) {
        if (Math.hypot(dx, dy) < 8) return;
        if (estado(ar.i)) { suelta(); return; }
        ar.v = ar.o.cloneNode(true); ar.v.classList.add("cm-vo"); ar.v.setAttribute("aria-hidden", "true");
        ar.v.style.width = ar.r.width + "px"; ar.v.style.height = ar.r.height + "px"; document.body.append(ar.v); ar.o.style.opacity = 0;
      }
      ar.v.style.transform = "translate(" + (ar.r.left + dx) + "px," + (ar.r.top + dy) + "px)" + (RED ? "" : " rotate(" + cl(dx * .02, -5, 5) + "deg) scale(1.05)");
      const t = tk.getBoundingClientRect();
      ar.d = ev.clientX > t.left - 30 && ev.clientX < t.right + 30 && ev.clientY > t.top - 20 && ev.clientY < t.bottom + 60;
      tk.classList.toggle("so", ar.d); ar.x = ev.clientX;
    };
    const suelta = () => { removeEventListener("pointermove", mueve); removeEventListener("pointerup", fin); removeEventListener("pointercancel", fin); removeEventListener("keydown", esc); ar = null; tk.classList.remove("so"); };
    const vuelve = a => {
      a.o.style.opacity = 0;
      const an = a.v.animate([{}, {transform: "translate(" + a.r.left + "px," + a.r.top + "px)"}], {duration: RED ? 1 : 260, easing: OUT, fill: "forwards"});
      an.onfinish = () => { a.v.remove(); a.o.style.opacity = ""; };
    };
    const fin = ev => {
      if (!ar || ev.pointerId !== ar.id) return;
      const a = ar; suelta(); if (!a.v) return;
      tocada = performance.now(); a.o.style.opacity = "";
      if (a.d && ev.type === "pointerup") { mete(a.i, a.x, true); a.v.remove(); } else vuelve(a);
    };
    const esc = ev => { if (ev.key !== "Escape" || !ar) return; const a = ar; suelta(); if (a.v) { tocada = performance.now(); vuelve(a); } };
    gp.addEventListener("pointerdown", ev => {
      const o = ev.target.closest(".cm-ch"); if (!o || ev.button || ar) return;
      ar = {o, i: +o.dataset.i, x0: ev.clientX, y0: ev.clientY, r: o.getBoundingClientRect(), id: ev.pointerId};
      addEventListener("pointermove", mueve); addEventListener("pointerup", fin); addEventListener("pointercancel", fin); addEventListener("keydown", esc);
    });
    gp.addEventListener("click", ev => { const o = ev.target.closest(".cm-ch"); if (!o || performance.now() - tocada < 350) return; coloca(q); mete(+o.dataset.i); });
    pon();
    q._cm = {P, mete, en: () => EN.slice(), txt: TXT, quita, datos: D, estado};
    q.closest(".cm-pn").hidden = false;
    io.observe(q);
  }
  const prepara = root => root.querySelectorAll(".cm[data-cm]").forEach(q => { try { monta(q); } catch (err) { console.error(err); } });
  addEventListener("resize", () => document.querySelectorAll(".cm[data-cm]").forEach(q => { if (q.offsetParent) coloca(q); }), {passive: true});
  prepara(document); (window.__secIni = window.__secIni || []).push(prepara);
})();
</script>
"""
