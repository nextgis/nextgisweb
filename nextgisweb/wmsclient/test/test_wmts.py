from io import BytesIO
from pathlib import Path

import pytest
import transaction
from lxml import etree
from PIL import Image, ImageStat

from nextgisweb.pyramid.test import WebTestApp
from nextgisweb.raster_layer import RasterLayer
from nextgisweb.raster_layer import test as raster_layer_test
from nextgisweb.raster_style import RasterStyle
from nextgisweb.wmsserver import Layer as WMSServiceLayer
from nextgisweb.wmsserver import Service as WMSService

from .. import WMSConnection, WMSLayer
from ..wmts import TileMatrix, TileMatrixSet, read_capabilities

data_raster_layer = Path(raster_layer_test.__file__).parent / "data"

pytestmark = pytest.mark.usefixtures("ngw_resource_defaults", "ngw_auth_administrator")


@pytest.fixture(scope="module")
def wms_service_path(ngw_httptest_factory):
    with transaction.manager:
        layer = RasterLayer().persist()
        layer.load_file(data_raster_layer / "rounds.tif", cog=True)

        style = RasterStyle(parent=layer).persist()

        service = WMSService(
            layers=[
                WMSServiceLayer(
                    resource=style,
                    keyname="rounds",
                    display_name="rounds",
                ),
            ]
        ).persist()

    with ngw_httptest_factory() as app:
        path = "{}/api/resource/{}/wms".format(app.base_url, service.id)
        yield path


@pytest.fixture(scope="module")
def connection_id(wms_service_path):
    with transaction.manager:
        res = WMSConnection(
            url=wms_service_path,
            username="administrator",
            password="admin",
            version="wmts-1.0.0",
        ).persist()
        res.capcache_query()
    yield res.id


@pytest.fixture(scope="module")
def layer_id(connection_id):
    with transaction.manager:
        res = WMSLayer(
            connection_id=connection_id,
            wmslayers="rounds",
            imgformat="image/png",
            remote_srs_id=3857,
        ).persist()
    yield res.id


@pytest.mark.parametrize(
    "coord, color",
    (
        pytest.param((6, 32, 20), (255, 0, 0, 255), id="tile-red"),
        pytest.param((6, 40, 22), (0, 255, 0, 255), id="tile-green"),
        pytest.param((6, 32, 26), (0, 0, 255, 255), id="tile-blue"),
        pytest.param((6, 40, 26), (0, 0, 0, 255), id="tile-black"),
        pytest.param((251440, 5977974, 1978853, 7505647), (255, 0, 0, 255), id="extent-red"),
        pytest.param((3848936, 5977974, 5503915, 7505647), (0, 255, 0, 255), id="extent-green"),
        pytest.param((251440, 2556073, 1978853, 4158374), (0, 0, 255, 255), id="extent-blue"),
        pytest.param((3848936, 2556073, 5503915, 4158374), (0, 0, 0, 255), id="extent-black"),
        pytest.param((0, 0, 0.001, 0.001), None, id="overzoom"),
    ),
)
def test_wmts_layer(coord, color, layer_id, ngw_webtest_app: WebTestApp):
    query = {"resource": layer_id, "nd": 204}
    if len(coord) == 3:
        url = "/api/component/render/tile"
        z, x, y = coord
        query["z"], query["x"], query["y"] = z, x, y
    else:
        url = "/api/component/render/image"
        query["extent"] = ",".join(map(str, coord))
        query["size"] = "256,256"

    status = 200 if color is not None else 204
    resp = ngw_webtest_app.get(url, query=query, status=status)
    if color is not None:
        img = Image.open(BytesIO(resp.body))
        assert _color(img) == color


def _color(img, tolerance=None):
    extrema = ImageStat.Stat(img).extrema
    for b in extrema:
        if (b[0] != b[1]) if tolerance is None else (abs(b[0] - b[1]) > tolerance):
            return None
    return tuple(b[0] for b in extrema)


