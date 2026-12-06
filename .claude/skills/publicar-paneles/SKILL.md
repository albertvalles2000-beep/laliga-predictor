---
name: publicar-paneles
description: Compilar, comprobar y publicar los paneles del Laboratorio (Primera, Segunda, Quiniela, Liga F y Portada) en sus artifacts, y dejar el repositorio y la memoria al día. Úsala en el refresco, el post partido, la actualización, el prepartido y después de cualquier cambio en el código de los paneles.
---

# Publicar los paneles

## 1. Compilar

- Rutina: `python -m futbol refrescar` compila todo (resultados rápidos, vídeos, narración, Primera, Segunda,
  Quiniela, Liga F y Portada), pasa las comprobaciones y termina con «Paneles cambiados (republicar): …». Lee la
  salida entera.
- A mano (tras cambiar código): `python -m futbol report --rapido`, `python -m futbol --liga 2 report --rapido`,
  `python -m futbol quiniela-panel`, `python -m futbol ligaf`, `python -m futbol portada`. Con una predicción nueva
  guardada, `report` sin `--rapido`.
- Si se tocó el diseño o los textos, antes de publicar pasa la skill **revision-panel**.

## 2. Comprobar

`python -m futbol comprobar`. Si hay errores («✗»):

| Error | Qué hacer |
|---|---|
| Sin resultado cargado | `python -m futbol [--liga 2] ingest-rapido`. Si el partido no ha terminado o la fuente no lo trae, no se inventa: siguiente pasada. |
| Clasificación distinta de la oficial | Buscar la causa (resultado que falta o mal cargado, aplazado, sanción con puntos). Se corrige solo si es un dato nuestro; una sanción administrativa se cuenta en el resumen. |
| El panel no enseña la última predicción | `python -m futbol report` (sin `--rapido`) y `python -m futbol portada`. |
| Probabilidades incoherentes | **No se publica** ese panel; se describe el caso en el resumen. |

Aviso «Bajas sin fuente»: no impide publicar. Se busca la noticia que la confirma y se registra con su enlace
(`bajas add … --fuente`), o se quita la baja; mientras siga abierto, va en «Lo que no he podido comprobar».

Se repite `comprobar` hasta que no quede ningún error que dependa de nosotros.

## 3. Publicar

Solo los paneles que hayan cambiado (los que lista `refrescar`, o los que se hayan recompilado a mano). Antes, copia
cada fichero a una carpeta **nueva** del scratchpad (`mkdir -p` y `cp`; nunca `rm -rf` con variables). Siempre con
`url`; **nunca** se pasa `capabilities` (se conservan las que tiene cada artifact).

| Panel | Fichero | Artifact | files |
|---|---|---|---|
| Primera | `reports/panel.html` | https://claude.ai/artifact/6BRH3UBEVrzesHpeF8CBYd | `archivo/<temporada>.json` ← `reports/archivo/<temporada>.json`, `archivo/indice.json` ← `reports/archivo/indice.json`, `jugadores/<temporada>.json` ← `reports/jugadores/<temporada>.json` |
| Segunda | `reports/segunda/panel.html` | https://claude.ai/artifact/8impMVJBH8xbATmmEG8X2u | `archivo/<temporada>.json` ← `reports/segunda/archivo/<temporada>.json`, `archivo/indice.json` ← `reports/segunda/archivo/indice.json`, `jugadores/<temporada>.json` ← `reports/segunda/jugadores/<temporada>.json` |
| Quiniela | `reports/quiniela/panel.html` | https://claude.ai/artifact/2n5rtnrdgKVNrygcYhJWQJ | — |
| Liga F | `reports/ligaf/panel.html` | https://claude.ai/artifact/D2WLo9ErCsoj71wFR5vHpD | — |
| Portada | `reports/portada/panel.html` | https://claude.ai/artifact/W6hoLAXbx7qz45Zkb2Zet5 | cada `fotos/<equipo>.jpg` que nombre la página (las noticias llevan la foto del estadio del equipo): `grep -o "fotos/[a-z0-9-]*\.jpg" reports/portada/panel.html \| sort -u`, desde `reports/portada/fotos/` |

