# Proveedores de datos de fútbol para la web comercial del Laboratorio

Estudio hecho el 13 de diciembre de 2026 leyendo las páginas públicas de cada proveedor. No se ha creado ninguna cuenta ni se ha hecho ninguna llamada con llave.

## Cómo leer este informe

- **Leído hoy en la página oficial**: lleva su enlace. Es lo que dice la página, no una prueba de que el dato llegue bien.
- **Por buscador o por terceros**: se dice cada vez. Vale como pista, no como condición contractual.
- **«No publicado»**: el proveedor no da el precio o el dato en sus páginas públicas. No se ha estimado.
- Tres sitios han cerrado el paso dos veces y se han dejado: `api-football.com` y `api-sports.io` (Cloudflare, 403), `statsperform.com` (403) y `rfef.es` (403). `footystats.org/terms` también dio 403. EUR-Lex respondió vacío (202).

## 1. Lo más importante, en corto

1. **Ningún proveedor barato da los seis puntos.** Cuotas de casas españolas, lesiones con fecha de vuelta y datos avanzados de Liga F salen de sitios distintos.
2. **Cuotas de casas con licencia española (.es)**: solo dos fuentes las ofrecen de forma expresa. odds-api.io tiene 25 casas `.es` desde 49 £ al mes por dos casas, sin plan gratis. BSD (Bzzoiro) tiene nueve casas `.es` en su plan de 5 $ al mes. The Odds API no tiene región España.
3. **Datos avanzados de Segunda**: PitchAPI (gratis, tiro a tiro con xG) y BSD (gratis). **De Liga F**: solo BSD dice tenerlos completos; PitchAPI no cubre Liga F.
4. **Lesiones con fecha de vuelta**: nadie la garantiza. Lo más cercano es el dato «sidelined» de Sportmonks, que tiene fecha de inicio y de fin. Las demás dan tipo de lesión y estado, sin fecha.
5. **Derecho a enseñar**: PitchAPI, BALLDONTLIE, The Odds API, odds-api.io y BSD lo permiten por escrito en web comercial; TheSportsDB, con su plan de 20 $. Sportmonks y Soccerdata tienen cláusulas que obligan a preguntar antes. Ninguno da derechos sobre escudos, fotos ni marcas de LaLiga.
6. **Dos proveedores baratos (PitchAPI y BSD) son muy nuevos** y no dicen de dónde sacan los datos. Sus condiciones permiten el uso comercial, pero el riesgo de procedencia y de que cierren es real.
7. **Ley española**: desde el 5 de diciembre de 2026 las webs de afiliados tienen que enseñar los nuevos avisos obligatorios en un formato concreto (ver apartado 5). Y el artículo 27 del Real Decreto 958/2020 afecta a quien publica pronósticos y firma con una casa: choca con la regla de no enseñar recuentos de aciertos. Las dos cosas van al abogado.

## 2. Tabla comparativa

Leyenda: **Sí**, **Parcial**, **No**, **?** = la página no lo dice o no se ha podido leer. Ligas: 1ª = Primera, 2ª = Segunda, F = Liga F.

