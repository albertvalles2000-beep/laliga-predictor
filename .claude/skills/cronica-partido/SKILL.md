---
name: cronica-partido
description: Cómo escribir la crónica de un partido de LaLiga ya jugado (Primera o Segunda) comparando la lectura previa con lo que pasó, y cómo puntuarla. Úsala en el post partido, en la actualización (crónicas que falten) y siempre que haya que escribir o rehacer una crónica (`python -m futbol cronica`).
---

# Crónica del partido

Se puntúa **la lectura** (cómo esperábamos que se jugara), no solo el resultado. Un 1-0 «acertado» con un partido
que no se pareció a lo previsto no valida nada; un gol de rebote no invalida una buena lectura.

## 1. Material

- `python -m futbol [--liga 2] pendientes --dias 4` lista los partidos sin crónica.
- `python -m futbol [--liga 2] lectura <id>`: la lectura previa frente a lo que pasó, punto por punto, con cuántos
  se cumplieron y cuántos se esperaban (cada punto tiene su probabilidad).
- La estadística y la cronología (goles, tarjetas, cambios) del resumen de ESPN que deja la ingesta. Si parece de
  mitad de partido, borra `data/raw/espn/sum_<evento>.json`, `data/raw/espn_full/sb_<AAAAMMDD>.json` y
  `data/raw/espn_pbp/<evento>.json` y vuelve a ingerir.
- La previa y sus tesis (`python -m futbol [--liga 2] autopsia` dice cuáles se cumplieron).

## 2. Formato

JSON: `{"cronica": "<markdown>", "veredicto": "acertada|parcial|errada", "acertamos": [...], "fallamos": [...]}`

La crónica tiene tres párrafos que empiezan exactamente así (el panel los separa por la etiqueta):

```
**Previsión:** …
**Resultado:** …
**Comparación:** …
```

- **Previsión**: lo que esperábamos, en una o dos frases (quién era favorito y cuánto, **en palabras y sin porcentaje** desde el 14/12/2026: «gran favorito», «partido abierto»; tipo de partido). Las cifras ya van en la columna y en las cajas.
- **Resultado**: el marcador y lo que pasó, con los hechos que cambian el partido (goles con minuto, expulsiones,
  penaltis) y la estadística principal. Las **dos primeras frases** salen en «Cómo fue» del panel: lo esencial va
  ahí.
- **Comparación**: qué se cumplió de la lectura y qué no (posesión, volumen, de dónde salieron las ocasiones, balón
  parado, contragolpe, comportamiento con el marcador), y por qué. Las dos primeras frases también salen en el
  panel. Si algo falló por un hecho concreto (gol en el minuto 3, roja, lesión), se dice; si fue azar normal,
  también.
- En Segunda, además, el signo de la quiniela y por qué salió o no.

**Veredicto** (sobre la lectura): `acertada` si se cumplió lo esencial de cómo se jugó; `parcial` si una parte
importante sí y otra no; `errada` si el partido no se pareció al previsto.

## 2 bis. Por qué fallamos (cada partido, siempre)

Lo más importante de la crónica es entender **qué falló y por qué**. Para cada partido:

1. `python -m futbol [--liga 2] por-explicar --dias 4`: por partido, el resultado si teníamos favorito y no ganó, los
   puntos de la lectura que veíamos probables y fallaron y las tesis falladas, con su clave.
2. Los hechos: minuto de cada gol, expulsiones y estadística (`lectura <id>`, el resumen de ESPN). Y lo que se contó
   fuera: `python -m futbol [--liga 2] prensa "<id>" --despues 3` (crónica, contracrónica, declaraciones, polémicas).
   **Lee enteras dos crónicas de medios distintos** (Marca, AS, Mundo Deportivo) con
   `python -m futbol articulo <enlace> <enlace>`: dan lo que los datos no traen (un gol anulado, un cambio de sistema,
   por qué se rompió el partido, lo que dijo el entrenador) y sirven para contrastar nuestra lectura. Se toman ideas
   y hechos, con palabras propias; nunca una frase copiada. Solo fuentes públicas; si un medio no responde, no se insiste.
