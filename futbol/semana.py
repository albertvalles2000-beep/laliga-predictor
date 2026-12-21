"""Resumen de la semana: los datos con los que se escribe el informe de los lunes.

`python -m futbol [--liga 2] semana [--dias 7]` junta, de los partidos jugados en esos días: el favorito frente al
resultado, la apuesta recomendada, las tesis de las previas, la lectura punto por punto frente a lo esperado, el
veredicto de las crónicas, las causas apuntadas de los fallos y el balance del revisor; y lo que queda pendiente
(previas, crónicas, bajas sin fuente, avisos de las comprobaciones). No escribe nada: solo cuenta."""
from __future__ import annotations

import json
import subprocess

import pandas as pd

from . import analyst, config, db, recap
from . import markets as mk


def _dec(v, n=1):
    return f"{v:.{n}f}".replace(".", ",")


def _seguro(f, defecto):
    try:
        return f()
    except Exception as ex:      # una sección que falla no tumba el resumen: se dice
        return {"error": str(ex)[:160]} if isinstance(defecto, dict) else defecto


def resumen(dias: int = 7) -> dict:
    from . import fuera, revision
    m = db.load_matches()
    ko = recap.kickoff_utc(m)
    now = pd.Timestamp.now(tz="UTC")
    liga = fuera._liga()
    jug = m[m.played & (ko >= now - pd.Timedelta(days=dias)) & (ko <= now)]
    mids = list(jug.match_id)
    R: dict = {"liga": liga, "dias": dias, "jugados": len(mids), "partidos": []}

    p1x2 = _seguro(lambda: fuera._nuestro_1x2(liga, mids), {})
    au = _seguro(lambda: analyst.autopsy(m), pd.DataFrame())
    au = au[au.match_id.isin(mids) & au.estado.isin(["acierto", "fallo"])] if len(au) else au
    le = pd.DataFrame()
    if mids:
        from .lectura import LECTURA_VERSION
        ph = ",".join("?" * len(mids))
        le = _seguro(lambda: db.query(f"SELECT match_id, ok, p FROM lectura_eval WHERE tipo <> '_sin_lectura' AND ok IS NOT NULL "
                                      f"AND version = ? AND match_id IN ({ph})", (LECTURA_VERSION, *mids)), pd.DataFrame())
    previas = analyst.latest_pre_kickoff(m)

    def apuestas():
        """Las apuestas recomendadas en vivo de la semana: una por (partido, tipo), la última antes del inicio."""
        lv = recap.valid_live_picks(m)
        if lv.empty:
            return lv
        lv = lv[lv.match_id.isin(mids) & recap.es_recomendada(lv, recap.REC_DESDE)]
        lv = recap.pre_kickoff(lv, m) if len(lv) else lv
        return lv.sort_values("created_at").drop_duplicates(["match_id", "ptype"], keep="last")
    ap = _seguro(apuestas, pd.DataFrame())
    if not isinstance(ap, pd.DataFrame):
        ap = pd.DataFrame()
    info = m.set_index("match_id")

    def etiqueta(l):
        return f"Hándicap asiático {l['outcome']}" if l["market"] == "AH" else mk.label(l["market"], l["outcome"])

    fav = {"n": 0, "ok": 0}
    apu = {t: {"n": 0, "ok": 0, "void": 0, "esperado": 0.0} for t in recap.REC_TIPOS}
    cron = {"acertada": 0, "parcial": 0, "errada": 0, "falta": [], "sin_revision": []}
    for r in jug.sort_values("date").itertuples():
        res = "1" if r.fthg > r.ftag else ("2" if r.ftag > r.fthg else "X")
        d = {"partido": f"{r.home} - {r.away}", "marcador": f"{int(r.fthg)}-{int(r.ftag)}", "previa": r.match_id in previas}
        p = p1x2.get(r.match_id) if isinstance(p1x2, dict) else None
        if p:
            f = "1X2"[max(range(3), key=lambda i: p[i])]
            d["favorito"] = f"{f} ({100 * max(p):.0f} %)"
            d["favorito_ok"] = f == res
            fav["n"] += 1
            fav["ok"] += f == res
        for q in (ap[ap.match_id == r.match_id].itertuples() if len(ap) else []):
            if q.ptype not in apu or q.result not in ("win", "lose", "void"):
                continue
            t = apu[q.ptype]
            if q.result == "void":
                t["void"] += 1
            else:
                t["n"] += 1
                t["ok"] += q.result == "win"
                t["esperado"] += float(q.prob)
            sel = " + ".join(etiqueta(l) for l in json.loads(q.legs))
            est = {"win": "acertada", "lose": "fallada", "void": "devuelta"}[q.result]
            d["recomendada" if q.ptype == "recomendada" else "con_mas_cuota"] = f"{sel} ({est})"
        if len(au):
            a = au[au.match_id == r.match_id]
            if len(a):
                d["tesis"] = f"{int((a.estado == 'acierto').sum())} de {len(a)}"
        if len(le):
            x = le[le.match_id == r.match_id]
            if len(x):
                d["lectura"] = f"{int(x.ok.sum())} de {len(x)} (se esperaban {_dec(x.p.sum())})"
        c = analyst.load_cronica(r.match_id)
        if c:
            cron[c.get("veredicto", "parcial")] = cron.get(c.get("veredicto", "parcial"), 0) + 1
            d["cronica"] = c.get("veredicto")
            if c.get("sin_revision"):
                cron["sin_revision"].append(d["partido"])
        else:
            cron["falta"].append(d["partido"])
        R["partidos"].append(d)
    R["favorito"], R["cronicas"] = fav, cron
    R["apuestas"] = apu
    R["recomendada"] = apu["recomendada"]   # compatibilidad: el número bueno es solo «La recomendada»
    if len(au):
        R["tesis"] = {"n": int(len(au)), "ok": int((au.estado == "acierto").sum()), "confianza": float(au.confianza.mean())}
    if len(le):
        R["lectura"] = {"n": int(len(le)), "ok": int(le.ok.sum()), "esperado": float(le.p.sum())}

    def causas():
        d0 = (now - pd.Timedelta(days=dias)).strftime("%Y-%m-%d")
        cs = [c for c in fuera.cargar()["causas"] if c.get("liga") == liga and c.get("fecha", "") >= d0]
        cat = pd.Series([c["categoria"] for c in cs]).value_counts().to_dict() if cs else {}
        return {"n": len(cs), "por_categoria": cat,
                "previsibles": [f"{c['partido']} · {c['clave']} · {c['categoria']}: {c['causa'][:180]}" for c in cs
                                if c.get("previsible") in ("si", "en-parte") or c["categoria"] == "lectura"]}
    R["causas"] = _seguro(causas, {})
    R["revisor"] = _seguro(lambda: revision.balance(guardar=False), {})

    def pendiente():
        prox = m[~m.played & (ko > now) & (ko <= now + pd.Timedelta(days=7))]
        sin_previa = [f"{r.home} - {r.away}" for r in prox.itertuples() if r.match_id not in previas]
        sin_rev = [f"{r.home} - {r.away}" for r in prox.itertuples()
                   if r.match_id in previas and not previas[r.match_id].get("revision")]
        from . import bajas
        b = bajas.load()
        return {"proximos": int(len(prox)), "sin_previa": sin_previa, "previas_sin_revision": sin_rev,
                "bajas": len(b), "bajas_sin_fuente": [f"{x['equipo']}: {x['jugador']}" for x in b if not x.get("fuente")]}
    R["pendiente"] = _seguro(pendiente, {})
    return R


