"""Structures de données partagées par tout le projet."""

import re
from dataclasses import dataclass, field


def safe_filename(name: str, max_len: int = 150) -> str:
    """Retire les caractères interdits dans les noms de fichiers Windows/Linux/macOS."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    return name[:max_len].rstrip(" .") or "sans_titre"


@dataclass
class Track:
    """Un morceau, tel qu'on le lit dans la playlist."""

    title: str
    artists: list = field(default_factory=list)
    album: str = ""
    duration_ms: int = 0  # 0 = durée inconnue (ex. morceau lu depuis un fichier texte)
    cover_url: str = ""
    track_number: int = 0
    release_year: str = ""

    @property
    def artist(self) -> str:
        """Tous les artistes, séparés par des virgules."""
        return ", ".join(self.artists)

    @property
    def main_artist(self) -> str:
        return self.artists[0] if self.artists else ""

    @property
    def duration_s(self) -> float:
        return self.duration_ms / 1000

    @property
    def search_query(self) -> str:
        """Texte utilisé pour chercher le morceau sur YouTube."""
        if self.main_artist:
            return f"{self.main_artist} - {self.title}"
        return self.title

    def filename(self) -> str:
        """Nom du fichier MP3 final, ex. « Daft Punk - One More Time.mp3 »."""
        base = f"{self.artist} - {self.title}" if self.artists else self.title
        return safe_filename(base) + ".mp3"

    def duration_str(self) -> str:
        if not self.duration_ms:
            return "?"
        total = round(self.duration_s)
        return f"{total // 60}:{total % 60:02d}"
