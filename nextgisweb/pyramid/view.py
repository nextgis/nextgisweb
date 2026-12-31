import os
import os.path
from base64 import b64decode
from collections.abc import Generator, Iterable
from datetime import timedelta
from functools import cache
from hashlib import md5
from pathlib import Path
from time import sleep
from typing import Protocol

from babel import Locale
from babel.core import UnknownLocaleError
from markupsafe import Markup
from msgspec import Struct
from psutil import Process
from pyramid.events import BeforeRender
from sqlalchemy import text
from sqlalchemy.exc import NoResultFound

from nextgisweb.env import Base, Component, DBSession, gettext, inject
from nextgisweb.env.hook import ComponentHook, ComponentHookProtocol
from nextgisweb.env.package import Package, pkginfo
from nextgisweb.lib.apitype import JSONType
from nextgisweb.lib.datetime import utcnow_naive
from nextgisweb.lib.i18n import trstr_factory
from nextgisweb.lib.json import dumpb
from nextgisweb.lib.logging import logger
from nextgisweb.lib.safehtml import URL_PATTERN

from nextgisweb.core import CoreComponent, SupportUrl
from nextgisweb.core.exception import ForbiddenError, NotConfigured, UserException
from nextgisweb.core.sys_info import sys_info_hook
from nextgisweb.gui import react_renderer
from nextgisweb.jsrealm import jsentry

from . import exception, permission, renderer
from .client import client_setting
from .component import CompanyLogo, CompanyUrl, HelpPageUrl, PyramidComponent
from .exception import ErrorHandler
from .openapi import openapi
from .session import WebSession
from .tomb import (
    Configurator,
    FileResponse,
    HTTPFound,
    HTTPNoContent,
    HTTPNotFound,
    Request,
    Response,
    StaticFileResponse,
)
from .uacompat import FAMILIES, Family
from .uacompat import parse_header as ua_parse_header
from .util import StaticMap, StaticSourcePredicate, set_output_buffering, viewargs

ICON_JSENTRY = jsentry("@nextgisweb/pyramid/icon")
UPDATE_JSENTRY = jsentry("@nextgisweb/pyramid/update")
LAYOUT_JSENTRY = jsentry("@nextgisweb/pyramid/layout")


class ModelFactory[T: Base]:
    def __init__(self, context: type[T], *, key: str = "id", tdef: type = int) -> None:
        self.key = key
        self.tdef = tdef
        self.context = context

    def __call__(self, request: Request) -> T:
        model_id = request.path_param[self.key]
        try:
            obj = self.context.filter_by(id=model_id).one()
        except NoResultFound:
            raise HTTPNotFound
        return obj

    @property
    def annotations(self) -> dict[str, type]:
        return {self.key: self.tdef}


class TemplateIncludeProtocol(ComponentHookProtocol, Protocol):
    def __call__[C: Component](self, comp: C) -> Iterable[str]: ...


template_include_hook = ComponentHook[TemplateIncludeProtocol]("template_include_hook")


@template_include_hook()
def template_include(comp: PyramidComponent) -> Iterable[str]:
    return ("nextgisweb:pyramid/template/update.mako",)


@inject()
def static_view(
    request: Request, skey: str, *, comp: PyramidComponent = inject.arg()
) -> StaticFileResponse:
    static_path = request.environ["static_path"]
    cache = skey == comp.static_key
    return StaticFileResponse(str(static_path), cache=cache, request=request)


@inject()
def asset_favicon(request: Request, *, pyramid: PyramidComponent = inject.arg()) -> FileResponse:
    fn_favicon = pyramid.options["favicon"]
    if os.path.isfile(fn_favicon):
        return FileResponse(fn_favicon, request=request, content_type="image/x-icon")
    else:
        raise HTTPNotFound()


@inject()
def asset_css(
    request: Request, *, ckey: str | None = None, core: CoreComponent = inject.arg()
) -> Response:
    response = Response(
        core.settings_get("pyramid", "custom_css", ""),
        content_type="text/css",
        charset="utf-8",
    )

    if ckey == core.settings_get("pyramid", "custom_css.ckey"):
        response.cache_control.public = True
        response.cache_control.max_age = 86400

    return response


@inject()
def asset_hlogo(
    request: Request, *, ckey: str | None = None, core: CoreComponent = inject.arg()
) -> Response:
    if (data := core.settings_get("pyramid", "logo", None)) is None:
        raise HTTPNotFound()
    mime_type, file = data
    response = Response(b64decode(file), content_type=mime_type)

    if ckey and ckey == core.settings_get("pyramid", "logo.ckey"):
        response.cache_control.public = True
        response.cache_control.max_age = 86400

    return response


