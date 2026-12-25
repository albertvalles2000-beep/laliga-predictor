"""«Cómo juega cada uno» de la ficha del partido sin jugar (opción C «Cada equipo, en una línea», 21/12/2026).

Dos bloques a la vez, uno por equipo (escudo, nombre y una frase que lo resume) y **una sola fila de etiquetas común**: el
aspecto que se elige (presión alta, centros, peligro que concede, balón parado, según el marcador…) lo cambia en los dos. Cada
bloque enseña su cifra, con la escala de la liga (del que menos al que más, y la media marcada), y una frase corta. Encima de
los dos, una línea dice quién sale ganando en ese aspecto; si es solo una forma de jugar, quién hace más, sin ganador; y si
están casi igual, «Igualados». Al abrir sale el aspecto donde más se separan los dos frente a la liga.

Todas las frases salen de plantillas con los datos del partido (perfiles de `lectura.py`). Un aspecto solo sale si hay cifra
de los dos y referencia de la liga: en Segunda, sin narración, no hay xG, contras, cabeza ni balón parado, y con menos de tres
aspectos el bloque sale como antes (`html()` devuelve «»). El selector es un solo script compartido (`DYN_JS` de
report.py, por delegación de eventos): las fichas se montan al abrirlas desde un JSON y un script suelto no se ejecutaría.
"""
from __future__ import annotations

import html

from . import crests, nombres

e = html.escape

