"""Cuatro ideas del 20/12/2026 para la ficha del partido y la pestaña Jornada (Primera y Segunda). Todo lo secundario va
plegado en el desplegable de siempre (`details.pl-dd`):

- «El duelo» (ficha de un partido sin jugar, Resumen, después de «Cómo llegan»): el máximo goleador de cada equipo frente
  a frente y, para cada uno, el portero que se va a encontrar. Si alguno es baja se toma al siguiente y se dice.
- «El derbi» (solo los derbis clásicos de `ml.DERBIS_CLASICOS`): etiqueta «Derbi» en la cabecera y «El derbi en cifras»
  junto al cara a cara: victorias y empates en Liga, tarjetas frente a la media de la liga y la última victoria de cada uno.
- «La jornada en extremos» (pestaña Jornada, debajo del «Partido de la jornada»): los tres partidos que quedan con más
  goles, tarjetas, córners y tiros esperados, con la diferencia frente a la media de la liga. Los valores esperados son los
  mismos que enseña cada ficha (`registrar`, llamado desde `match_views` con su `_E`).
- «Los árbitros de la jornada» (debajo): una fila por partido con árbitro designado y las cifras de `arbitro.py`."""
from __future__ import annotations

import html
import unicodedata

import pandas as pd

from . import config, crests, nombres as N

e = html.escape
EXP: dict = {}            # match_id -> cifras esperadas del partido (las de la cabecera de su ficha)
_CACHE: dict = {}
DESDE = "2015-16"         # «El derbi en cifras»: desde esta temporada, y desde la primera de la base si es más antigua
_L9 = {0: "ninguno", 1: "uno", 2: "dos", 3: "tres", 4: "cuatro", 5: "cinco", 6: "seis", 7: "siete", 8: "ocho", 9: "nueve"}


def _liga() -> str:
    return "Segunda" if config.SEGUNDA else "Primera"


def _coma(v: float, d: int = 1) -> str:
    return f"{v:.{d}f}".replace(".", ",")


def _dif(v: float, avg: float) -> str:
    """Diferencia con la media, con signo y coma, sobre las cifras tal como se enseñan (sin «-0,0»)."""
    d = round(round(v + 1e-9, 1) - round(avg + 1e-9, 1), 1)
    if d == 0:
        return "0,0"
    return ("+" if d > 0 else "−") + _coma(abs(d))


def _en_media(v: float, avg: float) -> str:
    """La misma diferencia dicha con palabras («0,8 más que la media»), para cuando la cifra va suelta."""
    d = round(round(v + 1e-9, 1) - round(avg + 1e-9, 1), 1)
    return "Como la media" if d == 0 else f"{_coma(abs(d))} {'más' if d > 0 else 'menos'} que la media"


def _n9(k: int) -> str:
    return _L9.get(int(k), str(int(k)))


def _norm(s) -> str:
    t = "".join(c for c in unicodedata.normalize("NFKD", str(s or "")) if not unicodedata.combining(c))
    return " ".join(t.lower().split())


def _fin(v) -> bool:
    try:
        return v is not None and float(v) == float(v)
    except (TypeError, ValueError):
        return False


def _hora(ko) -> str:
    """«domingo 20 · 16:15» (la hora solo si el partido la tiene confirmada: entonces `ko` lleva zona)."""
    from . import report as R
    k = pd.Timestamp(ko)
    hora = f" · {k.tz_convert('Europe/Madrid'):%H:%M}" if k.tzinfo is not None else ""
    return R.fdate(k.tz_localize(None) if k.tzinfo is not None else k).lower() + hora


# ----------------------------------------------------------------------------------------------- el duelo
def _apellido(nombre: str) -> str:
    ps = str(nombre or "").split()
    if len(ps) <= 1:
        return " ".join(ps)
    if ps[-1].lower() in ("júnior", "junior", "jr", "jr.") or ps[-2].lower() in ("de", "da", "del", "van", "von", "di", "dos", "el", "al"):
        return " ".join(ps[-2:])
    return ps[-1]


def _jug_a(nombre: str, pid) -> str:
    """El nombre de un jugador como enlace a su ficha (el mismo que `report.jl`, con sus tildes)."""
    from . import report as R
    n = R._acentos(nombre, pid)
    return f"<a class='pl' href='#j/{R._pid(pid)}'>{e(n)}</a>"


def _prep(matches: pd.DataFrame) -> dict:
    """Lo jugado esta temporada por jugador (una vez por compilación) y quién ha jugado en los últimos seis partidos
    de su equipo (el que se fue en el mercado de invierno no cuenta como plantilla)."""
    from . import db
    jug = matches[matches.played.astype(bool)]
    cur = jug.season.max()
    key = (cur, len(jug), config.SEGUNDA)
    if _CACHE.get("prep", (None,))[0] == key:
        return _CACHE["prep"][1]
    mc = jug[jug.season == cur]
    ps = db.load_table("player_stats")
    ps = ps[ps.match_id.isin(set(mc.match_id))].dropna(subset=["player_id"]).copy()
    for c in ("minutes", "totalGoals", "goalAssists", "totalShots", "shotsOnTarget", "saves", "goalsConceded"):
        ps[c] = pd.to_numeric(ps[c], errors="coerce")
    activos = {}
    for t in set(mc.home) | set(mc.away):
        ult = set(mc[(mc.home == t) | (mc.away == t)].sort_values("date").tail(6).match_id)
        s = ps[(ps.team == t) & ps.match_id.isin(ult) & (ps.minutes > 0)]
        activos[t] = set(s.player_id)
    out = {"ps": N.un_nombre(ps), "activos": activos}
    _CACHE["prep"] = (key, out)
    return out


