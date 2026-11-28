"""Lecture d'une playlist Apple Music via l'API officielle (Apple Music API / MusicKit).

L'API demande un « developer token » : un jeton JWT signé avec une clé MusicKit (.p8).
Pour obtenir cette clé, il faut un compte Apple Developer Program (payant).
Deux façons de le fournir :
  - un jeton déjà généré (option --apple-token, variable APPLE_MUSIC_TOKEN, ou config.json) ;
  - la clé elle-même (apple_team_id + apple_key_id + apple_key_path dans config.json) :
    le jeton est alors généré automatiquement (nécessite « pip install pyjwt cryptography »).

Sans compte développeur : exporte la playlist depuis l'app Musique / iTunes
(Fichier > Bibliothèque > Exporter la playlist, format texte) et donne le fichier .txt.

Seules les playlists publiques sont lisibles avec ce jeton : les playlists éditoriales
d'Apple et les playlists d'utilisateurs partagées (lien « pl.u-... »).
"""

import re
import time
from pathlib import Path

import requests

from .models import Track

API_ROOT = "https://api.music.apple.com"
API_URL = API_ROOT + "/v1"
COVER_SIZE = 600

# ex. https://music.apple.com/fr/playlist/ma-playlist/pl.u-AbCdEf123
_PLAYLIST_RE = re.compile(r"music\.apple\.com/([a-z]{2})/playlist/(?:[^/?#]+/)?(pl\.[A-Za-z0-9._-]+)")


class AppleMusicError(Exception):
    """Erreur compréhensible à afficher à l'utilisateur."""


def is_apple_music_url(text: str) -> bool:
    return "music.apple.com" in text


def parse_playlist_url(url: str):
    """Renvoie (storefront, id_playlist), ex. ("fr", "pl.u-AbCdEf123")."""
    match = _PLAYLIST_RE.search(url.strip())
    if not match:
        raise ValueError(f"Lien de playlist Apple Music invalide : {url!r}")
    return match.group(1), match.group(2)


def parse_song(resource: dict):
    """Transforme une ressource « songs » de l'API en Track (ou None)."""
    if resource.get("type") != "songs":
        return None  # clip vidéo, morceau indisponible...
    attrs = resource.get("attributes") or {}
    title = attrs.get("name")
    if not title:
        return None
    artwork = (attrs.get("artwork") or {}).get("url", "")
    return Track(
        title=title,
        # Apple donne un seul texte pour tous les artistes, ex. « Lady Gaga & Beyoncé ».
        artists=[attrs["artistName"]] if attrs.get("artistName") else [],
        album=attrs.get("albumName") or "",
        duration_ms=attrs.get("durationInMillis") or 0,
        cover_url=artwork.replace("{w}", str(COVER_SIZE)).replace("{h}", str(COVER_SIZE)),
        track_number=attrs.get("trackNumber") or 0,
        release_year=(attrs.get("releaseDate") or "")[:4],
    )


def make_developer_token(team_id: str, key_id: str, key_path, valid_days: int = 30) -> str:
    """Génère un developer token à partir de la clé MusicKit (.p8)."""
    try:
        import jwt  # paquet « pyjwt »
    except ImportError as exc:
        raise AppleMusicError(
            "Pour générer le jeton Apple Music : pip install pyjwt cryptography"
        ) from exc
    now = int(time.time())
    private_key = Path(key_path).read_text(encoding="utf-8")
    return jwt.encode(
        {"iss": team_id, "iat": now, "exp": now + valid_days * 86400},
        private_key, algorithm="ES256", headers={"kid": key_id},
    )


def token_from_config(config: dict) -> str:
    if config.get("apple_developer_token"):
        return config["apple_developer_token"]
    keys = ("apple_team_id", "apple_key_id", "apple_key_path")
    if all(config.get(k) for k in keys):
        return make_developer_token(*(config[k] for k in keys))
    raise AppleMusicError(
        "Jeton Apple Music manquant. Il faut un compte Apple Developer (voir README), "
        "ou exporte la playlist depuis l'app Musique / iTunes en fichier .txt."
    )


class AppleMusicClient:
    def __init__(self, developer_token: str):
        self.headers = {"Authorization": f"Bearer {developer_token.strip()}"}

    def _get(self, url: str, params=None) -> dict:
        for _ in range(5):
            response = requests.get(url, params=params, headers=self.headers, timeout=20)
            if response.status_code == 429:
                time.sleep(int(response.headers.get("Retry-After", 2)))
                continue
            if response.status_code in (401, 403):
                raise AppleMusicError("Jeton Apple Music refusé : il est invalide ou expiré.")
            if response.status_code == 404:
                raise AppleMusicError(
                    "Playlist Apple Music introuvable. Vérifie le lien, et que la playlist "
                    "est bien publique (bouton Partager > Copier le lien)."
                )
            if not response.ok:
                raise AppleMusicError(f"Erreur API Apple Music {response.status_code} : {response.text}")
            return response.json()
        raise AppleMusicError("Apple Music ne répond pas (trop de tentatives).")

    def get_playlist(self, url: str):
        """Renvoie (nom_de_la_playlist, liste_de_Track)."""
        storefront, playlist_id = parse_playlist_url(url)
        base = f"{API_URL}/catalog/{storefront}/playlists/{playlist_id}"
        meta = self._get(base)
        data = meta.get("data") or [{}]
        name = (data[0].get("attributes") or {}).get("name") or playlist_id

        tracks = []
        next_url, params = f"{base}/tracks", {"limit": 100}
        while next_url:  # l'API renvoie les morceaux par pages de 100
            page = self._get(next_url, params=params)
            params = None  # le lien "next" contient déjà la position
            for resource in page.get("data", []):
                track = parse_song(resource)
                if track:
                    tracks.append(track)
            nxt = page.get("next")
            next_url = API_ROOT + nxt if nxt else None
        return name, tracks
