"""Liga F: panel sencillo (próxima jornada con 1X2, última jornada y clasificación).

Datos de ESPN (calendario y resultados por equipo, clasificación y escudos). Modelo deliberadamente simple:
goles esperados de cada equipo con medias de ataque y defensa ponderadas por recencia (vida media de 120 días),
encogidas hacia la media de la liga, ventaja de campo estimada con los propios datos y Poisson para el 1X2.
"""
from __future__ import annotations

import base64
import io
import json
import math
import urllib.request

import numpy as np
import pandas as pd

from . import config

API = "https://site.api.espn.com/apis/site/v2/sports/soccer/esp.w.1"
DIR = config.ROOT / "data" / "ligaf"
OUT = config.ROOT / "reports" / "ligaf" / "panel.html"
UA = {"User-Agent": "laliga-predictor (uso personal)"}


def _get(url: str) -> dict:
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))


def fetch(verbose: bool = True) -> pd.DataFrame:
    DIR.mkdir(parents=True, exist_ok=True)
    teams = _get(f"{API}/teams")["sports"][0]["leagues"][0]["teams"]
    rows, crest = {}, {}
    try:
        crest = json.loads((DIR / "crests.json").read_text())
    except Exception:
        crest = {}
    for t in teams:
        t = t["team"]
        name, tid = t["displayName"], t["id"]
        if name not in crest and t.get("logos"):
            try:
                from PIL import Image
                raw = urllib.request.urlopen(urllib.request.Request(t["logos"][0]["href"], headers=UA), timeout=30).read()
                im = Image.open(io.BytesIO(raw)).convert("RGBA")
                im.thumbnail((64, 64))
                b = io.BytesIO()
                im.save(b, "PNG", optimize=True)
                crest[name] = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
            except Exception:
                pass
        for q in ("", "?season=2025", "?fixture=true"):
            try:
                d = _get(f"{API}/teams/{tid}/schedule{q}")
            except Exception:
                continue
            for x in d.get("events", []):
                c = x["competitions"][0]
                comp = {z["homeAway"]: z for z in c["competitors"]}
                if "home" not in comp or "away" not in comp:
                    continue
                sc = lambda z: (z.get("score") or {}).get("displayValue") if isinstance(z.get("score"), dict) else z.get("score")
                st = (c.get("status") or x.get("status") or {}).get("type", {}).get("name", "")
                rows[x["id"]] = {"id": x["id"], "date": x["date"], "home": comp["home"]["team"]["displayName"],
                                 "away": comp["away"]["team"]["displayName"], "hg": sc(comp["home"]), "ag": sc(comp["away"]),
                                 "status": st}
    (DIR / "crests.json").write_text(json.dumps(crest))
    df = pd.DataFrame(rows.values())
    df["date"] = pd.to_datetime(df.date, utc=True).dt.tz_convert("Europe/Madrid")
    df["played"] = df.status.str.contains("FULL_TIME|FINAL|STATUS_FINAL", regex=True) & df.hg.notna()
    for c in ("hg", "ag"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.sort_values("date").reset_index(drop=True)
    df.to_json(DIR / "partidos.json", orient="records", date_format="iso", force_ascii=False)
    try:
        st = _get("https://site.api.espn.com/apis/v2/sports/soccer/esp.w.1/standings")
        (DIR / "clasificacion.json").write_text(json.dumps(st["children"][0]["standings"]["entries"], ensure_ascii=False))
    except Exception:
        pass
    if verbose:
        print(f"[liga F] {int(df.played.sum())} jugados, {int((~df.played).sum())} por jugar")
    return df


def model(df: pd.DataFrame, when: pd.Timestamp) -> dict:
    """Ataque y defensa de cada equipo (relativos a la media) y media de goles local/visitante."""
    p = df[df.played & (df.date < when)]
    if p.empty:
        return {}
    age = (when - p.date).dt.days.to_numpy(float)
    w = 0.5 ** (age / 120)
    mh, ma = np.average(p.hg, weights=w), np.average(p.ag, weights=w)
    teams = set(p.home) | set(p.away)
    att, dfn = {}, {}
    k = 4.0   # encogimiento hacia la media (partidos «virtuales»)
    for t in teams:
        h, a = p.home == t, p.away == t
        wf = np.concatenate([w[h], w[a]])
        gf = np.concatenate([p.hg[h] / mh, p.ag[a] / ma])
        ga = np.concatenate([p.ag[h] / ma, p.hg[a] / mh])
        att[t] = (np.sum(wf * gf) + k) / (np.sum(wf) + k)
        dfn[t] = (np.sum(wf * ga) + k) / (np.sum(wf) + k)
    return {"att": att, "def": dfn, "mh": mh, "ma": ma}


def probs(M: dict, home: str, away: str) -> tuple[float, float, float, float, float]:
    lh = M["mh"] * M["att"].get(home, 1) * M["def"].get(away, 1)
    la = M["ma"] * M["att"].get(away, 1) * M["def"].get(home, 1)
    P = lambda l, k: math.exp(-l) * l ** k / math.factorial(k)
    h = d = a = 0.0
    for i in range(11):
        for j in range(11):
            q = P(lh, i) * P(la, j)
            if i > j:
                h += q
            elif i == j:
                d += q
            else:
                a += q
    s = h + d + a
    return h / s, d / s, a / s, lh, la


def pct3(ph: float, pd_: float, pa: float) -> tuple[int, int, int]:
    """Los tres porcentajes del 1X2 en enteros que suman 100 (método del resto mayor)."""
    v = [100 * ph, 100 * pd_, 100 * pa]
    n = [math.floor(x) for x in v]
    for i in sorted(range(3), key=lambda i: v[i] - n[i], reverse=True)[:max(0, 100 - sum(n))]:
        n[i] += 1
    return n[0], n[1], n[2]


def build() -> str:
    from .report import CSS, JORNADAS_JS, _day_label, league_switch, stadium_svg, appbar_html, es_decimals, site_footer, vstage, flecha_html
    from . import crests as _cr
    import html
    e = html.escape
    pct = lambda v: f"{100 * v:.0f}%"
    df = pd.read_json(DIR / "partidos.json", orient="records")
    df["date"] = pd.to_datetime(df.date, utc=True).dt.tz_convert("Europe/Madrid")
    crest = json.loads((DIR / "crests.json").read_text()) if (DIR / "crests.json").exists() else {}
    img = lambda t, s=22: (f"<img class='cr' src='{crest[t]}' width='{s}' height='{s}' alt=''>" if t in crest else "")
    now = pd.Timestamp.now(tz="Europe/Madrid")
    season = df[df.date >= pd.Timestamp("2026-08-01", tz="Europe/Madrid")]

    def form(t, before, side="h"):   # el último partido, junto al escudo y resaltado (9/12/2026)
        g = df[df.played & ((df.home == t) | (df.away == t)) & (df.date < before)].tail(5)
        out = []
        for i, x in enumerate(g.itertuples()):
            gf, ga = (x.hg, x.ag) if x.home == t else (x.ag, x.hg)
            r = "G" if gf > ga else ("E" if gf == ga else "P")
            ult = " ult" if i == len(g) - 1 else ""
            out.append(f"<i class='f{r}{ult}' title='{'Último partido: ' if ult else ''}{e(x.home)} {int(x.hg)}-{int(x.ag)} {e(x.away)}'>{r}</i>")
        return f"<span class='fm'>{''.join(out[::-1] if side == 'a' else out)}</span>"

    def rows(g, played):
        out, last = "", None
        for x in g.itertuples():
            dl = _day_label(x.date)
            if dl != last:
                out += ("</div>" if last else "") + f"<h3 class='day'>{e(dl)}</h3><div class='fxs'>"
                last = dl
            if played:
                mid = f"<span class='sc'>{int(x.hg)}<i>-</i>{int(x.ag)}</span>"
            else:
                M = model(df, x.date)
                ph, pd_, pa, lh, la = probs(M, x.home, x.away) if M else (np.nan,) * 5
                k = int(np.argmax([ph, pd_, pa])) if M else -1
                tri = [f"{v}%" for v in pct3(ph, pd_, pa)] if M else [""] * 3
                mid = "<span class='ox'>" + "".join(f"<span class='o{' on' if i == k else ''}'><small>{lab}</small>{v}</span>"
                                                    for i, (lab, v) in enumerate(zip("1X2", tri))) + "</span>"
            out += (f"<a class='fx lk{' done' if played else ''}' href='#f-{x.id}'><span class='tm'>{x.date:%H:%M}</span>"
                    f"<span class='tq h'><span class='nm'><b>{e(x.home)}</b>{form(x.home, x.date)}</span>{img(x.home, 24)}</span>"
                    f"<span class='mid'>{mid}</span>"
                    f"<span class='tq a'>{img(x.away, 24)}<span class='nm'><b>{e(x.away)}</b>{form(x.away, x.date, 'a')}</span></span></a>")
        return out + ("</div>" if last else "")

    up = season[~season.played & (season.date >= now - pd.Timedelta(hours=3))]
    nxt = up[up.date < up.date.min() + pd.Timedelta(days=4)] if len(up) else up
    done = season[season.played]
    lst = done[done.date > done.date.max() - pd.Timedelta(days=4)] if len(done) else done
    st = json.loads((DIR / "clasificacion.json").read_text()) if (DIR / "clasificacion.json").exists() else []
    pos = {}
    for en in st:
        S_ = {q["name"]: q.get("displayValue") for q in en["stats"]}
        pos[en["team"]["displayName"]] = (int(S_.get("rank", 0) or 0), S_.get("points"), S_.get("gamesPlayed"))

    def tabla(before):
        """Puesto y puntos de cada equipo con lo jugado antes de una fecha (puntos, diferencia de goles y goles a
        favor, que es como ordena la clasificación oficial). El puesto es None si no se puede desempatar."""
        T = {t: (0, 0, 0) for t in set(season.home) | set(season.away)}
        for x in season[season.played & (season.date < before)].itertuples():
            for t, gf, ga in ((x.home, x.hg, x.ag), (x.away, x.ag, x.hg)):
                p_, d_, f_ = T[t]
                T[t] = (p_ + (3 if gf > ga else (1 if gf == ga else 0)), d_ + int(gf - ga), f_ + int(gf))
        V = list(T.values())
        return {t: (None if V.count(k) > 1 else 1 + sum(v > k for v in V), k[0]) for t, k in T.items()}

    trs = ""
    pre = tabla(lst.date.min()) if len(lst) else {}     # puesto antes de la última jornada, para la flecha (10/12/2026)
    for en in sorted(st, key=lambda x: int(next((s["displayValue"] for s in x["stats"] if s["name"] == "rank"), 99))):
        S = {s["name"]: s.get("displayValue") for s in en["stats"]}
        t = en["team"]["displayName"]
        r = int(S.get("rank", 0) or 0)
        z = "z1" if r <= 1 else ("z2" if r <= 3 else ("z3" if r >= len(st) - 1 else ""))
        pp = (pre.get(t) or (None,))[0]
        trs += (f"<tr class='{z}'><td class='n'>{r}</td><td class='tn'>{img(t, 16)}<span>{e(t)}</span>{flecha_html(pp - r) if pp and r else ''}</td><td>{S.get('gamesPlayed')}</td>"
                f"<td>{'0' if str(S.get('pointDifferential')) in ('+0', '-0') else S.get('pointDifferential')}</td><td class='p'>{S.get('points')}</td></tr>")


    def color(t):
        for n in (t, t.replace(" Femenino", ""), t.replace(" Women", ""), t.replace("FC ", "").replace(" FC", "")):
            c = _cr.color(n)
            if c and c != "#12263a":
                return c
        return "#2b4a6b"

    def facts(t, before, played=False):
        """Frases del equipo. Todas cuentan el mismo momento: hoy en un partido por jugar y justo antes del partido
        en uno ya jugado (la clasificación de entonces se rehace con los resultados anteriores)."""
        g = df[df.played & ((df.home == t) | (df.away == t)) & (df.date < before) & (df.date >= pd.Timestamp("2026-08-01", tz="Europe/Madrid"))]
        out = []
        es, lleva, enc, marc = (("Llegaba", "Llevaba", "Encadenaba", "Había marcado") if played
                                else ("Es", "Lleva", "Encadena", "Ha marcado"))
        if len(g):
            if not played and t in pos and str(pos[t][2]) == str(len(g)):
                r, pts = pos[t][0], pos[t][1]   # clasificación oficial de hoy, con los mismos partidos que el resto
            else:
                r, pts = tabla(before).get(t, (None, None))
            if pts is not None:
                out.append(f"{es} <b>{r}.ª</b> con <b>{pts}</b> puntos." if r else f"{es} con <b>{pts}</b> puntos.")
        if len(g):
            gf = sum((x.hg if x.home == t else x.ag) for x in g.itertuples())
            ga = sum((x.ag if x.home == t else x.hg) for x in g.itertuples())
            out.append(f"{lleva} <b>{int(gf)}</b> goles a favor y <b>{int(ga)}</b> en contra en {len(g)} partidos.")
            res = ["G" if (x.hg if x.home == t else x.ag) > (x.ag if x.home == t else x.hg) else ("E" if x.hg == x.ag else "P") for x in g.itertuples()]
            def run(ok):
                n = 0
                for r_ in reversed(res):
                    if r_ not in ok:
                        break
                    n += 1
                return n
            for ok, txt in (("G", "victorias seguidas"), ("GE", "partidos sin perder"), ("P", "derrotas seguidas"), ("EP", "partidos sin ganar")):
                n = run(ok)
                if n >= 3:
                    out.append(f"{enc} <b>{n}</b> {txt}.")
                    break
            sc = [(x.hg if x.home == t else x.ag) for x in g.itertuples()]
            n = 0
            for v in reversed(sc):
                if v == 0:
                    break
                n += 1
            if n >= 4:
                out.append(f"{marc} en los últimos <b>{n}</b> partidos.")
        return "".join(f"<li>{x}</li>" for x in out)

    def recent(t, before):
        g = df[df.played & ((df.home == t) | (df.away == t)) & (df.date < before)].tail(5).iloc[::-1]
        li = ""
        for x in g.itertuples():
            gf, ga = (x.hg, x.ag) if x.home == t else (x.ag, x.hg)
            r = "G" if gf > ga else ("E" if gf == ga else "P")
            li += (f"<li><i class='f{r}'>{r}</i><span>{x.date:%d/%m}</span><span class='l'>{e(x.home)} {int(x.hg)}-{int(x.ag)} {e(x.away)}</span></li>")
        return li

    def ficha(x, played):
        M = model(df, x.date)
        ph, pd_, pa, lh, la = probs(M, x.home, x.away) if M else (np.nan,) * 5
        ok = ph == ph
        t1, tx, t2 = (f"{v}%" for v in pct3(ph, pd_, pa)) if ok else ("", "", "")   # los tres suman 100
        when = _day_label(x.date) + (f" · {x.date:%H:%M}" if not played else "")
        if played:
            midh = f"<div class='hsc'>{int(x.hg)}<i>-</i>{int(x.ag)}</div>"
            when = "Final · " + when
            lh_ = la_ = ""
        else:
            midh = f"<div class='hdr'><small>Empate</small>{tx}</div>" if ok else f"<div class='hdr'>{x.date:%H:%M}</div>"
            lh_, la_ = t1, t2
        stad = (f"<div class='stad'><div class='st-field lf-bg' style='background:radial-gradient(120% 150% at 0% 0%,{color(x.home)}55,transparent 58%),linear-gradient(135deg,#1b3550,#0e1a26 78%);border-bottom:4px solid #f0b23e'><div class='st-in'>"
                f"<div class='st-lab'><span>Liga F</span><span>{e(when)}</span></div>"
                f"<div class='st-t'>{img(x.home, 72)}<b>{e(x.home)}</b><em>{lh_}</em></div><div class='st-mid'>{midh}</div>"
                f"<div class='st-t'>{img(x.away, 72)}<b>{e(x.away)}</b><em>{la_}</em></div></div></div></div>")
        blk = ""
        if ok:
            # marcador más probable
            P = lambda l, k: math.exp(-l) * l ** k / math.factorial(k)
            best = max(((i, j) for i in range(6) for j in range(6)), key=lambda ij: P(lh, ij[0]) * P(la, ij[1]))
            pb = P(lh, best[0]) * P(la, best[1])
            o25 = 1 - sum(P(lh, i) * P(la, j) for i in range(3) for j in range(3) if i + j <= 2)
            btts = (1 - P(lh, 0)) * (1 - P(la, 0))
            lab = "Nuestro pronóstico antes del partido" if played else "Probabilidades"
            blk = (f"<div class='panel'><h3>{lab}</h3><div class='lf-bar'><span class='h' style='width:{100 * ph:.1f}%'>{t1}</span>"
                   f"<span class='d' style='width:{100 * pd_:.1f}%'>{tx}</span><span class='a' style='width:{100 * pa:.1f}%'>{t2}</span></div>"
                   f"<div class='lf-leg'><span>Gana {e(x.home)}</span><span>Empate</span><span>Gana {e(x.away)}</span></div>"
                   f"<div class='lf-k'><div><b>{f'{lh:.1f}'.replace('.', ',')} – {f'{la:.1f}'.replace('.', ',')}</b><span>goles esperados</span></div>"
                   f"<div><b>{best[0]}-{best[1]}</b><span>marcador más probable ({pct(pb)})</span></div>"
                   f"<div><b>{pct(o25)}</b><span>más de 2,5 goles</span></div><div><b>{pct(btts)}</b><span>marcan las dos</span></div></div></div>")
        h2h = df[df.played & (df.date < x.date) & (((df.home == x.home) & (df.away == x.away)) | ((df.home == x.away) & (df.away == x.home)))].tail(3).iloc[::-1]
        h2 = "".join(f"<li><span>{y.date:%d/%m/%Y}</span><span class='l'>{e(y.home)} <b>{int(y.hg)}-{int(y.ag)}</b> {e(y.away)}</span></li>" for y in h2h.itertuples())
        cols = "".join(f"<div class='panel lf-tm'><h3>{img(t, 22)} {e(t)}</h3><ul class='lf-f'>{facts(t, x.date, played)}</ul>"
                       f"<h4 class='an-h'>{'Partidos anteriores' if played else 'Últimos partidos'}</h4><ul class='lf-r'>{recent(t, x.date)}</ul></div>" for t in (x.home, x.away))
        return (f"<section class='detail' id='f-{x.id}' hidden><a class='back' href='#inicio'>← Todos los partidos</a>{stad}{blk}"
                f"<div class='dgrid lf-2'>{cols}</div>"
                + (f"<div class='panel'><h3>Últimos enfrentamientos</h3><ul class='lf-r'>{h2}</ul></div>" if h2 else "") + "</section>")

    def num_jornada(g):
        """Número de jornada de un grupo de partidos: cada equipo juega una vez por jornada, así que es 1 + sus partidos de
        la temporada antes de ese; se toma el valor más repetido para que un aplazado no lo mueva (11/12/2026)."""
        from collections import Counter
        ks = [1 + int((((season.home == tm) | (season.away == tm)) & (season.date < x.date)).sum())
              for x in g.itertuples() for tm in (x.home, x.away)]
        return Counter(ks).most_common(1)[0][0] if ks else None
    nxt0, lst0 = nxt, lst      # las fichas se hacen de todos (la Portada enlaza a ellas)
    def jm(x):
        return max(1 + int((((season.home == tm) | (season.away == tm)) & (season.date < x.date)).sum()) for tm in (x.home, x.away))
    # un equipo juega una vez por jornada: el segundo partido de un equipo en la lista es un aplazado y no va en esta jornada
    if len(nxt):
        vistos, keep = set(), []
        for x in nxt.sort_values("date").itertuples():
            keep.append(not ({x.home, x.away} & vistos))
            vistos |= {x.home, x.away}
        nxt = nxt.sort_values("date")[keep]
    # «Última»: solo la jornada más reciente (los partidos del sábado de la jornada 14 no van bajo «jornada 13»)
    if len(lst):
        _j = [jm(x) for x in lst.itertuples()]
        lst = lst[[k == max(_j) for k in _j]]
    jn_nxt, jn_lst = num_jornada(nxt), num_jornada(lst)
    misma = bool(jn_nxt and jn_nxt == jn_lst)

    fichas = "".join(ficha(x, False) for x in nxt0.itertuples()) + "".join(ficha(x, True) for x in lst0.itertuples())
    cif = []
    if st:
        top_ = min(st, key=lambda x: int(next((q["displayValue"] for q in x["stats"] if q["name"] == "rank"), 99)))
        S1 = {q["name"]: q.get("displayValue") for q in top_["stats"]}
        cif.append((f"{S1.get('points')}<small>pts</small>", f"{top_['team']['displayName']}, líder"))
    if len(done):
        cif.append((str(len(done)), "partidos jugados esta temporada"))
        cif.append((f"{(done.hg.sum() + done.ag.sum()) / len(done):.1f}".replace(".", ","), "goles por partido"))
    _jn = jn_nxt or jn_lst
    st_html = vstage(f"Liga F · {(now.year if now.month >= 8 else now.year - 1)}-{(now.year + (1 if now.month >= 8 else 0)) % 100:02d}"
                     + (f" · Jornada {_jn}" if _jn else ""), "Liga <b>F</b>", cif)
    page = f"""<meta charset="utf-8"><title>Laboratorio Liga F</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700&family=Roboto+Condensed:wght@500;700&display=swap">
<style>{CSS}
/* las dos columnas de equipo, alineadas fila a fila (11/12/2026), como «Cómo llegan» de Primera */
.dgrid.lf-2 {{ grid-template-columns: repeat(2, minmax(0, 1fr)); row-gap: 0; }}
.dgrid.lf-2 > .lf-tm {{ display: grid; grid-row: span 4; grid-template-rows: subgrid; align-content: start; row-gap: 0; margin-bottom: 14px; }}
@media (max-width: 860px) {{ .dgrid.lf-2 {{ grid-template-columns: minmax(0, 1fr); }} }}
.ox .o {{ padding: 8px 4px; }}
@media (max-width: 960px) {{ .fx {{ grid-template-columns: minmax(0, 1fr) 138px minmax(0, 1fr); column-gap: 9px; }} .nm b {{ white-space: normal; text-align: center; line-height: 1.15; }} }}
a.fx.lk {{ color: inherit; text-decoration: none; cursor: pointer; }} a.fx.lk:hover {{ background: #f2f6fa; }}
.detail > .stad {{ width: 100%; }} .lf-bg {{ aspect-ratio: auto !important; min-height: 230px; }} .lf-bg .st-in {{ position: relative; inset: auto; left: 0; right: 0; padding: 18px 24px 26px; min-height: 230px; }}
.detail {{ display: grid; gap: 14px; }} .detail[hidden] {{ display: none; }}
.lf-bar {{ display: flex; height: 34px; font: 700 14px var(--display); color: #fff; }} .lf-bar span {{ display: grid; place-items: center; min-width: 38px; }}
.lf-bar .h {{ background: var(--navy); }} .lf-bar .d {{ background: #8a97a5; }} .lf-bar .a {{ background: #5fb3c9; }}
.lf-leg {{ display: flex; justify-content: space-between; font-size: 12px; color: var(--muted); margin-top: 4px; }}
.lf-k {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); margin-top: 12px; border-top: 1px solid var(--line); }}
.lf-k div {{ padding: 10px 6px; display: grid; gap: 2px; }} .lf-k b {{ font: 700 22px var(--display); color: var(--navy); }} .lf-k span {{ font-size: 12px; color: var(--muted); }}
.lf-tm h3 {{ display: flex; align-items: center; gap: 8px; }}
.lf-f {{ margin: 0 0 8px; padding-left: 18px; font-size: 14px; line-height: 1.6; }}
.lf-r {{ list-style: none; margin: 0; padding: 0; }} .lf-r li {{ display: flex; gap: 10px; align-items: center; padding: 5px 0; border-bottom: 1px solid #edf0f3; font-size: 13.5px; }}
.lf-r li > span:first-of-type {{ color: var(--muted); font-size: 12px; min-width: 40px; }}
.lf-r i {{ font-style: normal; font: 700 11px var(--display); width: 18px; height: 18px; display: grid; place-items: center; color: #fff; }}
.lf-r i.fG {{ background: var(--good); }} .lf-r i.fE {{ background: #8a97a5; }} .lf-r i.fP {{ background: var(--bad); }}
</style>
{appbar_html("f")}
<div class="wrap"><div id="inicio"><div class="view">
{st_html}
<div class="jgrid"><div class="jmain">
  {(f'<div class="sub-h"><h2>{(f"Jornada {jn_nxt}: por jugar" if misma else f"Próxima: jornada {jn_nxt}") if jn_nxt else "Próxima jornada"}</h2></div>' + rows(nxt, False)) if len(nxt) else "<p class='note'>No hay partidos programados.</p>"}
  {(f'<div class="sub-h"><h2>{(f"Jornada {jn_lst}: ya jugados" if misma else f"Última: jornada {jn_lst}") if jn_lst else "Última jornada"}</h2></div>' + rows(lst, True)) if len(lst) else ''}
  <p class="note">Las probabilidades salen de los goles que marca y encaja cada equipo en sus últimos partidos y de la ventaja de jugar en casa. Datos: ESPN.</p>
</div>
<aside class="jside"><div class="box stand" id="clasificacion"><h4>Clasificación</h4><table><thead><tr><th>#</th><th class="l">Equipo</th><th>PJ</th><th>DG</th><th>Pts</th></tr></thead>
<tbody>{trs}</tbody></table><div class="leg"><span><i class="z1"></i>Campeona</span><span><i class="z2"></i>Champions</span><span><i class="z3"></i>Descenso</span></div></div></aside></div>
</div></div>{fichas}
{site_footer("Fuentes: ESPN (calendario, resultados, clasificación y escudos). Probabilidades: cálculo propio.")}
</div>
{JORNADAS_JS}
<script>window.LAB_URL = {json.dumps(config.PANEL_URLS.get("f", ""))};</script>
<script>
(function () {{
  let y0 = 0, enFicha = false;
  document.addEventListener("click", ev => {{   // al abrir una ficha se apunta por dónde iba la lista
    if (ev.target.closest && ev.target.closest("a.fx.lk")) y0 = window.scrollY;
  }}, true);
  function route() {{
    const id = decodeURIComponent(location.hash.slice(1));
    const d = id && id.startsWith("f-") ? document.getElementById(id) : null;
    document.querySelectorAll("section.detail").forEach(x => {{ x.hidden = x !== d; }});
    document.getElementById("inicio").hidden = !!d;
    const an = !d && id ? document.getElementById(id) : null;   // ancla de la página (la clasificación desde la Portada)
    if (an) {{   // y otra vez mientras terminan de cargar las fotos y las letras, si nadie se ha movido
      an.scrollIntoView(); let tocado = false;
      ["wheel", "touchstart", "keydown", "mousedown"].forEach(t => addEventListener(t, () => {{ tocado = true; }}, {{once: true, passive: true}}));
      const otra = () => {{ if (!tocado) an.scrollIntoView(); }};
      [250, 700, 1500, 3000].forEach(ms => setTimeout(otra, ms));
      if (document.readyState !== "complete") addEventListener("load", otra, {{once: true}});
    }} else window.scrollTo(0, !d && enFicha ? y0 : 0);   // al volver de una ficha, a donde estaba
    if (d) {{   // la ficha, siempre arriba del todo: al entrar desde otra página el navegador salta él solo al ancla
      let tocado = false;
      ["wheel", "touchstart", "keydown", "mousedown"].forEach(t => addEventListener(t, () => {{ tocado = true; }}, {{once: true, passive: true}}));
      const sube = () => {{ if (!tocado && scrollY && !d.hidden) window.scrollTo(0, 0); }};
      requestAnimationFrame(sube); [60, 250, 700, 1500].forEach(ms => setTimeout(sube, ms));
      if (document.readyState !== "complete") addEventListener("load", sube, {{once: true}});
    }}
    enFicha = !!d;
  }}
  if ("scrollRestoration" in history) history.scrollRestoration = "manual";
  window.addEventListener("hashchange", route); route();
}})();
</script>"""
    OUT.parent.mkdir(parents=True, exist_ok=True)
    from . import tema
    from . import fotos
    from . import report as _rp
    page = _rp.es_texto(page, flechas=False)   # «53 %» como en Primera y Segunda (un solo formato en todo el panel)
    page = fotos.solo_usadas(page)   # Liga F no enseña fotos de estadios: sin sus créditos
    OUT.write_text(tema.aplicar(es_decimals(page)), encoding="utf-8")
    return str(OUT)
