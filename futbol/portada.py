"""Portada común «Al Segundo Palo» (hasta el 17/12/2026, «El Laboratorio»): lo más visual de cada sección en una sola página.

Lee los resúmenes que deja cada panel al generarse (data/portada.json y data/segunda/portada.json), los datos de
Liga F, la lista de la quiniela y las noticias ya recogidas. No descarga nada por su cuenta.
"""
from __future__ import annotations

import html
import json
import re
import sqlite3
import urllib.parse

import numpy as np
import pandas as pd

from . import config, crests, nombres
from .jornada_resumen import resalta as _jr_res
from . import tema as _tema
from .tema import pleg as _pleg   # lo secundario, plegado (20/12/2026)

OUT = config.ROOT / "reports" / "portada" / "panel.html"
FOTOS_USADAS: set = set()   # fotos de estadio que usa la portada (se publican con ella)
e = html.escape
TZ = "Europe/Madrid"
def _nc(t: str, lg: str) -> str:
    """Nombre corto en listados y marcadores (Barça, Atlético); Liga F, sin «Femenino» (11/12/2026)."""
    if lg in ("1", "2", "q"):
        return nombres.corto(t)
    from .ligaf_panel import _corto as _lfc      # Liga F: los mismos cortos que su panel (Barça, Atlético, Logroño, Dépor…)
    return _lfc(str(t).replace(" Femenino", ""))


LG = {"1": ("Primera", "#12263a"), "2": ("Segunda", "#0d3a4a"), "f": ("Liga F", "#5b3a8c"), "q": ("Quiniela", "#d50f25")}
TK_C = {"1": "#f0b23e", "2": "#3fc1c9", "f": "#c9b3f2"}   # etiqueta de liga sobre el marcador oscuro (contraste ≥ 4,5)


def pct(v) -> str:
    return f"{100 * v:.0f}%"


def _pct3(p) -> tuple[int, int, int]:
    """Los tres porcentajes del 1X2 en enteros que suman 100 (no 81/12/8)."""
    from .ligaf import pct3
    return pct3(*[float(v) for v in p[:3]])


def _load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


LOGOS = {"1": ("https://a.espncdn.com/i/leaguelogos/soccer/500/15.png", "LALIGA EA SPORTS"),
         "2": ("https://a.espncdn.com/i/leaguelogos/soccer/500/107.png", "LALIGA HYPERMOTION")}


def league_logo(lg: str) -> str:
    """Logotipo de la competición (ESPN) recortado y reducido, en data URI; se descarga una vez a data/logos/."""
    import base64
    import io
    if lg not in LOGOS:
        return ""
    path = config.ROOT / "data" / "logos" / f"liga-{lg}.png"
    if not path.exists():
        try:
            import requests
            from PIL import Image
            r = requests.get(LOGOS[lg][0], headers={"User-Agent": "laliga-predictor/0.1 (proyecto personal)"}, timeout=20)
            r.raise_for_status()
            im = Image.open(io.BytesIO(r.content)).convert("RGBA")
            im = im.crop(im.getbbox())
            im.thumbnail((360, 160))
            path.parent.mkdir(parents=True, exist_ok=True)
            im.save(path, "PNG", optimize=True)
        except Exception:
            return ""
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def _url(lg: str, frag: str = "") -> str:
    u = config.PANEL_URLS.get(lg, "")
    return u + (f"#{frag}" if u and frag else "")


def _ts(x) -> pd.Timestamp:
    t = pd.Timestamp(x)
    return t.tz_localize(TZ) if t.tzinfo is None else t.tz_convert(TZ)


def _ligaf():
    from . import ligaf
    df = pd.read_json(ligaf.DIR / "partidos.json", orient="records")
    df["date"] = pd.to_datetime(df.date, utc=True).dt.tz_convert(TZ)
    cr = _load(ligaf.DIR / "crests.json") or {}
    st = _load(ligaf.DIR / "clasificacion.json") or []
    return ligaf, df, cr, st


