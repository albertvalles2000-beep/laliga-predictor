// repaso automático: cada apartado y una muestra de fichas, en ordenador y móvil → errores, desbordes, enlaces internos rotos, imágenes rotas, bloques vacíos
const { chromium } = require('playwright'); const fs = require('fs'), path = require('path');
// como el envoltorio publicado: doctype y viewport (sin ellos el móvil se pinta a 980 px y en modo quirks)
const ENV = '<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">';
(async () => { const root = process.argv[2]; const b = await chromium.launch(); const html = fs.readFileSync(path.join(root, 'panel.html'), 'utf8');
  const ids = new Set([...html.matchAll(/\sid=["']([^"']+)["']/g)].map(m => m[1]));
  const hrefs = [...new Set([...html.matchAll(/href=["']#([^"']+)["']/g)].map(m => m[1]))];
  const rotos = hrefs.filter(h => !ids.has(h) && !/^(j\/|a\/|cr-|v-|top$)/.test(h));
  console.log('enlaces internos:', hrefs.length, '· sin destino:', rotos.length, rotos.slice(0, 12).join(' '));
  const pick = (re, n) => { const xs = [...ids].filter(i => re.test(i)); const out = []; for (let k = 0; k < n && xs.length; k++) out.push(xs[Math.floor(k * xs.length / n)]); return out; };
  const hashes = ['', ...[...html.matchAll(/href="#(v-[a-z]+)"/g)].map(m => m[1]).filter((v, i, a) => a.indexOf(v) === i), ...pick(/^p-.*(?<!-final)$/, 3), ...pick(/^p-.*-final$/, 4), ...pick(/^t-/, 3), ...pick(/^ent-/, 2)];
  const js = [...html.matchAll(/href=['"]#(j\/\d+)['"]/g)].map(m => m[1]); if (js.length) hashes.push(js[0], js[Math.floor(js.length / 2)]);
  for (const [w, tag] of [[1280, 'd'], [390, 'm']]) { const ctx = await b.newContext({ viewport: { width: w, height: 850 }, reducedMotion: 'reduce' });
    await ctx.route('http://lab.test/**', r => { const p = decodeURIComponent(new URL(r.request().url()).pathname); const f = path.join(root, p); fs.existsSync(f) && fs.statSync(f).isFile() ? r.fulfill({ body: f.endsWith('.html') ? ENV + fs.readFileSync(f, 'utf8') : fs.readFileSync(f), contentType: f.endsWith('.html') ? 'text/html' : f.endsWith('.jpg') ? 'image/jpeg' : 'application/json' }) : r.fulfill({ status: 404, body: '' }); });
    const pg = await ctx.newPage(); const errs = []; pg.on('pageerror', e => errs.push(e.message)); const f404 = []; pg.on('response', r => { if (r.status() === 404 && r.url().startsWith('http://lab.test/')) f404.push(r.url().slice(16)); });
    await pg.goto('http://lab.test/panel.html'); await pg.waitForTimeout(1500);
    for (const h of hashes) { await pg.evaluate(x => { location.hash = x; }, h); await pg.waitForTimeout(700);
      const r = await pg.evaluate(() => { const vis = e => e.offsetParent !== null; const W = innerWidth;
        const ov = document.documentElement.scrollWidth - W;
        const fuera = [...document.querySelectorAll('body *')].filter(e => vis(e) && !e.closest('.tabs, .tbl-wrap, .jp-es, .tk-v, [style*="overflow"], svg') && e.getBoundingClientRect().right > W + 2 && getComputedStyle(e).position !== 'fixed').slice(0, 3).map(e => e.tagName + '.' + e.className);
        const img = [...document.images].filter(i => vis(i) && i.complete && !i.naturalWidth).length;
        const vacios = [...document.querySelectorAll('.panel, .box, .axc, section.detail:not([hidden])')].filter(e => vis(e) && !e.closest('details:not([open])') && e.innerText.trim().length < 3 && !e.querySelector('svg, img, canvas')).length;
        const texto = document.body.innerText; const raros = (texto.match(/\b(undefined|NaN|null|None|nan)\b|\{\w+\}|\$\{/g) || []).slice(0, 5);
        const alto = document.documentElement.scrollHeight; return { ov, fuera, img, vacios, raros, alto }; });
      const mal = r.ov > 0 || r.img || r.vacios || r.raros.length || r.alto < 500;
      if (mal) console.log(tag, h || '(inicio)', JSON.stringify(r)); }
    console.log(tag, hashes.length, 'pantallas · errores JS:', errs.slice(0, 3), '· 404:', [...new Set(f404)].slice(0, 5)); await ctx.close(); }
  await b.close(); })();
