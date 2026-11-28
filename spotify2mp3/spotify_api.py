"""Lecture d'une playlist via l'API Web officielle de Spotify.

Authentification : « Authorization Code + PKCE ».
  - Pas besoin de client secret, seulement du Client ID de ton application Spotify.
  - Au premier lancement, le navigateur s'ouvre pour que tu autorises l'application,
    puis Spotify redirige vers un mini serveur web local (http://127.0.0.1:8888/callback).
  - Le jeton est mis en cache pour ne pas devoir se reconnecter à chaque fois.

Depuis février 2026, Spotify ne renvoie le contenu d'une playlist que si l'utilisateur
connecté en est le propriétaire ou un collaborateur.
"""

import base64
import hashlib
import json
import re
import secrets
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import requests

from .models import Track

AUTH_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"
API_URL = "https://api.spotify.com/v1"
SCOPES = "playlist-read-private playlist-read-collaborative"
DEFAULT_REDIRECT_URI = "http://127.0.0.1:8888/callback"
DEFAULT_CACHE = Path.home() / ".spotify2mp3_token.json"


class SpotifyError(Exception):
    """Erreur compréhensible à afficher à l'utilisateur."""


# --------------------------------------------------------------------------- #
# Fonctions utilitaires (sans réseau, donc faciles à tester)
# --------------------------------------------------------------------------- #

_PLAYLIST_RE = re.compile(r"playlist[/:]([A-Za-z0-9]{22})")


def extract_playlist_id(url_or_id: str) -> str:
    """Accepte un lien, une URI « spotify:playlist:... » ou directement l'ID."""
    text = url_or_id.strip()
    match = _PLAYLIST_RE.search(text)
    if match:
        return match.group(1)
    if re.fullmatch(r"[A-Za-z0-9]{22}", text):
        return text
    raise ValueError(f"Lien de playlist Spotify invalide : {url_or_id!r}")


def parse_playlist_entry(entry: dict):
    """Transforme une entrée de playlist renvoyée par l'API en Track (ou None)."""
    # Depuis 2026 le morceau est sous la clé "item" ; "track" = ancien format.
    data = entry.get("item") or entry.get("track")
    if not data or data.get("type", "track") != "track":
        return None  # épisode de podcast ou morceau supprimé
    title = data.get("name")
    if not title:
        return None

    album = data.get("album") or {}
    images = album.get("images") or []
    return Track(
        title=title,
        artists=[a["name"] for a in data.get("artists") or [] if a.get("name")],
        album=album.get("name") or "",
        duration_ms=data.get("duration_ms") or 0,
        cover_url=images[0]["url"] if images else "",  # la 1re image est la plus grande
        track_number=data.get("track_number") or 0,
        release_year=(album.get("release_date") or "")[:4],
    )


def _make_pkce_pair():
    """Génère le « code_verifier » secret et son empreinte « code_challenge »."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


class _CallbackHandler(BaseHTTPRequestHandler):
    """Reçoit la redirection de Spotify après que l'utilisateur a cliqué « Accepter »."""

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != self.server.expected_path:
            self.send_response(404)
            self.end_headers()
            return
        query = urllib.parse.parse_qs(parsed.query)
        self.server.result = {key: values[0] for key, values in query.items()}
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        message = "Connexion réussie" if "code" in self.server.result else "Connexion refusée"
        self.wfile.write(
            f"<h2>{message}</h2><p>Tu peux fermer cet onglet et revenir à l'application.</p>"
            .encode("utf-8")
        )

    def log_message(self, *args):  # pas de logs HTTP dans la console
        pass


# --------------------------------------------------------------------------- #
# Client API
# --------------------------------------------------------------------------- #

