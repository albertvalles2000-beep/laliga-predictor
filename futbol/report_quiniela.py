"""Pestaña «Quiniela»: tablero de la jornada, análisis de la quiniela del usuario e historial.
Bebe de las dos ligas (predicciones y resultados de Primera y Segunda)."""
from __future__ import annotations

import html

import pandas as pd

from . import config, quiniela
from .report import CSS, league_switch, slug

e = html.escape
pct = lambda p: "–" if p is None or p != p else f"{100 * p:.0f}%"
OUT = config.ROOT / "reports" / "quiniela" / "panel.html"


def _link(r: dict) -> str:
    name = f"{e(r['local'])} – {e(r['visitante'])}"
    url = config.PANEL_URLS.get(r.get("liga") or "")
    return f'<a href="{e(url)}#{slug(r["match_id"])}" target="_top">{name}</a>' if url and r.get("match_id") else name


def board_html(B: dict, A: dict) -> str:
    rows = []
    for i, r in enumerate(B["partidos"]):
        lg = {"1": "1ª", "2": "2ª"}.get(r.get("liga"), "–")
        real = A["real"][i] if i < len(A["real"]) else None
        if not r.get("p"):
            rows.append(f"<tr><td>{r['n']}</td><td class='l'>{e(r['local'])} – {e(r['visitante'])}</td><td colspan='5' class='l nd'>sin pronóstico</td></tr>")
            continue
        sel = set(r.get("signo", "")) if r["n"] <= 14 else set()
        cells = "".join(f"<td class='{'qs' if k in sel else ''}{' qr' if real == k else ''}'>{pct(r['p'][j])}</td>" for j, k in enumerate("1X2"))
        sg = (f"<b>{e(r['signo'])}</b>" + (" <span class='nd'>doble</span>" if r.get("tipo") == "doble" else "")) if r["n"] <= 14 else "Pleno"
        res = "" if real is None else (f"<span class='{'res-win' if real in sel else 'res-lose'}'>{real}</span>" if r["n"] <= 14 else real)
        rows.append(f"<tr><td>{r['n']}</td><td class='l'><span class='chip small'>{lg}</span> {_link(r)}</td>{cells}<td class='l'>{sg}</td><td>{res}</td></tr>")
    al = B["aciertos"].get("al_menos", {})
    tiles = "".join(f"<div class='stat'><span class='v'>{pct(al.get(k))}</span><span class='l'>{k} o más aciertos</span></div>"
                    for k in sorted(al, reverse=True)[:4])
    ours = A.get("nuestra")
    res_line = (f"<p class='an-p'>Con los resultados: <b>{ours['aciertos']} de {ours['jugados']}</b> aciertos en los partidos ya jugados"
                f"{'' if ours['jugados'] == 14 else ' (faltan partidos por jugar)'}.</p>") if ours and A["jugados"] else ""
    pl = B.get("pleno")
    pleno = (f"<p class='an-p'><b>Pleno al 15</b>: " + " · ".join(f"{e(c)} {pct(p)}" for c, p in pl)
             + (f" · resultado: <b>{e(A['pleno_real'])}</b>" if A.get("pleno_real") else "") + "</p>") if pl else ""
    return f"""<p class='note'>{B['dobles']} dobles · {B['apuestas']} apuestas · aciertos esperados {B['aciertos']['esperados']:.1f} de {B['aciertos']['n']}
{(' · <a href="' + e(B['fuente']) + '" target="_blank" rel="noopener">lista oficial</a>') if B.get('fuente') else ''}</p>
<div class="tbl-wrap"><table class="qtab"><thead><tr><th>#</th><th class="l">Partido</th><th>1</th><th>X</th><th>2</th><th class="l">Propuesta</th><th>Real</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>{res_line}
<div class="stat-row mini">{tiles}</div>{pleno}
<p class="note">Probabilidades de los análisis de Primera y Segunda (toca un partido para ver su ficha). En verde, los signos propuestos;
subrayado, el resultado. Los dobles van donde más sube la probabilidad de acertar los 14. Acertar 14 es muy improbable incluso con
dobles: tómalo como orientación, no como garantía.</p>"""


