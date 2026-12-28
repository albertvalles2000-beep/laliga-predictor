"""Pestaña «Quiniela»: tablero de la jornada, análisis de la quiniela del usuario e historial.
Bebe de las dos ligas (predicciones y resultados de Primera y Segunda)."""
from __future__ import annotations

import html

import numpy as np
import pandas as pd

from . import config, crests, nombres, quiniela
from .report import CSS, league_switch, slug, appbar_html, es_decimals, site_footer, vstage

e = html.escape
pct = lambda p: "–" if p is None or p != p else f"{100 * p:.0f} %"


def _p_fina(p: float) -> str:
    """Probabilidad pequeña con el mismo redondeo que el repartidor de la página (P14 en quiniela_view.js):
    un decimal desde el 1 %, dos por debajo y «menos del 0,01 %» si no llega."""
    if p >= 0.01:
        return f"{100 * p:.1f} %".replace(".", ",")
    if p >= 0.0001:
        return f"{100 * p:.2f} %".replace(".", ",")
    return "menos del 0,01 %"
OUT = config.ROOT / "reports" / "quiniela" / "panel.html"


# nombres abreviados o en otro idioma de la fuente oficial de la quiniela, como se dicen aquí
_QN = {"Bodoglimt": "Bodø/Glimt", "Inter De Milán": "Inter", "Manch. United": "Manchester United", "Manch. City": "Manchester City",
       "B. Dortmund": "Dortmund", "Bayern M.": "Bayern", "Marseille": "Marsella", "R. Unión Sg": "Union Saint-Gilloise",
       "Sl. Bratislava": "Slovan Bratislava", "Rep. Irlanda": "Irlanda", "Repub. Checa": "Chequia", "S. Marino": "San Marino",
       "R. Zaragoza": "Zaragoza", "R. Sociedad B": "Real Sociedad B", "Lille Losc": "Lille", "Lillestroem": "Lillestrøm",
       "Lask Linz": "LASK", "Jaen": "Jaén", "Hacken": "Häcken", "Ol Lyonnes": "OL Lyonnes", "Paris SG": "PSG", "Plzen": "Viktoria Plzeň",
       "Inter Club D Escaldes": "Inter Club d'Escaldes", "SCU Torreense": "Torreense", "CSU Craiova": "Universitatea Craiova",
       "Panathinaik": "Panathinaikos", "Mjallby Aif": "Mjällby", "Mjallby": "Mjällby",
       "Nottingham": "Nottingham Forest"}


def _nq(n) -> str:
    """Nombre corto para los listados (11/12/2026): «Barça», «Atlético», «Real Madrid Femenino», «Bodø/Glimt»."""
    import re as _re
    n = _re.sub(r" (FEM|F)$", " Femenino", str(n or "").strip())
    fem = n.endswith(" Femenino")
    n = _re.sub(r" Femenino$", "", n)
    n = _re.sub(r"^(CD|Cd) ", "", n)
    n = _re.sub(r" (CF|FC)$", "", n)
    n = _QN.get(n, n)
    if fem:   # en femenino, el nombre de siempre del club, salvo los dos que se acortan en todas partes
        return {"Atlético Madrid": "Atlético", "Atlético de Madrid": "Atlético", "Barcelona": "Barça"}.get(n, n) + " Femenino"
    return nombres.corto(n)


def _link(r: dict) -> str:
    name = f"{e(_nq(r['local']))} – {e(_nq(r['visitante']))}"
    url = config.PANEL_URLS.get(r.get("liga") or "")
    return f'<a href="{e(url)}#{slug(r["match_id"])}" target="_top">{name}</a>' if url and r.get("match_id") else name


def board_html(B: dict, A: dict) -> str:
    rows = []
    for i, r in enumerate(B["partidos"]):
        lg = {"1": "1ª", "2": "2ª"}.get(r.get("liga"), "–")
        real = A["real"][i] if i < len(A["real"]) else None
        if not r.get("p"):
            rows.append(f"<tr><td>{r['n']}</td><td class='l'>{e(_nq(r['local']))} – {e(_nq(r['visitante']))}</td><td colspan='5' class='l nd'>sin pronóstico</td></tr>")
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
        return ("<p class='note'>Todavía no hay una quiniela guardada para esta jornada. Marca tus signos o sube una foto en esta página "
                "y aparecerá aquí analizada: probabilidad de cada signo, aciertos esperados y, después de la jornada, en qué "
                "partidos estuviste cerca.</p>")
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
            # sin «la propuesta del análisis llevaba N aciertos»: la Quiniela no enseña recuentos nuestros (6/12/2026)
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


PRECIO_APUESTA = 0.75   # euros por apuesta de La Quiniela
# Tope del reparto de dobles y triples. Es el máximo del método múltiple directo en las normas de La Quiniela: la tabla
# de combinaciones autorizadas (Anexo I) llega hasta 7 dobles y 5 triples, 31.104 apuestas, y no admite ninguna mayor
# (BOE-A-2009-12204, normas 20.ª y 21.ª y Anexo I; leído el 7/12/2026).
MAX_APUESTAS = 31104
QJS = (config.ROOT / "futbol" / "quiniela_view.js").read_text(encoding="utf-8")


def reparte_marca_html(B: dict, A: dict, fecha: str, n_p: int, abierta: bool, publica: bool = False, filas: list | None = None,
                       mia: dict | None = None) -> dict | None:
    """Un solo boleto (26/12/2026): los partidos se marcan en el propio boleto, con los mandos de dobles y triples arriba y abajo
    la barra fija con las apuestas y el precio. Devuelve las piezas que `_boleto_marca` monta en la jornada: `attrs` del envoltorio,
    `dentro` (lo que va en el boleto), `bajo` (probabilidades y análisis, fuera de él) y `datos` para quiniela_view.js, que pinta
    las casillas. Guarda lo mismo de siempre: misma colección y mismo formato. En la web pública (`publica`) las casillas no se
    tocan y no hay Pleno tocable ni «Guardar»; con la quiniela ya empezada no hay vista de marcar (devuelve None)."""
    import json as _json
    if publica and not abierta:
        return None
    rows = []
    # 21/12/2026: las probabilidades son las del boleto y las del análisis (la última publicada antes del inicio, `_q_jornadas`),
    # no las que se guardaron en el tablero: así no sale un porcentaje en la tabla y otro en el reparto
    pf = {x["n"]: x["p"] for x in (filas or []) if x.get("p")}
    for i, r in enumerate(B["partidos"]):
        url = config.PANEL_URLS.get(r.get("liga") or "")
        rows.append({"n": r["n"], "local": _nq(r["local"]), "visitante": _nq(r["visitante"]), "p": pf.get(r["n"]) or r.get("p"),   # solo para enseñar
                     "real": A["real"][i] if i < len(A["real"]) else None,
                     "link": f"{url}#{slug(r['match_id'])}" if url and r.get("match_id") else None})
    D = {"fecha": fecha, "rows": rows, "pleno_real": A.get("pleno_real"), "cerrada": not abierta,
         "pl": (B.get("pleno") or [None])[0]}
    if mia and not publica:
        D["mia"] = {"columnas": mia.get("columnas") or [], "pleno": mia.get("pleno") or ""}
    data = _json.dumps(D, ensure_ascii=False).replace("<", "\\u003c")
    max_t = f"{MAX_APUESTAS:,}".replace(",", ".")
    reparto = n_p >= 14
    bajo = ""
    if reparto:
        mandos = f"""<div class="qp-ctl">
<div class="stp" data-k="d"><span>Dobles</span><button type="button" data-v="-1" aria-label="Un doble menos">−</button><b>0</b><button type="button" data-v="1" aria-label="Un doble más">+</button></div>
<div class="stp" data-k="t"><span>Triples</span><button type="button" data-v="-1" aria-label="Un triple menos">−</button><b>0</b><button type="button" data-v="1" aria-label="Un triple más">+</button></div></div>
<p class="qp-max note" hidden>No se puede pasar de {max_t} apuestas.</p>"""
        bajo = """<div class="qp-sum"></div>
<p class="qp-alt an-p" hidden></p>
<details class="qp-why"><summary>Cómo se reparten</summary>
<p>Cada partido se cubre con un signo (fijo), con dos (doble) o con los tres (triple). Con los dobles y triples que elijas, la página busca
el reparto que más probabilidad da de acertar los 14, probando todas las combinaciones.</p>
<ul><li><b>El doble</b> va donde el segundo signo pesa más frente al primero. Un 1 al 45 % con la X al 32 % sube mucho con el doble;
un 1 al 80 % apenas gana nada.</li>
<li><b>El triple</b> va al partido más abierto, aquel en el que el signo que dejaría fuera un doble todavía tiene bastante probabilidad.</li>
<li><b>El precio</b>: cada doble multiplica las apuestas por 2 y cada triple por 3. Un triple cuesta lo que un doble y medio, así que solo
compensa si hay partidos muy igualados. Si por el mismo dinero rinde más otro reparto, la página lo avisa.</li></ul>
<p>Las probabilidades son las de los análisis de Primera y Segunda. Acertar los 14 sigue siendo difícil con cualquier reparto.</p></details>"""
        attrs = (f' data-d="{B.get("dobles", 4)}" data-t="{B.get("triples", 0)}" data-precio="{PRECIO_APUESTA}" data-max="{MAX_APUESTAS}"')
    else:
        # semana sin Liga (Navidad, selecciones): ningún partido es nuestro y «analizamos 0 de los 14» quedaba mal
        mandos = ("<p class='note'>Esta semana la quiniela es de competiciones que no seguimos, así que va sin porcentajes.</p>" if not n_p else
                  f"<p class='note'>Esta semana analizamos {n_p} de los 14 partidos; el resto son de competiciones que no seguimos, así que "
                  f"no podemos decirte dónde rinden más los dobles.</p>")
        attrs = f' data-precio="{PRECIO_APUESTA}"'
    frases = ["<span class='qm-r'>Los signos salen marcados según el reparto.</span>"] if reparto else []
    if not publica:
        frases.append(f"Toca una casilla para {'cambiarla' if reparto else 'marcarla'} o desliza el dedo para un doble o un triple.")
    linea = f'<p class="qm-n">{" ".join(frases)}</p>' if frases else ""
    botones = ("" if publica else
               '<div class="qp-btn"><button type="button" class="q-undo" disabled>Deshacer</button><button type="button" class="q-save">Guardar</button></div>'
               '<span class="q-msg cb-msg" aria-live="polite"></span>')
    # en la web pública sin reparto no hay nada marcado: la barra no diría nada
    barra = ("" if publica and not reparto else
             f'<div class="qp-bar"><div><span class="qp-ap"></span><small class="qp-fa"></small><span class="q-caro" hidden>Quita algún doble o triple</span></div>'
             f'<b class="qp-eu"></b>{botones}</div>')
    if not publica:
        bajo += '<div class="q-out"></div>'
    return {"attrs": attrs, "dentro": f'{linea}{mandos}\n<div class="qp-list"></div>{barra}', "bajo": bajo,
            "datos": f'<script type="application/json" id="q-data">{data}</script>'}


