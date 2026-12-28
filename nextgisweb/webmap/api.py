from collections import defaultdict
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from shutil import which
from subprocess import check_call
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Annotated, Any, ForwardRef, Literal, TypeAlias, cast

import shapely.wkb
from msgspec import UNSET, Meta, Struct, UnsetType, ValidationError, field
from msgspec.structs import replace
from sqlalchemy import orm

from nextgisweb.env import DBSession, gettextf
from nextgisweb.lib.apitype.util import EmptyObject
from nextgisweb.lib.geometry import Geometry
from nextgisweb.lib.safehtml import sanitize

from nextgisweb.core.exception import ValidationError as VE
from nextgisweb.feature_layer import FeatureLayerMixin, IFilterableFeatureLayer
from nextgisweb.jsrealm import TSExport
from nextgisweb.layer import IBboxLayer
from nextgisweb.pyramid import AsJSON, JSONType
from nextgisweb.pyramid.api import csetting
from nextgisweb.pyramid.tomb import Configurator, HTTPNotFound, Request, Response, render
from nextgisweb.render import IRenderableScaleRange
from nextgisweb.render.legend import ILegendSymbols
from nextgisweb.render.util import scale_range_intersection
from nextgisweb.resource import DataScope, Resource, ResourceFactory, ResourceRef, ResourceScope
from nextgisweb.resource.model import resource_registry

from .adapter import ImageAdapter, WebMapAdapter
from .component import WebMapComponent
from .model import ExtentWSEN, LegendSymbolsEnum, WebMap, WebMapAnnotation, WebMapItem, WebMapScope
from .option import WebMapOption
from .plugin import WebmapGroupPlugin, WebmapLayerPlugin, WebmapPlugin

AnnotationID = Annotated[int, Meta(ge=1, description="Annotation ID")]


class AnnotationRead(Struct, kw_only=True):
    id: AnnotationID
    geom: str
    public: bool
    own: bool
    description: str | None
    style: dict[str, Any] | None
    user_id: int | UnsetType = UNSET
    user: str | UnsetType = UNSET


class AnnotationCreate(Struct, kw_only=True):
    geom: str
    public: bool
    description: str | UnsetType = UNSET
    style: dict[str, Any] | UnsetType = UNSET


class AnnotationUpdate(Struct, kw_only=True):
    description: str | UnsetType = UNSET
    style: dict[str, Any] | UnsetType = UNSET
    geom: str | UnsetType = UNSET


class AnnotationCreateResponse(Struct, kw_only=True):
    id: AnnotationID


def to_annot_read(obj: WebMapAnnotation, request: Request, with_user_info=False) -> AnnotationRead:
    user_id = request.user.id

    annotation_read = AnnotationRead(
        id=obj.id,
        description=obj.description,
        style=obj.style,
        geom=shapely.wkb.loads(obj.geom, hex=True).wkt,
        public=obj.public,
        own=user_id == obj.user_id,
    )

    if with_user_info and (obj.public is False):
        annotation_read.user_id = obj.user_id or UNSET
        annotation_read.user = obj.user.display_name if obj.user else UNSET

    return annotation_read


def prepare_annotation(
    obj: WebMapAnnotation,
    data: AnnotationCreate | AnnotationUpdate,
) -> None:
    if isinstance(data, AnnotationCreate):
        obj.public = data.public

    if data.geom is not UNSET and data.geom:
        obj.geom = Geometry.from_wkt(data.geom, srid=3857)

    obj.style = data.style if data.style is not UNSET else None
    obj.description = sanitize(data.description) if data.description is not UNSET else None


def check_annotation_enabled(request: Request) -> None:
    if not request.env.component(WebMapComponent).options["annotation"]:
        raise HTTPNotFound()


