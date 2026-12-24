from __future__ import annotations

import re
from datetime import datetime
from io import BytesIO
from typing import Any
from xml.etree import ElementTree

import sqlalchemy as sa
import sqlalchemy.orm as orm
import transaction
from msgspec import UNSET, Struct, UnsetType, to_builtins
from PIL import Image, UnidentifiedImageError
from PIL.Image import DecompressionBombError
from sqlalchemy.dialects import postgresql as pg
from sqlalchemy.orm import Mapped, mapped_column

from nextgisweb.env import Base, DBSession, gettext
from nextgisweb.lib.logging import logger

from nextgisweb.core import KindOfData, maintenance_hook
from nextgisweb.core.storage import StorageEstimateResult, storage_estimate_hook
from nextgisweb.feature_layer.versioning import (
    ActColValue,
    FVersioningExtensionMixin,
    auto_description,
    register_change,
)
from nextgisweb.file_storage import FileObj
from nextgisweb.file_upload import FileUpload
from nextgisweb.resource import Resource

from .component import FeatureAttachmentComponent
from .util import change_suffix

Base.depends_on("resource", "feature_layer")


IMAGE_MIME_TYPES = ("image/jpeg", "image/png")
KEYNAME_RE = re.compile(r"[a-z_][a-z0-9_]*", re.IGNORECASE)


class PanoramaMarker(Struct, kw_only=True):
    target: str
    yaw: float
    pitch: float


class PanoramaMeta(Struct, kw_only=True):
    ProjectionType: str
    id: str | UnsetType = UNSET
    markers: list[PanoramaMarker] | UnsetType = UNSET


def _parse_panorama_markers(xmp_desc: dict) -> list[PanoramaMarker] | UnsetType:
    raw_markers = xmp_desc.get("markers")
    if not isinstance(raw_markers, dict):
        return UNSET

    items = raw_markers.get("Bag", {}).get("li", [])
    if isinstance(items, dict):
        items = [items]

    markers = [
        PanoramaMarker(target=item["target"], yaw=float(item["yaw"]), pitch=float(item["pitch"]))
        for item in items
    ]
    return markers if markers else UNSET


