"""La cartera de apuestas de la pestaña Apuestas (25/12/2026, boceto aprobado): un billete por partido en una pila que se
saca, se gira (con el dedo o con «Por qué») y se devuelve. En ancho, la pila a la izquierda y el billete elegido al lado.

El HTML lleva cada billete entero, por delante y por detrás (sin JavaScript se ven en columna, por delante). `JS` solo monta
la pila cuando el bloque tiene anchura, es decir, al abrir la pestaña o la jornada."""
from __future__ import annotations

import html

e = html.escape


def carta(sid: str, home: str, away: str, cuando: str, delante: str, detras: list, *, cuota: str = "", marcador: str = "",
          ir: str = "", elegido: bool = False) -> str:
    """Un billete. `delante`: las apuestas de la cara de delante; `detras`: [(clave, rótulo, html)] de las pestañas de la
    cara de atrás (vacío: el billete no se gira); `marcador`: «2-1» en un partido jugado."""
    from . import crests, nombres
    from .report import colores_partido
    h, a = e(nombres.corto(home)), e(nombres.corto(away))
    ch, ca = colores_partido(home, away)
    medio = f" <em>{marcador}</em> " if marcador else " - "

    def cab(tag: str) -> str:
        return (f"<div class='ct-ce' style='--h:{ch};--a:{ca}'><span class='ct-co' aria-hidden='true'></span>"
                f"<span class='ct-n'><b>{h}{medio}{a}</b><small>{e(cuando)}</small></span>{tag}</div>")

    por_que = any(k != "s" for k, _, _ in detras)
    boton = "Por qué" if por_que else "Lo más seguro"
    frente = (cab(f"<span class='ct-et'>{cuota}</span>" if cuota else "")
              + f"<div class='ct-cu'><div class='ct-gr'>{crests.img(home, 88)}<span>{marcador or 'vs'}</span>{crests.img(away, 88)}</div>"
              + delante + "<div class='ct-ac'>"
              + (f"<button type='button' class='ct-vu'>{boton}</button>" if detras else "")
              + f"<a class='ct-ir' href='#{ir}'>Ver el partido</a></div></div>")
    atras = ""
    if detras:
        tabs = "".join(f"<button type='button' data-k='{k}' aria-pressed='{'true' if i == 0 else 'false'}'>{e(rot)}</button>"
                       for i, (k, rot, _) in enumerate(detras))
        pans = "".join(f"<div class='ct-pan{' on' if i == 0 else ''}' data-k='{k}'>{cont}</div>" for i, (k, _, cont) in enumerate(detras))
        atras = (f"<div class='ct-cara ct-d'>{cab('')}<div class='ct-cu'><div class='ct-seg'>{tabs}</div><div class='ct-pans'>{pans}</div>"
                 "<div class='ct-ac'><button type='button' class='ct-vu'>Volver a la apuesta</button></div></div></div>")
    aria = f"{h} - {a}" + (f", {marcador}" if marcador else "") + f", {e(cuando)}"
    return (f"<article class='ct-b{' ct-jug' if marcador else ''}' data-m='{sid}'{' data-on' if elegido else ''} aria-label='{aria}'>"
            f"<div class='ct-cara ct-a'>{frente}</div>{atras}</article>")


def pila(cartas: str) -> str:
    return (f"<div class='ct' role='group' aria-label='Partidos de la jornada'><div class='ct-s' aria-hidden='true'></div>"
            f"<div class='ct-pila'>{cartas}</div></div>")