def annotation_cget(resource, request: Request) -> AsJSON[list[AnnotationRead]]:
    """Read annotations

    :returns: List of annotations for the resource"""
    check_annotation_enabled(request)
    request.resource_permission(WebMapScope.annotation_read)

    if resource.has_permission(WebMapScope.annotation_manage, request.user):
        return [to_annot_read(a, request, with_user_info=True) for a in resource.annotations]

    return [
        to_annot_read(a, request)
        for a in resource.annotations
        if a.public or (not a.public and a.user_id == request.user.id)
    ]


def annotation_cpost(
    resource,
    request: Request,
    *,
    body: AnnotationCreate,
) -> AnnotationCreateResponse:
    """Create annotation

    :returns: Created annotation"""
    check_annotation_enabled(request)
    request.resource_permission(WebMapScope.annotation_write)

    obj = WebMapAnnotation()
    prepare_annotation(obj, body)
    if not obj.public:
        obj.user_id = request.user.id
    resource.annotations.append(obj)
    DBSession.flush()
    return AnnotationCreateResponse(id=obj.id)


def annotation_iget(
    resource,
    request: Request,
    annotation_id: int,
) -> AsJSON[AnnotationRead]:
    """Read annotation

    :returns: Annotation details"""
    check_annotation_enabled(request)
    request.resource_permission(WebMapScope.annotation_read)

    obj = WebMapAnnotation.filter_by(webmap_id=resource.id, id=annotation_id).one()
    with_user_info = resource.has_permission(WebMapScope.annotation_manage, request.user)
    return to_annot_read(obj, request, with_user_info)


def annotation_iput(
    resource,
    request: Request,
    annotation_id: int,
    *,
    body: AnnotationUpdate,
) -> AnnotationCreateResponse:
    """Update annotation

    :returns: Updated annotation"""
    check_annotation_enabled(request)
    request.resource_permission(WebMapScope.annotation_write)

    obj = WebMapAnnotation.filter_by(webmap_id=resource.id, id=annotation_id).one()
    prepare_annotation(obj, body)
    return AnnotationCreateResponse(id=obj.id)


def annotation_idelete(
    resource,
    request: Request,
    annotation_id: int,
) -> EmptyObject:
    """Delete annotation

    :returns: Annotation deleted successfully"""
    check_annotation_enabled(request)
    request.resource_permission(WebMapScope.annotation_write)

    obj = WebMapAnnotation.filter_by(webmap_id=resource.id, id=annotation_id).one()
    DBSession.delete(obj)


def add_extent(e1, e2):
    def is_valid(extent):
        if not extent:
            return False
        for k, v in extent.items():
            if v is None:
                return False
        return True

    e1_valid = is_valid(e1)
    e2_valid = is_valid(e2)
    if (not e1_valid) or (not e2_valid):
        return (e2 if e2_valid else None) or (e1 if e1_valid else None)

    return dict(
        minLon=min(e1["minLon"], e2["minLon"]),
        maxLon=max(e1["maxLon"], e2["maxLon"]),
        minLat=min(e1["minLat"], e2["minLat"]),
        maxLat=max(e1["maxLat"], e2["maxLat"]),
    )


def get_webmap_extent(resource, request: Request) -> JSONType:
    """Calculate webmap layers' extent

    :returns: Combined geographic extent of all webmap layers"""
    request.resource_permission(ResourceScope.read)

    def traverse(item, extent):
        if item.item_type == "layer":
            if res := item.style.lookup_interface(IBboxLayer):
                if not res.has_permission(DataScope.read, request.user):
                    return extent
                extent = add_extent(extent, res.extent)
        elif item.item_type in ("root", "group"):
            for i in item.children:
                extent = traverse(i, extent)
        return extent

    return traverse(resource.root_item, None)


PrintFormat = Annotated[Literal["png", "jpeg", "tiff", "pdf"], TSExport("PrintFormat")]


class ElementSize(Struct):
    x: Annotated[float, Meta()]
    y: Annotated[float, Meta()]
    width: Annotated[float, Meta(gt=0)]
    height: Annotated[float, Meta(gt=0)]


class ElementContent(ElementSize):
    content: str


if TYPE_CHECKING:
    LegendTreeNodeAlias: TypeAlias = "LegendTreeNode"  # noqa: UP040
