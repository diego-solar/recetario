import json
from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace

import pytest
from factories import ingredient, recipe, record_of

from recetario.build import collect_versions, compile_data
from recetario.collection import Video
from recetario.extract import ATTEMPTS, DailyQuotaReached, Gemini
from recetario.notes import answer_all, build_questions, load_notes
from recetario.schema import Extraction, Notes, VideoRecord

VIDEO = Video("1", "https://example.com/1", "cocinera", "", "Dos platos para la semana", 30)
RICE = recipe("arroz", [ingredient("arroz")])
CHICKEN = recipe("pollo asado", [ingredient("pollo")])


def note(text, number=None, **changes):
    return {
        "recipe": number,
        "kind": "razon",
        "text": text,
        "quote": f"palabras privadas sobre {text}",
        "source": "speech",
        "in_recipe": False,
        **changes,
    }


def brand(name, number=None, standing="aparece"):
    return {
        "recipe": number,
        "name": name,
        "product": "arroz",
        "standing": standing,
        "quote": f"palabras privadas sobre {name}",
        "source": "product_label",
    }


def answer(*notes, brands=()):
    return json.dumps({"brands": list(brands), "notes": list(notes)})


class FakeGemini:
    """Gives the prepared answers in order and keeps what it receives."""

    model = "fake"

    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []
        self.shown = []

    @contextmanager
    def showing(self, path, schema):
        self.shown.append((path.name, schema))
        yield self.ask

    def ask(self, prompt):
        self.prompts.append(prompt)
        given = self.answers.pop(0)
        if isinstance(given, Exception):
            raise given
        return given


class FailedCleanup(Gemini):
    """Uploads and deletes with the real code, against a service that refuses every deletion."""

    model = "fake"

    def __init__(self, given):
        self.given = given
        self.refused = []
        video = SimpleNamespace(name="files/1", state=SimpleNamespace(name="ACTIVE"))
        self.client = SimpleNamespace(files=SimpleNamespace(upload=lambda **_: video, delete=self.refuse))

    def refuse(self, name):
        self.refused.append(name)
        raise ConnectionError("sin conexión")

    def ask(self, file, prompt, schema):
        if isinstance(self.given, Exception):
            raise self.given
        return self.given


def run(folder, gemini, videos=(VIDEO,), recipes=(RICE, CHICKEN), again=False):
    records = {v.id: record_of(v.id, *recipes) for v in videos}
    questions = build_questions(list(videos), records, folder)
    return answer_all(questions, gemini, workers=1, again=again, folder=folder, videos=folder)


def compiled(folder):
    records = {VIDEO.id: record_of(VIDEO.id, RICE, CHICKEN)}
    data = compile_data(collect_versions([VIDEO], records, load_notes(folder), {}), demo=True)
    return {d["name"]: d["versions"][0] for d in data["dishes"]}


def test_a_video_with_notes_is_not_asked_again(tmp_path):
    first, second = FakeGemini(answer(note("el reposo"))), FakeGemini()
    run(tmp_path, first)
    run(tmp_path, second)
    assert first.shown == [("1.mp4", Notes)]
    assert len(first.prompts) == 1
    assert second.prompts == []
    assert load_notes(tmp_path)["1"].answer.notes[0].text == "el reposo"


@pytest.mark.parametrize(
    "change",
    [
        {"videos": [replace(VIDEO, caption="Otra descripción")]},
        {"recipes": [RICE, recipe("pollo asado", [ingredient("pollo")], steps=2)]},
        {"again": True},
    ],
)
def test_a_video_is_asked_again_when_its_question_changes_or_on_request(tmp_path, change):
    run(tmp_path, FakeGemini(answer(note("la idea vieja"))))
    run(tmp_path, FakeGemini(answer(note("la idea nueva"))), **change)
    assert [n.text for n in load_notes(tmp_path)["1"].answer.notes] == ["la idea nueva"]


def test_new_subtitles_ask_the_video_again(tmp_path):
    run(tmp_path, FakeGemini(answer()))
    (tmp_path / "1.es.vtt").write_text("WEBVTT\n\n00:00 --> 00:01\nDéjalo reposar", encoding="utf-8")
    second = FakeGemini(answer())
    run(tmp_path, second)
    assert "Déjalo reposar" in second.prompts[0]


def test_the_model_reads_the_stored_recipes_with_their_numbers(tmp_path):
    gemini = FakeGemini(answer())
    run(tmp_path, gemini)
    for number, dish, food in [(1, "arroz", "arroz"), (2, "pollo asado", "pollo")]:
        recipe_text = f"Receta {number}: {dish}\nIngredientes:\n- {food}: {food}\nPasos:\n1. Cocina."
        assert recipe_text in gemini.prompts[0]


