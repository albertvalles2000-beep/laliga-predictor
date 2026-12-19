"""Bandera de la nacionalidad de cada jugador y entrenador. Desde el 19/12/2026 son SVG de verdad (`data/banderas/`, de
flag-icons, MIT), metidas en la página como data URI, porque en Windows el emoji de bandera se ve como dos letras («BR»).
`html(pais)` pinta la bandera y apunta el país para que `css()` meta solo las que salen en el panel. El emoji (`emoji`) se
queda para quien lo necesite (el subconjunto de «Noto Color Emoji» de `font_link`)."""
from __future__ import annotations

import json
import urllib.parse

from . import config

ISO = {
    "Albania": "AL", "Alemania": "DE", "Andorra": "AD", "Angola": "AO", "Argelia": "DZ", "Argentina": "AR", "Armenia": "AM",
    "Australia": "AU", "Austria": "AT", "Bolivia": "BO", "Brasil": "BR", "Bélgica": "BE", "Bosnia y Herzegovina": "BA",
    "Bulgaria": "BG", "Burkina Faso": "BF", "Cabo Verde": "CV", "Camerún": "CM", "Canadá": "CA", "Chile": "CL", "China": "CN",
    "Colombia": "CO", "Corea del Sur": "KR", "Costa Rica": "CR", "Costa de Marfil": "CI", "Croacia": "HR", "Cuba": "CU",
    "Curazao": "CW", "Dinamarca": "DK", "Ecuador": "EC", "Egipto": "EG", "Escocia": "GB-SCT", "Eslovaquia": "SK",
    "Eslovenia": "SI", "España": "ES", "Estados Unidos": "US", "Estonia": "EE", "Filipinas": "PH", "Finlandia": "FI",
    "Francia": "FR", "Gabón": "GA", "Gales": "GB-WLS", "Gambia": "GM", "Georgia": "GE", "Ghana": "GH", "Grecia": "GR",
    "Guatemala": "GT", "Guinea": "GN", "Guinea Ecuatorial": "GQ", "Guinea-Bisáu": "GW", "Haití": "HT", "Honduras": "HN",
    "Hungría": "HU", "Indonesia": "ID", "Inglaterra": "GB-ENG", "Irlanda": "IE", "Irlanda del Norte": "GB", "Irán": "IR",
    "Islandia": "IS", "Israel": "IL", "Italia": "IT", "Jamaica": "JM", "Japón": "JP", "Kenia": "KE", "Kosovo": "XK",
    "Letonia": "LV", "Lituania": "LT", "Luxemburgo": "LU", "Macedonia del Norte": "MK", "Malí": "ML", "Marruecos": "MA",
    "Martinique": "MQ", "Martinica": "MQ", "Mauritania": "MR", "Montenegro": "ME", "México": "MX", "Mozambique": "MZ",
    "Nigeria": "NG", "Noruega": "NO", "Nueva Zelanda": "NZ", "Panamá": "PA", "Paraguay": "PY", "Países Bajos": "NL",
    "Perú": "PE", "Polonia": "PL", "Portugal": "PT", "Qatar": "QA", "RD Congo": "CD", "Congo": "CG", "Reino Unido": "GB",
    "República Checa": "CZ", "Chequia": "CZ", "República Dominicana": "DO", "Rumanía": "RO", "Rusia": "RU", "Senegal": "SN",
    "Serbia": "RS", "Sierra Leona": "SL", "Sudáfrica": "ZA", "Suecia": "SE", "Suiza": "CH", "Togo": "TG", "Turquía": "TR",
    "Túnez": "TN", "Ucrania": "UA", "Uruguay": "UY", "Venezuela": "VE", "Zambia": "ZM", "Zimbabue": "ZW", "Benín": "BJ",
    "Chipre": "CY", "Malta": "MT", "Moldavia": "MD", "Bielorrusia": "BY", "Azerbaiyán": "AZ", "Kazajistán": "KZ",
    "Arabia Saudí": "SA", "Emiratos Árabes Unidos": "AE", "Libia": "LY", "Sudán": "SD", "Etiopía": "ET", "Tanzania": "TZ",
    "Uganda": "UG", "Comoras": "KM", "Madagascar": "MG", "Guadalupe": "GP", "Guayana Francesa": "GF", "Surinam": "SR",
    "El Salvador": "SV", "Nicaragua": "NI", "Trinidad y Tobago": "TT", "Corea del Norte": "KP", "Australia ": "AU",
    # los que faltaban en las fichas de jugador (11/12/2026) y otros de selecciones pequeñas
    "Rumania": "RO", "Catar": "QA", "Bosnia": "BA", "Mali": "ML", "Islas Vírgenes Británicas": "VG", "Islas Feroe": "FO",
    "Liechtenstein": "LI", "San Marino": "SM", "Gibraltar": "GI", "Bermudas": "BM", "Puerto Rico": "PR", "Santo Tomé y Príncipe": "ST",
    "Mauricio": "MU", "Ruanda": "RW", "Burundi": "BI", "Namibia": "NA", "Botsuana": "BW", "Líbano": "LB", "Siria": "SY",
    "Jordania": "JO", "Irak": "IQ", "Kuwait": "KW", "Baréin": "BH", "Omán": "OM", "Uzbekistán": "UZ", "Guinea Bisáu": "GW",
    "Sudán del Sur": "SS", "Chad": "TD", "Níger": "NE", "República Centroafricana": "CF", "Liberia": "LR", "Malaui": "MW",
    "Belice": "BZ", "Aruba": "AW", "Antigua y Barbuda": "AG", "San Cristóbal y Nieves": "KN", "Santa Lucía": "LC", "Barbados": "BB",
    "Islas Caimán": "KY", "República Democrática del Congo": "CD", "India": "IN", "Tailandia": "TH", "Vietnam": "VN",
    "Malasia": "MY", "Singapur": "SG", "Hong Kong": "HK", "Taiwán": "TW", "Pakistán": "PK", "Afganistán": "AF",
}
_SUB = {"GB-ENG": "eng", "GB-SCT": "sct", "GB-WLS": "wls"}
_BIO: dict | None = None


