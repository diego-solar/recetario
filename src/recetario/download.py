"""Downloads the videos of the collection, one at a time. Safe to stop and run again.

Ids given as arguments go first. An id that is not in the collection is ignored.
"""

import random
import sys
import time

import yt_dlp

from .collection import load_collection
from .paths import VIDEOS


def main() -> int:
    VIDEOS.mkdir(parents=True, exist_ok=True)
    options = {
        "format": "b[height<=720]/b",
        "outtmpl": str(VIDEOS / "%(id)s.%(ext)s"),
        "writesubtitles": True,
        "subtitleslangs": ["all"],
        "retries": 3,
        "quiet": True,
        "noprogress": True,
        "no_warnings": True,
    }
    failed = []
    first = set(sys.argv[1:])
    videos = sorted(load_collection(), key=lambda v: v.id not in first)
    with yt_dlp.YoutubeDL(options) as ydl:
        for n, video in enumerate(videos, 1):
            if (VIDEOS / f"{video.id}.mp4").exists():
                continue
            try:
                ydl.download([video.url])
                print(f"{n}/{len(videos)} {video.id} ok", flush=True)
            except yt_dlp.utils.DownloadError as error:
                failed.append(video.id)
                print(f"{n}/{len(videos)} {video.id} FAILED {error}", flush=True)
            time.sleep(random.uniform(3, 7))
    print(f"done, {len(failed)} failed", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
