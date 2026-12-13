"""Login'ga xato urinishlar limiti: 5 marta xatodan keyin 15 daqiqa blok (IP + email bo'yicha).

REDIS_URL berilgan bo'lsa Redis ishlatiladi (bir nechta uvicorn worker uchun to'g'ri ishlaydi),
aks holda jarayon xotirasi (dev va testlar uchun).
"""

import threading
import time
from typing import Protocol

from app.core.config import settings


class LoginLimiter(Protocol):
    def is_blocked(self, key: str) -> int:
        """Blok tugashigacha qolgan soniyalar, blok bo'lmasa 0."""
        ...

    def register_failure(self, key: str) -> None: ...

    def reset(self, key: str) -> None: ...


class MemoryLoginLimiter:
    def __init__(self, max_attempts: int, block_seconds: int) -> None:
        self.max_attempts = max_attempts
        self.block_seconds = block_seconds
        self._lock = threading.Lock()
        self._failures: dict[str, tuple[int, float]] = {}  # key -> (urinishlar, oyna boshlanishi)

    def is_blocked(self, key: str) -> int:
        with self._lock:
            count, started = self._failures.get(key, (0, 0.0))
            remaining = int(started + self.block_seconds - time.monotonic())
            if remaining <= 0:
                self._failures.pop(key, None)
                return 0
            return remaining if count >= self.max_attempts else 0

    def register_failure(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            count, started = self._failures.get(key, (0, now))
            if now - started > self.block_seconds:
                count, started = 0, now
            self._failures[key] = (count + 1, started)

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


class RedisLoginLimiter:
    def __init__(self, url: str, max_attempts: int, block_seconds: int) -> None:
        import redis

        self.client = redis.Redis.from_url(url)
        self.max_attempts = max_attempts
        self.block_seconds = block_seconds

    @staticmethod
    def _k(key: str) -> str:
        return f"login_fail:{key}"

    def is_blocked(self, key: str) -> int:
        count = self.client.get(self._k(key))
        if count is None or int(count) < self.max_attempts:
            return 0
        return max(int(self.client.ttl(self._k(key))), 1)

    def register_failure(self, key: str) -> None:
        pipe = self.client.pipeline()
        pipe.incr(self._k(key))
        pipe.expire(self._k(key), self.block_seconds, nx=True)
        pipe.execute()

    def reset(self, key: str) -> None:
        self.client.delete(self._k(key))


def limiter_key(ip: str | None, email: str) -> str:
    return f"{ip or 'unknown'}:{email.strip().lower()}"


def _build() -> LoginLimiter:
    block_seconds = settings.LOGIN_BLOCK_MINUTES * 60
    if settings.REDIS_URL:
        return RedisLoginLimiter(settings.REDIS_URL, settings.LOGIN_MAX_ATTEMPTS, block_seconds)
    return MemoryLoginLimiter(settings.LOGIN_MAX_ATTEMPTS, block_seconds)


login_limiter: LoginLimiter = _build()
