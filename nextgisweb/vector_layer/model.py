import re
from collections.abc import Callable, Iterable, Iterator
from functools import partial
from itertools import chain
from pathlib import Path
from typing import Any, Self

import sqlalchemy as sa
import sqlalchemy.event as sa_event
import sqlalchemy.orm as orm
from msgspec import UNSET, Struct, UnsetType
from osgeo import gdal, ogr
from sqlalchemy import CursorResult, Executable, inspect, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import TypeEngine
from zope.interface import implementer
from zope.sqlalchemy import mark_changed

from nextgisweb.env import COMP_ID, Base, DBSession, gettext
from nextgisweb.lib import saext
from nextgisweb.lib.geometry import Geometry
from nextgisweb.lib.i18n import TrStr

from nextgisweb.core import CoreComponent
from nextgisweb.core.exception import ValidationError as VE
from nextgisweb.core.storage import StorageEstimateResult, storage_estimate_hook
from nextgisweb.feature_layer import (
    FIELD_TYPE,
    GEOM_TYPE,
    Feature,
    FeatureLayerEditableFieldsMixin,
    FeatureLayerGeometryType,
    FeatureLayerMixin,
    FeatureLayerWritableMixin,
    IFilterableFeatureLayer,
    LayerField,
)
from nextgisweb.feature_layer.exception import FeatureNotFound, RestoreNotDeleted
from nextgisweb.feature_layer.versioning import (
    FeatureCreate,
    FeatureDelete,
    FeatureRestore,
    FeatureUpdate,
    FVersioningExtensionMixin,
    FVersioningFeatureSummary,
    FVersioningMixin,
    FVersioningNotEnabled,
    FVersioningNotImplemented,
    FVersioningOutOfRange,
    OperationFieldValue,
    fversioning_guard,
)
from nextgisweb.file_upload import FileUpload, FileUploadRef
from nextgisweb.file_upload.exception import UnsupportedFile
from nextgisweb.jsrealm import icon
from nextgisweb.layer import IBboxLayer
from nextgisweb.resource import (
    CRUTypes,
    DataScope,
    Resource,
    ResourceGroup,
    ResourceRef,
    ResourceScope,
    SAttribute,
    Serializer,
    SRelationship,
)

from ..feature_layer.filter import FilterParser
from .component import VectorLayerComponent
from .feature_query import Extent, FeatureQueryBase, calculate_extent
from .kind_of_data import VectorLayerData
from .ogrloader import (
    CastAutoYesNo,
    CastGeometryType,
    FidSource,
    FixErrors,
    LoaderParams,
    OGRLoader,
)
from .util import (
    DRIVERS,
    FIELD_TYPE_2_DB,
    FIELD_TYPE_SIZE,
    SCHEMA,
    msg_supported_formats,
    read_dataset_vector,
    uuid_hex,
)
from .vlschema import VLSchema

Base.depends_on("resource", "feature_layer")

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
    gettext("None"),
)


class VectorLayerField(LayerField):
    identity = "vector_layer"

    __tablename__ = LayerField.__tablename__ + "_" + identity
    __mapper_args__ = {"polymorphic_identity": identity}

    id: Mapped[int] = mapped_column(sa.ForeignKey(LayerField.id), primary_key=True)
    fld_uuid: Mapped[str] = mapped_column(sa.Unicode(32))

    def __init__(self, *args: Any, **kwagrs: Any) -> None:
        if "fld_uuid" not in kwagrs:
            kwagrs["fld_uuid"] = uuid_hex()
        super().__init__(*args, **kwagrs)


def vlschema_autoflush(func: Callable) -> Callable:
    def wrapped(*args: Any, **kwargs: Any) -> Callable:
        _vlschema_autoflush(args[0])
        return func(*args, **kwargs)

    return wrapped


def _vlschema_autoflush(res: "VectorLayer") -> None:
    insp = inspect(res)
    assert insp is not None
    session = insp.session
    if session._flushing:
        return

    assert session, f"{res} not in a session"
    assert res not in session.deleted, f"{res} is deleted"
    if insp.pending or session.is_modified(res):
        assert session.autoflush
        session.flush()


