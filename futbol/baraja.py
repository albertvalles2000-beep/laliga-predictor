"""«El dato, en baraja» (Portada, boceto aprobado el 25/12/2026): cada dato es una carta con la banda del color del club;
la de arriba se coge y se lanza. Aquí van el HTML, los estilos y el guion; `portada.py` solo lo engancha.

Van todos los datos (hasta 40) y la página se queda con los ocho del día según la fecha, como mucho uno por equipo. No
pasa sola: se toca (arrastrando, con las flechas o con el teclado). Sin JavaScript queda la primera carta."""
from __future__ import annotations

import html
import re
import shutil
from pathlib import Path

from . import config, crests

e = html.escape

_NAVY = "#12263a"
ALTA = config.ROOT / "data" / "escudos_alta"


def _lum(h: str) -> float:
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]


def _banda(team: str) -> str:
    """Color de la banda: el del club, oscurecido hasta que el escudo se distinga; los de blanco, en azul marino."""
    from .report import _color_barra
    base = crests.kit(team)[0]
    if len(base) == 7 and _lum(base) > .6 and max(int(base[i:i + 2], 16) for i in (1, 3, 5)) - min(int(base[i:i + 2], 16) for i in (1, 3, 5)) < 30:
        return _NAVY
    c = _color_barra(team)
    while 1.05 / (_lum(c) + .05) < 2.2:
        c = "#" + "".join(f"{int(int(c[i:i + 2], 16) * .94):02x}" for i in (1, 3, 5))
    return c


def _alta(team: str) -> str:
    """El escudo grande (420 px), que la página pide solo para los ocho del día; hasta que llega se ve el pequeño."""
    n = f"{crests.tslug(team)}.webp"
    return f" data-h='tacto/{n}'" if (ALTA / n).is_file() else ""


def copiar(carpeta, pagina: str) -> None:
    """Deja en `carpeta/tacto/` los escudos grandes que nombra la Portada."""
    out = Path(carpeta) / "tacto"
    for n in sorted(set(re.findall(r"data-h=['\"]?tacto/([\w-]+\.webp)", pagina))):
        out.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ALTA / n, out / n)


def bloque(xs: list, escudo, nombre, ligas: dict) -> str:
    """xs: [(liga, {"t": equipo, "k": cifra, "txt": frase})]; escudo(equipo, px, liga); nombre(equipo, liga)."""
    if not xs:
        return ""
    cartas = "".join(
        f"<article class='bj-c' data-eq='{e(lg + '|' + d['t'])}'{_alta(d['t'])} style='--c:{_banda(d['t'])}'>"
        f"<div class='bj-es'>{escudo(d['t'], 96, lg)}</div><div class='dd-t'>"
        f"<span class='bj-lg' style='--l:{'#f0b23e' if lg == '1' else '#3fc1c9'}'>{ligas[lg][0]}</span><b{' class=lg' if len(d['k']) > 20 else ''}>{e(d['k'])}</b>"
        f"<p><strong>{e(nombre(d['t'], lg))}</strong>, {e(d['txt'])}</p></div></article>" for lg, d in xs)
    nav = ("<div class='bj-na'><button type='button' class='dd-f' data-d='-1' aria-label='Dato anterior'></button>"
           "<span class='bj-n'></span><button type='button' class='dd-f' data-d='1' aria-label='Dato siguiente'></button></div>")
    return ("<section class='dd bj' aria-label='El dato'><h2 class='dd-h'>El dato</h2>"
            f"<div class='bj-dk' aria-live='polite'>{cartas}</div>{nav if len(xs) > 1 else ''}</section>")


