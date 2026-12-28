"""Lo que no se ve al abrir un panel (fichas y jornadas ocultas) viaja como texto y se monta al pedirlo (22/12/2026).

`diferir(page)` es lo último que se hace antes de escribir un panel:
  · cada ficha cerrada deja en su sitio un ancla vacía (<template data-sec="id">) y su HTML va al final del documento, en un
    <script type="text/x-sec">: el navegador no lo analiza y la página ya funciona mientras sigue llegando;
  · cada jornada oculta (div.jd) se queda con su caja vacía y el HTML, como texto, dentro;
  · las reglas de los escudos que solo usa lo diferido pasan a un <style> delante de las fichas.
`window.LabSec(id)` monta una ficha y `LabSec.jornada(caja)`, una jornada; lo que preparaba las fichas al cargar se apunta en
window.__secIni y se repite con cada cosa que se monta. En un móvil, el navegador analizaba 12 MB de fichas sin abrir.
Quien lee un panel compilado desde Python (sincronía, textos) usa `deshacer(page)`."""
from __future__ import annotations

import json
import re

# marca (un solo carácter) que sustituye al «<» de «</script» y «<!--» dentro de un texto; la primera que no salga en la página
_MARCAS = ("⁂", "⸘", "⁑")
_FIN = "fin"   # marca + «fin» cierra cada texto: así se sabe si ha llegado entero
_FIJAS = {"jugador-ver", "archivo-ver"}   # contenedores que se rellenan al abrir un jugador o un partido del archivo

_JS = r"""<script>
(() => {   // fichas y jornadas que viajan como texto (futbol/diferido.py): window.LabSec(id) devuelve la ficha y, si aún no está montada, la monta
  const M = __MARCA__, FIN = M + "fin", IDS = new Set(__IDS__), mapa = new Map();
  const texto = id => { let s = mapa.get(id); if (!s) { s = document.querySelector('script[type="text/x-sec"][data-sec="' + CSS.escape(id) + '"]'); if (s) mapa.set(id, s); } return s; };
  // las fichas que al subir el panel pasan a un fichero aparte (publicar-paneles/envolver.py --aparte): se piden nada más abrir la página
  const APARTE = (document.querySelector('meta[name="lab-fichas"]') || {}).content || "";
  let falta = !!APARTE, pidiendo = false;
  const pide = async () => {
    if (pidiendo || !falta) return;
    pidiendo = true;
    for (let i = 0; falta && i < 3; i++) {
      try {
        const r = await fetch(i ? APARTE.split("?")[0] : APARTE); if (!r.ok) throw new Error(r.status);
        const d = await r.json();
        for (const id in d) mapa.set(id, { textContent: d[id], remove() {} });
        falta = false;
      } catch (e) { if (i < 2) await new Promise(s => setTimeout(s, i ? 1500 : 500)); }
    }
    pidiendo = false;
    if (!falta) llega(); else if (aviso) aviso.textContent = "No se ha podido cargar. Prueba otra vez";
  };
  const lee = s => { const t = s ? s.textContent : ""; return t.endsWith(FIN) ? t.slice(0, -FIN.length).split(M).join("<") : null; };   // null: todavía no ha llegado entero
  const prepara = raiz => {
    raiz.querySelectorAll("script").forEach(v => {   // los scripts metidos con innerHTML no corren: se crean de nuevo, en su orden
      const n = document.createElement("script"); for (const a of v.attributes) n.setAttribute(a.name, a.value); n.textContent = v.textContent; v.replaceWith(n); });
    (window.__secIni || []).forEach(fn => { try { fn(raiz); } catch (e) { console.error(e); } });   // lo que se preparaba al cargar
  };
  const LabSec = window.LabSec = id => {
    if (!id) return null;
    const el = document.getElementById(id); if (el) return el;
    if (!IDS.has(id)) return null;
    const ancla = document.querySelector('template[data-sec="' + CSS.escape(id) + '"]'), h = lee(texto(id)); if (!ancla || h === null) return null;
    const t = document.createElement("template"); t.innerHTML = h;
    const sec = t.content.firstElementChild;
    ancla.replaceWith(t.content);
    mapa.get(id).remove(); mapa.delete(id);
    prepara(sec);
    return sec;
  };
  LabSec.hay = id => !!(id && (document.getElementById(id) || IDS.has(id)));
  LabSec.jornada = caja => {
    const s = caja && caja.firstElementChild; if (!s || s.type !== "text/x-sec") return;
    const h = lee(s); if (h === null) return;
    caja.innerHTML = h; prepara(caja);
  };
  // ficha pedida antes de que llegue (la página se está cargando): aviso corto y, al terminar, se repite la navegación
  let aviso = null;
  LabSec.pendiente = id => IDS.has(id) && !document.getElementById(id) && (falta || document.readyState === "loading") && lee(texto(id)) === null;
  LabSec.quita = () => { if (aviso) { aviso.remove(); aviso = null; } };
  LabSec.espera = () => {
    if (falta) pide();   // si antes falló la conexión, se vuelve a pedir
    if (aviso) { aviso.textContent = "Cargando la ficha…"; return; }
    aviso = document.createElement("div"); aviso.setAttribute("role", "status");
    aviso.style.cssText = "position:fixed;left:50%;top:42%;transform:translateX(-50%);z-index:80;white-space:nowrap;padding:14px 20px;background:#12263a;color:#fff;" +
      "border-left:5px solid #f0b23e;box-shadow:0 14px 30px -12px rgba(8,16,28,.6);font:700 13px/1.3 'Roboto Condensed',sans-serif;letter-spacing:.12em;text-transform:uppercase";
    aviso.textContent = "Cargando la ficha…";
    document.body.appendChild(aviso);
  };
  const llega = () => { if (!aviso || falta || document.readyState === "loading") return; LabSec.quita(); dispatchEvent(new HashChangeEvent("hashchange")); };
  document.addEventListener("DOMContentLoaded", llega);
  if (falta) pide();
  // al cambiar el #, antes que nadie: los demás scripts ya encuentran la ficha montada
  addEventListener("hashchange", () => {
    let id = ""; try { id = decodeURIComponent(location.hash.slice(1)); } catch (e) { return; }
    if (id && !LabSec(id)) LabSec(id + "-final");
  });
})();
</script>"""

