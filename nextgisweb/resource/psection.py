from collections.abc import Callable, Iterator

from msgspec import Struct

from nextgisweb.jsrealm import jsentry


class PageSection(Struct, kw_only=True):
    jsentry: str
    order: int
    callback: Callable | None = None


class PageSections:
    def __init__(self, name: str) -> None:
        self._items = []
        self._name = name

    def __iter__(self) -> Iterator[PageSection]:
        items = list(self._items)
        items.sort(key=lambda itm: itm.order)
        return items.__iter__()

    def __call__(self, module: str, *, order: int = 0) -> Callable:
        jse = jsentry(module, depth=1)

        def _wrapper(func: Callable | None) -> None:
            s = PageSection(jsentry=jse, order=order)
            s.callback = func
            self._items.append(s)

        return _wrapper
