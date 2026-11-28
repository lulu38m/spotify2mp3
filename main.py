"""Point d'entrée : sans argument -> interface graphique, avec argument -> ligne de commande."""

import sys

from spotify2mp3.cli import main

if __name__ == "__main__":
    sys.exit(main())
