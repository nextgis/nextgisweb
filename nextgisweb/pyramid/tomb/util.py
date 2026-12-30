import re
from collections.abc import Callable
from inspect import isclass
from sys import _getframe
from typing import Any

from msgspec import Struct

from nextgisweb.lib.apitype import ContentType

ROUTE_PATTERN = {
    "str": None,
    "any": r".*",
    "int": r"-?[0-9]+",
    "uint": r"[0-9]+",
}

ROUTE_RE = re.compile(
    r"\{(?P<k>\w+)(?:\:(?P<t>(?:" + "|".join(ROUTE_PATTERN.keys()) + r")))?(?:\:(?P<r>.+?))?\}"
)


def push_stacklevel(kwargs: Any, push: bool, ainfo: bool = False) -> int:
    result = kwargs.pop("stacklevel", 0) + 1
    if push:
        kwargs["stacklevel"] = result
    if ainfo:
        frame = _getframe(result + 1)
        kwargs["_info"] = (frame.f_globals["__file__"], frame.f_lineno, "", "")
    return result


def is_json_type(t: type) -> bool:
    if isclass(t) and issubclass(t, Struct):
        return True

    if ContentType.JSON in getattr(t, "__metadata__", ()):
        return True

    return False


class ContextRequestViewMapper:
    """No-op view mapper that forces (context, request) calling convention for views."""

    def __init__(self, **kwargs) -> None:
        pass

    def __call__[T: Callable](self, view: T) -> T:
        return view
