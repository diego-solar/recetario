# Contribute to Recetario

Diego Solar reviews every pull request and decides what is merged. For anything larger than a fix, open an issue first.

## What belongs in this repository

The code is public, and it builds two sites. The demo uses invented recipes. A private site uses a real collection, which is not in this repository. A change belongs here if someone without that collection can use it and check it.

- **Show an app change in the demo.** If the recipes in [`demo/recetas.toml`](demo/recetas.toml) do not reach your change, add an invented recipe that does.
- **Test a pipeline change with invented data.** The tests need no Gemini key and no `private/` folder.
- **Explain the change without a private collection.** "Octopus is a common ingredient that the catalog does not have" is a reason that a reviewer can check. "My recipes need it" is not.
- **Keep experiments on your own collection out.** A result that nobody else can reproduce does not belong in `main`.

Never commit videos, captions, subtitles, recipes taken from a video, or keys. Git keeps a file after you delete it, and a pushed branch is public even without a pull request.

## Add an ingredient

1. Add the name and its other spellings to [`data/ingredientes.toml`](data/ingredientes.toml), under its food type.
2. Add an icon for the same name to [`data/iconos.txt`](data/iconos.txt). You can reuse a shape with other colors.

The names are in Chilean Spanish. The tests fail if an ingredient has no icon or if a spelling belongs to two ingredients.

## Check your change

Install the project as the [README](README.md#run-it) explains. Then run the same checks as CI:

```
ruff check .
ruff format --check .
python tools/scan_history.py
pytest
```

Without a `private/` folder, `scan_history.py` finds only keys and forbidden files. It cannot recognize text copied from a video, so check that yourself.
