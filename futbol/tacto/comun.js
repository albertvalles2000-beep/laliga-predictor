/* Piezas que se tocan (25/12/2026): lo que comparten «Comparar dos equipos» (choque.js) y «La liga jornada a jornada» (liga.js). */
window.Tacto = window.Tacto || {};
(() => {
  const T = window.Tacto;
  if (T.lienzo) return;
  T.cl = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  T.mix = (a, b, t) => a + (b - a) * t;
  T.sal = t => 1 - Math.pow(1 - t, 4);
  const mq = matchMedia('(prefers-reduced-motion:reduce)');
  T.quieto = () => mq.matches;
  T.datos = el => JSON.parse(el.querySelector('.tc-d').textContent);
  /* cada escudo se prepara una vez, al tamaño exacto en que se ve y con su sombra */
  T.escudos = srcs => {
    const ESC = srcs.map(u => { const m = new Image(); m.src = u; return m; });
    const SPR = new Map();
    return (i, px) => {
      px = Math.max(8, Math.round(px / 8) * 8);
      const k = i + '|' + px; let c = SPR.get(k); if (c) return c;
      const m = ESC[i]; if (!m || !m.complete || !m.naturalWidth) return null;
      const s = Math.ceil(px * 1.5); c = document.createElement('canvas'); c.width = c.height = s;
      const g = c.getContext('2d'); g.imageSmoothingQuality = 'high';
      g.shadowColor = 'rgba(0,6,14,.6)'; g.shadowBlur = px * .13; g.shadowOffsetY = px * .07;
      const n = Math.max(m.naturalWidth, m.naturalHeight), w = px * m.naturalWidth / n, h = px * m.naturalHeight / n;
      g.drawImage(m, (s - w) / 2, (s - h) / 2, w, h);
      SPR.set(k, c); if (SPR.size > 400) SPR.delete(SPR.keys().next().value);
      return c;
    };
  };
  /* el lienzo se ajusta a su caja y solo se pinta mientras se ve */
  T.lienzo = (caja, tam, pinta) => {
    const c = caja.querySelector('canvas'), g = c.getContext('2d');
    let W = 0, H = 0, q = 1, vis = false, id = 0, u = 0;
    const med = () => {
      if (!caja.clientWidth || !caja.clientHeight) return;
      W = caja.clientWidth; H = caja.clientHeight; q = Math.min(devicePixelRatio || 1, 3);
      c.width = Math.round(W * q); c.height = Math.round(H * q); g.setTransform(q, 0, 0, q, 0, 0);
      caja.style.setProperty('--w', W + 'px'); caja.style.setProperty('--h', H + 'px');
      tam(W, H, q); arranca();
    };
    const b = n => {
      id = 0; if (!vis || document.hidden) return;
      const d = Math.max(0, Math.min(.034, (n - (u || n - 16)) / 1000)); u = n;
      if (W) pinta(g, W, H, d, q);
      id = requestAnimationFrame(b);
    };
    const arranca = () => { u = 0; if (vis && !id && !document.hidden) id = requestAnimationFrame(b); };
    new ResizeObserver(med).observe(caja);
    new IntersectionObserver(e => { vis = e[e.length - 1].isIntersecting; arranca(); }, { threshold: .02 }).observe(caja);
    document.addEventListener('visibilitychange', () => { if (document.hidden) { cancelAnimationFrame(id); id = 0; } else arranca(); });
    med();
  };
})();