def _bajas(bj: list, team: str) -> dict:
    al = N.alias()      # las bajas pueden traer la otra forma del nombre
    return {_norm(al.get((team, b.get("jugador")), b.get("jugador"))): b for b in (bj or []) if b.get("equipo") == team}


def _goleador(P: dict, team: str, bj: list):
    """(el máximo goleador disponible del equipo, el que lo era y es baja o None)."""
    ps = P["ps"]
    from . import fichajes
    x = ps[(ps.team == team) & ~ps.player.isin(N.unificados(team, fichajes.se_fue(team)))]
    if x.empty:
        return None, None
    g = x.groupby("player_id").agg(player=("player", "last"), goles=("totalGoals", "sum"), asis=("goalAssists", "sum"),
                                    tiros=("totalShots", "sum"), puerta=("shotsOnTarget", "sum"), mins=("minutes", "sum"))
    g = g.sort_values(["goles", "asis", "mins"], ascending=[False, False, True])
    baja = _bajas(bj, team)
    omitido = None
    for pid, f in g.iterrows():
        b = baja.get(_norm(f.player))
        if b is not None:
            omitido = omitido or (pid, f, b)
            continue
        if pid not in P["activos"].get(team, set()):
            continue
        return (pid, f), omitido
    return None, omitido


def _portero(P: dict, team: str, bj: list):
    """(el portero que jugará, el titular si es baja o None): el de más minutos que no sea baja."""
    ps = P["ps"]
    from . import fichajes
    x = ps[(ps.team == team) & ~ps.player.isin(N.unificados(team, fichajes.se_fue(team)))]
    ids = set(x[x.pos == "G"].player_id)
    if not ids:
        return None, None
    y = x[x.player_id.isin(ids)]
    g = y.groupby("player_id").agg(player=("player", "last"), encaj=("goalsConceded", "sum"), paradas=("saves", "sum"),
                                    mins=("minutes", "sum"), pj=("minutes", lambda s: int((s > 0).sum())))
    g = g.sort_values("mins", ascending=False)
    baja = _bajas(bj, team)
    omitido = None
    for pid, f in g.iterrows():
        b = baja.get(_norm(f.player))
        if b is not None:
            omitido = omitido or (pid, f, b)
            continue
        if f.pj <= 0:
            continue
        return (pid, f), omitido
    return None, omitido


def _motivo(b: dict) -> str:
    m = str(b.get("motivo") or "").strip().rstrip(".")
    return (m[:1].lower() + m[1:]) if m else "baja"


def duelo_html(r, matches: pd.DataFrame, bj: list) -> str:
    """«El duelo»: bloque con los dos máximos goleadores y el portero que se encuentra cada uno."""
    try:
        P = _prep(matches)
        gh, oh = _goleador(P, r.home, bj)
        ga, oa = _goleador(P, r.away, bj)
    except Exception as ex:
        print(f"[aviso] el duelo ({r.home}-{r.away}): {ex}")
        return ""
    if gh is None or ga is None:
        return ""
    (ph, fh), (pa, fa) = gh, ga
    if not (_fin(fh.goles) and _fin(fa.goles)) or fh.goles < 1 or fa.goles < 1:
        return ""
    try:
        gk_h, ogk_h = _portero(P, r.away, bj)      # el portero que se encuentra el goleador local
        gk_a, ogk_a = _portero(P, r.home, bj)
    except Exception:
        gk_h = gk_a = ogk_h = ogk_a = None

    def gl(n: float) -> str:
        n = int(n)
        return f"{n} {'gol' if n == 1 else 'goles'}"

    def pq(f):
        return 100 * f.puerta / f.tiros if f.tiros else None
    filas = [("Goles", fh.goles, fa.goles, lambda v: f"{int(v)}"), ("Asistencias", fh.asis, fa.asis, lambda v: f"{int(v)}"),
             ("Tiros", fh.tiros, fa.tiros, lambda v: f"{int(v)}"), ("A puerta", fh.puerta, fa.puerta, lambda v: f"{int(v)}"),
             ("Puntería", pq(fh), pq(fa), lambda v: f"{v:.0f} %")]
    cmp_ = ""
    for lab, a, b, fmt in filas:
        if not (_fin(a) and _fin(b)):
            continue
        tot = (a + b) or 1
        cmp_ += (f"<div class='cmp-r'><span class='va{' w' if a > b else ''}'>{fmt(a)}</span><span class='bars'>"
                 f"<i class='ba' style='width:{100 * a / tot:.0f}%'></i><i class='bb' style='width:{100 * b / tot:.0f}%'></i></span>"
                 f"<span class='vb{' w' if b > a else ''}'>{fmt(b)}</span><small>{e(lab)}</small></div>")

    def cab(t, pid, f, lado):
        return (f"<div class='jx-pj {lado}'>{crests.img(t, 40)}<div><b>{_jug_a(f.player, pid)}</b>"
                f"<small>{e(N.corto(t))} · máximo goleador</small></div></div>")
    head = f"<div class='jx-du-h'>{cab(r.home, ph, fh, 'h')}<span class='jx-vs' aria-hidden='true'>vs</span>{cab(r.away, pa, fa, 'a')}</div>"

    notas = []
    for t, om, (pid, f) in ((r.home, oh, (ph, fh)), (r.away, oa, (pa, fa))):
        if om:
            opid, of, ob = om
            notas.append(f"{N.el(t, True)} no cuenta con {_jug_a(of.player, opid)} ({gl(of.goles)}): {e(_motivo(ob))}. "
                         f"Se toma a {_jug_a(f.player, pid)}, el siguiente.")

    def porteros(gk, ogk, t_gk, goleador_f):
        if not gk:
            if not ogk:
                return ""
            opid, of, ob = ogk       # su portero es baja y no hay otro con partidos: se dice y no se inventa
            return (f"<div class='jx-gk'><span class='jx-gk-t'>Se encuentra con</span>{crests.img(t_gk, 22)}"
                    f"<p>{_jug_a(of.player, opid)}, su portero, es baja ({e(_motivo(ob))}) y {N.el(t_gk)} no tiene otro con partidos "
                    f"esta temporada.</p></div>")
        pid, f = gk
        txt = (f"{{G}} ha encajado {gl(f.encaj) if f.encaj else 'ningún gol'} y hecho "
               f"{int(f.paradas) if _fin(f.paradas) else 0} {'parada' if _fin(f.paradas) and int(f.paradas) == 1 else 'paradas'} "
               f"en {f.pj} {'partido' if f.pj == 1 else 'partidos'} con {N.el(t_gk)}.")
        txt = e(N.letra9(txt.replace("{G}", "§")).replace("§", "{G}")).replace("{G}", _jug_a(f.player, pid))
        pre = ""
        if ogk:
            opid, of, ob = ogk
            pre = (f"<em class='jx-ba'>{_jug_a(of.player, opid)}, el portero habitual, es baja ({e(_motivo(ob))}): "
                   f"se toma al siguiente.</em> ")
        return (f"<div class='jx-gk'><span class='jx-gk-t'>Se encuentra con</span>{crests.img(t_gk, 22)}"
                f"<p>{pre}{txt}</p></div>")
    gks = (f"<div class='jx-gks'>{porteros(gk_h, ogk_h, r.away, fh)}{porteros(gk_a, ogk_a, r.home, fa)}</div>"
           if (gk_h or gk_a) else "")
    nota = "".join(f"<p class='jx-nota'>{n}</p>" for n in notas)
    # 20/12/2026, orden nuevo de la ficha, aprobado por el usuario: «El duelo» es un bloque normal y abierto, con su título
    return f"<div class='panel jx-p'><h3>El duelo</h3>{nota}{head}<div class='cmp'>{cmp_}</div>{gks}</div>"


