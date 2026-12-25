"""Modo web (17/12/2026): las páginas del Laboratorio servidas desde un servidor propio en lugar de artifacts de claude.ai.

Se enciende con la variable de entorno LAB_WEB=1 al compilar (`LAB_WEB=1 python -m futbol report --rapido`, etc.). Sin
ella todo sale exactamente como para claude.ai. Con ella:

- Los enlaces entre páginas van a rutas del dominio (config.WEB_URLS): Portada «/», Primera «/primera/», Segunda
  «/segunda/», Liga F «/ligaf/», Quiniela «/quiniela/» y «Juegos del día» «/juegos/». El botón Compartir copia la dirección completa del dominio.
- Primera y Segunda salen sin la pestaña Interno, sin «Partido completo» y sin recuentos nuestros (lo que va entre
  <!--INT--> y <!--/INT-->); la versión completa se escribe en reports[/segunda]/interno/panel.html. La Quiniela pública
  sale sin los boletos del usuario ni los formularios; la completa, en reports/quiniela/interno/panel.html.
- Las versiones internas llevan SHIM_JS: un `window.claude.use` hecho con fetch("/api/<espacio>/...") hacia el almacén
  propio (futbol/web_api.py), con el mismo trozo de API que usaban (db, assets y mcp). Las públicas no llaman a /api.
- `python -m futbol publicar-web` copia lo compilado a LAB_WEB_DIR (por defecto /var/www/laboratorio).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
from pathlib import Path

from . import config

WEB_DIR_DEF = "/var/www/laboratorio"
ESPACIO = {"1": "primera", "2": "segunda", "q": "quiniela"}


def activo() -> bool:
    return config.WEB


def lab_url_js(lg: str) -> str:
    """Valor JS de window.LAB_URL (la dirección que copia «Compartir»). Para claude.ai, la del artifact, tal cual; en la
    web, la del dominio en el que se está leyendo la página."""
    if not config.WEB:
        return json.dumps(config.PANEL_URLS.get(lg, ""))
    return f"location.origin + {json.dumps(config.WEB_URLS.get(lg, '/'))}"


# Lo que usaban las páginas de claude.use, hecho con fetch hacia /api/<espacio>/ (solo en las versiones internas):
#   db.collection(c).add(datos) · .doc(id).get()/.set()/.update()/.delete() · .orderBy(campo, dir).limit(n).get()/.onSnapshot()
#   assets.upload(fichero) → {id, url}
#   mcp.callTool(servidor, herramienta, args) → deja una petición en /api/<espacio>/peticiones (la recoge el servidor)
SHIM_MARCA = "modo web: almacén propio en lugar de claude.use"
SHIM_JS = r"""<script>
(() => {   // modo web: almacén propio en lugar de claude.use (futbol/web.py)
  const B = "/api/__ESPACIO__/";
  const pide = async (m, ruta, cuerpo) => {
    const op = {method: m, credentials: "same-origin", cache: "no-store", headers: {}};
    if (cuerpo !== undefined) { op.headers["Content-Type"] = "application/json"; op.body = JSON.stringify(cuerpo); }
    const r = await fetch(B + ruta, op);
    if (!r.ok) { const e = new Error("HTTP " + r.status); e.code = r.status === 404 ? "not_found" : "http_" + r.status; throw e; }
    return r.json();
  };
  const foto = d => ({id: d.id, exists: true, data: () => d.data, version: d.version});
  const coleccion = c => {
    const q = {orden: "", dir: "asc", limite: 0};
    const api = {
      doc: id => {
        const r = c + "/" + encodeURIComponent(id);
        return {id,
          get: () => pide("GET", r + "?vacio=1").then(d => d.existe === false ? {id, exists: false, data: () => undefined} : foto(d)),
          set: datos => pide("PUT", r, datos), update: datos => pide("PATCH", r, datos), delete: () => pide("DELETE", r)};
      },
      add: datos => pide("POST", c, datos).then(d => ({id: d.id})),
      orderBy: (campo, dir) => { q.orden = campo; q.dir = dir === "desc" ? "desc" : "asc"; return api; },
      limit: n => { q.limite = n; return api; },
      get: () => pide("GET", c + "?" + new URLSearchParams({orden: q.orden, dir: q.dir, limite: String(q.limite || "")}))
        .then(r => { const docs = (r.docs || []).map(foto); return {docs, size: docs.length, empty: !docs.length}; }),
      onSnapshot: (cb, err) => {   // sin conexión en vivo: se vuelve a leer cada 20 segundos
        let vivo = true;
        const una = () => api.get().then(s => { if (vivo) cb(s); }, e => { if (vivo && err) err(e); });
        una(); const iv = setInterval(una, 20000);
        return () => { vivo = false; clearInterval(iv); };
      }
    };
    return api;
  };
  const db = {collection: coleccion};
  const assets = {upload: async f => {
    const r = await fetch(B + "subidas", {method: "POST", credentials: "same-origin", headers: {"Content-Type": f.type || "application/octet-stream"}, body: f});
    if (!r.ok) throw new Error("HTTP " + r.status);
    return r.json();
  }};
  const mcp = {callTool: (servidor, herramienta, args) =>
    pide("POST", "peticiones", Object.assign({tipo: herramienta, servidor}, args || {}, {t: new Date().toISOString()}))};
  const caps = {db, assets, mcp};
  window.claude = {use: n => caps[n] ? Promise.resolve(caps[n]) : Promise.reject(Object.assign(new Error("no disponible"), {code: "not_in_manifest"}))};
})();
</script>"""


def shim(lg: str) -> str:
    return SHIM_JS.replace("__ESPACIO__", ESPACIO[lg])


def con_shim(page: str, lg: str) -> str:
    """Mete el almacén propio antes del primer <script> de la página (los demás lo encuentran ya puesto)."""
    i = page.find("<script")
    return page[:i] + shim(lg) + page[i:] if i >= 0 else page + shim(lg)


_META_CLAUDE = re.compile(r'<meta name="claude:[^"]*" content="[^"]*">\n?')


def documento(page: str, interno: bool = False) -> str:
    """Página completa para un servidor normal: claude.ai envolvía el HTML en su documento; aquí hace falta el doctype
    (sin él el navegador entra en modo «quirks»), el idioma y el viewport del móvil. Las internas no se indexan."""
    if page.lstrip()[:15].lower().startswith("<!doctype"):
        return page
    page = _META_CLAUDE.sub("", page).replace('<meta charset="utf-8">', "", 1)
    return ('<!doctype html>\n<html lang="es">\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
            + ('<meta name="robots" content="noindex, nofollow">\n' if interno else "") + page)


# --------------------------------------------------------------------------------------------------------------------
# Publicar en el servidor: `python -m futbol publicar-web [--paneles primera,segunda,ligaf,quiniela,juegos,portada]`
# --------------------------------------------------------------------------------------------------------------------
R = config.ROOT / "reports"
PANELES = ("primera", "segunda", "ligaf", "quiniela", "juegos", "portada")
_FOTO = re.compile(r"fotos/([a-z0-9-]+\.jpg)")
_A_INTERNO = re.compile(r"""(href=["'])/(primera|segunda|quiniela)/""")


def _fotos_de(html: str, origen: Path, destino: Path) -> list[str]:
    """Copia las fotos de estadio que nombra la página (las mismas que se subían con el artifact)."""
    nombres = sorted(set(_FOTO.findall(html)))
    hechas = []
    for n in nombres:
        f = origen / n
        if f.is_file():
            (destino / "fotos").mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, destino / "fotos" / n)
            hechas.append(n)
    return hechas


