"""Bajas y alineaciones.

Mientras no haya una fuente automática de alineaciones accesible, las bajas se registran a mano
(lesionados, sancionados, o titulares que no salen en el once confirmado):

    python -m futbol bajas add "Real Madrid" "Mbappé" DEL clave --fuente <enlace> --motivo "Lesión muscular en el muslo"
    python -m futbol bajas add "Valencia" "Mosquera" DEF titular --fuente <enlace> --motivo "Rotura de ligamento" --hasta 2027-03-15
    python -m futbol bajas hasta "Valencia" "Mosquera" 2027-03-15      (pone o cambia la fecha de vuelta de una baja ya apuntada)
    python -m futbol bajas list
    python -m futbol bajas quitar "Espanyol" "Àlex Calatrava" --motivo "Repetida: es Cala"    (quita una sola baja, por su nombre)
    python -m futbol bajas descartar "Valencia" "Mosquera" --motivo "El club dice que no es nada" [--fuente <enlace>]
        (un caso ya mirado de «Bajas al día», en `comprobar`: no se vuelve a avisar de los partidos anteriores a hoy)
    python -m futbol bajas historial [<jugador>]      (historial de bajas: altas, cambios y fines; solo crece)
    python -m futbol bajas clear

Cada baja ajusta los goles esperados del partido. Los ajustes son heurísticos (de la literatura
sobre impacto de jugadores) hasta tener histórico de alineaciones con el que estimarlos:
  - atacante (DEL) o centrocampista (MED) ausente  -> baja la producción de goles de su equipo
  - defensa (DEF) o portero (POR) ausente          -> sube la del rival
Una baja caduca después del siguiente partido de ese equipo, salvo que lleve fecha de vuelta (`--hasta`, la que da la
fuente): entonces sigue hasta esa fecha aunque el equipo juegue (pedido el 10/12/2026 para las lesiones largas).
"""
from __future__ import annotations

import json
import sqlite3
import unicodedata

import pandas as pd

from . import config
from .teams import canonical

PATH = config.DATA_DIR / "bajas.json"
# (efecto sobre goles propios, efecto sobre goles del rival) según posición e importancia
IMPACT = {
    ("DEL", "clave"): (-0.09, 0.0), ("DEL", "titular"): (-0.04, 0.0), ("DEL", "rotacion"): (-0.01, 0.0),
    ("MED", "clave"): (-0.05, 0.03), ("MED", "titular"): (-0.025, 0.015), ("MED", "rotacion"): (-0.01, 0.0),
    ("DEF", "clave"): (0.0, 0.06), ("DEF", "titular"): (0.0, 0.03), ("DEF", "rotacion"): (0.0, 0.01),
    ("POR", "clave"): (0.0, 0.08), ("POR", "titular"): (0.0, 0.04), ("POR", "rotacion"): (0.0, 0.0),
}
CAP = 0.25
HIST = config.DATA_DIR / "bajas_hist.jsonl"
# Historial que solo crece (19/12/2026): una línea por evento (alta, cambio, fin) para enseñar algún día las lesiones de cada
# jugador. Se escribe SOLO con `registrar_hist`.
_CAMPOS_HIST = ("equipo", "jugador", "pos", "importancia", "motivo", "fuente", "desde", "hasta")


def registrar_hist(evento: str, b: dict, por: str | None = None, t: str | None = None, **extra) -> dict:
    """Añade una línea al historial (`data/[segunda/]bajas_hist.jsonl`; se crea si no existe). `evento`: alta, cambio o fin;
    `por`: por qué terminó (caduca_por_partido, fecha_hasta, quitada_a_mano…). Nunca reescribe lo anterior."""
    linea = {"t": t or pd.Timestamp.now().strftime("%Y-%m-%dT%H:%M:%S"), "evento": evento}
    for k in _CAMPOS_HIST:
        linea[k] = b.get(k)
    if por:
        linea["por"] = por
    linea.update(extra)
    HIST.parent.mkdir(parents=True, exist_ok=True)
    with HIST.open("a", encoding="utf-8") as f:
        f.write(json.dumps(linea, ensure_ascii=False) + "\n")
    return linea


