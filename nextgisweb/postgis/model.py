import re
from contextlib import contextmanager
from enum import Enum
from typing import ClassVar, Literal

import sqlalchemy as sa
import sqlalchemy.event as sa_event
import sqlalchemy.orm as orm
from msgspec import UNSET
from shapely.geometry import box
from sqlalchemy import alias, bindparam, func, select, sql, text
from sqlalchemy import and_ as sql_and
from sqlalchemy import or_ as sql_or
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.exc import NoSuchTableError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Mapped, mapped_column
from zope.interface import implementer

from nextgisweb.env import Base, gettext, gettextf
from nextgisweb.lib import saext
from nextgisweb.lib.geometry import Geometry
from nextgisweb.lib.logging import logger
from nextgisweb.lib.saext import postgres_url

from nextgisweb.auth import User
from nextgisweb.core.exception import ForbiddenError, ValidationError
from nextgisweb.feature_layer import (
    FID_KEY,
    FIELD_TYPE,
    GEOM_TYPE,
    Feature,
    FeatureLayerGeometryType,
    FeatureLayerTransactionContext,
    FeatureLayerWritableMixin,
    FeatureQueryIntersectsMixin,
    FeatureSet,
    IAggregatableFeatureQuery,
    IFeatureQuery,
    IFeatureQueryIntersects,
    IFeatureQueryOrderBy,
    IFilterableFeatureLayer,
    LayerField,
)
from nextgisweb.feature_layer.filter import FilterParser, text_search_match_clause
from nextgisweb.layer import IBboxLayer
from nextgisweb.resource import (
    ConnectionScope,
    CRUTypes,
    DataScope,
    Resource,
    ResourceGroup,
    ResourceScope,
    SAttribute,
    SColumn,
    Serializer,
    SRelationship,
    SResource,
)
from nextgisweb.spatial_ref_sys import SRS

from . import aggregation as postgis_aggregation
from .exception import ExternalDatabaseError
from .where import (
    DEFAULT_WHERE_FUNCTIONS,
    DEFAULT_WHERE_OPERATORS,
    WHERE_FUNCTION_NAME_RE,
    WHERE_OPERATOR_NAME_RE,
    ValidatedWhere,
    WhereAllowlist,
    validate_where_cached,
    validate_where_expression,
)

Base.depends_on("resource", "feature_layer")

st_force2d = func.st_force2d
st_transform = func.st_transform
st_extent = func.st_extent
st_setsrid = func.st_setsrid
st_xmax = func.st_xmax
st_xmin = func.st_xmin
st_ymax = func.st_ymax
st_ymin = func.st_ymin

geom_wkb_lr = text("ST_Transform(ST_GeomFromWKB(:wkb, :lsrs), :rsrs)")


GEOM_TYPE_DISPLAY = (
    gettext("Point"),
    gettext("Line"),
    gettext("Polygon"),
    gettext("Multipoint"),
    gettext("Multiline"),
    gettext("Multipolygon"),
    gettext("Point Z"),
    gettext("Line Z"),
    gettext("Polygon Z"),
    gettext("Multipoint Z"),
    gettext("Multiline Z"),
    gettext("Multipolygon Z"),
)


class DBConnection:
    def __init__(self, conn: sa.Connection):
        self._conn = conn
        self._has_changes = False

    @property
    def has_changes(self):
        return self._has_changes

    def execute(self, *args, update, **kwargs):
        self._has_changes = self._has_changes or update
        return self._conn.execute(*args, **kwargs)

    def commit(self, *args, **kwargs):
        return self._conn.commit(*args, **kwargs)


def _where_literal(expression: str) -> sa.ColumnElement[bool]:
    return sa.literal_column(f"({expression})", type_=sa.Boolean)


def _where_clause(layer) -> sa.ColumnElement[bool] | None:
    validated = layer.validate_where()
    if validated is None:
        return None

    return _where_literal(validated.expression)


