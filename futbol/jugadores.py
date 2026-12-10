"""Ficha de cada jugador: su trayectoria en Primera (desde 2015-16) y Segunda (desde 2021-22) (equipos, temporadas, partidos, minutos,
goles, asistencias, tiros, tarjetas) y sus últimos partidos. Con las estadísticas de ESPN partido a partido que ya
guarda el Laboratorio: no se descarga nada nuevo. Se escribe en reports/[segunda/]jugadores/<temporada>.json y el
panel lo carga solo al abrir una ficha (#j/<id>)."""
from __future__ import annotations

import hashlib
import json
import sqlite3

import pandas as pd

from . import config

LIGAS = {"Primera": config.ROOT / "data" / "futbol.db", "Segunda": config.ROOT / "data" / "segunda" / "futbol.db"}
POS = {"G": "Portero", "D": "Defensa", "CD": "Central", "CD-L": "Central", "CD-R": "Central", "LB": "Lateral izquierdo",
       "RB": "Lateral derecho", "LWB": "Carrilero izquierdo", "RWB": "Carrilero derecho", "DM": "Mediocentro defensivo",
       "CM": "Centrocampista", "CM-L": "Centrocampista", "CM-R": "Centrocampista", "M": "Centrocampista", "AM": "Mediapunta",
       "AM-L": "Extremo izquierdo", "AM-R": "Extremo derecho", "LM": "Interior izquierdo", "RM": "Interior derecho", "LW": "Extremo izquierdo",
       "RW": "Extremo derecho", "F": "Delantero", "CF-L": "Delantero", "CF-R": "Delantero", "ST": "Delantero", "LF": "Delantero",
       "RF": "Delantero", "LCF": "Delantero", "RCF": "Delantero", "LCM": "Centrocampista", "RCM": "Centrocampista", "SW": "Central",
       "SUB": None}
COLS = {"minutes": "min", "totalGoals": "gol", "goalAssists": "asi", "totalShots": "tir", "yellowCards": "am", "redCards": "ro"}


def _cid(team: str) -> str:
    """Clase del escudo en el panel (la misma que pone crests.img)."""
    return hashlib.md5(team.encode()).hexdigest()[:8]


def _cargar() -> pd.DataFrame:
    partes = []
    for liga, path in LIGAS.items():
        if not path.exists():
            continue
        with sqlite3.connect(path) as con:
            ps = pd.read_sql("SELECT * FROM player_stats", con)
            m = pd.read_sql("SELECT match_id, season, date, home, away, fthg, ftag FROM matches", con)
        partes.append(ps.merge(m, on="match_id", how="left").assign(liga=liga))
    D = pd.concat(partes, ignore_index=True) if partes else pd.DataFrame()
    if not D.empty:
        D["player_id"] = D.player_id.astype(str)
        D["date"] = pd.to_datetime(D.date)
    return D


def puesto(pos) -> str | None:
    """Puesto de la ficha del jugador: el que más veces ha ocupado saliendo de titular (el banquillo, «SUB», no cuenta)."""
    pos = pd.Series(pos).dropna()
    pos = pos[pos != "SUB"]
    return POS.get(pos.mode().iloc[0]) if len(pos) else None


def linea(p: str | None) -> str:
    """Línea de la plantilla (POR, DEF, MED, DEL) de un puesto escrito como en la ficha; "" si no se sabe."""
    t = (p or "").lower()
    if "porter" in t:
        return "POR"
    if any(k in t for k in ("medio", "mediapunta", "centrocamp", "interior", "pivote")):      # antes que «defensivo» y «punta»
        return "MED"
    if any(k in t for k in ("central", "lateral", "carrilero", "defensa", "líbero")):
        return "DEF"
    if any(k in t for k in ("extremo", "delanter", "punta", "ariete")):
        return "DEL"
    return ""


_LINEAS: dict = {}


