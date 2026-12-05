# Paquete de revisión · Athletic Club - Real Madrid · 06/12/2026

Solo esto y las fuentes enlazadas. No tienes el razonamiento de quien escribió la previa.

## 1. Texto a revisar

## La lectura en tres frases
El balón estará repartido, con algo más para el Madrid, y el partido se jugará en campo del Athletic más de lo que suele pasar en San Mamés. El Madrid tirará más, unos 15 remates por 13, casi siempre desde dentro del área, y le sacará partido a los córners. El Athletic defiende con la línea alta y obligará a Mbappé y Vinícius a medir bien los desmarques. El Madrid gana en el 66 % de los casos; si marca primero lo cierra ocho de cada diez veces, y si se adelanta el Athletic, el Madrid empata o remonta en el 68 %.

## La actualidad
El Madrid llega con la goleada de Anoeta (0-4) del miércoles, que borró la derrota ante el Alavés (1-2). Los cuatro goles llegaron en la segunda parte, entre el 51' y el 76', y dos fueron a balón parado: Rüdiger de cabeza y Güler de falta. Es segundo, a seis puntos del Barça. Bellingham vuelve tras cumplir su partido de sanción. Rodrygo sigue recuperándose de su lesión y Konaté, con una sobrecarga en el sóleo, es duda. El miércoles juega en Londres ante el Arsenal.

El Athletic es noveno, con 19 puntos y un partido menos. Ganó 3-4 en Málaga y el martes pasó la ronda de Copa en Soria sin sus titulares: Terzic cambió el once entero. Llega más descansado que el Madrid. Ruiz de Galarreta cumple sanción por acumulación de amarillas y Vivian sigue de baja por su lesión en el sóleo. Gerenabarrena está a una amarilla de la suspensión, y el miércoles el Athletic visita al Rayo.

## Dónde se decide
- **La presión del Madrid.** El 81 % de sus faltas las hace en campo rival, de los registros más altos de la liga. El Athletic acierta el 83 % de sus pases y no tendrá a Galarreta en la base. Si no sale limpio, el Madrid robará cerca de Unai Simón.
- **Los córners del Madrid.** Bota 7,1 por partido y aquí se esperan unos seis, cuando lo normal para un visitante es 4,3. Con Rüdiger, Huijsen y Tchouaméni, el Madrid está entre los equipos que más peligro sacan a balón parado, igual que el Athletic.
- **La línea del Athletic.** Provoca tres fueras de juego por partido, de los que más de la liga. Es el duelo de Mbappé, que tira casi cinco veces por partido, con la espalda de la defensa rojiblanca.

## Cómo puede ir
- **Si marca primero el Madrid** (70 %), lo normal es que lo cierre. El Athletic, por detrás, aprieta un 18 % más.
- **Si marca primero el Athletic** (27 %), ni así sería favorito. Por delante suele echarse atrás y genera un 23 % menos de peligro.
- El primer gol llega antes del minuto 30 en el 60 % de las simulaciones y el 0-0 es casi descartable (3 %).
- Qué vigilar: las faltas del Madrid en campo rival y sus córners. Con tres o más córners del Madrid al descanso, el partido va por donde se espera.

## Dónde puede fallar
- **Las rotaciones del Madrid.** Con el Arsenal el miércoles, Mourinho puede dar descanso a varios titulares. Un Madrid con cambios en el medio pierde parte de esa presión arriba.
- **La frescura del Athletic.** Sus titulares no juegan desde el sábado, y el Madrid viene de jugar el miércoles. San Mamés, con un Athletic intenso en la primera media hora, puede igualar el partido.
- **Las ocasiones del Athletic.** Ha marcado 3,8 goles menos de lo que dan sus ocasiones y ha encajado 8,1 más de lo que concede. Si esa racha cambia, el partido queda más abierto de lo que dicen los números.

### Tesis
1. El Madrid caerá al menos dos veces en fuera de juego ante la línea adelantada del Athletic  (`fueras_juego_visitante >= 2`, confianza 0.72)
2. El Athletic no pasará del 53 % de posesión  (`posesion_local <= 53`, confianza 0.72)
3. Al menos el 60 % de los tiros del Madrid saldrán de dentro del área  (`pct_tiros_area_visitante >= 60`, confianza 0.74)
4. El Athletic rematará al menos dos veces de cabeza  (`tiros_cabeza_local >= 2`, confianza 0.6)
5. El Madrid sacará al menos 5 córners  (`corners_visitante >= 5`, confianza 0.67)
6. Marcarán los dos  (`ambos_marcan == 1`, confianza 0.58)
7. Gana el Madrid, aunque la visita al Arsenal del miércoles puede traer rotaciones  (`resultado == 2`, confianza 0.62)

## 2. Hechos de referencia

