"""Almacén de la web propia (modo web, 17/12/2026): sustituye a `claude.use("db")`, `claude.use("assets")` y al botón que
usaba `claude.use("mcp")` cuando las páginas se sirven desde el servidor propio y no desde claude.ai.

Servicio HTTP pequeño, solo con la biblioteca estándar, que escucha en 127.0.0.1 (puerto LAB_API_PORT, 8790 por
defecto) bajo /api/. No hace autenticación: la contraseña la pone el servidor web (Caddy) delante de /api/* y /interno/*.
Arranque: `python -m futbol web-api`.

Espacios y colecciones (lista cerrada; cualquier otra ruta da 404):
    /api/primera/cuotas[/<id>]          cuotas de bet365 que apunta el usuario (Primera)
    /api/segunda/cuotas[/<id>]          lo mismo, Segunda
    /api/quiniela/quinielas[/<id>]      quiniela marcada en «Marca tu quiniela» (id = fecha de la jornada)
    /api/quiniela/fotos[/<id>]          foto de un boleto subida ({id, url, fecha, t}; luego estado y resumen)
    /api/quiniela/textos[/<id>]         signos pegados como texto ({texto, fecha, t})
    /api/quiniela/peticiones[/<id>]     «Leer mi quiniela ahora»: {tipo: "fire_trigger", trigger_id, text, t}
    /api/quiniela/subidas               POST con el fichero (imagen o PDF) → {id, url}
    /api/quiniela/subidas/<id>          GET del fichero subido
    /api/salud                          {"ok": true}

Métodos de una colección: GET (lista; ?orden=t&dir=desc&limite=5), POST (nuevo documento, id automático).
De un documento: GET, PUT (sustituye), PATCH (mezcla campos), DELETE.

Cada documento se guarda en data/web/<espacio>/<coleccion>/<id>.json como
    {"id": "...", "data": {...}, "version": n, "creado": "...", "actualizado": "..."}
que es la misma forma que deja ArtifactData con out_dir: `python -m futbol cuotas-b365 data/web/primera/cuotas` y
`python -m futbol quiniela-importar data/web/quiniela/quinielas` lo leen tal cual. Los ficheros subidos van a
data/web/<espacio>/subidas/<id>.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import config

RAIZ = config.ROOT / "data" / "web"
COLECCIONES = {"primera": {"cuotas"}, "segunda": {"cuotas"},
               "quiniela": {"quinielas", "fotos", "textos", "peticiones"}}
SUBIDAS = {"quiniela"}                    # espacios que aceptan ficheros
MAX_JSON = 256 * 1024                     # un documento
MAX_FICHERO = 15 * 1024 * 1024            # una foto de móvil o un PDF
MAX_LISTA = 500
ID_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")
# tipos aceptados: extensión y cómo empieza el fichero (se mira el contenido, no solo lo que dice el navegador)
TIPOS = {"image/jpeg": ("jpg", (b"\xff\xd8\xff",)), "image/png": ("png", (b"\x89PNG\r\n\x1a\n",)),
         "image/gif": ("gif", (b"GIF87a", b"GIF89a")), "image/webp": ("webp", (b"RIFF",)),
         "image/heic": ("heic", ()), "image/heif": ("heif", ()), "application/pdf": ("pdf", (b"%PDF-",))}
POR_EXT = {v[0]: k for k, v in TIPOS.items()}
_cerrojo = threading.Lock()


def _ahora() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _nuevo_id() -> str:
    return time.strftime("%Y%m%d-%H%M%S", time.gmtime()) + "-" + secrets.token_hex(4)


def _dentro(p: Path) -> Path:
    """La ruta resuelta tiene que quedar dentro de data/web: si no, fuera."""
    r = p.resolve()
    if RAIZ.resolve() not in r.parents:
        raise PermissionError("ruta fuera del almacén")
    return r


def _escribe(path: Path, texto: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(3)}.tmp")
    if isinstance(texto, bytes):
        tmp.write_bytes(texto)
    else:
        tmp.write_text(texto, encoding="utf-8")
    os.replace(tmp, path)


def _tipo_de(cuerpo: bytes, declarado: str) -> str | None:
    """El tipo real del fichero (por su cabecera), o None si no es una imagen o un PDF admitido."""
    declarado = (declarado or "").split(";")[0].strip().lower()
    for t, (_, firmas) in TIPOS.items():
        if any(cuerpo.startswith(f) for f in firmas):
            if t == "image/webp" and cuerpo[8:12] != b"WEBP":
                continue
            return t
    if declarado in ("image/heic", "image/heif") and cuerpo[4:8] == b"ftyp":   # fotos de iPhone sin convertir
        return declarado
    return None


def doc_path(espacio: str, coleccion: str, doc_id: str) -> Path:
    if espacio not in COLECCIONES or coleccion not in COLECCIONES[espacio] or not ID_OK.match(doc_id) or ".." in doc_id:
        raise KeyError("no existe")
    return _dentro(RAIZ / espacio / coleccion / f"{doc_id}.json")


def lee(espacio: str, coleccion: str, doc_id: str) -> dict | None:
    p = doc_path(espacio, coleccion, doc_id)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def guarda(espacio: str, coleccion: str, doc_id: str, data: dict, mezclar: bool = False) -> dict:
    """Crea o actualiza un documento (con mezclar, solo cambia los campos que vienen)."""
    p = doc_path(espacio, coleccion, doc_id)
    with _cerrojo:
        try:
            viejo = json.loads(p.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            viejo = None
        nuevo = dict(viejo["data"], **data) if (mezclar and viejo and isinstance(viejo.get("data"), dict)) else data
        d = {"id": doc_id, "data": nuevo, "version": int((viejo or {}).get("version", 0)) + 1,
             "creado": (viejo or {}).get("creado") or _ahora(), "actualizado": _ahora()}
        _escribe(p, json.dumps(d, ensure_ascii=False, indent=1))
    return d


def borra(espacio: str, coleccion: str, doc_id: str) -> bool:
    p = doc_path(espacio, coleccion, doc_id)
    with _cerrojo:
        try:
            p.unlink()
            return True
        except FileNotFoundError:
            return False


def lista(espacio: str, coleccion: str, orden: str = "", desc: bool = False, limite: int = 0) -> list[dict]:
    if espacio not in COLECCIONES or coleccion not in COLECCIONES[espacio]:
        raise KeyError("no existe")
    carpeta = _dentro(RAIZ / espacio / coleccion)
    out = []
    for f in carpeta.glob("*.json") if carpeta.exists() else []:
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    if orden:
        out.sort(key=lambda d: str((d.get("data") or {}).get(orden, "")), reverse=desc)
    else:
        out.sort(key=lambda d: str(d.get("creado", "")), reverse=desc)
    return out[:max(1, min(limite, MAX_LISTA))] if limite else out[:MAX_LISTA]


class Api(BaseHTTPRequestHandler):
    server_version = "LabApi/1"
    sys_version = ""

    def log_message(self, fmt, *args):   # una línea por petición, sin la consulta ni el cuerpo
        print(f"{self.log_date_time_string()} {self.command} {urlsplit(self.path).path} {args[1] if len(args) > 1 else ''}", flush=True)

    # --- respuestas
    def _json(self, codigo: int, obj) -> None:
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(b)

    def _error(self, codigo: int, txt: str) -> None:
        self._json(codigo, {"error": txt})

    def _cuerpo(self, maximo: int) -> bytes | None:
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n < 0 or n > maximo:
            self._error(413, "demasiado grande")
            self.close_connection = True
            return None
        return self.rfile.read(n) if n else b""

    def _datos(self) -> dict | None:
        b = self._cuerpo(MAX_JSON)
        if b is None:
            return None
        try:
            d = json.loads(b.decode("utf-8") or "null")
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._error(400, "JSON no válido")
            return None
        if not isinstance(d, dict):
            self._error(400, "se espera un objeto JSON")
            return None
        return d

    def _ruta(self) -> tuple[list[str], dict] | None:
        u = urlsplit(self.path)
        if not u.path.startswith("/api/"):
            self._error(404, "no existe")
            return None
        partes = [unquote(x) for x in u.path[len("/api/"):].split("/") if x]
        if any(x in (".", "..") or "/" in x or "\\" in x or "\x00" in x for x in partes):
            self._error(400, "ruta no válida")
            return None
        return partes, parse_qs(u.query)

    # --- métodos
    def do_GET(self):
        r = self._ruta()
        if r is None:
            return
        p, q = r
        try:
            if p == ["salud"]:
                return self._json(200, {"ok": True})
            if len(p) == 3 and p[1] == "subidas" and p[0] in SUBIDAS:
                return self._fichero(p[0], p[2])
            if len(p) == 2:
                lim = q.get("limite", ["0"])[0]
                docs = lista(p[0], p[1], q.get("orden", [""])[0][:40], q.get("dir", ["asc"])[0] == "desc",
                             int(lim) if lim.isdigit() else 0)
                return self._json(200, {"docs": docs})
            if len(p) == 3:
                d = lee(*p)
                if d is None and q.get("vacio") == ["1"]:   # la página pregunta si existe: sin 404 en la consola
                    return self._json(200, {"id": p[2], "data": None, "existe": False})
                return self._json(200, d) if d else self._error(404, "no existe")
        except KeyError:
            pass
        except PermissionError:
            return self._error(400, "ruta no válida")
        self._error(404, "no existe")

    do_HEAD = do_GET

    def do_POST(self):
        r = self._ruta()
        if r is None:
            return
        p, _ = r
        try:
            if len(p) == 2 and p[1] == "subidas" and p[0] in SUBIDAS:
                return self._sube(p[0])
            if len(p) == 2 and p[0] in COLECCIONES and p[1] in COLECCIONES[p[0]]:
                d = self._datos()
                if d is None:
                    return
                return self._json(201, guarda(p[0], p[1], _nuevo_id(), d))
        except (KeyError, PermissionError):
            pass
        self._error(404, "no existe")

    def _doc(self, mezclar: bool):
        r = self._ruta()
        if r is None:
            return
        p, _ = r
        if len(p) != 3:
            return self._error(404, "no existe")
        try:
            doc_path(*p)
        except (KeyError, PermissionError):
            return self._error(404, "no existe")
        d = self._datos()
        if d is None:
            return
        self._json(200, guarda(*p, d, mezclar=mezclar))

    def do_PUT(self):
        self._doc(False)

    def do_PATCH(self):
        self._doc(True)

    def do_DELETE(self):
        r = self._ruta()
        if r is None:
            return
        p, _ = r
        try:
            if len(p) == 3 and borra(*p):
                return self._json(200, {"ok": True})
        except (KeyError, PermissionError):
            pass
        self._error(404, "no existe")

    # --- ficheros
    def _sube(self, espacio: str):
        b = self._cuerpo(MAX_FICHERO)
        if b is None:
            return
        tipo = _tipo_de(b, self.headers.get("Content-Type", ""))
        if not b or not tipo:
            return self._error(415, "solo imágenes (JPG, PNG, WEBP, GIF, HEIC) o PDF")
        fid = f"{_nuevo_id()}.{TIPOS[tipo][0]}"
        destino = _dentro(RAIZ / espacio / "subidas" / fid)
        _escribe(destino, b)
        self._json(201, {"id": fid, "url": f"/api/{espacio}/subidas/{fid}", "tipo": tipo, "bytes": len(b)})

    def _fichero(self, espacio: str, fid: str):
        ext = fid.rsplit(".", 1)[-1].lower() if "." in fid else ""
        if not ID_OK.match(fid) or ".." in fid or ext not in POR_EXT:
            return self._error(404, "no existe")
        f = _dentro(RAIZ / espacio / "subidas" / fid)
        if not f.is_file():
            return self._error(404, "no existe")
        b = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", POR_EXT[ext])
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "private, max-age=3600")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(b)


def servir(puerto: int | None = None, host: str = "127.0.0.1") -> None:
    puerto = int(puerto or os.environ.get("LAB_API_PORT") or 8790)
    RAIZ.mkdir(parents=True, exist_ok=True)
    srv = ThreadingHTTPServer((host, puerto), Api)
    srv.daemon_threads = True
    print(f"Almacén de la web en http://{host}:{puerto}/api/ (datos en {RAIZ})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
