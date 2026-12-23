"""Turns the made-up recipes of the demo into the same records that a real video produces."""

import tomllib
from functools import cache

from .collection import Video
from .paths import ROOT
from .schema import Extraction, Ingredient, Recipe, VideoRecord

SOURCE = ROOT / "demo" / "recetas.toml"


@cache
def entries() -> list[dict]:
    return tomllib.loads(SOURCE.read_text(encoding="utf-8"))["receta"]


def demo_videos() -> list[Video]:
    return [
        Video(
            id=f"demo-{n}",
            url=f"https://example.com/video/{n}",
            creator=entry["autor"],
            creator_url="https://example.com",
            caption="",
            duration=60,
        )
        for n, entry in enumerate(entries(), 1)
    ]


def read_ingredient(line: str) -> Ingredient:
    name, amount, preparation = (*(part.strip() for part in line.split("|")), None, None)[:3]
    quantity, _, unit = (amount or "").partition(" ")
    return Ingredient(
        name=name.lstrip("*?"),
        original_text=line,
        quantity=float(quantity) if quantity else None,
        quantity_max=None,
        unit=unit or None,
        preparation=preparation,
        optional=name.startswith("?"),
        main=name.startswith("*"),
        source="caption",
    )


def demo_records() -> dict[str, VideoRecord]:
    records = {}
    for n, entry in enumerate(entries(), 1):
        recipe = Recipe(
            title=entry["titulo"],
            dish=entry["plato"],
            kind=entry["tipo"],
            summary=entry["resumen"],
            servings=entry.get("porciones"),
            minutes=entry.get("minutos"),
            ingredients=[read_ingredient(line) for line in entry["ingredientes"]],
            steps=entry["pasos"],
            incomplete=False,
        )
        extraction = Extraction(language="es", outcome="recipes", no_recipe_reason=None, recipes=[recipe])
        records[f"demo-{n}"] = VideoRecord(
            video_id=f"demo-{n}", model="none", prompt_version=0, outcome="recipes", extraction=extraction
        )
    return records
