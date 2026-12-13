# Pruebas reales de tres fuentes de datos: PitchAPI, API-Football y ESPN

Hecho el domingo 13/12/2026, entre las 13:00 y las 14:45, y cerrado a las 15:15 (hora de España; en UTC, una hora menos). Las horas de este
informe van en hora de España salvo que ponga «UTC».

Cómo leerlo: en las tablas, «Sí» en la columna **Comprobado** significa que lo he visto en una respuesta real, guardada
en esta carpeta. Lo que solo dice la web de cada servicio va aparte y marcado como **«lo dice su web»**. Lo que no he
podido comprobar está en el apartado 6.

Carpeta de trabajo: `/tmp/claude-0/-home-user-laliga-predictor/823d3e32-b237-574e-8b44-72b1edc95dc5/scratchpad/apis/`
(`pitch/`, `apifootball/`, `espn/` con las respuestas y un `_log.txt` por fuente; `web/` con las páginas; `scripts/`
con lo que he usado para pedir y leer).

---

## En corto

1. **PitchAPI da mucho y gratis para Primera y Segunda**: calendario, marcador en directo con reloj al segundo, goles,
   tarjetas y cambios según caen, onces, 32 estadísticas de equipo en vivo (con xG), cifras de cada jugador, tiros uno a
   uno con coordenadas y xG, y analítica avanzada. Lo he visto funcionar en directo, también en el **Atlético–Valencia
   y el Eibar–Sporting de hoy**: el inicio salió en menos de un minuto y los goles, a los 29 y a los 35 segundos.
2. **No tiene Liga F ni Copa del Rey**, ni clasificación, plantillas, lesiones, sanciones ni cuotas. Champions, Europa
   League y Conference sí.
3. **El listado de partidos no dice cuáles están en juego**: un partido empezado sigue saliendo como `not_started` y
   sin marcador. Para el directo hay que preguntar partido a partido (`/live`).
4. **El once oficial de Segunda no llegó a tiempo**: en Primera estaba 51 minutos antes; en el Eibar–Sporting,
   `/lineups` siguió dando el once del partido anterior hasta con el balón ya rodando. Dentro de `/live` sí estaba un
   minuto antes del inicio, pero no sé desde cuándo (en un partido de la Serie B italiana llegó entre 30 y 15 minutos
   antes). ESPN lo tenía 41 minutos antes. Para el once de Segunda, PitchAPI no mejora a ESPN.
5. **Un gol anulado por el VAR salió como gol** en PitchAPI y en ESPN y luego desapareció de las dos. En una web en
   directo el marcador puede ir hacia atrás.
6. **`time_utc` es UTC de verdad**, no hora de España: el Atlético–Valencia viene a las 13:00Z, que son las 14:00 de
   aquí, y ESPN da la misma hora. Lo que confunde es la base del proyecto, cuya columna `time` va en hora del Reino
   Unido (así lo dice `futbol/ingest.py`).
7. **Calidad**: los 191 resultados de Segunda y los 157 de Primera que tiene coinciden con la base, y 5 de 5 árbitros.
   Pero le **falta un partido jugado** (Tenerife 2-2 Andorra, 2/11/2026: seis semanas después sigue como no jugado).
8. **Riesgo serio para una web comercial**: PitchAPI tiene tres meses y medio de vida pública, lo lleva una sola persona
   sin nombre ni empresa a la vista, no da garantías y no dice de dónde saca los datos; los nombres internos de sus
   campos son los de la aplicación FotMob. Sus condiciones dejan usar los datos para lo que sea, pero no garantizan que
   ellos tengan derecho a darlos.
9. **API-Football, plan gratis: sorpresa buena.** Por liga y temporada 2026 no deja, pero **por fecha de hoy, por
   partido y en directo sí**: con una sola petición salen todos los partidos del día (Primera, Segunda y **Liga F**) con
   estado, minuto, marcador y **árbitro designado**; y por partido da onces, eventos, **bajas** (lesiones y sanciones)
   y **cuotas de 9 casas**. El freno son las 100 peticiones al día y 10 por minuto.
10. **ESPN vale para el directo** de las tres ligas, sin llave: estado, minuto, marcador y goleadores en el marcador
    público, que se refresca cada pocos segundos. Los goles que cacé salieron en menos de un minuto.
11. No he podido leer la documentación ni los precios de API-Football: su web responde 403 a `curl`.

---

## 1. PitchAPI

Base `https://api.pitchapi.dev`, todo `GET` de lectura, respuesta siempre `{"data": …}` o `{"error": …}`. Plan que
tengo según la cabecera: **`X-Plan: free`**.

### 1.1 Qué da

