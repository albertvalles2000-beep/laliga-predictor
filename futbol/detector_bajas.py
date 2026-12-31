"""Detector de bajas en prensa (aprobado el 14/12/2026, «Detector de bajas en prensa»).

Para los partidos de los próximos días busca, en los titulares de prensa ya guardados (`data/[segunda/]news.json`), los que
dan a un jugador de la plantilla como baja: lesión, operación, sanción, descarte o «se pierde» el partido. Los agrupa por
jugador y cuenta los medios distintos con la misma regla que `bajas add` (`fuentes.validar`: una fuente oficial vale sola;
de prensa hacen falta tres medios distintos, y los del mismo grupo cuentan como uno).

No apunta nada solo: propone el comando `bajas add` con los enlaces copiados tal cual. Quien prepara el prepartido lee los
artículos, pone el motivo que dé la fuente y lo apunta si pasa la regla. Un titular de «duda», «podría» o «vuelve» no es baja.
"""
from __future__ import annotations

import re
import unicodedata

import pandas as pd

from . import bajas as _bj
from . import config, db, fuentes, news

# lo que en un titular dice que el jugador no juega
_BAJA = re.compile(
    r"(?i)\bbaja\b|\bse pierde\b|\bno estar[áa]\b|\bno jugar[áa]\b|\bno llega\b|\bfuera (?:hasta|para|ante|contra|de la (?:lista|convocatoria))\b"
    r"|\blesi[oó]n\b|\blesionad[oa]\b|\brotura\b|\bse rompe\b|\boperad[oa]\b|\bpasar[áa] por el quir[oó]fano\b|\bintervenid[oa]\b"
    r"|\bdescartad[oa]\b|\bdescarta\b|\bsancionad[oa]\b|\bsanci[oó]n\b|\bsuspendid[oa]\b|\bno viaja\b|\bno entra en la (?:lista|convocatoria)\b"
    r"|\bse lesiona\b|\bse rompi[oó]\b|\bK\.?O\.?\b|\b(?:semanas?|mes|meses) sin (?=(?-i:[A-ZÁÉÍÓÚÑ]))"   # «Casi un mes sin Courtois» (31/12/2026)
    r"|\bse queda fuera\b|\bcausa baja\b|\bsemanas de baja\b|\bmeses de baja\b|\bfractura\b|\bligamento\b|\bmenisco\b")
# lo que dice lo contrario o deja la baja en el aire
_NO = re.compile(
    r"(?i)\bduda\b|\bdudas\b|\bpodr[íi]a\b|\bpuede\b|\ben el aire\b|\bvuelve\b|\bregresa\b|\brecupera\b|\brecuperad[oa]\b"
    r"|\balta\b|\bya entrena\b|\bentrena con el grupo\b|\bllega a tiempo\b|\bse salva\b|\bno es grave\b|\bdescarta(?:n|do)? (?:la )?lesi[oó]n\b"
    r"|\bevita\b|\bsusto\b|\bpendiente\b|\b¿|\bse expone\b|\bno descarta\b|\bdescarta\w* (?:una |la )?lesi[oó]n\b"
    r"|\bdescarta\w* (?:la |el |su |una )?(?:marcha|salida|venta|fichaje|traspaso|cesi[oó]n)\b"
    r"|\btoma el testigo\b|\bsustitut[oa]\b|\breemplaz")


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s)


def plantillas(matches: pd.DataFrame | None = None) -> dict:
    """{equipo: [jugadores de la temporada en curso]} desde la estadística de jugadores (ESPN)."""
    m = db.load_matches() if matches is None else matches
    ps = db.load_table("player_stats")
    if ps is None or ps.empty:
        return {}
    tem = m[m.played.astype(bool)].season.max()
    ids = set(m[m.season == tem].match_id)
    p = ps[ps.match_id.isin(ids)]
    return {t: sorted(set(g.player.dropna().astype(str))) for t, g in p.groupby("team")}


