"""Claves de las API de pago o con registro, leídas de variables de entorno (modo web, 17/12/2026).

En el entorno de Claude las claves las añade el proxy de red y el código no las ve. En el servidor propio no hay proxy:
cada clave va en una variable de entorno y aquí se convierte en la cabecera que pide cada API. Si la variable no existe,
no se añade nada (y todo funciona como hasta ahora con el proxy). Las claves no se escriben en ningún fichero ni se
imprimen: solo viajan en la cabecera de la petición.

| Variable           | API                              | Cabecera / parámetro |
|--------------------|----------------------------------|----------------------|
| YOUTUBE_API_KEY    | www.googleapis.com (YouTube)     | X-Goog-Api-Key       |
| APIFOOTBALL_KEY    | v3.football.api-sports.io        | x-apisports-key      |
| PITCHAPI_KEY       | api.pitchapi.dev                 | X-API-KEY            |
| THE_ODDS_API_KEY   | api.the-odds-api.com             | parámetro apiKey (hoy no la usa ningún código) |
"""
from __future__ import annotations

import os

CABECERAS = {
    "www.googleapis.com": ("YOUTUBE_API_KEY", "X-Goog-Api-Key"),
    "v3.football.api-sports.io": ("APIFOOTBALL_KEY", "x-apisports-key"),
    "api.pitchapi.dev": ("PITCHAPI_KEY", "X-API-KEY"),
}


def cabecera(host: str) -> dict:
    """{cabecera: clave} para ese servidor si su variable de entorno tiene valor; si no, {}."""
    var, nombre = CABECERAS.get(host, (None, None))
    v = (os.environ.get(var) or "").strip() if var else ""
    return {nombre: v} if v else {}


def odds_api_params() -> dict:
    """The Odds API pide la clave como parámetro de la consulta (apiKey), no en una cabecera."""
    v = (os.environ.get("THE_ODDS_API_KEY") or "").strip()
    return {"apiKey": v} if v else {}
