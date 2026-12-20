#!/usr/bin/env python3
"""Download a single YouTube video as an MP3 tagged with artist and song title.

Optional square cover art comes from a local image (--art-file) or Google Images
via SerpApi (--art-query, needs SERPAPI_API_KEY). Use --help for invocation and
README.md for setup. Requires yt-dlp, ffmpeg, and ffprobe.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path
from urllib.parse import urlparse

import requests
from PIL import Image, ImageOps, UnidentifiedImageError
from mutagen.id3 import APIC, ID3, ID3NoHeaderError, TALB, TIT2, TPE1, TPE2, TXXX

HERE = Path(__file__).resolve().parent
VIDEO_TITLE_NOISE = re.compile(
    r"(?i)\b(?:official\s+(?:music\s+)?video|official\s+audio|official\s+lyric\s+video|"
    r"lyrics?\s+video|visuali[sz]er|audio\s+only|full\s+album|high\s+quality|"
    r"hd\s+video|4k\s+video|vevo|music\s+video|remaster(?:ed)?(?:\s+\d{4})?|"
    r"\d{4}\s+remaster(?:ed)?|live\s+performance|live\s+at\b[^\]\)]*|4k|hd|hq|\d{3,4}p|audio|lyrics?)\b"
)
BRACKET_NOISE = re.compile(r"\s*[\[(]([^\])]+)[\])]", re.IGNORECASE)
SEPARATOR = re.compile(r"\s+(?:[-–—|])\s+|\s*:\s+")
BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
MAX_BYTES = 12 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 40_000_000

# Alias forms that are common in uploaded video titles. Canonical names remain in bands.txt.
ALIASES = {
    "The Rolling Stones": ["Rolling Stones"],
    "The Beatles": ["Beatles"],
    "The Who": ["Who"],
    "The Doors": ["Doors"],
    "The Beach Boys": ["Beach Boys"],
    "The Kinks": ["Kinks"],
    "The Police": ["Police"],
    "The Cars": ["Cars"],
    "The Cure": ["Cure"],
    "The Smiths": ["Smiths"],
    "The Clash": ["Clash"],
    "The Monkees": ["Monkees"],
    "The Supremes": ["Supremes"],
    "The Temptations": ["Temptations"],
    "Creedence Clearwater Revival": ["CCR"],
    "Electric Light Orchestra": ["ELO"],
    "Guns N' Roses": ["Guns and Roses", "Guns N Roses", "GNR"],
    "AC/DC": ["ACDC"],
    "R.E.M.": ["REM"],
    "Panic! at the Disco": ["Panic at the Disco"],
    "Earth, Wind & Fire": ["Earth Wind and Fire", "Earth Wind Fire"],
    "Crosby, Stills & Nash": ["Crosby Stills and Nash", "CSN"],
    "Crosby, Stills, Nash & Young": ["Crosby Stills Nash and Young", "CSNY"],
    "Simon & Garfunkel": ["Simon and Garfunkel"],
    "Tom Petty and the Heartbreakers": ["Tom Petty & the Heartbreakers"],
    "Derek and the Dominos": ["Derek & the Dominos"],
    "Bob Seger & the Silver Bullet Band": ["Bob Seger and the Silver Bullet Band"],
    "Huey Lewis and the News": ["Huey Lewis & the News"],
}


def normalize(value: str) -> str:
    """Normalize Unicode and punctuation so 'AC/DC' and 'AC DC' compare."""
    value = unicodedata.normalize("NFKD", value).casefold()
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.replace("&", " and ").replace("’", "'")
    value = re.sub(r"[^\w]+", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


def load_bands(path: Path) -> dict[str, str]:
    if not path.is_file():
        raise ValueError(f"Band catalog not found: {path}")
    names = [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines()]
    names = [name for name in names if name and not name.startswith("#")]
    if not names:
        raise ValueError(f"Band catalog is empty: {path}")
    lookup: dict[str, str] = {}
    for name in names:
        lookup.setdefault(normalize(name), name)
        for alias in ALIASES.get(name, []):
            lookup.setdefault(normalize(alias), name)
    return lookup


def clean_title_component(value: str) -> str:
    value = value.strip(" \t-–—|:")

    def clear_noise(match: re.Match[str]) -> str:
        return "" if VIDEO_TITLE_NOISE.search(match.group(1)) else match.group(0)

    value = BRACKET_NOISE.sub(clear_noise, value)
    value = re.sub(r"(?i)\s*[|\-–—]\s*(official(?:\s+music)?\s+video|official\s+audio|lyrics?\s+video)\s*$", "", value)
    return value.strip(" \t-–—|:")


def channel_key(value: str) -> str:
    """Reduce a YouTube channel name to a comparable artist key.

    'Queen Official', 'RickAstleyVEVO' and 'a-ha - Topic' become 'queen',
    'rickastley' and 'aha', so they can be compared against title segments.
    """
    key = normalize(value)
    key = re.sub(r"\b(?:topic|official|music|vevo|tv)\b", " ", key)
    key = key.replace(" ", "")
    return re.sub(r"(?:vevo|official)$", "", key)


def artist_from_title(
    video_title: str,
    lookup: dict[str, str],
    source_artist: str | None = None,
    source_track: str | None = None,
    channel: str | None = None,
) -> tuple[str | None, str, str]:
    """Return (artist, song, match_method). Avoid substring matches in song lyrics.

    Order of evidence, strongest first:
      1. A full title segment that is in the band catalog ('Queen - Bohemian Rhapsody').
      2. YouTube's own music artist field, when it is in the catalog.
      3. YouTube's own artist + track fields (YouTube Music / auto-generated uploads).
      4. A long catalog name at the start of an undelimited title.
      5. A title segment that matches the uploading channel ('Rick Astley' channel).
      6. The first segment of an 'Artist - Song' title (flagged for review).
      7. YouTube's artist field alone, not in the catalog.
    """
    pieces = [clean_title_component(p) for p in SEPARATOR.split(video_title)]
    pieces = [p for p in pieces if p]
    if len(pieces) >= 2:
        # An artist is usually the first or last full title segment.
        for part_i, song_i in ((0, 1), (1, 0)):
            candidate = lookup.get(normalize(pieces[part_i]))
            if candidate:
                return candidate, clean_title_component(pieces[song_i]), "catalog:delimited"
    if source_artist and isinstance(source_artist, str):
        candidate = lookup.get(normalize(source_artist))
        if candidate:
            song = clean_title_component(pieces[1] if len(pieces) >= 2 and normalize(pieces[0]) == normalize(candidate) else video_title)
            return candidate, song, "youtube:artist+catalog"
    if source_artist and source_track and isinstance(source_artist, str) and isinstance(source_track, str):
        return source_artist.strip(), clean_title_component(source_track), "youtube:music-metadata"

    # Long names at the very start are useful when titles omit separators.
    # Do not perform generic substring matching ('Heart', 'Live', 'Yes', etc.).
    words = video_title.split()
    for alias, canonical in sorted(lookup.items(), key=lambda pair: len(pair[0]), reverse=True):
        if len(alias) < 9 or len(alias.split()) < 2:
            continue
        for span in range(1, min(len(words), 9)):
            if normalize(" ".join(words[:span])) == alias:
                # Preserve brackets and punctuation so noise stripping still works.
                song = " ".join(words[span:])
                return canonical, clean_title_component(song), "catalog:prefix"

    # Artists outside the catalog (solo artists especially) usually title their
    # uploads 'Artist - Song' on their own channel.
    if len(pieces) >= 2:
        if channel and isinstance(channel, str) and channel_key(channel):
            for part_i, song_i in ((0, 1), (1, 0)):
                if normalize(pieces[part_i]).replace(" ", "") == channel_key(channel):
                    return pieces[part_i], clean_title_component(pieces[song_i]), "title+channel"
        # Only trust a dash/pipe separator here: 'Song: Subtitle' is too common to guess from.
        if re.search(r"\s[-–—|]\s", video_title):
            return pieces[0], clean_title_component(pieces[1]), "title:first-segment"
    if source_artist and isinstance(source_artist, str):
        return source_artist.strip(), clean_title_component(video_title), "youtube:artist"
    return None, clean_title_component(video_title), "unmatched"


# Match methods that are guesses rather than catalog/YouTube-confirmed artists.
UNVERIFIED_METHODS = {"title:first-segment", "youtube:artist"}


def safe_filename(value: str) -> str:
    value = BAD_CHARS.sub("", value).strip().rstrip(".")
    value = re.sub(r"\s+", " ", value)
    return value[:160].rstrip(" .") or "untitled"


def run_command(args: list[str]) -> str:
    try:
        # stdin=DEVNULL: ffmpeg otherwise reads stdin, which breaks `while read url; do …; done` loops.
        p = subprocess.run(args, check=True, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    except FileNotFoundError as exc:
        raise RuntimeError(f"Missing command: {args[0]}. Check your installation and PATH.") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "command failed").strip()
        raise RuntimeError(f"{' '.join(args[:2])} failed: {detail[-1100:]}") from exc
    return p.stdout


def fetch_video_info(url: str, ffmpeg_location: str | None) -> dict:
    args = ["yt-dlp", "--dump-single-json", "--skip-download", "--no-playlist", "--no-warnings"]
    if ffmpeg_location:
        args += ["--ffmpeg-location", ffmpeg_location]
    args.append(url)
    output = run_command(args)
    try:
        info = json.loads(output)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Could not parse yt-dlp metadata response") from exc
    if not info.get("title") or not info.get("id"):
        raise RuntimeError("YouTube returned no usable title or video ID")
    return info


def image_results(query: str, key: str) -> list[dict]:
    response = requests.get(
        "https://serpapi.com/search.json",
        params={"engine": "google_images", "q": query, "api_key": key, "ijn": 0, "gl": "us", "hl": "en", "safe": "active"},
        timeout=35,
    )
    if not response.ok:
        # Don't use raise_for_status(): its message includes the URL, and the URL includes the API key.
        detail = ""
        try:
            detail = response.json().get("error", "")
        except ValueError:
            pass
        raise RuntimeError(f"Google Images search failed (HTTP {response.status_code}) {detail}".strip())
    payload = response.json()
    if payload.get("error"):
        raise RuntimeError(f"Google Images search failed: {payload['error']}")
    results = payload.get("images_results", [])
    if not results:
        raise RuntimeError("Google Images returned no pictures for that query")
    return results


def image_rank(item: dict, query: str) -> float:
    width, height = item.get("original_width") or 0, item.get("original_height") or 0
    ratio = min(width, height) / max(width, height) if min(width, height) > 0 else 0.5
    quality = min(min(width or 0, height or 0), 1600) / 1600
    words = [w for w in normalize(query).split() if len(w) >= 4]
    label = normalize(item.get("title", ""))
    overlap = sum(w in label.split() for w in words) / max(len(words), 1)
    return 5 * ratio + 2 * quality + 1.5 * overlap - 0.04 * (item.get("position") or 1)


def retrieve_image(url: str) -> bytes:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise RuntimeError("Unexpected image URL protocol")
    with requests.get(url, timeout=(8, 25), stream=True, headers={"User-Agent": "Mozilla/5.0"}) as response:
        response.raise_for_status()
        out = bytearray()
        for chunk in response.iter_content(chunk_size=64 * 1024):
            out.extend(chunk)
            if len(out) > MAX_BYTES:
                raise RuntimeError("Image file too large")
    return bytes(out)


def square_jpeg(content: bytes, size: int = 800) -> bytes:
    """Normalize arbitrary supported image formats into a standard square JPEG."""
    with Image.open(io.BytesIO(content)) as raw:
        image = ImageOps.exif_transpose(raw)
        image.load()
        if image.width < 150 or image.height < 150:
            raise ValueError("Source image resolution is too small")
        if image.mode not in ("RGB", "L"):
            image = image.convert("RGBA")
            flattened = Image.new("RGB", image.size, "white")
            flattened.paste(image, mask=image.getchannel("A"))
            image = flattened
        else:
            image = image.convert("RGB")
        cover = ImageOps.fit(image, (size, size), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
        buffer = io.BytesIO()
        cover.save(buffer, "JPEG", quality=87, optimize=True)
        return buffer.getvalue()


def cover_from_google(query: str, key: str, selected_index: int | None = None) -> tuple[bytes, dict]:
    results = image_results(query, key)
    if selected_index is not None:
        if selected_index < 0 or selected_index >= len(results):
            raise ValueError(f"--image-index must be between 0 and {len(results)-1}")
        ranked = [results[selected_index]]
    else:
        # Consider only the first dozen candidates. Prefer square, decently sized assets.
        ranked = sorted(results[:12], key=lambda item: image_rank(item, query), reverse=True)
    for result in ranked:
        for candidate_url in (result.get("original"), result.get("thumbnail")):
            if not candidate_url:
                continue
            try:
                data = square_jpeg(retrieve_image(candidate_url))
                return data, result
            except (requests.RequestException, RuntimeError, ValueError, UnidentifiedImageError, OSError, Image.DecompressionBombError):
                continue
    raise RuntimeError("No usable art could be downloaded. Try a different --art-query or --image-index.")


def add_tags(mp3: Path, artist: str, song: str, image: bytes | None, album: str | None, source: str) -> None:
    try:
        tags = ID3(str(mp3))
    except ID3NoHeaderError:
        tags = ID3()
    tags.setall("TIT2", [TIT2(encoding=3, text=song)])
    tags.setall("TPE1", [TPE1(encoding=3, text=artist)])
    tags.setall("TPE2", [TPE2(encoding=3, text=artist)])
    if album:
        tags.setall("TALB", [TALB(encoding=3, text=album)])
    else:
        tags.delall("TALB")  # Do not mislabel a band photo as a real album.
    if image is not None:
        tags.setall("APIC", [APIC(encoding=3, mime="image/jpeg", type=3, desc="Cover", data=image)])
    tags.delall("TXXX:Source")
    tags.add(TXXX(encoding=3, desc="Source", text=source))
    tags.save(str(mp3), v2_version=3)


def came_from(mp3: Path, video_id: str) -> bool:
    """True if an existing MP3's Source tag points at this YouTube video."""
    try:
        sources = ID3(str(mp3)).getall("TXXX:Source")
    except Exception:  # unreadable or untagged file: treat as a different song
        return False
    return any(video_id in str(text) for frame in sources for text in frame.text)


