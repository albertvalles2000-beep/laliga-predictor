# Instalar Al Segundo Palo en el VPS con Claude Code

Esto es para Victor. Hay dos partes: lo que haces tú antes, a mano, y el mensaje que le pegas a Claude Code en el servidor.

## Antes (tú, a mano, unos 5 minutos)

1. Entra al VPS desde tu ordenador: `ssh root@IP_DEL_VPS`.
2. Comprueba que es Ubuntu: `cat /etc/os-release` (tiene que poner Ubuntu 24.04 o 22.04).
3. Instala Claude Code como root: `curl -fsSL https://claude.ai/install.sh | bash`. Cierra la sesión y vuelve a entrar.
4. Arráncalo con `claude` y entra con tu cuenta. Este Claude solo sirve para montar el servidor; el que trabaja cada
   día se instala aparte, en el paso 7 de la guía, dentro del usuario `laboratorio`.
5. Pégale el mensaje de abajo, tal cual, cambiando `DOMINIO` por el dominio que compramos.

## El mensaje para Claude Code

```text
Vas a instalar en este VPS la web «Al Segundo Palo» (por dentro se llama «El Laboratorio»): un proyecto de análisis de
fútbol en Python que se actualiza solo con tareas programadas de Claude Code. El código está en GitHub y es público:
https://github.com/albertvalles2000-beep/laliga-predictor. El dominio es DOMINIO.

Cómo trabajar:
1. Clona el repositorio en /tmp y lee entero docs/servidor.md antes de tocar nada. Esa guía es el plan: síguela paso a
   paso y en orden (del 0 al 11). El paso 12 («El cambio») NO se hace: lo decidimos Albert y yo más adelante.
2. Antes de cada paso, dime en una frase qué vas a hacer. Si un paso necesita algo mío (una contraseña, una clave, tocar
   el DNS del dominio, añadir la clave de despliegue en GitHub), para y dímelo con instrucciones claras.
3. Claves y contraseñas: no me pidas que las pegue en el chat ni las escribas tú. Cuando toque, dime qué fichero abrir
   (~/.claves_laboratorio del usuario laboratorio, con permisos 600) y qué líneas poner, y las escribo yo con nano. No
   imprimas nunca ese fichero ni las variables de entorno.
4. No toques nada que ya haya en el VPS y no sea de este proyecto (otras webs, bases de datos, usuarios, un Nginx o un
   Apache ya instalado). Si los puertos 80 o 443 ya están ocupados, si hay otro cortafuegos o si algo no cuadra con la
   guía, para y pregúntame antes de seguir.
5. Las tareas programadas se instalan primero en modo prueba (scripts/servidor/tareas.sh --prueba): en ese modo no
   hacen commit ni push, porque las tareas de claude.ai siguen trabajando a la vez.
6. Repositorio: no hagas push a main. Si tienes que cambiar algo del código o de los scripts para que funcione, hazlo en
   una rama victor/<lo-que-sea> y abre un pull request explicando el porqué; lo aprueba Albert. Nunca subas claves ni
   ficheros de data/web/ ni registro/.
7. No uses comandos destructivos (rm -rf, reinicios del servidor, borrar usuarios o paquetes) sin preguntarme antes.
8. Prueba cada paso como dice la guía antes de pasar al siguiente. La primera puesta en marcha (paso 9) tarda: déjala
   en segundo plano con nohup, como pone la guía, y mira el registro.

Al terminar, dame un resumen con:
- cada paso de la guía: hecho, bloqueado (por qué y qué hace falta) o sin hacer;
- la dirección de la web y si se abren la Portada, Primera, Segunda, Liga F, la Quiniela y /interno/ (con contraseña);
- si el servicio laboratorio-api está activo y si las tareas de prueba quedaron en el cron;
- lo que tenga que hacer Albert (por ejemplo, añadir la clave de despliegue en GitHub o la clave de Anthropic).
```

## Lo que te va a pedir por el camino

- **La clave de despliegue (paso 5):** el servidor genera una línea que empieza por `ssh-ed25519`. Pásasela a Albert
  para que la añada en GitHub (Settings → Deploy keys, con permiso de escritura).
- **La cuenta de Claude del servidor (pasos 7 y 8):** lo recomendado es una clave de la API de console.anthropic.com
  con un límite de gasto al mes; va en `~/.claves_laboratorio` como `ANTHROPIC_API_KEY` y la escribes tú. Es la que
  usan las tareas automáticas.
- **Las demás claves (paso 8):** YouTube y PitchAPI. Las tiene Albert.
- **El dominio (paso 10):** en el panel donde se compró, un registro A que apunte a la IP del VPS (y otro para `www`).
- **La contraseña de la parte interna (paso 10):** la eliges tú y se la pasas a Albert en persona o por un canal
  privado, nunca en un chat con la IA.
