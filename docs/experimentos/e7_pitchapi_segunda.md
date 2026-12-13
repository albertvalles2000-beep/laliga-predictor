# ¿Mejora el xG de PitchAPI las predicciones de Segunda? (exp_pitch, 13/12/2026)

**Respuesta corta: no.** Corregir con el xG de PitchAPI el 1X2, el más/menos 2,5 o los tiros de Segunda no mejora lo
que ya da el motor fuera de muestra. En el 1X2 empeora (+1,4 % y +1,5 % de log-loss) y el peso cambia de signo según la
mitad de la temporada con la que se ajuste. **No se adopta.** No se ha tocado nada de `futbol/`, `data/` ni los paneles.

Hipótesis, métrica y umbral escritos antes de descargar los datos y de calcular nada:
`(scratchpad de la sesión del 13/12) exp_pitch/hipotesis.md`
(15:50 de Madrid). Lo que sigue es un resumen.

## 1. Qué se probó (fijado antes)

**Motivo para probarlo (no repite la sección 6).** La fila del manual «Corregir los goles esperados por las cuotas con
el xG cruzado de la lectura» se probó en Primera, cuando el motor ya tenía xG. En Segunda el motor no tiene ningún xG
desde 2024-25, y el mercado de Segunda podría ser menos fino. Tampoco se había probado el xG para predecir tiros.

**Perfil de xG (fijo, sin ajustar nada).** Igual que el canal de xG de la lectura: los últimos 19 partidos de cada
equipo en PitchAPI anteriores al partido, con más peso a los recientes (vida media de 10 partidos), un mínimo de 5;
xG a favor y xG concedido; cruce «lo mío × lo que concede el otro / media de la liga», acercado a la media (k = 10) y con
el factor de campo. Solo datos anteriores a cada partido.

- **H1 (principal), goles.** d = diferencia de xG cruzado entre local y visitante (en logaritmo); t = xG cruzado total.
  1X2: el local × exp(β·d), el visitante × exp(−β·d), el empate igual, normalizado. Más de 2,5: se corrige con γ·t.
  Métrica: log-loss. **Umbral:** β (o γ) positivo en los dos ajustes, log-loss −0,1 % o mejor en las dos celdas y
  2026-27 no peor.
- **H2, tiros.** La cifra de tiros del panel (lectura con el recuento oficial, mezclada con el modelo al 0,4 y con la
  fuerza de las cuotas, como hoy) mezclada con peso w con los tiros que salen del xG cruzado. Métrica: error cuadrático
  y log-verosimilitud de la binomial negativa (r = 15), con los tiros oficiales. **Umbral:** w positivo en los dos ajustes,
  error cuadrático −0,5 % o mejor y log-verosimilitud mejor en las dos celdas, y 2026-27 no peor.
- **Partición.** Solo hay dos temporadas, así que: P1 = 2025-26, jornadas 1-21; P2 = 2025-26, jornadas 22-42. Se ajusta
  en una mitad y se comprueba en la otra, y al revés (las dos «celdas»). Comprobación extra: 2026-27 hasta hoy, con el
  parámetro ajustado en toda la 2025-26.
- La verdad es siempre la de `matches` (goles y tiros oficiales). La base es el backtest del motor (`blend`).

## 2. Datos

- PitchAPI, LaLiga2: 466 partidos de 2025-26 y 191 de 2026-27 descargados (`/stats` y `/shots` de cada uno, 1.316
  peticiones, ninguna fallida). Guardado en `exp_pitch/datos/`.
- **Casan con nuestra base 653 de 657.** Los 4 que no casan son la promoción de ascenso de 2025-26 (Castellón-Almería y
  Las Palmas-Málaga, ida y vuelta), que no está en nuestra base. Al revés, a PitchAPI le falta 1 partido nuestro
  (Tenerife 2-2 Andorra, 2/11/2026, ya avisado en las pruebas de fuentes).
- Calidad: los 653 marcadores coinciden; los tiros de PitchAPI coinciden con los oficiales en 623 de 653 locales (dif.
  media 0,05 tiros). Los 653 traen xG.
- Partidos medidos (con perfil de los dos equipos, de xG y de tiros, y predicción del backtest): **543** — P1 176,
  P2 231, 2026-27 136. En P1 entran desde la 6.ª jornada (PitchAPI no tiene 2024-25 para hacer perfiles antes).

## 3. Resultados

Diferencia en % (negativa = mejora). «e.t.» = error típico de la diferencia, emparejado partido a partido.

| Prueba | Ajuste → comprobación | Parámetro | Partidos | Base | Con xG | Diferencia | e.t. |
|---|---|---|---|---|---|---|---|
| 1X2 (log-loss) | P1 → P2 | β −0,40 | 231 | 1,0065 | 1,0217 | **+1,51 %** | 0,67 % |
| 1X2 (log-loss) | P2 → P1 | β +0,40 | 176 | 1,1030 | 1,1185 | **+1,40 %** | 0,75 % |
| 1X2 (log-loss) | 2025-26 → 2026-27 | β +0,04 | 136 | 0,9862 | 0,9848 | −0,14 % | 0,09 % |
| Más/menos 2,5 (log-loss) | P1 → P2 | γ −0,04 | 231 | 0,6817 | 0,6822 | +0,07 % | 0,08 % |
| Más/menos 2,5 (log-loss) | P2 → P1 | γ +0,12 | 176 | 0,6980 | 0,6989 | +0,13 % | 0,24 % |
| Más/menos 2,5 (log-loss) | 2025-26 → 2026-27 | γ +0,08 | 136 | 0,7025 | 0,7037 | +0,17 % | 0,13 % |
| Tiros (error cuadrático) | P1 → P2 | w 0,05 | 231 | 18,93 | 18,96 | +0,17 % | 0,17 % |
| Tiros (error cuadrático) | P2 → P1 | w 0,00 | 176 | 18,70 | 18,70 | 0,00 % | — |
| Tiros (error cuadrático) | 2025-26 → 2026-27 | w 0,00 | 136 | 24,29 | 24,29 | 0,00 % | — |
| Tiros (−log-verosimilitud) | P1 → P2 | w 0,05 | 231 | 2,8767 | 2,8772 | +0,02 % | 0,02 % |
| Tiros (−log-verosimilitud) | P2 → P1 | w 0,00 | 176 | 2,8885 | 2,8885 | 0,00 % | — |

