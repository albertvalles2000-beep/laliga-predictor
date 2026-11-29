# Laboratorio LaLiga ⚽ — predicción de partidos de fútbol

Plataforma para predecir partidos de Primera División que **aprende de sus aciertos y errores**.
Cada partido se analiza con todo lo que se sabe antes del pitido inicial y cada predicción se
guarda de forma inmutable para compararla luego con el resultado real.

## Qué predice

Para cada partido:

| Mercado | Modelo |
|---|---|
| 1X2 (local / empate / visitante) | Dixon-Coles + ML, mezclados |
| Más/menos 2,5 goles, ambos marcan | Dixon-Coles + ML, mezclados |
| Más/menos 1,5 y 3,5, goles esperados, marcador exacto | Dixon-Coles |
| Córners y tarjetas esperados (y líneas ±) | ML (regresión Poisson) |
| Proyección de la temporada (campeón, top 4, descenso) | Monte Carlo con Dixon-Coles |

## Qué tiene en cuenta (variables pre-partido)

Todas se calculan **solo con información anterior al partido** (no hay fuga de datos del futuro):

- **Fuerza**: rating Elo (con ventaja local, multiplicador por diferencia de goles y regresión
  entre temporadas), ratings de ataque/defensa Dixon-Coles con peso temporal.
- **Cómo vienen los equipos**: puntos, goles, tiros, tiros a puerta, xG, córners, tarjetas y faltas
  de los últimos 5 y 10 partidos; medias exponenciales; forma como local/visitante; rachas
  (invicto, sin ganar, marcando); tendencia del Elo; eficacia de cara a puerta y % de paradas
  (indicadores de suerte que tienden a regresar a la media); dureza de los rivales recientes.
- **Partidos anteriores y siguientes**: días de descanso, días hasta el próximo partido,
  fuerza del rival anterior y del siguiente (posibles rotaciones), partidos en los últimos 14 días.
- **Contexto de temporada**: posición en la tabla, puntos y diferencia de goles por partido,
  recién ascendido, jornada, mes.
- **Cara a cara**: puntos y diferencia de goles en los últimos 6 enfrentamientos.
- **Árbitro**: tarjetas, faltas, goles y % de victorias locales en sus partidos. *El código ya lo
  soporta, pero las fuentes actuales no publican el árbitro de LaLiga* (ver "Siguientes pasos").

## Cómo aprende

1. **Predicciones inmutables**: cada predicción se guarda en SQLite con su fecha de emisión.
2. **Evaluación**: cuando llegan resultados, se comparan con lo predicho: log-loss, Brier,
   RPS, % de acierto y calibración. También contra el **mercado de apuestas**, que es la
   referencia más exigente.
3. **Mezcla adaptativa**: los pesos entre Dixon-Coles y ML se reajustan en cada mercado según
   cuál ha acertado más en las últimas ~760 predicciones (unas dos temporadas).
4. **Re-entrenamiento** con los datos nuevos; los partidos recientes pesan más.
5. **Análisis de errores**: lista de las mayores sorpresas para detectar qué variable falta.

El **backtest walk-forward** simula todo esto desde 2015/16: cada jornada se predice
usando solo lo ocurrido antes, como si fuera en vivo.

## Uso

```bash
pip install -r requirements.txt

python -m futbol ingest               # descarga/actualiza datos
python -m futbol backtest --desde 2015 # simulación histórica (~20 min)
python -m futbol predict --dias 10    # predicciones de los próximos 10 días
python -m futbol simulate             # proyección de la temporada
python -m futbol update               # ciclo completo: datos → evaluar → re-aprender → predecir
python -m futbol evaluate --kind live # cómo van las predicciones en vivo
python -m futbol report               # panel HTML en reports/panel.html
```

Lo ideal es ejecutar `update` dos veces por semana (tras cada jornada).

## Fuentes de datos

- **football-data.co.uk** (web oficial o mirrors en GitHub): resultados, descanso, tiros, tiros
  a puerta, faltas, córners, tarjetas, cuotas de apertura y cierre desde 2000; xG desde 2026/27.
- **openfootball/espana**: calendario completo, incluidos los partidos futuros. Las jornadas que
  LaLiga aún no ha horariado llevan una fecha provisional (domingo), así que el descanso de esos
  partidos es aproximado hasta que se fije el horario.

## Estructura

```
futbol/
  config.py     rutas, fuentes e hiperparámetros
  teams.py      normalización de nombres de equipos
  ingest.py     descarga y unificación de fuentes
  features.py   variables pre-partido (Elo, forma, calendario, H2H, árbitro…)
  dc.py         modelo Dixon-Coles (matriz de marcadores)
  ml.py         LightGBM: 1X2, goles, ambos marcan, córners, tarjetas
  engine.py     mezcla adaptativa, backtest, predicción en vivo, simulación
  evaluate.py   métricas, calibración, comparación con el mercado
  report.py     panel HTML
  cli.py        línea de comandos
data/futbol.db  partidos, predicciones, pesos aprendidos
```

## Siguientes pasos

- **Árbitros**: añadir una fuente con la designación arbitral (p. ej. scraping de la RFEF o de
  BDFutbol) para activar las variables de árbitro, clave sobre todo en tarjetas.
- **Alineaciones y bajas**: lesiones, sanciones y once titular (la mayor fuente de información
  que falta).
- **Competiciones europeas y Copa**: para medir mejor el cansancio y las rotaciones.
- **Más ligas**: el diseño sirve para cualquier liga de football-data.co.uk.
- **Cuotas en vivo**: usarlas como variable y buscar *value bets* donde el modelo discrepa del mercado.