**Versión interna (solo para el usuario).** `report` escribe además `reports/interno/panel.html` y
`reports/segunda/interno/panel.html`: el mismo panel con la pestaña Interno, «Partido completo» y los recuentos
nuestros. El panel público (el de la tabla) no los lleva: lo que solo debe verse dentro va entre `<!--INT-->` y
`<!--/INT-->` en `futbol/report.py`. Los internos tienen su propio artifact privado y llevan los mismos `files` que
su panel público:

| Panel interno | Fichero | Artifact |
|---|---|---|
| Interno Primera | `reports/interno/panel.html` | https://claude.ai/artifact/Wf9QzbtJpaW9x8q9nif4Pw |
| Interno Segunda | `reports/segunda/interno/panel.html` | https://claude.ai/artifact/2XknU2arkGBTh8iVDmFh5a |

- Se republican en el post partido, en la actualización y después de cambiar código; en el refresco rutinario, no.
- No se comparten, no se enlazan desde ninguna página pública y nunca se publica el fichero interno en el artifact
  público (ni al revés). Antes de publicar un panel público: `grep -c 'data-view="interno"' <fichero>` tiene que dar 0.

- Si la salida lista «Fotos nuevas», se republica cada panel que nombra (aunque no haya cambiado) añadiendo a sus
  `files` las entradas `fotos/<equipo>.jpg` que indica. Los ficheros ya publicados se conservan.
- Si la respuesta es «Repeat the identical Artifact call once now», se repite la misma llamada una vez.
- Si la respuesta es «Nothing was published… not read as published or listed by you in this session» (pasa con los
  `files` de Primera y Segunda cuando la sesión se ha reiniciado), se listan los ficheros publicados
  (`action: "list"`, `scope: "files"`, con la `url`) y se repite la llamada. No se usa `overwrite_unread`.
- Avisos que ya se conocen y **no** se arreglan declarando capacidades: Segunda «refers to the db capability» y
  Quiniela «refers to the mcp capability» (el botón queda oculto sin ella).

## 4. Cerrar

1. `python -m futbol publicado`.
2. Si cambió código o documentación: commit con la **lista explícita** de ficheros (nunca `git add -A`), mensaje en
   español con la cifra o el motivo, terminado con las líneas de atribución de la sesión, y `git push -u origin main`
   (hasta 4 reintentos si falla la red). El árbol tiene que quedar limpio.
3. Memoria: `python -c "import sys; sys.path.insert(0,'.'); from futbol.cli import persist; persist('<motivo>')"`.
3b. Prepartidos automáticos: `python -m futbol prepartidos` y, si dice FALTA o SOBRA, la sección 1 de la skill
   prepartido-automatico (crear o borrar esas tareas de un solo uso y apuntarlas). `data/prepartidos.json` va en el commit.
4. Resumen en una o dos líneas: qué se republicó y cualquier error o aviso abierto (los «lejos del mercado» van con
   el partido y las cifras).
5. El resumen termina **siempre** con «Lo que no he podido comprobar»: cada cosa que se ha dado por buena sin
   verificarla en esta pasada, una por línea y con el motivo. Por ejemplo: un resultado que la fuente aún no traía,
   una previa sellada con `--sin-revision`, una baja con una sola fuente de prensa, una foto de boleto que se leía
   mal, un panel que no se abrió después de publicar, un aviso de `comprobar` que se dejó pasar. Si no hay nada,
   «Nada: todo comprobado». No se rellena con cosas que sí se comprobaron.

## 5. Lo que no se hace nunca

- Publicar un panel con errores de `comprobar` que dependan de nosotros, o con probabilidades incoherentes.
- Pasar `capabilities` al publicar, o publicar sin `url` (crearía un artifact nuevo).
- Publicar el panel interno en un artifact público, compartirlo o enlazarlo desde una página pública.
- `git add -A` o listas de ficheros generadas con un comando; `rm -rf` con variables.
- Inventar un resultado que la fuente no trae, o completar un dato a ojo.
- Cambiar tareas programadas (salvo crear y borrar las de un solo uso «Prepartido automático …», como manda su skill), compartir un panel, enviar nada fuera o gastar créditos sin que el usuario lo pida.
- Saltarse una acción bloqueada o denegada por otro camino.
- Decir en el resumen que algo está comprobado si no se ha comprobado.
