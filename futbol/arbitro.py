"""Ficha del árbitro (c5, aprobada el 18/12/2026): una por árbitro con partidos esta temporada o designado para uno
que falta. Tarjetas y faltas por partido frente a la media de la liga, rojas, penaltis (solo en Primera, que es donde
hay narración jugada a jugada), cómo les va a los locales con él y la lista de sus partidos. Su nombre se pulsa en
la cabecera de cada partido, en la columna de la lectura y en el contexto (`arb_a`).

Los nombres son los de las actas («Sánchez Martínez»): dos árbitros distintos no comparten los dos apellidos en
Primera ni en Segunda, así que el nombre sirve de clave."""
from __future__ import annotations

import html
import re
import unicodedata
import urllib.parse

import pandas as pd

e = html.escape
NOMBRES: set = set()      # árbitros con ficha en este panel (se llena con preparar() antes de montar las fichas)


def aid(nombre: str) -> str:
    t = "".join(c for c in unicodedata.normalize("NFKD", nombre) if not unicodedata.combining(c))
    return "ar-" + re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-").lower()


def arb_a(nombre) -> str:
    """El nombre del árbitro, pulsable si tiene ficha."""
    n = str(nombre or "").strip()
    if not n:
        return ""
    return f"<a class='en-a' href='#{aid(n)}'>{e(n)}</a>" if n in NOMBRES else e(n)


def _designados() -> dict:
    try:
        from . import bajas as _bj
        return {k: v for k, v in _bj.referees_override().items() if isinstance(v, str) and v.strip()}
    except Exception:
        return {}


def preparar(matches: pd.DataFrame) -> None:
    """Qué árbitros llevan ficha: los de esta temporada (jugados) y los designados para un partido que falta."""
    m = matches[matches.played.astype(bool)]
    if m.empty:
        return
    cur = m.season.max()
    NOMBRES.clear()
    NOMBRES.update(n for n in m[m.season == cur].referee.dropna().astype(str).str.strip() if n)
    pend = set(matches[(~matches.played.astype(bool)) & (matches.season == cur)].match_id)
    NOMBRES.update(v.strip() for k, v in _designados().items() if k in pend)


def _coma(x: float, d: int = 1) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def base(matches: pd.DataFrame):
    """Lo común a las fichas de árbitro y a «Los árbitros de la jornada» (`jornada_extra`): (partidos jugados, temporada,
    partidos de esta temporada con las tarjetas corregidas, medias de la liga, penaltis por partido, partidos con
    narración)."""
    from . import config
    from . import db
    m = matches[matches.played.astype(bool)].copy()
    cur = m.season.max()
    mc = m[m.season == cur].copy()
    for c in ("hy", "ay", "hr", "ar", "hf", "af"):
        mc[c] = pd.to_numeric(mc[c], errors="coerce")
    # tarjetas: la tabla de partidos trae algún 0 que no es (Betis-Getafe 2026-27: 0 en la tabla y 4 amarillas en el acta
    # de los jugadores); de cada partido se toma la cifra mayor de las dos fuentes
    try:
        ps = db.load_table("player_stats")
        ps = ps[ps.match_id.isin(set(mc.match_id))]
        gy = ps.groupby(["match_id", "side"]).yellowCards.sum().unstack()
        gr = ps.groupby(["match_id", "side"]).redCards.sum().unstack()
        mc = mc.set_index("match_id")
        for col, g, sd in (("hy", gy, "home"), ("ay", gy, "away"), ("hr", gr, "home"), ("ar", gr, "away")):
            if sd in g:
                mc[col] = pd.concat([mc[col], g[sd].reindex(mc.index)], axis=1).max(axis=1)
        mc = mc.reset_index()
    except Exception:
        pass
    liga = {
        "am": (mc.hy + mc.ay).mean(), "ro": (mc.hr + mc.ar).mean(), "fa": (mc.hf + mc.af).mean(),
        "loc": (mc.fthg > mc.ftag).mean(),
    }
    pen = {}
    if not config.SEGUNDA:
        try:
            sh = db.load_table("pbp_shots")
            sh = sh[(sh.season == cur) & (sh.situacion == "penalti")]
            pen = sh.groupby("match_id").size().to_dict()
            pen_ok = set(db.load_table("pbp_shots").query("season == @cur").match_id)
        except Exception:
            pen, pen_ok = {}, set()
    else:
        pen_ok = set()
    return m, cur, mc, liga, pen, pen_ok


