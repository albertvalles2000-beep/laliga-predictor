"""Cuatro animaciones aprobadas viendo el boceto (25/12/2026). Las incluye `tema.aplicar` en todas las páginas menos la
Quiniela:

  1. la fila del partido crece hasta ser la cabecera de la ficha y, al volver, se encoge otra vez en su fila;
  2. las pestañas de la ficha siguen el dedo (y al pulsar el botón, el mismo deslizamiento);
  3. la cabecera se recoge al bajar en una sola pieza hasta ser la barra con los escudos y la hora;
  4. las tablas se reordenan deslizando cada fila a su puesto nuevo (`window.LabFlip`).

Solo se mueven `transform`, `translate` y `opacity`. Con prefers-reduced-motion todo cambia al momento."""
from __future__ import annotations

import re

CSS_ANIMA = """
/* 1 · de la fila a la ficha (25/12/2026) */
.an-v { position: fixed; z-index: 19; pointer-events: none; margin: 0 !important; box-sizing: border-box; }
.an-bloque { background: var(--navy, #12263a); box-shadow: inset 0 -4px 0 var(--ambar, #f0b23e); overflow: hidden; }
.an-bloque > i { position: absolute; inset: 0 0 4px; background: center / cover no-repeat; }
.an-v.fh-c { display: block; padding: 0; color: #fff; white-space: nowrap; translate: -50% -50%; width: max-content; }
.an-v.fh-c *, .an-cab * { animation: none !important; }
.fh.an-tapa .fh-t > .cr, .fh.an-tapa .fh-c > .mvs, .fh.an-tapa .fh-c > .hsc,
.fh.an-viaja .fh-t > .cr, .fh.an-viaja .fh-c > .mvs, .fh.an-viaja .fh-c > .hsc { visibility: hidden; }
.fh.an-vista .fh-t > .cr, .fh.an-vista .fh-c > * { animation: none; }
/* 2 · pestañas con el dedo */
.detail > .ftab { touch-action: pan-y pinch-zoom; }
/* 3 · la cabecera se recoge hasta la barra */
/* los escudos pasan por delante de los nombres: se apagan antes */
.fh.an-viaja .fh-t > :not(.cr) { opacity: var(--an-t, 1); }
.detail > .fnav .fmini { align-self: stretch; border-right: 0; background: var(--navy, #12263a) center 38% / cover no-repeat; animation: none; }
.detail > .fnav .fmini b, .detail > .fnav .fmini em { color: #fff; background: none; text-shadow: 0 1px 4px rgba(0,0,0,.8); }
.detail > .fnav:not(.stuck) .fmini { display: flex; position: absolute; left: 0; top: 0; bottom: 0; visibility: hidden; z-index: 1; }
.detail > .fnav.an-llega:not(.stuck) .fmini { visibility: visible; }
.detail > .fnav.an-llega:not(.stuck) .fmini > * { visibility: hidden; }
.an-cab > * { position: fixed; left: 0; top: 0; margin: 0 !important; z-index: 16; pointer-events: none; }
.an-cab > .an-banda { z-index: 14; background: var(--navy, #12263a) center 38% / cover no-repeat; }
.an-cab > b { font: 700 13.5px var(--display); text-transform: uppercase; letter-spacing: .02em; white-space: nowrap; color: #fff; text-shadow: 0 1px 4px rgba(0,0,0,.8); }
.an-cab > .fh-c { display: block; padding: 0; color: #fff; white-space: nowrap; }
/* lo pulsable responde al apoyar el dedo */
@media (prefers-reduced-motion: no-preference) {
  .an-pulsa { transform: scale(.975); transition: transform .08s ease-out; }
  th.an-pulsa { transform: none; opacity: .65; }
}
/* 4 · filas que cambian de puesto */
.an-sube { position: relative; z-index: 2; }
tr.an-sube, .eqc-row.an-sube { background-color: var(--surface, #fff); box-shadow: 0 6px 16px -8px rgba(18,38,58,.55); }
.eqc .eqc-tb.mv-no tbody tr { animation: none; }
"""

