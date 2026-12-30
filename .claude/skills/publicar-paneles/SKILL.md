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
  `python -m futbol quiniela-panel`, `python -m futbol ligaf`, `python -m futbol juegos`, `python -m futbol portada`. Con una predicción nueva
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

Aviso «Fichajes: N por apuntar»: `python -m futbol detector-fichajes`, leer los artículos y apuntarlo con
`fichajes add "<jugador>" --de … --a … --tipo … --pos … --puesto … --fecha AAAA-MM-DD --fuente …` (una oficial vale sola, de
prensa tres medios; el precio, solo si lo dice una oficial). Se recompilan las dos ligas y `data/fichajes.json` con
`data/fichajes_hist.jsonl` van en el commit.

Aviso «Crónicas con cifras que ESPN ha corregido» (24/12/2026): ESPN retoca tiros, córners o faltas uno o dos días después.
Si el texto de la crónica, «Acertamos» o «Fallamos» nombra esa cifra, se corrige y se rehace por su camino (`revisar-cronica`,
revisor nuevo, `revision-cronica`, `cronica`); si no la nombra, se vuelve a guardar igual con `cronica` para que coja las de
ahora. Se mira también la causa apuntada (`causa`).

Se repite `comprobar` hasta que no quede ningún error que dependa de nosotros.

## 3. Publicar

Solo los paneles que hayan cambiado (los que lista `refrescar`, o los que se hayan recompilado a mano). Antes, copia
cada fichero a una carpeta **nueva** del scratchpad (`mkdir -p` y `cp`; nunca `rm -rf` con variables). Siempre con
`url`; **nunca** se pasa `capabilities` (se conservan las que tiene cada artifact).

| Panel | Fichero | Artifact | files |
|---|---|---|---|
| Primera | `reports/panel.html` | https://claude.ai/artifact/6BRH3UBEVrzesHpeF8CBYd | `fichas.json` (lo hace `envolver.py --aparte`, ver abajo), `archivo/<temporada>.json` ← `reports/archivo/<temporada>.json`, `archivo/indice.json` ← `reports/archivo/indice.json`, `jugadores/<temporada>.json` ← `reports/jugadores/<temporada>.json`, `onces/<temporada>.json` ← `reports/onces/<temporada>.json`, `tiros/<temporada>.json` ← `reports/tiros/<temporada>.json` (el mapa de tiros, 17/12/2026), `tacto/*` ← `reports/tacto/*` |
| Segunda | `reports/segunda/panel.html` | https://claude.ai/artifact/8impMVJBH8xbATmmEG8X2u | `fichas.json` (lo hace `envolver.py --aparte`, ver abajo), `archivo/<temporada>.json` ← `reports/segunda/archivo/<temporada>.json`, `archivo/indice.json` ← `reports/segunda/archivo/indice.json`, `jugadores/<temporada>.json` ← `reports/segunda/jugadores/<temporada>.json`, `onces/<temporada>.json` ← `reports/segunda/onces/<temporada>.json`, `tacto/*` ← `reports/segunda/tacto/*` |
| Quiniela | `reports/quiniela/panel.html` | https://claude.ai/artifact/2n5rtnrdgKVNrygcYhJWQJ | — |
| Liga F | `reports/ligaf/panel.html` | https://claude.ai/artifact/D2WLo9ErCsoj71wFR5vHpD | cada `fotos/<equipo>.jpg` que nombre la página, desde `data/fotos/` (27 subidas el 23/12/2026), `tacto/*` ← `reports/ligaf/tacto/*` |
| Juegos del día | `reports/juegos/panel.html` | https://claude.ai/artifact/HWowkJjhjUdrPJUMKnB3WA | `fotos/<nombre>.webp` ← `reports/juegos/fotos/<nombre>.webp` (todas; `data/quien_es.json` y `data/juegos.json` van en el commit si cambian; las leyendas que pueden salir son las de `data/leyendas_carreras.txt`, repasadas a mano) |
| Portada | `reports/portada/panel.html` | https://claude.ai/artifact/W6hoLAXbx7qz45Zkb2Zet5 | cada `fotos/<equipo>.jpg` que nombre la página (las noticias llevan la foto del estadio del equipo): `grep -o "fotos/[a-z0-9-]*\.jpg" reports/portada/panel.html \| sort -u`, desde `reports/portada/fotos/` |

**Con la herramienta `publish_files`** (la que hay desde el 23/12/2026): sube el fichero tal cual, así que antes se le pone el armazón
con `python3 -I .claude/skills/publicar-paneles/envolver.py <copia/panel.html>` (deja `index.html` al lado; no hace falta en Juegos del día
ni en `interno/segunda`, que ya llevan doctype). Se manda como `index.html`, con `base_version` de `get_artifact` y, si `read` no es `owner`,
el mismo valor en `shared_live`. Lo que no se nombra se conserva: las fotos y los json solo se mandan si cambian.

