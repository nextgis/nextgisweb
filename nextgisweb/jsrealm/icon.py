from typing import ClassVar, Self

from msgspec import Struct

from nextgisweb.env.package import pkginfo
from nextgisweb.lib.imptool import module_from_stack

COLLECTIONS = frozenset({"material", "mdi"})


class Icon(Struct, frozen=True):
    registry: ClassVar[set[Self]] = set()

    collection: str
    glyph: str
    variant: str | None


def icon(
    name: str,
    *,
    variant: str | None = None,
    depth: int = 0,
    cident: str | None = None,
) -> str:
    parts = name.split("/", maxsplit=1)
    if parts[0] in COLLECTIONS:
        collection, glyph = parts
    else:
        if cident is None:
            py_module = module_from_stack(depth, skip=(__name__,))
            cident = pkginfo.component_by_module(py_module, required=True)
        collection = cident
        glyph = name

    assert collection is not None
    assert glyph is not None

    Icon.registry.add(Icon(collection, glyph, variant))

    # Icon ID generation must match TS implementation in @nextgisweb/jsrealm/prepare!
    return f"{collection}-{glyph.replace('/', '-')}" + (f"-{variant}" if variant else "")
