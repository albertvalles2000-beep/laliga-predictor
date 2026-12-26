"""«El partido que se abre en la lista» (25/12/2026, boceto aprobado): al tocar una fila de la lista de Jornada, crece ahí mismo
hasta ser el cartel del partido (colores de cada club, escudos grandes, 1 X 2 o marcador y la franja con «Ver el partido»).

La fila cerrada no cambia: aquí solo se le añade un atributo `data-f` con lo que no está en la fila (colores, escudos grandes,
la recomendada, los goleadores, la frase del partido o el campo), y el JavaScript de `BLOQUE` monta el cartel al primer toque
reutilizando los escudos, el nombre, la hora y la racha que ya están en ella. Sin JavaScript (o si algo falla) la fila sigue
siendo el enlace de siempre. La usan `report.jornadas_html` (Primera y Segunda) y `ligaf_panel.jornada_view`."""
from __future__ import annotations

import html
import json
import re

from . import config, tacto

_RE_FILA = re.compile(r'<a class="fx[^"]*" href="#([^"]+)"')


# ---------------------------------------------------------------------------- colores

def _lum(c: list[float]) -> float:
    v = [x / 255 for x in c]
    v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]


def osc(color: str, k: float = 4.8) -> str:
    """El color del club, oscurecido lo justo para que el texto blanco se lea (la función `osc` de los bocetos)."""
    c = [float(int(color[i:i + 2], 16)) for i in (1, 3, 5)]
    while 1.05 / (_lum(c) + .05) < k:
        c = [x * .94 for x in c]
    return "#" + "".join(f"{int(x + .5):02x}" for x in c)


def _parecidos(a: str, b: str) -> bool:
    ra, rb = ([int(h[i:i + 2], 16) for i in (1, 3, 5)] for h in (a, b))
    return sum((p - q) ** 2 for p, q in zip(ra, rb)) ** .5 < 110


def _colores_lf(home: str, away: str) -> tuple[str, str]:
    from . import ligaf_panel as LP
    ch, ca = LP._color(home), LP._color(away)
    if _parecidos(ch, ca):
        ca = "#9aa5b1" if not _parecidos(ch, "#9aa5b1") else "#c9d2db"
    return ch, ca


# ---------------------------------------------------------------------------- datos de cada fila

def _cuatro(lineas: list[str]) -> list[str]:
    """Como mucho cuatro líneas de goleadores por equipo; si hay más, la última lo dice."""
    return lineas if len(lineas) <= 4 else lineas[:3] + [f"y {len(lineas) - 3} más"]


def _escudos(d: dict, home: str, away: str, ligaf: bool) -> None:
    try:
        src = tacto.escudos([home, away], ligaf)
        d["e"] = [src[t] if str(src.get(t, "")).startswith("tacto/") else "" for t in (home, away)]
    except Exception as ex:
        print(f"[aviso] escudos del cartel ({home}-{away}): {ex}")


def datos_primera(x: dict) -> dict:
    """Lo del cartel de un partido de Primera o Segunda (`x`: la entrada de `report.JD`)."""
    from . import report as R
    from . import tv
    i = x.get("info") or {}
    home, away, mid, sc = i["home"], i["away"], i["mid"], i.get("score")
    d: dict = {"c": [osc(c) for c in R.colores_partido(home, away)]}
    _escudos(d, home, away, False)
    if sc is not None:
        gh, ga = R._goles_cabecera(mid, home, away, tuple(sc))
        if gh or ga:
            d["g"] = [_cuatro(gh), _cuatro(ga)]
        if x.get("frase"):
            d["t"] = x["frase"] + ("" if x["frase"].endswith(".") else ".")
        return d
    rec = next((r for r in R.recomendadas(mid) if r["tipo"] == "La recomendada"), None) if not R._sin_mercados() else None
    if rec:
        d["r"] = [" + ".join(R._sel_text(l["market"], l["outcome"], home, away) for l in rec["legs"]), R._c(rec["odds"])]
    else:
        canal = tv.canales(mid)
        lugar = ("En TV " + " · ".join(canal)) if canal else (R.stadium_name(home) or "")
        if lugar:
            d["x"] = lugar
    return d