| Qué | Comprobado | Ejemplo corto de la respuesta |
|---|---|---|
| Lista de ligas | Sí | `GET /v1/leagues` → 77 ligas. LaLiga `l_0ErfuF` (temporadas 2021/2022 a 2026/2027), LaLiga2 `l_3kyHLd` (solo 2025/2026 y 2026/2027) |
| Calendario de la temporada, con los partidos por jugar | Sí | `/v1/leagues/l_0ErfuF/matches?status=all` → 380 partidos (157 `finished`, 223 `not_started`). LaLiga2: 462 (191 y 271) |
| Solo los que faltan | Sí | `?status=upcoming` → 223; el primero, `m_00Ws6m` Atlético Madrid–Valencia `2026-12-13T13:00:00Z` |
| Partidos de un día | Sí | `/v1/date/2026-12-13?status=all` → 122 partidos de todas las ligas, con liga, equipos, hora y marcador |
| Ficha del partido | Sí | `/v1/matches/m_4NxA4l` → `"status":"finished","score_home":1,"score_away":1,"round_name":"16","referee":"Miguel Ángel Ortiz Arias","stadium":"Estadio La Cartuja de Sevilla"` |
| Marcador en directo con reloj | Sí | `/v1/matches/m_3EPg1d/live` → `"status":"started","live":true,"clock":{"period":"1H","minute":31,"display":"31'","elapsed_seconds":1867},"score_home":1,"score_away":1` |
| Goles, tarjetas y cambios en directo | Sí | `{"type":"goal","minute":31,"player":{"name":"Donyell Malen"},"score_home":1,"score_away":1}`; también `yellow_card` y `substitution` (quién entra y quién sale) |
| Estadísticas de equipo en directo | Sí | 32 cifras: posesión 52-48, `expected_goals` 1.14-0.34, tiros 2-5, a puerta, córners, pases, duelos, faltas, tarjetas… y aparte las de la primera parte |
| Estadísticas de cada jugador en directo | Sí | Frattesi en el minuto 38: nota 6,22, pases 16 de 19, 24 toques, 1 entrada, 3 duelos ganados… |
| Alineaciones previstas (hasta 48 h antes) | Sí | Deportivo–Athletic (hoy) y Espanyol–Celta (mañana): `"confirmed":false,"lineup_type":"predicted"`, 11 titulares. Para el sábado 19: vacío |
| Alineaciones oficiales antes del partido, Primera | Sí | Atlético–Valencia: a las 13:03 aún era la prevista; **a las 13:09 ya era la oficial** (`"confirmed":true`), 51 minutos antes. El mismo once que ESPN |
| Alineaciones oficiales antes del partido, Segunda | **No en `/lineups`**; en `/live`, a medias | Eibar–Sporting: `/lineups` dio `"confirmed":false,"lineup_type":"lastStarting11"` (el once del partido anterior) las 27 veces que pregunté entre las 13:03 y las 14:06; cambió a oficial entre las 14:06 y las 14:10, ya en juego. `/live` sí traía el oficial a las 13:59:32 (ver 1.8) |
| Eventos del partido acabado | Sí | `/events` → goles, tarjetas y cambios con minuto y parte: `{"event_type":"goal","minute":66,"period":"SecondHalf","player":{"name":"Isco"}}` |
| Estadísticas del partido acabado | Sí | `/stats` → 43 cifras por periodo (partido, 1.ª y 2.ª parte): `expected_goals` 2.87-1.43, tiros 23-8, córners 7-2, posesión 60-40. **También en Segunda** |
| Tiros uno a uno, con coordenadas y xG | Sí | `/shots` → Betis–Racing, 31 tiros: `"x":94.96,"y":37.72,"expected_goals":0.04,"shot_type":"Header","situation":"FromCorner","minute":2,"event_type":"Miss"`. Segunda igual (34 tiros) |
| Estadísticas por jugador | Sí | `/players` → los 42 convocados, 31 con cifras; unas 40 distintas: nota, minutos, goles, asistencias, xG, xA, pases, toques, duelos, paradas, goles evitados… **También en Segunda** |
| Jugador por partes | Sí | `/players/halves` → cada jugador con su 1.ª y su 2.ª parte |
| Momentum | Sí | `/momentum` → un valor de -100 a 100 por minuto |
| Cara a cara | Sí, con pegas | `/h2h` → Betis–Racing: 4 victorias, 1 empate, 1 derrota, y la lista de partidos (incluye el de vuelta, aún sin jugar) |
| Analítica avanzada de equipo | Sí | `/advanced` → `"ppda":7.84,"field_tilt":80.8,"xt_total":2.6389,"progressive_passes":43,"high_turnovers":26` |
| Analítica avanzada de jugador, red de pases, mapas de calor | Sí | `/advanced/players` (31 jugadores), `/advanced/network`, `/heatmaps` (rejilla 16×12) |
| Perfil de equipo y de jugador | Sí, mínimo | Equipo: nombre y escudo, nada más. Jugador: `"name":"Jan Oblak","shirt_number":"13","country_code":"SVN"` |
| Árbitro designado **antes** del partido | A medias | Primera: sí el mismo día (los cuatro de hoy: «Isidro Diaz de Mera», «Carlos Muniz», «Luis Bestard», «Alejandro Quintero»); el de mañana y el del sábado, `null`. **Segunda: `null` en los cinco de hoy** |
| Estadio antes del partido | No | `"stadium": null` en todos los que no se han jugado |
| Clasificación | No existe | `/v1/leagues/l_0ErfuF/standings` → 404 |
| Plantillas | No existe | `/v1/teams/{id}/players` → 404 |
| Lesiones y sanciones | No existe | `/v1/matches/{id}/injuries` → 404; no hay nada parecido en su lista de endpoints |
| Cuotas | No existe | `/v1/matches/{id}/odds` → 404. Su web lo dice a las claras: «no odds» |
| Liga F | No está | En España solo LaLiga y LaLiga2. La única liga femenina de las 77 es la saudí |
| Copa del Rey | No está | No hay ninguna copa nacional |
| Champions, Europa League, Conference | Sí | Están las tres. Champions comprobada: 144 partidos (108 jugados), con los de Madrid, Barça, Atlético, Betis y Villarreal |
| Directo «empujado» (SSE), avisos (webhooks), descargas masivas | No en gratis | 403 `PLAN_UPGRADE_REQUIRED` en las tres |

### 1.2 Todos los endpoints y sus parámetros

Su documento OpenAPI trae 45 operaciones. Las de datos (todas probadas, todas responden en gratis):

- `GET /v1/leagues` · `GET /v1/leagues/{id}`
- `GET /v1/leagues/{id}/matches` — parámetros `season` (p. ej. `2025/2026`) y `status` (`played` por defecto, `upcoming`, `all`)
- `GET /v1/date/{AAAA-MM-DD}` — parámetro `status` (igual)
- `GET /v1/matches/{id}` y debajo: `/live`, `/events`, `/lineups`, `/stats`, `/shots`, `/shots/{sid}`, `/momentum`,
  `/h2h`, `/players`, `/players/{pid}`, `/players/halves`, `/players/{pid}/halves`, `/players/{pid}/shots`,
  `/advanced`, `/advanced/players`, `/advanced/players/{pid}`, `/advanced/network`, `/heatmaps` (parámetro `frame`)
- `GET /v1/teams/{id}` · `GET /v1/players/{id}`
- De pago: `/v1/matches/{id}/live/stream` (Pro), `/v1/webhook-endpoints…` (8, Pro), `/v1/exports…` (10, plan Data)

Lo que pedías saber, comprobado:

- **Partidos por jugar**: `status=upcoming` o `status=all`. Sin ese parámetro solo devuelve los jugados; por eso te
  salieron 157 y todos `finished`.
- **Partidos de una fecha**: `/v1/date/2026-12-20?status=upcoming` → 74 partidos.
- **Paginación**: no hay. Devuelve la temporada entera de golpe (180 kB Primera, 217 kB Segunda).
- **Filtros**: solo `status` y `season`. Probé `from`, `to`, `round`, `limit` y `page`: **los ignora sin avisar** y
  devuelve los 380. `status=live` da error 400.
- **Jornada**: no viene en los listados; solo en la ficha de cada partido (`round_name`). Para tener las jornadas hay
  que pedir los partidos uno a uno.
- **Temporadas**: gratis, la actual y la anterior (`season=2025/2026` → 380 jugados). `2024/2025` → 403.

### 1.3 El directo, medido

