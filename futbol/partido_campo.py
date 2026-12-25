# -*- coding: utf-8 -*-
"""«Los onces» de un partido jugado (25/12/2026; nació el 21/12 como «El partido», boceto C).

Los dos onces iniciales en el campo, quietos (local a la izquierda, visitante a la derecha; en el móvil, en vertical con el
local abajo), con la nota de cada jugador, sus goles y tarjetas y, en quien fue cambiado, el círculo con la flecha y el minuto
en que se retiró. Los suplentes van en «Los cambios» (al lado en el ordenador, debajo en el móvil). El 25/12 se quitaron el
reloj de 0' a 90' y la columna de cifras: las cifras van en la cabecera (`futbol/marcador_cifras.py`), que usa `cifras`.

El HTML del campo es uno solo y las dos orientaciones cambian de posición con CSS: sin JavaScript.

Lo usan Primera, Segunda y Liga F: reciben los datos ya normalizados (once, nombres, sistema e `incidencias`).
"""
from __future__ import annotations

import html
import re
import unicodedata

e = html.escape


# ------------------------------------------------------------------------------------------------------------ datos

def _k(n: str) -> str:
    """Clave de un nombre para casar el de las incidencias con el del once (sin tildes ni mayúsculas)."""
    t = "".join(c for c in unicodedata.normalize("NFKD", n or "") if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).casefold().strip()


def _min(mn) -> int:
    """«45'+2'» → 47, «62'» → 62 (para ordenar y para el reloj)."""
    n = [int(x) for x in re.findall(r"\d+", str(mn or ""))]
    return sum(n[:2]) if n else 0


def _etq(mn) -> str:
    """Cómo se escribe un minuto: «62'», «45+2'»."""
    n = re.findall(r"\d+", str(mn or ""))
    if not n:
        return ""
    return f"{n[0]}+{n[1]}'" if len(n) > 1 else f"{n[0]}'"


def _hex(c, defecto: str = "#888888") -> str:
    c = str(c or "")
    return c if re.fullmatch(r"#[0-9a-fA-F]{6}", c) else defecto


def _kit_bg(kit) -> str:
    """La equipación como fondo CSS (liso, rayas, franja o banda)."""
    base, sec, pat = _hex(kit[0]), _hex(kit[1]), kit[2] if len(kit) > 2 else "liso"
    if pat == "rayas":
        return f"repeating-linear-gradient(90deg,{base} 0 12.5%,{sec} 12.5% 25%)"
    if pat == "franja":
        return f"linear-gradient({base} 0 36%,{sec} 36% 58%,{base} 58%)"
    if pat == "banda":
        return f"linear-gradient(to top right,{base} 0 40%,{sec} 40% 60%,{base} 60%)"
    return base


# profundidad (0 = su portería, 100 = la contraria) de cada línea y separación de los jugadores de una línea
_SEP = {1: 0, 2: 40, 3: 30, 4: 24, 5: 18, 6: 15}


def _sitios(R, xi: dict, fm: dict) -> dict:
    """{lado: [(pid, pos, x, y, xv)]}: el sitio de cada titular. x y y en % del campo en horizontal, con el local atacando hacia la
    derecha; y crece de arriba abajo (el lateral izquierdo del local queda arriba); xv es la x en el campo vertical."""
    out = {}
    for sd in ("home", "away"):
        lines = R._lines(xi.get(sd, []), (fm or {}).get(sd))
        n = len(lines)
        res = []
        for li, line in enumerate(lines):
            prof = 6 if li == 0 else 20 + (li - 1) * (23 / max(n - 2, 1))
            profv = 5 if li == 0 else 17 + (li - 1) * (27 / max(n - 2, 1))     # en vertical, más separadas (caben los nombres)
            k = len(line)
            sep = _SEP.get(k, 14)
            for j, (pid, pos) in enumerate(line):
                y = 50 + (j - (k - 1) / 2) * sep
                res.append((pid, pos, prof if sd == "home" else 100 - prof, y if sd == "home" else 100 - y, profv if sd == "home" else 100 - profv))
        out[sd] = res
    return out


def _fmt_nota(v) -> str:
    return f"{v:.1f}".replace(".", ",")


