"""Check the installed artifacts in child interpreters without changing production discovery."""

import subprocess
import sys
from zipfile import ZipFile

import pytest

from tests.extension_host import build_host, build_probe


@pytest.fixture(scope="module")
def wheels(tmp_path_factory):
    root = tmp_path_factory.mktemp("packaged")
    build_probe.wheel(build_probe.ROOT / "packages/maxitor", root / "ordinary")
    (ordinary,) = (root / "ordinary").glob("maxitor-*.whl")
    build_probe.build(root)
    return ordinary, root / "wheels/maxitor_extension_probe-1.0.0-py3-none-any.whl"


def test_ordinary_wheel_ships_no_switch_example_or_default_profile(wheels):
    ordinary, _ = wheels
    with ZipFile(ordinary) as archive:
        for path in archive.namelist():
            assert not any(name in path for name in ("extension_host", "maxitor_probe", "private_sdk_read", "probe-1."))
            if path.startswith("maxitor/core/") and path.endswith((".py", ".yaml")):
                assert b"probe-read" not in archive.read(path)


@pytest.mark.parametrize("variant", ["main", "approval"])
def test_packaged_reads(wheels, tmp_path, variant):
    ordinary, probe = wheels
    host = build_host.host(ordinary, tmp_path, approval=variant == "approval")
    packages = tmp_path / "site"
    subprocess.run(["uv", "pip", "install", "-q", "--no-deps", "--target", packages, host], check=True)
    command = "import sys,runpy;sys.path.insert(0,sys.argv.pop(1));runpy.run_path(sys.argv.pop(1),run_name='__main__')"
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            command,
            packages,
            build_host.HERE / "check_host.py",
            probe,
            ordinary,
            variant,
        ],
        cwd=tmp_path,
        check=True,
    )
