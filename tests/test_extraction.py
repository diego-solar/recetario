import json

import pytest
from pydantic import ValidationError

from recetario.collection import Video
from recetario.extract import ATTEMPTS, extract_video, load_records, save
from recetario.schema import Extraction, Ingredient

VIDEO = Video("1", "https://example.com/1", "cocinera", "https://example.com/@cocinera", "Panqueques", 30)


def ingredient(**changes) -> dict:
    return {
        "name": "harina",
        "original_text": "2 tazas de harina",
        "quantity": 2,
        "quantity_max": None,
        "unit": "taza",
        "preparation": None,
        "optional": False,
        "main": True,
        "source": "caption",
        **changes,
    }


def recipe(title: str) -> dict:
    return {
        "title": title,
        "dish": title.lower(),
        "kind": "plato",
        "summary": "Un plato de prueba.",
        "servings": None,
        "minutes": None,
        "ingredients": [ingredient()],
        "steps": ["Mezclar."],
        "incomplete": False,
    }


def answer(*titles: str, **changes) -> str:
    return json.dumps(
        {
            "language": "es",
            "outcome": "recipes" if titles else "no_recipe",
            "no_recipe_reason": None if titles else "Es una opinión.",
            "recipes": [recipe(t) for t in titles],
            **changes,
        }
    )


@pytest.mark.parametrize("titles", [(), ("Panqueques",), ("Salsa verde", "Salsa roja", "Pebre")])
def test_a_video_stores_zero_one_or_several_recipes(tmp_path, titles):
    save(extract_video(VIDEO, lambda prompt: answer(*titles), "fake", ""), tmp_path)

    record = load_records(tmp_path)["1"]
    assert record.outcome == ("recipes" if titles else "no_recipe")
    assert tuple(r.title for r in record.extraction.recipes) == titles


@pytest.mark.parametrize(
    "bad",
    [
        "esto no es json",
        answer("Panqueques", outcome="no_recipe"),
        answer(outcome="recipes"),
        answer(no_recipe_reason=None),
        answer("Panqueques", extra="campo inesperado"),
    ],
)
def test_an_invalid_response_is_never_stored_as_a_recipe(tmp_path, bad):
    calls = []
    save(extract_video(VIDEO, lambda prompt: calls.append(prompt) or bad, "fake", ""), tmp_path)

    record = load_records(tmp_path)["1"]
    assert record.outcome == "failed"
    assert record.failure
    assert record.extraction is None
    assert len(calls) == ATTEMPTS


def test_an_invalid_response_can_be_corrected():
    answers = iter(["{}", answer("Panqueques")])
    assert extract_video(VIDEO, lambda prompt: next(answers), "fake", "").outcome == "recipes"


def test_an_unstated_quantity_stays_unknown():
    unknown = Ingredient.model_validate(
        ingredient(quantity=None, unit=None, original_text="un poco de harina")
    )
    assert unknown.quantity is None


@pytest.mark.parametrize(
    "changes",
    [
        {"source": "seen"},
        {"original_text": ""},
        {"quantity": None, "quantity_max": 3},
        {"quantity": 0},
        {"quantity": 3, "quantity_max": 2},
    ],
)
def test_a_quantity_needs_a_stated_source(changes):
    with pytest.raises(ValidationError):
        Ingredient.model_validate(ingredient(**changes))


def test_the_schema_sent_to_the_model_requires_every_field():
    required = Extraction.model_json_schema()["$defs"]["Ingredient"]["required"]
    assert set(required) == set(Ingredient.model_fields)