| Proveedor | Ligas | 1. Directo | 2. Cuotas previas | 3. Lesiones y sanciones | 4. Avanzadas 2ª y F | 5. Árbitro y onces probables | 6. Uso comercial y atribución | Precio y límites | ¿Gratis vale esta temporada? |
|---|---|---|---|---|---|---|---|---|---|
| **API-Football** (no leído directo) | 1ª y 2ª sí; F ? | Sí; 15 s según terceros | Sí, previas en todos los planes; casas ? | Sí, sin fecha de vuelta confirmada | Estadísticas por partido; xG ? | Onces sí; árbitro ? | ? (no leído) | Gratis 100/día; Pro 19 $, 7.500/día; Ultra 29 $, 75.000/día; Mega 39 $, 150.000/día | No (ya comprobado por vosotros) |
| **PitchAPI** | 1ª y 2ª; F no | Sí; sondeo 60/min gratis, envío continuo en Pro; frecuencia no publicada | No | No | 2ª sí, tiro a tiro con xG y coordenadas; F no | Onces probables y confirmados; árbitro no | Sí por escrito; sin atribución | Gratis 15.000/día; Pro 4,99 €; Data 9,99 € (más IVA) | Sí (actual y anterior) |
| **football-data.org** | 1ª gratis; 2ª desde 49 €; F no | Sí de pago (12 €); frecuencia no publicada | Solo 1X2, extra de 15 € | No | No (extra de estadísticas básicas, 15 €) | Onces desde 29 €; árbitro ? | No lo prohíbe; atribución obligatoria | 0 / 12 / 29 / 49 / 99 / 199 €; 10 a 120 peticiones por minuto | Sí para 1ª, con marcador retrasado |
| **Sportmonks** | 1ª y 2ª; F ? | Sí; «menos de 15 segundos» | Sí con extra; 50+ casas, cuáles ? | Sí, con fecha de inicio y de fin | xG de 2ª por equipo y jugador (extra), no por tiro; F ? | Árbitro sí; onces probables solo desde Growth | Dudoso: un solo dominio y cláusulas restrictivas; preguntar | Starter 29 € (5 ligas); Growth 99 €; Pro 249 €; extras de 15 a 129 € | No (gratis solo Dinamarca y Escocia) |
| **The Odds API** | 1ª y 2ª; F no | Marcador cada 30 s aprox. | Sí: 1X2, hándicap, totales, ambos marcan, córners, tarjetas; sin región España | No | No | No | Sí por escrito; sin atribución | Gratis 500 créditos al mes; 30 $ (20.000); 59 $ (100.000); 119 $; 249 $ | Sí |
| **odds-api.io** | 1ª seguro; 2ª y F ? | Marcador y reloj por WebSocket (extra) | Sí: 25 casas `.es` | No | No | No | Sí por escrito; no revender | Solo 49 £ (2 casas); 99 £ (5); 179 £ (10); 229 £ (15); 5.000/hora | No hay plan gratis |
| **TheSportsDB** | 1ª, 2ª ? y F (básico) | Sí de pago, cada 2 minutos | No | No | No | No | Comercial exige plan de 20 $; sin atribución | 0 / 9 / 20 $ al mes; 30 a 120 por minuto | Solo para pruebas |
| **SportsDataIO** | ? | Sí | Sí | Sí | ? | ? | Sí con licencia; atribución obligatoria | No publicado (licencia a medida) | No (prueba con datos falseados) |
| **Goalserve** | ? (dice «300+ ligas» en cuotas) | Sí; estadísticas cada 20 s | Sí, 20+ casas, refresco 30 s | ? | Estadísticas en vivo por jugador; xG ? | Árbitro sí; onces 45-60 min antes | ? | 150 a 550 $ al mes por paquete | Prueba de 30 días |
| **LiveScore API** | 1ª y 2ª; F no | Sí; frecuencia no publicada | Sí desde 11 €; casas ? | No | Estadísticas básicas desde 26 € | Onces desde 26 €; árbitro ? | Pensado para webs y apps; escudos no comerciales | 11 / 26 / 69 / 190 € al mes; 14.500 a 100.000 al día | Prueba de 14 días |
| **BALLDONTLIE** | Solo 1ª | Sí, «tiempo real» | Sí, pero casas de EE. UU. | Tipo y estado, sin fecha | No (solo 1ª) | Árbitro sí; onces sí | Sí por escrito; sin atribución | 0 / 9,99 / 39,99 $ por liga; 299,99 $ todo | Solo equipos y clasificación |
| **Soccerdata API** (ahora StatPal) | 1ª y 2ª; F no | Sí | Cuotas sin nombre de casa | Sí, lesionados y sancionados | No | Onces probables sí; árbitro ? | Sus condiciones prohíben el uso comercial sin permiso | 0 (75/día) / 14 / 29 / 79 $; StatPal 29 y 129 $ | 75 peticiones al día |
| **FootyStats API** | 1ª, 2ª y F | No (estadísticas) | ? | No | Medias por equipo (xG, córners, tarjetas); no por tiro | ? | ? (condiciones no leídas) | 29,99 / 69,99 / 389,99 £ al mes | No (solo Premier, temporadas viejas) |
| **BSD (Bzzoiro)** — añadido | 1ª, 2ª y F | Sí; caché de 30 s | Gratis: cuota media; 5 $: casa a casa, nueve `.es`, cada 15 min | Bajas por partido, sin fecha | Sí: mapa de tiros con xG en 2ª y F | Árbitro sí; once oficial 1 h antes | Sí por escrito; no revender | Gratis 7.500/día; 5 $; cuotas en tiempo real 50 $ | Sí |
| **Sportradar** | Todas | Sí | Sí | Sí | Sí | Sí | Con contrato | No publicado | Prueba no comercial de 30 días |
| **Stats Perform / Opta** | Oficial de LaLiga | Sí | Sí | ? | Sí | Sí | Con contrato | No publicado | No |
| **Understat / FBref** | Sin API | — | — | — | — | — | No | — | — |
| **LaLiga / RFEF** | Sin API pública | — | — | Actas (ya las usáis) | — | Designaciones en rfef.es | Web de LaLiga: solo uso personal | — | — |

## 3. Ficha de cada proveedor

### API-Football / API-Sports

No se ha podido leer ninguna página suya: `api-football.com` y `api-sports.io` devuelven 403 de Cloudflare a lectores automáticos. Todo lo de abajo viene de fragmentos del buscador sobre sus páginas o de terceros.

- **Precios** (fragmento de su guía oficial para principiantes): Pro 19 $ al mes con 7.500 peticiones al día, Ultra 29 $ con 75.000, Mega 39 $ con 150.000. Gratis, 100 al día. Otra guía suya (la de NFL) da 15, 25 y 35 $, y la página comparativa de PitchAPI dice 16 $: hay que mirar el precio en el panel.
- **Plan gratis**: «todos los endpoints»; lo que cambia es el volumen y «el rango histórico». Vosotros ya habéis visto que no deja la temporada en curso.
- **Contenido** (fragmento de su web): más de 1.000 ligas, directo, eventos, onces, jugadores, cuotas previas, estadísticas, lesiones. La frecuencia del directo es «indicativa»; un blog de la competencia (Highlightly) dice 15 segundos.
- **Condiciones** (fragmento): cuentas individuales; prohibido tener varias para ampliar el plan gratis; algunos datos «pueden estar sujetos a derechos o restricciones comerciales de terceros». Uso comercial, atribución y logotipos: no leídos.
- **Liga F, casas de las cuotas, fecha de vuelta en lesiones, árbitro**: sin confirmar. Lo resolverán las llamadas reales del compañero.
- Enlaces: https://www.api-football.com/pricing · https://www.api-football.com/terms · https://www.api-football.com/news/post/how-to-get-started-with-api-football-the-complete-beginners-guide

### PitchAPI

Leído hoy. Condiciones actualizadas el 11 de diciembre de 2026.