def _boleto_marca(m: dict, arriba: str, impreso: str | None = None, mia: bool = False) -> str:
    """El boleto único. `arriba`: cabecera y cuenta atrás; `impreso`: con la quiniela empezada o jugada, el boleto con resultados,
    que se ve primero y un botón cambia por la vista de marcar (nunca las dos listas a la vez)."""
    cerrada = impreso is not None
    oculto = " hidden" if cerrada else ""
    cuerpo = (f"<div class='qimp'>{impreso}</div><div class='qm' hidden>{m['dentro']}</div>"
              f"<button type='button' class='qp-cambia'>{'Cambiar' if mia else 'Apuntar'} mi quiniela</button>") if cerrada else f"<div class='qm'>{m['dentro']}</div>"
    return (f"<div id='q-rm' class='q-un'{m['attrs']}><div class='ticket{'' if cerrada else ' marcando'}'>{arriba}{cuerpo}</div>"
            f"<div class='q-bajo'{oculto}>{m['bajo']}</div>{m['datos']}</div>")


def upload_html() -> str:
    return f"""<div class="panel" id="q-up" data-trigger="{config.QUINIELA_TRIGGER}">
<p class="note">Sube una foto de tu quiniela o pega tus signos. La leemos en unas horas y aparece en la jornada, en la columna «Tú». Aquí abajo ves lo que has subido y si ya está leído.</p>
<div class="q-ups" aria-live="polite"></div>
<div class="gen-ctl q-actions"><label class="q-file"><input type="file" accept="image/*" id="q-photo"> Subir foto</label>
<button type="button" class="q-read pp-btn" hidden>Leer mi quiniela ahora</button></div>
<textarea id="q-text" rows="3" placeholder="O pega tus signos. Ej.: 1 X 2 1X 1 2 X 1 1 2 X2 1 X 1 · Pleno 2-1"></textarea>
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


def _q_jornadas() -> list[dict]:
    """Jornadas de la quiniela: lista oficial (con resultados) + nuestro tablero si lo hubo + tu quiniela."""
    import json as _json
    from . import quiniela_src
    off = quiniela_src.load()
    boards = {}
    for f in sorted(quiniela.DIR.glob("*.json")):
        try:
            boards[f.stem] = quiniela._board_of(_json.loads(f.read_text(encoding="utf-8")), f.stem)
        except Exception:
            pass
    mias = {f.stem: _json.loads(f.read_text(encoding="utf-8")) for f in quiniela.MIAS.glob("*.json")} if quiniela.MIAS.exists() else {}
    if _PUBLICA:   # modo web: los boletos del usuario son privados y solo salen en /interno/quiniela/
        mias = {}
    import sqlite3
    from . import crests
    known = set(crests.load())
    P = []
    for liga, path in quiniela.DBS.items():
        if not path.exists():
            continue
        with sqlite3.connect(path) as con:
            # solo lo que se dijo antes del partido: nada de las pruebas internas (kind='backtest'), que nunca se publicaron
            q = pd.read_sql("SELECT p.match_id, p.kind, p.outcome, p.value, p.created_at, m.home, m.away, m.date, m.time FROM predictions p "
                            "JOIN matches m ON m.match_id = p.match_id WHERE p.model='blend' AND p.market='1X2' AND p.kind='live' "
                            "AND m.date >= '2026-08-01'", con)
        if q.empty:
            continue
        q["liga"] = liga
        P.append(q)
    PP = pd.concat(P, ignore_index=True) if P else pd.DataFrame()
    if not PP.empty:
        PP["date"] = pd.to_datetime(PP.date)
        ko_ = PP.date + pd.to_timedelta(PP.time.fillna("12:00").astype(str).str.slice(0, 5) + ":00", errors="coerce").fillna(pd.Timedelta(hours=12))
        PP = PP[pd.to_datetime(PP.created_at, utc=True, errors="coerce").dt.tz_localize(None) < ko_].copy()
    if not PP.empty:
        PP["rank"] = (PP.kind == "live").astype(int)
        PP = PP.sort_values(["rank", "created_at"]).groupby(["match_id", "outcome"]).tail(1)
        W = PP.pivot_table(index=["match_id", "home", "away", "date"], columns="outcome", values="value", aggfunc="last").reset_index()
    # Probabilidad FINAL publicada (la de los paneles: modelo combinado con las cuotas, bajas y calibración),
    # la última emitida antes del inicio. Si no la hay, la del modelo solo (W).
    F = []
    for liga, path in quiniela.DBS.items():
        if not path.exists():
            continue
        with sqlite3.connect(path) as con:
            try:
                f_ = pd.read_sql("SELECT c.match_id, c.outcome, c.prob, c.created_at, m.home, m.away, m.date, m.time FROM catalog c "
                                 "JOIN matches m ON m.match_id = c.match_id WHERE c.market='1X2' AND c.kind='live' AND m.date >= '2026-08-01'", con)
            except Exception:
                continue
        if not f_.empty:
            F.append(f_)
    FF = pd.DataFrame()
    if F:
        FF = pd.concat(F, ignore_index=True)
        FF["date"] = pd.to_datetime(FF.date)
        ko = FF.date + pd.to_timedelta(FF.time.fillna("12:00").astype(str).str.slice(0, 5) + ":00", errors="coerce").fillna(pd.Timedelta(hours=12))
        FF = FF[pd.to_datetime(FF.created_at, utc=True, errors="coerce").dt.tz_localize(None) < ko]
        FF = FF.sort_values("created_at").groupby(["match_id", "outcome"]).tail(1)
        FF = FF.pivot_table(index=["match_id", "home", "away", "date"], columns="outcome", values="prob", aggfunc="last").reset_index()

    def find(home, away, d):
        if home not in known or away not in known:
            return None
        near_ = lambda T: T[(T.home == home) & (T.away == away) & ((T.date - pd.Timestamp(d)).abs() <= pd.Timedelta(days=5))]
        g = near_(FF) if not FF.empty else FF
        if g.empty:
            g = near_(W) if not PP.empty else g
        if g.empty:
            return None
        x = g.iloc[0]
        v = [float(x.get("H", x.get("1", float("nan")))), float(x.get("D", x.get("X", float("nan")))), float(x.get("A", x.get("2", float("nan"))))]
        t = sum(v)
        return [a / t for a in v] if t == t and t > 0 else None
    R = []
    for liga, path in quiniela.DBS.items():
        if path.exists():
            with sqlite3.connect(path) as con:
                q_ = pd.read_sql("SELECT match_id, home, away, date, time, fthg, ftag FROM matches WHERE date >= '2026-08-01'", con)
                q_["liga"] = liga
                R.append(q_)
    ALL = pd.concat(R, ignore_index=True) if R else pd.DataFrame(columns=["match_id", "home", "away", "date", "time", "fthg", "ftag", "liga"])
    ALL["date"] = pd.to_datetime(ALL.date)
    RR = ALL[ALL.fthg.notna()]

    # partidos jugados con ficha completa (predicción en vivo guardada); el resto abre la ficha del archivo
    con_ficha = set()
    for liga, path in quiniela.DBS.items():
        if path.exists():
            with sqlite3.connect(path) as con:
                try:
                    con_ficha |= set(pd.read_sql("SELECT DISTINCT match_id FROM catalog WHERE kind='live'", con).match_id)
                except Exception:
                    pass

    def href(home, away, d):
        import urllib.parse
        g = ALL[(ALL.home == home) & (ALL.away == away) & ((ALL.date - pd.Timestamp(d)).abs() <= pd.Timedelta(days=4))]
        if g.empty or not config.PANEL_URLS.get(g.iloc[0].liga):
            return ""
        x = g.iloc[0]
        if x.fthg == x.fthg and x.match_id not in con_ficha:
            return f"{config.PANEL_URLS[x.liga]}#a/{urllib.parse.quote(x.match_id)}"
        return f"{config.PANEL_URLS[x.liga]}#{slug(x.match_id)}{'-final' if x.fthg == x.fthg else ''}"

    def mid_of(home, away, d):
        g = ALL[(ALL.home == home) & (ALL.away == away) & ((ALL.date - pd.Timestamp(d)).abs() <= pd.Timedelta(days=4))]
        return (g.iloc[0].match_id, g.iloc[0].liga) if len(g) else (None, None)

    def ko_of(home, away, d):
        """Hora de inicio (hora de Madrid, ISO con zona) para la cuenta atrás."""
        import re as _re
        g = ALL[(ALL.home == home) & (ALL.away == away) & ((ALL.date - pd.Timestamp(d)).abs() <= pd.Timedelta(days=4))]
        if not len(g):
            return None
        t = str(g.iloc[0].time or "")[:5]
        if not _re.fullmatch(r"\d\d:\d\d", t):
            return None
        # la hora de los partidos viene en hora del Reino Unido (football-data), como en recap.kickoff_utc
        return pd.Timestamp(f"{g.iloc[0].date:%Y-%m-%d} {t}").tz_localize("Europe/London").tz_convert("Europe/Madrid").isoformat()

    def live(home, away, d):
        g = RR[(RR.home == home) & (RR.away == away) & ((RR.date - pd.Timestamp(d)).abs() <= pd.Timedelta(days=4))]
        return [int(g.iloc[0].fthg), int(g.iloc[0].ftag)] if len(g) else None

    def aplazado(home, away, d):
        """Partido de liga aplazado que se jugó más tarde (el mismo cruce solo se da una vez por temporada)."""
        g = RR[(RR.home == home) & (RR.away == away) & (RR.date > pd.Timestamp(d)) & (RR.date <= pd.Timestamp(d) + pd.Timedelta(days=150))]
        return [int(g.iloc[0].fthg), int(g.iloc[0].ftag)] if len(g) else None

    def pendiente(home, away, d):
        g = ALL[(ALL.home == home) & (ALL.away == away) & ALL.fthg.isna() & (ALL.date > pd.Timestamp(d) + pd.Timedelta(days=1))
                & (ALL.date <= pd.Timestamp(d) + pd.Timedelta(days=150))]
        return len(g) > 0
    near = lambda d, pool: next((k for k in sorted(pool) if 0 <= (pd.Timestamp(d) - pd.Timestamp(k)).days <= 4), None)
    out = []
    dates = sorted(set(off) | set(k for k in boards if not near(k, off) and not any(0 <= (pd.Timestamp(o) - pd.Timestamp(k)).days <= 4 for o in off)))
    # cada quiniela del usuario va a UNA jornada: la de su misma fecha o, si no hay, la más cercana (máx. 4 días)
    asign = {}
    for k in mias:
        if k in dates:
            asign[k] = k
        else:
            cerca = sorted(dates, key=lambda x: abs((pd.Timestamp(x) - pd.Timestamp(k)).days))
            if cerca and abs((pd.Timestamp(cerca[0]) - pd.Timestamp(k)).days) <= 4:
                asign[k] = cerca[0]
    for d in dates:
        j = off.get(d)
        bk = d if d in boards else next((k for k in boards if 0 <= (pd.Timestamp(d) - pd.Timestamp(k)).days <= 4), None)
        B = boards.get(bk)
        # jornada ya jugada sin tablero guardado antes: no hubo pronóstico nuestro y no se calcula ahora (no se inventa)
        sin_previa = B is None and pd.Timestamp(d).normalize() < pd.Timestamp.today().normalize()
        rows = []
        src = j["partidos"] if j else [{"n": r["n"], "local": r["local"], "visitante": r["visitante"], "goles": None, "final": False} for r in B["partidos"]]
        for x in src:
            br = next((r for r in (B or {}).get("partidos", []) if r["local"] == x["local"] and r["visitante"] == x["visitante"]), None)
            if br is None and B and bk == d:     # la lista oficial a veces cambia la forma de un nombre: mismo número, mismo partido
                br = next((r for r in B.get("partidos", []) if r.get("n") == x.get("n")), None)
            # el signo es el del tablero (lo que propusimos); la probabilidad, la última de antes del inicio, la misma que la ficha
            pr = find(x["local"], x["visitante"], d) if not sin_previa else None
            if not pr:
                pr = (br or {}).get("p")
            if not pr and not sin_previa and x["n"] <= 15:   # Copa u otro partido fuera de la Liga
                try:
                    pr = quiniela.copa_prob(x["local"], x["visitante"], d, quiniela.noche_europea(src))["p"]
                except Exception:
                    pr = None
            signo = (br or {}).get("signo") if br else None
            if not signo and pr and x["n"] <= 14:
                k = sorted(range(3), key=lambda i: -pr[i])
                signo = "1X2"[k[0]] if pr[k[0]] >= 0.5 else "".join(sorted("1X2"[i] for i in k[:2]))
            g = x.get("goles")
            de_bd = False
            if not x.get("final"):
                gb = live(x["local"], x["visitante"], d)   # resultado final ya cargado en nuestra base (LaLiga)
                if not gb:
                    gb = aplazado(x["local"], x["visitante"], d)
                if gb:
                    x, g, de_bd = {**x, "goles": gb}, gb, True
                elif pendiente(x["local"], x["visitante"], d):
                    x, g = {**x, "goles": None}, None   # aplazado y aún sin jugar: no hay resultado
            real = None if not g or g[0] is None else ("1" if g[0] > g[1] else ("X" if g[0] == g[1] else "2"))
            # la fuente oficial a veces deja «final» sin marcar: con marcador y la jornada de hace 3 días o más, está terminado
            # (o, si sabemos la hora, pasadas tres horas del inicio; sin hora, Copa o Europa, a los dos días)
            ko_ = ko_of(x["local"], x["visitante"], d)
            dias = (pd.Timestamp.now().normalize() - pd.Timestamp(d)).days
            viejo = (dias >= 3 or (ko_ is None and dias >= 2)
                     or (ko_ is not None and pd.Timestamp.now(tz="Europe/Madrid") > pd.Timestamp(ko_) + pd.Timedelta(hours=3)))
            fin = (bool(x.get("final")) or de_bd or (viejo and real is not None)) if j else real is not None
            mid_, liga_ = mid_of(x["local"], x["visitante"], d)
            rows.append({**x, "p": pr, "signo": signo, "real": real, "final": fin, "mid": mid_, "liga": liga_,
                         "href": href(x["local"], x["visitante"], d), "ko": ko_,
                         "tab": {"p": br.get("p"), "signo": br.get("signo")} if br else {}})
        mk = next((k for k, v in asign.items() if v == d), None)
        res_ = None
        if B is not None:
            A_ = B.get("aciertos") or {}
            res_ = {"apuestas": B.get("apuestas"), "dobles": B.get("dobles"), "esperados": A_.get("esperados"), "n": A_.get("n"),
                    "al_menos": A_.get("al_menos") or {}, "pleno": (B.get("pleno") or [None])[0]}
        out.append({"fecha": d, "filas": rows, "mia": mias.get(mk), "con_tablero": B is not None, "resumen": res_})
    return out


def _lectura_partido(liga: str | None, mid: str | None) -> dict | None:
    """Nota de la lectura del partido (motor) y veredicto de la crónica del post partido."""
    import json as _json
    import sqlite3
    if not liga or not mid:
        return None
    out = {}
    path = quiniela.DBS.get(liga)
    if path and path.exists():
        try:
            with sqlite3.connect(path) as con:
                ev = pd.read_sql("SELECT punto, real, ok, version FROM lectura_eval WHERE match_id=? AND tipo<>'_sin_lectura'", con, params=(mid,))
            if not ev.empty:
                ev = ev[ev.version == ev.version.max()]
                out["ok"], out["n"] = int(ev.ok.sum()), len(ev)
                out["fallados"] = [p for p, o in zip(ev.punto, ev.ok) if not o]
        except Exception:
            pass
    croot = config.ROOT / "data" / ("segunda" if liga == "2" else "") / "cronicas"
    f = croot / f"{mid}.json"
    if f.exists():
        try:
            c = _json.loads(f.read_text(encoding="utf-8"))
            out["veredicto"] = c.get("veredicto")
            out["cronica"] = (c.get("cronica") or "").split("Comparación:")[-1].strip()[:260]
        except Exception:
            pass
    return out or None


def _l9(n: int, uno: str = "un") -> str:
    """Del uno al nueve, en letra, dentro de una frase (regla de los textos)."""
    return [uno, uno, "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve"][n] if 1 <= n <= 9 else str(n)


def mia_analisis(j: dict) -> str:
    """Análisis automático de la quiniela del usuario en una jornada (con los datos, sin opinión)."""
    mia = (j["mia"] or {}).get("columnas", [None])[0] if j.get("mia") else None
    if not mia:
        return ""
    filas = [r for r in j["filas"] if r["n"] <= 14]
    # 22/12/2026: el análisis mide contra lo que había delante al rellenarla (las probabilidades y los signos del tablero
    # publicado), no contra las recalculadas después; sin tablero guardado, como antes
    nota = ""
    if j.get("con_tablero"):
        if any(a and r.get("p") and any(abs(round(100 * x) - round(100 * y)) >= 1 for x, y in zip(a, r["p"]))
               for r in filas for a in [r["tab"].get("p")]):
            nota = ("<p class='qa-n'>Las cifras de aquí son las de cuando salió la Quiniela; las de la tabla, las de justo antes "
                    "de cada partido.</p>")
        filas = [{**r, "p": r["tab"].get("p"), "signo_pub": r["tab"].get("signo")} for r in filas]
    distinto = lambda r: bool(r.get("signo_pub")) and set(mia[r["n"] - 1]) != set(r["signo_pub"])
    pct_ = lambda v: f"{100 * v:.0f} %"
    nom = lambda r: f"{r['n']}. {_nq(r['local'])}–{_nq(r['visitante'])}"
    jug = [r for r in filas if r.get("final") and r.get("real")]
    ok = [r for r in jug if r["real"] in mia[r["n"] - 1]]
    esp = sum(sum(r["p"]["1X2".index(c)] for c in mia[r["n"] - 1]) for r in jug if r.get("p"))
    n_con_p = sum(1 for r in jug if r.get("p"))
    apuestas = 1
    for sgn in mia:
        apuestas *= max(1, len(sgn))
    dobles = [r for r in filas if len(mia[r["n"] - 1]) > 1]
    dob_ok = [r for r in dobles if r in ok]
    dob_salva = [r for r in dob_ok if r.get("p") and max(r["p"]) != r["p"]["1X2".index(r["real"])]]  # el doble cubrió lo que no era favorito
    contra = [r for r in filas if r.get("p") and sum(r["p"]["1X2".index(c)] for c in mia[r["n"] - 1]) < 0.30]
    fallos = [r for r in jug if r not in ok]
    sorpresa = [r for r in fallos if r.get("p") and r["p"]["1X2".index(r["real"])] < 0.20]
    evitable = [r for r in fallos if r.get("p") and r["p"]["1X2".index(r["real"])] >= 0.40]
    resto = [r for r in fallos if r not in sorpresa and r not in evitable]
    stats = (f"<div class='qa-s'><div><b>{len(ok)}<small>/{len(jug)}</small></b><span>aciertos</span></div>"
             + (f"<div><b>{str(round(esp, 1)).replace('.', ',')}</b><span>esperados según el análisis{'' if n_con_p == len(jug) else f' ({n_con_p} partidos con probabilidad)'}</span></div>" if n_con_p else "")
             + f"<div><b>{apuestas}</b><span>apuestas ({str(f'{apuestas * 0.75:.2f}').replace('.', ',')} €)</span></div>"
             + f"<div><b>{len(dob_ok)}<small>/{len(dobles)}</small></b><span>dobles o triples que cumplieron</span></div></div>")
    li = []
    if sorpresa:
        li.append("<li><b>Sorpresas</b> (el resultado tenía menos de un 20 %): " + "; ".join(
            f"{e(nom(r))}, salió {r['real']} ({pct_(r['p']['1X2'.index(r['real'])])})" for r in sorpresa) + ".</li>")
    if evitable:
        li.append("<li><b>Fallos evitables</b> (el resultado tenía un 40 % o más y no lo cubriste): " + "; ".join(
            f"{e(nom(r))}, pusiste {e(mia[r['n'] - 1])} y salió {r['real']} ({pct_(r['p']['1X2'.index(r['real'])])})" for r in evitable) + ".</li>")
    if resto:
        li.append("<li><b>Otros fallos</b>: " + "; ".join(
            f"{e(nom(r))}, pusiste {e(mia[r['n'] - 1])} y salió {r['real']}" + (f" ({pct_(r['p']['1X2'.index(r['real'])])})" if r.get("p") else "")
            for r in resto) + ".</li>")
    if contra:
        li.append("<li><b>Contra el análisis</b> (tu signo tenía menos de un 30 %): " + "; ".join(
            f"{e(nom(r))} ({e(mia[r['n'] - 1])}, {pct_(sum(r['p']['1X2'.index(c)] for c in mia[r['n'] - 1]))})"
            + (" ✓" if r in ok else (" ✗" if r in jug else "")) for r in contra) + ".</li>")
    if dob_salva:
        li.append("<li><b>Dobles que salvaron el signo</b> (salió el que no era favorito): " + "; ".join(e(nom(r)) for r in dob_salva) + ".</li>")
    pl = next((r for r in j["filas"] if r["n"] == 15), None)
    mp = (j["mia"] or {}).get("pleno")
    if pl and mp and pl.get("final") and pl.get("goles"):
        ps = lambda v: "M" if v >= 3 else str(v)
        real = f"{ps(pl['goles'][0])}-{ps(pl['goles'][1])}"
        li.append(f"<li><b>Pleno al 15</b>: pusiste {e(mp)} y salió {real} {'✓' if real == mp else '✗'}.</li>")
    # ---- tus fallos, uno a uno: ¿era bueno el planteamiento?
    fx = ""
    for r in fallos:
        sg = mia[r["n"] - 1]
        pr_real = r["p"]["1X2".index(r["real"])] if r.get("p") else None
        p_tuyo = sum(r["p"]["1X2".index(c)] for c in sg) if r.get("p") else None
        top = "1X2"[int(np.argmax(r["p"]))] if r.get("p") else None
        lec = _lectura_partido(r.get("liga"), r.get("mid"))
        # tu planteamiento
        if pr_real is not None and pr_real < 0.20:
            tu = f"Sorpresa: el {r['real']} tenía un {pct_(pr_real)}. Cubrirlo no compensaba; no cambies el criterio por esto."
            cls = "az"
        elif pr_real is not None and pr_real >= 0.40:
            tu = f"Evitable: el {r['real']} tenía un {pct_(pr_real)} y no lo cubriste" + (" (era un candidato claro a doble)." if len(sg) == 1 else ".")
            cls = "ev"
        elif top and top not in sg:
            tu = f"Te separaste del análisis: tu {e(sg)} tenía un {pct_(p_tuyo)} y el análisis prefería el {top}."
            cls = "sep"
        elif p_tuyo is not None and distinto(r):
            tu = f"Te separaste del análisis: tu {e(sg)} tenía un {pct_(p_tuyo)} y el análisis llevaba {e(r['signo_pub'])}."
            cls = "sep"
        else:
            tu = "Tu signo seguía al análisis; salió lo menos probable." if p_tuyo is not None else "Sin probabilidad de este partido."
            cls = "az"
        # sin «nuestra lectura se cumplió en N de M» ni el veredicto de la crónica: la Quiniela no enseña recuentos nuestros
        link = (f"<a href='{e(r['href'])}' target='_top'>Previa, lectura y crónica →</a>" if r.get("href") else "")
        fx += (f"<li class='qf {cls}'><b>{e(nom(r))}</b> · pusiste {e(sg)}, salió {r['real']}"
               f"{f' ({pct_(pr_real)})' if pr_real is not None else ''}<p>{tu}</p>{link}</li>")
    fallos_html = f"<h4 class='qa-h'>Tus fallos, uno a uno</h4><ul class='qfl'>{fx}</ul>" if fx else ""
    # ---- consejos para la próxima
    tips = []
    cand = [r for r in filas if r.get("p") and max(r["p"]) < 0.45 and len(mia[r["n"] - 1]) == 1]
    gast = [r for r in filas if r.get("p") and max(r["p"]) >= 0.60 and len(mia[r["n"] - 1]) > 1]
    if cand:
        tips.append("<b>Dobles</b>: los partidos sin favorito claro (el más probable por debajo del 45 %) son los mejores sitios para un doble; "
                    "esta vez dejaste a signo único " + ", ".join(f"{e(nom(r))} ({pct_(max(r['p']))})" for r in cand[:4]) + ".")
    if gast:
        tips.append("<b>Dobles poco útiles</b>: doblar un partido con un favorito del 60 % o más aporta poco; "
                    + ", ".join(f"{e(nom(r))} ({pct_(max(r['p']))})" for r in gast[:3]) + ".")
    if j.get("con_tablero"):
        sep = [r for r in jug if distinto(r)]
    else:
        sep = [r for r in jug if r.get("p") and "1X2"[int(np.argmax(r["p"]))] not in mia[r["n"] - 1]]
    if sep:
        okk = sum(1 for r in sep if r in ok)
        tips.append(f"<b>Separarte del análisis</b>: lo hiciste en {_l9(len(sep))} partido{'s' if len(sep) != 1 else ''} y acertaste {_l9(okk, 'uno')}. "
                    + ("Te salió bien esta vez; mira si fue lectura o suerte en la crónica de esos partidos." if okk * 2 >= len(sep) else
                       "Cuando te separes, que sea por un motivo concreto (bajas, once, calendario) que el análisis no tenga."))
    sorp = [r for r in fallos if r.get("p") and r["p"]["1X2".index(r["real"])] < 0.20]
    if sorp and len(sorp) == len(fallos):
        tips.append("<b>Tus fallos fueron sorpresas</b>: con el mismo criterio, a la larga esta quiniela acierta más de lo que falla. No lo cambies por una jornada.")
    if not tips:
        tips.append("Mantén el criterio: esta jornada no hay un patrón claro que corregir.")
    tips_html = "<h4 class='qa-h'>En qué fijarte la próxima</h4><ul class='qtips'>" + "".join(f"<li>{t}</li>" for t in tips) + "</ul>"
    com = (j["mia"] or {}).get("comentario")
    if com:   # fuera las frases con lo que hizo nuestra propuesta (sin recuentos nuestros en público)
        import re as _re
        com = " ".join(x for x in _re.split(r"(?<=[.!?])\s+", com) if "propuesta del análisis" not in x.lower() and "nuestra propuesta" not in x.lower())
        com = _re.sub(r"\d+-\d+", lambda m: f"<span style='white-space:nowrap'>{m.group(0)}</span>", e(com))   # un marcador no se parte entre dos líneas
    return ("<section class='qa'><h3>Análisis de tu quiniela</h3>" + nota + stats + (f"<ul>{''.join(li)}</ul>" if li else "")
            + fallos_html + tips_html
            + (f"<div class='tk-c'><b>Comentario del análisis</b><p>{com}</p></div>" if com else "") + "</section>")


# Sello propio de la pestaña (no es el logo oficial del juego): un boleto con su rejilla 1 X 2 en el trazo del logo del Laboratorio.
_Q_ICON = ('<svg class="qs-i" viewBox="0 0 22 26" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.6">'
           '<path d="M1 1h20v24H1z"/><path d="M1 7h20" stroke-dasharray="2 1.6"/></g><g fill="currentColor">'
           + "".join(f'<rect x="{3.5 + 5.5 * c}" y="{10 + 4 * r}" width="4" height="2.6" opacity="{1 if (r, c) in ((0, 0), (1, 1), (2, 0), (2, 2), (3, 2)) else .35}"/>'
                     for r in range(4) for c in range(3))
           + '<rect x="3.5" y="3" width="15" height="2"/></g></svg>')
Q_SEAL = f"<span class='qseal'>{_Q_ICON}<span><b>Quiniela</b><small>Al Segundo Palo</small></span></span>"


def jornada_actual(JJ: list[dict]) -> dict:
    """La jornada que se está jugando: la primera reciente con algún partido sin terminar (la de hoy antes que la
    del miércoles siguiente). Si todas están terminadas, la última."""
    hoy = pd.Timestamp.today().normalize()
    for j in JJ:
        if pd.Timestamp(j["fecha"]) >= hoy - pd.Timedelta(days=4) and any(
                not r.get("final") for r in j["filas"] if r["n"] <= 15):
            return j
    return JJ[-1]


def siguiente_linea(fecha: str, fechas: list[str], cerrada: bool, ultima_cerrada: str) -> str:
    """P27 (21/12/2026): bajo el selector de jornada, cuándo es la siguiente quiniela. Solo sale en la última quiniela cerrada
    (empezada o jugada). Si entre los boletos oficiales que el programa ya tiene hay uno posterior, dice su fecha; si no, avisa de
    que se publica en cuanto salga el boleto oficial. Nunca se inventa una fecha."""
    from .report import _day_label
    if not cerrada or fecha != ultima_cerrada:
        return ""
    despues = sorted(f for f in fechas if f > fecha)
    if despues:
        d = _day_label(pd.Timestamp(despues[0]))
        return f"<p class='q-sig'>La siguiente quiniela es el {e(d[:1].lower() + d[1:])}.</p>"
    d2 = _domingo_calendario(fecha)
    if d2 is not None:
        d = _day_label(d2)
        return (f"<p class='q-sig'>La siguiente, el {e(d[:1].lower() + d[1:])}, según el calendario. "
                "La publicamos en cuanto salga el boleto oficial.</p>")
    return "<p class='q-sig'>La publicamos en cuanto salga el boleto oficial.</p>"


def _domingo_calendario(fecha: str):
    """El domingo de la primera semana con jornada de liga (tres partidos o más entre Primera y Segunda) después de `fecha`."""
    import sqlite3
    cuenta: dict = {}
    for path in quiniela.DBS.values():
        if not path.exists():
            continue
        try:
            with sqlite3.connect(path) as con:
                for d, n in con.execute("SELECT date, COUNT(*) FROM matches WHERE played=0 AND date > ? GROUP BY date", (fecha,)):
                    cuenta[d] = cuenta.get(d, 0) + n
        except Exception:
            continue
    for d in sorted(cuenta):
        if cuenta[d] >= 3 or sum(v for k, v in cuenta.items() if abs((pd.Timestamp(k) - pd.Timestamp(d)).days) <= 3) >= 6:
            t = pd.Timestamp(d)
            return t + pd.Timedelta(days=6 - t.weekday())
    return None


def _cabecera_boleto(fecha: str, estado: str) -> str:
    from .report import _day_label
    return (f"<div class='tk-h'><span class='tk-logo'>{Q_SEAL}</span><span>{e(_day_label(pd.Timestamp(fecha)))}</span>"
            f"<span class='tk-st'>{e(estado)}</span></div>")


def jornadas_q_html(extra: dict | None = None) -> str:
    """Cada jornada como el boleto oficial: 15 partidos, el resultado y el signo marcado en rojo según se
    juegan; si subiste tu quiniela, tu columna al lado. `extra` (fecha → función que recibe si la quiniela está abierta, sus
    filas y tu quiniela, y devuelve las piezas de `reparte_marca_html`) hace que ese boleto se pueda marcar: sin empezar, en
    lugar del impreso; empezado o jugado, con un botón al pie."""
    from . import crests
    from .report import _day_label
    JJ = _q_jornadas()
    if not JJ:
        return "<p class='note'>Aún no hay jornadas de quiniela cargadas.</p>"
    default = jornada_actual(JJ)["fecha"]
    ahora_ = pd.Timestamp.now(tz="Europe/Madrid")

    def _cerrada(j):      # empezada o jugada: algún partido con marcador o la hora del primero ya pasada
        kos_ = [pd.Timestamp(r["ko"]) for r in j["filas"] if r.get("ko")]
        return bool(any(r.get("final") or (r.get("goles") and r["goles"][0] is not None) for r in j["filas"])
                    or (kos_ and min(kos_) <= ahora_))
    fechas = [j["fecha"] for j in JJ]
    cerr = {j["fecha"]: _cerrada(j) for j in JJ}
    ult_cerrada = max([f for f, c in cerr.items() if c], default="")
    opts = "".join(f"<option value='{j['fecha']}'{' selected' if j['fecha'] == default else ''}>{e(_day_label(pd.Timestamp(j['fecha'])))}</option>" for j in reversed(JJ))
    pl_sign = lambda v: "M" if v >= 3 else str(v)
    blocks = []
    for j in JJ:
        mia = (j["mia"] or {}).get("columnas", [None])[0] if j["mia"] else None
        rows, my_ok, jug = "", 0, 0
        for r in j["filas"]:
            pl = r["n"] == 15
            g = r.get("goles")
            done = bool(g and g[0] is not None)      # hay marcador (final o en juego)
            jug += bool(r.get("final"))
            if pl:
                hs, as_ = (pl_sign(g[0]), pl_sign(g[1])) if done else ("", "")
                boxes = ("<span class='qbx pl'><i class='qlab'>Pleno</i>" + "".join(f"<span class='bx{' on' if k == hs else ''}'>{k}</span>" for k in "012M")
                         + "<i></i>" + "".join(f"<span class='bx{' on' if k == as_ else ''}'>{k}</span>" for k in "012M") + "</span>")
            else:
                boxes = "<span class='qbx'><i class='qlab'>Signo</i>" + "".join(f"<span class='bx{' on' if r['real'] == k else ''}'{f' title={chr(39)}Salió {k}{chr(39)}' if r['real'] == k else ''}>{k}</span>" for k in "1X2") + "</span>"
            vis = r.get("visto") if not r.get("final") else None
            tit = f"En juego · marcador de las {vis}" if vis else "En juego"
            score = (f"<span class='qsc{'' if r.get('final') else ' live'}'{'' if r.get('final') else f' title=\"{tit}\"'}>{g[0]}<i>-</i>{g[1]}"
                     f"{f'<small class=\'qvis\'>a las {vis}</small>' if vis else ''}</span>"
                     if done else "<span class='qsc pend'>–</span>")
            mine = ""
            if mia:
                if not pl and r["n"] <= len(mia):
                    ms = mia[r["n"] - 1]
                    mok = (r["real"] in ms) if r["real"] and r.get("final") else None
                    my_ok += bool(mok)
                    mine = f"<span class='me{' y' if mok else (' n' if mok is False else '')}'><i class='qlab'>Tú</i><b>{e(ms)}</b></span>"
                elif pl and (j["mia"] or {}).get("pleno"):
                    mp = str(j["mia"]["pleno"])
                    pok = (mp == f"{pl_sign(g[0])}-{pl_sign(g[1])}") if done and r.get("final") else None
                    mine = f"<span class='me{' y' if pok else (' n' if pok is False else '')}'><i class='qlab'>Tú</i><b>{e(mp)}</b></span>"
                else:
                    mine = "<span class='me e'></span>"
            # nuestro pronóstico: el signo (fijo o doble) y la probabilidad de acertarlo
            pron = "<span class='pr e'></span>"
            if not pl and r.get("signo") and r.get("p"):
                pa = sum(r["p"]["1X2".index(k)] for k in r["signo"] if k in "1X2")
                # sin verde ni rojo según acierte o falle: sería un recuento nuestro a la vista (14/12/2026); el resultado ya
                # sale marcado en las casillas del signo
                pron = (f"<span class='pr' title='Nuestro pronóstico: {pa * 100:.0f} % de acertarlo'>"
                        f"<i class='qlab'>Pronóstico</i><b>{e(r['signo'])}</b><small>{pa * 100:.0f} %</small></span>")
            elif pl and (j.get("resumen") or {}).get("pleno"):
                cp, pp = j["resumen"]["pleno"]
                pron = (f"<span class='pr' title='El resultado más probable del Pleno'>"
                        f"<i class='qlab'>Pronóstico</i><b>{e(cp)}</b><small>{pp * 100:.0f} %</small></span>")
            tag_ = "a" if r.get("href") else "div"
            hr_ = f" href='{e(r['href'])}' target='_top' title='Ver la ficha del partido'" if r.get("href") else ""
            # sin escudos (18/12/2026: «Escudos en la Quiniela: quitar»)
            rows += (f"<{tag_} class='qrow{' pleno' if pl else ''}{' mine' if mia else ''}{' lk' if hr_ else ''}'{hr_}><span class='qn'>{'P15' if pl else r['n']}</span>"
                     f"<span class='qt h'><b>{e(_nq(r['local']))}</b></span>{score}"
                     f"<span class='qt a'><b>{e(_nq(r['visitante']))}</b></span>{pron}{boxes}{mine}</{tag_}>")
        state = "Jornada terminada" if jug == 15 else (f"{jug} de 15 partidos jugados" if jug else "Por jugar")
        head = _cabecera_boleto(j["fecha"], state)
        colh = (f"<div class='qrow qcols{' mine' if mia else ''}'><span></span><span class='qt h'>Local</span><span class='qsc'>Resultado</span>"
                f"<span class='qt a'>Visitante</span><span class='pr-h'>{'Pronóstico' if any(r.get('signo') and r.get('p') for r in j['filas']) else ''}</span><span class='qbx-h'>Signo</span>{'<span class=\"me-h\">Tú</span>' if mia else ''}</div>")
        kos = sorted(((r["ko"], r) for r in j["filas"] if r.get("ko")), key=lambda x: x[0])
        cuenta = ""
        if kos and jug == 0 and pd.Timestamp(kos[0][0]) > pd.Timestamp.now(tz="Europe/Madrid"):
            k0, r0 = kos[0]
            t0 = pd.Timestamp(k0)
            dia = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"][t0.weekday()]
            cuenta = (f"<div class='qcd' data-ko='{k0}'><div class='qcd-t'><b>Empieza en</b><span>Primer partido: {e(_nq(r0['local']))} – {e(_nq(r0['visitante']))}, "
                      f"{dia} {t0.day} a las {t0:%H:%M}</span></div><div class='qcd-n' aria-live='off'>"
                      + "".join(f"<div><b data-u='{u}'>–</b><span>{l}</span></div>" for u, l in (("d", "días"), ("h", "horas"), ("m", "min"), ("s", "seg")))
                      + "</div></div>")
        R_ = j.get("resumen")
        con_pron = sum(1 for r in j["filas"] if r["n"] <= 14 and r.get("signo") and r.get("p")) >= 14   # con 2 de 14 no hay resumen
        if R_ and R_.get("esperados") is not None and con_pron:   # sin signos (jornada de partidos europeos) no hay resumen
            nd, na = int(R_.get("dobles") or 0), int(R_.get("apuestas") or 1)
            cuerpo = (f"{nd} {'doble' if nd == 1 else 'dobles'}, {na} {'apuesta' if na == 1 else 'apuestas'}" if nd
                      else f"sin dobles, {na} {'apuesta' if na == 1 else 'apuestas'}")
            resumen_html = (f"<div class='tk-pr'><b>Nuestro pronóstico:</b> {cuerpo}"
                            + (f" · Pleno al 15: {e(R_['pleno'][0])}" if R_.get("pleno") else "") + "</div>")
        else:
            resumen_html = ""
        jug14 = sum(1 for r in j["filas"] if r["n"] <= 14 and r.get("final"))
        foot = (f"<div class='tk-f'>Tu quiniela: <b>{my_ok}</b> aciertos de {jug14} jugados</div>" if mia else "")

        m = extra[j["fecha"]](not cerr[j["fecha"]], j["filas"], j["mia"]) if extra and j["fecha"] in extra else None
        impreso = f"{resumen_html}{colh}{rows}{foot}"
        if not m:
            boleto = f"<div class='ticket'>{head}{cuenta}{impreso}</div>"
        else:
            boleto = _boleto_marca(m, head + cuenta, impreso if cerr[j["fecha"]] else None, bool(mia))
        sig = siguiente_linea(j["fecha"], fechas, cerr[j["fecha"]], ult_cerrada)
        blocks.append(f"""<div class="jd" data-jd="{j['fecha']}"{'' if j['fecha'] == default else ' hidden'}>
{sig}{boleto}{mia_analisis(j)}</div>""")
    nav = f"""<div class="jnav" role="group" aria-label="Elegir jornada"><button type="button" data-d="1" aria-label="Jornada anterior">‹</button>
