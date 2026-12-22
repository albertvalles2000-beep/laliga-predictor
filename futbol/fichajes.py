"""Fichajes del mercado: quién llega, quién se va y de dónde o adónde (aprobado por el usuario el 22/12/2026).

Un solo fichero para las dos ligas, `data/fichajes.json` (un traspaso puede unir Primera y Segunda), con su historial
`data/fichajes_hist.jsonl`. Misma regla de fuentes que las bajas (`fuentes.validar`): una oficial vale sola; de prensa,
tres medios distintos.

    python -m futbol fichajes add "Sergio Akieme" --de "Reims" --a "Málaga" --tipo cesion --pos DEF \
        --puesto "lateral izquierdo" --fecha 2026-12-21 --hasta "final de temporada" --opcion si --fuente <enlace> [--fuente …]
    python -m futbol fichajes [lista]
    python -m futbol fichajes quitar "Sergio Akieme" --motivo "…"
    python -m futbol detector-fichajes --dias 8     (propone lo que la prensa ya da por hecho; no apunta nada)

La `--fecha` es el día en que deja un equipo y pasa al otro: si se anuncia antes de que se vaya, la del día que se va.

`se_fue(equipo)` da quién ya no está en un equipo: con eso el que se ha ido deja de salir en lo que viene (once probable,
mercados de jugador, «En juego hoy», «Quién los tira», bajas y sancionados). Sus partidos y goles siguen en las estadísticas.
"""
from __future__ import annotations

import json
import sqlite3

import pandas as pd

from . import config, fuentes
from .bajas import norm
from .teams import canonical

PATH = config.ROOT / "data" / "fichajes.json"
HIST = config.ROOT / "data" / "fichajes_hist.jsonl"

TIPOS = ("traspaso", "cesion", "libre", "fin_cesion", "rescision")
POSICIONES = ("POR", "DEF", "MED", "DEL")

# Mercado de invierno 2026-27 (página de fichajes de LaLiga). El bloque se enseña desde el primer fichaje apuntado hasta
# una semana después del cierre. Para el de verano se cambian estas fechas.
MERCADO_ABRE = pd.Timestamp("2027-01-02")
MERCADO_CIERRA = pd.Timestamp("2027-02-01")
MERCADO_OCULTA = pd.Timestamp("2027-02-08")        # último día en que se ve el bloque
MERCADO_DESDE = pd.Timestamp("2026-12-01")         # lo anunciado antes de abrir también cuenta como de este mercado

MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre",
         "diciembre")


def load() -> list[dict]:
    try:
        return json.loads(PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save(items: list[dict]) -> None:
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def registrar_hist(evento: str, f: dict, **extra) -> dict:
    """Una línea en el historial (solo crece). `evento`: alta, cambio o fin."""
    linea = {"t": pd.Timestamp.now().strftime("%Y-%m-%dT%H:%M:%S"), "evento": evento, **f, **extra}
    HIST.parent.mkdir(parents=True, exist_ok=True)
    with HIST.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(linea, ensure_ascii=False) + "\n")
    return linea


# ---------------------------------------------------------------------------- nombres de equipo y jugadores de la base
def _bases() -> list:
    return [p for p in (config.ROOT / "data" / "futbol.db", config.ROOT / "data" / "segunda" / "futbol.db") if p.exists()]


_NUESTROS: dict = {}


def nuestros() -> set:
    """Los equipos de Primera y Segunda de la temporada en curso (nombre interno)."""
    if not _NUESTROS:
        out: set = set()
        for db_ in _bases():
            with sqlite3.connect(db_) as c:
                t = c.execute("SELECT MAX(season) FROM matches WHERE played=1").fetchone()[0]
                for h, a in c.execute("SELECT home, away FROM matches WHERE season=?", (t,)):
                    out |= {h, a}
        _NUESTROS["x"] = out
    return _NUESTROS["x"]


