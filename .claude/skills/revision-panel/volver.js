// «Volver» y el botón Atrás en un panel de liga (22/12/2026). Uso:
//   node .claude/skills/revision-panel/volver.js <carpeta reports/x> <panel.html> <salida.json> [movil]
// Desde cada pestaña y cada clase de ficha entra por un enlace de cada clase, pulsa «Volver» y después Atrás, y comprueba
// que se llega a la misma página, pestaña, jornada y altura (margen de 8 px) y que el texto del enlace dice adónde va.
// Al final, las cadenas (varios saltos, recargar, enlace directo, doble toque, historial sin replaceState, iframe).
// SOLO=<trozo> limita los orígenes; PARTE=matriz|cadenas hace solo una de las dos.
const { chromium } = require('playwright');
const path = require('path'), fs = require('fs');
const [ROOT, PANEL, OUT, MOV] = process.argv.slice(2);
const SOLO = process.env.SOLO || '', PARTE = process.env.PARTE || '', M = 8, HILOS = 3;
const BASE = 'http://lab.test/panel.html';
const html = '<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">' + fs.readFileSync(PANEL, 'utf8');
const errs = new Set(), tiempos = { abrir: [], volver: [], atras: [] };

async function pagina(b, opts = {}) {
  const c = await b.newContext({ viewport: MOV ? { width: 390, height: 800 } : { width: 1280, height: 850 }, isMobile: !!MOV, hasTouch: !!MOV, reducedMotion: opts.mov ? 'no-preference' : 'reduce' });
  if (opts.init) await c.addInitScript(opts.init);
  const p = await c.newPage();
  p.on('pageerror', e => { if (!/claude is not defined/.test(e.message)) errs.add(e.message.slice(0, 160)); });
  await p.route('http://lab.test/**', r => {
    const u = decodeURIComponent(new URL(r.request().url()).pathname);
    if (u === '/panel.html') return r.fulfill({ contentType: 'text/html; charset=utf-8', body: html });
    if (u === '/' || u === '/marco.html') return r.fulfill({ contentType: 'text/html; charset=utf-8', body: u === '/' ? '<!doctype html><title>Portada</title><a id=ir href="/panel.html">ir</a>' : '<!doctype html><style>body{margin:0}iframe{border:0;width:100vw;height:100vh}</style><iframe src="/panel.html"></iframe>' });
    const f = path.join(ROOT, u);
    if (!fs.existsSync(f)) return r.abort();
    r.fulfill({ path: f });
  });
  return p;
}
const listo = async p => { await p.waitForFunction(() => document.readyState === 'complete'); await p.waitForTimeout(250); };
const carga = async (p, h) => { await p.goto('about:blank'); await p.goto(BASE + (h ? '#' + h : '')); await listo(p); };

