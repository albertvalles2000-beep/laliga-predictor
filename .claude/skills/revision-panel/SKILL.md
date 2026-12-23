---
name: revision-panel
description: Revisión de un panel del Laboratorio antes de publicarlo, después de cambiar su diseño, sus textos o su código (futbol/report.py, equipos.py, portada.py, report_quiniela.py, ligaf.py): capturas en ordenador y móvil, desbordes, errores, cifras coherentes y textos que no suenen a máquina. No hace falta en un refresco rutinario sin cambios de código.
---

# Revisión del panel

## 1. Compilar

`python -m futbol report --rapido` (y `--liga 2`, `quiniela-panel`, `ligaf` o `portada`, según lo tocado).

## 2. Capturas y comprobaciones automáticas

**«Juegos del día»** (`futbol/juegos.py`, `futbol/quien_es.py`): `python3 .claude/skills/revision-panel/prueba_juegos.py` (calendario, duelos congelados y página) y, para jugarlos enteros con capturas, `juega.js` (cómo lanzarlo, en su cabecera; necesita compilar con `LAB_JUEGOS_PRUEBA=1`, que además de la página escribe `reports/juegos/prueba.html`).

**Fichas montadas al abrirlas** (`futbol/diferido.py`, `FICHAS_DIFERIDAS` en `futbol/report.py`): en Primera, Segunda,
Liga F e Interno cada ficha cerrada (partido, crónica, equipo, entrenador) deja un ancla `<template data-sec="id">` y viaja
como texto al final del documento, igual que las jornadas ocultas (dentro de su caja); no existen en la página hasta que se
abre. Un script que prepare algo dentro de las fichas al cargar tiene que hacerlo con una función que reciba la raíz,
llamarla con `document` y apuntarla en `window.__secIni` (`(window.__secIni = window.__secIni || []).push(fn)`), sin
repetir el trabajo si ya se hizo; para buscar una ficha por su id se usa `LabSec(id)` (la monta si hace falta) o
`LabSec.hay(id)`, no `document.getElementById`. Para comprobar un cambio así, se abren las mismas fichas en la versión
anterior y en la nueva y se compara lo que queda en pantalla.

```
node .claude/skills/revision-panel/revisar.js reports <scratchpad>/rev v-jornada v-apuestas v-resultados v-lectura v-equipos <ficha>@analisis <ficha>@apuestas <ficha-final> t-<equipo>
```

- `<ficha>`: id de una ficha por jugar (`p-<temporada>-<local>-<visitante>`); `<ficha-final>`: una jugada
  (`…-final`). Los ids salen de `grep -o 'id="p-[^"]*"' reports/panel.html | head`.
- Para Segunda, `reports/segunda`; para la Quiniela, `reports/quiniela` (hash vacío: `v-`).
- Cada línea dice ✓ o ✗ con el problema: desborde en móvil (390 px), restos como «nan» o «None», bloques vacíos o
  errores de JavaScript («claude is not defined» es normal fuera de claude.ai y no se cuenta).

Después **mira las capturas** (Read de los .png) con esta lista:

- [ ] Se lee de arriba abajo, sin saltar de tema, y sin huecos grandes (columnas de alturas muy distintas).
- [ ] Las cifras coinciden entre pestañas: la posesión, los tiros y los córners de «El partido en 30 segundos»
      son los mismos que los de «Dónde se decide» y los de las apuestas.
- [ ] En el móvil nada se corta ni obliga a desplazarse de lado; los botones se pueden pulsar.
- [ ] Las barras y los gráficos tienen escala y leyenda, y el color significa lo mismo en todo el panel (gráficos:
      skill **dataviz**). Colores ya validados con su `validate_palette.js`: local `--home` #2563b8, visitante
      `--away` #7c3aed, empate `--draw` #6b7783 (texto blanco legible encima), «la recomendada» #2563b8 y «con más
      cuota» #7c3aed, y la paleta `CAT` de `futbol/report.py` para varias series en orden fijo. El verde, el ámbar y el
      rojo (`--good`, `--warn`, `--bad`) son de estado (mejor, aviso, peor) y no se usan para series. Un color nuevo
      se valida antes de usarlo; nunca colores de club para distinguir series (dos equipos de blanco salen iguales), salvo
      en las barras de comparar dos equipos («El partido en cifras», «El contexto», «En casa y fuera», aprobado el 11/12/2026):
      ahí van el color de cada club (`colores_partido` en `futbol/report.py`) y, si se parecen, el visitante pasa a gris.
- [ ] Las líneas llevan el nombre de cada serie al final y, al pasar el ratón, los valores (`line_svg`).
- [ ] Ningún bloque dice «pendiente» o está vacío sin explicar por qué.

## «Volver» y Atrás (si cambia la navegación)

`node .claude/skills/revision-panel/volver.js reports reports/panel.html <scratchpad>/volver.json [movil]` (y `reports/segunda`,
`reports/ligaf`): entra por un enlace de cada clase desde cada pestaña y ficha, pulsa «Volver» y Atrás, comprueba texto, página,
pestaña, jornada y altura, y recorre las cadenas (recargar, enlace directo, doble toque). Todo tiene que salir a cero.

## 3. Textos

```
python .claude/skills/revision-panel/textos.py reports/panel.html reports/segunda/panel.html
```

Señala muletillas, frases que hablan del proceso («no fuerzo», «el modelo no ve»…), nombres oficiales sin artículo
(«Athletic Club presiona»), restos de datos y párrafos demasiado largos. Las reglas son las de la skill
**previa-partido** (sección 3). Si el hallazgo está en una plantilla del código, se corrige en el código; si está en
una previa o crónica ya guardada, se corrige en la siguiente que se escriba (no se reescriben a mano las antiguas
salvo que el usuario lo pida).

## 4. Seguir

`python -m futbol comprobar` y publicar con la skill **publicar-paneles**.

## 5. Lo que no se hace nunca

- Dar el panel por revisado sin mirar las capturas de móvil y ordenador.
- Reescribir a mano una previa o una crónica ya guardada para arreglar un texto.
- Enseñar en páginas públicas estadísticas de temporadas pasadas o el nombre de una casa de apuestas.
- Dejar pasar una muletilla o una frase sobre el proceso que señale `textos.py`.
- Usar un color nuevo sin validarlo, o colores de club para distinguir series.

## Contraste (obligatorio si cambia `futbol/tema.py` o cualquier color)

La barra y las cabeceras van en azul marino y la lectura sobre claro (9/12/2026). Los fondos oscuros en toda la web se
rechazaron tres veces porque «hay muchas cosas que no se leen bien», así que ningún cambio de color se publica sin
pasar el medidor:

`node .claude/skills/revision-panel/contraste.js <panel.html> 4.5`

Mide cada texto de la página (también el de las fichas ocultas) contra su fondo y lista los que no llegan a 4,5:1
(3:1 en letra grande). Tiene que salir «0 tipos» en los cinco paneles. Lo que va sobre foto o degradado no lo mide:
eso se mira en las capturas. Lo que va suelto sobre el fondo de la página se mide contra su gris azulado; si es de los que caen sobre el
azul de arriba (`futbol/fondo.py`), va en blanco y tiene que estar en la lista `AZUL` del medidor.

## Repaso automático de todas las pantallas

`node .claude/skills/revision-panel/repaso.js <carpeta con panel.html y sus ficheros>` abre cada apartado y una muestra
de fichas de partido, equipo, entrenador y jugador, en ordenador y móvil, y avisa de errores, desbordes, imágenes rotas,
enlaces internos sin destino y textos sin rellenar. Los paneles plegados de Interno salen como «vacíos»: no lo son.