def _datos(base: Path, destino: Path, con_tiros: bool) -> list[str]:
    """archivo/, jugadores/, onces/ (y tiros/ en Primera): los ficheros que el panel descarga al abrir una ficha."""
    out = []
    for sub in ("archivo", "jugadores", "onces") + (("tiros",) if con_tiros else ()):
        src = base / sub
        for f in sorted(src.glob("*.json")) if src.is_dir() else []:
            if sub == "archivo" and f.name == "pron.json":   # de trabajo: no se publica (archive.files)
                continue
            (destino / sub).mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, destino / sub / f.name)
            out.append(f"{sub}/{f.name}")
    for f in sorted((base / "tacto").glob("*")):   # scripts y escudos de las piezas que se tocan (tacto.py)
        (destino / "tacto").mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, destino / "tacto" / f.name)
        out.append(f"tacto/{f.name}")
    return out


def _enlaza(src: Path, dst: Path) -> None:
    """Copia una carpeta de datos con enlaces duros (no ocupa el doble); si el disco no los admite, copia normal."""
    def cp(a, b):
        try:
            os.link(a, b)
        except OSError:
            shutil.copy2(a, b)
    shutil.copytree(src, dst, copy_function=cp)


def _pagina(src: Path, nombre: str) -> str:
    if not src.is_file():
        raise SystemExit(f"Falta {src}: compílalo antes con LAB_WEB=1.")
    html = src.read_text(encoding="utf-8")
    if "claude.ai/artifact" in html:
        raise SystemExit(f"{src} está compilado para claude.ai (lleva enlaces a artifacts). "
                         f"Compílalo con LAB_WEB=1 antes de publicar {nombre} en la web.")
    return html


