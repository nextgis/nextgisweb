from collections.abc import Iterable

import sqlalchemy as sa

from nextgisweb.env import DBSession, gettext

from nextgisweb.gui import react_renderer
from nextgisweb.pyramid.tomb import Configurator, Request
from nextgisweb.pyramid.view import template_include_hook

from ..component import ResourceComponent
from ..model import Resource
from .base import ResourceFavorite
from .model import ResourceFavoriteModel


@template_include_hook()
def template_include(comp: ResourceComponent) -> Iterable[str]:
    return ("nextgisweb:resource/template/favorite.mako",)


@react_renderer("@nextgisweb/resource/favorite/FavoritePage")
def page(request: Request) -> dict:
    return {"title": gettext("Favorites")}


def config_value(request: Request) -> dict | None:
    if (
        (matched_route := request.matched_route) is None
        or (route := matched_route.name) is None
        or (request.authenticated_userid is None)
        or (context := getattr(request, "context", None)) is None
        or not isinstance(context, Resource)
    ):
        return None

    for v in ResourceFavorite.registry.values():
        if v.route == route:
            break
    else:
        return None

    current = DBSession.execute(
        sa.select(ResourceFavoriteModel.id).filter_by(
            resource_id=context.id,
            user_id=request.user.id,
            component=v.component,
            kind=v.kind,
        )
    ).scalar()

    return {
        "identity": v.identity,
        "resource": {"id": context.id},
        "current": current,
    }


def setup_pyramid(comp: ResourceComponent, config: Configurator) -> None:
    config.add_route(
        "resource.favorite.page",
        "/resource/favorite/",
        get=page,
    )