CSS = """
.dd { margin: 0 0 18px; }
.dd-h { display: flex; align-items: center; gap: 10px; margin: 0 0 12px; font: 400 20px/1 var(--titular, "Anton", sans-serif); letter-spacing: .03em; text-transform: uppercase; color: #fff; }
.dd-h::before { content: ""; width: 8px; height: 20px; background: #f0b23e; transform: skewX(-16deg); }
.bj-dk { display: grid; grid-template-columns: minmax(0, 1fr); padding-bottom: 18px; }
.bj-dk:focus-visible { outline: 3px solid #f0b23e; outline-offset: 4px; }
.bj .bj-c { grid-area: 1 / 1; display: grid; grid-template-columns: 30% minmax(0, 1fr); min-width: 0; overflow: hidden; background: #fff; color: #12263a;
  box-shadow: 0 10px 28px rgba(5,16,30,.34); transform-origin: 50% 100%; }
.bj:not(.on) .bj-c ~ .bj-c { display: none; }
.bj.on .bj-c { will-change: transform; touch-action: pan-y; cursor: grab; -webkit-user-select: none; user-select: none; -webkit-tap-highlight-color: transparent; }
.bj.on .bj-c:active { cursor: grabbing; }
.bj .bj-es { display: grid; place-items: center; padding: 14px 7% 14px 0; background: var(--c); clip-path: polygon(0 0, 100% 0, 78% 100%, 0 100%); --g: clamp(56px, 17vw, 120px); }
.bj .bj-es .crx, .bj .bj-es .cr { width: var(--g) !important; height: var(--g) !important; filter: drop-shadow(0 0 1.5px rgba(255,255,255,.8)) drop-shadow(0 6px 10px rgba(0,0,0,.4)); }
.bj .dd-t { align-self: center; min-width: 0; padding: 14px 28px 14px 12px; }
.bj-lg { display: flex; align-items: center; gap: 7px; font: 700 12px/1.2 var(--display); letter-spacing: .1em; text-transform: uppercase; color: #4c6178; }
.bj-lg::before { content: ""; width: 14px; height: 6px; background: var(--l); transform: skewX(-16deg); }
.bj .dd-t b { display: block; margin-top: 4px; font: 400 clamp(32px, 5.4vw, 54px)/1.08 var(--titular, "Anton", sans-serif); color: #12263a; }
.bj .dd-t b.lg { font-size: clamp(28px, 4vw, 46px); }
.bj .dd-t p { margin: 6px 0 0; color: #24364a; text-align: justify; text-align-last: left; }
.bj .dd-t p strong { color: #12263a; }
html body div.bj-dk article.bj-c .dd-t p { line-height: 1.45 !important; }
.bj-na { display: none; justify-content: center; align-items: center; gap: 14px; margin-top: 6px; }
.bj.on .bj-na { display: flex; }
.bj-n { min-width: 4.5em; text-align: center; font: 700 15px/1.2 var(--display); color: #fff; font-variant-numeric: tabular-nums; }
.dd-f { position: relative; width: 44px; height: 44px; padding: 0; border: 0; border-radius: 0; background: #1d3d5c; box-shadow: inset 0 -3px 0 #f0b23e;
  font-size: 0; color: transparent; cursor: pointer; touch-action: manipulation; transition: background-color .15s, transform .16s cubic-bezier(.23,1,.32,1); }
.dd-f::after { content: ""; position: absolute; left: 50%; top: 50%; margin: -6px 0 0 -6px; width: 8px; height: 8px; border-right: 2px solid #f0b23e; border-bottom: 2px solid #f0b23e; transform: translateX(-2px) rotate(-45deg); }
.dd-f[data-d="-1"]::after { transform: translateX(2px) rotate(135deg); }
.dd-f:active { transform: scale(.97); }
@media (hover: hover) { .dd-f:hover { background: #24496d; } }
.dd-f:focus-visible { outline: 3px solid #f0b23e; outline-offset: 3px; }
@media (max-width: 560px) {
  .bj .bj-c { grid-template-columns: 28% minmax(0, 1fr); }
  .bj .bj-es { padding: 10px 6% 10px 0; --g: clamp(48px, 18vw, 78px); }
  .bj .dd-t { padding: 12px 14px 12px 6px; }
  .bj .dd-t b { font-size: clamp(28px, 8.4vw, 38px); }
  .bj .dd-t b.lg { font-size: clamp(24px, 7vw, 30px); }
  html body div.bj-dk article.bj-c .dd-t p { font-size: 15px !important; line-height: 1.4 !important; }
}
@media (prefers-reduced-motion: reduce) { .dd-f { transition: none; } }
"""


