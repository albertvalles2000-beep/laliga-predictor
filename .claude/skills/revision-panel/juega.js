// «Juegos del día» de punta a punta. Desde la raíz del repositorio:
//   LAB_JUEGOS_PRUEBA=1 python -m futbol juegos && node .claude/skills/revision-panel/juega.js [azar|compara|diario|retos|capturas] [carpeta]
// Sin nada, las cuatro primeras a la vez (alrededor de un minuto). Juega con gente que no está en el calendario (reports/juegos/
// prueba.html); la partida de verdad (panel.html) solo se usa en «diario» y no imprime quién era el escondido.
const { chromium } = require('playwright'), fs = require('fs'), path = require('path');
const DIR = path.resolve(__dirname, '..', '..', '..', 'reports', 'juegos'), LETRAS = process.env.LETRAS || '';
const parte = process.argv[2] || 'todo', CAP = path.resolve(process.argv[3] || 'capturas-juegos');
const PRUEBA = fs.readFileSync(path.join(DIR, 'prueba.html'), 'utf8'), REAL = fs.readFileSync(path.join(DIR, 'panel.html'), 'utf8');
let mal = 0; const ve = (ok, que) => { if (!ok) mal++; console.log((ok ? '✓ ' : '✗ ') + que); };
if (REAL.includes('window.__j')) ve(false, 'panel.html lleva el enganche de las pruebas');

async function abre(b, w, h, o = {}) {
  const c = await b.newContext({ viewport: { width: w, height: h }, hasTouch: !!o.t, reducedMotion: o.r ? 'reduce' : 'no-preference' }), p = await c.newPage();
  p.er = []; p.falta = []; p.on('pageerror', e => p.er.push(e.message)); p.on('dialog', d => { p.er.push('dialog'); d.dismiss(); });
  await p.route('**/*', r => {
    const u = r.request().url(), m = u.match(/^http:\/\/j\.test\/fotos\/([\w.-]+)$/);
    if (u.startsWith('data:')) return r.continue();
    if (LETRAS && u.includes('/letras/')) return r.fulfill({ contentType: 'font/woff2', headers: { 'access-control-allow-origin': '*' }, body: fs.readFileSync(path.join(LETRAS, u.split('/').pop())) });
    if (u.includes('fonts.googleapis')) return LETRAS ? r.fulfill({ contentType: 'text/css', body: fs.readFileSync(path.join(LETRAS, 'local.css')) }) : r.abort();
    if (m) { const f = path.join(DIR, 'fotos', m[1]); if (fs.existsSync(f)) return r.fulfill({ contentType: 'image/webp', body: fs.readFileSync(f) }); p.falta.push(m[1]); return r.abort(); }
    if (u.startsWith('http://j.test/')) return r.fulfill({ contentType: 'text/html; charset=utf-8', body: o.real ? REAL : PRUEBA });
    return r.abort();
  });
  if (o.hora) await p.clock.install({ time: new Date(o.hora) });
  if (o.ls) await p.addInitScript(l => { if (!sessionStorage.x) { sessionStorage.x = 1; for (const k in l) localStorage.setItem(k, JSON.stringify(l[k])); } }, o.ls);
  await p.goto('http://j.test/' + (o.h || '')); await p.evaluate(() => document.fonts.ready); if (o.hora) await p.clock.runFor(300); else await p.waitForTimeout(o.r ? 100 : 900);
  return p;
}
const hoy = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Madrid' }).format(new Date()), masDias = (f, n) => new Date(Date.parse(f) + n * 864e5).toISOString().slice(0, 10);
const cod = f => Math.round(Date.parse(f) / 864e5).toString(36), nom = s => [...s].map(c => /[A-Za-z0-9]/.test(c) ? c : '-' + c.charCodeAt(0).toString(36).padStart(2, '0')).join('');

