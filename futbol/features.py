"""Ingeniería de variables pre-partido.

Recorre los partidos en orden cronológico. Para cada fecha, PRIMERO calcula las
variables de todos los partidos de ese día con la información disponible hasta el
día anterior, y DESPUÉS actualiza el estado con los resultados. Así no hay fuga de
información del futuro (excepto el calendario, que se conoce de antemano y se usa a
propósito: descanso, próximo rival, congestión).
"""
from __future__ import annotations

import bisect
import math
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import config


@dataclass
class Game:
    date: pd.Timestamp
    venue: str           # 'H' | 'A'
    gf: float
    ga: float
    sf: float
    sa: float
    sotf: float
    sota: float
    cf: float            # córners a favor
    ca: float
    cards: float         # tarjetas propias (amarilla=1, roja=2)
    fouls: float
    pts: int
    opp_elo: float
    xgf: float = float("nan")   # goles esperados (football-data los publica desde 2026-27)
    xga: float = float("nan")


@dataclass
class SeasonTable:
    pts: dict = field(default_factory=lambda: defaultdict(int))
    gp: dict = field(default_factory=lambda: defaultdict(int))
    gd: dict = field(default_factory=lambda: defaultdict(int))
    gf: dict = field(default_factory=lambda: defaultdict(int))

    def position(self, team: str, teams: list[str]) -> float:
        if self.gp[team] == 0:
            return np.nan
        ranking = sorted(teams, key=lambda t: (-self.pts[t], -self.gd[t], -self.gf[t]))
        return float(ranking.index(team) + 1)


def _mean(vals) -> float:
    vals = [v for v in vals if v is not None and not (isinstance(v, float) and math.isnan(v))]
    return float(np.mean(vals)) if vals else np.nan


def _ewm(vals, alpha=0.15) -> float:
    acc, w = None, 0.0
    for v in vals:
        if v is None or (isinstance(v, float) and math.isnan(v)):
            continue
        acc = v if acc is None else alpha * v + (1 - alpha) * acc
        w += 1
    return float(acc) if acc is not None else np.nan


def _nz(x):
    return np.nan if x is None or pd.isna(x) else float(x)


