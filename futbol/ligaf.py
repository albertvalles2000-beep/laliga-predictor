"""Liga F: datos y modelo. El panel, con la estructura de Primera, se monta en ligaf_panel.py (17/12/2026).

Datos de ESPN (calendario y resultados por equipo, clasificación, escudos y el resumen de cada partido jugado: goleadoras,
asistencias, tarjetas, cambios y cifras de equipo, en data/ligaf/resumenes.json); vídeos en ligaf_videos.py. Modelo deliberadamente simple:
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
    try:
        fetch_resumenes(df, verbose)
    except Exception as ex:
        print(f"[aviso] resúmenes de Liga F: {ex}")
    try:
        from . import ligaf_videos
        ligaf_videos.refresh(df, verbose)
    except Exception as ex:
        print(f"[aviso] vídeos de Liga F: {ex}")
    return df


RESUMENES = DIR / "resumenes.json"
INICIO = "2026-08-01"      # temporada en curso: de lo anterior solo se usan los resultados


def _minuto(txt) -> int:
    """«45'+2'» → 45, «90'+4'» → 90, «67'» → 67."""
    import re
    m = re.match(r"\s*(\d+)", str(txt or ""))
    return int(m.group(1)) if m else 0


def _resumen(d: dict, ev: dict) -> dict | None:
    """Lo que se guarda del resumen de ESPN de un partido: goles (minuto, quién, penalti o en propia), tarjetas, cambios,
    jugadoras con sus cifras y las cifras de equipo. Se comprueba que los goles cuadren con el marcador."""
    comp = ((d.get("header") or {}).get("competitions") or [{}])[0]
    lado = {}
    for c in comp.get("competitors") or []:
        lado[str(c["team"]["id"])] = "h" if c.get("homeAway") == "home" else "a"
    if len(lado) != 2:
        return None
    goles = []
    for g in comp.get("details") or []:
        if not g.get("scoringPlay") or g.get("shootout"):
            continue
        s = lado.get(str((g.get("team") or {}).get("id")))
        a = ((g.get("participants") or [{}])[0].get("athlete") or {})
        mt = (g.get("clock") or {}).get("displayValue", "")
        goles.append({"min": _minuto(mt), "m": str(mt).replace("'", "’"), "s": s, "pid": str(a.get("id", "")), "j": a.get("displayName", ""),
                      "pen": bool(g.get("penaltyKick")), "pp": bool(g.get("ownGoal"))})
    goles.sort(key=lambda x: x["min"])
    marc = (int(ev["hg"]), int(ev["ag"]))
    ok = (sum(x["s"] == "h" for x in goles), sum(x["s"] == "a" for x in goles)) == marc
    if not ok and any(x["pp"] for x in goles):   # el gol en propia puede venir con el equipo de la que lo marca
        for x in goles:
            if x["pp"]:
                x["s"] = "a" if x["s"] == "h" else "h"
        ok = (sum(x["s"] == "h" for x in goles), sum(x["s"] == "a" for x in goles)) == marc
    jug, tarj, cambios, formacion = [], [], [], {}
    for r in d.get("rosters") or []:
        s = "h" if r.get("homeAway") == "home" else "a"
        if r.get("formation"):
            formacion[s] = str(r["formation"])   # el sistema, para dibujar el once en el campo (18/12/2026)
        for p in r.get("roster") or []:
            a = p.get("athlete") or {}
            st = {q["name"]: q.get("value") for q in p.get("stats") or []}
            ent = sal = None
            for pl in p.get("plays") or []:
                mn = _minuto((pl.get("clock") or {}).get("displayValue"))
                if pl.get("substitution"):
                    if p.get("subbedIn") and ent is None:
                        ent = mn
                    elif p.get("subbedOut"):
                        sal = mn
                if pl.get("yellowCard") or pl.get("redCard"):
                    tarj.append({"min": mn, "s": s, "pid": str(a.get("id", "")), "j": a.get("displayName", ""),
                                 "t": "r" if pl.get("redCard") else "y"})
            tit = bool(p.get("starter"))
            if not tit and not p.get("subbedIn"):
                continue        # en el banquillo todo el partido
            if p.get("subbedIn") and ent is not None:
                fuera = ((p.get("subbedInFor") or {}).get("athlete") or {})
                cambios.append({"min": ent, "s": s, "in": a.get("displayName", ""), "pin": str(a.get("id", "")),
                                "out": fuera.get("displayName", ""), "pout": str(fuera.get("id", ""))})
            m0 = 0 if tit else (ent or 90)
            m1 = sal if sal is not None else 90
            n = lambda k: int(st.get(k) or 0)
            jug.append({"pid": str(a.get("id", "")), "j": a.get("displayName", ""), "s": s, "pos": (p.get("position") or {}).get("abbreviation", ""),
                        "d": p.get("jersey", ""), "tit": tit, "min": max(1, m1 - m0), "g": n("totalGoals"), "a": n("goalAssists"),
                        "sh": n("totalShots"), "sot": n("shotsOnTarget"), "sv": n("saves"), "gc": n("goalsConceded"),
                        "y": n("yellowCards"), "r": n("redCards"), "pp": n("ownGoals")})
    est = {}
    for t in ((d.get("boxscore") or {}).get("teams") or []):
        s = lado.get(str((t.get("team") or {}).get("id")))
        if s:
            est[s] = {q["name"]: q.get("displayValue") for q in t.get("statistics") or []}
    col = {lado[str(c["team"]["id"])]: [c["team"].get("color"), c["team"].get("alternateColor")] for c in comp.get("competitors") or []}
    ven = (d.get("gameInfo") or {}).get("venue") or {}
    tarj.sort(key=lambda x: x["min"]); cambios.sort(key=lambda x: x["min"])
    return {"goles": goles, "ok": ok, "tarj": tarj, "cambios": cambios, "jug": jug, "est": est, "col": col, "formacion": formacion,
            "estadio": ven.get("fullName", ""), "ciudad": (ven.get("address") or {}).get("city", "")}


