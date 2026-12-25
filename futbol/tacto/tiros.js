/* El mapa de tiros en 3D (25/12/2026, boceto aprobado; sustituye al campo plano del mapa C). Cada tiro sale de su sitio y, si la narración
   lo dice, va hasta donde acabó. Los datos son tiros/<temporada>.json (mapa_tiros.py). Mientras carga, y si no hay WebGL o algo falla, se
   queda el mapa dibujado que ya trae la caja. Como mucho dos escenas vivas a la vez; three se trae una sola vez, al acercarse al primer mapa. */
(() => {
  const T = window.Tacto;
  if (T.tiros) return;
  const MAX_VIVAS = 2, vivas = [];
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const mil = n => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  const pc = (a, b) => b ? Math.round(100 * a / b) : 0;
  const coma = (v, d) => v.toFixed(d).replace('.', ',');
  const TR = ["0-15'", "16-30'", "31-45'", "46-60'", "61-75'", "76'-final"];
  const tramo = m => Math.min(5, Math.max(0, Math.ceil(m / 15) - 1));
  /* resultado en los datos: 0 gol, 1 a puerta, 2 fuera, 3 al palo, 4 bloqueado */
  const RG = {g: [0], p: [1], f: [2, 3], b: [4]}, CG = {d: [0], i: [1], c: [2]}, SG = {j: [0], k: [1], c: [2], b: [3], p: [4]};
  const CU_N = ['con la derecha', 'con la izquierda', 'de cabeza', ''], SI_N = ['en jugada', 'al contraataque', 'tras un córner', 'a balón parado', 'de penalti'];
  const RN = ['Gol', 'Tiro a puerta', 'Tiro fuera', 'Tiro al palo', 'Tiro bloqueado'], FIN = ['gol', 'puerta', 'fuera', 'palo', 'bloqueado'];
  const AB = ['#f0b23e', '#4fc3f7'], RC = ['#f0b23e', '#ffffff', '#9fbfa8', '#9fbfa8', '#23402e'], LAD = {1: 'a la izquierda', '-1': 'a la derecha', 0: 'al centro'};
  const ZX = [[94.8, 100], [88.6, 94.8], [84.3, 88.6], [75, 84.3], [50, 75]], ZY = [[0, 20.4], [20.4, 36.8], [36.8, 63.2], [63.2, 79.6], [79.6, 100]];
  const enArea = r => r[2] >= 84.3 && r[3] >= 20.4 && r[3] <= 79.6;
  const dibujable = r => r[2] >= 50 && r[2] < 99.5 && r[3] > 1 && r[3] < 99;   // los tiros desde el propio campo no se dibujan
  const filtro = () => ({res: new Set(['g', 'p', 'f', 'b']), cu: new Set(['d', 'i', 'c']), si: new Set(['j', 'k', 'c', 'b', 'p']), tr: new Set([0, 1, 2, 3, 4, 5])});
  const clave = (G, v) => Object.keys(G).find(k => G[k].includes(v));
  const pasa = (r, F, sin) => { if (sin !== 'res' && !F.res.has(clave(RG, r[4]))) return false; const c = clave(CG, r[5]);
    if (sin !== 'cu' && (c ? !F.cu.has(c) : F.cu.size < 3)) return false; return (sin === 'si' || F.si.has(clave(SG, r[6]))) && (sin === 'tr' || F.tr.has(tramo(r[7]))); };
  const CLV = {cu: r => clave(CG, r[5]), si: r => clave(SG, r[6]), tr: r => tramo(r[7])};
  const filtrado = F => F.res.size < 4 || F.cu.size < 3 || F.si.size < 5 || F.tr.size < 6;
  const hayFicha = id => window.LabSec && window.LabSec.hay ? window.LabSec.hay(id) : !!document.getElementById(id);
  const cuenta = (b, a, z) => { if (T.quieto() || a === z) { b.textContent = z + ' %'; return; } const t0 = performance.now();   // las cifras cuentan, como en el resto del panel
    const paso = now => { const k = Math.min(1, (now - t0) / 500), v = Math.round(a + (z - a) * (1 - Math.pow(1 - k, 3))); b.textContent = v + ' %'; if (k < 1) requestAnimationFrame(paso); };
    requestAnimationFrame(paso); };
  const chips = F => { const g = (k, lab, op) => { const pp = k !== 'res'; return `<div class="mtc-ch${pp ? ' pp' : ''}" data-k="${k}"><small>${lab}</small><span class="mtc-bs">${op.map(([v, t, sw]) => `<button type="button" data-v="${v}" aria-pressed="${F[k].has(v)}">${sw ? `<i style="${sw}"></i>` : ''}${pp ? `<span class="mtc-tx">${t}</span><span class="mtc-pp"><b>0 %</b><em></em></span>` : t}</button>`).join('')}</span></div>`; };
    return `<div class="mtc-f">${g('res', 'Resultado', [['g', 'Gol', 'background:#f0b23e'], ['p', 'A puerta', 'background:#fff;box-shadow:0 0 0 1px #12263a'], ['f', 'Fuera o al palo', 'background:#9fbfa8'], ['b', 'Bloqueado', 'background:#23402e']])}
      ${g('cu', 'Con qué', [['d', 'Derecha'], ['i', 'Izquierda'], ['c', 'Cabeza']])}${g('si', 'Jugada', [['j', 'En jugada'], ['k', 'Contra'], ['c', 'Córner'], ['b', 'Balón parado'], ['p', 'Penalti']])}
      ${g('tr', 'Minuto', TR.map((t, i) => [i, t]))}<p class="note mtc-ley">Debajo de cada filtro, qué parte de sus tiros fue así y cuántos acabaron en gol.</p></div>`; };

  /* librerías y datos: una sola vez para toda la página */
  const guion = s => new Promise((si, no) => { const x = document.createElement('script'); x.src = 'tacto/' + s + '.js'; x.onload = si; x.onerror = () => { x.remove(); no(new Error(s)); }; document.head.appendChild(x); });
  let libs = null, datos = null, webgl = null;
  const carga = () => libs || (libs = (window.THREE ? Promise.resolve() : guion('three.min')).then(() => window.Escena ? 0 : guion('escena')).catch(e => { libs = null; throw e; }));
  const tiros = () => datos || (datos = window.LabDatos('tiros/' + window.LAB_TEMPORADA + '.json').catch(e => { datos = null; throw e; }));
  const hayGL = () => { if (webgl === null) { try { const g = document.createElement('canvas').getContext('webgl2') || document.createElement('canvas').getContext('webgl'); webgl = !!g; const x = g && g.getExtension('WEBGL_lose_context'); x && x.loseContext(); } catch (e) { webgl = false; } } return webgl; };

  /* cuántas escenas hay vivas */
  const suelta = caja => { const i = vivas.indexOf(caja); if (i >= 0) vivas.splice(i, 1); if (!caja._m) return; caja._m.apaga(); };
  const limpia = () => [...vivas].forEach(c => { if (!c.isConnected || !c.getClientRects().length) suelta(c); });
  addEventListener('hashchange', () => setTimeout(limpia, 60));
  const vuelta = c => { if (c._m) c._m.quita(); c.classList.remove('mtc-3dok'); c._m = null; };
  async function enciende(caja) {
    if (caja._va || caja._no || (caja._m && caja._m.viva())) return;
    if (!hayGL()) { caja._no = true; return; }
    caja._va = true;
    try {
      const D = (await Promise.all([carga(), tiros()]))[1];
      if (!caja.isConnected || !caja._cerca) return;
      limpia();
      while (vivas.length >= MAX_VIVAS) suelta(vivas.find(c => !c._cerca) || vivas[0]);
      if (!caja._m) caja._m = monta(caja, D);
      caja._m.arranca();
      vivas.push(caja);
    } catch (e) { console.warn('mapa de tiros', e); caja._no = true; vuelta(caja); } finally { caja._va = false; }
  }
  const ojo = new IntersectionObserver(es => es.forEach(x => { x.target._cerca = x.isIntersecting; if (x.isIntersecting) enciende(x.target); }), {rootMargin: '300px 0px'});
  T.tiros = caja => ojo.observe(caja);

  function monta(caja, D) {
    const F_ = D.r, J = D.j, EQ = D.eq, NP = D.n;
    const yo = D.k.indexOf(caja.dataset.t);   // el equipo de la ficha; -1 en Estadísticas
    const quien = s => F_.filter(r => s.todo ? r[1] === s.j : r[0] === s.t && (s.j < 0 || r[1] === s.j));   // «todo»: el jugador de la ficha con los tiros de todos sus equipos de la temporada
    const golesDe = () => { const c = {}; F_.forEach(r => { if (r[1] >= 0) { const k = r[0] + ':' + r[1]; c[k] = c[k] || [r[0], r[1], 0, 0]; c[k][2] += r[4] === 0; c[k][3]++; } });
      return Object.values(c).sort((a, b) => b[2] - a[2] || b[3] - a[3]); };
    let S = caja._st;
    if (!S) {
      let A, B; const jj = caja.dataset.j ? J.indexOf(caja.dataset.j) : -1;   // el jugador de la ficha de jugador (17/12/2026)
      if (yo >= 0) { A = {t: yo, j: jj, todo: jj >= 0}; B = {t: -2, j: -1}; }   // en la ficha: el equipo (o el jugador), sin comparar hasta que se elige otro
      else { const g = golesDe(), o = g.find(x => x[0] !== g[0][0]) || g[1]; A = {t: g[0][0], j: g[0][1]}; B = {t: o[0], j: o[1]}; }
      S = caja._st = {m: 'p', a: A, b: B, F: filtro(), foco: ''};
    }
    const optsEq = (sel, sin) => (sin ? `<option value="-2"${sel === -2 ? ' selected' : ''}>Sin comparar</option>` : '') + EQ.map((t, i) => `<option value="${i}"${i === sel ? ' selected' : ''}>${esc(t)}</option>`).join('');
    const optsJug = (t, sel) => { if (t < 0) return '<option value="-1">Todo el equipo</option>';
      const c = {}; F_.forEach(r => { if (r[0] === t && r[1] >= 0) c[r[1]] = (c[r[1]] || 0) + 1; });
      return '<option value="-1">Todo el equipo</option>' + Object.entries(c).sort((a, b) => b[1] - a[1]).map(([j, n]) => `<option value="${j}"${+j === sel ? ' selected' : ''}>${esc(J[j])} · ${n} ${n === 1 ? 'tiro' : 'tiros'}</option>`).join(''); };
    const col = (k, sin) => `<div data-w="${k}"><i class="mtc-sw" style="background:var(--m${k === 'a' ? 'A' : 'B'})"></i><div class="mtc-sel"><select aria-label="Equipo">${optsEq(S[k].t, sin)}</select><select aria-label="Jugador">${optsJug(S[k].t, S[k].j)}</select></div></div>`;
    const v = document.createElement('div'); v.className = 'mtc-vivo mtc-esperando';
    v.innerHTML = `<div class="mtc-top"><span class="mtc-seg mtc-modo" role="group" aria-label="Qué ver"><button type="button" data-m="p">Uno encima del otro</button><button type="button" data-m="z">Zonas frente a la media</button></span></div>
      <div class="mtc-who">${col('a', false)}${col('b', true)}</div>
      <div class="mtc-3d"><canvas class="gl" aria-hidden="true"></canvas><canvas class="ov"></canvas>
        <div class="mtc-cab"><div class="mtc-jg a"><a class="mtc-nm"></a><span class="mtc-sub"></span></div><div class="mtc-jg b"><a class="mtc-nm"></a><span class="mtc-sub"></span></div></div>
        <div class="mtc-ficha" aria-live="polite"><button type="button" data-d="-1" aria-label="Tiro anterior">←</button><div></div><button type="button" data-d="1" aria-label="Tiro siguiente">→</button></div>
        <div class="mtc-pie"><span class="mtc-foco" role="group" aria-label="Resaltar"></span><button type="button" class="mtc-ver">Repetir los tiros</button></div></div>
      <div class="mtc-k"></div><p class="note mtc-n"></p>
      <div class="mtc-g"><div class="mtc-c"></div>${chips(S.F)}</div>`;
    caja.appendChild(v);
    const $ = s => v.querySelector(s), box = $('.mtc-3d');
    const nombre = s => s.t < 0 ? '' : s.j >= 0 ? J[s.j] : EQ[s.t];
    const enlace = s => s.t < 0 ? '' : s.j >= 0 ? (D.f && D.f[s.j]) || '' : (D.s && hayFicha(D.s[s.t])) ? '#' + D.s[s.t] : '';
    const dos = () => S.m === 'p' && S.b.t >= 0;
    let E = null, vis = [], elg = -1, sob = -1, zonas = [], zsel = -1;   // E: la escena viva

    /* ---------- cifras (HTML): no necesitan la escena ---------- */
    const zc = rows => { const c = {}; rows.forEach(r => { const i = ZX.findIndex(([a, b]) => r[2] >= a && r[2] <= b), j = ZY.findIndex(([a, b]) => r[3] >= a && r[3] <= b); if (i >= 0 && j >= 0) c[i + ',' + j] = (c[i + ',' + j] || 0) + 1; }); return c; };
    const barras = filas => '<div class="mtc-cmp">' + filas.map(([l, a, b, d]) => { const m = Math.max(a, b) || 1, f = x => d ? coma(x, d) : mil(Math.round(x));
      return `<div class="r"><em class="${a > b ? 'w' : ''}">${f(a)}</em><div class="bb"><small>${l}</small><span><i style="width:${100 * a / m}%"></i></span><span><i style="width:${100 * b / m}%"></i></span></div><em class="${b > a ? 'w' : ''}">${f(b)}</em></div>`; }).join('') + '</div>';
    function cabecera() {
      ['a', 'b'].forEach(k => {
        const s = S[k], jg = v.querySelector('.mtc-jg.' + k), a = jg.querySelector('a'), h = enlace(s);
        jg.hidden = k === 'b' && !dos();
        jg.classList.toggle('apagado', dos() && !!S.foco && S.foco !== k);
        a.textContent = nombre(s); if (h) a.setAttribute('href', h); else a.removeAttribute('href');
        if (s.t < 0) return;
        const L = quien(s), f = L.filter(r => pasa(r, S.F)), n = f.length, g = f.filter(r => r[4] === 0).length, gt = g === 1 ? '1 gol' : g + ' goles';
        jg.querySelector('.mtc-sub').textContent = filtrado(S.F) ? `${mil(n)} ${n === 1 ? 'tiro' : 'tiros'} (${pc(n, L.length)} %), ${gt}` : `${mil(n)} ${n === 1 ? 'tiro' : 'tiros'}, ${gt}`;
      });
    }
    function cifras() {
      v.querySelectorAll('.mtc-modo button').forEach(b => b.setAttribute('aria-pressed', b.dataset.m === S.m ? 'true' : 'false'));
      v.querySelector('[data-w="b"]').hidden = S.m === 'z';
      ['a', 'b'].forEach(k => { const w = v.querySelector(`[data-w="${k}"]`); w.querySelector('.mtc-sw').hidden = !dos(); w.querySelectorAll('select')[1].disabled = S[k].t < 0; });
      if (!dos()) S.foco = '';
      const ra = quien(S.a).filter(r => pasa(r, S.F)), rb = dos() ? quien(S.b).filter(r => pasa(r, S.F)) : [];
      cabecera();
      const fo = $('.mtc-foco'); fo.hidden = !dos();
      if (dos()) fo.innerHTML = [['', 'Los dos'], ['a', nombre(S.a)], ['b', nombre(S.b)]].map(([k, t]) => `<button type="button" data-f="${k}" aria-pressed="${S.foco === k}">${k ? `<i style="background:var(--m${k.toUpperCase()})"></i>` : ''}<span>${esc(t)}</span></button>`).join('');
      $('.mtc-ver').hidden = S.m !== 'p' || T.quieto();
      $('.mtc-pie').hidden = S.m !== 'p';
      if (S.m === 'p') {
        const sw = (x, g) => g ? `background:var(--m${x})` : `box-shadow:inset 0 0 0 2px var(--m${x})`;
        $('.mtc-k').innerHTML = dos() ? `<span><i style="${sw('A', 1)}"></i>Gol de ${esc(nombre(S.a))}</span><span><i style="${sw('A', 0)}"></i>Tiro de ${esc(nombre(S.a))}</span><span><i style="${sw('B', 1)}"></i>Gol de ${esc(nombre(S.b))}</span><span><i style="${sw('B', 0)}"></i>Tiro de ${esc(nombre(S.b))}</span>`
          : '<span><i style="background:#f0b23e"></i>Gol</span><span><i style="background:#fff;box-shadow:0 0 0 1px #12263a"></i>A puerta</span><span><i style="background:#9fbfa8"></i>Fuera o al palo</span><span><i style="background:#23402e"></i>Bloqueado</span>';
        $('.mtc-n').textContent = 'Cada punto, un tiro de Liga de esta temporada; los tiros desde el propio campo no se dibujan. Pasa el ratón o toca un tiro para ver cómo fue.';
        const c = rows => { const n = rows.length; return {n, g: rows.filter(r => r[4] === 0).length, ap: rows.filter(r => r[4] <= 1).length,
          pe: rows.filter(r => r[2] >= 94.8 && r[3] >= 36.8 && r[3] <= 63.2).length, ar: rows.filter(enArea).length}; };
        const x = c(ra);
        if (dos()) { const y = c(rb);
          $('.mtc-c').innerHTML = barras([['Tiros', x.n, y.n], ['Goles', x.g, y.g], ['Entre los palos', x.ap, y.ap], ['% que acaban en gol', pc(x.g, x.n), pc(y.g, y.n)],
            ['% en el área pequeña', pc(x.pe, x.n), pc(y.pe, y.n)], ['% en el área', pc(x.ar, x.n), pc(y.ar, y.n)], ['% desde fuera', pc(x.n - x.ar, x.n), pc(y.n - y.ar, y.n)]]);
        } else {
          const pp = S.a.j < 0 && NP[S.a.t] ? `<span><b>${coma(x.n / NP[S.a.t], 1)}</b>por partido</span>` : `<span><b>${pc(x.ar, x.n)} %</b>en el área</span>`;
          $('.mtc-c').innerHTML = `<div class="mtc-st"><span><b>${mil(x.n)}</b>${x.n === 1 ? 'tiro' : 'tiros'}</span><span><b>${x.g}</b>${x.g === 1 ? 'gol' : 'goles'}</span><span><b>${pc(x.g, x.n)} %</b>acaban en gol</span>${pp}</div>`;
        }
        zonas = [];
      } else {
        const L = F_.filter(r => pasa(r, S.F)), ca = zc(ra), cl = zc(L), na = ra.length || 1, nl = L.length || 1, mas = [];
        zonas = [];
        ZX.forEach(([x0, x1], i) => ZY.forEach(([y0, y1], j) => {
          const k = i + ',' + j, sa = (ca[k] || 0) / na, sl = (cl[k] || 0) / nl, d = sa - sl;
          zonas.push({x0, x1, y0, y1, sa, sl, d}); mas.push([d, i, j]);
        }));
        $('.mtc-k').innerHTML = '<span><i style="background:#4fc3f7;border-radius:0"></i>Más que la media</span><span><i style="background:#8a95a3;border-radius:0"></i>Menos que la media</span>';
        $('.mtc-n').textContent = 'Cada casilla, la parte de sus tiros que sale de ahí. Pasa el ratón por encima para ver también la de la liga.';
        const zn = ['el área pequeña', 'el punto de penalti', 'el borde del área', 'la frontal', 'lejos'], ln = ['por la izquierda', 'por la izquierda', 'por el centro', 'por la derecha', 'por la derecha'];
        mas.sort((a, b) => b[0] - a[0]); const sit = z => zn[z[1]] + (z[1] < 3 ? ' ' + ln[z[2]] : '');
        $('.mtc-c').innerHTML = ra.length ? `<div class="mtc-kv"><span>Tira más que la media desde<b>${sit(mas[0])}</b></span><span>Y menos desde<b>${sit(mas[mas.length - 1])}</b></span><span>Sus tiros<b>${mil(ra.length)}</b></span><span>Tiros de la liga<b>${mil(L.length)}</b></span></div>` : '<p class="note">Con estos filtros no hay tiros.</p>';
      }
      pintaPp();
    }
    // % de cada botón: de los tiros que pasan los filtros de los otros grupos; con «Los dos» se suman, con A o B solo los de ese
    function pintaPp() {
      const base = dos() ? (S.foco === 'a' ? quien(S.a) : S.foco === 'b' ? quien(S.b) : quien(S.a).concat(quien(S.b))) : quien(S.a);
      Object.keys(CLV).forEach(k => {
        const rows = base.filter(r => pasa(r, S.F, k)).filter(r => CLV[k](r) !== undefined), tot = rows.length;
        v.querySelectorAll(`.mtc-ch[data-k="${k}"] button`).forEach(b => {
          const x = k === 'tr' ? +b.dataset.v : b.dataset.v, mine = rows.filter(r => CLV[k](r) === x), n = mine.length, g = mine.filter(r => r[4] === 0).length;
          const bb = b.querySelector('.mtc-pp b'), z = pc(n, tot), a = +(bb.dataset.v || 0); bb.dataset.v = z;
          cuenta(bb, a, z);
          b.querySelector('.mtc-pp em').textContent = g === 0 ? 'sin gol' : g === 1 ? '1 gol' : g + ' goles';
          b.classList.toggle('vacio', n === 0); });
      });
    }
    const todo = () => { cifras(); if (E) E.pinta(); };

    /* ---------- la escena ---------- */
    function escena() {
      const AZ = -Math.PI / 2;
      const zona = () => S.m === 'z';
      const encuadra = (o, W, H) => { const alto = H > W; o.f = 34;
        if (zona()) { o.d = alto ? 34 / (.306 * W / H) : Math.max(84, 36 / (.306 * W / H)); o.m.set(27, 0, 0); }
        else { o.d = alto ? 66 : 46; o.m.set(alto ? 35 : 38.5, 0, 0); } };
      const Es = window.Escena(box, {lim: [AZ - 1.2, AZ + 1.2], orb: {az: AZ, el: zona() ? 1.25 : .64}, encuadra,
        listo() { requestAnimationFrame(() => { v.classList.remove('mtc-esperando'); caja.classList.add('mtc-3dok'); }); },
        perdido() { caja._no = true; suelta(caja); vuelta(caja); }});
      const {T: H3, E: mundo, V, cl} = Es;
      const col = (hex, k) => new H3.Color(hex).convertSRGBToLinear().multiplyScalar(k);
      const CAB = AB.map(c => col(c, .62)), CRE = RC.map((c, i) => col(c, i === 1 ? .85 : .62));
      const fj = n => { const x = Math.sin(n * 127.1 + 31.7) * 43758.5; return x - Math.floor(x); };
      const cache = new Map();
      /* de dónde sale y dónde acaba cada tiro; sin final en los datos (no hay narración) se dibuja solo su sitio */
      const tiro = i => { let t = cache.get(i); if (t) return t;
        const r = F_[i], o = V(r[2] * 1.05 - 52.5, 0, (r[3] - 50) * .68);
        t = {i, r, o, f: null, m: Math.round(Math.hypot(52.5 - o.x, Math.max(0, Math.abs(o.z) - 3.66)))};
        if (r.length > 12) {
          const [l, h, c] = r.slice(12), res = r[4];
          let y = h === 0 ? .45 + fj(i) * .35 : h === 1 ? 1.75 + fj(i) * .3 : h === 2 ? 2.44 : c ? 2.95 : 3.7 + fj(i) * 1.3;
          const px = l * (res === 2 ? (c ? 4.25 : 5.2 + fj(i + 9) * 1.6) : res === 3 ? 3.66 : 2.35 + fj(i + 9) * .8) + (l ? 0 : (fj(i + 5) - .5) * 1.5);
          if (res === 3 && h !== 2) y = .5 + fj(i) * 1.4; if (res === 2 && h === 0) y = .3 + fj(i) * 1.3; if (res === 1 && !l && !h) y = .9;
          const e = V(52.5, y, -px); let f = e;
          if (res === 4) { f = o.clone().lerp(e, .32); f.y = .7; }
          Object.assign(t, {f, px, y, h: cl(.25 + o.distanceTo(f) * .05, .2, 2.1)});
        }
        cache.set(i, t); return t; };
      const MAX = 2000, dg = new H3.CylinderGeometry(.62, .68, .2, 32), rg = new H3.TorusGeometry(.48, .085, 10, 32); rg.rotateX(Math.PI / 2);
      const im = g => { const o = new H3.InstancedMesh(g, new H3.MeshPhysicalMaterial({color: 0xffffff, roughness: .35, metalness: .05, clearcoat: .7, clearcoatRoughness: .15}), MAX);
        o.instanceColor = new H3.InstancedBufferAttribute(new Float32Array(MAX * 3).fill(1), 3); o.count = 0; o.castShadow = o.receiveShadow = true; o.frustumCulled = false; mundo.add(o); return o; };
      const iG = im(dg), iR = im(rg);
      const K = 26, U = {t: {value: 1}, px: {value: new H3.Vector2(1, 1)}, sel: {value: -1}, solo: {value: 0}};
      let cinta = null, ve = null, nt = 0;
      const mt = new H3.ShaderMaterial({uniforms: U, transparent: true, depthWrite: false, side: H3.DoubleSide,
        vertexShader: `attribute vec3 sig,col;attribute float l,k,n,fz;uniform float t,sel,solo;uniform vec2 px;varying vec4 vc;varying float vl,vk,vt;void main(){vec4 a=projectionMatrix*viewMatrix*vec4(position,1.),b=projectionMatrix*viewMatrix*vec4(sig,1.);vec2 d=normalize((b.xy/b.w-a.xy/a.w)*px);float on=step(abs(n-sel),.5);float w=mix(mix(1.1,2.6,fz),4.2,on);a.xy+=vec2(-d.y,d.x)*l*w/px*a.w*2.;gl_Position=a;vl=l;vk=k;vt=clamp((t-n*.012)*1.5,0.,1.);float ap=mix(.32,.95,fz);if(sel>=0.)ap=mix(ap*.35*(1.-solo),1.-solo*.45,on);vc=vec4(col,ap);}`,
        fragmentShader: `varying vec4 vc;varying float vl,vk,vt;void main(){if(vk>vt)discard;float e=1.-smoothstep(.55,1.,abs(vl));float cab=smoothstep(.12,0.,vt-vk)*step(vt,.999);gl_FragColor=vec4(mix(vc.rgb,vec3(1.),cab*.8),vc.a*e*(.35+.65*vk+cab));}`});
      const LC = AB.concat(RC).map(c => { const x = new H3.Color(c); return [x.r, x.g, x.b]; });
      const di = new H3.Object3D();
      /* las casillas de «Zonas frente a la media», sobre el césped */
      const gz = new H3.Group(); mundo.add(gz);
      const casillas = ZX.flatMap(([x0, x1]) => ZY.map(([y0, y1]) => {
        const g = new H3.PlaneGeometry((x1 - x0) * 1.05, (y1 - y0) * .68), m = new H3.Mesh(g, new H3.MeshBasicMaterial({color: 0xffffff, transparent: true, depthWrite: false, toneMapped: false}));
        m.rotation.x = -Math.PI / 2; m.position.set((x0 + x1) / 2 * 1.05 - 52.5, .05, ((y0 + y1) / 2 - 50) * .68); gz.add(m);
        const b = new H3.LineSegments(new H3.EdgesGeometry(g), new H3.LineBasicMaterial({color: 0xffffff, transparent: true, opacity: .45, toneMapped: false}));
        b.rotation.copy(m.rotation); b.position.copy(m.position); gz.add(b); return m; }));
      function pinta() {
        vis = []; const z = zona();
        if (!z) [S.a, S.b].forEach((s, k) => { if (k && !dos()) return; if (S.foco && S.foco !== (k ? 'b' : 'a')) return;
          quien(s).forEach(r => { if (pasa(r, S.F) && dibujable(r)) vis.push({i: F_.indexOf(r), s: k}); }); });
        if (dos() && S.a.t === S.b.t && S.a.j === S.b.j) vis = vis.filter(x => x.s === (S.foco === 'b' ? 1 : 0));
        vis.sort((a, b) => a.i - b.i); vis = vis.slice(0, MAX); vis.forEach(x => { x.t = tiro(x.i); x.c = dos() ? x.s : 2 + x.t.r[4]; });
        let a = 0, b = 0;
        vis.forEach(x => { const g = x.t.r[4] === 0, anillo = dos() && !g, o = anillo ? iR : iG, k = anillo ? b++ : a++;
          di.position.copy(x.t.o).setY(g ? .1 : .09); di.scale.setScalar(dos() || g ? 1 : x.t.r[4] === 1 ? .8 : .7); di.updateMatrix(); o.setMatrixAt(k, di.matrix); o.setColorAt(k, dos() ? CAB[x.s] : CRE[x.t.r[4]]); });
        iG.count = a; iR.count = b; iG.visible = iR.visible = true;
        for (const o of [iG, iR]) { o.instanceMatrix.needsUpdate = true; o.instanceColor.needsUpdate = true; }
        const con = vis.map((x, i) => [x, i]).filter(([x]) => x.t.f);
        if (cinta) { mundo.remove(cinta); cinta.geometry.dispose(); cinta = null; }
        if (con.length) {
          const n = con.length, P = new Float32Array(n * (K + 1) * 6), Q = P.slice(), C = P.slice(), L = new Float32Array(n * (K + 1) * 2), KK = L.slice(), N = L.slice(), FZ = L.slice(), ix = [], p = V(0, 0, 0);
          const en = (t, k) => { p.lerpVectors(t.o, t.f, k); p.y += .12 + 4 * t.h * k * (1 - k); return [p.x, p.y, p.z]; };
          con.forEach(([x, num], i) => { for (let j = 0; j <= K; j++) { const w = (i * (K + 1) + j) * 2, k = j / K, a0 = en(x.t, k), a1 = en(x.t, k + .01);
            for (let s = 0; s < 2; s++) { P.set(a0, (w + s) * 3); Q.set(a1, (w + s) * 3); C.set(LC[x.c], (w + s) * 3); L[w + s] = s ? 1 : -1; KK[w + s] = k; N[w + s] = num; FZ[w + s] = x.t.r[4] === 0 ? 1 : 0; }
            if (j < K) ix.push(w, w + 1, w + 2, w + 1, w + 3, w + 2); } });
          const g = new H3.BufferGeometry(); g.setAttribute('position', new H3.BufferAttribute(P, 3)); g.setAttribute('sig', new H3.BufferAttribute(Q, 3)); g.setAttribute('col', new H3.BufferAttribute(C, 3));
          for (const [k, x] of [['l', L], ['k', KK], ['n', N], ['fz', FZ]]) g.setAttribute(k, new H3.BufferAttribute(x, 1));
          g.setIndex(ix); cinta = new H3.Mesh(g, mt); cinta.frustumCulled = false; cinta.renderOrder = 5; mundo.add(cinta);
        }
        gz.visible = z;
        if (z) casillas.forEach((m, k) => { const q = zonas[k]; m.material.color.setStyle(q.d >= 0 ? '#4fc3f7' : '#8a95a3').convertSRGBToLinear();
          m.material.opacity = q.d >= 0 ? Math.min(.85, .14 + q.d * 7) : Math.min(.6, .12 - q.d * 5); });
        nt = vis.length; sob = -1; zsel = -1; elige(-1);
        U.t.value = T.quieto() ? 99 : 0; Es.sucio = 3;
      }
      function modo() { Es.orb.el = zona() ? 1.25 : .64; Es.orb.az = AZ; Es.orb.va = Es.orb.ve = 0; encuadra(Es.orb, Es.W, Es.H); Es.sucio = 3; }
      /* un tiro: su tarjeta y verlo */
      const ficha = $('.mtc-ficha');
      const pl = j => D.f && D.f[j] ? `<a class="mtc-l" href="${esc(D.f[j])}">${esc(J[j])}</a>` : esc(J[j]);
      function fin() { ve = null; iG.visible = iR.visible = true; U.solo.value = 0; Es.lento = 1; Es.suelta(); Es.toma(null); box.classList.remove('viendo'); }
      function elige(i, ver) {
        if (ve) fin();
        elg = i; U.sel.value = i; ficha.classList.toggle('on', i >= 0); Es.sucio = 3;
        if (i < 0 || !vis[i]) return;
        const {t, s} = vis[i], r = t.r, riv = r[8];
        ficha.style.setProperty('--c', dos() ? AB[s] : '#f0b23e');
        const contra = riv < 0 ? '' : ' ante ' + (D.s && hayFicha(D.s[riv]) ? `<a class="mtc-l" href="#${esc(D.s[riv])}">${esc(D.el[riv])}</a>` : esc(D.el[riv]));
        let como = r[6] === 4 ? 'de penalti' : [CU_N[r[5]], SI_N[r[6]]].filter(Boolean).join(', '); como = como ? como[0].toUpperCase() + como.slice(1) : '';
        const fue = r.length > 12 && r[4] <= 1 ? [r[13] ? 'arriba' : r[12] ? 'abajo' : '', LAD[r[12]]].filter(Boolean).join(' ') : '';
        const det = [esc(como), r[6] === 4 ? '' : `desde ${t.m} metros`, fue, r[10] >= 0 ? `pase de ${pl(r[10])}` : '', r[9] ? `jornada ${r[9]}` : ''].filter(Boolean).join(', ');
        ficha.children[1].innerHTML = `<b>${RN[r[4]]}, minuto ${r[7]}${contra}</b><div class="mtc-det"><strong>${r[1] >= 0 ? pl(r[1]) : esc(EQ[r[0]])}</strong>. ${det ? det[0].toUpperCase() + det.slice(1) + '.' : ''}</div>${D.l && D.l[r[11]] ? `<a class="mtc-go" href="${esc(D.l[r[11]])}">Ver el partido <i>→</i></a>` : ''}`;
        ficha.style.bottom = ($('.mtc-pie').offsetHeight + 22) + 'px';
        if (ver && t.f && !T.quieto()) lanza(t);
      }
      function lanza(t) {
        const d = V(52.5, 1.1, 0).sub(t.o).setY(0).normalize(); ve = {t, d, k: 0}; iG.visible = iR.visible = false; U.solo.value = 1; Es.suelta(); Es.bola.visible = true; Es.bola.position.copy(t.o).setY(Es.RB + .2);
        box.classList.add('viendo'); const at = t.o.clone().addScaledVector(d, -8.5).add(V(-d.z * 1.8, 0, d.x * 1.8)); at.y = 3.4; Es.toma({p: at, m: t.o.clone().addScaledVector(d, 10).setY(1), f: 36, k: 4});
      }
      Es.alPaso = dt => { let vivo = false; if (U.t.value < 1 + nt * .012) { U.t.value += dt * 1.15; vivo = true; }
        if (ve) { vivo = true; const w = ve; w.k += dt;
          if (w.k > .8 && !w.go) { w.go = 1; Es.dispara({de: w.t.o, s: 1, px: w.t.px, py: w.t.y, fin: FIN[w.t.r[4]], al() { w.ll = 0; }}); }
          if (w.go && w.ll === undefined) { const p = Es.bola.position, e = Es.enTiro(); Es.lento = e && e.t > .6 ? .42 : 1;
            Es.toma({p: p.clone().addScaledVector(w.d, -7.5).add(V(-w.d.z * 1.8, 0, w.d.x * 1.8)).setY(Math.max(2.2, p.y + 1.4)), m: p.clone().lerp(V(52.5, 1.2, 0), .45), f: 36, k: 5}); }
          if (w.ll !== undefined) { w.ll += dt; if (w.ll > .4) Es.lento = 1; Es.toma({p: V(43.8, 2.6, -w.t.px * .35 + (w.t.px > 0 ? 3 : -3)), m: V(52.6, 1.3, -w.t.px * .7), f: 40, k: 2.6}); if (w.ll > 1.9) fin(); } }
        return vivo; };
      const cerca = (x, y, m) => { let b = -1, d = m; vis.forEach((q, i) => { const p = Es.pr(q.t.o), h = Math.hypot(p.x - x, p.y - y) - (q.t.r[4] ? 0 : 4); if (p.v && h < d) { d = h; b = i; } }); return b; };
      /* la casilla que hay bajo el dedo: donde corta el césped la línea de visión */
      const casilla = (x, y) => { const ray = new H3.Raycaster(); ray.setFromCamera(new H3.Vector2(x / Es.W * 2 - 1, -(y / Es.H) * 2 + 1), Es.C); const h = ray.intersectObjects(casillas)[0]; return h ? casillas.indexOf(h.object) : -1; };
      Es.alTocar = (x, y, con) => { if (zona()) { const k = casilla(x, y); zsel = k === zsel && con === 'touch' ? -1 : k; Es.sucio = 3; return; } if (ve) { elige(elg); return; } const i = cerca(x, y, 30); elige(i, i >= 0); };
      Es.alMover = e => { const r = box.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
        if (zona()) { const k = casilla(x, y); if (k !== zsel) { zsel = k; Es.sucio = 3; } return; }
        const i = ve ? -1 : cerca(x, y, 20); if (i !== sob) { sob = i; Es.ov.style.cursor = i >= 0 ? 'pointer' : ''; if (elg < 0) U.sel.value = i; Es.sucio = 3; } };
      const sal = e => { if (e.pointerType !== 'mouse') return; sob = -1; if (zona()) zsel = -1; if (elg < 0) U.sel.value = -1; Es.sucio = 3; };
      const rotulo = (g, W, x, y, texto, marca) => { g.font = `700 ${W < 560 ? 14 : 17}px "Roboto Condensed",sans-serif`; const w = g.measureText(texto).width + 22, X = cl(x - w / 2, 4, Math.max(4, W - w - 4)), Y = Math.max(4, y);
        g.fillStyle = 'rgba(8,24,40,.94)'; g.fillRect(X, Y, w, 30); g.fillStyle = marca; g.fillRect(X, Y, 4, 30); g.fillStyle = '#fff'; g.textAlign = 'left'; g.textBaseline = 'middle'; g.fillText(texto, X + 13, Y + 16); };
      Es.alPintar = (g, W, H) => { U.px.value.set(W, H);
        if (zona()) {
          g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = `700 ${W < 560 ? 12 : 17}px "Roboto Condensed",sans-serif`; g.lineWidth = 3; g.strokeStyle = 'rgba(4,14,26,.75)';
          const centro = q => Es.pr(V((q.x0 + q.x1) / 2 * 1.05 - 52.5, .05, ((q.y0 + q.y1) / 2 - 50) * .68));
          zonas.forEach(q => { if (q.sa < .03 && q.sl < .05) return; const p = centro(q), t = Math.round(q.sa * 100) + ' %'; g.strokeText(t, p.x, p.y); g.fillStyle = '#fff'; g.fillText(t, p.x, p.y); });
          const q = zonas[zsel]; if (q) { const p = centro(q), a = Math.round(q.sa * 100), l = Math.round(q.sl * 100);
            rotulo(g, W, p.x, p.y - 74, `${a} % de sus tiros salen de aquí`, '#4fc3f7'); rotulo(g, W, p.x, p.y - 44, `La media de la liga, ${l} %`, '#8a95a3'); }
          return; }
        const i = elg >= 0 ? elg : sob; if (i < 0 || ve || !vis[i]) return; const {t, s} = vis[i], p = Es.pr(t.o);
        g.lineWidth = 3; g.strokeStyle = '#fff'; g.beginPath(); g.arc(p.x, p.y, W < 700 ? 13 : 20, 0, 7); g.stroke();
        if (elg < 0) rotulo(g, W, p.x, p.y - 56, `${RN[t.r[4]]}, minuto ${t.r[7]}${t.r[8] >= 0 ? ' ante ' + D.el[t.r[8]] : ''}`, dos() ? AB[s] : '#f0b23e'); };
      const ac = new AbortController(), o = {signal: ac.signal};
      Es.ov.tabIndex = 0;
      Es.ov.setAttribute('role', 'img');
      Es.ov.setAttribute('aria-label', 'Mapa de tiros en tres dimensiones. Con las flechas se recorren los tiros uno a uno.');
      Es.ov.addEventListener('pointerleave', sal, o);
      const mueve = d => { if (!vis.length || zona()) return; elige(elg < 0 ? (d > 0 ? 0 : vis.length - 1) : (elg + d + vis.length) % vis.length, true); };
      box.addEventListener('keydown', e => { if (e.key === 'Escape') { if (elg >= 0) { elige(-1); Es.ov.focus({preventScroll: true}); } return; }
        if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return; e.preventDefault(); mueve(e.key === 'ArrowRight' ? 1 : -1); }, o);
      ficha.addEventListener('click', e => { const b = e.target.closest('button[data-d]'); if (b) mueve(+b.dataset.d); }, o);
      $('.mtc-ver').addEventListener('click', () => { elige(-1); U.t.value = 0; Es.sucio = 3; }, o);
      return {pinta, modo, apaga() { ac.abort(); elg = -1; ficha.classList.remove('on'); box.classList.remove('viendo'); Es.destruye();
        box.querySelectorAll('canvas').forEach(c => c.replaceWith(Object.assign(document.createElement('canvas'), {className: c.className}))); },
        vis: () => vis, elige, esc: Es};
    }

    v.addEventListener('change', ev => { const s = ev.target.closest('select'); if (!s) return;
      const w = s.closest('[data-w]').dataset.w, sels = s.parentNode.querySelectorAll('select');
      S[w].todo = false;
      if (s === sels[0]) { S[w].t = +s.value; S[w].j = -1; sels[1].innerHTML = optsJug(S[w].t, -1); } else S[w].j = +s.value;
      todo(); });
    v.addEventListener('click', ev => {
      const fb = ev.target.closest('.mtc-foco button');
      if (fb) { S.foco = fb.dataset.f; todo(); const n = v.querySelector(`.mtc-foco button[data-f="${S.foco}"]`); n && n.focus({preventScroll: true}); return; }
      const m = ev.target.closest('.mtc-modo button');
      if (m) { if (S.m === m.dataset.m) return; S.m = m.dataset.m; cifras(); if (E) { E.modo(); E.pinta(); } return; }
      const b = ev.target.closest('.mtc-ch button'); if (!b) return;
      const g = b.closest('.mtc-ch'), k = g.dataset.k, val = x => k === 'tr' ? +x.dataset.v : x.dataset.v, set = S.F[k], todos = [...g.querySelectorAll('button')], x = val(b);
      if (set.size === todos.length) { set.clear(); set.add(x); }   // con todo encendido, el primer toque deja solo ese; los siguientes suman
      else if (set.has(x)) { if (set.size > 1) set.delete(x); else todos.forEach(y => set.add(val(y))); }
      else set.add(x);
      todos.forEach(y => y.setAttribute('aria-pressed', set.has(val(y)) ? 'true' : 'false'));
      todo(); });
    cifras();
    return {
      viva: () => !!E,
      arranca() { if (E) return; E = escena(); E.pinta(); },
      apaga() { if (E) { E.apaga(); E = null; } },
      quita() { this.apaga(); v.remove(); },
      prueba: () => ({S, E, vis: () => vis}),
    };
  }
})();