def datos_ligaf(home: str, away: str, r: dict | None, pick: dict | None = None) -> dict:
    """Lo del cartel de un partido de Liga F; `r`, el resumen de ESPN si ya se jugó; `pick`, la apuesta de ese partido si la
    hay (ligaf_apuesta solo publica la de la jornada: en los demás no sale ninguna)."""
    from . import ligaf_panel as LP
    from . import report as R
    d: dict = {"c": [osc(c) for c in _colores_lf(home, away)]}
    _escudos(d, home, away, True)
    if pick and not r:
        d["r"] = [pick["label"], R._c(pick["odds"])]
    if r and r.get("ok"):
        out = []
        for s in ("h", "a"):
            por: dict = {}
            for g in r["goles"]:
                if g["s"] == s:
                    nom = "En propia puerta" if g["pp"] else g["j"]
                    por.setdefault(nom, []).append(re.sub(r"'\+(\d+)'?$", r"+\1'", g["m"].replace("’", "'")) + (" (p.)" if g["pen"] else ""))
            out.append(_cuatro([f"{html.escape(n) if n == 'En propia puerta' else LP._jl(n)} <span class='nw'>{', '.join(html.escape(m) for m in v)}</span>"
                                for n, v in por.items()]))
        if out[0] or out[1]:
            d["g"] = out
    return d


def atributo(d: dict) -> str:
    return " data-f=\"" + html.escape(json.dumps(d, ensure_ascii=False, separators=(",", ":")), quote=True) + "\""


def marcar(bloque: str, filas: dict) -> str:
    """Pone en cada fila de `bloque` (una jornada) su `data-f`. `filas`: {sid: función sin argumentos que da los datos}.
    Si a una fila le falla, se queda como estaba (el enlace de siempre)."""
    def pon(m: re.Match) -> str:
        fn = filas.get(m.group(1))
        if not fn:
            return m.group(0)
        try:
            return m.group(0) + atributo(fn())
        except Exception as ex:
            print(f"[aviso] cartel de {m.group(1)}: {ex}")
            return m.group(0)
    return _RE_FILA.sub(pon, bloque)


def marcar_primera(bloque: str, jornadas: dict) -> str:
    """Las filas de un bloque de jornada de Primera o Segunda (también las de «También estos días», de otras jornadas)."""
    filas = {}
    for J in jornadas.values():
        for x in J.get("up", []) + J.get("done", []) + J.get("fut", []):
            i = x.get("info") or {}
            if i.get("sid"):
                filas[i["sid"]] = (lambda y=x: datos_primera(y))
    return marcar(bloque, filas)


# ---------------------------------------------------------------------------- el cartel