# Cada aspecto: etiqueta, columna del perfil, tipo (estilo: más no es mejor ni peor; mas / menos: gana quien más / menos tiene),
# formato de la cifra, frase con cifra (equipo), cómo se dice quien más/menos lo tiene, y las frases de «cómo está frente a la liga».
ASPECTOS = [
    {"k": "presion", "etq": "Presión alta", "col": "pct_faltas_alto", "tipo": "estilo", "f": "pct",
     "s1": "El {v} de sus faltas las hace en campo rival; la media de la liga, {liga}.",
     "pl": "presionan arriba", "alto": "Presiona más arriba que la media.", "bajo": "Presiona más atrás que la media.",
     "mas": "presiona más arriba que", "igual": "Los dos presionan a una altura parecida",
     "fa": "aprieta arriba", "fb": "presiona poco en campo rival"},
    {"k": "directo", "etq": "Juego directo", "col": "pct_largo", "tipo": "estilo", "f": "pct",
     "s1": "El {v} de sus pases son balones largos; la media de la liga, {liga}.",
     "pl": "juegan en largo", "alto": "Juega en largo más que la media.", "bajo": "Juega en largo menos que la media.",
     "mas": "juega más en largo que", "igual": "Los dos juegan en largo casi lo mismo",
     "fa": "juega mucho en largo", "fb": "casi no juega en largo"},
    {"k": "centros", "etq": "Centros", "col": "centros", "tipo": "estilo", "f": "d1",
     "s1": "Saca {v} centros por partido; la media de la liga, {liga}.",
     "pl": "centran", "alto": "Centra más que la media.", "bajo": "Centra menos que la media.",
     "mas": "centra más que", "igual": "Los dos centran casi lo mismo",
     "fa": "centra mucho", "fb": "centra poco"},
    {"k": "hueco", "etq": "Pase al hueco", "col": "pct_filtrado", "tipo": "estilo", "f": "pct",
     "s1": "El {v} de sus tiros nace de un pase al hueco; la media de la liga, {liga}.",
     "pl": "buscan el pase al hueco", "alto": "Busca el pase al hueco más que la media.",
     "bajo": "Busca el pase al hueco menos que la media.",
     "mas": "busca más el pase al hueco que", "igual": "Los dos buscan el pase al hueco casi lo mismo",
     "fa": "busca el pase al hueco", "fb": "casi no crea con pase al hueco"},
    {"k": "xg", "etq": "Peligro que crea", "col": "xg", "tipo": "mas", "f": "d2",
     "s1": "Crea {v} xG por partido; la media de la liga, {liga}.",
     "pl": "peligro crean", "alto": "Crea más peligro que la media.", "bajo": "Crea menos peligro que la media.",
     "vc": "crea {v} xG por partido", "igual": "Los dos crean un peligro parecido",
     "fa": "crea mucho peligro", "fb": "crea poco peligro"},
    {"k": "xg_c", "etq": "Peligro que concede", "col": "xg_c", "tipo": "menos", "f": "d2",
     "s1": "Concede {v} xG por partido; la media de la liga, {liga}.",
     "pl": "peligro conceden", "alto": "Concede más peligro que la media.", "bajo": "Concede menos peligro que la media.",
     "vc": "concede {v} xG por partido", "igual": "Los dos conceden un peligro parecido",
     "fa": "concede mucho peligro", "fb": "casi no concede"},
    {"k": "contra", "etq": "Al contragolpe", "col": "tiros_contra", "tipo": "mas", "f": "d2",
     "s1": "Lanza {v} tiros por partido a la contra; la media de la liga, {liga}.",
     "pl": "salen a la contra", "alto": "Contraataca más que la media.", "bajo": "Contraataca menos que la media.",
     "vc": "lanza {v} tiros a la contra por partido", "igual": "Los dos salen a la contra casi lo mismo",
     "fa": "sale a la contra", "fb": "casi no contraataca"},
    {"k": "contra_c", "etq": "Contragolpes que sufre", "col": "tiros_contra_c", "tipo": "menos", "f": "d2",
     "s1": "Concede {v} tiros por partido a la contra; la media de la liga, {liga}.",
     "pl": "sufren contragolpes", "alto": "Sufre más contragolpes que la media.", "bajo": "Sufre menos contragolpes que la media.",
     "vc": "concede {v} tiros a la contra por partido", "igual": "Los dos sufren lo mismo a la contra",
     "fa": "sufre a la contra", "fb": "cierra bien la espalda"},
    {"k": "abp", "etq": "Balón parado", "col": "xg_abp", "tipo": "mas", "f": "d2",
     "s1": "Crea {v} xG por partido a balón parado; la media de la liga, {liga}.",
     "pl": "peligro crean a balón parado", "alto": "Crea más peligro a balón parado que la media.",
     "bajo": "Crea menos peligro a balón parado que la media.",
     "vc": "crea {v} xG a balón parado por partido", "igual": "Los dos son igual de peligrosos a balón parado",
     "fa": "es peligroso a balón parado", "fb": "crea poco a balón parado"},
    {"k": "abp_c", "etq": "Balón parado que sufre", "col": "tiros_abp_c", "tipo": "menos", "f": "d2",
     "s1": "Concede {v} tiros por partido a balón parado; la media de la liga, {liga}.",
     "pl": "sufren a balón parado", "alto": "Sufre más a balón parado que la media.",
     "bajo": "Sufre menos a balón parado que la media.",
     "vc": "concede {v} tiros a balón parado por partido", "igual": "Los dos sufren lo mismo a balón parado",
     "fa": "sufre a balón parado", "fb": "casi no concede a balón parado"},
]
# 21/12/2026: en Segunda no hay narración jugada a jugada (sin xG, contras, cabeza ni balón parado) y con las cifras de
# `lectura.py` no salían tres aspectos. Se usan entonces las cifras de la estadística básica del partido (posesión, pase,
# tiros, tiros a puerta, córners, faltas y amarillas), con la misma forma de ASPECTOS y la misma escala de la liga.
ASPECTOS_BASE = [
    {"k": "posesion", "etq": "Posesión", "col": "b_posesion", "tipo": "estilo", "f": "pct",
     "s1": "Tiene el {v} de la posesión; la media de la liga, {liga}.",
     "pl": "dominan el balón", "alto": "Tiene el balón más que la media.", "bajo": "Tiene el balón menos que la media.",
     "mas": "tiene más el balón que", "igual": "Los dos tienen el balón casi lo mismo",
     "fa": "domina el balón", "fb": "cede el balón"},
    {"k": "pase", "etq": "Precisión de pase", "col": "b_precision", "tipo": "mas", "f": "pct",
     "s1": "Acierta el {v} de sus pases; la media de la liga, {liga}.",
     "pl": "aciertan en el pase", "alto": "Acierta en el pase más que la media.", "bajo": "Acierta en el pase menos que la media.",
     "vc": "acierta el {v} de sus pases", "igual": "Los dos aciertan en el pase casi lo mismo",
     "fa": "cuida el pase", "fb": "falla muchos pases"},
    {"k": "tiros", "etq": "Tiros", "col": "b_tiros", "tipo": "mas", "f": "d1",
     "s1": "Tira {v} veces por partido; la media de la liga, {liga}.",
     "pl": "tiran", "alto": "Tira más que la media.", "bajo": "Tira menos que la media.",
     "vc": "tira {v} veces por partido", "igual": "Los dos tiran casi lo mismo",
     "fa": "tira mucho", "fb": "tira poco"},
    {"k": "puerta", "etq": "Tiros a puerta", "col": "b_puerta", "tipo": "mas", "f": "d1",
     "s1": "Pone {v} tiros a puerta por partido; la media de la liga, {liga}.",
     "pl": "tiran a puerta", "alto": "Tira a puerta más que la media.", "bajo": "Tira a puerta menos que la media.",
     "vc": "pone {v} tiros a puerta por partido", "igual": "Los dos tiran a puerta casi lo mismo",
     "fa": "pone muchos tiros a puerta", "fb": "casi no pone tiros a puerta"},
    {"k": "tiros_c", "etq": "Tiros que concede", "col": "b_tiros_c", "tipo": "menos", "f": "d1",
     "s1": "Concede {v} tiros por partido; la media de la liga, {liga}.",
     "pl": "conceden tiros", "alto": "Concede más tiros que la media.", "bajo": "Concede menos tiros que la media.",
     "vc": "concede {v} tiros por partido", "igual": "Los dos conceden casi los mismos tiros",
     "fa": "concede muchos tiros", "fb": "concede pocos tiros"},
    {"k": "corners", "etq": "Córners", "col": "b_corners", "tipo": "mas", "f": "d1",
     "s1": "Gana {v} córners por partido; la media de la liga, {liga}.",
     "pl": "ganan córners", "alto": "Gana más córners que la media.", "bajo": "Gana menos córners que la media.",
     "vc": "gana {v} córners por partido", "igual": "Los dos ganan casi los mismos córners",
     "fa": "gana muchos córners", "fb": "gana pocos córners"},
    {"k": "faltas", "etq": "Faltas", "col": "b_faltas", "tipo": "estilo", "f": "d1",
     "s1": "Hace {v} faltas por partido; la media de la liga, {liga}.",
     "pl": "hacen faltas", "alto": "Hace más faltas que la media.", "bajo": "Hace menos faltas que la media.",
     "mas": "hace más faltas que", "igual": "Los dos hacen casi las mismas faltas",
     "fa": "hace muchas faltas", "fb": "hace pocas faltas"},
    {"k": "amarillas", "etq": "Amarillas", "col": "b_amarillas", "tipo": "estilo", "f": "d1",
     "s1": "Ve {v} amarillas por partido; la media de la liga, {liga}.",
     "pl": "ven amarillas", "alto": "Ve más amarillas que la media.", "bajo": "Ve menos amarillas que la media.",
     "mas": "ve más amarillas que", "igual": "Los dos ven casi las mismas amarillas",
     "fa": "ve muchas amarillas", "fb": "ve pocas amarillas"},
]
EN_LA_MEDIA = "Está en la media de la liga."
UMBRAL_IGUAL = 0.12      # diferencia de percentil por debajo de la cual dos equipos están «igualados» en un aspecto
UMBRAL_RASGO = 0.8       # percentil (o 1 − percentil) desde el que un rasgo entra en la frase que resume al equipo


