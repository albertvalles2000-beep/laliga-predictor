"""Configuración central: rutas, fuentes de datos e hiperparámetros."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
DB_PATH = DATA_DIR / "futbol.db"
REPORTS_DIR = ROOT / "reports"

# --- Fuentes -----------------------------------------------------------------
# football-data.co.uk: histórico con estadísticas (tiros, córners, tarjetas...) y cuotas.
# Se intenta primero la web oficial y, si no es accesible, un mirror en GitHub.
FD_LEAGUE_CODE = "SP1"
FD_URLS = [
    "https://www.football-data.co.uk/mmz4281/{code}/SP1.csv",
    "https://raw.githubusercontent.com/Nimbusglo/football-data-mirror/HEAD/data/mmz4281/{code}/SP1.csv",
    "https://raw.githubusercontent.com/Juako7017/football-data-mirror/HEAD/data/{code}/SP1.csv",
    "https://raw.githubusercontent.com/huhao930422-debug/football-odds-mirror/main/data/la-liga/season-{code}.csv",
]
# openfootball: calendario completo (incluye partidos futuros) y resultados de la temporada.
OPENFOOTBALL_URL = "https://raw.githubusercontent.com/openfootball/espana/master/{season}/1-liga.txt"

FIRST_SEASON = 2000          # temporada inicial a descargar (2000-01). Sirve para "calentar" Elo.
FIRST_TRAIN_SEASON = 2005    # desde aquí hay estadísticas de tiros fiables para entrenar modelos.
OPENFOOTBALL_FIRST = 2012    # openfootball tiene LaLiga desde 2012-13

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

# Tarea "prepartido" que dispara el botón de cada partido del panel (fire_trigger)
PREPARTIDO_TRIGGER = "trig_01J1kkB2ksKXhEQeVsCBQhRK"
PANEL_URL = "https://claude.ai/artifact/6BRH3UBEVrzesHpeF8CBYd"
