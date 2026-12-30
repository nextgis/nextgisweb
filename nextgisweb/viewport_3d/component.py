from nextgisweb.env import Component, gettext
from nextgisweb.lib.config import Option

from nextgisweb.pyramid.tomb import Configurator
from nextgisweb.webmap.option import ToolCategory, WebMapOption


class Viewport3DOption(WebMapOption):
    name = "enabled"
    label = gettext("Enable 3D mode")
    category = ToolCategory


class Viewport3DInitialOption(WebMapOption):
    name = "initial"
    label = gettext("Open map in 3D")
    category = ToolCategory
    order = 1


class Viewport3DComponent(Component):
    def initialize(self) -> None:
        super().initialize()
        if self.options["terrain.enabled"] and not self.options["terrain.url"]:
            raise ValueError(
                "Option 'viewport_3d.terrain.url' is required when terrain is enabled."
            )

    def setup_pyramid(self, config: Configurator) -> None:
        from . import view  # noqa: F401

    option_annotations = (
        Option("show_on_preview", bool, default=True, doc="Show the 3D button in map previews"),
        Option("terrain.enabled", bool, default=False, doc="Enable terrain on the 3D globe"),
        Option("terrain.url", str, default=None, doc="Terrarium tile URL template (EPSG:3857)"),
        Option("terrain.copyright_text", str, default=None, doc="Terrain data attribution text"),
        Option("terrain.copyright_url", str, default=None, doc="Terrain data attribution URL"),
    )
