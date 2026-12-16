"""Where uploaded files live. Everything goes through `FileStorage`, so the backend can change
(local folder now, something else in production, decision AD-08) without touching other code."""

import contextlib
import hashlib
import os
import re
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO, Protocol

_SAFE_KEY = re.compile(r"^[a-z0-9][a-z0-9_./-]{0,180}$")


class FileStorage(Protocol):
    def save(self, key: str, data: bytes) -> None: ...
    def read(self, key: str) -> bytes: ...
    def open(self, key: str) -> BinaryIO: ...
    def delete(self, key: str) -> None: ...
    def keys(self) -> Iterator[tuple[str, float]]: ...  # (key, last modified, as a timestamp)


def new_storage_key(folder: str, extension: str) -> str:
    """A random name made by the system. The name the user chose is never used on disk."""
    now = datetime.now(UTC)
    return f"{folder}/{now:%Y/%m}/{uuid.uuid4().hex}{extension}"


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class LocalFileStorage:
    """Files in a folder on this computer. For development; not a production design."""

    def __init__(self, root: Path) -> None:
        self._root = root.resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        if not _SAFE_KEY.match(key) or ".." in key:
            raise ValueError("Unsafe storage key")
        path = (self._root / key).resolve()
        if self._root not in path.parents:
            raise ValueError("Storage key points outside the storage folder")
        return path

    def save(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".part")
        temporary.write_bytes(data)
        os.replace(temporary, path)  # a half-written file is never visible under its real name

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def open(self, key: str) -> BinaryIO:
        return self._path(key).open("rb")

    def delete(self, key: str) -> None:
        with contextlib.suppress(FileNotFoundError):
            self._path(key).unlink()

    def keys(self) -> Iterator[tuple[str, float]]:
        for path in self._root.rglob("*"):
            if path.is_file():
                yield path.relative_to(self._root).as_posix(), path.stat().st_mtime