@inject()
def asset_blogo(
    request: Request,
    *,
    ckey: str | None = None,
    core: CoreComponent = inject.arg(),
    company_logo: CompanyLogo = inject.arg(),
) -> Response:
    if (view := company_logo()) is None:
        raise HTTPNotFound()

    response = view(request)

    if ckey and ckey == core.settings_get("pyramid", "company_logo.ckey"):
        response.cache_control.public = True
        response.cache_control.max_age = 86400

    return response


def home(request: Request) -> Response:
    home_path = request.env.component(CoreComponent).settings_get("pyramid", "home_path", None)

    if home_path is not None:
        if home_path.lower().startswith(("http://", "https://")):
            url = home_path
        elif home_path.startswith("/"):
            url = request.application_url + home_path
        else:
            url = request.application_url + "/" + home_path
        return HTTPFound(url)
    else:
        return HTTPFound(location=request.route_url("resource.show", id=0))


def contact_administrator_redirect(request: Request) -> Response:
    if nbase := request.env.component(CoreComponent).options["contact_administrator_url"]:
        location = nbase.format(instance_id=request.env.component(CoreComponent).instance_id)
        raise HTTPFound(location=location)
    else:
        raise HTTPNotFound()


def openapi_json(request: Request) -> JSONType:
    return openapi(request.registry.introspector)


@inject()
def openapi_json_test(request: Request, *, core: CoreComponent = inject.arg()) -> JSONType:
    if not core.debug:
        raise HTTPNotFound()

    from .test.test_openapi import config

    return openapi(config.registry.introspector, prefix="/")


@react_renderer("@nextgisweb/pyramid/swagger-ui")
def swagger(request: Request) -> dict:
    return {
        "title": gettext("OpenAPI documentation"),
        "props": {"url": request.route_url("pyramid.openapi_json")},
    }


@react_renderer("@nextgisweb/pyramid/control-panel")
@inject()
def control_panel(request: Request, *, comp: PyramidComponent = inject.arg()) -> dict:
    if not request.user.is_administrator and len(request.user.effective_permissions) == 0:
        raise ForbiddenError
    return {
        "title": gettext("Control panel"),
    }


def locale(request: Request, locale: str) -> Response:
    @request.add_response_callback
    def callback(request: Request, response: Response) -> None:
        response.set_cookie("ngw_slg", locale, **WebSession.cookie_settings(request))

    return HTTPFound(location=request.GET.get("next", request.application_url))


@react_renderer("@nextgisweb/pyramid/system-info")
def sysinfo(request: Request) -> dict:
    request.require_administrator()
    tr = request.translate

    def _package(pobj: Package) -> dict:
        pdescription = pobj.metadata.get("Summary")
        if not pdescription or pdescription == "UNKNOWN":
            pdescription = pobj.name
        pcommit = pobj.commit
        if pcommit and pobj.dirty:
            pcommit += "+"
        return {
            "name": pobj.name,
            "description": pdescription,
            "version": pobj.version,
            "commit": pcommit,
        }

    packages = [_package(pobj) for pobj in request.env.packages.values()]
    packages.sort(key=lambda o: "" if o["name"] == "nextgisweb" else o["name"])

    platform = []
    for comp, func in sys_info_hook:
        platform.extend((tr(k), tr(v)) for k, v in func(comp))

    def _browser_support(fid: str, fam: Family) -> tuple[str, int]:
        min_ver = request.env.component(PyramidComponent).options[f"uacompat.{fid}"]
        return (fam.alias, min_ver)

    ua_parsed = ua_parse_header(ua_header) if (ua_header := request.user_agent) else None
    browser = {
        "support": [_browser_support(fid, fam) for fid, fam in FAMILIES.items()],
        "current": (FAMILIES[ua_parsed[0]].alias, ua_parsed[1]) if ua_parsed else None,
    }

    return {
        "title": gettext("System information"),
        "props": {"packages": packages, "platform": platform, "browser": browser},
    }


@react_renderer("@nextgisweb/pyramid/fonts")
def fonts(request: Request) -> dict:
    request.require_administrator()
    return {
        "title": gettext("Font management"),
    }


@react_renderer("@nextgisweb/pyramid/storage-summary")
def storage(request: Request) -> dict:
    request.require_administrator()

    if not request.env.component(CoreComponent).options["storage.enabled"]:
        raise NotConfigured

    return {
        "title": gettext("Storage"),
    }


