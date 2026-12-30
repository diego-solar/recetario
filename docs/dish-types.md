# Test whether the videos can say what type of dish each one is

This test asks whether Gemini can tag the dishes well enough to group them, and whether it needs the content of the video or only the name of the dish. You judge its tags without knowing where each one comes from. It changes nothing in the app or in the extractions.

## Before you start

You need the private folder with the collection, the subtitles, the extractions, and `platos.toml`. You also need the Gemini key in `.env` and the `pipeline` extra.

The test sends dish names, extracted recipes, captions, and subtitles to Gemini. It sends no video.

Read the types in [`data/tipos.toml`](../data/tipos.toml). Change them now if the list is wrong for you. After you judge the first card, the command refuses to deal new ones.

## Run the test

1. Run `python -m recetario.dish_types`. It makes two requests per dish.
2. If some dishes have no answer, run the command again.
3. Run `python -m recetario.dish_types --judge`. Answer up to 60 cards with `s` or `n`. Type `q` to stop, and run the same command to continue.

Do not open `private/dish_types/answers/` before you finish. It shows which pass gave each tag.

`private/dish_types/report.md` has only numbers and the names of the types. `cards.json` and `answers/` are private.

## Read the verdict

| Verdict | Meaning |
| --- | --- |
| VIDEO | The tags work, and the content of the video improves them |
| NAME | The tags work from the name alone, and the video does not improve them enough |
| FAIL | Too few dishes get a tag, or you rejected too many tags |
| INCONCLUSIVE | You accepted too many false cards, or one pass works but its advantage is not proven |

## How the cards and the marks work

The cards mix three kinds of tags: those that both passes gave, those that only one gave, and false ones that neither gave. The marks are in `data/tipos.toml` and were committed before the code that scores them.

| Mark | Value |
| --- | --- |
| Tags of a pass that you accept | 80% or more |
| Dishes with at least one tag | 80% or more |
| False cards that you accept | 30% or fewer |
| Net tags that the video fixes | at least one for every 10 dishes, with p < 0.05 |

## Limits

- The name of each dish came from its video, and some names were corrected by hand. A NAME verdict means that nothing more than the name is needed. It does not mean that the video was never needed.
- The video pass reads what was extracted from the video. It does not watch the video again.
- The cards measure whether the tags are right. They only estimate roughly, through the false cards, how many tags are missing.
- One person judges, so the result is about what that person expects to find.
