"""Offline tests. Run with `python -m unittest discover -s tests -v`."""
from __future__ import annotations

import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from mutagen.id3 import ID3

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musicgrab import (
    artist_from_title, clean_title_component, cover_from_google,
    load_bands, normalize, safe_filename, square_jpeg, unique_destination, add_tags,
    channel_key, image_results, main,
)

BANDS = Path(__file__).resolve().parents[1] / "bands.txt"


class ArtistDetectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lookup = load_bands(BANDS)

    def test_exactly_one_thousand_names(self):
        names = BANDS.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(names), 1000)
        self.assertEqual(len({normalize(n) for n in names}), 1000)

    def test_artist_first(self):
        self.assertEqual(artist_from_title("The Beatles - Hey Jude (Official Video)", self.lookup)[:2],
                         ("The Beatles", "Hey Jude"))

    def test_artist_second(self):
        self.assertEqual(artist_from_title("A Horse with No Name - America", self.lookup)[:2],
                         ("America", "A Horse with No Name"))

    def test_punctuation_and_colon(self):
        self.assertEqual(artist_from_title("AC/DC: Back in Black", self.lookup)[:2],
                         ("AC/DC", "Back in Black"))

    def test_short_band_not_assumed_from_lyrics(self):
        self.assertIsNone(artist_from_title("A Song for America Live (Full Version)", self.lookup)[0])
        self.assertIsNone(artist_from_title("Heart of Glass live recording", self.lookup)[0])

    def test_prefix_without_separator(self):
        self.assertEqual(artist_from_title("Foo Fighters Everlong (Official Music Video)", self.lookup)[:2],
                         ("Foo Fighters", "Everlong"))

    def test_youtube_artist(self):
        self.assertEqual(artist_from_title("Black Hole Sun (Live)", self.lookup, "Soundgarden")[0],
                         "Soundgarden")

    def test_solo_artist_matched_by_channel(self):
        self.assertEqual(
            artist_from_title("Rick Astley - Never Gonna Give You Up (Official Video) (4K Remaster)",
                              self.lookup, channel="Rick Astley"),
            ("Rick Astley", "Never Gonna Give You Up", "title+channel"))
        self.assertEqual(
            artist_from_title("a-ha - Take On Me (Official Video) [4K]", self.lookup, channel="a-ha")[:2],
            ("a-ha", "Take On Me"))

    def test_channel_key_strips_suffixes(self):
        self.assertEqual(channel_key("RickAstleyVEVO"), "rickastley")
        self.assertEqual(channel_key("Queen Official"), "queen")
        self.assertEqual(channel_key("Dolly Parton - Topic"), "dollyparton")

    def test_first_segment_fallback_for_unknown_artist(self):
        self.assertEqual(
            artist_from_title("Dolly Parton - Jolene (Audio)", self.lookup, channel="Some Fan Channel"),
            ("Dolly Parton", "Jolene", "title:first-segment"))

    def test_colon_title_is_not_guessed(self):
        self.assertIsNone(artist_from_title("Frozen: Let It Go", self.lookup)[0])

    def test_youtube_music_metadata(self):
        self.assertEqual(
            artist_from_title("Jolene", self.lookup, source_artist="Dolly Parton", source_track="Jolene"),
            ("Dolly Parton", "Jolene", "youtube:music-metadata"))

    def test_path_sanitization(self):
        self.assertEqual(safe_filename('Foo: Bar / Hi?'), 'Foo Bar Hi')


