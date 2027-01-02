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


def test_each_version_of_a_dish_shows_its_own_notes_and_brands(page):
    def label(route):
        data = route.fetch().json()
        for dish in data["dishes"]:
            for n, version in enumerate(dish["versions"]):
                version["notes"] = [{"kind": "dato", "text": f"Consejo {n}"}]
                version["brands"] = [{"name": f"Marca {n}", "product": "arroz", "standing": "aparece"}]
        route.fulfill(json=data)

    page.route("**/data.json", label)
    page.goto("/#/recetas/arroz-del-faro/1")
    page.reload()
    expect(page.locator(".tips li")).to_contain_text("Consejo 1")
    expect(page.locator(".brands li")).to_contain_text("Marca 1")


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


def test_a_suggested_recipe_says_what_you_have_what_is_missing_and_what_to_swap(page):
    pick(page, "carnes", "pechuga de pollo")
    pick(page, "granos", "arroz")
    pick(page, "verduras", "ajo", "cebolla")
    page.get_by_role("button", name="Cocinar").tap()
    row = page.locator(".dishes li", has_text="Arroz del faro")
    stated = row.locator(".meta").inner_text()
    row.locator("a").tap()
    page.get_by_role("link", name="Base").tap()

    def ingredient(name):
        return page.locator(".ingredients li", has=page.get_by_text(name, exact=True)).first

    expect(ingredient("arroz")).to_contain_text("Tienes")
    expect(ingredient("muslo de pollo")).to_contain_text("Cambio: pechuga de pollo")
    expect(ingredient("caldo de pollo")).to_contain_text("Falta")
    for assumed_or_optional in ("sal", "perejil"):
        expect(ingredient(assumed_or_optional)).not_to_contain_text("Falta")
    assert fits(page)

    page.locator(".back").tap()
    expect(page.get_by_role("heading", level=1)).to_have_text("Con lo que tienes")
    page.locator(".dishes li", has_text="Arroz del faro").locator("a").tap()
    expect(page.locator(".facts")).to_contain_text(stated)


def test_a_recipe_remembers_that_it_was_suggested_after_a_reload(page):
    pick(page, "granos", "arroz")
    page.get_by_role("button", name="Cocinar").tap()
    page.locator(".dishes a").first.tap()
    page.reload()
    expect(page.get_by_role("link", name="Ingredientes")).to_have_attribute("aria-current", "page")
    page.locator(".back").tap()
    expect(page.get_by_role("heading", level=1)).to_have_text("Con lo que tienes")


def test_a_recipe_marks_nothing_as_missing_without_a_selection(page):
    page.goto("/#/recetas/arroz-del-faro")
    expect(page.locator(".ingredients li").first).to_be_visible()
    expect(page.locator(".card")).not_to_contain_text("Falta")
    expect(page.locator(".facts")).not_to_contain_text("Tienes")


FAKE_SCREEN_LOCK = """
window.locks = [];
Object.defineProperty(navigator, "wakeLock", { value: { request: async () => {
  const lock = { released: false, release: async () => { lock.released = true; } };
  locks.push(lock);
  return lock;
} } });
"""
HELD_LOCKS = "locks.filter((lock) => !lock.released).length"


def place_in_history(page):
    return page.evaluate("navigation.currentEntry.index")


def test_a_recipe_is_cooked_one_step_at_a_time(page):
    page.goto("/#/recetas")
    page.locator(".dishes li", has_text="Arroz del faro").locator("a").tap()
    expect(page.locator(".steps li")).to_have_count(5)
    all_steps = page.locator(".steps li").all_inner_texts()
    recipe = place_in_history(page)
    page.get_by_role("link", name="Cocinar paso a paso").tap()

    named = page.locator(".cooking > .ingredients li")
    for n, step in enumerate(all_steps, 1):
        expect(page.get_by_role("heading", level=1)).to_have_text(f"Paso {n} de {len(all_steps)}")
        expect(page.locator(".step")).to_have_text(step)
        expect(page.get_by_role("link", name="Recetario")).to_be_hidden()
        assert fits(page)
        assert place_in_history(page) == recipe + 1
        if n == 3:
            assert [row.locator("b").inner_text() for row in named.all()] == ["arroz", "caldo de pollo"]
            expect(named.last).to_contain_text("4 tazas")
        page.get_by_role("link", name="Siguiente" if n < len(all_steps) else "Terminar").tap()

    expect(page.get_by_role("heading", level=1)).to_have_text("Arroz del faro")
    assert place_in_history(page) == recipe
    page.evaluate("history.back()")
    expect(page.get_by_role("heading", level=1)).to_have_text("Recetario")


def test_every_ingredient_is_one_tap_away_while_cooking(page):
    page.goto("/#/recetas/arroz-del-faro/0/1")
    perejil = page.locator("details li", has_text="perejil")
    expect(perejil).to_be_hidden()
    page.get_by_text("Todos los ingredientes").tap()
    expect(perejil).to_be_visible()