// lo que se ve: página, pestaña, jornada y altura
const ESTADO = () => {
  const d = [...document.getElementsByClassName('detail')].find(x => !x.hidden);
  const v = [...document.querySelectorAll('.view')].find(x => !x.hidden && x.offsetParent);
  const f = d && d.querySelector('.fnav [aria-selected="true"]'), s = k => { const e = document.getElementById(k); return e ? e.value : null; };
  return { hash: location.hash, det: d ? d.id : null, vista: d ? null : (v ? v.dataset.view : null), ft: f ? f.dataset.ft : null,
    jsel: d ? null : s('jsel'), asel: d ? null : s('asel'), y: Math.round(scrollY) };
};
const estado = (p, f = p) => f.evaluate(ESTADO);
const igual = (a, b) => a.det === b.det && a.vista === b.vista && a.hash === b.hash && a.ft === b.ft && a.jsel === b.jsel && a.asel === b.asel && Math.abs(a.y - b.y) <= M;
const dif = (a, b) => {
  if (a.det !== b.det || a.vista !== b.vista || a.hash !== b.hash) return 'va a ' + (b.det || b.vista) + ' ' + b.hash;
  const F = [];
  if (a.ft !== b.ft) F.push('pestaña ' + a.ft + '→' + b.ft);
  if (a.jsel !== b.jsel || a.asel !== b.asel) F.push('jornada ' + a.jsel + '/' + a.asel + '→' + b.jsel + '/' + b.asel);
  if (Math.abs(a.y - b.y) > M) F.push('altura ' + a.y + '→' + b.y);
  return F.join('; ');
};
// espera a estar como `quiero` (dos lecturas seguidas) y devuelve la última
async function asienta(p, quiero, max = 2500) {
  const t0 = Date.now(); let bien = 0, e, t = null;
  while (Date.now() - t0 < max) {
    e = await estado(p);
    if (igual(quiero, e)) { if (t === null) t = Date.now() - t0; if (++bien >= 4) break; } else bien = 0;
    await p.waitForTimeout(70);
  }
  return { e, t };
}
// cómo tiene que decir «Volver» desde donde se está ahora
const ESPERADO = () => {
  const d = [...document.getElementsByClassName('detail')].find(x => !x.hidden);
  if (!d) { const v = [...document.querySelectorAll('.view')].find(x => !x.hidden && x.offsetParent);
    return 'Volver ' + ({ jornada: 'a la jornada', apuestas: 'a Apuestas', temporada: 'a Temporada', estadisticas: 'a Estadísticas', equipos: 'a Equipos', interno: 'a Interno' })[v.dataset.view]; }
  if (d.id === 'jugador-ver') return 'Volver ' + (window.LF_J ? 'a la jugadora' : 'al jugador');
  const c = d.classList;
  if (c.contains('coach')) return 'Volver al entrenador';
  if (c.contains('team')) { const h = d.querySelector('h2'), n = h.querySelector('.nm-ct') || h; return 'Volver ' + (d.dataset.al || 'a ' + n.textContent.trim()); }   // «al Barça», «a la Real Sociedad»
  if (c.contains('ref')) return 'Volver al árbitro';
  if (c.contains('cpa')) return 'Volver a Cómo puede acabar';
  return 'Volver al partido';
};
const TEXTO = () => { const d = [...document.getElementsByClassName('detail')].find(x => !x.hidden); if (!d) return null;
  const a = [...d.querySelectorAll(':scope > a.back')]; return a.map(x => x.textContent.replace('←', '').replace(/\s+/g, ' ').trim()); };
// enlaces a fichas que se ven, uno de cada clase (destino + bloque en el que está)
const ENLACES = () => {
  const T = h => /^#j[\/-]/.test(h) ? 'jugador' : h.startsWith('#ent-') ? 'entrenador' : h.startsWith('#t-') ? 'equipo' : h.startsWith('#ar-') ? 'árbitro'
    : /^#(a\/|x-)/.test(h) ? 'archivo' : /^#(p|cr|f)-/.test(h) ? 'partido' : h === '#como-acaba' ? 'cómo acaba' : null;
  const vis = e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden';
  const seen = {}; let n = 0;
  document.querySelectorAll('[data-vp]').forEach(e => e.removeAttribute('data-vp'));
  document.querySelectorAll('a[href^="#"],.crl[data-t]').forEach(a => {
    if (a.closest('a.back,.tabs,.pil,.abar,.ab-top,.appbar,[hidden]') || !vis(a)) return;
    const h = a.matches('.crl') ? '#' + a.dataset.t : a.getAttribute('href'), t = T(h); if (!t) return;
    const d = [...document.getElementsByClassName('detail')].find(x => !x.hidden); if (d && h === '#' + d.id) return;   // a sí misma
    const s = a.closest('section[class]:not(.detail):not(.view),div.panel,div.jh,[class*="-w"]');
    const k = t + '|' + (typeof a.className === 'string' ? a.className.split(' ')[0] : '') + '|' + (s ? String(s.className).split(' ').slice(0, 2).join('.') : '');
    if (seen[k]) return; seen[k] = { n, t, h, cl: k }; a.setAttribute('data-vp', n++);
  });
  return Object.values(seen);
};
const NAV = () => { for (const t of ['wheel', 'mousedown']) dispatchEvent(new Event(t)); };
// deja el enlace a media pantalla y devuelve cómo se ve
async function apunta(p, sel) {
  const ok = await p.evaluate(([s, nav]) => { const a = document.querySelector(s); if (!a) return false; dispatchEvent(new Event('mousedown')); a.scrollIntoView({ block: 'center', behavior: 'instant' }); return true; }, [sel]);
  if (!ok) return null;
  // en la lista de Jornada el primer toque abre el cartel del partido (futbol/fila_abre.py): se abre y se vuelve a centrar
  if (await p.evaluate(s => { const a = document.querySelector(s); if (!window.LabFila || !a.matches('a.fx') || !window.LabFila.es(a) || a.getAttribute('aria-expanded') === 'true') return false; a.click(); return true; }, sel)) {
    await p.waitForTimeout(900);
    await p.evaluate(s => { dispatchEvent(new Event('mousedown')); document.querySelector(s).nextElementSibling.scrollIntoView({ block: 'center', behavior: 'instant' }); }, sel);
  }
  await p.waitForTimeout(100);
  return estado(p);
}
async function pulsa(p, sel, antes) {
  const t0 = Date.now();
  await p.evaluate(s => { let a = document.querySelector(s); if (window.LabFila && a.matches('a.fx') && window.LabFila.es(a)) a = a.nextElementSibling.querySelector('a.fa-go');   // el paso de la fila: «Ver el partido»
    if (a.click) a.click(); else a.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true })); }, sel);   // los enlaces dentro de un SVG no tienen click()
  let d;
  while (Date.now() - t0 < 2500) { d = await estado(p); if (d.det !== antes.det || d.vista !== antes.vista || d.hash !== antes.hash) break; await p.waitForTimeout(50); }
  const abierto = d.det !== antes.det || d.vista !== antes.vista || d.hash !== antes.hash;
  if (abierto) tiempos.abrir.push(Date.now() - t0);
  await p.waitForFunction(() => !document.querySelector('.detail:not([hidden]) > p.note:only-child'), null, { timeout: 4000 }).catch(() => {});
  await p.waitForTimeout(120);
  return abierto ? estado(p) : null;
}
const volver = p => p.evaluate(() => { const d = [...document.getElementsByClassName('detail')].find(x => !x.hidden), a = d && d.querySelector(':scope > a.back'); if (a) a.click(); return !!a; });