else:
    LegendTreeNodeAlias = ForwardRef("LegendTreeNode")


class LegendTreeNode(Struct):
    title: str
    is_group: bool
    is_legend: bool
    children: list[LegendTreeNodeAlias]
    icon: str | UnsetType = UNSET


class LegendElement(ElementSize):
    legend_columns: Annotated[int, Meta()]
    legend_items: list[LegendTreeNode] | UnsetType = UNSET


class MapContent(ElementSize):
    content: bytes


class PrintBody(Struct):
    width: Annotated[int, Meta(gt=0)]
    height: Annotated[int, Meta(gt=0)]
    margin: Annotated[int, Meta(ge=0)]
    map: MapContent
    format: PrintFormat
    legend: LegendElement | UnsetType = UNSET
    title: ElementContent | UnsetType = UNSET


class LegendViewModel(Struct):
    title: str
    level: int
    group: bool
    legend: bool
    icon: str | UnsetType = UNSET


def to_legend_view_model(legend_node: LegendTreeNode, level: int) -> LegendViewModel:
    if legend_node.is_legend:
        level = level - 1
    return LegendViewModel(
        title=legend_node.title,
        level=level,
        group=legend_node.is_group,
        legend=legend_node.is_legend,
        icon=legend_node.icon,
    )


def handle_legend_node(
    node: LegendTreeNode, level: int, legend_tree: list[LegendViewModel]
) -> None:
    legend_tree.append(to_legend_view_model(node, level))
    for child in node.children:
        handle_legend_node(child, level + 1, legend_tree)


def handle_legend_tree(legend: LegendElement) -> list[LegendViewModel]:
    if legend.legend_items is UNSET:
        return []
    nodes: list[LegendTreeNode] = legend.legend_items
    legend_tree: list[LegendViewModel] = []
    for node in nodes:
        handle_legend_node(node, 0, legend_tree)
    return legend_tree


def check_page_max_size(request: Request, body: PrintBody):
    max_size = request.env.component(WebMapComponent).options["print.max_size"]
    if body.height > max_size:
        raise ValidationError(
            f"Height must be less than or equal to S{max_size}. Provided height: {body.height}"
        )
    if body.width > max_size:
        raise ValidationError(
            f"Width must be less than or equal to {max_size}. Provided width: {body.width}"
        )


def print(request: Request, *, body: PrintBody) -> Response:
    """Generate printable webmap document

    :returns: Printable webmap document"""
    check_page_max_size(request, body)
    with TemporaryDirectory() as temp_name:
        temp_dir = Path(temp_name)

        map_image_file = temp_dir / "img.png"
        map_image_file.write_bytes(body.map.content)

        legend = body.legend
        legend_tree_items = None
        if legend is not UNSET:
            legend_tree_items = handle_legend_tree(legend)
            if not legend.legend_columns:
                legend.legend_columns = 1
        title_map = body.title if body.title is not UNSET else None

        index_html = temp_dir / "index.html"
        index_html.write_text(
            render(
                "nextgisweb:webmap/template/print.mako",
                {
                    "width": int(body.width),
                    "height": int(body.height),
                    "margin": int(body.margin),
                    "map": body.map,
                    "map_image": map_image_file.relative_to(temp_dir),
                    "legend": legend,
                    "legend_tree_items": legend_tree_items,
                    "title": title_map,
                },
                request,
            )
        )

        output_pdf = temp_dir / "output.pdf"
        check_call(
            [
                "chrome",
                "--headless",
                "--no-sandbox",
                "--disable-crash-reporter",
                "--disable-breakpad",
                "--disable-gpu",
                "--run-all-compositor-stages-before-draw",
                "--virtual-time-budget=10000",
                "--disable-dev-shm-usage",
                "--no-pdf-header-footer",
                f"--print-to-pdf={output_pdf}",
                f"{index_html}",
            ]
        )

        output_file = None
        content_type = None
        if body.format == "pdf":
            output_file = output_pdf
            content_type = "application/pdf"
        else:
            content_type, output_file = pdf_to_image(body.format, output_pdf, temp_dir)

        return Response(
            app_iter=output_file.open("rb"),
            content_type=content_type,
            request=request,
        )


