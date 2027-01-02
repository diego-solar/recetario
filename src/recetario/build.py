"""Compiles the validated records into the static site: the app plus one data.json."""

import argparse
import json
import re
import shutil
import tomllib
from pathlib import Path

from .collection import Video, load_collection
from .dishes import Dish, Version, drawing, group
from .extract import load_records
from .ingredients import key, names_by_type, resolve
from .notes import load_notes
from .paths import PRIVATE, ROOT
from .schema import Brand, Ingredient, Note, Notes, NotesRecord, VideoRecord

DATA = ROOT / "data"
WEB = ROOT / "web"
STAPLES = ("agua", "sal", "aceite", "aceite de oliva")


class UnknownIngredients(Exception):
    pass


def read_icons() -> dict[str, list[str]]:
    icons = {}
    for line in (DATA / "iconos.txt").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("# "):
            spec, names = line.split(" = ")
            icons |= {name: spec.split() for name in names.split(", ")}
    return icons


def celsius(step: str) -> str:
    """Writes temperatures in Celsius. "450 grados" with no scale is Fahrenheit: no home oven reaches 260 °C."""

    def convert(match: re.Match) -> str:
        degrees, scale = int(match[1]), (match[2] or "").upper()
        if scale == "F" or (not scale and degrees >= 260):
            degrees = round((degrees - 32) / 9) * 5
        return f"{degrees} °C"

    step = re.sub(r"\b(\d{2,3})\s*(?:°|º|grados)(?:\s*([CF])(?:elsius|ahrenheit)?\b)?", convert, step)
    return re.sub(r"(\d+ °C) \(\d+ °C\)", r"\1", step)


def slug(text: str) -> str:
    return key(text).replace(" ", "-").replace("'", "")


def distinct(ingredients: list[Ingredient]) -> list[Ingredient]:
    """Drops a repeated ingredient without a quantity, such as the second "sal" of a recipe with two parts."""
    kept: dict[str, list[Ingredient]] = {}
    for item in sorted(ingredients, key=lambda i: i.quantity is None):
        same = kept.setdefault(resolve(item.name).name, [])
        if not same or item.quantity is not None:
            same.append(item)
    chosen = {id(item) for same in kept.values() for item in same}
    return [item for item in ingredients if id(item) in chosen]


def compile_version(version: Version) -> dict:
    recipe = version.recipe
    return {
        "title": recipe.title,
        "summary": recipe.summary,
        "servings": recipe.servings,
        "minutes": recipe.minutes,
        "incomplete": recipe.incomplete,
        "steps": [celsius(step) for step in recipe.steps],
        "source": {"creator": version.video.creator, "url": version.video.url},
        "ingredients": [
            {
                "name": resolve(i.name).name,
                "quantity": i.quantity,
                "max": i.quantity_max,
                "unit": i.unit,
                "preparation": i.preparation,
                "optional": i.optional,
                "main": i.main,
            }
            for i in distinct(recipe.ingredients)
        ],
        "notes": [{"kind": n.kind, "text": celsius(n.text)} for n in version.notes if not n.in_recipe],
        "brands": [{"name": b.name, "product": b.product, "standing": b.standing} for b in version.brands],
    }


def compile_dish(dish: Dish) -> dict:
    return {
        "id": slug(dish.name),
        "name": dish.name,
        "kind": dish.base.recipe.kind,
        "icon": drawing(dish),
        "versions": [compile_version(v) for v in dish.versions],
    }


def about[T: (Note, Brand)](found: list[T], number: int) -> tuple[T, ...]:
    """What the video says about one of its recipes, counted from 1, or about all of them."""
    return tuple(item for item in found if item.recipe in (None, number))


def collect_versions(
    videos: list[Video],
    records: dict[str, VideoRecord],
    notes: dict[str, NotesRecord],
    dishes: dict[str, list[str]],
) -> list[Version]:
    """`dishes` maps a dish to the recipes that a person assigned to it, as "video id/position"."""
    assigned = {recipe: dish for dish, recipes in dishes.items() for recipe in recipes}
    versions = []
    for video in videos:
        record = records.get(video.id)
        answer = notes[video.id].answer if video.id in notes else Notes(brands=[], notes=[])
        for n, recipe in enumerate(record.extraction.recipes if record and record.extraction else []):
            dish = assigned.pop(f"{video.id}/{n}", recipe.dish)
            versions.append(
                Version(
                    video,
                    recipe.model_copy(update={"dish": dish}),
                    notes=about(answer.notes, n + 1),
                    brands=about(answer.brands, n + 1),
                )
            )
    if assigned:
        raise ValueError(f"these recipes do not exist: {sorted(assigned)}")
    return versions


def compile_data(versions: list[Version], demo: bool) -> dict:
    unknown = {i.name for v in versions for i in v.recipe.ingredients if resolve(i.name) is None}
    if unknown:
        raise UnknownIngredients(f"add these to data/ingredientes.toml: {sorted(unknown)}")

    dishes = [compile_dish(d) for d in group(versions)]
    used = {i["name"] for d in dishes for v in d["versions"] for i in v["ingredients"]}
    icons = read_icons()
    substitutes = tomllib.loads((DATA / "sustitutos.toml").read_text(encoding="utf-8"))["grupo"]
    return {
        "demo": demo,
        "staples": STAPLES,
        "types": [
            {"name": food_type, "ingredients": [{"name": n, "icon": icons[n]} for n in entries if n in used]}
            for food_type, entries in names_by_type().items()
            if used & set(entries)
        ],
        "substitutes": [{"credit": g["credito"], "names": g["ingredientes"]} for g in substitutes],
        "dishes": dishes,
    }


def write_site(data: dict, out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(WEB, out)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    (out / "data.json").write_text(text, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", choices=["demo", "private"])
    args = parser.parse_args()
    if args.site == "demo":
        from .demo import demo_notes, demo_records, demo_videos

        data = compile_data(collect_versions(demo_videos(), demo_records(), demo_notes(), {}), demo=True)
    else:
        dishes = tomllib.loads((PRIVATE / "platos.toml").read_text(encoding="utf-8"))
        data = compile_data(
            collect_versions(load_collection(), load_records(), load_notes(), dishes), demo=False
        )
    out = ROOT / "dist" / args.site
    write_site(data, out)
    versions = sum(len(d["versions"]) for d in data["dishes"])
    print(f"{out}: {len(data['dishes'])} dishes, {versions} recipes")


if __name__ == "__main__":
    main()