def hist_load() -> list[dict]:
    try:
        return [json.loads(l) for l in HIST.read_text(encoding="utf-8").splitlines() if l.strip()]
    except FileNotFoundError:
        return []


def retiradas() -> dict:
    """{(equipo, jugador normalizado): cuándo} de las bajas cuyo último apunte en el historial es el «fin» y ya no están
    en el registro: las que se han quitado a mano o han caducado (31/12/2026)."""
    vivas = {(canonical(b["equipo"]), norm(b["jugador"])) for b in load()}
    ult: dict = {}
    for h in hist_load():
        ult[(canonical(h["equipo"]), norm(h["jugador"]))] = h
    return {k: h.get("t", "") for k, h in ult.items() if h["evento"] == "fin" and k not in vivas}


def sembrar_hist() -> int:
    """Siembra el historial con las bajas vigentes como «alta» (con su `desde`). Idempotente: no repite una baja que ya
    tiene su alta (mismo equipo, jugador y `desde`). Devuelve cuántas líneas ha escrito."""
    ya = {(h["equipo"], h["jugador"], h.get("desde")) for h in hist_load() if h["evento"] == "alta"}
    hoy = pd.Timestamp.today().strftime("%Y-%m-%d")
    n = 0
    for b in load():
        b = {**b, "desde": b.get("desde") or hoy}
        if (b["equipo"], b["jugador"], b["desde"]) not in ya:
            registrar_hist("alta", b, sembrada=True)
            n += 1
    return n


def reconstruir_hist_git() -> int:
    """Reconstruye el pasado a partir de los commits de `bajas.json`: lo que aparece es una alta, lo que cambia de motivo o de
    fecha de vuelta es un cambio y lo que desaparece es un fin (sin saber por qué: `por` = no_consta). Todo con la fecha del
    commit y `reconstruida: true`; no se inventa nada. Idempotente: si ya hay líneas reconstruidas, no hace nada."""
    import subprocess
    if any(h.get("reconstruida") for h in hist_load()):
        return 0
    rel = PATH.relative_to(config.ROOT).as_posix()
    run = lambda *a: subprocess.run(["git", "-C", str(config.ROOT), *a], capture_output=True, text=True, encoding="utf-8").stdout
    commits = [l.split(" ", 1) for l in run("log", "--follow", "--reverse", "--format=%H %cI", "--", rel).splitlines() if l.strip()]
    key = lambda b: (b["equipo"], b["jugador"], b.get("desde"))
    prev: dict = {}
    n = 0
    for h, fecha in commits:
        try:
            cur = {key(b): b for b in json.loads(run("show", f"{h}:{rel}") or "[]")}
        except (json.JSONDecodeError, KeyError):
            continue
        t = pd.Timestamp(fecha).tz_convert(None).strftime("%Y-%m-%dT%H:%M:%S") if pd.Timestamp(fecha).tzinfo else fecha[:19]
        for k, b in cur.items():
            if k not in prev:
                registrar_hist("alta", b, t=t, reconstruida=True); n += 1
            elif any(prev[k].get(c) != b.get(c) for c in ("motivo", "hasta", "importancia", "fuente")):
                registrar_hist("cambio", b, t=t, reconstruida=True); n += 1
        for k, b in prev.items():
            if k not in cur:
                registrar_hist("fin", b, por="no_consta", t=t, reconstruida=True); n += 1
        prev = cur
    return n