@react_renderer("@nextgisweb/pyramid/backup-browse")
def backup_browse(request: Request) -> dict:
    if not request.env.component(PyramidComponent).options["backup.download"]:
        raise HTTPNotFound()

    request.require_administrator()
    items = request.env.component(CoreComponent).get_backups()

    return {
        "title": gettext("Backups"),
        "props": {"items": items},
    }


@inject()
def backup_download(
    request: Request,
    filename: str,
    *,
    comp: PyramidComponent = inject.arg(),
    core: CoreComponent = inject.arg(),
) -> FileResponse:
    if not comp.options["backup.download"]:
        raise HTTPNotFound()

    request.require_administrator()

    fn = core.backup_filename(filename)
    return FileResponse(fn)


@react_renderer("@nextgisweb/pyramid/cors-settings")
def cors(request: Request) -> dict:
    request.user.require_permission(any, *permission.cors)
    return {
        "title": gettext("Cross-origin resource sharing (CORS)"),
        "props": {"readonly": not request.user.has_permission(permission.cors_manage)},
    }


@react_renderer("@nextgisweb/pyramid/custom-css-form")
def custom_css(request: Request) -> dict:
    request.require_administrator()
    return {
        "title": gettext("Custom CSS"),
    }


@react_renderer("@nextgisweb/pyramid/logo-form")
def cp_logo(request: Request) -> dict:
    request.require_administrator()
    return {
        "title": gettext("Custom logo"),
    }


@react_renderer("@nextgisweb/pyramid/system-name-form")
def system_name(request: Request) -> dict:
    request.require_administrator()
    return {
        "title": gettext("Web GIS name"),
    }


@react_renderer("@nextgisweb/pyramid/home-path")
def home_path(request: Request) -> dict:
    request.require_administrator()
    return {
        "title": gettext("Home path"),
    }


@react_renderer("@nextgisweb/pyramid/metrics")
def metrics(request: Request) -> dict:
    request.require_administrator()
    return {
        "title": gettext("Metrics and analytics"),
    }


def test_request(request: Request) -> Response:
    return HTTPNoContent()  # Just do nothing if isn't mocked


def test_request_view(request: Request) -> Response:
    return test_request(request)


def test_exception_handled(request: Request) -> None:
    class HandledTestException(UserException):
        title = "Title"
        message = "Message"
        detail = "Detail"
        http_status_code = 418

    raise HandledTestException()


def test_exception_unhandled(request: Request) -> None:
    class UnhandledTestException(Exception):
        pass

    raise UnhandledTestException()


def test_exception_transaction(request: Request) -> None:
    request.user

    try:
        DBSession.execute(text("DO $$ BEGIN RAISE division_by_zero; END $$"))
    except Exception:
        pass

    DBSession.execute(text("SELECT 1"))


@viewargs(renderer="mako")
def test_exception_template(request: Request) -> dict:
    return {}


def test_timeout(request: Request) -> Response:
    duration = float(request.GET.get("t", "60"))
    interval = float(request.GET["i"]) if "i" in request.GET else None
    buffering = (request.GET["b"].lower() in ("true", "1", "yes")) if "b" in request.GET else None

    start = utcnow_naive()
    finish = start + timedelta(seconds=duration)

    def generator() -> Generator[bytes]:
        idx = 0
        while True:
            time_to_sleep = (finish - utcnow_naive()).total_seconds()
            if interval is not None:
                time_to_sleep = min(time_to_sleep, interval)
            if time_to_sleep < 0:
                break
            sleep(time_to_sleep)
            idx += 1
            current = utcnow_naive()
            elapsed = (current - start).total_seconds()
            line = "idx = {}, elapsed = {:.3f}, timestamp = {}".format(
                idx, elapsed, current.isoformat()
            )

            logger.warning("Timeout test: " + line)
            yield (line + "\n").encode("utf-8")

    resp = Response(app_iter=generator(), content_type="text/plain")
    set_output_buffering(request, resp, buffering, strict=True)
    return resp


@client_setting("urlSafePattern")
def cs_url_safe_pattern(comp: PyramidComponent, request: Request) -> str:
    return URL_PATTERN


@client_setting("support_url")
@inject()
def cs_support_url(
    comp: PyramidComponent,
    request: Request,
    *,
    support_url: SupportUrl = inject.arg(),
) -> str | None:
    return support_url()


