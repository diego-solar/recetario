# Design decisions

Each entry gives the choice, what it replaced, and the evidence. The [README](../README.md) describes the result.

## Extraction

### One multimodal request per video

The usual pipeline transcribes the audio, reads the on-screen text, and then asks a text model for the recipe. Recetario sends the video, the caption, and the subtitles to Gemini in one request instead.

The text alone is not enough. Of the 156 captions, 31 have fewer than 80 characters. The automatic subtitles contain errors such as "chitake" for "shiitake". Local transcription was not practical either, because the desktop that ran the project has a 2-core CPU and no CUDA.

### The small model

`gemini-3.5-flash-lite` processed the collection. `gemini-4-hydrogen` also gave good answers, but its free tier allowed about 20 requests a day, so 156 videos would have taken 8 days.

### A schema that refuses guesses

The Pydantic model in [`schema.py`](../src/recetario/schema.py) is sent to Gemini as a JSON schema, and it validates the answer. Three of its rules carry most of the weight:

- A quantity needs a stated source. If the model marks the ingredient as only seen on camera, or gives no original words, the quantity is rejected.
- Every video has exactly one outcome: `recipes`, `no_recipe`, or `failed`. The last two need a reason.
- A unit may appear without a number. An earlier version rejected that, and 7 valid videos failed because of phrases like "una pizca de sal".

### Prompt changes measured on labeled videos

The labels cover 11 videos for tuning and 11 to check each change. Each cell shows tuning / check, as measured at that iteration. The final scores are in the [evaluation](../README.md#evaluation).

| Version | Recall | Precision | Wrong quantities | Invented quantities |
| --- | --- | --- | --- | --- |
| First prompt | 82% / 91% | 81% / 90% | 2 / 6 | 7 / 6 |
| Second prompt, medium resolution | 93% / 94% | not recorded | 0 / 4 | 1 / 2 |
| Second prompt, high resolution | 96% / 91% | 91% / 92% | 0 / 0 | 0 / 2 |

The second prompt includes the ingredient names of the catalog. Between the first two rows, the scorer was also fixed, because it counted a renamed ingredient as an invention. Part of that improvement is therefore the scorer and not the prompt.

High resolution won although its recall on the check videos was 3 points lower. At medium resolution the model misread quantities on the screen, and a wrong quantity ruins a dish.

### Notes in a second pass, with a stronger model

The recipes left out useful things that the videos say, such as reasons, techniques, substitutions, and brands. Asking for them in the extraction would have meant extracting every recipe again, and the recipes were already reviewed. [`notes.py`](../src/recetario/notes.py) therefore asks a separate question and stores the answer in its own file. The recipes never change.

`gemini-helium` was picked in a blind comparison on 7 videos. Claude graded the answers without knowing which model wrote them.

| Model | Useful ideas found, of 51 |
| --- | --- |
| `gemini-helium` | 50 |
| Claude Opus | 44 |
| `gemini-4-hydrogen` | 43 |
| Claude Sonnet | 39 |
| `gemini-3.5-flash-lite` | 23 |

The comparison has two limits. The sample is small. The Claude models received frames, the caption, and the subtitles, because they do not take video or audio.

Each note keeps the exact words of its source, so that it can be checked. Those words are the creator's, so the build leaves them out of the site.

### Rules point at doubtful notes, and a person decides

A note can quote its source correctly and still be wrong. [`review.py`](../src/recetario/review.py) lists the recipes and notes that match one of five rules, next to the words of the video:

- One amount is given to several ingredients.
- A note reports that the recipe, the video, and the caption do not agree.
- A note warns against something, and its quote does not.
- A note talks about health or nutrition.
- A note names a product that the video advertises.

Nothing is rejected or sent back to the model. Most flags are correct notes, and another request could repeat the mistake. An error in a recipe has to be fixed in the recipe.

The rules were written after reading the notes of 101 videos, so how well they work on new ones is not known. They cannot recognize a joke that the model took as advice. Someone still has to read the notes before they are published.

## Data

### Files, not a database

The private collection compiles to one `data.json` of 381 KB with 180 recipes, without the notes. The phone loads it once and matches in memory. A database would add a server and a query layer for data that changes only when the pipeline runs.

### A hand-written ingredient catalog

[`ingredientes.toml`](../data/ingredientes.toml) has more than 340 ingredients in 11 food types, with more than 950 other spellings. The build stops if a recipe uses a name that the catalog does not have. The error is deliberate: an unknown ingredient would never match anything, and nobody would notice.

### Dishes merged by hand

The first version merged recipes by the dish name that the model gave, plus a list of aliases. Two different meatball dishes came back with the same name, so no alias could separate them. A private file now assigns those recipes to their dishes one by one. Of the 152 dishes, 20 have variations.

### Celsius decided at build time

One video said "450 grados" without a scale and meant Fahrenheit. The build writes every temperature in Celsius and reads any number from 260 up without a scale as Fahrenheit, because home ovens do not reach 260 °C.

## App

### No framework and no build step

The app is one HTML file, one stylesheet, and three JavaScript modules. [`matching.js`](../web/matching.js) has only pure functions and never touches the page. Deploying means copying a folder.

### The layout came from three mockups

![Three phone layouts side by side: a grid with a recipe card, rows with a dish list, and shelves with a cooking pot](media/layouts.png)

Each pair of screens is one layout. The first shows 20 ingredients per screen, the second 10, and the third 16. The app uses the grid and the recipe card of the first, the dish list of the second, and the cooking pot of the third as an animation. The animation is skipped when the phone asks for reduced motion.

### Every icon keeps its name

A cook with wet hands should not have to tap to tell a shallot from an onion, so each slot shows the name under the drawing.

### Cook mode finds the ingredients of a step by their names

The extraction does not say which ingredients each step uses. Asking for it would mean sending every video again. [`matching.js`](../web/matching.js) compares the words of the step with the names in the recipe instead, so "el caldo" finds "caldo de pollo".

This misses a step such as "mezcla todo", and it can pick the wrong one of two similar names. The screen therefore says "nombrados en este paso", and the full list is always one tap away.

### Buying an ingredient means having it

A tick in the shopping list adds the ingredient to the ones you have, so the suggestions and the recipes know about it at once. The list stores no "bought" mark of its own that could disagree with the selection. The cost is that emptying the selection turns what you bought back into something to buy, until you remove it from the list.

Amounts are shown for each version of a dish and never added up. "3 dientes" and "sin cantidad" have no honest sum.

## Privacy and security

### Two sites from one build

The creators' captions, images, and videos are theirs, so they stay private. The app rewrites the steps in its own words and links each recipe to its source. The public demo has 20 invented recipes that go through the same schema, catalog, and grouping as the real ones.

### The Worker does not trust the login page

Cloudflare Access asks for the login. If someone disabled it by mistake, the files would be open. [`worker/private.js`](../worker/private.js) therefore verifies the signature, the issuer, the audience, and the expiry of the Access token on every request, and answers 403 without a valid one. The tests run it in Chromium with forged, expired, and unsigned tokens.

The site first went up with the demo data. [`check_refusal.py`](../tools/check_refusal.py) sent it 27 requests without a login, some with forged tokens, and all were refused. Only then did the real recipes go up, and the same 27 requests were refused again.

### The history is scanned, not only the last commit

A file removed in a later commit is still public in git. [`scan_history.py`](../tools/scan_history.py) reads every version of every file, and CI runs it on every push. On the author's machine it also searches for fragments of the real captions, subtitles, recipes, and notes.
