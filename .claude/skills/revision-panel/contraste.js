// node contraste.js <pagina.html> [umbral]  → textos cuyo color no llega al contraste pedido contra su fondo
const { chromium } = require('playwright'); const fs = require('fs');
(async () => { const b = await chromium.launch(); const html = fs.readFileSync(process.argv[2], 'utf8'); const um = +(process.argv[3] || 4.5);
  const c = await b.newContext({ viewport: { width: 1280, height: 900 } }); const p = await c.newPage();
  await c.route('**/*', r => { const u = r.request().url(); if (u === 'http://x/') return r.fulfill({ contentType: 'text/html', body: '<!doctype html><meta charset=utf-8><body style="margin:0">' + html }); if (u.startsWith('http://x/')) return r.abort(); return r.continue(); });
  await p.goto('http://x/'); await p.waitForTimeout(2500);
  await p.evaluate(() => {   // las fichas y las jornadas que viajan como texto (futbol/diferido.py) y se montan al abrirlas, también
    const lee = t => t.slice(0, -4).split(t.slice(-4, -3)).join('<');   // cada texto acaba en su marca y «fin»
    document.querySelectorAll('script[type="text/x-sec"]').forEach(s => {
      const d = document.createElement('template'); d.innerHTML = lee(s.textContent);
      if (s.dataset.sec) document.querySelector('template[data-sec="' + CSS.escape(s.dataset.sec) + '"]').replaceWith(d.content); else s.replaceWith(d.content);
      s.remove(); });
  });
  const res = await p.evaluate((um) => {
    const cv = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
    const px = s => { cv.clearRect(0, 0, 1, 1); cv.fillStyle = '#000'; cv.fillStyle = s; cv.fillRect(0, 0, 1, 1); const d = cv.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; };
    const lum = ([r, g, b]) => { const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }; return .2126 * f(r) + .7152 * f(g) + .0722 * f(b); };
    const sobre = (a, b) => [0, 1, 2].map(i => a[i] * a[3] + b[i] * (1 - a[3])).concat([1]);
    const fondo = el => { const capas = []; let img = false;
      for (let n = el; n && n.nodeType === 1; n = n.parentElement) { const s = getComputedStyle(n), raiz = n === document.documentElement; if (s.backgroundImage !== 'none' && !raiz) { img = true; break; } const c = px(s.backgroundColor); if (c[3] > 0) { capas.push(c); if (c[3] >= .99) { suelto = raiz; break; } } }
      if (img) return null; let base = [15, 33, 51, 1]; for (const c of capas.reverse()) base = sobre(c, base); return base; };
    // lo suelto sobre el fondo de la página (futbol/fondo.py) se mide contra el gris azulado; solo estos van en blanco, sobre el azul de arriba
    const AZUL = '.detail > .back, .detail > * > .back, .detail > .note, #t-acaba > p, #t-acaba > p *, #t-acaba > .sub-h *, #como-acaba > section > p, #como-acaba > section > p *, #como-acaba > section > .sub-h *, .ad > .sub-h *, .ad > section > .sub-h *, .pz-h *, .int-note, .stage *';
    let suelto = false; const out = {};
    for (const el of document.querySelectorAll('body *')) {
      if (el.closest('svg, script, style, template')) continue;
      if (![...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim().length > 1)) continue;
      const s = getComputedStyle(el); suelto = false; let bg = fondo(el); if (!bg) continue; if (suelto && lum(px(s.color)) > .5 && el.matches(AZUL)) bg = [18, 38, 58, 1];
      const fg = sobre(px(s.color), bg); const l1 = lum(fg), l2 = lum(bg); const r = (Math.max(l1, l2) + .05) / (Math.min(l1, l2) + .05);
      const grande = parseFloat(s.fontSize) >= 24 || (parseFloat(s.fontSize) >= 18.5 && +s.fontWeight >= 700);
      if (r >= (grande ? 3 : um)) continue;
      const hx = c => '#' + c.slice(0, 3).map(v => Math.round(v).toString(16).padStart(2, '0')).join('');
      const k = `${el.tagName.toLowerCase()}.${[...el.classList].join('.')} < ${el.parentElement.tagName.toLowerCase()}.${[...el.parentElement.classList].join('.')} | ${hx(fg)} sobre ${hx(bg)} ${el.style.color || el.style.background ? '[style]' : ''}`;
      (out[k] = out[k] || { n: 0, r: r.toFixed(2), t: el.textContent.trim().slice(0, 40) }).n++;
    }
    return Object.entries(out).sort((a, b) => b[1].n - a[1].n);
  }, um);
  console.log(res.length, 'tipos'); for (const [k, v] of res.slice(0, +(process.argv[4] || 70))) console.log(String(v.n).padStart(5), v.r, k, '«' + v.t + '»');
  await b.close(); })();
