"""Primera, jornada del 13-14/12/2026: once probable de PitchAPI frente al oficial, y el once del motor en la previa
del jueves (dossier en el commit da9388c) frente al mismo oficial. Datos de PitchAPI: no fiables, python3 -I.

Uso: python3 -I compara_jornada.py <scratchpad> <carpeta_dossiers_jueves>
  <carpeta_dossiers_jueves>: los dossiers sacados con `git show da9388c:<ruta>` (lo hace el script de envoltura).
Escribe tablas/jornada_primera.csv y lo imprime.
"""
import csv
import glob
import json
import os
import sys
import unicodedata

S, DOS = sys.argv[1], sys.argv[2]
E = f"{S}/exp_once"
# partido -> (dossier, [ficheros con probables de antes: los de la prueba de fuentes y los del recolector])
PARTIDOS = {
    "m_00Ws6m": "2026-27_AtléticodeMadrid_Valencia.json",
    "m_3XVYnj": "2026-27_Deportivo_AthleticClub.json",
    "m_0XSCpa": "2026-27_RealSociedad_Getafe.json",
    "m_0ZUVTx": "2026-27_RealMadrid_Osasuna.json",
    "m_0c0TBD": "2026-27_Espanyol_CeltadeVigo.json",
}
# Segunda: dossier del viernes (commit 6aaab0c); el «probable» de PitchAPI es el once del partido anterior
SEG = {
    "m_4ZSvBU": "2026-27_Eibar_SportingGijón.json",
    "m_2tBfgh": "2026-27_Granada_Girona.json",
    "m_39B0cY": "2026-27_Córdoba_Castellón.json",
    "m_2wHlf9": "2026-27_Mallorca_Burgos.json",
    "m_0zeTz8": "2026-27_Valladolid_Tenerife.json",
    "m_0mdRbs": "2026-27_Eldense_Andorra.json",
}
DOS_SEG = f"{S}/exp_once/dossiers_viernes_seg"
VIEJOS = {"m_00Ws6m": ["pre_atm_lineups.json"], "m_3XVYnj": ["lineups_dep_ath.json"],
          "m_0ZUVTx": ["pre_rma_lineups.json"], "m_0c0TBD": ["lineups_esp_cel.json"],
          "m_4ZSvBU": ["pre_eib_lineups.json"]}
# hora de descarga (UTC) de los ficheros de la prueba de fuentes (de su _log.txt)
HORA_VIEJOS = {"pre_atm_lineups.json": "2026-12-13T12:03:43+00:00", "lineups_dep_ath.json": "2026-12-13T12:11:54+00:00",
               "pre_rma_lineups.json": "2026-12-13T12:03:44+00:00", "lineups_esp_cel.json": "2026-12-13T12:11:54+00:00",
               "pre_eib_lineups.json": "2026-12-13T12:03:44+00:00"}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return " ".join("".join(c if c.isalnum() else " " for c in s).split())


# Mismo jugador con nombre distinto en ESPN y en PitchAPI (comprobado a mano el 13/12/2026)
ALIAS = {"ander madariaga": "mada", "ignacio martin": "nacho martin", "diego hernandez barriuso": "barri"}


def igual(a, b):
    from difflib import SequenceMatcher
    a, b = ALIAS.get(norm(a), norm(a)), ALIAS.get(norm(b), norm(b))
    if a == b:
        return True
    if a.split() and b.split() and a.split()[0][0] == b.split()[0][0] and \
            SequenceMatcher(None, a.split()[-1], b.split()[-1]).ratio() >= 0.8:
        return True
    a, b = a.split(), b.split()
    if not a or not b:
        return False
    if a == b or set(a) <= set(b) or set(b) <= set(a):
        return True
    if a[-1] == b[-1] and a[0][0] == b[0][0]:
        return True
    return False


def cruzar(nombres, oficial):
    """Cuántos de `nombres` están en `oficial` (por nombre, sin repetir)."""
    libres, n, falla = list(oficial), 0, []
    for x in nombres:
        k = next((o for o in libres if igual(x, o)), None)
        if k is None:
            falla.append(x)
        else:
            libres.remove(k)
            n += 1
    return n, falla, libres


