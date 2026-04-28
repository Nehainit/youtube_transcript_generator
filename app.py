import os
import re

import streamlit as st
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


def unique_filepath(folder: str, base_name: str, video_id: str) -> str:
    path = os.path.join(folder, f"{base_name}.txt")
    if not os.path.exists(path):
        return path
    return os.path.join(folder, f"{base_name}_{video_id}.txt")


def format_transcript(entries, timestamps: bool) -> str:
    lines = []
    for entry in entries:
        text = (entry.text if hasattr(entry, "text") else entry["text"]).strip()
        start = entry.start if hasattr(entry, "start") else entry["start"]
        if not text:
            continue
        lines.append(f"[{start:.1f}s] {text}" if timestamps else text)
    return "\n".join(lines)


def fetch_playlist_info(url: str):
    """Return (title, list of {id, title}) for a playlist or single video."""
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


# ── UI ────────────────────────────────────────────────────────────────────────

st.title("YouTube Playlist Transcript Crawler")

playlist_url = st.text_input(
    "Paste playlist URL",
    placeholder="https://www.youtube.com/playlist?list=...",
)
timestamps = st.checkbox("Include timestamps")
start = st.button("Download Transcripts", disabled=not playlist_url.strip())

if start and playlist_url.strip():
    status = st.empty()
    log = st.container()

    status.info("Loading playlist info...")
    try:
        playlist_title, videos = fetch_playlist_info(playlist_url.strip())
    except Exception as e:
        status.error(f"Could not load playlist: {e}")
        st.stop()

    folder_name = sanitize_name(playlist_title)
    os.makedirs(folder_name, exist_ok=True)

    log.write(f"**Playlist:** {playlist_title}")
    log.write(f"**Output folder:** `{folder_name}/`")
    log.write(f"**Videos found:** {len(videos)}")

    if not videos:
        status.warning("No videos found in this playlist.")
        st.stop()

    progress = st.progress(0, text="Starting...")
    saved = skipped = 0
    total = len(videos)
    ytt_api = YouTubeTranscriptApi()

    for i, video in enumerate(videos, start=1):
        vid_id = video["id"]
        vtitle = video["title"]
        progress.progress(i / total, text=f"[{i}/{total}] {vtitle}")

        base_name = sanitize_name(vtitle)
        filepath = unique_filepath(folder_name, base_name, vid_id)

        try:
            # List all available transcripts and pick the first one (any language)
            transcript_list = ytt_api.list(vid_id)
            transcript = next(iter(transcript_list))
            entries = transcript.fetch()
            text = format_transcript(entries, timestamps)
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(f"{vtitle}\n{'=' * len(vtitle)}\n\n{text}\n")
            log.success(f"[{i}/{total}] Saved: {os.path.basename(filepath)} [{transcript.language}]")
            saved += 1
        except (TranscriptsDisabled, NoTranscriptFound) as e:
            log.warning(f"[{i}/{total}] No transcript: {vtitle}")
            skipped += 1
        except Exception as e:
            log.error(f"[{i}/{total}] Error ({vtitle}): {e}")
            skipped += 1

    progress.empty()
    status.success(f"Done — {saved} saved, {skipped} skipped. Folder: `{folder_name}/`")
