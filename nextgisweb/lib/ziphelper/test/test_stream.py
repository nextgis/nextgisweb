from tempfile import NamedTemporaryFile
from zipfile import ZipFile

import pytest

from .. import zip_stream


def file_prepare(item, ngw_data_path):
    if isinstance(item, bytes):
        return item
    return ngw_data_path / item


@pytest.mark.parametrize(
    "data, expected",
    (
        (
            ("ABC.txt",),
            (("ABC.txt", "ABC"),),
        ),
        (
            (("ABC.txt", "other/name.txt"),),
            (("other/name.txt", "ABC"),),
        ),
        (
            ((b"content1", "file.1"), (b"content2", "file.2")),
            (("file.1", "content1"), ("file.2", "content2")),
        ),
    ),
)
def test_stream(data, expected, ngw_data_path):
    data_prep = []
    for item in data:
        if isinstance(item, tuple):
            item = (file_prepare(item[0], ngw_data_path), item[1])
        else:
            item = file_prepare(item, ngw_data_path)
        data_prep.append(item)

    zs = zip_stream(data_prep)

    with NamedTemporaryFile(suffix=".zip") as tmp_file:
        tmp_file.writelines(zs)
        tmp_file.flush()

        with ZipFile(tmp_file) as z:
            info = z.infolist()
            assert len(info) == len(expected)
            for fn, content_exp in expected:
                content_act = z.read(fn)
                assert content_exp.encode() == content_act
