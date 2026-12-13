# ¿Mejoran los onces probables de PitchAPI las previas? (exp_once, 13/12/2026)

**Respuesta corta.** Hacia atrás **no se puede probar en Primera**: PitchAPI no guarda el once probable de los
partidos jugados; cuando sale el oficial lo **sobrescribe**. En **Segunda sí se ha podido**, porque su «probable» no es
un pronóstico: es **el once del partido anterior** (11 de 11 en los 8 equipos mirados), y eso se reconstruye con nuestra
base. Resultado en Segunda: **no aporta** (acierta lo mismo que el once del motor: −0,04 y −0,01 titulares por partido
en 2022-24 y 2024-26, +0,08 en 2026-27; el umbral era +0,2). En Primera el probable sí es un pronóstico de verdad, pero
**solo aparece 48 horas antes** del partido, así que en las previas de lunes y jueves casi nunca está. Queda un
recolector listo (sin programar) y el diseño de la prueba hacia delante, con métrica y umbral fijados hoy.

No se ha tocado nada de `futbol/`, `data/`, `.claude/` ni los paneles. Hipótesis, métricas y umbrales escritos antes
de calcular ningún acierto: `exp_once/hipotesis.md` (16:35 UTC).

## 1. ¿Guarda PitchAPI el once probable de los partidos jugados? No

Lo comprobado hoy con 43 peticiones de sondeo (más las del recolector), en Primera y Segunda:

| Qué | Lo que da `/v1/matches/{id}/lineups` |
|---|---|
| Partido jugado (Levante–Alavés, Leganés–Ceuta, Betis–Racing, Las Palmas–Celta B…) | Solo el oficial: `confirmed: true`, `lineup_type: "standard"` |
| Partido que tenía probable esta mañana y ya se jugó (Atlético–Valencia, Deportivo–Athletic) | El oficial. El probable de las 13:03 (hora de España) ya no está |
| Faltan menos de 48 h (Real Madrid–Osasuna, Espanyol–Celta, Córdoba–Castellón, Eldense–Andorra…) | Probable: `confirmed: false`, 11 titulares, banquillo, sistema y entrenador |
| Faltan 140-167 h (todos los del 19 y 20/12) | Vacío: `confirmed: false`, `lineup_type: null`, 0 titulares |
| Rutas alternativas: `?type=predicted`, `?confirmed=false` | Lo mismo que sin parámetro (el oficial) |
| `/lineups/predicted`, `/predicted-lineups`, `/lineups/history` | 404 |

Su registro de cambios (31/08/2026) lo dice tal cual: el `confirmed` «pasa a true cuando se publica el once confirmado
cerca del inicio, **y se queda como el once real una vez jugado**». Su documento OpenAPI no tiene ningún parámetro ni
ruta de históricos para los onces, y las descargas masivas son de pago. **No hay probables antiguos que bajar.**

Dos cosas más que cambian el planteamiento:

- **Qué es el probable en cada liga.**
  - Primera: `lineup_type: "predicted"`, un pronóstico de verdad. Frente al once del partido anterior coincide en 6-10 de
    11 en los 6 equipos mirados (Real Sociedad, Getafe, Real Madrid, Osasuna, Espanyol y Celta).
  - Segunda: `lineup_type: "lastStarting11"`, **el once del partido anterior, sin más**: 11 de 11 en los 8 equipos
    mirados (Córdoba, Castellón, Mallorca, Burgos, Valladolid, Tenerife, Eldense y Andorra).
- **Cuándo aparece: 48 horas antes.** Las previas se hacen el jueves por la mañana (≈ 10:00 UTC) para el fin de semana y
  el lunes para lo que viene después. Un partido del sábado a las 14:00 de España (13:00 UTC) está a ~51 h del jueves a las 10:00 UTC: **sin
  probable**. En la práctica, en la previa del jueves solo lo tendrían los partidos del viernes, y en la del lunes, los
  del lunes por la noche y algún martes. Para usarlo de verdad haría falta un recálculo de víspera (como el de los
  viernes en Segunda), no las previas de lunes y jueves tal como están.

## 2. Lo que sí se pudo probar hacia atrás: Segunda (el «probable» = el once anterior)