def _claves(nombre: str, plantilla: list[str]) -> list[str]:
    """Cómo puede salir un jugador en un titular: el nombre entero y, si nadie más de la plantilla lo comparte, el último
    apellido o el apodo de una palabra (de cuatro letras o más)."""
    n = _norm(nombre).split()
    if not n:
        return []
    out = [" ".join(n)]
    otros = [_norm(x).split() for x in plantilla if x != nombre]
    for k in ([n[-1]] if len(n) > 1 else [n[0]]):
        if len(k) >= 4 and not any(k in o for o in otros):
            out.append(k)
    return out


def detecta(dias: float = 4, matches: pd.DataFrame | None = None, ahora: pd.Timestamp | None = None) -> list[dict]:
    """Candidatos a baja de los partidos de los próximos `dias`: [{partido, equipo, jugador, enlaces, medios, vale,
    explicacion, titulares, comando}], primero los que ya pasan la regla."""
    m = db.load_matches() if matches is None else matches
    ahora = ahora or pd.Timestamp.now()
    fut = m[~m.played.astype(bool) & (m.date >= ahora.normalize()) & (m.date <= ahora + pd.Timedelta(days=dias))]
    if fut.empty:
        return []
    N = news.load()
    if N is None or N.empty:
        return []
    N = N.copy()
    N["date"] = pd.to_datetime(N.date, errors="coerce")
    N = N[N.date >= ahora - pd.Timedelta(days=8)]
    pl = plantillas(m)
    ya = {(b.get("equipo"), b.get("jugador")) for b in _bj.load()}
    out = []
    for r in fut.sort_values("date").itertuples():
        for t in (r.home, r.away):
            plant = pl.get(t) or []
            if not plant:
                continue
            claves = {j: _claves(j, plant) for j in plant}
            sub = N[(N.team == t) | N.title.astype(str).map(lambda x: news.nombra(t, x))]
            cand: dict = {}
            for x in sub.itertuples():
                tit = str(x.title or "")
                if not _BAJA.search(tit) or _NO.search(tit):
                    continue
                # el titular tiene que ser del equipo: su canal propio o que lo nombre
                if not (x.team == t or news.nombra(t, tit)):
                    continue
                tn = f" {_norm(tit)} "
                hits = [j for j, ks in claves.items() if any(f" {k} " in tn for k in ks)]
                if len(hits) != 1:          # ninguno o varios jugadores: no se sabe de quién habla
                    continue
                cand.setdefault(hits[0], []).append(x)
            for j, xs in cand.items():
                if (t, j) in ya:
                    continue
                enl, vistos = [], set()
                for x in sorted(xs, key=lambda z: z.date, reverse=True):
                    md = fuentes._medio(fuentes.dominio(x.link) or "")
                    if x.link and md not in vistos:
                        vistos.add(md)
                        enl.append(x.link)
                vale, por = fuentes.validar(enl)
                cmd = (f'python -m futbol {"--liga 2 " if config.SEGUNDA else ""}bajas add "{t}" "{j}" POS importancia '
                       + " ".join(f"--fuente {u}" for u in enl) + ' --motivo "<lo que diga la fuente>"')
                out.append({"partido": f"{r.home} - {r.away}", "match_id": r.match_id, "equipo": t, "jugador": j,
                            "enlaces": enl, "medios": len(vistos), "vale": vale, "explicacion": por,
                            "titulares": [f"{x.source}: {x.title}" for x in xs[:4]], "comando": cmd,
                            "ultima": str(max(x.date for x in xs))[:10]})
    return sorted(out, key=lambda c: (not c["vale"], -c["medios"], c["partido"]))


def informe(dias: float = 4) -> str:
    c = detecta(dias)
    if not c:
        return "Detector de bajas: ningún titular de baja nuevo en la prensa de estos días."
    L = [f"Detector de bajas: {sum(x['vale'] for x in c)} pasan la regla y {sum(not x['vale'] for x in c)} se quedan en duda."]
    for x in c:
        L.append(f"- {x['partido']} · {x['equipo']} · {x['jugador']}: {'PASA' if x['vale'] else 'duda'} ({x['explicacion']})")
        L += [f"    {t}" for t in x["titulares"]]
        if x["vale"]:
            L.append(f"    {x['comando']}")
    L.append("Antes de apuntar: leer los artículos, comprobar la convocatoria y poner el motivo que dé la fuente.")
    return "\n".join(L)