Lo probé con el **Lazio–Roma** de la Serie A y el **PSV–Telstar** holandés, preguntando cada 30 segundos durante 12
minutos, y con ESPN y API-Football a la vez sobre el mismo partido.

| Hora (España) | Qué pasó |
|---|---|
| 13:02:49 | PitchAPI: 1-0, minuto 30 (reloj 1.827 s) |
| **13:02:54** | **Gol de Malen** (hora que da la narración de ESPN, segundo 1.838 del partido) |
| 13:02:54 | ESPN, marcador público: todavía 1-0 |
| **13:03:23** | **PitchAPI ya da 1-1** con el goleador y el minuto 31: **29 segundos** después |
| 13:03:55 | ESPN ya da 1-1 con «Goal - Header 31' Donyell Malen» (mi consulta anterior era de un minuto antes) |
| 13:07:46 | API-Football (`live=all`): 1-1, minuto 35, con los dos goles |

- **Estados**: `not_started`, `started`, `finished`. Dentro de `started`, el periodo va en `clock.period`: `1H`, `HT`,
  `2H`. Vistos los tres.
- **Minuto**: sí, y además los segundos jugados (`elapsed_seconds`), el añadido (`added`) y un texto listo para
  pintar (`display`: `31'`, `45+1'`, `HT`). Ojo: su minuto es el ya cumplido (a los 30:50 dice 30); ESPN y la tele
  dicen 31.
- **Frescura**: cada respuesta dice de cuándo es (`fetched_at`, `age_seconds`). En juego, entre 0 y 11 segundos; en el
  descanso y antes de empezar refresca cada minuto. Cuando no llega a tiempo sirve lo último con `"stale": true` (lo
  vi cinco veces en 97 respuestas en juego, siempre con 10-11 segundos). En un partido acabado o lejano también pone
  `"stale": true`, sin edad.
- **Estadísticas en vivo**: el xG y los tiros se iban moviendo de una consulta a otra (xG de la Roma 0.34 → 0.51 →
  0.67).
- **Solo `/live` se entera del directo**: con el Lazio–Roma en el minuto 28, `/v1/date/2026-12-13?status=all` lo daba
  como `not_started` y sin marcador, y lo mismo los demás empezados. La ficha `/v1/matches/{id}` igual: en el 45+3',
  con 1-2 en `/live`, seguía diciendo `not_started` y marcador vacío; y lo mismo la del Eibar–Sporting en el minuto
  12 (`not_started`, sin marcador, sin árbitro y sin estadio). No hay ningún endpoint de «partidos en juego»
  (`/v1/live` → 404). Hay que llamar a `/live` de cada partido a partir de su hora: 10 partidos cada 30 segundos son
  20 peticiones por minuto, dentro del tope de 60.
- **Pide no preguntar más de una vez cada 10 segundos** por partido (lo dice su documentación; también dice que esa
  ruta es la única que «les cuesta una llamada al proveedor por petición»).
- **Final del partido** (Kocaelispor 2-1 Gençlerbirliği, liga turca, seguido minuto a minuto): a las 13:26:58 iba por
  el 90+5'; a las 13:27:57 `/live` ya decía `finished`. El listado del día y la ficha tardaron algo más: a las 13:29:54
  aún no lo daban por jugado y a las **13:31:52 ya estaba todo** (resultado en el listado, estadio, cifras de los
  jugadores y hasta la analítica avanzada). Unos cuatro minutos desde el pitido.

LaLiga y LaLiga2 en directo, con el Atlético–Valencia y el Eibar–Sporting de las 14:00: apartado 1.8.

### 1.4 Planes, precios y límites

Comprobado en las cabeceras: `X-Plan: free`, `X-Quota-Limit: 15000`, `X-Quota-Remaining` (baja de uno en uno),
`X-Quota-Reset` (segundos que faltan), `X-Archive-From: 2021`. No hay cabeceras `X-Ratelimit-*`.

| Plan | Precio (lo dice su web) | Qué incluye (lo dice su web) | Comprobado |
|---|---|---|---|
| Free | 0 € | 15.000 peticiones al día, 600 por minuto, 60 por minuto en `/live`. Las 77 ligas y todos los endpoints de datos. Temporada actual y la anterior | El tope de 15.000 y lo de las dos temporadas, sí. Los topes por minuto, no los he forzado |
| Pro | 4,99 €/mes + IVA | Archivo desde 2021, sin tope diario, 2.400 por minuto, 600 en `/live`, directo empujado (SSE), webhooks (partido acabado, once confirmado, aplazamiento), servidor MCP, correo en 2 días hábiles | Que en gratis da 403, sí |
| Data | 9,99 €/mes + IVA | Lo de Pro más descargas masivas (16 conjuntos, NDJSON o Parquet, 25 al día) | Que en gratis da 403, sí |

- El cupo diario **se reinicia a las 02:00 de España** (01:00 UTC) según la cabecera `X-Quota-Reset`; su documentación
  dice 00:00 UTC.
- Las peticiones a rutas que no existen también gastan cupo.
- Pagar **no desbloquea datos nuevos** para lo nuestro: ni Liga F, ni cuotas, ni clasificación. Solo archivo antiguo,
  volumen y el directo empujado.

### 1.5 Condiciones de uso comercial y quién está detrás

**Lo dice su web** (página de condiciones, «Last updated: 11 December 2026», anteayer):

- «Use the API for anything you like. That includes commercial products, internal tools, research, publishing, and
  redistributing the data we return, with or without attribution.» Sin restricción de uso, sin obligación de citarlos.
- Pero también: «We compile and derive the data ourselves. **We claim no ownership over third-party competition data
  that may be contained in it**», «The API is provided "as is"», sin promesa de disponibilidad ni de que un campo, un
  endpoint o una liga sigan existiendo.
- «PitchAPI is not affiliated with any league, club or competition.» «Independently run and self-funded… the API, the
  documentation and the support inbox are **the same person**.» No sale ningún nombre, empresa ni dirección. El cobro
  va por Stripe y el contacto, por GitHub.

Es decir: te dejan enseñar los datos en una web de pago o con publicidad, pero **no te garantizan que ellos tengan
licencia** de esos datos. Si un día el dueño de los datos reclama, el permiso de PitchAPI no te cubre.

**Desde cuándo** (comprobado en registros públicos): la primera entrada de su registro de cambios es del 31/8/2026; el
paquete de Python salió el 4/9/2026 y el de npm el 24/10/2026. **El directo existe desde el 14/11/2026** (un mes) y
los planes de pago son aún más recientes. En septiembre retiraron 26 ligas, las rehicieron «con otro proveedor de
eventos» y **les cambiaron los identificadores** (lo cuenta su registro de cambios); LaLiga y LaLiga2 no estaban entre
ellas.