def calculate_extent(layer, where=None, geomcol=None):
    tab = alias(layer._sa_table(True), name="src")

    if where is None:
        where = []
        if (clause := _where_clause(layer)) is not None:
            where.append(clause)

    if geomcol is None:
        geomcol = tab.columns[layer.column_geom]

    has_where = len(where) > 0

    # TODO: Why do we use ST_SetSRID(ST_Force2D(...), ...) here?
    extent_fn = st_extent(st_transform(st_setsrid(st_force2d(geomcol), layer.geometry_srid), 4326))

    if has_where:
        bbox = sql.select(extent_fn).where(sql_and(True, *where)).label("bbox")
    else:
        bbox = extent_fn.label("bbox")

    sq = select(bbox).subquery()

    fields = (
        st_xmax(sq.c.bbox),
        st_xmin(sq.c.bbox),
        st_ymax(sq.c.bbox),
        st_ymin(sq.c.bbox),
    )

    with layer.connect() as conn:
        maxLon, minLon, maxLat, minLat = conn.execute(select(*fields), update=False).first()

    extent = dict(minLon=minLon, maxLon=maxLon, minLat=minLat, maxLat=maxLat)

    return extent


def _setup_user_context(conn: sa.Connection, user: User) -> None:
    values = (
        ("nextgisweb.user_id", str(user.id)),
        ("nextgisweb.user_keyname", user.keyname),
        ("nextgisweb.user_oauth_subject", user.oauth_subject),
        ("nextgisweb.user_display_name", user.display_name),
    )
    pairs = [(key, value) for key, value in values if value is not None]

    params: dict[str, str] = {}
    statements: list[str] = []

    for i, (key, value) in enumerate(pairs):
        params[f"name{i}"] = key
        params[f"value{i}"] = value
        statements.append(f"set_config(:name{i}, :value{i}, true)")

    conn.execute(text("SELECT " + ", ".join(statements)), params)


class SSLMode(Enum):
    disable = "disable"
    allow = "allow"
    prefer = "prefer"
    require = "require"
    verify_ca = "verify-ca"
    verify_full = "verify-full"


class PostgisConnection(Resource):
    identity = "postgis_connection"
    cls_display_name = gettext("PostGIS connection")

    __scope__ = ConnectionScope

    hostname: Mapped[str] = mapped_column(sa.Unicode)
    database: Mapped[str] = mapped_column(sa.Unicode)
    username: Mapped[str] = mapped_column(sa.Unicode)
    password: Mapped[str] = mapped_column(sa.Unicode)
    port: Mapped[int | None] = mapped_column(sa.Integer)
    sslmode: Mapped[SSLMode | None] = mapped_column(saext.Enum(SSLMode))
    user_context: Mapped[bool] = mapped_column(sa.Boolean, default=False)
    where_allowlist: Mapped[dict[str, list[str]] | None] = mapped_column(JSONB, default=dict)

    @classmethod
    def check_parent(cls, parent):
        return isinstance(parent, ResourceGroup)

    def get_engine(self):
        from .component import PostgisComponent

        comp = PostgisComponent.current()

        # Need to check connection params to see if
        # they changed for each connection request
        credhash = (
            self.hostname,
            self.port,
            self.sslmode,
            self.database,
            self.username,
            self.password,
        )

        if self.id in comp._engine:
            engine = comp._engine[self.id]
            if engine._credhash == credhash:
                return engine
            else:
                comp._engine.pop(self.id).dispose()

        connect_timeout = int(comp.options["connect_timeout"].total_seconds())
        statement_timeout_ms = int(comp.options["statement_timeout"].total_seconds()) * 1000
        args = dict(
            connect_args=dict(
                connect_timeout=connect_timeout,
                options="-c statement_timeout=%d" % statement_timeout_ms,
            ),
        )
        if self.sslmode is not None:
            args["connect_args"]["sslmode"] = self.sslmode.value

        engine_url = postgres_url(
            host=self.hostname,
            port=self.port,
            database=self.database,
            username=self.username,
            password=self.password,
        )
        engine = sa.create_engine(engine_url, **args)

        resid = self.id

        @sa_event.listens_for(engine, "connect")
        def _connect(dbapi, record):
            logger.debug(
                "Resource #%d, pool 0x%x, connection 0x%x created", resid, id(dbapi), id(engine)
            )

        @sa_event.listens_for(engine, "checkout")
        def _checkout(dbapi, record, proxy):
            logger.debug(
                "Resource #%d, pool 0x%x, connection 0x%x retrieved", resid, id(dbapi), id(engine)
            )

        @sa_event.listens_for(engine, "checkin")
        def _checkin(dbapi, record):
            logger.debug(
                "Resource #%d, pool 0x%x, connection 0x%x returned", resid, id(dbapi), id(engine)
            )

        engine._credhash = credhash  # ty: ignore[unresolved-attribute]

        comp._engine[self.id] = engine
        return engine

    @contextmanager
    def connect(self, *, user: User | None = None):
        try:
            conn = self.get_engine().connect()
        except OperationalError:
            raise ValidationError(gettext("Cannot connect to the database!"))

        with conn:
            try:
                if self.user_context and user is not None:
                    _setup_user_context(conn, user)
                yield conn
            except SQLAlchemyError as exc:
                raise ExternalDatabaseError(sa_error=exc)