**Hipótesis (fijada antes).** El probable de PitchAPI en Segunda, que es el once del partido de liga anterior, acierta
más titulares que el once probable del motor (`Analyzer.once_probable`). Métrica: titulares acertados de 11 por equipo y
partido (diferencia emparejada) y portero. Umbral: +0,2 titulares o más en los dos periodos, 2026-27 no peor y portero
no peor (el mismo del manual para el once probable). Solo lo sabido antes de cada partido; base en solo lectura. El once
del motor va sin las bajas apuntadas (en la previa real las quita), así que la comparación favorece a PitchAPI.

| Liga | Periodo | Equipos-partido | Motor | Once anterior (PitchAPI en Segunda) | Diferencia | e.t. | Iguales | Portero (motor / anterior) |
|---|---|---|---|---|---|---|---|---|
| **Segunda** | 2022-24 | 1.837 | 8,33 | 8,29 | **−0,04** | 0,016 | 70 % | 90,1 % / 90,1 % |
| **Segunda** | 2024-26 | 1.842 | 8,30 | 8,29 | **−0,01** | 0,016 | 70 % | 89,5 % / 89,4 % |
| **Segunda** | 2026-27 | 381 | 8,22 | 8,30 | **+0,08** | 0,032 | 71 % | 88,7 % / 88,7 % |
| Primera (referencia) | 2022-24 | 1.509 | 8,05 | 8,00 | −0,05 | 0,019 | 69 % | 89,1 % / 89,0 % |
| Primera (referencia) | 2024-26 | 1.519 | 8,02 | 7,90 | −0,12 | 0,018 | 65 % | 90,0 % / 90,0 % |
| Primera (referencia) | 2026-27 | 313 | 7,84 | 7,73 | −0,12 | 0,043 | 66 % | 91,7 % / 91,7 % |

**No pasa.** En Segunda el once anterior y el del motor son el mismo en el 70 % de los casos (el motor ya da mucho peso
al último partido desde el 10/12) y aciertan lo mismo. La pequeña ventaja de 2026-27 (+0,08) queda muy lejos del +0,2 y
en la previa real el motor quita además las bajas conocidas. Así que **en Segunda el once de PitchAPI no trae nada que
el motor no tenga**, y no tiene sentido probar su efecto en las predicciones. (En Primera el once anterior es peor que el
del motor; allí PitchAPI no da el once anterior sino un pronóstico, que es lo que queda por medir hacia delante.)

## 3. Esta jornada: probable de PitchAPI frente al oficial, y el once del motor en la previa

Titulares acertados de 11 frente al once oficial. «Motor» es el once de la previa (dossier del jueves en Primera,
commit da9388c; del viernes en Segunda, 6aaab0c), cruzado por nombre. «PitchAPI» es su último probable antes del
oficial (en Primera, de 0,4 a 3 horas antes; en Segunda es el once del partido anterior). Partidos con los dos datos a
las 17:40 UTC; el Real Madrid–Osasuna, el Valladolid–Tenerife (esta noche) y los del lunes no llegaban a tiempo.

| Liga | Equipo | Motor (previa) | PitchAPI | Diferencia |
|---|---|---|---|---|
| Primera | Atlético | 8 | 9 | +1 |
| Primera | Valencia | 9 | 9 | 0 |
| Primera | Deportivo | 10 | 11 | +1 |
| Primera | Athletic | 9 | 8 | −1 |
| Primera | Real Sociedad | 7 | 7 | 0 |
| Primera | Getafe | 9 | 9 | 0 |
| **Primera, media** | 6 equipos | **8,67** | **8,83** | **+0,17** |
| Segunda | Eibar | 8 | 7 | −1 |
| Segunda | Sporting | 9 | 8 | −1 |
| Segunda | Granada | 7 | 4 | −3 |
| Segunda | Girona | 11 | 10 | −1 |
| Segunda | Córdoba | 10 | 11 | +1 |
| Segunda | Castellón | 9 | 7 | −2 |
| Segunda | Mallorca | 8 | 7 | −1 |
| Segunda | Burgos | 9 | 9 | 0 |
| **Segunda, media** | 8 equipos | **8,88** | **7,88** | **−1,00** |

