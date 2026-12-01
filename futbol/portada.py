"""Portada común «El Laboratorio»: lo más visual de cada sección en una sola página.

Lee los resúmenes que deja cada panel al generarse (data/portada.json y data/segunda/portada.json), los datos de
Liga F, la lista de la quiniela y las noticias ya recogidas. No descarga nada por su cuenta.
"""
from __future__ import annotations

import html
import json
import sqlite3
import urllib.parse

import numpy as np
import pandas as pd

from . import config, crests

OUT = config.ROOT / "reports" / "portada" / "panel.html"
e = html.escape
TZ = "Europe/Madrid"
LG = {"1": ("Primera", "#12263a"), "2": ("Segunda", "#0d3a4a"), "f": ("Liga F", "#5b3a8c"), "q": ("Quiniela", "#d50f25")}


def pct(v) -> str:
    return f"{100 * v:.0f}%"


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


def build() -> str:
    from .report import CSS, _day_label, league_switch, stadium_svg, slug, RELDATE_JS, appbar_html, site_footer, es_decimals
    from .report_quiniela import _q_jornadas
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
    for x in fdf[fdf.date >= now - pd.Timedelta(hours=2)].head(10).itertuples():
        if not x.played:
            M = LF.model(fdf, x.date)
            p = list(LF.probs(M, x.home, x.away)[:3]) if M else None
            up.append({"lg": "f", "home": x.home, "away": x.away, "ko": x.date, "score": None, "p": p, "href": _url("f", f"f-{x.id}")})
    for x in fdf[fdf.played].tail(8).itertuples():
        try:
            M = LF.model(fdf, x.date)
            p = list(LF.probs(M, x.home, x.away)[:3]) if M else None
        except Exception:
            p = None
        done.append({"lg": "f", "home": x.home, "away": x.away, "ko": x.date, "score": [int(x.hg), int(x.ag)], "p": p, "href": _url("f", f"f-{x.id}")})
    up = sorted([x for x in up if x["ko"] >= now - pd.Timedelta(hours=2)], key=lambda x: x["ko"])
    done = sorted(done, key=lambda x: x["ko"], reverse=True)
    up_lg = {lg: [x for x in up if x["lg"] == lg][:8] for lg in ("1", "2", "f")}
    done_lg = {lg: [x for x in done if x["lg"] == lg][:6] for lg in ("1", "2", "f")}

    def tag(lg):
        n, c = LG[lg]
        return f"<span class='lgt' style='--c:{c}'>{n}</span>"

    def bar(p):
        if not p:
            return ""
        return ("<span class='pbar'>" + "".join(f"<i class='{k}' style='flex:{v:.3f}'></i>" for k, v in zip(("h", "d", "a"), p)) + "</span>"
                f"<span class='pnums'><b>{pct(p[0])}</b><b>{pct(p[1])}</b><b>{pct(p[2])}</b></span>")

    def card_up(x):
        k = x["ko"]
        when = (f"<span class='dl'>{e(_day_label(k).split(' de ')[0])}</span>" + (f" · {k:%H:%M}" if k.hour or k.minute else ""))
        p = x.get("p")
        fav = int(np.argmax(p)) if p else -1
        pc = lambda i: (f"<em class='pc{' fav' if i == fav else ''}'>{pct(p[i])}</em>" if p else "")
        otra = f"<span class='mc-o'>Jornada {x['otra']}</span>" if x.get("otra") else ""
        probs = (f"<div class='mc-p'><span>{pc(0)}</span><span><small>Empate</small>{pc(1)}</span><span>{pc(2)}</span></div>" if p else "")
        return (f"<a class='mc' href='{e(x['href'])}' target='_top'><div class='mc-top'><span data-day='{k:%Y-%m-%d}'>{when}</span>{otra}</div>"
                f"<div class='mc-t'><span>{img(x['home'], 44, x['lg'])}<b>{e(x['home'])}</b></span><em>vs</em>"
                f"<span>{img(x['away'], 44, x['lg'])}<b>{e(x['away'])}</b></span></div>{probs}</a>")

    def card_done(x):
        g = x["score"]
        w = 0 if g[0] > g[1] else (2 if g[1] > g[0] else 1)
        k = x["ko"]
        dia = _day_label(k).split(" de ")[0]
        p = x.get("p")
        pron = ""
        if p:
            f_ = int(np.argmax(p))
            quien = (x["home"], "Empate", x["away"])[f_]
            pron = (f"<span class='ur-p {'ok' if f_ == w else 'ko'}'>Pronóstico: {e(quien)} "
                    f"{'✓' if f_ == w else '✗'}</span>")
        return (f"<a class='ur' href='{e(x['href'])}' target='_top'><div class='ur-m'>"
                f"<span class='ur-t{' w' if w == 0 else ''}'>{img(x['home'], 30, x['lg'])}<b>{e(x['home'])}</b></span>"
                f"<span class='ur-s'>{g[0]}<i>-</i>{g[1]}</span>"
                f"<span class='ur-t a{' w' if w == 2 else ''}'><b>{e(x['away'])}</b>{img(x['away'], 30, x['lg'])}</span></div>"
                f"<div class='ur-f'><span>{e(dia)}</span>{pron}</div></a>")

    # ---------- hero: partido de la jornada de Primera ----------
    hero = ""
    F = P1.get("featured")
    if F:
        ko = _ts(F["ko"])
        sc, p = F.get("score"), F.get("p")
        if sc:
            mid = f"<div class='hsc'>{sc[0]}<i>-</i>{sc[1]}</div>"
            when = "Final · " + _day_label(ko)
            lh = la = ""
        else:
            mid = f"<div class='hdr'><small>Empate</small>{pct(p[1])}</div>" if p else ""
            when = _day_label(ko) + f" · {ko:%H:%M}"
            lh, la = (f"<small>Gana</small>{pct(p[0])}", f"<small>Gana</small>{pct(p[2])}") if p else ("", "")
        from .report import photo_hero
        hero = (f"<a class='hero-a' href='{e(_url('1', F['sid']))}' target='_top'>"
                + photo_hero(F["home"], F["away"], f"Partido de la jornada {P1.get('md', '')}", when, mid, lh, la, big=True) + "</a>")

    # ---------- apuesta de la jornada ----------
    pk = P1.get("pick")
    pick = ""
    if pk:
        ko = next((_ts(r["ko"]) for r in P1.get("rows", []) if r.get("mid") == pk.get("mid")), None)
        cuando = (_day_label(ko) + (f" · {ko:%H:%M}" if ko.hour or ko.minute else "")) if ko is not None else ""
        pick = (f"<a class='ptpick' href='{e(_url('1', pk.get('sid', '')))}' target='_top'><span class='k'>La apuesta de la jornada</span>"
                f"<span class='pk-teams'>{crests.img(pk['home'], 40)}<i>vs</i>{crests.img(pk['away'], 40)}</span>"
                f"<span class='pk-m'>{e(pk['home'])} – {e(pk['away'])}</span><b class='pk-l'>{e(pk['label'])}</b>"
                f"<span class='pk-w'>{e(cuando)}</span><span class='pk-go'>Por qué, en la ficha del partido →</span></a>")

    # ---------- quiniela: boleto en miniatura ----------
    quin = ""
    try:
        JQ = _q_jornadas()
        if JQ:
            j = JQ[-1]
            cells, jug = "", 0
            for r in j["filas"]:
                if r["n"] == 15:
                    continue
                jug += bool(r["real"])
                cells += ("<span class='qm-r'><em>" + str(r["n"]) + "</em>"
                          + "".join(f"<i class='{'on' if r['real'] == k else ''}'>{k}</i>" for k in "1X2") + "</span>")
            fecha = _day_label(pd.Timestamp(j["fecha"]))
            quin = (f"<a class='quin' href='{e(_url('q'))}' target='_top'><div class='quin-h'><b>La Quiniela</b><span>{e(fecha)}</span></div>"
                    f"<div class='quin-g'>{cells}</div><div class='quin-f'><span class='qf-n'><b>{jug}</b>/14 partidos con resultado</span>"
                    f"<span>Ver el boleto →</span></div></a>")
    except Exception:
        pass

    # ---------- accesos a cada sección ----------
    def lead(P):
        t = (P.get("table") or [None])[0]
        return t
    tiles = []
    for lg, P, hook in (("1", P1, "Jornada {md} · apuestas, fichas y estadísticas"), ("2", P2, "Jornada {md} · pronósticos para la quiniela")):
        t = lead(P)
        pend = sum(1 for r in P.get("rows", []) if not r.get("score") and not r.get("otra"))
        sub = hook.format(md=P.get("md", ""))
        big = f"{pend} por jugar" if pend else "Jornada terminada"
        lo = league_logo(lg)
        wm = f"<img class='tl-logo tl-logo{lg}' src='{lo}' alt='{LOGOS[lg][1]}'>" if lo else ""
        tiles.append(f"<a class='tile' style='--c:{LG[lg][1]}' href='{e(_url(lg))}' target='_top'>{wm}<span class='tl-n'>{LG[lg][0]}</span>"
                     f"<span class='tl-b'>{e(big)}</span><span class='tl-s'>{e(sub)}</span>"
                     + (f"<span class='tl-l'>{crests.img(t['team'], 20)}Líder: <b>{e(t['team'])}</b> · {t['pts']} pts</span>" if t else "") + "</a>")
    fl = sorted(fst, key=lambda x: int(next((s["displayValue"] for s in x["stats"] if s["name"] == "rank"), 99)))
    ftop = fl[0]["team"]["displayName"] if fl else ""
    fpts = next((s["displayValue"] for s in fl[0]["stats"] if s["name"] == "points"), "") if fl else ""
    fpend = sum(1 for x in up if x["lg"] == "f")
    wmf = "<span class='wm wq'>F</span>"
    tiles.append(f"<a class='tile' style='--c:{LG['f'][1]}' href='{e(_url('f'))}' target='_top'>{wmf}<span class='tl-n'>Liga F</span>"
                 f"<span class='tl-b'>{fpend} partidos próximos</span><span class='tl-s'>Probabilidades y fichas de cada partido</span>"
                 + (f"<span class='tl-l'>{img(ftop, 20, 'f')}Líder: <b>{e(ftop)}</b> · {fpts} pts</span>" if ftop else "") + "</a>")
    tiles.append(f"<a class='tile' style='--c:{LG['q'][1]}' href='{e(_url('q'))}' target='_top'><span class='wm wq'>1X2</span><span class='tl-n'>Quiniela</span>"
                 f"<span class='tl-b'>El boleto, en directo</span><span class='tl-s'>Resultados de la jornada, marca y sube tu quiniela</span></a>")

    # ---------- clasificaciones ----------
    def table_box(lg, rows, n=6):
        if not rows:
            return ""
        mx = max(r["pts"] for r in rows) or 1
        li = ""
        for i, r in enumerate(rows[:n], 1):
            form = "".join(f"<i class='f{c}'></i>" for c in r.get("form", ""))
            # cada equipo lleva a su ficha (Primera y Segunda); en Liga F, al panel
            href = _url(lg, crests.tslug(r["team"])) if lg in ("1", "2") else _url(lg)
            li += (f"<li><a href='{e(href)}' target='_top'><span class='n'>{i}</span>{crests.img(r['team'], 24) if lg != 'f' else img(r['team'], 24, lg)}"
                   f"<span class='tn'>{e(r['team'])}</span>"
                   f"<span class='fm'>{form}</span><span class='pb'><i style='width:{100 * r['pts'] / mx:.0f}%'></i></span><b>{r['pts']}</b></a></li>")
        return (f"<div class='tb' style='--c:{LG[lg][1]}'><h3>{LG[lg][0]}</h3><ol>{li}</ol>"
                f"<a class='more' href='{e(_url(lg))}' target='_top'>Clasificación completa →</a></div>")
    frows = []
    for x in fl:
        S = {s["name"]: s.get("displayValue") for s in x["stats"]}
        t = x["team"]["displayName"]
        g = fdf[fdf.played & ((fdf.home == t) | (fdf.away == t))].tail(5)
        form = "".join(("G" if (r.hg if r.home == t else r.ag) > (r.ag if r.home == t else r.hg) else ("E" if r.hg == r.ag else "P")) for r in g.itertuples())
        frows.append({"team": t, "pts": int(S.get("points") or 0), "form": form})
    tables = table_box("1", P1.get("table", [])) + table_box("2", P2.get("table", [])) + table_box("f", frows)

    # ---------- prensa ----------
    news = _load(config.ROOT / "data" / "news.json") or []
    lim = (now - pd.Timedelta(days=4)).strftime("%Y-%m-%d")
    pri = {"sanción": 3, "lesión": 3, "regreso": 2, "entrenador": 2, "crisis": 2}
    from .news import _OFF
    cand = [x for x in news if lim <= x.get("date", "") <= now.strftime("%Y-%m-%dT%H:%M") and x.get("title")
            and x.get("link", "").startswith("http") and not _OFF.search(x["title"]) and not _OFF.search(x.get("summary") or "")]
    cand.sort(key=lambda x: (max([pri.get(s, 0) for s in x.get("signals") or []] or [0]), x.get("date", "")), reverse=True)
    seen, press = set(), []
    for x in cand:
        if x["team"] in seen:
            continue
        seen.add(x["team"])
        press.append(x)
        if len(press) == 4:
            break
    vistos_t = {x["title"] for x in press}
    mas = []
    for x in cand:
        if x["title"] not in vistos_t:
            vistos_t.add(x["title"])
            mas.append(x)
        if len(mas) == 20:
            break
    mas_html = ("<details class='nwm'><summary>Ver más noticias</summary><ul>" + "".join(
        f"<li><a href='{e(x['link'])}' target='_blank' rel='noopener'>{crests.img(x['team'], 20)}<span class='nwm-t'>{e(x['team'])}</span>"
        f"<b>{e(x['title'])}</b><small>{e(x.get('source', ''))}</small></a></li>" for x in mas) + "</ul></details>") if mas else ""
    press_html = "".join(
        f"<a class='nw' style='--c:{crests.color(x['team'])}' href='{e(x['link'])}' target='_blank' rel='noopener'>{crests.img(x['team'], 120, 'wm')}"
        f"<span class='nw-t'>{crests.img(x['team'], 22)}{e(x['team'])}</span><b>{e(x['title'])}</b>"
        f"<span class='nw-s'>{e(x.get('source', ''))} · Leer →</span></a>" for x in press)

    # ---------- goleadores ----------
    sc = ""
    for lg, P in (("1", P1), ("2", P2)):
        def det(s_):
            partes = []
            if s_.get("pj"):
                partes.append(f"{s_['pj']} partidos")
            if s_.get("mpg"):
                partes.append(f"un gol cada {s_['mpg']} min")
            if s_.get("assists"):
                partes.append(f"{s_['assists']} {'asistencia' if s_['assists'] == 1 else 'asistencias'}")
            return " · ".join(partes)
        filas = "".join(f"<a class='gs{' top' if i == 0 else ''}' href='{e(_url(lg, 'j/' + s_['pid'] if s_.get('pid') else 'v-estadisticas'))}' target='_top'>"
                        f"<span class='gs-n'>{i + 1}</span>{crests.img(s_['team'], 34)}"
                        f"<span><b>{e(s_['player'])}</b><small>{e(s_['team'])}{(' · ' + e(det(s_))) if det(s_) else ''}</small></span>"
                        f"<em>{s_['goals']}<small>goles</small></em></a>"
                        for i, s_ in enumerate(P.get("scorers", [])[:5]))
        asis = P.get("assisters") or []
        asis_html = ("<div class='gs-as'><span>Más asistencias</span>" + "".join(
            f"<a href='{e(_url(lg, 'j/' + a['pid']))}' target='_top'>{crests.img(a['team'], 18)}{e(a['player'])} <b>{a['assists']}</b></a>"
            for a in asis) + "</div>") if asis else ""
        if filas:
            sc += (f"<div class='lgb' style='--c:{LG[lg][1]}'><h3>{LG[lg][0]}</h3><div class='gsl'>{filas}</div>{asis_html}"
                   f"<a class='gs-more' href='{e(_url(lg, 'v-estadisticas'))}' target='_top'>Todas las estadísticas →</a></div>")

    def por_liga(grupos, render, cls):
        out_ = ""
        for lg in ("1", "2", "f"):
            xs = grupos.get(lg) or []
            if xs:
                out_ += (f"<div class='lgb' style='--c:{LG[lg][1]}'><h3>{LG[lg][0]}</h3>"
                         f"<div class='{cls}'>{''.join(render(x) for x in xs)}</div></div>")
        return out_
    up_html, done_html = por_liga(up_lg, card_up, "strip"), por_liga(done_lg, card_done, "rgrid")

    today_lbl = f"{_day_label(now)}"
    page = f"""<meta charset="utf-8"><title>El Laboratorio</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700&family=Roboto+Condensed:wght@500;700&display=swap">
<style>{CSS}
{PCSS}
</style>
{appbar_html("h")}
<div class="wrap pt">
  <div class="pt-date" data-today>{e(today_lbl)}</div>
  <section class="pt-hero">
    <div class="pt-hl">{hero}</div>
    <div class="pt-hr">{pick}{quin}</div>
  </section>
  <section class="tiles">{''.join(tiles)}</section>
  {f'<section><h2 class="pt-h">Próximos partidos</h2>{up_html}</section>' if up_html else ''}
  {f'<section><h2 class="pt-h">Últimos resultados</h2>{done_html}</section>' if done_html else ''}
  <section><h2 class="pt-h">Clasificaciones</h2><div class="tbs">{tables}</div></section>
  {f'<section><h2 class="pt-h">En la prensa</h2><div class="nws">{press_html}</div>{mas_html}</section>' if press else ''}
  {f'<section><h2 class="pt-h">Goleadores</h2><div class="gss">{sc}</div></section>' if sc else ''}
  {site_footer("Fuentes: ESPN (resultados, calendario, clasificaciones, goleadores, escudos y logotipos), football-data.co.uk, "
               "combinacionganadora.com (quiniela) y las noticias de Marca, AS, Mundo Deportivo, Relevo y ESPN.")}
</div>
{RELDATE_JS}{CRL_JS}"""
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(crests.with_crests(es_decimals(page)), encoding="utf-8")
    from . import fotos
    fotos.copy_to(OUT.parent)
    return str(OUT)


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