_RE_TAG = re.compile(r"<script\b[^>]*>.*?</script\s*>|<style\b[^>]*>.*?</style\s*>|<!--.*?-->|<section\b[^>]*>|</section\s*>", re.S | re.I)
_RE_DIV = re.compile(r"<script\b[^>]*>.*?</script\s*>|<style\b[^>]*>.*?</style\s*>|<!--.*?-->|<div\b[^>]*>|</div\s*>", re.S | re.I)
_RE_ID = re.compile(r"""\bid=(["'])([^"']+)\1""")
_RE_CLS = re.compile(r"""\bclass=(["'])([^"']*)\1""")
_RE_JD = re.compile(r"""<div class=(["'])jd\1 data-jd=(["'])([^"']+)\2[^>]*?\shidden(?=[\s>])[^>]*>""")
_RE_ESCUDO = re.compile(r"\.crx-([\w-]+)\{background-image:url\(data:[^)]*\)\}")
_RE_STYLE = re.compile(r"<style\b[^>]*>.*?</style\s*>", re.S | re.I)


def _a_texto(h: str, marca: str) -> str:
    return re.sub(r"<(?=/script|!--)", marca, h, flags=re.I) + marca + _FIN


_RE_TEXTO = re.compile(r'''<script type="text/x-sec"(?: data-sec="([^"]*)")?>(.*?)</script>''', re.S)
_RE_ANCLA = re.compile(r'''<template data-sec="([^"]*)"></template>''')


def _de_texto(c: str) -> str:
    """El HTML de un texto: sin su marca y «fin» del final, y con los «<» en su sitio."""
    return c[:-4].replace(c[-4], "<") if c.endswith(_FIN) and c[-4:-3] in _MARCAS else c


def deshacer(page: str) -> str:
    """Lo contrario de `diferir`, para leer un panel sin navegador: cada jornada vuelve a su caja y cada ficha, a su ancla."""
    if 'type="text/x-sec"' not in page:
        return page
    fichas: dict[str, str] = {}

    def saca(m: re.Match) -> str:
        if m.group(1) is None:   # una jornada oculta: ya está en su sitio
            return _de_texto(m.group(2))
        fichas[m.group(1)] = _de_texto(m.group(2))
        return ""

    def pon(m: re.Match) -> str:
        h = fichas.pop(m.group(1), None)
        return m.group(0) if h is None else f'<template data-sec="{m.group(1)}">{h}</template>'

    page = _RE_ANCLA.sub(pon, _RE_TEXTO.sub(saca, page))
    return page + "".join(f'<template data-sec="{k}">{h}</template>' for k, h in fichas.items())   # sin ancla: al final


def _fichas(page: str) -> list[tuple[int, int, str]]:
    """(inicio, fin, id) de cada ficha cerrada de primer nivel: <section class="detail…" id=… hidden>."""
    out, depth, start, sid = [], 0, -1, ""
    for m in _RE_TAG.finditer(page):
        tok = m.group(0)
        if tok.startswith("</section"):
            depth -= 1
            if depth == 0 and start >= 0:
                out.append((start, m.end(), sid))
                start = -1
            continue
        if not tok.startswith("<section"):
            continue
        if depth == 0:
            c, i = _RE_CLS.search(tok), _RE_ID.search(tok)
            if c and "detail" in c.group(2).split() and i and i.group(2) not in _FIJAS and re.search(r"\shidden(?=[\s>=/])", tok):
                start, sid = m.start(), i.group(2)
        depth += 1
    return out


