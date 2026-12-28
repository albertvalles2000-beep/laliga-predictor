"""El fondo de la web: «Cabecera a sangre» (B), elegido el 23/12/2026 entre Pizarra azul, Cabecera a sangre y Césped.

Arriba, el azul marino de la Portada con el campo a tiza, cortado en diagonal con el filo ámbar; debajo, un gris azulado
algo más hondo que el de antes con la cuadrícula en blanco, para que los bloques blancos se separen. Va en `html::before`
(y no en cada vista) para que no parpadee al pasar de una a otra. Lo que cae suelto sobre el azul, en blanco.
La Quiniela no lo lleva (sus colores oficiales) y la Portada tiene su propia franja (`.stage`), con el mismo corte.
"""
from urllib.parse import quote

CAMPO = ('<rect x="26" y="26" width="1548" height="1048"/><path d="M800 26V1074"/><circle cx="800" cy="550" r="150"/>'
         '<path d="M26 270H250V830H26M26 420H112V680H26M250 455a118 118 0 0 1 0 190'
         'M1574 270H1350V830H1574M1574 420H1488V680H1574M1350 455a118 118 0 0 0 0 190"/>')


def _svg(cuerpo: str, caja: str, extra: str = "") -> str:
    return "url(\"data:image/svg+xml," + quote(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{caja}"{extra}>{cuerpo}</svg>', safe=" =:/") + "\")"


TIZA = _svg(f'<g fill="none" stroke="#fff" stroke-opacity=".17" stroke-width="4" stroke-linecap="round">{CAMPO}</g>', "0 0 1600 1100")
FILO = _svg('<path d="M0 992L100 792V800L0 1000Z" fill="#f0b23e"/>', "0 0 100 1000", ' preserveAspectRatio="none"')

CSS_FONDO = """
/* ---- fondo «Cabecera a sangre» (23/12/2026, futbol/fondo.py) ---- */
:root { --fondo: #d3dde7; --corte: 700px; --muted: #505c69; }
html { background: var(--fondo) linear-gradient(rgba(255,255,255,.55) 1px, transparent 1px) 0 0 / 44px 44px;
  background-image: linear-gradient(rgba(255,255,255,.55) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.55) 1px, transparent 1px); }
body { background: none; }
html::before { content: ""; position: absolute; inset: 0 0 auto; height: var(--corte); z-index: -1; pointer-events: none;
  background: FILO 0 0 / 100% 100% no-repeat, TIZA center -240px / 100% auto no-repeat, #12263a; clip-path: polygon(0 0, 100% 0, 100% 80%, 0 100%); }
@media (max-width: 760px) { :root { --corte: 620px; } html::before { background-size: 100% 100%, auto 900px, auto; background-position: 0 0, center -120px, 0 0; } }
@supports not selector(:has(a)) { :root { --corte: 280px; } }   /* sin :has no se sabe qué vista hay: franja corta y nada suelto encima */
#contenido { min-height: calc(var(--corte) + 130px); }   /* en una ficha muy corta, el pie va abajo del todo y no cae sobre el azul */
#contenido > footer.sitef { align-self: end; }
.lgx-18 { color: #a90c24 !important; border-color: currentColor !important; }   /* el rojo de antes no llegaba a 4,5:1 sobre este gris */
/* lo que va suelto (sin caja) sobre el azul: en blanco, y la franja llega hasta debajo */
.detail > .back:first-child, .detail > :first-child > .back:first-child { color: #fff !important; }
.detail > .back:first-child:hover { background: rgba(255,255,255,.14) !important; }
.detail > .back:first-child + .note { color: #dbe3ec !important; }
.detail .av-f { color: #fff !important; font-size: 15px; line-height: 1.6; margin: 14px 0 0; padding-bottom: calc(var(--corte) - 230px); }   /* «Cargando…» o «No se ha podido cargar»: en blanco sobre el azul, y el pie ya cae en lo claro (25/12/2026) */
@supports selector(:has(a)) {
  .vst ~ .ad > .sub-h h2, .vst ~ .ad > section > .sub-h h2, .vst ~ #t-acaba .sub-h h2, #como-acaba > section:first-of-type > .sub-h h2, .pz-h b { color: #fff !important; }
  .vst ~ #t-acaba > .cpl-tras, .vst ~ #t-acaba > .lead2, #como-acaba > section:first-of-type > .cpl-tras, #como-acaba > section:first-of-type > .lead2, .pz-h span { color: #dbe3ec !important; }
  /* data-v lo pone el enrutador (report.py): con html:has(…) el navegador repasaba la página entera con cada trozo que llegaba (28/12/2026) */
  @media (max-width: 1100px) { html[data-v=temporada] { --corte: 860px; } }   /* en tableta la explicación ocupa más líneas y el final caía en blanco sobre lo claro (25/12/2026) */
  @media (max-width: 760px) { html[data-v=temporada], html[data-v=apuestas] { --corte: 800px; } }
  /* Interno: sobre el azul van el título, el selector de liga, la nota (en claro) y los accesos; «Desde que publicamos» y lo
     demás caen en lo claro (25/12/2026) */
  html[data-v=interno] { --corte: 540px; }
  [data-view=interno] > .int-note { color: #dbe3ec !important; }
  @media (max-width: 760px) { html[data-v=interno] { --corte: 670px; } }
}
""".replace("FILO", FILO).replace("TIZA", TIZA)
