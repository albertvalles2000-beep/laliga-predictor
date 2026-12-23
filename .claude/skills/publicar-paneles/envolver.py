"""Pone a un panel el mismo armazón que ponía la herramienta anterior al subirlo. Uso: python3 -I envolver.py <panel.html> [<panel.html>…] → index.html al lado"""
import sys, os
CAB = '<!doctype html><html><head><meta charset=utf8><meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover"><style>:root{color-scheme:light;box-sizing:border-box;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}html{scroll-padding-top:env(safe-area-inset-top,0px)}body{margin:0;padding:0;font:14px -apple-system,BlinkMacSystemFont,sans-serif;background:#fff;color:#000}img{max-width:100%}[hidden]:not([hidden=until-found i]){display:none!important}</style></head><body>\n'
PIE = "\n</body></html>"
for p in sys.argv[1:]:
    t = open(p, encoding="utf-8").read()
    assert not t.lstrip()[:15].lower().startswith("<!doctype"), p
    o = os.path.join(os.path.dirname(p), "index.html")
    open(o, "w", encoding="utf-8").write(CAB + t + PIE)
    print(o, os.path.getsize(o), "armazón", len((CAB + PIE).encode()))
