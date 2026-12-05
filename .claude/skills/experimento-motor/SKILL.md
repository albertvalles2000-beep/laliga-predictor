---
name: experimento-motor
description: Protocolo para probar una idea que mejore el motor de lectura o el modelo (perfiles, cruces, mezclas, intervalos, recomendaciones de apuesta) antes de adoptarla. Úsala siempre que se quiera «mejorar el motor», cambiar un parámetro de futbol/lectura.py, futbol/flujo.py o futbol/picks.py, o comprobar si una variable aporta. Evita adoptar ruido y repetir lo ya descartado.
---

# Experimento del motor

Una idea solo entra en el motor si mejora **fuera de muestra**, en **los dos periodos** y, si aplica, en **las dos
ligas**. Lo que no funciona también se apunta: es igual de valioso.

## 0. De dónde salen las ideas

Del diario de aprendizaje (`docs/diario_aprendizaje.md`, sección «Para probar»): patrones de error que se repiten dos
semanas o más. Al terminar la prueba se apunta el resultado allí, además de en el manual:
`python -m futbol aprender --resultado "<clave>" adoptado|descartado "<cifras de la prueba>"`.
No se corrige a un equipo concreto con sus errores pasados: probado en las dos ligas, empeora (sección 6 del manual).
También del diario: «Por qué fallamos» (las causas `lectura` y las previsibles que se repiten pasan a «para
probar» cuando hay cuatro o más en cuatro semanas) y «Lo que dicen fuera» (si una fuente nos gana con claridad cuando
discrepamos, se estudia qué información usa que no tenemos). Las causas `marcador` y `azar` no son ideas: el motor ya
promete fallar esa parte, y la calibración global dice si lo cumple.

## 1. Antes de escribir código

1. Lee `docs/manual_analista.md`, sección 6 («Lo que ya hemos comprobado»). Si la idea ya está ahí, no se repite
   salvo que haya un motivo nuevo y concreto.
2. Escribe la hipótesis en una frase, la **métrica** y el **umbral de adopción** *antes* de mirar resultados:
   - recuentos (tiros, córners, cabeza, balón parado, contragolpe): error cuadrático medio (ECM) y log-verosimilitud de la
     binomial negativa; **no** el error absoluto medio, que premia predecir la mediana (rebajar cualquier grupo un 15 % «mejora»);
   - la verdad es siempre el recuento **oficial** del partido (`matches`: hs, as_, hc, ac), no el de la narración;
   - posesión: MAE en puntos;
   - probabilidades (1X2, más/menos, mercados): log-loss y calibración (previsto frente a real);
   - apuestas: acierto real frente a probabilidad media y rentabilidad a la cuota (real si la hay; si no, estimada);
   - lectura: nota frente a la esperada (`lectura.season_scores`, columna `p`).
   Umbral habitual: mejora en los dos periodos; si en uno empeora, no se adopta.

## 2. Datos (solo información anterior a cada partido)

| Qué | Dónde |
|---|---|
| Métricas por equipo y partido (narración jugada a jugada) | `lectura.team_match_table()` (columna `detalle`=1 si hay narración completa) |
| Perfil de un equipo antes de una fecha | `lectura.profile(T, equipo, fecha)` (o la versión rápida de `plantilla.py`) |
| Medias de la liga y factor de campo | `lectura.league_means(T, fecha)` (cachéala por fecha) |
| Lo que esperaba el modelo de mercados (backtest) | `predictions` con `kind='backtest' AND model='blend' AND market='EXP'` (hs, as, hc, ac, hposs…) |
| Probabilidades de todos los mercados (backtest) | `catalog` con `kind='backtest'` (prob, result) |
| Apuestas del backtest ya liquidadas | `picks` con `kind='backtest'` (ptype, prob, odds, result, profit) |
| Cuotas reales | `matches` (`b365_*`, `bet_*`); `picks.real_odds`, `picks.est_odds` |

Segunda: el mismo código con `LIGA=2` en el entorno (base de datos aparte; sin narración detallada desde 2024-25).

## 3. Diseño

- **Ajusta en 2022-24 y comprueba en 2024-26**; después al revés. Si hay pesos o umbrales, se eligen solo con el
  periodo de ajuste.
- Partir de `plantilla.py` (en esta carpeta): perfiles rápidos por equipo, caché de medias y comparación por periodo.
- Las pruebas largas (10-40 min), en segundo plano con `nohup ... > <scratchpad>/<nombre>.log 2>&1 &`, y mientras
  tanto se sigue con otra cosa. Nunca un `sleep` en primer plano.
- Prueba primero lo más simple (un factor de la liga antes que uno por equipo; un peso fijo antes que uno ajustado).

## 4. Decidir y contarlo

- Tabla con base, variante y diferencia en %, por periodo (y liga). Se cuenta igual si sale mal.
- Se adopta solo si cumple el umbral fijado en el paso 1. Si la ganancia es menor que un 0,5 % y complica el
  código, no compensa.

## 5. Si se adopta

1. Constante con nombre en el módulo, con un comentario que diga la prueba: periodo, métrica y cifras.
2. Si cambia lo que se evalúa, sube `LECTURA_VERSION` en `futbol/lectura.py` y recalcula la nota de las dos ligas en
   segundo plano: `python -c "from futbol import lectura as LE; LE.season_scores('<temporada>')"` (y con `LIGA=2`).
3. Nueva fila en la tabla de la sección 6 del manual (también si no se adopta).
4. Revisa el panel con la skill **revision-panel** y publica con **publicar-paneles**.
5. Commit con la lista explícita de ficheros y un mensaje que diga la cifra.

## 6. Lo que no se hace nunca

- Fijar el umbral de adopción después de ver los resultados.
- Usar información posterior al partido para predecirlo.
- Adoptar algo que mejora en un periodo y empeora en el otro, o que solo mejora el error absoluto de un recuento.
- Corregir a un equipo concreto con sus errores pasados.
- Callar una prueba que salió mal: se apunta igual en el manual y en el diario.
- Repetir una prueba de la sección 6 del manual sin un motivo nuevo.
