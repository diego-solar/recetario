"""Draws the frames of a video on one sheet, to label it by eye. Usage: contact_sheet.py OUT_DIR FRAMES VIDEO..."""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import av
from PIL import Image, ImageDraw


def sheet(path: Path, count: int, columns: int = 6, width: int = 250) -> Image.Image:
    with av.open(str(path)) as container:
        stream = container.streams.video[0]
        duration = float(container.duration / av.time_base)
        tiles = []
        for n in range(count):
            second = duration * (n + 0.5) / count
            container.seek(int(second * av.time_base))
            frame = None
            for frame in container.decode(stream):
                if frame.time >= second:
                    break
            if frame is None:
                continue
            tile = frame.to_image()
            tile = tile.resize((width, tile.height * width // tile.width))
            ImageDraw.Draw(tile).text(
                (5, 5), f"{second:.0f}s", fill="yellow", stroke_width=2, stroke_fill="black"
            )
            tiles.append(tile)
    height = max(t.height for t in tiles)
    canvas = Image.new("RGB", (columns * width, -(-len(tiles) // columns) * height))
    for n, tile in enumerate(tiles):
        canvas.paste(tile, (n % columns * width, n // columns * height))
    return canvas


def main() -> None:
    out, count = Path(sys.argv[1]), int(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)

    def work(name: str) -> None:
        path = Path(name)
        target = out / f"{path.stem}.jpg"
        if not target.exists():
            sheet(path, count).save(target, quality=80)

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(work, sys.argv[3:]))


if __name__ == "__main__":
    main()