def _comunes() -> dict:
    """Lo que no depende de la liga: cambios en el código del motor, pruebas del diario y avisos de las comprobaciones."""
    out: dict = {}
    try:
        g = subprocess.run(["git", "log", "--since=7 days ago", "--pretty=%ad %s", "--date=short", "--", "futbol", "docs/manual_analista.md"],
                           cwd=config.ROOT, capture_output=True, text=True, timeout=60)
        out["cambios"] = [x for x in g.stdout.splitlines() if x.strip()][:25]
    except Exception:
        out["cambios"] = []
    try:
        S = json.loads((config.ROOT / "data" / "aprendizaje.json").read_text(encoding="utf-8"))
        d0 = (pd.Timestamp.today() - pd.Timedelta(days=7)).strftime("%Y-%m-%d")
        out["pruebas"] = [f"[{e['estado']}] {e.get('texto', k)} · {e.get('nota', '')}" for k, e in S["patrones"].items()
                          if e.get("probado", "") >= d0]
        out["para_probar"] = [e.get("texto", k) for k, e in S["patrones"].items() if e.get("estado") == "para probar"]
    except Exception:
        pass
    try:
        C = json.loads((config.ROOT / "data" / "comprobaciones.json").read_text(encoding="utf-8"))
        out["comprobaciones"] = {"hecho": C.get("hecho", "")[:16],
                                 "abiertas": [f"[{x['nivel']}] {x['donde']}: {x['texto'][:200]}" for x in C.get("resultados", [])
                                              if x.get("nivel") != "ok"]}
    except Exception:
        pass
    return out


