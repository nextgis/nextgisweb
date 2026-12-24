from collections.abc import Iterable
from pathlib import Path
from zipfile import ZIP_STORED

from zipstream import ZipStream

__all__ = [
    "zip_stream",
]


def zip_stream(
    data: Iterable[str | Path | tuple[str | Path, str] | tuple[bytes, str]],
    *,
    compression: int = ZIP_STORED,
) -> Iterable[bytes]:
    zs = ZipStream(compress_type=compression)
    for item in data:
        if isinstance(item, tuple):
            idata, arcname = item
            if isinstance(idata, bytes):
                zs.add(idata, arcname)
            else:
                zs.add_path(idata, arcname)
        else:
            zs.add_path(item)
    return iter(zs)  # hide __len__ from pyramid