El portero lo aciertan los dos en los 14. Con seis equipos de Primera no se puede concluir nada (+0,17, con la
diferencia variando 0,75 titulares de un equipo a otro); solo sirve para ver que el sistema funciona. En Segunda, en
cambio, el once del motor de la previa (que ya quita las bajas apuntadas) gana claramente al once anterior en esta
jornada, en la línea de la prueba hacia atrás.

Otras cosas vistas hoy:
- El probable de PitchAPI **casi no cambia** en sus últimas horas: en los 7 partidos seguidos cada 15 minutos fue el
  mismo once en todas las descargas. Del Real Madrid–Osasuna sí cambió un jugador entre las 12:03 y las 17:36 UTC.
- El oficial llegó a `/lineups` **entre 25 y 40 minutos antes** en el Real Sociedad–Getafe (51 en el Atlético–Valencia),
  y esta vez también en Segunda antes del inicio (Córdoba–Castellón y Mallorca–Burgos, entre 25 y 10 minutos antes).
- Los nombres no siempre cuadran entre ESPN y PitchAPI («Ander Madariaga»/«Mada», «Diego Hernández Barriuso»/«Barri»,
  «Ignacio Martín»/«Nacho Martín», «Elgezabel»/«Elgezabal»): el cruce por nombre necesita una lista de alias revisada.
- El recolector sigue corriendo en segundo plano hasta las 21:15 UTC: con `python3 -I scripts/compara_jornada.py
  <scratchpad> <scratchpad>/exp_once/dossiers_jueves` se añaden el Real Madrid–Osasuna y el Valladolid–Tenerife.

## 4. El recolector (listo, sin programar ni conectar)

`exp_once/scripts/recolector.py` — `python3 -I recolector.py [--dias 7]`

- En cada pasada pide los calendarios de Primera y Segunda (2 peticiones) y el `/lineups` de cada partido que empieza en
  los próximos 7 días, y lo guarda con la hora de descarga y las horas que faltan:
  `datos/recolector/AAAA-MM-DD/<partido>_<HHMMSS>Z.json`.
- De los partidos empezados en los últimos 3 días guarda una vez el once oficial (`datos/recolector/oficial/`); en
  Segunda lo reintenta en la siguiente pasada si `/lineups` aún no lo tiene (tarda hasta 10 minutos después del inicio).
- Una fila por descarga en `datos/recolector/indice.csv`.
- Va a una petición por segundo, para si recibe 401/403 y espera si recibe 429. Una pasada son unas 40 peticiones
  (≈ 1 minuto); el plan gratis deja 15.000 al día.
- `scripts/evalua_recolector.py` resume lo recogido: aciertos de 11 del primer y del último probable frente al
  oficial, portero y antelación.
- Cada cuánto: **una vez al día** basta para tener un probable de entre 48 y 24 h antes de cada partido. Para tener
  también el último antes del oficial, **cuatro al día** (cada 6 h, unas 160 peticiones diarias). Hoy ha corrido en
  segundo plano cada 15 minutos hasta las 21:15 UTC solo para esta prueba (`scripts/bucle_hoy.sh`); no queda nada
  programado.
- Es más útil en Primera; en Segunda guarda lo mismo que ya sabemos (el once anterior), así que se podría quitar.

## 5. Diseño de la prueba hacia delante (Primera; fijado hoy, antes de tener datos)

**Fase 1 — el once.** ¿Acierta el `predicted` de PitchAPI más titulares que el once del motor que entra en la previa?

- Comparación principal: el último probable de PitchAPI descargado al menos 2 h antes del inicio frente al once del
  dossier de la previa. Secundaria: el primer probable (≈ 48-24 h antes) frente al mismo dossier.
- El once del motor se saca del dossier **del commit de la previa** (`git show <commit>:data/dossiers/…json`, clave
  `once`), porque el prepartido sobrescribe el dossier con el oficial. El oficial, de PitchAPI. Nombres cruzados con
  `compara_jornada.py` (tiene una lista de alias, por ejemplo «Ander Madariaga» = «Mada»).