// textos que se salen o se tapan: toda la gente de prueba, las cinco pistas y los dos finales, y 21 días de duelos
async function azar(b, w, h) {
  const p = await abre(b, w, h, { r: 1 });
  const r = await p.evaluate(async () => {
    const Q = document.getElementById('qm'), mal = {}, M = (k, x) => { (mal[k] = mal[k] || []).push(x); }, R = e => e.getBoundingClientRect(), W = Q.clientWidth, mov = W <= 640; let n = 0;
    const cuadro = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    for (const x of __j.prueba) {
      for (let k = 0; k < 5; k++) {
        __j.pon(x, Array(k).fill('')); __j.es(); await cuadro(); if (/undefined|NaN|null/.test(Q.innerText)) M('texto', x.n);
        const q = R(Q), cs = getComputedStyle(Q), cb = parseFloat(cs.getPropertyValue('--cb')), bar = parseFloat(cs.getPropertyValue('--bar')), g = Q.querySelector('.ab .gr'), a = +Q.querySelector('.ab').dataset.i, gb = R(g.querySelector('b') || g.querySelector('.le')), th = Q.querySelector('.pr h2'), h = R(th);
        if (a !== k) M('abierta', x.n); if (gb.width > (mov ? W - 31 : W * .41)) M('ancho' + k, x.n); if (h.top < q.top || h.bottom > q.top + cb + 1 || h.right > q.right - 8 || R(g).top < q.top + cb) M('título' + k, x.n); if (R(g).bottom > R(Q.querySelector('.ba')).top) M('abajo' + k, x.n);
        if (mov) { const y0 = q.top + cb, H = q.height - cb - bar, d = k * 15.5; if (R(g).top < y0 + H * (d + 2) / 100 - 6 || R(g).bottom > y0 + H * (d + 36) / 100 + 14) M('franja' + k, x.n); }
        Q.querySelectorAll('.vi:not(.ab) .ch').forEach(c => { const z = R(c); if (mov ? z.right > q.right - 8 : z.width > W * .135 - 20) M('corta', x.n); }); n++;
      }
      for (const fin of [1, 2]) {
        __j.pon(x, ['', '']); __j.G().es.fin = fin; __j.es(); await cuadro(); const q = R(Q), nm = R(Q.querySelector('.nm')), ca = R(Q.querySelector('.ca'));
        if (nm.right > q.right - 10) M('nombre', x.n); if (ca.bottom > R(Q.querySelector('.fi')).top || ca.right > q.right) M('carrera', x.n); if (nm.top < R(Q.querySelector('.tg')).bottom) M('etiqueta', x.n);
      }
    }
    const D = JSON.parse(document.getElementById('d').textContent), k = D.k, lee = s => { const b = atob(s), u = new Uint8Array(b.length); for (let i = 0; i < b.length; i++) u[i] = b.charCodeAt(i) ^ k.charCodeAt(i % k.length); return JSON.parse(new TextDecoder().decode(u)); };
    let nd = 0; for (const f in D.dias) { const m = lee(D.dias[f]).mas; if (m.length !== 10) M('duelos', f); for (const d of m) { if (d[1][3] === d[2][3] || d[1][1] === d[2][1] || !D.eq[d[1][1]] || !D.eq[d[2][1]]) M('duelo', f); nd++; } }
    __j.G().mas = []; __j.mas(); for (let i = 0; i < 10; i++) { const q = R(Q); Q.querySelectorAll('.no').forEach(n => { const z = R(n); if (z.left < q.left || z.right > q.right) M('duelo ancho', n.textContent); }); if (/undefined|NaN/.test(Q.innerText)) M('duelo texto', i); Q.querySelector('.l0').click(); const h = R(Q.querySelector('.pr h2')); Q.querySelectorAll('.ci').forEach(c => { if (R(c).top + 8 < h.bottom) M('duelo título', i); }); await new Promise(r => setTimeout(r, 90)); }
    const o = { pistas: n, dias: Object.keys(D.dias).length, duelos: nd }; o.mal = Object.fromEntries(Object.entries(mal).map(([k, v]) => [k, [v.length, ...new Set(v)].slice(0, 5)])); return o;
  });
  ve(!Object.keys(r.mal).length && !p.er.length && !p.falta.length && await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `azar ${w}×${h}: ${JSON.stringify(r)} ${p.er} ${p.falta}`);
}

