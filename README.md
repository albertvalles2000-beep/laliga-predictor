# Laboratorio LaLiga ⚽ — predicción de partidos de fútbol

Plataforma para predecir partidos de Primera División que **aprende de sus aciertos y errores**.
Cada partido se analiza con todo lo que se sabe antes del pitido inicial y cada predicción se
guarda de forma inmutable para compararla luego con el resultado real.

## Qué predice

**312 pronósticos por partido** (131 mercados), cada uno con su probabilidad y su cuota justa:

| Grupo | Mercados |
|---|---|
| Resultado | 1X2, doble oportunidad, empate no válido, margen de victoria, hándicaps ±1,5 / ±2,5 |
| Goles | total ±0,5 … ±5,5, goles exactos, par/impar, ambos marcan, goles de cada equipo, portería a cero, gana sin encajar |
| Mitades | resultado al descanso, 2ª parte, descanso/final, goles por mitad, ambos marcan por mitad, mitad con más goles, marca/gana en ambas partes |
| Marcador | resultado exacto (0-0 … 4-4 y otros) |
| Crear apuesta | gana y ambos marcan, gana y +1,5/+2,5, doble oportunidad y ±goles, ambos marcan y +2,5… |
| Córners, tarjetas, tiros a puerta, tiros | totales y por equipo con varias líneas, quién tendrá más |
| Faltas, roja | faltas totales, habrá tarjeta roja |

Y además, en cada jornada:

- **Mercados más seguros** de cada partido: alta probabilidad *y* fiabilidad demostrada en el histórico.
- **Combinadas en cuatro escalones de riesgo con cuota creciente**: muy conservadora (1,5-2,0),
  conservadora (2,0-2,5), equilibrada (2,5-3,2) y ambiciosa (3,2-4,0); en cada tramo, la más probable.
  - **De un solo partido** (en cada ficha, tipo «crear apuesta»): probabilidad conjunta exacta sobre la
    rejilla de marcadores por mitades para goles/resultado/mitades (la correlación cuenta) y como mucho una
    selección de córners, tarjetas, tiros y faltas (tratadas como independientes); sin patas contenidas en
    otra; cuota estimada con margen del 10 %. Backtest (4.314 partidos por perfil): 60,6→61,4 %,
    45,5→46,5 %, 36,1→36,7 %, 28,6→30,3 % (esperado→real).
  - **De varios partidos** (una selección por partido): 60,6→62,0 %, 46,4→46,9 %, 37,3→36,5 %, 29,7→30,1 %.
- **Simples con valor** con cuota real 2-4: donde nuestra probabilidad supera a la de la cuota.
- **Proyección de la temporada** (campeón, top 4, descenso).

Una sola regla por selección calcula la probabilidad **y** liquida la apuesta con el resultado
real, así que la predicción y el recap son siempre coherentes.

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

1. **Pronósticos inmutables**: cada versión se guarda con su hora de emisión. En el recap solo
   cuenta la última emitida **antes** del inicio del partido.
2. **Recap**: tras la jornada se liquidan los 312 pronósticos de cada partido y todas las
   recomendaciones (✓ / ✗ / anulada), con el beneficio por unidad.
3. **Calibración por mercado**: si en un mercado el modelo dice 70 % y se cumple el 64 %, aprende
   la corrección y la aplica al siguiente pronóstico de ese mercado.
4. **Fiabilidad**: los "más seguros" priorizan lo que históricamente se cumple en ese mercado y
   tramo de probabilidad, no solo lo que el modelo cree.
5. **Modelo frente a mercado**: aprende cuánto fiarse de sus probabilidades frente a las de las
   cuotas (el mercado es el rival a batir) y combina ambas.
6. **Mezcla de modelos** (Dixon-Coles vs ML) y **re-entrenamiento** con los datos nuevos.

El **backtest walk-forward** simula todo esto desde 2015/16: cada jornada se predice
usando solo lo ocurrido antes, como si fuera en vivo.

## El analista: jugadores, estilos, duelos y previas razonadas

**Base de datos de jugadores (ESPN, 2015-16 en adelante, 128.000 actuaciones):** por jugador y partido,
minutos, posición, faltas cometidas y recibidas, tarjetas, tiros, tiros a puerta, goles y asistencias; por
equipo, posesión, pases, precisión, centros, juego directo, entradas, despejes y formación.

Con ello, y siempre con datos anteriores a cada partido (`analysis.py`):
- **Perfil de cada jugador** por 90 minutos, con contracción hacia la media de su posición.
- **Estilo de cada equipo** (últimos ~10 partidos) y lo que concede al rival.
- **Lectura del once:** fuerza ofensiva frente a la habitual, rotaciones, titulares habituales ausentes,
  defensa de 5, cambio de sistema, faltas y tarjetas que suman los titulares.
- **Duelos por banda:** atacantes de una banda (faltas que provocan) contra los defensores rivales de esa
  banda (faltas y amarillas que cometen).
