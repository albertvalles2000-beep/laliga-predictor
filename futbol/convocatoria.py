"""Convocatoria y bajas antes de escribir o sellar una previa.

Una previa no puede dar a nadie por baja sin confirmarlo. Fuentes, de más a menos fiable:
  1. La lista oficial del partido en ESPN (once + banquillo, los 23 que entran en el acta), que sale ~1 h antes.
  2. Las bajas registradas a mano con su fuente (`python -m futbol bajas add ... --fuente <enlace>`): parte médico
     del club, convocatoria publicada por el club o el entrenador en rueda de prensa.
  3. La prensa (convocatorias, descartes, lesiones): sirve para buscar, NO confirma por sí sola. «Será operado»
     no es «no juega»: Guevara (Alavés, 4/12/2026) iba a operarse de una fractura facial y salió en el 67'.

`comprobar_previa` mira cada frase de la previa que nombra a un jugador junto a una palabra de ausencia
(baja, lesión, se opera, pierde a, sin X…) y la rechaza si ese jugador está convocado o si no hay forma de
confirmar la baja. `analyst.save` la llama antes de sellar.
"""
from __future__ import annotations

import re
import unicodedata

import pandas as pd

from . import bajas as B
from . import config, db, espn, news

AUSENCIA = re.compile(
    r"\b(baja|bajas|pierde a|se pierde|lesionad[oa]s?|lesi[oó]n|se opera|operad[oa]|ser[aá] operad[oa]|intervenid[oa]|"
    r"intervenci[oó]n|fractura|rotura|descartad[oa]s?|sancionad[oa]s?|no viaja|no est[aá]r[aá]|no podr[aá]|ausencia|"
    r"ausente|fuera de la (lista|convocatoria)|no entra en la (lista|convocatoria)|no convocad[oa]|enfermedad|"
    r"no llega|se cae)\b", re.I)
PRENSA = re.compile(r"convoca|convocados|lista|descart|baja|lesi|no viaja|operad|intervenid|fractura|parte m[eé]dico|"
                    r"recupera|alta m[eé]dica|vuelve|sancion", re.I)


def _plain(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s).strip()


def _event(home: str, away: str, date: pd.Timestamp):
    for d in (date.normalize(), date.normalize() - pd.Timedelta(days=1), date.normalize() + pd.Timedelta(days=1)):
        for e in espn.events_on(d, max_age_s=600):
            if e["home"] == home and e["away"] == away:
                return e
    return None


def oficial(home: str, away: str, date: pd.Timestamp) -> dict:
    """{equipo: {"once": [...], "banquillo": [...]}} de ESPN, o {} si aún no está publicada."""
    e = _event(home, away, pd.Timestamp(date))
    if not e:
        return {}
    if pd.Timestamp.now(tz="UTC") < e["date"] - pd.Timedelta(hours=3):
        return {}      # días antes, ESPN puede enseñar una lista que no es la del partido
    lu = espn.lineup(espn.summary(e["id"], final=False) or {})
    if home not in lu or away not in lu:
        return {}
    return {t: {"once": [x[0] for x in lu[t] if x[2]], "banquillo": [x[0] for x in lu[t] if not x[2]]} for t in (home, away)}


def plantilla(team: str, date: pd.Timestamp) -> set[str]:
    """Jugadores que han jugado con el equipo esta temporada (para reconocer nombres en la previa)."""
    m = db.load_matches()
    start = m[m.season == m.season.max()].date.min()
    try:
        u = espn.usage(team, pd.Timestamp(date), start, last_n=40)
        names = set(u.jugador)
    except Exception:
        names = set()
    return {n for n in names if n}


def registradas(team: str, date=None) -> list[dict]:
    """Las bajas apuntadas de un equipo; con fecha, solo las que siguen ese día (una «hasta el 1 de enero» no cuenta el 3)."""
    return [b for b in B.load() if b.get("equipo") == team and (date is None or B.sigue(b, date))]


