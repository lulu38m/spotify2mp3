"""Interface en ligne de commande.

Exemples :
  python main.py https://open.spotify.com/playlist/XXXX
  python main.py https://open.spotify.com/playlist/XXXX -o C:/Musique --bitrate 320k
  python main.py https://music.apple.com/fr/playlist/nom/pl.u-XXXX --list
  python main.py exemples/playlist_demo.txt --list
"""

import argparse
import sys
from pathlib import Path

from .config import load_config
from .converter import Converter, Options, summary
from .sources import load_tracks


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="spotify2mp3",
        description="Convertit une playlist Spotify ou Apple Music (ou un fichier .txt) en MP3.",
    )
    parser.add_argument("source", nargs="?",
                        help="lien de playlist Spotify ou Apple Music, ou fichier .txt "
                             "(sans argument : interface graphique)")
    parser.add_argument("-o", "--output", default=None,
                        help="dossier de sortie (défaut : ./musique)")
    parser.add_argument("-b", "--bitrate", default="192k", choices=["128k", "192k", "256k", "320k"],
                        help="qualité MP3 (défaut : 192k)")
    parser.add_argument("--client-id", default=None, help="Client ID de l'application Spotify")
    parser.add_argument("--apple-token", default=None, help="developer token Apple Music")
    parser.add_argument("--list", action="store_true",
                        help="affiche seulement les morceaux, sans rien télécharger")
    parser.add_argument("--overwrite", action="store_true",
                        help="retélécharge les morceaux déjà présents")
    parser.add_argument("--gui", action="store_true", help="ouvre l'interface graphique")
    return parser


def run(args) -> int:
    config = load_config()
    if args.client_id:
        config["client_id"] = args.client_id
    if args.apple_token:
        config["apple_developer_token"] = args.apple_token
    output = Path(args.output or config.get("output_dir") or "musique")

    try:
        name, tracks = load_tracks(args.source, config)
    except Exception as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 1

    print(f"Playlist « {name} » : {len(tracks)} morceau(x)")
    if args.list:
        for i, t in enumerate(tracks, 1):
            print(f"{i:3}. {t.artist or '?'} - {t.title}  ({t.duration_str()})")
        return 0

    converter = Converter(Options(output_dir=output, bitrate=args.bitrate,
                                  overwrite=args.overwrite))
    try:
        results = converter.convert_all(name, tracks)
    except KeyboardInterrupt:
        print("\nInterrompu par l'utilisateur.")
        return 130
    print(f"\nTerminé. {summary(results)}")
    return 0 if all(r.status != "Erreur" for r in results) else 2


def main(argv=None) -> int:
    # Évite un plantage si un titre contient des caractères que la console ne sait pas afficher.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
        sys.stderr.reconfigure(errors="replace")

    args = build_parser().parse_args(argv)
    if args.gui or not args.source:
        from .gui import launch
        launch()
        return 0
    return run(args)
