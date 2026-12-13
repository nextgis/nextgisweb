from collections.abc import Iterator

from nextgisweb.env import gettext

from nextgisweb.core.exception import ValidationError
from nextgisweb.render.tile_fetcher import TileFetcher

from .component import TMSClientComponent
from .util import SCHEME, quad_key, split_url_query, toggle_tms_xyz_y


def get_tiles(
    connection,
    layer_name: str | None,
    zoom: int,
    xmin: int,
    xmax: int,
    ymin: int,
    ymax: int,
) -> Iterator[tuple[tuple[int, int], bytes | None]]:
    """Fetch a TMS layer tile range and yield ``(position, data)`` pairs."""
    url_template = connection.url_template
    if "{layer}" in url_template:
        if not layer_name:
            raise ValidationError(message=gettext("Layer name required."))
        url_template = url_template.replace("{layer}", layer_name)

    scheme = connection.scheme
    base_query = connection.query_params

    def url_builder(xtile: int, ytile: int) -> tuple[str, dict]:
        y = toggle_tms_xyz_y(zoom, ytile) if scheme == SCHEME.TMS else ytile
        url = url_template.format(x=xtile, y=y, z=zoom, q=quad_key(xtile, y, zoom))
        url, add_query = split_url_query(url)
        return url, {**base_query, **add_query}

    comp = TMSClientComponent.current()
    req_kw: dict = {
        "timeout": comp.options["timeout"].total_seconds(),
        "headers": dict(comp.headers),
    }
    if connection.username:
        # httpx can't encode a None password, send an empty one instead
        req_kw["auth"] = (connection.username, connection.password or "")
    if connection.referer:
        req_kw["headers"]["Referer"] = connection.referer

    yield from TileFetcher.instance().fetch_tiles(
        url_builder,
        xmin=xmin,
        xmax=xmax,
        ymin=ymin,
        ymax=ymax,
        insecure=connection.insecure,
        req_kw=req_kw,
    )
