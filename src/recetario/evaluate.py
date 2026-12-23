"""Scores the extractions against hand-written labels. The labels stay private, the scores are public."""

import argparse
import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .extract import load_records
from .ingredients import key, resolve
from .paths import EXTRACTIONS, PRIVATE
from .schema import Recipe, VideoRecord

LABELS = PRIVATE / "eval" / "labels.txt"
SPLIT = PRIVATE / "eval" / "split.json"
Amount = tuple[float, str] | None


@dataclass
class LabelRecipe:
    dish: str
    optional: bool
    required: dict[str, set[Amount]] = field(default_factory=dict)
    allowed: dict[str, set[Amount]] = field(default_factory=dict)

    def amounts(self, name: str) -> set[Amount]:
        return self.required.get(name, set()) | self.allowed.get(name, set())


def canonical(name: str) -> str:
    entry = resolve(name)
    return entry.name if entry else key(name)


def read_labels(text: str) -> dict[str, list[LabelRecipe]]:
    labels: dict[str, list[LabelRecipe]] = {}
    for line in text.splitlines():
        if not line.strip() or line.startswith("//"):
            continue
        if line.startswith("@"):
            _, video_id, _ = line.split()
            labels[video_id] = []
        elif line.startswith("#"):
            dish = line[1:].strip()
            labels[video_id].append(LabelRecipe(dish.lstrip("?"), dish.startswith("?")))
        else:
            name, _, stated = line.partition("=")
            amount = None
            if stated:
                number, unit = stated.split()
                amount = (float(number), unit)
            recipe = labels[video_id][-1]
            group = recipe.allowed if name.startswith("?") else recipe.required
            group.setdefault(canonical(name.lstrip("?")), set()).add(amount)
    return labels


def amounts_of(recipe: Recipe) -> dict[str, set[Amount]]:
    found: dict[str, set[Amount]] = {}
    for item in recipe.ingredients:
        amount = (item.quantity, item.unit or "unidad") if item.quantity is not None else None
        found.setdefault(canonical(item.name), set()).add(amount)
    return found


def same(a: Amount, b: Amount) -> bool:
    return a is not None and b is not None and abs(a[0] - b[0]) < 0.02 and a[1] == b[1]


def score_video(expected: list[LabelRecipe], record: VideoRecord | None) -> tuple[Counter, list[str]]:
    """Counts hits and misses for one video. Each expected recipe takes the extracted one that overlaps most."""
    c, notes = Counter(videos=1), []
    found = [amounts_of(r) for r in record.extraction.recipes] if record and record.extraction else []
    needed = sum(not e.optional for e in expected)
    c["outcome_ok"] = bool(record) and record.outcome == ("recipes" if expected else "no_recipe")
    c["count_ok"] = needed <= len(found) <= len(expected)
    if not c["count_ok"]:
        notes.append(f"recipes: expected {needed}, found {len(found)}")

    pairs = sorted(
        (
            (len(e.required.keys() & f.keys()), i, j)
            for i, e in enumerate(expected)
            for j, f in enumerate(found)
        ),
        reverse=True,
    )
    match: dict[int, int] = {}
    for overlap, i, j in pairs:
        if overlap and i not in match and j not in match.values():
            match[i] = j

    for i, label in enumerate(expected):
        if i not in match and label.optional:
            continue
        got = found[match[i]] if i in match else {}
        hits = label.required.keys() & got.keys()
        missed, extra = label.required.keys() - hits, got.keys() - hits - label.allowed.keys()
        c.update(expected=len(label.required), hits=len(hits), extra=len(extra))
        if missed or extra:
            notes.append(f"{label.dish}: missed {sorted(missed)}, extra {sorted(extra)}")
        for name, amounts in got.items():
            stated = {a for a in label.amounts(name) if a}
            for amount in amounts - {None}:
                if any(same(amount, a) for a in stated):
                    continue
                renamed = any(same(amount, a) for n in missed for a in label.required[n])
                if renamed:
                    continue
                kind = "wrong" if stated else "invented"
                c[kind] += 1
                notes.append(f"{label.dish}: {kind} quantity {name} {amount}, stated {stated or 'nothing'}")
        for name, amounts in label.required.items():
            for amount in amounts - {None}:
                c["stated"] += 1
                if any(same(amount, a) for a in got.get(name, ())):
                    c["stated_ok"] += 1
                elif name in got and got[name] == {None}:
                    notes.append(f"{label.dish}: lost quantity {name} {amount}")
    return c, notes


def report(c: Counter) -> dict[str, str]:
    def ratio(a: int, b: int) -> str:
        return f"{a}/{b} ({a / b:.0%})" if b else "0/0"

    return {
        "outcome correct": ratio(c["outcome_ok"], c["videos"]),
        "number of recipes correct": ratio(c["count_ok"], c["videos"]),
        "ingredient recall": ratio(c["hits"], c["expected"]),
        "ingredient precision": ratio(c["hits"], c["hits"] + c["extra"]),
        "stated quantities captured": ratio(c["stated_ok"], c["stated"]),
        "wrong quantities": str(c["wrong"]),
        "invented quantities": str(c["invented"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extractions", type=Path, default=EXTRACTIONS)
    parser.add_argument("--notes", action="store_true", help="print every difference")
    args = parser.parse_args()
    labels, records = read_labels(LABELS.read_text(encoding="utf-8")), load_records(args.extractions)
    columns = {}
    for split, ids in json.loads(SPLIT.read_text()).items():
        total = Counter()
        for video_id in ids:
            counts, notes = score_video(labels[video_id], records.get(video_id))
            total += counts
            if args.notes and notes:
                print(f"[{split}] {video_id}", *notes, sep="\n    ")
        columns[f"{split} ({len(ids)})"] = report(total)
    print("| Measure |", " | ".join(columns), "|")
    print("| --- " * (len(columns) + 1) + "|")
    for measure in next(iter(columns.values())):
        print(f"| {measure} |", " | ".join(c[measure] for c in columns.values()), "|")


if __name__ == "__main__":
    main()
