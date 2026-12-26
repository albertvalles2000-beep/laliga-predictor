"""Configuración central: rutas, fuentes de datos e hiperparámetros.

La liga se elige con la variable de entorno LIGA ("1" Primera, por defecto; "2" Segunda) o con
`python -m futbol --liga 2 ...`. Cada liga tiene su propia memoria (datos, base, modelos, previas,
cuaderno) y su propio panel.
"""
import os
from pathlib import Path

LIGA = os.environ.get("LIGA", "1").strip() or "1"
SEGUNDA = LIGA == "2"
LEAGUE_NAME = "LaLiga Hypermotion (Segunda)" if SEGUNDA else "LaLiga EA Sports (Primera)"
LEAGUE_SHORT = "Segunda" if SEGUNDA else "Primera"

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "segunda" if SEGUNDA else ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
DB_PATH = DATA_DIR / "futbol.db"
REPORTS_DIR = ROOT / "reports" / "segunda" if SEGUNDA else ROOT / "reports"

# --- Fuentes -----------------------------------------------------------------
# football-data.co.uk: histórico con estadísticas (tiros, córners, tarjetas...) y cuotas.
# Se intenta primero la web oficial y, si no es accesible, un mirror en GitHub.
FD_LEAGUE_CODE = "SP2" if SEGUNDA else "SP1"
FD_URLS = [
    f"https://www.football-data.co.uk/mmz4281/{{code}}/{FD_LEAGUE_CODE}.csv",
    f"https://raw.githubusercontent.com/Nimbusglo/football-data-mirror/HEAD/data/mmz4281/{{code}}/{FD_LEAGUE_CODE}.csv",
    f"https://raw.githubusercontent.com/Juako7017/football-data-mirror/HEAD/data/{{code}}/{FD_LEAGUE_CODE}.csv",
] + ([] if SEGUNDA else ["https://raw.githubusercontent.com/huhao930422-debug/football-odds-mirror/main/data/la-liga/season-{code}.csv"])
# openfootball: calendario completo (incluye partidos futuros) y resultados de la temporada.
OPENFOOTBALL_URL = ("https://raw.githubusercontent.com/openfootball/espana/master/{season}/"
                    + ("2-liga2.txt" if SEGUNDA else "1-liga.txt"))
# ESPN: liga para resultados en vivo, alineaciones, jugadores, árbitros y noticias
ESPN_LEAGUE = "esp.2" if SEGUNDA else "esp.1"
ESPN_BASE = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{ESPN_LEAGUE}"

# Segunda: solo las 5 últimas temporadas completas (los equipos cambian mucho con ascensos y descensos)
FIRST_SEASON = 2021 if SEGUNDA else 2000          # temporada inicial a descargar. Sirve para "calentar" Elo.
FIRST_TRAIN_SEASON = 2021 if SEGUNDA else 2005    # desde aquí se entrenan los modelos
OPENFOOTBALL_FIRST = 2021 if SEGUNDA else 2012    # openfootball tiene LaLiga desde 2012-13
FIRST_PLAYER_SEASON = 2021 if SEGUNDA else 2015   # base de jugadores de ESPN
FIRST_BACKTEST_SEASON = 2022 if SEGUNDA else 2015

# Zonas de la tabla (índices 0-based sobre la clasificación ordenada): zona alta, zona media y descenso
# contado desde abajo. Primera: 4º (Champions), 7º (Europa), 18º (descenso). Segunda: 2º (ascenso
# directo), 6º (playoff), 19º (descenso).
ZONES = (1, 5, 4) if SEGUNDA else (3, 6, 3)
ZONE_NAMES = ("ascenso directo", "playoff", "descenso") if SEGUNDA else ("Champions", "Europa", "descenso")
# Lo que enseñan las clasificaciones de los paneles (cuántos equipos hay en cada zona): Primera, 4 de Champions, 2 de
# Europa y 3 de descenso; Segunda, 2 de ascenso directo, 4 de playoff y 4 de descenso. ZONES (arriba) es del modelo.
ZONAS_TABLA = (2, 4, 4) if SEGUNDA else (4, 2, 3)
# Plaza de Conference (26/12/2026, aprobada en morado): el puesto que va justo detrás de los de Europa League (el 7.º, el que
# marca ESPN). La segunda plaza de Europa League es la del campeón de Copa. En Segunda y Liga F no hay.
ZONA_CONF = 0 if SEGUNDA else 1


