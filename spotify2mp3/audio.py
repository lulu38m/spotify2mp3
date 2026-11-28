"""Conversion en MP3 (ffmpeg) et écriture des tags ID3 (mutagen)."""

import shutil
import subprocess
import sys
from pathlib import Path

from .models import Track


class AudioError(Exception):
    pass


def find_ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if not path:
        raise AudioError(
            "ffmpeg est introuvable. Installe-le (Windows : « winget install Gyan.FFmpeg ») "
            "puis rouvre le terminal."
        )
    return path


def convert_to_mp3(src: Path, dst: Path, bitrate: str = "192k"):
    """Convertit n'importe quel fichier audio en MP3 avec le débit choisi."""
    command = [
        find_ffmpeg(), "-y", "-loglevel", "error",
        "-i", str(src),
        "-vn",                       # ignore une éventuelle piste vidéo
        "-codec:a", "libmp3lame",
        "-b:a", bitrate,
        str(dst),
    ]
    # Sous Windows, évite qu'une fenêtre de console s'ouvre depuis l'interface graphique.
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    result = subprocess.run(command, capture_output=True, text=True, creationflags=flags)
    if result.returncode != 0:
        raise AudioError(f"Échec de la conversion ffmpeg : {result.stderr.strip()}")


def tag_mp3(path: Path, track: Track, cover: bytes = None):
    """Écrit titre, artiste, album, année, numéro de piste et pochette dans le MP3."""
    from mutagen.id3 import APIC, ID3, TALB, TDRC, TIT2, TPE1, TRCK, ID3NoHeaderError

    try:
        tags = ID3(str(path))
    except ID3NoHeaderError:
        tags = ID3()

    tags.add(TIT2(encoding=3, text=track.title))
    if track.artists:
        tags.add(TPE1(encoding=3, text=track.artists))
    if track.album:
        tags.add(TALB(encoding=3, text=track.album))
    if track.release_year:
        tags.add(TDRC(encoding=3, text=track.release_year))
    if track.track_number:
        tags.add(TRCK(encoding=3, text=str(track.track_number)))
    if cover:
        mime = "image/png" if cover[:4] == b"\x89PNG" else "image/jpeg"
        tags.add(APIC(encoding=3, mime=mime, type=3, desc="Cover", data=cover))

    # ID3 v2.3 : la version la mieux lue par l'Explorateur Windows et les vieux lecteurs.
    tags.save(str(path), v2_version=3)
