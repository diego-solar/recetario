"""Clusters and topics, their baselines, and the checks against the marks written beforehand."""

import tomllib
import warnings
from dataclasses import dataclass, field

import numpy as np
from joblib import Parallel, delayed
from scipy.optimize import linear_sum_assignment
from sklearn.cluster import HDBSCAN, AgglomerativeClustering, KMeans
from sklearn.decomposition import NMF, PCA, LatentDirichletAllocation
from sklearn.exceptions import ConvergenceWarning
from sklearn.metrics import adjusted_mutual_info_score, adjusted_rand_score, silhouette_score
from threadpoolctl import threadpool_limits

from .corpus import HERE

MARKS = tomllib.loads((HERE / "marks.toml").read_text(encoding="utf-8"))
METHODS = ("k-means", "ward", "hdbscan")
TOPIC_METHODS = ("nmf", "lda")
TOP = 10
CLEAR_TOPIC = 0.4


@dataclass
class Result:
    name: str
    setting: int
    score: float
    baselines: dict[str, float]  # median score of each baseline
    p: float
    stability: float
    stability_shuffled: float
    assigned: float
    groups: int
    largest: float
    kind_ami: float
    labels: list[int]
    words: list[list[str]] = field(default_factory=list)
    siblings: tuple[float, float] | None = None  # variations that fall with their dish, and by chance
    p_adjusted: float = 1.0
    testable: bool = True

    @property
    def margin(self) -> float:
        return self.score - max(self.baselines.values())

    def checks(self) -> dict[str, bool]:
        marks = MARKS["topics" if self.words else "clusters"]
        return {
            "beats shuffled": self.p_adjusted < marks["alpha"],
            "margin": self.margin >= marks["min_margin"],
            "stable": self.stability >= marks["min_stability"] and self.stability > self.stability_shuffled,
            "assigned": self.assigned >= marks["min_assigned"],
            "shape": self.groups >= marks["min_clusters"] and self.largest <= marks["max_largest"],
            "not just kind": self.kind_ami <= marks["max_kind_ami"],
        }


