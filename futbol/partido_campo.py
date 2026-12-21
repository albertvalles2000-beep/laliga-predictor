# -*- coding: utf-8 -*-
"""«El partido» (21/12/2026, boceto C «El partido sobre el campo», elegido por el usuario).

Un solo bloque en la ficha del partido jugado que funde lo que antes eran tres: «La línea del partido», «El partido en
cifras» y «Los onces». De arriba abajo:

  1. Los dos onces en el campo (local a la izquierda, visitante a la derecha; en el móvil, el campo en vertical con el local
     abajo), con la nota de cada jugador, sus goles y tarjetas y, si lo cambiaron, quién ocupa su sitio y desde qué minuto.
     Las cifras del partido, a un lado (debajo en el móvil).
  2. Un reloj de 0' a 90' (con el añadido) con los goles, tarjetas y cambios de cada equipo a su lado de la línea. Empieza en
     el final. Se arrastra (o con las flechas del teclado): cambian el marcador y el minuto, los goles y las tarjetas aparecen
     sobre las camisetas en su minuto y cada suplente ocupa el sitio del que sale. «Ver el partido» lo reproduce una vez.
  3. «Los cambios», que se iluminan según el minuto del reloj.

El HTML del campo es uno solo (cada jugador y cada suplente, con su minuto de entrada y de salida): el reloj solo muestra y
esconde. Las dos orientaciones (horizontal y vertical) comparten los mismos elementos y cambian de posición con CSS. El JS es
uno y compartido (delegación de eventos); cada ficha se engancha al montarse (`window.__secIni`) o, en las fichas cortas, al
llegar su bloque (`LabPC.init`). Los datos del reloj van en `data-pc`.

Lo usan Primera, Segunda y Liga F: reciben los datos ya normalizados (once, nombres, sistema e `incidencias`).
"""
from __future__ import annotations

import html
import json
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


def _jugadores(R, xi, names, fm, inc, pids, etq) -> list:
    """Todos los que pisan el campo: los titulares y, en el sitio del que sale, cada suplente."""
    sitios = _sitios(R, xi, fm)
    pk = {_k(n): v for n, v in (pids or {}).items() if isinstance(n, str)}
    pks = {(n[0], _k(n[1])): v for n, v in (pids or {}).items() if isinstance(n, tuple)}   # (lado, nombre): homónimos
    nota = inc.get("nota") or {}
    P: list[dict] = []
    slot: dict = {}      # clave del nombre → el jugador que ocupa ahora ese sitio
    for sd in ("home", "away"):
        for pid, pos, x, y, xv in sitios[sd]:
            nom = names.get(pid, "") or ""
            p = {"sd": sd, "pid": pid, "name": nom, "pos": pos or "", "x": x, "y": y, "xv": xv, "f": 0, "t": 999, "ent": None, "por": None}
            P.append(p)
            slot[(sd, _k(nom))] = p
    for mn, sd, ent, sal in sorted(inc.get("sub", []), key=lambda s: _min(s[0])):
        a = slot.get((sd, _k(sal)))
        if a is None:
            continue
        m = _min(mn)
        a["t"] = m
        p = {"sd": sd, "pid": pks.get((sd, _k(ent))) or pk.get(_k(ent), ""), "name": ent, "pos": a["pos"], "x": a["x"], "y": a["y"], "xv": a["xv"], "f": m, "t": 999, "ent": mn, "por": sal}
        P.append(p)
        slot[(sd, _k(ent))] = p
    for p in P:
        n = p["name"]
        p["short"] = etq.get(n, n)
        p["nota"] = nota.get(n)
        p["gol"] = [(_min(m), t) for m, t in R.inc_de(inc, "gol", p["sd"], n, [])]
        p["tj"] = [(c, _min(m)) for c, m in R.inc_de(inc, "tj", p["sd"], n, [])]
    return P


def _marcador_en(goles: list, hasta: int) -> tuple[int, int]:
    h = sum(1 for m, s, *_ in goles if s == "h" and m <= hasta)
    a = sum(1 for m, s, *_ in goles if s == "a" and m <= hasta)
    return h, a


def _nom_tip(etq: dict, n: str) -> str:
    """El nombre en la burbuja: entero, salvo los muy largos («Cheikh Ahmad Tidiane Thiam»), que van como en el campo."""
    n = n or ""
    return n if len(n) <= 22 else etq.get(n, n)


