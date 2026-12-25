"""«Todos los mercados» de la ficha del partido (19/12/2026, mezcla de los bocetos G y H).

Un buscador y una fila de etiquetas (H); debajo, «Las que más se buscan» con ocho mercados y todas las familias en
plegables (G), cada mercado en una fila con sus opciones en casillas y la cuota justa (1 / probabilidad). La lógica
va aquí para no tocar report.py más que en tres sitios: `bloque_html(cm, nm)` en la pestaña, `CSS` en la hoja y `JS`
con los demás scripts. El JS engancha los eventos por delegación en el documento (sirve para las fichas que se montan al
abrirlas) y solo filtra dentro de la ficha abierta (`.mk-box`).
"""
from __future__ import annotations

import html

from . import markets as mk
from . import tacto
from . import teclado as tk

e = html.escape
CAP = 6   # opciones que se enseñan antes de «Ver las N»


def _cuota(p: float) -> str:
    return "—" if p <= 0 else f"{1 / p:.2f}".replace(".", ",")


def _pct(p: float) -> str:
    return f"{100 * p:.0f} %"


def _caja(lab: str, p: float, fav: bool, extra: bool = False, q: int | None = None) -> str:
    xa = " hidden data-x='1'" if extra else ""
    cifra = f"{q} %" if q is not None else _pct(p)
    return (f"<div class='mk-o{' fav' if fav else ''}'{xa}><small>{e(lab)}</small>"
            f"<b>{cifra}</b><i>Cuota justa {_cuota(p)}</i></div>")


def _fila(m: mk.Market, d: dict, nm, cap: int = CAP, nota: str = "", tag: bool = True, ver_mas: bool = True) -> str:
    ops = [(nm(lab), float(d[(m.key, c)])) for c, lab, _ in m.outcomes]
    best = max(range(len(ops)), key=lambda i: ops[i][1])
    nombre = e(nm(m.name))
    asterisco = "" if (not tag or mk.in_bet365(m.key)) else " <span class='nd' title='Poco habitual en las casas'>*</span>"
    total = len(ops)
    orden = list(range(total))
    ver = ""
    if total > cap:
        orden = sorted(orden, key=lambda i: -ops[i][1])
        if m.key == "MARCADOR" and any(c == "otro" for c, _, _ in m.outcomes):   # 21/12/2026: «Otro» no es un marcador: 25 marcadores y «Otro»
            nota = nota or f"Los {cap} marcadores más probables de {total - 1}, más «Otro»"
        nota = nota or f"Los {cap} más probables de {total}"
        if not ver_mas:
            orden = orden[:cap]   # sin «Ver las N»: solo las que se enseñan
        ver = "" if not ver_mas else f"<button type='button' class='mk-ver' data-n='{total}'>Ver las {total}</button>"
    # 20/12/2026 (F4): el 1 X 2 sale de la misma cuenta y con el mismo redondeo que la cabecera (pct3: los tres suman 100)
    q3 = None
    if m.key == "1X2" and total == 3:
        from .report import pct3
        q3 = pct3([v for _, v in ops])
    cajas = "".join(_caja(ops[i][0], ops[i][1], i == best, extra=(k >= cap), q=(q3[i] if q3 else None))
                    for k, i in enumerate(orden))
    n = 2 if cap == 4 else min(min(total, cap), 3)
    nt = f"<small class='mk-cap'>{e(nota)}</small>" if nota else ""
    return (f"<div class='mk-r' data-f='{e(m.group)}'><div class='mk-n'>{nombre}{asterisco}{nt}</div>"
            f"<div class='mk-w'><div class='mk-go' style='--n:{n}'>{cajas}</div>{ver}</div></div>")


def _cerca_50(cat: list, d: dict, prefijo: str):
    mejor = None
    for m in cat:
        if m.name.startswith(prefijo):
            dist = min(abs(float(d[(m.key, c)]) - .5) for c, _, _ in m.outcomes)
            if mejor is None or dist < mejor[0]:
                mejor = (dist, m)
    return mejor[1] if mejor else None


