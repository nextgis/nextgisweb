from typing import Annotated

from msgspec import Meta

from nextgisweb.lib.apitype import ContentType

from nextgisweb.pyramid.tomb import (
    ArchiveStreamResponse,
    Configurator,
    FileResponse,
    HTTPNotFound,
    Request,
    Response,
)
from nextgisweb.resource import ResourceScope

from .component import SVGMarkerLibraryComponent
from .model import SVGMarkerLibrary


def file_download(
    resource,
    request: Request,
    name: Annotated[str, Meta(description="Marker name")],
) -> Annotated[Response, ContentType("image/svg+xml")]:
    """Download marker SVG file

    :returns: SVG marker file content"""
    request.resource_permission(ResourceScope.read)

    if (svg_marker := resource.find_svg_marker(name)) is None:
        raise HTTPNotFound()
    return FileResponse(svg_marker.path, content_type="image/svg+xml", request=request)


def export(resource, request: Request) -> Annotated[Response, ContentType("application/zip")]:
    """Export library as ZIP archive

    :returns: ZIP archive containing SVG marker library files"""
    request.resource_permission(ResourceScope.read)

    return ArchiveStreamResponse(
        ((f.path, f"{f.name}.svg") for f in resource.files),
        filename=f"{resource.id}.zip",
        request=request,
    )


def setup_pyramid(comp: SVGMarkerLibraryComponent, config: Configurator):
    config.add_view(
        file_download,
        route_name="resource.file_download",
        context=SVGMarkerLibrary,
        request_method="GET",
    )

    config.add_view(
        export,
        route_name="resource.export",
        context=SVGMarkerLibrary,
        request_method="GET",
    )
