"""Tests for MetadataCache."""

from __future__ import annotations

from mcp_odoo.cache import MetadataCache


class TestMetadataCache:
    async def test_get_or_fetch_caches_value(self) -> None:
        cache = MetadataCache(ttl=60)
        call_count = 0

        async def fetcher() -> str:
            nonlocal call_count
            call_count += 1
            return "result"

        v1 = await cache.get_or_fetch("key", fetcher)
        v2 = await cache.get_or_fetch("key", fetcher)
        assert v1 == v2 == "result"
        assert call_count == 1  # fetcher called only once

    async def test_ttl_expiry(self) -> None:
        cache = MetadataCache(ttl=0)  # immediate expiry
        call_count = 0

        async def fetcher() -> str:
            nonlocal call_count
            call_count += 1
            return f"result-{call_count}"

        v1 = await cache.get_or_fetch("key", fetcher)
        # TTL=0 means next access will be expired
        v2 = await cache.get_or_fetch("key", fetcher)
        assert v1 == "result-1"
        assert v2 == "result-2"

    async def test_lru_eviction(self) -> None:
        cache = MetadataCache(ttl=60, max_size=3)

        for i in range(5):
            await cache.get_or_fetch(f"key-{i}", self._make_fetcher(f"val-{i}"))

        assert len(cache) == 3
        # Oldest entries should be evicted
        assert cache.get("key-0") is None
        assert cache.get("key-1") is None
        assert cache.get("key-4") == "val-4"

    def test_invalidate_all(self) -> None:
        cache = MetadataCache(ttl=60)
        cache._put("a", 1)
        cache._put("b", 2)
        removed = cache.invalidate()
        assert removed == 2
        assert len(cache) == 0

    def test_invalidate_pattern(self) -> None:
        cache = MetadataCache(ttl=60)
        cache._put("fields:sale.order", 1)
        cache._put("fields:res.partner", 2)
        cache._put("models:list", 3)
        removed = cache.invalidate("fields:*")
        assert removed == 2
        assert len(cache) == 1
        assert cache.get("models:list") == 3

    def test_sync_get_miss(self) -> None:
        cache = MetadataCache(ttl=60)
        assert cache.get("nonexistent") is None

    @staticmethod
    def _make_fetcher(value: str):
        async def fetcher() -> str:
            return value
        return fetcher
