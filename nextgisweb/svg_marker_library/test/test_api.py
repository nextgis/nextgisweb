from io import BytesIO
from zipfile import ZipFile

import pytest

from nextgisweb.pyramid.test import WebTestApp
from nextgisweb.resource.test import ResourceAPI

pytestmark = pytest.mark.usefixtures("ngw_auth_administrator")


@pytest.mark.parametrize(
    "name, ok",
    (
        ("not-svg.svg", False),
        ("example.svg", True),
        ("example-utf8-bom.svg", True),
    ),
)
@pytest.mark.usefixtures("ngw_resource_group")
def test_create(name, ok, ngw_webtest_app: WebTestApp, ngw_data_path, ngw_file_upload):
    rapi = ResourceAPI()
    svg = ngw_data_path / name
    meta = ngw_file_upload(svg)

    resp = rapi.create_request(
        "svg_marker_library",
        {"svg_marker_library": {"files": [meta]}},
        status=201 if ok else 422,
    )

    if not ok:
        return

    resid = resp.json["id"]
    content_exp = svg.read_bytes()

    resp = ngw_webtest_app.get(rapi.item_url(resid, f"file/{name}"), status=200)
    assert resp.body == content_exp

    resp = ngw_webtest_app.get(rapi.item_url(resid, "export"), status=200)
    with ZipFile(BytesIO(resp.body)) as z:
        assert len(z.infolist()) == 1
        # ".svg" extension not stripped in "files" attribute, so we get double
        content_act = z.read(name + ".svg")
        assert content_act == content_exp