def equipo(nombre: str) -> str:
    """El nombre interno si es de Primera o Segunda; si no, tal cual se ha escrito («Reims»). `canonical` busca palabras
    sueltas («Sporting» → Sporting de Gijón): por eso va por el camino prudente de los escudos."""
    from .crests import _canon_seguro
    n = " ".join(str(nombre or "").split())
    if n == "Racing Club":          # el de Avellaneda, no el de Santander
        return n
    for cand in (n, canonical(n) if n else n, _canon_seguro(n)):
        if cand and cand in nuestros() and (cand == n or _canon_seguro(n) == cand):
            return cand
    return n


_PIDS: dict = {}


def _jugadores_bd() -> list[tuple[str, str, str, str]]:
    """[(pid, nombre, equipo, temporada)] de las dos bases."""
    if "x" not in _PIDS:
        out = []
        for db_ in _bases():
            try:
                with sqlite3.connect(db_) as c:
                    out += [(str(p).split(".")[0], n, t, s) for p, n, t, s in c.execute(
                        "SELECT DISTINCT p.player_id, p.player, p.team, m.season FROM player_stats p JOIN matches m USING(match_id) "
                        "WHERE p.player_id IS NOT NULL")]
            except sqlite3.Error:
                pass
        _PIDS["x"] = out
    return _PIDS["x"]


def _mismo(a: str, b: str) -> bool:
    """El mismo nombre, o el de pila acortado con los mismos apellidos («Dani Lorenzo» y «Daniel Lorenzo»)."""
    x, y = norm(a).split(), norm(b).split()
    if x == y:
        return True
    if len(x) < 2 or x[1:] != y[1:]:
        return False
    corto, largo = sorted((x[0], y[0]), key=len)
    return len(corto) >= 3 and largo.startswith(corto)


def _de_bajas(team: str) -> set:
    """Cómo está escrito en las listas de bajas de las dos ligas cada jugador de `team`."""
    out = set()
    for ruta in (PATH.parent / "bajas.json", PATH.parent / "segunda" / "bajas.json"):
        try:
            out |= {b["jugador"] for b in json.loads(ruta.read_text(encoding="utf-8")) if b.get("equipo") == team}
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return out


def buscar_pid(jugador: str, de: str, a: str) -> str | None:
    """El id de nuestra base: por nombre completo y, si hay varios con ese nombre, por el equipo."""
    q = norm(jugador)
    L = [x for x in _jugadores_bd() if norm(x[1]) == q]
    ids = {x[0] for x in L}
    if len(ids) > 1:
        ids = {x[0] for x in L if x[2] in (de, a)}
    if not L:                                  # con el nombre de pila acortado, solo dentro de su equipo
        ids = {x[0] for x in _jugadores_bd() if x[2] == de and _mismo(x[1], jugador)}
    return ids.pop() if len(ids) == 1 else None


def _nombres(f: dict) -> set:
    """Con qué nombres sale: el apuntado, los de su id en la base y los de la lista de bajas del equipo que deja."""
    out = {f["jugador"]}
    if f.get("pid"):
        out |= {x[1] for x in _jugadores_bd() if x[0] == str(f["pid"])}
    out |= {b for b in _de_bajas(f["de"]) if any(_mismo(b, n) for n in out)}
    return out