def _prepara(panel: str, tmp: Path) -> dict[str, list[str]]:
    """Monta en `tmp` lo de un panel con la forma final. Devuelve {ruta publicada: [lo copiado]}."""
    hecho: dict[str, list[str]] = {}

    def escribe(rel: str, html: str, interno: bool = False) -> Path:
        d = tmp / rel
        d.mkdir(parents=True, exist_ok=True)
        if interno:   # desde una interna, Primera, Segunda y la Quiniela llevan a sus internas (la Portada y Liga F no tienen)
            html = _A_INTERNO.sub(r"\1/interno/\2/", html)
        (d / "index.html").write_text(documento(html, interno), encoding="utf-8")
        return d

    if panel in ("primera", "segunda"):
        base = R if panel == "primera" else R / "segunda"
        pub = _pagina(base / "panel.html", panel)
        if SHIM_MARCA in pub or 'data-view="interno"' in pub:
            raise SystemExit(f"{base / 'panel.html'} lleva la parte interna: compílalo con LAB_WEB=1.")
        intr = _pagina(base / "interno" / "panel.html", f"interno de {panel}")
        if (base / "interno" / "panel.html").stat().st_mtime + 600 < (base / "panel.html").stat().st_mtime:
            raise SystemExit(f"{base / 'interno' / 'panel.html'} es más viejo que el público: vuelve a compilar con LAB_WEB=1.")
        d = escribe(panel, pub)
        datos = _datos(base, d, panel == "primera")
        fot = _fotos_de(pub, base / "fotos", d)
        hecho[f"/{panel}/"] = ["index.html"] + datos + [f"fotos/{n}" for n in fot]
        di = escribe(f"interno/{panel}", intr, interno=True)
        for sub in ("archivo", "jugadores", "onces", "tiros", "tacto"):
            if (d / sub).is_dir():
                _enlaza(d / sub, di / sub)
        fi = _fotos_de(intr, base / "fotos", di)
        hecho[f"/interno/{panel}/"] = ["index.html"] + [x for x in datos] + [f"fotos/{n}" for n in fi]
    elif panel == "quiniela":
        base = R / "quiniela"
        pub = _pagina(base / "panel.html", panel)
        if SHIM_MARCA in pub or 'id="q-up"' in pub:
            raise SystemExit(f"{base / 'panel.html'} lleva la parte privada: compílalo con LAB_WEB=1.")
        intr = _pagina(base / "interno" / "panel.html", "interno de la Quiniela")
        escribe("quiniela", pub)
        hecho["/quiniela/"] = ["index.html"]
        escribe("interno/quiniela", intr, interno=True)
        hecho["/interno/quiniela/"] = ["index.html"]
    elif panel == "ligaf":
        html = _pagina(R / "ligaf" / "panel.html", panel)
        d = escribe("ligaf", html)
        hecho["/ligaf/"] = ["index.html"] + _datos(R / "ligaf", d, False) + [f"fotos/{n}" for n in _fotos_de(html, R / "fotos", d)]
    elif panel == "juegos":
        d = escribe("juegos", _pagina(R / "juegos" / "panel.html", panel))   # trae su doctype: no se envuelve
        fot = sorted((R / "juegos" / "fotos").glob("*.webp"))           # la página las pide con JavaScript
        (d / "fotos").mkdir(exist_ok=True)
        for f in fot:
            shutil.copy2(f, d / "fotos" / f.name)
        hecho["/juegos/"] = ["index.html"] + [f"fotos/{f.name}" for f in fot]
    elif panel == "portada":
        html = _pagina(R / "portada" / "panel.html", panel)
        (tmp / "_raiz").mkdir(parents=True, exist_ok=True)
        (tmp / "_raiz" / "index.html").write_text(documento(html), encoding="utf-8")
        fot = _fotos_de(html, R / "portada" / "fotos", tmp / "_raiz")
        hecho["/"] = ["index.html"] + [f"fotos/{n}" for n in fot]
    return hecho