_TC: dict = {}


def tarjetas(nombre: str, matches: pd.DataFrame):
    """(partidos, tarjetas por partido del árbitro, media de la liga) con las amarillas y rojas de esta temporada; None si no
    tiene partidos. Para la línea del árbitro de «Cifras previstas». Se calcula una vez por compilación."""
    if _TC.get("k") != id(matches):
        _, _, mc, _, _, _ = base(matches)
        mc = mc.assign(t=mc.hy + mc.ay + mc.hr.fillna(0) + mc.ar.fillna(0))
        g = mc.groupby(mc.referee.astype(str).str.strip()).t.agg(["mean", "count"]).to_dict("index")
        _TC.update(k=id(matches), g=g, liga=float(mc.t.mean()))
    x = _TC["g"].get(str(nombre or "").strip())
    if not x or not x["count"] or x["mean"] != x["mean"]:
        return None
    return int(x["count"]), float(x["mean"]), _TC["liga"]


def perfil(x: pd.DataFrame, pen: dict, pen_ok: set) -> dict:
    """Las cifras de un árbitro a partir de sus partidos de esta temporada (`x`, de `base`): partidos, amarillas por
    partido, rojas y penaltis señalados (solo en los partidos con narración; `None` si no hay ninguno)."""
    n = len(x)
    if not n:
        return {"n": 0, "am": None, "ro": 0, "pen": None, "n_pen": 0}
    con_pen = [i for i in x.match_id if i in pen_ok]
    return {"n": n, "am": (x.hy + x.ay).mean(), "ro": int((x.hr + x.ar).sum()),
            "pen": sum(pen.get(i, 0) for i in con_pen) if con_pen else None, "n_pen": len(con_pen)}


