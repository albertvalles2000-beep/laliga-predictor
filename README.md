# Al Segundo Palo

Cada partido de LaLiga, explicado antes de que empiece y contado cuando acaba. Web de análisis de fútbol de Primera,
Segunda, Liga F y la Quiniela (alsegundopalo.com). Por dentro, el proyecto se llama «el Laboratorio».

Solo para mayores de 18 años. Juega con responsabilidad: [juegoseguro.es](https://www.juegoseguro.es).

## Qué hace

- **Previas** de cada partido de Primera y Segunda: cómo se va a jugar, dónde se decide, qué puede pasar y las
  probabilidades del 1 X 2 y del resto de mercados. Se sellan antes del inicio y no se tocan después.
- **Prepartido automático** 50 minutos antes de cada partido, con el once oficial.
- **Crónicas** de los partidos jugados, comparando lo que esperábamos con lo que pasó.
- **Fichas** de partido, equipo, jugador, entrenador y árbitro, con estadísticas, mapas de tiros y vídeos oficiales.
- **Paneles** estáticos en HTML: Portada, Primera, Segunda, Liga F y Quiniela.
- Un motor que **aprende de sus errores**: cada fallo se clasifica por su causa y las ideas para mejorar se prueban fuera
  de muestra antes de adoptarlas.

## Dónde está cada cosa

```
futbol/              el programa (Python): datos, modelo, lectura del juego, previas, crónicas y paneles
  cli.py             la línea de comandos (python -m futbol …)
  report.py          paneles de Primera y Segunda
  portada.py         Portada
  report_quiniela.py Quiniela
  ligaf.py           Liga F
  tema.py            aspecto común («Pizarra») y la marca
data/                datos que se guardan en el repositorio: previas selladas, crónicas, revisiones, fotos y la base
                     de datos exportada (data/store); Segunda va aparte en data/segunda/
docs/
  manual_analista.md el método y todas las pruebas del motor (sección 6)
  diario_aprendizaje.md
  servidor.md        cómo montar la web en un servidor propio
  instalar_con_claude.md
  experimentos/      pruebas del motor (la E8 sigue en marcha hasta febrero de 2027)
  fuentes/           informes de fuentes de datos
scripts/servidor/    tareas programadas y arranque en el servidor
.claude/skills/      las reglas de trabajo (previas, crónicas, revisión, publicación…)
CLAUDE.md            decisiones del proyecto y cómo quiere trabajar el equipo
```

## Uso

```bash
pip install -r requirements.txt
python -m futbol refrescar          # datos al día, paneles y comprobaciones
python -m futbol report --rapido    # panel de Primera (reports/panel.html)
python -m futbol --liga 2 report --rapido
python -m futbol portada
python -m futbol comprobar          # que lo publicado está al día y cuadra
python -m futbol verificar          # que ninguna previa sellada se ha modificado
```

`python -m futbol --help` lista todos los comandos. Para montar la web en un servidor, `docs/servidor.md`.

## Fuentes de datos

Resultados, estadísticas y cuotas históricas de football-data.co.uk; calendario de openfootball; narración jugada a
jugada, onces y estadísticas de ESPN; designaciones arbitrales del CTA (RFEF); actas del Comité de Competición;
resúmenes en vídeo de los canales oficiales; fotos libres de Wikimedia Commons con su autoría.
