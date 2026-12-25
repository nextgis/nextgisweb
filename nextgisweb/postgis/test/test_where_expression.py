import pytest
import sqlalchemy as sa
import transaction

from nextgisweb.env import DBSession

from nextgisweb.core.exception import ValidationError
from nextgisweb.feature_layer import Feature
from nextgisweb.feature_layer.aggregation import UniqueValuesSpec

from .. import PostgisConnection, PostgisLayer
from ..aggregation import UniqueValuesAggregation
from ..where_sql import WhereAllowlist

pytestmark = pytest.mark.usefixtures("ngw_resource_defaults", "ngw_auth_administrator")


@pytest.fixture
def layer(postgis_filter_layer_id):
    # Reset state committed by previous tests
    with transaction.manager:
        obj = PostgisLayer.filter_by(id=postgis_filter_layer_id).one()
        obj.where_expression = None
        obj.connection.where_allowlist = WhereAllowlist()
    return PostgisLayer.filter_by(id=postgis_filter_layer_id).one()


def allowlist(functions=(), operators=()):
    return {"functions": list(functions), "operators": list(operators)}


def set_where_expression(layer: PostgisLayer, expression: str):
    layer.where_expression = expression
    validated = layer.validate_where_expression()
    return validated.expression if validated is not None else None


def fetch_fids(layer: PostgisLayer) -> list[int]:
    return [feature.id for feature in layer.feature_query()()]


def test_where_expression(layer):
    set_where_expression(layer, "fld_age >= 30")
    assert fetch_fids(layer) == [2, 3, 5]


def test_stored_where_rejects_qualified_column(layer):
    layer.where_expression = "src.fld_age >= 30"
    with pytest.raises(ValidationError, match="must be unqualified"):
        fetch_fids(layer)


def test_where_with_filter_expression(layer):
    fquery = layer.feature_query()
    fquery.set_filter_program(layer.filter_parser.parse(["all", ["==", ["get", "city"], "NYC"]]))
    set_where_expression(layer, "fld_age > 30")
    assert [feature.id for feature in fquery()] == [3, 5]


def test_order_by_column_named_like_output_alias(layer):
    layer.column_id = "fld_age"
    layer.field_by_keyname("name").column_name = "id"
    query = layer.feature_query()
    query.order_by(("desc", "name"))

    assert [feature.id for feature in query()] == [32, 28, 35, 30, 25]


def test_where_total_count(layer):
    set_where_expression(layer, "fld_city = 'NYC'")
    assert layer.feature_query()().total_count == 3


def test_where_extent(layer):
    full_extent = layer.extent

    set_where_expression(layer, "fld_age >= 32")
    for extent in (layer.extent, layer.feature_query()().extent):
        assert extent["minLon"] > full_extent["minLon"]
        assert extent["minLat"] > full_extent["minLat"]
        assert extent["maxLon"] == pytest.approx(full_extent["maxLon"])
        assert extent["maxLat"] == pytest.approx(full_extent["maxLat"])


def test_where_feature_endpoint(layer, ngw_webtest_app):
    url = f"/api/resource/{layer.id}"

    ngw_webtest_app.put(
        url,
        json={"postgis_layer": {"where_expression": "fld_age >= 30"}},
        status=200,
    )

    resp = ngw_webtest_app.get(f"{url}/feature/", status=200)
    assert [f["id"] for f in resp.json] == [2, 3, 5]


@pytest.mark.parametrize(
    "expression, operators, expected_status",
    (
        (None, (), None),
        ("fld_age >= 30", (), "success"),
        ("fld_age > 1000", (), "success"),
        ("fld_city::integer > 0", (), "error"),
        ("fld_city ~ '^NY'", ("~",), "success"),
    ),
)
def test_where_diagnostics(expression, operators, expected_status, layer, ngw_webtest_app):
    if operators:
        ngw_webtest_app.put(
            f"/api/resource/{layer.connection_id}",
            json={"postgis_connection": {"where_allowlist": allowlist(operators=operators)}},
            status=200,
        )
    if expression is not None:
        ngw_webtest_app.put(
            f"/api/resource/{layer.id}",
            json={"postgis_layer": {"where_expression": expression}},
            status=200,
        )

    result = ngw_webtest_app.post(
        "/api/component/postgis/check",
        json={"layer": {"id": layer.id}},
        status=200,
    ).json
    checks = [check for check in result["checks"] if check["title"] == "WHERE expression"]
    if expected_status is None:
        assert checks == []
    else:
        assert len(checks) == 1
        assert checks[0]["status"] == expected_status
        if expected_status == "error":
            assert "invalid input syntax" in checks[0]["messages"][0]["text"]