CSS = r"""
.fxs { position: relative; }
.fa { position: relative; display: none; overflow: hidden; background: #fff; color: #12263a; cursor: pointer; text-align: center; touch-action: manipulation; -webkit-tap-highlight-color: transparent; }
.fa.fa-ve { display: block; }
.fa + .fx { border-top: 1px solid var(--line); }
html body .fxs > a.fx.fa-o { position: absolute; left: 0; right: 0; opacity: 0; pointer-events: none; }
.fx.fa-o:focus-visible + .fa { outline: 3px solid #f0b23e; outline-offset: -3px; }
.fa > * { position: absolute; }
.fa .fa-p { top: 0; bottom: 0; width: 62%; will-change: transform; }
.fa .fa-p.h { left: 0; background: var(--fh); clip-path: polygon(0 0, 100% 0, 78% 100%, 0 100%); }
.fa .fa-p.a { right: 0; background: var(--fa); clip-path: polygon(22% 0, 100% 0, 100% 100%, 0 100%); }
.fa .fa-bg { left: 0; top: 0; }
.fa .fa-e { left: 0; top: 0; object-fit: contain; transform-origin: 0 0; will-change: transform; }
.fa .fa-e.crl:hover { filter: brightness(1.08); }
.fa .fa-n { left: 0; top: 0; font: 400 var(--nf)/1.15 var(--titular, "Anton", sans-serif); white-space: nowrap; text-transform: uppercase; letter-spacing: .02em; transform-origin: 0 0; will-change: transform; pointer-events: none; }
.fa .fa-n.b, .fa .fa-ho.b { color: #fff; }
.fa .fa-ho { left: 0; top: 0; font: 400 22px/1 var(--titular, "Anton", sans-serif); white-space: nowrap; transform-origin: 0 0; will-change: transform; font-variant-numeric: tabular-nums; pointer-events: none; }
.fa .fa-ho i { font-style: normal; color: #f0b23e; padding: 0 5px; }
.fa .fa-vivo { left: 50%; transform: translateX(-50%); font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .08em; color: #fff; white-space: nowrap; }
.fa .fa-xs { left: 0; top: 0; display: grid; grid-template-columns: repeat(3, 1fr); gap: 4px; transform-origin: 50% 0; will-change: transform; }
.fa .fa-xs span { background: #eaf0f5; display: block; font: 400 26px/1 var(--titular, "Anton", sans-serif); padding: 9px 0 8px; white-space: nowrap; }
.fa .fa-xs span.fav { background: #fbe2ac; }
.fa .fa-rx { left: 0; top: 0; display: flex !important; gap: 4px !important; will-change: opacity; }
.fa .fa-rx.fm i[data-l] { width: 24px !important; height: 24px !important; font: 400 14px/24px var(--titular, "Anton", sans-serif) !important; border-radius: 0; margin: 0 !important; box-shadow: 0 0 0 1px rgba(255,255,255,.45) !important; }
.fa .fa-rx.fm i[data-l].ult { box-shadow: 0 0 0 2px #fff !important; }
.fa .fa-gl { left: 0; top: 0; list-style: none; margin: 0; padding: 0; color: #fff; font: 500 15px/1.35 var(--body); text-align: center; }
.fa .fa-gl li { margin: 0 0 2px; }
.fa .fa-gl a { color: #fff; text-decoration: none; font-weight: 700; } .fa .fa-gl a:hover { background: rgba(255,255,255,.16); }
.fa .fa-pi { left: 0; right: 0; bottom: 0; min-height: 64px; box-sizing: border-box; background: #12263a; color: #fff; display: flex; align-items: center; gap: 14px; padding: 8px 10px 8px 18px; text-align: left; }
.fa .fa-pi .t { min-width: 0; flex: 1 1 auto; }
.fa .fa-pi small { display: block; font: 500 14px/1.2 var(--display); color: #c9d6e3; }
.fa .fa-pi b { display: block; font: 400 20px/1.2 var(--titular, "Anton", sans-serif); letter-spacing: .02em; }
.fa .fa-pi p { margin: 0; font: 500 15px/1.35 var(--body); color: #fff; text-align: justify; }
.fa .fa-pi .c { flex: none; background: #f0b23e; color: #12263a; font: 400 21px/1 var(--titular, "Anton", sans-serif); padding: 8px 9px 7px; font-variant-numeric: tabular-nums; }
html body .fa a.fa-go { margin-left: auto; flex: none; display: inline-flex; align-items: center; justify-content: center; min-height: 44px; box-sizing: border-box; padding: 0 18px; background: #f0b23e; color: #12263a; font: 400 15px/1.1 var(--titular, "Anton", sans-serif); text-transform: uppercase; letter-spacing: .04em; text-decoration: none; white-space: nowrap; }
.fa a.fa-go:hover { background: #ffc453; } .fa a.fa-go:focus-visible, .fa .fa-e:focus-visible { outline: 3px solid #fff; outline-offset: 2px; }
.fa-mov { transition: none !important; }
.fxs > a.fx.fa-mov { background: var(--surface, #fff); }
@media (max-width: 639px) {
  .fa .fa-xs span { font-size: 22px; }
  .fa .fa-gl { font-size: 13px; }
  .fa .fa-pi { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 8px 12px; padding: 10px 12px; }
  .fa .fa-pi small { display: none; }
  .fa .fa-pi b { font-size: 19px; }
  html body .fa a.fa-go { grid-column: 1 / -1; margin: 0; }
}
@media (max-width: 360px) { .fa .fa-rx.fm i[data-l] { width: 21px !important; height: 21px !important; font-size: 13px !important; line-height: 21px !important; } }
"""

