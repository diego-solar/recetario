"""The recipes to explore: the invented demo, the private collection, or an artificial control."""

import random
import tomllib
from dataclasses import dataclass
from pathlib import Path

from ..build import collect_versions
from ..collection import load_collection
from ..demo import demo_records, demo_videos
from ..dishes import Dish, Version, group
from ..extract import load_records
from ..ingredients import resolve
from ..paths import PRIVATE

HERE = Path(__file__).parent


@dataclass(frozen=True)
class Doc:
    title: str
    dish: str
    kind: str
    ingredients: frozenset[str]
    steps: tuple[str, ...]


@dataclass(frozen=True)
class Corpus:
    """One recipe per dish is explored. The other versions stay out and serve as an outside check."""

    name: str
    dishes: list[Doc]
    variations: list[tuple[int, Doc]]  # position of its dish, recipe


def read(version: Version, dish: Dish) -> Doc:
    recipe = version.recipe
    # The build stops at an unknown name. An exploration can keep it as it is.
    names = frozenset(e.name if (e := resolve(i.name)) else i.name for i in recipe.ingredients)
    return Doc(recipe.title, dish.name, recipe.kind, names, tuple(recipe.steps))


def from_versions(name: str, versions: list[Version]) -> Corpus:
    dishes = group(versions)
    variations = [(n, read(v, d)) for n, d in enumerate(dishes) for v in d.versions[1:]]
    return Corpus(name, [read(d.base, d) for d in dishes], variations)


def demo() -> Corpus:
    return from_versions("demo", collect_versions(demo_videos(), demo_records(), {}))


def private() -> Corpus:
    assigned = tomllib.loads((PRIVATE / "platos.toml").read_text(encoding="utf-8"))
    return from_versions("private", collect_versions(load_collection(), load_records(), assigned))


def control(strength: float, seed: int = 0, size: int = 150) -> Corpus:
    """Recipes from six invented families. Each part comes from its own family with probability `strength`.

    At 0 there is nothing to find, so nothing may pass. Near 1 the families are obvious, so something must.
    """
    rng = random.Random(seed)
    families = tomllib.loads((HERE / "control.toml").read_text(encoding="utf-8"))["familia"]
    dishes = []
    for n in range(size):
        own = families[n % len(families)]

        def part(field: str, own: dict = own) -> str:
            return rng.choice((own if rng.random() < strength else rng.choice(families))[field])

        ingredients = frozenset(part("ingredientes") for _ in range(8))
        steps = tuple(dict.fromkeys(part("pasos") for _ in range(6)))
        title = f"{part('titulos')} con {part('ingredientes')} y {part('ingredientes')}"
        dishes.append(Doc(title, f"control {n}", "plato", ingredients, steps))
    return Corpus(f"control-{strength:g}", dishes, [])


def control_families(size: int = 150) -> list[str]:
    """The family that each control recipe was planted in, also at strength 0, where it left no trace."""
    count = len(tomllib.loads((HERE / "control.toml").read_text(encoding="utf-8"))["familia"])
    return [f"family {n % count}" for n in range(size)]
