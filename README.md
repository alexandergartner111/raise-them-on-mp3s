# Raise Them on MP3s

**Make music dumb again!**

*The dumb music project: a cheap MP3 player, a little Python, and one parent's attempt to raise a music lover without giving him another algorithm to grow up with.*

**Kids deserve mixtapes.**

This repository is part parenting story, part how-to guide, and part command-line tool. The goal is simple: put a collection of music in a kid's hands without requiring a streaming subscription, an app store, a recommendation feed, or an internet connection to listen to it.

The Python tool is called **MusicGrab**, but the software is only half the project. The other half is the idea that a child should be able to press play, explore, replay a favorite song fifty times, and make music his own.


## Why I did this

### Story time!
When I was a kid, I had this old iPod knockoff called an iRiver. It's real, look it up. My parents were not technologically advanced, so I was forced to figure out Limewire and iTunes and CD ripping, ironically a bridge into l33t computer skillz. 

This device was so janky. It froze up every 20 minutes, and needed a hard reset via one of those inset reset buttons. I ended up keeping a toothpick in the silicon case, and during the course of a long drive, I may have reset it three or four times.

And I LOVED IT. I had everything on there - Dad's old CDs, Ohio is for Lovers emo, Broadway shows like Rent, popular new stuff, and even rips of standup comedy like Mitch Hedberg. 

It was mine. And there was no app store where I could've also downloaded Fortnite and put in a credit card.

### Thinking of my kids...

I wanted my eldest son to have music of his own. Not a children's profile inside a streaming app. Not a tablet with a music feature buried among a hundred other things. An actual little music player, with actual files on it, that he could pick up and use.

I'm not trying to turn the clock back on every piece of technology in our house. I just don't think every childhood experience needs to be mediated by a marketplace, a subscription, or a system trying to predict the next thing we'll click. Music is too good for that. A cheap player full of songs somebody chose with care seemed like a pretty nice alternative.

There is also something wonderful about the old mixtape model. Someone puts in the effort. They choose the songs, arrange the collection, and hand it over. The recipient gets to discover the music on their own terms. In this case, I'm making the mixtapes for my kid, and he gets to decide what he actually likes. Someday, he'll do it himself.

## The hardware: a cheap, dumb MP3 player

I started with a short shopping list: **inexpensive, long battery life, and simple enough for a little kid to operate.** I wasn't hunting for an audiophile device. I wanted something I wouldn't worry about handing to a three-year-old.

