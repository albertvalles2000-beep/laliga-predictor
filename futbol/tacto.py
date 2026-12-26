"""Las piezas que se tocan (25/12/2026, bocetos aprobados): «Comparar dos equipos» (el choque de escudos, lo monta
`equipo_extra.comparador_html`), «La liga jornada a jornada» (la temporada con el dedo, `liga_html`) y el mapa de tiros en
3D (`mapa_tiros.py`).

El panel solo lleva el contenedor, los datos en JSON y un cargador mínimo (`CARGADOR`) que, cuando el bloque se acerca a la
vista, trae los scripts de `futbol/tacto/` (copiados junto al panel en `tacto/`) y los escudos grandes.

Escudos grandes: `data/escudos_alta/<ficha>.webp` (Liga F en `ligaf/`), 420 px de lado como mucho, del mismo ESPN que los de
`data/crests.json`. Se bajan una vez (`python -m futbol.tacto`); si falta alguno se usa el pequeño de siempre."""
from __future__ import annotations

import html
import io
import hashlib
import json
import re
import shutil
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

from . import config
from . import nombres as N

JS_DIR = Path(__file__).with_name("tacto")
ALTA = config.ROOT / "data" / "escudos_alta"
UA = {"User-Agent": "laliga-predictor"}
SOLO_TIROS = {"tiros.js", "escena.js", "three.min.js", "grada.jpg"}
_PEDIDAS: set = set()

e = html.escape


def _ficha(t: str) -> str:
    from .crests import tslug
    return tslug(t)


def _dir(ligaf: bool) -> Path:
    return ALTA / "ligaf" if ligaf else ALTA


