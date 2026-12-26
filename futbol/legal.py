"""Aviso legal, condiciones, privacidad, cookies y juego responsable, y la puerta de +18 (17/12/2026).

El usuario pidió «hazlo todo y deja en pendiente la persona»: los datos del titular (nombre o razón social, NIF,
domicilio, correo y registro) salen de config (variables LAB_TITULAR, LAB_NIF, LAB_DOMICILIO, LAB_CONTACTO y
LAB_REGISTRO); mientras falten, la página dice «Pendiente de completar». Los textos siguen la ley española (LSSI-CE,
RGPD y LOPDGDD, Ley del Juego) con modelos habituales: los tiene que revisar un abogado antes de abrir la web al público.

Al pie de cada página van los enlaces; cada uno abre la ventana legal en su sección. La primera visita enseña la
puerta de +18 («Tengo 18 años o más»), que se recuerda en el navegador; si el navegador no deja guardarlo, sale en
cada visita. En las capturas automáticas (navigator.webdriver) no sale.
La puerta está apagada desde el 17/12/2026 («quita lo de 18 años de momento»): PUERTA_18 = True la vuelve a poner.
"""
from __future__ import annotations

import html
import re

from . import config

REVISION = "17/12/2026"
DONDE = '''<p><b>Dónde.</b> Las páginas están alojadas en claude.ai (Anthropic), que trata los datos técnicos de acceso según su propia política de
privacidad.</p>'''
# Modo web (LAB_WEB=1): servidor propio. El registro de accesos del servidor guarda la IP y la página pedida.
DONDE_WEB = '''<p><b>Dónde.</b> Las páginas están alojadas en un servidor privado contratado por el titular. Como
cualquier web, el servidor anota durante un tiempo limitado los datos técnicos de cada visita (dirección IP, fecha y página pedida) solo
para que funcione y para su seguridad.</p>'''
PUERTA_18 = False   # 17/12/2026: el usuario pidió quitar la puerta de +18 de momento
PEND = "<em class='lgx-p'>Pendiente de completar</em>"


def _d(v: str) -> str:
    return html.escape(v) if v else PEND


