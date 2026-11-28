"""spotify2mp3 : convertit une playlist Spotify en fichiers MP3 tagués.

Étapes :
  1. spotify_api  -> lit la liste des morceaux via l'API officielle de Spotify
  2. youtube      -> cherche chaque morceau sur YouTube et choisit le meilleur résultat
  3. audio        -> convertit en MP3 avec ffmpeg et ajoute les tags (titre, artiste, pochette)
  4. converter    -> enchaîne les étapes pour toute la playlist
"""

__version__ = "1.0.0"
