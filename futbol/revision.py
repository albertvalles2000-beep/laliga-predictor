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
         "declaracion", "calendario", "otro", "gol", "tarjeta", "cambio", "prevision", "tesis"}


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


def paquete(match_id: str, doc: dict, avisos: list | None = None) -> str:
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
        te = _tabla_espn()
        if len(te) == n:   # las referencias, de la oficial: la calculada se queda atrás mientras se juega la jornada
            por = {v[0]: (t, v[1]) for t, v in te.items()}
            out.append("- Referencias (oficial, ahora): " + ", ".join(f"{p}.º {por[p][0]} {por[p][1]}" for p in (1, 2, 4, 6, n - 3, n - 2) if p in por))
        else:
            zona = cl[cl.pos.isin([1, 2, 4, 6, n - 3, n - 2])][["pos", "equipo", "pts"]]
            out.append("- Referencias (calculada): " + ", ".join(f"{p}.º {e} {pt}" for p, e, pt in zona.itertuples(index=False)))
    except Exception as ex:
        out.append(f"(clasificación no disponible: {ex})")
    try:
        from . import entrenadores
        out += ["", "### Entrenadores"]
        for t in (L, V):
            e = entrenadores.de(t) or {}
            est = {"confirmado": "confirmado por la prensa reciente", "prensa": f"según la prensa ({e.get('fuente')}); Wikidata daba a {e.get('antes') or 'nadie'}",
                   "corregido": f"apuntado a mano con fuente ({e.get('fuente')}){'; interino' if e.get('interino') else ''}; antes figuraba {e.get('antes') or 'nadie'}",
                   "sin confirmar": "SIN CONFIRMAR: Wikidata lo da, la prensa reciente no lo nombra; compruébalo antes de darlo por bueno"}.get(e.get("estado"), "")
            out.append(f"- {t}: {e.get('entrenador', 'sin dato')}" + (f" (desde {e['desde']})" if e.get("desde") else "") + (f" — {est}" if est else ""))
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
        try:                                           # contraste con las actas del Comité de Disciplina (futbol/actas.py)
            from . import actas
            c = actas.contraste()
            if c["jornadas"]:
                out.append(f"- El recuento está contrastado con las actas de la RFEF hasta la jornada {max(c['jornadas'])}"
                           + (f" (faltan las de las jornadas {', '.join(map(str, c['sin_acta']))})" if c["sin_acta"] else "")
                           + "; lo posterior sale solo de ESPN.")
                for d in c["dudas"]:
                    if d["equipo"] in (L, V):
                        out.append(f"  - Por mirar, jornada {d['jornada']}: {d['jugador']} ({d['equipo']}), {d['tipo']} · {d.get('fuente') or ''}")
                for x in c["suspensiones"]:
                    if x.get("equipo") in (L, V):
                        out.append(f"  - Acta de la jornada {x['jornada']}: {x['alias'] or x['nombre']} ({x['equipo']}), {x['motivo'][:90]} · {x['fuente']}")
        except Exception:
            pass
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
    if avisos is not None:
        from . import hechos
        out += ["", "## 4. Avisos del comprobador automático",
                "Un programa que busca frases con forma conocida (rachas, descanso, calendario, clasificación, cifras por 90', "
                "guion) y las compara con los datos. No entiende el texto y puede equivocarse: comprueba tú cada aviso, y no "
                "des por bueno lo que no avisa."] + hechos.markdown(avisos)
    DIR.mkdir(parents=True, exist_ok=True)
    path = DIR / f"{match_id}__paquete.md"
    path.write_text("\n".join(out), encoding="utf-8")
    return str(path)


