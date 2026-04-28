import argparse
import os
import re
import sys

import yt_dlp
from youtube_transcript_api import (
    NoTranscriptFound,
    TranscriptsDisabled,
    YouTubeTranscriptApi,
)


def sanitize_name(name: str) -> str:
    sanitized = re.sub(r'[\\/*?:"<>|]', "_", name)
    sanitized = sanitized.strip(". ")
    return sanitized or "untitled"


def format_transcript(entries, timestamps: bool) -> str:
    lines = []
    for entry in entries:
        text = (entry.text if hasattr(entry, "text") else entry["text"]).strip()
        start = entry.start if hasattr(entry, "start") else entry["start"]
        if not text:
            continue
        lines.append(f"[{start:.1f}s] {text}" if timestamps else text)
    return "\n".join(lines)


def unique_filepath(folder: str, base_name: str, video_id: str) -> str:
    path = os.path.join(folder, f"{base_name}.txt")
    if not os.path.exists(path):
        return path
    return os.path.join(folder, f"{base_name}_{video_id}.txt")


def fetch_playlist_info(url: str):
    ydl_opts = {
        "quiet": True,
        "extract_flat": True,
        "skip_download": True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)

    # Single video — no "entries" key
    if info.get("_type") != "playlist" and "entries" not in info:
        title = info.get("title") or info.get("id") or "video"
        return title, [{"id": info["id"], "title": title}]

    # Playlist
    title = info.get("title") or "playlist"
    entries = [
        {"id": e["id"], "title": e.get("title") or e["id"]}
        for e in info.get("entries", [])
        if e and e.get("id")
    ]
    return title, entries


def crawl(playlist_url: str, timestamps: bool) -> None:
    print(f"Loading playlist: {playlist_url}")
    try:
        playlist_title, videos = fetch_playlist_info(playlist_url)
    except Exception as e:
        print(f"ERROR: Could not load playlist — {e}")
        sys.exit(1)

    folder_name = sanitize_name(playlist_title)
    os.makedirs(folder_name, exist_ok=True)
    print(f'Playlist: "{playlist_title}"')
    print(f'Output folder: "{folder_name}"')
    print(f"Videos found: {len(videos)}\n")

    if not videos:
        print("No videos found in this playlist.")
        return

    total = len(videos)
    saved = skipped = 0
    ytt_api = YouTubeTranscriptApi()

    for i, video in enumerate(videos, start=1):
        vid_id = video["id"]
        vtitle = video["title"]
        print(f"[{i}/{total}] {vtitle}")

        base_name = sanitize_name(vtitle)
        filepath = unique_filepath(folder_name, base_name, vid_id)

        try:
            transcript_list = ytt_api.list(vid_id)
            transcript = next(iter(transcript_list))
            entries = transcript.fetch()
            text = format_transcript(entries, timestamps)
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(f"{vtitle}\n{'=' * len(vtitle)}\n\n{text}\n")
            print(f"  -> Saved: {os.path.basename(filepath)} [{transcript.language}]")
            saved += 1
        except (TranscriptsDisabled, NoTranscriptFound):
            print(f"  -> WARNING: No transcript available, skipping.")
            skipped += 1
        except Exception as e:
            print(f"  -> ERROR: {e}, skipping.")
            skipped += 1

    print(f"\nDone. {saved} saved, {skipped} skipped.")
    print(f'Transcripts are in: "{folder_name}/"')


def main():
    parser = argparse.ArgumentParser(
        description="Download transcripts for every video in a YouTube playlist."
    )
    parser.add_argument("playlist_url", help="URL of the YouTube playlist")
    parser.add_argument(
        "--timestamps",
        action="store_true",
        help="Prefix each line with its timestamp (e.g. [12.3s])",
    )
    args = parser.parse_args()
    crawl(args.playlist_url, args.timestamps)


if __name__ == "__main__":
    main()
