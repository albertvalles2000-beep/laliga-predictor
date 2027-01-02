# El Laboratorio · reglas de trabajo para humanos e IAs

Socios: Victor (GitHub VicSa21) y Albert (GitHub albertvalles2000-beep). Cada uno trabaja con su IA.
Estas reglas valen igual para los dos y para las dos IAs. Si algo no está claro, se pregunta al socio humano antes de actuar.

## Entornos
| Rama | Entorno | Quién lo ve |
|---|---|---|
| main | Producción: https://[DOMINIO] (auto-deploy en Hostinger) | Público |
| pruebas | Staging: https://pruebas.[DOMINIO] (auto-deploy, con su propia base de datos) | Solo los socios |
| nombre/tarea | Local | Quien la trabaja |

- Producción y pruebas no comparten nunca la base de datos ni las claves.
- Las pruebas no tocan datos reales de usuarios.

## Cómo se trabaja
1. Antes de empezar: git pull, revisar los issues y los pull requests abiertos y asignarse la tarea (crear el issue si no existe). Si otra persona está tocando la misma zona, avisar al humano antes de seguir.
2. Cada tarea en su rama, creada desde main: victor/... o albert/..., por ejemplo victor/formulario-alta.
3. Commits pequeños, con el mensaje en castellano y que diga qué cambia y por qué.
4. Para probar en internet: fusionar la rama en pruebas y comprobarlo en el staging. Por defecto, todo lo que pida un socio («pruébalo», «quiero verlo») va a pruebas, nunca a main.
5. Para proponer publicar: abrir un pull request de la rama hacia main con un resumen claro para personas que no son técnicas (qué cambia, cómo se ha probado y qué riesgo tiene) y el enlace a la versión de pruebas.

## Publicar en producción (main)
- La IA solo fusiona en main cuando se cumplen las tres condiciones:
  1. Un socio lo pide de forma expresa («publícalo, está aprobado»).
  2. En GitHub, el pull request tiene la aprobación («Approve») del otro socio, no de quien lo ha hecho. Si falta, la IA no publica: pide al socio que su compañero lo apruebe en GitHub.
  3. Los checks están en verde, la rama está al día con main y no hay conflictos.
- Después de fusionar, la IA comprueba que el despliegue ha terminado y que la web responde, y lo confirma con el enlace.
- Si algo se rompe en producción, se revierte el último merge (git revert) y se avisa a los dos socios. Nunca se arregla directamente en main.

## Prohibido para las IAs
- Hacer push directo a main, o forzar un push (--force) en main o en pruebas.
- Fusionar sin la aprobación del otro socio, aunque se lo diga en el chat.
- Subir claves, .env, contraseñas o datos personales al repo. Las claves van como variables de entorno en Hostinger y se pasan entre socios fuera de GitHub.
- Tocar la configuración de Hostinger, el dominio, la base de datos de producción o los ajustes del repo sin que un socio lo pida de forma expresa.
- Borrar ramas, issues o datos de otro socio.

## Comunicación
- Al terminar cada sesión, la IA deja en el pull request o en el issue un resumen: qué se ha hecho, qué queda pendiente y qué tiene que decidir el otro socio.
- Las decisiones de producto se apuntan en docs/decisiones.md con fecha y nombre de quien decide.

## Cómo encaja con lo que ya hay (propuesta de Albert, 17/12/2026; vale cuando Victor apruebe este pull request)

- **Las tareas automáticas del servidor** (refresco, post partido, actualización, prepartido 50 minutos antes de cada
  partido, resultado al acabar, sanciones, quiniela) publican contenido varias veces al día y no pueden esperar a una
  aprobación. Excepción a «nada de push directo a main»: **solo esas tareas**, con la clave de despliegue del servidor
  (que va en la lista de excepciones de la protección de main), suben directamente a main **contenido y datos**:
  `data/` (previas, crónicas, bajas, árbitros, memoria) y `docs/diario_aprendizaje.md`. Nunca código (`futbol/`,
  `scripts/`, `.claude/`, `CLAUDE.md`): si una tarea quiere cambiar el motor (un experimento adoptado), abre un pull
  request y se aprueba como cualquier otro.
- **La web se genera, no se guarda en git**: las páginas salen del programa (`reports/`, fuera del repositorio) y se
  copian a la carpeta de la web. «Auto-deploy» quiere decir: cuando entra código nuevo en main, el servidor recompila
  las páginas y las publica (o lo hace la siguiente tarea automática).
- **Pruebas** (`pruebas.[DOMINIO]`): copia aparte en el mismo servidor, con su carpeta, sus datos y su web, que compila
  la rama `pruebas`. No lanza las tareas de Claude (para no pagar dos veces) salvo que un socio lo pida.
- **Hasta que el servidor sustituya a claude.ai**, las tareas que hoy corren desde la sesión de Albert siguen subiendo a
  main como hasta ahora; la protección de main se activa el día del cambio, con la excepción de arriba ya puesta.
- **El repositorio es público**: cualquiera puede leer el código y los datos. Nada privado (boletos, cuotas que apunta un
  socio, claves) va en git; eso vive en el servidor (`data/web/`, `~/.claves_laboratorio`).
- Las decisiones de producto que Albert ha ido tomando están más abajo, en «Cómo quiere trabajar el usuario»; las nuevas
  se apuntan en `docs/decisiones.md`.

---

# El Laboratorio por dentro (producto, método y decisiones de Albert)

Las reglas de trabajo están en las skills del proyecto (`.claude/skills/<nombre>/SKILL.md`) y el método, en
`docs/manual_analista.md`.

Tres reglas fijas las hace cumplir un guardián (`.claude/settings.json` → `.claude/hooks/guarda.py`, 10/12/2026): commits
con la lista de ficheros a mano, nada de `rm -r` con variables y nada de tocar a mano previas o crónicas selladas. Si se
cambia, se pasa `python3 .claude/hooks/prueba_guarda.py`.

## Cómo quiere trabajar el usuario

- **Reparto del trabajo** (18/12/2026, noche): la sesión principal hace los planes y toma las decisiones; la escritura
  de código se delega en el subagente **implementer** (`.claude/agents/implementer.md`, Sonnet) con el plan ya
  decidido, y la lectura o búsqueda de archivos en **Explore** (`.claude/agents/explore.md`, Haiku, solo lectura).

- **Cada propuesta, con su boceto** (18/12/2026, noche): «cuando me propongas un cambio, pónmelo con un boceto para ver a
  qué te refieres». Nada de preguntas solo de texto sobre aspecto: se enseña el antes y el después (o las opciones) en
  imagen. Las decisiones de detalle (alineados, espaciados, tamaños) las puede tomar Claude con una regla: que la
  experiencia sea perfecta y se note una web con rigor y currada, nada cutre; pero **se le enseña cómo queda antes** de
  actualizar lo público.
- **Más autonomía** (19/12/2026: «no hace falta que me preguntes absolutamente todo, sé un poco más autónomo»): los
  arreglos de formato y coherencia (lo que deja algo igual que el resto de la web, sin cambiar qué se enseña) los decide
  y los aplica Claude sin preguntar uno por uno; se le enseña el antes y el después **en tanda** antes de actualizar lo
  público. Se sigue preguntando (con boceto) por lo nuevo: secciones, datos o funciones que no existían.
- **Sin frenarse por el visto bueno** (19/12/2026, noche: «no te tomes todo al pie de la letra… que me lo pidas digo»):
  lo que ya aprobó, los arreglos y la coherencia se aplican y se actualizan **sin esperar su permiso** (tuvo un día
  entero «A favor y en contra» hecho y sin publicar esperando un antes y después). Una vista previa solo cuando de
  verdad haga falta, y entonces **como boceto que pueda abrir** (artifact), nunca como capturas sueltas.
- Pensar mejoras de forma continua, tanto visuales como de análisis, y **preguntarle cuáles quiere** antes de
  hacerlas, con opciones de sí o no (pedido el 6/12/2026). No se hace una mejora que no haya aprobado; los arreglos
  de fallos sí se hacen y se cuentan.
- Hándicap asiático (19/12/2026): bet365 no deja combinarlo; **nunca va en una apuesta de varias selecciones** (combinadas, «Con más cuota» con «+», las de Interno). Como apuesta simple, sí.
- Cuotas de las dos apuestas (10/12/2026): no se bajan para acertar más. «La recomendada» sigue entre 1,50 y 1,80 y «con
  más cuota» va en torno a 2 o más («es una mierda dar una cuota 1,33»; «alrededor de 2 mínimo»). No se vuelve a proponer.
- Las crónicas no cuentan si salieron las apuestas o las combinadas; la ficha enseña las dos recomendaciones con su
  resultado y las cuatro combinadas se siguen en Interno (6/12/2026).
- La verdad por delante, pero sin enseñar al público datos que nos perjudiquen: nada de recuentos de apuestas o
  aciertos del tipo «2 de 4» en las páginas públicas (pedido el 6/12/2026: «queremos quedar bien»). Se puede no
  enseñar un dato; no se inventa ni se enseñan solo los aciertos como si fueran el balance. El balance completo se
  sigue en Interno.