_LUPA = ("<svg viewBox='0 0 20 20' width='20' height='20' aria-hidden='true'><circle cx='8.5' cy='8.5' r='5.5' fill='none' "
         "stroke='#12263a' stroke-width='2'/><path d='M13 13l5 5' stroke='#12263a' stroke-width='2.2' stroke-linecap='square'/></svg>")


def bloque_html(cm, nm=lambda s: s, partido: tuple | None = None) -> str:
    """El bloque entero. `cm`: tabla de mercados del partido (market, outcome, prob); `nm`: cómo se dice un nombre;
    `partido`: (local, visitante, color local, color visitante), para el teclado de marcadores."""
    d = {(a, b): v for a, b, v in zip(cm.market, cm.outcome, cm.prob)}
    cat = [m for m in mk.CATALOG if (m.key, m.outcomes[0][0]) in d]
    if not cat:
        return ""
    por_clave = {m.key: m for m in cat}
    fams: dict[str, list] = {}
    for m in cat:
        fams.setdefault(m.group, []).append(m)

    # «Las que más se buscan»: lo que se mira primero; si un mercado no existe en el partido, se salta
    pops = []
    for k in ("1X2", "DOBLE", "BTTS", "TOT2.5"):
        if k in por_clave:
            pops.append(_fila(por_clave[k], d, nm))
    for pref in ("Córners totales", "Tarjetas totales"):
        m = _cerca_50([x for x in cat if x.key in por_clave], d, pref)
        if m is not None:
            pops.append(_fila(m, d, nm))
    if "MARCADOR" in por_clave:
        m = por_clave["MARCADOR"]
        sin_otro = [o for o in m.outcomes if o[0] != "otro"]   # «Otro» no es un marcador
        marc = mk.Market(m.key, "Marcador más probable", m.group, m.grid, sin_otro)
        pops.append(_fila(marc, d, nm, cap=4, ver_mas=False,
                          nota=f"Los 4 marcadores más probables de {len(sin_otro)}"))
    if "PG" in por_clave:
        pops.append(_fila(por_clave["PG"], d, nm))

    teclas = tk.bloque(d, *partido) if partido else ""
    if teclas:   # las filas que el teclado ya cuenta se esconden mientras está montado
        cubre = {nm(por_clave[k].name) for k in ("1X2", "DOBLE", "BTTS", "TOT2.5") if k in por_clave} | {"Marcador más probable"}
        pops = [p.replace("class='mk-r'", "class='mk-r mk-tk'", 1) if any(f"<div class='mk-n'>{e(n)}" in p for n in cubre) else p
                for p in pops]

    hay_raro = any(not mk.in_bet365(m.key) for m in cat)
    nombres_f = list(fams)
    chips = "<button type='button' class='mk-chip on' data-fam='' aria-pressed='true'>Populares</button>" + "".join(
        f"<button type='button' class='mk-chip' data-fam='{i}' aria-pressed='false'>{e(f)}</button>" for i, f in enumerate(nombres_f))
    plegables = []
    for i, f in enumerate(nombres_f):
        ms = fams[f]
        n = len(ms)
        plegables.append(
            f"<details class='pl-dd mkf' data-fam='{i}'><summary><span>{e(nm(f))}</span><em>{n} mercado{'s' if n != 1 else ''}</em></summary>"
            f"<div class='mk-body'>{''.join(_fila(m, d, nm) for m in ms)}</div></details>")
    leyenda = "<p class='note mk-ley'>* Poco habitual en las casas de apuestas.</p>" if hay_raro else ""
    return (
        f"<div class='panel mk-box' data-mode='pop'><h3>Todos los mercados</h3>"
        f"<p class='mk-sub'>{len(fams)} familias · {len(cat)} mercados</p>"
        f"<div class='mk-sbox'>{_LUPA}<input type='search' class='mk-q' placeholder='Busca: córners, tarjetas, goles…' "
        f"aria-label='Buscar un mercado' autocomplete='off' autocapitalize='off' spellcheck='false' enterkeyhint='search'>"
        f"<button type='button' class='mk-clr' aria-label='Borrar la búsqueda' hidden>×</button></div>"
        f"<div class='mk-chips' role='group' aria-label='Familias de mercados'>{chips}</div>"
        f"<p class='mk-hh mk-pie' role='status' aria-live='polite' hidden></p>"
        f"<div class='mk-pop'><h4 class='mk-hh'>Las que más se buscan</h4>{teclas}{''.join(pops)}</div>"
        f"<div class='mk-fams'>{''.join(plegables)}</div>"
        f"{leyenda}</div>")


