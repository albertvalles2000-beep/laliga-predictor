# Manual del analista · El Laboratorio

> Lo importante es la **lectura del partido**. El pronóstico es una consecuencia: si sabemos cómo se va a
> jugar, las probabilidades salen de ahí. Una lectura es buena si lo que dice sobre *cómo* se juega se cumple,
> aunque el resultado salga por otro lado (un gol de rebote no invalida una lectura; un 1-0 «acertado» con un
> partido que no se pareció en nada a lo previsto no la valida).

Este manual es el método que siguen el motor (`futbol/lectura.py`), el dossier y las previas. Cada afirmación
de una lectura tiene que poder comprobarse con datos después del partido.

---

## 1. El marco: los momentos del juego

Se lee cada equipo en los cinco momentos clásicos del análisis táctico (Tamarit y la escuela de la
periodización táctica): ataque organizado, defensa organizada, transición ataque→defensa (reorganización),
transición defensa→ataque (contraataque) y balón parado. Ningún equipo es «bueno» o «malo» en abstracto:
es bueno o malo **en un momento concreto**, y los partidos se deciden en los momentos donde uno es fuerte
y el otro débil.

| Momento | Qué preguntamos | Cómo lo medimos con nuestros datos |
|---|---|---|
| **Ataque organizado** | ¿Quiere el balón? ¿Cómo progresa: en corto, en largo, por fuera? ¿Por dónde y cómo crea? ¿Qué calidad tienen sus ocasiones? | Posesión, pases y precisión, % de balón largo (juego directo), centros por partido; de la narración jugada a jugada: de dónde vienen sus tiros (centro, pase filtrado, regate, disparo lejano), zona de tiro, % de tiros dentro del área, xG por tiro, banda por la que ataca, dependencia de 1-2 jugadores |
| **Defensa organizada** | ¿Dónde defiende (bloque alto, medio o bajo)? ¿Cuánto concede y de qué calidad? ¿Por dónde le hacen daño? | Altura media de sus faltas y acciones defensivas, pases que permite por acción defensiva (aprox. PPDA), fueras de juego que provoca (línea alta), tiros y xG concedidos, zona y banda de los tiros que concede, tiros de cabeza concedidos |
| **Transición ataque→defensa** | Cuando pierde el balón, ¿le hacen daño a la contra? ¿Corta con faltas? | Tiros concedidos tras contraataque, faltas y amarillas en campo rival (falta táctica) |
| **Transición defensa→ataque** | ¿Vive de robar y correr? | % de sus tiros y goles que llegan al contraataque, rapidez con que convierte un robo en tiro |
| **Balón parado** | ¿Le saca rédito? ¿Lo sufre? | % de tiros y goles de córner y falta a favor y en contra, córners que genera, goles de cabeza |

Y un sexto eje que lo atraviesa todo: **el marcador**. Los equipos juegan distinto ganando, empatando y
perdiendo (el que gana suele tirar menos pero con más calidad y vive de la contra; el que pierde acumula
tiros, córners y centros de peor calidad). Cada perfil se mide también por estado del marcador.

## 2. El cruce: dónde se decide el partido

Con los dos perfiles delante, el analista busca **choques**: un punto fuerte de uno contra un punto débil del
otro. Reglas de cruce que el motor comprueba (cada una con su número):

1. **Centros contra juego aéreo**: equipo que crea mucho por centro o córner contra equipo que concede muchos
   tiros de cabeza o de balón parado.
2. **Contraataque contra equipo que se descompensa**: equipo que vive de la transición contra rival de
   posesión alta, bloque alto o que concede muchos tiros a la contra.
3. **Presión contra salida frágil**: equipo que presiona arriba (acciones defensivas altas) contra rival de
   poca precisión en el pase o que sale en largo por obligación.
4. **Bloque bajo contra posesión estéril**: rival que defiende atrás contra un equipo que tiene el balón pero
   tira poco desde dentro del área (posesión sin profundidad).
5. **Banda contra banda**: la banda por la que más ataca uno contra la banda por la que más concede el otro
   (y los duelos individuales de esa banda: faltas recibidas y tarjetas del lateral).
6. **Balón parado**: amenaza a balón parado contra vulnerabilidad a balón parado.
7. **Gestión del marcador**: equipo que se encierra cuando gana contra equipo que remonta (o se hunde)
   cuando pierde.

Cada cruce se escribe así: *quién, en qué momento, contra qué debilidad, con qué número y qué se espera
ver en el partido si la lectura es buena*.

## 3. El guion: cómo se va a jugar

La lectura termina en un guion con tres capas:

1. **Arranque (0-0)**: quién tendrá el balón y dónde se jugará (en qué campo), cuántas ocasiones y de qué tipo.
2. **Escenarios por marcador**: si se adelanta A, si se adelanta B, si llega 0-0 al descanso. Para cada uno,
   qué cambia (volumen, quién ataca, qué tipo de ocasión) según cómo juega cada equipo en ese estado, y su
   probabilidad (del modelo de goles).
3. **Qué vigilar en directo**: 2-3 señales que, si aparecen o no en los primeros 20-30 minutos, confirman o
   desmienten la lectura (p. ej., «si el Getafe no llega a 3 córners al descanso, su plan de balón parado no
   está funcionando»).

## 4. Cómo se escribe una previa

La previa en Markdown, con estos títulos (el panel los coloca por su nombre):

1. `## La lectura en tres frases`: el partido que esperamos. Va arriba del todo, en «El partido en 30 segundos».
   Quién tendrá el balón y dónde se jugará, quién generará más y de qué tipo, dónde se decide y qué pasa si
   se adelanta uno u otro. Tres o cuatro frases, sin cifras de relleno.
2. `## La actualidad`: cómo llegan (últimos resultados, racha), bajas y sanciones, once si está confirmado.
3. `## Dónde se decide`: los 2-3 cruces más fuertes, con números.
4. `## Cómo puede ir`: guion y escenarios por marcador, y qué vigilar en directo.
5. `## Dónde puede fallar`: lo que tumbaría la lectura.
6. **Tesis comprobables** (5-8, en el JSON). Al menos la mitad deben ser **de lectura** (cómo se juega: posesión,
   de dónde salen las ocasiones, balón parado, quién domina por banda, volumen según marcador) y no solo de
   resultado. Cada tesis con su confianza, que parte del número del modelo y solo se aparta con un motivo
   escrito.

### Reglas de estilo

Se escribe como un periodista que conoce el partido, no como un informe ni como una máquina:

- Frases cortas, con sujeto y verbo. Nombres cortos y con artículo, como en la prensa: «el Athletic», «la Real»,
  «el Dépor», «Osasuna».
- Hechos y números, pero solo los que dicen algo. Una cifra por idea; nada de paréntesis encadenados.
- **No se habla del proceso.** Nada de «el modelo no ve un motivo para apartarse», «no fuerzo la tesis», «no hago
  tesis sobre el resultado», «no lo registro», «no lo descuento», «Lección del cuaderno», «sin sanciones
  calculadas». El lector quiere el partido, no cómo trabajamos. Si algo no está confirmado, se dice como hecho:
  «Veiga es duda».
- Sin primera persona. «El modelo» se cita como mucho una vez por previa, con su número.
- Sin muletillas: «no es X, es Y», «clave» repetido, «en definitiva», «cabe destacar», «sin duda», tríos de
  adjetivos, dos puntos encadenados, guiones largos o frases que repiten lo ya dicho.