- **Motivación:** puntos sobre el 4º, el 7º y el descenso, jornadas restantes; derbis.

Validado por mercado (elección en 2022-24, confirmación en 2024-26): faltas -5,3 % de error, tiros a
puerta -1,2 %, tarjetas -0,7/-0,8 % (las del visitante, con los duelos por banda), córners -0,4/-0,7 %,
+2,5 goles -0,5 %. En 1X2 no mejora y no se usa.

**Mercados de jugador** (`player_markets.py`): verá tarjeta, marcará, al menos un tiro a puerta, para cada
titular. Mejoran al cálculo ingenuo (-1,2 %, -2,5 %, -1,9 % de error) y se calibran con la última temporada.

**Previas razonadas** (`analyst.py`):
1. `python -m futbol dossier <equipo|todos>` reúne el expediente: modelo y mercado (con movimiento de
   cuotas), forma, motivación, calendario, clima, estilos, once, duelos, jugadores clave, cara a cara,
   noticias y lecciones del cuaderno.
2. Claude escribe la previa con **tesis comprobables** (`{"texto","stat","op","valor","confianza"}`) y la
   guarda sellada: `python -m futbol analisis <equipo> previa.json`.
3. `python -m futbol autopsia` comprueba cada tesis con la estadística real (incluidas las de jugadores) y
   mide la calibración de la confianza.
4. Las lecciones se apuntan con `python -m futbol leccion "..."` en `data/cuaderno.md` y entran en el
   siguiente dossier.

## Entorno del partido

| Información | Fuente | Uso |
|---|---|---|
| Árbitro de cada partido (97 % desde 2000) | BDFutbol | Variables de árbitro (tarjetas, faltas, % victorias locales) en los modelos de tarjetas, faltas y rojas |
| Árbitro designado de la próxima jornada | Noticias de la designación (lo registra el pre-partido) | `python -m futbol arbitro "Valencia" "Alberola Rojas"` |
| Calendario real en todas las competiciones | ESPN (Liga, Champions, Europa, Conference, Copa, Supercopa) | Descanso real, carga de partidos, Europa antes/después, km de viaje; en córners, tarjetas y faltas |
| Distancia de viaje | Geocodificación de Open-Meteo | km del visitante y km en 14 días |
| Clima a la hora del partido | Open-Meteo (histórico y previsión) | Se muestra en el panel; se completa poco a poco (cupo diario gratuito) |
| Noticias de la semana | Marca (RSS por equipo) y ESPN | Panel + señales (lesión, sanción, entrenador…); el pre-partido registra bajas confirmadas |

Cada bloque entra solo en los modelos donde mejora fuera de muestra (entreno 2005-22, prueba
2022-26): el árbitro mejora tarjetas (-1,3 %) y faltas (-2,9 %); el calendario mejora córners;
ninguno mejora 1X2 ni goles, así que ahí no se usan. Fuentes descartadas por prohibir el acceso
automático: Google News, LaLiga (robots.txt), Transfermarkt, FBref, AS, BeSoccer; Understat ya
no publica los datos en sus páginas públicas.

## Previas selladas

Cada predicción en vivo se sella con una huella SHA-256 de su contenido exacto (pronósticos y
recomendaciones) en `data/seals.jsonl`, que se sube a GitHub en el mismo momento: el commit fija
una fecha externa. `python -m futbol verificar` recalcula todas las huellas; si alguien cambiara
una sola probabilidad después, aparecería como MODIFICADA. (Idea adoptada de la versión de Codex,
tras compararlas: en los mismos 1.597 partidos este motor es más preciso en todos los mercados
comparables y mezclar las probabilidades de Codex no aporta nada, pero su rigor de validación
y sus perfiles de combinada sí mejoraban esta herramienta.)

## Alineaciones y bajas

**Automático (ESPN):** cuando se publica el once confirmado (~1 h antes), el sistema detecta qué
titulares habituales (≥60 % de titularidades en los últimos 10 partidos) no salen de inicio y los
convierte en bajas. Se activa con el botón **Prepartido** de cada partido en el panel, con
`python -m futbol prepartido --partido "Valencia"`, o en cualquier predicción para los partidos que
empiezan en las próximas 3 horas. ESPN también aporta los resultados y estadísticas al terminar cada
partido (football-data tarda días). ESPN no publica el árbitro de LaLiga.

**Manual** (lesiones conocidas antes de que salga el once):

```bash
python -m futbol bajas add "Real Madrid" "Mbappé" DEL clave   # POR/DEF/MED/DEL · clave/titular/rotacion
python -m futbol prepartido --horas 3                          # recalcula lo que empieza pronto
```

El ajuste por baja es heurístico (efecto típico de la literatura) hasta tener histórico de
alineaciones suficiente para estimarlo.

## Archivo, crónicas y evolución

