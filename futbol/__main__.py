import os
import sys

# `python -m futbol --liga 2 ...`: la liga se fija antes de importar la configuración
if "--liga" in sys.argv:
    i = sys.argv.index("--liga")
    if i + 1 < len(sys.argv):
        os.environ["LIGA"] = sys.argv[i + 1]
        del sys.argv[i:i + 2]

from .cli import main  # noqa: E402

main()