@pytest.mark.parametrize(
    "expression, expected_status",
    (("fld_age >= 30", "success"), ("fld_age >= 30; SELECT 1", "error")),
)
def test_where_diagnostics_unsaved_layer(layer, ngw_webtest_app, expression, expected_status):
    result = ngw_webtest_app.post(
        "/api/component/postgis/check",
        json={
            "connection": {"id": layer.connection_id},
            "layer": {
                "schema": layer.schema,
                "table": layer.table,
                "column_id": layer.column_id,
                "column_geom": layer.column_geom,
                "geometry_type": layer.geometry_type,
                "geometry_srid": layer.geometry_srid,
                "fields": [],
                "where_expression": expression,
            },
        },
        status=200,
    ).json
    check = next(check for check in result["checks"] if check["title"] == "WHERE expression")
    assert check["status"] == expected_status


def test_where_aggregate(layer, ngw_webtest_app):
    url = f"/api/resource/{layer.id}"

    ngw_webtest_app.put(
        url,
        json={"postgis_layer": {"where_expression": "fld_city = 'NYC'"}},
        status=200,
    )

    result = ngw_webtest_app.post(
        f"{url}/feature/aggregate",
        json={
            "items": [
                {"type": "min_max", "field": "age"},
                {"type": "sum", "field": "age"},
                {"type": "unique_values", "field": "city"},
            ]
        },
        status=200,
    ).json
    assert result["items"][:2] == [
        {"type": "min_max", "min": 25, "max": 35},
        {"type": "sum", "sum": 92},
    ]
    assert result["items"][2] == {
        "type": "unique_values",
        "buckets": [{"key": "NYC", "count": 3}],
        "overflow": False,
    }


@pytest.mark.parametrize(
    "order, expected",
    (
        ("value_asc", [1, 2, 3, 4]),
        ("value_desc", [4, 3, 2, 1]),
        ("count_asc", [3, 2, 4, 1]),
        ("count_desc", [1, 2, 4, 3]),
    ),
)
def test_aggregate_column_named_count(layer, engine, order, expected):
    source = sa.values(sa.column("count", sa.Integer), name="sample").data(
        [(1,), (1,), (1,), (2,), (2,), (3,), (4,), (4,)]
    )
    spec = UniqueValuesSpec(field="age", order=order)
    with engine.connect() as conn:
        result = UniqueValuesAggregation(layer).execute_aggregate(
            {"age": sa.column("count")},
            [],
            spec,
            lambda query: conn.execute(query.select_from(source)),
        )
    assert [bucket.key for bucket in result.buckets] == expected


def test_where_extra_function(layer):
    layer.connection.where_allowlist = WhereAllowlist(functions=["ascii"])
    set_where_expression(layer, "ascii(fld_city) = 78")
    assert fetch_fids(layer) == [1, 3, 5]

    # Changed bypassing the API, the query must still fail
    layer.connection.where_allowlist = WhereAllowlist()
    with pytest.raises(ValidationError, match="ascii"):
        fetch_fids(layer)


def test_where_extra_operator(layer):
    layer.connection.where_allowlist = WhereAllowlist(operators=["~"])
    set_where_expression(layer, "fld_city ~ '^NY'")
    assert fetch_fids(layer) == [1, 3, 5]

    layer.connection.where_allowlist = WhereAllowlist()
    with pytest.raises(ValidationError, match="~"):
        fetch_fids(layer)


def test_where_serializer(layer, ngw_webtest_app):
    url = f"/api/resource/{layer.id}"

    ngw_webtest_app.put(
        url,
        json={"postgis_layer": {"where_expression": "  fld_age >= 30  "}},
        status=200,
    )
    resp = ngw_webtest_app.get(url, status=200)
    layer = PostgisLayer.filter_by(id=layer.id).one()
    assert resp.json["postgis_layer"]["where_expression"] == "fld_age >= 30"
    assert fetch_fids(layer) == [2, 3, 5]

    resp = ngw_webtest_app.put(
        url,
        json={"postgis_layer": {"where_expression": "src.fld_age >= 30"}},
        status=422,
    )
    assert "must be unqualified" in resp.json["message"]
    assert ngw_webtest_app.get(url, status=200).json["postgis_layer"]["where_expression"] == (
        "fld_age >= 30"
    )

    resp = ngw_webtest_app.put(
        url,
        json={"postgis_layer": {"where_expression": "id IN (SELECT 1)"}},
        status=422,
    )
    assert "Unsupported construct" in resp.json["message"]
    assert isinstance(resp.json["data"].get("offset"), int)

    ngw_webtest_app.put(
        url,
        json={"postgis_layer": {"where_expression": ""}},
        status=200,
    )
    resp = ngw_webtest_app.get(url, status=200)
    layer = PostgisLayer.filter_by(id=layer.id).one()
    assert resp.json["postgis_layer"]["where_expression"] is None
    assert layer.where_expression is None
    assert fetch_fids(layer) == [1, 2, 3, 4, 5]