### Resultados de la temporada (todas las competiciones, ESPN)
- **Athletic Club**
  - 19/09 Liga: en casa ante Alavés 0-0 E
  - 17/10 Liga: fuera ante Valencia 0-0 E
  - 21/10 Liga: fuera ante Levante 1-3 P
  - 25/10 Liga: en casa ante Getafe 4-0 G
  - 29/10 Copa · First Round: fuera ante AE Prat 6-1 G
  - 01/11 Liga: en casa ante Real Sociedad 2-1 G
  - 07/11 Liga: fuera ante Osasuna 1-1 E
  - 20/11 Liga: en casa ante Espanyol 0-1 P
  - 28/11 Liga: fuera ante Málaga 4-3 G
  - 01/12 Copa · Second Round: fuera ante Numancia 2-0 G
- **Real Madrid**
  - 18/10 Liga: en casa ante Sevilla 4-1 G
  - 21/10 Champions · League Phase: en casa ante RB Leipzig 4-1 G
  - 25/10 Liga: fuera ante Barcelona 2-1 G
  - 01/11 Liga: fuera ante Racing 3-0 G
  - 04/11 Champions · League Phase: fuera ante AEK Athens 3-2 G
  - 07/11 Liga: fuera ante Valencia 3-0 G
  - 21/11 Liga: en casa ante Celta de Vigo 2-1 G
  - 24/11 Champions · League Phase: en casa ante PSV Eindhoven 5-1 G
  - 28/11 Liga: en casa ante Alavés 1-2 P
  - 02/12 Liga: fuera ante Real Sociedad 4-0 G

### Próximos partidos (todas las competiciones, ESPN)
- Athletic Club: Sun 06/12 16:15 Liga: Athletic Club - Real Madrid · Wed 09/12 20:00 Liga: Rayo Vallecano - Athletic Club · Sun 13/12 16:15 Liga: Deportivo - Athletic Club
- Real Madrid: Sun 06/12 16:15 Liga: Athletic Club - Real Madrid · Wed 09/12 21:00 Champions: Arsenal - Real Madrid · Sun 13/12 21:00 Liga: Real Madrid - Osasuna

### Goles de sus dos últimos partidos (minuto y autor, narración de ESPN, en inglés)
- Athletic Club · 28/11 Athletic Club at Málaga: 27' Goal! Malaga 0, Athletic Club 1. Oihan Sancet (Athletic Club) right footed shot from the centre of the box to the centre of the goal. Assisted by Nico | 34' Goal! Malaga 0, Athletic Club 2. Alex Berenguer (Athletic Club) left footed shot from very close range to the bottom left corner. | 36' Goal! Malaga 1, Athletic Club 2. Jens Cajuste (Malaga) right footed shot from the right side of the box to the bottom left corner. Assisted by David L | 38' Goal! Malaga 1, Athletic Club 3. Nico Williams (Athletic Club) right footed shot from the centre of the box to the high centre of the goal. Assisted b | 44' Goal! Malaga 1, Athletic Club 4. Hugo Rincón (Athletic Club) left footed shot from the centre of the box to the centre of the goal. | 49' Goal! Malaga 2, Athletic Club 4. Adrián Niño (Malaga) right footed shot from the centre of the box to the high centre of the goal. | 82' Goal! Malaga 3, Athletic Club 4. Adrián Niño (Malaga) right footed shot from the centre of the box to the centre of the goal.
- Athletic Club · 01/12 Athletic Club at Numancia: 41' Goal! Numancia 0, Athletic Club 1. Nico Serrano (Athletic Club) left footed shot from the centre of the box to the centre of the goal. Assisted by Rob | 81' Goal! Numancia 0, Athletic Club 2. Mikel Jauregizar (Athletic Club) left footed shot from the centre of the box to the bottom left corner following a 
- Real Madrid · 28/11 Alavés at Real Madrid: 22' Goal! Real Madrid 0, Alaves 1. Toni Martínez (Alaves) left footed shot from the centre of the box to the bottom left corner following a fast break. | 61' Goal! Real Madrid 0, Alaves 2. Ángel Pérez (Alaves) right footed shot from very close range to the bottom left corner. Assisted by Mariano Díaz. | 69' Goal! Real Madrid 1, Alaves 2. Kylian Mbappé (Real Madrid) left footed shot from the centre of the box to the high centre of the goal. Assisted by Jud
- Real Madrid · 02/12 Real Madrid at Real Sociedad: 51' Goal! Real Sociedad 0, Real Madrid 1. Eduardo Camavinga (Real Madrid) left footed shot from the centre of the box to the top right corner. Assisted by | 65' Goal! Real Sociedad 0, Real Madrid 2. Antonio Rüdiger (Real Madrid) header from very close range to the high centre of the goal. Assisted by Arda Güle | 71' Goal! Real Sociedad 0, Real Madrid 3. Arda Güler (Real Madrid) from a free kick with a left footed shot to the bottom left corner. | 76' Goal! Real Sociedad 0, Real Madrid 4. Vinícius Júnior (Real Madrid) right footed shot from the centre of the box to the bottom left corner. Assisted b

### Clasificación oficial ahora (ESPN, con los desempates de LaLiga): manda sobre la calculada
- Athletic Club: 9.º · 19 pts en 13
- Real Madrid: 2.º · 36 pts en 15

