import re
import secrets
import string
from calendar import timegm
from collections import defaultdict
from collections.abc import Callable, Sequence
from datetime import datetime
from functools import cache
from pathlib import Path
from threading import Thread
from time import sleep
from typing import Any, ClassVar, Literal

from babel import Locale
from babel.core import UnknownLocaleError
from pyramid.config.predicates import PredicateInfo

from nextgisweb.lib.logging import logger

from .tomb import HTTPBadRequest, Request, Response


def viewargs[T](
    *,
    renderer: str | None = None,
    query_params: Sequence[tuple[str, Any] | tuple[str, Any, Any]] | None = None,
) -> Callable[[T], T]:
    def wrap(func: T) -> T:
        if renderer is not None:
            setattr(func, "__pyramid_renderer__", renderer)
        if query_params is not None:
            setattr(func, "__pyramid_query_params__", query_params)
        return func

    return wrap


def _static_path_re() -> re.Pattern:
    char = r"[a-zA-Z0-9_@+~-]"
    comp = rf"{char}+(?:\.{char}+)*"
    return re.compile(rf"^{comp}(?:/{comp})*$")


class StaticMap:
    _path_re: ClassVar[re.Pattern] = _static_path_re()

    def __init__(self) -> None:
        def node() -> Any:
            res = defaultdict(node)
            res[None] = None
            return res

        self.data = node()

    def add(self, uri: str, path: Path) -> None:
        n = self.data
        for p in uri.split("/"):
            n = n[p]
        n[None] = path

    def lookup(self, subpath: str) -> Path:
        if not self._path_re.match(subpath):
            raise ValueError

        n = self.data
        u = subpath.split("/")
        while True:
            try:
                h = u.pop(0)
            except IndexError:
                raise KeyError
            if h in n:
                n = n[h]
            else:
                if p := n[None]:
                    return p.joinpath(h, *u)
                else:
                    raise KeyError


class StaticSourcePredicate:
    def __init__(self, value: bool, config: PredicateInfo) -> None:
        assert value is True
        self.value = value

    def text(self) -> str:
        return "static_source"

    phash = __repr__ = text

    def __call__(self, context: dict, request: Request) -> bool:
        subpath = context["match"]["subpath"]
        static_map = request.registry.settings["pyramid.static_map"]

        try:
            path = static_map.lookup(subpath)
        except ValueError:
            raise HTTPBadRequest
        except KeyError:
            return False
        else:
            request.environ["static_path"] = path
            return True


def gensecret(length: int) -> str:
    symbols = string.ascii_letters + string.digits
    return "".join([secrets.choice(symbols) for i in range(length)])


def datetime_to_unix(dt: datetime) -> int:
    return timegm(dt.timetuple())


origin_pattern = re.compile(r"^(https?)://(\*\.)?([\w\-\.]{3,})(:\d{2,5})?/?$")


def parse_origin(url: str) -> tuple[bool, str, str, str]:
    m = origin_pattern.match(url)
    if m is None:
        raise ValueError("Invalid origin.")
    scheme, wildcard, domain, port = m[1], m[2], m[3], m[4]
    domain = domain.rstrip(".")
    is_wildcard = wildcard is not None
    if is_wildcard:
        domain = wildcard + domain
    return is_wildcard, scheme, domain, port


@cache
def get_text_direction(code: str) -> Literal["ltr", "rtl"]:
    try:
        locale = Locale.parse(code, sep="-")
    except UnknownLocaleError:
        return "ltr"
    assert locale.text_direction in ("ltr", "rtl")
    return locale.text_direction


def set_output_buffering(
    request: Request, response: Response, value: bool | None, *, strict: bool = False
) -> None:
    from .component import PyramidComponent

    if value is None:
        return

    opts = PyramidComponent.current().options
    default = opts["response_buffering"]
    if value == default:
        return

    x_accel_buffering = opts["x_accel_buffering"]
    if x_accel_buffering:
        response.headers["X-Accel-Buffering"] = "yes" if value else "no"
    elif strict:
        raise RuntimeError("Failed to set output buffering")


def restart_delayed(delay: int = 5) -> None:
    try:
        import uwsgi  # ty: ignore[import-not-found]
    except ImportError:
        uwsgi = None

    if uwsgi:
        impl = uwsgi.reload
    else:
        import hupper

        if hupper.is_active():
            impl = hupper.get_reloader().trigger_reload
        else:
            raise NotImplementedError

    def target() -> None:
        logger.info("Reloading in %d seconds...", delay)
        sleep(delay)
        impl()

    thr = Thread(target=target, daemon=False)
    thr.start()
