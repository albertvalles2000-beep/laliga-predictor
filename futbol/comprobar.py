"""Comprobaciones de lo que se publica: que cada dato esté al día y que cada número cuadre.

Se ejecuta en cada refresco y deja el resultado en data/comprobaciones.json. Cada comprobación devuelve
avisos de dos niveles: «error» (algo publicado es falso o incoherente y hay que corregirlo antes de
republicar) y «aviso» (algo merece una mirada: dato viejo, diferencia grande con el mercado).
"""
from __future__ import annotations

import json
import sqlite3
from itertools import zip_longest

import pandas as pd
import requests

from . import config

ROOT = config.ROOT
DBS = {"Primera": ROOT / "data" / "futbol.db", "Segunda": ROOT / "data" / "segunda" / "futbol.db"}
ESPN = {"Primera": "esp.1", "Segunda": "esp.2"}
UA = {"User-Agent": "laliga-predictor (uso personal; comprobaciones)"}
OUT = ROOT / "data" / "comprobaciones.json"


def _matches(path) -> pd.DataFrame:
    with sqlite3.connect(path) as con:
        m = pd.read_sql("SELECT * FROM matches", con)
    m["date"] = pd.to_datetime(m.date)
    m["played"] = m.played.astype(bool)
    return m


def _table(m: pd.DataFrame) -> dict:
    season = m[m.played].season.max()
    st = {}
    for r in m[m.played & (m.season == season)].itertuples():
        for t, gf, ga in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
            d = st.setdefault(t, [0, 0])
            d[0] += 1
            d[1] += 3 if gf > ga else (1 if gf == ga else 0)
    return st


def lee_dict(p) -> dict:
    """Un JSON que es un objeto; vacío si no está o no se lee."""
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def standings(out: list) -> None:
    """Nuestra clasificación (calculada con los resultados) frente a la de ESPN, equipo a equipo."""
    from .teams import canonical
    for lg, path in DBS.items():
        if not path.exists():
            continue
        ours = _table(_matches(path))
        try:
            js = requests.get(f"https://site.api.espn.com/apis/v2/sports/soccer/{ESPN[lg]}/standings", headers=UA, timeout=30).json()
            entries = js["children"][0]["standings"]["entries"]
        except Exception as ex:
            out.append(("aviso", lg, f"No se pudo leer la clasificación de ESPN para comparar ({ex})."))
            continue
        bad = []
        for en in entries:
            S = {s["name"]: s.get("value") for s in en["stats"]}
            t = canonical(en["team"]["displayName"])
            pj, pts = int(S.get("gamesPlayed") or 0), int(S.get("points") or 0)
            o = ours.get(t)
            if o is None:
                bad.append(f"{en['team']['displayName']} (no lo encontramos en nuestra tabla)")
            elif (o[0], o[1]) != (pj, pts):
                # si ESPN va un partido por delante es que falta cargar un resultado
                bad.append(f"{t}: nosotros {o[0]} PJ / {o[1]} pts, ESPN {pj} PJ / {pts} pts")
        if bad:
            out.append(("error", lg, "Clasificación distinta de la oficial: " + "; ".join(bad[:6]) + ("…" if len(bad) > 6 else "")))
        else:
            out.append(("ok", lg, f"Clasificación igual que la de ESPN ({len(entries)} equipos)."))


def missing_results(out: list) -> None:
    """Partidos que ya deberían haber terminado y siguen sin resultado (saldrían como «por jugar»)."""
    now = pd.Timestamp.now(tz="Europe/Madrid").tz_localize(None)
    for lg, path in DBS.items():
        if not path.exists():
            continue
        m = _matches(path)
        t = m.time.fillna("00:00") if "time" in m else "00:00"
        ko = pd.to_datetime(m.date.dt.strftime("%Y-%m-%d") + " " + t, errors="coerce")
        late = m[~m.played & (ko < now - pd.Timedelta(hours=2, minutes=30)) & (ko > now - pd.Timedelta(days=10))]
        if len(late):
            out.append(("error", lg, "Sin resultado cargado: " + ", ".join(f"{r.home}-{r.away}" for r in late.itertuples())))
        old = m[~m.played & (ko <= now - pd.Timedelta(days=10)) & (m.season == m.season.max())]
        if len(old):
            out.append(("ok", lg, "Aplazados sin fecha nueva (no salen en el panel hasta que la tengan): "
                        + ", ".join(f"{r.home}-{r.away} ({r.date:%d/%m})" for r in old.itertuples())))


