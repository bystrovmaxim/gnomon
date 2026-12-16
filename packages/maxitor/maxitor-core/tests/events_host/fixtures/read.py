"""Serve the real signed journal reads on a private pipe across browser requests."""

import json
import sys
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from journal_support import BARS, CARD, ENTRIES, POINTS, RECEIVE
from maxitor_event_log.app import create_app
from plugin_issuer import KEYS, private_issuer

data = json.loads(sys.stdin.readline())
with pytest.MonkeyPatch.context() as patch:
    issuer = private_issuer(patch)
    issuer.grant = UUID(data["grant"])
    with TestClient(create_app(data["dsn"], KEYS)) as client:
        client.headers.update(issuer.reader())
        for line in sys.stdin:
            command = json.loads(line)
            if command["op"] == "access":
                issuer.active = command["active"]
                if issuer.active:
                    issuer.grant = uuid4()
                    client.headers.update(issuer.reader())
                result = {"status": 200}
            elif command["op"] == "deliver":
                response = client.post(RECEIVE, json=command["row"], headers=issuer.worker())
                result = {"status": response.status_code, "body": response.text}
            else:
                path = command["path"]
                assert path in (ENTRIES, BARS, POINTS, CARD)
                client.headers.update(issuer.reader())
                response = client.get(path, params=command["params"])
                result = {"status": response.status_code, "body": response.text}
            print(json.dumps(result), flush=True)
