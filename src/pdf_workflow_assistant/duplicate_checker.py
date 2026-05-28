from __future__ import annotations

import hashlib
from collections import Counter
from pathlib import Path


def duplicate_names(paths: list[Path]) -> set[str]:
    """Return filenames that appear more than once, ignoring case."""
    counts = Counter(path.name.lower() for path in paths)
    return {name for name, count in counts.items() if count > 1}


def hash_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Calculate a SHA-256 hash without loading the whole file into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def duplicate_hashes(hashes: list[str | None]) -> set[str]:
    """Return content hashes that appear more than once."""
    counts = Counter(value for value in hashes if value)
    return {value for value, count in counts.items() if count > 1}
