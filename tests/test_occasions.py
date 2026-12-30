import json
import tomllib

import pytest

from recetario.extract import NO_SUBTITLES, DailyQuotaReached
from recetario.occasions import Source, run

NAMES = ["fiestas", "asado", "once"]


def source(n, caption="Perfecto para las fiestas", subtitles=NO_SUBTITLES, dishes=None):
    return Source(str(n), frozenset(dishes or {f"plato {n}"}), caption, subtitles)


def claims(*pairs):
    return json.dumps({"claims": [{"occasion": o, "quote": q} for o, q in pairs]})


def count(folder, sources, answer, asked=None):
    def ask(prompt):
        if asked is not None:
            asked.append(prompt)
        return answer(prompt) if callable(answer) else answer

    return run(sources, folder, lambda: ask)


def review(folder, change):
    """Edits the review file as a person would: only the last field of each entry."""
    path = folder / "review.toml"
    entries = tomllib.loads(path.read_text(encoding="utf-8")).get("etiqueta", [])
    head, *blocks = path.read_text(encoding="utf-8").split("[[etiqueta]]")
    marked = [b.replace('correcta = ""', f'correcta = "{change(e)}"') for e, b in zip(entries, blocks)]
    path.write_text("[[etiqueta]]".join([head, *marked]), encoding="utf-8")


def full_collection(per_occasion=5):
    sources = [source(f"{name}-{n}", f"Ideal para {name}") for name in NAMES for n in range(per_occasion)]

    def answer(prompt):
        name = next(name for name in NAMES if f"Ideal para {name}" in prompt)
        return claims((name, f"Ideal para {name}"))

    return sources, answer


@pytest.mark.parametrize(
    ("caption", "subtitles", "quote"),
    [
        ("Perfecto para las\n fiestas 🎄", NO_SUBTITLES, "perfecto para las fiestas"),
        ("", "[en] great for the holidays folks", "Great for the holidays"),
        ("お弁当にぴったり", NO_SUBTITLES, "お弁当"),
    ],
)
def test_a_label_with_words_from_the_text_is_kept(tmp_path, caption, subtitles, quote):
    text = count(tmp_path, [source(1, caption, subtitles)], claims(("fiestas", quote)))
    assert "| fiestas | 1 | 0 |" in text


def test_a_label_with_words_that_the_text_does_not_have_is_dropped_and_counted(tmp_path):
    text = count(tmp_path, [source(1, "Karaage crujiente")], claims(("fiestas", "ideal para fiestas")))
    assert "| fiestas | 0 | 0 |" in text
    assert "not in the text: 1" in text


def test_an_occasion_outside_the_list_leaves_the_video_unanswered(tmp_path):
    assert "NOT YET: 1 videos" in count(tmp_path, [source(1)], claims(("domingo", "fiestas")))


def test_a_video_without_text_is_reported_and_not_asked(tmp_path):
    asked = []
    text = count(tmp_path, [source(1, caption=" ")], claims(), asked)
    assert asked == []
    assert "not asked: 1" in text


def test_a_second_run_asks_only_what_is_missing_or_changed(tmp_path):
    asked = []
    count(tmp_path, [source(1), source(2)], claims(), asked)
    count(tmp_path, [source(1), source(2, "Otra descripción"), source(3)], claims(), asked)
    assert len(asked) == 4


def test_the_same_dish_counts_once_and_so_does_a_video_with_several_recipes(tmp_path):
    same = [source(n, dishes={"karaage"}) for n in range(3)]
    several = source(9, dishes={"salsa verde", "salsa roja", "pebre"})
    text = count(tmp_path, [*same, several], claims(("fiestas", "para las fiestas")))
    assert "| fiestas | 2 | 0 |" in text


def test_too_few_dishes_fail_before_the_review(tmp_path):
    sources, answer = full_collection(per_occasion=4)
    assert "FAIL: too few" in count(tmp_path, sources, answer)


@pytest.mark.parametrize(
    ("rejected", "expected"),
    [
        (set(), "PASS"),
        ({"once-0"}, "FAIL: too few"),
        ({"once-0", "once-1"}, "FAIL: too many labels are wrong"),
    ],
)
def test_the_verdict_waits_for_the_review_and_follows_it(tmp_path, rejected, expected):
    sources, answer = full_collection()
    assert "NOT YET: 15 of 15 labels" in count(tmp_path, sources, answer)

    review(tmp_path, lambda e: "no" if e["video"] in rejected else "si")
    assert expected in count(tmp_path, sources, answer)


def test_a_run_that_stops_halfway_keeps_the_review(tmp_path):
    sources, answer = full_collection()
    count(tmp_path, sources, answer)
    review(tmp_path, lambda e: "si")

    def no_quota(prompt):
        raise DailyQuotaReached

    changed = [source(s.video_id, s.caption + " hoy", dishes=s.dishes) for s in sources]
    assert "NOT YET: 15 videos" in count(tmp_path, changed, no_quota)
    assert "PASS" in count(tmp_path, changed, answer)


def test_the_report_has_no_words_from_the_videos(tmp_path):
    text = count(
        tmp_path, [source(1, "Secreto para las fiestas")], claims(("fiestas", "Secreto para las fiestas"))
    )
    assert "Secreto" not in text
    assert "plato 1" not in text


def test_a_quote_with_quotation_marks_and_line_breaks_survives_the_review_file(tmp_path):
    caption = 'Para "las fiestas"\\ \n🎄'
    count(tmp_path, [source(1, caption)], claims(("fiestas", caption)))
    entry = tomllib.loads((tmp_path / "review.toml").read_text(encoding="utf-8"))["etiqueta"][0]
    assert entry["cita"] == caption.strip()