@pytest.mark.parametrize("wrong", [note("el reposo", 3), note("el reposo", 0)])
def test_a_note_about_a_recipe_that_does_not_exist_goes_back_to_the_model(tmp_path, wrong):
    gemini = FakeGemini(answer(wrong), answer(note("el reposo", 2)))
    run(tmp_path, gemini)
    assert len(gemini.prompts) == 2
    assert "notes.0.recipe" in gemini.prompts[1]
    assert load_notes(tmp_path)["1"].answer.notes[0].recipe == 2


def test_a_brand_of_a_recipe_that_does_not_exist_is_never_stored(tmp_path):
    run(tmp_path, FakeGemini(*[answer(brands=[brand("Faro Viejo", 3)])] * ATTEMPTS))
    assert load_notes(tmp_path) == {}


def test_a_failed_video_is_reported_and_retried_in_the_next_run(tmp_path, capsys):
    assert run(tmp_path, FakeGemini(RuntimeError("sin respuesta"))) == 0
    assert "1 failed" in capsys.readouterr().out
    assert load_notes(tmp_path) == {}
    run(tmp_path, FakeGemini(answer()))
    assert set(load_notes(tmp_path)) == {"1"}


def test_the_daily_quota_stops_the_run_and_keeps_what_was_done(tmp_path):
    videos = [replace(VIDEO, id=str(n)) for n in range(1, 4)]
    gemini = FakeGemini(answer(), DailyQuotaReached("fake"))
    assert run(tmp_path, gemini, videos) == 2
    assert len(gemini.prompts) == 2
    assert set(load_notes(tmp_path)) == {"1"}
    assert run(tmp_path, FakeGemini(answer(), answer()), videos) == 0
    assert set(load_notes(tmp_path)) == {"1", "2", "3"}


@pytest.mark.parametrize("damage", [b"", b"\0" * 300, b'{"video_id": "1", "answer": {"bra'])
def test_a_file_that_a_power_cut_damaged_is_asked_again(tmp_path, damage):
    (tmp_path / "1.json").write_bytes(damage)
    run(tmp_path, FakeGemini(answer(note("el reposo"))))
    assert load_notes(tmp_path)["1"].answer.notes[0].text == "el reposo"


def test_the_notes_are_stored_even_if_the_uploaded_video_cannot_be_deleted(tmp_path):
    (tmp_path / "1.mp4").touch()
    gemini = FailedCleanup(answer(note("el reposo")))
    run(tmp_path, gemini)
    assert gemini.refused == ["files/1"]
    assert set(load_notes(tmp_path)) == {"1"}


def test_the_daily_quota_stops_the_run_even_if_the_uploaded_video_cannot_be_deleted(tmp_path):
    (tmp_path / "1.mp4").touch()
    assert run(tmp_path, FailedCleanup(DailyQuotaReached("fake"))) == 2


def test_a_video_without_recipes_is_not_asked(tmp_path):
    opinion = Extraction(language="es", outcome="no_recipe", no_recipe_reason="Es una opinión.", recipes=[])
    record = VideoRecord(
        video_id="1", model="test", prompt_version=1, outcome="no_recipe", extraction=opinion
    )
    for records in ({}, {"1": record}):
        assert build_questions([VIDEO], records, tmp_path) == []


def test_each_recipe_gets_its_own_notes_and_the_shared_ones(tmp_path):
    notes = [note("lavar", 1), note("la piel", 2), note("la sal")]
    brands = [brand("Faro Viejo", 1, "publicidad"), brand("Nube Baja")]
    run(tmp_path, FakeGemini(answer(*notes, brands=brands)))
    dishes = compiled(tmp_path)
    assert dishes["Arroz"]["notes"] == [
        {"kind": "razon", "text": "lavar"},
        {"kind": "razon", "text": "la sal"},
    ]
    assert dishes["Pollo asado"]["notes"] == [
        {"kind": "razon", "text": "la piel"},
        {"kind": "razon", "text": "la sal"},
    ]
    assert dishes["Arroz"]["brands"] == [
        {"name": "Faro Viejo", "product": "arroz", "standing": "publicidad"},
        {"name": "Nube Baja", "product": "arroz", "standing": "aparece"},
    ]
    assert [b["name"] for b in dishes["Pollo asado"]["brands"]] == ["Nube Baja"]


def test_the_site_leaves_out_quotes_and_what_the_recipe_already_says(tmp_path):
    notes = [note("la sal"), note("lo repetido", in_recipe=True)]
    run(tmp_path, FakeGemini(answer(*notes, brands=[brand("Faro Viejo")])))
    published = json.dumps(compiled(tmp_path), ensure_ascii=False)
    assert "la sal" in published
    assert "lo repetido" not in published
    assert "palabras privadas" not in published


def test_a_note_gives_temperatures_in_celsius(tmp_path):
    run(tmp_path, FakeGemini(answer(note("A 450 grados queda crujiente."))))
    assert compiled(tmp_path)["Arroz"]["notes"][0]["text"] == "A 230 °C queda crujiente."


def test_a_video_without_a_notes_file_has_empty_lists(tmp_path):
    version = compiled(tmp_path)["Arroz"]
    assert (version["notes"], version["brands"]) == ([], [])
