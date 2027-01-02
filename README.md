<div align="center">

<img src="web/icon.svg" alt="" width="88">

# Recetario

A phone cookbook in Chilean Spanish, extracted from 156 cooking videos with a multimodal LLM.

[![CI](https://github.com/diego-solar/recetario/actions/workflows/ci.yml/badge.svg)](https://github.com/diego-solar/recetario/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)
[![Python 3.13](https://img.shields.io/badge/python-3.13-3776ab.svg)](pyproject.toml)

**[Open the live demo](https://recetario-demo.diego-solarf.workers.dev)** ·
[Design decisions](docs/decisions.md) ·
[Evaluation](#evaluation) ·
[Run it](#run-it)

<img src="docs/media/demo.gif" alt="Tour of the app: ingredients are picked, dropped into a pot, and matched to two dishes. One dish opens with its steps and its other versions." width="320">

</div>

Saved cooking videos are hard to cook from. You cannot search them by what is in the fridge, and five videos of the same dish stay five videos.

Recetario reads each video once and stores its recipes as structured data. You tap the ingredients you have, and the app says which dishes you can cook, what is missing, and what can be swapped. Several videos of the same dish become one dish with variations, and each version links to the video that teaches it. Cook mode shows one step at a time, with its ingredients and with the screen kept on. What is missing can go to a shopping list, grouped by food type.

## Screens

<table>
<tr>
<td width="25%"><img src="docs/media/ingredients.png" alt="Grid of vegetables with garlic, onion and spring onion selected"></td>
<td width="25%"><img src="docs/media/suggestions.png" alt="One dish to cook now and one with missing ingredients"></td>
<td width="25%"><img src="docs/media/dishes.png" alt="List of dishes with the icons of their ingredients"></td>
<td width="25%"><img src="docs/media/recipe.png" alt="Recipe card with a base version and two variations"></td>
</tr>
<tr>
<td><b>Pick.</b> Ingredients are grouped by food type. The selection survives a reload.</td>
<td><b>Match.</b> "Falta" lists what is missing. "Cambio" names the substitute you already have.</td>
<td><b>Browse.</b> The list has search and filters by type of dish.</td>
<td><b>Cook.</b> A quantity that the video does not state is shown as "sin cantidad".</td>
</tr>
<tr>
<td><img src="docs/media/cook.png" alt="Second step of a recipe in large text, with the three ingredients it names"></td>
<td><img src="docs/media/shopping.png" alt="Shopping list with three ingredients under their food types"></td>
<td colspan="2"></td>
</tr>
<tr>
<td><b>Follow.</b> Cook mode shows one step at a time and keeps the screen on.</td>
<td><b>Shop.</b> A tick adds the ingredient to the ones you have.</td>
<td colspan="2"></td>
</tr>
</table>

Every recipe in the demo and in these images is invented. The real recipes, the captions, the subtitles, and the videos are private and are not in this repository. [CREDITOS.md](CREDITOS.md) thanks the 100 creators of the collection.

## How it works

```mermaid
flowchart TB
    V[Video, caption, and subtitles] --> G[Gemini extracts the recipes]
    G --> P[Pydantic validates the answer]
    P -- invalid, retry with the errors --> G
    P -- valid --> N[Catalog and grouping<br>one name per ingredient, one entry per dish]
    N --> A[Static phone app and data.json]
    A --> C1[Public demo<br>invented recipes]
    A --> C2[Private site<br>behind a login]
```

1. `recetario.download` fetches the videos of one listing, one at a time and with pauses.
2. `recetario.extract` sends each video, its caption, and its subtitles to Gemini and asks for zero, one, or several recipes. An invalid answer goes back to the model with the errors. After three attempts, the video is recorded as failed with the reason.
3. `recetario.notes` asks Gemini once per video for what the recipe leaves out: reasons, techniques, mistakes, substitutions, storage, and brands. A paid mention of a brand is shown as "publicidad". `recetario.review` then lists the recipes and notes that a person should read before publishing.
4. `recetario.ingredients` maps every spelling to one entry of [a hand-written catalog](data/ingredientes.toml). "Palta", "aguacate", and "avocado" are one ingredient with one food type.
5. `recetario.dishes` groups the recipes of the same dish. The most complete one is the base, and the others are its variations.
6. `recetario.build` writes a static site: the files in `web/` and one `data.json`.

In the browser, [`web/matching.js`](web/matching.js) scores each dish by the main ingredients you have. It gives partial credit for [known substitutes](data/sustitutos.toml) and never counts water, salt, or oil as missing.

## Stack

| Part | Tool | Why |
| --- | --- | --- |
| Extraction | Gemini `gemini-3.5-flash-lite` | It reads image, audio, and on-screen text in one request, and the free tier covers the collection |
| Validation | Pydantic 2 | One schema is both the JSON schema sent to the model and the check on its answer |
| Download | yt-dlp | It reads a whole collection without a login |
| Data | TOML and one JSON file | 180 recipes take 381 KB without the notes, so there is no database to run |
| App | Plain JavaScript, HTML, and CSS | Six screens need no framework and no build step |
| Hosting | Cloudflare Workers and Access | Static files and a login for one user, both on the free plan |
| Tests | pytest and Playwright | The app and the login check run in a real Chromium |
| CI | GitHub Actions and Ruff | Every push also scans the whole git history for private content |

## Decisions

[docs/decisions.md](docs/decisions.md) has the alternatives and the evidence for each one. These four shaped the project most:

- **An unknown quantity stays unknown.** The schema rejects a quantity that the model only saw on camera. A recipe with a gap is usable, and one with an invented number is not.
- **The prompt changed only against labeled videos.** Going from medium to high image resolution took the wrong quantities on the 11 check videos from 4 to 0.
- **Every request to the private site is checked twice.** Cloudflare Access asks for the login, and the Worker verifies the token again. Real recipes went up only after 27 anonymous requests were refused.
- **The public demo has its own invented recipes.** They go through the same code as the real ones, so you can try the app without seeing any creator's content.

## Evaluation

An AI (Claude) wrote the labels, not a person. It looked at frames of each video and read the caption and the subtitles, without the audio, so what is only spoken in a video without subtitles can be missing from the labels.

The 30 labeled videos include some without a caption, vlogs without a recipe, videos with several recipes, and text in English, Spanish, and Japanese. The first 22 guided the prompt, so their scores are optimistic. The other 8 were drawn at random once the prompt was final and labeled before reading what the model had extracted.

| Measure | Tuning (11) | Checked while tuning (11) | Blind (8) |
| --- | --- | --- | --- |
| Outcome correct | 11/11 (100%) | 11/11 (100%) | 8/8 (100%) |
| Number of recipes correct | 11/11 (100%) | 11/11 (100%) | 8/8 (100%) |
| Ingredient recall | 130/136 (96%) | 114/123 (93%) | 91/93 (98%) |
| Ingredient precision | 130/143 (91%) | 114/122 (93%) | 91/95 (96%) |
| Stated quantities captured | 35/41 (85%) | 28/31 (90%) | 62/67 (93%) |
| Wrong quantities | 0 | 0 | 0 |
| Invented quantities | 0 | 2 | 1 |

The blind set is small and easier than the rest: 6 of its 8 videos write out their quantities. Read its scores next to the other two, not alone.

"Invented" counts a quantity where the label has none. "Wrong" counts a quantity that differs from the stated one.

All 156 videos have an outcome: 153 with recipes, 3 without, and none failed. They gave 180 recipes of 152 dishes. The labels quote private content, so they are not in this repository. `python -m recetario.evaluate` prints the table for anyone with their own collection.

## Run it

You need Python 3.13. These commands install the project, build the demo, and serve it at `http://127.0.0.1:8000`:

```
pip install -e .[dev]
playwright install chromium
python -m recetario.build demo
python tools/serve.py dist/demo 8000
```

`pytest` runs the tests. They cover the schema, the catalog, the grouping, the evaluator, the login check of the private site, and the app in a browser with the size of a phone.

To process your own collection, install `.[pipeline]`, put the listing in `private/collection.json` and a Gemini key in `.env`, then run `recetario.download`, `recetario.extract`, `recetario.notes`, and `recetario.build private` with `python -m`. `recetario.notes` skips a video that it already has, unless its prompt, caption, subtitles, or recipes changed. Before the build, run `recetario.review` and read what it lists. It uses no model and changes no file. Downloading may go against the terms of the platform, so read them first.

[docs/publishing.md](docs/publishing.md) explains how to publish both sites and how to record the images of this page again.

[CONTRIBUTING.md](CONTRIBUTING.md) explains what a pull request needs.

## Limits

- The labels come from an AI. A person has not audited them.
- The catalog, the substitutes, and the merged dishes are maintained by hand. The build stops at an ingredient that the catalog does not have.
- The app needs a connection. It does not work offline yet.

## How it was built

Diego Solar set the goal, the limits, and the product decisions. Claude Code wrote the code and chose the stack within those limits. The work ran against a written list of finish conditions, such as "a test proves that an invalid response is rejected" and "an anonymous request to the private app is refused".

## Design and credits

The inventory and the cookbook of *The Legend of Zelda: Breath of the Wild* inspired the layout. Nintendo has no connection with this project, and the repository contains none of its images, fonts, sounds, or texts. The icons are original drawings in [web/icons.js](web/icons.js).

The [Alegreya](https://github.com/huertatipografica/Alegreya) and [Alegreya Sans](https://github.com/huertatipografica/Alegreya-Sans) typefaces are by Juan Pablo del Peral for Huerta Tipográfica, under the [SIL Open Font License](web/fonts/OFL.txt).

The code is under the [MIT license](LICENSE).
