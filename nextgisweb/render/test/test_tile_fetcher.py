import asyncio
import time
from threading import Thread
from unittest.mock import MagicMock, patch

import httpx2
import pytest

from ..tile_fetcher import TileFetcher, TimeoutError, UnexpectedStatusError


@pytest.fixture
def fetcher():
    instance = TileFetcher()
    try:
        yield instance
    finally:
        instance._wait_for_shutdown()


def url_builder(x, y):
    return f"http://invalid.test/{x}/{y}", {}


def ok_response():
    return MagicMock(status_code=200, content=b"tile", headers={"Content-Type": "image/png"})


def test_stall_timeout_follows_request_timeout(fetcher):
    async def slow_get(self, url, **kwargs):
        await asyncio.sleep(0.3)
        return ok_response()

    def fetch(timeout):
        tiles = fetcher.fetch_tiles(
            url_builder, xmin=0, xmax=0, ymin=0, ymax=0, req_kw=dict(timeout=timeout)
        )
        return list(tiles)

    with patch.object(httpx2.AsyncClient, "get", slow_get):
        # Stall timeout is twice the request timeout: 0.2 s < 0.3 s
        with pytest.raises(TimeoutError):
            fetch(0.1)

        # 2 s is enough to wait for a 0.3 s response
        assert fetch(1) == [((0, 0), b"tile")]


def test_slow_job_does_not_block_others(fetcher):
    async def fake_get(self, url, **kwargs):
        if "slow" in str(url):
            await asyncio.sleep(2)
        return ok_response()

    def slow_url_builder(x, y):
        return f"http://slow.test/{x}/{y}", {}

    with patch.object(httpx2.AsyncClient, "get", fake_get):
        slow = Thread(
            target=lambda: list(
                fetcher.fetch_tiles(slow_url_builder, xmin=0, xmax=0, ymin=0, ymax=0)
            )
        )
        slow.start()
        time.sleep(0.1)  # Let the slow job start first

        start = time.monotonic()
        tiles = list(fetcher.fetch_tiles(url_builder, xmin=0, xmax=1, ymin=0, ymax=1))
        elapsed = time.monotonic() - start
        slow.join()

    assert len(tiles) == 4
    assert elapsed < 1


def test_job_concurrency_is_limited():
    fetcher = TileFetcher(max_job_concurrency=2)
    in_flight = max_in_flight = 0

    async def fake_get(self, url, **kwargs):
        nonlocal in_flight, max_in_flight
        in_flight += 1
        max_in_flight = max(max_in_flight, in_flight)
        await asyncio.sleep(0.02)
        in_flight -= 1
        return ok_response()

    try:
        with patch.object(httpx2.AsyncClient, "get", fake_get):
            tiles = list(fetcher.fetch_tiles(url_builder, xmin=0, xmax=2, ymin=0, ymax=2))
    finally:
        fetcher._wait_for_shutdown()

    assert len(tiles) == 9
    assert max_in_flight == 2


def test_early_exit_cancels_job():
    fetcher = TileFetcher(max_job_concurrency=1)
    completed = 0

    async def fake_get(self, url, **kwargs):
        nonlocal completed
        await asyncio.sleep(0.05)
        completed += 1
        return ok_response()

    try:
        with patch.object(httpx2.AsyncClient, "get", fake_get):
            tiles = fetcher.fetch_tiles(url_builder, xmin=0, xmax=9, ymin=0, ymax=0)
            next(tiles)
            tiles.close()
            time.sleep(0.5)
    finally:
        fetcher._wait_for_shutdown()

    # Without cancellation all 10 requests would finish within 0.5 s
    assert completed < 5


def test_unexpected_status_keeps_content(fetcher):
    async def fake_get(self, url, **kwargs):
        return MagicMock(
            status_code=400, content=b"<error/>", headers={"Content-Type": "text/xml"}
        )

    with patch.object(httpx2.AsyncClient, "get", fake_get):
        with pytest.raises(UnexpectedStatusError) as exc_info:
            list(fetcher.fetch_tiles(url_builder, xmin=0, xmax=0, ymin=0, ymax=0))

    exc = exc_info.value
    assert exc.content == b"<error/>"
    assert exc.data == {"status_code": 400, "content_type": "text/xml"}


def test_dead_worker_is_replaced():
    try:
        instance = TileFetcher.instance()
        instance._wait_for_shutdown()
        assert not instance._worker.is_alive()

        replacement = TileFetcher.instance()
        assert replacement is not instance
        assert replacement._worker.is_alive()
    finally:
        TileFetcher.reset_instance()