class FeatureBuilder:
    def __init__(self):
        self.elo: dict[str, float] = {}
        self.last_elo: dict[str, float] = {}       # rating guardado de equipos que descendieron
        self.hist: dict[str, list[Game]] = defaultdict(list)
        self.h2h: dict[frozenset, list[tuple]] = defaultdict(list)
        self.ref: dict[str, list[tuple]] = defaultdict(list)
        self.table = SeasonTable()
        self.season = None
        self.season_teams: list[str] = []
        self.prev_season_teams: set[str] = set()
        self.elo_hist: dict[str, list[float]] = defaultdict(list)

    # ---------------------------------------------------------------- temporada
    def _new_season(self, season: str, teams: list[str]):
        mean = np.mean(list(self.elo.values())) if self.elo else 1500.0
        new_elo = {}
        for t in teams:
            if t in self.elo:
                e = self.elo[t]
                new_elo[t] = mean + (1 - config.ELO_SEASON_REGRESSION) * (e - mean)
            elif t in self.last_elo:     # vuelve tras años fuera
                new_elo[t] = 0.5 * self.last_elo[t] + 0.5 * config.ELO_PROMOTED
            else:
                new_elo[t] = config.ELO_PROMOTED
        for t, e in self.elo.items():
            if t not in teams:
                self.last_elo[t] = e
        self.prev_season_teams = set(self.season_teams)
        self.elo = new_elo
        self.season, self.season_teams = season, teams
        self.table = SeasonTable()

    # ---------------------------------------------------------------- variables
    def _team_feats(self, team: str, venue: str, d: pd.Timestamp, sched: dict) -> dict:
        h = self.hist[team]
        f: dict[str, float] = {"elo": self.elo[team], "n_games": float(len(h))}
        for n in (5, 10):
            last = h[-n:]
            f[f"ppg{n}"] = _mean([g.pts for g in last])
            f[f"gf{n}"] = _mean([g.gf for g in last])
            f[f"ga{n}"] = _mean([g.ga for g in last])
            f[f"sotf{n}"] = _mean([g.sotf for g in last])
            f[f"sota{n}"] = _mean([g.sota for g in last])
            f[f"sf{n}"] = _mean([g.sf for g in last])
            f[f"sa{n}"] = _mean([g.sa for g in last])
            f[f"cf{n}"] = _mean([g.cf for g in last])
            f[f"ca{n}"] = _mean([g.ca for g in last])
            f[f"cards{n}"] = _mean([g.cards for g in last])
            f[f"fouls{n}"] = _mean([g.fouls for g in last])
            f[f"oppelo{n}"] = _mean([g.opp_elo for g in last])   # dureza del calendario reciente
            f[f"xgf{n}"] = _mean([g.xgf for g in last])
            f[f"xga{n}"] = _mean([g.xga for g in last])
        for k in ("gf", "ga", "sotf", "sota"):
            f[f"ewm_{k}"] = _ewm([getattr(g, k) for g in h[-30:]])
        ven = [g for g in h[-20:] if g.venue == venue][-5:]
        f["ven_ppg5"] = _mean([g.pts for g in ven])
        f["ven_gf5"] = _mean([g.gf for g in ven])
        f["ven_ga5"] = _mean([g.ga for g in ven])
        # eficacia: goles por tiro a puerta (suerte/finalización), propensa a regresar a la media
        sot10 = sum(g.sotf for g in h[-10:] if not math.isnan(g.sotf))
        f["conv10"] = sum(g.gf for g in h[-10:]) / sot10 if sot10 > 0 else np.nan
        sota10 = sum(g.sota for g in h[-10:] if not math.isnan(g.sota))
        f["save10"] = 1 - sum(g.ga for g in h[-10:]) / sota10 if sota10 > 0 else np.nan
        # rachas
        unbeaten = winless = scoring = 0
        for g in reversed(h):
            if g.pts > 0: unbeaten += 1
            else: break
        for g in reversed(h):
            if g.pts < 3: winless += 1
            else: break
        for g in reversed(h):
            if g.gf > 0: scoring += 1
            else: break
        f.update(unbeaten=unbeaten, winless=winless, scoring_streak=scoring)
        eh = self.elo_hist[team]
        f["elo_trend5"] = self.elo[team] - eh[-5] if len(eh) >= 5 else np.nan
        # temporada en curso
        gp = self.table.gp[team]
        f["season_gp"] = float(gp)
        f["season_ppg"] = self.table.pts[team] / gp if gp else np.nan
        f["season_gdpg"] = self.table.gd[team] / gp if gp else np.nan
        f["position"] = self.table.position(team, self.season_teams)
        # lo que se juega: puntos sobre el 4º (Champions), el 7º (Europa) y el 18º (descenso)
        if gp:
            pts = sorted((self.table.pts[t] for t in self.season_teams), reverse=True)
            n = len(pts)
            me = self.table.pts[team]
            z1, z2, z3 = config.ZONES   # zona alta, media y descenso (Primera: 4º, 7º, 18º; Segunda: 2º, 6º, 19º)
            f["gap_top4"] = float(me - pts[z1]) if n > z1 else np.nan
            f["gap_europe"] = float(me - pts[z2]) if n > z2 else np.nan
            f["gap_releg"] = float(me - pts[n - z3]) if n > z3 else np.nan
            left = max(2 * (n - 1) - gp, 0)
            f["games_left"] = float(left)
            # "nada en juego": fuera del alcance de Europa y del descenso con lo que queda
            f["nothing_to_play"] = float(left > 0 and f["gap_europe"] < -3 * left and f["gap_releg"] > 3 * left)
        else:
            f.update(gap_top4=np.nan, gap_europe=np.nan, gap_releg=np.nan, games_left=np.nan, nothing_to_play=np.nan)
        f["promoted"] = float(team not in self.prev_season_teams) if self.prev_season_teams else np.nan
        # calendario: descanso, próximo partido y rival (congestión / rotaciones)
        dates, opps = sched[team]
        i_prev = bisect.bisect_left(dates, d) - 1          # último partido anterior a d
        i_next = bisect.bisect_right(dates, d)             # primer partido posterior a d
        has_prev, has_next = i_prev >= 0, i_next < len(dates)
        f["rest_days"] = min((d - dates[i_prev]).days, 30) if has_prev else np.nan
        f["next_days"] = min((dates[i_next] - d).days, 30) if has_next else np.nan
        f["next_opp_elo"] = self.elo.get(opps[i_next], config.ELO_PROMOTED) if has_next else np.nan
        f["prev_opp_elo"] = self.elo.get(opps[i_prev], config.ELO_PROMOTED) if has_prev else np.nan
        f["games_14d"] = float(i_prev + 1 - bisect.bisect_left(dates, d - pd.Timedelta(days=14)))
        return f

    def _match_feats(self, r) -> dict:
        eh, ea = self.elo[r.home], self.elo[r.away]
        f = {
            "elo_diff": eh + config.ELO_HOME_ADV - ea,
            "elo_exp_home": 1 / (1 + 10 ** (-(eh + config.ELO_HOME_ADV - ea) / 400)),
            "round": _nz(r.matchday),
            "month": float(r.date.month),
            "derby": float(frozenset((r.home, r.away)) in DERBIES),
        }
        meet = self.h2h[frozenset((r.home, r.away))][-6:]
        pts, gd = [], []
        for (_, hh, hg, ag) in meet:
            my, ot = (hg, ag) if hh == r.home else (ag, hg)
            pts.append(3 if my > ot else 1 if my == ot else 0)
            gd.append(my - ot)
        f["h2h_n"] = float(len(meet))
        f["h2h_ppg"] = _mean(pts)
        f["h2h_gd"] = _mean(gd)
        ref = self.ref.get(r.referee) if isinstance(r.referee, str) and r.referee else None
        if ref:
            last = ref[-40:]
            f["ref_n"] = float(len(ref))
            f["ref_cards"] = _mean([x[0] for x in last])
            f["ref_fouls"] = _mean([x[1] for x in last])
            f["ref_home_win"] = _mean([x[2] for x in last])
            f["ref_goals"] = _mean([x[3] for x in last])
        else:
            f.update(ref_n=0.0, ref_cards=np.nan, ref_fouls=np.nan, ref_home_win=np.nan, ref_goals=np.nan)
        return f

    # ---------------------------------------------------------------- actualización
    def _update(self, r):
        hg, ag = r.fthg, r.ftag
        eh, ea = self.elo[r.home], self.elo[r.away]
        exp_h = 1 / (1 + 10 ** (-(eh + config.ELO_HOME_ADV - ea) / 400))
        res = 1.0 if hg > ag else 0.5 if hg == ag else 0.0
        mult = math.log(abs(hg - ag) + 1) + 1
        delta = config.ELO_K * mult * (res - exp_h)
        self.elo[r.home], self.elo[r.away] = eh + delta, ea - delta
        ph, pa = (3, 0) if hg > ag else (1, 1) if hg == ag else (0, 3)
        hy, ay = _nz(r.hy), _nz(r.ay)
        hr, ar = _nz(r.hr), _nz(r.ar)
        hcards = hy + 2 * (0 if math.isnan(hr) else hr) if not math.isnan(hy) else np.nan
        acards = ay + 2 * (0 if math.isnan(ar) else ar) if not math.isnan(ay) else np.nan
        self.hist[r.home].append(Game(r.date, "H", hg, ag, _nz(r.hs), _nz(r.as_), _nz(r.hst), _nz(r.ast),
                                      _nz(r.hc), _nz(r.ac), hcards, _nz(r.hf), ph, ea, _nz(r.hxg), _nz(r.axg)))
        self.hist[r.away].append(Game(r.date, "A", ag, hg, _nz(r.as_), _nz(r.hs), _nz(r.ast), _nz(r.hst),
                                      _nz(r.ac), _nz(r.hc), acards, _nz(r.af), pa, eh, _nz(r.axg), _nz(r.hxg)))
        self.elo_hist[r.home].append(eh)
        self.elo_hist[r.away].append(ea)
        for t, p, gdiff, gf in ((r.home, ph, hg - ag, hg), (r.away, pa, ag - hg, ag)):
            self.table.pts[t] += p
            self.table.gp[t] += 1
            self.table.gd[t] += gdiff
            self.table.gf[t] += gf
        self.h2h[frozenset((r.home, r.away))].append((r.date, r.home, hg, ag))
        if isinstance(r.referee, str) and r.referee:
            tc = (hcards + acards) if not (math.isnan(hcards) or math.isnan(acards)) else np.nan
            tf = _nz(r.hf) + _nz(r.af)
            self.ref[r.referee].append((tc, tf, float(hg > ag), hg + ag))

    # ---------------------------------------------------------------- bucle
    def build(self, matches: pd.DataFrame) -> pd.DataFrame:
        m = matches.sort_values(["date", "match_id"]).reset_index(drop=True)
        records = list(m.itertuples())
        raw: dict[str, list] = defaultdict(list)
        for r in records:
            raw[r.home].append((r.date, r.away))
            raw[r.away].append((r.date, r.home))
        sched = {}
        for t, lst in raw.items():
            lst.sort()
            sched[t] = ([x[0] for x in lst], [x[1] for x in lst])
        teams_by_season = {s: sorted(set(g.home) | set(g.away)) for s, g in m.groupby("season")}
        days: dict = defaultdict(list)
        for r in records:
            days[r.date].append(r)
        rows = []
        for d in sorted(days):
            day = days[d]
            for r in day:
                if r.season != self.season:
                    self._new_season(r.season, teams_by_season[r.season])
            for r in day:
                fh = self._team_feats(r.home, "H", d, sched)
                fa = self._team_feats(r.away, "A", d, sched)
                row = {"match_id": r.match_id}
                row.update({f"h_{k}": v for k, v in fh.items()})
                row.update({f"a_{k}": v for k, v in fa.items()})
                for k in fh:
                    if k not in ("promoted",):
                        row[f"d_{k}"] = fh[k] - fa[k]
                row.update(self._match_feats(r))
                rows.append(row)
            for r in day:
                if r.played:
                    self._update(r)
        feats = pd.DataFrame(rows)
        return m.merge(feats, on="match_id", how="left")


