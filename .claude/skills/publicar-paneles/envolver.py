"""Pone a un panel el mismo armazón que ponía la herramienta anterior al subirlo. Uso: python3 -I envolver.py <panel.html> [<panel.html>…] → index.html al lado
Con «--aparte» delante de un panel, sus fichas de partidos, entrenadores, árbitros y crónicas van a fichas.json, que la página pide al abrirse
(futbol/diferido.py). Segunda lo necesita: con todo en un solo fichero, claude.ai no podía revisarla y los invitados de fuera de la organización
veían un error (26/12/2026; cada mitad por separado sí pasaba). Primera también, desde el 28/12/2026, para que cargue antes en el móvil. Se quedan dentro las fichas de equipo y las de la próxima jornada."""
import hashlib, json, os, re, sys
CAB = '<!doctype html><html><head><meta charset=utf8><meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover"><style>:root{color-scheme:light;box-sizing:border-box;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}html{scroll-padding-top:env(safe-area-inset-top,0px)}body{margin:0;padding:0;font:14px -apple-system,BlinkMacSystemFont,sans-serif;background:#fff;color:#000}img{max-width:100%}[hidden]:not([hidden=until-found i]){display:none!important}</style></head><body>\n'
PIE = "\n</body></html>"
FICHA = re.compile(r'<script type="text/x-sec" data-sec="([^"]*)">(.*?)</script>', re.S)
aparte = False
for p in sys.argv[1:]:
    if p == "--aparte":
        aparte = True
        continue
    t = open(p, encoding="utf-8").read()
    assert not t.lstrip()[:15].lower().startswith("<!doctype"), p
    cab, d = CAB, os.path.dirname(p)
    if aparte:
        fuera = {}

        def saca(m):
            sid, h = m.group(1), m.group(2)
            if sid.startswith("t-") or (sid.startswith("p-") and not sid.endswith("-final") and len(h) > 100_000):
                return m.group(0)
            fuera[sid] = h
            return ""

        t = FICHA.sub(saca, t)
        assert fuera and 'meta[name="lab-fichas"]' in t, (p, "sin fichas que sacar o panel sin el cargador nuevo")
        b = json.dumps(fuera, ensure_ascii=False, separators=(",", ":")).encode()
        f = os.path.join(d, "fichas.json")
        open(f, "wb").write(b)
        cab = CAB.replace("<style>", f'<meta name="lab-fichas" content="fichas.json?v={hashlib.sha1(b).hexdigest()[:8]}"><style>', 1)
        print(f, len(b), "fichas", len(fuera))
    o = os.path.join(d, "index.html")
    open(o, "w", encoding="utf-8").write(cab + t + PIE)
    print(o, os.path.getsize(o), "armazón", len((cab + PIE).encode()))
    aparte = False
