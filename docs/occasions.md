# Count the occasions that the videos state

This test decides whether the app should have categories such as "fiestas" or "asado". It counts how many videos say that their dish suits an occasion. It changes nothing in the app or in the extractions.

## Before you start

You need the private folder with the collection, the subtitles, the extractions, and `platos.toml`. You also need the Gemini key in `.env` and the `pipeline` extra.

The test sends captions and subtitles to Gemini, one request per video. It sends no video.

## Run the test

1. Run `python -m recetario.occasions`.
2. If the verdict says that videos have no answer, run the command again.
3. If the verdict asks for a review, open `private/occasions/review.toml`. Read each `cita` and write `correcta = "si"` or `correcta = "no"`.
4. Run the command again to get the final verdict. It sends no new requests.

`private/occasions/report.md` has only numbers. `review.toml` and `answers/` quote the videos, so keep them private.

## Pass marks

The occasions and the marks are in [`data/ocasiones.toml`](../data/ocasiones.toml). They were committed before the code that scores them.

| Mark | Value |
| --- | --- |
| Occasions with enough dishes | 3 or more |
| Dishes for each of those occasions | 5 or more |
| Labels that you accept in the review | 90% or more |

Several videos of one dish count once. A video with several recipes also counts once. A label counts only if its quote is in the caption or the subtitles.

## Limits

- The test misses an occasion that is only spoken in a video without subtitles, or only shown on the screen. The report counts the videos without subtitles. If there are many, a failure is weak evidence.
- The review finds wrong labels. It does not find occasions that Gemini missed.
