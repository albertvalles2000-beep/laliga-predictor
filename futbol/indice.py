"""Índice de apartados en las fichas (21/12/2026, pedido suyo: «el índice, tipo lo que tenemos en Estadísticas, para
poder ir directo a cada cosa, en todo lo que tenga subapartados»).

Una fila azul marino fija, con el mismo aspecto que el menú de apartados de la ficha de jugador y el índice de
Estadísticas (barra fija con el apartado que se lee marcado en ámbar), en:
  · la ficha de equipo (todos sus bloques, en orden);
  · la ficha del partido, sin jugar y jugado: una fila por pestaña, justo debajo de la fila de pestañas, que se queda
    fija con ella al bajar y cambia al cambiar de pestaña. No sale con menos de tres bloques (Clasificación). La ficha de Liga F, sin pestañas, lo lleva con cuatro o más.

Las fichas se montan al abrirlas (<template data-sec>), así que el índice se monta en el navegador, a partir de los
bloques que de verdad hay en pantalla (solo enlaces a bloques que existen), cada vez que se abre una ficha o se cambia de
pestaña. Un único oyente de desplazamiento atiende solo a la ficha que está abierta: al salir de ella no queda nada
enganchado. No va en las fichas de entrenador ni de árbitro (son cortas)."""
from __future__ import annotations

CSS = """
/* índice de apartados de las fichas de equipo y de partido (21/12/2026): como el menú de la ficha de jugador, más fino */
.ix-w { min-width: 0; max-width: 100%; box-sizing: border-box; position: sticky; top: calc(var(--ab-h, 0px) + var(--ix-t, 0px)); z-index: 14; margin: 0; background: #1b3550; box-shadow: 0 10px 18px -14px rgba(8,18,30,.7); transition: transform .22s ease; }
.ix-nav { display: flex; overflow-x: auto; scrollbar-width: none; margin: 0; }
.detail > .fnav + .ix-w { margin-top: -14px; }
.ix-nav::-webkit-scrollbar { display: none; }
.ix-nav button { position: relative; flex: none; display: flex; align-items: center; min-height: 40px; padding: 0 14px; border: 0; background: none; cursor: pointer; white-space: nowrap;
  font: 700 12px var(--display); letter-spacing: .12em; text-transform: uppercase; color: #b3c1d0; transition: color .15s, background-color .15s; }
.ix-nav button::after { content: ""; position: absolute; left: 14px; right: 14px; bottom: 6px; height: 3px; background: #f0b23e; transform: skewX(-24deg) scaleX(0); transition: transform .2s; }
.ix-nav button:hover { color: #fff; background: rgba(255,255,255,.06); }
.ix-nav button.on { color: #fff; } .ix-nav button.on::after { transform: skewX(-24deg) scaleX(1); }
.ix-nav button:focus-visible { outline: 2px solid #f0b23e; outline-offset: -2px; }
.ax > .ix-w { margin-top: -6px; }
@media (min-width: 961px) {   /* los bloques que solo son una frase y un botón, en dos columnas; el que se abre, a todo el ancho */
  .detail > .ax:has(> .axc-m) { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .detail > .ax:has(> .axc-m) > * { grid-column: 1 / -1; }
  .detail > .ax > .axc-m:not(:has(details[open])) { grid-column: auto; }
}
@media (max-width: 760px) {
  .ix-w { margin-inline: -16px; width: calc(100% + 32px); max-width: none; } .ix-nav { padding-inline: 4px; }
  .ix-nav button { min-height: 44px; padding: 0 12px; letter-spacing: .08em; } .ix-nav button::after { left: 12px; right: 12px; }
  .ix-w:has(> .ix-nav.baja) { transform: translateY(-100%); box-shadow: none; }   /* al bajar se esconde tras la barra de pestañas (no tapa el texto); al subir vuelve */
}
.ix-nav.mas { -webkit-mask-image: linear-gradient(90deg, #000 calc(100% - 36px), transparent); mask-image: linear-gradient(90deg, #000 calc(100% - 36px), transparent); }
.ix-nav.mas-i { -webkit-mask-image: linear-gradient(270deg, #000 calc(100% - 36px), transparent); mask-image: linear-gradient(270deg, #000 calc(100% - 36px), transparent); }
.ix-nav.mas.mas-i { -webkit-mask-image: linear-gradient(90deg, transparent, #000 36px, #000 calc(100% - 36px), transparent); mask-image: linear-gradient(90deg, transparent, #000 36px, #000 calc(100% - 36px), transparent); }
@media (prefers-reduced-motion: reduce) { .ix-w, .ix-nav button, .ix-nav button::after { transition: none; } }
"""