@client_setting("help_page_url")
@inject()
def cs_help_page_url(
    comp: PyramidComponent,
    request: Request,
    *,
    help_page_url: HelpPageUrl = inject.arg(),
) -> str | None:
    return help_page_url()


@client_setting("contactAdministratorUrl")
def cs_contact_administrator_url(comp: PyramidComponent, request: Request) -> str | None:
    core = request.env.component(CoreComponent)
    base = core.options["contact_administrator_url"]
    return base.format(instance_id=core.instance_id) if base else None


class PyramidCompanyLogoClientSetting(Struct, kw_only=True):
    enabled: bool
    link: str | None
    ckey: str | None


@client_setting("company_logo")
@inject()
def cs_company_logo(
    comp: PyramidComponent,
    request: Request,
    *,
    company_url: CompanyUrl = inject.arg(),
    company_logo: CompanyLogo = inject.arg(),
) -> PyramidCompanyLogoClientSetting:
    return PyramidCompanyLogoClientSetting(
        enabled=company_logo() is not None,
        ckey=request.env.component(CoreComponent).settings_get("pyramid", "company_logo.ckey"),
        link=company_url(),
    )


class PyramidI18nClientSetting(Struct, kw_only=True, rename="camel"):
    class Language(Struct, kw_only=True, rename="camel"):
        code: str
        endonym: str

        @classmethod
        @cache
        def from_code(cls, code: str) -> "PyramidI18nClientSetting.Language":
            try:
                babel_locale = Locale.parse(code, sep="-")
            except UnknownLocaleError:
                endonym = code
            else:
                endonym = babel_locale.get_display_name()
                endonym = endonym.title() if endonym else code
            return cls(code=code, endonym=endonym)

    languages: list[Language]
    contribute_url: str | None


@client_setting("i18n")
def cs_i18n(comp: PyramidComponent, request: Request) -> PyramidI18nClientSetting:
    core = request.env.component(CoreComponent)
    return PyramidI18nClientSetting(
        languages=[
            PyramidI18nClientSetting.Language.from_code(language_code)
            for language_code in core.locale_available
        ],
        contribute_url=core.options["locale.contribute_url"],
    )


class PyramidStorageClientSetting(Struct, kw_only=True):
    enabled: bool
    limit: int | None


@client_setting("storage")
def cs_storage(comp: PyramidComponent, request: Request) -> PyramidStorageClientSetting:
    core = request.env.component(CoreComponent)
    return PyramidStorageClientSetting(
        enabled=core.options["storage.enabled"],
        limit=core.options["storage.limit"],
    )


class PyramidBackupClientSetting(Struct, kw_only=True):
    download: bool


@client_setting("backup")
def cs_backup(comp: PyramidComponent, request: Request) -> PyramidBackupClientSetting:
    return PyramidBackupClientSetting(
        download=comp.options["backup.download"],
    )


class PyramidLunkwillClientSetting(Struct, kw_only=True):
    enabled: bool
    hmux: bool


@client_setting("lunkwill")
def cs_lunkwill(comp: PyramidComponent, request: Request) -> PyramidLunkwillClientSetting:
    enabled = comp.options["lunkwill.enabled"]
    return PyramidLunkwillClientSetting(
        enabled=enabled,
        hmux=enabled and comp.options["lunkwill.hmux"],
    )