def unique_destination(directory: Path, preferred: str, video_id: str) -> Path:
    candidate = directory / (safe_filename(preferred) + ".mp3")
    if not candidate.exists():
        return candidate
    if came_from(candidate, video_id):
        raise RuntimeError(f"Already downloaded: {candidate} (nothing overwritten)")
    candidate = directory / (safe_filename(preferred)[:120] + f" [{safe_filename(video_id)}].mp3")
    if candidate.exists():
        raise RuntimeError(f"Already downloaded: {candidate} (nothing overwritten)")
    return candidate


def get_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Fetch one YouTube video as an MP3 named 'Artist - Song Title.mp3' with artist and title tags. "
            "Cover art is optional: add --art-query (Google Images via SerpApi) or --art-file (a local picture)."
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    required = parser.add_argument_group("required")
    required.add_argument("--url", required=True, help="Single YouTube video URL")
    required.add_argument("--output-dir", required=True, type=Path, help="Where to put the final MP3")

    tags = parser.add_argument_group("artist and title")
    tags.add_argument("--artist", help="Override automatically recognized artist")
    tags.add_argument("--title", help="Override the detected song title")
    tags.add_argument("--album", help="Optional REAL album name for the ID3 album field")
    tags.add_argument("--bands-file", type=Path, default=HERE / "bands.txt", help="UTF-8, one band per line")

    art = parser.add_argument_group("cover art (optional)")
    art.add_argument("--art-query", help="Search Google Images for cover art (needs SERPAPI_API_KEY), e.g. 'Fleetwood Mac Rumours cover'")
    art.add_argument("--art-file", type=Path, help="Use a local image as cover art (no API key needed)")
    art.add_argument("--image-index", type=int, help="Use a specific zero-based Google Images result (default: auto-pick)")
    art.add_argument("--list-art", action="store_true", help="List first 10 Google Images results for --art-query, then exit")

    other = parser.add_argument_group("other")
    other.add_argument("--ffmpeg-location", help="Path to ffmpeg binary or its directory if not on PATH")
    other.add_argument("--dry-run", action="store_true", help="Inspect title, predicted tags, and output without downloading")
    return parser


