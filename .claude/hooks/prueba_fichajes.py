#!/usr/bin/env python3
"""Pruebas de «Fichajes» (22/12/2026): regla de fuentes, ventana del mercado, `se_fue` y el detector. Tarda segundos y no
toca `data/`: trabaja sobre un fichero temporal.

    python3 .claude/hooks/prueba_fichajes.py
"""
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from futbol import detector_fichajes as D   # noqa: E402
from futbol import fichajes as F            # noqa: E402

fallos = []


def comprueba(que: str, cond: bool) -> None:
    if not cond:
        fallos.append(que)


def falla(**kw) -> bool:
    try:
        F.add(**kw)
    except ValueError:
        return True
    return False


with tempfile.TemporaryDirectory() as tmp:
    F.PATH, F.HIST = Path(tmp) / "fichajes.json", Path(tmp) / "fichajes_hist.jsonl"
    oficial = "https://www.malagacf.com/noticias/prueba"
    prensa = ["https://www.marca.com/a", "https://www.diariosur.es/b", "https://as.com/c"]
    base = dict(jugador="Sergio Akieme", de="Reims", a="Málaga CF", tipo="cesion", pos="DEF", fecha="2026-12-21",
                hasta="final de temporada", opcion="si")

    # regla de fuentes
    comprueba("sin fuente no se apunta", falla(**base, fuentes_=[]))
    comprueba("dos medios no bastan", falla(**base, fuentes_=prensa[:2]))
    comprueba("dos del mismo grupo cuentan como uno",
              falla(**base, fuentes_=["https://www.marca.com/a", "https://www.elmundo.es/b", "https://as.com/c"]))
    comprueba("precio solo con fuente oficial", falla(**base, fuentes_=prensa, precio="3 millones"))
    comprueba("no se escribe nada al fallar", not F.PATH.exists())
    x = F.add(**base, fuentes_=prensa)
    comprueba("tres medios bastan", x["a"] == "Málaga" and x["de"] == "Reims")
    comprueba("se apunta el id de la base", x.get("pid") == "231918")
    F.add(**base, fuentes_=[oficial])
    comprueba("repetirlo no lo duplica", len(F.load()) == 1)
    comprueba("condiciones", F.condiciones(F.load()[0]) == "Cedido hasta final de temporada, con opción de compra")
    comprueba("el nombre acortado es el mismo", F._mismo("Dani Lorenzo", "Daniel Lorenzo"))
    comprueba("otro nombre no", not F._mismo("Nico Williams", "Iñaki Williams") and not F._mismo("Dani Lorenzo", "Daniel Pérez"))
    comprueba("línea de la ficha", F.frase_ficha(F.load()[0]) == "Cedido al Málaga desde el 21 de diciembre")

    # ventana y frase del mercado
    comprueba("antes del primero no hay bloque", not F.ventana("2026-12-20"))
    comprueba("desde el primero", F.ventana("2026-12-21") and F.ventana("2027-01-15"))
    comprueba("hasta el 8 de febrero", F.ventana("2027-02-08") and not F.ventana("2027-02-09"))
    comprueba("antes de abrir", F.frase_mercado("2026-12-22") == "El mercado abre el 2 de enero y cierra el 1 de febrero.")
    comprueba("abierto", F.frase_mercado("2027-01-23") == "El mercado está abierto: quedan nueve días.")
    comprueba("queda un día", F.frase_mercado("2027-01-31") == "El mercado está abierto: queda un día.")
    comprueba("último día", F.frase_mercado("2027-02-01") == "El mercado cierra hoy.")
    comprueba("cerrado", F.frase_mercado("2027-02-02") == "El mercado cerró el 1 de febrero.")

    # se_fue
    comprueba("el que llega no se ha ido", F.se_fue("Málaga", "2027-01-10") == set())
    comprueba("sin salidas no cambia nada", F.se_fue("Sevilla", "2027-01-10") == set())
    F.add("Sergio Akieme", de="Málaga", a="Sevilla", tipo="traspaso", pos="DEF", fecha="2027-01-12", fuentes_=[oficial])
    comprueba("el que se va", "Sergio Akieme" in F.se_fue("Málaga", "2027-01-20"))
    comprueba("antes de irse, seguía", F.se_fue("Málaga", "2027-01-11") == set())
    comprueba("en el nuevo sí está", F.se_fue("Sevilla", "2027-01-20") == set())
    comprueba("la temporada siguiente se empieza de cero", F.se_fue("Málaga", "2027-08-01") == set())
    F.add("Sergio Akieme", de="Sevilla", a="Málaga", tipo="fin_cesion", pos="DEF", fecha="2027-01-25", fuentes_=[oficial])
    comprueba("el que vuelve ya no está fuera", F.se_fue("Málaga", "2027-01-30") == set())
    comprueba("el más reciente primero", [f["fecha"] for f in F.de_equipo("Málaga", "2027-01-30")]
              == ["2027-01-25", "2027-01-12", "2026-12-21"])
    comprueba("quitar", F.quitar("Sergio Akieme", "prueba") == 3 and not F.load())
    comprueba("historial", F.HIST.read_text(encoding="utf-8").count('"evento": "fin"') == 3)

# detector: seis titulares que dan el movimiento por hecho y seis que no
BUENOS = ["Akieme, nuevo jugador del Málaga",
          "El Málaga CF ficha a Sergio Akieme hasta final de temporada",
          "Akieme llega cedido al Málaga CF",
          "El Sevilla anuncia el fichaje de Kaio César",
          "Pedro Ruiz rescinde su contrato con el Elche",
          "Oficial: el traspaso de Juan Pérez al Valencia"]
MALOS = ["Akieme, cerca de ser el primer fichaje invernal del Málaga",
         "El Málaga negocia la cesión de Sergio Akieme",
         "El Sevilla mueve ficha por Kaio César",
         "Pedro Ruiz renueva y firma hasta 2029",
         "Coudet, nuevo entrenador del Elche, firma hasta 2028",
         "El Barça femenino ficha a Laura García"]
for t in BUENOS:
    comprueba(f"detector, bueno: {t}", D.hecho(t))
for t in MALOS:
    comprueba(f"detector, malo: {t}", not D.hecho(t))

nots = [{"date": "2026-12-21T12:00", "team": "Málaga", "title": t, "summary": "", "source": s, "link": u} for t, s, u in (
    ("Akieme llega cedido al Málaga CF", "Marca", "https://www.marca.com/x"),
    ("Akieme, nuevo jugador del Málaga", "Diario Sur", "https://www.diariosur.es/x"),
    ("El Málaga CF ficha a Sergio Akieme", "AS", "https://as.com/x"))]
r = D.detecta(30, ahora=__import__("pandas").Timestamp("2026-12-22"), noticias=nots, con_apuntados=True)
comprueba("tres medios pasan", len(r) == 1 and r[0]["jugador"] == "Sergio Akieme" and r[0]["vale"])
r = D.detecta(30, ahora=__import__("pandas").Timestamp("2026-12-22"), noticias=nots[:2], con_apuntados=True)
comprueba("dos se quedan en duda", len(r) == 1 and not r[0]["vale"])

if fallos:
    print("Fallan:\n  - " + "\n  - ".join(fallos))
    sys.exit(1)
print("Fichajes: todo bien.")