def lineas(f):
    j = json.load(open(f))
    if "respuesta" in j:
        return j["descargado_utc"], (j["respuesta"] or {}).get("data")
    return HORA_VIEJOS.get(os.path.basename(f)), j.get("data")


def previo(mid):
    """Once del partido anterior de cada equipo (= lastStarting11), con los ficheros prev_* del sondeo."""
    out = {}
    for line in open(f"{E}/datos/sondeo/previos.txt"):
        w = line.split()
        if w[0] != mid:
            continue
        P = json.load(open(f"{E}/datos/sondeo/prev_{w[-2]}.json"))["data"]
        psd = "home" if P["home_team"]["id"] == w[2] else "away"
        out["home" if w[1] == "home_team" else "away"] = P[psd]
    return ("previo", out) if len(out) == 2 else None


filas = []
TODOS = [(m, f"{DOS}/{d}", "1") for m, d in PARTIDOS.items()] + [(m, f"{DOS_SEG}/{d}", "2") for m, d in SEG.items()]
for mid, dos, liga in TODOS:
    fo = f"{E}/datos/recolector/oficial/{mid}.json"
    if not os.path.exists(fo):
        print(mid, "sin oficial todavía")
        continue
    _, ofi = lineas(fo)
    pre = [f"{S}/apis/pitch/{x}" for x in VIEJOS.get(mid, [])] + sorted(glob.glob(f"{E}/datos/recolector/2026-*/{mid}_*.json"))
    snaps = []
    for f in pre:
        t, d = lineas(f)
        if d and d.get("home") and not d["home"].get("confirmed") and d["home"].get("starters"):
            snaps.append((t, d))
    snaps.sort(key=lambda x: x[0])
    if not snaps and liga == "2" and previo(mid):
        snaps = [previo(mid)]
    D = json.load(open(dos))["once"]
    for sd in ("home", "away"):
        ids_of = {p["player_id"] for p in ofi[sd]["starters"]}
        nom_of = [p["name"] for p in ofi[sd]["starters"]]
        gk_of = [p["name"] for p in ofi[sd]["starters"] if p.get("position_id") == 11]
        equipos_dos = [k for k in D if k != "fuente"]
        eq = equipos_dos[0] if sd == "home" else equipos_dos[1]
        motor = [x["jugador"] for x in D[eq]]
        gk_m = [x["jugador"] for x in D[eq] if x.get("grupo") == "POR"]
        nm, falla, _ = cruzar(motor, nom_of)
        fila = {"liga": liga, "match_id": mid, "equipo": ofi[f"{sd}_team"]["name"], "motor_jueves": nm,
                "motor_por": int(bool(gk_m and gk_of and igual(gk_m[0], gk_of[0]))), "motor_no_casan": "; ".join(falla)}
        if snaps:
            t1, d1 = snaps[0]
            t2, d2 = snaps[-1]
            for et, (t, d) in (("pitch_primero", (t1, d1)), ("pitch_ultimo", (t2, d2))):
                ids = {p["player_id"] for p in d[sd]["starters"]}
                gk = {p["player_id"] for p in d[sd]["starters"] if p.get("position_id") == 11}
                gko = {p["player_id"] for p in ofi[sd]["starters"] if p.get("position_id") == 11}
                fila[et] = len(ids & ids_of)
                fila[et + "_por"] = int(bool(gk & gko))
                fila[et + "_hora"] = t
            fila["n_probables"] = len(snaps)
        filas.append(fila)
os.makedirs(f"{E}/tablas", exist_ok=True)
cols = ["liga", "match_id", "equipo", "motor_jueves", "motor_por", "pitch_primero", "pitch_primero_por", "pitch_primero_hora",
        "pitch_ultimo", "pitch_ultimo_por", "pitch_ultimo_hora", "n_probables", "motor_no_casan"]
with open(f"{E}/tablas/jornada_primera.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=cols)
    w.writeheader()
    w.writerows(filas)
for f in filas:
    print({k: f.get(k) for k in cols})
