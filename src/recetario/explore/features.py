"""Turns recipes into numbers in the ways that the earlier tests had not tried, and shuffles their content."""

import re
import tomllib
import unicodedata
from collections import Counter
from collections.abc import Callable
from functools import cache
from pathlib import Path

import numpy as np

from ..build import STAPLES
from ..ingredients import catalog
from .corpus import HERE, Doc

MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
Embed = Callable[[list[str]], np.ndarray]
ENDING = r"(?:[ae]|[ae]n|[aei]r|ie|[ai]d[oa]s?|ando|i?endo|ue|amos|emos)(?:se)?(?:l[oae]s?)?"  # dora, dorarlo, dorado
# Words that say nothing about how a dish is cooked.
STOPWORDS = frozenset((HERE / "palabras_vacias.txt").read_text(encoding="utf-8").split())


def fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower().replace("ñ", "\0"))
    return "".join(c for c in text if not unicodedata.combining(c)).replace("\0", "ñ")


def embedder() -> Embed:
    """A small model that runs on the CPU. It is downloaded once, and no recipe leaves the computer."""
    from fastembed import TextEmbedding

    model = TextEmbedding(MODEL, cache_dir=str(Path.home() / ".cache" / "fastembed"))
    known: dict[str, np.ndarray] = {}

    def embed(texts: list[str]) -> np.ndarray:
        new = [t for t in dict.fromkeys(texts) if t not in known]
        known.update(zip(new, model.embed(new), strict=True))
        return unit(np.array([known[t] for t in texts]))

    return embed


def unit(x: np.ndarray) -> np.ndarray:
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)


@cache
def techniques() -> dict[str, re.Pattern]:
    found = {}
    for name, entry in tomllib.loads((HERE / "tecnicas.toml").read_text(encoding="utf-8")).items():
        stems = "|".join(fold(s) for s in entry.get("stems", []))
        words = "|".join(fold(w) for w in entry.get("words", []))
        options = [o for o in (f"(?:{stems}){ENDING}" if stems else "", words) if o]
        found[name] = re.compile(rf"\b(?:{'|'.join(options)})\b")
    return found


def techniques_in(step: str) -> set[str]:
    return {name for name, pattern in techniques().items() if pattern.search(fold(step))}


def presence(sets: list[set[str]], names: list[str]) -> np.ndarray:
    at = {name: n for n, name in enumerate(names)}
    matrix = np.zeros((len(sets), len(names)), dtype=bool)
    for row, items in enumerate(sets):
        matrix[row, [at[i] for i in items if i in at]] = True
    return matrix


