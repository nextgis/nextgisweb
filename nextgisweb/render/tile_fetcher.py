from __future__ import annotations

import asyncio
import atexit
from collections.abc import Callable, Generator
from concurrent.futures import Future
from contextlib import closing
from dataclasses import dataclass
from queue import Empty, Queue
from ssl import SSLCertVerificationError
from threading import Event, Lock, Thread

from httpx2 import URL, AsyncClient, Limits, TimeoutException, TransportError

from nextgisweb.env import gettext, gettextf
from nextgisweb.lib.logging import logger

from nextgisweb.core.exception import ExternalServiceError

SHUTDOWN_TIMEOUT = 1
STARTUP_TIMEOUT = 30

UrlBuilder = Callable[[int, int], "tuple[str, dict]"]


class FetchStatus:
    DONE = "done"
    DATA = "data"
    ERROR = "error"


@dataclass(frozen=True)
class Tile:
    position: tuple[int, int]
    data: bytes | None
    content_type: str | None = None


@dataclass
class FetchResult:
    status: str
    tile: Tile | None = None
    exception: Exception | None = None


class TimeoutError(ExternalServiceError):
    message = gettext("The remote server did not respond in time.")


class WorkerTerminatedError(ExternalServiceError):
    message = gettext("The tile fetcher worker terminated unexpectedly.")


class UnexpectedStatusError(ExternalServiceError):
    def __init__(self, status_code: int, content_type: str | None, content: bytes):
        super().__init__(
            gettextf("The remote server returned an unexpected HTTP status code ({}).")(
                status_code
            ),
            data=dict(status_code=status_code, content_type=content_type),
        )
        self.status_code = status_code
        self.content_type = content_type
        self.content = content


