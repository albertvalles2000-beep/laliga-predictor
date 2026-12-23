# El Laboratorio en un servidor propio (VPS KVM 4)

Guía paso a paso para tener la web en el servidor y que **todo se actualice desde allí**: datos, resultados,
previas, crónicas, prepartidos y páginas. Para seguirla sin saber de servidores (17/12/2026).

## Cómo funciona

- **El programa** (`python -m futbol …`) baja resultados, calcula predicciones y monta las páginas.
- **Claude Code**, el mismo asistente de ahora, instalado en el servidor, hace el trabajo de analista: previas,
  crónicas, revisiones, bajas y publicar. Sigue las mismas reglas, que van en el repositorio (`CLAUDE.md` y
  `.claude/skills/`).
- **Cron**, el reloj del servidor, lanza cada tarea a su hora (`scripts/servidor/tareas.sh`) y los prepartidos 50
  minutos antes de cada partido (`scripts/servidor/reloj.py`).
- **Caddy**, el servidor web, enseña la carpeta `/var/www/laboratorio` en el dominio, con el candado. La parte interna
  (`/interno/`) pide usuario y contraseña.
- Un servicio pequeño (`laboratorio-api`) guarda lo que se apunta en las páginas internas: cuotas, quinielas y boletos.

## Quién hace qué

| | Albert | Socio |
|---|---|---|
| Antes | Decide la cuenta de Claude; tiene a mano los datos del aviso legal | Tiene el VPS con Ubuntu 24.04 y el dominio |
| Paso 5 | Añade la clave del servidor en GitHub | Crea la clave y se la pasa |
| Paso 7 | Si es su cuenta de Claude, entra con ella cuando salga el enlace | Instala Claude Code |
| Paso 8 | Le dice los datos del titular (o los escribe él) | Escribe las claves en el servidor |
| Paso 12 | Pide a Claude en claude.ai que apague las tareas de allí | Enciende las tareas del servidor |

> **Claves y contraseñas: nunca en un chat, un correo ni GitHub.** Solo se escriben en el servidor (paso 8).

## Los pasos

Cada bloque gris es un comando: se copia, se pega en la terminal del servidor y se pulsa Intro. Si pide confirmar,
`y` o `s` e Intro. Lo que va en MAYÚSCULAS (IP, DOMINIO) se cambia por lo vuestro.

### 0. Comprobar que el VPS lleva Ubuntu 24.04

En el panel del hosting, la ficha del VPS dice el sistema operativo. Si no lleva **Ubuntu 24.04**, en ese mismo panel
suele haber «Reinstalar» o «Cambiar sistema operativo»: elegid Ubuntu 24.04 (sin panel de control añadido). Ojo:
reinstalar borra lo que hubiera en el VPS. Una vez dentro (paso 1), también se ve con `cat /etc/os-release`.

### 1. Entrar al servidor

En el panel del hosting apunta la **IP** y la **contraseña de root**. Desde el ordenador abre una terminal
(Windows: PowerShell; Mac: Terminal) y escribe:

```bash
ssh root@IP
```

La primera vez pregunta si te fías: `yes`. Al escribir la contraseña no se ve nada; es normal. (Muchos hostings tienen
también una terminal en el navegador, dentro de su panel.)

### 2. Poner el sistema al día y en hora de Madrid

```bash
apt update && apt upgrade -y && timedatectl set-timezone Europe/Madrid
```

### 3. Crear el usuario del Laboratorio

```bash
adduser --disabled-password --gecos "" laboratorio
```

### 4. Instalar lo necesario

```bash
apt install -y software-properties-common git curl
```

```bash
add-apt-repository -y ppa:deadsnakes/ppa && apt update && apt install -y python3.13 python3.13-venv python3.13-dev
```

```bash
apt install -y caddy
```

Si el sistema es **Ubuntu 22.04** y ese comando dice que no encuentra `caddy`, se instala desde su repositorio oficial:

```bash
apt install -y debian-keyring debian-archive-keyring apt-transport-https && curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg && curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list && apt update && apt install -y caddy
```

```bash
mkdir -p /var/www/laboratorio && chown laboratorio:laboratorio /var/www/laboratorio
```

### 5. Conectar el servidor con GitHub

1. Pasa al usuario del Laboratorio y crea su clave:

```bash
su - laboratorio
```

```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519 -C "servidor-laboratorio" && cat ~/.ssh/id_ed25519.pub
```

2. Sale una línea que empieza por `ssh-ed25519`: es la parte **pública** y se puede mandar. Pásasela a Albert.
3. **Albert**: GitHub → repositorio `laliga-predictor` → Settings → Deploy keys → Add deploy key. Título «Servidor»,
   pega la línea, marca **Allow write access** y guarda.