def html_legal(marcas: str, anexo: str = "") -> str:
    """Enlaces al pie, ventana legal con sus seis secciones y puerta de +18. `anexo`: fuentes y créditos de esta página."""
    tit, nif = getattr(config, "TITULAR", ""), getattr(config, "NIF", "")
    dom, mail, reg = getattr(config, "DOMICILIO", ""), getattr(config, "CONTACTO", ""), getattr(config, "REGISTRO", "")
    quien = html.escape(tit) if tit else "El titular de Al Segundo Palo"
    contacto = (f"<a href='mailto:{html.escape(mail)}'>{html.escape(mail)}</a>" if mail else "el correo de contacto indicado arriba")
    a_contacto = f"a {contacto}" if mail else "al correo de contacto indicado arriba"
    secs = [
        ("lgx-aviso", "Aviso legal", f"""
<p>En cumplimiento del artículo 10 de la Ley 34/2002, de servicios de la sociedad de la información y de comercio electrónico
(LSSI-CE), estos son los datos del responsable de Al Segundo Palo:</p>
<dl class="lgx-dl"><dt>Titular</dt><dd>{_d(tit)}</dd><dt>NIF o CIF</dt><dd>{_d(nif)}</dd>
<dt>Domicilio</dt><dd>{_d(dom)}</dd><dt>Correo de contacto</dt><dd>{_d(mail)}</dd>
<dt>Datos registrales</dt><dd>{html.escape(reg) if reg else "Solo si el titular es una sociedad. " + PEND}</dd></dl>
<p>Al Segundo Palo es un proyecto independiente de análisis estadístico de fútbol. No es una casa de apuestas, no acepta apuestas ni
gestiona juego de ningún tipo. No tiene relación con LaLiga, la RFEF, Liga F, Loterías y Apuestas del Estado, ningún club ni ninguna casa de
apuestas.</p>"""),
        ("lgx-uso", "Condiciones de uso", """
<p><b>Acceso.</b> Las páginas son de consulta libre y gratuita. Al usarlas aceptas estas condiciones. El contenido sobre apuestas y quiniela
es solo para mayores de 18 años.</p>
<p><b>Qué valor tiene lo publicado.</b> Las probabilidades, cuotas estimadas y recomendaciones salen de modelos estadísticos y pueden fallar.
Son información, no un consejo personal de inversión ni de apuesta, y no garantizan ningún resultado. Cada persona decide por su cuenta y bajo
su responsabilidad. Los datos se comprueban de forma automática varias veces al día, pero puede haber errores o retrasos: en caso de duda,
vale lo que publique cada competición.</p>
<p><b>Uso correcto.</b> No está permitido copiar o extraer de forma masiva o automatizada el contenido, ni usarlo para fines comerciales sin
permiso, ni intentar alterar el funcionamiento de las páginas.</p>
<p><b>Enlaces.</b> Los enlaces a otras webs (medios, vídeos, actas) se ofrecen por comodidad. Su contenido es de sus titulares y no
respondemos de él.</p>
<p><b>Propiedad intelectual.</b> Los textos, análisis, modelos, gráficos y el diseño de estas páginas son del titular. Las marcas, escudos,
noticias, vídeos y fotos de terceros son de sus titulares y se citan solo para identificar o informar (detalle en «Créditos»).</p>
<p><b>Cambios y ley aplicable.</b> Estas condiciones pueden cambiar; vale la versión publicada en cada momento. Se rigen por la ley
española.</p>"""),
        ("lgx-priv", "Privacidad", f"""
<p><b>Responsable.</b> {quien} (datos en «Aviso legal»).</p>
<p><b>Qué datos.</b> Para leer estas páginas no hace falta registrarse ni dar ningún dato personal, y no hay analítica ni publicidad. Solo se
guardan datos si tú los aportas: en la Quiniela, los signos que marcas y la foto o el texto de una quiniela que subas. No incluyas en ellos
datos personales.</p>
<p><b>Para qué y con qué base.</b> Lo que subes se usa solo para leer y marcar tu quiniela, con tu consentimiento al subirlo (letra a del apartado 1 del artículo 6
del Reglamento General de Protección de Datos). No se usa para nada más, no se vende ni se cede, salvo obligación legal.</p>
{DONDE_WEB if config.WEB else DONDE}
<p><b>Cuánto tiempo.</b> Lo que subes se guarda hasta que pidas borrarlo o, como mucho, hasta el final de la temporada.</p>
<p><b>Tus derechos.</b> Puedes pedir acceso, rectificación, supresión, oposición, limitación y portabilidad escribiendo {a_contacto}. Si
crees que no se han respetado, puedes reclamar ante la Agencia Española de Protección de Datos
(<a href="https://www.aepd.es" target="_blank" rel="noopener">aepd.es</a>).</p>"""),
        ("lgx-cook", "Cookies", """
<p><b>No usamos cookies</b> propias ni de terceros para analítica, publicidad o perfiles.</p>
<p><b>Lo que se guarda en tu navegador</b> son solo preferencias que pides tú: el equipo que sigues, que ya confirmaste tener 18 años y alguna
pestaña o filtro elegido. Son técnicas y de personalización, están exentas de consentimiento (apartado 2 del artículo 22 de la LSSI-CE) y nunca salen de
tu navegador. Las puedes borrar desde los ajustes del navegador.</p>
<p><b>Servicios de terceros.</b> Las letras de la página se descargan de Google Fonts, que recibe tu dirección IP para servirlas. Los vídeos
y noticias no se cargan aquí: se abren en la web de cada medio o en YouTube al pulsar el enlace, con sus propias cookies.</p>"""),
        ("lgx-juego", "Juego responsable", """
<p><b>Solo mayores de 18 años.</b> Apostar y jugar a la quiniela está prohibido a menores.</p>
<p>Juega solo lo que puedas permitirte perder y no intentes recuperar lo perdido. Si el juego deja de ser un entretenimiento, en
<a href="https://www.juegoseguro.es" target="_blank" rel="noopener">juegoseguro.es</a> hay información y ayuda. Puedes prohibirte el acceso al
juego en línea inscribiéndote en el Registro General de Interdicciones de Acceso al Juego (RGIAJ), en la web de la Dirección General de
Ordenación del Juego (<a href="https://www.ordenacionjuego.es" target="_blank" rel="noopener">ordenacionjuego.es</a>).</p>
<p>Al Segundo Palo no cobra de ninguna casa de apuestas ni enlaza a ninguna.</p>"""),
        ("lgx-cred", "Créditos", f"<p>{marcas}</p>{anexo}"),
    ]
    links = "".join(f"<button type='button' class='lgx-l' data-lgx='{i}'>{t}</button>" for i, t, _ in secs)
    tabs = "".join(f"<button type='button' class='lgx-t' data-lgx='{i}'>{t}</button>" for i, t, _ in secs)
    body = "".join(f"<section id='{i}' class='lgx-s'><h3>{t}</h3>{c}</section>" for i, t, c in secs)
    out = f"""<nav class="lgx-foot" aria-label="Información legal"><span class="lgx-18" aria-label="Solo mayores de 18 años">+18</span>{links}</nav>
<div class="lgx-ov" id="lgx" hidden role="dialog" aria-modal="true" aria-labelledby="lgx-h"><div class="lgx-box">
<div class="lgx-hd"><b id="lgx-h">Información legal</b><button type="button" class="lgx-x" aria-label="Cerrar">×</button></div>
<div class="lgx-tabs">{tabs}</div><div class="lgx-sc">{body}<p class="lgx-rev">Última revisión: {REVISION}.</p></div></div></div>
<div class="lgx-gate" id="lgx-gate" hidden role="dialog" aria-modal="true" aria-labelledby="lgx-gh"><div class="lgx-gbox">
<span class="lgx-g18">+18</span><b id="lgx-gh">Al Segundo Palo</b>
<p>Aquí se habla de apuestas deportivas y de la quiniela. Es solo para mayores de 18 años.</p>
<div class="lgx-gb"><button type="button" class="lgx-ok">Tengo 18 años o más</button><button type="button" class="lgx-no">Soy menor</button></div>
<p class="lgx-gm" hidden>Esta web no es para ti. Si el juego te preocupa a ti o a alguien cercano, en <a href="https://www.juegoseguro.es" target="_blank" rel="noopener">juegoseguro.es</a> hay ayuda.</p>
<small>Al entrar aceptas las <button type="button" class="lgx-gl" data-lgx="lgx-uso">condiciones de uso</button>. No usamos cookies.</small></div></div>
{CSS}{JS}"""
    if not PUERTA_18:   # sin puerta: fuera su bloque y la frase de las cookies que la nombra
        out = re.sub(r'<div class="lgx-gate".*?</small></div></div>\n', "", out, count=1, flags=re.S)
        out = out.replace(", que ya confirmaste tener 18 años y alguna", " y alguna")
    return out