def _etiquetas(R, xi, names, inc) -> dict:
    """El nombre corto de cada jugador del partido (titulares y suplentes), como en el resto de la ficha."""
    todos = [names.get(p, "") for sd in ("home", "away") for p, _ in xi.get(sd, [])]
    todos += [s[2] for s in inc.get("sub", [])] + [s[3] for s in inc.get("sub", [])]
    return R.lu_etiquetas([n for n in todos if n])


def _jugadores(R, xi, names, fm, inc, etq) -> list:
    """Los titulares, con sus goles, tarjetas, nota y, si los cambiaron, el minuto en que se retiraron y por quién."""
    sitios = _sitios(R, xi, fm)
    nota = inc.get("nota") or {}
    P: list[dict] = []
    slot: dict = {}      # (lado, clave del nombre) → el titular
    for sd in ("home", "away"):
        for pid, pos, x, y, xv in sitios[sd]:
            nom = names.get(pid, "") or ""
            p = {"sd": sd, "pid": pid, "name": nom, "pos": pos or "", "x": x, "y": y, "xv": xv, "sale": None, "entra": None}
            P.append(p)
            slot[(sd, _k(nom))] = p
    for mn, sd, ent, sal in sorted(inc.get("sub", []), key=lambda s: _min(s[0])):
        a = slot.get((sd, _k(sal)))
        if a is not None and a["sale"] is None:
            a["sale"], a["entra"] = mn, ent
    for p in P:
        n = p["name"]
        p["short"] = etq.get(n, n)
        p["nota"] = nota.get(n)
        p["gol"] = [t for _, t in R.inc_de(inc, "gol", p["sd"], n, [])]
        tj = R.inc_de(inc, "tj", p["sd"], n, [])
        p["tj"] = [c for c, _ in tj]
        # 26/12/2026: la roja desde el banquillo, ya cambiado (Fermín, Barça-Villarreal), no lo saca del campo
        p["exp"] = any(c == "R" and not (p["sale"] and _min(mn) > _min(p["sale"])) for c, mn in tj)
    return P


# ------------------------------------------------------------------------------------------------------------ piezas

def _jug_html(p: dict) -> str:
    sd = "h" if p["sd"] == "home" else "a"
    gk = " gk" if p["pos"] == "G" else ""
    href = f"#j/{R_pid(p['pid'])}" if p["pid"] != "" and p["pid"] is not None else ""
    tit = p["name"]
    if p["nota"] is not None:
        tit += f" · nota {_fmt_nota(p['nota'])}"
    if p["sale"]:
        tit += f" · cambiado en el {_etq(p['sale'])} por {p['entra']}"
    tag = "a" if href else "span"
    h = [f"<{tag} class='pc-p {sd}{gk}{' exp' if p.get('exp') else ''}' style='--x:{p['x']:.1f};--xv:{p['xv']:.1f};--y:{p['y']:.1f}'"
         + (f" href='{href}'" if href else "") + f" title='{e(tit, quote=True)}{' · ver su ficha' if href else ''}'>"]
    h.append("<i class='pc-sh'></i>")
    for i, tipo in enumerate(p["gol"]):
        h.append(f"<i class='pc-bl{' pp' if tipo == 'pp' else ''}' style='--i:{i}'></i>")
    for i, c in enumerate(p["tj"]):
        h.append(f"<i class='pc-cd {'r' if c == 'R' else 'y'}' style='--i:{i}'></i>")
    if p["nota"] is not None:
        v = p["nota"]
        h.append(f"<b class='pc-n {'hi' if v >= 7 else ('lo' if v < 6 else 'md')}'>{_fmt_nota(v)}</b>")
    if p["sale"]:
        h.append(f"<span class='pc-ig'><i></i>{_etq(p['sale'])}</span>")
    h.append(f"<span class='pc-nm'>{e(p['short'])}</span></{tag}>")
    return "".join(h)


def R_pid(x) -> str:
    try:
        return str(int(float(x)))
    except (TypeError, ValueError):
        return str(x)