class ArtTests(unittest.TestCase):
    def test_image_cropped_and_embeddable(self):
        image = Image.new("RGBA", (1400, 800), (0, 200, 100, 160))
        raw = io.BytesIO()
        image.save(raw, format="PNG")
        jpeg = square_jpeg(raw.getvalue())
        with Image.open(io.BytesIO(jpeg)) as cover:
            self.assertEqual((cover.width, cover.height), (800, 800))
            self.assertEqual(cover.format, "JPEG")

    def test_multiple_image_sources(self):
        im = Image.new("RGB", (400, 400), "orange")
        raw = io.BytesIO()
        im.save(raw, format="JPEG")
        sample = {"images_results": [{"title": "Album cover", "original": "https://test.invalid/test.jpg", "original_width": 400, "original_height": 400}]}
        with patch("musicgrab.image_results", return_value=sample["images_results"]):
            with patch("musicgrab.retrieve_image", return_value=raw.getvalue()):
                result, meta = cover_from_google("test cover", "fake-key")
        self.assertTrue(result.startswith(b"\xff\xd8"))
        self.assertEqual(meta["title"], "Album cover")

    def test_tagging_writes_id3_fields(self):
        # ID3 tags can be written to a file without decoding the audio payload.
        with tempfile.TemporaryDirectory() as tmp:
            mp3 = Path(tmp) / "sample.mp3"
            mp3.write_bytes(b"\xff\xfb\x90\x64" * 20)
            cover = Image.new("RGB", (200, 200), "red")
            buf = io.BytesIO()
            cover.save(buf, format="JPEG")
            add_tags(mp3, "The Beatles", "Hey Jude", buf.getvalue(), None, "https://youtu.be/abc")
            tags = ID3(mp3)
            self.assertEqual(tags.getall("TIT2")[0].text[0], "Hey Jude")
            self.assertEqual(tags.getall("TPE1")[0].text[0], "The Beatles")
            self.assertEqual(len(tags.getall("APIC")), 1)
            self.assertEqual(len(tags.getall("TALB")), 0)
            self.assertEqual(tags.getall("TXXX:Source")[0].text[0], "https://youtu.be/abc")

    def test_tagging_without_art(self):
        with tempfile.TemporaryDirectory() as tmp:
            mp3 = Path(tmp) / "sample.mp3"
            mp3.write_bytes(b"\xff\xfb\x90\x64" * 20)
            add_tags(mp3, "Dolly Parton", "Jolene", None, "Jolene", "https://youtu.be/abc")
            tags = ID3(mp3)
            self.assertEqual(tags.getall("TPE1")[0].text[0], "Dolly Parton")
            self.assertEqual(tags.getall("TALB")[0].text[0], "Jolene")
            self.assertEqual(len(tags.getall("APIC")), 0)

    def test_search_error_does_not_leak_api_key(self):
        class FakeResponse:
            ok, status_code = False, 401
            def json(self):
                return {"error": "Invalid API key"}
        with patch("musicgrab.requests.get", return_value=FakeResponse()):
            with self.assertRaises(RuntimeError) as ctx:
                image_results("cover", "secret-key-123")
        self.assertNotIn("secret-key-123", str(ctx.exception))

    def test_dont_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "Foo - Bar.mp3").touch()
            self.assertEqual(unique_destination(path, "Foo - Bar", "VIDEOID").name, "Foo - Bar [VIDEOID].mp3")

    def test_same_video_is_not_downloaded_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            mp3 = path / "Foo - Bar.mp3"
            mp3.write_bytes(b"\xff\xfb\x90\x64" * 20)
            add_tags(mp3, "Foo", "Bar", None, None, "https://www.youtube.com/watch?v=VIDEOID")
            with self.assertRaises(RuntimeError):
                unique_destination(path, "Foo - Bar", "VIDEOID")
            # A different video with the same name still gets its own file.
            self.assertEqual(unique_destination(path, "Foo - Bar", "OTHERID").name, "Foo - Bar [OTHERID].mp3")


class CliTests(unittest.TestCase):
    URL = "https://youtu.be/VIDEOID"

    def test_art_is_optional(self):
        # No --art-query and no SERPAPI_API_KEY: argument parsing and setup must succeed.
        info = {"title": "Toto - Africa (Official HD Video)", "id": "VIDEOID"}
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict("os.environ", {}, clear=True), \
                patch("musicgrab.shutil.which", return_value="/usr/bin/yt-dlp"), \
                patch("musicgrab.fetch_video_info", return_value=info), \
                patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(main(["--url", self.URL, "--output-dir", tmp, "--dry-run"]), 0)
        self.assertIn("Toto - Africa.mp3", out.getvalue())

    def test_art_query_without_key_fails_before_download(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {}, clear=True), \
                patch("musicgrab.fetch_video_info") as fetch:
            with self.assertRaises(RuntimeError):
                main(["--url", self.URL, "--output-dir", tmp, "--art-query", "toto"])
            fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
