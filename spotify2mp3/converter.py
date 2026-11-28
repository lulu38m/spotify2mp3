"""Enchaîne recherche -> téléchargement -> conversion -> tags pour chaque morceau.

Cette classe ne fait aucun affichage elle-même : elle appelle des fonctions
« callback ». Ainsi la ligne de commande et l'interface graphique peuvent
réutiliser exactement le même code.
"""

import tempfile
from dataclasses import dataclass
from pathlib import Path

import requests

from . import audio, youtube
from .models import Track, safe_filename

OK, SKIPPED, NOT_FOUND, ERROR = "OK", "Déjà présent", "Introuvable", "Erreur"


@dataclass
class Options:
    output_dir: Path = Path("musique")
    bitrate: str = "192k"
    overwrite: bool = False
    min_score: float = 40.0


@dataclass
class Result:
    track: Track
    status: str
    path: Path = None
    message: str = ""


class Converter:
    def __init__(self, options: Options, log=print, on_start=None, on_result=None,
                 should_stop=lambda: False):
        self.options = options
        self.log = log
        self.on_start = on_start or (lambda index, track: None)
        self.on_result = on_result or (lambda index, result: None)
        self.should_stop = should_stop

    def convert_all(self, playlist_name: str, tracks):
        folder = Path(self.options.output_dir) / safe_filename(playlist_name)
        folder.mkdir(parents=True, exist_ok=True)
        self.log(f"Dossier de sortie : {folder.resolve()}")

        results = []
        for index, track in enumerate(tracks):
            if self.should_stop():
                self.log("Arrêt demandé.")
                break
            self.on_start(index, track)
            self.log(f"[{index + 1}/{len(tracks)}] {track.search_query}")
            result = self.convert_one(track, folder)
            if result.message:
                self.log(f"    {result.status} : {result.message}")
            else:
                self.log(f"    {result.status}")
            self.on_result(index, result)
            results.append(result)
        return results

    def convert_one(self, track: Track, folder: Path) -> Result:
        destination = folder / track.filename()
        if destination.exists() and not self.options.overwrite:
            return Result(track, SKIPPED, destination)
        try:
            candidates = youtube.search(track)
            best = youtube.best_match(track, candidates, self.options.min_score)
            if best is None:
                return Result(track, NOT_FOUND, message="aucun résultat assez proche")

            with tempfile.TemporaryDirectory() as tmp:
                downloaded = youtube.download_audio(best, Path(tmp))
                audio.convert_to_mp3(downloaded, destination, self.options.bitrate)

            audio.tag_mp3(destination, track, self._download_cover(track))
            return Result(track, OK, destination, message=f"source : {best.title}")
        except Exception as exc:  # on continue avec le morceau suivant
            if destination.exists():
                destination.unlink(missing_ok=True)  # pas de fichier à moitié écrit
            return Result(track, ERROR, message=str(exc))

    @staticmethod
    def _download_cover(track: Track):
        if not track.cover_url:
            return None
        try:
            response = requests.get(track.cover_url, timeout=15)
            return response.content if response.ok else None
        except requests.RequestException:
            return None


def summary(results) -> str:
    counts = {}
    for r in results:
        counts[r.status] = counts.get(r.status, 0) + 1
    return ", ".join(f"{status} : {n}" for status, n in counts.items()) or "aucun morceau"
