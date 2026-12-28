"""Comprobador automático de hechos de una previa, antes de gastar una vuelta del revisor independiente.

Nace de los 84 errores que el revisor encontró en las 15 previas del 5/12/2026: casi todos eran de unos pocos tipos que
se pueden comprobar con datos que ya tenemos (resultados en todas las competiciones, calendario, clasificación oficial,
dossier y bajas registradas). No sustituye al revisor: no entiende el texto, solo busca frases con una forma conocida.

Dos niveles:
- «error»: el dato dice otra cosa (una racha que no sale, un partido de Copa ya jugado escrito en futuro, un puesto que
  no es el de la tabla oficial…). Se corrige antes de pedir revisión.
- «comprobar»: no se puede decidir solo (alguien «es duda», un superlativo sin cifra, un puesto que puede caducar antes
  del partido). Es un recordatorio de mirar la fuente.

Uso: `python -m futbol [--liga 2] hechos "<id>" <previa.json>`; `revisar` lo ejecuta antes de preparar el paquete."""
from __future__ import annotations

import json
import re
import unicodedata

import pandas as pd

from . import config

NUM = {"un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9,
       "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15, "dieciséis": 16, "dieciseis": 16,
       "diecisiete": 17, "dieciocho": 18, "diecinueve": 19, "veinte": 20}
_N = r"(\d{1,2}|" + "|".join(sorted(NUM, key=len, reverse=True)) + r")"
ORD = {"líder": 1, "lider": 1, "primero": 1, "primer": 1, "segundo": 2, "tercero": 3, "tercer": 3, "cuarto": 4, "quinto": 5, "sexto": 6,
       "séptimo": 7, "septimo": 7, "octavo": 8, "noveno": 9, "décimo": 10, "decimo": 10, "undécimo": 11, "undecimo": 11,
       "duodécimo": 12, "duodecimo": 12, "decimotercero": 13, "decimocuarto": 14, "decimoquinto": 15, "decimosexto": 16,
       "decimoséptimo": 17, "decimoseptimo": 17, "decimoctavo": 18, "decimonoveno": 19, "vigésimo": 20, "vigesimo": 20}
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
COMPS = {"Copa": r"\bcopa\b", "Champions": r"\bchampions\b", "Europa League": r"\beuropa league\b", "Conference": r"\bconference\b",
         "Supercopa": r"\bsupercopa\b"}
# presente o futuro («juega la Copa el jueves») frente a pasado («jugó», «ganó»)
_FUT = re.compile(r"\b(juega|juegan|jugar[áa]n?|visita|visitan|visitar[áa]n?|recibe|reciben|recibir[áa]n?|viaja|viajan|viajar[áa]n?|"
                  r"afronta|afrontan|afrontar[áa]n?|tendr[áa]n? que|llegar[áa]n? cargad\w+|si \w+ no rota|se va a la pr[óo]rroga|"
                  r"cambiar[íi]a los onces|espera|esperan|tiene|tienen|disputa|disputan|disputar[áa]n?)\b", re.I)
_PAS = re.compile(r"\b(jugó|jugaron|ganó|ganaron|perdió|perdieron|cayó|cayeron|empató|empataron|goleó|pasó|pasaron|"
                  r"eliminó|eliminad[oa]s?|quedó|rotó|rotaron|venció|superó|resolvió|descansó|marcó|"
                  r"necesitó|sufrió|se impuso|se clasificó|remontó|saldó|cumplió|dejó|hizo|hicieron|repitió|"
                  r"viene de|vienen de|ya jug\w+|tras (?:jugar|ganar|perder|caer|empatar|golear|eliminar))(?![\wáéíóúñ])", re.I)
ZONAS = {"1": {"n": 20, "desc": 18, "playoff": None, "directo": None, "europa": 6, "conference": 7, "champions": 4},
         "2": {"n": 22, "desc": 19, "playoff": 6, "directo": 2, "europa": None, "champions": None}}


def _plano(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c)).lower()


def _num(s: str) -> int | None:
    s = (s or "").strip().lower()
    return int(s) if s.isdigit() else NUM.get(s)


def _texto(md: str) -> str:
    return re.sub(r"[*_`#>]", "", md or "")


def frases(md: str) -> list[tuple[int, str]]:
    """(párrafo, frase) de la previa, sin marcas de Markdown."""
    out = []
    for i, par in enumerate(p for p in _texto(md).split("\n") if p.strip()):
        for f in re.split(r"(?<=[.!?…])\s+(?=[A-ZÁÉÍÓÚÑ¿¡«\"“(])", par.strip()):
            if f.strip():
                out.append((i, f.strip()))
    return out


# ---------------------------------------------------------------------------- equipos
def alias(team: str) -> list[str]:
    """Formas de nombrar al equipo en una previa (regex), de la más larga a la más corta."""
    from .entrenadores import ALIAS
    from .news import _aliases
    out = set(ALIAS.get(team) or []) | {re.escape(a) for a in _aliases(team)}
    if team.endswith(" B"):
        out |= {"filial"}
    if team == "Real Sociedad":
        out |= {r"Real(?!\s+(?:Madrid|Oviedo|Betis|Sociedad B|Valladolid|Zaragoza|Mallorca))"}
    return sorted(out, key=len, reverse=True)


class Quien:
    """A qué equipo se refiere un punto del texto: el último nombrado antes de él en el párrafo; si no hay, el primero
    que se nombre después dentro de la frase."""

    def __init__(self, L: str, V: str):
        self.L, self.V = L, V
        self.pat = {t: re.compile(r"(?<![\wáéíóúñ])(?:" + "|".join(alias(t)) + r")(?![\wáéíóúñ])") for t in (L, V)}
        # «Real Sociedad B» no es «Real Sociedad»; «Celta B» no es «Celta»
        self.otro = {L: V, V: L}

    def menciones(self, s: str) -> list[tuple[int, str]]:
        m = []
        for t, p in self.pat.items():
            for x in p.finditer(s):
                m.append((x.start(), x.end(), t))
        m.sort()
        # una mención contenida en otra más larga del otro equipo no cuenta («Real Sociedad» dentro de «Real Sociedad B»)
        out = []
        for a in m:
            if any(b is not a and b[0] <= a[0] and b[1] >= a[1] and (b[1] - b[0]) > (a[1] - a[0]) for b in m):
                continue
            out.append((a[0], a[2]))
        return out

    def de(self, parrafo: str, pos: int) -> str | None:
        """Equipo del que habla el punto `pos` del párrafo: el nombrado justo antes dentro de la frase; si la frase no
        nombra a ninguno antes, el sujeto de la frase anterior (su primer equipo nombrado); si no, el siguiente."""
        ms = self.menciones(parrafo)
        cortes = [0] + [m.end() for m in re.finditer(r"(?<=[.!?…])\s+(?=[A-ZÁÉÍÓÚÑ¿¡«\"“(])", parrafo)]
        ini = max(c for c in cortes if c <= pos)
        en_frase = [t for p, t in ms if ini <= p <= pos]
        if en_frase:
            return en_frase[-1]
        for c0, c1 in reversed(list(zip(cortes, cortes[1:]))):
            if c1 > ini:
                continue
            prev = [t for p, t in ms if c0 <= p < c1]
            if prev:
                return prev[0]
        desp = [t for p, t in ms if p > pos]
        return desp[0] if desp else None


