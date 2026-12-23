"""Prints stored extractions compactly. Usage: show.py FOLDER ID..."""

import sys
from pathlib import Path

from recetario.extract import load_records

records = load_records(Path(sys.argv[1]))
for video_id in sys.argv[2:] or records:
    r = records.get(video_id)
    if not r or not r.extraction:
        print(video_id, r and r.outcome, r and r.failure)
        continue
    print(f"## {video_id} {r.outcome} {r.extraction.language} {r.extraction.no_recipe_reason or ''}")
    for x in r.extraction.recipes:
        print(f" # {x.title} | {x.dish} | {x.kind} | porciones {x.servings} | min {x.minutes}")
        for i in x.ingredients:
            q = (
                ""
                if i.quantity is None
                else f"{i.quantity:g}{f'-{i.quantity_max:g}' if i.quantity_max else ''} {i.unit or ''}"
            )
            print(
                f"   {'*' if i.main else '-'} {i.name} [{q}] {i.source} <{i.original_text}>{' opc' if i.optional else ''}"
            )
        if "-s" in sys.argv:
            print("   " + " / ".join(x.steps))