# ------------------------------------------------------------------------------------------------- el derbi
def es_derbi(home: str, away: str) -> bool:
    from .ml import es_derbi as _d
    return _d(home, away)


def etiqueta(home: str, away: str) -> str:
    """La etiqueta «Derbi» de la cabecera «Estadio»."""
    return "<span class='fh-derbi'>Derbi</span>" if es_derbi(home, away) else ""


def _tarjetas(mdf: pd.DataFrame) -> pd.Series:
    """Tarjetas (amarillas y rojas) por partido: de cada partido, la cifra mayor entre la tabla y las actas de los
    jugadores (la tabla trae algún 0 que no es; ver `arbitro.base`)."""
    from . import db
    x = mdf.copy()
    for c in ("hy", "ay", "hr", "ar"):
        x[c] = pd.to_numeric(x[c], errors="coerce")
    try:
        if "ps_tj" not in _CACHE:
            ps = db.load_table("player_stats")
            _CACHE["ps_tj"] = (ps.groupby(["match_id", "side"])[["yellowCards", "redCards"]].sum().unstack(), )
        g = _CACHE["ps_tj"][0]
        x = x.set_index("match_id")
        for col, k, sd in (("hy", "yellowCards", "home"), ("ay", "yellowCards", "away"), ("hr", "redCards", "home"), ("ar", "redCards", "away")):
            if (k, sd) in g:
                x[col] = pd.concat([x[col], g[(k, sd)].reindex(x.index)], axis=1).max(axis=1)
        x = x.reset_index()
    except Exception:
        pass
    return (x.hy + x.ay + x.hr.fillna(0) + x.ar.fillna(0)).where(x.hy.notna() & x.ay.notna())


def _balance(g: pd.DataFrame, H: str, A: str) -> tuple[int, int, int]:
    wh = int(((g.home == H) & (g.fthg > g.ftag)).sum() + ((g.away == H) & (g.ftag > g.fthg)).sum())
    wa = int(((g.home == A) & (g.fthg > g.ftag)).sum() + ((g.away == A) & (g.ftag > g.fthg)).sum())
    return wh, len(g) - wh - wa, wa


