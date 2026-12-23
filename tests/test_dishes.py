import pytest
from factories import ingredient, recipe, record_of

from recetario.build import UnknownIngredients, compile_data
from recetario.collection import Video


def compiled(recipes, names=None):
    videos, records = [], {}
    for n, r in enumerate(recipes):
        videos.append(
            Video(
                id=str(n),
                url=f"https://example.com/{n}",
                creator=f"c{n}",
                creator_url="",
                caption="",
                duration=1,
            )
        )
        records[str(n)] = record_of(str(n), r)
    return compile_data(videos, records, names or {}, demo=True)


def test_videos_of_the_same_dish_become_one_dish_that_links_each_video():
    data = compiled(
        [
            recipe("Pollo asado", [ingredient("pollo")]),
            recipe(
                "pollos asados", [ingredient("pollo", 1, "unidad"), ingredient("ajo", 2, "diente")], steps=4
            ),
            recipe("roast chicken", [ingredient("pollo")]),
            recipe("arroz", [ingredient("arroz")]),
        ],
        {"pollo asado": ["roast chicken"]},
    )
    assert [d["name"] for d in data["dishes"]] == ["Arroz", "Pollo asado"]
    chicken = data["dishes"][1]["versions"]
    assert {v["source"]["url"][-1] for v in chicken} == {"0", "1", "2"}
    assert chicken[0]["source"]["url"].endswith("1"), "the most complete recipe is the base"


def test_the_site_stores_an_unknown_quantity_as_null():
    data = compiled([recipe("arroz", [ingredient("arroz")])])
    assert data["dishes"][0]["versions"][0]["ingredients"][0]["quantity"] is None


def test_the_build_stops_at_an_ingredient_without_a_food_type():
    with pytest.raises(UnknownIngredients, match="kriptonita"):
        compiled([recipe("arroz", [ingredient("kriptonita")])])