### Clasificación calculada con los resultados (20 equipos; el orden de empatados puede no ser el oficial)
- Athletic Club: 9.º · 19 pts en 13 (5G 4E 4P) · goles 19-15 · puntos en casa 11, fuera 8
- Real Madrid: 2.º · 36 pts en 15 (12G 0E 3P) · goles 38-13 · puntos en casa 18, fuera 18
- Referencias: 1.º Barcelona 42, 2.º Real Madrid 36, 4.º Real Betis 27, 6.º Real Sociedad 22, 17.º Getafe 13, 18.º Levante 12

### Entrenadores
- Athletic Club: Edin Terzić (desde 2026-05-01)
- Real Madrid: José Mourinho (desde 2026-01-01)

### Sanciones (calculadas con las tarjetas de liga; pueden fallar si un ciclo se reinicia o se recurre)
- Athletic Club · sancionados: Iñigo Ruiz de Galarreta (ciclo de amarillas (5.ª)) · apercibidos: Beñat Gerenabarrena (4)
- Real Madrid · sancionados: ninguno · apercibidos: ninguno

## Convocatoria y bajas
**La convocatoria oficial aún no ha salido.** Solo cuentan como bajas las registradas con fuente (abajo). Una noticia de lesión u operación no es una baja hasta que el club o el entrenador lo confirmen o el jugador no entre en la lista; si no está claro, no lo escribas.
- Bajas registradas de Athletic Club: Vivian (https://www.marca.com/futbol/athletic/2026/12/03/athletic-prepara-recibir-real-madrid-vivian.html)
  · prensa 2026-12-04T14:34 Marca: El Athletic vuelve a Los Cármenes: el recuerdo de Yuri y una década sin ganar — https://www.marca.com/futbol/copa-rey/2026/12/04/athletic-vuelve-carmenes-recuerdo-yuri-decada-ganar.html
  · prensa 2026-12-03T06:30 Mundo Deportivo: Jauregizar trabaja para revertir su situación en el Athletic — https://www.mundodeportivo.com/futbol/athletic-bilbao/20261203/1004258433/jauregizar-trabaja-revertir-situacion-athletic.html
  · prensa 2026-12-02T12:15 Marca: El expediente Djaló abre otra carpeta — https://www.marca.com/futbol/athletic/2026/12/02/expediente-djalo-abre-carpeta.html
- Bajas registradas de Real Madrid: Rodrygo (https://www.marca.com/futbol/real-madrid/2026/12/02/rodrygo-cambia-chip.html)
  · prensa 2026-12-04T08:21 Relevo: El Real Madrid gana el primer Clásico europeo y el Valencia asalta Estambul — https://www.relevo.com/baloncesto/el-real-madrid-gana-el-primer-clasico-europeo-y-el-valencia-asalta-estambul.html
  · prensa 2026-12-04T05:20 Marca: Aranda vuelve a ser el 'rey del regate': "Todo el mundo conoce sus cualidades" — https://www.marca.com/futbol/liga-portuguesa/2026/12/04/aranda-vuelve-rey-regate-mundo-conoce-cualidades.html
  · prensa 2026-12-03T13:07 Marca: Los córners del Real Madrid ya son dignos de estudio — https://www.marca.com/futbol/real-madrid/2026/12/03/corners-real-madrid-son-dignos-estudio.html
  · prensa 2026-12-03T10:30 Relevo: El primer Clásico del curso detiene la Euroliga: Real Madrid y Barcelona huyen de las bajas en la capital — https://www.relevo.com/baloncesto/euroliga-masculina/real-madrid-barcelona-euroliga-bajas.html
  · prensa 2026-12-03T08:35 Mundo Deportivo: El árbitro denuncia el retraso de la Real Sociedad y Real Madrid y puede haber sanción a los entrenadores — https://www.mundodeportivo.com/futbol/real-sociedad/20261203/1004258655/arbitro-denuncia-retraso-real-sociedad-real-madrid-haber-sancion-entrenadores.html
  · prensa 2026-12-02T20:44 Marca: González Fuertes carga contra Mourinho: "A ver cuántas veces acaba en el banquillo con Sánchez Martínez…" — https://www.marca.com/radio/2026/12/02/gonzalez-fuertes-carga-mourinho-ver-veces-acaba-banquillo-sanchez-martinez.html
  · prensa 2026-12-02T19:17 Marca: Mbappé, Vinicius y Diomande, en el punto de mira: “Juega para el Kylian Mbappé F.C., y son tres inhábiles” — https://www.marca.com/radio/2026/12/02/mbappe-vinicius-diomande-punto-mira-juega-kylian-mbappe-f-c-son-tres-inhabiles.html
  · prensa 2026-12-02T13:10 Marca: Bellingham se queda fuera — https://www.marca.com/futbol/real-madrid/2026/12/02/bellingham-queda-fuera.html

### Prensa sobre lesiones, listas, sanciones y descartes (7 días)
- 2026-12-04T14:34 · Marca · El Athletic vuelve a Los Cármenes: el recuerdo de Yuri y una década sin ganar — Los rojiblancos visitarán al Granada el 16 de diciembre en los dieciseisavos de Copa, un cruce con pleno bilbaíno en el torneo pero con una larga sequía en territorio nazarí.  Leer — https://www.marca.com/futbol/copa-rey/2026/12/04/athletic-vuelve-carmenes-recuerdo-yuri-decada-ganar.html
- 2026-12-04T08:21 · Relevo · El Real Madrid gana el primer Clásico europeo y el Valencia asalta Estambul — Valencia y Baskonia también ganan en la jornada 15 de la Euroliga, y el Barça, con cuatro derrotas seguidas, baja al undécimo puesto.
The post El Real Madrid gana el primer Clásico europeo y el Valencia asalta Estambul a — https://www.relevo.com/baloncesto/el-real-madrid-gana-el-primer-clasico-europeo-y-el-valencia-asalta-estambul.html
- 2026-12-04T05:20 · Marca · Aranda vuelve a ser el 'rey del regate': "Todo el mundo conoce sus cualidades" — El canterano del Real Madrid lidera el ránking de 'dribblings' tras superar una rotura de cruzado  Leer — https://www.marca.com/futbol/liga-portuguesa/2026/12/04/aranda-vuelve-rey-regate-mundo-conoce-cualidades.html
- 2026-12-03T13:07 · Marca · Los córners del Real Madrid ya son dignos de estudio — El equipo de Mou suma siete goles de saque de esquina, más que en toda la temporada pasada, y empieza a situarse entre los grandes especialistas del fútbol europeo  Leer — https://www.marca.com/futbol/real-madrid/2026/12/03/corners-real-madrid-son-dignos-estudio.html
- 2026-12-03T10:30 · Relevo · El primer Clásico del curso detiene la Euroliga: Real Madrid y Barcelona huyen de las bajas en la capital — Los de Pedro Martínez y Aleksander Sekulic llegan con ausencias y tendencias dispares, pero con el mismo récorden la máxima competición continental (8-6).
The post El primer Clásico del curso detiene la Euroliga: Real Ma — https://www.relevo.com/baloncesto/euroliga-masculina/real-madrid-barcelona-euroliga-bajas.html
- 2026-12-03T08:35 · Mundo Deportivo · El árbitro denuncia el retraso de la Real Sociedad y Real Madrid y puede haber sanción a los entrenadores — La goleada del Real Madrid en el estadio de Anoeta por 0-4 ante la Real Sociedad veremos ahora si tiene consecuencias disciplinarias para los dos equipos, y más allá de los jugadores amonestados. Podrían ser sancionados  — https://www.mundodeportivo.com/futbol/real-sociedad/20261203/1004258655/arbitro-denuncia-retraso-real-sociedad-real-madrid-haber-sancion-entrenadores.html
- 2026-12-03T06:30 · Mundo Deportivo · Jauregizar trabaja para revertir su situación en el Athletic — <b>Mikel Jauregizar</b> está viviendo un momento al que no estaba acostumbrado. El centrocampista de Bermeo ha perdido la titularidad en la sala de máquinas después de ser un fijo para Valverde en las dos temporadas ante — https://www.mundodeportivo.com/futbol/athletic-bilbao/20261203/1004258433/jauregizar-trabaja-revertir-situacion-athletic.html
- 2026-12-02T20:44 · Marca · González Fuertes carga contra Mourinho: "A ver cuántas veces acaba en el banquillo con Sánchez Martínez…" — El analista arbitral de Radio MARCA respondió al técnico luso  Leer — https://www.marca.com/radio/2026/12/02/gonzalez-fuertes-carga-mourinho-ver-veces-acaba-banquillo-sanchez-martinez.html
- 2026-12-02T19:17 · Marca · Mbappé, Vinicius y Diomande, en el punto de mira: “Juega para el Kylian Mbappé F.C., y son tres inhábiles” — El futbolista francés centró buena parte de las críticas tras unos primeros minutos grises ante la Real Sociedad  Leer — https://www.marca.com/radio/2026/12/02/mbappe-vinicius-diomande-punto-mira-juega-kylian-mbappe-f-c-son-tres-inhabiles.html
- 2026-12-02T13:10 · Marca · Bellingham se queda fuera — El Comité de Apelación desestima el recurso del Real Madrid y confirma el partido de sanción al centrocampista inglés, que había entrado en la convocatoria y viajó ayer con el equipo a San Sebastián  Leer — https://www.marca.com/futbol/real-madrid/2026/12/02/bellingham-queda-fuera.html
- 2026-12-02T12:15 · Marca · El expediente Djaló abre otra carpeta — Vuelve a contar después de tres meses sin hacerlo y fue intrascendente frente al Numancia  Leer — https://www.marca.com/futbol/athletic/2026/12/02/expediente-djalo-abre-carpeta.html
- 2026-12-02T09:58 · Mundo Deportivo · "Lo que viví en el Real Madrid fue un shock, una pesadilla" — El exfutbolista nigeriano <b>Mutiu Adepoju</b>, de 55 años, repasó en una entrevista concedida al diario <b>'As'</b> lo que vivió cuando fichó por el <b>Real Madrid</b>, con el que no llegó a debutar en el primer equipo  — https://www.mundodeportivo.com/futbol/real-madrid/20261202/1004258239/mutiu.html
- 2026-12-01T23:35 · Marca · Rodrygo cambia el chip — Mourinho destaca el cambio de actitud del brasileño, que ha dado un paso adelante en su recuperación y trabaja con mayor intensidad  Leer — https://www.marca.com/futbol/real-madrid/2026/12/02/rodrygo-cambia-chip.html
- 2026-12-01T22:38 · Marca · Terzic: "Ha sido un partido de control y dominio, con objetivos cumplidos" — El técnico se felicita por la respuesta ofrecida por los futbolistas menos habituales  Leer — https://www.marca.com/futbol/copa-rey/2026/12/01/terzic-sido-partido-control-dominio-objetivos-cumplidos.html
- 2026-12-01T16:30 · Mundo Deportivo · Se esfuma la inversión de Gasol por la oposición del Real Madrid y la Liga F trabaja con otra opción — <b>Pau Gasol</b> quiso darle un empujón al crecimiento del fútbol femenino español con una inversión millonaria junto a&nbsp;<b>Fortified Partners</b> y otros inversores para aportar 55 millones a la <b>Liga F</b>. Un ac — https://www.mundodeportivo.com/futbol/20261201/1004258006/esfuma-inversion-pau-gasol-oposicion-real-madrid-liga-f-trabaja-opcion.html
- 2026-12-01T16:09 · Marca · Sólo seis supervivientes del último triunfo ante el Real Madrid en Anoeta — Álex Remiro, Igor Zubeldia, Aihen Muñoz, Take Kubo, Mikel Oyarzabal y Jon Pacheco son los únicos seis convocados de la Real que estuvieron en el 2-0 de hace tres años y medio  Leer — https://www.marca.com/futbol/real-sociedad/2026/12/01/seis-supervivientes-ultimo-triunfo-real-madrid-anoeta.html
- 2026-12-01T16:01 · Marca · Konaté, baja para Anoeta... y duda para Bilbao — . El central francés sufre una sobrecarga en el músculo sóleo de la pierna derecha  Leer — https://www.marca.com/futbol/real-madrid/2026/12/01/konate-baja-anoeta-duda-bilbao.html
- 2026-12-01T15:51 · Mundo Deportivo · Una baja inesperada de última hora en el Real Madrid para visitar a la Real — El <b>Real</b> <b>Madrid</b> completó el último entrenamiento de cara al duelo de este miércoles ante la Real Sociedad y lo hizo con la ausencia en el mismo de <b>Ibrahima</b> <b>Konaté</b> que, según informa la Cadena C — https://www.mundodeportivo.com/futbol/real-madrid/20261201/1004258004/baja-inesperada-ultima-hora-real-madrid-visitar-real.html
- 2026-12-01T13:32 · Marca · Óskarsson entra 'a la segunda' en la lista — El islandés está finalmente entre los 25 citados por Matarazzo para recibir al Real Madrid, pese a no entrenar hoy con sus compañeros y no figurar en una primera convocatoria  Leer — https://www.marca.com/futbol/real-sociedad/2026/12/01/oskarsson-entra-segunda-lista.html
- 2026-12-01T11:33 · Marca · Zubeldia entrena, pero Óskarsson no y podría ser baja para recibir al Real Madrid — El islandés, que fue sustituido el domingo pasado en el descanso podría no estar ante los blancos en una cita que finalmente parece no se va a perder el de Azkoitia  Leer — https://www.marca.com/futbol/real-sociedad/2026/12/01/zubeldia-entrena-oskarsson-podria-baja-recibir-real-madrid.html
- 2026-12-01T10:21 · Mundo Deportivo · El Real Madrid de las sanciones — Si una apelación no lo remedia,<b> Jude Bellingham </b>se perderá la visita del <b>Real Madrid</b> a la Real Sociedad por sanción, después de ser expulsado ante el Alavés por doble amonestación, en una temporada en la qu — https://www.mundodeportivo.com/futbol/real-madrid/20261201/1004257796/real-madrid-sanciones.html
- 2026-11-30T22:17 · Marca · La República Independiente de Mbappé — El sábado se convirtió en el primer jugador de las grandes Ligas en alcanzar los 20 goles; el domingo, Raphinha se unió a la lista  Leer — https://www.marca.com/futbol/real-madrid/2026/11/30/republica-independiente-mbappe.html
- 2026-11-30T20:36 · Marca · Javier Casquero no duda: “No le quitaría jamás del partido, es el jugador más importante del Madrid” — El exfutbolista se pasó por ‘La Pizarra de Quintana’ para analizar la situación del conjunto blanco  Leer — https://www.marca.com/radio/2026/11/30/javier-casquero-duda-le-quitaria-jamas-partido-jugador-importante-madrid.html
- 2026-11-30T19:19 · Marca · La sombra de Vinicius enciende la mecha: "Ancelotti está fracasando y Xabi Alonso es la vergüenza del Chelsea" — Javier Tintó, en 'Otra Ronda', criticó duramente al técnico italiano y al español para defender al futbolista brasileño  Leer — https://www.marca.com/radio/2026/11/30/sombra-vinicius-enciende-mecha-ancelotti-fracasando-xabi-alonso-vergueenza-chelsea.html
- 2026-11-30T15:12 · Marca · Zubeldia sigue de baja a dos días de que la Real reciba al Real Madrid — El central de Azkoitia, que fue baja de última hora ante el Sevilla por enfermedad, no ha estado con sus compañeros en el ensayo de este lunes  Leer — https://www.marca.com/futbol/real-sociedad/2026/11/30/zubeldia-sigue-baja-dos-dias-real-reciba-real-madrid.html
- 2026-11-30T12:09 · Mundo Deportivo · El Real Madrid vuelve al trabajo para preparar el duelo ante la Real Sociedad — El <b>Real</b> <b>Madrid</b> volvió al trabajo en Valdebebas tras su día descanso posterior a la derrota frente al <b>Alavés</b> (1-2) y lo hizo con la mente puesta en el duelo de este miércoles ante la Real Sociedad (19 — https://www.mundodeportivo.com/futbol/real-madrid/20261130/1004257341/real-madrid-vuelve-trabajo-prerar-duelo-real-sociedad.html
- 2026-11-30T11:52 · Marca · El Real Madrid recurre la segunda amarilla a Bellingham — El jugador es baja para el parido ante la Real tras ver la segunda tarjeta en la jugada del posible penalti  Leer — https://www.marca.com/futbol/real-madrid/2026/11/30/real-madrid-recurre-segunda-amarilla-bellingham.html
- 2026-11-30T09:38 · Mundo Deportivo · El récord histórico de Silvia Cristóbal con el Real Madrid que supera a Iker Casillas — <b>Silvia Cristóbal </b>vivió una jornada inolvidable en el amistoso entre España y Chile, preparatorio para el próximo Mundial de Brasil. La joven futbolista del Real Madrid debutó con la selección absoluta a los 18 año — https://www.mundodeportivo.com/futbol/femenino/seleccion-espanola/20261130/1004257248/record-historico-silvia-cristobal-real-madrid-supera-iker-casillas.html
- 2026-11-30T08:49 · Marca · Aramburu, sancionado ante el Real Madrid — El defensa venezolano, titular habitual, vio la quinta amarilla frente al Sevilla  Leer — https://www.marca.com/futbol/real-sociedad/2026/11/30/aramburu-sancionado-real-madrid.html
- 2026-11-30T07:00 · Mundo Deportivo · Terzic ha dado minutos a 30 jugadores desde su llegada al Athletic — Terzic ha utilizado hasta la fecha a un total de 30 jugadores en partidos de competición oficial. A los 27 empleados en la Liga hasta la fecha hay que sumarles además al portero Padilla, a Selton y al ahora lesionado Ari — https://www.mundodeportivo.com/futbol/athletic-bilbao/20261130/1004257161/terzic-dado-minutos-30-jugadores-llegada-athletic.html
- 2026-11-29T13:19 · Marca · Sancet vuelve a ver puerta casi tres meses después — Fue uno de los futbolistas que tomó la palabra tras la victoria en Málaga  Leer — https://www.marca.com/futbol/athletic/2026/11/29/sancet-vuelve-ver-puerta-tres-meses-despues.html

### Resto de la prensa reciente
- 2026-12-05T11:47 · Mundo Deportivo · El Real Madrid ya tiene fecha y hora para el primer partido del año — Apenas quedan unos pocos partidos de este 2026 y es por eso que, como el calendario no para, ya se están configurando los primeros duelos del año próximo, el 2027.&nbsp; — https://www.mundodeportivo.com/futbol/real-madrid/20261205/1004259465/real-madrid-fecha-hora-primer-partido-ano.html
- 2026-12-05T11:10 · Marca · La montaña rusa de Camavinga — Su gol en Anoeta le coloca de nuevo ante el reto de alcanzar la regularidad que se le niega desde su llegada al Madrid  Leer — https://www.marca.com/futbol/real-madrid/2026/12/05/montana-rusa-camavinga.html
- 2026-12-05T10:02 · Marca · Bellingham y la batalla por 'Jude': el negocio de un nombre que no le pertenece en exclusiva — La Oficina de Propiedad Intelectual de la Unión Europea rechaza la oposición de la sociedad del madridista al registro de una marca que utiliza su nombre de pila: los casos de Cristiano, Messi y Neymar marcan un camino q — https://www.marca.com/futbol/real-madrid/2026/12/05/bellingham-batalla-jude-negocio-nombre-le-pertenece-exclusiva.html
- 2026-12-05T08:55 · Mundo Deportivo · Real Madrid TV, contra Deco — <b>Deco</b>, director deportivo del <b>FC Barcelona</b>, tomó parte este viernes en la séptima edición del <b>Partido Solidario de las Estrellas</b> que tuvo lugar en el Pabellón de Can Vinader en Castelldefels (Barcelon — https://www.mundodeportivo.com/futbol/fc-barcelona/20261205/1004259422/real-madrid-tv-deco.html
- 2026-12-05T07:40 · Marca · Real Madrid TV replica a Deco por el caso Negreira con un “lo saben de sobra” — La televisión del club blanco responde al director deportivo del Barça, que ironizó sobre lo que saben los jugadores madridistas del exárbitro  Leer — https://www.marca.com/futbol/real-madrid/2026/12/05/real-madrid-tv-replica-deco-caso-negreira-sobra.html
- 2026-12-05T07:35 · Mundo Deportivo · Los fichajes del Athletic que sintonizan por su banda — El encuentro del martes en Los Pajaritos permitió, entre otras cosas, ver en acción a dos de los fichajes más costosos a lo largo de la historia del Athletic. Ambos llegaron a compartir la banda derecha por momentos. Are — https://www.mundodeportivo.com/futbol/athletic-bilbao/20261205/1004259350/fichajes-athletic-sintonizan-banda.html
- 2026-12-05T06:45 · Mundo Deportivo · Las dudas de Terzic ante el Real Madrid persisten — Las dudas en torno a la posible alineación del Athletic frente al Real Madrid persisten falta tan sólo de un día para la celebración del encuentro. Terzic ofreció algunas pistas respecto a sus intenciones de cara al clás — https://www.mundodeportivo.com/futbol/athletic-bilbao/20261205/1004259348/dudas-terzic-real-madrid-persisten.html
- 2026-12-05T06:39 · Marca · A vueltas con el realizador de TV: ¿Tiene alguna influencia en lo que se muestra en el VAR? — Mourinho puso en el foco al realizador del Real Madrid-Alavés tras la expulsión de Bellingham  Leer — https://www.marca.com/futbol/real-madrid/2026/12/05/vueltas-realizador-tv-influencia-muestra-var.html
- 2026-12-05T06:30 · Mundo Deportivo · Pacheta tiene su historia con el Athletic — El <b>Athletic </b>marcha de <b>Soria </b>a <b>Granada </b>en <b>Copa </b>con <b>Pacheta </b>como hilo conductor. El técnico del conjunto andaluz, rival de los leones en dieciseisavos, es todo un icono del <b>Numancia</b — https://www.mundodeportivo.com/futbol/athletic-bilbao/20261205/1004259274/pacheta-historia-athletic.html
- 2026-12-05T06:00 · Mundo Deportivo · La guinda de la dificultad para el Athletic — La suerte le fue esquiva al <b>Athletic </b>en el sorteo de los <b>dieciseisavos de la Copa del Rey Mapfre</b> celebrado ayer. Tenía un 78 % de opciones de medirse a un<b> Primera RFEF </b>y la moneda cayó del lado del 2 — https://www.mundodeportivo.com/futbol/athletic-bilbao/20261205/1004259271/guinda-dificultad-athletic.html
- 2026-12-04T22:48 · Marca · Bellingham, la última pieza del blindaje — El club quiere blindar a los centrocampistas sobre los que pretende construir su futuro y el inglés será el último en sumarse a una apuesta a largo plazo • Bellingham es la operación clave  Leer — https://www.marca.com/futbol/real-madrid/2026/12/04/bellingham-ultima-pieza-blindaje.html
- 2026-12-04T18:47 · Mundo Deportivo · Ya hay día y hora del Ávila-Real Madrid — El <b>Real Ávila (2ª RFEF)</b> se medirá a<b>l Real Madrid</b> el próximo jueves, 17 de diciembre (21 horas), en partido correspondiente a la eliminatoria de dieciseisavos de final de la <b>Copa del Rey</b>. Un día antes — https://www.mundodeportivo.com/futbol/real-madrid/20261204/1004259277/hay-dia-hora-avila-real-madrid.html
- 2026-12-04T18:39 · Marca · Deco: "¿Los gatos de Mourinho? Yo no sé dónde están..." — El Director Deportivo analiza la actualidad culé  Leer — https://www.marca.com/futbol/barcelona/2026/12/04/deco-gatos-mourinho-estan.html
- 2026-12-04T16:37 · Marca · Ver un partido siguiendo sólo a Mbappé o Lamine Yamal: así será el fútbol del futuro — La inteligencia artificial, las retransmisiones personalizadas y la irrupción de plataformas como Netflix, Amazon o YouTube revolucionan el negocio audiovisual del deporte  Leer — https://www.marca.com/futbol/2026/12/04/ver-partido-siguiendo-mbappe-lamine-yamal-asi-sera-futbol-futuro.html
- 2026-12-04T16:18 · Mundo Deportivo · "La mayoría del vestuario" quería a Real Madrid o Barcelona — El portero <b>Chema Leobalde</b>, uno de los héroes de la clasificación del <b>Arosa </b>para los dieciseisavos de final de la <b>Copa del Rey</b> tras eliminar al <b>Celta</b>, reconoció este viernes, tras conocer que s — https://www.mundodeportivo.com/futbol/atletico-madrid/20261204/1004259232/mayoria-vestuario-queria-real-madrid-barcelona.html
- 2026-12-04T16:15 · Mundo Deportivo · El Granada le trae buenos recuerdos al Athletic — 60 partidos oficiales han disputado <b>Granada</b> y <b>Athletic </b>a lo largo de la historia. En ese total aparecen<b> tres eliminatorias de Copa, todas a doble partido y con resultado favorable para los leones.</b> Ha — https://www.mundodeportivo.com/futbol/athletic-bilbao/20261204/1004259231/granada-le-trae-buenos-recuerdos-athletic.html
- 2026-12-04T15:53 · Mundo Deportivo · El alcalde de Ávila avisa al Real Madrid: "Pasaremos a la siguiente ronda" — El <b>Real Ávila</b>, equipo de Segunda Federación, ha conocido este viernes a su rival en dieciseisavos de Copa del Rey: el Real Madrid. El alcalde de la ciudad, <b>Jesús Manuel Sánchez Cabrera</b>, ha calificado de "su — https://www.mundodeportivo.com/futbol/20261204/1004259222/alcalde-avila-avisa-real-madrid-pasaremos-siguiente-ronda.html
- 2026-12-04T15:13 · Marca · Güler entra en el 'Big Three' junto a Mbappé y Bellingham — Con la temporada lejos de su ecuador, Arda ve cerca romper sus techos de goles y asistencias, a lo que suma galones de imprescindible  Leer — https://www.marca.com/futbol/real-madrid/2026/12/04/gueler-entra-big-three-mbappe-bellingham.html
- 2026-12-04T14:34 · Marca · Aburto, tras la renuncia de Donostia al Mundial de 2030: “No me han gustado las formas” — El alcalde confirma que Bilbao seguirá adelante con su candidatura  Leer — https://www.marca.com/futbol/athletic/2026/12/04/aburto-renuncia-donostia-mundial-2030-me-han-gustado-formas.html
- 2026-12-04T14:21 · Marca · Tebas: "El Real Madrid ha creado un estilo de victimismo y egocentrismo" — El presidente de LaLiga repartió críticas en un acto en Málaga  Leer — https://www.marca.com/futbol/primera-division/2026/12/04/tebas-real-madrid-creado-estilo-victimismo-egocentrismo.html
- 2026-12-04T14:11 · Mundo Deportivo · El Real Ávila, rival del Real Madrid en dieciseisavos — El <b>Real Madrid</b> se medirá al<b> Real Ávila</b>, de Segunda Federación, en los <a href="https://www.mundodeportivo.com/futbol/copa-del-rey/20261204/1004259144/asi-quedan-dieciseisavos-copa-rey.html">dieciseisavos de — https://www.mundodeportivo.com/futbol/20261204/1004259197/real-avila-rival-real-madrid-dieciseisavos.html
- 2026-12-04T13:36 · Marca · Ávila, un inédito ante el Madrid — Penúltimo en su grupo de Segunda RFEF... se verán por primera vez las caras en la historia  Leer — https://www.marca.com/futbol/real-madrid/2026/12/04/avila-inedito-madrid.html
- 2026-12-04T12:47 · Mundo Deportivo · La siguiente estación para el Athletic es en Granada — Aumenta la dificultad notablemente para el <b>Athletic </b>en la <b>Copa del Rey Mapfre</b>. Después de superar en las anteriores eliminatorias al <b>Prat</b>, de regional, y al <b>Numancia</b>, de Segunda RFEF,<b> en lo — https://www.mundodeportivo.com/futbol/athletic-bilbao/20261204/1004259167/siguiente-estacion-athletic-granada.html
- 2026-12-04T12:24 · Marca · Ávila-Real Madrid y Zaragoza- Barça — Sorteados los dieciseisavos de la Copa del Rey con Atleti ante Arosa y Real Sociedad ante Reus  Leer — https://www.marca.com/futbol/copa-rey/2026/12/04/avila-real-madrid-zaragoza-barca.html
- 2026-12-04T11:41 · ESPN · Real Madrid captain Federico Valverde signs new contract, extends stay to 2031 — Real Madrid captain Federico Valverde has agreed a new contract which will run until 2031, the club confirmed on Friday. — https://www.espn.com/soccer/story/_/id/50683595/real-madrid-federico-valverde-new-deal-2031

## 3. Dossier completo del motor (estadística, estilo, árbitro, lectura)
/home/user/laliga-predictor/data/dossiers/2026-27_AthleticClub_RealMadrid.md