"""Reads and updates backend/.env without disturbing what is already in it."""

from pathlib import Path


def read_env(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    pairs = (line.split("=", 1) for line in path.read_text().splitlines() if _is_setting(line))
    return {name.strip(): value.strip() for name, value in pairs}


def write_env(path: Path, example: Path, values: dict[str, str]) -> None:
    """Sets the given values. A new file starts as a copy of the example."""
    lines = (path if path.exists() else example).read_text().splitlines()
    remaining = dict(values)
    for index, line in enumerate(lines):
        name = line.split("=", 1)[0].strip() if _is_setting(line) else None
        if name in remaining:
            lines[index] = f"{name}={remaining.pop(name)}"
    lines += [f"{name}={value}" for name, value in remaining.items()]

    # Restrict access before the secret is written, not after.
    path.touch(mode=0o600)
    path.chmod(0o600)
    path.write_text("\n".join(lines) + "\n")


def _is_setting(line: str) -> bool:
    return "=" in line and not line.lstrip().startswith("#")
