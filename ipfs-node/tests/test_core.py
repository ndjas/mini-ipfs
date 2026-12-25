import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import assemble, build_manifest, compute_cid, split_chunks


# --- разбивка на чанки ---

@pytest.mark.parametrize("data, expected", [
    (b"", []),
    (b"abc", [b"abc"]),
    (b"abcdefgh", [b"abcd", b"efgh"]),
    (b"abcdefghi", [b"abcd", b"efgh", b"i"]),
])
def test_split_chunks(data, expected):
    assert split_chunks(data, 4) == expected


def test_split_chunks_rejects_bad_size():
    with pytest.raises(ValueError):
        split_chunks(b"abc", 0)


# --- подсчёт CID ---

def test_cid_is_sha256():
    assert compute_cid(b"hello") == hashlib.sha256(b"hello").hexdigest()


def test_one_changed_byte_changes_all_cids():
    a, b = split_chunks(b"aaaabbbb", 4), split_chunks(b"aaaabbbX", 4)
    assert compute_cid(a[0]) == compute_cid(b[0])
    assert compute_cid(a[1]) != compute_cid(b[1])
    assert compute_cid(build_manifest(a)) != compute_cid(build_manifest(b))


# --- манифест и сборка файла ---

def test_manifest_keeps_chunk_order():
    chunks = [b"second", b"first"]
    assert json.loads(build_manifest(chunks))["chunks"] == [compute_cid(c) for c in chunks]


@pytest.mark.parametrize("data", [b"", b"x", b"abcd" * 3, bytes(range(256)) * 5])
def test_assemble_restores_file(data):
    chunks = split_chunks(data, 4)
    blocks = {compute_cid(c): c for c in chunks}
    assert assemble(build_manifest(chunks), blocks.__getitem__) == data


def test_assemble_fails_if_block_is_missing():
    with pytest.raises(KeyError):
        assemble(build_manifest([b"abc"]), {}.__getitem__)
