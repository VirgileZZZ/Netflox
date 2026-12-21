# Netflox

Your own series, anime and films, browsed and played like a streaming service, straight from the files on your disk. No account, no cloud, no server to install.

*The interface and the code comments are in French. This page is a short tour in English; the [French README](README.md) has every detail.*

## What it does

- **Library**: posters, seasons, episodes, resume where you stopped, favourites, categories, your own star ratings and IMDb ratings (filled in automatically), a season × episode IMDb heatmap, and a "new episode" badge.
- **Search** across series, categories and episodes, typo-tolerant, and **inside the dialogue**: type a line you remember and jump to that exact second.
- **Player**: `.vtt`, `.srt` and `.ass` subtitles, alternate audio tracks, skip intro, auto-play next, hover previews, keyboard shortcuts, picture-in-picture, media keys.
- **No spoilers**: unwatched episodes get blurred thumbnails and hidden titles and ratings.
- **Edits**: a vertical, phone-style feed of fan edits that only shows the ones that spoil nothing you haven't seen yet. Loudness is measured with ffmpeg (EBU R128) so every edit plays at the same level, and duplicates are detected.
- **Your year**: hours watched per month, top series, biggest day, and a shareable image.
- **Scans and documents**: a page-by-page reader (manga right-to-left, webtoons left-to-right, remembered per series), PDF, Markdown and text.
- **Sharing**: a link for your phone or TV on the same network, or a temporary public link through a Cloudflare tunnel, with a QR code. Friends can create a light account to keep their progress, and download an episode to watch offline (on the internet link only: browsers allow it over https).

## Getting started

**On this computer**: open `index.html` in Chrome, Edge or Opera and pick your `videos/` folder. The browser remembers it.

**The desktop app** (`app/`, Rust + WebView2, about 1.5 MB): the same page in its own window. It reopens your folder by itself, turns on RTX Video Super Resolution, starts sharing in one click (link and QR code shown in the page), offers updates from GitHub releases (checked against their SHA-256 digest, never installed without your click), and installs itself per user with a Start menu entry and a clean uninstaller. Build it with `cd app` then `cargo build --release --locked` (Rust 1.82+). The exe is not code-signed, so Windows SmartScreen asks for confirmation the first time.

**From another device**: run `partager.bat` (Python 3.8+), or `partager.bat local` / `partager.bat internet`. Internet mode needs `cloudflared` (`winget install --id Cloudflare.cloudflared`).

## Folder layout

```
videos/
  series-name/
    series-name.jpg          ← poster (optional)
    saison1/
      series-name_1.mp4
      sous-titres/
        series-name_1.en.vtt
      audio/
        series-name_1.fr.m4a ← another language, played instead of the video's own
    edits/                   ← fan edits for the feed
```

Browsers play `.mp4` (best), `.webm` and `.ts`, not `.mkv`. `Convertir-Video.bat` converts anything to a browser-friendly MP4.

## How it is built

Plain HTML, CSS and classic scripts, with no build step and no framework, because a page opened from `file://` cannot load ES modules. The sharing server is a single Python file using only the standard library (Pillow optional). [ARCHITECTURE.md](ARCHITECTURE.md) (in French) explains the load order, where data lives and how the app talks to the page.

## Tests

`pip install -r requirements-dev.txt`, `playwright install chrome`, plus ffmpeg and Node, then `python test/lancer.py`. Scenarios run in headless Chrome on a throwaway library; app tests drive the real exe with its window off-screen. CI runs the secret scanner, syntax checks, unit tests, the server security suite, backups, and the app build and tests.

## Credits

`.ts` playback uses [mpegts.js](https://github.com/xqq/mpegts.js) (Apache 2.0, copy in `assets/`).