<select id="jsel" aria-label="Jornada">{opts}</select><button type="button" data-d="-1" aria-label="Jornada siguiente">›</button></div>"""
    return nav + "".join(blocks)


def _tablero_automatico() -> None:
    """Si hay una lista oficial por jugar sin tablero, se monta (4 dobles): así cada quiniela tiene pronóstico, también
    las de entre semana y las de Copa, sin esperar a la tarea de los viernes."""
    import json as _json
    try:
        off = _json.loads((config.ROOT / "data" / "quiniela_oficial.json").read_text(encoding="utf-8"))
    except Exception:
        return
    hoy = pd.Timestamp.today().normalize()
    for fecha, j in off.items():
        if fecha.startswith("_") or pd.Timestamp(fecha) < hoy - pd.Timedelta(days=1):
            continue
        if any(p.get("goles") for p in j.get("partidos", [])):
            continue   # ya empezada: el pronóstico tiene que ser anterior
        cruces = [(p["local"], p["visitante"]) for p in j.get("partidos", [])]
        ya = quiniela.DIR / f"{fecha}.json"
        if ya.exists():
            # si la lista oficial ha cambiado desde que se montó (se guardó con cruces provisionales), se rehace; solo
            # antes del día de la jornada, para no tocar un pronóstico con partidos ya empezados
            try:
                viejo = [(p["local"], p["visitante"]) for p in _json.loads(ya.read_text(encoding="utf-8"))["spec"]["partidos"]]
            except Exception:
                viejo = cruces
            if viejo == cruces or pd.Timestamp(fecha) <= hoy:
                continue
        spec = {"fecha": fecha, "jornada": j.get("jornada"), "fuente": j.get("fuente"),
                "partidos": [{"local": p["local"], "visitante": p["visitante"]} for p in j.get("partidos", [])]}
        if len(spec["partidos"]) == 15:
            quiniela.save(spec, 4)


# Modo web (LAB_WEB=1, ver futbol/web.py): la pública va sin los boletos del usuario («Tú», su análisis y sus aciertos), sin
# «Marca tu quiniela» y sin «Sube tu quiniela»; la completa, con el almacén propio, va a reports/quiniela/interno/.
_PUBLICA = False
OUT_INTERNO = OUT.parent / "interno" / "panel.html"


def build() -> str:
    from . import quiniela_src
    quiniela_src.fetch(verbose=False)
    _tablero_automatico()
    if not config.WEB:
        return _pagina(OUT)
    global _PUBLICA
    try:
        _PUBLICA = True
        _pagina(OUT, publica=True)
    finally:
        _PUBLICA = False
    _pagina(OUT_INTERNO, interno=True)
    return str(OUT)


def _pagina(out, publica: bool = False, interno: bool = False) -> str:
    from .report import JORNADAS_JS
    W = quiniela.weeks()
    cur = W[0] if W else None
    extra = None
    if cur and pd.Timestamp(cur["fecha"]) >= pd.Timestamp.today().normalize() - pd.Timedelta(days=1):
        B, A = cur["tablero"], cur["analisis"]
        # sin probabilidad de los 14 partidos (jornada con ligas que no seguimos) no hay probabilidad de acertar los 14
        n_p = sum(1 for r in B.get("partidos", []) if r.get("n", 99) <= 14 and r.get("p"))
        extra = {cur["fecha"]: lambda abierta, filas=None, mia=None: reparte_marca_html(B, A, cur["fecha"], n_p, abierta, publica, filas, mia)}
    jhtml = jornadas_q_html(extra)
    suelto = ""      # sin jornada en el boleto para esa fecha, el boleto que se marca va suelto debajo
    if extra and f'data-jd="{cur["fecha"]}"' not in jhtml:
        m = extra[cur["fecha"]](True, None, None if publica else cur.get("ticket"))
        suelto = f"<section>{_boleto_marca(m, _cabecera_boleto(cur['fecha'], 'Por jugar'))}</section>"
    body = (f"<section id='jornadas'>{jhtml}</section>{suelto}"
            + ("" if publica else f"<section><div class='sec-head'><h2>Sube tu quiniela</h2></div>{upload_html()}</section>"))
    page = f"""<meta charset="utf-8"><title>Quiniela · Al Segundo Palo</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Roboto+Condensed:wght@500;700&display=swap">
