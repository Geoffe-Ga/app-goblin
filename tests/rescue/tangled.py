"""Writes small apps with code that's hard to follow."""

from pathlib import Path


def tangle(ways: int, name: str = "go") -> str:
    """Write a Python function with this many ways through it."""
    return f"def {name}(a):\n" + "    if a: pass\n" * (ways - 1)


def write(folder: Path, **files: str) -> None:
    """Write files into an app. In a name, __ stands for a / and _py for .py."""
    for name, text in files.items():
        path = folder / name.replace("__", "/").replace("_", ".")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