def lineas() -> dict[str, str]:
    """id del jugador → línea (POR, DEF, MED, DEL) para «La plantilla» de la ficha de equipo, con la misma fuente y el
    mismo criterio que la ficha del jugador: el puesto en el que más ha salido de titular en Primera y Segunda (todas
    las temporadas) o el corregido a mano. Quien nunca ha sido titular (el portero suplente, el canterano) no tiene
    puesto en su ficha: va por la posición de su biografía de ESPN."""
    from . import correcciones
    from .biografias import BIO, cargar as _bios
    clave = tuple((str(p), p.stat().st_mtime if p.exists() else 0) for p in (*LIGAS.values(), BIO, correcciones.FILE))
    if _LINEAS.get("clave") != clave:
        out = {str(pid): linea(b.get("pos")) for pid, b in _bios().items() if isinstance(b, dict)}
        partes = []
        for path in LIGAS.values():
            if not path.exists():
                continue
            con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
            try:
                partes.append(pd.read_sql("SELECT player_id, pos FROM player_stats WHERE starter = 1 AND minutes > 0 AND pos IS NOT NULL", con))
            finally:
                con.close()
        if partes:
            D = pd.concat(partes, ignore_index=True)
            for pid, pos in D.groupby(D.player_id.astype(str)).pos:
                g = linea(puesto(pos))
                if g:
                    out[pid] = g
        for pid, c in correcciones.cargar().items():
            if isinstance(c, dict) and linea(c.get("pos")):
                out[str(pid)] = linea(c["pos"])
        _LINEAS.update(clave=clave, d={k: v for k, v in out.items() if v})
    return _LINEAS["d"]


def etapas(cl: list[dict]) -> list[dict]:
    """Temporadas seguidas en el mismo club, juntas: {club, ligas, desde, hasta, n temporadas}."""
    # dentro de una misma temporada (fichajes a mitad), primero el club en el que ya estaba
    orden, previo = [], None
    for t in dict.fromkeys(c["t"] for c in cl):
        grupo = [c for c in cl if c["t"] == t]
        grupo.sort(key=lambda c: c["e"] != previo)
        orden += grupo
        previo = grupo[-1]["e"]
    out = []
    for c in orden:
        c = {**c, "l": {"LaLiga": "Primera"}.get(c["l"], c["l"])}
        if out and out[-1]["e"] == c["e"]:
            out[-1]["h"] = c["t"]
            if c["l"] not in out[-1]["l"]:
                out[-1]["l"].append(c["l"])
            out[-1]["n"] += 1
        else:
            out.append({"e": c["e"], "c": _cid(c["e"]), "l": [c["l"]], "d": c["t"], "h": c["t"], "n": 1})
    return out


