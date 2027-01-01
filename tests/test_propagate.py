import numpy as np
import pytest

pytest.importorskip("sklearn")

from test_explore import embed

from recetario.explore import corpus, propagate

QUICK = propagate.RULES | {"repeats": 10, "shuffles": 20, "shuffle_repeats": 3}


def control(strength):
    similarity = propagate.similarities(corpus.control(strength).dishes, embed)
    return propagate.curves(similarity, np.arange(150) % 6, QUICK)


def test_seeds_recover_planted_families_and_nothing_in_noise():
    planted = control(1)
    assert len(planted) == 8
    assert all(r.accuracy[5] > 0.9 and r.p == pytest.approx(1 / 21) for r in planted if "techn" not in r.name)
    for result in control(0):
        assert result.accuracy[5] < 0.3, "chance is 1 in 6"
        assert not result.checks()["accurate"]


def chain():
    """0-1-2-3 and 4-5 are linked, and 6 is alone."""
    similarity = np.zeros((7, 7))
    for a, b in ((0, 1), (1, 2), (2, 3), (4, 5)):
        similarity[a, b] = similarity[b, a] = 1
    return propagate.Graph(similarity)


@pytest.mark.parametrize("method", propagate.METHODS)
def test_a_group_travels_through_dishes_without_one(method):
    scores = chain().score(method, np.array([0, 4]), np.array([0, 1]), 2)
    assert scores[:4].argmax(axis=1).tolist() == [0, 0, 0, 0]
    assert scores[5].argmax() == 1
    assert chain().score("vote", np.array([0, 4]), np.array([0, 1]), 2)[3].max() == 0, (
        "the vote sees one step"
    )


def test_an_unreached_dish_counts_as_wrong():
    for method in (*propagate.METHODS, "vote"):
        scores = chain().score(method, np.array([0, 4]), np.array([0, 1]), 2)
        assert propagate.recalls(scores[[6, 5]], np.array([0, 1])).tolist() == [0, 1]


def test_seeds_and_test_dishes_never_overlap():
    groups = np.array([0] * 12 + [1] * 13 + [-1] * 5)
    pools, test = propagate.split(groups, np.random.default_rng(0))
    assert not set(np.concatenate(pools)) & set(test)
    assert set(np.concatenate([*pools, test])) == set(range(25))


def test_small_groups_are_left_out_and_few_labels_give_no_verdict():
    enough = [g for g in "abcdefg" for _ in range(12)]
    assert propagate.usable([*enough, "", "tiny"]) == (list("abcdefg"), None)
    assert propagate.usable(enough[:40])[1]


def test_the_template_is_filled_in_read_back_and_never_overwritten(tmp_path):
    data, path = corpus.demo(), tmp_path / "familias.toml"
    propagate.write_template(path, data)
    assert propagate.read_labels(path, data) == [""] * 15
    path.write_text(
        path.read_text(encoding="utf-8").replace('faro" = ""', 'faro" = "arroces"'), encoding="utf-8"
    )
    assert "arroces" in propagate.read_labels(path, data)
    with pytest.raises(SystemExit, match="already exists"):
        propagate.write_template(path, data)
    path.write_text('"plato fantasma" = "x"', encoding="utf-8")
    with pytest.raises(SystemExit, match="plato fantasma"):
        propagate.read_labels(path, data)


def test_every_dish_without_a_group_gets_a_suggestion_and_the_report_has_no_names():
    data = corpus.demo()
    labels = propagate.read_labels(propagate.DEMO_LABELS, data)
    similarity = propagate.similarities(data.dishes, embed)
    suggested = propagate.suggest(data, similarity["all three"], labels)
    for doc, label in zip(data.dishes, labels, strict=True):
        assert (doc.dish in suggested) == (not label)
    names, reason = propagate.usable(labels)
    results = propagate.curves(similarity, np.array([names.index(x) if x else -1 for x in labels]), QUICK)
    text = propagate.report(data, results, {}, reason)
    assert "No verdict" in text
    assert not any(name in text for name in [*names, *(d.dish for d in data.dishes)])