@implementer(IFilterableFeatureLayer, IBboxLayer)
class VectorLayer(
    FVersioningMixin,
    FeatureLayerWritableMixin,
    FeatureLayerEditableFieldsMixin,
    Resource,
):
    identity = "vector_layer"
    cls_display_name = gettext("Vector layer")
    cls_order = 60

    __scope__ = DataScope
    __allow_none_geometry__ = True

    tbl_uuid: Mapped[str] = mapped_column(sa.Unicode(32))

    __table_args__ = (
        sa.CheckConstraint(
            "(geometry_type = 'NONE') = (srs_id IS NULL)",
            name="vector_layer_geom_type_srs_check",
        ),
    )

    __field_class__ = VectorLayerField

    __icon_geometry_type = {
        i: icon(f"resource/vector_layer-{GEOM_TYPE.base_type[i].lower()}")
        for i in GEOM_TYPE.enum
        if i != GEOM_TYPE.NONE
    }

    def __init__(self, *args: Any, **kwagrs: Any) -> None:
        if "tbl_uuid" not in kwagrs:
            kwagrs["tbl_uuid"] = uuid_hex()
        super().__init__(*args, **kwagrs)

    @classmethod
    def check_parent(cls, parent: Resource) -> bool:
        return isinstance(parent, ResourceGroup)

    def icon(self) -> str:
        return self.__icon_geometry_type.get(self.geometry_type) or super().icon()

    def get_info(self) -> tuple[tuple[TrStr, Any]]:
        return super().get_info() + (
            (
                gettext("Geometry type"),
                dict(zip(GEOM_TYPE.enum, GEOM_TYPE_DISPLAY))[self.geometry_type],
            ),
            (gettext("Feature count"), self.feature_query()().total_count),
            *self.fversioning_info(),
        )

    @property
    def _tablename(self) -> str:
        return "layer_%s" % self.tbl_uuid

    def _write_initial(self, loader: OGRLoader) -> None:
        session = self.require_session()

        self.geometry_type = loader.geometry_type
        none_geom = self.geometry_type == GEOM_TYPE.NONE
        if none_geom:
            self.srs = None

        self.fields[:] = [
            VectorLayerField(
                keyname=lf.name,
                datatype=lf.datatype,
                display_name=lf.name,
            )
            for lf in loader.fields.values()
        ]

        session.flush()

        srs = self.srs
        vls = self.vlschema()
        schema = vls.ctab.schema
        table = vls.ctab.name
        connection = session.connection()

        tab_sn = f"{schema}.{table}"
        seq_sn = f"{schema}.{vls.cseq.name}"
        load_fid = loader.fid_field is not None

        vcolumns = [sa.column("id")]
        qparams = dict[str, sa.ColumnElement](
            id=sa.bindparam("id") if load_fid else sa.literal_column(f"nextval('{seq_sn}')")
        )

        if not none_geom:
            vcolumns.append(sa.column("geom"))
            qparams["geom"] = sa.func.ST_GeomFromWKB(sa.bindparam("geom"), sa.text(str(srs.id)))

        fld_alias = dict[int, str]()
        for lf in loader.fields.values():
            fcol = vls.ctab.fields[lf.name].name
            vcolumns.append(sa.column(fcol))
            alias = fld_alias[lf.idx] = str(lf)
            bp = sa.bindparam(alias)
            qparams[fcol] = sa.type_coerce(bp, JSONB()) if lf.datatype == FIELD_TYPE.JSON else bp

        vtable = sa.table(table, *vcolumns, schema=schema)
        query_insert = sa.insert(vtable).values(**qparams)
        chunk = list[dict[str, Any]]()

        def insert_feature(data: dict[str, Any] | None = None, *, flush: bool = False) -> None:
            if data is not None:
                chunk.append(data)
            if len(chunk) >= 1000 or (flush and len(chunk) > 0):
                connection.execute(query_insert, chunk)
                chunk.clear()

        for fid, geom_bytes, data in loader.load(srs=self.srs, fld_alias=fld_alias):
            if load_fid:
                data["id"] = fid
            if not none_geom:
                data["geom"] = geom_bytes
            insert_feature(data)
        insert_feature(flush=True)

        # Set sequence next value
        if loader.fid_field is not None:
            max_fid = connection.scalar(sa.text(f"SELECT COALESCE(MAX(id), 0) FROM {tab_sn}"))
            sql_alter_seq = f"ALTER SEQUENCE {seq_sn} RESTART WITH {max_fid + 1}"
            connection.execute(sa.text(sql_alter_seq))

        if self.fversioning:
            session.execute(vls.dml_initfill())

    def from_source(
        self,
        source: Path | str | gdal.Dataset | ogr.Layer,
        *,
        layer: str | int | UnsetType = UNSET,
        keep: bool = False,
        **kw: Any,
    ) -> Self:
        lp_kw = dict[str, Any]()
        for k in list(kw.keys()):
            if k in LoaderParams.__annotations__:
                if keep and k not in (
                    "fix_errors",
                    "skip_errors",
                    "skip_other_geometry_types",
                ):
                    raise VE(f"'{k}' parameter is not supported for adding features.")
                lp_kw[k] = kw.pop(k)
        if keep:
            lp_kw["field_filter"] = {f.keyname: f.datatype for f in self.fields}
        lparams = LoaderParams(**lp_kw)

        if isinstance(source, Path):
            source = str(source)

        if isinstance(source, str):
            ds_result = read_dataset_vector(source, **kw)
            assert ds_result is not None
            source = ds_result
        else:
            assert len(kw) == 0, f"Unconsumed arguments: {kw}"

        if isinstance(source, gdal.Dataset):
            # Keep reference against GC
            dataset_ref = source
            source = (
                source.GetLayerByName(layer)
                if isinstance(layer, str)
                else source.GetLayer(0 if layer is UNSET else layer)
            )
        else:
            dataset_ref = None
            assert layer is UNSET

        loader_kw: dict[str, Any] = {"params": lparams}
        if keep:
            loader_kw["geometry_type"] = self.geometry_type
        loader = OGRLoader(source, **loader_kw)

        if not keep:
            self._write_initial(loader)
        else:
            fld_alias = {lf.idx: lf.name for lf in loader.fields.values()}
            with self.feature_transaction():
                for _, geom_bytes, fld_values in loader.load(srs=self.srs, fld_alias=fld_alias):
                    feat = Feature(fields=fld_values)
                    if geom_bytes is not None:
                        feat.geom = Geometry.from_wkb(bytes(geom_bytes))
                    self.feature_create(feat)

        stat = loader.load_stat()
        static_size = FIELD_TYPE_SIZE[FIELD_TYPE.INTEGER]  # FID column
        for fld in self.fields:
            if fld.datatype not in (FIELD_TYPE.STRING, FIELD_TYPE.JSON):
                static_size += FIELD_TYPE_SIZE[fld.datatype]
        size = static_size * stat["feature_count"] + stat["dynamic_size"]
        CoreComponent.current().reserve_storage(
            COMP_ID,
            VectorLayerData,
            value_data_volume=size,
            resource=self,
        )

        # Keep reference against GC
        if dataset_ref:
            pass

        return self

    def from_ogr(self, *args: Any, **kw: Any) -> Self:
        return self.from_source(*args, validate=False, **kw)

    def setup_from_fields(self, fields: list[dict[str, Any]]) -> None:
        assert len(self.fields) == 0
        keynames = set()
        display_names = set()
        for fdata in fields:
            keyname = fdata.get("keyname")
            display_name = fdata.get("display_name", keyname)
            field = VectorLayerField(
                keyname=keyname,
                datatype=fdata.get("datatype"),
                display_name=display_name,
                grid_visibility=fdata.get("grid_visibility", True),
                text_search=fdata.get("text_search", True),
            )

            if keyname in keynames:
                raise VE(message="Field keyname (%s) is not unique." % keyname)
            if display_name in display_names:
                raise VE(message="Field display_name (%s) is not unique." % display_name)
            keynames.add(keyname)
            display_names.add(display_name)

            if fdata.get("label_field"):
                self.feature_label_field = field

            self.fields.append(field)

    def vlschema(
        self,
        *,
        tbl_uuid: str | None = None,
        fversioning_enabled: bool | None = None,
        geometry_type: str | None = None,
        fields: dict[int | str, tuple[str, type[TypeEngine]]] | None = None,
    ) -> VLSchema:
        if tbl_uuid is None:
            tbl_uuid = self.tbl_uuid
        if fversioning_enabled is None:
            fversioning_enabled = bool(self.fversioning)
        if geometry_type is None:
            geometry_type = self.geometry_type
        if fields is None:
            fields = {
                fld.keyname: (
                    fld.fld_uuid,
                    FIELD_TYPE_2_DB[fld.datatype],
                )
                for fld in self.fields
            }

        return VLSchema(
            tbl_uuid=tbl_uuid,
            versioning=fversioning_enabled,
            geom_column_type=self._geom_column_type(geometry_type),
            fields=fields,
        )

    # IFeatureLayer

    @property
    @vlschema_autoflush
    def feature_query(self) -> type[FeatureQueryBase]:
        class BoundFeatureQuery(FeatureQueryBase):
            layer = self

        return BoundFeatureQuery

    @property
    def filter_parser(self) -> FilterParser:
        return FilterParser.from_resource(self)

    # IFieldEditableFeatureLayer

    def field_create(self, datatype: str) -> VectorLayerField:
        return VectorLayerField(datatype=datatype)

    def field_delete(self, field: LayerField) -> None:
        DBSession.delete(field)

    # IGeometryEditableFeatureLayer

    @vlschema_autoflush
    def geometry_type_change(self, geometry_type: str) -> None:
        if self.fversioning:
            raise FVersioningNotImplemented

        if self.geometry_type == geometry_type:
            return

        regexp = re.compile(r"(?:MULTI)?(POINT|LINESTRING|POLYGON)(?:Z)?")
        base_type = lambda v: regexp.sub(r"\g<1>", v)
        if base_type(geometry_type) != base_type(self.geometry_type):
            raise VE(
                message="Can't convert {0} geometry type to {1}.".format(
                    self.geometry_type, geometry_type
                )
            )

        self.geometry_type = geometry_type

    # IWritableFeatureLayer

    @vlschema_autoflush
    @fversioning_guard
    def feature_create(self, feature: Feature, with_fid: bool = False) -> int:
        vls = self.vlschema()
        session = self.require_session()

        data = {}
        query, bmap = vls.dml_insert(fields=feature.fields.keys(), with_fid=with_fid)

        if with_fid:
            assert feature.id is not None
            data["p_fid"] = feature.id

        geom = feature.geom
        data["geom"] = geom.wkb if geom not in (None, UNSET) else None

        for f in self.fields:
            if (v := feature.fields.get(f.keyname, UNSET)) is not UNSET:
                data[bmap[f.keyname]] = v

        if vobj := self.fversioning_vobj:
            data["vid"] = vobj.version_id

        fid = session.scalar(query, data)
        assert fid is not None

        if vobj:
            vobj.mark_changed()
        mark_changed(session)
        return fid

    @vlschema_autoflush
    @fversioning_guard
    def feature_put(self, feature: Feature) -> bool:
        assert feature.id is not None
        vls = self.vlschema()
        session = self.require_session()

        data = {}
        with_geom = False
        if (geom := feature.geom) is not UNSET:
            data["geom"] = geom.wkb if geom else None
            with_geom = True

        query, bmap = vls.dml_update(
            id=feature.id,
            with_geom=with_geom,
            fields=feature.fields.keys(),
        )

        for f in self.fields:
            if (v := feature.fields.get(f.keyname, UNSET)) is not UNSET:
                data[bmap[f.keyname]] = v

        if vobj := self.fversioning_vobj:
            data["vid"] = vobj.version_id

        result = session.execute(query, data)
        assert isinstance(result, CursorResult)
        if result.rowcount:
            if vobj:
                vobj.mark_changed()
            mark_changed(session)
            return True

        return False

    @vlschema_autoflush
    @fversioning_guard
    def feature_delete(self, feature_id: int) -> None:
        vls = self.vlschema()
        session = self.require_session()
        query = vls.dml_delete(filter_by={"fid": feature_id})

        if vobj := self.fversioning_vobj:
            result = session.execute(query, {"vid": vobj.version_id})
            assert isinstance(result, CursorResult)
            row_count = result.rowcount
            if row_count > 0:
                vobj.mark_features_deleted(feature_id)
        else:
            result = session.execute(query)
            assert isinstance(result, CursorResult)
            row_count = result.rowcount

        if row_count == 0:
            raise FeatureNotFound(self.id, feature_id)
        mark_changed(session)

    @vlschema_autoflush
    @fversioning_guard
    def feature_restore(self, feature: Feature) -> bool:
        vls = self.vlschema()
        session = self.require_session()

        data = {"p_fid": feature.id}
        with_geom = False
        if (geom := feature.geom) is not UNSET:
            data["geom"] = geom.wkb if geom else None
            with_geom = True

        query, bmap = vls.dml_restore(
            with_geom=with_geom,
            fields=feature.fields.keys(),
        )

        for f in self.fields:
            if (v := feature.fields.get(f.keyname, UNSET)) is not UNSET:
                data[bmap[f.keyname]] = v

        if vobj := self.fversioning_vobj:
            data["p_vid"] = vobj.version_id

        result = session.execute(query, data)
        assert isinstance(result, CursorResult)
        if result.rowcount:
            if vobj:
                vobj.mark_changed()
            mark_changed(session)
            return True
        else:
            raise RestoreNotDeleted(self.id, feature.id)

    @vlschema_autoflush
    @fversioning_guard
    def feature_delete_all(self) -> None:
        vls = self.vlschema()
        session = self.require_session()
        query = vls.dml_delete(filter_by={})

        if vobj := self.fversioning_vobj:
            result = session.execute(query, {"vid": vobj.version_id})
            assert isinstance(result, CursorResult)
            if result.rowcount > 0:
                vobj.mark_features_deleted(all=True)
        else:
            result = session.execute(query)
            assert isinstance(result, CursorResult)

        if result.rowcount > 0:
            mark_changed(session)

    # IBboxLayer implementation:

    @property
    @vlschema_autoflush
    def extent(self) -> Extent | None:
        if self.geometry_type == GEOM_TYPE.NONE:
            return None
        ctab = self.vlschema(fields={}).ctab
        return calculate_extent(ctab.columns.geom)

    # Versioning

    def fversioning_changed_fids(self) -> Iterator[sa.Select]:
        yield from self.vlschema().query_changed_fids()

    def fversioning_changes(
        self, *, initial: int | None, target: int, fid_min: int | None, fid_max: int | None
    ) -> Iterator[FeatureDelete | FeatureCreate | FeatureUpdate | FeatureRestore]:
        initial = initial or 0

        fields: dict[int | str, tuple[str, type[TypeEngine]]] = {
            fld.id: (fld.fld_uuid, FIELD_TYPE_2_DB[fld.datatype]) for fld in self.fields
        }

        query, fmap = self.vlschema(fields=fields).query_changes()
        result = DBSession.execute(
            query,
            {
                "p_initial": initial,
                "p_target": target,
                "p_fid_min": fid_min,
                "p_fid_max": fid_max,
            },
        )

        geom_col_offset = 4
        for row in result:
            fid, vid, op, bits, geom = row[: geom_col_offset + 1]
            if op == "D":
                yield FeatureDelete(fid=fid, vid=vid)
            elif op == "C":
                yield FeatureCreate(
                    fid=fid,
                    vid=vid,
                    geom=geom if geom is not None else UNSET,
                    fields=[
                        OperationFieldValue(id, row[geom_col_offset + idx])
                        for id, idx in fmap.items()
                        if row[geom_col_offset + idx] is not None
                    ],
                )
            elif op == "U":
                yield FeatureUpdate(
                    fid=fid,
                    vid=vid,
                    geom=geom if geom is not None else UNSET,
                    fields=[
                        OperationFieldValue(id, row[geom_col_offset + idx])
                        for id, idx in fmap.items()
                        if bits[idx] == "1"
                    ],
                )
            elif op == "R":
                yield FeatureRestore(
                    fid=fid,
                    vid=vid,
                    geom=geom if geom is not None else UNSET,
                    fields=[
                        OperationFieldValue(id, row[geom_col_offset + idx])
                        for id, idx in fmap.items()
                        if bits[idx] == "1"
                    ],
                )
            else:
                raise NotImplementedError

    def fversioning_summary(
        self, *, initial: int, target: int, fid_min: int | None, fid_max: int | None
    ) -> FVersioningFeatureSummary:
        fields: dict[int | str, tuple[str, type[TypeEngine]]] = {
            fld.id: (fld.fld_uuid, FIELD_TYPE_2_DB[fld.datatype]) for fld in self.fields
        }
        query, _ = self.vlschema(fields=fields).query_changes(summary=True)

        result = DBSession.execute(
            query,
            {
                "p_initial": initial,
                "p_target": target,
                "p_fid_min": fid_min,
                "p_fid_max": fid_max,
            },
        )

        create = update = delete = restore = 0
        for op, cnt in result:
            assert cnt > 0
            match op:
                case "C":
                    assert create == 0
                    create = cnt
                case "U":
                    assert update == 0
                    update = cnt
                case "D":
                    assert delete == 0
                    delete = cnt
                case "R":
                    assert restore == 0
                    restore = cnt
                case _:
                    raise NotImplementedError

        return FVersioningFeatureSummary(
            create=create,
            update=update,
            delete=delete,
            restore=restore,
        )

    def fversioning_revert_layer_features(self, version: int) -> bool:
        vls = self.vlschema()

        vobj = self.fversioning_vobj
        assert vobj is not None

        new_vid = vobj.version_id
        query = vls.query_revert(version)

        p_fid = sa.bindparam("p_fid")
        update_query, update_bmap = vls.dml_update(id=p_fid, with_geom=True, geom_raw=True)
        delete_query = vls.dml_delete(filter_by={"fid": p_fid})
        restore_query, restore_bmap = vls.dml_restore(with_geom=True, geom_raw=True)

        session = self.require_session()
        result = False
        for row in session.execute(query, {"vid": version}).all():
            if not row.current and row.previous:
                data = dict(
                    p_fid=row.fid,
                    p_vid=new_vid,
                    geom=row.geom,
                    **{restore_bmap[k]: getattr(row, query.fields[k].name) for k in restore_bmap},
                )
                restore_result = session.execute(restore_query, data)
                assert isinstance(restore_result, CursorResult)
                assert restore_result.rowcount == 1
                result = result or True
            elif row.current and not row.previous:
                data = {"p_fid": row.fid, "vid": new_vid}
                delete_result = session.execute(delete_query, data)
                assert isinstance(delete_result, CursorResult)
                assert delete_result.rowcount == 1
                result = result or True
            else:
                data = dict(
                    p_fid=row.fid,
                    vid=new_vid,
                    geom=row.geom,
                    **{update_bmap[k]: getattr(row, query.fields[k].name) for k in update_bmap},
                )
                update_result = session.execute(update_query, data)
                assert isinstance(update_result, CursorResult)
                result = result or (update_result.rowcount == 1)

        if result:
            vobj.mark_changed()
            mark_changed(session)

        return result

    # Internals

    def _vlschema_wipe(self) -> None:
        self.fields[:] = []
        self.tbl_uuid = uuid_hex()

    @orm.validates("tbl_uuid")
    def _tbl_uuid_validate(self, key: str, value: str) -> str:
        assert self.tbl_uuid is None or self.fields == []
        return value

    def _geom_column_type(self, geometry_type: str | None = None) -> saext.Geometry | None:
        geometry_type = geometry_type if geometry_type else self.geometry_type
        if geometry_type is None or geometry_type == GEOM_TYPE.NONE:
            return None
        return saext.Geometry(geometry_type, self.srs.id)

    def _reset_seq(self) -> None:
        session = self.require_session()
        session.execute(self.vlschema().dml_reset_seq())