4. En el servidor (sigues como `laboratorio`):

```bash
git clone git@github.com:albertvalles2000-beep/laliga-predictor.git ~/laliga-predictor
```

(Pregunta si te fías de github.com: `yes`.)

### 6. Instalar el programa

```bash
cd ~/laliga-predictor && python3.13 -m venv .venv && .venv/bin/pip install -U pip && .venv/bin/pip install -r requirements.txt
```

Tarda unos minutos.

### 7. Instalar Claude Code y entrar con la cuenta

```bash
curl -fsSL https://claude.ai/install.sh | bash
```

Sal (`exit`), vuelve a entrar (`su - laboratorio`) y arráncalo una vez dentro del proyecto:

```bash
cd ~/laliga-predictor && claude
```

- Pregunta si te fías de la carpeta: sí.
- **Con una cuenta de Claude**: elige entrar con la cuenta. Sale un enlace: se abre en el navegador de quien tenga la
  cuenta, se entra y se pega en la terminal el código que da.
- **Con una clave de la API de Anthropic** (la recomendada para un servidor que trabaja solo): se crea en
  console.anthropic.com → API keys, con un **límite de gasto mensual** puesto en Billing → Limits. No hace falta
  entrar; la clave va en el paso 8 como `ANTHROPIC_API_KEY`. Lo que cuesta cada tarea queda en
  `registro/gasto.csv`.

Para salir, escribe `/exit`.

### 8. Escribir las claves en el servidor

```bash
nano ~/.claves_laboratorio
```

Se abre un editor. Una línea por clave, con la clave en lugar de los puntos (la que no tengáis, fuera):

```
YOUTUBE_API_KEY=...
THE_ODDS_API_KEY=...
APIFOOTBALL_KEY=...
PITCHAPI_KEY=...
LAB_TITULAR=...
LAB_NIF=...
LAB_DOMICILIO=...
LAB_CONTACTO=...
LAB_REGISTRO=...
```

Guarda con `Ctrl+O` e Intro y sal con `Ctrl+X`. Después:

```bash
chmod 600 ~/.claves_laboratorio
```

### 9. Primera puesta en marcha

Rehace las bases de datos con la memoria del repositorio, baja los partidos, monta las cinco páginas y las deja en
`/var/www/laboratorio`. **Tarda bastante (puede pasar de una hora)**; se queda trabajando aunque cierres la terminal:

```bash
cd ~/laliga-predictor && nohup scripts/servidor/arrancar.sh > ~/arranque.log 2>&1 &
```

Para ver cómo va: `tail -f ~/arranque.log` (y `Ctrl+C` para dejar de mirar). Termina con «Hecho».

### 10. Poner la web en el dominio

**Si aún no tenéis dominio**, se puede probar con la IP: en el punto 3 de abajo, cambia la línea
`DOMINIO, www.DOMINIO {` por `:80 {`. La web se abre en `http://IP` (sin candado). Cuando compréis el dominio, se
vuelve a poner la línea con el dominio y se recarga Caddy.

1. En el panel del dominio, crea un registro **A** del dominio y otro de `www` apuntando a la IP del servidor. Puede
   tardar de minutos a unas horas.
2. Vuelve a root (`exit`) y crea la contraseña de la parte interna:

```bash
caddy hash-password
```

   Pide la contraseña dos veces y saca una línea larga que empieza por `$2a$`. Cópiala.
3. Copia la configuración de ejemplo:

```bash
cp /home/laboratorio/laliga-predictor/scripts/servidor/Caddyfile.ejemplo /etc/caddy/Caddyfile && nano /etc/caddy/Caddyfile
```

   Cambia las dos veces que pone `DOMINIO` por el dominio (sin `https://`) y `HASH` por la línea del punto 2. Guarda
   (`Ctrl+O`, Intro, `Ctrl+X`).
4. Enciende el almacén de las páginas internas y recarga Caddy:

```bash
cp /home/laboratorio/laliga-predictor/scripts/servidor/laboratorio-api.service /etc/systemd/system/ && systemctl enable --now laboratorio-api && systemctl reload caddy
```

Abre el dominio en el navegador: sale la Portada con el candado. `DOMINIO/interno/primera/` pide usuario (`albert`) y
la contraseña.

### 11. Tareas en modo prueba

Mientras se prueba, las tareas de claude.ai siguen trabajando. El servidor solo refresca dos veces al día y no sube
nada a GitHub, para no pisarse:

```bash
su - laboratorio -c "~/laliga-predictor/scripts/servidor/tareas.sh --prueba"
```

Lo que hace cada tarea queda en `~/laliga-predictor/registro/`.

### 12. El cambio: que el servidor lo haga todo

Cuando la web del servidor vaya bien unos días:

