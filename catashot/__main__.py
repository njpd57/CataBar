import os
import sys

from .app import main

# Las apps que se lanzan desde aquí (terminal, etc.) heredan el directorio de
# trabajo: que sea el home y no la carpeta del repo.
os.chdir(os.path.expanduser("~"))
sys.exit(main(sys.argv))