def settings(name: str, size: int) -> list[int]:
    """The declared settings that a collection of this size allows. A tiny one gets 2 and 3."""
    return [k for k in MARKS["protocol"][name] if k <= size // 6] or [2, 3]


class Clusters:
    """A fitted clustering that can also place recipes it has not seen."""

    def __init__(self, x: np.ndarray, method: str, setting: int, reduced: np.ndarray | None = None):
        self.pca = None if reduced is not None else reduce(x)
        z = reduced if reduced is not None else self.pca.transform(x)
        if method == "k-means":
            self.labels = KMeans(setting, n_init=4, random_state=0).fit_predict(z)
        elif method == "ward":
            self.labels = AgglomerativeClustering(setting).fit_predict(z)
        else:
            self.labels = HDBSCAN(min_cluster_size=setting, copy=True).fit_predict(z)
        self.count = self.labels.max() + 1
        self.centers = np.array([z[self.labels == c].mean(axis=0) for c in range(self.count)])

    def place(self, x: np.ndarray) -> np.ndarray:
        z = self.pca.transform(x)
        return ((z[:, None] - self.centers[None]) ** 2).sum(axis=2).argmin(axis=1)


def reduce(x: np.ndarray) -> PCA:
    return PCA(min(MARKS["protocol"]["components"], len(x) - 1, x.shape[1]), svd_solver="full").fit(x)


def silhouette(z: np.ndarray, labels: np.ndarray) -> float:
    """Unassigned recipes count as 0, so a method cannot win by scoring only the easy ones."""
    kept = labels >= 0
    if not 2 <= len(set(labels[kept])) < kept.sum():
        return 0.0
    return float(silhouette_score(z[kept], labels[kept]) * kept.mean())


def best_clusters(z: np.ndarray, method: str) -> tuple[float, int]:
    options = settings("density_min_size" if method == "hdbscan" else "clusters", len(z))
    return max((silhouette(z, Clusters(z, method, k, z).labels), k) for k in options)


def halves(size: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    order = rng.permutation(size)
    return order[: size // 2], order[size // 2 :]


def split_half(x: np.ndarray, method: str, setting: int, rng: np.random.Generator) -> float:
    """Clusters two halves apart. Does each one sort the other's recipes as the other did itself?"""
    if method == "hdbscan":
        setting = max(2, setting // 2)
    one, two = (x[half] for half in halves(len(x), rng))
    if min(len(one), len(two)) <= setting:
        return 0.0
    a, b = Clusters(one, method, setting), Clusters(two, method, setting)
    if min(a.count, b.count) < 2:
        return 0.0
    scores = []
    for model, other, points in ((a, b, two), (b, a, one)):
        kept = other.labels >= 0
        scores.append(adjusted_rand_score(other.labels[kept], model.place(points[kept])))
    return float(np.mean(scores))


def coherence(tops: np.ndarray, present: np.ndarray) -> float:
    """Mean NPMI of the pairs of top words of each topic, from -1 (never together) to 1 (always together)."""
    share = present.mean(axis=0)
    first, second = np.triu_indices(tops.shape[1], 1)
    a, b = tops[:, first], tops[:, second]
    both = (present[:, a] & present[:, b]).mean(axis=0)
    with np.errstate(divide="ignore", invalid="ignore"):
        npmi = np.log(both / (share[a] * share[b])) / -np.log(both)
    return float(np.where(both == 0, -1.0, np.where(both == 1, 1.0, npmi)).mean())


def fit_topics(present: np.ndarray, method: str, count: int) -> tuple:
    """The fitted model, its input, and the positions of the top words of each topic."""
    if method == "nmf":
        x = present * (np.log((1 + len(present)) / (1 + present.sum(axis=0))) + 1)
        x = x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
        model = NMF(count, init="nndsvda", max_iter=150)
    else:
        x = present.astype(float)
        model = LatentDirichletAllocation(count, max_iter=10, random_state=0)
    model.fit(x)
    return model, x, np.argsort(-model.components_, axis=1)[:, :TOP]


def best_topics(present: np.ndarray, method: str, parts: tuple[np.ndarray, np.ndarray]) -> tuple[float, int]:
    """Coherence is measured on the half that the topics did not see."""
    one, two = (present[p] for p in parts)
    found = []
    for count in settings("topics", len(present)):
        scores = [
            coherence(fit_topics(fit, method, count)[2], test) for fit, test in ((one, two), (two, one))
        ]
        found.append((float(np.mean(scores)), count))
    return max(found)


def split_half_topics(present: np.ndarray, method: str, count: int, rng: np.random.Generator) -> float:
    one, two = (fit_topics(present[half], method, count)[2] for half in halves(len(present), rng))
    shared = np.array([[len(set(a) & set(b)) / TOP for b in two] for a in one])
    return float(shared[linear_sum_assignment(-shared)].mean())


def p_value(score: float, shuffled: list[float]) -> float:
    return (1 + sum(s >= score for s in shuffled)) / (1 + len(shuffled))


def seeds(*path: int) -> np.random.Generator:
    return np.random.default_rng([MARKS["protocol"]["seed"], *path])


def quiet(task, *args):
    """One thread for each small problem: the parallel work is across shuffles."""
    with threadpool_limits(1), warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        return task(*args)


def spread(jobs: int, task, count: int) -> list:
    return Parallel(n_jobs=jobs)(delayed(quiet)(task, n) for n in range(count))


def shape(labels: np.ndarray, kinds: list[str], min_size: int = 1) -> dict:
    kept = labels >= 0
    sizes = np.bincount(labels[kept]) if kept.any() else np.array([0])
    return {
        "assigned": float(kept.mean()),
        "groups": int((sizes >= min_size).sum()),
        "largest": float(sizes.max() / len(labels)),
        "kind_ami": float(adjusted_mutual_info_score(np.array(kinds)[kept], labels[kept]))
        if kept.any()
        else 0.0,
    }


def siblings_together(x: np.ndarray, extra: np.ndarray, owners: list[int], method: str, setting: int):
    """How often another version of a dish falls in the cluster of that dish, and how often chance would do it."""
    model = Clusters(x, method, setting)
    pairs = (
        [(model.labels[o], c) for o, c in zip(owners, model.place(extra), strict=True)] if model.count else []
    )
    pairs = [(own, placed) for own, placed in pairs if own >= 0]
    if not pairs:
        return None
    everywhere = model.place(x)
    chance = np.mean([(everywhere == own).mean() for own, _ in pairs])
    return float(np.mean([own == placed for own, placed in pairs])), float(chance)


def score_clusters(source, kinds: list[str], seed: int, jobs: int, protocol: dict) -> list[Result]:
    """Scores every clustering method on one representation, against both baselines."""
    x = source.matrix()
    z = reduce(x).transform(x)

    def blob(rng: np.random.Generator) -> np.ndarray:
        return np.column_stack([rng.permutation(column) for column in z.T])

    baselines = {"shuffled content": source.shuffled, "one blob": blob}
    real = {m: quiet(best_clusters, z, m) for m in METHODS}

    def once(task: int) -> dict[tuple[str, str], tuple[float, float | None]]:
        found = {}
        for b, (baseline, make) in enumerate(baselines.items()):
            rng = seeds(seed, b, task)
            fake = make(rng)
            reduced = fake if baseline == "one blob" else reduce(fake).transform(fake)
            for method in METHODS:
                stability = None
                if task < protocol["stability_shuffles"]:
                    tries = range(protocol["stability_shuffle_splits"])
                    stability = float(
                        np.median([split_half(fake, method, real[method][1], rng) for _ in tries])
                    )
                found[method, baseline] = best_clusters(reduced, method)[0], stability
        return found

    shuffled = spread(jobs, once, protocol["shuffles"])
    results = []
    for method, (score, setting) in real.items():
        scores = {b: [s[method, b][0] for s in shuffled] for b in baselines}
        noise = {b: [v for s in shuffled if (v := s[method, b][1]) is not None] for b in baselines}
        rng = seeds(seed, 9)
        repeats = [quiet(split_half, x, method, setting, rng) for _ in range(protocol["stability_splits"])]
        labels = quiet(Clusters, z, method, setting, z).labels
        results.append(
            Result(
                name=f"{source.name} / {method}",
                setting=setting,
                score=score,
                baselines={b: float(np.median(s)) for b, s in scores.items()},
                p=max(p_value(score, s) for s in scores.values()),
                stability=float(np.median(repeats)),
                stability_shuffled=max(float(np.quantile(v, 0.95)) for v in noise.values()),
                labels=labels.tolist(),
                **shape(labels, kinds),
            )
        )
    return results


def score_topics(source, kinds: list[str], jobs: int, protocol: dict, methods=TOPIC_METHODS) -> list[Result]:
    """The same for topics over the words of the steps. Only the shuffled content applies as a baseline."""
    present = source.matrix()
    parts = halves(len(present), seeds(90))
    real = {m: quiet(best_topics, present, m, parts) for m in methods}

    def once(task: int) -> dict[str, tuple[float, float | None]]:
        rng, found = seeds(91, task), {}
        fake = source.shuffled(rng)
        for method in methods:
            stability = None
            if task < protocol["stability_shuffles"]:
                tries = range(protocol["stability_shuffle_splits"])
                stability = float(
                    np.median([split_half_topics(fake, method, real[method][1], rng) for _ in tries])
                )
            found[method] = best_topics(fake, method, parts)[0], stability
        return found

    shuffled = spread(jobs, once, protocol["shuffles"])
    results = []
    for method, (score, count) in real.items():
        scores = [s[method][0] for s in shuffled]
        rng = seeds(92)
        repeats = [
            quiet(split_half_topics, present, method, count, rng) for _ in range(protocol["stability_splits"])
        ]
        model, x, tops = quiet(fit_topics, present, method, count)
        weights = model.transform(x)
        weights = weights / np.maximum(weights.sum(axis=1, keepdims=True), 1e-12)
        labels = np.where(weights.max(axis=1) >= CLEAR_TOPIC, weights.argmax(axis=1), -1)
        results.append(
            Result(
                name=f"step words / {method}",
                setting=count,
                score=score,
                baselines={"shuffled content": float(np.median(scores))},
                p=p_value(score, scores),
                stability=float(np.median(repeats)),
                stability_shuffled=float(
                    np.quantile([v for s in shuffled if (v := s[method][1]) is not None], 0.95)
                ),
                labels=labels.tolist(),
                words=[[source.words[w] for w in top] for top in tops],
                **shape(labels, kinds, min_size=5),
            )
        )
    return results


def holm(results: list[Result]) -> None:
    """Corrects the p-values for the number of candidates tried. An untestable one still counts."""
    worst = 0.0
    ordered = sorted(results, key=lambda r: r.p if r.testable else 1.0)
    for n, result in enumerate(ordered):
        p = result.p if result.testable else 1.0
        worst = max(worst, min(1.0, p * (len(ordered) - n)))
        result.p_adjusted = worst