def build(liga_actual: str, out_dir, fichas: set | None = None) -> int:
    """Escribe el JSON de los jugadores que han jugado esta temporada en `liga_actual`. Devuelve cuántos."""
    D = _cargar()
    if D.empty:
        return 0
    season = D[D.liga == liga_actual].season.max()
    actuales = D[(D.liga == liga_actual) & (D.season == season)]
    ids = set(actuales.player_id)
    D = D[D.player_id.isin(ids)].copy()
    D["tit"] = (D.starter == 1).astype(int)
    for c in COLS:
        D[c] = pd.to_numeric(D[c], errors="coerce").fillna(0)
    fichas = fichas or set()
    from .report import slug as _slug
    from .biografias import cargar as _bios
    bios = _bios()
    from . import crests as _cr
    con_ficha = set(actuales.team)                       # equipos con página en este panel
    sl = lambda t: _cr.tslug(t) if t in con_ficha else ""
    pj_eq = actuales.groupby("team").match_id.nunique().to_dict()
    out = {}
    for pid, g in D.sort_values("date").groupby("player_id"):
        g = g[g.minutes > 0]
        if g.empty:
            continue
        tray = []
        es_portero = puesto(g[g.starter == 1].pos) == "Portero" and "saves" in g.columns and "goalsConceded" in g.columns
        if es_portero:      # lo suyo son las paradas y los goles encajados, no los goles y los tiros
            g = g.assign(sv_=pd.to_numeric(g.saves, errors="coerce").fillna(0), gc_=pd.to_numeric(g.goalsConceded, errors="coerce").fillna(0))
            g["cs_"] = ((g.gc_ == 0) & (g.minutes >= 85)).astype(int)
        for (sea, liga, team), x in g.groupby(["season", "liga", "team"], sort=False):
            tray.append({"t": sea, "l": liga[0], "e": team, "c": _cid(team), **({"s": sl(team)} if sl(team) else {}), "pj": len(x), "ti": int(x.tit.sum()),
                         **{v: int(x[k].sum()) for k, v in COLS.items() if int(x[k].sum())},
                         **({"sv": int(x.sv_.sum()), "gc": int(x.gc_.sum()), "cs": int(x.cs_.sum())} if es_portero else {})})
        tray.sort(key=lambda r: (r["t"], r["e"]), reverse=True)
        ult = []
        for r in g.tail(6).iloc[::-1].itertuples():
            casa = r.team == r.home
            riv = r.away if casa else r.home
            gf, gc = (r.fthg, r.ftag) if casa else (r.ftag, r.fthg)
            slug = _slug(r.match_id)
            fi = (slug + "-final") if (slug + "-final") in fichas else ""
            ult.append({"f": f"{r.date:%Y-%m-%d}", "r": riv, "c": _cid(riv), **({"s": sl(riv)} if sl(riv) else {}), "cs": int(casa),
                        "res": (f"{int(gf)}-{int(gc)}" if gf == gf else ""), **({"fi": fi} if fi else {"m": r.match_id}),
                        "min": int(r.minutes), "tit": int(r.starter == 1), "gol": int(r.totalGoals), "asi": int(r.goalAssists),
                        "am": int(r.yellowCards), "ro": int(r.redCards),
                        **({"sv": int(r.sv_), "gc": int(r.gc_)} if es_portero else {})})
        ultimo = g.iloc[-1]
        out[pid] = {"n": ultimo.player, "e": ultimo.team, "c": _cid(ultimo.team), "l": ultimo.liga, "s": sl(ultimo.team),
                    "k": _cr.color(ultimo.team), "tm": int(pj_eq.get(ultimo.team, 0)),
                    "p": puesto(g[g.starter == 1].pos), "tr": tray, "ul": ult}
        b = bios.get(pid)
        if b:
            wd = b.get("wd") or {}
            clubes_wd = [{"e": c["e"], "c": _cid(c["e"]), **{k: c[k] for k in ("d", "h", "pj", "gol") if k in c}}
                         for c in wd.get("cl", []) if not c.get("sel")]
            sel_wd = [{"e": c["e"], **{k: c[k] for k in ("d", "h", "pj", "gol") if k in c}} for c in wd.get("cl", []) if c.get("sel")]
            out[pid]["b"] = {k: v for k, v in {
                "nac": " y ".join(wd["nac"]) if wd.get("nac") else b.get("nac"), "fn": b.get("fn"),
                "cm": wd.get("cm") or b.get("cm"), "kg": b.get("kg"),
                "lu": wd.get("lugar"), "pl": wd.get("pais_nac"), "wiki": wd.get("wiki"),
                "wcl": clubes_wd,                                   # trayectoria de Wikidata (con cantera, filiales y cesiones)
                "et": [] if clubes_wd else etapas(b.get("cl") or []),   # si no, la de ESPN
                "wsel": sel_wd, "sel": [] if sel_wd else (b.get("sel") or [])}.items() if v}
    from . import caras          # cara del jugador (foto libre de Wikimedia Commons), si la hay
    cred = caras.creditos()
    for pid in out:
        f = caras.data_uri(pid)
        if f:
            out[pid]["f"] = f
            c = cred.get(pid) or {}
            out[pid]["fc"] = " · ".join(x for x in (c.get("autor"), c.get("lic")) if x)
    from . import correcciones   # lo corregido a mano manda sobre ESPN y Wikidata
    for pid, c in correcciones.cargar().items():
        if pid in out:
            correcciones.aplicar(out[pid], c)
    try:   # cómo marca, mapa de tiros y comparador de la ficha (fichas_extra.py, bocetos del 10/12/2026)
        from . import fichas_extra
        fichas_extra.jugadores_extra(out, LIGAS[liga_actual], season)
    except Exception as ex:
        print(f"[aviso] fichas de jugador, datos de los bloques nuevos: {ex}")
    from pathlib import Path
    od = Path(out_dir) / "jugadores"
    od.mkdir(parents=True, exist_ok=True)
    (od / f"{season}.json").write_text(json.dumps({"temporada": season, "j": out}, ensure_ascii=False, separators=(",", ":")),
                                       encoding="utf-8")
    return len(out)


