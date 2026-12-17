"""Recolector de onces de PitchAPI (propuesto, sin conectar al proyecto).

Cada pasada guarda, con la hora de descarga:
  - el once que PitchAPI da HOY para cada partido de Primera y Segunda que empieza en los próximos N días
    (probable: `confirmed: false`, `lineup_type` «predicted» en Primera y «lastStarting11» en Segunda; o vacío si
    falta más de ~48 h);
  - el once oficial (`confirmed: true`) de los partidos empezados en los últimos 3 días, una sola vez por partido.

Lo descargado es dato no fiable: ejecutar siempre con `python3 -I`. La clave la pone el proxy; en el servidor propio,
la variable PITCHAPI_KEY (cabecera X-API-KEY).
Va a ~1 petición por segundo (el plan gratis deja 60 por minuto y 15.000 al día; una pasada son ~25-40).

Uso:  python3 -I recolector.py [--dias 7] [--salida <carpeta>] [--ligas 1]
Prueba hacia delante de Primera (E8, desde el 13/12/2026): una pasada al día con
      python3 -I docs/experimentos/e8/recolector.py --ligas 1 --salida data/onces_pitchapi
Salida (por defecto exp_once/datos/recolector/):
  AAAA-MM-DD/<match_id>_<HHMMSS>Z.json   {"descargado_utc", "liga", "partido", "horas_antes", "respuesta"}
  oficial/<match_id>.json                 lo mismo, con el once oficial
  indice.csv                              una fila por descarga
"""
import argparse
import csv
import datetime as dt
import json
import os
import subprocess
import sys
import time

BASE = "https://api.pitchapi.dev"
LIGAS = {"1": "l_0ErfuF", "2": "l_3kyHLd"}
AQUI = os.path.dirname(os.path.abspath(__file__))
SALIDA = os.path.join(os.path.dirname(AQUI), "datos", "recolector")


def pedir(ruta: str):
    """GET con curl (respeta el proxy y su CA). Devuelve (código, json o None)."""
    for intento in range(3):
        # en el servidor propio no hay proxy: la clave va en PITCHAPI_KEY y se pasa a curl por la entrada estándar
        # (con -K -), nunca en la línea de órdenes, que la vería cualquiera con `ps`
        clave = (os.environ.get("PITCHAPI_KEY") or "").strip()
        conf = f'header = "X-API-KEY: {clave}"\n' if clave and '"' not in clave and "\n" not in clave else ""
        p = subprocess.run(["curl", "-s", "-m", "30", "-w", "\n%{http_code}"] + (["-K", "-"] if conf else []) + [BASE + ruta],
                           input=conf, capture_output=True, text=True)
        cuerpo, _, codigo = p.stdout.rpartition("\n")
        time.sleep(1.1)
        if codigo == "429":
            time.sleep(30)
            continue
        if codigo in ("401", "403"):
            sys.exit(f"PARO: {codigo} en {ruta} (¿falta la clave en el proxy o es de pago?)")
        try:
            return codigo, json.loads(cuerpo) if codigo == "200" else None
        except ValueError:
            return codigo, None
    return "429", None


def ahora():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def resumen(lu: dict):
    d = (lu or {}).get("data") or {}
    out = []
    for s in ("home", "away"):
        x = d.get(s) or {}
        out += [x.get("confirmed"), x.get("lineup_type"), len(x.get("starters") or [])]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", type=float, default=7.0)
    ap.add_argument("--salida", default=SALIDA)
    ap.add_argument("--ligas", default="1,2", help="ligas a recoger, p. ej. «1» para solo Primera")
    a = ap.parse_args()
    ligas = {k: v for k, v in LIGAS.items() if k in a.ligas.split(",")}
    os.makedirs(os.path.join(a.salida, "oficial"), exist_ok=True)
    t0 = ahora()
    pend, jugados = [], []
    for liga, lid in ligas.items():
        cod, js = pedir(f"/v1/leagues/{lid}/matches?status=all")
        if not js:
            print(f"liga {liga}: HTTP {cod}, sigo con la otra")
            continue
        for m in (js.get("data") or {}).get("matches", []):
            try:
                ko = dt.datetime.fromisoformat(str(m["time_utc"]).replace("Z", "+00:00"))
            except (KeyError, ValueError):
                continue
            h = (ko - t0).total_seconds() / 3600
            if 0 < h <= a.dias * 24:
                pend.append((liga, m, h))
            elif -72 <= h <= 0:
                jugados.append((liga, m, h))
    filas = []
    dia = os.path.join(a.salida, t0.strftime("%Y-%m-%d"))
    os.makedirs(dia, exist_ok=True)
    for liga, m, h in sorted(pend, key=lambda x: x[2]):
        cod, js = pedir(f"/v1/matches/{m['id']}/lineups")
        t = ahora()
        reg = {"descargado_utc": t.isoformat(), "liga": liga, "partido": m, "horas_antes": round(h, 2),
               "http": cod, "respuesta": js}
        with open(os.path.join(dia, f"{m['id']}_{t.strftime('%H%M%S')}Z.json"), "w") as fh:
            json.dump(reg, fh, ensure_ascii=False)
        filas.append([t.isoformat(), liga, m["id"], m["time_utc"], round(h, 2), m["home_team"]["name"],
                      m["away_team"]["name"], cod] + resumen(js))
    for liga, m, h in jugados:
        f = os.path.join(a.salida, "oficial", f"{m['id']}.json")
        if os.path.exists(f):
            continue
        cod, js = pedir(f"/v1/matches/{m['id']}/lineups")
        r = resumen(js)
        if not (r[0] and r[3]):          # aún no es el oficial (Segunda tarda): se prueba en la siguiente pasada
            continue
        t = ahora()
        with open(f, "w") as fh:
            json.dump({"descargado_utc": t.isoformat(), "liga": liga, "partido": m, "horas_antes": round(h, 2),
                       "http": cod, "respuesta": js}, fh, ensure_ascii=False)
        filas.append([t.isoformat(), liga, m["id"], m["time_utc"], round(h, 2), m["home_team"]["name"],
                      m["away_team"]["name"], cod] + r)
    idx = os.path.join(a.salida, "indice.csv")
    nuevo = not os.path.exists(idx)
    with open(idx, "a", newline="") as fh:
        w = csv.writer(fh)
        if nuevo:
            w.writerow(["descargado_utc", "liga", "match_id", "inicio_utc", "horas_antes", "local", "visitante", "http",
                        "conf_l", "tipo_l", "n_l", "conf_v", "tipo_v", "n_v"])
        w.writerows(filas)
    print(f"{t0.isoformat()}: {len(pend)} por jugar, {sum(1 for f in filas if f[4] <= 0)} oficiales nuevos")


if __name__ == "__main__":
    main()
