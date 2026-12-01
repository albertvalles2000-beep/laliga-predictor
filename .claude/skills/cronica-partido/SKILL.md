---
name: cronica-partido
description: Cómo escribir la crónica de un partido de LaLiga ya jugado (Primera o Segunda) comparando la lectura previa con lo que pasó, y cómo puntuarla. Úsala en el post partido, en la actualización (crónicas que falten) y siempre que haya que escribir o rehacer una crónica (`python -m futbol cronica`).
---

# Crónica del partido

Se puntúa **la lectura** (cómo esperábamos que se jugara), no solo el resultado. Un 1-0 «acertado» con un partido
que no se pareció a lo previsto no valida nada; un gol de rebote no invalida una buena lectura.

## 1. Material

- `python -m futbol [--liga 2] pendientes --dias 4` lista los partidos sin crónica.
- `python -m futbol [--liga 2] lectura <id>`: la lectura previa frente a lo que pasó, punto por punto, con cuántos
  se cumplieron y cuántos se esperaban (cada punto tiene su probabilidad).
- La estadística y la cronología (goles, tarjetas, cambios) del resumen de ESPN que deja la ingesta. Si parece de
  mitad de partido, borra `data/raw/espn/sum_<evento>.json`, `data/raw/espn_full/sb_<AAAAMMDD>.json` y
  `data/raw/espn_pbp/<evento>.json` y vuelve a ingerir.
- La previa y sus tesis (`python -m futbol [--liga 2] autopsia` dice cuáles se cumplieron).

## 2. Formato

JSON: `{"cronica": "<markdown>", "veredicto": "acertada|parcial|errada", "acertamos": [...], "fallamos": [...]}`

La crónica tiene tres párrafos que empiezan exactamente así (el panel los separa por la etiqueta):

```
**Previsión:** …
**Resultado:** …
**Comparación:** …
```

- **Previsión**: lo que esperábamos, en una o dos frases (favorito con su porcentaje, tipo de partido).
- **Resultado**: el marcador y lo que pasó, con los hechos que cambian el partido (goles con minuto, expulsiones,
  penaltis) y la estadística principal. Las **dos primeras frases** salen en «Cómo fue» del panel: lo esencial va
  ahí.
- **Comparación**: qué se cumplió de la lectura y qué no (posesión, volumen, de dónde salieron las ocasiones, balón
  parado, contragolpe, comportamiento con el marcador), y por qué. Las dos primeras frases también salen en el
  panel. Si algo falló por un hecho concreto (gol en el minuto 3, roja, lesión), se dice; si fue azar normal,
  también.
- En Segunda, además, el signo de la quiniela y por qué salió o no.

**Veredicto** (sobre la lectura): `acertada` si se cumplió lo esencial de cómo se jugó; `parcial` si una parte
importante sí y otra no; `errada` si el partido no se pareció al previsto.

## 3. Estilo

Las mismas reglas que la previa (skill **previa-partido**, sección 3): se cuenta el partido, no el proceso; nombres
cortos con artículo; una cifra por idea; sin autoelogios ni muletillas. Un partido aislado no demuestra nada.
Sin inventar datos: si falta algo, no se rellena.

## 4. Guardar y aprender

- `python -m futbol [--liga 2] cronica "<Local - Visitante>" <fichero.json>`.
- Lección al cuaderno solo si es útil y accionable, y si el fallo fue de razonamiento y no de azar:
  `python -m futbol [--liga 2] leccion "<lección concreta>" --partido "<Local - Visitante>"`.