class SSLModeAttr(SColumn):
    ctypes = CRUTypes(SSLMode | None, SSLMode | None, SSLMode | None)


def _normalize_where_names(
    value: list[str] | None,
    pattern: re.Pattern[str],
    lowercase: bool,
    is_function: bool,
) -> list[str]:
    result: set[str] = set()
    for item in value or ():
        if not isinstance(item, str):
            if is_function:
                raise ValidationError(gettext("WHERE function name must be a string!"))
            raise ValidationError(gettext("WHERE operator name must be a string!"))
        name = item.strip().lower() if lowercase else item.strip().upper()
        if not name:
            continue
        if not pattern.fullmatch(name):
            if is_function:
                raise ValidationError(
                    gettext("Invalid WHERE function name: %(name)s") % dict(name=item)
                )
            raise ValidationError(
                gettext("Invalid WHERE operator name: %(name)s") % dict(name=item)
            )
        result.add(name)
    return sorted(result)


class WhereAllowlistAttr(SAttribute):
    def get(self, srlzr: Serializer) -> WhereAllowlist:
        value = srlzr.obj.where_allowlist or {}
        return WhereAllowlist(
            functions=list(value.get("functions") or []),
            operators=list(value.get("operators") or []),
        )

    def set(self, srlzr: Serializer, value: WhereAllowlist | None, *, create: bool):
        value = value or WhereAllowlist()
        allowlist = dict(
            functions=_normalize_where_names(value.functions, WHERE_FUNCTION_NAME_RE, True, True),
            operators=_normalize_where_names(
                value.operators, WHERE_OPERATOR_NAME_RE, False, False
            ),
        )
        if not create:
            self._check_layers(srlzr.obj, allowlist)
        srlzr.obj.where_allowlist = allowlist

    def _check_layers(self, connection: PostgisConnection, allowlist: dict[str, list[str]]):
        """Reject allowlist changes breaking existing layers"""

        functions = DEFAULT_WHERE_FUNCTIONS | frozenset(allowlist["functions"])
        operators = DEFAULT_WHERE_OPERATORS | frozenset(allowlist["operators"])

        broken = []
        query = PostgisLayer.filter(
            PostgisLayer.connection_id == connection.id,
            PostgisLayer.where_expression.isnot(None),
        ).order_by(PostgisLayer.id)
        for layer in query:
            try:
                validate_where_cached(layer.where_expression, functions, operators)
            except ValidationError:
                broken.append(layer.id)

        if broken:
            raise ValidationError(
                message=gettextf(
                    "The allowlist must include all functions and operators used in WHERE "
                    "expressions of layers using this connection. The change breaks layers: {}."
                )(", ".join(f"#{layer_id}" for layer_id in broken))
            )


class PostgisConnectionSerializer(Serializer, resource=PostgisConnection):
    hostname = SColumn(read=ConnectionScope.read, write=ConnectionScope.write)
    port = SColumn(read=ConnectionScope.read, write=ConnectionScope.write)
    sslmode = SSLModeAttr(read=ConnectionScope.read, write=ConnectionScope.write)
    username = SColumn(read=ConnectionScope.read, write=ConnectionScope.write)
    password = SColumn(read=ConnectionScope.read, write=ConnectionScope.write)
    database = SColumn(read=ConnectionScope.read, write=ConnectionScope.write)
    user_context = SColumn(read=ConnectionScope.read, write=ConnectionScope.write)
    where_allowlist = WhereAllowlistAttr(read=ConnectionScope.read, write=ConnectionScope.write)


class PostgisLayerField(LayerField):
    identity = "postgis_layer"

    __tablename__ = LayerField.__tablename__ + "_" + identity
    __mapper_args__ = dict(polymorphic_identity=identity)

    id: Mapped[int] = mapped_column(sa.ForeignKey(LayerField.id), primary_key=True)
    column_name: Mapped[str] = mapped_column(sa.Unicode)


