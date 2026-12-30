"""The three behaviors of the app, on the demo build, in a browser with the size of a phone."""

import re

import pytest
from playwright.sync_api import expect, sync_playwright
from serve import serving

from recetario.build import collect_versions, compile_data, write_site
from recetario.demo import demo_notes, demo_records, demo_videos


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    folder = tmp_path_factory.mktemp("site") / "demo"
    write_site(
        compile_data(collect_versions(demo_videos(), demo_records(), demo_notes(), {}), demo=True), folder
    )
    with serving(folder) as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        browser.phone = playwright.devices["Pixel 7"]
        yield browser
        browser.close()


@pytest.fixture
def page(browser, site):
    context = browser.new_context(**browser.phone, reduced_motion="reduce", base_url=site)
    page = context.new_page()
    errors = []
    page.on("pageerror", errors.append)
    page.goto("/")
    yield page
    context.close()
    assert not errors


def pick(page, food_type, *names):
    page.get_by_role("tab", name=food_type).tap()
    for name in names:
        page.get_by_role("button", name=name, exact=True).tap()


def fits(page):
    return page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_every_dish_of_the_master_list_opens_its_recipe(page):
    page.get_by_role("link", name="Recetario").tap()
    rows = page.locator(".dishes a")
    expect(rows).to_have_count(15)
    for n, name in enumerate(page.locator(".dishes h2").all_inner_texts()):
        rows.nth(n).tap()
        expect(page.get_by_role("heading", level=1)).to_have_text(name)
        expect(page.locator(".ingredients li").first).to_be_visible()
        expect(page.locator(".steps li").first).to_be_visible()
        expect(page.locator(".source")).to_have_attribute("href", re.compile("^https://"))
        assert fits(page)
        page.locator(".back").tap()


def test_the_master_list_can_be_searched(page):
    page.goto("/#/recetas")
    page.get_by_role("searchbox").fill("LIMON")
    expect(page.locator(".dishes h2").first).to_be_visible()
    assert page.locator(".dishes a").count() < 15


def test_an_unknown_quantity_is_shown_as_unknown(page):
    page.goto("/#/recetas/arroz-del-faro")
    expect(page.locator(".ingredients li", has_text="perejil")).to_contain_text("sin cantidad")
    expect(page.locator(".ingredients li", has_text="arroz")).to_contain_text("2 tazas")


def test_the_notes_of_the_video_are_shown_with_their_kind(page):
    page.goto("/#/recetas/arroz-del-faro")
    expect(page.get_by_role("heading", name="Consejos del video")).to_be_visible()
    tips = page.locator(".tips li")
    expect(tips).to_have_count(6)
    for tip, kind in zip(
        tips.all(), ["Por qué", "Técnica", "Ojo", "Cambio", "Conservación", "Dato"], strict=True
    ):
        expect(tip).to_contain_text(kind)
    expect(tips.first).to_contain_text("El limón va al final")
    assert fits(page)


def test_a_paid_brand_is_shown_as_publicity(page):
    page.goto("/#/recetas/hamburguesa-del-kiosco-azul")
    expect(page.get_by_role("heading", name="Marcas")).to_be_visible()
    brands = page.locator(".brands li")
    expect(brands).to_have_text(
        [re.compile("Tía Nadie.*publicidad"), re.compile("Vaca Lunar.*aparece en el video")]
    )
    expect(brands.first).not_to_contain_text("recomendada")
    assert fits(page)


def test_a_recipe_without_notes_or_brands_has_no_empty_sections(page):
    page.goto("/#/recetas/guiso-de-la-cabana")
    expect(page.locator(".steps")).to_be_visible()
    expect(page.get_by_role("heading", name="Consejos del video")).to_have_count(0)
    expect(page.get_by_role("heading", name="Marcas")).to_have_count(0)


