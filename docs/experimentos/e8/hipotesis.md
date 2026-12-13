# Onces probables de PitchAPI: hipótesis, métricas y umbrales (fijados antes de mirar resultados)

Escrito el 13/12/2026 a las 16:35 UTC (17:35 en España), después de sondear la API y antes de calcular ningún acierto.

## Lo que ya se sabe del sondeo (no son resultados de la prueba)

- `/v1/matches/{id}/lineups` de un partido jugado da solo el once oficial (`confirmed: true`, `lineup_type:
  "standard"`). El probable se **sobrescribe**: su propio registro de cambios dice que «pasa a true cuando se publica
  el once confirmado y se queda como el once real una vez jugado». Probé `?type=predicted`, `?confirmed=false`,
  `/lineups/predicted`, `/predicted-lineups` y `/lineups/history`: o devuelven lo mismo o 404. **No hay probables
  históricos** que descargar.
- El probable aparece solo **dentro de las 48 h** anteriores al inicio (vacío a 140 h; presente a 27 h).
- **Primera**: `lineup_type: "predicted"`, un once pronosticado de verdad (coincide con el del partido anterior en 6-10
  de 11 en los 6 equipos mirados).
- **Segunda**: `lineup_type: "lastStarting11"`, que es **exactamente el once del partido anterior** (11 de 11 en los 8
  equipos mirados). Eso sí se puede reconstruir hacia atrás con nuestra base.

## H-S (Segunda, hacia atrás, se hace ahora)

**Hipótesis.** El «probable» de PitchAPI en Segunda (el once del partido de liga anterior) acierta más titulares que
el once probable del motor (`Analyzer.once_probable`).

- **Métrica:** titulares acertados de 11 por equipo y partido (diferencia emparejada B − A) y acierto del portero.
- **Datos:** nuestra base (`player_stats`, solo lectura), recorriendo los partidos en orden y con lo sabido antes de
  cada uno. A sin bajas apuntadas (en la previa real el motor además quita las conocidas, así que A queda algo por
  debajo de su nivel real: la comparación favorece a PitchAPI).
- **Periodos:** 2022-24 y 2024-26, y 2026-27 aparte. Lo mismo en Primera solo como referencia (allí PitchAPI no da el
  once anterior).
- **Umbral (el mismo del manual para el once probable):** B − A ≥ +0,2 titulares por equipo-partido en los dos
  periodos, 2026-27 no peor y el portero no peor. Si no se cumple, el once de PitchAPI no aporta nada en Segunda y no
  tiene sentido probar su efecto en las predicciones.

## H-P (Primera, hacia delante, solo diseño)

Fase 1 — **el once.** El once `predicted` de PitchAPI acierta más titulares que el once del motor que entra en la previa.

- **Comparación principal:** el último probable de PitchAPI descargado al menos 2 h antes del inicio (antes de que salga
  el oficial) frente al once del motor guardado en el dossier de la previa (`data/dossiers/*.json`, clave `once`).
  Secundaria (más justa en el tiempo): el primer probable de PitchAPI (≈ 48-24 h antes) frente al mismo dossier.
- **Métrica:** titulares acertados de 11 por equipo y partido (emparejado) y portero.
- **Umbral:** +0,3 titulares por equipo-partido o más, con la diferencia por encima de dos errores típicos, y el
  portero no peor. Mínimo 6 jornadas completas de Primera (unos 120 equipos-partido); se mira al llegar a 6 y, si
  queda a medias (entre +0,1 y +0,3, o por debajo de dos errores típicos), se amplía una sola vez hasta 10 jornadas y
  se decide con lo que haya.

Fase 2 — **las predicciones** (solo si pasa la fase 1). Con el once de PitchAPI en lugar del probable del motor, y las
bajas deducidas de él (titulares habituales, ≥ 60 % de los 10 últimos, que no están ni en el once ni en el banquillo
previstos; los del banquillo no cuentan, como ya se probó con el oficial), frente a la previa sin él.

- **Métricas (protocolo):** log-loss del 1X2 y del más/menos 2,5; error cuadrático y log-verosimilitud de la binomial
  negativa de los tiros (recuento oficial); log-loss de los mercados de jugador (gol, tiro a puerta, tarjeta) de los
  titulares.
- **Umbral:** log-loss del 1X2 −0,1 % o mejor y del más/menos no peor, mercados de jugador −0,5 % o mejor, tiros no
  peores, en las dos mitades del periodo recogido (primeras y segundas jornadas de la recogida). Si en una mitad
  empeora, no se adopta.