<style>{CSS}
.qb {{ width: 52px; min-height: 46px; border: 0; background: none; padding: 3px 4px; margin: 0; cursor: pointer; display: grid; justify-items: center; align-content: center; gap: 1px; color: var(--fg); }}
.qb i {{ display: grid; place-items: center; width: 100%; height: 38px; box-sizing: border-box; border: 1.5px solid #d50f25; background: #fff; color: #d50f25; font: 400 18px/1 var(--titular); font-style: normal;
  transition: background-color .12s, color .12s, transform .16s cubic-bezier(.23,1,.32,1); }}
.qb small {{ font: 600 11px/1.2 var(--body); color: var(--muted); font-variant-numeric: tabular-nums; }}
button.qb:active i {{ transform: scale(.93); }}
.qb[aria-pressed="true"] i, .qb.ro.on i {{ background: #d50f25; color: #fff; }} .qb.ro {{ cursor: default; }}
.qb:focus-visible {{ outline: 2px solid #12263a; outline-offset: 0; }}
#q-up textarea {{ width: 100%; font: 14px var(--body); padding: 10px; border-radius: 8px; border: 1px solid var(--line); background: var(--surface); color: var(--fg); box-sizing: border-box; }}
.q-file {{ display: inline-flex; gap: 8px; align-items: center; font: 600 13px var(--body); }}
/* 14/12/2026: botones y selectores con el estilo de la página, no los del navegador */
#q-up .gen-ctl button, .q-file {{ font: 700 13.5px var(--body) !important; letter-spacing: .02em; padding: 10px 18px !important;
  min-height: 44px; border-radius: 0 !important; border: 0 !important; background: #d50f25 !important; color: #fff !important; cursor: pointer; text-transform: uppercase;
  box-shadow: inset 0 -3px 0 rgba(0,0,0,.22) !important; transition: background-color .15s; }}   /* rectos como el resto de la web, en su rojo (repaso del 18/12/2026) */
#q-up .gen-ctl button:hover, .q-file:hover {{ background: #b00c1f !important; }}
.q-file input[type=file] {{ position: absolute; width: 1px; height: 1px; opacity: 0; overflow: hidden; }}
.q-file:focus-within {{ outline: 2px solid #12263a; outline-offset: 2px; }}
/* selector de jornada: rojo y blanco, recto, con la flecha en rojo (19/12/2026) */
.jnav select#jsel {{ appearance: none; -webkit-appearance: none; border-radius: 0; border: 1px solid #d5dde5; height: 40px; min-height: 40px; margin: 0 -1px; padding: 0 30px 0 12px; color: var(--fg);
  background: #fff url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M0 0l5 6 5-6z' fill='%23d50f25'/%3E%3C/svg%3E") no-repeat right 11px center; cursor: pointer; }}
.jnav select#jsel:focus-visible {{ outline: 2px solid #d50f25; outline-offset: 1px; position: relative; }}
.jnav button {{ flex: none; height: 40px; min-height: 40px; border-radius: 0; }}
@media (max-width: 380px) {{ .jnav select#jsel {{ flex: 1 1 0; width: 0; min-width: 0; }} }}
#q-up textarea:focus {{ border-color: #d50f25; outline: none; box-shadow: 0 0 0 3px rgba(213,15,37,.12); }}
.q-ups {{ display: grid; gap: 8px; margin: 10px 0; }} .q-ups:empty {{ display: none; }}
.q-up1 {{ display: grid; grid-template-columns: 52px minmax(0, 1fr) auto; gap: 12px; align-items: center; padding: 8px 10px; border: 1px solid var(--line); background: var(--surface); }}
.q-up1 img, .q-up1 .q-ic {{ width: 52px; height: 52px; object-fit: cover; background: #f3f4f6; display: grid; place-items: center; font: 700 18px var(--display); color: var(--muted); }}
.q-up1 b {{ display: block; font: 700 14px var(--display); }} .q-up1 small {{ color: var(--muted); font-size: 12.5px; }}
.q-st {{ font: 700 11.5px var(--display); text-transform: uppercase; letter-spacing: .04em; padding: 4px 8px; white-space: nowrap; }}
.q-st.pend {{ background: #fff4d6; color: #8a5a00; }} .q-st.ok {{ background: #e3f4e8; color: #1b6b35; }} .q-st.err {{ background: #fde4e4; color: #a01818; }}
.q-actions {{ margin-bottom: 10px; }} .q-actions .q-file {{ padding: 8px 14px; border: 1px solid var(--navy); color: var(--navy); cursor: pointer; }}
.q-actions .q-file input {{ position: absolute; opacity: 0; width: 1px; height: 1px; }}
.qsc.live {{ color: #d50f25; }}
.qa {{ margin-top: 14px; padding: 16px 18px; background: #fff; border: 1px solid var(--line); border-top: 4px solid #d50f25; }}
.qa h3 {{ margin: 0 0 12px; font: 700 15px var(--display); text-transform: uppercase; letter-spacing: .04em; color: #a01818; }}
.qa-n {{ margin: -4px 0 12px; font-size: 13.5px; line-height: 1.5; color: var(--muted); text-align: justify; }}
.qa-s {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin-bottom: 12px; }}
.qa-s > div {{ display: grid; gap: 2px; padding: 10px 12px; background: #fbf6f6; }}
.qa-s b {{ font: 700 28px/1 var(--display); color: var(--navy); }} .qa-s b small {{ font-size: 15px; color: var(--muted); }}
.qa-s span {{ font-size: 12.5px; color: var(--muted); }}
.qa ul {{ margin: 0 0 6px; padding-left: 18px; display: grid; gap: 6px; }} .qa li {{ font-size: 14px; line-height: 1.5; }}
.qa .tk-c {{ margin-top: 10px; border-top: 0; }}
.qa-h {{ margin: 16px 0 8px; font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--navy); }}
.qfl {{ list-style: none; padding: 0 !important; display: grid; gap: 8px; }}
.qf {{ padding: 10px 12px; background: var(--surface); border-left: 4px solid #8a96a3; }} .qf.ev {{ border-left-color: var(--bad); }}
.qf.sep {{ border-left-color: #c58a00; }} .qf.az {{ border-left-color: #8a96a3; }}
.qf p {{ margin: 4px 0 0; font-size: 13.5px; }} .qf .ql {{ color: var(--muted); }} .qf a {{ display: inline-block; margin-top: 6px; font: 700 12.5px var(--display); color: var(--navy); }}
.qtips li {{ font-size: 14px; }}
.tk-c {{ padding: 12px 16px 14px; border-top: 1px dashed var(--line); background: #fffaf3; }}
.tk-c b {{ display: block; font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .05em; color: #a01818; margin-bottom: 4px; }}
.tk-c p {{ margin: 0; font-size: 14px; line-height: 1.5; }}
.q-actions .q-read {{ background: var(--navy) !important; color: #fff !important; border-color: var(--navy) !important; }}
.q-actions .q-read:disabled {{ opacity: .6; }}
.qtab td.qr {{ font-weight: 700; box-shadow: inset 0 -2px 0 #d50f25; }}
.qsum {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); background: var(--surface); border: 1px solid var(--line); border-top: 4px solid var(--navy); margin-bottom: 10px; }}
.qsum div {{ padding: 10px 14px; display: grid; }} .qsum div + div {{ border-left: 1px solid var(--line); }}
.qsum b {{ font: 700 30px/1 var(--display); color: var(--navy); }} .qsum b small {{ font-size: 16px; color: var(--muted); }}
.qsum span {{ font: 700 11.5px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--muted); }}
.qtab2 td, .qtab2 th {{ padding: 7px 8px; }} .qtab2 th {{ text-align: center; }} .qtab2 th.l {{ text-align: left; }}
.qtab2 .qn {{ font: 700 14px var(--display); color: var(--navy); width: 38px; text-align: center; }}
.qtab2 .qt {{ text-align: left; white-space: nowrap; }} .qtab2 .qt span {{ margin-left: 6px; font-weight: 500; }} .qtab2 .qt .cr {{ vertical-align: -4px; }}
.qtab2 .qc {{ width: 62px; text-align: center; font: 500 13px var(--display); color: var(--muted); border-left: 1px solid var(--line); }}
.qtab2 .qc span {{ display: block; font-size: 10px; color: var(--muted); }}
.qtab2 .qc.sel {{ background: #e6eef8; color: var(--navy); font-weight: 700; }}
.qtab2 .qc.real {{ box-shadow: inset 0 -3px 0 var(--navy); color: var(--fg); }}
.qtab2 .qr {{ text-align: center; white-space: nowrap; font: 500 13px var(--display); }} .qtab2 .qr b {{ margin-left: 6px; font-size: 15px; color: var(--navy); }}
.qtab2 .qh {{ margin-left: 6px; font-weight: 700; }} .qtab2 .qh.y {{ color: var(--good); }} .qtab2 .qh.n {{ color: var(--bad); }}
.qtab2 .qm {{ text-align: center; font: 700 14px var(--display); }} .qtab2 .qm.y {{ color: var(--good); }} .qtab2 .qm.n {{ color: var(--bad); text-decoration: line-through; }}
.qtab2 tr.pleno td {{ border-top: 2px solid var(--navy); }}
.jh .jnav {{ margin-left: auto; }}
.qcd {{ display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px 18px; padding: 12px 18px; background: #fff5f6; border-bottom: 1px solid #f3d3d7; }}
.qcd-t {{ display: grid; gap: 2px; min-width: 0; }} .qcd-t b {{ font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .06em; color: #a01818; }}
.qcd-t span {{ font-size: 14px; }}
.qcd-n {{ display: flex; gap: 6px; }} .qcd-n div {{ display: grid; justify-items: center; min-width: 54px; padding: 6px 4px 5px; background: #d50f25; color: #fff; }}
.qcd-n b {{ font: 700 24px/1 var(--display); font-variant-numeric: tabular-nums; }} .qcd-n span {{ font: 700 10px var(--display); text-transform: uppercase; letter-spacing: .06em; opacity: .85; }}
.q-sig {{ margin: 10px 0 0; font: 500 14px var(--body); color: var(--muted); }}
.qp-ctl {{ display: flex; flex-wrap: wrap; gap: 12px 22px; align-items: center; padding: 12px 14px; border-bottom: 1px solid #f0d3d8; }}
.stp {{ display: inline-flex; align-items: center; gap: 8px; }} .stp > span {{ font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }}
.stp button {{ width: 44px; height: 44px; border: 1.5px solid #d50f25; background: #fff; color: #d50f25; font: 700 20px/1 var(--display); cursor: pointer; }}
.stp button:disabled {{ opacity: .35; cursor: default; }} .stp b {{ min-width: 30px; text-align: center; font: 700 26px/1 var(--display); color: var(--navy); }}
.qm > .note {{ margin: 0; padding: 9px 14px; border-bottom: 1px solid #f0d3d8; }}
.qm-n {{ margin: 0; padding: 9px 14px; font-size: 14px; line-height: 1.45; text-align: justify; border-bottom: 1px solid #f0d3d8; }}
.q-bajo {{ margin-top: 14px; }}
.qp-sum {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 1px; background: var(--line); border: 1px solid var(--line); margin-bottom: 10px; }}
.qp-sum:empty {{ display: none; }}
.qp-sum div {{ padding: 10px 14px; display: grid; background: var(--surface); }}
.qp-sum b {{ font: 700 26px/1.1 var(--display); color: var(--navy); }} .qp-sum span {{ font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .04em; color: var(--muted); }}
.qp-alt {{ padding: 8px 12px; background: #fff8e6; border-left: 4px solid #c58a00; }}
.qp-why summary {{ cursor: pointer; font: 700 13px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--navy); }}
.qp-why p, .qp-why li {{ font-size: 14px; line-height: 1.55; }} .qp-why ul {{ padding-left: 18px; display: grid; gap: 6px; }}
/* un solo boleto (26/12/2026): se marca en el propio boleto, con la barra del precio fija abajo mientras se ven los partidos */
.qp-list {{ display: grid; grid-template-columns: minmax(0, 1fr); }}
.qp-r {{ display: flex; flex-wrap: wrap; align-items: center; column-gap: 8px; padding: 3px 10px 3px 14px; border-bottom: 1px solid #f0d3d8; }}
.qp-r:nth-child(4n+1) {{ border-bottom: 2px solid #d50f25; }}
.qp-r .qn {{ flex: 0 0 26px; text-align: left; }}
.qp-r .pt {{ flex: 1 1 0; min-width: 0; font: 600 15px/1.25 var(--body); overflow-wrap: break-word; text-align: left; }}
.qp-r .pt small {{ display: block; font: 500 12px/1.35 var(--body); color: var(--muted); margin-top: 2px; }}
.qp-r .why {{ flex: 1 1 100%; min-width: 0; box-sizing: border-box; padding: 0 0 4px 34px; font: 500 12px/1.35 var(--body); color: var(--muted); text-align: justify; }}
.qp-r .why:empty {{ display: none; }}
.qp-bx {{ display: flex; align-items: center; touch-action: pan-y; -webkit-user-select: none; user-select: none; }}
.qp-bx .qres {{ width: 24px; text-align: center; font: 700 15px var(--display); }}
.qp-r.pleno {{ padding-top: 8px; padding-bottom: 8px; border-bottom: 0; background: #fdf3f4; row-gap: 4px; }}
.qp-pl {{ flex: 1 1 100%; display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 4px 28px; }}
.qp-pll {{ display: flex; align-items: center; justify-content: flex-end; flex: 1 1 260px; max-width: 420px; }}
.qp-pll > span {{ flex: 1 1 0; min-width: 0; padding-right: 8px; text-align: right; font: 600 13px/1.25 var(--body); }}
@media (min-width: 900px) {{ .qp-r {{ flex-wrap: nowrap; min-height: 62px; }} .qp-r .pt {{ flex: 0 0 34%; }} .qp-r .why {{ order: 1; flex: 1 1 0; padding: 0 12px 0 0; font-size: 13px; }} .qp-r .qp-bx {{ order: 2; margin-left: auto; }}
  .qp-r.pleno .pt {{ flex: 1 1 0; }} .qp-r.pleno .qp-pl {{ order: 2; flex: 0 0 auto; flex-wrap: nowrap; }} .qp-r.pleno .qp-pll {{ flex: 0 0 auto; max-width: none; }} .qp-r.pleno .qp-bx {{ display: grid; grid-template-columns: repeat(4, 52px); flex: none; }} .qp-r.pleno .qp-pll > span:first-child {{ flex: 0 1 auto; max-width: 130px; }} }}
.qp-why + .q-out:not(:empty) {{ margin-top: 14px; }}
.qp-bar {{ position: sticky; bottom: 0; z-index: 20; display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 6px 14px; align-items: center; padding: 10px 14px; background: #12263a; color: #fff; }}
.qp-ap {{ display: block; font: 700 16px/1.3 var(--display); }} .qp-fa {{ display: block; font: 600 14px/1.3 var(--display); color: #b9c9d9; }}
.qp-eu {{ font: 400 clamp(34px, 8vw, 50px)/1 var(--titular); color: #f0b23e; font-variant-numeric: tabular-nums; white-space: nowrap; }}
.qp-btn {{ grid-column: 1 / -1; display: flex; gap: 10px; }}
.qp-btn button, .qp-cambia {{ min-height: 44px; border: 0; border-radius: 0; font: 700 14px var(--body); text-transform: uppercase; letter-spacing: .05em; cursor: pointer; }}
.qp-btn button {{ flex: 1; }} .q-undo {{ background: #fff; color: #12263a; }} .q-undo:disabled {{ background: #b9c9d9; cursor: default; }}
.q-save {{ background: #d50f25; color: #fff; }} .q-save:hover {{ background: #b00c1f; }}
.qp-btn button:focus-visible {{ outline: 2px solid #f0b23e; outline-offset: 2px; }}
.qp-bar .q-msg {{ grid-column: 1 / -1; margin: 0; color: #fff; }} .qp-bar .q-msg:empty {{ display: none; }}
.qp-cambia {{ display: block; width: 100%; background: #d50f25; color: #fff; }} .qp-cambia:hover {{ background: #b00c1f; }}
.qp-cambia:focus-visible {{ outline: 2px solid #12263a; outline-offset: 2px; }}
.q-un button {{ scroll-margin-block: 80px 160px; }}
@media (max-width: 600px) {{ .qp-r {{ padding-left: 10px; padding-right: 6px; column-gap: 6px; }} .qp-r .qn {{ flex-basis: 22px; }} .qp-r .pt {{ font-size: 14px; }} .qp-r .why {{ padding-left: 28px; }}
  .qb {{ width: 44px; padding-inline: 3px; }} .qp-bx .qres {{ width: 18px; }} .qcd-n div {{ min-width: 46px; }} .qcd-n b {{ font-size: 20px; }} }}
@media (max-width: 380px) {{ .qp-r {{ padding-left: 8px; padding-right: 4px; column-gap: 4px; }} .qp-r .qn {{ flex-basis: 19px; }} .qp-r .pt {{ font-size: 13px; }} .qp-r .why {{ padding-left: 23px; }} .qb {{ width: 42px; padding-inline: 2px; }} }}
@media (prefers-reduced-motion: reduce) {{ .qb i {{ transition: none; }} }}
.ticket {{ --lae: #d50f25; background: var(--surface); border: 1px solid var(--line); border-top: 0; max-width: 900px; margin-top: 12px; }}
.ticket.marcando {{ border: 2px solid var(--lae); scroll-margin-top: 70px; }}
.tk-h {{ display: grid; grid-template-columns: auto 1fr auto; gap: 14px; align-items: center; padding: 12px 18px; background: var(--lae); color: #fff; font: 700 14px var(--display); text-transform: uppercase; letter-spacing: .05em; }}
.tk-logo {{ padding-right: 14px; border-right: 1px solid rgba(255,255,255,.4); }}
.qseal {{ display: inline-flex; align-items: center; gap: 9px; text-transform: none; letter-spacing: 0; }}
.qseal .qs-i {{ width: 22px; height: 26px; flex: none; }}
.qseal > span {{ display: grid; line-height: 1; }} .qseal b {{ font: 700 21px/1 var(--display); text-transform: uppercase; letter-spacing: .03em; }}
.qseal small {{ font: 500 11px/1.2 var(--display); text-transform: uppercase; letter-spacing: .12em; opacity: .85; margin-top: 2px; }}
.tk-st {{ background: #fff; color: var(--lae); padding: 3px 9px; font-size: 12px; }}
.qrow {{ display: grid; grid-template-columns: 40px minmax(0, 1fr) 70px minmax(0, 1fr) 176px; gap: 12px; align-items: center; padding: 9px 18px; border-bottom: 1px solid #edf0f3; }}
.qrow.lk {{ text-decoration: none; color: inherit; }} .qrow.lk:hover {{ background: #f6f8fb; }} .qrow.lk:hover .qt b {{ background: rgba(213,15,37,.07); box-shadow: 0 0 0 3px rgba(213,15,37,.07); border-radius: 3px; }}
.qrow {{ grid-template-columns: 40px minmax(0, 1fr) 70px minmax(0, 1fr) 64px 176px; }}
.qrow.mine {{ grid-template-columns: 40px minmax(0, 1fr) 70px minmax(0, 1fr) 64px 176px 44px; }}
.pr {{ display: grid; justify-items: center; line-height: 1.05; }} .pr b {{ font: 700 16px var(--display); color: var(--navy); }}
.pr small {{ font-size: 11px; color: var(--muted); }}
.pr-h {{ text-align: center; }} .qlab {{ display: none; }}
.tk-pr {{ padding: 9px 18px; font-size: 14px; background: #fdf3f4; border-bottom: 1px solid var(--line); color: var(--fg); }} .tk-pr b {{ color: #a01818; }}
.qrow.qcols {{ padding: 7px 18px; border-bottom: 2px solid var(--navy); font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }}
.qrow.qcols .qsc {{ font: inherit; color: inherit; }} .qbx-h, .me-h {{ text-align: center; }}
.qrow.pleno {{ border-top: 2px solid var(--lae); border-bottom: 0; background: #fdf3f4; }}
.qn {{ font: 700 15px var(--display); color: var(--lae); text-align: center; }}
.qt {{ display: flex; align-items: center; gap: 9px; min-width: 0; }} .qt.h {{ justify-content: flex-end; text-align: right; }}
.qt b {{ font: 500 15px var(--body); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.qsc {{ font: 700 20px var(--display); color: var(--navy); text-align: center; white-space: nowrap; }} .qsc i {{ font-style: normal; padding: 0 4px; color: var(--muted); }}
.qsc.pend {{ color: var(--line-2); }}
.qsc .qvis {{ display: block; font: 500 10px/1.2 var(--display); letter-spacing: .02em; color: var(--muted); margin-top: 2px; }}
.qbx {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 5px; }}
.qbx.pl {{ grid-template-columns: repeat(4, 1fr) 6px repeat(4, 1fr); gap: 2px; }}
.bx {{ border: 1.5px solid var(--lae); height: 32px; display: grid; place-items: center; color: var(--lae); font: 700 15px var(--display); background: #fff; }}
.qbx.pl .bx {{ height: 28px; font-size: 12px; }}
.bx.on {{ background: var(--lae); color: #fff; }}
/* el boleto impreso (quiniela empezada o jugada) no son botones: ni cursor de mano ni efecto al pasar */
.qbx, .qbx .bx {{ cursor: default; transition: none; -webkit-user-select: none; user-select: none; }}
.q-caro {{ display: block; font: 700 13px var(--display); color: #f0b23e; margin-top: 2px; }}
.me b {{ display: block; font: 700 15px var(--display); text-align: center; padding: 4px 0; border: 1.5px solid var(--line-2); color: var(--fg); }}
.me.y b {{ border-color: var(--good); color: var(--good); }} .me.n b {{ color: var(--muted); text-decoration: line-through; }}
.tk-f {{ padding: 10px 18px; font-size: 14px; border-top: 1px solid var(--line); }}
@media (max-width: 700px) {{ .tk-h {{ grid-template-columns: 1fr auto; }} .tk-logo {{ border-right: 0; padding-right: 0; }} .tk-h > span:nth-child(2) {{ grid-column: 1 / -1; grid-row: 2; }}
  .qrow, .qrow.mine {{ grid-template-columns: 28px minmax(0, 1fr) 52px minmax(0, 1fr); gap: 6px 8px; padding: 9px 10px; }}
  .qlab {{ display: block; font: 700 10.5px var(--display); font-style: normal; text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }}
  .pr {{ grid-column: 2 / -1; justify-self: center; display: flex; gap: 6px; align-items: baseline; }} .pr.e, .me.e {{ display: none; }}
  .qt {{ gap: 6px; }} .qt b {{ font-size: 13.5px; line-height: 1.15; white-space: normal; overflow: visible; overflow-wrap: break-word; }}
  .qt .cr {{ width: 18px; height: 18px; flex: none; }} .qsc {{ font-size: 17px; }} .qsc .qvis {{ font-size: 9px; }}
  .qbx {{ grid-column: 2 / -1; width: 100%; max-width: 240px; justify-self: center; display: flex; align-items: center; gap: 4px; }}
  .qbx .qlab {{ margin-right: 6px; }} .qbx .bx {{ flex: 1; height: 24px; border: 0; background: #f6eeef; color: #a01818; font-size: 13px; }}
  .qbx .bx.on {{ background: var(--lae); color: #fff; }} .qbx.pl .bx {{ height: 22px; font-size: 11px; }}
  .me {{ grid-column: 2 / -1; justify-self: center; display: flex; gap: 8px; align-items: center; }} .me b {{ width: 60px; }} .qrow.qcols {{ display: none; }} }}
/* x2 (18/12/2026): a lo ancho en el ordenador y una línea por partido en el móvil, con los signos a la derecha */
@media (min-width: 701px) {{ .ticket {{ max-width: none; }}
  .qrow {{ grid-template-columns: 48px minmax(0, 1fr) 96px minmax(0, 1fr) 90px 264px; }}
  .qrow.mine {{ grid-template-columns: 48px minmax(0, 1fr) 96px minmax(0, 1fr) 90px 264px 56px; }} .bx {{ height: 36px; font-size: 16px; }} }}
@media (min-width: 601px) and (max-width: 960px) {{   /* en tableta los signos se comían el sitio de los nombres (25/12/2026) */
  .qrow {{ grid-template-columns: 30px minmax(0, 1fr) 70px minmax(0, 1fr) 40px 162px; gap: 10px; }}
  .qrow.mine {{ grid-template-columns: 30px minmax(0, 1fr) 70px minmax(0, 1fr) 40px 162px 44px; gap: 8px; }} .qt b {{ font-size: 14px; }} }}
@media (max-width: 600px) {{
  .qrow, .qrow.mine {{ grid-template-columns: 18px minmax(0, 1fr) 30px minmax(0, 1fr) 36px 96px; gap: 0 5px; padding: 7px 8px 7px 6px; }}
  .qrow .qlab {{ display: none; }}
  .qn {{ font-size: 13px; }} .qt b {{ font-size: 13px; line-height: 1.15; }} .qt .cr {{ display: none; }}
  .qsc {{ font-size: 14px; }} .qsc .qvis {{ font-size: 9px; }} .qsc i {{ padding: 0 1px; }}
  .pr {{ grid-column: auto; display: grid; gap: 0; justify-items: center; }} .pr b {{ font-size: 14px; }} .pr small {{ font-size: 10px; }}
  .pr.e {{ display: grid; visibility: hidden; }}
  .qbx {{ grid-column: auto; max-width: none; width: 100%; justify-self: stretch; display: grid; grid-template-columns: repeat(3, 1fr); gap: 3px; }}
  .qbx .bx {{ height: 30px; font-size: 13px; }}
  .qrow.pleno .qbx, .qbx.pl {{ grid-column: 2 / -1; display: grid; grid-template-columns: repeat(4, 1fr) 6px repeat(4, 1fr); max-width: 260px; justify-self: end; margin-top: 6px; }}
  .me {{ grid-column: 2 / -1; justify-self: end; margin-top: 4px; }} .me.e {{ display: none; }}
  /* 21/12/2026: con tu quiniela, «Tú» es una columna más: un partido, una línea */
  .qrow.mine {{ grid-template-columns: 16px minmax(0, 1fr) 28px minmax(0, 1fr) 30px 84px 34px; gap: 0 4px; }}
  .qrow.mine .me {{ grid-column: auto; justify-self: stretch; margin-top: 0; }} .qrow.mine .me b {{ flex: 1; width: auto; min-width: 0; padding: 3px 0; font-size: 13px; }}
  .qrow.mine .me.e {{ display: block; visibility: hidden; }} .qrow.mine .qt b {{ font-size: 12.5px; }}
  .qrow.mine.pleno .me {{ grid-column: 2 / -1; justify-self: center; margin-top: 6px; display: flex; gap: 8px; }} .qrow.mine.pleno .me b {{ width: 60px; }} .qrow.mine.pleno .me.e {{ display: none; }} }}
@media (max-width: 600px) {{
  .jnav select#jsel, .jnav button {{ height: 44px; min-height: 44px; }}
}}
/* colores oficiales de la Quiniela: rojo sobre blanco, sin el azul del resto del panel (11/12/2026) */
html:root {{ --accent: #c8102e; --accent-ink: #fff; }}
/* la cabecera roja subía 32 px cuando el contenido solo deja 22 px: la barra fija le comía el borde de arriba (22/12/2026) */
.vst.vst-q {{ margin-top: -22px; }}
@media (max-width: 600px) {{ .vst.vst-q .vst-in {{ padding-top: 18px; }} }}
.view > section > .sec-head h2, section > .sec-head h2 {{ font-family: var(--titular) !important; font-weight: 400 !important; letter-spacing: .02em; text-transform: uppercase; }}
.view > section > .sec-head h2::before {{ background: #d50f25 !important; }}
td.l a, .qtab a, .qtab2 a, .qp-r .pt a {{ color: inherit; text-decoration: none; border-radius: 3px; transition: background-color .15s, box-shadow .15s; }}
td.l a:hover, .qtab a:hover, .qtab2 a:hover, .qp-r .pt a:hover {{ background: rgba(213,15,37,.07); box-shadow: 0 0 0 3px rgba(213,15,37,.07); }}
</style>
{appbar_html("q")}
<div class="wrap" id="contenido" role="main" tabindex="-1"><div id="inicio"><div class="view">
{vstage("Quiniela · 14 partidos y el Pleno al 15", "La <b>quiniela</b>", cls="vst-q")}
{body}
{site_footer("Fuentes: combinacionganadora.com (partidos y resultados oficiales de la quiniela) y los análisis de Primera y Segunda de Al Segundo Palo. "
             "La quiniela es un juego de Loterías y Apuestas del Estado.")}
</div></div></div>
{JORNADAS_JS}{QJS if not interno else QJS.replace('startsWith("/_blob/")', 'startsWith("/api/quiniela/subidas/")')}"""
    out.parent.mkdir(parents=True, exist_ok=True)
    from . import tema
    from . import fotos
    page = fotos.solo_usadas(page)   # sin fotos de estadios en la Quiniela: sin sus créditos
    page = tema.aplicar(crests.with_crests(es_decimals(page)), oficial=True)   # la Quiniela, con sus colores: rojo sobre blanco
    if interno:
        from . import web as _web
        page = _web.con_shim(page.replace("<title>Quiniela · Al Segundo Palo</title>", "<title>Interno Quiniela</title>", 1), "q")
    from . import diferido
    out.write_text(diferido.sube_estilos(page), encoding="utf-8")   # los estilos, arriba (28/12/2026)
    return str(out)