def probabilities(out: list) -> None:
    """Coherencia interna de la última predicción de cada partido pendiente."""
    for lg, path in DBS.items():
        if not path.exists():
            continue
        with sqlite3.connect(path) as con:
            run = pd.read_sql("SELECT run_id FROM runs WHERE kind='live' ORDER BY created_at DESC LIMIT 1", con)
            if run.empty:
                continue
            c = pd.read_sql("SELECT match_id, market, outcome, prob FROM catalog WHERE run_id=?", con, params=(run.run_id.iloc[0],))
        errs = []
        for mid, g in c.groupby("match_id"):
            P = {(r.market, r.outcome): r.prob for r in g.itertuples()}
            x = [P.get(("1X2", k)) for k in "1X2"]
            if None in x or abs(sum(x) - 1) > 0.01:
                errs.append(f"{mid}: 1X2 no suma 1")
                continue
            if any(not 0 <= v <= 1 for v in g.prob):
                errs.append(f"{mid}: probabilidades fuera de 0-1")
            for (mk, oc), v in P.items():   # pares complementarios
                pair = {"sí": "no", "más": "menos"}.get(oc)
                if pair and (mk, pair) in P and abs(v + P[(mk, pair)] - 1) > 0.01:
                    errs.append(f"{mid}: {mk} no suma 1")
                    break
            d = P.get(("DOBLE", "1X"))
            if d is not None and abs(d - (x[0] + x[1])) > 0.02:
                errs.append(f"{mid}: doble oportunidad 1X distinta de 1+X")
            tots = [P.get((f"TOT{k}.5", "más")) for k in range(6)]
            tots = [v for v in tots if v is not None]
            if any(a < b - 1e-6 for a, b in zip(tots, tots[1:])):
                errs.append(f"{mid}: más de N goles no decrece con N")
        if errs:
            out.append(("error", lg, "Probabilidades incoherentes: " + "; ".join(errs[:6])))
        else:
            out.append(("ok", lg, f"Probabilidades coherentes en {c.match_id.nunique()} partidos (última predicción)."))


def vs_market(out: list, tol: float = 0.15) -> None:
    """Nuestro 1X2 frente al de las casas (sin margen). Una diferencia muy grande suele ser una baja o un
    dato que nos falta, o un error: se avisa para revisarlo antes de publicarlo como apuesta."""
    for lg, path in DBS.items():
        if not path.exists():
            continue
        m = _matches(path)
        with sqlite3.connect(path) as con:
            run = pd.read_sql("SELECT run_id FROM runs WHERE kind='live' ORDER BY created_at DESC LIMIT 1", con)
            if run.empty:
                continue
            c = pd.read_sql("SELECT match_id, outcome, prob FROM catalog WHERE run_id=? AND market='1X2'", con, params=(run.run_id.iloc[0],))
        up = m[~m.played].set_index("match_id")
        far = []
        for mid, g in c.groupby("match_id"):
            if mid not in up.index:
                continue
            r = up.loc[mid]
            od = [r.get(f"b365_{k}") if pd.notna(r.get(f"b365_{k}")) else r.get(f"bet_{k}") for k in "hda"]
            if any(pd.isna(o) or not o for o in od):
                continue
            imp = [1 / o for o in od]
            imp = [v / sum(imp) for v in imp]
            ours = [float(g[g.outcome == k].prob.iloc[0]) for k in "1X2"]
            dmax = max(abs(a - b) for a, b in zip(ours, imp))
            if dmax > tol:
                far.append(f"{r.home}-{r.away} (nosotros {'/'.join(f'{100 * v:.0f}' for v in ours)}, mercado {'/'.join(f'{100 * v:.0f}' for v in imp)})")
        if far:
            out.append(("aviso", lg, "Lejos del mercado, revisar bajas y datos: " + "; ".join(far)))