CSS = """
.mk-box [hidden] { display: none !important; }
.mk-box .mk-sub { margin: -4px 0 12px; font: 600 11px/1.2 "Roboto Condensed", sans-serif; text-transform: uppercase; letter-spacing: .1em; color: var(--muted, #5a6673); text-align: left; }
.mk-sbox { display: flex; align-items: center; gap: 12px; min-height: 52px; padding: 0 10px 0 14px; background: #fff; box-shadow: 0 2px 8px rgba(18,38,58,.14), 0 0 0 1px #e3e9f0; margin-bottom: 12px; }
.mk-sbox:focus-within { box-shadow: 0 2px 8px rgba(18,38,58,.14), 0 0 0 2px #12263a; }
.mk-sbox svg { flex: none; }
.mk-sbox .mk-q { flex: 1; min-width: 0; width: 0; height: 50px; border: 0; outline: 0; background: transparent; font: 600 16px "Libre Franklin", Arial, sans-serif; color: #12263a; padding: 0; border-radius: 0; -webkit-appearance: none; appearance: none; }
.mk-sbox .mk-q::placeholder { color: #6b7886; font-weight: 400; opacity: 1; }
.mk-sbox .mk-q::-webkit-search-cancel-button { display: none; }
.mk-sbox .mk-clr { flex: none; border: 0; border-radius: 0; background: #f3f6fa; width: 36px; height: 36px; font: 400 22px/1 sans-serif; color: #12263a; cursor: pointer; padding: 0; transition: background-color .15s; }
.mk-sbox .mk-clr:hover { background: #e3e9f0; }
.mk-chips { display: flex; flex-wrap: wrap; gap: 4px 2px; margin-bottom: 6px; }
.mk-chips .mk-chip { border: 0; border-radius: 0; background: transparent; color: #12263a; min-height: 36px; padding: 0 11px; font: 700 12px "Roboto Condensed", sans-serif; text-transform: uppercase; letter-spacing: .09em; cursor: pointer; flex: none; white-space: nowrap; transition: background-color .15s; }
.mk-chips .mk-chip:hover { background: #eef2f6; }
.mk-chips .mk-chip.on { background: #12263a; color: #fff; box-shadow: inset 0 -3px 0 #f0b23e; }
.mk-hh { font: 600 11px "Roboto Condensed", sans-serif; text-transform: uppercase; letter-spacing: .12em; color: var(--muted, #5a6673); margin: 16px 0 0; padding-bottom: 6px; border-bottom: 1px solid #e3e9f0; text-align: left; }
.mk-r { display: grid; grid-template-columns: minmax(180px, 1fr) minmax(0, 520px); gap: 10px 20px; align-items: center; padding: 12px 0; border-bottom: 1px solid #e3e9f0; }
.mk-r:last-child { border-bottom: 0; }
.mk-n { font: 600 14px/1.3 "Libre Franklin", Arial, sans-serif; color: #12263a; text-align: left; }
.mk-n .nd { color: #5a6673; }
.mk-cap { display: block; margin-top: 3px; font: 600 10.5px "Roboto Condensed", sans-serif; text-transform: uppercase; letter-spacing: .08em; color: #5a6673; }
.mk-w { min-width: 0; }
.mk-go { display: grid; grid-template-columns: repeat(var(--n, 3), minmax(0, 1fr)); gap: 6px; }
.mk-o { background: #f3f6fa; padding: 8px 10px; min-width: 0; display: flex; flex-direction: column; gap: 1px; text-align: left; }
.mk-o small { font: 600 11px/1.25 "Roboto Condensed", sans-serif; text-transform: uppercase; letter-spacing: .07em; color: #5a6673; min-height: 14px; overflow-wrap: anywhere; }
.mk-o b { font: 400 18px/1.25 "Anton", "Roboto Condensed", sans-serif; color: #12263a; letter-spacing: .01em; }
.mk-o i { font: 500 11px/1.2 "Libre Franklin", Arial, sans-serif; font-style: normal; color: #5a6673; }
.mk-o.fav { background: #fdf0d5; box-shadow: inset 3px 0 0 #f0b23e; }
.mk-o.fav small { color: #5b4614; }
.mk-ver { display: inline-block; margin-top: 10px; min-height: 30px; padding: 4px 0 3px; border: 0; border-radius: 0; background: transparent; font: 700 11.5px "Roboto Condensed", sans-serif; text-transform: uppercase; letter-spacing: .1em; color: #12263a; box-shadow: inset 0 -3px 0 #f0b23e; cursor: pointer; transition: background-color .15s; }
.mk-ver:hover { background: #fdf0d5; }
html body .mk-fams details.pl-dd.mkf { margin-top: 8px; }
html body .mk-fams details.pl-dd.mkf > summary { display: flex !important; width: 100% !important; margin-top: 0; }
html body .mk-fams details.pl-dd.mkf > summary span { order: 1; }
html body .mk-fams details.pl-dd.mkf > summary em { order: 2; margin-left: auto; padding-left: 14px; font: 600 11px "Roboto Condensed", sans-serif; font-style: normal; letter-spacing: .1em; color: #b3c1d0 !important; text-transform: none; }
html body .mk-fams details.pl-dd.mkf > summary::after { order: 3; }
.mk-body { margin-top: 0 !important; padding: 4px 0 8px; }
details.mkf[open] > .mk-body { animation: mk-in .22s ease-out backwards; }
@keyframes mk-in { from { opacity: 0; transform: translateY(-4px); } }
.mk-fams details.mkf, .mk-pop .mk-r { scroll-margin-top: 130px; }
.mk-hh.mk-pie { text-transform: none; letter-spacing: .01em; font: 600 13px "Libre Franklin", Arial, sans-serif; color: #12263a; padding-bottom: 8px; }
.mk-ley { margin: 14px 0 0; text-align: left; }
@media (max-width: 900px) { .mk-r { grid-template-columns: 1fr; gap: 8px; } }
@media (max-width: 600px) {
  .mk-chips { flex-wrap: nowrap; overflow-x: auto; overscroll-behavior-x: contain; scrollbar-width: none; -webkit-overflow-scrolling: touch; margin-inline: -12px; padding-inline: 12px; }
  .mk-chips::-webkit-scrollbar { display: none; }
  .mk-chips .mk-chip { min-height: 44px; padding: 0 12px; }
  .mk-o { padding: 8px; } .mk-o small { font-size: 10px; letter-spacing: .05em; }
  .mk-ver { min-height: 44px; padding-top: 12px; }
  .mk-sbox .mk-clr { width: 44px; height: 44px; }
}
@media (prefers-reduced-motion: reduce) { details.mkf[open] > .mk-body { animation: none; } .mk-box * { transition: none !important; } }
""" + tk.CSS