# ---------------------------------------------------------------------------- datos
class Datos:
    def __init__(self, match_id: str, ahora: pd.Timestamp | None = None):
        from . import db, recap, todas
        m = db.load_matches()
        r = m[m.match_id == match_id]
        if r.empty:
            raise ValueError(f"No encuentro el partido {match_id}")
        self.m, self.r = m, r.iloc[0]
        self.id, self.L, self.V = match_id, self.r.home, self.r.away
        self.ko = recap.kickoff_utc(r).iloc[0].tz_convert("Europe/Madrid").tz_localize(None)
        self.ahora = (ahora or pd.Timestamp.now(tz="Europe/Madrid").tz_localize(None))
        self.P = {}
        for t in (self.L, self.V):
            try:
                p = todas.partidos(t)
                # lo ya jugado antes de este partido (y no el propio partido, si se comprueba una previa antigua)
                self.P[t] = p[(p.date < self.ko - pd.Timedelta(hours=3))].sort_values("date").reset_index(drop=True)
            except Exception:
                self.P[t] = pd.DataFrame(columns=["date", "comp", "home", "rival", "gf", "ga"])
        self._tabla = None
        self._dossier = None
        self._prox = {}

    # resultados -------------------------------------------------------------
    def serie(self, team: str, liga: bool) -> pd.DataFrame:
        p = self.P[team]
        return p[p.comp == "Liga"] if liga else p

    def descanso(self, team: str) -> int | None:
        p = self.P[team]
        if p.empty:
            return None
        return int((self.ko.normalize() - p.iloc[-1].date.normalize()).days)

    def proximos(self, team: str) -> list[dict]:
        """Partidos aún no jugados del equipo (todas las competiciones), con rival y fecha en hora de Madrid."""
        if team in self._prox:
            return self._prox[team]
        from . import todas
        from .context import ESPN, _get
        out = []
        tid = todas.ids().get(team)
        for lg, nombre in ((config.ESPN_LEAGUE, "Liga"), ("esp.copa_del_rey", "Copa"), ("uefa.champions", "Champions"),
                           ("uefa.europa", "Europa League"), ("uefa.europa.conf", "Conference")):
            try:
                d = _get(f"{ESPN}/{lg}/teams/{tid}/schedule?fixture=true", f"espn_fix_{lg}_{tid}.json", 6 * 3600) if tid else None
            except Exception:
                d = None
            for e in (d or {}).get("events", []):
                c = e["competitions"][0]
                if (c.get("status") or {}).get("type", {}).get("completed"):
                    continue
                k = pd.Timestamp(e["date"]).tz_convert("Europe/Madrid").tz_localize(None)
                op = [x for x in c["competitors"] if x["team"]["id"] != tid]
                if op:
                    out.append({"fecha": k, "comp": nombre, "rival": todas.rival(op[0])})
        out.sort(key=lambda x: x["fecha"])
        self._prox[team] = out
        return out

    # clasificación ------------------------------------------------------------
    def tabla(self) -> dict:
        if self._tabla is None:
            try:
                from .revision import _tabla_espn
                self._tabla = _tabla_espn()
            except Exception:
                self._tabla = {}
        return self._tabla

    def jornada_antes(self) -> list[str]:
        """Partidos de liga que se juegan entre ahora y el inicio de este: la clasificación puede cambiar."""
        from . import recap
        m = self.m[(self.m.season == self.r.season) & (~self.m.played.astype(bool)) & (self.m.match_id != self.id)].copy()
        if m.empty:
            return []
        k = recap.kickoff_utc(m).dt.tz_convert("Europe/Madrid").dt.tz_localize(None)
        m = m[(k < self.ko) & (k > self.ahora - pd.Timedelta(hours=3))]
        return [f"{x.home}-{x.away}" for x in m.itertuples()]   # los nombres no llevan guion

    # dossier -----------------------------------------------------------------
    def dossier(self) -> tuple[dict, str]:
        if self._dossier is None:
            base = config.ROOT / "data" / ("segunda/" if config.LIGA == "2" else "") / "dossiers"
            try:
                D = json.loads((base / f"{self.id}.json").read_text(encoding="utf-8"))
            except Exception:
                D = {}
            try:
                md = (base / f"{self.id}.md").read_text(encoding="utf-8")
            except Exception:
                md = ""
            self._dossier = (D, md)
        return self._dossier

    def bajas(self, team: str) -> list[str]:
        try:
            from . import bajas
            return [b["jugador"] for b in bajas.load() if b.get("equipo") == team and bajas.sigue(b, self.r.date)]
        except Exception:
            return []

    def bajas_sin_fuente(self, team: str) -> list[str]:
        try:
            from . import bajas
            return [b["jugador"] for b in bajas.load() if b.get("equipo") == team and not b.get("fuente")
                    and bajas.sigue(b, self.r.date)]
        except Exception:
            return []


def _res(x) -> str:
    return "G" if x.gf > x.ga else ("E" if x.gf == x.ga else "P")


def _cuenta(p: pd.DataFrame, m: int, que: str) -> int:
    return sum(1 for x in p.tail(m).itertuples() if _res(x) == que)


def _racha(p: pd.DataFrame, pred) -> int:
    n = 0
    for x in reversed(list(p.itertuples())):
        if not pred(x):
            break
        n += 1
    return n