def bajar(equipos, ligaf: bool = False) -> int:
    """Baja los escudos grandes que falten de `equipos`. Ante un 403 o un 429 no insiste. Devuelve cuántos ha guardado."""
    from .teams import canonical
    faltan = {t for t in equipos if not (_dir(ligaf) / f"{_ficha(t)}.webp").exists()}
    ligas = ("esp.w.1",) if ligaf else ("esp.1", "esp.2")
    clave = (ligaf, tuple(sorted(faltan)))
    if not faltan or clave in _PEDIDAS:
        return 0
    _PEDIDAS.add(clave)
    n = 0
    try:
        from PIL import Image
        pide = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30)
        for lg in ligas:
            if not faltan:
                break
            d = json.load(pide(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{lg}/teams"))
            for x in d["sports"][0]["leagues"][0]["teams"]:
                x = x["team"]
                t = x["displayName"] if ligaf else canonical(x["displayName"])
                if t not in faltan or not x.get("logos"):
                    continue
                im = Image.open(io.BytesIO(pide(x["logos"][0]["href"]).read())).convert("RGBA")
                im = im.crop(im.getbbox())
                m = max(im.size)
                z = Image.new("RGBA", (m, m))
                z.paste(im, ((m - im.width) // 2, (m - im.height) // 2))
                if m > 420:
                    z = z.resize((420, 420), Image.LANCZOS)
                _dir(ligaf).mkdir(parents=True, exist_ok=True)
                z.save(_dir(ligaf) / f"{_ficha(t)}.webp", quality=90, method=6)
                faltan.discard(t)
                n += 1
    except (OSError, urllib.error.URLError, KeyError, ValueError) as ex:
        print(f"[aviso] escudos grandes: {ex}")
    if faltan:
        print(f"[aviso] escudos grandes que faltan (se usa el pequeño): {', '.join(sorted(faltan))}")
    return n


def escudos(equipos, ligaf: bool = False) -> dict:
    """{equipo: dirección de su escudo grande, o el pequeño incrustado si no lo hay}."""
    bajar(equipos, ligaf)
    peq: dict = {}
    out = {}
    for t in equipos:
        sl = _ficha(t)
        if (_dir(ligaf) / f"{sl}.webp").exists():
            out[t] = f"tacto/{sl}.webp"
            continue
        if not peq:
            from . import crests
            peq = dict(crests.load())
            if ligaf:
                try:
                    peq.update(json.loads((config.ROOT / "data" / "ligaf" / "crests.json").read_text()))
                except (OSError, ValueError):
                    pass
        out[t] = peq.get(t, "")
    return out


def copiar(carpeta, pagina: str, ligaf: bool = False) -> None:
    """Deja en `carpeta/tacto/` los scripts y los escudos que nombra `pagina`."""
    if "data-tacto=" not in pagina:
        return
    out = Path(carpeta) / "tacto"
    out.mkdir(parents=True, exist_ok=True)
    tiros = "class='mtc' data-t=" in pagina      # el mapa de tiros en 3D, solo donde hay mapa (Primera)
    three = tiros or "data-tacto='teclas'" in pagina     # el teclado de marcadores también usa three.js (y Segunda no tiene mapa)
    for f in [*JS_DIR.glob("*.js"), *JS_DIR.glob("*.jpg")]:
        if tiros or f.name not in SOLO_TIROS or (three and f.name == "three.min.js"):
            shutil.copy2(f, out / f.name)
    for n in set(re.findall(r"tacto/([\w-]+\.webp)", pagina)):
        f = _dir(ligaf) / n
        if f.is_file():
            shutil.copy2(f, out / n)


def datos(o: dict) -> str:
    return ("<script type='application/json' class='tc-d'>"
            + json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + "</script>")


# lo único que corre al abrir el panel: trae scripts y escudos cuando el bloque está a 600 px de la vista, una vez
_V = hashlib.md5(b"".join(f.read_bytes() for f in sorted([*JS_DIR.glob("*.js"), *JS_DIR.glob("*.jpg")]))).hexdigest()[:8]   # así un cambio solo en los scripts también cambia el panel
CARGADOR = (f"<script data-v='{_V}'>" "(()=>{if(!window.LabTacto){const c={},trae=s=>c[s]||(c[s]=new Promise((si,no)=>{const x=document.createElement('script');"
            "x.src='tacto/'+s+'.js';x.onload=si;x.onerror=()=>{delete c[s];no()};document.head.appendChild(x)}));"
            "const io=new IntersectionObserver(es=>es.forEach(v=>{if(!v.isIntersecting)return;const el=v.target,k=el.dataset.tacto;io.unobserve(el);"
            "trae('comun').then(()=>trae(k)).then(()=>Tacto[k](el)).catch(()=>el.dispatchEvent(new CustomEvent('tacto-error',{bubbles:true})))}),{rootMargin:'600px'});"
            "window.LabTacto=r=>r.querySelectorAll('[data-tacto]').forEach(el=>{if(!el._tc){el._tc=1;io.observe(el)}});"
            "(window.__secIni=window.__secIni||[]).push(window.LabTacto)}window.LabTacto(document)})()</script>")


# estilos comunes: la caja azul marino del lienzo, su rótulo y sus botones
CSS_BASE = """
.tc { position: relative; overflow: hidden; background: #0a1826; color: #fff; text-align: left; -webkit-user-select: none; user-select: none; -webkit-tap-highlight-color: transparent; --w: 100%; --h: 700px; }
.tc * { box-sizing: border-box; min-width: 0; }
.tc canvas { display: block; position: absolute; inset: 0; width: 100%; height: 100%; touch-action: pan-y; }
.tc canvas:focus-visible { outline: 3px solid #f0b23e; outline-offset: -3px; }
.tc .tc-cab { position: absolute; z-index: 2; left: max(20px, calc(var(--w) * .04)); right: 20px; top: max(24px, calc(var(--h) * .045)); pointer-events: none; transition: opacity .35s, transform .5s cubic-bezier(.23,1,.32,1); }
.tc .tc-pb { position: absolute; right: max(16px, calc(var(--w) * .04)); bottom: max(20px, calc(var(--h) * .04)); display: flex; gap: 8px; z-index: 3; }
.tc button.tc-b { font: 700 16px var(--display, "Roboto Condensed", sans-serif); color: #fff; border: 0; border-radius: 0; background: rgba(10,24,38,.62); min-height: 44px; min-width: 44px; padding: 0 18px; cursor: pointer; touch-action: manipulation; transition: transform .16s cubic-bezier(.23,1,.32,1), background-color .16s; }
.tc button.tc-b:active { transform: scale(.97); } .tc button.tc-b:focus-visible { outline: 3px solid #f0b23e; outline-offset: 3px; }
@media (hover: hover) { .tc button.tc-b:hover { background: #1d3a56; } }
@media (prefers-reduced-motion: reduce) { .tc * { transition-duration: .01s !important; transition-delay: 0s !important; } }
"""

CSS_LIGA = """
.tc-l { height: min(78svh, 720px); min-height: 480px; }
@media (max-width: 640px) { .tc-l { height: calc(240px + var(--n, 20) * 30px); } }
.tc-l canvas { cursor: grab; } .tc-l canvas:active { cursor: grabbing; }
.tc-l .tc-cab { display: flex; align-items: flex-end; gap: clamp(14px, calc(var(--w) * .024), 34px); }
.tc-l .tc-nj { flex: none; font: 400 clamp(84px, min(calc(var(--w) * .12), calc(var(--h) * .19)), 190px)/.95 var(--titular, "Anton", sans-serif); color: #f0b23e; font-variant-numeric: tabular-nums; min-width: .98em; }
.tc-l .tc-nj.tc-hoy { font-size: clamp(56px, min(calc(var(--w) * .08), calc(var(--h) * .13)), 124px); }
.tc-l .tc-cab p { margin: 0 0 .6em; max-width: 30ch; font: 700 clamp(16px, calc(var(--w) * .015), 20px)/1.35 var(--display, "Roboto Condensed", sans-serif); color: #dfe8f1; text-align: left; }
.tc-l .tc-cab p b { display: block; font: 400 clamp(24px, calc(var(--w) * .026), 40px)/1.15 var(--titular, "Anton", sans-serif); color: #fff; }
.tc.tc-l .tc-pb { bottom: auto; top: max(24px, calc(var(--h) * .045)); }
@media (max-width: 640px) { .tc.tc-l .tc-pb { display: none; } .tc-l .tc-nj { font-size: 88px; } .tc-l .tc-nj.tc-hoy { font-size: 56px; } }
"""


CSS_CHOQUE = """
.tc-c { height: min(78svh, 720px); min-height: 540px; }
@media (max-width: 640px) { .tc-c { height: min(92svh, 720px); min-height: 660px; } }
.tc-c .tc-h { margin: 0; font: 400 clamp(38px, calc(var(--w) * .064), 92px)/1.04 var(--titular, "Anton", sans-serif); letter-spacing: -.005em; color: #fff; text-align: left; }
.tc-c .tc-cab p + p { margin: 8px 0 0; max-width: 36ch; font: 700 clamp(16px, calc(var(--w) * .015), 20px)/1.35 var(--display, "Roboto Condensed", sans-serif); color: #dfe8f1; text-align: left; }
.tc-c.tc-duelo .tc-cab { opacity: 0; transform: translateY(-16px); }
.tc-c .tc-no { position: absolute; left: 0; top: 0; z-index: 2; padding: 3px 12px; background: #f0b23e; color: #0a1826; font: 700 17px/1.4 var(--display, "Roboto Condensed", sans-serif); pointer-events: none; opacity: 0; white-space: nowrap; }
.tc-c .tc-du { position: absolute; inset: 0; pointer-events: none; visibility: hidden; } .tc-c.tc-ver .tc-du { visibility: visible; }
.tc-c .tc-nn { position: absolute; top: calc(var(--h) * .52 + min(var(--w) * .105, var(--h) * .2) + 14px); width: 38%; text-align: center; font: 400 clamp(24px, calc(var(--w) * .036), 56px)/1.15 var(--titular, "Anton", sans-serif); }
.tc-c .tc-nn a { pointer-events: auto; color: #fff; text-decoration: none; padding: 0 6px; display: inline-block; min-height: 44px; } .tc-c .tc-nn a:hover { background: rgba(255,255,255,.12); }
.tc-c .tc-nn a:focus-visible { outline: 3px solid #f0b23e; }
.tc-c .tc-n1 { left: 0; } .tc-c .tc-n2 { right: 0; }
.tc-c .tc-ta { position: absolute; left: 33%; right: 33%; top: 50%; translate: 0 -54%; display: grid; gap: clamp(8px, calc(var(--h) * .019), 20px); }
.tc-c .tc-f { display: grid; grid-template-columns: var(--n, max(4.2em, calc(var(--w) * .064))) 1fr 1fr var(--n, max(4.2em, calc(var(--w) * .064))); align-items: center; column-gap: 10px; opacity: 0; transform: translateY(18px); }
.tc-c.tc-ver .tc-f { opacity: 1; transform: none; transition: opacity .4s calc(.16s + var(--i) * .055s), transform .6s cubic-bezier(.23,1,.32,1) calc(.16s + var(--i) * .055s); }
.tc-c .tc-f span { grid-column: 1/-1; grid-row: 1; text-align: center; font: 700 clamp(15px, calc(var(--w) * .0115), 18px)/1.3 var(--display, "Roboto Condensed", sans-serif); color: #c9d6e4; }
.tc-c .tc-f b { white-space: nowrap; grid-row: 2; font: 400 clamp(22px, calc(var(--w) * .025), 40px)/1.15 var(--titular, "Anton", sans-serif); color: #fff; text-align: left; }
.tc-c .tc-f b:last-child { text-align: right; } .tc-c .tc-f b.tc-g { color: #f0b23e; }
.tc-c .tc-f i { grid-row: 2; height: 10px; background: #6f8aa6; transform: scaleX(0); transform-origin: 100% 50%; } .tc-c .tc-f i.tc-der { transform-origin: 0 50%; } .tc-c .tc-f i.tc-g { background: #f0b23e; }
.tc-c.tc-ver .tc-f i { transform: scaleX(var(--w)); transition: transform .9s cubic-bezier(.23,1,.32,1) calc(.3s + var(--i) * .055s); }
.tc-c .tc-uv { position: absolute; left: 20px; right: 20px; bottom: max(84px, calc(var(--h) * .105)); margin: 0; text-align: center; font: 700 clamp(15px, calc(var(--w) * .014), 19px)/1.35 var(--display, "Roboto Condensed", sans-serif); color: #dfe8f1; opacity: 0; }
.tc-c.tc-ver .tc-uv { opacity: 1; transition: opacity .5s .8s; }
.tc-c .tc-ot { display: none; } .tc-c.tc-duelo .tc-ot { display: block; }
.tc-c.tc-v .tc-nn { top: calc(var(--h) * .165 + var(--w) * .145 + 8px); width: 50%; font-size: clamp(22px, 7vw, 40px); }
.tc-c.tc-v .tc-ta { left: 20px; right: 20px; top: calc(var(--h) * .165 + var(--w) * .145 + 54px); translate: none; gap: min(calc(var(--h) * .008), 10px); }
.tc-c.tc-v .tc-uv { bottom: max(76px, calc(var(--h) * .095)); }
.tc-c.tc-v .tc-h { font-size: clamp(38px, 11.4vw, 64px); }
"""


def liga_html(matches: pd.DataFrame, cerradas: list, ligaf: bool = False) -> str:
    """«La liga jornada a jornada» (Temporada). `cerradas`: las jornadas cerradas (`report._jornadas_cerradas`); lo jugado de
    jornadas posteriores solo entra en la última parada, «Hoy»."""
    jug = matches[matches.played.astype(bool)]
    if jug.empty:
        return ""
    season = jug.season.max()
    todos = matches[matches.season == season]
    eqs = sorted(set(todos.home) | set(todos.away))       # a igualdad, por nombre: como la clasificación
    ix = {t: i for i, t in enumerate(eqs)}
    p = jug[jug.season == season].sort_values(["date", "match_id"])
    md = pd.to_numeric(p.matchday, errors="coerce")
    J = max(cerradas) if cerradas else int(md.max() if md.notna().any() else 0)
    if J < 2 or len(eqs) < 4:
        return ""
    ps = [[int(m) if m == m else 999, ix[r.home], ix[r.away], int(r.fthg), int(r.ftag)] for m, r in zip(md, p.itertuples())]
    z1, z2, z3 = config.ZONAS_TABLA      # las mismas zonas, por puesto, que la clasificación
    n = len(eqs)
    zonas = [1 if i <= z1 else 2 if i <= z1 + z2 else 4 if i <= z1 + z2 + config.ZONA_CONF else 3 if i > n - z3 else 0 for i in range(1, n + 1)]
    img = escudos(eqs, ligaf)
    d = {"eq": [N.corto(t) for t in eqs], "el": [N.el(t) for t in eqs], "img": [img[t] for t in eqs], "p": ps, "J": J, "z": zonas}
    return ('<section id="t-liga"><div class="sub-h"><h2>La liga jornada a jornada</h2></div>'
            f"<style>{CSS_BASE}{CSS_LIGA}</style><div class='tc tc-l' data-tacto='liga' style='--n:{n}'>"
            "<canvas tabindex='0' role='slider' aria-label='Jornada' aria-valuemin='0' aria-valuenow='0'></canvas>"
            "<div class='tc-cab'><span class='tc-nj'></span><p><b class='tc-pj'>Jornada</b><span class='tc-tl'></span></p></div>"
            "<div class='tc-pb'><button type='button' class='tc-b tc-ve'>Ver la temporada</button></div>"
            f"{datos(d)}</div>{CARGADOR}</section>")


if __name__ == "__main__":     # baja los escudos grandes que falten de las tres ligas
    import sqlite3
    for db_ in ("futbol.db", "segunda/futbol.db"):
        c = sqlite3.connect(f"file:{config.ROOT / 'data' / db_}?mode=ro", uri=True)
        s = c.execute("select max(season) from matches where played=1").fetchone()[0]
        eqs = [r[0] for r in c.execute("select home from matches where season=? union select away from matches where season=?", (s, s))]
        print(db_, bajar(eqs))
    lf = pd.read_json(config.ROOT / "data" / "ligaf" / "partidos.json", orient="records")
    lf = lf[pd.to_datetime(lf.date, utc=True) >= pd.Timestamp("2026-07-01", tz="UTC")]
    print("ligaf", bajar(sorted(set(lf.home) | set(lf.away)), ligaf=True))
