#!/usr/bin/env python3
"""Guardián del Laboratorio (hook PreToolUse de Claude Code).

Lee por la entrada estándar la llamada que Claude va a hacer y la corta (código 2, con el motivo) si rompe una de
las reglas fijas del proyecto. Ante cualquier duda o error deja pasar: nunca debe parar una tarea programada.

Reglas (ver CLAUDE.md y las skills publicar-paneles y previa-partido):
  1. Los commits llevan la lista de ficheros a mano: nada de `git add -A`, `git add .`, `git add -u` ni `git commit -a`.
  2. Nada de `rm -rf` con variables o sustituciones: la ruta se escribe entera.
  3. Las previas y crónicas selladas y el registro de sellos no se tocan a mano: se re-sella con su comando.
"""
import json
import os
import re
import shlex
import sys

SELLADO = re.compile(r"(^|/)data/(segunda/)?(analisis|cronicas)/[^/]+\.json$|(^|/)data/(segunda/)?seals\.jsonl$")

MOTIVO_SELLO = ("Regla del Laboratorio: una previa o crónica sellada (y el registro de sellos) no se toca a mano. "
                "Se re-sella con `python -m futbol [--liga 2] analisis` o se rehace con `cronica`, con su revisión.")


def cortar(motivo):
    print(motivo, file=sys.stderr)
    sys.exit(2)


def ordenes(texto):
    """Parte una línea de shell en órdenes sueltas, cada una como lista de palabras ya sin comillas.

    Así un mensaje de commit que nombra `git add -A` no se confunde con la orden. Si no se puede leer, no devuelve nada.
    """
    # fuera los documentos «heredoc»: son texto, no órdenes
    texto = re.sub(r"<<-?\s*(['\"]?)(\w+)\1.*?^\s*\2\s*$", " ", texto, flags=re.S | re.M)
    # los saltos de línea que no van entre comillas separan órdenes
    trozos, comilla, i = [], "", 0
    while i < len(texto):
        c = texto[i]
        if c == "\\" and comilla != "'" and i + 1 < len(texto):
            trozos.append(" " if texto[i + 1] == "\n" else texto[i:i + 2])
            i += 2
            continue
        if comilla:
            if c == comilla:
                comilla = ""
        elif c in "'\"":
            comilla = c
        elif c == "\n":
            c = " ; "
        trozos.append(c)
        i += 1
    try:
        lector = shlex.shlex("".join(trozos), posix=True, punctuation_chars=";|&<>")
        lector.whitespace_split = True
        lector.commenters = ""
        palabras = list(lector)
    except ValueError:
        return []
    salida, actual = [], []
    for w in palabras:
        if w and set(w) <= set(";|&"):
            if actual:
                salida.append(actual)
            actual = []
        else:
            actual.append(w)
    if actual:
        salida.append(actual)
    return salida


def revisar_orden(orden):
    for palabras in ordenes(orden):
        while palabras and (re.match(r"^\w+=", palabras[0]) or palabras[0] in ("sudo", "command", "time", "(", "{")):
            palabras = palabras[1:]
        if not palabras:
            continue
        nombre, args = os.path.basename(palabras[0]), palabras[1:]
        if nombre == "git":
            while len(args) >= 2 and args[0] in ("-C", "-c"):
                args = args[2:]
            if args and args[0] == "add" and any(a in ("-A", "--all", "-u", "--update", ".", "./", "*") for a in args[1:]):
                cortar("Regla del Laboratorio: `git add` lleva la lista de ficheros escrita a mano "
                       "(nada de -A, --all, -u, «.» ni «*»). Mira `git status --short` y nómbralos uno a uno.")
            if args and args[0] == "commit" and any(a == "--all" or re.match(r"^-[a-zA-Z]*a[a-zA-Z]*$", a) for a in args[1:]):
                cortar("Regla del Laboratorio: nada de `git commit -a`. Añade antes los ficheros uno a uno con `git add`.")
        if nombre == "rm":
            recursivo = any(a == "--recursive" or re.match(r"^-[a-zA-Z]*[rR][a-zA-Z]*$", a) for a in args)
            if recursivo and any("$" in a or "`" in a for a in args):
                cortar("Regla del Laboratorio: nada de `rm -r` con variables ni sustituciones. "
                       "Escribe la ruta entera, sin $VARIABLE ni $(...).")
        for k, w in enumerate(palabras[:-1]):
            if w in (">", ">>", ">|") and SELLADO.search(palabras[k + 1]):
                cortar(MOTIVO_SELLO)
        if nombre == "tee" and any(SELLADO.search(a) for a in args):
            cortar(MOTIVO_SELLO)
        if nombre in ("sed", "perl") and any(re.match(r"^-[a-zA-Z]*i", a) or a.startswith("--in-place") for a in args) \
                and any(SELLADO.search(a) for a in args):
            cortar(MOTIVO_SELLO)


def revisar_fichero(ruta):
    if not ruta:
        return
    ruta = ruta.replace("\\", "/")
    if SELLADO.search(ruta) and os.path.exists(ruta):
        cortar(MOTIVO_SELLO)


def main():
    try:
        dato = json.load(sys.stdin)
    except Exception:
        return
    herramienta = dato.get("tool_name") or ""
    entrada = dato.get("tool_input") or {}
    if not isinstance(entrada, dict):
        return
    if herramienta == "Bash":
        orden = entrada.get("command")
        if isinstance(orden, str):
            revisar_orden(orden)
    elif herramienta in ("Edit", "Write", "NotebookEdit"):
        ruta = entrada.get("file_path") or entrada.get("notebook_path")
        if isinstance(ruta, str):
            revisar_fichero(ruta)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)
