"""Pruebas de los lados de los mapas de tiros: `python3 .claude/hooks/prueba_lados.py` (tiene que decir «0 fallos»).

En `pbp_shots`, y alta es la izquierda de quien ataca, y los campos se dibujan atacando hacia arriba: un tiro desde la
izquierda tiene que salir en la mitad izquierda. El 22/12/2026 el mapa de tiros salía en espejo. Aquí se le da a cada mapa
solo los tiros de esta temporada cuya narración dice «left side of the box» (o «right side») y se mira dónde los pinta.
Solo lee la base (Primera: en Segunda la narración no trae la posición)."""
import json
import os
import re
import shutil
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, RAIZ)
os.environ["LIGA"] = "1"
from futbol import config, fichas_datos as FD, fichas_extra as FX, mapa_tiros as MT, partido_campo as PC  # noqa: E402

fallos = []


def mira(nombre, xs, lado):
    """`xs`: la posición horizontal pintada (0-100, de izquierda a derecha) de tiros que son todos de un lado."""
    mal = sum(1 for x in xs if (x >= 50 if lado == "izq" else x <= 50))
    if not xs or mal:
        fallos.append(f"{nombre}, «{lado}»: {mal} de {len(xs)} en la mitad contraria" if xs else f"{nombre}: no pinta ningún tiro")


season = FX._q("SELECT MAX(season) s FROM pbp_shots").s[0]
q_fx, q_fd, tiros_fx = FX._q, FD._q, FX._tiros
# las mismas columnas que `FX._tiros`, más `lado` (lo que dice la narración)
todos = q_fx("SELECT match_id, team, side, rival, jugador, asistente, minuto, parte, x, y, cuerpo, zona, lado, situacion, resultado "
             "FROM pbp_shots WHERE season=?", (season,))
for lado in ("izq", "der"):
    de_lado = todos[(todos.zona == "area_lado") & (todos.lado == lado) & todos.x.notna()]
    claves = {(r.match_id, r.team, r.jugador, r.x, r.y) for r in de_lado.itertuples()}
    if len(claves) < 50:
        fallos.append(f"{lado}: solo {len(claves)} tiros de ese lado en {season}; la prueba no vale")
        continue

    def solo(df):      # de una consulta de tiros, solo los de ese lado
        if "zona" in df:
            return df[[(r.match_id, r.team, r.jugador, r.x, r.y) in claves for r in df.itertuples()]]
        pos = {(r.team, r.x, r.y) for r in de_lado.itertuples()}
        return df[[(r.team, r.x, r.y) in pos for r in df.itertuples()]]

    FX._tiros = lambda s, _l=de_lado: _l
    FX._q = lambda sql, params=(), path=None: solo(q_fx(sql, params, path)) if "pbp_shots" in sql else q_fx(sql, params, path)
    FD._q = lambda sql, params, db: solo(q_fd(sql, params, db)) if "pbp_shots" in sql else q_fd(sql, params, db)
    equipo = de_lado.team.value_counts().index[0]

    # 1 · mapa de Estadísticas y de equipo (tiros/<temporada>.json): el navegador usa la tercera columna como cx
    mira("mapa de tiros (Estadísticas y equipo)", [r[3] for r in MT.datos(season)["r"]], lado)
    # 2 · mapa pequeño de la ficha de equipo
    mira("mapa pequeño de equipo", [float(v) for v in re.findall(r"<circle class='d-\w+' cx='([\d.]+)'", FX.mapa_tiros_html(equipo, season))], lado)
    # 3 · mapa de la ficha de jugador (fx.t)
    ps = q_fx("SELECT DISTINCT player_id FROM player_stats WHERE match_id LIKE ?", (f"{season}%",))
    out = {str(i): {} for i in ps.player_id}
    FX.jugadores_extra(out, config.DB_PATH, season)
    mira("ficha de jugador", [t[1] for v in out.values() for t in v.get("fx", {}).get("t", [])], lado)
    # 4 · «Por dónde ataca»
    dots = [(float(r.x), float(r.y), True) for r in de_lado.itertuples()]
    mira("Por dónde ataca", [float(v) for v in re.findall(r"class='fd-g'[^>]*? cx='([\d.]+)'", FD._campo_svg(dots, equipo))], lado)
    FX._tiros, FX._q, FD._q = tiros_fx, q_fx, q_fd

# 5 · «El partido» (el gol a tiza): se ejecuta su función `punto`. Izquierda del local atacando a la derecha = arriba; del
# visitante = abajo; en el campo en vertical, local = izquierda y visitante = derecha.
node = shutil.which("node")
punto = re.search(r"  function punto\(.*?\n  }\n", PC.JS, re.S)
if not punto:
    fallos.append("«El partido»: no encuentro la función punto()")
elif node:
    js = punto.group(0) + ("const P=(v,l,y)=>punto({vert:v},l,90,y);"
                           "console.log(JSON.stringify([70,30].map(y=>[P(false,true,y)[1],P(false,false,y)[1],P(true,true,y)[0],P(true,false,y)[0]])))")
    izq, der = json.loads(subprocess.run([node, "-e", js], capture_output=True, text=True, check=True).stdout)
    if not (izq[0] < 250 < der[0] and izq[1] > 250 > der[1] and izq[2] < 180 < der[2] and izq[3] > 180 > der[3]):
        fallos.append(f"«El partido»: lados cambiados {izq} {der}")
else:
    print("aviso: sin node, «El partido» no se comprueba")

for f in fallos:
    print("FALLO ·", f)
print(f"{len(fallos)} fallos")
sys.exit(1 if fallos else 0)