def test_where_allowlisted_function(layer, ngw_webtest_app):
    curl = f"/api/resource/{layer.connection_id}"
    lurl = f"/api/resource/{layer.id}"
    expression = "regexp_replace(fld_city, 'N', 'X') = 'XYC'"

    resp = ngw_webtest_app.put(
        lurl, json={"postgis_layer": {"where_expression": expression}}, status=422
    )
    assert "Function 'regexp_replace' is not allowed" in resp.json["message"]

    ngw_webtest_app.put(
        curl,
        json={"postgis_connection": {"where_allowlist": allowlist(functions=["regexp_replace"])}},
        status=200,
    )
    DBSession.expire_all()
    ngw_webtest_app.put(lurl, json={"postgis_layer": {"where_expression": expression}}, status=200)

    DBSession.expire_all()
    assert fetch_fids(PostgisLayer.filter_by(id=layer.id).one()) == [1, 3, 5]


def test_connection_where_allowlist_functions_serializer(layer, ngw_webtest_app):
    connection_id = layer.connection_id
    curl = f"/api/resource/{connection_id}"
    lurl = f"/api/resource/{layer.id}"

    ngw_webtest_app.put(
        curl,
        json={
            "postgis_connection": {"where_allowlist": allowlist(functions=["Ascii", " my_func "])}
        },
        status=200,
    )
    resp = ngw_webtest_app.get(curl, status=200)
    assert resp.json["postgis_connection"]["where_allowlist"] == {
        "functions": ["Ascii", "my_func"],
        "operators": [],
    }
    DBSession.expire_all()
    stored = PostgisConnection.filter_by(id=connection_id).one().where_allowlist
    assert stored is not None
    assert stored.functions == ["Ascii", "my_func"]
    assert stored.operators == []

    ngw_webtest_app.put(
        lurl,
        json={"postgis_layer": {"where_expression": "ascii(fld_city) = 78"}},
        status=200,
    )

    DBSession.expire_all()
    resp = ngw_webtest_app.get(curl, status=200)
    assert resp.json["postgis_connection"]["where_allowlist"]["functions"] == ["Ascii", "my_func"]
    assert fetch_fids(PostgisLayer.filter_by(id=layer.id).one()) == [1, 3, 5]

    ngw_webtest_app.put(
        curl,
        json={"postgis_connection": {"where_allowlist": allowlist(functions=["ascii"])}},
        status=200,
    )
    DBSession.expire_all()
    assert fetch_fids(PostgisLayer.filter_by(id=layer.id).one()) == [1, 3, 5]


def test_connection_default_function_does_not_block(layer, ngw_webtest_app):
    ngw_webtest_app.put(
        f"/api/resource/{layer.id}",
        json={"postgis_layer": {"where_expression": "lower(fld_city) = 'nyc'"}},
        status=200,
    )
    curl = f"/api/resource/{layer.connection_id}"
    ngw_webtest_app.put(
        curl,
        json={"postgis_connection": {"where_allowlist": allowlist(functions=["ascii"])}},
        status=200,
    )

    resp = ngw_webtest_app.get(curl, status=200)
    assert resp.json["postgis_connection"]["where_allowlist"] == {
        "functions": ["ascii"],
        "operators": [],
    }

    DBSession.expire_all()
    assert fetch_fids(PostgisLayer.filter_by(id=layer.id).one()) == [1, 3, 5]


@pytest.mark.parametrize(
    "where_allowlist, message",
    (
        ({"functions": ["1bad"]}, "Invalid WHERE function: '1bad'."),
        ({"operators": ["bad;operator"]}, "Invalid WHERE operator: 'bad;operator'."),
        ({"functions": None}, "Expected `array`, got `null`"),
        ({"operators": None}, "Expected `array`, got `null`"),
        ({"unexpected": []}, "unexpected"),
    ),
)
def test_connection_where_allowlist_invalid(
    ngw_webtest_app, ngw_resource_group, where_allowlist, message
):
    resp = ngw_webtest_app.post(
        "/api/resource/",
        json={
            "resource": {
                "cls": "postgis_connection",
                "display_name": "invalid where allowlist",
                "parent": {"id": ngw_resource_group},
            },
            "postgis_connection": {
                "hostname": "localhost",
                "database": "database",
                "username": "username",
                "password": "password",
                "where_allowlist": where_allowlist,
            },
        },
        status=422,
    )
    assert message in resp.json["message"]


