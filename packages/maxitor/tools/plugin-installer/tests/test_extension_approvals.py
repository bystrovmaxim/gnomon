# packages/maxitor/tools/plugin-installer/tests/test_extension_approvals.py
"""An eligible consumer still needs an explicit grant for every release."""

from pathlib import Path

import pytest
from maxitor.plugin_installer.extensions.review import review

from .extension_bundle import Bundle


@pytest.mark.parametrize(("approval", "reason"), [({}, "connection"), ({"probe-read": {}}, "probe-read.version")])
def test_first_grant(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, approval: dict, reason: str) -> None:
    monkeypatch.setenv("PROBE_KEY", "private")
    bundle = Bundle(tmp_path)
    bundle.entry["sockets"] = approval
    with pytest.raises(ValueError, match=reason):
        review(bundle.write())


def test_renewal_requires_approval_for_the_same_bytes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PROBE_KEY", "private")
    old = review(Bundle(tmp_path).write()).lock("a" * 32)
    before = old.encode()
    update = Bundle(tmp_path, "1.1.0", "version, sdk")
    with pytest.raises(ValueError, match=r"probe requires probe-read\.sdk, missing from profile"):
        review(update.write(), old)
    assert old.encode() == before
    update.entry["sockets"]["probe-read"].append("sdk")
    accepted = review(update.write(), old)
    assert accepted.extensions[0].pin.data == update.raw