def test_the_step_survives_a_reload_and_the_phone_goes_back_to_the_recipe(page):
    page.goto("/#/recetas/arroz-del-faro")
    page.get_by_role("link", name="Cocinar paso a paso").tap()
    page.get_by_role("link", name="Siguiente").tap()
    expect(page.get_by_role("heading", level=1)).to_contain_text("Paso 2")
    page.get_by_role("link", name="Siguiente").tap()
    expect(page.get_by_role("heading", level=1)).to_contain_text("Paso 3")
    page.reload()
    expect(page.get_by_role("heading", level=1)).to_contain_text("Paso 3")
    page.go_back()
    expect(page.get_by_role("heading", level=1)).to_have_text("Arroz del faro")


def test_leaving_after_a_reload_adds_nothing_to_the_history(page):
    page.goto("/#/recetas")
    page.locator(".dishes li", has_text="Arroz del faro").locator("a").tap()
    page.get_by_role("link", name="Cocinar paso a paso").tap()
    page.get_by_role("link", name="Siguiente").tap()
    expect(page.get_by_role("heading", level=1)).to_contain_text("Paso 2")
    page.reload()
    page.locator(".cooking .back").tap()
    expect(page.locator(".card")).to_be_visible()
    page.evaluate("history.back()")
    expect(page.get_by_role("heading", level=1)).to_have_text("Recetario")


def test_a_second_tap_on_the_last_button_stays_on_the_recipe(page):
    page.goto("/#/recetas/arroz-del-faro")
    page.get_by_role("link", name="Cocinar paso a paso").tap()
    for n in range(2, 6):
        page.get_by_role("link", name="Siguiente").tap()
        expect(page.get_by_role("heading", level=1)).to_contain_text(f"Paso {n}")
    box = page.get_by_role("link", name="Terminar").bounding_box()
    middle = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.touchscreen.tap(*middle)
    expect(page.locator(".card")).to_be_visible()
    page.touchscreen.tap(*middle)
    page.wait_for_timeout(600)
    expect(page.get_by_role("heading", level=1)).to_have_text("Arroz del faro")
    page.locator("nav").get_by_role("link", name="Recetario").tap()
    expect(page.get_by_role("heading", level=1)).to_have_text("Recetario")


def test_a_step_that_does_not_exist_shows_the_recipe(page):
    page.goto("/#/recetas/arroz-del-faro/0/99")
    expect(page.get_by_role("heading", level=1)).to_have_text("Arroz del faro")
    expect(page.get_by_role("link", name="Recetario", exact=True)).to_be_visible()


