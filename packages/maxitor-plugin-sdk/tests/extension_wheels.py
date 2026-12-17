# packages/maxitor-plugin-sdk/tests/extension_wheels.py
"""Small reproducible wheels. Both packages leave a file if the reviewer executes their code."""

import base64
import hashlib
import io
import json
from collections.abc import Mapping
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from packaging.utils import canonicalize_name

PASSPORT = b"""id: probe
version: "1.0.0"
core: ">=4.22,<5"
database:
  migrations: migrations/
settings:
  - name: MAXITOR_PROBE_LABEL
    secret: false
  - name: MAXITOR_PROBE_KEY
    secret: true
sockets:
  probe-read: [version]
"""
CATALOG = b"""format: 1
sockets:
  probe-read:
    purpose: Report the core release
    consumers: [probe]
    capacity: 1
    rights: [version]
"""
# maxitor/core/maxitor-core.yaml at 49b64b8a (4.7.0) and b2d0bdc7b0 (4.21.1).
CORE_470 = b"""passport: 1
id: maxitor
reads:
  plugin-passport: [3]
  plugin-schema: [1]
  navigation: [3]
  foreign-keys: [1]
sdk: 1
"""
CORE_4211 = CORE_470.replace(b"navigation: [3]", b"navigation: [3, 4]")
CORE_V2 = b"""passport: 2
id: maxitor
reads:
  plugin-passport: [3, 4, 5]
  plugin-schema: [1]
  navigation: [3, 4]
  foreign-keys: [1]
sdk: 2
plugin_sdk_majors: [1, 2]
events:
  sends:
    - event: InvitationAcceptedEvent
      channels: [business]
      levels: [info]
      organization_field: organization_id
"""
SENTINEL = b"from pathlib import Path\nPath('extension-ran').touch()\n"
ENTRY = b"[maxitor.extensions]\nprobe = maxitor_probe:bind\n"
PACKAGE = "maxitor_probe/"
CORE = "maxitor/core/"


def wheel(name: str, version: str, files: dict[str, bytes], changes: Mapping[str, bytes | None] | None = None) -> bytes:
    """Override or omit individual members, including metadata, without using a build backend."""
    info = f"{canonicalize_name(name).replace('-', '_')}-{version}.dist-info/"
    files[info + "METADATA"] = f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n\n".encode()
    files[info + "WHEEL"] = b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    for path, data in (changes or {}).items():
        if data is None:
            files.pop(path, None)
        else:
            files[path] = data
    records = []
    for path, data in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
        records.append(f"{path},sha256={digest},{len(data)}\n")
    files[info + "RECORD"] = ("".join(records) + info + "RECORD,,\n").encode()
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        for path, data in sorted(files.items()):
            archive.writestr(ZipInfo(path), data, compress_type=ZIP_DEFLATED)
    return buffer.getvalue()


def extension(
    passport: bytes = PASSPORT,
    *,
    name: str = "Maxitor_Extension.Probe",
    version: str = "1.0.0",
    entry: bytes = ENTRY,
    source: bytes = b"from maxitor.core.extension_api import Socket\n",
    changes: Mapping[str, bytes | None] | None = None,
) -> bytes:
    files = {
        PACKAGE + "__init__.py": SENTINEL + source + b"\ndef bind(context): pass\n",
        PACKAGE + "maxitor-extension.yaml": passport,
        PACKAGE + "migrations/0001_probe.sql": b"SELECT 1;\n",
        f"{canonicalize_name(name).replace('-', '_')}-{version}.dist-info/entry_points.txt": entry,
    }
    return wheel(name, version, files, changes)


def core(
    version: str = "4.22.0",
    *,
    name: str = "maxitor",
    passport: bytes = CORE_V2,
    catalog: bytes | None = CATALOG,
    changes: Mapping[str, bytes | None] | None = None,
) -> bytes:
    files = {
        CORE + "__init__.py": SENTINEL.replace(b"extension-ran", b"core-ran"),
        CORE + "maxitor-core.yaml": passport,
    }
    if passport.startswith(b"passport: 2"):
        key = "core:InvitationAcceptedEvent"
        fields = {field: {"type": "string"} for field in ("organization_id", "invitation_id", "account_id", "user_id")}
        fields["is_admin"] = {"type": "boolean"}
        item = {"qualified_name": key, "organization": "organization_id",
                "payload": {"type": "object", "additionalProperties": False, "properties": fields, "required": list(fields)},
                "pairs": [{"channel": "business", "level": "info"}]}
        files[CORE + "event-contract.json"] = json.dumps({
            "producer": "core", "version": version, "graph_version": "2.1", "graph_sha256": "a" * 64,
            "capture": False, "catalog": {key: item}, "events": {key: item}, "receivers": {},
        }).encode()
    if catalog is not None:
        files[CORE + "extension-sockets.yaml"] = catalog
    return wheel(name, version, files, changes)
