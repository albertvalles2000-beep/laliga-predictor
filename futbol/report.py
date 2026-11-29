"""Genera un panel HTML autocontenido con predicciones, rendimiento y aprendizaje."""
from __future__ import annotations

import html
import json

import numpy as np
import pandas as pd

from . import config, db, engine, evaluate

DAYS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
MONTHS = ["", "ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
MARKET_NAMES = {"1X2": "Resultado 1X2", "OU25": "Más/menos 2,5 goles", "BTTS": "Ambos marcan",
                "OU15": "Más/menos 1,5", "OU35": "Más/menos 3,5", "CORNERS95": "Córners ±9,5",
                "CARDS45": "Tarjetas ±4,5"}
MODEL_NAMES = {"blend": "Modelo final", "dc": "Dixon-Coles", "ml": "Machine learning", "mercado": "Mercado (cuotas)"}

e = html.escape


def pct(x, d=0):
    return "–" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{100 * x:.{d}f}%"


def fdate(d: pd.Timestamp) -> str:
    return f"{DAYS[d.weekday()]} {d.day} {MONTHS[d.month]}"


CSS = """
/* Layout: columna única de lectura; tarjetas de partido en rejilla que pasa a 1 columna en móvil */
:root {
  --bg: #f3f6f5; --surface: #ffffff; --fg: #13201c; --muted: #5b6a65; --line: #dbe3e0;
  --home: #0f6e66; --draw: #9aa3a0; --away: #c4561d; --accent: #0f6e66; --good: #1f7a4d; --bad: #b4382f;
  --display: "Barlow Condensed", "Arial Narrow", sans-serif;
  --body: "Inter", system-ui, -apple-system, "Segoe UI", sans-serif;
  --mono: "JetBrains Mono", ui-monospace, "SFMono-Regular", Menlo, monospace;
}
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --bg: #0d1412; --surface: #141e1b; --fg: #e4ebe8; --muted: #94a39d; --line: #24312d;
  --home: #3bb8a8; --draw: #6c7774; --away: #ee8a4f; --accent: #3bb8a8; --good: #4cc38a; --bad: #ef6b60;
  color-scheme: dark; } }
:root[data-theme="dark"] {
  --bg: #0d1412; --surface: #141e1b; --fg: #e4ebe8; --muted: #94a39d; --line: #24312d;
  --home: #3bb8a8; --draw: #6c7774; --away: #ee8a4f; --accent: #3bb8a8; --good: #4cc38a; --bad: #ef6b60;
  color-scheme: dark; }
* { box-sizing: border-box; }
body { background: var(--bg); color: var(--fg); font-family: var(--body); font-size: 15px; line-height: 1.5; }
.wrap { max-width: 1120px; margin: 0 auto; padding-block: 32px 64px;
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px));
  display: grid; gap: 48px; }
header { display: grid; gap: 10px; }
.eyebrow { font-family: var(--mono); font-size: 12px; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); }
h1 { font-family: var(--display); font-weight: 700; font-size: clamp(36px, 6vw, 56px); line-height: 1; margin: 0;
  letter-spacing: .01em; text-wrap: balance; }
h2 { font-family: var(--display); font-weight: 600; font-size: 28px; margin: 0; letter-spacing: .01em; }
.lede { color: var(--muted); max-width: 68ch; margin: 0; }
.chips { display: flex; flex-wrap: wrap; gap: 8px; }
.chip { font-family: var(--mono); font-size: 12px; padding: 4px 10px; border-radius: 999px; border: 1px solid var(--line);
  background: var(--surface); }
.chip.warn { border-color: var(--away); color: var(--away); }
section { display: grid; gap: 16px; min-width: 0; }
.sec-head { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 8px; }
.sec-head p { margin: 0; color: var(--muted); font-size: 14px; max-width: 70ch; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px; }
.match { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 16px; display: grid; gap: 12px; min-width: 0; }
.mhead { display: flex; justify-content: space-between; font-family: var(--mono); font-size: 12px; color: var(--muted); }
.teams { display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 8px; }
.teams .t { font-family: var(--display); font-size: 22px; font-weight: 600; line-height: 1.1; }
.teams .t.away { text-align: right; }
.xg { font-family: var(--mono); font-size: 13px; color: var(--muted); text-align: center; white-space: nowrap; }
.bar { display: flex; height: 30px; border-radius: 6px; overflow: hidden; font-family: var(--mono); font-size: 12px; font-weight: 600; }
.bar span { display: flex; align-items: center; justify-content: center; color: #fff; min-width: 0; overflow: hidden; white-space: nowrap; }
.bar .h { background: var(--home); } .bar .d { background: var(--draw); } .bar .a { background: var(--away); }
.kv { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; }
.kv div { display: grid; gap: 2px; }
.kv dt { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .05em; }
.kv dd { margin: 0; font-family: var(--mono); font-size: 14px; font-variant-numeric: tabular-nums; }
.scores { font-size: 13px; color: var(--muted); }
.scores b { font-family: var(--mono); color: var(--fg); font-weight: 600; }
.tbl-wrap { overflow-x: auto; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; }
table { border-collapse: collapse; width: 100%; font-size: 14px; }
th, td { padding: 9px 12px; text-align: right; border-bottom: 1px solid var(--line); white-space: nowrap; }
th:first-child, td:first-child, th.l, td.l { text-align: left; }
th { font-size: 11px; text-transform: uppercase; letter-spacing: .06em; color: var(--muted); font-weight: 600; }
td { font-family: var(--mono); font-variant-numeric: tabular-nums; }
td.l, td:first-child { font-family: var(--body); }
tr:last-child td { border-bottom: 0; }
.best { color: var(--good); font-weight: 700; }
.two { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 14px; }
.panel { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 16px; display: grid; gap: 10px; min-width: 0; }
.panel h3 { margin: 0; font-size: 15px; }
.panel p { margin: 0; color: var(--muted); font-size: 13px; }
svg text { fill: var(--muted); font-family: var(--mono); font-size: 11px; }
.meter { height: 8px; background: var(--line); border-radius: 4px; overflow: hidden; }
.meter i { display: block; height: 100%; background: var(--accent); }
.wrow { display: grid; grid-template-columns: 150px 1fr 90px; gap: 10px; align-items: center; font-size: 13px; }
.wrow span:last-child { font-family: var(--mono); text-align: right; }
.prob { display: inline-block; min-width: 52px; }
.cellbar { position: relative; }
.cellbar i { position: absolute; left: 0; top: 20%; bottom: 20%; background: var(--accent); opacity: .18; border-radius: 3px; }
footer { color: var(--muted); font-size: 13px; display: grid; gap: 6px; max-width: 75ch; }
@media (max-width: 480px) { .kv { grid-template-columns: repeat(2, 1fr); } .wrow { grid-template-columns: 110px 1fr 70px; } }
"""


def match_cards(res) -> str:
    rows, target = res["rows"], res["target"]
    piv = rows[rows.model == "blend"].pivot_table(index="match_id", columns=["market", "outcome"], values="value")
    cards = []
    for r in target.sort_values(["date", "time", "home"], na_position="last").itertuples():
        p = piv.loc[r.match_id]
        g = lambda m, o: float(p.get((m, o), np.nan))
        h, d, a = g("1X2", "H"), g("1X2", "D"), g("1X2", "A")
        scores = sorted([(o, v) for (m, o), v in p.items() if m == "SCORE" and v == v], key=lambda x: -x[1])[:3]
        corners = f"{g('EXP', 'corners'):.1f}" if ("EXP", "corners") in p else "–"
        cards_ = f"{g('EXP', 'cards'):.1f}" if ("EXP", "cards") in p else "–"
        when = fdate(r.date) + (f" · {r.time}" if isinstance(r.time, str) and r.time else "")
        cards.append(f"""
<article class="match">
  <div class="mhead"><span>{e(when)}</span><span>Jornada {int(r.matchday)}</span></div>
  <div class="teams"><span class="t">{e(r.home)}</span>
    <span class="xg">{g('EXP', 'home_goals'):.2f} – {g('EXP', 'away_goals'):.2f}<br>goles esp.</span>
    <span class="t away">{e(r.away)}</span></div>
  <div class="bar" role="img" aria-label="Local {pct(h)}, empate {pct(d)}, visitante {pct(a)}">
    <span class="h" style="width:{100 * h:.1f}%">1 · {pct(h)}</span>
    <span class="d" style="width:{100 * d:.1f}%">X · {pct(d)}</span>
    <span class="a" style="width:{100 * a:.1f}%">2 · {pct(a)}</span></div>
  <dl class="kv">
    <div><dt>+2,5 goles</dt><dd>{pct(g('OU25', 'over'))}</dd></div>
    <div><dt>Ambos marcan</dt><dd>{pct(g('BTTS', 'yes'))}</dd></div>
    <div><dt>Córners</dt><dd>{corners}</dd></div>
    <div><dt>Tarjetas</dt><dd>{cards_}</dd></div>
  </dl>
  <div class="scores">Marcadores más probables: {", ".join(f"<b>{s}</b> {pct(v)}" for s, v in scores)}</div>
</article>""")
    return "\n".join(cards)


def perf_table(sc: pd.DataFrame) -> str:
    if sc.empty:
        return "<p>Aún no hay predicciones evaluadas. Ejecuta <code>python -m futbol backtest</code>.</p>"
    out = ["<div class='tbl-wrap'><table><thead><tr><th class='l'>Mercado</th><th class='l'>Modelo</th>"
           "<th>Partidos</th><th>Log-loss</th><th>Brier</th><th>RPS</th><th>Acierto favorito</th></tr></thead><tbody>"]
    for market in [m for m in MARKET_NAMES if m in set(sc.market)]:
        g = sc[sc.market == market].sort_values("log_loss")
        best = g.log_loss.min()
        for i, r in enumerate(g.itertuples()):
            cls = " class='best'" if r.log_loss == best else ""
            rps = f"{r.rps:.4f}" if hasattr(r, "rps") and r.rps == r.rps else "–"
            out.append(f"<tr><td class='l'>{e(MARKET_NAMES[market]) if i == 0 else ''}</td>"
                       f"<td class='l'>{e(MODEL_NAMES.get(r.model, r.model))}</td><td>{r.n}</td>"
                       f"<td{cls}>{r.log_loss:.4f}</td><td>{r.brier:.4f}</td><td>{rps}</td><td>{pct(r.acierto, 1)}</td></tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def calibration_svg(cal: pd.DataFrame) -> str:
    W, H, P = 360, 300, 40
    sx = lambda v: P + v * (W - P - 12)
    sy = lambda v: H - P - v * (H - P - 12)
    parts = [f"<svg viewBox='0 0 {W} {H}' width='100%' role='img' aria-label='Gráfico de calibración'>"]
    for t in (0, .25, .5, .75, 1):
        parts.append(f"<line x1='{sx(0)}' x2='{sx(1)}' y1='{sy(t)}' y2='{sy(t)}' stroke='var(--line)' fill='none'/>")
        parts.append(f"<text x='{P - 6}' y='{sy(t) + 4}' text-anchor='end'>{int(t * 100)}%</text>")
        parts.append(f"<text x='{sx(t)}' y='{H - P + 16}' text-anchor='middle'>{int(t * 100)}%</text>")
    parts.append(f"<line x1='{sx(0)}' y1='{sy(0)}' x2='{sx(1)}' y2='{sy(1)}' stroke='var(--draw)' stroke-dasharray='4 4' fill='none'/>")
    c = cal[cal.n >= 15]
    pts = " ".join(f"{sx(r.pred):.1f},{sy(r.real):.1f}" for r in c.itertuples())
    parts.append(f"<polyline points='{pts}' fill='none' stroke='var(--accent)' stroke-width='2'/>")
    nmax = c.n.max() if len(c) else 1
    for r in c.itertuples():
        rad = 3 + 5 * np.sqrt(r.n / nmax)
        parts.append(f"<circle cx='{sx(r.pred):.1f}' cy='{sy(r.real):.1f}' r='{rad:.1f}' fill='var(--accent)'>"
                     f"<title>Predicho {pct(r.pred, 1)} · ocurrió {pct(r.real, 1)} · {r.n} casos</title></circle>")
    parts.append(f"<text x='{sx(.5)}' y='{H - 4}' text-anchor='middle'>probabilidad predicha</text>")
    parts.append(f"<text x='12' y='{sy(.5)}' text-anchor='middle' transform='rotate(-90 12 {sy(.5)})'>frecuencia real</text>")
    parts.append("</svg>")
    return "".join(parts)


def season_svg(bt: pd.DataFrame, matches: pd.DataFrame) -> str:
    """Log-loss 1X2 por temporada: modelo final vs mercado."""
    real = evaluate.realized(matches)
    p = bt[(bt.market == "1X2")].merge(real, on=["match_id", "market"])
    p = p[p.outcome == p.actual].merge(matches[["match_id", "season"]], on="match_id")
    p["ll"] = -np.log(np.clip(p.value, 1e-12, 1))
    t = p.groupby(["season", "model"]).ll.mean().unstack()
    if t.empty or "blend" not in t:
        return ""
    W, H, P = 640, 260, 46
    seasons = list(t.index)
    lo, hi = np.nanmin(t.values) - 0.01, np.nanmax(t.values) + 0.01
    sx = lambda i: P + i * (W - P - 20) / max(len(seasons) - 1, 1)
    sy = lambda v: H - 34 - (v - lo) / (hi - lo) * (H - 34 - 14)
    parts = [f"<svg viewBox='0 0 {W} {H}' width='100%' role='img' aria-label='Log-loss por temporada'>"]
    for v in np.linspace(lo, hi, 4):
        parts.append(f"<line x1='{P}' x2='{W - 20}' y1='{sy(v):.1f}' y2='{sy(v):.1f}' stroke='var(--line)' fill='none'/>")
        parts.append(f"<text x='{P - 6}' y='{sy(v) + 4:.1f}' text-anchor='end'>{v:.3f}</text>")
    for i, s in enumerate(seasons):
        if i % 2 == 0 or i == len(seasons) - 1:
            parts.append(f"<text x='{sx(i):.1f}' y='{H - 12}' text-anchor='middle'>{s[2:4]}/{s[5:]}</text>")
    for model, color in (("mercado", "var(--draw)"), ("blend", "var(--accent)")):
        if model not in t:
            continue
        pts = [(sx(i), sy(v)) for i, v in enumerate(t[model]) if v == v]
        parts.append(f"<polyline points='{' '.join(f'{x:.1f},{y:.1f}' for x, y in pts)}' fill='none' stroke='{color}' stroke-width='2.2'/>")
        if pts:
            parts.append(f"<circle cx='{pts[-1][0]:.1f}' cy='{pts[-1][1]:.1f}' r='4' fill='{color}'/>")
    parts.append("</svg>")
    legend = ("<p><span style='color:var(--accent)'>●</span> Modelo final &nbsp; "
              "<span style='color:var(--draw)'>●</span> Mercado de apuestas (cuotas de cierre). Más bajo es mejor.</p>")
    return "".join(parts) + legend


def weights_block(weights: dict) -> str:
    rows = []
    for m, (w, n) in weights.items():
        rows.append(f"<div class='wrow'><span>{e(MARKET_NAMES.get(m, m))}</span>"
                    f"<div class='meter' title='Peso Dixon-Coles {pct(w)}'><i style='width:{100 * w:.0f}%'></i></div>"
                    f"<span>{pct(w)} / {pct(1 - w)}</span></div>")
    return "".join(rows)


def sim_table(sim: pd.DataFrame) -> str:
    out = ["<div class='tbl-wrap'><table><thead><tr><th class='l'>Equipo</th><th>Pts</th><th>Pts esperados</th>"
           "<th>Campeón</th><th>Top 4</th><th>Top 6</th><th>Descenso</th></tr></thead><tbody>"]
    for r in sim.itertuples():
        def cell(v):
            return f"<td class='cellbar'><i style='width:{100 * v:.0f}%'></i><span class='prob'>{pct(v, 1) if v >= .001 else '–'}</span></td>"
        out.append(f"<tr><td class='l'>{e(r.equipo)}</td><td>{r.puntos_actuales}</td><td>{r.puntos_esperados:.1f}</td>"
                   f"{cell(r.campeon)}{cell(r.top4)}{cell(r.top6)}{cell(r.descenso)}</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def misses_table(mi: pd.DataFrame) -> str:
    lab = {"H": "Local", "D": "Empate", "A": "Visitante"}
    out = ["<div class='tbl-wrap'><table><thead><tr><th class='l'>Fecha</th><th class='l'>Partido</th><th>Resultado</th>"
           "<th class='l'>Ocurrió</th><th>Probabilidad que le dimos</th></tr></thead><tbody>"]
    for r in mi.itertuples():
        out.append(f"<tr><td class='l'>{r.date:%d/%m/%Y}</td><td class='l'>{e(r.home)} – {e(r.away)}</td>"
                   f"<td>{int(r.fthg)}-{int(r.ftag)}</td><td class='l'>{lab[r.actual]}</td><td>{pct(r.value, 1)}</td></tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def build_report(days_ahead: int = 10) -> str:
    res = engine.predict_upcoming(days_ahead=days_ahead, store=True)
    matches = db.load_matches()
    bt = db.load_predictions("backtest")
    mk = evaluate.market_probs(matches[matches.match_id.isin(set(bt.match_id))]) if not bt.empty else pd.DataFrame()
    allp = pd.concat([bt, mk]) if not bt.empty else bt
    sc = evaluate.score(allp, matches) if not bt.empty else pd.DataFrame()
    cal = evaluate.calibration(bt, matches) if not bt.empty else pd.DataFrame(columns=["pred", "real", "n"])
    mi = evaluate.biggest_misses(bt[bt.match_id.isin(matches[matches.season == matches.season.max()].match_id)], matches, n=8) \
        if not bt.empty else pd.DataFrame()
    sim = engine.simulate_season()
    live = db.load_predictions("live")
    live_sc = evaluate.score(live.sort_values("created_at").drop_duplicates(
        ["match_id", "model", "market", "outcome"], keep="last"), matches) if not live.empty else pd.DataFrame()
    played = matches[matches.played]
    n_seasons = matches.season.nunique()
    target = res["target"]
    md = int(target.matchday.min())
    blend1x2 = sc[(sc.market == "1X2") & (sc.model == "blend")] if not sc.empty else pd.DataFrame()
    mkt1x2 = sc[(sc.market == "1X2") & (sc.model == "mercado")] if not sc.empty else pd.DataFrame()
    summary = ""
    if len(blend1x2) and len(mkt1x2):
        b, m = blend1x2.iloc[0], mkt1x2.iloc[0]
        summary = (f"En {int(b.n)} partidos de backtest el modelo final acierta el resultado más probable el "
                   f"{pct(b.acierto, 1)} de las veces (mercado: {pct(m.acierto, 1)}), con log-loss {b.log_loss:.4f} "
                   f"frente a {m.log_loss:.4f} de las cuotas de cierre.")
    stale = (f"<span class='chip warn'>{res['stale_count']} partidos pasados sin resultado en la fuente</span>"
             if res["stale_count"] else "")
    page = f"""<title>Laboratorio LaLiga</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@600;700&family=Inter:wght@400;600&family=JetBrains+Mono:wght@400;600&display=swap">
<style>{CSS}</style>
<div class="wrap">
<header>
  <span class="eyebrow">Primera División · {e(matches.season.max())} · predicción jornada {md}</span>
  <h1>Laboratorio LaLiga</h1>
  <p class="lede">Predicciones de cada partido a partir de {len(played):,} partidos desde {e(matches.season.min())}:
  Elo, forma reciente, tiros, xG, descanso y próximo rival, cara a cara y clasificación. Dos modelos
  (Dixon-Coles y machine learning) se combinan con pesos que se reajustan según lo que acierta cada uno.</p>
  <div class="chips"><span class="chip">Resultados hasta {res['last_played']:%d/%m/%Y}</span>
  <span class="chip">{n_seasons} temporadas</span><span class="chip">Generado {pd.Timestamp.now():%d/%m/%Y %H:%M}</span>{stale}</div>
</header>

<section>
  <div class="sec-head"><h2>Próximos partidos</h2>
  <p>Barra: probabilidad de victoria local (1), empate (X) y visitante (2). Goles esperados según Dixon-Coles.</p></div>
  <div class="grid">{match_cards(res)}</div>
</section>

<section>
  <div class="sec-head"><h2>¿Cuánto acierta?</h2><p>{summary}</p></div>
  {perf_table(sc)}
  <div class="two">
    <div class="panel"><h3>Calibración del 1X2</h3><p>Cuando el modelo dice 60 %, ¿ocurre el 60 % de las veces? Los puntos deberían caer sobre la diagonal.</p>{calibration_svg(cal)}</div>
    <div class="panel"><h3>Log-loss por temporada</h3><p>Error probabilístico medio del 1X2 en cada temporada del backtest.</p>{season_svg(allp, matches) if not bt.empty else ''}</div>
  </div>
</section>

<section>
  <div class="sec-head"><h2>Lo que va aprendiendo</h2><p>Peso de Dixon-Coles frente a machine learning en cada mercado, aprendido de las últimas {config.BLEND_LOOKBACK} predicciones evaluadas.</p></div>
  <div class="panel">{weights_block(res['weights'])}</div>
  {('<div class="sec-head"><h2 style="font-size:22px">Predicciones en vivo evaluadas</h2></div>' + perf_table(live_sc)) if not live_sc.empty else ''}
  <div class="sec-head"><h2 style="font-size:22px">Mayores sorpresas de la temporada</h2><p>Resultados a los que el modelo dio menos probabilidad. Sirven para buscar qué variable falta.</p></div>
  {misses_table(mi) if len(mi) else ''}
</section>

<section>
  <div class="sec-head"><h2>Proyección de la temporada</h2><p>10.000 simulaciones del resto del calendario con Dixon-Coles.</p></div>
  {sim_table(sim)}
</section>

<footer>
  <p>Fuentes: football-data.co.uk (resultados, estadísticas, cuotas, xG) y openfootball (calendario).
  El árbitro aún no está disponible para LaLiga en estas fuentes; el modelo ya está preparado para usarlo.</p>
  <p>Las probabilidades son estimaciones. El fútbol tiene mucha varianza: incluso el mercado de apuestas falla el favorito en casi la mitad de los partidos.</p>
</footer>
</div>
"""
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path = config.REPORTS_DIR / "panel.html"
    path.write_text(page, encoding="utf-8")
    return str(path)