def _partido(x) -> str:
    lugar = "en casa ante" if x.home else "en campo de"
    return f"{x.date:%d/%m} {x.comp}: {lugar} {x.rival} {x.gf}-{x.ga}"


# ---------------------------------------------------------------------------- reglas
def _aviso(out, nivel, regla, frase, msg):
    out.append({"nivel": nivel, "regla": regla, "frase": frase.strip(), "aviso": msg})


_LIGA = re.compile(r"\bde liga\b|\ben liga\b|\ben la liga\b|\bjornadas?\b|\bliguer[oa]s?\b|\bde la liga\b", re.I)
_VERBO = {"gan": "G", "venc": "G", "victoria": "G", "triunfo": "G", "perd": "P", "derrota": "P", "caíd": "P", "empat": "E", "empate": "E"}


def _tipo(s: str) -> str | None:
    s = _plano(s)
    for k, v in _VERBO.items():
        if _plano(k) in s:
            return v
    return None


_CORTA = re.compile(r"(cort[óo]|rompi[óo]|puso fin a|fren[óo]|acab[óo] con|termin[óo] con|dej[óo] atr[áa]s|llevaba|sumaba|encadenaba|ven[íi]a de)\s+(?:una racha de\s+|con\s+)?$", re.I)
_TODO = re.compile(r"contando (la|el|los|las) |entre todas las competiciones|partidos oficiales|con la copa|copa incluida", re.I)


def _alcance(frase: str, m) -> str:
    """«liga» si lo dice junto a la racha, «todo» si dice que cuenta la Copa o Europa, «ambiguo» si la Liga sale en
    otra parte de la frase, «nada» si no dice competición."""
    cola = frase[m.end():m.end() + 28]
    if _LIGA.search(m.group(0)) or re.match(r"\s*(?:de|en)\s+(?:la\s+)?liga\b|\s*liguer", cola, re.I):
        return "liga"
    if _TODO.search(frase):
        return "todo"
    return "ambiguo" if _LIGA.search(frase) else "nada"


def _lugar(p: pd.DataFrame, frase: str, m) -> pd.DataFrame:
    """Solo los partidos en casa o fuera, si la frase lo dice junto a la racha."""
    fp = _plano(frase[max(0, m.start() - 30):m.end() + 30])
    if re.search(r"\ben casa\b|\bcomo local\b|\ben su (campo|estadio)\b|\bante su aficion\b", fp) and "fuera de casa" not in fp:
        return p[p.home.astype(bool)]
    if re.search(r"\bfuera de casa\b|\ba domicilio\b|\bcomo visitante\b|\blejos de\b", fp):
        return p[~p.home.astype(bool)]
    return p


def r_rachas(D: Datos, Q: Quien, par: str, frase: str, off: int, out: list, prev: str = ""):
    nombre = {"G": "victorias", "E": "empates", "P": "derrotas"}
    # «ha ganado cuatro de sus cinco últimos partidos», «una victoria en los últimos cinco»
    for m in re.finditer(r"(ha ganado|han ganado|gan[óo]|ha perdido|han perdido|perdi[óo]|ha empatado|empat[óo]|suma|lleva|con)?\s*(?:solo |sólo |apenas )?"
                         + _N + r"\s*(victorias?|derrotas?|empates?|triunfos?)?\s*(?:de|en)\s+(?:sus|los|las)\s+(?:" + _N + r"\s+)?[úu]ltim[oa]s\s+(?:" + _N
                         + r"\s+)?(partidos|jornadas|encuentros|salidas|visitas)", frase, re.I):
        n, mm = _num(m.group(2)), _num(m.group(4) or m.group(5) or "")
        que = _tipo((m.group(1) or "") + " " + (m.group(3) or ""))
        if n is None or mm is None or que is None or m.group(6).lower() in ("salidas", "visitas"):
            continue
        t = Q.de(par, off + m.start())
        if not t:
            continue
        S_, SL = _lugar(D.serie(t, False), frase, m), _lugar(D.serie(t, True), frase, m)
        todo, liga = _cuenta(S_, mm, que), _cuenta(SL, mm, que)
        al = "liga" if m.group(6).lower() == "jornadas" else _alcance(frase, m)
        if al == "liga":
            if liga != n:
                _aviso(out, "error", "racha", frase, f"{t}: en sus {mm} últimos partidos de Liga lleva {liga} {nombre[que]}, no {n}.")
        elif al == "ambiguo" and n in (todo, liga):
            pass
        elif todo != n:
            if liga == n and al == "nada":
                ult = D.P[t].iloc[-1]
                _aviso(out, "error", "racha", frase, f"{t}: {n} de {mm} solo sale contando la Liga; con todas las competiciones son {todo} "
                       f"(último partido: {_partido(ult)}). Escribe «de Liga» y cuenta el partido de {ult.comp}.")
            else:
                _aviso(out, "error", "racha", frase, f"{t}: en sus {mm} últimos partidos lleva {todo} {nombre[que]} ({liga} contando solo la Liga), no {n}.")
    # «lleva cinco partidos sin perder», «cuatro victorias seguidas», «tras cinco derrotas»
    PRED = {"sin ganar": lambda x: _res(x) != "G", "sin perder": lambda x: _res(x) != "P", "sin marcar": lambda x: x.gf == 0,
            "sin encajar": lambda x: x.ga == 0, "G": lambda x: _res(x) == "G", "P": lambda x: _res(x) == "P", "E": lambda x: _res(x) == "E"}
    hall = []
    for m in re.finditer(_N + r"\s+(partidos|jornadas|encuentros)\s+(?:seguid[oa]s\s+|consecutiv[oa]s\s+|de liga\s+|oficiales\s+)*sin\s+(ganar|perder|marcar|encajar|conocer la victoria|ver puerta|hacer un gol)", frase, re.I):
        k = {"conocer la victoria": "sin ganar", "ver puerta": "sin marcar", "hacer un gol": "sin marcar"}.get(m.group(3).lower(), "sin " + m.group(3).lower())
        hall.append((m, _num(m.group(1)), k, m.group(2).lower() == "jornadas", f"partidos {k}"))
    for m in re.finditer(_N + r"\s+(victorias|derrotas|empates|triunfos)\s+(?:seguid[oa]s|consecutiv[oa]s)", frase, re.I):
        hall.append((m, _num(m.group(1)), _tipo(m.group(2)), False, f"{m.group(2).lower()} seguidas"))
    for m in re.finditer(r"(?:tras|despu[ée]s de)\s+" + _N + r"\s+(derrotas|victorias)(?!\s+(?:seguid|consecutiv|en|de))", frase, re.I):
        hall.append((m, _num(m.group(1)), _tipo(m.group(2)), False, f"{m.group(2).lower()} seguidas"))
    for m, n, k, jorn, etiqueta in hall:
        t = Q.de(par, off + m.start())
        if not t or n is None or k not in PRED:
            continue
        if _CORTA.search(frase[:m.start()]):   # una racha que ya se cortó: no es la actual
            continue
        S_, SL = _lugar(D.serie(t, False), frase, m), _lugar(D.serie(t, True), frase, m)
        todo, liga = _racha(S_, PRED[k]), _racha(SL, PRED[k])
        # «después de seis jornadas sin perder»: puede ser la racha que acabó en el último partido
        if re.search(r"(despu[ée]s de|tras)\s+(?:\w+\s+){0,2}$", frase[:m.start()], re.I) and n in (_racha(S_.iloc[:-1], PRED[k]), _racha(SL.iloc[:-1], PRED[k])):
            continue
        al = "liga" if jorn else _alcance(frase, m)
        if al == "liga":
            if liga != n:
                _aviso(out, "error", "racha", frase, f"{t}: en Liga lleva {liga} {etiqueta}, no {n}.")
        elif al == "ambiguo" and n in (todo, liga):
            pass
        elif todo != n:
            if liga == n and al == "nada":
                ult = D.P[t].iloc[-1]
                _aviso(out, "error", "racha", frase, f"{t}: {n} {etiqueta} solo sale en Liga; con todas las competiciones son {todo} "
                       f"(último partido: {_partido(ult)}). Escribe «de Liga» o cuenta la {ult.comp}.")
            else:
                _aviso(out, "error", "racha", frase, f"{t}: lleva {todo} {etiqueta} con todas las competiciones y {liga} en Liga, no {n}.")


