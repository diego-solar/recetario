import numpy as np
import pytest

pytest.importorskip("sklearn")

from recetario.explore import corpus, features, scoring
from recetario.explore.__main__ import explore, report, verdict, why_no_verdict

QUICK = scoring.MARKS["protocol"] | {
    "shuffles": 6,
    "stability_splits": 8,
    "stability_shuffles": 4,
    "stability_shuffle_splits": 2,
}


def embed(texts):
    """Stands in for the model: a text is the sum of a fixed random vector for each of its words."""
    rows = []
    for text in texts:
        seeds = [int.from_bytes(w[:5].encode(), "big") for w in features.fold(text).split() if len(w) > 3]
        rows.append(sum((np.random.default_rng(s).normal(size=64) for s in seeds), np.zeros(64)))
    return features.unit(np.array(rows))


def ingredient_results(strength):
    data = corpus.control(strength)
    source = features.Items("ingredients", [features.ingredient_set(d) for d in data.dishes])
    return scoring.score_clusters(source, [d.kind for d in data.dishes], 0, 1, QUICK)


def test_planted_families_are_found_and_noise_is_not():
    planted = ingredient_results(1)[0]
    assert planted.name == "ingredients / k-means"
    assert planted.setting == 6, "the control has six families"
    assert all(met for name, met in planted.checks().items() if name != "beats shuffled")
    for result in ingredient_results(0):
        assert not result.checks()["margin"]
        assert not result.checks()["stable"]


def test_planted_topics_repeat_and_noise_does_not():
    for strength, expected in ((1, True), (0, False)):
        data = corpus.control(strength)
        words = features.StepWords(data.dishes)
        [nmf] = scoring.score_topics(words, [d.kind for d in data.dishes], 1, QUICK, methods=["nmf"])
        assert nmf.checks()["margin"] is expected
        assert nmf.checks()["stable"] is expected


def test_the_shuffle_keeps_the_length_of_recipes_and_the_frequency_of_items():
    rng = np.random.default_rng(0)
    matrix = rng.random((40, 25)) < 0.3
    shuffled = features.swap(matrix, rng)
    assert (shuffled.sum(axis=0) == matrix.sum(axis=0)).all()
    assert (shuffled.sum(axis=1) == matrix.sum(axis=1)).all()
    assert (shuffled != matrix).any()


@pytest.mark.parametrize(
    ("step", "expected"),
    [
        ("Dóralo por ambos lados", {"dorar"}),
        ("Sirve el pollo dorado", {"dorar"}),
        ("Aliña con limón", {"alinar"}),
        ("Déjalo así en el molde", set()),
        ("Agrega el ají picante", set()),
        ("Fríe por tandas", {"freir"}),
        ("Hornea a 200 grados", {"hornear"}),
    ],
)
def test_techniques_are_recognized_in_any_verb_form(step, expected):
    assert features.techniques_in(step) == expected


def test_topics_do_not_use_ingredient_names():
    words = features.StepWords(corpus.control(0.8).dishes).words
    assert words
    assert not {"harina", "limon", "fideos", "zanahoria"} & set(words)


def test_unassigned_recipes_lower_the_silhouette():
    x = np.array([[0, 0], [0, 1], [9, 9], [9, 8], [50, 50], [70, 10]], dtype=float)
    everything = scoring.silhouette(x[:4], np.array([0, 0, 1, 1]))
    assert scoring.silhouette(x, np.array([0, 0, 1, 1, -1, -1])) == pytest.approx(everything * 4 / 6)


def test_holm_counts_every_candidate_tried():
    def result(p, testable=True):
        return scoring.Result("", 4, 0, {"a": 0}, p, 0, 0, 1, 4, 0.3, 0, [], testable=testable)

    results = [result(0.01), result(0.04), result(0.001, testable=False)]
    scoring.holm(results)
    assert [r.p_adjusted for r in results] == pytest.approx([0.03, 0.08, 1])


def test_the_demo_runs_whole_without_a_verdict_or_titles_in_the_report():
    data = corpus.demo()
    assert len(data.dishes) == 15
    assert len(data.variations) == 5
    results, facts = explore(data, embed, QUICK)
    assert len(results) == 11
    reason = why_no_verdict(data, QUICK)
    assert "invented" in reason
    assert {verdict(r, reason is None) for r in results} == {"none"}
    text = report(data, results, facts, reason)
    assert "No verdict" in text
    assert not any(doc.title in text or doc.dish in text for doc in data.dishes)


def test_only_a_large_collection_with_the_whole_protocol_gets_a_verdict():
    declared = scoring.MARKS["protocol"]
    assert why_no_verdict(corpus.control(1), declared) is None
    assert why_no_verdict(corpus.control(1, size=50), declared)
    assert why_no_verdict(corpus.control(1), QUICK)