def markdown(R: dict, comunes: bool = True) -> str:
    def pc(a, b):
        return f"{a} de {b}" + (f" ({100 * a / b:.0f} %)" if b else "")
    L = [f"# Semana en {R['liga']} (últimos {R['dias']} días): {R['jugados']} partidos jugados", ""]
    f = R["favorito"]
    L.append(f"- Favorito nuestro que gana: {pc(f['ok'], f['n'])}")
    for t in recap.REC_TIPOS:
        a = R["apuestas"][t]
        esp = _dec(a['esperado'])
        dev = f" · {a['void']} devuelta" + ("s" if a["void"] > 1 else "") if a["void"] else ""
        L.append(f"- {recap.REC_NOMBRE[t]}: {pc(a['ok'], a['n'])}, se esperaban {esp}{dev}")
    if R.get("tesis"):
        t = R["tesis"]
        L.append(f"- Tesis de las previas: {pc(t['ok'], t['n'])}, con confianza media del {100 * t['confianza']:.0f} %")
    if R.get("lectura"):
        x = R["lectura"]
        L.append(f"- Lectura punto por punto: {x['ok']} de {x['n']} (se esperaban {_dec(x['esperado'])})")
    c = R["cronicas"]
    L.append(f"- Crónicas: {c['acertada']} acertadas, {c['parcial']} parciales, {c['errada']} erradas"
             + (f" · faltan: {', '.join(c['falta'])}" if c["falta"] else "")
             + (f" · sin revisión: {', '.join(c['sin_revision'])}" if c["sin_revision"] else ""))
    L += ["", "## Partido a partido"]
    for d in R["partidos"]:
        bits = [f"{d['partido']} {d['marcador']}"]
        if "favorito" in d:
            bits.append(f"favorito {d['favorito']} {'✓' if d['favorito_ok'] else '✗'}")
        for k, n in (("recomendada", "recomendada"), ("con_mas_cuota", "con más cuota"), ("tesis", "tesis"), ("lectura", "lectura"), ("cronica", "crónica")):
            if k in d:
                bits.append(f"{n} {d[k]}")
        if not d["previa"]:
            bits.append("sin previa")
        L.append("- " + " · ".join(bits))
    cs = R.get("causas") or {}
    L += ["", "## Por qué fallamos"]
    if cs.get("n"):
        L.append(f"- {cs['n']} causas apuntadas: " + ", ".join(f"{k} {v}" for k, v in cs["por_categoria"].items()))
        L += [f"- Previsible o de lectura: {x}" for x in cs["previsibles"]]
    else:
        L.append("- Ninguna causa apuntada" + (f" ({cs['error']})" if cs.get("error") else "") + ".")
    if R.get("revisor") and "grupos" in R["revisor"]:
        from . import revision
        L += ["", "## Revisor"] + [x for x in revision.balance_md(R["revisor"]) if x and not x.startswith("###")]
    p = R.get("pendiente") or {}
    L += ["", "## Pendiente"]
    if "proximos" in p:
        L.append(f"- Próximos 7 días: {p['proximos']} partidos · sin previa: {', '.join(p['sin_previa']) or 'ninguno'}")
        L.append(f"- Previas por jugar sin revisión independiente: {', '.join(p['previas_sin_revision']) or 'ninguna'}")
        L.append(f"- Bajas registradas: {p['bajas']} · sin fuente: {len(p['bajas_sin_fuente'])}"
                 + (f" ({'; '.join(p['bajas_sin_fuente'][:12])}{'…' if len(p['bajas_sin_fuente']) > 12 else ''})" if p["bajas_sin_fuente"] else ""))
    elif p.get("error"):
        L.append(f"- (no disponible: {p['error']})")
    if comunes:
        C = _comunes()
        L += ["", "## Cambios en el código del motor (7 días)"] + ([f"- {x}" for x in C.get("cambios", [])] or ["- Ninguno."])
        L += ["", "## Pruebas del diario de aprendizaje"] + ([f"- {x}" for x in C.get("pruebas", [])] or ["- Ninguna prueba cerrada esta semana."])
        if C.get("para_probar"):
            L += [f"- Para probar: {x}" for x in C["para_probar"]]
        cp = C.get("comprobaciones") or {}
        L += ["", f"## Comprobaciones abiertas (última pasada {cp.get('hecho', '¿?')})"] + ([f"- {x}" for x in cp.get("abiertas", [])] or ["- Ninguna."])
    return "\n".join(L)