def es_filial(equipo: str) -> bool:
    """Filiales (Real Sociedad B, Celta B, Castilla...): juegan en Segunda pero no pueden subir a la categoría de su
    primer equipo, así que su plaza de ascenso o de playoff pasa al siguiente de la tabla."""
    import re as _re
    return bool(_re.search(r"( B| C)$|Castilla|Bilbao Athletic|Atl[eè]tic$|Madrile[ñn]o", str(equipo).strip()))

# --- Modelos -----------------------------------------------------------------
ELO_K = 20.0
ELO_HOME_ADV = 65.0
ELO_SEASON_REGRESSION = 0.25   # al cambiar de temporada, se acerca un 25% a la media
ELO_PROMOTED = 1420.0          # rating inicial de un recién ascendido sin historial

DC_HALF_LIFE_DAYS = 365        # vida media del peso temporal en Dixon-Coles
DC_WINDOW_DAYS = 3 * 365       # ventana de partidos usada para ajustar Dixon-Coles
DC_MAX_GOALS = 10

ML_RETRAIN_EVERY_WEEKS = 4     # en backtest, cada cuántas jornadas se re-entrenan los modelos ML
BLEND_LOOKBACK = 760           # nº de predicciones evaluadas recientes para aprender pesos de mezcla

# Tarea "prepartido" a mano (el botón del panel ya no existe: el prepartido se lanza solo, ver futbol/prepartidos.py)
PREPARTIDO_TRIGGER = "trig_01J1kkB2ksKXhEQeVsCBQhRK"
# Tarea "revisar" del botón de los partidos jugados: resultado, recap, autopsia, crónica y panel
REVISAR_TRIGGER = "trig_01BRrHuLcj2PdScS5nnDCeqk"
# Tarea "leer boleto" del botón de la pestaña Quiniela (lee las fotos o textos subidos y los analiza)
QUINIELA_TRIGGER = "trig_01VudQn5q2UU7o51o8kwRycg"
PANEL_URLS = {"1": "https://claude.ai/artifact/6BRH3UBEVrzesHpeF8CBYd", "2": "https://claude.ai/artifact/8impMVJBH8xbATmmEG8X2u",
              "q": "https://claude.ai/artifact/2n5rtnrdgKVNrygcYhJWQJ", "f": "https://claude.ai/artifact/D2WLo9ErCsoj71wFR5vHpD",
              "h": "https://claude.ai/artifact/W6hoLAXbx7qz45Zkb2Zet5",
              "g": "https://claude.ai/artifact/HWowkJjhjUdrPJUMKnB3WA"}          # Juegos del día
# Modo web (17/12/2026): con LAB_WEB=1 las páginas se compilan para el servidor propio y no para claude.ai. Los enlaces
# entre páginas van a rutas del dominio, Primera y Segunda salen sin Interno (la versión completa se escribe aparte en
# reports[/segunda]/interno/panel.html, igual la Quiniela con los boletos) y lo que se guardaba con claude.use va al
# almacén propio (futbol/web_api.py). Sin la variable, todo sale como siempre. Detalle en futbol/web.py.
WEB = os.environ.get("LAB_WEB", "").strip() == "1"
WEB_URLS = {"h": "/", "1": "/primera/", "2": "/segunda/", "f": "/ligaf/", "q": "/quiniela/", "g": "/juegos/"}
if WEB:
    PANEL_URLS = dict(WEB_URLS)
PANEL_URL = PANEL_URLS.get(LIGA, "")
# Aviso legal: quién publica las páginas y cómo contactar (se muestran tal cual; vacíos = texto genérico).
# También se pueden poner con las variables de entorno LAB_TITULAR y LAB_CONTACTO.
# La pestaña «Interno» y los recuentos nuestros dependen de `PANEL_UNICO` en report.py: desde el 18/12/2026 van
# aparte (False): el panel público sin ellos y el interno en reports[/segunda]/interno/, que va al artifact Interno.
TITULAR = os.environ.get("LAB_TITULAR", "")
CONTACTO = os.environ.get("LAB_CONTACTO", "")
# 17/12/2026: el aviso legal completo (futbol/legal.py) pide también NIF, domicilio y, si es sociedad, el registro;
# mientras estén vacíos, la página dice «Pendiente de completar».
NIF = os.environ.get("LAB_NIF", "")
DOMICILIO = os.environ.get("LAB_DOMICILIO", "")
REGISTRO = os.environ.get("LAB_REGISTRO", "")

# Wikimedia (Wikidata, Wikipedia y Commons) pide que cada programa se presente con un contacto; sin él frena las
# consultas desde direcciones compartidas. El usuario dio este correo para eso el 14/12/2026; solo va en estas consultas.
WIKIMEDIA_UA = "LaboratorioLaLiga/1.0 (proyecto independiente de analisis de futbol; avallesleon@outlook.es)"