def pdf_to_image(format: PrintFormat, pdf_file: Path, temp_dir: Path):
    gs = which("gs")
    if not gs:
        raise RuntimeError("Ghostscript not found")

    output_file = None
    content_type = None
    device = None

    if format == "jpeg":
        content_type = "image/jpeg"
        output_file = temp_dir / "output.jpeg"
        device = "jpeg"
    elif format == "png":
        content_type = "image/png"
        output_file = temp_dir / "output.png"
        device = "png16m"
    elif format == "tiff":
        content_type = "image/tiff"
        output_file = temp_dir / "output.tiff"
        device = "tiff24nc"
    else:
        raise ValueError(f"Wrong image fromat to export: {format}")

    check_call(
        [
            gs,
            "-q",
            "-dBATCH",
            "-dSAFER",
            "-dNOPAUSE",
            "-r96",
            "-dDownScaleFactor=1",
            f"-sDEVICE={device}",
            f"-sOutputFile={output_file}",
            str(pdf_file),
        ]
    )

    return (content_type, output_file)


# Component settings

LengthUnits = Annotated[
    Literal["m", "km", "metric", "ft", "mi", "imperial"], TSExport("LengthUnits")
]
AreaUnits = Annotated[
    Literal["sq_m", "sq_km", "metric", "ha", "ac", "sq_mi", "imperial", "sq_ft"],
    TSExport("AreaUnits"),
]
DegreeFormat = Annotated[Literal["dd", "ddm", "dms"], TSExport("DegreeFormat")]
CoordinateOrder = Annotated[
    Literal["lat_lon_xy", "lon_lat_xy", "lat_lon_yx", "lon_lat_yx"], TSExport("CoordinateOrder")
]
AddressGeocoder = Annotated[Literal["nominatim", "yandex"], TSExport("AddressGeocoder")]

csetting("identify_radius", float, default=3)
csetting("identify_attributes", bool, default=True)
csetting("show_geometry_info", bool, default=False)
csetting("address_search_enabled", bool, default=True)
csetting("address_search_extent", bool, default=False)
csetting("address_geocoder", AddressGeocoder, default="nominatim")
csetting("yandex_api_geocoder_key", str | None, default=None)
csetting("nominatim_countrycodes", str | None, default=None)
csetting("units_length", LengthUnits, default="m")
csetting("units_area", AreaUnits, default="sq_m")
csetting("degree_format", DegreeFormat, default="dd")
csetting("coordinate_order", CoordinateOrder, default="lat_lon_xy")
csetting("measurement_srid", int, default=4326)
csetting("legend_symbols", str | None, default=None)
csetting("hide_nav_menu", bool, default=False)


PanoramaProviderIdentity = Annotated[
    Literal["google", "yandex"], TSExport("PanoramaProviderIdentity")
]


PANORAMA_PROVIDERS_REQUIRE_KEY: dict[str, bool] = {"google": False, "yandex": True}


class PanoramaSettings(Struct, kw_only=True):
    enabled: bool = True
    provider: PanoramaProviderIdentity | None = None
    keys: dict[str, str] = field(default_factory=dict)


class panorama(csetting):
    vtype = PanoramaSettings
    default = PanoramaSettings()

    def normalize(self, value: PanoramaSettings) -> PanoramaSettings | None:
        for identity, key in value.keys.items():
            requires_key = PANORAMA_PROVIDERS_REQUIRE_KEY.get(identity)
            if requires_key is None:
                raise VE(message=gettextf("Unknown panorama provider '{}'.")(identity))
            if requires_key and not key:
                msg = gettextf("API key for panorama provider '{}' is required.")
                raise VE(message=msg(identity))

        configured = [i for i in PANORAMA_PROVIDERS_REQUIRE_KEY if i in value.keys]
        if value.provider not in configured:
            value = replace(value, provider=configured[0] if configured else None)
        return value


