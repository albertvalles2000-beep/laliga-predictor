"""Fotos y escudos que pide cada página frente a los que hay subidos en su artifact.

    python3 -I fotos_subidas.py <carpeta con primera/ segunda/ …>            avisa de lo que falta por subir
    python3 -I fotos_subidas.py <carpeta> --apuntar <página>                 apunta como subido lo que pide esa página

La lista de lo subido está en subidos.json, junto a este fichero. El 30/12/2026 la Portada pedía seis fotos que nadie
había subido: los paneles cambian de foto con cada jornada y el artifact solo recibe lo que se le manda.
"""
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
LISTA = os.path.join(AQUI, 'subidos.json')
PIDE = re.compile(r'((?:fotos|tacto)/[A-Za-z0-9_./-]+?\.(?:webp|jpg|png|js))')


def pedidas(carpeta):
    r = set()
    for d, _, ficheros in os.walk(carpeta):
        sub = os.path.relpath(d, carpeta).split(os.sep)[0]
        pre = 'segunda/' if sub == 'segunda' else ''   # Interno lleva Segunda dentro, con sus propias fotos
        for f in ficheros:
            if f.endswith(('.html', '.json')):
                with open(os.path.join(d, f), encoding='utf8') as h:
                    r |= {pre + x for x in PIDE.findall(h.read())}
    return r


def main():
    raiz = sys.argv[1]
    with open(LISTA, encoding='utf8') as h:
        subidas = json.load(h)
    if '--apuntar' in sys.argv:
        p = sys.argv[sys.argv.index('--apuntar') + 1]
        subidas[p] = sorted(set(subidas.get(p, [])) | pedidas(os.path.join(raiz, p)))
        with open(LISTA, 'w', encoding='utf8') as h:
            json.dump(subidas, h, ensure_ascii=False, indent=0)
        print(p, 'apuntada:', len(subidas[p]))
        return 0
    mal = 0
    for p in sorted(subidas):
        if not os.path.isdir(os.path.join(raiz, p)):
            continue
        falta = sorted(pedidas(os.path.join(raiz, p)) - set(subidas[p]))
        mal += len(falta)
        print('✗' if falta else '✓', p, *falta)
    return 1 if mal else 0


sys.exit(main())
