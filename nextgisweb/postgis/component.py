from datetime import timedelta

from nextgisweb.env import Component
from nextgisweb.lib.config import Option


class PostgisComponent(Component):
    def initialize(self):
        super().initialize()
        self._engine = dict()

    def dispose_engines(self):
        for engine in self._engine.values():
            engine.dispose()
        self._engine.clear()

    def setup_pyramid(self, config):
        from . import api, view

        api.setup_pyramid(self, config)
        view.setup_pyramid(self, config)

    option_annotations = (
        Option("connect_timeout", timedelta, default=timedelta(seconds=15)),
        Option("statement_timeout", timedelta, default=timedelta(seconds=15)),
    )
