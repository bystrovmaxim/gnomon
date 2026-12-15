"""Regression tests for the two failures exposed by the packaged probe."""

import os

import pytest
from maxitor.plugin_installer.extensions import build_release, publication
from maxitor.plugin_installer.extensions.review import review

from .extension_bundle import Bundle, pin, wheels


def test_probe_can_require_the_pinned_core_extra(tmp_path, monkeypatch):
    monkeypatch.setenv("PROBE_KEY", "private")
    bundle = Bundle(tmp_path)
    metadata = (
        b"Metadata-Version: 2.1\nName: maxitor-extension-probe\nVersion: 1.0.0\n"
        b"Requires-Dist: maxitor[core]>=4.22,<5\n\n"
    )
    raw = wheels.extension(changes={"maxitor_extension_probe-1.0.0.dist-info/METADATA": metadata})
    bundle.entry.update(pin(tmp_path, "maxitor-extension-probe", "1.0.0", raw))
    release = review(bundle.write())
    candidate = publication.allocate(tmp_path / "deployment/current")
    build_release.build(candidate, release)
    assert not list(tmp_path.rglob("*-ran"))


def test_failed_private_payload_write_names_the_destination_not_a_bad_wheel(tmp_path, monkeypatch):
    monkeypatch.setenv("PROBE_KEY", "private")
    release = review(Bundle(tmp_path).write())
    candidate = publication.allocate(tmp_path / "deployment/current")

    def deny(*args):
        raise PermissionError("sensitive host details")

    monkeypatch.setattr(publication, "durable_file", deny)
    with pytest.raises(ValueError, match=r"^probe: cannot write prepared payload$"):
        publication.payload(candidate, release, os.geteuid())
