"""Pruebas de la sincronía: `python3 .claude/hooks/prueba_sincronia.py` (tiene que decir «0 fallos»).

Con una página mínima en memoria: tal cual no hay diferencias; al cambiar a propósito un marcador, una hora o una
cuota en un solo sitio, sale exactamente esa. No lee la base ni las páginas compiladas."""
import os
import re
import sys
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from futbol import diferido as DF, sincronia as S  # noqa: E402

A, B = "p-prueba-uno-dos", "p-prueba-tres-cuatro"
PAGINA = f"""<html><body><section id="jornadas">
<a class="fx" href="#{A}"><span class="tm">16:15</span></a>
<a class="fx done" href="#{B}-final"><span class="mid"><span class="sc">2<i>-</i>1</span></span></a></section>
<template data-sec="{A}"><section class="detail" id="{A}" hidden>
<header class="fh"><div class="fh-c"><small>Domingo 3 de enero</small><strong>16:15</strong></div></header>
<div class="rc-pn"><div class="rc-card"><div class="rc-r p"><b><span>Más de 2,5 goles</span></b><span class="rc-cu">Cuota<b>1,63</b></span></div>
<div class="rc-r a"><b><span>Ambos marcan: Sí</b></span><span class="rc-cu">Cuota<b>2,11</b></span></div></div></div>
</section></template>
<template data-sec="{B}-final"><section class="detail" id="{B}-final" hidden>
<header class="fh"><div class="hsc">2<i>-</i>1</div></header></section></template></body></html>"""


def datos():
    r = NS(home="Uno", away="Dos", matchday=18, match_id="x")
    s = NS(home="Tres", away="Cuatro", matchday=17, match_id="y")
    base = {("1", A, "día"): "3/1", ("1", A, "hora"): "16:15", ("1", A, "recomendada"): "Más de 2,5 goles",
            ("1", A, "cuota recomendada"): "1,63", ("1", B, "marcador"): "2-1"}
    return NS(partido={A: ("1", r), B: ("1", s)}, prox={"1": {A}}, jug={"1": {B}}, base=base, siguiente={},
              nombres_eq={}, bajas={}, bajas_fecha={}, jornada_f={}, tslug=str)


def difs(pagina):
    avisos = []
    o = S.recoge({"panel.html": pagina}, avisos=avisos, datos=datos())
    assert not avisos, avisos
    return [(dato, texto) for _, dato, texto in S.cruza(o)]


def cambia(antes, despues):
    assert PAGINA.count(antes) >= 1, antes
    return PAGINA.replace(antes, despues, 1)


casos = [  # (nombre, página, datos que deben salir distintos, lo que tiene que decir el texto)
    ("sin tocar", PAGINA, [], []),
    ("marcador", cambia('<span class="sc">2<i>-</i>1', '<span class="sc">3<i>-</i>1'), ["marcador"], ["«3-1»", "«2-1»"]),
    ("hora", cambia('<span class="tm">16:15', '<span class="tm">18:30'), ["hora"], ["«18:30»", "«16:15»"]),
    ("sin hora", cambia("<strong>16:15", "<strong>VS"), ["hora"], ["«sin hora»"]),
    ("cuota", cambia("<b>1,63", "<b>1,71"), ["cuota recomendada"], ["«1,71»", "«1,63»"]),
]
# el formato que se publica (futbol/diferido.py): la ficha, como texto al final; la jornada oculta, como texto en su caja
PLANA = re.sub(r"</?template[^>]*>", "", PAGINA).replace(f'<a class="fx done" href="#{B}-final">',
    f'<div class="jd" data-jd="17" hidden><a class="fx done" href="#{B}-final">').replace("</span></span></a></section>", "</span></span></a></div></section>")


def publicada(antes="", despues=""):
    assert not antes or PLANA.count(antes) >= 1, antes
    h = DF.diferir(PLANA.replace(antes, despues, 1) if antes else PLANA)
    assert h.count('<script type="text/x-sec" data-sec=') == 2 and h.count('<script type="text/x-sec">') == 1, "la prueba no está en el formato nuevo"
    return h


casos += [
    ("formato nuevo, sin tocar", publicada(), [], []),
    ("formato nuevo, dentro de una ficha", publicada('class="hsc">2', 'class="hsc">4'), ["marcador"], ["«4-1»"]),
    ("formato nuevo, dentro de una jornada oculta", publicada('<span class="sc">2<i>-</i>1', '<span class="sc">3<i>-</i>1'), ["marcador"], ["«3-1»", "«2-1»"]),
]
fallos = 0
for nombre, pagina, datos_mal, trozos in casos:
    d = difs(pagina)
    bien = [x for x, _ in d] == datos_mal and all(any(t in texto for _, texto in d) for t in trozos)
    fallos += not bien
    print(("bien " if bien else "MAL  ") + nombre + ("" if bien else f": {d}"))
print(f"{fallos} fallos")
sys.exit(1 if fallos else 0)