- Nada de certezas; se separa lo que es lectura de lo que es azar; un partido no demuestra nada.

## 5. Evaluar la lectura (y aprender)

Después de cada partido se puntúa **la lectura**, no solo el resultado:

- Cada afirmación del guion y cada tesis de lectura se comprueba con la estadística final y la narración
  jugada a jugada (de dónde salieron los tiros, por qué banda, en qué estado del marcador).
- Se guarda una **nota de lectura** por partido (0-1) separada del acierto del signo. Cada punto lleva además su
  **probabilidad de cumplirse** según nuestros números (un intervalo «del 80 %» de recuentos bajos cubre más: con 0,7
  de media, 0-2 cubre el 97 %). La nota se compara con lo esperado: por encima, leemos mejor de lo que creemos (los
  márgenes son demasiado anchos); por debajo, nos equivocamos más de lo que reconocen nuestros números.
- Márgenes (10/12/2026, pedido por el usuario): intervalos del 80 % y posesión ±11, para que la lectura acierte unas
  4 de cada 5 veces (antes, 60 % y ±8: 2 de cada 3). Las tesis de las previas se escriben con umbrales que el modelo
  dé entre el 75 y el 92 %; ninguna por debajo del 70 % (`analisis` avisa).
- Si un tipo de afirmación falla de forma sistemática (por ejemplo, sobrestimamos el balón parado de los
  equipos pequeños), se apunta en el cuaderno y el motor lo corrige; si falla solo una vez, es ruido.
- El objetivo a medio plazo: que la nota de lectura suba y que las probabilidades derivadas de la lectura
  mejoren el log-loss frente al mercado.
- Las crónicas siguen las mismas reglas de estilo que las previas (sección 4): se cuenta el partido, no el proceso.
- **Por qué fallamos.** Cada punto importante que falla (el resultado cuando había favorito, los puntos de la lectura
  que veíamos probables, las tesis) lleva una causa apuntada tras mirar los hechos y la prensa (`por-explicar`,
  `prensa`, `causa`; `futbol/fuera.py`). La categoría separa lo que no se corrige (`marcador`, `azar`, `hecho`,
  `arbitro`) de lo que era previsible (`rotaciones`, `bajas`, `planteamiento`, `contexto`, `lectura`, `dato`). Primera
  revisión (jornada 14, 31 fallos): 21 por el marcador, 5 azar, 2 expulsiones; solo 3 previsibles. La lectura global
  está calibrada (65,5 % cumplido frente a 66,4 % prometido), así que esos fallos de volumen son los que ya prometíamos.
- **Lo que dicen fuera.** Los pronósticos y argumentos de prensa y de otros modelos se apuntan antes del partido
  (`opinion`) y `aprender` los compara con los nuestros en los mismos partidos: quién acierta más y quién tenía razón
  cuando no coincidíamos. La prensa no manda sobre los datos: informa de lo que los datos no ven (rotaciones, ambiente,
  entrenador en duda).

## 6. Lo que ya hemos comprobado con datos (no repetir)

Cada idea se prueba en temporadas que el motor no ha visto antes de usarla. Resultados hasta ahora:

| Idea | Resultado | Se usa |
|---|---|---|
| Cruzar perfiles (lo de uno × lo que concede el otro) en vez de la media de cada equipo | Mejor en tiros (4,6 %), cabeza (2,8 %), xG (2,4 %), córners y balón parado (1,5 %); igual en contraataque (Primera 2024-26) | Sí |
| Efecto del marcador (el que pierde arriesga, el que gana se repliega) | Perdiendo ×1,20 de peligro, ganando ×0,82, medido dentro de cada partido. Con el primer gol conocido, predice mejor el resultado final (log-loss 0,768 frente a 0,782, 724 partidos) | Sí (guion) |
| Factores del marcador propios de cada equipo frente a los de la liga | Prácticamente iguales (0,7679 frente a 0,7683): el efecto es general, no de cada equipo | Contraídos a la liga |
| Ajustar posesión, tiros y peligro concedido según quién falta en el once (con/sin el jugador) | Empeora (5-13 %) o no cambia aunque se contraiga mucho: los partidos sin un titular se mezclan con rotaciones y contexto | No |
| Restar al xG del equipo parte del xG de los titulares habituales que no juegan | Mejora un 1 % fuera de muestra (2025-26) con un 30 % de su parte | Sí, solo con once confirmado |
| Contar como baja a un titular que empieza en el banquillo | Empeora el 1X2 frente a las cuotas en Primera y Segunda (2022-26) | No |
| Ausencias de la convocatoria sobre cuotas previas | Neutro | Se mantiene |
| Factor de campo de la liga (lo que produce el de casa o el de fuera frente a la media) sobre el cruce | Menos error en todos los canales y en los dos periodos: tiros −4,8 % / −6,7 %, xG −3,2 % / −4,2 %, córners −1,6 % / −3,3 %, balón parado −1,1 % / −3,0 %, cabeza −1,1 % / −2,1 % (Primera 2024-26 / 2022-24) | Sí |
| Pesar el doble los partidos jugados en el mismo campo (casa o fuera) | Ayuda (tiros −3 a −4 %), pero menos que el factor de campo, y combinado con él empeora un poco | No |
| Ajustar cada partido del perfil por la fuerza del rival al que se enfrentó | Igual (±0,3 %): con 19 partidos los rivales ya se compensan | No |
| Más o menos peso a lo reciente (vida media 6 o 15 partidos) o perfil más largo (30 partidos) | Igual (±0,5 %) | Se mantiene 19 partidos, vida media 10 |
| Mezclar lo que espera la lectura con lo que espera el modelo de mercados (tiros, córners, posesión) | Los dos aciertan parecido y se complementan. Con 70 % modelo / 30 % lectura en tiros y córners y mitad y mitad en posesión, baja el error en las dos ligas y en los dos periodos (Primera: tiros −0,3/−0,5 %, córners −0,2/−1,8 %, posesión −1,7/−2,4 %; Segunda: −0,2 a −4 %) | Sí: una sola cifra en todo el panel |
| Corregir los goles esperados por las cuotas con el xG cruzado de la lectura | No aporta: el mejor peso es 0 (Primera, ajustado en 2022-24; en 2024-26 el log-loss del 1X2 y del más/menos 2,5 queda igual). Las cuotas ya saben lo que dice el volumen de ocasiones | No: la lectura explica cómo se juega; el goles lo pone el mercado |
| Comprobar la presión (% de faltas en campo rival) con una binomial | La binomial prometía cumplirse un 77 % y se cumplía un 54 %: ese porcentaje varía mucho más de un partido a otro. Con una beta-binomial (concentración 6): 75,5 % previsto, 73,9 % real. Reajustada el 8/12/2026 con las faltas bien leídas (más abajo): concentración 50 | Beta-binomial |
| Tiros y córners con el recuento oficial del partido en vez del de la narración jugada a jugada | La narración de 2022-26 se deja ~20 % de los córners y ~5 % de los tiros (la de 2026-27 ya cuadra), y mezclar las dos medidas sesgaba perfiles y medias. Con el oficial, error cuadrático: Primera córners −9 % / −16,5 %, tiros −2,5 % / −1 %; Segunda −8,5 % / −0,7 % y −1,5 % / −0,3 % (2022-24 / 2024-26) | Sí |
| Dispersión de los intervalos de tiros y córners, reajustada con el recuento oficial | Con r=10 en tiros el intervalo del 60 % prometía un 65 % y cubría un 74 %. r=15 en tiros y r=10 en córners mejoran la log-verosimilitud en 2022-24, 2024-26 y 2026-27, en las dos ligas | Sí |
| Peso de la lectura en los tiros de Segunda | Con el recuento oficial, el mejor peso del modelo es 0,3-0,4 (no 0,7): error −0,9 % / −0,7 % | Sí, 0,4 en Segunda |
| Cansancio (≤ 3,5 días de descanso, partido europeo antes o después), viajes de más de 800 km, lluvia, viento y calor frente a lo que esperamos | Nada estable en los dos periodos y las dos ligas (efectos de ±1-2 errores típicos que cambian de signo). Lo que parecía «cansancio europeo» era que el motor se quedaba corto con los equipos de arriba | No |
| Corregir el nivel de la liga con lo real frente a lo esperado de las últimas jornadas | Esta temporada se tira más que nunca (Primera 13,7 tiros por equipo, frente a 12,5 y 11,9) y todo va algo corto. La corrección ayuda en 2026-27 (−2 %) pero empeora 2024-26 (+0,6 %); en Segunda, menos de 0,5 % | No (se vigila) |
| Modelo de posesión propio de cada liga (reajustado con 2022-26) | Primera igual (±0,3 %); Segunda peor (+0,2 a +1,5 %). El de siempre generaliza bien | No |
| Estirar la posesión prevista en los choques de estilos extremos (idea de la revisión de fallos: Espanyol-Getafe, 70 % real frente a 59 % previsto) | En los partidos con más de 12 puntos de diferencia esperada con el 50 %, la real se va 1,1 puntos más lejos en Primera y 1,6 en Segunda. Pero estirar la previsión (factor k, solo por encima de un umbral o en todo) no aguanta fuera de muestra: Primera −0,6 % / +0,6 %, Segunda +0,6 % / −0,5 % de error absoluto. El desvío es pequeño frente al error típico (6,5 puntos) | No |
| ¿Se cumplen los cruces de «Dónde se decide»? (lo real supera lo habitual de la liga) | Córners 67 %, cabeza 54 % (prometía 63 %), balón parado 56 %, contragolpe 33 %: los de contragolpe engañaban. La probabilidad de superar lo habitual, calculada con la distribución de cada canal, está bien calibrada | Cruce solo si esa probabilidad es ≥ 0,60 (se cumplen un 63-68 %) |
| Contracción hacia la media de los tiros a balón parado | Con k=20 exageraba los extremos (esperaba 2,3 y salían 1,8). Con k=50: error cuadrático −0,6 % / −0,8 % (2024-26 / 2022-24); cabeza, contragolpe y córners ya estaban en su mejor valor | Sí, k=50 |
| ¿Se cumplen los porcentajes de «Cómo puede ir»? (quién marca primero, el que se adelanta gana, primer gol antes del 30 o en la 2.ª parte) | Bien calibrados (±2 puntos; Primera 2022-26, 1.515 partidos). Con el visitante por delante, el efecto del marcador predice claramente mejor que sin él (log-loss 0,827 frente a 0,842 y 0,917 frente a 0,943); con el local por delante, a medio efecto mejora solo un 0,3-0,6 % | Se mantiene; se vigila el caso del local |
| Jugadores a una amarilla de la sanción (4, 9, 14…): ¿ven menos tarjetas? | A simple vista, un 14 % menos que su media (2016-21 y 2021-26), pero es un espejismo: son los que más tarjetas ven. Con su tasa y sus minutos en el modelo, el efecto se queda en ×0,92-0,94 en las odds y el log-loss de esos jugadores mejora un 0,4 % en un periodo y empeora un 0,2 % en el otro | No |
| Que el motor se corrija solo con cada equipo usando sus errores pasados (lo real menos lo esperado en sus últimos partidos, contraído) | Empeora en casi todas las variantes, en las dos ligas y los dos periodos (córners hasta +6 %, tiros hasta +5 %); solo las muy contraídas quedan en ±0,7 %. Los errores con un equipo concreto son casi todo ruido: lo aprendible de cada equipo ya está en su perfil | No: se aprende de patrones de muchos partidos (diario de aprendizaje) |
| Segunda: meter en los perfiles los partidos sin tiros narrados (los 0-0 desde 2024-25, 99 partidos que se quedaban fuera) con la estadística oficial | Sobre los mismos partidos y con el recuento oficial: tiros −0,90 % y −1,73 % de error cuadrático (2024-25 y 2025-26), córners −0,26 % y −0,19 %, posesión −0,52 % y −0,32 % de error absoluto; en 2026-27 también mejora. Una primera cuenta con conjuntos distintos daba córners +0,41 % en 2024-25: era por comparar partidos distintos | Sí (5/12/2026) |
| Segunda: ¿las dos recomendaciones de Primera (simple a cuota 1,50-1,80 y combinada conservadora 2,00-2,50) aciertan también lo que prometen? Umbral fijado antes: acierto real no más de 3 puntos por debajo del previsto en los dos periodos | Sí. La recomendada: 61,1 % previsto y 60,9 % real en 2022-24 (873 partidos), 59,5 % y 61,5 % en 2024-26 (866). Con más cuota: 44,1 % y 44,5 % (924), 43,6 % y 44,3 % (924). A la cuota estimada pierden un 2-3 % y un 10 % (el margen de la casa); en Segunda no hay cuotas reales | Sí: se enseñan en el panel de Segunda desde el 6/12/2026 |
| «La recomendada» sin ir contra el favorito del modelo (doble oportunidad sin él, empate no válido o hándicap a favor del otro), cogiendo la siguiente más probable de la franja 1,50-1,80; si no hay otra, se queda la de siempre. Variante 2: solo cuando el favorito tiene un 50 % o más. Umbral fijado antes: en los partidos donde cambia, rinde igual o más que la base y acierta no más de 3 puntos por debajo de lo previsto, en los dos periodos y las dos ligas, con 30 o más cambios | Variante 1, partidos donde cambia (rentabilidad a la cuota, base → variante): Primera 2022-24 −19,0 % → −5,1 % (166 partidos; acierto 57,8 % con 57,9 % previsto) y 2024-26 −7,0 % → −5,3 % (144; 57,6 % y 57,9 %); Segunda 2022-24 −8,9 % → +1,1 % (148; 62,2 % y 57,6 %) y 2024-26 −6,2 % → −3,1 % (193; 59,1 % y 57,2 %). Cambia una de cada cuatro o cinco recomendadas, casi siempre una doble oportunidad contra un favorito corto por un «menos de 2,5» o un «ambos marcan». La mejora clara es la de 2022-24; la de 2024-26 cabe en el ruido. Variante 2 (el caso del hándicap contra un favorito claro): no pasa. En Primera 2024-26 esas apuestas salieron el 67,4 % (+5,4 %) y sus sustitutas el 51,2 % (−15,9 %, 43 partidos); en Segunda hay 7 y 14 casos | No. La variante 1 cumple el umbral y la 2 no; el usuario decide no adoptarla (6/12/2026): la mejora de 2024-26 es pequeña y la recomendada sigue eligiéndose solo por probabilidad |
| «Con más cuota» sin repetir la selección de «la recomendada»: la combinada más probable del tramo 2,00-2,50 que no lleve el mismo suceso que la simple; si no hay otra, se queda la de siempre. Variante 2: tampoco con selecciones contenidas (un «menos de 2,5» frente a un «menos de 3,5»). Umbral fijado antes: en los partidos donde cambia, rentabilidad igual o mayor que la base, acierto real no más de 3 puntos por debajo del previsto y menos partidos con «0 de 2», en los dos periodos y las dos ligas, con 30 o más cambios | No pasa. La repetición afecta al 19-26 % de los partidos (31-44 % con las contenidas). Variante 1, combinada en los partidos donde cambia (rentabilidad a la cuota, base → variante; acierto real y previsto de la variante): Primera 2022-24 −8,3 % → −15,5 % (172 partidos; 41,3 % con 46,4 % previsto) y 2024-26 −2,2 % → −5,6 % (141; 46,1 % y 46,5 %); Segunda 2022-24 −3,8 % → −16,3 % (242; 40,9 % y 44,1 %) y 2024-26 −4,1 % → −12,9 % (197; 42,6 % y 44,0 %). El «0 de 2» baja a la mitad (del 37-44 % al 19-24 %), pero el «2 de 2» también (del 43-47 % al 21-26 %), y las dos apuestas juntas pierden más: −6,5 % → −9,8 % y −4,1 % → −5,2 % por unidad en Primera, −1,6 % → −8,1 % y −5,9 % → −10,7 % en Segunda. La combinada sustituta acierta menos de lo que promete en dos de las cuatro celdas. Variante 2: peor en las cuatro (combinada −11,5 % a −20,8 %) | No. Falla en rentabilidad en las cuatro celdas y en acierto frente a lo previsto en dos; solo cumple lo del «0 de 2» (6/12/2026) |
| Rebajar los remates del visitante cuando se cruzan dos equipos de posesión y el local concede pocos tiros (idea de la crónica de Castellón-Almería: 3 remates con 9,2 esperados). Principal: los dos perfiles de posesión ≥ 50 % y el local concede ≤ 90 % de la media de la liga. Estricta: ≥ 52 % y ≤ 85 %. Factor k ajustado en un periodo y comprobado en el otro. Umbral fijado antes: error cuadrático −0,5 % o más en las cuatro celdas, con 30 partidos o más por celda y k < 1 en los dos ajustes | Principal: no hay efecto, k entre 0,93 y 1,02 y el error sube en las cuatro celdas (Primera +2,7 % / +1,1 %, Segunda +5,3 % / +1,6 %; 57-79 partidos). Estricta: el visitante remata 0,4-0,8 tiros menos de lo esperado en las cuatro celdas (k 0,92-0,96) y el error baja (Primera −3,1 % / −1,4 %, Segunda −6,3 % / −1,5 %), pero con 21, 32, 27 y 28 partidos y un error típico del sesgo de 0,6-0,85 | No (6/12/2026): la principal falla y la estricta no llega a 30 partidos en tres de las cuatro celdas. La señal de la estricta va en la misma dirección en las dos ligas: se vuelve a mirar cuando haya otra temporada |
| «Quién tira más» con el empate a tiros como no cumplido (comprobación A > B con P(A > B), en lugar de A ≥ B con P(A ≥ B)); idea del revisor de la crónica de Valencia-Osasuna (13-13 dado por cumplido). Umbral fijado antes: en las cuatro celdas, diferencia entre previsto y real no más de 1,0 puntos peor que la actual y habilidad de Brier no más de 0,005 peor | Previsto frente a real, actual → estricta: Primera 2025-26 0,8 → 1,6 puntos (375 partidos, 16 empates); Primera 2026-27 2,6 → 6,8 (144 partidos, 1 empate); Segunda 2025-26 1,3 → 0,3 (413, 26); Segunda 2026-27 1,9 → 3,2 (167, 11). Habilidad de Brier: +0,086 → +0,087; +0,097 → +0,084; +0,028 → +0,023; +0,045 → +0,067 | No (6/12/2026): falla el umbral en Primera 2026-27 y en Segunda 2026-27. La regla actual es coherente (promete A ≥ B y comprueba A ≥ B); lo que estaba mal era la frase, que ahora dice «tira tanto o más que» |
| Estirar la previsión de tiros alrededor de la media de la liga (diagnóstico del 8/12: los que más tiran, tiran aún más; pendiente de lo real sobre lo previsto 1,07-1,13). Factor k ajustado en un periodo y comprobado en el otro. Umbral fijado antes: error cuadrático −0,5 % o más en las cuatro celdas y k > 1 en los cuatro ajustes | k sale mayor que 1 en los cuatro ajustes (1,08 y 1,10 en Primera; 1,14 y 1,06 en Segunda), pero la ganancia no llega: Primera −0,29 % (2024-26) y −0,15 % (2022-24); Segunda +0,06 % y −0,25 %. La compresión existe y es pequeña frente al error de un partido | No (8/12/2026) |
| Rebajar los tiros del equipo según la parte de sus tiros que hacen los titulares habituales que no salen en el once (idea de la crónica de Ceuta-Albacete, sin Escobar; es la versión para tiros del ajuste de xG que sí se usa). Parte = tiros de los titulares con el 60 % o más de titularidades en 38 partidos que hoy no salen, sobre los del equipo. Factor α ajustado en un periodo y comprobado en el otro. Umbral fijado antes: α > 0 en los cuatro ajustes y error cuadrático −0,5 % o más en las cuatro celdas | No hay efecto. α sale −0,02 y −0,05 en Primera y −0,05 y +0,02 en Segunda: el equipo tira lo mismo sin ellos (sesgo de −0,13 a +0,15 tiros en los partidos con más del 15 % de los tiros ausente, 550-635 partidos por celda). Error: Primera −0,04 % / 0,00 %, Segunda +0,11 % / +0,05 %. Los tiros se reparten entre los que juegan; lo que se pierde es calidad de ocasión, y eso ya lo recoge el ajuste de xG | No (8/12/2026) |
| Tiros a puerta a partir de los tiros ya mezclados con la lectura (tiros mezclados × puntería que espera el modelo de mercados), solos o con un peso ajustado. Umbral fijado antes: error cuadrático −0,5 % o más en las cuatro celdas | Primera −0,29 % (2024-26) y −0,10 % (2022-24); Segunda −1,21 % y −0,60 % (con peso ajustado, −1,06 % y −0,43 %). En 2026-27 empeora en las dos (+0,4 % y +0,6 %). Ayuda donde la lectura pesa más en los tiros (Segunda), pero no llega en Primera | No (8/12/2026); se vuelve a mirar en Segunda con otra temporada |
| Faltas bien leídas y punto de presión (8/12/2026). ESPN narra cada falta en dos líneas de la misma jugada y se guardaba dos veces con una sola: el recuento por equipo salía mal (error medio de 5 a 9 faltas frente al oficial), una de cada cuatro faltas se quedaba sin ubicación (la mitad en 2026-27, con un 32 % de equipos-partido sin ninguna) y el intervalo se calculaba con las ubicadas contadas dos veces. Umbral fijado antes: (a) el perfil con los datos arreglados predice el % de faltas en campo rival con error cuadrático −0,5 % o más en los dos periodos; (b) la concentración, ajustada en un periodo y comprobada en el otro, deja lo cumplido a no más de 3 puntos de lo previsto. Después, por un hallazgo del revisor (el perfil predecía peor que la media de la liga): acercar el % previsto a la media, con el mismo umbral | Arreglo: cada falta una vez y con su sitio; error medio frente al oficial 0,6-0,7 (con las manos, casi exacto) y ningún equipo-partido sin ubicar. Primera vuelta a bajar desde 2021-22 (2.046 partidos); tiros, goles y demás, iguales. (a) −3,8 % (2022-24), −3,8 % (2024-26) y −9,6 % (2026-27). (b) Máxima verosimilitud 40 y 72; con 50, cumplido menos previsto −0,5 y −1,0 puntos (con el 6 de antes y los datos buenos, +11). Presión acercada a la media (peso del equipo 0,29 y 0,34): error −4,1 % y −4,1 % (−5,3 % en 2026-27) y el intervalo a +1,8 y −0,7 puntos; en el 30 % que más presiona, +1,1 y −1,0 (sin acercar, −3,5 y −1,8). Revisado por un agente independiente: sin fuga y cifras reproducidas | Sí: `K_PRESION` 50, `PESO_PRESION` 0,3, `LECTURA_VERSION` 11. Solo Primera (Segunda no tiene este punto) |
| Pendiente del mismo repaso: las faltas «on the wing» de la narración parecen ser en campo propio del que las comete (por la coordenada, son las de la mitad de ataque del rival pegadas a la banda) y hoy quedan fuera del porcentaje; contándolas, el % en campo rival sería 57-60 % y no 74-76 % | Sin confirmar (la otra coordenada no lo distingue). Con esa definición la calibración sale parecida y tampoco gana a la media de la liga | No se cambia; se mira si se quiere usar el recuento y no el porcentaje |
| Contar las faltas «en la banda» como de campo propio en el % de presión (8/12/2026, pedido por el usuario): % = rival/(rival+propio+banda), perfil contraído y K reajustados en un periodo y comprobados en el otro | Habilidad frente a la media de la liga: +1,06 → +1,80 % (ajuste 22-24, prueba 24-26) pero +0,67 → +0,27 % al revés; 2026-27 −0,17 → +0,03 %, con el intervalo 6,8 puntos por encima de lo previsto | No: no mejora en los dos periodos. Se deja rival/(rival+propio) |
| Punto de presión con el **número** de faltas en campo rival en vez del porcentaje (8/12/2026, pedido por el usuario): previsto = (media de la liga + 0,6 × lo que el equipo se aparta) × (lo que recibe el rival / media)^0,4; intervalo con binomial negativa (dispersión 40) | Habilidad frente a la media de la liga, fuera de muestra: +7,0 % (ajuste 22-24, prueba 24-26) y +8,5 % (al revés), +5,1 % en 2026-27; el porcentaje daba +1,1 y +0,7 %. Sin el cruce con el rival, +4,7 y +7,2 %. Intervalo a +2,5 y −1,2 puntos de lo previsto; en el 30 % que más presiona, entre −3,9 y +4,2 según la dispersión | **Sí** (`PESO_FALTAS_ALTO`, `EXP_FALTAS_RIVAL`, `DISP["faltas_alto"]`; `LECTURA_VERSION` 12). El cruce se sigue eligiendo con el porcentaje |
| Tarjetas con el cruce de la lectura (hueco: hoy solo las pone el modelo de mercados). Tarjetas de cada equipo (amarillas + rojas) × las que provoca el rival / media de la liga, contraído y con factor de campo, mezclado con el modelo. Contracción k y peso del modelo w elegidos en un periodo y comprobados en el otro. Umbral fijado antes: w < 1 en los cuatro ajustes, error cuadrático −0,5 % o más y log-verosimilitud (binomial negativa) mejor en las cuatro celdas | w sale por debajo de 1 (0,80; 0,95; 0,40; 0,80), pero solo una celda llega: Primera +0,16 % (2024-26) y −0,27 % (2022-24); Segunda −0,28 % y −1,16 %. Log-verosimilitud peor en Primera 2024-26. En 2026-27, Primera −0,06/−0,14 % y Segunda +2,65/+1,38 % (esta temporada se ven más tarjetas que nunca: 2,91 por equipo, cuando el modelo esperaba 2,67). Con valores fijos (k 20, w 0,7): Primera −0,38/+0,35 %, Segunda −1,27/−0,55 %. El cruce solo acierta menos que el modelo salvo en Segunda 2022-24 | No (10/12/2026). El modelo ya usa las tarjetas recientes de cada equipo y el árbitro; lo que provoca el rival no añade |
| Tiros y córners con la fuerza que dicen las cuotas (partidos desiguales; pista del manual: «el motor se quedaba corto con los equipos de arriba»). Sobre la cifra del panel (lectura mezclada con el modelo): local × exp(β·s), visitante × exp(−β·s), con s = ln(P local / P visitante) de Bet365 antes del partido (A), o con s menos lo mismo del 1X2 del modelo (B). β elegido en un periodo y comprobado en el otro. Umbral fijado antes, por canal: β > 0 en los cuatro ajustes, error cuadrático −0,5 % o más y log-verosimilitud mejor en las cuatro celdas | **Tiros, A: pasa.** β 0,03 en Primera y 0,04 en Segunda, el mismo en los dos sentidos. Error cuadrático: Primera −1,01 % (2024-26) y −0,81 % (2022-24); Segunda −0,97 % y −0,77 %. Log-verosimilitud mejor en las cuatro (+0,002 a +0,005). En 2026-27, Primera −5,1 % y Segunda +0,6 %. La ganancia está en el cuarto más desigual (−3,1 % y −2,4 %); por temporada se concentra en 2022-23 y 2024-25 (unos −2 %) y en 2023-24 y 2025-26 queda en ±0,3 %. Con el 1X2 del modelo en lugar de las cuotas no pasa (−0,55/−0,41 %, +0,03/−0,50 %). **Tiros, B: no pasa** (Segunda +1,20 % en 2022-24). **Córners: no pasan** (A: Primera −0,52/−0,35 %, Segunda +0,10/−0,31 %; B entre −0,38 y +0,33 %) | Sí (10/12/2026, aprobado por el usuario): `BETA_CUOTAS_TIROS` (0,03 Primera; 0,04 Segunda), solo en tiros y solo cuando el partido tiene cuotas; `LECTURA_VERSION` 13. Segunda se vuelve a mirar con otra temporada |
| Posesión con la fuerza que dicen las cuotas (sigue a los tiros de motor11). A la posesión del local del panel (mitad lectura, mitad modelo) se le suma γ·s puntos, con s = ln(P local / P visitante) de Bet365 antes del partido, limitada a [20, 80]. γ elegido en un periodo y comprobado en el otro. Umbral fijado antes: γ > 0 en los cuatro ajustes y error absoluto −0,5 % o más en las cuatro celdas | Primera pasa: γ 0,9 y 1,0; error absoluto −0,86 % (2024-26) y −0,95 % (2022-24); en 2026-27, −2,1/−2,3 %. Segunda no pasa: +0,81 % (γ 1,55) y +0,16 % (γ −0,15); en 2026-27, +0,1/+0,05 %. El favorito claro (\|s\| > 1) tiene un punto más de balón de lo previsto en Primera (59,3 frente a 58,4 % y 59,9 frente a 58,8 %), y en Segunda solo en 2022-24. Por temporada, la mejora de Primera está en 2022-23, 2024-25 y 2026-27 (unos −2 %), como en los tiros; en Segunda se apaga desde 2024-25 | No (10/12/2026): falla en Segunda en los dos sentidos. Pista para Primera: se vuelve a probar con la temporada que viene |
| Tarjetas con la fuerza que dicen las cuotas (el que se ve peor ve más tarjetas). Tarjetas del modelo de mercados × exp(−δ·s) al local y × exp(+δ·s) al visitante, con s = ln(P local / P visitante) de Bet365. δ elegido en un periodo y comprobado en el otro. Verdad: amarillas + rojas oficiales. Umbral fijado antes: δ > 0 en los cuatro ajustes, error cuadrático −0,5 % o más y log-verosimilitud (binomial negativa) mejor en las cuatro celdas | δ 0,00 y 0,01 en Primera, 0,02 y 0,00 en Segunda. Error cuadrático: Primera 0,00 % (2024-26) y +0,04 % (2022-24), Segunda +0,05 % y 0,00 %; log-verosimilitud igual o peor. En 2026-27, entre −0,14 % y +0,20 %. La pendiente del residuo frente a s va en la dirección de la idea, pero es diminuta (0,1 tarjetas con un favorito muy claro) y no sale de su error típico | No (10/12/2026). El modelo ya usa la fuerza de los dos equipos y sus tarjetas recientes; las cuotas no añaden |
| Tiros con un factor fijo por lado (local × kh, visitante × ka), para ver si lo que gana la fuerza de las cuotas es solo que el modelo se queda corto en casa. Umbral fijado antes: −0,5 % de error cuadrático en las cuatro celdas | Primera +0,21 % (2024-26) y +0,12 % (2022-24), Segunda −0,12 % y −0,07 % (kh y ka entre 1,00 y 1,02). Sumado a la fuerza de las cuotas, no mejora a esta sola (+0,12/+0,67/−0,59/+0,09 %) | No (10/12/2026). Confirma que la mejora de los tiros con cuotas viene de las cuotas |
| Tiros a puerta y paradas con la fuerza de las cuotas (como los tiros: local × exp(±β·s), visitante al revés). Mismo umbral | A puerta: Primera −0,25/−0,31 %, Segunda −0,47/−0,16 % (β 0,02-0,05); 2026-27 Primera −0,94 %. Paradas: −0,34/−0,01 % y −0,23/−0,09 % | No (10/12/2026): no llega al umbral. Si se adoptan los tiros con cuotas, los tiros a puerta pueden salir de los tiros corregidos |
| Faltas del partido × exp(γ·\|s\|): menos faltas en los partidos desiguales. Mismo umbral | Primera −0,76 % y −1,27 % (γ −0,02); en el cuarto más desigual hay 24,7 faltas y el modelo dice 25,8. Segunda +0,33 % y +0,44 %. En Primera 2015-2027, peor en 4 de 12 temporadas | No (10/12/2026): falla en Segunda y la historia larga de Primera es irregular. Pista para Primera |
| Cuotas de más/menos 2,5 goles en tiros y córners (× exp(β·t), t = ln(P más / P menos)), y goles del modelo con la fuerza 1X2. Mismo umbral; encima de los tiros con cuotas, −0,3 % sobre ellos | Tiros, sola: −0,24/−0,32 % y −0,09/+0,29 %; encima de los tiros con cuotas: +0,05/−0,13 % y −0,27/+0,08 %. Córners: −0,24/−0,16 % y +0,05/+0,27 %. Goles: −0,24/−0,23 % y +0,13/+0,51 % | No (10/12/2026). El modelo ya lleva las cuotas en los goles; de las cuotas solo aporta la fuerza 1X2 en los tiros |
| Perfil de tiros neutral al marcador (10/12/2026; la causa de fallo más repetida es «el marcador cambió el guion»). Cada partido del perfil se limpia del tiempo que el equipo pasó ganando o perdiendo: tiros por minuto ganando ×0,85 y perdiendo ×1,20 frente a empatando, medidos dentro de cada equipo y temporada en el periodo de ajuste. A: cruce con los tiros neutros. B: además, por el estado que se espera hoy según las cuotas. Solo Primera (Segunda no tiene tiros narrados desde 2024-25). Umbral fijado antes: error cuadrático −0,5 % y log-verosimilitud mejor en los dos sentidos, con el peso del modelo y β reelegidos en el ajuste y también frente a producción | La lectura sola mejora con A: −1,78 % (2024-26) y −1,17 % (2022-24), −6,1 % en 2026-27. Mezclada con el modelo se queda en nada: −0,09 % y +0,14 % (frente a producción, −0,02 % y +0,12 %; 2026-27 −1,05 %). B empeora la lectura sola (+0,6 % y +1,8 %) | No: el modelo de mercados ya recoge lo que gana la lectura. Pista: si algún día la lectura va sola en un canal, el perfil neutro es mejor |
| El balón que se espera hoy mueve los tiros (10/12/2026): tiros del panel × (posesión esperada hoy / posesión habitual)^κ, κ elegido en un periodo y comprobado en el otro. Umbral: κ > 0 en los cuatro ajustes y error cuadrático −0,5 % en las cuatro celdas | κ sale −0,05 en tres ajustes y +0,05 en uno; error cuadrático Primera −0,04 % y −0,05 %, Segunda +0,05 % y +0,05 % | No: el cruce ya lo lleva dentro |
| Posesión con la presión y el juego largo (10/12/2026): al residuo de la posesión del panel, una recta con las diferencias de PPDA, % de pase largo y precisión de pase de los dos perfiles, ajustada en un periodo y comprobada en el otro. Solo Primera (Segunda no tiene pases desde 2024-25). Umbral: error absoluto −0,5 % en los dos sentidos y 2026-27 no peor | +0,42 % (ajuste 2022-24, prueba 2024-26) y −0,73 % (al revés); 2026-27 +2,1 % y −0,5 %. Los coeficientes cambian de signo de un periodo a otro | No |
| Rejilla de marcadores con más empates, valor fijo (10/12/2026). La rejilla de goles (Poisson independiente por equipo) da al empate 1,5 puntos menos que Bet365 en todas las temporadas y en las dos ligas (Primera 24,5 % frente a 26,0 %). Variante: marcadores de empate × (1 + θ), un θ por liga elegido con resultados en un periodo y comprobado en el otro. Umbral: θ > 0 en los cuatro ajustes y log-loss del 1X2 y del marcador exacto mejores en las cuatro celdas | Primera θ 0,06 y 0,04: 1X2 −0,0000 y −0,0003. Segunda θ 0,18 y −0,05: 1X2 +0,0023 y +0,0017 (el empate real pasó del 31,7 % en 2022-24 al 26,5 % en 2024-26) | No: un θ ajustado con resultados no aguanta en Segunda |
| La rejilla reproduce el 1X2 que se le pide (10/12/2026). El peso del modelo frente al mercado sale 0,00-0,10 en todo el backtest: el objetivo del 1X2 ya son las cuotas, pero con dos λ para tres objetivos (local, visitante, más de 2,5) la rejilla se come 1,5 puntos de empate. Variante: un tercer parámetro por partido (marcadores de empate × (1 + θ)), resuelto para dar exactamente local, visitante y más de 2,5; nada que ajustar con resultados. Umbral fijado antes: 1X2 y marcador exacto mejores en las cuatro celdas y más/menos 2,5 y ambos marcan no peores en más de 0,0005 | Sin tocar el total de goles: 1X2 Primera −0,0008 (2022-24) y −0,0012 (2024-26), 2026-27 −0,0052; Segunda −0,0077 y −0,0008, 2026-27 +0,0031. Marcador exacto mejor en las cuatro (−0,0004 a −0,0081). Ambos marcan: Primera −0,0007 y −0,0027 (calibrado, −0,0010 y −0,0006); Segunda +0,0011 y −0,0025 (calibrado, +0,0016 y +0,0034). θ medio 0,10 | No pasa el umbral en Segunda (ambos marcan). En Primera pasa todo: **adoptado solo en Primera** el 10/12/2026 con el visto bueno del usuario (`markets.EMPATE_REJILLA`, `fit_rejilla`; backtest rehecho con `engine.replay_backtest`) |
| Cuotas más bajas para que las dos apuestas fallen menos (10/12/2026). Backtest por tramos de cuota, sin cambiar cómo se elige | La recomendada entre 1,35 y 1,55: Primera 70-73 % de acierto, Segunda 68-70 %, frente al 62-65 % de 1,50-1,80 (cuota media 1,45 frente a 1,60; rentabilidad parecida en Primera y algo peor en Segunda). «Con más cuota» entre 1,75 y 2,00: 51-54 % y 50-52 %, frente al 44-50 % de 2,00-2,50 (cuota 1,85 frente a 2,05; pierde algo más). Las apuestas están calibradas: fallar menos sin bajar la cuota exige información que las cuotas no tienen | No: el usuario no quiere cuotas tan bajas («alrededor de 2 mínimo» para la de más cuota). No se vuelve a proponer |
| Once probable con peso a lo reciente (10/12/2026, tras «las formaciones fallan mucho»). Antes: los 11 con más titularidades, cada partido ×0,85, sin mirar el puesto. Variante: cada partido ×0,6 más un 10 % de lo habitual, ×0,35 a quien no jugó ni un minuto el último partido y el portero aparte; elegido en 2024-26 y comprobado en 2026-27. Umbral: +0,2 titulares acertados por partido en las dos ligas y el portero no peor | Titulares acertados de 11 en 2026-27: Primera 7,47 → 7,90, Segunda 7,16 → 8,24; partidos con 9 o más, 28 → 41 % y 26 → 49 %; portero 92 % y 89 % (antes 92 % y 80 %). El sistema (4-3-3…) se queda: el habitual de los 8 últimos acierta un 52-57 % y el del último partido o el de los 4 últimos no mejoran | Sí, en las dos ligas (`analysis.once_probable`, ONCE_RECIENTE, ONCE_AUSENTE, ONCE_HABITUAL) |
| Cambio de entrenador: dar más peso a los partidos con el técnico nuevo | No se puede probar: no hay histórico de entrenadores por partido (solo el actual de cada equipo) | Pendiente de datos |
| Error típico de la posesión prevista por liga (11/12/2026; en Segunda 2026-27 los puntos de posesión prometían 78,4 % y cumplían 74,0 %). POS_SD = desviación típica del residuo de la cifra del panel en un periodo, comprobada en el otro. Umbral fijado antes: lo cumplido con ±11 a 2 puntos o menos de lo prometido en los dos periodos de prueba y en 2026-27, y log-verosimilitud mejor que con 8,9 en las tres celdas | **Primera pasa:** el residuo es de 8,18 (2022-24) y 8,08 (2024-26), no 8,9. Con 8,9, ±11 prometía 78,4 % y cumplía 82,6 % (2024-26), 81,4 % (2022-24) y 81,5 % (2026-27); con el error medido, a +0,4, −1,2 y −0,6/−1,1 puntos, y la log-verosimilitud mejora en las tres celdas. **Segunda no:** 8,77 y 8,33 en los periodos de ajuste, pero 9,30 en 2026-27 (cumple 74,8 % con ±11; con el error de ajuste prometería 79-81 %) | Pendiente de aprobación (Primera): `POS_SD` 8,1 solo cambia lo que promete el punto de posesión, no la cifra |
| Peso del modelo en la posesión, reelegido (11/12/2026; hoy 0,5). Rejilla 0-1 en un periodo, comprobada en el otro. Umbral: error absoluto −0,5 % en los dos periodos y 2026-27 no peor | Primera: w 0,3 y 0,5 (+0,27 % y 0,00 %; 2026-27 +0,73 %). Segunda: w 0,3 y 0,6 (+0,37 % y +0,50 %; 2026-27 +0,73 % y −0,20 %) | No: mitad y mitad sigue siendo lo mejor |
| Peso del modelo en tiros y córners con el recuento oficial (11/12/2026; hoy tiros 0,7 en Primera y 0,4 en Segunda, córners 0,7), con la fuerza de las cuotas aplicada después como en producción. Umbral: error cuadrático −0,5 % en los dos periodos, log-verosimilitud no peor y 2026-27 no peor | Primera: tiros w 0,5 (−0,17 % y −0,11 %; 2026-27 +0,93 %), córners w 0,6 y 0,8 (+0,10 % y +0,10 %). Segunda: tiros w 0,3 y 0,2 (−0,12 % y +0,13 %; 2026-27 +0,41/+0,92 %), córners w 0,6 y 0,4 (−0,18 % y +0,15 %; 2026-27 −0,37/−0,86 %) | No: ningún cambio llega al umbral |
| Dispersión de tiros y córners por equipo, por liga (11/12/2026; hoy r = 15 en tiros y 10 en córners para las dos ligas). r de la binomial negativa elegido por log-verosimilitud en un periodo y comprobado en el otro. Umbral fijado antes: log-verosimilitud mejor en los dos periodos de prueba y en 2026-27, y lo cumplido por el intervalo del 80 % a 2 puntos o menos de lo prometido en las tres celdas | Primera, tiros: r 25 (ajuste 2022-24) empeora en 2024-26 y 2026-27; r 17 (ajuste 2024-26) mejora 2022-24 pero 2026-27 cae −3,0. Con r 15 el intervalo cumple 85,3 / 86,8 / 80,8 % frente a 83,7 / 83,7 / 83,6 % prometido. Primera, córners: r 10 y 12, prácticamente igual. Segunda, tiros: r 20 en los dos ajustes, mejora el otro periodo pero empeora 2026-27 (cumple 80,3 % frente a 83,9 %). Segunda, córners: r 12, 2026-27 peor | No: el r de hoy sigue siendo el mejor fuera de muestra; con cualquier cambio 2026-27 empeora |
| Datos de ESPN que faltan guardados como 0 (11/12/2026, E4). En Segunda 2024-25 y 2025-26 ESPN da 0 en pases, centros, balones largos, entradas, intercepciones, despejes y fueras de juego de todos los partidos; en 2026-27, 0 en centros, balones largos e intercepciones en la mitad; en Primera, unos 45 partidos antiguos con la caja entera vacía (posesión 0). Variante amplia: esos ceros pasan a «sin dato» en las variables de estilo y en los objetivos. Entreno hasta julio y prueba en el periodo siguiente (2022-24, 2024-26, 2026-27). Umbral fijado antes: fueras de juego no peores en ningún periodo con dato real y mejores en Segunda 2026-27; posesión, paradas y córners del visitante no peores en más de un 0,5 % | Segunda 2026-27: fueras de juego del local −63 % de error cuadrático y del visitante −44 % (log-verosimilitud −5,06 → −1,77), posesión −1,4 %, pero paradas +2,2 % y +1,1 %. Primera: posesión −2,3 % y −1,4 % en 2022-24 y 2024-26 pero +1,75 % en 2026-27; fueras de juego del visitante +1,7 % en 2022-24 | No: no cumple el umbral (paradas en Segunda, posesión y fueras de juego en Primera) |
| Lo mismo solo en el objetivo de fueras de juego (E4b, variante más estrecha, probada después de ver E4): las variables no cambian y el resto de modelos queda idéntico. Mismo umbral | Segunda 2026-27: −62 % (local) y −42 % (visitante) de error cuadrático, log-verosimilitud −5,06 → −1,78. Primera: entre −1,4 % y +0,6 %, ruido de unos 45 partidos (falla el «no peor» por +0,6 % en 2022-24) | Sí, solo donde falta el dato: una temporada con más de la mitad de partidos 0-0 en fueras de juego pasa a «sin dato» (`players._fueras_sin_dato`; en la práctica, Segunda 2024-25 y 2025-26, 914 partidos; Primera no cambia). Corrección de datos a la vez: se anulan (void) los 24.678 resultados de mercados de fueras de juego de Segunda liquidados contra esos ceros, que tiraban de la calibración hacia «menos» (con la temporada 2026-27 entera, la pérdida logarítmica media de esos mercados calibrados baja de 1,06 a 0,86) |
| Posesión al 0 % como «sin dato» en el objetivo de Primera (E4c, 11/12/2026): ESPN deja la posesión a 0 en unos 45 partidos (6 % de 2022-23) y el modelo aprende de ellos. Umbral fijado antes: error absoluto de la posesión mejor en los dos periodos y no peor en 2026-27 | 2022-24: 6,669 → 6,550 puntos (−1,8 %); 2024-26: 6,789 → 6,719 (−1,0 %); 2026-27 (152 partidos): 6,410 → 6,465 (+0,9 %) | No, de momento: empeora en lo que va de temporada. Se repite al acabar la primera vuelta, con unos 190 partidos de 2026-27 |

