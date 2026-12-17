"""Only the verified writer flow can use the service intake."""

from datetime import UTC, datetime
from hashlib import sha256
from importlib.metadata import version

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from maxitor.core.extensions.event_intake import process_hashes
from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor_plugin_sdk.events.writer_settings import WriterSettings


@pytest.mark.parametrize("process", ["web", "installer", "runner", "worker", "plugin"])
def test_issuer_narrows_audience_role_and_lifetime(process):
    key = Ed25519PrivateKey.generate()
    signer = PluginTokensController(key)
    token = signer.issue_writer("core" if process != "plugin" else "io.test.notes", version("maxitor"), process, "tag")
    claims = signer.read_writer(token)
    assert claims["exp"] - claims["iat"] == 60 and "organization" not in claims
    past = int(datetime.now(UTC).timestamp()) - 120
    for changes in (
        {"aud": "io.test.someone"},
        {"roles": ["account"]},
        {"organization": "atlas"},
        {"iat": past, "exp": past + 60},
        {"exp": claims["iat"] + 61},
    ):
        assert signer.read_writer(jwt.encode({**claims, **changes}, key, algorithm="EdDSA")) is None


def test_process_verifier_configuration_rejects_duplicate_credentials(monkeypatch):
    settings = WriterSettings("core/web", "http://core", "unique")
    monkeypatch.setenv("MAXITOR_EVENTS_WORKER_KEY_SHA256", sha256(b"unique").hexdigest())
    with pytest.raises(ValueError, match="reused"):
        process_hashes(settings)