# ---------------------------------------------------------------------------- altas y bajas del fichero
def add(jugador: str, de: str, a: str, tipo: str, pos: str, puesto: str | None = None, fecha: str | None = None,
        fuentes_: list[str] | None = None, hasta: str | None = None, opcion: str | None = None, precio: str | None = None,
        pid: str | None = None) -> dict:
    fs = [f.strip() for f in (fuentes_ or []) if f and f.strip()]
    ok, por = fuentes.validar(fs)
    if not ok:
        raise ValueError(f"no se apunta el fichaje de {jugador}: {por}")
    tipo, pos = (tipo or "").lower().replace("ó", "o"), (pos or "").upper()
    if tipo not in TIPOS:
        raise ValueError("tipo: " + "/".join(TIPOS))
    if pos not in POSICIONES:
        raise ValueError("posición: " + "/".join(POSICIONES))
    de, a = equipo(de), equipo(a)
    if not de or not a or de == a:
        raise ValueError("hacen falta los dos clubes, y distintos")
    if precio and not any(fuentes.es_oficial(f) for f in fs):
        raise ValueError("el precio solo se apunta si lo dice una fuente oficial")
    opcion = {None: "desconocido", "si": "si", "sí": "si", "no": "no"}.get(opcion, "desconocido")
    jugador = " ".join(jugador.split())
    item = {"jugador": jugador, "pos": pos, "de": de, "a": a, "tipo": tipo, "opcion_compra": opcion,
            "fecha": pd.Timestamp(fecha or pd.Timestamp.today()).strftime("%Y-%m-%d"), "fuentes": fs}
    pid = pid or buscar_pid(jugador, de, a)
    if pid:
        item["pid"] = str(pid)
    for k, v in (("puesto", puesto), ("hasta", hasta), ("precio", precio)):
        if v:
            item[k] = v.strip()
    items = load()
    for i, f in enumerate(items):
        if norm(f["jugador"]) == norm(jugador) and f["de"] == de and f["a"] == a:
            items[i] = item
            save(items)
            registrar_hist("cambio", item)
            return item
    save(items + [item])
    registrar_hist("alta", item)
    return item


def quitar(jugador: str, motivo: str, de: str | None = None, a: str | None = None) -> int:
    items = load()
    fuera = [f for f in items if norm(f["jugador"]) == norm(jugador) and (not de or f["de"] == equipo(de))
             and (not a or f["a"] == equipo(a))]
    if fuera:
        save([f for f in items if f not in fuera])
        for f in fuera:
            registrar_hist("fin", f, por=motivo)
    return len(fuera)


# ---------------------------------------------------------------------------- consultas
def _hoy(x=None) -> pd.Timestamp:
    f = pd.Timestamp(x) if x is not None else pd.Timestamp.now(tz="Europe/Madrid")
    f = f.tz_localize(None) if f.tzinfo else f
    return f.normalize()


def _temporada_desde(hoy: pd.Timestamp) -> pd.Timestamp:
    return pd.Timestamp(year=hoy.year if hoy.month >= 7 else hoy.year - 1, month=7, day=1)


def _ordenados(items: list[dict]) -> list[dict]:
    """El más reciente primero; en la misma fecha, el apuntado después."""
    return [f for _, f in sorted(enumerate(items), key=lambda x: (x[1]["fecha"], x[0]), reverse=True)]


def del_mercado(hoy=None) -> list[dict]:
    """Los de este mercado anunciados hasta hoy, el más reciente primero."""
    h = _hoy(hoy)
    return _ordenados([f for f in load() if MERCADO_DESDE <= pd.Timestamp(f["fecha"]) <= h])


def ventana(hoy=None) -> bool:
    """¿Se enseña el bloque? Desde el primer fichaje hasta `MERCADO_OCULTA`."""
    return _hoy(hoy) <= MERCADO_OCULTA and bool(del_mercado(hoy))


def de_equipo(team: str, hoy=None) -> list[dict]:
    """Los que llegan y los que se van de un equipo en este mercado, el más reciente primero; `mov`: «llega» o «sale»."""
    return [{**f, "mov": "llega" if f["a"] == team else "sale"} for f in del_mercado(hoy) if team in (f["de"], f["a"])]


def salida(team: str, fecha=None) -> dict:
    """{nombre: fichaje} de quienes ya no están en `team` en esa fecha (hoy si no se dice). Cuentan los movimientos de la
    temporada de esa fecha; manda el último del jugador con ese equipo (el que vuelve de una cesión deja de estar fuera)."""
    h = _hoy(fecha)
    desde = _temporada_desde(h)
    ult: dict = {}
    for f in reversed(_ordenados(load())):
        if team in (f["de"], f["a"]) and desde <= pd.Timestamp(f["fecha"]) <= h:
            ult[f.get("pid") or norm(f["jugador"])] = f
    return {n: f for f in ult.values() if f["de"] == team for n in _nombres(f)}


def se_fue(team: str, fecha=None) -> set:
    return set(salida(team, fecha))


