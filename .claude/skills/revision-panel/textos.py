"""Repaso de los textos de un panel: muletillas, frases que hablan del proceso, nombres oficiales sin artículo,
restos de datos. Uso: python .claude/skills/revision-panel/textos.py reports/panel.html [más ficheros]"""
import html
import re
import sys
from collections import Counter

# frases que suenan a máquina o hablan de cómo trabajamos, no del partido
MULETILLAS = [
    r"\bno es (?:solo |simplemente )?[^.,;]{2,40}, (?:sino|es)\b", r"\ben definitiva\b", r"\bcabe destacar\b", r"\bsin duda\b",
    r"\bclave\b.*\bclave\b", r"\bno solo\b[^.]{0,60}\bsino\b", r"\ba la larga\b.*\ba la larga\b", r"—",
    r"\bcomo IA\b", r"\bes importante (?:señalar|destacar)\b", r"\bvale la pena\b",
    # 12/12/2026 («menos IA»): reglas de un editor independiente, comprobadas sobre el panel de Primera
    r"\bLo que (?:no )?(?:\w+ ){1,3}(?:fue|era)\b", r"\bde lo (?:más (?:alto|bajo)|mejor|peor) de (?:la liga|Primera|Segunda|la categoría)\b",
    r"(?<![\d,])\d+,0(?!\d)", r"\b(?:unos|unas|cerca de|en torno a|alrededor de)\s+\d+,\d", r"\b0 (?:de titular|victorias|empates|derrotas)\b",
    r"\d[ªº](?=\s)", r"(\d+,\d+): (?:Más|Menos) de \1\b", r"\blo (?:habitual|normal) para (?:el|un|la) (?!local\b|visitante\b)[A-ZÁÉÍÓÚ]\w+",
]
PROCESO = [
    r"el modelo no ve", r"no fuerzo", r"no hago tesis", r"no lo registro", r"no lo descuento", r"lecci[oó]n del cuaderno",
    r"sin sanciones calculadas", r"según el dossier", r"\bte propongo\b", r"apartarse del modelo", r"\bmi lectura\b",
    r"\bsimulaci[oó]n(?:es)?\b", r"\bsimulad[oa]s?\b", r"\bmodelo (?:sencillo|propio|estadístico) de\b", r"\bel modelo (?:da|dice|ve|espera|calcula)\b", r"\bcon datos anteriores al partido\b",
    r"\bjugada a jugada\b", r"\bse recalcula\b", r"\bdel analista\b", r"\bla lectura previa\b",
]
# nombres oficiales que en la prensa llevan nombre corto y artículo
OFICIALES = ["Athletic Club", "Atlético de Madrid", "Celta de Vigo", "Rayo Vallecano", "Real Betis", "Real Sociedad",
             "Real Madrid", "Deportivo", "Sporting Gijón", "Real Oviedo", "Real Sociedad B"]


def texto_visible(path: str) -> str:
    s = open(path, encoding="utf-8").read()
    # las fichas y jornadas que viajan como texto (futbol/diferido.py) también se leen: cada una acaba en su marca y «fin»
    s = re.sub(r'<script type="text/x-sec"[^>]*>(.*?)</script>', lambda m: m.group(1)[:-4].replace(m.group(1)[-4], "<"), s, flags=re.S)
    s = re.sub(r"<(script|style|svg)\b.*?</\1>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", "\n", s)
    return html.unescape(s)


def revisar(path: str) -> int:
    lineas = [l.strip() for l in texto_visible(path).split("\n") if len(l.strip()) > 25]
    frases = Counter(lineas)
    hallazgos = []
    for l in frases:
        if l.startswith(("«", '"', "“", "'")):   # titulares y citas de prensa: no son texto nuestro
            continue
        for pat in MULETILLAS:
            if re.search(pat, l, re.I):
                hallazgos.append(("muletilla", pat, l))
        for pat in PROCESO:
            if re.search(pat, l, re.I):
                hallazgos.append(("proceso", pat, l))
        for nm in OFICIALES:   # «Athletic Club presiona…» al empezar frase, en texto corrido (no en etiquetas cortas)
            if len(l) > 60 and re.search(rf"(?:^|[.;:] )(?:{re.escape(nm)}) (?:presiona|tendrá|debería|gana|juega|llega|concede|carga|ataca|genera|remonta)\b", l):
                hallazgos.append(("nombre sin artículo", nm, l))
        if re.search(r"\b(nan|NaN|None|undefined)\b", l):
            hallazgos.append(("resto de datos", "nan/None", l))
        if re.search(r"\d[.,]\d{4,}", l):
            hallazgos.append(("demasiados decimales", "", l))
    largas = [l for l in frases if len(l) > 600 and "Fuentes" not in l and "cookies" not in l and "Wikimedia" not in l]
    print(f"\n{path}: {len(frases)} textos distintos")
    por_tipo = Counter(h[0] for h in hallazgos)
    for tipo, n in por_tipo.most_common():
        print(f"  {tipo}: {n}")
        for h in [h for h in hallazgos if h[0] == tipo][:6]:
            print(f"    · [{h[1]}] {h[2][:200]}")
    if largas:
        print(f"  párrafos muy largos (>600 caracteres): {len(largas)}")
        for l in largas[:3]:
            print(f"    · {l[:160]}…")
    if not hallazgos and not largas:
        print("  sin hallazgos")
    return len(hallazgos)


if __name__ == "__main__":
    total = sum(revisar(p) for p in sys.argv[1:] or ["reports/panel.html"])
    sys.exit(0)
