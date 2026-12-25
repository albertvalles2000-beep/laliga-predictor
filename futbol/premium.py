"""Cuatro bocetos aprobados (25/12/2026), portados de «Ideas premium». Los incluye `tema.aplicar`:

  7. «Los resultados se apilan»: las crónicas de la Portada se apilan al bajar;
  8. «El texto se enciende al leer»: el arranque de «El partido en 30 segundos» y la frase destacada de previas y crónicas;
  9. «Las historias en un cubo»: la previa y la jornada en historias (el gancho está en fichas_extra.historias);
  11. «El telón entre ligas»: al cambiar de página desde la barra y los accesos de la Portada (también en la Quiniela).

Solo se mueven `transform` y `opacity` (el telón, además, su corte con `clip-path`). Todo se puede interrumpir y con
prefers-reduced-motion no se mueve nada."""
from __future__ import annotations

import re

# ---------- 11 · el telón (va en todas las páginas, también en la Quiniela)
CSS_TELON = """
.pr-tel { position: fixed; inset: 0; z-index: 2000; overflow: hidden; pointer-events: none; }
.pr-tel i { position: absolute; inset: -2% -45%; background: #f0b23e; clip-path: polygon(22% 0, 100% 0, 78% 100%, 0 100%); }
.pr-tel i + i { background: #12263a; }
"""

# justo detrás de la hoja de estilos: si se viene del telón (mismo origen), la página nace con él cerrado y lo levanta
JS_TELON = r"""<script>(() => {   // el telón entre ligas: ver futbol/premium.py
  const QUIETO = matchMedia('(prefers-reduced-motion: reduce)'), CURVA = 'cubic-bezier(.7,0,.25,1)';
  let T = null, tm = 0, sube = false;
  const quita = () => { clearTimeout(tm); document.querySelectorAll('.pr-tel').forEach(x => x.remove()); T = null; sube = false; };
  function pon(d) {
    quita(); const t = T = document.createElement('div'); t.className = 'pr-tel'; t.setAttribute('aria-hidden', 'true'); t.dataset.d = d;
    t.innerHTML = '<i></i><i></i>'; document.documentElement.appendChild(t); return t;
  }
  function cierra(d) {
    [...pon(d).children].forEach((e, i) => e.animate([{ transform: 'translateX(' + d * 112 + '%)' }, { transform: 'none' }],
      { duration: 210, delay: i * 50, easing: CURVA, fill: 'backwards' }));
  }
  function levanta() {   // sale por el otro lado, desde donde esté
    const t = T; if (!t || sube) return; sube = true; clearTimeout(tm); const d = +t.dataset.d;
    const a = [...t.children].map((e, i) => {
      const de = getComputedStyle(e).transform, fin = 'translateX(' + -d * 112 + '%)';
      e.getAnimations().forEach(x => x.cancel()); e.style.transform = fin;
      return e.animate([{ transform: de }, { transform: fin }], { duration: 340, delay: (1 - i) * 60, easing: CURVA, fill: 'backwards' });
    });
    a[0].onfinish = () => { if (T === t) quita(); };
    tm = setTimeout(() => { if (T === t) quita(); }, 600);
  }
  try {   // se viene del telón de otra página de la web
    const v = JSON.parse(sessionStorage.getItem('pr-telon') || 'null'); sessionStorage.removeItem('pr-telon');
    if (v && Date.now() - v.t < 4000 && !QUIETO.matches) {
      pon(v.d);
      const ya = () => requestAnimationFrame(() => requestAnimationFrame(levanta));
      if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ya, { once: true }); else ya();
      tm = setTimeout(levanta, 900);
    }
  } catch (e) {}
  const ORDEN = ['inicio', 'primera', 'segunda', 'liga f', 'quiniela'];
  const sitio = a => { if (a.matches('.brand')) return 0; const b = a.querySelector('b'); return ORDEN.indexOf((b || a).textContent.trim().toLowerCase()); };
  addEventListener('click', ev => {
    const a = ev.target.closest && ev.target.closest('.lg-switch a[href], a.brand[href], a.pf-lg[href]');
    if (!a || a.dataset.prYa || ev.defaultPrevented || ev.button || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey || QUIETO.matches) return;
    if (a.target !== '_top' || a.getAttribute('href').charAt(0) === '#') return;
    const yo = document.querySelector('.lg-switch .lg-on'), de = yo ? ORDEN.indexOf(yo.textContent.trim().toLowerCase()) : 0;
    const d = sitio(a) >= de ? 1 : -1, mismo = a.origin === location.origin && a.origin !== 'null';
    cierra(d);
    if (!mismo) { tm = setTimeout(levanta, 900); return; }   // en claude.ai se navega como siempre, mientras el telón se cierra
    ev.preventDefault();
    try { sessionStorage.setItem('pr-telon', JSON.stringify({ t: Date.now(), d })); } catch (e) {}
    tm = setTimeout(() => { a.dataset.prYa = 1; a.click(); delete a.dataset.prYa; tm = setTimeout(levanta, 900); }, 260);
  });
  // se puede interrumpir: un toque o Escape lo levantan
  addEventListener('pointerdown', levanta, { capture: true, passive: true });
  addEventListener('keydown', ev => { if (ev.key === 'Escape') levanta(); }, true);
  addEventListener('pageshow', ev => { if (ev.persisted) { quita(); try { sessionStorage.removeItem('pr-telon'); } catch (e) {} } });
})();</script>"""