def freshness(out: list) -> None:
    """Edad de cada fuente que se enseña en los paneles."""
    now = pd.Timestamp.now()
    def age_h(p):
        return (now - pd.Timestamp.fromtimestamp(p.stat().st_mtime)).total_seconds() / 3600 if p.exists() else None
    for name, p, lim in (("Noticias de Primera", ROOT / "data" / "news.json", 6), ("Noticias de Segunda", ROOT / "data" / "segunda" / "news.json", 12),
                         ("Liga F", ROOT / "data" / "ligaf" / "partidos.json", 12), ("Lista de la quiniela", ROOT / "data" / "quiniela_oficial.json", 12)):
        a = age_h(p)
        if a is None:
            out.append(("aviso", name, "No hay datos guardados."))
        elif a > lim:
            out.append(("aviso", name, f"Datos de hace {a:.0f} h (límite {lim} h)."))
    try:
        items = json.loads((ROOT / "data" / "news.json").read_text(encoding="utf-8"))
        newest = max(x.get("date", "") for x in items)
        if newest and (now - pd.Timestamp(newest)).total_seconds() > 36 * 3600:
            out.append(("aviso", "Noticias", f"La noticia más reciente es del {newest[:16]}: puede que las fuentes no respondan."))
    except Exception:
        pass
    from . import report
    if not report.snapshot_is_current():
        out.append(("error", "Primera", "El panel no enseña la última predicción guardada: hay que regenerarlo con `report` (sin --rapido)."))


def convocatorias(out: list) -> None:
    """Partidos que empiezan pronto con la lista oficial publicada: previa y bajas frente a ella (futbol/convocatoria.py)."""
    import subprocess
    import sys
    for liga in ("1", "2"):
        r = subprocess.run([sys.executable, "-m", "futbol", "--liga", liga, "convocatoria", "--json"], cwd=ROOT,
                           capture_output=True, text=True, timeout=600)
        try:
            out.extend(tuple(x) for x in json.loads(r.stdout.strip().splitlines()[-1]))
        except (ValueError, IndexError):
            out.append(("aviso", "Convocatorias", f"No se pudo revisar la liga {liga}: {(r.stderr or r.stdout)[-200:]}"))


def bajas_sin_fuente(out: list) -> None:
    """Bajas registradas sin enlace a su fuente: no se pueden citar en una previa hasta confirmarlas."""
    for lg, path in (("Primera", ROOT / "data" / "bajas.json"), ("Segunda", ROOT / "data" / "segunda" / "bajas.json")):
        try:
            items = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        sin = [f"{b.get('jugador')} ({b.get('equipo')})" for b in items if not b.get("fuente")]
        if sin:
            out.append(("aviso", lg, "Bajas sin fuente, confírmalas con un enlace (`bajas add … --fuente`) o quítalas: " + "; ".join(sin)))
        elif items:
            out.append(("ok", lg, f"Las {len(items)} bajas registradas tienen su fuente."))


