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
(`bajas add … --fuente`; una oficial basta, de prensa hacen falta tres medios distintos), o se quita la baja; mientras siga abierto, va en «Lo que no he podido comprobar».

Se repite `comprobar` hasta que no quede ningún error que dependa de nosotros.

## 3. Publicar

Solo los paneles que hayan cambiado (los que lista `refrescar`, o los que se hayan recompilado a mano). Antes, copia
cada fichero a una carpeta **nueva** del scratchpad (`mkdir -p` y `cp`; nunca `rm -rf` con variables). Siempre con
`url`; **nunca** se pasa `capabilities` (se conservan las que tiene cada artifact).

| Panel | Fichero | Artifact | files |
|---|---|---|---|
| Primera | `reports/panel.html` | https://claude.ai/artifact/6BRH3UBEVrzesHpeF8CBYd | `archivo/<temporada>.json` ← `reports/archivo/<temporada>.json`, `archivo/indice.json` ← `reports/archivo/indice.json`, `jugadores/<temporada>.json` ← `reports/jugadores/<temporada>.json`, `onces/<temporada>.json` ← `reports/onces/<temporada>.json`, `tiros/<temporada>.json` ← `reports/tiros/<temporada>.json` (el mapa de tiros, 17/12/2026) |
| Segunda | `reports/segunda/panel.html` | https://claude.ai/artifact/8impMVJBH8xbATmmEG8X2u | `archivo/<temporada>.json` ← `reports/segunda/archivo/<temporada>.json`, `archivo/indice.json` ← `reports/segunda/archivo/indice.json`, `jugadores/<temporada>.json` ← `reports/segunda/jugadores/<temporada>.json`, `onces/<temporada>.json` ← `reports/segunda/onces/<temporada>.json` |
| Quiniela | `reports/quiniela/panel.html` | https://claude.ai/artifact/2n5rtnrdgKVNrygcYhJWQJ | — |
| Liga F | `reports/ligaf/panel.html` | https://claude.ai/artifact/D2WLo9ErCsoj71wFR5vHpD | — |
| Portada | `reports/portada/panel.html` | https://claude.ai/artifact/W6hoLAXbx7qz45Zkb2Zet5 | cada `fotos/<equipo>.jpg` que nombre la página (las noticias llevan la foto del estadio del equipo): `grep -o "fotos/[a-z0-9-]*\.jpg" reports/portada/panel.html \| sort -u`, desde `reports/portada/fotos/` |

**Fotos de estadios.** Hay hasta tres por estadio (`<equipo>.jpg`, `--2`, `--3`); qué foto usa la ficha de partido, la Portada y la ficha de equipo, y el encuadre de cada una, lo dice `data/fotos/encuadres.json` (`fotos.variante`, `fotos.estilo`). Primera, Segunda y Portada nombran fotos: si una es nueva, ha cambiado o el panel no la tenía publicada, se añade a `files` del panel que la nombra (`grep -o "fotos/[a-z0-9-]*\.jpg" <panel> | sort -u`, comparado con `action: list`, `scope: files` del artifact); las que ya están publicadas y no han cambiado no hace falta reenviarlas.

**Un solo panel, con Interno dentro (decidido por el usuario el 7/12/2026).** Mientras no haya web, los paneles de
Primera y Segunda llevan la pestaña Interno, «Partido completo» y los recuentos nuestros: `report` escribe un único
`panel.html` por liga (`PANEL_UNICO = True` en `futbol/report.py`) y no hay versión interna aparte. El usuario sabe
que lo ve quien tenga invitación a esos paneles. Los dos artifacts internos antiguos (Interno Primera e
Interno Segunda) se borraron el 13/12/2026 a petición del usuario; cuando se haga la web, lo interno irá en páginas nuevas.

- Portada, Quiniela y Liga F siguen sin recuentos nuestros ni enlaces a Interno.
- El día que se monte la web: `PANEL_UNICO = False`. Entonces lo que va entre `<!--INT-->` y `<!--/INT-->` sale del
  panel público y el completo se escribe en `reports[/segunda]/interno/panel.html`, que no se comparte ni se enlaza.


## 4. En el servidor (`LAB_WEB=1`)

En el servidor propio (docs/servidor.md) no hay artifacts: la web es la carpeta `LAB_WEB_DIR` (`/var/www/laboratorio`)
y Caddy la sirve. Se nota porque la variable `LAB_WEB` vale `1` (la ponen `scripts/servidor/tarea.sh` y `arrancar.sh`).

1. Compilar y comprobar igual que en las secciones 1 y 2. En modo web Primera y Segunda salen sin Interno y la versión
   completa va aparte, en `/interno/`, detrás de contraseña.
2. Publicar es `python -m futbol publicar-web` (todas) o `python -m futbol publicar-web --paneles primera,portada`
   (solo las que cambiaron). Copia cada página con sus ficheros y fotos y cambia la carpeta de golpe, así que nadie ve
   una página a medias. No se usa la herramienta Artifact ni ArtifactData.
3. Después, igual que aquí: `python -m futbol publicado` (y `LIGA=2` si se publicó Segunda), memoria con `persist(…)`,
   commit con la lista explícita de ficheros y push. Con `LAB_PRUEBA=1` no hay commit ni push.
4. Prepartidos y resultados: no se programan tareas. El reloj del servidor (`scripts/servidor/reloj.py`, cada 5 minutos)
   los lanza solo; `python -m futbol prepartidos` puede decir FALTA y no pasa nada.
5. Lo que el usuario apunta en las páginas internas (cuotas de bet365, quinielas, boletos) está en `data/web/`.

## 5. Lo que no se hace nunca

- Publicar un panel con errores de `comprobar` que dependan de nosotros, o con probabilidades incoherentes.
- Pasar `capabilities` al publicar, o publicar sin `url` (crearía un artifact nuevo).
- Con la web montada (`PANEL_UNICO = False`): publicar el panel interno en un artifact público, compartirlo o enlazarlo.
- `git add -A` o listas de ficheros generadas con un comando; `rm -rf` con variables. Las dos cosas, y tocar a mano una previa o
  crónica sellada, las corta el guardián (`.claude/hooks/guarda.py`): si una orden sale rechazada con «Regla del
  Laboratorio», se corrige la orden; no se rodea.
- Inventar un resultado que la fuente no trae, o completar un dato a ojo.
- Cambiar tareas programadas (salvo crear y borrar las de un solo uso «Prepartido automático …», como manda su skill), compartir un panel, enviar nada fuera o gastar créditos sin que el usuario lo pida.
- Saltarse una acción bloqueada o denegada por otro camino.
- Decir en el resumen que algo está comprobado si no se ha comprobado.