def setup_pyramid(comp: PyramidComponent, config: Configurator) -> None:
    env = comp.env
    core = comp.env.component(CoreComponent)

    # Session factory
    config.set_session_factory(WebSession)

    _setup_static(comp, config)
    config.add_tween(
        "nextgisweb.pyramid.db.tween_factory",
        over="MAIN",
    )

    # ERROR HANGLING

    from nextgisweb.auth import view as auth_view

    error_handlers: tuple[ErrorHandler, ...] = (
        exception.predicate_error_handler,
        auth_view.forbidden_error_handler,
        exception.default_error_handler,
    )

    def error_handler(*, exc: UserException, request: Request) -> Response | None:
        for handler in error_handlers:
            result = handler(exc=exc, request=request)
            if result is not None:
                return result

    env.register(ErrorHandler, error_handler)

    config.include(exception)
    comp.client_type(exception.ErrorResponse)

    # INTERNATIONALIZATION

    lg_default = core.locale_default
    lg_ordered = sorted(
        core.locale_available,
        key=lambda lg: (int(lg != lg_default), lg),
    )

    @config.set_locale_negotiator
    def locale_negotiator(request: Request) -> str:
        # The previous implementation used user and session attributes, but it
        # caused too much ploblems as the locale negotiator could be invoked
        # from an error handler to localize an error message.

        for ck in ("ngw_slg", "ngw_ulg"):
            if (lg := request.cookies.get(ck)) in lg_ordered:
                return lg

        return request.accept_language.lookup(
            lg_ordered,
            default=lg_ordered[0],
        )

    # RENDERERS

    config.add_renderer("json", renderer.JSON())
    config.add_renderer("msgspec", renderer.MsgSpec())
    _setup_pyramid_mako(comp, config)

    # OTHERS

    config.add_route("home", "/", client=False, get=home)

    config.add_route("pyramid.asset.favicon", "/favicon.ico", get=asset_favicon)
    config.add_route("pyramid.asset.css", "/pyramid/css", get=asset_css)
    config.add_route("pyramid.asset.hlogo", "/pyramid/mlogo", get=asset_hlogo)
    config.add_route("pyramid.asset.blogo", "/pyramid/blogo", get=asset_blogo)

    config.add_route(
        "pyramid.contact_administrator.redirect",
        "/redirect/contact-administrator",
        get=contact_administrator_redirect,
    )

    config.add_route(
        "pyramid.openapi_json",
        "/openapi.json",
        get=openapi_json,
    )

    config.add_route(
        "pyramid.openapi_json_test",
        "/test/openapi.json",
        get=openapi_json_test,
    )

    config.add_route(
        "pyramid.swagger",
        "/doc/api",
        get=swagger,
    )

    config.add_route(
        "pyramid.control_panel",
        "/control-panel",
        get=control_panel,
    )

    config.add_route(
        "pyramid.control_panel.sysinfo",
        "/control-panel/sysinfo",
        get=sysinfo,
    )

    config.add_route(
        "pyramid.control_panel.fonts",
        "/control-panel/fonts",
        get=fonts,
    )

    config.add_route(
        "pyramid.control_panel.storage",
        "/control-panel/storage",
        get=storage,
    )

    config.add_route(
        "pyramid.control_panel.backup.browse",
        "/control-panel/backup/",
        get=backup_browse,
    )

    config.add_route(
        "pyramid.control_panel.backup.download",
        "/control-panel/backup/{filename:str}",
        get=backup_download,
    )

    config.add_route(
        "pyramid.control_panel.cors",
        "/control-panel/cors",
        get=cors,
    )

    config.add_route(
        "pyramid.control_panel.custom_css",
        "/control-panel/custom-css",
        get=custom_css,
    )

    config.add_route(
        "pyramid.control_panel.logo",
        "/control-panel/logo",
        get=cp_logo,
    )

    config.add_route(
        "pyramid.control_panel.system_name",
        "/control-panel/system-name",
        get=system_name,
    )

    config.add_route(
        "pyramid.control_panel.home_path",
        "/control-panel/home-path",
        get=home_path,
    )

    config.add_route(
        "pyramid.control_panel.metrics",
        "/control-panel/metrics",
        get=metrics,
    )

    config.add_route(
        "pyramid.locale",
        "/locale/{locale:str}",
        get=locale,
    )

    config.add_route(
        "pyramid.test_req",
        "/test/request",
        head=test_request_view,
        get=test_request_view,
        post=test_request_view,
        put=test_request_view,
        delete=test_request_view,
        options=test_request_view,
        patch=test_request_view,
    )

    config.add_route(
        "pyramid.test_api",
        "/api/test/request",
        openapi=False,
        head=test_request_view,
        get=test_request_view,
        post=test_request_view,
        put=test_request_view,
        delete=test_request_view,
        options=test_request_view,
        patch=test_request_view,
    )

    config.add_route(
        "pyramid.test_exception_handled",
        "/test/exception/handled",
        get=test_exception_handled,
    )

    config.add_route(
        "pyramid.test_exception_unhandled",
        "/test/exception/unhandled",
        get=test_exception_unhandled,
    )

    config.add_route(
        "pyramid.test_exception_transaction",
        "/test/exception/transaction",
        get=test_exception_transaction,
    )

    config.add_route(
        "pyramid.test_exception_template",
        "/test/exception/template",
        get=test_exception_template,
    )

    config.add_route(
        "pyramid.test_timeout",
        "/test/timeout",
        get=test_timeout,
    )


