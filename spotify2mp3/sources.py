"""Chargement des morceaux depuis une source : lien Spotify ou fichier texte.

Le fichier texte sert à tester sans compte Spotify : une ligne par morceau,
au format « Artiste - Titre ». Les lignes vides et celles qui commencent par # sont ignorées.
"""

from pathlib import Path

from .models import Track


def parse_text_line(line: str):
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    if " - " in line:
        artist, title = line.split(" - ", 1)
        return Track(title=title.strip(), artists=[artist.strip()])
    return Track(title=line)


def load_text_file(path):
    path = Path(path)
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    tracks = [t for t in (parse_text_line(l) for l in lines) if t]
    return path.stem, tracks


def is_text_source(source: str) -> bool:
    return Path(source).suffix.lower() == ".txt" and Path(source).is_file()


def load_tracks(source: str, client_id: str = "", log=print):
    """Renvoie (nom_de_la_playlist, liste_de_Track) quelle que soit la source."""
    if is_text_source(source):
        return load_text_file(source)
    from .spotify_api import SpotifyClient

    client = SpotifyClient(client_id, log=log)
    client.authenticate()
    return client.get_playlist(source)
