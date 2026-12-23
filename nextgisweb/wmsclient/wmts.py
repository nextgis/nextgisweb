from collections.abc import Iterator
from typing import Self

from lxml.etree import Element
from msgspec import Struct, convert, field, to_builtins

from nextgisweb.lib.geometry import Geometry, Transformer
from nextgisweb.lib.osrhelper import SpatialReferenceError, sr_from_epsg
from nextgisweb.lib.ows import parse_srs

from nextgisweb.spatial_ref_sys import SRS, WKT_EPSG_4326

from .util import find_tag, find_tags


class WMTSStyle(Struct):
    title: str


class WMTSLayer(Struct):
    title: str
    img_formats: list[str]
    styles: dict[str, WMTSStyle]
    bbox: tuple[float, float, float, float]
    style_default: str
    tmx_set_identifier: str
    url_template: dict[str, str] = field(default_factory=dict)


class TileMatrix(Struct):
    identifier: str
    scale_denom: float
    top: float
    left: float
    tile_width: int
    tile_height: int
    matrix_width: int
    matrix_height: int


class TileMatrixSet(Struct):
    srid: int
    tmxs: list[TileMatrix]

    def lookup(self, scale_denom: float, coeff: float) -> TileMatrix | None:
        finer = coarser = None
        for tmx in self.tmxs:  # Sorted by scale denom, finest first
            if tmx.scale_denom < scale_denom:
                finer = tmx
            else:
                coarser = tmx
                break

        # Prefer downscaling a finer matrix, fall back to upscaling a coarser
        # one, as gaps between matrices can be larger than coeff
        if finer is not None and scale_denom / finer.scale_denom <= coeff:
            return finer
        if coarser is not None and coarser.scale_denom / scale_denom <= coeff:
            return coarser
        return None


class WMTSCapabilities(Struct):
    layers: dict[str, WMTSLayer]
    tmx_sets: dict[str, TileMatrixSet]

    @classmethod
    def from_dict(cls, data: dict) -> Self:
        return convert(data, cls)

    def to_dict(self) -> dict:
        return to_builtins(self)


def _parse_crs(value: str) -> tuple[int, bool]:
    """Parse CRS and check if coordinates are given in northing-first order"""
    srid, axis_xy = parse_srs(value)
    if axis_xy:
        return srid, False
    try:
        sr = sr_from_epsg(srid)
    except RuntimeError, SpatialReferenceError:
        return srid, False
    return srid, bool(sr.EPSGTreatsAsLatLong() or sr.EPSGTreatsAsNorthingEasting())