- **Cobertura**: 77 ligas. LaLiga y LaLiga2 sí. Liga F no (la única liga femenina que aparece es la saudí).
- **Datos**: tiros con coordenadas y xG, onces probables y confirmados, estadísticas de partido y por jugador (también por mitades), eventos, impulso del partido, redes de pase y 88 métricas. Sin cuotas, sin lesiones y sin árbitro.
- **Directo**: una instantánea con marcador, tarjetas, cambios y el once en el campo. Gratis se sondea (60 por minuto); en Pro se recibe sin sondear. No dice cada cuánto refresca, pero la respuesta trae la antigüedad del dato.
- **Planes**: Gratis, 15.000 peticiones al día, temporada actual y la anterior, todas las ligas y todos los endpoints de datos. Pro, 4,99 € al mes más IVA, sin tope diario, archivo desde 2021, envío en directo, avisos y servidor MCP. Data, 9,99 €, añade descargas masivas.
- **Condiciones**: «Use the API for anything you like. That includes commercial products». Permite redistribuir «con o sin atribución». «We compile and derive the data ourselves». Se da «tal cual», sin garantía de que un endpoint o una liga sigan existiendo.
- **Pega**: es un servicio nuevo, sin fuente declarada y sin historial. Sirve, pero no conviene que la web dependa solo de él.
- Enlaces: https://pitchapi.dev · https://pitchapi.dev/pricing · https://pitchapi.dev/terms · https://pitchapi.dev/leagues · https://pitchapi.dev/llms.txt

### football-data.org

Leído hoy. Condiciones en vigor desde el 1 de junio de 2018.

- **Cobertura**: Primera en el plan gratis. Segunda entra en el nivel de 49 €. Liga F no está.
- **Planes** (euros al mes): Gratis, 10 peticiones por minuto, 12 competiciones, marcador retrasado. 12 €, marcador en directo. 29 €, añade onces, goleadores, tarjetas y plantillas. Standard 49 € (30 competiciones, 60 por minuto). Advanced 99 €. Pro 199 €.
- **Extras** de 15 € cada uno: cuotas (solo 1X2 previo) y estadísticas (córners, faltas, posesión, tiros, tarjetas).
- **Condiciones**: atribución obligatoria con la frase «Football data provided by the Football-Data.org API». Al darse de baja no se pueden seguir mostrando los datos. Los escudos y fotos necesitan permiso de su dueño.
- No da lesiones, xG ni frecuencia del directo.
- Enlaces: https://www.football-data.org/pricing · https://www.football-data.org/coverage · https://www.football-data.org/client/register · https://docs.football-data.org/general/v4/policies.html

### Sportmonks

Leído hoy. Condiciones sin fecha visible.

- **Planes** (euros al mes; entre paréntesis, pagando el año): Starter 29 (24), cinco ligas a elegir, 2.000 llamadas por entidad y hora. Growth 99 (79), 30 ligas. Pro 249 (199), 120 ligas. Enterprise a medida. Todos traen las mismas funciones; cambia el número de ligas. Prueba de 14 días con tarjeta.
- **Plan gratis**: solo la liga danesa y la escocesa. No sirve para España.
- **Extras**: lote de cuotas y predicciones (la página enseña 24 € y 15 € con «ahorra un 20 %», sin dejar claro cuál vale), lote de xG e índice de presión (29 € y 24 €), cuotas premium 129 €, liga extra 4 €, histórico 29 € una vez. Onces probables, solo desde Growth.
- **Incluido en todos**: directo, eventos, onces, estadísticas, árbitro, «injury and suspension updates».
- **Lesiones**: el dato «sidelined» tiene fecha de inicio y de fin (la de fin puede venir vacía si sigue de baja), partidos perdidos y tipo. Es lo más parecido a una fecha de vuelta que se ha encontrado. Visto en su documentación por buscador, no en la página.
- **xG**: LaLiga (564) y LaLiga 2 (567), por equipo y por jugador. Su documentación dice que **no hay xG por tiro** ni línea de tiempo. El básico llega al acabar el partido; el avanzado, cada 30 a 60 segundos.
- **Liga F**: no aparece en ninguna página pública leída. Hay que mirarlo en su buscador de cobertura.
- **Cuotas**: «más de 50 casas y 150 mercados». No nombra las casas; españolas, sin confirmar.
- **Condiciones**: datos para **un solo dominio**; prohibido revender; prohibida la «reproducción, transferencia, distribución o almacenamiento» de los datos sin permiso escrito; y una frase dice que el uso de datos y materiales es «solo para fines personales y no comerciales». A la vez venden el producto para portales de resultados y webs de apuestas. Hay que pedirles por escrito que el plan Starter permite una web pública con publicidad.
- Enlaces: https://www.sportmonks.com/football-api/plans-pricing/ · https://www.sportmonks.com/football-api/free-plan/ · https://www.sportmonks.com/terms-of-service/ · https://docs.sportmonks.com/v3/tutorials-and-guides/tutorials/expected/coverage · https://www.sportmonks.com/football-api/la-liga-api · https://www.sportmonks.com/football-api/womens-football/ · https://docs.sportmonks.com/football/endpoints-and-entities/entities/team-player-squad-coach-and-referee

### The Odds API

Leído hoy. Condiciones del 31 de agosto de 2026.

- **Cobertura**: `soccer_spain_la_liga` y `soccer_spain_segunda_division`, las dos con marcador. Liga F no.
- **Casas**: no hay región España. La región `eu` trae Pinnacle, Betfair Exchange, William Hill, 888sport, Marathon Bet, Betsson, 1xBet, Unibet (FR, NL, SE), Winamax (FR, DE) y Codere (IT), entre otras. Son los precios de sus webs de fuera, no de las `.es`.
- **Mercados**: destacados, 1X2, hándicap y más/menos. Adicionales (se piden partido a partido): ambos marcan, empate no válido, totales y hándicaps alternativos, córners (totales y hándicap) y tarjetas (totales y hándicap). Las apuestas de jugador, solo en casas de EE. UU.
- **Frecuencia**: cuotas previas cada 60 segundos, en juego cada 40; intercambios, 20 y 10. Marcador en directo, cada 30 segundos aproximadamente.
- **Planes** (dólares al mes): gratis 500 créditos; 30 $, 20.000; 59 $, 100.000; 119 $, 5 millones; 249 $, 15 millones. Cada petición cuesta mercados por regiones.
- **Condiciones**: permite expresamente «Displaying our data in a UI, website, or mobile app, including for commercial use». Sin atribución. Prohibido revenderlo como fuente de datos. Avisa de que cumplir la norma de publicidad del juego de cada país es cosa del usuario.
- Enlaces: https://the-odds-api.com/ · https://the-odds-api.com/sports-odds-data/sports-apis.html · https://the-odds-api.com/sports-odds-data/bookmaker-apis.html · https://the-odds-api.com/sports-odds-data/betting-markets.html · https://the-odds-api.com/sports-odds-data/update-intervals.html · https://the-odds-api.com/terms-and-conditions.html · https://the-odds-api.com/liveapi/guides/v4/

