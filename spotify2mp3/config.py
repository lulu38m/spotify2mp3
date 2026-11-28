"""Lecture/écriture de la configuration (identifiants, dossier de sortie...).

Ordre de priorité pour les identifiants :
  1. options --client-id / --apple-token en ligne de commande
  2. variables d'environnement SPOTIFY_CLIENT_ID / APPLE_MUSIC_TOKEN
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
    if os.environ.get("APPLE_MUSIC_TOKEN"):
        config["apple_developer_token"] = os.environ["APPLE_MUSIC_TOKEN"]
    return config


def save_config(config: dict):
    CONFIG_PATH.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
