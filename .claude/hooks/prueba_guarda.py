"""Pruebas del guardián: `python3 .claude/hooks/prueba_guarda.py` (tiene que decir «0 fallos»)."""
import json, subprocess, sys
import os
RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
G = os.path.join(RAIZ, ".claude", "hooks", "guarda.py")
SEL = os.path.join(RAIZ, "data", "seals.jsonl")
casos = [
 # (herramienta, entrada, debe_cortar)
 ("Bash", {"command": "git add -A"}, True),
 ("Bash", {"command": "cd x && git add ."}, True),
 ("Bash", {"command": "git add --all && git commit -m 'x'"}, True),
 ("Bash", {"command": "git add -u"}, True),
 ("Bash", {"command": "git commit -am 'hola'"}, True),
 ("Bash", {"command": "git -C /home/user/laliga-predictor add -A"}, True),
 ("Bash", {"command": "git add futbol/report.py CLAUDE.md data/seals.jsonl"}, False),
 ("Bash", {"command": "git add .claude/settings.json .claude/hooks/guarda.py"}, False),
 ("Bash", {"command": "git commit -m 'Arregla -a y git add -A en el texto'"}, False),
 ("Bash", {"command": "git commit -m \"$(cat <<'EOF2'\nNada de git add -A\n\nCo-Authored-By: x\nEOF2\n)\""}, False),
 ("Bash", {"command": "git commit --amend -m 'x'"}, False),
 ("Bash", {"command": "git status --short && git push -u origin main"}, False),
 ("Bash", {"command": "echo 'git add -A' | cat"}, False),
 ("Bash", {"command": "grep -rn \"git add\" --include=*.py ."}, False),
 ("Bash", {"command": "rm -rf $S/pub1"}, True),
 ("Bash", {"command": "rm -rf \"$DIR\""}, True),
 ("Bash", {"command": "rm -r -f $(pwd)/x"}, True),
 ("Bash", {"command": "rm -rf /tmp/claude-0/x/pub127"}, False),
 ("Bash", {"command": "rm -f $S/a.log"}, False),
 ("Bash", {"command": "rm data/raw/espn/sum_123.json"}, False),
 ("Bash", {"command": "sed -i 's/a/b/' data/analisis/2026-27_X_Y__2026-12-04T194711.json"}, True),
 ("Bash", {"command": "echo '{}' > data/segunda/cronicas/2026-27_X_Y.json"}, True),
 ("Bash", {"command": "echo x >> data/seals.jsonl"}, True),
 ("Bash", {"command": "tail -c 400 data/seals.jsonl; ls data/analisis | head"}, False),
 ("Bash", {"command": "python -m futbol analisis \"2026-27_X_Y\" /tmp/x/previa.json > /tmp/x/log.txt 2>&1"}, False),
 ("Bash", {"command": "cat data/cronicas/2026-27_X_Y.json | python3 -m json.tool > /tmp/x/c.json"}, False),
 ("Bash", {"command": "sed -n 1,20p data/analisis/2026-27_X_Y__2026-12-04T194711.json"}, False),
 ("Bash", {"command": "python -m futbol report"}, False),
 ("Bash", {"command": "git commit -m \"quita; git add -A del texto\""}, False),
 ("Bash", {"command": "git status --short\ngit add -A\ngit commit -m x"}, True),
 ("Bash", {"command": "cd /home/user/laliga-predictor && git add futbol/report.py \\\n  CLAUDE.md && git commit -m \"$(cat <<'EOF2'\nFila G; git add -A no\n\nCo-Authored-By: Claude <x@y>\nEOF2\n)\" && git push -u origin main"}, False),
 ("Bash", {"command": "S=/tmp/x; rm -rf \"$S\"/pub"}, True),
 ("Bash", {"command": "echo \"a; rm -rf $x\""}, False),
 ("Bash", {"command": "python3 - <<'PY'\nimport os\nos.system('git add -A')\nPY"}, False),
 ("Bash", {"command": "node cap.js a b d 2>&1 | tail -5; ls -la out/*.png"}, False),
 ("Bash", {"command": "for f in a b; do echo $f; done"}, False),
 ("Bash", {"command": "it's broken quote"}, False),
 ("Bash", {"command": "python -m futbol cronica \"Elche - Sevilla\" /tmp/x/c.json >data/cronicas/2026-27_Elche_Sevilla.json"}, True),
 ("Bash", {"command": "cat x | tee -a data/segunda/seals.jsonl"}, True),
 ("Edit", {"file_path": SEL, "old_string": "a", "new_string": "b"}, True),
 ("Write", {"file_path": SEL, "content": "{}"}, True),
 ("Write", {"file_path": os.path.join(RAIZ, "data", "cronicas", "no_existe_aun.json"), "content": "{}"}, False),
 ("Edit", {"file_path": os.path.join(RAIZ, "data", "segunda", "seals.jsonl")}, True),
 ("Edit", {"file_path": os.path.join(RAIZ, "futbol", "report.py")}, False),
 ("Edit", {"file_path": os.path.join(RAIZ, "data", "bajas.json")}, False),
 ("Read", {"file_path": SEL}, False),
]
mal = 0
for h, e, corta in casos:
    r = subprocess.run([sys.executable, G], input=json.dumps({"tool_name": h, "tool_input": e}), text=True, capture_output=True)
    ok = (r.returncode == 2) == corta and r.returncode in (0, 2)
    if not ok:
        mal += 1
        print("FALLA", h, e, "->", r.returncode, r.stderr[:120])
for basura in ["", "no es json", "[]", '{"tool_name":"Bash"}', '{"tool_name":"Bash","tool_input":{"command":null}}']:
    r = subprocess.run([sys.executable, G], input=basura, text=True, capture_output=True)
    if r.returncode != 0:
        mal += 1; print("FALLA basura", repr(basura), r.returncode, r.stderr[:200])
print(len(casos), "casos,", mal, "fallos")
sys.exit(1 if mal else 0)