JS = r"""<script>(() => {   // índice de apartados de las fichas de equipo y de partido (21/12/2026)
  if (window.LabIx) return;
  const quieto = matchMedia("(prefers-reduced-motion: reduce)");
  const CORTO = {
    "El equipo en 30 segundos": "En 30 segundos", "El partido en 30 segundos": "En 30 segundos", "Sus partidos": "Partidos", "La plantilla": "Plantilla", "Fichajes de invierno": "Fichajes",
    "Lo que le queda": "Lo que le queda", "Por dónde ataca": "Por dónde ataca", "Cuándo marca y cuándo encaja": "Cuándo marca",
    "Contra los de arriba y los de abajo": "Contra arriba y abajo", "Momentos de la temporada": "Momentos", "Sus entrenadores": "Entrenadores",
    "En la prensa esta semana": "Prensa", "En la prensa esa semana": "Prensa", "En la prensa": "Prensa",
    "Nuestra recomendación": "Recomendación", "Claves en números": "Claves", "Once probable": "Once probable", "El duelo": "Duelo",
    "Dónde puede fallar": "Dónde puede fallar", "Lo que esperamos": "Lo que esperamos", "Cómo juega cada uno": "Cómo juegan", "Los onces": "Onces",
    "Combinadas del partido, de menos a más riesgo": "Combinadas", "Todos los mercados": "Mercados", "Cifras previstas": "Cifras previstas",
    "La línea del partido": "Línea del partido", "El partido en cifras": "En cifras", "Lo previsto y lo que pasó": "Lo que pasó",
    "Cómo llegaban": "Cómo llegaban", "Mapa de tiros": "Mapa de tiros", "De dónde son": "De dónde son", "A estas alturas": "A estas alturas"
  };
  const corto = t => { t = t.replace(/\s+/g, " ").trim(); return CORTO[t] || (t.length > 22 ? t.split(" ").slice(0, 3).join(" ") : t); };
  const esc = s => s.replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const abh = () => parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--ab-h")) || 0;
  const visible = el => el.getClientRects().length > 0;
  const esEquipo = d => d.classList.contains("team") && !d.classList.contains("coach") && !!d.querySelector(":scope > .ax");
  // la ficha del partido lleva pestañas (Primera y Segunda) o, sin ellas (Liga F), todo en una sola página bajo la cabecera
  const esPartido = d => !d.classList.contains("team") && !!(d.querySelector(":scope > .fnav") || (d.querySelector(":scope > .fh") && d.querySelector(":scope > .ax")));

  // los bloques con título de lo que se ve ahora: [texto del título, elemento al que se baja]
  const bloques = d => {
    let hs;
    if (esEquipo(d)) hs = [...d.querySelectorAll(":scope > .ax > .axc > .axc-h h3")];
    else {
      const tab = d.querySelector(":scope > .fnav") ? d.querySelector(":scope > .ftab:not([hidden])") : d.querySelector(":scope > .ax"); if (!tab) return [];
      hs = [...tab.querySelectorAll("h3")].filter(h => !h.closest(".lc-col, .clasif, .ix-nav"));
    }
    const vistos = new Set(), out = [];
    hs.forEach(h => {
      const t = h.textContent.replace(/\s+/g, " ").trim(); if (!t) return;
      const el = h.closest(".axc, .panel") || h; if (vistos.has(el) || !visible(el)) return;
      if (out.some(x => x[1].contains(el))) return;      // un título dentro de un bloque ya contado («Once inicial» en «Los onces»)
      vistos.add(el); out.push([t, el]);
    });
    return out;
  };

  const marca = (nav, i) => {
    if (nav._act === i) return; nav._act = i;
    [...nav.children].forEach((b, k) => { b.classList.toggle("on", k === i); if (k === i) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current"); });
    const b = nav.children[i]; if (b && nav.scrollWidth > nav.clientWidth) nav.scrollTo({left: b.offsetLeft - (nav.clientWidth - b.offsetWidth) / 2, behavior: quieto.matches ? "auto" : "smooth"});
  };
  const borde = nav => { nav.classList.toggle("mas", nav.scrollLeft + nav.clientWidth < nav.scrollWidth - 4); nav.classList.toggle("mas-i", nav.scrollLeft > 4);
    const w = nav.parentNode; if (w && w._flAct) w._flAct(); };   // las flechas de ordenador (flechas.py)
  const desplazado = d => { const f = d.querySelector(":scope > .fnav"); return abh() + (f ? f.offsetHeight : 0); };   // lo que tapan las barras fijas, sin el índice

  const cual = (nav, s) => {   // solo lee: el apartado que toca marcar, o -1
    const bl = nav._bl || []; if (!bl.length || !nav.isConnected) return -1;
    const base = nav.getBoundingClientRect().bottom + 24; let k = 0;
    let kt = -1e9; bl.forEach((x, i) => { const t = x[1].getBoundingClientRect().top; if (t <= base && t > kt + 4) { k = i; kt = t; } });   // a dos columnas, el de la izquierda al empatar (21/12/2026)
    const fin = s ? s.vh + s.y >= s.alto - 4 : innerHeight + scrollY >= document.documentElement.scrollHeight - 4;
    return fin ? bl.length - 1 : k;
  };
  const calcula = nav => { const k = cual(nav); if (k >= 0) marca(nav, k); };

  // monta (o actualiza) el índice de una ficha abierta
  const monta = d => {
    if (!d || d.hidden) return;
    const eq = esEquipo(d), pa = !eq && esPartido(d); if (!eq && !pa) return;
    const bl = bloques(d), nav0 = d.querySelector(".ix-nav");
    if (bl.length < (eq || d.querySelector(":scope > .fnav") ? 3 : 4)) { if (nav0) (nav0.parentNode.classList.contains("ix-w") ? nav0.parentNode : nav0).remove(); return; }
    let nav = nav0;
    if (!nav) {
      nav = document.createElement("nav"); nav.className = "ix-nav"; nav.setAttribute("aria-label", "Apartados de la ficha");
      nav.addEventListener("scroll", () => borde(nav), {passive: true});
      nav.addEventListener("click", ev => {
        const b = ev.target.closest("button"); if (!b) return; const x = (nav._bl || [])[+b.dataset.i]; if (!x) return;
        const y = scrollY + x[1].getBoundingClientRect().top - desplazado(d) - nav.offsetHeight - 10;
        marca(nav, +b.dataset.i); nav._bloq = 1; clearTimeout(nav._t); nav._t = setTimeout(() => { nav._bloq = 0; calcula(nav); }, quieto.matches ? 80 : 1100);
        nav.classList.remove("baja");
        scrollTo({top: Math.max(0, y), behavior: quieto.matches ? "auto" : "smooth"});
      });
      const hd = eq ? d.querySelector(":scope > .ax > header, :scope > .ax > :first-child") : (d.querySelector(":scope > .fnav") || d.querySelector(":scope > .fh"));
      if (!hd) return;
      const w = document.createElement("div"); w.className = "ix-w"; w.appendChild(nav); hd.insertAdjacentElement("afterend", w);   // el envoltorio es el que se queda fijo y lleva las flechas
      if (window.LabFl) { window.LabFl.fila(nav, w); w._flAct = () => window.LabFl.act(w, nav); }
    }
    const sig = bl.map(x => x[0]).join("|");
    nav._bl = bl;
    if (nav._sig !== sig) {
      nav._sig = sig; nav._act = -1;
      nav.innerHTML = bl.map((x, i) => `<button type="button" data-i="${i}">${esc(corto(x[0]))}</button>`).join("");
    }
    if (pa) { const f = d.querySelector(":scope > .fnav"); nav.parentNode.style.setProperty("--ix-t", (f ? f.offsetHeight : 0) + "px"); }
    borde(nav); calcula(nav);
  };

  // equipo y jugador: marca de dos en dos los bloques seguidos que solo son una frase y un botón (el suelto queda entero)
  const pares = d => {
    const ax = d.querySelector(":scope > .ax"); if (!ax || !(esEquipo(d) || d.id === "jugador-ver")) return;
    const corto_ = x => x.matches("section.axc") && !!x.querySelector(":scope > details.pl-dd") && [...x.children].every(c => c.matches("header, p, details.pl-dd"));
    let run = [];
    const cierra = () => { run.forEach((x, i) => x.classList.toggle("axc-m", i < run.length - run.length % 2)); run = []; };
    [...ax.children].filter(visible).forEach(x => { if (corto_(x)) run.push(x); else { cierra(); x.classList.remove("axc-m"); } });
    cierra();
  };

  const fichas = document.getElementsByClassName("detail");   // colección viva: no se recorre la página en cada paso
  const abiertas = () => { const r = []; for (const d of fichas) if (!d.hidden) r.push(d); return r; };
  const refresca = () => abiertas().forEach(d => { pares(d); monta(d); });
  const luego = (...ms) => ms.forEach(t => setTimeout(refresca, t));

  // al abrir una ficha (también al volver a una ya abierta) y al cambiar de pestaña
  addEventListener("hashchange", () => luego(60, 400, 1400));
  document.addEventListener("click", ev => { if (ev.target.closest(".fnav button, .go-tab, a[data-ft-go], .hs-go")) luego(40, 350, 1200); });
  addEventListener("resize", () => luego(80));
  (window.__secIni = window.__secIni || []).push(() => luego(80, 500));   // fichas que se montan al abrirlas
  luego(300, 1200);

  // en el cuadro común de LabScroll (tema.py): solo atiende a la ficha abierta, así al salir de ella no queda nada enganchado
  let y0 = scrollY;
  (window.__labSc = window.__labSc || []).push({
    lee: s => abiertas().map(d => d.querySelector(".ix-nav")).filter(Boolean).map(nav => [nav, nav._bloq ? -1 : cual(nav, s)]),
    pinta: (l, s) => {
      const y = s.y, baja = y > y0 && y > 120, sube = y < y0 - 4; if (Math.abs(y - y0) >= 4) y0 = y;
      l.forEach(([nav, k]) => {
        if (k >= 0) marca(nav, k);
        let esc = nav.classList.contains("baja");
        if (!s.movil || sube) esc = false; else if (baja && !nav._bloq) esc = true;
        if (esc !== nav.classList.contains("baja")) nav.classList.toggle("baja", esc);
      });
    }});
  addEventListener("scrollend", () => abiertas().forEach(d => { const n = d.querySelector(".ix-nav"); if (n && n._bloq) { clearTimeout(n._t); n._bloq = 0; calcula(n); } }), {passive: true});
  window.LabIx = {monta, refresca};
})();</script>"""
