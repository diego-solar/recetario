"""Spreads the groups that a person gave to a few dishes over all the others, and measures how well it works.

python -m recetario.explore.propagate private --template   writes the file to fill in
python -m recetario.explore.propagate private              scores it and suggests a group for every other dish
"""

import argparse
import dataclasses
import json
import tomllib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ..ingredients import key
from ..paths import PRIVATE, ROOT
from . import corpus, features
from .corpus import Corpus
from .scoring import MARKS, holm, p_value, quiet

RULES = MARKS["propagation"]
SEED = MARKS["protocol"]["seed"]
PRIVATE_LABELS = PRIVATE / "familias.toml"
DEMO_LABELS = ROOT / "demo" / "familias.toml"
METHODS = ("propagation", "spreading")
ABOUT = (
    "Mean recall of the groups on held-out dishes, by labelled dishes per group. "
    "A group with fewer gives all that it has."
)
HEADER = (
    "| Candidate | Recall | Shuffled labels | p (Holm) | Gain over the vote | Right first | In the top 3 "
    "| Worst group | Verdict |"
)


@dataclass
class Curve:
    name: str
    accuracy: dict[int, float]  # mean recall of the groups, by seeds per group
    vote: dict[int, float]  # the same for the simple vote
    top1: float  # these five at the decision point
    top3: float
    worst: float
    shuffled: float
    p: float
    testable: bool = True
    p_adjusted: float = field(default=1.0)

    def checks(self) -> dict[str, bool]:
        at = decision(self.accuracy)
        return {
            "beats shuffled": self.p_adjusted < RULES["significance"],
            "accurate": self.accuracy[at] >= RULES["min_accuracy"],
            "beats the vote": self.accuracy[at] - self.vote[at] >= RULES["min_gain"],
            "worst group": self.worst >= RULES["min_worst_group"],
        }


def decision(points: dict[int, float]) -> int:
    return RULES["decision_seeds"] if RULES["decision_seeds"] in points else max(points)


def similarities(docs: list, embed: features.Embed) -> dict[str, np.ndarray]:
    """Cosine similarity between dishes in each representation, and the average of the three."""
    found = {}
    for source in features.sources(docs, embed):
        x = source.matrix()
        x = features.unit(x - x.mean(axis=0))
        found[source.name] = np.clip(x @ x.T, 0, None)
        np.fill_diagonal(found[source.name], 0)
    return found | {"all three": np.mean(list(found.values()), axis=0)}


class Graph:
    """Joins each dish to its most similar ones, whether or not they have a group."""

    def __init__(self, similarity: np.ndarray):
        self.similarity = similarity
        near = np.argsort(-similarity, axis=1, kind="stable")[:, : RULES["neighbours"]]
        links = np.zeros_like(similarity)
        np.put_along_axis(links, near, np.take_along_axis(similarity, near, axis=1), axis=1)
        self.links = np.maximum(links, links.T)
        self.degree = self.links.sum(axis=1)
        scale = 1 / np.sqrt(np.maximum(self.degree, 1e-12))
        smooth = self.links * scale[:, None] * scale[None]
        self.reach = np.linalg.inv(np.eye(len(links)) - RULES["alpha"] * smooth)

    def score(self, method: str, seeds: np.ndarray, groups: np.ndarray, count: int) -> np.ndarray:
        """The weight of each group in each dish. A dish that no seed reaches gets only zeros."""
        given = np.zeros((len(self.links), count))
        given[seeds, groups] = 1
        if method == "vote":
            nearby = self.similarity[:, seeds]
            order = np.argsort(-nearby, axis=1, kind="stable")[:, : RULES["vote"]]
            votes = np.zeros_like(nearby)
            np.put_along_axis(votes, order, np.take_along_axis(nearby, order, axis=1), axis=1)
            return votes @ given[seeds]
        if method == "spreading":  # seeds pull, and a group with more seeds does not pull harder
            return self.reach @ (given / np.maximum(given.sum(axis=0), 1))
        # Label propagation: seeds stay fixed and each other dish is the average of its neighbours.
        rest = np.setdiff1d(np.arange(len(self.links)), seeds)
        system = np.diag(self.degree[rest] + 1e-6) - self.links[np.ix_(rest, rest)]
        spread = np.linalg.solve(system, self.links[np.ix_(rest, seeds)] @ given[seeds])
        given[rest] = np.clip(spread, 0, None) / np.maximum(spread.sum(axis=0), 1e-12)
        return given


