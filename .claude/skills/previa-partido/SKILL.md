---
name: previa-partido
description: Cómo escribir la previa de un partido de LaLiga (Primera o Segunda) con sus tesis comprobables, a partir del dossier del motor. Úsala en la actualización de los lunes y jueves, en el prepartido con el once confirmado y siempre que haya que escribir o rehacer una previa (`python -m futbol analisis`).
---

# Previa del partido

La previa cuenta **cómo se va a jugar** el partido. El pronóstico sale de ahí. La lee gente que quiere entender el
partido, no cómo trabajamos.

## 1. Material

- `python -m futbol [--liga 2] dossier todos --dias 7` (o el que deja el prepartido) → `data/dossiers/<id>.md`.
  Léelo entero, sobre todo «Lectura por momentos del juego», «Dónde se decide», «Guion», «Números esperados por
  canal» y las probabilidades del modelo.
- El diario de aprendizaje (`docs/diario_aprendizaje.md`): qué tipos de predicción se están cumpliendo menos (o más) de
  lo que prometemos y qué está «para probar». Si una tesis cae en un patrón activo, ajusta su confianza en ese sentido.
- Noticias de la semana (`data/news.json`), bajas y sanciones, y el cuaderno de lecciones (`data/cuaderno.md`, el de cada liga
  y el bloque de lecciones del dossier). Las lecciones se **aplican**; no se citan.
- Prepartido: el once confirmado. Un titular habitual en el banquillo es **suplente**, no baja.

### Lo que dicen fuera (antes de escribir)

Pensar con nuestros datos y, además, entender qué está pasando alrededor del partido:

1. `python -m futbol [--liga 2] prensa "<id>"`: titulares y entradillas de Marca, AS, Mundo Deportivo, Sport, Relevo y
   ESPN de los días previos, con enlace. Si hace falta el detalle (once probable, rotaciones, ambiente, entrenador en
   duda), lee el artículo con el agente web-fetch o busca con WebSearch. Solo fuentes públicas; se resume con palabras
   propias y nunca se copia texto.
2. Si un medio da pronóstico (Marca publica «previa, análisis, pronóstico y predicción» el día del partido) o un modelo
   público da probabilidades, se apunta **antes del inicio**:
   `python -m futbol [--liga 2] opinion "<id>" --fuente Marca --url <enlace> --marcador 2-1 --argumento "<idea 1>" --argumento "<idea 2>"`
   (`--signo 1|X|2` si no hay marcador; `--tipo modelo --probs 0,5 0,3 0,2` si publica probabilidades; `--tipo contexto`
   para noticias sin pronóstico que cambian la lectura: rotaciones anunciadas, crisis, entrenador nuevo).
3. Diario de aprendizaje, sección «Lo que dicen fuera»: qué fuentes aciertan más cuando no coinciden con nosotros.
4. Si la prensa ve el partido distinto, se dice en «Dónde puede fallar» con el motivo concreto («se esperan rotaciones
   del Madrid por la Champions»), sin citar el medio como autoridad. La prensa no manda sobre los datos; informa de lo
   que los datos no ven.

## 2. Estructura (Markdown, con estos títulos exactos: el panel los coloca por su nombre)

```
## La lectura en tres frases
## La actualidad
## Dónde se decide
## Cómo puede ir
## Dónde puede fallar
```

- **La lectura en tres frases** va arriba del todo («El partido en 30 segundos»). Quién tendrá el balón y dónde se
  jugará; quién generará más peligro y de qué tipo; dónde se decide; qué pasa si se adelanta uno u otro.
- **La actualidad**: cómo llegan (resultados, racha), bajas y sanciones, once si está confirmado.
- **Dónde se decide**: los 2-3 cruces más fuertes del dossier, con su número.
- **Cómo puede ir**: escenarios por marcador y qué vigilar en directo (con umbral al descanso si lo da el dossier).
- **Dónde puede fallar**: lo que tumbaría la lectura, en concreto.

