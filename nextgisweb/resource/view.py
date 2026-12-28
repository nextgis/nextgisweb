from dataclasses import dataclass
from typing import Annotated, Any

import zope.event
import zope.event.classhandler
from msgspec import Meta
from sqlalchemy.exc import NoResultFound
from sqlalchemy.orm import joinedload, with_polymorphic

from nextgisweb.env import DBSession, gettext

from nextgisweb.auth import OnUserLogin
from nextgisweb.core.exception import InsufficientPermissions
from nextgisweb.gui import react_renderer
from nextgisweb.jsrealm import jsentry
from nextgisweb.pyramid import JSONType, PyramidComponent
from nextgisweb.pyramid.breadcrumb import Breadcrumb
from nextgisweb.pyramid.tomb import Configurator, HTTPFound, Request, Response
from nextgisweb.pyramid.tomb.config import ConfiguratorRouteHelper
from nextgisweb.resource import Permission

from .component import ResourceComponent
from .exception import ResourceNotFound
from .extaccess import ExternalAccessLink
from .interface import IResourceBase
from .model import Resource, ResourceID, resource_registry
from .permission import Scope
from .psection import PageSections
from .scope import ResourceScope

RESOURCE_FILTER_JSENTRY = jsentry("@nextgisweb/resource/resources-filter")


class ResourceFactory:
    def __init__(
        self, *, key: str = "id", context: type[Resource] | type[IResourceBase] | None = None
    ) -> None:
        self.key = key
        self.context = context

    def __call__(self, request: Request) -> Resource:
        # First, load base class resource
        res_id = request.path_param[self.key]
        try:
            (res_cls,) = DBSession.query(Resource.cls).where(Resource.id == res_id).one()
        except NoResultFound:
            raise ResourceNotFound(res_id)

        polymorphic = with_polymorphic(Resource, [resource_registry[res_cls]])
        obj = (
            DBSession.query(polymorphic)
            .options(
                joinedload(polymorphic.owner_user),
                joinedload(polymorphic.parent),
            )
            .where(polymorphic.id == res_id)
            .one()
        )

        if context := self.context:
            if issubclass(context, Resource):
                if not isinstance(obj, context):
                    raise ResourceNotFound(res_id)
            elif issubclass(context, IResourceBase):
                if not context.providedBy(obj):
                    raise ResourceNotFound(res_id)
            else:
                raise NotImplementedError

        request.audit_context(res_cls, res_id)

        return obj

    @property
    def annotations(self) -> dict:
        if context := self.context:
            if issubclass(context, Resource):
                description = f"{context.cls_display_name} resource ID"
            elif issubclass(context, IResourceBase):
                description = f"ID of resource providing {context.__name__} interface"
            else:
                raise NotImplementedError
            tdef = Annotated[ResourceID, Meta(description=description)]
        else:
            tdef = ResourceID
        return {self.key: tdef}


resource_factory = ResourceFactory()


@Breadcrumb.register
def resource_breadcrumb(obj: Any, request: Request) -> tuple[Breadcrumb, Any] | None:
    if isinstance(obj, Resource):
        return (
            Breadcrumb(
                label=obj.display_name,
                link=request.route_url("resource.show", id=obj.id),
                icon=obj.icon(),
            ),
            obj.parent,
        )


@react_renderer("@nextgisweb/resource/page/show")
def show(context: Resource, request: Request) -> dict:
    request.resource_permission(ResourceScope.read)

    sections = []
    for section in resource_sections:
        assert section.callback is not None
        if not (ctx := section.callback(context, request=request)):
            continue
        if not isinstance(ctx, dict):
            ctx = {}
        sections.append({"module": section.jsentry, "props": ctx})

    props = {"resourceId": context.id, "sectionsConfig": sections}
    return {
        "props": props,
        "obj": context,
    }


def root(request: Request) -> Response:
    return HTTPFound(request.route_url("resource.show", id=0))


@react_renderer("@nextgisweb/resource/page/search")
def search_page(request: Request) -> dict:
    return {
        "title": gettext("Resource search"),
        "hide_resource_filter": True,
        "maxwidth": True,
        "maxheight": True,
    }


@react_renderer("@nextgisweb/resource/json-view")
def json_view(context: Resource, request: Request) -> dict:
    request.resource_permission(ResourceScope.read)
    return {
        "props": {"id": context.id},
        "title": gettext("JSON view"),
        "obj": context,
        "maxheight": True,
    }


@react_renderer("@nextgisweb/resource/effective-permissions")
def effective_permisssions(context: Resource, request: Request) -> dict:
    request.resource_permission(ResourceScope.read)
    return {
        "props": {"resourceId": context.id},
        "title": gettext("User permissions"),
        "obj": context,
    }


# TODO: Move to API
def schema(request: Request) -> JSONType:
    tr = request.translate

    return {
        "resources": {
            identity: {
                "identity": identity,
                "label": tr(cls.cls_display_name),
                "scopes": list(cls.scope.keys()),
            }
            for identity, cls in resource_registry.items()
        },
        "scopes": {
            identity: {
                "identity": identity,
                "permissions": {p.name: {"label": tr(p.label)} for p in scp.permissions},
                "label": tr(scp.label),
            }
            for identity, scp in Scope.registry.items()
        },
    }