def ticket_html(B: dict, A: dict, T: dict | None) -> str:
    if not T:
        return ("<p class='note'>Aún no tengo tu quiniela de esta jornada. Mándamela en el chat (foto del boleto o los 14 signos "
                "y el Pleno) y aparecerá aquí analizada: probabilidad de cada signo según los análisis, aciertos esperados, y "
                "después de la jornada, en qué partidos estuviste cerca.</p>")
    out = []
    for k, col in enumerate(A["mias"], 1):
        rows = "".join(
            f"<tr><td>{x['n']}</td><td class='l'>{_link(B['partidos'][x['n'] - 1])}</td><td><b>{e(x['signo'])}</b></td>"
            f"<td>{pct(x['p'])}{' <span class=nd>contra el análisis</span>' if x['contra'] else ''}</td>"
            f"<td>{'' if x['real'] is None else x['real']}</td>"
            f"<td>{'' if x['hit'] is None else ('<span class=res-win>✓</span>' if x['hit'] else '<span class=res-lose>✗</span>')}</td></tr>"
            for x in col["filas"])
        ev = ", ".join(f"{x['n']} ({e(B['partidos'][x['n'] - 1]['local'])}: salió {x['real']} con {pct(x['p_real'])})" for x in col["evitables"])
        su = ", ".join(f"{x['n']} ({x['real']} con {pct(x['p_real'])})" for x in col["sorpresas"])
        p14_txt = f" (probabilidad de 14: {pct(col['p14'])})" if col.get("p14") is not None else ""
        summary = (f"<p class='an-p'><b>{col['aciertos']} aciertos de {col['jugados']}</b> partidos jugados · antes de la jornada esperábamos "
                   f"{col['esperados']:.1f} con esta columna{p14_txt}.</p>")
        if A["jugados"]:
            summary += (f"<p class='an-p'>Fallos evitables (el resultado tenía un 40 % o más y no lo cubriste): {ev or 'ninguno'}.</p>"
                        f"<p class='an-p'>Sorpresas (el resultado tenía menos de un 20 %): {su or 'ninguna'}.</p>")
            ours = A.get("nuestra")
            if ours:
                summary += f"<p class='an-p'>La propuesta del análisis ({B['dobles']} dobles) llevaba {ours['aciertos']} aciertos.</p>"
        out.append(f"""<div class="panel"><h3>Columna {k} · {col['apuestas']} apuesta{'s' if col['apuestas'] != 1 else ''}</h3>{summary}
<div class="tbl-wrap"><table><thead><tr><th>#</th><th class="l">Partido</th><th>Tu signo</th><th>Prob.</th><th>Real</th><th></th></tr></thead><tbody>{rows}</tbody></table></div></div>""")
    if T.get("pleno"):
        out.append(f"<p class='an-p'>Tu Pleno al 15: <b>{e(T['pleno'])}</b>{(' · resultado ' + e(A['pleno_real'])) if A.get('pleno_real') else ''}.</p>")
    return "".join(out)


def upcoming_html() -> str:
    """Mientras no haya lista oficial: próximos partidos de Primera y Segunda con su 1X2 y el signo sugerido."""
    from .report import quiniela_sign
    today = pd.Timestamp.today().normalize()
    out = []
    for liga, name in (("1", "Primera"), ("2", "Segunda")):
        P = quiniela._league_probs(liga)
        if P.empty:
            continue
        P["date"] = pd.to_datetime(P["date"])
        P = P[(P.date >= today) & (P.played == 0)].sort_values(["date", "time"]).head(12)
        rows = []
        for _, r in P.iterrows():
            ps = [float(r["1"]), float(r["X"]), float(r["2"])]
            t = sum(ps)
            ps = [x / t for x in ps]
            sg, sp = quiniela_sign(*ps)
            link = _link({"local": r.home, "visitante": r.away, "liga": liga, "match_id": r.match_id})
            rows.append(f"<tr><td class='l'>{r.date:%d/%m}</td><td class='l'>{link}</td>" + "".join(f"<td>{pct(x)}</td>" for x in ps)
                        + f"<td class='l'><b>{sg}</b> <span class='nd'>{pct(sp)}</span></td></tr>")
        if rows:
            out.append(f"<h4 class='an-h'>{name}</h4><div class='tbl-wrap'><table><thead><tr><th class='l'>Día</th><th class='l'>Partido</th>"
                       f"<th>1</th><th>X</th><th>2</th><th class='l'>Signo sugerido</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>")
    if not out:
        return ""
    return ("<section><div class='sec-head'><h2>Próximos partidos</h2><p>Hasta que se cargue la lista oficial, los próximos partidos de las "
            "dos ligas con su 1X2 y un signo sugerido (fijo si el favorito pasa del 50 %, si no doble).</p></div>" + "".join(out) + "</section>")


