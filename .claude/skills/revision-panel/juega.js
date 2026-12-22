// «¿Quién es?» de punta a punta, con capturas. Desde la raíz del repositorio:
//   LAB_QUIEN_PRUEBA=1 python -m futbol quien-es && LAB_QUIEN_PRUEBA=1 python -m futbol portada
//   node .claude/skills/revision-panel/juega.js <carpeta de capturas> [carpeta con local.css y los woff2]
// Al acabar, se vuelven a compilar las dos sin la variable (la página normal no lleva el enganche de las pruebas).
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const RAIZ = path.resolve(__dirname, '..', '..', '..'), CAP = path.resolve(process.argv[2] || 'capturas-quien-es');
fs.mkdirSync(CAP, { recursive: true });
const URL_ = 'http://quien.test/';
const portada = () => '<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"></head><body>'
  + fs.readFileSync(path.join(RAIZ, 'reports', 'portada', 'panel.html'), 'utf8') + '</body></html>';
let ok = 0, mal = 0;
const comprueba = (c, m) => { if (c) ok++; else { mal++; console.log('  FALLA: ' + m); } };
// las letras de verdad, si se le da una carpeta con ellas (bajadas de Google Fonts); sin ella, las del sistema
const DIR_L = process.argv[3] ? path.resolve(process.argv[3]) : null;
const LETRAS = DIR_L ? fs.readFileSync(path.join(DIR_L, 'local.css'), 'utf8') : '';
let sinLetras = false;
const pagina = () => '<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"></head><body>'
  + fs.readFileSync(path.join(RAIZ, 'reports', 'quien-es', 'panel.html'), 'utf8') + '</body></html>';