def prensa(team: str, date: pd.Timestamp, dias: int = 4) -> list[dict]:
    df = news.load()
    if df.empty:
        return []
    d = pd.to_datetime(df.date)
    date = pd.Timestamp(date)
    sel = df[(df.team == team) & (d <= date + pd.Timedelta(hours=23)) & (d >= date - pd.Timedelta(days=dias))]
    sel = sel[(sel.title + " " + sel.summary.fillna("")).str.contains(PRENSA)]
    return [{"fecha": str(x.date)[:16], "medio": x.source, "titular": x.title, "enlace": x.link}
            for x in sel.sort_values("date", ascending=False).itertuples()][:8]


def _claves(nombre: str) -> list[str]:
    """Formas en que la previa puede nombrar al jugador: completo, apellido(s), nombre si es único."""
    p = _plain(nombre).split()
    out = {" ".join(p)}
    if len(p) >= 2:
        out.add(p[-1])
        out.add(" ".join(p[1:]))
        if len(p[0]) > 3:
            out.add(p[0])          # «Urko», «Pere Milla»…; los nombres comunes se filtran abajo si chocan
    return [k for k in out if len(k) >= 4]


def mismo(a: str, b: str) -> bool:
    """¿El mismo jugador? Nombre completo igual, o uno contenido en el otro («Vivian» / «Dani Vivian»). «Pablo García» no
    es «Pablo Ramon» ni «Andrés Martín» es «Iván Martín»."""
    pa, pb = set(_plain(a).split()), set(_plain(b).split())
    if not pa or not pb:
        return False
    corto, largo = (pa, pb) if len(pa) <= len(pb) else (pb, pa)
    return corto <= largo and (len(corto) > 1 or max(len(x) for x in corto) >= 4)


_NO_NOMBRE = {"sin", "con", "de", "del", "la", "el", "los", "las", "al", "y", "a", "ni", "que", "por", "para", "baja",
              "bajas", "pierde", "ante", "como", "sus", "tras"}
_PILA_CACHE: dict[str, set[str]] = {}


def _nombres_de_pila(date: pd.Timestamp) -> set[str]:
    """Nombres de pila de los jugadores de toda la liga esta temporada (onces de ESPN y bajas registradas).

    Sirve para no confundir a dos jugadores con el mismo apellido: «sin batir a Dani Martín» (Tenerife) no habla de Iván
    Martín (Girona), ni «Sin David Rodríguez» (Tenerife) de Luis Rodríguez (Valladolid). Falsos positivos del 10/12/2026."""
    clave = f"{config.LIGA if hasattr(config, 'LIGA') else ''}|{pd.Timestamp(date).date()}"
    if clave in _PILA_CACHE:
        return _PILA_CACHE[clave]
    nombres: set[str] = set()
    try:
        m = db.load_matches()
        start = pd.Timestamp(m[m.season == m.season.max()].date.min())
        day = pd.Timestamp(date).normalize()
        while day >= start:
            for ev in espn.events_on(day, max_age_s=None):
                if ev.get("completed"):
                    for lu in espn.lineup(espn.summary(ev["id"], final=True) or {}).values():
                        nombres.update(x[0] for x in lu if x and x[0])
            day -= pd.Timedelta(days=1)
    except Exception:
        pass
    nombres.update(b.get("jugador", "") for b in B.load())
    pila = {p[0] for p in (_plain(n).split() for n in nombres) if len(p) >= 2}
    pila = {t for t in pila if len(t) >= 3 and t not in _NO_NOMBRE}
    _PILA_CACHE[clave] = pila
    return pila


def _indice(nombres: dict[str, str]) -> dict[str, set[str]]:
    """clave → nombres completos (para descartar claves ambiguas)."""
    idx: dict[str, set[str]] = {}
    for n in nombres:
        for k in _claves(n):
            idx.setdefault(k, set()).add(n)
    return idx


def _frases(texto: str) -> list[str]:
    return [f for f in re.split(r"(?<=[.!?])\s+|\n+", texto or "") if f.strip()]