**De dónde salen los datos** (deducción mía, no lo dicen): los nombres internos son los de la aplicación FotMob, con
sus mismas erratas y claves de traducción: `BallPossesion`, `big_chance_missed_title`, `matchstats.headers.tackles`,
`rating_title`, `lastStarting11`, `fractionWithPercentage`. Su propio documento llama a ese último «the source's own
label». Y los ejemplos de su documentación usan como escudos `leagues/47.webp`, `teams/8456.webp` y
`teams/10260.webp`, que son los números de FotMob para la Premier, el City y el United. No he consultado FotMob para
confirmarlo (lo tengo prohibido); lo doy como indicio fuerte, no como hecho. Si es así, usar PitchAPI en una web
comercial es usar datos de FotMob por persona interpuesta.

### 1.6 Calidad: comparación con tu base

**Resultados de Segunda** (`data/segunda/futbol.db`, temporada 2026-27). No me quedé en 10: comparé **todos**.

- 191 partidos acabados en PitchAPI: **191 de 191 con el mismo marcador** que la base.
- La base tiene 192 jugados. El que falta: **Tenerife–Andorra, jornada 12, 2/11/2026**. En tu base, 2-2; en ESPN,
  2-2 y «Full Time» (13.097 espectadores). En PitchAPI (`m_0pqafD`) sigue `not_started`, sin marcador, seis semanas
  después. Es el único partido con fecha pasada y sin jugar de las dos ligas.

Diez al azar, tal cual salen:

| Fecha | PitchAPI | Base |
|---|---|---|
| 25/9 | Girona 2-0 Albacete | Girona 2-0 Albacete (J7) |
| 27/9 | Burgos CF 1-0 Eldense | Burgos 1-0 Eldense (J7) |
| 5/12 | Tenerife 1-1 Eldense | Tenerife 1-1 Eldense (J17) |
| 12/9 | Girona 1-2 Castellón | Girona 1-2 Castellón (J5) |
| 28/11 | Real Valladolid 3-1 Real Sociedad B | Valladolid 3-1 Real Sociedad B (J16) |
| 19/9 | Eldense 1-2 Eibar | Eldense 1-2 Eibar (J6) |
| 29/11 | Almería 1-0 Sporting Gijón | Almería 1-0 Sporting Gijón (J16) |
| 5/9 | AD Ceuta FC 0-2 Celta Fortuna | Ceuta 0-2 Celta B (J4) |
| 19/9 | FC Andorra 1-3 Sporting Gijón | Andorra 1-3 Sporting Gijón (J6) |
| 28/11 | Eldense 3-2 Girona | Eldense 3-2 Girona (J16) |

**Resultados de Primera**: 157 de 157 iguales, ninguno de más ni de menos.

**Árbitros de Primera** (PitchAPI frente a la columna `referee` de tu base): 5 de 5.

| Partido | PitchAPI | Base |
|---|---|---|
| Sevilla 6-1 Málaga (7/12) | Francisco José Hernández Maeso | Hernández Maeso |
| Atlético 5-6 Betis (6/12) | Adrián Cordero Vega | Cordero Vega |
| Getafe 0-3 Valencia (6/12) | Manuel Jesús Orellana Cid | Orellana Cid |
| Athletic 1-1 Real Madrid (6/12) | Víctor García Verdura | García Verdura |
| Osasuna 2-0 Elche (6/12) | Mateo Busquets Ferrer | Busquets Ferrer |

Los cuatro de hoy que da antes del partido (Díaz de Mera, Muñiz, Bestard y Quintero) coinciden con los que da API-Football.

**Estadísticas**: Betis–Racing (tiros 23-8, a puerta 6-4, córners 7-2, amarillas 0-1, faltas 6-5) y Las Palmas–Celta
Fortuna en Segunda (tiros 17-17, a puerta 4-4, córners 6-6, amarillas 2-3, faltas 8-19) salen **idénticas** a las de tu
base. xG: Tenerife–Eldense 1.17-1.28 (igual que la base); Atlético–Betis 3.21-1.85 (la base, 3.35-1.84).

**La hora**: en los 348 partidos jugados, `time_utc` cuadra con tu base si la base va en hora del Reino Unido (igual en
invierno, una hora menos en verano). No viene en hora de España.

**Nombres de equipo** distintos de los tuyos: «Celta Fortuna» (Celta B), «AD Ceuta FC», «FC Andorra», «Burgos CF»,
«Real Valladolid», «Atlético Madrid», «Deportivo Alavés», «Racing Santander», «Deportivo A Coruña», «Celta Vigo».

### 1.7 Problemas vistos

1. **Un partido jugado que no tiene** (Tenerife–Andorra). Con un 0,3 % de fallos no puede ser la única fuente de
   resultados.
2. **Ni el listado ni la ficha marcan los partidos en juego** (salen `not_started` y sin marcador hasta unos minutos
   después del final). Solo `/live`.
3. **Los filtros que no conoce los ignora** en vez de dar error.
4. **Segunda sin árbitro antes del partido**, y Primera solo el mismo día. Sin estadio antes de jugar.
5. **Las alineaciones previstas no miran las bajas**: a las 13:03 daba de titular en el Atlético a Julián Álvarez,
   que está lesionado (API-Football lo tenía de baja) y luego no entró ni en el banquillo.
6. **El once oficial recién publicado venía incompleto**: a las 13:09 el Valencia tenía los 11 titulares pero el
   banquillo vacío (ESPN ya daba 12 suplentes).
7. **Dos formatos para lo mismo**: en `/live` los eventos son `type: "yellow_card"`, traen la asistencia y el marcador
   *después* del gol; en `/events` son `event_type: "yellowcard"`, no traen asistencia y el marcador es el de *antes*
   del gol (en los dos partidos que miré, el primer gol sale con 0-0).
8. **Pequeñas chapuzas**: la asistencia viene como `"assist by Gustav Isaksen"` dentro del nombre; hay una clave que es
   un texto de traducción sin resolver (`matchstats.headers.tackles`); la amarilla a un entrenador sale como un evento
   de jugador más; `position_id` casi siempre `null`.
9. **Horas de relleno** en lo que LaLiga aún no ha fijado: 13:00Z o 14:00Z en Primera y 00:00Z en Segunda (242 de los
   271 que faltan). Solo son fiables las de las próximas tres semanas.