@dataclass
class OnResourceCreateView:
    cls: str
    parent: Resource


@react_renderer("@nextgisweb/resource/composite")
def create(context: Resource, request: Request, *, cls: str) -> dict:
    request.resource_permission(ResourceScope.manage_children)

    zope.event.notify(OnResourceCreateView(cls=cls, parent=context))
    setup = {"operation": "create", "cls": cls, "parent": context.id}
    return {
        "props": {"setup": setup},
        "obj": context,
        "title": gettext("Create resource"),
        "maxheight": True,
    }


@react_renderer("@nextgisweb/resource/composite")
def update(context: Resource, request: Request) -> dict:
    request.resource_permission(ResourceScope.update)
    setup = {"operation": "update", "id": context.id}
    return {
        "props": {"setup": setup},
        "obj": context,
        "title": gettext("Update resource"),
        "maxheight": True,
    }


@react_renderer("@nextgisweb/resource/delete-page")
def delete(context: Resource, request: Request) -> dict:
    request.resource_permission(ResourceScope.read)
    props: dict[str, object] = {"resources": [context.id]}
    if (parent := context.parent) is not None:
        props["navigateToId"] = parent.id
    return {
        # Delete page is universal for multiple resources deletion which is why resources is an array
        "props": props,
        "title": gettext("Delete resource"),
        "obj": context,
        "maxheight": True,
    }


@react_renderer("@nextgisweb/resource/export-settings")
def resource_export(request: Request) -> dict:
    request.require_administrator()
    return {
        "title": gettext("Resource export"),
    }


# Sections

resource_sections = PageSections("resource_section")


@resource_sections("@nextgisweb/resource/resource-section/main", order=-100)
def resource_section_main(obj: Resource, **kwargs) -> dict:
    return {"resourceId": obj.id}


@resource_sections("@nextgisweb/resource/resource-section/children", order=-50)
def resource_section_children(obj: Resource, **kwargs) -> dict:
    return {"resourceId": obj.id}


@resource_sections("@nextgisweb/resource/resource-section/description", order=-60)
def resource_section_description(obj: Resource, **kwargs) -> bool:
    return bool(obj.description)


@resource_sections("@nextgisweb/resource/resource-section/external-access")
def resource_section_external_access(obj: Resource, *, request: Request, **kwargs) -> dict | None:
    tr = request.translate

    external_docs_links = request.env.component(PyramidComponent).options[
        "nextgis_external_docs_links"
    ]
    links = []
    for link in ExternalAccessLink.registry:
        if itm := link.factory(obj, request):
            links.append(
                {
                    "title": tr(itm.title),
                    "help": tr(itm.help) if itm.help else None,
                    "docsUrl": itm.docs_url if external_docs_links else None,
                    "url": itm.url,
                }
            )
    return {"links": links} if len(links) > 0 else None


def setup_pyramid(comp: ResourceComponent, config: Configurator) -> None:
    def resource_permission(
        request: Request, permission: Permission, resource: Resource | None = None
    ) -> None:
        if resource is None:
            resource = request.context

        if not resource.has_permission(permission, request.user):
            raise InsufficientPermissions(
                message=gettext("Insufficient '%s' permission in scope '%s' on resource id = %d.")
                % (permission.name, permission.scope.identity, resource.id),
                data={
                    "resource": {"id": resource.id},
                    "permission": permission.name,
                    "scope": permission.scope.identity,
                },
            )

    config.add_request_method(resource_permission, "resource_permission")

    def _route(route_name: str, route_path: str, **kwargs) -> ConfiguratorRouteHelper:
        return config.add_route(
            "resource." + route_name,
            "/resource/" + route_path,
            **kwargs,
        )

    def _resource_route(route_name: str, route_path: str, **kwargs) -> ConfiguratorRouteHelper:
        return _route(
            route_name,
            route_path,
            factory=resource_factory,
            **kwargs,
        )

    _route("schema", "schema", get=schema)
    _route("root", "", get=root)
    _route("search.page", "search", get=search_page)

    _resource_route("show", r"{id:uint}", get=show)
    _resource_route("json", r"{id:uint}/json", get=json_view)
    _resource_route("effective_permissions", r"{id:uint}/permissions", get=effective_permisssions)
    _resource_route("export.page", r"{id:uint}/export", request_method="GET")

    config.add_route(
        "resource.control_panel.resource_export",
        "/control-panel/resource-export",
        get=resource_export,
    )

    # CRUD

    _resource_route("create", r"{id:uint}/create", get=create)
    _resource_route("update", r"{id:uint}/update", get=update)
    _resource_route("delete", r"{id:uint}/delete", get=delete)

    # Actions

    if comp.options["home.enabled"]:
        from .home import on_user_login

        zope.event.classhandler.handler(OnUserLogin)(on_user_login)

    from .favorite import view as favorite_view

    favorite_view.setup_pyramid(comp, config)
