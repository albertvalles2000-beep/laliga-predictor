"""Diario de aprendizaje: lo que predecimos, lo que pasó y qué errores se repiten.

`python -m futbol aprender` (en la actualización de los lunes):
1. Junta todo lo ya comprobado de las dos ligas: los puntos de la lectura (con la probabilidad que les dimos) y las
   tesis de las previas (con su confianza).
2. Busca patrones: tipos de predicción que se cumplen claramente más o menos de lo que prometen, tesis mal calibradas
   por nivel de confianza o por estadística, y equipos con los que la lectura falla de forma llamativa (estos solo se
   vigilan: corregir por equipo con sus errores pasados empeora las predicciones, porque ese error es casi todo ruido).
3. Compara con las semanas anteriores: lo que se repite pasa a «para probar» con la skill experimento-motor; lo que se
   prueba queda apuntado con su resultado (`python -m futbol aprender --resultado <clave> adoptado|descartado "nota"`).
4. Escribe docs/diario_aprendizaje.md, que se lee antes de cada previa, y guarda el estado en data/aprendizaje.json.
Los porcentajes de aquí son internos: miden si lo que decimos se cumple."""
from __future__ import annotations

import json
import os
import sqlite3

import numpy as np
import pandas as pd

from . import config

ESTADO = config.ROOT / "data" / "aprendizaje.json"
DIARIO = config.ROOT / "docs" / "diario_aprendizaje.md"
DBS = {"Primera": config.ROOT / "data" / "futbol.db", "Segunda": config.ROOT / "data" / "segunda" / "futbol.db"}
Z_PATRON, N_PATRON = 2.5, 40          # tipo de predicción: desviación clara y suficientes casos
Z_EQUIPO, N_EQUIPO = 3.0, 30          # equipo: más exigente (suele ser ruido)
Z_TESIS, N_TESIS = 2.0, 15


def _z(real: float, prev: float, n: int) -> float:
    sd = np.sqrt(max(prev * (1 - prev), 1e-6) / max(n, 1))
    return float((real - prev) / sd)


def _lectura(liga: str) -> pd.DataFrame:
    try:
        with sqlite3.connect(DBS[liga]) as con:
            from .lectura import LECTURA_VERSION
            d = pd.read_sql("SELECT * FROM lectura_eval WHERE tipo <> '_sin_lectura' AND ok IS NOT NULL AND version = ?", con,
                            params=(LECTURA_VERSION,))
    except Exception:
        return pd.DataFrame()
    return d.assign(liga=liga)


def _tesis(liga: str) -> pd.DataFrame:
    env = os.environ.get("LIGA")
    os.environ["LIGA"] = "2" if liga == "Segunda" else "1"
    try:
        import importlib
        from . import config as C, db as D, analyst as A
        importlib.reload(C); importlib.reload(D); importlib.reload(A)
        au = A.autopsy(D.load_matches())
    except Exception:
        au = pd.DataFrame()
    finally:
        if env is None:
            os.environ.pop("LIGA", None)
        else:
            os.environ["LIGA"] = env
        import importlib
        from . import config as C, db as D, analyst as A
        importlib.reload(C); importlib.reload(D); importlib.reload(A)
    return au.assign(liga=liga) if len(au) else au