// la comparación: cada casilla y cada flecha contra los datos, y que nada se salga de su casilla. Con todos los jugadores
// de cada liga como intentos y varios escondidos de prueba en Primera y en leyendas.
async function compara(b, w, h) {
  const p = await abre(b, w, h, { r: 1 });
  const r = await p.evaluate(async () => {
    const mal = {}, M = (k, x) => { (mal[k] = mal[k] || []).push(x); }, D = JSON.parse(document.getElementById('d').textContent), cuadro = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    const metros = n => (n / 100).toFixed(2).replace('.', ','), ver = v => getComputedStyle(v).display !== 'none'; let filas = 0, flechas = 0, verdes = 0, sin = 0;
    for (const t of ['P', 'L']) {
      const bus = D.bus[t], por = new Map(bus.map(x => [x[0], x])), es = __j.prueba.filter(x => x.t === t), paso = Math.max(1, Math.floor(es.length / 4));
      for (const x of es.filter((_, i) => i % paso === 0).slice(0, 4)) {
        const obj = por.get(x.p), ids = bus.map(j => j[0]).filter(id => id !== x.p).concat(x.p);
        __j.pon(x, ids.concat('no-existe', '')); __j.G().es.fin = 1; __j.es(); await cuadro();
        if (!obj) { M('escondido sin datos', x.n); continue; }
        if (x.pa !== (obj[5] === null ? '' : D.pa[obj[5]][0]) || x.c[0][0] !== x.pa || x.po !== (obj[4] === null ? '' : D.ps[obj[4]])) M('pista y comparación', x.n);
        const cab = [...document.querySelectorAll('#ti header > *')].map(c => c.textContent), lis = [...document.querySelectorAll('#ti li')].reverse();
        if (cab.join() !== 'Tus intentos,' + (t === 'P' ? 'Puesto,País,Edad,Altura,Goles' : 'Puesto,País,Nació,Altura,Clubes de LaLiga')) M('cabecera', cab.join());
        if (lis.length !== ids.length) M('filas', lis.length + ' de ' + ids.length);
        lis.forEach((li, n) => {
          const j = por.get(ids[n]), c = [...li.querySelectorAll('i')]; filas++;
          if (li.querySelector('b').textContent !== j[1] || c.length !== 5 || li.matches('.nueva')) return M('fila', j[1]);
          c.forEach((i, k) => {
            const v = j[4 + k], o = obj[4 + k], si = v !== null && (k === 1 ? o !== null && D.pa[v][0] === D.pa[o][0] : v === o), sube = k > 1 && v !== null && o !== null && v !== o ? o > v : null;
            const txt = v === null ? '–' : k === 0 ? D.ps[v] : k === 1 ? D.pa[v][0] : k === 2 ? (t === 'P' ? v + ' años' : String(v)) : k === 3 ? metros(v) + ' m' : String(v);
            const fl = i.querySelector('.fl path'), hay = fl ? fl.getAttribute('d').includes('5.5 6 1') : null;
            if (i.textContent !== txt) M('texto', j[1] + ' ' + k + ' ' + i.textContent + ' / ' + txt);
            if (i.matches('.si') !== si || i.matches('.gris') === si) M('acierto', j[1] + ' ' + k);
            if (hay !== sube) M('flecha', j[1] + ' ' + k);
            flechas += !!fl; verdes += si; sin += v === null;
            const q = i.getBoundingClientRect(); if (i.scrollWidth > i.clientWidth + 1 || [...i.children].filter(ver).some(z => { const a = z.getBoundingClientRect(); return a.left < q.left - .5 || a.right > q.right + .5 || a.top < q.top - .5 || a.bottom > q.bottom + .5; })) M('casilla', j[1] + ' ' + k);
          });
          const nb = li.querySelector('b'); if (nb.scrollWidth > nb.clientWidth + 1) M('nombre', j[1]);
        });
        document.querySelectorAll('#ti header span').forEach(s => { if (s.scrollWidth > s.clientWidth + 1) M('cabecera ancha', s.textContent); });
        const ti = document.getElementById('ti'), tr = ti.getBoundingClientRect(); if (ti.scrollWidth > ti.clientWidth || tr.left < -.5 || tr.right > innerWidth + .5) M('bloque ancho', x.n);
      }
    }
    __j.hub(); if (!document.getElementById('ti').hidden) M('entrada', 'salen los intentos'); __j.G().mas = []; __j.mas(); if (!document.getElementById('ti').hidden) M('duelos', 'salen los intentos');
    const o = { filas, flechas, verdes, sin }; o.mal = Object.fromEntries(Object.entries(mal).map(([k, v]) => [k, [v.length, ...new Set(v)].slice(0, 5)])); return o;
  });
  ve(!Object.keys(r.mal).length && !p.er.length && r.filas > 0 && r.flechas > 0 && r.verdes > 0, `comparación ${w}×${h}: ${JSON.stringify(r)} ${p.er}`);
}

