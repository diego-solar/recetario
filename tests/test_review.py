import pytest
from factories import ingredient, recipe, record_of

from recetario.collection import Video
from recetario.review import ADDED_WARNING, HEALTH, MISMATCH, SHARED_AMOUNT, SPONSORED, report, review
from recetario.schema import Brand, Note, Notes, NotesRecord


def amount(name, words, quantity=1.0):
    return ingredient(name, quantity, "cucharada").model_copy(update={"original_text": words})


def note(text, quote="palabras del video", kind="dato", in_recipe=False):
    return Note(recipe=None, kind=kind, text=text, quote=quote, source="speech", in_recipe=in_recipe)


def brand(name, product, standing):
    return Brand(recipe=None, name=name, product=product, standing=standing, quote=name, source="caption")


def flags_of(ingredients=(), notes=(), brands=(), caption=""):
    video = Video("1", "https://example.com/1", "cocinera", "", caption, 30)
    records = {"1": record_of("1", recipe("guiso", list(ingredients) or [ingredient("arroz")]))}
    answer = Notes(brands=list(brands), notes=list(notes))
    stored = {"1": NotesRecord(video_id="1", model="test", asked="", answer=answer)}
    return review([video], records, stored)


def reasons(**parts):
    return [flag.reason for flag in flags_of(**parts)]


def test_one_amount_for_two_ingredients_is_flagged_with_its_source():
    words = "1 cda de comino y cilantro molidos"
    [flag] = flags_of([amount("comino", words), amount("cilantro", words)], caption=f"Lleva {words}.")
    assert flag.reason == SHARED_AMOUNT
    assert "comino 1 cucharada, cilantro 1 cucharada" in flag.text
    assert flag.quote == words


def test_a_shared_amount_is_flagged_even_if_the_video_says_it_twice():
    words = "1 cda de comino y cilantro"
    spices = [amount("comino", words), amount("cilantro", words)]
    assert reasons(ingredients=spices, caption=f"{words}. Repito, {words}.") == [SHARED_AMOUNT]


def test_the_same_ingredient_twice_does_not_share_its_amount():
    assert reasons(ingredients=[amount("huevo", "1 huevo"), amount("huevo", "1 huevo")]) == []


def test_ingredients_without_an_amount_are_not_shared():
    words = "sal y pimienta al gusto"
    assert reasons(ingredients=[amount("sal", words, None), amount("pimienta", words, None)]) == []


@pytest.mark.parametrize(
    "text",
    [
        "Contradicción: el video usa 1 litro de agua y el texto pide medio.",
        "La descripción pide cebolla, pero en el video se usa puerro.",
        "La receta usa 200 g en total, no 200 g de cada harina.",
        "Lleva vinagre de arroz, no el de vino de la lista de ingredientes.",
    ],
)
def test_a_note_that_reports_a_mismatch_is_flagged(text):
    assert reasons(notes=[note(text)]) == [MISMATCH]


def test_a_warning_that_the_quote_does_not_make_is_flagged():
    invented = note("No hay que lavar el arroz.", "y el arroz lo lavaste, qué elegante", "error")
    assert reasons(notes=[invented]) == [ADDED_WARNING]


@pytest.mark.parametrize(
    "quote",
    [
        "nunca laves el arroz",
        "don't wash the rice",
        "Don’t wash it",
        "米を洗わないで",
        "avoid washing it",
        "wet rice burns",
    ],
)
def test_a_warning_that_the_quote_makes_is_not_flagged(quote):
    assert reasons(notes=[note("Evita lavar el arroz.", quote, "error")]) == []


def test_a_health_claim_is_flagged():
    assert reasons(notes=[note("El caldo es más sano que la crema.")]) == [HEALTH]


def test_a_note_about_an_advertised_product_is_flagged():
    notes = [note("La margarina deja la masa más suave."), note("El horno va a 180 °C.")]
    assert reasons(notes=notes, brands=[brand("Faro Viejo", "margarina", "publicidad")]) == [SPONSORED]
    assert reasons(notes=notes, brands=[brand("Faro Viejo", "margarina", "recomendada")]) == []


@pytest.mark.parametrize(
    ("product", "text", "expected"),
    [("mezcla para queque", "Sirve para decorar.", []), ("sal de mar", "La sal va al final.", [SPONSORED])],
)
def test_only_the_words_that_name_the_product_count(product, text, expected):
    assert reasons(notes=[note(text)], brands=[brand("Faro Viejo", product, "publicidad")]) == expected


def test_a_note_that_the_site_does_not_show_is_not_flagged():
    assert reasons(notes=[note("El caldo es más sano.", in_recipe=True)]) == []


def test_the_report_puts_each_flag_next_to_its_source():
    text = report(flags_of(notes=[note("El caldo es más sano.", "this broth is healthier")]))
    assert "El caldo es más sano.\n    source: this broth is healthier" in text
    assert text.endswith("flags: 1, videos: 1")
    assert report([]) == "flags: 0, videos: 0"