def test_connection_where_allowlist_operators_serializer(layer, ngw_webtest_app):
    curl = f"/api/resource/{layer.connection_id}"
    lurl = f"/api/resource/{layer.id}"

    ngw_webtest_app.put(
        curl,
        json={"postgis_connection": {"where_allowlist": allowlist(operators=[" ~ ", " !~* "])}},
        status=200,
    )
    resp = ngw_webtest_app.get(curl, status=200)
    assert resp.json["postgis_connection"]["where_allowlist"] == {
        "functions": [],
        "operators": ["!~*", "~"],
    }

    ngw_webtest_app.put(
        lurl,
        json={"postgis_layer": {"where_expression": "fld_city ~ '^NY'"}},
        status=200,
    )

    ngw_webtest_app.put(
        curl,
        json={"postgis_connection": {"where_allowlist": allowlist(operators=["~"])}},
        status=200,
    )
    DBSession.expire_all()
    assert fetch_fids(PostgisLayer.filter_by(id=layer.id).one()) == [1, 3, 5]


@pytest.mark.parametrize(
    "expression, functions, ids",
    (
        ("coalesce(fld_city, '') = 'NYC'", ["coalesce"], [1, 3, 5]),
        ("greatest(fld_age, 0) > 30", ["greatest"], [3, 5]),
        ("CURRENT_DATE > fld_birth_date", ["current_date"], [1, 2, 3, 4, 5]),
    ),
)
def test_where_function_like_constructs(layer, ngw_webtest_app, expression, functions, ids):
    # These are parsed into dedicated AST nodes rather than FuncCall, but they
    # are functions and must be checked against the allowlist at query time.
    ngw_webtest_app.put(
        f"/api/resource/{layer.id}",
        json={"postgis_layer": {"where_expression": expression}},
        status=200,
    )
    layer = PostgisLayer.filter_by(id=layer.id).one()
    assert layer.validate_where_expression().functions == tuple(functions)
    assert fetch_fids(layer) == ids


@pytest.mark.parametrize(
    "expression, ids",
    (
        ("CASE WHEN fld_age >= 30 THEN 1 ELSE 0 END = 1", [2, 3, 5]),
        ("fld_city::text = 'NYC'", [1, 3, 5]),
        ("fld_age IS NOT NULL", [1, 2, 3, 4, 5]),
    ),
)
def test_where_syntax_constructs(layer, ngw_webtest_app, expression, ids):
    # Grammar constructs need no allowlist entries and record no function names.
    ngw_webtest_app.put(
        f"/api/resource/{layer.id}",
        json={"postgis_layer": {"where_expression": expression}},
        status=200,
    )
    layer = PostgisLayer.filter_by(id=layer.id).one()
    assert layer.validate_where_expression().functions == ()
    assert fetch_fids(layer) == ids


def test_where_names_are_not_stored(layer):
    assert not hasattr(layer, "where_functions")
    assert not hasattr(layer, "where_operators")
    assert not hasattr(layer.connection, "where_functions")
    assert not hasattr(layer.connection, "where_operators")


@pytest.mark.parametrize(
    "expression, ids",
    (
        ("trim(fld_city) = 'NYC'", [1, 3, 5]),
        ("substring(fld_city FROM 1 FOR 2) = 'NY'", [1, 3, 5]),
        ("position('Y' IN fld_city) = 2", [1, 3, 5]),
        ("extract(year FROM fld_birth_date) > 0", [1, 2, 3, 4, 5]),
        ("fld_city LIKE 'N!%' ESCAPE '!' OR fld_city = 'NYC'", [1, 3, 5]),
    ),
)
def test_where_sql_syntax_functions(layer, ngw_webtest_app, expression, ids):
    ngw_webtest_app.put(
        f"/api/resource/{layer.id}",
        json={"postgis_layer": {"where_expression": expression}},
        status=200,
    )
    DBSession.expire_all()
    assert fetch_fids(PostgisLayer.filter_by(id=layer.id).one()) == ids


def test_where_write_respects_filter(layer):
    set_where_expression(layer, "fld_city = 'NYC'")

    # Not committed, so the shared layer is left intact
    with layer.connect(tx=True):
        layer.feature_put(Feature(layer=layer, id=2, fields={"name": "changed"}))
        layer.feature_put(Feature(layer=layer, id=1, fields={"name": "changed"}))
        layer.feature_delete(4)
        layer.feature_delete(3)
        visible_names = {f.id: f.fields["name"] for f in layer.feature_query()()}

        layer.feature_delete_all()
        assert fetch_fids(layer) == []

        layer.where_expression = None
        all_names = {f.id: f.fields["name"] for f in layer.feature_query()()}

    assert visible_names[1] == "changed"
    assert sorted(visible_names) == [1, 5]

    # Hidden features are neither updated nor deleted
    assert sorted(all_names) == [2, 4]
    assert all_names[2] != "changed"