def bloque_html(R, *, home: str, away: str, xi: dict, names: dict, fm: dict, inc: dict) -> str:
    """El bloque entero (sin título): el campo y «Los cambios». Vacío si no hay once de los dos."""
    from . import crests
    if not (xi and len(xi.get("home") or []) >= 9 and len(xi.get("away") or []) >= 9):
        return ""
    inc = inc or {"sub": [], "tj": {}, "gol": {}, "sale": {}, "ev": []}
    P = _jugadores(R, xi, names, fm or {}, inc, _etiquetas(R, xi, names, inc))
    kh, ka = crests.kits_for(home, away)
    gh, ga = R._gk_colors(kh, ka)
    estilo = f"--kh:{_kit_bg(kh)};--ka:{_kit_bg(ka)};--gh:{_hex(gh)};--ga:{_hex(ga)}"
    jug = "".join(_jug_html(p) for p in P)
    sist = lambda sd: (fm or {}).get(sd) or ""
    cab = (f"<div class='pc-tm'><span class='h'>{crests.img(home, 22)}<b>{e(R.nombres.corto(home))}</b><em>{e(str(sist('home')))}</em></span>"
           f"<span class='a'><em>{e(str(sist('away')))}</em><b>{e(R.nombres.corto(away))}</b>{crests.img(away, 22)}</span></div>")
    tv = lambda t, sd: f"<div class='pc-tv {sd}'>{crests.img(t, 22)}<b>{e(R.nombres.corto(t))}</b><em>{e(str(sist('home' if sd == 'h' else 'away')))}</em></div>"
    ley = ("<p class='pc-leg'><span><i class='pc-bl'></i>Gol</span><span><i class='pc-cd y'></i>Amarilla</span><span><i class='pc-cd r'></i>Roja</span>"
           + ("<span><b class='pc-n md'>7</b>Nota</span>" if any(p["nota"] is not None for p in P) else "")
           + "<span><i class='pc-en'></i>Cambiado (minuto)</span></p>")
    campo = (f"<div class='pc-pw'>{cab}{tv(away, 'a')}<div class='pc-pitch' role='group' aria-label='Los dos onces en el campo'><div class='pc-fi'>{jug}</div></div>{tv(home, 'h')}</div>")
    cam = R.lu_cambios(home, away, inc) if inc.get("sub") else ""
    return f"<div class='elp' style='{estilo}'><div class='pc-top{' dos' if cam else ''}'><div class='pc-fd'>{campo}{ley}</div>{cam}</div></div>"


# ------------------------------------------------------------------------------------------------------------ adaptadores

def _xg(r):
    """El xG de los tiros, el mismo que cita la crónica (21/12/2026); si no hay, el de la fuente."""
    try:
        from . import report as R
        return R.xg_tiros(r)
    except Exception:
        return getattr(r, "hxg", None), getattr(r, "axg", None)


def cifras(r, paradas: bool = False) -> list:
    """Las filas de cifras de un partido: (nombre, local, visitante, texto local, texto visitante). Salen las que traen dato."""
    g = lambda k: getattr(r, k, None)
    ok = lambda v: v is not None and v == v
    num = lambda v: f"{v:.0f}"
    dec = lambda v: f"{v:.1f}".replace(".", ",")
    pc = lambda v: f"{v:.0f}\u00a0%"
    pos = g("hposs")
    t_h = (g("hy") or 0) + (g("hr") or 0) if ok(g("hy")) else None
    t_a = (g("ay") or 0) + (g("ar") or 0) if ok(g("ay")) else None
    spec = [("Tiros", g("hs"), g("as_"), num), ("Tiros a puerta", g("hst"), g("ast"), num),
            ("Posesión", pos, (100 - pos) if ok(pos) else None, pc), ("Goles esperados (xG)", *_xg(r), dec),
            ("Córners", g("hc"), g("ac"), num), ("Faltas", g("hf"), g("af"), num), ("Tarjetas", t_h, t_a, num)]
    if paradas:
        spec.append(("Paradas", g("hsv"), g("asv"), num))
    out = []
    for lab, a, b, f in spec:
        if ok(a) and ok(b) and a is not None and b is not None:
            out.append((lab, float(a), float(b), f(a), f(b)))
    return out


