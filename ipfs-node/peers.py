"""Список известных нод сети.

Каждая нода знает хотя бы один начальный адрес (IPFS_PEER). Раз в несколько секунд
она представляется всем знакомым нодам, а те в ответ сообщают, кого знают сами.
Так новая реплика знакомится со всей сетью, зная только один адрес.
"""
import threading

import httpx


class Peers:
    def __init__(self, self_url: str, seeds: list[str]):
        self.self_url = self_url
        self.seeds = {url for url in seeds if url != self_url}
        self._alive: set[str] = set()
        self._lock = threading.Lock()

    def add(self, url: str) -> bool:
        """Запоминает ноду. Возвращает True, если раньше мы её не знали."""
        with self._lock:
            if url == self.self_url or url in self._alive:
                return False
            self._alive.add(url)
            return True

    def remove(self, url: str) -> bool:
        with self._lock:
            known = url in self._alive
            self._alive.discard(url)
            return known

    def alive(self) -> list[str]:
        with self._lock:
            return sorted(self._alive)

    def targets(self) -> list[str]:
        """Кого спрашивать: живые ноды, затем начальные адреса."""
        alive = self.alive()
        return alive + sorted(self.seeds - set(alive))

    def announce(self, url: str) -> list[str]:
        """Представляется ноде url и возвращает список нод, известных ей."""
        r = httpx.post(f"{url}/peers", json={"url": self.self_url}, timeout=3)
        r.raise_for_status()
        return r.json()["peers"]
