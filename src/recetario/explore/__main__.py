"""Explores one collection and writes a report: python -m recetario.explore demo | private | control"""

import argparse
import dataclasses
import json
import os
import time
from collections import Counter

from ..paths import PRIVATE, ROOT
from . import corpus, features, scoring
from .corpus import Corpus
from .scoring import MARKS, Result

HEADER = (
    "| Candidate | Setting | Score | Shuffled / blob | p (Holm) | Halves | Halves, shuffled | Assigned | Groups "
    "| Largest | AMI with kind | Versions together (chance) | Verdict |"
)


def explore(data: Corpus, embed: features.Embed, protocol: dict, jobs: int = 1) -> tuple[list[Result], dict]:
    docs, extra = data.dishes, [doc for _, doc in data.variations]
    owners = [owner for owner, _ in data.variations]
    kinds = [doc.kind for doc in docs]
    used = [features.technique_set(doc) for doc in docs]
    covered = sum(len(found) >= 2 for found in used) / len(docs)

    text = features.Text(docs, embed)
    technique = features.Items("techniques", used)
    ingredient = features.Items("ingredient vectors", [features.ingredient_set(d) for d in docs], embed)
    others = {}
    if extra:
        others = {
            text.name: text.project(extra, embed),
            technique.name: technique.project([features.technique_set(d) for d in extra]),
            ingredient.name: ingredient.project([features.ingredient_set(d) for d in extra]),
        }

    results = []
    for seed, source in enumerate((text, technique, ingredient)):
        found = scoring.score_clusters(source, kinds, seed, jobs, protocol)
        for result, method in zip(found, scoring.METHODS, strict=True):
            result.testable = source is not technique or covered >= MARKS["techniques"]["min_covered"]
            if extra:
                args = source.matrix(), others[source.name], owners, method, result.setting
                result.siblings = scoring.siblings_together(*args)
        results += found
    words = features.StepWords(docs)
    if len(words.words) > scoring.TOP:
        results += scoring.score_topics(words, kinds, jobs, protocol)
    scoring.holm(results)
    return results, {
        "dishes": len(docs),
        "variations": len(extra),
        "covered": covered,
        "step words": len(words.words),
    }


def verdict(result: Result, has_verdict: bool) -> str:
    if not has_verdict:
        return "none"
    if not result.testable:
        return "not testable"
    failed = [name for name, met in result.checks().items() if not met]
    return "PASS" if not failed else "fails: " + ", ".join(failed)


def why_no_verdict(data: Corpus, protocol: dict) -> str | None:
    if data.name == "demo":
        return "The recipes are invented. These numbers only show that the pipeline runs."
    if len(data.dishes) < protocol["min_dishes"]:
        return f"Fewer than {protocol['min_dishes']} dishes."
    if protocol["shuffles"] < MARKS["protocol"]["shuffles"]:
        return "Shorter run than the declared protocol."
    return None


def report(data: Corpus, results: list[Result], facts: dict, reason: str | None) -> str:
    """Only numbers, so it can be shared. The titles go to groups.md."""
    lines = [
        f"# Exploration of `{data.name}`",
        "",
        ", ".join(
            f"{name}: {value:.0%}" if name == "covered" else f"{name}: {value}"
            for name, value in facts.items()
        ),
        "",
        f"**No verdict.** {reason}" if reason else "Marks: `src/recetario/explore/marks.toml`.",
        "",
        HEADER,
        "| --- " * 13 + "|",
    ]
    for r in results:
        siblings = f"{r.siblings[0]:.0%} ({r.siblings[1]:.0%})" if r.siblings else ""
        lines.append(
            f"| {r.name} | {r.setting} | {r.score:.2f} | {' / '.join(f'{b:.2f}' for b in r.baselines.values())} "
            f"| {r.p_adjusted:.3f} | {r.stability:.2f} | {r.stability_shuffled:.2f} | {r.assigned:.0%} | {r.groups} "
            f"| {r.largest:.0%} | {r.kind_ami:.2f} | {siblings} | {verdict(r, reason is None)} |"
        )
    return "\n".join(lines) + "\n"


def groups(data: Corpus, results: list[Result]) -> str:
    """The recipes of every group, and the steps where no technique was recognized. Private for a real collection."""
    lines = [f"# Groups in `{data.name}`"]
    for r in results:
        lines += ["", f"## {r.name}"]
        for label in sorted(set(r.labels), key=lambda n: (n < 0, n)):
            members = [doc for doc, own in zip(data.dishes, r.labels, strict=True) if own == label]
            common = Counter(i for doc in members for i in features.ingredient_set(doc)).most_common(5)
            about = ", ".join(r.words[label] if r.words and label >= 0 else [name for name, _ in common])
            lines += ["", f"**{'Unassigned' if label < 0 else label + 1}** ({len(members)}): {about}", ""]
            lines += [f"- {doc.title}" for doc in members]
    missed = [step for doc in data.dishes for step in doc.steps if not features.techniques_in(step)]
    return (
        "\n".join([*lines, "", "## Steps without a recognized technique", "", *(f"- {s}" for s in missed)])
        + "\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("collection", choices=["demo", "private", "control"])
    parser.add_argument("--strength", type=float, default=0.8, help="control only: 0 is noise, 1 is obvious")
    parser.add_argument("--shuffles", type=int, help="shorter run for a quick look, without a verdict")
    parser.add_argument("--jobs", type=int, default=os.cpu_count())
    args = parser.parse_args()

    protocol = dict(MARKS["protocol"])
    if args.shuffles:
        protocol["shuffles"] = args.shuffles
        protocol["stability_shuffles"] = min(args.shuffles, protocol["stability_shuffles"])
    data = (
        corpus.control(args.strength) if args.collection == "control" else getattr(corpus, args.collection)()
    )
    start = time.perf_counter()
    results, facts = explore(data, features.embedder(), protocol, args.jobs)
    reason = why_no_verdict(data, protocol)
    text = report(data, results, facts, reason)

    # Git ignores both folders.
    out = PRIVATE / "explore" if args.collection == "private" else ROOT / "dist" / "explore" / data.name
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.md").write_text(text, encoding="utf-8")
    (out / "groups.md").write_text(groups(data, results), encoding="utf-8")
    numbers = [
        {k: v for k, v in dataclasses.asdict(r).items() if k not in ("labels", "words")}
        | {"checks": r.checks()}
        for r in results
    ]
    summary = {"model": features.MODEL, "protocol": protocol, "facts": facts, "results": numbers}
    (out / "results.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(text)
    print(f"{out} in {time.perf_counter() - start:.0f} s")


if __name__ == "__main__":
    main()
