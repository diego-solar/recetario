import pytest
from factories import ingredient, recipe, record_of

from recetario.build import UnknownIngredients, celsius, collect_versions, compile_data
from recetario.collection import Video


def compiled(recipes, dishes=None):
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
    return compile_data(collect_versions(videos, records, {}, dishes or {}), demo=True)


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
        {"pollo asado": ["2/0"]},
    )
    assert [d["name"] for d in data["dishes"]] == ["Arroz", "Pollo asado"]
    chicken = data["dishes"][1]["versions"]
    assert {v["source"]["url"][-1] for v in chicken} == {"0", "1", "2"}
    assert chicken[0]["source"]["url"].endswith("1"), "the most complete recipe is the base"


def test_the_site_stores_an_unknown_quantity_as_null():
    data = compiled([recipe("arroz", [ingredient("arroz")])])
    assert data["dishes"][0]["versions"][0]["ingredients"][0]["quantity"] is None


def test_a_repeated_ingredient_is_listed_again_only_with_a_quantity():
    parts = [
        ingredient("sal"),
        ingredient("ajo", 1, "diente"),
        ingredient("ajo", 2, "diente"),
        ingredient("sal"),
    ]
    listed = compiled([recipe("arroz", parts)])["dishes"][0]["versions"][0]["ingredients"]
    assert [(i["name"], i["quantity"]) for i in listed] == [("sal", None), ("ajo", 1), ("ajo", 2)]


def test_the_build_stops_at_an_ingredient_without_a_food_type():
    with pytest.raises(UnknownIngredients, match="kriptonita"):
        compiled([recipe("arroz", [ingredient("kriptonita")])])


@pytest.mark.parametrize(
    ("step", "expected"),
    [
        ("Hornea a 450 grados por 10 minutos.", "Hornea a 230 °C por 10 minutos."),
        ("Hornea a 300°F.", "Hornea a 150 °C."),
        ("Fríe a 180 grados.", "Fríe a 180 °C."),
        ("Entibia a 60 grados Celsius (140 grados Fahrenheit) y sirve.", "Entibia a 60 °C y sirve."),
        ("Llega a 85 °C, retira.", "Llega a 85 °C, retira."),
        ("Gira la olla 30 veces.", "Gira la olla 30 veces."),
    ],
)
def test_temperatures_are_shown_in_celsius(step, expected):
    assert celsius(step) == expected