QJS = (config.ROOT / "futbol" / "quiniela_view.js").read_text(encoding="utf-8")


def form_html(B: dict, A: dict, fecha: str) -> str:
    """Formulario para marcar tu quiniela (análisis inmediato en la página) + datos del tablero."""
    import json as _json
    rows = []
    for i, r in enumerate(B["partidos"]):
        url = config.PANEL_URLS.get(r.get("liga") or "")
        rows.append({"n": r["n"], "local": r["local"], "visitante": r["visitante"], "p": r.get("p"),
                     "real": A["real"][i] if i < len(A["real"]) else None,
                     "link": f"{url}#{slug(r['match_id'])}" if url and r.get("match_id") else None})
    data = _json.dumps({"fecha": fecha, "rows": rows, "pleno_real": A.get("pleno_real")}, ensure_ascii=False).replace("<", "\\u003c")
    return f"""<div class="panel" id="q-form"><h3>Marca tu quiniela</h3>
<p class="note">Toca 1, X o 2 en cada partido (dos o tres signos = doble o triple). Bajo cada botón, la probabilidad del análisis. El análisis se actualiza al momento; «Guardar» la deja registrada para revisarla tras la jornada.</p>
<div class="tbl-wrap"><table class="qform"><thead><tr><th>#</th><th class="l">Partido</th><th>1</th><th>X</th><th>2</th><th>Real</th></tr></thead><tbody></tbody></table></div>
<p class="q-pleno an-p"></p>
<div class="gen-ctl"><button type="button" class="q-save">Guardar mi quiniela</button><span class="q-msg cb-msg" aria-live="polite"></span></div>
<div class="q-out"></div></div>
<script type="application/json" id="q-data">{data}</script>"""


def upload_html() -> str:
    return """<div class="panel" id="q-up"><h3>O súbela como foto o texto</h3>
<p class="note">Sube una foto del boleto o pega tus signos. La leo en la siguiente revisión (o pídemelo en el chat) y aparecerá aquí analizada.</p>
<label class="q-file"><input type="file" accept="image/*" id="q-photo"> Elegir foto del boleto</label>
<textarea id="q-text" rows="4" placeholder="Ej.: 1 X 2 1X 1 2 X 1 1 2 X2 1 X 1 · Pleno 2-1"></textarea>
<div class="gen-ctl"><button type="button" class="q-send">Enviar texto</button><span class="q-msg cb-msg" aria-live="polite"></span></div></div>"""


def history_html(W: list[dict]) -> str:
    rows = []
    for w in W:
        A, B = w["analisis"], w["tablero"]
        mine = A["mias"][0] if A["mias"] else None
        ours = A.get("nuestra")
        rows.append(f"<tr><td class='l'>{e(w['fecha'])}</td><td>{e(str(B.get('jornada') or '–'))}</td>"
                    f"<td>{(str(mine['aciertos']) + '/' + str(mine['jugados'])) if mine and A['jugados'] else '–'}</td>"
                    f"<td>{(str(ours['aciertos']) + '/' + str(ours['jugados'])) if ours and A['jugados'] else '–'}</td>"
                    f"<td>{B['aciertos']['esperados']:.1f}</td></tr>")
    if not rows:
        return "<p class='note'>Aún no hay jornadas guardadas.</p>"
    return ("<div class='tbl-wrap'><table><thead><tr><th class='l'>Fecha</th><th>Jornada</th><th>Tu quiniela</th><th>Propuesta</th>"
            "<th>Esperados</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")


