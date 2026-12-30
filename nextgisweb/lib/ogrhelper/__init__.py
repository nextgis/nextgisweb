import zipfile
from collections.abc import Generator
from contextlib import contextmanager
from datetime import date, datetime, time
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Protocol

from osgeo import gdal, ogr

__all__ = [
    "FIELD_GETTER",
    "cohere_bytes",
    "geometry_force_multi",
    "ogr_use_exceptions",
    "read_dataset",
    "read_layer_features",
]


class FeatureGet(Protocol):
    def __call__(self, feat: ogr.Feature, fidx: int) -> Any: ...  # noqa: ANN401


FIELD_GETTER = dict[int, FeatureGet]()

OGR_VRT_LAYER = """
<OGRVRTLayer name="{}">
    <SrcDataSource relativeToVRT="0">{}</SrcDataSource>
    <LayerSRS>WGS84</LayerSRS>
    <GeometryField encoding="PointFromColumns" x="lon" y="lat" reportSrcColumn="false"/>
</OGRVRTLayer>
"""

OGR_VRT_LAYER_NO_GEOM = """
<OGRVRTLayer name="{}">
    <SrcDataSource relativeToVRT="0">{}</SrcDataSource>
</OGRVRTLayer>
"""


class AutoCleaningTemporaryDirectory(TemporaryDirectory):
    def __del__(self) -> None:
        self.cleanup()


@contextmanager
def ogr_use_exceptions() -> Generator[None]:
    if ogr.GetUseExceptions():
        yield
        return

    ogr.UseExceptions()
    try:
        yield
    finally:
        ogr.DontUseExceptions()


def read_dataset(filename: str, **kw: Any) -> gdal.Dataset | None:  # noqa: ANN401
    vrt_layers = None
    source_filename = kw.pop("source_filename", None)
    allowed_drivers = kw.pop("allowed_drivers", ())
    tempdir = None
    if source_filename is not None:
        suffix = Path(source_filename).suffix.lower()
        if suffix in (".csv", ".xlsx"):
            allowed_drivers += ("OGR_VRT",)

            # GDAL < 3.8 doesn't support reading XLSX files without the *.xlsx
            # extension. To handle this, symlinks are created. Since
            # read_dataset is not a context manager (as it ideally should be),
            # we use the AutoCleaningTemporaryDirectory subclass, which ensures
            # cleanup in its destructor. TemporaryDirectory behaves similarly
            # but issues a warning, so we rely on our cleanup being executed
            # first.
            tempdir = AutoCleaningTemporaryDirectory()

            dst_path = Path(tempdir.name) / Path(filename).with_suffix(suffix).name
            dst_path.symlink_to(filename)

            vrt_layers = ""
            ogrds = gdal.OpenEx(str(dst_path), 0)
            for i in range(ogrds.GetLayerCount()):
                layer = ogrds.GetLayer(i)
                defn = layer.GetLayerDefn()
                col_names = {
                    defn.GetFieldDefn(j).GetName().lower() for j in range(defn.GetFieldCount())
                }
                if "lon" in col_names and "lat" in col_names:
                    vrt_layers += OGR_VRT_LAYER.format(layer.GetName(), dst_path)
                else:
                    vrt_layers += OGR_VRT_LAYER_NO_GEOM.format(layer.GetName(), dst_path)
        elif suffix == ".gpkg":
            tempdir = AutoCleaningTemporaryDirectory()

            # GDAL < 3.7.1 doesn't recognize GeoPackage 1.4 files unless they
            # have a *.gpkg extension. To work around this, symlink is created.
            dst_path = Path(tempdir.name) / Path(filename).with_suffix(suffix).name
            dst_path.symlink_to(filename)

            filename = dst_path  # ty: ignore[invalid-assignment]

    kw["allowed_drivers"] = allowed_drivers

    if vrt_layers is not None:
        ogrfn = "<OGRVRTDataSource>{}</OGRVRTDataSource>".format(vrt_layers)
    elif zipfile.is_zipfile(filename):
        ogrfn = "/vsizip/{%s}" % str(filename)
    else:
        ogrfn = str(filename)

    result = gdal.OpenEx(ogrfn, 0, **kw)
    if (result is not None) and (tempdir is not None):
        result._piggyback_ref = tempdir
    return result