**Corrección de datos (6/12/2026), no es un experimento.** La narración describe algunos tiros como «desde un ángulo
difícil y de lejos» (casi siempre faltas laterales o tiros muy esquinados desde fuera) y se estaban contando como de
dentro del área. Lo encontró el revisor de la crónica de Osasuna-Elche al contar los remates uno a uno. Eran 345 tiros
de Primera (0,35 %) y 136 de Segunda (0,4 %); ahora van a «de lejos». Las medias de tiros desde dentro del área de los
equipos bajan entre 0 y 3 puntos. De los 29 puntos «tiros desde fuera del área» evaluados en Primera 2026-27, cambia
de resultado uno (el de ese partido, de fallo a acierto) y 15 cambian una cifra sin cambiar el resultado; en Segunda
no hay ninguno. Las evaluaciones guardadas de esos partidos se han recalculado.

Después se repasaron todas las clasificaciones contra el texto de la narración (plantillas de las 99.859 jugadas de
tiro de Primera) y salieron tres fallos más, corregidos el mismo día en `pbp.py`:

- **Balón parado.** «... with a cross / headed pass following a set piece situation» se contaba como juego abierto
  porque mandaba la asistencia (centro). Eran 1.597 tiros de Primera y 736 de Segunda: el canal estaba un 12,4 % y
  un 13,7 % corto (1,44 → 1,62 tiros por equipo y partido en Primera). Con los datos corregidos, la contracción
  (k=50) y la dispersión (r=10) siguen siendo las mejores en los dos periodos y lo esperado cuadra con lo real (1,60
  y 1,58 en 2022-24; 1,59 y 1,59 en 2024-26), así que no se toca ningún ajuste. De las 6 tesis de balón parado ya
  jugadas esta temporada, una cambia de recuento (de 1 a 2) y ninguna de resultado.