FEATURE_PREFIXES = ("h_", "a_", "d_")
DERBIES = {frozenset(p) for p in [
    ("Real Madrid", "Atlético de Madrid"), ("Real Madrid", "Barcelona"), ("Real Madrid", "Getafe"),
    ("Real Madrid", "Rayo Vallecano"), ("Atlético de Madrid", "Getafe"), ("Atlético de Madrid", "Rayo Vallecano"),
    ("Getafe", "Rayo Vallecano"), ("Leganés", "Getafe"), ("Sevilla", "Real Betis"), ("Barcelona", "Espanyol"),
    ("Athletic Club", "Real Sociedad"), ("Athletic Club", "Osasuna"), ("Real Sociedad", "Osasuna"),
    ("Athletic Club", "Alavés"), ("Real Sociedad", "Alavés"), ("Eibar", "Real Sociedad"), ("Eibar", "Athletic Club"),
    ("Valencia", "Levante"), ("Valencia", "Villarreal"), ("Villarreal", "Levante"), ("Elche", "Hércules"),
    ("Celta de Vigo", "Deportivo"), ("Real Oviedo", "Sporting Gijón"), ("Málaga", "Granada"), ("Cádiz", "Sevilla"),
    ("Las Palmas", "Tenerife"), ("Racing", "Athletic Club"), ("Almería", "Granada"), ("Mallorca", "Espanyol"),
    ("Valladolid", "Real Oviedo"), ("Zaragoza", "Huesca"), ("Girona", "Barcelona"), ("Girona", "Espanyol"),
]}