def sigue_en(team: str, jugador: str, fecha=None) -> bool:
    """¿Sigue en el equipo (no consta que se haya ido)? Sin tildes ni mayúsculas."""
    return norm(jugador) not in {norm(n) for n in se_fue(team, fecha)}


def sin_idos(items: list, fecha=None) -> list:
    """Una lista de bajas (o de lo que lleve «equipo» y «jugador») sin los que ya se han ido de ese equipo."""
    return [b for b in items if sigue_en(b.get("equipo"), b.get("jugador"), fecha)]


def ultimo(pid: str, hoy=None) -> dict | None:
    """El último movimiento del jugador con ese id en esta temporada."""
    h = _hoy(hoy)
    L = [f for f in load() if str(f.get("pid")) == str(pid) and _temporada_desde(h) <= pd.Timestamp(f["fecha"]) <= h]
    return _ordenados(L)[0] if L else None


# ---------------------------------------------------------------------------- frases
def dia(f: str) -> str:
    d = pd.Timestamp(f)
    return f"{d.day} de {MESES[d.month - 1]}"


def _hasta(x: str | None) -> str:
    """«final de temporada» tal cual; una fecha, escrita («el 30 de junio de 2027»)."""
    if not x:
        return ""
    if len(x) == 10 and x[4] == "-":
        return f"el {dia(x)} de {x[:4]}"
    return x


def condiciones(f: dict) -> str:
    """«Cedido hasta final de temporada, con opción de compra»."""
    t = f["tipo"]
    if t == "cesion":
        s = "Cedido" + (f" hasta {_hasta(f['hasta'])}" if f.get("hasta") else "")
        if f.get("opcion_compra") == "si":
            s += ", con opción de compra"
    else:
        s = {"traspaso": "Traspaso", "libre": "Con la carta de libertad", "fin_cesion": "Fin de la cesión",
             "rescision": "Rescinde su contrato"}[t]
        if t in ("traspaso", "libre") and f.get("hasta"):
            s += f", firma hasta {_hasta(f['hasta'])}"
    if f.get("precio"):
        s += f", {f['precio']}"
    return s


def al(n: str) -> str:
    """«al Málaga», «a la Juventus», «a Osasuna»."""
    from . import nombres as N
    t = N.el_club(n)
    return "al " + t[3:] if t.startswith("el ") else "a " + t


def frase_ficha(f: dict) -> str:
    """La línea de la ficha del jugador: «Cedido al Málaga desde el 21 de diciembre»."""
    from . import nombres as N
    a_, el_ = al(f["a"]), dia(f["fecha"])
    return {"cesion": f"Cedido {a_} desde el {el_}", "traspaso": f"Traspasado {a_} el {el_}",
            "libre": f"Fichó por {N.el_club(f['a'])} el {el_}", "fin_cesion": f"Volvió {a_} el {el_}",
            "rescision": f"Dejó {N.el_club(f['de'])} el {el_}"}[f["tipo"]]


def frase_mercado(hoy=None) -> str:
    h = _hoy(hoy)
    if h < MERCADO_ABRE:
        return f"El mercado abre el {dia(MERCADO_ABRE)} y cierra el {dia(MERCADO_CIERRA)}."
    if h > MERCADO_CIERRA:
        return f"El mercado cerró el {dia(MERCADO_CIERRA)}."
    n = (MERCADO_CIERRA - h).days
    if n == 0:
        return "El mercado cierra hoy."
    L9 = ("", "un", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve")
    queda = "queda" if n == 1 else "quedan"
    return f"El mercado está abierto: {queda} {L9[n] if n < 10 else n} {'día' if n == 1 else 'días'}."


# ---------------------------------------------------------------------------- órdenes
def imprimir() -> None:
    items = _ordenados(load())
    if not items:
        print("No hay fichajes apuntados.")
    for f in items:
        print(f"  {f['fecha']}  {f['jugador']:24s} {f['pos']}  {f['de']} → {f['a']}  {condiciones(f)}  ({len(f['fuentes'])} fuentes)")