Qué se ve:

- **1X2:** el peso sale negativo con la primera vuelta y positivo con la segunda. Con signos opuestos, al pasar a la
  otra mitad empeora claramente (+1,4/+1,5 %, unas dos veces su error típico). La pequeña mejora de 2026-27 (−0,14 %)
  viene de un peso casi nulo (0,04) y no cambia nada.
- **Más/menos 2,5:** empeora o se queda igual en las tres comprobaciones.
- **Tiros:** el peso óptimo del xG es 0 o casi 0. Los tiros que salen del xG aciertan bastante peor que el panel
  (error cuadrático 20,7 frente a 18,7 en P1; 22,0 frente a 18,9 en P2) y se parecen mucho a él (correlación 0,80-0,82):
  no traen nada nuevo.
- **Por qué no aporta:** el xG cruzado se parece mucho a lo que el motor ya sabe por las cuotas (correlación 0,60-0,71
  con la diferencia local-visitante del 1X2 del motor, 0,64-0,75 con el más de 2,5). Lo mismo que se vio en Primera: las
  cuotas ya saben lo que dice el volumen de ocasiones.
- **Dato extra (informativo, no decide):** con el xG sin penaltis sale lo mismo (1X2 +1,30 % y +1,07 %; más/menos
  −0,06 %, +0,07 % y +0,09 %; tiros, peso 0).

## 4. Conclusión

**No se adopta.** H1 falla el umbral en el 1X2 (el peso cambia de signo y empeora en las dos celdas) y en el más/menos
2,5 (empeora en las dos celdas y en 2026-27). H2 falla (peso 0 y ninguna mejora). No es un resultado dudoso por falta de
partidos: en el 1X2 el empeoramiento es claro, y en el resto no hay ninguna señal que esperar.

Límites honestos: solo hay temporada y media (543 partidos medidos) y en la primera vuelta los perfiles de xG son cortos
(de 5 a 19 partidos), lo que puede explicar parte del cambio de signo. Con más temporadas de PitchAPI se podría repetir,
pero lo de Primera (con cuatro temporadas) dice lo mismo, así que no es prioritario.

Lo que sí deja la prueba: los marcadores y los tiros de PitchAPI cuadran con los oficiales (653 de 653 marcadores; 95 %
de los tiros exactos), así que como **fuente de xG para contar el partido** (fichas, crónicas, «goles frente a xG»)
parece fiable. Eso es otra decisión, no de predicción.

## 5. Fila propuesta para la sección 6 del manual

| Idea | Resultado | Se usa |
|---|---|---|
| Segunda: el xG de PitchAPI para el 1X2, el más/menos 2,5 y los tiros (exp_pitch, 13/12/2026; en Segunda el motor no tiene xG desde 2024-25). xG cruzado como en la lectura (19 partidos, vida media 10, k = 10, factor de campo) con 653 de 657 partidos casados (2025-26 y 2026-27). 1X2: local × exp(β·d), visitante × exp(−β·d); más de 2,5: logit + γ·t; tiros: panel mezclado con w con «xG cruzado × tiros por xG». Ajuste en una vuelta de 2025-26 y prueba en la otra; 2026-27 aparte. Umbral fijado antes: parámetro positivo en los dos ajustes, log-loss −0,1 % (tiros: error cuadrático −0,5 % y log-verosimilitud mejor) en las dos celdas y 2026-27 no peor | 1X2: β −0,40 con la 1.ª vuelta y +0,40 con la 2.ª; log-loss +1,51 % y +1,40 % (2026-27 −0,14 %, β 0,04). Más/menos 2,5: +0,07 %, +0,13 %, 2026-27 +0,17 %. Tiros: w 0-0,05, error cuadrático +0,17 % y 0 %. El xG cruzado se parece mucho a lo que ya dicen las cuotas (correlación 0,6-0,75). Con xG sin penaltis, igual | No: las cuotas ya saben lo que dice el xG, como en Primera |

## Ficheros

- Hipótesis previa: `(scratchpad de la sesión del 13/12) exp_pitch/hipotesis.md`
- Scripts: `(scratchpad de la sesión del 13/12) exp_pitch/scripts/`
  (`descargar.sh`, `extraer_base.py`, `leer.py`, `prueba.py`)
- Datos descargados: `(scratchpad de la sesión del 13/12) exp_pitch/datos/`
- Tablas y salidas: `(scratchpad de la sesión del 13/12) exp_pitch/tablas/`
  (`pitch_casado.csv`, `resultado_expected_goals.csv`, `resultado_expected_goals_non_penalty.csv`), `prueba_xg.log`,
  `prueba_npxg.log`