const errores = [];
async function abre(nav, ancho, extra = {}) {
  const ctx = await nav.newContext({ viewport: { width: ancho, height: ancho > 900 ? 800 : 800 }, deviceScaleFactor: 2, hasTouch: ancho < 900, isMobile: ancho < 900, ...extra });
  const p = await ctx.newPage();
  p.on('pageerror', e => errores.push(e.message));
  p.on('console', m => { if (m.type() === 'error' && !/ERR_FAILED/.test(m.text())) errores.push(m.text()); });
  await p.route('**/*', r => {
    const u = r.request().url();
    if (u.startsWith(URL_ + 'letras/')) return r.fulfill({ contentType: 'font/woff2', body: fs.readFileSync(path.join(DIR_L, u.split('/').pop())) });
    if (u.startsWith(URL_ + 'fotos/')) return r.fulfill({ contentType: 'image/jpeg', body: fs.readFileSync(path.join(RAIZ, 'reports', 'portada', 'fotos', u.split('/').pop())) });
    if (u.startsWith(URL_ + 'portada')) return r.fulfill({ contentType: 'text/html; charset=utf-8', body: portada() });
    if (u.startsWith(URL_)) return r.fulfill({ contentType: 'text/html; charset=utf-8', body: pagina() });
    if (u.includes('fonts.googleapis') && !sinLetras) return r.fulfill({ contentType: 'text/css', body: LETRAS });
    return r.abort();
  });
  return { ctx, p };
}
const foto = async (p, n, full) => { await p.evaluate(() => document.fonts.ready); return p.screenshot({ path: path.join(CAP, n + '.png'), fullPage: !!full }); };
const estado = p => p.evaluate(() => __quien.estado());
const quieto = p => p.waitForFunction(() => !__quien.estado().ocupado, null, { timeout: 9000 });
async function prueba(p, texto) {               // escribe el nombre y Enter
  await p.fill('#q', texto); await p.press('#q', 'Enter'); await quieto(p);
}
async function nombres(p, liga, n, sinPid, desde = 0) {   // n jugadores famosos (con nombre único) que no sean el escondido
  return p.evaluate(([liga, n, sinPid, desde]) => {
    const t = __quien.jugadores(liga), veces = {};
    t.forEach(([, x]) => veces[x] = (veces[x] || 0) + 1);
    const esc = __quien.escondidos(liga).filter(id => id !== sinPid);
    const m = new Map(t);
    return esc.filter(id => veces[m.get(id)] === 1).slice(desde, desde + n * 3).filter((_, i) => i % 3 === 0).map(id => [id, m.get(id)]);
  }, [liga, n, sinPid, desde]);
}
const desborde = p => p.evaluate(() => {
  const W = document.documentElement.clientWidth;
  const fuera = [...document.querySelectorAll('.q-wrap *')].filter(e => { const r = e.getBoundingClientRect(); return r.width && !e.closest('svg,.q-pz,.q-sr,.q-car') && (r.right > W + .5 || r.left < -.5); }).map(e => e.className || e.tagName);
  const cort = [...document.querySelectorAll('.cas .t, .cas .v, .q-an, .q-nav button, .q-cifras span, .q-cuatro span, .q-b')].filter(e => e.offsetParent && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline').map(e => e.textContent);
  return { pagina: document.documentElement.scrollWidth - W, fuera: fuera.slice(0, 5), cort: cort.slice(0, 6) };
});
async function revisa(p, m) { const d = await desborde(p); comprueba(d.pagina <= 0 && !d.fuera.length && !d.cort.length, m + ' desbordes ' + JSON.stringify(d)); }

(async () => {
  const nav = await chromium.launch();
  for (const ancho of [1280, 390, 360]) {
    console.log('== ' + ancho);
    const reloj = '2026-12-22T11:00:00+01:00';
    let { ctx, p } = await abre(nav, ancho);
    await p.clock.install({ time: new Date(reloj) });
    await p.goto(URL_ + '#prueba'); await p.clock.resume();
    comprueba(await p.isVisible('#como'), 'instrucciones abiertas la primera vez');
    await p.evaluate(() => document.fonts.ready);
    const arriba = () => p.evaluate(() => Math.round(document.querySelector('#q').getBoundingClientRect().top + scrollY));
    const conAyuda = await arriba();
    await foto(p, ancho + '-01-primera-vez'); await revisa(p, 'inicio');
    if (DIR_L) comprueba((await p.evaluate(() => ['Anton','Bebas Neue','Libre Franklin','Roboto Condensed','IBM Plex Sans'].filter(f => ![...document.fonts].some(x => x.family.replace(/"/g,'') === f && x.status === 'loaded')))).length === 0, 'letras cargadas');
    await p.reload(); await p.clock.resume();
    comprueba(!(await p.isVisible('#como')), 'instrucciones plegadas la segunda vez');
    await p.evaluate(() => document.fonts.ready); await p.waitForTimeout(300);
    const sinAyuda = await arriba();
    console.log('  buscador a ' + sinAyuda + ' px (con instrucciones, ' + conAyuda + ')');
    if (ancho < 900) comprueba(sinAyuda <= 360 && conAyuda <= 470, 'buscador a la vista');
    comprueba(!(await p.$('#carbloque, #car, .q-disco')), 'mientras se juega no hay carrera');
    comprueba((await p.textContent('#paselbl')) === 'Alguien de Primera espera al segundo palo' && (await p.textContent('#cab')).includes('Edad'), 'día de Primera');
    await foto(p, ancho + '-02-inicio'); await foto(p, ancho + '-02-inicio-entera', true);
    const pid = (await estado(p)).pid;
    const otros = await nombres(p, 'P', 7, pid);
    // buscador
    await p.click('#q'); await p.fill('#q', 'vinicius');
    comprueba((await p.textContent('#lista')).includes('Vinícius'), 'buscar sin acento');
    await p.fill('#q', 'MBAPPE'); comprueba((await p.textContent('#lista')).includes('Mbappé'), 'buscar en mayúsculas');
    await p.fill('#q', 'mar'); await p.waitForTimeout(400);
    comprueba((await p.getAttribute('#op0', 'aria-selected')) === 'true', 'primero marcado');
    await p.press('#q', 'ArrowDown'); await p.press('#q', 'ArrowDown'); await p.press('#q', 'ArrowUp');
    comprueba((await p.getAttribute('#q', 'aria-activedescendant')) === 'op1', 'flechas');
    await p.press('#q', 'ArrowUp'); await p.press('#q', 'ArrowUp');
    comprueba((await p.locator('#lista li[aria-selected="true"]').count()) === 1, 'flechas dan la vuelta');
    await p.press('#q', 'ArrowDown');
    await foto(p, ancho + '-03-buscador');
    await p.press('#q', 'Escape'); comprueba(!(await p.isVisible('#lista')), 'Escape cierra');
    await p.fill('#q', 'zzzz'); comprueba((await p.textContent('#lista')).includes('Nadie'), 'sin resultados');
    // tres fallos
    await prueba(p, otros[0][1]); await prueba(p, otros[1][1]);
    await p.click('#q'); await p.fill('#q', otros[0][1]);
    comprueba((await p.textContent('#lista')).includes('ya lo has probado') || !(await p.textContent('#lista')).includes(otros[0][1]), 'no deja repetir');
    await p.press('#q', 'Enter'); comprueba((await estado(p)).i.length === 2, 'Enter no repite');
    await p.press('#q', 'Escape'); await p.evaluate(() => document.activeElement.blur());
    await prueba(p, otros[2][1]); await p.waitForTimeout(1400);
    comprueba((await estado(p)).i.length === 3, 'tres intentos');
    await p.evaluate(() => scrollTo(0, 0));
    await foto(p, ancho + '-04-tres-fallos'); await foto(p, ancho + '-04-tres-fallos-entera', true); await revisa(p, 'a medias');
    // la frase de una casilla
    const c = p.locator('.q-fila:not(.vacia)').first().locator('.cas').nth(3);
    if (ancho < 900) await c.tap(); else await c.hover();
    comprueba(await p.isVisible('.q-tip'), 'frase de la casilla'); await foto(p, ancho + '-05-frase');
    // recargar a mitad
    const antes = await estado(p);
    await p.reload(); await p.clock.resume();
    const tras = await estado(p);
    comprueba(JSON.stringify(antes.i) === JSON.stringify(tras.i) && tras.pid === pid, 'sigue donde estaba');
    comprueba((await p.locator('.q-fila:not(.vacia)').count()) === 3 && !(await p.isVisible('#pista')), 'filas al volver, todavía sin ayuda');
    await p.waitForTimeout(400); await foto(p, ancho + '-06-recargado');
    // gana al cuarto
    const nombre = await p.evaluate(id => new Map(__quien.jugadores('P')).get(id), pid);
    await p.fill('#q', nombre); await p.press('#q', 'Enter');
    await p.waitForTimeout(1900); await p.evaluate(() => scrollTo(0, 0)); await foto(p, ancho + '-07-centro');
    await p.waitForTimeout(1000); await foto(p, ancho + '-08-gol');
    await quieto(p); await p.waitForTimeout(1500);
    comprueba((await estado(p)).fin === 1 && (await p.isVisible('#nombre')), 'gana al cuarto');
    comprueba((await p.textContent('.q-res')).includes('4 de 8'), 'dice 4 de 8');
    const href = await p.getAttribute('a.q-b', 'href');
    comprueba(href === 'https://claude.ai/artifact/6BRH3UBEVrzesHpeF8CBYd#j-' + pid && (await p.getAttribute('a.q-b', 'target')) === '_top', 'enlace a la ficha ' + href);
    comprueba((await p.locator('.q-fin .q-par').count()) > 0, 'la carrera, en la ficha final');
    await p.evaluate(() => scrollTo(0, 0)); await foto(p, ancho + '-09-ficha'); await foto(p, ancho + '-09-ficha-entera', true); await revisa(p, 'ganado');
    // compartir: con navigator.share, con portapapeles y sin nada
    await p.evaluate(() => { window._c = null; navigator.share = async d => { window._c = d.text; }; });
    await p.click('#comp'); let t = await p.evaluate(() => window._c);
    comprueba(t && t.startsWith('¿Quién es? · 22 de diciembre · 4 de 8\n') && t.split('\n').length === 5, 'compartir con share: ' + t);
    comprueba(t && !t.includes(nombre) && t.split('\n')[4] === '\u{1F7E9}'.repeat(6), 'no destripa y la última toda verde');
    await p.evaluate(() => { navigator.share = undefined; window._p = null; Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async s => { window._p = s; } } }); });
    await p.click('#comp'); comprueba((await p.evaluate(() => window._p)) === t && (await p.textContent('#comp')).includes('Copiado'), 'compartir copiando');
    await p.evaluate(() => Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async () => { throw new Error('no'); } } }));
    await p.click('#comp'); comprueba(await p.isVisible('#copia textarea') && (await p.inputValue('#copia textarea')) === t, 'compartir enseñando el texto');
    await foto(p, ancho + '-10-copiar');
    let st = await p.evaluate(() => JSON.parse(localStorage.getItem('quien-es/v2')).st);
    comprueba(st.j === 1 && st.g === 1 && st.r === 1 && st.d[3] === 1, 'números ' + JSON.stringify(st));
    await p.reload(); await p.clock.resume(); await p.waitForTimeout(500);
    st = await p.evaluate(() => JSON.parse(localStorage.getItem('quien-es/v2')).st);
    comprueba(st.j === 1 && (await p.isVisible('#nombre')), 'al recargar no cuenta dos veces');
    // otra ronda de cada clase
    for (const liga of ['P', 'L']) {
      await p.click('.q-nav [data-m="' + liga + '"]');
      let e = await estado(p); comprueba(e.liga === liga && !e.i.length && e.pid !== pid, 'otra ronda ' + liga);
      const f = await nombres(p, liga, 2, e.pid, 5);
      await prueba(p, f[0][1]); await prueba(p, f[1][1]);
      await p.waitForTimeout(1300); await p.evaluate(() => scrollTo(0, 0));
      await revisa(p, 'ronda ' + liga);
      const n = await p.evaluate(([l, id]) => new Map(__quien.jugadores(l)).get(id), [liga, e.pid]);
      await p.fill('#q', n); await p.press('#q', 'Enter');
      if ((await estado(p)).pid !== (await estado(p)).i.slice(-1)[0]) console.log('  (nombre repetido: ' + n + ')');
      await quieto(p); await p.waitForTimeout(1500);
      comprueba((await p.locator('a.q-b').count()) === (liga === 'P' ? 1 : 0), 'ficha solo en Primera ' + liga);
    }
    st = await p.evaluate(() => JSON.parse(localStorage.getItem('quien-es/v2')).st);
    comprueba(st.j === 1 && st.r === 1, 'las otras rondas no cuentan');
    await p.click('.q-nav [data-m="hoy"]'); comprueba((await p.textContent('.q-res')).includes('4 de 8'), 'vuelve al de hoy');
    // al día siguiente: la racha sigue y se pierde
    await p.clock.setSystemTime(new Date('2026-12-23T00:00:30+01:00')); await p.waitForTimeout(1500);
    comprueba(await p.isVisible('#nuevo'), 'a medianoche ofrece el nuevo');
    await p.click('#nuevo'); let e = await estado(p);
    comprueba(e.pid !== pid && e.liga === 'L' && !e.i.length && (await p.textContent('#fecha')) === '23 de diciembre · hoy, leyenda', 'día nuevo ' + JSON.stringify(e));
    comprueba((await p.textContent('#paselbl')) === 'Una leyenda espera al segundo palo' && (await p.textContent('#cab')).includes('Nació') && (await p.textContent('#cab')).includes('Clubes') && !(await p.textContent('#cab')).includes('Goles'), 'columnas de leyenda');
    await p.waitForTimeout(500); await p.evaluate(() => scrollTo(0, 0)); await foto(p, ancho + '-20-leyenda-inicio');
    await p.click('#q'); await p.fill('#q', 'ra'); await p.waitForTimeout(300); await foto(p, ancho + '-21-leyenda-buscador'); await p.press('#q', 'Escape');
    const l3 = await nombres(p, 'L', 3, e.pid, 2);
    for (const [, n] of l3) await prueba(p, n);
    await p.waitForTimeout(1300); await p.evaluate(() => scrollTo(0, 0)); await foto(p, ancho + '-22-leyenda-medias'); await foto(p, ancho + '-22-leyenda-medias-entera', true); await revisa(p, 'leyenda a medias');
    const n23 = await p.evaluate(id => new Map(__quien.jugadores('L')).get(id), e.pid);
    await prueba(p, n23); await p.waitForTimeout(1500); await p.evaluate(() => scrollTo(0, 0));
    await foto(p, ancho + '-23-leyenda-ganada'); await foto(p, ancho + '-23-leyenda-ganada-entera', true); await revisa(p, 'leyenda ganada');
    comprueba((await p.locator('a.q-b').count()) === 0 && (await p.textContent('.q-cifras')).includes('Clubes de la Liga') && (await p.textContent('#fin')).split('En la Liga').length === 2, 'ficha de leyenda');
    comprueba((await p.evaluate(() => __quien.texto())).startsWith('¿Quién es? · leyenda · 23 de diciembre · 4 de 8\n'), 'compartir leyenda');
    st = await p.evaluate(() => JSON.parse(localStorage.getItem('quien-es/v2')).st);
    comprueba(st.r === 2 && st.mr === 2, 'racha de dos días ' + JSON.stringify(st));
    // una leyenda que no entra
    await p.click('.q-nav [data-m="L"]'); if ((await estado(p)).fin) await p.click('#otra'); e = await estado(p);
    const fall = await nombres(p, 'L', 8, e.pid, 30);
    for (let i = 0; i < 8; i++) {
      await prueba(p, fall[i][1]);
      if (i === 5) comprueba((await p.textContent('#pista')).startsWith('Te quedan dos. Su apellido empieza por '), 'ayuda con dos');
      if (i === 6) { comprueba((await p.textContent('#pista')).startsWith('El último. Empieza por '), 'ayuda con uno'); await p.waitForTimeout(900); await foto(p, ancho + '-24-leyenda-ultimo', true); }
    }
    await p.waitForTimeout(1800); await p.evaluate(() => scrollTo(0, 0)); await foto(p, ancho + '-25-leyenda-perdida'); await revisa(p, 'leyenda perdida');
    await p.clock.setSystemTime(new Date('2026-12-24T10:00:00+01:00')); await p.reload(); await p.clock.resume();
    e = await estado(p);
    comprueba(e.liga === 'P', 'el 24 vuelve a ser de Primera');
    const ocho = await nombres(p, 'P', 8, e.pid, 20);
    for (let i = 0; i < 8; i++) {
      await prueba(p, ocho[i][1]);
      if (i === 6) { await p.waitForTimeout(1400); await p.evaluate(() => scrollTo(0, 0)); await foto(p, ancho + '-14-siete-fallos', true); await revisa(p, 'siete');
        comprueba((await p.textContent('#pista')).startsWith('El último.'), 'ayuda en Primera'); }
    }
    await p.waitForTimeout(1800); await p.evaluate(() => scrollTo(0, 0));
    await foto(p, ancho + '-15-perdido'); await foto(p, ancho + '-15-perdido-entera', true); await revisa(p, 'perdido');
    e = await estado(p); st = await p.evaluate(() => JSON.parse(localStorage.getItem('quien-es/v2')).st);
    comprueba(e.fin === 2 && st.r === 0 && st.mr === 2 && st.j === 3 && st.g === 2, 'pierde los ocho ' + JSON.stringify(st));
    comprueba((await p.textContent('#pie')).includes('El siguiente, mañana'), 'texto de fuera');
    comprueba(!(await p.isVisible('#bus')), 'sin buscador al acabar');
    t = await p.evaluate(() => __quien.texto()); comprueba(t.includes('24 de diciembre · sin acertar') && t.split('\n').length === 9, 'texto perdido');
    if (ancho < 900) {      // con el teclado abierto: el buscador sube y la lista queda a la vista
      await p.click('.q-nav [data-m="P"]'); if ((await estado(p)).fin) await p.click('#otra'); await p.setViewportSize({ width: ancho, height: 800 }); await p.click('#q'); await p.waitForTimeout(700);
      await p.setViewportSize({ width: ancho, height: 460 }); await p.fill('#q', 'mar'); await p.waitForTimeout(400);
      const r = await p.evaluate(() => [document.querySelector('#q').getBoundingClientRect().top, document.querySelector('#lista').getBoundingClientRect().bottom, innerHeight]);
      comprueba(r[0] >= 0 && r[0] < 90 && r[1] <= r[2], 'buscador con teclado ' + JSON.stringify(r.map(Math.round)));
      await foto(p, ancho + '-16-teclado');
    }
    await ctx.close();
  }
  // racha rota por saltarse un día
  {
    const { ctx, p } = await abre(nav, 1280);
    await p.clock.install({ time: new Date('2026-12-28T12:00:00+01:00') });
    await p.addInitScript(() => { if (!localStorage.getItem('quien-es/v2')) localStorage.setItem('quien-es/v2', JSON.stringify({ hoy: null, visto: true, st: { j: 5, g: 5, r: 5, mr: 5, u: '2026-12-26', d: [0,0,5,0,0,0,0,0] } })); });
    await p.goto(URL_ + '#prueba'); await p.clock.resume();
    const e = await estado(p), n = await p.evaluate(id => new Map(__quien.jugadores('P')).get(id), e.pid);
    await prueba(p, n); await p.waitForTimeout(1500);
    const st = await p.evaluate(() => JSON.parse(localStorage.getItem('quien-es/v2')).st);
    comprueba(st.r === 1 && st.mr === 5, 'racha rota ' + JSON.stringify(st));
    await ctx.close();
  }
  // sin localStorage, sin movimiento, sin #prueba y a 360
  {
    const { ctx, p } = await abre(nav, 360, { reducedMotion: 'reduce' });
    await p.addInitScript(() => Object.defineProperty(window, 'localStorage', { get() { throw new Error('cerrado'); } }));
    await p.goto(URL_);
        await p.fill('#q', 'pedri'); await p.press('#q', 'Enter'); await p.waitForTimeout(300);
    comprueba((await p.locator('.q-fila:not(.vacia)').count()) === 1, 'funciona sin localStorage');
    await revisa(p, '360'); await foto(p, '360-sin-movimiento', true);
    await ctx.close();
  }
  // sin las letras (ni las sustitutas): que no se salga nada
  sinLetras = true;
  for (const ancho of [1280, 360]) {
    const { ctx, p } = await abre(nav, ancho);
    await p.goto(URL_ + '#prueba');
    for (const [, n] of await nombres(p, 'P', 3, (await estado(p)).pid)) await prueba(p, n);
    await p.waitForTimeout(1300); await revisa(p, 'sin letras ' + ancho); await ctx.close();
  }
  sinLetras = false;
  // la franja de la Portada
  if (fs.existsSync(path.join(RAIZ, 'reports', 'portada', 'panel.html'))) for (const ancho of [1280, 390, 360]) {
    for (const [dia, frase] of [['2026-12-22', 'uno de Primera'], ['2026-12-23', 'una leyenda de la Liga']]) {
      const { ctx, p } = await abre(nav, ancho);
      await p.clock.install({ time: new Date(dia + 'T11:00:00+01:00') });
      await p.goto(URL_ + 'portada'); await p.clock.resume();
      const f = p.locator('a.qf'); await f.scrollIntoViewIfNeeded(); await p.evaluate(() => document.fonts.ready); await p.waitForTimeout(1200);
      const c = await f.boundingBox();
      comprueba(c.height <= (ancho > 900 ? 126 : 150), 'alto de la franja ' + c.height);
      comprueba((await p.textContent('.qf-l')) === 'Hoy, ' + frase + '. Ocho intentos.', 'frase del día ' + dia);
      comprueba((await f.getAttribute('href')).includes('PJ5oLTjJnQXV4jo3oVnAmp'), 'enlace de la franja');
      if (dia === '2026-12-23') { await p.evaluate(() => { const e = document.querySelector('a.qf'); scrollTo(0, e.getBoundingClientRect().top + scrollY - 330); }); await p.waitForTimeout(900); await foto(p, ancho + '-30-portada'); }
      await ctx.close();
    }
  }
  await nav.close();
  comprueba(!errores.length, 'errores de página ' + JSON.stringify([...new Set(errores)]));
  console.log(ok + ' bien, ' + mal + ' mal');
})();