MATCH_FEATURES = ["elo_diff", "elo_exp_home", "round", "month", "derby", "h2h_n", "h2h_ppg", "h2h_gd",
                  "ref_n", "ref_cards", "ref_fouls", "ref_home_win", "ref_goals",
                  "wx_temp", "wx_rain", "wx_wind"]
# Variables de contexto (calendario en todas las competiciones, viajes) que se añaden desde la
# tabla `context`; las de equipo llevan prefijo h_/a_ y entran solas por feature_columns.
CONTEXT_COLS = ["h_rest_all", "a_rest_all", "h_next_all", "a_next_all", "h_prev_euro", "a_prev_euro",
                "h_next_euro", "a_next_euro", "h_games14_all", "a_games14_all", "h_euro30", "a_euro30",
                "h_km14", "a_km14", "h_prev_trip_km", "a_prev_trip_km", "a_travel_km", "wx_temp", "wx_rain", "wx_wind"]


def feature_columns(df: pd.DataFrame, exclude: set[str] | None = None) -> list[str]:
    cols = [c for c in df.columns if c.startswith(FEATURE_PREFIXES)] + [c for c in MATCH_FEATURES if c in df.columns]
    return [c for c in cols if not exclude or c not in exclude]


def style_crosses(f: pd.DataFrame) -> pd.DataFrame:
    """Cruce de estilos: lo que genera un equipo x lo que concede el rival (relativo a la media).
    Validado (laboratorio de dic-2026, sección 6 del manual): solo mejora fuera de muestra los fueras de juego del local
    (-1% de error en 6 de 6 temporadas); en córners, tiros y tarjetas no se confirmó y no se usa."""
    need = [f"{a}_{k}_{s}" for a in "ha" for k in ("sty", "con") for s in ("wonCorners", "offsides")]
    if not all(c in f for c in need):
        return f
    for s in ("wonCorners", "totalShots", "totalCrosses", "offsides", "foulsCommitted"):
        for a, b in (("h", "a"), ("a", "h")):
            f[f"{a}_xcr_{s}"] = f[f"{a}_sty_{s}"] * f[f"{b}_con_{s}"] / (f[f"{a}_sty_{s}"].mean() + 1e-6)
    f["d_xcr_poss_gap"] = f.h_sty_possessionPct - f.a_sty_possessionPct
    f["d_xcr_poss_clash"] = f.h_sty_possessionPct + f.a_con_possessionPct - f.a_sty_possessionPct - f.h_con_possessionPct
    return f