def load() -> list[dict]:
    try:
        return json.loads(PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save(items: list[dict]) -> None:
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def _fecha(x: str) -> str:
    try:
        return pd.Timestamp(x).strftime("%Y-%m-%d")
    except Exception:
        raise ValueError(f"fecha de vuelta no válida: {x!r} (escríbela AAAA-MM-DD)")


def sigue(b: dict, fecha) -> bool:
    """¿Sigue de baja en esa fecha? Sin fecha de vuelta, sí (caduca con `expire`); con ella, hasta ese día incluido."""
    if not b.get("hasta"):
        return True
    f = pd.Timestamp(fecha)
    f = f.tz_localize(None) if f.tzinfo else f
    return f.normalize() <= pd.Timestamp(b["hasta"])


MESES_VUELTA = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")


def vuelta(hasta, motivo: str = "") -> dict:
    """La vuelta prevista, con una sola regla para toda la web (la ficha del partido, la de equipo y la de jugador; 25/12/2026).

    `hasta` es el último día de baja: la vuelta es el día siguiente. Si cae en el día 1 se dice solo el mes; si `hasta` es el
    final de la temporada (30 de junio) no hay fecha. Devuelve {} si no hay nada que decir o {"k": "fecha" | "mes" |
    "temporada" | "fuera", "t": como en una frase («3 de enero», «enero», «la próxima temporada»), "c": corta con el año}."""
    if not hasta:   # sin fecha, pero el motivo dice que no vuelve en lo que queda de curso (21/12/2026)
        if "resto de la temporada" in motivo.lower():
            return {"k": "temporada", "t": "la próxima temporada", "c": "la próxima temporada"}
        return {}
    d = pd.Timestamp(hasta)
    if (d.month, d.day) == (6, 30):
        if "temporada" in motivo.lower():
            return {"k": "temporada", "t": "la próxima temporada", "c": "la próxima temporada"}
        return {"k": "fuera", "t": "", "c": ""}
    v = d + pd.Timedelta(days=1)
    mes = MESES_VUELTA[v.month - 1]
    if v.day == 1:
        return {"k": "mes", "t": mes, "c": f"{mes[:3]} {v.year}"}
    return {"k": "fecha", "t": f"{v.day} de {mes}", "c": f"{v.day} {mes[:3]} {v.year}"}


def norm(s: str) -> str:
    """Nombre sin tildes ni mayúsculas, para comparar jugadores."""
    return " ".join("".join(c for c in unicodedata.normalize("NFKD", str(s or "")) if not unicodedata.combining(c)).lower().split())


def parecidos(a: str, b: str) -> bool:
    """¿Pueden ser el mismo jugador? Mismo nombre, uno contenido en el otro (`convocatoria.mismo`), o uno es una sola palabra
    de 4 letras o más con la que empieza alguna del otro («Cala» / «Àlex Calatrava», 23/12/2026). Compartir solo el nombre
    de pila no basta («Pablo Ramon» no es «Pablo García»)."""
    na, nb = norm(a), norm(b)
    if na == nb:
        return True
    from .convocatoria import mismo          # perezoso: convocatoria importa este módulo
    if mismo(a, b):
        return True
    for uno, otro in ((na.split(), nb.split()), (nb.split(), na.split())):
        if len(uno) == 1 and len(uno[0]) >= 4 and any(p.startswith(uno[0]) for p in otro):
            return True
    return False


_PLANTILLA: dict[tuple[str, str], dict[str, str]] = {}
_PLANTILLA_ID: dict[tuple[str, str], dict[str, str]] = {}      # lo mismo, con el identificador de cada nombre


def plantilla(team: str, db_path=None) -> dict[str, str]:
    """{nombre con `norm`: nombre} de los jugadores del equipo esta temporada (`player_stats`, solo lectura). Vacío si no se
    puede leer. `db_path`: la base de otra liga; sin él, la de la liga activa."""
    path = db_path or config.DB_PATH
    clave = (str(path), team)
    if clave not in _PLANTILLA:
        try:
            con = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
            try:
                filas = con.execute("SELECT DISTINCT player, player_id FROM player_stats WHERE team = ? AND substr(match_id, 1, 7) = "
                                    "(SELECT max(substr(match_id, 1, 7)) FROM player_stats)", (team,)).fetchall()
            finally:
                con.close()
        except sqlite3.Error:
            return {}
        _PLANTILLA[clave] = {norm(n): n for n, _ in filas if n}
        _PLANTILLA_ID[clave] = {norm(n): str(i) for n, i in filas if n and i}
    return _PLANTILLA[clave]


def es_repetida(equipo: str, a: str, b: str, db_path=None) -> bool:
    """¿Dos nombres de baja del mismo equipo son la misma persona? `parecidos` y que no sean dos fichas distintas de la
    plantilla (ESPN a veces da dos nombres al mismo identificador: «Javi Guerra» / «Javier Guerra» sí es uno)."""
    if norm(a) == norm(b):
        return True
    p = plantilla(canonical(equipo), db_path)
    if norm(a) in p and norm(b) in p:
        ids = _PLANTILLA_ID.get((str(db_path or config.DB_PATH), canonical(equipo)), {})
        return ids.get(norm(a)) is not None and ids.get(norm(a)) == ids.get(norm(b))
    return parecidos(a, b)


def add(team: str, player: str, pos: str, importance: str, fuente: str | None = None, motivo: str | None = None,
        hasta: str | None = None, fuentes: list[str] | None = None) -> dict:
    pos, importance = pos.upper(), importance.lower().replace("ó", "o")
    if (pos, importance) not in IMPACT:
        raise ValueError("posición: POR/DEF/MED/DEL; importancia: clave/titular/rotacion")
    item = {"equipo": canonical(team), "jugador": player, "pos": pos, "importancia": importance,
            "desde": pd.Timestamp.today().strftime("%Y-%m-%d")}
    if fuente:
        item["fuente"] = fuente
    if fuentes and len([f for f in fuentes if f]) > 1:     # las que la confirman (14/12/2026: tres medios si no hay oficial)
        item["fuentes"] = [f for f in fuentes if f]
    if motivo:      # qué tiene, en pocas palabras («Lesión muscular en el muslo», «Fractura de tibia y peroné»): se enseña en el panel
        item["motivo"] = motivo.strip().rstrip(".")
    if hasta:       # fecha de vuelta que da la fuente: la baja no caduca antes
        item["hasta"] = _fecha(hasta)
    items = load()
    # 22/12/2026: ya de baja, se actualiza en su sitio (no se duplica). `desde` pasa a hoy (desde cuándo consta tal como
    # está ahora; el alta original queda en el historial): con el viejo, `expire` borraba las que no llevan fecha de vuelta
    # 23/12/2026: tampoco con otro nombre («Cala» / «Àlex Calatrava»): se actualiza la que había y conserva el suyo
    suyas = [i for i, b in enumerate(items) if canonical(b["equipo"]) == item["equipo"]]
    igual = [i for i in suyas if norm(items[i]["jugador"]) == norm(player)]
    for i in igual or [i for i in suyas if es_repetida(item["equipo"], items[i]["jugador"], player)]:
        b = items[i]
        base = {k: v for k, v in b.items() if k not in ("fuente", "fuentes", "motivo", "hasta")}
        items[i] = {**base, **item, "jugador": b["jugador"]}
        save(items)
        registrar_hist("cambio", items[i])
        return items[i]
    save(items + [item])
    registrar_hist("alta", item)
    return item


def set_hasta(team: str, player: str, hasta: str) -> int:
    """Pone (o cambia) la fecha de vuelta de una baja ya apuntada. Devuelve cuántas entradas ha tocado."""
    t, q, h, n = canonical(team), player.lower(), _fecha(hasta), 0
    items = load()
    for b in items:
        if b["equipo"] == t and b["jugador"].lower() == q:
            b["hasta"] = h
            n += 1
            registrar_hist("cambio", b)
    if n:
        save(items)
    return n


def quitar(team: str, player: str, por: str) -> bool:
    """Quita UNA baja por su nombre exacto (sin mirar tildes ni mayúsculas) y deja el «fin» en el historial. Devuelve si la
    ha encontrado."""
    t, items = canonical(team), load()
    for i, b in enumerate(items):
        if canonical(b["equipo"]) == t and norm(b["jugador"]) == norm(player):
            save(items[:i] + items[i + 1:])
            registrar_hist("fin", b, por=por)
            return True
    return False


def descartar(team: str, player: str, motivo: str, fuente: str | None = None) -> dict:
    """Apunta en `data/[segunda/]bajas_descartes.json` un caso de «Bajas al día» ya mirado, con la fecha de hoy."""
    item = {"equipo": canonical(team), "jugador": player, "motivo": motivo.strip(),
            "fecha": pd.Timestamp.today().strftime("%Y-%m-%d")}
    if fuente:
        item["fuente"] = fuente
    path = PATH.with_name("bajas_descartes.json")
    try:
        items = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        items = []
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items + [item], ensure_ascii=False, indent=2), encoding="utf-8")
    return item