10. **En Segunda la analítica avanzada viene recortada**: `xag`, `xg_chain` y `xg_buildup` a `null`.
11. **Cara a cara** sin escudos (`image_url: null`) y mezclando el partido que aún no se ha jugado.
12. **Proyecto joven y de una sola persona**, sin garantías, que ya ha cambiado identificadores una vez.
13. **En Segunda, `/lineups` no dio el once oficial hasta después del saque** (ver 1.8). Y mientras tanto no enseña
    una previsión, sino el once del partido anterior: el del Eibar llevaba cuatro titulares que hoy no lo eran y el del
    Sporting, tres.
14. **Un gol anulado desaparece sin dejar rastro**: el evento se borra de la lista y el marcador vuelve atrás. No hay
    un tipo de evento para el VAR ni para el gol anulado (tampoco en su documentación).

### 1.8 LaLiga y LaLiga2 en directo: Atlético–Valencia y Eibar–Sporting (14:00)

Seguí los dos desde las 13:59:30 hasta las 14:07:40, preguntando a `/live` cada 30 segundos, y a ESPN cada minuto
(Primera) y cada dos (Segunda). Los dos empezaron y los dos salieron en directo.

**El inicio**

| | Atlético–Valencia (Primera) | Eibar–Sporting (Segunda) |
|---|---|---|
| Saque real | 14:01:54 (lo da ESPN en `keyEvents`) | hacia las 14:01:14 (calculado: PitchAPI daba 41 s jugados a las 14:01:55) |
| PitchAPI, última respuesta `not_started` | pedida a las 14:02:02 (dato de las 14:01:18) | pedida a las 14:01:33 (dato de las 14:00:53) |
| PitchAPI, primera `started` | pedida a las 14:02:32: `1H`, `0'`, 30 s jugados | pedida a las 14:02:03: `1H`, `0'`, 41 s jugados |
| ESPN, primera `STATUS_FIRST_HALF` | 14:02:33 (un minuto antes, `STATUS_SCHEDULED`) | 14:02:03 (dos minutos antes, `STATUS_SCHEDULED`) |

- Las dos fuentes dieron el partido por empezado **menos de un minuto después del saque**. Antes de empezar, PitchAPI
  renueva el dato de `/live` una vez por minuto (me llegó con entre 10 y 49 segundos de edad), así que el inicio puede
  tardar hasta un minuto en verse; una vez en juego, de 0 a 11 segundos.
- El reloj de PitchAPI cuadra con ESPN: 30 segundos jugados a las 14:02:30 dan un saque a las 14:02:00, y ESPN dice
  14:01:54.
- Segunda trae lo mismo que Primera: reloj al segundo, 31 estadísticas de equipo (32 en Primera) con xG desde el
  minuto 1, cifras por jugador y quién está en el campo (`on_pitch`).

**Un gol que anuló el VAR** (Danjuma, minuto 5, fuera de juego)

| Hora | Qué |
|---|---|
| 14:06:18 | Remate de Danjuma (hora de la narración de ESPN) |
| 14:06:28 | PitchAPI, dato de esa hora: 0-0 |
| **14:06:53** | PitchAPI: **0-1**, con `{"type":"goal","minute":5,"player":{"name":"Arnaut Danjuma"},"assist":{"name":"assist by José Gayà"}}`. **35 segundos** después del remate |
| 14:07:10 | El árbitro lo anula (narración de ESPN: «VAR Decision: No Goal») |
| 14:07:27 | PitchAPI sigue en 0-1, y ya suma al Valencia 1 tiro y 0,37 de xG |
| 14:07:32 | ESPN, marcador público: 0-1 con «Goal 5' Arnaut Danjuma» (a las 14:06:33 aún 0-0) |
| 14:10:26 | PitchAPI: 0-0, lista de eventos vacía, 0 tiros |
| 14:10:32 | ESPN: 0-0 y sin detalles; en su narración sí queda «GOAL OVERTURNED BY VAR» |

Las dos lo dieron como gol y las dos lo quitaron. No sé el segundo exacto en que lo quitó cada una: dejé de preguntar
a las 14:07:40 y volví a mirar a las 14:10:30. Lo que sí sé es que 17 segundos después de la decisión PitchAPI aún lo
daba, y ESPN 22 segundos después. Para la web: un gol recién aparecido no es definitivo; el marcador hay que pintarlo
con lo último que diga la fuente, aunque baje.

**El once de Segunda**

- **Primera** (Atlético–Valencia): `/lineups` pasó de previsto a oficial entre las 13:03:43 y las 13:09:10. A las
  13:03:43 `/live` aún no traía onces.
- **Segunda** (Eibar–Sporting): pregunté a `/lineups` 27 veces entre las 13:03 y las 14:06 y siempre devolvió lo mismo:
  `"confirmed": false, "lineup_type": "lastStarting11"`. A las 14:06:01, con cinco minutos de partido, seguía igual; a
  las 14:09:55 ya era `"confirmed": true`.
- En cambio **`/live` del mismo partido ya traía el once oficial** (`"confirmed": true`, el mismo que ESPN) en mi
  primera consulta, a las 13:59:32. No le pregunté antes, así que **no sé desde qué hora lo tenía**.
- ESPN tenía ese once a las 13:18:51 (41 minutos antes); a las 13:09:45 todavía no.
- **No parece cosa de un solo partido.** Lo miré también en una segunda división de fuera, el Cremonese–Carrarese de
  la Serie B italiana (15:00): a las 14:30, media hora antes, ESPN ya daba los dos onces oficiales y PitchAPI no los
  tenía en ninguno de los dos sitios (`/live` sin onces; `/lineups` con el once del partido anterior, que en el
  Cremonese tenía cuatro titulares distintos). A las 14:45, un cuarto de hora antes, `/live` ya traía los dos onces
  oficiales (`"confirmed": true`, los mismos que ESPN). O sea, en ese partido llegó a `/live` entre 30 y 15 minutos
  antes del inicio.

Para el prepartido de 50 minutos antes esto importa: en Primera PitchAPI llega a tiempo (por poco); en Segunda, con
`/lineups` no, y con `/live` no lo he comprobado a esa hora, aunque lo de la Serie B apunta a que tampoco. Se comprueba
con una sola llamada a `/v1/matches/{id}/live` 50 minutos antes de cualquier partido de Segunda (hoy quedan el
Granada–Girona de las 16:15, `m_2tBfgh`, y los de las 18:30 y las 21:00). Con lo visto, **para el once de Segunda
PitchAPI no mejora a ESPN**.

---

## 2. API-Football (api-sports.io, plan gratis)

Base `https://v3.football.api-sports.io`. Cabeceras vistas: `X-Ratelimit-Requests-Limit: 100` (al día),
`X-Ratelimit-Limit: 10` (por minuto). No he llamado a `/status`.

