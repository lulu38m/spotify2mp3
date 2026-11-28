"""Tests Apple Music et exports Musique / iTunes (sans réseau)."""

import tempfile
import unittest
from pathlib import Path

from spotify2mp3.apple_music import (AppleMusicError, is_apple_music_url, parse_playlist_url,
                                     parse_song, token_from_config)
from spotify2mp3.sources import detect_source, load_text_file, parse_music_export


class TestAppleMusic(unittest.TestCase):
    def test_parse_playlist_url(self):
        self.assertEqual(
            parse_playlist_url("https://music.apple.com/fr/playlist/running/pl.u-AbC123xyz?l=en"),
            ("fr", "pl.u-AbC123xyz"))
        self.assertEqual(
            parse_playlist_url("https://music.apple.com/us/playlist/pl.f4d106fed2bd41149aaacabb233eb5eb"),
            ("us", "pl.f4d106fed2bd41149aaacabb233eb5eb"))
        with self.assertRaises(ValueError):
            parse_playlist_url("https://music.apple.com/fr/album/thriller/269572838")

    def test_detect_source(self):
        self.assertTrue(is_apple_music_url("https://music.apple.com/fr/playlist/x/pl.u-1"))
        self.assertEqual(detect_source("https://music.apple.com/fr/playlist/x/pl.u-1"), "apple")
        self.assertEqual(detect_source("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"),
                         "spotify")

    def test_parse_song(self):
        song = {"type": "songs", "attributes": {
            "name": "Telephone", "artistName": "Lady Gaga & Beyoncé", "albumName": "The Fame Monster",
            "durationInMillis": 220_000, "trackNumber": 6, "releaseDate": "2009-11-18",
            "artwork": {"url": "https://is1.mzstatic.com/image/{w}x{h}bb.jpg"}}}
        t = parse_song(song)
        self.assertEqual((t.title, t.artist, t.release_year), ("Telephone", "Lady Gaga & Beyoncé", "2009"))
        self.assertEqual(t.cover_url, "https://is1.mzstatic.com/image/600x600bb.jpg")
        self.assertIsNone(parse_song({"type": "music-videos", "attributes": {"name": "x"}}))

    def test_missing_token(self):
        with self.assertRaises(AppleMusicError):
            token_from_config({})
        self.assertEqual(token_from_config({"apple_developer_token": "abc"}), "abc")


class TestMusicExport(unittest.TestCase):
    HEADER_FR = "Nom\tArtiste\tCompositeur\tAlbum\tGroupement\tGenre\tTaille\tDurée\tAnnée\tN° de piste"

    def test_parse_french_export(self):
        lines = [self.HEADER_FR,
                 "Beat It\tMichael Jackson\t\tThriller\t\tPop\t7000000\t258\t1982\t5",
                 "\t\t\t\t\t\t\t\t\t"]
        tracks = parse_music_export(lines)
        self.assertEqual(len(tracks), 1)
        t = tracks[0]
        self.assertEqual((t.title, t.artist, t.album), ("Beat It", "Michael Jackson", "Thriller"))
        self.assertEqual((t.duration_ms, t.release_year, t.track_number), (258_000, "1982", 5))

    def test_not_an_export(self):
        self.assertIsNone(parse_music_export(["Daft Punk - One More Time"]))

    def test_load_utf16_export_with_mac_line_endings(self):
        content = "Name\tArtist\tAlbum\tTime\rHier encore\tCharles Aznavour\tHier encore\t3:05\r"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Ma playlist.txt"
            path.write_bytes(content.encode("utf-16"))  # avec BOM, comme l'app Musique
            name, tracks = load_text_file(path)
        self.assertEqual(name, "Ma playlist")
        self.assertEqual(tracks[0].main_artist, "Charles Aznavour")
        self.assertEqual(tracks[0].duration_ms, 185_000)


if __name__ == "__main__":
    unittest.main()
