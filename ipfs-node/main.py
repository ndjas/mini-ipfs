"""ipfs-node: узел упрощённого IPFS-хранилища."""
import json
import logging
import os
from typing import Annotated

import httpx
from fastapi import FastAPI, File, HTTPException, Path, Query, Response, UploadFile

from core import assemble, build_manifest, compute_cid, split_chunks
from storage import Storage

PEER = os.getenv("IPFS_PEER", "").rstrip("/")
storage = Storage(os.getenv("DATA_DIR", "/data"))
log = logging.getLogger("uvicorn.error")

app = FastAPI(title="ipfs-node", description="Узел упрощённого IPFS-хранилища")

# CID — ровно 64 hex-символа, поэтому он безопасен как имя файла.
Cid = Annotated[str, Path(pattern="^[0-9a-f]{64}$", description="SHA-256 содержимого")]
Local = Annotated[bool, Query(description="Искать только на этой ноде, не спрашивая напарника")]


def load(kind: str, cid: str, local: bool = False) -> bytes:
    """Берёт данные у себя, а если их нет — у напарника, и сохраняет копию."""
    data = storage.get(kind, cid)
    if data is not None:
        return data
    if local or not PEER:
        raise HTTPException(404, f"{cid} not found in {kind}")
    try:
        # local=true: напарник не будет спрашивать нас в ответ (нет цикла).
        r = httpx.get(f"{PEER}/{kind}/{cid}", params={"local": "true"}, timeout=10)
    except httpx.RequestError as e:
        raise HTTPException(502, "Not found locally and peer is unavailable") from e
    if r.status_code == 404:
        raise HTTPException(404, f"{cid} not found in {kind}")
    if r.status_code != 200 or compute_cid(r.content) != cid:
        raise HTTPException(502, "Peer returned invalid data")
    storage.save(kind, cid, r.content)
    return r.content


# Обработчики объявлены через def, а не async def: FastAPI выполняет их в потоках,
# и нода может отвечать напарнику, пока сама ждёт его ответа.

@app.put("/files", status_code=201, summary="Загрузить файл")
def put_file(file: Annotated[UploadFile, File()]) -> dict:
    """Режет файл на чанки, сохраняет их с манифестом и возвращает CID."""
    data = file.file.read()
    chunks = split_chunks(data)
    for chunk in chunks:
        storage.save("blocks", compute_cid(chunk), chunk)
    manifest = build_manifest(chunks)
    cid = compute_cid(manifest)
    storage.save("manifests", cid, manifest)

    # Напарник копирует файл сразу, чтобы он был доступен после остановки этой ноды.
    replicated = False
    if PEER:
        try:
            r = httpx.post(f"{PEER}/replicate/{cid}", timeout=60)
            replicated = r.status_code == 200
        except httpx.RequestError as e:
            log.warning("Peer %s is unavailable: %s", PEER, e)
    return {"cid": cid, "size": len(data), "chunks": len(chunks), "replicated": replicated}


@app.get("/files/{cid}", summary="Скачать файл", response_class=Response)
def get_file(cid: Cid) -> Response:
    """Берёт манифест, собирает чанки (свои или чужие) и отдаёт файл."""
    data = assemble(load("manifests", cid), lambda c: load("blocks", c))
    return Response(data, media_type="application/octet-stream")


@app.get("/manifests/{cid}", summary="Получить манифест", response_class=Response)
def get_manifest(cid: Cid, local: Local = False) -> Response:
    return Response(load("manifests", cid, local), media_type="application/json")


@app.get("/blocks/{cid}", summary="Получить один блок", response_class=Response)
def get_block(cid: Cid, local: Local = False) -> Response:
    return Response(load("blocks", cid, local), media_type="application/octet-stream")


@app.post("/replicate/{cid}", summary="Скопировать файл у напарника")
def replicate(cid: Cid) -> dict:
    """Служебная ручка: её вызывает напарник после загрузки файла."""
    chunks = json.loads(load("manifests", cid))["chunks"]
    for chunk_cid in chunks:
        load("blocks", chunk_cid)
    return {"cid": cid, "chunks": len(chunks)}


@app.get("/health", summary="Проверка работоспособности")
def health() -> dict:
    return {"status": "ok"}