def derbi_html(r, matches: pd.DataFrame) -> str:
    """«El derbi en cifras»: una línea a la vista y, plegado, el balance, las tarjetas y la última victoria de cada uno."""
    H, A = r.home, r.away
    if not es_derbi(H, A):
        return ""
    from . import report as R
    try:
        jug = matches[matches.played.astype(bool)]
        g = jug[((jug.home == H) & (jug.away == A)) | ((jug.home == A) & (jug.away == H))].sort_values("date")
        g = g[g.match_id != r.match_id]
        if g.empty:
            return ""
        rec = g[g.season >= DESDE]
        primera = g.season.min()
        ch, ca = R.colores_partido(H, A)

        def bal(sub, tit):
            wh, d, wa = _balance(sub, H, A)
            w = lambda k: f"flex:{k}"
            return (f"<div class='jx-per'><h4>{e(tit)}</h4><div class='h2x-b'><div class='h2x-s h'>{crests.img(H, 30)}<b>{wh}</b>"
                    f"<span>{'victoria' if wh == 1 else 'victorias'}</span></div>"
                    f"<div class='h2x-s x'><b>{d}</b><span>{'empate' if d == 1 else 'empates'}</span></div>"
                    f"<div class='h2x-s a'><span>{'victoria' if wa == 1 else 'victorias'}</span><b>{wa}</b>{crests.img(A, 30)}</div></div>"
                    f"<div class='h2x-bar' aria-hidden='true'><i class='h' style='{w(wh)};background:{ch}'></i><i class='x' style='{w(d)}'></i>"
                    f"<i class='a' style='{w(wa)};background:{ca}'></i></div>"
                    f"<p class='h2x-n'>{len(sub)} {'partido' if len(sub) == 1 else 'partidos'} de liga</p></div>")
        bloques = ""
        desde = rec.season.min() if len(rec) else DESDE      # la base de Segunda empieza en la 2021-22
        if len(rec):
            bloques += bal(rec, f"Desde la {desde}")
        if primera < desde:
            bloques += bal(g, f"En {_liga()} desde la {primera}")
        # a la vista: una línea con el balance reciente (o el de siempre si no hay reciente)
        base_ = rec if len(rec) else g
        wh, d, wa = _balance(base_, H, A)
        cuando = f"desde la {desde}" if len(rec) else f"desde la {base_.season.min()}"
        linea = (f"En Liga, {cuando}: {N.el(H)} {'no ganó ninguno' if wh == 0 else 'ganó ' + _n9(wh)}, {N.el(A)} "
                 f"{'ninguno' if wa == 0 else _n9(wa)} y {'no hubo empates' if d == 0 else 'empataron ' + _n9(d)}.")
        # tarjetas por derbi frente a la media de la liga en esas mismas temporadas
        tj = _tarjetas(base_)
        tj_l = _tarjetas(jug[jug.season >= base_.season.min()])
        tarj = ""
        if tj.notna().sum() >= 2 and tj_l.notna().sum() >= 20:
            a_, b_ = tj.mean(), tj_l.mean()
            tarj = (f"<div class='jx-k'><span class='jx-kt'>Tarjetas por derbi</span><b>{_coma(a_)}</b>"
                    f"<small>la media de la liga en esas temporadas: {_coma(b_)}</small><em>{_en_media(a_, b_)}</em></div>")
        # la última victoria de cada uno
        ult = ""
        for t in (H, A):
            gan = g[((g.home == t) & (g.fthg > g.ftag)) | ((g.away == t) & (g.ftag > g.fthg))]
            if len(gan):
                p = gan.iloc[-1]
                ult += f"<li>{crests.img(t, 22)}<span><b>{e(N.corto(t))}</b><span class='jx-uv'>{R.meeting_link_ligero(p)}</span></span></li>"
            else:
                ult += f"<li>{crests.img(t, 22)}<span><b>{e(N.corto(t))}</b><i>No ha ganado en lo que tenemos.</i></span></li>"
        cuerpo = (f"{bloques}<div class='jx-g2'>{tarj}<div class='jx-ult'><span class='jx-kt'>La última victoria de cada uno</span>"
                  f"<ul>{ult}</ul></div></div>")
        return (f"<div class='panel jx-derbi'><h3>El derbi en cifras</h3><p class='jx-l'>{e(linea)}</p>"
                f"<details class='pl-dd'><summary>Ver el derbi en cifras</summary>{cuerpo}</details></div>")
    except Exception as ex:
        print(f"[aviso] el derbi ({H}-{A}): {ex}")
        return ""


# ------------------------------------------------------------------------------------ la jornada en extremos
def registrar(mid: str, E: dict) -> None:
    """Guarda las cifras esperadas de un partido: las mismas que ya enseña su ficha (`_E` de `match_views`)."""
    try:
        g = lambda *ks: sum(float(E[k]) for k in ks) if all(_fin(E.get(k)) for k in ks) else None
        EXP[mid] = {"goles": g("home_goals", "away_goals"), "tarj": g("hcards", "acards"), "corn": g("hc", "ac"), "tiros": g("hs", "as")}
    except Exception:
        EXP.pop(mid, None)


def medias(matches: pd.DataFrame) -> dict:
    """Medias de la liga esta temporada por partido (goles, tarjetas, córners, tiros) y cuántos partidos las sostienen."""
    from . import arbitro as _arb
    jug = matches[matches.played.astype(bool)]
    key = (jug.season.max(), len(jug), config.SEGUNDA)
    if _CACHE.get("med", (None,))[0] == key:
        return _CACHE["med"][1]
    _, _, mc, _, _, _ = _arb.base(matches)
    for c in ("fthg", "ftag", "hc", "ac", "hs", "as_"):
        mc[c] = pd.to_numeric(mc[c], errors="coerce")
    out = {}
    out["goles"] = ((mc.fthg + mc.ftag).mean(), int((mc.fthg + mc.ftag).notna().sum()))
    tj = (mc.hy + mc.ay + mc.hr.fillna(0) + mc.ar.fillna(0))
    out["tarj"] = (tj.mean(), int(tj.notna().sum()))
    c = mc.dropna(subset=["hc", "ac"])
    out["corn"] = ((c.hc + c.ac).mean(), len(c))
    s = mc.dropna(subset=["hs", "as_"])
    s = s[s.hs > 0]
    out["tiros"] = ((s.hs + s["as_"]).mean(), len(s))
    _CACHE["med"] = (key, out)
    return out


