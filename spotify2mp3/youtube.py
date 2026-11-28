"""Recherche d'un morceau sur YouTube et choix du meilleur résultat.

C'est la partie « intelligente » du projet : on compare chaque résultat au morceau
attendu (mots du titre, artiste, durée, mots suspects comme « live » ou « remix »)
et on lui donne un score. Le meilleur score gagne.
"""

import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .models import Track

# Mots qui signalent souvent une mauvaise version du morceau.
SUSPICIOUS_WORDS = [
    "live", "cover", "remix", "karaoke", "instrumental", "8d", "slowed", "reverb",
    "sped up", "nightcore", "reaction", "acoustic", "extended", "1 hour", "loop",
]


@dataclass
class Candidate:
    """Un résultat de recherche YouTube."""

    video_id: str
    title: str
    channel: str = ""
    duration: float = 0  # secondes (0 = inconnue)

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.video_id}"


def normalize(text: str) -> str:
    """Minuscules, sans accents ni ponctuation : « Beyoncé! » -> « beyonce »."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = "".join(c if c.isalnum() else " " for c in text)
    return " ".join(text.split())


def _contains_phrase(haystack: str, phrase: str) -> bool:
    return f" {phrase} " in f" {haystack} "


def score_candidate(track: Track, cand: Candidate) -> float:
    """Note de 0 à ~110 : plus c'est haut, plus le résultat ressemble au morceau."""
    text = normalize(f"{cand.title} {cand.channel}")
    score = 0.0

    # 1) Les mots du titre sont-ils présents ? (jusqu'à 50 points)
    title_words = normalize(track.title).split()
    if title_words:
        found = sum(_contains_phrase(text, w) for w in title_words)
        score += 50 * found / len(title_words)

    # 2) L'artiste principal est-il mentionné ? (25 points)
    if track.main_artist and _contains_phrase(text, normalize(track.main_artist)):
        score += 25

    # 3) La durée correspond-elle ? (de +25 à -30 points)
    if track.duration_ms and cand.duration:
        diff = abs(track.duration_s - cand.duration)
        if diff <= 3:
            score += 25
        elif diff <= 10:
            score += 15
        elif diff <= 30:
            score += 0
        else:
            score -= 30

    # 4) Pénalité pour les versions live/remix/... sauf si le titre original les contient
    original = normalize(f"{track.title} {track.album}")
    for word in SUSPICIOUS_WORDS:
        if _contains_phrase(text, word) and not _contains_phrase(original, word):
            score -= 30

    # 5) Petits bonus : chaînes « Artiste - Topic » (audio officiel généré par YouTube)
    if cand.channel.endswith(" - Topic"):
        score += 10
    elif "official" in text or "officiel" in text:
        score += 5

    return score


def best_match(track: Track, candidates, min_score: float = 40.0):
    """Renvoie le meilleur Candidate, ou None si aucun n'est assez ressemblant."""
    scored = sorted(((score_candidate(track, c), c) for c in candidates),
                    key=lambda pair: pair[0], reverse=True)
    if scored and scored[0][0] >= min_score:
        return scored[0][1]
    return None


# --------------------------------------------------------------------------- #
# Fonctions qui utilisent le réseau (via la bibliothèque yt-dlp)
# --------------------------------------------------------------------------- #

def search(track: Track, max_results: int = 6):
    """Cherche le morceau sur YouTube et renvoie une liste de Candidate."""
    from yt_dlp import YoutubeDL  # import ici : les tests n'en ont pas besoin

    options = {"quiet": True, "no_warnings": True, "skip_download": True,
               "extract_flat": True}
    query = f"ytsearch{max_results}:{track.search_query} audio"
    with YoutubeDL(options) as ydl:
        info = ydl.extract_info(query, download=False)

    candidates = []
    for entry in info.get("entries") or []:
        if not entry or not entry.get("id"):
            continue
        candidates.append(Candidate(
            video_id=entry["id"],
            title=entry.get("title") or "",
            channel=entry.get("channel") or entry.get("uploader") or "",
            duration=entry.get("duration") or 0,
        ))
    return candidates


def download_audio(cand: Candidate, dest_dir: Path, basename: str = "audio") -> Path:
    """Télécharge la meilleure piste audio de la vidéo et renvoie le chemin du fichier."""
    from yt_dlp import YoutubeDL

    options = {
        "format": "bestaudio/best",
        "outtmpl": str(Path(dest_dir) / f"{basename}.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,
    }
    with YoutubeDL(options) as ydl:
        info = ydl.extract_info(cand.url, download=True)
        return Path(ydl.prepare_filename(info))