// ---------------------------------------------------------------- matriz: cada origen, un enlace de cada clase
async function prepara(p, o) {
  if (!p._cargada) { await carga(p, ''); p._cargada = true; }
  const h = o.h || '';
  await p.evaluate(h => { dispatchEvent(new Event('mousedown')); if (location.hash !== '#' + h) location.hash = h; else scrollTo(0, 0); }, h);
  await p.waitForTimeout(350);
  if (o.ft) {
    const ok = await p.evaluate(t => { const d = [...document.getElementsByClassName('detail')].find(x => !x.hidden); const b = d && d.querySelector('.fnav [data-ft="' + t + '"]'); if (!b || b.hidden) return false; b.click(); return true; }, o.ft);
    if (!ok) return false;
    await p.waitForTimeout(200);
  }
  if (o.jornada) { await p.selectOption('#jsel', o.jornada).catch(() => {}); await p.waitForTimeout(200); }
  return true;
}
const nombre = o => o.h + (o.ft ? '@' + o.ft : '') + (o.jornada ? '@J' + o.jornada : '');
async function origen(p, o, res) {
  if (!await prepara(p, o)) return;
  const marcas = (await p.evaluate(ENLACES)).slice(0, 26);
  let sucio = false;
  for (const m of marcas) {
    const r = { o: nombre(o), t: m.t, b: m.cl, h: m.h, volver: '', nav: '' };
    try {
      const sel = '[data-vp="' + m.n + '"]';
      if (sucio) { p._cargada = false; if (!await prepara(p, o)) break; await p.evaluate(ENLACES); sucio = false; }
      for (const modo of ['volver', 'nav']) {
        const antes = await apunta(p, sel);
        if (!antes) { r.fallo = 'no está'; break; }
        const esp = await p.evaluate(ESPERADO);
        const dest = await pulsa(p, sel, antes);
        if (!dest) { r.fallo = 'no abre'; break; }
        const F = [];
        if (modo === 'volver') {
          if (dest.det && dest.det !== 'como-acaba' && dest.y > M) F.push('no abre arriba (' + dest.y + ')');
          const tx = dest.det ? await p.evaluate(TEXTO) : null;
          if (dest.det) {
            r.et = tx && tx[0];
            if (!tx || !tx.length) F.push('sin Volver');
            else if (tx.some(x => x !== esp)) F.push('dice «' + tx.join('» y «') + '» y va a «' + esp + '»');
            if (!await volver(p)) F.push('sin Volver');
          } else await p.evaluate(() => history.back());
        } else await p.evaluate(() => history.back());
        const { e, t } = await asienta(p, antes);
        if (t !== null) tiempos[modo === 'volver' ? 'volver' : 'atras'].push(t);
        const d = dif(antes, e); if (d) { F.push(d); sucio = true; }
        r[modo] = F.join('; ');
        await p.waitForTimeout(150);
      }
    } catch (e) { r.fallo = e.message.slice(0, 140); sucio = true; }
    if (r.fallo) sucio = true;
    res.push(r);
  }
  console.log(nombre(o), marcas.length, 'enlaces; mal Volver', res.filter(x => x.o === nombre(o) && x.volver).length, 'mal Atrás', res.filter(x => x.o === nombre(o) && x.nav).length);
}
async function fichas(p) {
  await carga(p, ''); p._cargada = true;
  return p.evaluate(() => {
    const ids = [...document.querySelectorAll('template[data-sec],section.detail[id]')].map(x => x.dataset.sec || x.id);
    const liga = !!window.LF_J;
    const enlace = re => { const a = [...document.querySelectorAll('.view a[href^="#"]')].map(x => x.getAttribute('href').slice(1)).find(h => re.test(h) && ids.includes(h)); return a || ids.find(x => re.test(x)); };
    const con = (re, ft) => ids.filter(x => re.test(x)).reverse().slice(0, 200).find(x => { const s = window.LabSec ? window.LabSec(x) : document.getElementById(x); const tiene = !!s.querySelector('.fnav [data-ft="analisis"], .fnav [data-ft="cronica"]'); return tiene === ft; });
    const jug = document.querySelector('a[href^="#j/"],a[href^="#j-"]');
    const out = { eq: enlace(/^t-/), ent: enlace(/^ent-/), ar: enlace(/^ar-/), jug: jug ? jug.getAttribute('href').slice(1) : null, acaba: ids.includes('como-acaba') ? 'como-acaba' : null };
    if (liga) { const f = ids.filter(x => /^f-/.test(x)); out.partidos = [enlace(/^f-/), f[0], f[f.length - 1]]; }
    else {
      const prox = [...document.querySelectorAll('.view a[href^="#p-"]')].map(x => x.getAttribute('href').slice(1)).find(h => !/-final$/.test(h) && ids.includes(h));
      out.partidos = [prox || ids.find(x => /^p-/.test(x) && !/-final$/.test(x)), con(/^p-.*-final$/, true), con(/^p-.*-final$/, false), ids.find(x => /^cr-/.test(x))];
    }
    const js = document.getElementById('jsel');
    out.jornadas = js ? [...js.options].map(x => x.value) : [];
    return out;
  });
}
function origenes(F) {
  const O = [];
  for (const v of ['jornada', 'apuestas', 'temporada', 'estadisticas', 'equipos']) O.push({ h: 'v-' + v });
  if (F.jornadas.length > 3) O.push({ h: 'v-jornada', jornada: F.jornadas[Math.min(11, F.jornadas.length - 3)] });
  for (const h of [F.eq, F.ent, F.ar, F.jug, F.acaba]) if (h) O.push({ h });
  // cada partido tal cual se abre (las fichas cortas y las de Liga F no tienen pestañas) y en cada una de sus pestañas
  for (const h of [...new Set(F.partidos)]) if (h) { O.push({ h }); if (!/^f-/.test(h)) for (const ft of ['analisis', 'cronica', 'apuestas', 'mercados', 'clasif']) O.push({ h, ft }); }
  return O.filter(o => !SOLO || nombre(o).includes(SOLO));
}