_ICO = {
    "goles": "<svg viewBox='0 0 24 24' width='20' height='20' fill='none' stroke='currentColor' stroke-width='1.7' stroke-linejoin='round' stroke-linecap='round' aria-hidden='true'><circle cx='12' cy='12' r='9'/><path d='M12 7.5l4 2.9-1.5 4.7h-5L8 10.4z'/></svg>",
    "tarj": "<svg viewBox='0 0 24 24' width='20' height='20' aria-hidden='true'><rect x='6' y='3' width='12' height='18' rx='1.5' fill='currentColor' transform='rotate(8 12 12)'/></svg>",
    "corn": "<svg viewBox='0 0 24 24' width='20' height='20' fill='none' stroke='currentColor' stroke-width='1.7' stroke-linejoin='round' stroke-linecap='round' aria-hidden='true'><path d='M7 21V3'/><path d='M7 3l10 3.5L7 10z' fill='currentColor'/><path d='M3 21h8'/></svg>",
    "tiros": "<svg viewBox='0 0 24 24' width='20' height='20' fill='none' stroke='currentColor' stroke-width='1.7' stroke-linejoin='round' stroke-linecap='round' aria-hidden='true'><path d='M3 20V6h18v14'/><path d='M3 11h18M3 16h18M8 6v14M13 6v14M18 6v14' stroke-width='1' opacity='.55'/></svg>",
}
_CAT = [("goles", "Goles", "Previstos en el partido", "Más goles previstos"),
        ("tarj", "Tarjetas", "Amarillas y rojas previstas", "Más tarjetas previstas"),
        ("corn", "Córners", "Previstos entre los dos equipos", "Más córners previstos"),
        ("tiros", "Remates", "Previstos entre los dos equipos", "Más remates previstos")]


def _par(x: dict) -> str:
    return f"{N.corto(x['home'])}–{N.corto(x['away'])}"


def _ranking(ic: str, tit: str, sub: str, k: str, xs: list, avg: float) -> str:
    cand = [(x, EXP[x["mid"]][k]) for x in xs if _fin((EXP.get(x["mid"]) or {}).get(k))]
    if len(cand) < 2 or not _fin(avg):
        return ""
    top = sorted(cand, key=lambda t: -t[1])[:3]
    esc = max(max(v for _, v in cand), avg) * 1.1
    lis = ""
    for i, (x, v) in enumerate(top, 1):
        lis += (f"<li style='--i:{i}'><a class='jx-rk' href='#{x['sid']}'><span class='jx-pos{' top' if i == 1 else ''}'>{i}</span>"
                f"<span class='jx-e'>{crests.img(x['home'], 22)}{crests.img(x['away'], 22)}<b>{e(N.corto(x['home']))} – {e(N.corto(x['away']))}</b></span>"
                f"<b class='jx-n'>{_coma(v)}</b>"
                f"<span class='jx-b'><u style='width:{100 * v / esc:.1f}%'></u><i style='left:{100 * avg / esc:.1f}%'></i></span>"
                f"<em class='jx-d'>{_dif(v, avg)}</em></a></li>")
    return (f"<article class='jx-r'><header><span class='jx-ic'>{_ICO[k]}</span><div><b>{e(tit)}</b><small>{e(sub)}</small></div></header>"
            f"<ol>{lis}</ol><p class='jx-ley'><i></i><span>Media de la liga: <b>{_coma(avg)}</b> por partido</span></p></article>")


def extremos_html(infos: list, matches: pd.DataFrame) -> str:
    xs = [x for x in infos if x.get("mid") in EXP]
    if len(xs) < 2:
        return ""
    med = medias(matches)
    cajas, resumen = [], []
    for k, tit, sub, rot in _CAT:
        avg, n = med.get(k, (None, 0))
        if n < 20:
            continue
        rk = _ranking(k, tit, sub, k, xs, avg)
        if not rk:
            continue
        cajas.append(rk)
        if k in ("goles", "tarj"):
            top = max((x for x in xs if _fin(EXP[x["mid"]].get(k))), key=lambda x: EXP[x["mid"]][k])
            resumen.append(f"{rot}: <a href='#{top['sid']}'>{e(_par(top))}</a> ({_coma(EXP[top['mid']][k])})")
    if not cajas:
        return ""
    return ("<div class='panel jx-ext'><h3>Previsiones de la jornada</h3>"
            f"<p class='jx-l'>{' · '.join(resumen)}</p>"
            "<details class='pl-dd'><summary>Ver las previsiones por partido</summary>"
            f"<p class='jx-fr'>Los tres partidos con la cifra prevista más alta en cada apartado, comparados con la media de la liga esta temporada.</p>"
            f"<div class='jx-gr'>{''.join(cajas)}</div></details></div>")