LAST = {}   # último Analyzer (perfiles de jugadores y estilos) para reutilizar en dossier/panel


def build_features(matches: pd.DataFrame, use_context: bool = True, lineups: dict | None = None) -> pd.DataFrame:
    from . import cache as _cache
    _k = _cache.key("fb-v1", int(pd.util.hash_pandas_object(matches.astype(str), index=False).sum()), len(matches.columns))
    f = _cache.get("features_base", _k)
    if f is None:
        f = FeatureBuilder().build(matches)
        _cache.put("features_base", _k, f)
    f = f.copy()
    if use_context:   # jugadores, estilo, once y duelos (ESPN, desde 2015-16)
        from . import analysis, db
        ps, tb = db.load_table("player_stats"), db.load_table("team_box")
        if ps is not None and not ps.empty:
            from . import bajas as _bajas
            out_players = {}
            _p = matches[~matches.played]
            _sig = pd.concat([_p[["home", "date"]].rename(columns={"home": "t"}), _p[["away", "date"]].rename(columns={"away": "t"})]
                             ).groupby("t").date.min()
            for b in _bajas.load():      # bajas que siguen en su próximo partido (lesión/sanción): fuera del once probable
                if b["equipo"] not in _sig.index or _bajas.sigue(b, _sig[b["equipo"]]):
                    out_players.setdefault(b["equipo"], set()).add(b["jugador"])
            try:                         # sancionados para su próximo partido (ciclo de amarillas o roja)
                from . import sanciones
                for t, v in sanciones.status(matches, ps).items():
                    for x in v["sancionados"]:
                        out_players.setdefault(t, set()).add(x["jugador"])
            except Exception:
                pass
            from . import fichajes   # los que se han ido (22/12/2026): fuera del once probable
            for t in set(matches[~matches.played].home) | set(matches[~matches.played].away):
                idos = fichajes.se_fue(t)
                if idos:
                    out_players.setdefault(t, set()).update(idos)
            F, an, PR = analysis.build(ps, tb, matches, lineups, player_rows=True, out_players=out_players)
            LAST["out_players"] = out_players
            LAST["an"], LAST["lineups"], LAST["player_rows"] = an, lineups or {}, PR
            f = f.merge(F, on="match_id", how="left")
            f = style_crosses(f)
    if use_context:
        from . import db
        ctx = db.load_table("context")
        if ctx is not None and not ctx.empty:
            keep = ["match_id"] + [c for c in CONTEXT_COLS if c in ctx.columns]
            f = f.merge(ctx[keep], on="match_id", how="left")
            for side in ("h", "a"):
                if f"{side}_rest_all" in f:
                    f[f"d_rest_all"] = f["h_rest_all"] - f["a_rest_all"]
                    f[f"d_games14_all"] = f["h_games14_all"] - f["a_games14_all"]
    return f
