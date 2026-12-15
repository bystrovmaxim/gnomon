# packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/extensions/files.py
"""Read untrusted package data without extracting files or importing a wheel."""

import io
import re
import stat
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from email.parser import HeaderParser
from zipfile import BadZipFile, ZipFile, ZipInfo

import yaml
from packaging.utils import canonicalize_name
from packaging.version import Version
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

MAX_EXPANDED_BYTES = 200 * 1024 * 1024
MAX_YAML_BYTES = 256 * 1024
_TAG = "tag:yaml.org,2002:"


def _data(node: Node, seen: set[Node]) -> object:
    """Only trees of string-keyed objects, arrays, strings, integers and explicit booleans."""
    if node in seen:
        raise ValueError("YAML alias")
    seen.add(node)
    if isinstance(node, MappingNode) and node.tag == _TAG + "map":
        result = {}
        for key, value in node.value:
            if not isinstance(key, ScalarNode) or key.tag != _TAG + "str":
                raise ValueError("expected a string key")
            if key.value in result:
                raise ValueError("duplicate key")
            result[key.value] = _data(value, seen)
        return result
    if isinstance(node, SequenceNode) and node.tag == _TAG + "seq":
        return [_data(item, seen) for item in node.value]
    if isinstance(node, ScalarNode):
        return _scalar(node)
    raise ValueError("unsupported YAML node")


def _scalar(node: ScalarNode) -> str | bool | int:
    value: str = node.value
    if node.tag == _TAG + "str":
        return value
    if node.tag == _TAG + "bool" and value in ("true", "false"):
        return value == "true"
    if node.tag == _TAG + "int" and re.fullmatch(r"-?(0|[1-9][0-9]*)", value):
        return int(value)
    raise ValueError("unsupported YAML value")


def read_yaml(raw: bytes, name: str) -> dict[str, object]:
    """Report the document and condition only. Parser excerpts can contain secret values."""
    if len(raw) > MAX_YAML_BYTES:
        raise ValueError(f"{name} exceeds 256 KiB")
    try:
        node = yaml.compose(raw.decode("utf-8"), Loader=yaml.SafeLoader)
        data = _data(node, set()) if node else None
    except (yaml.YAMLError, RecursionError, UnicodeError):
        raise ValueError(f"{name}: invalid YAML") from None
    except ValueError as error:
        raise ValueError(f"{name}: {error}") from None
    if not isinstance(data, dict):
        raise ValueError(f"{name}: expected an object")
    return data


def check_path(path: str) -> None:
    """A relative POSIX path with no drive, dot segments or alternate spellings."""
    if not path.isascii() or not path.isprintable() or ":" in path or "\\" in path:
        raise ValueError("unsafe path")
    if any(part in ("", ".", "..") for part in path.removesuffix("/").split("/")):
        raise ValueError("unsafe path")


def _check_member(member: ZipInfo, names: set[str]) -> None:
    check_path(member.orig_filename)
    path = member.filename.removesuffix("/").casefold()
    if path in names:
        raise ValueError("duplicate archive path")
    names.add(path)
    if stat.S_IFMT(member.external_attr >> 16) not in (0, stat.S_IFREG, stat.S_IFDIR):
        raise ValueError("wheel contains a link or special file")
    if path.endswith((".yaml", ".yml")) and member.file_size > MAX_YAML_BYTES:
        raise ValueError(f"{path} exceeds 256 KiB")


@contextmanager
def open_wheel(data: bytes) -> Iterator[ZipFile]:
    """Check the entire directory before expanding even one member. Stream the integrity check."""
    try:
        with ZipFile(io.BytesIO(data)) as archive:
            total = 0
            names: set[str] = set()
            for member in archive.infolist():
                total += member.file_size
                if total > MAX_EXPANDED_BYTES:
                    raise ValueError("wheel exceeds 200 MiB expanded")
                _check_member(member, names)
            if archive.testzip() is not None:
                raise ValueError("invalid wheel checksum")
            yield archive
    except (BadZipFile, EOFError, OSError, RuntimeError, UnicodeError, zlib.error):
        raise ValueError("invalid or unreadable wheel") from None


def distribution(archive: ZipFile) -> tuple[str, str, str]:
    """Return the normalized distribution name, release and unique metadata folder."""
    roots = {path.partition("/")[0] for path in archive.namelist()}
    folders = {root for root in roots if root.endswith(".dist-info")}
    records = [path for path in archive.namelist() if path.endswith(".dist-info/METADATA")]
    if len(folders) != 1 or len(records) != 1:
        raise ValueError("expected exactly one distribution METADATA")
    folder = folders.pop()
    try:
        headers = HeaderParser().parsestr(archive.read(f"{folder}/METADATA").decode("utf-8"))
        (name,) = headers.get_all("Name", [])
        (version,) = headers.get_all("Version", [])
        normalized = canonicalize_name(name, validate=True)
        dist, release = folder.removesuffix(".dist-info").rsplit("-", 1)
        if canonicalize_name(dist, validate=True) != normalized or Version(release) != Version(version):
            raise ValueError
    except (KeyError, ValueError):
        raise ValueError("invalid or ambiguous distribution METADATA") from None
    return normalized, version, folder