**Antes de subir, las fotos** (30/12/2026; la Portada pedía seis fotos que nunca se habían subido): `python3 -I .claude/skills/publicar-paneles/fotos_subidas.py <carpeta de copias>`
dice qué fotos o escudos pide cada página y no están en su artifact. Los que falten van en la misma subida (`reports/fotos/…`, `reports/tacto/…`;
los de Interno `segunda/…`, de `reports/segunda/…`) y después se apuntan con `--apuntar <página>`; `subidos.json` va en el commit.

**Primera y Segunda, siempre con `--aparte`** (Segunda desde el 26/12/2026, Primera desde el 28/12): `python3 -I .claude/skills/publicar-paneles/envolver.py --aparte <copia de segunda/panel.html> --aparte <copia de primera/panel.html>` deja al lado de cada uno
`index.html` y `fichas.json`, y se suben **los dos juntos**. Con todo en un fichero claude.ai no podía revisar la página y los invitados de fuera de la
organización veían un error; además, Primera tarda en el móvil unos 4,5 segundos en vez de 7. Si `publish_files` avisa de que un `index.html` «can't be
reviewed» en otro panel, se hace lo mismo con él. Interno sigue en un solo fichero. El aviso habla de la versión anterior: para saber si la nueva pasa, se espera un minuto y se vuelve a mandar igual.

**`tacto/`** (25/12/2026): los scripts y escudos de las piezas que se tocan (choque de escudos, la liga jornada a jornada). Van también a
Interno (`tacto/*` de Primera y `segunda/tacto/*` de Segunda). Sin ellos, esos bloques salen como una caja azul vacía.

**Fotos de estadios.** Hay hasta tres por estadio (`<equipo>.jpg`, `--2`, `--3`); qué foto usa la ficha de partido, la Portada y la ficha de equipo, y el encuadre de cada una, lo dice `data/fotos/encuadres.json` (`fotos.variante`, `fotos.estilo`). Primera, Segunda, Portada y Liga F (`FOTO_CAMPO` y `FOTO_NEUTRA`) nombran fotos: si una es nueva, ha cambiado o el panel no la tenía publicada, se añade a `files` del panel que la nombra (`grep -o "fotos/[a-z0-9-]*\.jpg" <panel> | sort -u`, comparado con `action: list`, `scope: files` del artifact); las que ya están publicadas y no han cambiado no hace falta reenviarlas.

**Interno, en su artifact privado (decidido por el usuario el 18/12/2026).** Primera y Segunda se compilan con
`PANEL_UNICO = False` (`futbol/report.py`): el panel público sale sin la pestaña Interno, sin «Partido completo» y sin
recuentos nuestros, y el completo se escribe en `reports/interno/panel.html` y `reports/segunda/interno/panel.html`.
Los dos van a un solo artifact privado, **Interno** (https://claude.ai/artifact/MmNbaUo5fjmMoyYiqFxJYs), que no se
comparte ni se enlaza desde lo público:

- `index.html` ← `reports/interno/panel.html` (es el `file_path`), con `archivo/`, `jugadores/`, `onces/` y `tiros/`
  de la temporada copiados de `reports/` como en Primera.
- `segunda/panel.html` ← `reports/segunda/interno/panel.html` con `<!doctype html>` delante (es una página de `files`),
  y `segunda/archivo/`, `segunda/jugadores/` y `segunda/onces/` de la temporada desde `reports/segunda/`.
- Las temporadas pasadas y las fotos ya están dentro (copiadas en el servidor el 18/12); solo se reenvía lo que cambie.
  Una foto nueva se copia con `{"artifact": <url del panel público>, "path": "fotos/<equipo>.jpg"}`.
- Se actualiza cada vez que se actualizan Primera o Segunda. Portada, Quiniela y Liga F siguen sin recuentos nuestros
  ni enlaces a Interno.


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
- Publicar el panel interno en otro artifact que no sea Interno, compartirlo o enlazarlo desde lo público.
- `git add -A` o listas de ficheros generadas con un comando; `rm -rf` con variables. Las dos cosas, y tocar a mano una previa o
  crónica sellada, las corta el guardián (`.claude/hooks/guarda.py`): si una orden sale rechazada con «Regla del
  Laboratorio», se corrige la orden; no se rodea.
- Inventar un resultado que la fuente no trae, o completar un dato a ojo.
- Cambiar tareas programadas (salvo crear y borrar las de un solo uso «Prepartido automático …», como manda su skill), compartir un panel, enviar nada fuera o gastar créditos sin que el usuario lo pida.
- Saltarse una acción bloqueada o denegada por otro camino.
- Decir en el resumen que algo está comprobado si no se ha comprobado.
