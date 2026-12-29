"""Keep one signed Notes backend alive for a complete fixed-rate trial."""

import json
import sys

import pytest
from fastapi.testclient import TestClient
from maxitor_notes.app import create_app
from plugin_issuer import INVITE, KEYS, NOTES, private_issuer

data = json.loads(sys.stdin.readline())
with pytest.MonkeyPatch.context() as patch:
    issuer = private_issuer(patch, dsn=data.get("dsn"))
    with TestClient(create_app(data["dsn"], KEYS)) as client:
        for line in sys.stdin:
            row = json.loads(line)["row"]
            response = client.post("/p/notes/api/atlas" + INVITE, json=row, headers=issuer.worker(NOTES))
            print(json.dumps({"status": response.status_code, "body": response.text}), flush=True)