// ---------------------------------------------------------------- cadenas
async function cadenas(b, F) {
  const out = [];
  const liga = F.partidos[0] && /^f-/.test(F.partidos[0]);
  const anota = (c, fallos) => { out.push({ cadena: c, mal: fallos.filter(Boolean).join(' | ') }); console.log(c, '→', fallos.filter(Boolean).join(' | ') || 'bien'); };
  const lista = [];
  const una = (nom, fn, opts) => lista.push(async () => { const p = await pagina(b, opts); try { anota(nom, await fn(p)); } catch (e) { anota(nom, ['no se pudo: ' + e.message.split('\n')[0].slice(0, 200)]); } await p.context().close(); });
  // marca el primer enlace visible que case
  const marca = (p, re) => p.evaluate(re => { document.querySelectorAll('[data-vc]').forEach(x => x.removeAttribute('data-vc'));
    const raiz = [...document.getElementsByClassName('detail')].find(x => !x.hidden) || document;
    const a = [...raiz.querySelectorAll('a[href^="#"]')].find(a => new RegExp(re).test(a.getAttribute('href')) && !a.closest('a.back,.tabs,.pil,.appbar,[hidden]') && a.getClientRects().length && getComputedStyle(a).visibility !== 'hidden');
    if (!a) return false; a.setAttribute('data-vc', '1'); return true; }, re);
  // baja por los enlaces y deshace con «Volver» (o lo que diga `como`), comprobando cada paso
  const baja = async (p, pasos) => {
    const pila = [];
    for (const re of pasos) {
      if (!await marca(p, re)) throw new Error('no hay enlace ' + re);
      const antes = await apunta(p, '[data-vc]'); const esp = await p.evaluate(ESPERADO);
      if (!await pulsa(p, '[data-vc]', antes)) throw new Error('no abre ' + re);
      pila.push({ antes, esp });
    }
    return pila;
  };
  const sube = async (p, pila, como = 'volver') => {
    const F = [];
    while (pila.length) {
      const { antes, esp } = pila.pop();
      const tx = await p.evaluate(TEXTO);
      if (como === 'volver') { if (tx && tx[0] !== esp) F.push('dice «' + tx[0] + '» y no «' + esp + '»'); await volver(p); } else await p.evaluate(() => history.back());
      const { e } = await asienta(p, antes); F.push(dif(antes, e));
      await p.waitForTimeout(500);
    }
    return F;
  };
  const P = F.partidos[0], JUG = '^#j[/-]', EQ = '^#t-', ENT = '^#ent-';
  const abreP = async p => { await carga(p, P); if (!liga) await p.evaluate(() => document.querySelector('.detail:not([hidden]) .fnav [data-ft="analisis"]').click()); await p.waitForTimeout(400); };
  const larga = liga ? [JUG, EQ, JUG] : [JUG, EQ, ENT];
  const primero = async p => { await abreP(p); return baja(p, larga); };
  await una('partido (Análisis) → jugador → su equipo → ' + (liga ? 'jugadora' : 'entrenador') + ' → Volver ×3', async p => sube(p, await primero(p)));
  await una('la misma con movimiento (animaciones)', async p => sube(p, await primero(p)), { mov: true });
  await una('la misma con Atrás ×3', async p => sube(p, await primero(p), 'atras'));
  await una('Estadísticas → jugador' + (liga ? ' → equipo' : ' → Comparar → otro jugador') + ' → Volver ×2', async p => {
    await carga(p, 'v-estadisticas');
    const pila = await baja(p, [JUG]);
    if (!liga) {
      await p.evaluate(() => { const c = document.querySelector('#jugador-ver .fe-cp'); c.querySelector('details').open = true; c.querySelector('.fe-chips button:last-child').click(); });
      await p.waitForTimeout(500);
    }
    const antesOtro = liga ? null : await p.evaluate(() => document.querySelector('#jugador-ver .fe-vs-h').textContent);
    pila.push(...await baja(p, [liga ? EQ : JUG]));
    const F = [];
    F.push(...await sube(p, [pila.pop()]));
    if (!liga) { const d = await p.evaluate(() => (document.querySelector('#jugador-ver .fe-vs-h') || {}).textContent); if (d !== antesOtro) F.push('el comparador no está como estaba'); }
    F.push(...await sube(p, pila));
    return F;
  });
  await una('jornada elegida → partido → equipo → Volver ×2', async p => {
    await carga(p, 'v-jornada');
    if (F.jornadas.length > 3) await p.selectOption('#jsel', F.jornadas[Math.min(11, F.jornadas.length - 3)]);
    await p.waitForTimeout(500);
    return sube(p, await baja(p, [liga ? '^#f-' : '^#p-', EQ]));
  });
  await una('buscador → ' + (liga ? 'jugadora' : 'jugador') + ' → Volver (desde Temporada, a media altura)', async p => {
    await carga(p, 'v-temporada');
    await p.evaluate(() => { dispatchEvent(new Event('mousedown')); scrollTo(0, 500); }); await p.waitForTimeout(400);
    await p.evaluate(() => document.getElementById('sb-b').click()); await p.waitForTimeout(150);
    const q = await p.evaluate(() => window.LAB_BUSCA.find(x => x[2].startsWith('j/'))[0]);
    await p.fill('#sb-q', q); await p.waitForTimeout(150);
    const antes = await estado(p), esp = await p.evaluate(ESPERADO);
    await p.evaluate(() => document.querySelector('#sb-r a[href^="#j/"]').setAttribute('data-vc', '1'));
    if (!await pulsa(p, '[data-vc]', antes)) return ['no abre'];
    return sube(p, [{ antes, esp }]);
  });
  await una('recargar a mitad y Volver ×2', async p => {
    await abreP(p); const pila = await baja(p, [JUG, EQ]);
    await p.reload(); await listo(p); await p.waitForTimeout(600);
    return sube(p, pila);
  });
  await una('enlace directo a un partido y a un jugador', async p => {
    const F2 = [];
    await carga(p, P);
    let t = await p.evaluate(TEXTO);
    if (!t.every(x => x === 'Todos los partidos')) F2.push('partido dice «' + t + '»');
    await volver(p); await p.waitForTimeout(600); let e = await estado(p);
    if (e.det || e.vista !== 'jornada' || e.y > M) F2.push('«Todos los partidos» va a ' + (e.det || e.vista) + ' ' + e.y);
    await carga(p, F.jug.replace('j/', 'j-')); await p.waitForTimeout(600);
    t = await p.evaluate(TEXTO);
    if (!/^Volver al? ./.test(t && t[0])) F2.push('jugador dice «' + t + '»');
    await volver(p); await p.waitForTimeout(800); e = await estado(p);
    if (!/^t-/.test(e.det || '') || e.y > M) F2.push('«Volver a su equipo» va a ' + (e.det || e.vista) + ' ' + e.y);
    return F2;
  });
  await una('doble toque en Volver (solo un salto)', async p => {
    await abreP(p); const pila = await baja(p, [JUG, EQ]);
    await volver(p); await p.waitForTimeout(120); await volver(p); await p.waitForTimeout(900);
    const { antes } = pila.pop(); return [dif(antes, await estado(p))];
  });
  await una('mezcla: Volver, Adelante, Atrás, Atrás, Adelante, Volver', async p => {
    await abreP(p); const pila = await baja(p, [JUG, EQ]);
    const [a, b2] = [pila[0].antes, pila[1].antes];
    await p.evaluate(() => { dispatchEvent(new Event('mousedown')); scrollTo(0, 300); }); await p.waitForTimeout(300);
    const c = await estado(p), F2 = [];
    const paso = async (que, fn, quiero) => { await fn(); const { e } = await asienta(p, quiero); const d = dif(quiero, e); if (d) F2.push(que + ': ' + d); await p.waitForTimeout(550); };
    await paso('Volver', () => volver(p), b2);
    await paso('Adelante', () => p.evaluate(() => history.forward()), c);
    await paso('Atrás', () => p.evaluate(() => history.back()), b2);
    await paso('Atrás', () => p.evaluate(() => history.back()), a);
    await paso('Adelante', () => p.evaluate(() => history.forward()), b2);
    await paso('Volver', () => volver(p), a);
    return F2;
  });
  await una('historial sin replaceState (pila en memoria)', async p => sube(p, await primero(p)), { init: 'history.replaceState = () => { throw new Error("no"); };' });
  await una('historial que no vuelve (history.back sin efecto)', async p => sube(p, await primero(p)), { init: 'history.back = () => {};' });
  await una('llegando desde otra página nuestra (servidor propio)', async p => {
    await p.goto('http://lab.test/'); await p.evaluate(h => { document.getElementById('ir').href = '/panel.html#' + h; document.getElementById('ir').click(); }, P);
    await p.waitForURL(/panel\.html/); await listo(p);
    const t = await p.evaluate(TEXTO), F2 = [];
    if (!t || t[0] !== 'Volver a la Portada') F2.push('dice «' + t + '»');
    await volver(p).catch(() => {}); await p.waitForTimeout(900);   // la página se va: la llamada puede cortarse
    if (new URL(p.url()).pathname !== '/') F2.push('se queda en ' + p.url());
    return F2;
  });
  await una('dentro de un iframe (como en claude.ai)', async p => {
    await p.goto('http://lab.test/marco.html'); await p.waitForTimeout(500);
    const f = p.frames()[1]; await f.waitForFunction(() => document.readyState === 'complete'); await f.waitForTimeout(500);
    await f.evaluate(h => { location.hash = h; }, P); await f.waitForTimeout(700);
    const F2 = [];
    const a = await f.evaluate(ESTADO);
    await f.evaluate(() => { const d = [...document.getElementsByClassName('detail')].find(x => !x.hidden); const l = [...d.querySelectorAll('a[href^="#t-"]:not(.back)')].find(x => x.getClientRects().length) || d.querySelector('.crl'); l.scrollIntoView({ block: 'center' }); });
    await f.waitForTimeout(300); const antes = await f.evaluate(ESTADO);
    await f.evaluate(() => { const d = [...document.getElementsByClassName('detail')].find(x => !x.hidden); ([...d.querySelectorAll('a[href^="#t-"]:not(.back)')].find(x => x.getClientRects().length) || d.querySelector('.crl')).click(); });
    await f.waitForTimeout(700);
    await f.evaluate(() => { const d = [...document.getElementsByClassName('detail')].find(x => !x.hidden); d.querySelector(':scope > a.back').click(); });
    await f.waitForTimeout(900); const e = await f.evaluate(ESTADO);
    F2.push(dif(antes, e));
    if (!p.url().endsWith('marco.html')) F2.push('se sale de la página');
    return F2;
  });
  await una('ancla puesta tarde sin «hashchange» (claude.ai) y Volver desde el equipo', async p => {
    await carga(p, '');
    await p.evaluate(h => history.replaceState(null, '', '#' + h), P); await p.waitForTimeout(700);
    const F2 = [];
    if ((await estado(p)).det !== P) F2.push('no abre lo que pide el ancla');
    F2.push(...await sube(p, await baja(p, [EQ])));
    return F2;
  });
  return { lista, out };
}