def split(groups: np.ndarray, rng: np.random.Generator) -> tuple[list[np.ndarray], np.ndarray]:
    """Half of each group is the test. The other half gives the seeds, in a random order. -1 has no group."""
    pools, test = [], []
    for g in range(groups.max() + 1):
        own = rng.permutation(np.flatnonzero(groups == g))
        test.append(own[: len(own) // 2])
        pools.append(own[len(own) // 2 :])
    return pools, np.concatenate(test)


def recalls(scores: np.ndarray, truth: np.ndarray) -> np.ndarray:
    right = (scores.argmax(axis=1) == truth) & (scores.max(axis=1) > 0)
    return np.array([right[truth == g].mean() for g in range(scores.shape[1])])


def trial(graph: Graph, method: str, groups: np.ndarray, pools: list, test: np.ndarray, seeds: int):
    chosen = np.concatenate([pool[:seeds] for pool in pools])
    return graph.score(method, chosen, groups[chosen], len(pools))[test]


def curves(similarity: dict[str, np.ndarray], groups: np.ndarray, rules: dict) -> list[Curve]:
    """Every candidate sees the same seeds and the same test dishes."""
    graphs = {name: Graph(s) for name, s in similarity.items()}
    rng = np.random.default_rng([SEED, 50])
    splits = [split(groups, rng) for _ in range(rules["repeats"])]
    largest = max(len(pool) for pool in splits[0][0])
    points = [s for n, s in enumerate(rules["seeds"]) if n == 0 or rules["seeds"][n - 1] < largest]
    at = decision(dict.fromkeys(points, 0.0))

    mixed = []
    for n in range(rules["shuffles"]):
        rng, fake = np.random.default_rng([SEED, 51, n]), groups.copy()
        fake[groups >= 0] = rng.permutation(groups[groups >= 0])
        mixed.append((fake, [split(fake, rng) for _ in range(rules["shuffle_repeats"])]))

    results = []
    for name, graph in graphs.items():

        def accuracy(method: str, seeds: int, graph: Graph = graph) -> float:
            return float(
                np.mean([recalls(trial(graph, method, groups, *s, seeds), groups[s[1]]) for s in splits])
            )

        vote = {seeds: accuracy("vote", seeds) for seeds in points}
        for method in METHODS:
            found = {seeds: accuracy(method, seeds) for seeds in points}
            answers = [(trial(graph, method, groups, *s, at), groups[s[1]]) for s in splits]
            rank = [(scores > scores[np.arange(len(truth)), truth][:, None]).sum(axis=1)
                    + 99 * (scores[np.arange(len(truth)), truth] <= 0) for scores, truth in answers]  # fmt: skip
            noise = [
                float(np.mean([recalls(trial(graph, method, fake, *s, at), fake[s[1]]) for s in tries]))
                for fake, tries in mixed
            ]
            results.append(
                Curve(
                    name=f"{name} / {method}",
                    accuracy=found,
                    vote=vote,
                    top1=float(np.mean([(r < 1).mean() for r in rank])),
                    top3=float(np.mean([(r < 3).mean() for r in rank])),
                    worst=float(np.mean([recalls(*a) for a in answers], axis=0).min()),
                    shuffled=float(np.median(noise)),
                    p=p_value(found[at], noise),
                )
            )
    holm(results)
    return results


def read_labels(path: Path, data: Corpus) -> list[str]:
    """The group of each dish, or an empty text. A name that is not a dish is an error, not a silent gap."""
    if not path.exists():
        raise SystemExit(f"{path} does not exist. Write it with --template and fill it in.")
    given = {
        key(dish): group.strip() for dish, group in tomllib.loads(path.read_text(encoding="utf-8")).items()
    }
    unknown = set(given) - {key(doc.dish) for doc in data.dishes}
    if unknown:
        raise SystemExit(f"{path}: these dishes do not exist: {sorted(unknown)}")
    return [given.get(key(doc.dish), "") for doc in data.dishes]


def write_template(path: Path, data: Corpus) -> None:
    if path.exists():
        raise SystemExit(f"{path} already exists. It may have your labels, so it was not touched.")
    order = np.random.default_rng(SEED).permutation(len(data.dishes))
    lines = [
        "# Escribe el grupo de cada plato entre las comillas. Deja vacío lo que no sepas.",
        "# El orden es al azar: si solo llenas los primeros, son una muestra justa de la colección.",
        *(f'{json.dumps(data.dishes[n].dish, ensure_ascii=False)} = ""' for n in order),
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{path}: {len(order)} dishes to label")


def usable(labels: list[str]) -> tuple[list[str], str | None]:
    """The groups to score, and why there is no verdict, if there is none."""
    sizes = Counter(label for label in labels if label)
    full = sorted(g for g, n in sizes.items() if n >= RULES["min_per_group"])
    labelled = sum(sizes[g] for g in full)
    if len(full) >= RULES["min_groups"] and labelled >= RULES["min_labelled"]:
        return full, None
    reason = (
        f"It needs {RULES['min_groups']} groups with {RULES['min_per_group']} labelled dishes each "
        f"and {RULES['min_labelled']} in total. It has {len(full)} such groups with {labelled}."
    )
    return sorted(g for g, n in sizes.items() if n >= 4), reason


def verdict(curve: Curve, reason: str | None) -> str:
    failed = [name for name, met in curve.checks().items() if not met]
    return "none" if reason else "fails: " + ", ".join(failed) if failed else "PASS"


def report(data: Corpus, results: list[Curve], facts: dict, reason: str | None) -> str:
    """Only numbers, without the names of the groups or the dishes."""
    points = list(results[0].accuracy)
    at = decision(results[0].accuracy)
    lines = [
        f"# Label propagation on `{data.name}`",
        "",
        ", ".join(f"{name}: {value}" for name, value in facts.items()),
        "",
        f"**No verdict.** {reason}"
        if reason
        else "Marks: `[propagation]` in `src/recetario/explore/marks.toml`.",
        "",
        ABOUT,
        "",
        "| Candidate | " + " | ".join(map(str, points)) + " |",
        "| --- " * (len(points) + 1) + "|",
    ]
    for n, r in enumerate(results):
        if n % len(METHODS) == 0:
            vote = " | ".join(f"{v:.2f}" for v in r.vote.values())
            lines.append(f"| {r.name.split(' / ')[0]} / simple vote | {vote} |")
        lines.append(f"| {r.name} | " + " | ".join(f"{v:.2f}" for v in r.accuracy.values()) + " |")
    lines += [
        "",
        f"With {at} per group:",
        "",
        HEADER,
        "| --- " * 9 + "|",
    ]
    lines += [
        f"| {r.name} | {r.accuracy[at]:.2f} | {r.shuffled:.2f} | {r.p_adjusted:.3f} "
        f"| {r.accuracy[at] - r.vote[at]:+.2f} | {r.top1:.0%} | {r.top3:.0%} | {r.worst:.2f} | {verdict(r, reason)} |"
        for r in results
    ]
    return "\n".join(lines) + "\n"


def suggest(data: Corpus, similarity: np.ndarray, labels: list[str]) -> str:
    """Uses every label to propose a group for the dishes without one, the least certain first."""
    names = sorted({label for label in labels if label})
    seeds = np.array([n for n, label in enumerate(labels) if label])
    given = np.array([names.index(labels[n]) for n in seeds])
    scores = Graph(similarity).score("spreading", seeds, given, len(names))
    share = scores.max(axis=1) / np.maximum(scores.sum(axis=1), 1e-12)
    lines = ["# Suggested by label spreading over all three representations. Review it before using it.", ""]
    for n in np.argsort(share, kind="stable"):
        if not labels[n]:
            group = names[scores[n].argmax()] if scores[n].max() > 0 else ""
            dish = json.dumps(data.dishes[n].dish, ensure_ascii=False)
            lines.append(f"{dish} = {json.dumps(group, ensure_ascii=False)}  # {share[n]:.0%}")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("collection", choices=["demo", "private", "control"])
    parser.add_argument("--template", action="store_true", help="write the file to fill in, and stop")
    parser.add_argument("--labels", type=Path, help="another file of groups")
    parser.add_argument("--strength", type=float, default=0.8, help="control only: 0 is noise, 1 is obvious")
    args = parser.parse_args()

    data = (
        corpus.control(args.strength) if args.collection == "control" else getattr(corpus, args.collection)()
    )
    path = args.labels or (PRIVATE_LABELS if args.collection == "private" else DEMO_LABELS)
    if args.template:
        return write_template(path, data)
    labels = (
        corpus.control_families(len(data.dishes)) if args.collection == "control" else read_labels(path, data)
    )
    names, reason = usable(labels)
    if len(names) < 2:
        raise SystemExit(f"{path}: label at least 4 dishes in each of 2 groups first.")
    if data.name == "demo":
        reason = "The recipes and their groups are invented. These numbers only show that the pipeline runs."
    groups = np.array([names.index(label) if label in names else -1 for label in labels])
    similarity = similarities(data.dishes, features.embedder())
    results = quiet(curves, similarity, groups, RULES)
    facts = {
        "dishes": len(labels),
        "labelled": sum(map(bool, labels)),
        "groups scored": len(names),
        "groups left out": len(set(labels) - {""}) - len(names),
    }
    text = report(data, results, facts, reason)

    out = PRIVATE / "explore" if args.collection == "private" else ROOT / "dist" / "explore" / data.name
    out.mkdir(parents=True, exist_ok=True)
    (out / "propagation.md").write_text(text, encoding="utf-8")
    numbers = [dataclasses.asdict(r) | {"checks": r.checks()} for r in results]
    summary = {"model": features.MODEL, "rules": RULES, "facts": facts, "results": numbers}
    (out / "propagation.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    (out / "suggested.toml").write_text(suggest(data, similarity["all three"], labels), encoding="utf-8")
    print(text)
    print(out)


if __name__ == "__main__":
    main()