def swap(matrix: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Shuffles a yes/no matrix and keeps the totals of every row and column (the "curveball" method)."""
    rows = [set(np.flatnonzero(r)) for r in matrix]
    for a, b in rng.integers(len(rows), size=(5 * len(rows), 2)):
        only_a, only_b = rows[a] - rows[b], rows[b] - rows[a]
        if a == b or not only_a or not only_b:
            continue
        shared, pool = rows[a] & rows[b], rng.permutation(sorted(only_a | only_b))
        rows[a] = shared | set(pool[: len(only_a)])
        rows[b] = shared | set(pool[len(only_a) :])
    shuffled = np.zeros_like(matrix)
    for n, row in enumerate(rows):
        shuffled[n, list(row)] = True
    return shuffled


class Text:
    """Title and steps. Each step is embedded alone, because the model cuts texts at 128 tokens."""

    name = "text"

    def __init__(self, docs: list[Doc], embed: Embed):
        self.titles, self.steps, self.owner = self.read(docs, embed)

    @staticmethod
    def read(docs: list[Doc], embed: Embed) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        # A recipe without steps is represented by its title.
        steps = [(n, s) for n, d in enumerate(docs) for s in (d.steps or (d.title,))]
        return embed([d.title for d in docs]), embed([s for _, s in steps]), np.array([n for n, _ in steps])

    @staticmethod
    def join(titles: np.ndarray, steps: np.ndarray, owner: np.ndarray) -> np.ndarray:
        total = np.zeros_like(titles)
        np.add.at(total, owner, steps)
        return unit(titles + total / np.bincount(owner, minlength=len(titles))[:, None])

    def matrix(self) -> np.ndarray:
        return self.join(self.titles, self.steps, self.owner)

    def shuffled(self, rng: np.random.Generator) -> np.ndarray:
        return self.join(rng.permutation(self.titles), rng.permutation(self.steps), self.owner)

    def project(self, docs: list[Doc], embed: Embed) -> np.ndarray:
        return self.join(*self.read(docs, embed))


class Items:
    """Recipes as sets of items, weighted by rarity and optionally averaged as vectors."""

    def __init__(self, name: str, sets: list[set[str]], vectors: Embed | None = None):
        self.name = name
        self.names = sorted(set().union(*sets))
        self.present = presence(sets, self.names)
        self.weight = np.log((1 + len(sets)) / (1 + self.present.sum(axis=0))) + 1
        self.vectors = np.eye(len(self.names)) if vectors is None else vectors(self.names)

    def build(self, present: np.ndarray) -> np.ndarray:
        return unit((present * self.weight) @ self.vectors)

    def matrix(self) -> np.ndarray:
        return self.build(self.present)

    def shuffled(self, rng: np.random.Generator) -> np.ndarray:
        return self.build(swap(self.present, rng))

    def project(self, sets: list[set[str]]) -> np.ndarray:
        return self.build(presence(sets, self.names))


def technique_set(doc: Doc) -> set[str]:
    return set().union(*(techniques_in(s) for s in doc.steps))


def ingredient_set(doc: Doc) -> set[str]:
    return set(doc.ingredients) - set(STAPLES)


class StepWords:
    """Words of the steps without the ingredients, whose themes were already tested and did not repeat.

    Words are cut at five letters to join "dora", "dorar" and "dorado". The label is the commonest full form.
    """

    def __init__(self, docs: list[Doc]):
        food = {fold(word)[:5] for spelling in catalog() for word in spelling.split() if len(word) > 2}
        forms: dict[str, Counter] = {}
        steps, owner = [], []
        for n, doc in enumerate(docs):
            for step in doc.steps:
                words = [w for w in re.findall(r"[a-zñ]{3,}", fold(step)) if w not in STOPWORDS]
                words = [w for w in words if w[:5] not in food]
                for word in words:
                    forms.setdefault(word[:5], Counter())[word] += 1
                steps.append({w[:5] for w in words})
                owner.append(n)
        everything = presence(steps, sorted(forms))
        kept = self.join(everything, np.array(owner), len(docs)).sum(axis=0) >= min(
            4, max(2, len(docs) // 25)
        )
        self.count, self.owner, self.steps = len(docs), np.array(owner), everything[:, kept]
        self.words = [forms[s].most_common(1)[0][0] for s, k in zip(sorted(forms), kept, strict=True) if k]

    @staticmethod
    def join(steps: np.ndarray, owner: np.ndarray, count: int) -> np.ndarray:
        found = np.zeros((count, steps.shape[1]), dtype=bool)
        np.logical_or.at(found, owner, steps)
        return found

    def matrix(self) -> np.ndarray:
        return self.join(self.steps, self.owner, self.count)

    def shuffled(self, rng: np.random.Generator) -> np.ndarray:
        """Swaps whole steps. Swapping words would make any set phrase, such as "fuego bajo", look like a theme."""
        return self.join(rng.permutation(self.steps), self.owner, self.count)


def sources(docs: list[Doc], embed: Embed) -> tuple[Text, Items, Items]:
    """The three representations that describe a recipe as a vector."""
    return (
        Text(docs, embed),
        Items("techniques", [technique_set(d) for d in docs]),
        Items("ingredient vectors", [ingredient_set(d) for d in docs], embed),
    )