def read_capabilities(root: Element) -> WMTSCapabilities:
    el_contents = find_tag(root, "Contents", must=True)

    tmx_sets = {}
    for el_tmx_set in find_tags(el_contents, "TileMatrixSet"):
        set_identifier = _text(find_tag(el_tmx_set, "Identifier", must=True))
        crs = _text(find_tag(el_tmx_set, "SupportedCRS", must=True))
        srid, axis_yx = _parse_crs(crs)

        tmxs = []
        for el_tmx in find_tags(el_tmx_set, "TileMatrix"):
            identifier = _text(find_tag(el_tmx, "Identifier", must=True))
            scale_denom = _text_float(find_tag(el_tmx, "ScaleDenominator", must=True))
            top_left_corner = _text(find_tag(el_tmx, "TopLeftCorner", must=True))
            left, top = map(float, top_left_corner.split())
            if axis_yx:
                left, top = top, left
            tile_width = _text_int(find_tag(el_tmx, "TileWidth", must=True))
            tile_height = _text_int(find_tag(el_tmx, "TileHeight", must=True))
            matrix_width = _text_int(find_tag(el_tmx, "MatrixWidth", must=True))
            matrix_height = _text_int(find_tag(el_tmx, "MatrixHeight", must=True))
            tmxs.append(
                TileMatrix(
                    identifier=identifier,
                    scale_denom=scale_denom,
                    top=top,
                    left=left,
                    tile_width=tile_width,
                    tile_height=tile_height,
                    matrix_width=matrix_width,
                    matrix_height=matrix_height,
                )
            )
        # Sort by scale denom for quick lookup
        tmxs.sort(key=lambda tmx: tmx.scale_denom)

        tmx_sets[set_identifier] = TileMatrixSet(
            srid=srid,
            tmxs=tmxs,
        )

    layers = {}
    for el_layer in find_tags(el_contents, "Layer"):
        identifier = _text(find_tag(el_layer, "Identifier", must=True))
        title = _text(find_tag(el_layer, "Title", must=True))
        img_formats = [_text(el) for el in find_tags(el_layer, "Format")]
        el_tmx_set_link = find_tag(el_layer, "TileMatrixSetLink", must=True)
        tmx_set_identifier = _text(find_tag(el_tmx_set_link, "TileMatrixSet", must=True))
        assert tmx_set_identifier in tmx_sets

        # WGS84BoundingBox is always in longitude-latitude order
        el_bbox = find_tag(el_layer, "WGS84BoundingBox")
        if el_bbox is not None:
            bbox_epsg, bbox_axis_yx = 4326, False
        else:
            el_bbox = find_tag(el_layer, "BoundingBox")
            if el_bbox is not None:
                bbox_epsg, bbox_axis_yx = _parse_crs(el_bbox.attrib["crs"])
        if el_bbox is None:
            bbox = (-180.0, -90.0, 180.0, 90.0)
        else:
            el_lower = find_tag(el_bbox, "LowerCorner", must=True)
            el_upper = find_tag(el_bbox, "UpperCorner", must=True)
            minx, miny = map(float, _text(el_lower).split())
            maxx, maxy = map(float, _text(el_upper).split())
            if bbox_axis_yx:
                minx, miny, maxx, maxy = miny, minx, maxy, maxx
            bbox = (minx, miny, maxx, maxy)
            if bbox_epsg != 4326:
                bbox_geom = Geometry.from_box(*bbox)
                bbox_srs = SRS.filter_by(auth_name="EPSG", auth_srid=bbox_epsg).one()
                bbox_geom = Transformer(bbox_srs.wkt, WKT_EPSG_4326).transform(bbox_geom)
                bbox = bbox_geom.bounds

        style_default = None
        styles = {}
        for el_style in find_tags(el_layer, "Style"):
            style_identifier = _text(find_tag(el_style, "Identifier", must=True))
            if el_style.attrib["isDefault"] == "true":
                style_default = style_identifier
            if el_style_title := find_tag(el_style, "Title"):
                style_title = _text(el_style_title)
            else:
                style_title = style_identifier
            styles[style_identifier] = WMTSStyle(title=style_title)
        assert style_default is not None

        layer = layers[identifier] = WMTSLayer(
            title=title,
            img_formats=img_formats,
            style_default=style_default,
            styles=styles,
            bbox=bbox,
            tmx_set_identifier=tmx_set_identifier,
        )

        for fmt, template in resource_url_lookup(el_layer):
            layer.url_template[fmt] = template

    return WMTSCapabilities(
        layers=layers,
        tmx_sets=tmx_sets,
    )


def resource_url_lookup(el_layer: Element) -> Iterator[tuple[str, str]]:
    for el_rurl in find_tags(el_layer, "ResourceURL"):
        if el_rurl.attrib["resourceType"] == "tile":
            fmt = el_rurl.attrib["format"]
            template = el_rurl.attrib["template"]
            for p in ("TileMatrix", "TileCol", "TileRow"):
                assert f"{{{p}}}" in template
            yield fmt, template


def _text(el: Element) -> str:
    text = el.text
    assert text is not None
    return text


def _text_int(el: Element) -> int:
    text = _text(el)
    return int(text)


def _text_float(el: Element) -> float:
    text = _text(el)
    return float(text)
