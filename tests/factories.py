"""Short ways to make valid records for the tests."""

from recetario.schema import Extraction, Ingredient, Recipe, VideoRecord


def ingredient(name, quantity=None, unit=None):
    return Ingredient(
        name=name,
        original_text=name,
        quantity=quantity,
        quantity_max=None,
        unit=unit,
        source="caption" if quantity else "seen",
        preparation=None,
        optional=False,
        main=True,
    )


def recipe(dish, ingredients, steps=1):
    return Recipe(
        title=dish,
        dish=dish,
        kind="plato",
        summary="Un plato.",
        servings=None,
        minutes=None,
        ingredients=ingredients,
        steps=["Cocina."] * steps,
        incomplete=False,
    )


def record_of(video_id, *recipes):
    extraction = Extraction(language="es", outcome="recipes", no_recipe_reason=None, recipes=list(recipes))
    return VideoRecord(
        video_id=video_id, model="test", prompt_version=1, outcome="recipes", extraction=extraction
    )