def _jornadas(page: str, marca: str) -> str:
    """Cada jornada oculta, con su contenido como texto dentro de su propia caja."""
    out, pos = [], 0
    for ini in _RE_JD.finditer(page):
        if ini.start() < pos:
            continue
        depth = 1
        for m in _RE_DIV.finditer(page, ini.end()):
            tok = m.group(0)
            if tok.startswith("<div"):
                depth += 1
            elif tok.startswith("</div"):
                depth -= 1
                if not depth:
                    out.append(page[pos:ini.end()] + '<script type="text/x-sec">' + _a_texto(page[ini.end():m.start()], marca) + "</script>")
                    pos = m.start()
                    break
    out.append(page[pos:])
    return "".join(out)


_RE_SUELTO = re.compile(r"<script\b[^>]*>.*?</script\s*>|<svg\b[^>]*>.*?</svg\s*>|<!--.*?-->|<style\b[^>]*>.*?</style\s*>|<template\b[^>]*>|</template\s*>", re.S | re.I)


def sube_estilos(page: str) -> str:
    """Los estilos sueltos del cuerpo, arriba, detrás del tema y en su mismo orden (28/12/2026). El acabado viaja al final para mandar
    sobre los de cada bloque, y en un móvil la página se veía dos segundos con el aspecto antiguo y luego saltaba; además, cada
    <style> que llega a mitad de carga obliga a recalcular todo. No se tocan los de las fichas (van dentro de su <template> o como
    texto), los de un <svg> ni la hoja de escudos de lo diferido, que pesa un mega y no hace falta para pintar."""
    i = page.find("<style id='tema'>")
    if i < 0:
        return page
    k = page.index("</style>", i) + len("</style>")
    out, sube, pos, hondo = [], [], k, 0
    for m in _RE_SUELTO.finditer(page, k):
        t = m.group(0)
        if t[:9].lower() == "<template":
            hondo += 1
        elif t[:10].lower() == "</template":
            hondo -= 1
        elif not hondo and t[:6].lower() == "<style" and not t.startswith("<style>.crx-"):
            out.append(page[pos:m.start()])
            sube.append(t)
            pos = m.end()
    return page[:k] + "".join(sube) + "".join(out) + page[pos:]


def diferir(page: str) -> str:
    """La página con sus estilos arriba y lo que no se ve, como texto."""
    return sube_estilos(_difiere(page))


def _difiere(page: str) -> str:
    """La página con las fichas cerradas y las jornadas ocultas como texto (lo último antes de escribir el panel)."""
    marca = next((m for m in _MARCAS if m not in page), None)
    fichas = _fichas(page)
    if not fichas or marca is None:
        if marca is None:
            print("[aviso] fichas sin diferir: todas las marcas de texto salen en la página")
        return page
    js = _JS.replace("__MARCA__", json.dumps(marca, ensure_ascii=False)).replace("__IDS__", json.dumps([s for _, _, s in fichas], ensure_ascii=False))
    out, textos, pos = [], [], 0
    for n, (a, b, sid) in enumerate(fichas):
        out.append(page[pos:a] + ("" if n else js) + f'<template data-sec="{sid}"></template>')
        textos.append(f'<script type="text/x-sec" data-sec="{sid}">' + _a_texto(page[a:b], marca) + "</script>")
        pos = b
    out.append(page[pos:])
    resto = _jornadas("".join(out), marca)

    # escudos: los que no salen en nada de lo que queda a la vista (ni como clase ni como dato) pasan al final
    visible = _RE_STYLE.sub("", re.sub(r'<script type="text/x-sec">.*?</script>', "", resto, flags=re.S))
    usados = set(re.findall(r"(?<![0-9a-f])[0-9a-f]{8}(?![0-9a-f])", visible))
    fuera: list[str] = []

    def mueve(m: re.Match) -> str:
        if m.group(1) in usados:
            return m.group(0)
        fuera.append(m.group(0))
        return ""

    resto = _RE_STYLE.sub(lambda s: _RE_ESCUDO.sub(mueve, s.group(0)), resto)
    cola = ("<style>" + "".join(fuera) + "</style>" if fuera else "") + "".join(textos)
    k = resto.rfind("</body>")
    return resto[:k] + cola + resto[k:] if k >= 0 else resto + cola