def _eventos(inc: dict, etq: dict) -> list[dict]:
    """Goles, tarjetas y cambios en orden: {m, s: «h»/«a», k: «g»/«a»/«r»/«s», t: el texto de la burbuja}."""
    lado = {"home": "h", "away": "a"}
    ev = []
    for x in inc.get("ev", []):
        m = _min(x.get("min"))
        mn = _etq(x.get("min"))
        k = x.get("tipo")
        if k in ("g", "pp"):
            s = lado.get(x.get("para") or "")
        else:
            s = lado.get(x.get("lado") or "")
        if s is None:
            continue
        q = x.get("quien") or ""
        if k == "g":
            t = f"{mn} · Gol de {q}" + (" (de penalti)" if x.get("pen") else "")
            ev.append({"m": m, "s": s, "k": "g", "t": t, "q": q})
        elif k == "pp":
            ev.append({"m": m, "s": s, "k": "g", "t": f"{mn} · Gol en propia puerta de {q}", "q": q})
        elif k == "A":
            ev.append({"m": m, "s": s, "k": "a", "t": f"{mn} · Amarilla a {q}"})
        elif k == "R":
            ev.append({"m": m, "s": s, "k": "r", "t": f"{mn} · " + (f"Segunda amarilla y roja a {q}" if x.get("doble") else f"Roja directa a {q}")})
        elif k == "sub":
            ev.append({"m": m, "s": s, "k": "s", "t": f"{mn} · Entra {_nom_tip(etq, q)} por {_nom_tip(etq, x.get('otro') or '')}"})
    orden = {"g": 0, "r": 1, "a": 2, "s": 3}
    ev.sort(key=lambda z: (z["m"], orden[z["k"]]))
    # marcador tras cada gol, para la burbuja
    h = a = 0
    for z in ev:
        if z["k"] == "g":
            if z["s"] == "h":
                h += 1
            else:
                a += 1
            z["t"] += f" ({h}–{a})"
    return ev


# ------------------------------------------------------------------------------------------------------------ piezas

def _jug_html(p: dict, uid: str) -> str:
    sd = "h" if p["sd"] == "home" else "a"
    gk = " gk" if p["pos"] == "G" else ""
    href = f"#j/{R_pid(p['pid'])}" if p["pid"] != "" and p["pid"] is not None else ""
    tit = p["name"]
    if p["nota"] is not None:
        tit += f" · nota {_fmt_nota(p['nota'])}"
    if p["ent"]:
        tit += f" · entra en el {_etq(p['ent'])} por {p['por']}"
    tag = "a" if href else "span"
    h = [f"<{tag} class='pc-p {sd}{gk}{' sub' if p['ent'] else ''}' style='--x:{p['x']:.1f};--xv:{p['xv']:.1f};--y:{p['y']:.1f}' data-f='{p['f']}' data-o='{p['t']}'"
         + (f" href='{href}'" if href else "") + f" title='{e(tit, quote=True)}{' · ver su ficha' if href else ''}'"
         + (" hidden" if p["f"] > 0 else "") + (f" data-r='{min(m for c, m in p['tj'] if c == 'R')}'" if any(c == 'R' for c, _ in p["tj"]) else "") + ">"]
    h.append("<i class='pc-sh'></i>")
    for i, (m, tipo) in enumerate(p["gol"]):
        h.append(f"<i class='pc-mk pc-bl{' pp' if tipo == 'pp' else ''}' data-at='{m}' style='--i:{i}'></i>")
    for i, (c, m) in enumerate(p["tj"]):
        h.append(f"<i class='pc-mk pc-cd {'r' if c == 'R' else 'y'}' data-at='{m}' style='--i:{i}'></i>")
    if p["nota"] is not None:
        v = p["nota"]
        h.append(f"<b class='pc-n {'hi' if v >= 7 else ('lo' if v < 6 else 'md')}'>{_fmt_nota(v)}</b>")
    if p["ent"]:
        h.append(f"<span class='pc-ig'><i>▲</i>{_etq(p['ent'])}</span>")
    h.append(f"<span class='pc-nm'>{e(p['short'])}</span></{tag}>")
    return "".join(h)


def R_pid(x) -> str:
    try:
        return str(int(float(x)))
    except (TypeError, ValueError):
        return str(x)


def _stats_html(rows: list) -> str:
    out = []
    for lab, a, b, fa, fb in rows:
        tot = (a + b) or 1
        out.append(f"<div class='pc-ms'><span class='v h{' w' if a > b else ''}'>{fa}</span><span class='l'>{e(lab)}</span>"
                   f"<span class='v a{' w' if b > a else ''}'>{fb}</span>"
                   f"<span class='b'><i class='h' style='width:{100 * a / tot:.1f}%'></i><i class='a' style='width:{100 * b / tot:.1f}%'></i></span></div>")
    return "".join(out)


def _marca_html(g: list) -> str:
    """Un botón del reloj: los eventos de un mismo minuto, lado y tipo."""
    z = g[0]
    n = f"<sup>{len(g)}</sup>" if len(g) > 1 else ""
    ic = {"g": "<i class='pc-bl'></i>", "a": "<i class='pc-cd y'></i>", "r": "<i class='pc-cd r'></i>", "s": "<i class='pc-sb'></i>"}[z["k"]]
    t = e("\n".join(x["t"] for x in g), quote=True)
    return f"<button type='button' class='pc-rk k-{z['k']}' data-at='{z['m']}' data-tip='{t}' aria-label='{t}' style='--pp:{{p:.4f}}'>{ic}{n}</button>"


