"""Downloads the videos of the collection, one at a time. Safe to stop and run again.

Ids given as arguments go first. An id that is not in the collection is ignored.
A photo post becomes a silent video that shows each photo for a few seconds.
"""

import io
import random
import sys
import time
from pathlib import Path

import yt_dlp

from .collection import Video, load_collection
from .paths import VIDEOS

SECONDS_PER_PHOTO = 3
PHOTO_SIZE = (720, 1280)


def read_photos(ydl: yt_dlp.YoutubeDL, video: Video) -> list[bytes]:
    """yt-dlp only downloads the music of a photo post, but the page it reads lists the photos."""
    page, _ = ydl.get_info_extractor("TikTok")._extract_web_data_and_status(video.url, video.id)
    images = (page.get("imagePost") or {}).get("images", [])
    return [ydl.urlopen(image["imageURL"]["urlList"][0]).read() for image in images]


def write_slideshow(photos: list[bytes], path: Path) -> None:
    import av
    from PIL import Image, ImageOps

    temporary = path.with_suffix(".tmp.mp4")
    with av.open(temporary, "w") as container:
        stream = container.add_stream("libx264", rate=1)
        codec = stream.codec_context
        codec.width, codec.height = PHOTO_SIZE
        codec.pix_fmt = "yuv420p"
        for photo in photos:
            image = ImageOps.pad(Image.open(io.BytesIO(photo)).convert("RGB"), PHOTO_SIZE)
            for _ in range(SECONDS_PER_PHOTO):
                container.mux(stream.encode(av.VideoFrame.from_image(image)))
        container.mux(stream.encode())
    temporary.replace(path)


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
            path = VIDEOS / f"{video.id}.mp4"
            if path.exists():
                continue
            try:
                ydl.download([video.url])
                if not path.exists():
                    write_slideshow(read_photos(ydl, video), path)
                print(f"{n}/{len(videos)} {video.id} ok", flush=True)
            except yt_dlp.utils.DownloadError as error:
                failed.append(video.id)
                print(f"{n}/{len(videos)} {video.id} FAILED {error}", flush=True)
            time.sleep(random.uniform(3, 7))
    print(f"done, {len(failed)} failed", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