PCSS = """
.pt { display: grid; gap: 26px; padding-top: 18px; }
.pt-date { font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .08em; color: var(--muted); margin-bottom: -14px; }
.pt-h { margin: 0 0 12px; font: 700 24px var(--display); color: var(--navy); text-transform: uppercase; letter-spacing: .01em; display: flex; align-items: center; gap: 12px; }
.pt-h::after { content: ""; flex: 1; height: 3px; background: var(--navy); }
.pt-hero { display: grid; grid-template-columns: minmax(0, 1.75fr) minmax(280px, 1fr); gap: 16px; align-items: stretch; }
.pt-hr { display: grid; gap: 16px; grid-template-rows: auto 1fr; }
.hero-a { display: block; text-decoration: none; color: inherit; } .hero-a .ph-hero { height: 100%; } .hero-a .ph-img { min-height: 100%; }
.hero-st .st-t .cr { width: 84px; height: 84px; } .hero-st .st-t b { font-size: 28px; }
.ptpick { position: relative; display: grid; gap: 6px; padding: 18px 20px; background: var(--navy); color: #fff; text-decoration: none; overflow: hidden; }
.ptpick .k { font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .08em; color: var(--sky); }
.pk-teams { display: flex; align-items: center; gap: 10px; } .pk-teams i { font: 700 13px var(--display); font-style: normal; color: var(--sky); }
.pk-teams .cr { filter: drop-shadow(0 2px 4px rgba(0,0,0,.4)); }
.pk-m { font-size: 14px; color: #c9d6e2; } .pk-l { font: 700 26px/1.1 var(--display); }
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
.tile { position: relative; overflow: hidden; display: grid; align-content: end; gap: 4px; min-height: 170px; padding: 16px 18px; background: var(--c); color: #fff; text-decoration: none; }
.tile::before { content: ""; position: absolute; inset: 0; background: linear-gradient(160deg, rgba(255,255,255,.10), transparent 55%); }
.tile .wm { position: absolute; right: -26px; top: -18px; width: 150px; height: 150px; opacity: .22; filter: grayscale(.2); }
.tiles .tile { padding-top: 84px; }
.tile .tl-logo { position: absolute; top: 18px; left: 18px; width: auto; height: 50px; }
.tile .tl-logo2 { height: 40px; top: 22px; }
.tile .wq { font: 700 92px/1 var(--display); opacity: .2; width: auto; height: auto; right: -6px; top: -4px; letter-spacing: -.04em; }
.tl-n { position: relative; font: 700 30px/1 var(--display); text-transform: uppercase; letter-spacing: .01em; }
.tl-b { position: relative; font: 700 15px var(--display); color: #fff; opacity: .92; } .tl-s { position: relative; font-size: 13px; opacity: .8; }
.tl-l { position: relative; display: flex; align-items: center; gap: 6px; margin-top: 6px; padding-top: 8px; border-top: 1px solid rgba(255,255,255,.25); font-size: 13px; }
.tile:hover { filter: brightness(1.08); } .tile:hover .tl-n::after { content: " →"; }
.strip { display: grid; grid-auto-flow: column; grid-auto-columns: 220px; gap: 12px; overflow-x: auto; scroll-snap-type: x mandatory; padding-bottom: 6px; }
.mc { scroll-snap-align: start; display: grid; gap: 10px; padding: 12px 14px; background: var(--surface); border: 1px solid var(--line); text-decoration: none; color: var(--fg); }
.mc:hover { border-color: var(--navy); }
.mc-top { display: flex; justify-content: space-between; align-items: center; font: 700 12px var(--display); text-transform: uppercase; color: var(--muted); }
.lgt { background: var(--c); color: #fff; font: 700 10.5px var(--display); text-transform: uppercase; letter-spacing: .05em; padding: 2px 6px; }
.mc-t { display: grid; grid-template-columns: 1fr auto 1fr; align-items: start; gap: 4px; text-align: center; }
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
.ur-p.ok { color: var(--good); } .ur-p.ko { color: var(--bad); }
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
.tb li .n { color: var(--muted); font: 700 12px var(--display); } .tb li .tn { font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tb li b { font: 700 16px var(--display); text-align: right; color: var(--navy); }
.tb .fm { display: flex; gap: 2px; } .tb .fm i { width: 7px; height: 7px; } .fG { background: var(--good); } .fE { background: #9aa6b2; } .fP { background: var(--bad); }
.tb .pb { height: 6px; background: #edf0f3; } .tb .pb i { display: block; height: 100%; background: var(--c); }
.tb .more { display: block; text-decoration: none; padding: 9px 14px; font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--c); }
.tb:hover { border-color: var(--c); }
.nws { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }
.nw { position: relative; overflow: hidden; display: grid; align-content: space-between; gap: 10px; min-height: 180px; padding: 14px 16px; background: var(--c); color: #fff; text-decoration: none; }
.nw::before { content: ""; position: absolute; inset: 0; background: linear-gradient(180deg, rgba(0,0,0,.05), rgba(0,0,0,.55)); }
.nw .wm { position: absolute; right: -24px; bottom: -20px; width: 120px; height: 120px; opacity: .25; }
.nw > * { position: relative; } .nw .wm { position: absolute; }
.nw-t { display: flex; align-items: center; gap: 7px; font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .05em; }
.nw b { font: 700 19px/1.15 var(--display); } .nw-s { font: 700 12px var(--display); text-transform: uppercase; color: rgba(255,255,255,.85); }
.nw:hover::before { background: linear-gradient(180deg, rgba(0,0,0,.15), rgba(0,0,0,.65)); }
.nwm { margin-top: 10px; background: var(--surface); border: 1px solid var(--line); }
.nwm summary { cursor: pointer; padding: 10px 14px; font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--navy); list-style: none; }
.nwm summary::-webkit-details-marker { display: none; } .nwm summary::after { content: " ↓"; } .nwm[open] summary::after { content: " ↑"; }
.nwm ul { list-style: none; margin: 0; padding: 0 14px 8px; }
.nwm li a { display: grid; grid-template-columns: 20px 130px minmax(0, 1fr) auto; gap: 10px; align-items: center; padding: 8px 0; border-top: 1px solid #edf0f3; color: var(--fg); text-decoration: none; font-size: 14px; }
.nwm li a:hover b { text-decoration: underline; } .nwm-t { font: 700 12px var(--display); text-transform: uppercase; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.nwm b { font-weight: 500; } .nwm small { color: var(--muted); font-size: 12px; white-space: nowrap; }
@media (max-width: 560px) { .nwm li a { grid-template-columns: 20px minmax(0, 1fr); } .nwm-t, .nwm small { display: none; } }
.gss { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; } .gsl { display: grid; gap: 8px; }
.lgb { margin-bottom: 14px; min-width: 0; } .pt > section { min-width: 0; } .lgb > h3 { margin: 0 0 8px; display: flex; align-items: center; gap: 8px; font: 700 14px var(--display);
  text-transform: uppercase; letter-spacing: .06em; color: var(--fg); } .lgb > h3::before { content: ""; width: 12px; height: 12px; border-radius: 3px; background: var(--c); }
.crl { display: inline-flex; cursor: pointer; transition: transform .12s; } .crl:hover { transform: scale(1.1); }
.gs { display: grid; grid-template-columns: 18px 34px minmax(0, 1fr) auto; gap: 10px; align-items: center; padding: 9px 14px; background: var(--surface); border: 1px solid var(--line); text-decoration: none; color: var(--fg); }
.gs:hover b { text-decoration: underline; } .gs-n { font: 700 13px var(--display); color: var(--muted); } .gs.top .gs-n { color: var(--sky); }
.gs em small { display: block; font: 700 9.5px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); text-align: center; margin-top: -4px; }
.gs.top em small { color: #c9d6e2; }
.gs-as { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; margin-top: 10px; font-size: 13.5px; }
.gs-as > span { font: 700 11.5px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }
.gs-as a { display: inline-flex; align-items: center; gap: 5px; color: var(--fg); text-decoration: none; } .gs-as a:hover { text-decoration: underline; }
.gs-as b { font: 700 15px var(--display); color: var(--navy); }
.gs-more { display: inline-block; margin-top: 8px; font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--c); text-decoration: none; }
.gs span { display: grid; min-width: 0; } .gs b { font: 700 16px var(--display); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .gs small { font-size: 12px; color: var(--muted); }
.gs em { font: 700 30px/1 var(--display); font-style: normal; color: var(--navy); } .gs.top { background: var(--navy); color: #fff; } .gs.top em { color: #fff; } .gs.top small { color: #c9d6e2; }
@media (max-width: 1100px) { .tiles, .nws { grid-template-columns: repeat(2, 1fr); } .tbs, .gss { grid-template-columns: 1fr; } }
@media (max-width: 860px) { .pt-hero { grid-template-columns: 1fr; } }
@media (max-width: 560px) { .tiles .tile { padding-top: 62px; } .tile .tl-logo { height: 36px; top: 12px; left: 12px; } .tile .tl-logo2 { height: 28px; top: 16px; } .tiles { grid-template-columns: 1fr 1fr; gap: 8px; } .tile { min-height: 130px; padding: 12px; } .tl-n { font-size: 22px; } .tl-s, .tl-l { display: none; }
  .nws { grid-template-columns: 1fr; } .nw { min-height: 130px; } .rgrid { grid-template-columns: 1fr; }
  .pt-h { font-size: 20px; } .hero-st .st-t .cr { width: 50px; height: 50px; } .hero-st .st-t b { font-size: 16px; } }
"""