// una partida al día en la página de verdad: recargar a medias, repetir, volver atrás, medianoche de Madrid
async function diario(b) {
  await Promise.all([(async () => {
    const p = await abre(b, 390, 780, { real: 1, t: 1 }), G = () => p.evaluate(() => JSON.parse(localStorage.getItem('asp-juegos') || '{}'));
    const toca = async n => { for (let i = 0; i < n; i++) { await p.touchscreen.tap(195, 600); await p.waitForTimeout(2650); } };
    await p.touchscreen.tap(195, 500); await p.waitForTimeout(1500); ve(await p.evaluate(() => location.hash) === '#quien-mas', 'se entra tocando la mitad');
    await toca(3); await p.reload(); await p.waitForTimeout(900); ve(await p.evaluate(() => document.querySelector('.rc b').textContent) === '4', 'al recargar va por el cuarto duelo');
    await toca(7); const n = (await G()).mas.reduce((a, b) => a + b, 0); await p.reload(); await p.waitForTimeout(900); await p.touchscreen.tap(195, 200); await p.waitForTimeout(300);
    ve((await G()).mas.length === 10 && (await p.evaluate(() => document.querySelector('.fi p').innerText)).toLowerCase().startsWith(n + ' de 10'), 'con los diez jugados no se repite');
    await p.goBack(); await p.waitForTimeout(700); ve(await p.evaluate(() => document.getElementById('qm').classList.contains('hub')), 'atrás lleva a la entrada');
    await p.evaluate(() => { location.hash = '#quien-es'; }); await p.waitForTimeout(900);
    // un intento que no es (sin decir quién es el escondido): la fila sigue al recargar y no sale en la entrada
    const otro = await p.evaluate(() => { const D = JSON.parse(document.getElementById('d').textContent), b = atob(D.dias[new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Madrid' }).format(new Date())]), es = JSON.parse(new TextDecoder().decode(Uint8Array.from(b, (c, i) => c.charCodeAt(0) ^ D.k.charCodeAt(i % D.k.length)))).es, por = D.bus[es.t]; return por.find(x => x[0] !== es.p && por.filter(y => y[1] === x[1]).length === 1 && !por.some(y => y[1] !== x[1] && y[1].includes(x[1])))[1]; });
    await p.fill('#q', otro); await p.press('#q', 'Enter'); await p.waitForTimeout(1500);
    const filas = () => p.evaluate(() => [...document.querySelectorAll('#ti li:not(.va) > b')].map(b => b.textContent).join('|'));
    ve(await filas() === otro && await p.evaluate(() => document.activeElement.id !== 'q' && document.getElementById('voz').textContent.startsWith('No es ') && /Pista 2/.test(document.getElementById('voz').textContent) && !!document.querySelector('#ti li.nueva')), 'el fallo deja su fila, cierra el teclado y lo dice');
    await p.reload(); await p.waitForTimeout(900); ve(await filas() === otro && !await p.$('#ti li.nueva'), 'al recargar la fila sigue, sin animación');
    await p.click('#ir'); await p.waitForTimeout(600); ve(!await p.isVisible('#ti'), 'en la entrada no salen los intentos'); await p.evaluate(() => { location.hash = '#quien-es'; }); await p.waitForTimeout(900);
    for (let i = 0; i < 4; i++) { await p.click('.ot'); await p.waitForTimeout(800); }
    await p.waitForTimeout(1200); await p.reload(); await p.waitForTimeout(800); ve(await p.evaluate(() => document.querySelector('.tg').textContent === 'Se te escapó' && !document.querySelector('.ba')), 'rendido, tampoco se repite'); ve(await filas() === otro, 'y con la partida acabada la fila sigue');
    ve(!p.er.length && !p.falta.length, 'sin errores ' + p.er + p.falta);
  })(), (async () => {
    const f = hoy(), m = masDias(f, 1), hace = +new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Madrid', hour: '2-digit', hourCycle: 'h23' }).format(new Date(f + 'T12:00:00Z')) - 12;
    const p = await abre(b, 1280, 800, { real: 1, r: 1, hora: new Date(Date.parse(m) - hace * 36e5 - 1e4).toISOString(), ls: { 'asp-juegos': { f, es: { i: ['1', '2'], fin: 1 }, mas: [1, 1, 1, 1, 1, 1, 1, 1, 0, 0], n: 3, u: f } } });
    const t = () => p.evaluate(() => document.getElementById('qm').innerText + document.getElementById('pie').innerText), a = await t(); await p.clock.runFor(12000); const d = await t();
    ve(/8 de 10/i.test(a) && /3 días seguidos/.test(a) && !/8 de 10/i.test(d) && /jugar/i.test(d), 'a medianoche de Madrid salen los dos nuevos'); await p.evaluate(() => { location.hash = '#quien-mas'; }); await p.clock.runFor(300); await p.click('.l0'); ve((await p.evaluate(x => JSON.parse(localStorage.getItem('asp-juegos')).h[x], f) || [])[0] === 2, 'y el resultado de ayer se guarda para los retos');
  })()]);
}

// los enlaces de reto: el normal, los raros, el propio, el de ayer; y mandar el resultado
async function retos(b) {
  const H = hoy(), yo = { f: H, es: { i: ['1', '2'], fin: 1 }, mas: [1, 1, 1, 1, 1, 1, 1, 1, 0, 0], n: 1, u: H }, luis = { yo: 'Luis', d: {} }, s8 = parseInt('1111111100', 2).toString(36);
  const caso = async (que, h, ls, bien, dias = 0) => { const p = await abre(b, 390, 780, { h, ls, r: 1, hora: masDias(H, dias) + 'T10:00:00Z' }); const r = await p.evaluate(() => ({ tg: document.querySelector('.hub .tg')?.textContent || '', am: [...document.querySelectorAll('#am section')].map(s => s.innerText.replace(/\s*\n\s*/g, '|')), A: JSON.parse(localStorage.getItem('asp-amigos') || '{"d":{}}').d })); ve(!p.er.length && await bien(r, p), que + (p.er.length ? ' ' + p.er : '')); await p.context().close(); };
  const nada = r => !r.tg && !r.am.length;
  await Promise.all([
    caso('un reto', `#reto-${cod(H)}-3-ov-Marta`, {}, r => r.tg === 'Marta te reta' && /MARTA\|A la tercera\|9 de 10\|TÚ\|Por jugar\|Por jugar/.test(r.am[0])),
    caso('un nombre con etiquetas no se ejecuta', `#reto-${cod(H)}-3-ov-${nom('<img src=x>')}`, {}, async (r, p) => r.tg === '<img src=x> te reta' && !await p.evaluate(() => document.querySelector('#am img,.tg *'))),
    ...[['de mañana', `${cod(masDias(H, 1))}-3-ov-Marta`], ['con duelos de más', `${cod(H)}-3-zz-Marta`], ['basura', 'hola'], ['sin nada jugado', `${cod(H)}-0-x-Marta`]].map(([q, c]) => caso('reto ' + q + ': no hace nada', '#reto-' + c, {}, nada)),
    caso('mi propio enlace no me reta', `#reto-${cod(H)}-2-${s8}-Luis`, { 'asp-juegos': yo, 'asp-amigos': luis }, nada), caso('ni a medias', `#reto-${cod(H)}-2-x-Luis`, { 'asp-juegos': yo, 'asp-amigos': luis }, nada),
    caso('el de ayer, si jugué ayer', `#reto-${cod(H)}-3-ov-Marta`, { 'asp-juegos': yo, 'asp-amigos': luis }, r => /^El reto de Marta era del/.test(r.tg) && /LUIS\|A la segunda\|8 de 10/.test(r.am[0]), 1),
    caso('el de hace un mes', `#reto-${cod(masDias(H, -30))}-3-ov-Marta`, {}, r => /^El reto de Marta era del/.test(r.tg) && !r.am.length),
    caso('el mismo amigo dos veces, una fila', `#reto-${cod(H)}-3-ov-Marta`, { 'asp-juegos': yo, 'asp-amigos': { yo: '', d: { [H]: [['Marta', 3, null]], [masDias(H, -12)]: [['Viejo', 3, null]] } } }, r => JSON.stringify(r.A) === JSON.stringify({ [H]: [['Marta', 3, 895]] })),
    caso('mandar el resultado', '', { 'asp-juegos': yo }, async (r, p) => {
      await p.click('#cop'); await p.click('#shc'); if (await p.evaluate(() => document.activeElement.id) !== 'shn') return false;      // sin nombre no se manda
      await p.fill('#shn', '  José  Ángel '); await p.evaluate(() => Object.defineProperty(navigator, 'clipboard', { value: { writeText: () => Promise.reject(new Error('no')) } })); await p.click('#shc'); await p.clock.runFor(200);
      const t = await p.evaluate(() => document.querySelector('#sh textarea').value), w = await p.evaluate(() => decodeURIComponent(document.querySelector('#shw').href.split('text=')[1])); await p.keyboard.press('Escape');
      if (!t.includes(`#reto-${cod(H)}-2-${s8}-${nom('José Ángel')}`) || t !== w || t.split('\n').length !== 4 || await p.evaluate(() => document.querySelector('#sh').open)) return false;
      const q = await abre(b, 390, 780, { h: t.slice(t.indexOf('#reto')), r: 1, hora: H + 'T10:00:00Z' }), z = await q.evaluate(() => document.querySelector('.hub .tg').textContent); return z === 'José Ángel te reta';
    }),
    caso('sin jugar no hay nada que mandar', '', {}, async (r, p) => !await p.isVisible('#cop')),
  ]);
}

async function capturas(b) {
  fs.mkdirSync(CAP, { recursive: true });
  await Promise.all([[1280, 800], [390, 780]].map(async ([w, h]) => {
    const p = await abre(b, w, h, { h: `#reto-${cod(hoy())}-3-${parseInt('1101110110', 2).toString(36)}-Marta` }), s = n => p.screenshot({ path: path.join(CAP, `${w}_${n}.png`) }), a = (h, ms) => p.evaluate(x => { location.hash = x; }, h).then(() => p.waitForTimeout(ms));
    await s('1-reto'); await p.evaluate(() => __j.pon(__j.prueba.filter(x => x.t === 'P' && /^Desde/.test(x.c[2][0]) && x.fi.length > 4)[1], [])); await a('#quien-es', 1400); await s('2-pista1'); await p.click('.ot'); await p.waitForTimeout(1100); await p.click('.ot'); await p.waitForTimeout(1200); await s('3-pista3');
    await p.fill('#q', await p.evaluate(() => __j.ES().n)); await p.waitForTimeout(150); await p.keyboard.press('Enter'); await p.waitForTimeout(2300); await s('4-final');
    await a('#quien-mas', 1000); await s('5-duelo'); await p.evaluate(() => { const G = __j.G(); while (G.mas.length < 9) G.mas.push(G.mas.length === 2 ? 0 : 1); __j.mas(); }); await p.waitForTimeout(600); await p.evaluate(() => document.querySelector('.l' + __j.gana(__j.MAS()[9])).click()); await p.waitForTimeout(3000); await s('6-final');
    await p.click('[data-sh]'); await p.fill('#shn', 'Luis'); await p.waitForTimeout(500); await s('7-compartir'); await p.click('.sh .x'); await a('#juegos', 900); await p.evaluate(() => scrollTo(0, 9999)); await p.waitForTimeout(500); await s('8-tabla'); ve(!p.er.length, 'capturas ' + w + ' ' + p.er);
  }));
  console.log('Capturas en ' + CAP);
}

(async () => {
  const b = await chromium.launch(), T = { azar: () => Promise.all([[1280, 800], [768, 900], [390, 780], [340, 640]].map(x => azar(b, ...x))), compara: () => Promise.all([[1280, 800], [390, 780], [360, 740]].map(x => compara(b, ...x))), diario: () => diario(b), retos: () => retos(b), capturas: () => capturas(b) };
  await Promise.all(parte === 'todo' ? [T.azar(), T.compara(), T.diario(), T.retos()] : [T[parte]()]); await b.close(); console.log(mal ? mal + ' mal' : 'Todo bien'); process.exit(mal ? 1 : 0);
})();
