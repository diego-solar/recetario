"""Lists the stored recipes and notes that a person should read before they are published.

It compares stored text with rules. It asks no model and changes no file. A flag is a reason to look, not an
error, and a note without a flag can still be wrong: a joke that the model took as advice follows every rule.
"""

import argparse
import re
import sys
import unicodedata
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

from .collection import Video, load_collection
from .extract import load_records, read_subtitles
from .notes import load_notes
from .schema import Note, NoteKind, Notes, NotesRecord, Recipe, Standing, VideoRecord

SHARED_AMOUNT = "one amount is given to several ingredients"
MISMATCH = "the note reports a mismatch, so the recipe may be wrong"
ADDED_WARNING = "the note warns against something and its quote does not"
HEALTH = "the note talks about health or nutrition"
SPONSORED = "the note names a product that the video advertises"
REASONS = (SHARED_AMOUNT, MISMATCH, ADDED_WARNING, HEALTH, SPONSORED)

# These run on the output of `plain`, so they have no accents and no punctuation.
REPORTS_MISMATCH = re.compile(
    r"\bcontradic|\bno coinciden?\b|\b(la|el) (descripcion|video) y (la|el) (descripcion|video)\b"
    r"|\b(la|en la) descripcion\b|\b(la|en la) receta (dice|indica|pide|usa)\b|\blista de ingredientes\b"
)
WARNS = re.compile(r"\bno (hay que|se debe|conviene|debes|uses|usar)\b|\bevit\w+|\bnunca\b")
NEGATES = re.compile(
    r"\b(no|not|nor|never|nunca|ni|sin|without|avoid|evit\w+|tampoco|cannot|\w+n t|dont|cuidado|careful\w*|burn\w*|quem\w*)\b"
    r"|ない|なく|ません|ずに|控え"
)
ABOUT_HEALTH = re.compile(
    r"\b(san[ao]s?|saludables?|salud|nutri\w+|calorias?|proteinas?|vitaminas?|digest\w+|colesterol|cafeina"
    r"|dieta|adelgaza\w*|engorda\w*|antioxidantes?)\b"
)


@dataclass(frozen=True)
class Flag:
    """One thing to read, next to the words of the video that it comes from."""

    video_id: str
    reason: str
    text: str
    quote: str


def plain(text: str) -> str:
    """Lowercase words without the accents of Latin letters. Japanese marks stay, because they change the word."""
    text = re.sub(r"([a-z])[\u0300-\u036f]+", r"\1", unicodedata.normalize("NFKD", text.lower()))
    return re.sub(r"\W+", " ", unicodedata.normalize("NFC", text)).strip()


def shared_amounts(video_id: str, recipe: Recipe, source: str) -> Iterator[Flag]:
    """One spoon of cumin and coriander is not a spoon of each. An amount that the source repeats is not shared."""
    by_words = defaultdict(list)
    for i in recipe.ingredients:
        if i.quantity is not None:
            by_words[plain(i.original_text)].append(i)
    for words, ingredients in by_words.items():
        names = {i.name for i in ingredients}
        if len(names) > 1 and source.count(words) < len(ingredients):
            amounts = ", ".join(f"{i.name} {i.quantity:g} {i.unit or ''}".strip() for i in ingredients)
            yield Flag(video_id, SHARED_AMOUNT, f"{recipe.title}: {amounts}", ingredients[0].original_text)


def advertised_words(answer: Notes) -> set[str]:
    ads = [b for b in answer.brands if b.standing is Standing.PUBLICIDAD]
    return {word for b in ads for word in plain(f"{b.name} {b.product}").split() if len(word) > 3}


def reasons_to_read(note: Note, advertised: set[str]) -> Iterator[str]:
    text = plain(note.text)
    if REPORTS_MISMATCH.search(text):
        yield MISMATCH
    if (note.kind is NoteKind.ERROR or WARNS.search(text)) and not NEGATES.search(plain(note.quote)):
        yield ADDED_WARNING
    if ABOUT_HEALTH.search(text):
        yield HEALTH
    if advertised & set(text.split()):
        yield SPONSORED


def review(
    videos: list[Video],
    records: dict[str, VideoRecord],
    notes: dict[str, NotesRecord],
    subtitles: dict[str, str],
) -> list[Flag]:
    flags = []
    for video in videos:
        record = records.get(video.id)
        if record and record.extraction:
            source = plain(f"{video.caption} {subtitles.get(video.id, '')}")
            for recipe in record.extraction.recipes:
                flags += shared_amounts(video.id, recipe, source)
        if stored := notes.get(video.id):
            advertised = advertised_words(stored.answer)
            for note in stored.answer.notes:
                if not note.in_recipe:  # the site does not show the others
                    flags += [
                        Flag(video.id, reason, note.text, note.quote)
                        for reason in reasons_to_read(note, advertised)
                    ]
    return flags


def report(flags: list[Flag]) -> str:
    lines = []
    for reason in REASONS:
        if found := [f for f in flags if f.reason == reason]:
            lines.append(f"{reason}: {len(found)}")
            for flag in found:
                lines += [f"  {flag.video_id}  {flag.text}", f"    source: {flag.quote}"]
            lines.append("")
    return "\n".join([*lines, f"flags: {len(flags)}, videos: {len({f.video_id for f in flags})}"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ids", nargs="*", help="only these videos, for example the ones of the last run")
    args = parser.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")  # a Windows console cannot print Japanese in its own encoding
    videos = load_collection()
    if args.ids:
        videos = [v for v in videos if v.id in args.ids]
    subtitles = {v.id: read_subtitles(v.id) for v in videos}
    print(report(review(videos, load_records(), load_notes(), subtitles)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
