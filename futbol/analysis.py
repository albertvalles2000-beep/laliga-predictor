"""Conocimiento de fútbol a partir de datos de jugadores y estilo (sin mirar el futuro).

`Analyzer` recorre los partidos en orden cronológico. Para cada uno calcula, con lo sabido ANTES:
  - Perfil de cada jugador (por 90 minutos, con contracción hacia la media de su posición):
    faltas cometidas y recibidas, amarillas, tiros, tiros a puerta, goles, asistencias; banda.
  - Estilo de cada equipo (media exponencial de sus últimos partidos): posesión, pases,
    precisión, centros, juego directo, entradas, despejes, faltas... y lo que concede al rival.
  - Lectura del once: fuerza ofensiva frente a la habitual, rotaciones, titulares habituales
    ausentes, defensa de 5, cambio de sistema, faltas/tarjetas que suman sus titulares.
  - Duelos por banda: atacantes de una banda (faltas que provocan) contra los defensores de la
    banda opuesta del rival (faltas y tarjetas que cometen).
Para los partidos futuros usa el once confirmado (ESPN) o, si aún no hay, el once probable.
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np
import pandas as pd

RATES = ["foulsCommitted", "foulsSuffered", "yellowCards", "totalShots", "shotsOnTarget", "totalGoals",
         "goalAssists"]
STYLE = ["possessionPct", "totalPasses", "pass_acc", "totalCrosses", "long_share", "totalTackles",
         "totalClearance", "interceptions", "foulsCommitted", "wonCorners", "totalShots", "offsides"]
GENERIC_POS = {"", "G", "D", "M", "F", "SUB"}
PRIOR_MIN = 450.0         # minutos de "prior" hacia la media de la posición (5 partidos)
DECAY = 0.985             # por partido del jugador: lo reciente pesa más
STYLE_ALPHA = 0.18        # media exponencial del estilo (~ últimos 10 partidos)


def group(pos) -> str:
    a = (pos or "").upper() if isinstance(pos, str) else ""
    if a == "G":
        return "POR"
    if a.startswith(("CD", "SW")) or a in ("LB", "RB", "D", "LWB", "RWB"):
        return "DEF"
    if a in ("AM-L", "AM-R", "LW", "RW", "LF", "RF", "RCF", "LCF") or a.startswith(("F", "CF", "ST")):
        return "DEL"
    return "MED"


# Banda solo para quien juega abierto: laterales/carrileros, interiores abiertos (LM/RM) y extremos.
# Los centrales (CD-L/CD-R), los interiores por dentro (CM-L/CM-R) y la pareja de delanteros de un
# 4-4-2 (CF-L/CF-R) juegan por dentro y no cuentan para los duelos de banda.
WIDE_L = {"LB", "LWB", "LM", "AM-L", "LW", "LF"}
WIDE_R = {"RB", "RWB", "RM", "AM-R", "RW", "RF"}


def side(pos) -> str:
    a = (pos or "").upper() if isinstance(pos, str) else ""
    if a in WIDE_L:
        return "L"
    if a in WIDE_R:
        return "R"
    return "C"


class Analyzer:
    def __init__(self):
        self.acc = defaultdict(lambda: defaultdict(float))
        self.mins = defaultdict(float)
        self.pos = {}
        self.name = {}
        self.team_of = {}
        self.pos_tot = defaultdict(lambda: defaultdict(float))
        self.pos_min = defaultdict(float)
        self.starts = defaultdict(lambda: defaultdict(float))   # equipo -> jugador -> titularidades ponderadas
        self.style_for = defaultdict(dict)
        self.style_against = defaultdict(dict)
        self.last_xi = {}
        self.attack_usual = defaultdict(float)
        self.formations = defaultdict(list)
        self.start_min = defaultdict(lambda: [0.0, 0.0])   # jugador -> [minutos como titular, titularidades]

    # ------------------------------------------------------------------ perfiles
    def per90(self, pid, stat: str) -> float:
        g = group(self.pos.get(pid))
        prior90 = (self.pos_tot[g][stat] / self.pos_min[g] * 90) if self.pos_min[g] > 0 else 0.0
        m = self.mins.get(pid, 0.0)
        return (self.acc[pid][stat] * 90 + prior90 * PRIOR_MIN) / (m + PRIOR_MIN)

    def profile(self, pid) -> dict:
        return {"jugador": self.name.get(pid, pid), "pos": self.pos.get(pid), "grupo": group(self.pos.get(pid)),
                "banda": side(self.pos.get(pid)), "minutos_ponderados": round(self.mins.get(pid, 0.0)),
                **{s: round(self.per90(pid, s), 3) for s in RATES}}

    def probable_xi(self, team: str, exclude: set | None = None) -> list:
        """Once probable: los 11 con más titularidades recientes (ponderadas), sin las bajas conocidas."""
        st = self.starts[team]
        ex = {x.lower() for x in (exclude or set())}
        cand = [k for k in sorted(st, key=lambda k: -st[k]) if self.name.get(k, str(k)).lower() not in ex]
        return cand[:11]

    # ------------------------------------------------------------------ variables
    def features(self, home: str, away: str, xi: dict, formation: dict) -> dict:
        """xi = {'home': [(pid, pos), ...], 'away': [...]}; formation = {'home': '4-3-3', ...}"""
        row = {}
        for sd, team in (("home", home), ("away", away)):
            p = "h" if sd == "home" else "a"
            ids = [i for i, _ in xi.get(sd, [])]
            if len(ids) >= 10:
                att = sum(self.per90(i, "totalGoals") + 0.7 * self.per90(i, "goalAssists") for i in ids)
                row[f"{p}_xi_attack"] = att
                row[f"{p}_xi_attack_vs_usual"] = att - self.attack_usual[team] if self.attack_usual[team] else np.nan
                row[f"{p}_xi_shots"] = sum(self.per90(i, "totalShots") for i in ids)
                row[f"{p}_xi_fouls_comm"] = sum(self.per90(i, "foulsCommitted") for i in ids)
                row[f"{p}_xi_fouls_drawn"] = sum(self.per90(i, "foulsSuffered") for i in ids)
                row[f"{p}_xi_cards"] = sum(self.per90(i, "yellowCards") for i in ids)
                prev = self.last_xi.get(team)
                row[f"{p}_rotations"] = float(len(set(ids) - prev)) if prev else np.nan
                top = self.probable_xi(team)
                row[f"{p}_regulars_out"] = float(len(set(top) - set(ids))) if len(top) == 11 else np.nan
            fm = formation.get(sd)
            if isinstance(fm, str) and fm:
                row[f"{p}_back5"] = float(fm.startswith("5") or fm.startswith("3"))
                hist = self.formations[team][-8:]
                row[f"{p}_formation_change"] = float(bool(hist) and fm != max(set(hist), key=hist.count))
            for s in STYLE:
                row[f"{p}_sty_{s}"] = self.style_for[team].get(s, np.nan)
                row[f"{p}_con_{s}"] = self.style_against[team].get(s, np.nan)
        for p, q in (("h", "a"), ("a", "h")):
            vals = [row.get(f"{p}_sty_possessionPct", np.nan), 100 - row.get(f"{q}_sty_possessionPct", np.nan)]
            row[f"x_{p}_poss_exp"] = np.nanmean(vals) if any(v == v for v in vals) else np.nan
            vals = [row.get(f"{p}_sty_totalCrosses", np.nan), row.get(f"{q}_con_totalCrosses", np.nan)]
            row[f"x_{p}_cross_exp"] = np.nanmean(vals) if any(v == v for v in vals) else np.nan
        for att_sd, def_sd, p in (("home", "away", "h"), ("away", "home", "a")):
            A, D = xi.get(att_sd, []), xi.get(def_sd, [])
            if len(A) < 10 or len(D) < 10:
                continue
            duel_f = duel_c = star = 0.0
            for s_att, s_def in (("L", "R"), ("R", "L")):
                atk = [i for i, ps_ in A if side(ps_) == s_att and group(ps_) in ("DEL", "MED")]
                dfn = [i for i, ps_ in D if side(ps_) == s_def and group(ps_) in ("DEF", "MED")]
                drawn = sum(self.per90(i, "foulsSuffered") for i in atk)
                duel_f += drawn * sum(self.per90(i, "foulsCommitted") for i in dfn)
                duel_c += drawn * sum(self.per90(i, "yellowCards") for i in dfn)
                star = max([star] + [self.per90(i, "foulsSuffered") for i in atk])
            row[f"x_{p}_duel_fouls"] = duel_f
            row[f"x_{p}_duel_cards"] = duel_c
            row[f"x_{p}_top_dribbler"] = star
        return row

    def exp_minutes(self, pid) -> float:
        sm = self.start_min.get(pid)
        return float(sm[0] / sm[1]) if sm and sm[1] > 0.5 else 78.0

    def player_rows(self, match_id: str, xi: dict) -> list[dict]:
        """Variables por titular (antes del partido) para los mercados de jugador."""
        out = []
        for sd, opp in (("home", "away"), ("away", "home")):
            opp_xi = xi.get(opp, [])
            opp_drawn = {s_: sum(self.per90(i, "foulsSuffered") for i, ps_ in opp_xi
                                 if side(ps_) == s_ and group(ps_) in ("DEL", "MED")) for s_ in ("L", "R")}
            opp_comm = {s_: sum(self.per90(i, "foulsCommitted") for i, ps_ in opp_xi
                                if side(ps_) == s_ and group(ps_) in ("DEF", "MED")) for s_ in ("L", "R")}
            opp_total_comm = sum(self.per90(i, "foulsCommitted") for i, _ in opp_xi)
            for pid, pos in xi.get(sd, []):
                sdp = side(pos)
                facing = {"L": "R", "R": "L"}.get(sdp)
                out.append({"match_id": match_id, "player_id": pid, "jugador": self.name.get(pid, pid), "side": sd,
                            "grupo": group(pos), "banda": sdp, "exp_min": self.exp_minutes(pid),
                            "min_hist": self.mins.get(pid, 0.0),
                            **{f"p_{k}": self.per90(pid, k) for k in RATES},
                            "opp_drawn_facing": opp_drawn.get(facing, 0.0) if facing else 0.0,
                            "opp_comm_facing": opp_comm.get(facing, 0.0) if facing else 0.0,
                            "opp_total_comm": opp_total_comm})
        return out

    def duels(self, xi: dict) -> list[dict]:
        """Detalle legible de los duelos por banda (para el analista y el panel)."""
        out = []
        for att_sd, def_sd in (("home", "away"), ("away", "home")):
            for s_att, s_def in (("L", "R"), ("R", "L")):
                atk = [i for i, ps_ in xi.get(att_sd, []) if side(ps_) == s_att and group(ps_) in ("DEL", "MED")]
                dfn = [i for i, ps_ in xi.get(def_sd, []) if side(ps_) == s_def and group(ps_) in ("DEF", "MED")]
                if atk and dfn:
                    out.append({"atacan": att_sd, "banda_ataque": s_att,
                                "atacantes": [self.profile(i) for i in atk],
                                "defensores": [self.profile(i) for i in dfn],
                                "intensidad_faltas": round(sum(self.per90(i, "foulsSuffered") for i in atk) *
                                                           sum(self.per90(i, "foulsCommitted") for i in dfn), 3),
                                "riesgo_tarjeta": round(sum(self.per90(i, "foulsSuffered") for i in atk) *
                                                        sum(self.per90(i, "yellowCards") for i in dfn), 3)})
        return sorted(out, key=lambda d: -d["riesgo_tarjeta"])

    # ------------------------------------------------------------------ actualización
    def update(self, home: str, away: str, pm: pd.DataFrame, tbm: pd.DataFrame | None):
        for r in pm.itertuples():
            pid = r.player_id
            self.name[pid] = r.player
            mins = r.minutes if r.minutes == r.minutes else 0.0
            if mins <= 0:
                continue
            g = group(r.pos if r.starter else self.pos.get(pid, r.pos))
            for s in RATES:
                v = getattr(r, s)
                v = 0.0 if v != v else float(v)
                self.acc[pid][s] = self.acc[pid][s] * DECAY + v
                self.pos_tot[g][s] += v
            self.mins[pid] = self.mins[pid] * DECAY + mins
            self.pos_min[g] += mins
            if r.starter and isinstance(r.pos, str) and r.pos != "SUB":
                self.pos[pid] = r.pos
            if r.starter:
                sm = self.start_min[pid]
                sm[0], sm[1] = sm[0] * 0.95 + mins, sm[1] * 0.95 + 1
            self.team_of[pid] = r.team
        for sd, team, opp_sd in (("home", home, "away"), ("away", away, "home")):
            ids = list(pm[(pm.side == sd) & pm.starter].player_id)
            if len(ids) >= 10:
                self.last_xi[team] = set(ids)
                for k in list(self.starts[team]):
                    self.starts[team][k] *= 0.85
                for i in ids:
                    self.starts[team][i] += 1
                att = sum(self.per90(i, "totalGoals") + 0.7 * self.per90(i, "goalAssists") for i in ids)
                self.attack_usual[team] = att if not self.attack_usual[team] else 0.8 * self.attack_usual[team] + 0.2 * att
            if tbm is not None and sd in tbm.index and opp_sd in tbm.index:
                own, opp = tbm.loc[sd], tbm.loc[opp_sd]
                for s in STYLE:
                    for store, src in ((self.style_for, own), (self.style_against, opp)):
                        v = src.get(s, np.nan)
                        if v == v:
                            old = store[team].get(s)
                            store[team][s] = v if old is None else (1 - STYLE_ALPHA) * old + STYLE_ALPHA * v
                fm = own.get("formation")
                if isinstance(fm, str) and fm:
                    self.formations[team].append(fm)


def prepare(ps: pd.DataFrame, tb: pd.DataFrame):
    ps = ps.copy()
    ps["player_id"] = ps.player_id.fillna(ps.player).astype(str)
    ps["starter"] = ps.starter.astype(bool)
    tb = tb.copy()
    tb["pass_acc"] = tb.accuratePasses / tb.totalPasses
    tb["long_share"] = tb.totalLongBalls / tb.totalPasses
    return ps, tb


def build(ps: pd.DataFrame, tb: pd.DataFrame, matches: pd.DataFrame, lineups: dict | None = None,
          player_rows: bool = False, out_players: dict | None = None):
    """Variables por partido para todo el histórico con datos de jugadores y para los partidos
    pendientes (con `lineups` = {match_id: {'home': [(pid,pos)], 'away': [...], 'formation': {...}}}
    o, si no, el once probable). Devuelve (DataFrame de variables, Analyzer con el estado actual)."""
    ps, tb = prepare(ps, tb)
    P = {k: g for k, g in ps.groupby("match_id")}
    TB = {k: g.set_index("side") for k, g in tb.groupby("match_id")}
    an = Analyzer()
    rows, PR = [], []
    first = matches[matches.match_id.isin(set(ps.match_id))].date.min()
    m = matches[(matches.date >= first)].sort_values(["date", "match_id"])
    pending = []
    for d, day in m.groupby("date", sort=True):
        for r in day.itertuples():
            pm = P.get(r.match_id)
            if pm is None:
                if not r.played:
                    pending.append(r)
                continue
            xi = {sd: list(zip(pm[(pm.side == sd) & pm.starter].player_id, pm[(pm.side == sd) & pm.starter].pos))
                  for sd in ("home", "away")}
            tbm = TB.get(r.match_id)
            fm = {sd: (tbm.loc[sd, "formation"] if tbm is not None and sd in tbm.index else None) for sd in ("home", "away")}
            rows.append({"match_id": r.match_id, **an.features(r.home, r.away, xi, fm)})
            if player_rows:
                pr = pd.DataFrame(an.player_rows(r.match_id, xi))
                real = pm[pm.starter][["player_id", "minutes", "yellowCards", "redCards", "totalGoals", "shotsOnTarget",
                                        "totalShots", "foulsCommitted", "foulsSuffered"]]
                PR.append(pr.merge(real, on="player_id", how="left"))
        for r in day.itertuples():
            pm = P.get(r.match_id)
            if pm is not None:
                an.update(r.home, r.away, pm, TB.get(r.match_id))
    # partidos pendientes: once confirmado o probable
    for r in pending:
        lu = (lineups or {}).get(r.match_id)
        if lu:
            # antes del partido ESPN publica posiciones genéricas (G/D/M/F): se usa la habitual del jugador
            fix = lambda lst: [(i, an.pos.get(i, p) if (p or "").upper() in GENERIC_POS else p) for i, p in lst]
            xi = {"home": fix(lu["home"]), "away": fix(lu["away"])}
            lu["home"], lu["away"] = xi["home"], xi["away"]
            fm = lu.get("formation", {})
        else:
            xi = {sd: [(i, an.pos.get(i)) for i in an.probable_xi(t, (out_players or {}).get(t))]
                  for sd, t in (("home", r.home), ("away", r.away))}
            fm = {sd: (max(set(an.formations[t][-8:]), key=an.formations[t][-8:].count) if an.formations[t] else None)
                  for sd, t in (("home", r.home), ("away", r.away))}
        rows.append({"match_id": r.match_id, **an.features(r.home, r.away, xi, fm)})
        if player_rows:
            PR.append(pd.DataFrame(an.player_rows(r.match_id, xi)))
    if player_rows:
        return pd.DataFrame(rows), an, (pd.concat(PR, ignore_index=True) if PR else pd.DataFrame())
    return pd.DataFrame(rows), an
