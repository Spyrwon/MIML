#!/usr/bin/env python3
"""
MIML step 1: download tracks from YouTube Music into a local, tagged library.

    ytm_download.py URL [URL ...]            # songs, albums or playlists
    ytm_download.py --history                # recently played
    ytm_download.py --liked --limit 200      # liked songs
    ytm_download.py --playlist PLxxxx        # one of your playlists
    ytm_download.py --list-playlists         # show your playlists + ids

Files land in  MUSIC_DIR/<Artist>/<Album>/<Track> [<videoId>].opus
with title / artist / album / year and square cover art embedded.
Anything already downloaded is skipped (tracked in MUSIC_DIR/.archive.txt).
"""

import argparse
import os
import sys
from pathlib import Path

from yt_dlp import YoutubeDL

MUSIC_DIR = Path(os.environ.get("MIML_MUSIC_DIR", "~/Music/miml")).expanduser()
AUTH_FILE = Path(os.environ.get("MIML_YTM_AUTH", "~/.config/miml/browser.json")).expanduser()
COOKIES = os.environ.get("MIML_COOKIES")  # optional cookies.txt (Netscape format)
AUDIO_FORMAT = os.environ.get("MIML_FORMAT", "opus")  # opus = no re-encode; or mp3 / m4a

# Crop YouTube's 16:9 thumbnails (black bars around the cover) down to a square.
SQUARE_CROP = "crop='if(gt(ih,iw),iw,ih)':'if(gt(iw,ih),ih,iw)'"


def ydl_options() -> dict:
    opts = {
        "format": "bestaudio/best",
        "outtmpl": str(
            MUSIC_DIR
            / "%(artist,uploader)s"
            / "%(album,Singles)s"
            / "%(track,title)s [%(id)s].%(ext)s"
        ),
        "download_archive": str(MUSIC_DIR / ".archive.txt"),
        "writethumbnail": True,
        "ignoreerrors": True,  # one bad track shouldn't kill a playlist
        "postprocessors": [
            {"key": "FFmpegExtractAudio", "preferredcodec": AUDIO_FORMAT},
            {"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"},
            {"key": "FFmpegMetadata", "add_metadata": True},
            {"key": "EmbedThumbnail", "already_have_thumbnail": False},
        ],
        "postprocessor_args": {
            "thumbnailsconvertor+ffmpeg_o": ["-c:v", "mjpeg", "-vf", SQUARE_CROP],
        },
    }
    if COOKIES:
        opts["cookiefile"] = COOKIES
    return opts


def download(urls: list[str]) -> None:
    if not urls:
        print("Nothing to download.")
        return
    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {len(urls)} item(s) into {MUSIC_DIR}")
    with YoutubeDL(ydl_options()) as ydl:
        ydl.download(urls)


# --- YouTube Music account (history / liked / playlists) -------------------

def ytmusic():
    from ytmusicapi import YTMusic

    if not AUTH_FILE.exists():
        sys.exit(
            f"No auth file at {AUTH_FILE}.\n"
            f"Run:  ytmusicapi browser --file {AUTH_FILE}\n"
            "and paste request headers from a logged-in music.youtube.com tab."
        )
    return YTMusic(str(AUTH_FILE))


def track_urls(tracks: list[dict]) -> list[str]:
    # music.youtube.com URLs make yt-dlp pull the music metadata (album, artists...)
    return [
        f"https://music.youtube.com/watch?v={t['videoId']}"
        for t in tracks
        if t.get("videoId")
    ]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("urls", nargs="*", help="YouTube Music song / album / playlist URLs")
    p.add_argument("--history", action="store_true", help="download recently played tracks")
    p.add_argument("--liked", action="store_true", help="download liked songs")
    p.add_argument("--playlist", action="append", default=[], metavar="ID", help="download a playlist by id")
    p.add_argument("--list-playlists", action="store_true", help="print your library playlists")
    p.add_argument("--limit", type=int, default=100, help="max tracks for --liked (default 100)")
    a = p.parse_args()

    urls = list(a.urls)

    if a.history or a.liked or a.playlist or a.list_playlists:
        yt = ytmusic()
        if a.list_playlists:
            for pl in yt.get_library_playlists(limit=None):
                print(f"{pl['playlistId']:<40} {pl['title']}  ({pl.get('count', '?')} tracks)")
            return
        if a.history:
            urls += track_urls(yt.get_history())
        if a.liked:
            urls += track_urls(yt.get_liked_songs(limit=a.limit)["tracks"])
        for pid in a.playlist:
            urls += track_urls(yt.get_playlist(pid, limit=None)["tracks"])

    if not (urls or a.history or a.liked or a.playlist):
        p.print_help()
        return

    download(list(dict.fromkeys(urls)))  # dedupe, keep order


if __name__ == "__main__":
    main()