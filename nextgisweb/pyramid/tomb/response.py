import os.path
from collections.abc import Iterable
from mimetypes import guess_type
from pathlib import Path
from zipfile import ZIP_DEFLATED

from pyramid.httpexceptions import HTTPNotFound
from pyramid.response import FileIter as FileIter  # Reexport for future extension
from pyramid.response import FileResponse
from pyramid.response import Response as Response  # Reexport for future extension

from nextgisweb.lib.ziphelper import zip_stream

from .request import Request


class StaticFileResponse(FileResponse):
    def __init__(self, filename: str, *, cache: bool = True, request: Request) -> None:
        from nextgisweb.pyramid import PyramidComponent

        content_type, _ = guess_type(filename)

        found_encoding = None
        if (
            (pref := request.env.component(PyramidComponent).options["compression.algorithms"])
            and (aenc := request.accept_encoding)
            and (match := aenc.best_match(pref))
        ):
            try_filename = filename + "." + match
            if os.path.isfile(try_filename):
                filename = try_filename
                found_encoding = match

        if found_encoding is None and not os.path.isfile(filename):
            raise HTTPNotFound()

        super().__init__(
            filename,
            content_type=content_type,
            cache_max_age=3600 if cache else None,
            request=request,
        )

        if found_encoding:
            self.headers["Content-Encoding"] = found_encoding

        self.headers["Vary"] = "Accept-Encoding"


class UnsafeFileResponse(FileResponse):
    def __init__(self, source: Path | str, *, request: Request | None = None, **kwargs) -> None:
        super().__init__(source, request=request, **kwargs)
        self.headers["Content-Security-Policy"] = "sandbox"


class ArchiveStreamResponse(Response):
    def __init__(
        self,
        data: Iterable[tuple[str | Path, str]],
        *,
        filename: str | None = None,
        request: Request,
    ) -> None:
        zs = zip_stream(data, compression=ZIP_DEFLATED)
        kw = {}
        if filename is not None:
            kw["content_disposition"] = f'attachment; filename="{filename}"'
        super().__init__(
            app_iter=zs,
            content_type="application/zip",
            request=request,
            **kw,
        )
