"""Caras de los jugadores: fotos libres de Wikimedia Commons (la imagen P18 de su ficha en Wikidata).

Solo fotos con licencia libre, con autor y licencia guardados (se citan en la ficha). Se descarga una miniatura, se
recorta la cara (detector de caras de OpenCV si está instalado; si no, la parte de arriba de la foto) y se guarda a
72×72 en data/caras/<id>.jpg. Al compilar, las fichas de jugador llevan la cara en el JSON que se carga a demanda.
Uso: python -m futbol caras  (solo baja las que faltan; hay que pasarlo despacio por el límite de Wikimedia)."""
from __future__ import annotations

import base64
import io
import json
import time
import urllib.parse

import requests

from . import config

DIR = config.ROOT / "data" / "caras"
CRED = DIR / "creditos.json"
API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": config.WIKIMEDIA_UA}
LADO = 72
LIBRES = ("CC BY", "CC-BY", "CC0", "Public domain", "Dominio público", "PD", "GFDL", "FAL")


def creditos() -> dict:
    try:
        return json.loads(CRED.read_text(encoding="utf-8"))
    except Exception:
        return {}


def data_uri(pid: str) -> str | None:
    f = DIR / f"{pid}.jpg"
    return "data:image/jpeg;base64," + base64.b64encode(f.read_bytes()).decode() if f.exists() else None


def _limpio(html_txt: str) -> str:
    import re
    return re.sub(r"<[^>]+>", "", html_txt or "").strip()[:80]


def _recorte(raw: bytes):
    """Cuadrado centrado en la cara (o en la parte de arriba si no se encuentra)."""
    from PIL import Image
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    W, H = im.size
    box = None
    import cv2      # sin detector no se recorta ni se marca nada (14/12/2026: OpenCV 5 sacó CascadeClassifier del paquete
    import numpy as np   # básico y todas las caras quedaron «sin foto»; hace falta opencv-contrib-python-headless)
    if not hasattr(cv2, "CascadeClassifier"):
        raise RuntimeError("OpenCV sin CascadeClassifier: instala opencv-contrib-python-headless")
    try:
        g = cv2.cvtColor(np.array(im), cv2.COLOR_RGB2GRAY)
        det = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        caras = det.detectMultiScale(g, scaleFactor=1.08, minNeighbors=6, minSize=(28, 28))
        if len(caras):
            x, y, w, h = max(caras, key=lambda c: c[2] * c[3])
            cx, cy, lado = x + w / 2, y + h / 2.2, min(max(w, h) * 2.0, W, H)
            l, t = max(0, min(W - lado, cx - lado / 2)), max(0, min(H - lado, cy - lado / 2))
            box = (int(l), int(t), int(l + lado), int(t + lado))
    except Exception:
        box = None
    if box is None or (box[2] - box[0]) < 40:   # sin cara clara (o diminuta): mejor sin foto que una mala
        return None
    out = io.BytesIO()
    im.crop(box).resize((LADO, LADO), Image.LANCZOS).save(out, "JPEG", quality=82, optimize=True)
    return out.getvalue()


