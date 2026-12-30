"""Groups the recipes that teach the same dish. One is the base and the others become its variations."""

import re
from dataclasses import dataclass

from .collection import Video
from .ingredients import key
from .schema import Brand, Note, Recipe

# The first pattern found in the name of the dish picks its drawing: shape in web/icons.js, main and second color.
DRAWINGS = [
    (r"desayuno", ("d-egg", "#f0a52c", "#8f5a2a")),
    (r"^cubo", ("cube", "#7a4a1c", "#c98b42")),
    (r"^nue[cz]|^mani|^almendra", ("nuts", "#b5702a", "#e0b07a")),
    (r"^queso|tabla de queso", ("cheese", "#f0b93a", "#f8d877")),
    (r"^salchicha", ("sausage", "#b5482f", "#7a2a1c")),
    (
        r"hamburguesa|sandwich|lomito|burger|completo|smash|dip|elvis|croque",
        ("d-burger", "#7a3a22", "#f0b93a"),
    ),
    (r"gyoza|dumpling|empanadit|wonton|lasana de gyoza", ("d-dumplings", "#f3e3c0", "#c9a878")),
    (r"taco|quesa|tostada de", ("d-taco", "#a5452f", "#5f8f3a")),
    (r"pizza", ("d-pizza", "#f0c456", "#c0392b")),
    (r"yakitori|brocheta|anticucho", ("d-skewers", "#c07a3a", "#7a4418")),
    (r"onigiri|sushi|nigiri", ("d-sushi", "#e88a62", "#2f4a34")),
    (r"caldo|fondo", ("broth", "#d9a24a", "#5a4a42")),
    (r"ramen|soba|somen|udon|sopa de fideo", ("d-noodles", "#f2d57a", "#7a2f24")),
    (
        r"rou fan|gyudon|burrito|don$|don |bowl|arroz|risotto|paella|chicken rice",
        ("d-rice", "#d98f42", "#8c3b2e"),
    ),
    (
        r"karaage|pollo frito|nugget|tonkatsu|alita|tatsuta|pollo a la naranja|croqueta|papa frita|milanesa$|milanesa de",
        ("d-fried", "#d38a3c", "#a5602a"),
    ),
    (r"yakisoba|fideo|tallarin", ("d-pasta", "#d9a24a", "#7a3a22")),
    (
        r"pasta|carbonara|amatriciana|gricia|cacio|pappardelle|espagueti|lasana|ragu|macarron|orzo|noqui",
        ("d-pasta", "#f0cf6a", "#c0392b"),
    ),
    (r"sukiyaki|chanko|hot pot|pien|nabe|olla|completo", ("d-pot", "#c98b42", "#3a3f45")),
    (r"sopa|consome|crema de", ("d-stew", "#d9a24a", "#5a7f8a")),
    (
        r"curry|guiso|estofado|bourguignon|nikujaga|osobuco|osso|cazuela|aji de gallina|ragout",
        ("d-stew", "#a5562a", "#5a6a5a"),
    ),
    (r"ensalada|burrata", ("d-salad", "#7fb24a", "#d93a2b")),
    (r"huevo|egg", ("d-egg", "#f0a52c", "#8f5a2a")),
    (r"pollo|chicken|pavo", ("d-roast", "#c9803a", "#5f8f3a")),
    (r"pescado|atun|salmon|ceviche|ostra|jurel", ("d-fish", "#7a9fb0", "#e3e8e4")),
    (r"albondiga", ("d-fried", "#9a5230", "#6b3218")),
    (
        r"lomo|filete|steak|carne|bistec|cerdo|char siu|plateada|entrana|costill|tataki",
        ("d-steak", "#c9604f", "#5f8f3a"),
    ),
    (r"kleftiko", ("d-roast", "#a5562a", "#d9b56a")),
    (r"cafe|latte|espresso|coffee", ("coffee", "#5a3018", "#e8e2d5")),
    (r"limonada|jugo|te |agua|trago|refresco", ("glass", "#f2dc6a", "#fbf6d0")),
    (r"jarabe|sirope|oleo|almibar", ("bottle", "#e8952a", "#c0392b")),
    (r"scone|dobladita|pan |masa|brioche", ("d-bread", "#d9a052", "#f3dfb0")),
    (r"mayonesa|mantequilla|miso|mascarpone", ("paste", "#f3e6b8", "#6b4a34")),
]
BY_KIND = {
    "plato": ("d-steak", "#c9604f", "#5f8f3a"),
    "salsa": ("d-sauce", "#c9502a", "#6b4a34"),
    "sopa": ("d-stew", "#d9a24a", "#5a7f8a"),
    "acompañamiento": ("d-salad", "#7fb24a", "#d9822b"),
    "postre": ("d-dessert", "#f3e3c0", "#8a5a34"),
    "bebida": ("glass", "#e8a56a", "#fbeed0"),
    "base": ("d-pot", "#c98b42", "#3a3f45"),
    "pan": ("d-bread", "#d9a052", "#f3dfb0"),
}
KINDS_WITH_OWN_DRAWING = {"salsa", "postre", "bebida", "pan"}


@dataclass(frozen=True)
class Version:
    """A recipe together with the video that teaches it and what else that video says about it."""

    video: Video
    recipe: Recipe
    notes: tuple[Note, ...]
    brands: tuple[Brand, ...]


@dataclass(frozen=True)
class Dish:
    name: str
    versions: tuple[Version, ...]

    @property
    def base(self) -> Version:
        return self.versions[0]


def completeness(version: Version) -> tuple[int, int, int]:
    recipe = version.recipe
    stated = sum(i.quantity is not None for i in recipe.ingredients)
    return (not recipe.incomplete, stated + len(recipe.steps), len(recipe.ingredients))


def group(versions: list[Version]) -> list[Dish]:
    """Recipes with the same dish name are one dish. The most complete one is its base."""
    groups: dict[str, tuple[str, list[Version]]] = {}
    for version in versions:
        name = version.recipe.dish
        groups.setdefault(key(name), (name, []))[1].append(version)
    dishes = [
        Dish(name[0].upper() + name[1:], tuple(sorted(found, key=completeness, reverse=True)))
        for name, found in groups.values()
    ]
    return sorted(dishes, key=lambda d: key(d.name))


def drawing(dish: Dish) -> tuple[str, str, str]:
    kind = dish.base.recipe.kind
    if kind not in KINDS_WITH_OWN_DRAWING or kind == "bebida":
        for pattern, picture in DRAWINGS:
            if re.search(pattern, key(dish.name)):
                return picture
    return BY_KIND[kind]