(async () => {
  const t0 = Date.now(), b = await chromium.launch();
  const p0 = await pagina(b); const F = await fichas(p0); await p0.context().close();
  const res = [];
  const { lista, out: C } = PARTE !== 'matriz' && !SOLO ? await cadenas(b, F) : { lista: [], out: [] };
  const cola = PARTE !== 'cadenas' ? origenes(F) : [];
  await Promise.all([...Array(HILOS)].map(async () => {
    let p = null;
    while (lista.length || cola.length) {
      if (lista.length) { await lista.shift()(); continue; }
      const o = cola.shift(); if (!p) p = await pagina(b);
      try { await origen(p, o, res); } catch (e) { console.log(nombre(o), 'fallo', e.message.slice(0, 200)); p._cargada = false; }
      fs.writeFileSync(OUT, JSON.stringify({ enlaces: res }, null, 1));
    }
    if (p) await p.context().close();
  }));
  const med = a => a.length ? [...a].sort((x, y) => x - y)[a.length >> 1] : null;
  const R = { probados: res.length, malVolver: res.filter(r => r.volver).length, malAtras: res.filter(r => r.nav).length, sinProbar: res.filter(r => r.fallo).length,
    cadenas: C.length, cadenasMal: C.filter(x => x.mal).length, ms: { abrir: med(tiempos.abrir), volver: med(tiempos.volver), atras: med(tiempos.atras) }, errores: [...errs], segundos: Math.round((Date.now() - t0) / 1000) };
  fs.writeFileSync(OUT, JSON.stringify({ resumen: R, enlaces: res, cadenas: C }, null, 1));
  console.log(JSON.stringify(R));
  await b.close();
})();