### odds-api.io

Leído hoy. Condiciones del 11 de diciembre de 2026; página de España del 29 de noviembre de 2026.

- **Casas españolas**: 25 webs `.es`, cada una como entrada propia: Bet365 ES, Bwin ES, Betfair ES, Betway ES, 888Sport ES, Codere ES, Sportium ES, Marca Apuestas ES, Luckia ES, Retabet ES, Versus ES, Winamax ES, LeoVegas ES, DAZN Bet ES, PokerStars ES, 1xBet ES, Enracha, YoSports, Golden Bull, Speedybet, Betinia, AdmiralBet, Interwetten, Casumo y PAF.
- **Mercados**: 1X2 y totales en todas; ambos marcan y doble oportunidad en casi todas; hándicap, empate no válido, resultado exacto y descanso en la mayoría. Córners y tarjetas aparecen para algunas casas; no dice en cuáles de las españolas.
- **Planes** (libras al mes): Solo 49 (2 casas), Starter 99 (5), Growth 179 (10), Pro 229 (15), Enterprise a medida. 5.000 peticiones por hora en todos. El WebSocket cuesta otro tanto. Pago anual con dos meses gratis.
- **Plan gratis**: «New free keys are paused». No hay.
- **Condiciones**: «you can display the data in your own website, app or tool, including paid products». Prohibido revender y prohibido copiar las cuotas para ofrecerlas como casa de apuestas.
- Enlaces: https://odds-api.io/pricing · https://odds-api.io/sportsbooks/spain · https://odds-api.io/terms · https://odds-api.io/

### TheSportsDB

Leído hoy.

- **Planes**: gratis, 30 peticiones por minuto, casi todo limitado, solo para desarrollar y probar. 9 $ al mes, 100 por minuto, marcador cada 2 minutos, para apps personales no comerciales. 20 $ al mes («Small Business»), 120 por minuto: es el que exigen para cualquier uso con publicidad, suscripción o patrocinio.
- **Cobertura**: tiene Liga F (liga 5106). Datos básicos: calendario, resultados, tablas, imágenes.
- Sin cuotas, xG ni lesiones. No pide atribución. Las imágenes tienen su propia licencia y no se pueden publicar las de licencia desconocida.
- Enlaces: https://www.thesportsdb.com/pricing · https://www.thesportsdb.com/docs_terms_of_use.php · https://www.thesportsdb.com/documentation

### SportsDataIO

Leído hoy.

- **Precio**: no publicado. «SportsDataIO uses a license model, so every price is tailored». Hay «minimum license fees». Un blog de la competencia habla de 500 a 1.000 $ o más al mes; no es fiable.
- **Prueba gratis**: datos falseados a propósito, no valen para producción.
- **Condiciones**: enseñar datos dentro del producto licenciado es un uso normal; la atribución es obligatoria en las licencias comerciales.
- No encaja en un proyecto pequeño.
- Enlaces: https://sportsdata.io/pricing · https://sportsdata.io/free-trial · https://sportsdata.io/help/data-rights-and-licensing-questions

### Goalserve

Leído hoy (página de precios).

- **Paquetes de fútbol** (dólares; 1 mes / 6 / 12): marcador en directo 150 / 800 / 1.200; estadísticas en vivo 200 / 900 / 1.500; calendario y resultados con onces, goleadores, estadios y árbitros 150 / 600 / 1.000; cuotas previas (más de 20 casas, 50 mercados, refresco de 30 segundos) 250 / 1.000 / 1.500; todo sin cuotas 300; todo el fútbol con cuotas 550.
- Onces entre 45 y 60 minutos antes; estadísticas de jugador cada 20 segundos. Prueba de 30 días.
- No dice límites de peticiones. Lesiones, Liga F y condiciones de uso: sin confirmar.
- Enlace: https://www.goalserve.com/en/sport-data-feeds/soccer-api/prices

### LiveScore API (live-score-api.com)

Leído hoy. Condiciones del 16 de enero de 2026.

- **Cobertura**: LaLiga y Segunda. No hay liga femenina española en su lista.
- **Planes** (euros al mes): Starter 11, 14.500 peticiones al día: marcador, calendario, eventos, clasificación, histórico y cuotas previas. Professional 26, 50.000 al día: añade cuotas en vivo, estadísticas, onces, enfrentamientos y goleadores. Premium 69, 75.000. Commentary 190, 100.000, con narración. Prueba de 14 días con 1.500 al día. Peticiones de más, a 0,001-0,002 € cada una.
- **Condiciones**: los datos están «para mejorar webs, apps y otras soluciones». Prohibido imitar su servicio. Los escudos, solo con fin informativo y no comercial. Pueden poner vuestro logotipo en su web como cliente.
- No dice qué casas hay detrás de las cuotas ni cada cuánto refresca el directo.
- Enlaces: https://live-score-api.com/prices · https://live-score-api.com/index/terms · https://live-score-api.com/competitions