- **VAR.** Hasta 2021-22 la narración trae una jugada «VAR - Goal Awarded / Not Awarded» además del gol, y se
  contaba como otro tiro y otro gol: 166 tiros y goles de más, y el marcador reconstruido salía mal en 157 partidos
  de Primera (ahora en 2 de 4.002). Afectaba a 2018-22; desde 2022-23 no hay ninguno. Además, 64 goles revisados
  («to the bottom left corner ... following VAR Review») se contaban como córner.
- **Goles de falta directa.** Venían sin zona y las faltas falladas con ella («from outside the box»), así que la
  zona «otra» era casi toda goles y cada gol de falta valía un xG cercano a 1. Ahora van a fuera del área, como las
  falladas (unos 400 goles).

Los tiros totales, los de cabeza y los de contraataque no cambian. `LECTURA_VERSION` pasa a 10 y las notas de
lectura de 2025-26 y 2026-27 se recalculan en las dos ligas. En 2026-27 no cambia de resultado ningún punto
guardado (658 de Primera y 674 de Segunda, comparados uno a uno con la versión anterior): los puntos de esta temporada
se miden con recuentos oficiales (tiros, córners, posesión), que no dependen de la narración. Queda apuntado para mirar: el xG de las dos últimas
temporadas suma un 4-5 % más que los goles (ya pasaba, un 3,7 %), seguramente porque la narración antigua se dejaba
tiros y eso sube la tasa de gol por tiro con la que se ajusta.