CSS = """<style>
.lgx-foot { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; margin-top: 8px; }   /* sin «·» entre enlaces: al partirse la línea la segunda empezaba por «·» (18/12/2026) */
.lgx-18 { display: inline-grid; place-items: center; height: 22px; padding: 0 6px; margin-right: 8px; border: 2px solid #c8102e; border-radius: 50px !important;
  font: 700 11px/1 var(--display, sans-serif); color: #c8102e; }
.lgx-l, .lgx-gl { background: none; border: 0; padding: 4px 8px; font: 700 12px var(--display, sans-serif); text-transform: uppercase; letter-spacing: .05em;
  color: var(--navy, #14304a); cursor: pointer; border-radius: 3px; }
.lgx-l:hover, .lgx-gl:hover { background: rgba(20,48,74,.08); }
.lgx-ov, .lgx-gate { position: fixed; inset: 0; z-index: 9000; display: grid; place-items: center; padding: max(16px, env(safe-area-inset-top, 0px)) max(16px, env(safe-area-inset-right, 0px)) 16px max(16px, env(safe-area-inset-left, 0px));
  background: rgba(10,22,36,.62); }
.lgx-ov[hidden], .lgx-gate[hidden] { display: none !important; }
.lgx-ov { z-index: 9100; }   /* la ventana legal se abre también desde la puerta de +18: va por encima de ella */
.lgx-box { width: min(860px, 100%); max-height: min(88vh, 900px); display: grid; grid-template-rows: auto auto minmax(0, 1fr); background: #fff; color: #14202b;
  box-shadow: 0 30px 70px -20px rgba(0,0,0,.5); border-bottom: 4px solid #f0b23e; }
.lgx-hd { display: flex; align-items: center; justify-content: space-between; padding: 14px 18px; background: var(--navy, #14304a); color: #fff; }
.lgx-hd b { font: 400 24px/1 Anton, var(--display, sans-serif); text-transform: uppercase; letter-spacing: .01em; }
.lgx-x { width: 34px; height: 34px; border: 0; background: rgba(255,255,255,.12); color: #fff; font-size: 22px; cursor: pointer; border-radius: 3px; }
.lgx-tabs { display: flex; gap: 2px; overflow-x: auto; padding: 0 10px; border-bottom: 1px solid #dde3ea; background: #f4f6f9; scrollbar-width: none; }
.lgx-t { flex: none; background: none; border: 0; border-bottom: 3px solid transparent; padding: 11px 10px 9px; font: 700 12px var(--display, sans-serif);
  text-transform: uppercase; letter-spacing: .05em; color: #4a5a6a; cursor: pointer; }
.lgx-t.on { color: var(--navy, #14304a); border-bottom-color: #f0b23e; }
.lgx-sc { overflow-y: auto; padding: 6px 22px 18px; overscroll-behavior: contain; }
.lgx-s { padding: 14px 0 8px; border-bottom: 1px solid #edf0f4; scroll-margin-top: 4px; }
.lgx-s h3 { margin: 0 0 8px; font: 400 20px/1.1 Anton, var(--display, sans-serif); text-transform: uppercase; color: var(--navy, #14304a); }
.lgx-s h3::before { content: ""; display: inline-block; width: 6px; height: 16px; margin-right: 9px; background: #f0b23e; transform: skewX(-16deg); }
.lgx-s p { margin: 0 0 7px !important; font-size: 14px !important; line-height: 1.55 !important; text-align: justify; color: #26323e; }
.lgx-s a { color: var(--navy, #14304a); font-weight: 700; }
.lgx-dl { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 6px 16px; margin: 4px 0 12px; padding: 12px 14px; background: #f4f6f9; font-size: 14px; }
.lgx-dl dt { font: 700 12px var(--display, sans-serif); text-transform: uppercase; letter-spacing: .04em; color: #4a5a6a; align-self: center; }
.lgx-dl dd { margin: 0; color: #14202b; }
.lgx-p { font-style: normal; display: inline-block; padding: 1px 7px; background: #fdf0d6; color: #7a4f00; font-size: 12.5px; font-weight: 700; }
.lgx-rev { margin: 12px 0 0; font-size: 12px; color: #5f6b78; }
.lgx-gate { background: radial-gradient(ellipse 70% 60% at 50% 30%, #1d4466, #0b1b2b 75%); }
.lgx-gbox { width: min(440px, 100%); display: grid; gap: 12px; justify-items: center; text-align: center; color: #fff; padding: 26px 22px 22px;
  border: 1px solid rgba(140,196,245,.28); border-bottom: 4px solid #f0b23e; background: rgba(20,48,74,.75); animation: lgxin .45s cubic-bezier(.22,.8,.24,1) backwards; }
.lgx-g18 { display: grid; place-items: center; width: 58px; height: 58px; border: 3px solid #f0b23e; border-radius: 50% !important; font: 400 22px/1 Anton, var(--display, sans-serif); color: #f0b23e; }
.lgx-gbox > b { font: 400 34px/1 Anton, var(--display, sans-serif); text-transform: uppercase; letter-spacing: .01em; }
.lgx-gbox p { margin: 0; font-size: 15px; line-height: 1.5; color: #d6e2ee; }
.lgx-gbox a { color: #f0b23e; font-weight: 700; }
.lgx-gb { display: flex; flex-wrap: wrap; gap: 10px; justify-content: center; margin-top: 4px; }
.lgx-ok, .lgx-no { min-height: 44px; padding: 0 18px; border: 0; font: 700 13px var(--display, sans-serif); text-transform: uppercase; letter-spacing: .05em; cursor: pointer; border-radius: 3px; }
.lgx-ok { background: #f0b23e; color: #14202b; } .lgx-ok:hover { background: #ffc85a; }
.lgx-no { background: rgba(255,255,255,.1); color: #fff; border: 1px solid rgba(255,255,255,.3); } .lgx-no:hover { background: rgba(255,255,255,.18); }
.lgx-gbox small { font-size: 12px; color: #9fb3c6; } .lgx-gbox .lgx-gl { color: #fff; padding: 0 1px; text-transform: none; letter-spacing: 0; font-size: 12px; font-weight: 700; font-family: inherit; text-decoration: underline; text-decoration-color: #f0b23e; }
body.lgx-lock { overflow: hidden; }
@keyframes lgxin { from { opacity: 0; transform: translateY(14px) scale(.98); } }
@media (prefers-reduced-motion: reduce) { .lgx-gbox { animation: none; } }
@media (max-width: 600px) { .lgx-sc { padding: 4px 16px 16px; } .lgx-dl { grid-template-columns: 1fr; gap: 2px; } .lgx-dl dd { margin-bottom: 8px; }
  .lgx-box { max-height: 92vh; } .lgx-l { padding: 4px 6px; font-size: 11.5px; } }
</style>"""