1. **Albert** le pide a Claude en claude.ai que apague las tareas de allí (refresco, post partido, actualización,
   quiniela, sanciones, resumen y onces) y que deje de programar prepartidos.
2. **Socio** enciende todas las del servidor:

```bash
su - laboratorio -c "~/laliga-predictor/scripts/servidor/tareas.sh"
```

Desde ese momento todo se hace en el servidor: actualización lunes y jueves, quiniela los viernes, refrescos, post
partido, sanciones los miércoles, prepartidos 50 minutos antes de cada partido y resultados al acabar.

## «Juegos del día»

Una página con dos juegos diarios, «¿Quién es?» y «¿Quién más?» (`/juegos/`, `python -m futbol juegos`), que se compila con el refresco, antes que la Portada. El calendario de escondidos está en `data/quien_es.json` y los duelos en `data/juegos.json` (los dos versionados y revueltos; los días ya puestos hasta hoy no cambian). Los datos de las leyendas, en `data/leyendas.json`: solo se vuelven a pedir a mano (`python -m futbol.leyendas`). Solo salen escondidas las de `data/leyendas_carreras.txt`, con la carrera repasada a mano; para añadir una, se repasa antes su carrera entera.

## Datos de los equipos siempre al día

Plan aprobado por el usuario el 20/12/2026.

**El problema de hoy.** Cada panel es una página única de unos 15 MB. Cambiar un solo dato obliga a montarla entera
(5 a 8 minutos) y a subirla otra vez. Por eso los datos llegan a tirones: un refresco cada dos horas, el resultado casi
dos horas después de que empiece el partido, los prepartidos a su hora. Y si dos tareas coinciden, una se aparta y
espera su turno.

**Con la web en el servidor propio: la página por un lado y los datos por otro.**

- La página es fija. Al abrirse, lee unos ficheros pequeños: la clasificación, los resultados, las cifras de cada
  equipo y las rachas.
- El servidor reescribe solo esos ficheros, sin volver a montar la página. Es el «marcador en directo sin recompilar»
  aprobado el 18/12.

**Qué pasa en un día de partidos.**

- En horario de partido, el servidor pregunta a ESPN cada minuto.
- Mientras se juega, el marcador, el minuto, los goleadores y la tabla en directo se actualizan solos cada 30 a 60
  segundos, sin recargar la página.
- Al acabar un partido, el servidor carga el resultado y rehace la clasificación, las cifras y la racha de esos dos
  equipos. Tarda uno o dos minutos.

**Lo que no puede ser instantáneo.**

- Las cifras finas (tiros, posesión, la narración jugada a jugada) llegan de ESPN unos minutos después del final.
- Las sanciones se conocen los miércoles, cuando reúne el Comité.
- Las crónicas y las previas hay que escribirlas y revisarlas antes de publicarlas.

**Coste.** Ninguno extra: ESPN es gratis y son una consulta por minuto y por liga.

## Si algo va mal

| Qué pasa | Qué mirar |
|---|---|
| La web no abre | `systemctl status caddy`; que el dominio apunte a la IP |
| Una página no se ha puesto al día | El último fichero de `~/laliga-predictor/registro/` de esa tarea |
| Una tarea no se hizo | `registro/saltadas.log` (otra tarea seguía trabajando) y `crontab -l` |
| Las páginas internas no guardan | `systemctl status laboratorio-api` |
| Claude no arranca en las tareas | `claude` a mano como `laboratorio`: puede haber caducado la sesión de la cuenta |

Quitar todas las tareas: `scripts/servidor/tareas.sh --quitar`.

## Copias de seguridad

El código, las previas, las crónicas y la memoria están en GitHub (cada tarea sube lo suyo). Lo que **no** está en
GitHub: lo apuntado en las páginas internas (`~/laliga-predictor/data/web/`) y las claves. Conviene copiar
`data/web/` de vez en cuando o activar las copias automáticas del VPS si el hosting las ofrece.

## Qué hay en `scripts/servidor/`

| Fichero | Para qué |
|---|---|
| `arrancar.sh` | Primera puesta en marcha (paso 9) |
| `tarea.sh` | Lanza una tarea con Claude Code: lee las claves, se pone al día con GitHub y guarda el registro |
| `tareas/*.md` | Las órdenes de cada tarea (las mismas que hoy usan las tareas de claude.ai, adaptadas) |
| `tareas.sh` | Pone las tareas en el cron (`--prueba`, todas o `--quitar`) |
| `reloj.py` | Cada 5 minutos: lanza el prepartido 50 minutos antes de cada turno y el resultado 115 después |
| `Caddyfile.ejemplo` | Configuración de la web con la parte interna protegida |
| `laboratorio-api.service` | El almacén de las páginas internas, como servicio del sistema |
