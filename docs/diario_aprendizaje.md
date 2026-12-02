# Diario de aprendizaje

Se escribe solo cada lunes (`python -m futbol aprender`) con todo lo ya comprobado: los puntos de la lectura y
las tesis de las previas, frente a lo que prometíamos. Lo leo antes de cada previa. Los porcentajes son internos.
Cómo se aprende aquí: un partido suelto enseña poco; lo que se repite en muchos partidos se prueba con la skill
experimento-motor y, si mejora fuera de muestra, entra en el motor (y en la sección 6 del manual).

**Última revisión:** 2026-12-01 · 1193 puntos de lectura y 30 tesis comprobadas.
- Lectura en Primera: se cumple un 65,5 % frente a un 66,4 % prometido (609 puntos).
- Lectura en Segunda: se cumple un 64,7 % frente a un 66,0 % prometido (584 puntos).
- Tesis de las previas: se cumplen un 77 % con una confianza media del 68 %.

## Por qué fallamos (causas apuntadas tras leer crónicas)

31 fallos explicados (31 en las últimas cuatro semanas); 10 % se podían haber visto con lo que se sabía antes del partido.

| Causa | Total | Últimas 4 semanas | ¿Previsible? |
|---|---|---|---|
| El marcador cambió el guion | 21 | 21 | no |
| Azar normal | 5 | 5 | no |
| Hecho que cambia el partido | 2 | 2 | no |
| Once distinto del habitual | 1 | 1 | sí |
| El entrenador cambió el plan | 1 | 1 | sí |
| Nuestra lectura de los datos falló | 1 | 1 | sí |

Fallos de **lectura** (lo nuestro; candidatos a probar con experimento-motor):
- 2026-11-30 Espanyol - Getafe: El Getafe cedió aún más balón del que esperábamos (30 %, por debajo de su 35 % habitual). En los choques de estilos extremos la posesión se va más lejos de lo que da el modelo.

Últimas causas apuntadas:
- 2026-11-30 Real Oviedo - Celta B · marcador: Por detrás todo el partido, el Celta B se volcó: 19 tiros.
- 2026-11-30 Real Oviedo - Celta B · marcador: Por delante desde el 21', el Oviedo solo tiró 9 veces.
- 2026-11-30 Real Oviedo - Celta B · marcador: Con ventaja desde el 21', el Oviedo cedió la iniciativa: 9 tiros contra 19.
- 2026-11-30 Real Oviedo - Celta B · marcador: El Oviedo ganaba 2-0 en el 66' y se echó atrás: el Celta B tiró 19 veces (10 a puerta) y empató con goles en el 74' y el 88'.
- 2026-11-30 Espanyol - Getafe · lectura: El Getafe cedió aún más balón del que esperábamos (30 %, por debajo de su 35 % habitual). En los choques de estilos extremos la posesión se va más lejos de lo que da el modelo.
- 2026-11-30 Espanyol - Getafe · planteamiento: El Getafe de Bordalás cedió el balón (30 %) y cerró los espacios: el Espanyol solo tiró 3 veces a puerta y Soria paró las dos más claras (Cabrera y Roberto Fernández).
- 2026-11-29 Almería - Sporting Gijón · marcador: El Almería marcó en el 29' y administró la ventaja: 9 tiros.
- 2026-11-29 Celta de Vigo - Villarreal · azar: Javi Galán recibió una falta, una menos de la línea. Sin más datos, azar.
- 2026-11-29 Deportivo - Barcelona · marcador: Tres tarjetas, una menos de la línea, en un partido que el Barça tenía encarrilado desde el 49' (1-3).
- 2026-11-29 Deportivo - Barcelona · marcador: El Barça marcó en el minuto 1 y ganaba 1-3 en el 49': con el partido decidido pronto, el Dépor solo vio una tarjeta.
- 2026-11-29 Real Sociedad - Sevilla · marcador: El Sevilla marcó en el minuto 1 y en el 36': la Real fue por detrás todo el partido y tuvo el 69 % del balón.
- 2026-11-29 Celta de Vigo - Villarreal · marcador: Con ventaja desde el minuto 2, el Villarreal se conformó con 5 tiros.

## Equipos que vigilar (suele ser ruido: no se corrige por equipo)
- Segunda · partidos del Córdoba: la lectura se cumple un 87 % (prometía 66 %, 60 puntos) · desde 2026-12-01 (1 semanas) · `equipo|Segunda|Córdoba`

## Probados y descartados
- lectura|posesion-extremos · desde 2026-12-02 (0 semanas) · Estirar la posesión en choques extremos: Primera −0,6/+0,6 %, Segunda +0,6/−0,5 % de error absoluto fuera de muestra (la real se va 1-1,6 puntos más lejos en los partidos más desequilibrados, pero es ruido frente al error típico de 6,5) · `lectura|posesion-extremos`