YOUTUBE_PREFIXES = (
    "https://www.youtube.com/", "https://youtube.com/", "https://m.youtube.com/",
    "https://youtu.be/", "https://music.youtube.com/",
)


def main(argv: list[str] | None = None) -> int:
    parser = get_parser()
    args = parser.parse_args(argv)
    if not args.url.startswith(YOUTUBE_PREFIXES):
        raise ValueError("--url must be an https YouTube video URL")
    if args.art_file and args.art_query:
        parser.error("use either --art-query or --art-file, not both")
    if (args.list_art or args.image_index is not None) and not args.art_query:
        parser.error("--list-art and --image-index need --art-query")
    if args.art_file and not args.art_file.is_file():
        raise ValueError(f"--art-file not found: {args.art_file}")
    serpapi_key = os.getenv("SERPAPI_API_KEY")
    if args.art_query and not serpapi_key and not args.dry_run:
        raise RuntimeError(
            "--art-query needs SERPAPI_API_KEY (see README.md). "
            "Leave out --art-query to save the song without a picture, or use --art-file."
        )
    if not shutil.which("yt-dlp"):
        raise RuntimeError("yt-dlp is missing. Install with: brew install yt-dlp")
    lookup = load_bands(args.bands_file)
    info = fetch_video_info(args.url, args.ffmpeg_location)
    video_title = str(info["title"])
    artist, song, method = artist_from_title(
        video_title, lookup, info.get("artist"), info.get("track"), info.get("channel") or info.get("uploader"),
    )
    artist = args.artist or artist or "Unknown Artist"
    song = args.title or song
    desired_name = f"{artist} - {song}" if artist != "Unknown Artist" else song
    out_dir = args.output_dir.expanduser().resolve()
    final = unique_destination(out_dir, desired_name, str(info["id"])) if out_dir.is_dir() else out_dir / (safe_filename(desired_name) + ".mp3")

    if args.art_file:
        art_plan = f"local file {args.art_file}"
    elif args.art_query:
        art_plan = f"Google Images: {args.art_query}"
    else:
        art_plan = "none (add --art-query or --art-file for a picture)"
    print(f"YouTube title : {video_title}")
    print(f"Artist        : {artist} ({'override' if args.artist else method})")
    print(f"Song title    : {song}")
    print(f"Artwork       : {art_plan}")
    print(f"Final MP3     : {final}")
    if artist == "Unknown Artist":
        print("WARNING: Artist not recognized. Consider --artist 'Exact Artist Name'.", file=sys.stderr)
    elif not args.artist and method in UNVERIFIED_METHODS:
        print("NOTE: Artist guessed from the video title; check it, or set --artist / --title.", file=sys.stderr)
    if args.dry_run:
        print("Dry run only; no audio or art downloaded.")
        return 0
    if args.list_art:
        for index, item in enumerate(image_results(args.art_query, serpapi_key)[:10]):
            print(f"[{index}] {item.get('title', 'Untitled')} | {item.get('original_width', '?')}x{item.get('original_height', '?')}")
            print(f"     {item.get('link') or item.get('original') or '(no link)'}")
        return 0

    # If external processes are absent, fail before fetching art or downloading audio.
    if args.ffmpeg_location:
        ffmpeg = Path(args.ffmpeg_location).expanduser()
        if not ffmpeg.exists():
            raise RuntimeError(f"--ffmpeg-location does not exist: {ffmpeg}")
    elif not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError("ffmpeg and ffprobe are required. On macOS: brew install ffmpeg")

    cover: bytes | None = None
    if args.art_file:
        # A local file the user chose should work; fail before downloading if it doesn't.
        cover = square_jpeg(args.art_file.read_bytes())
    elif args.art_query:
        # Web artwork is best-effort: a missing picture never costs you the song.
        try:
            cover, match = cover_from_google(args.art_query, serpapi_key, args.image_index)
            print(f"Art selected  : {match.get('title', '')} ({match.get('source', '')})")
            print(f"Art source    : {match.get('link') or match.get('original') or ''}")
        except (requests.RequestException, RuntimeError, ValueError) as exc:
            print(f"WARNING: Artwork unavailable, saving without a picture: {exc}", file=sys.stderr)

    out_dir.mkdir(parents=True, exist_ok=True)
    final = unique_destination(out_dir, desired_name, str(info["id"]))
    with tempfile.TemporaryDirectory(prefix="musicgrab-", dir=str(out_dir)) as scratch:
        template = str(Path(scratch) / "audio.%(ext)s")
        command = [
            "yt-dlp", "--no-playlist", "-x", "--audio-format", "mp3", "--audio-quality", "0",
            "-o", template, "--no-warnings",
        ]
        if args.ffmpeg_location:
            command += ["--ffmpeg-location", args.ffmpeg_location]
        command.append(args.url)
        print("Downloading and converting audio…", flush=True)
        run_command(command)
        temp_mp3 = Path(scratch) / "audio.mp3"
        if not temp_mp3.exists():
            raise RuntimeError("yt-dlp finished without creating the expected audio.mp3")
        add_tags(temp_mp3, artist, song, cover, args.album, info.get("webpage_url") or args.url)
        shutil.move(str(temp_mp3), str(final))
    print(f"Saved         : {final}")
    if cover is None and (args.art_query or args.art_file):
        print("WARNING: This MP3 has no embedded artwork.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)  # keep stdout/stderr lines in order
    try:
        sys.exit(main())
    except (ValueError, RuntimeError, requests.RequestException, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