def bloque_html(R, *, home: str, away: str, score, xi: dict, names: dict, fm: dict, inc: dict, stats: list, pids: dict) -> str:
    """El bloque entero (sin título): campo + cifras, reloj y «Los cambios». Vacío si no hay once de los dos."""
    from . import crests
    if not (xi and len(xi.get("home") or []) >= 9 and len(xi.get("away") or []) >= 9):
        return ""
    inc = inc or {"sub": [], "tj": {}, "gol": {}, "sale": {}, "ev": []}
    etq = _etiquetas(R, xi, names, inc)
    P = _jugadores(R, xi, names, fm or {}, inc, pids or {}, etq)
    ev = _eventos(inc, etq)
    fin = (int(score[0]), int(score[1])) if score else (0, 0)
    T = max([90] + [z["m"] for z in ev] + [p["f"] for p in P])
    T = min(T, 130)
    goles = [[z["m"], z["s"]] for z in ev if z["k"] == "g"]
    kh, ka = crests.kits_for(home, away)
    gh, ga = R._gk_colors(kh, ka)
    estilo = f"--kh:{_kit_bg(kh)};--ka:{_kit_bg(ka)};--gh:{_hex(gh)};--ga:{_hex(ga)}"
    # el campo
    jug = "".join(_jug_html(p, "") for p in P)
    sist = lambda sd: (fm or {}).get(sd) or ""
    cab = (f"<div class='pc-tm'><span class='h'>{crests.img(home, 22)}<b>{e(R.nombres.corto(home))}</b><em>{e(str(sist('home')))}</em></span>"
           f"<span class='a'><em>{e(str(sist('away')))}</em><b>{e(R.nombres.corto(away))}</b>{crests.img(away, 22)}</span></div>")
    tv = lambda t, sd: f"<div class='pc-tv {sd}'>{crests.img(t, 22)}<b>{e(R.nombres.corto(t))}</b><em>{e(str(sist('home' if sd == 'h' else 'away')))}</em></div>"
    ley = ("<p class='pc-leg'><span><i class='pc-bl'></i>Gol</span><span><i class='pc-cd y'></i>Amarilla</span><span><i class='pc-cd r'></i>Roja</span>"
           "<span><b class='pc-n md'>7</b>Nota</span><span><i class='pc-en'>▲</i>Entra (minuto)</span></p>")
    campo = (f"<div class='pc-pw'>{cab}{tv(away, 'a')}<div class='pc-pitch' role='group' aria-label='Los dos onces en el campo'><div class='pc-fi'>{jug}</div></div>{tv(home, 'h')}</div>")
    cif = (f"<aside class='pc-st' aria-label='Cifras del partido'><small class='pc-fin'>Al final del partido</small><div class='pc-sth'><span class='h'>{crests.img(home, 22)}<b>{e(R.nombres.corto(home))}</b></span>"
           f"<span class='a'><b>{e(R.nombres.corto(away))}</b>{crests.img(away, 22)}</span></div>{_stats_html(stats)}</aside>" if stats else "")
    # el reloj
    filas = {"h": [], "a": []}
    grupos: dict = {}
    for z in ev:
        grupos.setdefault((z["s"], z["m"], z["k"]), []).append(z)
    for (s, m, k), g in sorted(grupos.items(), key=lambda kv: (kv[0][1], kv[0][2])):
        filas[s].append(_marca_html(g).replace("{p:.4f}", f"{m / T:.4f}"))
    ticks = "".join(f"<span class='pc-tk{' ht' if m == 45 else ''}' style='--pp:{m / T:.4f}'>{m}'</span>" for m in (0, 15, 30, 45, 60, 75, 90) if m <= T)
    play = "<svg viewBox='0 0 16 16' aria-hidden='true'><path d='M3 1.5v13l11-6.5z' fill='currentColor'/></svg>"
    crh, cra = crests.img(home, 18), crests.img(away, 18)
    reloj = (f"<div class='pc-ctl'><div class='pc-row'><button type='button' class='pc-play'>{play}<span>Ver el partido</span></button>"
             f"<p class='pc-cap' aria-live='polite'><small>Ahora</small><span class='pc-ct'>Final · {fin[0]}–{fin[1]}</span><span class='pc-ce'></span></p></div>"
             f"<p class='pc-key'><span>{crh}{e(R.nombres.corto(home))} arriba</span><span>{e(R.nombres.corto(away))} abajo{cra}</span></p>"
             f"<div class='pc-trk'><div class='pc-mr h'>{''.join(filas['h'])}</div>"
             f"<div class='pc-sl'><i class='pc-hl' style='--pp:{45 / T:.4f}'></i><input type='range' min='0' max='{T}' step='1' value='{T}' aria-label='Minuto del partido'></div>"
             f"<div class='pc-tks'>{ticks}</div><div class='pc-mr a'>{''.join(filas['a'])}</div></div></div>")
    if not ev:        # sin goles, tarjetas ni cambios no hay nada que recorrer: solo el campo y las cifras
        reloj = ""
    cam = R.lu_cambios(home, away, inc) if inc.get("sub") else ""
    datos = e(json.dumps({"T": T, "f": list(fin), "g": goles, "d": 45, "ok": int(len(goles) == fin[0] + fin[1])}, separators=(",", ":")), quote=True)
    return (f"<div class='elp' style='{estilo}' data-pc='{datos}'><div class='pc-top'><div class='pc-fd'>{campo}{ley}</div>{cif}</div>"
            f"{reloj}{cam}</div>")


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
    """Primera y Segunda: el bloque de un partido jugado a partir de la base (once que jugó, incidencias y cifras)."""
    X = R.played_xi(r.match_id)
    if not (X[0] and X[0].get("home") and X[0].get("away")):
        return ""
    ps = R.db.query("SELECT player, player_id, side FROM player_stats WHERE match_id=?", (r.match_id,))
    pids = {n: R_pid(i) for n, i in zip(ps.player, ps.player_id) if i == i}
    pids.update({(sd, n): R_pid(i) for n, i, sd in zip(ps.player, ps.player_id, ps.side) if i == i})
    return bloque_html(R, home=r.home, away=r.away, score=(int(r.fthg), int(r.ftag)), xi=X[0], names=X[1], fm=X[2],
                       inc=R.incidencias(r.match_id), stats=cifras(r), pids=pids)