def actualizar(pausa: float = 1.5, limite: int | None = None, presupuesto: float | None = None) -> int:
    """Baja las caras que faltan de los jugadores con ficha en Wikidata. Devuelve cuántas nuevas.
    `presupuesto`: segundos como mucho (el refresco no puede esperar a Commons cuando limita el ritmo); lo que falte se
    sigue en la pasada siguiente. Un jugador solo queda «sin foto» si no la tiene en Wikidata o no es libre; si Commons
    no responde, no se marca y se reintenta otro día."""
    t0 = time.time()
    agotado = lambda: presupuesto is not None and time.time() - t0 > presupuesto
    from . import wikidata as W
    DIR.mkdir(parents=True, exist_ok=True)
    bio = json.loads((config.ROOT / "data" / "jugadores_bio.json").read_text(encoding="utf-8"))
    cred = creditos()
    q2pid = {}
    for pid, b in bio.items():
        q = (b.get("wd") or {}).get("q")
        if q and pid not in cred:
            q2pid.setdefault(q, []).append(pid)
    qs = sorted(q2pid)
    imgs, consultados = {}, set()
    for i in range(0, len(qs), 150):
        if agotado():
            break
        vals = " ".join("wd:" + q for q in qs[i:i + 150])
        r = W._q(f"SELECT ?p ?img WHERE {{ VALUES ?p {{ {vals} }} ?p wdt:P18 ?img }}")
        if r is not None:
            consultados |= set(qs[i:i + 150])
        for x in r or []:
            imgs.setdefault(x["p"]["value"].rsplit("/", 1)[-1], urllib.parse.unquote(x["img"]["value"].rsplit("/", 1)[-1]))
        time.sleep(W.PAUSA)
    items = list(imgs.items())[:limite] if limite else list(imgs.items())
    nuevas = 0
    parar = False
    for i in range(0, len(items), 40):
        if parar or agotado():
            print("[caras] tiempo agotado o Commons limitando el ritmo; se sigue en el próximo refresco")
            break
        lote = items[i:i + 40]
        r = None
        while not agotado():     # 14/12/2026: desde la dirección compartida Commons deja pasar una consulta de cada
            try:                 # pocas; se espera y se reintenta dentro del tiempo dado en vez de abandonar
                r = requests.get(API, params={"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "url|extmetadata",
                                              "iiurlwidth": 900, "titles": "|".join("File:" + f for _, f in lote)}, headers=UA, timeout=40)
            except Exception:
                r = None
            if r is not None and r.status_code == 200:
                break
            time.sleep(45)
        if r is None or r.status_code != 200:
            print("[caras] Commons no responde; se sigue otro día")
            break
        pages = r.json().get("query", {}).get("pages", {})
        info = {}
        norm = {n["from"]: n["to"] for n in r.json().get("query", {}).get("normalized", [])}
        for p in pages.values():
            ii = (p.get("imageinfo") or [{}])[0]
            md = ii.get("extmetadata") or {}
            info[p.get("title", "")] = {"thumb": ii.get("thumburl"), "url": ii.get("descriptionurl"),
                                       "lic": _limpio((md.get("LicenseShortName") or {}).get("value")),
                                       "autor": _limpio((md.get("Artist") or {}).get("value")) or "Wikimedia Commons"}
        for q, f in lote:
            t = norm.get("File:" + f, "File:" + f)
            d = info.get(t) or info.get(t.replace("_", " "))
            if not d or not d["thumb"] or not any(d["lic"].upper().startswith(x.upper()) for x in LIBRES):
                for pid in q2pid[q]:
                    cred[pid] = {"sin": 1}
                continue
            rr = None
            for _ in range(6):
                try:
                    rr = requests.get(d["thumb"], headers=UA, timeout=40)
                except Exception:
                    rr = None
                if rr is None or rr.status_code != 429 or agotado():
                    break
                time.sleep(30)
            if rr is None or rr.status_code != 200:     # 429 u otro fallo de red: no se marca, se reintenta otro día
                parar = rr is not None and rr.status_code == 429
                if parar:
                    break
                continue
            try:
                cara = _recorte(rr.content)
            except RuntimeError as ex:      # falta el detector: se para sin marcar a nadie
                print(f"[caras] {ex}")
                parar = True
                break
            except Exception:
                cara = None
            for pid in q2pid[q]:
                if cara:
                    (DIR / f"{pid}.jpg").write_bytes(cara)
                    cred[pid] = {"autor": d["autor"], "lic": d["lic"], "url": d["url"]}
                    nuevas += 1
                else:
                    cred[pid] = {"sin": 1}
            time.sleep(pausa)
        CRED.write_text(json.dumps(cred, ensure_ascii=False, indent=0), encoding="utf-8")
    for q in consultados - set(imgs):   # sin foto en Wikidata
        for pid in q2pid[q]:
            cred[pid] = {"sin": 1}
    CRED.write_text(json.dumps(cred, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"[caras] {nuevas} caras nuevas · {sum(1 for v in cred.values() if not v.get('sin'))} en total")
    return nuevas


def entrenadores(pausa: float = 2.0) -> int:
    """Caras de los entrenadores (la foto de su ficha de Wikidata, solo con licencia libre). Se guardan como
    data/caras/ent-<qid>.jpg con su crédito en el mismo creditos.json. Si Commons limita el ritmo, se sigue otro día."""
    from . import entrenadores as E
    DIR.mkdir(parents=True, exist_ok=True)
    cred = creditos()
    falta = {f"ent-{b['qid']}": b["img"] for b in E.bios().values() if b.get("img") and f"ent-{b['qid']}" not in cred}
    if not falta:
        return 0
    try:
        r = requests.get(API, params={"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "url|extmetadata",
                                      "iiurlwidth": 600, "titles": "|".join("File:" + f for f in falta.values())},
                         headers=UA, timeout=40)
        r.raise_for_status()
        j = r.json().get("query", {})
    except Exception as ex:
        print(f"[caras] Commons no responde ({ex}); se sigue otro día")
        return 0
    norm = {n["from"]: n["to"] for n in j.get("normalized", [])}
    info = {}
    for p in j.get("pages", {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        md = ii.get("extmetadata") or {}
        info[p.get("title", "")] = {"thumb": ii.get("thumburl"), "url": ii.get("descriptionurl"),
                                   "lic": _limpio((md.get("LicenseShortName") or {}).get("value")),
                                   "autor": _limpio((md.get("Artist") or {}).get("value")) or "Wikimedia Commons"}
    nuevas = 0
    for k, f in falta.items():
        t = norm.get("File:" + f, "File:" + f)
        d = info.get(t) or info.get(t.replace("_", " "))
        if not d or not d["thumb"] or not any(d["lic"].upper().startswith(x.upper()) for x in LIBRES):
            cred[k] = {"sin": 1}
            continue
        try:
            rr = requests.get(d["thumb"], headers=UA, timeout=40)
        except Exception:
            rr = None
        if rr is None or rr.status_code != 200:
            if rr is not None and rr.status_code == 429:
                print("[caras] Commons limita el ritmo; se sigue otro día")
                break
            continue
        try:
            cara = _recorte(rr.content)
        except RuntimeError as ex:      # falta el detector: se para sin marcar a nadie
            print(f"[caras] {ex}")
            break
        except Exception:
            cara = None
        if cara:
            (DIR / f"{k}.jpg").write_bytes(cara)
            cred[k] = {"autor": d["autor"], "lic": d["lic"], "url": d["url"]}
            nuevas += 1
        else:
            cred[k] = {"sin": 1}
        time.sleep(pausa)
    CRED.write_text(json.dumps(cred, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"[caras] {nuevas} caras nuevas de entrenadores")
    return nuevas