AnnotationVisibleMode = Literal["no", "yes", "messages"]
LegendVisibleMode = Literal["collapse", "expand"]


class LegendInfo(Struct, kw_only=True):
    visible: LegendVisibleMode
    has_legend: bool


class AnnotationsPermissions(Struct, kw_only=True):
    read: bool
    write: bool
    manage: bool


class AnnotationsConfig(Struct, kw_only=True):
    enabled: bool
    default: AnnotationVisibleMode
    scope: AnnotationsPermissions


class MidConfig(Struct, kw_only=True):
    adapter: set[str]
    plugin: set[str]


class BaseItem(Struct, kw_only=True):
    id: int
    key: int
    label: str
    title: str


class LayerIdentification(Struct, kw_only=True):
    mode: Literal["feature_layer", "raster_layer"]
    resource: ResourceRef


class LayerItemConfig(BaseItem, kw_only=True, tag="layer", tag_field="type"):
    layerId: int
    styleId: int
    filterable: bool
    visibility: bool
    identifiable: bool
    opacity: float | None
    minScaleDenom: float | None
    maxScaleDenom: float | None
    drawOrderPosition: int | None
    legendInfo: LegendInfo
    adapter: str
    plugin: dict[str, Any]
    identification: LayerIdentification | None = None


class GroupItemConfig(BaseItem, tag="group", tag_field="type"):
    expanded: bool
    exclusive: bool
    visibility: bool
    plugin: dict[str, Any]
    children: "list[GroupItemConfig | LayerItemConfig]"


class RootItemConfig(BaseItem, tag="root", tag_field="type"):
    children: list[GroupItemConfig | LayerItemConfig]


class DisplayConfig(Struct, kw_only=True):
    webmapId: int
    webmapTitle: str
    webmapPlugin: dict[str, Any]
    initialExtent: ExtentWSEN
    constrainingExtent: ExtentWSEN | None
    rootItem: RootItemConfig
    checkedItems: set[int]
    expandedItems: set[int]
    mid: MidConfig
    annotations: AnnotationsConfig
    webmapDescription: str
    webmapEditable: bool
    webmapLegendVisible: str
    drawOrderEnabled: Any | None = None
    measureSrsId: int | None = None
    # units: str
    printMaxSize: int
    bookmarkLayerId: Any | None = None
    options: dict[str, bool]


def _extent_wsen_from_attrs(obj, prefix) -> ExtentWSEN | None:
    attrs = tuple((prefix + i) for i in ("left", "bottom", "right", "top"))
    parts = [getattr(obj, a) for a in attrs]
    return ExtentWSEN(*parts) if None not in parts else None


@contextmanager
def _display_config_preload(obj: WebMap) -> Generator[None]:
    """Batch-load webmap items, layer styles, resource ancestors and ACLs.

    Styles and their ancestors are preloaded with their concrete resource
    classes. ACLs are loaded in batches, while resource owners are resolved
    using the session's identity map whenever possible.
    """

    # SQLAlchemy's identity map uses weak references, so retain references to
    # loaded objects to prevent them from being garbage-collected prematurely.
    refs = list[object]()

    qtag = _display_config_preload.__name__

    opt_style = orm.selectinload(
        WebMapItem.children,
        recursion_depth=-1,
    ).joinedload(WebMapItem.style)

    opt_parent = opt_style.selectinload(
        Resource.parent,
        recursion_depth=-1,
    )

    root_item = (
        DBSession.query(WebMapItem)
        .options(
            opt_style.load_only(Resource.cls, Resource.parent_id),
            opt_parent.load_only(Resource.cls, Resource.parent_id),
        )
        .filter(WebMapItem.id == obj.root_item_id)
        .prefix_with(f"/* {qtag} webmap items */")
        .one()
    )

    refs.append(root_item)  # For consistency, root_item is already referenced.

    ids_by_cls = defaultdict[str, set[int]](set)

    def collect_resource(res: Resource | None) -> None:
        if res is None:
            return
        ids = ids_by_cls[res.cls]
        if res.id not in ids:
            ids.add(res.id)
            collect_resource(res.parent)

    def collect_item(item: WebMapItem) -> None:
        if item.item_type == "layer":
            collect_resource(item.style)
        else:
            for child in item.children:
                collect_item(child)

    collect_item(root_item)

    for cls, ids in ids_by_cls.items():
        cls_model = resource_registry[cls]
        refs.extend(
            DBSession.query(cls_model)
            .options(
                orm.selectinload(cls_model.acl),
                orm.immediateload(cls_model.owner_user),
            )
            .filter(cls_model.id.in_(ids))
            .prefix_with(f"/* {qtag} {cls} */")
        )

    yield

    del refs  # Explicitly mark the end of the required reference lifetime.