def _n(v) -> bool:
    return v is not None and v == v


def _fmt(f: str, v: float) -> str:
    if f == "pct":
        return f"{100 * v:.0f} %"
    return f"{v:.{2 if f == 'd2' else 1}f}".replace(".", ",")


def _frase(s: str) -> str:
    """Las frases salen con las reglas de la casa: sin «,0» y del uno al nueve en letra."""
    return nombres.letra9(nombres.sin_cero(s))


def _bien(a: dict, p: float) -> float:
    """Percentil «hacia lo bueno» (1 = lo mejor de la liga) de un aspecto de calidad; en los de estilo, el percentil tal cual."""
    return 1 - p if a["tipo"] == "menos" else p


def _etiqueta(a: dict, p: float) -> tuple[str, str]:
    if a["tipo"] == "estilo":
        return "estilo", "Estilo"
    b = _bien(a, p)
    return ("fuerte", "Fuerte") if b >= .7 else ("debil", "Flojo") if b <= .3 else ("medio", "Cerca de la media")


def _nivel(a: dict, p: float) -> str:
    if p >= .9:
        return f"Es de los que más {a['pl']} de la liga."
    if p <= .1:
        return f"Es de los que menos {a['pl']} de la liga."
    return a["alto"] if p >= .7 else a["bajo"] if p <= .3 else EN_LA_MEDIA