def patrones() -> tuple[list[dict], dict]:
    """(patrones encontrados, resumen) con todo lo comprobado hasta hoy."""
    L = pd.concat([_lectura(l) for l in DBS], ignore_index=True)
    T = pd.concat([_tesis(l) for l in DBS], ignore_index=True)
    out, res = [], {"puntos": int(len(L)), "tesis": 0}
    if len(L):
        res["lectura"] = {l: {"n": int(len(g)), "real": float(g.ok.mean()), "prev": float(g.p.mean())} for l, g in L.groupby("liga")}
        for (liga, tipo), g in L.groupby(["liga", "tipo"]):
            n, real, prev = len(g), float(g.ok.mean()), float(g.p.mean())
            z = _z(real, prev, n)
            if n >= N_PATRON and abs(z) >= Z_PATRON:
                # 18/12/2026 (causa «marcador» calculada, futbol/marcador.py): los fallos que explica el marcador no son
                # nuestros; si sin ellos ya no falta acierto, el patrón se apunta pero no pasa a «para probar».
                nm_ = int((g.marcador == "marcador").sum()) if "marcador" in g else 0
                z_sin = _z(min(1.0, real + nm_ / n), prev, n)
                cuenta = not (z < 0 and z_sin > -Z_PATRON)
                extra = f"; {nm_} de los {int((g.ok == 0).sum())} fallos los explica el marcador" if nm_ else ""
                out.append({"clave": f"lectura|{liga}|{tipo}", "tipo": "lectura", "texto":
                            f"{liga} · {tipo}: se cumple un {100 * real:.0f} % y prometíamos un {100 * prev:.0f} % ({n} casos{extra})"
                            + ("" if cuenta else ". Sin los fallos del marcador cumple lo prometido: no se prueba"),
                            "z": round(z, 1), "n": n, "cuenta": cuenta,
                            "sentido": "menos de lo prometido" if z < 0 else "más de lo prometido"})
        for liga, g0 in L.groupby("liga"):
            filas = []
            for _, r in g0.iterrows():
                filas += [(r.home, r.ok, r.p), (r.away, r.ok, r.p)]
            E = pd.DataFrame(filas, columns=["equipo", "ok", "p"])
            for eq, g in E.groupby("equipo"):
                n, real, prev = len(g), float(g.ok.mean()), float(g.p.mean())
                z = _z(real, prev, n)
                if n >= N_EQUIPO and abs(z) >= Z_EQUIPO:
                    out.append({"clave": f"equipo|{liga}|{eq}", "tipo": "equipo", "texto":
                                f"{liga} · partidos del {eq}: la lectura se cumple un {100 * real:.0f} % (prometía {100 * prev:.0f} %, {n} puntos)",
                                "z": round(z, 1), "n": n, "sentido": "menos de lo prometido" if z < 0 else "más de lo prometido"})
    if len(T):
        a = T[T.estado.isin(["acierto", "fallo"])].copy()
        a["y"] = (a.estado == "acierto").astype(float)
        res["tesis"] = int(len(a))
        if len(a):
            res["tesis_resumen"] = {"acierto": float(a.y.mean()), "confianza": float(a.confianza.mean())}
            a["tramo"] = pd.cut(a.confianza, [0, .6, .7, .8, 1.0], labels=["50-60 %", "60-70 %", "70-80 %", "80 % o más"])
            for tr, g in a.groupby("tramo", observed=True):
                n, real, prev = len(g), float(g.y.mean()), float(g.confianza.mean())
                z = _z(real, prev, n)
                if n >= N_TESIS and abs(z) >= Z_TESIS:
                    out.append({"clave": f"tesis|confianza|{tr}", "tipo": "tesis", "texto":
                                f"Tesis con confianza {tr}: se cumplen un {100 * real:.0f} % (decíamos {100 * prev:.0f} %, {n} tesis)",
                                "z": round(z, 1), "n": n, "sentido": "menos de lo prometido" if z < 0 else "más de lo prometido"})
            for st, g in a.groupby("stat"):
                n, real, prev = len(g), float(g.y.mean()), float(g.confianza.mean())
                z = _z(real, prev, n)
                if n >= N_TESIS and abs(z) >= Z_TESIS:
                    out.append({"clave": f"tesis|stat|{st}", "tipo": "tesis", "texto":
                                f"Tesis sobre «{st}»: se cumplen un {100 * real:.0f} % (decíamos {100 * prev:.0f} %, {n} tesis)",
                                "z": round(z, 1), "n": n, "sentido": "menos de lo prometido" if z < 0 else "más de lo prometido"})
    return out, res


def _cargar() -> dict:
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:
        return {"patrones": {}, "semanas": []}


