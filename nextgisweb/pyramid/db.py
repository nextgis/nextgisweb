from collections.abc import Callable

import transaction
from pyramid.registry import Registry

from nextgisweb.env import DBSession

from .tomb import Request, Response


def tween_factory(
    handler: Callable[[Request], Response], registry: Registry
) -> Callable[[Request], Response]:
    skip_tm_path_info = (
        "/static/",
        "/favicon.ico",
        "/api/component/pyramid/route",
    )

    def activate_hook(request: Request) -> bool:
        return not request.path_info.startswith(skip_tm_path_info)

    def tween(request: Request) -> Response:
        if not activate_hook(request):
            return handler(request)

        manager = transaction.manager
        manager.begin()
        try:
            response = handler(request)
            manager.commit()
        except Exception:
            manager.abort()
            raise
        finally:
            DBSession.remove()
        return response

    return tween