@pytest.mark.parametrize(
    "crs, corner, bbox, expected_corner, expected_bbox",
    [
        pytest.param(
            "urn:ogc:def:crs:EPSG::4326",
            "90 -180",
            ("-10 20", "30 40"),
            (-180.0, 90.0),
            (20.0, -10.0, 40.0, 30.0),
            id="urn-4326",
        ),
        pytest.param(
            "http://www.opengis.net/def/crs/EPSG/0/4326",
            "90 -180",
            ("-10 20", "30 40"),
            (-180.0, 90.0),
            (20.0, -10.0, 40.0, 30.0),
            id="url-4326",
        ),
        pytest.param(
            "EPSG:4326",
            "-180 90",
            ("20 -10", "40 30"),
            (-180.0, 90.0),
            (20.0, -10.0, 40.0, 30.0),
            id="short-4326",
        ),
        pytest.param(
            "urn:ogc:def:crs:EPSG::3857",
            "-20037508.342789244 20037508.342789244",
            None,
            (-20037508.342789244, 20037508.342789244),
            None,
            id="urn-3857",
        ),
    ],
)
def test_read_capabilities_axis_order(crs, corner, bbox, expected_corner, expected_bbox):
    ns_wmts = "http://www.opengis.net/wmts/1.0"
    ns_ows = "http://www.opengis.net/ows/1.1"

    if bbox is not None:
        el_bbox = (
            f'<ows:BoundingBox crs="{crs}">'
            f"<ows:LowerCorner>{bbox[0]}</ows:LowerCorner>"
            f"<ows:UpperCorner>{bbox[1]}</ows:UpperCorner>"
            f"</ows:BoundingBox>"
        )
    else:
        el_bbox = ""

    root = etree.fromstring(
        f"""
<Capabilities xmlns="{ns_wmts}" xmlns:ows="{ns_ows}">
  <Contents>
    <Layer>
      <ows:Identifier>layer</ows:Identifier>
      <ows:Title>Layer</ows:Title>
      {el_bbox}
      <Format>image/png</Format>
      <TileMatrixSetLink><TileMatrixSet>grid</TileMatrixSet></TileMatrixSetLink>
      <Style isDefault="true"><ows:Identifier>default</ows:Identifier></Style>
    </Layer>
    <TileMatrixSet>
      <ows:Identifier>grid</ows:Identifier>
      <ows:SupportedCRS>{crs}</ows:SupportedCRS>
      <TileMatrix>
        <ows:Identifier>0</ows:Identifier>
        <ScaleDenominator>279541132.0143589</ScaleDenominator>
        <TopLeftCorner>{corner}</TopLeftCorner>
        <TileWidth>256</TileWidth>
        <TileHeight>256</TileHeight>
        <MatrixWidth>2</MatrixWidth>
        <MatrixHeight>1</MatrixHeight>
      </TileMatrix>
    </TileMatrixSet>
  </Contents>
</Capabilities>
""".encode()
    )

    caps = read_capabilities(root)
    tmx = caps.tmx_sets["grid"].tmxs[0]
    assert (tmx.left, tmx.top) == expected_corner
    if expected_bbox is not None:
        assert caps.layers["layer"].bbox == pytest.approx(expected_bbox)


@pytest.mark.parametrize(
    "scale_denom, expected",
    [
        pytest.param(90000, "4", id="finer"),
        pytest.param(21450, "5", id="gap-coarser"),
        pytest.param(15000, "6", id="gap-finer"),
        pytest.param(7000, "6", id="overzoom"),
        pytest.param(4000, None, id="overzoom-limit"),
        pytest.param(200000, None, id="underzoom-limit"),
    ],
)
def test_tile_matrix_set_lookup(scale_denom, expected):
    def tmx(identifier, scale_denom):
        return TileMatrix(
            identifier=identifier,
            scale_denom=scale_denom,
            top=0,
            left=0,
            tile_width=256,
            tile_height=256,
            matrix_width=1,
            matrix_height=1,
        )

    # Uneven scale denominators: 23623 to 9449 is a 2.5x gap
    tmx_set = TileMatrixSet(
        srid=2177,
        tmxs=[tmx("6", 9449.42), tmx("5", 23623.56), tmx("4", 47247.12)],
    )

    result = tmx_set.lookup(scale_denom, 2.0)
    assert (result.identifier if result else None) == expected