def _resumen(team: str, asp: list[dict]) -> str:
    """La frase de arriba del bloque: lo más marcado del equipo, en una línea."""
    r = []
    for a in asp:
        p = a["p"][team]
        if p >= UMBRAL_RASGO:
            r.append((p - .5, a["fa"]))
        elif p <= 1 - UMBRAL_RASGO:
            r.append((.5 - p, a["fb"]))
    r.sort(key=lambda x: -x[0])
    fr = []
    for _, t in r:
        if all(t.split()[0] != x.split()[0] and t.split()[-3:] != x.split()[-3:] for x in fr):   # ni «crea poco… crea poco» ni «a la contra… a la contra»
            fr.append(t)
    fr = fr[:3]
    if not fr:
        return "Se parece a la media de la liga en casi todo."
    s = fr[0] if len(fr) == 1 else ", ".join(fr[:-1]) + " y " + fr[-1]
    return s[0].upper() + s[1:] + "."


def _aspectos(L: dict, na: str, nb: str) -> list[dict]:
    from . import lectura as LE
    liga = L.get("liga") or {}
    cols = {}
    for nm in (na, nb):
        for mo in LE.MOMENTOS:
            for x in L["perfiles"][nm][mo]:
                cols.setdefault(x["col"], {})[nm] = (x["valor"], x["pct"])
    out = []
    for a in ASPECTOS:
        d = cols.get(a["col"], {})
        g = liga.get(a["col"])
        if not g or any(nm not in d or not _n(d[nm][0]) or not _n(d[nm][1]) for nm in (na, nb)):
            continue
        a = dict(a, v={nm: float(d[nm][0]) for nm in (na, nb)}, p={nm: float(d[nm][1]) for nm in (na, nb)}, liga=g)
        out.append(a)
    return out


def _tabla_basica():
    """Una fila por equipo y partido jugado con las cifras de la estadística básica (ESPN y el acta): sirve en cualquier liga."""
    import numpy as np
    import pandas as pd
    from . import db
    tb = db.load_table("team_box")
    m = db.load_matches()
    m = m[m.played == 1] if "played" in m.columns else m
    if tb is None or not len(tb) or not len(m):
        return pd.DataFrame()
    nz = lambda x: x.where(x > 0)
    b = tb.merge(m[["match_id", "season", "date", "home", "away", "hy", "ay"]], on="match_id")
    b["rival"] = np.where(b.side == "home", b.away, b.home)
    b["b_amarillas"] = np.where(b.side == "home", b.hy, b.ay)
    r = b[["match_id", "team", "totalShots"]].rename(columns={"team": "rival", "totalShots": "b_tiros_c"})
    b = b.merge(r, on=["match_id", "rival"], how="left")
    pases = nz(b.totalPasses.astype(float))
    out = pd.DataFrame({"match_id": b.match_id, "season": b.season, "date": b.date, "team": b.team,
                        "b_posesion": nz(b.possessionPct.astype(float)) / 100, "b_precision": b.accuratePasses.astype(float) / pases,
                        "b_tiros": nz(b.totalShots.astype(float)), "b_puerta": b.shotsOnTarget.astype(float).where(b.totalShots > 0),
                        "b_tiros_c": nz(b.b_tiros_c.astype(float)), "b_corners": b.wonCorners.astype(float).where(b.totalShots > 0),
                        "b_faltas": nz(b.foulsCommitted.astype(float)), "b_amarillas": b.b_amarillas.astype(float)})
    return out


_BASICA = {}