class TileFetcher:
    __instance = None
    __instance_lock = Lock()

    def __init__(
        self,
        *,
        default_timeout: float = 15,
        user_agent: str = "NextGIS Web",
        max_keepalive_connections: int = 8,
        max_job_concurrency: int = 8,
    ):
        self._default_timeout = default_timeout
        self._user_agent = user_agent
        self._max_keepalive_connections = max_keepalive_connections
        self._max_job_concurrency = max_job_concurrency

        self._shutdown = False
        self._ready = Event()
        self._clients: dict[bool, AsyncClient] | None = None
        self._loop = asyncio.new_event_loop()

        self._worker = Thread(target=self._job, daemon=True)
        self._worker.start()
        atexit.register(self._wait_for_shutdown)

    @classmethod
    def instance(cls) -> TileFetcher:
        """Get the singleton instance, replacing it if its worker has died."""
        with cls.__instance_lock:
            instance = cls.__instance
            if instance is not None and not instance._worker.is_alive():
                logger.error("Tile fetcher worker is not alive, starting a new one")
                instance._wait_for_shutdown()
                instance = None
            if instance is None:
                instance = cls.__instance = cls()
            return instance

    @classmethod
    def reset_instance(cls):
        """Stop and drop the singleton instance."""
        with cls.__instance_lock:
            instance = cls.__instance
            if instance is not None:
                instance._wait_for_shutdown()
                cls.__instance = None

    def _job(self):
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._ajob())
        except BaseException:
            logger.exception("Tile fetcher worker failed")
            raise
        finally:
            self._ready.set()

    async def _ajob(self):
        def _client_factory(*, verify: bool) -> AsyncClient:
            return AsyncClient(
                verify=verify,
                headers={"User-Agent": self._user_agent},
                limits=Limits(max_keepalive_connections=self._max_keepalive_connections),
                follow_redirects=True,
                http2=True,
            )

        async with (
            _client_factory(verify=True) as client,
            _client_factory(verify=False) as client_insecure,
        ):
            self._clients = {False: client, True: client_insecure}
            self._ready.set()
            try:
                while not self._shutdown:
                    await asyncio.sleep(SHUTDOWN_TIMEOUT / 5)
            finally:
                self._clients = None
                current = asyncio.current_task()
                pending = [t for t in asyncio.all_tasks() if t is not current]
                for task in pending:
                    task.cancel()
                await asyncio.gather(*pending, return_exceptions=True)

    async def _run_job(self, answer: Queue[FetchResult], insecure: bool, **kwargs):
        assert self._clients is not None
        client = self._clients[insecure]
        tasks: list[asyncio.Task] = []
        try:
            async for tile in self._get_tiles(tasks, client, **kwargs):
                answer.put_nowait(FetchResult(FetchStatus.DATA, tile=tile))
        except Exception as exc:
            logger.warning("Tile fetch job failed: %s: %s", type(exc).__name__, exc)
            answer.put_nowait(FetchResult(FetchStatus.ERROR, exception=exc))
        else:
            answer.put_nowait(FetchResult(FetchStatus.DONE))
        finally:
            pending = [t for t in tasks if not t.done()]
            for task in pending:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _get_tiles(
        self,
        tasks: list[asyncio.Task],
        client: AsyncClient,
        *,
        url_builder: UrlBuilder,
        xmin: int,
        xmax: int,
        ymin: int,
        ymax: int,
        req_kw: dict,
    ):
        semaphore = asyncio.Semaphore(self._max_job_concurrency)

        async def _get_tile(position, xtile, ytile) -> Tile:
            url, params = url_builder(xtile, ytile)
            if params:
                # httpx2 replaces the URL query string when params are passed
                url = URL(url).copy_merge_params(params)

            async with semaphore:
                try:
                    response = await client.get(url, **req_kw)
                except TimeoutException as exc:
                    raise TimeoutError from exc
                except (TransportError, SSLCertVerificationError) as exc:
                    logger.warning(
                        "External service request failed: %s: %s", type(exc).__name__, exc
                    )
                    raise ExternalServiceError(
                        gettext("Unable to get a response from the remote server."),
                        detail=f"{type(exc).__name__}.",
                    ) from exc

            content_type = response.headers.get("Content-Type")
            if response.status_code == 200:
                data = response.content
            elif response.status_code in (204, 404):
                data = None
            else:
                raise UnexpectedStatusError(response.status_code, content_type, response.content)

            return Tile(position, data, content_type)

        for x, xtile in enumerate(range(xmin, xmax + 1)):
            for y, ytile in enumerate(range(ymin, ymax + 1)):
                tasks.append(asyncio.create_task(_get_tile((x, y), xtile, ytile)))

        for coro in asyncio.as_completed(tasks):
            yield await coro

    def _stall_timeout(self, req_kw: dict) -> float:
        timeout = req_kw.get("timeout")
        if not isinstance(timeout, (int, float)):
            timeout = self._default_timeout
        return timeout * 2

    def iter_tiles(
        self,
        url_builder: UrlBuilder,
        *,
        xmin: int,
        xmax: int,
        ymin: int,
        ymax: int,
        insecure: bool = False,
        req_kw: dict | None = None,
    ) -> Generator[Tile]:
        """Fetch an inclusive tile range and yield tiles as they arrive."""
        if xmin > xmax or ymin > ymax:
            return

        req_kw = dict(req_kw or {})
        req_kw.setdefault("timeout", self._default_timeout)
        stall_timeout = self._stall_timeout(req_kw)

        self._ready.wait(STARTUP_TIMEOUT)
        if not self._worker.is_alive() or self._clients is None:
            raise WorkerTerminatedError

        answer: Queue[FetchResult] = Queue()
        future: Future = asyncio.run_coroutine_threadsafe(
            self._run_job(
                answer,
                insecure,
                url_builder=url_builder,
                xmin=xmin,
                xmax=xmax,
                ymin=ymin,
                ymax=ymax,
                req_kw=req_kw,
            ),
            self._loop,
        )

        try:
            while True:
                try:
                    result = answer.get(True, stall_timeout)
                except Empty:
                    if not self._worker.is_alive():
                        raise WorkerTerminatedError
                    raise TimeoutError

                if result.status == FetchStatus.DONE:
                    return
                if result.status == FetchStatus.ERROR:
                    assert result.exception is not None
                    raise result.exception

                assert result.tile is not None
                yield result.tile
        finally:
            future.cancel()

    def fetch_tiles(
        self,
        url_builder: UrlBuilder,
        *,
        xmin: int,
        xmax: int,
        ymin: int,
        ymax: int,
        insecure: bool = False,
        req_kw: dict | None = None,
    ) -> Generator[tuple[tuple[int, int], bytes | None]]:
        """Same as ``iter_tiles`` but yields ``(position, data)`` pairs."""
        tiles = self.iter_tiles(
            url_builder,
            xmin=xmin,
            xmax=xmax,
            ymin=ymin,
            ymax=ymax,
            insecure=insecure,
            req_kw=req_kw,
        )
        with closing(tiles):
            for tile in tiles:
                yield tile.position, tile.data

    def _wait_for_shutdown(self):
        atexit.unregister(self._wait_for_shutdown)
        self._shutdown = True
        if self._worker.is_alive():
            self._worker.join(SHUTDOWN_TIMEOUT)
        if not self._worker.is_alive():
            try:
                self._loop.close()
            except RuntimeError:
                pass
