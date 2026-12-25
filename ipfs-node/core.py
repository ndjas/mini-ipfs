"""Логика мини-IPFS без сети и диска: чанки, CID, манифест, сборка."""
import hashlib
import json
from collections.abc import Callable

CHUNK_SIZE = 256 * 1024  # 256 КиБ


def split_chunks(data: bytes, size: int = CHUNK_SIZE) -> list[bytes]:
    """Режет данные на куски по size байт (последний может быть короче)."""
    if size <= 0:
        raise ValueError("size must be positive")
    return [data[i:i + size] for i in range(0, len(data), size)]


def compute_cid(data: bytes) -> str:
    """CID — это SHA-256 от содержимого."""
    return hashlib.sha256(data).hexdigest()


def build_manifest(chunks: list[bytes]) -> bytes:
    """JSON со списком CID чанков в правильном порядке."""
    manifest = {"chunks": [compute_cid(chunk) for chunk in chunks]}
    return json.dumps(manifest, sort_keys=True).encode()


def assemble(manifest: bytes, get_block: Callable[[str], bytes]) -> bytes:
    """Собирает файл: get_block возвращает содержимое чанка по его CID."""
    return b"".join(get_block(cid) for cid in json.loads(manifest)["chunks"])