### 2.1 Identificadores y cobertura (una petición: `GET /leagues?country=Spain`, 39 competiciones)

| Competición | id | Temporadas |
|---|---|---|
| La Liga | **140** | 2010-2026 |
| Segunda División | **141** | 2016-2026 |
| Primera División Femenina | **142** | 2016-2026 |
| Copa del Rey | **143** | 2018-2026 |
| Además | | Supercopa 556, Copa de la Reina 1248, Supercopa Femenina 1058, Primera RFEF 435 y 436, Segunda RFEF 875-879 |

Bloque `coverage` de la temporada **2026** (la más reciente), tal cual:

| | Eventos | Onces | Estad. de partido | Estad. de jugador | Clasificación | Jugadores | Goleadores | Lesiones | Predicciones | Cuotas |
|---|---|---|---|---|---|---|---|---|---|---|
| La Liga (140) | sí | sí | sí | sí | sí | sí | sí | **sí** | sí | sí |
| Segunda (141) | sí | sí | sí | sí | sí | sí | sí | **no** | sí | sí |
| Liga F (142) | sí | sí | **no** | **no** | sí | **no** | **no** | no | sí | sí |
| Copa del Rey (143) | sí | sí | sí | sí | no | sí | sí | no | sí | sí |

(En Segunda, lesiones «no» en 2024 y 2026 y «sí» en 2025. En Liga F, las estadísticas eran «sí» en 2024 y «no» desde 2025.)

### 2.2 Qué da

| Qué | Comprobado | Ejemplo corto de la respuesta |
|---|---|---|
| **Todos los partidos de hoy, de todas las ligas, en una petición** | Sí | `GET /fixtures?date=2026-12-13` → 838 partidos (817 kB). Atlético–Valencia `NS`; en Liga F, Granada 0-0 Athletic `2H 51'` |
| **Árbitro designado antes del partido** (Primera, Segunda y Liga F) | Sí | Atlético–Valencia «Isidro Diaz de Mera Escuderos»; Eibar–Sporting «Morales Moreno Pablo»; Granada–Girona «Daniel Palencia Caballero»; Liga F «Gonzalez Gonzalez, Zulema» |
| Partidos en juego | Sí | `GET /fixtures?live=all` → 146 partidos con estado (`1H`, `HT`, `2H`, `ET`), minuto, marcador y eventos. Lazio 1-1 Roma `1H 35'`, goles de Noslin (4') y Malen (31') |
| Partido de hoy completo (eventos y onces) | Sí | `GET /fixtures?id=1573668` (Liga F en juego) → amarilla 46' Blanca Muñoz, dos onces 4-4-2 con entrenador; estadísticas y jugadores vacíos, como avisa la cobertura |
| **Bajas de un partido de hoy** (lesiones y sanciones) | Sí | `GET /injuries?fixture=1570483` → Atlético: J. Alvarez (pie), A. Baena (ingle), A. Lookman (rodilla), A. Sorloth (gemelo); Valencia: S. Canos (cruzado), A. Dieng (isquios), D. Lopez (rodilla), J. Vazquez (muscular) |
| **Cuotas de un partido de hoy** | Sí | `GET /odds?fixture=1570483` → 9 casas: Bet365 (102 mercados), William Hill, Pinnacle, Betfair, Marathonbet, 1xBet, Betano, BetVictor, SBO. 1X2 Bet365 1.42 / 4.75 / 6.50. Última actualización 08:48 UTC |
| Lista de casas | Sí | `GET /odds/bookmakers` → 33, entre ellas Bet365, Bwin, William Hill, Betfair, Pinnacle, Unibet, 888Sport, Betway, Betsson, Betano |
| Jornada de una temporada permitida | Sí | `GET /fixtures?league=141&season=2024&round=Regular Season - 20` → 11 partidos con árbitro, estadio y descanso |
| Segunda 2024: eventos | Sí | Zaragoza 2-3 Oviedo: 24 eventos (5 goles, 1 penalti fallado, 8 amarillas, 10 cambios) con minuto, jugador y motivo de la tarjeta |
| Segunda 2024: onces | Sí | 4-4-2 y 4-1-3-2, entrenadores, 11 + 11/12 suplentes, posición en la rejilla |
| **Segunda 2024: estadísticas de partido** | Sí | 16 cifras: tiros 21-15, a puerta 10-5, córners 3-5, faltas 15-21, posesión 46%-54%, pases 392-460… |
| **Segunda 2024: xG** | **No hay** | `"expected_goals": null` y `"goals_prevented": null` |
| **Segunda 2024: estadísticas por jugador** | Sí | 45 jugadores, 30 con nota: minutos 89, nota 6.9, pases 39, entradas 3, duelos 13 (6 ganados), regates, faltas, tarjetas |
| **Segunda 2024: lesiones** | **No hay** | `GET /injuries?league=141&season=2024` → 0 resultados |
| Primera 2024: lo mismo, más xG y VAR | Sí | Real Madrid 4-1 Las Palmas: `expected_goals` 5.90-1.16; 21 eventos, con 3 goles anulados por el VAR |
| Primera 2024: bajas de un partido | Sí | 9 bajas: Camavinga (muscular), Carvajal (rodilla), Militão (rodilla), Modrić («Yellow Cards», o sea, sanción)… |
| Temporada 2026 por liga | **No** en gratis | (Lo tenías ya.) «Free plans do not have access to this season, try from 2022 to 2024» |
| Varios partidos a la vez (`ids=`) | **No** en gratis | «Free plans do not have access to the Ids parameter.» |

### 2.3 Lo importante: qué deja el plan gratis con la temporada actual

Por **liga y temporada 2026** no deja. Pero **por fecha de hoy, por identificador de partido y en directo sí**, y eso
incluye onces, eventos, bajas y cuotas de los partidos de hoy. No sé hasta qué fechas llega (ver apartado 6).

Con 100 peticiones al día no da para seguir un partido minuto a minuto (dos horas a una por minuto ya son 120), pero sí
para lo que ninguna de las otras dos da: **árbitros del día en una petición**, **bajas** y **cuotas** por partido, y
**la Liga F** con onces y eventos.

Las bajas del Atlético–Valencia cuadran con la convocatoria real: ninguno de los ocho está en el once ni en el
banquillo que dan ESPN y PitchAPI. Tu `data/bajas.json` solo tenía a dos de ellos (Lookman y Dieng).

### 2.4 Precios, límites y condiciones