## 3. Estilo (lo que más se nota)

- Se escribe como un periodista que conoce el partido. Frases cortas, con sujeto y verbo.
- Nombres cortos y con artículo: «el Athletic», «la Real», «el Dépor», «Osasuna», «el Barça». Nunca «Athletic Club
  presiona…» a palo seco.
- Una cifra por idea; nada de paréntesis encadenados ni listas de porcentajes.
- **Las probabilidades no se escriben en el texto** (decisión del dueño: se quedan por dentro). Nada de «el modelo
  da un 64 %», «un 39 % a más de 2,5» o «favorito (49 %)». Se dicen con palabras de esta escala: casi seguro (85 %
  o más), muy probable (70), probable (55), igualado o a cara o cruz (45), poco probable (30), improbable (15), muy
  improbable. El 1X2: «favorito claro» (65 % o más), «favorito» (50), «ligero favorito» (40), «muy igualado».
  Los números de juego sí se escriben (posesión 57 %, 2,4 goles esperados, 6 córners): son datos, no apuestas.
  La `confianza` de cada tesis sigue siendo un número en el JSON: es interna y sirve para puntuar.
- **Prohibido hablar del proceso**: «el modelo no ve un motivo para apartarse», «no fuerzo la tesis», «no hago tesis
  sobre el resultado», «no lo registro», «no lo descuento», «Lección del cuaderno», «sin sanciones calculadas»,
  «según el dossier». Si algo no está confirmado: «Veiga es duda».
- Sin primera persona. «El modelo» como mucho una vez, con su número.
- Sin muletillas: «no es X, es Y», «clave» repetido, «en definitiva», «cabe destacar», «sin duda», tríos de
  adjetivos, dos puntos encadenados, guiones largos, frases que repiten lo anterior.

Mal: «Lección del cuaderno: con favorito claro, no inflar las tarjetas. No fuerzo la tesis de ambos marcan.»
Bien: «Con el Barça tan superior, el Celta pasará mucho rato sin balón: le costará hacer faltas en campo rival.»

## 4. Tesis comprobables (5-8)

JSON `{"previa": "<markdown>", "tesis": [{"texto", "stat", "op", "valor", "confianza"}]}`.

- `op`: `>=`, `<=`, `==`. `confianza` entre 0,5 y 0,99: parte del número del modelo o de los «Números esperados por
  canal» y solo se aparta con un motivo concreto escrito en el `texto`.
- **Al menos la mitad, de lectura** (cómo se juega). `stat` de lectura, con sufijo `_local` / `_visitante`:
  `tiros_cabeza_`, `tiros_balon_parado_`, `tiros_contraataque_`, `xg_`, `pct_tiros_area_`, `faltas_campo_rival_`,
  `fueras_juego_`, `tiros_tras_centro_`; además `posesion_local`, `centros_local`, `centros_visitante`.
- De resultado y estadística: `goles_local|visitante|total`, `goles_1a_parte`, `ambos_marcan` (1/0), `resultado`
  ("1"/"X"/"2"), `tiros_local|visitante`, `tiros_puerta_local|visitante`, `corners_local|visitante|total`,
  `faltas_local|visitante|total`, `tarjetas_local|visitante|total`.
- De jugador: `jugador_gol:<nombre>`, `jugador_tarjeta:<nombre>`, `jugador_tiros:<nombre>`,
  `jugador_tiros_puerta:<nombre>`, `jugador_faltas_cometidas:<nombre>`, `jugador_faltas_recibidas:<nombre>`.
- El `texto` de cada tesis sigue el mismo estilo: «El Madrid sacará al menos 5 córners», no «Córners Real Madrid ≥ 5».

## 5. Guardar

`python -m futbol [--liga 2] analisis "<id>" <fichero.json>`. Si avisa de una confianza muy lejos del modelo, o se
corrige o se escribe el motivo en la tesis.