JS_ANIMA = r"""<script>(() => {   // cuatro animaciones (25/12/2026): ver futbol/anima.py
  const root = document.documentElement, REDUCE = matchMedia('(prefers-reduced-motion: reduce)');
  const SUAVE = 'cubic-bezier(.2,.8,.2,1)', CRECE = 'cubic-bezier(.3,.9,.25,1)';
  const abh = () => parseFloat(root.style.getPropertyValue('--ab-h')) || 0;
  const caja = el => { const r = el.getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height }; };
  const salta = y => scrollTo({ top: y, behavior: 'instant' });
  const liso = t => t * t * (3 - 2 * t), tope = t => Math.max(0, Math.min(1, t));
  const escudo = (c, lado) => { const n = c.cloneNode(true); n.classList.remove('crl'); ['data-t', 'title'].forEach(k => n.removeAttribute(k));
    n.style.setProperty('--s', lado + 'px'); n.style.width = n.style.height = lado + 'px'; return n; };
  const fotoDe = fh => { const p = fh.querySelector('.fh-ph'); return p ? p.style.getPropertyValue('--ft') : ''; };
  const texto = (cls, html) => { const d = document.createElement('div'); d.className = 'fh-c';
    const t = document.createElement(cls === 'hsc' ? 'div' : 'strong'); t.className = cls; t.innerHTML = html; d.appendChild(t); return d; };

  /* ---------- 1 · la fila se convierte en la ficha, y al volver se encoge ---------- */
  // ida: 420 ms como mucho; vuelta: 300 ms por el mismo camino. Todo se puede interrumpir: se sigue desde lo que se ve
  let V = null, R = null, MED = null;
  function mata() {
    const v = V; V = null; if (!v) return;
    clearTimeout(v.t); clearTimeout(v.fin); removeEventListener('scroll', v.sc);
    v.nodos.forEach(n => n.remove()); if (v.fh) v.fh.classList.remove('an-tapa');
  }
  // pone la pieza en su destino y la trae desde «de» solo con transform (lo lleva el compositor aunque se esté montando la ficha)
  function pon(el, a, de, dur, k0, k1) {
    if (el.anim) el.anim.cancel();
    el.style.left = a.x + 'px'; el.style.top = a.y + 'px';
    if (!k0) { el.style.width = a.w + 'px'; el.style.height = a.h + 'px'; }
    el.style.transform = k1 ? 'scale(' + k1 + ')' : '';
    return el.anim = el.animate([{ transform: 'translate(' + (de.x + de.w / 2 - a.x - a.w / 2) + 'px,' + (de.y + de.h / 2 - a.y - a.h / 2) + 'px) scale(' +
      (k0 ? k0 + ',' + k0 : de.w / a.w + ',' + de.h / a.h) + ')' }, { transform: 'scale(' + (k1 || 1) + ')' }], { duration: dur, easing: CRECE, fill: 'backwards' });
  }
  function nace(v, el, cls) { el.classList.add('an-v'); if (cls) el.classList.add(cls); el.setAttribute('aria-hidden', 'true'); document.body.appendChild(el); v.nodos.push(el); return el; }
  const centrado = c => ({ x: c.x + c.w / 2, y: c.y + c.h / 2, w: 0, h: 0 });   // el texto se centra solo (translate en el CSS)
  const cuerpo = el => parseFloat(getComputedStyle(el).fontSize) || 16;
  const letra = n => { const r = caja(n); return { cls: n.firstChild.className, html: n.firstChild.innerHTML, r, f: cuerpo(n.firstChild) * r.h / (n.offsetHeight || 1) }; };
  // lo que se está viendo de un vuelo, parado en seco
  function ahora(v) {
    v.nodos.forEach(n => { if (n.anim) n.anim.pause(); });
    const vivo = n => n && n.isConnected && n.style.display !== 'none';
    return { id: v.id, fh: caja(v.bloque), ft: v.fh ? fotoDe(v.fh) : '', c: (v.cr || []).map(n => vivo(n) ? [n, caja(n)] : null), t: vivo(v.txt) ? letra(v.txt) : null };
  }
  // lo que dice la fila: el marcador o la hora
  function dato(a) {
    const s = a.querySelector('.mid .sc'); if (s) return { el: s, cls: 'hsc', html: s.innerHTML };
    const t = a.querySelector('.tm'), m = t && t.textContent.match(/\d{1,2}:\d{2}/); return m ? { el: t, cls: 'mvs', html: m[0] } : null;
  }
  function medida(fh) {
    const c = ['.fh-t.h > .cr', '.fh-t.a > .cr', '.fh-c > .hsc, .fh-c > .mvs'].map(s => { const e = fh.querySelector(s); return e && caja(e); });
    const t = fh.querySelector('.fh-c > .hsc, .fh-c > .mvs');
    return { fh: caja(fh), c, f: t ? cuerpo(t) : 40, ancho: innerWidth };
  }
  function estima() {   // aún no se ha visto ninguna cabecera: se calcula a partir de la columna
    const h = document.getElementById('inicio') || document.body, r = h.getBoundingClientRect(), bar = document.querySelector('.appbar');
    const movil = innerWidth <= 640, L = movil ? 64 : 96, y = (bar ? bar.offsetHeight : 0) + 56, fh = { x: r.left, y, w: r.width, h: movil ? 410 : 340 };
    const cr = x => ({ x, y: y + (movil ? 56 : 80), w: L, h: L });
    return { fh, f: movil ? 42 : 64, c: [cr(movil ? fh.x + fh.w * .18 - L / 2 : fh.x + 24), cr(movil ? fh.x + fh.w * .82 - L / 2 : fh.x + fh.w - 24 - L),
      { x: fh.x + fh.w / 2 - 60, y: y + (movil ? 80 : 100), w: 120, h: movil ? 46 : 76 }] };
  }
  // de qué piezas sale (o a cuáles vuelve) el vuelo: las de la fila o, con el partido abierto en la lista, las del cartel
  function partes(a) {
    const F = window.LabFila && window.LabFila.partes(a); if (F) return F;
    const h = a.querySelector('.tq.h .cr'), w = a.querySelector('.tq.a .cr'); if (!h || !w) return null;
    const d = dato(a);
    return { box: caja(a), h, a: w, ch: caja(h), ca: caja(w), d: d && { cls: d.cls, html: d.html, r: caja(d.el), f: cuerpo(d.el) } };
  }
  function abre(a, href) {
    const P = partes(a); if (!P) return false;
    const id = decodeURIComponent(href.slice(1));
    const de = V && V.bloque && (V.id === id || V.id === id + '-final') ? ahora(V) : null;   // la misma fila, a medio volver
    // todo se mide antes de tocar la página: con el documento entero, cada medida después de escribir cuesta un recálculo
    const m = MED && MED.ancho === innerWidth ? MED : estima(), d = P.d;
    const ra = P.box, rc = [P.ch, P.ca], od = d && (de && de.t ? de.t : d);
    mata();
    const v = V = { href, id, nodos: [], t0: performance.now() };
    v.t = setTimeout(mata, 3000);
    v.bloque = nace(v, document.createElement('i'), 'an-bloque');
    pon(v.bloque, m.fh, de ? de.fh : ra, 320);
    v.cr = [P.h, P.a].map((c, i) => { const n = nace(v, escudo(c, m.c[i] ? m.c[i].w : 64)); if (m.c[i]) pon(n, m.c[i], de && de.c[i] ? de.c[i][1] : rc[i], 320); return n; });
    if (d && m.c[2]) pon(v.txt = nace(v, texto(d.cls, d.html)), centrado(m.c[2]), od.r, 320, od.f / m.f);
    const ve = () => { if (V !== v || v.yendo) return; v.yendo = true; location.hash = href; };
    // primero se pinta el bloque (un cuadro) y después empieza a montarse la ficha
    requestAnimationFrame(() => setTimeout(ve, 0));
    setTimeout(ve, 100);
    return true;
  }
  function funde(v, ms) {
    const b = v.bloque; if (V !== v || !b) return;
    b.animate([{ opacity: 1 }, { opacity: 0 }], { duration: ms, easing: 'ease-out' }); b.style.opacity = 0;
  }
  function ajusta(v, dur) {   // lleva todo, desde donde esté, a la cabecera de verdad
    const m = MED = medida(v.fh), de = ahora(v);
    v.y = scrollY;
    pon(v.bloque, m.fh, de.fh, dur);
    v.cr.forEach((n, i) => { if (!de.c[i]) return; n.style.setProperty('--s', m.c[i].w + 'px'); pon(n, m.c[i], de.c[i][1], dur); });
    const orig = v.fh.querySelector('.fh-c > .hsc, .fh-c > .mvs');
    if (de.t && orig && m.c[2]) { v.txt.firstChild.className = orig.className; v.txt.firstChild.innerHTML = orig.innerHTML;
      pon(v.txt, centrado(m.c[2]), de.t.r, dur, de.t.f / m.f); }
    else if (v.txt) v.txt.style.display = 'none';
    clearTimeout(v.fin);
    v.fin = setTimeout(() => {   // al llegar: la foto entra y el bloque se va
      if (V !== v) return;
      const ph = v.fh.querySelector('.fh-ph');
      if (ph) try { ph.animate([{ opacity: 0, transform: 'scale(1.12)' }, { opacity: 1, transform: 'scale(1)' }], { pseudoElement: '::before', duration: 240, easing: 'ease-out' }); } catch (e) {}
      v.fh.classList.remove('an-tapa');
      v.nodos.forEach(n => { if (n !== v.bloque) n.remove(); }); v.nodos = [v.bloque]; v.cr = []; v.txt = null;
      funde(v, 100); clearTimeout(v.t); v.t = setTimeout(() => { if (V === v) mata(); }, 100);
    }, dur);
  }
  function llega(v) {
    const d = document.getElementById(v.id) || document.getElementById(v.id + '-final'), fh = d && !d.hidden && d.querySelector('.fh');
    if (!fh) { mata(); return; }   // pendiente de cargar o sin cabecera: fuera
    document.querySelectorAll('.fh.an-vista').forEach(x => x.classList.remove('an-vista'));
    v.fh = fh; fh.classList.add('an-tapa', 'an-vista');   // nada de medir aquí: esta tarea ya es la que monta la ficha
    clearTimeout(v.t); v.t = setTimeout(mata, 3000);
    requestAnimationFrame(() => requestAnimationFrame(() => {
      if (V !== v) return;
      try {
        [d, d.querySelector(':scope > .ftab:not([hidden])')].forEach(quietaEntrada);   // su entrada descuadraría la medida
        ajusta(v, Math.max(140, 320 - (performance.now() - v.t0)));
        v.sc = () => { if (V === v && v.nodos.length > 1 && Math.abs(scrollY - v.y) > 1) ajusta(v, 140); };
        addEventListener('scroll', v.sc, { passive: true });
        // lo de debajo sube, solo lo que se ve
        const t = d.querySelector(':scope > .ftab:not([hidden])') || d.querySelector(':scope > .ax');
        [d.querySelector(':scope > .fnav')].concat(t ? [...t.children] : []).filter(x => { if (!x) return false; const r = x.getBoundingClientRect(); return r.height && r.top < innerHeight; })
          .slice(0, 4).forEach((x, i) => x.animate([{ opacity: 0, translate: '0 40px' }, { opacity: 1, translate: '0 0' }], { duration: 240, delay: 100 + i * 35, easing: SUAVE, fill: 'backwards' }));
      } catch (e) { console.error(e); mata(); }
    }));
  }
  // volver: la cabecera se encoge hasta su fila (si la fila está a la vista)
  function foto() {
    R = null;
    for (const d of document.getElementsByClassName('detail')) {
      if (d.hidden) continue;
      const fh = d.querySelector('.fh'); if (!fh) continue;
      const h = fh.querySelector('.fh-t.h > .cr'), w = fh.querySelector('.fh-t.a > .cr'); if (!h || !w) continue;
      const t = fh.querySelector('.fh-c > .hsc, .fh-c > .mvs'), r = caja(fh);
      if (r.y + r.h < abh()) continue;   // la cabecera ya no se veía
      R = { id: d.id, fh: r, ft: fotoDe(fh), c: [[h, caja(h)], [w, caja(w)]], t: t && { cls: t.className, html: t.innerHTML, r: caja(t), f: cuerpo(t) } };
    }
  }
  function cierra(s) {
    const q = id => [...document.querySelectorAll('a.fx[href="#' + CSS.escape(id) + '"]')].find(a => a.getClientRects().length);
    const a = q(s.id) || q(s.id.replace(/-final$/, ''));
    mata(); if (!a) return;
    const P = partes(a); if (!P) return;
    const v = V = { nodos: [], href: '', id: s.id }, r = P.box, d = P.d;
    const rc = [P.ch, P.ca], od = d;
    const b = v.bloque = nace(v, document.createElement('i'), 'an-bloque');
    if (r.y < abh() - 6 || r.y + r.h > innerHeight + 6) {   // la fila no está a la vista: solo un fundido
      Object.assign(b.style, { left: s.fh.x + 'px', top: s.fh.y + 'px', width: s.fh.w + 'px', height: s.fh.h + 'px' });
      funde(v, 150); v.t = setTimeout(mata, 150); return; }
    pon(b, r, s.fh, 300);
    if (s.ft) { const i = b.appendChild(document.createElement('i')); i.style.backgroundImage = s.ft;
      i.animate([{ opacity: .75 }, { opacity: 0 }], { duration: 200, easing: 'ease-out' }); i.style.opacity = 0; }
    v.cr = rc.map((c, i) => { if (!c || !s.c[i]) return null; const n = nace(v, escudo(s.c[i][0], c.w));
      pon(n, c, s.c[i][1], 300); return n; });
    if (d && s.t) {   // la hora o el marcador baja a su casilla menguando
      const k = MED ? MED.f : s.t.f;
      pon(v.txt = nace(v, texto(s.t.cls, s.t.html)), centrado(od.r), s.t.r, 300, s.t.f / k, od.f / k); }
    v.fin = setTimeout(() => funde(v, 80), 220); v.t = setTimeout(mata, 300);
  }
  addEventListener('popstate', () => {
    if (V && V.href) {
      if (V.yendo && location.hash === V.href) return;   // es nuestra propia navegación
      R = ahora(V);                                      // atrás a mitad: se vuelve desde donde se ve
      if (!V.yendo) { const s = R; R = null; cierra(s); }
      return;
    }
    if (V) mata();
    if (!REDUCE.matches) foto();
  });
  addEventListener('hashchange', () => {
    const v = V, s = R; R = null;
    if (s && decodeURIComponent(location.hash.slice(1)) !== s.id) { try { cierra(s); } catch (e) { console.error(e); mata(); } return; }
    if (v && v.href) { if (location.hash === v.href && !v.fh) llega(v); else if (location.hash !== v.href) mata(); }
  });
  addEventListener('pagehide', mata); addEventListener('orientationchange', mata);
  document.addEventListener('click', ev => {
    const a = ev.target.closest && ev.target.closest('a.fx[href^="#"], a.fa-go[href^="#"]');
    // en la lista de Jornada la fila se abre ahí mismo (futbol/fila_abre.py); vuela desde «Ver el partido»
    if (a && window.LabFila && a.matches('.fx') && window.LabFila.es(a)) return;
    if (!a || ev.defaultPrevented || ev.button || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey || REDUCE.matches) return;
    const href = a.getAttribute('href'); if (location.hash === href) return;
    try { if (abre(a, href)) ev.preventDefault(); } catch (e) { console.error(e); mata(); }
  }, true);
  // lo pulsable responde al apoyar el dedo
  let pul = null;
  const despulsa = () => { if (pul) pul.classList.remove('an-pulsa'); pul = null; };
  document.addEventListener('pointerdown', ev => {
    despulsa(); pul = ev.target.closest && ev.target.closest('a.fx, .fnav > button, .ix-nav button, .sortt th[data-k], .st-q button, .eqc button, .cl-tabs button, .cl-so button');
    if (pul) pul.classList.add('an-pulsa');
  }, { passive: true });
  ['pointerup', 'pointercancel', 'dragstart'].forEach(k => document.addEventListener(k, despulsa, { passive: true }));

  /* ---------- 2 · las pestañas siguen el dedo ---------- */
  const NO = 'input, select, textarea, .fnav, .ix-nav, .pc-pitch, .fe-mt, .mtc, .fe-tip, .fe-st-ov, .lchart, .cpa-g, .rg-tr';
  let G = null, S = null, porDedo = false, previo = -1;   // G: el dedo puesto; S: el muelle en marcha
  const botones = d => [...d.querySelectorAll(':scope > .fnav > button')];
  const sel = B => B.findIndex(b => b.getAttribute('aria-selected') === 'true');
  const restaD = d => abh() + (window.LabResta ? window.LabResta(d) : 0) + 10;
  const tx = el => { const t = getComputedStyle(el).transform; return t && t !== 'none' ? new DOMMatrixReadOnly(t).m41 : 0; };
  const barra = g => g.d.querySelector(':scope > .fnav > .mv-bar');
  function raya(g, f) {   // la raya ámbar acompaña al dedo
    const n = barra(g); if (!n) return;
    const a = g.B[g.i], b = g.B[g.i + g.dir] || a; n.style.transition = 'none';
    n.style.width = a.offsetWidth + (b.offsetWidth - a.offsetWidth) * f + 'px';
    n.style.transform = 'translateX(' + (a.offsetLeft + (b.offsetLeft - a.offsetLeft) * f) + 'px)';
  }
  function quita(g) {
    const v = g.v; g.v = null; if (!v) return;
    v.getAnimations().forEach(a => a.cancel()); v.hidden = true; v.style.cssText = '';
  }
  function limpia(g) {
    g.tab.getAnimations().forEach(a => a.cancel()); g.tab.style.transform = ''; quita(g);
    const n = barra(g); if (n) n.style.transition = '';
  }
  function vecina(g, dir) {
    if (g.dir === dir) return;
    quita(g); g.dir = dir;
    const b = g.B[g.i + dir], v = b && g.d.querySelector(':scope > .ftab[data-ft="' + b.dataset.ft + '"]'); if (!v) return;
    g.v = v; v.classList.add('mv-no'); v.hidden = false;
    // justo debajo de las barras fijas, aunque se haya bajado mucho en la pestaña de ahora
    const arriba = Math.max(g.r.y, restaD(g.d));
    v.style.cssText = 'position:absolute;margin:0;animation:none;width:' + g.r.w + 'px';
    const o = (v.offsetParent || document.body).getBoundingClientRect();
    v.style.left = g.r.x - o.left + dir * (g.r.w + 14) + 'px'; v.style.top = arriba - o.top + 'px';
  }
  function pinta(g) {
    g.raf = 0;
    if (g.dx) vecina(g, g.dx < 0 ? 1 : -1);
    // en los extremos, resistencia cada vez mayor
    g.m = g.v || !g.dx ? g.dx : Math.sign(g.dx) * g.r.w * (1 - 1 / (Math.abs(g.dx) * .5 / g.r.w + 1));
    g.tab.style.transform = 'translateX(' + g.m + 'px)'; if (g.v) g.v.style.transform = 'translateX(' + g.m + 'px)';
    if (g.dir) raya(g, g.v ? tope(Math.abs(g.dx) / g.r.w) : 0);
  }
  const quietaEntrada = el => { if (el) el.getAnimations().forEach(a => { if (a.animationName === 'labIn') a.cancel(); }); };
  function alPrincipio(d) {
    const t = d.querySelector(':scope > .ftab:not([hidden])'); if (t) salta(Math.max(0, scrollY + t.getBoundingClientRect().top - restaD(d)));
  }
  // muelle sin rebote que sale con la velocidad del dedo (px/ms)
  function lanza(els, x0, x1, v0) {
    const w = .022, a = x0 - x1, b = v0 + w * a, kf = [];
    let t = 0, x = x0;
    for (; t <= 420; t += 16) { x = x1 + (a + b * t) * Math.exp(-w * t); kf.push({ transform: 'translateX(' + x + 'px)' }); if (t > 100 && Math.abs(x - x1) < .6) break; }
    kf.push({ transform: 'translateX(' + x1 + 'px)' });
    return els.map(el => { const n = el.animate(kf, { duration: t + 16, easing: 'linear' }); el.style.transform = 'translateX(' + x1 + 'px)'; return n; })[0];
  }
  function suelta(g, va, vel) {
    cancelAnimationFrame(g.raf); g.raf = 0;
    const cambia = () => {
      const hondo = g.r.y < restaD(g.d);
      porDedo = true; g.B[g.i + g.dir].click(); porDedo = false;
      quietaEntrada(g.d.querySelector(':scope > .ftab:not([hidden])'));   // ya estaba a la vista: no vuelve a entrar
      if (hondo) alPrincipio(g.d);
    };
    if (REDUCE.matches) { if (va) cambia(); return; }
    const a = lanza(g.v ? [g.tab, g.v] : [g.tab], g.m || 0, va ? -g.dir * (g.r.w + 14) : 0, vel);
    if (!va && g.dir) raya(g, 0);
    g.va = va; S = g;
    g.acaba = () => { if (S !== g) return; S = null; clearTimeout(g.t); limpia(g); if (va) cambia(); };
    a.onfinish = g.acaba; g.t = setTimeout(g.acaba, 520);
  }
  document.addEventListener('touchstart', ev => {
    G = null;
    const p = ev.touches[0], t = ev.target;
    const tab = t.closest && t.closest('.detail > .ftab');
    if (S) {   // se pilla en el aire: sigue desde donde se ve
      const g = S, m = tx(g.tab); S = null; clearTimeout(g.t);
      [g.tab, g.v].forEach(el => { if (el) { el.getAnimations().forEach(a => { a.onfinish = null; a.cancel(); }); el.style.transform = 'translateX(' + m + 'px)'; } });
      g.m = g.dx = m; g.h = false; g.aire = true; g.x = p.clientX; g.y = p.clientY; g.hist = []; G = g; return;
    }
    if (ev.touches.length !== 1) return;
    if (p.clientX < 24 || p.clientX > innerWidth - 24 || !tab || t.closest(NO)) return;   // el borde es del gesto de atrás del móvil
    for (let n = t; n && n !== tab.parentNode; n = n.parentElement) {   // nada que ya se deslice de lado
      if (n.scrollWidth > n.clientWidth + 1 && /auto|scroll/.test(getComputedStyle(n).overflowX)) return; }
    const m = tx(tab);   // a medio entrar tras pulsar el botón
    tab.getAnimations().forEach(a => a.cancel()); if (m) tab.style.transform = 'translateX(' + m + 'px)';
    G = { x: p.clientX, y: p.clientY, tab, d: tab.parentElement, dx: m, m, dir: 0, aire: !!m, hist: [] };
  }, { passive: true });
  document.addEventListener('touchmove', ev => {
    const g = G; if (!g) return;
    const p = ev.touches[0], dx = p.clientX - g.x, dy = p.clientY - g.y;
    if (ev.touches.length > 1) { fin({ type: 'touchcancel', timeStamp: ev.timeStamp }); return; }
    if (!g.h) {
      if (Math.abs(dx) <= 12 && Math.abs(dy) <= 12) return;
      if (!g.B) { g.B = botones(g.d); g.i = g.B.findIndex(b => b.dataset.ft === g.tab.dataset.ft); g.r = caja(g.tab); g.r.x -= g.m; }
      if (Math.abs(dx) <= 1.6 * Math.abs(dy) || g.i < 0) { fin({ type: 'touchcancel', timeStamp: ev.timeStamp }); return; }
      g.h = true; g.x = p.clientX - g.dx;   // sin salto al engancharse
    }
    g.dx = p.clientX - g.x; g.hist.push([ev.timeStamp, g.dx]); if (g.hist.length > 6) g.hist.shift();
    if (REDUCE.matches) g.dir = g.dx < 0 ? 1 : -1; else if (!g.raf) g.raf = requestAnimationFrame(() => pinta(g));
  }, { passive: true });
  function fin(ev) {
    const g = G; G = null; if (!g) return;
    if (!g.h) {   // un toque o un desplazamiento vertical: lo que estaba en el aire sigue su camino
      if (g.aire) { if (!g.B) { g.B = botones(g.d); g.i = g.B.findIndex(b => b.dataset.ft === g.tab.dataset.ft); g.r = caja(g.tab); } suelta(g, !!g.va, 0); }
      return; }
    cancelAnimationFrame(g.raf); if (!REDUCE.matches) pinta(g);
    const h = g.hist, u = h[h.length - 1], o = h.find(x => u && u[0] - x[0] <= 90);
    const vel = u && o && u !== o && ev.timeStamp - u[0] < 90 ? (u[1] - o[1]) / Math.max(8, u[0] - o[0]) : 0;
    const acabaria = g.dx + vel * 180;   // por dónde iba a acabar el gesto: posición más impulso
    const va = ev.type === 'touchend' && !!g.B[g.i + g.dir] && acabaria * g.dir < -g.r.w * .4;
    suelta(g, va, vel);
  }
  document.addEventListener('touchend', fin, { passive: true }); document.addEventListener('touchcancel', fin, { passive: true });
  // al pulsar el botón, el mismo deslizamiento
  document.addEventListener('click', ev => { const b = ev.target.closest && ev.target.closest('.detail > .fnav > button'); previo = b ? sel(botones(b.closest('.detail'))) : -1;
    if (b && S && !porDedo) { const g = S; S = null; clearTimeout(g.t); limpia(g); } }, true);
  document.addEventListener('click', ev => {
    const b = ev.target.closest && ev.target.closest('.detail > .fnav > button'); if (!b || porDedo || REDUCE.matches) return;
    const d = b.closest('.detail'), i = botones(d).indexOf(b), p = previo; if (p < 0 || p === i) return;
    const t = d.querySelector(':scope > .ftab:not([hidden])'); if (!t) return;
    t.getAnimations().forEach(a => a.cancel()); t.style.transform = '';
    if (ev.isTrusted && d.querySelector(':scope > .fnav.stuck')) alPrincipio(d);
    t.animate([{ transform: 'translateX(' + (i > p ? 45 : -45) + '%)', opacity: .15 }, { transform: 'none', opacity: 1 }], { duration: 240, easing: SUAVE });
  });

  /* ---------- 3 · la cabecera se recoge hasta la barra ---------- */
  let CAB = new WeakMap(), capa = null, hecha = null, de = null, ult = null;
  const centro = (r, o) => ({ x: r.left + r.width / 2 - o.left, y: r.top + r.height / 2 - o.top, w: r.width, h: r.height });
  // con la barra ya fija no está en su sitio de la página: para medir se suelta un momento (si no, tras un salto la foto salía enorme)
  function geo(fh, nav) {   // «relative» y no «static»: el hueco de los escudos cuelga de la barra, y sin ella se medía desde arriba de la página (26/12/2026)
    nav.style.position = 'relative'; nav.style.top = 'auto'; try { return mideCab(fh, nav); } finally { nav.style.position = nav.style.top = ''; } }
  function mideCab(fh, nav) {
    const f = fh.getBoundingClientRect(), n = nav.getBoundingClientRect(), mi = nav.querySelector('.fmini'); if (!mi) return null;
    const h = fh.querySelector('.fh-t.h > .cr'), a = fh.querySelector('.fh-t.a > .cr'), t = fh.querySelector('.fh-c > .hsc, .fh-c > .mvs');
    const dst = mi.querySelectorAll(':scope > .cr, :scope > .crx'), em = mi.querySelector('em');
    if (!h || !a || dst.length < 2 || !em || !f.height) return null;
    const salto = Math.max(0, n.top - f.bottom + 4), o = { el: [h, a, t], de: [h, a, t].map(x => x && centro(x.getBoundingClientRect(), f)), a: [dst[0], dst[1], em].map(x => centro(x.getBoundingClientRect(), n)) };
    o.salto = salto; o.navH = nav.offsetHeight; o.W = mi.offsetWidth + 4; o.k = t ? cuerpo(em) / cuerpo(t) : 1;
    o.S = f.height - o.de[0].y + salto + o.a[0].y;   // empieza cuando el escudo llega a la altura de su sitio en la barra
    o.ft = fotoDe(fh);
    o.nom = [...mi.querySelectorAll('b')].filter(x => x.offsetWidth).map(x => ({ t: x.textContent, c: centro(x.getBoundingClientRect(), n) }));   // los nombres (ordenador)
    if (o.ft) mi.style.backgroundImage = 'linear-gradient(rgba(18,38,58,.7), rgba(18,38,58,.78)), ' + o.ft;
    return o;
  }
  function monta(fh, g) {
    if (!capa) { capa = document.createElement('div'); capa.className = 'an-cab'; capa.setAttribute('aria-hidden', 'true'); document.body.appendChild(capa); }
    capa.textContent = '';
    const banda = capa.appendChild(document.createElement('i')); banda.className = 'an-banda';
    if (g.ft) banda.style.backgroundImage = 'linear-gradient(rgba(18,38,58,.7), rgba(18,38,58,.78)), ' + g.ft;
    capa.piezas = g.el.map((x, i) => x && capa.appendChild(i < 2 ? escudo(x, g.de[i].w) : texto(x.className, x.innerHTML)));
    capa.nombres = g.nom.map(x => { const b = capa.appendChild(document.createElement('b')); b.textContent = x.t; return b; });
    hecha = fh;
  }
  function recoge() {   // fuera la capa y la barra como estaba
    if (capa) capa.style.display = 'none';
    if (de) { de.classList.remove('an-viaja'); de.style.removeProperty('--an-t'); } de = null;
    if (ult) { ult.classList.remove('an-llega'); [...ult.children].forEach(x => { x.style.translate = ''; x.style.clipPath = ''; }); ult = null; }
  }
  function recoloca(nav) {   // al quedarse fija cambian los huecos de los botones: la raya se vuelve a poner
    const n = nav.querySelector(':scope > .mv-bar'), s = nav.querySelector(':scope > [aria-selected="true"]'); if (!n || !s) return;
    n.style.transition = 'none'; n.style.transform = 'translateX(' + s.offsetLeft + 'px)'; void n.offsetWidth; n.style.transition = '';
  }
  const fichas = document.getElementsByClassName('detail');
  const lee = () => {
    for (const d of fichas) {
      if (d.hidden) continue;
      const nav = d.querySelector(':scope > .fnav'), fh = d.querySelector(':scope > .fh'); if (!nav || !fh) return null;
      const f = fh.getBoundingClientRect(), a = abh(), fija = f.bottom < a + 4;   // la misma cuenta que la clase «stuck»: leída de la clase iba un cuadro por detrás y, tras un salto, la foto tapaba las pestañas
      let g = CAB.get(fh);
      if (!g && f.bottom - a < f.height + 40) { g = geo(fh, nav); if (g) CAB.set(fh, g); }
      const q = f.bottom - a - 4;   
      return { nav, fh, g, f, a, fija, p: !g || REDUCE.matches ? 0 : fija ? 1 : Math.min(.999, tope(1 - q / (g.S - 4))) };
    }
    return null;
  };
  const pintaCab = s => {
    if (s && s.nav._fija !== s.fija) { if (s.nav._fija !== undefined) requestAnimationFrame(() => recoloca(s.nav)); s.nav._fija = s.fija; }
    if (s && abh() !== s.a) window.LabScroll.pide();   // la barra de arriba acaba de cambiar de alto: otro cuadro
    if (!s || !s.g || s.p <= 0) { recoge(); return; }
    const g = s.g, p = s.p;
    if (ult && ult !== s.nav) recoge();
    ult = s.nav;
    if (p >= 1) {   // ya está fija: manda la barra
      if (capa) capa.style.display = 'none';
      s.fh.classList.add('an-viaja'); de = s.fh; s.nav.classList.remove('an-llega'); [...s.nav.children].forEach(x => { x.style.translate = ''; x.style.clipPath = ''; }); recoloca(s.nav); return;
    }
    if (de && de !== s.fh) { de.classList.remove('an-viaja'); de.style.removeProperty('--an-t'); }
    if (hecha !== s.fh) monta(s.fh, g);
    de = s.fh; capa.style.display = ''; de.classList.add('an-viaja'); de.style.setProperty('--an-t', 1 - tope(p * 5));
    const e = liso(p), banda = capa.firstChild;
    banda.style.width = s.f.width + 'px'; banda.style.height = g.navH + g.salto + 'px';
    banda.style.transform = 'translate(' + s.f.left + 'px,' + s.a + 'px)'; banda.style.opacity = tope(p * 3);
    banda.style.clipPath = 'inset(0 0 ' + Math.max(0, s.a + g.navH + 4 - s.f.bottom) + 'px 0)';   // la foto no pisa nunca las pestañas
    const nl = s.f.left;
    capa.piezas.forEach((el, i) => {
      if (!el) return;
      const o = g.de[i], d = g.a[i], k = i < 2 ? d.w / o.w : g.k;
      const y0 = s.a + g.S - s.f.height + o.y, y1 = s.a + g.salto + d.y;
      const x = s.f.left + o.x + (nl + d.x - s.f.left - o.x) * e, y = y0 + (y1 - y0) * (i < 2 ? e : liso(tope(p * 2.5)));   // la hora sube antes: no se cruza con las casillas
      el.style.transform = 'translate(' + (x - el.offsetWidth / 2) + 'px,' + (y - el.offsetHeight / 2) + 'px) scale(' + (1 + (k - 1) * e) + ')';
    });
    capa.nombres.forEach((el, i) => { const c = g.nom[i].c; el.style.opacity = liso(tope((p - .82) / .18));
      el.style.transform = 'translate(' + (nl + c.x - el.offsetWidth / 2) + 'px,' + (s.a + g.salto + c.y - el.offsetHeight / 2) + 'px)'; });
    // la barra le hace hueco: el bloque azul entra desde la izquierda y empuja las pestañas
    const q = liso(tope((p - .8) / .2));   // al final, cuando los escudos ya están llegando: antes se veía un hueco vacío
    s.nav.classList.toggle('an-llega', q > 0);
    [...s.nav.children].forEach(x => { if (x.classList.contains('fmini')) x.style.clipPath = 'inset(0 ' + (1 - q) * 100 + '% 0 0)'; else x.style.translate = q ? g.W * q + 'px 0' : ''; });
  };
  (window.__labSc = window.__labSc || []).push({ lee, pinta: pintaCab });
  const otra = () => { setTimeout(() => window.LabScroll && window.LabScroll.pide(), 80); };
  addEventListener('hashchange', () => { recoge(); otra(); });
  addEventListener('resize', () => { recoge(); hecha = null; CAB = new WeakMap(); otra(); });
  document.addEventListener('click', ev => { if (ev.target.closest && ev.target.closest('.fnav button')) otra(); });

  /* ---------- 4 · las tablas se reordenan ---------- */
  const NUM = /^(\D{0,2}?)(\d{1,3}(?:\.\d{3})+|\d+)(,\d+)?(\D{0,4})$/;
  const nodo = el => { if (!el) return null; const w = document.createTreeWalker(el, 4); let n; while ((n = w.nextNode())) if (n.nodeValue.trim()) return n; return null; };
  const valor = t => { const m = t && t.trim().match(NUM); return m ? { v: parseFloat(m[2].replace(/\./g, '') + (m[3] || '').replace(',', '.')), m } : null; };
  window.LabFlip = (cont, cambia, clave, cifra) => {
    if (!cont) { cambia(); return; }
    const filas = () => { const t = [...cont.querySelectorAll('tbody tr')]; return t.length ? t : [...(cont.tagName === 'TBODY' ? cont.rows : cont.children)]; };
    const F = cont._flip;
    if (REDUCE.matches || !cont.getClientRects().length) { if (F) F(); cambia(); return; }
    const vh = innerHeight, antes = new Map();
    filas().forEach(r => {   // dónde está cada fila ahora mismo (también a medio camino) y qué cifra enseña
      if (r.hidden) return; const b = r.getBoundingClientRect(), n = cifra && nodo(cifra(r));
      antes.set(clave(r), { y: b.top, v: n ? valor(n.nodeValue) : null });
    });
    if (F) F();
    // la entrada de filas de JS_MOV no se vuelve a lanzar encima
    cont.classList.add('mv-no'); cont.classList.remove('mv-s', 'mv-on'); filas().forEach(r => r.classList.remove('mv-i'));
    cambia();
    const vivas = [], cuentas = [];
    let hecho = false, raf = 0;
    const acaba = cont._flip = () => { if (hecho) return; hecho = true; cancelAnimationFrame(raf); cuentas.forEach(c => { c.n.nodeValue = c.fin; });
      vivas.forEach(x => { x.a.cancel(); x.r.classList.remove('an-sube'); }); };
    let n = 0;
    filas().map(r => ({ r, b: r.hidden ? null : r.getBoundingClientRect() })).forEach(({ r, b }) => {
      if (!b || !b.height || b.bottom < 0 || b.top > vh || ++n > 30) return;
      const o = antes.get(clave(r));
      let dy = o ? o.y - b.top : 0;
      if (!o) { vivas.push({ r, a: r.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 240, easing: 'ease-out' }) }); return; }
      const nd = cifra && nodo(cifra(r)), fin = nd && valor(nd.nodeValue);
      if (fin && o.v && fin.v !== o.v.v) cuentas.push({ n: nd, fin: nd.nodeValue, de: o.v.v, a: fin.v, m: fin.m });
      if (Math.abs(dy) < 1) return;
      const lejos = Math.abs(dy) > vh * .7; dy = Math.max(-vh * .7, Math.min(vh * .7, dy));
      if (dy > 0) r.classList.add('an-sube');
      vivas.push({ r, a: r.animate([{ transform: 'translateY(' + dy + 'px)', opacity: lejos ? 0 : 1 }, { transform: 'none', opacity: 1 }], { duration: 420, easing: SUAVE }) });
    });
    if (cuentas.length) {
      const t0 = performance.now(), paso = now => {
        const k = tope((now - t0) / 400), e = 1 - Math.pow(1 - k, 3);
        cuentas.forEach(c => { if (k >= 1) { c.n.nodeValue = c.fin; return; } const d = c.m[3] ? c.m[3].length - 1 : 0;
          let s = (c.de + (c.a - c.de) * e).toFixed(d).replace('.', ',');
          if (c.m[2].indexOf('.') > 0) s = s.replace(/\d+/, x => x.replace(/\B(?=(\d{3})+$)/g, '.'));
          c.n.nodeValue = c.m[1] + s + c.m[4]; });
        if (k < 1) raf = requestAnimationFrame(paso);
      };
      paso(t0);
    }
    setTimeout(() => { if (cont._flip === acaba) acaba(); }, 470);
  };
})();</script>"""

# en la página va sin sangría ni comentarios (pesa menos; el código de arriba es el que se lee)
JS_ANIMA = "\n".join(x.strip() for x in re.sub(r"/\*.*?\*/|(?<=\s)//(?= )[^\n]*", "", JS_ANIMA).split("\n") if x.strip())