**Ojo con la métrica.** En recuentos sesgados hacia arriba (córners, tiros de cabeza), el error absoluto medio premia predecir la
mediana: cualquier rebaja del 10-15 % «mejora», aunque no tenga sentido. Para lo que esperamos (una media) se usa el error
cuadrático y, para los intervalos, la log-verosimilitud de la binomial negativa.

Si una lectura choca con estas conclusiones, se escribe por qué este partido es distinto; si no hay un motivo concreto,
manda el dato.

## 7. Lo que este manual NO es

No es un sistema de apuestas. Las cuotas y las combinadas son una aplicación de la lectura, no su objetivo.
Cuando se traduce a apuesta, se recomienda **como mucho dos por partido**: *la recomendada* (una simple de mercado
principal con cuota 1,50-1,80, la más probable) y *con más cuota* (la combinada conservadora del partido, 2,00-2,50).
Las dos cumplen lo que prometen en el histórico de 2015 a 2026 (60,2 % previsto frente a 61,2 % real, y 44,0 % frente a
46,2 %). En Segunda también (2022 a 2026: 60,3 % frente a 61,2 %, y 43,8 % frente a 44,4 %), con cuotas
siempre estimadas. Por debajo de 1,50 no se recomienda nada: se acierta mucho pero no paga. En esa banda, córners, tarjetas y
tiros pierden un 13-16 % (la casa cobra más margen). Todo lo demás son estimaciones: se enseñan, pero no cuentan
en el balance.
Y no sustituye ver los partidos: la narración jugada a jugada da cantidad y calidad de ocasiones, pero no
ve los movimientos sin balón, las vigilancias ni las alturas exactas de las líneas; cuando una lectura
dependa de eso, se dice.

## Fuentes de la metodología

- Momentos del juego (Tamarit) y análisis táctico por momentos: trabajos de la U. de Barcelona, U. de
  Granada y revistas *Retos* y *Cuadernos de Psicología del Deporte*.
- Estructura del informe de rival: material de la PFSA y de Total Football Analysis; The Mastermind.
- Métricas de estilo (PPDA, *field tilt*, directness, *build-up*): definiciones de Opta / Stats Perform y Sky Sports.
- Efectos del marcador: StatsBomb (*Score effects*), The Analyst (*game state*), *Frontiers in Psychology* (2023).
- Eficacia de los estilos según contexto: Fernández-Navarro et al. (LJMU, Premier League 2015-16).