CSS_PREMIUM = """
/* 7 · los resultados se apilan */
.pr-mazo { position: relative; margin: 0 auto; max-width: 1000px; }
.pr-mesa { position: sticky; clip-path: inset(-30px -20px 0 -20px); }
.pr-k { position: absolute; left: 0; right: 0; top: 0; transform-origin: 50% 0; box-shadow: 0 -14px 34px -18px rgba(10,24,38,.7); }
.pr-k > .kr { height: var(--pr-h, auto); box-sizing: border-box; }
.pr-k > .kr:hover { transform: none; }
.pr-k > .pr-velo { position: absolute; inset: 0; background: #0a1826; opacity: 0; pointer-events: none; z-index: 3; }
.pr-k > .stw { background: var(--bg, #d3dde7); height: var(--pr-h, auto); }
.pr-k .strip.krs { height: 100%; padding: 0; box-sizing: border-box; grid-template-rows: none; }
.pr-k .strip.krs > .kr { grid-row: auto; grid-template-rows: auto auto 1fr auto; }
.pr-k .strip.krs > .kr:hover { transform: none; }
.pr-mazo + .rgrid { margin-top: 18px; }
@media (min-width: 900px) {
  .pr-k .strip.krs { grid-auto-columns: 100%; }
  .pr-k .kr, .pr-k .strip.krs > .kr { grid-template-columns: 400px minmax(0, 1fr); grid-template-rows: auto auto 1fr; }
  .pr-k .kr-top { grid-column: 1; grid-row: 1 / -1; align-content: center; }
  .pr-k .kr-ds, .pr-k .kr-t, .pr-k .kr-go { grid-column: 2; padding-left: 26px; padding-right: 26px; }
  .pr-k .kr-go { padding-top: 18px; }
}
/* 9 · las historias en un cubo */
.fe-st-ph, .fe-st-ph > .fe-st-s, .fe-st-tap button { touch-action: pan-y; }
.fe-st-ph > .fe-st-s.pr-cara { backface-visibility: hidden; -webkit-backface-visibility: hidden; }
.fe-st-ph > .fe-st-s.pr-cara:not(.ft):not(.hjb) { background: linear-gradient(180deg, #16314d, #0e1f31); }
.fe-st-ph.pr-gira { background: #050d15; }
.fe-st-ph.pr-gira::before { display: none; }
.fe-st-ph.pr-gira > .fe-st-s { z-index: 1; }
"""

