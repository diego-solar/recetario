"""Asks Gemini one question per item and keeps each answer in its own file, for the tests on the collection."""

from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel

from .extract import DailyQuotaReached

Ask = Callable[[str], str]


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def answer_pending(pending: dict[Path, Callable[[Ask], BaseModel]], connect: Callable[[], Ask]) -> None:
    """Writes the answer of each pending file. One that fails has no file, so the next run asks it again."""
    if not pending:
        return
    ask = connect()
    for n, (path, question) in enumerate(pending.items(), 1):
        try:
            answer = question(ask)
        except DailyQuotaReached:
            print("daily quota reached, run again tomorrow", flush=True)
            return
        except Exception as error:  # noqa: BLE001 - one bad answer must not stop the others
            print(f"{n}/{len(pending)} FAILED {type(error).__name__}: {error}", flush=True)
            continue
        write(path, answer.model_dump_json(indent=1))
        print(f"{n}/{len(pending)} ok", flush=True)
