from contextlib import contextmanager
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from nextgisweb.env.test import sql_compare

from nextgisweb.feature_layer import Feature
from nextgisweb.feature_layer.aggregation import UniqueValuesSpec
from nextgisweb.spatial_ref_sys import SRS

from .. import PostgisLayer
from ..model import PostgisLayerField

pytestmark = pytest.mark.usefixtures("ngw_resource_defaults", "ngw_auth_administrator")


def compare_statement(statement, name):
    # Normalize generated bind names before sql_compare compiles the statement.
    statement = sa.text(str(statement.compile(dialect=postgresql.dialect(paramstyle="named"))))
    reference = Path(__file__).parent / "ref_dml" / f"{name}.sql"
    sql_compare([statement], reference)


@contextmanager
def mock_connection(layer):
    conn = Mock()

    @contextmanager
    def connect(*args, **kwargs):
        yield conn

    with patch.object(layer, "connect", connect):
        conn.execute.return_value.mappings.return_value = []
        conn.execute.return_value.all.return_value = []
        yield conn


@pytest.mark.parametrize("filtered", [False, True], ids=["unfiltered", "filtered"])
@pytest.mark.parametrize("operation", ["select", "update", "delete", "delete_all"])
def test_ref_dml(filtered, operation):
    layer = PostgisLayer(
        schema="public",
        table="features",
        column_id="id",
        column_geom="geom",
        geometry_type="POINT",
        geometry_srid=3857,
        srs=SRS(id=3857),
        fields=[PostgisLayerField(keyname="name", column_name="name")],
        where_expression="name <> 'hidden'" if filtered else None,
    )
    with mock_connection(layer) as conn:
        if operation == "select":
            for _ in layer.feature_query()():
                pass
        elif operation == "update":
            layer.feature_put(Feature(layer=layer, id=1, fields={"name": "updated"}))
        elif operation == "delete":
            layer.feature_delete(1)
        else:
            layer.feature_delete_all()

    conn.execute.assert_called_once()
    statement = conn.execute.call_args.args[0]
    suffix = "filtered" if filtered else "unfiltered"
    compare_statement(statement, f"{operation}.{suffix}")


def test_ref_select_order_alias_conflict():
    layer = PostgisLayer(
        schema="public",
        table="features",
        column_id="fld_fid",
        column_geom="geom",
        geometry_type="POINT",
        geometry_srid=3857,
        srs=SRS(id=3857),
        fields=[PostgisLayerField(keyname="name", column_name="id")],
    )
    with mock_connection(layer) as conn:
        query = layer.feature_query()
        query.order_by(("desc", "name"))
        list(query())

    conn.execute.assert_called_once()
    compare_statement(conn.execute.call_args.args[0], "select.alias_conflict")


def test_ref_aggregate_count_column():
    layer = PostgisLayer(
        schema="public",
        table="features",
        column_id="id",
        column_geom="geom",
        geometry_type="POINT",
        geometry_srid=3857,
        srs=SRS(id=3857),
        fields=[PostgisLayerField(keyname="count", column_name="count")],
    )
    with mock_connection(layer) as conn:
        spec = UniqueValuesSpec(field="count", order="count_asc")
        layer.feature_query().aggregate([(0, "unique_values", spec)])

    conn.execute.assert_called_once()
    compare_statement(conn.execute.call_args.args[0], "aggregate.count")