def test_the_text_of_a_note_is_never_read_as_html(page):
    hostile = "<img src=x onerror=alert(1)>"

    def poison(route):
        data = route.fetch().json()
        for dish in data["dishes"]:
            dish["versions"][0]["notes"] = [{"kind": "dato", "text": hostile}]
            dish["versions"][0]["brands"] = [{"name": hostile, "product": hostile, "standing": "aparece"}]
        route.fulfill(json=data)

    page.route("**/data.json", poison)
    page.goto("/#/recetas/arroz-del-faro")
    page.reload()
    expect(page.locator(".tips li")).to_contain_text(hostile)
    expect(page.locator(".brands li")).to_contain_text(hostile)
    expect(page.locator(".card img")).to_have_count(0)


def test_ingredients_are_grouped_by_food_type(page):
    expect(page.get_by_role("tab")).to_have_count(11)
    page.get_by_role("tab", name="lácteos y huevos").tap()
    expect(page.get_by_role("button", name="huevo", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name="tomate", exact=True)).to_have_count(0)


def test_a_full_match_can_be_cooked_now(page):
    pick(page, "granos", "fideo udon")
    pick(page, "lácteos", "huevo")
    pick(page, "verduras", "cebollín")
    pick(page, "salsas", "dashi", "salsa de soya", "mirin")
    page.get_by_role("button", name="Cocinar").tap()
    expect(page.locator(".group").first).to_have_text("Para cocinar ahora")
    first = page.locator(".dishes li").first
    expect(first).to_contain_text("Sopa de la neblina")
    expect(first).not_to_contain_text("Falta")


def test_a_close_match_names_what_is_missing_and_what_is_substituted(page):
    pick(page, "carnes", "pechuga de pollo")
    pick(page, "granos", "arroz")
    pick(page, "verduras", "ajo", "cebolla")
    page.get_by_role("button", name="Cocinar").tap()
    row = page.locator(".dishes li", has_text="Arroz del faro")
    expect(row.locator(".missing")).to_contain_text("Falta: ")
    expect(row.locator(".missing")).to_contain_text("caldo de pollo")
    expect(row.locator(".swapped")).to_contain_text(re.compile("(pechuga|muslo) de pollo por|cebolla por"))
    expect(row).not_to_contain_text("sal,")
    assert fits(page)


def test_the_selection_survives_a_reload(page):
    pick(page, "verduras", "tomate")
    page.reload()
    expect(page.get_by_role("button", name="tomate", exact=True)).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="Vaciar").tap()
    expect(page.locator("#tray")).to_be_hidden()


def test_several_videos_of_a_dish_are_one_dish_with_variations(page):
    page.goto("/#/recetas")
    row = page.locator(".dishes li", has_text="Arroz del faro")
    expect(row).to_have_count(1)
    expect(row).to_contain_text("2 variaciones")
    row.locator("a").tap()
    variations = page.locator(".variation")
    expect(variations).to_have_count(2)
    expect(variations.first).to_contain_text("Agrega:")
    expect(variations.first).to_contain_text("Sin:")
    videos = {page.locator(".source").get_attribute("href")}
    videos |= {v.locator("a[target]").get_attribute("href") for v in variations.all()}
    assert len(videos) == 3

    base = page.locator(".ingredients").inner_text()
    variations.first.get_by_role("link", name="Ver esta versión").tap()
    expect(page.locator(".ingredients .added").first).to_contain_text("se agrega")
    assert page.locator(".ingredients").inner_text() != base


def test_cooking_animates_only_when_motion_is_welcome(browser, site):
    context = browser.new_context(**browser.phone, base_url=site)
    page = context.new_page()
    page.goto("/")
    pick(page, "verduras", "tomate")
    page.get_by_role("button", name="Cocinar").tap()
    expect(page.locator("#pot")).to_be_visible()
    page.locator("#pot").tap()
    expect(page.locator("#pot")).to_be_hidden()
    expect(page.get_by_role("heading", level=1)).to_have_text("Con lo que tienes")
    context.close()
