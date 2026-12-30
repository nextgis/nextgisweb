from msgspec import Struct

from nextgisweb.pyramid import client_setting
from nextgisweb.pyramid.tomb import Request

from .component import Viewport3DComponent


@client_setting("showOnPreview")
def cs_show_on_preview(comp: Viewport3DComponent, request: Request) -> bool:
    return comp.options["show_on_preview"]


class TerrainClientSetting(Struct, kw_only=True):
    url: str
    copyright_text: str | None
    copyright_url: str | None


@client_setting("terrain")
def cs_terrain(comp: Viewport3DComponent, request: Request) -> TerrainClientSetting | None:
    opts = comp.options.with_prefix("terrain")
    if not opts["enabled"]:
        return None
    return TerrainClientSetting(
        url=opts["url"],
        copyright_text=opts["copyright_text"],
        copyright_url=opts["copyright_url"],
    )
