"""uploader: генерирует картинку и отправляет её на ipfs-node."""
import io
import os
import random
from typing import Annotated

import httpx
from fastapi import FastAPI, HTTPException, Query
from PIL import Image, ImageDraw

NODE_URL = os.getenv("NODE_URL", "http://node1:8000").rstrip("/")

app = FastAPI(title="uploader", description="Генерирует картинку и загружает её в мини-IPFS")


def generate_image(width: int, height: int) -> bytes:
    """Рисует случайные цветные круги и возвращает PNG."""
    def color() -> tuple[int, ...]:
        return tuple(random.randrange(256) for _ in range(3))

    image = Image.new("RGB", (width, height), color())
    draw = ImageDraw.Draw(image)
    for _ in range(40):
        x, y = random.randrange(width), random.randrange(height)
        r = random.randint(5, max(6, min(width, height) // 5))
        draw.ellipse((x - r, y - r, x + r, y + r), fill=color())
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


@app.post("/generate", status_code=201, summary="Сгенерировать картинку и загрузить её")
def generate(
    width: Annotated[int, Query(ge=16, le=4000)] = 800,
    height: Annotated[int, Query(ge=16, le=4000)] = 600,
) -> dict:
    """Возвращает ответ ноды, включая CID файла."""
    data = generate_image(width, height)
    try:
        r = httpx.put(f"{NODE_URL}/files", files={"file": ("image.png", data, "image/png")}, timeout=90)
        r.raise_for_status()
    except httpx.HTTPError as e:
        raise HTTPException(502, "ipfs-node is unavailable") from e
    return r.json()


@app.get("/health", summary="Проверка работоспособности")
def health() -> dict:
    return {"status": "ok"}