def _seguro(raiz: Path, p: Path) -> Path:
    """Toda ruta que se mueve o se borra tiene que estar dentro de LAB_WEB_DIR."""
    r = p.resolve()
    if r == raiz or raiz not in r.parents:
        raise SystemExit(f"Ruta fuera de {raiz}: {p}")
    return r


def _cambia(raiz: Path, nuevo: Path, final: Path, viejos: Path) -> None:
    """Pone `nuevo` en el sitio de `final` (carpeta o fichero) con rename; lo anterior va a `viejos`."""
    _seguro(raiz, nuevo); _seguro(raiz, final); _seguro(raiz, viejos)
    final.parent.mkdir(parents=True, exist_ok=True)
    if nuevo.is_file():
        os.replace(nuevo, final)          # un fichero se cambia de golpe
        return
    if final.exists():
        viejos.mkdir(parents=True, exist_ok=True)
        os.rename(final, viejos / (final.relative_to(raiz).as_posix().replace("/", "__")))
    os.rename(nuevo, final)


def publicar(paneles: list[str] | None = None, destino: str | None = None) -> None:
    raiz = Path(destino or os.environ.get("LAB_WEB_DIR") or WEB_DIR_DEF).resolve()
    if str(raiz) in ("/", "/var", "/var/www", str(Path.home())) or len(raiz.parts) < 3:
        raise SystemExit(f"LAB_WEB_DIR no parece la carpeta de la web: {raiz}")
    paneles = paneles or list(PANELES)
    malos = [p for p in paneles if p not in PANELES]
    if malos:
        raise SystemExit(f"Paneles desconocidos: {', '.join(malos)} (valen: {', '.join(PANELES)}).")
    raiz.mkdir(parents=True, exist_ok=True)
    marca = time.strftime("%Y%m%d-%H%M%S") + f"-{os.getpid()}"
    tmp = _seguro(raiz, raiz / f".nuevo-{marca}")
    viejos = _seguro(raiz, raiz / f".viejo-{marca}")
    tmp.mkdir()
    hecho: dict[str, list[str]] = {}
    try:
        for p in paneles:
            hecho.update(_prepara(p, tmp))
        # todo montado: ahora se cambia cada pieza con un rename (nadie ve una página a medias)
        for p in paneles:
            if p == "portada":
                fotos_viejas = raiz / "fotos"
                if (tmp / "_raiz" / "fotos").is_dir():
                    _cambia(raiz, tmp / "_raiz" / "fotos", fotos_viejas, viejos)
                _cambia(raiz, tmp / "_raiz" / "index.html", raiz / "index.html", viejos)
            else:
                _cambia(raiz, tmp / p, raiz / p, viejos)
                if (tmp / "interno" / p).is_dir():
                    _cambia(raiz, tmp / "interno" / p, raiz / "interno" / p, viejos)
    finally:
        for basura in (tmp, viejos):      # rutas fijas, comprobadas dentro de LAB_WEB_DIR y con su prefijo
            if basura.exists() and basura.parent == raiz and basura.name.startswith((".nuevo-", ".viejo-")):
                shutil.rmtree(basura)
    print(f"Publicado en {raiz}:")
    for ruta, fs in hecho.items():
        n_fotos = sum(1 for f in fs if f.startswith("fotos/"))
        datos = sorted({f.split("/")[0] + "/" for f in fs if "/" in f and not f.startswith("fotos/")})
        print(f"  {ruta:22s} index.html" + (f" · {', '.join(datos)} ({sum(1 for f in fs if '/' in f and not f.startswith('fotos/'))} ficheros)" if datos else "")
              + (f" · {n_fotos} fotos" if n_fotos else ""))
