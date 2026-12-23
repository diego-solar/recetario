from factories import ingredient, recipe, record_of

from recetario.evaluate import read_labels, score_video

LABEL = """
@ 1 recipes
# arroz con palta
arroz = 2 taza
palta
sal
"""


def score(*ingredients):
    record = record_of("1", recipe("arroz con palta", list(ingredients)))
    return score_video(read_labels(LABEL)["1"], record)[0]


def test_a_quantity_the_video_does_not_state_counts_as_invented():
    counts = score(ingredient("arroz", 2, "taza"), ingredient("aguacate", 1, "unidad"), ingredient("sal"))
    assert (counts["hits"], counts["stated_ok"], counts["invented"], counts["wrong"]) == (3, 1, 1, 0)


def test_a_different_quantity_counts_as_wrong():
    counts = score(ingredient("arroz", 3, "taza"), ingredient("palta"))
    assert (counts["hits"], counts["stated_ok"], counts["invented"], counts["wrong"]) == (2, 0, 0, 1)


def test_a_video_without_a_record_scores_nothing():
    counts, _ = score_video(read_labels(LABEL)["1"], None)
    assert (counts["outcome_ok"], counts["hits"], counts["expected"]) == (0, 0, 3)