class SpotifyClient:
    def __init__(self, client_id: str, redirect_uri: str = DEFAULT_REDIRECT_URI,
                 cache_path: Path = DEFAULT_CACHE, log=print):
        if not client_id:
            raise SpotifyError(
                "Client ID Spotify manquant. Crée une application sur "
                "https://developer.spotify.com/dashboard (voir README)."
            )
        self.client_id = client_id.strip()
        self.redirect_uri = redirect_uri
        self.cache_path = Path(cache_path)
        self.log = log
        self._token = None

    # ---------- Authentification ----------

    def authenticate(self, timeout_s: int = 180):
        cached = self._load_cache()
        if cached:
            self._token = cached
            if cached["expires_at"] > time.time() + 60:
                return
            try:
                self._refresh()
                return
            except SpotifyError:
                self.log("Session expirée, nouvelle connexion nécessaire.")
        self._authorize_in_browser(timeout_s)

    def _authorize_in_browser(self, timeout_s: int):
        verifier, challenge = _make_pkce_pair()
        state = secrets.token_urlsafe(16)  # protège contre les attaques CSRF
        url = AUTH_URL + "?" + urllib.parse.urlencode({
            "client_id": self.client_id,
            "response_type": "code",
            "redirect_uri": self.redirect_uri,
            "scope": SCOPES,
            "code_challenge_method": "S256",
            "code_challenge": challenge,
            "state": state,
        })

        redirect = urllib.parse.urlparse(self.redirect_uri)
        try:
            server = HTTPServer((redirect.hostname, redirect.port or 80), _CallbackHandler)
        except OSError as exc:
            raise SpotifyError(f"Impossible d'ouvrir le port {redirect.port} : {exc}") from exc
        server.expected_path = redirect.path or "/"
        server.result = None
        server.timeout = 1

        self.log("Ouverture du navigateur pour se connecter à Spotify...")
        self.log(f"(Si rien ne s'ouvre, copie ce lien : {url})")
        webbrowser.open(url)

        deadline = time.time() + timeout_s
        try:
            while server.result is None and time.time() < deadline:
                server.handle_request()
        finally:
            server.server_close()

        result = server.result
        if result is None:
            raise SpotifyError("Délai dépassé : la connexion Spotify n'a pas été validée.")
        if result.get("state") != state:
            raise SpotifyError("Réponse Spotify invalide (state différent).")
        if "error" in result:
            raise SpotifyError(f"Connexion refusée par Spotify : {result['error']}")

        self._request_token({
            "grant_type": "authorization_code",
            "code": result["code"],
            "redirect_uri": self.redirect_uri,
            "client_id": self.client_id,
            "code_verifier": verifier,
        })
        self.log("Connecté à Spotify.")

    def _refresh(self):
        if not self._token or not self._token.get("refresh_token"):
            raise SpotifyError("Aucun refresh token disponible.")
        self._request_token({
            "grant_type": "refresh_token",
            "refresh_token": self._token["refresh_token"],
            "client_id": self.client_id,
        })

    def _request_token(self, data: dict):
        response = requests.post(TOKEN_URL, data=data, timeout=20)
        if response.status_code != 200:
            raise SpotifyError(f"Erreur d'authentification Spotify : {response.text}")
        payload = response.json()
        old_refresh = (self._token or {}).get("refresh_token")
        self._token = {
            "client_id": self.client_id,
            "access_token": payload["access_token"],
            # Spotify ne renvoie pas toujours un nouveau refresh token : on garde l'ancien.
            "refresh_token": payload.get("refresh_token", old_refresh),
            "expires_at": time.time() + payload.get("expires_in", 3600),
        }
        self._save_cache()

    def _load_cache(self):
        try:
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if data.get("client_id") == self.client_id else None

    def _save_cache(self):
        try:
            self.cache_path.write_text(json.dumps(self._token), encoding="utf-8")
        except OSError:
            pass  # pas grave : il faudra juste se reconnecter la prochaine fois

    # ---------- Appels API ----------

    def _get(self, url: str, params=None) -> dict:
        if self._token is None:
            self.authenticate()
        for attempt in range(5):
            response = requests.get(
                url, params=params, timeout=20,
                headers={"Authorization": f"Bearer {self._token['access_token']}"},
            )
            if response.status_code == 429:  # trop de requêtes : on attend
                time.sleep(int(response.headers.get("Retry-After", 2)))
                continue
            if response.status_code == 401 and attempt == 0:  # jeton expiré
                self._refresh()
                continue
            if response.status_code == 403:
                raise SpotifyError(
                    "Accès refusé (403). Spotify ne donne le contenu que des playlists dont "
                    "tu es propriétaire ou collaborateur. Astuce : copie la playlist dans ton "
                    "compte, ou ajoute ton compte dans « User Management » du dashboard."
                )
            if response.status_code == 404:
                raise SpotifyError("Playlist introuvable (404). Vérifie le lien.")
            if not response.ok:
                raise SpotifyError(f"Erreur API Spotify {response.status_code} : {response.text}")
            return response.json()
        raise SpotifyError("Spotify ne répond pas (trop de tentatives).")

    def get_playlist(self, url_or_id: str):
        """Renvoie (nom_de_la_playlist, liste_de_Track)."""
        playlist_id = extract_playlist_id(url_or_id)
        meta = self._get(f"{API_URL}/playlists/{playlist_id}", params={"fields": "name"})
        name = meta.get("name") or playlist_id

        tracks = []
        url = f"{API_URL}/playlists/{playlist_id}/items"
        params = {"limit": 50, "additional_types": "track"}
        while url:  # l'API renvoie les morceaux par pages de 50 maximum
            page = self._get(url, params=params)
            params = None  # le lien "next" contient déjà les paramètres
            for entry in page.get("items", []):
                track = parse_playlist_entry(entry)
                if track:
                    tracks.append(track)
            url = page.get("next")
        return name, tracks