3. Una causa por punto, con una frase de hechos (minuto, marcador, cifra) y la fuente si la hay:
   `python -m futbol [--liga 2] causa "<id>" --punto "<clave>" --categoria <cat> --texto "<hechos>" --fuente <enlace>`
   Categorías: `marcador` (el que se adelanta cede el balón y el que va por detrás se vuelca), `azar` (ocasiones
   falladas, paradas, rebotes, palos; partido parejo decidido por un gol), `hecho` (expulsión, lesión), `arbitro`,
   `rotaciones`, `bajas`, `planteamiento`, `contexto`, `lectura` (nuestra lectura falló y el marcador no lo explica),
   `dato`, `condiciones`. `--previsible si|no|en-parte` si no vale el de la categoría.
4. Sin inventar: si no se sabe por qué, `azar` con «sin más datos». `lectura` y lo previsible son lo que alimenta los
   experimentos; el azar y el marcador se apuntan para **no** corregir el motor por ellos.
5. La causa principal del fallo va también en el párrafo **Comparación**.

## 3. Estilo

Las mismas reglas que la previa (skill **previa-partido**, sección 3): se cuenta el partido, no el proceso; nombres
cortos con artículo; una cifra por idea; sin autoelogios ni muletillas. Un partido aislado no demuestra nada.
Sin inventar datos: si falta algo, no se rellena.

Además (12/12/2026, «menos IA»; reglas de la previa, sección 3, «Que no suene a máquina»):
- **Resultado** empieza por lo que pasó, no por el porcentaje: «Empate a uno en La Cartuja. Zabiri adelantó al Racing en
  el 30', tras un error de Marc Roca, e Isco igualó en el 66'». Nada de «…: 1-1 en La Cartuja» al final.
- **Comparación** sin frase de entrada del tipo «El partido se jugó como esperaba la lectura:»; se va al hecho: «El
  Betis tuvo el balón y remató casi el triple que el Racing». Y sin cierre del tipo «Por eso…».
- Una misma cifra se escribe igual en toda la crónica (no «7 córners» arriba y «siete córners» abajo).

## 4. Guardar y aprender

- **Antes de guardar, revisión independiente** (skill **revisor-cronica**): `revisar-cronica` prepara el paquete, un
  agente nuevo comprueba cada hecho (goles y minutos, expulsiones, cifras, lo que decía la previa) y
  `revision-cronica` guarda su veredicto. `cronica` no guarda sin una revisión limpia del texto exacto.
- `python -m futbol [--liga 2] cronica "<Local - Visitante>" <fichero.json>`.
- Si la previa daba como hecho algo que resultó falso (un resultado, un entrenador, un jugador que «no jugaba» y
  jugó), se apunta: `python -m futbol [--liga 2] escape "<Local - Visitante>" "<qué estaba mal>" --tipo <tipo>`. Las
  bajas dadas a convocados se cuentan solas; `python -m futbol [--liga 2] revisiones` enseña el balance del revisor.
- Lección al cuaderno solo si es útil y accionable, y si el fallo fue de razonamiento y no de azar:
  `python -m futbol [--liga 2] leccion "<lección concreta>" --partido "<Local - Visitante>"`. La lección sale en la
  ficha pública del partido («Lo que hemos aprendido»): si es de método (cómo sellamos o revisamos) y no de fútbol,
  empieza por `[interno]` y no se publica.

## 4 bis. «La jornada en cinco líneas» (cuando se cierra una jornada)

Después de guardar las crónicas, en el post partido y en la actualización:
`python -m futbol [--liga 2] jornada-resumen falta`. Si dice «NADA», no hay nada que hacer. Si dice que una jornada
está cerrada y sin resumen (todos sus partidos jugados y con crónica, salvo los aplazados):

1. Un agente redactor saca el paquete (`jornada-resumen paquete --jornada N`) y escribe `{"lineas": [...]}`: cinco
   líneas (de tres a cinco), una frase cada una, 240 caracteres como mucho. Cuenta **el fútbol de la jornada**: quién
   sube y quién baja, las sorpresas, las goleadas, las rachas que siguen o se cortan y cómo queda la tabla por arriba
   y por abajo. Solo hechos del paquete. **No se habla de nosotros** (pedido el 6/12/2026): ni lecturas, ni
   previsiones, ni aciertos o fallos, ni porcentajes, ni apuestas, combinadas o cuotas; el programa rechaza las
   líneas que lo hagan. Frases de periódico sobrio, sin adjetivos de relleno ni frases hechas. Cada línea, 30 palabras
   como mucho, y no más de dos que empiecen igual («El X ganó…»): «Doblete de Vargas en el 6-1 del Sevilla al Málaga».
   Los clubes, como se dicen («el Barça», no «el Barcelona»).
   Cada línea va en una tarjeta aparte en la Portada, así que **se entiende sola**: con su propio sujeto y sin «Detrás,»,
   «Ese punto…» ni nada que dependa de la anterior (revisión del 17/12/2026).
