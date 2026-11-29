"""Interfaz de línea de comandos.

    python -m futbol ingest              # descarga/actualiza datos
    python -m futbol backtest --desde 2015
    python -m futbol evaluate [--kind live|backtest]
    python -m futbol predict [--dias 10]
    python -m futbol simulate
    python -m futbol update              # ciclo completo: datos -> evaluar -> re-aprender -> predecir
    python -m futbol report              # genera el panel HTML
"""
from __future__ import annotations

import argparse
import time

import pandas as pd

from . import db, engine, evaluate, ingest

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 30)


def _fmt_pct(x):
    return f"{100 * x:5.1f}%"


def cmd_ingest(args):
    t = time.time()
    df = ingest.ingest(refresh=not args.offline)
    played = df[df.played]
    print(f"Partidos: {len(df)} ({len(played)} jugados, {len(df) - len(played)} por jugar) "
          f"| temporadas {df.season.min()} → {df.season.max()} | último resultado {played.date.max():%Y-%m-%d} "
          f"| {time.time() - t:.1f}s")


def show_scores(kind: str):
    preds = db.load_predictions(kind)
    if preds.empty:
        print(f"No hay predicciones '{kind}' evaluables todavía.")
        return
    matches = db.load_matches()
    preds = preds.sort_values("created_at").drop_duplicates(["match_id", "model", "market", "outcome"], keep="last")
    ids = set(preds.match_id)
    mk = evaluate.market_probs(matches[matches.match_id.isin(ids)])
    sc = evaluate.score(pd.concat([preds, mk]), matches)
    if sc.empty:
        print("Ninguna predicción tiene aún resultado real.")
        return
    print(f"\n=== Rendimiento ({kind}) — menor log-loss/Brier/RPS es mejor ===")
    print(sc.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print("\nCalibración 1X2 (modelo final):")
    print(evaluate.calibration(preds, matches).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\nMayores sorpresas (menos probabilidad dada al resultado real):")
    print(evaluate.biggest_misses(preds, matches, n=10).to_string(index=False, float_format=lambda x: f"{x:.3f}"))


def cmd_backtest(args):
    t = time.time()
    print(f"Backtest walk-forward desde {args.desde}-{(args.desde + 1) % 100:02d} "
          f"(cada jornada se predice solo con datos anteriores)…")
    engine.backtest(first_season=args.desde)
    print(f"Hecho en {time.time() - t:.0f}s")
    show_scores("backtest")


def cmd_evaluate(args):
    show_scores(args.kind)


def print_predictions(res):
    rows, target = res["rows"], res["target"]
    b = rows[rows.model == "blend"]
    piv = b.pivot_table(index="match_id", columns=["market", "outcome"], values="value")
    print(f"\nDatos con resultados hasta {res['last_played']:%Y-%m-%d}. "
          f"Pesos de mezcla aprendidos (DC vs ML): " +
          ", ".join(f"{k} {v[0]:.2f}/{1 - v[0]:.2f}" for k, v in res["weights"].items()))
    if res["stale_count"]:
        print(f"⚠  Hay {res['stale_count']} partidos ya pasados sin resultado en la fuente: las predicciones "
              f"no incorporan esos resultados. Ejecuta `update` cuando la fuente se actualice.")
    for r in target.sort_values(["date", "time"]).itertuples():
        p = piv.loc[r.match_id]
        g = lambda m, o: p.get((m, o), float("nan"))
        scores = sorted([(o, v) for (m, o), v in p.items() if m == "SCORE" and v == v], key=lambda x: -x[1])[:3]
        print(f"\n{r.date:%a %d/%m} {r.time or '':>5}  J{int(r.matchday)}  {r.home} vs {r.away}")
        print(f"   1X2: 1 {_fmt_pct(g('1X2', 'H'))} | X {_fmt_pct(g('1X2', 'D'))} | 2 {_fmt_pct(g('1X2', 'A'))}"
              f"   goles esperados {g('EXP', 'home_goals'):.2f} - {g('EXP', 'away_goals'):.2f}")
        print(f"   +2.5: {_fmt_pct(g('OU25', 'over'))}  +1.5: {_fmt_pct(g('OU15', 'over'))}  "
              f"+3.5: {_fmt_pct(g('OU35', 'over'))}  Ambos marcan: {_fmt_pct(g('BTTS', 'yes'))}")
        extra = []
        if ("EXP", "corners") in p:
            extra.append(f"córners esperados {g('EXP', 'corners'):.1f} (+9.5: {_fmt_pct(g('CORNERS95', 'over'))})")
        if ("EXP", "cards") in p:
            extra.append(f"tarjetas esperadas {g('EXP', 'cards'):.1f} (+4.5: {_fmt_pct(g('CARDS45', 'over'))})")
        if extra:
            print("   " + " | ".join(extra))
        print("   Marcadores más probables: " + ", ".join(f"{s} ({_fmt_pct(v).strip()})" for s, v in scores))


def cmd_predict(args):
    res = engine.predict_upcoming(days_ahead=args.dias)
    if res is None:
        print("No hay partidos pendientes en el calendario.")
        return
    print_predictions(res)


def cmd_simulate(args):
    t = engine.simulate_season(n_sims=args.n)
    for c in ("campeon", "top4", "top6", "descenso"):
        t[c] = t[c].map(_fmt_pct)
    print(t.to_string(index=False))


def cmd_update(args):
    cmd_ingest(args)
    print("\n— Evaluando predicciones en vivo anteriores —")
    show_scores("live")
    print("\n— Re-entrenando y prediciendo —")
    cmd_predict(args)


def cmd_report(args):
    from . import report
    path = report.build_report(days_ahead=args.dias)
    print(f"Panel generado: {path}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="futbol", description="Predicción de partidos de LaLiga")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("ingest"); s.add_argument("--offline", action="store_true"); s.set_defaults(f=cmd_ingest)
    s = sub.add_parser("backtest"); s.add_argument("--desde", type=int, default=2015); s.set_defaults(f=cmd_backtest)
    s = sub.add_parser("evaluate"); s.add_argument("--kind", default="backtest"); s.set_defaults(f=cmd_evaluate)
    s = sub.add_parser("predict"); s.add_argument("--dias", type=int, default=10); s.set_defaults(f=cmd_predict)
    s = sub.add_parser("simulate"); s.add_argument("--n", type=int, default=10000); s.set_defaults(f=cmd_simulate)
    s = sub.add_parser("update"); s.add_argument("--dias", type=int, default=10)
    s.add_argument("--offline", action="store_true"); s.set_defaults(f=cmd_update)
    s = sub.add_parser("report"); s.add_argument("--dias", type=int, default=10); s.set_defaults(f=cmd_report)
    args = p.parse_args(argv)
    args.f(args)


if __name__ == "__main__":
    main()