- Métrica: titulares acertados de 11 por equipo y partido (emparejado) y portero.
- **Umbral:** +0,3 titulares por equipo-partido o más, por encima de dos errores típicos, y el portero no peor.
- **Cuántas jornadas:** 6 jornadas completas de Primera (≈ 120 equipos-partido). Si la diferencia emparejada varía en torno a 1-1,2 titulares de un equipo a
  otro (0,75 en Primera y 1,2 en Segunda en esta jornada), el error típico queda en ≈ 0,1 y un +0,3 se distingue. Si queda a medias (entre +0,1 y +0,3, o por debajo de dos errores típicos) se amplía una sola vez hasta
  10 jornadas y se decide con eso. Con el parón de Navidad, 6 jornadas son hasta finales de enero.

**Fase 2 — las predicciones** (solo si pasa la fase 1). Previa con el once de PitchAPI en lugar del probable del motor,
y con las bajas deducidas de él (titulares habituales, ≥ 60 % de los 10 últimos, que no estén ni en el once ni en el
banquillo previstos; los del banquillo no cuentan, como ya se probó con el oficial), frente a la previa sin él.

- Métricas del protocolo: log-loss del 1X2 y del más/menos 2,5; error cuadrático y log-verosimilitud de la binomial
  negativa de los tiros (recuento oficial); log-loss de los mercados de jugador (gol, tiro a puerta, tarjeta).
- Umbral: 1X2 −0,1 % o mejor y más/menos no peor, mercados de jugador −0,5 % o mejor y tiros no peores, en las dos
  mitades de la recogida. Si en una mitad empeora, no se adopta.
- Aviso honesto: en el 1X2 no se espera casi nada (las cuotas ya saben quién juega, y el ajuste por el once confirmado
  solo mejoró un 1 %); con 6-10 jornadas solo se podrá ver algo en los mercados de jugador, que es donde importa quién
  sale de titular. Para la fase 2 hay que correr el motor dos veces en cada recálculo (con y sin el once de PitchAPI),
  y eso sí es conectarlo al proyecto: lo decide el usuario.

## 6. Fila propuesta para la sección 6 del manual

| Idea | Resultado | Se usa |
|---|---|---|
| Onces probables de PitchAPI en las previas (exp_once, 13/12/2026). PitchAPI no guarda los probables de partidos jugados (el oficial los sobrescribe) y solo los da 48 h antes. En Segunda su probable es el once del partido anterior (11 de 11 en 8 equipos), así que se probó hacia atrás: titulares acertados de 11 frente a `once_probable` del motor, sin bajas apuntadas. Umbral fijado antes: +0,2 por equipo-partido en 2022-24 y 2024-26, 2026-27 no peor y portero no peor | Segunda: −0,04 (2022-24, 1.837 equipos-partido) y −0,01 (2024-26, 1.842); 2026-27 +0,08 (381). Iguales en el 70 % de los casos; portero igual. En Primera (referencia) el once anterior es peor que el del motor (−0,05, −0,12, −0,12). Primera no se puede probar hacia atrás: su probable sí es un pronóstico (coincide con el once anterior en 6-10 de 11) | No en Segunda. Primera, pendiente de una prueba hacia delante de 6 jornadas (umbral +0,3 titulares); recolector preparado sin programar |

## Ficheros

La hipótesis y los scripts están en `docs/experimentos/e8/` (los datos descargados se quedaron fuera del repositorio):

- `hipotesis.md` — hipótesis, métricas y umbrales, escritos antes de calcular.
- `scripts/recolector.py` (el recolector), `scripts/evalua_recolector.py` (resumen de lo recogido),
  `scripts/compara_jornada.py` (esta jornada, con el once del motor de los dossiers), `scripts/atras_ultimo_once.py`
  (la prueba hacia atrás de Segunda), `scripts/vs_previo.py` (probable frente al once anterior), `scripts/pedir.sh`,
  `scripts/resumen_lu.py`, `scripts/bucle_hoy.sh`.
- `datos/sondeo/` (las peticiones de prueba y su `_log.txt`), `datos/recolector/` (lo que ha recogido hoy).
- `tablas/atras_segunda.csv`, `tablas/atras_primera.csv`, `tablas/jornada_primera.csv` (Primera y Segunda),
  `tablas/recolector_eval.csv`.
- `dossiers_jueves/`, `dossiers_viernes_seg/` — los dossiers de la previa sacados de git (commits da9388c y 6aaab0c).