def actualizar(hoy: str | None = None) -> dict:
    hoy = hoy or pd.Timestamp.now(tz="Europe/Madrid").strftime("%Y-%m-%d")
    S = _cargar()
    P, res = patrones()
    try:
        from . import fuera
        P += fuera.patrones()          # causas de fallo que se repiten y fuentes de fuera que nos ganan
    except Exception as ex:
        print("Aviso: no pude leer lo de fuera:", ex)
    vistos = set()
    for p in P:
        k = p["clave"]
        vistos.add(k)
        e = S["patrones"].setdefault(k, {"primera_vez": hoy, "semanas": 0, "estado": "nuevo"})
        if e.get("ultima_vez") != hoy:
            e["semanas"] += 1
        e.update(ultima_vez=hoy, texto=p["texto"], z=p["z"], n=p["n"], tipo=p["tipo"])
        if e["estado"] == "nuevo" and e["semanas"] >= 2 and p["tipo"] != "equipo" and p.get("cuenta", True):
            e["estado"] = "para probar"
        if p["tipo"] == "equipo":
            e["estado"] = "vigilar"
    for k, e in S["patrones"].items():
        if k not in vistos and e["estado"] in ("nuevo", "vigilar"):
            e["estado"] = "desaparecido"
    S["semanas"] = [s for s in S["semanas"] if s["fecha"] != hoy] + [{"fecha": hoy, **res, "patrones": len(P)}]
    ESTADO.write_text(json.dumps(S, ensure_ascii=False, indent=1), encoding="utf-8")
    escribir(S)
    return S


def resultado(clave: str, estado: str, nota: str) -> None:
    """Apunta el resultado de probar un patrón (adoptado / descartado) con la nota de la prueba."""
    S = _cargar()
    e = S["patrones"].setdefault(clave, {"primera_vez": pd.Timestamp.today().strftime("%Y-%m-%d"), "semanas": 0})
    e["estado"], e["nota"] = estado, nota
    e["probado"] = pd.Timestamp.today().strftime("%Y-%m-%d")
    ESTADO.write_text(json.dumps(S, ensure_ascii=False, indent=1), encoding="utf-8")
    escribir(S)


def escribir(S: dict) -> None:
    pt = S["patrones"]
    orden = ["para probar", "nuevo", "vigilar", "adoptado", "descartado", "desaparecido"]
    tit = {"para probar": "Para probar (se repite dos semanas o más)", "nuevo": "Nuevos esta semana",
           "vigilar": "Equipos que vigilar (suele ser ruido: no se corrige por equipo)", "adoptado": "Probados y adoptados",
           "descartado": "Probados y descartados", "desaparecido": "Ya no aparecen"}
    lin = ["# Diario de aprendizaje", "",
           "Se escribe solo cada lunes (`python -m futbol aprender`) con todo lo ya comprobado: los puntos de la lectura y",
           "las tesis de las previas, frente a lo que prometíamos. Lo leo antes de cada previa. Los porcentajes son internos.",
           "Cómo se aprende aquí: un partido suelto enseña poco; lo que se repite en muchos partidos se prueba con la skill",
           "experimento-motor y, si mejora fuera de muestra, entra en el motor (y en la sección 6 del manual).", ""]
    if S.get("semanas"):
        u = S["semanas"][-1]
        lin.append(f"**Última revisión:** {u['fecha']} · {u.get('puntos', 0)} puntos de lectura y {u.get('tesis', 0)} tesis comprobadas.")
        for liga, v in (u.get("lectura") or {}).items():
            lin.append(f"- Lectura en {liga}: se cumple un {100 * v['real']:.1f} % frente a un {100 * v['prev']:.1f} % prometido ({v['n']} puntos).")
        if u.get("tesis_resumen"):
            t = u["tesis_resumen"]
            lin.append(f"- Tesis de las previas: se cumplen un {100 * t['acierto']:.0f} % con una confianza media del {100 * t['confianza']:.0f} %.")
        lin.append("")
    lin += _fuera_md()
    lin += _revisor_md()
    for est in orden:
        xs = [(k, e) for k, e in pt.items() if e.get("estado") == est]
        if not xs:
            continue
        lin.append(f"## {tit[est]}")
        for k, e in sorted(xs, key=lambda kv: -abs(kv[1].get("z", 0))):
            extra = f" · {e['nota']}" if e.get("nota") else ""
            lin.append(f"- {e.get('texto', k)} · desde {e.get('primera_vez')} ({e.get('semanas', 0)} semanas){extra} · `{k}`")
        lin.append("")
    import re
    txt = re.sub(r"(\d)\.(\d)", r"\1,\2", "\n".join(lin).replace("`", "§"))   # decimales con coma (no en las claves)
    txt = re.sub(r"§([^§]*)§", lambda m: "`" + m.group(1).replace(",", ".") + "`", txt)
    DIARIO.write_text(txt, encoding="utf-8")