### BALLDONTLIE (API de LaLiga)

Leído hoy. Condiciones del 20 de octubre de 2026.

- **Cobertura**: solo Primera, de 2010 a hoy. Ni Segunda ni Liga F.
- **Niveles** (por liga): gratis, 5 peticiones por minuto: equipos, plantillas, jugadores, clasificación. ALL-STAR 9,99 $, 60 por minuto: añade partidos, eventos y onces. GOAT 39,99 $, 600 por minuto: lesiones, estadísticas, cuotas, tiros, impulso, mapas de calor. Todo, 299,99 $.
- **Lesiones**: tipo («Knee») y estado («OUT»). Sin fecha de vuelta.
- **Cuotas**: de casas de EE. UU. (DraftKings, FanDuel, BetMGM, BetRivers), en formato americano. No sirven para España.
- Los datos avanzados solo existen desde la 2025-26. El partido trae el nombre del árbitro.
- **Condiciones**: uso comercial permitido, también en apps de pago y medios; sin atribución; no montar una API que la sustituya.
- Enlaces: https://www.balldontlie.io/ · https://laliga.balldontlie.io/ · https://www.balldontlie.io/terms

### Soccerdata API (ahora StatPal)

Leído hoy. La web avisa: «SoccerDataAPI is now StatPal API».

- **Soccerdata**: gratis 75 peticiones al día; Basic 14 $, 25.000 al día (LaLiga); Plus 29 $, 150.000 (Segunda y Copa); Pro 79 $, 500.000. Marcador, eventos, onces probables y reales, lesionados y sancionados, cuotas sin nombre de casa (1X2, más/menos, hándicap), previas hechas con IA. Liga F no está en la lista.
- **Condiciones de Soccerdata** (1 de septiembre de 2023): prohíben usar los datos «for any revenue-generating endeavor, commercial purpose» sin permiso escrito. Parece texto genérico, pero tal como está no vale para una web comercial sin pedir permiso.
- **StatPal**: Starter 29 $ (dos deportes, 50.000 llamadas al día), todos los deportes 129 $. Prueba de 14 días con tarjeta. Directo cada 5 a 15 segundos; cuotas previas cada 30 minutos; lesiones y sanciones «en las ligas principales». No se ha podido confirmar su cobertura de España.
- Enlaces: https://soccerdataapi.com/ · https://soccerdataapi.com/coverage/ · https://soccerdataapi.com/terms-of-service/ · https://statpal.io/ · https://statpal.io/tos/

### FootyStats API

Leído hoy (la página de condiciones dio 403).

- **Cobertura**: LaLiga, Segunda División y «Primera Division Women», entre 58 competiciones españolas.
- **Planes** (libras al mes): Hobby 29,99, 50 ligas, 1.800 peticiones por hora. Serious 69,99, 150 ligas, 3.600. Everything 389,99, todas, 4.500. El gratis es solo la Premier con temporadas viejas.
- **Datos**: estadísticas agregadas por liga, equipo y jugador: más/menos, ambos marcan, córners, tarjetas y medias de xG. No es directo ni tiro a tiro.
- Es el único barato que dice tener números de Liga F, pero son medias, no jugadas.
- Enlace: https://footystats.org/api/

### BSD, Bzzoiro Sports Data (añadido)

Leído hoy. Licencia de datos versión 4.0, en vigor desde el 1 de octubre de 2026.

- **Cobertura** que declara para la 26/27: LaLiga «Full», Liga F («Primera Division Women») «Full», Segunda «Advanced». Por partido: línea de tiempo, onces con formación, estadísticas, **mapa de tiros con xG y coordenadas**, impulso, posiciones medias, cuota de cierre y árbitro.
- **Directo**: marcador con caché de 30 segundos. WebSocket aparte, 7 $ al mes.
- **Bajas**: campo `unavailable_players` por partido (lesionados, sancionados, dudas). Sin fecha de vuelta. Once oficial una hora antes.
- **Cuotas**: gratis, una cuota media por mercado (1X2, más/menos, ambos marcan, doble oportunidad, hándicap, resultado exacto). Con «Unlimited» (5 $ al mes), casa a casa, refrescadas cada 15 minutos. Casas españolas en su lista: 1xBet.es, bwin.es, Luckia.es, Paf.es, Retabet, Speedybet.es, Sportium.es, Versus.es y Winamax.es. Tiempo real, 50 $ al mes.
- **Límites**: gratis, 7.500 peticiones al día desde el 17 de agosto de 2026.
- **Licencia**: permite «Display the Data within your own applications, websites». Lo que calculéis con los datos es vuestro. Prohibido revender el dato en bruto. Dice que compila los datos «from publicly available sources, third party providers» y que no garantiza que estén libres de derechos de terceros. El usuario responde del cumplimiento legal y les indemniza. Arbitraje en Nuevo México.
- **Pega**: la misma que PitchAPI, y más marcada: procedencia sin aclarar y empresa pequeña.
- Enlaces: https://sports.bzzoiro.com/ · https://sports.bzzoiro.com/free-football-api/ · https://sports.bzzoiro.com/football-coverage/ · https://sports.bzzoiro.com/docs/api-license/ · https://sports.bzzoiro.com/docs/conventions/ · https://sports.bzzoiro.com/docs/football/bookmakers/

### Understat, FBref y Opta

- **Understat**: no tiene API oficial ni página de condiciones localizable. Solo cubre las cinco grandes ligas y la rusa: Primera sí, Segunda y Liga F no. Solo se podría raspar, y no se recomienda.
- **FBref**: sin API. El 20 de enero de 2026 Sports Reference anunció que su proveedor de datos avanzados les cortó el acceso y les obligó a borrarlos. Queda el dato básico. Sus condiciones prohíben el acceso automático sin permiso. https://www.sports-reference.com/blog/category/fbref/ · https://www.sports-reference.com/data_use.html
- **Opta** es de Stats Perform; se vende por contrato (ver abajo).