def display_config(obj, request: Request) -> DisplayConfig:
    """Generate webmap display widget configuration

    :returns: Webmap widget display configuration"""
    with Resource.permissions_memo(), _display_config_preload(obj):
        request.resource_permission(ResourceScope.read)

        plugin = dict()  # Map level plugins
        for p_cls in WebmapPlugin.registry:
            if p_mid_data := p_cls.is_supported(obj):
                p_mid, p_payload = p_mid_data
                plugin[p_mid] = p_payload

        ls_webmap = (
            request.env.component(WebMapComponent).effective_legend_symbols() + obj.legend_symbols
        )

        def _legend(layer, style):
            ls_layer = ls_webmap + obj.legend_symbols + layer.legend_symbols
            result = dict(visible=ls_layer)
            if ls_layer in (LegendSymbolsEnum.EXPAND, LegendSymbolsEnum.COLLAPSE):
                result["has_legend"] = ILegendSymbols.providedBy(style)

            return result

        mid = MidConfig(adapter=set(), plugin=set())
        checked_items: set[int] = set()
        expanded_items: set[int] = set()

        group_plugin = dict()
        for pcls in WebmapGroupPlugin.registry:
            p_payload = pcls.get_payload(webmap=obj, user=request.user)
            if p_payload is not None:
                assert isinstance(p_payload, dict)
                group_plugin[pcls.entry] = p_payload
        mid.plugin.update(group_plugin.keys())

        def traverse(item):
            data = dict(
                id=item.id,
                key=item.id,
                type=item.item_type,
                label=item.display_name,
                title=item.display_name,
            )

            if item.item_type == "layer":
                style = item.style

                if not style.has_permission(DataScope.read, request.user):
                    # Skip webmap item if there are no necessary permissions, so it
                    # won't be shown in the tree.
                    return None

                layer = style.parent if style.cls.endswith("_style") else style

                layer_enabled = bool(item.layer_enabled)
                if layer_enabled:
                    checked_items.add(item.id)

                scale_range = item.scale_range()
                if IRenderableScaleRange.providedBy(style):
                    scale_range = scale_range_intersection(scale_range, style.scale_range())

                legend_info = _legend(item, style)

                # Main element parameters
                data.update(
                    layerId=layer.id,
                    styleId=style.id,
                    visibility=layer_enabled,
                    identifiable=item.layer_identifiable,
                    filterable=IFilterableFeatureLayer.providedBy(layer),
                    opacity=item.layer_opacity,
                    minScaleDenom=scale_range[0],
                    maxScaleDenom=scale_range[1],
                    drawOrderPosition=item.draw_order_position,
                    legendInfo=legend_info,
                )

                identification_mode = None
                if not item.layer_identifiable:
                    pass
                elif isinstance(layer, FeatureLayerMixin):
                    identification_mode = "feature_layer"
                elif layer.cls == "raster_layer":
                    identification_mode = "raster_layer"

                data.update(
                    identification=dict(
                        mode=identification_mode,
                        resource=ResourceRef(id=layer.id),
                    )
                    if identification_mode is not None
                    else None
                )

                data["adapter"] = WebMapAdapter.registry.get(
                    item.layer_adapter, ImageAdapter
                ).entry
                mid.adapter.add(data["adapter"])

                plugin = dict()
                for pcls in WebmapLayerPlugin.registry:
                    p_payload = pcls.get_payload(
                        webmap=obj,
                        layer=layer,
                        style=style,
                        user=request.user,
                    )
                    if p_payload is not None:
                        assert isinstance(p_payload, dict)
                        plugin[pcls.entry] = p_payload

                data.update(plugin=plugin)
                mid.plugin.update(plugin.keys())

            elif item.item_type in ("root", "group"):
                expanded = item.group_expanded
                exclusive = item.group_exclusive
                if expanded:
                    expanded_items.add(item.id)

                # Recursively run all elements excluding those with no permissions
                data.update(
                    expanded=expanded,
                    exclusive=exclusive,
                    children=list(filter(None, map(traverse, item.children))),
                )

                # Hide empty groups
                if (item.item_type in "group") and not data["children"]:
                    return None

                if item.item_type == "group":
                    data.update(
                        visibility=bool(item.group_enabled),
                        plugin=group_plugin,
                    )

            return data

        initial_extent = _extent_wsen_from_attrs(obj, prefix="extent_")
        if initial_extent is None:
            initial_extent = ExtentWSEN(-180, -90, 180, 90)
        constraining_extent = _extent_wsen_from_attrs(obj, prefix="extent_const_")
        root_item = cast(RootItemConfig, traverse(obj.root_item))
        permissions = obj.permissions(request.user)

        options = dict()
        for k, v in WebMapOption.registry.items():
            if obj.options is not None and k in obj.options:
                options[k] = obj.options[k]
            else:
                options[k] = v.default()

        return DisplayConfig(
            webmapId=obj.id,
            webmapTitle=obj.display_name if obj.title is None else obj.title,
            webmapPlugin=plugin,
            initialExtent=initial_extent,
            constrainingExtent=constraining_extent,
            rootItem=root_item,
            checkedItems=checked_items,
            expandedItems=expanded_items,
            mid=mid,
            annotations=AnnotationsConfig(
                enabled=obj.annotation_enabled
                and request.env.component(WebMapComponent).options["annotation"],
                default=obj.annotation_default,
                scope=AnnotationsPermissions(
                    read=WebMapScope.annotation_read in permissions,
                    write=WebMapScope.annotation_write in permissions,
                    manage=WebMapScope.annotation_manage in permissions,
                ),
            ),
            webmapDescription=obj.description,
            webmapEditable=obj.editable,
            webmapLegendVisible=obj.legend_symbols,
            drawOrderEnabled=obj.draw_order_enabled,
            measureSrsId=obj.measure_srs_id,
            bookmarkLayerId=obj.bookmark_resource_id,
            printMaxSize=request.env.component(WebMapComponent).options["print.max_size"],
            options=options,
        )


def setup_pyramid(comp: WebMapComponent, config: Configurator):
    webmap_factory = ResourceFactory(context=WebMap)

    config.add_route(
        "webmap.annotation.collection",
        "/api/resource/{id}/annotation/",
        factory=webmap_factory,
        get=annotation_cget,
        post=annotation_cpost,
    )

    config.add_route(
        "webmap.annotation.item",
        "/api/resource/{id}/annotation/{annotation_id}",
        factory=webmap_factory,
        types=dict(annotation_id=AnnotationID),
        get=annotation_iget,
        put=annotation_iput,
        delete=annotation_idelete,
    )

    config.add_route(
        "webmap.extent",
        "/api/resource/{id}/webmap/extent",
        factory=webmap_factory,
        get=get_webmap_extent,
    )

    config.add_route(
        "webmap.print",
        "/api/component/{id}/webmap/print",
        factory=webmap_factory,
        post=print,
    )

    config.add_route(
        "webmap.display_config",
        "/api/resource/{id}/webmap/display_config",
        factory=webmap_factory,
        get=display_config,
    )

    from .option import api as option_api

    option_api.setup_pyramid(comp, config)
