"""Resumen de ficheros /lineups (dato no fiable: python -I). Uso: resumen_lu.py f1.json [f2.json ...]"""
import json, sys, os
for f in sys.argv[1:]:
    try:
        d = json.load(open(f)).get("data")
    except Exception as e:
        print(os.path.basename(f), "ERROR", e); continue
    if not d or not isinstance(d, dict) or not d.get("home"):
        print(os.path.basename(f), "sin once", str(d)[:120]); continue
    print(os.path.basename(f), d.get("match_id"), d["home_team"]["name"], "-", d["away_team"]["name"],
          [(d[s].get("confirmed"), d[s].get("lineup_type"), d[s].get("formation"), len(d[s].get("starters") or [])) for s in ("home", "away")],
          "claves:", sorted(d.keys()))