def huella_cronica(doc: dict) -> str:
    """Huella del texto de la crónica que se publica."""
    base = {k: doc.get(k) for k in ("cronica", "veredicto", "acertamos", "fallamos")}
    return hashlib.sha256(json.dumps(base, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


_SIN_INTERES = ("Delay", "Kickoff", "Halftime", "Start 2nd Half", "End Regular Time", "First Half", "Second Half")


def _n(x, fmt="{:.0f}"):
    return "sin dato" if x is None or x != x else fmt.format(float(x))


def paquete_cronica(match_id: str, doc: dict) -> str:
    """Paquete para revisar una crónica: el texto y los hechos del partido (marcador, cronología, estadística oficial,
    onces) y lo que decíamos antes (probabilidades, previa y tesis con su resultado, lectura punto por punto)."""
    from . import analyst, convocatoria as C, espn
    m, r = _partido(match_id)
    if not bool(r.played):
        raise ValueError("El partido aún no tiene resultado.")
    L, V = r.home, r.away
    out = [f"# Paquete de revisión de la crónica · {L} - {V} · {r.date:%d/%m/%Y}", "",
           "Solo esto y las fuentes enlazadas. No tienes el razonamiento de quien escribió la crónica.", "",
           "## 1. Texto a revisar", "", doc.get("cronica", ""), "", f"**Veredicto sobre la lectura:** {doc.get('veredicto')}", "",
           "### Acertamos"] + [f"- {x}" for x in doc.get("acertamos", [])] + ["", "### Fallamos"] + [f"- {x}" for x in doc.get("fallamos", [])]
    out += ["", "## 2. Hechos del partido", "",
            f"- Marcador final: {L} {_n(r.fthg)} - {_n(r.ftag)} {V} · al descanso {_n(r.hthg)}-{_n(r.htag)} · jornada {_n(r.matchday)}"]
    ev = None
    try:
        ev = C._event(L, V, r.date)
        d = espn.summary(ev["id"], final=True) if ev else None
        out += ["", "### Cronología (ESPN, en inglés; el minuto es el de ESPN)"]
        for k in (d or {}).get("keyEvents", []):
            tipo = (k.get("type") or {}).get("text", "")
            if any(x in tipo for x in _SIN_INTERES):
                continue
            quien = ", ".join((p.get("athlete") or {}).get("displayName", "") for p in k.get("participants", []))
            out.append(f"- {(k.get('clock') or {}).get('displayValue', '')} · {tipo} · {(k.get('team') or {}).get('displayName', '')} · "
                       f"{(k.get('text') or quien)[:200]}")
        if not d:
            out.append("(sin resumen definitivo de ESPN)")
    except Exception as ex:
        out.append(f"(cronología no disponible: {ex})")
    out += ["", f"### Estadística oficial del partido ({L} / {V})",
            f"- Tiros: {_n(r.hs)} / {_n(r.as_)} · a puerta: {_n(r.hst)} / {_n(r.ast)} · córners: {_n(r.hc)} / {_n(r.ac)}",
            f"- Faltas: {_n(r.hf)} / {_n(r.af)} · amarillas: {_n(r.hy)} / {_n(r.ay)} · rojas: {_n(r.hr)} / {_n(r.ar)}",
            f"- Posesión del local: {_n(r.get('hposs'))} % · fueras de juego: {_n(r.get('hoff'))} / {_n(r.get('aoff'))} · "
            f"paradas: {_n(r.get('hsav'))} / {_n(r.get('asav'))} · xG: {_n(r.get('hxg'), '{:.2f}')} / {_n(r.get('axg'), '{:.2f}')}"]
    try:
        tb = db.load_table("team_box")
        tb = tb[tb.match_id == match_id].set_index("team")
        nombres = {"totalPasses": "pases", "accuratePasses": "pases buenos", "totalCrosses": "centros", "totalLongBalls": "balones largos",
                   "totalTackles": "entradas", "interceptions": "intercepciones", "totalClearance": "despejes", "blockedShots": "tiros bloqueados"}
        if L in tb.index and V in tb.index:
            out.append("- " + " · ".join(f"{n}: {_n(tb.loc[L].get(c))} / {_n(tb.loc[V].get(c))}" for c, n in nombres.items()))
            out.append(f"- Sistemas: {tb.loc[L].get('formation')} / {tb.loc[V].get('formation')}")
    except Exception:
        pass
    try:
        conv = C.oficial(L, V, r.date)
        if conv:
            out += ["", "### Onces y banquillo (ESPN)"]
            for t in (L, V):
                out.append(f"- **{t}** · once: {', '.join(conv[t]['once'])} · banquillo: {', '.join(conv[t]['banquillo'])}")
    except Exception:
        pass
    out += ["", "## 3. Lo que decíamos antes del partido"]
    try:
        from . import fuera
        p = fuera._nuestro_1x2(fuera._liga(), [match_id]).get(match_id)
        if p:
            out.append(f"- Probabilidades publicadas: {L} {100 * p[0]:.0f} % · empate {100 * p[1]:.0f} % · {V} {100 * p[2]:.0f} %")
    except Exception:
        pass
    try:
        prev = analyst.latest_pre_kickoff(m).get(match_id)
        if prev:
            out += ["", f"### Previa publicada (sellada {prev['created_at'][:16]})", "", prev.get("previa", ""), "", "### Tesis y cómo quedaron"]
            au = analyst.autopsy(m)
            au = au[au.match_id == match_id] if len(au) else au
            for x in au.itertuples():
                out.append(f"{x.n}. [{x.estado}] {x.tesis} (`{x.stat} {x.op} {x.valor}`, confianza {x.confianza:.2f}) · real: {x.real}")
        else:
            out.append("- No había previa sellada antes del inicio.")
    except Exception as ex:
        out.append(f"(previa no disponible: {ex})")
    try:
        from . import lectura
        Le = lectura.lectura(match_id)
        e = lectura.evaluate(match_id, Le) if Le else None
        if e:
            esp = sum(p_.get("p", 0.6) for p_ in e["puntos"])
            out += ["", f"### Lectura punto por punto: se cumplieron {sum(p_['ok'] for p_ in e['puntos'])} de {len(e['puntos'])} "
                        f"(se esperaban {esp:.1f})"]
            out += [f"- {'✓' if p_['ok'] else '✗'} {p_['punto']} · real {p_['real']} · probabilidad {100 * p_.get('p', 0.6):.0f} %" for p_ in e["puntos"]]
    except Exception as ex:
        out.append(f"(lectura no disponible: {ex})")
    try:
        from . import fuera
        cs = [c for c in fuera.cargar()["causas"] if c.get("match_id") == match_id]
        if cs:
            out += ["", "### Causas apuntadas de los fallos"]
            out += [f"- {c['clave']} · {c['categoria']}: {c['causa']} — {' '.join(c.get('fuentes') or [])}" for c in cs]
    except Exception:
        pass
    try:
        te = _tabla_espn()
        if te:
            out += ["", "## 4. Clasificación oficial ahora (ESPN; puede incluir partidos posteriores)"]
            out += [f"- {t}: {te[t][0]}.º · {te[t][1]} pts en {te[t][2]}" for t in (L, V) if t in te]
    except Exception:
        pass
    try:
        from . import fuera
        _, P = fuera.prensa(match_id, 0, 3)
        out += ["", "## 5. Prensa del día del partido y posteriores (titular, entradilla y enlace)"]
        for x in [x for x in P if x["momento"] != "antes"][:30]:
            out.append(f"- {x['fecha']} · {x['fuente']} · {x['titulo']} — {x['entradilla'][:220]} — {x['enlace']}")
    except Exception as ex:
        out.append(f"(prensa no disponible: {ex})")
    if ev:
        pbp = config.DATA_DIR / "raw" / "espn_pbp" / f"{ev['id']}.json"
        out += ["", "## 6. Narración completa jugada a jugada (para un detalle concreto: un remate, un contragolpe)",
                f"{pbp}" + ("" if pbp.exists() else " (no existe: en Segunda no hay narración)")]
    try:     # 20/12/2026: la crónica dice con palabras quién era favorito; los porcentajes solo van en las cajas
        from . import hechos
        av = hechos.avisos_porcentajes(doc.get("cronica", ""))
        out += ["", "## 7. Avisos del comprobador automático", "Un programa que busca frases con forma conocida; no entiende el texto."]
        out += hechos.markdown(av) if av else ["No ve porcentajes del 1 X 2, de ambos marcan ni de goles en el texto."]
    except Exception as ex:
        out.append(f"(comprobador no disponible: {ex})")
    DIR.mkdir(parents=True, exist_ok=True)
    path = DIR / f"{match_id}__cronica_paquete.md"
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


def huella_de(doc: dict, clase: str = "previa") -> str:
    return huella_cronica(doc) if clase == "cronica" else huella(doc)


def guardar(match_id: str, veredicto: dict, doc: dict, clase: str = "previa") -> str:
    errs = validar(veredicto)
    if errs:
        raise ValueError("; ".join(errs))
    v = {**veredicto, "match_id": match_id, "clase": clase, "huella": huella_de(doc, clase),
         "hecha": pd.Timestamp.now(tz="UTC").isoformat()}
    DIR.mkdir(parents=True, exist_ok=True)
    path = DIR / f"{match_id}__{'cronica_' if clase == 'cronica' else ''}{v['hecha'][:19].replace(':', '')}.json"
    path.write_text(json.dumps(v, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(path)


def bloqueantes(v: dict) -> list[dict]:
    return [a for a in v.get("afirmaciones", []) if a.get("estado") in ("falso", "sin_fuente")]


def vigente(match_id: str, doc: dict, clase: str = "previa") -> tuple[bool, str]:
    """¿Hay una revisión de este texto exacto sin afirmaciones falsas ni sin fuente?"""
    h = huella_de(doc, clase)
    revs = []
    for f in sorted(DIR.glob(f"{match_id}__*.json")):
        try:
            v = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if v.get("huella") == h:
            revs.append(v)
    if not revs:
        if clase == "cronica":
            return False, ("No hay revisión de este texto. Prepara el paquete con `revisar-cronica`, pasa la revisión con un "
                           "agente nuevo (skill revisor-cronica) y guárdala con `revision-cronica`. Cualquier cambio en el "
                           "texto pide revisarlo otra vez.")
        return False, ("No hay revisión de este texto. Prepara el paquete con `revisar`, pasa la revisión con un agente "
                       "nuevo (skill revisor-previa) y guárdala con `revision`. Cualquier cambio en el texto pide revisarlo otra vez.")
    b = bloqueantes(revs[-1])
    if b:
        return False, "La revisión encontró afirmaciones que no se sostienen:\n- " + "\n- ".join(
            f"[{a['estado']}] {a['texto']}" + (f" → {a['correccion']}" if a.get("correccion") else "") for a in b)
    n = len(revs[-1]["afirmaciones"])
    return True, f"Revisada: {n} afirmaciones comprobadas, ninguna falsa ni sin fuente."


# ---------------------------------------------------------------------------------------------------------------
# ¿Sirve el revisor? Errores de hecho que caza antes de publicar frente a los que llegan a publicarse.

ESCAPES = DIR / "escapes.json"
POSTERIORI = DIR / "a_posteriori.json"


def _leer(path, vacio):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return vacio


def _escribir(path, obj) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def escape(match_id: str, texto: str, tipo: str = "otro", fuente: str = "") -> dict:
    """Apunta un error de hecho de una previa YA publicada que se descubre después (al escribir la crónica, porque lo
    dice un lector, porque la prensa lo desmiente). Las bajas dadas a convocados se cuentan solas con la lista oficial."""
    if tipo not in TIPOS:
        raise ValueError("tipo desconocido; vale: " + ", ".join(sorted(TIPOS)))
    _partido(match_id)
    xs = _leer(ESCAPES, [])
    e = {"match_id": match_id, "texto": texto.strip(), "tipo": tipo, "fuente": fuente,
         "apuntado": pd.Timestamp.now(tz="UTC").isoformat()[:19]}
    xs.append(e)
    _escribir(ESCAPES, xs)
    return e


def _a_posteriori(d: dict, r, guardar: bool = True) -> list[str] | None:
    """Con el partido jugado: bajas que daba la previa a jugadores que estaban en la lista oficial (once o banquillo).
    None si no hay lista con la que comparar. Se calcula una vez por previa."""
    cache = _leer(POSTERIORI, {})
    k = d.get("sha256") or huella(d)
    if k in cache:
        return cache[k]
    from . import convocatoria
    try:
        if not convocatoria.oficial(r.home, r.away, r.date):
            return None
        texto = d.get("previa", "") + "\n" + "\n".join(t.get("texto", "") for t in d.get("tesis", []))
        errores, _ = convocatoria.comprobar_previa(r.home, r.away, r.date, texto)
    except Exception:
        return None
    uno = {}                                   # un error por jugador, aunque la previa lo repita en varias frases
    for e in errores:
        uno.setdefault(e.split(" (")[0], e)
    errores = list(uno.values())
    if guardar:
        cache = _leer(POSTERIORI, {})
        cache[k] = errores
        _escribir(POSTERIORI, cache)
    return errores


def balance(guardar: bool = True) -> dict:
    """Cifras del revisor en esta liga. Tres grupos de previas publicadas (la última anterior al inicio de cada
    partido jugado): «revisada» (con revisión limpia de su texto), «sin_revision» (sellada con prisa, sin revisar) y
    «anterior» (de antes de que existiera el revisor: la referencia con la que comparar)."""
    from . import analyst
    m = db.load_matches()
    jug = m[m.played == True].set_index("match_id")   # noqa: E712
    esc = _leer(ESCAPES, [])
    G = {g: {"previas": 0, "con_error": 0, "errores": 0, "sin_lista": 0, "detalle": []} for g in ("revisada", "sin_revision", "anterior")}
    pend = {"revisada": 0, "sin_revision": 0}
    for mid, d in analyst.latest_pre_kickoff(m).items():
        g = "revisada" if d.get("revision") else ("sin_revision" if d.get("sin_revision") else "anterior")
        if mid not in jug.index:
            if g in pend:
                pend[g] += 1
            continue
        r = jug.loc[mid]
        errs = _a_posteriori(d, r, guardar)
        man = [f"{e['texto']} ({e['tipo']})" for e in esc if e["match_id"] == mid]
        G[g]["previas"] += 1
        if errs is None:
            G[g]["sin_lista"] += 1
        todos = (errs or []) + man
        if todos:
            G[g]["con_error"] += 1
            G[g]["errores"] += len(todos)
            G[g]["detalle"].append({"partido": f"{r.home} - {r.away}", "fecha": str(r.date)[:10], "errores": todos})
    rondas, afirm, falsas, sin_fuente, cazadas = 0, 0, 0, 0, []
    cron = {"rondas": 0, "afirmaciones": 0, "paradas": 0}
    partidos = set()
    for f in sorted(DIR.glob("*__*.json")):
        v = _leer(f, {})
        if "afirmaciones" not in v:
            continue
        if v.get("clase") == "cronica":
            cron["rondas"] += 1
            cron["afirmaciones"] += len(v["afirmaciones"])
            cron["paradas"] += len(bloqueantes(v))
            continue
        rondas += 1
        partidos.add(v.get("match_id"))
        afirm += len(v["afirmaciones"])
        for a in bloqueantes(v):
            falsas += a["estado"] == "falso"
            sin_fuente += a["estado"] == "sin_fuente"
            cazadas.append({"partido": v.get("match_id"), "estado": a["estado"], "tipo": a.get("tipo", "otro"), "texto": a["texto"]})
    B = {"hecho": pd.Timestamp.now(tz="UTC").isoformat()[:19], "grupos": G, "pendientes": pend,
         "revisor": {"rondas": rondas, "partidos": len(partidos), "afirmaciones": afirm, "falsas": falsas,
                     "sin_fuente": sin_fuente, "cazadas": cazadas[-15:]}, "cronicas": cron}
    return B


def balance_md(B: dict, liga: str = "") -> list[str]:
    """El balance en frases (para la consola y el diario de aprendizaje)."""
    R, G = B["revisor"], B["grupos"]

    def grupo(g, nombre):
        x = G[g]
        if not x["previas"]:
            return f"- {nombre}: ninguna jugada todavía."
        s = f"- {nombre}: {x['errores']} errores publicados en {x['con_error']} de {x['previas']} previas"
        if x["sin_lista"]:
            s += f" ({x['sin_lista']} sin lista oficial con la que comparar)"
        return s + "."
    lin = [f"### {liga}" if liga else "", ""]
    if R["rondas"]:
        lin.append(f"Revisiones pasadas: {R['rondas']} (partidos: {R['partidos']}). {R['afirmaciones']} afirmaciones "
                   f"comprobadas ({R['afirmaciones'] / R['rondas']:.0f} por revisión), {R['falsas']} falsas y {R['sin_fuente']} "
                   "sin fuente paradas antes de publicar.")
    else:
        lin.append("El revisor aún no ha pasado ninguna revisión en esta liga.")
    c = B.get("cronicas") or {}
    if c.get("rondas"):
        lin.append(f"Crónicas: {c['rondas']} revisiones, {c['afirmaciones']} afirmaciones comprobadas y {c['paradas']} paradas antes de publicar.")
    lin += ["", "Errores de hecho que llegaron a publicarse (bajas dadas a quien estaba en la lista oficial, más los apuntados a mano):",
            grupo("revisada", "Con revisión"), grupo("sin_revision", "Selladas sin revisión por falta de tiempo"),
            grupo("anterior", "Antes del revisor (referencia)")]
    p = B["pendientes"]
    if p["revisada"] or p["sin_revision"]:
        lin.append(f"- Por jugar: {p['revisada']} revisadas y {p['sin_revision']} sin revisar.")
    det = [(g, d) for g in ("revisada", "sin_revision", "anterior") for d in G[g]["detalle"]]
    if det:
        lin += ["", "Detalle:"]
        for g, d in det[-12:]:
            for e in d["errores"]:
                lin.append(f"- {d['fecha']} {d['partido']} [{g.replace('_', ' ')}]: {e[:200]}")
    if R["cazadas"]:
        lin += ["", "Lo último que paró el revisor:"] + [f"- {c['partido']} · {c['estado']} ({c['tipo']}): {c['texto'][:160]}" for c in R["cazadas"][-8:]]
    return [x for i, x in enumerate(lin) if x or i]