@implementer(IFilterableFeatureLayer, IBboxLayer)
class PostgisLayer(FeatureLayerWritableMixin, Resource):
    identity = "postgis_layer"
    cls_display_name = gettext("PostGIS layer")

    __scope__ = DataScope

    connection_id: Mapped[int] = mapped_column(sa.ForeignKey(Resource.id))
    schema: Mapped[str] = mapped_column(sa.Unicode, default="public")
    table: Mapped[str] = mapped_column(sa.Unicode)
    column_id: Mapped[str] = mapped_column(sa.Unicode)
    column_geom: Mapped[str] = mapped_column(sa.Unicode)
    geometry_srid: Mapped[int] = mapped_column(sa.Integer)
    where_expression: Mapped[str | None] = mapped_column(sa.Text)

    __field_class__ = PostgisLayerField

    connection: Mapped[PostgisConnection] = orm.relationship(
        foreign_keys=connection_id,
        cascade="save-update,merge",
    )

    @classmethod
    def check_parent(cls, parent):
        return isinstance(parent, ResourceGroup)

    def allowed_where_functions(self) -> frozenset[str]:
        extra = (
            (self.connection.where_allowlist or {}).get("functions")
            if self.connection is not None
            else None
        )
        return DEFAULT_WHERE_FUNCTIONS | frozenset(extra or ())

    def allowed_where_operators(self) -> frozenset[str]:
        extra = (
            (self.connection.where_allowlist or {}).get("operators")
            if self.connection is not None
            else None
        )
        return DEFAULT_WHERE_OPERATORS | frozenset(extra or ())

    def validate_where(self) -> ValidatedWhere | None:
        """Validate the stored WHERE against the connection's current allowlist.

        Called on every feature query, so neither the expression nor the
        allowlist is duplicated on the layer. The worker-local cache is keyed by
        both, making a changed allowlist visible immediately.
        """
        expression = self.where_expression
        if expression is None:
            return None

        return validate_where_cached(
            expression,
            self.allowed_where_functions(),
            self.allowed_where_operators(),
        )

    def check_where(self, *, user: User | None = None) -> None:
        """Validate the WHERE expression and run it on the table to catch unknown columns"""
        validated = self.validate_where()
        if validated is None:
            return

        tab = alias(self._sa_table(), name="src")
        query = (
            sa.select(sa.literal(1))
            .select_from(tab)
            .where(_where_literal(validated.expression))
            .limit(0)
        )

        with self.connection.connect(user=user) as conn:
            try:
                conn.execute(query)
            except SQLAlchemyError as exc:
                orig = getattr(exc, "orig", None)
                diag = getattr(orig, "diag", None)
                reason = getattr(diag, "message_primary", None) or str(orig or exc)
                raise ValidationError(
                    message=gettextf("WHERE expression can't be evaluated on the table: {}")(
                        reason
                    ),
                    data=dict(attribute="where_expression"),
                ) from None

    @contextmanager
    def connect(self, tx=False, *, user: User | None = None):
        if getattr(self, "_conn", None) is not None:
            assert not tx
            yield self._conn
        else:
            with self.connection.connect(user=user) as conn:
                self._conn = DBConnection(conn)
                try:
                    yield self._conn
                    if not tx and self._conn.has_changes:
                        self._conn.commit()
                finally:
                    self._conn = None

    def setup(self):
        fdata = dict()
        for f in self.fields:
            fdata[f.keyname] = dict(
                (k, getattr(f, k))
                for k in (
                    "display_name",
                    "grid_visibility",
                    "lookup_table_id",
                )
            )

        for f in list(self.fields):
            self.fields.remove(f)

        self.feature_label_field = None

        with self.connection.connect() as conn:
            inspector = sa.inspect(conn.engine)
            try:
                columns = inspector.get_columns(self.table, self.schema)
            except NoSuchTableError:
                raise ValidationError(
                    gettext("Table '%(table)s' not found!")
                    % dict(table=f"{self.schema}.{self.table}")
                )

            # fmt: off
            result = conn.execute(text(
                """SELECT type, coord_dimension, srid FROM geometry_columns
                WHERE f_table_schema = :s
                    AND f_table_name = :t
                    AND f_geometry_column = :column
            """), dict(s=self.schema, t=self.table, column=self.column_geom))
            # fmt: on

            if row := result.mappings().first():
                geometry_srid = row["srid"]

                if geometry_srid == 0 and self.geometry_srid is None:
                    raise ValidationError(
                        gettext(
                            "SRID missing in geometry_columns table! You should specify it manually."
                        )
                    )

                if self.geometry_srid == 0:
                    raise ValidationError(gettext("0 is an invalid SRID."))

                self.geometry_srid = geometry_srid

                tab_geom_type = row["type"]

                if tab_geom_type == "GEOMETRY":
                    if self.geometry_type is None:
                        raise ValidationError(
                            gettext(
                                "Geometry type missing in geometry_columns table! You should specify it manually."
                            )
                        )
                else:
                    if row["coord_dimension"] == 3:
                        tab_geom_type += "Z"
                    self.geometry_type = tab_geom_type

            colfound_id = False
            colfound_geom = False

            for column in columns:
                if column["name"] == self.column_id:
                    if not isinstance(column["type"], sa.Integer):
                        raise ValidationError(
                            gettext("To use column as ID it should have integer type!")
                        )
                    colfound_id = True

                elif column["name"] == self.column_geom:
                    colfound_geom = True

                else:
                    if isinstance(column["type"], sa.BigInteger):
                        datatype = FIELD_TYPE.BIGINT
                    elif isinstance(column["type"], sa.Integer):
                        datatype = FIELD_TYPE.INTEGER
                    elif isinstance(column["type"], sa.Numeric):
                        datatype = FIELD_TYPE.REAL
                    elif isinstance(column["type"], (sa.String, UUID)):
                        datatype = FIELD_TYPE.STRING
                    elif isinstance(column["type"], sa.Date):
                        datatype = FIELD_TYPE.DATE
                    elif isinstance(column["type"], sa.Time):
                        datatype = FIELD_TYPE.TIME
                    elif isinstance(column["type"], sa.DateTime):
                        datatype = FIELD_TYPE.DATETIME
                    elif isinstance(column["type"], sa.Boolean):
                        datatype = FIELD_TYPE.BOOLEAN
                    elif isinstance(column["type"], (sa.JSON, JSONB)):
                        datatype = FIELD_TYPE.JSON
                    else:
                        logger.warning(f"Column type '{column['type']}' is not supported.")
                        continue

                    fopts = dict(display_name=column["name"])
                    if datatype == FIELD_TYPE.JSON and not isinstance(column["type"], JSONB):
                        # JSON object key order is not guaranteed, so string-based search can
                        # be unreliable. jsonb stores a normalized binary representation, which
                        # avoids ordering issues and is safe for text search.
                        fopts["text_search"] = False
                    if prev := fdata.get(column["name"]):
                        fopts.update(prev)
                    self.fields.append(
                        PostgisLayerField(
                            keyname=column["name"],
                            datatype=datatype,
                            column_name=column["name"],
                            **fopts,
                        )
                    )

            if not colfound_id:
                raise ValidationError(
                    gettext("Column '%(column)s' not found!") % dict(column=self.column_id)
                )

            if not colfound_geom:
                raise ValidationError(
                    gettext("Column '%(column)s' not found!") % dict(column=self.column_geom)
                )

    def get_info(self):
        return super().get_info() + (
            (
                gettext("Geometry type"),
                dict(zip(GEOM_TYPE.enum, GEOM_TYPE_DISPLAY))[self.geometry_type],
            ),
        )

    # IFeatureLayer

    @property
    def feature_query(self):
        class BoundFeatureQuery(FeatureQueryBase):
            layer = self
            # TODO: support from spatial_ref_sys table
            srs_supported = (self.srs_id,)

        return BoundFeatureQuery

    @property
    def filter_parser(self):
        return FilterParser.from_resource(self)

    # IWritableFeatureLayer

    def _sa_table(self, init_columns=False):
        cols = []
        if init_columns:
            cols.extend([sa.sql.column(f.column_name) for f in self.fields])
            cols.append(sa.sql.column(self.column_id))
            cols.append(sa.sql.column(self.column_geom))

        qname = sa.sql.quoted_name(self.table, quote=True)
        qschema = sa.sql.quoted_name(self.schema, quote=True)
        return sa.sql.table(qname, *cols, schema=qschema)

    def _where_restrict(self, stmt):
        """Restrict UPDATE or DELETE to rows matching the WHERE filter"""
        if (clause := _where_clause(self)) is not None:
            stmt = stmt.where(clause)
        return stmt

    def _makevals(self, feature):
        values = dict()

        for f in self.fields:
            if f.keyname in feature.fields.keys():
                values[f.column_name] = feature.fields[f.keyname]

        if (geom := feature.geom) is not UNSET:
            if geom is None:
                values[self.column_geom] = None
            else:
                values[self.column_geom] = geom_wkb_lr.bindparams(
                    bindparam("wkb", geom.wkb, unique=True),
                    bindparam("lsrs", self.srs_id, unique=True),
                    bindparam("rsrs", self.geometry_srid, unique=True),
                )

        return values

    @contextmanager
    def _connection_context(self, user: User | None = None):
        with self.connect(tx=True, user=user) as conn:
            yield
            if conn.has_changes:
                conn.commit()

    def feature_transaction_enter(self, ftxn: FeatureLayerTransactionContext) -> None:
        super().feature_transaction_enter(ftxn)
        source = ftxn.source
        user = getattr(source, "user", None) if source is not None else None
        ftxn.enter_context(self._connection_context(user))

    def feature_put(self, feature):
        """Update existing object

        :param feature: object description
        :type feature:  Feature
        """
        values = self._makevals(feature)
        if len(values) == 0:
            return  # Nothing to update
        tab = alias(self._sa_table(True), name="src")
        idcol = tab.columns[self.column_id]
        stmt = self._where_restrict(sa.update(tab).values(values).where(idcol == feature.id))

        with self.connect() as conn:
            conn.execute(stmt, update=True)

    def feature_create(self, feature):
        """Insert new object to DB which is described in feature

        :param feature: object description
        :type feature:  Feature

        :return:    inserted object ID
        """
        idcol = sa.sql.column(self.column_id)
        tab = self._sa_table(True)
        stmt = sa.insert(tab).values(self._makevals(feature)).returning(idcol)

        with self.connect() as conn:
            fid = conn.execute(stmt, update=True).scalar()
        return fid

    def feature_delete(self, feature_id):
        """Remove record with id

        :param feature_id: record id
        :type feature_id:  int or bigint
        """
        tab = alias(self._sa_table(True), name="src")
        idcol = tab.columns[self.column_id]
        stmt = self._where_restrict(sa.delete(tab).where(idcol == feature_id))

        with self.connect() as conn:
            conn.execute(stmt, update=True)

    def feature_delete_all(self):
        """Remove all records from a layer"""
        tab = alias(self._sa_table(), name="src")
        stmt = self._where_restrict(sa.delete(tab))

        with self.connect() as conn:
            conn.execute(stmt, update=True)

    # IBboxLayer
    @property
    def extent(self):
        return calculate_extent(self)