def _norm(s: str) -> str:
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


_TOK = re.compile(r"[a-z0-9]+|[.;:,()]")
_LIMITE = {".", ";", ":", ",", "(", ")"}
_AUS = [p.split() for p in (
    "baja", "bajas", "pierde a", "se pierde", "lesionado", "lesionada", "lesionados", "lesion", "se opera", "operado",
    "operada", "sera operado", "intervenido", "intervencion", "fractura", "rotura", "descartado", "descartados",
    "sancionado", "sancionados", "no viaja", "no estara", "no esta", "no podra", "no jugara", "ausencia", "ausente",
    "no convocado", "fuera de la lista", "fuera de la convocatoria", "enfermo", "enfermedad")]
_SI_DISPONIBLE = re.compile(r"\b(disponible|vuelve|regresa|recuperad|recupera|alta medica|cumple ante|cumplio|ya cumplio|"
                            r"apercibid|una amarilla|si ve|en duda)\b")


# delante del nombre solo valen las formas que lo introducen («pierde a X», «bajas: X», «no estará X»); los participios
# («lesionados», «sancionado») van detrás: «Endrick y Asencio siguen lesionados y Konaté es duda» no hace baja a Konaté
_AUS_ANTES = [p.split() for p in ("baja", "bajas", "baja de", "bajas de", "pierde a", "se pierde", "no estara", "no esta",
                                  "no podra", "no jugara", "no viaja", "ausencia de", "descartado", "descartados")]
_VERBO = {"el", "la", "los", "las", "su", "sus", "un", "una", "mucho", "algo", "aun", "todavia", "en", "hasta", "a"}
_CORTA_SIN = {"con", "el", "la", "los", "las", "de", "del", "que", "pero", "en", "por", "su", "sus", "para", "es", "y"}


def _tiene(words: list[str], frases=_AUS) -> bool:
    for i in range(len(words)):
        for p in frases:
            if words[i:i + len(p)] == p:
                if p == ["baja"] and i + 1 < len(words) and words[i + 1] in _VERBO:
                    continue      # «baja el volumen»: verbo, no ausencia
                return True
    return False


def _ausente(tokens: list[str], i0: int, i1: int) -> str | None:
    """'fuerte' si una palabra de ausencia va ligada a la mención tokens[i0:i1]; 'sin' si solo «sin X»; None si no."""
    depth, dep = 0, []
    for t in tokens:
        if t == "(":
            depth += 1
        dep.append(depth)
        if t == ")":
            depth = max(0, depth - 1)
    if dep[i0] > 0:    # dentro de un paréntesis: «bajas (A, B, C)» → la cláusula de antes del paréntesis
        j = i0
        while j > 0 and tokens[j] != "(":
            j -= 1
        k = j - 1
        while k >= 0 and tokens[k] not in _LIMITE:
            k -= 1
        antes = [t for t in tokens[k + 1:j] if t not in _LIMITE]
        clausula = antes
        if _SI_DISPONIBLE.search(" ".join(clausula)):
            return None
        return "fuerte" if _tiene(antes) else ("sin" if "sin" in antes else None)
    k = i0 - 1
    while k >= 0 and tokens[k] not in _LIMITE:
        k -= 1
    e = i1
    while e < len(tokens) and tokens[e] not in _LIMITE:
        e += 1
    antes, despues = tokens[max(k + 1, i0 - 4):i0], tokens[i1:min(e, i1 + 4)]
    clausula = tokens[k + 1:e]
    if e < len(tokens) and tokens[e] == "," and e + 1 < len(tokens):     # aposición: «Pubill, sancionado,»
        despues = despues + tokens[e + 1:e + 3]
    a, z = i0, i1      # el tramo de la frase hasta el punto y coma: «Camello, sancionado, cumple ante el Levante y estará disponible»
    while a > 0 and tokens[a - 1] not in (";", ":"):
        a -= 1
    while z < len(tokens) and tokens[z] not in (";", ":"):
        z += 1
    if _SI_DISPONIBLE.search(" ".join(tokens[a:z])):
        return None
    if tokens and tokens[0] == "si":
        return None       # hipótesis: «Si Flick reserva a Pedri…»
    if _tiene(antes, _AUS_ANTES) or _tiene(despues):
        return "fuerte"
    pre = tokens[k + 1:i0]
    if "sin" in pre:
        j = len(pre) - 1 - pre[::-1].index("sin")
        medio = pre[j + 1:]
        if len(medio) <= 4 and not (set(medio) & _CORTA_SIN):
            return "sin"
    return None