JS = r"""<script>
(() => {   // ventana legal y puerta de +18 (17/12/2026)
  const ov = document.getElementById("lgx"), gate = document.getElementById("lgx-gate");   // gate: null si la puerta está apagada
  if (!ov || ov.dataset.ok) return; ov.dataset.ok = "1";
  const lock = () => document.body.classList.toggle("lgx-lock", !ov.hidden || (gate && !gate.hidden));
  const marca = id => ov.querySelectorAll(".lgx-t").forEach(t => t.classList.toggle("on", t.dataset.lgx === id));
  let antes = null;
  const abre = id => { antes = document.activeElement; ov.hidden = false; lock(); const s = document.getElementById(id);
    if (s) s.scrollIntoView({block: "start"}); marca(id); ov.querySelector(".lgx-x").focus(); };
  const cierra = () => { ov.hidden = true; lock(); if (antes && antes.focus) antes.focus(); };
  document.addEventListener("click", ev => {
    const b = ev.target.closest("[data-lgx]"); if (b) { ev.preventDefault(); abre(b.dataset.lgx); return; }
    if (ev.target === ov || ev.target.closest(".lgx-x")) cierra();
  });
  document.addEventListener("keydown", ev => { if (ev.key === "Escape" && !ov.hidden) cierra(); });
  const sc = ov.querySelector(".lgx-sc");
  sc.addEventListener("scroll", () => { let cur = null; const top = sc.getBoundingClientRect().top + 40;
    sc.querySelectorAll(".lgx-s").forEach(s => { if (s.getBoundingClientRect().top <= top) cur = s.id; }); if (cur) marca(cur); }, {passive: true});
  // puerta de +18: se recuerda en el navegador; sin almacenamiento, sale en cada visita; en las capturas automáticas, no
  if (gate) {
  let visto = false; try { visto = localStorage.getItem("lab18") === "1"; } catch (e) {}
  if (!visto && !navigator.webdriver) { gate.hidden = false; lock(); setTimeout(() => gate.querySelector(".lgx-ok").focus(), 50); }
  gate.querySelector(".lgx-ok").addEventListener("click", () => { try { localStorage.setItem("lab18", "1"); } catch (e) {} gate.hidden = true; lock(); });
  gate.querySelector(".lgx-no").addEventListener("click", () => { gate.querySelector(".lgx-gb").hidden = true; gate.querySelector(".lgx-gm").hidden = false; });
  }
})();
</script>"""