def build(matches: pd.DataFrame, fichas: set) -> str:
    """Las fichas de todos los árbitros de NOMBRES, como <section class='detail ref'>."""
    from . import config, crests, nombres as N
    from . import report as R
    if not NOMBRES:
        return ""
    m, cur, mc, liga, pen, pen_ok = base(matches)
    desig = _designados()
    futuros = matches[(~matches.played.astype(bool)) & (matches.season == cur)]
    out = []
    liga_n = "Segunda" if config.SEGUNDA else "Primera"
    med_j = matches[matches.season == cur].assign(_d=lambda d: pd.to_datetime(d.date)).groupby("matchday")._d.median()   # el día típico de cada jornada
    for nombre in sorted(NOMBRES):
        x = mc[mc.referee.astype(str).str.strip() == nombre].sort_values("date")
        n = len(x)
        hist = m[(m.referee.astype(str).str.strip() == nombre)]
        n_h, temps = len(hist), hist.season.nunique()
        cab = (f"<header class='arb-h'><span class='arb-b' aria-hidden='true'>{_PITO}</span><div><small>Árbitro · {liga_n}</small>"
               f"<h1>{e(nombre)}</h1><p>{n} {'partido' if n == 1 else 'partidos'} esta temporada"
               + (f" · {n_h} en {liga_n} desde la {hist.season.min()}" if n_h > n else "") + "</p></div></header>")
        cifras = ""
        if n:
            pf = perfil(x, pen, pen_ok)
            am = pf["am"]; ro = pf["ro"]; fa = (x.hf + x.af).mean()
            loc = (x.fthg > x.ftag).mean()
            fil = [(_coma(am), "amarillas por partido", f"la liga: {_coma(liga['am'])}", am - liga["am"]),
                   (str(ro), "rojas" if ro != 1 else "roja", f"{_coma(ro / n, 2)} por partido; la liga: {_coma(liga['ro'], 2)}", None),
                   (_coma(fa), "faltas por partido", f"la liga: {_coma(liga['fa'])}", None)]
            if pf["pen"] is not None:
                np_ = pf["pen"]
                fil.append((str(np_), "penaltis señalados" if np_ != 1 else "penalti señalado",
                            f"en {pf['n_pen']} {'partido' if pf['n_pen'] == 1 else 'partidos'}", None))
            fil.append((f"{100 * loc:.0f} %", "de victorias locales en sus partidos", f"la liga: {100 * liga['loc']:.0f} %", None))
            cifras = "<div class='arb-c'>" + "".join(
                f"<div class='arb-f' style='--i:{i}'><b>{v}</b><span>{e(t)}</span><small>{e(s)}</small></div>"
                for i, (v, t, s, _d) in enumerate(fil)) + "</div>"
            dif = am - liga["am"]
            if n >= 3 and abs(dif) >= 0.6:
                cifras += (f"<p class='arb-l'>{'Saca más tarjetas que la media' if dif > 0 else 'Saca menos tarjetas que la media'}: "
                           f"{_coma(abs(dif))} amarillas por partido {'más' if dif > 0 else 'menos'}.</p>")
        # su próximo partido (designación oficial)
        prox = ""
        for k, v in desig.items():
            if v.strip() == nombre and k in set(futuros.match_id):
                f = futuros[futuros.match_id == k].iloc[0]
                hr = f"#{R.slug(k)}" if R.slug(k) in fichas else (f"#{R.slug(k)}-prox" if f"{R.slug(k)}-prox" in fichas else "")
                # la hora, junto a la fecha, solo si el partido la tiene confirmada (la tabla rellena con 21:00 lo que no sabe)
                hora = ""
                try:
                    if pd.notna(f.get("time")) and str(f.get("time")).strip():
                        from .recap import kickoff_utc
                        ko = kickoff_utc(futuros[futuros.match_id == k]).iloc[0]
                        if pd.notna(ko):
                            hora = f" · {ko.tz_convert('Europe/Madrid'):%H:%M}"
                except Exception:
                    hora = ""
                txt = (f"<div class='arb-pm'>{crests.img(f.home, 26)}<b>{e(N.corto(f.home))} – {e(N.corto(f.away))}</b>{crests.img(f.away, 26)}</div>"
                       f"<small>{e(R.fdate(pd.Timestamp(f.date)))}{hora}</small>")
                prox = (f"<a class='arb-px' href='{hr}'><span>Su próximo partido</span>{txt}</a>" if hr
                        else f"<div class='arb-px'><span>Su próximo partido</span>{txt}</div>")
                break
        filas = ""
        # C30 (20/12/2026): un partido aplazado (se jugó cuatro días o más después que el resto de su jornada) lleva su etiqueta,
        # y no sale el primero de la lista sin explicación
        med = med_j
        for r in x.sort_values("date", ascending=False).itertuples():
            sid = R.slug(r.match_id)
            hr = f"#{sid}-final" if sid + "-final" in fichas else (f"#{sid}" if sid in fichas else f"#a/{urllib.parse.quote(r.match_id)}")
            md = f"J{int(r.matchday)}" if r.matchday == r.matchday else ""
            am_ = int((r.hy or 0) + (r.ay or 0)); ro_ = int((r.hr or 0) + (r.ar or 0))
            tj = f"<i class='am'></i>{am_}" + (f" <i class='ro'></i>{ro_}" if ro_ else "")
            apl = ""
            try:
                if r.matchday == r.matchday and (pd.Timestamp(r.date) - med[r.matchday]).days >= 4:
                    apl = f"<span class='arb-ap'><em>Aplazado</em> Se jugó el {e(R.fdate(pd.Timestamp(r.date)))}, después del resto de la jornada {int(r.matchday)}</span>"
            except Exception:
                apl = ""
            filas += (f"<a class='arb-p{' arb-a' if apl else ''}' href='{hr}'><small>{md}</small><span class='arb-e'>{crests.img(r.home, 22)}"
                      f"<b>{e(N.corto(r.home))}</b></span><em>{int(r.fthg)}-{int(r.ftag)}</em><span class='arb-e v'>"
                      f"<b>{e(N.corto(r.away))}</b>{crests.img(r.away, 22)}</span><span class='arb-t'>{tj}</span>{apl}</a>")
        partes = [R._cap("›", "Sus cifras esta temporada", cifras or "<p class='note'>Aún no ha dirigido ningún partido de esta temporada.</p>", "ax-hero")]
        if prox:
            partes.append(prox)
        if filas:
            partes.append(R._cap(1, "Sus partidos", f"<div class='arb-ps'>{filas}</div>"))
        out.append(f"<section class='detail ref' id='{aid(nombre)}' hidden><a class='back' href='#v-jornada'>← Todos los partidos</a>"
                   f"{cab}<div class='ax'>{''.join(partes)}</div><a class='back' href='#v-jornada'>← Todos los partidos</a></section>")
    return "\n".join(out)


_PITO = ("<svg viewBox='0 0 24 24' width='26' height='26' fill='none' stroke='currentColor' stroke-width='1.8' stroke-linecap='round'>"
         "<circle cx='9' cy='14' r='5'/><path d='M12.5 10.5 21 6v4l-6.5 2'/><circle cx='9' cy='14' r='1.4' fill='currentColor'/></svg>")

