"""Assemble the two private builds from an ordinary wheel without editing the working tree."""

import base64
import csv
import hashlib
import io
import json
import shutil
import subprocess
from email.parser import BytesParser
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import yaml
from packaging.utils import parse_wheel_filename

from .build_probe import ROOT, digest, wheel
from .contracts import VERSION, target

HERE = Path(__file__).parent
CORE = "maxitor/core/"
HOST = CORE + "extensions/stand/"
LOCAL = (
    "external/aoa/packages/aoa-action-machine",
    "external/aoa/packages/aoa-fastapi-adapter",
    "packages/maxitor-plugin-sdk",
)


def contents(path):
    with ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def pack(path, files):
    """Rewrite RECORD so the production verifier checks every byte of the fixture."""
    (record,) = (name for name in files if name.endswith(".dist-info/RECORD"))
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    for name, data in sorted(files.items()):
        if name != record:
            fingerprint = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
            writer.writerow((name, f"sha256={fingerprint}", len(data)))
    writer.writerow((record, "", ""))
    files[record] = stream.getvalue().encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)


def replace(files, path, old, new):
    key = CORE + "extensions/" + path
    assert files[key].count(old.encode()) == 1, key
    files[key] = files[key].replace(old.encode(), new.encode())


def host(ordinary, folder, *, approval=False):
    files = contents(ordinary)
    rights = ("version", "sdk") if approval else ("version",)
    catalog = yaml.safe_load(files[CORE + "extension-sockets.yaml"])
    catalog["sockets"].update(yaml.safe_load(target(rights=rights).catalog)["sockets"])
    files[CORE + "extension-sockets.yaml"] = yaml.safe_dump(catalog).encode()
    files[HOST + "__init__.py"] = b""
    modules = ["private_read", "private_read_action", "dispatch_version_action"]
    if approval:
        modules.extend(("private_sdk_read", "dispatch_sdk_action", "approval_dispatch"))
    for name in modules:
        files[HOST + name + ".py"] = (HERE / f"{name}.py").read_bytes()
    # The host needs only the two contract constants, never test builders or a second catalog.
    from .contracts import PURPOSE, SOCKET

    files[HOST + "contracts.py"] = f"PURPOSE = {PURPOSE!r}\nSOCKET = {SOCKET!r}\n".encode()
    replace(
        files,
        "registered_socket.py",
        'return MappingProxyType({"events-accept": intake})',
        'from .stand.private_read import registry\n    return MappingProxyType({"events-accept": intake, **registry()})',
    )
    if approval:
        replace(files, "stand/private_read.py", 'frozenset({"version"})', 'frozenset({"version", "sdk"})')
        replace(
            files,
            "stand/private_read.py",
            "    contract =",
            "    from .dispatch_sdk_action import DispatchSdkAction\n    contract =",
        )
        replace(
            files,
            "stand/private_read.py",
            '{"version": DispatchVersionAction}',
            '{"version": DispatchVersionAction, "sdk": DispatchSdkAction}',
        )
        replace(files, "registered_socket.py", 'right != "version"', 'right not in ("version", "sdk")')
        replace(files, "registered_socket.py", 'set(fields) != {"version"}', "set(fields) != {right}")
        replace(
            files, "registered_socket.py", "annotation is not str", 'annotation is not (int if right == "sdk" else str)'
        )
        replace(
            files,
            "activate.py",
            "from maxitor.core.extensions.dispatch import Dispatch",
            "from .stand.approval_dispatch import ApprovalDispatch as Dispatch",
        )
    output = folder / ordinary.name
    pack(output, files)
    return output


def record(path):
    name, version, _, _ = parse_wheel_filename(path.name)
    with ZipFile(path) as archive:
        (meta,) = (key for key in archive.namelist() if key.endswith(".dist-info/METADATA"))
        number = BytesParser().parsebytes(archive.read(meta))["Version"]
    assert str(version) == number
    return dict(package=name, version=number, wheel=path.name, sha256=digest(path))


def manifest(folder, core, dependencies):
    for path in dependencies:
        if path.parent != folder:
            shutil.copyfile(path, folder / path.name)
    path = folder / "manifest.json"
    path.write_text(
        json.dumps(dict(format=1, core=record(core), dependencies=[record(p) for p in dependencies]), indent=2)
    )
    return digest(path)


def builds(root):
    wheel(ROOT / "packages/maxitor", root / "ordinary")
    (ordinary,) = (root / "ordinary").glob("maxitor-*.whl")
    assert record(ordinary)["version"] == VERSION
    for project in LOCAL:
        wheel(ROOT / project, root / "local")
    main = host(ordinary, root / "bundle")
    approval = host(ordinary, root / "approval/bundle", approval=True)
    (root / "core-version").write_text(VERSION + "\n")
    return ordinary, main, approval


def export(directory):
    """Use the same complete closure on the native CLI and on the Linux target."""
    with (directory / "requirements.txt").open("w") as stream:
        subprocess.run(
            ["uv", "export", "--frozen", "--package", "maxitor", "--extra", "core", "--no-dev", "--no-emit-local"],
            check=True,
            cwd=ROOT,
            stdout=stream,
        )


def install(root, wheel_path):
    venv = root / "host"
    subprocess.run(["uv", "venv", "-q", "--python", "3.12", venv], check=True)
    command = ["uv", "pip", "install", "-q", "--python", venv / "bin/python", "--no-deps"]
    subprocess.run([*command, "--require-hashes", "-r", root / "requirements.txt"], check=True)
    subprocess.run([*command, wheel_path, *(root / "local").glob("*.whl")], check=True)
