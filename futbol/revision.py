"""Revisión independiente de una previa antes de sellarla: quien revisa no es quien escribe.

1. `python -m futbol [--liga 2] revisar "<id>" <previa.json>` prepara el paquete del revisor
   (data/revisiones/<id>__paquete.md): la previa, las tesis y los hechos de referencia (resultados en todas las
   competiciones, clasificación, entrenador, convocatoria y bajas, sanciones, árbitro, prensa con enlace) y la ruta
   del dossier completo. No lleva el razonamiento del autor.
2. Un agente nuevo (skill revisor-previa) lee solo el paquete, saca cada afirmación de hecho y la contrasta.
   Devuelve un veredicto JSON.
3. `python -m futbol [--liga 2] revision "<id>" <veredicto.json> --previa <previa.json>` lo guarda ligado al texto
   exacto de la previa (huella sha256).
4. `analisis` no sella si no hay una revisión de ESE texto sin afirmaciones «falso» ni «sin_fuente».
   Excepción (partido a punto de empezar): `analisis ... --sin-revision "<motivo>"`, que queda escrito en la previa.
"""
from __future__ import annotations

import hashlib
import json

import pandas as pd

from . import config, db

DIR = config.DATA_DIR / "revisiones"
ESTADOS = {"ok", "falso", "sin_fuente", "opinion"}
TIPOS = {"baja", "once", "resultado", "racha", "clasificacion", "estadistica", "entrenador", "arbitro", "sancion",
         "declaracion", "calendario", "otro"}