def bloque_partido(R, r) -> str:
    """Primera y Segunda: el bloque de un partido jugado a partir de la base (once que jugó e incidencias)."""
    X = R.played_xi(r.match_id)
    if not (X[0] and X[0].get("home") and X[0].get("away")):
        return ""
    return bloque_html(R, home=r.home, away=r.away, xi=X[0], names=X[1], fm=X[2], inc=R.incidencias(r.match_id))


def bloque_lf(R, x, r: dict, inc: dict) -> str:
    """Liga F: el mismo bloque con los datos de ESPN que guarda ligaf.py (`r`) y las incidencias en el formato de Primera."""
    jug = r.get("jug") or []
    xi = {sd: [(j["pid"], j.get("pos") or "") for j in jug if j["s"] == s and j["tit"]] for sd, s in (("home", "h"), ("away", "a"))}
    fo = r.get("formacion") or {}
    return bloque_html(R, home=x.home, away=x.away, xi=xi, names={j["pid"]: j["j"] for j in jug},
                       fm={"home": fo.get("h"), "away": fo.get("a")}, inc=inc)


def seccion(R, cuerpo: str, mid: str, n=1) -> str:
    """El capítulo «Los onces» con su id (para el índice de apartados)."""
    s = R._cap(n, "Los onces", cuerpo, "ax-pc")
    return s.replace("<section class='axc ax-pc'", f"<section id='ap-{R.slug(mid)}-onces' class='axc ax-pc'", 1)


# ------------------------------------------------------------------------------------------------------------ CSS y JS

def _grass(orient: str) -> str:
    """El césped con sus líneas, como imagen de fondo (una sola vez en la página)."""
    if orient == "h":
        W, H = 760, 500
        M = lambda xm, ym: (20 + xm / 105 * 720, 22 + ym / 68 * 456)
        rr = 9.15 * 720 / 105
    else:
        W, H = 360, 540
        M = lambda xm, ym: (10 + ym / 68 * 340, 10 + (105 - xm) / 105 * 520)
        rr = 9.15 * 520 / 105
    pts = lambda ps: " ".join(f"{M(x, y)[0]:.1f},{M(x, y)[1]:.1f}" for x, y in ps)
    poly = lambda ps: f"<polygon points='{pts(ps)}'/>"
    rect = lambda x0, y0, x1, y1: poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    s = f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {W} {H}' preserveAspectRatio='none'><rect width='{W}' height='{H}' fill='#2f7a45'/>"
    for i in range(0, 15, 2):
        x0, x1 = i * 7.5, (i + 1) * 7.5
        s += f"<polygon points='{pts([(x0, 0), (x1, 0), (x1, 68), (x0, 68)])}' fill='#34854c'/>"
    cx, cy = M(52.5, 34)
    s += "<g stroke='rgba(255,255,255,.8)' stroke-width='1.8' fill='none'>" + rect(0, 0, 105, 68) + poly([(52.5, 0), (52.5, 68)])
    s += f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='{rr:.1f}'/>"
    for lado in (0, 1):
        f = (lambda x: x) if lado == 0 else (lambda x: 105 - x)
        s += rect(f(0), 13.84, f(16.5), 54.16) + rect(f(0), 24.84, f(5.5), 43.16)
        px, py = M(f(11), 34)
        s += f"<circle cx='{px:.1f}' cy='{py:.1f}' r='1.8' fill='#fff' stroke='none'/>"
    s += "</g></svg>"
    return s.replace("#", "%23").replace("<", "%3C").replace(">", "%3E")


_SHIRT_PTS = [(-9, -13), (-4, -14), (-2.4, -11.8), (0, -10.6), (2.4, -11.8), (4, -14), (9, -13), (15, -5), (10.5, -1), (9, -4), (9, 14), (-9, 14),
              (-9, -4), (-10.5, -1), (-15, -5)]
_CLIP = "polygon(" + ",".join(f"{(x + 15) / 30 * 100:.1f}% {(y + 14) / 28 * 100:.1f}%" for x, y in _SHIRT_PTS) + ")"
_FLECHA = ("url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 20 20'%3E%3Cpath d='M6 8.5l4 4 4-4' fill='none' "
           "stroke='%23fff' stroke-width='2.6' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E\")")

