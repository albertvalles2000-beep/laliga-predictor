"""«Tú pones la cuota» (boceto aprobado el 25/12/2026): en la pestaña Apuestas de la ficha de un partido por jugar, una regla de
cuotas que se arrastra y enseña, de la más segura a la más arriesgada, las apuestas que ya salen en la ficha (lo más seguro, la
recomendada, «Con más cuota» y las cuatro combinadas). No calcula ninguna cifra nueva. Sin JavaScript, o si algo falla, queda la
lista de combinadas de siempre."""
from __future__ import annotations

import html
import json

_N = ("cero", "una", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve")


def _contrarias(a: dict, b: dict) -> bool:
    """Dos apuestas simples del mismo mercado por lados opuestos («Más» y «Menos», «Sí» y «No»; en el hándicap, los dos lados
    de la misma línea)."""
    (ma, oa), (mb, ob) = a["sel"][0], b["sel"][0]
    if ma == mb:
        return oa != ob
    if ma.startswith("HCP_") and mb.startswith("HCP_"):
        return ma[4] != mb[4] and ma[5] != mb[5] and ma[6:] == mb[6:]
    return False


def paradas(res: dict, sp, mid: str, home: str, away: str) -> list[dict]:
    """Las paradas de la regla, de menor a mayor cuota. Ante dos iguales manda la primera en este orden: la recomendada,
    «Con más cuota», lo más seguro y las combinadas."""
    from . import porque as pq
    from . import report as R
    cand = [(x["tipo"], x["legs"], x["prob"], x["odds"], x.get("real", False)) for x in R.recomendadas(mid, res)]
    if sp is not None:
        for x in sp.itertuples():
            cand.append((None, [{"match_id": mid, "market": x.market, "outcome": x.outcome}], x.prob,
                         getattr(x, "odds", None), getattr(x, "odds_src", "real") == "real"))
    for c in (res.get("sgp") or {}).get(mid) or []:
        cand.append((None, c["legs"], c["prob"], c["odds"], False))
    out: list[dict] = []
    for tipo, legs, prob, odds, real in cand:
        if odds is None or not float(odds) > 1:
            continue
        sel = [(str(l["market"]), str(l["outcome"])) for l in legs]
        if len(sel) > 1 and any(m.startswith("HCP_") for m, _ in sel):   # bet365 no deja combinar el hándicap asiático
            continue
        x = {"sel": sel, "o": float(odds)}
        if any(set(sel) == set(y["sel"]) or (len(sel) == 1 and len(y["sel"]) == 1 and R._c(x["o"]) == R._c(y["o"])
                                             and _contrarias(x, y)) for y in out):
            continue
        legs = [{"match_id": mid, **l} for l in legs]
        p = pq._prob_pie({"legs": legs, "prob": prob}, res)
        n = len(sel)
        x.update(
            c=R._c(x["o"]),
            t=tipo or ("Apuesta simple" if n == 1 else f"Combinada de {_N[n]}"),
            m="Recomendada" if tipo == "La recomendada" else "Simple" if n == 1 else f"{n} apuestas",
            l=[R._sel_text(*s, home, away) for s in sel],
            f=f"Sale {pq._cada(p)}",
            k=max(1, min(10, round(round(100 * p) / 10))),
            r=int(bool(real)),
        )
        out.append(x)
    out.sort(key=lambda x: (x["o"], -x["k"]))
    for x in out:
        del x["sel"]
    return out


def bloque(res: dict, sp, mid: str, home: str, away: str, lista: str) -> str:
    """El bloque entero: la lista de siempre (lo que queda sin JavaScript) y la regla, escondida hasta que el script la monta."""
    try:
        b = paradas(res, sp, mid, home, away)
    except Exception as ex:
        print(f"[aviso] regla de la cuota ({home}-{away}): {ex}")
        return lista
    if not b:
        return lista
    datos = html.escape(json.dumps(b, ensure_ascii=False, separators=(",", ":")), quote=True)
    return (f'<div class="rg-box" data-b="{datos}"><div class="rg-alt">{lista}</div><div class="rg" hidden>'
            '<div class="rg-bi"><div><span class="rg-ro"></span><div class="rg-cu"></div><div class="rg-pi" aria-hidden="true">'
            + "<i></i>" * 10 +
            '</div><p class="rg-fr"></p></div><ul class="rg-le" aria-live="polite"></ul></div>'
            '<div class="rg-tr" tabindex="0" role="slider" aria-label="Cuota"><canvas aria-hidden="true"></canvas></div>'
            '<div class="rg-pr"><button type="button" class="rg-me">Más segura</button><p></p>'
            '<button type="button" class="rg-ma">Más cuota</button></div></div></div>')


CSS = """
.rg-box { min-width: 0; }
.rg { color: #12263a; min-width: 0; }
.rg[hidden], .rg-alt[hidden] { display: none; }
.rg-bi { display: grid; grid-template-columns: minmax(0, 300px) minmax(0, 1fr); gap: clamp(16px, 4vw, 54px); padding: 10px 0 22px; min-height: 250px; align-items: center; }
.rg-ro { display: inline-block; margin-bottom: 8px; padding: 4px 10px; font: 700 15px 'Roboto Condensed', sans-serif; background: #f0b23e; color: #12263a; }
.rg-ro.n { background: #e6ecf2; }
.rg-cu { font: 400 clamp(92px, 13vw, 150px)/.95 Anton, sans-serif; font-variant-numeric: tabular-nums; color: #12263a; }
.rg-pi { display: flex; gap: 4px; margin-top: 14px; }
.rg-pi i { flex: 1; max-width: 26px; height: 14px; background: #d5dee7; transition: background-color .2s; }
.rg-pi i.s { background: #12263a; }
.rg p.rg-fr { margin: 8px 0 0; font-size: 17px; text-align: left; }
.rg ul.rg-le { list-style: none; margin: 0; padding: 0; font: 400 clamp(22px, 2.7vw, 34px)/1.18 Anton, sans-serif; }
.rg ul.rg-le li { margin: 0; padding: 12px 0 12px 16px; border-left: 4px solid #f0b23e; text-align: left; overflow-wrap: break-word; -webkit-hyphens: manual; hyphens: manual; }
.rg ul.rg-le li + li { margin-top: 10px; }
.rg-le.en li { animation: rg-en .3s cubic-bezier(.23, 1, .32, 1) backwards; }
.rg-le.en li:nth-child(2) { animation-delay: 45ms; }
.rg-le.en li:nth-child(3) { animation-delay: 90ms; }
@keyframes rg-en { from { opacity: 0; transform: translateX(18px); } }
.rg-tr { position: relative; height: 138px; overflow: hidden; background: linear-gradient(#f3c263, #e5a22a); cursor: grab; touch-action: pan-y; -webkit-user-select: none; user-select: none; -webkit-tap-highlight-color: transparent; }
.rg-tr:active { cursor: grabbing; }
.rg-tr canvas { position: absolute; inset: 0; width: 100%; height: 100%; }
.rg-tr::after { content: ""; position: absolute; left: 50%; top: 0; height: 46%; width: 4px; margin-left: -2px; background: #12263a; }
.rg-tr::before { content: ""; position: absolute; left: 50%; top: 0; margin-left: -13px; border: 13px solid transparent; border-top: 15px solid #12263a; z-index: 1; }
.rg-tr:focus-visible { outline: 3px solid #12263a; outline-offset: -5px; }
.rg-pr { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 10px 0 2px; }
.rg .rg-pr p { margin: 0; text-align: center; font-size: 14px; color: #5b6b7b; }
.rg-pr button { min-height: 44px; min-width: 44px; padding: 8px 16px; border: 0; border-radius: 0; background: #12263a; color: #fff; font: 700 14px 'Roboto Condensed', sans-serif; text-transform: uppercase; letter-spacing: .04em; cursor: pointer; }
.rg-pr button:disabled { opacity: .35; cursor: default; }
.rg-pr button:focus-visible { outline: 3px solid #f0b23e; outline-offset: 2px; }
@media (max-width: 700px) {
  .rg-bi { grid-template-columns: minmax(0, 1fr); gap: 14px; align-content: start; align-items: start; }
  .rg-tr { height: 118px; }
  .rg-pr button { padding: 8px 10px; }
}
@media (prefers-reduced-motion: reduce) { .rg-le.en li { animation: none; } .rg-pi i { transition: none; } }
"""

JS = r"""<script>(() => {   // «Tú pones la cuota»: la regla de la pestaña Apuestas (futbol/regla.py). El lienzo se crea al verse la pestaña
  const quieto = matchMedia("(prefers-reduced-motion: reduce)");
  const cl = (x, a, b) => Math.min(b, Math.max(a, x)), mix = (a, b, t) => a + (b - a) * t;
  function monta(box) {
    const B = JSON.parse(box.dataset.b), q_ = s => box.querySelector(s), tr = q_(".rg-tr"), cv = tr.querySelector("canvas"), g = cv.getContext("2d");
    const cu = q_(".rg-cu"), ro = q_(".rg-ro"), le = q_(".rg-le"), bi = q_(".rg-bi"), me = q_(".rg-me"), ma = q_(".rg-ma"), pips = [...box.querySelectorAll(".rg-pi i")];
    const N = B.length - 1, co = v => v.toFixed(2).replace(".", ",");
    let r = B.findIndex(b => b.t === "La recomendada");
    if (r < 0) r = Math.max(0, B.findIndex(b => b.o >= 1.5));
    let W = 0, H = 0, q = 2, P = 138, i0 = -1, arr = null, id = 0, antes = 0;
    const x = {x: r, v: 0, o: r};
    const paso = dt => {   // muelle: se puede cambiar de idea a mitad sin saltos
      if (quieto.matches) { x.x = x.o; x.v = 0; return false; }
      let n = Math.ceil(dt / .006); const h = dt / n;
      while (n--) { x.v += ((x.o - x.x) * 150 - x.v * 24) * h; x.x += x.v * h; }
      if (Math.abs(x.o - x.x) < .0008 * Math.max(1, Math.abs(x.o)) && Math.abs(x.v) < .01) { x.x = x.o; x.v = 0; return false; }
      return true;
    };
    function cifra() {
      const i = Math.round(x.x);
      if (Math.abs(x.x - i) < .002 && B[i]) { cu.textContent = B[i].c; return; }
      const t = cl(x.x, 0, N), a = Math.max(0, Math.min(N - 1, t | 0));
      cu.textContent = N ? co(mix(B[a].o, B[a + 1].o, t - a)) : B[0].c;
    }
    function pinta() {
      cifra(); if (!W) return;
      g.setTransform(q, 0, 0, q, 0, 0); g.clearRect(0, 0, W, H); g.textAlign = "center"; g.fillStyle = "#10253c";
      for (let i = 0; i <= N; i++) {
        const X = W / 2 + (i - x.x) * P;
        for (let n = 0; n < 10; n++) {
          if (i === N && n) break;
          const u = X + n * P / 10; if (u < -60 || u > W + 60) continue;
          g.globalAlpha = n ? .62 : 1; g.fillRect(Math.round(u * q) / q - (n ? .75 : 1.5), 0, n ? 1.5 : 3, n ? n === 5 ? H * .24 : H * .15 : H * .36);
        }
        if (X < -80 || X > W + 80) continue;
        const c = Math.max(0, 1 - Math.abs(i - x.x));
        g.globalAlpha = 1; g.font = `400 ${mix(25, 36, c)}px Anton, sans-serif`; g.fillText(B[i].c, X, H * .72);
        g.font = '700 14px "Roboto Condensed", sans-serif'; g.fillText(B[i].m, X, H * .9);
      }
    }
    function texto(b) {   // lo que dice una parada
      ro.textContent = b.t; ro.classList.toggle("n", b.t !== "La recomendada");
      le.textContent = ""; b.l.forEach(t => { const li = document.createElement("li"); li.textContent = t; le.appendChild(li); });
      pips.forEach((e, n) => e.classList.toggle("s", n < b.k)); q_(".rg-fr").textContent = b.f;
      q_(".rg-pr p").textContent = b.r ? "" : "Cuota estimada";
    }
    function pon(i) {
      if (i === i0) return; i0 = i; const b = B[i];
      texto(b); le.classList.remove("en"); void le.offsetWidth; le.classList.add("en");
      tr.setAttribute("aria-valuenow", i); tr.setAttribute("aria-valuetext", `${b.c}, ${b.t}: ${b.l.join(" y ")}`);
      me.disabled = !i; ma.disabled = i === N;
    }
    const cuadro = n => {
      id = 0; const dt = Math.min(.034, (n - (antes || n - 16)) / 1000); antes = n;
      const sigue = paso(Math.max(0, dt)); pinta(); pon(cl(Math.round(x.x), 0, N));
      if (sigue) id = requestAnimationFrame(cuadro); else antes = 0;
    };
    const mueve = () => { if (!id) id = requestAnimationFrame(cuadro); };
    const ir = i => { x.o = cl(i, 0, N); mueve(); };
    const lim = v => v < 0 ? v * .35 : v > N ? N + (v - N) * .35 : v;
    tr.addEventListener("pointerdown", e => {
      if (e.button) return;
      cancelAnimationFrame(id); id = 0; antes = 0;
      arr = {x: e.clientX, b: x.x, t: e.timeStamp, u: e.clientX, v: 0, m: 0}; x.o = x.x; x.v = 0; tr.setPointerCapture(e.pointerId);
    });
    tr.addEventListener("pointermove", e => {
      if (!arr) return;
      const dt = Math.max(1, e.timeStamp - arr.t) / 1000; arr.v = mix(arr.v, -(e.clientX - arr.u) / P / dt, .5);
      arr.u = e.clientX; arr.t = e.timeStamp; arr.m = Math.max(arr.m, Math.abs(e.clientX - arr.x));
      x.x = x.o = lim(arr.b - (e.clientX - arr.x) / P); pinta(); pon(cl(Math.round(x.x), 0, N));
    });
    const suelta = e => {
      if (!arr) return; const a = arr; arr = null;
      if (e.type === "pointercancel") { ir(Math.round(a.m < 24 ? a.b : x.x)); return; }   // el dedo iba en vertical: la página
      if (a.m < 6) { const c = tr.getBoundingClientRect(); ir(Math.round(x.x + (e.clientX - c.left - W / 2) / P)); return; }
      const v = e.timeStamp - a.t > 90 ? 0 : cl(a.v, -26, 26); x.v = v; ir(Math.round(x.x + v * .2));
    };
    tr.addEventListener("pointerup", suelta); tr.addEventListener("pointercancel", suelta);
    tr.addEventListener("keydown", e => {
      const k = {ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1}[e.key];
      if (k) { e.preventDefault(); ir(Math.round(x.o) + k); }
      else if (e.key === "Home" || e.key === "End") { e.preventDefault(); ir(e.key === "Home" ? 0 : N); }
    });
    me.addEventListener("click", () => ir(Math.round(x.o) - 1));
    ma.addEventListener("click", () => ir(Math.round(x.o) + 1));
    const alto = () => {   // el bloque mide lo que la parada más larga: la regla no se mueve al pasar de una a otra
      bi.style.minHeight = ""; let h = 0;
      B.forEach(b => { texto(b); h = Math.max(h, bi.offsetHeight); });
      bi.style.minHeight = h + "px"; texto(B[i0]);
    };
    const mide = () => {
      const w = tr.clientWidth, h = tr.clientHeight; if (!w) return;   // pestaña escondida
      const otro = w !== W; W = w; H = h; q = Math.min(3, Math.max(2, devicePixelRatio || 1)); P = W < 600 ? 104 : 138;
      cv.width = Math.round(W * q); cv.height = Math.round(H * q); if (otro) alto(); pinta();
    };
    tr.setAttribute("aria-valuemin", 0); tr.setAttribute("aria-valuemax", N);
    pon(r); cifra(); mide(); new ResizeObserver(mide).observe(tr);
    if (document.fonts) Promise.all([document.fonts.load("400 30px Anton"), document.fonts.load('700 14px "Roboto Condensed"')])
      .then(() => { if (W) alto(); pinta(); }, () => {});
  }
  const vuelve = box => { box.querySelector(".rg").hidden = true; box.querySelector(".rg-alt").hidden = false; };
  if (!("IntersectionObserver" in window && "ResizeObserver" in window)) return;   // queda la lista de siempre
  const ver = new IntersectionObserver(es => es.forEach(en => {
    if (!en.isIntersecting) return; ver.unobserve(en.target);
    try { monta(en.target); } catch (e) { console.error(e); vuelve(en.target); }
  }), {rootMargin: "200px"});
  const prepara = raiz => raiz.querySelectorAll(".rg-box:not([data-on])").forEach(box => {
    box.dataset.on = "1"; box.querySelector(".rg-alt").hidden = true; box.querySelector(".rg").hidden = false; ver.observe(box);
  });
  prepara(document); (window.__secIni = window.__secIni || []).push(prepara);
})();</script>"""
