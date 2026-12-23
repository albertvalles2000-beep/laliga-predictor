"""Filas con desplazamiento horizontal (revisión del 21/12/2026): nada se queda cortado a media frase sin avisar.

Cada fila que no cabe lleva un degradado en el borde por donde sigue y, en ordenador, dos flechas como las de las
historias (círculo azul marino con la punta ámbar) que la mueven. En el móvil se desliza con el dedo, solo con el degradado.
`window.LabFl.fila(fila, envoltorio?)` monta una fila; el índice de apartados (indice.py) la usa con su propio envoltorio.
Las filas de `FILAS` se montan solas al abrir una ficha o cambiar de pestaña."""
from __future__ import annotations

CSS = """
/* filas con desplazamiento horizontal: degradado en el borde y flechas en ordenador (21/12/2026) */
.fl-w:not(.ix-w) { position: relative; }
.flx-r.fl-mas-d { -webkit-mask-image: linear-gradient(90deg, #000 calc(100% - 44px), transparent); mask-image: linear-gradient(90deg, #000 calc(100% - 44px), transparent); }
.flx-r.fl-mas-i { -webkit-mask-image: linear-gradient(270deg, #000 calc(100% - 44px), transparent); mask-image: linear-gradient(270deg, #000 calc(100% - 44px), transparent); }
.flx-r.fl-mas-d.fl-mas-i { -webkit-mask-image: linear-gradient(90deg, transparent, #000 44px, #000 calc(100% - 44px), transparent); mask-image: linear-gradient(90deg, transparent, #000 44px, #000 calc(100% - 44px), transparent); }
.fl-b { position: absolute; z-index: 6; top: 50%; width: 38px; height: 38px; margin-top: -19px; display: none; place-items: center; padding: 0; cursor: pointer;
  border-radius: 50%; border: 1px solid rgba(240,178,62,.75); background: rgba(18,38,58,.94); box-shadow: 0 6px 16px -6px rgba(8,18,30,.7); transition: transform .15s, background-color .15s; }
.fl-b svg { width: 18px; height: 18px; fill: none; stroke: #f0b23e; stroke-width: 2.6; stroke-linecap: square; }
.fl-b[data-d="-1"] { left: 4px; } .fl-b[data-d="1"] { right: 4px; }
.fl-b:hover { background: #1b3550; transform: scale(1.08); } .fl-b:focus-visible { outline: 2px solid #f0b23e; outline-offset: 2px; }
@media (hover: hover) and (min-width: 761px) {
  .fl-w.fl-i > .fl-b[data-d="-1"], .fl-w.fl-d > .fl-b[data-d="1"] { display: grid; }
}
.ix-w .fl-b { width: 30px; height: 30px; margin-top: -15px; } .ix-w .fl-b svg { width: 15px; height: 15px; }
@media (prefers-reduced-motion: reduce) { .fl-b { transition: none; } }
"""

JS = r"""<script>(() => {   // filas con desplazamiento horizontal: degradado en el borde y flechas en ordenador (21/12/2026)
  if (window.LabFl) return;
  const FILAS = ".j5-s";
  const quieto = matchMedia("(prefers-reduced-motion: reduce)");
  const SVG = d => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d === -1 ? "M15 5l-7 7 7 7" : "M9 5l7 7-7 7"}"/></svg>`;
  const lee = r => [r.scrollLeft > 4, r.scrollLeft + r.clientWidth < r.scrollWidth - 4];
  const act = (w, r, m) => {
    const [i, d] = m || lee(r);
    w.classList.toggle("fl-i", i); w.classList.toggle("fl-d", d); r.classList.toggle("fl-mas-i", i); r.classList.toggle("fl-mas-d", d);
  };
  // todas las filas que toca repasar se miden juntas y se pintan juntas, una vez por fotograma (23/12/2026)
  const cola = new Map(); let pid = 0;
  const pide = (w, r) => { cola.set(r, w); if (!pid) pid = requestAnimationFrame(() => {
    pid = 0; const L = [...cola].map(([r, w]) => [w, r, lee(r)]); cola.clear(); L.forEach(x => act(...x)); }); };
  const fila = (r, w) => {
    if (!r || r._fl) return; r._fl = 1; r.classList.add("flx-r");
    if (!w) { w = document.createElement("div"); w.className = "fl-w"; r.parentNode.insertBefore(w, r); w.appendChild(r); }
    else w.classList.add("fl-w");
    [-1, 1].forEach(d => {
      const b = document.createElement("button"); b.type = "button"; b.className = "fl-b"; b.dataset.d = d;
      b.setAttribute("aria-label", d < 0 ? "Ver lo anterior" : "Ver lo siguiente"); b.innerHTML = SVG(d);
      b.addEventListener("click", () => r.scrollBy({left: d * Math.max(160, r.clientWidth * .8), behavior: quieto.matches ? "auto" : "smooth"}));
      w.appendChild(b);
    });
    const f = () => pide(w, r);
    r.addEventListener("scroll", f, {passive: true});
    if (window.ResizeObserver) new ResizeObserver(f).observe(r); else addEventListener("resize", f);
    f(); return w;
  };
  const busca = (raiz) => (raiz || document).querySelectorAll(FILAS).forEach(r => fila(r));
  window.LabFl = {fila, busca, act};
  (window.__secIni = window.__secIni || []).push(sec => busca(sec));
  document.addEventListener("click", () => setTimeout(() => busca(), 200));
  addEventListener("hashchange", () => setTimeout(() => busca(), 200));
  document.addEventListener("DOMContentLoaded", () => busca()); setTimeout(() => busca(), 600);
})();</script>"""