def r_ultimo(D: Datos, Q: Quien, par: str, frase: str, off: int, out: list, prev: str = ""):
    """«viene de perder 3-0 en Eibar»: el último partido es el último de cualquier competición."""
    for m in re.finditer(r"vienen? de (perder|caer|ganar|vencer|golear|empatar|encajar|imponerse|sumar|remontar)([^.;]*)", frase, re.I):
        t = Q.de(par, off + m.start())
        if not t or D.P[t].empty:
            continue
        ult, resto = D.P[t].iloc[-1], m.group(2)
        v = m.group(1).lower()
        esperado = {"perder": "P", "caer": "P", "ganar": "G", "vencer": "G", "golear": "G", "imponerse": "G", "remontar": "G", "empatar": "E"}.get(v)
        mal = bool(esperado and _res(ult) != esperado)
        sc = re.search(r"(\d)\s*[-–]\s*(\d)", resto)
        if sc and {int(sc.group(1)), int(sc.group(2))} != {int(ult.gf), int(ult.ga)}:
            mal = True
        if v == "encajar":
            g = re.search(_N + r"\s+gol", resto, re.I)
            if g and _num(g.group(1)) != int(ult.ga):
                mal = True
        if mal and ult.comp != "Liga" and re.search(COMPS.get(ult.comp, r"$^"), _plano(par)):
            ul = D.serie(t, True)
            ok_liga = not ul.empty and (not esperado or _res(ul.iloc[-1]) == esperado)
            if ok_liga:      # el párrafo ya habla de ese partido de Copa o Europa y la frase cuadra con el de Liga
                continue
        if mal:
            ul = D.serie(t, True)
            extra = f" Lo que dice la frase parece su último partido de Liga ({_partido(ul.iloc[-1])})." if ult.comp != "Liga" and not ul.empty else ""
            _aviso(out, "error", "resultado", frase, f"{t}: su último partido fue {_partido(ult)} ({_res(ult)}).{extra}")


def r_descanso(D: Datos, Q: Quien, par: str, frase: str, off: int, out: list, prev: str = ""):
    dl, dv = D.descanso(D.L), D.descanso(D.V)
    if dl is None or dv is None:
        return
    desc = {D.L: dl, D.V: dv}
    ref = f"descanso real: {D.L} {dl} días ({_partido(D.P[D.L].iloc[-1])}), {D.V} {dv} días ({_partido(D.P[D.V].iloc[-1])})"
    usados = []
    for m in re.finditer(_N + r"\s+d[íi]as\s+(m[áa]s|menos)(?:\s+de\s+descanso)?(?:\s+que\b)?", frase, re.I):
        t, n = Q.de(par, off + m.start()), _num(m.group(1))
        usados.append(m.span())
        if not t or n is None:
            continue
        dif = desc[t] - desc[Q.otro[t]]
        if (dif if _plano(m.group(2)) == "mas" else -dif) != n:
            _aviso(out, "error", "descanso", frase, f"{t} no descansa {n} días {m.group(2)} que el rival; {ref}.")
    for m in re.finditer(_N + r"\s+d[íi]as\s+(?:de descanso|sin (?:jugar|competir))", frase, re.I):
        if any(a <= m.start() < b for a, b in usados):
            continue
        t, n = Q.de(par, off + m.start()), _num(m.group(1))
        if t and n is not None and abs(desc[t] - n) >= 1:
            _aviso(out, "error", "descanso", frase, f"{t} llega con {desc[t]} días de descanso, no {n}; {ref}.")
    for m in re.finditer(r"(m[áa]s fresc[oa]s?|m[áa]s descansad[oa]s?|con m[áa]s descanso|menos descanso|menos fresc[oa]s?|m[áa]s cargad[oa]s?|m[áa]s cansad[oa]s?)", frase, re.I):
        t = Q.de(par, off + m.start())
        if not t:
            continue
        dif = desc[t] - desc[Q.otro[t]]
        mas = bool(re.match(r"m[áa]s fresc|m[áa]s descans|con m[áa]s descanso", m.group(1), re.I))
        if (mas and dif <= 0) or (not mas and dif >= 0):
            _aviso(out, "error", "descanso", frase, f"«{m.group(1)}» no cuadra para {t}; {ref}.")


_GEN = {"real", "club", "atletico", "sporting", "deportivo", "united", "racing", "union", "deportiva", "futbol", "ciudad"}