def _fondo_oscuro(c: str, alt: str) -> str:
    """El color del club si aguanta texto blanco encima; si es claro (Tenerife, Madrid…), el de la liga."""
    try:
        r, g, b = (int(c.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
        lin = lambda v: v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
        return c if 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b) < 0.35 else alt
    except Exception:
        return alt


_TV: dict = {}


def build() -> str:
    from .report import CSS, _day_label, league_switch, stadium_svg, slug, RELDATE_JS, appbar_html, site_footer, es_decimals
    from .report_quiniela import _q_jornadas, jornada_actual
    now = pd.Timestamp.now(tz=TZ)
    P1 = _load(config.ROOT / "data" / "portada.json") or {}
    P2 = _load(config.ROOT / "data" / "segunda" / "portada.json") or {}
    LF, fdf, fcr, fst = _ligaf()

    def img(team, size, lg="1"):
        if lg == "f":
            src = fcr.get(team)
            return f"<img class='cr' src='{src}' width='{size}' height='{size}' alt=''>" if src else crests.img(team, size)
        href = _url(lg, crests.tslug(team))   # ficha del equipo en el panel de su liga
        return f"<span class='crl' data-href='{e(href)}' title='Ver la ficha del equipo'>{crests.img(team, size)}</span>" if href else crests.img(team, size)

    # ---------- partidos (próximos y últimos) de las tres ligas ----------
    up, done = [], []
    for lg, P in (("1", P1), ("2", P2)):
        for r in P.get("rows", []) + P.get("prev", []):
            item = {**r, "lg": lg, "ko": _ts(r["ko"]), "href": _url(lg, r["sid"])}
            (done if r.get("score") else up).append(item)
    for lg, path in (("1", config.ROOT / "data" / "futbol.db"), ("2", config.ROOT / "data" / "segunda" / "futbol.db")):
        if not path.exists():
            continue
        with sqlite3.connect(path) as con:
            q = pd.read_sql("SELECT match_id, home, away, date, time, fthg, ftag FROM matches WHERE fthg IS NOT NULL ORDER BY date DESC LIMIT 14", con)
            try:
                ficha = set(pd.read_sql("SELECT DISTINCT match_id FROM catalog WHERE kind='live'", con).match_id)
            except Exception:
                ficha = set()
        seen = {x.get("mid") for x in done}
        for r in q.itertuples():
            if r.match_id in seen:
                continue
            ko = _ts(f"{r.date[:10]} {r.time or '00:00'}")
            done.append({"lg": lg, "mid": r.match_id, "home": r.home, "away": r.away, "ko": ko, "score": [int(r.fthg), int(r.ftag)], "p": None,
                         "href": _url(lg, slug(r.match_id) + "-final") if r.match_id in ficha
                         else _url(lg, "a/" + urllib.parse.quote(r.match_id))})
    from .ligaf_panel import por_confirmar as _pc_f
    fdf["pc"] = _pc_f(fdf)      # misma regla que el panel de Liga F: cuatro o más a la misma hora = día y hora por confirmar
    for x in fdf[fdf.date >= now - pd.Timedelta(hours=2)].head(10).itertuples():
        if not x.played:
            M = LF.model(fdf, x.date)
            p = list(LF.probs(M, x.home, x.away)[:3]) if M else None
            up.append({"lg": "f", "home": x.home, "away": x.away, "ko": x.date, "score": None, "p": p, "pc": bool(x.pc), "fid": x.id, "href": _url("f", f"f-{x.id}")})
    for x in fdf[fdf.played].tail(8).itertuples():
        try:
            M = LF.model(fdf, x.date)
            p = list(LF.probs(M, x.home, x.away)[:3]) if M else None
        except Exception:
            p = None
        done.append({"lg": "f", "home": x.home, "away": x.away, "ko": x.date, "score": [int(x.hg), int(x.ag)], "p": p, "href": _url("f", f"f-{x.id}")})
    up_todos = list(up)
    up = sorted([x for x in up if x["ko"] >= now - pd.Timedelta(hours=2)], key=lambda x: (bool(x.get("pc")), x["ko"]))
    done = sorted(done, key=lambda x: x["ko"], reverse=True)
    up_lg = {lg: [x for x in up if x["lg"] == lg][:8] for lg in ("1", "2", "f")}

    # ---------- «Próximos partidos» (21/12/2026): todos los que vienen con día y hora, hasta el final de la jornada siguiente ----------
    # Primera y Segunda salen del calendario (jornada en curso y la siguiente); los que aún no tienen hora, fuera. La Liga F no
    # trae número de jornada: se cuenta por los partidos de cada equipo (los que aún se juegan por confirmar quedan fuera).
    from .recap import kickoff_utc
    prox_lg: dict = {"1": [], "2": [], "f": []}
    for lg, P, path in (("1", P1, config.ROOT / "data" / "futbol.db"), ("2", P2, config.ROOT / "data" / "segunda" / "futbol.db")):
        if not path.exists() or not P.get("md"):
            continue
        with sqlite3.connect(path) as con:
            m = pd.read_sql("SELECT match_id, matchday, date, time, home, away FROM matches WHERE played = 0 AND time IS NOT NULL AND time != '' "
                            "AND season = (SELECT MAX(season) FROM matches WHERE played = 1)", con)
        m["date"] = pd.to_datetime(m.date)
        m["matchday"] = pd.to_numeric(m.matchday, errors="coerce")
        m = m[m.matchday.notna() & (m.matchday <= int(P["md"]) + 1)]
        if m.empty:
            continue
        m["ko"] = kickoff_utc(m).dt.tz_convert(TZ)
        ya = {x.get("mid"): x for x in up if x["lg"] == lg}
        for r in m.itertuples():
            if pd.isna(r.ko) or r.ko < now - pd.Timedelta(hours=2):
                continue
            x = dict(ya.get(r.match_id) or {"lg": lg, "mid": r.match_id, "home": r.home, "away": r.away, "ko": r.ko, "score": None, "p": None,
                                            "href": _url(lg, slug(r.match_id) + "-prox")})
            x["md"] = int(r.matchday)
            prox_lg[lg].append(x)
        prox_lg[lg].sort(key=lambda x: (x["ko"], x["home"]))
    _veces: dict = {}
    _jf = {}
    for x in fdf.sort_values("date").itertuples():
        n = max(_veces.get(x.home, 0), _veces.get(x.away, 0)) + 1
        _veces[x.home] = _veces[x.away] = n
        _jf[x.id] = n
    _pf = [x for x in up_todos if x["lg"] == "f" and not x.get("pc") and x["ko"] >= now - pd.Timedelta(hours=2)]
    for x in _pf:
        x["md"] = _jf.get(x["fid"])
    _pf = [x for x in _pf if x.get("md")]
    if _pf:
        _m0 = min(x["md"] for x in _pf)
        prox_lg["f"] = sorted([x for x in _pf if x["md"] <= _m0 + 1], key=lambda x: x["ko"])
    done_lg = {lg: [x for x in done if x["lg"] == lg][:6] for lg in ("1", "2", "f")}
    for _xs in done_lg.values():      # un solo formato de fecha por liga: «Miércoles 16» o, si alguno es de hace más de una semana, «13 de diciembre» en todos
        _viejo = any((now - x["ko"]).days > 6 for x in _xs)
        for x in _xs:
            x["_largo"] = _viejo

    def tag(lg):
        n, c = LG[lg]
        return f"<span class='lgt' style='--c:{c}'>{n}</span>"

    def bar(p):
        if not p:
            return ""
        return ("<span class='pbar'>" + "".join(f"<i class='{k}' style='flex:{v:.3f}'></i>" for k, v in zip(("h", "d", "a"), p)) + "</span>"
                "<span class='pnums'>" + "".join(f"<b>{v}%</b>" for v in _pct3(p)) + "</span>")

    def _canales_tv(lg, mid):
        """El canal de la prensa, solo si dos medios coinciden (futbol/tv.py); la Liga F aún no tiene fuente."""
        if lg == "f" or not mid:
            return []
        ruta = config.ROOT / "data" / ("segunda/" if lg == "2" else "") / "tv.json"
        if ruta not in _TV:
            _TV[ruta] = (_load(ruta) or {}).get("partidos", {})
        return list((_TV[ruta].get(mid) or {}).get("canales") or [])

    def card_up(x):
        k = x["ko"]
        if x.get("pc"):      # día y hora por confirmar (Liga F): ni día inventado ni «21:00»
            when, dd = "<span class='dl'>Por confirmar</span>", ""
        else:
            _lejos = (pd.Timestamp(k).tz_localize(None).normalize() - pd.Timestamp.today().normalize()).days > 6 if k is not None else False
            _dia = _day_label(k) if _lejos else _day_label(k).split(' de ')[0]      # «Domingo 10» a un mes vista confunde
            _ab = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"][k.weekday()]
            _mes = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"][k.month - 1]
            # fecha larga y corta: la tarjeta estrecha enseña la corta entera (22/12/2026); «Hoy» y «Mañana» las sustituyen al abrir
            when = (f"<span class='dl'><i class='dlg'>{e(_dia)}</i><i class='dsh'>{_ab} {k.day} {_mes}</i></span>" + (f" · {k:%H:%M}" if k.hour or k.minute else ""))
            dd = f" data-day='{k:%Y-%m-%d}'"
        vivo = (f" data-ko='{k.tz_convert('UTC'):%Y-%m-%dT%H:%M:%SZ}'" if not x.get("pc") and k is not None and k.tzinfo and (k.hour or k.minute) else "")   # «En juego» y «Terminado» los pone la página
        lv = "<span class='mc-o mc-live live' hidden></span>" if vivo else ""
        p = x.get("p")
        fav = int(np.argmax(p)) if p else -1
        q3 = _pct3(p) if p else None      # los tres suman 100
        pc = lambda i: (f"<em class='pc{' fav' if i == fav else ''}'>{q3[i]}%</em>" if p else "")
        otra = f"<span class='mc-o'>Jornada {x['otra']}</span>" if x.get("otra") else ""
        probs = (f"<div class='mc-p'><span>{pc(0)}</span><span><small>Empate</small>{pc(1)}</span><span>{pc(2)}</span></div>" if p else "")
        # 21/12/2026: la franja lleva la jornada («Jornada 17 · Hoy · 21:00»; en tarjeta estrecha, «J17») y, si dos medios lo dan, el canal
        jl = f"<span class='mc-j'><i class='jl'>Jornada </i><i class='js'>J</i>{x['md']}</span> · " if x.get("md") else ""
        cs = _canales_tv(x["lg"], x.get("mid"))
        tv = f"<span class='mc-o mc-tv' title='Dónde verlo'>{e(' · '.join(cs))}</span>" if cs else ""
        return (f"<a class='mc' href='{e(x['href'])}' target='_top'{vivo}><div class='mc-top'><span{dd}>{jl}{when}</span>{otra}{lv}{tv}</div>"
                f"<div class='mc-b'><div class='mc-t'><span>{img(x['home'], 44, x['lg'])}<b>{e(_nc(x['home'], x['lg']))}</b></span><em>vs</em>"
                f"<span>{img(x['away'], 44, x['lg'])}<b>{e(_nc(x['away'], x['lg']))}</b></span></div>{probs}</div></a>")

    def card_done(x):
        g = x["score"]
        w = 0 if g[0] > g[1] else (2 if g[1] > g[0] else 1)
        k = x["ko"]
        dia = _day_label(k).split(" de ")[0]
        if x.get("_largo", (now - k).days > 6):      # «Lunes 23» sin mes confunde cuando el partido es de hace semanas
            dia = f"{k.day} de {_day_label(k).split(' de ')[-1]}"
        pron = ""   # sin ✓/✗ de «nuestro favorito» por partido: los recuentos nuestros no van en las páginas públicas
        return (f"<a class='ur' href='{e(x['href'])}' target='_top'><div class='ur-m'>"
                f"<span class='ur-t{' w' if w == 0 else ''}'>{img(x['home'], 30, x['lg'])}<b>{e(_nc(x['home'], x['lg']))}</b></span>"
                f"<span class='ur-s'>{g[0]}<i>-</i>{g[1]}</span>"
                f"<span class='ur-t a{' w' if w == 2 else ''}'><b>{e(_nc(x['away'], x['lg']))}</b>{img(x['away'], 30, x['lg'])}</span></div>"
                f"<div class='ur-f'><span>{e(dia)}</span>{pron}</div></a>")

    # ---------- hero: partido de la jornada de Primera ----------
    hero = full = ""
    F = P1.get("featured")
    if F:
        ko = _ts(F["ko"])
        sc, p = F.get("score"), F.get("p")
        if sc:
            mid = f"<div class='hsc'>{sc[0]}<i>-</i>{sc[1]}</div>"
            when = "Final · " + _day_label(ko)
            lh = la = ""
        else:
            mid = "<div class='hvs'>vs</div>"
            when = _day_label(ko) + f" · {ko:%H:%M}"
            lh = la = ""
        from .report import photo_hero
        hero = (f"<a class='hero-a' href='{e(_url('1', F['sid']))}' target='_top'>"
                + photo_hero(F["home"], F["away"], f"Partido de la jornada {P1.get('md', '')}", when, mid, lh, la, big=True,
                             probs=tuple(p) if (p and not sc) else None) + "</a>")

    # ---------- apuesta de la jornada ----------
    # una por liga, con el mismo bloque, y se ve la de la liga elegida en el selector (18/12/2026: «los 3 bloques tienen
    # que ser igual»); Liga F la deja su panel en data/ligaf/portada.json
    PF = _load(LF.DIR / "portada.json") or {}
    from .ligaf_panel import _corto as _lf_corto

    def pick_html(pk, lg, rows):
        if not pk:
            return ""
        ko = _ts(pk["ko"]) if pk.get("ko") else next((_ts(r["ko"]) for r in rows if r.get("mid") == pk.get("mid")), None)
        if ko is None:
            cuando = ""
        elif pk.get("pc"):
            cuando = f"{_day_label(ko)} · hora por confirmar"
        else:
            cuando = _day_label(ko) + (f" · {ko:%H:%M}" if ko.hour or ko.minute else "")
        nm = _lf_corto if lg == "f" else (lambda t: t)
        # el escudo sin su enlace a la ficha del equipo: todo el bloque lleva al partido
        esc = (lambda t: img(t, 40, "f")) if lg == "f" else (lambda t: crests.img(t, 40))
        why = pk.get("porque") or ""
        # 21/12/2026: un enlace dentro de otro no vale, así que el bloque es un div; «Ver el partido» se estira sobre todo él
        # (clic en cualquier parte) y «Todas las apuestas de la jornada» queda por encima, como enlace propio a la pestaña Apuestas
        todas = (f"<a class='pk-todas' href='{e(_url(lg, 'v-apuestas'))}' target='_top'>Todas las apuestas de la jornada <i class='fl' aria-hidden='true'>→</i></a>"
                 if lg in ("1", "2") and _url(lg, "v-apuestas") else "")
        return (f"<div class='ptpick' data-lg='{lg}'><span class='k'>La apuesta de la jornada</span>"
                f"<span class='pk-teams'>{esc(pk['home'])}<i>vs</i>{esc(pk['away'])}"
                f"<span class='pk-m'>{e(nm(pk['home']))} – {e(nm(pk['away']))}<small>{e(cuando)}</small></span></span>"
                f"<b class='pk-l'>{e(pk['label'])}</b>" + (f"<span class='pk-why'>{e(why)}</span>" if why else "")
                + "<span class='pk-f'>" + (f"<span class='pk-n'>{e(pk['nivel'])}</span>" if pk.get("nivel") else "<span></span>")
                + f"<a class='pk-btn' href='{e(_url(lg, pk.get('sid', '')))}' target='_top'>Ver el partido</a></span>{todas}</div>")

    pick = "".join(pick_html(P.get("pick"), lg, P.get("rows", [])) for lg, P in (("1", P1), ("2", P2), ("f", PF)))

    # ---------- quiniela: la jornada en miniatura ----------
    quin = ""
    try:
        JQ = _q_jornadas()
        if JQ:
            j = jornada_actual(JQ)
            cells, jug = "", 0
            for r in j["filas"]:
                jug += bool(r.get("final"))        # como el boleto: el Pleno al 15 cuenta como el partido 15 (21/12/2026)
                if r["n"] == 15:
                    continue
                cells += ("<span class='qm-r'><em>" + str(r["n"]) + "</em>"
                          + "".join(f"<i class='{'on' if r['real'] == k else ''}'>{k}</i>" for k in "1X2") + "</span>")
            fecha = _day_label(pd.Timestamp(j["fecha"]))
            quin = (f"<a class='quin' href='{e(_url('q'))}' target='_top'><div class='quin-h'><b>La Quiniela</b><span>{e(fecha)}</span></div>"
                    f"<div class='quin-g'>{cells}</div><div class='quin-f'><span class='qf-n'>{('<b>' + str(jug) + '</b> de 15 partidos jugados') if jug else 'Por jugar'}</span>"
                    f"<span>Ver la quiniela →</span></div></a>")
    except Exception:
        pass

    # ---------- accesos a cada sección ----------
    def lead(P):
        t = (P.get("table") or [None])[0]
        return t
    tiles = []
    for lg, P, sub in (("1", P1, "Apuestas, fichas y estadísticas"), ("2", P2, "Fichas, apuestas y clasificación")):
        t = lead(P)
        pend = sum(1 for r in P.get("rows", []) if not r.get("score") and not r.get("otra"))
        big = (f"{pend} por jugar · " if pend else "Terminada · ") + f"Jornada {P.get('md', '')}"
        lo = league_logo(lg)
        wm = f"<img class='tl-logo tl-logo{lg}' src='{lo}' alt='{LOGOS[lg][1]}'>" if lo else ""
        bal = ""   # el recuento de apuestas no va en las páginas públicas (6/12/2026); se sigue en Interno
        tiles.append(f"<a class='tile' style='--c:{LG[lg][1]}' href='{e(_url(lg))}' target='_top'>{wm}<span class='tl-n'>{LG[lg][0]}</span>"
                     f"<span class='tl-b'>{e(big)}</span><span class='tl-s'>{e(sub)}</span>{bal}"
                     + (f"<span class='tl-l'>{crests.img(t['team'], 20)}Líder: <b>{e(nombres.corto(t['team']))}</b> · {t['pts']} pts</span>" if t else "")
                     + "<span class='tl-go' aria-hidden='true'>→</span></a>")
    fl = sorted(fst, key=lambda x: int(next((s["displayValue"] for s in x["stats"] if s["name"] == "rank"), 99)))
    ftop = fl[0]["team"]["displayName"] if fl else ""
    fpts = next((s["displayValue"] for s in fl[0]["stats"] if s["name"] == "points"), "") if fl else ""
    _mdf = PF.get("md")
    fpend = sum(1 for x in up_todos if x["lg"] == "f" and _jf.get(x.get("fid")) == _mdf) if _mdf else len(up_lg.get("f") or [])
    if _mdf:      # como Primera y Segunda, dice la jornada; en el parón (día y hora sin confirmar), «fecha por confirmar»
        fbig = f"Jornada {_mdf} · fecha por confirmar" if PF.get("pc") else (f"{fpend} por jugar · " if fpend else "Terminada · ") + f"Jornada {_mdf}"
    else:
        fbig = f"{fpend} por jugar"
    wmf = "<span class='wm wq'>F</span>"
    tiles.append(f"<a class='tile' style='--c:{LG['f'][1]}' href='{e(_url('f'))}' target='_top'>{wmf}<span class='tl-n'>Liga F</span>"
                 f"<span class='tl-b'>{e(fbig)}</span><span class='tl-s'>Quién llega mejor a cada partido</span>"
                 + (f"<span class='tl-l'>{img(ftop, 20, 'f')}Líder: <b>{e(_nc(ftop, 'f'))}</b> · {fpts} pts</span>" if ftop else "")
                 + "<span class='tl-go' aria-hidden='true'>→</span></a>")
    tiles.append(f"<a class='tile' style='--c:{LG['q'][1]}' href='{e(_url('q'))}' target='_top'><span class='wm wq'>1X2</span><span class='tl-n'>Quiniela</span>"
                 f"<span class='tl-b'>Los 15 de la semana</span><span class='tl-s'>Sigue la jornada y marca tu quiniela</span>"
                 "<span class='tl-go' aria-hidden='true'>→</span></a>")

    # ---------- clasificaciones ----------
    # 14/12/2026 (aprobado): la tabla entera a lo ancho, en dos columnas en el ordenador, con PJ, diferencia de goles y una
    # raya por zona. Los cortes son los de siempre: Primera y Segunda, los de hechos.ZONAS (los mismos que ZONAS_TABLA de
    # la clasificación de cada panel); Liga F, los de su panel (ligaf.py: campeona y Champions hasta el 3.º, dos descensos).
    from .hechos import ZONAS as _ZN
    ZC = {"ch": ("#1e7a3c", "Champions"), "el": ("#1f5fae", "Europa League"), "co": ("#6b4fb3", "Conference"),
          "as": ("#1e7a3c", "Ascenso directo"), "po": ("#1f5fae", "Promoción"), "de": ("#c62828", "Descenso")}

    def zona(lg, i, n):
        if lg == "f":
            return "ch" if i <= 3 else ("de" if i >= n - 1 else "")
        Z = _ZN[lg]
        if i >= Z["desc"]:
            return "de"
        if lg == "2":
            return "as" if i <= Z["directo"] else ("po" if i <= Z["playoff"] else "")
        return "ch" if i <= Z["champions"] else ("el" if i <= Z["europa"] else "")

    def table_box(lg, rows):
        if not rows:
            return ""
        from .report import flecha_html
        n = len(rows)
        mitad = (n + 1) // 2
        hd = "<li class='tb-hd' aria-hidden='true'><span>#</span><span></span><span>Equipo</span><span></span><span>PJ</span><span>DG</span><span>Pts</span></li>"
        cols, usadas = ["", ""], []
        for i, r in enumerate(rows, 1):
            form = "".join(f"<i class='f{c}'></i>" for c in r.get("form", ""))
            z = zona(lg, i, n)
            if z and z not in usadas:
                usadas.append(z)
            dg = r.get("dg")
            dg_t = "" if dg is None else (f"+{dg}" if dg > 0 else str(dg))
            # cada equipo lleva a su ficha (Liga F también la tiene desde el 17/12/2026)
            href = _url(lg, crests.tslug(r["team"])) if lg in ("1", "2", "f") else _url(lg)
            cols[i > mitad] += (
                f"<li{f' class={chr(39)}z-{z}{chr(39)} style={chr(39)}--zc:{ZC[z][0]}{chr(39)} title={chr(39)}{ZC[z][1]}{chr(39)}' if z else ''}>"
                f"<a href='{e(href)}' target='_top'><span class='n'>{i}</span>{crests.img(r['team'], 24) if lg != 'f' else img(r['team'], 24, lg)}"
                f"<span class='tn'><span>{e(_nc(r['team'], lg))}</span>{flecha_html(r.get('mv'))}</span>"
                f"<span class='fm'>{form}</span><span class='pj'>{r.get('pj', '')}</span><span class='dg'>{dg_t}</span><b>{r['pts']}</b></a></li>")
        ley = "".join(f"<span><i style='background:{ZC[z][0]}'></i>{e(ZC[z][1])}</span>" for z in usadas)
        return (f"<div class='tb' data-lg='{lg}' style='--c:{LG[lg][1]}'><h3>{LG[lg][0]}</h3>"
                f"<ol>{hd}{cols[0]}</ol><ol class='tb-2' start='{mitad + 1}'>{hd}{cols[1]}</ol>"
                + (f"<div class='tb-ley'>{ley}</div>" if ley else "")
                + f"<a class='more' href='{e(_url(lg, 'clasificacion'))}' target='_top'>Clasificación completa <span aria-hidden='true'>→</span></a></div>")
    frows = []
    for x in fl:
        S = {s["name"]: s.get("displayValue") for s in x["stats"]}
        t = x["team"]["displayName"]
        g = fdf[fdf.played & ((fdf.home == t) | (fdf.away == t))].tail(5)
        form = "".join(("G" if (r.hg if r.home == t else r.ag) > (r.ag if r.home == t else r.hg) else ("E" if r.hg == r.ag else "P")) for r in g.itertuples())
        try:
            dg_f = int(str(S.get("pointDifferential") or "0").replace("+", ""))
        except ValueError:
            dg_f = None
        frows.append({"team": t, "pts": int(S.get("points") or 0), "form": form, "pj": S.get("gamesPlayed") or "", "dg": dg_f})
    tables = table_box("1", P1.get("table", [])) + table_box("2", P2.get("table", [])) + table_box("f", frows)

    # ---------- prensa (una lista por liga: sigue al selector de la Portada, 11/12/2026) ----------
    lim = (now - pd.Timedelta(days=4)).strftime("%Y-%m-%d")
    pri = {"sanción": 3, "lesión": 3, "regreso": 2, "entrenador": 2, "crisis": 2}
    from .news import _OFF, mostrable
    from .news import nombra as _nombra

    def _prensa(news):
        _eqs = sorted({x.get("team") for x in news if x.get("team")})

        def _suya(x):      # fuera la noticia que nombra a otro equipo de la liga y no al suyo (canal del equipo con noticias del rival)
            t = x.get("title") or ""
            return _nombra(x["team"], t) or not any(_nombra(o, t) for o in _eqs if o != x["team"])
        cand = [x for x in news if lim <= x.get("date", "") <= now.strftime("%Y-%m-%dT%H:%M") and x.get("title")
                and x.get("link", "").startswith("http") and not _OFF.search(x["title"]) and not _OFF.search(x.get("summary") or "") and mostrable(x) and _suya(x)]
        cand.sort(key=lambda x: (max([pri.get(s, 0) for s in x.get("signals") or []] or [0]), x.get("date", "")), reverse=True)
        seen, press = set(), []
        for x in cand:
            if x["team"] in seen or x["title"] in seen:
                continue
            seen.update((x["team"], x["title"]))
            press.append(x)
            if len(press) == 4:
                break
        _k = lambda t: re.sub(r"^\s*\d{1,2}\s*-\s*\d{1,2}\s*[:.,]\s*", "", t).strip().lower()   # «2-0: …» y «…» son la misma
        vistos_t = {_k(x["title"]) for x in press}
        mas = []
        for x in cand:
            if _k(x["title"]) not in vistos_t:
                vistos_t.add(_k(x["title"]))
                mas.append(x)
            if len(mas) == 20:
                break
        return press, mas
    from . import fotos as _fotos
    _cred = _fotos.load()
    hay_foto = lambda t: t in _cred and (OUT.parent / "fotos" / f"{_fotos.slug(t)}.jpg").exists()
    FOTOS_USADAS.clear()

    def foto(t):
        if not hay_foto(t):
            return ""
        fn = _fotos.variante(t, 2)[0]   # la portada enseña la segunda foto del estadio; la ficha de partido, la principal
        if not fn:
            return ""
        FOTOS_USADAS.add(fn)
        return f"background-image:url('fotos/{fn}');background-position:{_fotos.pos(fn, 16 / 9)[1]};--bpm:{_fotos.pos(fn, 0.9)[1]}"

    def cuando_n(x):
        try:
            k = _ts(x.get("date"))
            return f"<span data-rel='{k.isoformat()}'>{k:%d/%m %H:%M}</span>"
        except Exception:
            return ""
    press_html, mas_html, press, press_vis = "", "", [], ""
    def _nwc(x):
        return (f"<a class='nwc' href='{e(x['link'])}' target='_blank' rel='noopener'>"
                f"<span class='nw-img' style=\"--c:{crests.color(x['team'])};{foto(x['team'])}\">{crests.img(x['team'], 40)}</span>"
                f"<span class='nw-b'><span class='nw-t'>{e(nombres.corto(x['team']))}</span><b>{e(x['title'])}</b>"
                f"<span class='nw-s'>{e(x.get('source', ''))} · {cuando_n(x)}</span></span></a>")
    for lg_, ruta in (("1", config.ROOT / "data" / "news.json"), ("2", config.ROOT / "data" / "segunda" / "news.json")):
        pr_, mas = _prensa(_load(ruta) or [])
        if not pr_:
            continue
        press += pr_
        # los dos primeros titulares con su medio, a la vista; los demás, en el desplegable (20/12/2026)
        press_vis += f"<div class='nws nws-2' data-lg='{lg_}'>" + "".join(_nwc(x) for x in pr_[:2]) + "</div>"
        if pr_[2:]:
            press_html += f"<div class='nws' data-lg='{lg_}'>" + "".join(_nwc(x) for x in pr_[2:]) + "</div>"
        mas_html += (f"<details class='nwm' data-lg='{lg_}'><summary><span class='nwm-a'>Ver más noticias</span><span class='nwm-z'>Ver menos</span>"
                     f"<span class='nwm-c'>{len(mas)}</span></summary><ul>" + "".join(
            f"<li><a href='{e(x['link'])}' target='_blank' rel='noopener'>{crests.img(x['team'], 22)}"
            f"<span class='nwm-b'><b>{e(x['title'])}</b><small>{e(nombres.corto(x['team']))} · {e(x.get('source', ''))} · {cuando_n(x)}</small></span></a></li>"
            for x in mas) + "</ul></details>") if mas else ""

    # ---------- goleadores ----------
    sc = ""
    def ci(lg, t, size, cls="cr"):      # el escudo de Liga F sale de su propio fichero
        if lg == "f":
            src = fcr.get(t)
            return f"<img class='{cls}' src='{src}' width='{size}' height='{size}' alt=''>" if src else crests.img(t, size, cls)
        return crests.img(t, size, cls)
    for lg, P in (("1", P1), ("2", P2), ("f", PF)):
        S_ = P.get("scorers", [])[:5]
        if not S_:
            continue
        lid = S_[0]
        mx = max(x["goals"] for x in S_) or 1
        det = " · ".join(p_ for p_ in (f"{lid['pj']} partidos" if lid.get("pj") else "",
                                        f"un gol cada {lid['mpg']} min" if lid.get("mpg") else "",
                                        (f"{lid['assists']} {'asistencia' if lid['assists'] == 1 else 'asistencias'}" if lid.get("assists") else "")) if p_)
        href = lambda s_: e(_url(lg, 'j-' + s_['pid'] if s_.get('pid') else 'v-estadisticas'))
        top = (f"<a class='gl' style='--c:#12263a' href='{href(lid)}' target='_top'>{ci(lg, lid['team'], 150, 'wm')}"
               f"<span class='gl-n'>{lid['goals']}<small>goles</small></span>"
               f"<span class='gl-p'><span class='gl-k'>{'Máxima goleadora' if lg == 'f' else 'Máximo goleador'}</span><b>{e(lid['player'])}</b>"
               f"<span class='gl-t'>{ci(lg, lid['team'], 22)}{e(_nc(lid['team'], lg))}</span><small>{e(det)}</small></span></a>")
        # 14/12/2026: los empatados comparten puesto (salían 1, 2, 3 y 4 con los mismos goles) y el podio va por puesto
        rk = lambda L, k, v: 1 + sum(1 for z in L if z[k] > v)
        gi = lambda r_: f"<span class='gr-i{' pod' if r_ <= 3 else ''}'>{r_}</span>"
        resto = f"<div class='gr-h'><span>#</span><span>{'Jugadora' if lg == 'f' else 'Jugador'}</span><span>Goles</span></div>" + "".join(f"<a class='gr' href='{href(s_)}' target='_top'>{gi(rk(S_, 'goals', s_['goals']))}{ci(lg, s_['team'], 26)}"
                        f"<span class='gr-p'><b>{e(s_['player'])}</b><small>{e(_nc(s_['team'], lg))}</small></span>"
                        f"<span class='gr-b'><i style='width:{100 * s_['goals'] / mx:.0f}%'></i></span><em>{s_['goals']}</em></a>"
                        for s_ in S_[1:])
        asis = P.get("assisters") or []
        mxa = max([a["assists"] for a in asis] or [1]) or 1
        asis_html = ("<div class='ga'><div class='gr-h'><span>#</span><span>Más asistencias</span><span>Asist.</span></div>" + "".join(
            f"<a class='gr' href='{e(_url(lg, 'j-' + a['pid']))}' target='_top'>{gi(rk(asis, 'assists', a['assists']))}{ci(lg, a['team'], 26)}"
            f"<span class='gr-p'><b>{e(a['player'])}</b><small>{e(_nc(a['team'], lg))}</small></span>"
            f"<span class='gr-b a'><i style='width:{100 * a['assists'] / mxa:.0f}%'></i></span><em>{a['assists']}</em></a>"
            for a in asis) + "</div>") if asis else ""
        sc += (f"<div class='gsb' data-lg='{lg}' style='--lc:{LG[lg][1]}'><h3>{LG[lg][0]}</h3>{top}{_pleg('Ver más goleadores', f"<div class='grl'>{resto}</div>{asis_html}")}"
               f"<a class='gs-more' href='{e(_url(lg, 'v-estadisticas'))}' target='_top'>Todas las estadísticas</a></div>")

    def _caja(xs, render, cls):
        if cls == "rgrid" and len(xs) > 4:   # 20/12/2026: a la vista los cuatro más recientes; el resto, plegado
            from .tema import pleg
            caja = (f"<div class='{cls}'>{''.join(render(x) for x in xs[:4])}</div>"
                    + pleg("Ver más resultados", f"<div class='{cls}'>{''.join(render(x) for x in xs[4:])}</div>"))
        else:
            caja = f"<div class='{cls}'>{''.join(render(x) for x in xs)}</div>"
        if cls.startswith("strip"):   # con ratón no hay forma de arrastrar la fila: flechas para llegar a todos los partidos
            caja = ("<div class='stw'><button type='button' class='st-b p' aria-label='Partidos anteriores' hidden>‹</button>"
                    + caja.replace(f"<div class='{cls}'>", f"<div class='{cls}' tabindex='0'>", 1)
                    + "<button type='button' class='st-b n' aria-label='Más partidos' hidden>›</button></div>")
        return caja

    def por_liga(grupos, render, cls):
        out_ = ""
        for lg in ("1", "2", "f"):
            xs = grupos.get(lg) or []
            if xs:
                out_ += f"<div class='lgb' data-lg='{lg}' style='--c:{LG[lg][1]}'><h3>{LG[lg][0]}</h3>{_caja(xs, render, cls)}</div>"
        return out_
    def _prox(xs, render, cls="pgrid"):
        """Los ocho primeros a la vista y el resto en el plegable de la casa."""
        caja = lambda L: f"<div class='{cls}'>{''.join(render(x) for x in L)}</div>"
        return caja(xs[:8]) + (_pleg("Ver más partidos", caja(xs[8:])) if len(xs) > 8 else "")
    up_html = "".join(f"<div class='lgb' data-lg='{lg}' style='--c:{LG[lg][1]}'><h3>{LG[lg][0]}</h3>{_prox(prox_lg[lg], card_up)}</div>"
                      for lg in ("1", "2", "f") if prox_lg.get(lg))

    # ---------- cuenta atrás hasta el próximo partido de la liga elegida (el navegador elige cuál y la mueve) ----------
    # 21/12/2026: vuelve el bloque grande «Próximo partido», justo bajo el selector de liga y encima de «Próximos partidos»
    def cd_item(x):
        k = x["ko"]
        caja = lambda u, t: f"<span><b data-u='{u}'>00</b><small>{t}</small></span>"
        return (f"<a class='cd' href='{e(x['href'])}' target='_top' data-ko='{k.tz_convert('UTC'):%Y-%m-%dT%H:%M:%SZ}' hidden>"
                f"<span class='cd-b'><span class='cd-k'>Próximo partido</span>"
                f"<span class='cd-m'>{img(x['home'], 34, x['lg'])}<b>{e(_nc(x['home'], x['lg']))}</b><i>-</i>"
                f"<b>{e(_nc(x['away'], x['lg']))}</b>{img(x['away'], 34, x['lg'])}</span>"
                f"<span class='cd-w' data-day='{k:%Y-%m-%d}'><span class='dl'>{e(_day_label(k).split(' de ')[0])}</span> · {k:%H:%M}</span></span>"
                f"<span class='cd-t' aria-hidden='true'>{caja('d', 'días')}{caja('h', 'horas')}{caja('m', 'min')}{caja('s', 'seg')}</span></a>")
    cd_html = "".join(
        f"<div class='cdw' data-lg='{lg}' style='--c:{LG[lg][1]}'>{''.join(cd_item(x) for x in xs)}</div>"
        for lg in ("1", "2", "f") for xs in [prox_lg.get(lg) or []] if xs)

    # ---------- la jornada en historias (aprobada el 11/12/2026; estilo B «Cartel con foto», aprobado el 17/12/2026): la foto
    # del estadio arriba con la cifra o el marcador en grande y, debajo, en blanco, el gráfico y una frase; las pantallas sin
    # partido, en azul marino. Resumen con los marcadores, la goleada, la remontada (tira de 0' a 90' y cadena de goles con el
    # marcador tras cada uno: nada de líneas escalonadas, «cutrísimas»), abajo, arriba, los goles por cuarto de hora, los
    # goleadores, la tabla que se mueve y las rachas con el partido que viene. Lo que no pasó en la jornada no sale.
    def historias(lg, P, J, equipos):
        import sqlite3
        from collections import Counter
        from . import fichas_extra as FX
        from . import jornada_resumen as JR
        from . import nombres as N
        md = int(J["jornada"])
        dbp = config.ROOT / "data" / ("segunda/futbol.db" if lg == "2" else "futbol.db")
        with sqlite3.connect(dbp) as con:
            m = pd.read_sql("SELECT match_id, season, matchday, date, home, away, fthg, ftag, played, hs, as_, hst, ast, hxg, axg FROM matches", con)
            tem = str(J.get("temporada") or m[m.played == 1].season.max())
            try:
                sh = pd.read_sql("SELECT match_id, jugador, minuto, parte, side, situacion FROM pbp_shots WHERE resultado = 'gol' AND match_id LIKE ?", con,
                                 params=(f"{tem}%",))
                og = pd.read_sql("SELECT match_id, minuto, side FROM pbp_goals WHERE propia = 1 AND match_id LIKE ?", con, params=(f"{tem}%",))
            except Exception:
                sh = og = None
            try:
                ps = pd.read_sql("SELECT match_id, team, player, player_id, totalGoals FROM player_stats WHERE match_id LIKE ?", con, params=(f"{tem}%",))
                ps["totalGoals"] = pd.to_numeric(ps.totalGoals, errors="coerce").fillna(0)
            except Exception:
                ps = None
        m["date"], m["played"] = pd.to_datetime(m.date), m.played.fillna(0).astype(bool)
        antes, despues = JR.tabla_jornada(m, md)
        cur = m[(m.season == tem) & m.played]
        jug = cur[cur.matchday == md].sort_values("date")
        if jug.empty or not despues:
            return ""
        fin = jug.date.max()
        hasta = cur[(cur.date <= fin) | cur.match_id.isin(jug.match_id)]
        por_pos = {v[0]: t for t, v in despues.items()}
        lider, lider0 = por_pos.get(1, ""), next((t for t, v in antes.items() if v[0] == 1), "")

        NUMS = ["cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez", "once", "doce", "trece", "catorce", "quince"]
        num = lambda n: NUMS[n] if 0 <= n < len(NUMS) else str(n)
        Num = lambda n: num(n)[:1].upper() + num(n)[1:]
        ORD = ["", "primera", "segunda", "tercera", "cuarta", "quinta", "sexta", "séptima", "octava", "novena", "décima"]
        pts_ = lambda n: "un punto" if n == 1 else f"{num(n)} puntos"
        lista = lambda xs: xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " y " + xs[-1]
        cap1 = lambda s: s[:1].upper() + s[1:]
        El = lambda t: e(N.el(t, True))
        el = lambda t: e(N.el(t))
        corto = lambda t: e(N.corto(t))

        def pid_de(mid, t, n):
            if ps is None:
                return ""
            return next((str(int(float(x))) for x in ps[(ps.match_id == mid) & (ps.team == t) & (ps.player == n)].player_id if x == x), "")
        from .report import _acentos
        jl = lambda n, pid: (f"<a class='fe-st-a' href='{e(_url(lg, 'j/' + pid))}' target='_top'>{e(_acentos(n, pid))}</a>" if pid else e(n))
        lk = lambda tm, s: f"<a class='fe-st-a' href='{e(_url(lg, crests.tslug(tm)))}' target='_top' aria-label='{e(N.corto(tm))}'>{crests.img(tm, s)}</a>"

        def partido(t):
            r = jug[(jug.home == t) | (jug.away == t)]
            return r.iloc[0] if len(r) else None

        def res(t):
            """«ganó 2-0 a la Real Sociedad», «perdió 2-0 ante el Getafe», «empató 1-1 con el Celta»."""
            x = partido(t)
            if x is None:
                return "no jugó"
            casa = x.home == t
            gf, ga = (int(x.fthg), int(x.ftag)) if casa else (int(x.ftag), int(x.fthg))
            riv = x.away if casa else x.home
            if gf > ga:
                return f"{'goleó' if gf - ga >= 3 else 'ganó'} {gf}-{ga} {e(N.al(riv))}"
            if gf < ga:
                return f"perdió {ga}-{gf} ante {el(riv)}"
            return f"empató {gf}-{ga} con {el(riv)}"

        def victorias_seguidas(t):
            g = hasta[(hasta.home == t) | (hasta.away == t)].sort_values("date", ascending=False)
            n = 0
            for x in g.itertuples():
                gf, ga = (x.fthg, x.ftag) if x.home == t else (x.ftag, x.fthg)
                if gf <= ga:
                    break
                n += 1
            return n

        def goles(x):
            """Los goles del partido en orden, con minuto, equipo y quién; None si la narración no cuadra con el marcador."""
            if sh is None or og is None:
                return None
            G = []
            for z in sh[sh.match_id == x.match_id].itertuples():
                v = float(z.minuto)
                pa = int(z.parte) if z.parte == z.parte and z.parte else (1 if v < 45 else 2)
                mi = int(v) + 1
                lab = (str(mi) if mi <= 45 else f"45+{mi - 45}") if pa == 1 else (str(mi) if mi <= 90 else f"90+{mi - 90}")
                t = x.home if z.side == "home" else x.away
                G.append({"k": (pa, v), "x": min(mi, 45) if pa == 1 else mi, "lab": lab, "side": z.side, "j": z.jugador,
                          "pid": pid_de(x.match_id, t, z.jugador), "pen": z.situacion == "penalti", "og": False})
            for z in og[og.match_id == x.match_id].itertuples():
                v = float(z.minuto)
                mi = int(v) + 1
                G.append({"k": (1 if v < 45 else 2, v), "x": mi, "lab": str(mi) if mi <= 90 else f"90+{mi - 90}", "side": z.side,
                          "j": "En propia puerta", "pid": "", "pen": False, "og": True})
            if (sum(g["side"] == "home" for g in G), sum(g["side"] == "away" for g in G)) != (int(x.fthg), int(x.ftag)):
                return None
            G.sort(key=lambda g: g["k"])
            for g in G:
                g["tip"] = f"{g['lab']}' · {g['j']}" + (" (penalti)" if g["pen"] else "")
            return G

        def marcador(x):
            return (f"<div class='hjb-sc'><div>{lk(x.home, 50)}<b>{corto(x.home)}</b></div><em>{int(x.fthg)}<i>-</i>{int(x.ftag)}</em>"
                    f"<div>{lk(x.away, 50)}<b>{corto(x.away)}</b></div></div>")

        def b3(*cs):
            return "<div class='hjb-b3'>" + "".join(f"<span><b>{a}</b>{b}</span>" for a, b in cs) + "</div>"

        def cifras(x, ch, ca):
            filas = []
            for lab_, c1, c2, d in (("Tiros", "hs", "as_", 0), ("A puerta", "hst", "ast", 0), ("Goles esperados", "hxg", "axg", 2)):
                if x[c1] == x[c1] and x[c2] == x[c2] and (x[c1] or x[c2]):
                    filas.append((lab_, float(x[c1]) if d else int(x[c1]), float(x[c2]) if d else int(x[c2]), d))
            return FX.hjb_barras(filas, ch, ca)

        def estadio(t):
            n = re.sub(r"^(Estadio( Municipal)?( de)?|Campos de Sport de|Instalaciones de) ", "", _fotos.name(t) or "")
            return n if 0 < len(n) <= 18 else ""

        vistas = set()

        def ph(ts):
            """(clase, estilo) de la cabecera: la foto del estadio del primero de `ts` que no haya salido ya en otra pantalla (si
            todos han salido, el primero); si el club no tiene foto, su color; sin equipo, azul."""
            ts = [t for t in ([ts] if isinstance(ts, str) else (ts or [])) if t]
            if not ts:
                return "hjb-np", ""
            t = next((t for t in ts if t not in vistas), ts[0])
            vistas.add(t)
            fn = _fotos.variante(t, 2)[0] if hay_foto(t) else ""
            if fn:
                FOTOS_USADAS.add(fn)
                return "", f"background-image:url('fotos/{fn}');{_fotos.estilo(fn, 1.3, 1.1)}"
            k = crests.kit(t) or ("", "")
            c = next((c for c in (crests.color(t), k[0], k[1]) if isinstance(c, str) and c.startswith("#") and len(c) == 7 and FX._lum(c) < .18), "#1b3550")
            return "hjb-cl", f"--cc:{c}"

        S = []
        # 1 · la jornada: los marcadores y cómo se repartieron
        n = len(jug)
        G = int((jug.fthg + jug.ftag).sum())
        L, E, V = int((jug.fthg > jug.ftag).sum()), int((jug.fthg == jug.ftag).sum()), int((jug.fthg < jug.ftag).sum())
        A = (f"{Num(E)} empates" if E >= max(4, round(n * .4)) else f"{Num(V)} victorias a domicilio" if V > L and V >= 4
             else f"{G} goles" if G / n >= 3.2 else "")
        B, xl = "", partido(lider)
        if lider0 and lider != lider0:
            B = f"{N.el(lider)}, nuevo líder"
        elif xl is not None:
            gf, ga = (xl.fthg, xl.ftag) if xl.home == lider else (xl.ftag, xl.fthg)
            if gf > ga and victorias_seguidas(lider) >= 3:
                B = (f"{N.corto(lider)}, que no frena" if lider in N.SIN_ARTICULO
                     else f"{'una' if lider in N.FEMENINO else 'un'} {N.corto(lider)} que no frena")
            elif gf > ga:
                B = f"{N.el(lider)} sigue líder"
            elif gf == ga:
                B = f"{N.el(lider)} no pasa del empate"
            else:
                B = f"{N.el(lider)} pierde, pero sigue líder"
        tit = f"{A} y {B}" if A and B else (cap1(B) if B else (A or f"{G} goles en {num(n)} partidos"))
        diez = "".join(f"<div class='{'L' if x.fthg > x.ftag else 'V' if x.ftag > x.fthg else 'E'}' title='{corto(x.home)} {int(x.fthg)}-{int(x.ftag)} {corto(x.away)}'>"
                       f"{crests.img(x.home, 20)}<span>{int(x.fthg)}-{int(x.ftag)}</span>{crests.img(x.away, 20)}</div>"
                       for x in jug.assign(_g=jug.fthg + jug.ftag).sort_values(["_g", "date"], ascending=[False, True]).itertuples())
        fuera = jug[jug.ftag > jug.fthg]
        c2 = ("Nadie ganó a domicilio." if not len(fuera) else
              f"Solo ganó uno a domicilio: {el(fuera.iloc[0].away)}{', y por goleada' if fuera.iloc[0].ftag - fuera.iloc[0].fthg >= 3 else ''}." if len(fuera) == 1 else
              f"Ganaron más los de fuera, {num(V)}, que los de casa, {num(L) if L else 'ninguno'}." if V > L else f"Los de casa ganaron {num(L)} y los de fuera, {num(V)}.")
        S.append({"h5": f"{LG[lg][0]} · Jornada {md}", "h3": tit, "big": str(md),
                  "top": b3((G, "goles"), (f"{G / n:.1f}".replace(".", ","), "por partido"), (E, "empates")),
                  "body": (f"<div class='hjb-ten'>{diez}</div><div class='hjb-lg'><span><i style='background:#2563b8'></i>Gana el local · {L}</span>"
                           f"<span><i style='background:#6b7783'></i>Empate · {E}</span><span><i style='background:#7c3aed'></i>Gana el visitante · {V}</span></div>"),
                  "cap": f"{Num(n)} partidos y {'ningún empate' if not E else 'un reparto de puntos' if E == 1 else f'{num(E)} repartos de puntos'}. {c2}"})

        # 2 · la goleada
        dif = (jug.fthg - jug.ftag).abs()
        gol_mid = ""
        if dif.max() >= 3:
            x = jug.assign(_d=dif, _g=jug.fthg + jug.ftag).sort_values(["_d", "_g"], ascending=False).iloc[0]
            gol_mid = x.match_id
            h, a, gh, ga = x.home, x.away, int(x.fthg), int(x.ftag)
            w, l = (h, a) if gh > ga else (a, h)
            ch, ca = FX.colores_dia(h, a)
            G_ = goles(x)
            est = estadio(h)
            tit = f"{Num(max(gh, ga))} en {est}" if ga > gh and est else f"{N.el(w, True)} golea {N.al(l)}"
            cuerpo = (FX.hjb_tira(G_, ch, ca) + FX.hjb_quien(G_, ch, ca, jl)) if G_ else ""
            cap = ""
            if G_:
                cnt = Counter((g["j"], g["pid"]) for g in G_ if not g["og"])
                multi = [(j, p, k) for (j, p), k in cnt.items() if k >= 2]
                if multi and all(k == 2 for *_, k in multi):
                    cap = (f"{jl(*multi[0][:2])} hizo doblete." if len(multi) == 1
                           else f"{lista([jl(j, p) for j, p, _ in multi])} marcaron dos cada uno.")
                elif multi:
                    cap = " ".join(f"{jl(j, p)} {'hizo un triplete' if k == 3 else f'marcó {num(k)}' if k > 3 else 'hizo doblete'}." for j, p, k in multi)
                else:
                    wsd = "home" if w == h else "away"
                    gw_ = list(dict.fromkeys((g["j"], g["pid"]) for g in G_ if g["side"] == wsd and not g["og"]))
                    if 1 < len(gw_) <= 4:
                        cap = f"Marcaron {lista([jl(j, p) for j, p in gw_])}."
            rw = victorias_seguidas(w)
            if rw >= 3:
                cap += f" Es la {ORD[rw] if rw < len(ORD) else f'{rw}.ª'} victoria seguida {e(N.del_(w))}."
            elif w in despues and w in antes and despues[w][0] < antes[w][0]:
                cap += f" {El(w)} sube al {despues[w][0]}.º."
            S.append({"h5": "La goleada", "h3": tit, "t": h, "top": marcador(x), "body": cuerpo + cifras(x, ch, ca), "cap": cap.strip()})

        # 3 · la remontada: quien llegó a ir perdiendo de dos y empató, o perdiendo y ganó
        cands = []
        for x in jug.itertuples():
            if x.fthg + x.ftag < 3:
                continue
            G_ = goles(x)
            if not G_:
                continue
            gh = ga = 0
            peor = {"home": (0, None), "away": (0, None)}
            for g in G_:
                gh, ga = gh + (g["side"] == "home"), ga + (g["side"] == "away")
                for sd, d in (("home", ga - gh), ("away", gh - ga)):
                    if d > peor[sd][0]:
                        peor[sd] = (d, (gh, ga, g))
            for sd in ("home", "away"):
                d, en = peor[sd]
                fr = (gh > ga) - (gh < ga) if sd == "home" else (ga > gh) - (ga < gh)
                if (fr == 1 and d >= 1) or (fr == 0 and d >= 2):
                    cands.append(((x.match_id != gol_mid, d, fr), x, sd, en, G_))
        if cands:
            _, x, sd, (a0, b0, g0), G_ = max(cands, key=lambda z: z[0])
            c = x.home if sd == "home" else x.away
            gh, ga = int(x.fthg), int(x.ftag)
            gano = (gh > ga) if sd == "home" else (ga > gh)
            ch, ca = FX.colores_dia(x.home, x.away)
            tira = FX.hjb_tira([{**g, "lab": f"{sum(z['side'] == 'home' for z in G_[:i + 1])}-{sum(z['side'] == 'away' for z in G_[:i + 1])}"}
                                for i, g in enumerate(G_)], ch, ca, sep=9)
            cap = f"{El(c)} perdía {a0}-{b0} en el {g0['lab']}' y {'acabó ganando' if gano else 'lo empató'} {gh}-{ga}."
            cnt = Counter((g["side"], g["j"], g["pid"]) for g in G_ if not g["og"])
            tri = {s_: [(j, p, k) for (s2, j, p), k in cnt.items() if s2 == s_ and k >= 3] for s_ in ("home", "away")}
            if tri["home"] and tri["away"]:
                cap += f" {jl(*tri['home'][0][:2])} hizo un triplete y {jl(*tri['away'][0][:2])} le respondió con otro."
            elif tri["home"] or tri["away"]:
                j, p, k = (tri["home"] or tri["away"])[0]
                cap += f" {jl(j, p)} {'hizo un triplete' if k == 3 else f'marcó {num(k)}'}."
            # el gol que lo decidió: el último del empate o el que puso por delante para siempre al que remontó
            dec, h_, a_ = None, 0, 0
            for g in G_:
                h_, a_ = h_ + (g["side"] == "home"), a_ + (g["side"] == "away")
                ventaja = (h_ - a_) if sd == "home" else (a_ - h_)
                if g["side"] == sd and (ventaja == 1 if gano else ventaja == 0):
                    dec = g
            if dec and (gano or dec is G_[-1]):
                cuando = (" en el añadido" + (" de la primera parte" if dec["lab"].startswith("45") else "")) if "+" in dec["lab"] else f" en el {dec['lab']}'"
                que = "El gol de la victoria" if gano else "El empate"
                ya = any(dec["j"] == j for z in tri.values() for j, _, _ in z)
                cap += (f" {que} llegó en propia puerta{cuando}." if dec["og"]
                        else f" {'El de la victoria' if gano else 'El último'} llegó{' de penalti' if dec['pen'] else ''}{cuando}." if ya
                        else f" {que} lo marcó {jl(dec['j'], dec['pid'])}{' de penalti' if dec['pen'] else ''}{cuando}.")
            S.append({"h5": "La remontada", "h3": f"Del {a0}-{b0} al {gh}-{ga}", "t": x.home, "top": marcador(x),
                      "body": tira + FX.hjb_cadena(G_, ch, ca, jl, (a0, b0)), "cap": cap})

        # 4 · abajo: la zona de descenso, con la raya
        abajo_ya: set = set()   # los que ya salen aquí no se repiten en «La tabla se mueve» si hay otros
        nT = len(despues)
        nd = 3 if lg == "1" else 4
        fd = nT - nd + 1
        if nT >= 12 and antes:
            entra = [t for t, v in despues.items() if v[0] >= fd and t in antes and antes[t][0] < fd]
            sale = [t for t, v in despues.items() if v[0] < fd and t in antes and antes[t][0] >= fd]
            salvo, dz, col = por_pos.get(fd - 1), por_pos.get(fd), por_pos.get(nT)
            if salvo and dz and col:
                mg = despues[salvo][1] - despues[dz][1]
                if len(entra) == 1 and len(sale) == 1:
                    s_, en_ = sale[0], entra[0]
                    tit = f"{N.el(s_, True)} sale, {N.el(en_)} entra"
                    p1, p2 = despues[s_][1], despues[en_][1]
                    top = b3((JR.ordinal(despues[s_][0]), corto(s_)), (JR.ordinal(despues[en_][0]), corto(en_)),
                             (p1, "puntos los dos") if p1 == p2 else (abs(p1 - p2), "puntos entre los dos"))
                    cap = f"{El(s_)} {res(s_)} y sale del descenso; {el(en_)} {res(en_)} y cae al {despues[en_][0]}.º."
                    foco = en_
                else:
                    tit = (f"{Num(len(entra))} cambios en el descenso" if entra else
                           f"La salvación, a {pts_(mg)}" if mg else "Empatados en la raya del descenso")
                    top = b3((despues[salvo][1], corto(salvo)), (despues[dz][1], corto(dz)), (mg, "puntos de margen"))
                    if entra:
                        cap = f"Entran {lista([el(t) for t in entra])}; salen {lista([el(t) for t in sale])}."
                    else:
                        cap = f"{El(col)} {res(col)} y sigue último, con {pts_(despues[col][1])}."
                        if dz != col and mg > 0:
                            cap += f" {El(dz)} {res(dz)} y se queda a {num(mg)} de la salvación."
                    foco = entra[0] if entra else dz
                filas = ""
                for p in range(max(1, fd - 3), nT + 1):
                    t = por_pos.get(p)
                    if not t:
                        continue
                    d = (antes[t][0] - p) if t in antes else 0
                    fl = f"<span class='up'>▲</span>" if d > 0 else f"<span class='dn'>▼</span>" if d < 0 else "<span class='eq'>=</span>"
                    filas += (f"<div class='r{' on' if d else ''}{' dz' if p >= fd else ''}' style='--i:{p - fd + 4}'><span class='p'>{p}</span>{crests.img(t, 18)}"
                              f"<span>{corto(t)}</span><em>{despues[t][1]}</em>{fl}</div>")
                    if p == fd - 1:
                        filas += "<div class='cut'><span>Descenso</span></div>"
                xf = partido(foco)
                abajo_ya = set(entra) | set(sale)
                S.append({"h5": "Abajo", "h3": tit, "t": ([xf.home] if xf is not None else []) + [foco], "top": top,
                          "body": f"<div class='hjb-mt'>{filas}</div>", "cap": cap})

        # 5 · arriba: lo que saca el líder al segundo, jornada a jornada
        l2 = por_pos.get(2)
        if lider and l2:
            d = despues[lider][1] - despues[l2][1]
            d0 = (antes[lider][1] - antes[l2][1]) if lider in antes and l2 in antes else d
            nuevo = bool(lider0) and lider != lider0
            tit = (f"{N.el(lider, True)}, nuevo líder" if nuevo else f"{N.el(lider, True)} y {N.el(l2)}, empatados arriba" if d == 0
                   else f"{N.el(lider, True)}, {pts_(d)} por delante")
            vals = []
            for j in range(1, md + 1):
                fj = cur[cur.matchday == j].date.max()
                sub = cur[(cur.matchday <= j) | (cur.date <= fj)] if fj == fj else cur[cur.matchday <= j]
                tb = JR._tabla(sub)
                vals.append((tb.get(lider, (0, 0))[1] - tb.get(l2, (0, 0))[1]) if tb else 0)
            rs_, vistos_ = "", set()
            for i, t in enumerate((lider, l2)):
                x = partido(t)
                if x is not None and x.match_id not in vistos_:
                    vistos_.add(x.match_id)
                    rs_ += f"<div style='--i:{i}'>{crests.img(x.home, 20)}<span>{int(x.fthg)}-{int(x.ftag)}</span>{crests.img(x.away, 20)}</div>"

            def forma(t, k=8):
                g = hasta[(hasta.home == t) | (hasta.away == t)].sort_values("date").tail(k)
                R = ["G" if gf > ga else "E" if gf == ga else "P" for gf, ga in
                     (((x.fthg, x.ftag) if x.home == t else (x.ftag, x.fthg)) for x in g.itertuples())]
                return "<span class='hjb-q' role='img' aria-label='Últimos resultados'>" + "".join(
                    f"<i class='{r}{' ult' if i == len(R) - 1 else ''}'></i>" for i, r in enumerate(R)) + "</span>"
            fm = "".join(f"<div>{lk(t, 18)}<span>{corto(t)}</span>{forma(t)}</div>" for t in (lider, l2))
            entre = partido(lider) is not None and partido(l2) is not None and partido(lider).match_id == partido(l2).match_id
            cap = f"{El(lider)} {res(lider)} en el duelo de los dos primeros." if entre else f"{El(lider)} {res(lider)} y {el(l2)} {res(l2)}."
            cap += (" Le adelanta en la tabla." if nuevo else f" La ventaja sube a {pts_(d)}." if d > d0
                    else f" La ventaja baja a {pts_(d)}." if d < d0 else f" La ventaja sigue en {pts_(d)}.")
            xf = partido(lider)
            x2 = partido(l2)
            S.append({"h5": "Arriba", "h3": tit, "t": [z.home for z in (xf, x2) if z is not None] + [lider],
                      "top": b3((despues[lider][1], corto(lider)), (despues[l2][1], corto(l2)), (f"+{d}" if d > 0 else d, "de ventaja")),
                      "body": (f"<div class='hjb-rs'>{rs_}</div>" if rs_ else "") + FX.hjb_ventaja(vals, N.corto(lider)) + f"<div class='hjb-fm'>{fm}</div>",
                      "cap": cap})

        # 6 · los goles, por cuarto de hora (solo si la narración tiene todos los de la jornada)
        todos, completo = [], True
        for x in jug.itertuples():
            G_ = goles(x)
            if G_ is None:
                completo = completo and not (x.fthg + x.ftag)
                continue
            todos += [(g, x) for g in G_]
        if completo and len(todos) >= 6:
            h = [0] * 6
            for g, _ in todos:
                h[min(5, max(0, -(-g["x"] // 15) - 1))] += 1
            mx = max(h)
            TR = ["0-15'", "16-30'", "31-45'", "46-60'", "61-75'", "76'-final"]
            FR = ["el primer cuarto de hora", "del 16' al 30'", "del 31' al descanso", "del 46' al 60'", "del 61' al 75'", "del 76' al final"]
            hist = "".join(f"<div class='{'mx' if v == mx else ''}'><b>{v}</b><i style='height:{round(104 * v / mx)}px;--i:{i}'></i><small>{TR[i]}</small></div>"
                           for i, v in enumerate(h))
            tarde = sorted([z for z in todos if z[0]["k"][0] == 2 and z[0]["x"] >= 85], key=lambda z: z[0]["k"], reverse=True)
            ult = (tarde or sorted(todos, key=lambda z: z[0]["k"], reverse=True))[:3]
            late = "".join(f"<div style='--i:{i + 6}'><em>{e(g['lab'])}'</em>{crests.img(x.home if g['side'] == 'home' else x.away, 16)}"
                           f"<span>{e(g['j']) if g['og'] else jl(g['j'], g['pid'])}</span></div>" for i, (g, x) in enumerate(ult))
            idx = [i for i, v in enumerate(h) if v == mx]
            cap = (f"El rato con más goles fue {FR[idx[0]]}, con {num(mx)}." if len(idx) == 1
                   else f"Los ratos con más goles fueron {lista([FR[i] for i in idx])}, con {num(mx)} cada uno.")
            if tarde:
                cap += f" {'Un gol llegó' if len(tarde) == 1 else f'{Num(len(tarde))} goles llegaron'} a partir del 85'."
            S.append({"h5": "Los goles", "h3": f"{len(todos)} goles, minuto a minuto",
                      "top": b3((sum(h[:3]), "1.ª parte"), (sum(h[3:]), "2.ª parte"), (h[5], "del 76' al final")),
                      "body": (f"<div class='hjb-hist'>{hist}</div><div class='hjb-late'><span class='hjb-k'>Los últimos en llegar</span>{late}</div>"),
                      "cap": cap})

        # 7 · goleadores: los cinco primeros, con lo que marcaron en esta jornada
        if ps is not None and len(ps):
            q = ps[ps.match_id.isin(hasta.match_id) & ps.player_id.notna()].merge(hasta[["match_id", "date"]], on="match_id").sort_values("date")
            q = N.un_nombre(q).assign(pid=q.player_id.map(lambda v: str(int(float(v)))))
            ag = q.groupby("pid").agg(n=("player", "last"), t=("team", "last"), g=("totalGoals", "sum"))
            gj = q[q.match_id.isin(jug.match_id)].groupby("pid").totalGoals.sum()
            ag = ag.assign(gj=[int(gj.get(p_, 0)) for p_ in ag.index], n=[_acentos(n_, p_) for n_, p_ in zip(ag.n, ag.index)])
            top5 = ag[ag.g > 0].reset_index().sort_values(["g", "gj", "n"], ascending=[False, False, True]).head(5)
            if len(top5) >= 3:
                r1, r2 = top5.iloc[0], top5.iloc[1]
                g1, g2 = int(r1.g), int(r2.g)
                k1 = int(gj.get(r1.pid, 0))
                kt = int((top5.g == g1).sum())
                tit = (f"{Num(kt)} empatados a {g1}" if kt >= 3 else f"{r1.n} y {r2.n}, empatados a {g1}" if kt == 2
                       else f"{r1.n} llega a {g1}" if k1 else f"{r1.n} sigue con {g1}")
                corto_j = lambda s: s if len(s) <= 12 else s.split()[-1]
                pk = ""
                barra_j = lambda k, g: f"<u style='width:{100 * k / g:.0f}%'></u>" if k else ""
                for i, r in enumerate(top5.itertuples()):
                    k = int(gj.get(r.pid, 0))
                    pk += (f"<div class='r' style='--i:{i}'>{lk(r.t, 18)}<div class='n'><span>{jl(r.n, r.pid)}{f'<small>+{k} esta jornada</small>' if k else ''}</span>"
                           f"<i style='width:{100 * r.g / g1:.0f}%;--i:{i}'>{barra_j(k, r.g)}</i></div><em>{int(r.g)}</em></div>")
                dob = [(r.n, r.pid, int(gj.get(r.pid, 0))) for r in top5.itertuples() if gj.get(r.pid, 0) >= 2]
                uno = [(r.n, r.pid) for r in top5.itertuples() if gj.get(r.pid, 0) == 1]
                cap = " ".join(f"{jl(n_, p_)} {'hizo doblete' if k == 2 else 'hizo un triplete' if k == 3 else f'marcó {num(k)}'}." for n_, p_, k in dob)
                if uno:
                    cap += f" {lista([jl(*z) for z in uno])} {'también ' if dob else ''}{'marcó' if len(uno) == 1 else 'marcaron'}."
                if not dob and not uno:
                    cap = "Ninguno de los cinco primeros marcó en esta jornada."
                S.append({"h5": "Goleadores", "h3": tit, "t": None if kt >= 3 else list(top5.t),
                          "top": (b3((g1, "goles"), (kt, "empatados arriba"), (int((top5.gj > 0).sum()), "marcaron en la jornada")) if kt >= 3
                                  else b3((g1, e(corto_j(r1.n))), (g2, e(corto_j(r2.n))), (g1 - g2, "de diferencia"))),
                          "body": (f"<div class='hjb-pk'>{pk}</div><div class='hjb-lg'><span><i style='background:#12263a'></i>Antes</span>"
                                   f"<span><i style='background:#f0b23e'></i>En esta jornada</span></div>"),
                          "cap": cap.strip()})

        # 8 · la tabla se mueve
        mov_t = [(t, antes[t][0], v[0]) for t, v in despues.items() if t in antes and antes[t][0] != v[0]]
        if len(mov_t) >= 2:
            mov = sorted(mov_t, key=lambda z: (-abs(z[1] - z[2]), z[2]))[:8]
            up_ = min((z for z in mov_t if z[2] < z[1]), key=lambda z: (z[0] in abajo_ya, z[2] - z[1], z[2]), default=None)
            dn_ = min((z for z in mov_t if z[2] > z[1]), key=lambda z: (z[0] in abajo_ya, z[1] - z[2], z[2]), default=None)
            cs = [(len(mov_t), "cambian de puesto")]
            cs += [(JR.ordinal(z[2]), corto(z[0])) for z in (up_, dn_) if z]
            cap = ""
            if up_:
                cap = f"{El(up_[0])} {res(up_[0])} y sube al {up_[2]}.º"
            if dn_:
                cap += (f"; {el(dn_[0])}" if cap else El(dn_[0])) + f" {res(dn_[0])} y baja al {dn_[2]}.º"
            S.append({"h5": "La tabla se mueve", "h3": "Quién sube y quién baja", "top": b3(*cs[:3]),
                      "body": FX.hjb_slope(mov, crests.img, N.corto), "cap": cap + "."})

        # 9 · las rachas y el partido que viene
        rs = FX.hs_rachas(m, equipos, fin)[:3]
        W2N = {v.lower(): k for k, v in FX._NUM.items()}
        cuenta = lambda fr: next((int(w) if w.isdigit() else W2N[w] for w in fr.lower().split() if w.isdigit() or w in W2N), "")
        cuadros = lambda R: "".join(f"<i class='{k}{' ult' if j == 0 else ''}'></i>" for j, k in enumerate(R))
        rr = "".join(f"<div class='r' style='--i:{i}'>{lk(t, 26)}<div><b>{corto(t)}</b><small>{e(fr)}</small>"
                     f"<span class='hjb-q' role='img' aria-label='Del más reciente al más antiguo'>{cuadros(R)}</span></div>"
                     f"<em>{cuenta(fr)}</em></div>" for i, (t, fr, R, _) in enumerate(rs))
        prox, tipo = None, ""
        fin_tz = fin.tz_localize(TZ) if fin.tzinfo is None else fin
        for r in P.get("rows", []):
            if r.get("score") or r["home"] not in despues or r["away"] not in despues or _ts(r["ko"]) <= fin_tz:
                continue
            ph_, pa_ = despues[r["home"]], despues[r["away"]]
            arr = ph_[0] <= (4 if lg == "1" else 6) and pa_[0] <= (4 if lg == "1" else 6)
            aba = ph_[0] >= fd - 2 and pa_[0] >= fd - 2
            k = (0 if (arr or aba) else 1, abs(ph_[1] - pa_[1]), abs(ph_[0] - pa_[0]))
            if prox is None or k < prox[0]:
                prox, tipo = (k, r), ("abajo" if aba else "arriba" if arr else "")
        top = ""
        if prox:
            r = prox[1]
            ko = _ts(r["ko"])
            ph_, pa_ = despues[r["home"]], despues[r["away"]]
            cuando = _day_label(ko).split(" de ")[0] + (f" · {ko:%H:%M}" if ko.hour or ko.minute else " · Hora por confirmar")
            det = f"los dos con {ph_[1]} puntos" if ph_[1] == pa_[1] else f"{ph_[0]}.º contra {pa_[0]}.º"
            top = (f"<a class='hjb-nx' href='{e(_url(lg, r['sid']))}' target='_top'>{crests.img(r['home'], 32)}<div><b>{corto(r['home'])} – {corto(r['away'])}</b>"
                   f"<small>{e(cuando)} · {det}</small></div>{crests.img(r['away'], 32)}</a>")
        if rs or prox:
            duelo = {"abajo": "un duelo directo", "arriba": "un duelo por arriba"}.get(tipo, "el partido que viene")
            S.append({"h5": "Lo que viene", "h3": (f"Rachas y {duelo}" if rs and prox else "Las rachas" if rs else cap1(duelo)),
                      "t": prox[1]["home"] if prox else None, "top": top,
                      "body": f"<div class='hjb-rr'>{rr}</div>" if rr else "", "cap": ""})
        if len(S) < 3:
            return ""
        S[-1]["body"] += f"<a class='hs-go hj-go' href='{e(_url(lg, f'jornada-{int(md)}'))}' target='_top'>Ver la jornada →</a>"

        def pantalla(s):
            cls, st = ph(s.get("t"))
            big = f"<b class='hjb-big' aria-hidden='true'>{e(s['big'])}</b>" if s.get("big") and cls == "hjb-np" else ""
            top = f"<div class='hjb-top'>{s['top']}</div>" if s.get("top") else ""
            cap = f"<p class='hjb-cap'>{s['cap']}</p>" if s.get("cap") else ""
            return (f"<div class='fe-st-s hjb' aria-hidden='true'><div class='hjb-ph {cls}' style=\"{st}\">{big}<h5>{e(s['h5'])}</h5><h3>{e(s['h3'])}</h3>{top}</div>"
                    f"<div class='hjb-bd'>{s['body']}{cap}</div></div>")
        uid = f"hj-{lg}"
        cards = "".join(pantalla(s) for s in S)
        return (f"<button type='button' class='fe-st-btn hj-btn' data-fe-st='{uid}' aria-haspopup='dialog'>"
                "<svg viewBox='0 0 24 24' aria-hidden='true'><rect x='5' y='2.5' width='14' height='19' rx='2.5'/><path d='M10 9.2v5.6l4.6-2.8z'/></svg>"
                "La jornada en historias</button>"
                f"<div class='fe-st-ov' id='{uid}' hidden role='dialog' aria-modal='true' aria-label='La jornada {md} de {LG[lg][0]} en historias'>"
                f"<div class='fe-st-ph'><div class='fe-st-bar'>{'<i><u></u></i>' * len(S)}</div>"
                f"<button type='button' class='fe-st-x' aria-label='Cerrar las historias'>×</button>{cards}"
                "<div class='fe-st-tap'><button type='button' aria-label='Anterior'></button><button type='button' aria-label='Siguiente'></button></div></div>"
                "<button type='button' class='fe-st-fl' data-d='-1' aria-label='Historia anterior'><svg viewBox='0 0 24 24' aria-hidden='true'><path d='M15 5l-7 7 7 7'/></svg></button>"
                "<button type='button' class='fe-st-fl' data-d='1' aria-label='Historia siguiente'><svg viewBox='0 0 24 24' aria-hidden='true'><path d='M9 5l7 7-7 7'/></svg></button></div>")

    # ---------- así fue la jornada: el último resumen guardado de cada liga (jornada_resumen.py), en cinco tarjetas ----------
    JN: dict = {}

    def cinco(lg, P):
        d = config.ROOT / "data" / ("segunda/jornadas" if lg == "2" else "jornadas")
        J = None
        for f in sorted(d.glob("*-J*.json"), reverse=True) if d.exists() else []:
            try:
                x = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if x.get("estilo") == "futbol" and x.get("lineas"):      # los antiguos hablaban de nuestra lectura: solo en Interno
                J = x
                break
        if not J:
            return ""
        equipos = [t["team"] for t in P.get("table", [])]
        from . import jornada_resumen
        from . import fichas_extra as _FXl
        gm = P.get("gmin") or {}
        try:
            md_j = int(J.get("jornada"))
        except (TypeError, ValueError):
            md_j = None
        # con la jornada, una frase que nombra a un solo equipo («ganó 0-6 en La Rosaleda») encuentra su partido
        tarjetas = jornada_resumen.tarjetas_html(J["lineas"], equipos, lambda t: img(t, 34, lg), e, md=md_j,
                                                 linea=lambda h, a: _FXl.mini_linea_de(gm.get(f"{h}|{a}") or [], h, a, "lcl j5k-l"))
        # la jornada en cifras: goles y cómo se repartieron los resultados
        cif = jornada_resumen.cifras_html((P.get("jstats") or {}).get(str(int(J["jornada"]))))
        JN[lg] = int(J["jornada"])
        try:
            hist = historias(lg, P, J, equipos)
        except Exception as ex:   # las historias no pueden tumbar la Portada
            print(f"[aviso] historias de la jornada ({lg}): {ex}")
            hist = ""
        return (f"<article class='j5' data-lg='{lg}' style='--c:{LG[lg][1]}'><header><div class='j5-tt'><b>{LG[lg][0]}</b><span>Jornada {int(J['jornada'])}</span></div>{cif}</header>"
                f"{hist}<div class='j5-s' tabindex='0'>{tarjetas}</div>"
                f"<a class='j5-go' href='{e(_url(lg, 'jornada-' + str(int(J['jornada']))))}' target='_top'>Ver la jornada →</a></article>")
    def cinco_f():
        """Liga F no tiene resumen escrito de la jornada: las cifras de la última cerrada y su resultado más abultado, como en
        «Resúmenes de la jornada» de su Temporada (21/12/2026)."""
        J = PF.get("jornada")
        if not J:
            return ""
        from . import jornada_resumen
        md_ = int(J["md"])
        m_ = J["mayor"]
        eqs = [t["team"] for t in frows]
        cab = "El partido con más goles" if m_.get("empate") else "El resultado más abultado"
        txt = jornada_resumen.resalta(f"{e(_nc(m_['home'], 'f'))} {m_['hg']}-{m_['ag']} {e(_nc(m_['away'], 'f'))}", eqs)
        tarj = (f"<div class='j5k'><span class='j5k-t'><span class='j5k-c'>{img(m_['home'], 34, 'f')}{img(m_['away'], 34, 'f')}</span></span>"
                f"<b class='j5k-d'>{m_['hg']}<i>-</i>{m_['ag']}</b><p>{cab}: {txt}.</p></div>")
        JN["f"] = md_
        return (f"<article class='j5' data-lg='f' style='--c:{LG['f'][1]}'><header><div class='j5-tt'><b>{LG['f'][0]}</b><span>Jornada {md_}</span></div>"
                f"{jornada_resumen.cifras_html(J['stats'])}</header><div class='j5-s' tabindex='0'>{tarj}</div>"
                f"<a class='j5-go' href='{e(_url('f', 'jornada-' + str(md_)))}' target='_top'>Ver la jornada →</a></article>")
    cinco_html = cinco("1", P1) + cinco("2", P2) + cinco_f()
    # el título lleva el número de la jornada de cada liga (21/12/2026); con el selector se ve el de la liga elegida
    cinco_tit = "".join(f"<span data-lg='{lg}'>Así fue la jornada {n}</span>" for lg, n in JN.items())

    # ---------- las crónicas: el marcador, quién marcó, las cifras del partido y la primera frase de la crónica propia ----------
    def entradilla(lg, mid):
        f = config.ROOT / "data" / ("segunda/cronicas" if lg == "2" else "cronicas") / f"{mid}.json"
        try:
            txt = json.loads(f.read_text(encoding="utf-8")).get("cronica", "")
        except (OSError, ValueError):
            return ""
        m_ = re.search(r"\*\*Resultado:\*\*\s*(.+?[.!?])(?=\s|$)(\s*(.+?[.!?])(?=\s|$))?", txt, re.S)
        if not m_:
            return ""
        t = m_.group(1).strip()
        sig = (m_.group(3) or "").strip()
        # «El Sevilla ganó 6-1.» sola se queda corta: va con la frase siguiente si cuenta el partido (no «Goles: …»)
        if len(t) < 60 and sig and "**" not in sig and not re.match(r"^[\wÁÉÍÓÚáéíóúñÑ ]{1,12}:", sig) and not sig.startswith("Tiros") and len(t) + len(sig) < 300:
            t = f"{t} {sig}"
        return re.sub(r"[*_]", "", t).strip()

    def card_cron(x):
        g = x["score"]
        if not x.get("st"):      # los partidos que la portada saca de la base por fecha traen sus cifras aparte
            x = {**x, **((P1 if x["lg"] == "1" else P2).get("jugados") or {}).get(x.get("mid"), {})}
        w = 0 if g[0] > g[1] else (2 if g[1] > g[0] else 1)
        ch, ca = (_fondo_oscuro(crests.color(t), LG[x["lg"]][1]) for t in (x["home"], x["away"]))
        def goles(k):
            L = (x.get("gol") or [[], []])[k]
            return "".join(f"<li>{e(n.split()[-1] if len(n) > 16 else n)}{f' <i>×{c}</i>' if c > 1 else ''}</li>" for n, c in L[:6])   # todos los que marcaron
        gl = (f"<div class='kr-g'><ul>{goles(0)}</ul><span aria-hidden='true'></span><ul>{goles(1)}</ul></div>" if (goles(0) or goles(1)) else "")
        st = x.get("st") or {}
        def duelo(t, a, b, pc=False):
            tot = (a + b) or 1
            u = " %" if pc else ""
            return (f"<div class='kr-d'><b>{a}{u}</b><span class='kr-db'><i style='flex:{max(a, .001)}'></i><i style='flex:{max(b, .001)}'></i></span><b>{b}{u}</b>"
                    f"<small>{t}</small></div>")
        ds = ""
        if st.get("tiros"):
            ds += duelo("Tiros", *st["tiros"])
        if st.get("puerta"):
            ds += duelo("A puerta", *st["puerta"])
        if st.get("pos") is not None:
            ds += duelo("Posesión", st["pos"], 100 - st["pos"], True)
        elif st.get("corners"):
            ds += duelo("Córners", *st["corners"])
        return (f"<a class='kr' href='{e(x['href'])}' target='_top'>"
                f"<div class='kr-top' style='--h:{ch};--a:{ca}'><span class='kr-e{' w' if w == 0 else ''}'>{crests.img(x['home'], 46)}<b>{e(nombres.corto(x['home']))}</b></span>"
                f"<span class='kr-sc'>{g[0]}<i>-</i>{g[1]}</span>"
                f"<span class='kr-e{' w' if w == 2 else ''}'>{crests.img(x['away'], 46)}<b>{e(nombres.corto(x['away']))}</b></span>{gl}</div>"
                f"<div class='kr-b'><div class='kr-ds'>{ds}</div><p class='kr-t'>{_jr_res(e(x['_ent']), [x.get('home'), x.get('away')])}</p><span class='kr-go'>Leer la crónica →</span></div></a>")
    cron_lg = {}
    for lg in ("1", "2"):
        xs = []
        for x in done:
            if x["lg"] != lg or not x.get("mid"):
                continue
            ent = entradilla(lg, x["mid"])
            if ent:
                xs.append({**x, "_ent": ent})
            if len(xs) == 6:
                break
        cron_lg[lg] = xs
    # 21/12/2026: «Últimos resultados» y «Las crónicas» son un solo bloque: arriba las crónicas (las tarjetas de siempre) y debajo
    # los resultados que no tienen crónica, en formato «Marcador», sin repetir los de arriba
    res_html = ""
    for lg in ("1", "2", "f"):
        con_c = cron_lg.get(lg) or []
        mids = {x["mid"] for x in con_c}
        sin_c = [x for x in done_lg.get(lg) or [] if not (x.get("mid") and x["mid"] in mids)]
        partes = (_caja(con_c, card_cron, "strip krs") if con_c else "") + (_caja(sin_c, card_done, "rgrid") if sin_c else "")
        if partes:
            res_html += f"<div class='lgb rc' data-lg='{lg}' style='--c:{LG[lg][1]}'><h3>{LG[lg][0]}</h3>{partes}</div>"

    today_lbl = f"{_day_label(now)}"
    # ---------- cabecera: lo que guarda la plataforma (y el acierto de las recomendadas cuando haya bastantes) ----------
    miles = lambda v: f"{v:,}".replace(",", ".")
    n_par = n_jug = n_pron = 0
    jugadores = set()
    for path in (config.ROOT / "data" / "futbol.db", config.ROOT / "data" / "segunda" / "futbol.db"):
        if not path.exists():
            continue
        try:
            with sqlite3.connect(path) as con:
                n_par += con.execute("SELECT COUNT(*) FROM matches WHERE fthg IS NOT NULL").fetchone()[0]
                n_jug += con.execute("SELECT COUNT(*) FROM pbp_events").fetchone()[0]
                jugadores |= {r[0] for r in con.execute("SELECT DISTINCT player_id FROM player_stats")}
                ult = con.execute("SELECT match_id, run_id FROM catalog WHERE kind='live' ORDER BY rowid DESC LIMIT 1").fetchone()
                if ult:
                    n_pron = max(n_pron, con.execute("SELECT COUNT(DISTINCT market || '|' || outcome) FROM catalog WHERE kind='live' "
                                                     "AND match_id = ? AND run_id = ?", ult).fetchone()[0])
        except Exception:
            pass
    cifras = []
    # el porcentaje de acierto de las apuestas no va en la portada (6/12/2026): el balance completo se sigue en Interno
    if n_par:
        cifras.append((miles(n_par), "partidos analizados"))
    if n_jug:
        cifras.append((miles(n_jug), "jugadas estudiadas"))
    if jugadores:
        cifras.append((miles(len(jugadores)), "jugadores con ficha"))
    if n_pron:
        cifras.append((str(n_pron), "mercados calculados por partido"))
    cifras = cifras[:4]
    mast = (f"<section class='mast'><div class='mast-txt'><span class='mast-k'><i class='mast-dot'></i><span data-today>{e(today_lbl)}</span></span>"
            f"<h1 class='mast-t'>Al Segundo <b>Palo</b></h1>"
            f"<p class='mast-s'>Cada partido de LaLiga, explicado antes de que empiece y contado cuando acaba.</p></div>"
            f"<div class='mast-n'>" + "".join(f"<div><b>{v}</b><span>{e(t)}</span></div>" for v, t in cifras) + "</div></section>")
    # cabecera a pantalla completa: lo primero que se ve es la marca, no un partido (9/12/2026); desde el 17/12, «Al Segundo Palo»
    # en Bebas Neue con la jugada dibujada a tiza (boceto C)
    ligas = "".join(f"<a class='pf-lg' href='{e(_url(k))}' target='_top'><i>{i:02d}</i><b>{e(n)}</b><span>{e(t)}</span></a>"
                    for i, (k, n, t) in enumerate((("1", "Primera", "LaLiga EA Sports"), ("2", "Segunda", "LaLiga Hypermotion"),
                                                   ("f", "Liga F", "Fútbol femenino"), ("q", "Quiniela", "Los quince de la semana")), 1) if _url(k))
    full = (f"<section class='pt-full'>{PIZARRA}<div class='pf-in'><div class='pf-top'>"
            f"<p class='pf-k'><span class='mast-dot'></span><span data-today>{e(today_lbl)}</span></p>"
            f"<h1 class='pf-t' aria-label='Al Segundo Palo'>{_tema.marca_svg('pf-i', tiza=True)}<span>Al Segundo <b>Palo</b></span></h1>"
            f"<p class='pf-s'>Cada partido de LaLiga, explicado antes de que empiece y contado cuando acaba.</p></div>"
            f"<div class='pf-bot'><nav class='pf-cta' aria-label='Ligas'>{ligas}</nav>"
            f"<div class='pf-n'>" + "".join(f"<div><b>{v}</b><span>{e(t)}</span></div>" for v, t in cifras) + "</div></div>"
            + "<a class='pf-dn' href='#pt-sigue' aria-label='Bajar'>Sigue</a></div></section>")
    # ---------- el dato del día (47A, 10/12/2026): una tarjeta que cambia sola, con su escudo; las rayas y las flechas dejan elegir ----------
    dd_l1, dd_l2 = [("1", d) for d in (P1.get("datos") or [])], [("2", d) for d in (P2.get("datos") or [])]
    dd_xs = [x for par in zip(dd_l1, dd_l2) for x in par] + dd_l1[len(dd_l2):] + dd_l2[len(dd_l1):]
    # 14/12/2026: «El dato» cambia cada día. Van todos (hasta 20 por liga) y la página se queda con los ocho del día
    dd_xs = [(lg, d) for lg, d in dd_xs if d.get("t") and d.get("k") and d.get("txt")][:40]
    dato = ""
    if dd_xs:
        sl_ = "".join(f"<div class='dd-s{' on' if i == 0 else ''}' data-eq='{e(lg + '|' + d['t'])}' aria-hidden='{'false' if i == 0 else 'true'}'>{img(d['t'], 64, lg)}<div class='dd-t'>"
                      f"<span class='dd-lg' style='--c:{'#f0b23e' if lg == '1' else '#3fc1c9'}'>{LG[lg][0]}</span><b>{e(d['k'])}</b>"
                      f"<p><strong>{e(_nc(d['t'], lg))}</strong> · {e(d['txt'])}</p></div></div>" for i, (lg, d) in enumerate(dd_xs))
        rayas = "".join(f"<button type='button' aria-label='Dato {i + 1}' aria-pressed='{'true' if i == 0 else 'false'}' data-i='{i}'></button>"
                        for i in range(min(8, len(dd_xs))))
        flechas = ("<span class='dd-fl'><button type='button' class='dd-f' data-d='-1' aria-label='Dato anterior'></button>"
                   "<button type='button' class='dd-f' data-d='1' aria-label='Dato siguiente'></button></span>")   # 10/12/2026: «una flechita para ir pasando»
        dato = (f"<section class='dd' aria-label='El dato' aria-live='polite'><h2 class='dd-h'>El dato</h2><div class='dd-v'>{sl_}</div>"
                f"{f'<div class=dd-r><div class=dd-ry>{rayas}</div>{flechas}</div>' if len(dd_xs) > 1 else ''}</section>")
    # «Juegos del día» (23/12/2026): la franja que lleva a los dos juegos, justo debajo de «El dato»
    juego = ""
    try:
        from . import juegos as _jg
        juego = _jg.franja_html(_url("g")) if _url("g") else ""
    except Exception as ex_:
        print(f"[portada] sin los juegos del día: {ex_}")
    # ---------- la temporada en cifras (28A, 10/12/2026): debajo de la clasificación, se cuentan solas al llegar ----------
    try:
        from . import temporada_extra as _tx
        cifras_cab = (_tx.cifras_html(P1.get("cifras") or {}, "1", "cabeza") + _tx.cifras_html(P2.get("cifras") or {}, "2", "cabeza")
                      + _tx.cifras_html(PF.get("cifras") or {}, "f", "cabeza"))
        cifras_pt = (_tx.cifras_html(P1.get("cifras") or {}, "1", "resto") + _tx.cifras_html(P2.get("cifras") or {}, "2", "resto")
                     + _tx.cifras_html(PF.get("cifras") or {}, "f", "resto"))
    except Exception as ex_:
        print(f"[portada] sin las cifras de la temporada: {ex_}")
        cifras_pt = cifras_cab = ""
    # ---------- marcador: los últimos resultados pasan bajo la barra ----------
    def tk(x):
        g = x["score"]
        # 13/12/2026 (aprobado): cada resultado dice de qué liga es, para no mezclar Liga F con Primera y Segunda
        return (f"<a class='tk-i' href='{e(x['href'])}' target='_top'><span class='tk-lg' style='--c:{TK_C.get(x['lg'], '#8cc4f5')}'>{LG[x['lg']][0]}</span>"
                f"{img(x['home'], 20, x['lg'])}<span class='tk-n'>{e(_nc(x['home'], x['lg']))}</span>"
                f"<b class='tk-s'>{g[0]}<i>-</i>{g[1]}</b><span class='tk-n'>{e(_nc(x['away'], x['lg']))}</span>{img(x['away'], 20, x['lg'])}</a>")
    tk_items = "".join(tk(x) for x in done[:18])
    ticker = (f"<div class='tick' role='region' aria-label='Últimos resultados'><span class='tk-k'>Resultados</span>"
              f"<div class='tk-v'><div class='tk-r'>{tk_items}<span class='tk-dup' aria-hidden='true'>{tk_items}</span></div></div></div>") if tk_items else ""
    from . import fichas_extra as _fxh   # el visor de las historias (el mismo de la previa)
    page = f"""<meta charset="utf-8"><title>Al Segundo Palo</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Roboto+Condensed:wght@500;700&display=swap">
<style>{CSS}
{PCSS}
{_fxh.hist_css()}{HJ_CSS}
</style>
<script>(() => {{   // sin saltos al cargar (revisión del 17/12/2026): la barra empieza ya escondida y la pantalla de la marca
  // se enseña cuando han llegado sus letras (o al segundo y medio, si no llegan)
  const r = document.documentElement; r.classList.add("lb-pt");
  const ok = () => r.classList.add("pf-ok"); setTimeout(ok, 1500);
  try {{ Promise.all([document.fonts.load('400 100px "Bebas Neue"'), document.fonts.load('400 30px "Anton"')]).then(ok, ok); }} catch (e) {{ ok(); }}
}})();</script>
{appbar_html("h", buscar=True)}
{full}
{ticker}
<div class="stage" id="pt-sigue">{PITCH_SVG}<div class="stage-in">
  {'' if full else mast}
  {dato}
  {juego}
  <div class="pt-top">
  <section class="pt-hero">
    <div class="pt-hl">{hero}</div>
    <div class="pt-hr">{pick}{quin}</div>
  </section>
  </div>
</div></div>
<div class="wrap pt" id="contenido" role="main" tabindex="-1">
  <div class="pt-lg">
  <div class="lgsel" id="lgsel" role="group" aria-label="Elegir liga">
    <button type="button" data-lg="1" aria-pressed="true" style="--c:#f0b23e"><b>Primera</b><span>Apuestas, fichas y estadísticas</span></button>
    <button type="button" data-lg="2" aria-pressed="false" style="--c:#3fc1c9"><b>Segunda</b><span>Fichas, apuestas y clasificación</span></button>
    <button type="button" data-lg="f" aria-pressed="false" style="--c:#b48ce6"><b>Liga F</b><span>Quién llega mejor a cada partido</span></button>
  </div>
  {cd_html}
  {f'<section><h2 class="pt-h">Próximos partidos</h2>{up_html}</section>' if up_html else ''}
  {f'<section><h2 class="pt-h">Resultados y crónicas</h2>{res_html}</section>' if res_html else ''}
  <section><h2 class="pt-h">Clasificaciones</h2><div class="tbs">{tables}</div></section>
  {f'<section><h2 class="pt-h">Goleadores</h2><div class="gss">{sc}</div></section>' if sc else ''}
  {f'<section><h2 class="pt-h">{cinco_tit}</h2><div class="j5s">{cinco_html}</div></section>' if cinco_html else ''}
  {f'<section><h2 class="pt-h">La temporada en cifras</h2>{cifras_cab}{_pleg("Ver toda la temporada en cifras", cifras_pt)}</section>' if cifras_pt else ''}
  {f'<section><h2 class="pt-h">En la prensa</h2>{press_vis}{_pleg("Ver más noticias", press_html + mas_html)}</section>' if press else ''}
  </div>
  <section id="sigue-ligas"><h2 class="pt-h">Sigue en cada liga</h2><div class="tiles">{''.join(tiles)}</div></section>
  <section><h2 class="pt-h">Cómo funciona</h2><div class="how">
    <div><div class="ill"><span class="n">1</span><svg viewBox="0 0 300 120" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><g fill="none" stroke="rgba(255,255,255,.22)" stroke-width="2"><rect x="20" y="12" width="260" height="96"/><line x1="150" y1="12" x2="150" y2="108"/><circle cx="150" cy="60" r="18"/><rect x="20" y="36" width="34" height="48"/><rect x="246" y="36" width="34" height="48"/></g><g fill="none" stroke="#f0b23e" stroke-width="3" stroke-linecap="round"><path d="M80 86 C110 70 120 40 170 38" stroke-dasharray="7 6"/><path d="M164 31 L172 38 L163 44"/></g><g stroke="#fff" stroke-width="3" stroke-linecap="round"><path d="M200 72 l10 10 M210 72 l-10 10"/><path d="M226 46 l10 10 M236 46 l-10 10"/></g><g fill="#fff"><circle cx="80" cy="86" r="6"/><circle cx="104" cy="52" r="6"/></g></svg></div><div class="tx"><h3>Antes del partido</h3><p>Cómo llega cada equipo, quién falta y por dónde se puede decidir.</p></div></div>
    <div><div class="ill"><span class="n">2</span><svg viewBox="0 0 300 120" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><g transform="rotate(-6 150 60)"><rect x="80" y="26" width="140" height="70" fill="#fff"/><rect x="80" y="26" width="140" height="18" fill="#f0b23e"/><line x1="182" y1="44" x2="182" y2="96" stroke="#12263a" stroke-width="2" stroke-dasharray="4 4"/><rect x="92" y="54" width="70" height="8" fill="#12263a"/><rect x="92" y="70" width="48" height="6" fill="#9aa8b6"/><rect x="190" y="58" width="22" height="22" fill="#12263a"/></g></svg></div><div class="tx"><h3>Dos apuestas por partido</h3><p>Una sencilla y otra con más cuota, cada una con su motivo.</p></div></div>
    <div><div class="ill"><span class="n">3</span><svg viewBox="0 0 300 120" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><g transform="rotate(4 150 60)"><rect x="86" y="18" width="128" height="88" fill="#fff"/><rect x="96" y="28" width="108" height="14" fill="#12263a"/><rect x="96" y="50" width="50" height="34" fill="#f0b23e"/><g fill="#9aa8b6"><rect x="152" y="50" width="52" height="5"/><rect x="152" y="60" width="52" height="5"/><rect x="152" y="70" width="40" height="5"/><rect x="96" y="90" width="108" height="5"/></g></g></svg></div><div class="tx"><h3>Después, la crónica</h3><p>Al acabar contamos qué pasó, por qué y qué cambia para la jornada siguiente.</p></div></div>
  </div></section>
  {site_footer("Fuentes: ESPN (resultados, calendario, clasificaciones, goleadores, escudos y logotipos), football-data.co.uk, "
               "combinacionganadora.com (quiniela) y las noticias de Marca, AS, Mundo Deportivo, Relevo y ESPN.")}
</div>
{RELDATE_JS}{CRL_JS}{REL_JS}{PT_JS}{_fxh.hist_js()}"""
    OUT.parent.mkdir(parents=True, exist_ok=True)
    from . import tema
    from . import fotos
    from . import report as _rp
    page = _rp.es_texto(page, flechas=False)   # «53 %» como en Primera y Segunda (un solo formato en todo el panel)
    page = fotos.solo_usadas(page)   # solo el crédito de las fotos que enseña la Portada
    page = crests.with_crests(es_decimals(page))
    try:   # buscador de las tres ligas (v4, 18/12/2026): al final, para que no le toquen las comas de los decimales
        idx_js, cr_css = busca_tres()
        import re as _re2
        falta = "".join(r for r in _re2.findall(r"\.crx-[\w-]+\{[^}]*\}", cr_css) if r.split("{")[0] + "{" not in page)
        page = page.replace("</style>", falta + "</style>", 1) + idx_js
    except Exception as ex:
        print(f"[aviso] buscador de la Portada: {ex}")
    OUT.write_text(tema.aplicar(page), encoding="utf-8")
    fotos.copy_to(OUT.parent)
    return str(OUT)


def busca_tres() -> tuple[str, str]:
    """El buscador de la Portada (v4, aprobado el 18/12/2026): equipos, partidos, jugadores y entrenadores de Primera,
    Segunda y Liga F a la vez. Sale de los índices que ya lleva el panel de cada liga (window.LAB_BUSCA) y cada
    resultado abre la ficha en el panel de su liga. Los escudos que la Portada no enseña se copian de ese panel."""
    import json as _json
    import re as _re
    from .report import BUSCA_JS
    R = config.ROOT / "reports"
    idx, css, ya = [], [], set()
    def _oficial_de(q: str, k: str) -> str:
        if k == "f":      # Liga F: el buscador de su panel ya pone el club con su nombre corto
            return q
        inv = {v: c for c, v in nombres.CORTO.items()}
        return nombres.oficial(inv.get(q, q))
    for liga, path, k in (("Primera", R / "panel.html", "1"), ("Segunda", R / "segunda" / "panel.html", "2"),
                          ("Liga F", R / "ligaf" / "panel.html", "f")):
        url = config.PANEL_URLS.get(k, "")
        if not url or not path.exists():
            continue
        s = path.read_text(encoding="utf-8")
        m = _re.search(r"window\.LAB_BUSCA = (\[.*?\]);(?:window|</script>)", s, _re.S)
        if not m:
            continue
        reglas = dict(_re.findall(r"\.crx-([\w-]+)\{background-image:url\(([^)]+)\)\}", s))
        for x in _json.loads(m.group(1)):
            d = str(x[2])
            t = "e" if x[1] == "Equipo" else "a" if d.startswith("ar-") else d[:2] if d[:2] in ("p-", "f-") else "j" if d.startswith("j/") else "n"
            t = {"p-": "p", "f-": "p"}.get(t, t)
            dest = ("j-" + d[2:]) if d.startswith("j/") else d
            cid = x[3] if len(x) > 3 else ""
            if cid and cid in reglas and cid not in ya:
                ya.add(cid); css.append(f".crx-{cid}{{background-image:url({reglas[cid]})}}")
            if t == "j" and k in ("1", "2"):      # 21/12/2026: todos con la misma forma, papel · club corto · liga («Jugador · Córdoba · Segunda»)
                sub = f"Jugador · {nombres.corto(str(x[1]))}"
            else:
                sub = " · ".join(_oficial_de(q, k) for q in str(x[1]).split(" · "))     # el club con el nombre de LaLiga, como en los paneles
            idx.append([x[0], f"{sub} · {liga}", f"{url}#{dest}", cid, (x[4] if len(x) > 4 else "") or x[0],
                        x[5] if len(x) > 5 else {}, t])
    if not idx:
        return "", ""
    js = BUSCA_JS
    for a, b in (('const tipo = x => x[1] === "Equipo" ? "e" : x[2].slice(0, 3) === "ar-" ? "a" : x[2].slice(0, 2) === "p-" ? "p" : x[2].slice(0, 2) === "j/" ? "j" : "n";',
                  'const tipo = x => x[6];'),
                 ('<a href="#${x[2]}">', '<a href="${esc(x[2])}" target="_top">'),
                 ('No hay ningún equipo, partido, jugador, entrenador ni árbitro con ese nombre.',
                  'No hay ningún equipo, partido, jugador, entrenador ni árbitro con ese nombre en Primera, Segunda ni Liga F.')):
        assert a in js, a
        js = js.replace(a, b)
    data = _json.dumps(idx, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return f"<script>window.LAB_BUSCA = {data};</script>{js}", "".join(css)


# el escudo abre la ficha del equipo en el panel de su liga
CRL_JS = """
<script>
document.addEventListener("click", ev => {
  const c = ev.target.closest(".crl[data-href]");
  if (!c) return;
  ev.preventDefault(); ev.stopPropagation();
  const a = document.createElement("a"); a.href = c.dataset.href; a.target = "_top"; document.body.appendChild(a); a.click(); a.remove();
}, true);
</script>"""

# líneas de medio campo, de fondo en la cabecera
PITCH_SVG = ("<svg class='mast-pitch' viewBox='0 0 420 240' aria-hidden='true'><g fill='none' stroke='currentColor' stroke-width='2'>"
             "<rect x='10' y='10' width='400' height='220'/><line x1='210' y1='10' x2='210' y2='230'/><circle cx='210' cy='120' r='46'/>"
             "<circle cx='210' cy='120' r='3' fill='currentColor'/><rect x='10' y='62' width='64' height='116'/><rect x='10' y='94' width='22' height='52'/>"
             "<rect x='346' y='62' width='64' height='116'/><rect x='388' y='94' width='22' height='52'/>"
             "<path d='M74 92 A30 30 0 0 1 74 148'/><path d='M346 92 A30 30 0 0 0 346 148'/></g></svg>")

# selector de liga, cuenta atrás y carruseles de la portada
PT_JS = """
<script>
// el dato del día: cambia cada seis segundos mientras se ve y nadie lo toca; las rayas eligen uno
(() => {
  const box = document.querySelector(".dd"); if (!box) return;
  // los ocho del día (14/12/2026): cada día toca el tramo siguiente de la lista, así que en unos días salen todos
  const todos = [...box.querySelectorAll(".dd-s")], ry = [...box.querySelectorAll(".dd-ry button")];
  const hoy = new Date(), dia = Math.floor(Date.UTC(hoy.getFullYear(), hoy.getMonth(), hoy.getDate()) / 864e5);
  const N = Math.min(ry.length || 1, todos.length), ini = (dia * N) % todos.length;
  // 18/12/2026: un dato por equipo y día («no puede ser que haya 3 datos sobre el mismo equipo»)
  const sl = [], eqs = new Set();
  for (let i = 0; i < todos.length && sl.length < N; i++) {
    const x = todos[(ini + i) % todos.length], q = x.dataset.eq || "";
    if (q && eqs.has(q)) continue;
    eqs.add(q); sl.push(x);
  }
  ry.slice(sl.length).forEach(b => b.remove()); ry.length = sl.length;
  todos.forEach(x => { if (!sl.includes(x)) x.remove(); x.classList.remove("on"); x.setAttribute("aria-hidden", "true"); });
  sl.forEach(x => x.parentNode.appendChild(x));
  sl[0].classList.add("on"); sl[0].setAttribute("aria-hidden", "false");
  if (sl.length < 2) return;
  const quieto = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let k = 0, tm = 0, visto = false, encima = false;
  const ve = (n, d = 1) => {
    box.classList.toggle("atras", d < 0);           // hacia atrás, el dato entra por la izquierda
    const o = sl[k]; k = (n + sl.length) % sl.length;
    if (o !== sl[k]) { o.classList.remove("on"); o.classList.add("out"); o.setAttribute("aria-hidden", "true"); setTimeout(() => o.classList.remove("out"), 500); }
    sl[k].classList.add("on"); sl[k].setAttribute("aria-hidden", "false");
    ry.forEach((b, i) => b.setAttribute("aria-pressed", i === k ? "true" : "false"));
    sigue();
  };
  const sigue = () => { clearTimeout(tm); if (!quieto && visto && !encima && !document.hidden) tm = setTimeout(() => ve(k + 1), 6000); };
  ry.forEach(b => b.addEventListener("click", () => ve(+b.dataset.i, +b.dataset.i < k ? -1 : 1)));
  box.querySelectorAll(".dd-f").forEach(b => b.addEventListener("click", () => ve(k + +b.dataset.d, +b.dataset.d)));
  box.addEventListener("pointerenter", () => { encima = true; clearTimeout(tm); });
  box.addEventListener("pointerleave", () => { encima = false; sigue(); });
  box.addEventListener("focusin", () => { encima = true; clearTimeout(tm); });
  box.addEventListener("focusout", () => { encima = false; sigue(); });
  document.addEventListener("visibilitychange", sigue);
  if ("IntersectionObserver" in window) new IntersectionObserver(es => { visto = es[0].isIntersecting; if (visto) sigue(); else clearTimeout(tm); }).observe(box);
  else { visto = true; sigue(); }
})();
// «Sigue»: baja despacio hasta la jornada en vez de saltar (10/12/2026: «no me mola que te baje tan de golpe»)
document.addEventListener("click", ev => {
  const a = ev.target.closest(".pf-dn"); if (!a) return;
  const t = document.getElementById("pt-sigue"); if (!t) return;
  ev.preventDefault();
  const y0 = scrollY, bar = document.querySelector(".appbar"), y1 = t.getBoundingClientRect().top + scrollY - (bar ? bar.offsetHeight : 0);
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) { scrollTo(0, y1); return; }
  const dur = 1300, t0 = performance.now(), ease = x => x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
  const paso = now => { const k = Math.min(1, (now - t0) / dur); scrollTo(0, y0 + (y1 - y0) * ease(k)); if (k < 1) requestAnimationFrame(paso); };
  requestAnimationFrame(paso);
});
// selector de liga: una liga cada vez en próximos, resultados, clasificación, crónicas y goleadores
(() => {
  const sel = document.getElementById("lgsel"); if (!sel) return;
  const ab = document.querySelector(".appbar");
  // la barra de la Portada es fija y solo se ve al pasar la pantalla de inicio (html.lb-on): el selector queda justo debajo
  const alto = () => {
    const pos = ab ? getComputedStyle(ab).position : "";
    const h = pos === "sticky" ? ab.offsetHeight : pos === "fixed" && document.documentElement.classList.contains("lb-on") ? ab.offsetHeight : 0;
    sel.style.setProperty("--ab", h + "px");
  };
  if (ab) new MutationObserver(() => { alto(); pega(); }).observe(document.documentElement, {attributes: true, attributeFilter: ["class"]});
  const poner = (lg, guardar) => {
    document.body.dataset.lg = lg;
    sel.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.lg === lg)));
    // una sección sin nada de esa liga (la Liga F no tiene crónicas ni goleadores) no deja el rótulo suelto
    document.querySelectorAll(".pt-lg > section").forEach(s => {
      const xs = s.querySelectorAll("[data-lg]"); if (!xs.length) return;
      s.hidden = ![...xs].some(x => x.dataset.lg === lg);
    });
    window.dispatchEvent(new Event("resize"));
    if (guardar) try { localStorage.setItem("lab-liga", lg); } catch (e) {}
  };
  let ini = "1"; try { ini = localStorage.getItem("lab-liga") || "1"; } catch (e) {}
  if (!["1", "2", "f"].includes(ini)) ini = "1";
  sel.addEventListener("click", ev => { const b = ev.target.closest("button[data-lg]"); if (b) poner(b.dataset.lg, true); });
  const lee = () => sel.getBoundingClientRect().top <= (parseFloat(sel.style.getPropertyValue("--ab")) || 0) + 1 && scrollY > 0;
  const pinta = on => { if (sel.classList.contains("pegado") !== on) sel.classList.toggle("pegado", on); };
  function pega() { pinta(lee()); }
  (window.__labSc = window.__labSc || []).push({lee, pinta});
  alto(); window.addEventListener("resize", alto); poner(ini, false); pega();
})();
// pizarra de la cabecera: el balón sigue los pases una sola vez y se queda junto a la portería
(() => {
  const b = document.querySelector(".pz-b");
  if (!b || !b.animate || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const P = [[0, 0], [140, -70], [280, 20], [430, -200], [600, -170]];
  let L = [0]; for (let i = 1; i < P.length; i++) L.push(L[i - 1] + Math.hypot(P[i][0] - P[i - 1][0], P[i][1] - P[i - 1][1]));
  b.animate(P.map((q, i) => ({ transform: "translate(" + q[0] + "px," + q[1] + "px)", offset: L[i] / L[L.length - 1] })),
            { duration: 1800, delay: 1550, easing: "ease-in-out", fill: "forwards" });
})();
// cuenta atrás: el primer partido de cada liga que aún no ha empezado; al llegar a cero pasa al siguiente
(() => {
  const ws = [...document.querySelectorAll(".cdw")]; if (!ws.length) return;
  const pad = n => String(n).padStart(2, "0");
  const tick = () => {
    const now = Date.now();
    ws.forEach(w => {
      let cur = null;
      w.querySelectorAll(".cd").forEach(a => { const on = !cur && Date.parse(a.dataset.ko) > now; a.hidden = !on; if (on) cur = a; });
      w.classList.toggle("vacio", !cur);
      if (!cur) return;
      let s = Math.floor((Date.parse(cur.dataset.ko) - now) / 1000);
      const d = Math.floor(s / 86400); s -= d * 86400;
      const h = Math.floor(s / 3600); s -= h * 3600;
      const m = Math.floor(s / 60); s -= m * 60;
      const set = (u, v) => { const el = cur.querySelector('[data-u="' + u + '"]'); if (el && el.textContent !== v) el.textContent = v; return el; };
      const de = set("d", String(d)); set("h", pad(h)); set("m", pad(m)); set("s", pad(s));
      if (de) { de.parentElement.hidden = d === 0; de.nextElementSibling.textContent = d === 1 ? "día" : "días"; }
    });
  };
  tick(); setInterval(tick, 1000);
})();
// flechas de «Próximos partidos»: con ratón la fila no se puede arrastrar
document.querySelectorAll(".stw").forEach(w => {
  const st = w.querySelector(".strip"), p = w.querySelector(".st-b.p"), n = w.querySelector(".st-b.n");
  if (!st || !p || !n) return;
  const ver = () => { p.hidden = st.scrollLeft < 8; n.hidden = st.scrollLeft + st.clientWidth > st.scrollWidth - 8; };
  const ir = d => st.scrollBy({left: d * Math.max(232, st.clientWidth - 232), behavior: "smooth"});
  p.addEventListener("click", () => ir(-1)); n.addEventListener("click", () => ir(1));
  st.addEventListener("keydown", ev => { if (ev.key === "ArrowRight") { ir(1); ev.preventDefault(); } if (ev.key === "ArrowLeft") { ir(-1); ev.preventDefault(); } });
  st.addEventListener("scroll", ver, {passive: true}); window.addEventListener("resize", ver); ver();
});
// «Próximos partidos»: la fecha larga solo si cabe entera en la franja de todas las tarjetas; si no, la corta en todas
document.querySelectorAll(".pgrid").forEach(g => {
  let w0 = -1;
  const ajusta = () => {
    if (!g.offsetWidth || g.offsetWidth === w0) return;
    w0 = g.offsetWidth; const c = g.querySelector(".mc"), a = c ? c.offsetWidth : 0;   // ancho de la tarjeta (antes, «container queries»: costaban 30 ms en cada cambio)
    g.classList.toggle("w-g", a >= 340); g.classList.toggle("w-s", a > 0 && a < 270); g.classList.add("dfit");
    const corta = [...g.querySelectorAll(".mc-top > span:first-child")].some(x => x.scrollWidth > x.clientWidth + 1);
    if (corta) g.classList.remove("dfit");
  };
  if (window.ResizeObserver) new ResizeObserver(ajusta).observe(g); else ajusta();
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => { w0 = -1; ajusta(); });
});
</script>"""

# «hace 3 h», «ayer»… en las noticias
REL_JS = """
<script>
(() => {
  const now = Date.now();
  document.querySelectorAll("[data-rel]").forEach(el => {
    const t = Date.parse(el.dataset.rel); if (isNaN(t)) return;
    const h = Math.round((now - t) / 3.6e6);
    el.textContent = h < 1 ? "hace un momento" : h < 24 ? `hace ${h} h` : h < 48 ? "ayer" : `hace ${Math.round(h / 24)} días`;
  });
})();
</script>"""

# Fondo de la cabecera de marca: una pizarra táctica dibujada (campo, una jugada y sus remates), sin fotos (9/12/2026)
PIZARRA = ("<svg class='pf-pz' viewBox='0 0 1050 680' preserveAspectRatio='xMidYMid slice' aria-hidden='true'>"
           "<g class='pz-l' fill='none' stroke='#f1e6d0' stroke-width='2.5'>"
           "<rect x='20' y='20' width='1010' height='640' pathLength='1'/><path d='M525 20V660' pathLength='1'/>"
           "<circle cx='525' cy='340' r='92' pathLength='1'/>"
           "<rect x='20' y='138' width='165' height='404' pathLength='1'/><rect x='20' y='248' width='55' height='184' pathLength='1'/>"
           "<path d='M185 268a92 92 0 0 1 0 144' pathLength='1'/>"
           "<rect x='865' y='138' width='165' height='404' pathLength='1'/><rect x='975' y='248' width='55' height='184' pathLength='1'/>"
           "<path d='M865 268a92 92 0 0 0 0 144' pathLength='1'/></g>"
           "<g class='pz-j' fill='none' stroke='#f0b23e' stroke-width='3' stroke-linecap='round'>"
           "<path d='M330 500L470 430' pathLength='1'/><path d='M470 430L610 520' pathLength='1'/><path d='M610 520L760 300' pathLength='1'/>"
           "<path d='M760 300L930 330' pathLength='1'/></g>"
           "<g class='pz-p' fill='#f1e6d0'><circle cx='330' cy='500' r='9'/><circle cx='470' cy='430' r='9'/><circle cx='610' cy='520' r='9'/>"
           "<circle cx='760' cy='300' r='9'/></g>"
           "<g class='pz-t' fill='#f0b23e'><circle cx='930' cy='330' r='16'/><circle cx='900' cy='250' r='8'/><circle cx='945' cy='395' r='11'/>"
           "<circle cx='855' cy='360' r='6'/><circle cx='890' cy='440' r='7'/><circle cx='965' cy='300' r='9'/></g>"
           "<circle class='pz-b' cx='330' cy='500' r='7' fill='#fff'/></svg>")

# «La jornada en historias» (aprobada el 11/12/2026): el botón en «Así fue la jornada» y lo de dentro de cada pantalla
HJ_CSS = """
.j5 > .hj-btn { margin: 14px 18px 4px; }
.fe-st-s p { text-align: justify; }
a.fe-st-a.hj-go { align-self: flex-start; margin-top: 18px; background: #f0b23e; color: #12263a; font: 700 13px var(--display); letter-spacing: .08em;
  text-transform: uppercase; padding: 10px 14px; border-radius: 0; }
a.fe-st-a.hj-go:hover { background: #ffc85a; box-shadow: none; }
"""

PCSS = """
.dd { position: relative; overflow: hidden; isolation: isolate; margin: 0 0 18px; padding: 18px 22px 20px; background: var(--navy, #12263a); color: #fff;
  box-shadow: 0 0 0 1px rgba(255,255,255,.08) inset, 0 18px 36px -24px rgba(0,0,0,.7); }
.dd::after { content: ""; position: absolute; right: -40px; top: 0; bottom: 0; width: 150px; background: #f0b23e; transform: skewX(-20deg); opacity: .12; z-index: -1; }
.dd-h { display: flex; justify-content: flex-start; align-items: center; gap: 10px; margin: 0 0 14px; font: 400 20px/1 var(--titular, "Anton", sans-serif); letter-spacing: .03em; text-transform: uppercase; color: #fff; }
.dd-h::before { content: ""; width: 8px; height: 20px; background: #f0b23e; transform: skewX(-16deg); }
.dd-v { display: grid; }
.dd-s { grid-area: 1 / 1; display: flex; gap: 18px; align-items: center; min-width: 0; opacity: 0; visibility: hidden; transform: translateX(30px);
  transition: opacity .45s, transform .45s cubic-bezier(.2,.8,.2,1), visibility 0s .45s; }
.dd-s.on { opacity: 1; visibility: visible; transform: none; transition: opacity .45s, transform .45s cubic-bezier(.2,.8,.2,1), visibility 0s; }
.dd-s.out { transform: translateX(-30px); }
.dd-s .crl, .dd-s > .cr, .dd-s > img { flex: none; filter: drop-shadow(0 6px 10px rgba(0,0,0,.45)); }
.dd-t { min-width: 0; }
.dd-lg { display: inline-block; font: 700 10.5px var(--display); letter-spacing: .1em; text-transform: uppercase; color: var(--c); }
.dd-t b { display: block; font: 400 44px/1 var(--titular, "Anton", sans-serif); color: #fff; letter-spacing: .01em; }
.dd-t p { margin: 6px 0 0; font: 500 14.5px/1.45 var(--body); color: #e3e9ef; text-align: justify; text-align-last: left; }
.dd-t p strong { color: #fff; }
.dd-r { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-top: 14px; }
.dd-ry { display: flex; flex-wrap: nowrap; gap: 4px; min-width: 0; }   /* una sola fila; la raya se ve fina pero se pulsa en 28 px de alto */
.dd-ry button { flex: 0 1 24px; min-width: 10px; height: 28px; padding: 0; border: 0; cursor: pointer;
  background: linear-gradient(rgba(255,255,255,.3), rgba(255,255,255,.3)) center / 100% 4px no-repeat; transition: flex-basis .25s; }
.dd-ry button[aria-pressed="true"] { background-image: linear-gradient(#f0b23e, #f0b23e); flex-basis: 34px; }
.dd-ry button:hover { background-image: linear-gradient(rgba(255,255,255,.6), rgba(255,255,255,.6)); } .dd-ry button:focus-visible { outline: 2px solid #f0b23e; outline-offset: 3px; }
.dd-fl { display: flex; gap: 8px; flex: none; }
.dd-f { position: relative; width: 44px; height: 44px; padding: 0; border: 0; border-radius: 0; background: #1d3d5c; box-shadow: inset 0 -3px 0 #f0b23e;
  font-size: 0; color: transparent; cursor: pointer; transition: background-color .15s; }
.dd-f::after { content: ""; position: absolute; left: 50%; top: 50%; margin: -6px 0 0 -6px; width: 8px; height: 8px; border-right: 2px solid #f0b23e; border-bottom: 2px solid #f0b23e; transform: translateX(-2px) rotate(-45deg); }
.dd-f[data-d="-1"]::after { transform: translateX(2px) rotate(135deg); }
.dd-f:hover { background: #24496d; }
.dd-f:focus-visible { outline: 2px solid #f0b23e; outline-offset: 3px; }
.dd.atras .dd-s:not(.on) { transform: translateX(-30px); } .dd.atras .dd-s.out { transform: translateX(30px); }
@media (max-width: 560px) { .dd { padding: 16px 16px 18px; } .dd-s { gap: 12px; align-items: flex-start; } .dd-t b { font-size: 34px; } .dd-t p { font-size: 13.5px; } }
@media (prefers-reduced-motion: reduce) { .dd-s, .dd-s.on, .dd.atras .dd-s:not(.on), .dd.atras .dd-s.out { transition: none; transform: none; } .dd-f { transition: none; } }
.pt-full { position: relative; isolation: isolate; overflow: hidden; min-height: min(calc(100svh - 96px), 760px); display: grid;
  background: radial-gradient(120% 90% at 85% 40%, #1d4468 0%, #12263a 55%, #0c1a29 100%); color: #fff; }
.pt-full::before { content: ""; position: absolute; inset: 0; z-index: -2; opacity: .5;
  background-image: linear-gradient(rgba(241,230,208,.07) 1px, transparent 1px), linear-gradient(90deg, rgba(241,230,208,.07) 1px, transparent 1px);
  background-size: 44px 44px; -webkit-mask-image: linear-gradient(90deg, transparent 0%, #000 60%); mask-image: linear-gradient(90deg, transparent 0%, #000 60%); }
.pf-pz { position: absolute; z-index: -1; right: -6%; top: 40%; width: min(78%, 1050px); height: auto; transform: translateY(-50%) perspective(1400px) rotateX(28deg) rotateZ(-6deg);
  -webkit-mask-image: linear-gradient(90deg, transparent 0%, #000 42%); mask-image: linear-gradient(90deg, transparent 0%, #000 42%); }
.pz-l { opacity: .34; } .pz-l > * { stroke-dasharray: 1; stroke-dashoffset: 1; animation: pz-traza 2.4s ease-out .15s forwards; }
/* la jugada se dibuja una vez y se queda quieta (opción B de la 4, 10/12/2026): cada pase se traza con tiza y el balón lo sigue */
.pz-j path { stroke-dasharray: 1; stroke-dashoffset: 1; opacity: .9; animation: pz-traza .45s ease-out forwards; }
.pz-j path:nth-child(1) { animation-delay: 1.5s; } .pz-j path:nth-child(2) { animation-delay: 1.95s; } .pz-j path:nth-child(3) { animation-delay: 2.4s; } .pz-j path:nth-child(4) { animation-delay: 2.85s; }
.pz-b { opacity: 0; animation: pz-ve .3s ease-out 1.4s forwards; filter: drop-shadow(0 0 5px rgba(255,255,255,.7)); }
.pz-p circle { opacity: 0; animation: pz-ve .4s ease-out 1.3s forwards; }
.pz-t circle { opacity: 0; transform-box: fill-box; transform-origin: center; animation: pz-tiro .6s cubic-bezier(.2,1.6,.4,1) forwards; }
.pz-t circle:nth-child(1) { animation-delay: 3.1s; } .pz-t circle:nth-child(2) { animation-delay: 3.3s; } .pz-t circle:nth-child(3) { animation-delay: 3.45s; }
.pz-t circle:nth-child(4) { animation-delay: 3.6s; } .pz-t circle:nth-child(5) { animation-delay: 3.75s; } .pz-t circle:nth-child(6) { animation-delay: 3.9s; }
@keyframes pz-traza { to { stroke-dashoffset: 0; } } @keyframes pz-ve { to { opacity: 1; } } @keyframes pz-corre { to { stroke-dashoffset: -14; } }
@keyframes pz-tiro { from { opacity: 0; transform: scale(.2); } to { opacity: .9; transform: scale(1); } }
html.lb-pt:not(.pf-ok) .pf-in { opacity: 0; } .pf-in { transition: opacity .35s ease; }
.pf-in { width: 100%; max-width: 1200px; margin: 0 auto; padding-block: 22px 96px; padding-left: max(16px, env(safe-area-inset-left, 0px));
  padding-right: max(16px, env(safe-area-inset-right, 0px)); display: grid; align-content: space-between; gap: 28px; }
.pf-top, .pf-bot { display: grid; gap: 16px; justify-items: start; } .pf-bot { justify-items: stretch; }
.pf-k { margin: 0; display: inline-flex; align-items: center; gap: 10px; font: 700 13px var(--display); letter-spacing: .16em; text-transform: uppercase; color: #e7ecf1; }
.pf-t { margin: 0; display: flex; align-items: center; gap: .22em; font: 400 clamp(60px, 11.5vw, 176px)/.9 "Bebas Neue", "Anton", "Roboto Condensed", sans-serif !important;
  text-transform: uppercase !important; letter-spacing: .01em !important; color: #fff; }
.pf-t > span { min-width: 0; text-wrap: balance; } .pf-t b { font-weight: 400; color: #f0b23e; }
.pf-i { width: 1.05em; height: auto; flex: none; color: #e9eef3; overflow: visible; }
.pf-s { margin: 0; max-width: 46ch; font-size: clamp(16px, 1.5vw, 20px); line-height: 1.45; color: #e7ecf1; }
.pf-cta { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); border-top: 1px solid rgba(241,230,208,.3); }
.pf-lg { position: relative; display: grid; grid-template-columns: auto 1fr; gap: 2px 12px; align-items: baseline; padding: 16px 18px 16px 0; color: #fff; text-decoration: none;
  border-bottom: 1px solid rgba(241,230,208,.3); }
.pf-lg::after { content: ""; position: absolute; left: 0; bottom: -1px; height: 3px; width: 100%; background: #f0b23e; transform: scaleX(0); transform-origin: left; transition: transform .25s ease; }
.pf-lg:hover::after, .pf-lg:focus-visible::after { transform: scaleX(1); }
.pf-lg i { font: 700 12px var(--display); font-style: normal; letter-spacing: .08em; color: #f0b23e; }
.pf-lg b { font: 400 clamp(24px, 2.6vw, 36px)/1 "Anton", var(--display); text-transform: uppercase; letter-spacing: .01em; transition: transform .2s ease; }
.pf-lg:hover b { transform: translateX(6px); } .pf-lg span { grid-column: 2; font-size: 12.5px; color: #b9c6d3; }
.pf-n { display: flex; flex-wrap: wrap; gap: 10px 34px; }
.pf-n div { display: grid; gap: 2px; } .pf-n b { font: 400 clamp(26px, 3.2vw, 44px)/1 "Anton", var(--display); color: #fff; } .pf-n span { font-size: 12.5px; color: #cfd8e2; }
.pf-dn { position: absolute; left: 50%; bottom: 10px; transform: translateX(-50%); display: grid; justify-items: center; gap: 8px; padding: 6px 12px;
  color: #b3c1d0; text-decoration: none; font: 700 11px var(--display); letter-spacing: .18em; text-transform: uppercase; transition: color .2s; }
.pf-dn:hover { color: #fff; }
.pf-dn::after { content: ""; width: 2px; height: 36px; background: linear-gradient(#f0b23e, rgba(240,178,62,0)); transform-origin: top; animation: pf-baja 2.6s ease-in-out infinite; }
@keyframes pf-baja { 0% { transform: scaleY(.25); opacity: .35; } 55% { transform: scaleY(1); opacity: 1; } 100% { transform: scaleY(1); opacity: 0; } }
@media (max-width: 760px) { .pt-full { min-height: min(calc(100svh - 110px), 700px); } .pf-in { padding-block: 16px 96px; gap: 22px; }
  .pf-pz { width: 135%; right: -12%; top: 42%; opacity: .7; } .pf-cta { grid-template-columns: 1fr 1fr; } .pf-lg { padding: 12px 8px 12px 0; } .pf-lg span { display: none; } .pf-n { gap: 12px 22px; } }
@media (prefers-reduced-motion: reduce) { .pf-dn::after, .pz-j path { animation: none; opacity: 1; stroke-dashoffset: 0; } .pz-b { animation: none; opacity: 1; transform: translate(600px, -170px); } .pz-l > * { animation: none; stroke-dashoffset: 0; } .pz-p circle, .pz-t circle { animation: none; opacity: .9; } }

.pt { display: grid; gap: 34px; padding-top: 18px; }
.pt-top { display: grid; gap: 14px; }
.pt-lg { display: grid; gap: 34px; min-width: 0; } .pt-lg > section { min-width: 0; }
.lgb.rc > .stw + .rgrid { margin-top: 18px; }
/* franja de estadio a todo lo ancho: cabecera, partido de la jornada y accesos; acaba a mitad de los accesos */
.stage { position: relative; overflow: hidden; color: #fff; --cs: 9.7vw; }
/* acaba en el corte inclinado del fondo (futbol/fondo.py): el azul por debajo de las tarjetas y el filo ámbar */
.stage::after { content: ""; position: absolute; inset: 0; pointer-events: none; background: #f0b23e;
  clip-path: polygon(0 calc(100% - 6px), 100% calc(100% - var(--cs) - 6px), 100% calc(100% - var(--cs)), 0 100%); }
.stage::before { content: ""; position: absolute; inset: 0; pointer-events: none; clip-path: polygon(0 0, 100% 0, 100% calc(100% - var(--cs)), 0 100%);
  background: radial-gradient(ellipse 55% 60% at 12% -10%, rgba(140,196,245,.30), transparent 70%),
    radial-gradient(ellipse 45% 55% at 92% 0%, rgba(140,196,245,.20), transparent 70%),
    linear-gradient(180deg, #0b1825 0%, #10273b 100%); }
.stage .mast-pitch { position: absolute; left: 50%; top: -60px; width: 1100px; max-width: none; height: auto; transform: translateX(-30%) rotate(-6deg);
  color: rgba(255,255,255,.055); pointer-events: none; }
.stage-in { position: relative; z-index: 1; max-width: 1200px; margin: 0 auto; display: grid; gap: 22px; padding-block: 34px 38px;
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
.mast { display: grid; grid-template-columns: minmax(0, 1fr) auto; grid-template-areas: "k k" "t t" "s n"; column-gap: 28px; align-items: end; }
.mast-txt { display: contents; } .mast-k { grid-area: k; justify-self: start; } .mast-t { grid-area: t; } .mast-s { grid-area: s; align-self: start; } .mast-n { grid-area: n; }
.mast-k { display: inline-flex; align-items: center; gap: 9px; font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .14em; color: var(--sky); }
.mast-dot { width: 8px; height: 8px; border-radius: 50% !important; background: #3ddc84; position: relative; }
.mast-dot::after { content: ""; position: absolute; inset: 0; border-radius: 50%; background: rgba(61,220,132,.6); opacity: 0; pointer-events: none; animation: pulso 2.2s 5; }
@keyframes pulso { 0% { transform: scale(1); opacity: 1; } 70%, 100% { transform: scale(3); opacity: 0; } }
.mast-t { margin: 6px 0 14px; font: 700 clamp(40px, 6.4vw, 80px)/.95 var(--brand); text-transform: uppercase; letter-spacing: -.01em; }
.mast-t b { color: transparent; background: linear-gradient(90deg, #8cc4f5, #d6ecff 60%, #8cc4f5); -webkit-background-clip: text; background-clip: text; }
.mast-s { margin: 0; max-width: 50ch; font-size: 16px; line-height: 1.45; color: #c6d4e1; }
.mast-n { display: flex; gap: 10px; }
.mast-n div { display: grid; align-content: start; gap: 6px; width: 150px; padding: 13px 14px 15px; background: rgba(255,255,255,.06);
  border-top: 3px solid var(--sky); backdrop-filter: blur(4px); }
.mast-n b { font: 700 36px/1 var(--display); letter-spacing: -.01em; } .mast-n b small { font-size: .55em; color: var(--sky); margin-left: 2px; } .mast-n span { font-size: 12.5px; line-height: 1.3; color: #b9c9d8; }
.stage .ph-hero { border-color: rgba(255,255,255,.10); box-shadow: 0 24px 48px -20px rgba(0,0,0,.6); }
.stage .ptpick { background: linear-gradient(160deg, #1d4466, #14304a); border: 1px solid rgba(140,196,245,.22); }
.stage .ptpick:hover { background: linear-gradient(160deg, #22507a, #173857); }
.stage .quin { border-color: transparent; }
/* marcador de resultados bajo la barra */
.tick { display: flex; align-items: stretch; height: 40px; background: #07111b; color: #dfe9f2; border-bottom: 1px solid rgba(140,196,245,.18); overflow: hidden; }
.tk-k { position: relative; z-index: 1; display: flex; align-items: center; padding: 0 16px 0 max(16px, env(safe-area-inset-left, 0px)); background: var(--sky); color: #07111b;
  font: 700 12.5px var(--display); text-transform: uppercase; letter-spacing: .1em; clip-path: polygon(0 0, 100% 0, calc(100% - 10px) 100%, 0 100%); padding-right: 24px; }
.tk-v { flex: 1; min-width: 0; overflow: hidden; -webkit-mask: linear-gradient(90deg, transparent, #000 24px, #000 calc(100% - 40px), transparent); mask: linear-gradient(90deg, transparent, #000 24px, #000 calc(100% - 40px), transparent); }
.tk-r { display: flex; width: max-content; height: 100%; animation: tk 70s linear infinite; }
.tk-r:hover { animation-play-state: paused; }
.tk-dup { display: flex; }
@keyframes tk { to { transform: translateX(-50%); } }
.tk-i { display: flex; align-items: center; gap: 7px; padding: 0 20px; height: 100%; white-space: nowrap; color: inherit; text-decoration: none;
  border-right: 1px solid rgba(255,255,255,.08); font: 500 13.5px var(--display); text-transform: uppercase; }
.tk-i:hover { background: rgba(140,196,245,.10); }
.tk-lg { font: 700 10px var(--display); letter-spacing: .1em; text-transform: uppercase; color: var(--c); border: 1px solid var(--c); padding: 1px 5px; margin-right: 2px; }
.tk-s { font: 700 15px var(--display); color: #fff; background: rgba(255,255,255,.10); padding: 1px 8px; } .tk-s i { font-style: normal; margin: 0 3px; color: var(--sky); }
@media (prefers-reduced-motion: reduce) { .tk-r { animation: none; } .tk-v { overflow-x: auto; } .tk-dup { display: none; } .mast-dot::after { animation: none; } }
.pt-h { margin: 0 0 14px; font: 700 30px/1 var(--display); color: var(--navy); text-transform: uppercase; letter-spacing: -.005em; display: flex; align-items: center; gap: 12px; }
.pt-h::before { content: ""; flex: none; width: 9px; height: 26px; background: var(--accent); transform: skewX(-16deg); }
.pt-h::after { content: ""; flex: 1; height: 2px; background: linear-gradient(90deg, var(--navy), var(--line-2) 40%, transparent); }
.pt-hero { display: grid; grid-template-columns: minmax(0, 1.75fr) minmax(280px, 1fr); gap: 16px; align-items: stretch; }
/* 17/12/2026: la foto del partido de la jornada llega hasta abajo de la columna (apuesta + quiniela), sin hueco debajo */
.pt-hl { display: grid; } .pt-hl > .hero-a { display: grid; } .pt-hl > .hero-a > .ph-hero { height: auto; }
.pt-hr { display: grid; gap: 16px; grid-template-rows: auto 1fr; }
.hero-a { display: block; text-decoration: none; color: inherit; } .hero-a .ph-hero { height: 100%; } .hero-a .ph-img { min-height: 100%; }
.hero-st .st-t .cr { width: 84px; height: 84px; } .hero-st .st-t b { font-size: 28px; }
.ptpick { position: relative; display: grid; gap: 6px; padding: 18px 20px; background: var(--navy); color: #fff; text-decoration: none; overflow: hidden; }
.ptpick .k { font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .08em; color: var(--sky); }
.pk-teams { display: flex; align-items: center; gap: 10px; } .pk-teams i { font: 700 13px var(--display); font-style: normal; color: var(--sky); }
.pk-teams .pk-m { display: grid; margin-left: 6px; font-size: 13.5px; color: #c9d6e2; } .pk-m small { font: 700 11.5px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--sky); }
.pk-why { font-size: 14px; line-height: 1.45; color: #dbe5ee; }
.pk-f { display: flex; justify-content: space-between; align-items: center; gap: 10px; margin-top: 6px; padding-top: 12px; border-top: 1px solid rgba(255,255,255,.18); }
.pk-n { font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .06em; color: var(--navy); background: var(--sky); padding: 4px 9px; }
.pk-btn { font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .05em; color: #fff; border: 1.5px solid rgba(255,255,255,.7); padding: 7px 14px; transition: background .15s, color .15s; }
.ptpick:hover .pk-btn { background: #fff; color: var(--navy); }
.pk-teams .cr { filter: drop-shadow(0 2px 4px rgba(0,0,0,.4)); }
.pk-l { font: 700 26px/1.1 var(--display); }
.pk-w { font: 700 12.5px var(--display); text-transform: uppercase; letter-spacing: .05em; color: #c9d6e2; }
.pk-go { margin-top: 4px; font: 700 12.5px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--sky); }
.pk-p { font: 700 40px/1 var(--display); color: #fff; } .pk-p small { display: block; font: 400 12.5px var(--body); color: #c9d6e2; margin-top: 4px; }
.ring { position: absolute; right: 18px; top: 46px; width: 78px; height: 78px; border-radius: 50% !important;
  background: conic-gradient(var(--sky) var(--v), rgba(255,255,255,.12) 0); -webkit-mask: radial-gradient(circle, transparent 27px, #000 28px); mask: radial-gradient(circle, transparent 27px, #000 28px); }
.ptpick:hover { background: #1a3550; }
.quin { display: grid; grid-template-rows: auto 1fr auto; background: #fff; border: 1px solid var(--line); text-decoration: none; color: var(--fg); }
.quin-h { display: flex; justify-content: space-between; align-items: center; padding: 10px 14px; background: #d50f25; color: #fff; }
.quin-h b { font: 700 19px var(--display); text-transform: uppercase; } .quin-h span { font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .05em; }
.quin-g { display: grid; grid-template-columns: 1fr 1fr; gap: 4px 14px; padding: 10px 14px; align-content: center; }
.qm-r { display: grid; grid-template-columns: 18px repeat(3, 1fr); gap: 3px; align-items: center; }
.qm-r em { font: 700 11px var(--display); font-style: normal; color: #d50f25; text-align: right; padding-right: 3px; }
.qm-r i { font: 700 10.5px/17px var(--display); font-style: normal; text-align: center; border: 1px solid #d50f25; color: #d50f25; height: 17px; }
.qm-r i.on { background: #d50f25; color: #fff; }
.quin-f { display: flex; justify-content: space-between; gap: 8px; padding: 9px 14px; border-top: 1px solid var(--line); font-size: 13px; color: var(--muted); }
.quin-f b { color: var(--navy); font: 700 15px var(--display); margin-right: 2px; } .quin-f .qf-n { font: 400 13px var(--body); color: var(--muted); text-transform: none; } .quin-f span:last-child { font: 700 12.5px var(--display); text-transform: uppercase; color: #d50f25; }
.tiles { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }
.tile { position: relative; overflow: hidden; display: grid; align-content: start; gap: 4px; padding: 16px 18px; background: var(--c); color: #fff; text-decoration: none; }
.tile::before { content: ""; position: absolute; inset: 0; background: linear-gradient(160deg, rgba(255,255,255,.10), transparent 55%); }
.tile .wm { position: absolute; right: -26px; top: -18px; width: 150px; height: 150px; opacity: .22; filter: grayscale(.2); }
.tile .tl-logo { position: absolute; top: 14px; right: 16px; width: auto; height: 34px; }
.tile .tl-logo2 { height: 26px; top: 18px; }
.tile .wq { font: 700 92px/1 var(--display); opacity: .2; width: auto; height: auto; right: -6px; top: -4px; letter-spacing: -.04em; }
.tl-n { position: relative; font: 700 30px/1 var(--display); text-transform: uppercase; letter-spacing: .01em; }
.tl-b { position: relative; font: 700 15px var(--display); color: #fff; opacity: .92; } .tl-s { position: relative; font-size: 13px; opacity: .8; }
.tl-a { position: relative; font-size: 13px; opacity: .92; }
.j5s { display: grid; gap: 16px; }
.j5 { min-width: 0; }
.j5 header { display: flex; flex-wrap: wrap; align-items: center; gap: 14px 30px; padding: 14px 18px; background: var(--navy); color: #fff; border-left: 5px solid var(--c); }
.j5-tt { display: grid; gap: 3px; margin-right: auto; } .j5-tt b { font: 700 24px/1 var(--display); text-transform: uppercase; }
.j5-tt span { font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .06em; color: var(--sky); }
.j5-n { display: flex; gap: 24px; } .j5-n span { display: grid; gap: 2px; } .j5-n b { font: 700 32px/1 var(--display); }
.j5-n small, .j5-l { font: 500 11px var(--display); text-transform: uppercase; letter-spacing: .05em; color: #b9c9d9; }
.j5-r { flex: 1 1 260px; max-width: 400px; display: grid; gap: 6px; min-width: 0; }
.j5-b { display: flex; gap: 2px; height: 12px; } .j5-b span { min-width: 4px; } .j5-b span:first-child { border-radius: 4px 0 0 4px; } .j5-b span:last-child { border-radius: 0 4px 4px 0; }
.j5-b .l, .j5-l .l::before { background: #fff; } .j5-b .x, .j5-l .x::before { background: #7f93a8; } .j5-b .v, .j5-l .v::before { background: var(--sky); }
.j5-l { display: flex; flex-wrap: wrap; gap: 3px 14px; } .j5-l span::before { content: ""; display: inline-block; width: 9px; height: 9px; margin-right: 5px; border-radius: 2px; }
.j5-l b { color: #fff; font-size: 13px; margin-left: 3px; }
.j5-s { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(214px, 1fr); gap: 10px; overflow-x: auto; scroll-snap-type: x mandatory; padding: 10px 0 8px; scrollbar-width: thin; }
.j5k { scroll-snap-align: start; display: grid; grid-template-columns: minmax(0, 1fr); align-content: start; gap: 9px; padding: 14px 14px 16px; background: var(--surface); border: 1px solid var(--line); border-top: 3px solid var(--c); min-width: 0;
  transition: transform .16s, box-shadow .16s; }
.j5k:hover { transform: translateY(-3px); box-shadow: 0 10px 22px rgba(11,27,44,.12); }
.j5k-t { display: flex; align-items: center; justify-content: space-between; gap: 8px; min-height: 36px; } .j5k-c { display: flex; align-items: center; gap: 7px; }
.j5k-t em { font: 700 34px/1 var(--display); font-style: normal; color: var(--line-2); }
.j5k > * { min-width: 0; }
.j5k-d { font: 700 42px/1 var(--display); color: var(--navy); display: flex; flex-wrap: wrap; align-items: baseline; min-width: 0; overflow-wrap: anywhere; } .j5k-d i { font-style: normal; margin: 0 4px; color: var(--accent); }
.j5k-d small { margin-left: 7px; font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }
.j5k p { margin: 0; font: 400 14px/1.45 var(--body); color: var(--fg); }
.j5-go { display: inline-block; margin-top: 4px; font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--accent); text-decoration: none; } .j5-go:hover { text-decoration: underline; }
.strip.krs { grid-auto-columns: minmax(300px, 1fr); }
.kr { scroll-snap-align: start; display: grid; grid-template-rows: auto auto 1fr auto; background: var(--surface); border: 1px solid var(--line); color: var(--fg); text-decoration: none; min-width: 0;
  transition: transform .16s, box-shadow .16s; }
/* todas las tarjetas a la misma altura: cada fila (equipos y goleadores, cifras, texto, enlace) se alinea con la de al lado */
@supports (grid-template-rows: subgrid) { .strip.krs { grid-template-rows: repeat(4, auto); row-gap: 0; } .strip.krs > .kr { grid-row: span 4; grid-template-rows: subgrid; } }
.kr-top { align-content: start; }
.kr-b { display: contents; }
.kr-ds { padding: 13px 14px 0; } .kr-t { padding: 12px 14px 0; } .kr-go { padding: 12px 14px 14px; }
.kr:hover { transform: translateY(-3px); box-shadow: 0 10px 24px rgba(11,27,44,.14); }
.kr-top { position: relative; display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: center; gap: 8px; padding: 16px 12px 12px; color: #fff;
  background: linear-gradient(105deg, var(--h) 0 49.7%, var(--a) 50.3% 100%); }
.kr-top::before { content: ""; position: absolute; inset: 0; background: linear-gradient(180deg, rgba(7,17,27,.18), rgba(7,17,27,.6)); }
.kr-top > * { position: relative; }
.kr-e { display: grid; justify-items: center; gap: 6px; min-width: 0; } .kr-e b { max-width: 100%; font: 700 15px/1.1 var(--display); text-transform: uppercase; text-align: center; text-wrap: balance; }   /* «REAL SOCIED…» cortado (17/12/2026): en dos líneas si no cabe */
.kr-sc { font: 700 46px/1 var(--display); text-shadow: 0 2px 10px rgba(0,0,0,.4); white-space: nowrap; } .kr-sc i { font-style: normal; margin: 0 5px; opacity: .65; }
.kr-g { grid-column: 1 / -1; display: grid; grid-template-columns: minmax(0, 1fr) 46px minmax(0, 1fr); padding-top: 8px; border-top: 1px solid rgba(255,255,255,.22); }
.kr-g ul { list-style: none; margin: 0; padding: 0; text-align: center; font: 500 12.5px/1.4 var(--body); color: #eef4fa; } .kr-g li i { font-style: normal; font-weight: 700; color: #fff; }
.kr-ds { display: grid; gap: 7px; }
.kr-d { display: grid; grid-template-columns: 40px minmax(0, 1fr) 40px; grid-template-areas: ". t ." "a b c"; align-items: center; column-gap: 8px; font: 700 14px/1 var(--display); color: var(--navy); }
.kr-d b:first-child { grid-area: a; text-align: right; } .kr-d b:nth-of-type(2) { grid-area: c; } .kr-d small { grid-area: t; text-align: center; font: 500 10.5px/1.5 var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }
.kr-db { grid-area: b; display: flex; gap: 2px; height: 7px; } .kr-db i:first-child { background: var(--navy); border-radius: 4px 0 0 4px; } .kr-db i:last-child { background: var(--accent); border-radius: 0 4px 4px 0; }
.kr-t { margin: 0; font-size: 14.5px; line-height: 1.42; }
.kr-go { align-self: end; font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--accent); }
@media (max-width: 720px) { .j5-s { grid-auto-columns: 78%; } .strip.krs { grid-auto-columns: 86%; } .j5 header { padding: 12px 14px; gap: 12px 22px; } .j5-n b { font-size: 26px; } .j5-r { flex-basis: 100%; max-width: none; } }
/* «Cómo funciona» en tarjetas con dibujo de pizarra (opción C de los bocetos, 9/12/2026) */
.how { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
.how > div { background: #fff; border: 0; box-shadow: 0 1px 2px rgba(18,38,58,.08), 0 6px 18px rgba(18,38,58,.07); overflow: hidden; display: grid;
  grid-template-rows: auto 1fr; min-width: 0; transition: transform .2s, box-shadow .2s; }
@media (hover: hover) { .how > div:hover { transform: translateY(-3px); box-shadow: 0 2px 4px rgba(18,38,58,.1), 0 12px 26px rgba(18,38,58,.12); } }
.how .ill { height: 120px; background: var(--navy); position: relative; border-bottom: 4px solid #f0b23e; overflow: hidden; }
.how .ill svg { position: absolute; inset: 0; width: 100%; height: 100%; }
.how .ill .n { position: absolute; left: 14px; top: 10px; z-index: 1; font: 400 40px/1 var(--titular, "Anton", sans-serif); color: #f0b23e;
  background: var(--navy); padding: 0 6px 2px; box-shadow: 0 0 0 4px var(--navy); }   /* el número no se pisa con el dibujo */
.how .tx { padding: 18px 20px 20px; }
.how h3 { margin: 0 0 8px; font: 400 24px/1.1 var(--titular, "Anton", sans-serif); text-transform: uppercase; letter-spacing: .02em; color: var(--navy); }
.how p { margin: 0; font-size: 14.5px; line-height: 1.5; color: var(--muted); text-align: justify; }
@media (max-width: 720px) { .how { grid-template-columns: 1fr; gap: 12px; } .how .ill { height: 104px; } }
.tl-l { position: relative; display: flex; align-items: center; gap: 6px; margin-top: 6px; padding-top: 8px; border-top: 1px solid rgba(255,255,255,.25); font-size: 13px; }
.tile:hover { filter: brightness(1.08); } .tile:hover .tl-n::after { content: " →"; }
.strip { display: grid; grid-auto-flow: column; grid-auto-columns: 220px; gap: 12px; overflow-x: auto; scroll-snap-type: x mandatory; padding-bottom: 6px; }
.mc { scroll-snap-align: start; display: grid; gap: 10px; padding: 12px 14px; background: var(--surface); border: 1px solid var(--line); text-decoration: none; color: var(--fg); }
.mc { transition: transform .16s, box-shadow .16s, border-color .16s; }
.cdw { margin: 14px 0 22px; } .cdw.vacio { display: none; } .cd[hidden] { display: none; }
.cd { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 14px 26px; align-items: center; padding: 16px 20px; background: var(--navy); color: #fff;
  text-decoration: none; border-left: 6px solid var(--c); transition: transform .15s, box-shadow .15s; }
.cd:hover { transform: translateY(-2px); box-shadow: 0 10px 24px rgba(8, 24, 44, .22); } .cd:focus-visible { outline: 3px solid var(--sky); outline-offset: 2px; }
.cd-b { display: grid; gap: 6px; min-width: 0; } .cd-k { font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .12em; color: var(--sky); }
.cd-m { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; font: 700 26px/1.05 var(--display); text-transform: uppercase; letter-spacing: -.005em; }
.cd-m i { font-style: normal; color: var(--sky); } .cd-m img { flex: none; } .cd-w { font-size: 13.5px; color: #c9d6e2; }
.cd-t { display: flex; gap: 8px; } .cd-t span { display: grid; justify-items: center; gap: 4px; min-width: 62px; padding: 9px 6px 7px; background: rgba(255,255,255,.09); }
.cd-t span[hidden] { display: none; }
.cd-t b { font: 700 32px/1 var(--display); font-variant-numeric: tabular-nums; } .cd-t small { font: 600 10.5px var(--display); text-transform: uppercase; letter-spacing: .1em; color: var(--sky); }
@media (max-width: 640px) { .cd { grid-template-columns: minmax(0, 1fr); padding: 14px 16px; } .cd-m { font-size: 21px; } .cd-t span { flex: 1; min-width: 0; } .cd-t b { font-size: 27px; } }
.lgsel { position: sticky; top: var(--ab, 0px); z-index: 15; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px;
  padding: 10px 0; margin: 4px 0 -6px; background: var(--fondo); }
/* «Estás viendo» en tres pestañas grandes (opción B de los bocetos, 9/12/2026); al quedarse fijas arriba se encogen */
.lgsel button { display: grid; gap: 3px; text-align: left; padding: 14px 18px 12px; border: 0; border-bottom: 5px solid var(--c); background: #fff; cursor: pointer;
  box-shadow: 0 1px 2px rgba(18,38,58,.08), 0 6px 18px rgba(18,38,58,.07); transition: transform .15s, background .18s, padding .18s; min-width: 0; }
.lgsel button:hover { transform: translateY(-2px); } .lgsel button:focus-visible { outline: 3px solid #f0b23e; outline-offset: 2px; }
.lgsel button b { font: 400 30px/1.1 var(--titular, "Anton", sans-serif); color: var(--navy); text-transform: uppercase; letter-spacing: .02em; }
.lgsel button span { font: 500 13px var(--body); color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.lgsel button[aria-pressed="true"] { background: radial-gradient(120% 140% at 0% 0%, #24507a 0%, #163450 55%, #12263a 100%); }
.lgsel button[aria-pressed="true"] b { color: #fff; } .lgsel button[aria-pressed="true"] span { color: #f0b23e; }
.lgsel button[aria-pressed="true"] span::before { content: "● "; }
.lgsel.pegado button { padding: 8px 16px 6px; } .lgsel.pegado button b { font-size: 21px; } .lgsel.pegado button span { display: none; }
body[data-lg="1"] .pt [data-lg]:not([data-lg="1"]):not(button), body[data-lg="2"] .pt [data-lg]:not([data-lg="2"]):not(button),
body[data-lg="f"] .pt [data-lg]:not([data-lg="f"]):not(button) { display: none; }
body:not([data-lg]) .pt-hr [data-lg]:not([data-lg="1"]), body[data-lg="1"] .pt-hr [data-lg]:not([data-lg="1"]),
body[data-lg="2"] .pt-hr [data-lg]:not([data-lg="2"]), body[data-lg="f"] .pt-hr [data-lg]:not([data-lg="f"]) { display: none; }
body[data-lg] .tbs, body[data-lg] .gss, body[data-lg] .j5s { grid-template-columns: minmax(0, 1fr); }
body[data-lg] .pt .lgb > h3, body[data-lg] .pt .tb > h3, body[data-lg] .pt .gsb > h3 { display: none; }
.pt [data-lg]:not(button) { animation: lgin .28s ease; } @keyframes lgin { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
@media (prefers-reduced-motion: reduce) { .pt [data-lg]:not(button) { animation: none; } }
@media (max-width: 560px) { .lgsel { gap: 8px; } .lgsel button { padding: 10px 10px 8px; } .lgsel button b { font-size: 21px; } .lgsel button span { font-size: 11.5px; white-space: normal; } .lgsel.pegado button b { font-size: 17px; } }
.stw { position: relative; min-width: 0; } .strip { scrollbar-width: thin; }
.st-b { position: absolute; top: calc(50% - 22px); z-index: 2; width: 38px; height: 38px; border-radius: 50%; border: 1px solid var(--line); background: var(--surface);
  color: var(--fg); font: 700 22px/1 var(--display); cursor: pointer; box-shadow: 0 4px 14px rgba(0,0,0,.18); display: grid; place-items: center; padding: 0 0 3px; transition: transform .15s, background .15s; }
.st-b.p { left: -12px; } .st-b.n { right: -12px; } .st-b:hover { transform: scale(1.08); background: var(--c, var(--fg)); color: #fff; }
@media (hover: none) { .st-b { display: none; } }
.mc:hover { border-color: var(--navy); transform: translateY(-2px); box-shadow: 0 10px 22px -14px rgba(18,38,58,.5); }
.mc-top { display: flex; justify-content: space-between; align-items: center; font: 700 12px var(--display); text-transform: uppercase; color: var(--muted); }
.lgt { background: var(--c); color: #fff; font: 700 10.5px var(--display); text-transform: uppercase; letter-spacing: .05em; padding: 2px 6px; }
.mc-t { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: start; gap: 4px; text-align: center; }
.mc-t > span { display: grid; justify-items: center; gap: 6px; } .mc-t b { font: 700 13.5px/1.15 var(--display); text-transform: uppercase; }
.mc-t em { font: 700 12px var(--display); font-style: normal; color: var(--muted); padding-top: 14px; }
.mc-p { display: grid; grid-template-columns: 1fr 1fr 1fr; align-items: end; text-align: center; margin-top: auto; border-top: 1px solid var(--line); padding-top: 8px; }
.mc-p span { display: grid; justify-items: center; gap: 1px; }
.mc-p small { font: 700 9.5px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }
.mc-p .pc { font: 700 15px var(--display); font-style: normal; color: var(--muted); padding: 1px 7px; }
.mc-p .pc.fav { background: var(--navy); color: #fff; }
.mc-o { font: 700 10.5px var(--display); color: var(--muted); border: 1px solid var(--line); padding: 1px 5px; }
.pbar { display: flex; height: 6px; gap: 2px; } .pbar i { display: block; } .pbar .h { background: var(--navy); } .pbar .d { background: #9aa6b2; } .pbar .a { background: #5fb3c9; }
.pnums { display: flex; justify-content: space-between; font: 700 13px var(--display); color: var(--navy); margin-top: -6px; }
.rgrid { display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: 8px; }
.ur { display: grid; gap: 6px; padding: 8px 12px; background: var(--surface); border: 1px solid var(--line); text-decoration: none; color: var(--fg); }
.ur-m { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: center; gap: 8px; }
.ur-f { display: flex; justify-content: space-between; gap: 8px; font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--muted); border-top: 1px solid #edf0f3; padding-top: 5px; }
.ur-p { display: inline-grid; place-items: center; width: 16px; height: 16px; font: 700 10px/1 var(--body); color: #fff; cursor: help; }
.ur-p.ok { background: var(--good); } .ur-p.ko { background: #b9c2cb; }
.ur:hover { border-color: var(--navy); }
.ur-t { display: flex; align-items: center; gap: 7px; min-width: 0; } .ur-t.a { justify-content: flex-end; text-align: right; }
.ur-t b { font: 500 13.5px var(--body); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: var(--muted); } .ur-t.w b { color: var(--fg); font-weight: 700; }
.ur-s { font: 700 20px var(--display); color: #fff; background: var(--navy); padding: 2px 9px; white-space: nowrap; } .ur-s i { font-style: normal; padding: 0 3px; color: var(--sky); }
.tbs { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
.tb { display: grid; grid-template-rows: auto 1fr auto; background: var(--surface); border: 1px solid var(--line); border-top: 5px solid var(--c); text-decoration: none; color: var(--fg); }
.tb h3 { margin: 0; padding: 10px 14px 6px; font: 700 18px var(--display); text-transform: uppercase; color: var(--c); }
.tb ol { list-style: none; margin: 0; padding: 0 14px; }
.tb li { border-bottom: 1px solid #edf0f3; font-size: 13.5px; }
.tb li a { display: grid; grid-template-columns: 16px 24px minmax(0, 1fr) auto 54px 26px; gap: 8px; align-items: center; padding: 6px 4px; margin: 0 -4px; color: var(--fg); text-decoration: none; }
.tb li a:hover { background: #f3f6f9; } .tb li a:hover .tn { text-decoration: underline; }
.tb li .n { color: var(--muted); font: 700 12px var(--display); } .tb li .tn { display: flex; align-items: center; gap: 6px; min-width: 0; font-weight: 500; white-space: nowrap; }
.tb li .tn > span { overflow: hidden; text-overflow: ellipsis; }
/* flecha de puestos de la última jornada (10/12/2026) */
.mvp { flex: none; display: inline-block; padding: 2px 5px; border-radius: 3px; font: 700 11px/1.2 var(--display); font-style: normal; white-space: nowrap; }
.mvp.up { color: #fff; background: #1b7a43; } .mvp.dn { color: #fff; background: #b8322a; } .mvp.eq { color: #6b7785; padding: 2px 7px; }
.tb li b { font: 700 16px var(--display); text-align: right; color: var(--navy); }
.tb .fm { display: flex; gap: 2px; } .tb .fm i { width: 7px; height: 7px; } .fG { background: var(--good); } .fE { background: #9aa6b2; } .fP { background: var(--bad); }
.tb .pb { height: 6px; background: #edf0f3; } .tb .pb i { display: block; height: 100%; background: var(--c); }
.tb .more { display: flex; justify-content: space-between; align-items: center; text-decoration: none; padding: 12px 14px; border-top: 1px solid var(--line); font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .06em; color: var(--c); transition: background-color .15s, color .15s; }
.tb .more span { transition: transform .15s; } .tb .more:hover, .tb .more:focus-visible { background: var(--c); color: #fff; } .tb .more:hover span { transform: translateX(4px); }
/* clasificación completa a lo ancho (14/12/2026): 1-10 a la izquierda y 11-20 a la derecha en el ordenador, una columna en
   el móvil; PJ, diferencia de goles y puntos, y una raya de color por zona con su leyenda */
.tb { grid-template-columns: minmax(0, 1fr); grid-template-rows: none; }
.tb > h3, .tb > .tb-ley, .tb > .more { grid-column: 1 / -1; }
.tb > ol { padding: 0 14px; }
.tb li { font-size: 14px; }
.tb li a, .tb li.tb-hd { grid-template-columns: 22px 24px minmax(0, 1fr) auto 28px 36px 30px; gap: 8px; padding: 6px 6px 6px 10px; margin: 0;
  box-shadow: inset 4px 0 0 var(--zc, transparent); }
.tb li a:hover { background: #eef2f6; } .tb li a:hover .tn { text-decoration: none; }
.tb li.tb-hd { display: grid; align-items: end; padding-top: 4px; padding-bottom: 6px; border-bottom: 2px solid var(--navy); font: 700 10.5px var(--display);
  text-transform: uppercase; letter-spacing: .06em; color: var(--muted); box-shadow: none; }
.tb li.tb-hd span:nth-child(n+5) { text-align: center; } .tb li.tb-hd span:last-child { text-align: right; }
.tb li .n { text-align: center; }
.tb .pj, .tb .dg { font: 500 13.5px var(--display); text-align: center; color: var(--muted); }
.tb .dg { color: var(--fg); }
.tb li b { font-size: 17px; }
.tb-ley { display: flex; flex-wrap: wrap; gap: 6px 18px; padding: 10px 14px 12px; font: 500 12px var(--display); color: var(--muted); }
.tb-ley i { display: inline-block; width: 4px; height: 13px; margin-right: 7px; vertical-align: -2px; }
@media (min-width: 900px) {
  .tb { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); column-gap: 0; }
  .tb > ol:first-of-type { padding-right: 18px; border-right: 1px solid var(--line); } .tb > ol.tb-2 { padding-left: 18px; }
}
@media (max-width: 899px) { .tb > ol.tb-2 .tb-hd { display: none; } }
@media (max-width: 420px) { .tb li a, .tb li.tb-hd { grid-template-columns: 20px 22px minmax(0, 1fr) auto 24px 32px 26px; gap: 6px; padding-left: 8px; }
  .tb > ol { padding: 0 10px; } .tb .fm i { width: 6px; height: 6px; } }
.tb:hover { border-color: var(--c); }
.nws { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; }
.nws.nws-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); margin-bottom: 12px; }
.tx-cf-cab { margin-bottom: 12px; }
.nwc { display: grid; grid-template-rows: auto 1fr; background: var(--surface); border: 1px solid var(--line); text-decoration: none; color: var(--fg); overflow: hidden; }
.nw-img { position: relative; display: block; aspect-ratio: 16 / 9; max-width: 100%; background-color: var(--c); background-size: cover; background-position: center;
  background-image: linear-gradient(135deg, var(--c), #0e1a26); transition: transform .3s; }
.nw-img::after { content: ""; position: absolute; inset: 0; background: linear-gradient(180deg, rgba(10,20,32,0) 35%, rgba(10,20,32,.7)); }
.nw-img .cr { position: absolute; left: 12px; bottom: 10px; z-index: 1; filter: drop-shadow(0 2px 6px rgba(0,0,0,.55)); }
.nw-b { display: grid; align-content: start; gap: 6px; padding: 12px 14px 14px; }
.nw-t { font: 700 11.5px var(--display); text-transform: uppercase; letter-spacing: .07em; color: var(--muted); }
.nwc b { font: 700 17px/1.2 var(--display); color: var(--navy); white-space: normal; }
.nw-s { margin-top: auto; font-size: 12.5px; color: var(--muted); }
.nwc { transition: box-shadow .2s, border-color .2s; } .nwc:hover { border-color: var(--navy); box-shadow: 0 8px 22px rgba(18,38,58,.14); } .nwc:hover .nw-img { transform: scale(1.03); }
.nwm { margin-top: 14px; }
.nwm summary { display: flex; justify-content: center; align-items: center; gap: 10px; cursor: pointer; list-style: none; padding: 11px 16px;
  border: 1.5px solid var(--navy); color: var(--navy); font: 700 13.5px var(--display); text-transform: uppercase; letter-spacing: .05em; transition: background .15s, color .15s; }
.nwm summary::-webkit-details-marker { display: none; }
.nwm summary:hover { background: var(--navy); color: #fff; } .nwm summary:hover .nwm-a, .nwm summary:hover .nwm-z { color: #fff !important; }
.nwm summary:focus-visible { outline: 3px solid var(--sky); outline-offset: 2px; }
.nwm-c { font: 700 12px var(--display); padding: 2px 7px; background: var(--navy); color: #fff; } .nwm summary:hover .nwm-c { background: #fff; color: var(--navy); }
.nwm-z, .nwm[open] .nwm-a, .nwm[open] .nwm-c { display: none; } .nwm[open] .nwm-z { display: inline; }
.nwm ul { list-style: none; margin: 12px 0 0; padding: 0; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 24px; }
.nwm li a { display: grid; grid-template-columns: 22px minmax(0, 1fr); gap: 10px; align-items: start; padding: 10px 0; border-top: 1px solid var(--line); color: var(--fg); text-decoration: none; }
.nwm-b { display: grid; gap: 2px; min-width: 0; } .nwm-b b { font: 500 14.5px/1.35 var(--body); } .nwm-b small { font-size: 12px; color: var(--muted); }
.nwm li a:hover b { text-decoration: underline; }
@media (max-width: 700px) { .nwm ul { grid-template-columns: 1fr; } }
.gss { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; }
.lgb { margin-bottom: 14px; min-width: 0; } .pt > section { min-width: 0; } .lgb > h3 { margin: 0 0 8px; display: flex; align-items: center; gap: 8px; font: 700 14px var(--display);
  text-transform: uppercase; letter-spacing: .06em; color: var(--fg); } .lgb > h3::before { content: ""; width: 12px; height: 12px; border-radius: 3px; background: var(--c); }
.crl { display: inline-flex; cursor: pointer; transition: transform .12s; } .crl:hover { transform: scale(1.1); }
.gsb { display: grid; align-content: start; background: var(--surface); border: 1px solid var(--line); border-top: 5px solid var(--lc); min-width: 0; }
.gsb > h3 { margin: 0; padding: 10px 16px; font: 700 18px var(--display); text-transform: uppercase; color: var(--lc); }
.gl { position: relative; overflow: hidden; display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 18px; align-items: center; padding: 18px 20px;
  background: linear-gradient(120deg, var(--c), #0e1a26 120%); background: linear-gradient(120deg, color-mix(in srgb, var(--c) 72%, #0e1a26), #0e1a26 125%); color: #fff; text-decoration: none; }
.gl .wm { position: absolute; right: -28px; top: 50%; width: 150px; height: 150px; transform: translateY(-50%); opacity: .22; }
.gl-n { position: relative; display: grid; justify-items: center; font: 700 64px/0.9 var(--display); text-shadow: 0 2px 10px rgba(0,0,0,.3); }
.gl-n small { font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .1em; opacity: .85; margin-top: 4px; }
.gl-p { position: relative; display: grid; gap: 3px; min-width: 0; }
.gl-k { font: 700 11.5px var(--display); text-transform: uppercase; letter-spacing: .1em; opacity: .8; }
.gl-p b { font: 700 26px/1.05 var(--display); text-transform: uppercase; }
.gl-t { display: flex; align-items: center; gap: 7px; font: 700 14px var(--display); }
.gl-p small { font-size: 12.5px; opacity: .85; }
.gl:hover b { text-decoration: underline; }
.grl, .ga { display: grid; padding: 4px 16px 8px; }
.ga h4 { margin: 8px 0 2px; font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .08em; color: var(--muted); }
.gr { display: grid; grid-template-columns: 18px 26px minmax(0, 1fr) minmax(60px, 34%) 26px; gap: 10px; align-items: center; padding: 8px 0;
  border-bottom: 1px solid var(--line); color: var(--fg); text-decoration: none; }
.gr:last-child { border-bottom: 0; }
.gr-i { font: 700 13px var(--display); color: var(--muted); } .gr-p { display: grid; min-width: 0; }
.gr-p b { font: 700 15px var(--display); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .gr-p small { font-size: 12px; color: var(--muted); }
.gr-b { height: 8px; background: #edf0f3; } .gr-b i { display: block; height: 100%; background: var(--lc); } .gr-b.a i { background: #5fb3c9; }
.gr em { font: 700 20px var(--display); font-style: normal; color: var(--navy); text-align: right; }
.gr:hover b { text-decoration: underline; }
/* «Todas las estadísticas» es un enlace de paso (22/12/2026), separado del botón «Ver más goleadores» */
.gs-more { display: inline-flex; align-items: center; justify-self: start; min-height: 32px; margin: 16px 16px 14px; padding: 0 0 2px; color: #12263a;
  font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .07em; text-decoration: none; box-shadow: inset 0 -2px 0 #f0b23e; }
.gs-more:hover { background: rgba(18,38,58,.07); }
.gsb > .pl-dd > summary { margin-left: 16px; }   /* el botón y el enlace, en la misma línea que el texto de la tarjeta (23/12/2026) */
@media (min-width: 761px) { .gsb { position: relative; } .gsb > .pl-dd:not([open]) + .gs-more { position: absolute; right: 16px; bottom: 14px; margin: 0; } .gsb > .pl-dd:not([open]) { padding-bottom: 14px; } }
@media (max-width: 1100px) { .tiles, .nws { grid-template-columns: repeat(2, minmax(0, 1fr)); } .tbs, .gss { grid-template-columns: 1fr; }
  .mast { grid-template-columns: 1fr; grid-template-areas: "k" "t" "s" "n"; row-gap: 0; } .mast-n { margin-top: 18px; } .mast-n div { flex: 1; width: auto; } }
@media (max-width: 860px) { .pt-hero { grid-template-columns: 1fr; } }
@media (max-width: 560px) { .tile .tl-logo { height: 24px; top: 10px; right: 10px; } .tile .tl-logo2 { height: 18px; top: 13px; } .tiles { grid-template-columns: 1fr 1fr; gap: 8px; } .tile { padding: 12px; } .tl-n { font-size: 22px; } .tl-s, .tl-l { display: none; } .tl-a { font-size: 12px; }
  .nws, .nws.nws-2 { grid-template-columns: 1fr; } .nwc { grid-template-columns: 120px minmax(0, 1fr); grid-template-rows: none; } .nw-img { aspect-ratio: auto; min-height: 100%; background-position: var(--bpm, center) !important; } .nwc b { font-size: 15.5px; }
  .rgrid { grid-template-columns: 1fr; }
  .stage-in { padding-top: 24px; gap: 18px; } .mast-t b { display: block; } .mast { gap: 18px; } .mast-t { font-size: 46px; } .mast-s { font-size: 14.5px; } .stage .mast-pitch { width: 700px; transform: translateX(-40%) rotate(-6deg); }
  .mast-n { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; } .mast-n div { padding: 10px 12px 12px; } .mast-n b { font-size: 28px; } .mast-n span { font-size: 11.5px; } .tk-i { padding: 0 14px; font-size: 12.5px; } .tk-k { font-size: 11.5px; }
  .gl { padding: 14px 16px; gap: 14px; } .gl-n { font-size: 48px; } .gl-p b { font-size: 21px; } .gr { grid-template-columns: 18px 24px minmax(0, 1fr) 54px 24px; gap: 8px; }
  .pt-h { font-size: 24px; } .pt-h::before { height: 21px; width: 7px; } .hero-st .st-t .cr { width: 50px; height: 50px; } .hero-st .st-t b { font-size: 16px; } }
/* Próximos partidos, Últimos resultados y Así fue la jornada: formato «Marcador» (elegido el 9/12/2026 entre tres bocetos) */
body .mc { border: 0 !important; box-shadow: 0 6px 18px -10px rgba(18,38,58,.45); padding: 0 0 12px !important; gap: 12px !important; overflow: hidden; }
body .mc-top { background: #12263a; color: #fff !important; padding: 9px 14px; position: relative; }
body .mc-top > span:first-child { font: 400 15px/1 var(--titular); letter-spacing: .03em; }
body .mc-top .dl { color: #f0b23e; }
body .mc-o { border: 0 !important; background: #f0b23e; color: #12263a !important; transform: skewX(-12deg); padding: 2px 7px !important; }
body .mc-t, body .mc-p { padding: 0 14px; }
body .mc-t .crx { --s: 46px !important; transition: transform .18s; } body .mc:hover .mc-t .crx { transform: scale(1.08); }
body .mc-t b { font: 400 15px/1.1 var(--titular) !important; letter-spacing: .02em; color: #12263a; }
body .mc-t em { font: 400 14px var(--titular) !important; color: #8a5a10 !important; padding-top: 16px !important; }
body .mc-p { border-top: 0 !important; margin: 0 14px; padding: 8px 0 0 !important; background: linear-gradient(#e3e9ef, #e3e9ef) top / 100% 1px no-repeat; }
body .mc-p .pc { font: 400 19px var(--titular) !important; color: #6b7785 !important; }
body .mc-p .pc.fav { background: #12263a !important; color: #fff !important; box-shadow: inset 0 -3px 0 #f0b23e; padding: 2px 8px !important; }
body .mc:hover { transform: translateY(-3px); box-shadow: 0 16px 28px -14px rgba(18,38,58,.6); }

body .rgrid { gap: 10px !important; }
body .ur { border: 0 !important; border-left: 4px solid #12263a !important; box-shadow: 0 6px 18px -12px rgba(18,38,58,.45); padding: 10px 14px !important; }
body .ur:hover { border-left-color: #f0b23e !important; }
body .ur-s { font: 400 24px/1.1 var(--titular) !important; padding: 3px 11px !important; letter-spacing: .02em; box-shadow: inset 0 -3px 0 #f0b23e; }
body .ur-s i { color: #f0b23e !important; }
body .ur-t b { font-size: 14px !important; } body .ur-t.w b { font-weight: 700 !important; color: #12263a !important; }
body .ur-t .crx { --s: 28px !important; }
body .ur-f { border-top: 0 !important; padding-top: 0 !important; color: #8a5a10 !important; }

body .j5k { border: 0 !important; border-top: 4px solid #12263a !important; box-shadow: 0 6px 18px -12px rgba(18,38,58,.45); }
body .j5k-t em { font: 400 15px var(--titular) !important; color: #12263a !important; background: #f0b23e; padding: 3px 9px; transform: skewX(-12deg); }
body .j5k-d { font: 400 54px/1 var(--titular) !important; color: #12263a !important; letter-spacing: .01em; }
body .j5k-d i { color: #f0b23e !important; }
/* la línea de goles bajo el marcador (aprobada el 14/12/2026): goles del local encima y del visitante debajo */
.j5k-l { margin: -2px 0 2px; }
.j5k-l .lcl-t { position: relative; height: 42px; }
.j5k-l .lcl-t > b { position: absolute; left: 0; right: 0; top: 20px; height: 2px; border-radius: 2px; background: #c9d3dc; }
.j5k-l .lcl-t > b::after { content: ""; position: absolute; left: 50%; top: -4px; width: 1px; height: 10px; background: #8796a5; }
.j5k-l .lcl-k { position: absolute; top: 0; width: 0; height: 42px; }
.j5k-l .lcl-k i { position: absolute; left: -4px; top: 17px; width: 8px; height: 8px; border-radius: 50% !important; background: #fff; box-shadow: 0 0 0 1.5px #12263a; }
.j5k-l .lcl-k.r i { left: -3px; top: 16.5px; width: 6px; height: 9px; border-radius: 1px !important; background: #d0342c; box-shadow: none; }
.j5k-l .lcl-m { position: absolute; font: 600 11px/1 var(--cond, 'Roboto Condensed', sans-serif); font-style: normal; color: #12263a; white-space: nowrap; font-variant-numeric: tabular-nums; }
.j5k-l .lcl-m.lcl-mc { transform: translateX(-50%); } .j5k-l .lcl-m.up { top: 2px; } .j5k-l .lcl-m.dn { bottom: 2px; }
.j5k-l .lcl-m .lcl-ro { color: #b3261e; }
.j5k-l .lcl-x { display: flex; justify-content: space-between; margin-top: 2px; font: 600 9.5px var(--cond, 'Roboto Condensed', sans-serif); letter-spacing: .05em; text-transform: uppercase; color: #5d6b78; }
body .j5k p { text-align: justify; hyphens: auto; }
body .j5-go { display: inline-flex !important; align-items: center; gap: 8px; margin-top: 10px !important; padding: 10px 14px; background: #12263a; color: #fff !important; text-decoration: none !important; box-shadow: inset 0 -3px 0 #f0b23e; }
body .j5-go:hover { background: #1d4468; }
/* próximo partido con la cuenta atrás, en el bloque azul marino de la apuesta (9/12/2026) */
body .cd { padding: 18px 22px; background: radial-gradient(120% 200% at 100% 0, #1d4468 0%, #12263a 60%); border-bottom: 4px solid #f0b23e;
  box-shadow: 0 14px 30px -22px rgba(18,38,58,.6); gap: 14px 30px; }
body .cd-k { display: flex; align-items: center; gap: 8px; color: #f0b23e; font: 700 11.5px var(--display); letter-spacing: .16em; }
body .cd-k::before { content: ""; width: 9px; height: 16px; background: #f0b23e; transform: skewX(-14deg); }
body .cd-m { gap: 8px 14px; font: 400 clamp(26px, 3.2vw, 36px)/1 var(--titular); letter-spacing: .01em; }
body .cd-m img, body .cd-m .cr { width: 44px; height: 44px; filter: drop-shadow(0 3px 6px rgba(0,0,0,.4)); transition: transform .2s; }
body .cd:hover .cd-m img, body .cd:hover .cd-m .cr { transform: scale(1.08); }
body .cd-m i { color: #f0b23e; font-size: .6em; }
body .cd-w { color: #b3c1d0; font-size: 13.5px; }
body .cd-t { gap: 8px; }
body .cd-t span { min-width: 70px; padding: 11px 8px 9px; background: rgba(255,255,255,.07); border: 1px solid rgba(140,196,245,.2); border-bottom: 3px solid #f0b23e; }
body .cd-t b { font: 400 38px/1 var(--titular); color: #fff; }
body .cd-t small { color: #f0b23e; font: 700 10.5px var(--display); letter-spacing: .12em; }
@media (max-width: 640px) { body .cd { padding: 16px; } body .cd-m img, body .cd-m .cr { width: 34px; height: 34px; } body .cd-t span { min-width: 0; } body .cd-t b { font-size: 30px; } }
/* «Próximos partidos» (21/12/2026): todos los que vienen, en rejilla; la jornada y el canal van en la franja azul marino.
   22/12/2026: la franja mide lo mismo en todas (arriba, una línea) y el sobrante de alto va al cuerpo, con escudos y nombres centrados */
.pgrid { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 12px; align-items: stretch; }
.pgrid + .pleg, .pgrid + details { margin-top: 12px; }
.pgrid .mc { min-width: 0; grid-template-columns: minmax(0, 1fr); grid-template-rows: auto 1fr; gap: 0 !important; padding-bottom: 0 !important; }
.mc-top { display: flex; flex-wrap: wrap; align-items: center; align-content: center; gap: 4px 8px; min-height: 34px; box-sizing: border-box; }
.mc-top > span:first-child { min-width: 0; white-space: nowrap; }
.mc-j i, .dl i { font-style: normal; } .mc-j .js, .dl .dsh { display: none; }
.mc-top .mc-tv { margin-left: auto; max-width: 100%; text-transform: none; font: 700 11px/1.2 var(--body); letter-spacing: 0; }
.mc-top .mc-live { flex: 0 0 auto; background: #f0b23e; color: #12263a; padding: 4px 8px; font: 700 11px/1 var(--display); letter-spacing: .06em; } .mc.fin .mc-live { background: #dbe3ec; } .mc.fin .mc-tv { display: none; } body .pgrid .mc-top:has(.mc-live:not([hidden])) > span:first-child { flex: 0 1 auto; } .pgrid .mc-top .mc-live { margin-left: auto; }   /* partido empezado (25/12/2026) */
.mc-b { display: flex; flex-direction: column; justify-content: center; gap: 12px; padding: 12px 0; }
.mc-b .mc-p { margin-top: 0; }
/* ancho de la tarjeta: de 340 para arriba (.w-g), fecha larga; de 270 a 339, «Jornada» con la fecha corta; por debajo (.w-s y el móvil), «J» y la fecha corta */
.pgrid:not(.dfit):not(.w-g) .dl .dlg { display: none; } .pgrid:not(.dfit):not(.w-g) .dl .dsh { display: inline; }
.pgrid.w-s .mc-j .jl { display: none; } .pgrid.w-s .mc-j .js { display: inline; }
@media (max-width: 640px) { .pgrid .mc-j .jl { display: none; } .pgrid .mc-j .js { display: inline; } }
/* si hay canal y no cabe en la línea, baja a una segunda dentro de la franja, y entonces todas las franjas de la fila miden igual */
.pgrid:not(.w-g) .mc-top > span:first-child { flex: 1 0 100%; } .pgrid:not(.w-g) .mc-top .mc-tv { margin-left: 0; margin-right: auto; flex: 0 0 auto; } .pgrid:not(.w-g):has(.mc-tv) .mc-top { min-height: 54px; }
@media (max-width: 640px) {
  .pgrid { grid-template-columns: none; grid-auto-flow: column; grid-auto-columns: 220px; overflow-x: auto; scroll-snap-type: x mandatory; padding-bottom: 6px; scrollbar-width: thin; }
  .pgrid .mc { scroll-snap-align: start; }
}
/* goleadores con la «tabla de pizarra» de Estadísticas (9/12/2026): cabecera azul marino, puesto en letra estrecha con el
   podio en etiqueta ámbar, la cifra en grande y una barra fina */
body .gsb { border: 0; border-top: 5px solid var(--lc); box-shadow: 0 1px 0 rgba(18,38,58,.08), 0 14px 30px -22px rgba(18,38,58,.45); }
body .gsb > h3 { font: 400 22px/1.1 var(--titular); letter-spacing: .02em; }
body .gl-n { font: 400 72px/0.9 var(--titular); }
body .grl, body .ga { padding: 0 16px 8px; }
body .ga { margin-top: 10px; }
body .gr-h { display: grid; grid-template-columns: 34px minmax(0, 1fr) auto; gap: 10px; align-items: center; margin: 0 -16px; padding: 9px 16px;
  background: #12263a; color: #fff; font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .08em; }
body .gr-h span:first-child { text-align: center; } body .gr-h span:last-child { text-align: right; }
body .gr { grid-template-columns: 34px 26px minmax(0, 1fr) minmax(60px, 30%) 40px; padding: 9px 0; transition: background .15s; }
body .gr:hover { background: #f3f6f9; } body .gr:hover b { text-decoration: none; }
body .gr-i { justify-self: center; font: 400 19px/1 var(--titular); color: #12263a; }
body .gr .gr-i.pod { background: #f0b23e; padding: 4px 8px; transform: skewX(-10deg); }
body .gr em { font: 400 26px/1 var(--titular); color: #12263a; }
body .gr-b { height: 5px; background: #e6ebf0; } body .gr-b i { background: #1d5ea8; } body .gr-b.a i { background: #3f9fb5; }
@media (max-width: 560px) { body .gr { grid-template-columns: 30px 24px minmax(0, 1fr) 50px 34px; gap: 8px; } body .gr-h { grid-template-columns: 30px minmax(0, 1fr) auto; } }
/* accesos a las ligas, formato «Pizarra azul» (elegido el 9/12/2026): azul marino un punto más claro que el fondo de la
   cabecera, borde fino de luz para que se separen de él, nombre en letra estrecha y la raya de cada liga abajo */
body .tiles { gap: 14px; }
body .tiles .tile { --ln: #f0b23e; display: grid; align-content: start; gap: 6px; min-height: 196px; padding: 18px 18px 50px; color: #fff; min-width: 0;
  background: radial-gradient(120% 160% at 100% 0, #24507a 0%, #163450 58%, #12263a 100%); border: 1px solid rgba(140,196,245,.28);
  border-bottom: 5px solid var(--ln); box-shadow: 0 18px 34px -16px rgba(4,12,22,.75); transition: transform .2s, box-shadow .2s, border-color .2s; }
body .tiles .tile:nth-child(2) { --ln: #3fc1c9; } body .tiles .tile:nth-child(3) { --ln: #b48ce6; }
body .tiles .tile:nth-child(4) { --ln: #fff; background: #d50f25; border-color: rgba(255,255,255,.35); box-shadow: 0 18px 34px -16px rgba(60,0,8,.7), inset 0 -5px 0 #a30b1c; }
body .tiles .tile:hover { transform: translateY(-3px); border-color: rgba(140,196,245,.5); box-shadow: 0 22px 38px -16px rgba(4,12,22,.85); }
body .tiles .tile:nth-child(4):hover { border-color: rgba(255,255,255,.6); }
body .tiles .tile::before { display: none; }
body .tiles .tl-logo { top: 16px; right: 16px; height: 30px; } body .tiles .tl-logo2 { height: 22px; top: 20px; }
body .tiles .wm.wq { font: 400 96px/1 var(--titular); opacity: .12; right: -4px; top: -10px; color: #fff; }
body .tiles .tl-n { font: 400 40px/1 var(--titular); text-transform: uppercase; letter-spacing: .01em; margin-top: 30px; }
body .tiles .tl-b { display: flex; align-items: center; gap: 8px; opacity: 1; color: #f0b23e; font: 700 11.5px var(--display); text-transform: uppercase; letter-spacing: .14em; }
body .tiles .tl-b::before { content: ""; flex: none; width: 8px; height: 15px; background: #f0b23e; transform: skewX(-14deg); }
body .tiles .tile:nth-child(4) .tl-b { color: #fff; } body .tiles .tile:nth-child(4) .tl-b::before { background: #fff; }
body .tiles .tl-s { opacity: 1; color: #c3cfdb; font-size: 13.5px; } body .tiles .tile:nth-child(4) .tl-s { color: #fff; }
body .tiles .tl-l { position: relative; display: flex; align-items: center; gap: 7px; font-size: 13px; color: #c3cfdb; margin-top: 4px; } body .tiles .tl-l b { color: #fff; }
body .tiles .tl-go { position: absolute; right: 16px; bottom: 14px; width: 36px; height: 28px; display: grid; place-items: center; background: #f0b23e; color: #12263a;
  font: 700 17px/1 var(--display); transform: skewX(-12deg); transition: transform .2s; }
body .tiles .tile:nth-child(4) .tl-go { background: #fff; color: #d50f25; }
body .tiles .tile:hover .tl-go { transform: skewX(-12deg) translateX(4px); }
@media (max-width: 560px) { body .tiles { gap: 10px; } body .tiles .tile { min-height: 0; padding: 14px 14px 46px; } body .tiles .tl-l, body .tiles .tl-s { display: none; }
  body .tiles .tl-n { font-size: 28px; margin-top: 22px; } body .tiles .tl-b { font-size: 10.5px; letter-spacing: .1em; align-items: flex-start; }
  body .tiles .tl-b::before { height: 13px; margin-top: 1px; } body .tiles .tl-logo { height: 22px; top: 12px; right: 12px; } body .tiles .tl-logo2 { height: 16px; top: 15px; } }
@media (prefers-reduced-motion: reduce) { body .tiles .tile, body .tiles .tl-go { transition: none; } }
/* la apuesta de la jornada, con el mismo bloque azul marino de Primera y Segunda (9/12/2026) */
body .ptpick, body .stage .ptpick { gap: 8px; padding: 18px 20px 20px; border: 1px solid rgba(140,196,245,.28); border-bottom: 4px solid #f0b23e;
  background: radial-gradient(120% 180% at 100% 0, #1d4468 0%, #12263a 60%); box-shadow: 0 14px 30px -22px rgba(18,38,58,.6); transition: transform .18s, box-shadow .18s; }
body .ptpick:hover, body .stage .ptpick:hover { background: radial-gradient(120% 180% at 100% 0, #22507a 0%, #12263a 60%); transform: translateY(-2px); box-shadow: 0 18px 30px -20px rgba(18,38,58,.7); }
body .ptpick .k { display: flex; align-items: center; gap: 8px; color: #f0b23e; font: 700 11.5px var(--display); letter-spacing: .16em; }
body .ptpick .k::before { content: ""; width: 9px; height: 16px; background: #f0b23e; transform: skewX(-14deg); }
body .pk-teams .cr { width: 48px; height: 48px; filter: drop-shadow(0 3px 6px rgba(0,0,0,.4)); transition: transform .2s; }
body .ptpick:hover .pk-teams .cr { transform: scale(1.08); }
body .pk-teams i { color: #f0b23e; font: 400 15px var(--titular); }
body .pk-teams .pk-m { color: #c9d6e2; } body .pk-m small { color: #b3c1d0; }
/* «Ver el partido» se estira sobre todo el bloque; «Todas las apuestas de la jornada» queda por encima como enlace propio (21/12/2026) */
.ptpick { cursor: pointer; } a.pk-btn { text-decoration: none; } a.pk-btn::before { content: ""; position: absolute; inset: 0; }
.ptpick:has(a.pk-btn:focus-visible) { outline: 3px solid #f0b23e; outline-offset: -3px; } a.pk-btn:focus-visible { outline: none; }
body .ptpick a.pk-todas { position: relative; z-index: 2; justify-self: start; display: inline-flex; align-items: center; gap: 6px; min-height: 32px; padding: 0 0 3px;
  color: #fff !important; font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .07em; text-decoration: none !important; box-shadow: inset 0 -2px 0 #f0b23e; }
body .ptpick a.pk-todas i.fl { font-style: normal; color: #f0b23e; transition: transform .15s; } body .ptpick a.pk-todas:hover i.fl { transform: translateX(3px); }
body .ptpick a.pk-todas:hover { background: rgba(255,255,255,.08); }
@media (max-width: 700px) { body .ptpick a.pk-todas { min-height: 44px; } }
body .pk-l { font: 400 clamp(26px, 3vw, 32px)/1.05 var(--titular); text-transform: uppercase; letter-spacing: .01em; color: #fff; }
body .pk-why { color: #b3c1d0; font-size: 13.5px; text-align: justify; }
body .pk-f { border-top: 1px solid rgba(255,255,255,.14); }
body .pk-n { background: transparent; color: #f0b23e; border: 1px solid rgba(240,178,62,.6); }
body .pk-btn { border: 0; background: #f0b23e; color: #12263a; transform: skewX(-10deg); padding: 8px 15px; font-weight: 700; }
body .pk-btn::after { content: " →"; }
body .ptpick:hover .pk-btn { background: #ffc85a; color: #12263a; }
/* la Quiniela y el Partido de la jornada se mueven como la apuesta al pasar el ratón: suben, crece la sombra y lo
   importante se agranda (pedido el 10/12/2026). La Quiniela sigue en su rojo sobre blanco. */
body .quin { transition: transform .18s, box-shadow .18s; box-shadow: 0 14px 30px -22px rgba(18,38,58,.45); }
body .quin:hover { transform: translateY(-2px); box-shadow: 0 18px 30px -20px rgba(18,38,58,.6); }
body .quin .qm-r i { transition: transform .2s; }
body .quin:hover .qm-r i.on { transform: scale(1.12); }
body .quin-f span:last-child { display: inline-block; transition: transform .2s; }
body .quin:hover .quin-f span:last-child { transform: translateX(3px); }
body .hero-a { transition: transform .18s; }
body .hero-a .ph-hero { transition: box-shadow .18s; }
body .hero-a:hover { transform: translateY(-2px); }
body .hero-a:hover .ph-hero { box-shadow: 0 30px 56px -22px rgba(0,0,0,.65); }
body .hero-a .ph-t .cr { transition: transform .2s; }
body .hero-a:hover .ph-t .cr { transform: scale(1.08); }
body .hero-a:hover .ph-img.ft::before { transform: scale(1.03); }
@media (prefers-reduced-motion: reduce) {
  body .quin, body .quin .qm-r i, body .quin-f span:last-child, body .hero-a, body .hero-a .ph-t .cr, body .hero-a .ph-img.ft::before { transition: none; }
  body .quin:hover, body .hero-a:hover, body .quin:hover .qm-r i.on, body .quin:hover .quin-f span:last-child, body .hero-a:hover .ph-t .cr { transform: none; } }
"""
