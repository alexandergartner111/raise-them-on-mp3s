# How to use this: MusicGrab in depth

The [README](README.md) tells the story and gets you to your first MP3. This document goes one level deeper. It explains what each part of MusicGrab does, why it works the way it does, how to fix a bad guess, and where the tool's limits are.

**In one sentence:** MusicGrab takes one YouTube URL and an output folder and produces `Artist - Song Title.mp3`, with artist and title tags a basic MP3 player can display. It can also embed a square cover picture.

## Contents

1. [The pipeline at a glance](#1-the-pipeline-at-a-glance)
2. [Dependencies: what's required and what's optional](#2-dependencies-whats-required-and-whats-optional)
3. [Reading the video](#3-reading-the-video)
4. [Figuring out the artist and song title](#4-figuring-out-the-artist-and-song-title)
5. [Downloading and converting the audio](#5-downloading-and-converting-the-audio)
6. [Writing the tags](#6-writing-the-tags)
7. [Optional: cover art](#7-optional-cover-art)
8. [Filenames and overwrite protection](#8-filenames-and-overwrite-protection)
9. [An evening workflow for many songs](#9-an-evening-workflow-for-many-songs)
10. [When things go wrong](#10-when-things-go-wrong)
11. [Testing](#11-testing)
12. [Limitations and future development](#12-limitations-and-future-development)
13. [References](#references)

## 1. The pipeline at a glance

```text
YouTube URL
    |
    v
yt-dlp metadata probe ──> video title, channel name, YouTube artist/track fields
    |                                   |
    |                       bands.txt (1,000 names) + channel matching
    |                                   |
    |                          artist + song title guess
    |                       (or your --artist / --title)
    |
    ├── optional: --art-file ───────────────┐
    ├── optional: --art-query ─> SerpApi ───┤
    |                                       v
    |                       Pillow: square 800×800 JPEG
    |
yt-dlp + ffmpeg: download audio, encode MP3
    |
    v
Mutagen writes ID3v2.3 tags (+ cover, if any)
    |
    v
<output-dir>/Artist - Song Title.mp3
```

The essential path is the left-hand column: **URL → MP3 → artist and title tags → named file.** Artwork is a side branch. It never blocks the song from being saved.

## 2. Dependencies: what's required and what's optional

| Component | Required? | What it does here |
| --- | --- | --- |
| Python 3 + `argparse` | Yes | Runs the CLI and validates flags. Tested with Python 3.14 on macOS. |
| `yt-dlp` | Yes | Reads video metadata and downloads the audio stream. |
| `ffmpeg` / `ffprobe` | Yes | `yt-dlp` uses them to convert the downloaded audio to MP3. |
| `mutagen` | Yes | Writes ID3 tags (artist, title, optional album and cover) into the MP3. |
| `bands.txt` | Yes (bundled) | Local, editable artist-recognition dictionary. |
| `Pillow` | Installed, used only for art | Normalizes any picture into a square JPEG. |
| `requests` | Installed, used only for art | Calls SerpApi and downloads candidate images. |
| SerpApi account + `SERPAPI_API_KEY` | **No** | Needed only for `--art-query` (automatic Google Images search). |

`pip install -r requirements.txt` installs all three Python libraries. Pillow and requests are standard, free packages, so they stay in the default install even though only the artwork step uses them.

## 3. Reading the video

Before downloading anything, MusicGrab runs `yt-dlp --dump-single-json --skip-download --no-playlist` on the URL. That returns the video's metadata without the audio. The fields it uses are:

- **`title`**: the main input for guessing the artist and song.
- **`channel`** (or `uploader`): used to confirm artists who aren't in `bands.txt`.
- **`artist`** and **`track`**: filled in by YouTube for some music uploads, especially YouTube Music and auto-generated "Topic" channels. Many official music videos leave them empty.
- **`id`** and **`webpage_url`**: used for collision-safe filenames and the `Source` tag.

Only `https://` URLs on `youtube.com`, `m.youtube.com`, `music.youtube.com`, or `youtu.be` are accepted. If a link points into a playlist, `--no-playlist` makes sure only the single video is processed.

`--dry-run` stops after this step. It prints the predicted artist, title, artwork plan, and output path, and downloads nothing. It's the quickest way to check a guess.

## 4. Figuring out the artist and song title

This is the part that matters most: a song with the wrong artist or a title full of "(Official Video) [4K]" is what made the manual workflow tedious.

### Cleaning the title

The title is split on common separators: ` - `, ` – `, ` — `, ` | `, and `: `. Each piece is then cleaned of promotional noise in brackets or parentheses, such as `(Official Music Video)`, `(Official Audio)`, `(Lyric Video)`, `(Remastered 2009)`, `[4K]`, `(HD)`, `(Audio)`, and `(Lyrics)`. Brackets that don't look like noise, such as `(Don't Fear) The Reaper`, are kept.

### Order of evidence

MusicGrab tries these rules in order and stops at the first one that matches. The rule that matched is printed next to the artist, so you can see how much to trust it.

| Label printed | Rule | Example |
| --- | --- | --- |
| `catalog:delimited` | A full title segment, before or after the separator, is a name in `bands.txt` (or a known alias). | `Queen – Bohemian Rhapsody` → Queen |
| `youtube:artist+catalog` | YouTube's `artist` field is in the catalog. | |
| `youtube:music-metadata` | YouTube supplied both `artist` and `track`. | Topic-channel uploads |
| `catalog:prefix` | A long (2+ words, 9+ characters) catalog name starts an undelimited title. | `Foo Fighters Everlong` → Foo Fighters |
| `title+channel` | A title segment matches the uploading channel's name. Suffixes like `VEVO`, `Official`, and `- Topic` are ignored. | `Rick Astley - Never Gonna Give You Up` on the Rick Astley channel |
| `title:first-segment` | The title has a dash or pipe separator, so the first part is taken as the artist. **A note asks you to check it.** | `Dolly Parton - Jolene` from a fan channel |
| `youtube:artist` | YouTube's `artist` field alone. **A note asks you to check it.** | |
| `unmatched` | Nothing usable. The artist becomes `Unknown Artist` and the file is named after the song title alone. | `Me at the zoo` |

A few deliberate choices:

- **No substring matching.** *Heart of Glass* is not by Heart, and *Live at the Fillmore* is not by Live. A band name only counts when it is a complete title segment, or a long name at the very start of the title.
- **No guessing from colons.** `Frozen: Let It Go` is common enough that a colon alone is never treated as `Artist: Song`.
- **Catalog names win on spelling.** When a catalog match is found, the catalog's spelling is used (`AC/DC`, not `ACDC`).

### The band catalog (`bands.txt`)

`bands.txt` holds exactly 1,000 names, one per line, UTF-8. It leans toward rock and groups with U.S. audiences since the 1960s, plus major soul, hip-hop, country, electronic, and pop groups. It is a **recognition dictionary**, not a ranking.

You can edit it freely:

- Add one name per line. Lines starting with `#` are ignored.
- Matching ignores case, accents, and punctuation, and treats `&` and `and` as the same.
- A small alias table in `musicgrab.py` (`ALIASES`) maps common shorthand to catalog names, such as `CCR`, `ELO`, `GNR`, and `Beatles`.
- Use `--bands-file` to point at your own list instead.

Adding a family favorite is the easiest way to improve results, particularly when that artist's videos come from fan channels.

### Overriding

When the guess is wrong, `--artist` and `--title` replace it. The output shows `(override)` so you can tell. Typical cases are covers, collaborations (`Artist A & Artist B`), live versions, and `Song - Artist` titles from artists who aren't in the catalog.

## 5. Downloading and converting the audio

MusicGrab calls:

```text
yt-dlp --no-playlist -x --audio-format mp3 --audio-quality 0 -o <temp>/audio.%(ext)s <url>
```

- `-x --audio-format mp3` downloads the best available audio stream and has `ffmpeg` convert it to MP3.
- `--audio-quality 0` asks for the highest-quality variable-bitrate MP3. MP3 conversion can't add back detail the YouTube upload doesn't have.
- The temporary folder sits *inside* your output folder, so the final step is a fast, same-disk move. If anything fails partway, the temporary folder is deleted and no half-finished MP3 is left behind.

Use `--ffmpeg-location` if `ffmpeg` and `ffprobe` aren't on your `PATH`.

## 6. Writing the tags

Mutagen writes these ID3 frames:

| Frame | Contents | Notes |
| --- | --- | --- |
| `TIT2` | Song title | Always written. |
| `TPE1` | Artist | Always written. |
| `TPE2` | Album artist | Same as artist; some players group by this field. |
| `TALB` | Album | **Only** written when you pass `--album`. A band photo isn't an album, so MusicGrab never invents one. |
| `APIC` | Cover picture (front cover, JPEG) | Only when artwork was requested and found. |
| `TXXX:Source` | The YouTube URL | Lets you trace any file back to its source later. |

Tags are saved as **ID3v2.3** rather than the newer v2.4, because inexpensive players are far more likely to read v2.3 correctly. You can inspect the result in Kid3, Mp3tag, or any music library app.

## 7. Optional: cover art

Songs work just as well without a picture. A picture is still a nice touch, because a child who can't read yet can recognize a favorite song by its cover on the player's screen. There are two ways to add one, and you can use only one at a time.

### `--art-file`: a picture you already have

Any format Pillow can read (JPEG, PNG, WebP, and others) is accepted. It is converted to an 800×800 JPEG and embedded. The file is checked *before* the audio downloads, so a typo in the path fails fast rather than after a long download. No API key is needed.

### `--art-query`: automatic Google Images search

This uses [SerpApi's Google Images API](https://serpapi.com/images-results), a paid third-party service with a free tier; it's not an official Google API. Set `SERPAPI_API_KEY` in your environment first. If the key is missing, MusicGrab stops before downloading and tells you to set it, use `--art-file`, or leave artwork out.

How a picture is chosen:

1. SerpApi returns Google Images results for your query, with SafeSearch on.
2. The first 12 results are ranked: squareness is weighted most heavily, then resolution (up to 1600 px), then how many query words appear in the image's title, with a small preference for higher-ranked results.
3. The best candidate is downloaded, with a 12 MB cap and timeouts. If it's blocked, broken, or smaller than 150×150, the next candidate is tried, then its thumbnail.
4. The winner is cropped from the center to a square, flattened onto white if it has transparency, and saved as an 800×800 JPEG.

To choose a picture yourself, run with `--list-art` to see the top ten results and their source pages, then rerun with `--image-index N`.

**If no picture can be found or downloaded, the song is still saved**, with a warning that it has no artwork. A picture is never a reason to lose a song.

Write your query the way you'd search by hand. An album name plus "album cover" (`Fleetwood Mac Rumours album cover`) usually works better than a song title.

## 8. Filenames and overwrite protection

- The file is named `Artist - Song Title.mp3`, or just `Song Title.mp3` when the artist is unknown.
- Characters that aren't allowed in filenames (`< > : " / \ | ? *`) are removed, and names are capped at 160 characters.
- If a file with that name already came from the *same* video (checked using its `Source` tag), MusicGrab stops with "Already downloaded" before downloading anything.
- If the name belongs to a *different* video, the YouTube video ID is added: `Artist - Song Title [VIDEO_ID].mp3`. If that exists too, MusicGrab stops.
- **Existing files are never overwritten.**

## 9. An evening workflow for many songs

MusicGrab handles one video per run, but the shell can loop for you. Put one URL per line in a text file, check the guesses, then download them all:

```bash
# 1. Preview every guess (fast, nothing is downloaded)
while read -r url; do
  python musicgrab.py --url "$url" --output-dir "$HOME/Music/Mixtapes" --dry-run
done < urls.txt

# 2. Download them all
while read -r url; do
  python musicgrab.py --url "$url" --output-dir "$HOME/Music/Mixtapes"
done < urls.txt
```

For any song whose preview showed `Unknown Artist`, a `NOTE`, or a wrong title, take it out of `urls.txt` and run it on its own with `--artist` and `--title`. Rerunning the loop is safe: any video already saved in that folder is reported as "Already downloaded" and skipped. One failed song doesn't stop the loop; the error is printed and the next URL runs.

## 10. When things go wrong

| Symptom | Cause | What to do |
| --- | --- | --- |
| `yt-dlp is missing` | Not installed or not on `PATH` | `brew install yt-dlp` |
| `ffmpeg and ffprobe are required` | Not installed or not on `PATH` | `brew install ffmpeg`, or `--ffmpeg-location` |
| `yt-dlp … failed` | YouTube changes often, or the video is private or region-locked | `brew upgrade yt-dlp`, then confirm you can access the video. MusicGrab does not bypass access controls. |
| `Unknown Artist` or a `NOTE` about the artist | Artist not in the catalog and title is unusual | `--dry-run`, then `--artist` / `--title`; consider adding the name to `bands.txt` |
| `--art-query needs SERPAPI_API_KEY` | Key not set | `export SERPAPI_API_KEY=…`, use `--art-file`, or drop `--art-query` |
| `Artwork unavailable, saving without a picture` | Search failed, quota exhausted, or every image blocked | Try different words, `--list-art` + `--image-index`, or `--art-file` |
| Wrong picture | Image search returned a different band or a concert photo | Refine the query or pick with `--image-index` |
| `Already downloaded` | This video is already in the folder | Nothing to do. To redo it, rename or remove the older file first. |
| Cover doesn't show on the player | Some players ignore embedded art | Square 800×800 JPEG in ID3v2.3 is the most compatible option. Check the player's manual. |

Your SerpApi key is never printed in error messages.

## 11. Testing

The offline test suite needs no network access or API key:

```bash
python -m unittest discover -s tests -v
```

It covers:

- the catalog, with exactly 1,000 unique names
- artist detection in both orders, punctuation, colon handling, short-name safety, channel matching, first-segment fallback, and YouTube metadata
- title noise stripping
- filename sanitizing, collision handling, and skipping videos that are already downloaded
- square JPEG conversion
- ID3 tag writing with and without artwork, and no invented album
- confirmation that the CLI works without any artwork options or API key
- confirmation that the API key never appears in search errors

The full download, conversion, and tagging path has also been run end-to-end against YouTube, with no artwork, with `--art-file`, and with a failing `--art-query`. A *successful* SerpApi search is covered only by mocked tests, because it needs a live key.

## 12. Limitations and future development

**Current limitations**

- **One video per run.** Playlists and channels aren't expanded; see the loop in [section 9](#9-an-evening-workflow-for-many-songs).
- **Artist recognition is heuristic.** Covers, collaborations, live versions, and `Song - Artist` titles from uncatalogued artists will need `--artist` / `--title`.
- **Image search is not attribution.** The chosen picture might be the wrong album, a different band with a similar name, or a concert photo.
- **SerpApi costs.** The free tier has a monthly limit, and paid plans cost money.
- **Players vary.** Embedded art and tag display depend on the device.

**Ideas for the future**

1. **MusicBrainz matching** to identify the recording and album, reducing reliance on `bands.txt` and video titles.
2. **Cover Art Archive** for real album covers when the album is known, removing the need for SerpApi in many cases.
3. **Built-in batch mode**: read a list of URLs with optional per-line artist/title overrides, and keep a download archive.
4. **Playlist support** with a confirmation step.
5. **An interactive artwork picker** that previews candidates before embedding.
6. **Duplicate detection** across differently named files.

## Rights and responsibility

This project distributes software and instructions, not music or artwork. Use MusicGrab only for audio you own, created, or have permission to download and convert. Respect the terms of the services you use and the rights of the artists and photographers whose work you collect.

## References

- [yt-dlp: post-processing options (`-x`, `--audio-format`, `--audio-quality`)](https://github.com/yt-dlp/yt-dlp#post-processing-options)
- [Mutagen: ID3 tags](https://mutagen.readthedocs.io/en/latest/user/id3.html)
- [Mutagen: ID3 frame reference (`APIC`, `TIT2`, `TPE1`, …)](https://mutagen.readthedocs.io/en/latest/api/id3_frames.html)
- [SerpApi: Google Images results](https://serpapi.com/images-results)
- [Pillow: `ImageOps.fit`](https://pillow.readthedocs.io/en/stable/reference/ImageOps.html)