JS = r"""(() => {
  if (window.LabFila) return;
  const RED = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const cl = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), mix = (a, b, t) => a + (b - a) * t;
  // muelle: se puede cambiar de idea a mitad sin saltos
  const muelle = (x, k, d) => ({ x, v: 0, o: x, paso(dt) {
    if (RED) { const m = this.x !== this.o; this.x = this.o; this.v = 0; return m; }
    let n = Math.ceil(dt / .006); const h = dt / n;
    while (n--) { this.v += ((this.o - this.x) * k - this.v * d) * h; this.x += this.v * h; }
    if (Math.abs(this.o - this.x) < .0008 && Math.abs(this.v) < .01) { this.x = this.o; this.v = 0; return false; }
    return true; } });
  const vivas = new Set(), tocados = new Set(), recortes = new Set();
  let raf = 0, ult = 0;
  const caja = (el, rr) => { const r = el.getBoundingClientRect(); return { x: r.left - rr.left, y: r.top - rr.top, w: r.width, h: r.height }; };
  const nuevo = (t, cls, html) => { const n = document.createElement(t); if (cls) n.className = cls; if (html != null) n.innerHTML = html; return n; };
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const es = a => !!(a && a.dataset && a.dataset.f && a.closest('.jdays'));

  /* ---------- montar el cartel (al primer toque) ---------- */
  function monta(a) {
    if (a._fa) return a._fa;
    const d = JSON.parse(a.dataset.f);
    const F = { a, d, s: muelle(0, 175, 23), o: 0, mov: new Map(), jug: a.classList.contains('done') };
    const c = F.c = nuevo('div', 'fa'); c.id = 'fa-' + a.getAttribute('href').slice(1);
    c.style.setProperty('--fh', d.c[0]); c.style.setProperty('--fa', d.c[1]);
    const add = n => c.appendChild(n);
    add(nuevo('div', 'fa-p h')); add(nuevo('div', 'fa-p a'));
    F.ph = c.children[0]; F.pa = c.children[1];
    F.bg = add(nuevo('i', 'fa-bg'));
    const tq = [a.querySelector('.tq.h'), a.querySelector('.tq.a')];
    F.src = tq.map(t => ({ cr: t.querySelector('.cr'), b: t.querySelector('.nm b'), fm: t.querySelector('.fm') }));
    F.e = F.src.map((x, i) => {
      const peq = () => { const n = x.cr.cloneNode(true); n.classList.remove('crl'); n.removeAttribute('title'); return n; };
      let n;
      if (d.e && d.e[i]) { n = nuevo('img', 'fa-e cr'); n.alt = ''; n.decoding = 'async'; n.onerror = () => { const p = peq(); p.classList.add('fa-e'); p._i = true; n.replaceWith(p); F.e[i] = p; mide(F); pinta(); }; n.src = d.e[i]; }
      else { n = peq(); n.classList.add('fa-e'); n._i = true; }
      const t = x.cr.dataset.t;
      if (t) { n.dataset.t = t; if (window.LabSec ? window.LabSec.hay(t) : document.getElementById(t)) { n.classList.add('crl'); n.title = 'Ver la ficha del equipo'; } }
      return add(n);
    });
    F.n = F.src.map(x => [0, 1].map(k => add(nuevo('span', 'fa-n' + (k ? ' b' : ''), esc(x.b.textContent)))));
    // la hora o el marcador
    const sc = a.querySelector('.mid .sc'), tm = a.querySelector('.tm');
    let txt = 'Sin hora';
    if (sc) txt = sc.innerHTML; else { const m = tm && tm.textContent.match(/\d{1,2}:\d{2}/); if (m) txt = m[0]; }
    F.hoSrc = sc || tm; F.sinHora = !sc && txt === 'Sin hora';
    F.ho = [0, 1].map(k => add(nuevo('span', 'fa-ho' + (k ? ' b' : ''), txt)));
    F.vivo = add(nuevo('span', 'fa-vivo'));
    // el 1 X 2, leído de la fila
    const ox = !F.jug && [...a.querySelectorAll('.ox .o')];
    if (ox && ox.length === 3) { F.xs = add(nuevo('div', 'fa-xs', ox.map(o => '<span class="' + (o.classList.contains('on') ? 'fav' : '') + '">' + [...o.childNodes].filter(n => n.nodeType === 3).map(n => n.nodeValue).join('').trim().replace('%', ' %') + '</span>').join(''))); F.oxSrc = a.querySelector('.ox'); }
    F.rx = F.src.map(x => { if (!x.fm) return null; const n = x.fm.cloneNode(true); n.classList.add('fa-rx'); return add(n); });
    F.gl = d.g ? d.g.map(l => add(nuevo('ul', 'fa-gl', l.map(x => '<li>' + x + '</li>').join('')))) : null;
    const pi = d.r ? '<span class="t"><small>La recomendada</small><b>' + esc(d.r[0]) + '</b></span><span class="c">' + esc(d.r[1]) + '</span>'
      : d.t ? '<span class="t"><p>' + esc(d.t) + '</p></span>' : d.x ? '<span class="t"><small style="display:block">' + esc(d.x) + '</small></span>' : '';
    F.pi = add(nuevo('div', 'fa-pi', pi));
    F.go = F.pi.appendChild(nuevo('a', 'fa-go', 'Ver el partido')); F.go.href = a.getAttribute('href');
    a.after(c); a._fa = F; c._F = F;
    a.setAttribute('aria-controls', c.id);
    c.addEventListener('click', ev => {
      if (ev.target.closest('a, button, .fm i, .crl')) return;
      if (F.o) cierra(F); else abre(F);   // tocado mientras se cerraba: vuelve a abrirse
    });
    if (window.ResizeObserver) { new ResizeObserver(() => { const w = c.clientWidth; if (w && w !== F.W) { mide(F); pinta(); } }).observe(c); }
    return F;
  }

  /* ---------- medidas: de dónde sale cada pieza (la fila) y adónde va ---------- */
  function mide(F) {
    const a = F.a, c = F.c, rr = a.getBoundingClientRect();
    if (!rr.width) return;
    const W = F.W = c.clientWidth || rr.width, m = W < 640;
    F.m = m; F.CH = a.offsetHeight;
    const E = m ? 96 : 150, NF = m ? 28 : 42, yi = m ? 26 : 34;
    F.E = E; c.style.setProperty('--nf', NF + 'px');
    const cx = [W * .25 - (m ? 6 : 0), W * .75 + (m ? 6 : 0)], yn = yi + E + (m ? 6 : 4), y1 = yn + NF * 1.15 + (m ? 2 : 4);
    // cómo está cada cosa en la fila cerrada
    F.cr0 = F.src.map(x => caja(x.cr, rr));
    F.e.forEach(n => { n.style.width = n.style.height = E + 'px'; if (n._i) n.style.setProperty('--s', E + 'px'); });
    F.cr1 = cx.map(x => ({ x: x - E / 2, y: yi }));
    F.n0 = F.src.map(x => { const r = caja(x.b, rr); r.z = parseFloat(getComputedStyle(x.b).fontSize) / NF; return r; });
    F.n.forEach((par, i) => { par[0].style.color = getComputedStyle(F.src[i].b).color; });
    F.n1 = F.n.map((par, i) => { const w = par[0].offsetWidth, z = Math.min(1, W * .46 / Math.max(w, 1)); return { w, z, x: cx[i] - w * z / 2, y: yn }; });
    // ancho natural del nombre a escala de la fila (centrado sobre su caja)
    const hs = F.hoSrc, r0 = caja(hs, rr), f0 = parseFloat(getComputedStyle(hs).fontSize) || 14;
    const hw = F.ho[1].offsetWidth, hz0 = f0 / 22, hz1 = F.jug ? (m ? 1.9 : 3) : F.sinHora ? (m ? 1.1 : 1.5) : (m ? 1.35 : 2.1);
    F.h0 = { x: r0.x + r0.w / 2 - hw * hz0 / 2, y: r0.y + r0.h / 2 - 11 * hz0, z: hz0 };
    F.h1 = { x: W / 2 - hw * hz1 / 2, y: m ? 12 : 24, z: hz1 };
    F.ho[0].style.color = getComputedStyle(hs).color;
    // el fondo de la hora o del marcador en la fila: se va al abrir
    const bg = getComputedStyle(hs).backgroundColor;
    F.bg.style.cssText = bg && bg !== 'rgba(0, 0, 0, 0)' ? 'transform:translate(' + r0.x + 'px,' + r0.y + 'px);width:' + r0.w + 'px;height:' + r0.h + 'px;background:' + bg : 'display:none';
    F.vivo.style.top = F.h1.y + 22 * hz1 + 6 + 'px';
    const em = a.querySelector('.tm .live'); F.vivo.textContent = em && !em.hidden ? em.textContent : '';
    // goleadores, racha y casillas
    let yb = y1;
    if (F.gl) {
      const gw = W * .44; let gh = 0;
      F.gl.forEach((u, i) => { u.style.width = gw + 'px'; u.style.transform = 'translate(' + (cx[i] - gw / 2) + 'px,' + y1 + 'px)'; gh = Math.max(gh, u.offsetHeight); });
      yb = y1 + gh + 6;
    }
    let hayRx = false;
    F.rx.forEach((r, i) => { if (!r) return; hayRx = true; r.style.transform = ''; const w = r.offsetWidth; r.style.left = cx[i] - w / 2 + 'px'; r.style.top = yb + 'px'; });
    if (hayRx) yb += 24;
    if (F.xs) {
      const XW = m ? W - 24 : Math.max(180, Math.min(290, W * .3, W * .5 - E - 16)), o0 = caja(F.oxSrc, rr);
      F.xs.style.width = XW + 'px';
      const h = F.xs.offsetHeight, y = m ? yb + 12 : 118;
      F.x0 = { x: o0.x + o0.w / 2 - XW / 2, y: o0.y + o0.h / 2 - h * cl(o0.w / XW, .3, 1) / 2, z: cl(o0.w / XW, .3, 1) };
      F.x1 = { x: W / 2 - XW / 2, y };
      if (m) yb = y + h;
    }
    F.OH = Math.max(m ? 250 : 300, yb + (m ? 12 : 20) + F.pi.offsetHeight);
    c.style.height = F.OH + 'px';
    c.style.marginBottom = F.o ? '' : (F.CH - F.OH) + 'px';
  }

  /* ---------- pintar un cuadro ---------- */
  function pinta() {
    const off = new Map(), card = new Map();
    for (const F of vivas) {
      const s = F.s.x, k = cl(s), h = mix(F.CH, F.OH, s), L = F.o ? F.OH : F.CH, dh = h - L;
      F.c.style.clipPath = k >= 1 && F.s.o && !F.s.v ? '' : 'inset(0 0 ' + (F.OH - h).toFixed(2) + 'px 0)';
      F.mov.forEach((fr, el) => off.set(el, (off.get(el) || 0) + dh * fr));
      const lista = F.a.parentElement;
      card.set(lista, (card.get(lista) || 0) - dh);
      F.ph.style.transform = 'translateX(' + (-101 * (1 - s)) + '%)'; F.pa.style.transform = 'translateX(' + (101 * (1 - s)) + '%)';
      const co = cl((k - .18) / .4);
      F.e.forEach((n, i) => { const a = F.cr0[i], b = F.cr1[i]; n.style.transform = 'translate(' + mix(a.x, b.x, s) + 'px,' + mix(a.y, b.y, s) + 'px) scale(' + mix(a.w / F.E, 1, s) + ')'; });
      F.n.forEach((par, i) => {
        const p = F.n0[i], q = F.n1[i], z = mix(p.z, q.z, s);
        const x0 = p.x + p.w / 2 - q.w * p.z / 2, y0 = p.y + p.h / 2 - par[0].offsetHeight * p.z / 2;
        const t = 'translate(' + mix(x0, q.x, s) + 'px,' + mix(y0, q.y, s) + 'px) scale(' + z + ')';
        par[0].style.transform = t; par[1].style.transform = t; par[0].style.opacity = 1 - co; par[1].style.opacity = co;
      });
      const hx = mix(F.h0.x, F.h1.x, s), hy = mix(F.h0.y, F.h1.y, s), ht = 'translate(' + hx + 'px,' + hy + 'px) scale(' + mix(F.h0.z, F.h1.z, s) + ')';
      F.ho[0].style.transform = ht; F.ho[1].style.transform = ht; F.ho[0].style.opacity = 1 - co; F.ho[1].style.opacity = co;
      F.bg.style.opacity = 1 - cl(k * 3);
      if (F.xs) F.xs.style.transform = 'translate(' + mix(F.x0.x, F.x1.x, s) + 'px,' + mix(F.x0.y, F.x1.y, s) + 'px) scale(' + mix(F.x0.z, 1, s) + ')';
      const rv = cl((k - .55) / .45);
      F.rx.forEach(r => { if (r) r.style.opacity = rv; });
      if (F.gl) F.gl.forEach(u => { u.style.opacity = rv; });
      F.vivo.style.opacity = rv;
      F.pi.style.transform = 'translateY(' + (1 - k) * 30 + 'px)'; F.pi.style.opacity = rv;
      F.go.tabIndex = F.o ? 0 : -1;
      F.pi.style.pointerEvents = k > .5 ? '' : 'none';
    }
    tocados.forEach(el => { if (!off.has(el)) { el.style.translate = ''; el.classList.remove('fa-mov'); tocados.delete(el); } });
    off.forEach((y, el) => {
      if (Math.abs(y) < .05) { el.style.translate = ''; el.classList.remove('fa-mov'); tocados.delete(el); return; }
      el.style.translate = '0 ' + y.toFixed(2) + 'px'; el.classList.add('fa-mov'); tocados.add(el);
    });
    // la tarjeta de la lista no enseña su hueco mientras el cartel todavía es pequeño
    recortes.forEach(l => { if (!(card.get(l) > .5)) { l.style.clipPath = ''; recortes.delete(l); } });
    card.forEach((v, l) => { if (v > .5) { l.style.clipPath = 'inset(-40px -40px ' + v.toFixed(2) + 'px -40px)'; recortes.add(l); } });
  }
  function cuadro(t) {
    raf = 0;
    const dt = Math.min(.034, (t - (ult || t - 16)) / 1000); ult = t;
    let sigue = false;
    for (const F of [...vivas]) { if (F.s.paso(dt)) sigue = true; else if (!F.o) fin(F); }
    pinta();
    if (sigue) raf = requestAnimationFrame(cuadro); else ult = 0;
  }
  const corre = () => { if (RED) { for (const F of [...vivas]) { F.s.paso(1); if (!F.o) fin(F); } pinta(); return; } if (!raf) raf = requestAnimationFrame(cuadro); };

  /* ---------- qué se mueve debajo ---------- */
  function debajo(c) {
    const out = [];
    for (let n = c; n && n !== document.body; n = n.parentElement) {
      for (const h of n.parentElement.children) {
        if (h === n || /^(SCRIPT|STYLE|TEMPLATE|LINK)$/.test(h.tagName)) continue;
        const p = getComputedStyle(h).position;
        if (p === 'fixed' || p === 'sticky' || p === 'absolute') continue;
        out.push(h);
      }
    }
    return out;
  }
  const altos = els => els.map(el => el.getClientRects().length ? el.getBoundingClientRect().top + scrollY : null);
  function cambia(a, b) {   // en los mapas de los demás carteles, una pieza pasa a ocupar el sitio de otra
    vivas.forEach(G => { if (G.mov.has(a)) { G.mov.set(b, G.mov.get(a)); G.mov.delete(a); } });
  }
  // el cartel ya cerrado desaparece y vuelve la fila (ocupan lo mismo)
  function fin(F) {
    vivas.delete(F);
    F.a.classList.remove('fa-o'); F.c.classList.remove('fa-ve'); F.c.style.clipPath = '';
    cambia(F.c, F.a);
    if (F.c.contains(document.activeElement)) F.a.focus({ preventScroll: true });
  }
  function limpia() {   // sin desplazamientos puestos, para medir
    tocados.forEach(el => { el.style.translate = ''; });
    recortes.forEach(l => { l.style.clipPath = ''; });
  }

  function cierra(F, seco) {
    if (!F.o) return;
    F.o = 0; F.s.o = 0;
    F.a.setAttribute('aria-expanded', 'false');
    limpia();
    F.c.style.marginBottom = (F.CH - F.OH) + 'px';
    if (seco || !F.c.getClientRects().length) { F.s.x = 0; F.s.v = 0; fin(F); pinta(); return; }
    corre(); pinta();
  }
  function abre(F) {
    vivas.forEach(G => { if (G !== F) cierra(G, !G.c.getClientRects().length); });
    limpia();
    const sy = scrollY, ya = vivas.has(F);
    let antes, lista;
    if (!ya) { lista = debajo(F.c).filter(x => x !== F.a); antes = altos(lista); }
    F.a.classList.add('fa-o'); F.c.classList.add('fa-ve');
    F.o = 1; F.s.o = 1;
    mide(F);
    F.a.setAttribute('aria-expanded', 'true');
    if (!ya) {
      cambia(F.a, F.c);
      const despues = altos(lista);
      F.mov = new Map();
      const DH = F.OH - F.CH;
      if (DH > 0) lista.forEach((el, i) => { if (antes[i] == null || despues[i] == null) return; const d = despues[i] - antes[i]; if (d > .5) F.mov.set(el, d / DH); });
      vivas.add(F);
    }
    if (Math.abs(scrollY - sy) > 1) scrollTo({ top: sy, behavior: 'instant' });   // sin anclaje del navegador
    // la página acompaña lo justo para que el cartel se vea entero y no quede bajo la barra
    const top = F.c.getBoundingClientRect().top, abh = parseFloat(document.documentElement.style.getPropertyValue('--ab-h')) || 0;
    const pie = innerWidth <= 640 ? 80 : 10;
    let dy = 0;
    if (top + F.OH > innerHeight - pie) dy = top + F.OH - (innerHeight - pie);
    if (top - dy < abh + 8) dy = top - abh - 8;
    pinta(); corre();
    if (Math.abs(dy) > 2) scrollBy({ top: dy, behavior: RED ? 'instant' : 'smooth' });
  }
  function toca(a) {
    const F = monta(a);
    if (F.o) cierra(F); else abre(F);
  }

  document.addEventListener('click', ev => {
    const t = ev.target.closest ? ev.target : ev.target.parentElement; if (!t) return;
    const a = t.closest('a.fx[href^="#"]');
    if (!a || !es(a) || ev.defaultPrevented || ev.button || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey) return;
    if (t.closest('.crl, .fm i')) return;   // el escudo va al equipo y los cuadritos, a su globo
    try { toca(a); ev.preventDefault(); } catch (e) { console.error(e); if (a._fa) { a.classList.remove('fa-o'); a._fa.c.remove(); vivas.delete(a._fa); a._fa = null; } }
  });
  document.addEventListener('keydown', ev => {
    const t = ev.target; if (!t || !t.closest) return;
    if (ev.key === 'Escape') {
      const F = [...vivas].find(G => G.o && G.c.getClientRects().length);
      if (F && !document.querySelector('.rcg-pop')) { const dentro = F.c.contains(t); cierra(F); if (dentro) F.a.focus({ preventScroll: true }); }
      return;
    }
    if (ev.key === ' ' && t.matches('a.fx') && es(t)) { ev.preventDefault(); t.click(); }
  });
  const marca = r => r.querySelectorAll('.jdays a.fx[data-f]:not([aria-expanded])').forEach(a => a.setAttribute('aria-expanded', 'false'));
  marca(document); (window.__secIni = window.__secIni || []).push(marca);

  /* ---------- para la animación de la fila a la ficha (futbol/anima.py) ---------- */
  window.LabFila = {
    es,
    // las piezas de las que sale (o a las que vuelve) el vuelo cuando el partido está abierto
    partes(el) {
      const F = el.matches('.fa-go') ? el.closest('.fa')._F : el._fa && el._fa.o ? el._fa : null;
      if (!F || !F.c.getClientRects().length) return null;
      const img = n => { if (n.tagName !== 'IMG') return n; const i = new Image(); i.src = n.currentSrc || n.src; i.className = 'cr'; i.style.objectFit = 'contain'; return i; };
      const r = x => { const b = x.getBoundingClientRect(); return { x: b.left, y: b.top, w: b.width, h: b.height }; };
      const ho = F.ho[1];
      return { box: r(F.c), h: img(F.e[0]), a: img(F.e[1]), ch: r(F.e[0]), ca: r(F.e[1]),
        d: F.sinHora ? null : { cls: F.jug ? 'hsc' : 'mvs', html: ho.innerHTML, r: r(ho), f: parseFloat(getComputedStyle(ho).fontSize) * ho.getBoundingClientRect().height / (ho.offsetHeight || 1) } };
    }
  };
})();"""

# en la página va sin sangría ni comentarios, como los demás
_JS_MIN = "\n".join(x.strip() for x in re.sub(r"/\*.*?\*/|(?<=\s)//(?= )[^\n]*", "", JS).split("\n") if x.strip())
BLOQUE = f"<style>{CSS}</style><script>{_JS_MIN}</script>"
