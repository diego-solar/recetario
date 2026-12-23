# Recetario

Recetario turns a personal collection of 156 cooking videos into a cookbook in Chilean Spanish, made to be used from a phone in the kitchen.

You tap the ingredients you have, and the app says which dishes you can cook, what is missing and what can be swapped. Several videos of the same dish become one dish with optional variations, and each version links to the video that teaches it.

Try the [demo](https://recetario-demo.diego-solarf.workers.dev) on a phone. All its recipes are invented.

This repository holds the code and the demo. The real recipes, the captions, the subtitles and the videos are private and are not here. [CREDITOS.md](CREDITOS.md) thanks the 100 creators of the collection.

## How it works

1. `recetario.download` fetches the videos of one private listing, one at a time and with pauses.
2. `recetario.extract` sends each video, its caption and its subtitles to Gemini and asks for zero, one or several recipes. Pydantic checks the answer before anything is stored. An invalid answer goes back to the model with the errors, and after three attempts the video is recorded as failed with the reason.
3. `recetario.ingredients` maps every spelling to one entry of [a hand-written catalog](data/ingredientes.toml). "Palta", "aguacate" and "avocado" are one ingredient with one food type.
4. `recetario.dishes` groups the recipes of the same dish. The most complete one is the base and the others are its variations. A private file fixes the dish of the recipes that the model named differently.
5. `recetario.build` writes a static site: the files in `web/` and one `data.json`.

The app is plain JavaScript, HTML and CSS, without a build step. It scores each dish by the main ingredients you have, gives partial credit for [known substitutes](data/sustitutos.toml), and never counts water, salt or oil as missing.

A quantity that the video does not state is stored as unknown and shown as "sin cantidad". The schema rejects a quantity that the model marks as only seen on camera.

## Evaluation

An AI (Claude) wrote the labels, not a person. It looked at frames of each video and read the caption and the subtitles, without the audio, so what is only spoken in a video without subtitles can be missing from the labels.

The 30 labeled videos include some without a caption, vlogs without a recipe, videos with several recipes, and text in English, Spanish and Japanese. The first 22 guided the prompt, so their scores are optimistic. The other 8 were drawn at random once the prompt was final and labeled before reading what the model had extracted.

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

All 156 videos have an outcome: 153 with recipes, 3 without and none failed. They gave 180 recipes of 152 dishes.

"Invented" counts a quantity where the label has none. "Wrong" counts a quantity that differs from the stated one. The model is `gemini-3.5-flash-lite`, on the free tier.

The labels quote private content, so they are not in this repository. `python -m recetario.evaluate` prints the table for anyone with their own collection.

## Run it

You need Python 3.13.

```
pip install -e .[dev]
playwright install chromium
python -m recetario.build demo
python tools/serve.py dist/demo 8000
pytest
```

The tests cover the schema, the catalog, the grouping and the evaluator, and they use the app in a browser with the size of a phone.

To process your own collection, install `.[pipeline]`, put the listing in `private/collection.json` and a Gemini key in `.env`, then run `recetario.download`, `recetario.extract` and `recetario.build private`. Downloading may go against the terms of the platform, so read them first.

### Publish it

`npx wrangler deploy -c wrangler.demo.jsonc` publishes the demo on Cloudflare.

The private site sits behind Cloudflare Access, which asks for the login. `worker/private.js` checks the token of Access again on every request and answers 403 without a valid one. Its Wrangler configuration is not in the repository. It needs `run_worker_first`, or Cloudflare serves the files before the check. Publish it first with the demo, run `python tools/check_refusal.py <url>`, and upload real recipes only if nothing gets through.

`tools/scan_history.py` looks for keys and private text in every commit.

## Design and credits

The inventory and the cookbook of *The Legend of Zelda: Breath of the Wild* inspired the layout. Nintendo has no connection with this project, and the repository contains none of its images, fonts, sounds or texts. The icons are original drawings in [web/icons.js](web/icons.js).

The [Alegreya](https://github.com/huertatipografica/Alegreya) and [Alegreya Sans](https://github.com/huertatipografica/Alegreya-Sans) typefaces are by Juan Pablo del Peral for Huerta Tipográfica, under the [SIL Open Font License](web/fonts/OFL.txt).

The code is under the [MIT license](LICENSE).