CSS = """
.ref .arb-h { display: flex; align-items: center; gap: 16px; margin: 6px 0 16px; padding: 18px 20px; background: #12263a; color: #fff; border-bottom: 4px solid #f0b23e; }
.arb-b { flex: none; width: 54px; height: 54px; display: grid; place-items: center; background: #bfa36a; color: #12263a; transform: skewX(-8deg); }
.arb-h small { font: 700 11px var(--display); letter-spacing: .12em; text-transform: uppercase; color: #f0b23e; }
.arb-h h1 { margin: 2px 0; font: 400 clamp(28px, 4vw, 40px)/1.05 var(--titular, "Anton"), sans-serif; text-transform: uppercase; color: #fff; }
.arb-h p { margin: 0; font: 500 13.5px var(--body); color: #c9d4de; }
.arb-c { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; }
.arb-f { display: grid; gap: 2px; align-content: start; padding: 12px 14px; background: var(--surface-2, #f1f4f8); border-left: 3px solid #f0b23e; }
.arb-f b { font: 400 30px/1 var(--titular, "Anton"), sans-serif; color: #12263a; } .arb-f span { font: 600 13.5px/1.3 var(--body); color: #12263a; }
.arb-f small { font: 500 12px var(--body); color: var(--muted); }
.arb-l { margin: 12px 0 0; font: 400 15px/1.5 var(--body); }
.arb-px { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 10px 18px; padding: 12px 16px; background: #fff;
  border-left: 4px solid #f0b23e; text-decoration: none; color: #12263a; transition: background-color .15s, box-shadow .15s; }
.arb-pm { display: flex; align-items: center; gap: 10px; min-width: 0; } .arb-pm b { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
a.arb-px:hover { background: #fbfcfd; box-shadow: 0 8px 18px -12px rgba(18,38,58,.5); }
.arb-px > span { font: 700 11px var(--display); letter-spacing: .1em; text-transform: uppercase; color: #8a5a00; }
.arb-px b { font: 700 15px var(--display); text-transform: uppercase; } .arb-px small { font: 500 12.5px var(--body); color: var(--muted); justify-self: end; }
.arb-ps { display: grid; }
.arb-p { display: grid; grid-template-columns: 34px minmax(0, 1fr) 46px minmax(0, 1fr) 64px; align-items: center; gap: 8px; min-height: 44px; padding: 4px 6px;
  border-top: 1px solid var(--line); color: var(--fg); text-decoration: none; transition: background-color .15s; }
.arb-p:hover { background: rgba(18,38,58,.05); }
.arb-p small { font: 700 12px var(--display); color: var(--muted); } .arb-p em { font: 400 18px var(--titular, "Anton"), sans-serif; font-style: normal; text-align: center; color: #12263a; }
.arb-e { display: flex; align-items: center; gap: 7px; min-width: 0; } .arb-e b { font: 700 14px var(--display); text-transform: uppercase; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.arb-e:not(.v) { justify-content: flex-end; text-align: right; }
.arb-t { display: flex; align-items: center; gap: 4px; justify-content: flex-end; font: 700 13px var(--display); }
.arb-p.arb-a { row-gap: 2px; } .arb-ap { grid-column: 1 / -1; padding: 0 0 4px 42px; font: 500 12.5px var(--body); color: var(--muted); }
.arb-ap em { font: 700 11px var(--display); font-style: normal; letter-spacing: .1em; text-transform: uppercase; color: #12263a; box-shadow: inset 0 -3px 0 #f0b23e; margin-right: 6px; }
.arb-t i { display: inline-block; width: 9px; height: 13px; border-radius: 1px; } .arb-t i.am { background: #f2c230; } .arb-t i.ro { background: #c8102e; margin-left: 4px; }
@media (max-width: 560px) { .arb-px { grid-template-columns: minmax(0, 1fr); } .arb-px > span, .arb-px small { justify-self: start; }
  .arb-p { grid-template-columns: 28px minmax(0, 1fr) 40px minmax(0, 1fr) 44px; gap: 5px; } .arb-e .cr { display: none; } }
@media (prefers-reduced-motion: no-preference) { .arb-f { animation: mv-up .45s cubic-bezier(.2,.7,.2,1) backwards; animation-delay: calc(var(--i, 0) * 60ms); } }
"""