I eventually bought **[this MP3 player on Amazon](https://a.co/d/0i4phsx6)**. The link points to the listing I chose; specific models, prices, colors, and available features may change.

It wasn't a perfectly minimalist choice. I had to ask myself: *Does a kid this young actually need Bluetooth? What about all the other features that tend to get packed into these things? What about the security of where this device was produced?* Probably not. Those are reasonable things to question if the whole point is to keep a device simple.

But I liked the **color options** and the **simplicity**, and battery life had been an important part of the search. In the end, I chose a device that was *dumb enough* for what I was trying to do, rather than holding out for some imaginary perfect product with exactly two buttons and no extra features.

As my son has gone from **three to four years old**, it has been **perfect for him**.

(Don't forget a kid-safe pair of headphones with a max audio lock, I used the ones made for the Tonies box.)

That's the whole hardware philosophy. The computer can be complicated. The process of making the music library can be complicated. The thing the child holds doesn't need to be.

## The mixtape part

The music is deliberately selected by a person. That's the point.

I want my son to have the chance to encounter music from different eras, genres, and artists, including the rock and roll I love, without requiring a platform to choose it for him. Maybe he loves my picks. Maybe he develops opinions that are completely his own. Either way, the collection is something we can talk about, change, and grow together.

This isn't a claim that every family needs to ditch streaming. It's one small experiment in giving a child a music experience with fewer distractions and more ownership. The listener is in charge.

## Why there's a Python script in a parenting project

Making the mixtapes turned out to be much more tedious than expected. I'd end up doing it at night after both children were asleep, and just doing a ton of manual Googling, typing, labeling.

You may think that's ridiculous, and fine! Those with multiple little kids and a stressful day-job know that moments of solace are precious.

My workflow started with `yt-dlp` to retrieve an audio file from a YouTube video I was permitted to download. Then I had to name the MP3, open **Kid3** to set the artist and song title, search Google Images for some suitable band or album artwork, and make sure the image was square so the little player would display it properly. Every song involved the same fiddly work.

I didn't want to spend an evening fixing ID3 tags when I could spend it choosing the next few songs. So I wrote **MusicGrab**, a little CLI that automates those steps:

1. Take a YouTube URL and an output folder.
2. Read the video title and try to recognize the artist using `bands.txt`, a local catalog of 1,000 bands and groups, plus the uploading channel's name.
3. Extract the audio to MP3 using `yt-dlp` and `ffmpeg`.
4. Write the artist and song title directly into the MP3's tags.
5. *Optionally*, find a picture on Google Images through SerpApi or use a local picture, crop it to a square, and embed it as cover art.
6. Save an `Artist - Song Title.mp3` file that can be copied to the player.

This is a small tool built around one family's workflow, not a universal music-library manager. If the artist guess is wrong, you can override it. If the artwork looks bad, you can choose another image. The parent is still the curator.

> **A distinction worth making:** the *listening experience* is offline. Preparing the music on a computer can involve YouTube, Google Images, and an API. This project doesn't pretend the entire supply chain is internet-free; it keeps the internet out of the child's music player experience.

## Build your own

You need a computer, a simple MP3 player capable of accepting your music files, and music you're authorized to download or convert. The commands below are for macOS, but the Python tool itself is not limited to Macs.

### 1. Install dependencies

Install `yt-dlp`, `ffmpeg`, and Python with Homebrew:

```bash
brew install yt-dlp ffmpeg python
```

From this project folder, set up a Python virtual environment and install the Python libraries:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Check the command-line utilities:

```bash
yt-dlp --version
ffmpeg -version
ffprobe -version
```

### 2. (Optional) Configure artwork search

**You can skip this step.** Cover art is entirely optional: without it, MusicGrab still saves a correctly named MP3 with artist and title tags. Pictures are a nice extra for kids who can't read the screen yet. 

I found this particularly time consuming, but you could still do it manually.

To search for artwork automatically, MusicGrab uses [SerpApi's Google Images results API](https://serpapi.com/images-results) to fetch candidate artwork. **SerpApi is a third-party service, not an official free Google Images API.** It requires an API key, and account quotas or fees may apply.

Get a key from [SerpApi](https://serpapi.com/), then set it in your terminal:

```bash
export SERPAPI_API_KEY='PASTE_YOUR_API_KEY_HERE'
```

Keep the key private. If you want it available in future Terminal sessions, add the export to your local `~/.zshrc`, **not** to files committed to GitHub.

Don't want another service in your life? Fair enough. You can instead point the script at an image you already have permission to use with `--art-file`, or leave artwork out entirely.

### 3. Make an MP3

The simplest version needs only a URL and a folder:

```bash
python musicgrab.py \
  --url 'https://youtu.be/VIDEO_ID' \
  --output-dir "$HOME/Music/Mixtapes"
```

Replace `VIDEO_ID` with the ID of a video you have permission to download. The script names the output `Artist - Song Title.mp3` and writes ID3v2.3 artist, album artist, and song title tags.

To add cover art from Google Images (requires the SerpApi key from step 2):

```bash
python musicgrab.py \
  --url 'https://youtu.be/VIDEO_ID' \
  --art-query 'Fleetwood Mac Rumours album cover' \
  --output-dir "$HOME/Music/Mixtapes"
```

Or use a local picture, without a SerpApi key:

```bash
python musicgrab.py \
  --url 'https://youtu.be/VIDEO_ID' \
  --art-file "$HOME/Pictures/cover.jpg" \
  --output-dir "$HOME/Music/Mixtapes"
```

If a Google Images picture can't be downloaded, MusicGrab prints a warning and still saves the song without one. If the artist guess looks wrong, add `--artist` and `--title` (see below).

The script doesn't invent an album name from a photo. If you know the actual album, pass `--album`.

### 4. Copy the music to your player

Move the finished MP3 files to the device using the method its instructions support (for example, USB file transfer or a removable card). Safely eject it, then try a song and check whether the cover image shows up. The square art is designed to improve compatibility, but displays differ between cheap MP3 players.

You can curate the folder yourself. A handful of great songs is a perfectly good first mixtape.

## CLI options

| Flag | What it does |
| --- | --- |
| `--url 'YOUTUBE_URL'` | **Required.** Video to process. |
| `--output-dir '/path/to/music'` | **Required.** Where the completed MP3 goes. |
| `--artist 'Foo Fighters'` | Overrides artist inference. Useful for covers, collaborations, and messy titles. |
| `--title 'Everlong'` | Overrides the guessed song title. |
| `--album 'The Colour and the Shape'` | Adds a known album to the ID3 tags. |
| `--dry-run` | Inspects the likely filename and metadata without downloading. |
| `--art-query 'search terms'` | *Optional.* Searches Google Images (via SerpApi) for cover art. |
| `--art-file '/path/to/cover.png'` | *Optional.* Embeds a local image as cover art. Use instead of `--art-query`. |
| `--list-art` | With `--art-query`: lists the first ten Google Images results and their source links, then exits. |
| `--image-index 3` | With `--art-query`: chooses a particular search result, indexed from zero. |
| `--bands-file '/path/to/bands.txt'` | Uses your own newline-delimited band catalog. |
| `--ffmpeg-location '/path/to/bin'` | Specifies a custom `ffmpeg`/`ffprobe` location. |

Preview a track before downloading:

```bash
python musicgrab.py \
  --url 'https://youtu.be/VIDEO_ID' \
  --output-dir "$HOME/Music/Mixtapes" \
  --dry-run
```

Inspect artwork options before downloading audio:

```bash
python musicgrab.py \
  --url 'https://youtu.be/VIDEO_ID' \
  --art-query 'Fleetwood Mac band photo' \
  --output-dir "$HOME/Music/Mixtapes" \
  --list-art
```

Then rerun with `--image-index 2`, for example, if you prefer the third result. Some image-hosting sites block automated downloads; another index or `--art-file` may work better.

## How MusicGrab works

- `yt-dlp` reads the video title, uploading channel, and YouTube-provided music artist/track metadata when available.
- `bands.txt` recognizes artists by comparing full name segments in titles such as `Band - Song` or `Song - Band`. It avoids naive substring matches: a song called *Heart of Glass* isn't automatically by Heart. Some long band names can also be recognized at the start of undelimited titles.
- For artists outside the catalog (most solo artists), MusicGrab checks whether a title segment matches the uploading channel's name (e.g. `Rick Astley - Never Gonna Give You Up` on the Rick Astley channel). Failing that, it uses the first part of an `Artist - Song` title and prints a note asking you to check it.
- `yt-dlp` and `ffmpeg` extract and convert audio to MP3. Mutagen writes artist/title tags as ID3v2.3, so there's no manual Kid3 step.
- *Optional artwork:* SerpApi supplies Google Images candidates; the script prefers images with adequate resolution and a roughly square shape, then downloads one it can use. Pillow converts the chosen image (or your `--art-file`) to an **800 × 800 JPEG**, and Mutagen embeds it as a front-cover `APIC` frame.
- Existing files are never overwritten. A video that's already in the folder is skipped; if a *different* video wants the same filename, MusicGrab adds the YouTube video ID.

### About the 1,000 bands

`bands.txt` is a **curated recognition dictionary**, biased toward rock and roll and groups with American audiences since the 1960s, plus notable artists from other genres. It contains exactly 1,000 unique band/group names. **It is not a Billboard-verified popularity ranking** or a complete list of musicians.

Edit it freely, one band per line. Solo artists, covers, collaborations, unofficial video titles, and ambiguous naming are all reasons the automatic guess might be wrong. Use `--artist` or `--title` to correct it. When a guess isn't backed by the catalog or the channel name, MusicGrab prints a note; when there's no usable signal at all, it uses `Unknown Artist` rather than guessing wildly.

## Limitations, rights, and common sense

This repository provides **software and instructions, not music downloads or an album-art collection**. Use MusicGrab only for audio you own, created, or have permission to download and convert. Respect creators' rights, artwork licenses, and the terms of the services you access. Nothing here grants permission to download copyrighted music or reuse copyrighted artwork.

- MP3 conversion can't restore fidelity lost in the source upload.
- A square embedded image helps display compatibility but doesn't guarantee every player will render artwork.
- Image search sometimes returns the wrong band, cover, or performance photograph. The chosen image is not proof of album attribution.
- Automatic artwork (`--art-query`) requires a SerpApi account/key and may incur usage costs. Some image URLs won't allow automated downloading.
- This tool processes **one video at a time**, not an entire playlist or channel. For many songs, loop over a list of URLs (see [how_to_use_this.md](how_to_use_this.md#9-an-evening-workflow-for-many-songs)).
- Music metadata on YouTube is inconsistent. Always inspect a few finished files before loading the player's library.

## Tests and troubleshooting

Run the bundled offline test suite (no network or API key needed):

```bash
python -m unittest discover -s tests -v
```

If something goes wrong:

- **`ffmpeg and ffprobe not found`**: Run `brew install ffmpeg`, verify both commands are on your PATH, or pass `--ffmpeg-location`.
- **`--art-query needs SERPAPI_API_KEY`**: Set the environment variable, use `--art-file`, or leave out `--art-query` to save the song without a picture.
- **Wrong artist or title**: Try `--dry-run`, then set `--artist` and `--title` explicitly.
- **Wrong picture**: Adjust the search terms, run `--list-art`, and choose `--image-index`.
- **A download is blocked**: Update `yt-dlp` and confirm that the source permits access. This tool doesn't bypass access controls.

## What's in the repository

```text
musicgrab.py            Python CLI that prepares one tagged MP3
bands.txt               Curated 1,000-band lookup file, one name per line
requirements.txt        Python dependencies
how_to_use_this.md      Deeper explainer for each component and tradeoff
README.md               The story, buying decision, and setup guide
tests/test_musicgrab.py Offline unit tests
```

Possible future improvements include MusicBrainz-backed artist matching, album-specific cover lookup, an interactive artwork picker, and batch processing.

## The point

The thing I wanted to build wasn't really an MP3 downloader. It was a way to give my kid a little piece of music culture that doesn't depend on being online, being sold something, or being told what to listen to next.

A cheap player. A growing collection. A few songs picked by someone who loves him.

**Make music dumb again. Kids deserve mixtapes.**