# Create vector_layer schema on table creation
sa_event.listen(
    saext.mapper_table(VectorLayer),
    "after_create",
    sa.DDL(f"CREATE SCHEMA {SCHEMA}"),
    propagate=True,
)

# Drop vector_layer schema on table creation
sa_event.listen(
    saext.mapper_table(VectorLayer),
    "after_drop",
    sa.DDL(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"),
    propagate=True,
)


@storage_estimate_hook()
def storage_estimate(comp: VectorLayerComponent, /) -> StorageEstimateResult:
    for resource in VectorLayer.query():
        size = estimate_vector_layer_data(resource)
        if size is not None:
            yield VectorLayerData, resource.id, size


class VectorLayerSession:
    @classmethod
    def listen(cls, session: orm.scoped_session) -> None:
        sa_event.listen(session, "before_flush", cls.before_flush)

    @classmethod
    def before_flush(cls, session: orm.Session, flush_context: Any, instances: Any) -> None:
        exec = partial(_execute_multiple, session=session)

        deleted = set()
        for obj in session.deleted:
            if isinstance(obj, VectorLayer):
                # TODO: Consider changing of tbl_uuid
                exec(obj.vlschema(fields={}).sql_drop())
                deleted.add(obj)

        for obj in session:
            if isinstance(obj, VectorLayer) and obj not in deleted:
                insp = inspect(obj)
                assert insp is not None
                if insp.pending:
                    exec(obj.vlschema().sql_create())
                else:
                    cls.handle_changed(obj, insp, exec, session)

    @classmethod
    def handle_changed(
        cls, obj: VectorLayer, insp: orm.state.InstanceState, exec: Callable, session: orm.Session
    ) -> None:
        attrs = {"tbl_uuid", "fversioning", "geometry_type", "fields"}
        if insp.unloaded.issuperset(attrs):
            return

        achanges, fadd, fdel = {}, None, None
        iattrs = insp.attrs
        for attr in attrs:
            a, u, d = getattr(iattrs, attr).history
            if not a and not d:
                continue
            if attr == "fields":
                fadd, fdel = a, d
            elif attr == "fversioning":
                achanges[attr] = (bool(d) and (bool(d[0])), bool(a) and bool(a[0]))
            else:
                assert a and d
                achanges[attr] = (d[0], a[0])
        if not achanges and not fadd and not fdel:
            return

        if len(achanges) > 1:
            raise NotImplementedError(f"Too many operations: {achanges}")

        wiped = False
        if tu := achanges.pop("tbl_uuid", None):
            if obj.fversioning:
                raise FVersioningNotImplemented
            vls = obj.vlschema(tbl_uuid=tu[0])
            exec(vls.sql_drop())
            exec(obj.vlschema().sql_create())
            wiped = True

        elif vm := achanges.pop("fversioning", None):
            fversioning_enabled = vm[1]
            vls = obj.vlschema()
            if fversioning_enabled:
                exec(vls.sql_versioning_enable())
            else:
                exec(vls.sql_versioning_disable())

        elif gt := achanges.pop("geometry_type", None):
            if obj.fversioning:
                raise FVersioningNotImplemented
            gt_value = obj._geom_column_type(gt[1])
            assert gt_value is not None
            exec(
                obj.vlschema(
                    geometry_type=gt[0],
                    fields={},
                ).sql_convert_geom_column_type(gt_value)
            )

        assert len(achanges) == 0, f"Unconsumed: {achanges}"

        if (fadd or fdel) and not wiped:
            # Collect deleted and added fields to construct VLSchema instance.
            # The 'delete' key goes first as it's better to delete then add new
            # columns.
            fields, operations = {}, {"delete": [], "add": []}
            for fidx, (fld, oper) in enumerate(
                chain(
                    [(i, "add") for i in (fadd if fadd else [])],
                    [(i, "delete") for i in (fdel if fdel else [])],
                )
            ):
                fields[fidx] = (fld.fld_uuid, FIELD_TYPE_2_DB[fld.datatype])
                operations[oper].append(fidx)

            if fields:
                vls = obj.vlschema(fields=fields)
                for oper, fidxs in operations.items():
                    if len(fidxs) > 0:
                        exec(getattr(vls, f"sql_{oper}_fields")(fidxs))


def _execute_multiple(queries: Iterable[Executable], *, session: orm.Session) -> None:
    for q in queries:
        session.execute(q)


VectorLayerSession.listen(DBSession)


def estimate_vector_layer_data(resource: VectorLayer) -> int | None:
    # NOTE: Without SQL manipulations it will hit Python recursion limit on 400+
    # columns. Columns name aren't user generated, so it's safe to use them here
    # without escaping.
    vls = resource.vlschema()
    ctab = vls.ctab

    fixed = FIELD_TYPE_SIZE[FIELD_TYPE.INTEGER]  # ID field size
    dynamic = [f"coalesce(length(ST_AsBinary({ctab.c.geom.name})), 0)"] if vls.has_geom else []
    for f in resource.fields:
        if f.datatype == FIELD_TYPE.STRING:
            dynamic.append(f"coalesce(octet_length({ctab.fields[f.keyname].name}), 0)")
        elif f.datatype == FIELD_TYPE.JSON:
            dynamic.append(f"coalesce(pg_column_size({ctab.fields[f.keyname].name}), 0)")
        else:
            fixed += FIELD_TYPE_SIZE[f.datatype]

    query = select(text("SUM(" + " + ".join([str(fixed), *dynamic]) + ")")).select_from(ctab)
    return resource.require_session().scalar(query)


class SourceAttr(SAttribute):
    def _ogrds(self, file_upload: FileUpload) -> gdal.Dataset:
        ogrds = read_dataset_vector(
            str(file_upload.data_path),
            source_filename=file_upload.name,
        )

        if ogrds is None:
            raise UnsupportedFile(file_upload, detail=msg_supported_formats)

        return ogrds

    def _ogrlayer(self, ogrds: gdal.Dataset, layer_name: str | None = None) -> ogr.Layer:
        if layer_name is not None:
            ogrlayer = ogrds.GetLayerByName(layer_name)
        else:
            if ogrds.GetLayerCount() < 1:
                raise VE(message=gettext("Dataset doesn't contain layers."))

            if ogrds.GetLayerCount() > 1:
                raise VE(message=gettext("Dataset contains more than one layer."))

            ogrlayer = ogrds.GetLayer(0)

        if ogrlayer is None:
            raise VE(message=gettext("Unable to open layer."))

        # Do not trust geometry type of shapefiles
        if ogrds.GetDriver().ShortName == DRIVERS.ESRI_SHAPEFILE:
            ogrlayer.GetGeomType = lambda: ogr.wkbUnknown

        return ogrlayer

    def _setup_layer(self, obj: VectorLayer, ogrlayer: ogr.Layer, **kw: Any) -> None:
        try:
            # Apparently OGR_XLSX_HEADERS is taken into account during the GetSpatialRef call
            gdal.SetConfigOption("OGR_XLSX_HEADERS", "FORCE")
            has_no_geom = ogrlayer.GetGeomType() == ogr.wkbNone
            if not has_no_geom and ogrlayer.GetSpatialRef() is None:
                raise VE(message=gettext("Layer doesn't contain coordinate system information."))
        finally:
            gdal.SetConfigOption("OGR_XLSX_HEADERS", None)

        obj.from_source(ogrlayer, **kw)

    def set(self, srlzr: Serializer, value: FileUploadRef, *, create: bool) -> None:
        keep = not create and srlzr.data.keep is True
        if srlzr.obj.id is not None and not keep:
            srlzr.obj._vlschema_wipe()
            srlzr.obj.require_session().flush()

        ogrds = self._ogrds(value())

        if (layer_name := srlzr.data.source_layer) is UNSET:
            layer_name = None
        ogrlayer = self._ogrlayer(ogrds, layer_name=layer_name)

        kwargs = {}
        for k, a in VectorLayerSerializer.__dict__.items():
            if (
                not isinstance(a, LoaderAttr)
                or k in ("source_layer", "keep")
                or (v := getattr(srlzr.data, k)) is UNSET
            ):
                continue
            if k == "fid_field" and isinstance(v, str):
                v = re.split(r"\s*,\s*", v)
            kwargs[k] = v

        self._setup_layer(
            srlzr.obj,
            ogrlayer,
            keep=keep,
            **kwargs,
        )


class LoaderAttr(SAttribute):
    def __init__(self, type: Any) -> None:
        super().__init__(write=DataScope.write)
        self.type = type

    def setup_types(self) -> None:
        self.types = CRUTypes(self.type, None, self.type)

    def set(self, srlzr: Serializer, value: Any, *, create: bool) -> None:
        pass  # Handled by the `source` attribute


class FeatureLayerAttr(SAttribute):
    class FeatureLayerSource(Struct, kw_only=True):
        resource: ResourceRef
        version: int | UnsetType = UNSET

    def setup_types(self) -> None:
        self.types = CRUTypes(self.FeatureLayerSource, UnsetType, UnsetType)

    def set(self, srlzr: Serializer, value: FeatureLayerSource, *, create: bool) -> None:
        assert create

        obj = srlzr.obj
        session = obj.require_session()

        source = Resource.filter_by(id=value.resource.id).one_or_none()
        if (
            source is None
            or not isinstance(source, FeatureLayerMixin)
            or not source.has_permission(DataScope.read, srlzr.user)
        ):
            raise VE

        version = None
        if value.version is not UNSET:
            FVersioningNotEnabled.disprove(source)
            FVersioningOutOfRange.disprove(source, value.version)
            version = value.version

        obj.geometry_type = source.geometry_type
        if obj.geometry_type == GEOM_TYPE.NONE:
            obj.srs = None
        obj.fields[:] = [VectorLayerField.copy_from(lf) for lf in source.fields]

        session.flush()

        query = source.feature_query()
        if version:
            query.pit(version)
        query.geom()

        max_fid = 0
        for feat in query():
            obj.feature_create(feat, with_fid=True)
            max_fid = max(max_fid, feat.id)

        obj._reset_seq()

        for extension in FVersioningExtensionMixin.fversioning_registry.values():
            extension.fversioning_copy(source, srlzr.obj, version=version)


class GeometryTypeAttr(SAttribute):
    def get(self, srlzr: Serializer) -> FeatureLayerGeometryType:
        return super().get(srlzr)

    def set(self, srlzr: Serializer, value: FeatureLayerGeometryType, *, create: bool) -> None:
        if srlzr.obj.id is None:
            srlzr.obj.geometry_type = value
            if value == GEOM_TYPE.NONE:
                srlzr.obj.srs = None
        elif srlzr.obj.geometry_type == value:
            pass
        else:
            srlzr.obj.geometry_type_change(value)


class FieldsAttr(SAttribute):
    def set(self, srlzr: Serializer, value: list[dict[str, Any]], *, create: bool) -> None:
        if not create or srlzr.obj.fields:
            return
        # TODO: Improve typing, use types from feature layer APIs
        srlzr.obj.setup_from_fields(value)


class DeleteAllFeaturesAttr(SAttribute):
    def set(self, srlzr: Serializer, value: bool, *, create: bool) -> None:
        if not value:
            return

        with srlzr.obj.feature_transaction():
            srlzr.obj.feature_delete_all()


class VectorLayerSerializer(Serializer, resource=VectorLayer, force_create=True):
    srs = SRelationship(read=ResourceScope.read, write=ResourceScope.update)

    source = SourceAttr(write=DataScope.write)
    source_layer = LoaderAttr(str)
    keep = LoaderAttr(bool)
    fix_errors = LoaderAttr(FixErrors)
    skip_errors = LoaderAttr(bool)
    skip_other_geometry_types = LoaderAttr(bool)
    cast_geometry_type = LoaderAttr(CastGeometryType)
    cast_is_multi = LoaderAttr(CastAutoYesNo)
    cast_has_z = LoaderAttr(CastAutoYesNo)
    fid_source = LoaderAttr(FidSource)
    fid_field = LoaderAttr(list[str] | str)

    feature_layer = FeatureLayerAttr(write=DataScope.write)

    geometry_type = GeometryTypeAttr(read=ResourceScope.read, write=ResourceScope.update)
    fields = FieldsAttr(write=DataScope.write)

    delete_all_features = DeleteAllFeaturesAttr(write=DataScope.write)

    def deserialize(self) -> None:
        super().deserialize()
        if self.obj.id is None and self.obj.geometry_type is None:
            raise VE(message=gettext("The 'geometry_type' attribute is required."))