# ------------------------------------------------------------------------------------ los árbitros de la jornada
def arbitros_html(infos: list, matches: pd.DataFrame, todos: bool = True) -> str:
    from . import arbitro as _arb
    try:
        m, cur, mc, liga, pen, pen_ok = _arb.base(matches)
    except Exception as ex:
        print(f"[aviso] árbitros de la jornada: {ex}")
        return ""
    desig = _arb._designados()
    ref = dict(zip(matches.match_id, matches.referee))
    filas = []
    for x in sorted(infos, key=lambda x: pd.Timestamp(x["ko"]).tz_localize(None) if pd.Timestamp(x["ko"]).tzinfo is None else pd.Timestamp(x["ko"]).tz_convert("Europe/Madrid").tz_localize(None)):
        nom = ref.get(x["mid"])
        nom = nom.strip() if isinstance(nom, str) and nom.strip() else (desig.get(x["mid"]) or "").strip()
        pf = _arb.perfil(mc[mc.referee.astype(str).str.strip() == nom], pen, pen_ok) if nom else None
        filas.append((x, nom, pf))
    if not any(n for _, n, _ in filas):
        return ""
    avg = liga["am"]
    esc = max([p["am"] for _, n, p in filas if n and _fin(p["am"])] + [avg]) * 1.12
    quita_pen = config.SEGUNDA or not any(p is not None and p["pen"] is not None for _, _, p in filas)
    li = ""
    for i, (x, nom, p) in enumerate(filas):
        n = p["n"] if p else 0
        if not nom:   # sin árbitro conocido: «—»
            barra = "<span class='jx-ab'><span class='jx-k2'>Amarillas por partido</span><i class='jx-sin'>—</i></span>"
            rojas = pens = ""
            _ko = pd.Timestamp(x["ko"])
            _ko = _ko.tz_convert("UTC").tz_localize(None) if _ko.tzinfo is not None else _ko
            pl = ("Sin dato del árbitro" if _ko < pd.Timestamp.utcnow().tz_localize(None) - pd.Timedelta(hours=2)
                  else "Árbitro sin designar")   # 21/12/2026: un partido jugado no está «sin designar»
            anom = "<b class='jx-nd'>—</b>"
        elif n and _fin(p["am"]):
            barra = (f"<span class='jx-ab'><span class='jx-k2'>Amarillas por partido</span><b>{_coma(p['am'])}</b>"
                     f"<span class='jx-b'><u style='width:{100 * p['am'] / esc:.1f}%'></u><i style='left:{100 * avg / esc:.1f}%'></i></span>"
                     f"<em class='jx-d'>{_dif(p['am'], avg)}</em></span>")
            rojas = f"<span class='jx-c'><span class='jx-k2'>Rojas</span><b>{p['ro']}</b></span>"
            pens = "" if quita_pen else (f"<span class='jx-c'><span class='jx-k2'>Penaltis</span><b>{p['pen'] if p['pen'] is not None else '–'}</b></span>")
            pl = f"{n} {'partido' if n == 1 else 'partidos'} esta temporada"
            anom = _arb.arb_a(nom)
        else:
            barra = "<span class='jx-ab'><span class='jx-k2'>Amarillas por partido</span><i class='jx-sin'>Sin partidos dirigidos esta temporada</i></span>"
            rojas = pens = ""
            pl = "Sin partidos esta temporada"
            anom = _arb.arb_a(nom)
        li += (f"<li class='jx-ar' style='--i:{i}'><a class='jx-pt' href='#{x['sid']}'>{crests.img(x['home'], 22)}{crests.img(x['away'], 22)}"
               f"<span><b>{e(N.corto(x['home']))} – {e(N.corto(x['away']))}</b><small>{e(_hora(x['ko']))}</small></span></a>"
               f"<span class='jx-an'>{anom}<small>{e(pl)}</small></span>{barra}{rojas}{pens}</li>")
    pie = f"<p class='jx-ley'><i></i><span>Media de la liga: <b>{_coma(avg)}</b> amarillas por partido</span></p>"
    sp = " jx-sp" if quita_pen else ""
    return (f"<div class='panel jx-arb{sp}'><h3>Designaciones arbitrales</h3>"
            f"<p class='jx-fr'>{'Árbitro de cada partido de la jornada, los jugados y los que faltan,' if todos else 'Árbitro de los partidos que ya lo tienen'} y sus cifras esta temporada. El nombre abre su ficha.</p>"
            f"<div class='jx-hd' aria-hidden='true'><span>Partido</span><span>Árbitro</span><span>Amarillas por partido</span><span>Rojas</span>"
            f"{'' if quita_pen else '<span>Penaltis</span>'}</div>"
            f"<ol class='jx-al{' jx-sp' if quita_pen else ''}'>{li}</ol>{pie}</div>")


def _infos(J: dict, matches) -> list:
    if matches is None:
        return []
    return [x["info"] for x in J.get("up", []) if x.get("info")]


def _seguro(f, J: dict, matches) -> str:
    infos = _infos(J, matches)
    if not infos:
        return ""
    try:
        return f(infos, matches)
    except Exception as ex:
        print(f"[aviso] {f.__name__}: {ex}")
        return ""


def previsiones_html(J: dict, matches: pd.DataFrame | None) -> str:
    """«Previsiones de la jornada»: para los partidos que quedan por jugar. Vacío si no queda ninguno."""
    return _seguro(extremos_html, J, matches)


def designaciones_html(J: dict, matches: pd.DataFrame | None) -> str:
    """«Designaciones arbitrales»: todos los partidos de la jornada (21/12/2026: abierto y con los jugados, con el árbitro que los pitó)."""
    if matches is None:
        return ""
    infos = [x["info"] for x in J.get("up", []) + J.get("done", []) if x.get("info")]
    if not infos:
        return ""
    try:
        return arbitros_html(infos, matches, todos=len(infos) == len(J.get("up", [])) + len(J.get("done", [])))
    except Exception as ex:
        print(f"[aviso] arbitros_html: {ex}")
        return ""


def jornada_html(J: dict, matches: pd.DataFrame | None) -> str:
    return previsiones_html(J, matches) + designaciones_html(J, matches)