def _aspectos_base(L: dict, na: str, nb: str) -> list[dict]:
    """Los aspectos de ASPECTOS_BASE para este partido: perfil de cada equipo (sus últimos partidos, más peso a los recientes,
    como en `lectura.profile`) y escala de la liga (medias por equipo de las dos últimas temporadas)."""
    import numpy as np
    import pandas as pd
    from . import db, lectura as LE
    from . import config
    k = (config.SEGUNDA, )
    if k not in _BASICA:
        _BASICA[k] = _tabla_basica()
    T = _BASICA[k]
    mm = db.load_matches().set_index("match_id")
    if not len(T) or L["match_id"] not in mm.index:
        return []
    antes = pd.Timestamp(mm.loc[L["match_id"], "date"])
    T = T[pd.to_datetime(T.date) < antes]
    cols = [a["col"] for a in ASPECTOS_BASE]
    ss = sorted(T.season.unique())[-2:]
    ref = T[T.season.isin(ss)].groupby(["season", "team"])[cols].mean()
    perf = {}
    for nm in (na, nb):
        g = T[T.team == nm].sort_values("date").tail(LE.N_PERFIL)
        if len(g) < 5:
            return []
        w = LE._weights(len(g))
        d = {}
        for c in cols:
            v = g[c].to_numpy(float)
            ok = ~np.isnan(v)
            d[c] = float(np.sum(v[ok] * w[ok]) / w[ok].sum()) if ok.sum() >= 5 else np.nan
        perf[nm] = d
    out = []
    for a in ASPECTOS_BASE:
        c = a["col"]
        s = ref[c].dropna()
        if len(s) < 10 or any(not _n(perf[nm][c]) for nm in (na, nb)):
            continue
        out.append(dict(a, v={nm: perf[nm][c] for nm in (na, nb)},
                        p={nm: float((s < perf[nm][c]).mean()) for nm in (na, nb)},
                        liga={"media": float(s.mean()), "min": float(s.min()), "max": float(s.max())}))
    return out


def _marcador(L: dict, na: str, nb: str):
    """Tiros cada 90 minutos ganando, empatando y perdiendo, de cada equipo (None si falta alguno)."""
    est = {}
    for nm in (na, nb):
        E_ = L["perfiles"][nm]["_estado"]
        v = [E_.get(k) for k in ("t90_gan", "t90_emp", "t90_per")]
        if not all(_n(x) for x in v) or v[1] <= 0:
            return None
        est[nm] = [float(x) for x in v]
    return est


def _gana(a: dict, na: str, nb: str):
    """(ganador o None, diferencia de percentil) en un aspecto de calidad; el de estilo devuelve quién hace más."""
    pa, pb = a["p"][na], a["p"][nb]
    dif = abs(pa - pb)
    va, vb = a["v"][na], a["v"][nb]
    if dif < UMBRAL_IGUAL or _fmt(a["f"], va) == _fmt(a["f"], vb):
        return None, dif
    mas = na if va > vb else nb
    if a["tipo"] == "menos":
        return (nb if mas == na else na), dif
    return mas, dif


def _linea(a: dict, na: str, nb: str) -> str:
    """La línea de encima de los dos bloques: quién sale ganando, quién hace más o «Igualados»."""
    g, _ = _gana(a, na, nb)
    if g is None:
        return ("<span class='cj-wv ig v'><b>Igualados</b></span>"
                f"<span class='cj-wt'>{e(a['igual'])}</span>")
    otro = nb if g == na else na
    if a["tipo"] == "estilo":
        t = f"{nombres.el(g, True)} {a['mas']} {nombres.el(otro)}"
        return f"<span class='cj-wv {'h' if g == na else 'a'}'>{crests.img(g, 22)}</span><span class='cj-wt'>{e(_frase(t))}</span>"
    vg, vo = _fmt(a["f"], a["v"][g]), _fmt(a["f"], a["v"][otro])
    t = f"{a['vc'].format(v=vg)}; {nombres.el(otro)}, {vo}"
    return (f"<span class='cj-wv v {'h' if g == na else 'a'}'>{crests.img(g, 22)}<b>Ventaja {e(nombres.del_(g))}</b></span>"
            f"<span class='cj-wt'>{e(_frase(t))}</span>")


def _panel_asp(a: dict, team: str, lado: str, lo: float, hi: float, i: int, on: bool) -> str:
    v, p, g = a["v"][team], a["p"][team], a["liga"]
    pos = lambda z: 100 * (z - lo) / (hi - lo)
    cl, txt = _etiqueta(a, p)
    s1 = a["s1"].format(v=_fmt(a["f"], v), liga=_fmt(a["f"], g["media"]))
    texto = _frase(f"{s1} {_nivel(a, p)}")
    esc = (f"<div class='cj-sc'><div class='cj-sm'><span style='--x:{pos(g['media']):.1f}%'>liga {e(_fmt(a['f'], g['media']))}</span></div>"
           f"<div class='cj-tr'><i class='cj-lg' style='left:{pos(g['media']):.1f}%'></i>"
           f"<span class='cj-pin' style='left:{pos(v):.1f}%'>{crests.img(team, 19)}</span></div>"
           f"<div class='cj-ex'><span>{e(_fmt(a['f'], g['min']))}</span><span>{e(_fmt(a['f'], g['max']))}</span></div></div>")
    return (f"<div class='cj-dm' data-cj='{i}'{'' if on else ' hidden'}><small class='cj-tag {cl}'>{txt}</small>"
            f"<div class='cj-big'>{e(_fmt(a['f'], v))}</div>{esc}<p>{e(texto)}</p></div>")


