/* Teclado de marcadores (25/12/2026, boceto aprobado): una apuesta enciende los marcadores con los que se gana; un marcador, las apuestas que
   saldrían. Los datos y las cifras vienen de teclado.py. Solo hay una escena viva; se libera al salir de la ficha y solo pinta si algo se mueve.
   Si algo falla se quita `tk-on` y quedan las filas de siempre. */
(() => {
  const T = window.Tacto;
  if (T.teclas) return;
  let viva = null, libs = null;
  const guion = s => new Promise((si, no) => { const x = document.createElement('script'); x.src = 'tacto/' + s + '.js'; x.onload = si; x.onerror = () => { x.remove(); no(new Error(s)); }; document.head.appendChild(x); });
  const carga = () => libs || (libs = (window.THREE ? Promise.resolve() : guion('three.min')).catch(e => { libs = null; throw e; }));
  const PC = '\u202f%';   // como las cifras de la tabla
  const cl = T.cl, mix = T.mix, fm = (x, d) => x.toFixed(d).replace('.', ',');
  const lum = c => { const v = c.map(x => { x /= 255; return x <= .03928 ? x / 12.92 : Math.pow((x + .055) / 1.055, 2.4); }); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
  const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const osc = (h, k = 4.6) => { let c = rgb(h); while (1.05 / (lum(c) + .05) < k) c = c.map(x => x * .94); return '#' + c.map(x => Math.round(x).toString(16).padStart(2, '0')).join(''); };
  const quita = caja => { const b = caja.closest('.mk-box'); b && b.classList.remove('tk-on'); };
  const suelta = () => { const c = viva; viva = null; if (c && c._m) { c._m(); c._m = null; } };
  const limpia = () => { if (viva && (!viva.isConnected || viva.closest('.detail[hidden], .view[hidden]'))) suelta(); };   // al salir de la ficha; cambiar de pestaña solo para de pintar
  addEventListener('hashchange', () => setTimeout(limpia, 60));
  async function enciende(caja) {
    if (caja._va || caja._no || caja._m || !caja.closest('.mk-box.tk-on')) return;
    caja._va = true;
    try {
      await carga();
      await Promise.race([document.fonts.load('400 40px Anton'), new Promise(r => setTimeout(r, 1500))]).catch(() => {});
      if (!caja.isConnected || !caja._cerca || !caja.closest('.mk-box.tk-on')) return;
      suelta();
      caja._m = monta(caja); viva = caja;
    } catch (e) { console.warn('teclado de marcadores', e); caja._no = true; quita(caja); } finally { caja._va = false; }
  }
  const ojo = new IntersectionObserver(es => es.forEach(x => { x.target._cerca = x.isIntersecting; if (x.isIntersecting) enciende(x.target); }), {rootMargin: '300px 0px'});
  T.teclas = caja => ojo.observe(caja);

  function monta(caja) {
    const D = caja._d || (caja._d = T.datos(caja));
    const [H, A] = D.n, el = D.el;
    const de = n => n.startsWith('el ') ? 'del ' + n.slice(3) : 'de ' + n;
    /* [nombre, con qué marcadores se gana, sitio de su cifra en los datos] */
    const M = [[`Gana: ${H}`, (i, j) => i > j, 0], ['Empate', (i, j) => i === j, 1], [`Gana: ${A}`, (i, j) => i < j, 2], ['Más de 2,5 goles', (i, j) => i + j > 2, 3],
      ['Menos de 2,5 goles', (i, j) => i + j < 3, 4], ['Ambos marcan: Sí', (i, j) => i && j, 5], [`Doble oportunidad: ${H} o empate`, (i, j) => i >= j, 6],
      [`Doble oportunidad: ${A} o empate`, (i, j) => i <= j, 7], [`${H} marca`, (i, j) => i > 0, 8], [`${A} marca`, (i, j) => j > 0, 9]];
    if (!caja._dom) {
      caja._dom = true;
      caja.insertAdjacentHTML('beforeend', '<div class="tk-lz"><span class="tk-eje l"><img alt=""><span></span></span><span class="tk-eje v"><img alt=""><span></span></span></div>'
        + '<div class="tk-tx"><div aria-live="polite"><div class="tk-tp"></div><div class="tk-no"></div><div class="tk-pc" aria-hidden="true"></div><div class="tk-cu"></div><div class="tk-sr"></div></div><div class="tk-ch"></div></div>');
      const [l, v] = caja.querySelectorAll('.tk-eje');
      l.querySelector('img').src = D.img[0]; v.querySelector('img').src = D.img[1];
    }
    const $ = q => caja.querySelector(q), lz = $('.tk-lz'), ejeL = $('.tk-eje.l'), ejeV = $('.tk-eje.v');
    const cv = document.createElement('canvas'); cv.tabIndex = 0; cv.setAttribute('role', 'application'); cv.setAttribute('aria-label', 'Marcadores: muévete con las flechas y pulsa Intro');
    lz.prepend(cv);
    const Tr = window.THREE, ac = new AbortController(), oye = (n, f) => cv.addEventListener(n, f, {signal: ac.signal}), movil = matchMedia('(pointer:coarse)').matches;
    const R = new Tr.WebGLRenderer({canvas: cv, antialias: true, powerPreference: 'high-performance'});
    R.outputEncoding = Tr.sRGBEncoding; R.toneMapping = Tr.ACESFilmicToneMapping; R.toneMappingExposure = .92; R.shadowMap.enabled = true; R.shadowMap.type = Tr.PCFSoftShadowMap;
    const E = new Tr.Scene(); E.background = new Tr.Color(0x0c1c2c);
    const C = new Tr.PerspectiveCamera(30, 1, .5, 900), V = (x, y, z) => new Tr.Vector3(x, y, z), lin = c => new Tr.Color(c).convertSRGBToLinear(), quieto = () => T.quieto();
    { const g = new Tr.Scene(), m = (c, x, y, z, a, b) => { const o = new Tr.Mesh(new Tr.PlaneGeometry(a, b), new Tr.MeshBasicMaterial({color: c, side: Tr.DoubleSide})); o.position.set(x, y, z); o.lookAt(0, 0, 0); g.add(o); };
      g.background = new Tr.Color(0x1b2a3a); m(new Tr.Color(6, 6.2, 6.6), -6, 9, 3, 7, 3); m(new Tr.Color(3.4, 3.1, 2.6), 8, 7, -5, 6, 4); m(new Tr.Color(1.6, 1.9, 2.4), 0, 3, -11, 16, 3); m(new Tr.Color(1.2, 1.1, 1), 0, 4, 11, 14, 2);
      const p = new Tr.PMREMGenerator(R); E.environment = p.fromScene(g, .03).texture; p.dispose(); g.traverse(o => { o.geometry && o.geometry.dispose(); o.material && o.material.dispose(); }); }
    const L = new Tr.DirectionalLight(0xfff1dd, 1.05); L.position.set(-9, 17, 7); L.castShadow = true; L.shadow.mapSize.set(movil ? 1024 : 2048, movil ? 1024 : 2048);
    Object.assign(L.shadow.camera, {left: -9, right: 9, top: 9, bottom: -9, near: 4, far: 44}); L.shadow.bias = -.0006; L.shadow.normalBias = .03; L.shadow.radius = 3;
    E.add(L, new Tr.HemisphereLight(0x9fc0e6, 0x1a2430, .2));
    /* tecla: faldón que se estrecha, canto redondo y hueco para el dedo */
    const TK = (() => { const N_ = 64, pr = [[.485, -3.6, .10], [.485, -.62, .10], [.475, -.5, .10], [.40, .0, .12], [.392, .035, .125], [.378, .062, .13], [.355, .074, .135], [.26, .058, .12], [.13, .043, .07], [.001, .038, .0005]], p = [], uv = [], ix = [];
      const c = (a, h, r) => { const x = Math.cos(a), y = Math.sin(a), m = 1 / Math.pow(Math.pow(Math.abs(x), 7) + Math.pow(Math.abs(y), 7), 1 / 7); return [x * m * h, y * m * h]; };
      pr.forEach(([h, y, r]) => { for (let j = 0; j <= N_; j++) { const [x, z] = c(j / N_ * Math.PI * 2 + Math.PI / 4, h, r); p.push(x, y, z); uv.push(.5 + x / .8, .5 - z / .8); } });
      const w = N_ + 1; for (let k = 0; k < pr.length - 1; k++) for (let j = 0; j < N_; j++) { const a = k * w + j; ix.push(a, a + w, a + 1, a + 1, a + w, a + w + 1); }
      const g = new Tr.BufferGeometry(); g.setAttribute('position', new Tr.Float32BufferAttribute(p, 3)); g.setAttribute('uv', new Tr.Float32BufferAttribute(uv, 2)); g.setIndex(ix);
      g.addGroup(0, 4 * N_ * 6, 1); g.addGroup(4 * N_ * 6, ix.length - 4 * N_ * 6, 0); g.computeVertexNormals(); const No = g.attributes.normal;
      for (let k = 0; k < pr.length; k++) for (const q of ['X', 'Y', 'Z']) { const m = (No['get' + q](k * w) + No['get' + q](k * w + N_)) / 2; No['set' + q](k * w, m); No['set' + q](k * w + N_, m); }
      if (No.getY((pr.length - 2) * w) < 0) { for (let i = 0; i < ix.length; i += 3) { const t = ix[i]; ix[i] = ix[i + 1]; ix[i + 1] = t; } g.setIndex(ix); g.computeVertexNormals(); }
      return g; })();
    const lie = (s, f) => { const c = document.createElement('canvas'); c.width = c.height = s; f(c.getContext('2d'), s); const t = new Tr.CanvasTexture(c); t.anisotropy = 8; t.encoding = Tr.sRGBEncoding; return t; };
    const gra = lie(256, (g, s) => { const d = g.createImageData(s, s); for (let i = 0; i < d.data.length; i += 4) { const v = 118 + Math.random() * 26; d.data[i] = d.data[i + 1] = d.data[i + 2] = v; d.data[i + 3] = 255; } g.putImageData(d, 0, 0); }); gra.encoding = Tr.LinearEncoding;
    const plas = c => ({color: c, roughness: .56, metalness: 0, clearcoat: .16, clearcoatRoughness: .5, bumpMap: gra, bumpScale: .0022, envMapIntensity: .5});
    const ENC = lin(0xff9a00);
    const placa = new Tr.Mesh(new Tr.BoxGeometry(7.1, 1.1, 7.1), new Tr.MeshPhysicalMaterial({color: lin(0x16212c), metalness: .75, roughness: .34, envMapIntensity: 1})); placa.position.y = -1.15; placa.receiveShadow = true; E.add(placa);
    const suelo = new Tr.Mesh(new Tr.PlaneGeometry(90, 90), new Tr.MeshStandardMaterial({color: lin(0x12283c), roughness: .85, envMapIntensity: .4})); suelo.rotation.x = -Math.PI / 2; suelo.position.y = -1.7; suelo.receiveShadow = true; E.add(suelo);
    const luz = lie(128, (g, s) => { const d = g.createRadialGradient(s / 2, s / 2, s * .12, s / 2, s / 2, s / 2); d.addColorStop(0, 'rgba(255,170,40,1)'); d.addColorStop(.45, 'rgba(255,140,20,.5)'); d.addColorStop(1, 'rgba(255,120,0,0)'); g.fillStyle = d; g.fillRect(0, 0, s, s); });
    const col = [osc(D.c[0]), osc(D.c[1])];
    if (lum(rgb(col[0])) < .02) col[0] = '#3a4d78';
    if (lum(rgb(col[1])) < .02) col[1] = '#54606c';
    const X = j => (j - 2.5) * 1.06, Z = i => (i - 2.5) * 1.06;
    const K = [];
    for (let i = 0; i < 6; i++) for (let j = 0; j < 6; j++) {
      const p = D.g[i * 6 + j] / 1e12, css = i > j ? col[0] : i < j ? col[1] : '#66727e';
      const mk = on => lie(256, (g, s) => { g.fillStyle = on ? '#ffa50f' : css; g.fillRect(0, 0, s, s); g.fillStyle = on ? '#1a1204' : '#f4f8fb'; g.textAlign = 'center'; g.textBaseline = 'middle'; const x = i === 5 || j === 5; g.font = `400 ${s * (x ? .3 : .38)}px Anton,sans-serif`; g.fillText(`${i === 5 ? '5+' : i}${x ? ' - ' : '-'}${j === 5 ? '5+' : j}`, s / 2, s * .5); });
      const k = {i, j, p, on: 0, a: 0, y: 0, v: 0, h: 0, ap: 0, dm: 0, b: lin(css), t0: mk(0), t1: mk(1)};
      k.mt = new Tr.MeshPhysicalMaterial({...plas(0xffffff), map: k.t0});
      k.ms = new Tr.MeshPhysicalMaterial({...plas(0xffffff), emissive: new Tr.Color(0xff8a00), emissiveIntensity: 0}); k.ms.color.copy(k.b);
      k.o = new Tr.Mesh(TK, [k.mt, k.ms]); k.o.castShadow = k.o.receiveShadow = true; k.o.position.set(X(j), 0, Z(i)); E.add(k.o);
      k.l = new Tr.Mesh(new Tr.PlaneGeometry(1.9, 1.9), new Tr.MeshBasicMaterial({map: luz, blending: Tr.AdditiveBlending, transparent: true, depthWrite: false, opacity: 0}));
      k.l.rotation.x = -Math.PI / 2; k.l.position.set(X(j), -.592, Z(i)); E.add(k.l);
      K.push(k);
    }
    const MX = Math.max(...K.map(k => k.p)); K.forEach(k => { k.h = Math.pow(k.p / MX, .8) * 1.9; });
    /* marco blanco: dónde está quien maneja el teclado */
    const aro = new Tr.Group(), aroM = new Tr.MeshBasicMaterial({color: 0xffffff});
    for (const [x, z, a, b] of [[0, -.47, 1.0, .06], [0, .47, 1.0, .06], [-.47, 0, .06, 1.0], [.47, 0, .06, 1.0]]) { const o = new Tr.Mesh(new Tr.BoxGeometry(a, .05, b), aroM); o.position.set(x, 0, z); aro.add(o); }
    aro.visible = false; E.add(aro);

    const S = caja._st || (caja._st = {m: 5, res: null, cur: [1, 1]});
    let met = 0, ens = null, gx = 0, tx = 0, sob = null, cam = {d: 22, o: V(0, 0, 0), e: .9}, W = 1, Hh = 1, cal = 1, vis = false, id = 0, u = 0, lento = 16, nf = 0, sucio = 3, muerto = false, teclado = false, mo = null;
    const meta = () => S.res ? D.g[S.res[0] * 6 + S.res[1]] / 1e12 : D.p[M[S.m][2]] / 100;
    const pinta_pc = v => { $('.tk-pc').textContent = v > 0 && v < .01 ? '<1' + PC : Math.round(v * 100) + PC; };
    const chips = $('.tk-ch');
    chips.innerHTML = M.map((m, i) => `<button type="button" data-m="${i}"><span>${m[0]}</span><b>${D.p[m[2]]}${PC}</b></button>`).join('');
    function cuenta() {
      const s = K.filter(k => k.on);
      met = meta();
      const cuota = S.res ? (met >= .01 ? fm(1 / met, 2) : '') : D.q[M[S.m][2]];
      const c = cuota ? `Cuota justa ${cuota}. ` : '';
      const dos = x => x === 5 ? '5 o más' : x;
      if (S.res) { $('.tk-tp').textContent = 'Si acaba así'; $('.tk-no').textContent = `${H} ${dos(S.res[0])}-${dos(S.res[1])} ${A}`; $('.tk-cu').textContent = c + 'Estas apuestas saldrían:'; }
      else { $('.tk-tp').textContent = 'La apuesta'; $('.tk-no').textContent = M[S.m][0]; $('.tk-cu').textContent = c + `La ganas con los ${s.length} marcadores encendidos.`; }
      $('.tk-sr').textContent = met > 0 && met < .01 ? 'Menos del 1' + PC : Math.round(met * 100) + PC;
      chips.querySelectorAll('button').forEach(b => { const q = !!M[b.dataset.m][1](...(S.res || [0, 0])); b.classList.toggle('si', !!S.res && q); b.classList.toggle('nx', !!S.res && !q); b.setAttribute('aria-pressed', !S.res && +b.dataset.m === S.m); });
      if (ens === null || quieto()) { ens = met; pinta_pc(ens); }
      despierta();
    }
    const enciende_teclas = f => K.forEach(k => { const v = f(k) ? 1 : 0; if (v !== k.on) { k.on = v; if (!quieto()) k.v -= 1.4; } });
    const pon = () => enciende_teclas(k => S.res ? k.i === S.res[0] && k.j === S.res[1] : M[S.m][1](k.i, k.j));
    const elige = m => { S.res = null; S.m = m; pon(); cuenta(); };
    const marca = k => { if (S.res && S.res[0] === k.i && S.res[1] === k.j) return elige(S.m); S.res = [k.i, k.j]; S.cur = [k.i, k.j]; pon(); cuenta(); };
    chips.onclick = e => { const b = e.target.closest('button'); if (b) elige(+b.dataset.m); };

    /* encuadre: la distancia y el centro con los que el tablero cabe entero, dejando sitio a los rótulos */
    const PUNTOS = []; for (const x of [-3.2, 3.2]) for (const z of [-3.2, 3.2]) for (const y of [-1.2, 2.1]) PUNTOS.push(V(x, y, z));
    function encuadra() {
      const ancho = W >= 520, izq = ancho ? 108 : 6, der = 6, arr = ancho ? 10 : 48, aba = 50;
      ejeL.classList.toggle('col', ancho);
      const e = Hh > W ? 1.22 : 1.08, o = V(0, 0, 0); let d = 24; C.fov = 30; C.aspect = W / Hh; C.updateProjectionMatrix();
      const dir = V(0, Math.sin(e), Math.cos(e)), der_ = V(1, 0, 0), sube = V(0, Math.cos(e), -Math.sin(e)), th = Math.tan(15 * Math.PI / 180);
      for (let n = 0; n < 10; n++) {
        C.position.copy(dir).multiplyScalar(d).add(o); C.lookAt(o); C.updateMatrixWorld();
        let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
        for (const p of PUNTOS) { const q = p.clone().project(C), x = (q.x * .5 + .5) * W, y = (-q.y * .5 + .5) * Hh; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
        const k = Math.max((x1 - x0) / (W - izq - der), (y1 - y0) / (Hh - arr - aba));
        const dx = (x0 + x1) / 2 - (izq + (W - izq - der) / 2), dy = (y0 + y1) / 2 - (arr + (Hh - arr - aba) / 2), u_ = 2 * d * th / Hh;
        o.addScaledVector(der_, dx * u_).addScaledVector(sube, -dy * u_); d *= k;
      }
      cam = {d, o, e};
      rotulos();
    }
    function rotulos() {
      C.position.set(cam.o.x, cam.o.y + Math.sin(cam.e) * cam.d, cam.o.z + Math.cos(cam.e) * cam.d); C.lookAt(cam.o); C.updateMatrixWorld();
      const pr = p => { const q = p.clone().project(C); return [(q.x * .5 + .5) * W, (-q.y * .5 + .5) * Hh]; };
      const ancho = W >= 520;
      ejeL.querySelector('span').innerHTML = ancho ? `Goles ↓<br>${de(el[0])}` : `Goles ${de(el[0])} ↓`;
      ejeV.querySelector('span').textContent = `Goles ${de(el[1])} →`;
      const al = ejeL.offsetWidth, hl = ejeL.offsetHeight, av = ejeV.offsetWidth, hv = ejeV.offsetHeight;
      let p = pr(V(-3.45, -.5, 0));
      const lx = ancho ? Math.max(6, p[0] - al - 2) : 10, ly = ancho ? p[1] - hl / 2 : 8;
      ejeL.style.transform = `translate(${lx}px,${ly}px)`;
      p = pr(V(0, -1.2, 3.45));
      ejeV.style.transform = `translate(${cl(p[0] - av / 2, 6, Math.max(6, W - av - 6))}px,${Math.min(Hh - hv - 6, p[1] + 6)}px)`;
    }
    function tam() {
      W = lz.clientWidth; Hh = lz.clientHeight; if (!W || !Hh) return;
      R.setPixelRatio(Math.min(devicePixelRatio || 1, 2) * cal); R.setSize(W, Hh, false); encuadra(); sucio = 3; despierta();
    }
    function paso(dt, real) {
      let m = false;
      const red = quieto();
      for (const k of K) {
        const d = k.h + (k.on ? .10 : 0) + (sob === k ? .12 : 0) - (k.ap ? .34 : 0);
        k.v += ((d - k.y) * 320 - k.v * 21) * dt; k.y += k.v * dt;
        if (red) { k.y = d; k.v = 0; }
        if (Math.abs(d - k.y) > .0008 || Math.abs(k.v) > .004) m = true; else { k.y = d; k.v = 0; }
        if (k.o.position.y !== k.y - .05) m = true;
        k.o.position.y = k.y - .05;
        const a = k.a; k.a += (k.on - k.a) * (red ? 1 : 1 - Math.exp(-dt * (k.on ? 22 : 11))); if (Math.abs(k.on - k.a) < .004) k.a = k.on;
        const d0 = k.dm, dq = met > 0 && !k.on ? 1 : 0; k.dm += (dq - k.dm) * (red ? 1 : 1 - Math.exp(-dt * 12)); if (Math.abs(dq - k.dm) < .004) k.dm = dq;
        if (a !== k.a || d0 !== k.dm || !k.ini) { m = true; k.ini = true; k.mt.map = k.a > .5 ? k.t1 : k.t0; k.ms.color.copy(k.b).multiplyScalar(1 - .62 * k.dm).lerp(ENC, k.a); k.mt.color.setScalar(mix(1 - .55 * k.dm, 1, k.a)); k.ms.emissiveIntensity = k.a * .05; k.l.material.opacity = k.a * .85; }
      }
      const cur = K[S.cur[0] * 6 + S.cur[1]]; aro.visible = teclado; aro.position.set(cur.o.position.x, cur.o.position.y + .12, cur.o.position.z);
      const e = ens; ens += (met - ens) * (red ? 1 : 1 - Math.exp(-real * 11)); if (Math.abs(met - ens) < .0004) ens = met;
      if (e !== ens) { pinta_pc(ens); m = true; }
      if (Math.abs(tx - gx) > .0005) { gx += (tx - gx) * (1 - Math.exp(-dt * 5)); m = true; }
      const az = gx * .34;
      C.position.set(cam.o.x + Math.sin(az) * Math.cos(cam.e) * cam.d, cam.o.y + Math.sin(cam.e) * cam.d, cam.o.z + Math.cos(az) * Math.cos(cam.e) * cam.d); C.lookAt(cam.o); C.updateMatrixWorld();
      return m;
    }
    const bucle = n => {
      id = 0; if (muerto || !vis || document.hidden) return;
      const d = n - (u || n - 16); u = n;
      if (d < 200 && ++nf > 60) { lento += (d - lento) * .05; if (lento > 24 && cal > .55) { cal *= .85; nf = 20; tam(); } }
      const mueve = paso(cl(d / 1000, .001, .034), cl(d / 1000, .001, .12));
      if (mueve || sucio > 0) { sucio--; R.render(E, C); id = requestAnimationFrame(bucle); } else u = 0;
    };
    const despierta = () => { sucio = Math.max(sucio, 2); if (!id && vis && !muerto && !document.hidden) { u = 0; id = requestAnimationFrame(bucle); } };

    /* tocar, pasar el ratón y teclado */
    const ray = new Tr.Raycaster(), pt = new Tr.Vector2();
    const da = e => { const r = cv.getBoundingClientRect(); pt.set((e.clientX - r.left) / r.width * 2 - 1, -(e.clientY - r.top) / r.height * 2 + 1); ray.setFromCamera(pt, C); const h = ray.intersectObjects(K.map(k => k.o))[0]; return h ? K.find(k => k.o === h.object) : null; };
    const suelta_dedo = () => { if (mo) mo.k.ap = 0; mo = null; despierta(); };
    oye('pointerdown', e => { teclado = false; const k = da(e); if (!k) return despierta(); mo = {k, x: e.clientX, y: e.clientY}; k.ap = 1; despierta(); });
    oye('pointermove', e => {
      if (e.pointerType === 'mouse') { const r = cv.getBoundingClientRect(); tx = quieto() ? 0 : (e.clientX - r.left) / r.width - .5; const k = da(e); if (k !== sob) { sob = k; cv.style.cursor = k ? 'pointer' : ''; } despierta(); }
      else if (mo && Math.hypot(e.clientX - mo.x, e.clientY - mo.y) > 9) suelta_dedo();
    });
    oye('pointerup', e => { if (!mo) return; const {k, x, y} = mo; suelta_dedo(); if (Math.hypot(e.clientX - x, e.clientY - y) <= 9) marca(k); });   // la tecla se hunde al pulsar: manda dónde se puso el dedo
    oye('pointercancel', suelta_dedo);
    oye('pointerleave', () => { sob = null; tx = 0; despierta(); });
    oye('focus', () => { teclado = cv.matches(':focus-visible'); despierta(); });
    oye('blur', () => { teclado = false; despierta(); });
    oye('keydown', e => {
      const paso_ = {ArrowLeft: [0, -1], ArrowRight: [0, 1], ArrowUp: [-1, 0], ArrowDown: [1, 0]}[e.key];
      if (paso_) { S.cur = [cl(S.cur[0] + paso_[0], 0, 5), cl(S.cur[1] + paso_[1], 0, 5)]; teclado = true; const [i, j] = S.cur; $('.tk-sr').textContent = `${H} ${i === 5 ? '5 o más' : i}, ${A} ${j === 5 ? '5 o más' : j}`; }
      else if (e.key === 'Enter' || e.key === ' ') { teclado = true; marca(K[S.cur[0] * 6 + S.cur[1]]); }
      else if (e.key === 'Escape' && S.res) elige(S.m);
      else return;
      e.preventDefault(); e.stopPropagation(); despierta();
    });
    cv.addEventListener('webglcontextlost', e => { e.preventDefault(); if (!muerto) { suelta(); quita(caja); caja._no = true; } }, {signal: ac.signal});
    const ro = new ResizeObserver(tam), io = new IntersectionObserver(e => { vis = e[e.length - 1].isIntersecting; if (vis) despierta(); }, {threshold: .02});
    document.addEventListener('visibilitychange', () => { if (!document.hidden) despierta(); }, {signal: ac.signal});

    function apaga() {
      muerto = true; cancelAnimationFrame(id); ac.abort(); ro.disconnect(); io.disconnect();
      E.traverse(o => { if (o.geometry) o.geometry.dispose(); for (const m of [].concat(o.material || [])) m.dispose(); if (o.shadow && o.shadow.map) o.shadow.map.dispose(); });
      for (const k of K) { k.t0.dispose(); k.t1.dispose(); }
      gra.dispose(); luz.dispose(); TK.dispose(); E.environment && E.environment.dispose(); R.dispose(); R.forceContextLoss(); cv.remove();
    }
    pon(); K.forEach(k => { k.y = k.h + (k.on ? .1 : 0); k.a = k.on; }); cuenta();
    lz.classList.add('ok'); ro.observe(lz); io.observe(lz); tam();
    caja._ver = {K, S, elige, marca: (i, j) => marca(K[i * 6 + j]), M, quieto: () => !id};
    return () => { lz.classList.remove('ok'); apaga(); };
  }
})();
