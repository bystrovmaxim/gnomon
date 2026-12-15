# packages/maxitor-plugin-sdk/tests/test_extension_files.py
"""Bounds apply before any passport or Python source is interpreted."""

import io
import stat
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import pytest
from maxitor_plugin_sdk.extensions import files

from .extension_wheels import extension

METADATA = "maxitor_extension_probe-1.0.0.dist-info/METADATA"


@pytest.mark.parametrize(
    "raw",
    [
        b"id: one\nid: two",
        b"x: {name: a, name: b}",
        b"x: {<<: {name: a}, name: b}",
        b"1: value",
        b"x: &x [*x]",
        b"!!python/object:foo {}",
        b"x: [",
        b"\xff",
        b"[]",
    ],
)
def test_only_closed_yaml_data(raw: bytes) -> None:
    with pytest.raises(ValueError, match=r"review\.yaml"):
        files.read_yaml(raw, "review.yaml")


@pytest.mark.parametrize("path", ["/top.py", "../file", "a/../b", "a//b", "x/./y", "C:/x", r"a\b", "a\x01b"])
def test_paths_must_be_portable_and_relative(path: str) -> None:
    with pytest.raises(ValueError, match="path"), files.open_wheel(extension(changes={path: b""})):
        pass


def test_duplicate_archive_members() -> None:
    data = io.BytesIO(extension())
    with ZipFile(data, "a") as archive, pytest.warns(UserWarning, match="Duplicate"):
        archive.writestr(METADATA, b"")
    with pytest.raises(ValueError, match="duplicate"), files.open_wheel(data.getvalue()):
        pass


def test_symlink() -> None:
    data = io.BytesIO(extension())
    info = ZipInfo("other.py")
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    with ZipFile(data, "a") as archive:
        archive.writestr(info, "maxitor_probe/__init__.py")
    with pytest.raises(ValueError, match="link"), files.open_wheel(data.getvalue()):
        pass


@pytest.mark.parametrize(
    "change",
    [
        {METADATA: None},
        {"nested/second-1.dist-info/METADATA": b"Name: second\nVersion: 1"},
        {"other-1.dist-info/METADATA": b"Name: other\nVersion: 1"},
        {METADATA: b"Name: bad name\nVersion: 1.0.0"},
        {METADATA: b"Name: other\nVersion: 1.0.0"},
        {METADATA: b"Name: maxitor-extension-probe\nName: other\nVersion: 1.0.0"},
        {METADATA: b"Name: maxitor-extension-probe\nVersion: 1.0.0\nVersion: 1.0.0"},
        {METADATA: b"Name: maxitor-extension-probe\nVersion: bad"},
    ],
)
def test_unique_distribution_metadata(change: dict[str, bytes | None]) -> None:
    with files.open_wheel(extension(changes=change)) as archive, pytest.raises(ValueError, match="METADATA"):
        files.distribution(archive)


def test_expanded_limit() -> None:
    data = io.BytesIO()
    with ZipFile(data, "w", compression=ZIP_DEFLATED) as archive, archive.open("large", "w") as output:
        for _ in range(200):
            output.write(b"x" * 1024**2)
    with files.open_wheel(data.getvalue()) as archive:
        assert archive.getinfo("large").file_size == 200 * 1024**2
    with ZipFile(data, "a") as archive:
        archive.writestr("extra", b"x")
    with pytest.raises(ValueError, match="200 MiB"), files.open_wheel(data.getvalue()):
        pass


def test_each_yaml_file_has_its_own_limit() -> None:
    limit = b"id: probe\n".ljust(256 * 1024)
    assert files.read_yaml(limit, "a.yaml") == {"id": "probe"}
    with files.open_wheel(extension(changes={"other.yml": limit})):
        pass
    with pytest.raises(ValueError, match="256 KiB"):
        files.read_yaml(limit + b" ", "a.yaml")
    with pytest.raises(ValueError, match="256 KiB"), files.open_wheel(extension(changes={"other.yml": limit + b" "})):
        pass