**No he podido leer su documentación ni su página de precios**: `www.api-football.com` y `api-sports.io` responden 403
a `curl` (la pantalla «Just a moment…» de Cloudflare). Lo dejé ahí.

- **Comprobado en las cabeceras**: 100 peticiones al día y 10 por minuto en gratis. El tope por minuto es real: a la
  undécima seguida me devolvió 429.
- **Sin comprobar, de terceros**: la página de comparación de PitchAPI («checked December 2026») dice Pro 16 $/mes con
  7.500 peticiones al día, Ultra 26 $ con 75.000 y Mega 36 $ con 150.000; el listado de RapidAPI que sale en el
  buscador dice 19, 29 y 39 $. Las dos coinciden en los cupos y en que **ningún plan esconde endpoints**: pagar da
  volumen y la temporada actual por liga.
- **Cada cuánto actualiza el directo, y condiciones de uso comercial**: no lo he podido leer. De las cuotas solo sé lo
  que vi: la respuesta de las 13:08 llevaba `update` de las 09:48, o sea que antes del partido no se refrescan al
  minuto.

### 2.5 Problemas vistos

1. 100 peticiones al día y 10 por minuto: se acaban enseguida.
2. La respuesta por fecha pesa 817 kB porque trae el mundo entero; no se puede filtrar por liga sin `season`.
3. Segunda: sin xG y sin lesiones. Liga F: sin estadísticas ni cifras de jugador desde 2025.
4. Los nombres de árbitro vienen en formatos distintos según la liga («Morales Moreno Pablo», «Gonzalez Gonzalez,
   Zulema», «Isidro Diaz de Mera Escuderos»).
5. En el partido de Liga F en juego faltaba el identificador de alguna jugadora (`"id": null`) y los `periods` venían
   vacíos.
6. El contador de peticiones restantes de la cabecera no es fiable al momento: me dio 99, 98, 97, otra vez 99, y bajó
   de 94 a 90 con una sola petición.

---

## 3. ESPN (sin llave; ya la usa el proyecto)

Marcador público: `https://site.api.espn.com/apis/site/v2/sports/soccer/{liga}/scoreboard`, con `esp.1`, `esp.2`,
`esp.w.1` (las tres responden) y cualquier otra (`ita.1`…). Detalle: `…/{liga}/summary?event={id}`.

### 3.1 Qué da para el directo

| Qué | Comprobado | Campo y ejemplo |
|---|---|---|
| Estado | Sí | `events[].status.type`: `name` = `STATUS_SCHEDULED` / `STATUS_FIRST_HALF` / `STATUS_HALFTIME` / `STATUS_SECOND_HALF` / `STATUS_FULL_TIME`; `state` = `pre` / `in` / `post`; `completed` |
| Minuto | Sí | `status.displayClock` = `"32'"` (o `"45'+6'"`), `status.clock` = 1920.0 (segundos, pero avanza de 60 en 60), `status.period` = 1 |
| Marcador | Sí | `competitions[0].competitors[].score` = `"1"` (texto; en un partido sin empezar pone `"0"`, no vacío) |
| Goleadores y tarjetas | Sí | `competitions[0].details[]`: `{"type":{"text":"Goal - Header"},"clock":{"value":1838.0,"displayValue":"31'"},"scoringPlay":true,"penaltyKick":false,"ownGoal":false,"athletesInvolved":[{"displayName":"Donyell Malen"}]}`; con `yellowCard` y `redCard` para las tarjetas |
| Estadísticas básicas en el propio marcador | Sí | `competitors[].statistics`: posesión 48.4, tiros 2, a puerta 1, córners 1, faltas 6 |
| Hora real de cada jugada | Sí | En `summary`, `commentary[].play.wallclock` = `2026-12-13T12:02:54Z` para el gol, y `keyEvents[]` (saque inicial 11:32:16Z) |
| Estadísticas completas en vivo | Sí | `summary.boxscore.teams[].statistics`: 28 cifras (tiros, pases, centros, entradas, despejes…). Sin xG |
| Onces y cifras de jugador en vivo | Sí | `summary.rosters[]`: formación, 11 titulares, y por jugador tiros, faltas, tarjetas, paradas |
| Once oficial antes del partido | Sí | Atlético–Valencia a las 13:09 (51 min antes): los dos onces y los suplentes. Eibar–Sporting (Segunda): a las 13:09 todavía vacío, **a las 13:18 ya estaba** (41 min antes), y era el que luego jugó |
| **Liga F en directo** | Sí | `esp.w.1`: Granada 0-0 Athletic `STATUS_SECOND_HALF 51'`; en `summary`, onces 4-4-2, posesión 40.9-59.1, tiros 7-8. Narración casi vacía (1 línea) |
| Clasificación, cuotas, noticias | Sí | Dentro de `summary`: `standings`, `odds` (solo DraftKings, formato americano: «ATM -260») |

### 3.2 Cada cuánto cambia

- La respuesta lleva `cache-control: max-age` de entre 1 y 10 segundos: se puede preguntar cada 10-15 segundos y la
  respuesta es nueva.
- El minuto del marcador avanza de uno en uno (`clock` 1740 → 1800 → 1860 → 1920 en consultas separadas un minuto).
- El gol de Malen (13:02:54) no estaba a las 13:02:54 y sí a las 13:03:55: **menos de 61 segundos** (no afiné más
  porque preguntaba cada minuto).
- La **narración escrita va más lenta**: a las 13:08:28 la última línea era de las 13:05:52 (dos minutos y medio
  atrás). Para el marcador hay que usar `scoreboard`, no la narración.
- Vi el estado pasar un momento de `STATUS_FIRST_HALF` a `STATUS_IN_PROGRESS` y volver: conviene mirar `state == "in"`.
- **Primera y Segunda de hoy** (detalle en 1.8): el Atlético–Valencia pasó de `STATUS_SCHEDULED` a `STATUS_FIRST_HALF`
  entre las 14:01:33 y las 14:02:33 (saque a las 14:01:54), y el Eibar–Sporting entre las 14:00:03 y las 14:02:03.
- **El gol anulado** de Danjuma salió en el marcador (0-1, con su línea en `details`) y a los tres minutos ya no
  estaba: marcador 0-0 y `details` vacío. En `summary` queda escrito en la narración («GOAL OVERTURNED BY VAR», «VAR
  Decision: No Goal») y en `keyEvents` como «Start Delay» y «End Delay».

### 3.3 Problemas vistos

1. Es una API sin documentar y sin condiciones para terceros: puede cambiar sin avisar, y no he comprobado qué permite
   para uso comercial.
