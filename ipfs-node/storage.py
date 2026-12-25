"""Хранение блоков и манифестов в Postgres (у каждой ноды своя база)."""
from typing import Literal

from psycopg_pool import ConnectionPool

Kind = Literal["blocks", "manifests"]  # имена таблиц


class Storage:
    def __init__(self, dsn: str):
        self.pool = ConnectionPool(
            dsn, min_size=1, max_size=10, open=False,
            check=ConnectionPool.check_connection,  # переживаем перезапуск базы
        )

    def open(self) -> None:
        self.pool.open(wait=True, timeout=30)
        with self.pool.connection() as conn:
            for table in ("blocks", "manifests"):
                conn.execute(
                    f"CREATE TABLE IF NOT EXISTS {table} (cid TEXT PRIMARY KEY, data BYTEA NOT NULL)"
                )

    def close(self) -> None:
        self.pool.close()

    def get(self, kind: Kind, cid: str) -> bytes | None:
        with self.pool.connection() as conn:
            row = conn.execute(f"SELECT data FROM {kind} WHERE cid = %s", (cid,)).fetchone()
        return row[0] if row else None

    def save(self, kind: Kind, cid: str, data: bytes) -> None:
        # Одинаковый CID = одинаковые данные, поэтому повтор можно пропустить.
        with self.pool.connection() as conn:
            conn.execute(
                f"INSERT INTO {kind} (cid, data) VALUES (%s, %s) ON CONFLICT (cid) DO NOTHING",
                (cid, data),
            )

    def list_manifests(self) -> list[str]:
        with self.pool.connection() as conn:
            return [row[0] for row in conn.execute("SELECT cid FROM manifests ORDER BY cid")]
