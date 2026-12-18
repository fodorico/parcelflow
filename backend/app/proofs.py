"""Where proof-of-delivery files (the courier's photo and the recipient's signature) are kept.

Behind an interface, like every outside service: a folder on disk by default, memory in tests,
and an object store could take its place without touching the API.
"""

import asyncio
from pathlib import Path
from typing import Annotated, Literal, Protocol

from fastapi import Depends, Request

ProofKind = Literal["photo", "signature"]

# Large enough for a phone photo saved at reasonable quality, small enough to keep the disk sane.
MAX_PROOF_BYTES = 5 * 1024 * 1024

# Recognized by their first bytes, never by what the client says they are.
_SIGNATURES: dict[bytes, str] = {
    b"\xff\xd8\xff": "image/jpeg",
    b"\x89PNG\r\n\x1a\n": "image/png",
}


def media_type(data: bytes) -> str | None:
    """The image type of `data`, or None when it isn't a JPEG or PNG."""
    for magic, kind in _SIGNATURES.items():
        if data.startswith(magic):
            return kind
    return None


class ProofStorage(Protocol):
    async def save(self, key: str, data: bytes) -> None: ...

    async def load(self, key: str) -> bytes | None: ...

    async def delete(self, key: str) -> None: ...


class LocalProofStorage:
    """Files under one folder, one per key. Keys are built by the API from UUIDs and a kind, never
    from user input, so they can't leave the folder."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root.resolve()):
            raise ValueError(f"key outside the storage: {key}")
        return path

    async def save(self, key: str, data: bytes) -> None:
        path = self._path(key)

        def write() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_suffix(".tmp")
            temp.write_bytes(data)
            temp.replace(path)

        await asyncio.to_thread(write)

    async def load(self, key: str) -> bytes | None:
        path = self._path(key)
        return await asyncio.to_thread(lambda: path.read_bytes() if path.is_file() else None)

    async def delete(self, key: str) -> None:
        path = self._path(key)
        await asyncio.to_thread(lambda: path.unlink(missing_ok=True))


class MemoryProofStorage:
    """Keeps the files in a dict; for tests."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    async def save(self, key: str, data: bytes) -> None:
        self.files[key] = data

    async def load(self, key: str) -> bytes | None:
        return self.files.get(key)

    async def delete(self, key: str) -> None:
        self.files.pop(key, None)


def get_proof_storage(request: Request) -> ProofStorage:
    storage: ProofStorage = request.app.state.proofs
    return storage


ProofFiles = Annotated[ProofStorage, Depends(get_proof_storage)]


def proof_key(event_id: object, kind: ProofKind) -> str:
    return f"{event_id}/{kind}"