def bloque_lf(R, x, r: dict, inc: dict) -> str:
    """Liga F: el mismo bloque con los datos de ESPN que guarda ligaf.py (`r`) y las incidencias en el formato de Primera."""
    jug = r.get("jug") or []
    xi = {sd: [(j["pid"], j.get("pos") or "") for j in jug if j["s"] == s and j["tit"]] for sd, s in (("home", "h"), ("away", "a"))}
    fo = r.get("formacion") or {}
    return bloque_html(R, home=x.home, away=x.away, score=(int(x.fthg), int(x.ftag)), xi=xi, names={j["pid"]: j["j"] for j in jug},
                       fm={"home": fo.get("h"), "away": fo.get("a")}, inc=inc, stats=cifras(x, paradas=True), pids={j["j"]: R_pid(j["pid"]) for j in jug})


def seccion(R, cuerpo: str, mid: str, n=1) -> str:
    """El capítulo «El partido» con su id (para el índice de apartados)."""
    s = R._cap(n, "El partido", cuerpo, "ax-pc")
    return s.replace("<section class='axc ax-pc'", f"<section id='ap-{R.slug(mid)}-partido' class='axc ax-pc'", 1)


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
_MASK_SUB = ("url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 20 20'%3E%3Cpath d='M5 8h9l-3-3M15 12H6l3 3' fill='none' "
             "stroke='%23000' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E\")")