def comprobar_previa(home: str, away: str, date: pd.Timestamp, texto: str) -> tuple[list[str], list[str]]:
    """(errores, avisos) sobre las bajas que da la previa."""
    conv = oficial(home, away, date)
    equipo_de: dict[str, str] = {}
    for t in (home, away):
        for n in plantilla(t, date):
            equipo_de.setdefault(n, t)
        for n in (conv.get(t, {}).get("once", []) + conv.get(t, {}).get("banquillo", [])):
            equipo_de[n] = t
    idx = _indice(equipo_de)
    conf = {t: [b["jugador"] for b in registradas(t, date)] + sancionados(t) for t in (home, away)}
    errores, avisos, vistos = [], [], set()
    pila = _nombres_de_pila(date)
    for f in _frases(texto):
        tokens = _TOK.findall(_norm(f))
        for clave, nombres in idx.items():
            if len(nombres) != 1:
                continue
            kt = clave.split()
            for i in range(len(tokens) - len(kt) + 1):
                if tokens[i:i + len(kt)] != kt:
                    continue
                n = next(iter(nombres))
                if len(kt) == 1 and kt[0] in pila and i > 0 and tokens[i - 1] == "san":
                    continue      # «Beñat San José» (entrenador) no es «José Salinas»: falso positivo del 14/12/2026
                if (len(kt) == 1 and i > 0 and tokens[i - 1] in pila
                        and tokens[i - 1] not in _plain(n).split()):
                    continue      # «Dani Martín» no es «Iván Martín»: otro jugador con el mismo apellido
                tipo = _ausente(tokens, i, i + len(kt))
                if not tipo or (n, f) in vistos:
                    continue
                vistos.add((n, f))
                t = equipo_de[n]
                cita = f.strip()[:140]
                confirmada = any(mismo(n, c) for c in conf[t])
                if conv:
                    if n in conv[t]["once"]:
                        errores.append(f"{n} ({t}) es TITULAR en la lista oficial y la previa lo da por ausente: «{cita}»")
                    elif n in conv[t]["banquillo"]:
                        (avisos if tipo == "sin" else errores).append(
                            f"{n} ({t}) está CONVOCADO (banquillo): es suplente, no baja: «{cita}»")
                elif not confirmada:
                    errores.append(f"{n} ({t}): baja sin confirmar. La convocatoria oficial aún no ha salido y no está entre las "
                                   f"bajas registradas ni los sancionados. Confírmala (parte médico, lista del club o del "
                                   f"entrenador) y regístrala con `bajas add \"{t}\" \"{n}\" POS importancia --fuente <enlace>`, "
                                   f"o quítala: «{cita}»")
    return errores, avisos


def sancionados(team: str) -> list[str]:
    try:
        from . import sanciones
        return [x["jugador"] for x in sanciones.status().get(team, {}).get("sancionados", [])]
    except Exception:
        return []


def resumen(home: str, away: str, date: pd.Timestamp) -> dict:
    """Para el dossier: lista oficial si existe, bajas registradas con fuente y lo que dice la prensa."""
    conv = oficial(home, away, date)
    return {"oficial": conv,
            "registradas": {t: registradas(t, date) for t in (home, away)},
            "prensa": {t: prensa(t, date) for t in (home, away)}}