def read_layer_features(
    layer: ogr.Layer, geometry_format: str | None = None
) -> Generator[tuple[int, ogr.Geometry | str | bytearray | None, list[tuple[str, Any]]]]:
    geometry_format = "wkt" if geometry_format is None else geometry_format.lower()
    if geometry_format == "raw":
        geom_func = _geometry_copy
    elif geometry_format == "wkt":
        geom_func = _geometry_wkt
    elif geometry_format == "wkb":
        geom_func = _geometry_wkb

    defn = layer.GetLayerDefn()
    fieldmap = []
    for fidx in range(defn.GetFieldCount()):
        fdefn = defn.GetFieldDefn(fidx)
        fname = fdefn.GetName()
        fget = FIELD_GETTER[fdefn.GetType()]
        fieldmap.append((fidx, fname, fget))

    for feat in layer:
        geom = feat.GetGeometryRef()
        if geom is not None:
            geom = geom_func(geom)

        yield (
            feat.GetFID(),
            geom,
            [
                (fname, fget(feat, fidx) if not feat.IsFieldNull(fidx) else None)
                for (fidx, fname, fget) in fieldmap
            ],
        )


def geometry_force_multi(ogr_geom: ogr.Geometry) -> ogr.Geometry:
    geom_type = ogr_geom.GetGeometryType()
    if geom_type == ogr.wkbPoint:
        return ogr.ForceToMultiPoint(ogr_geom)
    if geom_type == ogr.wkbLineString:
        return ogr.ForceToMultiLineString(ogr_geom)
    if geom_type == ogr.wkbPolygon:
        return ogr.ForceToMultiPolygon(ogr_geom)
    return ogr_geom


def cohere_bytes(value: bytes | bytearray) -> bytes:
    if isinstance(value, bytearray):
        return bytes(value)
    elif isinstance(value, bytes):
        return value
    else:
        raise ValueError(f"Bytes or bytearray expected, got {type(value).__name__}")


def cohere_bytearray(value: bytes | bytearray) -> bytearray:
    if isinstance(value, bytearray):
        return value
    elif isinstance(value, bytes):
        return bytearray(value)
    else:
        raise ValueError(f"Bytes or bytearray expected, got {type(value).__name__}")


def _geometry_copy(ogr_geom: ogr.Geometry) -> ogr.Geometry:
    return ogr_geom.Clone()


def _geometry_wkt(ogr_geom: ogr.Geometry) -> str:
    return ogr_geom.ExportToWkt()


def _geometry_wkb(ogr_geom: ogr.Geometry) -> bytearray:
    return ogr_geom.ExportToWkb(ogr.wkbNDR)


def _get_integer(feat: ogr.Feature, fidx: int) -> int:
    return feat.GetFieldAsInteger(fidx)


def _get_integer_list(feat: ogr.Feature, fidx: int) -> list[int]:
    return feat.GetFieldAsIntegerList(fidx)


def _get_integer64(feat: ogr.Feature, fidx: int) -> int:
    return feat.GetFieldAsInteger64(fidx)


def _get_integer64_list(feat: ogr.Feature, fidx: int) -> list[int]:
    return feat.GetFieldAsInteger64List(fidx)


def _get_real(feat: ogr.Feature, fidx: int) -> float:
    return feat.GetFieldAsDouble(fidx)


def _get_real_list(feat: ogr.Feature, fidx: int) -> list[float]:
    return feat.GetFieldAsDoubleList(fidx)


def _get_string(feat: ogr.Feature, fidx: int) -> str:
    return feat.GetFieldAsString(fidx)


def _get_string_list(feat: ogr.Feature, fidx: int) -> list[str]:
    return feat.GetFieldAsStringList(fidx)


def _get_date(feat: ogr.Feature, fidx: int) -> date:
    return date(*feat.GetFieldAsDateTime(fidx)[0:3])


def _get_time(feat: ogr.Feature, fidx: int) -> time:
    hour, minute, sec = feat.GetFieldAsDateTime(fidx)[3:6]
    sec_int = int(sec)
    msec = int((sec - sec_int) * 1000)
    return time(hour, minute, sec_int, msec)


def _get_datetime(feat: ogr.Feature, fidx: int) -> datetime:
    year, month, day, hour, minute, sec = feat.GetFieldAsDateTime(fidx)[0:6]
    sec_int = int(sec)
    msec = int((sec - sec_int) * 1000)
    return datetime(year, month, day, hour, minute, sec_int, msec)


FIELD_GETTER[ogr.OFTInteger] = _get_integer
FIELD_GETTER[ogr.OFTIntegerList] = _get_integer_list
FIELD_GETTER[ogr.OFTInteger64] = _get_integer64
FIELD_GETTER[ogr.OFTInteger64List] = _get_integer64_list
FIELD_GETTER[ogr.OFTReal] = _get_real
FIELD_GETTER[ogr.OFTRealList] = _get_real_list
FIELD_GETTER[ogr.OFTString] = _get_string
FIELD_GETTER[ogr.OFTStringList] = _get_string_list
FIELD_GETTER[ogr.OFTDate] = _get_date
FIELD_GETTER[ogr.OFTTime] = _get_time
FIELD_GETTER[ogr.OFTDateTime] = _get_datetime