- **Archivo** (`python -m futbol archivo`): todos los partidos jugados desde el inicio del backtest, con las ~312
  predicciones previas y si se cumplieron, la estadística esperada frente a la real y una lectura global automática
  («cómo esperábamos el partido y cómo fue»). El panel lo carga por temporadas (`reports/archivo/*.json`).
- **Crónicas** (`python -m futbol cronica "<Local - Visitante>" <json>`): lectura global escrita tras el partido,
  comparando el planteamiento de la previa con lo que pasó; veredicto acertada / parcial / errada.
- **¿Estamos mejorando?**: error (Brier) jornada a jornada frente a las tres temporadas anteriores, por familia de
  mercado, calibración y acierto de las tesis.
- **Peso de lo reciente**: Dixon-Coles con vida media de 1 año; LightGBM con 5 años (2 en más/menos 2,5). Validado
  2023-26: acortarlo empeora casi todos los mercados, porque lo reciente ya entra por las variables (forma, Elo, estilo,
  once, bajas).

## Automatización

- **Actualización** programada lunes y jueves a las 9:42 (Europe/Madrid): `update` + panel.
- **Botón Prepartido** del panel: dispara una tarea que ejecuta `prepartido --partido` y republica el panel.
- **Memoria**: `data/store/*.parquet` (predicciones, catálogo liquidado, recomendaciones, calibración)
  se sube a GitHub tras cada ejecución; en un entorno nuevo la base se reconstruye sola.

## Segunda División

El mismo sistema funciona para LaLiga Hypermotion con `--liga 2` delante de cualquier comando
(o la variable de entorno `LIGA=2`):

```bash
python -m futbol --liga 2 ingest
python -m futbol --liga 2 backtest
python -m futbol --liga 2 prepartido --partido Zaragoza
```

- Memoria separada en `data/segunda/` (base, modelos, previas, crónicas, cuaderno, cuotas bet365) y panel propio
  en `reports/segunda/`. El selector Primera / Segunda de la cabecera enlaza los dos paneles.
- Solo las 5 últimas temporadas (2021-22 en adelante): los equipos cambian mucho con ascensos y descensos.
- Zonas de la tabla propias: ascenso directo (2º), playoff (6º) y descenso (19º).
- Árbitros desde los resúmenes de ESPN (BDFutbol no los publica para Segunda).
- Jornada de cada partido desde el calendario oficial que publica BDFutbol (los aplazados conservan su jornada y
  salen marcados como «aplazado»); si no se puede leer, se estima con los partidos jugados de cada equipo.
- Filiales (Celta B, Real Sociedad B, Villarreal B) y Racing de Ferrol se distinguen de los primeros equipos.

## Uso

```bash
pip install -r requirements.txt

python -m futbol ingest                 # datos, horarios y cuotas actuales
python -m futbol backtest --desde 2015  # simulación histórica (~25 min)
python -m futbol predict                # próximos 10 días: seguros, combinadas y valor
python -m futbol predict --cuota-min 2 --cuota-max 4
python -m futbol mercados "Barcelona"   # los 312 pronósticos de un partido
python -m futbol prepartido --horas 3   # tras confirmarse alineaciones/bajas
python -m futbol recap                  # qué se acertó y qué no
python -m futbol update                 # ciclo completo: datos → recap → re-aprender → predecir
python -m futbol report                 # panel HTML en reports/panel.html
python -m futbol verificar              # comprueba que ninguna previa sellada se ha modificado
```

Rutina recomendada: `update` el lunes/martes y el jueves (tras cada jornada), `bajas` +
`prepartido` el día de partido.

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
  ml.py         LightGBM: 1X2, goles, ambos marcan y estadísticas por equipo
  markets.py    catálogo de 131 mercados: probabilidad y liquidación con la misma regla
  learning.py   liquidación, calibración por mercado y fiabilidad histórica
  picks.py      más seguros, combinadas en rango de cuota, simples con valor
  recap.py      liquidación de recomendaciones, recap y desvíos
  bajas.py      bajas/alineaciones y su efecto en los goles esperados
  engine.py     mezcla adaptativa, backtest, predicción en vivo, simulación
  evaluate.py   métricas, calibración, comparación con el mercado
  report.py     panel HTML
  cli.py        línea de comandos
data/futbol.db  partidos, predicciones, pesos aprendidos
```

## Siguientes pasos

- **Árbitros**: añadir una fuente con la designación arbitral (p. ej. scraping de la RFEF o de
  BDFutbol) para activar las variables de árbitro, clave sobre todo en tarjetas.
- **Árbitro**: buscar una fuente que publique la designación arbitral de LaLiga.
- **Competiciones europeas y Copa**: para medir mejor el cansancio y las rotaciones.
- **Más ligas**: el diseño sirve para cualquier liga de football-data.co.uk.
- **Más cuotas**: córners/tarjetas reales para medir valor también en esos mercados.
