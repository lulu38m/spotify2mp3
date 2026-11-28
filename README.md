# Spotify → MP3

Petit outil en Python qui récupère les morceaux d'une playlist Spotify et crée un MP3 tagué
(titre, artiste, album, année, pochette) pour chacun. Il s'utilise avec une **interface graphique**
ou en **ligne de commande**.

## Fonctionnement

```
Playlist Spotify ──(API Web officielle)──► liste des morceaux (titre, artiste, durée, pochette)
                                                 │
                       pour chaque morceau       ▼
             recherche YouTube (yt-dlp) ──► calcul d'un score ──► meilleur résultat
                                                 │
                                                 ▼
             téléchargement de l'audio ──► conversion MP3 (ffmpeg) ──► tags ID3 (mutagen)
```

Spotify protège ses fichiers audio par DRM : le programme **ne télécharge rien depuis Spotify**,
il n'en lit que les informations. Il cherche ensuite l'audio sur YouTube.

### Choix du bon résultat YouTube (`spotify2mp3/youtube.py`)

Chaque résultat reçoit un score :

| Critère | Points |
|---|---|
| Mots du titre présents | jusqu'à +50 |
| Artiste principal présent | +25 |
| Durée à ±3 s / ±10 s / plus de 30 s d'écart | +25 / +15 / −30 |
| Mot suspect (live, remix, cover, slowed…) absent du titre d'origine | −30 par mot |
| Chaîne « Artiste - Topic » (audio officiel) | +10 |

Le meilleur score l'emporte s'il atteint au moins 40. Sinon, le morceau est marqué « Introuvable ».

## Organisation du code

| Fichier | Rôle |
|---|---|
| `main.py` | Point d'entrée : interface graphique sans argument, ligne de commande sinon |
| `spotify2mp3/spotify_api.py` | Connexion OAuth (PKCE) et lecture de la playlist |
| `spotify2mp3/sources.py` | Choix de la source : lien Spotify ou fichier `.txt` |
| `spotify2mp3/youtube.py` | Recherche, score et téléchargement |
| `spotify2mp3/audio.py` | Conversion MP3 et tags |
| `spotify2mp3/converter.py` | Enchaîne les étapes, utilisé par les deux interfaces |
| `spotify2mp3/cli.py` / `gui.py` | Ligne de commande / interface Tkinter |
| `tests/test_core.py` | Tests unitaires sans réseau |

## Installation

1. **Python 3.11 ou plus récent**. Ça marche encore avec 3.10, mais yt-dlp affiche un avertissement
   et finira par ne plus le prendre en charge.
2. **ffmpeg**. Sous Windows : `winget install Gyan.FFmpeg`, puis rouvrir le terminal.
3. Les dépendances, de préférence dans un environnement virtuel :

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Configurer Spotify (une seule fois)

1. Va sur https://developer.spotify.com/dashboard et clique **Create app**.
2. **Redirect URI** : `http://127.0.0.1:8888/callback` (Spotify n'accepte plus `localhost`).
3. Coche **Web API**, enregistre, puis copie le **Client ID**. Le client secret n'est pas nécessaire.
4. Renseigne ce Client ID dans l'interface (il est mémorisé dans `config.json`), avec
   `--client-id`, ou dans la variable d'environnement `SPOTIFY_CLIENT_ID`.
   Tu peux aussi copier `config.example.json` en `config.json` et le remplir.
   `config.json` est ignoré par Git : ton Client ID n'est jamais publié.

Limites de Spotify depuis 2026 :
- le compte qui crée l'application doit être **Premium** ;
- l'API ne donne le contenu que des playlists dont tu es **propriétaire ou collaborateur**.
  Pour une autre playlist, copie ses morceaux dans une playlist à toi.

Pas de compte Premium ? Utilise un fichier `.txt` (voir `exemples/playlist_demo.txt`).

## Utilisation

**Interface graphique :**

```powershell
python main.py
```

Colle le lien de la playlist, clique « 1. Charger les morceaux », puis « 2. Convertir en MP3 ».
La première fois, le navigateur s'ouvre pour autoriser l'application.

**Ligne de commande :**

```powershell
python main.py "https://open.spotify.com/playlist/XXXXXXXXXXXXXXXXXXXXXX"
python main.py "https://open.spotify.com/playlist/XXXX" -o C:\Musique --bitrate 320k
python main.py exemples\playlist_demo.txt --list
python main.py --help
```

Les MP3 sont créés dans `musique/<nom de la playlist>/`. Les morceaux déjà présents sont ignorés,
ce qui permet de relancer la conversion après une interruption.

**Tests :**

```powershell
python -m unittest -v
```

## Problèmes fréquents

- **Erreur YouTube ou « Sign in to confirm »** : mets yt-dlp à jour (`pip install -U yt-dlp`).
  YouTube change souvent, et les versions récentes de yt-dlp peuvent demander un runtime
  JavaScript comme Deno (`winget install DenoLand.Deno`).
- **403 Spotify** : la playlist ne t'appartient pas, ou ton compte n'est pas ajouté dans
  « User Management » du dashboard.
- **ffmpeg introuvable** : installe-le, puis ferme et rouvre le terminal.

## Aspects légaux

Télécharger de la musique protégée par le droit d'auteur sans autorisation est interdit en France
(contrefaçon) et va contre les conditions d'utilisation de YouTube. Ce projet a un but pédagogique.
Pour les démonstrations, utilise des morceaux libres de droits (Creative Commons, domaine public)
et ne redistribue jamais les fichiers obtenus.