### Sportradar y Stats Perform / Opta

- **Sportradar**: prueba de 30 días, 1.000 peticiones y una por segundo; sus condiciones la definen como uso «non-commercial» para evaluar. Producción, solo hablando con ventas. Precio no publicado. Terceros hablan de 1.300 a 4.990 € al mes, o de más de 10.000 $: cifras de competidores, no fiables. https://developer.sportradar.com/getting-started/docs/your-account · https://developer.sportradar.com/terms-and-conditions
- **Stats Perform**: según la prensa del sector (agosto de 2022; titulares vistos por buscador, sin abrir), tiene en exclusiva la recogida y distribución del dato oficial de LaLiga hasta 2028. Precio no publicado; su página de precios dio 403. Terceros hablan de 15.000 a más de 50.000 € al año, sin base comprobable. https://www.svgeurope.org/blog/headlines/laliga-extends-data-and-streaming-deal-with-stats-perform-until-2028/
- **¿Tiene sentido?** Hoy no. Lo tendría si la web factura lo bastante como para pagar un contrato anual y se quiere el sello de dato oficial.

### Fuentes oficiales: LaLiga y RFEF

- **LaLiga**: no se ha encontrado ninguna API pública ni programa de datos abiertos. Su aviso legal (17 de septiembre de 2024) dice que los contenidos son «para su uso personal y no comercial» y prohíbe reproducirlos o comunicarlos al público con fines comerciales sin autorización. https://www.laliga.com/informacion-legal/legal-web
- **RFEF**: publica las designaciones arbitrales como noticias en su sección de designaciones, sin API. No se ha podido leer hoy (403). https://rfef.es/es/federacion/arbitros/designaciones
- **Liga F**: no se ha encontrado fuente oficial de datos para desarrolladores.

### Otros vistos por encima

- **OddsPapi**: gratis 250 peticiones al mes; precios de pago no publicados; no nombra casas españolas. https://oddspapi.io/
- **Highlightly** y **TheStatsAPI**: solo se ha leído un blog del propio Highlightly (desde 9,49 $ al mes; TheStatsAPI desde 50 $). Sin verificar.

## 4. Recomendación en tres niveles

Los importes van en la moneda de cada proveedor. Los totales en euros son aproximados y dependen del cambio.

### Nivel gratis

| Qué | Con qué | Qué cubre |
|---|---|---|
| Directo de Primera y Segunda | PitchAPI gratis | Marcador, tarjetas y cambios por sondeo |
| Tiros y xG de Segunda | PitchAPI gratis | Punto 4 para Segunda; también onces probables |
| Liga F: directo, tiros, onces | BSD gratis | Punto 1 y 4 para Liga F, si las pruebas lo confirman |
| Árbitro y bajas por partido | BSD gratis, más RFEF como hasta ahora | Punto 5; punto 3 sin fecha de vuelta |
| Cuotas reales | The Odds API gratis (500 créditos al mes) | 1X2, más/menos y hándicap de Primera y Segunda, un par de veces por semana |
| Histórico | football-data.co.uk, como ahora | — |

**Sigue faltando**: cuotas de casas `.es`, cuotas de Liga F, fecha de vuelta de los lesionados (sigue a mano) y cualquier garantía de servicio. Los 500 créditos no dan para pedir ambos marcan, córners y tarjetas de todos los partidos cada jornada.

### Nivel de 20 a 50 euros al mes

Propuesta: **PitchAPI Pro (4,99 €) + BSD Unlimited (5 $) + The Odds API de 30 $**. En total, unos 40 € al mes.

- PitchAPI Pro: directo de Primera y Segunda sin sondear y archivo desde 2021.
- BSD Unlimited: cuotas casa a casa con nueve webs `.es`, más Liga F.
- The Odds API de 20.000 créditos: todos los mercados (ambos marcan, córners, tarjetas, hándicap) de Primera y Segunda, con condiciones claras y un proveedor con años de rodaje.

**Alternativa asentada, si las pruebas del compañero salen bien**: API-Football Pro (19 $) en lugar de PitchAPI Pro y BSD para directo, onces, lesiones y árbitro de las tres ligas, más The Odds API de 30 $. Unos 45 € al mes. Depende de leer sus condiciones de uso comercial, que hoy no se han podido abrir.

**Alternativa conservadora**: Sportmonks Starter (29 €) con el lote de cuotas. Da lesiones con fechas, árbitro y directo en un solo proveedor conocido. Antes hay que confirmar por escrito el uso en web comercial y que tienen Liga F.

**Sigue faltando**: fecha de vuelta fiable, cuotas de las grandes casas españolas en tiempo real (Bet365 ES, Codere ES) y dato oficial.

### Sin mirar el precio

- **Dato oficial**: contrato con Stats Perform (Opta), que tiene la exclusiva del dato de LaLiga, o con Sportradar. Derecho de exhibición por escrito, directo oficial y xG de Opta. Precio no publicado.
- **Cuotas españolas de verdad**: odds-api.io Growth o Pro (179 o 229 £ al mes, el doble con WebSocket) para comparar entre 10 y 15 casas `.es`.
- **Escalón intermedio**: Sportmonks Growth (99 €) con xG, onces probables y cuotas premium (129 €), más odds-api.io Starter (99 £). Entre 350 y 450 € al mes.

**Sigue faltando incluso así**: nadie vende una fecha de vuelta de lesionados fiable; la designación arbitral sale de la RFEF cuando la RFEF la publica; y los escudos, fotos y marcas de LaLiga y de los clubes necesitan su propio permiso.