CSS = """
/* 21/12/2026 · «El partido» (boceto C, «El partido sobre el campo»): los onces en el campo, las cifras al lado, el reloj y «Los cambios». futbol/partido_campo.py */
.elp { --pc-h: var(--ch, #f2c200); --pc-a: var(--ca, #0067b1); --pc-navy: #12263a; --pc-amb: #f0b23e; display: grid; gap: 18px; min-width: 0; }
.pc-top { display: grid; grid-template-columns: minmax(0, 1fr) 270px; gap: 22px; align-items: start; }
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
.pc-p[hidden], .pc-mk[hidden] { display: none !important; }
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
.pc-p > .pc-ig { position: absolute; right: 52%; top: -.16em; display: flex; align-items: center; gap: .2em; padding: .14em .3em .14em .24em; white-space: nowrap; background: #fff; border-radius: .4em;
  font: 700 max(.31em, 9.5px)/1 var(--display); color: var(--pc-navy); box-shadow: 0 1px 3px rgba(0,0,0,.35); }
.pc-p > .pc-ig i { font-style: normal; color: #1e7a3c; font-size: .8em; }
.pc-bl { display: inline-block; border-radius: 50%; background: radial-gradient(circle, var(--pc-navy) 0 27%, #fff 30%); box-shadow: inset 0 0 0 1.5px var(--pc-navy); }
.pc-bl.pp { background: radial-gradient(circle, #b3261e 0 27%, #fff 30%); box-shadow: inset 0 0 0 1.5px #b3261e; }
.pc-cd { display: inline-block; border-radius: 1.5px; box-shadow: 0 0 0 .5px rgba(0,0,0,.45); } .pc-cd.y { background: #f5c400; } .pc-cd.r { background: #d7261e; }
.pc-p > i.pc-bl { position: absolute; left: calc(-.46em - var(--i, 0) * .4em); bottom: -.05em; width: .46em; height: .46em; background-color: #fff; }
.pc-p > i.pc-cd { position: absolute; right: calc(-.25em - var(--i, 0) * .3em); top: -.4em; width: .24em; height: .34em; }
.pc-p > i.pc-cd.r { z-index: 2; }
.pc-sb { display: inline-block; width: 1em; height: 1em; background: currentColor; -webkit-mask: __MASK__ center / contain no-repeat; mask: __MASK__ center / contain no-repeat; }
.pc-leg { display: flex; flex-wrap: wrap; justify-content: center; gap: 6px 16px; margin: 10px 0 0; font: 700 11px var(--etiqueta, var(--display)); letter-spacing: .06em; text-transform: uppercase; color: var(--muted); }
.pc-leg span { display: inline-flex; align-items: center; gap: 6px; } .pc-leg .pc-bl { width: 15px; height: 15px; } .pc-leg .pc-cd { width: 9px; height: 13px; }
.pc-leg .pc-n { position: static; font-size: 9px; width: 17px; height: 17px; border-radius: 50%; padding: 0; } .pc-leg .pc-en { font-style: normal; display: inline-flex; align-items: center; padding: 2px 5px; border-radius: 6px; box-shadow: 0 0 0 1px rgba(0,0,0,.25); color: #1e7a3c; font-size: 8px; }
/* en estrecho, el campo se pone en vertical: el local abajo atacando hacia arriba */
@container (max-width: 559px) {
  .pc-pitch { aspect-ratio: 360 / 540; --s: 8.3cqw; --nm: 11px; max-width: 420px; margin: 0 auto; background-image: url("data:image/svg+xml,__GV__"); }
  .pc-fi { left: 2.78%; right: 2.78%; top: 1.85%; bottom: 1.85%; }
  .pc-p { left: calc(var(--y) * 1%); top: calc((100 - var(--xv)) * 1%); }
  .pc-nm { max-width: 6.2em; }
}
@container (max-width: 559px) { .pc-tm { display: none; } .pc-tv { display: flex; } }

/* cifras */
.pc-st { background: #fff; padding: 6px 14px 8px; box-shadow: var(--shadow, 0 1px 0 rgba(18,38,58,.08), 0 14px 30px -22px rgba(18,38,58,.45)); min-width: 0; }
.pc-fin { display: block; margin: 8px 0 0; font: 700 10.5px var(--etiqueta, var(--display)); letter-spacing: .12em; text-transform: uppercase; color: var(--muted); text-align: left; }
.pc-sth { display: flex; justify-content: space-between; gap: 8px; padding: 6px 0 2px; }
.pc-sth span { display: inline-flex; align-items: center; gap: 6px; min-width: 0; padding-top: 6px; border-top: 3px solid var(--pc-h); } .pc-sth span.a { border-top-color: var(--pc-a); flex-direction: row; justify-content: flex-end; }
.pc-sth b { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font: 700 12px var(--display); color: var(--pc-navy); }
.pc-ms { display: grid; grid-template-columns: 1fr auto 1fr; grid-template-areas: "h l a" "b b b"; align-items: end; row-gap: 5px; padding: 11px 0 10px; border-top: 1px solid var(--line, #dfe5ec); }
.pc-ms:first-of-type { border-top: 0; }
.pc-ms .v { font: 400 27px/1 var(--titular, var(--display)); letter-spacing: .01em; color: #74808d; font-variant-numeric: tabular-nums; } .pc-ms .v.h { grid-area: h; justify-self: start; } .pc-ms .v.a { grid-area: a; justify-self: end; }
.pc-ms .v.w { color: var(--pc-navy); }
.pc-ms .l { grid-area: l; align-self: center; text-align: center; font: 700 11px var(--etiqueta, var(--display)); letter-spacing: .09em; text-transform: uppercase; color: var(--muted); padding: 0 6px; }
.pc-ms .b { grid-area: b; display: flex; gap: 3px; height: 10px; } .pc-ms .b i { display: block; height: 100%; } .pc-ms .b i.h { background: var(--pc-h); } .pc-ms .b i.a { background: var(--pc-a); }
/* reloj */
.pc-ctl { padding-top: 14px; border-top: 1px solid var(--line, #dfe5ec); }
.pc-row { display: flex; align-items: center; gap: 14px; }
.pc-play { flex: none; display: inline-flex; align-items: center; gap: 9px; min-height: 46px; padding: 0 18px 0 14px; background: var(--pc-navy); color: #fff; border: 0; border-radius: 0; cursor: pointer;
  font: 700 12.5px var(--etiqueta, var(--display)); letter-spacing: .1em; text-transform: uppercase; box-shadow: inset 0 -3px 0 var(--pc-amb); }
.pc-play svg { width: 16px; height: 16px; } .pc-play:hover { background: #1b3550; } .pc-play:focus-visible, .pc-rk:focus-visible, .pc-sl input:focus-visible { outline: 3px solid var(--pc-amb); outline-offset: 3px; }
.pc-cap { flex: 1; min-width: 0; margin: 0; font: 600 15.5px/1.35 var(--display); color: var(--pc-navy); text-align: left; }
.pc-cap small { display: block; font: 700 10.5px var(--etiqueta, var(--display)); letter-spacing: .12em; text-transform: uppercase; color: var(--muted); }
.pc-ct { display: block; font: 400 24px/1.1 var(--titular, var(--display)); letter-spacing: .02em; color: var(--pc-navy); }
.pc-ce { display: block; white-space: pre-line; min-height: 1.35em; font: 500 13.5px/1.35 var(--display); color: var(--muted); }
.pc-key { display: flex; justify-content: space-between; gap: 10px; margin: 8px 0 0; font: 700 10.5px var(--etiqueta, var(--display)); letter-spacing: .08em; text-transform: uppercase; color: var(--muted); text-align: left; }
.pc-key span { display: inline-flex; align-items: center; gap: 6px; } .pc-key img { width: 18px; height: 18px; object-fit: contain; }
.pc-trk { position: relative; margin-top: 4px; --pad: 14px; padding: 0 4px; }
.pc-mr { position: relative; height: var(--rh, 44px); }
.pc-rk { position: absolute; width: 32px; height: 32px; margin-left: -16px; display: grid; place-items: center; padding: 0; border-radius: 50%; background: #fff; border: 2px solid var(--c); color: var(--pc-navy);
  box-shadow: 0 2px 6px rgba(18,38,58,.25); opacity: .45; transition: opacity .2s, transform .15s; cursor: pointer; left: calc(var(--pad) + (100% - 2 * var(--pad)) * var(--pp)); }
.pc-rk::after { content: ""; position: absolute; inset: -6px; }
.pc-rk.past { opacity: 1; } .pc-rk:hover { transform: scale(1.12); opacity: 1; }
.pc-mr.h .pc-rk { --c: var(--pc-h); bottom: calc(var(--lv, 0) * 38px); } .pc-mr.a .pc-rk { --c: var(--pc-a); top: calc(var(--lv, 0) * 38px); }
html body .pc-rk { border-radius: 50% !important; }
.pc-rk.k-g { width: 38px; height: 38px; margin-left: -19px; }
.pc-rk .pc-bl { width: 22px; height: 22px; } .pc-rk .pc-cd { width: 11px; height: 15px; } .pc-rk .pc-sb { width: 18px; height: 18px; }
.pc-rk sup { position: absolute; top: -6px; right: -6px; min-width: 17px; height: 17px; display: grid; place-items: center; background: var(--pc-navy); color: #fff; border-radius: 9px; font: 700 10px var(--display); }
.pc-sl { position: relative; height: 44px; display: flex; align-items: center; }
.pc-sl input { width: 100%; height: 44px; margin: 0; background: none; -webkit-appearance: none; appearance: none; cursor: pointer; --f: 100%; position: relative; z-index: 1; }
.pc-sl input::-webkit-slider-runnable-track { height: 10px; background: linear-gradient(90deg, var(--pc-navy) var(--f), #d3dce6 var(--f)); border-radius: 5px; }
.pc-sl input::-moz-range-track { height: 10px; background: #d3dce6; border-radius: 5px; } .pc-sl input::-moz-range-progress { height: 10px; background: var(--pc-navy); border-radius: 5px; }
.pc-sl input::-webkit-slider-thumb { -webkit-appearance: none; width: 28px; height: 28px; margin-top: -9px; border-radius: 50%; background: var(--pc-amb); border: 4px solid var(--pc-navy); box-shadow: 0 3px 8px rgba(18,38,58,.45); }
.pc-sl input::-moz-range-thumb { width: 20px; height: 20px; border-radius: 50%; background: var(--pc-amb); border: 4px solid var(--pc-navy); }
.pc-hl { position: absolute; top: 4px; bottom: 4px; width: 0; border-left: 2px dashed rgba(240,178,62,.95); z-index: 2; pointer-events: none; left: calc(var(--pad) + (100% - 2 * var(--pad)) * var(--pp)); }
.pc-tks { position: relative; height: 18px; }
.pc-tk { position: absolute; top: 0; transform: translateX(-50%); font: 500 10.5px var(--display); color: #7c8896; left: calc(var(--pad) + (100% - 2 * var(--pad)) * var(--pp)); white-space: nowrap; }
.pc-tk.ht { font-weight: 700; color: var(--pc-navy); } .pc-tk.ht::after { content: " · descanso"; }
/* «Los cambios» se ilumina con el reloj */
.elp .lu-cb { margin: 0; }
.elp.pc-js .lu-cb li { transition: opacity .2s; } .elp.pc-js .lu-cb li:not(.on) { opacity: .38; }
.pc-tip { position: fixed; z-index: 90; left: 0; top: 0; max-width: 270px; padding: 8px 11px; background: #12263a; color: #fff; font: 500 13px/1.45 var(--display); white-space: pre-line; border-bottom: 3px solid #f0b23e;
  box-shadow: 0 10px 24px -8px rgba(0,0,0,.5); opacity: 0; pointer-events: none; transition: opacity .12s; text-align: left; } .pc-tip.on { opacity: 1; }
@media (prefers-reduced-motion: no-preference) {
  .pc-mk:not([hidden]) { animation: pc-pop .28s backwards; } .pc-p.sub:not([hidden]) { animation: pc-in .3s backwards; }
  @keyframes pc-pop { from { transform: scale(.2); opacity: 0; } } @keyframes pc-in { from { opacity: 0; transform: translate(-50%, -50%) scale(.6); } }
}
@media (max-width: 860px) { .pc-top { grid-template-columns: minmax(0, 1fr); } }
/* móvil: campo, reloj, cifras y cambios (el reloj pegado al campo para verlos a la vez al arrastrar) */
@media (max-width: 640px) {
  .elp .pc-top { display: contents; } .elp .pc-fd { order: 1; } .elp .pc-ctl { order: 2; } .elp .pc-st { order: 3; } .elp .lu-cb { order: 4; }
  .elp .lu-cb li span { display: block; white-space: normal; overflow: visible; text-overflow: clip; overflow-wrap: anywhere; }
  .elp .lu-cb li span em { display: inline-block; margin-right: 5px; }
  .elp .lu-cb li span .lu-nb, .elp .lu-cb li span .lu-g, .elp .lu-cb li span .lu-ta, .elp .lu-cb li span .lu-tr { margin-left: 5px; }   /* en bloque se pierde el hueco de la fila */
  .elp .lu-cb li { align-items: start; }
}
@media (max-width: 640px) {
  .pc-row { flex-wrap: wrap; } .pc-cap { flex-basis: 100%; order: 3; } .pc-ms .v { font-size: 25px; }
  .pc-trk { padding: 0; } .pc-key { font-size: 10px; }
}
""".replace("__GH__", _grass("h")).replace("__GV__", _grass("v")).replace("__CLIP__", _CLIP).replace("__MASK__", _MASK_SUB)