def r_calendario(D: Datos, Q: Quien, par: str, frase: str, off: int, out: list, prev: str = ""):
    """Un partido ya jugado (Copa, Europa) contado en presente o futuro, o uno por jugar con el día cambiado."""
    f = frase
    fp = _plano(f)
    ctx = _plano(prev) + " " + fp          # «La Copa del jueves. Los dos juegan esa noche…»
    ambos = bool(re.search(r"\blos dos\b|\bambos\b", fp))
    for t in (D.L, D.V):
        p = D.P[t]
        rec = p[(p.date > D.ko - pd.Timedelta(days=8)) & (p.comp != "Liga")]
        for x in rec.itertuples():
            dia = _plano(DIAS[x.date.dayofweek])
            comp_dicha = bool(re.search(COMPS.get(x.comp, r"$^"), ctx))
            dia_dicho = bool(re.search(r"\b" + dia + r"\b", ctx))
            if not (comp_dicha or (dia_dicho and re.search(r"\bentre semana\b|\bjuega|\bvisita|\brecibe", fp))):
                continue
            if not _FUT.search(f) or _PAS.search(f):
                continue
            quien = Q.de(par, off)
            ms = [e for _, e in Q.menciones(f)]
            if not (ambos or t in ms or (not ms and quien == t)):
                continue
            riv = [w for w in re.split(r"[^a-z]+", _plano(x.rival)) if len(w) >= 4 and w not in _GEN]
            es_este = any(re.search(r"\b" + w + r"\b", fp) for w in riv) or dia_dicho
            # ¿hay otro partido de esa competición por jugar pronto? entonces puede hablar de ese
            otro = [n for n in D.proximos(t) if n["comp"] == x.comp and D.ahora < n["fecha"] < D.ko + pd.Timedelta(days=12)]
            if otro and (not es_este or any(re.search(r"\b" + w + r"\b", fp) for n in otro
                                             for w in re.split(r"[^a-z]+", _plano(n["rival"])) if len(w) >= 4 and w not in _GEN)):
                continue
            _aviso(out, "error", "calendario", frase, f"{t} ya jugó ese partido: {_partido(x)} ({_res(x)}). Escríbelo en pasado, con el resultado y el descanso real.")
    # un partido por jugar: día de la semana o «N días después»
    for t in (D.L, D.V):
        for n in D.proximos(t):
            if not (D.ko < n["fecha"] < D.ko + pd.Timedelta(days=9)):
                continue
            toks = [w for w in re.split(r"[^a-z]+", _plano(n["rival"])) if len(w) >= 4 and w not in _GEN]
            if not toks or not any(re.search(r"\b" + w + r"\b", fp) for w in toks):
                continue
            dia = DIAS[n["fecha"].dayofweek]
            dichos = [d for d in DIAS if re.search(r"\b" + _plano(d) + r"\b", fp)]
            if dichos and dia not in dichos and re.search(r"\b(el|este|del)\s+(" + "|".join(_plano(d) for d in dichos) + r")\b", fp):
                _aviso(out, "error", "calendario", frase, f"{t} juega ante {n['rival']} el {dia} {n['fecha']:%d/%m} ({n['comp']}), no el {dichos[0]}.")
            m = re.search(_N + r"\s+d[íi]as\s+despu[ée]s", f, re.I)
            if m and _num(m.group(1)) is not None:
                real = int((n["fecha"].normalize() - D.ko.normalize()).days)
                if real != _num(m.group(1)):
                    _aviso(out, "error", "calendario", frase, f"{t} juega ante {n['rival']} el {dia} {n['fecha']:%d/%m}: {real} días después de este partido, no {_num(m.group(1))}.")


def r_clasificacion(D: Datos, Q: Quien, par: str, frase: str, off: int, out: list, prev: str = ""):
    te = D.tabla()
    if not te or D.ko <= D.ahora:      # con el partido empezado, la tabla ya no es la de antes del partido
        return
    Z = ZONAS.get(config.LIGA, ZONAS["1"])
    n = len(te)
    por = {v[0]: (t, v[1]) for t, v in te.items()}
    exacto = set()
    ordn = "|".join(sorted(ORD, key=len, reverse=True))
    pat = (r"\b(?:es|son|marcha|va|est[áa]|sigue|llega|llegan|se mantiene|duerme|, )\s*(?:el |la |como |en el |ya )?"
           r"(pen[úu]ltimo|antepen[úu]ltimo|colista|[úu]ltimo|" + ordn + r"|(\d{1,2})\.?\s?[ºª°])"
           r"(?=[\s,.;:)])")
    for m in re.finditer(pat, frase + " .", re.I):
        t = Q.de(par, off + m.start())
        if not t or t not in te:
            continue
        w = m.group(1).lower()
        if m.group(2):
            pos = int(m.group(2))
        else:
            pos = {"colista": n, "último": n, "ultimo": n, "penúltimo": n - 1, "penultimo": n - 1, "antepenúltimo": n - 2, "antepenultimo": n - 2}.get(w, ORD.get(w))
        if pos is None:
            continue
        exacto.add(t)
        if te[t][0] != pos:
            _aviso(out, "error", "clasificacion", frase, f"{t} es {te[t][0]}.º en la clasificación oficial ({te[t][1]} puntos en {te[t][2]} partidos), no {pos}.º.")
    for m in re.finditer(r"\ba\s+" + _N + r"\s+puntos?\s+(?:de |del |de la |de los |por encima de |por encima del |por debajo de |por debajo del )+(?:la |el |los |puestos de |zona de )*"
                         r"(salvaci[óo]n|permanencia|descenso|playoff|play-off|promoci[óo]n|liderato|l[íi]der|ascenso directo|europa|champions)", frase, re.I):
        t, k = Q.de(par, off + m.start()), _num(m.group(1))
        if not t or t not in te or k is None:
            continue
        exacto.add(t)
        pts, z = te[t][1], _plano(m.group(2))
        if z in ("salvacion", "permanencia") and Z["desc"] - 1 in por:
            real, ref = por[Z["desc"] - 1][1] - pts, f"{Z['desc'] - 1}.º {por[Z['desc'] - 1][0]} {por[Z['desc'] - 1][1]}"
        elif z == "descenso" and Z["desc"] in por:
            real, ref = abs(pts - por[Z["desc"]][1]), f"{Z['desc']}.º {por[Z['desc']][0]} {por[Z['desc']][1]}"
        elif z in ("playoff", "play-off", "promocion") and Z["playoff"] and Z["playoff"] in por:
            real, ref = abs(por[Z["playoff"]][1] - pts), f"{Z['playoff']}.º {por[Z['playoff']][0]} {por[Z['playoff']][1]}"
        elif z in ("liderato", "lider") and 1 in por:
            real, ref = por[1][1] - pts, f"1.º {por[1][0]} {por[1][1]}"
        elif z == "ascenso directo" and Z["directo"] and Z["directo"] in por:
            real, ref = abs(por[Z["directo"]][1] - pts), f"{Z['directo']}.º {por[Z['directo']][0]} {por[Z['directo']][1]}"
        elif z in ("europa", "champions") and Z.get(z) and Z[z] in por:
            real, ref = abs(por[Z[z]][1] - pts), f"{Z[z]}.º {por[Z[z]][0]} {por[Z[z]][1]}"
        else:
            continue
        if real != k:
            _aviso(out, "error", "clasificacion", frase, f"{t} ({pts} puntos) está a {real} de esa referencia ({ref}), no a {k}.")
    if exacto:
        antes = D.jornada_antes()
        # solo si juega antes alguien que pueda mover lo dicho: equipos a 3 puntos o menos de alguno de los dos
        mios = [te[t][1] for t in exacto if t in te]
        cerca = [a for a in antes if any(e in te and any(abs(te[e][1] - p_) <= 3 for p_ in mios) for e in a.split("-"))]
        if cerca:
            _aviso(out, "comprobar", "clasificacion", frase, f"Puesto o distancia exactos, y antes de este partido juegan equipos que están a tres puntos o menos "
                   f"({', '.join(cerca[:6])}{'…' if len(cerca) > 6 else ''}): puede caducar. Mejor «en puestos de…», «en la pelea por…» y los puntos.")