def clear(team: str | None = None) -> None:
    quitadas = load() if team is None else [b for b in load() if b["equipo"] == canonical(team)]
    for b in quitadas:
        registrar_hist("fin", b, por="quitada_a_mano")
    save([] if team is None else [b for b in load() if b["equipo"] != canonical(team)])


def active_for(team: str, match_date: pd.Timestamp) -> list[dict]:
    from . import fichajes          # el que se ha ido del equipo (22/12/2026) ya no es baja suya
    return fichajes.sin_idos([b for b in load() if b["equipo"] == team and pd.Timestamp(b["desde"]) <= match_date + pd.Timedelta(days=1)
                              and sigue(b, match_date)], match_date)


def multipliers(home: str, away: str, match_date: pd.Timestamp,
                extra: list[dict] | None = None) -> tuple[float, float, list[dict]]:
    """Factores multiplicativos para λ local y λ visitante (bajas manuales + `extra`,
    p. ej. las deducidas del once confirmado; sin duplicar jugadores)."""
    own = {home: 0.0, away: 0.0}
    opp = {home: 0.0, away: 0.0}
    used = []
    for team in (home, away):
        items = active_for(team, match_date)
        items += [b for b in (extra or []) if b["equipo"] == team
                  and not any(es_repetida(team, r["jugador"], b["jugador"]) for r in items)]
        for b in items:
            if b.get("banquillo"):      # titular habitual que empieza en el banquillo: no es baja
                continue
            o, r = IMPACT[(b["pos"], b["importancia"])]
            own[team] += o
            opp[team] += r
            used.append(b)
    clip = lambda x: max(-CAP, min(CAP, x))
    mh = 1 + clip(own[home] + opp[away])
    ma = 1 + clip(own[away] + opp[home])
    return mh, ma, used


