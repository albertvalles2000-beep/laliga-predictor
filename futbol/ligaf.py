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


def build() -> str:
    from .report import CSS, JORNADAS_JS, _day_label, league_switch
    import html
    e = html.escape
    pct = lambda v: f"{100 * v:.0f}%"
    df = pd.read_json(DIR / "partidos.json", orient="records")
    df["date"] = pd.to_datetime(df.date, utc=True).dt.tz_convert("Europe/Madrid")
    crest = json.loads((DIR / "crests.json").read_text()) if (DIR / "crests.json").exists() else {}
    img = lambda t, s=22: (f"<img class='cr' src='{crest[t]}' width='{s}' height='{s}' alt=''>" if t in crest else "")
    now = pd.Timestamp.now(tz="Europe/Madrid")
    season = df[df.date >= pd.Timestamp("2026-08-01", tz="Europe/Madrid")]

    def form(t, before):
        g = df[df.played & ((df.home == t) | (df.away == t)) & (df.date < before)].tail(5)
        out = ""
        for x in g.itertuples():
            gf, ga = (x.hg, x.ag) if x.home == t else (x.ag, x.hg)
            r = "G" if gf > ga else ("E" if gf == ga else "P")
            out += f"<i class='f{r}'>{r}</i>"
        return f"<span class='fm'>{out}</span>"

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
                mid = "<span class='ox'>" + "".join(f"<span class='o{' on' if i == k else ''}'><small>{lab}</small>{pct(v) if v == v else ''}</span>"
                                                    for i, (lab, v) in enumerate(zip("1X2", (ph, pd_, pa)))) + "</span>"
            out += (f"<div class='fx{' done' if played else ''}'><span class='tm'>{x.date:%H:%M}</span>"
                    f"<span class='tq h'><span class='nm'><b>{e(x.home)}</b>{form(x.home, x.date)}</span>{img(x.home, 24)}</span>"
                    f"<span class='mid'>{mid}</span>"
                    f"<span class='tq a'>{img(x.away, 24)}<span class='nm'><b>{e(x.away)}</b>{form(x.away, x.date)}</span></span></div>")
        return out + ("</div>" if last else "")

    up = season[~season.played & (season.date >= now - pd.Timedelta(hours=3))]
    nxt = up[up.date < up.date.min() + pd.Timedelta(days=4)] if len(up) else up
    done = season[season.played]
    lst = done[done.date > done.date.max() - pd.Timedelta(days=4)] if len(done) else done
    st = json.loads((DIR / "clasificacion.json").read_text()) if (DIR / "clasificacion.json").exists() else []
    trs = ""
    for en in sorted(st, key=lambda x: int(next((s["displayValue"] for s in x["stats"] if s["name"] == "rank"), 99))):
        S = {s["name"]: s.get("displayValue") for s in en["stats"]}
        t = en["team"]["displayName"]
        r = int(S.get("rank", 0) or 0)
        z = "z1" if r <= 1 else ("z2" if r <= 3 else ("z3" if r >= len(st) - 1 else ""))
        trs += (f"<tr class='{z}'><td class='n'>{r}</td><td class='tn'>{img(t, 16)}<span>{e(t)}</span></td><td>{S.get('gamesPlayed')}</td>"
                f"<td>{S.get('pointDifferential')}</td><td class='p'>{S.get('points')}</td></tr>")
    page = f"""<title>Laboratorio Liga F</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700&family=Roboto+Condensed:wght@500;700&display=swap">
<style>{CSS}
.fx {{ grid-template-columns: 52px minmax(0, 1fr) 186px minmax(0, 1fr); }}
</style>
<header class="appbar"><div class="appbar-in">
  <span class="brand">Laboratorio<span>Liga F</span></span>
  <nav class="lg-switch" aria-label="Elegir competición">{league_switch("f")}</nav>
</div></header>
<div class="wrap"><div id="inicio"><div class="view">
<div class="jgrid"><div class="jmain">
  <div class="jh"><h1>Liga F</h1></div>
  {('<div class="sub-h"><h2>Próxima jornada</h2></div>' + rows(nxt, False)) if len(nxt) else "<p class='note'>No hay partidos programados.</p>"}
  {('<div class="sub-h"><h2>Última jornada</h2></div>' + rows(lst, True)) if len(lst) else ''}
  <p class="note">Probabilidades con un modelo sencillo de goles (ataque y defensa recientes de cada equipo y ventaja de jugar en casa). Datos: ESPN.</p>
</div>
<aside class="jside"><div class="box stand"><h4>Clasificación</h4><table><thead><tr><th>#</th><th class="l">Equipo</th><th>PJ</th><th>DG</th><th>Pts</th></tr></thead>
<tbody>{trs}</tbody></table><div class="leg"><span><i class="z1"></i>Campeona</span><span><i class="z2"></i>Champions</span><span><i class="z3"></i>Descenso</span></div></div></aside></div>
</div></div></div>
{JORNADAS_JS}"""
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(page, encoding="utf-8")
    return str(OUT)
