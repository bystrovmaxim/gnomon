"""Integration host for the independent journal wheel."""

import json
import os
import subprocess
import sys
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

PACKAGES = Path(__file__).resolve().parents[2]
EXTENSION_TESTS = PACKAGES / "maxitor-extension-events/tests"
sys.path[:0] = [str(PACKAGES / "maxitor/maxitor-core/tests/events_host"), str(EXTENSION_TESTS)]
try:
    from event_package import packaged as packaged
    from plugin_database import dsn as dsn
    from plugin_database import isolated_server
    from plugin_database import postgres as postgres
    from plugin_issuer import issuer as issuer
finally:
    del sys.path[:2]


@pytest.fixture
def client(dsn, issuer):
    from maxitor_event_log.app import create_app
    from plugin_issuer import KEYS

    with TestClient(create_app(dsn, KEYS), raise_server_exceptions=False) as client:
        client.headers.update(issuer.reader())
        yield client


@pytest.fixture
def sequence(request, packaged, issuer, dsn):
    from plugin_database import sql

    script = PACKAGES / "maxitor/maxitor-core/tests/events_host/fixtures/sequence.py"
    with isolated_server() as host:
        result = subprocess.run(
            [sys.executable, str(script), str(packaged), request.param],
            input=host,
            text=True,
            capture_output=True,
            env={**os.environ, "PYTHONPATH": os.pathsep.join([str(packaged.parent), str(EXTENSION_TESTS)])},
        )
    assert result.returncode == 0, result.stderr[-3000:]
    data = json.loads(result.stdout.splitlines()[-1])
    issuer.grant = UUID(data["grant"])
    issuer.organization = data["organization"]
    authority = issuer.authority(issuer.organization)
    sql(
        dsn, "INSERT INTO active_writers VALUES ($1,$2,$3,$4)",
        authority.organization_id, authority.installation_id, authority.release, authority.enabled_since,
    )
    return data["deliveries"]