CSS = """
.ct { position: relative; margin-bottom: 14px; }
.ct-s { height: 0; }
.ct-pila { display: grid; gap: 14px; justify-content: center; grid-template-columns: minmax(0, 470px); }
.ct-b { display: grid; min-width: 0; grid-template-columns: minmax(0, 1fr); color: #12263a; touch-action: pan-y; }
.ct-b:focus { outline: none; }
.ct-cara { grid-area: 1 / 1; display: flex; flex-direction: column; min-width: 0; min-height: 0; background: #fff;
  box-shadow: 0 -1px 0 rgba(255,255,255,.16), 0 14px 34px rgba(10,28,48,.22); }
.ct-d { display: none; }
.ct-b .ct-ac button { display: none; }
.ct-ce { height: 66px; flex: none; background: #12263a; color: #fff; display: grid; grid-template-columns: 34px minmax(0, 1fr) auto;
  gap: 12px; align-items: center; padding-right: 14px; }
.ct-co { align-self: stretch; background: linear-gradient(115deg, var(--h) 50%, var(--a) 50.6%); }
.ct-n { min-width: 0; text-align: left; }
.ct-n b { display: block; font: 400 21px/1.15 Anton, "Arial Narrow", sans-serif; letter-spacing: .01em; color: #fff; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ct-n b em { font-style: normal; color: #f0b23e; }
.ct-n small { display: block; font: 500 15px/1.2 "Roboto Condensed", sans-serif; color: #c9d6e3; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ct-et { background: #f0b23e; color: #12263a; font: 400 21px/1 Anton, sans-serif; padding: 8px 9px 7px; font-variant-numeric: tabular-nums; }
.ct-cu { flex: 1; min-height: 0; padding: 18px 20px; display: flex; flex-direction: column; gap: 16px; }
.ct-gr { display: flex; justify-content: center; gap: 26px; align-items: center; margin-block: auto; }
.ct-gr .cr { flex: none; }
.ct-gr span { font: 400 30px/1 Anton, sans-serif; white-space: nowrap; }
.ct-ac { display: flex; gap: 8px; margin-top: auto; flex: none; }
html body .ct .ct-ac > * { flex: 1; min-width: 0; min-height: 44px; box-sizing: border-box; display: flex; align-items: center; justify-content: center; text-align: center;
  border: 0; border-radius: 0; padding: 4px 10px; margin: 0; font: 700 16px/1.2 "Roboto Condensed", sans-serif; text-transform: none; letter-spacing: 0;
  background: #12263a; color: #fff; text-decoration: none; cursor: pointer; transition: transform .16s cubic-bezier(.23,1,.32,1), background-color .16s; }
html body .ct:not(.ct-on) .ct-ac button { display: none; }
html body .ct .ct-ac > .ct-vu { background: #f0b23e; color: #12263a; }
html body .ct .ct-ac > :active { transform: scale(.97); }
@media (hover: hover) { html body .ct .ct-ac > .ct-ir:hover { background: #23466b; } html body .ct .ct-ac > .ct-vu:hover { background: #ffc75a; } }
html body .ct :is(button, a):focus-visible { outline: 3px solid #f0b23e; outline-offset: 2px; }
.ct-b:focus-visible .ct-ce { box-shadow: inset 0 0 0 3px #f0b23e; }

/* las apuestas de la cara de delante (también las ya jugadas, con su resultado) */
html body .ct .rc-card { border: 0; background: none; box-shadow: none; padding: 0; margin: 0; max-width: none; display: grid; gap: 14px; }
html body .ct .rc-r { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 4px 14px; align-items: start; padding: 0 0 0 14px;
  border: 0; border-left: 4px solid #f0b23e; background: none !important; box-shadow: none !important; }
html body .ct .rc-r.a { border-left-color: #12263a !important; }
html body .ct .rc-r > .rc-t { grid-column: 1 / -1; display: block; padding: 0; margin: 0; font: 700 14px/1.2 "Roboto Condensed", sans-serif; text-transform: uppercase; letter-spacing: .06em; color: #4c6178; text-align: left; }
html body .ct .rc-r > b { grid-column: 1; min-width: 0; display: block; font: 400 27px/1.2 Anton, sans-serif !important; text-transform: none; letter-spacing: .01em; color: #12263a; text-align: left; overflow-wrap: break-word; }
html body .ct .rc-r.a > b { font-size: 22px !important; }
html body .ct .rc-r > b > span { display: block; padding: 0; background: none; }
html body .ct .rc-r > b > i { font: inherit; font-style: normal; color: #b67a0a; margin-right: .3em; }
html body .ct .rc-r > b > i + span { display: inline; }
html body .ct .rc-r > b > span > i { font: inherit; font-style: normal; color: #b67a0a; margin-right: .3em; }
html body .ct .rc-r > .rc-res { grid-column: 2; grid-row: 2; align-self: start; }
html body .ct .rc-r > .rc-o { grid-column: 2; grid-row: 2; align-self: start; display: block; margin: 0; background: #f0b23e; color: #12263a; padding: 8px 9px 7px; }
html body .ct .rc-r.a > .rc-o { background: #12263a; color: #fff; }
html body .ct .rc-r > .rc-o > b { display: block; font: 400 21px/1 Anton, sans-serif; color: inherit; font-variant-numeric: tabular-nums; }
html body .ct .rc-o > i { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
html body .ct .ct-jug .rc-r { grid-template-columns: auto minmax(0, 1fr); }
html body .ct .ct-jug .rc-r > b { grid-column: 1 / -1; }
html body .ct .ct-jug .rc-r > .rc-res { grid-column: 1; grid-row: 3; text-align: left; }
html body .ct .ct-jug .rc-r > .rc-o { grid-column: 2; grid-row: 3; justify-self: end; align-self: center; background: none; color: #4c6178; padding: 0; font: 700 14px "Roboto Condensed", sans-serif; }
html body .ct .ct-jug .rc-r > .rc-o > b { display: inline; font-size: 19px; color: #12263a; margin-left: 6px; }
html body .ct-cu > .note { margin: 0; text-align: justify; hyphens: auto; }

/* la cara de atrás: pestañas y el porqué en compacto */
.ct-d .ct-cu { padding: 12px 16px 16px; gap: 10px; font: 500 16px/1.35 "Roboto Condensed", sans-serif; }
.ct-seg { display: flex; border-bottom: 2px solid #c9d5e0; flex: none; }
html body .ct .ct-seg button { flex: 1 1 0; min-width: 0; min-height: 44px; margin: 0 0 -2px; padding: 4px 4px; border: 0; border-bottom: 3px solid transparent; border-radius: 0;
  background: none; box-shadow: none; color: #12263a; font: 700 15px/1.15 "Roboto Condensed", sans-serif; cursor: pointer; }
html body .ct .ct-seg button[aria-pressed="true"] { background: #12263a; color: #fff; border-bottom-color: #f0b23e; }
.ct-pans { display: grid; grid-template-columns: minmax(0, 1fr); flex: 1; min-height: 0; }
.ct-pan { grid-area: 1 / 1; min-width: 0; min-height: 0; visibility: hidden; }
.ct-pan.on { visibility: visible; }
html body .ct .rc-mx { margin: 0; padding: 0; border: 0; }
html body .ct .pq { display: grid; gap: 9px; }
html body .ct .pq p { margin: 0; text-align: justify; hyphens: auto; text-wrap: pretty; font: 500 16px/1.35 "Roboto Condensed", sans-serif; color: #12263a; }
html body .ct .pq .pq-idea { background: none; box-shadow: none; border: 0; padding: 0; }
html body .ct .pq .pq-idea p { font-weight: 700; font-size: 17px; }
.ct .pq .pq-lab, .ct .pq .pq-h, .ct .pq .pq-tor svg { display: none; }
html body .ct .pq .pq-rz { display: grid; grid-template-columns: minmax(0, 1fr); gap: 7px; }
html body .ct .pq .pq-card { display: grid; grid-template-columns: 86px minmax(0, 1fr); gap: 4px 12px; align-items: center; align-content: center;
  background: #eef3f7; box-shadow: none; padding: 7px 12px; }
.ct .pq .pq-card p { display: none; }
html body .ct .pq .pq-t { font: 700 15px/1.2 "Roboto Condensed", sans-serif; text-transform: none; letter-spacing: 0; color: #12263a; grid-column: 2; grid-row: 1; }
html body .ct .pq .pq-n { font: 400 23px/1 Anton, sans-serif; grid-column: 1; grid-row: 1 / 3; white-space: nowrap; }
html body .ct .pq .pq-cas, html body .ct .pq .pq-br { grid-column: 2; grid-row: 2; }
html body .ct .pq .pq-cas i { height: 7px; flex: 0 1 22px; aspect-ratio: auto; background: #c5d1dc; }
html body .ct .pq .pq-cas i.on { background: #f0b23e; }
.ct .pq .pq-bar { height: 7px; }
html body .ct .pq .pq-card.ct-la { display: block; }
html body .ct .pq .pq-card.ct-la .pq-n { white-space: normal; font-size: 20px; margin: 2px 0; }
html body .ct .pq .pq-card.ct-la .pq-n.ct-nm { font-size: 18px; line-height: 1.25; } .ct .pq .ct-nm a.pl { color: inherit; }
html body .ct .pq .pq-tor { display: block; background: none; box-shadow: none; border: 0; border-left: 4px solid #b3382c; padding: 0 0 0 9px; }
html body .ct .pq .pq-pie { display: flex; gap: 6px 14px; flex-wrap: wrap; font-weight: 700; }
html body .ct .pq .pq-tg { background: none; box-shadow: none; padding: 0; font: 700 16px/1.3 "Roboto Condensed", sans-serif; text-transform: none; letter-spacing: 0; color: #12263a; white-space: normal; }
html body .ct .pq a { color: inherit; text-decoration: underline; text-decoration-color: #f0b23e; text-decoration-thickness: 2px; text-underline-offset: 3px; }
html body .ct .rc-mx .rc-mt, html body .ct .rc-mx li { font-size: 15px; }
.ct .apm-s ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 7px; }
.ct .apm-s li { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 4px 12px; align-items: center; background: #eef3f7; padding: 8px 8px 8px 12px; }
.ct .apm-s li b { font: 700 16px/1.25 "Roboto Condensed", sans-serif; color: #12263a; text-align: left; }
.ct .apm-s li span:empty { display: none; }
.ct .apm-s li em { font: 400 19px/1 Anton, sans-serif; font-style: normal; color: #12263a; background: #fde9c2; padding: 6px 8px 5px; }
.ct .apm-s li em i { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }

/* la pila, una vez montada */
.ct.ct-on .ct-pila { display: block; position: relative; perspective: 1700px; overflow: clip; overflow-clip-margin: 24px; clip-path: inset(-30px -40px 0); }
.ct.ct-on .ct-b { position: absolute; left: 0; top: 0; transform-style: preserve-3d; cursor: pointer; grid-template-rows: minmax(0, 1fr);
  -webkit-user-select: none; user-select: none; }
.ct.ct-on .ct-cara { -webkit-backface-visibility: hidden; backface-visibility: hidden; }
.ct.ct-on .ct-d { display: flex; transform: rotateY(180deg); }
.ct.ct-on .ct-gu .ct-a > .ct-ce { height: var(--ct-fr, 66px); } .ct.ct-on .ct-ul .ct-a { clip-path: inset(0 0 calc(100% - var(--ct-fr, 66px)) 0); }
.ct.ct-on .ct-pans { grid-template-rows: minmax(0, 1fr); }
.ct.ct-on .ct-pan { overflow-y: auto; overflow-x: hidden; }
.ct.ct-on.ct-med .ct-b { position: relative; height: auto !important; transform: none !important; }
.ct.ct-on.ct-med .ct-pila { height: auto !important; }
html body .ct .ct-mas { display: flex; margin: 14px auto 0; min-height: 44px; padding: 0 18px; align-items: center; border: 0; border-radius: 0; background: #12263a; color: #fff;
  font: 700 16px/1.2 "Roboto Condensed", sans-serif; cursor: pointer; }
html body .ct .ct-mas[hidden] { display: none; }
@media (max-width: 420px) { .ct-cu { padding: 14px 14px; gap: 14px; } .ct-d .ct-cu { padding: 10px 12px 14px; } .ct-n b { font-size: 18px; }
  html body .ct .rc-r > b { font-size: 24px !important; } html body .ct .rc-r.a > b { font-size: 20px !important; } .ct-gr { gap: 20px; }
  html body .ct .pq .pq-card { grid-template-columns: 70px minmax(0, 1fr); gap: 4px 10px; padding: 7px 10px; } html body .ct .pq .pq-n { font-size: 20px; }
  html body .ct .ct-seg button { font-size: 14px; } }
@media (prefers-reduced-motion: reduce) { html body .ct .ct-ac > * { transition: none; } }
"""

