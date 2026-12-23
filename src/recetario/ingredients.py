"""Resolves any spelling of an ingredient to one catalog entry with one food type."""

import re
import tomllib
import unicodedata
from dataclasses import dataclass
from functools import cache

from .paths import ROOT

CATALOG = ROOT / "data" / "ingredientes.toml"


@dataclass(frozen=True)
class CatalogEntry:
    name: str
    food_type: str


def key(text: str) -> str:
    """Folds case, accents and simple plurals, so that "Limones" and "limón" share a key."""
    text = re.sub(r"\(.*?\)", " ", text.lower())
    text = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))
    return " ".join(singular(w) for w in re.findall(r"[a-z0-9']+", text))


def singular(word: str) -> str:
    if len(word) > 4 and re.search(r"[lnrdjz]es$", word):
        return word[:-2]
    if len(word) > 3 and re.search(r"[aeiou]s$", word):
        return word[:-1]
    return word


@cache
def catalog() -> dict[str, CatalogEntry]:
    names: dict[str, CatalogEntry] = {}
    for food_type, entries in tomllib.loads(CATALOG.read_text(encoding="utf-8")).items():
        for name, aliases in entries.items():
            entry = CatalogEntry(name, food_type)
            for spelling in (name, *aliases):
                other = names.setdefault(key(spelling), entry)
                if other != entry:
                    raise ValueError(f"{spelling!r} belongs to both {other.name!r} and {name!r}")
    return names


def names_by_type() -> dict[str, list[str]]:
    return {t: list(names) for t, names in tomllib.loads(CATALOG.read_text(encoding="utf-8")).items()}


def resolve(name: str) -> CatalogEntry | None:
    """Finds the entry for a name, dropping trailing qualifiers: "cebolla en pluma" is "cebolla".

    It stops at "de", because "pasta de miso" is not a kind of "pasta".
    """
    words = key(name).split()
    while words:
        if entry := catalog().get(" ".join(words)):
            return entry
        if words.pop() == "de":
            return None
    return None