DataScope.read.require(ConnectionScope.connect, attr="connection", cls=PostgisLayer)


class GeometryTypeAttr(SAttribute):
    ctypes = CRUTypes(
        FeatureLayerGeometryType | None,
        FeatureLayerGeometryType,
        FeatureLayerGeometryType | None,
    )


class GeometrySridAttr(SAttribute):
    ctypes = CRUTypes(int | None, int, int | None)


class FieldsAttr(SAttribute):
    def set(
        self,
        srlzr: Serializer,
        value: Literal["update", "keep"],
        *,
        create: bool,
    ):
        if value == "update":
            if srlzr.obj.connection.has_permission(ConnectionScope.connect, srlzr.user):
                srlzr.obj.setup()
            else:
                raise ForbiddenError()


class WhereExpressionAttr(SAttribute):
    ctypes = CRUTypes(str | None, str | None, str | None)

    def set(self, srlzr: Serializer, value: str | None, *, create: bool):
        value = value.strip() if value is not None else None
        if not value:
            srlzr.obj.where_expression = None
            return

        validated = validate_where_expression(
            value,
            srlzr.obj.allowed_where_functions(),
            srlzr.obj.allowed_where_operators(),
        )
        srlzr.obj.where_expression = validated.expression


class PostgisLayerSerializer(Serializer, resource=PostgisLayer):
    connection = SResource(read=ResourceScope.read, write=ResourceScope.update)
    schema = SColumn(read=ResourceScope.read, write=ResourceScope.update)
    table = SColumn(read=ResourceScope.read, write=ResourceScope.update)
    column_id = SColumn(read=ResourceScope.read, write=ResourceScope.update)
    column_geom = SColumn(read=ResourceScope.read, write=ResourceScope.update)
    geometry_type = GeometryTypeAttr(read=ResourceScope.read, write=ResourceScope.update)
    geometry_srid = GeometrySridAttr(read=ResourceScope.read, write=ResourceScope.update)
    srs = SRelationship(read=ResourceScope.read, write=ResourceScope.update)
    where_expression = WhereExpressionAttr(read=ResourceScope.read, write=ResourceScope.update)

    fields = FieldsAttr(read=None, write=ResourceScope.update)

    def deserialize(self) -> None:
        super().deserialize()

        # The expression depends on the connection and table too
        if self.obj.where_expression is not None and any(
            getattr(self.data, name, UNSET) is not UNSET
            for name in ("connection", "schema", "table", "where_expression")
        ):
            try:
                self.obj.check_where(user=self.user)
            except ValidationError as exc:
                exc.data.setdefault("attribute", "where_expression")
                raise


