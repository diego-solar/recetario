"""Looks for private content in every version of every file that git has stored.

Without the private folder (in CI) it checks paths, file types and key patterns.
With it, it also searches for the real key and for the text of captions, subtitles, extracted recipes and notes.
"""

import json
import re
import subprocess
import sys

from recetario.collection import load_collection
from recetario.extract import read_key
from recetario.notes import load_notes
from recetario.paths import COLLECTION, EXTRACTIONS, ROOT, VIDEOS

FORBIDDEN_PATH = re.compile(
    r"^(context|private|dist)/|(^|/)\.env($|\.(?!example$))|\.(mp4|m4a|webm|vtt|srt|jpe?g|webp|gif|info\.json)$"
)
ALLOWED_PATHS = {"docs/media/demo.gif"}  # recorded by tools/showcase.py from the invented recipes
KEY = re.compile(rb"AIza[\w-]{30,}|AQ\.[\w-]{30,}|gh[pousr]_\w{30,}|-----BEGIN [A-Z ]*PRIVATE KEY")
WINDOW = 40


def git(*args: str, data: bytes | None = None) -> bytes:
    return subprocess.run(["git", *args], cwd=ROOT, input=data, capture_output=True, check=True).stdout


def blobs() -> dict[str, tuple[str, bytes]]:
    """Path and content of every blob reachable from any ref."""
    paths = {}
    for line in git("rev-list", "--objects", "--all").decode().splitlines():
        sha, _, path = line.partition(" ")
        if path:
            paths[sha] = path
    raw, found, at = git("cat-file", "--batch", data="\n".join(paths).encode() + b"\n"), {}, 0
    while at < len(raw):
        end = raw.index(b"\n", at)
        sha, kind, size = raw[at:end].decode().split()
        if kind == "blob":
            found[sha] = (paths[sha], raw[end + 1 : end + 1 + int(size)])
        at = end + 2 + int(size)
    return found


def normal(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def windows(text: str) -> set[str]:
    text = normal(text)
    return {text[i : i + WINDOW] for i in range(len(text) - WINDOW + 1)}


def private_texts() -> list[str]:
    texts = [v.caption for v in load_collection()] + [v.id for v in load_collection()]
    for path in VIDEOS.glob("*.vtt"):
        lines = path.read_text(encoding="utf-8").splitlines()
        texts.append(" ".join(line for line in lines if line and "-->" not in line and line != "WEBVTT"))
    for record in load_notes().values():
        texts += [text for note in record.answer.notes for text in (note.text, note.quote)]
        texts += [brand.quote for brand in record.answer.brands]
    for path in EXTRACTIONS.glob("*.json"):
        extraction = json.loads(path.read_text(encoding="utf-8")).get("extraction") or {"recipes": []}
        for recipe in extraction["recipes"]:
            texts += [recipe["summary"], *recipe["steps"]]
    return texts


def main() -> int:
    history = blobs()
    paths = {path for path, _ in history.values()} - ALLOWED_PATHS
    problems = [f"{path}: forbidden path" for path in sorted(paths) if FORBIDDEN_PATH.search(path)]
    problems += [f"{path}: looks like a key" for path, content in history.values() if KEY.search(content)]
    messages = git("log", "--all", "--format=%an %ae %B").decode()
    private = COLLECTION.exists()
    if private:
        secret = read_key().encode()
        ids = [v.id for v in load_collection()]
        needles = set().union(*(windows(text) for text in private_texts()))
        texts = [(path, content) for path, content in history.values() if b"\0" not in content[:4096]]
        for path, content in [*texts, ("commit messages", messages.encode())]:
            text = normal(content.decode("utf-8", errors="replace"))
            if secret in content:
                problems.append(f"{path}: contains the Gemini key")
            if any(i in text for i in ids):
                problems.append(f"{path}: contains the id of a video")
            shared = {text[i : i + WINDOW] for i in range(len(text) - WINDOW + 1)} & needles
            if shared:
                problems.append(f"{path}: shares text with private content: {min(shared)!r}")
        print(f"compared with {len(needles)} fragments of private text")
    print(f"{len(history)} file versions in {len(git('rev-list', '--all').split())} commits")
    print(*problems or ["nothing private found"], sep="\n")
    return bool(problems)


if __name__ == "__main__":
    sys.exit(main())