def markdown(R: dict, home: str, away: str) -> list[str]:
    out = ["", "## Convocatoria y bajas"]
    if R["oficial"]:
        out.append("Lista oficial del partido (ESPN): manda sobre cualquier noticia. Quien está en el banquillo es suplente, no baja.")
        for t in (home, away):
            out.append(f"- {t} · once: {', '.join(R['oficial'][t]['once'])}")
            out.append(f"  banquillo: {', '.join(R['oficial'][t]['banquillo']) or '—'}")
    else:
        out.append("**ESPN aún no da el once ni el banquillo (salen ~1 h antes).** La lista de convocados del club suele "
                   "publicarse la víspera y está en la prensa: si alguno de los titulares de abajo habla de «lista», "
                   "«convocatoria» o «citados», léelo entero (`python -m futbol articulo <enlace>`) y manda sobre lo "
                   "registrado. Solo cuentan como bajas las registradas con fuente (abajo). Una noticia de lesión u "
                   "operación no es una baja hasta que el club o el entrenador lo confirmen o el jugador no entre en la "
                   "lista; si no está claro, no lo escribas.")
    for t in (home, away):
        rg = R["registradas"][t]
        out.append(f"- Bajas registradas de {t}: " + (", ".join(
            f"{b['jugador']} ({b.get('fuente') or 'sin fuente'})" for b in rg) or "ninguna"))
        if R["oficial"]:
            todos = set(R["oficial"][t]["once"]) | set(R["oficial"][t]["banquillo"])
            for b in rg:
                if any(mismo(b["jugador"], n) for n in todos):
                    out.append(f"  ⚠ {b['jugador']} está en la lista oficial: NO es baja (`bajas` desactualizadas).")
        for p in R["prensa"][t]:
            out.append(f"  · prensa {p['fecha']} {p['medio']}: {p['titular']} — {p['enlace']}")
    return out


def ultima_previa(match_id: str) -> dict | None:
    import json
    fs = sorted((config.DATA_DIR / "analisis").glob(f"{match_id}__*.json"))
    return json.loads(fs[-1].read_text(encoding="utf-8")) if fs else None


def revisar_proximos(horas: float = 3.0) -> list[tuple[str, str, str]]:
    """Partidos que empiezan en las próximas `horas` con la lista oficial ya publicada: bajas registradas que están
    convocadas (aviso) y previas que dan por baja a un convocado (error: re-sellar antes del inicio)."""
    from .recap import kickoff_utc
    liga = "Segunda" if config.SEGUNDA else "Primera"
    m = db.load_matches()
    pend = m[~m.played & (m.date >= pd.Timestamp.today().normalize() - pd.Timedelta(days=1))
             & (m.date <= pd.Timestamp.today().normalize() + pd.Timedelta(days=1))]
    now = pd.Timestamp.now(tz="UTC")
    out = []
    for r, k in zip(pend.itertuples(), kickoff_utc(pend)):
        if k is pd.NaT or not (now - pd.Timedelta(minutes=30) <= k <= now + pd.Timedelta(hours=horas)):
            continue
        conv = oficial(r.home, r.away, r.date)
        if not conv:
            continue
        donde = f"{liga} · {r.home} - {r.away}"
        for t in (r.home, r.away):
            todos = conv[t]["once"] + conv[t]["banquillo"]
            for b in registradas(t, r.date):
                if any(mismo(b["jugador"], n) for n in todos):
                    out.append(("aviso", donde, f"{b['jugador']} está registrado como baja pero entra en la lista oficial: "
                                               f"quítalo de `bajas` y vuelve a calcular."))
        doc = ultima_previa(r.match_id)
        if doc:
            texto = doc.get("previa", "") + "\n" + "\n".join(t.get("texto", "") for t in doc.get("tesis", []))
            errs, _ = comprobar_previa(r.home, r.away, r.date, texto)
            for e in errs:
                out.append(("error", donde, "La previa publicada se equivoca con la lista oficial (re-séllala antes del inicio): " + e))
        if not any(d == donde for _, d, _ in out):
            out.append(("ok", donde, "Lista oficial publicada: la previa y las bajas cuadran con ella."))
    return out