@implementer(
    IFeatureQuery,
    IFeatureQueryIntersects,
    IFeatureQueryOrderBy,
    IAggregatableFeatureQuery,
)
class FeatureQueryBase(FeatureQueryIntersectsMixin):
    layer: ClassVar[PostgisLayer]

    def __init__(self):
        super().__init__()

        self._srs = None
        self._geom = None
        self._geom_format = "WKB"
        self._box = None

        self._fields = None
        self._limit = None
        self._offset = None

        self._filter_program = None
        self._text_search_context = None

        self._order_by = None

    def srs(self, srs):
        self._srs = srs

    def geom(self):
        self._geom = True

    def geom_format(self, geom_format):
        self._geom_format = geom_format

    def box(self):
        self._box = True

    def fields(self, *args):
        self._fields = args

    def limit(self, limit, offset=0):
        self._limit = limit
        self._offset = offset

    def set_filter_program(self, program):
        self._filter_program = program

    def set_text_search_context(self, spec):
        self._text_search_context = spec

    def order_by(self, *args):
        self._order_by = args

    supported_aggregations = list(postgis_aggregation.postgis_aggregations.keys())

    def aggregate(self, specs):
        return postgis_aggregation.aggregate(self, specs)

    def build_query_context(self):
        """Return (tab, col_map, where) for use in feature query and aggregation."""
        tab = alias(self.layer._sa_table(True), name="src")

        idcol = tab.columns[self.layer.column_id]
        geomcol = tab.columns[self.layer.column_geom]

        col_map = {"id": idcol}
        for field in self.layer.fields:
            col_map[field.keyname] = tab.columns[field.column_name]

        where: list[sa.ColumnElement[bool]] = [idcol.isnot(None)]

        if (clause := _where_clause(self.layer)) is not None:
            where.append(clause)

        if self._filter_program is not None:
            virtual_operands_mapping = {"fid": idcol}
            clause = self._filter_program.to_clause(col_map, virtual_operands_mapping)
            if clause is not None:
                where.append(clause)

        if self._intersects:
            int_srid = self._intersects.srid
            if int_srid is None:
                int_srid = self.layer.srs_id

            reproject = int_srid != self.layer.geometry_srid
            int_srs = SRS.filter_by(id=int_srid).one() if reproject else self.layer.srs

            int_geom = func.st_geomfromtext(self._intersects.wkt)
            if int_srs.is_geographic:
                # Prevent tolerance condition error
                bound_geom = func.st_makeenvelope(-180, -89.9, 180, 89.9)
                int_geom = func.st_intersection(bound_geom, int_geom)
            int_geom = st_setsrid(int_geom, int_srs.id)
            if reproject:
                int_geom = st_transform(int_geom, self.layer.geometry_srid)

            where.append(func.st_intersects(geomcol, int_geom))

        gt = self.layer.geometry_type
        if gt in GEOM_TYPE.has_z:
            gt = re.sub(r"Z$", "", gt)
            ndims = 3
        else:
            ndims = 2

        where.append(
            sql_or(
                geomcol.is_(None),
                sql_and(
                    func.geometrytype(geomcol) == text(f"'{gt}'"),
                    func.st_ndims(geomcol) == text(str(ndims)),
                ),
            )
        )

        self._search_flags = None
        if self._text_search_context is not None:
            spec = self._text_search_context
            flags = [
                (
                    fld.id,
                    text_search_match_clause(
                        tab.columns[fld.column_name],
                        spec.value,
                        case_sensitive=spec.case_sensitive,
                        keys_by_field=spec.keys_by_field.get(fld.keyname),
                    ),
                )
                for fld in self.layer.fields
                if fld.text_search
            ]
            self._search_flags = flags or None

        return tab, col_map, where

    def __call__(self):
        tab, col_map, where = self.build_query_context()

        idcol = tab.columns[self.layer.column_id]
        geomcol = tab.columns[self.layer.column_geom]

        columns = [idcol.label("id")]

        srs = self.layer.srs if self._srs is None else self._srs

        if srs.id != self.layer.geometry_srid:
            geomexpr = st_transform(geomcol, srs.id)
        else:
            geomexpr = geomcol

        if self._geom:
            if self._geom_format == "WKB":
                geomexpr = func.st_asbinary(geomexpr, "NDR")
            else:
                geomexpr = func.st_astext(geomexpr)

            columns.append(geomexpr.label("geom"))

        selected_fields = []
        for idx, fld in enumerate(self.layer.fields):
            if self._fields is None or fld.keyname in self._fields:
                label = f"fld_{idx}"
                columns.append(tab.columns[fld.column_name].label(label))
                selected_fields.append((fld.keyname, label))

        search_flags: list[tuple[str, int]] = []
        if self._search_flags:
            for idx, (fld_id, pred) in enumerate(self._search_flags, start=1):
                label = f"tsc_{idx}"
                search_flags.append((label, fld_id))
                columns.append(sa.case((pred, sa.true()), else_=sa.false()).label(label))

        if self._box:
            columns.extend(
                (
                    st_xmin(geomexpr).label("box_left"),
                    st_ymin(geomexpr).label("box_bottom"),
                    st_xmax(geomexpr).label("box_right"),
                    st_ymax(geomexpr).label("box_top"),
                )
            )

        order_criterion = []
        if self._order_by:
            for order, k in self._order_by:
                if k is FID_KEY:
                    col = idcol
                else:
                    field = self.layer.field_by_keyname(k)
                    assert isinstance(field, PostgisLayerField)
                    col = tab.columns[field.column_name]
                order_criterion.append(dict(asc=sa.asc, desc=sa.desc)[order](col))
        order_criterion.append(idcol)
        search_flags_ref = search_flags

        class QueryFeatureSet(FeatureSet):
            layer = self.layer
            search_flags = search_flags_ref

            _geom = self._geom
            _geom_format = self._geom_format
            _box = self._box
            _fields = self._fields
            _limit = self._limit
            _offset = self._offset

            def __iter__(self):
                query = (
                    sql.select(*columns)
                    .limit(self._limit)
                    .offset(self._offset)
                    .order_by(*order_criterion)
                )

                if len(where) > 0:
                    query = query.where(sql_and(*where))

                with self.layer.connect() as conn:
                    result = conn.execute(query, update=False)
                    for row in result.mappings():
                        fdict = dict((keyname, row[label]) for keyname, label in selected_fields)

                        if self._geom:
                            if (geom_data := row.geom) is None:
                                geom = None
                            elif self._geom_format == "WKB":
                                # TODO: bytes(...) can be removed after psycopg3 upgrade
                                geom = Geometry.from_wkb(bytes(geom_data), validate=False)
                            elif self._geom_format == "WKT":
                                geom = Geometry.from_wkt(geom_data, validate=False)
                            else:
                                raise NotImplementedError
                        else:
                            geom = UNSET

                        if self._box and row.box_left is not None:
                            _box = box(row.box_left, row.box_bottom, row.box_right, row.box_top)
                        else:
                            _box = None

                        search_context = (
                            [fid for label, fid in self.search_flags if row[label]]
                            if self.search_flags
                            else None
                        )

                        yield Feature(
                            layer=self.layer,
                            id=row.id,
                            fields=fdict,
                            geom=geom,
                            box=_box,
                            search_context=search_context,
                        )

            @property
            def total_count(self):
                with self.layer.connect() as conn:
                    query = sql.select(func.count(idcol))
                    if len(where) > 0:
                        query = query.where(sql_and(*where))
                    result = conn.execute(query, update=False)
                    return result.scalar()

            @property
            def extent(self):
                return calculate_extent(self.layer, where, geomcol)

        return QueryFeatureSet()