def test_the_screen_stays_on_only_while_cooking(browser, site):
    context = browser.new_context(**browser.phone, reduced_motion="reduce", base_url=site)
    page = context.new_page()
    page.add_init_script(FAKE_SCREEN_LOCK)
    page.goto("/#/recetas/arroz-del-faro")
    expect(page.locator(".card")).to_be_visible()
    assert page.evaluate(HELD_LOCKS) == 0
    page.get_by_role("link", name="Cocinar paso a paso").tap()
    page.wait_for_function(f"{HELD_LOCKS} === 1")
    page.get_by_role("link", name="Siguiente").tap()
    expect(page.get_by_role("heading", level=1)).to_contain_text("Paso 2")
    assert page.evaluate(HELD_LOCKS) == 1

    # A phone releases the lock when another app comes to the front.
    page.evaluate("locks.at(-1).released = true; document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_function(f"{HELD_LOCKS} === 1")

    page.locator(".back").tap()
    expect(page.locator(".card")).to_be_visible()
    page.wait_for_function(f"{HELD_LOCKS} === 0")
    context.close()


@pytest.mark.parametrize(
    ("step", "ingredients", "expected"),
    [
        ("Dora el pollo", [("muslo de pollo", True), ("caldo de pollo", False)], ["muslo de pollo"]),
        ("Vierte el caldo", [("muslo de pollo", True), ("caldo de pollo", False)], ["caldo de pollo"]),
        ("Usa aceite de sésamo", [("aceite", False), ("aceite de sésamo", False)], ["aceite de sésamo"]),
        ("Exprime los limones y pela las nueces", [("limón", False), ("nuez", False)], ["limón", "nuez"]),
        ("Agrega la salsa", [("sal", False)], []),
        ("Agrega pimienta molida", [("carne molida de vacuno", True), ("pimienta", False)], ["pimienta"]),
    ],
)
def test_a_step_names_its_ingredients(page, step, ingredients, expected):
    found = page.evaluate(
        "async ([step, list]) => (await import('./matching.js')).mentioned(step, list)",
        [step, [{"name": name, "main": main} for name, main in ingredients]],
    )
    assert found == expected


def add_missing(page, dish):
    page.goto(f"/#/recetas/{dish}")
    page.get_by_role("button", name="a las compras").tap()
    expect(page.get_by_role("link", name="Ver la lista de compras")).to_be_visible()


def to_buy(page, name):
    return page.locator(".shopping li", has=page.get_by_text(name, exact=True))


def test_what_a_recipe_lacks_goes_to_the_shopping_list(page):
    pick(page, "carnes", "pechuga de pollo")
    pick(page, "granos", "arroz")
    add_missing(page, "arroz-del-faro")
    page.get_by_role("link", name="Ver la lista de compras").tap()
    expect(page.get_by_role("heading", level=1)).to_have_text("Compras")
    expect(to_buy(page, "caldo de pollo")).to_contain_text("4 tazas · Arroz del faro")
    names = page.locator(".shopping b").all_inner_texts()
    assert sorted(names) == ["ajo", "caldo de pollo", "cebolla", "limón", "zanahoria"]
    groups = page.locator(".group").all_inner_texts()
    assert len(groups) == len(set(groups)) > 1
    expect(page.get_by_role("link", name="Compras 5")).to_have_attribute("aria-current", "page")
    assert fits(page)


def test_what_is_bought_becomes_an_ingredient_you_have(page):
    add_missing(page, "arroz-del-faro")
    page.goto("/#/compras")
    left = int(page.locator("#to-buy").inner_text())
    arroz = to_buy(page, "arroz").locator(".buy")
    arroz.tap()
    expect(arroz).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#to-buy")).to_have_text(str(left - 1))
    page.reload()
    expect(arroz).to_have_attribute("aria-pressed", "true")

    page.goto("/#/recetas/arroz-del-faro")
    row = page.locator(".ingredients li", has=page.get_by_text("arroz", exact=True))
    expect(row).to_contain_text("Tienes")

    page.goto("/#/compras")
    arroz.tap()
    expect(arroz).to_have_attribute("aria-pressed", "false")
    expect(page.locator("#to-buy")).to_have_text(str(left))


def test_the_list_keeps_the_amount_of_each_dish_once(page):
    add_missing(page, "arroz-del-faro")
    page.goto("/#/compras")
    page.get_by_role("button", name="Quitar ajo de la lista").tap()
    add_missing(page, "arroz-del-faro")
    add_missing(page, "guiso-de-la-cabana")
    page.goto("/#/compras")
    expect(to_buy(page, "ajo").locator("small")).to_have_count(2)
    expect(to_buy(page, "ajo")).to_contain_text("3 dientes · Arroz del faro")


def test_a_dish_adds_its_amount_of_an_ingredient_already_on_the_list(page):
    pick(page, "verduras", "cebollín")
    pick(page, "salsas", "salsa de soya", "mirin")
    pick(page, "dulces", "azúcar")
    add_missing(page, "arroz-del-faro")
    add_missing(page, "brocheta-de-la-feria")
    page.goto("/#/compras")
    expect(to_buy(page, "muslo de pollo")).to_contain_text("Arroz del faro")
    expect(to_buy(page, "muslo de pollo")).to_contain_text("Brochetas de la feria")


def test_two_versions_of_a_dish_keep_their_own_amounts(page):
    add_missing(page, "arroz-del-faro")
    add_missing(page, "arroz-del-faro/2")
    page.goto("/#/compras")
    expect(to_buy(page, "caldo de pollo").locator("small")).to_have_text(
        ["4 tazas · Arroz del faro", "sin cantidad · Arroz del faro, variación 2"]
    )


def test_the_number_to_buy_follows_the_selection(page):
    add_missing(page, "arroz-del-faro")
    number = page.locator("#to-buy")
    left = int(number.inner_text())
    page.goto("/#/")
    pick(page, "verduras", "ajo")
    expect(number).to_have_text(str(left - 1))
    page.get_by_role("button", name="Vaciar").tap()
    expect(number).to_have_text(str(left))


def test_the_list_can_be_emptied(page):
    add_missing(page, "arroz-del-faro")
    page.goto("/#/compras")
    remove_bought = page.get_by_role("button", name="Quitar lo comprado")
    expect(remove_bought).to_be_hidden()
    page.get_by_role("button", name="Quitar limón de la lista").tap()
    expect(to_buy(page, "limón")).to_have_count(0)
    top = page.locator(".buy").first.bounding_box()
    page.locator(".buy").first.tap()
    expect(remove_bought).to_be_visible()
    assert page.locator(".buy").first.bounding_box() == top
    for item in page.locator('.buy[aria-pressed="false"]').all()[::-1]:
        item.tap()
    remove_bought.tap()
    expect(page.locator(".empty")).to_contain_text("No hay nada que comprar")
    expect(page.get_by_role("link", name="Compras", exact=True)).to_be_visible()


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