def _revisor_md() -> list[str]:
    """Balance del revisor de previas en las dos ligas (futbol/revision.py): errores parados y errores publicados."""
    import subprocess
    import sys
    from . import revision
    lin = []
    for n, liga in (("1", "Primera"), ("2", "Segunda")):
        try:
            r = subprocess.run([sys.executable, "-m", "futbol", "--liga", n, "revisiones", "--json"], cwd=config.ROOT,
                               capture_output=True, text=True, timeout=900)
            lin += revision.balance_md(json.loads(r.stdout.strip().splitlines()[-1]), liga) + [""]
        except Exception:
            continue
    if not lin:
        return []
    return ["## Revisor de previas (¿compensa?)", "",
            "Cada previa pasa por un agente que no la ha escrito y comprueba sus hechos antes de sellarla. Aquí se ve si",
            "sirve: lo que para antes de publicar y lo que llega a publicarse, frente a las previas de antes del revisor.", ""] + lin


def _fuera_md() -> list[str]:
    """Secciones del diario con lo que viene de fuera: por qué fallamos y qué decían otros."""
    try:
        from . import fuera
        C, O = fuera.causas_resumen(), fuera.comparar()
    except Exception:
        return []
    lin = []
    if C.get("n"):
        lin += ["## Por qué fallamos (causas apuntadas tras leer crónicas)", "",
                f"{C['n']} fallos explicados ({C['recientes']} en las últimas cuatro semanas); "
                f"{100 * C['previsibles']:.0f} % se podían haber visto con lo que se sabía antes del partido.", "",
                "| Causa | Total | Partidos | Últimas 4 semanas | ¿Previsible? |", "|---|---|---|---|---|"]
        for t in C["tabla"]:
            lin.append(f"| {t['descripcion'].split(':')[0]} | {t['total']} | {t['partidos']} | {t['recientes']} | {'sí' if t['previsible'] else 'no'} |")
        if C.get("lectura"):
            lin += ["", "Fallos de **lectura** (lo nuestro; candidatos a probar con experimento-motor):"]
            lin += [f"- {x['fecha']} {x['partido']}: {x['causa']}" for x in C["lectura"]]
        lin += ["", "Últimas causas apuntadas:"] + [f"- {x['fecha']} {x['partido']} · {x['categoria']}: {x['causa']}" for x in C["ultimas"]]
        lin.append("")
    if O.get("fuentes"):
        lin += ["## Lo que dicen fuera (pronósticos apuntados antes del partido)", "",
                "| Fuente | Partidos | Aciertan el signo | Nosotros, mismos partidos | Desacuerdos: razón ellos / nosotros |",
                "|---|---|---|---|---|"]
        for f in O["fuentes"]:
            lin.append(f"| {f['fuente']} | {f['n']} | {100 * f['aciertan']:.0f} % | {100 * f['nosotros']:.0f} % | "
                       f"{f['razon_ellos']} / {f['razon_nosotros']} de {f['desacuerdos']} |")
        if O.get("desacuerdos"):
            lin += ["", "Últimos desacuerdos:"]
            for x in O["desacuerdos"]:
                arg = f" ({'; '.join(x['argumentos'])})" if x.get("argumentos") else ""
                quien = "ellos" if x["ellos"] == x["real"] else ("nosotros" if x["nosotros"] == x["real"] else "nadie")
                lin.append(f"- {x['fecha']} {x['partido']}: {x['fuente']} {x['ellos']}, nosotros {x['nosotros']}, salió {x['real']} "
                           f"→ acertó {quien}{arg}")
        lin.append("")
    return lin
