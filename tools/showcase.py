"""Records the screenshots and the animated tour of the README, always from the demo with invented recipes.

Usage: showcase.py [stills] [tour]. Without arguments it records both.
"""

import io
import sys
import tempfile
from base64 import b64decode
from itertools import pairwise
from pathlib import Path

from PIL import Image
from playwright.sync_api import Page, sync_playwright
from serve import serving

from recetario.build import collect_versions, compile_data, write_site
from recetario.demo import demo_notes, demo_records, demo_videos
from recetario.paths import ROOT

OUT = ROOT / "docs" / "media"
PICKS = {
    "granos": ["arroz"],
    "carnes": ["pechuga de pollo"],
    "salsas": ["salsa de soya", "mirin"],
    "dulces": ["azúcar"],
    "verduras": ["ajo", "cebolla", "cebollín"],
}
FRAME_MS = 70
LAST_FRAME_MS = 2500
SHOW_TAPS = """addEventListener("pointerdown", ({ clientX: x, clientY: y }) => {
  const ring = document.createElement("i");
  ring.style = `position:fixed;left:${x - 22}px;top:${y - 22}px;width:44px;height:44px;border-radius:50%;
    background:#ffe08a88;border:2px solid #ffe08a;z-index:99;pointer-events:none`;
  document.documentElement.append(ring);
  setTimeout(() => ring.remove(), 350);
}, true)"""


def pick(page: Page, pause: int = 0) -> None:
    for food_type, names in PICKS.items():
        page.get_by_role("tab", name=food_type).tap()
        page.wait_for_timeout(pause)
        for name in names:
            page.get_by_role("button", name=name, exact=True).tap()
            page.wait_for_timeout(pause)


def cook(page: Page) -> None:
    page.get_by_role("button", name="Cocinar").tap()
    page.locator(".group").first.wait_for()


def colors(image: Image.Image) -> Image.Image:
    return image.quantize(256, dither=Image.Dither.NONE)


def screenshots(page: Page) -> None:
    def shoot(name: str) -> None:
        colors(Image.open(io.BytesIO(page.screenshot())).convert("RGB")).save(OUT / name, optimize=True)

    pick(page)
    shoot("ingredients.png")
    cook(page)
    shoot("suggestions.png")
    page.get_by_role("link", name="Recetario", exact=True).tap()
    page.locator(".dishes a").first.wait_for()
    shoot("dishes.png")
    page.locator(".dishes a", has_text="Arroz del faro").tap()
    page.locator(".card").wait_for()
    shoot("recipe.png")
    page.get_by_role("button", name="a las compras").tap()
    page.get_by_role("link", name="Cocinar paso a paso").tap()
    page.get_by_role("link", name="Siguiente").tap()
    page.get_by_role("heading", name="Paso 2").wait_for()
    shoot("cook.png")
    page.locator(".back").tap()
    page.get_by_role("link", name="Ver la lista de compras").tap()
    page.locator(".shopping").first.wait_for()
    shoot("shopping.png")


def tour(page: Page) -> None:
    frames = []
    session = page.context.new_cdp_session(page)

    def keep(event: dict) -> None:
        frames.append((event["metadata"]["timestamp"] * 1000, b64decode(event["data"])))
        session.send("Page.screencastFrameAck", {"sessionId": event["sessionId"]})

    def scroll(selector: str) -> None:
        page.locator(selector).first.evaluate(
            "e => e.scrollIntoView({ behavior: 'smooth', block: 'center' })"
        )
        page.wait_for_timeout(1700)

    session.on("Page.screencastFrame", keep)
    session.send("Page.startScreencast", {"format": "png"})
    page.wait_for_timeout(900)
    pick(page, pause=300)
    page.wait_for_timeout(500)
    cook(page)
    page.wait_for_timeout(2600)
    page.locator(".dishes a", has_text="Arroz del faro").tap()
    page.wait_for_timeout(1500)
    scroll(".steps")
    scroll(".variation")
    session.send("Page.stopScreencast")

    kept = frames[:1]
    for frame in frames[1:]:
        if frame[0] - kept[-1][0] >= FRAME_MS:
            kept.append(frame)
        else:
            kept[-1] = (kept[-1][0], frame[1])
    images = [colors(Image.open(io.BytesIO(png)).convert("RGB")) for _, png in kept]
    times = [time for time, _ in kept]
    durations = [round(b - a) for a, b in pairwise(times)] + [LAST_FRAME_MS]
    images[0].save(OUT / "demo.gif", save_all=True, append_images=images[1:], duration=durations, loop=0)
    print(f"{len(images)} frames, {sum(durations) / 1000:.1f} s")


RECORDINGS = {
    "stills": (screenshots, {"device_scale_factor": 2, "reduced_motion": "reduce"}),
    "tour": (tour, {"device_scale_factor": 1}),
}


def main() -> int:
    chosen = sys.argv[1:] or RECORDINGS
    OUT.mkdir(parents=True, exist_ok=True)
    data = compile_data(collect_versions(demo_videos(), demo_records(), demo_notes(), {}), demo=True)
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as playwright:
        site = Path(folder) / "demo"
        write_site(data, site)
        phone = playwright.devices["Pixel 7"]
        browser = playwright.chromium.launch()
        with serving(site) as url:
            for record, options in (RECORDINGS[name] for name in chosen):
                context = browser.new_context(**{**phone, **options})
                page = context.new_page()
                if record is tour:
                    page.add_init_script(SHOW_TAPS)
                page.goto(url)
                page.add_style_tag(content="* { -webkit-tap-highlight-color: transparent }")
                page.locator(".slot").first.wait_for()
                page.evaluate("document.fonts.ready.then(() => null)")
                record(page)
                context.close()
        browser.close()
    for path in sorted(OUT.iterdir()):
        print(f"{path.relative_to(ROOT).as_posix()} {path.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
