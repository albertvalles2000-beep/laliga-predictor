"""Dónde mirar y cuándo dar por buena una noticia (bajas y árbitros).

Regla del usuario (14/12/2026): una fuente oficial vale sola (la RFEF con sus actas y designaciones, LaLiga, la web o
las redes oficiales del club); si solo lo cuenta la prensa, hacen falta **tres medios distintos**. Con menos, el jugador
es «duda» y no se registra como baja.

Las fuentes oficiales salen de aquí; los periódicos que se leen solos para cada equipo están en `news.LOCAL`.
"""
from __future__ import annotations

from urllib.parse import urlparse

MIN_PRENSA = 3

# Dominios oficiales: la federación, la liga y las webs de los clubes de Primera y Segunda (y sus filiales).
OFICIALES = {
    "rfef.es", "laliga.com", "lfp.es",
    "realmadrid.com", "fcbarcelona.es", "fcbarcelona.com", "atleticodemadrid.com", "sevillafc.es", "realbetisbalompie.es",
    "valenciacf.com", "villarrealcf.es", "athletic-club.eus", "realsociedad.eus", "rccelta.es", "rcdespanyol.com",
    "getafecf.com", "osasuna.es", "rayovallecano.es", "deportivoalaves.com", "levanteud.com", "elchecf.es", "rcdmallorca.es",
    "gironafc.cat", "malagacf.com", "realracingclub.es", "rcdeportivo.es", "udlaspalmas.es", "realvalladolid.es",
    "cdleganes.com", "realoviedo.es", "cadizcf.com", "granadacf.es", "udalmeria.com", "realsporting.com",
    "albacetebalompie.es", "adceuta.com", "adceutafc.es", "cesabadell.cat", "fcandorra.com", "cdcastellon.com",
    "cdeldense.es", "cdtenerife.es", "burgoscf.es", "cordobacf.com", "sdeibar.com",
}
# Proveedores de datos oficiales que se usan por su API (no son prensa)
PROVEEDORES = {"api-football", "api-sports.io"}


def dominio(f: str) -> str | None:
    """Dominio de una fuente (sin «www.» ni «m.»), o None si no es un enlace."""
    f = (f or "").strip()
    if not f.lower().startswith(("http://", "https://")):
        return None
    h = (urlparse(f).hostname or "").lower()
    for p in ("www.", "m.", "amp."):
        if h.startswith(p):
            h = h[len(p):]
    return h or None


def es_oficial(f: str) -> bool:
    d = dominio(f)
    if d is None:
        return (f or "").strip().lower() in PROVEEDORES
    return any(d == o or d.endswith("." + o) for o in OFICIALES)


def _medio(d: str) -> str:
    """El medio de un dominio: «sevilla.abc.es» y «abc.es» son el mismo."""
    partes = d.split(".")
    return ".".join(partes[-3:]) if len(partes) >= 3 and partes[-2] in ("com", "co", "org") else ".".join(partes[-2:])


def validar(fuentes: list[str] | None) -> tuple[bool, str]:
    """(vale, explicación). Vale con una oficial, o con tres medios de prensa distintos."""
    fs = [f.strip() for f in (fuentes or []) if f and f.strip()]
    if not fs:
        return False, "sin fuente"
    if any(es_oficial(f) for f in fs):
        return True, "fuente oficial"
    medios = {_medio(d) for d in (dominio(f) for f in fs) if d}
    if len(medios) >= MIN_PRENSA:
        return True, f"{len(medios)} medios distintos"
    sin_enlace = sum(1 for f in fs if dominio(f) is None)
    return False, (f"solo {len(medios)} medio{'s' if len(medios) != 1 else ''} de prensa"
                   + (f" (y {sin_enlace} fuente{'s' if sin_enlace != 1 else ''} sin enlace)" if sin_enlace else "")
                   + f": hacen falta {MIN_PRENSA} medios distintos o una fuente oficial (RFEF, LaLiga, el club)")


def principal(fuentes: list[str]) -> str:
    """La que se enseña: la oficial si la hay; si no, la primera."""
    fs = [f for f in fuentes if f]
    return next((f for f in fs if es_oficial(f)), fs[0] if fs else "")
