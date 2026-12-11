// Capturas y comprobaciones de un panel del Laboratorio (sin servidor: se sirve desde disco con page.route).
// Uso: node revisar.js <carpeta del panel, p. ej. reports o reports/segunda> <carpeta de salida> <hash> [<hash> ...]
//   hash: v-jornada, v-apuestas, v-equipos, t-athletic-club, p-2026-27-racing-deportivo, p-...-final
//   Para abrir una pestaña de una ficha: p-2026-27-racing-deportivo@analisis
//   Ficha de jugador: j/<id>; partido del archivo: a/<id del partido>
// Salida: capturas <salida>/<hash>-escritorio.png y -movil.png, y una línea por página con los problemas.
const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');
const ENVOLTORIO = '<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">';
const [, , dir, out, ...hashes] = process.argv;
if (!dir || !out || !hashes.length) { console.log('uso: node revisar.js <reports|reports/segunda> <salida> <hash>...'); process.exit(1); }
const ROOT = path.resolve(dir);

(async () => {
  const b = await chromium.launch();
  for (const raw of hashes) {
    const [hash, tab] = raw.split('@');
    for (const [nombre, w, h] of [['escritorio', 1200, 1000], ['movil', 390, 800]]) {
      const p = await b.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
      const errores = [];
      p.on('pageerror', e => { if (!/claude is not defined/.test(e.message)) errores.push(e.message); });
      await p.route('http://lab.test/**', r => {
        const u = decodeURIComponent(new URL(r.request().url()).pathname);
        const f = path.join(ROOT, u);
        // el panel se publica dentro de un envoltorio con doctype y viewport: sin ellos el móvil se pinta a 980 px y en modo quirks
        if (u.endsWith('.html') && fs.existsSync(f)) return r.fulfill({ contentType: 'text/html; charset=utf-8', body: ENVOLTORIO + fs.readFileSync(f, 'utf8') });
        r.fulfill({ path: f }).catch(() => r.abort());
      });
      await p.goto('http://lab.test/panel.html#' + hash);
      await p.waitForTimeout(1000);
      if (tab) { await p.click(`#${hash.replace(/\//g, '\\/')} .fnav button[data-ft="${tab}"]`).catch(() => errores.push('pestaña no encontrada: ' + tab)); await p.waitForTimeout(300); }
      // recorrer la página para que se disparen las animaciones de entrada
      await p.evaluate(async () => { for (let y = 0; y < document.body.scrollHeight; y += 500) { window.scrollTo(0, y); await new Promise(r => setTimeout(r, 40)); } window.scrollTo(0, 0); });
      await p.waitForTimeout(500);
      const host = hash.startsWith('j/') ? 'jugador-ver' : hash.startsWith('a/') ? 'archivo-ver' : hash;
      if (host !== hash) await p.waitForTimeout(1200);   // se cargan sus datos al abrirla
      const info = await p.evaluate(({ hash, tab }) => {
        const el = document.getElementById(hash);
        const vis = el && !el.hidden ? el : (document.querySelector('.view:not([hidden])') || document.body);
        const scope = tab ? (vis.querySelector(`.ftab[data-ft="${tab}"]`) || vis) : vis;
        const txt = scope.innerText || '';
        const raros = (txt.match(/\b(nan|NaN|None|undefined|null)\b|–\s?%|\{\w+\}/g) || []).slice(0, 5);
        const anchos = [...scope.querySelectorAll('*')].filter(n => n.getBoundingClientRect().right > window.innerWidth + 2 && getComputedStyle(n).position !== 'fixed')
          .slice(0, 3).map(n => n.tagName.toLowerCase() + (n.className && typeof n.className === 'string' ? '.' + n.className.split(' ')[0] : ''));
        const vacios = [...scope.querySelectorAll('.panel, .axc')].filter(n => n.innerText.trim().length < 3).length;
        return { encontrado: !!(el && !el.hidden) || hash.startsWith('v-'), ancho: document.documentElement.scrollWidth, raros, anchos, vacios };
      }, { hash: host, tab });
      const sel = tab ? `#${host} .ftab[data-ft="${tab}"]` : (hash.startsWith('v-') ? '.view:not([hidden])' : '#' + host);
      const target = await p.$(sel);
      const file = path.join(out, `${raw.replace(/[@/]/g, '_')}-${nombre}.png`);
      if (target) await target.screenshot({ path: file }); else await p.screenshot({ path: file, fullPage: true });
      const problemas = [];
      if (!info.encontrado) problemas.push('no se encuentra la sección');
      if (info.ancho > w + 2) problemas.push(`desborda: ${info.ancho}px de ancho (${info.anchos.join(', ')})`);
      if (info.raros.length) problemas.push('restos en el texto: ' + info.raros.join(' '));
      if (info.vacios) problemas.push(`${info.vacios} bloques vacíos`);
      errores.forEach(e => problemas.push('error JS: ' + e));
      console.log(`${problemas.length ? '✗' : '✓'} ${raw} · ${nombre}${problemas.length ? ' · ' + problemas.join(' · ') : ''} → ${file}`);
      await p.close();
    }
  }
  await b.close();
})();