def _jugadores(D: Datos) -> dict:
    """Jugador (nombre del dossier) → (equipo, datos por 90') de «Jugadores clave»."""
    dj = (D.dossier()[0].get("jugadores_clave") or {})
    out = {}
    for t, k in dj.items():
        for grupo in k.values():
            for x in grupo:
                out.setdefault(x["jugador"], (t, x))
    return out


def _nombra(frase_plana: str, jugador: str) -> bool:
    toks = [w for w in re.split(r"[^a-z]+", _plano(jugador)) if len(w) >= 4]
    return bool(toks) and re.search(r"\b" + toks[-1] + r"\b", frase_plana) is not None


def _es_nombre_de_otro(frase: str, jugador: str) -> bool:
    """El apellido del registrado es aquí el nombre de pila de otro: «Martí Vilà» (Andorra) no es Jacobo Martí (Córdoba)."""
    suyo = set(re.split(r"[^a-z]+", _plano(jugador)))
    toks = [w for w in re.split(r"[^a-z]+", _plano(jugador)) if len(w) >= 4]
    if not toks:
        return False
    pal = re.findall(r"[^\W\d_]+", frase)
    veces = [i for i, w in enumerate(pal) if _plano(w) == toks[-1]]
    otro = [i for i in veces if i + 1 < len(pal) and pal[i + 1][:1].isupper() and _plano(pal[i + 1]) not in suyo
            and re.search(re.escape(pal[i]) + r" " + re.escape(pal[i + 1]), frase) and not (i and _plano(pal[i - 1]) in suyo)]
    return bool(veces) and len(otro) == len(veces)


def _r90(x: dict, k: str) -> float:
    """La cifra por 90 minutos de verdad (la que se escribe); si el dossier es viejo, la del modelo."""
    return (x.get("real90") or x).get(k, x.get(k, 0)) or 0


def r_jugadores(D: Datos, Q: Quien, par: str, frase: str, off: int, out: list, prev: str = ""):
    fp = _plano(frase)
    J = _jugadores(D)
    nombrados = [(j, v) for j, v in J.items() if _nombra(fp, j)]
    if nombrados and re.search(r"\bpor partido\b|\bcada partido\b|\bpor encuentro\b", fp) and not re.search(r"por (cada )?90|noventa", fp):
        _aviso(out, "error", "por90", frase, "Las cifras de jugadores del dossier son por 90 minutos jugados, no por partido: "
               + "; ".join(f"{j}: {_r90(v[1], 'totalShots'):.1f} tiros/90, {_r90(v[1], 'foulsSuffered'):.1f} faltas recibidas/90" for j, v in nombrados[:3]) + ".")
    if nombrados and re.search(r"\bel que mas (remata|tira|dispara|chuta)\b", fp):
        dos = bool(re.search(r"de los dos|del partido", fp))
        for j, (t, x) in nombrados:
            riv = [(k, y) for k, (tt, y) in J.items() if (dos or tt == t) and k != j and _r90(y, "totalShots") > _r90(x, "totalShots") + 0.05]
            if riv:
                k, y = max(riv, key=lambda a: _r90(a[1], "totalShots"))
                _aviso(out, "error", "superlativo", frase, f"{j} ({_r90(x, 'totalShots'):.1f} tiros/90) no es el que más remata: {k} tira {_r90(y, 'totalShots'):.1f} por 90 minutos.")
                break


def _guion(D: Datos) -> dict:
    """Del dossier: por equipo que marca primero, «gana N de cada 10» y % de empate o remontada del rival; y si el
    primer gol «suele llegar pronto» o «puede tardar»."""
    md = D.dossier()[1]
    g = {"primero": {}, "gol": None}
    for ln in md.splitlines():
        m = re.match(r"- Marca primero (.+?) \((\d+) %\):\s*(.*)", ln)
        if m:
            txt = m.group(3)
            quien = next((t for t in (D.L, D.V) if re.search("|".join(alias(t)), m.group(1))), None)
            gana = re.search(r"gana (\d+) de cada 10", txt)
            rem = re.search(r"empata o remonta[^.(]*?(\d+) %", txt) or re.search(r"\((\d+) %\)", txt)
            g["primero"][quien] = {"gana": int(gana.group(1)) if gana else None, "remonta": int(rem.group(1)) if rem else None,
                                   "favorito": "sería favorito" in txt, "hecho": "Ni así está hecho" in txt}
        if "primer gol suele llegar pronto" in ln:
            g["gol"] = "pronto"
        elif "primer gol puede tardar" in ln:
            g["gol"] = "tarde"
    return g


