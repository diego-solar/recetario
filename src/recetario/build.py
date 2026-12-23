"""Compiles the validated records into the static site: the app plus one data.json."""

import argparse
import json
import shutil
import tomllib
from pathlib import Path

from .collection import Video, load_collection
from .dishes import Dish, Version, drawing, group
from .extract import load_records
from .ingredients import key, names_by_type, resolve
from .paths import PRIVATE, ROOT
from .schema import VideoRecord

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


def slug(text: str) -> str:
    return key(text).replace(" ", "-").replace("'", "")


def compile_version(version: Version) -> dict:
    recipe = version.recipe
    return {
        "title": recipe.title,
        "summary": recipe.summary,
        "servings": recipe.servings,
        "minutes": recipe.minutes,
        "incomplete": recipe.incomplete,
        "steps": recipe.steps,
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
            for i in recipe.ingredients
        ],
    }


def compile_dish(dish: Dish) -> dict:
    return {
        "id": slug(dish.name),
        "name": dish.name,
        "kind": dish.base.recipe.kind,
        "icon": drawing(dish),
        "versions": [compile_version(v) for v in dish.versions],
    }


def compile_data(
    videos: list[Video], records: dict[str, VideoRecord], names: dict[str, list[str]], demo: bool
) -> dict:
    versions = [
        Version(video, recipe)
        for video in videos
        if (record := records.get(video.id)) and record.extraction
        for recipe in record.extraction.recipes
    ]
    unknown = {i.name for v in versions for i in v.recipe.ingredients if resolve(i.name) is None}
    if unknown:
        raise UnknownIngredients(f"add these to data/ingredientes.toml: {sorted(unknown)}")

    dishes = [compile_dish(d) for d in group(versions, names)]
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
        from .demo import demo_records, demo_videos

        data = compile_data(demo_videos(), demo_records(), {}, demo=True)
    else:
        names = tomllib.loads((PRIVATE / "platos.toml").read_text(encoding="utf-8"))
        data = compile_data(load_collection(), load_records(), names, demo=False)
    out = ROOT / "dist" / args.site
    write_site(data, out)
    versions = sum(len(d["versions"]) for d in data["dishes"])
    print(f"{out}: {len(data['dishes'])} dishes, {versions} recipes")


if __name__ == "__main__":
    main()