CSS = """
.jx-w { margin: 0 0 14px; }
.fh-top .fh-derbi { margin-right: auto; margin-left: 10px; padding: 3px 10px; background: #f0b23e; color: #12263a; transform: skewX(-8deg);
  font: 700 11px var(--display); letter-spacing: .14em; text-transform: uppercase; }
.jx-l { margin: 0; font: 500 15px/1.45 var(--body); color: var(--fg); text-align: justify; }
.jx-l a { font-weight: 700; color: #12263a; box-shadow: inset 0 -2px 0 #f0b23e; text-decoration: none; }
.jx-l a:hover { background: rgba(18,38,58,.06); }
.panel .jx-fr { margin: 0 0 14px; font: 500 13px/1.4 var(--body); color: var(--muted); text-align: justify; }
/* el duelo */
.jx-du > summary { text-align: left; }
.jx-p { gap: 14px; }
.jx-nota { margin: 0; padding: 9px 12px; background: #fff; border-left: 3px solid #f0b23e; box-shadow: 0 1px 6px rgba(18,38,58,.12); font: 400 14.5px/1.45 var(--body); text-align: justify; }
.jx-du-h { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); gap: 10px; align-items: center; }
.jx-pj { display: flex; align-items: center; gap: 10px; min-width: 0; } .jx-pj.a { flex-direction: row-reverse; text-align: right; }
.jx-pj b { display: block; font: 700 16px/1.15 var(--display); text-transform: uppercase; } .jx-pj small { display: block; font: 500 12px var(--body); color: var(--muted); }
.jx-vs { font: 400 14px var(--titular, "Anton"), sans-serif; color: var(--muted); letter-spacing: .08em; text-transform: uppercase; }
.jx-gks { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.jx-gk { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 4px 8px; align-content: start; padding: 10px 12px; background: var(--surface-2, #f1f4f8); border-left: 3px solid #f0b23e; }
.jx-gk-t { grid-column: 1 / -1; font: 700 11px var(--display); letter-spacing: .1em; text-transform: uppercase; color: #8a5a00; }
.jx-gk p { margin: 0; font: 400 14px/1.45 var(--body); text-align: justify; } .jx-ba { font-style: normal; color: var(--muted); }
/* el derbi */
.jx-per h4 { margin: 4px 0 6px; font: 700 12px var(--display); letter-spacing: .1em; text-transform: uppercase; color: #8a5a00; }
.jx-per + .jx-per { margin-top: 14px; }
.jx-g2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin-top: 14px; align-items: start; }
.jx-k { display: grid; gap: 3px; padding: 12px 14px; background: var(--surface-2, #f1f4f8); border-left: 3px solid #f0b23e; }
.jx-kt { font: 700 11px var(--display); letter-spacing: .1em; text-transform: uppercase; color: #8a5a00; }
.jx-k b { font: 400 34px/1 var(--titular, "Anton"), sans-serif; color: #12263a; } .jx-k small { font: 500 12.5px/1.35 var(--body); color: var(--muted); }
.jx-k em { font: 700 13px var(--display); font-style: normal; color: #12263a; }
.jx-ult { display: grid; gap: 8px; padding: 12px 14px; background: var(--surface-2, #f1f4f8); border-left: 3px solid #f0b23e; }
.jx-ult ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 10px; }
.jx-ult li { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 8px; align-items: start; }
.jx-ult li > span { display: grid; gap: 2px; min-width: 0; } .jx-ult li b { font: 700 13px var(--display); text-transform: uppercase; color: #12263a; }
.jx-uv, .jx-ult a.hl { font: 500 13.5px/1.35 var(--body); color: var(--fg); text-decoration: none; text-align: left; } .jx-ult a.hl span { white-space: nowrap; font: 700 12px var(--display); text-transform: uppercase; letter-spacing: .04em; color: #12263a; border-bottom: 2px solid #f0b23e; } .jx-ult i { font: 500 13px var(--body); color: var(--muted); }
/* la jornada en extremos y los árbitros */
.jx-ext, .jx-arb { margin: 0 0 14px; }
.jd > .jx-ext, .jd > .jx-arb { margin-top: 14px; }
.jx-an, .jx-an a, .jx-an small { text-align: left !important; text-align-last: left; hyphens: manual; word-spacing: normal; }   /* una celda de nombre no es redacción: no se justifica (21/12/2026) */
.jx-gr { display: grid; grid-template-columns: minmax(0, 1fr); gap: 18px; }
.jx-r { min-width: 0; display: grid; gap: 8px; align-content: start; }
.jx-r > header { display: flex; align-items: center; gap: 10px; border-bottom: 2px solid #12263a; padding-bottom: 7px; }
.jx-r > header > div { display: grid; gap: 1px; min-width: 0; }
.jx-r > header b { font: 400 18px/1.1 var(--titular, "Anton"), sans-serif; text-transform: uppercase; letter-spacing: .03em; color: #12263a; }
.jx-r > header small { font: 600 11.5px var(--display); color: var(--muted); }
.jx-ic { flex: none; width: 32px; height: 32px; display: grid; place-items: center; background: #12263a; color: #f0b23e; box-shadow: inset 0 -3px 0 #f0b23e; }
.jx-r ol, .jx-al { list-style: none; margin: 0; padding: 0; display: grid; }
.jx-r li { border-bottom: 1px solid var(--line); } .jx-r li:last-child { border-bottom: 0; }
.jx-rk { display: grid; grid-template-columns: 26px minmax(0, 1fr) 56px; grid-template-areas: "p e n" ". b d"; gap: 3px 8px; align-items: center; padding: 8px 0 9px;
  color: var(--fg); text-decoration: none; }
.jx-rk:hover .jx-e b { box-shadow: 0 2px 0 #f0b23e; }
.jx-pos { grid-area: p; font: 400 20px/1 var(--titular, "Anton"), sans-serif; color: var(--muted); text-align: center; padding: 3px 0; }
.jx-pos.top { color: #12263a; background: #f0b23e; }
.jx-e { grid-area: e; display: flex; align-items: center; gap: 5px; min-width: 0; } .jx-e .cr + .cr { margin-left: -2px; }
.jx-e b { margin-left: 5px; font: 700 13.5px/1.2 var(--display); text-transform: uppercase; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; color: var(--fg); }
.jx-n { grid-area: n; font: 400 28px/1 var(--titular, "Anton"), sans-serif; color: #12263a; text-align: right; font-weight: 400; }
.jx-b { position: relative; display: block; height: 10px; background: #e6ecf2; } .jx-rk .jx-b { grid-area: b; }
.jx-b u { position: absolute; left: 0; top: 0; bottom: 0; background: #1b3550; }
.jx-b i { position: absolute; top: -3px; bottom: -3px; width: 3px; margin-left: -1px; background: #f0b23e; box-shadow: 0 0 0 1px #fff; }
.jx-d { grid-area: d; font: 700 12.5px var(--display); font-style: normal; text-align: right; color: var(--muted); min-width: 34px; }
.jx-ley { margin: 2px 0 0; display: flex; align-items: center; gap: 8px; font: 600 11.5px var(--display); color: var(--muted); }
.jx-ley i { display: inline-block; width: 3px; height: 12px; background: #f0b23e; box-shadow: 0 0 0 1px #fff, 0 0 0 2px var(--line); } .jx-ley b { color: #12263a; }
.jx-ar { display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px 12px; padding: 12px 0; border-bottom: 1px solid var(--line); align-items: center; }
.jx-ar:last-child { border-bottom: 0; }
.jx-pt { display: flex; align-items: center; gap: 5px; min-width: 0; color: var(--fg); text-decoration: none; }
.jx-pt > span { display: grid; gap: 1px; margin-left: 6px; min-width: 0; } .jx-pt b { font: 700 14px/1.2 var(--display); text-transform: uppercase; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.jx-pt:hover b { box-shadow: 0 2px 0 #f0b23e; } .jx-pt small, .jx-an small { font: 600 11.5px var(--display); color: var(--muted); }
.jx-an b.jx-nd { font: 600 15px/1.25 var(--body); color: var(--muted); }
.jx-an { display: grid; gap: 1px; min-width: 0; } .jx-an .en-a { justify-self: start; font: 600 15px/1.25 var(--body); }
.jx-ab { display: grid; grid-template-columns: minmax(0, 1fr) auto; grid-template-areas: "k n" "r d"; gap: 4px 10px; align-items: center; }
.jx-ab .jx-k2 { grid-area: k; } .jx-ab > b { grid-area: n; font: 400 24px/1 var(--titular, "Anton"), sans-serif; color: #12263a; text-align: right; font-weight: 400; }
.jx-ab .jx-b { grid-area: r; } .jx-ab .jx-d { grid-area: d; } .jx-sin { grid-column: 1 / -1; font: 500 13px var(--body); font-style: normal; color: var(--muted); }
.jx-k2 { font: 700 10.5px/1.2 var(--display); text-transform: uppercase; letter-spacing: .1em; color: var(--muted); }
.jx-c { display: flex; align-items: baseline; gap: 8px; } .jx-c > b { font: 400 22px/1 var(--titular, "Anton"), sans-serif; color: #12263a; font-weight: 400; }
.jx-hd { display: none; }
@media (min-width: 760px) {
  .jx-hd { display: grid; grid-template-columns: minmax(150px, 1.3fr) minmax(128px, 1fr) minmax(120px, 1fr) 46px 56px; gap: 0 12px; background: #12263a; color: #fff;
    padding: 7px 10px; font: 700 11px var(--display); text-transform: uppercase; letter-spacing: .08em; }
  .jx-hd span:nth-child(n+4) { text-align: center; }
  .jx-sp .jx-hd, .jx-sp .jx-ar { grid-template-columns: minmax(150px, 1.3fr) minmax(128px, 1fr) minmax(120px, 1fr) 46px; }
  .jx-gr { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 20px 26px; }
  .jx-ar { grid-template-columns: minmax(150px, 1.3fr) minmax(128px, 1fr) minmax(120px, 1fr) 46px 56px; padding: 10px; min-height: 56px; }
  .jx-ab { grid-template-columns: 34px minmax(0, 1fr) 38px; grid-template-areas: "n r d"; } .jx-ab > b { text-align: left; font-size: 20px; }
  .jx-ab .jx-k2, .jx-c .jx-k2 { display: none; } .jx-c { justify-content: center; } .jx-c > b { font-size: 20px; }
  .jx-ab .jx-sin { grid-column: 1 / -1; grid-area: auto; }
}
@media (max-width: 560px) {
  .jx-du-h { grid-template-columns: minmax(0, 1fr); } .jx-vs { justify-self: center; } .jx-pj.a { flex-direction: row; text-align: left; }
  .jx-gks, .jx-g2 { grid-template-columns: minmax(0, 1fr); }
  .jx-ar { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); } .jx-ar > .jx-pt, .jx-ar > .jx-an, .jx-ar > .jx-ab { grid-column: 1 / -1; }
}
@media (prefers-reduced-motion: no-preference) { .jx-r li, .jx-ar { animation: mv-up .45s cubic-bezier(.2,.7,.2,1) backwards; animation-delay: calc(var(--i, 0) * 60ms); } }
"""
