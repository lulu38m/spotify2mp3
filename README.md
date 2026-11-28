# Spotify / Apple Music → MP3

Petit outil en Python qui récupère les morceaux d'une playlist **Spotify** ou **Apple Music** et
crée un MP3 tagué (titre, artiste, album, année, pochette) pour chacun. Il s'utilise avec une
**interface graphique** ou en **ligne de commande**.

Sources acceptées (détectées automatiquement) :

| Source | Exemple | Ce qu'il faut |
|---|---|---|
| Lien Spotify | `https://open.spotify.com/playlist/...` | Client ID Spotify (gratuit, compte Premium) |
| Lien Apple Music | `https://music.apple.com/fr/playlist/nom/pl.u-...` | Developer token Apple (compte Apple Developer) |
| Export Musique / iTunes | `Ma playlist.txt` | Rien |
| Liste texte | `exemples/playlist_demo.txt` | Rien |

## Fonctionnement

```
Playlist Spotify / Apple Music ──(API officielle)──► liste des morceaux (titre, artiste, durée…)
                                                 │
                       pour chaque morceau       ▼
             recherche YouTube (yt-dlp) ──► calcul d'un score ──► meilleur résultat
                                                 │
                                                 ▼
             téléchargement de l'audio ──► conversion MP3 (ffmpeg) ──► tags ID3 (mutagen)
```

Spotify et Apple Music protègent leurs fichiers audio par DRM : le programme **ne télécharge rien
depuis ces services**, il n'en lit que les informations. Il cherche ensuite l'audio sur YouTube.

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
| `spotify2mp3/spotify_api.py` | Spotify : connexion OAuth (PKCE) et lecture de la playlist |
| `spotify2mp3/apple_music.py` | Apple Music : developer token et lecture de la playlist |
| `spotify2mp3/sources.py` | Détection de la source, lecture des fichiers `.txt` et des exports Musique/iTunes |
| `spotify2mp3/youtube.py` | Recherche, score et téléchargement |
| `spotify2mp3/audio.py` | Conversion MP3 et tags |
| `spotify2mp3/converter.py` | Enchaîne les étapes, utilisé par les deux interfaces |
| `spotify2mp3/cli.py` / `gui.py` | Ligne de commande / interface Tkinter |
| `tests/` | Tests unitaires sans réseau |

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

## Apple Music

### Option 1 : exporter la playlist (gratuit, recommandé)

1. Dans l'app **Musique** (Mac) ou **iTunes** (Windows), sélectionne la playlist dans la barre latérale.
2. **Fichier > Bibliothèque > Exporter la playlist…**, format **Texte Unicode** (`.txt`).
3. Donne ce fichier au programme, avec le bouton « Fichier... » ou `python main.py "Ma playlist.txt"`.

Le programme reconnaît ce format tout seul, en anglais comme en français, et récupère titre,
artiste, album, durée et année.

### Option 2 : lien de playlist (API Apple Music)

L'API d'Apple exige un **developer token**, signé avec une clé MusicKit. Il faut pour ça un compte
**Apple Developer Program** (payant).

1. Sur https://developer.apple.com/account : **Certificates, Identifiers & Profiles > Identifiers**,
   crée un **Media ID** avec MusicKit activé.
2. Dans **Keys**, crée une clé avec **Media Services (MusicKit)** et télécharge le fichier `.p8`.
   Note le **Key ID**, ainsi que ton **Team ID** (affiché en haut à droite du compte).
3. Dans `config.json` (voir `config.example.json`), renseigne soit :
   - `apple_team_id`, `apple_key_id` et `apple_key_path` (chemin du `.p8`), puis
     `pip install pyjwt cryptography` : le jeton est généré automatiquement ;
   - soit directement `apple_developer_token`, si tu as déjà un jeton. Il peut aussi être collé
     dans l'interface, passé avec `--apple-token` ou mis dans la variable `APPLE_MUSIC_TOKEN`.
4. Dans Apple Music, sur la playlist : **Partager > Copier le lien**.

La playlist doit être **publique** : une playlist d'Apple, ou une playlist d'utilisateur partagée
(lien en `pl.u-...`). `config.json` et les fichiers `.p8` sont ignorés par Git, ils ne sont
jamais publiés.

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
python main.py "https://music.apple.com/fr/playlist/ma-playlist/pl.u-XXXX" --list
python main.py "Ma playlist.txt"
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
- **Jeton Apple Music refusé** : le jeton est expiré (30 jours par défaut) ou mal copié.
  Avec la clé `.p8` configurée, un nouveau jeton est généré à chaque lancement.
- **Playlist Apple Music introuvable** : la playlist n'est pas publique, ou le lien n'est pas
  un lien de playlist. Utilise plutôt l'export `.txt`.
- **ffmpeg introuvable** : installe-le, puis ferme et rouvre le terminal.

## Aspects légaux

Télécharger de la musique protégée par le droit d'auteur sans autorisation est interdit en France
(contrefaçon) et va contre les conditions d'utilisation de YouTube, Spotify et Apple Music. Ce projet a un but pédagogique.
Pour les démonstrations, utilise des morceaux libres de droits (Creative Commons, domaine public)
et ne redistribue jamais les fichiers obtenus.
