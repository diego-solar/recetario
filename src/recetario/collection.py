"""Reads the private listing of the collection. Nothing outside this listing is ever downloaded."""

import json
from dataclasses import dataclass

from .paths import COLLECTION


@dataclass(frozen=True)
class Video:
    id: str
    url: str
    creator: str
    creator_url: str
    caption: str
    duration: int
    creator_name: str = ""


def load_collection() -> list[Video]:
    entries = json.loads(COLLECTION.read_text(encoding="utf-8"))["entries"]
    return [
        Video(
            id=e["id"],
            url=e["url"],
            creator=e["uploader"],
            creator_url=f"https://www.tiktok.com/@{e['uploader']}",
            caption=e.get("description") or "",
            duration=e["duration"],
            creator_name=e.get("channel") or e["uploader"],
        )
        for e in entries
    ]
