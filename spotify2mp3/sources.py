"""Chargement des morceaux depuis une source, détectée automatiquement :

  - lien Spotify           (open.spotify.com/playlist/... ou spotify:playlist:...)
  - lien Apple Music       (music.apple.com/fr/playlist/...)
  - fichier .txt, de deux formes possibles :
      * une ligne par morceau « Artiste - Titre » (lignes vides et # ignorées) ;
      * un export de playlist de l'app Musique / iTunes
        (Fichier > Bibliothèque > Exporter la playlist, format texte).
"""

from pathlib import Path

from .models import Track

# Noms de colonnes possibles dans un export Musique / iTunes (anglais et français).
EXPORT_COLUMNS = {
    "title": ("name", "nom", "titre"),
    "artist": ("artist", "artiste"),
    "album": ("album",),
    "time": ("time", "durée", "duree", "temps"),
    "year": ("year", "année", "annee"),
    "track": ("track number", "n° de piste", "numéro de piste", "no de piste"),
}


# --------------------------------------------------------------------------- #
# Fichier texte simple « Artiste - Titre »
# --------------------------------------------------------------------------- #

def parse_text_line(line: str):
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    if " - " in line:
        artist, title = line.split(" - ", 1)
        return Track(title=title.strip(), artists=[artist.strip()])
    return Track(title=line)


# --------------------------------------------------------------------------- #
# Export de playlist Musique / iTunes (colonnes séparées par des tabulations)
# --------------------------------------------------------------------------- #

def _find_columns(header):
    names = [h.strip().lower() for h in header]
    columns = {}
    for key, aliases in EXPORT_COLUMNS.items():
        for i, name in enumerate(names):
            if name in aliases:
                columns[key] = i
                break
    return columns


def _parse_seconds(value: str) -> int:
    """« 245 » ou « 4:05 » -> 245 secondes."""
    value = value.strip()
    try:
        if ":" in value:
            minutes, seconds = value.split(":", 1)
            return int(minutes) * 60 + int(seconds)
        return int(float(value.replace(",", ".")))
    except ValueError:
        return 0


def parse_music_export(lines):
    """Renvoie la liste de Track, ou None si ce n'est pas un export Musique / iTunes."""
    if not lines or "\t" not in lines[0]:
        return None
    columns = _find_columns(lines[0].split("\t"))
    if "title" not in columns:
        return None

    def cell(row, key):
        i = columns.get(key)
        return row[i].strip() if i is not None and i < len(row) else ""

    tracks = []
    for line in lines[1:]:
        row = line.split("\t")
        title = cell(row, "title")
        if not title:
            continue
        artist = cell(row, "artist")
        track_number = cell(row, "track")
        tracks.append(Track(
            title=title,
            artists=[artist] if artist else [],
            album=cell(row, "album"),
            duration_ms=_parse_seconds(cell(row, "time")) * 1000,
            track_number=int(track_number) if track_number.isdigit() else 0,
            release_year=cell(row, "year")[:4],
        ))
    return tracks


# --------------------------------------------------------------------------- #
# Lecture des fichiers et choix de la source
# --------------------------------------------------------------------------- #

def read_text(path) -> str:
    """Lit un fichier texte quel que soit son encodage (les exports Musique sont en UTF-16)."""
    raw = Path(path).read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def load_text_file(path):
    path = Path(path)
    lines = read_text(path).splitlines()  # gère les fins de ligne \n, \r\n et \r (Mac)
    tracks = parse_music_export(lines)
    if tracks is None:
        tracks = [t for t in (parse_text_line(l) for l in lines) if t]
    return path.stem, tracks


def is_text_source(source: str) -> bool:
    return Path(source).suffix.lower() == ".txt" and Path(source).is_file()


def detect_source(source: str) -> str:
    """Renvoie « text », « apple » ou « spotify »."""
    from .apple_music import is_apple_music_url

    if is_text_source(source):
        return "text"
    if is_apple_music_url(source):
        return "apple"
    return "spotify"


def load_tracks(source: str, config: dict = None, log=print):
    """Renvoie (nom_de_la_playlist, liste_de_Track) quelle que soit la source.

    config : dictionnaire avec les identifiants (client_id pour Spotify,
             apple_developer_token ou la clé MusicKit pour Apple Music).
    """
    config = config or {}
    kind = detect_source(source)
    if kind == "text":
        return load_text_file(source)
    if kind == "apple":
        from .apple_music import AppleMusicClient, token_from_config

        client = AppleMusicClient(token_from_config(config))
        log("Lecture de la playlist Apple Music...")
        return client.get_playlist(source)

    from .spotify_api import SpotifyClient

    client = SpotifyClient(config.get("client_id", ""), log=log)
    client.authenticate()
    return client.get_playlist(source)