CSS = """
/* 25/12/2026 · «Los onces»: el once inicial de cada equipo en el campo y «Los cambios». futbol/partido_campo.py */
.elp { --pc-navy: #12263a; --pc-amb: #f0b23e; container-type: inline-size; min-width: 0; }
.pc-top { display: grid; grid-template-columns: minmax(0, 1fr); gap: 18px 24px; align-items: start; }
.pc-fd { min-width: 0; }
.pc-tm { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin: 0 0 8px; font: 700 12px var(--etiqueta, var(--display)); letter-spacing: .08em; text-transform: uppercase; color: var(--pc-navy); }
.pc-tm span { display: inline-flex; align-items: center; gap: 7px; min-width: 0; } .pc-tm b { font-weight: 700; } .pc-tm em { font-style: normal; font-weight: 500; color: var(--muted); letter-spacing: .04em; }
.pc-tv { display: none; align-items: center; gap: 7px; margin: 8px 0; font: 700 12px var(--etiqueta, var(--display)); letter-spacing: .08em; text-transform: uppercase; color: var(--pc-navy); } .pc-tv em { font-style: normal; font-weight: 500; color: var(--muted); }
.pc-pw { container-type: inline-size; max-width: 760px; margin: 0 auto; }
.pc-pitch { position: relative; width: 100%; aspect-ratio: 760 / 500; background: url("data:image/svg+xml,__GH__") center / 100% 100% no-repeat; box-shadow: 0 14px 30px -18px rgba(8,16,28,.7);
  --s: 5cqw; --nm: 12.5px; }
.pc-fi { position: absolute; left: 2.63%; right: 2.63%; top: 4.4%; bottom: 4.4%; }
.pc-p { position: absolute; left: calc(var(--x) * 1%); top: calc(var(--y) * 1%); width: var(--s); height: calc(var(--s) * .933); transform: translate(-50%, -50%); font-size: var(--s);
  display: block; color: #fff; text-decoration: none; border: 0; -webkit-tap-highlight-color: transparent; }
.pc-p:hover, .pc-p:focus-visible { z-index: 6; }
.pc-p::after { content: ""; position: absolute; inset: -8px -8px -22px; }   /* zona de toque de 44 px, nombre incluido */
.pc-p:focus-visible { outline: 3px solid var(--pc-amb); outline-offset: 4px; border-radius: 4px; }
.pc-sh { position: absolute; inset: 0; background: var(--kh); clip-path: __CLIP__; filter: none; }
.pc-p::before { content: ""; position: absolute; inset: 0; background: rgba(0,0,0,.55); clip-path: __CLIP__; transform: scale(1.07); z-index: -1; }
.pc-p.a .pc-sh { background: var(--ka); } .pc-p.gk.h .pc-sh { background: var(--gh); } .pc-p.gk.a .pc-sh { background: var(--ga); }
.pc-p:hover .pc-sh { transform: scale(1.1); } .pc-p.exp .pc-sh { opacity: .35; } .pc-sh { transition: transform .15s; }
.pc-nm { position: absolute; top: 100%; left: 50%; transform: translateX(-50%); margin-top: .2em; max-width: 9em; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  font: 700 var(--nm)/1.15 var(--display); color: #fff; text-shadow: 0 0 2px rgba(0,28,10,.95), 0 0 2px rgba(0,28,10,.95), 0 1px 3px rgba(0,28,10,.8); }
.pc-n { position: absolute; right: calc(var(--s) * -.38); bottom: calc(var(--s) * .08); min-width: calc(var(--s) * .56); height: calc(var(--s) * .46); padding: 0 calc(var(--s) * .08); box-sizing: border-box; display: grid; place-items: center; border-radius: calc(var(--s) * .24);
  background: #33415c; border: 1px solid #fff; font: 700 max(calc(var(--s) * .3), 9px)/1 var(--display); font-style: normal; color: #fff; }
.pc-n.hi { background: #1b7f45; } .pc-n.lo { background: #b3261e; }
.pc-p > .pc-ig { position: absolute; right: 56%; top: -.22em; display: flex; align-items: center; gap: .2em; padding: .1em .36em .1em .12em; white-space: nowrap; background: #fff; border-radius: 1em;
  font: 700 max(.3em, 9.5px)/1 var(--display); color: var(--pc-navy); box-shadow: 0 1px 3px rgba(0,0,0,.35); }
.pc-p > .pc-ig i, .pc-leg .pc-en { display: inline-block; width: 1.25em; height: 1.25em; border-radius: 50% !important; background: #d7261e __FLECHA__ center / 100% no-repeat; }
.pc-bl { display: inline-block; border-radius: 50% !important; background: radial-gradient(circle, var(--pc-navy) 0 27%, #fff 30%); box-shadow: inset 0 0 0 1.5px var(--pc-navy); }
.pc-bl.pp { background: radial-gradient(circle, #b3261e 0 27%, #fff 30%); box-shadow: inset 0 0 0 1.5px #b3261e; }
.pc-cd { display: inline-block; border-radius: 1.5px; box-shadow: 0 0 0 .5px rgba(0,0,0,.45); } .pc-cd.y { background: #f5c400; } .pc-cd.r { background: #d7261e; }
.pc-p > i.pc-bl { position: absolute; left: calc(-.46em - var(--i, 0) * .4em); bottom: -.05em; width: .46em; height: .46em; background-color: #fff; }
.pc-p > i.pc-cd { position: absolute; right: calc(-.25em - var(--i, 0) * .3em); top: -.4em; width: .24em; height: .34em; }
.pc-p > i.pc-cd.r { z-index: 2; }
.pc-leg { display: flex; flex-wrap: wrap; justify-content: center; gap: 6px 16px; margin: 10px 0 0; font: 700 11px var(--etiqueta, var(--display)); letter-spacing: .06em; text-transform: uppercase; color: var(--muted); }
.pc-leg span { display: inline-flex; align-items: center; gap: 6px; } .pc-leg .pc-bl { width: 15px; height: 15px; } .pc-leg .pc-cd { width: 9px; height: 13px; }
.pc-leg .pc-n { position: static; font-size: 9px; width: 17px; height: 17px; border-radius: 50%; padding: 0; } .pc-leg .pc-en { width: 15px; height: 15px; }
/* en estrecho, el campo se pone en vertical: el local abajo atacando hacia arriba */
@container (max-width: 559px) {
  .pc-pitch { aspect-ratio: 360 / 540; --s: 8.3cqw; --nm: 11px; max-width: 420px; margin: 0 auto; background-image: url("data:image/svg+xml,__GV__"); }
  .pc-fi { left: 2.78%; right: 2.78%; top: 1.85%; bottom: 1.85%; }
  .pc-p { left: calc(var(--y) * 1%); top: calc((100 - var(--xv)) * 1%); }
  .pc-nm { max-width: 6.2em; }
}
@container (max-width: 559px) { .pc-tm { display: none; } .pc-tv { display: flex; } }

/* «Los cambios»: debajo del campo; con sitio de sobra, a su derecha, en una columna */
.elp .lu-cb { margin: 0; }
@container (min-width: 960px) {
  .pc-top.dos { grid-template-columns: minmax(0, 1.6fr) minmax(300px, 1fr); }
  .pc-top.dos .pc-pw { max-width: 860px; }
  .pc-top.dos .lu-cb { border-top: 0; padding-top: 0; }
  .pc-top.dos .lu-cb-c { grid-template-columns: minmax(0, 1fr); gap: 14px; }
  .pc-top.dos .lu-cb li { grid-template-columns: 34px minmax(0, 1fr); row-gap: 1px; align-items: start; }
  .pc-top.dos .lu-cb li > b { grid-row: 1 / span 2; }
  html body .pc-top.dos .lu-cb li span { grid-column: 2; }
}
@media (max-width: 640px) {
  .elp .lu-cb li span { display: block; white-space: normal; overflow: visible; text-overflow: clip; overflow-wrap: anywhere; }
  .elp .lu-cb li span em { display: inline-block; margin-right: 5px; }
  .elp .lu-cb li span .lu-nb, .elp .lu-cb li span .lu-g, .elp .lu-cb li span .lu-ta, .elp .lu-cb li span .lu-tr { margin-left: 5px; }   /* en bloque se pierde el hueco de la fila */
  .elp .lu-cb li { align-items: start; }
}
""".replace("__GH__", _grass("h")).replace("__GV__", _grass("v")).replace("__CLIP__", _CLIP).replace("__FLECHA__", _FLECHA)
