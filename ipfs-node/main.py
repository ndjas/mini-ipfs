"""ipfs-node: узел упрощённого IPFS-хранилища."""
import json
import logging
import os
import threading
from contextlib import asynccontextmanager
from typing import Annotated

import httpx
from fastapi import FastAPI, File, HTTPException, Path, Query, Response, UploadFile
from pydantic import BaseModel, Field

from core import assemble, build_manifest, compute_cid, split_chunks
from peers import Peers
from storage import Kind, Storage

storage = Storage(os.getenv("DATABASE_URL", "postgresql://ipfs:ipfs@localhost/ipfs"))
peers = Peers(
    self_url=os.getenv("SELF_URL", "http://localhost:8000").rstrip("/"),
    # Начальные адреса, можно несколько через запятую.
    seeds=[u.strip().rstrip("/") for u in os.getenv("IPFS_PEER", "").split(",") if u.strip()],
)
INTERVAL = float(os.getenv("DISCOVERY_INTERVAL", "5"))
log = logging.getLogger("uvicorn.error")


# ---------- поиск данных ----------

def load(kind: Kind, cid: str, local: bool = False) -> bytes:
    """Берёт данные у себя, а если их нет — у других нод."""
    data = storage.get(kind, cid)
    if data is not None:
        return data
    if not local:
        for peer in peers.targets():
            try:
                # local=true: другая нода не будет спрашивать нас в ответ (нет цикла).
                r = httpx.get(f"{peer}/{kind}/{cid}", params={"local": "true"},
                              timeout=httpx.Timeout(10, connect=3))
            except httpx.RequestError:
                continue
            if r.status_code == 200 and compute_cid(r.content) == cid:
                # Манифест здесь не сохраняем: см. fetch_file.
                if kind == "blocks":
                    storage.save(kind, cid, r.content)
                return r.content
    raise HTTPException(404, f"{cid} not found in {kind}")


def fetch_file(cid: str) -> tuple[bytes, bytes]:
    """Возвращает (манифест, файл). Недостающее копирует с других нод.

    Манифест сохраняется последним. Поэтому если он есть в базе, то есть и все блоки.
    """
    manifest = load("manifests", cid)
    data = assemble(manifest, lambda block_cid: load("blocks", block_cid))
    storage.save("manifests", cid, manifest)
    return manifest, data


# ---------- обнаружение нод и синхронизация ----------

def discover() -> None:
    """Знакомится со всеми доступными нодами и забывает отключившиеся."""
    queue = peers.targets()
    seen = set(queue) | {peers.self_url}
    while queue:
        url = queue.pop()
        try:
            known = peers.announce(url)
        except (httpx.HTTPError, ValueError, KeyError):
            if peers.remove(url):
                log.info("Peer left: %s", url)
            continue
        if peers.add(url):
            log.info("New peer: %s", url)
        for other in known:
            if other not in seen:
                seen.add(other)
                queue.append(other)


def sync() -> None:
    """Скачивает файлы, которые есть у других нод, но нет у нас."""
    mine = set(storage.list_manifests())
    for peer in peers.alive():
        try:
            r = httpx.get(f"{peer}/manifests", timeout=10)
            r.raise_for_status()
            missing = set(r.json()["manifests"]) - mine
        except (httpx.HTTPError, ValueError, KeyError):
            continue
        for cid in missing:
            try:
                fetch_file(cid)
                mine.add(cid)
                log.info("Synced %s from %s", cid, peer)
            except HTTPException as e:
                log.warning("Cannot sync %s: %s", cid, e.detail)


def background(stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            discover()
            sync()
        except Exception:
            log.exception("Discovery failed, will retry")
        stop.wait(INTERVAL)


@asynccontextmanager
async def lifespan(_: FastAPI):
    storage.open()
    stop = threading.Event()
    thread = threading.Thread(target=background, args=(stop,), daemon=True)
    thread.start()
    yield
    stop.set()
    thread.join(timeout=3)
    storage.close()


app = FastAPI(title="ipfs-node", description="Узел упрощённого IPFS-хранилища", lifespan=lifespan)

# CID — ровно 64 hex-символа.
Cid = Annotated[str, Path(pattern="^[0-9a-f]{64}$", description="SHA-256 содержимого")]
Local = Annotated[bool, Query(description="Искать только на этой ноде, не спрашивая другие")]


# ---------- ручки ----------
# Обработчики объявлены через def, а не async def: FastAPI выполняет их в потоках,
# и нода может отвечать другим, пока сама ждёт их ответа.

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

    # Другие ноды копируют файл сразу, чтобы он был доступен после остановки этой.
    replicas = []
    for peer in peers.targets():
        try:
            r = httpx.post(f"{peer}/replicate/{cid}", timeout=httpx.Timeout(60, connect=3))
            if r.status_code == 200:
                replicas.append(peer)
        except httpx.RequestError as e:
            log.warning("Peer %s is unavailable: %s", peer, e)
    return {"cid": cid, "size": len(data), "chunks": len(chunks),
            "replicated": bool(replicas), "replicas": replicas}


@app.get("/files/{cid}", summary="Скачать файл", response_class=Response)
def get_file(cid: Cid) -> Response:
    """Берёт манифест, собирает чанки (свои или чужие) и отдаёт файл."""
    _, data = fetch_file(cid)
    return Response(data, media_type="application/octet-stream")


@app.get("/manifests", summary="Список файлов этой ноды")
def list_manifests() -> dict:
    return {"manifests": storage.list_manifests()}


@app.get("/manifests/{cid}", summary="Получить манифест", response_class=Response)
def get_manifest(cid: Cid, local: Local = False) -> Response:
    return Response(load("manifests", cid, local), media_type="application/json")


@app.get("/blocks/{cid}", summary="Получить один блок", response_class=Response)
def get_block(cid: Cid, local: Local = False) -> Response:
    return Response(load("blocks", cid, local), media_type="application/octet-stream")


@app.post("/replicate/{cid}", summary="Скопировать файл с другой ноды")
def replicate(cid: Cid) -> dict:
    """Служебная ручка: её вызывает другая нода после загрузки файла."""
    manifest, _ = fetch_file(cid)
    return {"cid": cid, "chunks": len(json.loads(manifest)["chunks"])}


class PeerIn(BaseModel):
    url: str = Field(pattern=r"^http://[A-Za-z0-9.-]+(:\d+)?$", examples=["http://node3:8000"])


@app.get("/peers", summary="Известные ноды")
def get_peers() -> dict:
    return {"self": peers.self_url, "peers": peers.alive()}


@app.post("/peers", summary="Представиться этой ноде")
def add_peer(peer: PeerIn) -> dict:
    """Служебная ручка: новая нода сообщает свой адрес и получает список остальных."""
    if peers.add(peer.url):
        log.info("New peer: %s", peer.url)
    return {"peers": peers.alive()}


@app.get("/health", summary="Проверка работоспособности")
def health() -> dict:
    return {"status": "ok"}