def emoji(pais: str | None) -> str:
    code = ISO.get((pais or "").strip())
    if not code:
        return ""
    if code in _SUB:   # Inglaterra, Escocia y Gales: bandera negra + etiquetas
        return "\U0001F3F4" + "".join(chr(0xE0000 + ord(c)) for c in "gb" + _SUB[code]) + "\U000E007F"
    return "".join(chr(0x1F1E6 + ord(c) - ord("A")) for c in code)


def bio() -> dict:
    global _BIO
    if _BIO is None:
        try:
            _BIO = json.loads((config.ROOT / "data" / "jugadores_bio.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _BIO = {}
    return _BIO


def pais(pid) -> str:
    """Nacionalidad deportiva (la de ESPN) o, si falta, la primera de Wikidata."""
    b = bio().get(str(pid)) or {}
    if b.get("nac"):
        return b["nac"]
    wd = (b.get("wd") or {}).get("nac") or []
    return wd[0] if wd else ""


def span(pid) -> str:
    p = pais(pid)
    f = html(p)
    return f"<span class='flag' title='{p}'>{f}</span>" if f else "<span class='flag'></span>"


def font_link() -> str:
    """<link> de Google Fonts con las banderas que pueden salir (subconjunto pequeño)."""
    chars = sorted({ch for p in ISO for ch in emoji(p)})
    return ("<link rel='stylesheet' href='https://fonts.googleapis.com/css2?family=Noto+Color+Emoji&text="
            + urllib.parse.quote("".join(chars)) + "&display=swap'>")


# ---------------------------------------------------------------------------- banderas SVG (19/12/2026)
_DIR = config.ROOT / "data" / "banderas"
_USADOS: set[str] = set()      # códigos que han salido en el panel que se está montando
_URI: dict[str, str] = {}


def codigo(pais: str | None) -> str:
    """Código de la bandera («br», «gb-eng») o vacío si no hay país o no tenemos su SVG."""
    c = ISO.get((pais or "").strip(), "").lower()
    return c if c and (_DIR / f"{c}.svg").exists() else ""


def uri(cod: str) -> str:
    """La bandera como data URI base64 (vacío si no existe)."""
    if cod not in _URI:
        import base64
        f = _DIR / f"{cod}.svg"
        _URI[cod] = ("data:image/svg+xml;base64," + base64.b64encode(f.read_bytes()).decode()) if f.exists() else ""
    return _URI[cod]


def reset() -> None:
    _USADOS.clear()


def html(pais: str | None, usar: bool = True) -> str:
    """<i class='bdr bdr-br' role='img' aria-label='Brasil'></i>; vacío si no hay bandera."""
    import html as _h
    c = codigo(pais)
    if not c:
        return ""
    if usar:
        _USADOS.add(c)
    return f"<i class='bdr bdr-{c}' role='img' aria-label='{_h.escape(str(pais).strip(), quote=True)}'></i>"


CSS_BASE = (".bdr { display: inline-block; flex: none; width: calc(var(--h, 16px) * 4 / 3); height: var(--h, 16px); vertical-align: middle; "
            "background: center / cover no-repeat; border-radius: 2px; box-shadow: 0 0 0 1px rgba(18,38,58,.2); font-size: 0; }")


def css(codigos=None) -> str:
    """Hoja con la clase de cada país: `.bdr-br{background-image:url(data:...)}`. Sin argumentos, las que han salido en `html`."""
    cs = sorted(_USADOS if codigos is None else set(codigos))
    return CSS_BASE + "".join(f".bdr-{c}{{background-image:url({uri(c)})}}" for c in cs if uri(c))