JS = r"""<script>
(() => {   // «Todos los mercados»: etiquetas, buscador y plegables; por delegación y solo dentro de la ficha abierta
  const norm = s => String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
  const suave = () => matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
  const todos = (b, s) => Array.from(b.querySelectorAll(s));
  const marca = (b, i) => todos(b, ".mk-chip").forEach(c => { const on = c.dataset.fam === i; c.classList.toggle("on", on); c.setAttribute("aria-pressed", on ? "true" : "false"); });
  function inicio(b) {   // estado inicial: las más buscadas abiertas y todas las familias cerradas
    b.dataset.mode = "pop";
    b.querySelector(".mk-q").value = ""; b.querySelector(".mk-clr").hidden = true; b.querySelector(".mk-pie").hidden = true;
    b.querySelector(".mk-pop").hidden = false;
    todos(b, ".mk-r").forEach(r => { r.hidden = false; });
    todos(b, "details.mkf").forEach(d => { d.hidden = false; d.open = false; });
    marca(b, "");
  }
  function familia(b, i) {
    b.dataset.mode = "fam";
    b.querySelector(".mk-q").value = ""; b.querySelector(".mk-clr").hidden = true; b.querySelector(".mk-pie").hidden = true;
    b.querySelector(".mk-pop").hidden = true;
    todos(b, ".mk-r").forEach(r => { r.hidden = false; });
    todos(b, "details.mkf").forEach(d => { d.hidden = false; });
    const d = b.querySelector('details.mkf[data-fam="' + i + '"]');
    marca(b, i);
    if (d) { d.open = true; const f = b.closest(".detail");
      if (window.LabIr && f && window.LabResta) { if (window.__abreDet) window.__abreDet(d); window.LabIr(d, {resta: () => window.LabResta(f)}); }
      else d.scrollIntoView({behavior: suave(), block: "start"}); }
    const c = b.querySelector('.mk-chip[data-fam="' + i + '"]'), bar = c && c.parentNode;
    if (bar && bar.scrollWidth > bar.clientWidth) bar.scrollTo({left: c.offsetLeft - (bar.clientWidth - c.offsetWidth) / 2, behavior: suave()});
  }
  function busca(b) {
    const q = b.querySelector(".mk-q"), crudo = q.value.trim(), t = norm(crudo).split(/\s+/).filter(Boolean);
    b.querySelector(".mk-clr").hidden = !q.value;
    if (!t.length) { inicio(b); return; }
    b.dataset.mode = "q";
    b.querySelector(".mk-pop").hidden = true; marca(b, "-1");
    let n = 0;
    todos(b, ".mk-fams .mk-r").forEach(r => {
      if (r._q === undefined) r._q = norm(r.dataset.f + " " + r.textContent);
      const ok = t.every(x => r._q.indexOf(x) >= 0);
      r.hidden = !ok; if (ok) n++;
    });
    todos(b, "details.mkf").forEach(d => { const k = d.querySelector(".mk-r:not([hidden])"); d.hidden = !k; d.open = !!k; });
    const pie = b.querySelector(".mk-pie");
    pie.textContent = n ? n + " mercado" + (n === 1 ? "" : "s") + " con «" + crudo + "»" : "Ningún mercado con «" + crudo + "»";
    pie.hidden = false;
  }
  document.addEventListener("input", ev => {
    const q = ev.target.closest && ev.target.closest(".mk-q"); if (!q) return;
    const b = q.closest(".mk-box"); if (b) busca(b);
  });
  document.addEventListener("keydown", ev => {
    if (ev.key !== "Escape") return;
    const q = ev.target.closest && ev.target.closest(".mk-q"); if (!q || !q.value) return;
    const b = q.closest(".mk-box"); if (b) { inicio(b); q.focus({preventScroll: true}); }
  });
  document.addEventListener("click", ev => {
    const t = ev.target.closest && ev.target.closest(".mk-chip, .mk-clr, .mk-ver"); if (!t) return;
    const b = t.closest(".mk-box"); if (!b) return;
    if (t.classList.contains("mk-chip")) { t.dataset.fam === "" ? inicio(b) : familia(b, t.dataset.fam); return; }
    if (t.classList.contains("mk-clr")) { inicio(b); b.querySelector(".mk-q").focus({preventScroll: true}); return; }
    const r = t.closest(".mk-r"), abre = !t.classList.contains("on");   // «Ver las N» despliega el resto en esa fila
    todos(r, ".mk-o[data-x]").forEach(o => { o.hidden = !abre; });
    t.classList.toggle("on", abre); t.textContent = abre ? "Ver menos" : "Ver las " + t.dataset.n;
    r.querySelector(".mk-cap") && (r.querySelector(".mk-cap").hidden = abre);
  });
})();
</script>""" + tk.JS + tacto.CARGADOR