JS = """
<script>
// «El dato, en baraja»: la carta va con el dedo o el ratón y sale con la fuerza con que se suelta
(() => {
  const box = document.querySelector(".bj"); if (!box) return;
  const dk = box.querySelector(".bj-dk");
  // los ocho del día (14/12/2026): cada día toca el tramo siguiente de la lista, así que en unos días salen todos
  const todos = [...dk.querySelectorAll(".bj-c")];
  const hoy = new Date(), dia = Math.floor(Date.UTC(hoy.getFullYear(), hoy.getMonth(), hoy.getDate()) / 864e5);
  const max = Math.min(8, todos.length), ini = (dia * max) % todos.length;
  // 18/12/2026: un dato por equipo y día («no puede ser que haya 3 datos sobre el mismo equipo»)
  const sl = [], eqs = new Set();
  for (let i = 0; i < todos.length && sl.length < max; i++) {
    const x = todos[(ini + i) % todos.length], q = x.dataset.eq || "";
    if (q && eqs.has(q)) continue;
    eqs.add(q); sl.push(x);
  }
  todos.forEach(x => { if (!sl.includes(x)) x.remove(); });
  sl.forEach(x => dk.appendChild(x));
  box.classList.add("on");
  // los escudos grandes, cuando la página ya está puesta; si alguno falla se queda el pequeño
  const nitidos = () => sl.forEach(x => { const i = x.querySelector(".bj-es .crx"); if (!i || !x.dataset.h) return;
    const g = new Image(); g.onload = () => { i.style.backgroundImage = `url(${x.dataset.h})`; }; g.src = x.dataset.h; });
  if (document.readyState === "complete") nitidos(); else addEventListener("load", nitidos, { once: true });
  const N = sl.length; if (N < 2) return;
  dk.tabIndex = 0; dk.setAttribute("role", "group"); dk.setAttribute("aria-label", "Datos del día");
  const RED = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const cl = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), mix = (a, b, t) => a + (b - a) * t;
  // muelle: se puede cambiar de idea a mitad sin saltos
  const muelle = x => ({ x, v: 0, o: x, paso(dt) {
    if (RED) { const m = this.x !== this.o; this.x = this.o; this.v = 0; return m; }
    let n = Math.ceil(dt / .006); const h = dt / n;
    while (n--) { this.v += ((this.o - this.x) * 170 - this.v * 22) * h; this.x += this.v * h; }
    if (Math.abs(this.o - this.x) < .0008 * Math.max(1, Math.abs(this.o)) && Math.abs(this.v) < .01 * Math.max(1, Math.abs(this.o) * .2)) { this.x = this.o; this.v = 0; return false; }
    return true;
  } });
  const C = sl.map((o, i) => ({ o, i, x: muelle(0), y: muelle(0), r: muelle(0), p: muelle(i), vu: 0 }));
  let k = 0, ar = null, id = 0, antes = 0, tocado = false, arrastrado = false;
  const num = box.querySelector(".bj-n"), pos = c => ((c.i - k) % N + N) % N;
  const pinta = () => C.forEach(c => {
    const p = c.vu ? 0 : c.p.x, q = Math.min(p, 3), a = Math.min(1, 420 / (dk.clientWidth || 420));   // en una carta ancha se ladea menos
    c.o.style.transform = `translate(${c.x.x.toFixed(1)}px,${(c.y.x + q * 8).toFixed(1)}px) rotate(${(c.r.x * a + (p > 0 ? q * (c.i % 2 ? 1.3 : -1.1) * a : 0)).toFixed(2)}deg) scale(${(1 - q * .025).toFixed(3)})`;
    c.o.style.opacity = c.vu ? cl(1.6 - c.t * 2.6) : cl(3.6 - p);
  });
  const paso = ahora => {
    id = 0;
    const dt = Math.min(.034, (ahora - (antes || ahora - 16)) / 1000); antes = ahora;
    let v = false;
    for (const c of C) {
      if (c.vu) {
        c.x.x += c.vx * dt; c.y.x += c.vy * dt; c.r.x += c.vr * dt; c.vy += 900 * dt; c.t += dt; v = true;
        if (c.t > .55) { c.vu = 0; c.x = muelle(0); c.y = muelle(0); c.r = muelle(0); c.p = muelle(pos(c) + 1); coloca(); }
      } else if (!(ar && ar.c === c)) {
        for (const m of [c.x, c.y, c.r, c.p]) if (m.paso(dt)) v = true;
      }
    }
    pinta();
    if (v || ar) va(); else antes = 0;
  };
  const va = () => { if (!id) id = requestAnimationFrame(paso); };
  const orden = () => {
    C.forEach(c => {
      const p = pos(c);
      if (!c.vu) { c.p.o = p; c.x.o = c.y.o = c.r.o = 0; }
      c.o.style.zIndex = c.vu ? 99 : 50 - p;
      c.o.style.pointerEvents = c.vu ? "none" : "";
      c.o.inert = p > 0;
    });
    num.textContent = `${k + 1} de ${N}`;
  };
  const coloca = () => { orden(); va(); };
  const lanza = (vx, vy) => {
    const c = C[k]; k = (k + 1) % N;
    if (!RED) {
      const f = Math.max(1, 1300 / (Math.hypot(vx, vy) || 1));
      c.vu = 1; c.t = 0; c.vx = vx * f; c.vy = vy * f; c.vr = cl(c.vx * .03, -60, 60);
    }
    coloca();
  };
  const vuelve = () => {
    k = (k - 1 + N) % N;
    const c = C[k];
    if (c.vu) { c.vu = 0; c.x.v = c.vx; c.y.v = c.vy; c.r.v = c.vr; c.p.x = 0; }   // aún iba volando: vuelve desde donde está
    else { c.p = muelle(0); c.x.x = RED ? 0 : -dk.clientWidth * 1.1; c.r.x = RED ? 0 : -14; }
    coloca();
  };
  dk.addEventListener("pointerdown", ev => {
    const c = C[k];
    tocado = true;
    if (ar || ev.button || !c.o.contains(ev.target)) return;
    ar = { c, id: ev.pointerId, x0: ev.clientX - c.x.x, y0: ev.clientY - c.y.x, ix: ev.clientX, iy: ev.clientY, x: ev.clientX, y: ev.clientY, t: ev.timeStamp,
           vx: 0, vy: 0, mov: false, g: (ev.clientY - c.o.getBoundingClientRect().top) / c.o.offsetHeight < .5 ? 1 : -1 };
    va();
  });
  window.addEventListener("pointermove", ev => {
    if (!ar || ev.pointerId !== ar.id) return;
    const d = Math.max(1, ev.timeStamp - ar.t) / 1000;
    ar.vx = mix(ar.vx, (ev.clientX - ar.x) / d, .5); ar.vy = mix(ar.vy, (ev.clientY - ar.y) / d, .5);
    ar.x = ev.clientX; ar.y = ev.clientY; ar.t = ev.timeStamp;
    ar.c.x.x = ev.clientX - ar.x0; ar.c.y.x = ev.clientY - ar.y0; ar.c.r.x = cl(ar.c.x.x * .05 * ar.g, -16, 16);
    // hasta que no se mueve de verdad no se captura: así un toque en el escudo sigue abriendo la ficha
    if (!ar.mov && Math.hypot(ev.clientX - ar.ix, ev.clientY - ar.iy) > 6) { ar.mov = true; try { ar.c.o.setPointerCapture(ev.pointerId); } catch (e) {} }
  });
  const suelta = ev => {
    if (!ar || ev.pointerId !== ar.id) return;
    const a = ar, c = a.c; ar = null;
    const v = ev.timeStamp - a.t > 90 ? [0, 0] : [a.vx, a.vy], fuerza = Math.hypot(...v), ancho = Math.min(dk.clientWidth * .3, 180);
    if (a.mov) { arrastrado = true; setTimeout(() => arrastrado = false, 60); }
    if (ev.type === "pointerup" && a.mov && (Math.abs(c.x.x) > ancho || fuerza > 650 && Math.hypot(c.x.x, c.y.x) > 24))
      lanza(fuerza > 300 ? v[0] : c.x.x * 6, fuerza > 300 ? v[1] : c.y.x * 6);
    else { c.x.v = v[0]; c.y.v = v[1]; coloca(); }
  };
  window.addEventListener("pointerup", suelta); window.addEventListener("pointercancel", suelta);
  // arrastrar no abre nada (va antes que el guion de los escudos, que escucha en el documento)
  window.addEventListener("click", ev => { if (arrastrado && dk.contains(ev.target)) { ev.stopPropagation(); ev.preventDefault(); } }, true);
  box.querySelectorAll(".dd-f").forEach(b => b.addEventListener("click", () => { tocado = true; +b.dataset.d > 0 ? lanza(1500, -260) : vuelve(); }));
  box.addEventListener("keydown", ev => {
    if (ev.key !== "ArrowRight" && ev.key !== "ArrowLeft") return;
    ev.preventDefault(); tocado = true;
    ev.key === "ArrowRight" ? lanza(1500, -260) : vuelve();
  });
  orden(); pinta();
  // la primera vez que se ve: la de arriba se asoma 14 px y vuelve, para que se note que se puede lanzar (una sola vez)
  if (!RED && "IntersectionObserver" in window) {
    const io = new IntersectionObserver(es => {
      if (!es[0].isIntersecting) return;
      io.disconnect();
      setTimeout(() => {
        if (tocado) return;
        C[k].x.o = 14; va();
        setTimeout(() => { if (!tocado) { C[k].x.o = 0; va(); } else coloca(); }, 260);
      }, 700);
    }, { threshold: .7 });
    io.observe(dk);
  }
})();
</script>"""