## 5. España: qué exige la ley para enseñar cuotas, recomendar apuestas o llevar enlaces de afiliado

Resumen de textos oficiales leídos hoy. No es asesoramiento jurídico.

### Qué normas mandan

- **Ley 13/2011, de regulación del juego.** Texto consolidado del BOE, última actualización 31/12/2022. https://www.boe.es/buscar/act.php?id=BOE-A-2011-9280
- **Real Decreto 958/2020, de comunicaciones comerciales del juego.** Texto consolidado, última actualización 08/06/2024. https://www.boe.es/buscar/act.php?id=BOE-A-2020-13495
- **Resolución de la DGOJ de 18 de septiembre de 2026** sobre los mensajes obligatorios (BOE del 6 de octubre, BOE-A-2026-20745). Con efectos desde el **5 de diciembre de 2026**. https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-20745
- **Sentencia del Tribunal Supremo de 2 de abril de 2024** (BOE-A-2024-10500), que anuló parte del Real Decreto. https://www.boe.es/buscar/doc.php?id=BOE-A-2024-10500

### Lo que dice, punto por punto

1. **El Real Decreto se aplica a los afiliados.** Su artículo 2 incluye a quien difunda comunicaciones comerciales del juego, «incluidos afiliados, páginas web y redes sociales».
2. **Solo se puede promocionar a casas con licencia española.** Quien difunde la publicidad tiene que comprobar que el operador tiene título habilitante (artículo 7.3 de la Ley) y no puede haber publicidad dirigida a España de casas sin licencia (artículo 6.2 del Real Decreto). Buscador oficial de operadores: https://www.ordenacionjuego.es/operadores-juego/operadores-licencia/operadores
3. **Qué es «comunicación comercial»** (artículo 3.g): toda comunicación «destinada a promocionar, de manera directa o indirecta, las actividades de juego» o a las casas. Un enlace de afiliado lo es sin duda.
4. **Tiene que verse que es publicidad** y de qué casa (artículo 7): con la palabra «publicidad», «publi» o en un espacio claramente publicitario.
5. **Contenido prohibido** (artículos 8 a 11 del Real Decreto y 7 bis de la Ley). Entre otras cosas, no se puede:
   - sugerir que la habilidad o la experiencia eliminan el azar, ni apelar a los conocimientos del jugador como clave del éxito;
   - presentar el juego como inversión, ingreso o forma de recuperar pérdidas;
   - inducir a error sobre la probabilidad de ganar;
   - omitir datos sustanciales si eso puede inducir a error;
   - dirigirse a menores o resultar atractivo para ellos.
6. **Mensajes obligatorios nuevos** (Resolución de 2026). Sustituyen a «juega con responsabilidad». Hay que mostrar uno de estos tres, alternándolos:
   - «La ludopatía es un riesgo del juego».
   - «La probabilidad de ser un jugador que pierde dinero es del 75 %».
   - «Las pérdidas del total de jugadores superan en 4 veces sus ganancias».
   
   Más «Solo para mayores de 18 años» y la referencia a www.juegoseguro.es.
7. **Formato en webs de afiliados** (anexo I, cuarta): las páginas «de los operadores de juego o de sus afiliados» donde haya publicidad u ofertas tienen que mostrar los mensajes en banner o ventana emergente, centrado, con al menos el 15 % del contenido visible, durante cinco segundos o hasta que el usuario lo cierre. Letra Helvética negrita, negro sobre blanco, con marco negro. Los contratos anteriores al 6 de octubre tienen tres meses para adaptarse.
8. **Pronosticadores de apuestas** (artículo 27). Las casas solo pueden firmar acuerdos publicitarios con pronosticadores que se comprometan a publicar «de forma íntegra» todos los resultados de las apuestas que hayan hecho en la plataforma de esa casa sobre los eventos pronosticados. Si no lo cumplen, la casa tiene que romper el contrato y no puede firmar otro en tres años.
9. **Dónde no puede ir la publicidad de una casa** (artículo 23.4): en webs que también promocionen casas sin licencia, ni en webs «cuyo contenido infrinja la normativa aplicable en materia de propiedad intelectual».
10. **Sanciones.** Difundir publicidad de juego infringiendo estas normas es infracción grave (artículo 40.d de la Ley): multa de 100.000 a un millón de euros (artículo 42). El prestador del servicio web responde administrativamente (artículo 36.3). La DGOJ puede exigir la retirada en tres días.

### Qué está anulado y qué viene

- El Supremo anuló los artículos 13.1 y 13.3 (bonos de captación), 15 (famosos), 23.1 (límite general a la publicidad en internet), 25.3 y 26.2 y 26.3 (redes sociales). El resto sigue en vigor.
- **No se han restablecido.** Se ha comprobado en el BOE que la Ley 10/2025, de atención a la clientela, no toca la Ley 13/2011. https://www.boe.es/buscar/act.php?id=BOE-A-2025-26698
- **Hay reforma en marcha.** El 19 de mayo de 2026 Consumo abrió consulta pública para cambiar la Ley del Juego: famosos e influencers, promociones de captación, publicidad en buscadores y avisos al estilo del tabaco. https://portal-cec.consumo.gob.es/sites/default/files/documentos/NI_Consulta_Ley_Regulacion_Juego_19_05_2026.pdf

### Qué significa para el Laboratorio

