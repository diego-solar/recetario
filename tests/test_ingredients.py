import re

import pytest

from recetario.build import DATA, WEB, read_icons
from recetario.ingredients import catalog, names_by_type, resolve


def test_palta_aguacate_and_avocado_are_one_ingredient_with_one_food_type():
    entries = {resolve(name) for name in ("Palta", "aguacate", "avocado", "Paltas", "palta molida")}
    assert len(entries) == 1
    assert entries.pop().food_type == "frutas"


@pytest.mark.parametrize(
    ("spelling", "name"),
    [
        ("Limones", "limón"),
        ("cebolla en pluma", "cebolla"),
        ("soy sauce", "salsa de soya"),
        ("pasta de miso", "miso"),
    ],
)
def test_other_spellings(spelling, name):
    assert resolve(spelling).name == name


def test_an_unknown_name_is_not_guessed():
    assert resolve("pasta de algo raro") is None


def test_no_ingredient_belongs_to_two_food_types():
    names = [name for entries in names_by_type().values() for name in entries]
    assert len(names) == len(set(names))
    assert catalog()


def test_every_ingredient_has_a_drawing_that_exists():
    icons = read_icons()
    names = {name for entries in names_by_type().values() for name in entries}
    assert icons.keys() == names
    source = (WEB / "icons.js").read_text(encoding="utf-8")
    missing = {
        s
        for s, *_ in icons.values()
        if not re.search(rf'^\s*"?{re.escape(s)}"?\s*[:(]', source, re.MULTILINE)
    }
    assert not missing


def test_substitutes_are_catalog_names():
    text = (DATA / "sustitutos.toml").read_text(encoding="utf-8")
    names = {
        n
        for group in re.findall(r"ingredientes = \[(.*?)\]", text, re.DOTALL)
        for n in re.findall(r'"(.*?)"', group)
    }
    assert not {n for n in names if resolve(n) is None or resolve(n).name != n}