2. Un agente NUEVO, que no lo ha escrito, comprueba cada afirmación y cada cifra contra el paquete y deja el
   veredicto con el formato de siempre (`{"afirmaciones": [{texto, tipo, estado, fuente, correccion}]}`, con
   `estado` igual a `ok`, `falso`, `sin_fuente` u `opinion`).
3. `jornada-resumen revision <resumen.json> <veredicto.json> --jornada N` y, si sale limpia,
   `jornada-resumen guardar <resumen.json> --jornada N`. No guarda sin una revisión limpia del texto exacto; si el
   revisor encuentra algo, se corrige y se revisa otra vez.

Se enseña en la Portada (el último de cada liga), en la pestaña Jornada de esa jornada y en Temporada. Va en
`data/[segunda/]jornadas/`. Los resúmenes antiguos, que hablaban de la lectura, se conservan en la clave `lectura` y
solo se ven en la versión interna del panel.

Jornadas antiguas (jugadas sin crónica, fichas cortas): `jornada-resumen archivo-falta` dice cuáles faltan y se escriben
con `--archivo` (`paquete --jornada N --archivo`, `revision …` y `guardar … --archivo`). La tabla es la de cerrar esa
jornada por número de jornada, no por fechas; los partidos jugados fuera de su fin de semana llevan la nota «aplazado» o
«adelantado», y las líneas van en pasado, con los puestos de entonces. No exige crónicas; sí que todos los partidos estén
jugados o aplazados y la revisión limpia del texto exacto.

## 4 ter. El resumen de «Cómo fue» (con cada crónica)

La ficha de un partido jugado enseña en «Cómo fue» un resumen corto propio, no el primer párrafo de la crónica. Quien
escribe la crónica escribe también ese resumen, y el programa lo guarda aparte (`futbol/como_fue.py`, el texto de la
crónica no se toca):

1. El redactor saca el paquete (`python -m futbol [--liga 2] como-fue paquete "<Local - Visitante>"`; `como-fue falta`
   dice qué partidos con crónica no lo tienen) y escribe `{"<match_id>": "texto"}`: dos o tres frases, de 120 a 330
   caracteres en total y 30 palabras como mucho cada una. Cuenta el partido: quién marcó y cuándo, el momento que lo
   decidió y cómo quedan en la tabla o qué racha siguen. En pasado, con los clubes como se dicen («el Barça») y del uno
   al nueve en letra salvo marcadores y minutos («en el 90+2'»). No habla de nosotros ni de apuestas; el programa
   rechaza apuesta, apost, combinada, cuota, recomendada, simulaci, pronóstic, previa, lectura, esperábamos, nuestra,
   nosotros y «%», y un texto igual que el primer párrafo de la crónica.
2. El revisor de la crónica (skill revisor-cronica) lo comprueba en la misma revisión, contra `como-fue paquete`, y deja
   su veredicto con el formato de siempre (`{"<match_id>": {"afirmaciones": [...]}}`).
3. `como-fue revision <resumenes.json> <veredicto.json>` y, si salen limpias, `como-fue guardar <resumenes.json>`. No
   guarda sin revisión limpia del texto exacto; los que no pasan se listan con el motivo.

Sin resumen guardado, la ficha enseña el primer párrafo de la crónica, como hasta ahora.

## 5. Lo que no se hace nunca

- Escribir la crónica de un partido sin el resumen definitivo (si parece de mitad de partido, se vuelve a ingerir).
- Inventar el porqué de un fallo: si no se sabe, `azar` con «sin más datos».
- Cambiar la previa o sus tesis después del partido, ni puntuarlas con manga ancha.
- Sacar una lección de un partido suelto que fue azar.
- Copiar texto de una crónica de prensa.
- Contar en la crónica (texto, «acertamos» o «fallamos») si salieron las apuestas o las combinadas del partido: la crónica
  habla de la lectura. Las dos recomendaciones las enseña la ficha sola con su resultado y las cuatro combinadas se
  siguen en Interno.
- Dar en el texto recuentos de nuestras tesis o previsiones («5 de 7», «acertamos 4 de 6»): se dice qué se cumplió y
  qué no, con palabras. Los recuentos se siguen en la versión interna del panel (6/12/2026).
- Guardar la crónica sin revisión independiente, o revisarla uno mismo.
