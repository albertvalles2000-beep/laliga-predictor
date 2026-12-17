# El Laboratorio en un servidor propio (VPS KVM 4)

Guía paso a paso para tener la web alojada en el servidor y que **todo se actualice desde allí**: datos, resultados,
previas, crónicas, prepartidos y páginas. Escrita para seguirla sin saber de servidores (17/12/2026).

## Cómo funciona, en una frase

El servidor hace dos tipos de trabajo:

- **El trabajo de máquina**: bajar resultados, calcular predicciones y montar las páginas. Lo hace el programa
  (`python -m futbol …`) solo.
- **El trabajo de analista**: escribir previas y crónicas, revisarlas, apuntar bajas y decidir qué se publica. Lo hace
  **Claude Code**, el mismo asistente de ahora, instalado en el servidor y lanzado a sus horas por el programador de
  tareas (cron). Sigue las mismas reglas, que están en el repositorio (`CLAUDE.md` y `.claude/skills/`).

La web son páginas estáticas que el servidor web (Caddy) sirve desde una carpeta. Cada vez que algo cambia, se copian
las páginas nuevas a esa carpeta y ya están publicadas.

## Lo que hace falta antes de empezar

| Qué | Quién | Para qué |
|---|---|---|
| El VPS KVM 4 con **Ubuntu 24.04** | Socio | Es la máquina donde vive todo |
| Un **dominio** (por ejemplo `ellaboratorio.es`) | Socio o Albert | La dirección de la web |
| Acceso al repositorio de GitHub | Albert lo da (paso 5) | El código, las reglas y la memoria |
| Una **cuenta de Claude** o una **clave de la API de Anthropic** | Albert decide | Para que Claude Code escriba previas y crónicas |
| Claves propias de **YouTube Data API**, **The Odds API** y **API-Football** | Socio o Albert | Vídeos, cuotas y árbitros. Se escriben en el servidor, nunca en un chat ni en el código |
| Datos del titular para el aviso legal | Albert | Nombre, NIF, domicilio, correo de contacto y registro |

> **Las claves y contraseñas nunca se pegan en un chat, en un correo ni en GitHub.** Solo se escriben directamente en
> el servidor, en el fichero del paso 8.

## Los pasos

Cada bloque gris es un comando: se copia, se pega en la terminal del servidor y se pulsa Intro. Si un comando pide
confirmar, se escribe `y` o `s` y se pulsa Intro.

### 1. Entrar al servidor

1. En el panel del hosting, apunta la **IP del servidor** y la **contraseña de root** (o crea una clave SSH si lo
   ofrece).
2. Desde el ordenador abre una terminal. En Windows, «PowerShell»; en Mac, «Terminal».
3. Escribe esto, cambiando `IP` por la IP del servidor:

```bash
ssh root@IP
```

4. La primera vez pregunta si te fías del servidor: escribe `yes`. Luego pide la contraseña: al escribirla no se ve
   nada, es normal.

Muchos hostings tienen también una terminal en el navegador, dentro de su panel, que hace lo mismo.

### 2. Poner el sistema al día

```bash
apt update && apt upgrade -y
```

### 3. Crear el usuario del Laboratorio

Todo funciona con un usuario propio, `laboratorio`, y no con root.

```bash
adduser --disabled-password --gecos "" laboratorio
```

### 4. Instalar lo necesario

Instala Python 3.13, git, el servidor web y Node (lo usa Claude Code):

```bash
apt install -y software-properties-common git curl debian-keyring debian-archive-keyring apt-transport-https
```

```bash
add-apt-repository -y ppa:deadsnakes/ppa && apt update && apt install -y python3.13 python3.13-venv python3.13-dev
```

```bash
apt install -y caddy || (curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg && curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list && apt update && apt install -y caddy)
```

Crea la carpeta de la web y dásela al usuario del Laboratorio:

```bash
mkdir -p /var/www/laboratorio && chown laboratorio:laboratorio /var/www/laboratorio
```

### 5. Conectar el servidor con GitHub

El servidor necesita leer el repositorio y subir lo que hace (previas, crónicas, memoria). Se hace con una «clave de
despliegue», que solo sirve para este repositorio.

1. Pasa al usuario del Laboratorio y crea la clave:

```bash
su - laboratorio
```

```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519 -C "servidor-laboratorio"
```

```bash
cat ~/.ssh/id_ed25519.pub
```

2. Sale una línea que empieza por `ssh-ed25519`. Es la parte **pública**: esa sí se puede mandar. Pásasela a Albert.
3. **Albert**: en GitHub, repositorio `laliga-predictor` → Settings → Deploy keys → Add deploy key. Título
   «Servidor», pega la línea y marca **Allow write access**. Guardar.