def _panel_marc(est: dict, team: str, i: int, on: bool) -> str:
    gan, emp, per = est[team]
    mx = max(max(v) for v in est.values())
    bars = "".join(f"<div class='cj-bar'><b>{e(_fmt('d1', x))}</b><i style='height:{max(3, 80 * x / mx):.0f}px'></i><small>{lab}</small></div>"
                   for x, lab in ((gan, "Ganando"), (emp, "Empatando"), (per, "Perdiendo")))
    s1 = f"Tira {_fmt('d1', gan)} veces cada 90 minutos si gana, {_fmt('d1', emp)} si empata y {_fmt('d1', per)} si pierde."
    pa = []
    if gan / emp <= .8:
        pa.append("se encoge cuando gana")
    elif gan / emp >= 1.2:
        pa.append("aprieta más cuando gana")
    if per / emp >= 1.2:
        pa.append("se lanza cuando pierde")
    elif per / emp <= .8:
        pa.append("se hunde cuando pierde")
    s2 = (" y ".join(pa)[0].upper() + " y ".join(pa)[1:] + ".") if pa else "Apenas cambia su juego gane, empate o pierda."
    return (f"<div class='cj-dm' data-cj='{i}'{'' if on else ' hidden'}><small class='cj-tag estilo'>Estilo</small>"
            f"<div class='cj-bars'>{bars}</div><p>{e(_frase(f'{s1} {s2}'))}</p></div>")


def _linea_marc(est: dict, na: str, nb: str) -> str:
    cambio = {nm: max(abs(est[nm][0] / est[nm][1] - 1), abs(est[nm][2] / est[nm][1] - 1)) for nm in (na, nb)}
    ca, cb = cambio[na], cambio[nb]
    if abs(ca - cb) < .15:
        t = "los dos cambian poco su juego según el marcador" if max(ca, cb) < .2 else "los dos cambian mucho su juego según el marcador"
        return f"<span class='cj-wv ig v'><b>Igualados</b></span><span class='cj-wt'>{e(t[0].upper() + t[1:])}</span>"
    g, otro = (na, nb) if ca > cb else (nb, na)
    return (f"<span class='cj-wv {'h' if g == na else 'a'}'>{crests.img(g, 22)}</span>"
            f"<span class='cj-wt'>{e(_frase(f'{nombres.el(g, True)} cambia más su juego según el marcador que {nombres.el(otro)}'))}</span>")


def html_bloque(L: dict, na: str, nb: str) -> str:
    """El bloque entero («» si hay menos de tres aspectos con datos: entonces la ficha sale como antes)."""
    try:
        asp = _aspectos(L, na, nb)
        est = _marcador(L, na, nb)
        if len(asp) + (1 if est else 0) < 3:      # sin narración (Segunda): las cifras de la estadística básica
            asp = asp + _aspectos_base(L, na, nb)
    except Exception:
        return ""
    if len(asp) + (1 if est else 0) < 3:
        return ""
    # el aspecto con el que se abre: donde más se separan los dos frente a la liga
    dif = [abs(a["p"][na] - a["p"][nb]) for a in asp]
    ini = max(range(len(asp)), key=lambda j: dif[j]) if asp else 0
    chips = "".join(f"<button type='button' class='cj-ch{' on ini' if j == ini else ''}' data-cjb='{j}' aria-pressed='{'true' if j == ini else 'false'}'>{e(a['etq'])}</button>"
                    for j, a in enumerate(asp))
    wins = "".join(f"<div class='cj-win' data-cj='{j}'{'' if j == ini else ' hidden'}>{_linea(a, na, nb)}</div>" for j, a in enumerate(asp))
    if est:
        j = len(asp)
        on = not asp
        chips += f"<button type='button' class='cj-ch{' on ini' if on else ''}' data-cjb='{j}' aria-pressed='{'true' if on else 'false'}'>Según el marcador</button>"
        wins += f"<div class='cj-win' data-cj='{j}'{'' if on else ' hidden'}>{_linea_marc(est, na, nb)}</div>"
    cols = ""
    for nm, lado in ((na, "h"), (nb, "a")):
        dms = ""
        for j, a in enumerate(asp):
            vs = [a["v"][na], a["v"][nb], a["liga"]["min"], a["liga"]["max"]]
            lo, hi = min(vs), max(vs)
            pad = (hi - lo) * .04 or .01
            dms += _panel_asp(a, nm, lado, lo - pad, hi + pad, j, j == ini)
        if est:
            dms += _panel_marc(est, nm, len(asp), not asp)
        cols += (f"<section class='cj-t {lado}'><header>{crests.img(nm, 48)}<div><h4>{nombres.doble(nm)}</h4>"
                 f"<p class='cj-r'>{e(_resumen(nm, asp))}</p></div></header><div class='cj-dms'>{dms}</div></section>")
    return (f"<div class='cj'><p class='cj-h'>Toca un aspecto para compararlos</p><div class='cj-chs' role='group' aria-label='Aspecto'>{chips}</div>"
            f"<div class='cj-wins' aria-live='polite'>{wins}</div><div class='cj-cols'>{cols}</div></div>")