def expire(matches: pd.DataFrame) -> int:
    """Elimina bajas cuyo equipo ya ha jugado (con resultado) después de registrarlas. Las que llevan fecha de vuelta
    siguen hasta ese día, juegue o no el equipo."""
    items, keep = load(), []
    played = matches[matches.played]
    hoy = pd.Timestamp.today().normalize()
    for b in items:
        if b.get("hasta"):
            if hoy <= pd.Timestamp(b["hasta"]):
                keep.append(b)
            else:
                registrar_hist("fin", b, por="fecha_hasta")
            continue
        t, since = b["equipo"], pd.Timestamp(b["desde"])
        later = played[((played.home == t) | (played.away == t)) & (played.date >= since)]
        if later.empty:
            keep.append(b)
        else:
            registrar_hist("fin", b, por="caduca_por_partido")
    save(keep)
    return len(items) - len(keep)


# ----------------------------------------------------------------------------
# Árbitro designado (se registra en el pre-partido cuando se publica la designación)
# ----------------------------------------------------------------------------
REF_PATH = config.DATA_DIR / "arbitros.json"


def set_referee(match_id: str, referee: str) -> None:
    try:
        d = json.loads(REF_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        d = {}
    d[match_id] = referee
    REF_PATH.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def referees_override() -> dict:
    try:
        return json.loads(REF_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