class FeatureAttachment(FVersioningExtensionMixin, Base):
    __tablename__ = "feature_attachment"

    resource_id: Mapped[int] = mapped_column(sa.ForeignKey(Resource.id), primary_key=True)
    feature_id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    extension_id: Mapped[int] = mapped_column(
        sa.Integer,
        primary_key=True,
        autoincrement=True,
    )

    fileobj_id: Mapped[int] = mapped_column(sa.ForeignKey(FileObj.id))
    keyname: Mapped[str | None] = mapped_column(sa.Unicode)
    name: Mapped[str | None] = mapped_column(sa.Unicode)
    mime_type: Mapped[str] = mapped_column(sa.Unicode)
    description: Mapped[str | None] = mapped_column(sa.Unicode)

    file_meta: Mapped[dict | None] = mapped_column(pg.JSONB)

    __table_args__ = (
        sa.UniqueConstraint(
            resource_id,
            extension_id,
            name="feature_attachment_extension_id_unique",
        ),
        sa.UniqueConstraint(
            resource_id,
            feature_id,
            keyname,
            deferrable=True,
            initially="DEFERRED",
            name="feature_attachment_keyname_unique",
        ),
    )

    fversioning_metadata_version = 1
    fversioning_extension = "attachment"
    fversioning_columns = ("fileobj_id", "keyname", "name", "mime_type", "description")
    fversioning_extra = dict(file_meta=sa.null())
    fversioning_htab_args = [
        sa.ForeignKeyConstraint(
            ["fileobj_id"],
            [FileObj.id],
            name="feature_attachment_ht_fileobj_id_fkey",
        )
    ]

    fileobj: Mapped[FileObj] = orm.relationship(lazy="joined")

    resource: Mapped[Resource] = orm.relationship(
        backref=orm.backref(
            "_backref_feature_attachment",
            cascade="all",
        ),
    )

    def extract_meta(self):
        _file_meta = {}
        if self.is_image:
            try:
                image = Image.open(self.fileobj.filename())
            except UnidentifiedImageError, DecompressionBombError:
                pass
            else:
                if exif := image.getexif():
                    if tstamp := exif.get(306):  # Timestamp EXIF tag
                        try:
                            tstamp = datetime.strptime(tstamp, r"%Y:%m:%d %H:%M:%S").isoformat()
                        except ValueError:
                            logger.warning("Failed to parse timestamp from EXIF metadata.")
                        else:
                            _file_meta["timestamp"] = tstamp

                try:
                    xmp_root = image.getxmp()
                except ElementTree.ParseError:
                    logger.warning("Failed to parse XMP metadata from image.")
                else:
                    if (
                        isinstance(xmp_root, dict)
                        and (xmp_meta := xmp_root.get("xmpmeta", {}))
                        and isinstance(xmp_meta, dict)
                        and (xmp_rdf := xmp_meta.get("RDF"))
                        and isinstance(xmp_rdf, dict)
                        and (xmp_desc := xmp_rdf.get("Description"))
                    ):
                        if isinstance(xmp_desc, list):
                            xmp_desc = xmp_desc[0] if len(xmp_desc) > 0 else {}
                        if projection := xmp_desc.get("ProjectionType"):
                            _file_meta["panorama"] = to_builtins(
                                PanoramaMeta(
                                    ProjectionType=projection,
                                    id=xmp_desc.get("id") or UNSET,
                                    markers=_parse_panorama_markers(xmp_desc),
                                )
                            )
        self.file_meta = _file_meta

    @property
    def is_image(self):
        return self.mime_type in IMAGE_MIME_TYPES

    @classmethod
    def has_images(cls, resource_id: int) -> bool:
        return bool(
            DBSession.scalar(
                sa.select(
                    sa.exists().where(
                        cls.resource_id == resource_id,
                        cls.mime_type.in_(IMAGE_MIME_TYPES),
                    )
                )
            )
        )

    def serialize(self):
        return {
            "id": self.extension_id,
            "name": self.name,
            "keyname": self.keyname,
            "size": self.fileobj.size,
            "mime_type": self.mime_type,
            "description": self.description,
            "is_image": self.is_image,
            "file_meta": self.file_meta,
        }

    def load_file_upload(self, source: FileUpload):
        for k in ("name", "mime_type"):
            if v := getattr(source, k, None):
                setattr(self, k, v)

        if source.mime_type == "image/heic":
            img = Image.open(source.data_path, formats=("HEIF",))
            buf = BytesIO()
            img.save(buf, "jpeg")
            buf.seek(0)
            self.fileobj = FileObj().copy_from(buf)
            self.mime_type = "image/jpeg"
            if self.name is not None:
                self.name = change_suffix(self.name, ".jpg")
        else:
            self.fileobj = source.to_fileobj()

        self.extract_meta()
        return self

    def deserialize(self, data):
        updated = False
        for k in ("name", "keyname", "mime_type", "description"):
            if k in data:
                v = data[k]
                if v != getattr(self, k):
                    setattr(self, k, v)
                    updated = True

        if (file_upload := data.get("file_upload")) is not None:
            self.load_file_upload(FileUpload(file_upload))
            updated = True

        return updated

    @classmethod
    def fversioning_change_from_query(
        cls,
        action: ActColValue,
        fid: int,
        eid: int | None,
        vid: int,
        values: dict[str, Any],
    ) -> AttachmentCreate | AttachmentUpdate | AttachmentDelete | AttachmentRestore:
        assert eid is not None
        if action in ("C", "U", "R"):
            if action == "C":
                cid = AttachmentCreate
                values = {k: v for k, v in values.items() if v is not None}
            elif action == "R":
                cid = AttachmentRestore
                values = {k: v for k, v in values.items() if v is not None}
            else:
                cid = AttachmentUpdate
                values = dict(values)
            if fileobj := values.pop("fileobj_id", None):
                values["fileobj"] = fileobj
            return cid(fid=fid, aid=eid, vid=vid, **values)
        elif action == "D":
            return AttachmentDelete(fid=fid, aid=eid, vid=vid)
        else:
            raise NotImplementedError(f"{action=}")

    def fversioning_on_revert(self):
        super().fversioning_on_revert()

        session = self.require_session()
        query_fileobj = sa.select(FileObj).where(FileObj.id == self.fileobj_id)
        with session.no_autoflush:
            self.fileobj = session.execute(query_fileobj).scalar_one()

        self.extract_meta()


class FeatureAttachmentData(KindOfData):
    identity = "feature_attachment"
    display_name = gettext("Feature attachments")


@storage_estimate_hook()
def storage_estimate(comp: FeatureAttachmentComponent, /) -> StorageEstimateResult:
    for obj in FeatureAttachment.query():
        yield FeatureAttachmentData, obj.resource_id, obj.fileobj.size


@register_change
@auto_description
class AttachmentCreate(Struct, kw_only=True, tag="attachment.create", tag_field="action"):
    fid: int
    aid: int
    vid: int
    fileobj: int
    keyname: str | UnsetType = UNSET
    name: str | UnsetType = UNSET
    mime_type: str
    description: str | UnsetType = UNSET


@register_change
@auto_description
class AttachmentUpdate(Struct, kw_only=True, tag="attachment.update", tag_field="action"):
    fid: int
    aid: int
    vid: int
    fileobj: int | UnsetType = UNSET
    keyname: str | None | UnsetType = UNSET
    name: str | None | UnsetType = UNSET
    mime_type: str | UnsetType = UNSET
    description: str | None | UnsetType = UNSET


@register_change
@auto_description
class AttachmentDelete(Struct, kw_only=True, tag="attachment.delete", tag_field="action"):
    fid: int
    vid: int
    aid: int


@register_change
@auto_description
class AttachmentRestore(Struct, kw_only=True, tag="attachment.restore", tag_field="action"):
    fid: int
    vid: int
    aid: int
    fileobj: int
    keyname: str | UnsetType = UNSET
    name: str | UnsetType = UNSET
    mime_type: str
    description: str | UnsetType = UNSET


@maintenance_hook()
def maintenance(comp: FeatureAttachmentComponent) -> None:
    with transaction.manager:
        for obj in FeatureAttachment.filter_by(file_meta=None):
            obj.extract_meta()