2. Sin xG ni tiros con coordenadas.
3. En Segunda el once llega más justo que en Primera: 51 minutos antes no estaba y 41 minutos antes sí (no afiné
   más). Para un prepartido a 50 minutos puede no estar todavía.
4. En Liga F la narración es mínima; el resto (onces, estadísticas, marcador) sí está.

---

## 4. Las tres sobre el mismo partido

Lazio–Roma, mismas consultas en el mismo minuto:

| Hora (España) | PitchAPI | ESPN | API-Football |
|---|---|---|---|
| 13:01 | 1-0, `28'` (1.707 s) | 1-0, `29'` | — |
| 13:03:23-13:03:55 | 1-1, gol de Malen `31'` | 1-1, gol de Malen `31'` | — |
| 13:07:30-13:08:01 | 1-1, `35'` (2.108 s) | 1-1, `36'` | 1-1, `35'` |

Las tres van a la par (diferencias de menos de un minuto). Árbitro del Atlético–Valencia: el mismo en PitchAPI y en
API-Football. Once del Atlético: el mismo en PitchAPI y en ESPN. En el Atlético–Valencia y el Eibar–Sporting, PitchAPI
y ESPN dieron el inicio y el gol (luego anulado) con menos de un minuto de diferencia entre sí (apartado 1.8); a
API-Football no le pregunté durante esos dos partidos porque ya había gastado mis 15 peticiones.

| | PitchAPI | API-Football gratis | ESPN |
|---|---|---|---|
| Primera y Segunda | sí | sí (hoy y por partido) | sí |
| Liga F | **no** | sí (sin estadísticas) | sí |
| Copa del Rey | **no** | sí | sí (`esp.copa_del_rey`, ya la usa el proyecto; hoy no la he llamado) |
| Marcador en directo | sí, partido a partido | sí, pero 100 al día | sí |
| xG | sí, tiro a tiro, también Segunda | solo Primera, por equipo | no |
| Bajas | no | sí en Primera | no |
| Cuotas | no | sí, 9 casas | solo DraftKings |
| Árbitro antes del partido | Primera, el mismo día | Primera, Segunda y Liga F | no viene (ni en el marcador ni en `summary`) |
| Once oficial antes del partido | Primera, 51 min antes. Segunda: en `/lineups` no; en `/live`, visto 1 min antes | no lo probé antes de un partido (sí en uno de Liga F en juego) | Primera, 51 min antes. Segunda, 41 min antes |
| Clasificación | no | no en gratis para 2026 | sí |

---

## 5. Peticiones gastadas

| Fuente | Peticiones | Tope que tenía | Detalle |
|---|---|---|---|
| **PitchAPI** | **247** | 250 | 231 con respuesta 200; 11 con 404 (nueve rutas que no existen y dos de analítica aún sin datos); 4 con 403 (tres de pago y una temporada antigua); 1 con 400. Cabecera al acabar: `X-Quota-Remaining: 14740` de 15.000. Antes de mi primera petición ya había 14 gastadas por otro |
| **API-Football** | **15** | 15 | 13 con datos, 1 rechazada por el plan (`ids=`) y 1 con 429 por el tope de 10 por minuto. La última cabecera decía que quedaban 87 de 100 |
| **ESPN** | **38** | 40 | Todas con 200: 31 marcadores y 7 fichas de partido |

Lo demás, fuera de las tres API:

- `pitchapi.dev`: unas 14 páginas (documentación, precios, condiciones, registro de cambios, comparativa y el OpenAPI).
- `www.api-football.com`: 6 páginas, las 6 con 403. Las lancé de una vez, antes de ver la primera respuesta; debí
  parar a la segunda. `api-sports.io`: 2, las dos con 403. No insistí más.
- PyPI 1 y npm 1 (fechas de los paquetes de PitchAPI). GitHub 1 (403, cortada por esta sesión). Registro del dominio
  1 (sin respuesta). Dos búsquedas web.
- No he creado cuentas ni tareas, no he llamado a `/status` y no he tocado el repositorio (solo lo he leído).

Las horas de este informe son las del reloj de mi máquina, que coincide al segundo con la cabecera `date` de ESPN.

---

## 6. Lo que no he podido comprobar

**PitchAPI**

- **Desde qué hora tiene `/live` el once oficial de Segunda.** Sé que un minuto antes del inicio estaba y que
  `/lineups` no lo dio hasta después. No sé si 50 minutos antes ya está; en el único partido de otra segunda división
  que miré (Serie B) no estaba 30 minutos antes y sí 15 minutos antes.
- En qué momento exacto quita un gol anulado: entre 17 segundos y tres minutos después de la decisión.
- El final de un partido de LaLiga o LaLiga2 y lo que tarda en pasar al listado: lo medí en uno de la liga turca
  (cuatro minutos). El descanso lo vi en la Serie A.
- Roja, penalti, gol en propia puerta y prórroga en directo: no cayó ninguno en lo que seguí. Vi goles, amarillas y
  cambios.
- Los topes por minuto (600 en general, 60 en `/live`): no los forcé.
- Lo de pago (directo empujado, webhooks, descargas, archivo anterior a 2025/2026): solo vi el 403.
- De dónde saca los datos y con qué derecho. Lo de FotMob es un indicio mío; no lo he consultado.
- Quién lo lleva. No sale en su web; el registro del dominio no me respondió y la consulta a GitHub la cortó esta
  sesión (403).
- Europa League y Conference: están en la lista de ligas, pero no pedí sus partidos. La Champions sí.
- La temporada 2025/2026 de Segunda: la lista dice que la tiene; no la pedí.

**API-Football**

- **Documentación, precios y condiciones de uso comercial**: su web no me dejó entrar. Los precios que doy son de
  terceros.
- **Cada cuánto refresca el directo**: hice una sola consulta en vivo.
- **Hasta qué fechas deja pedir por fecha el plan gratis**: hoy sí; el día 19 no lo sé, porque esa petición chocó con
  el tope por minuto, no con el plan.
- Con cuántos días de antelación publica el árbitro (hoy estaban los de hoy).
- Onces y estadísticas de un partido de Primera o Segunda de hoy: los vi en uno de Liga F en juego y en los de 2024.
- Cuotas de un partido de Segunda o de Liga F, y cuotas de 2024: no las pedí. Tampoco predicciones, clasificación ni
  goleadores.
- `/status`: no la llamé.

**ESPN**

- Qué permite para uso comercial. No tiene condiciones publicadas para esta API.
- La hora exacta a la que llega el once de Segunda (entre 51 y 41 minutos antes).
- Cuánto tardó en quitar el gol anulado (menos de tres minutos).
- La Copa del Rey no la llamé hoy.