def resumenes() -> dict:
    try:
        return json.loads(RESUMENES.read_text(encoding="utf-8"))
    except Exception:
        return {}


def fetch_resumenes(df: pd.DataFrame, verbose: bool = True) -> int:
    """Trae de ESPN el resumen de cada partido jugado de la temporada que aún no está guardado (goleadoras, asistencias,
    tarjetas, cambios y cifras). Lo ya guardado no se vuelve a pedir. Si ESPN falla tres veces seguidas, se para."""
    import time
    R = resumenes()
    q = df[df.played & (pd.to_datetime(df.date, utc=True) >= pd.Timestamp(INICIO, tz="UTC"))]
    nuevos = fallos = 0
    for ev in q.itertuples():
        k = str(ev.id)
        if k in R and "formacion" in R[k]:   # los de antes del 18/12/2026 se piden una vez más, por el sistema de cada equipo
            continue
        try:
            d = _get(f"{API}/summary?event={k}")
            x = _resumen(d, {"hg": ev.hg, "ag": ev.ag})
            fallos = 0
        except Exception as ex:
            fallos += 1
            if verbose:
                print(f"  resumen {k}: {ex}")
            if fallos >= 3:
                break
            continue
        if x and (x["jug"] or x["goles"] or not (ev.hg or ev.ag)):
            R[k] = x
            nuevos += 1
        time.sleep(0.3)
    if nuevos:
        RESUMENES.write_text(json.dumps(R, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    if verbose:
        print(f"[liga F] resúmenes de ESPN: {nuevos} nuevos, {len(R)} guardados")
    return nuevos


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
    """Panel de Liga F con la estructura de Primera (17/12/2026): ver ligaf_panel."""
    from . import ligaf_panel
    return ligaf_panel.build()
