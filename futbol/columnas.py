"""Jornada en ordenador, sin huecos (23/12/2026: «sigue habiendo huecos libres que quedan mal»): las dos columnas acaban a la par.

El script elige cuántos bloques del lateral (Pichichi, Asistencias, Rachas) caben junto a los partidos de la jornada que se ve y baja
el resto a una fila a todo el ancho; en las jugadas, «Así fue la jornada» y los árbitros van también a todo el ancho, por debajo
de las dos columnas. En el móvil y sin JavaScript no cambia nada. Vale para Primera, Segunda y Liga F."""

CSS = """
@media (min-width: 961px) {
  .jgrid { row-gap: 14px; } .jside { grid-template-columns: minmax(0, 1fr); }
  .jside .stand td, .jside .stand th { padding-left: 7px; padding-right: 7px; }   /* la tabla se salía 5 px de su columna */
  .jgrid.cq .stand tbody td { padding-top: calc(5px + var(--aire, 0px)); padding-bottom: calc(5px + var(--aire, 0px)); }
  .jgrid.cq .jdays .fx { min-height: calc(50px + 2 * var(--aire, 0px)); }
  .jgrid.cq .jd > :is(.j5, .j5b, .jx-arb) { width: calc(100% + 324px); }
  .jgrid.cq .j5-pt .np-cs { grid-template-columns: repeat(5, minmax(0, 1fr)); } .jgrid.cq .j5-pt .np-cs:has(> :nth-child(11)) { grid-template-columns: repeat(6, minmax(0, 1fr)); }
  .jbajo { grid-column: 1 / -1; display: grid; gap: 14px 24px; }
  .jbajo[data-n="2"] { grid-template-columns: minmax(0, 1fr) minmax(0, 2fr); } .jbajo[data-n="3"] { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) minmax(0, 2fr); }
  .jbajo .rcs { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); grid-template-rows: auto; align-content: start; } .jbajo .rcs > h4 { grid-column: 1 / -1; }
  .jbajo[data-n="1"] .rcs { display: flex; flex-wrap: wrap; align-items: stretch; } .jbajo[data-n="1"] .rcs > h4 { flex: 0 0 100%; } .jbajo[data-n="1"] .rcs > .rc { flex: 1 1 0; min-width: 0; }
  .jbajo[data-n="1"] .rc-c i { width: 5px; }   /* con cuatro columnas, que quepa el nombre entero */
  .jbajo .rcs .rc { border-bottom: 0; }
}
.jbajo:empty { display: none; }
"""

JS = r"""(() => {   /* Jornada en ordenador, sin huecos (23/12/2026): las dos columnas acaban a la par */
  const g = document.querySelector(".jgrid"), m = g && g.querySelector(":scope > .jmain"), a = g && g.querySelector(":scope > .jside");
  if (!m || !a || !window.ResizeObserver) return;
  const mq = matchMedia("(min-width: 961px)"), B = [...a.querySelectorAll(":scope > .ldr")], ANCHO = ".j5, .j5b, .jx-arb";
  const bajo = document.createElement("div"); bajo.className = "jbajo"; g.append(bajo);
  let ult = null, pid = 0;
  const alto = e => e.offsetHeight, jd = () => [...m.querySelectorAll(".jd")].find(x => x.offsetHeight > 0) || null;
  let ult2 = null, visto = null;
  const reparte = x => {
    const T = [...a.querySelectorAll(".stand tbody tr")], d = jd(), F = d ? [...d.querySelectorAll(".jdays .fx")] : [];
    const n = x > 0 ? T.length : F.length, u = n ? Math.abs(x) / n : 0;
    a.style.setProperty("--aire", (x > 0 ? u / 2 : 0) + "px"); m.style.setProperty("--aire", (x < 0 ? u / 2 : 0) + "px");
  };
  const cuadra = () => {
    pid = 0; const d = jd();
    if (!mq.matches) { if (ult) { B.forEach(b => a.insertBefore(b, fin)); g.classList.remove("cq"); reparte(0); ult2 = null; g.querySelectorAll("[data-cq]").forEach(e => { e.style.marginTop = ""; delete e.dataset.cq; }); ult = null; } return; }
    if (!d) return;
    if (visto !== d) { visto = d; [350, 1100].forEach(t => setTimeout(() => { if (jd() === d) otra(); }, t)); }   // se repasa cuando la jornada ya está quieta
    const H = [...d.children].filter(e => e.offsetHeight > 0), w = H.find(e => e.matches(ANCHO)), arr = m.getBoundingClientRect().top;
    if (w && w.dataset.cq) { w.style.marginTop = ""; }
    if (ult !== d) reparte(0);
    const est = H.filter(e => !e.matches(ANCHO)), izq = est.length ? est[est.length - 1].getBoundingClientRect().bottom - arr : 0;
    if (ult !== d) {
      ult = d; g.classList.add("cq"); B.forEach(b => a.insertBefore(b, fin));
      const base = B.length ? B[0].offsetTop - a.offsetTop - 14 : alto(a); let k = 0, mejor = 1e9, r = base;
      for (let i = 0; i <= B.length; i++) { if (i) r += 14 + alto(B[i - 1]); const x = Math.abs(izq - r); if (x < mejor) { mejor = x; k = i; } }
      bajo.append(...B.slice(k)); bajo.dataset.n = B.length - k;
    }
    if (ult2 !== d) { ult2 = d;   // lo que falta para acabar a la par se reparte entre las filas de la columna corta
      const v = [...a.children].filter(e => e.offsetHeight), fd = v.length ? v[v.length - 1].getBoundingClientRect().bottom - arr : izq; if (Math.abs(izq - fd) <= 220) reparte(izq - fd); }
    if (w) { const der = a.lastElementChild ? Math.max(...[...a.children].map(e => e.offsetHeight ? e.getBoundingClientRect().bottom - arr : 0)) : 0, y = w.getBoundingClientRect().top - arr;
      if (y < der + 14) { w.dataset.cq = 1; w.style.marginTop = (parseFloat(getComputedStyle(w).marginTop) || 0) + der + 14 - y + "px"; } }
  };
  const fin = B.length ? B[B.length - 1].nextSibling : null;
  const pide = () => { if (!pid) pid = requestAnimationFrame(cuadra); };
  const otra = () => { if (mq.matches) { ult = ult2 = null; pide(); } };      // al llegar las letras o cambiar el ancho
  const ro = new ResizeObserver(pide); ro.observe(m); ro.observe(a); mq.addEventListener("change", () => { if (mq.matches) ult = ult2 = null; pide(); }); cuadra();
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(otra);
  let W = innerWidth, tm = 0; addEventListener("resize", () => { if (innerWidth !== W) { W = innerWidth; clearTimeout(tm); tm = setTimeout(otra, 150); } });
})();"""
