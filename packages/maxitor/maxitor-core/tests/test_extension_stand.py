"""Shared acceptance assertions for every real start, including the two upgrade restarts."""

from pathlib import Path


def check_digests(lock, core, pin, manifest_sha256, wheel_sha256):
    assert lock.core_manifest_sha256 == core["sha256"] == manifest_sha256
    assert lock.core_wheel_sha256 == pin["sha256"] == wheel_sha256


def check_observations(before, after, passport, version, label):
    assert len(after) == len(before) + 1, "one observation per successful start"
    assert after[:-1] == before, "a prior observation changed"
    assert after[-1][1:] == [passport["version"], None if version == "1.0.0" else label]
    assert len({row[0] for row in after}) == len(after)


def test_preserve_observations_across_upgrade():
    import pytest

    old = [["first", "4.22.0", None]]
    current = [*old, ["second", "4.22.0", "updated"]]
    passport = {"version": "4.22.0"}
    check_observations(old, current, passport, "1.1.0", "updated")
    for invalid in (old, [current[1], current[1]], [*old, ["second", "4.22.0", None]]):
        with pytest.raises(AssertionError):
            check_observations(old, invalid, passport, "1.1.0", "updated")


def test_foreign_root_is_untouched(tmp_path: Path):
    import pytest

    from tests.extension_host.stand import claim, owned

    marker = tmp_path / "mine"
    marker.write_text("other project")
    for operation in (claim, owned):
        with pytest.raises(ValueError, match="stand"):
            operation(tmp_path)
    assert list(tmp_path.iterdir()) == [marker]


def test_same_version_does_not_make_a_different_build_interchangeable():
    from types import SimpleNamespace

    import pytest

    lock = SimpleNamespace(core_manifest_sha256="manifest", core_wheel_sha256="test")
    core = {"sha256": "manifest"}
    pin = {"sha256": "test"}
    check_digests(lock, core, pin, "manifest", "test")
    for manifest, wheel in (("different", "test"), ("manifest", "ordinary")):
        with pytest.raises(AssertionError):
            check_digests(lock, core, pin, manifest, wheel)
