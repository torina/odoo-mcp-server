"""In-memory LRU cache with TTL for Odoo metadata."""

from __future__ import annotations

import fnmatch
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, TypeVar

T = TypeVar("T")


@dataclass
class _Entry:
    value: Any
    expires_at: float
    created_at: float = field(default_factory=time.monotonic)


class MetadataCache:
    """LRU cache with time-based expiry.

    Used to cache ``ir.model`` and ``ir.model.fields`` results so
    repeated ``describe_model`` calls don't round-trip to Odoo.
    """

    def __init__(self, ttl: int = 300, max_size: int = 256) -> None:
        self._ttl = ttl
        self._max_size = max_size
        self._store: OrderedDict[str, _Entry] = OrderedDict()

    async def get_or_fetch(self, key: str, fetcher: Callable[[], Awaitable[T]]) -> T:
        """Return cached value or call *fetcher*, cache, and return the result."""
        entry = self._store.get(key)
        if entry is not None and time.monotonic() < entry.expires_at:
            self._store.move_to_end(key)
            return entry.value

        value = await fetcher()
        self._put(key, value)
        return value

    def get(self, key: str) -> Any | None:
        """Synchronous cache lookup. Returns ``None`` on miss or expiry."""
        entry = self._store.get(key)
        if entry is not None and time.monotonic() < entry.expires_at:
            self._store.move_to_end(key)
            return entry.value
        return None

    def _put(self, key: str, value: Any) -> None:
        now = time.monotonic()
        self._store[key] = _Entry(value=value, expires_at=now + self._ttl, created_at=now)
        self._store.move_to_end(key)
        while len(self._store) > self._max_size:
            self._store.popitem(last=False)

    def invalidate(self, pattern: str | None = None) -> int:
        """Remove entries matching *pattern* (fnmatch) or all if ``None``.

        Returns the number of entries removed.
        """
        if pattern is None:
            count = len(self._store)
            self._store.clear()
            return count
        keys = [k for k in self._store if fnmatch.fnmatch(k, pattern)]
        for k in keys:
            del self._store[k]
        return len(keys)

    def __len__(self) -> int:
        return len(self._store)
