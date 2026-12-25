"""Хранение блоков и манифестов на диске (в Docker-томе)."""
import os
import uuid
from pathlib import Path


class Storage:
    def __init__(self, root: str):
        self.root = Path(root)
        for kind in ("blocks", "manifests"):
            (self.root / kind).mkdir(parents=True, exist_ok=True)

    def get(self, kind: str, cid: str) -> bytes | None:
        try:
            return (self.root / kind / cid).read_bytes()
        except FileNotFoundError:
            return None

    def save(self, kind: str, cid: str, data: bytes) -> None:
        # Сначала временный файл, потом переименование:
        # при сбое не останется наполовину записанного блока.
        tmp = self.root / f"{uuid.uuid4().hex}.tmp"
        tmp.write_bytes(data)
        os.replace(tmp, self.root / kind / cid)