def r_guion(D: Datos, Q: Quien, par: str, frase: str, off: int, out: list, prev: str = ""):
    G = _guion(D)
    fp = _plano(frase)
    if G["gol"]:
        pronto = re.search(r"primer gol (suele llegar|llegara|llega|caera|suele caer)[^.]*(pronto|antes de la media hora|antes del minuto 30|temprano)", fp)
        tarde = re.search(r"primer gol (puede tardar|tardara|puede hacerse esperar|se hara esperar|puede no llegar hasta)", fp)
        if pronto and G["gol"] == "tarde":
            _aviso(out, "error", "guion", frase, "El dossier dice lo contrario: «El primer gol puede tardar» (mira el porcentaje en el Guion).")
        if tarde and G["gol"] == "pronto":
            _aviso(out, "error", "guion", frase, "El dossier dice lo contrario: «El primer gol suele llegar pronto» (mira el porcentaje en el Guion).")
    # «si marca primero X, gana seis de cada diez»
    mp = re.search(r"marca primero|se adelanta|golpea primero|con el gol a favor|si marca antes", fp)
    for m in re.finditer(r"gana(?:r[íi]a)?\s+" + _N + r"\s+de cada\s+(?:diez|10)", frase, re.I):
        t = Q.de(par, off + m.start())
        d = G["primero"].get(t) or {}
        if mp and d.get("gana") is not None and _num(m.group(1)) != d["gana"]:
            _aviso(out, "error", "guion", frase, f"El dossier dice que, si marca primero, {t} gana {d['gana']} de cada 10, no {_num(m.group(1))}.")
    m = re.search(r"empata o remonta\s+(?:en\s+)?(m[áa]s de|casi|cerca de|en torno a)?\s*(un tercio|la mitad|una de cada tres|el\s+(\d+)\s*%)", frase, re.I)
    if m:
        # el que empata o remonta es el rival del que marca primero: el dato está en la línea del que marca
        t = Q.de(par, off + m.start())
        d = G["primero"].get(Q.otro.get(t)) or {}
        pct = d.get("remonta")
        if pct is not None:
            mod, cant = (m.group(1) or "").lower(), m.group(2).lower()
            base = 50 if "mitad" in cant else (int(m.group(3)) if m.group(3) else 33.3)
            ok = (pct > base + 1.5) if mod.startswith("m") else ((base - 8 <= pct <= base + 2) if mod in ("casi", "cerca de", "en torno a") else abs(pct - base) <= 3)
            if not ok:
                _aviso(out, "error", "guion", frase, f"El dossier da un {pct} % de empate o remontada de {t}: «{m.group(0)}» no cuadra.")
    m = re.search(r"ni asi seria favorit", fp)
    if m and mp:
        ms = [e for _, e in Q.menciones(frase)]
        t = ms[0] if ms else Q.de(par, off)
        d = G["primero"].get(t) or {}
        if d and not d.get("favorito"):
            _aviso(out, "error", "guion", frase, f"El dossier no dice que {t} deje de ser favorito si marca primero"
                   + (f" (gana {d['gana']} de cada 10)" if d.get("gana") else ": dice «ni así está hecho», que es otra cosa") + ".")


def r_bajas(D: Datos, Q: Quien, par: str, frase: str, off: int, out: list, prev: str = ""):
    fp = _plano(frase)
    duda = re.search(r"\b(es duda|son duda|seran duda|sera duda|duda hasta|en duda|si no llega|si llega a tiempo|pendiente de|arrastra molestias|esta entre algodones)\b", fp)
    cond = re.search(r"\b(es duda|son duda|sera duda|duda hasta|en duda|si no llega|si llega|si juega|pendiente de|podria (jugar|volver|llegar)|apunta a|"
                     r"esta disponible|estan disponibles|ya esta disponible|vuelve|vuelven|regresa|regresan|recuperado|sera titular|"
                     r"si \w+ (reserva|dosifica|rota|da descanso)|molestias)\b", fp)
    dicho = False
    for t in (D.L, D.V):
        for j in D.bajas_sin_fuente(t):
            if _nombra(fp, j):
                _aviso(out, "error", "baja", frase, f"{j} está registrado como baja de {t} sin fuente: no se cita hasta confirmarla. Busca la noticia "
                       "o la lista de convocados (`prensa`, `articulo`, `convocatoria`) y regístrala con `bajas add … --fuente`; si no se confirma, quítala del registro y del texto.")
        for j in D.bajas(t):
            if _nombra(fp, j) and cond and not _es_nombre_de_otro(frase, j):
                _aviso(out, "error", "baja", frase, f"{j} está registrado como baja de {t}: no puede ser duda, disponible ni ir en condicional. Escríbelo como baja (o quítalo del registro si ha entrado en la lista).")
                dicho = True
    if duda and not dicho:
        _aviso(out, "comprobar", "baja", frase, "«Duda» o molestias: comprueba la lista de convocados del club o la rueda de prensa del entrenador "
               "(`convocatoria`, `prensa`, `articulo`). Si está en la lista, no es duda; si no está, es baja y se registra con su fuente.")
    if re.search(r"\b(sigue lesionado|sigue de baja|continua lesionado|sigue en la enfermeria|siguen lesionados|siguen de baja)\b", fp):
        _aviso(out, "comprobar", "baja", frase, "«Sigue lesionado»: una baja antigua puede haber vuelto. Comprueba que no esté en la última convocatoria y que su baja tenga fuente reciente.")