def _setup_static(comp: PyramidComponent, config: Configurator) -> None:
    config.registry.settings["pyramid.static_map"] = StaticMap()
    config.add_route_predicate("static_source", StaticSourcePredicate)

    if "static_key" in comp.options:
        comp.static_key = comp.options["static_key"]
        logger.debug("Using static key from options '%s'", comp.static_key)
    elif comp.env.component(CoreComponent).debug:
        # In debug build static_key from proccess startup time
        rproc = Process(os.getpid())

        # When running under control of uWSGI master process use master's startup time
        if rproc.name() == "uwsgi":
            rproc_parent = rproc.parent()
            if rproc_parent and rproc_parent.name() == "uwsgi":
                rproc = rproc_parent
            logger.debug("Found uWSGI master process PID=%d", rproc.pid)

        # Use 4-byte hex representation of 1/5 second intervals
        static_key_int = int(rproc.create_time() * 5) % (2**64)
        comp.static_key = hex(static_key_int).replace("0x", "").replace("L", "")
        logger.debug("Using startup time static key [%s]", comp.static_key)
    else:
        # In production mode build static_key from nextgisweb_* package versions
        package_hash = md5(
            "\n".join(
                "{}=={}+{}".format(pobj.name, pobj.version, pobj.commit)
                for pobj in comp.env.packages.values()
            ).encode("utf-8")
        )
        comp.static_key = package_hash.hexdigest()[:8]
        logger.debug("Using package based static key '%s'", comp.static_key)

    config.add_route(
        "pyramid.static",
        "/static/{skey:str}/{subpath:any}",
        static_source=True,
        get=static_view,
    )

    def static_url(request: Request, path: str = "") -> str:
        return request.route_url(
            "pyramid.static",
            skey=comp.static_key,
            subpath=path,
        )

    config.add_request_method(static_url, property=False)

    def add_static_path(self: Configurator, suffix: str, path: Path) -> None:
        self.registry.settings["pyramid.static_map"].add(suffix, path)
        logger.debug("Static map: %s > %s", suffix, path.resolve())

    config.add_directive("add_static_path", add_static_path)

    for cid, c in comp.env.components.items():
        asset_path = c.resource_path("asset")
        if asset_path.is_dir():
            config.add_static_path(f"asset/{cid}", asset_path)


def json_js(value: object, pretty: bool = False) -> Markup:
    """Generate JSON suitable for embedding in HTML.

    It can be used as a function ``${json_js(value)}`` or as a filter but in
    conjunction with n-filter ``${value | n, json_js}``."""

    result = (
        dumpb(value, pretty=pretty)
        .replace(b"<", b"\\u003c")
        .replace(b">", b"\\u003e")
        .replace(b"&", b"\\u0026")
        .replace(b"'", b"\\u0027")
        .replace(b"\xe2\x80\xa8", b"\\u2028")
        .replace(b"\xe2\x80\xa9", b"\\u2029")
    )

    return Markup(result.decode("utf-8"))


def _m_gettext(_template_filename: str) -> dict | None:
    head = _template_filename
    comp_id = None
    while head:
        head, __, part = head.rpartition("/")
        if part == "template":
            comp_id = head.rpartition("/")[-1]
            break

    if comp_id is None:
        return None

    if comp_id.startswith("nextgisweb_"):
        comp_id = comp_id[len("nextgisweb_") :]

    if comp_id not in pkginfo.components:
        return None

    factory = trstr_factory(comp_id)

    return {
        "gettext": factory.gettext,
        "gettextf": factory.gettextf,
        "ngettext": factory.ngettext,
        "ngettextf": factory.ngettextf,
    }


def _setup_pyramid_mako(comp: PyramidComponent, config: Configurator) -> None:
    mako_imports = [
        "from markupsafe import Markup",
        "from nextgisweb.pyramid.view import json_js",
        "from nextgisweb.pyramid.view import _m_gettext",
        "_m = _m_gettext(_template_filename)",
        "if _m: "
        + "; ".join(
            [
                f"{k} = _m['{k}']"
                for k in (
                    "gettext",
                    "gettextf",
                    "ngettext",
                    "ngettextf",
                )
            ]
        ),
        "del _m, _m_gettext",
    ]

    opts = {
        "filesystem_checks": comp.env.component(CoreComponent).debug,
        "default_filters": ["h"],
        "imports": mako_imports,
    }
    config.add_renderer(".mako", renderer.Mako(opts))

    def tr_subscriber(event: BeforeRender) -> None:
        """Add ``tr`` translation function to Mako templates."""
        if event["renderer_name"].endswith(".mako"):
            event["tr"] = event["request"].translate

    config.add_subscriber(tr_subscriber, BeforeRender)
