"""Natija keshi va "To'xtatish" bayroqlari uchun kalit-qiymat ombori.

REDIS_URL bo'lsa Redis (bir nechta uvicorn worker uchun shart: to'xtatish so'rovi boshqa jarayonga tushishi
mumkin), aks holda jarayon xotirasi (lokal ishlab chiqish va testlar). Ombor ishlamasa so'rov to'xtamaydi.
"""

import logging
import threading
import time
from collections import OrderedDict
from typing import Protocol

from app.core.config import settings

log = logging.getLogger(__name__)

_MEMORY_MAX_ITEMS = 128


class KeyValueStore(Protocol):
    def get(self, key: str) -> bytes | None: ...

    def set(self, key: str, value: bytes, ttl: int) -> None: ...


class MemoryStore:
    def __init__(self, max_items: int = _MEMORY_MAX_ITEMS) -> None:
        self.max_items = max_items
        self._lock = threading.Lock()
        self._items: OrderedDict[str, tuple[float, bytes]] = OrderedDict()

    def get(self, key: str) -> bytes | None:
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return None
            if item[0] < time.monotonic():
                del self._items[key]
                return None
            return item[1]

    def set(self, key: str, value: bytes, ttl: int) -> None:
        with self._lock:
            self._items[key] = (time.monotonic() + ttl, value)
            self._items.move_to_end(key)
            while len(self._items) > self.max_items:
                self._items.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


class RedisStore:
    def __init__(self, url: str) -> None:
        import redis

        self.client = redis.Redis.from_url(url)

    def get(self, key: str) -> bytes | None:
        try:
            value = self.client.get(key)
        except Exception:  # noqa: BLE001 - kesh yo'qligi so'rovni buzmasin
            log.warning("Redis'dan o'qib bo'lmadi")
            return None
        return value if isinstance(value, bytes) else None

    def set(self, key: str, value: bytes, ttl: int) -> None:
        try:
            self.client.set(key, value, ex=ttl)
        except Exception:  # noqa: BLE001
            log.warning("Redis'ga yozib bo'lmadi")


def _build() -> KeyValueStore:
    return RedisStore(settings.REDIS_URL) if settings.REDIS_URL else MemoryStore()


store: KeyValueStore = _build()