def ids_por_nombre(team: str, season: str | None = None) -> dict:
    """{nombre: id} de los jugadores de un equipo (para enlazar sus nombres a la ficha)."""
    path = config.DB_PATH
    with sqlite3.connect(path) as con:
        q = pd.read_sql("SELECT DISTINCT player, player_id FROM player_stats WHERE team=?" +
                        (" AND match_id LIKE ?" if season else ""), con, params=(team, f"{season}%") if season else (team,))
    return {r.player: str(r.player_id) for r in q.itertuples()}


VISOR_JS = r"""
<script>
(() => {
  // Ficha de jugador: se carga jugadores/<temporada>.json solo al abrir una (#j/<id>)
  let datos = null;
  const cargar = () => datos = datos || fetch("jugadores/" + window.LAB_TEMPORADA + ".json").then(r => { if (!r.ok) throw new Error(r.status); return r.json(); });
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const cr = (c, s) => c ? `<i class="cr crx crx-${c}" style="--s:${s}px" aria-hidden="true"></i>` : "";
  const fd = d => { const [y, m, dd] = d.split("-"); return `${dd}/${m}/${y.slice(2)}`; };
  const pn = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;
  document.addEventListener("toggle", async ev => {
    const d = ev.target;
    if (!d.matches || !d.matches("details.plc") || !d.open || d.dataset.caras) return;
    d.dataset.caras = "1";
    try {
      const J = (await cargar()).j;
      d.querySelectorAll(".cara[data-p]").forEach(el => { const x = J[el.dataset.p]; if (x && x.f) { el.style.backgroundImage = `url(${x.f})`; el.title = "Foto: " + (x.fc || "Wikimedia Commons"); } });
    } catch (e) {}
  }, true);
  // fichas de equipo: las caras de la plantilla se cargan al abrir el equipo
  async function carasEquipo() {
    const id = (location.hash || "").slice(1);
    if (!id.startsWith("t-")) return;
    const sec = document.getElementById(id);
    if (!sec || sec.dataset.caras) return;
    sec.dataset.caras = "1";
    try {
      const J = (await cargar()).j;
      sec.querySelectorAll(".cara[data-p]").forEach(el => { const x = J[el.dataset.p]; if (x && x.f) { el.style.backgroundImage = `url(${x.f})`; el.title = "Foto: " + (x.fc || "Wikimedia Commons"); } });
    } catch (e) {}
  }
  window.addEventListener("hashchange", carasEquipo);
  setTimeout(carasEquipo, 400);
  async function open(id, host) {
    host.innerHTML = "<p class='note'>Cargando la ficha…</p>";
    let J;
    try { J = (await cargar()).j[id]; } catch (e) { host.innerHTML = "<p class='note'>No se pudo cargar la ficha.</p>"; return; }
    if (!J) { host.innerHTML = "<p class='note'>No tenemos datos de este jugador.</p>"; return; }
    const act = J.tr.filter(r => r.t === J.tr[0].t);
    const K = ["pj", "ti", "min", "gol", "asi", "tir", "am", "ro", "sv", "gc", "cs"];
    const GK = J.p === "Portero" && J.tr.some(r => r.sv != null);
    J.tr.forEach(r => K.forEach(k => { r[k] = r[k] || 0; }));
    const LIGA = {P: "Primera", S: "Segunda"};
    const s = act.reduce((a, r) => { for (const k of K) a[k] = (a[k] || 0) + r[k]; return a; }, {});
    const tot = J.tr.reduce((a, r) => { for (const k of ["pj", "gol", "asi", "gc", "cs"]) a[k] = (a[k] || 0) + r[k]; return a; }, {});
    const equipos = [...new Set(J.tr.map(r => r.e))];
    const kp = (l, v, sub) => `<div class="kp1"><span class="kp-l">${l}</span><b>${v}</b>${sub ? `<small>${sub}</small>` : ""}</div>`;
    const p90 = (x, m) => m >= 270 ? (90 * x / m).toFixed(2).replace(".", ",") + " por 90'" : "";
    const filas = J.tr.map(r => `<tr><td class="l">${esc(r.t)}</td><td class="l tm-r">${cr(r.c, 18)}${esc(r.e)}</td><td class="l">${esc(LIGA[r.l] || r.l)}</td>
      <td>${r.pj}</td><td>${r.ti}</td><td>${r.min.toLocaleString("es-ES")}</td><td><b>${r.gol}</b></td><td>${r.asi}</td><td>${r.tir}</td>
      <td>${r.am}${r.ro ? ` · ${r.ro} R` : ""}</td></tr>`).join("");
    const ult = J.ul.map(u => `<tr><td class="l">${fd(u.f)}</td><td class="l tm-r">${u.cs ? "vs" : "en"} ${cr(u.c, 18)}${esc(u.r)}</td>
      <td>${u.fi ? `<a href="#${u.fi}">${esc(u.res)}</a>` : `<a href="#a/${encodeURIComponent(u.m)}">${esc(u.res)}</a>`}</td>
      <td>${u.min}'${u.tit ? "" : ' <span class="w-l">(suplente)</span><span class="w-s">sup.</span>'}</td><td>${u.gol ? "⚽".repeat(Math.min(u.gol, 4)) : ""}${u.asi ? ` ${u.asi} asist.` : ""}</td>
      <td>${u.am ? "🟨" : ""}${u.ro ? "🟥" : ""}</td></tr>`).join("");
    const B = J.b || {};
    const edad = B.fn ? Math.floor((Date.now() - new Date(B.fn + "T12:00:00")) / 31557600000) : null;
    const fdl = d => { const [y, m, dd] = d.split("-"); return `${+dd}/${+m}/${y}`; };
    const wcl = B.wcl || [];
    const et = wcl.length ? wcl.map(x => ({e: x.e, c: x.c, l: [], d: x.d || "", h: x.h || (x.d ? "hoy" : ""), pj: x.pj, gol: x.gol})) : (B.et || []);
    const norm = t => String(t).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
    const actual = x => norm(x.e).includes(norm(J.e)) || norm(J.e).includes(norm(x.e));
    const antes = [...new Map(et.filter(x => !actual(x) && !/ B$/.test(x.e)).map(x => [x.e, x])).values()];   // sin repetir clubes ni filiales
    const selW = (B.wsel || []).map(x => ({e: x.e, desde: x.d, h: x.h, pj: x.pj, gol: x.gol, t: []}));
    const sels = selW.length ? selW : (B.sel || []);
    const selA = sels.filter(x => !/sub-\d\d|olímpica/.test(x.e) && !/Euskadi|Cataluña|Galicia|Andalucía/.test(x.e));
    const resumen = [
      `${esc(J.n)} juega en el ${esc(J.e)}${J.p ? ", sobre todo como " + esc(J.p.toLowerCase()) : ""}.`,
      (B.lu || B.fn) ? `Nació${B.lu ? ` en ${esc(B.lu)}${B.pl && B.pl !== B.lu ? ` (${esc(B.pl)})` : ""}` : ""}${B.fn ? ` el ${fdl(B.fn)}` : ""}${edad ? ` y tiene ${edad} años` : ""}.` : "",
      B.nac ? `Nacionalidad${/ y /.test(B.nac) ? "es" : ""}: ${esc(B.nac)}${B.cm ? ` · ${B.cm} cm` : ""}.` : "",
      antes.length ? `Antes jugó en ${antes.slice(-5).map(x => esc(x.e) + ((x.l || [])[0] && !/Primera|Segunda/.test(x.l[0]) ? ` (${esc(x.l[0])})` : "")).join(", ")}.` : "",
      selA.length ? `Internacional con ${selA.map(x => esc(x.e) + (x.pj ? ` (${pn(x.pj, "partido", "partidos")}${x.gol ? `, ${pn(x.gol, "gol", "goles")}` : ""})` : (x.t && x.t.length ? ` (${x.t.map(esc).join(", ")})` : ""))).join(" y ")}.` : "",
      GK ? `Esta temporada: ${s.pj} partidos (${s.ti} de titular) y ${s.min.toLocaleString("es-ES")} minutos, con ${pn(s.sv, "parada", "paradas")}, ${pn(s.gc, "gol encajado", "goles encajados")} y ${pn(s.cs, "portería a cero", "porterías a cero")}.`
         : `Esta temporada: ${s.pj} partidos (${s.ti} de titular) y ${s.min.toLocaleString("es-ES")} minutos, con ${s.gol} gol${s.gol === 1 ? "" : "es"} y ${s.asi} asistencia${s.asi === 1 ? "" : "s"}.`,
      J.tr.length > act.length ? `En Primera y Segunda (desde 2015): ${tot.pj} partidos, ${GK ? `${tot.gc} goles encajados y ${pn(tot.cs, "portería a cero", "porterías a cero")}` : `${tot.gol} goles y ${tot.asi} asistencias`}${equipos.length > 1 ? `, en ${equipos.length} equipos (${equipos.map(esc).join(", ")})` : ""}.` : "",
    ].filter(Boolean);
    const tl = (e_, s_, c, px) => s_ ? `<a class="jp-tl" href="#${s_}">${cr(c, px)}${esc(e_)}</a>` : `<span class="jp-tl">${cr(c, px)}${esc(e_)}</span>`;
    const pct = J.tm ? Math.min(100, Math.round(100 * s.min / (J.tm * 90))) : null;
    const anillo = pct == null ? "" : `<div class="jp-ring" title="${s.min.toLocaleString("es-ES")} minutos de ${(J.tm * 90).toLocaleString("es-ES")} posibles">
      <svg viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="50" class="jp-r0"/><circle cx="60" cy="60" r="50" class="jp-r1" pathLength="100" stroke-dasharray="${pct} 100"/></svg>
      <b>${pct}<small>%</small></b><span>de los minutos de su equipo</span></div>`;
    const chips = [J.p, edad ? edad + " años" : "", B.nac, B.cm ? (B.cm / 100).toFixed(2).replace(".", ",") + " m" : "", B.lu ? "Nacido en " + B.lu : ""].filter(Boolean);
    const kpi = (l, v, sub) => `<div class="jp-k1"><b>${v}</b><span>${l}</span>${sub ? `<small>${sub}</small>` : ""}</div>`;
    const maxMin = Math.max(1, ...J.tr.map(r => r.min));
    const temporadas = J.tr.map(r => `<li class="jp-s"><span class="jp-st">${esc(r.t)}</span>${tl(r.e, r.s, r.c, 20)}<span class="jp-lg">${esc(LIGA[r.l] || r.l)}</span>
      <span class="jp-bar" title="${r.min.toLocaleString("es-ES")} minutos"><i style="width:${Math.max(2, 100 * r.min / maxMin).toFixed(0)}%"></i></span>
      <span class="jp-nums"><span><b>${r.pj}</b> PJ</span><span><b>${r.min.toLocaleString("es-ES")}</b> min</span>${GK ? `<span><b>${r.sv}</b> paradas</span><span><b>${r.gc}</b> encajados</span><span><b>${r.cs}</b> a cero</span>` : `<span><b>${r.gol}</b> ${r.gol === 1 ? "gol" : "goles"}</span><span><b>${r.asi}</b> asist.</span>`}<span><b>${r.am}</b> 🟨${r.ro ? ` <b>${r.ro}</b> 🟥` : ""}</span></span></li>`).join("");
    const partidos = J.ul.map(u => { const [gf, gc] = String(u.res).split("-").map(Number); const g = gf > gc ? "g" : gf < gc ? "p" : "e";
      return `<a class="jp-m jp-m-${g}" href="#${u.fi || "a/" + encodeURIComponent(u.m)}"><span class="jp-mf">${fd(u.f)} · ${u.cs ? "en casa" : "fuera"}</span>
      <span class="jp-mr">${cr(u.c, 30)}<b>${esc(u.r)}</b></span><span class="jp-ms">${esc(u.res)}</span>
      <span class="jp-bar" title="${u.min} minutos"><i style="width:${Math.min(100, 100 * u.min / 90).toFixed(0)}%"></i></span>
      <span class="jp-mm">${u.min}' ${u.tit ? "de titular" : "saliendo del banquillo"}</span>
      <span class="jp-mi">${GK && u.sv != null ? `<em>${pn(u.sv, "parada", "paradas")}${u.gc === 0 && u.min >= 85 ? " · a cero" : ""}</em>` : ""}${u.gol ? "⚽".repeat(Math.min(u.gol, 4)) : ""}${u.asi ? ` <em>${u.asi} asist.</em>` : ""}${u.am ? " 🟨" : ""}${u.ro ? " 🟥" : ""}</span></a>`; }).join("");
    const pasos = et.map(x => `<li class="jp-e${actual(x) ? " jp-e-hoy" : ""}">${cr(x.c, 34) || "<i class='jp-e0'></i>"}<b>${esc(x.e)}</b><span>${esc(x.d)}${x.h && x.h !== x.d ? " – " + esc(x.h) : ""}</span>
      <small>${[...(x.l || []).map(esc), x.n > 1 ? `${x.n} temporadas` : "", x.pj ? `${pn(x.pj, "partido", "partidos")}${x.gol != null ? `, ${pn(x.gol, "gol", "goles")}` : ""}` : ""].filter(Boolean).join(" · ")}</small></li>`).join("");
    host.innerHTML = `<a class="back" href="#v-equipos" onclick="history.back(); return false;">← Volver</a>
      <header class="jp-h" style="--c:${esc(J.k || "#f0b23e")}">
        ${J.s ? `<a class="jp-ph" href="#${J.s}" title="Ver el ${esc(J.e)}" aria-label="Ver el ${esc(J.e)}">` : `<div class="jp-ph">`}${J.f ? `<img src="${J.f}" width="150" height="150" alt="" title="Foto: ${esc(J.fc || "Wikimedia Commons")}">` : cr(J.c, 110)}${J.s ? "</a>" : "</div>"}
        <div class="jp-id"><p class="jp-eq">${tl(J.e, J.s, J.c, 22)}<span>${esc(J.l)}</span></p><h2 class="jp-n">${esc(J.n)}</h2>
          <p class="jp-ch">${chips.map(c => `<span>${esc(c)}</span>`).join("")}</p></div>${anillo}</header>
      <div class="jp-kp">${kpi("Partidos", s.pj, s.ti + " de titular")}${kpi("Minutos", s.min.toLocaleString("es-ES"), "")}${GK
        ? kpi("Paradas", s.sv, p90(s.sv, s.min)) + kpi("Goles encajados", s.gc, p90(s.gc, s.min)) + kpi("Tiros parados", (s.sv + s.gc) ? Math.round(100 * s.sv / (s.sv + s.gc)) + " %" : "–", (s.sv + s.gc) ? `de ${s.sv + s.gc} a puerta` : "") + kpi("Porterías a cero", s.cs, "")
        : kpi("Goles", s.gol, p90(s.gol, s.min)) + kpi("Asistencias", s.asi, p90(s.asi, s.min)) + kpi("Tiros", s.tir, p90(s.tir, s.min)) + kpi("Tarjetas", s.am + (s.ro ? " · " + s.ro + " R" : ""), "")}</div>
      <div class="ax">
      <section class="axc ax-hero"><header class="axc-h"><h3>El jugador en 30 segundos</h3></header><ul class="ax-bul">${resumen.map(x => `<li>${x}</li>`).join("")}</ul></section>
      ${partidos ? `<section class="axc"><header class="axc-h"><h3>Sus últimos partidos</h3></header><div class="jp-ms-g">${partidos}</div></section>` : ""}
      ${et.length ? `<section class="axc"><header class="axc-h"><h3>De dónde viene</h3></header><ol class="jp-es">${pasos}</ol>
        ${sels.length ? `<h4 class="an-h">Selecciones</h4><ul class="jv-sel">${sels.map(x => `<li><b>${esc(x.e)}</b>${x.desde ? ` desde ${x.desde}` : ""}${x.h && x.h !== x.desde ? ` hasta ${x.h}` : ""}${x.pj ? ` · ${pn(x.pj, "partido", "partidos")}${x.gol ? `, ${pn(x.gol, "gol", "goles")}` : ""}` : ""}${x.t && x.t.length ? ` · ${x.t.map(esc).join(", ")}` : ""}</li>`).join("")}</ul>` : ""}
        <p class="note">${B.corr ? "Con datos corregidos a mano. " : ""}${B.mano ? "" : wcl.length ? "Trayectoria de Wikidata (base de datos abierta detrás de Wikipedia), con cantera, filiales y cesiones; las cifras de cada club, cuando constan." : "Ligas de clubes según ESPN (las temporadas más antiguas pueden faltar)."}</p></section>` : ""}
      <section class="axc"><header class="axc-h"><h3>En Primera y Segunda, temporada a temporada</h3></header><ol class="jp-ss">${temporadas}</ol>
        <p class="note">La barra son los minutos de cada temporada. Primera desde 2015-16 y Segunda desde 2021-22 (lo que hay en nuestras fuentes).</p></section></div>`;
    if (window.LabFx) window.LabFx.jugador(id, J, host, cargar);   // cómo marca, mapa de tiros y comparador (fichas_extra.py)
  }
  window.LabPlayer = {open};
})();
</script>
"""