- Interno aparte (18/12/2026, pedido suyo: «Página aparte solo tuya»): Primera y Segunda ya **no** llevan la pestaña
  Interno ni los recuentos nuestros. `PANEL_UNICO = False` en `futbol/report.py`: lo que va entre `<!--INT-->` y
  `<!--/INT-->` sale del panel público y el completo se escribe en `reports[/segunda]/interno/panel.html`, que va al
  artifact privado **Interno** (https://claude.ai/artifact/MmNbaUo5fjmMoyYiqFxJYs; Segunda dentro, en `segunda/`). No
  se comparte ni se enlaza desde lo público. Portada, Quiniela y Liga F siguen sin recuentos nuestros.
- «La jornada en cinco líneas» cuenta el fútbol de la jornada (quién sube y baja, sorpresas, goleadas, rachas) y no
  habla de nosotros; la Portada no marca con ✓ o ✗ los resultados y lleva un selector de liga (6/12/2026).
- Quiere toda la página dinámica, visual, interactiva y sin frases que suenen a máquina (6/12/2026).
- En el listado de partidos de la jornada no se pone «Apuestas 0/1/2 de 2» por partido, y «La apuesta de la jornada»
  lleva una sola frase corta de motivo, sin más explicación (6/12/2026).
- El prepartido se calcula solo 50 minutos antes de cada partido, sin botón y sin que nadie lo pida (6/12/2026): una
  tarea de un solo uso por cada hora de inicio, que se programa al cerrar cada publicación (skill prepartido-automatico,
  `python -m futbol prepartidos`).
- No hay «Once de la jornada»: lo quitó el 6/12/2026 porque no le gusta. No se vuelve a proponer.
- Nombre (17/12/2026): la web se llama **«Al Segundo Palo»** (elegido entre muchas propuestas con dominio libre; ya tienen el
  dominio). En todo lo público sustituye a «El Laboratorio»: va en Bebas Neue y mayúsculas (la 2 de doce letras; la Chakra Petch no le gustó) con «Palo» en ámbar y la
  jugada dibujada a tiza delante (desde el 18/12, el logo T1 «Pizarra a tiza, un poco más lejos», ver abajo), `tema.NOMBRE` y
  `tema.marca_svg()`. Por dentro (código, skills, documentos) se sigue diciendo «el Laboratorio».
- Portada (6/12/2026, por la noche): el nombre (entonces «El Laboratorio») va en Chakra Petch (la eligió entre tres; también en la
  barra de todas las páginas); no hay banda «Hoy» (repetía la barra de resultados y la cuenta atrás; no se vuelve a
  proponer); el resumen de la jornada y las crónicas van en tarjetas visuales (escudos, marcador o cifra en grande,
  goleadores y barras), no en listas de texto.
- Las bajas se enseñan por equipo, con una viñeta por jugador y debajo lo que tiene («Lesión en la rodilla», «Sancionado
  por roja»). Al registrar una baja se apunta siempre el motivo (`bajas add … --fuente … --motivo …`) y, si la fuente da fecha o plazo de vuelta, la fecha (`--hasta AAAA-MM-DD`, o `bajas hasta <equipo> <jugador> <fecha>` para una ya apuntada): con ella la baja no caduca cuando juega el equipo y el panel enseña «Vuelta prevista» (10/12/2026).
- Fuentes (14/12/2026): una fuente **oficial vale sola** (acta o designación de la RFEF, LaLiga, el club); una noticia
  de **prensa** solo se da por buena si la dan **tres medios distintos**. Vale para bajas, sanciones y árbitro
  (`futbol/fuentes.py`; `bajas add` y `arbitro` lo comprueban). El árbitro sale solo de las designaciones del CTA
  (`designaciones`, también dentro del prepartido).
- Crónicas (14/12/2026): «El ritmo del partido» (la carrera de tiros) ocupaba mucho y no gustaba; en su lugar va **«La
  línea del partido»**, una tira fina de 0' a 90' con los goles (balón, minuto y nombre), las rojas y los cambios, el local
  arriba y el visitante abajo (`fichas_extra.linea_html`). Desde el 14/12 (aprobado) lleva también el marcador tras cada gol y en el descanso, las amarillas y los momentos clave de la narración (palos, penaltis fallados o parados, paradas a bocajarro, goles anulados), con quién en una burbuja al tocar o pasar el ratón. «Quién apretaba» (una franja de dominio) lo dijo que no: no se vuelve a proponer. «El dato» de la Portada **cambia cada día**: cada liga deja
  hasta 20 datos y la página enseña los ocho del día según la fecha.
- Fotos de estadios (8 y 9/12/2026): cada página enseña, si puede, una foto distinta del mismo estadio, pero manda que
  se vea bien: interiores con césped y grada, encuadradas en su punto de interés y con color vivo («enfoque comercial y
  atractivo», pedido el 9/12 tras «no me molan las fotos… no pones bien los encuadres»). Qué foto va en cada sitio y
  dónde mira cada una está en `data/fotos/encuadres.json`; nada de fachadas, muros ni fotos apagadas en cabeceras. La
  foto de Ceuta se queda aunque la guía del catálogo marque su procedencia como pendiente. No quiere montar un historial
  de entrenadores (no se vuelve a proponer).
- Temporada entera desde la jornada 1 (9/12/2026): todas las jornadas salen en el navegador y cada partido jugado sin
  previa en vivo lleva una ficha corta (marcador, goleadores, vídeo, cifras, onces y enlace al acta). Esas fichas van
  **sin pronóstico**: lo decidió el usuario. No se inventa lo que habríamos dicho antes de un partido.
- Aspecto (10/12/2026): **formato «Pizarra»**, elegido entre tres bocetos (Pizarra, Prensa, Cromos) porque el crema no
  le convencía y el resto de la web se veía «más cutre» que la cabecera de la Portada. Fondo gris azulado muy claro con
  la cuadrícula de la pizarra, bloques blancos sin borde con sombra, y cabeceras y títulos de bloque en azul marino con
  la letra estrecha (Anton) y la marca ámbar inclinada (`futbol/tema.py`). Pidió cambiar **solo el formato, no la
  estructura ni el contenido** de las páginas. Todo lo que se lee va sobre claro con texto oscuro: probó tres veces un
  fondo oscuro en toda la web el 9/12 y las tres dijo que «hay muchas cosas que no se ven bien»; **no se vuelve a
  proponer ni a hacer una web entera en oscuro**, aunque lo pida de pasada; se le recuerda esto antes. El crema tampoco
  vuelve. **La Quiniela va con sus colores oficiales**, rojo sobre blanco, sin teñir (`tema.aplicar(..., oficial=True)`).
  Lo primero que sale al abrir la Portada es **El Laboratorio** a pantalla completa (marca, frase y accesos a las
  ligas), no un partido; el fondo es la pizarra táctica dibujada, nunca la foto de un estadio, y los accesos a las ligas
  son un índice de texto, no botones. En la barra, el nombre no sale en la Portada y en el resto va con la letra estrecha
  y el ámbar. Antes de un cambio de aspecto grande se le enseñan bocetos. Cada cambio de color pasa el medidor de
  contraste de la skill revision-panel.
- Fichas de jugador (9/12/2026): visuales (cabecera grande, anillo de minutos, cifras, partidos en tarjetas), con
  «El jugador en 30 segundos» arriba (lo quité una vez y lo echó de menos: se queda; desde el 19/12/2026 en formato **A «Ficha técnica»**: casillas con icono y cifra grande —edad, altura, país con bandera, posición, internacional, esta temporada y desde que la tenemos— y debajo «Antes jugó en» con escudos y años, elegida entre A, B «Frase con cifra» y C «Cromo»), y todo
  nombre de jugador o entrenador que salga en la web tiene que poder pulsarse; el buscador encuentra también entrenadores. La ficha de un portero enseña arriba cifras de portero (paradas,
  goles encajados, tiros parados, porterías a cero), no goles, asistencias y tiros (10/12/2026).
- Toda la redacción va justificada (párrafos y viñetas de texto), salvo lo que va centrado a propósito (9/12/2026).
- Movimiento (9/12/2026, por la noche: «todo tiene que ser muy dinámico; en todo lo que podamos poner animaciones,
  pongámoslas»): aprobado en general, no hace falta preguntar por cada animación nueva. Va en `futbol/tema.py`
  (`CSS_MOV` y `JS_MOV`, en las cinco páginas): filas, tarjetas y tablas que entran una detrás de otra, cifras que
  cuentan, rachas que salen en orden (el último partido va resaltado pero sin latido ni brillo: no le gustó, 10/12/2026), escudos de la ficha que entran por los lados, raya
  de las pestañas que se desliza y cuenta atrás que cae. Siempre con `prefers-reduced-motion` y con `backwards`, nunca
  `both`, para no pisar el salto al pasar el ratón.
- Ficha del partido (10/12/2026): los jugadores del once y los escudos solo crecen al pasar el ratón, sin subrayado ni
  contorno, y los nombres del once van en letra normal (no la estrecha). Al bajar, la barra Resumen/Análisis/Apuestas se
  queda fija con los dos escudos, los nombres y la hora o el marcador; «Leer la previa completa» lleva al principio de la
  pestaña. La ficha de un equipo abierta desde un partido (o un jugador) vuelve a ese partido. Las fotos de los bloques van
  a sangre con el borde ámbar, y el «Sigue» de la Portada es una línea ámbar que baja despacio.
- Navegación y enlaces (10/12/2026): «Volver» lleva siempre al sitio desde el que se entró (partido → equipo →
  entrenador → equipo → partido), en todo el panel. Todo botón o enlace que abre una ficha (partido, equipo, jugador,
  entrenador) la abre arriba del todo, también desde otra página como la Portada (9/12/2026). Nada se subraya ni se pone azul al pasar el ratón: lo pulsable se
  sombrea (nombres de jugador, entrenador, equipos). Excepción (13/12/2026): los nombres que se citan dentro de un texto (previas, crónicas, «Cómo fue», cabeceras) van
  en negrita con subrayado ámbar fijo, y se sombrean al pasar.
- Estadísticas con la «tabla de pizarra» (cabecera azul marino, podio en ámbar, columnas de más solo al ordenar por
  ellas, miles con punto: 1.117). Apuestas: se elige el partido en la rejilla de siempre y se abre su «billete» (equipos
  en azul marino, la recomendada en grande con la cuota en etiqueta ámbar, lo más seguro en etiquetas), entrando
  despacio. Equipos (9/12/2026, formato «D1», elegido entre estadio, camiseta y cartel en lista tras descartar los mosaicos): una
  tarjeta por equipo con la foto de su estadio, el puesto en etiqueta ámbar, el escudo grande a caballo entre foto y
  cuerpo, puntos, partidos, racha y próximo rival.
- Portada (9/12/2026): «Próximos partidos», «Últimos resultados» y «Así fue la jornada» van en formato «Marcador»
  (elegido entre Marcador, Billete y Línea): franja azul marino con día y hora, marcadores en letra estrecha con raya
  ámbar y número de cada historia en etiqueta ámbar. «Clasificación completa» lleva a la tabla de la liga (`#clasificacion`).
- Barra y apuesta (9/12/2026, aprobado): en los paneles de liga la barra se encoge al bajar (queda la fila de pestañas
  con la marca pequeña a la izquierda) y vuelve al subir; los accesos a las ligas arriba a la derecha van en letra
  pequeña espaciada con raya ámbar. En la Portada la barra solo aparece al pasar la pantalla de El Laboratorio, con la
  marca a la izquierda. «La apuesta de la jornada» (Primera) y «Fijo de la jornada» (Segunda) van en bloque azul marino
  con escudos, la apuesta en grande y el botón ámbar «Ver el partido».
- Portada (9/12/2026): los accesos a Primera, Segunda, Liga F y Quiniela van en formato «Pizarra azul» (elegido entre
  Marcador, Pizarra azul e Índice): azul marino algo más claro que el fondo de la cabecera, con borde fino de luz para que
  se separen de él («que quede bien con el fondo»), nombre en letra estrecha, raya de color de cada liga abajo y flecha
  ámbar; la Quiniela en su rojo. «La apuesta de la jornada» de la Portada lleva el mismo bloque azul que la de Primera.
- Bocetos del 9/12/2026 (por la noche): la lista de partidos de las ligas iba en formato «Marcador» (cambiado el
  10/12, ver abajo), **sin** la raya de color de cada club en los bordes,
  y el último partido de cada racha (el que queda junto al escudo) va resaltado. «Cómo funciona» de la Portada, en
  tarjetas con dibujo de pizarra (C), y el segundo paso no dice «como mucho dos». «Estás viendo» son tres pestañas
  grandes con lo que trae cada liga (B), la elegida en azul; al quedarse fijas al bajar se encogen.
- Bocetos del repaso (9/12/2026, todo en A): «Sus partidos» de la ficha de equipo es la **tira de la temporada** (una
  casilla por jornada con el color del resultado y el próximo partido en ámbar, en dos filas); «Goles y forma» de
  Temporada lleva **el primero en grande** (escudo y cifra) y el resto debajo; «Cómo puede acabar la liga» son **barras de
  puntos** (lo que tiene en oscuro, lo que sumaría rayado) con etiquetas solo de lo que se juega; «Pichichi» y
  «Asistencias» llevan **el líder en grande** en bloque azul; «Claves en números» de la ficha, **anillos** para los
  porcentajes y los goles esperados en barras con el color de cada club.
- Tanda del 10/12/2026 (respuestas a las 52 preguntas): flechas ▲▼ de la última jornada en las clasificaciones; la
  **cuenta atrás** cae en paletas, pero **los marcadores de resultado no**; gráficos de línea que se dibujan de un trazo;
  escudos que vuelan del listado a la ficha; tarjetas que se inclinan con brillo (solo con ratón); la pizarra de la
  Portada se dibuja una vez y el balón sigue los pases; «Sigue a tu equipo» en franja bajo la barra (Primera y Segunda,
  recordado en el navegador; con «Quitar» se deja de seguir y la franja se esconde, y se vuelve a elegir desde Equipos); píldora flotante con las pestañas en el móvil, que se esconde al bajar; botón Compartir en
  cada ficha; buscador con vista previa; «El dato» en la Portada, debajo de El Laboratorio. Las **carreras** (pichichi,
  tiros) solo se reproducen **al pulsar el botón**, una vez, nunca solas ni en bucle. «Cómo marca» en la ficha de jugador, «La liga
  en el mapa» en Equipos y «Los rematadores» en Estadísticas van **plegados** y se abren a propósito, «para no
  recargar»; las historias del partido se abren solo con su botón. Lo que vale para Primera se lleva a Segunda y, si tiene sentido, a Liga F.
- Jornada (10/12/2026, por la tarde, tras tres tandas de bocetos): la fila de cada partido va en formato **«Suave
  fina» (G)**: en espejo (local a la izquierda, visitante a la derecha), fila baja, racha en **cuadritos** sin letras con
  el último junto al escudo, y los tres porcentajes en casillas claras con el favorito sobre ámbar claro. **Nada de
  puntos redondos** para la racha («las redonditas no me molan») ni casillas azul oscuro. Los datos de debajo del
  Partido de la jornada van **plegados** (E): una franja blanca con cuántas bajas hay (se despliegan con «Ver»), el
  último enfrentamiento con escudos y marcador y el titular con su medio. «Cómo llegan» va en formato A con las dos
  columnas alineadas fila a fila («que esté todo bien encuadrado»). Las historias de la previa llevan flechas a los lados.
- Nombres de los clubes (10/12/2026, por la noche): el que usa LaLiga («FC Barcelona», «Sevilla FC», «Elche CF», «RC
  Celta», «Real Betis»), nunca el legal entero, en las cabeceras de equipo y de partido, las tarjetas de Equipos y el
  buscador; el corto (Barça, Atlético) en tablas, listados de partidos y el móvil; en los textos, como se habla («el Barça»).
- Cabecera de la ficha del partido (10/12/2026, por la noche): formato **«Estadio» (A)**, elegido entre Estadio,
  Videomarcador y Cartel: la foto del estadio del local a lo ancho con el césped a la vista en el centro y el azul marino a
  los lados, escudos grandes, la hora o el marcador en la letra estrecha, y abajo el 1 X 2 en tres casillas claras (el
  favorito sobre ámbar claro) con el descanso, el viaje y el árbitro en la misma franja; borde ámbar abajo.
- Fotos revisadas una a una (10/12/2026): fuera la del Camp Nou granulada; el Cádiz va sin foto (solo hay fachadas) con el
  color del club (`"usos"` vacío en `encuadres.json`); en el móvil la foto de la cabecera de equipo va arriba y viva.
- Fichas (10/12/2026, por la noche): en el **mapa de tiros** (equipo y jugador, solo Primera, que es donde hay narración
  jugada a jugada) cada gol enseña una tarjeta azul marino al pasar el ratón o tocarlo: minuto, quién marcó, rival, con
  qué y cómo, y quién dio el pase. **«De dónde son»** va en fichas por jugador: un bloque por país (los de cuatro o más
  jugadores, a lo ancho) con bandera, parte de los minutos en etiqueta ámbar y una ficha por jugador con su línea, sus
  minutos y una barra; no vuelve el listado de nombres seguidos («es poco atractivo visualmente»).
- Ficha de jugador, trayectoria (10/12/2026, por la noche): «De dónde viene» va en formato **«Recorrido» (B)**: una etapa
  por club, de la de ahora a la más antigua, con el año, el escudo (si no hay, una etiqueta con las siglas), las etiquetas
  Ahora, Cesión («Cedido por el …»), Filial y Cantera, y los partidos y goles con su barra; el mismo club dos veces seguidas
  va en una sola etapa. «Con la selección» es un bloque azul marino con la bandera, partidos y goles en grande y la
  escalera de las inferiores hasta la absoluta. Escudos de fuera de LaLiga: los de las ligas de Inglaterra, Italia,
  Alemania, Francia, Portugal y Países Bajos (ESPN, `crests.refresh_fuera()` → `data/escudos_fuera.json`). No se cita
  Wikidata en la ficha (lo pidió así).
- Cabecera «Estadio» por dentro (10/12/2026): debajo del marcador van los goleadores con su minuto (de la narración; si no
  cuadra con el marcador, de las cifras de cada jugador), la cuenta atrás en ámbar bajo la hora, la tira del contexto
  (descanso, viaje, árbitro) dentro de la cabecera y el botón «Ver la previa en historias» sobre el borde ámbar.
- Apuestas (12/12/2026, por la noche): con el **vocabulario de las casas** («Ambos marcan: Sí», «Empate apuesta no
  válida: Betis», «Hándicap asiático: Racing +1,5», «Más de 2,5 goles»), nunca «marcan los dos» (`_casa_parts` en
  `futbol/report.py`). El **porqué** de cada apuesta va plegado en «Más info» dentro de la ficha del partido y del billete
  de Apuestas (`_porque_rec`), nunca en la página principal; sin hablar de simulaciones.
- Textos (12/12/2026, «menos IA en las frases», en todo): reglas en la skill previa-partido, sección 3, «Que no suene a
  máquina», y en `textos.py` de revision-panel; nada de «simulaciones», «la lectura previa», «guion» ni avisos técnicos
  en lo público.
- Resumen en vídeo (10/12/2026, por la noche): formato **«Pantalla» (A)**, elegido entre Pantalla, Franja azul y En la
  cabecera: una tarjeta 16:9 con la foto del estadio, el marcador con los escudos, el botón de reproducir ámbar y
  «Vídeo oficial» o «Búsqueda en el canal oficial» con el canal; en «Cómo fue», junto al texto en ordenador. Las fichas
  cortas ya no repiten la lista de goleadores debajo: van en la cabecera con su minuto.
- Barra de resultados de la Portada (13/12/2026, aprobado): cada resultado lleva una etiqueta pequeña con su liga (Primera,
  Segunda, Liga F) para no mezclar los partidos de Liga F con los de los chicos.
- Fuentes de datos (13/12/2026): API-Football está conectada pero **apagada** hasta tener la web en un servidor con IP
  dedicada (su plan gratis suspende las cuentas que llaman desde un proxy compartido como el de este entorno; el usuario
  prefirió esperar a pagar el Pro). PitchAPI no mejora las predicciones (E7, sección 6 del manual) pero sirve como fuente
  legal y barata para la web. Opta y Sportradar, solo cuando la web facture. BSD, de momento no. Informes en `docs/fuentes/`. Caras de jugadores y temporadas de Wikipedia (14/12/2026): Wikimedia frena la dirección compartida de este entorno aunque las consultas lleven el contacto que dio el usuario (`config.WIKIMEDIA_UA`); las caras salen del refresco y se retoman con la web en un servidor propio. Las fotos oficiales de LaLiga o los clubes no se usan sin licencia.
- Historias con gráficos (13/12/2026, aprobadas las dos de los bocetos): la **previa en historias** de cada partido son
  ocho pantallas (portada con la foto del estadio y el 1 X 2, cómo llegan con la línea de puntos, quién marca en barras,
  cara a cara, lo que esperamos en barras enfrentadas con el reloj de «más de 2,5», bajas, contexto y la apuesta en
  billete con «Ver las apuestas»); **la jornada en historias** de la Portada lleva el reparto de resultados en anillo, el
  minuto de cada gol, los goleadores y las cifras de cada partido, la tabla que se mueve y las rachas
  (`futbol/fichas_extra.py`, sección 47, y `portada.py`). Colores de cada club que se vean sobre el azul.
- Textos largos y columna (13/12/2026, elegido entre A todo el ancho y B): en ordenador los textos largos van a unas 80
  letras por línea con una **columna fija a la derecha**. La columna es la mezcla de dos bocetos: la cabecera del estadio
  (foto, escudos, puesto y cuenta atrás) y debajo lo que va con la parte que se está leyendo, que cambia al bajar (quién
  gana, cómo llegan, bajas, el duelo en cifras, quién marca primero, anillos, descanso y viaje), con etiquetas para saltar
  a cada parte y la recomendada abajo (`fichas_extra.columna_html`, sección 48). Va en la pestaña Análisis de Primera y
  Segunda; en el móvil no sale. Desde el 13/12 (aprobado) también va junto a la crónica de los partidos jugados
  (`columna_jugado_html`): marcador y goleadores arriba, y «La crónica», «Previsto y real» y «La previa» abajo, con «Cómo
  quedan» al pie. Sus clases van dentro de `.lc-col` (`.lc-box` y `.lc-m` ya existían en los gráficos de línea).
- Respuestas al boceto de la revisión nocturna (14/12/2026): el **texto largo** pasa a **IBM Plex Sans** (E; fuera Source
  Serif 4) y lleva una **frase destacada** entre párrafos (forma 4: en grande, azul marino con raya ámbar); las etiquetas
  pequeñas **siguen en Roboto Condensed**. Las previas y crónicas **no dan porcentajes del 1 X 2 en el texto** («gran
  favorito», «partido abierto»): las cifras van solo en las cajas, que se recalculan. Sí a: Resumen a dos columnas
  equilibradas, «El ritmo del partido» a todo el ancho, la previa una sola vez en la ficha jugada, la clasificación de la
  ficha como la de Jornada, **zonas de la tabla en colores clásicos en todo el panel** (Champions verde, Europa azul,
  Conference morado, descenso rojo), leyenda en «Cómo juega cada uno», fila de partido compacta en el móvil, Interno al
  final de la píldora del móvil, degradado en las pestañas de la ficha en el móvil, Apuestas con la jornada siguiente
  cuando a la actual le queda un partido, clasificación de la Portada a lo ancho con zonas, historias con las vecinas a los
  lados y flechas del teclado en ordenador, crónicas de la Portada a la misma altura, Quiniela pública sin verde ni rojo
  en nuestros signos, etiqueta «Adelantado» en la tira, «La temporada en cifras» con contexto, comparador con silueta por
  línea y cifras de ancho fijo en tablas. **No** (no se vuelven a proponer): mini boleto de la Quiniela en la Portada,
  «Cómo funciona» solo la primera vez, columna «Tu quiniela», escudos en la Quiniela, lista de correcciones de nombres y
  Liga F más completa.
- Letra (13/12/2026): formato **«Prensa»** (elegido entre Deportiva, Prensa y Contundente): Libre Franklin para todo
  y Source Serif 4 para el texto largo (cambiada el 14/12 por IBM Plex Sans, ver arriba) (previas, crónicas, «Cómo fue», el balance de la jornada); titulares en Anton.
  Todo bien alineado: en una misma línea, número y texto en la misma letra. El balance de la jornada cuenta el fútbol
  (sorpresas por la tabla, goleadas, tropiezos) sin compararlo con lo que pensábamos («le dábamos un 12 %» no).
- Partidos jugados y jornadas por confirmar (14/12/2026, pedido suyo): el **once inicial** de un partido jugado lleva
  dentro los cambios (círculo con flecha y minuto al que se retiró), las tarjetas (amarilla, roja o las dos) y los goles
  (balón), y debajo «Los cambios» en dos columnas (sale de los `keyEvents` de ESPN, `incidencias()` en `report.py`). Las
  jornadas **sin día ni hora** salen ordenadas con «Hora por confirmar» y «vs», y su ficha, aunque no tenga previa,
  enseña lo que ya hay: «Cómo llegan» (puesto, puntos, goles, casa y fuera, máximo goleador), el cara a cara, la ida y
  las bajas largas con fecha de vuelta (`fut_body`). Sin enlazar crónicas viejas desde ahí (engordaban la página).
- Salida al mercado (18/12/2026, respuestas a las 51 ideas de la noche del 17; informe en la página de ideas):
  - Datos: el dominio es **alsegundopalo.com**; el aviso legal va a nombre de **una empresa** (los datos los pone Victor
    en el servidor, nunca por el chat); **fuera los escudos de la Quiniela**.
  - **Sí** (se hacen): una página propia por partido, equipo, jugador y jornada (URL, título, miga, mapa del sitio y
    datos para Google); páginas ligeras (fichas al abrirlas, escudos, fotos y letras aparte); imagen para redes de cada
    partido; letras desde nuestro dominio; visitas sin cookies; accesibilidad (títulos en orden, salto al contenido);
    «Dónde verlo y a qué hora» en la hora de quien lo mira; ficha del árbitro pulsable; «Cómo puede acabar la liga» en
    su página con la evolución; «En juego hoy» (rachas y marcas que se pueden batir); el mejor del partido en la ficha
    jugada; probabilidad en directo (antes boceto: no es «Quién apretaba»); marcador en directo sin recompilar;
    boletín de jueves y lunes; calendario de tu equipo; buscador de las tres ligas en la Portada; «La porra del Segundo
    Palo» sin dinero; historias exportadas como imágenes y vídeo; compartir con la hoja del móvil y «como historia»;
    billete en la pestaña Apuestas de la ficha; Quiniela de una línea en el móvil y a lo ancho en el ordenador;
    cabecera del móvil más corta y zonas de toque de 44 px; en el motor, la causa «marcador» calculada, qué puntos de
    la previa aportan frente a una lectura ingenua, los ascendidos con sus partidos de la otra liga y Segunda con los
    tiros de PitchAPI (las cuatro por la skill experimento-motor); juegoseguro.es en lugar de jugarbien.es; que un
    abogado repase el aviso legal.
  - **No** (no se vuelven a proponer): alineaciones probables con %, «Quién puntúa» (fantasy), «Quiniela de valor»,
    «Lo que cambió con el once», web instalable con avisos, canal de Telegram, nota a medios locales, tarjeta para
    webs de terceros, «Hora por confirmar» una vez por día y «Cómo llegan» sin repetir, margen «por potencia» (N1),
    guardar la cuota real al publicar, umbral estadístico de «Para probar», aviso de cuota que se mueve, «Lo que dice
    el mercado», calibración pública, vender probabilidades, registrar la marca en la OEPM.
  - **Más adelante** (no ahora; se pueden volver a plantear cuando haya público): mejor cuota del mercado, patrocinio,
    afiliación de DAZN, suscripción «Palco», anuncios y afiliación de casas de apuestas.
  - Lo de Interno **nunca** sale en la web pública: en el servidor (`LAB_WEB=1`) se compila la versión pública sin lo
    que va entre `<!--INT-->` y `<!--/INT-->`, y lo interno va aparte en `/interno/` con usuario y contraseña (Caddy,
    `docs/servidor.md`). Mientras vivamos en artifacts sigue el panel único con la pestaña Interno.
- Decisiones del 18/12/2026 (por la mañana): «El dato» de la Portada enseña **como mucho un dato por equipo** cada día. El
  **mapa de tiros** va sobre **césped con franjas, sin grada** (A), y al comparar dos (2C) cada uno lleva su color (ámbar
  `#f0b23e` y celeste `#4fc3f7`), el gol relleno y el resto en aro, con el botón «Los dos / A / B» encima del campo para
  resaltar uno; la bola crece al pasar el ratón y todos los tiros enseñan su tarjeta. En el motor se adopta la **causa
  «marcador» calculada** (motor2-1: de cada fallo de posesión o tiros se calcula si lo explica cómo fue el marcador) y el
  punto «Tiros desde fuera del área» **se da la vuelta**: ahora es «Tiros desde dentro del área» (lectura v17). **Logo nuevo**
  (elegido tras cuatro tandas de bocetos: portería y palos → «la línea de gol» → «el centro con rosca» → «pizarra a
  tiza»): el **T1, «Pizarra a tiza, un poco más lejos»**: la portería vista desde arriba, la X de quien centra, la
  flecha ámbar a rayas que se abre hacia fuera y se cierra al segundo palo («de fuera a dentro») y el balón esperando,
  todo con trazo de tiza (`tema.marca_svg()`); la flecha va quieta (19/12/2026: no le gustaba que se moviera; antes corría al abrir la página y al pasar el ratón). Le
  gustó la versión vintage de pizarra; el escudo, el sello, el balón de cuero y las rayas de los 70 no los eligió.
- Ideas del 18/12 ya en los paneles (hechas el 18/12 por la tarde): **cabecera del móvil** más corta y zonas de toque de
  **44 px** (`tema.py`); **Quiniela** en una línea por partido en el móvil y a lo ancho en el ordenador; el **billete** de
  Apuestas también en la pestaña Apuestas de la ficha (`billete_html`); **«El mejor del partido»** (anillo con la nota, solo
  con 6,5 o más, `mejor_html`) en «Cómo fue»; **ficha del árbitro** `#ar-<apellidos>` (`futbol/arbitro.py`: tarjetas,
  rojas, faltas, penaltis en Primera, victorias locales frente a la liga y sus partidos; el nombre se pulsa en la
  cabecera, la columna, las historias y el contexto); **«Tu hora»** junto a la de España en la cabecera de la ficha cuando
  quien mira no está en la hora de Madrid y debajo **«En TV»** con el canal (18/12, pedido suyo: sale de las guías «dónde ver» de la prensa, días antes si las
  hay; solo si **dos medios** dan el mismo canal; cuenta quien tiene el partido, no los diales; `futbol/tv.py`, en cada refresco); **«En juego hoy»** en el Resumen de la ficha (`futbol/en_juego.py`: rachas que igualan o baten su marca
  en la base desde 2000, campos donde alguien no gana desde hace años y goleadores a un gol de 10, 15, 20…, solo en el
  próximo partido de cada equipo); **«Cómo puede acabar la liga»** en su página `#como-acaba` con la evolución jornada a
  jornada (`futbol/evolucion.py`, lo que se veía antes de cada jornada; las pasadas se guardan en `evolucion.json`);
  **buscador de las tres ligas** en la Portada (lupa en la barra; sale de los índices de cada panel) y **accesibilidad**
  («Saltar al contenido» y la zona principal marcada en las cinco páginas).
- Respuestas del 18/12/2026 (tarde): previa en historias en formato **«Estadio XL»** (foto del estadio de fondo en cada pantalla,
  titular grande con su final en ámbar y la marca abajo; el «Cartel XL» no); **desplegables nuevos** en todo el panel (botón
  azul marino y, al abrir, rejilla de escudos o lista); «Todos los mercados»: ninguno de los seis bocetos (A a F) le gusta; el 19/12 eligió la **mezcla de G «Tabla de pizarra» y H «Busca tu apuesta»** (buscador y etiquetas por familia arriba, «Las que más se buscan» abiertas y las familias en desplegables azul marino; cada mercado, una fila de casillas con % y cuota justa).
  De la investigación de webs parecidas: **sí** a W4 (lanzadores de penaltis), W5 («Fútbol en la tele», la semana con hora y
  canal), W6 (Zamora y Zarra), W7 (nota de todos los jugadores del partido y media en su ficha), W9 (apercibidos de toda la
  liga) y W16 (iconos de duda, lesión, apercibido o sanción junto al nombre); **no** (no se vuelven a proponer) a W1, W2, W3,
  W8 (cinco marcadores más probables), W10 (ranking de fuerza conjunto), W11 a W15 y W17 (etiquetas de qué trae cada jornada).
- Hecho el 18/12 (noche) con lo aprobado: **W4** «Los penaltis» en la ficha de equipo y «Quién tira los penaltis» en la
  ficha de un partido sin jugar (`futbol/penaltis.py`); **W5** «Fútbol en la tele» en la Portada, la semana por días con
  hora y canal (`portada.tele_html`, canales de `data/[segunda/]tv.json`; Liga F sin canal); **W7** nota de cada jugador
  (`report.notas_partido`, de 4 a 10 partiendo de 6) en el once jugado, en «Los cambios» y en la ficha de jugador (media con
  tres partidos o más); **escudo del rival en el globo de la racha** (pedido suyo, `tema.fm_i(cr=…)`); y en **«Más info» de
  cada apuesta**, además de «Nuestro cálculo», **«Esta temporada»**: casa y fuera de los dos, cuántas veces salió eso, medias y
  los tres últimos cara a cara (`report._datos_leg`, pedido el 18/12: «que se vea que realmente hay un análisis detrás, sin que
  suene súper IA»).
- «Lo más seguro del partido» (18/12/2026, elegido entre cuatro bocetos porque el verde claro «parecía anticuado»): formato
  **A «Raya ámbar»**: blanco con raya ámbar a la izquierda, la apuesta en Anton y «Ver las apuestas» que lleva a la pestaña.
  En «En juego hoy», el dato del ex se titula **«Ley del EX»** (EX en mayúsculas).
- Repaso de coherencia (18/12/2026, pedido suyo: «que todo tenga un mismo formato, que no haya cosas anticuadas»): capa común
  `tema.CSS_COHER` (en todas las páginas menos la Quiniela). Plegables y «ver más» = botón azul marino con raya y flecha ámbar
  (como los desplegables); enlaces de paso («Leer la crónica», «Todas las estadísticas», «Crónica del último enfrentamiento»,
  «Cambiar combinada») = mayúsculas pequeñas en azul marino con raya ámbar; recuadros de color pastel = blanco con raya ámbar
  a la izquierda; cajas con borde fino = blanco con sombra; zonas de la tabla solo con la raya de color a la izquierda;
  selectores de pestañas = fila sin caja, la elegida en azul marino con raya ámbar; «Nuestra recomendación» del partido
  jugado como el billete (apuesta en Anton, raya ámbar); iconos dibujados (balón, amarilla, roja), nunca emoji; el icono de
  apercibido o baja va pegado al nombre; líder de goleadores de la Portada en bloque azul; botones de la Quiniela rectos.
  Respuestas del mismo día: **V/E/D en todas las rachas** que se ven (por dentro el código sigue con G/E/P); los **textos siguen justificados** (se
  entendió mal una pregunta sobre columnas estrechas y se deshizo: el usuario no pidió alinearlos a la izquierda; la racha ya
  va en espejo, con el último partido junto al escudo). Visto el boceto del justificado frente a la izquierda en las
  tarjetas estrechas, **prefiere justificado en todo**: no se vuelve a proponer alinear a la izquierda. Para darle aire de periódico eligió
  la **C**: en los textos cortos en tarjeta («Así fue cada jornada», «Así fue la jornada» y las crónicas de la Portada)
  los **equipos y los marcadores van en negrita** (`jornada_resumen.resalta`, clase `b.k`); no eligió el arranque en
  mayúsculas ni la letra capitular; y **Liga F como Primera**: «Partido de la jornada» en el bloque «Estadio»
  (desde el 22/12/2026 con foto, porque el color difuminado no le gustó: la del estadio del club, `FOTO_CAMPO` en
  `futbol/ligaf_panel.py`; el nombre del campo solo si juegan ahí), «Cómo fue», los onces en el campo (ESPN da el sistema),
  cabecera de equipo con el color del club, textos en femenino (`FEMENINO_TODO`) y «Sin hora» en la fila. ESPN no da
  entrenadores ni árbitra en Liga F: no se pueden poner. Las clasificaciones se quedan como están.
  Billete de Apuestas (19/12/2026, boceto aprobado): la recomendada grande en Anton con raya ámbar, «Con más cuota» en
  Anton sin cajas grises (unidas por un «+» ámbar) con raya azul marino, «Lo más seguro» en etiquetas blancas con sombra
  y la cuota sobre ámbar claro, y línea fina continua entre filas (al final de `tema.CSS_COHER`).
- Decisiones del 19/12/2026 (tarde):
  - Ficha de jugador: la nacionalidad (bandera y país) va en la primera línea, junto al club y la liga, y hay un **menú de
    apartados** fijo bajo la barra, como el de las pestañas.
  - **«A favor y en contra»** (aprobadas las tres, A, B y C): «Espejo» en Análisis de la ficha del partido, «El cruce» en
    Mercados y la tabla en la ficha de equipo. Lo que hace y lo que le hacen cada equipo, ordenado por importancia en
    Ataque (goles y tiros primero), Balón (pases, posesión), Defensa y Disciplina, con la media de la liga escrita, el
    puesto y «Lo que más destaca» en frases claras (pidió que «se entienda un poco más» y más datos: pases, fueras de juego).
    `futbol/afavor.py`.
  - **El porqué de cada apuesta** («Más info»; lo de antes era «muy cutre: ahí es donde aportamos valor»): la idea en una
    frase, tres razones con cifra, gráfico pequeño y la media de la liga, «Lo que puede torcerla» (lo que va en contra,
    contado) y «Sale X de cada diez veces» con la cuota justa (`futbol/porque.py`). Si lo que va en contra pesa más que lo
    que va a favor, la recomendada pasa a otro mercado de su franja de cuota, **si el experimento con el histórico lo
    sostiene** (skill experimento-motor). Probado el mismo día: no se sostiene (las «flojas» no fallan más), se queda como está.
  - Ficha de jugador: **banderas dibujadas** (SVG, no emoji, que en Windows sale como letras) en jugador y entrenador;
    más nombres pulsables; en el **mapa de tiros**, «Ver el partido →» en la tarjeta de cada tiro y el % y los goles debajo
    de cada filtro (Con qué / Jugada / Minuto); los **minutos frente a los de su equipo** («de 1.530 posibles», «el 62 %
    de los de su equipo», y la barra de cada temporada contra el total del equipo); en **«Comparar con otro jugador»** los
    nombres a los lados y cada barra arranca en su borde exterior, junto a su número, y crece hacia el centro.
  - **Datos que tenemos y no enseñamos**: lo que es poner una cifra donde ya encaja se hace sin preguntar (faltas y tiros
    a puerta en la ficha de jugador; pases, entradas, fueras de juego y paradas en «El partido en cifras»). De los bocetos
    de lo nuevo: **sí** a «Cómo le llegan los goles» (ficha de jugador, Primera: tipo de pase, su socio, con qué remata),
    «Lesiones y bajas» (ficha de jugador, de `bajas_hist.jsonl`; el historial de años anteriores, con la web propia) y
    «Por dónde ataca» (ficha de equipo, Primera: carriles de los tiros frente a la liga); los dos primeros, que «se entiendan
    un poco más». **No** a «Goles por tramo de minuto» (no se vuelve a proponer).
  - **«Quién los tira»** (boceto B, elegido): en **Todos los mercados** de la ficha, debajo de «El cruce», un solo bloque con
    pestañas «Penaltis · Córners · Faltas», local y visitante lado a lado: el habitual en grande y pulsable, sus cifras en una
    frase, quién va detrás y la etiqueta «Baja» con quien lo hereda. Sustituye a «Quién tira los penaltis» del Resumen («no
    se entiende»). Córners: quién pone los que acaban en remate (la narración no dice quién saca); faltas: quién tira o sirve
    las de balón parado. Esta temporada y la pasada, solo jugadores de la plantilla actual. En Segunda, solo penaltis. La
    idea: en Mercados, toda la información para apostar.
  - «Con más cuota» no debería llevar dentro la recomendada («si falla la primera, la segunda ya no tiene opciones»): se
    prueba con el histórico antes de cambiarlo.
  - Quiniela: el marcador «en juego» es una foto fija; lleva la hora a la que se tomó. La lectura de boletos sigue a mano
    hasta la web propia (no quiere tarea programada).
- Ideas del 20/12/2026 (página de 17 bocetos): **sí** a Goles evitados (porteros), Lo que le queda (calendario),
  Contra los de arriba y los de abajo, El duelo (goleadores frente a frente), En forma (notas recientes), Momentos de la
  temporada, Comparador de equipos, Récords de la temporada, El derbi, A estas alturas (frente a hace un año), Con el
  entrenador nuevo, La jornada en extremos y Los árbitros de la jornada. **No** (no se vuelven a proponer): la tabla de lo
  que merecían (puntos por xG), quién remata mejor de lo esperado (goles frente a xG), con el marcador en contra y partidos
  parecidos. Y una regla para todo lo nuevo y lo que ya hay: **lo secundario va plegado** («muchas cosas son secundarias y
  tienen que estar en modo desplegable, un poco más ocultas; toma tú la decisión»): a la vista, lo principal en poco
  espacio (una línea, el primero o tres casillas); el resto, en desplegables cerrados con el formato de siempre.
- Entrenadores (20/12/2026): la **ficha de entrenador** enseña **todos sus partidos** (los diez últimos a la vista, el resto
  por temporada en un desplegable, y «En otros banquillos de Primera y Segunda»). En la ficha de equipo, **«Sus
  entrenadores»** (el historial que el 9/12 no quería, ahora sí): formato **A «Tabla de pizarra»** con V, E y D **solo en
  número** (sin barras ni cuadritos), en **listado que se puede filtrar** (periodo, orden, sin interinos), plegado con una
  frase a la vista. No eligió la tira por temporadas (B), «Recorrido» con cuadritos (C), cromos (D) ni el ranking (E).
- Ficha del partido sin jugar, **orden nuevo** (20/12/2026, boceto aprobado: «que no sea todo plegado, que tenga un orden y
  un patrón»). Patrón: cada bloque con su título y lo principal a la vista (**ningún bloque es solo un botón**); solo se
  pliega el detalle largo dentro de un bloque; cada dato, una vez por pestaña; mismas piezas para lo mismo; todo nombre
  pulsable. **Resumen**: «El partido en 30 segundos» (lo que se llamaba «El planteamiento»; el nombre lo pidió él),
  abierto y con nombres pulsables, y debajo **«Nuestra recomendación»** (las dos apuestas, con la pieza de la ficha
  jugada: cuota en etiqueta ámbar o azul marino, y «Por qué, combinadas y más» que lleva a Apuestas), junto a Claves en
  números (sin «Lo más seguro», que sigue en Apuestas) · Once probable y Bajas (con título) · Cómo llegan (con el texto
  de la actualidad de la previa encima de las cifras; las casillas de puesto dicen «Goles: 26 a favor, 17 en contra»,
  porque «20-24» no se entendía) · Cara a cara y En juego hoy · El duelo (bloque normal, abierto) · En la prensa
  (abierto, abajo, con todas las noticias plegadas) · la nota del once. **Análisis** empieza por Dónde se decide
  (20/12 noche: «La actualidad» arriba «no tenía sentido»; fuera también la etiqueta de la columna y las cuatro cajitas)
  y Cómo puede ir (tarjetas cortas y el texto de la previa debajo, una sola vez) · Dónde puede fallar · Lo que esperamos
  (cinco cifras y tesis) · Cómo juega cada uno · Los onces (sin bajas) · A favor y en contra, todo abierto. En la
  ficha jugada, la previa plegada sigue el mismo orden y la actualidad va al final como «Cómo llegaban».
  **Apuestas**: billete · «Lo más seguro» (antes «Otras opciones probables», con raya ámbar y Anton) · Combinadas
  abiertas (la combinada a la carta, plegada) · Jugadores con los tres primeros a la vista. En Todos los mercados, «El
  cruce» deja solo «Lo que más destaca» y un enlace a «A favor y en contra», y **«Cifras previstas»** (antes
  «Estadísticas previstas», no le gustaba) va con la pieza de «El partido en cifras» de la ficha jugada: media con un
  decimal, el margen pequeño debajo y las faltas en total. Las tres, la A del boceto del 20/12 noche («todo la A»).
  Después, el mismo patrón en la ficha jugada.
- Decisiones del 20/12/2026 (tarde y noche):
  - Aprobado (menos el punto de los penaltis en «Marcará», que espera): el plan de datos al día está en
    `docs/servidor.md`; el rótulo «La previa acertó…» y las notas de confianza de las tesis («por debajo del modelo»)
    van solo en Interno; tarjetas × 0,934 desde la jornada 32, solo en Primera (`ml.FINAL_TARJETAS`); y se rehace el
    histórico de las combinadas sin hándicap asiático, con `sgp_cal` ajustada sobre la prob sin corregir (hecho el
    20/12 noche). Las «Con más cuota» ya jugadas que llevaban hándicap asiático (guardadas antes del 19/12) no se
    reescriben.
  - Entrenadores: las cabeceras de los partidos jugados enseñan al entrenador de ese día (solo es pulsable si sigue).
    Elche: Eduardo Coudet desde el 21/12; Pepe Contreras queda como interino del 6/12 al 20/12 en «Sus entrenadores».
  - **«Equipos en cifras»** en Estadísticas (pedido suyo: «los córners que tira cada equipo, faltas, tarjetas… todo»;
    «haz como tú creas»): A «Ranking por cifra» a la vista (pestañas por cifra, lo que hace y lo que le hacen, por
    partido o total, casa o fuera, el primero en grande y los equipos en barras con la media de la liga) y B «Tabla
    completa» plegada debajo, en lugar de la tabla de equipos de antes. Primera y Segunda (y Liga F si hay datos). La
    clasificación no se toca.
- Revisión de la estructura (21/12/2026, página «Revisión de la estructura» con 27 propuestas y dos dudas; **sí a todas**):
  - Portada: orden nuevo con el mismo contenido (marca, cinta, El dato, Partido de la jornada, la apuesta y La Quiniela,
    selector, Próximos partidos con la cuenta atrás dentro de la primera tarjeta, **«Resultados y crónicas»** en un bloque,
    clasificación, goleadores, «Así fue la jornada N», la temporada en cifras, prensa, «Sigue en cada liga», Cómo funciona);
    «Todas las apuestas de la jornada →» dentro de La apuesta. **La Quiniela de la Portada se queda como está** (D1).
    «Tu equipo» en la Portada, con la web propia.
  - Liga F en el parón: franja con los resultados de la última jornada mientras la siguiente no tenga hora. Quiniela: un
    bloque **«Reparte y marca»** (mandos arriba, el 1 X 2 de cada partido ya marcado y tocable, la frase del reparto y
    Guardar), con la fecha de la siguiente bajo el selector. El «Tú» de la Quiniela, así hasta la web propia (D2).
  - Pestañas: orden nuevo de Jornada (en el móvil, la apuesta tras la clasificación); Segunda sin la línea de la Quiniela;
    **un solo resumen por jornada** (en Jornada, con el balance plegado dentro; en Temporada, «Así fue cada jornada» es el
    archivo de la 1 a la última); recomendada y cuota en cada casilla de Apuestas; «La liga jornada a jornada» (Puntos /
    Puestos); en Segunda un solo «Cómo puede acabar la liga» con distancias y promoción; Récords a Temporada; «Goles y
    forma» y «Puntos remontados» dentro de «Equipos en cifras»; Estadísticas en orden Jugadores · Equipos en cifras ·
    Porteros (con Goles evitados) · Trofeos · En forma · Tiros; rejilla de escudos arriba en Equipos y «La liga en el mapa»
    al final; entrenador pulsable en cada tarjeta; buscador con árbitros y el próximo partido de cada equipo.
  - Ficha del partido: «Todos los mercados» empieza por el buscador; «Cómo juega cada uno» sin las cifras de «A favor y en
    contra»; en «A favor y en contra» de Análisis, **Ataque abierto y Balón, Defensa y Disciplina plegados por igual** (P17,
    A); en el móvil «Cómo llegan» pliega los últimos partidos; «Cómo fue» con un resumen propio de dos o tres líneas (la
    crónica sellada no se toca); la ficha jugada en tres pestañas (Resumen · Crónica y análisis · Clasificación).
  - Fichas: equipo en el orden nuevo sin quitar nada (30 segundos con Liga y Copa dentro, partidos, plantilla con la línea
    de bajas, lo que le queda…); jugador en el orden nuevo (lesiones arriba solo si está de baja); entrenador con las cifras
    de cada club dentro de su etapa, sin el bloque aparte «En otros banquillos».
- Respuestas al «Antes y después» (21/12/2026, mediodía; mandan sobre lo anterior donde choquen):
  - **Índice de apartados** (pedido suyo) en todo lo que tenga subapartados: ficha de equipo, cada pestaña de la ficha del
    partido (sin jugar y jugada), Temporada; el mismo componente que Estadísticas y la ficha de jugador. No en fichas
    cortas (entrenador, árbitro).
  - Portada: vuelve el **«Próximo partido» grande con la cuenta atrás**, y justo debajo «Próximos partidos» con **todos los
    que vienen con hora** (también la jornada siguiente), con la jornada y el canal de TV en la franja de cada uno. **Fuera
    «Fútbol en la tele»** (el canal va en cada partido).
  - Jornada (Primera, Segunda y Liga F): «La apuesta de la jornada» **antes de los partidos**; el balance de «Así fue la
    jornada», **abierto**; «Designaciones arbitrales» **abierto y con todos los partidos** de la jornada (también los
    jugados); «Rachas» **abierto**; **fuera «A una amarilla»** de Jornada (los apercibidos siguen en la ficha del partido).
  - Apuestas: **selector de jornada**. En las jornadas jugadas, cada casilla con el marcador y la recomendada con su
    cuota, y el resultado de cada apuesta solo dentro del billete (como en la ficha jugada); nunca recuentos.
  - Temporada: Cómo puede acabar la liga · Récords · **«Resúmenes de la jornada»** (botones por jornada, solo se ve una, la
    última al abrir) · El calendario que le queda · La liga jornada a jornada.
  - Con boceto antes: «Cómo juega cada uno» que se entienda más, y en la ficha jugada una «Línea del partido» más visual,
    quizá fundida con «El partido en cifras» y «Los onces».
  - Horarios (pedido suyo): las jornadas siguientes salen con su día y hora en cuanto LaLiga los publica (ESPN con hora
    válida, `ingest.apply_espn_horarios`, 28 días; fixtures.csv manda en la semana que cubre).
- Bocetos del 21/12/2026 (tarde, página «Bocetos del 21/12»):
  - **«Cómo juega cada uno» = C «Cada equipo, en una línea», con un selector común**: los dos bloques (uno por equipo, con
    su frase) a la vez, una sola fila de etiquetas para los dos, y al elegir una sale la cifra de cada uno para
    compararlos, con una línea arriba que dice quién sale ganando (o quién hace más, si es solo una forma de jugar).
  - **Ficha del partido jugado = C «El partido sobre el campo»**: los dos onces en el campo y un reloj de 0' a 90' que se
    arrastra (marcador, goles, tarjetas y cambios sobre el campo; empieza en el 90' y solo se reproduce al pulsar «Ver el
    partido»), las cifras al lado y los cambios debajo. Sustituye a «La línea del partido», «El partido en cifras», «Los
    onces» y «Los cambios» en un solo bloque.
- Iconos de estado junto al nombre (21/12/2026, boceto «Icono de apercibido», elegida la C): lo que le pasa al jugador
  antes del partido va en **círculo** —«!» azul marino sobre ámbar si está a una amarilla de la sanción, «S» blanca
  sobre granate si está sancionado, «+» blanco sobre rojo si está lesionado—; las **tarjetas rectangulares** quedan solo
  para lo que pasó en el partido. No se vuelve a la tarjeta como icono de apercibido o sancionado.
  Desde el 22/12/2026 el «!» sale **solo en las fichas de partidos por jugar** («en los rankings no pondría los logos de
  apercibido… solo en las fichas del partido»): ni en Estadísticas, ni en Equipos, ni en las fichas de jugador; y va junto al
  nombre, **no sobre la camiseta en el once dibujado** (lo quitó el mismo día). Y las **bajas, siempre al día**: el refresco avisa de las desfasadas («Bajas al día» en las comprobaciones).
- Ideas del 22/12/2026 (cinco bocetos): **sí** a **«¿Quién es?»** («me gusta mucho, un juego para adivinar datos, pero tiene
  que estar currado; si tiene que ser una mierda no lo quiero»: se le enseña un prototipo jugable antes de ponerlo en la web)
  y a **«Fichajes»** (quién llega y quién se va, con la regla de fuentes de las bajas). **No** (no se vuelven a proponer) a
  «¿Y si…?», «Qué se juega cada uno» y la página de la Copa del Rey («quedaría cutre, porque no tenemos todos los datos de
  todos los equipos»).
- **Juegos del día** (23/12/2026, aprobado con el prototipo delante: «sí, ponlo en la portada con las dos mitades»): apartado en la Portada debajo
  de «El dato», con las dos mitades para entrar a cada juego, y su página (https://claude.ai/artifact/HWowkJjhjUdrPJUMKnB3WA). **Una
  sola partida al día de cada uno**, igual para todos. **«¿Quién es?»**: cinco franjas con una pista en grande y cada fallo abre la
  siguiente; **no se destapan clubes** (la carrera, solo al final) y juegan **solo gente de Primera y leyendas** que pasaron por la Liga.
  **«¿Quién más?»**: dos estadios enfrentados, se toca a quien tiene más, diez duelos. **Con amigos** (pedido suyo: «para comparar
  resultados»): cada uno manda su resultado con un enlace de reto y al acabar se ven en la misma tabla; el resultado viaja en el
  enlace (`#reto-…`), sin servidor. Código en `futbol/juegos.py`, `futbol/juegos_pagina.html` y `futbol/juegos_franja.html`.
  En la Portada, **en pequeño** (23/12/2026: «lo de los juegos tiene que ser más pequeñito»): un rótulo y una franja de 92 px, sin crecer.
  Descartado por «cutre» (no se vuelve a proponer): la tabla de casillas con explicaciones, los bocetos El foco, Cara a cara y
  Segundo palo, y nada con muñecos o siluetas dibujadas. No tenemos fotos de jugadores con licencia. A quien juega no se le
  destripa quién es el escondido.
- Liga F con fotos en todo (23/12/2026: «sí»): ficha del partido, resumen en vídeo, cabecera de equipo y tarjetas de Equipos
  (`FOTO_CAMPO` y `FOTO_NEUTRA` en `futbol/ligaf_panel.py`). La foto es la del estadio del club; el campo donde se jugó de
  verdad va con la fecha, y solo sale encima de la foto si es ese mismo campo.
- **Fondo «Cabecera a sangre» (B)** (23/12/2026, elegido entre A «Pizarra azul», B y C «Césped» porque el gris de antes se quedaba casi
  blanco): arriba, el azul marino de la Portada con el campo a tiza, cortado en diagonal con el filo ámbar; debajo, gris azulado
  (`#d3dde7`) con la cuadrícula en blanco. En todas las páginas menos la Quiniela (`futbol/fondo.py`); la franja oscura de la Portada
  acaba en el mismo corte. Lo que se lee sigue en bloques blancos; lo que va suelto sobre el azul, en blanco. No es una web en oscuro.
- Barra de la ficha y huecos (23/12/2026: «los botones de la barra… quedan raros», «sigue habiendo huecos libres que quedan mal»): todo
  botón que lleva a un apartado usa `LabIr` (`futbol/tema.py`), que lo deja siempre a 10 px de la barra, marca el botón pulsado y señala el
  bloque un momento. En la ficha del partido, los bloques de una misma fila acaban a la misma altura.
- Lo que más le importa de la web (22/12/2026, cuando le propuse secciones nuevas): que vaya **fluida**, que los **datos
  carguen rápido**, que **todo esté sincronizado**, algo de movimiento que mole y que **el motor funcione mejor**, antes que
  enseñar cosas nuevas.
- **Animaciones nuevas** (25/12/2026, con el boceto delante: «pon todas menos la de los gráficos al bajar»): la fila del partido se convierte en
  su ficha y al volver se encoge, las pestañas de la ficha siguen el dedo, la cabecera se encoge al bajar en una sola pieza y las tablas se
  reordenan deslizándose. **No** (no se vuelve a proponer): gráficos que se dibujan atados al desplazamiento. Quiere un toque «súper premium»
  (3D, estilo Apple al bajar). De los doce bocetos (https://claude.ai/artifact/GdDzEzk1ZkpBEKpeWxViXo) eligió **7 «Los resultados se apilan»,
  8 «El texto se enciende al leer», 9 «Las historias en un cubo» y 11 «El telón entre ligas»**. El resto, «muy cutres»: «o son mucho más curradas
  o no las podemos poner» (gol, once y tiros en 3D con figuras simples, entrar por una letra, cifra con volumen, galería, cápsula y rodillo).
  Lo que le gusta: fotos de verdad, letra grande y un solo movimiento limpio; nada de 3D de muñequitos ni formas lisas.
  La **segunda tanda** (siete escenas con fotos de estadios que se mueven al bajar) tampoco: «muy cutre y además no se ve en HD… que sea super
  interactivo y guay». Nada de fotos de 1.280 px a pantalla completa ni de escenas que solo se miran: lo nuevo se toca y se ve nítido.
- **Rehacer lo que ya hay, no añadir** (25/12/2026, tras probar tres piezas jugables: tiro al segundo palo en 3D, choque de escudos y la
  temporada con el dedo: https://claude.ai/artifact/G4qhjR9PrS4NzDcyzMdXoo): «van por aquí, pero no es que añadamos funciones, sino que las
  modifiquemos y que la experiencia sea mejor». Ese es el nivel (nítido, se toca, física de verdad) y se aplica **sustituyendo** lo que hay:
  el choque, por el comparador de equipos; la temporada con el dedo, por «La liga jornada a jornada». Sin apartados nuevos. Lo pesado se
  carga solo al abrirlo. Boceto del mapa de tiros
  en 3D, **aprobado** (sustituye al mapa de tiros): https://claude.ai/artifact/J4BiZ58uXa5m213dzgdUjd. **No** a la ficha jugada con chapas
  de botella («no me convence la estética de las chapas»): no se vuelve a proponer con chapas.
- **Cuatro ideas para lo que ya hay** (25/12/2026, https://claude.ai/artifact/XN9thYrJMZCG3GchoETcud): la **pizarra de tiza** para la ficha
  jugada «sigue sin convencerme, pero vamos bien encaminados»; el **teclado de marcadores** para los mercados «me mola pero no sé si se
  entiende mucho» (se simplifica y se le enseña otra vez); **no** al dial de radio para la jornada ni a España en relieve con los viajes:
  «son aspectos que ahora mismo no tienen mucho protagonismo». Lo nuevo va en lo que más se usa: ficha del partido, jornada y apuestas.
- **Tanda «Partido, jornada y apuestas para tocar»** (25/12/2026, https://claude.ai/artifact/8wZMHMuexySbSVzzztXh7o): **sí** a la **cartera
  de apuestas** (pestaña Apuestas: los partidos son una pila de billetes, se saca uno y se le da la vuelta para leer el porqué; sustituye a la
  rejilla), al **partido que se abre en la lista** (Jornada: la fila crece ahí mismo con los colores de los clubes, la racha, el 1 X 2 y la
  recomendada; «Ver el partido» lleva a la ficha) y al **teclado de marcadores** en Todos los mercados (cada marcador del color de quien gana; se
  elige una apuesta y se encienden los que la ganan, o se toca un marcador y dice qué apuestas saldrían). El **partido tiro a tiro** con reloj, no:
  «es como demasiado largo»; quiere **un resumen corto del partido, una barra o algo así, interactiva pero estática en el tiempo** (se ve entera
  de un vistazo, sin reproducirla): con boceto antes.
  «Resultados y crónicas» de la Portada, **quitado entero** (25/12/2026: «no mejora la experiencia de usuario»; antes, la pila «no se integra
  bien»): los resultados están en la barra de arriba y cada crónica, en su ficha. No se vuelve a proponer.
- **Tanda «El partido en una barra y tres ideas más»** (25/12/2026, https://claude.ai/artifact/49Y9yk5vD3bc6vPbsNW2YV): **sí** a **«La combinada, a
  mano»** (se arrastran o tocan apuestas a un boleto; cada una enseña la cuota que tendrías; sustituye a la combinada a la carta) y a **«El dato, en
  baraja»** (Portada: cartas que se lanzan con el dedo). **El partido en una barra**: le mola, pero «dale una vuelta»; de las tres
  versiones siguientes (la cuerda, la bufanda, el acordeón), **ninguna**: le gusta poder ver más datos en la misma pieza, no el formato de barra.
  Aprobado después (25/12/2026, https://claude.ai/artifact/3qRfWcygAHWQgpdnkShQTD): **A «Dentro del marcador»** («pon el marcador con las cifras y quita el
  reloj»): en la cabecera del partido jugado, las cifras (tiros, posesión, córners, faltas, tarjetas…) se tocan y ocupan el sitio del marcador, con sus nombres.
  Se quita el reloj de 0' a 90' y sus cifras; los onces siguen, quietos, con tarjetas, goles y cambios. El mosaico (B), no.
  **No** (no se vuelve a proponer) a «Cómo llegan, en bloques».
- **Tanda «El once, los lanzadores y la cuota»** (25/12/2026, https://claude.ai/artifact/1RtEd2qXec6Gopf6JeRLq4): **sí** a **«Tú pones la cuota»** (una regla
  que se arrastra hasta la cuota que se busca y sale la apuesta del partido, de la más segura a la más arriesgada, con la cuota en grande;
  sustituye a las cuatro combinadas en lista). **No** (no se vuelve a proponer) al once con las camisetas en 3D que se dan la vuelta ni a «Quién los
  tira» como campo en 3D: «cutres y poco pros». Lo que funciona: una sola pieza sobria, letra grande y un gesto que sirve para decidir algo; nada
  de camisetas, balones ni escenas de campo que parezcan un juguete.
- **Tanda «La línea, los nombres y la escala»** (25/12/2026, https://claude.ai/artifact/UatcAfB9m2XkZdPxg9jcib): «ninguna de las 3 me gusta». **No** (no se
  vuelve a proponer) a arrastrar la línea sobre un gráfico de barras en «Cifras previstas», a «Quién marca» con el tamaño del nombre según la
  probabilidad, ni a «A favor y en contra» con los dos equipos en la escala de los 20.
- **Guías de Emil Kowalski y Addy Osmani** (25/12/2026, aprobadas): skills de animación, gestos, estilo Apple, velocidad, accesibilidad y
  SEO en `.claude/skills/` (licencia MIT, `docs/licencias/`; sin las de iPhone nativo y React). Se usan al hacer o revisar animaciones,
  velocidad y accesibilidad. **Si una choca con lo decidido aquí (colores, letra, formato Pizarra, justificado), manda este documento.**
- **Respuestas del 26/12/2026** (https://claude.ai/artifact/DTaCMmQ31TVFJA5rKQoBzg): **no** (no se vuelve a proponer) a juntar «Cómo marca» y «Cómo le llegan
  los goles» en una regla para ver los goles de uno en uno. **Sí** a **«Un solo boleto»** en la Quiniela: los signos se marcan en el propio boleto, con el
  precio siempre abajo, y los 14 partidos no salen dos veces. **Sí** a la plaza de **Conference en morado** (`config.ZONA_CONF`, el 7.º) en todas las
  clasificaciones de Primera.
- **Tanda «Tres mejoras para la jornada»** (26/12/2026, https://claude.ai/artifact/KhMHinRqJum4V7cqhpigof): «ninguna de las 3». **No** (no se vuelve a proponer) a la
  regla de la cuota para toda la jornada, a ordenar la lista de Jornada por goles, igualados o favorito, ni al buscador que contesta con datos («tarjetas getafe»).
- **Rediseño** (26/12/2026: «veo la web y me parece cutrona… super PRO, elegante, visualmente atractiva»): **no** (no se vuelve a proponer) a los tres rediseños con otra
  identidad («Revista», «Aplicación», «Colores»: «cutrísimo… has cambiado radicalmente, no me refería a eso»). Se **pule lo que hay**: mismos colores, letra y apartados, mejor
  acabados, y se le enseña la misma pantalla antes y después. El selector de liga de la Portada lleva **solo el nombre**, los tres iguales.
  La primera versión pulida (esquinas redondeadas, tarjetas blancas flotando con sombra suave, escudos en círculos, degradado oscuro sobre cada foto, porcentajes en pastillas)
  «se ve muy IA»: **nada de eso** (no se vuelve a proponer). Rectas, líneas en lugar de tarjetas, fotos limpias sin texto encima y rótulos pequeños en letra normal.
  **Aprobado así** («me mola, métele», https://claude.ai/artifact/MfdrRnpzzWNHvE58yKuxpD) y puesto en toda la web menos la Quiniela: `futbol/acabado.py`, la última capa de
  estilos. Fondo gris azulado liso, sin cuadrícula; próximo partido y partido de la jornada sobre azul liso con la foto del estadio al lado, cortada en diagonal con filo ámbar (en el
  móvil, encima); los partidos en una hoja con líneas; ficha del partido y de equipo con la foto limpia arriba y los datos debajo sobre azul; 1 X 2 en una barra donde cada parte
  mide lo que vale; filas de Jornada con los porcentajes en grande y raya ámbar en el favorito.