def r_sanciones(D: Datos, Q: Quien, par: str, frase: str, off: int, out: list, prev: str = ""):
    """Sanción dada como hecho. La del dossier sale de contar las tarjetas de ESPN y no es la oficial: el 5/12/2026 dimos
    por sancionado a Lachhab (Oviedo, «quinta amarilla») y estuvo en el banquillo."""
    fp = _plano(frase)
    if not re.search(r"\b(sancionad[oa]s?|por sancion|cumplen? (ciclo|sancion|un partido)|quinta amarilla|"
                     r"acumulacion de (amarillas|tarjetas)|ciclo de amarillas)\b", fp):
        return
    try:
        from . import bajas
        confirmadas = [b["jugador"] for b in bajas.load() if b.get("fuente") and b.get("equipo") in (D.L, D.V)]
    except Exception:
        confirmadas = []
    calc = [x.get("jugador", "") for v in (D.dossier()[0].get("sanciones") or {}).values() for x in v.get("sancionados", [])]
    dicho = False
    for j in calc:
        if _nombra(fp, j) and not any(_nombra(_plano(j), c) or _nombra(_plano(c), j) for c in confirmadas):
            _aviso(out, "error", "sancion", frase, f"La sanción de {j} sale de contar tarjetas en el dossier, no de una fuente: puede estar "
                   "recurrida o mal contada. Confírmala con la prensa o la lista de convocados y regístrala con `bajas add … --fuente`; "
                   "si no hay fuente, escribe que está apercibido o pendiente de confirmación, o quita la frase.")
            dicho = True
    if not dicho and not any(_nombra(fp, c) for c in confirmadas):
        _aviso(out, "comprobar", "sancion", frase, "Sanción dada como hecho: comprueba en la prensa o en la lista de convocados que es oficial "
               "y para este partido (las de Copa no cuentan en Liga, y al revés).")


def r_superlativos(D: Datos, Q: Quien, par: str, frase: str, off: int, out: list, prev: str = ""):
    fp = _plano(frase)
    m = re.search(r"\b(como pocos\b|el que (mas|menos) \w+ de (la liga|la categoria|primera|segunda|los dos)|"
                  r"el (mejor|peor) \w+ de (la liga|la categoria|primera|segunda)|de los (equipos )?que (mas|menos) \w+ de (la liga|la categoria))", fp)
    if m and not re.search(r"\d", frase):
        _aviso(out, "comprobar", "superlativo", frase, f"«{m.group(0)}»: un superlativo sin cifra. Pon el dato del dossier que lo sostiene (y su puesto en la liga) o rebájalo.")
    if re.search(r"\b(repetir[ií]a|se parecer[áa] a|ser[íi]a la repetici[óo]n de|como (?:pas[óo] )?(?:en|ante|contra) )", frase, re.I) and re.search(r"\d-\d|\ben [A-ZÁÉÍÓÚ]", frase):
        _aviso(out, "comprobar", "comparacion", frase, "Compara con un partido concreto: comprueba en los hechos (posesión, tiros, a puerta) que aquel partido fue como dices.")


_PCT = re.compile(r"\b\d{1,3}(?:[.,]\d+)?\s*(?:%|por ciento)", re.I)
_MERCADO = re.compile(
    r"\b(gan(?:ar|a|ara|aria|e|en)|victoria|favorit[oa]s?|empat(?:e|ar|a|ara)|ambos marcan|los dos marcan|marcan los dos|marcan ambos|"
    r"mas de \d+(?:[.,]\d+)? goles|menos de \d+(?:[.,]\d+)? goles|\d+ goles o mas|\d+ o mas goles|goles? o mas|tres goles)\b")


def avisos_porcentajes(texto: str) -> list[dict]:
    """Avisos de un texto (previa o crónica) que escribe un porcentaje del 1 X 2, de «ambos marcan» o de más o menos goles.
    Regla del 14/12/2026: en las previas y crónicas se dice con palabras («gran favorito», «partido abierto»); las cifras van
    solo en las cajas, que se recalculan con los datos."""
    out: list[dict] = []
    for _, f in frases(texto):
        fp = _plano(f)
        for m in _PCT.finditer(fp):
            ctx = fp[max(0, m.start() - 70):m.end() + 70]
            if _MERCADO.search(ctx):
                _aviso(out, "comprobar", "porcentajes", f,
                       f"Escribe «{m.group(0).strip()}» de un resultado, de ambos marcan o de goles: se dice con palabras "
                       "(«gran favorito», «partido abierto», «algo más de dos goles»); las cifras van solo en las cajas.")
                break
    return out


def r_porcentajes(D: Datos, Q: Quien, par: str, frase: str, off: int, out: list, prev: str = ""):
    out.extend(avisos_porcentajes(frase))


REGLAS = [r_porcentajes, r_rachas, r_ultimo, r_descanso, r_calendario, r_clasificacion, r_jugadores, r_guion, r_bajas, r_sanciones, r_superlativos]


def comprobar(match_id: str, doc: dict, ahora: pd.Timestamp | None = None) -> list[dict]:
    """Avisos del texto de la previa y de sus tesis: [{nivel, regla, frase, aviso}]."""
    D = Datos(match_id, ahora)
    Q = Quien(D.L, D.V)
    out: list[dict] = []
    md = doc.get("previa", "")
    pars = [p for p in _texto(md).split("\n") if p.strip()]
    pars += [f"Tesis: {t.get('texto', '')}" for t in doc.get("tesis", []) if t.get("texto")]
    for par in pars:
        par = par.strip()
        pos, prev = 0, ""
        for f in re.split(r"(?<=[.!?…])\s+(?=[A-ZÁÉÍÓÚÑ¿¡«\"“(])", par):
            off = par.find(f, pos)
            pos = off + len(f)
            for regla in REGLAS:
                try:
                    regla(D, Q, par, f, max(off, 0), out, prev)
                except Exception as ex:   # una regla rota no tumba el resto
                    out.append({"nivel": "interno", "regla": regla.__name__, "frase": f, "aviso": f"(la regla falló: {ex})"})
            prev = f
    # sin repetidos
    vistos, limpio = set(), []
    for a in out:
        k = (a["regla"], a["frase"], a["aviso"])
        if k not in vistos:
            vistos.add(k)
            limpio.append(a)
    return limpio


def markdown(avisos: list[dict]) -> list[str]:
    err = [a for a in avisos if a["nivel"] == "error"]
    com = [a for a in avisos if a["nivel"] == "comprobar"]
    if not err and not com:
        return ["El comprobador automático no encuentra nada (no sustituye a la revisión: solo mira rachas, descanso, "
                "calendario, clasificación, último resultado, cifras por 90' y frases del guion)."]
    out = []
    if err:
        out.append(f"**{len(err)} con el dato en contra** (corrígelo antes de pedir revisión):")
        out += [f"- [{a['regla']}] «{a['frase'][:160]}» → {a['aviso']}" for a in err]
    if com:
        out.append(f"**{len(com)} para comprobar con la fuente:**")
        out += [f"- [{a['regla']}] «{a['frase'][:160]}» → {a['aviso']}" for a in com]
    return out