def huella(doc: dict) -> str:
    """Huella del texto que se publica (previa + tesis), sin campos calculados."""
    base = {"previa": doc.get("previa", ""),
            "tesis": [{k: t.get(k) for k in ("texto", "stat", "op", "valor")} for t in doc.get("tesis", [])]}
    return hashlib.sha256(json.dumps(base, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _partido(match_id: str):
    m = db.load_matches()
    r = m[m.match_id == match_id]
    if r.empty:
        raise ValueError(f"No encuentro el partido {match_id}")
    return m, r.iloc[0]


def _resultados(team: str, n: int = 10) -> list[str]:
    try:
        from . import todas
        p = todas.partidos(team).sort_values("date").tail(n)
    except Exception as ex:
        return [f"(sin datos de todas las competiciones: {ex})"]
    out = []
    for x in p.itertuples():
        lugar = "en casa ante" if x.home else "fuera ante"
        res = "G" if x.gf > x.ga else ("E" if x.gf == x.ga else "P")
        extra = f" (penaltis {x.pf}-{x.pa})" if x.pf is not None and x.pf == x.pf else ""
        ronda = "" if x.comp == "Liga" else f" · {x.ronda}"
        out.append(f"{pd.Timestamp(x.date):%d/%m} {x.comp}{ronda}: {lugar} {x.rival} {x.gf}-{x.ga} {res}{extra}")
    return out


def _clasificacion(m: pd.DataFrame, fecha: pd.Timestamp) -> pd.DataFrame:
    season = m.season.max()
    pl = m[(m.season == season) & m.played & (m.date < fecha)]
    rows = {}
    for x in pl.itertuples():
        for t, gf, ga, casa in ((x.home, x.fthg, x.ftag, True), (x.away, x.ftag, x.fthg, False)):
            d = rows.setdefault(t, dict(equipo=t, pj=0, pts=0, g=0, e=0, p=0, gf=0, gc=0, pts_casa=0, pts_fuera=0))
            pts = 3 if gf > ga else (1 if gf == ga else 0)
            d["pj"] += 1; d["pts"] += pts; d["gf"] += gf; d["gc"] += ga
            d["g" if gf > ga else ("e" if gf == ga else "p")] += 1
            d["pts_casa" if casa else "pts_fuera"] += pts
    t = pd.DataFrame(rows.values())
    t["dg"] = t.gf - t.gc
    t = t.sort_values(["pts", "dg", "gf"], ascending=False).reset_index(drop=True)
    t["pos"] = t.index + 1
    return t


def _proximos(team: str, n: int = 3) -> list[str]:
    """Próximos partidos en liga, Copa y Europa (calendarios públicos de ESPN)."""
    from . import todas
    from .context import ESPN, _get
    tid = todas.ids().get(team)
    if not tid:
        return ["(sin id de ESPN)"]
    evs = []
    for lg, nombre in ((config.ESPN_LEAGUE, "Liga"), ("esp.copa_del_rey", "Copa"), ("uefa.champions", "Champions"),
                       ("uefa.europa", "Europa League"), ("uefa.europa.conf", "Conference")):
        d = _get(f"{ESPN}/{lg}/teams/{tid}/schedule?fixture=true", f"espn_fix_{lg}_{tid}.json", 6 * 3600)
        for e in (d or {}).get("events", []):
            c = e["competitions"][0]
            if (c.get("status") or {}).get("type", {}).get("completed"):
                continue
            k = pd.Timestamp(e["date"]).tz_convert("Europe/Madrid")
            if k < pd.Timestamp.now(tz="Europe/Madrid") - pd.Timedelta(hours=3):
                continue
            ts = {x["homeAway"]: x["team"]["displayName"] for x in c["competitors"]}
            evs.append((k, f"{k:%a %d/%m %H:%M} {nombre}: {ts.get('home')} - {ts.get('away')}"))
    return [x for _, x in sorted(evs)[:n]] or ["(sin partidos programados en ESPN)"]


def _goles_ultimos(team: str, n: int = 2) -> list[str]:
    """Goles (minuto, autor, cómo) de sus últimos partidos, de la narración de ESPN."""
    from . import todas
    from .context import ESPN, _get
    tid = todas.ids().get(team)
    if not tid:
        return []
    y = todas._season_start()
    d = _get(f"{ESPN}/all/teams/{tid}/schedule?season={y}", f"espn_sched_{tid}_{y}.json", 6 * 3600)
    done = [e for e in (d or {}).get("events", []) if ((e["competitions"][0].get("status") or {}).get("type") or {}).get("completed")]
    done.sort(key=lambda e: e["date"])
    out = []
    for e in done[-n:]:
        s = _get(f"{ESPN}/all/summary?event={e['id']}", f"espn_sumall_{e['id']}.json", None)
        goles = []
        for k in (s or {}).get("keyEvents", []):
            tipo = (k.get("type") or {}).get("text", "")
            if "Goal" in tipo or tipo == "Penalty - Scored" or "Own Goal" in tipo:
                goles.append(f"{(k.get('clock') or {}).get('displayValue', '')} {(k.get('text') or tipo)[:150]}")
        out.append(f"{pd.Timestamp(e['date']):%d/%m} {e.get('name', '')}: " + (" | ".join(goles) or "sin goles"))
    return out


def _tabla_espn() -> dict:
    """Clasificación oficial de ESPN (con los desempates de LaLiga): equipo → (puesto, pts, pj)."""
    from .context import _get
    from .teams import canonical
    d = _get(f"https://site.api.espn.com/apis/v2/sports/soccer/{config.ESPN_LEAGUE}/standings", f"espn_tabla_{config.ESPN_LEAGUE}.json", 1800)
    out = {}
    try:
        for en in d["children"][0]["standings"]["entries"]:
            S = {x["name"]: x.get("value") for x in en["stats"]}
            out[canonical(en["team"]["displayName"])] = (int(S.get("rank") or 0), int(S.get("points") or 0), int(S.get("gamesPlayed") or 0))
    except (KeyError, IndexError, TypeError):
        pass
    return out


def paquete(match_id: str, doc: dict) -> str:
    from . import convocatoria as C
    m, r = _partido(match_id)
    L, V = r.home, r.away
    out = [f"# Paquete de revisión · {L} - {V} · {r.date:%d/%m/%Y}", "",
           "Solo esto y las fuentes enlazadas. No tienes el razonamiento de quien escribió la previa.", "",
           "## 1. Texto a revisar", "", doc.get("previa", ""), "", "### Tesis"]
    for i, t in enumerate(doc.get("tesis", []), 1):
        out.append(f"{i}. {t.get('texto')}  (`{t.get('stat')} {t.get('op')} {t.get('valor')}`, confianza {t.get('confianza')})")
    out += ["", "## 2. Hechos de referencia", "", "### Resultados de la temporada (todas las competiciones, ESPN)"]
    for t in (L, V):
        out.append(f"- **{t}**")
        out += [f"  - {x}" for x in _resultados(t)]
    out += ["", "### Próximos partidos (todas las competiciones, ESPN)"]
    for t in (L, V):
        try:
            out.append(f"- {t}: " + " · ".join(_proximos(t)))
        except Exception as ex:
            out.append(f"- {t}: (no disponible: {ex})")
    out += ["", "### Goles de sus dos últimos partidos (minuto y autor, narración de ESPN, en inglés)"]
    for t in (L, V):
        try:
            out += [f"- {t} · {x}" for x in _goles_ultimos(t)]
        except Exception as ex:
            out.append(f"- {t}: (no disponible: {ex})")
    try:
        te = _tabla_espn()
        if te:
            out += ["", "### Clasificación oficial ahora (ESPN, con los desempates de LaLiga): manda sobre la calculada"]
            for t in (L, V):
                if t in te:
                    out.append(f"- {t}: {te[t][0]}.º · {te[t][1]} pts en {te[t][2]}")
    except Exception:
        pass
    try:
        cl = _clasificacion(m, r.date)
        out += ["", f"### Clasificación calculada con los resultados ({len(cl)} equipos; el orden de empatados puede no ser el oficial)"]
        for t in (L, V):
            x = cl[cl.equipo == t]
            if not x.empty:
                x = x.iloc[0]
                out.append(f"- {t}: {x.pos}.º · {x.pts} pts en {x.pj} ({x.g}G {x.e}E {x.p}P) · goles {int(x.gf)}-{int(x.gc)} · "
                           f"puntos en casa {x.pts_casa}, fuera {x.pts_fuera}")
        n = len(cl)
        zona = cl[cl.pos.isin([1, 2, 4, 6, n - 3, n - 2])][["pos", "equipo", "pts"]]
        out.append("- Referencias: " + ", ".join(f"{p}.º {e} {pt}" for p, e, pt in zona.itertuples(index=False)))
    except Exception as ex:
        out.append(f"(clasificación no disponible: {ex})")
    try:
        from . import entrenadores
        out += ["", "### Entrenadores"]
        for t in (L, V):
            e = entrenadores.de(t) or {}
            out.append(f"- {t}: {e.get('entrenador', 'sin dato')}" + (f" (desde {e['desde']})" if e.get("desde") else ""))
    except Exception:
        pass
    try:
        from . import sanciones
        st = sanciones.status()
        out += ["", "### Sanciones (calculadas con las tarjetas de liga; pueden fallar si un ciclo se reinicia o se recurre)"]
        for t in (L, V):
            s = st.get(t, {})
            sa = ", ".join(f"{x['jugador']} ({x['motivo']})" for x in s.get("sancionados", [])) or "ninguno"
            ap = ", ".join(f"{x['jugador']} ({x['amarillas']})" for x in s.get("apercibidos", [])) or "ninguno"
            out.append(f"- {t} · sancionados: {sa} · apercibidos: {ap}")
    except Exception:
        pass
    out += C.markdown(C.resumen(L, V, r.date), L, V)
    try:
        from . import news
        df = news.load()
        d = pd.to_datetime(df.date)
        sel = df[df.team.isin([L, V]) & (d >= r.date - pd.Timedelta(days=7)) & (d <= r.date + pd.Timedelta(hours=23))]
        sel = sel.drop_duplicates("link").sort_values("date", ascending=False)
        txt = sel.title + " " + sel.summary.fillna("")
        bajas = sel[txt.str.contains(C.PRENSA)].head(40)
        resto = sel[~sel.link.isin(bajas.link)].head(25)
        for titulo, grupo in (("### Prensa sobre lesiones, listas, sanciones y descartes (7 días)", bajas),
                              ("### Resto de la prensa reciente", resto)):
            out += ["", titulo]
            for x in grupo.itertuples():
                out.append(f"- {str(x.date)[:16]} · {x.source} · {x.title} — {str(x.summary)[:220]} — {x.link}")
    except Exception as ex:
        out.append(f"(prensa no disponible: {ex})")
    dossier = config.DATA_DIR / "dossiers" / f"{match_id}.md"
    out += ["", "## 3. Dossier completo del motor (estadística, estilo, árbitro, lectura)",
            f"{dossier}" + ("" if dossier.exists() else " (no existe: genera con `dossier`)")]
    DIR.mkdir(parents=True, exist_ok=True)
    path = DIR / f"{match_id}__paquete.md"
    path.write_text("\n".join(out), encoding="utf-8")
    return str(path)


def validar(v: dict) -> list[str]:
    errs = []
    af = v.get("afirmaciones")
    if not isinstance(af, list) or not af:
        return ["el veredicto no trae 'afirmaciones'"]
    for i, a in enumerate(af, 1):
        if a.get("estado") not in ESTADOS:
            errs.append(f"afirmación {i}: estado debe ser uno de {sorted(ESTADOS)}")
        if a.get("estado") == "ok" and not a.get("fuente"):
            errs.append(f"afirmación {i}: un «ok» necesita la fuente que lo confirma")
        if not a.get("texto"):
            errs.append(f"afirmación {i}: falta el texto")
    return errs


def guardar(match_id: str, veredicto: dict, doc: dict) -> str:
    errs = validar(veredicto)
    if errs:
        raise ValueError("; ".join(errs))
    v = {**veredicto, "match_id": match_id, "huella": huella(doc), "hecha": pd.Timestamp.now(tz="UTC").isoformat()}
    DIR.mkdir(parents=True, exist_ok=True)
    path = DIR / f"{match_id}__{v['hecha'][:19].replace(':', '')}.json"
    path.write_text(json.dumps(v, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(path)


def bloqueantes(v: dict) -> list[dict]:
    return [a for a in v.get("afirmaciones", []) if a.get("estado") in ("falso", "sin_fuente")]


def vigente(match_id: str, doc: dict) -> tuple[bool, str]:
    """¿Hay una revisión de este texto exacto sin afirmaciones falsas ni sin fuente?"""
    h = huella(doc)
    revs = []
    for f in sorted(DIR.glob(f"{match_id}__*.json")):
        try:
            v = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if v.get("huella") == h:
            revs.append(v)
    if not revs:
        return False, ("No hay revisión de este texto. Prepara el paquete con `revisar`, pasa la revisión con un agente "
                       "nuevo (skill revisor-previa) y guárdala con `revision`. Cualquier cambio en el texto pide revisarlo otra vez.")
    b = bloqueantes(revs[-1])
    if b:
        return False, "La revisión encontró afirmaciones que no se sostienen:\n- " + "\n- ".join(
            f"[{a['estado']}] {a['texto']}" + (f" → {a['correccion']}" if a.get("correccion") else "") for a in b)
    n = len(revs[-1]["afirmaciones"])
    return True, f"Revisada: {n} afirmaciones comprobadas, ninguna falsa ni sin fuente."
