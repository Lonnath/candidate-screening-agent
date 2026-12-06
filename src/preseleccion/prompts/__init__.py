from functools import cache
from pathlib import Path

_DIR = Path(__file__).parent


@cache
def cargar_prompt(nombre: str) -> str:
    return (_DIR / f"{nombre}.md").read_text(encoding="utf-8")