# ---------------------------------------------------------------------------------------------------- estilos
CSS = """
/* Cómo juega cada uno, opción C (21/12/2026): dos bloques y una sola fila de aspectos */
.cj { display: block; text-align: left; }
.cj-h { margin: 0 0 8px; font: 700 10.5px var(--display); letter-spacing: .12em; text-transform: uppercase; color: var(--muted); text-align: left !important; }
.cj-chs { display: flex; flex-wrap: wrap; gap: 7px; }
.cj .cj-ch { min-height: 44px; padding: 8px 14px; background: #fff; border: 0; border-radius: 0; box-shadow: 0 1px 3px rgba(18,38,58,.16), 0 1px 1px rgba(18,38,58,.06); font: 700 13.5px/1.2 var(--body); color: var(--navy); text-align: left; transition: background .15s, color .15s, transform .15s; }
.cj .cj-ch:hover { transform: translateY(-1px); background: #fff; color: var(--navy); box-shadow: 0 3px 8px rgba(18,38,58,.2); }
/* 21/12/2026 · en el móvil, una fila que se desliza (como el índice) con el aspecto de apertura el primero */
@media (max-width: 640px) {
  .cj-chs { flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; padding: 3px 2px 8px; -webkit-mask-image: linear-gradient(90deg, #000 86%, transparent); mask-image: linear-gradient(90deg, #000 86%, transparent); }
  .cj-chs::-webkit-scrollbar { display: none; }
  .cj .cj-ch { flex: none; white-space: nowrap; } .cj .cj-ch.ini { order: -1; }
}
.cj .cj-ch.on { background: var(--navy); color: #fff; border-color: var(--navy); box-shadow: inset 0 -3px 0 var(--ambar, #f0b23e); }
.cj .cj-ch:focus-visible { outline: 3px solid var(--ambar, #f0b23e); outline-offset: 2px; }
.cj-wins { margin: 14px 0 12px; }
.cj-win { display: flex; align-items: center; gap: 12px; padding: 10px 14px; background: #fff; box-shadow: inset 4px 0 0 var(--ambar, #f0b23e), var(--sombra, 0 1px 0 rgba(18,38,58,.08), 0 10px 24px -20px rgba(18,38,58,.5)); animation: cj-ent .35s backwards; }
.cj-win[hidden], .cj-dm[hidden] { display: none; }
.cj-wv { flex: none; display: inline-flex; align-items: center; gap: 7px; }
.cj-wv b { padding: 3px 9px; background: var(--surface-2, #f1f4f8); font: 700 11.5px var(--display); letter-spacing: .05em; text-transform: uppercase; color: var(--navy); white-space: nowrap; box-shadow: inset 3px 0 0 var(--c, var(--navy)); }
.cj-wv.v b::after { content: ":"; } .cj-wv.h { --c: var(--ch, #e0241f); } .cj-wv.a { --c: var(--ca, #0067b1); } .cj-wv.ig b { box-shadow: inset 3px 0 0 var(--line-2); color: var(--muted); }
.cj-wt { font: 500 15.5px/1.35 var(--lectura); color: var(--navy); text-align: left; }
.cj-cols { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; align-items: start; }
.cj-t { min-width: 0; background: var(--surface-2, #f1f4f8); border-top: 4px solid var(--c); padding: 16px 16px 14px; }
.cj-t.h { --c: var(--ch, #e0241f); } .cj-t.a { --c: var(--ca, #0067b1); }
.cj-t > header { display: flex; gap: 12px; align-items: flex-start; margin-bottom: 12px; }
.cj-t > header .cr { flex: none; }
.cj-t h4 { margin: 0 0 3px; font: 400 23px/1.05 var(--titular); text-transform: uppercase; letter-spacing: .02em; color: var(--navy); }
.cj-r { margin: 0; font: 500 14.5px/1.45 var(--lectura); color: var(--fg); text-align: justify; hyphens: auto; }
.cj-dms { background: #fff; padding: 14px 16px; box-shadow: var(--sombra, 0 1px 0 rgba(18,38,58,.08), 0 10px 24px -20px rgba(18,38,58,.5)); min-height: 236px; }
.cj-dm { animation: cj-ent .35s backwards; }
@keyframes cj-ent { from { opacity: 0; transform: translateY(5px); } }
.cj-tag { display: inline-block; margin: 0 0 4px; font: 700 10px var(--display); letter-spacing: .1em; text-transform: uppercase; color: var(--muted); }
.cj-tag.fuerte { color: #1b6b45; } .cj-tag.debil { color: #9a6200; }
.cj-big { margin-bottom: 6px; font: 400 46px/1 var(--titular); color: var(--navy); }
.cj-sc { margin: 2px 0 10px; }
.cj-sm { position: relative; height: 17px; }
.cj-sm span { position: absolute; left: clamp(30px, var(--x), calc(100% - 30px)); transform: translateX(-50%); bottom: 1px; white-space: nowrap; font: 700 10.5px var(--display); letter-spacing: .07em; text-transform: uppercase; color: var(--navy); }
.cj-tr { position: relative; height: 32px; }
.cj-tr::before { content: ""; position: absolute; left: 0; right: 0; top: 50%; height: 6px; margin-top: -3px; background: #dde5ee; border-radius: 3px; }
.cj-lg { position: absolute; top: -1px; bottom: -1px; width: 0; margin-left: -1px; border-left: 2px dashed var(--navy); opacity: .6; }
.cj-pin { position: absolute; top: 50%; width: 28px; height: 28px; margin: -14px 0 0 -14px; display: grid; place-items: center; border-radius: 50% !important; background: #fff; box-shadow: 0 0 0 3px var(--c), 0 3px 8px rgba(18,38,58,.3); animation: cj-ent .5s backwards; }
.cj-ex { display: flex; justify-content: space-between; margin-top: 1px; font: 500 10.5px var(--display); color: #6b7886; }
.cj-dm p { margin: 0; font: 400 14.5px/1.5 var(--lectura); color: var(--fg); text-align: justify; hyphens: auto; }
.cj-bars { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; height: 128px; align-items: end; margin: 2px 0 12px; }
.cj-bar { position: relative; display: flex; flex-direction: column; justify-content: flex-end; align-items: center; height: 100%; padding-bottom: 18px; }
.cj-bar i { display: block; flex-shrink: 0; width: 100%; max-width: 70px; background: var(--c); min-height: 3px; transform-origin: bottom; animation: cj-gr .5s backwards; }
@keyframes cj-gr { from { transform: scaleY(0); } }
.cj-bar b { margin-bottom: 3px; font: 400 20px/1.1 var(--titular); color: var(--navy); }
.cj-bar small { position: absolute; bottom: 0; font: 700 10.5px var(--display); letter-spacing: .06em; text-transform: uppercase; color: var(--muted); }
@media (prefers-reduced-motion: reduce) { .cj-win, .cj-dm, .cj-pin, .cj-bar i { animation: none; } .cj .cj-ch { transition: none; } }
@media (max-width: 760px) {
  .cj-cols { grid-template-columns: 1fr; }
  .cj-win { flex-direction: column; align-items: flex-start; gap: 6px; }
  .cj-dms { min-height: 0; }
  .cj-t h4 { font-size: 21px; }
}
"""

JS = r"""
  document.addEventListener("click", ev => {   // «Cómo juega cada uno»: una sola fila de aspectos para los dos equipos (21/12/2026)
    const b = ev.target.closest(".cj-ch"); if (!b) return;
    const root = b.closest(".cj"); if (!root) return;
    root.querySelectorAll(".cj-ch").forEach(x => { const on = x === b; x.classList.toggle("on", on); x.setAttribute("aria-pressed", String(on)); });
    root.querySelectorAll("[data-cj]").forEach(x => { x.hidden = x.dataset.cj !== b.dataset.cjb; });
  });
"""