def build() -> str:
    W = quiniela.weeks()
    cur = W[0] if W else None
    if cur:
        B, A, T = cur["tablero"], cur["analisis"], cur["ticket"]
        head = f"Jornada {B.get('jornada') or '–'} · {cur['fecha']}"
        com = (f"<div class='panel'><h3>Comentario del analista</h3><p class='an-p'>{e(T['comentario'])}</p></div>" if T and T.get("comentario") else "")
        body = (f"<section><div class='sec-head'><h2>Tablero de la jornada</h2></div>{board_html(B, A)}</section>"
                f"<section><div class='sec-head'><h2>Tu quiniela</h2></div>{form_html(B, A, cur['fecha'])}{com}"
                f"{ticket_html(B, A, T) if T else ''}{upload_html()}</section>")
    else:
        head = "Sin jornada cargada"
        body = ("<section><p class='note'>La lista oficial de la jornada se carga el viernes por la mañana (tarea automática). "
                "Entonces aparecerá aquí el tablero con los 15 partidos, los 4 dobles, el Pleno al 15 y el formulario para marcar tu "
                "quiniela. Mientras, puedes subirla como foto o texto.</p>" + upload_html() + "</section>")
    page = f"""<title>Laboratorio Quiniela</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans+Condensed:wght@500;600;700&family=IBM+Plex+Sans:wght@400;500;600&display=swap">
<style>{CSS}
.qform td {{ padding: 6px 8px; }}
.qb {{ font: 600 15px var(--mono); width: 52px; min-height: 44px; border-radius: var(--r); border: 1px solid var(--line); background: var(--surface);
  color: var(--fg); cursor: pointer; display: grid; place-items: center; line-height: 1.1; }}
.qb small {{ font: 400 10px var(--mono); color: var(--muted); }}
.qb[aria-pressed="true"] {{ background: var(--accent); border-color: var(--accent); color: var(--accent-ink); }}
.qb[aria-pressed="true"] small {{ color: var(--accent-ink); }}
.q-pleno select {{ font: 600 14px var(--mono); padding: 4px 6px; border-radius: 6px; border: 1px solid var(--line); background: var(--surface); color: var(--fg); }}
#q-up textarea {{ width: 100%; font: 14px var(--mono); padding: 10px; border-radius: 8px; border: 1px solid var(--line); background: var(--surface); color: var(--fg); box-sizing: border-box; }}
.q-file {{ display: inline-flex; gap: 8px; align-items: center; font: 600 13px var(--body); }}
.qtab td.qr {{ text-decoration: underline; }}
@media (max-width: 600px) {{
  .qform thead {{ display: none; }}
  .qform tr {{ display: grid; grid-template-columns: 26px 1fr 1fr 1fr 34px; gap: 6px; align-items: center; padding: 8px 0; border-bottom: 1px solid var(--line); }}
  .qform td {{ border: 0; padding: 0; }}
  .qform td:nth-child(2) {{ grid-column: 2 / -1; text-align: left; }}
  .qform td:nth-child(3) {{ grid-column: 2; }}
  .qb {{ width: 100%; }}
}}
</style>
<header class="appbar">
  <div class="appbar-in">
    <span class="brand"><span class="brand-mark" aria-hidden="true"></span>Laboratorio LaLiga</span>
    <nav class="lg-switch" aria-label="Elegir competición">{league_switch("q")}</nav>
  </div>
</header>
<div class="wrap"><div id="inicio"><div class="view">
<div class="pagehead">
  <div><span class="eyebrow">Quiniela · {e(head)}</span><h1>Quiniela</h1></div>
  <div class="meta"><span>Actualizado {pd.Timestamp.now(tz="Europe/Madrid"):%d/%m %H:%M}</span></div>
  <p class="note" style="flex-basis:100%">Los 15 partidos de la jornada con las probabilidades de los análisis de Primera y Segunda, y el análisis de tu quiniela.</p>
</div>
{body}
{upcoming_html() if not cur or pd.Timestamp(cur['fecha']) < pd.Timestamp.today().normalize() else ''}
<section><div class="sec-head"><h2>Historial</h2><p>Aciertos de cada jornada (sobre los partidos jugados).</p></div>{history_html(W)}</section>
</div></div></div>
{QJS}"""
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(page, encoding="utf-8")
    return str(OUT)
