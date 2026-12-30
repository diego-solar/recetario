import json

import pytest

from recetario.dish_types import Entry, run

DISHES = 50


def entries(changed=""):
    return [Entry(f"plato {n}", f"pista {n}", f"contenido del video {n}.{changed}") for n in range(DISHES)]


def tagger(name, video, asked=None):
    """Answers with the types that each pass gives to every dish."""

    def ask(prompt):
        if asked is not None:
            asked.append(prompt)
        return json.dumps({"types": video if "contenido del video" in prompt else name})

    return lambda: ask


def person(*accepts):
    return lambda question: "s" if any(f"«{name}»" in question for name in accepts) else "n"


def cards(folder):
    return json.loads((folder / "cards.json").read_text(encoding="utf-8"))["cards"]


@pytest.mark.parametrize(
    ("name", "video", "accepts", "expected"),
    [
        (["arroz"], ["arroz", "guiso"], ["arroz", "guiso"], "VIDEO"),
        (["arroz"], ["arroz"], ["arroz"], "NAME"),
        (["arroz"], ["arroz", "guiso"], ["arroz"], "NAME"),
        (["arroz"], ["guiso"], [], "FAIL: neither"),
        (["arroz"], ["arroz"], ["pasta"], "FAIL: neither"),
        ([], [], [], "FAIL: too few dishes"),
    ],
)
def test_the_verdict_follows_the_person(tmp_path, name, video, accepts, expected):
    assert expected in run(entries(), tmp_path, tagger(name, video), person(*accepts))


def test_accepting_every_card_proves_nothing(tmp_path):
    def ask(prompt):
        return json.dumps({"types": ["arroz" if int(prompt.split("plato ")[-1].split()[0]) % 2 else "pasta"]})

    some = [Entry(f"plato {n}", "", f"plato {n} \nvideo") for n in range(DISHES)]
    assert "INCONCLUSIVE" in run(some, tmp_path, lambda: ask, lambda question: "s")


def test_the_cards_and_the_questions_do_not_say_which_pass_gave_the_tag(tmp_path, capsys):
    shown = []
    run(entries(), tmp_path, tagger(["arroz"], ["guiso"]), lambda q: shown.append(q) or "q")
    assert {frozenset(card) for card in cards(tmp_path)} == {frozenset({"dish", "type", "accepted"})}
    text = (shown[0] + capsys.readouterr().out).lower()
    assert "video" not in text
    assert "nombre" not in text


def test_there_is_no_result_until_every_card_is_judged(tmp_path):
    ask = tagger(["arroz"], ["arroz", "guiso"])
    assert "60 cards" in run(entries(), tmp_path, ask)
    replies = iter(["s", "otra cosa", "n", "q"])
    text = run(entries(), tmp_path, ask, lambda q: next(replies))
    assert text == "NOT YET: 58 cards to judge. Run the command again with --judge."
    assert not (tmp_path / "report.md").exists()


def test_judging_continues_with_the_same_cards_and_asks_gemini_nothing_more(tmp_path):
    asked = []
    ask = tagger(["arroz"], ["arroz", "guiso"], asked)
    replies = iter(["s", "q"])
    run(entries(), tmp_path, ask, lambda q: next(replies))
    before = [(c["dish"], c["type"]) for c in cards(tmp_path)]
    left = []
    run(entries(), tmp_path, ask, lambda q: left.append(q) or "s")
    assert len(asked) == 2 * DISHES
    assert len(left) == 59
    assert [(c["dish"], c["type"]) for c in cards(tmp_path)] == before


def test_the_cards_cannot_be_dealt_again_after_the_first_answer(tmp_path):
    replies = iter(["s", "q"])
    run(entries(), tmp_path, tagger(["arroz"], ["arroz"]), lambda q: next(replies))
    with pytest.raises(SystemExit):
        run(entries(" nuevo"), tmp_path, tagger(["arroz"], ["arroz", "guiso"]))


def test_an_answer_outside_the_list_is_asked_again_on_the_next_run(tmp_path):
    assert "NOT YET: some dishes" in run(entries(), tmp_path, tagger(["sushi"], ["arroz"]))
    assert "NAME" in run(entries(), tmp_path, tagger(["arroz"], ["arroz"]), person("arroz"))


def test_the_report_names_no_dish(tmp_path):
    text = run(entries(), tmp_path, tagger(["arroz"], ["arroz"]), person("arroz"))
    assert "plato 1" not in text
    assert "pista" not in text
