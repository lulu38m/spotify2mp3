"""Tests unitaires (sans réseau). Lancer avec : python -m unittest -v"""

import tempfile
import unittest
from pathlib import Path

from spotify2mp3.models import Track, safe_filename
from spotify2mp3.sources import load_text_file, parse_text_line
from spotify2mp3.spotify_api import _make_pkce_pair, extract_playlist_id, parse_playlist_entry
from spotify2mp3.youtube import Candidate, best_match, normalize, score_candidate

PID = "37i9dQZF1DXcBWIGoYBM5M"


class TestModels(unittest.TestCase):
    def test_safe_filename(self):
        self.assertEqual(safe_filename('AC/DC: "Back" <In> Black?'), "AC_DC_ _Back_ _In_ Black_")
        self.assertEqual(safe_filename("   ..."), "sans_titre")

    def test_filename_and_duration(self):
        t = Track("One More Time", ["Daft Punk"], duration_ms=320_357)
        self.assertEqual(t.filename(), "Daft Punk - One More Time.mp3")
        self.assertEqual(t.duration_str(), "5:20")
        self.assertEqual(Track("x").duration_str(), "?")


class TestSpotify(unittest.TestCase):
    def test_extract_playlist_id(self):
        for text in [
            f"https://open.spotify.com/playlist/{PID}?si=abc123",
            f"https://open.spotify.com/intl-fr/playlist/{PID}",
            f"spotify:playlist:{PID}",
            PID,
        ]:
            self.assertEqual(extract_playlist_id(text), PID)
        with self.assertRaises(ValueError):
            extract_playlist_id("https://open.spotify.com/album/123")

    def _entry(self, key="item", **extra):
        data = {"type": "track", "name": "Get Lucky", "duration_ms": 248_000, "track_number": 8,
                "artists": [{"name": "Daft Punk"}, {"name": "Pharrell Williams"}],
                "album": {"name": "Random Access Memories", "release_date": "2013-05-17",
                          "images": [{"url": "https://img/big.jpg"}, {"url": "https://img/small.jpg"}]}}
        data.update(extra)
        return {key: data}

    def test_parse_entry_new_and_old_format(self):
        for key in ("item", "track"):
            t = parse_playlist_entry(self._entry(key))
            self.assertEqual(t.title, "Get Lucky")
            self.assertEqual(t.artist, "Daft Punk, Pharrell Williams")
            self.assertEqual(t.release_year, "2013")
            self.assertEqual(t.cover_url, "https://img/big.jpg")

    def test_parse_entry_ignores_podcasts_and_empty(self):
        self.assertIsNone(parse_playlist_entry(self._entry(type="episode")))
        self.assertIsNone(parse_playlist_entry({"item": None}))

    def test_pkce_pair(self):
        verifier, challenge = _make_pkce_pair()
        self.assertTrue(43 <= len(verifier) <= 128)
        self.assertNotIn("=", challenge)


class TestMatching(unittest.TestCase):
    track = Track("Get Lucky", ["Daft Punk"], duration_ms=248_000)

    def test_normalize(self):
        self.assertEqual(normalize("Beyoncé - HALO (Official)!"), "beyonce halo official")

    def test_prefers_right_version(self):
        good = Candidate("a", "Get Lucky", "Daft Punk - Topic", 249)
        live = Candidate("b", "Daft Punk - Get Lucky (Live)", "Fan", 300)
        other = Candidate("c", "Random song", "Someone", 248)
        self.assertGreater(score_candidate(self.track, good), score_candidate(self.track, live))
        self.assertIs(best_match(self.track, [other, live, good]), good)

    def test_remix_allowed_if_in_title(self):
        remix = Track("Get Lucky (Remix)", ["Daft Punk"])
        cand = Candidate("a", "Daft Punk - Get Lucky (Remix)", "x", 0)
        self.assertIsNotNone(best_match(remix, [cand]))

    def test_nothing_close_enough(self):
        self.assertIsNone(best_match(self.track, [Candidate("c", "Random song", "Someone", 100)]))
        self.assertIsNone(best_match(self.track, []))


class TestTextSource(unittest.TestCase):
    def test_parse_line(self):
        t = parse_text_line("  Daft Punk - Harder, Better, Faster, Stronger ")
        self.assertEqual((t.main_artist, t.title), ("Daft Punk", "Harder, Better, Faster, Stronger"))
        self.assertIsNone(parse_text_line("# commentaire"))
        self.assertEqual(parse_text_line("Titre seul").artists, [])

    def test_load_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ma_liste.txt"
            path.write_text("# test\nA - B\n\nC - D\n", encoding="utf-8")
            name, tracks = load_text_file(path)
        self.assertEqual(name, "ma_liste")
        self.assertEqual([t.title for t in tracks], ["B", "D"])


if __name__ == "__main__":
    unittest.main()