- **Enseñar cuotas estimadas propias, sin nombrar casas ni enlazar**: en principio no promociona a nadie.
- **Enseñar cuotas con el nombre de la casa**: zona gris aunque no haya enlace. Y si la casa no tiene licencia española (Pinnacle, por ejemplo, viene en The Odds API), el riesgo sube. Lo prudente es enseñar solo marcas del listado de la DGOJ, o una cuota media sin marca.
- **Enlaces de afiliado**: aplican de lleno los puntos 2 a 10. El banner obligatorio del punto 7 cambia el diseño de las páginas donde vayan.
- **Recomendar apuestas y además cobrar de una casa**: entra el artículo 27. Choca con la regla de la casa de no enseñar recuentos de aciertos en lo público, y con el punto 5 (no vender habilidad).
- **Datos de ESPN en una web con publicidad de casas**: el artículo 23.4 da a la casa y a la DGOJ un motivo para objetar si el contenido no tiene los derechos en regla.

### Qué hay que llevar al abogado

1. Si enseñar cuotas reales con el nombre de la casa, sin enlace, es «comunicación comercial».
2. Si el Laboratorio es «persona pronosticadora» a efectos del artículo 27 y qué obliga a publicar exactamente si firma con una casa. En concreto, si es compatible con no enseñar el balance de aciertos.
3. Cómo cumplir el formato del banner en una web donde solo algunas páginas llevan afiliación.
4. Si un modelo de suscripción con pronósticos, sin afiliación, queda fuera del Real Decreto y qué normas de consumo le aplican.
5. Qué pide el contrato de afiliación de cada casa y quién responde de qué.
6. El código de conducta de Autocontrol sobre publicidad del juego y la consulta previa («copy advice»), que no se han podido revisar hoy.
7. Obligaciones generales de una web comercial: aviso legal (Ley 34/2002), cookies y protección de datos, y mayoría de edad.
8. El derecho «sui generis» sobre bases de datos (artículos 12 y 133 de la Ley de Propiedad Intelectual, https://www.boe.es/buscar/act.php?id=BOE-A-1996-8930) aplicado a datos de partidos. Hay dos sentencias europeas conocidas (Football Dataco contra Yahoo, C-604/10, y contra Sportradar, C-173/11); se citan de memoria, no se han podido abrir hoy.
9. El estado de la reforma de la Ley del Juego cuando se vaya a lanzar.

## 6. ¿Se puede usar la API no documentada de ESPN en una web comercial?

**Según sus condiciones, no.** ESPN se rige por las condiciones de uso de Disney (última actualización, 24 de mayo de 2024): https://disneytermsofuse.com/english/

- La licencia es «for your personal, noncommercial use only» (sección 2.A).
- Prohíbe «access, monitor, copy or extract the Disney Products using a robot, spider, script, or other automated means», y nombra la minería de datos y el raspado (2.B.x).
- Prohíbe usar los productos «for any commercial or business-related use» (2.B.viii).
- Pueden cortar el acceso cuando quieran. Ley de Nueva York.
- Las condiciones no mencionan ninguna API. Los puntos de acceso `site.api.espn.com` no tienen documentación, llave, límites publicados ni soporte.
- Se ha leído la versión en inglés, que concede la licencia para uso «in the United States». Puede haber una versión para España; no se ha buscado.

**Riesgo real, de más a menos probable:**

1. **Que deje de funcionar.** Sin contrato, cambian o cierran un punto de acceso sin avisar. Para una web pública es el riesgo de todos los días.
2. **Que bloqueen la IP** si ven tráfico automático regular.
3. **Que una casa de apuestas o la DGOJ pongan pegas** por el artículo 23.4 (contenido sin derechos), cuando haya afiliación.
4. **Requerimiento de retirada** de Disney o del dueño real del dato. Poco probable contra un proyecto pequeño, pero más cuanto más visible sea. No se ha encontrado ningún caso público contra webs pequeñas; tampoco se ha buscado a fondo.

**Qué es más delicado**: la narración jugada a jugada es texto redactado, con derechos de autor; publicarla es lo más arriesgado. Los hechos sueltos (alineaciones, goles, minutos) lo son menos, pero el acceso sigue incumpliendo las condiciones.

**Recomendación**: para la web comercial, que todo lo que se **enseña** venga de un proveedor con licencia (onces, cifras de jugador, tiros). ESPN, como mucho, para cálculo interno mientras dura el cambio, y nunca la narración copiada en pantalla. PitchAPI o BSD pueden sustituir la narración para el xG de Primera, con las reservas ya dichas.

## 7. Dudas sin resolver

**Proveedores**

1. API-Football: condiciones de uso comercial y atribución, temporadas del plan gratis, Liga F, casas de las cuotas y precio exacto (19, 16 o 15 $). No se pudo leer nada directo.
2. Sportmonks: si cubre Liga F; si el Starter permite una web pública con publicidad; precio real de los lotes; si hay casas españolas; si la fecha de fin de «sidelined» es la vuelta prevista o la real.
3. PitchAPI y BSD: de dónde sacan los datos, cuánto tardan en directo y si Liga F en BSD es tan completa como dice. Hay que probarlo con llamadas.
4. Fecha de vuelta de lesionados: ningún proveedor la promete. Probar «sidelined» de Sportmonks y de API-Football.
5. The Odds API: si córners y tarjetas llegan de verdad para Segunda en las casas europeas.
6. odds-api.io: qué mercados tiene cada casa española y si cubre Segunda y Liga F. No hay prueba gratis.
7. LiveScore API: qué casas hay detrás de sus cuotas y frecuencia del directo.
8. FootyStats: condiciones de uso (403) y si incluye cuotas.
9. StatPal: cobertura de España. Soccerdata: si su cláusula anticomercial se aplica a clientes de pago.
10. Goalserve: licencia de uso, lesiones y Liga F.
11. Precios de SportsDataIO, Sportradar y Stats Perform: no publicados.
12. Si LaLiga o Liga F venden alguna licencia de datos a medios pequeños.
13. Con cuánta antelación publica la RFEF las designaciones (web no leída).

**Legales**: las nueve del apartado 5.

**ESPN**: quién es su proveedor de datos de fútbol y si hay precedentes de reclamación.