def bajas_repetidas(out: list) -> None:
    """La misma persona dos veces de baja con dos nombres («Cala» / «Àlex Calatrava», 23/12/2026): contaba doble."""
    from . import bajas as BJ
    from .teams import canonical
    hoy = pd.Timestamp.now(tz="Europe/Madrid").tz_localize(None).normalize()
    for lg, path in DBS.items():
        try:
            items = json.loads((path.parent / "bajas.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        activas = [b for b in items if BJ.sigue(b, hoy)]
        dobles = [f"{a['jugador']} y {b['jugador']} ({a['equipo']})"
                  for i, a in enumerate(activas) for b in activas[i + 1:]
                  if canonical(a["equipo"]) == canonical(b["equipo"])
                  and BJ.es_repetida(a["equipo"], a["jugador"], b["jugador"], path)]
        if dobles:
            out.append(("error", lg, "Bajas repetidas, son la misma persona (deja una con `bajas quitar … --motivo`): "
                        + "; ".join(dobles)))
        elif activas:
            out.append(("ok", lg, f"Ninguna baja repetida ({len(activas)})."))


# motivos de larga duración o vagos: una baja así que vence antes del próximo partido hay que volver a mirarla
_LARGA = ("no vuelve", "hasta 2027", "este ano", "larga duracion", "cruzado", "temporada", "fractura", "rotura", "operad")


def bajas_al_dia(out: list) -> None:
    """Las bajas, siempre al día (22/12/2026). Avisa de lo que hay que mirar a mano: (a) quien se retiró lesionado en
    los últimos 10 días y no tiene baja; (b) bajas que vencen antes de que su equipo vuelva a jugar y pueden seguir;
    (c) jugadores de baja que han jugado después. Lo ya mirado se silencia con `bajas descartar` (en (b), hasta que
    la baja vuelva a cambiar)."""
    from . import bajas as BJ, nombres
    from .teams import canonical
    hoy = pd.Timestamp.now(tz="Europe/Madrid").tz_localize(None).normalize()
    fc = lambda d: f"{d.day}/{d.month}"

    def lee(p):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []

    for lg, path in DBS.items():
        if not path.exists():
            continue
        base = path.parent
        m = _matches(path)
        info = m.set_index("match_id")
        items = lee(base / "bajas.json")
        from . import fichajes
        activas = fichajes.sin_idos([b for b in items if BJ.sigue(b, hoy)])
        de_baja = {(b["equipo"], BJ.norm(b["jugador"])) for b in activas}
        desc: dict = {}
        for d in lee(base / "bajas_descartes.json"):
            k = (d["equipo"], BJ.norm(d["jugador"]))
            desc[k] = max(desc.get(k, pd.Timestamp.min), pd.Timestamp(d["fecha"]))
        visto = lambda k, fecha: k in desc and desc[k] >= fecha
        rival = lambda r, t: nombres.el(r.away if r.home == t else r.home)
        with sqlite3.connect(path) as con:
            events = con.execute("SELECT event_id, match_id FROM espn_events").fetchall()
            jugado = pd.read_sql("SELECT match_id, team, player, minutes FROM player_stats WHERE minutes > 0", con)
        por_jugador: dict = {}   # (equipo, nombre completo) → partidos en los que ha jugado
        for x in jugado.itertuples():
            if x.match_id in info.index:
                por_jugador.setdefault((x.team, BJ.norm(x.player)), []).append((info.loc[x.match_id].date, x.match_id, x.minutes))
        cambio: dict = {}        # (equipo, nombre) → última alta o cambio en el historial
        try:
            lineas = (base / "bajas_hist.jsonl").read_text(encoding="utf-8").splitlines()
        except OSError:
            lineas = []
        for h in (json.loads(l) for l in lineas if l.strip()):
            if h.get("evento") in ("alta", "cambio"):
                k = (h["equipo"], BJ.norm(h["jugador"]))
                cambio[k] = max(cambio.get(k, pd.Timestamp.min), pd.Timestamp(h["t"]).normalize())
        # (a) lesionados en los últimos 10 días sin baja apuntada y que no han vuelto a jugar
        recientes = set(m[m.played & (m.date >= hoy - pd.Timedelta(days=10))].match_id)
        lesionados = []
        for ev, mid in events:
            if mid not in recientes:
                continue
            r = info.loc[mid]
            for k in lee_dict(base / "raw" / "espn" / f"sum_{ev}.json").get("keyEvents") or []:
                parts = k.get("participants") or []   # entra, sale
                if ((k.get("type") or {}).get("text") != "Substitution" or len(parts) < 2
                        or "because of an injury" not in (k.get("text") or "")):
                    continue
                t = canonical((k.get("team") or {}).get("displayName", ""))
                n = (parts[1].get("athlete") or {}).get("displayName") or ""
                key = (t, BJ.norm(n))
                if key in de_baja or visto(key, r.date) or any(v[0] > r.date for v in por_jugador.get(key, [])):
                    continue
                mn = (k.get("clock") or {}).get("displayValue") or ""
                lesionados.append((r.date, f"{t} · {n}: se retiró lesionado en el {mn} ante {rival(r, t)} ({fc(r.date)})"))
        lesionados = [x for _, x in sorted(lesionados, key=lambda v: v[0], reverse=True)]
        vencen, jugaron = [], []
        # (b) vencen antes del próximo partido y pueden seguir fuera
        pend = m[~m.played & (m.date >= hoy)].sort_values("date")
        for b in items:
            if not b.get("hasta"):
                continue
            t, fin = b["equipo"], pd.Timestamp(b["hasta"])
            q = pend[(pend.home == t) | (pend.away == t)]
            if q.empty:
                continue
            prox = q.date.iloc[0].normalize()
            if fin >= prox:
                continue
            key = (t, BJ.norm(b["jugador"]))
            # lo mirado días antes no vale para la víspera: a cuatro días del partido se vuelve a preguntar (30/12/2026)
            if visto(key, max(cambio.get(key, pd.Timestamp.min), pd.Timestamp(b.get("desde") or hoy), prox - pd.Timedelta(days=4))):
                continue
            motivo = BJ.norm(b.get("motivo"))
            if any(x in motivo for x in _LARGA) or (prox - fin).days <= 7:   # siete y no tres: muchas vencen «a final de mes» y su equipo juega el 3 o el 4 (30/12/2026)
                vencen.append(f"{t} · {b['jugador']}: la baja vence el {fc(fin)} y juega el {fc(prox)}; comprobar si sigue fuera")
        # (c) de baja y han jugado después de apuntarla (nombre completo, nunca el apellido solo)
        for b in activas:
            key = (b["equipo"], BJ.norm(b["jugador"]))
            desde = pd.Timestamp(b.get("desde") or hoy)
            tras = sorted(v for v in por_jugador.get(key, []) if v[0] > desde)
            if tras:
                fecha, mid, mins = tras[-1]
                if not visto(key, fecha):
                    jugaron.append(f"{b['equipo']} · {b['jugador']}: figura de baja y jugó {int(mins)}' ante "
                                 f"{rival(info.loc[mid], b['equipo'])} ({fc(fecha)})")
        tipos = [(lesionados, "se retiró lesionado sin baja", "se retiraron lesionados sin baja"),
                 (vencen, "baja vence antes de su partido", "bajas vencen antes de su partido"),
                 (jugaron, "de baja jugó", "de baja jugaron")]
        # en la lista entran alternados, para que un tipo no tape a los demás
        casos = [x for fila in zip_longest(*(L for L, _, _ in tipos)) for x in fila if x]
        if casos:
            n = len(casos)
            cuantos = ", ".join(f"{len(L)} {uno if len(L) == 1 else varios}" for L, uno, varios in tipos if L)
            out.append(("aviso", lg, f"Bajas al día: {n} {'caso' if n == 1 else 'casos'} por mirar a mano ({cuantos}): "
                        + "; ".join(casos[:12]) + (f"; y {n - 12} más" if n > 12 else "") + "."))
        else:
            out.append(("ok", lg, "Bajas al día: nada que mirar."))


def bajas_en_prensa(out: list) -> None:
    """Bajas que la prensa ya da y no están apuntadas, de los partidos de los próximos seis días (31/12/2026: Courtois,
    Berenguer y Nacho Vidal cayeron el mismo día y el refresco no decía nada). Cada liga va en su proceso: el detector lee la base de LIGA."""
    import os
    import subprocess
    import sys
    hace2 = str((pd.Timestamp.now() - pd.Timedelta(days=2)).date())
    for lg, liga in (("Primera", "1"), ("Segunda", "2")):
        try:
            r = subprocess.run([sys.executable, "-c", "import json; from futbol import detector_bajas as D; print(json.dumps(D.detecta(6), default=str))"],
                               cwd=ROOT, env={**os.environ, "LIGA": liga}, capture_output=True, text=True, timeout=180, check=True)
            casos = json.loads(r.stdout.strip().splitlines()[-1])
        except (subprocess.SubprocessError, ValueError, IndexError) as e:
            out.append(("aviso", lg, f"Bajas en la prensa sin mirar: el detector ha fallado ({type(e).__name__})."))
            continue
        pasan = [f"{x['equipo']} · {x['jugador']}" for x in casos if x["vale"]]
        resto = [f"{x['equipo']} · {x['jugador']} ({x['medios']} {'medio' if x['medios'] == 1 else 'medios'})" for x in casos
                 if not x["vale"] and x.get("ultima", "") >= hace2]
        if pasan or resto:
            partes = ([f"por apuntar: {'; '.join(pasan[:12])}"] if pasan else []) + ([f"por contrastar: {'; '.join(resto[:12])}"] if resto else [])
            out.append(("aviso", lg, f"Bajas en la prensa {'. '.join(partes)}. Mira `python -m futbol{' --liga 2' if liga == '2' else ''} detector-bajas`."))
        else:
            out.append(("ok", lg, "Bajas en la prensa: ninguna sin apuntar."))


def fichajes_al_dia(out: list) -> None:
    """Fichajes que la prensa ya da en tres medios (o un club en su web) y no están apuntados (22/12/2026)."""
    from . import detector_fichajes
    pasan = [x for x in detector_fichajes.detecta(8) if x["vale"]]
    if pasan:
        out.append(("aviso", "Mercado", f"Fichajes: {len(pasan)} por apuntar ({'; '.join(x['jugador'] for x in pasan[:12])}). "
                    "Mira `python -m futbol detector-fichajes`."))
    else:
        out.append(("ok", "Mercado", "Fichajes al día: nada por apuntar."))


def tarjetas(out: list) -> None:
    """Las tarjetas se contrastan con las actas de la RFEF (`python -m futbol [--liga 2] tarjetas`)."""
    for lg, path in (("Primera", ROOT / "data" / "actas" / "contraste.json"), ("Segunda", ROOT / "data" / "segunda" / "actas" / "contraste.json")):
        try:
            c = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            out.append(("aviso", lg, "Tarjetas sin contrastar con las actas de la RFEF: ejecuta `python -m futbol"
                        + (" --liga 2" if lg == "Segunda" else "") + " tarjetas`."))
            continue
        dias = (pd.Timestamp.now(tz="Europe/Madrid") - pd.Timestamp(c["hecho"])).days
        txt = (f"Tarjetas contrastadas con las actas de la RFEF hasta la jornada {max(c['jornadas'] or [0])}: "
               f"{len(c['ajustes'])} ajustes aplicados y {len(c['dudas'])} casos por mirar a mano.")
        if dias > 8:
            out.append(("aviso", lg, txt + f" El contraste tiene {dias} días: repítelo con `tarjetas`."))
        else:
            out.append(("ok", lg, txt))


def entrenadores_lista(out: list) -> None:
    """La lista de entrenadores corregidos a mano (`data/entrenadores_correcciones.json`): cada uno con su fuente, y
    aviso si la prensa posterior nombra a otro (la corrección se ha quedado vieja)."""
    from . import entrenadores
    try:
        fix = json.loads(entrenadores.FIX.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    try:
        pr = entrenadores.prensa()
    except Exception:
        pr = {}
    bien = []
    for t, n in fix.items():
        n = n if isinstance(n, dict) else {"entrenador": n}
        if not n.get("fuente"):
            out.append(("aviso", "Entrenadores", f"{t}: {n.get('entrenador')} está corregido a mano sin fuente; añade el enlace a la lista."))
            continue
        p = pr.get(t)
        if p and not set(entrenadores._norm(p["nombre"])) & set(entrenadores._norm(n["entrenador"])) and (p.get("ultima") or "") > (n.get("visto") or ""):
            out.append(("aviso", "Entrenadores", f"{t}: la lista dice {n['entrenador']}, pero la prensa del {p.get('ultima')} nombra a "
                        f"{p['nombre']} ({p.get('fuente')}). Revisa la corrección."))
            continue
        bien.append(f"{t} → {n['entrenador']}" + (" (interino)" if n.get("interino") else ""))
    if bien:
        out.append(("ok", "Entrenadores", "Corregidos a mano con fuente: " + "; ".join(bien) + "."))
    try:
        dud = sorted(t for t, e in entrenadores.cargar().items() if e.get("estado") == "sin confirmar")
    except Exception:
        dud = []
    if dud:
        out.append(("ok", "Entrenadores", f"Sin confirmar por la prensa reciente ({len(dud)}): " + ", ".join(dud) + "."))


def prepartidos_programados(out: list) -> None:
    """Cada partido de las próximas 72 horas con hora confirmada lleva su prepartido automático programado."""
    from . import prepartidos
    e = prepartidos.estado()
    for k in e["faltan"]:
        out.append(("aviso", "Prepartidos", f"Falta programar el prepartido automático del turno de las {prepartidos.madrid(k)} "
                    "(`python -m futbol prepartidos` dice cómo; skill prepartido-automatico)."))
    for k in e["sobran"]:
        out.append(("aviso", "Prepartidos", f"Sobra la tarea del turno {k}: ya no hay partido a esa hora (`python -m futbol prepartidos`)."))
    if not e["faltan"] and not e["sobran"]:
        out.append(("ok", "Prepartidos", f"{len(e['hechos'])} turnos programados en las próximas 72 horas."))
    r = prepartidos.estado_res()
    for k in r["faltan"]:
        out.append(("aviso", "Resultados", f"Falta programar el resultado automático del turno de las {prepartidos.madrid(k)} "
                    "(`python -m futbol prepartidos` dice cómo; skill prepartido-automatico)."))
    for k in r["sobran"]:
        out.append(("aviso", "Resultados", f"Sobra la tarea de resultado del turno {k} (`python -m futbol prepartidos`)."))


def apuestas_coherentes(out: list) -> None:
    """Las dos apuestas publicadas de cada partido por jugar no se contradicen (`picks.choque`): «la recomendada»
    frente a «con más cuota» (15/12/2026, Espanyol-Celta)."""
    from . import markets as mk, picks as pk
    for lg, path in DBS.items():
        con = sqlite3.connect(path)
        try:
            p = pd.read_sql("SELECT p.match_id, p.ptype, p.legs, p.created_at FROM picks p JOIN matches m USING(match_id) "
                            "WHERE p.kind='live' AND p.ptype IN ('recomendada','partido2') AND NOT COALESCE(m.played, 0)", con)
        finally:
            con.close()
        p = p.sort_values("created_at").groupby(["match_id", "ptype"]).tail(1)
        mal = []
        for mid, g in p.groupby("match_id"):
            d = {r.ptype: json.loads(r.legs) for r in g.itertuples()}
            if "recomendada" in d and "partido2" in d:
                r = (d["recomendada"][0]["market"], d["recomendada"][0]["outcome"])
                if any(pk.choque(r, (l["market"], l["outcome"])) for l in d["partido2"]):
                    mal.append(f"{mid.split('_', 1)[-1].replace('_', '-')} ({mk.label(*r)})")
        if mal:
            out.append(("error", lg, "Apuestas que se contradicen (la recomendada y la de más cuota): " + "; ".join(mal)
                        + ". Recalcula con `report` (sin --rapido)."))
        elif len(p):
            out.append(("ok", lg, f"Las apuestas de los {p.match_id.nunique()} partidos por jugar no se contradicen."))


def combinadas_sin_handicap(out: list) -> None:
    """Ninguna apuesta de varias selecciones (partido1-4, combinada1-4) de un partido por jugar lleva hándicap asiático:
    bet365 no deja combinarlo (19/12/2026, `picks.no_combinable`)."""
    from . import picks as pk
    for lg, path in DBS.items():
        con = sqlite3.connect(path)
        try:
            p = pd.read_sql("SELECT p.match_id, p.ptype, p.legs, p.created_at FROM picks p "
                            "WHERE p.kind='live' AND (p.ptype LIKE 'partido%' OR p.ptype LIKE 'combinada%')", con)
            jugados = set(pd.read_sql("SELECT match_id FROM matches WHERE COALESCE(played, 0)", con).match_id)
        finally:
            con.close()
        p = p.sort_values("created_at").groupby(["match_id", "ptype"], dropna=False).tail(1)
        mal = []
        for r in p.itertuples():
            legs = json.loads(r.legs)
            if len(legs) > 1 and any(pk.no_combinable(l["market"]) for l in legs) \
                    and not any(l.get("match_id") in jugados for l in legs):
                mal.append(f"{r.match_id or 'varios partidos'} ({r.ptype})")
        if mal:
            out.append(("error", lg, "Combinadas con hándicap asiático, que bet365 no deja combinar: " + "; ".join(mal)
                        + ". Recalcula con `report` (sin --rapido)."))
        else:
            out.append(("ok", lg, "Ninguna combinada por jugar lleva hándicap asiático."))


def nombres_partidos(out: list) -> None:
    """Informativo: jugadores a los que ESPN llama de dos maneras esta temporada (la web los une por su identificador)."""
    for lg, path in DBS.items():
        if not path.exists():
            continue
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as con:
            temp = con.execute("SELECT MAX(season) FROM matches WHERE played=1").fetchone()[0]
            ps = pd.read_sql("SELECT team, player, player_id FROM player_stats WHERE match_id LIKE ? AND player_id IS NOT NULL",
                             con, params=(f"{temp}%",))
        ps = ps.drop_duplicates()
        n = ps.groupby("player_id").player.nunique()
        x = ps[ps.player_id.isin(n[n > 1].index)]
        dos = [f"{' / '.join(f'«{v}»' for v in sorted(set(g.player)))} ({', '.join(sorted(set(g.team)))})"
               for _, g in x.groupby("player_id")]
        texto = (f"Un jugador con dos nombres en ESPN, unido por su identificador: {len(dos)} ({'; '.join(dos)})."
                 if dos else "Ningún jugador con dos nombres en ESPN.")
        out.append(("ok", lg, texto))


def cronicas_al_dia(out: list) -> None:
    """Crónicas escritas con una cifra que ESPN ha corregido después: se rehacen con su revisor (24/12/2026)."""
    from .analyst import cifras_partido
    for lg, base in (("Primera", ROOT / "data"), ("Segunda", ROOT / "data" / "segunda")):
        m = _matches(base / "futbol.db").set_index("match_id")
        con, malas = 0, []
        for p in sorted((base / "cronicas").glob("*.json")):
            antes = lee_dict(p).get("cifras")
            if not antes or p.stem not in m.index:
                continue
            con += 1
            r = m.loc[p.stem]
            ahora = cifras_partido(r)
            dif = [f"{k} {'-'.join(map(str, antes[k]))} → {'-'.join(map(str, ahora[k]))}"
                   for k in ahora if k in antes and antes[k] != ahora[k]]
            if dif:
                malas.append(f"{r.home} - {r.away} ({', '.join(dif)})")
        if malas:
            out.append(("aviso", lg, "Crónicas con cifras que ESPN ha corregido; si el texto las nombra, se rehace "
                                     "(`revisar-cronica`): " + "; ".join(malas)))
        elif con:
            out.append(("ok", lg, f"Las cifras de las {con} crónicas con registro son las de ahora."))


def sincronia(out: list) -> None:
    """Cada dato, igual en todas las páginas publicadas y en todos sus sitios (futbol/sincronia.py)."""
    from . import sincronia as S
    S.comprobar(out)


def run(verbose: bool = True) -> list:
    out: list = []
    for f in (missing_results, standings, probabilities, vs_market, freshness, bajas_sin_fuente, bajas_repetidas, bajas_al_dia, bajas_en_prensa, fichajes_al_dia, tarjetas, entrenadores_lista, convocatorias, prepartidos_programados, apuestas_coherentes, combinadas_sin_handicap, nombres_partidos, cronicas_al_dia, sincronia):
        try:
            f(out)
        except Exception as ex:
            out.append(("aviso", f.__name__, f"La comprobación falló: {ex}"))
    OUT.write_text(json.dumps({"hecho": pd.Timestamp.now(tz="Europe/Madrid").isoformat(),
                               "resultados": [{"nivel": a, "donde": b, "texto": c} for a, b, c in out]},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    if verbose:
        for a, b, c in out:
            print(f"{ {'error': '✗', 'aviso': '!', 'ok': '✓'}[a] } [{b}] {c}")
        n = sum(1 for a, _, _ in out if a == "error")
        print(f"\n{n} errores · {sum(1 for a, _, _ in out if a == 'aviso')} avisos")
    return out