JS = r"""<script>
(() => {   /* 21/12/2026 · «El partido»: el reloj, uno solo para todas las fichas (delegación de eventos); cada ficha se engancha al montarse */
  const ST = new WeakMap(); let tip = null, tt = 0;
  const $ = (r, s) => [...r.querySelectorAll(s)];
  const pad = n => n;
  function layout(root) {      /* los iconos del reloj que se pisan, uno encima de otro (depende del ancho) */
    const s = ST.get(root); if (!s) return;
    const px = parseFloat(getComputedStyle(s.trk).getPropertyValue("--pad")) || 18, T = s.D.T;
    s.filas.forEach(row => {
      const w = row.clientWidth; if (!w) return;
      const ks = [...row.children].filter(k => k.classList.contains("pc-rk")).sort((a, b) => +a.dataset.at - +b.dataset.at), ult = [];
      ks.forEach(k => {
        const cx = px + (w - 2 * px) * (+k.dataset.at / T), ancho = k.offsetWidth || 32, ini = cx - ancho / 2;
        let l = 0; while (ult[l] !== undefined && ini < ult[l] + 5) l++;
        ult[l] = ini + ancho; k.style.setProperty("--lv", l);
      });
      row.style.setProperty("--rh", (Math.max(ult.length, 1) * 38 + 6) + "px");
    });
  }
  function init(top) {
    const base = top && top.querySelectorAll ? top : document;
    const raices = base.matches && base.matches(".elp") ? [base] : $(base, ".elp");
    raices.forEach(root => {
      if (ST.has(root) || !root.querySelector(".pc-sl input")) return;
      let D; try { D = JSON.parse(root.dataset.pc); } catch (e) { return; }
      const s = { D, m: D.T, timer: null, trk: root.querySelector(".pc-trk"), inp: root.querySelector(".pc-sl input"), ct: root.querySelector(".pc-ct"), ce: root.querySelector(".pc-ce"),
        btn: root.querySelector(".pc-play"), pls: $(root, ".pc-p"), mks: $(root, ".pc-mk"), cc: $(root, ".lu-cb li[data-at]"), rk: $(root, ".pc-rk"), filas: $(root, ".pc-mr") };
      s.lab = s.btn.querySelector("span");
      ST.set(root, s); root.classList.add("pc-js");
      render(root, D.T);
      if ("ResizeObserver" in window) new ResizeObserver(() => layout(root)).observe(s.trk); else layout(root);
    });
  }
  function render(root, m) {
    const s = ST.get(root), D = s.D; m = Math.max(0, Math.min(D.T, +m || 0)); s.m = m;
    let h = 0, a = 0; D.g.forEach(g => { if (g[0] <= m) g[1] === "h" ? h++ : a++; });
    if (m >= D.T) { h = D.f[0]; a = D.f[1]; }
    const sc = h + "–" + a;
    /* si la narración no trae todos los goles, a mitad de partido no se enseña un marcador que sería falso */
    s.ct.textContent = m === 0 ? "Inicio" + (D.ok ? " · 0–0" : "") : m >= D.T ? "Final · " + sc : m + "'" + (D.ok ? " · " + sc : "");
    s.pls.forEach(p => { p.hidden = !(m >= +p.dataset.f && m < +p.dataset.o); if (p.dataset.r) p.classList.toggle("exp", m >= +p.dataset.r); });
    s.mks.forEach(k => { k.hidden = m < +k.dataset.at; });
    s.cc.forEach(c => c.classList.toggle("on", m >= +c.dataset.at));
    s.rk.forEach(k => k.classList.toggle("past", m >= +k.dataset.at));
    let ult = null; s.rk.forEach(k => { if (+k.dataset.at <= m && (ult === null || +k.dataset.at >= ult)) ult = +k.dataset.at; });
    s.ce.textContent = ult === null ? "Salen los onces iniciales" : s.rk.filter(k => +k.dataset.at === ult).map(k => k.dataset.tip).join("\n");
    s.inp.value = m; s.inp.style.setProperty("--f", (m / D.T * 100) + "%");
    s.inp.setAttribute("aria-valuetext", (m >= D.T ? "Final" : "Minuto " + m) + (D.ok || m >= D.T ? ", marcador " + sc : ""));
  }
  function stop(s) { if (s.timer) { clearInterval(s.timer); s.timer = null; } s.lab.textContent = "Ver el partido"; }
  function show(el) {
    const t = el.getAttribute("data-tip"); if (!t) return;
    if (!tip) { tip = document.createElement("div"); tip.className = "pc-tip"; tip.setAttribute("aria-hidden", "true"); document.body.appendChild(tip); }
    tip.textContent = t; tip.classList.add("on");
    const r = el.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
    let y = r.top - h - 10; if (y < 8) y = r.bottom + 10;
    tip.style.left = Math.max(8, Math.min(innerWidth - w - 8, r.left + r.width / 2 - w / 2)) + "px"; tip.style.top = y + "px";
  }
  const hide = () => { if (tip) tip.classList.remove("on"); };
  document.addEventListener("input", ev => {
    const i = ev.target.closest && ev.target.closest(".pc-sl input"); if (!i) return;
    const root = i.closest(".elp"), s = ST.get(root); if (!s) return; stop(s); render(root, i.value);
  });
  document.addEventListener("click", ev => {
    const t = ev.target.closest ? ev.target : null; if (!t) return;
    const b = t.closest(".pc-play");
    if (b) {
      const root = b.closest(".elp"), s = ST.get(root); if (!s) return;
      if (s.timer) { stop(s); return; }
      let m = s.m >= s.D.T ? 0 : s.m; render(root, m); s.lab.textContent = "Parar";
      s.timer = setInterval(() => { m++; render(root, m); if (m >= s.D.T) stop(s); }, 130);
      return;
    }
    const k = t.closest(".pc-rk");
    if (k) {
      const root = k.closest(".elp"), s = ST.get(root); if (s) { stop(s); render(root, k.dataset.at); }
      show(k); clearTimeout(tt); tt = setTimeout(hide, 3500); return;
    }
    if (!t.closest("[data-tip]")) hide();
  });
  document.addEventListener("pointerover", ev => { if (ev.pointerType === "touch") return; const el = ev.target.closest && ev.target.closest(".elp [data-tip]"); if (el) show(el); });
  document.addEventListener("pointerout", ev => { if (ev.target.closest && ev.target.closest(".elp [data-tip]")) hide(); });
  document.addEventListener("focusin", ev => { const el = ev.target.closest && ev.target.closest(".pc-rk"); if (el) show(el); });
  document.addEventListener("focusout", ev => { if (ev.target.closest && ev.target.closest(".pc-rk")) hide(); });
  addEventListener("scroll", hide, { passive: true });
  window.LabPC = { init, render: (root, m) => { if (ST.has(root)) render(root, m); } };
  init(document); (window.__secIni = window.__secIni || []).push(init);      /* fichas que se montan al abrirlas */
})();
</script>"""
