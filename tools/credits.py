"""Writes CREDITOS.md from the private listing: every creator, without their videos."""

import re

from recetario.collection import load_collection
from recetario.paths import ROOT

INTRO = """# Créditos

Este recetario existe gracias a las personas que enseñan a cocinar en TikTok.
Estas son las {count} cuentas de la colección que lo originó. Gracias a cada una.

La app privada reescribe los pasos con palabras propias y enlaza cada receta con su video.
Este repositorio no contiene sus videos, sus imágenes ni sus textos.

"""


def main() -> None:
    creators = {v.creator: (v.creator_name, v.creator_url) for v in load_collection()}
    lines = [
        f"- {re.sub(r'([][*_<>`|])', r'\\\1', name).strip()}, [@{handle}]({url})"
        for handle, (name, url) in sorted(creators.items(), key=lambda c: c[0].lower())
    ]
    (ROOT / "CREDITOS.md").write_text(
        INTRO.format(count=len(lines)) + "\n".join(lines) + "\n", encoding="utf-8"
    )
    print(f"{len(lines)} creators")


if __name__ == "__main__":
    main()
