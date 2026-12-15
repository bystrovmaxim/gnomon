"""Contracts shared by the offline checks and the real admission walkthrough."""

from email.parser import BytesParser
from hashlib import sha256
from zipfile import ZipFile

import yaml

MATRIX = {None: "extension_missing", "1.0.0": "installing", "1.1.0": "installing", "2.0.0": "extension_range"}
QUEUE = (("2.0.0", False, "failed"), ("2.0.0", True, "failed"), ("1.2.0", False, "enabled"))


def check_releases(root):
    main = yaml.safe_load((root / "probe-1.1.yaml").read_text())
    original = main["extensions"][0]
    for version in ("1.1.0", "1.2.0", "2.0.0"):
        profile = yaml.safe_load((root / f"probe-{version[:-2]}.yaml").read_text())
        wheel = f"wheels/maxitor_extension_probe-{version}-py3-none-any.whl"
        path = root / wheel
        entry = dict(original, version=version, wheel=wheel, sha256=sha256(path.read_bytes()).hexdigest())
        assert profile == dict(main, extensions=[entry])
        with ZipFile(path) as package:
            meta = BytesParser().parsebytes(package.read(f"maxitor_extension_probe-{version}.dist-info/METADATA"))
            files = {key: package.read(key) for key in package.namelist() if key.startswith("maxitor_probe/")}
            passport = yaml.safe_load(files.pop("maxitor_probe/maxitor-extension.yaml"))
            assert meta["Version"] == passport.pop("version") == version
            assert passport["sockets"] == entry["sockets"] == {"probe-read": ["version"]}
            assert len([key for key in files if key.endswith(".sql")]) == 2
            if version == "1.1.0":
                baseline = passport, files
            assert (passport, files) == baseline


def test_compatibility_releases_change_only_version(tmp_path):
    from tests.extension_host.build_probe import build, profiles

    build(tmp_path)
    profiles(tmp_path, "a" * 64)
    check_releases(tmp_path)


async def test_minimal_dependent_needs_no_database_declaration(tmp_path):
    from maxitor.core.plugins.actions.check_version_action import inspect
    from maxitor.core.plugins.wheel import read_wheel

    from tests.plugin_wheels import PASSPORT, wheel
    from tests.test_plugins_deploy import World

    passport = yaml.safe_load(PASSPORT)
    del passport["database"]
    passport.update(passport=4, dependencies=[{"extension": "probe", "version": ">=1.0,<2"}])
    raw = wheel(
        {
            "maxitor_notes/maxitor-plugin.yaml": yaml.safe_dump(passport),
            "maxitor_notes/schema.yaml": None,
            "maxitor_notes/foreign-keys.yaml": None,
        }
    )
    assert inspect(read_wheel(raw))[0] == passport
    world = World(tmp_path)
    world.sha = world.store.put(raw)
    assert await world.run() == "enabled"
    assert not any("CREATE TABLE" in stmt for stmt in world.queries())


def test_declared_schema_must_still_be_present():
    import pytest
    from maxitor.core.plugins.actions.check_version_action import VersionRejectedError, inspect
    from maxitor.core.plugins.wheel import read_wheel

    from tests.plugin_wheels import wheel

    with pytest.raises(VersionRejectedError) as failure:
        inspect(read_wheel(wheel({"maxitor_notes/schema.yaml": None})))
    assert failure.value.reason == "schema"
