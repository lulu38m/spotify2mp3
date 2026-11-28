"""Lecture/écriture de la configuration (Client ID Spotify, dossier de sortie...).

Ordre de priorité pour le Client ID :
  1. option --client-id en ligne de commande
  2. variable d'environnement SPOTIFY_CLIENT_ID
  3. fichier config.json à la racine du projet
"""

import json
import os
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.json"


def load_config() -> dict:
    try:
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        config = {}
    if os.environ.get("SPOTIFY_CLIENT_ID"):
        config["client_id"] = os.environ["SPOTIFY_CLIENT_ID"]
    return config


def save_config(config: dict):
    CONFIG_PATH.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