JS_PREMIUM = r"""<script>(() => {   // 7, 8 y 9 de «Ideas premium»: ver futbol/premium.py
  const QUIETO = matchMedia('(prefers-reduced-motion: reduce)');
  const cl = x => Math.max(0, Math.min(1, x));

  /* ---------- 9 · las historias en un cubo ---------- */
  function monta(ov, S) {
    const ph = ov.querySelector('.fe-st-ph'), n = S.length, C = { api: null };
    let pos = 0, meta = 0, vel = 0, raf = 0, t0 = 0, a = null, supr = false, abre = true;
    function limpia(s, i) {
      if (!s.classList.contains('pr-cara')) return;
      s.style.transition = 'none'; s.style.transform = s.style.opacity = ''; s.classList.remove('pr-cara');
      if (i !== meta) s.classList.remove('on');
      void s.offsetWidth; s.style.transition = '';
    }
    function pinta() {
      const gira = !!a && a.va || Math.abs(pos - meta) > .0005, w = ph.clientWidth / 2;
      ph.classList.toggle('pr-gira', gira);
      S.forEach((s, i) => {
        const d = i - pos;
        if (!gira || Math.abs(d) >= .999) { limpia(s, i); return; }
        s.classList.add('pr-cara', 'on'); s.style.transition = 'none'; s.style.opacity = 1;
        s.style.transform = 'perspective(1100px) translateZ(' + -w + 'px) rotateY(' + d * 90 + 'deg) translateZ(' + w + 'px)';
      });
    }
    function para() { cancelAnimationFrame(raf); raf = 0; }
    function cuadro(t) {
      let k = Math.max(1, Math.min(4, Math.round((t - t0) / 16.7))); t0 = t;
      while (k--) { vel += (meta - pos) * .055; vel *= .76; pos += vel; }
      if (Math.abs(meta - pos) < .001 && Math.abs(vel) < .001) { pos = meta; vel = 0; raf = 0; } else raf = requestAnimationFrame(cuadro);
      pinta();
    }
    function anda() { if (!raf) { t0 = performance.now(); raf = requestAnimationFrame(cuadro); } }
    // ve(k) de las historias: antes de cambiar las clases
    C.va = k => {
      if (abre || QUIETO.matches || ov.hidden) { abre = false; para(); pos = meta = k; vel = 0; pinta(); return; }
      meta = k; if (Math.abs(k - pos) > 1.5) pos = k - Math.sign(k - pos);
      pinta(); anda();
    };
    C.on = i => Math.abs(pos - meta) > .0005 && Math.abs(i - pos) < .999;
    C.abre = () => { abre = true; a = null; };
    ph.addEventListener('pointerdown', ev => {
      if (ev.button || !ev.isPrimary || ev.target.closest('.fe-st-x, .fe-st-pa, .hs-go')) return;
      para(); vel = 0;   // se pilla en el aire: sigue desde donde se ve
      a = { id: ev.pointerId, x: ev.clientX, y: ev.clientY, p: pos, va: false, h: [[ev.timeStamp, ev.clientX]] };
    });
    ph.addEventListener('pointermove', ev => {
      if (!a || ev.pointerId !== a.id) return;
      const dx = ev.clientX - a.x, dy = ev.clientY - a.y;
      if (!a.va) {
        if (Math.abs(dx) < 10 || Math.abs(dx) < Math.abs(dy) * 1.3) return;
        a.va = true; a.x = ev.clientX; a.base = Math.round(a.p);
        try { ph.setPointerCapture(a.id); } catch (e) {}
        C.api.pausa(true); return;
      }
      a.h.push([ev.timeStamp, ev.clientX]); if (a.h.length > 6) a.h.shift();
      if (QUIETO.matches) { a.d = a.x - ev.clientX; return; }
      let p = a.p - dx / ph.clientWidth;
      if (p < 0) p *= .25; else if (p > n - 1) p = n - 1 + (p - n + 1) * .25;   // en los extremos, resistencia
      pos = p; pinta();
    });
    function fin(ev) {
      const g = a; if (!g || ev.pointerId !== g.id) return;
      a = null;
      if (!g.va) { if (pos !== meta) anda(); return; }
      supr = true; setTimeout(() => { supr = false; }, 80);
      const h = g.h, u = h[h.length - 1], o = h.find(x => u[0] - x[0] <= 90);
      const v = o && u !== o && ev.timeStamp - u[0] < 90 ? (o[1] - u[1]) / Math.max(8, u[0] - o[0]) / ph.clientWidth : 0;
      const va = ((QUIETO.matches ? (g.d || 0) / ph.clientWidth : pos - g.base) + v * 180);
      let k = g.base + (ev.type === 'pointerup' && Math.abs(va) > .3 ? Math.sign(va) : 0);
      k = Math.max(0, Math.min(n - 1, k)); vel = v * 16.7;
      C.api.pausa(false);
      if (k !== C.api.k()) C.api.ve(k); else { meta = k; if (QUIETO.matches) pos = k; pinta(); anda(); }
    }
    ph.addEventListener('pointerup', fin); ph.addEventListener('pointercancel', fin);
    ph.addEventListener('dragstart', ev => ev.preventDefault());
    ov.addEventListener('click', ev => { if (supr) { supr = false; ev.stopPropagation(); ev.preventDefault(); } }, true);
    return C;
  }
  window.LabCubo = (ov, S) => { const c = ov._cubo || (ov._cubo = monta(ov, S)); c.abre(); return c; };

  /* ---------- 8 · el texto se enciende al leer ---------- */
  const vivos = new Set();
  let raf8 = 0;
  // lo más apagado que llega una palabra: como si fuera #5a6673 sobre blanco (contraste de sobra)
  const suelo = el => { const c = (getComputedStyle(el).color.match(/[\d.]+/g) || [0, 0, 0]).map(Number);
    return Math.min(1, Math.max(...[90, 102, 115].map((t, i) => (255 - t) / Math.max(1, 255 - c[i])))); };
  function parte(p) {
    const w = document.createTreeWalker(p, NodeFilter.SHOW_TEXT), T = [];
    while (w.nextNode()) if (w.currentNode.nodeValue.trim()) T.push(w.currentNode);
    T.forEach(t => {
      const f = document.createDocumentFragment();
      t.nodeValue.split(/([ \t\n]+)/).forEach(x => {
        if (!x.trim()) { if (x) f.appendChild(document.createTextNode(x)); return; }
        const s = f.appendChild(document.createElement('span')); s.className = 'pr-w'; s.textContent = x;
      });
      t.replaceWith(f);
    });
    p._w = [...p.querySelectorAll('.pr-w')].map(s => ({ s, a: suelo(s), v: -1 }));
  }
  const meta8 = p => {
    const r = p.getBoundingClientRect(), v = innerHeight;
    if (scrollY + v >= document.documentElement.scrollHeight - 4) return 1;
    return cl((v * .94 - r.top) / (r.height + v * .24));
  };
  function enciende(p) {
    const N = p._w.length;
    p._w.forEach((w, i) => { const o = Math.round((w.a + (1 - w.a) * cl((p._p * (N + 4) - i) / 4)) * 100) / 100; if (o !== w.v) w.s.style.opacity = w.v = o; });
  }
  function cuadro8() {
    raf8 = 0;
    vivos.forEach(p => { const m = meta8(p); p._p += (m - p._p) * .3; if (Math.abs(m - p._p) < .002) p._p = m; else pide8(); enciende(p); });
  }
  function pide8() { if (!raf8 && vivos.size) raf8 = requestAnimationFrame(cuadro8); }
  // se parte si al abrir queda algo por debajo de la pantalla; si ya se ve entero, sale encendido y no se toca
  function mira(p) {
    if (p._w || p._ya || !p.getClientRects().length) return;
    if (p.getBoundingClientRect().bottom <= innerHeight) { p._ya = 1; return; }
    parte(p); p._p = meta8(p); enciende(p);
  }
  const io8 = 'IntersectionObserver' in window && new IntersectionObserver(es => es.forEach(e => {
    const p = e.target;
    mira(p);
    if (!p._w) return;
    if (e.isIntersecting) { vivos.add(p); pide8(); }
    else if (vivos.delete(p)) { p._p = meta8(p); if (p.getClientRects().length) enciende(p); }
  }));
  const PLAN = '.panel.plan > p:not(.pl-b):not(.note)';
  const texto = raiz => { if (io8 && !QUIETO.matches) raiz.querySelectorAll(PLAN).forEach(p => io8.observe(p)); };
  window.LabLuz = el => { if (io8 && !QUIETO.matches) io8.observe(el); };   // la frase destacada de la previa y la crónica
  texto(document); (window.__secIni = window.__secIni || []).push(texto);
  addEventListener('hashchange', () => setTimeout(() => { if (io8 && !QUIETO.matches) document.querySelectorAll(PLAN).forEach(mira); }, 450));
  addEventListener('scroll', pide8, { passive: true }); addEventListener('resize', pide8);

  /* ---------- 7 · los resultados se apilan ---------- */
  const M = [];
  const sel = () => document.getElementById('lgsel');
  function mazo(stw) {
    const strip = stw.querySelector('.strip.krs'), K = strip ? [...strip.children] : [];
    if (K.length < 3) return;
    const caja = document.createElement('div'), mesa = document.createElement('div'); caja.className = 'pr-mazo'; mesa.className = 'pr-mesa';
    caja.appendChild(mesa);
    const m = { stw, strip, K, caja, mesa, L: [], puesto: false, alto: 0, T: 0, pila: 0, top: 0, u: '' };
    M.push(m);
    caja.addEventListener('focusin', ev => {   // con el teclado, la tarjeta enfocada sube a su sitio
      const i = m.L.findIndex(c => c.contains(ev.target)); if (i < 0 || !ev.target.matches(':focus-visible')) return;
      m.mesa.scrollTop = m.mesa.scrollLeft = 0;
      scrollTo({ top: caja.getBoundingClientRect().top + scrollY - m.top + m.T * i / (m.L.length - 1), behavior: 'instant' });
    });
  }
  // como mucho cinco pisos: las cuatro primeras sueltas y, si hay más, el último es la fila de siempre con el resto
  function monta7(m) {
    if (m.puesto) return;
    m.puesto = true; m.alto = m.stw.offsetHeight; m.stw.before(m.caja);
    const capa = x => { const d = m.mesa.appendChild(document.createElement('div')); d.className = 'pr-k'; d.appendChild(x);
      const v = d.appendChild(document.createElement('i')); v.className = 'pr-velo'; return d; };
    const n = m.K.length;
    m.L = (n > 5 ? m.K.slice(0, 4) : m.K).map(capa);
    if (n > 5) m.L.push(capa(m.stw)); else m.stw.remove();
  }
  function quita7(m) {
    if (!m.puesto) return;
    m.puesto = false; m.caja.before(m.stw); m.strip.prepend(...m.K.slice(0, m.K.length > 5 ? 4 : m.K.length));
    m.caja.remove(); m.mesa.textContent = ''; m.L = [];
  }
  const arriba = () => { const s = sel(); return s ? (parseFloat(s.style.getPropertyValue('--ab')) || 0) + s.offsetHeight + 8 : 8; };
  function mide() {
    const vh = innerHeight;
    M.forEach(m => {
      if (!(m.puesto ? m.caja : m.stw).getClientRects().length) return;
      monta7(m);
      m.caja.style.setProperty('--pr-h', 'auto');
      const H = Math.ceil(Math.max(...m.L.map(c => c.firstChild.offsetHeight))), n = m.L.length;
      m.caja.style.setProperty('--pr-h', H + 'px');
      m.pila = H + 14 * (n - 1);
      // la Portada no crece más de media pantalla frente a la fila de siempre
      m.T = Math.max(0, Math.min((n - 1) * 130, Math.floor(vh * .5 - (m.pila - m.alto) - 8)));
      // si la pila no cabe en la pantalla (móvil muy bajo o apaisado), se queda la fila de siempre
      if (m.pila + arriba() > vh || m.T < 80) { quita7(m); return; }
      m.mesa.style.height = m.pila + 'px'; m.caja.style.height = m.pila + m.T + 'px'; m.u = '';
    });
    M.forEach(m => m.strip.dispatchEvent(new Event('scroll')));   // las flechas de la fila, al día
    pinta();
  }
  let raf7 = 0;
  function pinta() {
    raf7 = 0;
    M.forEach(m => {
      if (!m.puesto || !m.caja.getClientRects().length) return;
      const r = m.caja.getBoundingClientRect();
      if (r.top > innerHeight || r.bottom < 0) return;
      m.top = arriba();
      const f = cl((m.top - r.top) / m.T) * (m.L.length - 1), clave = m.top + '|' + f.toFixed(3);
      if (clave === m.u) return; m.u = clave;
      m.mesa.style.top = m.top + 'px';
      const q = m.L.map((c, i) => i ? cl(f - i + 1) : 1);
      let tapan = 0;
      for (let i = m.L.length - 1; i >= 0; i--) {
        const y = i * 14 + (1 - q[i]) * (m.pila - i * 14 + 40);   // esperando, justo por debajo (lo tapa el recorte)
        m.L[i].style.transform = 'translateY(' + y + 'px)' + (tapan ? ' scale(' + (1 - tapan * .022) + ')' : '');
                m.L[i].lastChild.style.opacity = Math.min(.45, tapan * .2);
        tapan += q[i];
      }
    });
  }
  const pide7 = () => { if (!raf7) raf7 = requestAnimationFrame(pinta); };
  if (!QUIETO.matches) {
    document.querySelectorAll('.lgb.rc > .stw').forEach(mazo);
    if (M.length) {
      addEventListener('scroll', pide7, { passive: true });
      let w = 0;
      addEventListener('resize', () => { cancelAnimationFrame(w); w = requestAnimationFrame(mide); });
      addEventListener('load', mide); if (document.fonts) document.fonts.ready.then(mide);
      mide();
    }
  }
})();</script>"""


def _junto(s: str) -> str:
    """En la página va sin sangría ni comentarios (pesa menos; el código de arriba es el que se lee)."""
    s = re.sub(r"/\*.*?\*/|(?<=\s)//(?= )[^\n]*", "", s)
    return "\n".join(x.strip() for x in s.split("\n") if x.strip())




def _prieto(s: str) -> str:
    """Además, sin los espacios de alrededor de los operadores (14 KB como mucho por página; ninguna cadena los necesita)."""
    s = re.sub(r" (===|!==|=>|>=|<=|&&|\|\||=|\?|:|\+|<|>|\*) ", r"\1", _junto(s))
    return s.replace(", ", ",")


JS_TELON, JS_PREMIUM = map(_prieto, (JS_TELON, JS_PREMIUM))
CSS_TELON, CSS_PREMIUM = map(_junto, (CSS_TELON, CSS_PREMIUM))