JS = r"""<script>
(() => {   // la cartera de apuestas (futbol/cartera.py): se monta cuando su bloque tiene anchura
  if (window.LabCartera) return;
  const RED = matchMedia('(prefers-reduced-motion: reduce)');
  const cl = (x, a, b) => Math.min(b, Math.max(a, x));
  /* muelle: se puede cambiar de idea a mitad sin saltos */
  const muelle = (x, k, d) => ({ x, v: 0, o: x, paso(dt) {
    if (RED.matches) { const m = this.x !== this.o; this.x = this.o; this.v = 0; return m; }
    let n = Math.ceil(dt / .006); const h = dt / n;
    while (n--) { this.v += ((this.o - this.x) * k - this.v * d) * h; this.x += this.v * h; }
    if (Math.abs(this.o - this.x) < .0008 * Math.max(1, Math.abs(this.o)) && Math.abs(this.v) < .01 * Math.max(1, Math.abs(this.o) * .2)) { this.x = this.o; this.v = 0; return false; }
    return true; } });
  const motor = f => { let id = 0, u = 0; const b = n => { id = 0; const d = Math.max(0, Math.min(.034, (n - (u || n - 16)) / 1000)); u = n; if (f(d)) id = requestAnimationFrame(b); else u = 0; }; return () => { if (!id) id = requestAnimationFrame(b); }; };
  const TODAS = [];
  let arr = null;   // el gesto en curso

  function cartera(ct) {
    const pila = ct.querySelector('.ct-pila'), els = [...pila.children], n = els.length;
    if (!n) return null;
    let W = 0, BW = 0, H = 0, mov = false, sel = null, puesta = false;
    const B = els.map((o, i) => ({ i, o, a: o.querySelector('.ct-a'), d: o.querySelector('.ct-d'), x: muelle(0, 190, 24), y: muelle(0, 190, 24),
      s: muelle(1, 190, 24), g: muelle(0, 120, 17), z: 0, sob: 0, at: false, nc: false }));
    const inicial = B.find(b => b.o.hasAttribute('data-on')) || B[0];
    const mas = document.createElement('button'); mas.type = 'button'; mas.className = 'ct-mas'; mas.hidden = true; mas.textContent = 'Volver a los partidos'; ct.append(mas);
    ct.querySelectorAll('.pq-card').forEach(c => {
      const n = c.querySelector('.pq-n'); if (!n || n.textContent.length <= 7) return; c.classList.add('ct-la');
      // «1 titular de baja» no decía quién: van los nombres, que están en la frase que el billete no enseña
      const q = /de baja$/.test(n.textContent.trim()) ? [...c.querySelectorAll('p a.pl')] : []; if (!q.length) return;
      n.classList.add('ct-nm'); n.textContent = ''; q.forEach((a, i) => { if (i) n.append(i === q.length - 1 ? ' y ' : ', '); n.append(a.cloneNode(true)); });
    });
    ct.classList.add('ct-on');

    const pinta = () => {
      for (const b of B) {
        const f = ((b.g.x % 360) + 360) % 360, at = f > 90 && f < 270, quieta = Math.abs(f) < .01 || f > 359.99;
        b.o.style.transform = `translate3d(${b.x.x.toFixed(2)}px,${(b.y.x + b.z).toFixed(2)}px,0) scale(${b.s.x.toFixed(4)})` + (quieta ? '' : ` rotateY(${b.g.x.toFixed(2)}deg)`);
        b.at = at;
        if (b.d) { b.a.inert = at; b.d.inert = !at; b.a.style.visibility = at ? 'hidden' : ''; b.d.style.visibility = at ? '' : 'hidden'; }
      }
    };
    const va = motor(dt => {
      let m = false;
      for (const b of B) {
        for (const k of ['x', 'y', 's']) if (b[k].paso(dt)) m = true;
        if (!(arr && arr.b === b && arr.eje === 'h') && b.g.paso(dt)) m = true;
        const z = b.sob && b !== sel ? -16 : 0;
        if (Math.abs(z - b.z) > .1) { b.z += (z - b.z) * (1 - Math.exp(-dt * 16)); m = true; } else b.z = z;
      }
      pinta(); return m;
    });

    const coloca = ya => {
      if (!mov && !sel) sel = inicial;
      if (mov && n === 1) sel = B[0];
      const alto = H * 1.13 + 40, paso = mov ? 58 : n > 2 ? cl((alto - 44) / (n - 1), 62, 84) : 62, fr = mov ? 66 : Math.round(paso) + 4;   // la franja de cada billete guardado
      ct.style.setProperty('--ct-fr', fr + 'px');
      pila.style.height = Math.round(mov ? (sel ? H : (n - 1) * paso + fr) : Math.max(alto, n > 1 ? 20 + (n - 2) * paso + fr : 0)) + 'px';
      const ult = B.filter(b => b !== sel).pop();
      mas.hidden = !(mov && sel && n > 1);
      const m = Math.max(0, (W - BW - BW * 1.13) / 3), cx = (W - BW) / 2;
      let k = 0;
      for (const b of B) {
        const e = b === sel;
        if (mov) {
          if (!sel) { b.x.o = cx; b.y.o = b.i * paso; b.s.o = 1; }
          else if (e) { b.x.o = cx; b.y.o = 0; b.s.o = 1; }
          else { b.x.o = cx; b.y.o = H + 80 + k++ * 6; b.s.o = .96; }
        } else if (e) {   // la escala sale del centro: se descuenta para que la carta caiga donde toca
          b.s.o = 1.13; b.x.o = (n > 1 ? W - BW * 1.13 - m : (W - BW * 1.13) / 2) + BW * .065; b.y.o = 20 + H * .065;
        } else { b.x.o = m; b.y.o = 20 + k++ * paso; b.s.o = 1; }
        b.o.style.zIndex = e ? 40 : b.i + 1; b.o.classList.toggle('ct-gu', !e); b.o.classList.toggle('ct-ul', b === ult && !(mov && sel));
        b.o.inert = mov && !!sel && !e;
        b.o.querySelectorAll('.ct-cu').forEach(c => { c.inert = !e; });
        if (!e) b.g.o = Math.round(b.g.o / 360) * 360;
        if (ya) { b.x.x = b.x.o; b.y.x = b.y.o; b.s.x = b.s.o; if (!e) b.g.x = b.g.o; }
      }
      pinta(); va();
    };

    const medir = (w, fuerza) => {
      if (!w || (w === W && !fuerza)) return;
      W = w; mov = W < 900;
      BW = Math.floor(mov ? Math.min(W, 470) : Math.min(470, (W - 30) / 2.13));
      for (const b of B) b.o.style.width = BW + 'px';
      ct.classList.add('ct-med');
      H = 0; for (const b of B) H = Math.max(H, b.o.offsetHeight);
      ct.classList.remove('ct-med');
      H = cl(Math.ceil(H), 480, 640);
      for (const b of B) b.o.style.height = H + 'px';
      // nombres largos: la letra baja hasta que caben
      for (const t of ct.querySelectorAll('.ct-n b')) { t.style.fontSize = ''; let s = parseFloat(getComputedStyle(t).fontSize); while (t.scrollWidth > t.clientWidth && s > 13) t.style.fontSize = (--s) + 'px'; }
      coloca(true); puesta = true;
    };

    const arriba = () => {   // si el billete elegido queda fuera de la vista, se va a él
      const r = pila.getBoundingClientRect(), bar = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--ab-h')) || 0;
      if (r.top < bar || r.top > innerHeight * .6) { if (window.LabIr) window.LabIr(pila, { senal: false }); else pila.scrollIntoView({ block: 'start', behavior: RED.matches ? 'auto' : 'smooth' }); }
    };
    const saca = b => { sel = b; for (const x of B) x.sob = 0; coloca(); arriba(); };
    const guarda = () => { const s = sel; if (!mov || !s || n === 1) return; sel = null; coloca(); s.o.focus({ preventScroll: true }); };
    const vuelta = (b, d) => { if (!b.d) return; b.g.o = (Math.round(b.g.o / 180) + (d || 1)) * 180; va(); };
    mas.addEventListener('click', guarda);
    pila.addEventListener('click', ev => { if (ev.target === pila) guarda(); });

    B.forEach(b => {
      const o = b.o; o.tabIndex = 0;
      o.querySelectorAll('a,img').forEach(x => { x.draggable = false; });
      o.addEventListener('dragstart', ev => ev.preventDefault());
      o.addEventListener('pointerenter', ev => { if (ev.pointerType === 'mouse') { b.sob = 1; va(); } });
      o.addEventListener('pointerleave', () => { b.sob = 0; va(); });
      o.addEventListener('pointerdown', ev => { if (ev.button) return; b.nc = false;
        arr = { b, sel: b === sel, x0: ev.clientX, y0: ev.clientY, x: ev.clientX, t: ev.timeStamp, v: 0, g0: b.g.x, eje: '', va, vuelta, id: ev.pointerId }; });
      o.addEventListener('keydown', ev => {
        if (ev.key === 'Escape') { ev.preventDefault(); if (b === sel && b.at) { vuelta(b); o.focus({ preventScroll: true }); } else guarda(); return; }
        if (ev.target !== o || (ev.key !== 'Enter' && ev.key !== ' ')) return;
        ev.preventDefault(); if (b === sel) vuelta(b); else saca(b); });
      o.addEventListener('click', ev => {
        if (b.nc) { b.nc = false; ev.preventDefault(); ev.stopPropagation(); return; }
        const k = ev.target.closest('button');
        if (b !== sel) { ev.preventDefault(); saca(b); return; }
        if (!k) return;
        if (k.classList.contains('ct-vu')) { const foco = ev.detail === 0; vuelta(b); if (foco) o.focus({ preventScroll: true }); return; }
        o.querySelectorAll('.ct-seg button').forEach(x => x.setAttribute('aria-pressed', x === k ? 'true' : 'false'));
        o.querySelectorAll('.ct-pan').forEach(x => { x.classList.toggle('on', x.dataset.k === k.dataset.k); x.scrollTop = 0; });
      }, true);
    });
    return { medir, ct, rehaz: () => { const w = ct.querySelector('.ct-s').clientWidth; if (w && puesta) medir(w, true); else W = 0; } };
  }

  addEventListener('pointermove', ev => {
    const a = arr; if (!a || ev.pointerId !== a.id) return;
    const b = a.b, dx = ev.clientX - a.x0, dy = ev.clientY - a.y0;
    if (!a.eje && Math.hypot(dx, dy) > 7) {
      a.eje = Math.abs(dx) > Math.abs(dy) ? 'h' : 'v';
      if (a.eje === 'h' && (!a.sel || !b.d)) a.eje = 'n';
      if (a.eje === 'h') { b.nc = true; try { b.o.setPointerCapture(ev.pointerId); } catch (x) {} }
    }
    if (a.eje !== 'h' || RED.matches) return;   // sin movimiento: se gira de golpe al soltar
    const dt = Math.max(1, ev.timeStamp - a.t) / 1000, an = b.o.offsetWidth * b.s.x;
    a.v = a.v * .5 + (ev.clientX - a.x) / an * 180 / dt * .5;
    b.g.x = a.g0 + dx / an * 180; a.x = ev.clientX; a.t = ev.timeStamp; a.va();
  });
  const suelta = ev => {
    const a = arr; if (!a || ev.pointerId !== a.id) return; arr = null;
    if (a.eje !== 'h') return;
    const b = a.b;
    if (RED.matches) { const dx = ev.clientX - a.x0; if (ev.type === 'pointerup' && Math.abs(dx) > 40) a.vuelta(b, dx > 0 ? 1 : -1); }
    else { const v = ev.timeStamp - a.t > 90 ? 0 : a.v; b.g.v = v; b.g.o = Math.round((b.g.x + cl(v * .18, -110, 110)) / 180) * 180; a.va(); }
    setTimeout(() => { b.nc = false; }, 60);
  };
  addEventListener('pointerup', suelta); addEventListener('pointercancel', suelta);

  if (!('ResizeObserver' in window) || !('inert' in HTMLElement.prototype)) return;   // navegador antiguo: se quedan en columna
  const ro = new ResizeObserver(es => es.forEach(v => {
    const ct = v.target.parentElement, w = v.contentRect.width; if (!w || ct._mal) return;
    try {
      if (!ct._ct) { ct._ct = cartera(ct); if (ct._ct) TODAS.push(ct._ct); }
      if (ct._ct) ct._ct.medir(w);
    } catch (x) {   // si algo falla, quedan en columna
      console.error(x); ct._mal = true; ct.classList.remove('ct-on', 'ct-med');
      ct.querySelectorAll('.ct-pila,.ct-b,.ct-b *').forEach(o => { o.removeAttribute('style'); o.inert = false; });
    }
  }));
  const prepara = raiz => raiz.querySelectorAll('.ct-s').forEach(s => ro.observe(s));
  window.LabCartera = prepara;
  prepara(document); (window.__secIni = window.__secIni || []).push(prepara);
  if (document.fonts) document.fonts.ready.then(() => TODAS.forEach(c => c.rehaz()));
})();
</script>"""