4. De vuelta en el servidor (sigue como `laboratorio`), descarga el proyecto:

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

Cierra la sesión del usuario (`exit`), vuelve a entrar (`su - laboratorio`) y arranca Claude Code una vez para
entrar con la cuenta:

```bash
cd ~/laliga-predictor && claude
```

- **Con una cuenta de Claude**: elige entrar con la cuenta. Sale un enlace: ábrelo en el navegador del ordenador, entra
  y pega en la terminal el código que te da. Escribe `/exit` para salir.
- **Con una clave de la API de Anthropic**: no hace falta entrar; la clave va en el fichero del paso 8 como
  `ANTHROPIC_API_KEY`.

La primera vez pregunta si te fías de la carpeta del proyecto: sí.

### 8. Escribir las claves en el servidor

Se guardan en un fichero que solo puede leer el usuario del Laboratorio:

```bash
nano ~/.claves_laboratorio
```

Se abre un editor. Escribe una línea por clave, con tus claves en lugar de los puntos (las que no tengas, déjalas
fuera):

```
YOUTUBE_API_KEY=...
THE_ODDS_API_KEY=...
APIFOOTBALL_KEY=...
LAB_TITULAR=...
LAB_NIF=...
LAB_DOMICILIO=...
LAB_CONTACTO=...
LAB_REGISTRO=...
```

Guarda con `Ctrl+O` e Intro, y sal con `Ctrl+X`. Después:

```bash
chmod 600 ~/.claves_laboratorio
```

### 9. Primera puesta en marcha

**Pendiente**: este paso lo deja listo Albert con Claude antes de la instalación (script
`scripts/servidor/arrancar.sh`). Rehace las bases de datos a partir de la memoria del repositorio, baja los partidos,
monta las cinco páginas y las copia a `/var/www/laboratorio`. Tarda bastante la primera vez (puede ser más de una
hora); se deja corriendo.

### 10. Poner la web en el dominio

1. En el panel del dominio, crea un registro **A** que apunte el dominio (y otro para `www`) a la IP del servidor. Puede
   tardar desde minutos hasta unas horas en funcionar.
2. Vuelve a root (`exit`) y escribe la configuración del servidor web, cambiando `ellaboratorio.es` por el dominio:

```bash
printf 'ellaboratorio.es, www.ellaboratorio.es {\n  root * /var/www/laboratorio\n  file_server\n  encode gzip\n}\n' > /etc/caddy/Caddyfile && systemctl reload caddy
```

Caddy pone solo el candado (HTTPS). Al abrir el dominio en el navegador ya sale la Portada.

### 11. Encender las tareas automáticas

**Pendiente**: también lo deja listo Albert con Claude (script `scripts/servidor/tareas.sh`). Programa en cron las
mismas tareas que hoy se hacen desde Claude:

| Tarea | Cuándo (hora de Madrid) |
|---|---|
| Actualización (previas, recap, bajas) | Lunes y jueves, 9:42 |
| Quiniela y previas de Segunda | Viernes, 9:33 |
| Refresco | Martes a jueves 21:37; viernes a lunes 13:37, 17:37 y 21:37 |
| Post partido (crónicas) | Sábado y domingo 18:13; viernes a lunes 23:13 |
| Prepartido | 50 minutos antes de cada partido (se programa solo) |
| Sanciones del Comité y árbitros | Miércoles, 19:41 |
| Resumen semanal para Albert | Lunes, 11:47 |

### 12. Comprobar que todo va

- La web abre en el dominio con el candado.
- `crontab -l` (como `laboratorio`) enseña las tareas.
- Los informes de cada tarea se guardan en `~/laliga-predictor/registro/`.

Mientras se prueba, las páginas de claude.ai siguen funcionando. Cuando la web del servidor vaya bien, se apagan las
tareas de claude.ai para que no trabajen dos a la vez.

## Lo que hay que adaptar en el código antes (lo hace Claude)

1. **Claves**: hoy las pone el proxy de este entorno. En el servidor, el programa las tiene que leer del fichero del
   paso 8.
2. **Publicar**: hoy se publica en claude.ai. En el servidor, publicar es copiar las páginas a `/var/www/laboratorio`.
3. **Interno**: vuelve a ir aparte (`PANEL_UNICO = False`) y no sale en la web pública.
4. **Enlaces entre páginas**: de claude.ai al dominio.
5. **Cuotas de bet365 y quinielas que se apuntan en el panel**: hoy usan el almacén de claude.ai. En el servidor hace
   falta otra forma de guardarlas.
6. **Las órdenes de las tareas** (hoy en claude.ai) pasan a ficheros del repositorio que cron le da a Claude Code.
